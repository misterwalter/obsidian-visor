#!/usr/bin/env python3
"""The record visor keeps of each benchmark, and what it does with it: every kind of benchmark works alike through here.

Each benchmark, one model's run through its kind's prompts, has a folder in the notes with its `results.md`, and a record
in the state folder's `benchmarks/`: what was made (and when, from what words, with what settings), what failed, and what
the owner asked. The note is written from the record (_bench_write), whole, whenever either changes; what the owner writes
and ticks in the note is taken into the record first (_bench_heed; benchmark_page.py says what is theirs).

What is still to be made is worked out afresh each time, by looking (_bench_left, and for each kind _story_left or
_picture_left): a prompt added since, more seeds asked for, a box ticked in VISOR.md that asks for more of each prompt, what
failed, a file that is gone, and what was not possible then and is now (a prompt guide written, a fast mode). Changing a prompt's words, the guide or the Prompt writer asks for
nothing. So a benchmark's first run, one carried on after it was stopped and one added to a year later are the same work:
make what is left. VISOR.md's seeds and boxes are read again before each thing is made (_bench_look), so a change to them
reaches a benchmark that is running through what is left of it. It runs because (sync_benchmarks):

- its box on the model's note was ticked: that always begins a new one, which runs until it is done;
- the owner ticked `Make them now` on its results note, even when it is frozen, or unfroze it with something left;
- `Benchmarks catch up` is ticked in VISOR.md, and there is something left, an hour after what is left last changed.

Only a model's newest benchmark runs by itself, and only while its `Freeze Benchmark` box is unticked. What fails is
tried again RETRIES times, after everything else; a benchmark with something that still fails is frozen by visor, which
says why in the note, under the owner's own notes. One whose model VISOR.md's boxes leave nothing to make for is held
(_bench_held): it waits, not done, and goes on by itself once one of them is ticked. A result the owner may not like (a bad picture, a refusal, a step
whose tests fail) is no failure: it is what the benchmark is for, and is never made again.

A unit is one thing to make: {"id": its name (`<prompt>|<version>|<seed>`, `<prompt>|rewrite`, `story|<prompt>`,
`step|<step>`...), "what": the kind of thing, "key": its prompt, "why": why it is still to be made, "blocked": the unit it
waits on, or None}.
"""

import hashlib
import json
import os
import re
import time

import benchmark_page
import game
import grading
import media
import models
from dispatcher.notes import _changed, write_file

RETRIES = 3    # how many times more what failed is tried, before the benchmark is frozen
REST = 3600    # seconds after the last change (a prompt, the seeds, a file gone) before a benchmark catches up by itself
FROZEN = "its benchmark was frozen"
RESULTS = "results.md"
# What each kind's prompts and what it makes are called: (its prompts, one of what it makes, several).
NOUNS = {"language": ("writing", "story", "stories"), "image": ("image", "picture", "pictures"),
         "edit": ("edit", "edit", "edits"), "video": ("video", "clip", "clips")}
# The lines of a model's note that change nothing in what it makes.
NO_SETTINGS = ("benchmark", "benchmarks", "delete", "fetch", "fast", "default", "about", "guide", "prompt guide", "download",
               "sha-256", "kind", "problems", "unused", "ollama", "modelfile")
PICTURES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")


def _listed(said):
    return " and ".join([", ".join(said[:-1])] * (len(said) > 1) + said[-1:])


