#!/usr/bin/env python3
"""A benchmark's results note, `results.md`: what the owner writes and ticks in it, and what can be read back from it.

Visor writes the note whole, again and again (dispatcher/benchmark_runs.py), from the record it keeps of the benchmark.
Three things in it are the owner's, and are read from it before each writing: the two boxes at its top (MAKE, FREEZE),
what stands under NOTES down to NOTES_END, and where its links to pictures, clips and stories lead, which the notes app
changes when one is moved.

A benchmark finished before visor kept those records has only its note: read_old reads one back into what it was
written from, so that it can be added to like any other. Plain functions; nothing here touches a file.
"""

import re
import time

import settings

MAKE, FREEZE = "Make them now", "Freeze Benchmark"
FREEZE_SAID = ("visor finishes what it is making now, then does nothing more for this benchmark by itself until this "
               "is unticked")
NOTES = "## Notes"
NOTES_END = "*(Your notes end here. Visor rewrites everything else on this page.)*"
_NOTES_END = re.compile(r"^\*\(Your notes end here\b.*$", re.MULTILINE)
STAMP = r"\d{4}-\d{2}-\d{2} \d{2}\.\d{2}(?: \(\d+\))?"
TITLE = re.compile(rf"\A# Benchmark of (.+), ({STAMP})[ \t]*$", re.MULTILINE)
# The first line of what visor writes under the notes, for a note whose NOTES_END was taken out.
_BODY = re.compile(r"^(?:Pictures suite|Suite) version ", re.MULTILINE)
# The first line a benchmark not over had, before it could be frozen.
_NOT_OVER = re.compile(r"^\*\*(Running|Waiting|Cancelled)\b.*$", re.MULTILINE)
VERSIONS = {"As written": "written", "Rewritten": "rewritten", "As written, fast": "fast", "Rewritten, fast": "rewritten fast"}
_VERSION = re.compile(r"^\*\*(As written, fast|As written|Rewritten, fast|Rewritten)\*\*(?:, seeds? ([\d, and]+))?: (.*)$")
_IMPROVED = re.compile(r"^\*\*(Fix hands|Finish)\*\* on the first picture as written(.*)$")
_PARTS = {"Fix hands": "hands", "Finish": "finish"}
_EMBED = re.compile(r"!\[\[([^\]|#]+)[^\]]*\]\]|!\[[^\]]*\]\(<?([^)>]+)>?\)")
_STORY = re.compile(r"^(?:\[\[([^\]|#]+)[^\]]*\]\]|\[the story\]\(<?([^)>]+)>?\)), \d+ words\. ")
_STILLS = re.compile(r"^Seed (\d+), first, middle and last frames: ")
# The headings of a picture benchmark's note that are no prompt's.
_NO_PROMPT = ("In all", "By what it tests", "Notes")


# ── The top: what visor says, the boxes, the owner's notes ──

def top(name, stamp, said, make, frozen, notes):
    """The note down to where what visor alone writes begins. said: where the benchmark stands, a paragraph. make:
    whether there is anything to make now, and so a box to ask for it."""
    lines = [f"# Benchmark of {name}, {stamp}", "", said, ""]
    lines += [f"- [ ] {MAKE}"] if make else []
    lines += [settings.toggle(FREEZE, frozen, FREEZE_SAID), "", NOTES, ""]
    return lines + ([notes, ""] if notes else []) + [NOTES_END, ""]


def title(text):
    """(model, stamp) of a results note, or None: whatever its folder is called now, its first line says which it is."""
    found = TITLE.search(text)
    return (found.group(1), found.group(2)) if found else None


