import os
import subprocess
import sys
import tempfile
import unittest

from library import load_story
from pages import paginate


class FixTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_text_and_only_spaces_make_no_pages(self):
        self.assertEqual(paginate("", 30, 5), [])
        self.assertEqual(paginate("  \n\n   \n", 30, 5), [])

    def test_a_word_wider_than_the_line_is_cut_to_fit(self):
        pages = paginate("x" * 25, 10, 5)
        self.assertEqual(pages, [["x" * 10, "x" * 10, "x" * 5]])

    def test_a_long_word_among_others_keeps_every_letter(self):
        pages = paginate("go " + "y" * 23 + " now", 10, 10)
        letters = "".join(w for page in pages for line in page for w in line.split())
        self.assertEqual(letters, "go" + "y" * 23 + "now")
        self.assertTrue(all(len(line) <= 10 for page in pages for line in page))

    def test_windows_line_endings_leave_no_carriage_returns(self):
        path = os.path.join(self.folder, "w.md")
        with open(path, "wb") as f:
            f.write(b"# Win Title\r\n\r\nfirst line\r\nsecond line\r\n")
        story = load_story(path)
        self.assertEqual(story["title"], "Win Title")
        self.assertNotIn("\r", story["text"])
        self.assertEqual(story["words"], 4)

    def test_a_byte_order_mark_is_not_part_of_the_title(self):
        path = os.path.join(self.folder, "bom.md")
        with open(path, "wb") as f:
            f.write("﻿# Marked\nbody\n".encode("utf-8"))
        self.assertEqual(load_story(path)["title"], "Marked")

    def test_text_that_is_not_english_is_kept(self):
        pages = paginate("naïve café — «déjà vu» 日本語 の テキスト", 15, 5)
        joined = " ".join(w for page in pages for line in page for w in line.split())
        self.assertEqual(joined, "naïve café — «déjà vu» 日本語 の テキスト")

    def test_the_reader_on_an_empty_folder_says_so(self):
        done = subprocess.run([sys.executable, "reader.py", self.folder, "list"], capture_output=True, text=True,
                              timeout=60)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout.strip(), "No stories.")

    def test_reading_an_empty_story_does_not_crash(self):
        with open(os.path.join(self.folder, "e.md"), "w", encoding="utf-8") as f:
            f.write("# Nothing Here\n")
        done = subprocess.run([sys.executable, "reader.py", self.folder, "read", "Nothing Here"],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
