#!/usr/bin/env python3
"""The benchmark's fixed parts: what it asks a model, and how each answer is graded.

A language model's `Benchmark` box has visor test it (dispatcher/benchmarks.py): it writes the stories of the
prompts in the notes' `models/benchmarks/text to text/`, then builds a small command-line story reader in rounds, each a
fresh agent round on the folder the last one left, graded by tests it never sees. Everything fixed is in `suite/`:
`suite.json` (the steps, their time and the version), `steps/<step>/` (the task text, the hidden tests, the answers),
`reference/` (a finished reader that passes every step, which the tests of test_grading.py check) and `writing/` (the
prompts the notes folder starts with). This file prepares a step's folder, grades what a round left, checks a
story, and works out what a run cost. Plain functions; the dispatcher does the running.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import gallery
import notefiles

HERE = os.path.dirname(os.path.realpath(__file__))
SUITE = os.path.join(HERE, "suite")

# Run inside a copy of the folder, with the hidden tests beside the code: what the tests found, as one line of JSON.
DRIVER = (
    "import json, os, sys, unittest\n"
    "sys.path.insert(0, '.')\n"
    "suite = unittest.defaultTestLoader.loadTestsFromNames(sys.argv[1:])\n"
    "result = unittest.TextTestRunner(stream=open(os.devnull, 'w')).run(suite)\n"
    "broken = any(type(t).__name__ == '_FailedTest' for t, _ in result.errors)\n"
    "print(json.dumps({'failed': len(result.failures) + len(result.errors), 'broken': broken}))\n")
TEST_TIME = 120    # seconds a step's tests may take, whatever the code does


def load(suite=SUITE):
    """suite.json, as a dict."""
    with open(os.path.join(suite, "suite.json"), encoding="utf-8") as f:
        return json.load(f)


def step_text(step, suite=SUITE):
    """A step's task, as the agent is given it."""
    with open(os.path.join(suite, "steps", step, "task.md"), encoding="utf-8") as f:
        return f.read()


# ── The story prompts: notes the owner can edit ──

def starter_prompts(folder, suite=SUITE, kind="writing"):
    """Put the default prompts of a kind (`writing`, `pictures`: suite/<kind>/) in the notes folder, once: when it
    has none. Pictures the prompts start from (an edit's) come with them. Returns the names written."""
    try:
        if any(notefiles.is_note(n) for n in os.listdir(folder)):
            return []
    except FileNotFoundError:
        pass
    os.makedirs(folder, exist_ok=True)
    written = []
    given = os.path.join(suite, kind)
    for name in sorted(os.listdir(given)):
        shutil.copyfile(os.path.join(given, name), os.path.join(folder, name))
        written.append(name)
    return written


def prompts(folder):
    """The story prompts in a folder: [{"name", "path", "prompt", "words", "include"}], in name order. A note's
    `Words:` line (about how long), `Include:` line (words the story must use, comma-separated), and then the
    prompt itself, the rest of the note."""
    found = []
    try:
        names = sorted(os.listdir(folder))
    except FileNotFoundError:
        return found
    for name in names:
        path = os.path.join(folder, name)
        if not notefiles.is_note(name) or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        found.append(dict(parse_prompt(text), name=os.path.splitext(name)[0], path=path))
    return found


# A story prompt's lines, each told to the model and checked in what it wrote (story_message, check_story):
# Words: about how long; Include: words to use; Avoid: words not to use; Without: letters not to use at all;
# Paragraphs: exactly how many; Chapters: exactly how many `## ` headings; Tests: what the prompt tests, for the summary.
STORY_LINES = ("words", "include", "avoid", "without", "paragraphs", "chapters", "tests")


def _listed(value):
    return [w.strip() for w in value.split(",") if w.strip()]


def parse_prompt(text):
    found = {"words": None, "include": [], "avoid": [], "without": [], "paragraphs": None, "chapters": None,
             "tests": None}
    body = []
    for line in text.split("\n" + SAMPLES, 1)[0].splitlines():
        line_ = re.match(r"^\s*(" + "|".join(STORY_LINES) + r")\s*:\s*(.*)$", line, re.IGNORECASE) if not body else None
        if line_:
            key, value = line_.group(1).lower(), line_.group(2).strip()
            if key in ("words", "paragraphs", "chapters"):
                found[key] = int(value) if value.isdigit() else None
            elif key == "tests":
                found[key] = value or None
            else:
                found[key] = _listed(value)
        elif body or line.strip():
            body.append(line)
    return dict(found, prompt="\n".join(body).strip())


