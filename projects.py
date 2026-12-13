#!/usr/bin/env python3
"""The projects visor knows, and the note in each project's folder that sets them up.

The list is one file, projects.conf beside visor's settings, which visor writes:
a project is made by a `New project:` note and changed through its own note,
never by hand in a settings file.

Each project has its own note, named after it, in its folder under the notes' projects
folder: what the project is, and its settings as groups of tick boxes (see
settings.py). The owner ticks; visor reads the note, keeps the list in step,
and writes the note back with one box ticked in each group and what changed
listed at the bottom. One note per project, so that showing someone one
project shows them nothing of another.

What a project's settings are for: a task note that leaves a line out gets the
project's setting, and only then visor's default.
"""

import configparser
import importlib.util
import json
import os
import re

import network
import retention
import settings

# What a project can be told, beyond where it is. The first choice of each is the default.
CHOICES = {
    "thinking": ("no", "low", "medium", "high"),
    "web": ("no", "yes"),
    "chan": ("none", "read", "all"),
}
NOTES = {
    "thinking": {"no": "the model answers straight away", "low": "", "medium": "", "high": "slowest"},
    "web": {"yes": "the internet, through the VPN and nothing else", "no": ""},
    "chan": {"none": "", "read": "read and search the forum", "all": "read, and post"},
}
# What a project's runs may reach besides the internet, written as the owner writes them (network.py).
REACH = network.LINES
# What a note that names no project (an `Agent:` errand) stands at for each line it leaves out: every
# setting's default, and no source, tests or model of its own.
NONE = {"source": None, "folder": False, "tests": "", "model": None, retention.KEY: "", "tools": "", "private": "no",
        **{key: "" for key in REACH},
        **{key: choices[0] for key, choices in CHOICES.items()}}
CHANGES = "## Changes"
# The box on a project's own note that keeps what characters learn from it to runs on it (memory.py).
PRIVATE = "Private"
PRIVATE_SAID = ("ticked, what a character learns in a run on this project is tagged with it in their memory, and "
                "shown to them only in runs on it, or that are given it to read; never on the board or anywhere else. "
                "Unticked, what they learn here goes with them everywhere")
# The box on a project's own note that deletes the project (dispatcher.config.delete_project), and what it says,
# for a repository (False) and a folder project (True).
DELETE = "Delete"
OLD = "old-projects"   # under output/, where a deleted project's note, and a folder project's folder, go
DELETE_SAID = {
    False: "ticked, visor forgets this project, deletes its copy of the repository from the server, and moves "
           f"this note to `output/{OLD}/`. GitHub keeps the repository: visor will not delete a copy holding work "
           "that GitHub does not have, and says so below. Your notes about it, and their logs, stay. Notes that "
           "name the project afterwards are handed back",
    True: "ticked, visor forgets this project, deletes the history of this folder it keeps on the server, and "
          f"moves the folder, with this note and every file in it, to `output/{OLD}/`, for you to keep or delete. "
          "Your notes about it, and their logs, stay. Notes that name the project afterwards are handed back",
}
KEPT_CHANGES = 15
# A project's Model when its notes run on the default model in VISOR.md, not one of its own.
DEFAULT = "default"


# What `Tests: none` says: build anyway, with nothing to check the build.
NO_TESTS = "none"


def detect_tests(source):
    """The command that runs a repository's tests, found from its files the way a person new
    to it would look; None when there is nothing to go on. Visor writes what it finds into
    the project's own note, for the owner to correct."""
    def has(*names):
        return any(os.path.exists(os.path.join(source, name)) for name in names)
    def text(name):
        try:
            with open(os.path.join(source, name), encoding="utf-8", errors="replace") as f:
                return f.read()
        except OSError:
            return ""
    try:
        script = (json.loads(text("package.json") or "{}").get("scripts") or {}).get("test", "")
    except ValueError:
        script = ""
    if script and "no test specified" not in script:
        return "npm test"
    if has("Cargo.toml"):
        return "cargo test"
    if has("go.mod"):
        return "go test ./..."
    if re.search(r"^test\s*:", text("Makefile"), re.MULTILINE):
        return "make test"
    pytest_set_up = (has("pytest.ini", "conftest.py") or "[tool.pytest" in text("pyproject.toml")
                     or "[tool:pytest]" in text("setup.cfg") or "[pytest]" in text("tox.ini"))
    test_files = [name for folder in ("", "tests", "test") for name in _listing(os.path.join(source, folder))
                  if re.fullmatch(r"test_.*\.py|.*_test\.py", name)]
    if pytest_set_up or (test_files and importlib.util.find_spec("pytest")):
        return "python3 -m pytest -q"
    if test_files:
        start = next((folder for folder in ("tests", "test") if os.path.isdir(os.path.join(source, folder))), ".")
        return f"python3 -m unittest discover -s {start}"
    return None


