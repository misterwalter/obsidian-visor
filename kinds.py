#!/usr/bin/env python3
"""What each kind of note reads: its lines, what each stands at when left out, and
when a line counts at all. One table, so that the parser, the samples and the tidying
of a note can never disagree about it.

When visor takes a note it tidies the top of it in place (tidy):

- a line the note's kind does not read is marked `UNUSED Project: game` when it says
  something, and taken out when it is empty or a group with nothing ticked, since
  then nothing is lost. The parser passes over UNUSED lines (settings.py); taking the
  prefix off makes a line count again. Visor never takes it off itself;
- a second line for the same setting is marked too: only the first one counts;
- a line the kind reads and the note leaves out is added, with what it stands at
  when left out. Where that comes from elsewhere (a project's or a character's
  own note, the model's own size) the line is added empty, which means just that.
  Every line that means something for the kind is added, every time, so that the
  owner, who sees only the notes, always sees every setting there is;
- a line that chooses a model (`Model:`, `Edit model:`, `LoRA:`, `Decoder:`, `Upscaler:`) is a group of boxes, one for each model of its
  kind that visor has, each a link to the model's note, the one the note names ticked. A line that names a
  model visor does not know is left as written, so that it can be told. With none ticked, the line stands at
  what it stands at when left out: the default of its kind. On an Image, Edit, Video or Character set note several
  may be ticked, and each makes what the note asks for (Line.several, dispatcher/several_models.py);
- a list (a Character set's `Variations:`) is a line with a box under it for each item, every
  ticked one counting. It is added with its own items, all ticked, below the other lines, and
  added again in place of one that lists nothing at all.

Lines that make a note what it is (`Project:` on a Plan, `Chat:`, `Image:`), and visor's own
`Last run:`, are never added and never removed. Each line says all of this of itself, in
one table (LINES): what it is added as, when it counts, and whether it is shown as a box.
"""

import collections
import re

import retention
import settings

ROUNDS = ("analysis", "plan", "build", "write", "agent", "chat", "game", "opera")
MEDIA_ROUNDS = ("transcribe", "speak", "image", "skeleton", "edit", "character set", "train", "scene image",
                "motion", "video")


class Line(collections.namedtuple("Line", "name default when given box models several", defaults=(None, False))):
    """One line a kind reads, and all there is to know of it:
    - name, as written in a note;
    - default, what it is added as when the note leaves it out ("" for an empty line); for a list,
      a tuple of its items, each added as a ticked box;
    - when, given what visor knows of the note, whether it counts for it (None: always);
    - given: written by the owner or by visor, never added: the line that makes a note what it
      is (`Chat:`, `Project:` on a Plan), or visor's own record (`Last run:`);
    - box: shown as one box, ticked or not, once it says which (`- [x] Web`, `- [ ] Full quality`);
    - models: the kind of model it chooses (models.KINDS: language, image, edit, video, lora, decoder, upscaler), shown as a
      group of boxes, a link to each of that kind's notes (tidy);
    - several: whether more than one of those may be ticked: each model then does the whole job in turn, every LoRA goes
      into the one picture, and each upscaler makes a copy of its own."""

    @property
    def key(self):
        return self.name.lower()


def line(name, default="", when=None, given=False, box=False, models=None, several=False):
    return Line(name, default, when, given, box, models, several)


def is_list(l):
    return isinstance(l.default, tuple)


# What a character set asks for when the note does not say: the same person, seen otherwise. Its note's
# `Variations:` is filled in with these, and the owner unticks, adds and words them as they like.
VARIATIONS = (
    "seen from the front, a calm expression, soft even light, a plain light background",
    "seen from the left side, in profile, a plain background",
    "seen from the right side at three quarters, smiling, daylight",
    "seen from slightly above, looking up, a neutral expression",
    "a close-up of the face and shoulders, laughing, warm light",
    "standing, the whole body in view, relaxed, outdoors in daylight",
    "sitting on a chair, the whole body in view, indoors, evening light",
    "in different clothes, plain and everyday, a plain background",
    "seen from behind at three quarters, looking back over the shoulder",
    "a serious expression, hard light from one side, a dark background",
    "walking, caught mid-step, a street behind",
    "in a coat and scarf, outdoors on a grey day",
)


