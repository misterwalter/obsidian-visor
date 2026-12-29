#!/usr/bin/env python3
"""showing.py: what a note's `Must show:` line asks for, and when it has been shown."""

import base64
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import showing  # noqa: E402

# A picture of one pixel.
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwAD"
                       "hgGAWjR9awAAAABJRU5ErkJggg==")


class ShowingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for name in ("work", "shown", "early"):
            os.makedirs(self.at(name))

    def tearDown(self):
        self.tmp.cleanup()

    def at(self, *parts):
        return os.path.join(self.tmp.name, *parts)

    def write(self, path, data, when=None):
        with open(self.at(path), "wb") as f:
            f.write(data)
        if when:
            os.utime(self.at(path), (when, when))

    def ask(self, said, earlier="", folder="must-show"):
        showing.ask(self.at(folder), self.at("work"), earlier, said)
        self.write(f"{folder}/started", b"", when=1000)

    def missing(self):
        return showing.missing(self.at("must-show"), self.at("shown"))

    def test_the_line_is_names_with_commas_between(self):
        self.assertEqual(showing.patterns("*.png, `Report.md`, out/chair.png"),
                         (["*.png", "Report.md", "chair.png"], None))
        self.assertEqual(showing.patterns("png, .csv"), (["*.png", "*.csv"], None))
        self.assertEqual(showing.patterns(None), ([], None))
        self.assertEqual(showing.patterns("chair.gd, *.png, *.png")[0], ["chair.gd", "*.png"])
        found, problem = showing.patterns("*.png, chair.blend")
        self.assertEqual(found, [])
        self.assertIn("`chair.blend` is a kind of file a note cannot show", problem)

    def test_a_file_counts_when_its_name_fits_and_it_is_what_it_says(self):
        self.ask("*.png, notes*.md")
        self.assertEqual([p for p, _ in self.missing()], ["*.png", "notes*.md"])
        self.write("shown/chart.png", b"not a picture")
        self.write("shown/notes one.md", b"  \n")
        self.assertEqual(self.missing(), [("*.png", "chart.png is empty or broken, or not a real .png file"),
                                          ("notes*.md", "notes one.md is empty")])
        self.write("shown/Chart 2.PNG", PNG)
        self.write("shown/notes two.md", b"# Notes")
        self.assertEqual(self.missing(), [])

    def test_a_png_that_nothing_opens_does_not_count(self):
        self.ask("*.png")
        for broken in (PNG[:8] + b"IHDRx\xdas`IDATIEND", PNG[:-20], PNG.replace(b"IDAT", b"IDAX"), PNG[:8]):
            self.write("shown/chart.png", broken)
            self.assertEqual(self.missing(), [("*.png", "chart.png is empty or broken, or not a real .png file")])
        self.write("shown/chart.png", PNG)
        self.assertEqual(self.missing(), [])

    def test_one_that_was_there_when_the_round_began_counts_only_once_it_is_changed_or_made_again(self):
        self.write("work/old.png", PNG, when=500)
        self.ask("*.png")
        showing.put(self.at("work/old.png"), self.at("shown"))
        self.assertEqual(self.missing(), [("*.png", "old.png was there before this round, and has not changed")])
        # New, though its time is an old one, as a file unpacked from an archive has.
        self.write("shown/unpacked.png", PNG + b"other", when=500)
        self.assertEqual(self.missing(), [])
        os.remove(self.at("shown/unpacked.png"))
        # Drawn again, the same to the byte.
        self.write("work/old.png", PNG, when=2000)
        showing.put(self.at("work/old.png"), self.at("shown"))
        self.assertEqual(self.missing(), [])

    def test_a_later_part_of_the_round_is_asked_only_for_what_is_still_missing(self):
        self.write("work/old.png", PNG, when=500)
        self.ask("*.png, *.md", folder="early/must-show")
        self.write("early/must-show/tries", b"2\n")
        os.makedirs(self.at("early/shown"))
        self.write("early/shown/report.md", b"words")
        self.ask("*.png, *.md", earlier=self.at("early"))
        with open(self.at("must-show/tries")) as f:
            self.assertEqual(f.read(), "2\n")
        self.assertEqual([p for p, _ in self.missing()], ["*.png"])
        showing.put(self.at("work/old.png"), self.at("shown"))
        self.assertIn("was there before this round", self.missing()[0][1])

    def test_finish_is_told_what_is_missing_with_an_exit_code(self):
        self.ask("*.png")
        run = lambda: subprocess.run([sys.executable, os.path.join(HERE, "showing.py"), "missing", self.at("must-show"),
                                      self.at("shown")], capture_output=True, text=True)
        self.assertEqual((run().returncode, run().stdout), (1, "*.png: nothing shown has such a name\n"))
        self.write("shown/a.png", PNG)
        self.assertEqual((run().returncode, run().stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
