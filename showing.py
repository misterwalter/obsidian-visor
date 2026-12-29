#!/usr/bin/env python3
"""What an agent may put in front of the owner, and what a note says it must: the one place the kinds, the limits and
the patterns are kept. `show` and `finish` ask it inside the wall (the wall shows this file at /opt/visor/showing.py),
and the runner, autoshow.py and the dispatcher outside it.

A note's `Must show: *.png, report.md` is patterns for the names of files. The round must show at least one file for
each. A file counts when its name fits (upper and lower case alike), it holds something, a picture (or a film, a sound,
a PDF) is one by its first bytes, a PNG to its last, and the round made or changed it: one that was in the workspace
when the round began, untouched since, does not count. What a round is asked is kept in a folder (must-show/), a file each:

    patterns   what is still to be shown, one a line
    old        the contents (SHA-256) of the files that were there when the round began and fit a pattern
    started    empty; its time is when this part's agent was started
    tries      how many times the round has been sent back for what it had not shown
    left       at the end, what was never shown, one a line, and why

    showing.py asked FOLDER WORKSPACE EARLIER PATTERNS   write that folder, for a round (EARLIER is ""), or for a later
                                                         part of one (EARLIER, the results of the part before it)
    showing.py missing FOLDER SHOWN                      print what is still to be shown, and why; exit 1 if anything is
"""

import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat
import struct
import sys
import zlib

PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif", ".bmp")
MEDIA = PICTURES + (".mp4", ".webm", ".mov", ".mkv", ".ogv", ".mp3", ".wav", ".ogg", ".m4a", ".flac", ".pdf")
# Text the notes app does not show as it is, put in a note as text, or in a code block.
AS_TEXT, AS_CODE = (".txt",), (".csv", ".json", ".log")
TEXT = (".md",) + AS_TEXT + AS_CODE
# What is known, by its name alone, to be neither: a note asking for one is told so before anything runs.
NEVER = (".blend", ".blend1", ".glb", ".fbx", ".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".exe", ".dll", ".so",
         ".bin", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".epub", ".psd", ".xcf", ".kra", ".tif", ".tiff",
         ".heic", ".exr", ".avi", ".safetensors", ".gguf", ".onnx", ".pt", ".db", ".sqlite", ".ttf", ".otf", ".woff",
         ".woff2", ".jar", ".apk", ".pck")
FILE_LIMIT, ROUND_LIMIT, COUNT_LIMIT = 50 * 1024 * 1024, 200 * 1024 * 1024, 40
CODE_LIMIT = 1024 * 1024   # other text (a script), at most
KINDS_SAID = ("only pictures, video, audio, PDF and text can be shown: "
              + ", ".join(e[1:] for e in MEDIA + TEXT) + ", or other text up to 1 MB (a script)")
# What `show` was asked and how it went, kept in the show folder, a JSON object a line.
TRIED = ".tried"


def refused(path):
    """Why a file cannot be shown, or None when it can."""
    if os.path.islink(path) or not os.path.isfile(path):
        return "not a file"
    size, name = os.path.getsize(path), path.lower()
    if size > FILE_LIMIT:
        return "over 50 MB"
    if name.endswith(MEDIA + TEXT):
        return None
    if size > CODE_LIMIT:
        return "too large for its kind"
    with open(path, "rb") as f:
        return "a kind that cannot be shown" if b"\0" in f.read() else None


def put(path, folder):
    """Copy a file into the show folder, as it is now, beside any other of its name: the name it is there under. Its
    time goes with it, which tells an old file from a new one."""
    name = os.path.basename(path).lstrip(".") or "file"   # the notes app hides what begins with a dot
    target, n = os.path.join(folder, name), 2
    while os.path.exists(target):
        stem, ext = os.path.splitext(name)
        target, n = os.path.join(folder, f"{stem} {n}{ext}"), n + 1
    shutil.copyfile(path, target)
    shutil.copystat(path, target)
    os.chmod(target, 0o644)
    return os.path.basename(target)


def digest(path):
    """What a file holds, as a hash, to tell the same file from another of the same name."""
    found = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            found.update(block)
    return found.hexdigest()


