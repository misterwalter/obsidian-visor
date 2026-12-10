#!/usr/bin/env python3
"""Tools: programs for agents to use, each a note in the notes' tools folder. The note is the tool: it says
where the program comes from, and holds the scripts that check, test and use it, each in a section named
after when visor runs it. No repository carries anything for visor.

    ## About                            the owner's own words, first, kept exactly as written
    ## Settings                         visor's to write back (the lines below), with `On this server`
    Repo: owner/name   Branch: main     a GitHub repository, fetched and followed (optional)
    Flatpak: app = org.example.App      flatpak apps it runs, each a command through the app door
    Apt: some-package                   Ubuntu packages its programs need, unpacked, never installed
    Display: yes                        a screen for its apps to draw on, the server's Xvfb
    Carry: .cache                       kept from the version before, for setup to start from
    Network: no                         what its setup may reach: no, vpn or direct
    - [x] Fetch  - [ ] Update  - [ ] Delete
    ## Guide                            the standing guide, for the agent's system prompt
    ## Rules                            a project's rules when it has no AGENTS.md of its own
    ## Starter                          ### a file name, then a code block: a file to copy
    ## Setup                            a code block, run once a version, the tool's folder writable
    ## Self-test                        run once a version, read-only: a version that fails is never used
    ## Prepare                          run on the round's files before the agent starts
    ## Check (*.json)                   as the agent saves a file the pattern covers; once for the whole
                                        workspace when the script does not use {file}
    ## Tests                            the round's tests, when its project has no `Tests:` of its own
    ## Final (*.json)                   after the round, ### a step each (`(shown as written)`: its words
                                        go in the reply as they are)
    ## Commands                         ### a name, then a code block: a command for the agent
    ## Files                            ### a path, then a code block: a file the scripts use

Visor fetches what the settings name (the repository with the server's own GitHub access, into a mirror of
its own; the apps from Flathub; the packages from Ubuntu's archive, as `Network:` allows), writes the
note's files beside them into a new version folder under `agent_tools` (visor.conf), with what it read of
the note as its manifest, `.visor/tool.json` (MANIFEST), runs the setup and the self-test, each in a wall of
its own (tool_wall.sh), and only then makes it the version runs get: `<agent_tools>/<name>/current`. A
tool's folder is `/opt/tools/<name>` in every wall, so its scripts can name it. It follows its branch, and
its apps' updates, whenever visor looks for its own updates; a changed script or setting installs it
again; a changed guide or rule is read again, with nothing installed.

A hook's code block is bash, with `{tool}`, `{job}`, `{file}`, `{dir}`, `{name}` and `{task}` filled in
(never `${...}`, which is bash's own). A command or file keeps its block whole; one whose block names its
language (bash, sh, python) and starts with no `#!` is given one.

A note's `Tools:` line, or its project's, gives a round the tools it names (see "A run with tools" below).

`python3 tools.py install SPEC` is the install itself, run by the dispatcher in the background
(dispatcher/tool_notes.py): it writes how far it got to `stage`, and what came of it to `result.json`,
in the job's folder.
"""

import fcntl
import fnmatch
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

import notefiles
import settings
from autoshow import MEDIA, contents

HERE = os.path.dirname(os.path.realpath(__file__))
# In a tool's installed folder, visor's own: what it read of the note, and the files it wrote from it.
VISOR_DIR = ".visor"
MANIFEST = f"{VISOR_DIR}/tool.json"
COMMANDS_DIR = f"{VISOR_DIR}/commands"
ABOUT = "## About"
SETTINGS = "## Settings"
ABOUT_HINT = "*(What this tool is for, in your own words: visor keeps this as you write it.)*"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,40}")
REPO = re.compile(r"[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)?")
BRANCH = re.compile(r"(?!-)(?!.*\.\.)[A-Za-z0-9._/-]{1,100}")
APP_ID = re.compile(r"[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+){2,}")
COMMAND = re.compile(r"[a-z0-9][a-z0-9_.-]*")
NETWORKS = {"no": "nothing: no network at all",
            "vpn": "the internet, through the server's VPN tunnel",
            "direct": "the internet, from the server's own address"}
YES = ("yes", "true", "on")
# The note's lines, in the order visor writes them, each with its value when left out.
LINES = (("Repo", ""), ("Branch", "main"), ("Flatpak", ""), ("Apt", ""), ("Display", "no"), ("Carry", ""),
         ("Network", "no"))
SWITCHES = {"fetch": "visor installs it when it is next idle, and keeps it up to date",
            "update": "look for a new version now, not at visor's next look for updates; then this clears",
            "delete": "visor deletes it from this server when it is next idle, and keeps this note"}
WORDS = tuple(n.lower() for n, _ in LINES) + tuple(SWITCHES) + ("on this server",)
# The note's sections, by what visor does with each (their headings, in lower case).
HOOKS = ("setup", "self-test", "prepare", "tests")
SECTIONS = ("about", "settings", "guide", "rules", "starter", "commands", "files") + HOOKS
# A Final step whose ### heading says this has its words put in the reply as they are, not as a check's result.
AS_WRITTEN = "shown as written"
SHEBANGS = {"bash": "#!/usr/bin/env bash", "sh": "#!/bin/sh", "python": "#!/usr/bin/env python3",
            "python3": "#!/usr/bin/env python3"}
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# The placeholders a hook's command has filled in: `{file}`, but never bash's own `${file}`.
PLACEHOLDER = re.compile(r"(?<!\$)\{(tool|job|file|dir|name|task)\}")
# Where the scratch folder of a tool's setup and self-test is, inside its wall (tool_wall.sh); the tool's own folder
# is at mount(name), there and in the agent's wall alike.
JOB_INSIDE = "/job"
# How long a tool's setup and its self-test may take, in seconds.
SETUP_LIMIT, TEST_LIMIT = 2 * 3600, 30 * 60
# How fast this server reads a prompt, in tokens a second, slowest and fastest: what a guide costs.
READING = (30, 50)
# The longest a tool's own output is kept for its note, in lines.
TAIL = 25
DOOR_TAIL = 15   # lines of the app door's log a failed install's note shows: the apps it ran, and how each ended
# In a tool's installed folder, visor's own: the Ubuntu packages its note's `Apt:` names, unpacked.
APT_DIR = ".visor-apt"
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]+")

GUIDE = """**A tool, `{name}`.** A program for agents to use, and the scripts that check, test and use it. Its \
name is this note's file name: in a wall, its folder is `/opt/tools/{name}`. `## About` is yours, and so is \
every section after `## Settings`, kept exactly as you write them. Visor writes back `## Settings` alone: \
change a value after its colon, and a minute after you stop editing, visor writes it back in this form. \
`On this server` is visor's, what it found here, and so is what follows it.

| Line | Meaning | If left out |
|---|---|---|
| `Repo:` | A GitHub repository with the program: `owner/name`, or `name` alone for one of `github_owner`'s. \
Fetched with the server's own GitHub access, the key it pushes run results with. | none |
| `Branch:` | The branch visor installs, and follows. | main |
| `Flatpak:` | Flatpak apps it runs, each a command in a run: `godot = org.godotengine.Godot`, several with \
commas. Run by flatpak in their own sandbox, through a door; one missing is installed from Flathub when \
`Network:` allows, and each is kept up to date. | none |
| `Apt:` | Ubuntu packages its programs need, by name: fetched and unpacked into its folder, never installed. | none |
| `Display:` | `yes`: its apps get a screen to draw on, the server's Xvfb. | no |
| `Carry:` | Paths kept from the version before, for its setup to start from: a cache, say. | none |
| `Network:` | What its setup may reach: `no`; `vpn`, the internet through the VPN tunnel; or `direct`, from \
the server's own address. Installing a missing app, or packages, needs one. What a run may reach is still its \
own note's to say. | no |
| `Fetch`, a box | Ticked: visor installs it when it is next idle, and keeps it up to date from then on. | Unticked |
| `Update`, a box | Ticked: look for a new version now. Then it clears. | Unticked |
| `Delete`, a box | Ticked: visor deletes it from this server when it is next idle, then unticks it and \
`Fetch`. The note stays: tick `Fetch` to install it again. | Unticked |

**Sections**, each yours, read by their headings. A hook's code block is bash, with `{{tool}}`, `{{job}}`, \
`{{file}}`, `{{dir}}`, `{{name}}` and `{{task}}` filled in.

- `## Guide`: what the agent is told, in its system prompt. `## Rules`: a project's rules, when it has \
no `AGENTS.md` of its own. Changing either is read again at the next round, with nothing installed.
- `## Starter`: `### a-file.json`, then its code block: a small file that works, for the agent to copy.
- `## Setup`: run once a version, with the tool's folder writable. `## Self-test`: run once a version, \
read-only; a version that fails it is never used, and the one before stays.
- `## Prepare`: run on the round's files before the agent starts. `## Tests`: the round's tests, before \
and after, when its project has no `Tests:` of its own.
- `## Check (*.json)`: run as the agent saves a file the pattern covers, and the agent is told what it \
found when that changes. Without `{{file}}`, it checks the whole workspace once.
- `## Final (*.json)`: after the round, for each file the round made that the pattern covers: `### a \
step` each, in order, up to one that fails. `### Its script (shown as written)` puts what it printed in the \
reply as it is.
- `## Commands`: `### a-name`, then its code block: a command for the agent. Its first comment line says \
what it does. `## Files`: `### a/path`, then its code block: a file the scripts use.

**Installing.** Visor fetches what the settings name, writes the note's files beside them, runs the setup \
and the self-test, each in a wall of its own, and only a version that passes is the one runs get."""


