#!/usr/bin/env python3
"""Galleries: a `_gallery.md` in every folder of the notes that holds media (a picture, sound or video), a page to
scroll through what the folder holds. A folder of notes and PDFs alone has none, whatever its folders hold: a page of
text notes embedded one after another is no use.

Each is visor's: links to the galleries of the folders inside it, then an embed of each note, picture, sound,
video and PDF in the folder, in the order a person would count them (`3.png` before `11.png`). The leading
underscore puts it first in the notes app's list of files. Visor keeps them up to date as files come and go
(dispatcher/galleries.py), and with `Galleries` unticked in VISOR.md, takes them all away again.

A note named `_gallery.md` is a gallery and nothing else, wherever it is: no part of visor reads one as a task, a
setting or a note of any kind (is_gallery). One that holds anything but visor's own links and embeds is the
owner's, and is never rewritten or deleted.
"""

import os
import re

NAME = "_gallery.md"
# Media: pictures, sound and video. A folder holding any has a gallery.
MEDIA = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".bmp",
         ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".mp4", ".webm", ".mov", ".mkv", ".ogv")
# What the notes app shows inside a page: notes, media and PDFs.
EMBEDDABLE = (".md",) + MEDIA + (".pdf",)
# Left out of a gallery: files a sync tool or an editor is still writing, and copies made by a sync conflict.
PASSING = re.compile(r"(\.(tmp|part|partial|crdownload|visor-tmp)$|\.sync-conflict-|^~\$)", re.IGNORECASE)
# A name a `[[...]]` link cannot hold: such a file is embedded the other way, `![](<path>)`.
UNLINKABLE = re.compile(r"[#^|\[\]]")
# Visor's own lines: a link to a gallery, or an embed. A gallery made of nothing else is visor's.
OURS = re.compile(r"^(\[\[[^\]]+/" + re.escape(NAME[:-3]) + r"\|[^\]]*\]\]|!\[\[[^\]]+\]\]|!\[\]\(<[^>]+>\))$")


def is_gallery(filename):
    """Whether a file is a gallery: by its name alone, wherever it is."""
    return os.path.basename(filename).lower() == NAME


def order(name):
    """How names are put in order: as a person counts, not letter by letter. The numbers in a name are compared as
    numbers (`image 3` before `image 11`, `03` the same as `3`), the rest without regard to upper and lower case,
    and the name itself settles a tie."""
    parts = re.split(r"(\d+)", name.lower())
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in parts if p], name


def _wanted(name):
    return (not name.startswith(".") and not is_gallery(name) and name.lower().endswith(EMBEDDABLE)
            and not PASSING.search(name))


def _path(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def _embed(root, path):
    where = _path(root, path)
    return f"![](<{where}>)" if UNLINKABLE.search(where) else f"![[{where}]]"


def _apart(top, skip):
    real = os.path.realpath(top)
    return any(real == s or real.startswith(s + os.sep) for s in skip)


def build(root, skip=()):
    """What every folder's gallery should hold, from root down: {folder: text}, "" for a folder with no media of its
    own, which has none. A gallery links the galleries of the folders inside it, then embeds every file it can
    show. Hidden folders are left out, and those in skip (real paths), with all inside them."""
    wanted = {}
    for top, dirs, files in os.walk(root, topdown=False):
        if any(part.startswith(".") for part in os.path.relpath(top, root).split(os.sep) if part != "."):
            continue
        if _apart(top, skip):
            continue
        inside = sorted((d for d in dirs if not d.startswith(".") and wanted.get(os.path.join(top, d))), key=order)
        shown = sorted((f for f in files if _wanted(f)), key=order)
        lines = [f"[[{_path(root, os.path.join(top, d, NAME[:-3]))}|{d}]]" for d in inside]
        lines += [_embed(root, os.path.join(top, f)) for f in shown]
        has_media = any(f.lower().endswith(MEDIA) for f in shown)
        wanted[top] = "\n".join(lines) + "\n" if has_media else ""
    return wanted


def ours(text):
    """Whether a gallery's text is visor's own: nothing in it but visor's links and embeds."""
    return all(OURS.match(line.strip()) for line in text.splitlines() if line.strip())


def apply(root, write, on=True, known=None, skip=()):
    """Bring every folder's gallery in line with what it holds (on), or take visor's galleries away (off). write:
    how visor puts a note in place whole (dispatcher.notes.write_file). known:
    {path: text} of what each gallery was last found or written as, kept between calls so that a pass reads and
    writes nothing that has not changed; it is updated. A gallery of the owner's own is left alone. Returns
    {"written": n, "removed": n, "left": [paths of the owner's own galleries]}."""
    known = {} if known is None else known
    done = {"written": 0, "removed": 0, "left": []}
    wanted = build(root, skip) if on else {}
    if not on:
        for top, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and not _apart(os.path.join(top, d), skip)]
            if NAME in files:
                wanted[top] = ""
    for folder, text in wanted.items():
        path = os.path.join(folder, NAME)
        if path in known and known[path] == text and (text == "") != os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                there = f.read()
        except FileNotFoundError:
            there = None
        except OSError:
            continue
        if there is not None and not ours(there):
            done["left"].append(path)
            known[path] = text
            continue
        if text and there != text:
            try:
                write(path, text)
                done["written"] += 1
            except OSError:
                continue
        elif not text and there is not None:
            try:
                os.remove(path)
                done["removed"] += 1
            except OSError:
                continue
        known[path] = text
    return done