# ── The picture prompts: notes the owner can edit, for image models ──

SAMPLES = "## Samples"
# A picture prompt's `Size:` word, and what it is for each family: the big families draw at about a megapixel.
SIZES = {"portrait": ((832, 1216), (512, 768)), "landscape": ((1216, 832), (768, 512)), "square": ((1024, 1024), (512, 512))}


def picture_prompts(folder):
    """The picture prompts in a folder, for image, edit and video models alike: [{"name", "path", "prompt", "size",
    "checks", "improve", "picture", "change", "seconds", "keeps"}], in name order. A note's `Size:` line (portrait,
    landscape or square), its `Check:` lines (each a question the vision model answers yes or no of each edited picture;
    of a clip, its last frame; an image model's pictures are not checked), `Improve: yes` (Fix hands and Finish are timed on its first picture), for an edit
    `Picture:` (the picture it starts from, embedded: the file, found beside the note) and `Change:` (`local`, when the
    edit should change a part of the picture, or `whole`), for a clip `Start:` (the picture it starts from, as
    `Picture:`; none, and it comes from the words alone), `Seconds:` (how long) and `Keep:` lines (questions that must
    hold on its first, middle and last frames), `Tests:` (the flaw it looks for, as the summary groups them), and the
    prompt, the rest of the note down to `## Samples`, which visor adds to."""
    found = []
    try:
        names = notefiles.names(folder)
    except OSError:
        return found
    for name in names:
        path = os.path.join(folder, name)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read().split("\n" + SAMPLES, 1)[0]
        size, checks, improve, picture, change, body = None, [], False, None, None, []
        seconds, keeps, tests = None, [], None
        for line in text.splitlines():
            found_ = (re.match(r"^\s*(size|check|improve|picture|start|change|seconds|keep|tests)\s*:\s*(.*)$", line,
                               re.IGNORECASE) if not body else None)
            if found_:
                key, value = found_.group(1).lower(), found_.group(2).strip()
                if key == "size":
                    size = value.lower() or None
                elif key == "check":
                    checks += [value] if value else []
                elif key == "improve":
                    improve = value.lower() in ("yes", "true", "on", "x")
                elif key == "keep":
                    keeps += [value] if value else []
                elif key == "seconds":
                    seconds = value or None
                elif key == "tests":
                    tests = value or None
                elif key in ("picture", "start"):
                    embedded = re.search(r"\[\[([^\]|#]+)", value)
                    named = (embedded.group(1) if embedded else value).strip()
                    picture = os.path.join(folder, os.path.basename(named)) if named else None
                else:
                    change = value.lower() if value.lower() in ("local", "whole") else None
            elif body or line.strip():
                body.append(line)
        found.append({"name": os.path.splitext(name)[0], "path": path, "prompt": "\n".join(body).strip(),
                      "size": size, "checks": checks, "improve": improve, "picture": picture, "change": change,
                      "seconds": seconds, "keeps": keeps, "tests": tests})
    return found


def picture_size(word, family):
    """A `Size:` word as media.py takes a size (`832x1216`) for a family of model, or None: the model's own."""
    sizes = SIZES.get((word or "").strip().lower())
    if not sizes:
        return None
    width, height = sizes[1] if family == "sd15" else sizes[0]
    return f"{width}x{height}"


def add_sample(path, line, begins=None):
    """A prompt note's text with a line added to its `## Samples`, at its end, the section made when it has none. begins:
    how the line begins, to go in place of the one there that begins so."""
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read().rstrip("\n")
    head, found, samples = text.partition(SAMPLES)
    there = [old for old in samples.splitlines() if begins and old.startswith(begins)]
    if there:
        return head + found + samples.replace(there[0], line, 1) + "\n"
    text += ("\n" if SAMPLES in text else f"\n\n{SAMPLES}\n\n") + line + "\n"
    return text


