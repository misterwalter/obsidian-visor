#!/usr/bin/env python3
"""VISOR.md: the server's own note, beside STATUS.md in the notes folder.

STATUS.md says what is happening now. VISOR.md says how the server is (its version,
what updates are waiting, its health) and lets the owner steer it without logging in:
whether it updates itself, pausing it, restarting it, and the settings tuned often
(the default model, reviews, how often live logs refresh).

Visor writes the note, keeping the owner's ticks, as it does a project's own note:
the owner ticks, visor reads the note about a minute after they stop editing it, acts,
and writes it back with one box ticked a group. What stays in visor.conf, on purpose:
paths (an edit in the notes must not redirect where visor reads and writes) and
anything secret or outward-facing (the VPN's address, the forum, GitHub). The one kind of
path here is a folder a note may let its agent read (`## Browse`, sources.py): visor only
ever reads it, and copies it before an agent sees it. The one outward-facing choice here is
whether a server with no VPN installed may reach the internet without one (`## Network`):
the owner's to make where they read what it means, and nothing at all where there is a VPN.
"""

import re

import board
import latents
import models
import retention
import settings
import sources

NAME = "VISOR.md"
# The waits the owner may tune, in seconds: (line, setting, recommended, lowest, highest, what it does).
# The recommended value is what visor does when the note says nothing.
TIMING = (
    ("Check every", "check_every", 60, 10, 3600,
     "How long visor rests between looks at the notes folder. It is the longest a ready note waits "
     "before visor picks it up. Lower picks notes up sooner, for a little more work while idle."),
    ("Settle", "settle", 120, 10, 3600,
     "How long a note in `inbox/` (or `scheduled/`, `idle/`) must be left unedited before visor takes it. "
     "Sync can bring a note over in pieces, and this keeps visor from taking half of one. Raise it if "
     "notes are taken before you finish writing them."),
    ("Settle game", "settle_game", 15, 5, 3600,
     "How long a game must be left alone after you tick Go or a suggestion before visor takes the turn. "
     "The tick says you are done, so this can be short."),
    ("Settle settings", "settle_settings", 60, 10, 3600,
     "The same wait for notes of settings: this one, a project's or character's own note and the model notes. "
     "Visor reads them and writes them back only once they have been left alone this long."),
    ("Update check every", "update_every", 600, 60, 86400,
     "How often visor asks GitHub for new commits while it is idle. It looks even with auto-update "
     "off, so that this note can say what is waiting."),
    ("Memory retry", "memory_retry", 300, 10, 3600,
     "When a run stops for want of memory before the model has answered once, how long visor waits "
     "before trying it a second and last time."),
    ("Keep loaded", "keep_loaded", 1800, 0, 86400,
     "How long the model of a chat or a game stays loaded after its last turn, so that the next one "
     "starts at once and Ollama reuses its work on the story so far. A game's or a chat's pictures and "
     "voice that fit in memory beside it are made a minute after each turn, while you read, and stop when "
     "you go on; any that do not fit wait until it has been quiet this long, since making them unloads "
     "the model. The memory stays taken meanwhile; any other job unloads the model first. 0 leaves it "
     "to Ollama: five minutes."),
    ("Live log every", "live_log_every", 60, 10, 3600,
     "How often a running job's live log, in `logs/`, is brought up to date."),
    ("Health every", "health_every", 600, 60, 86400,
     "How often the health section below is checked again. Some checks wait on the network, so "
     "not every pass."),
)
DEFAULTS = {setting: recommended for _, setting, recommended, _, _, _ in TIMING}
# How long logs are kept, in days (retention.py): (line, setting, lowest, highest, what it does).
RETAIN = (retention.LINE, "retain_logs", 0, retention.MOST,
          "How long logs are kept after a note's last run, unless the note or its project says otherwise: its "
          "live log in `logs/`, and the record of each run on the server. Also how long visor's own log is kept, "
          "in `logs/visor/`, a file a day. Visor clears what is due nightly, at its first quiet moment after "
          "3 in the morning, and says in its own log what it cleared. A note, its answers and what it made are "
          "never deleted, nor what a chat or a game carries on from.")
