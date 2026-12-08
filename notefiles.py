#!/usr/bin/env python3
"""Which files in the notes are notes: the one place every part of visor that looks through a folder for notes
(tasks in inbox/, repeating notes, model and tool notes, characters' notes and memories, canon, game cards, live
logs) asks.

A note is a `.md` file that is not hidden (the notes app's and sync's own files begin with a dot) and is not a
gallery (gallery.py): a `_gallery.md` is a gallery and nothing else, wherever it is, so no part of visor ever
reads one as a task, a setting or a note of any kind.
"""

import os

import gallery


def is_note(name):
    """Whether a file, by its name, is a note."""
    name = os.path.basename(name)
    return name.lower().endswith(".md") and not name.startswith(".") and not gallery.is_gallery(name)


def names(folder):
    """The names of the notes in a folder, in order. Raises OSError as os.listdir does."""
    return sorted(n for n in os.listdir(folder) if is_note(n))


def walk(top):
    """The notes in a folder and every folder inside it that is not hidden: (folder, [note names]), folders in
    order."""
    for folder, dirs, files in os.walk(top):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        yield folder, sorted(n for n in files if is_note(n))
