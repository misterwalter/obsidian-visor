#!/usr/bin/env python3
"""Tests for gallery.py: a `_gallery.md` in every folder of the notes.

    python3 tests/test_gallery.py
"""

import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import gallery  # noqa: E402
import notefiles  # noqa: E402
from dispatcher.galleries import Galleries  # noqa: E402


def write(path, text=""):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class GalleryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.written = []

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, *names):
        for name in names:
            path = os.path.join(self.root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            write(path, "x")

    def put(self, path, text):
        self.written.append(path)
        write(path, text)

    def read(self, *parts):
        with open(os.path.join(self.root, *parts), encoding="utf-8") as f:
            return f.read()

    def test_a_folder_s_gallery_embeds_what_it_holds_in_counting_order(self):
        self.make("pics/test.md", "pics/data.md", "pics/image.png", "pics/11.png", "pics/3.png", "pics/Zebra.jpg",
                  "pics/apple.webp")
        gallery.apply(self.root, self.put)
        self.assertEqual(self.read("pics", "_gallery.md"),
                         "![[pics/3.png]]\n![[pics/11.png]]\n![[pics/apple.webp]]\n![[pics/data.md]]\n"
                         "![[pics/image.png]]\n![[pics/test.md]]\n![[pics/Zebra.jpg]]\n")

    def test_numbers_inside_names_count_as_numbers(self):
        names = ["chapter 2 part 10.md", "chapter 2 part 9.md", "chapter 10 part 1.md", "chapter 02 part 3.md"]
        self.assertEqual(sorted(names, key=gallery.order),
                         ["chapter 02 part 3.md", "chapter 2 part 9.md",
                          "chapter 2 part 10.md", "chapter 10 part 1.md"])

    def test_folders_inside_come_first_as_links_and_only_those_with_a_gallery(self):
        self.make("top.md", "cover.png", "media/m.png", "media/a/pic.png", "media/b/.hidden.png", "media/c/notes.txt")
        gallery.apply(self.root, self.put)
        self.assertEqual(self.read("_gallery.md"), "[[media/_gallery|media]]\n![[cover.png]]\n![[top.md]]\n")
        self.assertEqual(self.read("media", "_gallery.md"), "[[media/a/_gallery|a]]\n![[media/m.png]]\n")
        for empty in ("b", "c"):
            self.assertFalse(os.path.exists(os.path.join(self.root, "media", empty, "_gallery.md")))

    def test_only_a_folder_holding_media_has_a_gallery(self):
        self.make("notes/a.md", "papers/doc.pdf", "papers/b.md", "sounds/song.mp3", "sounds/lyrics.md",
                  "films/film.MP4", "outer/inner/pic.jpg", "PICS/Shot.PNG")
        gallery.apply(self.root, self.put)
        for bare in ("notes", "papers", "outer"):
            self.assertFalse(os.path.exists(os.path.join(self.root, bare, "_gallery.md")), bare)
        self.assertFalse(os.path.exists(os.path.join(self.root, "_gallery.md")), "folders inside with media are not enough")
        self.assertEqual(self.read("sounds", "_gallery.md"), "![[sounds/lyrics.md]]\n![[sounds/song.mp3]]\n")
        self.assertEqual(self.read("films", "_gallery.md"), "![[films/film.MP4]]\n")
        self.assertEqual(self.read("outer", "inner", "_gallery.md"), "![[outer/inner/pic.jpg]]\n")
        self.assertEqual(self.read("PICS", "_gallery.md"), "![[PICS/Shot.PNG]]\n")

    def test_visor_s_records_in_the_notes_get_no_gallery(self):
        self.make("workspaces/garden/plot.png", "results/run1/shot.png", "shots/a.png")
        skip = {os.path.realpath(os.path.join(self.root, f)) for f in ("workspaces", "results")}
        gallery.apply(self.root, self.put, skip=skip)
        for apart in (("workspaces", "garden"), ("results", "run1"), ("workspaces",), ("results",)):
            self.assertFalse(os.path.exists(os.path.join(self.root, *apart, "_gallery.md")), apart)
        self.assertEqual(self.read("shots", "_gallery.md"), "![[shots/a.png]]\n")

    def test_visor_s_gallery_in_a_folder_with_no_picture_goes(self):
        self.make("notes/a.md")
        write(os.path.join(self.root, "notes", "_gallery.md"), "![[notes/a.md]]\n")
        done = gallery.apply(self.root, self.put)
        self.assertEqual(done["removed"], 1)
        self.assertFalse(os.path.exists(os.path.join(self.root, "notes", "_gallery.md")))

    def test_hidden_files_and_folders_galleries_and_half_written_files_are_left_out(self):
        self.make("a.png", ".obsidian/x.md", ".trash/old.md", "b.png.part", "c.sync-conflict-20261208.md",
                  ".d.md.visor-tmp", "song.mp3", "film.mp4", "doc.pdf", "data.json")
        gallery.apply(self.root, self.put)
        self.assertEqual(self.read("_gallery.md"), "![[a.png]]\n![[doc.pdf]]\n![[film.mp4]]\n![[song.mp3]]\n")
        self.assertFalse(os.path.exists(os.path.join(self.root, ".obsidian", "_gallery.md")))

    def test_a_name_a_link_cannot_hold_is_embedded_the_other_way(self):
        self.make("issue #3.png")
        gallery.apply(self.root, self.put)
        self.assertEqual(self.read("_gallery.md"), "![](<issue #3.png>)\n")

    def test_nothing_is_written_again_until_the_folder_changes(self):
        self.make("a.png")
        known = {}
        gallery.apply(self.root, self.put, known=known)
        self.assertEqual(len(self.written), 1)
        gallery.apply(self.root, self.put, known=known)
        self.assertEqual(len(self.written), 1, "nothing changed")
        self.make("b.png")
        done = gallery.apply(self.root, self.put, known=known)
        self.assertEqual((done["written"], len(self.written)), (1, 2))
        self.assertEqual(self.read("_gallery.md"), "![[a.png]]\n![[b.png]]\n")

    def test_a_folder_emptied_loses_visor_s_gallery(self):
        self.make("pics/a.png")
        known = {}
        gallery.apply(self.root, self.put, known=known)
        os.remove(os.path.join(self.root, "pics", "a.png"))
        gallery.apply(self.root, self.put, known=known)
        self.assertFalse(os.path.exists(os.path.join(self.root, "pics", "_gallery.md")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "_gallery.md")), "nor a link to it from above")

    def test_a_gallery_of_the_owner_s_own_is_never_rewritten_or_taken_away(self):
        self.make("a.png")
        write(os.path.join(self.root, "_gallery.md"), "My own words\n![[a.png]]\n")
        done = gallery.apply(self.root, self.put)
        self.assertEqual(done["left"], [os.path.join(self.root, "_gallery.md")])
        self.assertEqual(self.read("_gallery.md"), "My own words\n![[a.png]]\n")
        gallery.apply(self.root, self.put, on=False)
        self.assertEqual(self.read("_gallery.md"), "My own words\n![[a.png]]\n")

    def test_turned_off_visor_takes_its_own_galleries_away_and_nothing_else(self):
        self.make("a.png", "pics/b.png", "pics/keep.md")
        gallery.apply(self.root, self.put)
        done = gallery.apply(self.root, self.put, on=False)
        self.assertEqual(done["removed"], 2)
        self.assertEqual(sorted(os.listdir(os.path.join(self.root, "pics"))), ["b.png", "keep.md"])

    def test_a_gallery_is_known_by_its_name_alone(self):
        self.assertTrue(gallery.is_gallery("/notes/inbox/_gallery.md"))
        self.assertTrue(gallery.is_gallery("_Gallery.md"))
        self.assertFalse(gallery.is_gallery("my gallery.md"))
        self.assertTrue(gallery.ours("[[a/b/_gallery|b]]\n![[a/x.png]]\n\n![](<a/#1.png>)\n"))
        self.assertFalse(gallery.ours("![[x.png]]\nA caption\n"))


