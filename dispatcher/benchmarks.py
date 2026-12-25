#!/usr/bin/env python3
"""A model's benchmark: the job a ticked `Benchmark` box queues. This is a language model's; an image model's is
dispatcher/picture_benchmarks.py, queued, run and written up through the same steps here.

It runs when the server is idle (work_queue, run_work), with the model to itself, and gives way to the owner's work:
a step stopped for that is run again from its start, and what was done before it is kept (`benchmark.json` in the state
folder). Its results note is there in full from the start, and fills in as it goes (_bench_report). What it does, in order (grading.py has what is fixed):

0. Times reading and writing with Ollama's own counts: one long prompt, three times (cold, warm, warm again).
1. Writes the story of each prompt note in `models/benchmarks/text to text/` straight from Ollama, timing the reading
   and the writing with Ollama's own counts.
2. Builds a small story reader in rounds, each a fresh agent round (`--prepared`) on the folder the last left,
   graded by hidden tests. A round takes as long as it takes; at the suite's snapshots, the folder is graded as it
   stands, giving a score over time.
3. Asks questions about the finished reference reader (a read-only round), and checks that the model's own reader
   opens its own stories.

At the end the owner has `models/benchmarks/text to text/<model> <date>/` (the details, the stories, each step's code) and a row
under `## Benchmarks` on the model's note, and the box is unticked.
"""

import json
import os
import re
import shutil
import time

import game
import grading
import media
import models
from dispatcher import picture_benchmarks
from dispatcher.notes import CANCELLED, HARNESS, slug, write_file
from dispatcher.picture_benchmarks import GAP

SEED = 20261130
# How often the runs' code notes are looked for: those of runs from before code notes, written once.
CODE_EVERY = 3600
# Each kind of model's folder under models/benchmarks/: its prompts at the top, one folder for each run beside them.
KIND_FOLDERS = {"language": "text to text", "image": "text to image", "edit": "image edits", "video": "text to video"}
# The kinds with default prompts, and their folder in suite/.
DEFAULTS = {"language": "writing", "image": "pictures", "edit": "edits", "video": "videos"}
# Where the prompts and runs were before each kind had a folder: moved once (move_old_benchmarks).
OLD_PROMPTS = {"prompts": "language", "pictures": "image", "edits": "edit"}
ROW_HEAD = ("| Date | Suite | Stories | Steps | Reader opens its stories | Reads | Writes | Tokens | Hours | Details |\n"
            "|---|---|---|---|---|---|---|---|---|---|")


def _stamp():
    return time.strftime("%Y-%m-%d %H.%M")


def _asked(model):
    return (model.get("benchmark") or "").lower() in models.YES


