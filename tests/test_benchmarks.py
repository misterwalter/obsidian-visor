#!/usr/bin/env python3
"""Tests for the benchmark's part in a language model's note (models.py) and for what the job writes
(dispatcher/benchmarks.py). The suite's own grading is in test_grading.py.

    python3 tests/test_benchmarks.py
"""

import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import grading  # noqa: E402
import models  # noqa: E402
import prompt_writer  # noqa: E402
from dispatcher.benchmarks import Benchmarks, ROW_HEAD  # noqa: E402
from dispatcher.picture_benchmarks import PictureBenchmarks  # noqa: E402

TABLE = f"{ROW_HEAD}\n| 2026-11-30 19.33 | 1 | 13/18 | library 0/5 | 0/4 | 4440 tok/s | 65.0 tok/s | 1k read, 1k written | 0.6 | x |"


class NoteTest(unittest.TestCase):
    def test_the_benchmark_box_is_a_box_that_stands_at_no(self):
        model = models.blank("language")
        self.assertEqual(model["benchmark"], "no")
        note = models.render("m", dict(model, modelfile="FROM x"), "yes")
        self.assertIn("- [ ] Benchmark (", note)
        ticked, problems = models.read(note.replace("- [ ] Benchmark", "- [x] Benchmark"))
        self.assertEqual((ticked["benchmark"], problems), ("yes", []))

    def test_results_under_benchmarks_are_kept_as_written_and_never_taken_for_about_or_the_recipe(self):
        model = dict(models.blank("language"), modelfile="FROM x", about="About text", benchmarks=TABLE)
        note = models.render("m", model, "yes")
        read, problems = models.read(note)
        self.assertEqual((read["benchmarks"], read["about"], read["modelfile"], problems),
                         (TABLE, "About text", "FROM x", []))
        self.assertEqual(models.render("m", read, "yes"), note, "written back as it was read")

    def test_results_put_before_the_recipe_are_found_too(self):
        note = models.render("m", dict(models.blank("language"), modelfile="FROM x", about="A"), "yes")
        note = note.replace("## Modelfile", f"## Benchmarks\n\n{TABLE}\n\n## Modelfile")
        read, _ = models.read(note)
        self.assertEqual((read["benchmarks"], read["modelfile"]), (TABLE, "FROM x"))

    def test_other_kinds_have_no_benchmark_box(self):
        self.assertNotIn("benchmark", models.blank("lora"))