def read_top(text):
    """What the owner has put in a note: {"frozen": the box, or None when there is none, "make": whether that box is
    ticked, "notes": what stands under NOTES}."""
    end = _NOTES_END.search(text)
    body = end or _BODY.search(text)
    above = text[:body.start()] if body else text
    heading = re.search(rf"^{NOTES}[ \t]*$", above, re.MULTILINE)
    boxes = {}
    for box in re.finditer(rf"^\s*[-*+]\s+\[([ xX])\]\s+({MAKE}|{FREEZE})\b.*$", above[:heading.start()] if heading else above,
                           re.MULTILINE):
        boxes.setdefault(box.group(2), box)  # visor's own come first, whatever the owner writes after them
    # Without its heading, what stands between the boxes and the end is still the owner's.
    begin = (heading.end() if heading else max(b.end() for b in boxes.values()) if boxes and end else len(above))
    ticked = {name: box.group(1) != " " for name, box in boxes.items()}
    return {"frozen": ticked.get(FREEZE), "make": bool(ticked.get(MAKE)), "notes": above[begin:].strip("\n").rstrip()}


def unticked(text):
    """A note's text with every box at its top unticked: two that are then the same differ in ticks alone."""
    return re.sub(rf"^(\s*[-*+]\s+)\[[xX]\](\s+(?:{MAKE}|{FREEZE})\b)", r"\1[ ]\2", text, flags=re.MULTILINE)


# ── Said in it ──

def when(times):
    """When things were made, in their order: `2026-12-17 at 17:03, 17:04; 2027-03-01 at 09:12`."""
    days = []
    for made in times:
        if made is None:
            continue
        day, minute = time.strftime("%Y-%m-%d %H:%M", time.localtime(made)).split()
        if not days or days[-1][0] != day:
            days.append((day, []))
        if minute not in days[-1][1]:
            days[-1][1].append(minute)
    return "; ".join(f"{day} at {', '.join(minutes)}" for day, minutes in days)


def about(seconds):
    """How long something is likely to take, said as roughly as it is known."""
    if seconds < 90:
        return "about a minute"
    if seconds < 90 * 60:
        return f"about {round(seconds / 60)} minutes"
    if seconds < 48 * 3600:
        return f"about {seconds / 3600:.1f} hours".replace(".0 ", " ")
    return f"about {seconds / 86400:.1f} days".replace(".0 ", " ")


def seeds_said(seeds):
    return f"seed{'s' if len(seeds) > 1 else ''} " + ", ".join(map(str, seeds))


# ── Where its links lead ──

def _quoted(lines, i, said):
    """The prompt quoted from line i on, `said` being what follows its colon, over as many lines as it has: (the
    prompt, the seconds its rewriting took or None, the line after), or (None, None, i + 1) for none."""
    if not said.startswith("`"):
        return None, None, i + 1
    got = [said[1:]]
    while True:
        end = re.search(r"`(?: \(rewritten in ([\d.]+) s\))?$", got[-1])
        if end and (i + 1 >= len(lines) or not lines[i + 1].strip()):
            got[-1] = got[-1][:end.start()]
            return "\n".join(got), float(end.group(1)) if end.group(1) else None, i + 1
        i += 1
        if i >= len(lines):
            return None, None, i
        got.append(lines[i])


def _links(line):
    return [(wiki or plain).strip().replace("%20", " ") for wiki, plain in _EMBED.findall(line)]


def media_links(text):
    """Where a note's links to what was made lead now: {what (dispatcher/benchmark_runs.py's names for each thing: a
    picture's `<prompt>|<version>|<seed>`, a story's `story|<prompt>`, a clip's stills with `|stills` after it): the
    link, a list of them for stills}."""
    found, lines, i = {}, text.splitlines(), 0
    key = version = part = None
    seeds = []
    while i < len(lines):
        line = lines[i]
        heading = re.match(r"^##(#?) (.+?)\s*$", line)
        said = _VERSION.match(line)
        improved = _IMPROVED.match(line)
        stills = _STILLS.match(line)
        story = _STORY.match(line)
        if heading:
            key, version, part = None if heading.group(2) in _NO_PROMPT else heading.group(2), None, None
        elif key and said:
            version, part = VERSIONS[said.group(1)], None
            seeds = [int(n) for n in re.findall(r"\d+", said.group(2) or "")]
            _, _, i = _quoted(lines, i, said.group(3))
            continue
        elif key and improved:
            version, part = None, _PARTS[improved.group(1)]
        elif key and story:
            found[f"story|{key}"] = (story.group(1) or story.group(2)).strip().replace("%20", " ")
        elif key and version and stills:
            found[f"{key}|{version}|{stills.group(1)}|stills"] = _links(line)
        elif key and line.startswith("![") and part:
            found[f"{key}|{part}"], part = _links(line)[0], None
        elif key and line.startswith("![") and version:
            for n, link in zip(seeds or range(1, 100), _links(line)):
                found[f"{key}|{version}|{n}"] = link
        i += 1
    return found


