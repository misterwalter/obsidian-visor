"""A character's memory: what a run is shown of it, and what it changed, put back (memory.py)."""

import datetime
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import memory  # noqa: E402

WHEN = datetime.datetime(2026, 12, 12, 14, 30)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class TagsTest(unittest.TestCase):
    def test_a_name_becomes_a_tag_and_a_line_is_shown_only_with_all_its_tags(self):
        self.assertEqual(memory.tag("TOMORROW FOREVER"), "tomorrow-forever")
        line = "- the sister visits in March #from/journal #from/canon"
        self.assertEqual(memory.tags_in(line), {"journal", "canon"})
        self.assertEqual(memory.untagged(line), "- the sister visits in March")
        self.assertTrue(memory.shown({"journal"}, {"journal", "canon"}))
        self.assertFalse(memory.shown({"journal", "canon"}, {"journal"}))
        self.assertEqual(memory.tags_in("- a #fromage and a #from-x"), set(), "only from/ tags count")

    def test_a_page_s_tags_are_in_its_properties_and_kept_beside_the_owner_s(self):
        page = "---\ntags:\n  - games\n  - from/journal\naliases: [x]\n---\nThe text.\n"
        self.assertEqual(memory.page_tags(page), {"journal"})
        self.assertEqual(memory.page_body(page), "---\ntags:\n  - games\naliases: [x]\n---\nThe text.\n")
        again = memory.with_page_tags(page, {"journal", "canon"})
        self.assertEqual(memory.page_tags(again), {"journal", "canon"})
        self.assertIn("  - games", again)
        self.assertEqual(memory.with_page_tags("Just text.\n", set()), "Just text.\n")
        self.assertEqual(memory.page_tags("---\ntags: [from/canon, other]\n---\nx"), {"canon"})


class FrontPageTest(unittest.TestCase):
    FRONT = ("# Memory\n\n## The game\n\n- the controls are WASD\n- the owner's sister visits #from/journal\n\n"
             "## Lately\n\n- the canon's hero is Ada #from/canon\n")

    def test_a_run_sees_only_what_it_may_know_and_no_tags(self):
        seen = memory.visible_front(self.FRONT, {"journal"})
        self.assertIn("- the owner's sister visits\n", seen)
        self.assertNotIn("#from", seen)
        self.assertNotIn("Ada", seen)
        self.assertIn("## Lately", seen, "headings are always shown")

    def test_what_a_run_adds_carries_its_tags_and_what_it_was_not_shown_stays(self):
        known = {"journal"}
        staged = [line for _, line in memory.items(memory.visible_front(self.FRONT, known))]
        after = ("# Memory\n\n## The game\n\n- the controls are WASD, and Q quits\n- the owner's sister visits\n\n"
                 "## Tools\n\n- bench/play.py drives the game\n")
        text, added, removed = memory.merge_front(self.FRONT, staged, after, known)
        self.assertEqual(added, ["- the controls are WASD, and Q quits", "- bench/play.py drives the game"])
        self.assertEqual(removed, ["- the controls are WASD"])
        self.assertIn("- the controls are WASD, and Q quits #from/journal\n", text)
        self.assertIn("- the canon's hero is Ada #from/canon", text, "not shown, so not taken out")
        self.assertIn("## Tools\n\n- bench/play.py drives the game #from/journal\n", text)
        self.assertIn("- the owner's sister visits #from/journal", text)
        self.assertLess(text.index("Q quits"), text.index("## Lately"), "under the heading it was written under")

    def test_a_line_the_owner_took_out_during_the_run_is_not_put_back(self):
        staged = [line for _, line in memory.items(memory.visible_front(self.FRONT, set()))]
        owner_now = self.FRONT.replace("- the controls are WASD\n", "")
        text, added, removed = memory.merge_front(owner_now, staged, memory.visible_front(self.FRONT, set()), set())
        self.assertEqual((added, removed), ([], []))
        self.assertNotIn("WASD", text)

    def test_a_tag_the_run_wrote_itself_is_not_taken(self):
        staged = []
        text, added, _ = memory.merge_front("# Memory\n", staged, "# Memory\n\n- x #from/canon\n", {"journal"})
        self.assertIn("- x #from/journal\n", text)
        self.assertNotIn("#from/canon", text)

    def test_the_placeholder_goes_once_something_is_remembered(self):
        text, _, _ = memory.merge_front(memory.FRONT_START, ["Nothing yet."],
                                        "# Memory\n\nNothing yet.\n\n## Lately\n\n- a thing\n", set())
        self.assertNotIn("Nothing yet.", text)
        self.assertIn("- a thing", text)


class StageAndMergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "Gordon")
        self.staged = os.path.join(self.tmp.name, "staged")
        write(os.path.join(self.home, "memory.md"), "# Memory\n\n- keep it short\n- a secret #from/journal\n")
        write(os.path.join(self.home, "memory", "the-game.md"), "How the game goes.\n")
        write(os.path.join(self.home, "memory", "diary.md"), "---\ntags:\n  - from/journal\n---\nPrivate.\n")
        write(os.path.join(self.home, "bench", "play.py"), "print('play')\n")
        write(os.path.join(self.home, "bench", "peek.py"), "print('peek')\n")
        write(os.path.join(self.home, "bench", "_tags.md"), "- `peek.py` #from/journal\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_run_without_the_journal_sees_none_of_it(self):
        shown = memory.stage_memory(self.home, self.staged, set())
        self.assertEqual(shown["front"], ["- keep it short"])
        self.assertEqual(sorted(shown["pages"]), ["the-game.md"])
        self.assertFalse(os.path.exists(os.path.join(self.staged, "memory", "diary.md")))
        bench = memory.stage_bench(self.home, self.staged, set())
        self.assertEqual(sorted(bench), ["play.py"])
        self.assertFalse(os.path.exists(os.path.join(self.staged, "bench", "_tags.md")))

    def test_pages_changed_added_and_taken_out_go_back(self):
        known = {"canon"}
        shown = memory.stage_memory(self.home, self.staged, known)
        write(os.path.join(self.staged, "memory", "the-game.md"), "How the game goes: Q quits.\n")
        write(os.path.join(self.staged, "memory", "diary.md"), "Overwrite what I could not see.\n")
        write(os.path.join(self.staged, "memory.md"), "# Memory\n\n- [[controls]]: the keys\n")
        write(os.path.join(self.staged, "memory", "controls.md"), "WASD.\n")
        report = memory.merge_memory(self.home, self.staged, shown, known)
        self.assertEqual(report["pages"]["changed"], ["the-game"])
        self.assertEqual(report["pages"]["added"], ["controls", "diary 2"], "the hidden page stays as it was")
        self.assertEqual(report["removed"], ["- keep it short"])
        self.assertEqual(read(os.path.join(self.home, "memory", "diary.md")),
                         "---\ntags:\n  - from/journal\n---\nPrivate.\n")
        changed = read(os.path.join(self.home, "memory", "the-game.md"))
        self.assertEqual(memory.page_tags(changed), {"canon"})
        self.assertNotIn("keep it short", read(os.path.join(self.home, "memory.md")))
        self.assertIn("- a secret #from/journal", read(os.path.join(self.home, "memory.md")))
        shown = memory.stage_memory(self.home, self.staged + "2", known)
        os.remove(os.path.join(self.staged + "2", "memory", "the-game.md"))
        report = memory.merge_memory(self.home, self.staged + "2", shown, known)
        self.assertEqual(report["pages"]["removed"], ["the-game"])
        self.assertFalse(os.path.exists(os.path.join(self.home, "memory", "the-game.md")))
        self.assertEqual(sorted(os.listdir(self.home)), ["bench", "memory", "memory.md"], "nothing else is kept of it")

    def test_what_a_run_left_too_large_or_unreadable_is_not_taken_for_taken_out(self):
        shown = memory.stage_memory(self.home, self.staged, set())
        bench = memory.stage_bench(self.home, self.staged, set())
        with open(os.path.join(self.staged, "memory", "the-game.md"), "wb") as f:
            f.write(b"caf\xe9")
        write(os.path.join(self.staged, "bench", "play.py"), "x" * (memory.BENCH_FILE_LIMIT + 1))
        self.assertEqual(memory.merge_memory(self.home, self.staged, shown, set())["pages"]["removed"], [])
        report = memory.merge_bench(self.home, self.staged, bench, set())
        self.assertEqual((report["removed"], report["skipped"]), ([], ["play.py"]))
        self.assertEqual(read(os.path.join(self.home, "memory", "the-game.md")), "How the game goes.\n")
        self.assertEqual(read(os.path.join(self.home, "bench", "play.py")), "print('play')\n")

    def test_a_page_the_owner_changed_meanwhile_is_theirs_and_the_run_s_goes_beside_it(self):
        shown = memory.stage_memory(self.home, self.staged, set())
        write(os.path.join(self.home, "memory", "the-game.md"), "The owner's version.\n")
        write(os.path.join(self.staged, "memory", "the-game.md"), "The run's version.\n")
        report = memory.merge_memory(self.home, self.staged, shown, set())
        self.assertEqual(read(os.path.join(self.home, "memory", "the-game.md")), "The owner's version.\n")
        self.assertEqual(read(os.path.join(self.home, "memory", "the-game 2.md")), "The run's version.\n")
        self.assertEqual(report["pages"]["added"], ["the-game 2"])

    def test_the_bench_keeps_new_scripts_with_the_run_s_tags_and_drops_what_it_took_off(self):
        known = {"journal"}
        shown = memory.stage_bench(self.home, self.staged, known)
        write(os.path.join(self.staged, "bench", "move.sh"), "#!/bin/sh\necho move\n")
        os.chmod(os.path.join(self.staged, "bench", "move.sh"), 0o755)
        os.remove(os.path.join(self.staged, "bench", "play.py"))
        report = memory.merge_bench(self.home, self.staged, shown, known)
        self.assertEqual((report["added"], report["removed"]), (["move.sh"], ["play.py"]))
        self.assertTrue(os.access(os.path.join(self.home, "bench", "move.sh"), os.X_OK))
        self.assertFalse(os.path.exists(os.path.join(self.home, "bench", "play.py")))
        self.assertEqual(memory.bench_tags(self.home), {"peek.py": {"journal"}, "move.sh": {"journal"}})

    def test_a_front_page_that_cannot_be_read_is_never_written_over(self):
        front = os.path.join(self.home, "memory.md")
        for n, broken in enumerate((b"# Memory\n\n- caf\xe9\n", b"# Memory\n\n" + b"- a fact\n" * 50_000)):
            with open(front, "wb") as f:
                f.write(broken)
            self.assertIn("characters/Gordon/memory.md", memory.problem(self.home))
            staged = self.staged + str(n)
            shown = memory.stage_memory(self.home, staged, set())
            write(os.path.join(staged, "memory.md"), "# Memory\n\n- new\n")
            with self.assertRaises(OSError):
                memory.merge_memory(self.home, staged, shown, set())
            with open(front, "rb") as f:
                self.assertEqual(f.read(), broken)
        os.remove(front)
        self.assertEqual(memory.problem(self.home), "", "none yet is no problem")
        self.assertEqual(memory.front_page(self.home), memory.FRONT_START)

    def test_a_run_cannot_make_the_front_page_too_long_to_read_again(self):
        line = "- " + "a hidden fact " * 20 + "#from/journal\n"
        write(os.path.join(self.home, "memory.md"), "# Memory\n\n" + line * 1300)
        before = read(os.path.join(self.home, "memory.md"))
        shown = memory.stage_memory(self.home, self.staged, set())
        write(os.path.join(self.staged, "memory.md"), "# Memory\n\n" + ("- " + "new " * 75 + "\n") * 200)
        with self.assertRaises(OSError):
            memory.merge_memory(self.home, self.staged, shown, set())
        self.assertEqual(read(os.path.join(self.home, "memory.md")), before)

    def test_links_and_pipes_a_run_leaves_are_never_read(self):
        secrets = os.path.join(self.tmp.name, "secrets")
        write(os.path.join(secrets, "key.md"), "PRIVATE KEY\n")
        for swap in ("a file at a time", "whole folders"):
            staged = os.path.join(self.tmp.name, swap)
            shown = memory.stage_memory(self.home, staged, set())
            bench = memory.stage_bench(self.home, staged, set())
            key = os.path.join(secrets, "key.md")
            os.remove(os.path.join(staged, "memory.md"))
            os.symlink(key, os.path.join(staged, "memory.md"))
            os.symlink(key, os.path.join(staged, "entry.md"))
            if swap == "whole folders":
                for folder in ("memory", "bench"):
                    shutil.rmtree(os.path.join(staged, folder))
                    os.symlink(secrets, os.path.join(staged, folder))
            else:
                for folder in ("memory", "bench"):
                    os.symlink(key, os.path.join(staged, folder, "x.md"))
                    os.symlink(secrets, os.path.join(staged, folder, "deeper"))
                os.mkfifo(os.path.join(staged, "memory", "pipe.md"))   # read, it would hang for good
                os.chmod(os.path.join(staged, "memory"), 0o555)        # shut, so that it cannot be tidied
            memory.merge_memory(self.home, staged, shown, set())
            memory.merge_bench(self.home, staged, bench, set())
            self.assertEqual(memory.words(staged), "")
            for top, _, names in os.walk(self.home):
                for name in names:
                    self.assertNotIn("PRIVATE KEY", read(os.path.join(top, name)), name)
            self.assertIn("- keep it short", read(os.path.join(self.home, "memory.md")), "a link is no front page")
        self.assertEqual(read(os.path.join(secrets, "key.md")), "PRIVATE KEY\n", "what a link points to is left alone")

    def test_a_run_s_own_words_are_kept_to_a_length(self):
        write(os.path.join(self.staged, "entry.md"), "x" * 1_000_000)
        self.assertEqual(len(memory.words(self.staged)), memory.WORDS_LIMIT)

    def test_a_journal_entry_has_visor_s_facts_their_words_and_the_run_s_tags(self):
        path = memory.journal_entry(self.home, WHEN, "playtest.md", ["round: agent", "exit 0"],
                                    "The controls beat me for ten minutes again.", {"journal"})
        text = read(path)
        self.assertTrue(path.endswith("journal/2026-12-12 1430 playtest.md"))
        self.assertEqual(memory.page_tags(text), {"journal"})
        self.assertIn("- round: agent\n", text)
        self.assertIn("ten minutes again", text)
        memory.stage_journal(self.home, os.path.join(self.tmp.name, "past"), set())
        self.assertEqual(os.listdir(os.path.join(self.tmp.name, "past", "journal")), [], "tagged: not shown")

    def test_a_name_they_ask_for_on_their_front_page_is_told_once(self):
        self.assertEqual(memory.preferred("# Memory\n\n- Preferred name: `Gordie` #from/journal\n"), "Gordie")
        shown = memory.stage_memory(self.home, self.staged, set())
        with open(os.path.join(self.staged, "memory.md"), "a") as f:
            f.write("Preferred name: Gordie\n")
        self.assertEqual(memory.merge_memory(self.home, self.staged, shown, set())["preferred"], "Gordie")
        shown = memory.stage_memory(self.home, self.staged, set())
        self.assertEqual(memory.merge_memory(self.home, self.staged, shown, set())["preferred"], "",
                         "asked already: not told again")
        self.assertIn("**Gordon would like to be called Gordie.**",
                      memory.said("Gordon", {"added": [], "removed": [], "preferred": "Gordie",
                                             "pages": {"added": [], "changed": [], "removed": []}}, {}))

    def test_what_the_owner_is_told(self):
        text = memory.said("Gordon", {"added": ["- Q quits"], "removed": [], "pages": {"added": ["controls"],
                                      "changed": [], "removed": []}}, {"added": ["move.sh"]}, "/x/journal/e.md")
        self.assertIn("**Gordon's memory, from this run:**", text)
        self.assertIn("- added: Q quits", text)
        self.assertIn("- new page: [[controls]]", text)
        self.assertIn("- new on the bench: `move.sh`", text)
        self.assertIn("- journal: [[e]]", text)
        self.assertEqual(memory.said("Gordon", {"added": [], "removed": [], "pages": {"added": [], "changed": [],
                                                                                   "removed": []}}, {}), "")


if __name__ == "__main__":
    unittest.main()