# ── The note ──────────────────────────────────────────────────────────────────

def blank():
    return dict({name.lower(): default for name, default in LINES}, fetch="no", update="no", delete="no",
                about="", parts=blank_parts(), rest="")


def blank_parts():
    """What a note's own sections hold, as visor reads them (sections_of)."""
    return {"guide": "", "rules": "", "starter": [], "setup": "", "self-test": "", "prepare": "", "tests": "",
            "check": None, "final": None, "commands": [], "files": []}


def _split(text):
    """A note's top-level sections, by their `## ` headings outside code blocks: [(heading or None, raw text)],
    the raw text with its heading line, so that the note can be put back together as it was."""
    found, heading, lines, fence = [], None, [], None
    for line in text.split("\n"):
        mark = FENCE.match(line)
        if fence:
            if mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence) and not mark.group(2).strip():
                fence = None
        elif mark:
            fence = mark.group(1)
        elif line.startswith("## "):
            found.append((heading, "\n".join(lines)))
            heading, lines = line[3:].strip(), []
        lines.append(line)
    found.append((heading, "\n".join(lines)))
    return found


def _blocks(text):
    """Each code block in a section, in order: [(the `### ` heading above it, or None; its language; its code)]."""
    found, heading, fence, language, code = [], None, None, "", []
    for line in text.split("\n"):
        mark = FENCE.match(line)
        if fence:
            if mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence) and not mark.group(2).strip():
                found.append((heading, language, "\n".join(code)))
                fence, code = None, []
            else:
                code.append(line)
        elif mark:
            fence, language, code = mark.group(1), (mark.group(2).strip().split() or [""])[0].lower(), []
        elif line.startswith("### "):
            heading = line[4:].strip()
    return found


def _body(raw):
    """A section's text, without its heading line."""
    return raw.split("\n", 1)[1] if "\n" in raw else ""


def _kind(heading):
    """What a section is, by its heading: ("check", pattern), ("final", pattern), (one of SECTIONS, None), or
    (None, None) for a section visor does not read."""
    plain = re.sub(r"\s+", " ", (heading or "").strip().lower())
    found = re.fullmatch(r"(check|final)\s*\((.+)\)", plain)
    if found:
        pattern = re.fullmatch(r"(?i)(check|final)\s*\((.+)\)", re.sub(r"\s+", " ", heading.strip())).group(2).strip()
        return found.group(1), pattern
    plain = {"self test": "self-test", "selftest": "self-test", "test": "tests"}.get(plain, plain)
    return (plain, None) if plain in SECTIONS else (None, None)


def sections_of(sections):
    """What a note's own sections hold, read from _split's sections: (parts, problems). parts as blank_parts:
    guide and rules as text; starter, commands and files as [(name, language, code)]; each hook's code; check as
    {"files", "run"}; final as a list of steps {"files", "run", "show"}."""
    parts, problems = blank_parts(), []
    for heading, raw in sections:
        kind, pattern = _kind(heading)
        body = _body(raw)
        if kind in ("guide", "rules"):
            parts[kind] = body.strip()
        elif kind in HOOKS or kind == "check":
            code = "\n\n".join(code for _, _, code in _blocks(body) if code.strip())
            if not code.strip():
                problems.append(f"`## {heading}` has no code block: write what it runs in one, ```` ```bash ````.")
            elif kind == "check":
                parts["check"] = {"files": pattern, "run": code}
            else:
                parts[kind] = code
        elif kind == "final":
            steps = []
            for title, _, code in _blocks(body):
                if code.strip():
                    shown = "text" if title and AS_WRITTEN in title.lower() else "quote"
                    steps.append({"files": pattern, "run": code, "show": shown})
            if not steps:
                problems.append(f"`## {heading}` has no code block: give each step one, under a `### ` heading.")
            parts["final"] = steps or None
        elif kind in ("starter", "commands", "files"):
            for title, language, code in _blocks(body):
                if not title:
                    problems.append(f"A code block in `## {heading}` has no `### ` heading above it, to say "
                                    + ("the command's name." if kind == "commands" else "the file's name."))
                elif kind == "commands" and not COMMAND.fullmatch(title):
                    problems.append(f"`### {title}` in `## Commands` cannot be a command's name: lower-case "
                                    "letters, digits, dots, dashes and underscores.")
                elif kind != "commands" and not _inside(title):
                    problems.append(f"`### {title}` in `## {heading}` must be a path inside the tool's folder.")
                elif title.replace("\\", "/").split("/")[0] in (VISOR_DIR, APT_DIR):
                    problems.append(f"`### {title}`: `{VISOR_DIR}/` and `{APT_DIR}/` are visor's own.")
                else:
                    parts[kind].append((title, language, code))
            if kind == "starter" and len(parts["starter"]) > 1:
                problems.append("`## Starter` holds one file: one `### ` heading and its code block.")
    return parts, problems


def read(text):
    """What a tool's note says: (the tool, problems). The tool is its settings, by lower-case name; its boxes;
    `about`, the owner's About as written; `parts`, what its own sections hold (sections_of); and `rest`, every
    section after the settings exactly as written, for render to put back. A note written the old way, its
    settings at the top and About at the bottom, is read too, and written back the new way."""
    text = text.replace("\r\n", "\n")
    sections = _split(text)
    tool = blank()
    named = {(_kind(h)[0] if h else None): raw for h, raw in sections}
    if "settings" in named:
        top = _body(named["settings"])
    else:
        top = sections[0][1] if sections[0][0] is None else ""
    about = _body(named["about"]) if "about" in named else ""
    # Visor's own: its copy of a repository's README, once kept below About; its guide; what it found.
    about = about.partition("\n## README, from the repository")[0]
    about = re.sub(r"(?m)^> \[!warning\] Visor cannot install this tool until this is fixed\n(?:>.*(?:\n|$))*", "",
                   about).strip()
    tool["about"] = "" if about == ABOUT_HINT else about
    top = settings.drop_guide(top)
    top = re.sub(r"^>.*$", "", top, flags=re.MULTILINE)
    for entry in settings.scan(top, WORDS)[0]:
        value = entry["value"].strip().strip("`").strip()
        if entry["key"] in tool and entry["key"] != "on this server" and entry["boxes"] is None:
            tool[entry["key"]] = value
    for key, on in settings.toggles(top, tuple(SWITCHES)).items():
        tool[key] = "yes" if on else "no"
    own = [(h, raw) for h, raw in sections if h is not None and _kind(h)[0] not in ("about", "settings")
           and not h.lower().startswith("readme, from the repository")]
    tool["rest"] = "\n".join(raw for _, raw in own).strip("\n")
    tool["parts"], problems = sections_of(own)
    return tool, problems_of(tool) + problems


def apps_of_line(line):
    """The flatpak apps a `Flatpak:` line names: {command: app id}. `godot = org.godotengine.Godot`, several with
    commas; an id alone is a command named after its last part (`org.example.App` is `app`)."""
    found = {}
    for item in re.split(r"[,;]", line or ""):
        item = item.strip().strip("`").strip()
        if not item:
            continue
        command, _, app = item.partition("=")
        command, app = (command.strip(), app.strip()) if app else (item.rsplit(".", 1)[-1].lower(), item)
        found[command] = app
    return found


def packages_of(line):
    return [p for p in re.split(r"[\s,;]+", line or "") if p]


def carried_of(line):
    return [p for p in re.split(r"[\s,;]+", line or "") if p]


def problems_of(tool):
    """What is wrong with a tool's settings, said so the owner can fix it there."""
    problems = []
    if tool["repo"] and not REPO.fullmatch(tool["repo"]):
        problems.append(f"`Repo: {tool['repo']}` is not a repository: write it as `owner/name`.")
    if not BRANCH.fullmatch(tool["branch"] or "main"):
        problems.append(f"`Branch: {tool['branch']}` is not a branch's name.")
    if (tool["network"] or "no").lower() not in NETWORKS:
        problems.append(f"`Network: {tool['network']}` must be one of {', '.join(NETWORKS)}.")
    for command, app in apps_of_line(tool["flatpak"]).items():
        if not APP_ID.fullmatch(app):
            problems.append(f"`{app}` in `Flatpak:` is not a flatpak app id, such as `org.example.App`.")
        elif not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", command):
            problems.append(f"`{command}` in `Flatpak:` cannot be a command's name: lower-case letters, digits, "
                            "- and _.")
    for package in packages_of(tool["apt"]):
        if not PACKAGE.fullmatch(package):
            problems.append(f"`{package}` in `Apt:` is not an Ubuntu package's name.")
    if (tool["display"] or "no").lower() not in YES + ("no", "false", "off", ""):
        problems.append(f"`Display: {tool['display']}` must be yes or no.")
    elif ticked(tool, "display") and not apps_of_line(tool["flatpak"]):
        problems.append("`Display: yes` is a screen for the flatpak apps the tool runs, and `Flatpak:` names none.")
    for path in carried_of(tool["carry"]):
        if not _inside(path):
            problems.append(f"`{path}` in `Carry:` must be a path inside the tool's folder.")
    for key in SWITCHES:
        if tool[key].lower() not in YES + ("no", "false", "off", ""):
            problems.append(f"`{key.capitalize()}: {tool[key]}` must be yes or no.")
    parts = tool.get("parts") or blank_parts()
    if not (tool["repo"] or tool["flatpak"] or tool["apt"] or parts["commands"]):
        problems.append("The note names nothing to install: say where the program comes from in `## Settings` "
                        "(`Repo:`, `Flatpak:` or `Apt:`), or give the agent commands under `## Commands`.")
    return problems


