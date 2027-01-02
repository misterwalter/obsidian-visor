#!/usr/bin/env python3
"""Characters: who a chat can be with, each a folder in the notes' characters folder.

A character's folder holds two notes. Their own note, named after them
(`characters/Mara/Mara.md`, so that a link to them, `[[Mara]]`, finds it), is who
they are and what they may do: their settings as groups of tick boxes (settings.py), then who they are
and their appearance, in words. `memory.md` is their own, the front page of what
they remember, with longer pages beside it in `memory/`. Their `looks/` folder
holds pictures of them: `Reference:` names the one that is them, and `LoRA:` a
LoRA trained on them (a model note), so that any picture of them looks like them.

A character is the same in every chat they are in: one config, one memory. A
chat note names who is present, and a line in it overrides the same setting of
everyone there, for that chat.

Visor reads their note when a chat needs it and writes it back with one box
ticked in each group, as it does a project's (projects.py). With no model of
their own ticked, they follow the default model in VISOR.md. What the owner
wrote under the headings is theirs, and is written back as it was.
"""

import os
import re

import board
import network
import notefiles
import retention
import schedule
import settings

# How a character's own note begins, after its title: how visor knows it in a folder renamed in the notes app.
INTRO = "One of visor's characters."
WHO, LOOKS = "## Who they are", "## Appearance"
# An older note's heading for the same section, read as it.
OLD_LOOKS = "## How they look"
WHO_HINT = "*(Say who they are here, in a sentence or a page: it is in front of the model every turn.)*"
LOOKS_HINT = ("*(Optional. Their appearance, and anything every picture of them should have, in the words a "
              "picture would be drawn from: anyone who draws or edits a picture of them, themselves included, is "
              "given this. Short phrases suit every kind of image model: `two heads, the second growing from the "
              "first one's neck, always scowling`.)*")


def split_looks(text):
    """A note's text before its appearance section, and the section: under `## Appearance`, or an older note's
    `## How they look`."""
    for heading in (LOOKS, OLD_LOOKS):
        before, found, after = text.partition("\n" + heading)
        if found:
            return before, after
    return text, ""


CHOICES = {
    "thinking allowed": ("yes", "no"),
    "quality": ("fast", "full"),
    "web": ("no", "yes"),
    "chan": ("none", "read", "all"),
    "safe search": ("default",) + tuple(board.SAFE_SEARCH),
}
NOTES = {
    "thinking allowed": {"yes": "their model thinks before they answer, as much as its own note says; unticked, they "
                                "answer straight away"},
    "quality": {"fast": "a picture in a few minutes", "full": "more steps: sharper, and several times slower"},
    "web": {"yes": "the internet, through the VPN and nothing else"},
    "chan": {"read": "read and search the forum", "all": "read, and post"},
    "safe search": dict(board.SAFE_SEARCH_SAYS, default="as `VISOR.md` says, for everyone"),
}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._'-]{0,40}")


LOOKS_FOLDER = "looks"
MEMORY, MEMORY_FOLDER = "memory.md", "memory"
# A new character's memory, before they have remembered anything: they read it every turn.
MEMORY_START = "# Memory\n\nNothing yet.\n"
PLAIN = ("pronouns", "speak", "reference", "lora", "boards", "tripcode", "browse") + tuple(network.LINES)


def note_path(home):
    """A character's own note, in their folder `home`: named after the folder. Renamed in the notes app, the
    folder keeps the note it had, which is found by how it begins (INTRO) and used as it is: renamed outside
    the notes app, it would lose the links to it. Where there is neither, where a new one goes."""
    name = os.path.basename(os.path.normpath(home))
    path = os.path.join(home, name + ".md")
    if os.path.isfile(path):
        return path
    try:
        names = [n for n in notefiles.names(home) if n != MEMORY]
    except OSError:
        return path
    for other in names:
        try:
            with open(os.path.join(home, other), encoding="utf-8", errors="replace") as f:
                top = f.read(4000).splitlines()[:5]
        except OSError:
            continue
        if top and top[0].startswith("# ") and any(line.startswith(INTRO) for line in top):
            return os.path.join(home, other)
    return path


def named(character, key):
    """What one of a character's lines names (`Reference:`, `LoRA:`), a link read as the name of what it
    points to (settings.named): the line itself is kept as the owner wrote it."""
    return settings.named(character.get(key) or "").strip()


def may_think(character):
    """Whether a model may think before it answers as this character; as nobody in particular (None), it may."""
    return character is None or character.get("thinking allowed") == "yes"