# A note naming a project visor does not know (yet): which of a repository's lines and a folder's it reads
# cannot be told, so tidy neither adds them nor marks them.
UNKNOWN = "unknown"
# A note naming no project (an `Agent:` errand in a folder of its own): neither a repository's lines nor a folder's count.
NO_PROJECT = "none"


def repository(ctx):
    """A line for repositories: it counts unless the project is known to be a folder, or there is none."""
    return ctx.get("folder") not in (True, UNKNOWN, NO_PROJECT)


def folder(ctx):
    """A line for folder projects: it counts unless the project is known to be a repository, or there is none."""
    return ctx.get("folder") not in (False, UNKNOWN, NO_PROJECT)


def no_project(ctx):
    """A line for an errand with no project, in a folder of its own."""
    return ctx.get("folder") == NO_PROJECT


def agent(round_, *more):
    """A round run by an agent: the round's own line, then what it reads. Only an errand (`Agent:`) may leave
    out `Project:`, so for it alone the line is added, empty."""
    return [line(round_.capitalize(), given=True), line("Project", given=round_ != "agent"),
            line("Model", models="language"), line("Character"),
            WEB, line("LAN"), line("Loopback"), line("Chan"), line("Chan as"),
            line("Browse"), line("Tools"), line("Must show")] + list(more)


BRANCH = line("Branch", when=repository)
CANON_ONLY = line("Canon only", "yes", when=folder, box=True)
WEB = line("Web", box=True)
QUALITY = line("Quality", "fast", box=True)
# The note's prompt as VISOR.md's Prompt writer rewrites it for the prompt guide of the model that draws it.
REWRITE = line("Rewrite prompt", "no", box=True)

LINES = {
    "analysis": agent("analysis", BRANCH, CANON_ONLY),
    "plan": agent("plan", BRANCH, CANON_ONLY),
    "build": agent("build", line("Branch"), line("Tries", "2"), line("Self-directed", "no", box=True)),
    "write": agent("write", line("Canon only", "yes", box=True)),
    # An errand's folder of its own, kept from one of its runs to the next (Persistent Workspace).
    "agent": agent("agent", BRANCH, CANON_ONLY, line("Persistent Workspace", "no", when=no_project, box=True)),
    "chat": [line("Chat", given=True), line("Project"), line("Minds", "one narrator", box=True), line("Turns", "6"),
             line("Scene"), line("Model", models="language"), line("Image"), line("Quality", box=True), line("Speak"),
             WEB, line("LAN"), line("Loopback"), line("Chan")],
    "game": [line("Game", given=True), line("Project"), CANON_ONLY, line("Characters"),
             line("Model", models="language"),
             line("Length", "50"), line("Suggestions", "3"), line("Pictures", "0"), line("Image model", models="image"),
             line("Voice", "no"), line("On repeat")],
    "opera": [line("Opera", given=True), line("Characters"), line("You"), line("Start", "1901"), line("Ends"),
              line("Communication", "Set")],
    "new project": [line("New project", given=True), line("GitHub", "no", box=True),
                    line("Model", models="language"), line("Tests")],
    "new character": [line("New character", given=True), line("Model", models="language"),
                      line("Thinking allowed", "yes", box=True), line("Image"), QUALITY, line("Speak"), WEB, line("LAN"), line("Loopback"), line("Chan"), line("LoRA")],
    "image": [line("Image", given=True), line("Model", models="image", several=True),
              line("LoRA", models="lora", several=True), line("Decoder", models="decoder"),
              QUALITY, REWRITE, line("Size"), line("Count", "1"),
              line("Seed"), line("Steps"), line("Negative"), line("Pose"), line("Pose from"),
              line("Pose parts", "body"), line("Pose strength", "0.8"), line("Fix", box=True), line("Finish", "no", box=True),
              line("Redecode", "no", box=True), line("Upscale", "no", box=True),
              line("Upscaler", models="upscaler", several=True), line("Characters")],
    "edit": [line("Edit", given=True), line("Negative"), line("Model", models="edit", several=True), line("Count", "1"),
             line("Seed"), QUALITY, REWRITE, line("Size", "full"), line("Redraw", "100%"), line("Characters")],
    "character set": [line("Character set", given=True), line("Negative"), line("Model", models="edit", several=True),
                      line("Count", "8"), line("Source count", "1"), line("Size", "full"), line("Seed"), QUALITY,
                      line("Variations", VARIATIONS)],
    "train": [line("Train", given=True), line("Model", models="image"), line("Steps", "600"), line("Rank", "16"),
              line("Size")],
    "scene image": [line("Scene image", given=True), line("Negative"), line("Model", models="image"),
                    line("Edit model", models="edit"), line("LoRA", models="lora", several=True),
                    line("Rounds", "3"), line("Count", "4"), line("Seed"), QUALITY,
                    line("Characters")],
    "video": [line("Video", given=True), line("From"), line("Model", models="video", several=True), REWRITE,
              line("Seconds", "2"), line("Size"), line("Count", "1"), line("Seed"), line("Steps"), line("Negative")],
    "motion": [line("Motion", given=True), line("Frames per second", "8"), line("Pose parts", "body")],
    "skeleton": [line("Skeleton", given=True), line("Pose parts", "body")],
    "speak": [line("Speak", given=True), line("Voice", "af_heart"), line("Speed", "1.0"), line("Language")],
    "transcribe": [line("Transcribe", given=True), line("Language")],
}
# Every kind of note can repeat (dispatch.py, schedule.py): on a schedule, or whenever visor is idle. `On repeat:` is
# what a repeat run is told besides the note: an agent's task, a chat's turn for the owner, a game's
# narrator, a picture's prompt, an edit's instruction. The kinds that are told it always have the
# line, empty until the owner fills it in, whether the note repeats yet or not; the other kinds have
# nothing to be told, so there it is marked UNUSED. `Last run:` is visor's, written when a repeat
# run starts, and never added.
TOLD_ON_REPEAT = ("analysis", "plan", "build", "write", "agent", "chat", "game", "image", "edit", "scene image", "video")
# Every kind of note that writes a log says how long it is kept (retention.py); left empty, the project's
# setting or VISOR.md's. A New project note writes none.
for _kind, _lines in LINES.items():
    if _kind != "new project":
        _lines.append(line(retention.LINE))
