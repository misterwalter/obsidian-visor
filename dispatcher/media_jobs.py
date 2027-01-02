"""Media jobs: a note run by a fixed program rather than an agent (media.py): transcribing, reading
aloud, drawing, video, tracing a pose or a video; and keeping what they make."""

import collections
import os
import re
import shutil
import time
import urllib.parse

import game
import kinds
import latents
import livelog
import media
import models
import settings
import vision

from dispatcher.notes import (
                              _stamp, append_to_note, CANCELLED, copy_in, drop_guide, flagged, GAVE_WAY, move, note_body,
                              parse_header, prompt_words, REPLY_HEADING, slug, split_note, TAKEN_OUT, WIKILINK,
                              write_file)


# The names visor gives what it keeps in media/: `<note> <kind> <n>.<ext>`, a kind of a few words, and for
# speech `<note> audio <voice> <n>.<ext>` (sort_media).
KEPT = re.compile(r"^(.+) (?:image|improved|unfinished|clip|skeleton|motion|as cast|round \d+) \d+\.[A-Za-z0-9]+$")
# A picture of a note, as its line embeds it; and the box under each one an Image note draws: ticked, with the note back in
# inbox/, that picture is finished, and no other. What may follow the words is visor's, said when it was done.
EMBEDDED = r"!\[\[([^\]|]+\.png)(?:\|[^\]]*)?\]\]"
FINISH_THIS = "Finish this"
FINISH_BOX = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+" + FINISH_THIS + r"\b.*$", re.IGNORECASE)
# What is done to finish a picture: its hands redrawn, the whole redrawn larger, and enlarged by an upscaler.
Treatment = collections.namedtuple("Treatment", "hands finish upscale")
SPOKEN = re.compile(r"^(.+) audio(?: \([^()]*\)| \S+)? \d+\.[A-Za-z0-9]+$")


def picked(text):
    """The pictures of a note whose `Finish this` box is ticked, by file name, in order: each box is the picture's above it."""
    shown, found = None, []
    for line in text.splitlines():
        embeds, box = re.findall(EMBEDDED, line), FINISH_BOX.match(line)
        if embeds:
            shown = os.path.basename(embeds[-1])
        elif box and box.group(1) != " " and shown:
            found.append(shown)
    return list(dict.fromkeys(found))


def finished(text, done, when):
    """The note with the box of each picture finished now (done: file names) unticked again, and saying when."""
    shown, rows = None, text.split("\n")
    for i, line in enumerate(rows):
        embeds, box = re.findall(EMBEDDED, line), FINISH_BOX.match(line)
        if embeds:
            shown = os.path.basename(embeds[-1])
        elif box and box.group(1) != " " and shown in done:
            rows[i] = f"- [ ] {FINISH_THIS} (finished {when}, below)"
    return "\n".join(rows)


def _listed(things):
    """`a`, `a and b`, `a, b and c`."""
    return " and ".join(filter(None, [", ".join(things[:-1]), things[-1]]))


