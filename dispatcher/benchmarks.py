#!/usr/bin/env python3
"""A model's benchmark: the job a ticked `Benchmark` box queues. This is a language model's; an image model's is
dispatcher/picture_benchmarks.py, queued, run and written up through the same steps here. What was made and what is still
to be is kept and worked out in dispatcher/benchmark_runs.py, for every kind alike.

It runs when the server is idle (work_queue, run_work), with the model to itself, and gives way to the owner's work:
a step stopped for that is run again from its start, and what was done before it is kept. Its results note is there in
full from the start, and fills in as it goes (_bench_report). What it does, in order (grading.py has what is fixed):

0. Times reading and writing with Ollama's own counts: one long prompt, three times (cold, warm, warm again).
1. Writes the story of each prompt note in `models/benchmarks/text to text/` straight from Ollama, timing the reading
   and the writing with Ollama's own counts.
2. Builds a small story reader in rounds, each a fresh agent round (`--prepared`) on the folder the last left,
   graded by hidden tests. A round takes as long as it takes; at the suite's snapshots, the folder is graded as it
   stands, giving a score over time.
3. Asks questions about the finished reference reader (a read-only round), and checks that the model's own reader
   opens its own stories.

The box is unticked as it begins. At the end the owner has `models/benchmarks/text to text/<model> <date>/` (the details,
the stories, each step's code) and a row under `## Benchmarks` on the model's note, which is written afresh when more is
added later. Only stories are ever added: the steps are the same for every model.
"""

import json
import os
import re
import shutil
import time