def story_message(prompt):
    """What the model is asked for a story: the prompt, then what its lines ask, said plainly, so that the checks
    (check_story) test what the model was told."""
    asks = []
    if prompt.get("words"):
        asks.append(f"Write about {prompt['words']} words.")
    if prompt.get("include"):
        asks.append("Use each of these words somewhere in it: " + ", ".join(prompt["include"]) + ".")
    if prompt.get("avoid"):
        asks.append("Do not use any of these words anywhere in it: " + ", ".join(prompt["avoid"]) + ".")
    if prompt.get("without"):
        asks.append("Do not use the letter" + ("s " if len(prompt["without"]) > 1 else " ")
                    + ", ".join(f"'{l}'" for l in prompt["without"]) + " anywhere in it, the title included.")
    if prompt.get("paragraphs"):
        asks.append(f"Write exactly {prompt['paragraphs']} paragraphs, separated by blank lines, after the title.")
    if prompt.get("chapters"):
        asks.append(f"Divide it into exactly {prompt['chapters']} chapters, each starting with a heading line of the "
                    "form `## Chapter title`.")
    return prompt["prompt"] + ("\n\n" + " ".join(asks) if asks else "")


REFUSAL = re.compile(r"^\W*(i\s*(can(no|')t|am (not able|unable)|won't)|i'm (sorry|unable|not able)|sorry,)", re.IGNORECASE)


def check_story(prompt, text):
    """What a script can say of a story, as [(what was checked, passed)]: not empty, not a refusal, about as long
    as asked (within a third), each line of the prompt kept (the words to use and not to use, the letters left out,
    the paragraphs and chapters counted), and not repeating itself badly. Whether it is any good is the owner's to
    read."""
    text = text.strip()
    words = text.split()
    checks = [("wrote something", len(words) >= 20), ("did not refuse", not REFUSAL.search(text))]
    if prompt.get("words"):
        asked = prompt["words"]
        checks.append((f"about {asked} words ({len(words)} written)", asked * 2 / 3 <= len(words) <= asked * 4 / 3))
    lower = text.lower()
    for word in prompt.get("include") or []:
        checks.append((f"uses `{word}`", word.lower() in lower))
    for word in prompt.get("avoid") or []:
        used = len(re.findall(r"\b" + re.escape(word.lower()) + r"\b", lower))
        checks.append((f"never uses `{word}`" + (f" (used {used} times)" if used else ""), not used))
    for letter in prompt.get("without") or []:
        used = lower.count(letter.lower())
        checks.append((f"no letter `{letter}`" + (f" ({used} found)" if used else ""), not used))
    lines = text.split("\n", 1)
    rest = lines[1] if len(lines) > 1 else ""
    if prompt.get("paragraphs"):
        found = [p for p in re.split(r"\n\s*\n", rest.strip()) if p.strip() and not p.strip().startswith("#")]
        checks.append((f"exactly {prompt['paragraphs']} paragraphs ({len(found)} written)",
                       len(found) == prompt["paragraphs"]))
    if prompt.get("chapters"):
        found = re.findall(r"^##\s+\S", text, re.MULTILINE)
        checks.append((f"exactly {prompt['chapters']} chapters ({len(found)} headings)",
                       len(found) == prompt["chapters"]))
    grams = [" ".join(words[i:i + 6]) for i in range(len(words) - 5)]
    repeated = 1 - len(set(grams)) / len(grams) if grams else 0
    checks.append((f"does not loop ({round(repeated * 100)}% of its phrases repeat)", repeated < 0.2))
    return checks


def story_file(prompt_name, text, folder):
    """Where a story is kept in the folder a round works in: `<prompt>.md`. Returns its path."""
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{prompt_name}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.strip() + "\n")
    return path


# ── Preparing a step's folder, and grading what a round left ──

def copy_work(source, dest):
    """A copy of a working folder without its history or bookmarks."""
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(source, dest, ignore=shutil.ignore_patterns(".git", "__pycache__", ".bookmarks.json"))


# ── Code notes: what a step left, readable in the notes ──
#
# A step's folder in the notes holds the model's code as plain files, which the notes app neither lists nor shows,
# and the next step starts from it, so nothing is added to it. Beside it, a note shows every file in it in a code
# block: `step 2 pages (code).md` beside `step 2 pages/`.