def ticked(tool, box):
    return (tool.get(box) or "").lower() in YES


def render(name, tool, found="", problems=(), report=()):
    """A tool's note, whole: About first, as the owner wrote it; what keeps visor from installing it; the settings,
    what visor found and reported (lines of its own, callouts), and a guide folded away, as `## Settings`; then
    every other section exactly as the owner wrote it (tool["rest"])."""
    lines = [ABOUT, "", tool.get("about") or ABOUT_HINT, ""]
    if problems:
        lines += ["> [!warning] Visor cannot install this tool until this is fixed"]
        lines += [f"> - {problem}" for problem in problems] + [""]
    lines += [SETTINGS, ""]
    lines += [f"{n}: {tool.get(n.lower()) or default}".rstrip() for n, default in LINES]
    lines += [""] + [settings.toggle(key.capitalize(), ticked(tool, key), note) for key, note in SWITCHES.items()]
    lines += ["", f"On this server: {found}".rstrip(), ""]
    lines += list(report)
    lines += [settings.guide("How a tool's note works", GUIDE.format(name=name)).rstrip("\n"), ""]
    rest = (tool.get("rest") or "").strip("\n")
    return "\n".join(lines) + ("\n" + rest + "\n" if rest else "")


def load(folder):
    """Every tool note in a folder: {name: (tool or None, problems, path)}, the name in lower case."""
    found = {}
    try:
        names = sorted(os.listdir(folder))
    except FileNotFoundError:
        return found
    for filename in names:
        stem, ext = os.path.splitext(filename)
        path = os.path.join(folder, filename)
        if not notefiles.is_note(filename) or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            tool, problems = read(f.read())
        if not NAME.fullmatch(stem):
            problems = [f"`{stem}` cannot be a tool's name: use letters, digits, dots and dashes."] + problems
        found[stem.lower()] = (tool, problems, path)
    return found


def repo_url(repo, github_url, owner):
    """The address a tool's repository is fetched from; raises ValueError, said for the note, when there is none."""
    if "/" not in repo:
        if not owner:
            raise ValueError(f"`Repo: {repo}` names no owner, and visor's settings name no GitHub account "
                             "(`github_owner`): write it as `owner/name`.")
        repo = f"{owner}/{repo}"
    return github_url.format(repo=repo)


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def code_of(tool):
    """A hash of what installing a tool depends on in its note: its settings (not its boxes) and every section
    but About, Guide and Rules. Changed, the tool is installed again."""
    parts = dict(tool.get("parts") or blank_parts())
    parts.pop("guide", None)
    parts.pop("rules", None)
    return _digest({"settings": {n.lower(): tool.get(n.lower()) or d for n, d in LINES}, "parts": parts})[:16]


def text_of(tool):
    """A hash of a tool's Guide and Rules: changed, they are written into the version installed, and read again."""
    parts = tool.get("parts") or blank_parts()
    return _digest([parts["guide"], parts["rules"]])[:16]


def definition(tool):
    """What an install needs of a tool's note (the spec's `note`): its settings and its own sections."""
    return {"settings": {n.lower(): tool.get(n.lower()) or d for n, d in LINES}, "parts": tool.get("parts"),
            "code": code_of(tool), "text": text_of(tool)}


# ── What an install writes of the note ────────────────────────────────────────

def _code_file(language, code):
    """A command's or a file's text, as written: line endings made Unix's (an editor on Windows can give it others,
    which bash cannot read), and a `#!` line from its block's language when it has none."""
    code = code.replace("\r\n", "\n").replace("\r", "\n")
    code = code if code.endswith("\n") else code + "\n"
    if not code.startswith("#!") and language in SHEBANGS:
        code = SHEBANGS[language] + "\n" + code
    return code


def write_note_files(folder, note):
    """Write what a tool's note holds into its version folder: its commands, its files, its starter, its guide and
    rules, and the manifest visor reads at every round, MANIFEST. Returns the manifest."""
    parts, given = note["parts"], note["settings"]
    visor = os.path.join(folder, VISOR_DIR)
    os.makedirs(os.path.join(folder, COMMANDS_DIR), exist_ok=True)
    for name, language, code in parts["commands"]:
        path = os.path.join(folder, COMMANDS_DIR, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(_code_file(language, code))
        os.chmod(path, 0o755)
    for relative, language, code in parts["files"] + [(os.path.join(VISOR_DIR, "starter", n), lang, c)
                                                      for n, lang, c in parts["starter"]]:
        path = os.path.join(folder, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = _code_file(language, code) if language in SHEBANGS else code.replace("\r\n", "\n")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text if text.endswith("\n") else text + "\n")
        if text.startswith("#!"):
            os.chmod(path, 0o755)
    write_texts(folder, note)
    manifest = {"name": os.path.basename(folder), "commands": COMMANDS_DIR, "guide": f"{VISOR_DIR}/guide.md",
                "needs": {"flatpak": apps_of_line(given["flatpak"]), "display": (given["display"] or "").lower() in YES,
                          "apt": packages_of(given["apt"])},
                "carry": carried_of(given["carry"])}
    if parts["rules"]:
        manifest["rules"] = f"{VISOR_DIR}/rules.md"
    if parts["starter"]:
        manifest["starter"] = f"{VISOR_DIR}/starter/{parts['starter'][0][0]}"
    for hook, key in (("setup", "setup"), ("self-test", "test"), ("prepare", "prepare"), ("tests", "tests")):
        if parts[hook]:
            manifest[key] = parts[hook]
    if parts["check"]:
        manifest["check"] = parts["check"]
    if parts["final"]:
        manifest["final"] = parts["final"]
    with open(os.path.join(visor, "tool.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    return manifest


def write_texts(folder, note):
    """A tool's Guide and Rules, into its version folder: at install, and when only they changed (the version
    stays, and they are read again at the next round)."""
    parts = note["parts"]
    os.makedirs(os.path.join(folder, VISOR_DIR), exist_ok=True)
    for key in ("guide", "rules"):
        path = os.path.join(folder, VISOR_DIR, f"{key}.md")
        if parts[key]:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(parts[key].replace("\r\n", "\n").strip() + "\n")
        elif os.path.exists(path):
            os.remove(path)


# ── The manifest, as an install wrote it ─────────────────────────────────────

def apps_of(needs):
    """The flatpak apps a manifest's needs name: {command: app id}."""
    listed = (needs or {}).get("flatpak") or {}
    if isinstance(listed, list):
        return {str(app).rsplit(".", 1)[-1].lower(): str(app) for app in listed}
    return {str(command): str(app) for command, app in listed.items()} if isinstance(listed, dict) else {}


SHOWS = ("quote", "text")


def steps_of(final):
    """A manifest's `final`, one step or a list of them, as a list of steps, each with its own files (a step that
    says none takes the files of the step before) and how its output is shown: "quote", as a check's, or "text",
    as part of the reply. None when it cannot be read."""
    given = [final] if isinstance(final, dict) else final
    if not isinstance(given, list) or not given:
        return None
    steps, files = [], None
    for step in given:
        if not isinstance(step, dict) or not isinstance(step.get("run"), str):
            return None
        files = step.get("files", files)
        if not isinstance(files, str) or step.get("show", "quote") not in SHOWS:
            return None
        steps.append({"files": files, "run": step["run"], "show": step.get("show", "quote")})
    return steps


def _inside(path):
    """Whether a path a note gives stays inside the tool's folder."""
    return (isinstance(path, str) and path.strip() != "" and not os.path.isabs(path)
            and ".." not in path.replace("\\", "/").split("/"))


def each_file(run):
    """Whether a check runs once for each file it covers (its command names `{file}`, `{dir}` or `{name}`), rather
    than once for the whole workspace."""
    return bool(re.search(r"(?<!\$)\{(file|dir|name)\}", run))


def commands_of(folder, manifest):
    """The commands a tool gives a run: [(name, what it does)], the second from each one's first comment line."""
    where = os.path.join(folder, manifest.get("commands") or "")
    found = []
    for name in sorted(os.listdir(where)) if os.path.isdir(where) else []:
        path = os.path.join(where, name)
        if name.startswith(".") or not os.path.isfile(path):
            continue
        said = ""
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f.read(4000).splitlines()[:10]:
                    if line.startswith("#!"):
                        continue
                    if line.lstrip().startswith(("#", "//")):
                        said = line.lstrip().lstrip("#/").strip()
                        break
        except OSError:
            pass
        found.append((name, said))
    return found


def guide_tokens(folder, manifest):
    """About how many tokens a tool's standing guide is: a token is about four characters of English."""
    try:
        with open(os.path.join(folder, manifest["guide"]), encoding="utf-8", errors="replace") as f:
            return max(1, round(len(f.read()) / 4))
    except (OSError, KeyError, TypeError):
        return 0


def reading_said(tokens):
    """What a standing guide costs on this server: seconds of reading, once a run."""
    slow, fast = READING
    return f"about {tokens:,} tokens, {round(tokens / fast)} to {round(tokens / slow)} seconds of reading, once a run"


# ── The install ───────────────────────────────────────────────────────────────

def size_of(folder):
    total = 0
    for top, _, files in os.walk(folder):
        for name in files:
            try:
                total += os.lstat(os.path.join(top, name)).st_size
            except OSError:
                pass
    return total


def size_said(n):
    for unit, size in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= size:
            return f"{n / size:.1f} {unit}" if n < 10 * size else f"{round(n / size)} {unit}"
    return f"{n} bytes"


def _tail(text, lines=TAIL):
    return "\n".join([line for line in (text or "").rstrip().splitlines()][-lines:])


CRASHES = ("SIGABRT", "SIGSEGV", "SIGBUS", "SIGFPE", "SIGILL")


def exit_said(status):
    """An exit status, and what it most often means when that is more than "it found something": `exit 127, a
    command it runs was not found`, `exit 134, a crash (SIGABRT)`."""
    meaning = {126: "a command it runs could not be run", 127: "a command it runs was not found, or could not start",
               124: "it took too long, and was stopped"}.get(status)
    number = -status if status < 0 else status - 128 if 128 < status <= 128 + 64 else None
    if number:
        try:
            name = signal.Signals(number).name
        except ValueError:
            name = f"signal {number}"
        meaning = (f"a crash ({name})" if name in CRASHES else
                   "killed (SIGKILL), most often for want of memory" if name == "SIGKILL" else f"stopped by {name}")
    return f"exit {status}" + (f", {meaning}" if meaning else "")


def took_said(seconds):
    return "under a second" if seconds < 1 else f"{round(seconds)} s" if seconds < 120 else f"{round(seconds / 60)} min"


class Failed(Exception):
    """Why an install stopped, for the note, with what the tool printed (output), and what the app door saw of
    the apps it ran then (door)."""

    def __init__(self, said, output="", door=""):
        super().__init__(said)
        self.said, self.output, self.door = said, output, door


def _git(*args, cwd=None, timeout=1800, **kw):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_SSH_COMMAND="ssh -o BatchMode=yes", LC_ALL="C")
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env, **kw)


def _remove(path):
    """Delete a folder of visor's, read-only parts and all."""
    def writable(function, failed, _):
        try:
            os.chmod(os.path.dirname(failed), 0o755)
            os.chmod(failed, 0o755)
            function(failed)
        except OSError:
            pass
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path, onerror=writable)


