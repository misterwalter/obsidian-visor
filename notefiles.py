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


# The longest text file shown as a note, in a code block (code_block).
CODE_LIMIT = 1024 * 1024


def text_of(path, limit=CODE_LIMIT):
    """A file's text, for showing it in a note; None when it is no text (it holds a zero byte, or is not UTF-8), or
    is over limit bytes."""
    try:
        if os.path.getsize(path) > limit:
            return None
        with open(path, "rb") as f:
            data = f.read()
        if b"\0" in data:
            return None
        return data.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def fenced(text, name):
    """Text in a code block, its language named by the file name's extension; the fence longer than any run of
    back-ticks in it, so that nothing in the text can close it."""
    language = name.rsplit(".", 1)[-1].lower() if "." in os.path.basename(name) else ""
    fence = "```"
    while fence in text:
        fence += "`"
    return f"{fence}{language}\n{text.rstrip()}\n{fence}\n"


def code_block(path, name, limit=CODE_LIMIT):
    """A text file of a kind notes do not show (a script) as a note's code block; None when it is no text, or too
    long (text_of)."""
    text = text_of(path, limit)
    return None if text is None else fenced(text, name)


def walk(top):
    """The notes in a folder and every folder inside it that is not hidden: (folder, [note names]), folders in
    order."""
    for folder, dirs, files in os.walk(top):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        yield folder, sorted(n for n in files if is_note(n))
