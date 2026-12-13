"""The person the server is for, as the models are told of them (owner.py)."""

import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import owner  # noqa: E402


class OwnerTest(unittest.TestCase):
    def test_visor_s_words_name_them_and_say_nothing_new_when_no_name_is_given(self):
        said = "The owner reads it. Show the owner's files. EARLIER DISCUSSION WITH THE OWNER. THE OWNER'S TASK."
        self.assertEqual(owner.named(said, "Mark"),
                         "Mark reads it. Show Mark's files. EARLIER DISCUSSION WITH MARK. MARK'S TASK.")
        self.assertEqual(owner.named(said, ""), said)
        self.assertEqual(owner.named("the owners of the house", "Mark"), "the owners of the house", "a word, not part of one")

    def test_who_they_are_is_said_once_with_their_pronouns(self):
        told = owner.about("Mark", "he/him")
        self.assertIn("Mark's pronouns are he/him.", told)
        self.assertIn("not \"the owner\"", told)
        self.assertIn("uses the pronouns they/them", owner.about("", "they/them"))
        self.assertEqual(owner.about("", ""), "")

    def test_the_runner_asks_it_from_the_shell(self):
        done = subprocess.run([sys.executable, os.path.join(HERE, "owner.py"), "name", "Sam"], input="for the owner\n",
                              capture_output=True, text=True)
        self.assertEqual(done.stdout, "for Sam\n")


if __name__ == "__main__":
    unittest.main()