def _listing(folder):
    try:
        return os.listdir(folder)
    except OSError:
        return []


def load(path):
    """The projects in the list: name -> settings. A missing file is an empty list."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(path, encoding="utf-8")
    found = {}
    for section in parser.sections():
        if not section.startswith("project "):
            continue
        name, entry = section[len("project "):].strip(), parser[section]
        source, folder = entry.get("source"), entry.get("folder")
        if bool(source) == bool(folder):
            raise ValueError(f"{path}: [{section}] needs either source (a repository) or folder (a plain folder)")
        project = {"source": source or folder, "folder": bool(folder), "tests": entry.get("tests", ""),
                   "model": (entry.get("model") or "").strip().lower() or None,
                   "tools": (entry.get("tools") or "").strip()}
        if (entry.get("private") or "").strip().lower() in ("yes", "true", "on"):
            project["private"] = "yes"
        if (entry.get(retention.KEY) or "").strip():
            if retention.problem(entry[retention.KEY]):
                raise ValueError(f"{path}: [{section}] {retention.problem(entry[retention.KEY])}")
            project[retention.KEY] = entry[retention.KEY].strip()
        project.update({key: entry.get(key, "") for key in REACH})
        for key, choices in CHOICES.items():
            value = (entry.get(key) or choices[0]).strip().lower()
            if value not in choices:
                raise ValueError(f"{path}: [{section}] {key} = {value} is not one of {', '.join(choices)}")
            project[key] = value
        found[name] = project
    return found


def save(path, projects):
    """Write the list whole."""
    lines = ["# The projects visor knows. Visor writes this file: change a project through the",
             "# note named after it in its folder, and make one with a `New project:` note.", ""]
    for name in sorted(projects):
        project = projects[name]
        lines.append(f"[project {name}]")
        lines.append(("folder = " if project["folder"] else "source = ") + project["source"])
        for key in ("tests", "model", "tools") + tuple(CHOICES) + tuple(REACH) + (retention.KEY,):
            if project.get(key):
                lines.append(f"{key} = {project[key]}")
        if project.get("private") == "yes":
            lines.append("private = yes")
        lines.append("")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    os.replace(tmp, path)


def own_model(project, models):
    """The project's own model, or DEFAULT: also when it names one visor no longer has."""
    return project["model"] if project["model"] in models else DEFAULT


def panel(name, project, models, default_model, remote="", problems=(), changes=()):
    """The project's own note, whole."""
    lines = [f"# {name}", ""]
    if project["folder"]:
        lines += ["A folder project: its files are in this folder. Visor adds what it writes beside them as "
                  "drafts, and never changes or deletes a file of yours.", ""]
    else:
        lines += [f"A repository, kept on the server at `{project['source']}`"
                  + (f", from `{remote}`" if remote else "") + ". A build's work goes to a branch of its own, or the "
                  "one its note names, with a pull request; never to `main`.", ""]
    lines += ["Below are the project's settings. Tick the box you want in a group, or tick or untick one on its own: visor reads this note about "
              "a minute after you stop editing it, clears the earlier tick for you, and lists what changed at "
              "the bottom. A line in a task note overrides the setting here, for that note alone.", ""]
    if problems:
        lines += ["> [!warning] Visor could not read all of this, and kept what was set before"]
        lines += [f"> - {problem}" for problem in problems] + [""]
    lines += settings.group("Model", [DEFAULT] + list(models), own_model(project, models),
                            {DEFAULT: f"the default model in VISOR.md, now {default_model or 'none'}"}) + [""]
    for key in CHOICES:
        if key == "web":
            # On or off: one box; then what else a run may reach, as lines.
            lines += [settings.toggle("Web", project[key] == "yes", NOTES[key]["yes"]), ""]
            for reach in REACH:
                lines += network.shown(reach, project.get(reach))
        else:
            lines += settings.group(key.capitalize(), CHOICES[key], project[key], NOTES[key]) + [""]
    lines += [f"Tools: {project.get('tools') or ''}".rstrip(), "",
              "The tools every round on this project is given, each a note in `tools/`: `Tools: godot`, several with "
              "commas. A task note's own `Tools:` line takes their place, and `Tools: none` there gives it none. "
              "Left empty, none.", ""]
    if project["folder"]:
        pass
    else:
        lines += ["Tests: " + (f"`{project['tests']}`" if project["tests"] else ""),
                  "", "The command that runs the project's tests, from the repository's top folder, inside the "
                  "sandbox: before and after every build. Left empty, visor looks for one the first time it "
                  "builds (pytest, unittest, npm, cargo, go or make) and writes here what it found. A tool with tests of "
                  "its own, on the `Tools:` line above (`godot`, for a Godot project's GUT suite), stands in for "
                  "one. "
                  "`Tests: none` builds without tests, and then nothing checks a build.", ""]
    lines += [f"{retention.LINE}: {project.get(retention.KEY) or ''}".rstrip(), "",
              "How long the logs of this project's notes are kept after each note's last run, in days: their "
              "live logs in `logs/`, and the record of each run on the server. Left empty, `VISOR.md`'s. A "
              "note's own line wins. Visor clears them nightly; a note, its answers and what it made are never "
              "deleted.", ""]
    lines += [settings.toggle(PRIVATE, project.get("private") == "yes", PRIVATE_SAID), ""]
    lines += [settings.toggle(DELETE, False, DELETE_SAID[project["folder"]]), ""]
    lines += [CHANGES, ""] + (list(changes)[-KEPT_CHANGES:] or ["Nothing yet."]) + [""]
    return "\n".join(lines)


