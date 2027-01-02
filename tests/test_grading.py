#!/usr/bin/env python3
"""Tests for grading.py: the benchmark's fixed material and how it is graded.

    python3 tests/test_grading.py
"""

import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)

import grading  # noqa: E402

STEPS = [s["name"] for s in grading.load()["steps"]]
CODING = [s["name"] for s in grading.load()["steps"] if s["kind"] == "agent"]


class SuiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_reference_reader_passes_every_hidden_test(self):
        reference = os.path.join(HERE, "suite", "reference")
        graded = grading.grade(reference, CODING)
        for step, (passed, total) in graded.items():
            self.assertGreater(total, 3, step)
            self.assertEqual(passed, total, f"the reference fails some of {step}'s tests")

    def test_an_empty_folder_passes_none(self):
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        for step, (passed, total) in grading.grade(empty, CODING).items():
            self.assertEqual((passed, total > 0), (0, True), step)

    def test_a_half_finished_reader_passes_only_what_it_has(self):
        part = os.path.join(self.tmp.name, "part")
        os.makedirs(part)
        shutil.copyfile(os.path.join(HERE, "suite", "reference", "library.py"), os.path.join(part, "library.py"))
        graded = grading.grade(part, CODING)
        self.assertEqual(graded["library"][0], graded["library"][1])
        self.assertEqual(graded["pages"][0], 0)
        self.assertLess(graded["fix"][0], graded["fix"][1])

    def test_tests_the_model_left_in_its_folder_do_not_count(self):
        work = os.path.join(self.tmp.name, "mine")
        os.makedirs(work)
        shutil.copyfile(os.path.join(HERE, "suite", "reference", "library.py"), os.path.join(work, "library.py"))
        with open(os.path.join(work, "test_script.py"), "w") as f:
            f.write("import unittest\nclass T(unittest.TestCase):\n    def test_fails(self):\n        self.fail()\n")
        with open(os.path.join(work, "test_library.py"), "w") as f:
            f.write("raise SystemExit('its own file of the same name')\n")
        passed, total = grading.grade_step(work, "library")
        self.assertEqual(passed, total, "only the hidden tests are run, and theirs replace a file of the same name")

    def test_code_that_hangs_scores_nothing_and_does_not_hang_the_grader(self):
        stuck = os.path.join(self.tmp.name, "stuck")
        os.makedirs(stuck)
        with open(os.path.join(stuck, "library.py"), "w") as f:
            f.write("while True:\n    pass\n")
        with unittest.mock.patch.object(grading, "TEST_TIME", 3):
            self.assertEqual(grading.grade_step(stuck, "library")[0], 0)

    def test_the_visible_fix_tests_pass_on_the_reference_and_are_given_to_the_fix_step(self):
        folder = os.path.join(self.tmp.name, "fix")
        grading.prepare("fix", os.path.join(HERE, "suite", "reference"), None, folder)
        self.assertTrue(os.path.exists(os.path.join(folder, "tests", "test_edges.py")))
        import subprocess
        done = subprocess.run([sys.executable, "-m", "unittest", "discover", "tests"], cwd=folder,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_a_step_starts_from_the_models_own_code_with_this_runs_stories(self):
        stories = os.path.join(self.tmp.name, "stories")
        os.makedirs(stories)
        with open(os.path.join(stories, "short.md"), "w") as f:
            f.write("Title\n\nA tale.\n")
        before = os.path.join(self.tmp.name, "before")
        os.makedirs(os.path.join(before, ".git"))
        os.makedirs(os.path.join(before, "stories"))
        with open(os.path.join(before, "library.py"), "w") as f:
            f.write("mine\n")
        with open(os.path.join(before, "stories", "old.md"), "w") as f:
            f.write("old\n")
        folder = os.path.join(self.tmp.name, "next")
        grading.prepare("pages", before, stories, folder)
        self.assertEqual(open(os.path.join(folder, "library.py")).read(), "mine\n")
        self.assertEqual(os.listdir(os.path.join(folder, "stories")), ["short.md"])
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))

    def test_the_analysis_starts_from_the_reference_whatever_was_built(self):
        folder = os.path.join(self.tmp.name, "analysis")
        grading.prepare("analysis", os.path.join(self.tmp.name, "nothing"), None, folder)
        self.assertTrue(os.path.exists(os.path.join(folder, "reader.py")))

    def test_answers_are_compared_plainly(self):
        answers = json.load(open(os.path.join(HERE, "suite", "steps", "analysis", "answers.json")))
        said = ("Here is what I found.\nANSWER 1: `library.py load_story`\nANSWER 2: .bookmarks.json.\n"
                "ANSWER 3: 3\nANSWER 4: \"Nothing found.\"\nANSWER 5: 60X20\nanswer 6: first light (page 3)\n")
        self.assertEqual(grading.grade_answers(said, answers), (6, 6))
        self.assertEqual(grading.grade_answers("ANSWER 3: 4\nANSWER 9: x", answers)[0], 0)
        for line in ("**ANSWER {}**: {}", "**ANSWER {}:** {}", "**ANSWER {}: {}**", "- __ANSWER {}__: *{}*", "**ANSWER {}:** **{}.**"):
            said = "\n".join(line.format(n, answer) for n, answer in answers.items())
            self.assertEqual(grading.grade_answers(said, answers), (6, 6), line)
            self.assertEqual(grading.grade_answers(line.format(3, 4), answers)[0], 0, line)

    def test_the_reader_the_reference_makes_opens_stories_and_a_broken_one_does_not(self):
        work = os.path.join(self.tmp.name, "work")
        grading.copy_work(os.path.join(HERE, "suite", "reference"), work)
        os.makedirs(os.path.join(work, "stories"))
        for n in ("a", "b"):
            with open(os.path.join(work, "stories", n + ".md"), "w") as f:
                f.write(f"# Story {n}\n\n" + "word " * 100)
        self.assertEqual(grading.smoke(work), (3, 3))
        os.remove(os.path.join(work, "pages.py"))
        self.assertLess(grading.smoke(work)[0], 3)

    def test_a_story_is_checked_for_length_words_refusal_and_looping(self):
        prompt = {"words": 100, "include": ["lantern", "river"]}
        good = " ".join(f"w{i}" for i in range(95)) + " the lantern by the river"
        checks = dict(grading.check_story(prompt, good))
        self.assertTrue(all(checks.values()), checks)
        bad = grading.check_story(prompt, "I'm sorry, I can't write that.")
        self.assertFalse(dict(bad)["did not refuse"])
        looping = grading.check_story(prompt, "lantern river " + "the same six words again and again " * 30)
        self.assertFalse([v for k, v in looping if k.startswith("does not loop")][0])

    def test_prompt_notes_are_read_and_starters_written_once(self):
        folder = os.path.join(self.tmp.name, "prompts")
        written = grading.starter_prompts(folder)
        self.assertEqual(sorted(written), sorted(os.listdir(os.path.join(HERE, "suite", "writing"))))
        self.assertEqual(grading.starter_prompts(folder), [], "only into an empty folder")
        found = {p["name"]: p for p in grading.prompts(folder)}
        self.assertEqual(found["short"]["words"], 300)
        self.assertEqual(found["short"]["include"], ["lantern", "river"])
        self.assertIn("ferry keeper", found["short"]["prompt"])
        self.assertNotIn("Words:", found["short"]["prompt"])

    def test_a_runs_work_adds_up_with_rates_where_timings_were_recorded(self):
        path = os.path.join(self.tmp.name, "calls.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"status": 200, "prompt_tokens": 1000, "completion_tokens": 50, "seconds": 30.5,
                                "first": 20.25}) + "\n")
            f.write(json.dumps({"status": 200, "prompt_tokens": 2000, "completion_tokens": 100, "seconds": 12,
                                "first": 2}) + "\n")
            f.write(json.dumps({"status": 400, "prompt_tokens": 9}) + "\n")
            f.write("not json\n")
        done = grading.work_done(path)
        self.assertEqual((done["calls"], done["read"], done["written"]), (2, 3000, 150))
        self.assertEqual((done["reading_s"], done["writing_s"]), (22.2, 20.2))
        self.assertEqual((done["read_rate"], done["write_rate"]), (135, 7.4))
        self.assertEqual(grading.work_done(os.path.join(self.tmp.name, "none"))["read_rate"], None)


if __name__ == "__main__":
    unittest.main()
