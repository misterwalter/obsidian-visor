"""A command-line reader for a folder of stories.

    python3 reader.py FOLDER list
    python3 reader.py FOLDER read TITLE [PAGE]
    python3 reader.py FOLDER search WORD
    python3 reader.py FOLDER chapters TITLE
"""

import json
import os
import sys

from library import load_library
from pages import paginate

WIDTH, HEIGHT = 60, 20


def _bookmarks(folder):
    try:
        with open(os.path.join(folder, ".bookmarks.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_bookmarks(folder, marks):
    with open(os.path.join(folder, ".bookmarks.json"), "w", encoding="utf-8") as f:
        json.dump(marks, f)


def _find(stories, title):
    wanted = title.strip().lower()
    return next((s for s in stories if s["title"].lower() == wanted), None)


def command_list(folder, stories, args):
    if not stories:
        print("No stories.")
    for story in stories:
        print(f"{story['title']} ({story['words']} words)")
    return 0


def command_read(folder, stories, args):
    story = _find(stories, args[0]) if args else None
    if story is None:
        print(f'No story called "{args[0] if args else ""}".')
        return 1
    pages = paginate(story["text"], WIDTH, HEIGHT)
    if not pages:
        print("(empty)")
        return 0
    marks = _bookmarks(folder)
    page = int(args[1]) if len(args) > 1 else marks.get(story["title"], 1)
    if not 1 <= page <= len(pages):
        print(f"No page {page}: the story has {len(pages)} pages.")
        return 1
    print("\n".join(pages[page - 1]))
    print(f"-- page {page} of {len(pages)} --")
    marks[story["title"]] = min(page + 1, len(pages))
    _save_bookmarks(folder, marks)
    return 0


def command_search(folder, stories, args):
    word = (args[0] if args else "").lower()
    found = False
    for story in stories:
        for number, page in enumerate(paginate(story["text"], WIDTH, HEIGHT), 1):
            if word and word in "\n".join(page).lower():
                print(f"{story['title']}: page {number}")
                found = True
    if not found:
        print("Nothing found.")
    return 0


def command_chapters(folder, stories, args):
    story = _find(stories, args[0]) if args else None
    if story is None:
        print(f'No story called "{args[0] if args else ""}".')
        return 1
    found = False
    for number, page in enumerate(paginate(story["text"], WIDTH, HEIGHT), 1):
        for line in page:
            if line.startswith("## "):
                print(f"{line[3:].strip()} (page {number})")
                found = True
    if not found:
        print("No chapters.")
    return 0


COMMANDS = {"list": command_list, "read": command_read, "search": command_search, "chapters": command_chapters}


def main(argv):
    if len(argv) < 3 or argv[2] not in COMMANDS:
        print("usage: reader.py FOLDER list | read TITLE [PAGE] | search WORD | chapters TITLE")
        return 2
    folder = argv[1]
    return COMMANDS[argv[2]](folder, load_library(folder), argv[3:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
