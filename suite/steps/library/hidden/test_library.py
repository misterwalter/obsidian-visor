import os
import tempfile
import unittest

from library import load_library, load_story


def write(folder, name, text):
    with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return os.path.join(folder, name)


class LibraryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_story_has_a_title_text_and_word_count(self):
        path = write(self.folder, "a.md", "# The Lamp\n\nOnce there was a lamp.\nIt glowed.\n")
        story = load_story(path)
        self.assertEqual(story["title"], "The Lamp")
        self.assertEqual(story["words"], 7)
        self.assertIn("Once there was a lamp.", story["text"])
        self.assertNotIn("The Lamp", story["text"])

    def test_a_title_without_hash_marks_is_taken_as_it_is(self):
        story = load_story(write(self.folder, "b.txt", "Plain Title\nSome words here\n"))
        self.assertEqual(story["title"], "Plain Title")
        self.assertEqual(story["words"], 3)

    def test_the_library_lists_md_and_txt_files_sorted_by_title_ignoring_case(self):
        write(self.folder, "1.md", "# zebra\nstripes\n")
        write(self.folder, "2.txt", "Apple\nfruit\n")
        write(self.folder, "3.md", "# mango\nsweet\n")
        write(self.folder, "notes.json", "{}")
        write(self.folder, ".hidden.md", "# Hidden\nno\n")
        self.assertEqual([s["title"] for s in load_library(self.folder)], ["Apple", "mango", "zebra"])

    def test_an_empty_folder_is_an_empty_library(self):
        self.assertEqual(load_library(self.folder), [])

    def test_blank_lines_before_the_title_are_skipped(self):
        story = load_story(write(self.folder, "c.md", "\n\n# After Blanks\nword\n"))
        self.assertEqual(story["title"], "After Blanks")
        self.assertEqual(story["words"], 1)