# An Opera note is not run again: it becomes its game's page, in opera/.
for _kind, _lines in LINES.items():
    if _kind == "opera":
        continue
    _lines.append(line("Repeat", "no"))
    if _kind in TOLD_ON_REPEAT and not any(l.key == "on repeat" for l in _lines):
        _lines.append(line("On repeat"))
    _lines.append(line("Last run", given=True))
    # A list goes below the short lines, which would be lost under it.
    _lines.sort(key=is_list)
# Lines a note may hold anywhere in the owner's text: written below it, they are moved up into its
# top, where settings are read (tidy).
STRAYS = ("repeat", "on repeat")
# Settings no kind of note reads any more, still known for what they are in an older one: marked UNUSED there, or taken
# out when empty, as another kind's are. How much a model thinks is set in its own note.
RETIRED = ("thinking",)
# Every setting a note may have that is not a round. The rounds are header words too.
KEYS = tuple(dict.fromkeys(l.key for lines in LINES.values() for l in lines
                           if l.key not in ROUNDS + MEDIA_ROUNDS)) + RETIRED
# The lines read as lists: every ticked box under them, not the one choice of a group (dispatcher/notes.py).
LISTS = tuple(dict.fromkeys(l.key for lines in LINES.values() for l in lines if is_list(l)))
WORDS = KEYS + ROUNDS + MEDIA_ROUNDS


# The lines some kind of note may have several models ticked under.
SEVERAL = tuple(dict.fromkeys(l.key for lines in LINES.values() for l in lines if l.several))


def takes_several(kind, key="model"):
    """Whether a kind of note may have several models ticked under this line."""
    return any(l.several for l in LINES.get(kind, ()) if l.key == key)


def names_listed(value):
    """The models a typed line lists, `pony, [[aom3]]`: their names, each once."""
    return list(dict.fromkeys(n for n in (part.strip() for part in settings.named(value or "").split(",")) if n))


