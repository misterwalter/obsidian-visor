"""Reading a folder of stories."""

import os


def load_story(path):
    """A story file: its first line (without leading # marks) is the title, the rest is the text.
    Returns {"title": str, "text": str, "words": int}."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        lines = f.read().replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    title = lines.pop(0).lstrip("#").strip() if lines else ""
    text = "\n".join(lines).strip()
    return {"title": title, "text": text, "words": len(text.split())}


def load_library(folder):
    """Every .md and .txt file in a folder, as stories, sorted by title (ignoring case), then by file name."""
    found = []
    for name in sorted(os.listdir(folder)):
        if name.startswith(".") or not name.lower().endswith((".md", ".txt")):
            continue
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            found.append(load_story(path))
    return sorted(found, key=lambda story: story["title"].lower())