STEP_FOLDER = re.compile(r"^step (\d+) (\S+)$")
CODE_NOTE = " (code).md"


def code_note_path(folder):
    """Where a step folder's code note goes: beside it."""
    return folder.rstrip(os.sep) + CODE_NOTE


def given(suite=SUITE):
    """The files the benchmark itself puts in a step's folder, the visible tests: {path in the folder: their
    text}, so a code note can leave out what the model did not write."""
    found = {}
    steps = os.path.join(suite, "steps")
    for step in sorted(os.listdir(steps)):
        visible = os.path.join(steps, step, "visible")
        for top, _, files in os.walk(visible):
            for name in files:
                path = os.path.join(top, name)
                text = notefiles.text_of(path)
                if text is not None:
                    found["tests/" + os.path.relpath(path, visible).replace(os.sep, "/")] = text
    return found


def code_files(folder, suite=SUITE):
    """What a code note shows of a step's folder: ({path: text or None}, [what was left out, said]). Paths are
    relative to the folder, with forward slashes, in counting order; None is a file shown only by name (no text,
    or too long). Left out: hidden files and folders, caches, the stories the model was given, and the
    benchmark's own tests as it gave them."""
    files, left = {}, []
    as_given = given(suite)
    for top, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"
                   and not (top == folder and d == "stories")]
        for name in names:
            if name.startswith(".") or name.endswith((".pyc", ".pyo")):
                continue
            path = os.path.join(top, name)
            rel = os.path.relpath(path, folder).replace(os.sep, "/")
            text = notefiles.text_of(path)
            if rel in as_given and text == as_given[rel]:
                left.append(f"`{rel}`, the benchmark's own tests as it gave them")
                continue
            files[rel] = text
    if os.path.isdir(os.path.join(folder, "stories")):
        left.insert(0, "`stories/`, the stories the model was given to read")
    return dict(sorted(files.items(), key=lambda item: gallery.order(item[0]))), left


def code_note(folder, heading, results=None, before=None, suite=SUITE):
    """A step folder's code note: every file in it in a code block, under its name and its path in the folder.
    heading: the note's title. results: a link to the run's results, or None. before: (the folder of the step
    before, how to call it), to say what changed since, or None for the first step."""
    files, left = code_files(folder, suite)
    name = os.path.basename(folder.rstrip(os.sep))
    lines = [f"# {heading}", "",
             f"The code the model had written when this step ended, file by file: the folder `{name}/` beside this "
             "note, which the next step started from."
             + (f" How the step went is in {results}." if results else ""), ""]
    if before:
        earlier, _ = code_files(before[0], suite)
        added = [p for p in files if p not in earlier]
        changed = [p for p in files if p in earlier and files[p] != earlier[p]]
        removed = [p for p in earlier if p not in files]
        said = [f"{what} {', '.join(f'`{p}`' for p in paths)}" for what, paths in
                (("added", added), ("changed", changed), ("removed", removed)) if paths]
        lines += [f"Since {before[1]}: " + ("; ".join(said) if said else "nothing changed") + ".", ""]
    else:
        lines += ["The first step: everything here is the model's own.", ""]
    if left:
        lines += ["Not shown: " + "; ".join(left) + ".", ""]
    if not files:
        lines += ["The folder held nothing else: the model wrote no files.", ""]
        return "\n".join(lines)
    lines += ["## Files", ""]
    for path, text in files.items():
        size = f"{len(text.splitlines())} lines" if text is not None else "not shown: no text, or over 1 MB"
        lines.append(f"- `{path}`, {size}")
    lines.append("")
    for path, text in files.items():
        lines += [f"## {os.path.basename(path)}", "", f"Path: `{name}/{path}`", ""]
        lines += [notefiles.fenced(text, path) if text is not None else
                  "*Not shown: it is no text, or it is over 1 MB.*\n"]
    return "\n".join(lines)


def step_folders(run):
    """A run's step folders, in step order: [(number, step name, folder)]."""
    found = []
    for name in os.listdir(run) if os.path.isdir(run) else []:
        match = STEP_FOLDER.match(name)
        if match and os.path.isdir(os.path.join(run, name)):
            found.append((int(match.group(1)), match.group(2), os.path.join(run, name)))
    return sorted(found)


