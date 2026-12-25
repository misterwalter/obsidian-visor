#!/usr/bin/env python3
"""An image or edit model's benchmark: what a ticked `Benchmark` box on such a model's note runs
(dispatcher/benchmarks.py queues it and writes it up the same way as a language model's).

An edit model's goes the same way, through the edit prompts in `models/benchmarks/image edits/`: each names the picture it
starts from (`Picture:`, beside it), and whether the edit should change a part of it or the whole (`Change:`). Each
edit is made as written, rewritten and fast, checked by the vision model, and measured for how much of the picture
it changed (media.picture_change): an edit that changes nothing, or that redraws a picture it was asked to touch up,
shows there. There is no Fix hands or Finish for an edit.

A picture, edit or clip that could not be made is tried again when a benchmark that was stopped carries on
(_picture_again).

For each picture prompt in the notes' `models/benchmarks/text to image/` (grading.picture_prompts), with the number
of seeds `Benchmark seeds` in VISOR.md sets, for every model:

1. The prompt as the owner wrote it, at full quality.
2. The prompt as VISOR.md's Prompt writer rewrites it for the model's `## Prompt guide` (prompt_writer.rewrite_prompt),
   at full quality: whether the rewrite helps this model follow prompts. Every prompt is rewritten first, before
   anything is drawn. Left out, and said, when there is no writer or no guide, or the writer failed; tried again when
   a benchmark that was stopped carries on. The results show the guide as the writer was given it.
3. The prompt as written in the model's fast mode, when it has one: what the speed costs.

Each picture is decoded with the server's fast decoder and timed stage by stage (ComfyUI's own timings). The image
benchmark's pictures are not checked by a vision model: the owner reads them. On the first picture of a prompt marked
`Improve: yes`, Fix hands and then Finish are run and timed. Everything is kept in the run's folder, which its
gallery shows; each prompt note gains a line under `## Samples` with this model's pictures, for comparing models on
the same prompt by eye.
"""

import os
import shutil
import time

import grading
import media
import models
import prompt_writer
import vision
from dispatcher.notes import copy_in, slug, write_file

NO_WRITER = "no Prompt writer is chosen in VISOR.md"
NO_GUIDE = "the model's note has nothing under `## Prompt guide`"
GAP = "…"  # what a benchmark's results show, while it runs, where something is still to come
SEED = 20261130
WRITER_KEPT = 300  # seconds the Prompt writer stays loaded after a rewrite: until the next, which comes straight after
# The kinds of model benchmarked here, and the folder of their default prompts in suite/.
FOLDERS = {"image": "pictures", "edit": "edits", "video": "videos"}
# How many frames of a clip are measured for how much it moves (spread evenly through it).
SAMPLED_FRAMES = 8
VIDEO_ROW_HEAD = ("| Date | Suite | Checks as written | Checks rewritten | Kept | Movement | First to last "
                  "| Seconds a clip | A second of video | Hours | Details |\n|---|---|---|---|---|---|---|---|---|---|---|")
EDIT_ROW_HEAD = ("| Date | Suite | Checks as written | Checks rewritten | Checks fast | Changed, local | Changed, whole "
                 "| Seconds an edit | Hours | Details |\n|---|---|---|---|---|---|---|---|---|---|")
ROW_HEAD = ("| Date | Suite | Seconds a picture | A step | Fix hands | Finish | Hours | Details |\n"
            "|---|---|---|---|---|---|---|---|")
# The versions of a prompt drawn: (key, quality, said as).
VERSIONS = (("written", "full", "as written"), ("rewritten", "full", "rewritten"), ("fast", "fast", "as written, fast"))


def _sum(stages, names):
    return sum((stages or {}).get(n, 0.0) for n in names)