class WrittenTest(unittest.TestCase):
    """What the job writes at the end: the row on the note, and the details."""
    STATE = {"model": "m", "suite": 1, "stamp": "2026-11-30 19.33", "began": 0,
             "stories": {"short": {"file": "models/benchmarks/m x/stories/short.md", "words": 290, "load_s": 1.0,
                                   "read_tokens": 90, "read_s": 0.1, "write_tokens": 400, "write_s": 6.0,
                                   "checks": [["wrote something", True], ["uses `river`", False]]}},
             "steps": {"library": {"own": [5, 5], "graded": {"library": [5, 5]}, "minutes": 4.2,
                                   "finished": True, "snapshots": [
                                       {"minute": 3, "passed": 2, "total": 5, "read": 90000, "written": 3000}],
                                   "work": {"calls": 40, "read": 90000, "written": 4000}, "kept": "/x/step 1 library"},
                       "analysis": {"own": [4, 6], "minutes": 1.0, "limit": 10, "hit_limit": True, "finished": False,
                                    "snapshots": [], "work": {"calls": 5, "read": 9000, "written": 500},
                                    "said": "ANSWER 1: x"}},
             "speed": {k: {"load_s": 0.1, "read_tokens": 3100, "read_s": 0.7, "read_rate": 4440, "write_tokens": 109,
                           "write_s": 1.7, "write_rate": 65.0} for k in ("cold", "warm", "again")},
             "smoke": [3, 4]}

    def setUp(self):
        self.me = types.SimpleNamespace(link=lambda path, shown=None: f"[[{shown}]]", model_link=lambda n: f"[[{n}]]")
        self.me._bench_totals = lambda state: Benchmarks._bench_totals(self.me, state)
        self.me._bench_rates = Benchmarks._bench_rates
        self.me._code_link = lambda folder: Benchmarks._code_link(self.me, folder)

    def test_the_row_says_the_scores_speeds_and_cost_at_a_glance(self):
        row = Benchmarks._bench_row(self.me, self.STATE, "d/results.md", None)
        self.assertTrue(row.startswith("| 2026-11-30 19.33 | 1 | 1/2 | library 5/5 · analysis 4/6 | 3/4 | 4440 tok/s | 65.0 tok/s |"))
        self.assertIn("99k read, 4k written", row)
        self.assertIn("[[details]]", row)
        self.assertEqual(row.count("|"), ROW_HEAD.splitlines()[0].count("|"), "one cell for each column")

    def test_a_benchmark_that_stopped_early_says_so_in_its_row_and_details(self):
        row = Benchmarks._bench_row(self.me, self.STATE, "d/results.md", "no model")
        self.assertIn("(stopped)", row)
        text = Benchmarks._bench_details(self.me, "m", self.STATE, "no model")
        self.assertIn("**Stopped early: no model.**", text)

    def test_the_details_have_the_steps_the_curve_the_speed_and_the_stories(self):
        text = Benchmarks._bench_details(self.me, "m", self.STATE, None)
        self.assertIn("| library | 5/5 | - | 4.2 | ended with `finish` | 40 | 90,000 | 4,000 |", text)
        self.assertIn("stopped at the 10-minute limit", text)
        self.assertIn("3 min: 2/5 (90k read, 3k written)", text)
        self.assertIn("| warm | 0.1 s | 3100 tokens in 0.7 s | 4440 tok/s |", text)
        self.assertIn("- [ ] uses `river`", text)
        self.assertIn("The finished reader opens its own stories: 3/4.", text)
        self.assertIn("ANSWER 1: x", text)
        self.assertIn("## Code", text)
        self.assertIn("- [[step 1 library]]", text, "a link to the step's code note")
        self.assertNotIn("…", text, "nothing is still to come in a run that is over")

    def test_a_run_that_has_just_begun_shows_all_it_will_have_with_gaps(self):
        plan = {"stories": [{"name": "short", "tests": "length"}, {"name": "long", "tests": None}],
                "steps": [{"name": "library", "kind": "agent"}, {"name": "pages", "kind": "agent"},
                          {"name": "analysis", "kind": "analysis"}]}
        begun = dict(self.STATE, stories={}, steps={}, plan=plan)
        del begun["speed"], begun["smoke"]
        text = Benchmarks._bench_details(self.me, "m", begun, None, "**Running.**")
        for line in ("**Running.**", "| library | … | … | … | … | … | … | … |", "| warm | … | … | … | … | … |", "- pages: …",
                     "The finished reader opens its own stories: ….", "## The analysis answers\n\n…", "| length | … |",
                     "| long | … |", "### short\n\n…", "- step 2 pages: …"):
            self.assertIn(line + "\n", text)
        self.assertNotIn("- step 3 analysis", text, "it leaves no code")
        later = dict(self.STATE, plan=plan, steps={"library": self.STATE["steps"]["library"]}, snapshots={
            "pages": [{"minute": 60, "passed": 1, "total": 7, "read": 50000, "written": 2000}]})
        text = Benchmarks._bench_details(self.me, "m", later, None, "**Running.**")
        self.assertIn("| library | 5/5 |", text)
        self.assertIn("- pages: 60 min: 1/7 (50k read, 2k written); …\n", text, "a step's scores as it goes")
        self.assertIn("### long\n\n…\n", text)
        self.assertNotIn("### short\n\n…", text)
        self.assertNotIn("…", Benchmarks._bench_details(self.me, "m", later, "no model"), "over: no gaps")


