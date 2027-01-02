#!/usr/bin/env python3
"""An image, edit or video model's benchmark: what a ticked `Benchmark` box on such a model's note runs
(dispatcher/benchmarks.py queues it and writes it up the same way as a language model's; dispatcher/benchmark_runs.py
keeps what was made, and works out with _picture_left what is still to be).

What it makes of each picture prompt of the kind (grading.picture_prompts) is the owner's choice, in VISOR.md: how many
seeds (`Benchmark seeds`), and three boxes, read again before each thing is made, so that a change reaches a benchmark
that is running:

- `Benchmark in fast mode`: the prompt in the model's fast mode, when it has one.
- `Benchmark in full mode`: the prompt at full quality. A model with only one mode has this one. Both ticked, everything
  fast is made first: the soonest done, for a first look at the model.
- `Benchmark rewritten prompts`: in each mode ticked, the prompt also as VISOR.md's Prompt writer rewrites it for the
  model's `## Prompt guide` (prompt_writer.rewrite_prompt): whether the rewrite helps this model follow prompts. Every
  prompt is rewritten first, before anything is drawn. Left out, and said, while there is no writer or no guide. The
  results show the guide as the writer was given it.

What they no longer ask for stays, in the results and on disk. A model they leave nothing to make for is held: its
benchmark waits, and STATUS.md and its results say why (_picture_held).

Each seed is one unit, and one entry in the record (a shot): made from the prompt as it is worded then, with the model's
settings as they are then, and never again while its file is there. Seed n is always the same seed (SEED + n - 1), so that
one made later, or made again, is the picture it would have been.

Each picture is decoded with the server's fast decoder and timed stage by stage (ComfyUI's own timings). The image
benchmark's pictures are not checked by a vision model: the owner reads them. On the first full picture of a prompt marked
`Improve: yes`, Fix hands and then Finish are run and timed. Everything is kept in the run's folder, which its
gallery shows; each prompt note has a line under `## Samples` with this model's pictures, for comparing models on
the same prompt by eye.

An edit prompt names the picture it starts from (`Picture:`, beside it), and whether the edit should change a part of it
or the whole (`Change:`). Each edit is checked by the vision model, and measured for how much of the picture it changed
(media.picture_change): an edit that changes nothing, or that redraws a picture it was asked to touch up, shows there. A
clip is checked too, on its last frame, and on its first, middle and last for what it should keep; and measured for how
much it moves. There is no Fix hands or Finish for either.
"""

import os
import shutil
import time

import benchmark_page
import grading
import media
import models
import prompt_writer
import server_note
import vision
from dispatcher.benchmark_runs import FROZEN, RETRIES
from dispatcher.notes import copy_in, slug, write_file

NO_WRITER = "no Prompt writer is chosen in VISOR.md"
NO_GUIDE = "the model's note has nothing under `## Prompt guide`"
NOT_TICKED = f"`{server_note.REWRITES}` was not ticked in VISOR.md"
GAP = "…"  # what a benchmark's results show where something is still to come
SEED = 20261130
WRITER_KEPT = 300  # seconds the Prompt writer stays loaded after a rewrite: until the next, which comes straight after
# How many frames of a clip are measured for how much it moves (spread evenly through it).
SAMPLED_FRAMES = 8
VIDEO_ROW_HEAD = ("| Date | Suite | Checks as written | Checks rewritten | Kept | Movement | First to last "
                  "| Seconds a clip | A second of video | Hours | Details |\n|---|---|---|---|---|---|---|---|---|---|---|")
EDIT_ROW_HEAD = ("| Date | Suite | Checks as written | Checks rewritten | Checks fast | Changed, local | Changed, whole "
                 "| Seconds an edit | Hours | Details |\n|---|---|---|---|---|---|---|---|---|---|")
ROW_HEAD = ("| Date | Suite | Seconds a picture | A step | Fix hands | Finish | Hours | Details |\n"
            "|---|---|---|---|---|---|---|---|")
# The versions of a prompt drawn: (key, quality, said as), in the order the results show them.
VERSIONS = (("written", "full", "as written"), ("rewritten", "full", "rewritten"), ("fast", "fast", "as written, fast"),
            ("rewritten fast", "fast", "rewritten, fast"))
SAID = {version: said for version, _, said in VERSIONS}
QUALITY = {version: quality for version, quality, _ in VERSIONS}
REWRITTEN = ("rewritten", "rewritten fast")
# What was asked for before VISOR.md had boxes for it: what a record that does not say was made under.
BEFORE_BOXES = ("written", "rewritten", "fast")
IMPROVE = (("hands", "Fix hands"), ("finish", "Finish"))
DOING = {"image": "drawing", "edit": "editing", "video": "making"}
_AGAIN = "It is tried again after everything else."


def _sum(stages, names):
    return sum((stages or {}).get(n, 0.0) for n in names)


def _same_guide(a, b):
    """Whether two prompt guides say the same, one of them perhaps read back from a results note."""
    return [line.rstrip() for line in (a or "").strip().splitlines()] == [line.rstrip() for line in (b or "").strip().splitlines()]


def _percent(value):
    return "?" if value is None else f"{value}%"


def _seconds(value):
    return "?" if value is None else f"{value} s"


class _NotStarted(media.MediaError):
    """ComfyUI itself did not start: nothing to do with what it was to make."""