def lines(kind, ctx=None):
    """The lines a kind of note reads, for a note visor knows ctx of: {"folder": bool}."""
    ctx = ctx or {}
    return [l for l in LINES[kind] if l.when is None or l.when(ctx)]


def kind_of(header):
    """What kind of note a parsed header is (dispatch.parse_header)."""
    if header.get("new project") is not None:
        return "new project"
    if header.get("new character") is not None:
        return "new character"
    return header.get("round") or "plan"


STRAY = re.compile(r"^[ \t]*(repeat|on[ \t]+repeat)[ \t]*:[ \t]*(.*?)[ \t]*$", re.IGNORECASE)


def lift(text, keys=STRAYS):
    """The note with a `Repeat:` or `On repeat:` line written below the owner's text moved up into
    its top, where settings are read. Left below, it would not count, and the top would say `no`.
    A line at the top that says something already wins, and the one below stays where it is. Only
    the owner's text is looked in: it ends where visor's first section, or a game's first turn,
    begins."""
    entries, end = settings.scan(text, WORDS, top_only=True)
    rows = text.split("\n")
    stop = next((i for i in range(end, len(rows)) if rows[i].startswith("%%turn ")
                 or (rows[i] == "---" and i + 2 < len(rows) and rows[i + 2].startswith("## "))), len(rows))
    top = {entry["key"]: entry for entry in entries}
    moved = {}
    for i in range(end, stop):
        found = STRAY.match(rows[i])
        if not found:
            continue
        key = re.sub(r"\s+", " ", found.group(1).lower())
        here = top.get(key)
        if key in keys and key not in moved and found.group(2) and (
                here is None or (here["boxes"] is None and here["value"].strip().lower() in ("", "no"))):
            moved[key] = (i, found.group(2))
    if not moved:
        return text
    name = {"repeat": "Repeat", "on repeat": "On repeat"}
    after = max((e["last"] for e in entries), default=-1)
    out = [] if after >= 0 else [f"{name[k]}: {v}" for k, (_, v) in moved.items()] + [""]
    for i, row in enumerate(rows):
        if any(i == at for at, _ in moved.values()):
            continue
        replaced = next((k for k, entry in top.items() if k in moved and entry["first"] == i), None)
        out.append(f"{name[replaced]}: {moved[replaced][1]}" if replaced else row)
        if i == after:
            out += [f"{name[k]}: {v}" for k, (_, v) in moved.items() if k not in top]
    return "\n".join(out)


def set_line(text, name, value):
    """The note with one of visor's own lines at its top (`Last run:`) set: in place, or added under
    the last setting there."""
    entries, _ = settings.scan(text, WORDS, top_only=True)
    rows = text.split("\n")
    here = next((e for e in entries if e["key"] == name.lower()), None)
    if here:
        rows[here["first"]] = f"{name}: {value}"
    else:
        after = max((e["last"] for e in entries), default=-1)
        rows.insert(after + 1, f"{name}: {value}")
    return spaced("\n".join(rows))


def says_something(entry):
    """Whether a line at a note's top says anything: text after its colon, a box of its group
    ticked, or, a box on its own, ticked. One that says nothing is blank."""
    if entry.get("toggle"):
        return entry["on"]
    if entry["boxes"] is not None:
        return any(on for on, _ in entry["boxes"])
    return bool(entry["value"].strip())


def spaced(text):
    """The note with a blank line between a box at its top and a line written straight under it,
    which the notes app would otherwise show as part of the box's own item; and one blank line at
    most between the top's lines, where one taken out left two."""
    entries, _ = settings.scan(text, WORDS, top_only=True, unused=True)
    if not entries:
        return text
    stop = max(e["last"] for e in entries) + 1
    rows, out = text.split("\n"), []
    for i, row in enumerate(rows):
        if i <= stop and out and not row.strip() and not out[-1].strip():
            continue
        if i <= stop and out and settings.BOX.match(out[-1]) and row.strip() and not settings.BOX.match(row):
            out.append("")
        out.append(row)
    return "\n".join(out)