def put(root, files):
    for path, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(root, path)), exist_ok=True)
        with open(os.path.join(root, path), "w" if isinstance(text, str) else "wb") as f:
            f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class CodeNoteTest(unittest.TestCase):
    """Each step's code, readable in the notes: a note beside its folder (grading.code_note, Benchmarks.benchmark_code)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.run = os.path.join(self.tmp.name, "models", "benchmarks", "text to text", "qwen4a 2026-12-08 14.02")
        with open(os.path.join(grading.SUITE, "steps", "fix", "visible", "test_edges.py"), encoding="utf-8") as f:
            self.edges = f.read()
        put(self.run, {
            "step 1 library/library.py": "def load(folder):\n    return []\n",
            "step 1 library/stories/short.md": "Once upon a time.",
            "step 1 library/__pycache__/library.cpython-315.pyc": b"\0\1",
            "step 1 library/.hidden": "x",
            "step 2 pages/library.py": "def load(folder):\n    return sorted(folder)\n",
            "step 2 pages/pages.py": "PAGE = 40\n```\nnot the end\n",
            "step 2 pages/tests/test_edges.py": self.edges,
            "step 2 pages/tests/test_mine.py": "import unittest\n",
            "step 2 pages/data.bin": b"\0\0\0",
            "results.md": "# Benchmark\n\n## Code\n\n- step 1 library\n- step 2 pages\n",
        })
        self.logged = []
        self.me = types.SimpleNamespace(log=self.logged.append, now=lambda: 10_000.0,
                                        benchmark_folder=lambda: os.path.dirname(os.path.dirname(self.run)),
                                        benchmark_kind_folder=lambda kind: os.path.dirname(self.run))
        root = self.tmp.name
        def link(path, shown=None):
            stem = os.path.relpath(path, root)[:-3]
            return f"[[{stem}|{shown or os.path.basename(stem)}]]" if os.path.exists(path) else (shown or stem)
        self.me.link = link
        self.me._code_link = lambda folder: Benchmarks._code_link(self.me, folder)
        self.me.benchmark_code = lambda run: Benchmarks.benchmark_code(self.me, run)

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_file_the_model_wrote_in_a_code_block_under_its_name_and_path(self):
        Benchmarks.benchmark_code(self.me, self.run)
        note = read(os.path.join(self.run, "step 2 pages (code).md"))
        self.assertTrue(note.startswith("# qwen4a 2026-12-08 14.02: step 2, pages\n"))
        self.assertIn("## pages.py\n\nPath: `step 2 pages/pages.py`\n\n````py\nPAGE = 40\n```\nnot the end\n````\n", note,
                      "a fence longer than any in the code")
        self.assertIn("## test_mine.py\n\nPath: `step 2 pages/tests/test_mine.py`\n\n```py\nimport unittest\n```", note)
        self.assertIn("## data.bin\n\nPath: `step 2 pages/data.bin`\n\n*Not shown: it is no text", note)
        self.assertIn("- `library.py`, 2 lines\n", note)
        self.assertLess(note.index("## data.bin"), note.index("## library.py"))
        self.assertIn("Since step 1 (library): added `data.bin`, `pages.py`, `tests/test_mine.py`; changed `library.py`.", note)
        self.assertIn("`tests/test_edges.py`, the benchmark's own tests as it gave them", note)
        self.assertNotIn("## test_edges.py", note)
        first = read(os.path.join(self.run, "step 1 library (code).md"))
        self.assertIn("The first step: everything here is the model's own.", first)
        self.assertIn("`stories/`, the stories the model was given to read", first)
        for left_out in ("Once upon a time", ".hidden", ".pyc", "__pycache__"):
            self.assertNotIn(left_out, first)
        self.assertIn("[[models/benchmarks/text to text/qwen4a 2026-12-08 14.02/results|the results]]", first)

    def test_earlier_runs_results_link_their_steps_code_and_nothing_is_written_twice(self):
        Benchmarks.sync_benchmark_code(self.me)
        self.assertEqual(self.logged, ["benchmarks: wrote 2 code notes, one beside each step's folder"])
        results = read(os.path.join(self.run, "results.md"))
        self.assertIn("- [[models/benchmarks/text to text/qwen4a 2026-12-08 14.02/step 1 library (code)|step 1 library]]\n", results)
        self.assertIn("- [[models/benchmarks/text to text/qwen4a 2026-12-08 14.02/step 2 pages (code)|step 2 pages]]\n", results)
        self.assertEqual(Benchmarks.benchmark_code(self.me, self.run), 0, "written once")
        self.me._bench_code_at = None
        del self.me._bench_code_at
        Benchmarks.sync_benchmark_code(self.me)
        self.assertEqual(len(self.logged), 1)

    def test_a_story_that_ran_out_on_thinking_says_so_and_links_the_thinking(self):
        state = dict(WrittenTest.STATE, stories={"politics": dict(
            WrittenTest.STATE["stories"]["short"], words=0, thinking="models/benchmarks/m x/thinking/politics.md",
            thinking_words=9000, ended="length", limit=16384)})
        me = types.SimpleNamespace(link=lambda path, shown=None: f"[[{shown}]]", model_link=lambda n: f"[[{n}]]")
        me._bench_totals = lambda s: Benchmarks._bench_totals(me, s)
        me._bench_rates = Benchmarks._bench_rates
        me._code_link = lambda folder: os.path.basename(folder)
        text = Benchmarks._bench_details(me, "m", state, None)
        self.assertIn("It thought first: [[models/benchmarks/m x/thinking/politics|what it thought]], 9000 words.", text)
        self.assertIn("**It stopped at `Max tokens` (16384) before it ended on its own**: all of it went on thinking, "
                      "and the story is empty.", text)

    def test_a_code_note_is_no_model_name_however_its_code_reads(self):
        Benchmarks.benchmark_code(self.me, self.run)
        put(self.run, {"step 3 reader (code).md": "```py\nfrom library import load\n```\n"})
        names = models.raw_names(os.path.join(self.tmp.name, "models"))
        self.assertNotIn("library", names[1])


class PicturesTest(unittest.TestCase):
    """An image model's benchmark: its box, its prompt notes, and the rewritten prompt."""

    def test_an_image_model_has_a_benchmark_box_and_keeps_its_results(self):
        model = dict(models.blank("image"), file="x.safetensors", benchmarks="| a |\n|---|\n| 1 |")
        self.assertEqual(model["benchmark"], "no")
        note = models.render("x", model, "yes")
        self.assertIn("- [ ] Benchmark (", note)
        read, problems = models.read(note.replace("- [ ] Benchmark", "- [x] Benchmark"))
        self.assertEqual((read["benchmark"], read["benchmarks"], problems), ("yes", "| a |\n|---|\n| 1 |", []))

    def test_a_picture_prompt_has_its_size_checks_and_improve_and_never_its_samples(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "cat.md"), "w") as f:
                f.write("Size: Landscape\nCheck: Is there a cat?\nCheck: Is it red?\nImprove: yes\n\nA red cat\n"
                        "on a mat.\n\n## Samples\n\n- an earlier model: ![[x.png|160]]\n")
            with open(os.path.join(folder, "_gallery.md"), "w") as f:
                f.write("![[cat.md]]\n")
            (prompt,) = grading.picture_prompts(folder)
            self.assertEqual((prompt["name"], prompt["size"], prompt["checks"], prompt["improve"], prompt["prompt"]),
                             ("cat", "landscape", ["Is there a cat?", "Is it red?"], True, "A red cat\non a mat."))
            added = grading.add_sample(os.path.join(folder, "cat.md"), "- another: ![[y.png|160]]")
            self.assertTrue(added.endswith("- an earlier model: ![[x.png|160]]\n- another: ![[y.png|160]]\n"))
            self.assertEqual(added.count("## Samples"), 1)

    def test_sizes_are_the_family_s_own(self):
        self.assertEqual(grading.picture_size("portrait", "sdxl"), "832x1216")
        self.assertEqual(grading.picture_size("portrait", "sd15"), "512x768")
        self.assertEqual(grading.picture_size("square", "chroma"), "1024x1024")
        self.assertIsNone(grading.picture_size(None, "sdxl"), "the model's own size")

    def test_the_default_picture_prompts_are_written_once_and_each_has_checks(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "pictures")
            self.assertEqual(len(grading.starter_prompts(folder, kind="pictures")),
                             len(os.listdir(os.path.join(grading.SUITE, "pictures"))))
            self.assertEqual(grading.starter_prompts(folder, kind="pictures"), [])
            found = grading.picture_prompts(folder)
            self.assertTrue(all(p["checks"] and p["prompt"] and p["size"] and p["tests"] for p in found))
            self.assertEqual([p["name"] for p in found if p["improve"]], ["waving"])

    def test_a_run_where_some_could_not_be_made_says_so_in_its_row_and_details(self):
        drawn = {"files": ["p/a.png", "p/b.png"], "text": "a cat", "seconds": [40.0, 20.0],
                 "sampling": [26.0, 26.0], "decoding": [1.0, 1.0], "steps": 26, "size": "832x1216"}
        state = {"kind": "image", "stamp": "2026-12-17 16.59", "suite": 1, "began": 0,
                 "rewrites": {"cat": {"text": None, "problem": "x"}},
                 "pictures": {"cat|written": drawn,
                              "dog|written": {"files": [], "error": "ComfyUI failed: KSampler: OOM", "text": "a dog"},
                              "cat|improve": {"hands": {"error": "no pose tracer"}}}}
        me = types.SimpleNamespace(link=lambda path, shown=None: f"[[{shown}]]", model_link=lambda n: f"[[{n}]]")
        for name in ("_picture_tally", "_picture_mean", "_picture_failures", "_picture_by_test", "_picture_kept",
                     "_picture_guides"):
            setattr(me, name, getattr(PictureBenchmarks, name))
        row = PictureBenchmarks.picture_row(me, state, "d/results.md", None)
        self.assertTrue(row.startswith("| 2026-12-17 16.59 | 1, 2 failed | 30.0 s | 1.0 s | could not | - |"), row)
        text = PictureBenchmarks.picture_details(me, "pony", state, None)
        self.assertIn("**2 could not be made**", text)
        # One begun before the guide was kept with it: nothing to show, and no harm.
        plan = [{"name": "owl", "tests": "", "checks": [], "keeps": [], "change": "", "improve": {}, "text": "an owl", "files": {
            "written": ["p/o.png"], "rewritten": ["p/o2.png"]}}]
        me._picture_awaited = lambda *_: []
        self.assertNotIn("[!quote]", PictureBenchmarks.picture_details(
            me, "pony", dict(state, writer="w", plan=plan), None, now="**Waiting.**"))
        self.assertIn("`dog` as written; `cat` hands", text)
        self.assertIn("It could not be drawn: ComfyUI failed: KSampler: OOM", text)
        self.assertNotIn("tried again", text)
        text = PictureBenchmarks.picture_details(me, "pony", dict(state, again=["dog|written", "cat|improve"]), None, now="**Running.**")
        self.assertIn("KSampler: OOM\n\nIt is tried again after everything else.\n", text)
        self.assertIn("Fix hands could not run: no pose tracer\n\nIt is tried again after everything else.\n", text)
        # Tried again: those failed, still to be made, and not tried again already.
        plan = [{"name": n, "files": {"written": []}, "improve": {"hands": "p"} if n == "cat" else {}} for n in ("cat", "dog")]
        self.assertEqual(PictureBenchmarks._picture_again(PictureBenchmarks, dict(state, plan=plan)), ["dog|written", "cat|improve"])
        self.assertEqual(PictureBenchmarks._picture_again(PictureBenchmarks, dict(state, plan=plan, retried=["dog|written"])),
                         ["cat|improve"])
        self.assertEqual(PictureBenchmarks._picture_again(PictureBenchmarks, dict(state, plan=plan[:1])), ["cat|improve"],
                         "a prompt since taken away stays as it was")
        # Stopped between a picture that failed and its Fix hands, which then had no picture: both are to do again.
        me._picture_failed, me._bench_progress = PictureBenchmarks._picture_failed, lambda _: None
        failed = {"again": ["cat|written"], "pictures": {"cat|written": {"error": "OOM"}, "dog|written": drawn,
                                                         "cat|improve": {"error": "there was no picture to improve"}}}
        self.assertTrue(PictureBenchmarks._picture_forget_failed(me, failed))
        self.assertEqual(failed, {"again": [], "retried": ["cat|written"], "pictures": {"dog|written": drawn}})
        self.assertFalse(PictureBenchmarks._picture_forget_failed(me, failed), "nothing more")

    def test_the_default_edits_come_with_their_pictures_and_each_says_what_it_should_change(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "edits")
            written = grading.starter_prompts(folder, kind="edits")
            self.assertIn("cafe.jpg", written, "the pictures come with the prompts")
            found = grading.picture_prompts(folder)
            self.assertGreaterEqual(len(found), 7)
            for prompt in found:
                self.assertTrue(os.path.isfile(prompt["picture"]), prompt["name"])
                self.assertIn(prompt["change"], ("local", "whole"), prompt["name"])
                self.assertTrue(prompt["checks"] and prompt["prompt"] and prompt["tests"], prompt["name"])

    def test_how_much_an_edit_changed_is_measured_with_pillow(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("this Python has no Pillow; ComfyUI's, which visor uses for this, has")
        import media
        settings = types.SimpleNamespace(comfy_python=sys.executable)
        cafe, shop = (os.path.join(grading.SUITE, "edits", n) for n in ("cafe.jpg", "shop.jpg"))
        self.assertEqual(media.picture_change(settings, cafe, cafe), 0.0)
        self.assertGreater(media.picture_change(settings, cafe, shop), 5)
        self.assertIsNone(media.picture_change(settings, cafe, os.path.join(grading.SUITE, "nothing.png")))

    def test_a_story_s_length_and_words_are_told_to_the_model_as_well_as_checked(self):
        prompt = {"prompt": "A ferry keeper's night.", "words": 300, "include": ["lantern", "river"]}
        self.assertEqual(grading.story_message(prompt), "A ferry keeper's night.\n\nWrite about 300 words. Use each of "
                                                        "these words somewhere in it: lantern, river.")
        self.assertEqual(grading.story_message({"prompt": "Plain.", "words": None, "include": []}), "Plain.")

    def test_words_and_letters_to_leave_out_and_paragraphs_and_chapters_are_told_and_checked(self):
        prompt = grading.parse_prompt("Tests: structure\nWords: 20\nAvoid: said, very\nWithout: q\nParagraphs: 2\n"
                                      "Chapters: 2\n\nA tale.\n")
        self.assertEqual(prompt["tests"], "structure")
        told = grading.story_message(prompt)
        for asked in ("Do not use any of these words anywhere in it: said, very.", "Do not use the letter 'q'",
                      "Write exactly 2 paragraphs", "exactly 2 chapters, each starting with a heading line"):
            self.assertIn(asked, told)
        good = "Title\n\n## One\n\nA man spoke of the sea and the boats at dawn.\n\n## Two\n\nThe boats came home late."
        checks = dict(grading.check_story(prompt, good))
        self.assertTrue(checks["never uses `said`"] and checks["no letter `q`"], checks)
        self.assertTrue(checks["exactly 2 paragraphs (2 written)"] and checks["exactly 2 chapters (2 headings)"], checks)
        bad = dict(grading.check_story(prompt, "Title\n\nHe said it was very quiet. Very.\n\nOne.\n\nTwo."))
        self.assertFalse(bad["never uses `said` (used 1 times)"])
        self.assertFalse(bad["never uses `very` (used 2 times)"])
        self.assertFalse(bad["no letter `q` (1 found)"])
        self.assertFalse(bad["exactly 2 paragraphs (3 written)"])

    def test_the_summary_groups_every_check_by_what_its_prompt_tests(self):
        state = {"pictures": {
            "three|written": {"tests": "counting", "checks": [[True], [False]]},
            "seven|written": {"tests": "counting", "checks": [[False], [False]]},
            "three|rewritten": {"tests": "counting", "checks": [[True], [True]]},
            "snow|written": {"tests": None, "checks": [[True]], "keeps": [[True, False]]},
            "three|improve": {"hands": {"seconds": 3}}}}
        found = PictureBenchmarks._picture_by_test(state)
        self.assertEqual(found, {"counting": {"written": (1, 4), "rewritten": (2, 2)}, "snow": {"written": (2, 3)}})

    def test_a_whole_prompt_is_rewritten_for_a_guide_and_a_bad_answer_is_not_used(self):
        done = prompt_writer.rewrite_prompt(lambda asked: "score_9, 1girl, red hair, glasses", "tags", "A woman with "
                                            "red hair and glasses")
        self.assertEqual((done["text"], done["problem"]), ("score_9, 1girl, red hair, glasses", None))
        for answer, why in (("", "nothing"), ("Here is the prompt: x, y", "more than the prompt"),
                            ("a\nb", "several lines")):
            done = prompt_writer.rewrite_prompt(lambda asked, a=answer: a, "tags", "A woman with red hair")
            self.assertEqual(done["text"], "A woman with red hair")
            self.assertIn(why, done["problem"])
        asked = []
        prompt_writer.rewrite_prompt(lambda m: asked.append(m) or "x, y, z, w", "Pony: score tags first", "A cat")
        self.assertIn("Pony: score tags first", asked[0][1]["content"])
        self.assertIn("A cat", asked[0][1]["content"])


if __name__ == "__main__":
    unittest.main()