# ── A note from before visor kept a record of each benchmark ──

def _numbers(said, unit):
    """`40.0 s, ?, 20.0 s` as [40.0, None, 20.0]."""
    return [None if part.strip() == "?" else float(part.strip()[:-len(unit)]) for part in said.split(",")]


def _why(lines, i, said):
    """An error that begins with `said` and goes on over the lines after i, to the next thing the note says: (it, the
    line after)."""
    got, i = [said], i + 1
    while i < len(lines) and not (re.match(r"^## |^Fix hands could not run: |^Finish could not run: |^Not drawn rewritten: "
                                           r"|^It is tried again after everything else\.", lines[i])
                                  or _VERSION.match(lines[i]) or _IMPROVED.match(lines[i])):
        got.append(lines[i])
        i += 1
    return "\n".join(got).strip(), i


def _marks(said):
    return [None if word == "?" else word in ("yes", "kept") for word in said.split(", ")]


def _question(line):
    """A line of the checks of what was made, `- Is it red? yes, no`: (the question, its marks), or None."""
    found = re.match(r"^- (.+?) ((?:yes|no|\?|kept|lost)(?:, (?:yes|no|\?|kept|lost))*)$", line)
    return (found.group(1), _marks(found.group(2))) if found else None


def _linked(said):
    return re.findall(r"\[\[[^\]|]+\|([^\]]+)\]\]", said) or [said.strip()]