class MediaJobs:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    def media_job(self, path):
        """Transcribe, speak or draw: run the tool on the note's inputs, put what it made
        in the media folder, and reply in the note."""
        name = os.path.basename(path)
        path = move(path, self.folder("working"))
        with open(path, encoding="utf-8") as f:
            header = parse_header(split_note(f.read())[0])
        kind = kinds.kind_of(header)
        # The models the note itself names, before tidying writes the default's into an empty `Model:` line: a picture
        # made with the default is said to be (_drawn_by).
        self.named_in_note = {line: (header.get(line) or "").strip() for line in ("model", "edit model")}
        self._tidy(path, kind, self._tidy_ctx(header, kind))
        with open(path, encoding="utf-8") as f:
            whole = f.read()
        owner_text, earlier = split_note(whole)
        owner_text = drop_guide(owner_text)  # its examples are no part of the job
        if self.repeat_run:
            earlier = ""  # a daily job draws, reads or traces afresh, and improves nothing from before
        header = parse_header(owner_text)
        kind = header["round"]
        if header["problems"]:
            # As for any other note: two boxes ticked where one is meant is asked about, not guessed at.
            self.hand_back(path, kind, "visor could not read the top of the note: " + " ".join(header["problems"]))
            return f"handed back {name}: {' '.join(header['problems'])}"
        if self.repeat_run and (header["on repeat"] or "").strip() and kind in kinds.TOLD_ON_REPEAT:
            # What a repeat run is told besides the note: added to the picture's prompt, or the edit's instruction.
            header["round text"] = ", ".join(t for t in ((header["round text"] or "").strip(),
                                                         header["on repeat"].strip()) if t)
        state = self.load_state(name)
        state["running"] = {"model": kind, "round": kind, "started": _stamp(), "log": self.live_log(name, kind)}
        self.save_state(state)
        self.write_status()
        log = self.live_log(name, kind)
        os.makedirs(os.path.dirname(log), exist_ok=True)
        livelog.append(log, f"\n## {time.strftime('%Y-%m-%d %H:%M')} · {kind}\n\n*{time.strftime('%H:%M')} started*\n")
        job = os.path.join(self.media.work, f"{slug(name)}-{time.strftime('%Y%m%d-%H%M%S')}")
        os.makedirs(job)
        started, failed, stopped = time.time(), None, False
        # What the job has made so far, as lines for the note: shown when it is cut off part way.
        self.made_so_far = []
        self.finished_now = set()  # the pictures whose `Finish this` box was ticked, as each is done
        taken = path
        try:
            # Stopped the same way as a run (stopping.py).
            with self._stops_when(lambda: self._note_stops(taken)), self.stop.ending(lambda: media.stop(job)):
                self._unload_models()
                section = getattr(self, f"_media_{kind.replace(' ', '_')}")(name, header, owner_text, job, earlier)
        except (media.Stopped, game.Stopped):
            stopped, failed = True, self.stop.why or TAKEN_OUT
            self.log(f"{name}: {failed}; the {kind} job was stopped")
            section = (f"## Gave way, {_stamp()}\n\nSomething arrived in `inbox/`, and an idle note always steps aside "
                       f"for it, so the {kind} job was ended. It runs again the next time the server is idle.\n"
                       if failed == GAVE_WAY else
                       f"## Stopped, {_stamp()}\n\nThe {kind} job was cancelled in `STATUS.md`.\n"
                       if failed == CANCELLED else
                       f"## Stopped, {_stamp()}\n\nThe note was taken out of `working/`, so the {kind} job was ended.\n")
            if self.made_so_far:
                section += "\nWhat it made before then:\n\n" + "\n".join(self.made_so_far) + "\n"
        except (media.MediaError, vision.VisionError) as error:
            failed = str(error)
            what = {"transcribe": "transcribe this", "speak": "read this aloud", "image": "draw this",
                    "skeleton": "trace this", "edit": "edit this", "character set": "make this character set",
                    "train": "train this", "scene image": "draw this scene", "motion": "trace this video",
                    "video": "make this video"}[kind]
            section = None
            # The error carries the tool's own last words. The job's folder is kept on the server, for whoever looks
            # after it; the note does not send the owner there.
            problem = (f"Visor could not {what}: {failed}\n\n`sample-{kind.replace(' ', '-')}.md` shows how this kind "
                       "of note works.")
        minutes = round((time.time() - started) / 60)
        state["running"] = None
        state["runs"].append({"run": os.path.basename(job), "model": kind, "round": kind,
                              "exit": 1 if failed else 0, "finished": _stamp(), "pull_request": "none",
                              "stopped": stopped})
        self.save_state(state)
        if not failed or stopped:
            shutil.rmtree(job, ignore_errors=True)
        livelog.append(log, f"\n*{time.strftime('%H:%M')}* "
                       + (f"**Stopped**: {failed}" if stopped else "**Failed**: " + failed[:500] if failed else "**Finished**")
                       + f" · {minutes} minutes\n")
        path = self._wherever_the_owner_put(path)
        if self.finished_now:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            write_file(path, finished(text, self.finished_now, _stamp()))
        if section is None and self.made_so_far:
            # Cut off part way: what it made is the note's, below, as a reply; what went wrong is said at the top.
            write_file(path, flagged(open(path, encoding="utf-8").read(), problem + "\n\nWhat it made before then "
                                     "is at the bottom of the note."))
            append_to_note(path, f"## Made before it was cut off, {_stamp()}\n\n" + "\n".join(self.made_so_far)
                           + f"\n\n{REPLY_HEADING}\n")
            if os.path.dirname(path) == self.folder("working"):
                move(path, self.out(kind))
            return f"{name}: {kind} job FAILED after {minutes} minutes, with {len(self.made_so_far)} made"
        if section is None:
            if os.path.dirname(path) == self.folder("working"):
                self.hand_back(path, kind, problem)
            else:
                write_file(path, flagged(open(path, encoding="utf-8").read(), problem))
            return f"{name}: {kind} job FAILED after {minutes} minutes"
        append_to_note(path, section.rstrip() + f"\n\n{REPLY_HEADING}\n")
        if os.path.dirname(path) == self.folder("working"):
            move(path, self.out(kind))
        return f"{name}: {kind} job {'stopped' if stopped else 'FAILED' if failed else 'done'} after {minutes} minutes"

    def _media_transcribe(self, name, header, owner_text, job, earlier=""):
        audio = [p for p in self._attachments(owner_text) if p.lower().endswith(media.AUDIO)]
        if not audio:
            raise media.MediaError("there is no audio to transcribe: attach the recording to the note "
                                   "(`![[recording.m4a]]`), with the file somewhere in `tasks/`.")
        parts = [f"## Transcript, {_stamp()}", ""]
        for i, source in enumerate(audio):
            step = os.path.join(job, str(i))
            os.makedirs(step)
            took = time.time()
            result = media.transcribe(self.media, source, step, (header["language"] or "auto").lower())
            parts += [f"{self.link(source)} · {result['seconds'] / 60:.1f} minutes of audio · "
                      f"took {round((time.time() - took) / 60)} minutes", "", result["text"] or "(no speech heard)", ""]
        return "\n".join(parts)

    def _media_speak(self, name, header, owner_text, job, earlier=""):
        # An embed that cannot be found is text the owner meant to be read. Reading the
        # rest without it would hand back a recording that looks whole and is not.
        missing = [n.strip() for n in re.findall("!" + WIKILINK, owner_text) if not self._find(n.strip())]
        if missing:
            raise media.MediaError("the note embeds " + ", ".join(f"`{n}`" for n in missing) + ", and no file of "
                                   "that name is anywhere in `tasks/`. Nothing was read. Check the name, and "
                                   "that the file is inside `tasks/`.")
        notes = [p for p in self._attachments(owner_text) if p.lower().endswith(".md")]
        if notes:
            texts = []
            for note in notes:
                with open(note, encoding="utf-8", errors="replace") as f:
                    texts.append(f.read())
            source = ", ".join(self.link(n) for n in notes)
        else:
            texts, source = [header["round text"] or "", note_body(owner_text)], "the note"
        text = media.speech_text("\n\n".join(t for t in texts if t.strip()))
        voices = media.voices_named(header["voice"] or media.DEFAULT_VOICE, self._voices())
        speed = (header["speed"] or "1.0").strip()
        took = time.time()
        if len(voices) == 1:
            (label, voice), = voices
            result = media.speak(self.media, text, job, voice, speed,
                                 (header["language"] or media.language_of(voice)).strip().lower())
            (saved,) = self._keep(name, "audio", result["files"])
            return (f"## Audio, {_stamp()}\n\n{source} read by `{label}` at speed {speed} · "
                    f"{result['seconds'] / 60:.1f} minutes · took {round((time.time() - took) / 60)} minutes\n\n"
                    f"![[{saved}]]\n")
        # Several voices, to compare: each read in a folder of its own and kept under its name, and
        # one that fails leaves the others.
        said, failed = [], []
        for n, (label, voice) in enumerate(voices, 1):
            work = os.path.join(job, f"voice {n}")
            os.makedirs(work)
            try:
                result = media.speak(self.media, text, work, voice, speed,
                                     (header["language"] or media.language_of(voice)).strip().lower())
            except media.Stopped:
                raise
            except media.MediaError as error:
                failed.append(error)
                said.append(f"`{label}` could not read it: {error}")
                continue
            (saved,) = self._keep(name, f"audio {label}", result["files"])
            said.append(f"`{label}` · {result['seconds'] / 60:.1f} minutes\n![[{saved}]]")
        if len(failed) == len(voices):
            raise failed[0]
        return (f"## Audio, {_stamp()}\n\n{source} read in {len(voices)} voices at speed {speed} · "
                f"took {round((time.time() - took) / 60)} minutes\n\n" + "\n\n".join(said) + "\n")

    def _media_image(self, name, header, owner_text, job, earlier=""):
        # Not the comments, which the notes app hides, nor what the note attaches (prompt_words).
        prompt = " ".join(t for t in (header["round text"], prompt_words(owner_text)) if t)
        options = {k: header[k] for k in ("model", "size", "count", "steps", "seed", "negative", "quality", "pose strength",
                                          "decoder")}
        cast = self._cast_of(header)
        fix_hands = (header["fix"] or "").strip().lower() in ("hands", "hand", "yes")
        finish = (header["finish"] or "").strip().lower() in ("yes", "true", "on")
        if header["fix"] and not fix_hands:
            raise media.MediaError(f"`Fix: {header['fix']}` is not one visor knows: tick `Fix hands` instead.")
        redecode = (header["redecode"] or "").strip().lower() in ("yes", "true", "on")
        upscale = (header["upscale"] or "").strip().lower() in ("yes", "true", "on")
        wanted = Treatment(fix_hands, finish, upscale)
        self._styles_of(header)  # a LoRA visor does not know is said before anything is drawn
        # Improvements asked for on a note that already has images: improve copies of those,
        # and draw nothing new. The originals stay as they are.
        ticked = picked(earlier)
        existing = [self._in_media(n) for n in ticked or re.findall(EMBEDDED, earlier)]
        # (an unfinished picture's preview is no picture to improve)
        existing = [p for p in existing if p and " unfinished " not in os.path.basename(p)]
        if ticked and not existing:
            raise media.MediaError(f"`{FINISH_THIS}` is ticked under {_listed([f'`{n}`' for n in ticked])}, which "
                                   f"{'is' if len(ticked) == 1 else 'are'} no longer in `media/`.")
        if redecode:
            if not existing:
                raise media.MediaError("`Redecode` decodes the note's pictures again, and this note has none yet.")
            return self._redecode_images(name, options, existing, job)
        if existing and (ticked or any(wanted)):
            gone = [n for n in ticked if not self._in_media(n)]
            return self._improve_existing(name, header, options, prompt, cast, existing, earlier, job, wanted) + (
                f"\n{_listed([f'`{n}`' for n in gone])}, ticked too, {'is' if len(gone) == 1 else 'are'} no longer in `media/`.\n"
                if gone else "")
        upscalers = self._upscalers(header, wanted)
        traced = None
        if header["pose from"]:
            # A photograph to pose from: traced into a skeleton first, which is kept for reuse.
            photo = self._named_file(header["pose from"], "pose from")
            step = os.path.join(job, "trace")
            os.makedirs(step)
            traced = media.trace_pose(self.media, photo, step, (header["pose parts"] or "body").strip().lower())
            (skeleton,) = self._keep(name, "skeleton", [traced["file"]])
            options["pose"] = os.path.join(self.media_home(name), skeleton)
        elif header["pose"]:
            # The pose skeleton: a file named on the Pose: line, embedded or plain, inside tasks/.
            options["pose"] = self._named_file(header["pose"], "pose")
        body = self._each_model(name, header, job, "image", "Images", lambda turn: self._draw_with(
            name, turn, header, options, cast, wanted, upscalers), prompt)
        if f"] {FINISH_THIS}\n" in body:
            body = body.rstrip() + (f"\n\n*Tick `{FINISH_THIS}` under the ones you like and move this note back to `inbox/`: only "
                                    "those are worked on, by whichever of `Fix hands`, `Finish`, `Redecode` and `Upscale` are "
                                    "ticked at the top, or with none ticked, by all their model takes.*\n")
        if traced:
            body = body.rstrip() + (f"\n\nTraced from {self.link(photo)}: {traced['people']}. The skeleton is "
                                    f"{self.link(options['pose'])}, for reuse with `Pose:`.\n")
        return body

    def _upscalers_here(self):
        """The upscalers whose file this server has."""
        return [n for n, spec in self.media.upscalers.items() if not models.upscaler_missing(spec, self.media.comfy_models)]

    def _upscalers(self, header, wanted):
        """What enlarges pictures for a note's `Finish` and `Upscale`: (the upscalers it has ticked, else the default, each
        with its name, those this server has; the names of those it has not). `Upscale` with none to do it is said before
        anything is drawn; `Finish` goes without, and without a word when the note ticked none."""
        known, default = self.media.upscalers, self.media.default_upscaler
        ready, lacking = [], []
        for name in (header["ticked"]["upscaler"] or ([default] if default else [])) if wanted.finish or wanted.upscale else []:
            if name.lower() not in known:
                raise media.MediaError(f"`Upscaler: {name}` is not an upscaler visor knows"
                                       + (f": use {_listed([f'`{n}`' for n in sorted(known)])}." if known else
                                          ": each is a note in `models/`, with `Kind: upscaler`."))
            spec = dict(known[name.lower()], name=name.lower())
            if name.lower() not in self._upscalers_here():
                lacking.append(name.lower())
            else:
                ready.append(spec)
        if wanted.upscale and not ready:
            raise media.MediaError("`Upscale` is ticked, and there is nothing to enlarge with: " + (
                f"{_listed([self.model_link(n) for n in lacking])} "
                f"{'is' if len(lacking) == 1 else 'are'} not on this server yet. Tick `Fetch` in its note." if lacking else
                "tick one under `Upscaler`, or `Default` in the note of the one to use when a note ticks none." if known else
                "an upscaler is a note in `models/`, with `Kind: upscaler`."))
        return ready, lacking if header["ticked"]["upscaler"] else []

    def _draw_with(self, name, turn, header, options, cast, wanted, upscalers):
        """An Image note's pictures by one model: its part of the reply, below the heading (_each_model)."""
        options, job = dict(options, model=turn.model or None, seed=turn.seed, prompt=turn.prompt), turn.job
        family = (self.media.image_models.get(turn.model) or {}).get("kind")
        fix_hands, finish, upscale = wanted
        styles, unused = self._style(options, header)
        if family and options.get("pose") and family not in media.POSE_CONTROL:
            options["pose"] = None
            unused.append(f"the pose, which only the SDXL and SD 1.5 models take, and this is a {models.FAMILY_NAMES[family]} one")
        if family and (fix_hands or finish) and family not in media.IMPROVES:
            asked = " and ".join(f"`{line}`" for line, on in (("Fix hands", fix_hands), ("Finish", finish)) if on)
            unused.append(f"{asked}, which only the {media.IMPROVES_SAID} models take, and this is a {models.FAMILY_NAMES[family]} one")
            fix_hands = finish = False
        lacking = media.decoder_lacking(self.media, options.get("decoder"), family) if family else []
        instead = (f"**Decoded by the model's own decoder:** {self.model_link(options['decoder'])} needs "
                   f"{' and '.join(f'`{file}`' for file in lacking)} for this model, and this server does not have "
                   f"{'it' if len(lacking) == 1 else 'them'}.") if lacking else ""
        edit_in, said_of_cast = self._dress(options, cast)
        took = time.time()
        saved, log = [], self.live_log(name, "image")
        model, model_said = self._drawn_by(options.get("model"), self.media.default_image)
        livelog.append(log, f"*{time.strftime('%H:%M')}* drawing with {model_said}\n")
        for said in filter(None, (instead, said_of_cast)):
            livelog.append(log, f"*{time.strftime('%H:%M')}* {said}\n")
        result = media.generate(self.media, options, job, on_image=self._arrived(name, "image", saved, log, model, self._finish_box(family)),
                                on_unfinished=self._cut_off(name, "image", log, model), on_progress=self._progress(log, "image"),
                                on_ready=self._ready(log), on_latent=self._latent_kept(name, saved))
        spec = result["spec"]
        count = len(saved)
        livelog.append(log, f"*{time.strftime('%H:%M')}* {count} image{'s' if count != 1 else ''} drawn; ComfyUI "
                            "stopped" + ("; then what the note asks after drawing" if fix_hands or finish or upscale or edit_in
                                         else "") + "\n")
        settings = (f"{model_said} · {spec['width']}×{spec['height']} · {spec['steps']} steps"
                    + (" with DMD2" if spec["fast"] else "")
                    + (f" · LoRA {styles}" if styles else "")
                    + (f" · decoded by {self.model_link(spec['decoder'])}" if spec.get("decoder") else "")
                    + (f" · pose from {self.link(options['pose'])} at {spec['pose_strength']}" if spec.get("pose") else "")
                    + (f" · {count} images, seeds {saved[0][1]} to {saved[-1][1]}" if count > 1 else f" · seed {spec['seed']}")
                    + f" · took {round((time.time() - took) / 60)} minutes")
        # Each picture with the model that drew it, so that none is in doubt, whatever is added to the note after.
        box = "" if fix_hands or finish or upscale else self._finish_box(family)
        shown = "\n".join(f"![[{kept}]] " + (f"seed {seed} · " if count > 1 else "") + model + box for kept, seed in saved)
        body = (f"{settings}\n\n" + self._timed(result.get("timings"), spec["steps"])
                + self._beside(turn, unused + self._negative_unheard(header, spec))
                + (f"{instead}\n\n" if instead else "")
                + (f"{said_of_cast}\n\n" if said_of_cast else "") + f"{shown}\n")
        saved = [kept for kept, _ in saved]
        if fix_hands or finish or upscale:
            # A fresh note that asks for improvements too: improve what was just drawn.
            fresh = [os.path.join(self.media_home(name), s) for s in saved]
            # (these folders' names are short for the socket in them: _each_model)
            body += "\n" + self._improve_images(name, options, fresh, os.path.join(job, "fix"),
                                                Treatment(fix_hands, finish, upscale), upscalers)
        if edit_in:
            body += "\n" + self._edit_in(name, [os.path.join(self.media_home(name), s) for s in saved], edit_in,
                                          header, os.path.join(job, "add"))
        return body

    def _finish_box(self, family):
        """The box under a picture that ticks it to be finished, on the line after it, with a blank one after that; "" when
        nothing here can: no upscaler, and a family that takes neither Fix hands nor Finish."""
        return f"\n- [ ] {FINISH_THIS}\n" if family in media.IMPROVES or self._upscalers_here() else ""

    @staticmethod
    def _beside(turn, unused=()):
        """What a model's part of the reply says above what it made: what became of the prompt (`Rewrite prompt`), and
        what the note asks for that this model cannot use, so that it was left out. Each with a blank line after it."""
        said = [turn.said] if turn.said else []
        said += [f"**Left out, as this model cannot use it:** {'; '.join(unused)}."] if unused else []
        return "".join(f"{line}\n\n" for line in said)

    @staticmethod
    def _negative_unheard(header, spec):
        """`Negative:` among what a model could not use, when it ran at a CFG of 1: it then goes by the prompt alone."""
        if not (header["negative"] or "").strip() or spec.get("cfg") is None or spec["cfg"] > 1:
            return []
        return ["`Negative:`, which counts for nothing at a CFG of 1, as "
                + ("in fast mode (`Full quality` has it count)" if spec.get("fast") else "this model runs")]

    def _latent_kept(self, name, saved):
        """What a drawing job does with each picture's latent as it comes, once the picture itself is kept (saved
        is what _arrived keeps count in): keep it on the server, beside the facts to decode it again, for as many
        days as VISOR.md says (latents.py); none when that is 0."""
        def kept(path, seed, n, spec):
            if not self.keep_latents or not saved:
                return
            latents.keep(self.state_dir, name, saved[-1][0], path, {
                "model": spec["name"], "family": spec["kind"], "width": spec["width"], "height": spec["height"],
                "seed": seed, "steps": spec["steps"], "fast": bool(spec["fast"])})
        return kept

    @staticmethod
    def _timed(timings, steps):
        """What the pictures' stages took, as a line of the reply (and the blank line after it): where the minutes
        go. The mean over the pictures, the first of which also loads the model; "" when ComfyUI said nothing."""
        timings = [t for t in timings or [] if t]
        if not timings:
            return ""
        nodes = {node for each in timings for node in each}
        mean = {node: sum(each.get(node, 0.0) for each in timings) / len(timings) for node in nodes}
        said = media.timing_said(mean, steps)
        if not said:
            return ""
        each = "Each picture took" if len(timings) > 1 else "The picture took"
        return f"{each} {sum(mean.values()):.0f} s: {said}.\n\n"

    def _ready(self, log):
        """What a drawing job says once ComfyUI is up: how long loading it and the model took."""
        def ready(seconds):
            took = round((seconds or 0) / 60)
            livelog.append(log, f"*{time.strftime('%H:%M')}* ComfyUI is up, after "
                                + (f"{took} minute{'s' if took != 1 else ''}" if took else "under a minute")
                                + " of loading; drawing\n")
        return ready

    def _progress(self, log, what):
        """What a drawing job says as a picture or clip gets further: its first step, then a line every ten
        minutes at most, and when every step is done, which is not the end: decoding the result into a
        picture follows, and on this machine it can take a good while."""
        said = {"at": 0.0}
        def progress(n, step, steps):
            now = time.time()
            if step == steps:
                line = f"{what} {n}: all {steps} steps done; decoding it into a picture, which can take a while"
            elif step == 1 or now - said["at"] >= 600:
                line = f"{what} {n}: step {step} of {steps}"
            else:
                return
            said["at"] = now
            livelog.append(log, f"*{time.strftime('%H:%M')}* {line}\n")
        return progress

    def _cut_off(self, name, what, log, model=""):
        """What a drawing job does with the picture or clip it was making when it was cut off: ComfyUI's
        last preview of it, kept, and plainly marked with how far it had got, and by which model."""
        by = f", by {model}" if model else ""
        def unfinished(path, seed, n, step, steps):
            (kept,) = self._keep(name, "unfinished", [path])
            how = f"at step {step} of {steps}" if step and steps else "part way"
            self.made_so_far.append(f"![[{kept}|512]]\n**Unfinished:** {what} {n}, seed {seed}{by}, cut off {how}. "
                                    f"This is ComfyUI's rough preview of where it had got to, not a finished {what}; "
                                    f"`Seed: {seed}` makes it again, whole.")
            livelog.append(log, f"*{time.strftime('%H:%M')}* {what} {n}, seed {seed}{by}, cut off {how}: ![[{kept}|512]]\n")
        return unfinished

    def _media_video(self, name, header, owner_text, job, earlier=""):
        """A short clip: what happens, from the note, starting from the picture on its `From:` line, or
        following on from the video there (from its last frame); from nothing, when there is neither."""
        prompt = " ".join(t for t in (header["round text"], prompt_words(owner_text)) if t)
        start = self._named_file(header["from"], "from") if (header["from"] or "").strip() else None
        last = []
        body = self._each_model(name, header, job, "video", "Video",
                                lambda turn: self._film_with(name, turn, header, start, last), prompt)
        return (body.rstrip() + "\n\nTo follow on from a clip, start a new Video note "
                f"with `From: ![[{last[-1]}]]`: it starts where this one ends.\n")

    def _film_with(self, name, turn, header, start, last):
        """A Video note's clips by one model: its part of the reply, below the heading (_each_model). last: given the
        name of the last clip it made."""
        job = turn.job
        options = dict({k: header[k] for k in ("size", "seconds", "count", "steps", "negative")}, model=turn.model or None,
                       seed=turn.seed, prompt=turn.prompt)
        saved, log, took = [], self.live_log(name, "video"), time.time()
        model, model_said = self._drawn_by(options.get("model"), self.media.default_video, "video")
        livelog.append(log, f"*{time.strftime('%H:%M')}* making it with {model_said}\n")
        result = media.video(self.media, options, job, start=start,
                             on_video=self._arrived(name, "video", saved, log, model),
                             on_unfinished=self._cut_off(name, "clip", log, model), on_progress=self._progress(log, "clip"),
                             on_ready=self._ready(log))
        spec = result["spec"]
        source = self.link(start) if start else None
        said = (f"{model_said} · {spec['width']}×{spec['height']} · {spec['frames']} frames at {spec['fps']} a "
                f"second ({spec['seconds']} s) · {spec['steps']} steps"
                + ((f" · following on from the last frame of {source}" if start.lower().endswith(media.VIDEO)
                    else f" · from {source}") if start else "")
                + (f" · {len(saved)} clips, seeds {saved[0][1]} to {saved[-1][1]}" if len(saved) > 1
                   else f" · seed {spec['seed']}")
                + f" · took {round((time.time() - took) / 60)} minutes")
        shown = "\n".join(f"![[{kept}]]" + (f" seed {seed} ·" if len(saved) > 1 else "") + f" {model}"
                          for kept, seed in saved)
        last.append(saved[-1][0])
        return f"{said}\n\n{self._beside(turn, self._negative_unheard(header, spec))}{shown}\n"

    def _redecode_images(self, name, options, images, job):
        """The note's pictures decoded again with the server's full decoder, from the latents kept when they were
        drawn, kept beside the originals as `<note> decoded <n>.png`. A picture whose latent is gone (cleared after
        `Keep latents` days, or never kept) is said, not drawn afresh."""
        os.makedirs(job, exist_ok=True)
        took, log = time.time(), self.live_log(name, "image")
        by_model, missing = {}, []
        for path in images:
            latent, facts = latents.find(self.state_dir, name, os.path.basename(path))
            if latent is None:
                missing.append(os.path.basename(path))
            else:
                by_model.setdefault(facts["model"], []).append((latent, path))
        if not by_model:
            raise media.MediaError("none of the note's pictures has its latent any more: " + ", ".join(missing) +
                                   f". They are kept for `Keep latents` days in VISOR.md ({self.keep_latents} now).")
        self._doing(name, log, f"Decoding again: {sum(len(v) for v in by_model.values())} pictures from their latents")
        kept, decoder = [], None
        for model, pairs in by_model.items():
            def arrived(source, new, n):
                (saved,) = self._keep(name, "decoded", [new])
                kept.append((source, saved))
                self.finished_now.add(os.path.basename(source))
                self.made_so_far.append(f"![[{saved}]] decoded again")
                self._doing(name, log, f"Decoding again: {len(kept)} done", f"![[{saved}]]")
            result = media.redecode(self.media, dict(options, model=model), pairs, os.path.join(job, model), on_image=arrived)
            decoder = result["spec"].get("decoder")
        lines = [f"## Decoded again, {_stamp()}", "",
                 f"{len(kept)} picture{'s' if len(kept) != 1 else ''} · decoded by "
                 + (self.model_link(decoder) if decoder else "each model's own decoder")
                 + f" · took {round(time.time() - took)} seconds. The originals are unchanged.", ""]
        if missing:
            lines += ["No latent kept for " + ", ".join(missing) + ".", ""]
        for source, saved in kept:
            lines += [f"From {self.link(source)}:", "", f"![[{saved}]]", ""]
        return "\n".join(lines)

    def _improve_existing(self, name, header, options, prompt, cast, images, earlier, job, wanted):
        """Fix hands, Finish and Upscale on pictures a note already has. Nothing of them ticked (wanted), for pictures ticked
        one by one: all that the model takes. With one model ticked, that one improves them all. With several, each picture
        is improved by the model that drew it, as they are their pictures. A picture whose model takes neither Fix hands nor
        Finish can still be enlarged, and what is left is said."""
        everything = not any(wanted)
        asked = Treatment(True, True, False) if everything else wanted
        upscalers, lacking = self._upscalers(header, asked)
        ticked = self._models_ticked(header) or [self._media_models("image")[1]]
        if len(ticked) == 1:
            if not wanted.upscale and not upscalers:
                media.check_improvable(self.media, dict(options, model=ticked[0] or None, prompt=prompt))
            by_model = {ticked[0]: images}
        else:
            by_model = {}
            for image in images:
                by_model.setdefault(self._drew(name, image, earlier), []).append(image)
        able, work, left = media.improvers(self.media.image_models), [], []
        for model, those in by_model.items():
            can = model in able
            do = Treatment(asked.hands and can, asked.finish and can, asked.upscale or everything and not can and bool(upscalers))
            if any(do):
                work.append((model, those, do))
            if not can and (asked.hands or asked.finish):
                why = (f"{self.model_link(model)}, {'which drew it, ' if len(ticked) > 1 else ''}takes neither `Fix hands` nor "
                       "`Finish`." if model else "nothing says which model drew it.")
                left += [f"{self.link(image)} {'was enlarged and no more' if any(do) else 'is as it was'}: {why}" for image in those]
        if not work:
            raise media.MediaError(f"`Fix hands` and `Finish` work with the {media.IMPROVES_SAID} models"
                                   + (f" ({', '.join(f'`{n}`' for n in able)} on this server)" if able else "")
                                   + ", and none of the note's pictures is known to be by one. Tick one of those models "
                                   "alone to have it improve them all, or `Upscale` to have an upscaler enlarge them.")
        redrawn = [model for model, _, do in work if do.hands or do.finish]
        prompts, parts = self._prompts_for(name, header, "image", redrawn, prompt), []
        for n, (model, those, do) in enumerate(work, start=1):
            opts = dict(options, model=model or None, prompt=prompts.get(model, (prompt, ""))[0])
            if model in redrawn:
                self._style(opts, header)
                self._dress(opts, cast)
            parts.append(self._improve_images(name, opts, those, os.path.join(job, f"i{n}"), do, (upscalers, lacking)).strip())
        return "\n\n".join(parts + left) + "\n"

    def _drew(self, name, image, earlier):
        """The model that drew a picture of a note: by the facts kept with its latent, else by the link beside it in the
        note; "" when neither says."""
        picture, known = os.path.basename(image), self.media.image_models
        facts = latents.find(self.state_dir, name, picture)[1] or {}
        if facts.get("model") in known:
            return facts["model"]
        beside = re.search(rf"!\[\[(?:[^\]|]*/)?{re.escape(picture)}(?:\|[^\]]*)?\]\](.*)$", earlier, re.MULTILINE)
        named = [settings.named(f"[[{n}]]").lower() for n in re.findall(WIKILINK, beside.group(1))] if beside else []
        return next((n for n in named if n in known), "")

    def _improve_images(self, name, options, images, job, do, upscalers=((), ())):
        """Improved copies of images, kept beside the originals as `<note> improved <n>.png`: each kept,
        and said in the live log and STATUS.md, as it is done. do: the Treatment; upscalers: as _upscalers says them."""
        os.makedirs(job, exist_ok=True)
        (ready, lacking), took, log = upscalers, time.time(), self.live_log(name, "image")
        ready = list(ready) if do.finish or do.upscale else []
        asked = _listed([x for x, on in (("hands redrawn", do.hands), ("finished", do.finish), ("enlarged", do.upscale)) if on])
        self._doing(name, log, f"{asked[0].upper()}{asked[1:]}: {len(images)} image{'s' if len(images) != 1 else ''}, "
                               "one after another")
        kept, copies = [], len(images) * max(1, len(ready))
        if do.hands or do.finish:
            model, model_said = self._drawn_by(options.get("model"), self.media.default_image)
        else:
            model = model_said = _listed([self.model_link(u["name"]) for u in ready])
        def arrived(source, improved, note, n):
            (saved,) = self._keep(name, "improved", [improved])
            for upscaler in ready:
                note = note.replace(f"`{upscaler['name']}`", self.model_link(upscaler["name"]))
            kept.append((source, note, saved))
            self.finished_now.add(os.path.basename(source))
            self.made_so_far.append(f"![[{saved}]] improved by {model}: {note}")
            self._doing(name, log, f"{asked[0].upper()}{asked[1:]}: {n} of {copies} done, by {model}",
                        f"![[{saved}]]")
        kept_latents = {}
        for image in images:
            latent, facts = latents.find(self.state_dir, name, os.path.basename(image))
            if latent:
                kept_latents[image] = (latent, facts)
        media.improve(self.media, options, images, job, hands=do.hands, finish=do.finish,
                      latents=kept_latents, on_image=arrived, upscale=do.upscale, upscalers=ready)
        lines = [f"## Improved, {_stamp()}", "",
                 f"{model_said} · {asked} · {len(images)} image{'s' if len(images) != 1 else ''} · "
                 f"took {round((time.time() - took) / 60)} minutes. The originals are unchanged.", ""]
        if lacking:
            lines += [f"**Not used, as this server does not have {'it' if len(lacking) == 1 else 'them'} yet:** "
                      f"{_listed([self.model_link(n) for n in lacking])}.", ""]
        for source, note, saved in kept:
            lines += [f"From {self.link(source)}: {note}", "", f"![[{saved}]]" + (f" {model}" if do.hands or do.finish else ""), ""]
        return "\n".join(lines)

    def _doing(self, name, log, said, shown=""):
        """What a media job is doing now, after its first step: said in its live log, and in STATUS.md,
        so that a job drawing nothing new is not taken for one doing nothing."""
        livelog.append(log, f"*{time.strftime('%H:%M')}* {said}" + (f": {shown}" if shown else "") + "\n")
        state = self.load_state(name)
        if state.get("running"):
            turn = f"{self._turn_at}: " if getattr(self, "_turn_at", None) else ""  # which of several models is at it
            state["running"]["doing"] = f"{state['running']['round']} job, {turn}{said[0].lower()}{said[1:]}"
            self.save_state(state)
            self._upkeep(self.write_status)

    def _in_media(self, filename):
        """A file embedded in the note, if it is one of visor's own in the media folder: in a note's folder
        there, or at its top, where files were kept before each note had a folder."""
        wanted = os.path.basename(filename.strip())
        for folder, dirs, files in os.walk(self.media_folder):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            if wanted in files:
                return os.path.join(folder, wanted)
        return None

    def _media_skeleton(self, name, header, owner_text, job, earlier=""):
        """Trace the people in a photograph into a skeleton, and nothing more."""
        photos = [p for p in self._attachments(owner_text) if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
        if header["round text"]:
            # The photograph the line names first; the rest of the note's, each once.
            named = self._named_file(header["round text"], "skeleton")
            photos = [named] + [p for p in photos if p != named]
        if not photos:
            raise media.MediaError("there is no photograph to trace: attach one to the note (`![[photo.jpg]]`), "
                                   "with the file somewhere in `tasks/`.")
        parts = (header["pose parts"] or "body").strip().lower()
        lines = [f"## Skeletons, {_stamp()}", ""]
        for i, photo in enumerate(photos):
            step = os.path.join(job, str(i))
            os.makedirs(step)
            took = time.time()
            traced = media.trace_pose(self.media, photo, step, parts)
            (saved,) = self._keep(name, "skeleton", [traced["file"]])
            lines += [f"From {self.link(photo)}: {traced['people']} · took {round(time.time() - took)} s",
                      "", f"![[{saved}]]", "", f"Use it on an Image note with `Pose: ![[{saved}]]`.", ""]
        return "\n".join(lines)

    def _arrived(self, name, kind, saved, log, model="", box=""):
        """What a drawing job does as each picture or clip comes: keep it in media/, count it as made
        (shown in the note if the job is cut off before the end), and say so in the live log, with the model
        that made it (model, as _drawn_by says it). box: what goes under it in the note (_finish_box)."""
        def arrived(path, seed, n):
            (kept,) = self._keep(name, kind, [path])
            saved.append((kept, seed))
            self.made_so_far.append(f"![[{kept}]] seed {seed}" + (f" · {model}" if model else "") + box)
            livelog.append(log, f"*{time.strftime('%H:%M')}* {kind} {n}, seed {seed}"
                                + (f", by {model}" if model else "") + f": ![[{kept}]]\n")
            self._made_in_turn(name, len(saved))
        return arrived

    def _drawn_by(self, asked, default, kind="image", line="model"):
        """The model a picture or clip is made with, said so there is no doubt which: (a link to its note, for each
        picture's line; for the section's own line, the same, and when the note named none on its line, that it is
        the default for its kind). asked: the line as the job reads it, which tidying may have filled in with the
        default; whether the owner named one is what the note said before that (named_in_note)."""
        name = (asked or default or "").strip().lower()
        link = self.model_link(name)
        named = getattr(self, "named_in_note", {}).get(line, asked)
        # (one ticked while the job ran is no default either)
        return link, link if (named or "").strip() or name != (default or "").strip().lower() else f"{link} (the default {kind} model: the note named none)"

    def _media_motion(self, name, header, owner_text, job, earlier=""):
        """A video traced into a skeleton per frame: a video of the skeletons, and their points."""
        videos = [p for p in self._attachments(owner_text) if p.lower().endswith(media.VIDEO)]
        if not videos:
            raise media.MediaError("there is no video to trace: attach one to the note (`![[dance.mp4]]`), with the "
                                   "file somewhere in `tasks/`.")
        fps = (header["frames per second"] or "8").strip()
        if not fps.isdigit() or not 1 <= int(fps) <= 30:
            raise media.MediaError("`Frames per second:` must be a whole number from 1 to 30.")
        log, took = self.live_log(name, "motion"), time.time()
        result = media.motion(self.media, videos[0], job, int(fps), (header["pose parts"] or "body").strip().lower(),
                              on_frame=lambda n, total: n % 25 == 0 and livelog.append(
                                  log, f"*{time.strftime('%H:%M')}* frame {n} of {total}\n"))
        video, points = self._keep(name, "motion", [result["video"], result["keypoints"]])
        return "\n".join([f"## Motion, {_stamp()}", "",
                           f"{self.link(videos[0])} at {fps} frames a second · {result['frames']} frames, a "
                           f"person found in {result['found']} · took {round((time.time() - took) / 60)} minutes", "",
                           f"![[{video}]]", "",
                           f"Every frame's points are in `{points}`: for each frame, each person's points as "
                           "[x, y, score] in OpenPose order, for an animation program."]) + "\n"

    def _named_file(self, line, what):
        """A file named on a header line, linked, embedded or plain (settings.named), found inside tasks/."""
        named = settings.named(line).strip()
        found = self._attachments(f"[[{named}]]")
        if not found:
            raise media.MediaError(f"the file `{named}` on the `{what.capitalize()}:` line was not found inside the "
                                   "tasks folder. Attach it to the note, or put it in `tasks/media/` and name it there.")
        return found[0]

    def _find(self, wanted):
        """The file a note names, inside the tasks folder and nowhere else; None if there is
        none. A note may be named without its .md, which is how Obsidian writes an embed."""
        root = os.path.realpath(self.tasks)
        for spelling in (wanted, wanted + ".md"):
            for folder, dirs, files in os.walk(root):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                for candidate in files:
                    full = os.path.join(folder, candidate)
                    if (candidate == os.path.basename(spelling) and full.endswith(spelling)
                            and os.path.realpath(full).startswith(root + os.sep)):
                        return full
        return None

    def _attachments(self, owner_text):
        """Files the note embeds or links, found inside the tasks folder and nowhere else."""
        names = re.findall("!?" + WIKILINK, owner_text)
        names += [urllib.parse.unquote(n) for n in re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", owner_text)]
        found = []
        for wanted in names:
            hit = self._find(wanted.strip())
            if hit and hit not in found:
                found.append(hit)
        return found

    def media_home(self, name):
        """Where what a note makes is kept: a folder of its own in media/, named after the note. It stays
        when the note is deleted, as its live log does."""
        return os.path.join(self.media_folder, os.path.splitext(name)[0])

    def _keep(self, name, kind, files):
        """Copy what a job made into the note's folder in media/, under names the note can embed. A name
        holds the note's, so it is the only one of its name in the notes: an embed finds it wherever it is."""
        home = self.media_home(name)
        for folder in (self.media_folder, home):
            if not os.path.isdir(folder):
                os.makedirs(folder)
                # The owner sorts and deletes what is here from another account, as with a project's folder.
                os.chmod(folder, 0o2775)
        stem, saved, n = os.path.splitext(name)[0], [], 1
        for source in files:
            ext = os.path.splitext(source)[1].lower()
            while os.path.exists(os.path.join(home, f"{stem} {kind} {n}{ext}")):
                n += 1
            target = f"{stem} {kind} {n}{ext}"
            copy_in(source, os.path.join(home, target))
            saved.append(target)
        return saved

    def sort_media(self):
        """Each pass: what visor made and left at the top of media/, before each note had a folder there,
        moved into its note's folder. Its name says whose it is (`<note> image 3.png`); anything else stays
        where it is. Embeds name a file, not where it is, so every note still shows what it shows."""
        try:
            names = os.listdir(self.media_folder)
        except FileNotFoundError:
            return
        moved = 0
        for filename in sorted(names):
            path = os.path.join(self.media_folder, filename)
            found = KEPT.match(filename) or SPOKEN.match(filename)
            if filename.startswith(".") or not found or not os.path.isfile(path):
                continue
            home = os.path.join(self.media_folder, found.group(1))
            if not os.path.isdir(home):
                os.makedirs(home)
                os.chmod(home, 0o2775)
            if not os.path.exists(os.path.join(home, filename)):
                os.replace(path, os.path.join(home, filename))
                moved += 1
        if moved:
            self.log(f"media/: moved {moved} file{'s' if moved != 1 else ''} into their notes' folders")
