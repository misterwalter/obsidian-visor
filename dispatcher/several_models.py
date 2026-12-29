"""A drawing note made by each of its ticked models in turn (Image, Edit, Video and Character set notes,
kinds.takes_several), and its prompt rewritten for each (`Rewrite prompt`).

Every ticked model does the whole job, so that `Count: 3` with two models ticked makes six. They run one after another,
the quickest first by their benchmarks, and all from the same start seed, chosen once: seed n of one can be set beside
seed n of another. The note is read again after each model, so one ticked or unticked while the job runs counts, all but
the one at work. A model that fails is said in its place in the reply, and the next goes on; only when every one failed
has the job failed.

What a model cannot use of what the note asks for (a pose, `Fix hands`) is left out for it alone, and said beside what
it made: the job that calls each_model does that, as it knows what it asks for.
"""

import collections
import os
import re
import time

import game
import kinds
import livelog
import media
import prompt_writer
import vision

from dispatcher.notes import _stamp, drop_guide, parse_header, split_note

# Seconds the Prompt writer stays loaded after a prompt: until the next model's, which comes straight after.
WRITER_KEPT = 300

# One model's go at the note. model: its name, "" when the note names none and there is no default. job: a folder of its
# own. header: the note's top as it is now. prompt: the note's, or as rewritten for this model, and said: what the reply
# says of that, or "". seed: where every model starts from, as text. first: whether it is the job's first model.
Turn = collections.namedtuple("Turn", "model job header prompt said seed first")