def _read_old_pictures(text):
    state = {"rewrites": {}, "pictures": {}, "guide": None, "writer": None, "seer": None}
    head = text.split("\n## ", 1)[0]
    seer = re.search(r"The checks were answered by (.+?), a vision model", head)
    writer = re.search(r"Prompts were rewritten by (.+?), the Prompt writer", head)
    state["seer"] = _linked(seer.group(1))[0] if seer else None
    state["writer"] = _linked(writer.group(1))[-1] if writer else None
    decoding = re.search(r"decoding ([\d.]+) s of it", text)
    if "decoded with the server's full decoder" in head:
        state["decoder"] = "full"  # as they were for a while
    guides = re.findall(r"^> \[!quote\]- The prompt guide, as the Prompt writer was given it(?:, for (.+))?\n((?:>.*\n?)*)",
                        text, re.MULTILINE)
    guides = [(re.findall(r"`([^`]+)`", which), "\n".join(l[2:] for l in quoted.splitlines())) for which, quoted in guides]
    state["guide"] = guides[-1][1] if guides else "" if "nothing under `## Prompt guide`" in head else None
    lines, i, key, current = text.splitlines(), 0, None, None
    while i < len(lines):
        line = lines[i]
        heading = re.match(r"^## (.+?)\s*$", line)
        said, improved = _VERSION.match(line), _IMPROVED.match(line)
        failed = re.match(r"^(It could not be drawn|Fix hands could not run|Finish could not run): (.*)$", line)
        none = re.match(r"^Not drawn rewritten: (.*?)\.?$", line)
        if heading:
            key, current = None if heading.group(1) in _NO_PROMPT else heading.group(1), None
        elif not key:
            pass
        elif none:
            why, i = _why(lines, i, none.group(1))
            state["rewrites"][key] = {"text": None, "problem": why.rstrip(".")}
            continue
        elif said:
            prompt, took, i = _quoted(lines, i, said.group(3))
            if prompt is None:
                current = None  # it was still to come
                continue
            version = VERSIONS[said.group(1)]
            current = state["pictures"].setdefault(f"{key}|{version}", {"files": [], "text": prompt, "seconds": []})
            if version == "rewritten":
                guide = next((g for keys, g in guides if not keys or key in keys), None)
                state["rewrites"][key] = {"text": prompt, "problem": None, "seconds": took, "writer": state["writer"],
                                          "guide": guide}
            continue
        elif improved:
            took = re.search(r", ([\d.]+) s(?: \((.*?)\))?(?:; (checks passed: \d+ of \d+))?:$", improved.group(2))
            link = next((_links(l)[0] for l in lines[i + 1:i + 4] if l.startswith("![")), None)
            if took and link:
                state["pictures"].setdefault(f"{key}|improve", {})[_PARTS[improved.group(1)]] = {
                    "file": link, "seconds": float(took.group(1)), "said": "; ".join(filter(None, took.groups()[1:]))}
            i += 1
            while i < len(lines) and not re.match(r"^## |^\*\*F|^F", lines[i]):
                i += 1
            continue
        elif failed:
            why, i = _why(lines, i, failed.group(2))
            if failed.group(1) == "It could not be drawn":
                if current is not None:
                    current.update(error=why, before=current["files"], files=[])
            else:
                part = _PARTS[failed.group(1).replace(" could not run", "")]
                state["pictures"].setdefault(f"{key}|improve", {})[part] = {"error": why}
            continue
        elif current is not None:
            sizes = re.match(r"^(.+), (\S+) steps: ([^(;]+?)(?: \(sampling (.+?)\))?"
                             r"(?:; changed (.+?) of the picture \(meant to change (a part|the whole)\))?\.$", line)
            moved = re.match(r"^Movement (.+?); first to last (.+?); (\S+) s at (\S+) frames a second\.$", line)
            stills, asked = _STILLS.match(line), _question(line)
            if line.startswith("!["):
                current["files"] += _links(line)
            elif stills:
                current.setdefault("frames", []).append(_links(line))
            elif moved:
                current.update(movement=_numbers(moved.group(1), "%"), drift=_numbers(moved.group(2), "%"),
                               length=None if moved.group(3) == "None" else float(moved.group(3)),
                               fps=float(moved.group(4)) if "." in moved.group(4) else
                               int(moved.group(4)) if moved.group(4).isdigit() else None)
            elif sizes:
                current.update(size=sizes.group(1), steps=int(sizes.group(2)) if sizes.group(2).isdigit() else None,
                               seconds=_numbers(sizes.group(3), " s"),
                               sampling=_numbers(sizes.group(4), " s") if sizes.group(4) else [])
                current["decoding"] = [float(decoding.group(1)) if decoding else None] * len(current["sampling"])
                if sizes.group(5):
                    current.update(changed=_numbers(sizes.group(5), "%"),
                                   change="local" if sizes.group(6) == "a part" else "whole")
            elif asked:
                question, marks = asked
                kept = question.startswith("Throughout: ")
                names, answers = ("keep_questions", "keeps") if kept else ("questions", "checks")
                current.setdefault(names, []).append(question[len("Throughout: "):] if kept else question)
                rows = current.setdefault(answers, [[] for _ in marks])
                for row, mark in zip(rows, marks):
                    row.append(mark)
        i += 1
    return state