def blank(model=settings.DEFAULT_MODEL):
    """A new character's settings: on the default model, whatever that is, allowed to think, and nothing else."""
    return dict({key: choices[0] for key, choices in CHOICES.items()}, model=model, image="no", speak="no",
                reference="", lora="", boards="", tripcode="", browse="", pronouns="", lan="", loopback="", **{"board time": "no", retention.KEY: ""})


def render(name, character, models, default_model, image_models, problems=()):
    """A character's own note, whole. character holds the settings, and who and looks; default_model is VISOR.md's."""
    lines = [f"# {name}", "",
             f"{INTRO} To talk with them, name them in a chat note: `Chat: {name}`, or with "
             f"others, `Chat: {name}, Someone Else`. They are the same in every chat: this note, and their own "
             "memory beside it.", "",
             "Tick the box you want in a group, or tick or untick one on its own (on or off): visor clears the "
             "earlier tick in a group for you the next time it reads this note. A line in a chat note overrides "
             "the same setting of everyone in that chat.", "",
             f"To delete {name}, delete their folder, `characters/{name}/`: this note, their memory and their "
             "pictures go with it, and visor forgets them.", ""]
    if problems:
        lines += ["> [!warning] Visor could not read all of this, and kept what was set before"]
        lines += [f"> - {problem}" for problem in problems] + [""]
    lines += [f"Pronouns: {character.get('pronouns', '')}".rstrip(), "",
              f"`Pronouns:` are {name}'s, as you would write them (`she/her`, `they/them`): they are told theirs, and "
              "everyone else in a chat with them is told them too. Left empty, nobody is told any.", ""]
    lines += settings.model_group(character["model"], models, default_model) + [""]
    lines += [settings.toggle("Thinking allowed", may_think(character), NOTES["thinking allowed"]["yes"]), ""]
    lines += settings.group("Image", ["no"] + list(image_models), character["image"],
                            dict(image_models, no="may not draw")) + [""]
    for key in ("quality", "web", "safe search", "chan"):
        if key == "web":
            # On or off: one box; then what else their turns may reach, as lines.
            lines += [settings.toggle("Web", character.get(key) == "yes", NOTES[key]["yes"]), ""]
            for reach in network.LINES:
                lines += network.shown(reach, character.get(reach, ""))
        elif key == "quality":
            # Fast or full: one box, ticked for full.
            lines += [settings.toggle(settings.BOXED[key][0], character.get(key) == "full", NOTES[key]["full"]), ""]
        else:
            lines += settings.group(key.capitalize(), CHOICES[key], character.get(key, CHOICES[key][0]), NOTES[key]) + [""]
            if key == "chan":
                lines += [f"Tripcode: {character.get('tripcode', '')}".rstrip(), "",
                          "`Tripcode:` is the secret behind their handle on the forum: the forum shows a hash of it "
                          "beside each post, so their posts, on the board and in their chat runs, are recognisably "
                          "theirs. Write another, one word, and they post under a new handle from then on. Whoever "
                          "has it can post as them.", ""]
    lines += [f"Board time: {character.get('board time') or 'no'}", f"Boards: {character.get('boards', '')}".rstrip(),
              "", "`Board time:` sends them to the forum on their own, to read, search and post as `Chan` allows "
              "them (with `Chan: none`, they stay off it), and keeps what they did in their folder: "
              "`board-log.md`, `board.md` (their own notes), `threads/` and `finds/`. It says when, as a note's "
              "`Repeat:` does: `daily`, `monday, friday, 18:00`, `idle` (whenever the server has nothing else to "
              "do), or `no` (only in a chat that asks). `Boards:` names the boards they visit, `/mind/, /env/`; "
              "left empty, every board. `Web`, ticked, lets them search the web there too.", "",
              f"{retention.LINE}: {character.get(retention.KEY) or ''}".rstrip(), "",
              "How long the logs of their board visits are kept after the last one, in days: the live log in "
              "`logs/`, and the record of each visit on the server. Left empty, `VISOR.md`'s. Visor clears them "
              "nightly; what they did, in their folder, is theirs and never cleared.", ""]
    lines += [f"Browse: {character.get('browse', '')}".rstrip(), "",
              "`Browse:` names what of yours they may always read when they work on a note (`Character: "
              f"{name}`), besides what the note itself gives: sources from `## Browse` in `VISOR.md`, "
              "`Browse: canon, visor-logs`. What they learn from one is kept in their memory tagged with it, and "
              "shown to them only in runs that have it too.", ""]
    lines += [f"Speak: {character['speak']}", "",
              "`Speak:` is the voice their turns are read aloud in, from the list in `sample-speak.md`, "
              "such as `bf_emma`, or a voice of their own mixed from several, `(25 af_heart 75 am_david)`; "
              "`no` for text only.", "",
              f"Reference: {character.get('reference', '')}".rstrip(),
              f"LoRA: {character.get('lora', '')}".rstrip(), "",
              f"`Reference:` is the picture that is them, in their `{LOOKS_FOLDER}/` folder: what an "
              "edit model goes by to draw them as themselves, and what a character set starts from. `LoRA:` is a "
              "LoRA trained on them, by its note's name in `models/` (a `Train:` note makes one): with it, any "
              "picture of them looks like them. Either may be a name, `front.png`, a link, `[[front.png]]`, or an "
              "embed, `![[front.png]]`, which shows the picture here.", "",
              WHO, "", character.get("who") or WHO_HINT, "",
              LOOKS, "", character.get("looks") or LOOKS_HINT, ""]
    return "\n".join(lines)