def tried(folder):
    """What `show` was asked in a run and could not do, as it stands at the end: {path: why}. The file is the agent's
    to write: nothing in it is trusted to be more than words, and a link or a pipe in its place is not read."""
    found = {}
    try:
        opened = os.open(os.path.join(folder, TRIED), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return found
    with open(opened, encoding="utf-8", errors="replace") as f:
        lines = f.read(1 << 20).splitlines() if stat.S_ISREG(os.fstat(opened).st_mode) else []
    for line in lines:
        try:
            entry = json.loads(line)
            path, why = str(entry["path"]), entry.get("why")
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        found.pop(path, None)
        if why:
            found[path] = str(why)
    return found


def patterns(said):
    """What a `Must show:` line asks for: (its patterns, what is wrong with it or None). Only a file's name counts, so
    a folder before it is left out; `png` and `.png` are read as `*.png`."""
    found = []
    for word in (said or "").split(","):
        word = word.strip().strip("`\"'").strip()
        word = word.rsplit("/", 1)[-1]
        if not word:
            continue
        if word.startswith("."):
            word = "*" + word
        elif "." + word.lower() in MEDIA + TEXT:
            word = "*." + word
        if word.lower().endswith(NEVER):
            return [], (f"`{word}` is a kind of file a note cannot show, so no round could show it. Ask for "
                        "a picture of it, or what it says as text")
        if word not in found:
            found.append(word)
    return found, None


def fits(name, pattern):
    """Whether a file's name fits a pattern, upper and lower case alike."""
    return fnmatch.fnmatchcase(name.lower(), pattern.lower())


_BEGINS = {".png": rb"\x89PNG\r\n\x1a\n", ".jpg": rb"\xff\xd8\xff", ".jpeg": rb"\xff\xd8\xff", ".gif": rb"GIF8",
           ".webp": rb"RIFF....WEBP", ".bmp": rb"BM", ".avif": rb"....ftyp", ".svg": rb".*<svg", ".pdf": rb".*%PDF",
           ".mp4": rb"....ftyp", ".mov": rb"....(ftyp|moov|mdat|wide|free)", ".m4a": rb"....ftyp",
           ".webm": rb"\x1a\x45\xdf\xa3", ".mkv": rb"\x1a\x45\xdf\xa3", ".ogv": rb"OggS", ".ogg": rb"OggS",
           ".wav": rb"RIFF....WAVE", ".flac": rb"fLaC", ".mp3": rb"(ID3|\xff[\xe0-\xff])"}


def _whole_png(path):
    """Whether a PNG can be read to its end: each part as long as it says, with its checksum right. One cut short, or
    written wrong by a script of the agent's own, begins as a real one does, and nothing opens it."""
    with open(path, "rb") as f:
        f.seek(8)
        parts = []
        while True:
            head = f.read(8)
            if len(head) < 8:
                return False
            size, kind = struct.unpack(">I4s", head)
            body, check = f.read(size), f.read(4)
            if len(check) < 4 or struct.unpack(">I", check)[0] != zlib.crc32(kind + body):
                return False
            parts.append(kind)
            if kind == b"IEND":
                return parts[0] == b"IHDR" and b"IDAT" in parts


def real(path):
    """Whether a file is what its name says, by its first bytes, and a PNG to its last: a picture, a film, a sound or a
    PDF; anything else, when it is not blank."""
    with open(path, "rb") as f:
        begins = f.read(64 * 1024)
    ext = os.path.splitext(path)[1].lower()
    wanted = _BEGINS.get(ext)
    if ext == ".png" and re.match(wanted, begins, re.DOTALL):
        return _whole_png(path)
    return bool(re.match(wanted, begins, re.DOTALL)) if wanted else bool(begins.strip())


def _lines(folder, name):
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            return [line for line in f.read().splitlines() if line.strip()]
    except OSError:
        return []


def was_there(path, folder):
    """Whether a file is one that was there when the round began, as it was then."""
    try:
        started = os.path.getmtime(os.path.join(folder, "started"))
    except OSError:
        return False
    return os.path.getmtime(path) <= started and digest(path) in _lines(folder, "old")


def missing(folder, shown):
    """What a round has still to show, of what it was asked (folder), with what it has shown so far (shown, its show
    folder): [(pattern, why)]."""
    try:
        names = sorted(n for n in os.listdir(shown) if not n.startswith("."))
    except OSError:
        names = []
    left = []
    for pattern in _lines(folder, "patterns"):
        why = "nothing shown has such a name"
        for name in (n for n in names if fits(n, pattern)):
            path = os.path.join(shown, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            if not real(path):
                ext = os.path.splitext(name)[1].lower()
                why = f"{name} is empty" + (f" or broken, or not a real {ext} file" if ext in _BEGINS else "")
            elif was_there(path, folder):
                why = f"{name} was there before this round, and has not changed"
            else:
                break
        else:
            left.append((pattern, why))
    return left


def ask(folder, work, earlier, said):
    """Write down what a round is asked to show (folder). For a later part of a round (earlier, the results of the part
    before): what is still to be shown, with what was there when the round began and the tries so far."""
    os.makedirs(folder, exist_ok=True)
    before = os.path.join(earlier, "must-show") if earlier else ""
    if before and os.path.isdir(before):
        wanted = [pattern for pattern, _ in missing(before, os.path.join(earlier, "shown"))]
        for name in ("old", "tries"):
            if os.path.exists(os.path.join(before, name)):
                shutil.copyfile(os.path.join(before, name), os.path.join(folder, name))
    else:
        wanted, old = patterns(said)[0], []
        for top, dirs, files in os.walk(work):
            dirs[:] = sorted(d for d in dirs if d != ".git")
            for name in sorted(files):
                path = os.path.join(top, name)
                if any(fits(name, p) for p in wanted) and os.path.isfile(path) and not os.path.islink(path):
                    old.append(digest(path))
        with open(os.path.join(folder, "old"), "w", encoding="utf-8") as f:
            f.writelines(line + "\n" for line in old)
    with open(os.path.join(folder, "patterns"), "w", encoding="utf-8") as f:
        f.writelines(pattern + "\n" for pattern in wanted)


def main(argv):
    if len(argv) == 5 and argv[0] == "asked":
        ask(*argv[1:])
        return 0
    if len(argv) == 3 and argv[0] == "missing":
        left = missing(argv[1], argv[2])
        for pattern, why in left:
            print(f"{pattern}: {why}")
        return 1 if left else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