class BenchmarkRuns:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    # ── The record ──

    def _bench_run(self, state):
        """What a benchmark is known by: its kind's folder, its model and when it began."""
        return f"{os.path.basename(self.benchmark_kind_folder(state['kind']))}/{state['model']} {state['stamp']}"

    def _bench_file(self, run):
        return os.path.join(self.state_dir, "benchmarks", *run.split("/")) + ".json"

    def _bench_records(self):
        """Every benchmark's record: {run: state}. Read once; from then on what visor holds is what it saves."""
        if "_bench_kept" not in self.__dict__:
            self._bench_kept = {}
            top = os.path.join(self.state_dir, "benchmarks")
            for kind in sorted(os.listdir(top)) if os.path.isdir(top) else []:
                folder = os.path.join(top, kind)
                for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
                    if name.endswith(".json"):
                        with open(os.path.join(folder, name), encoding="utf-8") as f:
                            self._bench_kept[f"{kind}/{name[:-len('.json')]}"] = json.load(f)
        return self._bench_kept

    def _bench_save(self, state):
        """Keep a record. While its benchmark runs, the time since it was last kept is added to what it has taken."""
        now, since = time.time(), getattr(self, "_bench_clock", None)
        if since is not None:
            state["worked"] = state.get("worked", 0) + now - since
            self._bench_clock = now
        run = self._bench_run(state)
        self._bench_records()[run] = state
        path = self._bench_file(run)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".part", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(path + ".part", path)

    def _bench_new(self, kind, model, stamp, suite, **more):
        """The record of a benchmark with nothing made yet."""
        return {"kind": kind, "model": model, "stamp": stamp, "suite": suite, "done": False, "frozen": False, "shown": False,
                "worked": 0, "notes": "", "say": [], "known": [], "failed": {}, "tries": {}, "missing": {}, "settings": {},
                **({"stories": {}, "steps": {}, "last": None} if kind == "language" else
                   {"rewrites": {}, "pictures": {}, "improved": {}, "waits": {}}), **more}

    def _bench_home(self, state):
        """The folder a benchmark's results are kept in: where the owner has it now."""
        return os.path.join(self.tasks, *state["home"].split("/"))

    def _bench_page(self, state):
        return os.path.join(self._bench_home(state), RESULTS)

    def _bench_rel(self, path):
        """A path in the notes as a record keeps it, and as a link names it."""
        return os.path.relpath(path, self.tasks).replace(os.sep, "/")

    def _bench_there(self, rel):
        return bool(rel) and os.path.isfile(os.path.join(self.tasks, rel))

    def _bench_settings(self, state):
        """The model's settings as its note has them now, kept in the record once under a short name: the name, so that
        what was made with others can be told apart."""
        model = (self.model_notes.get(state["model"]) or ({},))[0] or {}
        called = {line.lower(): line for line, _ in models.LINES[state["kind"]]}
        now = {called.get(key, key.capitalize()): value for key, value in sorted(model.items())
               if key not in NO_SETTINGS and isinstance(value, str) and value}
        if model.get("modelfile"):
            now["Modelfile"] = hashlib.sha256(model["modelfile"].strip().encode()).hexdigest()[:8]
        name = hashlib.sha256(json.dumps(now, sort_keys=True).encode()).hexdigest()[:8]
        state.setdefault("settings", {}).setdefault(name, now)
        return name

    def _bench_other_settings(self, state, first, made):
        """What was different in the model's settings when something was made, against `first`, the settings of the
        first of its kind: a line for the results, or None."""
        kept = state.get("settings") or {}
        if made == first or made not in kept or first not in kept:
            return None
        # (`Thinks` and `Max tokens` are an older visor's: gone from every note, so no change of this model's)
        then, now = ({k: v for k, v in kept[which].items() if k not in ("Thinks", "Max tokens")} for which in (first, made))
        if then == now:
            return None
        said = [f"`{key}`" if key == "Modelfile" else f"`{key}: {now.get(key, '')}` ({then.get(key) or 'none'} before)"
                for key in sorted(set(then) | set(now)) if then.get(key) != now.get(key)]
        return f"Made after the model's settings changed: {', '.join(said)}."

    # ── What the owner writes and ticks in the note ──

    def _bench_heed(self, state):
        """Take in what the owner has done in a benchmark's note since visor wrote it: the boxes, their notes, and
        where its links lead. Returns the note's text, or None when it is not there."""
        path = self._bench_page(state)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            return None
        if text == self._bench_wrote().get(path):
            return text
        found = benchmark_page.read_top(text)
        # shown, asking: the boxes as they were last seen, so that each tick counts once however long the note stands.
        if found["frozen"] is not None and found["frozen"] != state.get("shown"):
            state["shown"] = state["frozen"] = found["frozen"]
            self._bench_by_hand = False
            # The last tick counts: unfreezing asks for what is left, what had failed tried as often as at first, and
            # freezing takes back what was asked before.
            if state["frozen"]:
                state.pop("asked", None)
            else:
                state.update(asked=True, tries={})
        if found["make"] and not state.get("asking"):
            state.update(asked=True, tries={})
        state["asking"] = found["make"]
        if found["frozen"] is not None:
            state["notes"] = found["notes"]
        self._bench_follow(state, text)
        return text

    def _bench_wrote(self):
        """Each results note as visor last wrote it."""
        return self.__dict__.setdefault("_bench_written_last", {})

    def _bench_media(self, state):
        """Every file a record says was made: [(the unit's name, the record's entry that names it, under what, the
        kinds of file it may be)]. A clip's stills are a list."""
        for prompt, story in (state.get("stories") or {}).items():
            yield f"story|{prompt}", story, "file", (".md",)
        for drawn, shots in (state.get("pictures") or {}).items():
            for shot in shots:
                yield (f"{drawn}|{shot['seed']}", shot, "file", media.VIDEO if state["kind"] == "video" else PICTURES)
                if shot.get("frames"):
                    yield f"{drawn}|{shot['seed']}|stills", shot, "frames", PICTURES
        for key, parts in (state.get("improved") or {}).items():
            for part, made in parts.items():
                yield f"{key}|{part}", made, "file", PICTURES

    def _bench_follow(self, state, text):
        """Where a file the owner moved is now. The note's own link says, when it leads to a file of the right kind: the
        notes app changes it when a file is moved there, and the owner may. Else, for a run's folder moved or renamed
        outside the notes app, the same place in the folder."""
        links, page = benchmark_page.media_links(text), self._bench_page(state)
        def now(kept, link, endings):
            leads = link and self._bench_leads(link, page, endings)
            if leads or self._bench_there(kept):
                return leads or kept
            within = "/".join(kept.split("/")[-3 if kept.split("/")[-2:-1] == ["frames"] else -2:])
            within = self._bench_rel(os.path.join(self._bench_home(state), within))
            return within if self._bench_there(within) else kept
        for unit, entry, field, endings in list(self._bench_media(state)):
            link = links.get(unit)
            if field == "frames":
                each = link if link and len(link) == len(entry[field]) else [None] * len(entry[field])
                entry[field] = [now(kept, one, endings) for kept, one in zip(entry[field], each)]
            else:
                entry[field] = now(entry[field], link, endings)

    def _bench_leads(self, link, page, endings):
        """The file a link in a note leads to, as the notes app finds it (from the top of the notes, from the note's own
        folder, or by the end of its path), as a record keeps it; None when it leads to none, or to the wrong kind."""
        if endings == (".md",) and not link.lower().endswith(".md"):
            link += ".md"
        if not link.lower().endswith(endings):
            return None
        for top in (self.tasks, os.path.dirname(page), os.path.dirname(os.path.abspath(self.tasks))):
            path = os.path.normpath(os.path.join(top, link))
            if os.path.isfile(path):
                return self._bench_rel(path)
        every = self.__dict__.get("_bench_every_file")
        if every is None:
            # Looked through once a pass, and only when a link leads nowhere else.
            every = self._bench_every_file = {}
            for folder, dirs, files in os.walk(self.tasks):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for name in files:
                    every.setdefault(name.lower(), []).append(os.path.join(folder, name))
        end = "/" + link.lower().lstrip("./")
        for path in every.get(os.path.basename(link).lower(), []):
            if ("/" + self._bench_rel(path).lower()).endswith(end):
                return self._bench_rel(path)
        return None

    # ── The note ──

    def _bench_write(self, state, now=None, left=None):
        """Write a benchmark's note from its record, when it says something else than it does. now: where the run is,
        while it is going. Returns whether the note says it: not while the owner is writing in it."""
        path = self._bench_page(state)
        old, wrote = self._bench_heed(state), self._bench_wrote().get(path)
        notes = "\n\n".join(part for part in [state.get("notes") or "", "\n".join(state.get("say") or [])] if part)
        said, make = (now, False) if now else self._bench_stands(state, self._bench_left(state) if left is None else left)
        body = self._bench_details(state, now) if state["kind"] == "language" else self.picture_details(state, now)
        text = "\n".join(benchmark_page.top(state["model"], state["stamp"], said, make, state["frozen"], notes) + body) + "\n"
        if text != old:
            if (old is not None and old != wrote and not self.settled(path, "settle_settings")
                    and benchmark_page.unticked(old) != benchmark_page.unticked(wrote or "")):
                return False  # they are at it: written once they have left it alone, or as the next thing is made
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write_file(path, text)
        self._bench_wrote()[path] = text
        state.update(shown=state["frozen"], asking=False, notes=notes, say=[])
        return True

    def _bench_things(self, state, units):
        """What some units are, counted: `3 pictures and 1 Fix hands or Finish pass`."""
        _, one, many = NOUNS[state["kind"]]
        count = {what: [u for u in units if u["what"] == what] for what in ("thing", "stills", "checks", "speed", "step")}
        improves = sum(1 for u in units if u["what"] in ("hands", "finish"))
        said = []
        def several(n, what, whats):
            return f"{n} {what if n == 1 else whats}"
        if count["thing"]:
            said.append(several(len(count["thing"]), one, many))
        if improves:
            said.append(several(improves, "Fix hands or Finish pass", "Fix hands or Finish passes"))
        for what in ("stills", "checks"):
            if count[what]:
                said.append(f"the {'still frames' if what == 'stills' else what} of {several(len(count[what]), one, many)}")
        if count["speed"]:
            said.append("the speed test")
        if count["step"]:
            said.append(f"step{'s' if len(count['step']) > 1 else ''} "
                        + _listed([f"`{u['key']}`" for u in count["step"]]))
        return _listed(said) or "nothing"

    def _bench_takes(self, state, left):
        """How long what is left is likely to take, in seconds, from what this benchmark's own took; None when nothing
        says."""
        pace = self._story_pace if state["kind"] == "language" else self._picture_pace
        each = [pace(state, unit) for unit in left]
        return sum(s for s in each if s is not None) if any(s is not None for s in each) else None

    def _bench_stands(self, state, left):
        """What the note says at its top of a benchmark that is not running: (it, whether the owner can ask for what is
        left)."""
        prompts, one, many = NOUNS[state["kind"]]
        things, takes = self._bench_things(state, left), self._bench_takes(state, left)
        things += "" if takes is None else f", {benchmark_page.about(takes)}"
        place = self._bench_place(state)
        newest = self._bench_is_newest(state)
        nowhere = ("There is no note for this model in `models/` now, so nothing more can be made." if place == "gone" else
                   "The model is not on this server now, so nothing more can be made until it is." if place == "away" else "")
        def sum_of(why):
            return [u for u in left if u["why"] == why]
        held = self._bench_held(state)
        if held and not nowhere and not left:
            return (f"Nothing more is made for it now: {held}." if state["done"] else
                    f"**Not finished.** It waits: {held}. It goes on once that is changed."), False
        if state["done"] and not left:
            return nowhere or (f"No {prompts} prompts have been added since this benchmark last ran, and nothing it made is "
                               "missing."), False
        if not state["done"]:
            stopped = f"**{state['stopped']}**" if state.get("stopped") else "**Not finished.**"
            said = f"{stopped} Still to be made: {things}. "
            if nowhere:
                return said + nowhere, False
            if state.get("asked") or (newest and not state["frozen"]):
                return said + "It goes on when the server is next idle and its turn comes.", False
            return said + ("It is frozen: untick the box and it goes on from there by itself, or have it all made now, once."
                           if state["frozen"] else "A newer benchmark of this model was begun, so this one goes on only if "
                                                   "you ask for it."), True
        parts = []
        if sum_of("new"):
            n = len({u["key"] for u in sum_of("new")})
            parts.append(f"{n} {prompts} prompt{'s have' if n > 1 else ' has'} been added since this benchmark last ran")
        if sum_of("seeds"):
            n = len(sum_of("seeds"))
            parts.append(f"`Benchmark seeds` now asks for {n} more {one if n == 1 else many}")
        if sum_of("boxes"):
            parts.append(f"`VISOR.md`'s boxes now also ask for {self._bench_things(state, sum_of('boxes'))}")
        for why, what, whats in (("possible", *["could not be made before, and can be now"] * 2), ("failed", *["failed"] * 2),
                                 ("missing", "is no longer where this page had it", "are no longer where this page had them")):
            units = sum_of(why)
            if units:
                parts.append(f"{self._bench_things(state, units)} {what if len(units) == 1 else whats}")
        said = f"**{'; '.join(parts)}.** In all: {things}. "
        if nowhere:
            return said + nowhere, False
        if state.get("asked"):
            return said + "You asked for it: it is made when the server is next idle.", False
        if self.benchmarks_catch_up and newest and not state["frozen"]:
            return said + ("Visor makes it by itself when the server is next idle, an hour after the last change."), True
        return (said + ("It is frozen, so visor does not make it by itself." if state["frozen"] else "")).rstrip(), True

    def _bench_held(self, state):
        """Why VISOR.md's boxes leave nothing to make for a benchmark's model, or None. They say nothing of a language
        model's."""
        return None if state["kind"] == "language" else self._picture_held(state)

    def _bench_place(self, state):
        """Whether more can be made for a benchmark: `here`; `away`, its model is not on this server; `gone`, no note
        of the models folder is of that name and kind, or it cannot be used."""
        found = self.model_notes.get(state["model"])
        if not found or not found[0] or found[0]["kind"] != state["kind"]:
            return "gone"
        away = self.__dict__.get("_bench_away")
        return "away" if away and state["model"] in away else "here"

    def _bench_is_newest(self, state):
        """Whether no newer benchmark of the same model and kind is there: only the newest runs by itself."""
        pages = self.__dict__.get("_bench_pages") or {}
        return not any(other["kind"] == state["kind"] and other["model"] == state["model"]
                       and other["stamp"] > state["stamp"] and run in pages
                       for run, other in self._bench_records().items())

    # ── What is left ──

    def benchmark_prompts(self, kind):
        """A kind's prompts, those that can be used: with words in them, and for an edit a picture named."""
        folder = self.benchmark_kind_folder(kind)
        if kind == "language":
            return [p for p in grading.prompts(folder) if p["prompt"]]
        return [p for p in grading.picture_prompts(folder) if p["prompt"] and (p["picture"] or kind != "edit")]

    def _bench_left(self, state, prompts=None):
        """Everything still to be made for a benchmark, in the order it is made. Nothing, while its model has no note
        that can be used: what it needs is not known."""
        if self._bench_place(state) == "gone":
            return []
        prompts = self.benchmark_prompts(state["kind"]) if prompts is None else prompts
        return self._story_left(state, prompts) if state["kind"] == "language" else self._picture_left(state, prompts)

    def _bench_coming(self, state, now):
        """What a results note shows as still to come: (the prompts, what is left of them). While the benchmark runs, those
        it began with; while it waits, unfinished or part way through adding more, those there are now; else none."""
        running = self.__dict__.get("_bench_going") == self._bench_run(state) and self.__dict__.get("_bench_prompts") is not None
        if not (now or not state["done"] or state.get("going")):
            return [], []
        prompts = self._bench_prompts if running else self.benchmark_prompts(state["kind"])
        return prompts, self._bench_left(state, prompts)

    def _bench_why(self, state, unit, key, made, others=False, was=True):
        """Why a unit is still to be made, or None when it is there. made: what the record has of it, a file's path or
        True. others: whether the same prompt's other seeds were made. was: whether VISOR.md's boxes asked for its like
        when the benchmark was last done."""
        if made is True or made and self._bench_there(made):
            return None
        return ("missing" if made else "failed" if unit in state["failed"] else "first" if not state["done"] else
                "new" if key not in state["known"] else "seeds" if others else "possible" if was else "boxes")

    def _bench_rested(self, state, left):
        """Whether it has been REST since the last change that left something to make: until then the owner may be
        adding more, or a file on its way to where they move it."""
        seen, last = self._bench_seen(), 0
        for unit in left:
            if unit["why"] == "new":
                last = max(last, seen["prompts"].get(state["kind"], {}).get(unit["key"], [None, 0])[1])
            elif unit["why"] == "seeds":
                last = max(last, seen["seeds"][1])
            elif unit["why"] == "boxes":
                last = max(last, seen["boxes"][1])
            elif unit["why"] == "missing":
                last = max(last, state["missing"].get(unit["id"], 0))
        return self.now() - last >= REST

    def _bench_seen(self):
        """When each prompt's own words, how many seeds are asked for and which boxes are ticked last changed: {"prompts":
        {kind: {name: [what it says, when]}}, "seeds": [how many, when], "boxes": [the versions, when]}. A prompt's note changes too when visor adds samples to it,
        which is no change of the prompt."""
        if "_bench_seen_kept" not in self.__dict__:
            try:
                with open(os.path.join(self.state_dir, "benchmark-seen.json"), encoding="utf-8") as f:
                    self._bench_seen_kept = json.load(f)
            except (OSError, ValueError):
                self._bench_seen_kept = {"prompts": {}, "seeds": [self.benchmark_seeds, 0]}
        return self._bench_seen_kept

    def _bench_look_at_prompts(self):
        seen = self._bench_seen()
        before = json.dumps(seen)
        if seen["seeds"][0] != self.benchmark_seeds:
            seen["seeds"] = [self.benchmark_seeds, self.now()]
        if (seen.get("boxes") or [None])[0] != self._picture_boxes():
            seen["boxes"] = [self._picture_boxes(), self.now()]
        for kind in models.BENCHMARKED:
            had, has = seen["prompts"].get(kind), {}
            for prompt in self.benchmark_prompts(kind):
                says = hashlib.sha256(json.dumps({k: v for k, v in prompt.items() if k != "path"}, sort_keys=True)
                                      .encode()).hexdigest()[:12]
                was = (had or {}).get(prompt["name"])
                # Those there when visor first looks were there before.
                has[prompt["name"]] = (was if was and was[0] == says else
                                       [says, 0 if had is None else min(self.now(), _changed(prompt["path"]))])
            seen["prompts"][kind] = has
        if json.dumps(seen) != before:
            write_file(os.path.join(self.state_dir, "benchmark-seen.json"), json.dumps(seen, indent=1))

    # ── Every pass: the notes, and what is to run ──

    def sync_benchmarks(self):
        """Bring every benchmark's note and record into step, and work out which are to run, in what order
        (benchmark_queue), and how far behind they are, for VISOR.md. Between jobs: a benchmark that runs keeps its own."""
        self._bench_every_file = self._bench_seer = None  # looked for afresh each pass
        self._bench_from_before()
        self._bench_look_at_prompts()
        pages = self._bench_find_pages()
        self._bench_pages = pages
        states = {run: self._bench_records()[run] for run in pages if run in self._bench_records()}
        kept = {run: json.dumps(state) for run, state in states.items()}
        for state in states.values():
            self._bench_heed(state)
        left = {run: self._bench_left(state) for run, state in states.items()}
        wanted = {state["model"] for run, state in states.items() if left[run] or not state["done"] or state.get("asked")}
        self._bench_away = wanted - set(self.benchmarkable(wanted)) if wanted else set()
        queue, behind = [], {"runs": 0, "seconds": None, "frozen": 0}
        for run, state in states.items():
            gone = {u["id"] for u in left[run] if u["why"] == "missing"}
            state["missing"] = {unit: state["missing"].get(unit, self.now()) for unit in sorted(gone)}
            if state["done"] and not left[run]:
                state.pop("asked", None)  # there is nothing left of what was asked
            here, newest = self._bench_place(state) == "here", self._bench_is_newest(state)
            takes = self._bench_takes(state, left[run])
            by_hand = bool(state.get("asked"))
            if here and newest and left[run]:
                behind["frozen" if state["frozen"] else "runs"] += 1
                if not state["frozen"] and takes is not None:
                    behind["seconds"] = (behind["seconds"] or 0) + takes
            # One that VISOR.md's boxes leave nothing to make for is in the queue to say so, behind those that can run.
            held = None if state["done"] or left[run] else self._bench_held(state)
            alone = newest and not state["frozen"] and (
                not state["done"] or self.benchmarks_catch_up and left[run]
                and (state.get("going") or self._bench_rested(state, left[run])))
            if here and (by_hand or alone):
                things = self._bench_things(state, left[run]) + ("" if takes is None else f", {benchmark_page.about(takes)}")
                asked = by_hand or not state["done"]
                queue.append({"model": state["model"], "run": run, "held": held,
                              # A cancelled one goes behind the rest; then what the owner asked for, one begun first;
                              # then what is soonest done.
                              "order": (1 if held else 0, state.get("cancelled") or "", 0 if asked else 1, 0 if state.get("going") else 1,
                                        takes or 0, run),
                              "said": f"{self.model_link(state['model'])}, its benchmark of {state['stamp']}, "
                                      + ("to finish: " if not state["done"] else "what you asked for: " if by_hand else
                                         "catching up: ") + things})
            self._bench_write(state, left=left[run])
            if json.dumps(state) != kept[run]:
                self._bench_save(state)
        self._bench_waiting = sorted(queue, key=lambda work: work["order"])
        self.benchmarks_behind = self._bench_behind_said(behind)

    def _bench_behind_said(self, behind):
        """How far the benchmarks are behind, for VISOR.md."""
        n, frozen = behind["runs"], behind["frozen"]
        said = (f"{n} benchmark{'s are' if n > 1 else ' is'} behind"
                + ("" if behind["seconds"] is None else f", {benchmark_page.about(behind['seconds'])} of work") if n else
                "No benchmark is behind")
        return said + (f"; {frozen} more {'are' if frozen > 1 else 'is'} frozen with something left to make" if frozen else "") + "."

    def benchmark_queue(self):
        """The benchmarks to run, in order: [{"model", "run": which one of its benchmarks, or None for a new one,
        "said", "held": why it cannot run as VISOR.md's boxes are, or None}]. New ones the owner asked for come with the
        begun ones they asked for, before any that catches up."""
        waiting = [w for w in self.__dict__.get("_bench_waiting") or [] if w["run"] != self.__dict__.get("_bench_going")]
        new = []
        for name in self.benchmarks_asked():
            held = self._bench_held({"model": name, "kind": self.model_notes[name][0]["kind"]})
            new.append({"model": name, "run": None, "held": held, "order": (1 if held else 0, "", 0, 1, -1, name),
                        "said": f"{self.model_link(name)}, its benchmark"})
        return sorted(waiting + new, key=lambda work: work["order"])

    def _bench_find_pages(self):
        """Every benchmark's results note, and a record made for each that has none: {run: its path}. The note's first
        line says which benchmark it is, so a run's folder may be renamed, or moved within the benchmarks' folder."""
        records, found = self._bench_records(), {}
        for kind in models.BENCHMARKED:
            top = self.benchmark_kind_folder(kind)
            for name in sorted(os.listdir(top)) if os.path.isdir(top) else []:
                path = os.path.join(top, name, RESULTS)
                titled = self._bench_titled(path)
                if not titled:
                    continue
                run = f"{os.path.basename(top)}/{titled}"
                if run not in records:
                    self._upkeep(lambda path=path, kind=kind: self._bench_adopt(path, kind))
                if run in records and (run not in found or records[run]["home"] == self._bench_rel(os.path.dirname(path))):
                    found[run] = path
        lost = {run.split("/", 1)[1]: run for run in records if run not in found}
        if lost:
            for folder, dirs, files in os.walk(self.benchmark_folder()):
                dirs[:] = [d for d in dirs if not d.startswith(".") and not grading.STEP_FOLDER.match(d)
                           and d not in ("pictures", "videos", "stories", "thinking")]
                run = lost.get(self._bench_titled(os.path.join(folder, RESULTS))) if RESULTS in files else None
                if run:
                    found.setdefault(run, os.path.join(folder, RESULTS))
        for run, path in found.items():
            records[run]["home"] = self._bench_rel(os.path.dirname(path))
        return found

    @staticmethod
    def _bench_titled(path):
        """`<model> <stamp>` of the benchmark whose results note this is, or None."""
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                said = benchmark_page.title(f.readline())
        except OSError:
            return None
        return " ".join(said) if said else None

    # ── Benchmarks from before visor kept a record of each ──

    def _bench_from_before(self):
        """The benchmark an earlier visor had not finished, all it kept (`benchmark.json`), given a record like any
        other. One that had been cancelled then stayed as it was until asked for again: it is frozen, and says so."""
        path = os.path.join(self.state_dir, "benchmark.json")
        try:
            with open(path, encoding="utf-8") as f:
                old = json.load(f)
        except (OSError, ValueError):
            return
        kind = old.get("kind", "language")
        state = dict(self._bench_new(kind, old["model"], old["stamp"], old["suite"]), **benchmark_page.from_old(old))
        home = os.path.join(self.benchmark_kind_folder(kind), f"{old['model']} {old['stamp']}")
        state["home"] = self._bench_rel(home)
        self._bench_date(state)
        found = self.model_notes.get(old["model"])
        if found and found[0] and (found[0].get("benchmark") or "").lower() in models.YES:
            # Its box asked for this one. Left ticked, it would now ask for a new one.
            self._write_model_note(old["model"], dict(found[0], benchmark="no"), *found[1:])
            self.load_models()
        else:
            self._bench_freeze(state, "it had been cancelled, before a benchmark could be frozen. Untick the box to have it "
                                      "go on")
        self._bench_save(state)
        os.replace(path, os.path.join(self.state_dir, "benchmarks", "from-before.json"))
        self.log(f"benchmark of {old['model']}, {old['stamp']}: taken over from an earlier visor")

    def _bench_adopt(self, path, kind):
        """Give a benchmark an earlier visor finished a record like any other's, read back from its note and its files.
        The note as it was is kept beside the record."""
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        old = benchmark_page.read_old(text, kind != "language")
        if not old:
            raise ValueError(f"{self._bench_rel(path)} could not be read as a benchmark's results: it is left as it is")
        state = dict(self._bench_new(kind, old["model"], old["stamp"], old["suite"]), **benchmark_page.from_old(old))
        home = os.path.dirname(path)
        state.update(home=self._bench_rel(home), done=old["over"] and not old["failed"])
        if kind == "language":
            folders = {step: os.path.basename(folder) for _, step, folder in grading.step_folders(home)}
            for step, result in state["steps"].items():
                if step in folders:
                    result["kept"] = state["last"] = folders[step]
            state["plan steps"] = list(state["steps"]) if state["done"] else [s["name"] for s in grading.load()["steps"]]
        self._bench_follow(state, text)
        self._bench_date(state)
        prompts = {p["name"]: p for p in self.benchmark_prompts(kind)}
        for drawn, shots in (state.get("pictures") or {}).items():
            prompt = prompts.get(drawn.rsplit("|", 1)[0]) or {}
            for shot in shots:
                shot.setdefault("tests", prompt.get("tests"))
                if kind != "image" and prompt.get("picture"):
                    shot.setdefault("source", self._bench_rel(prompt["picture"]))
                if kind != "image" and "checks" not in shot and "keeps" not in shot and (prompt.get("checks") or prompt.get("keeps")):
                    shot["unseen"] = True
        for name, story in (state.get("stories") or {}).items():
            story["tests"] = (prompts.get(name) or {}).get("tests")
        state["known"] = self._bench_names(state)
        note = (self.model_notes.get(old["model"]) or ({},))[0] or {}
        hours = self._bench_hours(note.get("benchmarks") or "", old["stamp"])
        state["worked"] = hours * 3600 if hours is not None else state["worked"]
        if not state["done"]:
            why = f"it had stopped early ({old['failed']})" if old["failed"] else "it had been left unfinished"
            self._bench_freeze(state, f"{why}, before a benchmark could be frozen. Untick the box to have it go on")
        run = self._bench_run(state)
        kept = self._bench_file(run)[:-len(".json")] + " as it was.md"
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        write_file(kept, text)
        self._bench_save(state)
        self.log(f"benchmark of {old['model']}, {old['stamp']}: read from its results, to be added to like any other")

    def _bench_names(self, state):
        """The prompts a record has anything of."""
        names = {unit.split("|", 1)[1] if unit.startswith("story|") else unit.split("|")[0]
                 for unit, *_ in self._bench_media(state)}
        names |= set(state.get("waits") or {}) | set(state.get("rewrites") or {})
        names |= {unit.split("|")[1 if unit.startswith("story|") else 0] for unit in state["failed"]
                  if not unit.startswith(("step|", "speed"))}
        return sorted(names)

    def _bench_date(self, state):
        """When each thing a record has was made, for those it does not say of: when its file was; and what they took
        together, for a benchmark that did not count it."""
        spent = sum(r.get("seconds") or 0 for r in (state.get("rewrites") or {}).values())
        for unit, entry, field, _ in self._bench_media(state):
            if field != "file":
                continue
            entry["file"] = entry["file"].replace("\\", "/")
            if "made" not in entry and self._bench_there(entry["file"]):
                entry["made"] = os.path.getmtime(os.path.join(self.tasks, entry["file"]))
            spent += entry.get("seconds") or sum(entry.get(part) or 0 for part in ("load_s", "read_s", "write_s"))
        for step in (state.get("steps") or {}).values():
            spent += (step.get("minutes") or 0) * 60
            if step.get("kept"):
                step["kept"] = os.path.basename(step["kept"].replace("\\", "/"))
                wrote = [os.path.getmtime(path) for path in media._files_under(os.path.join(self._bench_home(state), step["kept"]))]
                if "made" not in step and wrote:
                    step["made"] = max(wrote)
        if state.get("last"):
            state["last"] = os.path.basename(state["last"].replace("\\", "/"))
        state["worked"] = spent

    @staticmethod
    def _bench_hours(table, stamp):
        """What the row of a benchmark under `## Benchmarks` says in its Hours column, or None."""
        lines = table.splitlines()
        head = [cell.strip() for cell in lines[0].split("|")] if lines else []
        row = next((line for line in lines if line.startswith(f"| {stamp} |")), None)
        cells = [cell.strip() for cell in re.sub(r"\[\[.*?\]\]", "", row).split("|")] if row else []
        said = cells[head.index("Hours")] if "Hours" in head and len(cells) > head.index("Hours") else ""
        return float(said) if re.fullmatch(r"\d+(\.\d+)?", said) else None

    # ── While one runs ──

    def _bench_open(self, state, left):
        """The units to make next, of those left: all those tried as few times as any. So everything new comes first,
        then what failed once, and so on. None of what waits on another, or has failed as often as it may."""
        open_ = [u for u in left if not u["blocked"] and self._bench_tries(state, u) <= RETRIES]
        least = min((self._bench_tries(state, u) for u in open_), default=0)
        return [u for u in open_ if self._bench_tries(state, u) == least]

    @staticmethod
    def _bench_tries(state, unit):
        return state["tries"].get(unit["id"], 0)

    def _bench_missed(self, state, unit, error):
        """A unit could not be made. What went wrong in the tools and the servers alone is a failure, never a result."""
        state["failed"][unit] = str(error).strip()
        state["tries"][unit] = state["tries"].get(unit, 0) + 1
        self.log(f"benchmark of {state['model']}: {unit} failed, try {state['tries'][unit]} of {RETRIES + 1}: "
                 + self._bench_short(error))

    @staticmethod
    def _bench_did(state, unit):
        """A unit was made."""
        for kept in ("failed", "tries", "missing"):
            state[kept].pop(unit, None)

    @staticmethod
    def _bench_short(error):
        """An error's first line, without the log that may follow it."""
        first = next((line.strip() for line in str(error).splitlines() if line.strip()), "nothing said why")
        return first.rstrip(":.")[:300]

    def _bench_look(self, state):
        """What the owner has changed since: in the benchmark's note, and of what VISOR.md asks of every benchmark."""
        self._bench_heed(state)
        self._upkeep(self.heed_benchmark_settings)

    def _bench_may_go_on(self, state):
        """Before each thing is made, and after: stop when the owner has frozen the benchmark, or for any reason there
        is. One frozen already when they asked for it goes on, until they cancel it."""
        self._bench_look(state)
        if state["frozen"] and not self._bench_by_hand:
            self.stop.now(FROZEN)
        if self.stop.why:
            raise game.Stopped()

    def _bench_unit_said(self, unit):
        """A unit as the owner would name it."""
        parts = unit.split("|")
        if parts[0] in ("story", "step") and len(parts) == 2:
            return f"{'the story' if parts[0] == 'story' else 'step'} `{parts[1]}`"
        if len(parts) == 1:
            return "the speed test"
        if len(parts) == 2:
            return {"rewrite": "the rewriting of", "hands": "Fix hands on", "finish": "Finish on"}[parts[1]] + f" `{parts[0]}`"
        said = {said: version.lower() for version, said in benchmark_page.VERSIONS.items()}[parts[1]]
        of = {"stills": "the still frames of ", "checks": "the checks of "}.get(parts[3] if len(parts) > 3 else "", "")
        return f"{of}`{parts[0]}` {said}, seed {parts[2]}"

    def _bench_failures_said(self, state, units):
        """What some failed units are and why each failed, those that failed alike together."""
        alike = {}
        for unit in units:
            alike.setdefault(self._bench_short(state["failed"].get(unit, "")), []).append(self._bench_unit_said(unit))
        return "; ".join(", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "") + f" ({why})"
                         for why, names in alike.items())

    def _bench_freeze(self, state, why):
        """Freeze a benchmark as the owner would, by its box, and say why in its notes."""
        state["frozen"] = True
        state["say"] = (state.get("say") or []) + [f"- {time.strftime('%Y-%m-%d %H:%M')}: visor froze this benchmark: {why}."]

    def _bench_report(self, state, now=None):
        """The results note, written when a run begins and again as each thing is done, so that an open one fills in."""
        now = now or ("**Running.** What is still to come shows as `…`"
                      + ("" if state["kind"] == "language" else ", or as a file that is not there yet")
                      + ". Each fills in as soon as it is done.")
        self._bench_write(state, now)

    def _bench_progress(self, state):
        """Something more of a benchmark is known: kept, and put in its results."""
        self._bench_report(state)
        self._bench_save(state)

    def _bench_cancel_said(self):
        """What STATUS.md adds under its Cancel box while a benchmark runs."""
        state = self._bench_records().get(self.__dict__.get("_bench_going") or "")
        if not state:
            return ""
        return (f" A benchmark then goes to the back of the queue, and goes on when its turn comes again: to have it stay "
                f"stopped, tick **{benchmark_page.FREEZE}** in {self.link(self._bench_page(state), 'its results')} first.")