class PictureBenchmarks:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    # ── Where what is made goes ──

    @staticmethod
    def _picture_file(home, kind, key, version, n):
        """Where seed n of a version of a prompt goes."""
        folder, ending = ("videos", ".mp4") if kind == "video" else ("pictures", ".png")
        return os.path.join(home, folder, f"{key} {version} seed {n}{ending}")

    @staticmethod
    def _picture_stills(clip):
        """Where a clip's first, middle and last frames go."""
        stem = os.path.join(os.path.dirname(clip), "frames", os.path.splitext(os.path.basename(clip))[0])
        return [f"{stem} {label}.png" for label in ("first", "middle", "last")]

    @staticmethod
    def _picture_improved(home, key, part):
        """Where Fix hands or Finish puts the first picture of a prompt."""
        return os.path.join(home, "pictures", f"{key} {'hands fixed' if part == 'hands' else 'finished'}.png")

    def _picture_latents(self, state):
        """Where the latents Fix hands starts from are kept, until the benchmark is done."""
        return os.path.join(self.state_dir, "bench-latents", slug(self._bench_run(state)))

    # ── What is still to be made ──

    def _picture_can(self, state):
        """What a benchmark's model can be given now, by its note, VISOR.md and what is on this server: {"family", "guide",
        "writer", "fast", "seer": the vision model that checks what is made, "looker": its note's settings}."""
        name, kind = state["model"], state["kind"]
        spec = {"edit": self.media.edit_models, "video": self.media.video_models}.get(kind, self.media.image_models).get(name) or {}
        family = spec.get("kind") or spec.get("family")
        # The image benchmark's pictures are not checked by a vision model; edits and clips are.
        seer, looker = self._picture_seer() if kind != "image" else (None, None)
        return {"family": family, "guide": (spec.get("guide") or "").strip(), "writer": self.prompt_writer, "seer": seer, "looker": looker,
                "fast": bool(spec.get("fast_lora") if kind == "edit" else kind == "image" and spec.get("fast") and family == "sdxl")}

    def _picture_boxes(self):
        """The versions VISOR.md's boxes ask for, of a model that can be given them all, in the order they are made: the
        fast ones first, as they are soonest done."""
        return [version for quality, ticked in (("fast", self.benchmarks_fast), ("full", self.benchmarks_full)) if ticked
                for version in SAID if QUALITY[version] == quality and (version not in REWRITTEN or self.benchmarks_rewritten)]

    def _picture_versions(self, can):
        """The versions VISOR.md's boxes ask for of a model, by what it can be given (_picture_can). One with a single mode
        is at full quality in it."""
        return [version for version in self._picture_boxes() if QUALITY[version] == "full" or can["fast"]]

    def _picture_held(self, state):
        """Why VISOR.md's boxes leave nothing at all to make for a benchmark's model, or None."""
        if self._picture_versions(self._picture_can(state)):
            return None
        return (f"it has no fast mode, and `{server_note.FULL_MODE}` is not ticked in `{server_note.NAME}`" if self.benchmarks_fast else
                f"neither `{server_note.FAST_MODE}` nor `{server_note.FULL_MODE}` is ticked in `{server_note.NAME}`")

    def _picture_seer(self):
        """The vision model that can check pictures now, and its note's settings: looked for once a pass, and once a run."""
        if self.__dict__.get("_bench_seer") is None:
            seer, looker = models.vision(self.model_notes)
            self._bench_seer = (None, None) if seer and self._not_in_ollama([seer], "vision") else (seer, looker)
        return self._bench_seer

    @staticmethod
    def _picture_waits(prompt):
        """Why nothing can be made of a prompt now, or None: the picture it starts from is not there."""
        if prompt["picture"] and not os.path.isfile(prompt["picture"]):
            return f"its picture, `{os.path.basename(prompt['picture'])}`, is not beside the prompt note"
        return None

    @staticmethod
    def _picture_shot(state, key, version, n):
        """What the record has of one seed of a version of a prompt, or {}."""
        return next((shot for shot in state["pictures"].get(f"{key}|{version}") or [] if shot["seed"] == n), {})

    @staticmethod
    def _picture_rewrite_now(state, prompt, can):
        """A prompt's rewriting, when it is of its words as they are now, by the writer and for the guide of now."""
        done = state["rewrites"].get(prompt["name"]) or {}
        return (done if done.get("text") and done.get("source") == prompt["prompt"] and done.get("writer") == can["writer"]
                and _same_guide(done.get("guide"), can["guide"]) else None)

    def _picture_left(self, state, prompts):
        """What is left of an image, edit or video model's benchmark (benchmark_runs.py says what a unit is), in the
        order it is made: every rewriting; each prompt in fast mode and the checks of it; the same in full mode; then Fix
        hands and Finish. Only what VISOR.md's boxes and seeds ask for now."""
        can, kind = self._picture_can(state), state["kind"]
        versions, before_boxes = self._picture_versions(can), state.get("versions", BEFORE_BOXES)
        rewrites, made, improves = [], [], []
        def unit(into, id_, what, key, why, blocked=None):
            if why:
                why = "failed" if blocked in state["failed"] else why  # it is not there for the same reason
                into.append({"id": id_, "what": what, "key": key, "why": why, "blocked": blocked})
            return why
        prompts = [prompt for prompt in prompts if not self._picture_waits(prompt)]
        for quality in dict.fromkeys(QUALITY[version] for version in versions):
            for prompt, version in [(p, v) for p in prompts for v in versions if QUALITY[v] == quality]:
                key = prompt["name"]
                rewriting = f"{key}|rewrite" if version in REWRITTEN else None
                if rewriting and (not can["guide"] or not can["writer"] or (state["rewrites"].get(key) or {}).get("unusable")):
                    continue
                shots = state["pictures"].get(f"{key}|{version}")
                asks = prompt["checks"] or kind == "video" and prompt["keeps"]
                seeds = range(1, self.benchmark_seeds + 1)
                due = {n: self._bench_why(state, f"{key}|{version}|{n}", key,
                                          self._picture_shot(state, key, version, n).get("file"), bool(shots),
                                          version in before_boxes) for n in seeds}
                if any(f"{key}|{version}|{n}" in state["failed"] for n in seeds):
                    due = {n: why and "failed" for n, why in due.items()}  # it stopped there, before the seeds after it
                waits = None
                if rewriting and any(due.values()) and not self._picture_rewrite_now(state, prompt, can):
                    waits = rewriting
                    if not any(u["id"] == rewriting for u in rewrites):  # one rewriting, for both modes
                        unit(rewrites, rewriting, "rewrite", key, next(why for why in due.values() if why))
                for n in seeds:
                    unit(made, f"{key}|{version}|{n}", "thing", key, due[n], waits)
                for n in seeds:
                    shot, still = self._picture_shot(state, key, version, n), None
                    if due[n]:
                        continue
                    if kind == "video":
                        frames, id_ = shot.get("frames") or [], f"{key}|{version}|{n}|stills"
                        lost = next((f for f in frames if not self._bench_there(f)), None)
                        if unit(made, id_, "stills", key, self._bench_why(state, id_, key, lost or bool(frames))):
                            still = id_
                    if shot.get("unseen") and can["seer"] and asks:
                        id_ = f"{key}|{version}|{n}|checks"
                        unit(made, id_, "checks", key, self._bench_why(state, id_, key, None), still)
        # On the first full picture as written, which is made before them.
        for prompt in prompts if kind == "image" and "written" in versions and can["family"] in media.IMPROVES else []:
            if prompt["improve"]:
                key = prompt["name"]
                before = next((u["id"] for u in made if u["id"] == f"{key}|written|1"), None)
                for part, _ in IMPROVE:
                    id_, done = f"{key}|{part}", (state["improved"].get(key) or {}).get(part) or {}
                    if unit(improves, id_, part, key, self._bench_why(state, id_, key, done.get("file"), was="written" in before_boxes),
                            before):
                        before = id_
        return rewrites + made + improves

    def _picture_work(self, state, quality):
        """How much work a picture or an edit is in a mode, by its model's note: its steps, each twice the work with a CFG
        above 1. None when nothing says."""
        options = {"model": state["model"], "prompt": "-", "quality": quality}
        try:
            spec = (media.edit_spec(options, self.media.edit_models) if state["kind"] == "edit" else
                    media.image_spec(options, self.media.image_models))
        except media.MediaError:
            return None
        return spec["steps"] * (2 if spec["cfg"] > 1 else 1)

    def _picture_pace(self, state, unit):
        """How long a unit is likely to take, in seconds, or None."""
        what = unit["what"]
        if what == "thing":
            version = unit["id"].split("|")[1]
            def of(versions):
                return [shot for v in versions for shot in self._picture_every(state, v) if shot.get("seconds") is not None]
            alike = of([version]) or of(v for v in SAID if QUALITY[v] == QUALITY[version])
            took = [shot["seconds"] for shot in alike]
            other = [] if alike else of(SAID)
            if other:
                # None made in this mode yet: from the other's, by how much more or less there is to sample.
                works = [self._picture_work(state, quality) for quality in (QUALITY[version], {"fast": "full", "full": "fast"}[QUALITY[version]])]
                times = works[0] / works[1] if all(works) else 1
                for shot in other:
                    sampling = shot["sampling"] if shot.get("sampling") is not None else shot["seconds"]
                    took.append(shot["seconds"] - sampling + sampling * times)
        elif what == "rewrite":
            took = [r["seconds"] for r in state["rewrites"].values() if r.get("seconds") is not None]
        else:
            took = [made[what]["seconds"] for made in state["improved"].values() if (made.get(what) or {}).get("seconds") is not None]
        return sum(took) / len(took) if took else None

    # ── The job ──

    def _picture_go(self, state, home, owner, prompts):
        """Everything left of the benchmark, a unit at a time, into the record. Stopped, media.Stopped or game.Stopped is
        raised, and what it was at is done again when it goes on."""
        self._bench_seer = None
        can, kind = self._picture_can(state), state["kind"]
        state.update(seer=can["seer"], guide=can["guide"], waits={p["name"]: self._picture_waits(p) for p in prompts if self._picture_waits(p)})
        def rewriting():
            """Who rewrites its prompts, if anyone: VISOR.md's box may change as it runs."""
            state.update(rewriting=self.benchmarks_rewritten, writer=can["writer"] if can["guide"] and self.benchmarks_rewritten else None)
        rewriting()
        named = {p["name"]: p for p in prompts}
        self._bench_progress(state)
        # An image benchmark's one ComfyUI server: PyTorch and the checkpoint load once, not once a version.
        comfy, job, tried = None, os.path.join(self.media.work, f"bench-{slug(state['model'])}"), 0
        def put_away():
            nonlocal comfy
            if comfy is not None:
                comfy.__exit__(None, None, None)
                comfy = None
                shutil.rmtree(job, ignore_errors=True)
        try:
            while True:
                self._bench_look(state)  # what is left goes by VISOR.md as it is now
                rewriting()
                units = self._bench_open(state, self._picture_left(state, prompts))
                if not units:
                    break
                self._bench_may_go_on(state)
                unit = units[0]
                prompt, tries = named[unit["key"]], self._bench_tries(state, unit)
                if comfy is not None and (unit["what"] != "thing" or tries != tried or not comfy.alive()):
                    # Its memory is wanted by what comes now; or it failed, or may be why something did.
                    put_away()
                try:
                    if unit["what"] == "thing":
                        # A version's seeds one after another, on one start of ComfyUI.
                        together = [unit]
                        for other in units[1:]:
                            if self._picture_after(together[-1]["id"], other["id"]):
                                together.append(other)
                        if kind == "image" and comfy is None:
                            tried = tries
                            comfy = self._picture_comfy(state["model"], job)
                        self._picture_draw(state, prompt, together, can, home, owner, prompts, comfy, job)
                    else:
                        self._bench_doing(owner, self._picture_doing(state, unit, prompts))
                        if unit["what"] == "rewrite":
                            self._picture_rewrite(state, prompt, can)
                        elif unit["what"] in ("hands", "finish"):
                            self._picture_improve(state, prompt, unit["what"], home)
                        else:
                            _, version, n, _ = unit["id"].split("|")
                            shot = self._picture_shot(state, unit["key"], version, int(n))
                            if unit["what"] == "stills":
                                self._picture_still(state, shot, self._picture_file(home, kind, unit["key"], version, int(n)))
                            else:
                                self._picture_check(shot, prompt, can, kind)
                        self._bench_did(state, unit["id"])
                except _NotStarted as error:
                    # Nothing to do with this one: each that ComfyUI was needed for now has failed as often.
                    for other in units:
                        if other["what"] == "thing":
                            self._bench_missed(state, other["id"], error)
                except (media.MediaError, vision.VisionError, OSError) as error:  # media.Stopped among them
                    if self.stop.why:
                        raise media.Stopped("stopped")
                    self._bench_missed(state, getattr(error, "unit", unit["id"]), error)
                self._bench_progress(state)
        finally:
            put_away()
        shutil.rmtree(self._picture_latents(state), ignore_errors=True)

    @staticmethod
    def _picture_after(one, other):
        """Whether a unit is the next seed of the same version as another."""
        one, other = one.split("|"), other.split("|")
        return len(other) == len(one) == 3 and other[:2] == one[:2] and int(other[2]) == int(one[2]) + 1

    def _picture_doing(self, state, unit, prompts):
        """What STATUS.md says is being made."""
        key, what = unit["key"], unit["what"]
        if what == "thing":
            _, version, n = unit["id"].split("|")
            said = f"{DOING[state['kind']]} `{key}` {SAID[version]}, seed {n}"
        elif what in ("stills", "checks"):
            version = unit["id"].split("|")[1]
            said = f"{'taking the still frames of' if what == 'stills' else 'checking'} `{key}` {SAID[version]}"
        else:
            said = {"rewrite": "rewriting the prompt", "hands": "timing Fix hands on", "finish": "timing Finish on"}[what] + f" `{key}`"
        after = [u for u in self._picture_left(state, prompts) if u["id"] != unit["id"]]
        things = [u for u in after if u["what"] in ("thing", "hands", "finish")]
        if not things:
            return said
        takes = self._bench_takes(state, after)
        return f"{said} — {self._bench_things(state, things)} to go after it" + ("" if takes is None else f", {benchmark_page.about(takes)}")

    def _picture_comfy(self, name, job):
        """The one ComfyUI an image benchmark draws on, started."""
        shutil.rmtree(job, ignore_errors=True)
        os.makedirs(job)
        try:
            base = media.image_spec({"model": name, "prompt": "-", "quality": "full"}, self.media.image_models, self.media.default_image)
            with self.stop.ending(lambda: media.stop(job)):
                return media.comfy_server(self.media, job, base).__enter__()
        except media.MediaError as error:
            shutil.rmtree(job, ignore_errors=True)
            if self.stop.why:
                raise
            raise _NotStarted(str(error))

    def _picture_rewrite(self, state, prompt, can):
        """A prompt rewritten for the model's prompt guide. The Prompt writer stays loaded for the next: they are all
        rewritten before anything is drawn, and it has the memory to itself, as the drawing has after it."""
        key, began = prompt["name"], time.time()
        done = prompt_writer.rewrite_prompt(lambda asked: self._ask_writer(can["writer"], asked, keep=WRITER_KEPT), can["guide"],
                                            prompt["prompt"])
        if not done["asked"]:
            raise media.MediaError(done["problem"])
        was = state["rewrites"].get(key)
        earlier = (was.pop("earlier", []) + [was]) if was else []
        # An answer that cannot be used is the writer's result: said, and not asked for again.
        state["rewrites"][key] = {"text": None if done["problem"] else done["text"], "dropped": done["dropped"],
                                  "source": prompt["prompt"], "writer": can["writer"], "writer_thinking": self.language[can["writer"]]["thinking"],
                                  "guide": can["guide"], "made": time.time(),
                                  "seconds": round(time.time() - began, 1),
                                  **({"unusable": done["problem"]} if done["problem"] else {}),
                                  **({"earlier": earlier} if earlier else {})}

    def _picture_draw(self, state, prompt, units, can, home, owner, prompts, comfy, shared):
        """Some seeds of one version of a prompt, one after another: drawn, or for an edit model made from the prompt's
        picture. Each is kept, and in the results, as it is made, without waiting for the others. comfy: a server kept
        warm to draw against, in the job folder `shared`; else ComfyUI is started for these."""
        key, version, first = units[0]["id"].split("|")
        name, kind, first = state["model"], state["kind"], int(first)
        text = prompt["prompt"] if version not in REWRITTEN else self._picture_rewrite_now(state, prompt, can)["text"]
        options = {"model": name, "prompt": text, "quality": QUALITY[version], "seed": str(SEED + first - 1),
                   "count": str(len(units))}
        size = grading.picture_size(prompt["size"], can["family"]) if kind == "image" else None
        options.update({"size": size} if size else {})
        options.update({"seconds": prompt["seconds"]} if kind == "video" and prompt["seconds"] else {})
        self._bench_doing(owner, self._picture_doing(state, units[0], prompts))
        # The Prompt writer and the vision model leave the graphics card to the drawing: one left loaded there beside
        # ComfyUI ran it out of memory, and a picture failed.
        self._unload_models()
        job = shared if comfy is not None else os.path.join(self.media.work, f"bench-{slug(name)}-{slug(key)}-{slug(version)}")
        if comfy is None:
            shutil.rmtree(job, ignore_errors=True)
            os.makedirs(job)
        settings, marks, ready = self._bench_settings(state), [time.time()], []
        def finished(path, seed, n):
            """One is made: put where the results already look for it."""
            marks.append(time.time())
            unit, target = units[n - 1]["id"], self._picture_file(home, kind, key, version, first + n - 1)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            copy_in(path, target)
            shot = {"seed": first + n - 1, "file": self._bench_rel(target), "text": text, "tests": prompt["tests"],
                    "size": f"{spec['width']}x{spec['height']}" if spec.get("width") else "its picture's size",
                    "steps": spec.get("steps"), "seconds": round(marks[-1] - marks[-2], 1), "made": marks[-1],
                    "settings": settings}
            if kind == "image":
                shot.update(sampling=round(_sum(dict(comfy.stages), media.SAMPLING), 1),
                            decoding=round(_sum(dict(comfy.stages), media.DECODING), 1))
            elif prompt["checks"] or kind == "video" and prompt["keeps"]:
                shot["unseen"] = True  # until the vision model has looked at it
            if prompt["picture"]:
                shot["source"] = self._bench_rel(prompt["picture"])
            if kind == "edit":
                shot.update(change=prompt["change"], changed=media.picture_change(self.media, prompt["picture"], target))
            if kind == "video":
                shot.update(length=spec.get("seconds"), fps=spec.get("fps"))
                try:
                    self._picture_still(state, shot, target, path)
                except media.MediaError as error:
                    if not self.stop.why:
                        self._bench_missed(state, unit + "|stills", error)
            self._picture_keep(state, key, version, shot)
            self._bench_did(state, unit)
            self._bench_progress(state)
            self._bench_look(state)
            if state["frozen"] and not self._bench_by_hand:
                self.stop.now(FROZEN)  # this one is done, and none is begun after it
            elif n < len(units):
                if any(u["id"] == units[n]["id"] for u in self._picture_left(state, prompts)):
                    self._bench_doing(owner, self._picture_doing(state, units[n], prompts))
                else:
                    media.enough(job)  # VISOR.md no longer asks for the next seed: on to what it does ask for
        def latent(path, seed, n, spec):
            """What the first picture as written was decoded from: Fix hands starts from it."""
            if prompt["improve"] and version == "written" and first + n - 1 == 1:
                saved = os.path.join(self._picture_latents(state), f"{slug(key)}.latent")
                os.makedirs(os.path.dirname(saved), exist_ok=True)
                shutil.copyfile(path, saved)
                self._picture_shot(state, key, version, 1)["latent"] = saved
        try:
            spec = {"edit": lambda: media.edit_spec(options, self.media.edit_models, self.media.default_edit),
                    "video": lambda: media.video_spec(options, self.media.video_models, self.media.default_video),
                    "image": lambda: media.image_spec(options, self.media.image_models, self.media.default_image)}[kind]()
            with self.stop.ending(lambda: media.stop(job)):
                try:
                    if kind == "edit":
                        media.edit(self.media, options, [prompt["picture"]], job, on_ready=ready.append, on_image=finished)
                    elif kind == "video":
                        media.video(self.media, options, job, start=prompt["picture"], on_ready=ready.append, on_video=finished)
                    else:
                        media.generate(self.media, options, job, on_ready=ready.append, on_image=finished, on_latent=latent,
                                       server=comfy)
                except media.MediaError as error:  # media.Stopped among them
                    if not ready and not self.stop.why:
                        raise _NotStarted(str(error))
                    raise
        except (media.MediaError, OSError) as error:
            error.unit = units[min(len(marks), len(units)) - 1]["id"]  # those before it were made, and are kept
            raise
        finally:
            if comfy is None:
                shutil.rmtree(job, ignore_errors=True)
        if self.stop.why:
            raise media.Stopped("stopped")
        media.go_on(job)

    @staticmethod
    def _picture_keep(state, key, version, shot):
        """Put a picture in the record, in place of the one of its seed that was there. What was made of that one, by Fix
        hands and Finish, goes with it when this is not the same picture again."""
        shots = state["pictures"].setdefault(f"{key}|{version}", [])
        was = next((s for s in shots if s["seed"] == shot["seed"]), None)
        shots[:] = sorted([s for s in shots if s is not was] + [shot], key=lambda s: s["seed"])
        if (was and (version, shot["seed"]) == ("written", 1)
                and (was.get("text"), was.get("settings") or shot["settings"]) != (shot["text"], shot["settings"])):
            state["improved"].pop(key, None)

    def _picture_still(self, state, shot, target, made=None):
        """Take a clip's first, middle and last frames, and measure how much it moves, by frames spread evenly through it:
        how much each differs from the one before (does it move?), and the last from the first (does it hold together?).
        target: where the clip is kept by its name; made: the clip in its job's folder, as it was just made."""
        job = os.path.dirname(made) if made else os.path.join(self.media.work, f"bench-{slug(state['model'])}-stills")
        if not made:
            shutil.rmtree(job, ignore_errors=True)
            os.makedirs(job)
        try:
            with self.stop.ending(lambda: media.stop(job)):
                frames = media.clip_frames(self.media, made or os.path.join(self.tasks, shot["file"]), job)
            picked = ([frames[round(i * (len(frames) - 1) / (SAMPLED_FRAMES - 1))] for i in range(SAMPLED_FRAMES)]
                      if len(frames) > 1 else frames)
            if "movement" not in shot:
                steps = [media.picture_change(self.media, a, b) for a, b in zip(picked, picked[1:])]
                steps = [c for c in steps if c is not None]
                shot["movement"] = round(sum(steps) / len(steps), 1) if steps else None
                shot["drift"] = media.picture_change(self.media, picked[0], picked[-1])
            stills = self._picture_stills(target)
            os.makedirs(os.path.dirname(stills[0]), exist_ok=True)
            for still, frame in zip(stills, (picked[0], picked[len(picked) // 2], picked[-1])):
                copy_in(frame, still)
            shot["frames"] = [self._bench_rel(still) for still in stills]
        finally:
            if not made:
                shutil.rmtree(job, ignore_errors=True)

    def _picture_check(self, shot, prompt, can, kind):
        """Ask the vision model each of a prompt's questions of what was made. A clip's checks are of where it arrives, its
        last frame; what it keeps, of its first, middle and last: a keep holds only when it holds on all three."""
        def ask(picture, questions):
            return vision.check(self.ollama, can["looker"], os.path.join(self.tasks, picture), questions, self.stop) if questions else []
        found = {"questions": prompt["checks"], "checks": ask(shot["frames"][-1] if kind == "video" else shot["file"], prompt["checks"])}
        if kind == "video" and prompt["keeps"]:
            each = [ask(frame, prompt["keeps"]) for frame in shot["frames"]]
            found.update(keep_questions=prompt["keeps"], keeps=[all(marks) for marks in zip(*each)])
        shot.update(found, seer=can["seer"], seer_thinking=can["looker"]["thinking"])
        shot.pop("unseen", None)

    def _picture_improve(self, state, prompt, part, home):
        """Fix hands or Finish, on the first picture as written, each timed on its own: Finish on what Fix hands made."""
        name, key = state["model"], prompt["name"]
        drawn = self._picture_shot(state, key, "written", 1)
        done = state["improved"].setdefault(key, {})
        source = os.path.join(self.tasks, done["hands"]["file"] if part == "finish" else drawn["file"])
        latent = drawn.get("latent")
        kept = ({source: (latent, dict(zip(("width", "height"), map(int, drawn["size"].split("x"))), model=name))}
                if part == "hands" and latent and os.path.exists(latent) else None)
        job = os.path.join(self.media.work, f"bench-{slug(name)}-{slug(key)}-{part}")
        shutil.rmtree(job, ignore_errors=True)
        os.makedirs(job)
        self._unload_models()
        began = time.time()
        try:
            with self.stop.ending(lambda: media.stop(job)):
                result = media.improve(self.media, {"model": name, "prompt": drawn["text"], "seed": str(SEED)}, [source], job,
                                       hands=part == "hands", finish=part == "finish", latents=kept)
            ((_, made),) = result["files"]
            target = self._picture_improved(home, key, part)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            copy_in(made, target)
        finally:
            shutil.rmtree(job, ignore_errors=True)
        done[part] = {"file": self._bench_rel(target), "seconds": round(time.time() - began, 1), "made": time.time(),
                      "said": result["notes"][0] if result.get("notes") else "", "settings": self._bench_settings(state)}

    # ── Written up ──

    @staticmethod
    def _picture_every(state, version=None):
        """Every picture, edit or clip there is, of one version or of all."""
        return [shot for drawn, shots in state["pictures"].items() if version is None or drawn.endswith("|" + version) for shot in shots]

    def _picture_tally(self, state, version, marks="checks"):
        """(checks passed, checks asked) of one version over every prompt; or with marks `keeps`, keeps held and asked."""
        said = [mark for shot in self._picture_every(state, version) for mark in shot.get(marks) or []]
        return sum(1 for mark in said if mark), len(said)

    @staticmethod
    def _picture_by_test(state):
        """{what a prompt tests: {version: (passed, asked)}}, every check and keep counted, in the prompts' order: the
        summary by flaw. A prompt with no `Tests:` line counts under its own name."""
        found = {}
        for drawn, shots in sorted(state["pictures"].items()):
            key, version = drawn.split("|")
            for shot in shots:
                said = (shot.get("checks") or []) + (shot.get("keeps") or [])
                if said:
                    held = found.setdefault(shot.get("tests") or key, {})
                    passed, asked = held.get(version, (0, 0))
                    held[version] = (passed + sum(1 for mark in said if mark), asked + len(said))
        return found

    def _picture_mean(self, state, field, version="written"):
        values = [shot[field] for shot in self._picture_every(state, version) if shot.get(field) is not None]
        return round(sum(values) / len(values), 1) if values else None

    @staticmethod
    def _picture_failures(state):
        """What could not be made: [(the prompt, what, why)], a version's seeds together. A run with any is not comparable,
        total for total, with one without: the row says how many."""
        found = {}
        for unit, why in state["failed"].items():
            key, *rest = unit.split("|")
            what = (SAID.get(rest[0]) or {"rewrite": "rewritten", "hands": "Fix hands", "finish": "Finish"}.get(rest[0], rest[0]))
            what = {"stills": "the still frames ", "checks": "the checks "}.get(rest[2] if len(rest) > 2 else "", "") + what
            found.setdefault((key, what), why)
        return [(key, what, why) for (key, what), why in sorted(found.items())]

    def _picture_changed(self, state, change, version="written"):
        """The mean of how much the edits as written meant to change `local` or `whole` changed, or None."""
        values = [shot["changed"] for shot in self._picture_every(state, version)
                  if shot.get("change") == change and shot.get("changed") is not None]
        return round(sum(values) / len(values), 1) if values else None

    def picture_row(self, state, details):
        """The benchmark's row on the model's note. Its numbers are of the full mode; while nothing was made in it, those
        of the fast mode, each marked `fast`."""
        plain = "fast" if self._picture_every(state, "fast") and not self._picture_every(state, "written") else "written"
        written = self._picture_every(state, plain)
        def marked(said):
            return f"{said} fast" if plain == "fast" and said not in ("-", "?") else said
        def tally(version, marks="checks"):
            passed, asked = self._picture_tally(state, version, marks)
            return f"{passed}/{asked}" if asked else "-"
        def percent(value):
            return marked("-" if value is None else f"{value}%")
        def improved(part):
            took = next((made[part]["seconds"] for made in state["improved"].values() if made.get(part)), None)
            return (f"{took} s" if took is not None else
                    "could not" if any(unit.endswith("|" + part) for unit in state["failed"]) else "-")
        each = self._picture_mean(state, "seconds", plain)
        rewritten = tally("rewritten")
        if rewritten == "-" and tally("rewritten fast") != "-":
            rewritten = f"{tally('rewritten fast')} fast"
        begins = f"| {state['stamp']} | {self._bench_suite_said(state)} "
        ends = f"| {round(state['worked'] / 3600, 1)} | {self.link(details, 'details')} |"
        if state["kind"] == "video":
            lengths = [shot["length"] for shot in written if shot.get("length")]
            per = round(each / (sum(lengths) / len(lengths)), 1) if each and lengths else None
            return (begins + f"| {tally('written')} | {rewritten} | {tally('written', 'keeps')} "
                    f"| {percent(self._picture_mean(state, 'movement'))} | {percent(self._picture_mean(state, 'drift'))} "
                    f"| {_seconds(each)} | {_seconds(per)} " + ends)
        if state["kind"] == "edit":
            return (begins + f"| {tally('written')} | {rewritten} | {tally('fast')} "
                    f"| {percent(self._picture_changed(state, 'local', plain))} | {percent(self._picture_changed(state, 'whole', plain))} "
                    f"| {marked(_seconds(each))} " + ends)
        steps = [shot["sampling"] / shot["steps"] for shot in written if shot.get("sampling") and shot.get("steps")]
        step = f"{sum(steps) / len(steps):.1f} s" if steps else "?"
        return begins + f"| {marked(_seconds(each))} | {marked(step)} | {improved('hands')} | {improved('finish')} " + ends

    @staticmethod
    def _picture_guides(state, coming):
        """The model's prompt guide, folded, exactly as the Prompt writer was given it. More than one only when the note's
        guide changed between what was made: then each says which prompts it was given with. coming: the prompts still to
        be rewritten."""
        given = {}
        for key, rewrite in sorted(state["rewrites"].items()):
            for done in [*(rewrite.get("earlier") or []), rewrite]:
                if done.get("guide") and key not in given.setdefault(done["guide"], []):
                    given[done["guide"]].append(key)
        if state.get("writer") and state.get("guide") and coming:
            given[state["guide"]] = sorted({*given.get(state["guide"], []), *coming})
        lines = []
        for guide, keys in given.items():
            which = f", for {', '.join(f'`{key}`' for key in keys)}" if len(given) > 1 else ""
            lines += [f"> [!quote]- The prompt guide, as the Prompt writer was given it{which}",
                      *(f"> {line}".rstrip() for line in guide.splitlines()), ""]
        return lines

    def picture_details(self, state, now=None):
        """The results of an image, edit or video model's benchmark, from under the owner's notes down, as lines. While it
        is not over, what is to come is in it too, as a gap (GAP), or as a file that is not there yet."""
        kind = state["kind"]
        prompts, left = self._bench_coming(state, now)
        planned, coming, again = {p["name"]: p for p in prompts}, set(), set()
        named = {**{p["name"]: p for p in self.benchmark_prompts(kind)}, **planned}
        for unit in left:
            key, *rest = unit["id"].split("|")
            there = (self._picture_shot(state, key, rest[0], int(rest[1])) if unit["what"] == "thing" else
                     (state["improved"].get(key) or {}).get(rest[0]) if unit["what"] in ("hands", "finish") else None)
            if unit["id"] in state["failed"]:
                again |= {unit["id"]} if self._bench_tries(state, unit) <= RETRIES else set()
            elif not there:
                coming.add(unit["id"])
        def to_come(key, version):
            """The seeds of a version of a prompt still to be made."""
            return [int(unit.split("|")[2]) for unit in sorted(coming) if unit.startswith(f"{key}|{version}|") and unit.count("|") == 2]
        def awaited(version="written", having=None):
            return any(to_come(key, version) and (not having or p[having]) for key, p in planned.items())
        def named_with(level, name):
            return self.model_link(name) + (f" (thinking: {level})" if level else "")
        seers = list(dict.fromkeys(named_with(shot.get("seer_thinking"), shot["seer"]) for shot in self._picture_every(state)
                                   if shot.get("seer")))
        seers = seers or [self.model_link(seer) for seer in [state.get("seer")] if seer]
        writers = list(dict.fromkeys(named_with(done.get("writer_thinking"), done["writer"]) for r in state["rewrites"].values()
                                     for done in [*(r.get("earlier") or []), r] if done.get("writer")))
        writers = writers or [self.model_link(writer) for writer in [state.get("writer")] if writer]
        lines = [f"Pictures suite version {state['suite']}, seeds {SEED} and on. The model's settings are those of its note "
                 f"({self.model_link(state['model'])}), decoded with the server's "
                 + (f"{state['decoder']} decoder"
                    + (", and what was added since with its fast one. " if any(s.get("settings") for s in self._picture_every(state)) else ". ")
                    if state.get("decoder") else "fast decoder. ")
                 + ("" if kind == "image" and not seers else
                    f"The checks were answered by {' and '.join(seers)}, a vision model, which can be wrong: "
                    "look at the pictures. " if seers else "There was no vision model, so nothing was checked. ")
                 + (f"Prompts were rewritten by {' and '.join(writers)}, the Prompt writer, for the model's "
                    "prompt guide." if writers else "No prompt was rewritten: "
                    + f"{NOT_TICKED if not state.get('rewriting', True) else NO_WRITER if state.get('guide') else NO_GUIDE}."), "",
                 *self._picture_guides(state, [key for key in planned if any(to_come(key, version) for version in REWRITTEN)]),
                 "## In all", ""]
        lines += self._picture_in_all(state, planned, awaited, to_come)
        lines += self._picture_table(state, planned if seers else {}, to_come)
        first = next((shot["settings"] for shot in sorted(self._picture_every(state), key=lambda s: s.get("made") or 0)
                      if shot.get("settings")), None)
        keys = {drawn.split("|")[0] for drawn in state["pictures"]} | set(state["waits"]) | {unit.split("|")[0] for unit in state["failed"]}
        for key in sorted(keys | {unit.split("|")[0] for unit in coming}):
            prompt = named.get(key)
            lines += ["", f"## {key}", ""]
            source = next((shot["source"] for version in SAID for shot in state["pictures"].get(f"{key}|{version}") or [] if shot.get("source")),
                          self._bench_rel(prompt["picture"]) if prompt and prompt["picture"] else None)
            if kind == "edit" and self._bench_there(source):
                lines += [f"From: ![[{source}|300]]", ""]
            if key in state["waits"]:
                lines += [f"**As written**: `{prompt['prompt']}`", ""] if prompt else []
                lines += [f"Not made yet: {state['waits'][key]}.", ""]
            for version in SAID:
                lines += self._picture_version(state, key, version, first, prompt, to_come(key, version), coming, again)
            for part, said in IMPROVE:
                made, unit = (state["improved"].get(key) or {}).get(part), f"{key}|{part}"
                on = f"**{said}** on the first picture as written"
                if made:
                    other = self._bench_other_settings(state, first, made.get("settings")) if made.get("settings") else None
                    lines += [f"{on}, {made['seconds']} s" + (f" ({made['said']})" if made.get("said") else "") + ":", "",
                              f"![[{made['file']}|300]]", ""]
                    lines += [f"Made {benchmark_page.when([made['made']])}.", ""] if made.get("made") else []
                    lines += [other, ""] if other else []
                elif unit in coming:
                    file = self._bench_rel(self._picture_improved(self._bench_home(state), key, part))
                    lines += [f"{on}: {GAP}", "", f"![[{file}|300]]", ""]
                if unit in state["failed"]:
                    lines += [f"{said} could not run: {state['failed'][unit]}", "", *([_AGAIN, ""] if unit in again else [])]
        return lines

    def _picture_in_all(self, state, planned, awaited, to_come):
        """The lines under `## In all`: what the pictures come to, together."""
        kind, lines = state["kind"], []
        thing = {"image": "A picture", "edit": "An edit", "video": "A clip"}[kind]
        missing = self._picture_failures(state)
        if missing:
            lines.append(f"- **{len(missing)} could not be made**, so what is said here is of fewer pictures than in a run where all "
                         "were: " + "; ".join(f"`{key}` {what}" for key, what, _ in missing) + ". Why is said under each.")
        for version, said in SAID.items():
            passed, asked = self._picture_tally(state, version)
            if asked:
                lines.append(f"- Checks passed {said}: {passed} of {asked}.")
            elif kind != "image" and state.get("seer") and awaited(version, "checks"):
                lines.append(f"- Checks passed {said}: {GAP}")
        each, fast = self._picture_mean(state, "seconds"), self._picture_mean(state, "seconds", "fast")
        if each is not None:
            sampling, decoding = self._picture_mean(state, "sampling"), self._picture_mean(state, "decoding")
            lines.append(f"- {thing} as written took {each} s on average"
                         + ("" if kind == "image" else ", ComfyUI's start included in the first of each prompt")
                         + (f"; sampling {sampling} s and decoding {decoding} s of it" if None not in (sampling, decoding) else "") + ".")
        elif awaited():
            lines.append(f"- {thing} as written took: {GAP}")
        if fast is not None or awaited("fast"):
            lines.append(f"- In fast mode: {GAP if fast is None else f'{fast} s a picture.'}")
        if kind == "edit":
            plain = "written" if each is not None or awaited() else "fast"
            for change, meant in (("local", "a part of the picture"), ("whole", "the whole picture")):
                found = self._picture_changed(state, change, plain)
                if found is not None:
                    lines.append(f"- The edits meant to change {meant} changed {found}% of it on average, {SAID[plain]}: near 0 is an "
                                 "edit that did nothing, near 100 a picture drawn afresh.")
                elif any(to_come(key, plain) and p["change"] == change for key, p in planned.items()):
                    lines.append(f"- The edits meant to change {meant} changed: {GAP}")
        if kind == "video":
            held, kept = self._picture_tally(state, "written", "keeps")
            if kept:
                lines.append(f"- What the clips as written had to keep on their first, middle and last frames held {held} times of {kept}.")
            elif state.get("seer") and awaited(having="keeps"):
                lines.append(f"- What the clips as written had to keep held: {GAP}")
            movement = self._picture_mean(state, "movement")
            if movement is not None:
                lines.append(f"- Movement: {movement}% between frames on average (near 0, a clip that hardly moves); first to last "
                             f"frame: {_percent(self._picture_mean(state, 'drift'))} (very high on a short clip, one that falls apart).")
            elif awaited():
                lines.append(f"- Movement, and first to last frame: {GAP}")
        return lines

    def _picture_table(self, state, planned, to_come):
        """`## By what it tests`: the checks passed for each thing the prompts test. planned: the prompts whose checks are to
        be asked."""
        asking = {}  # what each planned prompt with checks tests, and the versions of it still to come
        for key, p in planned.items():
            if (p["checks"] or p["keeps"]) and any(to_come(key, version) for version in SAID):
                asking.setdefault(p["tests"] or key, set()).update(version for version in SAID if to_come(key, version))
        by_test = {**{tests: {} for tests in asking}, **self._picture_by_test(state)} if state["kind"] != "image" else {}
        if not by_test:
            return []
        shown = [version for version in SAID if any(version in found for found in [*by_test.values(), *asking.values()])]
        lines = ["", "## By what it tests", "", "| Tests | " + " | ".join(SAID[v].capitalize() for v in shown) + " |",
                 "|---|" + "---|" * len(shown)]
        for tests, found in by_test.items():
            cells = [f"{found[v][0]}/{found[v][1]}" if v in found else GAP if v in asking.get(tests, ()) else "-" for v in shown]
            lines.append(f"| {tests} | " + " | ".join(cells) + " |")
        return lines

    def _picture_version(self, state, key, version, first, prompt, seeds, coming, again):
        """One version of a prompt in the results: the pictures there are, those made alike together; what could not be
        made; and what is still to come (seeds), laid out as it will be, each picture under the name it will have."""
        shots, groups, lines, said = state["pictures"].get(f"{key}|{version}") or [], [], [], SAID[version].capitalize()
        rewrite = state["rewrites"].get(key) or {}
        def alike(shot):
            return [shot.get(field) for field in ("text", "size", "steps", "settings", "change", "length", "fps")]
        def asked(shot):
            return (shot["questions"], shot.get("keep_questions")) if "questions" in shot or "keep_questions" in shot else None
        for shot in shots:
            group = next((g for g in groups if alike(g[0]) == alike(shot)
                          and (not asked(shot) or all(asked(s) in (None, asked(shot)) for s in g))), None)
            if group:
                group.append(shot)
            else:
                groups.append([shot])
        def heading(numbers, text, alone):
            """The line a set of pictures begins with: which, and the prompt they were made from."""
            took = next((done.get("seconds") for done in [rewrite, *(rewrite.get("earlier") or [])] if done.get("text") == text), None)
            which = "" if alone and numbers == list(range(1, len(numbers) + 1)) else f", {benchmark_page.seeds_said(numbers)}"
            return (f"**{said}**{which}: " + (f"`{text}`" if text else GAP)
                    + (f" (rewritten in {took} s)" if version in REWRITTEN and text and took is not None else ""))
        def shown(files):
            return " ".join(f"![[{file}|300]]" for file in files)
        def stills(n, frames):
            return ["", f"Seed {n}, first, middle and last frames: " + " ".join(f"![[{frame}|160]]" for frame in frames)]
        for group in groups:
            one = group[0]
            lines += [heading([shot["seed"] for shot in group], one.get("text"), len(groups) == 1 and not seeds), "",
                      shown(shot["file"] for shot in group)]
            for shot in group:
                lines += stills(shot["seed"], shot["frames"]) if shot.get("frames") else []
            if any("movement" in shot for shot in group):
                lines += ["", "Movement " + ", ".join(_percent(shot.get("movement")) for shot in group) + "; first to last "
                          + ", ".join(_percent(shot.get("drift")) for shot in group)
                          + f"; {one.get('length')} s at {one.get('fps')} frames a second."]
            sampling = [shot.get("sampling") for shot in group]
            # (one made before another of its set failed, by an earlier visor, is only there: it kept no more of it)
            lines += ["", *([] if not one.get("size") else [
                      f"{one['size']}, {one.get('steps')} steps: " + ", ".join(_seconds(shot.get("seconds")) for shot in group)
                      + (f" (sampling {', '.join(map(_seconds, sampling))})" if any(s is not None for s in sampling) else "")
                      + (f"; changed {', '.join(_percent(shot['changed']) for shot in group)} of the picture (meant to change "
                         f"{'a part' if one.get('change') == 'local' else 'the whole'})" if all("changed" in s for s in group) else "") + ".", ""])]
            if any(shot.get("made") for shot in group):
                lines += [f"Made {benchmark_page.when([shot.get('made') for shot in group])}.", ""]
            other = self._bench_other_settings(state, first, one["settings"]) if one.get("settings") else None
            lines += [other, ""] if other else []
            lines += self._picture_marks(key, version, group, prompt, coming)
        text = rewrite.get("text") if version in REWRITTEN else (prompt or {}).get("prompt")
        missed = [n for n in range(1, self.benchmark_seeds + 1) if f"{key}|{version}|{n}" in state["failed"]]
        if missed and not shots and text:
            lines += [heading(missed, text, True), ""]
        failed = {}
        for n in range(1, 1 + max([self.benchmark_seeds, *(int(u.split("|")[2]) for u in state["failed"] if u.startswith(f"{key}|{version}|"))])):
            for what, of in (("", ""), ("|stills", "the still frames of "), ("|checks", "the checks of ")):
                unit = f"{key}|{version}|{n}{what}"
                if unit in state["failed"]:
                    failed.setdefault((of, state["failed"][unit], unit in again), []).append(n)
        for (of, why, more), numbers in failed.items():
            lines += [f"{of}{benchmark_page.seeds_said(numbers)} {SAID[version]}".capitalize() + f" could not be made: {why}", "",
                      *([_AGAIN, ""] if more else [])]
        if version in REWRITTEN:
            unit, once = f"{key}|rewrite", version == REWRITTEN[0]  # one rewriting, for both modes: said once
            if unit in state["failed"]:
                lines += [f"Not drawn rewritten: {state['failed'][unit]}", "", *([_AGAIN, ""] if unit in again else [])] if once else []
                return lines
            if rewrite.get("unusable") and once:
                lines += [f"Not drawn rewritten: the Prompt writer's answer could not be used: {rewrite['unusable']}.", ""]
        if not seeds:
            return lines
        now = self._picture_rewrite_now(state, prompt, self._picture_can(state)) if version in REWRITTEN else None
        files = [self._picture_file(self._bench_home(state), state["kind"], key, version, n) for n in seeds]
        lines += [heading(seeds, (now or {}).get("text") if version in REWRITTEN else prompt["prompt"], not groups), "",
                  shown(map(self._bench_rel, files))]
        for n, file in zip(seeds, files) if state["kind"] == "video" else []:
            lines += stills(n, map(self._bench_rel, self._picture_stills(file)))
        return lines + ["", f"Size, steps and times: {GAP}", "", *self._picture_marks(key, version, [], prompt, coming, bool(state.get("seer")))]

    @staticmethod
    def _picture_marks(key, version, shots, prompt, coming, asking=False):
        """Each question of some pictures and the vision model's answers, a mark for each picture. GAP, for those it has not
        looked at yet."""
        waiting = asking or any(f"{key}|{version}|{shot['seed']}|checks" in coming for shot in shots)
        lines = []
        for field, marks, of, says in (("questions", "checks", "", ("yes", "no")), ("keep_questions", "keeps", "Throughout: ", ("kept", "lost"))):
            given = next((shot[field] for shot in shots if shot.get(field)), None)
            questions = given or (prompt[{"questions": "checks", "keep_questions": "keeps"}[field]] if waiting and prompt else [])
            for i, question in enumerate(questions):
                said = []
                for shot in shots:
                    answers = shot.get(marks) or []
                    mark = answers[i] if i < len(answers) else None
                    said.append(GAP if not answers and f"{key}|{version}|{shot['seed']}|checks" in coming else
                                "?" if mark is None else says[0] if mark else says[1])
                lines.append(f"- {of}{question} {', '.join(said) or GAP}")
        return lines + [""] if lines else []

    def picture_samples(self, state):
        """Each prompt note has a line under `## Samples`: this benchmark's pictures of it, for comparing by eye. The line
        is written again when there are more."""
        for prompt in grading.picture_prompts(self.benchmark_kind_folder(state["kind"])):
            files = [shot["file"] for version in SAID for shot in state["pictures"].get(f"{prompt['name']}|{version}") or []]
            if files:
                begins = f"- {self.model_link(state['model'])}, {state['stamp']} ("
                line = f"{begins}{self.link(self._bench_page(state), 'details')}): " + " ".join(f"![[{f}|160]]" for f in files)
                with open(prompt["path"], encoding="utf-8", errors="replace") as f:
                    before = f.read()
                after = grading.add_sample(prompt["path"], line, begins)
                if after != before:
                    write_file(prompt["path"], after)
