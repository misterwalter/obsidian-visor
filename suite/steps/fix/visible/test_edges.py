import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from library import load_story  # noqa: E402
from pages import paginate  # noqa: E402


class EdgeTest(unittest.TestCase):
    def test_no_text_makes_no_pages(self):
        self.assertEqual(paginate("", 20, 5), [])

    def test_a_word_wider_than_the_line_is_cut_to_fit(self):
        self.assertEqual(paginate("a" * 12, 5, 5), [["aaaaa", "aaaaa", "aa"]])

    def test_windows_line_endings_leave_no_carriage_returns(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "w.md")
            with open(path, "wb") as f:
                f.write(b"# Title\r\n\r\nsome text\r\n")
            self.assertNotIn("\r", load_story(path)["text"])

    def test_the_reader_on_an_empty_folder_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            done = subprocess.run([sys.executable, os.path.join(here, "reader.py"), folder, "list"],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(done.stdout.strip(), "No stories.")


if __name__ == "__main__":
    unittest.main()
