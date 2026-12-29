#!/usr/bin/env python3
"""What an agent made for the owner to see and did not show: brought out as if it had.

An agent is asked to `show` the files it makes for the owner, and a weaker model forgets, or tries and fails.
After the agent is done, the runner calls this, outside the wall, on the workspace and on what the run left in its
/tmp. These are shown:

- a file it tried to show and could not (`show chart.png`, before chart.png was there), when it is there now;
- a file the run made that its closing message names, by its path or its name alone. In an errand's own folder and in
  /tmp, which are deleted with the round, a file of any kind `show` takes. On a repository, media and text, and other
  files only when git ignores them: the rest is on the branch;
- a picture, video, sound or PDF the run made or changed, named or not, unless it is in a hidden folder (a tool's
  cache, as `.godot/`) or a folder of installed packages. One in /tmp is shown only when named.

An agent may also end on a thought, without a word: it meant to show a file and stopped, or wrote its whole answer
as a thought. What it last thought is then read as well as its closing message; and if nothing at all has been
shown after that, all the media and text it made in a folder deleted with the round, and in /tmp there, is: better a
file too many than its work lost.

On a folder project what the run wrote comes back as drafts, so there only the first counts, and /tmp. In a chat, a
character's memory is never shown.

As many files as a round may show (showing.COUNT_LIMIT), each up to 50 MB, and none the agent showed already: the
same contents, whatever its name (every comic's first page may be `page_001.png`, and only one of them is in the
folder already). Only plain files: a link, or a path that leads out, is passed over. What is brought out goes in the
show folder, where the dispatcher takes it as it takes the agent's own (Rounds._bring_out_shown), with the same limits
again.

With --must, only what the note asks for (`Must show:`, showing.py) and the agent made and did not show: the newest
file of each kind asked, wherever it is.

Usage: autoshow.py WORKSPACE CLOSING-MESSAGE-FILE SHOW-FOLDER [--round scratch|repository|folder|chat]
           [--base COMMIT] [--since FILE] [--tmp FOLDER] [--not-shown FILE] [--must FOLDER] [--thought FILE]
Prints each file it showed, one a line. --base is the commit the round began from (HEAD without it), --since a file
whose time is when it began, --thought a file of the thought the agent ended on, empty if it ended in words. In
--not-shown it leaves, as JSON, what the owner did not get: [[file, why], ...].
"""

import argparse
import json
import os
import re
import subprocess
import sys

import showing

# Folders of installed packages, whose pictures are nobody's work.
PACKAGES = ("node_modules", "site-packages", "dist-packages", "venv", "__pycache__")
TMP_FILES = 5000   # of the run's /tmp, looked at


def inside(top, path):
    """The file's place in a folder, if it is a plain file there and no link leads to it; else None."""
    full = path if os.path.isabs(path) else os.path.join(top, path)
    real, top = os.path.realpath(full), os.path.realpath(top)
    if not real.startswith(top + os.sep):
        return None
    # The same place followed through links or not: no link anywhere on the way within the folder.
    if os.path.relpath(real, top) != os.path.relpath(os.path.abspath(full), os.path.abspath(top)):
        return None
    if os.path.islink(full) or not os.path.isfile(real):
        return None
    return os.path.relpath(real, top)


def _git(work, *args):
    done = subprocess.run(["git", "-C", work, *args], capture_output=True)
    return [os.fsdecode(name) for name in done.stdout.split(b"\0") if name] if done.returncode == 0 else []


def _passed_over(rel):
    return any(part.startswith(".") or part in PACKAGES for part in rel.split("/")[:-1])


def made(work, base="HEAD", since=None, all_since=False):
    """The files the round made or changed, not in hidden folders: {place: whether git ignores it}. since: when the
    round began, for the files git knows nothing of (all_since: of every one, in a folder with no history)."""
    found = {}
    def add(names, ignored, timed):
        for rel in names:
            place = None if _passed_over(rel) else inside(work, rel)
            if place and not (timed and since and os.path.getmtime(os.path.join(work, place)) < since):
                found.setdefault(place, ignored)
    add(_git(work, "diff", "--name-only", "--no-renames", "--diff-filter=d", "-z", base), False, False)
    add(_git(work, "ls-files", "-z", "--others", "--exclude-standard"), False, all_since)
    add(_git(work, "ls-files", "-z", "--others", "--ignored", "--exclude-standard"), True, True)
    return found


def left_in(tmp):
    """The files the run left in its /tmp, not in hidden folders: [place]."""
    found = []
    for top, dirs, files in os.walk(tmp or ""):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in PACKAGES)
        for name in sorted(files):
            place = inside(tmp, os.path.join(top, name))
            if place:
                found.append(place)
            if len(found) >= TMP_FILES:
                return found
    return found


def named(message, files):
    """Which of the files ({place: the paths it may be called by}) a message names, in the order it does: by a path,
    or by its name alone where no longer path in the message is another file's."""
    where, rest = {}, message
    for place, path in sorted(((p, path) for p, paths in files.items() for path in paths), key=lambda e: -len(e[1])):
        for match in re.finditer(r"(?<![\w.-])" + re.escape(path) + r"(?![\w-]|\.\w)", rest):
            where[place] = min(where.get(place, len(message)), match.start())
            rest = rest[:match.start()] + "\0" * len(path) + rest[match.end():]
    for place in files:
        name = os.path.basename(place)
        if place in where or "." not in name.lstrip("."):
            continue
        match = re.search(r"(?<![\w./-])" + re.escape(name) + r"(?![\w-]|\.\w)", rest)
        if match:
            where[place] = match.start()
    return sorted(where, key=where.get)


