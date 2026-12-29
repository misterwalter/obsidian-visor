#!/usr/bin/env python3
"""autoshow.py: what an agent made for the owner and forgot to show, brought out anyway."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import showing  # noqa: E402


class AutoshowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = os.path.join(self.tmp.name, "work")
        self.shown = os.path.join(self.tmp.name, "shown")
        os.makedirs(self.shown)
        self.git = git = lambda *a: subprocess.run(
            ["git", "-C", self.work, "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
        self.temp = os.path.join(self.tmp.name, "run-tmp")
        os.makedirs(self.temp)
        os.makedirs(self.work)
        git("init", "--quiet")
        self.write("src/main.gd", "old")
        self.write("docs/old.png", "old picture")
        git("add", "-A")
        git("commit", "--quiet", "-m", "start")
        # What the run did: changed code, a new chart, a changed picture, a cache, a log and a link out.
        self.write("src/main.gd", "new")
        self.write("out/chart.png", "chart")
        self.write("docs/old.png", "new picture")
        self.write(".godot/imported/icon.png", "cache")
        self.write("out/run.log", "log")
        os.symlink("/etc/passwd", os.path.join(self.work, "out", "secret.txt"))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        os.makedirs(os.path.dirname(os.path.join(self.work, rel)), exist_ok=True)
        with open(os.path.join(self.work, rel), "w") as f:
            f.write(text)

    def tried(self, path, why, name=None):
        """As inside/show writes down what it was asked."""
        with open(os.path.join(self.shown, showing.TRIED), "a") as f:
            f.write(json.dumps({"path": path, "why": why, "name": name}) + "\n")

    def not_shown(self):
        with open(os.path.join(self.tmp.name, "not-shown.json")) as f:
            return json.load(f)

    def run_it(self, message, *more):
        path = os.path.join(self.tmp.name, "final-message.md")
        with open(path, "w") as f:
            f.write(message)
        done = subprocess.run([sys.executable, os.path.join(HERE, "autoshow.py"), self.work, path, self.shown,
                               "--tmp", self.temp, "--not-shown", os.path.join(self.tmp.name, "not-shown.json"), *more],
                              capture_output=True, text=True, check=True)
        return done.stdout.split("\n")[:-1]

    def test_what_is_named_and_the_pictures_made_are_shown_and_nothing_else(self):
        shown = self.run_it("Done. The log is in `out/run.log`, the code in src/main.gd, and see out/secret.txt.")
        self.assertEqual(shown, ["out/run.log", "docs/old.png", "out/chart.png"])
        self.assertEqual(sorted(os.listdir(self.shown)), ["chart.png", "old.png", "run.log"])
        self.assertEqual(open(os.path.join(self.shown, "chart.png")).read(), "chart")

    def test_what_the_agent_showed_itself_is_not_shown_twice(self):
        with open(os.path.join(self.shown, "chart.png"), "w") as f:
            f.write("chart")
        self.assertEqual(self.run_it("Made out/chart.png."), ["docs/old.png"])

    def test_a_file_of_the_same_name_and_other_contents_is_still_shown(self):
        with open(os.path.join(self.shown, "chart.png"), "w") as f:
            f.write("another comic's chart")
        self.assertEqual(self.run_it("Made out/chart.png."), ["out/chart.png", "docs/old.png"])
        self.assertEqual(open(os.path.join(self.shown, "chart 2.png")).read(), "chart")

    def test_a_path_out_of_the_workspace_is_passed_over(self):
        self.assertEqual(self.run_it("See /etc/hostname.txt and ../outside.png."), ["docs/old.png", "out/chart.png"])

    def test_what_was_there_already_is_not_shown_for_being_named(self):
        self.write("README.md", "old")
        self.git("add", "README.md")
        self.git("commit", "--quiet", "-m", "more")
        self.assertEqual(self.run_it("As README.md says."), ["docs/old.png", "out/chart.png"])

    def test_a_name_with_spaces_or_accents_or_no_path_is_found(self):
        self.write("out/the plan.txt", "a")
        self.write("out/caf\u00e9.png", "b")
        self.write("out/deep/list.csv", "c")
        self.assertEqual(self.run_it("Wrote `the plan.txt`, then list.csv."),
                         ["out/the plan.txt", "out/deep/list.csv", "docs/old.png", "out/caf\u00e9.png", "out/chart.png"])

    def test_in_a_folder_that_goes_with_the_round_any_kind_named_is_shown_and_on_a_repository_what_git_ignores(self):
        self.write("tool.py", "print(1)")
        self.write("page.html", "<p>")
        self.assertEqual(self.run_it("I made tool.py.", "--round", "scratch")[0], "tool.py")
        self.write("tool2.py", "print(2)")
        self.write(".gitignore", "build/\nnode_modules/\n")
        self.write("build/out.py", "print(3)")
        self.write("build/render.png", "render")
        self.write("node_modules/icon.png", "icon")
        self.assertEqual(self.run_it("Wrote tool2.py and build/out.py."), ["build/out.py", "build/render.png"],
                         "tool2.py is on the branch; a package's icon is nobody's work")

    def test_what_is_in_the_run_s_tmp_is_shown_when_named_and_never_through_a_link(self):
        for name, text in (("chart.png", "tmp chart"), ("frames/1.png", "frame"), ("notes.txt", "notes")):
            os.makedirs(os.path.dirname(os.path.join(self.temp, name)), exist_ok=True)
            with open(os.path.join(self.temp, name), "w") as f:
                f.write(text)
        os.symlink("/etc/passwd", os.path.join(self.temp, "passwd.txt"))
        shown = self.run_it("The chart is /tmp/chart.png, with notes.txt; see /tmp/passwd.txt.", "--round", "folder")
        self.assertEqual(shown, ["/tmp/chart.png", "/tmp/notes.txt"], "on a folder project, the rest are its drafts")

    def test_an_agent_that_stops_without_a_word_is_read_by_what_it_last_thought(self):
        # Real ones: it wrote the file, thought this, and stopped, with an earlier line or none as its closing message.
        self.write("notes.md", "notes")
        with open(os.path.join(self.temp, "packing-list.md"), "w") as f:
            f.write("- tent")
        thought = os.path.join(self.tmp.name, "last-thought.txt")
        with open(thought, "w") as f:
            f.write("I've written the list to `/tmp/packing-list.md`. Now I'll present it to the owner.\n")
        self.assertEqual(self.run_it("I'll write `notes.md` for you.", "--round", "chat", "--thought", thought),
                         ["notes.md", "/tmp/packing-list.md", "docs/old.png", "out/chart.png"])

    def test_with_no_word_and_no_thought_of_a_file_all_it_made_is_shown_where_it_would_be_lost(self):
        for picture in ("out/chart.png", "docs/old.png"):
            os.remove(os.path.join(self.work, picture))
        self.write("notes.md", "notes")
        with open(os.path.join(self.temp, "packing-list.md"), "w") as f:
            f.write("- tent")
        self.assertEqual(self.run_it("", "--thought", "/nowhere"), [], "on a repository it is on the branch")
        self.assertEqual(sorted(self.run_it("", "--round", "scratch")), ["/tmp/packing-list.md", "notes.md", "out/run.log"])

    def test_what_it_tried_to_show_too_early_is_shown_and_what_never_was_is_said(self):
        self.write("late.yaml", "a: 1")
        self.tried(os.path.join(self.work, "late.yaml"), "not a file")
        # An earlier part of the round, whose workspace had another name.
        self.write("early.txt", "early")
        self.tried(os.path.join(os.path.dirname(self.work), "part-one", "early.txt"), "not a file")
        self.tried(os.path.join(self.work, "never.png"), "not a file")
        self.tried(os.path.join(self.work, "model.blend"), "a kind that cannot be shown")
        self.tried(os.path.join(self.work, "chart.png"), "not a file")
        with open(os.path.join(self.shown, "chart.png"), "w") as f:
            f.write("chart")
        self.assertEqual(self.run_it("Done."), ["late.yaml", "early.txt", "docs/old.png"])
        self.assertEqual(self.not_shown(), [["never.png", "there is no such file, or it is a link"],
                                            ["model.blend", "a kind that cannot be shown"]],
                         "chart.png was shown from somewhere else after all")

    def test_what_an_earlier_part_committed_is_still_the_round_s_and_no_more_than_a_round_may_show(self):
        base = subprocess.run(["git", "-C", self.work, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", "part one")
        self.assertEqual(self.run_it("Done."), [])
        self.assertEqual(self.run_it("Done.", "--base", base), ["docs/old.png", "out/chart.png"])
        for n in range(45):
            self.write(f"more/{n:02}.png", f"picture {n}")
        self.assertEqual(len(self.run_it("Done.", "--base", base)), showing.COUNT_LIMIT - 2)
        self.assertEqual(self.not_shown()[0], ["more/38.png", "the round had shown 40 files"])
        self.assertEqual(len(self.not_shown()), 7)

    def test_in_a_chat_a_character_s_memory_is_never_shown_nor_what_the_owner_left_them(self):
        started = os.path.join(self.tmp.name, "started")
        open(started, "w").close()
        os.utime(started, (2 ** 31 - 10 ** 8,) * 2)
        self.write("memory.md", "a secret")
        self.write("memory/boat.md", "another")
        self.write("poem.md", "roses")
        for name in ("memory.md", "memory/boat.md", "poem.md"):
            os.utime(os.path.join(self.work, name), (2 ** 31 - 10 ** 7,) * 2)
        self.git("rm", "--quiet", "--cached", "-r", ".")
        self.assertEqual(self.run_it("I put it in memory.md, memory/boat.md and poem.md.", "--round", "chat", "--since",
                                     started, "--base", "none"), ["poem.md"])


if __name__ == "__main__":
    unittest.main()