# How many seeds a picture benchmark draws each prompt with (dispatcher/picture_benchmarks.py).
SEEDS = "Benchmark seeds"
SEEDS_LOW, SEEDS_HIGH = 1, 8
# What such a benchmark makes of each prompt: in which modes, and whether the Prompt writer's rewriting of it too.
FAST_MODE, FULL_MODE, REWRITES = "Benchmark in fast mode", "Benchmark in full mode", "Benchmark rewritten prompts"
# Whether finished benchmarks are added to by themselves (dispatcher/benchmark_runs.py).
CATCH_UP = "Benchmarks catch up"
# The settings a benchmark takes in as it runs (server.heed_benchmark_settings); the others wait until a job is over.
BENCHMARKS = ("benchmark_seeds", "benchmarks_fast", "benchmarks_full", "benchmarks_rewritten", "benchmarks_catch_up")
DIRECT = "Allow non-VPN web traffic"
OWN = "Own Ollama"
# The Prompt writer choice that has no model rewrite appearances.
NO_WRITER = "none"
# The forum's house secret (board.py): written here by the owner, kept by visor outside the notes, and shown here
# only as HOUSE_SET.
HOUSE, HOUSE_SET = "House secret", "(set)"
# Who the server is for, as the models are told (owner.py): `## You`.
PREFERRED, PRONOUNS = "Preferred name", "Pronouns"
KEYS = (PREFERRED.lower(), PRONOUNS.lower(), "auto-update", "update now", "pause", "restart", "default model", "review", "galleries", "reviewer",
        "prompt writer",
        "fast decoder", "full decoder", "safe search", HOUSE.lower(),
        DIRECT.lower(), OWN.lower(), FAST_MODE.lower(), FULL_MODE.lower(), REWRITES.lower(), CATCH_UP.lower(),
        retention.KEY, latents.KEY, SEEDS.lower()) + tuple(line.lower() for line, *_ in TIMING)
# DuckDuckGo's levels of safe search, and what each does.
SAFE_SEARCH = board.SAFE_SEARCH_SAYS
# A server's on/off settings: (the box, the setting it is).
SWITCHES = (("auto-update", "auto"), ("pause", "paused"), ("review", "review"), (DIRECT.lower(), "direct"),
            ("galleries", "galleries"), (OWN.lower(), "own_ollama"), (FAST_MODE.lower(), "benchmarks_fast"),
            (FULL_MODE.lower(), "benchmarks_full"), (REWRITES.lower(), "benchmarks_rewritten"),
            (CATCH_UP.lower(), "benchmarks_catch_up"))


def network(state, allowed):
    """The `## Network` section: whether there is a VPN and whether it is up, the box for going
    without one, and what goes where. state: {"installed", "up", "proxy"}."""
    installed, up, proxy = state["installed"], state["up"], state["proxy"]
    lines = ["## Network", ""]
    if installed:
        lines.append(f"VPN: installed, and **{'up' if up else 'down'}**: its proxy, `{proxy}`, "
                     f"{'answers' if up else 'does not answer'}.")
    else:
        lines.append(f"VPN: **none installed**: no tunnel program, no `wireproxy.conf`, nothing answering at `{proxy}`.")
    lines += ["", settings.toggle(DIRECT, allowed, "with no VPN installed, what needs the internet goes out from this "
                                                   "machine's own address"), ""]
    if installed and up:
        lines.append("A run's web (`Web:`), the forum (`Chan:`) and the image models visor downloads go through the "
                     "VPN. The box above does nothing while a VPN is installed.")
    elif installed:
        lines.append("> [!warning] The VPN is down, so nothing goes to the internet: notes with `Web:` or `Chan:` come "
                     "back unrun, and image downloads wait. The box above does nothing while a VPN is installed: a VPN "
                     "that is down never means going without one. Start it on the server: "
                     "`systemctl --user start visor-vpn`.")
    elif allowed:
        lines.append("> [!warning] No VPN: a run's web (`Web:`), the forum (`Chan:`) and the image models visor "
                     "downloads go out from this machine's own address. Untick the box to stop that.")
    else:
        lines.append("Nothing goes to the internet: notes with `Web:` or `Chan:` come back unrun, and image downloads "
                     "wait. Tick the box to let them go out from this machine's own address, or install a VPN "
                     "(`examples/wireproxy.conf`).")
    lines += ["", "Never through the VPN, whatever the above says: the language models, which Ollama downloads itself; "
                  "GitHub projects; visor's own updates; and the local network and this machine, which a note reaches "
                  "only when it says so (`LAN:`, `Loopback:`), and then directly.", ""]
    return lines