class Round:
    """What there is to look at: the workspace and the run's /tmp, and what is in the show folder already."""

    def __init__(self, args):
        self.work, self.shown, self.tmp, self.kind = args.work, args.shown, args.tmp, args.round
        since = os.path.getmtime(args.since) if args.since and os.path.exists(args.since) else None
        self.made = made(self.work, args.base if args.base not in ("", "none") else "HEAD", since, self.kind == "chat")
        if self.kind == "chat":
            # A character's memory is theirs, and goes back to their folder.
            self.made = {place: ignored for place, ignored in self.made.items()
                         if os.path.basename(place) != "memory.md" and "memory" not in place.split("/")[:-1]
                         and place.split("/")[0] != "setting"}
        self.in_tmp = left_in(self.tmp)
        there = [n for n in os.listdir(self.shown) if not n.startswith(".") and os.path.isfile(os.path.join(self.shown, n))]
        self.names = [n.lower() for n in there]
        self.already = {showing.digest(os.path.join(self.shown, n)) for n in there}
        self.lost = []   # [(what the agent calls it, why)]

    def where(self, called):
        """Where a file is that the agent calls so: a place in the workspace, or a path in its /tmp."""
        return (os.path.join(self.tmp, called[len("/tmp/"):]) if called.startswith("/tmp/") and self.tmp else
                os.path.join(self.work, called))

    def found(self, path):
        """What the agent calls a file it named by a path of its own, if the file is there; else None. An earlier part
        of the round had the same files in a workspace of another name, beside this one."""
        works = os.path.dirname(os.path.realpath(self.work)) + os.sep
        if path.startswith("/tmp/") and self.tmp and not path.startswith(works):
            place = inside(self.tmp, path[len("/tmp/"):])
            return "/tmp/" + place if place else None
        if path.startswith(works):
            path = path[len(works):].partition(os.sep)[2]
        elif os.path.isabs(path):
            return None
        return inside(self.work, path) if path else None

    def show(self, called):
        """Bring one out, unless the same is there already. Returns whether it was."""
        path = self.where(called)
        why = showing.refused(path)
        if why:
            self.lost.append((called, why))
            return False
        held = showing.digest(path)
        if held in self.already:
            return False
        if len(self.names) >= showing.COUNT_LIMIT:
            self.lost.append((called, f"the round had shown {showing.COUNT_LIMIT} files"))
            return False
        self.already.add(held)
        self.names.append(showing.put(path, self.shown).lower())
        print(called)
        return True

    def asked(self):
        """What the agent tried to show and could not: [what it calls it], those that are there now."""
        there = []
        for path, why in showing.tried(self.shown).items():
            called = self.found(path)
            if called:
                there.append(called)
            elif not any(showing.fits(name, os.path.basename(path)) for name in self.names):
                self.lost.append((self._short(path), "there is no such file, or it is a link" if why == "not a file" else why))
        return there

    def _short(self, path):
        works = os.path.dirname(os.path.realpath(self.work)) + os.sep
        return path[len(works):].partition(os.sep)[2] or path if path.startswith(works) else path

    def meant(self, message):
        """What its closing message names, of what the run made."""
        def lost_with_the_round(place):
            return self.kind in ("scratch", "chat") or self.made[place]
        mine = [] if self.kind == "folder" else [
            place for place in self.made if lost_with_the_round(place) or place.lower().endswith(showing.MEDIA + showing.TEXT)]
        files = {place: (place,) for place in mine}
        files.update({"/tmp/" + place: ("/tmp/" + place,) for place in self.in_tmp})
        return named(message, files)

    def media(self):
        """The pictures, video, sound and PDFs the run made: what git ignores after the rest, and none on a folder
        project but what git ignores there, since the rest are its drafts."""
        found = [(ignored, place) for place, ignored in self.made.items() if place.lower().endswith(showing.MEDIA)
                 and (ignored or self.kind != "folder")]
        return [place for _, place in sorted(found, key=lambda e: e[0])]

    def everything(self):
        """All the media and text the run made that goes with the round."""
        if self.kind not in ("scratch", "chat"):
            return []
        return [called for called in list(self.made) + ["/tmp/" + place for place in self.in_tmp]
                if called.lower().endswith(showing.MEDIA + showing.TEXT)]

    def newest(self, pattern):
        """The newest file the run made that would do for a pattern: what the agent calls it, or None."""
        fit = [called for called in list(self.made) + ["/tmp/" + place for place in self.in_tmp]
               if showing.fits(os.path.basename(called), pattern) and not showing.refused(self.where(called))
               and showing.real(self.where(called))]
        return max(fit, key=lambda called: os.path.getmtime(self.where(called)), default=None)


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def main():
    parser = argparse.ArgumentParser(usage=__doc__)
    for name in ("work", "message", "shown"):
        parser.add_argument(name)
    parser.add_argument("--round", default="repository", choices=("scratch", "repository", "folder", "chat"))
    for name in ("--base", "--since", "--tmp", "--not-shown", "--must", "--thought"):
        parser.add_argument(name, default="")
    args = parser.parse_args()
    this = Round(args)
    if args.must:
        for pattern, _ in showing.missing(args.must, args.shown):
            called = this.newest(pattern)
            if called:
                this.show(called)
        return
    message, thought = read(args.message), read(args.thought)
    silent = bool(thought) or not message.strip()
    for called in dict.fromkeys(this.asked() + this.meant(message + "\n\n" + thought) + this.media()):
        this.show(called)
    if silent and not this.names:
        for called in this.everything():
            this.show(called)
    if args.not_shown:
        with open(args.not_shown, "w", encoding="utf-8") as f:
            json.dump(this.lost, f)


if __name__ == "__main__":
    main()