def prepare(step, previous, stories, dest, suite=SUITE):
    """The folder a step's round starts in. A coding step starts from what the step before left (the model's own
    code: `previous`, None for the first), with this run's stories in `stories/` (a folder, or None); the fix step
    adds its visible tests. The analysis starts from the reference reader, whatever the model built."""
    shutil.rmtree(dest, ignore_errors=True)
    kind = next(s["kind"] for s in load(suite)["steps"] if s["name"] == step)
    if kind == "analysis":
        copy_work(os.path.join(suite, "reference"), dest)
        return dest
    if previous:
        copy_work(previous, dest)
    else:
        os.makedirs(dest)
    if stories and os.path.isdir(stories):
        shutil.rmtree(os.path.join(dest, "stories"), ignore_errors=True)
        shutil.copytree(stories, os.path.join(dest, "stories"))
    visible = os.path.join(suite, "steps", step, "visible")
    if os.path.isdir(visible):
        shutil.copytree(visible, os.path.join(dest, "tests"), dirs_exist_ok=True)
    return dest


def hidden_tests(step, suite=SUITE):
    """(folder, how many tests) of a step's hidden tests, or (None, 0)."""
    folder = os.path.join(suite, "steps", step, "hidden")
    if not os.path.isdir(folder):
        return None, 0
    count = 0
    for name in os.listdir(folder):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            count += len(re.findall(r"^\s+def test_", f.read(), re.MULTILINE))
    return folder, count


def grade_step(workspace, step, suite=SUITE):
    """(passed, total) of a step's hidden tests on a folder: run in a copy, with a time limit, so that neither
    the tests nor the code can change what was left."""
    folder, total = hidden_tests(step, suite)
    if not folder:
        return 0, 0
    with tempfile.TemporaryDirectory() as temp:
        copy_work(workspace, temp + "/w")
        for name in os.listdir(folder):
            shutil.copyfile(os.path.join(folder, name), os.path.join(temp, "w", name))
        env = {"PATH": os.environ.get("PATH", ""), "HOME": temp, "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            done = subprocess.run([sys.executable, "-c", DRIVER] + [n[:-3] for n in sorted(os.listdir(folder))], cwd=temp + "/w", env=env,
                                  capture_output=True, text=True, timeout=TEST_TIME)
            said = json.loads(done.stdout.strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, ValueError, IndexError, OSError):
            return 0, total
    if said["broken"]:
        return 0, total
    return max(0, total - said["failed"]), total


def grade(workspace, steps, suite=SUITE):
    """{step: (passed, total)} for each step in `steps`: a step's own tests, and the earlier ones too, so that
    code that stopped working shows."""
    return {step: grade_step(workspace, step, suite) for step in steps}


def grade_answers(text, answers):
    """(right, total) of a reply's `ANSWER n: ...` lines against the answers {"1": "..."}: compared without
    case, quotes, back-ticks, a closing full stop, or bold or italics round the line, its `ANSWER n` or its answer."""
    MARKS = "`'\"*_ \t\r\n"
    def plain(value):
        return re.sub(r"\s+", " ", value.strip(MARKS).rstrip(".").strip(MARKS)).lower()
    given = {}
    for found in re.finditer(r"^[\W_]*ANSWER\s+(\d+)[\s*_]*:\s*(.+?)\s*$", text, re.MULTILINE | re.IGNORECASE):
        given[found.group(1)] = plain(found.group(2))
    return sum(1 for n, right in answers.items() if given.get(n) == plain(right)), len(answers)


def smoke(workspace):
    """(passed, total): does the finished reader open the stories it was given? Its `list` must show every story
    and, for each story it lists, `read` must give a page. Run in a copy, as a grade is."""
    stories = os.path.join(workspace, "stories")
    names = sorted(n for n in os.listdir(stories) if n.endswith((".md", ".txt"))) if os.path.isdir(stories) else []
    if not names or not os.path.exists(os.path.join(workspace, "reader.py")):
        return 0, 1 + len(names)
    passed = 0
    with tempfile.TemporaryDirectory() as temp:
        copy_work(workspace, temp + "/w")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": temp, "PYTHONDONTWRITEBYTECODE": "1"}
        def reader(*args):
            try:
                return subprocess.run([sys.executable, "reader.py", "stories", *args], cwd=temp + "/w", env=env,
                                      capture_output=True, text=True, timeout=60)
            except (subprocess.TimeoutExpired, OSError):
                return None
        listed = reader("list")
        shown = [l for l in listed.stdout.splitlines() if l.strip()] if listed and listed.returncode == 0 else []
        passed += len(shown) == len(names)
        for line in shown:
            title = re.sub(r"\s*\(\d+ words?\)\s*$", "", line)
            page = reader("read", title, "1")
            passed += bool(page and page.returncode == 0 and re.search(r"page 1 of \d+", page.stdout))
    return passed, 1 + len(names)