def current(root, name):
    """The installed version of a tool runs get: its folder, or None."""
    link = os.path.join(root, name, "current")
    return os.path.realpath(link) if os.path.islink(link) and os.path.isdir(link) else None


def installed_manifest(root, name):
    """The installed version of a tool and its manifest: (folder, manifest), or (None, None)."""
    folder = current(root, name)
    if not folder:
        return None, None
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
            return folder, json.load(f)
    except (OSError, ValueError):
        return None, None


class Install:
    """One install of a tool, as its job's spec asks (see main): fetch, export, apps, setup, self-test."""

    def __init__(self, spec):
        self.spec = spec
        self.name, self.root, self.job = spec["name"], spec["root"], spec["job"]
        self.flatpak = spec.get("flatpak") or "flatpak"
        self.home = os.path.join(self.root, self.name)
        self.mirror = os.path.join(self.root, "mirrors", self.name + ".git")
        self.part = None

    def stage(self, said):
        with open(os.path.join(self.job, "stage"), "w", encoding="utf-8") as f:
            f.write(said)

    def run(self):
        os.makedirs(self.home, exist_ok=True)
        with open(os.path.join(self.home, ".lock"), "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return {"ok": False, "said": "another install of this tool is still going: visor tries again later"}
            try:
                return self._run()
            except Failed as failed:
                return {"ok": False, "said": failed.said, "output": _tail(failed.output),
                        "door": _tail(failed.door, DOOR_TAIL), "commit": self.commit}
            finally:
                if self.part and os.path.exists(self.part):
                    _remove(self.part)

    commit = None
    apps_said = ""   # what updating its flatpak apps said, when that did not work

    def _proxy_env(self):
        """The environment for flatpak to reach Flathub as the note's `Network:` allows: through the tunnel's proxy
        with vpn; None with no, which lets it reach nothing."""
        network = self.spec.get("network", "no")
        if network not in ("vpn", "direct"):
            return None
        env = dict(os.environ)
        if network == "vpn":
            proxy = f"socks5h://{self.spec['vpn_proxy']}"
            env.update(all_proxy=proxy, ALL_PROXY=proxy, https_proxy=proxy, http_proxy=proxy)
        return env

    def _update_apps(self, apps):
        """Bring the flatpak apps a tool runs up to date, when its `Network:` allows: a new version of one is then a
        new version of the tool, installed and tested again (_run). One that cannot be updated stays as it is."""
        env = self._proxy_env()
        if env is None:
            return
        for app in sorted(apps):
            self.stage(f"updating `{app}` from Flathub")
            try:
                done = subprocess.run([self.flatpak, "update", "--user", "--noninteractive", "-y", app],
                                      capture_output=True, text=True, timeout=3600, env=env)
            except subprocess.TimeoutExpired:
                self.apps_said = f"updating `{app}` took more than an hour, and was stopped"
                continue
            if done.returncode != 0:
                self.apps_said = f"`flatpak update {app}` failed: {_tail(done.stdout + done.stderr, 2)}"

    def _run(self):
        """Fetch what the note's settings name, write the note's own files beside it, and set it up and test it:
        the version runs get only once it passes. A version is its repository's commit (none without one), the
        note's code (code_of) and its flatpak apps' commits: the same again, nothing is done."""
        spec, was, note = self.spec, self.spec.get("installed") or {}, self.spec["note"]
        commit, subject, when = None, "", ""
        if spec.get("url"):
            self.stage("fetching the branch")
            commit, subject, when = self._fetch(spec["url"], spec["branch"])
        self.commit = commit
        apps = apps_of_line(note["settings"]["flatpak"])
        apps_before = was.get("apps") or {}
        failed = spec.get("failed") or {}
        if spec.get("update_apps") and apps:
            self._update_apps(apps_before or apps.values())
        if (was.get("commit") == commit and was.get("url", "") == spec.get("url", "") and current(self.root, self.name)
                and was.get("code") == note["code"] and set(apps_before) == set(apps.values())
                and self._apps_now(apps_before) == apps_before):
            return {"ok": True, "up_to_date": True, "commit": commit, "apps_said": self.apps_said}
        if (failed.get("commit") == commit and failed.get("url", "") == spec.get("url", "")
                and failed.get("code") == note["code"] and not spec.get("again")):
            return {"ok": False, "unchanged": True, "commit": commit, "said": failed.get("said", "")}
        # A folder of its own, even for the same version installed again within the second (a new app, say).
        stem = (commit or note["code"])[:12]
        base, n = os.path.join(self.home, f"{stem}-{time.strftime('%Y%m%d%H%M%S')}"), 2
        while os.path.exists(base) or os.path.exists(base + ".part"):
            base, n = os.path.join(self.home, f"{stem}-{time.strftime('%Y%m%d%H%M%S')}-{n}"), n + 1
        self.part = base + ".part"
        os.makedirs(self.part)
        if commit:
            self.stage(f"exporting `{commit[:7]}`")
            exported = subprocess.Popen(["git", "-C", self.mirror, "archive", "--format=tar", commit],
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            untarred = subprocess.run(["tar", "-x", "--no-same-owner", "-C", self.part], stdin=exported.stdout,
                                      capture_output=True, text=True)
            exported.stdout.close()
            if exported.wait() != 0 or untarred.returncode != 0:
                raise Failed("visor could not export the commit: " +
                             (exported.stderr.read().decode(errors="replace") + untarred.stderr).strip()[-300:])
        self.stage("writing the note's files")
        manifest = write_note_files(self.part, note)
        needs = manifest["needs"]
        self.stage("checking the flatpak apps it runs")
        versions = self._apps(apps)
        packages = {}
        if needs.get("apt"):
            self.stage("fetching the Ubuntu packages it needs")
            packages = self._apt(needs["apt"], os.path.join(self.part, APT_DIR))
        if needs.get("display") and not shutil.which("Xvfb"):
            raise Failed("its apps need a screen to draw on, and this server has no Xvfb, the one thing visor "
                         "cannot install itself: install it on the server once (`sudo apt install xvfb` on "
                         "Ubuntu, Pop!_OS or Debian), then save this note again.")
        before = current(self.root, self.name)
        for path in manifest.get("carry") or []:
            source, target = os.path.join(before or "", path), os.path.join(self.part, path)
            if before and os.path.lexists(source) and not os.path.lexists(target):
                self.stage(f"carrying `{path}` over from the version before")
                if os.path.isdir(source) and not os.path.islink(source):
                    shutil.copytree(source, target, symlinks=True)
                else:
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    shutil.copy2(source, target, follow_symlinks=False)
        timed = {}
        for step, writable, network, limit in (("setup", True, spec.get("network", "no"), SETUP_LIMIT),
                                               ("test", False, "no", TEST_LIMIT)):
            command = manifest.get(step)
            if not command:
                continue
            self.stage("running its setup" if step == "setup" else "running its self-test")
            started, door = time.time(), self._door_log()
            status, output = self.walled(command, manifest, apps, writable, network, limit)
            seconds = time.time() - started
            timed[step] = round(seconds)
            if status != 0:
                what = "setup" if step == "setup" else "self-test"
                raise Failed((f"its {what} took more than {limit // 60} minutes, and was stopped" if status == 124
                              else f"its {what} failed ({exit_said(status)}) after {took_said(seconds)}") +
                             ("" if output.strip() else ". It printed nothing"), output, self._door_log(door))
        self.stage("putting it in place")
        final = self.part[:-len(".part")]
        os.rename(self.part, final)
        self.part = None
        link = os.path.join(self.home, "current")
        fresh = link + ".new"
        if os.path.lexists(fresh):
            os.remove(fresh)
        os.symlink(os.path.basename(final), fresh)
        os.replace(fresh, link)
        # The version before stays, as a round that began with it may still be using it; any older one goes.
        for other in os.listdir(self.home):
            path = os.path.join(self.home, other)
            if (other not in ("current", ".lock", os.path.basename(final)) and os.path.isdir(path)
                    and (not before or os.path.realpath(path) != before)):
                _remove(path)
        new = []
        if commit and was.get("commit") and was.get("commit") != commit:
            listed = _git("-C", self.mirror, "log", "--format=%h%x09%s", f"{was['commit']}..{commit}", "-20")
            new = [line.split("\t", 1) for line in listed.stdout.splitlines() if "\t" in line]
        return {"ok": True, "commit": commit, "installed": {
            "commit": commit, "subject": subject, "when": when, "url": spec.get("url", ""), "branch": spec["branch"],
            "code": note["code"], "text": note["text"], "dir": final, "size": size_of(final), "apps": versions,
            "commands": commands_of(final, manifest), "guide_tokens": guide_tokens(final, manifest),
            "display": bool(needs.get("display")), "packages": packages, "check": manifest.get("check"),
            "final": steps_of(manifest.get("final")) if manifest.get("final") else None,
            "prepare": bool(manifest.get("prepare")), "tests": bool(manifest.get("tests")),
            "rules": bool(manifest.get("rules")), "tested": bool(manifest.get("test")), "seconds": timed, "new": new,
            "at": time.strftime("%Y-%m-%d %H:%M")}}

    # Ubuntu packages, fetched with apt-get download, which needs no root, and unpacked: never installed.

    def _apt_network(self, what):
        """apt's options for the note's `Network:`: raises Failed, said for the note, when it allows none."""
        network = self.spec.get("network", "no")
        if network not in ("vpn", "direct"):
            raise Failed(f"it needs {what} from Ubuntu's archive, and with `Network: no` visor may not fetch them: "
                         "say `Network: vpn` or `direct`, and visor fetches them itself, with no root, and unpacks "
                         "them into the tool's folder.")
        if network == "direct":
            return []
        proxy = f"socks5h://{self.spec['vpn_proxy']}"
        return ["-o", f"Acquire::http::Proxy={proxy}", "-o", f"Acquire::https::Proxy={proxy}"]

    def _unpacked(self, packages, into, what):
        """Fetch Ubuntu packages and unpack each into a folder: {package: version}."""
        options = self._apt_network(what)
        debs = into + ".debs"
        os.makedirs(debs, exist_ok=True)
        try:
            done = subprocess.run(["apt-get", *options, "download", *packages], cwd=debs,
                                  capture_output=True, text=True, timeout=1800)
        except subprocess.TimeoutExpired:
            raise Failed("fetching Ubuntu packages took more than half an hour, and was stopped.")
        if done.returncode != 0:
            raise Failed(f"`apt-get download {' '.join(packages)}` failed ({exit_said(done.returncode)})",
                         done.stdout + done.stderr)
        found = {}
        for deb in sorted(os.listdir(debs)):
            unpacked = subprocess.run(["dpkg-deb", "-x", os.path.join(debs, deb), into], capture_output=True, text=True)
            said = subprocess.run(["dpkg-deb", "-f", os.path.join(debs, deb), "Package", "Version"],
                                  capture_output=True, text=True)
            if unpacked.returncode != 0 or said.returncode != 0:
                raise Failed(f"visor could not unpack `{deb}`", unpacked.stderr + said.stderr)
            fields = dict(line.split(": ", 1) for line in said.stdout.splitlines() if ": " in line)
            found[fields.get("Package", deb)] = fields.get("Version", "")
        _remove(debs)
        return found

    def _apt(self, wanted, into):
        """The packages a manifest's needs.apt names, and what they need that this server lacks, unpacked into
        the tool's folder: {package: version}."""
        listed = subprocess.run(["apt-cache", "depends", "--recurse", "--no-recommends",
                                 "--no-suggests", "--no-conflicts", "--no-breaks", "--no-replaces", "--no-enhances",
                                 *wanted], capture_output=True, text=True)
        if listed.returncode != 0:
            raise Failed(f"Ubuntu's package lists on this server have no `{'`, `'.join(wanted)}`",
                         listed.stdout + listed.stderr)
        named = [line.strip() for line in listed.stdout.splitlines() if line and not line[0].isspace()]
        named = [name for name in dict.fromkeys(named) if PACKAGE.fullmatch(name)]
        missing = [name for name in named if name in wanted or not _installed(name)]
        found = self._unpacked(missing, os.path.join(into, "root"), "`" + "`, `".join(wanted) + "`") if missing else {}
        apt_commands(into, mount(self.name))
        return found

    def _fetch(self, url, branch):
        if not os.path.isdir(self.mirror):
            os.makedirs(os.path.dirname(self.mirror), exist_ok=True)
            made = _git("init", "--quiet", "--bare", self.mirror)
            if made.returncode != 0:
                raise Failed(f"visor could not make the tool's mirror: {made.stderr.strip()[-300:]}")
        has = _git("-C", self.mirror, "remote", "get-url", "origin")
        _git("-C", self.mirror, "remote", "set-url" if has.returncode == 0 else "add", "origin", url)
        try:
            fetched = _git("-C", self.mirror, "fetch", "--quiet", "--prune", "origin",
                           f"+refs/heads/{branch}:refs/heads/{branch}")
        except subprocess.TimeoutExpired:
            raise Failed("fetching from GitHub took more than half an hour, and was stopped.")
        if fetched.returncode != 0:
            said = fetched.stderr.strip()
            if re.search(r"Permission denied|publickey|Repository not found|could not read from remote", said, re.I):
                raise Failed("GitHub turned the server's key away, or has no such repository: check `Repo:`. A "
                             "private repository needs the key visor pushes run results with to reach it: one "
                             "added to your GitHub account reaches every repository on it. Git said: "
                             f"`{_tail(said, 2)}`")
            if re.search(r"couldn't find remote ref", said, re.I):
                raise Failed(f"the repository has no branch `{branch}`: check `Branch:`.")
            raise Failed(f"fetching from GitHub failed: `{_tail(said, 3)}`")
        shown = _git("-C", self.mirror, "log", "-1", "--date=format:%Y-%m-%d %H:%M", "--format=%H%x09%cd%x09%s",
                     f"refs/heads/{branch}")
        commit, when, subject = (shown.stdout.strip().split("\t", 2) + ["", ""])[:3]
        if not re.fullmatch(r"[0-9a-f]{40,64}", commit):
            raise Failed(f"the branch `{branch}` has no commit visor can read.")
        return commit, subject, when

    def _apps_now(self, apps):
        """The commit of each flatpak app installed now, by app id: None for one not installed."""
        found = {}
        for app in apps:
            shown = subprocess.run([self.flatpak, "info", "--user", "--show-commit", app], capture_output=True,
                                   text=True)
            found[app] = shown.stdout.strip() or None if shown.returncode == 0 else None
        return found

    def _apps(self, apps):
        """Each flatpak app the tool runs, installed from Flathub when missing and the note's `Network:`
        allows: {app id: its commit}."""
        versions = self._apps_now(apps.values())
        missing = [app for app, commit in versions.items() if commit is None]
        network = self.spec.get("network", "no")
        for app in missing:
            command = f"flatpak install --user flathub {app}"
            if network not in ("vpn", "direct"):
                raise Failed(f"it runs `{app}`, a flatpak app this server does not have, and with `Network: no` "
                             f"visor may not install it: say `Network: vpn` or `direct`, and visor runs "
                             f"`{command}` itself.")
            self.stage(f"installing `{app}` from Flathub")
            env = dict(os.environ)
            if network == "vpn":
                proxy = f"socks5h://{self.spec['vpn_proxy']}"
                env.update(all_proxy=proxy, ALL_PROXY=proxy, https_proxy=proxy, http_proxy=proxy)
            try:
                done = subprocess.run([self.flatpak, "install", "--user", "--noninteractive", "flathub", app],
                                      capture_output=True, text=True, timeout=3600, env=env)
            except subprocess.TimeoutExpired:
                raise Failed(f"installing `{app}` from Flathub took more than an hour, and was stopped.")
            if done.returncode != 0:
                raise Failed(f"`{command}` failed ({exit_said(done.returncode)})", done.stdout + done.stderr)
        return self._apps_now(apps.values()) if missing else versions

    def _door_log(self, since=None):
        """The app door's log (run_walled): with since None, where it ends now; else what it wrote after since,
        each app it ran and how that ended, or why it could not give one a screen."""
        path = os.path.join(self.job, "app-door.log")
        try:
            if since is None:
                return os.path.getsize(path)
            with open(path, encoding="utf-8", errors="replace") as f:
                f.seek(since)
                return f.read()
        except OSError:
            return 0 if since is None else ""

    def walled(self, command, manifest, apps, writable, network, limit):
        """Run one of the tool's commands in a wall of its own (tool_wall.sh): (exit status, what it printed)."""
        return run_walled(self.name, self.part, self.job, command, manifest, apps, writable, network, limit,
                          self.spec)


def _installed(package):
    """Whether this server has an Ubuntu package installed."""
    shown = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status}", package], capture_output=True, text=True)
    return shown.returncode == 0 and shown.stdout.strip() == "installed"


def _libraries(root_parent):
    """The library folders of packages unpacked under a folder's root/, joined for LD_LIBRARY_PATH."""
    import glob
    root = os.path.join(root_parent, "root")
    found = glob.glob(os.path.join(root, "usr", "lib", "*-linux-gnu")) + glob.glob(os.path.join(root, "lib", "*-linux-gnu"))
    return ":".join(sorted(found) + [os.path.join(root, "usr", "lib")])


def apt_commands(into, inside):
    """A command for each program of the packages unpacked under into/root, in into/commands: it runs the program
    with the packages' libraries found, and nothing else's changed. inside: where the tool's folder is seen in a
    wall (mount), so each reads the same in every wall."""
    commands = os.path.join(into, "commands")
    os.makedirs(commands, exist_ok=True)
    seen_from = os.path.join(inside, APT_DIR)
    libraries = _libraries(into).replace(into, seen_from)
    for folder in ("usr/bin", "usr/sbin", "bin", "sbin"):
        where = os.path.join(into, "root", folder)
        for name in sorted(os.listdir(where)) if os.path.isdir(where) else []:
            path = os.path.join(where, name)
            if os.path.isfile(path) and os.access(path, os.X_OK) and not os.path.exists(os.path.join(commands, name)):
                with open(os.path.join(commands, name), "w") as f:
                    f.write(f'#!/bin/sh\n# {name}, from an Ubuntu package visor unpacked for this tool\n'
                            f'LD_LIBRARY_PATH="{libraries}${{LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}}" '
                            f'exec "{seen_from}/root/{folder}/{name}" "$@"\n')
                os.chmod(os.path.join(commands, name), 0o755)


def mount(name):
    """Where a tool's folder is inside every wall: the agent's, and the tool's own."""
    return f"/opt/tools/{name}"


def filled(command, values):
    """A hook's command with its placeholders, `{tool}`, `{job}`, `{file}`..., filled in: those given, and never
    bash's own `${file}`."""
    return PLACEHOLDER.sub(lambda found: values.get(found.group(1), found.group(0)), command)


def run_said(entry, values):
    """How a hook's command is named where the agent or the owner reads it: as written, in backticks, when it is
    one short line; else as the tool's own check (or step), its script being long."""
    run = filled(entry["run"], values).strip()
    if "\n" not in run and len(run) <= 120:
        return f"`{run}`"
    return f"{entry['name']}'s {'step' if entry.get('key') == 'final' else 'check'}"


def make_shims(folder, apps):
    """A command for each flatpak app a tool runs, which asks the app door (inside/app-request)."""
    os.makedirs(folder, exist_ok=True)
    for name in apps:
        path = os.path.join(folder, name)
        with open(path, "w") as f:
            f.write(f'#!/bin/sh\nexec /opt/visor/inside/app-request {name} "$@"\n')
        os.chmod(path, 0o755)


def walled(name, tool, command, commands, job, job_at=JOB_INSIDE, writable=False, apps=None, shims=None,
           net=None, limit=TEST_LIMIT, task=None):
    """Run a command in a tool's own wall (tool_wall.sh): the tool's folder at mount(name), read-only unless
    writable; a folder job, writable, at job_at; the app door at apps, with its commands in shims; the net door
    at net; the folder of the round's task at TASK_INSIDE. (exit status, what it printed)."""
    wall = [os.path.join(HERE, "tool_wall.sh"), "--name", name, "--tool", tool, "--job", job, "--job-at", job_at,
            "--commands", os.path.join(mount(name), commands or "")]
    wall += (["--writable"] if writable else []) + (["--apps", apps, "--shims", shims] if apps else [])
    wall += (["--net", net] if net else []) + (["--task", task] if task else []) + ["--", "bash", "-c", command]
    try:
        done = subprocess.run(["timeout", "--kill-after=10", str(limit)] + wall, capture_output=True, text=True,
                              errors="replace", stdin=subprocess.DEVNULL)
    except OSError as error:
        return 127, f"visor could not start the wall: {error}"
    return done.returncode, done.stdout + done.stderr


def run_walled(name, tool, job, command, manifest, apps, writable, network, limit, spec):
    """Run a command a tool's manifest gives during its install, in a wall of its own, with the tool's folder at
    mount(name) (writable only for its setup) and a scratch folder at JOB_INSIDE; its flatpak apps through an
    app door of its own, and with network vpn or direct, the internet through the net door: (status, output)."""
    doors = os.path.join(job, "doors")
    scratch = os.path.join(job, "scratch")
    shutil.rmtree(doors, ignore_errors=True)
    os.makedirs(doors)
    os.makedirs(scratch, exist_ok=True)
    started, sockets, shims, net = [], [], None, None
    try:
        if apps:
            shims = os.path.join(doors, "apps")
            make_shims(shims, apps)
            door = [sys.executable, os.path.join(HERE, "doors", "app-door.py"), os.path.join(doors, "apps.sock"),
                    "--flatpak", spec.get("flatpak") or "flatpak", "--lock", os.path.join(job, "apps.lock"),
                    "--map", f"{mount(name)}={tool}" + ("" if writable else ":ro"),
                    "--map", f"{JOB_INSIDE}={scratch}"]
            for command_name, app in apps.items():
                door += ["--app", f"{command_name}={app}"]
                if (manifest.get("needs") or {}).get("display"):
                    door += ["--screen", command_name]
            with open(os.path.join(job, "app-door.log"), "a") as log:
                started.append(subprocess.Popen(door, stdout=subprocess.DEVNULL, stderr=log))
            sockets.append("apps.sock")
        if network in ("vpn", "direct"):
            route = f"tunnel:{spec['vpn_proxy']}" if network == "vpn" else "direct"
            door = [sys.executable, os.path.join(HERE, "doors", "net-door.py"), os.path.join(doors, "net.sock"),
                    "--route", route, "--web", "--never", "11434",
                    "--never", str(spec.get("model_port", "11434")),
                    "--never", spec.get("vpn_proxy", "127.0.0.1:25344").rsplit(":", 1)[-1]]
            if spec.get("forum"):
                door += ["--forum", spec["forum"]]
            with open(os.path.join(job, "net-door.log"), "a") as log:
                started.append(subprocess.Popen(door, stdout=subprocess.DEVNULL, stderr=log))
            sockets.append("net.sock")
            net = os.path.join(doors, "net.sock")
        for _ in range(100):
            if all(os.path.exists(os.path.join(doors, s)) for s in sockets):
                break
            time.sleep(0.05)
        said = filled(command, {"tool": mount(name), "job": JOB_INSIDE})
        return walled(name, tool, said, manifest.get("commands"), scratch, writable=writable,
                      apps=os.path.join(doors, "apps.sock") if apps else None, shims=shims, net=net, limit=limit)
    finally:
        for process in started:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
        shutil.rmtree(doors, ignore_errors=True)


# ── A run with tools ──────────────────────────────────────────────────────────
#
# A note's `Tools:` line gives a round the tools it names (dispatcher/rounds.py), each as `--tool NAME=FOLDER` to
# visor-run.sh, which has `prepare` say what the round needs of them, the model door check what the agent saves
# (check_file), and `final` check what it made, after the round.

# How long one check of a file may take, as the agent works, and after the round, in seconds.
CHECK_LIMIT, FINAL_LIMIT = 300, 30 * 60
# The longest a check's output is shown, in lines: to the agent as it works, and to the owner after; and the
# longest a final step's text (show: text) is, in lines.
CHECK_LINES, FINAL_LINES, TEXT_LINES = 40, 30, 400
# Where the round's task is, in a check's wall: `{task}` is TASK_INSIDE/TASK_FILE, the task as the agent was given
# it, so that a tool can check what was made against what was asked, whatever the agent wrote down of it.
TASK_INSIDE, TASK_FILE = "/opt/visor/task", "task.md"


def checks(manifest, filename, key="check"):
    """Whether a tool's check covers this file, by its name (with key final, its first final step)."""
    check = (manifest or {}).get(key) or {}
    if key == "final":
        check = (steps_of(check) or [{}])[0]
    return bool(check.get("files")) and fnmatch.fnmatch(os.path.basename(filename), check["files"])


def check_file(entry, path, work, apps=None, shims=None, limit=CHECK_LIMIT):
    """Check one file of a run's workspace with a tool's check or a final step (entry: what prepare kept of it), in
    the tool's wall: the workspace at its own path, so that paths read the same inside and out, and the round's
    task at TASK_INSIDE when prepare was given it. With path None, the whole workspace: a check that names no file,
    a tool's prepare, its tests. (status, output)."""
    values = {"tool": mount(entry["name"]), "job": work, "task": f"{TASK_INSIDE}/{TASK_FILE}"}
    if path:
        values.update(file=path, dir=os.path.dirname(path), name=os.path.basename(path).split(".")[0])
    return walled(entry["name"], entry["dir"], filled(entry["run"], values), entry.get("commands"), work,
                  job_at=work, apps=apps, shims=shims, limit=limit, task=entry.get("task"))


def changed_files(work, pattern, since=None):
    """The files of a workspace a pattern covers, by name, made or changed since a time (all, with None), outside
    hidden folders: [path], in order."""
    found = []
    for top, dirs, files in os.walk(work):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            path = os.path.join(top, name)
            if fnmatch.fnmatch(name, pattern) and os.path.isfile(path) and not os.path.islink(path):
                if since is None or os.stat(path).st_mtime >= since:
                    found.append(path)
    return found


def pictures_of(work):
    """The pictures, video, sound and PDFs in a workspace, outside hidden folders: {path: (size, mtime)}."""
    found = {}
    for top, dirs, files in os.walk(work):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for name in files:
            path = os.path.join(top, name)
            if name.lower().endswith(MEDIA) and os.path.isfile(path) and not os.path.islink(path):
                status = os.stat(path)
                found[path] = (status.st_size, status.st_mtime_ns)
    return found


def send_pictures(made, of, folder):
    """Copy the pictures a tool's steps made for one file into the show folder, in order, each named after that
    file (`story.comic.json`'s `out/story/page_001.png` is `story-page_001.png`), so that two files' pictures
    never take each other's place. Returns how many."""
    stem = os.path.basename(of).split(".")[0]
    for path in made:
        name = os.path.basename(path)
        name = name if name.startswith(stem) else f"{stem}-{name}"
        target, n = os.path.join(folder, name), 2
        while os.path.exists(target):
            base, ext = os.path.splitext(name)
            target, n = os.path.join(folder, f"{base} {n}{ext}"), n + 1
        shutil.copyfile(path, target)
    return len(made)


def prepare(out, work, writes, given, task=None):
    """What a run needs of the tools it is given (given: [(name, installed folder)]), written into out: each
    tool's flatpak apps as commands (apps/), the folders to show in the wall (binds) and the PATH they add
    (path), what the app door opens and the screens it gives (door.json), the checks as the agent saves
    (checks.json) and the steps after the round (finals.json), a copy of the round's task for them (task/,
    from task), and what the agent is told (prompt.md). Returns the problems: a tool with no manifest."""
    os.makedirs(out, exist_ok=True)
    binds, path, apps, maps, check, final, told, problems = [], [], {}, [], [], [], [], []
    screens, before, tests, rules = [], [], [], []
    task_dir = None
    if task:
        task_dir = os.path.join(out, "task")
        os.makedirs(task_dir, exist_ok=True)
        shutil.copyfile(task, os.path.join(task_dir, TASK_FILE))
    for name, folder in given:
        try:
            with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
                manifest = json.load(f)
        except (OSError, ValueError) as error:
            problems.append(f"{name}: its manifest could not be read: {error}")
            continue
        binds.append(f"{folder}\t{mount(name)}")
        path.append(os.path.join(mount(name), manifest.get("commands") or ""))
        if os.path.isdir(os.path.join(folder, APT_DIR, "commands")):
            path.append(os.path.join(mount(name), APT_DIR, "commands"))
        maps.append(f"{mount(name)}={folder}:ro")
        for command, app in apps_of(manifest.get("needs")).items():
            apps.setdefault(command, app)
            if (manifest.get("needs") or {}).get("display") and command not in screens:
                screens.append(command)
        entry = {"name": name, "dir": folder, "commands": manifest.get("commands")}
        if task_dir:
            entry["task"] = task_dir
        if manifest.get("check"):
            check.append(dict(entry, files=manifest["check"]["files"], run=manifest["check"]["run"], key="check",
                              each=each_file(manifest["check"]["run"])))
        # Left out, the steps after the round are the check, when it checks a file at a time.
        steps = steps_of(manifest.get("final")) if manifest.get("final") else (
            [dict(files=manifest["check"]["files"], run=manifest["check"]["run"], show="quote")]
            if manifest.get("check") and each_file(manifest["check"]["run"]) else None)
        if steps:
            final.append(dict(entry, steps=steps, key="final"))
        if manifest.get("prepare"):
            before.append(dict(entry, run=manifest["prepare"]))
        if manifest.get("tests"):
            tests.append(dict(entry, run=manifest["tests"]))
        if manifest.get("rules"):
            try:
                with open(os.path.join(folder, manifest["rules"]), encoding="utf-8", errors="replace") as f:
                    rules.append((name, f.read().strip()))
            except OSError:
                pass
        told += [f"## {name}", "", f"Its folder, read-only: {mount(name)}"]
        commands = commands_of(folder, manifest)
        if commands:
            told += ["Its commands:"] + [f"- `{c}`" + (f": {said}" if said else "") for c, said in commands]
        if manifest.get("starter"):
            told.append(f"A small file that works, to copy and change rather than start from nothing: "
                        f"{mount(name)}/{manifest['starter']}")
        if manifest.get("check"):
            told.append(f"Checked as you save: `{manifest['check']['files']}` files.")
        try:
            with open(os.path.join(folder, manifest["guide"]), encoding="utf-8", errors="replace") as f:
                told += ["", f.read().strip()]
        except (OSError, KeyError):
            pass
        told.append("")
    maps.append(f"{work}={work}" + ("" if writes else ":ro"))
    if task_dir:
        maps.append(f"{TASK_INSIDE}={task_dir}:ro")
    if apps:
        make_shims(os.path.join(out, "apps"), apps)
    lead = ["The owner has given this run the tools below, each in a folder of its own that you can read "
            "and not change, with its commands on your PATH: run them with your bash tool, as you would run `ls`. "
            "Each tool's own guide follows its commands: read it before you start, and do as it says."]
    if check:
        lead.append("Whenever you save a file a tool checks, visor checks it for you, and tells you what it found "
                    "before your next step: problems and warnings alike. Fix all of it before you go on.")
    if final:
        lead.append("When the round ends, visor checks what you made once more, and the owner reads what that "
                    "check says beside your final message, so say in it only what you made and checked.")
    files = {"binds": "\n".join(binds) + "\n", "path": ":".join(path) + "\n",
             "door.json": json.dumps({"apps": apps, "maps": maps, "screens": screens}, indent=2),
             "checks.json": json.dumps(check, indent=2), "finals.json": json.dumps(final, indent=2),
             "prepare.json": json.dumps(before, indent=2), "tests.json": json.dumps(tests, indent=2),
             "prompt.md": "\n".join(["# Tools", " ".join(lead), ""] + told).rstrip() + "\n"}
    # A project's rules, from its tools, when it has none of its own (visor-run.sh): each tool's under its name.
    if rules:
        files["rules.md"] = (rules[0][1] if len(rules) == 1 else
                             "\n\n".join(f"## From the tool `{name}`\n\n{text}" for name, text in rules)) + "\n"
    elif os.path.exists(os.path.join(out, "rules.md")):
        os.remove(os.path.join(out, "rules.md"))
    for filename, text in files.items():
        with open(os.path.join(out, filename), "w", encoding="utf-8") as f:
            f.write(text)
    return problems


PREPARE_LIMIT, TESTS_LIMIT = 30 * 60, 30 * 60


def run_hooks(out, work, kind, apps=None, shims=None, log=None):
    """Run each tool's prepare (before the agent starts) or its tests (as the round's own tests) on the whole
    workspace, in the tool's wall, one tool after another: what each printed goes to log, or stdout, headed by its
    tool's name when there are several. Returns the exit status: 0 when every one passed, else the first
    failure's."""
    with open(os.path.join(out, f"{kind}.json"), encoding="utf-8") as f:
        entries = json.load(f)
    worst = 0
    for entry in entries:
        status, output = check_file(entry, None, work, apps, shims,
                                    limit=PREPARE_LIMIT if kind == "prepare" else TESTS_LIMIT)
        said = (f"── {entry['name']}'s {kind} ({exit_said(status)}) ──\n" if len(entries) > 1 else "") + output
        (log or sys.stdout).write(said if said.endswith("\n") else said + "\n")
        worst = worst or status
    return worst


STILL = "still.md"   # what the tools' checks still found when the agent finished (recheck), for the next part


def recheck(out, work, since, apps=None, shims=None):
    """When the agent says it is done: each file a tool's check covers that the round made or changed, checked
    once more, as it was as the agent saved it. What any check still says (problems, and warnings too: a check
    is silent when all is well) is written to out/still.md, for the part that carries on to be told; nothing is
    written when all is well. Returns the number of files with something left."""
    with open(os.path.join(out, "checks.json"), encoding="utf-8") as f:
        entries = json.load(f)
    lines, left = [], 0
    for entry in entries:
        changed = changed_files(work, entry["files"], since)
        # A check that names no file looks at the whole workspace, once, when the round changed what it covers.
        for path in changed if entry.get("each", True) else [None] * bool(changed):
            rel = os.path.relpath(path, work) if path else "the workspace"
            status, output = check_file(entry, path, work, apps, shims)
            output = output.replace(work + "/", "").strip()
            if status == 0 and not output:
                continue
            left += 1
            run = run_said(entry, {"file": rel} if path else {})
            lines += [run + (f" ({exit_said(status)})" if status else "") + ":", "", "```",
                      _tail(output, FINAL_LINES) or "(it printed nothing)", "```", ""]
    still = os.path.join(out, STILL)
    if lines:
        with open(still, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
    elif os.path.exists(still):
        os.remove(still)
    return left


def final(out, work, since, show=None, apps=None, shims=None, pictures=None):
    """After a round: each file the first of a tool's final steps (or its check) covers that the round made or
    changed, put through the steps in order, each in the tool's wall, up to the first that fails; what each said
    written for the reply (final.md): a step shown as `quote` as a check's result, with what it printed, open when
    it is anything but a silent pass; one shown as `text`, what it printed, as part of the reply (a comic's
    script, say). What a step writes into the workspace is the round's, shown as the round's pictures are. With
    show, a run whose folder goes with the round (an errand with no project): each such file is shown, so that
    it is kept. With pictures, the show folder: every picture, video, sound or PDF the steps made or changed for
    a file is sent to the note, all of them, in order (send_pictures). Returns the number of files checked."""
    with open(os.path.join(out, "finals.json"), encoding="utf-8") as f:
        finals = json.load(f)
    lines, checked = [], 0
    for entry in finals:
        steps = entry.get("steps") or [{"files": entry["files"], "run": entry["run"], "show": "quote"}]
        for path in changed_files(work, steps[0]["files"], since):
            rel = os.path.relpath(path, work)
            checked += 1
            failed = None
            before = pictures_of(work) if pictures else None
            for step in steps:
                run = run_said(dict(entry, **step), {"file": rel})
                if not fnmatch.fnmatch(os.path.basename(path), step["files"]):
                    continue
                if failed:
                    lines += [f"- `{rel}`, by {_by(entry['name'], run)}: not run, as {failed} failed."]
                    continue
                status, output = check_file(dict(entry, **step), path, work, apps, shims, limit=FINAL_LIMIT)
                output = output.replace(work + "/", "")
                lines += _step_said(rel, entry["name"], run, step.get("show", "quote"), status, output)
                if status != 0:
                    failed = run
            if pictures and os.path.isdir(pictures):
                after = pictures_of(work)
                send_pictures(sorted(p for p, seen in after.items() if before.get(p) != seen), path, pictures)
            if show and os.path.isdir(show):
                _keep(path, show)
    with open(os.path.join(out, "final.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + ("\n" if lines else ""))
    return checked


def _keep(path, show):
    """An errand's file, into the show folder so it is kept: not again when the agent showed it as it is now; a
    file of the same name and other contents beside it, named as `show` names one ("story.comic 2.json")."""
    held = contents(path)
    for other in os.listdir(show):
        if os.path.isfile(os.path.join(show, other)) and contents(os.path.join(show, other)) == held:
            return
    stem, ext = os.path.splitext(os.path.basename(path))
    target, n = os.path.join(show, os.path.basename(path)), 2
    while os.path.exists(target):
        target, n = os.path.join(show, f"{stem} {n}{ext}"), n + 1
    shutil.copyfile(path, target)


def _by(name, run):
    """Who ran a step, for the reply: hello's `greet-check a.greeting`, or hello's step, for a long script."""
    return f"{name}'s {run}" if run.startswith("`") else run


def _step_said(rel, name, run, show, status, output):
    """What one final step found, for the reply: lines of final.md."""
    head = f"- `{rel}`, by {_by(name, run)}"
    if status != 0:
        lines = [head + ": **failed**" + (f", after {FINAL_LIMIT // 60} minutes" if status == 124
                                          else f" ({exit_said(status)})") + "."]
        said, title = _tail(output, FINAL_LINES), "What it printed"
    elif show == "text":
        text = output.rstrip()
        kept = text.splitlines()[:TEXT_LINES]
        if not text:
            return [head + ": it wrote nothing."]
        lines = [head + ":", "", "  > [!note] What it wrote"]
        lines += [f"  > {line}".rstrip() for line in kept]
        if len(text.splitlines()) > TEXT_LINES:
            lines.append(f"  > *(… and {len(text.splitlines()) - TEXT_LINES} more lines.)*")
        return lines + [""]
    else:
        said = _tail(output, FINAL_LINES)
        if not said.strip():
            return [head + ": passed."]
        # A pass that says something is read: a warning leaves the exit status alone.
        lines, title = [head + ": passed, and it said something."], "What it said"
    lines += [f"  > [!quote] {title}", "  > ```"]
    lines += [f"  > {line}".rstrip() for line in said.splitlines()] + ["  > ```"]
    return lines


def main(argv):
    if len(argv) >= 5 and argv[1] == "prepare":
        # tools.py prepare OUT WORK rw|ro [--task FILE] NAME=FOLDER...
        rest, task = argv[5:], None
        if rest[:1] == ["--task"] and len(rest) > 1:
            task, rest = rest[1], rest[2:]
        problems = prepare(argv[2], argv[3], argv[4] == "rw", [tuple(given.split("=", 1)) for given in rest], task)
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1 if problems else 0
    if len(argv) >= 5 and argv[1] == "hooks" and argv[4] in ("prepare", "tests"):
        # tools.py hooks OUT WORK prepare|tests [--apps SOCKET SHIMS]: each tool's, on the whole workspace
        rest = argv[5:]
        apps, shims = (rest[1], rest[2]) if rest[:1] == ["--apps"] and len(rest) > 2 else (None, None)
        return run_hooks(argv[2], argv[3], argv[4], apps, shims)
    if len(argv) >= 5 and argv[1] == "recheck":
        # tools.py recheck OUT WORK SINCE_FILE [--apps SOCKET SHIMS]
        rest = argv[5:]
        apps, shims = (rest[1], rest[2]) if rest[:1] == ["--apps"] and len(rest) > 2 else (None, None)
        print(recheck(argv[2], argv[3], os.stat(argv[4]).st_mtime, apps, shims))
        return 0
    if len(argv) >= 5 and argv[1] == "final":
        # tools.py final OUT WORK SINCE_FILE [--show DIR] [--pictures DIR] [--apps SOCKET SHIMS]
        rest, show, apps, shims, pictures = argv[5:], None, None, None, None
        while rest:
            if rest[0] == "--show" and len(rest) > 1:
                show, rest = rest[1], rest[2:]
            elif rest[0] == "--pictures" and len(rest) > 1:
                pictures, rest = rest[1], rest[2:]
            elif rest[0] == "--apps" and len(rest) > 2:
                apps, shims, rest = rest[1], rest[2], rest[3:]
            else:
                print(f"tools.py final: unknown option {rest[0]}", file=sys.stderr)
                return 2
        print(final(argv[2], argv[3], os.stat(argv[4]).st_mtime, show, apps, shims, pictures))
        return 0
    if len(argv) != 3 or argv[1] != "install":
        print("usage: tools.py install SPEC | prepare OUT WORK rw|ro NAME=FOLDER... | hooks OUT WORK prepare|tests "
              "[--apps SOCKET SHIMS] | recheck OUT WORK SINCE_FILE "
              "[--apps SOCKET SHIMS] | final OUT WORK SINCE_FILE "
              "[--show DIR] [--pictures DIR] [--apps SOCKET SHIMS]", file=sys.stderr)
        return 2
    with open(argv[2], encoding="utf-8") as f:
        spec = json.load(f)
    result = Install(spec).run()
    with open(os.path.join(spec["job"], "result.json.new"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    os.replace(os.path.join(spec["job"], "result.json.new"), os.path.join(spec["job"], "result.json"))
    shutil.rmtree(os.path.join(spec["job"], "scratch"), ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