class Benchmarks:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    # ── What is asked ──

    def benchmark_folder(self):
        return os.path.join(self.models_folder, models.BENCHMARK_FOLDER)

    def benchmark_kind_folder(self, kind):
        """A kind of model's benchmarks: its prompts, and its runs."""
        return os.path.join(self.benchmark_folder(), KIND_FOLDERS[kind])

    def _bench_path(self):
        return os.path.join(self.state_dir, "benchmark.json")

    def _bench_state(self):
        try:
            with open(self._bench_path(), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _bench_save(self, state):
        if state is None:
            try:
                os.remove(self._bench_path())
            except OSError:
                pass
            return
        with open(self._bench_path() + ".part", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(self._bench_path() + ".part", self._bench_path())

    def benchmarks_asked(self):
        """The models to benchmark, by name: the box ticked, nothing wrong with the note, left alone a while, and the
        model on this server (in Ollama, or its files in the models folder). One already begun comes first."""
        wanted = [(name, model) for name, (model, problems, path) in sorted(self.model_notes.items())
                  if model and model["kind"] in models.BENCHMARKED and not problems and _asked(model)
                  and not (model.get("delete") or "").lower() in models.YES
                  and self.settled(path, "settle_settings")]
        if not wanted:
            return []  # nothing is asked: Ollama is not even asked what it has
        found = [name for name, model in wanted if model["kind"] == "image" and name in self.media.image_models
                 and not models.on_disk(models.image_spec(model), self.media.comfy_models)]
        found += [name for name, model in wanted if model["kind"] == "edit" and name in self.media.edit_models
                  and not models.edit_missing(models.edit_spec(model), self.media.comfy_models)]
        found += [name for name, model in wanted if model["kind"] == "video" and name in self.media.video_models
                  and not models.video_missing(models.video_spec(model), self.media.comfy_models)]
        talking = [(name, model) for name, model in wanted if model["kind"] == "language"]
        tags = self._in_ollama() if talking else None
        if tags is not None:
            found += [name for name, model in talking if self._ollama_has(tags, model["ollama"])]
        found.sort()
        begun = (self._bench_state() or {}).get("model")
        if begun in found:
            found.remove(begun)
            found.insert(0, begun)
        return found

    # ── ONE-TIME MOVE, to be taken out in a later commit: benchmarks from before each kind had its folder ──

    def move_old_benchmarks(self):
        """Move what an older visor kept at the top of models/benchmarks/ into each kind's folder: the old prompt
        folders (`prompts/`, `pictures/`, `edits/`), whose notes join the kind's folder, and each run (`<model>
        <date>`), into the folder of its model's kind. Every link to them in the notes under models/ (the rows on
        the model notes, the prompts' `## Samples`, a run's own details and code notes) is rewritten to the new
        place. Once: the state folder remembers it was done."""
        marker = os.path.join(self.state_dir, "benchmark-folders-moved")
        top = self.benchmark_folder()
        if os.path.exists(marker) or not os.path.isdir(top):
            return
        moved = []
        for name in sorted(os.listdir(top)):
            path = os.path.join(top, name)
            if name.startswith(".") or not os.path.isdir(path) or name in KIND_FOLDERS.values():
                continue
            if name in OLD_PROMPTS:
                target = self.benchmark_kind_folder(OLD_PROMPTS[name])
                os.makedirs(target, exist_ok=True)
                for filename in os.listdir(path):
                    # The owner's own prompts win over defaults already written in the new place.
                    os.replace(os.path.join(path, filename), os.path.join(target, filename))
                try:
                    os.rmdir(path)
                except OSError:
                    pass
                moved.append((name, KIND_FOLDERS[OLD_PROMPTS[name]]))
                continue
            model = re.sub(r" \d{4}-\d{2}-\d{2} \d{2}\.\d{2}$", "", name)
            if model == name:
                continue  # not a run: left where it is
            note = (self.model_notes.get(model.lower()) or (None,))[0]
            kind = (note or {}).get("kind")
            if kind not in KIND_FOLDERS:
                kind = "image" if os.path.isdir(os.path.join(path, "pictures")) else "language"
            target = os.path.join(self.benchmark_kind_folder(kind), name)
            if os.path.exists(target):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            os.replace(path, target)
            moved.append((name, f"{KIND_FOLDERS[kind]}/{name}"))
        if moved:
            rel = os.path.relpath(top, self.tasks).replace(os.sep, "/")
            changed = 0
            for folder, dirs, files in os.walk(self.models_folder):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for filename in files:
                    if not filename.endswith(".md"):
                        continue
                    path = os.path.join(folder, filename)
                    with open(path, encoding="utf-8", errors="replace") as f:
                        text = f.read()
                    fixed = text
                    for old, new in moved:
                        fixed = fixed.replace(f"{rel}/{old}/", f"{rel}/{new}/")
                    if fixed != text:
                        write_file(path, fixed)
                        changed += 1
            self.log(f"benchmarks: moved {len(moved)} old folder{'s' if len(moved) != 1 else ''} into each kind's "
                     f"folder, and rewrote the links in {changed} note{'s' if changed != 1 else ''}")
        with open(marker, "w", encoding="utf-8") as f:
            f.write(_stamp() + "\n")

    # ── The prompts, in the notes from the start ──

    def sync_benchmark_prompts(self):
        """Put each kind's default prompts in the notes, so that they are there to read and change before any
        benchmark runs: once, into a folder with none. Kept track of in the state folder, so that a folder the owner
        has emptied stays empty: a benchmark then has nothing of that kind to run."""
        path = os.path.join(self.state_dir, "benchmark-prompts.json")
        try:
            with open(path, encoding="utf-8") as f:
                done = set(json.load(f))
        except (OSError, ValueError):
            done = set()
        if set(DEFAULTS.values()) <= done:
            return  # every kind's written once already: nothing to read or write each pass
        wrote = []
        for kind, defaults in DEFAULTS.items():
            if defaults in done:
                continue
            written = grading.starter_prompts(self.benchmark_kind_folder(kind), kind=defaults)
            if written:
                wrote.append(f"{len(written)} in `{KIND_FOLDERS[kind]}/`")
            done.add(defaults)
        if wrote:
            self.log("benchmarks: wrote the default prompts, " + ", ".join(wrote))
        with open(path + ".part", "w", encoding="utf-8") as f:
            json.dump(sorted(done), f)
        os.replace(path + ".part", path)

    # ── The job ──

    def run_benchmark(self, name):
        """Run, or carry on, one model's benchmark, of whatever kind. Returns what to say in the log."""
        kind, suite = self.model_notes[name][0]["kind"], grading.load()
        pictures = kind in picture_benchmarks.FOLDERS
        version = (suite["pictures"] if pictures else suite)["version"]
        state = self._bench_state()
        if (not state or state.get("model") != name or state.get("kind", "language") != kind
                or state.get("suite") != version):
            state = {"kind": kind, "model": name, "suite": version, "stamp": _stamp(), "began": time.time(),
                     **({"rewrites": {}, "pictures": {}} if pictures else {"stories": {}, "steps": {}, "last": None})}
            self.log(f"benchmark of {name}: starting, {'pictures ' if pictures else ''}suite version {version}")
        home = self._bench_home(state)
        os.makedirs(home, exist_ok=True)
        owner = os.path.basename(self.model_notes[name][2])
        running = self.load_state(owner)
        running["running"] = {"model": name, "round": "benchmark", "started": _stamp(), "doing": "benchmarking"}
        self.save_state(running)
        said = failed = None
        try:
            self._unload_models()
            with self._stops_when(self._gives_way):
                if pictures:
                    self._picture_go(state, home, owner)
                else:
                    failed = self._bench_go(suite, state, home, owner)
        except (game.Stopped, media.Stopped):
            said = self._bench_stopped(state, owner)
        finally:
            running = self.load_state(owner)
            running["running"] = None
            self.save_state(running)
        self._upkeep(self.write_status)
        return said or self._bench_end(state, failed)

    def _bench_home(self, state):
        """The folder a run's results are kept in."""
        return os.path.join(self.benchmark_kind_folder(state.get("kind", "language")), f"{state['model']} {state['stamp']}")

    def _bench_stopped(self, state, owner):
        """A benchmark stopped part way: what it did is kept (_bench_state), and what it was doing is done again when it
        carries on. That is after the owner's work, when it gave way to that; cancelled, its box is unticked, and it
        carries on when that is ticked again, unless another model's benchmark was begun meanwhile."""
        name = state["model"]
        doing = (self.load_state(owner).get("running") or {}).get("doing", "benchmarking")
        state.pop("snapshots", None)
        if self.stop.why != CANCELLED:
            self.go_on = True
            self._bench_report(state, f"**Waiting.** It gave way to your work while {doing}; that is done again after.")
            return f"{name}'s benchmark: gave way to your work while {doing}; that is done again after"
        state.pop("retried", None)  # ticked again, what failed is tried again
        self._bench_save(state)
        self._bench_report(state, f"**Cancelled** while {doing}. Tick `Benchmark` on {self.model_link(name)} again, and it "
                                  "carries on there, unless another model's benchmark was begun meanwhile.")
        found = self.model_notes.get(name)
        if found and found[0]:
            note, problems, path = found
            self._write_model_note(name, dict(note, benchmark="no"), problems, path)
            self.load_models()
        return f"{name}'s benchmark: cancelled while {doing}, and its box unticked; ticked again, it carries on there"

    def _bench_written(self, state, failed=None, now=None):
        """The text of a run's results. now: where the run is, while it is not over; what is still to come is then in
        it too, as a gap (GAP), or a file that is not there yet. What is to come is the state's `plan`."""
        write = self.picture_details if state.get("kind") in picture_benchmarks.FOLDERS else self._bench_details
        return write(state["model"], state, failed, now)

    def _bench_report(self, state, now=None):
        """The run's results note, written when it begins and again as each thing is done, so that an open one fills in."""
        now = now or (f"**Running.** What is still to come shows as `{GAP}`"
                      + (", or as a file that is not there yet" if state.get("kind") in picture_benchmarks.FOLDERS else "")
                      + ". Each fills in as soon as it is done.")
        write_file(os.path.join(self._bench_home(state), "results.md"), self._bench_written(state, now=now))

    def _bench_progress(self, state):
        """Something more of a benchmark is known: kept, and put in its results."""
        self._bench_save(state)
        self._bench_report(state)

    def _bench_doing(self, owner, said):
        state = self.load_state(owner)
        if state.get("running"):
            state["running"]["doing"] = said
            self.save_state(state)
            self._upkeep(self.write_status)

    def _bench_go(self, suite, state, home, owner):
        """A language model's benchmark: everything still to do, into the state. Returns why it could not go on, or
        None."""
        name, model = state["model"], self.model_notes[state["model"]][0]
        prompts = grading.prompts(self.benchmark_kind_folder("language"))
        state["plan"] = {"stories": [{"name": p["name"], "tests": p.get("tests")} for p in prompts],
                         "steps": [{"name": s["name"], "kind": s["kind"]} for s in suite["steps"]]}
        self._bench_progress(state)
        if "speed" not in state:
            self._bench_doing(owner, "timing reading and writing")
            state["speed"] = self._bench_speed(model)
            self._bench_progress(state)
        for prompt in prompts:
            if prompt["name"] in state["stories"]:
                continue
            self._bench_doing(owner, f"writing the story `{prompt['name']}`")
            state["stories"][prompt["name"]] = self._bench_story(name, model, prompt, home)
            self._bench_progress(state)
        for step in suite["steps"]:
            if step["name"] in state["steps"]:
                continue
            self._bench_doing(owner, f"on step `{step['name']}`")
            result = self._bench_step(name, suite, step, state, home)
            state.pop("snapshots", None)
            if result.get("failed"):
                return result["failed"]
            state["steps"][step["name"]] = result
            if step["kind"] == "agent" and result.get("kept"):
                state["last"] = result["kept"]
            self._bench_progress(state)
        if state["last"]:
            state["smoke"] = grading.smoke(state["last"])

    # ── Speed ──

    def _bench_speed(self, model):
        """Reading and writing speed by Ollama's own counts, on a prompt long enough to mean something (the finished
        reference reader's code, about 3,000 tokens): cold (the model is loaded for it), warm (the model loaded, a
        prompt it has not seen), and warm again with the same prompt, which shows how much Ollama reuses of a prompt
        it has just read. Thinking is off, so the answer is all writing."""
        code = []
        reference = os.path.join(grading.SUITE, "reference")
        for filename in sorted(os.listdir(reference)):
            if filename.endswith(".py"):
                with open(os.path.join(reference, filename), encoding="utf-8") as f:
                    code.append(f"# {filename}\n{f.read()}")
        body = "\n\n".join(code) * 2
        def ask(lead):
            request = {"model": model["ollama"], "stream": False, "think": False,
                       "messages": [{"role": "user", "content": f"{lead}\n\n{body}\n\nIn three sentences, say what this code does."}],
                       "options": {"seed": SEED, "num_predict": 200}}
            (done,) = game.stream(self.ollama, request, self.stop)
            s = 1e9
            read_s, write_s = (done.get("prompt_eval_duration") or 0) / s, (done.get("eval_duration") or 0) / s
            return {"load_s": round((done.get("load_duration") or 0) / s, 2), "read_tokens": done.get("prompt_eval_count"),
                    "read_s": round(read_s, 2), "write_tokens": done.get("eval_count"), "write_s": round(write_s, 2),
                    "read_rate": round((done.get("prompt_eval_count") or 0) / read_s) if read_s else None,
                    "write_rate": round((done.get("eval_count") or 0) / write_s, 1) if write_s else None}
        return {"cold": ask("Code, first reading."), "warm": ask("Code, second, a different reading."),
                "again": ask("Code, second, a different reading.")}

    # ── Stories ──

    def _bench_story(self, name, model, prompt, home):
        """Write one story with the model, through Ollama's own API, and keep it, with what the model thought before
        it in `thinking/`, apart from the stories, which the reader's steps read. Returns what was found."""
        request = {"model": model["ollama"], "stream": True,
                   "messages": [{"role": "user", "content": grading.story_message(prompt)}],
                   "options": {"seed": SEED, "num_predict": int(model.get("max tokens") or 8192)}}
        text, thought, last = [], [], {}
        for piece in game.stream(self.ollama, request, self.stop):
            message = piece.get("message") or {}
            text.append(message.get("content") or "")
            thought.append(message.get("thinking") or "")
            if piece.get("done"):
                last = piece
        story = "".join(text)
        # A model that thinks in its answer, between <think> tags, rather than apart from it.
        thought.extend("\n\n" + block for block in re.findall(r"<think>(.*?)</think>", story, re.DOTALL))
        story = re.sub(r"<think>.*?</think>", "", story, flags=re.DOTALL)
        saved = grading.story_file(prompt["name"], story, os.path.join(home, "stories"))
        thinking = "".join(thought).strip()
        kept = None
        if thinking:
            kept = os.path.join(home, "thinking", f"{prompt['name']}.md")
            os.makedirs(os.path.dirname(kept), exist_ok=True)
            write_file(kept, f"# What {name} thought before writing `{prompt['name']}`\n\n{thinking}\n")
        s = 1e9
        return {"file": os.path.relpath(saved, self.tasks), "words": len(story.split()),
                "thinking": os.path.relpath(kept, self.tasks) if kept else None,
                "thinking_words": len(thinking.split()),
                # Why the answer ended: `stop`, the model ended it; `length`, it reached `Max tokens`.
                "ended": last.get("done_reason"), "limit": int(model.get("max tokens") or 8192),
                "checks": grading.check_story(prompt, story), "tests": prompt.get("tests"),
                "load_s": round((last.get("load_duration") or 0) / s, 2),
                "read_tokens": last.get("prompt_eval_count"), "read_s": round((last.get("prompt_eval_duration") or 0) / s, 2),
                "write_tokens": last.get("eval_count"), "write_s": round((last.get("eval_duration") or 0) / s, 2)}

    # ── Steps ──

    def _bench_step(self, name, suite, step, state, home):
        """One step: prepare its folder, run the round with its snapshots, grade. Returns what was found, or
        a dict with `failed` when the round could not start."""
        work = os.path.join(self.work, f"bench-{slug(name)}-{step['name']}")
        stories = os.path.join(home, "stories")
        grading.prepare(step["name"], state["last"], stories, work)
        task = os.path.join(self.state_dir, f"bench-{step['name']}.md")
        with open(task, "w", encoding="utf-8") as f:
            f.write(grading.step_text(step["name"]))
        snaps = []
        def tick(minute, run):
            """Grade the folder as it stands, and note what the model has spent so far."""
            copy = os.path.join(self.state_dir, "bench-snapshot")
            try:
                grading.copy_work(os.path.join(self.work, run), copy)
                passed, total = grading.grade_step(copy, step["name"]) if step["kind"] == "agent" else (0, 0)
            except OSError:
                return
            spent = grading.work_done(os.path.join(self.results, run, "model-calls.jsonl"))
            snaps.append({"minute": minute, "passed": passed, "total": total, "read": spent["read"],
                          "written": spent["written"]})
            state["snapshots"] = {step["name"]: snaps}
            self._upkeep(lambda: self._bench_progress(state))
            shutil.rmtree(copy, ignore_errors=True)
        cmd = [self.runner, "-", task, self.models[name], HARNESS, "--agent", "--prepared", work,
               "--live-log", self.live_log(f"benchmark {name}", name)]
        self.log(f"benchmark of {name}, step {step['name']}: {' '.join(cmd)}")
        began = time.time()
        run, code = self._run(cmd, every=suite.get("snapshots", []), on_tick=tick, env={"VISOR_SEED": str(SEED)})
        took = (time.time() - began) / 60
        out = os.path.join(self.results, run or "-")
        shutil.rmtree(work, ignore_errors=True)
        if self.stop.why:
            shutil.rmtree(os.path.join(out, "workspace"), ignore_errors=True)
            raise game.Stopped()
        if not run or not os.path.isdir(out):
            return {"failed": f"step `{step['name']}` never started: see the dispatcher's log"}
        if not grading.calls(os.path.join(out, "model-calls.jsonl")):
            shutil.rmtree(os.path.join(out, "workspace"), ignore_errors=True)
            return {"failed": f"the model answered no request in step `{step['name']}`: its server may be down "
                              "or out of memory, so the rest is not run"}
        result = {"run": run, "minutes": round(took, 1), "exit": code, "snapshots": snaps,
                  "work": grading.work_done(os.path.join(out, "model-calls.jsonl")),
                  "finished": os.path.exists(os.path.join(out, "finished.txt"))}
        kept = os.path.join(home, f"step {len(state['steps']) + 1} {step['name']}")
        if step["kind"] == "agent":
            workspace = os.path.join(out, "workspace")
            if os.path.isdir(workspace):
                grading.copy_work(workspace, kept)
                result["kept"] = kept
                self.benchmark_code(home)
                coding = [s["name"] for s in suite["steps"] if s["kind"] == "agent"]
                done = coding[:coding.index(step["name"]) + 1]
                result["graded"] = grading.grade(kept, done)
                result["own"] = result["graded"][step["name"]]
            else:
                result["own"] = (0, grading.hidden_tests(step["name"])[1])
                result["graded"] = {step["name"]: result["own"]}
        else:
            answers = json.load(open(os.path.join(grading.SUITE, "steps", step["name"], "answers.json"),
                                     encoding="utf-8"))
            try:
                with open(os.path.join(out, "final-message.md"), encoding="utf-8", errors="replace") as f:
                    said = f.read()
            except OSError:
                said = ""
            result["own"] = grading.grade_answers(said, answers)
            result["said"] = said.strip()[-1500:]
        shutil.rmtree(os.path.join(out, "workspace"), ignore_errors=True)
        return result

    # ── The end ──

    def _bench_end(self, state, failed=None):
        """Write the details, add the row to the model's note, untick the box, and clear the state."""
        name, details = state["model"], os.path.join(self._bench_home(state), "results.md")
        pictures = state.get("kind") in picture_benchmarks.FOLDERS
        write_file(details, self._bench_written(state, failed))
        row = (self.picture_row if pictures else self._bench_row)(state, details, failed)
        if pictures:
            self.picture_samples(name, state, details)
        head = (picture_benchmarks.VIDEO_ROW_HEAD if state.get("kind") == "video" else
                picture_benchmarks.EDIT_ROW_HEAD if state.get("kind") == "edit" else
                picture_benchmarks.ROW_HEAD if pictures else ROW_HEAD)
        found = self.model_notes.get(name)
        if found and found[0]:
            note, problems, path = found
            table = (note.get("benchmarks") or "").rstrip()
            table = f"{table}\n{row}" if table else f"{head}\n{row}"
            self._write_model_note(name, dict(note, benchmark="no", benchmarks=table), problems, path)
            self.load_models()
        self._bench_save(None)
        self.log(f"benchmark of {name}: done, {os.path.relpath(details, self.tasks)}")
        return f"{name}'s benchmark: {'stopped: ' + failed if failed else 'done'}; the result is on its note"

    def benchmark_failed(self, name, trace):
        """Something went wrong in visor itself: never tried again for ever. What there is is written up, the
        box unticked, and the failure said on the note's row."""
        state = self._bench_state()
        found = self.model_notes.get(name)
        if not state or state.get("model") != name or not (found and found[0]):
            return
        os.makedirs(self._bench_home(state), exist_ok=True)
        self._bench_end(state, failed="visor failed: " + trace.strip().splitlines()[-1])

    def _bench_totals(self, state):
        stories = state["stories"].values()
        passed = sum(1 for s in stories for _, ok in s["checks"] if ok)
        total = sum(len(s["checks"]) for s in stories)
        spent = {"read": 0, "written": 0}
        for step in state["steps"].values():
            spent["read"] += step["work"]["read"]
            spent["written"] += step["work"]["written"]
        return passed, total, spent

    @staticmethod
    def _bench_rates(state):
        """(reading, writing) tokens a second, from the speed test's warm run: None where it did not run."""
        warm = (state.get("speed") or {}).get("warm") or {}
        return warm.get("read_rate"), warm.get("write_rate")

    def _bench_row(self, state, details, failed):
        passed, total, spent = self._bench_totals(state)
        steps = " · ".join(f"{s} {r['own'][0]}/{r['own'][1]}" for s, r in state["steps"].items())
        smoke = state.get("smoke")
        read, write = self._bench_rates(state)
        hours = round((time.time() - state["began"]) / 3600, 1)
        return (f"| {state['stamp']} | {state['suite']} | {passed}/{total} | {steps or '-'}"
                f"{' (stopped)' if failed else ''} | {f'{smoke[0]}/{smoke[1]}' if smoke else '-'} "
                f"| {read or '?'} tok/s | {write or '?'} tok/s | {spent['read'] // 1000}k read, {spent['written'] // 1000}k written "
                f"| {hours} | {self.link(details, 'details')} |")

    def _bench_details(self, name, state, failed, now=None):
        plan = (state.get("plan") if now else None) or {"stories": [], "steps": []}
        steps = [s for s in plan["steps"] if s["name"] not in state["steps"]]  # still to come, as the stories
        stories = [s for s in plan["stories"] if s["name"] not in state["stories"]]
        lines = [f"# Benchmark of {name}, {state['stamp']}", "",
                 *([now, ""] if now else []),
                 f"Suite version {state['suite']}, seed {SEED}. One run of each step: a sample, not an average. "
                 f"The model's settings are those of its note ({self.model_link(name)}). "
                 + (f"**Stopped early: {failed}.**" if failed else ""), "", "## Steps", "",
                 "| Step | Own tests | Kept from earlier | Minutes | Ended | Model calls | Read | Written |",
                 "|---|---|---|---|---|---|---|---|"]
        for step, r in state["steps"].items():
            earlier = ", ".join(f"{s} {p}/{t}" for s, (p, t) in (r.get("graded") or {}).items() if s != step) or "-"
            work = r["work"]
            # The limit: of a step done before steps had none, in a benchmark carried on since.
            ended = (f"stopped at the {r['limit']}-minute limit" if r.get("hit_limit") else
                     "ended with `finish`" if r["finished"] else "ended on its own")
            lines.append(f"| {step} | {r['own'][0]}/{r['own'][1]} | {earlier} | {r['minutes']} | {ended} "
                         f"| {work['calls']} | {work['read']:,} | {work['written']:,} |")
        lines += [f"| {step['name']} |" + f" {GAP} |" * 7 for step in steps]
        speed = state.get("speed")
        if speed or now:
            lines += ["", "## Speed", "",
                      "Ollama's own counts, on a prompt of about 3,000 tokens, thinking off. Cold loads the model; warm "
                      "reads a prompt it has not seen; again repeats that prompt, and shows what Ollama reused of it.", "",
                      "| Run | Loading | Prompt read | Reading | Written | Writing |", "|---|---|---|---|---|---|"]
            for label in ("cold", "warm", "again"):
                if not speed:
                    lines.append(f"| {label} |" + f" {GAP} |" * 5)
                    continue
                r = speed[label]
                lines.append(f"| {label} | {r['load_s']} s | {r['read_tokens']} tokens in {r['read_s']} s "
                             f"| {r['read_rate'] or '?'} tok/s | {r['write_tokens']} tokens in {r['write_s']} s "
                             f"| {r['write_rate'] or '?'} tok/s |")
            lines += ["", "In the steps, the model door times each request, but a reply made of a tool call arrives "
                          "whole at its end, so it cannot tell reading from writing there: the steps show tokens only."]
        lines += ["", "Score over time (the step's own tests, with what the model had spent by then):", ""]
        def curve(snapshots):
            return ", ".join(f"{s['minute']} min: {s['passed']}/{s['total']} ({s['read'] // 1000}k read, "
                             f"{s['written'] // 1000}k written)" for s in snapshots)
        for step, r in state["steps"].items():
            if r["snapshots"]:
                lines.append(f"- {step}: {curve(r['snapshots'])}; at the end {r['own'][0]}/{r['own'][1]} after "
                             f"{r['minutes']} minutes")
        for step in steps:
            so_far = (state.get("snapshots") or {}).get(step["name"])
            lines.append(f"- {step['name']}: " + (f"{curve(so_far)}; " if so_far else "") + GAP)
        if state.get("smoke") or now:
            smoke = state.get("smoke")
            lines += ["", f"The finished reader opens its own stories: {f'{smoke[0]}/{smoke[1]}' if smoke else GAP}."]
        analysis = state["steps"].get("analysis")
        if analysis and analysis.get("said"):
            lines += ["", "## The analysis answers", "", "```", analysis["said"], "```"]
        elif any(s["name"] == "analysis" for s in steps):
            lines += ["", "## The analysis answers", "", GAP]
        by_test = {s["tests"] or s["name"]: (0, 0) for s in plan["stories"]}
        for story, st in state["stories"].items():
            passed, asked = by_test.get(st.get("tests") or story, (0, 0))
            by_test[st.get("tests") or story] = (passed + sum(1 for _, ok in st["checks"] if ok), asked + len(st["checks"]))
        if by_test:
            lines += ["", "## Stories by what they test", "", "| Tests | Checks passed |", "|---|---|"]
            lines += [f"| {tests} | {f'{passed}/{asked}' if asked else GAP} |" for tests, (passed, asked) in by_test.items()]
        lines += ["", "## Stories", "",
                  "Read these yourself: the checks only catch the obvious. Each timing is Ollama's own count.", ""]
        for story, s in state["stories"].items():
            lines += [f"### {story}", "", f"[[{s['file'][:-3]}|the story]], {s['words']} words. "
                      f"Loaded in {s['load_s']} s; read {s['read_tokens']} tokens in {s['read_s']} s, wrote "
                      f"{s['write_tokens']} in {s['write_s']} s.", ""]
            if s.get("thinking"):
                lines += [f"It thought first: [[{s['thinking'][:-3]}|what it thought]], {s['thinking_words']} words. "
                          "The tokens written count its thinking too.", ""]
            if s.get("ended") == "length":
                lines += [f"**It stopped at `Max tokens` ({s['limit']}) before it ended on its own**"
                          + (": all of it went on thinking, and the story is empty." if s.get("thinking") and not s["words"]
                             else "."), ""]
            lines += [f"- [{'x' if ok else ' '}] {what}" for what, ok in s["checks"]] + [""]
        for story in stories:
            lines += [f"### {story['name']}", "", GAP, ""]
        lines += ["## Code", "", "Each step's code, file by file, in a note beside its folder:", ""]
        lines += [f"- {self._code_link(r['kept'])}" for r in state["steps"].values() if r.get("kept")]
        lines += [f"- step {i} {step['name']}: {GAP}" for i, step in enumerate(plan["steps"], start=1)
                  if step in steps and step["kind"] == "agent"]
        return "\n".join(lines) + "\n"

    # ── The code each step left, as notes ──

    def _code_link(self, folder):
        """A link to a step folder's code note, named as the folder is; the folder's name alone while it has none."""
        return self.link(grading.code_note_path(folder), os.path.basename(folder))

    def benchmark_code(self, run):
        """Write the code note of each step folder of a run that has none yet (grading.code_note), and make the
        run's results link to them. Returns how many were written."""
        written, before = 0, None
        details = os.path.join(run, "results.md")
        for number, step, folder in grading.step_folders(run):
            note = grading.code_note_path(folder)
            if not os.path.exists(note):
                heading = f"{os.path.basename(run)}: step {number}, {step}"
                results = self.link(details, "the results") if os.path.exists(details) else None
                write_file(note, grading.code_note(folder, heading, results, before))
                written += 1
            before = (folder, f"step {number} ({step})")
        # A run written up before code notes lists its folders by name alone: each becomes a link to its note.
        try:
            with open(details, encoding="utf-8") as f:
                text = f.read()
        except OSError:
            return written
        fixed = text
        for _, _, folder in grading.step_folders(run):
            name = os.path.basename(folder)
            fixed = re.sub(rf"^- {re.escape(name)}$", lambda _m, folder=folder: f"- {self._code_link(folder)}", fixed,
                           flags=re.MULTILINE)
        if fixed != text:
            write_file(details, fixed)
        return written

    def sync_benchmark_code(self):
        """Every run under models/benchmarks/ given its code notes: the runs before code notes too. Looked at once
        an hour; a running benchmark writes its own as each step ends."""
        if self.now() - getattr(self, "_bench_code_at", -CODE_EVERY) < CODE_EVERY:
            return
        self._bench_code_at = self.now()
        top = self.benchmark_kind_folder("language")
        written = 0
        for name in sorted(os.listdir(top)) if os.path.isdir(top) else []:
            run = os.path.join(top, name)
            if os.path.isdir(run) and grading.step_folders(run):
                written += self.benchmark_code(run)
        if written:
            self.log(f"benchmarks: wrote {written} code note{'s' if written != 1 else ''}, one beside each step's folder")