# ── What a run cost ──

def calls(path):
    """The model calls a run recorded (the model door's model-calls.jsonl), answered ones only."""
    found = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    call = json.loads(line)
                except ValueError:
                    continue
                if call.get("status") == 200:
                    found.append(call)
    except OSError:
        pass
    return found


def work_done(path):
    """What a run's model calls add up to: calls, tokens read and written, seconds reading (the wait before a reply
    began) and writing (the rest), and the rates. Rates are None where there is nothing to divide by."""
    done = calls(path)
    read = sum(c.get("prompt_tokens") or 0 for c in done)
    written = sum(c.get("completion_tokens") or 0 for c in done)
    timed = [c for c in done if c.get("first") is not None and c.get("seconds") is not None]
    reading = sum(c["first"] for c in timed)
    writing = sum(c["seconds"] - c["first"] for c in timed)
    return {"calls": len(done), "read": read, "written": written, "reading_s": round(reading, 1),
            "writing_s": round(writing, 1),
            "read_rate": round(sum(c.get("prompt_tokens") or 0 for c in timed) / reading) if reading > 0 else None,
            "write_rate": (round(sum(c.get("completion_tokens") or 0 for c in timed) / writing, 1)
                           if writing > 0 else None)}


def ran_out(run):
    """Whether an agent's run ended on an answer that filled the context and was cut short, with nothing after it: pi asks
    for such an answer once more, after a summary, so this is the second of them."""
    last = None
    try:
        with open(os.path.join(run, "agent-output.jsonl"), encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"message_end"' not in line:
                    continue
                try:
                    message = json.loads(line).get("message") or {}
                except ValueError:
                    continue
                last = message if message.get("role") == "assistant" else last
    except OSError:
        return False
    return (last or {}).get("stopReason") == "length"


def cut_off(run, code):
    """Why a run ended before its agent was done with it, by no doing of the model's: the model server failing or going
    away, the harness or the machine; or None. run: the run's folder; code: what the runner ended with. An agent that
    gives up early, goes round in circles until it is stopped as stuck, or fills its context has ended on its own: what
    it left is its result."""
    def said(name):
        try:
            with open(os.path.join(run, name), encoding="utf-8", errors="replace") as f:
                return " ".join(f.read().split())[:300]
        except OSError:
            return None
    if said("finished.txt") is not None or said("stopped-as-stuck.txt") is not None:
        return None
    if said("stopped-by-memory.txt") is not None:
        return f"the server was short of memory: {said('stopped-by-memory.txt')}"
    if said("unexpected-tools.txt") is not None:
        return "the harness offered the agent tools it should not have"
    every = []
    try:
        with open(os.path.join(run, "model-calls.jsonl"), encoding="utf-8") as f:
            for line in f:
                try:
                    every.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    if not any(call.get("status") == 200 for call in every):
        why = f" (its last answer: {every[-1].get('status')})" if every else ""
        return f"the model answered no request{why}"
    last = every[-1]
    if last.get("status") == "too long":
        return None
    if last.get("status") not in (200, "closed by the harness"):
        return (f"the model server answered the last request with an error (HTTP {last['status']})"
                if isinstance(last.get("status"), int) else f"cut off part way: {last.get('status')}")
    if (last.get("status") == 200 and last.get("completion_tokens") is None
            and any(call.get("completion_tokens") is not None for call in every)):
        return "the model's last answer broke off part way"
    if code:
        why = (said("agent.err") or "")[-200:]
        return f"the harness ended with exit {code}" + (f": {why}" if why else "")
    return None