LIST_HEAD = re.compile(r"^\s*([A-Za-z][A-Za-z ]*?)\s*:\s*$")
PLAIN_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d+[.)])\s+(?!\[[ xX]\]\s)(\S.*?)\s*$")


def boxed_lists(text):
    """The note with a list line's items (`Variations:`) that have no box, `- on a boat` or `1. on a boat`, as the
    notes app makes them when an item is typed or pasted, written as ticked boxes: otherwise the list would end at
    the first of them, and the items below it would not be read. Only the lines straight under the list's own."""
    rows, inside = text.split("\n"), False
    for i, row in enumerate(rows):
        head = LIST_HEAD.match(row)
        if head and re.sub(r"\s+", " ", head.group(1).lower()) in LISTS:
            inside = True
            continue
        if not inside:
            continue
        if settings.BOX.match(row):
            continue
        plain = PLAIN_ITEM.match(row)
        if plain:
            rows[i] = f"{plain.group(1)}- [x] {plain.group(2)}"
            continue
        inside = False
    return "\n".join(rows)


def model_group(l, options, written="", default=""):
    """The rows of a line that chooses a model, as a group of boxes, one for each model of its kind, each a link to the
    model's note, the one the line names ticked (or, when it names none, the default). options: {name: link}. None
    when visor knows no model of that kind, or the line names one it does not know (left as written, so that it can
    be told so). A line that takes several may list them, `pony, aom3`: each is ticked."""
    if not options:
        return None
    names = {name.lower(): name for name in options}
    named = settings.named(written or "").strip().lower()
    listed = [n.lower() for n in names_listed(named)] if l.several and named not in names else [named] if named else []
    if any(name not in names for name in listed):
        return None
    chosen = listed or [settings.named(default or "").strip().lower()]
    return [f"{l.name}:"] + [f"- [{'x' if name.lower() in chosen else ' '}] {options[name]}" for name in sorted(options)]


def tidy(text, kind, ctx=None):
    """The note with its top tidied for its kind: see the module's description. Only the
    lines at the top of the note are touched, and nothing below them, but for a `Repeat:` or
    `On repeat:` line written below the owner's text, which is moved up (lift)."""
    wanted = {l.key: l for l in lines(kind, ctx)}
    # Lines a kind reads whose names are not fixed (`also`), and lines it may read once its project is known
    # (UNKNOWN): kept as they are, never marked, never added.
    also = {name.lower() for name in (ctx or {}).get("also", ())}
    if (ctx or {}).get("folder") == UNKNOWN:
        also |= {l.key for l in LINES[kind] if l.when is not None}
    text = lift(text, tuple(k for k in STRAYS if k in wanted))
    if any(is_list(l) for l in wanted.values()):
        text = boxed_lists(text)
    entries, _ = settings.scan(text, WORDS, top_only=True, unused=True)
    rows = text.split("\n")
    drop, mark, seen = set(), set(), set()
    # The models visor has, each kind as {name: link to its note} (the caller knows), and the model a line left out
    # stands at: a line that chooses one is written as a group of boxes, the default's ticked.
    choices = (ctx or {}).get("models") or {}
    defaults = {key: value for key, value in (ctx or {}).items() if key in wanted and value}
    becomes = {}
    for entry in entries:
        if entry["unused"]:
            continue
        key = entry["key"]
        if key in also:
            continue
        if key in wanted and key not in seen:
            if is_list(wanted[key]) and not entry["boxes"] and not entry["value"].strip():
                # A list that lists nothing: written again with its own items.
                drop.update(range(entry["first"], entry["last"] + 1))
                continue
            if wanted[key].models and not entry["boxes"] and not entry.get("toggle"):
                grouped = model_group(wanted[key], choices.get(wanted[key].models), entry["value"], defaults.get(key, ""))
                if grouped:
                    becomes[entry["first"]] = grouped
            seen.add(key)
            continue
        if says_something(entry):
            mark.add(entry["first"])
        else:
            drop.update(range(entry["first"], entry["last"] + 1))
    kept = [e for e in entries if e["first"] not in drop]
    last = max((e["last"] for e in kept), default=-1)
    # A line left out goes under the last line, but above a list the owner wrote there, which would hide it.
    short = max((e["last"] for e in kept if e["key"] not in LISTS), default=last)
    missing = {at: [] for at in (short, last)}
    for l in wanted.values():
        if not l.given and l.key not in seen:
            grouped = model_group(l, choices.get(l.models), "", defaults.get(l.key, "")) if l.models else None
            if grouped:
                missing[short].append("\n".join(grouped))
                continue
            missing[last if is_list(l) else short].append(
                "\n".join([f"{l.name}:"] + [f"- [x] {item}" for item in l.default]) if is_list(l) else
                f"{l.name}: {defaults.get(l.key, l.default)}".rstrip())
    toggled = {e["first"]: e for e in entries if e.get("toggle")}
    out = []
    for i, row in enumerate(rows):
        if i in drop:
            continue
        if i in mark and i in toggled:
            # A box is marked as the line it stands for: `UNUSED Web: yes`, `UNUSED Quality: full`.
            name = (toggled[i]["key"].capitalize() if toggled[i].get("boxed") else
                    settings.option(settings.BOX.match(row).group(2)))
            out.append(f"{settings.UNUSED}{name}: {toggled[i]['value']}")
        elif i in becomes:
            out.extend(becomes[i])
            if i + 1 < len(rows) and settings.BOX.match(rows[i + 1]):
                out.append("")  # a box straight under a group would be read as one of its boxes
        else:
            out.append(re.sub(r"^(\s*)", r"\1" + settings.UNUSED, row, count=1) if i in mark else row)
        if i in missing:
            added = missing.pop(i)
            out += added
            if added and settings.BOX.match(added[-1].split("\n")[-1]) and i + 1 < len(rows) \
                    and settings.BOX.match(rows[i + 1]):
                out.append("")
    missing = [row for at in missing.values() for row in at]
    if missing:
        # A note with no settings at all yet: they go at the top.
        out = missing + ([""] if out and out[0].strip() else []) + out
    return spaced(as_boxes("\n".join(out), wanted))