def _read_old_language(text):
    def thousands(said):
        return int(said.replace(",", ""))
    def score(said):
        return [int(n) for n in said.split("/")]
    state = {"stories": {}, "steps": {}, "speed": None}
    table = text.split("\n## Steps", 1)[-1].split("\n## ", 1)[0]
    for row in re.finditer(r"^\| (\S+) \| (\d+/\d+) \| (.+?) \| ([\d.]+) \| (.+?) \| (\d+) \| ([\d,]+) \| ([\d,]+) \|$", table,
                           re.MULTILINE):
        step, own, earlier, minutes, ended, calls, read, written = row.groups()
        limit = re.search(r"(\d+)-minute limit", ended)
        state["steps"][step] = {
            "own": score(own), "minutes": float(minutes), "finished": "`finish`" in ended, "snapshots": [],
            "graded": {step: score(own), **{s: score(n) for s, n in re.findall(r"(\S+) (\d+/\d+)", earlier)}},
            "work": {"calls": int(calls), "read": thousands(read), "written": thousands(written)},
            **({"limit": int(limit.group(1)), "hit_limit": True} if limit else {})}
    for step, curve in re.findall(r"^- (\S+): (\d+ min: .+?); at the end ", text, re.MULTILINE):
        if step in state["steps"]:
            state["steps"][step]["snapshots"] = [
                {"minute": int(m), "passed": int(p), "total": int(t), "read": int(r) * 1000, "written": int(w) * 1000}
                for m, p, t, r, w in re.findall(r"(\d+) min: (\d+)/(\d+) \((\d+)k read, (\d+)k written\)", curve)]
    speed = {}
    for row in re.finditer(r"^\| (cold|warm|again) \| ([\d.]+) s \| (\S+) tokens in ([\d.]+) s \| (\S+) tok/s "
                           r"\| (\S+) tokens in ([\d.]+) s \| (\S+) tok/s \|$", text, re.MULTILINE):
        label, load, read, read_s, read_rate, wrote, write_s, write_rate = row.groups()
        number = lambda said: None if said in ("?", "None") else float(said) if "." in said else int(said)
        speed[label] = {"load_s": float(load), "read_tokens": number(read), "read_s": float(read_s),
                        "read_rate": number(read_rate), "write_tokens": number(wrote), "write_s": float(write_s),
                        "write_rate": number(write_rate)}
    state["speed"] = speed if len(speed) == 3 else None
    smoke = re.search(r"^The finished reader opens its own stories: (\d+/\d+)\.$", text, re.MULTILINE)
    if smoke:
        state["smoke"] = score(smoke.group(1))
    answers = re.search(r"^## The analysis answers\n\n```\n(.*?)\n```\n\n## Stories", text, re.MULTILINE | re.DOTALL)
    if answers and "analysis" in state["steps"]:
        state["steps"]["analysis"]["said"] = answers.group(1)
    stories = text.split("\n## Stories\n", 1)[-1].split("\n## Code\n", 1)[0] if "\n## Stories\n" in text else ""
    for part in re.split(r"^### ", stories, flags=re.MULTILINE)[1:]:
        name, _, about_it = part.partition("\n")
        told = re.search(r"\[\[([^\]|]+)\|the story\]\], (\d+) words\. Loaded in ([\d.]+) s; read (\S+) tokens in ([\d.]+) s, "
                         r"wrote (\S+) in ([\d.]+) s\.", about_it)
        if not told:
            continue
        link, words, load, read, read_s, wrote, write_s = told.groups()
        thought = re.search(r"^It thought first: \[\[([^\]|]+)\|[^\]]+\]\], (\d+) words\.", about_it, re.MULTILINE)
        limit = re.search(r"^\*\*It stopped at `Max tokens` \((\d+)\)", about_it, re.MULTILINE)
        state["stories"][name.strip()] = {
            "file": link + ".md", "words": int(words), "load_s": float(load), "read_s": float(read_s),
            "write_s": float(write_s), "read_tokens": int(read) if read.isdigit() else None,
            "write_tokens": int(wrote) if wrote.isdigit() else None, "tests": None,
            "thinking": thought.group(1) + ".md" if thought else None, "thinking_words": int(thought.group(2)) if thought else 0,
            "ended": "length" if limit else "stop", "limit": int(limit.group(1)) if limit else None,
            "checks": [[what, on == "x"] for on, what in re.findall(r"^- \[([ x])\] (.+)$", about_it, re.MULTILINE)]}
    return state


