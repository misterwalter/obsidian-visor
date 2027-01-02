#!/usr/bin/env python3
"""Tests for a benchmark's life: begun, stopped, frozen, tried again, added to (dispatcher/benchmark_runs.py), for every
kind of model, with stand-ins for ComfyUI, the models and the agent runs. What its results note is made of is in
test_benchmarks.py.

    python3 tests/test_benchmark_runs.py
"""

import contextlib
import glob
import json
import os
import re
import shutil
import sys
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
import benchmark_page  # noqa: E402
import dispatch  # noqa: E402
import game  # noqa: E402
import grading  # noqa: E402
import media  # noqa: E402
import test_dispatch  # noqa: E402
from dispatcher.notes import CANCELLED, GAVE_WAY  # noqa: E402
from dispatcher.picture_benchmarks import SEED  # noqa: E402

OLD = os.path.join(HERE, "tests", "old_benchmarks")
FOLDERS = {"photo-xl": "text to image", "quick-edit": "image edits", "ltx": "text to video", "official": "text to text"}


class RunsTest(unittest.TestCase):
    """On the dispatcher the tests of test_dispatch.py set up, borrowed without its tests."""
    maxDiff = None

    def bench(self, model="photo-xl", **prompts):
        """A model ready to benchmark, with these prompts alone: {name: the note's text}."""
        self.model, self.folder = model, f"models/benchmarks/{FOLDERS[model]}"
        if model == "photo-xl":
            self.give_image_models(model)
        self.d.once()
        self.top = os.path.join(self.tasks, self.folder)
        shutil.rmtree(self.top)
        os.makedirs(self.top)
        for name in ("cup.png", "still.png"):
            open(os.path.join(self.top, name), "w").close()
        for name, text in prompts.items():
            self.note(self.folder, name + ".md", text)
        self.asked, self.servers, self.improved, self.hook = [], [], [], None
        self.broken = lambda prompt, version, seed: False
        self.later()

    def later(self, seconds=30):
        """Time passes: what was written has settled."""
        self.clock = max(self.clock, time.time()) + seconds

    @contextlib.contextmanager
    def working(self):
        """Stand-ins for everything a benchmark makes things with. asked: each thing made or tried, as (what was asked, how,
        seed); hook(that) is called before it is; broken(*that) says whether it fails."""
        def make(settings, options, *rest, on_image=None, on_video=None, on_ready=None, server=None, **_):
            job = rest[-1] if not on_video else rest[0]
            if self.broken("start", None, None):
                raise media.MediaError("ComfyUI stopped while starting")
            on_ready(1.0)
            for i in range(int(options["count"])):
                this = (options["prompt"], options["quality"], int(options["seed"]) + i - SEED + 1)
                self.asked.append(this)
                if self.hook:
                    self.hook(this)
                if media.stopped(job):
                    raise media.Stopped("stopped")
                if self.broken(*this):
                    raise media.MediaError("ComfyUI failed: KSampler (3): OutOfMemory")
                path = self.made(job, f"clip-{i + 1}.mp4" if on_video else f"made-{len(self.asked)}.png")
                if on_video:
                    os.makedirs(path[:-4] + "-frames")
                    for n in range(9):
                        self.made(path[:-4] + "-frames", f"{n:05d}.png")
                (on_video or on_image)(path, SEED, i + 1)
                if media.stopped(job):
                    return
        def improve(settings, options, images, job, hands=False, **_):
            self.improved.append(("hands" if hands else "finish", options["prompt"], os.path.basename(images[0])))
            if self.broken("improve", None, None):
                raise media.MediaError("no pose tracer")
            return {"files": [(images[0], self.made(job, "improved.png"))], "notes": ["1 hand redrawn" if hands else "finished"]}
        def server(*_):
            self.servers.append(len(self.asked))
            if self.broken("start", None, None):
                raise media.MediaError("ComfyUI stopped while starting")
            return mock.MagicMock()
        self.seen, self.sees = [], lambda picture: True
        def check(address, model, picture, items, stop):
            self.seen.append((os.path.basename(picture), tuple(items)))
            said = self.sees(os.path.basename(picture))
            if isinstance(said, Exception):
                raise said
            return [said] * len(items)
        with mock.patch.multiple(dispatch.models, edit_missing=lambda *_: [], video_missing=lambda *_: []), \
             mock.patch.multiple(media, generate=make, edit=make, video=make, improve=improve, comfy_server=server,
                                 picture_change=lambda *_: 12.5), \
             mock.patch("dispatcher.picture_benchmarks.vision.check", check):
            yield

    def model_note(self):
        return os.path.join(self.tasks, "models", self.model + ".md")

    def change(self, path, old, new):
        """The owner changes a note, and leaves it alone."""
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(old, text)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new, 1))
        self.later()

    def tick(self, box="Benchmark", path=None, on=True):
        self.change(path or self.model_note(), f"- [{' ' if on else 'x'}] {box} (" if box != "Make them now" else f"- [ ] {box}",
                    f"- [{'x' if on else ' '}] {box} (" if box != "Make them now" else f"- [x] {box}")

    def runs(self):
        return sorted(n for n in os.listdir(self.top) if n.startswith(self.model + " "))

    def results_note(self, run=-1):
        return os.path.join(self.top, self.runs()[run], "results.md")

    def page(self, run=-1):
        with open(self.results_note(run), encoding="utf-8") as f:
            return f.read()

    def said(self, run=-1):
        """What the results say at their top of where the benchmark stands."""
        return self.page(run).split("\n\n")[1]

    def row(self, run=-1):
        with open(self.model_note(), encoding="utf-8") as f:
            stamp = self.runs()[run][len(self.model) + 1:]
            return [line for line in f.read().splitlines() if line.startswith(f"| {stamp} |")]

    def queue(self):
        return [work["said"] for work in self.d.work_queue() if work["what"] == "benchmark"]

    def finished(self, **prompts):
        """A finished benchmark of these prompts."""
        self.bench(**(prompts or {"one": "A cat.\n"}))
        self.tick()
        self.d.once()
        del self.asked[:], self.servers[:], self.improved[:]
        self.later()

    # From beginning to end

    def test_a_picture_benchmark_from_beginning_to_end(self):
        self.bench(one="Improve: yes\n\nA cat.\n", two="A dog.\n")
        self.tick()
        boxes = []
        self.hook = lambda this: boxes.append(self.read("models", "photo-xl.md").count("- [ ] Benchmark ("))
        with self.working():
            said = self.d.once()
        self.assertIn("photo-xl's benchmark: done", said)
        self.assertEqual(boxes, [1] * 8, "the box is unticked from the start")
        self.assertEqual(self.asked, [("A cat.", "fast", 1), ("A cat.", "fast", 2), ("A dog.", "fast", 1), ("A dog.", "fast", 2),
                                      ("A cat.", "full", 1), ("A cat.", "full", 2), ("A dog.", "full", 1), ("A dog.", "full", 2)],
                         "everything fast first: the soonest done")
        self.assertEqual(self.improved, [("hands", "A cat.", "one written seed 1.png"), ("finish", "A cat.", "one hands fixed.png")])
        self.assertEqual(self.servers, [0], "one ComfyUI for all the pictures")
        self.assertEqual(self.said(), "No image prompts have been added since this benchmark last ran, and nothing it made is missing.")
        self.assertNotIn("Make them now", self.page())
        self.assertIn("- [ ] Freeze Benchmark (", self.page())
        self.assertRegex(self.page(), r"Made \d{4}-\d\d-\d\d at \d\d:\d\d\.")
        self.assertEqual(len(self.row()), 1)
        self.assertEqual(self.queue(), [])
        self.assertIsNone(self.d.once(), "nothing more to do")

    # Added to

    def test_a_prompt_added_later_is_said_by_its_name_and_made_when_asked_for(self):
        with self.working():
            self.finished(one="A cat.\n")
            row = self.row()
            self.change(os.path.join(self.top, "one.md"), "A cat.", "A tabby cat.")
            self.d.once()
            self.assertIn("No image prompts have been added", self.said(), "a prompt's words may change")
            self.note(self.folder, "two.md", "A dog.\n")
            self.later()
            self.d.once()
            self.assertEqual(self.said(), "**1 image prompt has been added since this benchmark last ran.** In all: 4 pictures, about a minute.")
            self.assertEqual((self.queue(), self.asked), ([], []), "nothing runs by itself: VISOR.md's box is not ticked")
            self.tick("Make them now", self.results_note())
            self.d.sync_benchmarks()
            self.assertEqual(self.queue(), [f"[[models/photo-xl|photo-xl]], its benchmark of {self.runs()[0][9:]}, what you asked for: "
                                            "4 pictures, about a minute"])
            self.assertIn("photo-xl's benchmark: done", self.d.once())
        self.assertEqual(self.asked, [("A dog.", "fast", 1), ("A dog.", "fast", 2), ("A dog.", "full", 1), ("A dog.", "full", 2)])
        self.assertEqual(len(self.runs()), 1, "the same benchmark")
        self.assertEqual(len(self.row()), 1, "and the same row")
        self.assertEqual(self.row()[0].split("|")[1], row[0].split("|")[1])
        self.assertIn("**As written**: `A cat.`", self.page(), "what was made says what it was made from")
        for name in ("one", "two"):
            self.assertEqual(self.read(self.folder, name + ".md").count("- [[models/photo-xl"), 1)
        self.assertIn("No image prompts", self.said())
        # Taken away, a prompt keeps its results and asks for nothing more; renamed, it is a new one.
        os.remove(os.path.join(self.top, "two.md"))
        os.rename(os.path.join(self.top, "one.md"), os.path.join(self.top, "uno.md"))
        self.later()
        self.d.once()
        self.assertIn("**1 image prompt has been added", self.said())
        self.assertIn("## two\n\n**As written**: `A dog.`", self.page())

    def test_more_seeds_are_made_beside_those_there_and_fewer_take_nothing_away(self):
        with self.working():
            self.finished(one="A cat.\n")
            self.edit_server_note("Benchmark seeds: 2", "Benchmark seeds: 3")
            self.d.once()
            self.d.once()
            self.assertIn("**`Benchmark seeds` now asks for 2 more pictures.**", self.said())
            self.tick("Make them now", self.results_note())
            self.d.once()
            self.assertEqual(self.asked, [("A cat.", "fast", 3), ("A cat.", "full", 3)], "each with the seed it would have had")
            self.assertIn("one written seed 3.png|300]]", self.page())
            self.edit_server_note("Benchmark seeds: 3", "Benchmark seeds: 1")
            self.d.once()
            self.d.once()
            self.assertIn("No image prompts have been added", self.said())
            self.assertIn("one written seed 3.png|300]]", self.page(), "still there")
            os.remove(glob.glob(os.path.join(self.top, "*", "pictures", "one written seed 3.png"))[0])
            self.later()
            self.d.once()
        self.assertIn("nothing it made is missing", self.said(), "more than is asked for now: not made again")

    def test_a_file_gone_is_made_again_with_its_seed_and_one_moved_or_put_in_its_place_is_not(self):
        with self.working():
            self.finished(one="A cat.\n")
            os.remove(glob.glob(os.path.join(self.top, "*", "pictures", "one written seed 2.png"))[0])
            # Moved in the notes app, which changes the link; and another picture put in the place of one.
            kept = os.path.join(self.tasks, "kept")
            os.makedirs(kept)
            shutil.move(glob.glob(os.path.join(self.top, "*", "pictures", "one fast seed 1.png"))[0], os.path.join(kept, "best.png"))
            text = self.page().replace(f"{self.folder}/{self.runs()[0]}/pictures/one fast seed 1.png", "kept/best.png")
            self.change(self.results_note(), self.page(), text)
            self.d.once()
            self.assertEqual(self.said(), "**1 picture is no longer where this page had it.** In all: 1 picture, about a minute.")
            self.assertIn("![[kept/best.png|300]]", self.page())
            self.tick("Make them now", self.results_note())
            self.d.once()
            self.assertEqual(self.asked, [("A cat.", "full", 2)])
            # A link to what is no picture is as good as none.
            shutil.move(os.path.join(kept, "best.png"), os.path.join(kept, "best.txt"))
            self.change(self.results_note(), "kept/best.png", "kept/best.txt")
            self.d.once()
        self.assertIn("1 picture is no longer where", self.said())

    def test_catching_up_waits_an_hour_and_visor_md_says_how_far_behind_they_are(self):
        with self.working():
            self.finished(one="A cat.\n")
            self.note(self.folder, "two.md", "A dog.\n")
            self.later()
            self.d.once()
            self.d.once()
            self.assertIn("- [ ] Benchmarks catch up (", self.server_note())
            self.assertIn("in a benchmark's `results.md`. 1 benchmark is behind, about a minute of work.", self.server_note())
            self.edit_server_note("- [ ] Benchmarks catch up (", "- [x] Benchmarks catch up (")
            self.d.once()
            self.assertIn("an hour after the last change", self.said())
            self.assertEqual((self.queue(), self.asked), ([], []), "you may be adding more")
            self.later(3500)
            self.d.sync_benchmarks()
            self.assertEqual(self.queue(), [])
            self.later(200)
            self.d.sync_benchmarks()
            self.assertIn("catching up: 4 pictures", self.queue()[0])
            self.assertIn("done", self.d.once())
            self.assertEqual(len(self.asked), 4)
            # A file gone waits as long: it may be on its way to where you move it.
            del self.asked[:]
            os.remove(glob.glob(os.path.join(self.top, "*", "pictures", "two written seed 1.png"))[0])
            self.later()
            self.d.once()
            self.assertEqual(self.asked, [])
            self.later(3700)
            self.d.once()
            self.assertEqual(self.asked, [("A dog.", "full", 1)])
            self.d.once()
            self.later()
            self.d.once()
        self.assertIn("No benchmark is behind.", self.server_note())

    def test_what_was_not_possible_is_made_once_it_is(self):
        with self.working(), mock.patch.object(self.d, "_ask_writer", lambda writer, asked, keep=0: "cat, tags"):
            self.bench(one="A cat.\n")
            self.tick()
            with mock.patch.object(self.d, "_ask_writer", lambda *_, **__: "cat, tags"):
                self.d.once()
                del self.asked[:]
                self.change(self.model_note(), dispatch.models.GUIDE_HINT, "Tags.")
                self.d.once()
                self.assertIn("No image prompts", self.said(), "a guide, and no writer yet")
                self.d.chosen_prompt_writer = "official"
                self.d.once()
                self.assertEqual(self.said(), "**4 pictures could not be made before, and can be now.** In all: 4 pictures, about a minute.")
                self.tick("Make them now", self.results_note())
                self.d.once()
                self.assertEqual(self.asked, [("cat, tags", "fast", 1), ("cat, tags", "fast", 2),
                                              ("cat, tags", "full", 1), ("cat, tags", "full", 2)])
                self.change(self.model_note(), "Tags.", "Sentences.")
                self.d.chosen_prompt_writer = "second"
                self.d.once()
                self.assertIn("No image prompts", self.said(), "another guide or writer asks for nothing")
                # More to make is made with those of now, and the page has both, each with its own.
                self.edit_server_note("Benchmark seeds: 2", "Benchmark seeds: 3")
                self.d.chosen_prompt_writer = "second"
                self.d.once()
                self.d.chosen_prompt_writer = "second"
                self.tick("Make them now", self.results_note())
                with mock.patch.object(self.d, "_ask_writer", lambda *_, **__: "A cat sits."):
                    self.d.once()
        self.assertEqual(self.asked[4:], [("A cat.", "fast", 3), ("A cat sits.", "fast", 3), ("A cat.", "full", 3), ("A cat sits.", "full", 3)])
        page = self.page()
        self.assertIn("**Rewritten**, seeds 1, 2: `cat, tags` (rewritten in ", page)
        self.assertIn("**Rewritten**, seed 3: `A cat sits.` (rewritten in ", page)
        self.assertIn("**Rewritten, fast**, seeds 1, 2: `cat, tags` (rewritten in ", page)
        self.assertEqual(page.count("> [!quote]- The prompt guide, as the Prompt writer was given it, for `one`"), 2)
        self.assertIn("rewritten by [[models/official|official]] and [[models/second|second]]", page)

    def test_what_is_made_with_other_settings_says_so(self):
        with self.working():
            self.finished(one="A cat.\n")
            self.change(self.model_note(), "Steps:", "Steps: 12")
            self.note(self.folder, "two.md", "A dog.\n")
            self.later()
            self.d.once()
            self.tick("Make them now", self.results_note())
            self.d.once()
        self.assertIn("Made after the model's settings changed: `Steps: 12` (none before).", self.page().split("## two")[1])
        self.assertNotIn("settings changed", self.page().split("## two")[0])

    # VISOR.md's boxes

    def box(self, name, on, settled=True):
        """The owner ticks or unticks one of VISOR.md's boxes; settled: and has left the note alone since."""
        self.edit_server_note(f"- [{' ' if on else 'x'}] {name} (", f"- [{'x' if on else ' '}] {name} (")
        if not settled:
            self.clock = dispatch._changed(os.path.join(self.tasks, "VISOR.md")) + 5

    def test_the_boxes_say_what_is_made_and_one_ticked_later_adds_to_what_there_is(self):
        self.bench(one="Improve: yes\n\nA cat.\n", two="A dog.\n")
        self.box("Benchmark in full mode", False)
        self.tick()
        fast = [("A cat.", "fast", 1), ("A cat.", "fast", 2), ("A dog.", "fast", 1), ("A dog.", "fast", 2)]
        with self.working():
            self.assertIn("benchmark: done", self.d.once())
            self.assertEqual((self.asked, self.improved), (fast, []), "Fix hands and Finish are for the full pictures")
            self.assertIn("nothing it made is missing", self.said())
            self.assertRegex(self.row()[0], r"^\| [^|]+ \| 1 \| [\d.]+ s fast \| ")
            self.assertNotIn("**As written**", self.page())
            self.assertNotIn("…", self.page())
            self.assertEqual(self.d.benchmarks_behind, "No benchmark is behind.")
            self.box("Benchmark in full mode", True)
            self.d.once()
            self.d.once()
            self.assertIn("**`VISOR.md`'s boxes now also ask for 4 pictures and 2 Fix hands or Finish passes.**", self.said())
            self.assertEqual(self.queue(), [], "for you to ask for, as anything added is")
            del self.asked[:]
            self.tick("Make them now", self.results_note())
            self.assertIn("benchmark: done", self.d.once())
            self.assertEqual(self.asked, [(prompt, "full", seed) for prompt, _, seed in fast])
            self.assertEqual([part for part, _, _ in self.improved], ["hands", "finish"])
            self.assertNotIn(" s fast |", self.row()[0])
            self.assertEqual((len(self.runs()), len(self.row())), (1, 1))
            # Unticked again, what is there stays, and is not made again when it is gone.
            self.box("Benchmark in full mode", False)
            os.remove(glob.glob(os.path.join(self.top, "*", "pictures", "one written seed 2.png"))[0])
            self.later()
            self.d.once()
            self.d.once()
        self.assertIn("nothing it made is missing", self.said())
        self.assertIn("two written seed 2.png|300]]", self.page())

    def test_the_rewritten_prompt_is_made_in_the_modes_ticked(self):
        self.bench(one="A cat.\n")
        self.change(self.model_note(), dispatch.models.GUIDE_HINT, "Tags.")
        self.d.chosen_prompt_writer, asked = "official", []
        self.d.once()  # VISOR.md says who the Prompt writer is
        self.box("Benchmark in full mode", False)
        self.box("Benchmark rewritten prompts", False)
        self.tick()
        with self.working(), mock.patch.object(self.d, "_ask_writer", lambda *_, **__: asked.append(1) or "cat, tags"):
            self.d.once()
            self.assertEqual((self.asked, asked), ([("A cat.", "fast", 1), ("A cat.", "fast", 2)], []))
            self.assertIn("No prompt was rewritten: `Benchmark rewritten prompts` was not ticked in VISOR.md.", self.page())
            self.box("Benchmark rewritten prompts", True)
            self.d.once()
            self.d.once()
            self.assertIn("**`VISOR.md`'s boxes now also ask for 2 pictures.**", self.said())
            self.tick("Make them now", self.results_note())
            self.d.once()
            self.assertEqual((self.asked[2:], asked), ([("cat, tags", "fast", 1), ("cat, tags", "fast", 2)], [1]))
            self.box("Benchmark in full mode", True)
            self.d.once()
            self.d.once()
            self.tick("Make them now", self.results_note())
            self.d.once()
        self.assertEqual((self.asked[4:], asked), ([("A cat.", "full", 1), ("A cat.", "full", 2), ("cat, tags", "full", 1),
                                                    ("cat, tags", "full", 2)], [1]), "rewritten once, for both modes")
        page = self.page()
        self.assertIn("**Rewritten, fast**: `cat, tags` (rewritten in ", page)
        self.assertIn("one rewritten fast seed 2.png|300]]", page)
        self.assertIn("rewritten by [[models/official|official]]", page)
        self.assertEqual(benchmark_page.media_links(page)["one|rewritten fast|2"].rsplit("/", 1)[1], "one rewritten fast seed 2.png")

    def test_a_change_reaches_a_benchmark_that_is_running_after_the_picture_it_is_on(self):
        self.bench(one="A cat.\n", two="A dog.\n")
        self.box("Benchmark in fast mode", False)
        self.d.once()
        self.tick()
        shown = []
        def change(this):
            if this == ("A cat.", "full", 1):
                self.edit_server_note("- [ ] Benchmark in fast mode (", "- [x] Benchmark in fast mode (")
                self.edit_server_note("- [x] Benchmark in full mode (", "- [ ] Benchmark in full mode (")
                self.edit_server_note("- [ ] Pause (", "- [x] Pause (")
            elif this == ("A dog.", "fast", 1):
                shown.append((self.page(), self.d.paused))
                self.edit_server_note("Benchmark seeds: 2", "Benchmark seeds: 3")
            elif this == ("A dog.", "fast", 3):
                self.edit_server_note("Benchmark seeds: 3", "Benchmark seeds: 1")
        with self.working():
            self.hook = change
            self.assertIn("benchmark: done", self.d.once())
        self.assertEqual(self.asked, [("A cat.", "full", 1), ("A cat.", "fast", 1), ("A cat.", "fast", 2), ("A dog.", "fast", 1),
                                      ("A dog.", "fast", 2), ("A cat.", "fast", 3), ("A dog.", "fast", 3)])
        self.assertEqual(self.servers, [0], "and ComfyUI is not started again for it")
        self.assertIn("one written seed 1.png|300]]", shown[0][0], "the full picture made before stays")
        self.assertNotIn("one written seed 2.png", shown[0][0], "the other is no longer to come")
        self.assertFalse(shown[0][1], "the rest of VISOR.md waits until the job is over")
        self.assertIn("one fast seed 3.png|300]]", self.page())
        self.assertEqual(json.load(open(self.d.server_state))["benchmark_seeds"], 1, "kept across a restart")

    def test_a_change_still_being_written_waits_until_it_is_left_alone(self):
        self.bench(one="A cat.\n")
        self.box("Benchmark in fast mode", False)
        self.d.once()
        self.tick()
        with self.working():
            self.hook = lambda this: len(self.asked) == 1 and self.box("Benchmark in full mode", False, settled=False)
            self.d.once()
        self.assertEqual(self.asked, [("A cat.", "full", 1), ("A cat.", "full", 2)])

    def test_a_model_with_one_mode_waits_for_full_mode_and_says_so(self):
        self.bench("ltx", one="A wave.\n")
        self.box("Benchmark in full mode", False)
        self.tick()
        why = "it has no fast mode, and `Benchmark in full mode` is not ticked in `VISOR.md`"
        with self.working():
            self.assertIsNone(self.d.once())
            self.assertEqual((self.runs(), self.asked), ([], []))
            self.assertIn("- [x] Benchmark (", self.read("models", "ltx.md"), "still asked for")
            self.assertIn(f"[[models/ltx|ltx]], its benchmark · idle · waits because {why}", self.read("", "STATUS.md"))
            self.box("Benchmark in full mode", True)
            # Unticked as it runs: it waits with what it has, not done, and goes on by itself.
            self.hook = lambda this: len(self.asked) == 1 and self.box("Benchmark in full mode", False)
            self.assertIn(f"ltx's benchmark: waits, with what it has: {why}", self.d.once())
            self.assertEqual(self.said(), f"**Not finished.** It waits: {why}. It goes on once that is changed.")
            self.assertIn("one written seed 1.mp4|300]]", self.page())
            self.hook = None
            self.assertIsNone(self.d.once())
            self.assertIn(f"waits because {why}", self.read("", "STATUS.md"))
            self.box("Benchmark in full mode", True)
            self.assertIn("benchmark: done", self.d.once())
            self.assertEqual(self.asked, [("A wave.", "full", 1), ("A wave.", "full", 2)])
            for name in ("Benchmark in fast mode", "Benchmark in full mode"):
                self.box(name, False)
                self.d.once()
            self.d.once()
        self.assertIn("Nothing more is made for it now: neither `Benchmark in fast mode` nor `Benchmark in full mode` is ticked", self.said())

    def test_one_that_waits_for_a_box_holds_up_no_other(self):
        self.bench(one="A cat.\n")
        self.note("models/benchmarks/text to video", "wave.md", "A wave.\n")
        self.box("Benchmark in full mode", False)
        self.tick(path=os.path.join(self.tasks, "models", "ltx.md"))
        self.tick()
        with self.working():
            self.assertIn("photo-xl's benchmark: done", self.d.once())
            self.assertEqual([(work["model"], bool(work["held"])) for work in self.d.benchmark_queue()], [("ltx", True)])
        self.assertEqual({how for _, how, _ in self.asked}, {"fast"})

    def test_a_benchmark_from_before_the_boxes_is_behind_by_what_they_add(self):
        self.bench(one="A cat.\n")
        self.change(self.model_note(), dispatch.models.GUIDE_HINT, "Tags.")
        self.d.chosen_prompt_writer = "official"
        self.tick()
        with self.working(), mock.patch.object(self.d, "_ask_writer", lambda *_, **__: "cat, tags"):
            self.d.once()
            (state,) = self.d._bench_records().values()
            del state["versions"], state["pictures"]["one|rewritten fast"]
            self.d.benchmarks_catch_up = True
            self.d._bench_seen().pop("boxes")
            self.d.sync_benchmarks()
            self.assertIn("**`VISOR.md`'s boxes now also ask for 2 pictures.**", self.said())
            self.assertEqual(self.queue(), [], "an hour to choose, before it catches up")
            self.later(3700)
            self.d.sync_benchmarks()
            self.assertEqual(len(self.queue()), 1)

    # Failures

    def test_what_fails_is_tried_three_times_more_after_everything_else_and_then_the_benchmark_is_frozen(self):
        self.bench(one="A cat.\n", two="A dog.\n")
        self.tick()
        with self.working():
            self.broken = lambda prompt, version, seed: (prompt, version, seed) == ("A cat.", "full", 2)
            said = self.d.once()
            self.assertIn("frozen, with 1 that failed", said)
            broken = ("A cat.", "full", 2)
            self.assertEqual(self.asked[4:6], [("A cat.", "full", 1), broken])
            self.assertEqual(self.asked[-3:], [broken] * 3, "after everything else")
            self.assertEqual((self.asked.count(broken), len(self.asked)), (4, 11))
            self.assertEqual(self.servers, [0, 8, 9, 10], "each try on a ComfyUI of its own")
            page = self.page()
            self.assertIn("- [x] Freeze Benchmark (", page)
            self.assertRegex(page, r"## Notes\n\n- \d{4}-\d\d-\d\d \d\d:\d\d: visor froze this benchmark: tried 4 times, this still "
                             r"failed: `one` as written, seed 2 \(ComfyUI failed: KSampler \(3\): OutOfMemory\)\. Untick the box to have "
                             r"it tried again\.\n\n\*\(Your notes end here")
            self.assertIn("**1 picture failed.** In all: 1 picture", self.said())
            self.assertIn("It is frozen, so visor does not make it by itself.", self.said())
            self.assertIn("**As written**: `A cat.`", page, "the one made is there")
            self.assertIn("Seed 2 as written could not be made: ComfyUI failed", page)
            self.assertIn("| 1, 1 failed |", self.row()[0])
            self.later(9000)
            self.d.benchmarks_catch_up = True
            self.assertIsNone(self.d.once(), "nothing goes on by itself")
            # Unfrozen, it is tried afresh, as often as at first.
            self.d.benchmarks_catch_up = False
            del self.asked[:]
            self.tick("Freeze Benchmark", self.results_note(), on=False)
            self.d.once()
            self.assertEqual(self.asked, [broken] * 4, "with catching up off too: you asked")
            self.assertEqual(self.page().count("visor froze this benchmark"), 2)
            self.broken = lambda *_: False
            self.tick("Make them now", self.results_note())
            self.d.once()
        self.assertIn("No image prompts have been added", self.said())
        self.assertNotIn("could not be made", self.page().split("(Your notes end here")[1])
        self.assertIn("| 1 |", self.row()[0])
        self.assertIn("- [x] Freeze Benchmark (", self.page(), "only its owner unfreezes it")

    def test_edits_and_clips_that_fail_are_tried_again_just_as_pictures_are(self):
        for model, prompt in (("quick-edit", "Picture: ![[cup.png]]\n\nMake it blue.\n"), ("ltx", "Make it blue.\n")):
            with self.subTest(model):
                self.tearDown()
                self.setUp()
                self.bench(model, one=prompt, two=prompt.replace("blue", "red"))
                self.tick()
                broken = ("Make it blue.", "full", 1)
                with self.working():
                    self.broken = lambda *this: this == broken
                    self.assertIn("frozen, with 1 that failed", self.d.once())
                    self.assertEqual(self.asked[-3:], [broken] * 3)
                    self.assertEqual(self.asked.count(broken), 4)
                    self.assertIn("Seed 1 as written could not be made: ComfyUI failed", self.page())
                    self.assertIn("1, 1 failed |", self.row()[0])
                    self.broken = lambda *_: False
                    self.tick("Freeze Benchmark", self.results_note(), on=False)
                    self.assertIn("benchmark: done", self.d.once())
                    self.assertIn("- [ ] Freeze Benchmark (", self.page())
                self.assertIn("nothing it made is missing", self.said())

    def test_a_comfyui_that_does_not_start_is_no_picture_s_fault_and_is_tried_four_times_in_all(self):
        self.bench(one="A cat.\n", two="A dog.\n")
        self.tick()
        with self.working():
            self.broken = lambda prompt, *_: prompt == "start"
            self.assertIn("frozen, with 8 that failed", self.d.once())
            self.assertEqual((len(self.servers), self.asked), (4, []))
        self.assertIn("`one` as written, seed 1, `one` as written, seed 2, ", self.page())
        self.assertIn("(ComfyUI stopped while starting)", self.page())

    def test_a_rewriting_that_fails_is_tried_again_and_an_answer_that_cannot_be_used_is_a_result(self):
        self.bench(one="A cat.\n", two="A dog.\n")
        self.change(self.model_note(), dispatch.models.GUIDE_HINT, "Tags.")
        self.tick()
        self.d.chosen_prompt_writer, asked = "official", []
        def writer(model, messages, keep=0):
            prompt = messages[1]["content"].split("The prompt:\n")[1]
            asked.append(prompt)
            if prompt == "A cat." and asked.count(prompt) < 3:
                raise OSError("HTTP Error 500: Internal Server Error")
            return "Here is the prompt: a dog" if prompt == "A dog." else "cat"
        with self.working(), mock.patch.object(self.d, "_ask_writer", writer):
            self.assertIn("benchmark: done", self.d.once())
        self.assertEqual(asked, ["A cat.", "A dog.", "A cat.", "A cat."])
        self.assertEqual([a for a in self.asked if a[0] == "cat"], [("cat", "fast", 1), ("cat", "fast", 2), ("cat", "full", 1), ("cat", "full", 2)])
        self.assertEqual(self.page().count("Not drawn rewritten: "), 1, "said once, for both modes")
        self.assertIn("Not drawn rewritten: the Prompt writer's answer could not be used: it answered with more than the prompt.",
                      self.page())
        self.assertIn("No image prompts have been added", self.said())

    def test_fix_hands_waits_for_its_picture_and_fails_and_is_tried_like_the_rest(self):
        self.bench(one="Improve: yes\n\nA cat.\n")
        self.tick()
        with self.working():
            self.broken = lambda prompt, *_: prompt == "improve"
            self.assertIn("frozen, with 1 that failed", self.d.once(), "Finish was never tried")
            self.assertEqual([part for part, _, _ in self.improved], ["hands"] * 4)
            self.assertIn("Fix hands on `one` (no pose tracer)", self.page())
            self.assertIn("| could not | - |", self.row()[0])
            self.broken = lambda *_: False
            self.assertIn("2 Fix hands or Finish passes failed", self.said())
            self.tick("Make them now", self.results_note())
            self.d.once()
        self.assertEqual([part for part, _, _ in self.improved[4:]], ["hands", "finish"])

    # Stopped, frozen, cancelled

    def test_frozen_as_it_runs_it_finishes_the_picture_it_is_on_and_waits_to_be_unfrozen(self):
        self.bench(one="A cat.\n", two="A dog.\n")
        self.tick()
        def freeze(this):
            if this == ("A dog.", "fast", 1) and "- [x] Freeze" not in self.page():
                self.tick("Freeze Benchmark", self.results_note())
        with self.working():
            self.hook = freeze
            said = self.d.once()
            self.assertIn("frozen, and stopped after drawing `two` as written, fast, seed 1", said)
            self.assertEqual(self.asked, [("A cat.", "fast", 1), ("A cat.", "fast", 2), ("A dog.", "fast", 1)])
            self.assertIn("two fast seed 1.png|300]]", self.page())
            self.assertIn("**Not finished.** Still to be made: 5 pictures, about a minute. It is frozen: untick the box", self.said())
            self.assertIn("| 1 (unfinished) |", self.row()[0])
            self.assertNotIn("visor froze", self.page(), "you did")
            self.later(9000)
            self.assertIsNone(self.d.once())
            self.tick("Freeze Benchmark", self.results_note(), on=False)
            self.assertIn("benchmark: done", self.d.once())
        self.assertEqual(self.asked[3:], [("A dog.", "fast", 2), ("A cat.", "full", 1), ("A cat.", "full", 2), ("A dog.", "full", 1),
                                          ("A dog.", "full", 2)])
        self.assertEqual(len(self.row()), 1)
        self.assertIn("| 1 |", self.row()[0])

    def test_cancelled_it_goes_to_the_back_of_the_queue_unless_it_was_frozen_first(self):
        self.bench(one="A cat.\n")
        self.tick()
        self.d.watch_every = 0.05
        shown = []
        def cancel(this):
            if len(self.asked) in (2, 4):
                shown.append(self.read("", "STATUS.md"))
                if len(self.asked) == 4:
                    self.tick("Freeze Benchmark", self.results_note())
                self.cancelled()
        with self.working():
            self.hook = cancel
            self.assertIn("cancelled while drawing `one` as written, fast, seed 2", self.d.once())
            self.assertIn("A benchmark then goes to the back of the queue, and goes on when its turn comes again: to have it stay "
                          "stopped, tick **Freeze Benchmark** in [[", shown[0])
            self.assertIn("**Cancelled while drawing `one` as written, fast, seed 2", self.said())
            self.assertIn("It goes on when the server is next idle and its turn comes.", self.said())
            self.assertIn("to finish: 3 pictures", self.queue()[0])
            said = self.d.once()
            self.assertIn("cancelled while drawing `one` as written, seed 1", said)
            self.assertIn("it is frozen, and stays so", said)
            self.assertEqual(self.asked, [("A cat.", "fast", 1), ("A cat.", "fast", 2), ("A cat.", "fast", 2), ("A cat.", "full", 1)])
            self.assertEqual(self.queue(), [])

    def test_your_own_work_goes_first_and_the_benchmark_goes_on_after_it(self):
        self.bench(one="A cat.\n")
        self.tick()
        with self.working():
            self.hook = lambda this: len(self.asked) == 2 and self.d.stop.now(GAVE_WAY)
            self.assertIn("gave way to your work while drawing `one` as written, fast, seed 2", self.d.once())
            self.assertIn("**It gave way to your work while drawing", self.said())
            self.assertIn("**As written**: `A cat.`\n\n![[", self.page(), "what is to come is still shown")
            self.assertIn("benchmark: done", self.d.once())
        self.assertEqual(self.asked[2:], [("A cat.", "fast", 2), ("A cat.", "full", 1), ("A cat.", "full", 2)])

    def test_frozen_it_can_still_be_asked_for_what_is_missing_once(self):
        with self.working():
            self.finished(one="A cat.\n")
            self.tick("Freeze Benchmark", self.results_note())
            self.d.benchmarks_catch_up = True
            self.note(self.folder, "two.md", "A dog.\n")
            self.later(9000)
            self.assertIsNone(self.d.once())
            self.assertIn("It is frozen, so visor does not make it by itself.", self.said())
            self.tick("Make them now", self.results_note())
            self.hook = lambda this: len(self.asked) == 2 and self.d.stop.now(CANCELLED)
            self.assertIn("it is frozen, and stays so", self.d.once())
            self.assertEqual(self.queue(), [], "cancelled: no longer asked for")
            self.tick("Make them now", self.results_note())
            self.assertIn("benchmark: done", self.d.once())
        self.assertEqual(len(self.asked), 5)
        self.assertIn("- [x] Freeze Benchmark (", self.page())

    def test_unfrozen_with_nothing_left_it_asks_for_nothing_and_frozen_again_it_takes_back_what_was_asked(self):
        with self.working():
            self.finished(one="A cat.\n")
            self.tick("Freeze Benchmark", self.results_note())
            self.d.once()
            self.tick("Freeze Benchmark", self.results_note(), on=False)
            self.assertIsNone(self.d.once())
            self.note(self.folder, "two.md", "A dog.\n")
            self.later(9000)
            self.assertIsNone(self.d.once(), "added after: with catching up off, it waits to be asked")
            for asks in (lambda: self.tick("Make them now", self.results_note()),
                         lambda: self.tick("Freeze Benchmark", self.results_note(), on=False)):
                asks()
                self.d.sync_benchmarks()
                self.assertEqual(len(self.queue()), 1)
                self.tick("Freeze Benchmark", self.results_note())
                self.assertIsNone(self.d.once())
                self.assertEqual(self.queue(), [])

    def test_the_box_on_the_model_s_note_always_begins_a_new_one_and_only_the_newest_goes_on_by_itself(self):
        self.bench(one="A cat.\n")
        self.tick()
        with self.working():
            self.hook = lambda this: self.d.stop.now(CANCELLED)
            self.d.once()
            self.hook = None
            self.tick()
            self.d.load_models()
            self.assertEqual(self.queue()[0], "[[models/photo-xl|photo-xl]], its benchmark", "asked for: before the one cancelled")
            self.assertIn("benchmark: done", self.d.once())
            self.assertEqual(len(self.runs()), 2)
            self.assertEqual(self.queue(), [])
            older = self.runs().index(min(self.runs(), key=lambda n: (len(n), n)))
            self.assertIn("A newer benchmark of this model was begun, so this one goes on only if you ask for it.", self.said(older))
            self.tick("Make them now", self.results_note(older))
            del self.asked[:]
            self.assertIn("benchmark: done", self.d.once())
        self.assertEqual(len(self.asked), 4)
        self.assertEqual([len(self.row(run)) for run in (0, 1)], [1, 1])

    def test_a_fault_in_visor_itself_freezes_it_with_the_reason_and_never_loops(self):
        self.bench(one="A cat.\n")
        self.tick()
        with self.working(), mock.patch.object(self.d, "_picture_keep", side_effect=RuntimeError("a bug")):
            self.assertIn("FAILED", self.d.once())
        self.assertIn("visor froze this benchmark: something went wrong in visor itself: RuntimeError: a bug.", self.page())
        self.later()
        self.assertEqual(self.queue(), [])
        with self.working():
            self.tick("Freeze Benchmark", self.results_note(), on=False)
            self.assertIn("benchmark: done", self.d.once())

    # The owner's part of the note

    def test_your_notes_are_kept_and_the_page_is_not_rewritten_under_your_hands(self):
        with self.working():
            self.finished(one="A cat.\n")
            self.change(self.results_note(), "## Notes\n", "## Notes\n\nThe best so far.\n\n- soft light\n")
            self.note(self.folder, "two.md", "A dog.\n")
            self.later()
            self.d.once()
            self.assertIn("## Notes\n\nThe best so far.\n\n- soft light\n\n*(Your notes end here.", self.page())
            self.assertIn("1 image prompt has been added", self.said())
            # While they write, nothing is put over it, whatever there is to say.
            self.change(self.results_note(), "- soft light", "- soft light\n- odd ha")
            self.clock = os.path.getmtime(self.results_note()) + 5
            os.remove(os.path.join(self.top, "two.md"))
            self.d.sync_benchmarks()
            self.assertIn("1 image prompt has been added", self.said())
            self.later(70)
            self.d.sync_benchmarks()
        self.assertIn("No image prompts", self.said())
        self.assertIn("- soft light\n- odd ha\n\n*(Your notes end here.", self.page())

    # Edits and clips

    def test_an_edit_is_checked_and_what_could_not_be_checked_is_asked_again(self):
        self.bench("quick-edit", blue="Picture: ![[cup.png]]\nChange: local\nCheck: Is the cup blue?\n\nMake the cup blue.\n",
                   lost="Picture: ![[nowhere.png]]\n\nPaint it.\n")
        self.tick()
        with self.working():
            self.d.once()
            self.assertEqual(self.seen, [])
            self.assertIn("There was no vision model, so nothing was checked.", self.page())
            self.assertIn("## lost\n\n**As written**: `Paint it.`\n\nNot made yet: its picture, `nowhere.png`, is not beside the prompt note.", self.page())
            self.assertIn("No edit prompts have been added", self.said())
            self.assertIn("| 1, 1 without its picture |", self.row()[0])
            with mock.patch("dispatcher.picture_benchmarks.models.vision", return_value=("looker", {"ollama": "looker", "thinking": ""})), \
                 mock.patch.object(self.d, "_not_in_ollama", return_value=""):
                self.d.once()
                self.assertIn("**the checks of 4 edits could not be made before, and can be now.**", self.said())
                self.tick("Make them now", self.results_note())
                tries = []
                def sees(picture):
                    tries.append(picture)
                    return dispatch.vision.VisionError("HTTP Error 500") if tries.count(picture) < 2 else True
                self.sees = sees
                del self.asked[:]
                self.assertIn("benchmark: done", self.d.once())
                self.assertEqual(self.asked, [], "no edit is made again")
                self.assertEqual(len(tries), 8)
                self.assertIn("- Is the cup blue? yes, yes", self.page())
                self.assertIn("| 2/2 | - | 2/2 | 12.5% | - |", self.row()[0])
                open(os.path.join(self.top, "nowhere.png"), "w").close()
                self.later()
                self.d.once()
                self.assertIn("**4 edits could not be made before, and can be now.**", self.said())

    def test_a_clip_s_stills_are_taken_again_from_the_clip_when_they_are_gone(self):
        self.bench("ltx", wave="Start: ![[still.png]]\nCheck: Is she waving?\nKeep: Is it a woman?\n\nShe waves.\n")
        self.tick()
        with self.working(), mock.patch("dispatcher.picture_benchmarks.models.vision", return_value=("looker", {"ollama": "looker", "thinking": ""})), \
             mock.patch.object(self.d, "_not_in_ollama", return_value=""):
            self.sees = lambda picture: "middle" not in picture
            self.d.once()
            self.assertEqual(self.asked, [("She waves.", "full", 1), ("She waves.", "full", 2)])
            self.assertIn("- Throughout: Is it a woman? lost, lost", self.page())
            self.assertIn("Movement 12.5%, 12.5%; first to last 12.5%, 12.5%; ", self.page())
            for name in ("first", "middle", "last"):
                os.remove(glob.glob(os.path.join(self.top, "*", "videos", "frames", f"wave written seed 2 {name}.png"))[0])
            self.later()
            self.d.once()
            self.assertIn("**the still frames of 1 clip are no longer where", self.said().replace(" is no longer", " are no longer"))
            self.tick("Make them now", self.results_note())
            read = []
            def frames(settings, clip, job):
                read.append(os.path.basename(clip))
                return [self.made(job, f"{n}.png") for n in range(9)]
            del self.seen[:]
            with mock.patch.object(media, "clip_frames", frames):
                self.assertIn("benchmark: done", self.d.once())
        self.assertEqual((read, len(self.asked), self.seen), (["wave written seed 2.mp4"], 2, []))
        self.assertEqual(len(glob.glob(os.path.join(self.top, "*", "videos", "frames", "*.png"))), 6)

    # A language model's

    @contextlib.contextmanager
    def talking(self):
        """Stand-ins for a language model's part: its stories, the speed test and the steps. asked: what was made or tried;
        broken(what) says whether it fails."""
        def stream(address, body, stop=None):
            prompt = body["messages"][-1]["content"].split("\n")[0]
            self.asked.append(prompt)
            if self.hook:
                self.hook(prompt)
            if stop and stop.why:
                raise game.Stopped()
            why = self.broken(prompt, None, None)
            if why == "half":
                yield {"message": {"content": "Once"}}
                return
            if why:
                raise game.GameError("Ollama answered HTTP 500")
            yield {"message": {"content": "# A tale\n\nOnce there was a river."}}
            yield {"message": {"content": ""}, "done": True, "done_reason": "stop", "eval_count": 9, "eval_duration": 60_000_000_000}
        def run(cmd, every=(), on_tick=None, env=None, **_):
            step = os.path.basename(cmd[2])[len("bench-"):-len(".md")]
            self.asked.append(step)
            if self.hook:
                self.hook(step)
            out = os.path.join(self.results, f"run{len(self.asked)}")
            shutil.copytree(cmd[cmd.index("--prepared") + 1], os.path.join(out, "workspace"))
            broken = self.broken(step, None, None)
            with open(os.path.join(out, "model-calls.jsonl"), "w") as f:
                f.write(json.dumps({"status": 200, "prompt_tokens": 1000, "completion_tokens": 50}) + "\n")
                f.write(json.dumps({"status": 500} if broken else {"status": 200, "prompt_tokens": 1000, "completion_tokens": 50}) + "\n")
            if not broken:
                open(os.path.join(out, "finished.txt"), "w").close()
            with open(os.path.join(out, "final-message.md"), "w") as f:
                f.write("ANSWER 1: x\n")
            return os.path.basename(out), 0
        speed = {"load_s": 0.1, "read_tokens": 3100, "read_s": 0.7, "read_rate": 4440, "write_tokens": 109, "write_s": 1.7, "write_rate": 65.0}
        def times(model):
            self.asked.append("speed")
            if self.broken("speed", None, None):
                raise game.GameError("Ollama does not answer")
            return {k: dict(speed) for k in ("cold", "warm", "again")}
        self.steps = [s["name"] for s in grading.load()["steps"]]
        with mock.patch.object(game, "stream", stream), mock.patch.object(self.d, "_run", run), \
             mock.patch.object(self.d, "_bench_speed", times), \
             mock.patch.object(self.d, "_in_ollama", return_value={"official-model:latest", *(m["ollama"] for m, _, _ in self.d.model_notes.values() if m and m.get("ollama"))}):
            yield

    def test_a_story_that_fails_is_tried_after_the_others_and_a_step_cut_off_on_the_spot(self):
        self.bench("official", one="Words: 5\n\nA river.\n", two="Words: 5\n\nA hill.\n")
        self.tick()
        with self.talking():
            fails = {"A river.": ["half", True], "pages": [True], "speed": []}
            self.broken = lambda what, *_: fails.get(what) and fails[what].pop(0)
            said = self.d.once()
        self.assertIn("official's benchmark: done", said)
        self.assertEqual(self.asked, ["speed", "A river.", "A hill.", "A river.", "A river.", "library", "pages", "pages"]
                         + self.steps[2:])
        page = self.page()
        self.assertEqual([page.index(f"### {name}\n") < page.index("### two") for name in ("one",)], [True])
        self.assertNotIn("could not be", page)
        self.assertIn("ended with `finish`", page)
        self.assertRegex(page, r"\| library \| .* \| \d{4}-\d\d-\d\d at \d\d:\d\d \|")
        self.assertRegex(page, r"wrote 9 in 60\.0 s\. Written \d{4}")
        self.assertIn("No writing prompts have been added since this benchmark last ran", self.said())

    def test_a_step_that_keeps_failing_ends_the_steps_and_freezes_it_and_only_stories_are_added_later(self):
        self.bench("official", one="Words: 5\n\nA river.\n")
        self.tick()
        with self.talking():
            self.broken = lambda what, *_: what == "pages"
            self.assertIn("frozen, with 1 that failed", self.d.once())
            self.assertEqual(self.asked[2:], ["library"] + ["pages"] * 4, "those after it build on it")
            page = self.page()
            self.assertIn("this still failed: step `pages` (cut off: the model server answered the last request with an error "
                          "(HTTP 500)).", page)
            self.assertIn("Step `pages` could not be run: cut off: the model server answered", page)
            self.assertIn("steps `pages`, ", self.said())
            self.broken = lambda *_: False
            del self.asked[:]
            self.tick("Make them now", self.results_note())
            self.assertIn("benchmark: done", self.d.once())
            self.assertEqual(self.asked, self.steps[1:])
            self.note(self.folder, "two.md", "Words: 5\n\nA hill.\n")
            self.later()
            self.d.once()
            self.assertIn("**1 writing prompt has been added since this benchmark last ran.** In all: 1 story, about a minute.", self.said())
            del self.asked[:]
            self.tick("Make them now", self.results_note())
            self.d.once()
            self.assertEqual(self.asked, ["A hill."])
            # A story deleted is written again.
            os.remove(glob.glob(os.path.join(self.top, "*", "stories", "two.md"))[0])
            self.later()
            self.d.once()
        self.assertIn("**1 story is no longer where this page had it.**", self.said())
        self.assertEqual(len(self.row()), 1)

    def test_a_language_model_s_benchmark_is_cancelled_and_frozen_as_the_others_are(self):
        self.bench("official", one="Words: 5\n\nA river.\n", two="Words: 5\n\nA hill.\n")
        self.tick()
        with self.talking():
            self.hook = lambda what: what == "A river." and self.d.stop.now(CANCELLED)
            self.assertIn("cancelled while writing the story `one`", self.d.once())
            self.assertIn("**Cancelled while writing the story `one`.**", self.said())
            self.hook = lambda what: what == "library" and "[x] Freeze" not in self.page() and self.tick("Freeze Benchmark", self.results_note())
            self.assertIn("frozen, and stopped after on step `library`", self.d.once())
            self.assertIn("| pages | … |", self.page())
            self.assertIn("(unfinished)", self.row()[0])
            self.tick("Freeze Benchmark", self.results_note(), on=False)
            self.assertIn("benchmark: done", self.d.once())
        self.assertEqual(self.asked, ["speed", "A river.", "A river.", "A hill."] + self.steps)


    # From before visor kept a record of each benchmark

    def from_before(self, model, page, **prompts):
        """A benchmark an earlier visor made (old_benchmarks/), with every file its note shows."""
        self.bench(model, **prompts)
        with open(os.path.join(OLD, page + ".md"), encoding="utf-8") as f:
            text = f.read()
        home = os.path.join(self.top, benchmark_page.TITLE.search(text).expand(r"\1 \2"))
        for link in re.findall(r"\[\[(models/benchmarks/[^|\]]+)", text):
            path = os.path.join(self.tasks, link + ("" if link.endswith((".png", ".mp4")) else ".md"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "a").close()
            if path.endswith(" (code).md"):
                os.makedirs(path[:-len(" (code).md")])
                open(os.path.join(path[:-len(" (code).md")], "library.py"), "w").close()
        with open(os.path.join(home, "results.md"), "w", encoding="utf-8") as f:
            f.write(text)
        self.later()
        return text

    def test_a_finished_one_from_before_is_added_to_like_any_other_and_nothing_of_it_is_lost(self):
        for model, page, prompts in (
                ("photo-xl", "image", {"cat": "Improve: yes\n\nA cat.\n", "dog": "A dog.\n"}),
                ("quick-edit", "edit", {"blue": "Picture: ![[cup.png]]\nCheck: Is it blue?\n\nMake it blue.\n",
                                        "lost": "Picture: ![[nowhere.png]]\n\nPaint it.\n"}),
                ("ltx", "video", {"wave": "Check: Is she waving?\n\nShe waves.\n"}),
                ("official", "language", {"river": "A river.\n", "hill": "A hill.\n"})):
            with self.subTest(page):
                self.tearDown()
                self.setUp()
                old = self.from_before(model, page, **prompts)
                with self.talking() if page == "language" else self.working():
                    self.d.once()
                    now = self.page()
                    for line in old.splitlines():
                        # All that was shown, answered and measured is still said.
                        if line.startswith(("![[", "**As", "**Re", "**Fix", "- Is", "- [", "Movement", "> ", "[[", "Seed ")) or "steps: " in line:
                            self.assertIn(line.split("; 2.04 s")[0].replace(". ", ".\n").splitlines()[0], now, line)
                    self.assertRegex(now, r"(Made|Written) \d{4}-")
                    self.assertNotIn("None", now)
                    (kept,) = glob.glob(os.path.join(self.state, "benchmarks", FOLDERS[model], "* as it was.md"))
                    with open(kept, encoding="utf-8") as f:
                        self.assertEqual(f.read(), old)
                    self.assertEqual(self.queue(), [])
                    if page == "image":
                        self.assertIn("**2 pictures and 1 Fix hands or Finish pass failed.**", self.said())
                        self.assertIn("Seed 2 as written could not be made: ComfyUI stopped while drawing:\n\n```\nloaded\n\nOutOfMemory\n```",
                                      now)
                    else:
                        self.assertIn("prompts have been added since this benchmark last ran", self.said())
                    self.note(self.folder, "zebra.md", "Picture: ![[cup.png]]\n\nA zebra.\n" if page == "edit" else "A zebra.\n")
                    self.later()
                    self.d.once()
                    self.tick("Make them now", self.results_note())
                    del self.asked[:]
                    self.assertIn("benchmark: done", self.d.once())
                asked = {"image": 2 + 4, "edit": 4, "video": 2, "language": 1}[page]
                self.assertEqual(len(self.asked), asked, self.asked)
                self.assertIn("## zebra", self.page())
                self.assertEqual(len(self.row()), 1)

    def test_one_an_earlier_visor_had_not_finished_goes_on_or_is_frozen_as_its_box_was(self):
        for ticked in (True, False):
            with self.subTest(ticked=ticked):
                self.tearDown()
                self.setUp()
                self.from_before("photo-xl", "half", cat="Improve: yes\n\nA cat.\n", dog="A dog.\n")
                shutil.copyfile(os.path.join(OLD, "half.json"), os.path.join(self.state, "benchmark.json"))
                if ticked:
                    self.tick()
                with self.working():
                    said = self.d.once()
                    self.assertFalse(os.path.exists(os.path.join(self.state, "benchmark.json")))
                    if not ticked:
                        self.assertIsNone(said)
                        self.assertIn("visor froze this benchmark: it had been cancelled, before a benchmark could be frozen.", self.page())
                        self.tick("Freeze Benchmark", self.results_note(), on=False)
                        said = self.d.once()
                self.assertIn("benchmark: done", said)
                self.assertEqual(self.asked, [("A cat.", "fast", 1), ("A cat.", "fast", 2), ("A dog.", "fast", 1), ("A dog.", "fast", 2),
                                              ("A dog.", "full", 1), ("A dog.", "full", 2)], "from where it was")
                self.assertEqual(len(self.runs()), 1, "no new one: the box asked for this one")

    def test_a_note_that_cannot_be_read_as_a_benchmark_is_left_as_it_is(self):
        self.bench(one="A cat.\n")
        home = os.path.join(self.top, "photo-xl 2026-01-02 03.04")
        os.makedirs(home)
        text = "# Benchmark of photo-xl, 2026-01-02 03.04\n\nI cleared this one out.\n"
        with open(os.path.join(home, "results.md"), "w") as f:
            f.write(text)
        self.later()
        self.d.once()
        self.d.once()
        self.assertEqual(self.page(), text)
        self.assertEqual(sum("could not be read as a benchmark's results" in line for line in self.logged), 1, "said once")

    def test_a_run_s_folder_renamed_or_moved_is_still_the_same_benchmark(self):
        with self.working():
            self.finished(one="A cat.\n")
            old = os.path.join(self.top, self.runs()[0])
            new = os.path.join(self.top, "best so far")
            os.rename(old, new)
            self.later()
            self.d.once()
            with open(os.path.join(new, "results.md"), encoding="utf-8") as f:
                page = f.read()
        self.assertIn("nothing it made is missing", page)
        self.assertIn(f"![[{self.folder}/best so far/pictures/one written seed 1.png|300]]", page)
        self.assertEqual(self.runs(), [])


# What test_dispatch.py's tests are set up with, but not the tests.
for _name, _value in vars(test_dispatch.DispatchTest).items():
    if not _name.startswith(("test_", "__")) and _name not in vars(RunsTest):
        setattr(RunsTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