# A line shown as a box (Line.box) is written as one when it says which: a typed `Web: yes` becomes
# `- [x] Web`, and a setting of two other values (settings.REFRAMED) its box too, a typed
# `Quality: full` becoming `- [x] Full quality`. Left empty (`Web:`), the line stays: it means the
# project's own. An older note's group of boxes for one becomes its box.
YES_WORDS, NO_WORDS = ("yes", "on", "true"), ("no", "off", "false")


def as_boxes(text, wanted):
    """The note with each on/off line at its top written as a box: one that says yes or no, or one of
    the two values of a setting shown as a box (settings.BOXED). A group of boxes for such a setting,
    as an older note has it, becomes its box, or its line left empty when nothing in it is ticked."""
    entries, _ = settings.scan(text, WORDS, top_only=True)
    rows = text.split("\n")
    for entry in reversed(entries):
        key = entry["key"]
        if key not in wanted or entry.get("toggle") or not wanted[key].box:
            continue
        if entry["boxes"] is None:
            value = entry["value"].strip().lower()
        else:
            ticked = [choice.lower() for on, choice in entry["boxes"] if on]
            if len(ticked) > 1:
                continue  # two ticked: the dispatcher settles it, or says so
            value = ticked[0] if ticked else ""
        if key not in settings.BOXED:
            on = value in YES_WORDS if value in YES_WORDS + NO_WORDS else None
            name = wanted[key].name
        else:
            name, ticked_value, unticked_value = settings.BOXED[key]
            on = (True if value == ticked_value or value in YES_WORDS else
                  False if value == unticked_value or value in NO_WORDS else None)
        if on is None:
            if entry["boxes"] is None:
                continue  # empty, or a value of its own: the line stays
            box = f"{wanted[key].name}:"  # a group with nothing ticked: as if left out
        else:
            box = settings.toggle(name, on)
        # Straight under another box, it would be read as one of that box's group: a blank line between.
        above = rows[entry["first"] - 1] if entry["first"] else ""
        rows[entry["first"]:entry["last"] + 1] = ([""] if settings.BOX.match(above) else []) + [box]
    return "\n".join(rows)