import benchmark_page
import game
import grading
import media
import models
from dispatcher import picture_benchmarks
from dispatcher.benchmark_runs import FROZEN, RETRIES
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

    def benchmarks_asked(self):
        """The models whose `Benchmark` box asks for a new benchmark, by name."""
        return self.benchmarkable([name for name, (model, _, _) in self.model_notes.items()
                                   if model and model["kind"] in models.BENCHMARKED and _asked(model)])

    def benchmarkable(self, names):
        """Those of these models a benchmark can run on now, in order: nothing wrong with the note, left alone a while,
        and the model on this server (in Ollama, or its files in the models folder)."""
        wanted = []
        for name in sorted(names):
            model, problems, path = self.model_notes.get(name) or (None, None, None)
            if (model and model["kind"] in models.BENCHMARKED and not problems
                    and not (model.get("delete") or "").lower() in models.YES and self.settled(path, "settle_settings")):
                wanted.append((name, model))
        found = [name for name, model in wanted if model["kind"] == "image" and name in self.media.image_models
                 and not models.on_disk(models.image_spec(model), self.media.comfy_models)]
        found += [name for name, model in wanted if model["kind"] == "edit" and name in self.media.edit_models
                  and not models.edit_missing(models.edit_spec(model), self.media.comfy_models)]
        found += [name for name, model in wanted if model["kind"] == "video" and name in self.media.video_models
                  and not models.video_missing(models.video_spec(model), self.media.comfy_models)]
        talking = [(name, model) for name, model in wanted if model["kind"] == "language"]
        tags = self._in_ollama() if talking else None  # with none wanted, Ollama is not even asked what it has
        if tags is not None:
            found += [name for name, model in talking if self._ollama_has(tags, model["ollama"])]
        return sorted(found)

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

    def run_benchmark(self, name, run=None):
        """Begin a new benchmark of a model, or go on with one of its benchmarks, `run`: make all that is left of it, of
        whatever kind. Returns what to say in the log."""
        state = self._bench_records()[run] if run else self._bench_begin(name)
        self._bench_going, self._bench_clock = self._bench_run(state), time.time()
        self._bench_by_hand = bool(state.get("asked") and state["frozen"])
        if not state.get("going"):
            state["tries"] = {}
        state["going"] = True
        for stood in ("cancelled", "stopped"):
            state.pop(stood, None)
        home = self._bench_home(state)
        os.makedirs(home, exist_ok=True)
        prompts = self._bench_prompts = self.benchmark_prompts(state["kind"])
        owner = os.path.basename(self.model_notes[name][2])
        running = self.load_state(owner)
        running["running"] = {"model": name, "round": "benchmark", "started": _stamp(), "doing": "benchmarking"}
        self.save_state(running)
        said = None
        try:
            self._unload_models()
            with self._stops_when(self._gives_way):
                (self._bench_go if state["kind"] == "language" else self._picture_go)(state, home, owner, prompts)
        except (game.Stopped, media.Stopped):
            said = self._bench_stopped(state, owner)
        finally:
            running = self.load_state(owner)
            running["running"] = None
            self.save_state(running)
        said = said or self._bench_waits(state) or self._bench_end(state, prompts)
        self._bench_put_down(state)
        return said

    def _bench_begin(self, name):
        """The record of a new benchmark, its folder and its note; and the box that asked for it unticked."""
        note, problems, path = self.model_notes[name]
        kind, suite = note["kind"], grading.load()
        version = (suite if kind == "language" else suite["pictures"])["version"]
        stamp, folder = _stamp(), self.benchmark_kind_folder(kind)
        n = 1
        while os.path.exists(os.path.join(folder, f"{name} {stamp}")):
            n += 1
            stamp = f"{_stamp()} ({n})"
        state = self._bench_new(kind, name, stamp, version, home=self._bench_rel(os.path.join(folder, f"{name} {stamp}")))
        os.makedirs(self._bench_home(state))
        note["benchmark"] = "no"
        self._write_model_note(name, note, problems, path)
        self.log(f"benchmark of {name}: starting, {'' if kind == 'language' else 'pictures '}suite version {version}")
        return state

    def _bench_waits(self, state):
        """What to log of a benchmark not done that VISOR.md's boxes, changed as it ran, left nothing to make for: it goes
        on by itself once they do. None for any other."""
        held = None if state["done"] else self._bench_held(state)
        return held and f"{state['model']}'s benchmark: waits, with what it has: {held}"

    def _bench_put_down(self, state):
        """A benchmark no longer runs: its record kept, and the notes and the queue brought into step with it."""
        self._bench_save(state)
        self._bench_going = self._bench_clock = self._bench_prompts = None
        self._upkeep(self.sync_benchmarks)
        self._upkeep(self.write_status)

    def _bench_stopped(self, state, owner):
        """A benchmark stopped part way: what it did is kept, and what it was doing is done again when it goes on. That is
        after the owner's work, when it gave way to that; when its turn comes again, cancelled; and frozen, once the
        owner unfreezes it."""
        name = state["model"]
        doing = (self.load_state(owner).get("running") or {}).get("doing", "benchmarking").split(" — ")[0]
        self._bench_heed(state)
        state.pop("snapshots", None)
        if self.stop.why == FROZEN or self.stop.why == CANCELLED and state["frozen"]:
            state["going"] = False
            state.pop("asked", None)
            self._bench_row_in(state)
            return (f"{name}'s benchmark: frozen, and stopped after {doing}" if self.stop.why == FROZEN else
                    f"{name}'s benchmark: cancelled while {doing}; it is frozen, and stays so")
        if self.stop.why == CANCELLED:
            state["cancelled"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.now()))
            state["stopped"] = f"Cancelled while {doing}."
            return f"{name}'s benchmark: cancelled while {doing}; it goes on when its turn comes again, last in line"
        self.go_on = True
        state["stopped"] = f"It gave way to your work while {doing}; that is done again after."
        return f"{name}'s benchmark: gave way to your work while {doing}; that is done again after"

    def _bench_doing(self, owner, said):
        state = self.load_state(owner)
        if state.get("running"):
            state["running"]["doing"] = said
            self.save_state(state)
            self._upkeep(self.write_status)

    def _bench_go(self, state, home, owner, prompts):
        """Everything left of a language model's benchmark, into the record. A story that fails is tried again after the
        others; a step on the spot, as each begins from what the one before left."""
        name, model, suite = state["model"], self.model_notes[state["model"]][0], grading.load()
        if not state["done"]:
            state["plan steps"] = [s["name"] for s in suite["steps"]]
            if state["suite"] != suite["version"]:
                # Begun on another version's steps, which are not this one's to go on from.
                state.update(suite=suite["version"], steps={}, last=None)
                state.pop("smoke", None)
        self._bench_progress(state)
        while True:
            units = self._bench_open(state, [u for u in self._story_left(state, prompts) if u["what"] != "step"])
            if not units:
                break
            unit = units[0]
            self._bench_may_go_on(state)
            try:
                if unit["what"] == "speed":
                    self._bench_doing(owner, "timing reading and writing")
                    state["speed"] = self._bench_speed(model)
                else:
                    self._bench_doing(owner, f"writing the story `{unit['key']}`")
                    prompt = next(p for p in prompts if p["name"] == unit["key"])
                    state["stories"][unit["key"]] = dict(self._bench_story(name, model, prompt, home), made=time.time(),
                                                         settings=self._bench_settings(state))
                self._bench_did(state, unit["id"])
            except game.GameError as error:
                self._bench_missed(state, unit["id"], error)
            self._bench_progress(state)
        for step in suite["steps"]:
            unit = f"step|{step['name']}"
            if step["name"] not in state["plan steps"]:
                continue
            while step["name"] not in state["steps"] and state["tries"].get(unit, 0) <= RETRIES:
                self._bench_may_go_on(state)
                self._bench_doing(owner, f"on step `{step['name']}`")
                result = self._bench_step(name, suite, step, state, home)
                state.pop("snapshots", None)
                if result.get("failed"):
                    self._bench_missed(state, unit, result["failed"])
                else:
                    state["steps"][step["name"]] = dict(result, made=time.time(), settings=self._bench_settings(state))
                    state["last"] = result.get("kept") or state["last"]
                    self._bench_did(state, unit)
                self._bench_progress(state)
            if step["name"] not in state["steps"]:
                break
        if state["last"] and not state.get("smoke"):
            state["smoke"] = grading.smoke(os.path.join(home, state["last"]))

    def _story_left(self, state, prompts):
        """What is left of a language model's benchmark (benchmark_runs.py says what a unit is)."""
        left = []
        def unit(id_, what, key, why, blocked=None):
            if why:
                left.append({"id": id_, "what": what, "key": key, "why": why, "blocked": blocked})
        if not state["done"] or "speed" in state["failed"]:
            unit("speed", "speed", None, self._bench_why(state, "speed", None, bool(state.get("speed"))))
        for prompt in prompts:
            id_, made = f"story|{prompt['name']}", state["stories"].get(prompt["name"]) or {}
            unit(id_, "thing", prompt["name"], self._bench_why(state, id_, prompt["name"], made.get("file")))
        before = None
        for step in state.get("plan steps") or [s["name"] for s in grading.load()["steps"]]:
            if step not in state["steps"]:
                unit(f"step|{step}", "step", step, "failed" if state["done"] else "first", before)
                before = f"step|{step}"
        return left

    @staticmethod
    def _story_pace(state, unit):
        """How long a unit is likely to take, in seconds, or None."""
        took = ([sum(s.get(part) or 0 for part in ("load_s", "read_s", "write_s")) for s in state["stories"].values()]
                if unit["what"] == "thing" else
                [r["minutes"] * 60 for r in state["steps"].values()] if unit["what"] == "step" else [])
        return sum(took) / len(took) if took else None

    # ── Speed ──

    def _bench_speed(self, model):
        """Reading and writing speed by Ollama's own counts, on a prompt long enough to mean something (the finished
        reference reader's code, about 3,000 tokens): cold (the model is loaded for it), warm (the model loaded, a
        prompt it has not seen), and warm again with the same prompt, which shows how much Ollama reuses of a prompt
        it has just read. Thinking is off here, whatever the model's note says, so the answer is all writing."""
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
        """Write one story with the model, through Ollama's own API, at the thinking level its note has ticked, and keep
        it, with what the model thought before it in `thinking/`, apart from the stories, which the reader's steps read.
        It may be as long as the model's context. Returns what was found."""
        think = models.think(model)
        request = {"model": model["ollama"], "stream": True,
                   "messages": [{"role": "user", "content": grading.story_message(prompt)}],
                   **({} if think is None else {"think": think}), "options": {"seed": SEED}}
        text, thought, last = [], [], {}
        for piece in game.stream(self.ollama, request, self.stop):
            message = piece.get("message") or {}
            text.append(message.get("content") or "")
            thought.append(message.get("thinking") or "")
            if piece.get("done"):
                last = piece
        if not last:
            raise game.GameError(f"the model `{model['ollama']}` broke off part way through its answer")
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
        return {"file": self._bench_rel(saved), "words": len(story.split()),
                "thinking": self._bench_rel(kept) if kept else None,
                "thinking_words": len(thinking.split()),
                # Why the answer ended: `stop`, the model ended it; `length`, it filled the context, this long.
                "ended": last.get("done_reason"), "context": self._context(model["ollama"]) or models.OLLAMA_CONTEXT,
                "checks": grading.check_story(prompt, story), "tests": prompt.get("tests"),
                "load_s": round((last.get("load_duration") or 0) / s, 2),
                "read_tokens": last.get("prompt_eval_count"), "read_s": round((last.get("prompt_eval_duration") or 0) / s, 2),
                "write_tokens": last.get("eval_count"), "write_s": round((last.get("eval_duration") or 0) / s, 2)}

    # ── Steps ──

    def _bench_step(self, name, suite, step, state, home):
        """One step: prepare its folder, run the round with its snapshots, grade. Returns what was found, or
        a dict with `failed` when the round could not start, or was cut off by something other than the model
        (grading.cut_off): what a model left of its own doing is its result, however poor."""
        work = os.path.join(self.work, f"bench-{slug(name)}-{step['name']}")
        stories = os.path.join(home, "stories")
        grading.prepare(step["name"], state["last"] and os.path.join(home, state["last"]), stories, work)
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
               "--live-log", self.live_log(f"benchmark {name}", name), *self._thinking(name)]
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
            return {"failed": f"it never started (exit {code})"}
        cut = grading.cut_off(out, code)
        if cut:
            shutil.rmtree(os.path.join(out, "workspace"), ignore_errors=True)
            return {"failed": f"cut off: {cut}"}
        result = {"run": run, "minutes": round(took, 1), "exit": code, "snapshots": snaps,
                  "work": grading.work_done(os.path.join(out, "model-calls.jsonl")),
                  "finished": os.path.exists(os.path.join(out, "finished.txt")), "lost": grading.ran_out(out)}
        kept = os.path.join(home, f"step {len(state['steps']) + 1} {step['name']}")
        if step["kind"] == "agent":
            workspace = os.path.join(out, "workspace")
            if os.path.isdir(workspace):
                grading.copy_work(workspace, kept)
                if os.path.exists(grading.code_note_path(kept)):
                    os.remove(grading.code_note_path(kept))  # of a step now done again
                result["kept"] = os.path.basename(kept)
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

    def _bench_end(self, state, prompts):
        """All that could be made is: the benchmark is done, its row and its samples written. With something that failed
        as often as it is tried, it is frozen, and its note says why. prompts: those there were as the run began."""
        name, left = state["model"], self._bench_left(state, prompts)
        # Whatever is left was given up, or waits on what was: nothing goes round for ever for a reason not foreseen.
        stuck = [u["id"] for u in left if self._bench_tries(state, u) > RETRIES] or [u["id"] for u in left]
        state.update(done=True, going=False, known=sorted(set(state["known"]) | {p["name"] for p in prompts}),
                     versions=self._picture_boxes())
        state.pop("asked", None)
        if stuck:
            why = self._bench_failures_said(state, stuck)
            self._bench_freeze(state, f"tried {RETRIES + 1} times, this still failed: {why}. Untick the box to have it tried "
                                      "again")
        self._bench_row_in(state)
        if state["kind"] != "language":
            self.picture_samples(state)
        self.log(f"benchmark of {name}: done, {state['home']}")
        return (f"{name}'s benchmark: " + (f"frozen, with {len(stuck)} that failed" if stuck else "done")
                + "; the result is on its note")

    def benchmark_failed(self, name, trace):
        """Something went wrong in visor itself: never tried again for ever. The benchmark is frozen, and its note says
        what it was."""
        state = self._bench_records().get(self.__dict__.get("_bench_going") or "")
        found = self.model_notes.get(name)
        if state is None:
            # It failed before there was a record of it: asked for once more, it is tried once more.
            if found and found[0] and _asked(found[0]):
                found[0]["benchmark"] = "no"
                self._write_model_note(name, *found)
            return
        state["going"] = False
        for stood in ("asked", "snapshots"):
            state.pop(stood, None)
        self._bench_freeze(state, f"something went wrong in visor itself: {trace.strip().splitlines()[-1].rstrip('.')}. Untick "
                                  "the box to have it go on")
        self._bench_put_down(state)

    def _bench_row_in(self, state):
        """The benchmark's row in the table under `## Benchmarks` on the model's note: added, or in place of the one it
        has. The note is read afresh first, as the owner may have changed it since the run began."""
        self.load_models()
        found = self.model_notes.get(state["model"])
        if not found or not found[0] or found[0]["kind"] != state["kind"]:
            return
        kind, details = state["kind"], self._bench_page(state)
        if not os.path.exists(details):
            self._bench_write(state)  # there to be linked to
        row = (self._bench_row if kind == "language" else self.picture_row)(state, details)
        head = {"language": ROW_HEAD, "video": picture_benchmarks.VIDEO_ROW_HEAD, "edit": picture_benchmarks.EDIT_ROW_HEAD,
                "image": picture_benchmarks.ROW_HEAD}[kind]
        note, problems, path = found
        lines = (note.get("benchmarks") or "").rstrip().splitlines() or head.splitlines()
        at = next((i for i, line in enumerate(lines) if line.startswith(f"| {state['stamp']} |")), None)
        lines[len(lines) if at is None else at:len(lines) if at is None else at + 1] = [row]
        note["benchmarks"] = "\n".join(lines)
        self._write_model_note(state["model"], note, problems, path)

    def _bench_suite_said(self, state):
        """The Suite cell of a row: the version, and what the row's numbers leave out."""
        failed = len(self._bench_failed(state) if state["kind"] == "language" else self._picture_failures(state))
        waits = len(state.get("waits") or {})
        level = self._bench_thinking(state) if state["kind"] == "language" else None
        return (f"{state['suite']}{f', thinking: {level}' if level else ''}{'' if state['done'] else ' (unfinished)'}"
                + (f", {failed} failed" if failed else "")
                + (f", {waits} without {'its' if waits == 1 else 'their'} picture" if waits else ""))

    @staticmethod
    def _bench_first_settings(state):
        """The short name of the settings (_bench_settings) a language model's benchmark began with, or None."""
        return next((made["settings"] for made in [*state["stories"].values(), *state["steps"].values()]
                     if made.get("settings")), None)

    def _bench_thinking(self, state):
        """The level a language model thought at in its benchmark, as its note had it then, or None when that is not known:
        before visor's notes had levels."""
        return ((state.get("settings") or {}).get(self._bench_first_settings(state)) or {}).get("Thinking")

    @staticmethod
    def _bench_failed(state):
        """What failed of a language model's benchmark and was not made since: [(the unit, why)]."""
        return sorted(state["failed"].items())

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

    def _bench_row(self, state, details):
        passed, total, spent = self._bench_totals(state)
        steps = " · ".join(f"{s} {r['own'][0]}/{r['own'][1]}" for s, r in state["steps"].items())
        smoke = state.get("smoke")
        read, write = self._bench_rates(state)
        hours = round(state["worked"] / 3600, 1)
        return (f"| {state['stamp']} | {self._bench_suite_said(state)} | {passed}/{total} | {steps or '-'} "
                f"| {f'{smoke[0]}/{smoke[1]}' if smoke else '-'} "
                f"| {read or '?'} tok/s | {write or '?'} tok/s | {spent['read'] // 1000}k read, {spent['written'] // 1000}k written "
                f"| {hours} | {self.link(details, 'details')} |")

    def _bench_details(self, state, now=None):
        """The results of a language model's benchmark, from under the owner's notes down, as lines. While it is not over,
        what is to come is in it too, as a gap (GAP)."""
        prompts, left = self._bench_coming(state, now)
        failed, coming = state["failed"], {unit["id"] for unit in left}
        plan = [s for s in grading.load()["steps"] if s["name"] in (state.get("plan steps") or [])] if left else []
        steps = [s for s in plan if f"step|{s['name']}" in coming]  # still to come, as the stories
        stories = {p["name"]: p for p in prompts if f"story|{p['name']}" in coming and p["name"] not in state["stories"]}
        again = {unit["id"] for unit in left if self._bench_tries(state, unit) <= RETRIES}
        waiting = bool(left) and not state["done"]
        first, level = self._bench_first_settings(state), self._bench_thinking(state)
        def could_not(unit, what):
            """A line on what failed, and whether it is tried again."""
            if unit not in failed:
                return []
            more = " It is tried again." if unit in again else ""
            return [f"{what}: {failed[unit]}{'' if failed[unit].endswith('.') else '.'}{more}", ""]
        def others(made):
            said = self._bench_other_settings(state, first, made.get("settings")) if made.get("settings") else None
            return [said, ""] if said else []
        lines = [f"Suite version {state['suite']}, seed {SEED}. One run of each step: a sample, not an average. "
                 f"The model's settings are those of its note ({self.model_link(state['model'])})"
                 + (f": it thought at the level `{level}` in the stories and the steps." if level not in (None, models.OFF) else
                    ": its thinking was off." if level else "."), "", "## Steps", "",
                 "| Step | Own tests | Kept from earlier | Minutes | Ended | Model calls | Read | Written | Made |",
                 "|---|---|---|---|---|---|---|---|---|"]
        for step, r in state["steps"].items():
            earlier = ", ".join(f"{s} {p}/{t}" for s, (p, t) in (r.get("graded") or {}).items() if s != step) or "-"
            work = r["work"]
            # The limit: of a step done before steps had none, in a benchmark carried on since.
            ended = (f"stopped at the {r['limit']}-minute limit" if r.get("hit_limit") else
                     "ended with `finish`" if r["finished"] else
                     "its last answer filled the context and was lost" if r.get("lost") else "ended on its own")
            lines.append(f"| {step} | {r['own'][0]}/{r['own'][1]} | {earlier} | {r['minutes']} | {ended} "
                         f"| {work['calls']} | {work['read']:,} | {work['written']:,} | {benchmark_page.when([r.get('made')]) or '-'} |")
        lines += [f"| {step['name']} |" + f" {GAP} |" * 8 for step in steps]
        lines += [""] + [line for unit in failed if unit.startswith("step|")
                         for line in could_not(unit, f"Step `{unit.split('|')[1]}` could not be run")]
        lines += [line for step, r in state["steps"].items() for line in [f"`{step}`: {said}" if said else said
                                                                          for said in others(r)]]
        lines += could_not("speed", "The speed test could not be run")
        lines = lines[:-1] if not lines[-1] else lines
        speed = state.get("speed")
        if speed or waiting:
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
        if state.get("smoke") or waiting:
            smoke = state.get("smoke")
            lines += ["", f"The finished reader opens its own stories: {f'{smoke[0]}/{smoke[1]}' if smoke else GAP}."]
        analysis = state["steps"].get("analysis")
        if analysis and analysis.get("said"):
            lines += ["", "## The analysis answers", "", "```", analysis["said"], "```"]
        elif any(s["name"] == "analysis" for s in steps):
            lines += ["", "## The analysis answers", "", GAP]
        by_test = {p.get("tests") or name: (0, 0) for name, p in stories.items()}
        for story, st in sorted(state["stories"].items()):
            passed, asked = by_test.get(st.get("tests") or story, (0, 0))
            by_test[st.get("tests") or story] = (passed + sum(1 for _, ok in st["checks"] if ok), asked + len(st["checks"]))
        if by_test:
            lines += ["", "## Stories by what they test", "", "| Tests | Checks passed |", "|---|---|"]
            lines += [f"| {tests} | {f'{passed}/{asked}' if asked else GAP} |" for tests, (passed, asked) in by_test.items()]
        lines += ["", "## Stories", "",
                  "Read these yourself: the checks only catch the obvious. Each timing is Ollama's own count.", ""]
        for story in sorted({*state["stories"], *stories, *(unit.split("|", 1)[1] for unit in failed if unit.startswith("story|"))}):
            s = state["stories"].get(story)
            if not s:
                lines += [f"### {story}", "", *(could_not(f"story|{story}", "It could not be written") or [GAP, ""])]
                continue
            lines += [f"### {story}", "", f"[[{s['file'][:-3]}|the story]], {s['words']} words. "
                      f"Loaded in {s['load_s']} s; read {s['read_tokens']} tokens in {s['read_s']} s, wrote "
                      f"{s['write_tokens']} in {s['write_s']} s."
                      + (f" Written {benchmark_page.when([s['made']])}." if s.get("made") else ""), "", *others(s),
                      *could_not(f"story|{story}", "It could not be written again")]
            if s.get("thinking"):
                lines += [f"It thought first: [[{s['thinking'][:-3]}|what it thought]], {s['thinking_words']} words. "
                          "The tokens written count its thinking too.", ""]
            if s.get("ended") == "length":
                # The limit: of a story written while a model's note had a cap on its answers.
                lines += [(f"**It stopped at `Max tokens` ({s['limit']}) before it ended on its own**" if s.get("limit") else
                           f"**It filled the model's context length ({s['context']}) before it ended on its own**")
                          + (": all of it went on thinking, and the story is empty." if s.get("thinking") and not s["words"]
                             else "."), ""]
            lines += [f"- [{'x' if ok else ' '}] {what}" for what, ok in s["checks"]] + [""]
        lines += ["## Code", "", "Each step's code, file by file, in a note beside its folder:", ""]
        lines += [f"- {self._code_link(os.path.join(self._bench_home(state), r['kept']))}" for r in state["steps"].values()
                  if r.get("kept")]
        lines += [f"- step {i} {step['name']}: {GAP}" for i, step in enumerate(plan, start=1)
                  if step in steps and step["kind"] == "agent"]
        return lines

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
