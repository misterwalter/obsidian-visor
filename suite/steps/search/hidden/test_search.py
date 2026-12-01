import os
import subprocess
import sys
import tempfile
import unittest


class SearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = self.tmp.name
        filler = " ".join(f"plain{i}" for i in range(400))
        with open(os.path.join(self.folder, "a.md"), "w", encoding="utf-8") as f:
            f.write("# Moon Tale\n\n## The Start\n\nA fox met the moon early.\n\n" + filler +
                    "\n\n## The Middle\n\nThe fox slept.\n\n" + filler + "\n\n## The End\n\nOnly the Moon was left.\n")
        with open(os.path.join(self.folder, "b.md"), "w", encoding="utf-8") as f:
            f.write("# Sun Tale\n\nA bird sang to the sun.\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_reader(self, *args):
        done = subprocess.run([sys.executable, "reader.py", self.folder, *args], capture_output=True, text=True,
                              timeout=60)
        return done.returncode, done.stdout

    def test_search_gives_each_page_a_word_is_on_ignoring_case(self):
        code, out = self.run_reader("search", "moon")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], "Moon Tale: page 1")
        self.assertTrue(lines[-1].startswith("Moon Tale: page "))
        self.assertNotEqual(lines[-1], "Moon Tale: page 1")
        self.assertNotIn("Sun Tale", out)

    def test_search_finds_a_story_in_a_later_title_order(self):
        code, out = self.run_reader("search", "bird")
        self.assertEqual(out.strip(), "Sun Tale: page 1")

    def test_search_with_no_match_says_so(self):
        code, out = self.run_reader("search", "dragon")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "Nothing found.")

    def test_chapters_lists_each_chapter_with_its_page(self):
        code, out = self.run_reader("chapters", "Moon Tale")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0], "The Start (page 1)")
        self.assertTrue(lines[1].startswith("The Middle (page "))
        self.assertNotEqual(lines[1], "The Middle (page 1)")
        self.assertTrue(lines[2].startswith("The End (page "))

    def test_a_story_without_chapters_says_so(self):
        code, out = self.run_reader("chapters", "Sun Tale")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "No chapters.")

    def test_chapters_of_an_unknown_story_fails(self):
        code, out = self.run_reader("chapters", "Nope")
        self.assertNotEqual(code, 0)
        self.assertIn('No story called "Nope".', out)