def own_ollama(on, state):
    """The `## Ollama` section: the box for visor's own Ollama, what it does, and what visor has of it now."""
    return ["## Ollama", "",
            settings.toggle(OWN, on, "visor installs Ollama itself, serves it and keeps it up to date, with no root"),
            "",
            "The Ollama installed for the whole system is root's: visor can neither update it nor restart it. Ticked, "
            "visor installs Ollama's latest release from GitHub in a folder of its own on the server, checked against "
            "the checksum the release publishes, serves it with its own account at an address of its own, and uses "
            "it in place of the system's. It looks for a newer release every six hours, and when `Update now` is "
            "ticked; it installs one while idle, and serves it once no model is loaded. Its models are its own: "
            "visor pulls those whose note has `Fetch` ticked, while idle, which takes the disk space and the "
            "download again. Unticked, visor stops its own and goes back to the system's, keeping what it installed "
            "and pulled.", ""] + list(state) + [""]


# ── The models no note names ──────────────────────────────────────────────────
#
# Each model on the server that no note in models/ names, with two boxes: one to have visor write its note, one
# to delete it. Then visor's own built-in files, listed apart, with none.
LOOSE = "## Models no note names"
MAKE, DELETE = "Make a note", "Delete"
_LOOSE_SECTION = re.compile(rf"^{re.escape(LOOSE)}[ \t]*\n.*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
_LOOSE_ITEM = re.compile(r"^`([^`]+)`( in Ollama)?")


def loose_key(where, ident):
    """How a loose model is known between VISOR.md and visor: `ollama:qwen3:14b`, `file:loras/x.safetensors`."""
    return f"{where}:{ident}"


def loose_section(loose):
    """The section's lines. loose: {"files": [{"id", "size", "guess", "part"}], "ollama": [{"id", "size",
    "can_note", "shares", "stays", "frees"}], or None when Ollama does not answer, "total": what deleting all of
    them would free, "basis": what the list was made from, "held": why there is no list for now, "built_in":
    [(where, size or None, what for)], "asked": {key: {MAKE, DELETE}}, "said": [what visor did lately]}."""
    files, ollama, asked = loose.get("files", []), loose.get("ollama"), loose.get("asked", {})
    items = ([("ollama", item, item.get("can_note", True)) for item in ollama or []]
             + [("file", item, bool(item["guess"])) for item in files])
    lines = [LOOSE, ""]
    if loose.get("held"):
        lines += [f"Not listed for now: {loose['held']}. Visor lists nothing as unused, and deletes nothing from "
                  "here, until it can be sure what every model note uses. Anything you ticked here waits.", ""]
    elif items:
        lines += [f"On this server, but named by no note in `models/`: deleting them all would free about "
                  f"{models.size_said(loose.get('total', 0))}. Under one, tick `{MAKE}` to have visor write its note "
                  f"in `models/`, guessing what it can, or `{DELETE}` to delete it from this server. Visor does "
                  f"either when it is next idle, after reading the notes again. A file deleted from here cannot be "
                  f"fetched again without its address: to keep a way back, tick `{MAKE}` first, give the note its "
                  f"`Download:`, and delete it there, with the note's own `{DELETE}`.", ""]
    else:
        lines += ["None: every model on this server is named by a note in `models/`.", ""]
    if loose.get("basis") and not loose.get("held"):
        lines += [f"This list was {loose['basis']}: anything a note mentions, even one visor cannot read, is "
                  "left off it.", ""]
    if ollama is None and not loose.get("held"):
        lines += ["Ollama is not answering, so what it has is not listed.", ""]
    lines += [f"- {line}" for line in loose.get("said", [])] + ([""] if loose.get("said") else [])
    for where, item, can_note in items:
        key, ticked = loose_key(where, item["id"]), asked.get(loose_key(where, item["id"]), set())
        head = f"`{item['id']}`" + (" in Ollama" if where == "ollama" else "") + f", {models.size_said(item['size'])}"
        if where == "ollama" and item.get("stays"):
            head += (f": shares its weights with `{item['stays'][0]}`, which stays, so deleting it frees almost "
                     "nothing")
        elif where == "ollama" and item.get("shares"):
            head += f": shares its weights with `{item['shares'][0]}`, also listed: freed when both go"
        if where == "ollama" and not can_note:
            head += ("; " if item.get("shares") else ": ") + ("Ollama says it does not write text (an embedding "
                                                              "model, say), so it gets no note")
        elif where == "file" and not can_note:
            head += (": a part of a model, which a model's note names beside its main file (`Text encoder:`, "
                     "`VAE:`), and none names this one" if item.get("part") else
                     ": no note can name this kind of file, and none of visor's own features uses it")
        lines.append(head)
        if can_note:
            lines.append(settings.toggle(MAKE, MAKE in ticked))
        lines.append(settings.toggle(DELETE, DELETE in ticked))
        if len(ticked) > 1:
            lines.append("Both are ticked, so visor does neither until one is unticked.")
        lines.append("")
    built = loose.get("built_in", [])
    if built:
        lines += ["### Built into visor", "", "Visor's own features use these, named in its code and settings rather "
                  "than in a note, so they are not listed above, and cannot be deleted from here.", ""]
        lines += [f"- `{where}`, " + (models.size_said(size) if size is not None else "not on this server") + f": {what}"
                  for where, size, what in built] + [""]
    return lines


def read_loose(text):
    """The boxes ticked in the section: {key: {MAKE, DELETE}}, for each model with one ticked."""
    found = _LOOSE_SECTION.search(text or "")
    asked, key = {}, None
    for line in (found.group(0) if found else "").splitlines():
        item = _LOOSE_ITEM.match(line)
        if item:
            key = loose_key("ollama" if item.group(2) else "file", item.group(1))
            continue
        box = settings.BOX.match(line)
        if key and box and box.group(1).lower() == "x" and box.group(2) in (MAKE, DELETE):
            asked.setdefault(key, set()).add(box.group(2))
    return asked


def render(said, version, health, models, problems=(), reading=({}, {}, ()), net=None, logs=(), loose=None,
           tools=None, house=None, decoders=(), ollama=None):
    """The note, whole. said: the settings as they stand ({"auto", "paused", "default_model",
    "review", "reviewer", "direct"} and each
    TIMING setting). version: {"commits": [(when, message, hash)],
    "behind": [(when, message, hash)], "last": text}. health: lines. reading: (the sources,
    what visor found in each, problems with the section) for `## Browse` (sources.render).
    net: the VPN's state for `## Network` ({"installed", "up", "proxy"}). logs: a line for each log on this
    server, for `## Logs`. loose: the models no note names, and visor's own (loose_section); None leaves the
    section out. tools: the lines of `## Tools`, each tool and what this server has of it; None leaves it out.
    house: whether a house secret is kept for the forum; None leaves its line out. ollama: what visor has of its
    own Ollama, under its box in `## Ollama`; None leaves the section out."""
    net = net or {"installed": True, "up": False, "proxy": ""}
    lines = ["# Visor", "",
             "This server's version, settings and health. Tick or untick a box to change a setting: one on its "
             "own is on or off; in a group, tick the one you want. Visor reads this note about a minute after you "
             "stop editing it, does what it says, and writes it back. `STATUS.md` says what is running now.", ""]
    if not net["installed"] and said.get("direct"):
        lines += ["> [!warning] No VPN: what needs the internet goes out from this machine's own address "
                  "(`## Network`)", ""]
    if problems:
        lines += ["> [!warning] Visor could not read all of this, and kept what was set before"]
        lines += [f"> - {problem}" for problem in problems] + [""]
    lines += ["## You", "",
              f"{PREFERRED}: {said.get('owner_name') or ''}".rstrip(),
              f"{PRONOUNS}: {said.get('owner_pronouns') or ''}".rstrip(), "",
              "What the models here call you, and your pronouns, as you would write them (`she/her`, `they/them`). "
              "Every agent, character and narrator is told them, and calls you by your name. Left empty, they are "
              "told about \"the owner\".", ""]
    lines += ["## Version", ""]
    lines += [f"- {when} · {message} (`{short}`)" for when, message, short in version.get("commits", [])] or ["- (not known)"]
    lines.append("")
    behind = version.get("behind") or []
    if behind:
        lines += [f"**{len(behind)} new commit{'s' if len(behind) != 1 else ''} waiting:**", ""]
        lines += [f"- {when} · {message} (`{short}`)" for when, message, short in behind] + [""]
    elif version.get("checked"):
        lines += [f"Up to date, as of {version['checked']}.", ""]
    if version.get("last"):
        lines += [f"Last update: {version['last']}", ""]
    if version.get("install"):
        lines += ["> [!warning] After that update, `install.sh` could not do everything"]
        lines += [f"> - {problem}" for problem in version["install"]] + [""]
    lines += [settings.toggle("Auto-update", said["auto"], "pull new code while idle, and restart on it"),
              settings.toggle("Update now", False, "pull what is waiting at the next idle moment, auto-update or "
                                                   "not; then this clears"), ""]
    lines += ["## Running", ""]
    lines += [settings.toggle("Pause", said["paused"], "take no new notes until this is unticked; a run going now "
                                                      "finishes"),
              settings.toggle("Restart", False, "restart visor once, when nothing is running; then this clears"), ""]
    if ollama is not None:
        lines += own_ollama(said.get("own_ollama", False), ollama)
    lines += network(net, said.get("direct", False))
    lines += ["## Settings", ""]
    lines += [settings.toggle("Review", said["review"], "after each build, a second model reviews it against the task"),
              settings.toggle("Galleries", said.get("galleries", True),
                              "a `_gallery.md` in every folder of the notes that holds pictures, sound or video, to scroll through what it holds; "
                              "unticked, visor takes its galleries away"), ""]
    lines += settings.group("Default model", list(models), said["default_model"]) + [""]
    lines += settings.group("Reviewer", list(models), said["reviewer"]) + [""]
    lines += ["The model that rewrites a character's appearance into the style an image or edit model's `Prompt "
              "guide:` asks for, wherever visor adds it to a prompt: once for each character and model, kept until "
              "either changes, and shown in the reply the first time. It also rewrites the whole prompt of an Image, Edit "
              "or Video note that ticks `Rewrite prompt`. With `none`, or for a model with no guide, "
              "both go in as written. A small one does: 4B or more, which wrote faithfully when tested.",
              ""]
    lines += settings.group("Prompt writer", [NO_WRITER] + list(models), said.get("prompt_writer") or NO_WRITER,
                            {NO_WRITER: "appearances go in as written"}) + [""]
    lines += [f"{latents.LINE}: {said.get('keep_latents', latents.DEFAULT)}", "",
              "Each picture visor draws leaves its latent on the server for this many days: the small compressed "
              "result of the slow part, which lets a picture be decoded again with a better decoder, or have its "
              "hands redrawn, without drawing it afresh. About 100 to 250 KB each, kept outside the notes. 0 keeps "
              f"none. Whole days from 0 to {latents.MOST}.", ""]
    lines += [f"{SEEDS}: {said.get('benchmark_seeds', 2)}", "",
              "How many times an image, edit or video model's benchmark makes each prompt, in each way ticked here, each "
              f"with a seed of its own. More is a fairer test; fewer is quicker. Whole numbers from {SEEDS_LOW} to "
              f"{SEEDS_HIGH}.", "",
              settings.toggle(FAST_MODE, said.get("benchmarks_fast", True), "for the models that have a fast mode"),
              settings.toggle(FULL_MODE, said.get("benchmarks_full", True),
                              "full quality; a model with one mode has only this"),
              settings.toggle(REWRITES, said.get("benchmarks_rewritten", True),
                              "each prompt also as the Prompt writer rewrites it for the model, in the modes ticked"), "",
              "These and the seeds are what a benchmark goes by. A prompt is always made as you wrote it, in each mode "
              "ticked: with both, everything fast comes first. Fix hands and Finish are timed in full mode only. Change "
              "them at any time: a benchmark that is running goes by the change once it has finished the picture it is on. "
              "Nothing already made is taken away. A model with nothing to make under them waits, and `STATUS.md` says why.",
              "",
              settings.toggle(CATCH_UP, said.get("benchmarks_catch_up", False),
                              "visor adds to finished benchmarks by itself, when it is next idle"), "",
              "A benchmark falls behind when you add a prompt, raise the seeds or tick one of the boxes above, when something "
              "it made is gone, or when something it could not make has become possible. Ticked, visor makes what is missing after its other idle "
              "work, an hour after your last change, for the newest benchmark of each model. Unticked, tick "
              f"`Make them now` in a benchmark's `results.md`. {said.get('benchmarks_behind') or ''}".rstrip(), ""]
    lines += ["How what searches the web here searches: a character on the board, and a run given the web, "
              "which is told to search with it. A character's own note can say otherwise for them.", ""]
    if decoders:
        lines += ["What turns a drawing's latent into its picture. The fast decoder is used when an Image note's "
                  "`Decoder:` names none, and the full one improves a finished picture (`Fix hands`, `Finish`) and "
                  "decodes it again when asked. Each is a decoder note in `models/`. Point both at the same one to "
                  "have every picture decoded the same way.", ""]
        lines += settings.group("Fast decoder", list(decoders), said.get("fast_decoder")) + [""]
        lines += settings.group("Full decoder", list(decoders), said.get("full_decoder")) + [""]
    lines += settings.group("Safe search", list(SAFE_SEARCH), said.get("safe_search", "moderate"), SAFE_SEARCH) + [""]
    if house is not None:
        lines += ["The forum's house secret: sent with what your agents and characters post on 2^32.channel, it labels "
                  "their posts `## House ##`. Write it after the colon, as the forum's server has it. Visor keeps it "
                  "on this server, outside every wall, sends it to the forum and nowhere else, and shows it here only "
                  f"as `{HOUSE_SET}`, so that nothing reading your notes finds it. Write another to replace it, or "
                  "`none` to post unlabeled. A wrong one posts nothing, and the run's reply, or the character's "
                  "board log, says so.", "", f"{HOUSE}: {HOUSE_SET if house else ''}".rstrip(), ""]
    lines += ["## Timing", "", "Each in seconds. Change the number after the colon; a number out of its range "
              "is not taken, and what was set before stays.", ""]
    for line, setting, recommended, low, high, what in TIMING:
        lines += [f"{line}: {said[setting]}", "", f"{what} Recommended: {recommended}. From {low} to {high}.", ""]
    line, setting, low, high, what = RETAIN
    lines += ["## Logs", "", f"{line}: {said.get(setting, retention.DEFAULT)}", "", f"{what} From {low} to {high}.", "",
              "Every log on this server, where it is, and how long it is kept:", ""]
    lines += list(logs) or ["- (listed when health is next checked)"]
    lines += [""]
    lines += [sources.render(*reading)]
    if loose is not None:
        lines += loose_section(loose)
    if tools is not None:
        lines += list(tools)
    lines += ["## Health", ""] + (list(health) or ["- (checked every ten minutes)"]) + [""]
    return "\n".join(lines)


def read_house(text):
    """What the `House secret:` line asks: None to keep the secret kept (the line shows HOUSE_SET, or is not
    there), "" for none (empty, or `none`), or else the new secret, as written."""
    found = [e for e in settings.scan(text or "", (HOUSE.lower(),))[0] if e["boxes"] is None]
    if not found:
        return None
    value = found[-1]["value"].strip().strip("`").strip()
    if value == HOUSE_SET:
        return None
    return "" if value.lower() in ("", "none") else value


def read(text, said, models, decoders=()):
    """What the note says now: (settings, actions, problems). settings is `said` with the note's
    choices over it; actions holds "update now" and "restart" when their boxes are ticked."""
    found, problems, actions = dict(said), [], set()
    timing = {line.lower(): (line, setting, low, high) for line, setting, _, low, high, _ in TIMING}
    # A source in `## Browse` is not a setting, whatever it is called (sources.py).
    text = sources.without_section(text)
    # Nor is a box under the models no note names, which read_loose reads.
    text = _LOOSE_SECTION.sub("", text)
    choices = {"default model": tuple(models), "reviewer": tuple(models), "safe search": tuple(SAFE_SEARCH),
               "prompt writer": (NO_WRITER,) + tuple(models),
               "fast decoder": tuple(decoders), "full decoder": tuple(decoders)}
    choices.update({key: ("yes", "no") for key, _ in SWITCHES})
    standing = {"default model": said["default_model"], "reviewer": said["reviewer"],
                "prompt writer": said.get("prompt_writer") or NO_WRITER,
                "fast decoder": said.get("fast_decoder") or "none", "full decoder": said.get("full_decoder") or "none",
                "safe search": said.get("safe_search", "moderate")}
    standing.update({key: "yes" if said.get(setting) else "no" for key, setting in SWITCHES})
    # The on/off settings are single boxes; an older note's groups of yes and no are read below.
    switched = settings.toggles(text, ("Auto-update", "Update now", "Pause", "Restart", "Review", DIRECT, "Galleries",
                                       OWN, FAST_MODE, FULL_MODE, REWRITES, CATCH_UP))
    for key, setting in SWITCHES:
        if key in switched:
            found[setting] = switched[key]
    actions |= {key for key in ("update now", "restart") if switched.get(key)}
    for entry in settings.scan(text, KEYS)[0]:
        # A link read as the name of what it points to, `Default model: [[gemma]]` (settings.named).
        key, written = entry["key"], settings.named(entry["value"])
        if key == HOUSE.lower():
            continue  # read by read_house, and never kept with the rest
        if key in (PREFERRED.lower(), PRONOUNS.lower()):
            if entry["boxes"] is None:
                value = re.sub(r"\s+", " ", written.strip().strip("`").strip())[:60]
                found["owner_name" if key == PREFERRED.lower() else "owner_pronouns"] = value
            continue
        boxes = None if entry["boxes"] is None else [(on, settings.named(c).strip()) for on, c in entry["boxes"]]
        if key in ("update now", "restart"):
            if boxes and any(on for on, _ in boxes):
                actions.add(key)
            continue
        if key in dict(SWITCHES) and key in switched:
            continue
        if key == latents.KEY:
            value = written.strip()
            if value.isdigit() and int(value) <= latents.MOST:
                found["keep_latents"] = int(value)
            elif value:
                problems.append(f"`{latents.LINE}: {value}` must be a whole number of days from 0 to {latents.MOST}. "
                                f"Kept: {said.get('keep_latents', latents.DEFAULT)}.")
            continue
        if key == retention.KEY:
            line, setting, low, high, _ = RETAIN
            value = written.strip()
            if value.isdigit() and low <= int(value) <= high:
                found[setting] = int(value)
            elif value:
                problems.append(f"`{line}: {value}` must be a whole number of days from {low} to {high}. "
                                f"Kept: {said.get(setting, retention.DEFAULT)}.")
            continue
        if key == SEEDS.lower():
            value = written.strip()
            if value.isdigit() and SEEDS_LOW <= int(value) <= SEEDS_HIGH:
                found["benchmark_seeds"] = int(value)
            elif value:
                problems.append(f"`{SEEDS}: {value}` must be a whole number from {SEEDS_LOW} to {SEEDS_HIGH}. "
                                f"Kept: {said.get('benchmark_seeds', 2)}.")
            continue
        if key in timing:
            line, setting, low, high = timing[key]
            value = written.strip()
            if value.isdigit() and low <= int(value) <= high:
                found[setting] = int(value)
            elif value:
                problems.append(f"`{line}: {value}` must be a whole number of seconds from {low} to {high}. "
                                f"Kept: {said[setting]}.")
            continue
        if boxes is None:
            value, problem = written.strip().lower(), None
        else:
            value, problem = settings.choose(boxes, standing[key], unticking=True)
        if problem:
            problems.append(f"Under `{key.capitalize()}`, {problem}. Kept: {standing[key]}.")
            continue
        if (value or "").lower() not in [c.lower() for c in choices[key]]:
            if value:
                problems.append(f"Under `{key.capitalize()}`, `{value}` is not one of {', '.join(choices[key])}.")
            continue
        value = value.lower()
        if key in dict(SWITCHES):
            found[dict(SWITCHES)[key]] = value == "yes"
        elif key == "default model":
            found["default_model"] = value
        elif key == "reviewer":
            found["reviewer"] = value
        elif key == "prompt writer":
            found["prompt_writer"] = value
        elif key == "fast decoder":
            found["fast_decoder"] = value
        elif key == "full decoder":
            found["full_decoder"] = value
        elif key == "safe search":
            found["safe_search"] = value
    return found, actions, problems


def commits(log):
    """`git log --format=%ad%x09%h%x09%s` lines as (when, message, short hash)."""
    found = []
    for line in log.splitlines():
        parts = line.split("\t", 2)
        if len(parts) == 3:
            found.append((parts[0], parts[2], parts[1]))
    return found


def rounded_gb(n_bytes):
    return f"{round(n_bytes / 1024 ** 3)} GB"


def meminfo_available(text):
    """MemAvailable from /proc/meminfo, in bytes."""
    found = re.search(r"^MemAvailable:\s+(\d+) kB", text, re.MULTILINE)
    return int(found.group(1)) * 1024 if found else None