def read_old(text, pictures):
    """A results note written before visor kept a record of each benchmark, as the state it was written from (as it was
    then: from_old brings it up to date), with `over`: whether the benchmark had ended, and `failed`: what stopped it
    early. None when it is no such note."""
    found = title(text)
    version = re.search(r"^(?:Pictures suite|Suite) version (\S+?),", text, re.MULTILINE)
    if not found or not version:
        return None
    state = _read_old_pictures(text) if pictures else _read_old_language(text)
    early = re.search(r"\*\*Stopped early: (.+?)\.\*\*", text, re.DOTALL)
    suite = version.group(1)
    return dict(state, model=found[0], stamp=found[1], suite=int(suite) if suite.isdigit() else suite,
                over=not _NOT_OVER.search(text), failed=early.group(1) if early else None)


# ── A state as visor kept it before every picture had a place of its own ──

# What an earlier visor said of what could not be made as things were: no failure, to try again as such.
_NO_PICTURE = "is not beside the prompt note"
_NO_REWRITE = ("no Prompt writer is chosen", "the model's note has no")
# And of a rewriting that failed, rather than one whose answer could not be used.
_NOT_ASKED = "the prompt writer could not be asked"


def from_old(old):
    """What an earlier visor kept of a benchmark (its state, or a note read by read_old) as it is kept now: what was
    made, one entry for each picture, apart from what failed."""
    new = {k: old[k] for k in ("model", "stamp", "suite", "seer", "guide", "writer", "decoder", "speed", "stories", "steps", "smoke",
                               "last") if old.get(k) is not None}
    new.update(failed={}, tries={})
    if "pictures" not in old:
        return dict(new, stories=new.get("stories") or {}, steps=new.get("steps") or {})
    new.update(pictures={}, improved={}, rewrites={}, waits={})
    written = {}
    for drawn, result in old["pictures"].items():
        key, version = drawn.rsplit("|", 1)
        if version == "improve":
            for part in ("hands", "finish"):
                made = result.get(part)
                if made and made.get("error"):
                    new["failed"][f"{key}|{part}"] = made["error"]
                elif made:
                    new["improved"].setdefault(key, {})[part] = made
            continue
        if version == "written":
            written[key] = result.get("text")
        files, error = result.get("files") or result.get("before") or [], result.get("error")
        def of(field, i):
            values = result.get(field) or []
            return values[i] if i < len(values) else None
        shots = []
        for i, path in enumerate(files):
            shot = {"seed": i + 1, "file": path.replace("\\", "/"), "text": result.get("text"), "tests": result.get("tests"),
                    "size": result.get("size"), "steps": result.get("steps"), "seconds": of("seconds", i),
                    "sampling": of("sampling", i), "decoding": of("decoding", i)}
            for field in ("frames", "movement", "drift", "changed"):
                if of(field, i) is not None:
                    shot[field] = of(field, i)
            shot.update({k: result[k] for k in ("length", "fps", "change") if result.get(k) is not None})
            for asked, answers in (("questions", "checks"), ("keep_questions", "keeps")):
                if any(mark is not None for mark in of(answers, i) or []):  # none said: it could not be asked
                    shot.update({asked: result.get(asked) or [], answers: of(answers, i), "seer": old.get("seer")})
            shots.append({k: v for k, v in shot.items() if v is not None})
        if shots:
            new["pictures"][drawn] = shots
        if error and _NO_PICTURE in error:
            new["waits"][key] = error
        elif error:
            new["failed"][f"{drawn}|{len(files) + 1}"] = error
    for key, rewrite in (old.get("rewrites") or {}).items():
        if rewrite.get("text"):
            kept = {k: v for k, v in rewrite.items() if k != "problem" and v is not None}
            new["rewrites"][key] = dict(kept, source=written.get(key))
        elif (rewrite.get("problem") or "").startswith(_NOT_ASKED):
            new["failed"][f"{key}|rewrite"] = rewrite["problem"]
        elif rewrite.get("problem") and not rewrite["problem"].startswith(_NO_REWRITE):
            new["rewrites"][key] = {"text": None, "unusable": rewrite["problem"], "source": written.get(key)}
    return new