class SeveralModels:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    def _media_models(self, what):
        """The models of a kind (image, edit, video) this server knows, {name: spec}, and the default's name, or ""."""
        known, default = {"image": (self.media.image_models, self.media.default_image),
                          "edit": (self.media.edit_models, self.media.default_edit),
                          "video": (self.media.video_models, self.media.default_video)}[what]
        return known or {}, (default or "").strip().lower()

    @staticmethod
    def _models_ticked(header):
        """The models a note's top names now, each once."""
        return list(dict.fromkeys(m.strip().lower() for m in header["models"] if m.strip()))

    def _note_now(self, path):
        """What the top of a note being worked on says now, or None when it cannot be read just then (being
        saved, or taken out of working/, which stops the job anyway)."""
        try:
            with open(path, encoding="utf-8") as f:
                # An item added to a list without a box, `- on a boat`, counts as a ticked one, as tidying will write it.
                return parse_header(drop_guide(split_note(kinds.boxed_lists(f.read()))[0]))
        except (OSError, UnicodeDecodeError):
            return None

    # ── One after another ──

    def _each_model(self, name, header, job, what, title, make, prompt=None, lead=""):
        """The reply of a note whose ticked models each do its job. what: the kind of model (image, edit, video). title:
        the reply's heading. make(turn) does one model's go and returns its part of the reply, below the heading. prompt:
        the note's, to be rewritten for each when it asks; None for a kind of note that has none of its own. lead: what
        the reply says first, of all of it."""
        path = os.path.join(self.folder("working"), name)
        default = self._media_models(what)[1]
        asked = self._models_ticked(header) or [default]
        kind, now, took = header["round"], header, time.time()
        log, seed = self.live_log(name, kind), (header["seed"] or "").strip() or str(int(took * 1000) % 2**32)
        prompts = self._prompts_for(name, header, what, asked, prompt)
        done, parts, failed, seen = [], [], [], list(asked)
        while True:
            left = self._quickest_first(what, [m for m in asked if m not in done], header["quality"])
            if not left:
                break
            if self.stop.why or media.stopped(job):
                raise media.Stopped("stopped")
            model = left[0]
            if model not in prompts:  # ticked since the job began
                prompts.update(self._prompts_for(name, header, what, [model], prompt))
            done.append(model)
            # A short name: ComfyUI's socket goes in here, and a socket's whole path may be 107 letters long.
            step, before = os.path.join(job, f"m{len(done)}"), len(self.made_so_far)
            os.makedirs(step)
            of = len(done) + len(left) - 1
            self._turn_at = f"model {len(done)} of {of}, {self.model_link(model)}" if of > 1 else None
            if of > 1:
                livelog.append(log, f"\n*{time.strftime('%H:%M')}* Model {len(done)} of {of}: {self.model_link(model)}\n")
            self._say_doing(name, self._turn_at)
            try:
                parts.append((model, make(Turn(model, step, now, *prompts[model], seed, len(done) == 1))))
            except media.Stopped:
                raise
            except (media.MediaError, vision.VisionError) as error:
                if self.stop.why or media.stopped(step):
                    raise media.Stopped(str(error))
                self.log(f"{name}: {model or 'no model'}: {error}")
                failed.append(error)
                made = self.made_so_far[before:]
                parts.append((model, f"**It failed:** {error}\n"
                              + ("\nWhat it made before then:\n\n" + "\n".join(made) + "\n" if made else "")))
                livelog.append(log, f"*{time.strftime('%H:%M')}* {self.model_link(model)} failed: {str(error)[:500]}\n")
            finally:
                self._turn_at = None
            again = self._note_now(path)
            if again is not None:
                now, asked = again, self._models_ticked(again)
                seen += [m for m in asked if m not in seen]
        if len(failed) == len(done):
            why = dict.fromkeys(str(error) for error in failed)
            raise failed[0] if len(why) == 1 else media.MediaError(
                "every model failed.\n\n" + "\n\n".join(f"{self.model_link(m)}: {e}" for m, e in zip(done, failed)))
        heading = f"## {title}, {_stamp()}\n\n" + (f"{lead}\n\n" if lead else "")
        dropped = [self.model_link(m) for m in seen if m not in done]
        dropped = f"Unticked while this ran, so not used: {', '.join(dropped)}.\n\n" if dropped else ""
        if len(done) == 1:
            return heading + dropped + parts[0][1]
        body = [f"### {model}\n\n" + re.sub(r"^## ", "#### ", part, flags=re.MULTILINE).strip() for model, part in parts]
        return (heading + f"{len(done)} models, one after another, each from the same seed · took "
                f"{round((time.time() - took) / 60)} minutes" + (f" · {len(failed)} failed" if failed else "") + "\n\n"
                + dropped + "\n\n".join(body) + "\n")

    def _say_doing(self, name, said):
        """What STATUS.md says a drawing job is at, after its kind; None for its kind alone."""
        state = self.load_state(name)
        if not state.get("running"):
            return
        doing = f"{state['running']['round']} job, {said}" if said else None
        if state["running"].get("doing") != doing:
            state["running"]["doing"] = doing
            self.save_state(state)
            self._upkeep(self.write_status)

    def _made_in_turn(self, name, n):
        """STATUS.md told that a job of several models has made one thing more: the nth of the model at work."""
        if getattr(self, "_turn_at", None):
            self._say_doing(name, f"{self._turn_at}: {n} made")

    # ── The quickest first ──

    def _quickest_first(self, what, names, quality):
        """The models in the order they run: the quickest first by their benchmarks, then those with none, in the note's
        own order."""
        if len(names) < 2:
            return names
        pace = {name: self._model_pace(what, name, quality) for name in names}
        return sorted(names, key=lambda name: (pace[name] is None, pace[name] or 0))

    def _model_pace(self, what, model, quality):
        """Seconds a picture, edit or clip took this model in its benchmarks, in the note's mode, by the latest that says;
        or None. The order models run in is never worth a job: a record that cannot be read counts as none."""
        try:
            known, _ = self._media_models(what)
            if model not in known:
                return None
            options = {"model": model, "prompt": "-", "quality": quality}
            fast = {"image": media.image_spec, "edit": media.edit_spec}[what](options, known)["fast"] if what != "video" else False
            records = [r for r in self._bench_records().values() if r.get("kind") == what and r.get("model") == model]
            for record in sorted(records, key=lambda r: r["stamp"], reverse=True):
                pace = self._picture_pace(record, {"what": "thing", "id": f"-|{'fast' if fast else 'written'}|1"})
                if pace is not None:
                    return pace
        except Exception as error:
            self.log(f"{model}: how quick it is could not be read from its benchmarks: {type(error).__name__}: {error}")
        return None

    # ── The prompt, as each model's guide asks for it ──

    def _prompts_for(self, name, header, what, names, prompt):
        """The note's prompt for each of these models: {name: (the words, what the reply says of them, or "")}. As
        written, unless `Rewrite prompt` is ticked: then as VISOR.md's Prompt writer rewrites it for the model's own
        `## Prompt guide`. All of them before anything is drawn, so that the writer is loaded once; it leaves the memory
        to the drawing after."""
        written = {model: (prompt, "") for model in names}
        if (header.get("rewrite prompt") or "").strip().lower() not in ("yes", "true", "on") or not (prompt or "").strip():
            return written
        known, writer, log = self._media_models(what)[0], self.prompt_writer, self.live_log(name, header["round"])
        answers = {}  # by guide: models with the same one share an answer
        for model in names:
            guide = ((known.get(model) or {}).get("guide") or "").strip()
            if not writer or not guide:
                why = ("no `Prompt writer` is chosen in `VISOR.md`" if not writer else
                       f"{self.model_link(model)}'s note says nothing under `## Prompt guide`")
                written[model] = (prompt, f"**Prompt as written,** though `Rewrite prompt` is ticked: {why}.")
                continue
            if guide not in answers:
                self._say_doing(name, f"rewriting the prompt for {self.model_link(model)}")
                livelog.append(log, f"*{time.strftime('%H:%M')}* {self.model_link(writer)} is rewriting the prompt for "
                                    f"{self.model_link(model)}\n")
                # Room for an answer several times the prompt's length: cut short, it would lose what the prompt ends on.
                answers[guide] = prompt_writer.rewrite_prompt(
                    lambda asked: self._ask_writer(writer, asked, keep=WRITER_KEPT, most=max(400, len(prompt))), guide, prompt)
                livelog.append(log, f"*{time.strftime('%H:%M')}* " + (
                    f"it could not be used, as {answers[guide]['problem']}" if answers[guide]["problem"] else
                    f"rewritten: {answers[guide]['text']}") + "\n")
            result = answers[guide]
            if result["problem"]:
                said = (f"**Prompt as written:** {self.model_link(writer)}, the prompt writer, could not rewrite it for this "
                        f"model, as {result['problem']}.")
            else:
                said = f"**Prompt, rewritten by {self.model_link(writer)}:** {result['text']}"
                if result["dropped"]:
                    said += f" *(It may have left out: {', '.join(result['dropped'])}.)*"
            written[model] = (result["text"], said)
        if answers:
            self._unload_models()
            self._say_doing(name, None)
        return written