def delete_asked(text):
    """Whether a project's own note has its Delete box ticked."""
    return settings.toggles(text.partition("\n" + CHANGES)[0], (DELETE,)).get(DELETE.lower(), False)


def read_panel(text, project, models):
    """What a project's note says now: (settings that differ from the project's, problems, the
    changes already listed in it). Only settings the note still shows are read; one it no
    longer shows keeps its value."""
    top, _, listed = text.partition("\n" + CHANGES)
    choices = dict(CHOICES, model=(DEFAULT,) + tuple(models))
    standing = dict(project, model=own_model(project, models), private=project.get("private") or "no")
    wanted, problems = {}, []
    for entry in settings.scan(top, tuple(choices) + ("tests", "tools", retention.KEY) + tuple(REACH))[0]:
        # A link read as the name of what it points to, `Model: [[gemma]]` (settings.named).
        key, written = entry["key"], settings.named(entry["value"])
        boxes = None if entry["boxes"] is None else [(on, settings.named(c).strip()) for on, c in entry["boxes"]]
        if key == retention.KEY:
            value = written.strip()
            if retention.problem(value):
                problems.append(f"{retention.problem(value)}. Kept: {project.get(key) or 'empty'}.")
            elif boxes is None:
                wanted[key] = value
            continue
        if key == "tests":
            if not project["folder"] and boxes is None:
                wanted[key] = written.strip().strip("`").strip()
            continue
        if key == "tools":
            if boxes is None:
                wanted[key] = ", ".join(settings.named(n).strip() for n in re.split(r"[,;]+", written)
                                        if settings.named(n).strip())
            continue
        if key in REACH:
            value = written.strip().strip("`").strip()
            problem = network.problem(key, value)
            if problem:
                problems.append(f"{problem} Kept: {project.get(key) or 'none'}.")
            elif boxes is None:
                wanted[key] = value
            continue
        if boxes is None:
            value, problem = written.strip().lower(), None   # typed as a line: `Web: yes`
        else:
            value, problem = settings.choose(boxes, standing[key], unticking=True)
        if problem:
            problems.append(f"Under `{key.capitalize()}`, {problem}. Kept: {standing[key]}.")
        elif (value or "").lower() not in choices[key]:
            problems.append(f"Under `{key.capitalize()}`, `{value}` is not one of {', '.join(choices[key])}. "
                            f"Kept: {standing[key]}.")
        else:
            wanted[key] = value.lower()
    for key, on in settings.toggles(top, ("Web", PRIVATE)).items():
        # The box, unless the same setting is also typed as a line, `Web: yes`, and that is the change.
        if wanted.get(key, standing.get(key)) == standing.get(key):
            wanted[key] = "yes" if on else "no"
    # In the note's own order, whichever way each was read.
    order = ["model"] + list(CHOICES) + list(REACH) + ["tools", "tests", retention.KEY, "private"]
    changed = {key: wanted[key] for key in sorted(wanted, key=lambda k: order.index(k) if k in order else len(order))
               if wanted[key] != (standing.get(key) or "")}
    earlier = [line for line in listed.splitlines() if re.match(r"^- \d{4}-", line)]
    return changed, problems, earlier
