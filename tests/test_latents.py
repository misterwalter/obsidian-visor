#!/usr/bin/env python3
"""Tests for latents.py: a picture's latent kept on the server, found again, and cleared after its days.

    python3 tests/test_latents.py
"""

import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import latents  # noqa: E402


class LatentsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        self.source = os.path.join(self.tmp.name, "visor_00001_.latent")
        with open(self.source, "wb") as f:
            f.write(b"latent bytes")

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_latent_is_kept_under_the_picture_s_name_with_the_facts_to_use_it(self):
        kept = latents.keep(self.state, "my note.md", "my note image 3.png", self.source, {"model": "pony", "seed": 7})
        self.assertTrue(kept.endswith(os.path.join("latents", "my note", "my note image 3.latent")))
        found, facts = latents.find(self.state, "my note.md", "my note image 3.png")
        self.assertEqual(open(found, "rb").read(), b"latent bytes")
        self.assertEqual((facts["model"], facts["seed"], facts["picture"]), ("pony", 7, "my note image 3.png"))
        self.assertEqual(latents.find(self.state, "my note.md", "my note image 4.png"), (None, None))
        self.assertEqual(latents.find(self.state, "other.md", "my note image 3.png"), (None, None))

    def test_a_name_with_a_path_in_it_cannot_leave_its_folder(self):
        kept = latents.keep(self.state, "../evil.md", "../../x image 1.png", self.source, {})
        self.assertEqual(os.path.commonpath([kept, os.path.join(self.state, "latents")]),
                         os.path.join(self.state, "latents"))
        self.assertNotIn("..", os.path.relpath(kept, self.state).split(os.sep), "no step up out of the folder")

    def test_latents_are_cleared_after_their_days_and_the_empty_folder_goes_with_them(self):
        old = latents.keep(self.state, "old.md", "old image 1.png", self.source, {})
        new = latents.keep(self.state, "new.md", "new image 1.png", self.source, {})
        week_ago = time.time() - 8 * latents.DAY
        for path in (old, old[:-len(".latent")] + ".json"):
            os.utime(path, (week_ago, week_ago))
        self.assertEqual(latents.clear(self.state, 7), 1)
        self.assertFalse(os.path.exists(old))
        self.assertFalse(os.path.isdir(os.path.dirname(old)), "the empty folder goes")
        self.assertTrue(os.path.exists(new))
        self.assertEqual(latents.clear(self.state, 0), 1, "0 days: all of them")
        self.assertEqual(latents.clear(self.state, 7), 0, "nothing there")

    def test_days_reads_a_whole_number_in_range_and_nothing_else(self):
        self.assertEqual([latents.days(v) for v in ("7", " 30 ", "0", "365")], [7, 30, 0, 365])
        self.assertEqual([latents.days(v) for v in ("", None, "x", "-1", "366", "1.5")], [None] * 6)


if __name__ == "__main__":
    unittest.main()
