#!/usr/bin/env python3
"""Tests for the benchmark's part in a language model's note (models.py) and for what the job writes
(dispatcher/benchmarks.py). The suite's own grading is in test_grading.py.

    python3 tests/test_benchmarks.py
"""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import grading  # noqa: E402
import models  # noqa: E402
from dispatcher.benchmarks import Benchmarks, ROW_HEAD  # noqa: E402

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
        self.assertNotIn("benchmark", models.blank("image"))


class WrittenTest(unittest.TestCase):
    """What the job writes at the end: the row on the note, and the details."""
    STATE = {"model": "m", "suite": 1, "stamp": "2026-11-30 19.33", "began": 0,
             "stories": {"short": {"file": "models/benchmarks/m x/stories/short.md", "words": 290, "load_s": 1.0,
                                   "read_tokens": 90, "read_s": 0.1, "write_tokens": 400, "write_s": 6.0,
                                   "checks": [["wrote something", True], ["uses `river`", False]]}},
             "steps": {"library": {"own": [5, 5], "graded": {"library": [5, 5]}, "minutes": 4.2, "limit": 10,
                                   "hit_limit": False, "finished": True, "snapshots": [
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

    def test_the_row_says_the_scores_speeds_and_cost_at_a_glance(self):
        row = Benchmarks._bench_row(self.me, "m", {"version": 1}, self.STATE, "d/results.md", None)
        self.assertTrue(row.startswith("| 2026-11-30 19.33 | 1 | 1/2 | library 5/5 · analysis 4/6 | 3/4 | 4440 tok/s | 65.0 tok/s |"))
        self.assertIn("99k read, 4k written", row)
        self.assertIn("[[details]]", row)
        self.assertEqual(row.count("|"), ROW_HEAD.splitlines()[0].count("|"), "one cell for each column")

    def test_a_benchmark_that_stopped_early_says_so_in_its_row_and_details(self):
        row = Benchmarks._bench_row(self.me, "m", {"version": 1}, self.STATE, "d/results.md", "no model")
        self.assertIn("(stopped)", row)
        text = Benchmarks._bench_details(self.me, "m", {"version": 1}, self.STATE, "no model")
        self.assertIn("**Stopped early: no model.**", text)

    def test_the_details_have_the_steps_the_curve_the_speed_and_the_stories(self):
        text = Benchmarks._bench_details(self.me, "m", {"version": 1}, self.STATE, None)
        self.assertIn("| library | 5/5 | - | 4.2 | ended with `finish` | 40 | 90,000 | 4,000 |", text)
        self.assertIn("stopped at the 10-minute limit", text)
        self.assertIn("3 min: 2/5 (90k read, 3k written)", text)
        self.assertIn("| warm | 0.1 s | 3100 tokens in 0.7 s | 4440 tok/s |", text)
        self.assertIn("- [ ] uses `river`", text)
        self.assertIn("The finished reader opens its own stories: 3/4.", text)
        self.assertIn("ANSWER 1: x", text)


if __name__ == "__main__":
    unittest.main()
