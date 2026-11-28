#!/usr/bin/env python3
"""The latents of the pictures visor draws, kept on the server.

A picture is a decode of a latent: the small compressed result of sampling, which is the slow part of drawing
one. Visor keeps each picture's latent (about 100 to 250 KB), so that a picture can later be decoded again with a
better decoder, or have its hands redrawn, without sampling it afresh.

They live in visor's own state folder, not in the notes: `<state>/latents/<note>/<picture>.latent`, with the
facts needed to use it in `<picture>.json` beside it. The picture is named as the note names it (`my note image
3`, without the .png). Nothing is kept for a note when `Keep latents` in VISOR.md is 0, and one is cleared that
many days after it was made.
"""

import json
import os
import re
import time

KEY = "keep latents"
LINE = "Keep latents"
DEFAULT = 7
MOST = 365
DAY = 86400
FOLDER = "latents"


def days(value):
    """The days a latent is kept, from a setting's text: None when it says nothing a person could mean."""
    value = str(value or "").strip()
    return int(value) if value.isdigit() and int(value) <= MOST else None


def _safe(name):
    return re.sub(r'[\\/:*?"<>|]+', "-", name).strip(". ") or "note"


def home(state_dir, note):
    """The folder a note's latents are in: `note` is the note's name, with or without its `.md`."""
    return os.path.join(state_dir, FOLDER, _safe(os.path.splitext(note)[0] if note.endswith(".md") else note))


def paths(state_dir, note, picture):
    """(the latent, its facts) for a picture of a note, named as the note names it, with or without `.png`."""
    stem = _safe(os.path.splitext(picture)[0] if picture.lower().endswith((".png", ".jpg")) else picture)
    base = os.path.join(home(state_dir, note), stem)
    return base + ".latent", base + ".json"


def keep(state_dir, note, picture, latent, facts):
    """Keep a latent a drawing job made, for a picture of a note, with what is needed to decode it again
    (`facts`: the model, size and seed it was drawn with). Returns where it is kept, or None when it could not be."""
    target, about = paths(state_dir, note, picture)
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(latent, "rb") as source, open(target + ".part", "wb") as f:
            f.write(source.read())
        os.replace(target + ".part", target)
        with open(about, "w", encoding="utf-8") as f:
            json.dump(dict(facts, picture=os.path.basename(picture), made=time.strftime("%Y-%m-%d %H:%M")), f, indent=2)
    except OSError:
        return None
    return target


def find(state_dir, note, picture):
    """(the latent's path, its facts) for a picture, or (None, None) when it was never kept or has been cleared."""
    target, about = paths(state_dir, note, picture)
    try:
        with open(about, encoding="utf-8") as f:
            facts = json.load(f)
    except (OSError, ValueError):
        facts = None
    return (target, facts) if os.path.isfile(target) and facts is not None else (None, None)


def clear(state_dir, keep_days, now=None):
    """Remove the latents made `keep_days` days ago or more (0: all of them), with their facts, and the folders
    left empty. Returns how many latents went."""
    root = os.path.join(state_dir, FOLDER)
    now = time.time() if now is None else now
    gone = 0
    try:
        folders = [os.path.join(root, f) for f in os.listdir(root)]
    except OSError:
        return 0
    for folder in folders:
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            try:
                if os.path.isfile(path) and now - os.path.getmtime(path) >= keep_days * DAY:
                    os.remove(path)
                    gone += name.endswith(".latent")
            except OSError:
                pass
        try:
            os.rmdir(folder)  # only when nothing is left in it
        except OSError:
            pass
    return gone