class NoteFilesTest(unittest.TestCase):
    """notefiles.py: the one place visor asks which files are notes."""

    def test_a_note_is_a_markdown_file_neither_hidden_nor_a_gallery(self):
        self.assertTrue(notefiles.is_note("plan.md"))
        self.assertTrue(notefiles.is_note("/notes/inbox/Plan.MD"))
        for name in ("_gallery.md", "/notes/inbox/_gallery.md", ".plan.md.visor-tmp", ".hidden.md", "pic.png"):
            self.assertFalse(notefiles.is_note(name), name)

    def test_listing_and_walking_give_notes_alone_and_pass_over_hidden_folders(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("b.md", "a.md", "_gallery.md", ".x.md", "pic.png", "sub/c.md", ".trash/d.md"):
                os.makedirs(os.path.dirname(os.path.join(root, name)), exist_ok=True)
                write(os.path.join(root, name), "x")
            self.assertEqual(notefiles.names(root), ["a.md", "b.md"])
            self.assertEqual([(os.path.relpath(f, root), n) for f, n in notefiles.walk(root)],
                             [(".", ["a.md", "b.md"]), ("sub", ["c.md"])])


class KeepingTest(unittest.TestCase):
    """dispatcher/galleries.py: what each pass does."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.logged = []
        self.d = Galleries()
        self.d.tasks, self.d.galleries, self.d.log = self.tmp.name, True, self.logged.append
        self.d.apart = lambda: set()   # visor's records kept in the notes: none here

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_gallery_of_the_owner_s_own_is_said_once(self):
        write(os.path.join(self.tmp.name, "a.png"), "x")
        write(os.path.join(self.tmp.name, "_gallery.md"), "My captions\n![[a.png]]\n")
        for _ in range(3):
            self.d.sync_galleries()
            self.d._gallery_read = 0  # read afresh every time, as at each hour
        said = [m for m in self.logged if "is yours" in m]
        self.assertEqual(len(said), 1, self.logged)

    def test_a_gallery_changed_behind_visor_s_back_is_put_right_at_the_hourly_reading(self):
        write(os.path.join(self.tmp.name, "a.png"), "x")
        path = os.path.join(self.tmp.name, "_gallery.md")
        self.d.sync_galleries()
        write(path, "![[gone.png]]\n")  # a sync brought back an old copy
        self.d.sync_galleries()
        self.assertEqual(open(path).read(), "![[gone.png]]\n", "not looked at again within the hour")
        self.d._gallery_read -= 3600
        self.d.sync_galleries()
        self.assertEqual(open(path).read(), "![[a.png]]\n")

    def test_unticked_the_galleries_go_and_are_not_looked_for_again_within_the_hour(self):
        write(os.path.join(self.tmp.name, "a.png"), "x")
        self.d.sync_galleries()
        self.d.galleries = False
        self.d.sync_galleries()
        path = os.path.join(self.tmp.name, "_gallery.md")
        self.assertFalse(os.path.exists(path))
        write(path, "![[a.png]]\n")
        self.d.sync_galleries()
        self.assertTrue(os.path.exists(path), "left until the hour is up")
        self.d._gallery_read -= 3600
        self.d.sync_galleries()
        self.assertFalse(os.path.exists(path))


if __name__ == "__main__":
    unittest.main()