def in_setting(character, note):
    """A character as the world of a chat has them. A setting's canon may hold a note named
    after them, written like their own: who they are there, then `## Appearance` if
    that differs too. The specific beats the general: the note is who they are in that
    world wherever it disagrees with their own, and its looks replace theirs."""
    if not note or not note.strip():
        return character
    place, looks = split_looks("\n" + note)
    return dict(character, place=place.strip(), looks=looks.strip() or character.get("looks", ""))


def read(text, standing, models, image_models):
    """What a character's note says: (the character, problems). The character is `standing` with
    whatever the note now sets; a setting the note no longer shows keeps its value. So does the model of
    a character shown on the default because visor does not have theirs: once it is back, they are on it again."""
    top, _, rest = text.partition("\n" + WHO)
    who, looks = split_looks(rest)
    character = dict(standing,
                     who="" if who.strip() == WHO_HINT else who.strip(),
                     looks="" if looks.strip() == LOOKS_HINT else looks.strip())
    choices = dict(CHOICES, model=(settings.DEFAULT_MODEL,) + tuple(models), image=("no",) + tuple(image_models))
    # What the note showed as set.
    stood = dict(standing, model=settings.own_model(standing.get("model"), models))
    problems = []
    entries = settings.scan(top, tuple(choices) + PLAIN + ("board time", retention.KEY))[0]
    # A setting shown as a box (Full quality) and also typed as a line: the line, when it is the change.
    typed = {e["key"]: e["value"].strip().lower() for e in entries if e["boxes"] is None and not e.get("toggle")}
    for entry in entries:
        key = entry["key"]
        if entry.get("toggle") and key in typed and typed[key] != standing.get(key):
            continue
        if key == "board time":
            # When they visit, as a note's Repeat line says it (schedule.py); an older note's group of boxes
            # (no, daily, idle) is read as its tick, and written back as the line.
            value = (entry["value"].strip() if entry["boxes"] is None else
                     settings.choose(entry["boxes"], standing.get(key), unticking=True)[0] or "no")
            problem = schedule.read(value)[2]
            if problem:
                problems.append(f"Under `Board time`, {problem} Kept: {standing.get(key)}.")
            else:
                character[key] = value or "no"
            continue
        if key == retention.KEY:
            value = entry["value"].strip()
            if retention.problem(value):
                problems.append(f"{retention.problem(value)}. Kept: {standing.get(key) or 'empty'}.")
            elif entry["boxes"] is None:
                character[key] = value
            continue
        if key in network.LINES:
            value = entry["value"].strip().strip("`").strip()
            problem = network.problem(key, value)
            if problem:
                problems.append(f"{problem} Kept: {standing.get(key) or 'none'}.")
            elif entry["boxes"] is None:
                character[key] = value
            continue
        if key in PLAIN:
            if entry["boxes"] is None:
                value = entry["value"].strip().strip("`").strip()
                # As written, links and all, so that writing the note back keeps them: read through named.
                character[key] = (value or "no") if key == "speak" else value
            continue
        if key == "model":
            value, problem = settings.choose_model(entry, standing.get(key), models)
        elif entry["boxes"] is None:
            value, problem = entry["value"].strip().lower(), None
        else:
            value, problem = settings.choose(entry["boxes"], stood.get(key), unticking=True)
        if problem:
            problems.append(f"Under `{key.capitalize()}`, {problem}. Kept: {stood.get(key)}.")
        elif (value or "").lower() not in choices[key]:
            problems.append(f"Under `{key.capitalize()}`, `{value}` is not one of {', '.join(choices[key])}. "
                            f"Kept: {stood.get(key)}.")
        elif value.lower() != stood.get(key):
            character[key] = value.lower()
    for key, on in settings.toggles(top, ("Web", "Thinking allowed")).items():
        # The box, unless the same setting is also typed as a line, `Web: yes`, and that is the change.
        if character.get(key) == standing.get(key):
            character[key] = "yes" if on else "no"
    return character, problems