class PictureBenchmarks:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    def picture_prompts_folder(self, kind="image"):
        return self.benchmark_kind_folder(kind)

    # ── What a run will make, and where it goes ──

    @staticmethod
    def _picture_files(home, kind, prompt, version, seeds):
        """Where one version of a prompt goes, a file for each seed."""
        folder, ending = ("videos", ".mp4") if kind == "video" else ("pictures", ".png")
        return [os.path.join(home, folder, f"{prompt} {version} seed {n}{ending}") for n in range(1, seeds + 1)]

    @staticmethod
    def _picture_stills(clip):
        """Where a clip's first, middle and last frames go."""
        stem = os.path.join(os.path.dirname(clip), "frames", os.path.splitext(os.path.basename(clip))[0])
        return [f"{stem} {label}.png" for label in ("first", "middle", "last")]

    @staticmethod
    def _picture_improved(home, prompt):
        """Where Fix hands and Finish put the first picture of a prompt."""
        return {"hands": os.path.join(home, "pictures", f"{prompt} hands fixed.png"),
                "finish": os.path.join(home, "pictures", f"{prompt} finished.png")}

    def _picture_plan(self, home, kind, prompts, seeds, family, fast, checked):
        """Everything a run will make, a prompt at a time, as its results show it before it is there: the state's `plan`."""
        def shown(path):
            return os.path.relpath(path, self.tasks).replace(os.sep, "/")
        plan = []
        for prompt in prompts:
            # With the picture it starts from missing, nothing is tried but the first, which says so.
            there = not prompt["picture"] or os.path.isfile(prompt["picture"])
            files = {version: self._picture_files(home, kind, prompt["name"], version, seeds)
                     for version, _, _ in VERSIONS if version == "written" or there and (version != "fast" or fast)}
            improve = (self._picture_improved(home, prompt["name"])
                       if kind == "image" and prompt["improve"] and family in media.IMPROVES else {})
            plan.append({"name": prompt["name"], "text": prompt["prompt"], "tests": prompt["tests"],
                         "change": prompt["change"], "source": shown(prompt["picture"]) if kind == "edit" and there else None,
                         "checks": prompt["checks"] if checked else [],
                         "keeps": prompt["keeps"] if checked and kind == "video" else [],
                         "files": {version: [shown(f) for f in made] for version, made in files.items()},
                         "frames": {version: [[shown(s) for s in self._picture_stills(f)] for f in made]
                                    for version, made in files.items()} if kind == "video" else {},
                         "improve": {part: shown(f) for part, f in improve.items()}})
        return plan

    # ── The job ──

    def _picture_go(self, state, home, owner):
        """Draw (or edit), check and time everything still to do, into the state (written up by _bench_end). Stopped,
        media.Stopped or game.Stopped is raised, and what it was at is done again when it carries on."""
        name, kind = state["model"], state["kind"]
        spec = {"edit": self.media.edit_models, "video": self.media.video_models}.get(kind, self.media.image_models)[name]
        family, seeds = spec.get("kind") or spec.get("family"), self.benchmark_seeds
        guide, writer = (spec.get("guide") or "").strip(), self.prompt_writer
        seer = tag = None
        if kind != "image":
            # The edit and video benchmarks have the vision model check what was made; the image one does not.
            seer, tag = models.vision(self.model_notes)
            if tag and self._not_in_ollama([seer], "vision"):
                seer, tag = None, None
        state.setdefault("seer", seer)
        # The guide and the writer are those of now, whatever they were when it began, and what could not be rewritten
        # then is tried again.
        state.update(writer=writer if guide else None, guide=guide)
        state["rewrites"] = {key: r for key, r in state["rewrites"].items() if not r.get("problem")}
        prompts = [p for p in grading.picture_prompts(self.picture_prompts_folder(kind))
                   if p["prompt"] and (p["picture"] or kind != "edit")]
        fast = spec.get("fast_lora") if kind == "edit" else kind == "image" and spec.get("fast") and family == "sdxl"
        state["plan"] = self._picture_plan(home, kind, prompts, seeds, family, fast, bool(tag))
        state["again"] = self._picture_again(state)
        self._bench_progress(state)
        self._picture_rewrites(state, owner, prompts, guide, writer)
        doing = {"edit": "editing", "video": "making"}.get(kind, "drawing")
        for trying_again in (False, True):
            if trying_again and not self._picture_forget_failed(state):
                break
            # An image benchmark's one ComfyUI server: PyTorch and the checkpoint load once, not once a version. What
            # failed is tried again with another, as the first may be what failed.
            comfy = bench_job = None
            if kind == "image":
                bench_job = os.path.join(self.media.work, f"bench-{slug(name)}")
                shutil.rmtree(bench_job, ignore_errors=True)
                os.makedirs(bench_job)
                base = media.image_spec({"model": name, "prompt": "-", "quality": "full"},
                                        self.media.image_models, self.media.default_image)
                with self.stop.ending(lambda: media.stop(bench_job)):
                    comfy = media.comfy_server(self.media, bench_job, base).__enter__()
            try:
                self._picture_run(name, kind, state, home, owner, prompts, doing, family, seeds, seer, tag, comfy,
                                  bench_job)
            finally:
                if comfy is not None:
                    comfy.__exit__(None, None, None)
                if bench_job:
                    shutil.rmtree(bench_job, ignore_errors=True)

    @staticmethod
    def _picture_failed(result):
        """Whether what a run made of a version failed, or, of Fix hands and Finish, either of them."""
        return bool(result.get("error")) or any(isinstance(r, dict) and r.get("error") for r in result.values())

    def _picture_again(self, state):
        """What failed before a benchmark carried on, to be tried again: after everything new, as a clip can take an
        hour to fail, and once (the state's `retried`), so that one that always fails does not take up every stretch
        between the owner's own work. Cancelled and ticked again, it is tried once more (_bench_stopped)."""
        planned = {f"{p['name']}|{version}" for p in state["plan"]
                   for version in (*p["files"], *(["improve"] if p["improve"] else []))}
        return [drawn for drawn, result in state["pictures"].items() if self._picture_failed(result)
                and drawn in planned and drawn not in state.get("retried", [])]

    def _picture_forget_failed(self, state):
        """What failed before, put back among what is still to do. Returns whether there is any."""
        again, state["again"] = state["again"], []
        for drawn in again:
            state["pictures"].pop(drawn, None)
            key, version = drawn.split("|")
            if version == "written" and self._picture_failed(state["pictures"].get(f"{key}|improve") or {}):
                del state["pictures"][f"{key}|improve"]  # there was no picture to improve
        state["retried"] = state.get("retried", []) + again
        if again:
            self._bench_progress(state)
        return bool(again)

    def _picture_rewrites(self, state, owner, prompts, guide, writer):
        """Every prompt not rewritten yet, rewritten for the model's prompt guide, before anything is drawn: the
        Prompt writer is loaded once for them all, and has the memory to itself, as the drawing has after it."""
        left = [p for p in prompts if p["name"] not in state["rewrites"]]
        for number, prompt in enumerate(left, start=1):
            key = prompt["name"]
            if not writer or not guide:
                state["rewrites"][key] = {"text": None, "problem": NO_GUIDE if writer else NO_WRITER}
                self._bench_progress(state)
                continue
            self._bench_doing(owner, f"rewriting the prompt `{key}` — {number} of {len(left)}")
            began = time.time()
            done = prompt_writer.rewrite_prompt(lambda asked: self._ask_writer(writer, asked, keep=WRITER_KEPT), guide,
                                                prompt["prompt"])
            state["rewrites"][key] = {"text": None if done["problem"] else done["text"],
                                      "problem": done["problem"], "dropped": done["dropped"],
                                      "writer": writer, "guide": guide,
                                      "seconds": round(time.time() - began, 1)}
            self._bench_progress(state)
        if left:
            self._unload_models()

    def _picture_run(self, name, kind, state, home, owner, prompts, doing, family, seeds, seer, tag, comfy, bench_job):
        """Every prompt still to do, drawn against `comfy` when one is kept warm (an image benchmark), else each
        version on a ComfyUI of its own."""
        for number, (prompt, planned) in enumerate(zip(prompts, state["plan"]), start=1):
            key = prompt["name"]
            if prompt["picture"] and not os.path.isfile(prompt["picture"]):
                # Said once, as written, and nothing else tried: no version has the picture it starts from.
                state["pictures"].setdefault(f"{key}|written", {
                    "files": [], "text": prompt["prompt"],
                    "error": f"its picture, `{os.path.basename(prompt['picture'])}`, is not beside the prompt note"})
                self._bench_progress(state)
                continue
            for version, quality, said in VERSIONS:
                drawn = f"{key}|{version}"
                if drawn in state["pictures"] or version not in planned["files"]:
                    continue
                text = prompt["prompt"] if version != "rewritten" else state["rewrites"][key]["text"]
                if version == "rewritten" and not text:
                    continue
                self._bench_doing(owner, f"{doing} `{key}` {said} — prompt {number} of {len(prompts)}")
                result = self._picture_draw(name, prompt, text, quality, family, seeds, version, home, kind,
                                            progress=lambda n: self._bench_doing(
                                                owner, f"{doing} `{key}` {said} — prompt {number} of {len(prompts)}, "
                                                       f"seed {n} of {seeds}"),
                                            comfy=comfy, job=bench_job)
                if kind == "edit" and result.get("files"):
                    result["changed"] = [media.picture_change(self.media, prompt["picture"],
                                                              os.path.join(self.tasks, f)) for f in result["files"]]
                    result["change"] = prompt["change"]
                result["tests"] = prompt["tests"]
                if tag and kind == "video" and result.get("frames"):
                    # A clip's checks are of where it arrives, its last frame; what it keeps, of its first, middle
                    # and last: a keep holds only when it holds on all three.
                    self._bench_doing(owner, f"checking `{key}` {said} with {seer}")
                    result["questions"], result["keep_questions"] = prompt["checks"], prompt["keeps"]
                    result["checks"] = [self._picture_check(tag, os.path.join(self.tasks, shown[-1]), prompt["checks"])
                                        if prompt["checks"] else [] for shown in result["frames"]]
                    result["keeps"] = []
                    for shown in result["frames"]:
                        each = [self._picture_check(tag, os.path.join(self.tasks, f), prompt["keeps"]) for f in shown]
                        result["keeps"].append([all(marks[i] for marks in each) if None not in [m[i] for m in each]
                                                else None for i in range(len(prompt["keeps"]))])
                elif tag and prompt["checks"]:
                    self._bench_doing(owner, f"checking `{key}` {said} with {seer}")
                    result["questions"] = prompt["checks"]
                    result["checks"] = [self._picture_check(tag, os.path.join(self.tasks, f), prompt["checks"])
                                        for f in result["files"]]
                state["pictures"][drawn] = result
                self._bench_progress(state)
            improving = f"{key}|improve"
            if planned["improve"] and improving not in state["pictures"]:
                self._bench_doing(owner, f"timing Fix hands and Finish on `{key}` — prompt {number} of {len(prompts)}")
                result = self._picture_improve(name, prompt, state["pictures"][f"{key}|written"], home)
                state["pictures"][improving] = result
                self._bench_progress(state)

    def _picture_draw(self, name, prompt, text, quality, family, seeds, version, home, kind="image", progress=None,
                      comfy=None, job=None):
        """One version of a prompt, at each seed, kept in the run's `pictures/`: drawn, or for an edit model, made
        from the prompt's picture. comfy: a server kept warm to draw against; job: its folder, shared by every
        version."""
        shared = job is not None
        if job is None:
            job = os.path.join(self.media.work, f"bench-{slug(name)}-{slug(prompt['name'])}-{version}")
            shutil.rmtree(job, ignore_errors=True)
            os.makedirs(job)
        options = {"model": name, "prompt": text, "quality": quality, "seed": str(SEED), "count": str(seeds)}
        if kind == "image":
            size = grading.picture_size(prompt["size"], family)
            if size:
                options["size"] = size
        elif kind == "video":
            if prompt["seconds"]:
                options["seconds"] = prompt["seconds"]
        elif not os.path.isfile(prompt["picture"] or ""):
            if not shared:
                shutil.rmtree(job, ignore_errors=True)
            return {"files": [], "text": text, "error": f"its picture, `{os.path.basename(prompt['picture'] or '')}`, "
                                                        "is not beside the prompt note"}
        # The prompt writer (and, for the edit and video benchmarks, the vision model) leave the graphics card to
        # the drawing: one left loaded there beside ComfyUI ran it out of memory, and a picture failed.
        self._unload_models()
        marks, ready, targets, kept = [time.time()], {}, self._picture_files(home, kind, prompt["name"], version, seeds), []
        def finished(path, seed, n):
            """One is made: put where the results already look for it, without waiting for the other seeds."""
            marks.append(time.time())
            os.makedirs(os.path.dirname(targets[n - 1]), exist_ok=True)
            copy_in(path, targets[n - 1])
            kept.append(os.path.relpath(targets[n - 1], self.tasks))
            if progress:
                progress(n)
        try:
            with self.stop.ending(lambda: media.stop(job)):
                if kind == "edit":
                    result = media.edit(self.media, options, [prompt["picture"]], job, on_image=finished)
                elif kind == "video":
                    result = media.video(self.media, options, job, start=prompt["picture"],
                                         on_ready=lambda s: ready.update(seconds=s), on_video=finished)
                else:
                    result = media.generate(self.media, options, job, on_ready=lambda s: ready.update(seconds=s),
                                            on_image=finished, server=comfy)
        except media.MediaError as error:  # media.Stopped among them
            result = {"error": str(error)}
        if self.stop.why:
            if not shared:
                shutil.rmtree(job, ignore_errors=True)
            raise media.Stopped("stopped")
        if "error" in result:
            if not shared:
                shutil.rmtree(job, ignore_errors=True)
            return {"files": [], "before": kept, "error": result["error"], "text": text}
        shown, movement, drift = [], [], []
        for n, frames in enumerate(result.get("frames") or [] if kind == "video" else []):
            if frames:
                # Frames spread evenly through the clip: how much each differs from the one before (does it move?),
                # and the last from the first (does it hold together?). Its first, middle and last are kept.
                picked = [frames[round(i * (len(frames) - 1) / (SAMPLED_FRAMES - 1))]
                          for i in range(SAMPLED_FRAMES)] if len(frames) > 1 else frames
                steps = [media.picture_change(self.media, a, b) for a, b in zip(picked, picked[1:])]
                steps = [c for c in steps if c is not None]
                movement.append(round(sum(steps) / len(steps), 1) if steps else None)
                drift.append(media.picture_change(self.media, picked[0], picked[-1]))
                stills = self._picture_stills(targets[n])
                os.makedirs(os.path.dirname(stills[0]), exist_ok=True)
                for still, frame in zip(stills, (picked[0], picked[len(picked) // 2], picked[-1])):
                    copy_in(frame, still)
                shown.append([os.path.relpath(still, self.tasks) for still in stills])
        latent = os.path.join(self.state_dir, "bench-latents", f"{slug(prompt['name'])}-{version}.latent")
        if result.get("latents") and result["latents"][0]:
            os.makedirs(os.path.dirname(latent), exist_ok=True)
            shutil.copyfile(result["latents"][0], latent)
        made = result.get("spec") or {}
        out = {"files": kept, "text": text, "seeds": result.get("seeds") or [], "steps": made.get("steps"),
               "size": f"{made['width']}x{made['height']}" if made.get("width") else "its picture's size",
               "ready_s": round(ready.get("seconds") or 0, 1),
               # The first picture's time includes ComfyUI starting: the wall time between pictures.
               "seconds": [round(b - a, 1) for a, b in zip(marks, marks[1:])],
               "sampling": [round(_sum(t, media.SAMPLING), 1) for t in result.get("timings") or []],
               "decoding": [round(_sum(t, media.DECODING), 1) for t in result.get("timings") or []],
               "latent": latent if os.path.exists(latent) else None}
        if kind == "video":
            out.update(frames=shown, movement=movement, drift=drift, length=made.get("seconds"), fps=made.get("fps"))
        if not shared:
            shutil.rmtree(job, ignore_errors=True)
        return out

    def _picture_check(self, tag, picture, checks):
        """The vision model's yes or no to each of a prompt's questions about a picture; None for each when it could
        not be asked."""
        try:
            return vision.check(self.ollama, tag, picture, checks, self.stop)
        except vision.VisionError:
            return [None] * len(checks)

    def _picture_improve(self, name, prompt, drawn, home):
        """Fix hands, then Finish, on the first picture as written, each timed on its own."""
        if not drawn.get("files"):
            return {"error": "there was no picture to improve"}
        source = os.path.join(self.tasks, drawn["files"][0])
        out = {}
        for step, hands, finish in (("hands", True, False), ("finish", False, True)):
            job = os.path.join(self.media.work, f"bench-{slug(name)}-{slug(prompt['name'])}-{step}")
            shutil.rmtree(job, ignore_errors=True)
            os.makedirs(job)
            kept = ({source: (drawn["latent"], {"model": name, "width": int(drawn["size"].split("x")[0]),
                                                 "height": int(drawn["size"].split("x")[1])})}
                    if hands and drawn.get("latent") else None)
            self._unload_models()
            began = time.time()
            try:
                with self.stop.ending(lambda: media.stop(job)):
                    result = media.improve(self.media, {"model": name, "prompt": drawn["text"], "seed": str(SEED)},
                                           [source], job, hands=hands, finish=finish, latents=kept)
            except media.MediaError as error:  # media.Stopped among them
                result = {"error": str(error)}
            if self.stop.why:
                shutil.rmtree(job, ignore_errors=True)
                raise media.Stopped("stopped")
            if "error" in result:
                out[step] = {"error": result["error"]}
                shutil.rmtree(job, ignore_errors=True)
                break
            ((_, made),) = result["files"]
            target = self._picture_improved(home, prompt["name"])[step]
            copy_in(made, target)
            out[step] = {"file": os.path.relpath(target, self.tasks), "seconds": round(time.time() - began, 1),
                         "said": result["notes"][0] if result.get("notes") else ""}
            source = target
            shutil.rmtree(job, ignore_errors=True)
        return out

    # ── Written up ──

    @staticmethod
    def _picture_tally(state, version):
        """(checks passed, checks asked) of one version over every prompt."""
        passed = asked = 0
        for drawn, result in state["pictures"].items():
            if drawn.endswith("|" + version):
                for marks in result.get("checks") or []:
                    passed += sum(1 for m in marks if m)
                    asked += len(marks)
        return passed, asked

    @staticmethod
    def _picture_kept(state, version="written"):
        """(keeps held, keeps asked) of a video benchmark's clips of one version."""
        held = asked = 0
        for drawn, result in state["pictures"].items():
            if drawn.endswith("|" + version):
                for marks in result.get("keeps") or []:
                    held += sum(1 for m in marks if m)
                    asked += len(marks)
        return held, asked

    @staticmethod
    def _picture_by_test(state):
        """{what a prompt tests: {version: (passed, asked)}}, every check and keep counted, in the prompts' order: the
        summary by flaw. A prompt with no `Tests:` line counts under its own name."""
        found = {}
        for drawn, result in state["pictures"].items():
            key, version = drawn.split("|")
            if version == "improve":
                continue
            tests = result.get("tests") or key
            passed = asked = 0
            for marks in (result.get("checks") or []) + (result.get("keeps") or []):
                passed += sum(1 for m in marks if m)
                asked += len(marks)
            if asked:
                held = found.setdefault(tests, {})
                prior = held.get(version, (0, 0))
                held[version] = (prior[0] + passed, prior[1] + asked)
        return found

    @staticmethod
    def _picture_mean(state, field, version="written"):
        values = [v for drawn, r in state["pictures"].items() if drawn.endswith("|" + version)
                  for v in r.get(field) or []]
        return round(sum(values) / len(values), 1) if values else None

    @staticmethod
    def _picture_failures(state):
        """What could not be made: [(the prompt, what, why)], drawings and improve passes alike. A run with any is
        not comparable, total for total, with one without: the row says how many."""
        found = []
        for drawn, result in state["pictures"].items():
            key, version = drawn.split("|")
            if version == "improve":
                found += [(key, part, r["error"]) for part, r in result.items() if isinstance(r, dict) and r.get("error")]
                if result.get("error"):
                    found.append((key, "improve", result["error"]))
            elif result.get("error"):
                found.append((key, dict((v, said) for v, _, said in VERSIONS).get(version, version), result["error"]))
        return found

    @staticmethod
    def _picture_changed(state, change):
        """The mean of how much the edits as written meant to change `local` or `whole` changed, or None."""
        values = [c for d, r in state["pictures"].items() if d.endswith("|written") and r.get("change") == change
                  for c in r.get("changed") or [] if c is not None]
        return round(sum(values) / len(values), 1) if values else None

    def picture_row(self, state, details, failed):
        def tally(version):
            passed, asked = self._picture_tally(state, version)
            return f"{passed}/{asked}" if asked else "-"
        written = [r for d, r in state["pictures"].items() if d.endswith("|written")]
        sampling = [s / r["steps"] for r in written for s in r.get("sampling") or [] if r.get("steps")]
        step = f"{sum(sampling) / len(sampling):.1f} s" if sampling else "?"
        each = self._picture_mean(state, "seconds")
        def improved(part):
            found = [r.get(part) for d, r in state["pictures"].items() if d.endswith("|improve") and r.get(part)]
            return (f"{found[0]['seconds']} s" if found and "seconds" in found[0] else
                    "could not" if found else "-")
        hours = round((time.time() - state["began"]) / 3600, 1)
        missing = len(self._picture_failures(state))
        if state.get("kind") == "video":
            held, kept = self._picture_kept(state)
            movement, drift = self._picture_mean(state, "movement"), self._picture_mean(state, "drift")
            lengths = [r.get("length") for d, r in state["pictures"].items() if d.endswith("|written") and r.get("length")]
            per = round(each / (sum(lengths) / len(lengths)), 1) if each and lengths else None
            return (f"| {state['stamp']} | {state['suite']}{' (stopped)' if failed else ''}"
                    f"{f', {missing} failed' if missing else ''} | {tally('written')} | {tally('rewritten')} "
                    f"| {f'{held}/{kept}' if kept else '-'} | {f'{movement}%' if movement is not None else '-'} "
                    f"| {f'{drift}%' if drift is not None else '-'} | {f'{each} s' if each else '?'} "
                    f"| {f'{per} s' if per else '?'} | {hours} | {self.link(details, 'details')} |")
        if state.get("kind") == "edit":
            local, whole = self._picture_changed(state, "local"), self._picture_changed(state, "whole")
            return (f"| {state['stamp']} | {state['suite']}{' (stopped)' if failed else ''}"
                    f"{f', {missing} failed' if missing else ''} | {tally('written')} | {tally('rewritten')} "
                    f"| {tally('fast')} | {f'{local}%' if local is not None else '-'} "
                    f"| {f'{whole}%' if whole is not None else '-'} | {f'{each} s' if each else '?'} | {hours} "
                    f"| {self.link(details, 'details')} |")
        return (f"| {state['stamp']} | {state['suite']}{' (stopped)' if failed else ''}"
                f"{f', {missing} failed' if missing else ''} | {f'{each} s' if each else '?'} | {step} "
                f"| {improved('hands')} | {improved('finish')} | {hours} | {self.link(details, 'details')} |")

    @staticmethod
    def _picture_guides(state, plan):
        """The model's prompt guide, folded, exactly as the Prompt writer was given it. More than one only when the note's
        guide changed while the benchmark was stopped: then each says which prompts it was given with."""
        given = {}
        for key, rewrite in state["rewrites"].items():
            if rewrite.get("guide"):
                given.setdefault(rewrite["guide"], []).append(key)
        if state.get("writer") and state.get("guide"):
            for prompt in plan:
                if "rewritten" in prompt["files"] and prompt["name"] not in state["rewrites"]:
                    given.setdefault(state["guide"], []).append(prompt["name"])
        lines = []
        for guide, keys in given.items():
            which = f", for {', '.join(f'`{key}`' for key in keys)}" if len(given) > 1 else ""
            lines += [f"> [!quote]- The prompt guide, as the Prompt writer was given it{which}",
                      *(f"> {line}".rstrip() for line in guide.splitlines()), ""]
        return lines

    def picture_details(self, name, state, failed, now=None):
        plan = (state.get("plan") if now else None) or []
        def to_come(prompt, version):
            """Whether a version of a planned prompt is still to be made."""
            return (version in prompt["files"] and f"{prompt['name']}|{version}" not in state["pictures"]
                    and not (version == "rewritten" and (state["rewrites"].get(prompt["name"]) or {}).get("problem")))
        def awaited(version="written", having=None):
            return any(to_come(p, version) and (not having or p[having]) for p in plan)
        def trying_again(drawn):
            return ["It is tried again after everything else.", ""] if now and drawn in state.get("again", []) else []
        seer = state.get("seer")
        writers = list(dict.fromkeys(r["writer"] for r in state["rewrites"].values() if r.get("writer")))
        writers = writers or [w for w in [state.get("writer")] if w]
        checked = ("" if state.get("kind") == "image" else
                   (f"The checks were answered by {self.model_link(seer)}, a vision model, which can be wrong: look "
                    "at the pictures. " if seer else "There was no vision model, so nothing was checked. "))
        lines = [f"# Benchmark of {name}, {state['stamp']}", "", *([now, ""] if now else []),
                 f"Pictures suite version {state['suite']}, seeds {SEED} and on. The model's settings are those of its "
                 f"note ({self.model_link(name)}), decoded with the server's fast decoder. " + checked
                 + (f"Prompts were rewritten by {' and '.join(map(self.model_link, writers))}, the Prompt writer, for "
                    "the model's prompt guide. " if writers else
                    f"No prompt was rewritten: {NO_WRITER if state.get('guide') else NO_GUIDE}. ")
                 + (f"**Stopped early: {failed}.**" if failed else ""), "",
                 *self._picture_guides(state, plan), "## In all", ""]
        missing = self._picture_failures(state)
        if missing:
            lines.append(f"- **{len(missing)} could not be made**, so the checks passed are out of fewer pictures "
                         "than a run where all were: " + "; ".join(f"`{key}` {what}" for key, what, _ in missing)
                         + ". Why is said under each.")
        for version, _, said in VERSIONS:
            passed, asked = self._picture_tally(state, version)
            if asked:
                lines.append(f"- Checks passed {said}: {passed} of {asked}.")
            elif awaited(version, "checks"):
                lines.append(f"- Checks passed {said}: {GAP}")
        each = self._picture_mean(state, "seconds")
        if each:
            lines.append(f"- A picture as written took {each} s on average, ComfyUI's start included in the "
                         f"first of each prompt; sampling {self._picture_mean(state, 'sampling')} s and decoding "
                         f"{self._picture_mean(state, 'decoding')} s of it.")
        elif awaited():
            lines.append(f"- A picture as written took: {GAP}")
        fast = self._picture_mean(state, "seconds", "fast")
        if fast:
            lines.append(f"- In fast mode: {fast} s a picture.")
        elif awaited("fast"):
            lines.append(f"- In fast mode: {GAP}")
        if state.get("kind") == "edit":
            for change, meant in (("local", "a part of the picture"), ("whole", "the whole picture")):
                found = self._picture_changed(state, change)
                if found is not None:
                    lines.append(f"- The edits meant to change {meant} changed {found}% of it on average, as "
                                 "written: near 0 is an edit that did nothing, near 100 a picture drawn afresh.")
                elif any(to_come(p, "written") and p["change"] == change for p in plan):
                    lines.append(f"- The edits meant to change {meant} changed: {GAP}")
        if state.get("kind") == "video":
            held, kept = self._picture_kept(state)
            if kept:
                lines.append(f"- What the clips as written had to keep on their first, middle and last frames held "
                             f"{held} times of {kept}.")
            elif awaited(having="keeps"):
                lines.append(f"- What the clips as written had to keep held: {GAP}")
            movement, drift = self._picture_mean(state, "movement"), self._picture_mean(state, "drift")
            if movement is not None:
                lines.append(f"- Movement: {movement}% between frames on average (near 0, a clip that hardly moves); "
                             f"first to last frame: {drift}% (very high on a short clip, one that falls apart).")
            elif awaited():
                lines.append(f"- Movement, and first to last frame: {GAP}")
        asking = {}  # what each planned prompt with checks tests, and the versions of it still to come
        for p in plan:
            if p["checks"] or p["keeps"]:
                asking.setdefault(p["tests"] or p["name"], set()).update(v for v, _, _ in VERSIONS if to_come(p, v))
        by_test = {**{tests: {} for tests in asking}, **self._picture_by_test(state)}
        if by_test:
            versions = [(v, said) for v, _, said in VERSIONS
                        if any(v in r for r in by_test.values()) or any(v in left for left in asking.values())]
            lines += ["", "## By what it tests", "",
                      "| Tests | " + " | ".join(said.capitalize() for _, said in versions) + " |",
                      "|---|" + "---|" * len(versions)]
            for tests, found in by_test.items():
                cells = [f"{found[v][0]}/{found[v][1]}" if v in found and found[v][1] else
                         GAP if v in asking.get(tests, ()) else "-" for v, _ in versions]
                lines.append(f"| {tests} | " + " | ".join(cells) + " |")
        planned = {p["name"]: p for p in plan}
        for key in dict.fromkeys([*planned, *(drawn.split("|")[0] for drawn in state["pictures"])]):
            lines += ["", f"## {key}", ""]
            rewrite = state["rewrites"].get(key) or {}
            for version, _, said in VERSIONS:
                result = state["pictures"].get(f"{key}|{version}")
                if not result:
                    if version == "rewritten" and rewrite.get("problem"):
                        lines += [f"Not drawn rewritten: {rewrite['problem']}.", ""]
                    elif key in planned and to_come(planned[key], version):
                        lines += self._picture_awaited(planned[key], version, said, rewrite)
                    continue
                if state.get("kind") == "edit" and result.get("files") and version == "written":
                    source = next((p["picture"] for p in grading.picture_prompts(self.picture_prompts_folder("edit"))
                                   if p["name"] == key and p["picture"]), None)
                    if source and os.path.exists(source):
                        lines += [f"From: ![[{os.path.relpath(source, self.tasks).replace(os.sep, '/')}|300]]", ""]
                lines += [f"**{said.capitalize()}**: `{result['text']}`"
                          + (f" (rewritten in {rewrite.get('seconds')} s)" if version == "rewritten" else ""), ""]
                if result.get("error"):
                    if result.get("before"):
                        lines += [" ".join(f"![[{f}|300]]" for f in result["before"]), "", "The rest could not be made:", ""]
                    lines += [f"It could not be drawn: {result['error']}", "", *trying_again(f"{key}|{version}")]
                    continue
                lines.append(" ".join(f"![[{f}|300]]" for f in result["files"]))
                for n, three in enumerate(result.get("frames") or [], start=1):
                    lines += ["", f"Seed {n}, first, middle and last frames: " + " ".join(f"![[{f}|160]]" for f in three)]
                if result.get("movement"):
                    lines += ["", "Movement " + ", ".join("?" if m is None else f"{m}%" for m in result["movement"])
                              + "; first to last " + ", ".join("?" if d is None else f"{d}%" for d in result["drift"])
                              + f"; {result.get('length')} s at {result.get('fps')} frames a second."]
                times = ", ".join(f"{s} s" for s in result["seconds"])
                lines += ["", f"{result['size']}, {result['steps']} steps: {times}"
                          + (f" (sampling {', '.join(f'{s} s' for s in result['sampling'])})" if result["sampling"] else "")
                          + (f"; changed {', '.join('?' if c is None else f'{c}%' for c in result['changed'])} of the "
                             f"picture (meant to change {'a part' if result.get('change') == 'local' else 'the whole'})"
                             if result.get("changed") else "")
                          + ".", ""]
                if result.get("checks") or result.get("keeps"):
                    for i, question in enumerate(result.get("questions") or []):
                        marks = ["?" if m[i] is None else ("yes" if m[i] else "no") for m in result["checks"]
                                 if i < len(m)]
                        lines.append(f"- {question} {', '.join(marks)}")
                    for i, question in enumerate(result.get("keep_questions") or []):
                        marks = ["?" if m[i] is None else ("kept" if m[i] else "lost") for m in result["keeps"]
                                 if i < len(m)]
                        lines.append(f"- Throughout: {question} {', '.join(marks)}")
                    lines.append("")
            improved = state["pictures"].get(f"{key}|improve")
            if not improved and key in planned:
                for part, said in (("hands", "Fix hands"), ("finish", "Finish")):
                    if part in planned[key]["improve"]:
                        lines += [f"**{said}** on the first picture as written: {GAP}", "",
                                  f"![[{planned[key]['improve'][part]}|300]]", ""]
            if improved:
                for part, said in (("hands", "Fix hands"), ("finish", "Finish")):
                    r = improved.get(part)
                    if not r:
                        continue
                    if r.get("error"):
                        lines += [f"{said} could not run: {r['error']}", "", *trying_again(f"{key}|improve")]
                        continue
                    passed = sum(1 for m in r.get("checks") or [] if m)
                    lines += [f"**{said}** on the first picture as written, {r['seconds']} s"
                              + (f" ({r['said']})" if r.get("said") else "")
                              + (f"; checks passed: {passed} of {len(r['checks'])}" if r.get("checks") else "") + ":",
                              "", f"![[{r['file']}|300]]", ""]
        return "\n".join(lines) + "\n"

    @staticmethod
    def _picture_awaited(planned, version, said, rewrite):
        """One version of a prompt in the results before it is made: laid out as it will be, each picture under the name
        it will have."""
        text = planned["text"] if version != "rewritten" else rewrite.get("text")
        lines = [f"From: ![[{planned['source']}|300]]", ""] if version == "written" and planned["source"] else []
        lines += [f"**{said.capitalize()}**: " + (f"`{text}`" if text else GAP)
                  + (f" (rewritten in {rewrite.get('seconds')} s)" if version == "rewritten" and text else ""), "",
                  " ".join(f"![[{f}|300]]" for f in planned["files"][version])]
        for n, three in enumerate(planned["frames"].get(version) or [], start=1):
            lines += ["", f"Seed {n}, first, middle and last frames: " + " ".join(f"![[{f}|160]]" for f in three)]
        lines += ["", f"Size, steps and times: {GAP}", ""]
        questions = [f"- {q} {GAP}" for q in planned["checks"]] + [f"- Throughout: {q} {GAP}" for q in planned["keeps"]]
        return lines + (questions + [""] if questions else [])

    def picture_samples(self, name, state, details):
        """Each prompt note gains a line under `## Samples`: this model's pictures of it, for comparing by eye."""
        for prompt in grading.picture_prompts(self.picture_prompts_folder(state.get("kind", "image"))):
            files = [f for version, _, _ in VERSIONS
                     for f in (state["pictures"].get(f"{prompt['name']}|{version}") or {}).get("files") or []]
            if files:
                line = (f"- {self.model_link(name)}, {state['stamp']} ({self.link(details, 'details')}): "
                        + " ".join(f"![[{f}|160]]" for f in files))
                write_file(prompt["path"], grading.add_sample(prompt["path"], line))
