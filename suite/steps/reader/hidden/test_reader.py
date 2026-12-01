import os
import subprocess
import sys
import tempfile
import unittest


def story(folder, name, title, text):
    with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(f"# {title}\n\n{text}\n")


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = self.tmp.name
        story(self.folder, "a.md", "The Lamp", "A small lamp glowed in the window.")
        story(self.folder, "b.md", "Zed", " ".join(f"word{i}" for i in range(1000)))

    def tearDown(self):
        self.tmp.cleanup()

    def run_reader(self, *args):
        done = subprocess.run([sys.executable, "reader.py", self.folder, *args], capture_output=True, text=True,
                              timeout=60)
        return done.returncode, done.stdout

    def test_list_shows_each_story_with_its_word_count(self):
        code, out = self.run_reader("list")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], "The Lamp (7 words)")
        self.assertEqual(lines[1], "Zed (1000 words)")

    def test_read_shows_a_page_and_where_it_is(self):
        code, out = self.run_reader("read", "The Lamp")
        self.assertEqual(code, 0)
        self.assertIn("A small lamp glowed in the window.", out)
        self.assertIn("page 1 of 1", out)

    def test_a_long_story_has_several_pages(self):
        code, out = self.run_reader("read", "Zed", "1")
        self.assertEqual(code, 0)
        self.assertIn("page 1 of ", out)
        self.assertNotIn("page 1 of 1", out)

    def test_the_title_is_found_ignoring_case(self):
        code, out = self.run_reader("read", "the lamp")
        self.assertEqual(code, 0)
        self.assertIn("glowed", out)

    def test_reading_again_carries_on_from_the_bookmark(self):
        self.run_reader("read", "Zed")
        code, out = self.run_reader("read", "Zed")
        self.assertEqual(code, 0)
        self.assertIn("page 2 of ", out)

    def test_a_page_asked_for_is_shown_and_remembered(self):
        _, out = self.run_reader("read", "Zed", "3")
        self.assertIn("page 3 of ", out)
        _, out = self.run_reader("read", "Zed")
        self.assertIn("page 4 of ", out)

    def test_an_unknown_story_is_said_and_fails(self):
        code, out = self.run_reader("read", "Nothing")
        self.assertNotEqual(code, 0)
        self.assertIn('No story called "Nothing".', out)

    def test_a_page_beyond_the_end_is_said_and_fails(self):
        code, out = self.run_reader("read", "The Lamp", "9")
        self.assertNotEqual(code, 0)
        self.assertIn("No page 9: the story has 1 pages.", out)
