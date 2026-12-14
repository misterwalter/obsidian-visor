#!/usr/bin/env python3
"""Opera: a game of alliances and betrayal on the map of Europe in 1901, played by visor's
characters, each as themselves, with or without the owner at the table.

A note starts one (`Opera:`, with `Characters:` naming six or seven of visor's characters). With
six, the seventh country is the owner's. The rules and the board are the `diplomacy` package's,
run by opera_engine.py in a Python of its own; this module is the rest, with no files and no
models of its own: what a note asks for (read_setup, assign), what happens next in a game
(next_step), reading an order written by hand or by a model forgivingly (read_order), a character's
turn (what they are told, turn_prompt, and what their commands do, turn_command, which the opera
door runs for them: doors/opera-door.py), the map as a player may ask about it (where, near, path),
and the game's page in the notes (page).

A character's turn is a run of their own, as themselves, in the wall (visor-run.sh --opera), the same
conversation carried on from turn to turn for the whole game: they talk, try orders against the rules
engine and confirm them with commands, and keep notes in a folder of their own.

Talk, by the note's `Communication:` (kept in a game's state as the board game's own words):
- Set (sealed): in Spring, in Fall and on New Years Eve, two rounds; in each, at most one message to each country
  and one to everyone, all of a round delivered together once everyone has written; after the last, a turn to
  settle orders for each character who was written to since they last confirmed theirs;
- Free (open): a message is delivered at once, and whoever receives one may answer anyone; talk ends
  when every character has had their say on what they last received (and the owner is ready);
- Silence (gunboat): none. The moves are all the talk there is.

A game's state is a dict (the dispatcher keeps it outside the notes, where the owner's view of a
game they play cannot show what is not theirs): see new_state.
"""

import difflib
import hashlib
import json
import random
import re

import retention
import settings

COUNTRIES = ("Austria", "England", "France", "Germany", "Italy", "Russia", "Turkey")
POWERS = tuple(c.upper() for c in COUNTRIES)
# What `Communication:` says, and how a game's state keeps it.
COMMUNICATION = {"set": "sealed", "free": "open", "silence": "gunboat"}
SAID = {press: word for word, press in COMMUNICATION.items()}
ROUNDS = 2                 # talk rounds a phase, sealed
FIRST_YEAR = 1901          # the engine's first year; a game shown from another adds the difference
EVERYONE = "EVERYONE"
KEYS = ("opera", "characters", "you", "start", "ends", "communication", retention.KEY)
# Each phase of a year: its name, and the letter after the year that sorts its map into the order of play.
PHASES = {"SM": ("Spring", "a"), "SR": ("Summer", "b"), "FM": ("Fall", "c"), "FR": ("Winter", "d"),
          "WA": ("New Years Eve", "e")}
KIND_SAID = {"M": "", "R": ", retreats", "A": ", builds"}
SEASONS = {"S", "F", "W"}
WIN = 18


DEFAULT_GUIDE_NAME = "Opera basics.md"
# The guide in opera/guides/ while the owner has put none there: written again whenever the folder has no guide in it.
DEFAULT_GUIDE = """# Opera basics

*Visor's own short guide. Put guides of your own in this folder, and this one is not written again once you delete it.*

## What wins

Supply centres are everything: a country has as many units as centres, so every centre taken is a unit gained, and
every centre lost a unit lost. Centres change hands only at the end of Fall. Spring is for getting into position;
Fall is for taking. A year in which you end with more centres than you began is a good year.

There are 34 centres; 22 belong to the seven countries at the start, and 12 are neutral. The neutral ones go first,
in 1901 and 1902, to whoever reaches them. After that, every centre gained is taken from somebody.

## Tactics

- **Strength.** A move succeeds with more support than anything opposing it. Equal strength bounces: neither unit
  moves. A unit holding counts its support too.
- **Support.** A unit can support a move or a hold into any place it could move to itself. Two units on one target
  beat one; three beat two.
- **Cutting support.** Attacking a unit that is giving support cuts that support, even if the attack fails, unless the
  attack comes from the place the support is aimed at. Cutting the defender's support is often worth more than adding
  your own.
- **Bounces.** Two moves into the same empty place bounce. A bounce can keep a rival out of a place you cannot take.
- **Holding a centre.** In Fall, a centre with nobody in it can be walked into. Keep a unit in what matters, or be
  sure nothing can reach it.
- **Convoys.** A fleet at sea can carry an army across it, from coast to coast. Islands and the far side of a sea are
  reached this way. A convoy fails if the fleet is dislodged.
- **Retreats.** A dislodged unit retreats to an empty neighbouring place that nobody moved into and that was not left
  by a bounce, or disbands.
- **Builds.** Builds go only on home centres you still own and that are empty at New Years Eve. Keep a home centre
  free if you expect to build.

## Openings

The first year decides a great deal. Common aims for each country:

- **Austria:** surrounded; needs a friend quickly (often Italy or Russia). Serbia and Greece are the natural gains.
- **England:** an island of fleets. Norway, and with luck Belgium or Holland; watch France in the English Channel.
- **France:** Spain and Portugal are close and safe; Belgium is contested. Decide early about England and Germany.
- **Germany:** Denmark and Holland are easy; Belgium and Sweden contested. Keep Munich safe.
- **Italy:** Tunis is the natural gain; Venice must not be left open to Austria.
- **Russia:** large and slow, with four units. Sweden in the north, Rumania in the south; watch Turkey in the Black Sea.
- **Turkey:** a corner fortress. Bulgaria first, then Greece or Rumania; settle the Black Sea with Russia.

## Talk

- Make proposals in orders: who moves where, who supports whom, which centre goes to whom.
- An alliance works best with a shared target. Without one, it drifts.
- Orders are shown to everyone after each phase. Check every promise against what was really done.
- Be wary of a neighbour who has nowhere to grow but into you.
- A betrayal works best when it gains several centres at once and leaves the victim unable to answer.

## Draws

A draw shares the win among everyone left. Accept one when you cannot gain more; refuse while you are still growing.
"""


def country(power):
    return "Everyone" if power == EVERYONE else power.capitalize()


# ── The note that starts a game ─────────────────────────────────────────────────────────────

def _countries(text):
    found, wrong = [], []
    for word in re.split(r"[,;/]|\s+or\s+|\s+and\s+", text or ""):
        word = word.strip().strip("[]").strip()
        if not word:
            continue
        match = next((c for c in COUNTRIES if c.lower() == word.lower()), None)
        (found if match else wrong).append(match or word)
    return found, wrong


def read_setup(text, known, this_year):
    """What a note asks for: (setup, problems). known: the characters visor has. setup holds
    title, characters (as visor names them), you (countries the owner may get; [] for any),
    pins ({character: country}, from `Characters: Mara (France), Tom`), press, start, ends. Every line's
    name is fixed, so a character can be called anything, Start or Press included."""
    entries = settings.scan(text, KEYS + tuple(n.lower() for n in known), top_only=True)[0]
    said = {}
    for entry in entries:
        if entry["key"] in KEYS:
            said.setdefault(entry["key"], settings.named(entry["value"]).strip())
    problems = []
    by_lower = {n.lower(): n for n in known}
    names, pins = [], {}
    for raw in re.split(r",|\band\b", said.get("characters") or ""):
        raw = raw.strip()
        if not raw:
            continue
        bracketed = re.fullmatch(r"(.*?)\s*\(([^()]*)\)", raw)
        raw, pin = (bracketed.group(1), bracketed.group(2).strip()) if bracketed else (raw, "")
        raw = raw.strip().strip("[]").strip()
        if raw.lower() not in by_lower:
            problems.append(f"`{raw}` is not one of visor's characters. It has: {', '.join(known) or 'none yet'}.")
            continue
        name = by_lower[raw.lower()]
        if name in names:
            problems.append(f"`{raw}` is named twice.")
            continue
        names.append(name)
        if pin:
            found, wrong = _countries(pin)
            if wrong or len(found) != 1:
                problems.append(f"`{name} ({pin})` must name one country: {', '.join(COUNTRIES)}.")
            elif found[0] in pins.values():
                problems.append(f"Two characters are given {found[0]}.")
            else:
                pins[name] = found[0]
    # The old way of giving a character a country, a line of its own: said where the country goes now.
    for entry in entries:
        name = by_lower.get(entry["key"])
        if name in names and entry["key"] not in KEYS:
            problems.append(f"`{name}: {entry['value'].strip()}`: a character's country now goes in brackets after "
                            f"their name on `Characters:`, as `{name} ({entry['value'].strip()})`. Take this line out.")
    if len(names) not in (6, 7) and not problems:
        problems.append(f"`Characters:` names {len(names)}: a game takes 7 players, so name 6 of visor's characters "
                        "(the seventh country is yours) or 7 (they play it by themselves).")
    you, wrong = _countries(said.get("you"))
    problems += [f"`You: {w}` is not a country. The countries are {', '.join(COUNTRIES)}." for w in wrong]
    if len(names) == 7 and you:
        problems.append("Seven characters fill every country, so there is none for you: name six to play, or "
                        "leave `You:` empty to watch.")
    word = (said.get("communication") or "set").lower()
    press = COMMUNICATION.get(word, "sealed")
    if word not in COMMUNICATION:
        problems.append(f"`Communication: {said.get('communication')}` is not one visor knows: Set (rounds of "
                        "messages), Free (anyone, any time) or Silence (none).")
    years = {}
    for key, default in (("start", FIRST_YEAR), ("ends", this_year)):
        value = (said.get(key) or "").strip()
        if not value:
            years[key] = default
        elif re.fullmatch(r"\d{1,5}", value):
            years[key] = int(value)
        else:
            problems.append(f"`{key.capitalize()}: {value}` must be a year.")
            years[key] = default
    if years["ends"] < years["start"]:
        problems.append(f"`Ends: {years['ends']}` is before the game starts, in {years['start']}.")
    return {"title": said.get("opera") or "", "characters": names, "you": you, "pins": pins, "press": press,
            "start": years["start"], "ends": years["ends"]}, problems


def assign(setup, rng=random):
    """Who plays which country: ({power: character, or None for the owner}, problem). Pins first;
    then the owner, from their choices; then everyone else, at random."""
    by_country = {country_: name for name, country_ in setup["pins"].items()}
    if len(setup["characters"]) == 6:
        choices = [c for c in (setup["you"] or COUNTRIES) if c not in by_country]
        if not choices:
            return None, (f"Every country `You:` names ({', '.join(setup['you'])}) is given to a character. "
                          "Name another, or take a pin off.")
        by_country[rng.choice(choices)] = None
    free = [c for c in COUNTRIES if c not in by_country]
    rng.shuffle(free)
    for name, country_ in zip([n for n in setup["characters"] if n not in setup["pins"]], free):
        by_country[country_] = name
    return {c.upper(): by_country[c] for c in COUNTRIES}, None


# ── Phases and years ────────────────────────────────────────────────────────────────────────

def year_of(phase, start=FIRST_YEAR):
    return int(phase[1:5]) - FIRST_YEAR + start if phase[:1] in SEASONS else None


def phase_said(phase, start=FIRST_YEAR):
    """S1901M as the game shows it: "Spring 1901"; "Summer 1901, retreats"; "New Years Eve 1901, builds"."""
    if phase[:1] not in SEASONS:
        return "the end"
    return f"{PHASES[phase[0] + phase[-1]][0]} {year_of(phase, start)}" + KIND_SAID[phase[-1]]


def map_name(phase, start=FIRST_YEAR):
    """The map of a phase, with a letter after the year so a year's maps sort in the order they are played:
    "1901a Spring", "1901b Summer retreats", "1901c Fall", "1901d Winter retreats", "1901e New Years Eve builds"."""
    name, letter = PHASES[phase[0] + phase[-1]]
    return f"{year_of(phase, start)}{letter} {name}" + KIND_SAID[phase[-1]].replace(",", "")


def past_the_end(phase, ends, start=FIRST_YEAR):
    """Whether a phase comes after the last one of the end year."""
    return phase[:1] not in SEASONS or year_of(phase, start) > ends


def years_left(phase, ends, start=FIRST_YEAR):
    year = year_of(phase, start)
    return max(ends - year, 0) if year else 0


# ── A game's state ──────────────────────────────────────────────────────────────────────────

def new_state(name, setup, players, view):
    you = next((p for p, who in players.items() if who is None), None)
    state = {"name": name, "title": setup["title"], "press": setup["press"], "start": setup["start"],
             "ends": setup["ends"], "players": players, "you": you, "view": view, "messages": [], "pending": [],
             "notebooks": {}, "read": {}, "out": [], "recap_due": [], "recapped": [], "over": None,
             "history": [], "proposals": [], "vote": None, "form": {}, "last_model": None, "calls": 0,
             "checked": {}, "confirmed": {}, "seen": {}}
    begin_phase(state, view)
    return state


def alive(state):
    return [p for p in POWERS if p not in state["out"]]


def begin_phase(state, view):
    """A new phase: talk, if this kind of phase and this game have any; orders to come."""
    state["view"] = view
    kind = view["type"]
    talks = state["press"] != "gunboat" and kind in ("M", "A")
    state["talk"] = None
    if talks and state["press"] == "sealed":
        state["talk"] = {"round": 1, "written": []}
    elif talks:
        state["talk"] = {"open": True, "opened": [], "heard": {}}
    state["orders"], state["ready"] = {}, False
    # A character's orders as they last tried them, and how much they had heard from the others when they
    # confirmed theirs: written to after that, they have one more turn to settle them.
    state["checked"], state["confirmed"] = {}, {}
    if kind == "M" and state["proposals"]:
        state["vote"] = {"by": list(state["proposals"]), "accepts": {}}
    elif kind == "M":
        state["vote"] = None
    if kind == "M":
        state["proposals"] = []
    state["form"] = {}


def to_order(state, power):
    """Whether a power has anything to order this phase: units to move or retreat, builds or
    disbands, or, in a phase with a draw to vote on, its vote."""
    mine = state["view"]["powers"][power]
    return bool(mine["orderable"]) or mine["adjust"] != 0 or (state["vote"] is not None and state["view"]["type"] == "M")


def owes_orders(state, power):
    """Whether a player still has orders to settle this phase: none confirmed, or, for a character, a message from
    someone since they confirmed them."""
    if power not in state["orders"]:
        return True
    return bool(state["players"][power]) and heard_from_others(state, power) > (state.get("confirmed") or {}).get(power, 0)


def heard(state, power):
    """The delivered messages a power can see: its own, those to it, and those to everyone."""
    return [m for m in state["messages"] if m["from"] == power or m["to"] in (power, EVERYONE)]


def unheard(state, power):
    """In open talk: what has come to a power since it last answered."""
    seen = state["talk"]["heard"].get(power, 0)
    return [m for m in heard(state, power)[seen:] if m["from"] != power]


def next_step(state):
    """What the game needs next: ("talk", [powers]) or ("orders", [powers]) for characters to
    answer (any of them, in any order); ("recap", [powers]) for those leaving the table;
    ("deliver",) for a sealed round everyone has written; ("orders now",) to end open talk;
    ("resolve",) for the phase; ("wait", what) for the owner; ("done",) for nothing more."""
    if state["recap_due"]:
        return ("recap", list(state["recap_due"]))
    if state["over"]:
        return ("done",)
    living = alive(state)
    characters = [p for p in living if state["players"][p]]
    you = state["you"] if state["you"] in living else None
    talk = state["talk"]
    if talk and not talk.get("open"):
        waiting = [p for p in characters if p not in talk["written"]]
        if waiting:
            return ("talk", waiting)
        if you and you not in talk["written"]:
            return ("wait", "your messages")
        return ("deliver",)
    if talk:
        due = [p for p in characters if p not in talk["opened"] or unheard(state, p)]
        if due:
            return ("talk", due)
        if you and not state["ready"]:
            return ("wait", "your orders")
        return ("orders now",)
    missing = [p for p in living if to_order(state, p) and owes_orders(state, p)]
    if [p for p in missing if state["players"][p]]:
        return ("orders", [p for p in missing if state["players"][p]])
    if you in missing:
        return ("wait", "your orders")
    return ("resolve",)


def deliver(state):
    """A sealed round, everyone's messages delivered at once; the next round, or orders."""
    talk = state["talk"]
    state["messages"] += state["pending"]
    state["pending"] = []
    if talk["round"] >= ROUNDS:
        state["talk"] = None
    else:
        state["talk"] = {"round": talk["round"] + 1, "written": []}


def send(state, power, messages):
    """What a player wrote: [(to, text)], kept to the rules of the game's talk; sealed, it waits
    for the round's end, and open, it is delivered now. Returns the messages taken."""
    phase, talk = state["view"]["phase"], state["talk"]
    living = alive(state)
    taken, seen = [], set()
    for to, text in messages:
        text = (text or "").strip()
        if not text or to == power or (to != EVERYONE and to not in living) or (to in seen and not talk.get("open")):
            continue
        seen.add(to)
        taken.append({"phase": phase, "round": talk.get("round", 0), "from": power, "to": to, "text": text})
    if talk.get("open"):
        state["messages"] += taken
        if power not in talk["opened"]:
            talk["opened"].append(power)
        talk["heard"][power] = len(heard(state, power))
    else:
        state["pending"] += taken
        talk["written"].append(power)
    return taken


# ── Reading an order ────────────────────────────────────────────────────────────────────────

VERBS = {
    "hold": ("hold", "holds", "h", "stay", "stays", "stand", "stands", "remain", "remains", "defend", "defends"),
    "support": ("support", "supports", "s", "sup", "supp", "back", "backs"),
    "convoy": ("convoy", "convoys", "c", "carry", "carries", "ferry", "ferries"),
    "retreat": ("retreat", "retreats", "r", "flee", "flees"),
    "disband": ("disband", "disbands", "d", "remove", "scrap", "lose"),
    "build": ("build", "builds", "b", "raise", "new"),
    "waive": ("waive", "skip", "none", "nothing", "pass", "no"),
}
FILLER = {"to", "the", "a", "an", "army", "fleet", "f", "in", "into", "from", "at", "on", "move", "moves", "go",
          "goes", "attack", "attacks", "and", "unit", "with", "by", "via", "-", "it", "its", "there", "at"}
COASTS = {"nc": "NC", "sc": "SC", "ec": "EC", "wc": "WC", "north": "NC", "south": "SC", "east": "EC", "west": "WC"}


def shape(order):
    """What an order does: (kind, the places it names after its own unit's, the kind of unit)."""
    words = order.split()
    if order == "WAIVE":
        return "waive", [], None
    unit, rest = words[0], words[2:]
    if not rest:
        return "hold", [], unit
    verb = rest[0]
    if verb == "H":
        return "hold", [], unit
    if verb == "-":
        return "move", [rest[1]], unit
    if verb == "S":
        return "support", [rest[2]] + ([rest[4]] if len(rest) > 4 and rest[3] == "-" else []), unit
    if verb == "C":
        return "convoy", [rest[2], rest[4]], unit
    if verb == "R":
        return "retreat", [rest[1]], unit
    if verb == "D":
        return "disband", [], unit
    if verb == "B":
        return "build", [words[1]], unit
    return verb.lower(), [], unit


def base(code):
    return code.split("/")[0]


def _plain(text):
    text = text.lower().replace("mid-atlantic", "mid atlantic").replace("st.", "st")
    text = re.sub(r"->|=>|→|—|–|>", " - ", text)
    text = re.sub(r"\(([nsew])c\)|/([nsew])c\b", lambda m: " " + (m.group(1) or m.group(2)) + "c", text)
    text = re.sub(r"(?<=[a-z])-(?=[a-z])", " - ", text)
    return re.sub(r"[^a-z0-9/ -]", " ", text).split()


class Places:
    """The places' names in every form a player might write them: code, name, the everyday names the
    rules know them by (aliases: "ionian", "lyons", "mid"), and near misses."""

    def __init__(self, names, aliases=None):
        self.names = names
        self.forms = {}
        for code, name in names.items():
            if "/" in code:
                self.forms.setdefault(tuple(_plain(code.replace("/", " ").lower())), code)
            self.forms.setdefault((code.lower(),), code)
            plain = tuple(w for w in _plain(name) if w not in ("coast",))
            self.forms.setdefault(plain, code)
        # An alias that is also a word of orders ("no", "s") or a coast is left out, so it is never read as a place.
        words = set(FILLER) | set(COASTS) | {w for forms in VERBS.values() for w in forms}
        for alias, code in (aliases or {}).items():
            form = tuple(_plain(alias))
            if form and code in names and not (len(form) == 1 and form[0] in words):
                self.forms.setdefault(form, code)
        self.longest = max(len(f) for f in self.forms)
        self.single = {" ".join(f): code for f, code in self.forms.items()}

    def find(self, words):
        """The places named in some words, in order, and the words left over: ([codes], [words])."""
        found, rest, i = [], [], 0
        while i < len(words):
            for n in range(min(self.longest, len(words) - i), 0, -1):
                code = self.forms.get(tuple(words[i:i + n]))
                if code:
                    found.append(code)
                    i += n
                    break
            else:
                word = words[i]
                if word in COASTS and found and i + 1 <= len(words):
                    found[-1] = base(found[-1]) + "/" + COASTS[word]
                elif len(word) >= 4 and word not in sum(VERBS.values(), ()) and word not in FILLER:
                    near = difflib.get_close_matches(word, list(self.single), n=1, cutoff=0.8)
                    if near:
                        found.append(self.single[near[0]])
                    else:
                        rest.append(word)
                else:
                    rest.append(word)
                i += 1
        return found, rest

    def said(self, code):
        return self.names.get(code) or self.names.get(base(code)) or code

    def order_said(self, order):
        """An order in words: "A Vienna to Galicia", "A Budapest supports A Vienna to Galicia"."""
        if order == "WAIVE":
            return "no build"
        words = order.split()
        out, i = [], 0
        while i < len(words):
            word = words[i]
            if word in ("A", "F") and i + 1 < len(words):
                out.append(f"{word} {self.said(words[i + 1])}")
                i += 2
                continue
            out.append({"-": "to", "S": "supports", "C": "convoys", "H": "holds", "R": "retreats to",
                        "D": "disbands", "B": "is built", "VIA": "by convoy"}.get(word, self.said(word)))
            i += 1
        return " ".join(out)


def places_of(view):
    """The places of a game as the engine last showed it, with the names the rules know them by."""
    return Places(view["names"], view.get("aliases"))


def _verb(words):
    for word in words:
        for kind, forms in VERBS.items():
            if word in forms:
                return kind
    for word in words:
        if len(word) >= 5 and word not in FILLER:
            near = difflib.get_close_matches(word, [f for forms in VERBS.values() for f in forms if len(f) >= 5],
                                             n=1, cutoff=0.75)
            if near:
                return next(kind for kind, forms in VERBS.items() if near[0] in forms)
    return None


def read_order(text, legal, places, home=None):
    """One order, written by hand or by a model, read against the orders the rules allow: (the order,
    or None, and what to say of it). home: where the unit is, which a player may name first ("Vienna
    to Galicia" on Vienna's line) or leave out. Exact orders pass as they are; otherwise the kind of
    order and the places named are matched, forgiving case, codes or names, and near misspellings."""
    written = (text or "").strip()
    # A line said twice over ("vie vie"), as a sync of two edits to it at once can leave it, is read once.
    said = written.split()
    if said and len(said) % 2 == 0 and said[:len(said) // 2] == said[len(said) // 2:]:
        written = " ".join(said[:len(said) // 2])
    if written.upper() in legal:
        return written.upper(), ""
    squeezed = re.sub(r"\s+", " ", written.upper())
    if squeezed in legal:
        return squeezed, ""
    words = _plain(written)
    found, rest = places.find(words)
    verb = _verb(rest)
    via = "via" in words or "convoy" in words and verb != "convoy"
    # The unit's own place, wherever it is named ("to Ionian from Adriatic" on the Adriatic's line), is not where
    # it goes: no order names it again.
    if home and verb != "build":
        at = next((i for i, place in enumerate(found) if base(place) == base(home)), None)
        if at is not None:
            found = found[:at] + found[at + 1:]
    kinds = {shape(o)[0] for o in legal}
    unknown = [w for w in rest if w not in FILLER and not any(w in forms for forms in VERBS.values())
               and not w.isdigit()]
    if unknown and not found and _verb(rest) not in ("hold", "disband", "waive"):
        goes = sorted({places.said(shape(o)[1][0]) for o in legal if shape(o)[0] in ("move", "retreat")})
        return None, f"visor could not read `{unknown[0]}` as a place. " + (
            f"It can go to: {', '.join(goes)}" if goes else _can(legal, places))
    if not written:
        verb = "hold" if "hold" in kinds else None
    if verb is None and "waive" in kinds and not found:
        verb = "waive" if not written or words[:1] in (["no"], ["none"], ["nothing"]) else None
    if verb is None:
        verb = ("move" if "move" in kinds else "retreat" if "retreat" in kinds else
                "build" if "build" in kinds else None) if found else ("hold" if "hold" in kinds else None)
    if verb == "move" and "move" not in kinds and "retreat" in kinds:
        verb = "retreat"
    if verb == "hold" and "hold" not in kinds and "disband" in kinds:
        verb = "disband"
    # Which kind of unit is meant, once the order is known to be a build: `f trieste`, `fleet in Trieste`.
    wants_fleet = "fleet" in words or (verb == "build" and "f" in words)
    wants_army = "army" in words or (verb == "build" and words[:1] == ["a"] and "fleet" not in words)
    candidates = [o for o in legal if shape(o)[0] == verb]
    if verb in ("move", "retreat", "support", "convoy", "build"):
        candidates = [o for o in candidates if [base(p) for p in shape(o)[1]] == [base(p) for p in found]]
        if any("/" in p for p in found):
            exact = [o for o in candidates if shape(o)[1] == found]
            candidates = exact or candidates
    if verb == "build" and (wants_fleet or wants_army):
        candidates = [o for o in candidates if shape(o)[2] == ("F" if wants_fleet else "A")] or candidates
    if verb == "move" and len(candidates) > 1:
        candidates = [o for o in candidates if o.endswith(" VIA") == via] or candidates
    if verb == "disband" and found:
        candidates = [o for o in candidates if base(o.split()[1]) == base(found[-1])] or candidates
    if len(candidates) == 1:
        return candidates[0], ""
    if len(candidates) > 1:
        return None, "it could be any of: " + "; ".join(places.order_said(o) for o in candidates)
    return None, _not_allowed(verb, found, legal, places)


def _not_allowed(verb, found, legal, places):
    goes = sorted({places.said(shape(o)[1][0]) for o in legal if shape(o)[0] in ("move", "retreat")})
    if verb in ("move", "retreat") and found:
        return f"it cannot reach {places.said(found[-1])}. It can go to: {', '.join(goes) or 'nowhere'}"
    if verb == "support":
        backs = [places.order_said(o).split(" supports ", 1)[1] for o in legal if shape(o)[0] == "support"]
        return "it cannot give that support. It can support: " + ("; ".join(backs) or "nobody")
    if verb == "convoy":
        carries = [places.order_said(o).split(" convoys ", 1)[1] for o in legal if shape(o)[0] == "convoy"]
        return "it cannot convoy that. It can convoy: " + ("; ".join(carries) or "nobody")
    if verb == "build":
        return "that cannot be built. It can build: " + "; ".join(places.order_said(o) for o in legal)
    if verb == "disband":
        return "that cannot be disbanded. It can disband: " + "; ".join(places.order_said(o) for o in legal)
    return "visor could not read that. " + _can(legal, places)


def _can(legal, places):
    return "It can: " + "; ".join(places.order_said(o) for o in legal)


# ── What a player is told, and how they answer ──────────────────────────────────────────────

def position(state, places, to=None):
    """Where everything stands, for a player (to) or the page: each country, who plays it, its
    supply centres and units."""
    lines = []
    for power in POWERS:
        mine = state["view"]["powers"][power]
        who = state["players"][power]
        if power == to:
            who = "you"
        elif who is None:
            who = "the owner" if to else "you"
        if power in state["out"]:
            lines.append(f"- {country(power)} ({who}): out of the game")
            continue
        units = ", ".join(f"{u.split()[0]} {places.said(u.split()[1])}" for u in mine["units"]) or "none"
        centres = ", ".join(places.said(c) for c in sorted(mine["centers"])) or "none"
        lines.append(f"- {country(power)} ({who}): {len(mine['centers'])} supply centres ({centres}); units: {units}")
    return "\n".join(lines)


def rules(state, power, who, looking_back=False, guides=()):
    """The standing part of a character's instructions for a game: the game, how to play it well, and how a turn
    goes, with the commands it has: none of the game's in the last turn, looking back on it (looking_back). Who they
    are and what they remember come before it (visor-run.sh --character). guides: each guide's path in
    /run/opera/guides, folders and all."""
    players = ", ".join(f"{country(p)}: {state['players'][p] or 'the owner'}" for p in POWERS if p != power)
    press = {
        "sealed": (f"Talk happens in Spring, in Fall and on New Years Eve, in {ROUNDS} rounds. In each round you may send at "
                   "most one message to each country and one to Everyone: a second to the same country in a round takes "
                   "the first one's place. Everyone writes a round at once, and all of it is delivered together when "
                   "the round ends. After the last round, each player who was written to in it has one more turn, to "
                   "read it and settle their orders, but no more messages go out before the phase resolves."),
        "open": ("Talk is open: whenever you write to someone, they get a turn to read it and answer, and so on, for as "
                 "long as anyone has something to say. Talk ends when nobody has anything new to answer, and then the "
                 "phase resolves."),
        "gunboat": "There is no talk in this game. Your moves are all that the others hear from you.",
    }[state["press"]]
    lines = [
        "# Opera",
        f"You are playing a game of Opera: alliances and betrayal on the map of Europe, the seven great powers of "
        f"{state['start']}. You play {country(power)}. The others: {players}.",
        "It is a game, and everyone at the table knows it: promises are not binding, lying is allowed, and betrayal is "
        "a move like any other. Play it as yourself: your temperament, your loyalties and grudges, your way of speaking.",
        "",
        "## The rules",
        "How a year goes: Spring moves, Summer retreats if any unit was dislodged, Fall moves, Winter retreats, then "
        "New Years Eve, when each country builds or disbands until it has as many units as supply centres. A build goes "
        "on a home supply centre that is still yours and empty. Supply centres change hands only after Fall: a centre "
        "is yours once your unit stands in it at the end of Fall, and stays yours until another country's unit does.",
        "Moves are written at the same time and resolved together. A unit may hold, move to a neighbouring place, "
        "support another unit's hold or move into a place it could itself move to, or, as a fleet at sea, convoy an "
        "army across it. A move succeeds if it has more support than anything opposing it; equal strengths bounce, "
        "and nobody moves. A unit attacked by a stronger move is dislodged, and must retreat or disband. Support is "
        "cut when the supporting unit is attacked, except by the unit it is supporting a move against. No unit can "
        "dislodge one of its own country's.",
        f"{WIN} supply centres is a win of your own, and ends the game. Otherwise the game ends after New Years Eve "
        f"{state['ends']}, and every country still in it then shares the win equally: three left win a third each, "
        "five a fifth, so fewer survivors means a bigger share. Anyone may propose a draw; if everyone left accepts it "
        "at the next moves, the game ends then, shared the same way. A country with no units and no supply centres "
        "is out.",
        "",
        "## Playing well",
        "- You must be aggressive to win. You must take territory to win. Playing passive is almost never a good idea, "
        "and leaving neutral territory uncaptured is almost always a waste.",
        "- You generally want more supply centres at the end of every year than at its start. Spring puts units in "
        "place; Fall is when centres are taken. Be mindful of how the others are advancing, as well as how you are.",
        "- One unit alone rarely takes anything that is defended: attack with support, cut the supports that defend "
        "against you, and hold what matters with support. Count the strength on both sides before you commit.",
        "- A centre you leave empty in Fall can be taken from you, and a home centre lost is a place you can no "
        "longer build. Look at what could reach your centres next move, not only at what you want to reach.",
        "- Alliances should have a purpose, and often hold up best when they are built around a specific goal, such "
        "as eliminating a specific player or taking over a region together.",
        "- Talk in orders: say who moves where and who supports whom (\"your A Munich supports my A Ruhr to "
        "Belgium\"). Vague friendliness costs nothing and promises nothing. Every order is shown to everyone after "
        "the phase resolves, so check each promise against what was really done, and remember who kept theirs.",
        "- A draw shares the win among everyone left. Accepting one while you are growing gives away a bigger "
        "share later; proposing one while you are losing ground can save you.",
        "",
        "## Talk",
        press,
        "",
    ]
    if looking_back:
        lines += [
            "## The game is over",
            "This last turn is for looking back on the game: the game's commands are gone, and nothing more can be "
            "played. The whole game is in /run/opera/game to read, and your notes are in your folder.",
        ]
        return "\n".join(lines)
    talk = "" if state["press"] == "gunboat" else "talk (`message`); "
    lines += [
        "## Your turn",
        "Visor tells you, each turn, what has happened since your last one. You act with the commands below, run with "
        "your bash tool. A turn might go: read what is new; look at the map where it matters (`where`, `near`, "
        f"`path`); {talk}try your orders against what you think the others will do (`check`); then "
        "`confirm` your orders, which ends your turn, or `end-turn` to end it without confirming. `situation` shows "
        "what you were told at the start of the turn, and what you have done in it.",
        "Write orders as the rules do (`A MUN - BUR`, `A RUH S A MUN - BUR`, `F NTH C A LON - NWY`, `A MUN H`; "
        "retreats `A MUN R BOH`; builds `A BER B`, `F KIE B`; disbands `A MUN D`), or in plain words (`Munich to "
        "Burgundy`, `Ruhr supports Munich to Burgundy`). A unit you give no order holds.",
        "Your orders can be changed until the phase resolves, on any turn you have before it. If you never confirm "
        "them, the ones you last checked stand; if you never checked any, your units hold.",
        "When a draw is proposed, answer it with `draw accept` or `draw refuse` before you end your turn.",
        "",
        "Strategy guides, written by people for people, are in /run/opera/guides, some in folders of their own: "
        "read them if they help you." + "".join(f"\n- /run/opera/guides/{g}" for g in guides),
        "/run/opera/map.md lists every place and where it leads.",
        "Your folder is yours for this whole game: keep notes there as you like, in any files. Nobody else at the "
        "table can read it, and it is there on every turn you have.",
    ]
    return "\n".join(lines)


def _messages_said(messages, power):
    lines = []
    for m in messages:
        to = "to Everyone" if m["to"] == EVERYONE else ("to you" if m["to"] == power else f"to {country(m['to'])}")
        sender = "You" if m["from"] == power else country(m["from"])
        lines.append(f"- {sender}, {to}: {m['text']}")
    return "\n".join(lines)


def _happened(entry, places):
    lines = [f"## {entry['said']}"]
    for p in POWERS:
        given = entry["mine"].get(p) or []
        if given:
            lines.append(f"- {country(p)}: " + "; ".join(places.order_said(o) + (f" ({', '.join(r)})" if r else "")
                                                        for o, r in given))
    if len(lines) == 1:
        lines.append("- nobody had anything to order")
    return lines


def heard_from_others(state, power):
    return len([m for m in heard(state, power) if m["from"] != power])


def turn_prompt(state, power, kind, places):
    """What a player is told at the start of a turn: the phase, the board, what happened and was said since their
    last turn, a draw to answer, where their orders stand, and what this turn is for."""
    view, start = state["view"], state["start"]
    phase = view["phase"]
    seen = (state.get("seen") or {}).get(power) or {"history": 0, "messages": 0}
    left = years_left(phase, state["ends"], start)
    lines = [f"# Now: {phase_said(phase, start)}",
             f"The game ends after New Years Eve {state['ends']}: {left} year{'s' if left != 1 else ''} after this one."]
    if not state.get("seen", {}).get(power):
        lines += ["This is your first turn of the game."]
    lines += ["", "# The board", position(state, places, power)]
    new = state["history"][seen["history"]:]
    if new:
        lines += ["", "# What happened since your last turn"]
        for entry in new:
            lines += _happened(entry, places)
    said = heard(state, power)[seen["messages"]:]
    said = [m for m in said if m["from"] != power]
    lines += ["", "# Messages since your last turn", _messages_said(said, power) if said else "None."]
    mine = view["powers"][power]
    if state["vote"] and view["type"] == "M":
        answer = state["vote"]["accepts"].get(power)
        lines += ["", f"# A draw is proposed, by {', '.join(country(p) for p in state['vote']['by'])}",
                  "If everyone left accepts it, the game ends when this phase resolves, as a win shared by everyone "
                  "still in it. " + ("Answer it, with `draw accept` or `draw refuse`, before you end this turn."
                                      if answer is None else f"You have {'accepted' if answer else 'refused'} it; "
                                      "you may change your answer.")]
    if power in state["orders"]:
        given = "; ".join(places.order_said(o) for o in state["orders"][power]) or "every unit holds"
        lines += ["", "# Your orders", f"Confirmed: {given}. You may change them."]
    elif (state.get("checked") or {}).get(power):
        lines += ["", "# Your orders", "Checked, not confirmed: "
                  + "; ".join(places.order_said(o) for o in state["checked"][power]) + "."]
    talk = state["talk"]
    lines += ["", "# This turn"]
    if kind == "talk" and not talk.get("open"):
        last = (" It is the last round: after it, whoever was written to has a turn to read it and settle their "
                "orders, and nobody can write again before the phase resolves.") if talk["round"] >= ROUNDS else ""
        lines.append(f"Talk, round {talk['round']} of {ROUNDS}: write to whomever you like (`message`), at most once "
                     f"to each country and once to Everyone.{last}")
    elif kind == "talk":
        lines.append("Talk is open: write to whomever you like (`message`). Whoever you write to gets a turn to answer.")
    else:
        lines.append("Talk is over for this phase: this is your last turn before it resolves. Settle your orders.")
    if not to_order(state, power):
        lines.append("You have nothing to order this phase.")
    elif view["type"] == "A" and mine["adjust"] > 0:
        lines.append(f"You may build {mine['adjust']} unit{'s' if mine['adjust'] != 1 else ''}, each on a home supply "
                     "centre that is yours and empty: "
                     + "; ".join(sorted({o for legal in mine["orderable"].values() for o in legal if o != "WAIVE"}))
                     + ". Builds you do not give are not made.")
    elif view["type"] == "A" and mine["adjust"] < 0:
        lines.append(f"You have more units than supply centres: disband {-mine['adjust']}.")
    elif view["type"] == "R":
        lines.append("Each of your dislodged units retreats to a place it may, or disbands: "
                     + "; ".join(f"{loc}: " + " | ".join(legal) for loc, legal in mine["orderable"].items()) + ".")
    else:
        lines.append("Each of your units may be given an order; `where` says what one can do.")
    lines.append("End the turn with `confirm` (your orders as you last checked them, or as you give them) or "
                 "`end-turn`.")
    return "\n".join(lines)


# ── A turn: what a player does with their commands, inside the wall ─────────────────────────

def turn_for(state, power, kind, places):
    """A player's turn as the opera door keeps it (doors/opera-door.py): what they may see and do, and what they
    have done so far (outcome)."""
    view, talk = state["view"], state["talk"]
    recipients = []
    if kind == "talk":
        recipients = [p for p in alive(state) if p != power] + [EVERYONE]
    vote = None
    if state["vote"] and view["type"] == "M" and to_order(state, power):
        vote = {"by": state["vote"]["by"], "answer": state["vote"]["accepts"].get(power)}
    checked = (state.get("checked") or {}).get(power)
    confirmed = state["orders"].get(power)
    return {
        "power": power, "kind": kind, "phase": view["phase"], "said": phase_said(view["phase"], state["start"]),
        "type": view["type"], "press": state["press"], "round": (talk or {}).get("round"), "rounds": ROUNDS,
        "open": bool(talk and talk.get("open")), "recipients": recipients, "names": view["names"],
        "aliases": view.get("aliases") or {}, "map": state.get("map") or {}, "centres": view.get("centres") or [],
        "players": {p: state["players"][p] or "the owner" for p in POWERS},
        "powers": {p: {k: view["powers"][p][k] for k in ("units", "centers", "homes", "orderable", "adjust", "retreats")}
                   | {"out": p in state["out"]} for p in POWERS},
        "orders_due": to_order(state, power), "vote": vote,
        "prompt": turn_prompt(state, power, kind, places),
        "seen": {"history": len(state["history"]), "messages": len(heard(state, power))},
        "outcome": {"messages": [], "orders": list(checked if checked is not None else confirmed or []),
                    "guesses": {}, "confirmed": None, "draw": None, "propose": False, "ended": None, "report": ""},
        "before": {"confirmed": confirmed},
    }


def turn_places(turn):
    return Places(turn["names"], turn.get("aliases"))


def _unit_at(turn, place):
    """The unit standing at a place (any coast of it), and whose: (power, unit) or (None, None)."""
    for power, mine in turn["powers"].items():
        for unit in mine["units"]:
            if base(unit.split()[1]) == base(place):
                return power, unit
    return None, None


def _owner_of(turn, place):
    return next((p for p, mine in turn["powers"].items() if base(place) in [base(c) for c in mine["centers"]]), None)


def _find_place(turn, text, places):
    found, _ = places.find(_plain(text))
    return found[0] if found else None


def _whose(turn, power):
    return "your" if power == turn["power"] else f"{country(power)}'s"


def where(turn, text):
    """A place, as the map has it: what kind, whose, what stands there, and where an army and a fleet go from it;
    for one of your own units, what it may be ordered."""
    places = turn_places(turn)
    place = _find_place(turn, text, places)
    if not place:
        return f"where: no place called `{text}`. Give its name or its code: Burgundy, BUR."
    graph = turn["map"]
    here = base(place)
    kind = {"LAND": "inland", "COAST": "on the coast", "WATER": "at sea"}.get(graph.get("kind", {}).get(here), "")
    lines = [f"{places.said(here)} ({here}), {kind}" + (", a supply centre" if here in turn["centres"] else "") + "."]
    if here in turn["centres"]:
        owner = _owner_of(turn, here)
        lines.append("Its supply centre is " + (("yours." if owner == turn["power"] else f"{country(owner)}'s.")
                                                if owner else "nobody's yet: neutral."))
    power, unit = _unit_at(turn, here)
    lines.append(f"Standing there: {_whose(turn, power)} {unit_label(unit, places)}." if unit else "Nobody stands there.")
    army = graph.get("army", {}).get(here) or []
    lines.append("An army can move from here to: " + (", ".join(f"{places.said(p)} ({p})" for p in army) or "nowhere")
                 + "." if graph.get("kind", {}).get(here) != "WATER" else "Armies cannot go there.")
    coasts = sorted(p for p in graph.get("fleet", {}) if base(p) == here and "/" in p)
    if graph.get("kind", {}).get(here) == "LAND":
        lines.append("Fleets cannot go there: it is inland.")
    elif coasts:
        for coast in coasts:
            lines.append(f"A fleet on its {places.said(coast).split('(')[-1].rstrip(')')} ({coast}) can move to: "
                         + ", ".join(f"{places.said(p)} ({p})" for p in graph["fleet"][coast]) + ".")
    else:
        fleet = graph.get("fleet", {}).get(here) or []
        lines.append("A fleet can move from here to: " + (", ".join(f"{places.said(p)} ({p})" for p in fleet) or "nowhere") + ".")
    if power == turn["power"]:
        legal = turn["powers"][power]["orderable"].get(unit.split()[1]) or turn["powers"][power]["orderable"].get(here)
        if legal:
            lines.append("This phase it may: " + "; ".join(f"{places.order_said(o)} (`{o}`)" for o in legal) + ".")
    return "\n".join(lines)


def _steps(graph, kind, start):
    """How many moves from `start` each place is, for a kind of unit ("army", "fleet", or "any" for either): {place:
    moves}, by each place's base (a fleet's coasts counted as their place)."""
    moves = {}
    if kind == "any":
        for k in ("army", "fleet"):
            for place, n in _steps(graph, k, start).items():
                moves[place] = min(n, moves.get(place, n))
        return moves
    edges = graph.get(kind, {})
    frontier = [p for p in edges if base(p) == base(start)]
    seen = set(frontier)
    distance = 0
    while frontier:
        for p in frontier:
            moves.setdefault(base(p), distance)
        distance += 1
        nxt = []
        for p in frontier:
            for q in edges.get(p, []):
                if q not in seen:
                    seen.add(q)
                    nxt.append(q)
        frontier = nxt
    return moves


def _reaches(graph, unit, place):
    """Whether a unit could move to (or support into) a place next move."""
    kind, at = unit.split()[:2]
    edges = graph.get("army" if kind == "A" else "fleet", {})
    return any(base(q) == base(place) for q in edges.get(at, []))


def near(turn, text, moves=2):
    """What is within some moves of a place: the places, with who stands in each and whose supply centre it is, and
    the units that could move or support into it next move."""
    places = turn_places(turn)
    place = _find_place(turn, text, places)
    if not place:
        return f"near: no place called `{text}`. Give its name or its code: Burgundy, BUR."
    moves = max(1, min(int(moves), 4))
    graph = turn["map"]
    distance = _steps(graph, "any", place)
    lines = [f"Within {moves} move{'s' if moves != 1 else ''} of {places.said(base(place))} (by army or fleet):"]
    for d in range(1, moves + 1):
        here = sorted(p for p, n in distance.items() if n == d)
        if not here:
            continue
        said = []
        for p in here:
            notes = []
            power, unit = _unit_at(turn, p)
            if unit:
                notes.append(f"{_whose(turn, power)} {unit.split()[0]}")
            if p in turn["centres"]:
                owner = _owner_of(turn, p)
                notes.append(f"{_whose(turn, owner)} centre" if owner else "neutral centre")
            said.append(places.said(p) + (f" [{', '.join(notes)}]" if notes else ""))
        lines.append(f"- {d} move{'s' if d != 1 else ''} away: " + "; ".join(said))
    able = []
    for power, mine in turn["powers"].items():
        for unit in mine["units"]:
            if _reaches(graph, unit, place):
                able.append(f"{_whose(turn, power)} {unit_label(unit, places)}")
    lines.append(f"Next move, these could move into {places.said(base(place))} or support a move into it: "
                 + ("; ".join(able) or "none") + ".")
    return "\n".join(lines)


def path(turn, start_text, end_text, kind=None):
    """The shortest way from one place to another for an army or a fleet, on an empty board and without convoys."""
    places = turn_places(turn)
    start, end = _find_place(turn, start_text, places), _find_place(turn, end_text, places)
    if not start or not end:
        return f"path: no place called `{start_text if not start else end_text}`. Give names or codes: Kiel, KIE."
    if kind is None:
        _, unit = _unit_at(turn, start)
        kind = "fleet" if unit and unit.startswith("F") else "army"
    graph = turn["map"].get(kind, {})
    frontier = [p for p in graph if base(p) == base(start)]
    came = {p: None for p in frontier}
    goal = None
    while frontier and goal is None:
        nxt = []
        for p in frontier:
            if base(p) == base(end):
                goal = p
                break
            for q in graph.get(p, []):
                if q not in came:
                    came[q] = p
                    nxt.append(q)
        frontier = nxt
    a = "An army" if kind == "army" else "A fleet"
    if goal is None:
        why = {"army": " (armies stay on land; one can cross the sea only by convoy)",
               "fleet": " (fleets stay at sea and on coasts)"}[kind]
        return f"{a} cannot get from {places.said(base(start))} to {places.said(base(end))}{why}."
    route = []
    while goal is not None:
        route.append(goal)
        goal = came[goal]
    route.reverse()
    steps = len(route) - 1
    return (f"{a} from {places.said(base(start))} to {places.said(base(end))}: {steps} move{'s' if steps != 1 else ''}, "
            f"on an empty board" + (" and without convoys" if kind == "army" else "") + ": "
            + " → ".join(places.said(p) for p in route) + ".")


def map_note(graph, names):
    """Every place and where it leads, for players to read whole (/run/opera/map.md)."""
    places = Places(names)
    lines = ["# The map", "", "Each place, its code, and where an army and a fleet can move from it. A place with two "
             "coasts is a fleet's by its coast.", ""]
    for here in sorted(p for p in graph.get("kind", {}) if "/" not in p):
        kind = graph["kind"][here]
        if kind not in ("LAND", "COAST", "WATER"):
            continue
        lines.append(f"## {places.said(here)} ({here}), {kind.lower()}")
        if kind != "WATER":
            lines.append("- army: " + ", ".join(graph["army"].get(here) or []))
        coasts = sorted(p for p in graph["fleet"] if base(p) == here and "/" in p)
        for p in coasts or ([here] if kind != "LAND" else []):
            lines.append(f"- fleet{' ' + p if p != here else ''}: " + ", ".join(graph["fleet"].get(p) or []))
        lines.append("")
    return "\n".join(lines)


def _orders_in(args):
    """The orders written in a command's words: one each, or several on a line split by ; or new lines."""
    found = []
    for arg in args:
        found += [o.strip() for o in re.split(r"[;\n]", arg) if o.strip()]
    return found


def _read_for(turn, written, places):
    """One order, whoever's unit it is for: (power, location or None, the order or None, what to say)."""
    me = turn["power"]
    mine = turn["powers"][me]
    if turn["type"] == "A":
        every = sorted({o for legal in mine["orderable"].values() for o in legal})
        order, problem = read_order(written, every, places)
        return me, None, order, problem
    found, _ = places.find(_plain(written))
    # Your own units first: "Burgundy from Munich" is Munich's order when Munich is yours.
    powers = [me] + [p for p in POWERS if p != me]
    for place in found:
        for power in powers:
            for loc, legal in turn["powers"][power]["orderable"].items():
                if base(loc) == base(place):
                    order, problem = read_order(written, legal, places, home=loc)
                    return power, loc, order, problem
    return None, None, None, "it names no unit that can be ordered this phase"


def _settled(turn, orders, guesses, settle, places):
    """What would happen: the phase resolved by the rules engine with your orders and your guesses at the others',
    every other unit holding, said in words."""
    me = turn["power"]
    given = {me: list(orders)} if orders else {}
    for power, theirs in guesses.items():
        if theirs:
            given[power] = list(theirs.values()) if isinstance(theirs, dict) else list(theirs)
    reply = settle(given)
    lines = []
    if reply.get("refused"):
        lines += [f"- the rules refuse `{o}`: {why}" for o, why in reply["refused"].items()]
    guessed = [f"{country(p)}: " + "; ".join(places.order_said(o) for o in (g.values() if isinstance(g, dict) else g))
               for p, g in guesses.items() if g]
    if turn["type"] != "A":
        lines.append(("Assumed, your guesses: " + "; ".join(guessed) + ". Every other unit holds." if guessed else
                      "Assumed: every other country's units hold (you guessed no one's orders)."))
    results, after = reply.get("results") or {}, reply.get("after") or {}

    def outcome(unit, order):
        said = [r for r in results.get(unit, []) if r]
        if turn["type"] != "M":
            return places.order_said(order) + (f": {', '.join(said)}" if said else "")
        kind = shape(order)[0]
        if "dislodged" in said:
            return f"{places.order_said(order)}: dislodged" + (", and its move fails" if kind == "move" else "")
        if kind == "move":
            return f"{places.order_said(order)}: " + (f"fails ({', '.join(said)})" if said else "succeeds")
        return f"{places.order_said(order)}: " + (", ".join(said) if said else "stands")
    lines.append("What would happen:")
    for owner in [me] + [p for p in POWERS if p != me]:
        taken = (reply.get("taken") or {}).get(owner) or []
        theirs = turn["powers"][owner]
        ordered = {" ".join(o.split()[:2]) for o in taken}
        holding = [u for u in theirs["units"] if u not in ordered] if turn["type"] == "M" else []
        if owner == me:
            for order in taken:
                lines.append(f"- yours: {outcome(' '.join(order.split()[:2]), order)}")
            for unit in holding:
                said = results.get(unit, [])
                lines.append(f"- yours: {unit_label(unit, places)} holds" + (": dislodged" if "dislodged" in said else ""))
            continue
        for order in taken:
            lines.append(f"- {country(owner)}'s: {outcome(' '.join(order.split()[:2]), order)}")
        for unit in holding:
            if "dislodged" in results.get(unit, []):
                lines.append(f"- {country(owner)}'s: {unit_label(unit, places)} holds: dislodged")
    changes = []
    for power in POWERS:
        before = set(turn["powers"][power]["centers"])
        now = set(after.get(power, {}).get("centers", before))
        if now - before:
            changes.append(f"{country(power) if power != me else 'you'} take {', '.join(places.said(c) for c in sorted(now - before))}")
    if changes:
        lines.append("Supply centres after this: " + "; ".join(changes) + ".")
    elif turn["phase"].startswith("F") and turn["type"] == "M":
        lines.append("No supply centre would change hands" + (" until Fall's retreats are done" if any(
            (after.get(p) or {}).get("retreats") for p in POWERS) else "") + ".")
    if turn["type"] == "M":
        risks = []
        mine_places = {base(order.split()[1]) for order in orders} | {base(u.split()[1]) for u in turn["powers"][me]["units"]}
        for order in orders:
            kind, targets, _ = shape(order)
            if kind == "move":
                mine_places.add(base(targets[0]))
        for power in POWERS:
            if power == me or guesses.get(power):
                continue
            for unit in turn["powers"][power]["units"]:
                hits = sorted(places.said(p) for p in mine_places if _reaches(turn["map"], unit, p))
                if hits:
                    risks.append(f"{country(power)}'s {unit_label(unit, places)} can reach {', '.join(hits)}")
        if risks:
            lines.append("Not guessed, and able to move or support into where your units are or go: " + "; ".join(risks)
                         + ". Give them orders in a check to see what they could do.")
    return "\n".join(lines)


def _orders_now(turn):
    out = turn["outcome"]["orders"]
    return list(out.values()) if isinstance(out, dict) else list(out)


def _check(turn, args, settle):
    """check ORDERS...: your orders (each unit's latest kept) and guesses at others' (only these), tried."""
    places = turn_places(turn)
    me = turn["power"]
    if not turn["orders_due"] or not (turn["powers"][me]["orderable"] or turn["type"] == "A" and turn["powers"][me]["adjust"]):
        return "You have nothing to order this phase.", None
    written = _orders_in(args)
    mine = {" ".join(o.split()[:2]): o for o in _orders_now(turn)} if turn["type"] != "A" else None
    builds = list(_orders_now(turn)) if turn["type"] == "A" else None
    guesses, read, problems = {}, [], []
    new_builds = []
    for text in written:
        power, loc, order, problem = _read_for(turn, text, places)
        if order is None:
            problems.append(f"- ✗ `{text}`: {problem}")
            continue
        if power == me:
            if turn["type"] == "A":
                new_builds.append(order)
            else:
                mine[" ".join(order.split()[:2])] = order
            read.append(f"- ✓ {places.order_said(order)}" + (f" (read from `{text}`)" if text.strip().upper() != order else ""))
        else:
            guesses.setdefault(power, {})[loc] = order
            read.append(f"- ✓ {country(power)}, your guess: {places.order_said(order)}")
    if turn["type"] == "A":
        if new_builds or not written:
            adjust = abs(turn["powers"][me]["adjust"])
            kept, used = [], set()
            for order in new_builds or builds:
                if order == "WAIVE" or base(order.split()[1]) in used:
                    continue
                if len(kept) < adjust:
                    kept.append(order)
                    used.add(base(order.split()[1]))
            builds = kept
        turn["outcome"]["orders"] = builds
    else:
        turn["outcome"]["orders"] = mine
    turn["outcome"]["guesses"] = guesses
    orders = _orders_now(turn)
    lines = (["Read:"] + read + problems) if written else []
    lines.append("Your orders as they stand: " + ("; ".join(places.order_said(o) for o in orders) or
                                                  ("no builds" if turn["type"] == "A" else "every unit holds")) + ".")
    report = _settled(turn, orders, guesses, settle, places)
    turn["outcome"]["report"] = report
    return "\n".join(lines + [report]), problems


def _draw_owed(turn):
    return bool(turn["vote"]) and turn["vote"].get("answer") is None and turn["outcome"]["draw"] is None


DRAW_OWED = ("A draw is proposed, by {by}, and you have not answered it. Answer it first: `draw accept` or "
             "`draw refuse`.")


# The commands that only look (they change nothing but the orders last checked), and what is said when a player asks
# one again just as before and is told the same: a model can go round and round them instead of ending its turn.
LOOKS = ("where", "near", "path", "situation", "check")
SAME_AGAIN = ("You asked exactly this before in this turn, and the answer is the same. When your orders are as you "
              "want them, `confirm`; or `end-turn` to leave them as they stand.")


def turn_command(turn, command, args, settle):
    """One command a player ran in their turn: (what to tell them, whether it ended their turn). settle(orders) asks
    the rules engine what would happen ({power: [orders]} -> its `try` reply). Counts what they ran (a turn whose run
    dies counts once they have run something), and says so when a look is asked again and answered the same."""
    said, ended = _turn_command(turn, command, args, settle)
    turn["commands"] = turn.get("commands", 0) + 1
    if command in LOOKS and not ended:
        asked = turn.setdefault("asked", {})
        key, answer = json.dumps([command] + list(args)), hashlib.sha1(said.encode()).hexdigest()
        if asked.get(key) == answer:
            said += "\n\n" + SAME_AGAIN
        else:
            asked[key] = answer
    return said, ended


def _turn_command(turn, command, args, settle):
    places = turn_places(turn)
    out = turn["outcome"]
    if out["ended"]:
        return "Your turn is over: nothing more can be done in it.", True
    if command == "where":
        return (where(turn, " ".join(args)) if args else "where PLACE: say which place."), False
    if command == "near":
        moves = 2
        if len(args) > 1 and args[-1].isdigit():
            moves, args = int(args[-1]), args[:-1]
        return (near(turn, " ".join(args), moves) if args else "near PLACE [MOVES]: say which place."), False
    if command == "path":
        kind = None
        if args and args[-1].lower() in ("army", "fleet"):
            kind, args = args[-1].lower(), args[:-1]
        if len(args) != 2:
            return 'path FROM TO [army|fleet]: two places, in quotes if a name has spaces: path Kiel "North Sea"', False
        return path(turn, args[0], args[1], kind), False
    if command == "situation":
        lines = [turn["prompt"], "", "# So far this turn"]
        if out["messages"]:
            lines.append("Written: " + "; ".join(f"to {country(to)}: {text}" for to, text in out["messages"]))
        orders = _orders_now(turn)
        lines.append("Your orders as they stand: " + ("; ".join(places.order_said(o) for o in orders) or "none given")
                     + (" (confirmed)" if out["confirmed"] is not None else ""))
        return "\n".join(lines), False
    if command == "message":
        if not turn["recipients"]:
            return ("There is no talk in this game." if turn["press"] == "gunboat" else
                    "Talk is over for this phase: no more messages go out before it resolves."), False
        if len(args) < 2 or not " ".join(args[1:]).strip():
            return 'message TO "what you say": TO is a country, or Everyone.', False
        name = args[0].strip().lower()
        to = EVERYONE if name in ("everyone", "all", "everybody") else next(
            (p for p in turn["recipients"] if country(p).lower() == name), None)
        if to is None or to not in turn["recipients"]:
            return (f"message: `{args[0]}` is not someone you can write to. You can write to: "
                    + ", ".join(country(p) for p in turn["recipients"]) + "."), False
        text = " ".join(args[1:]).strip()
        if turn["open"]:
            out["messages"].append([to, text])
            return (f"Sent to {country(to)}. It is delivered as your turn ends, and "
                    + ("everyone" if to == EVERYONE else country(to))
                    + " gets a turn to read it and answer."), False
        replaced = any(t == to for t, _ in out["messages"])
        out["messages"] = [[t, x] for t, x in out["messages"] if t != to] + [[to, text]]
        last = turn["round"] >= turn["rounds"]
        return ((f"Replaced your earlier message to {country(to)} this round. " if replaced else "")
                + f"Queued for {country(to)}: every message of round {turn['round']} is delivered together once "
                + "everyone has written. " + ("This is the last round, so they can read it and settle their orders, "
                                              "but cannot answer before the phase resolves." if last else
                                              f"They read it in round {turn['round'] + 1}, and can answer then.")), False
    if command == "draw":
        word = (args[0].lower() if args else "")
        if word == "propose":
            out["propose"] = True
            return ("Proposed. Everyone left is asked at the next moves, and if all of them accept, the game ends then "
                    "as a win shared by everyone still in it."), False
        if word in ("accept", "refuse"):
            if not turn["vote"]:
                return "No draw is proposed for you to answer now. `draw propose` proposes one.", False
            out["draw"] = word == "accept"
            return (f"You {'accept' if word == 'accept' else 'refuse'} the draw proposed by "
                    f"{', '.join(country(p) for p in turn['vote']['by'])}. You may change your answer until the phase "
                    "resolves."), False
        if turn["vote"]:
            return (f"A draw is proposed, by {', '.join(country(p) for p in turn['vote']['by'])}: `draw accept` or "
                    "`draw refuse`."), False
        return "draw propose | accept | refuse", False
    if command == "check":
        if not args:
            return 'check ORDERS...: give orders in quotes, one each: check "A MUN - BUR" "Ruhr supports Munich to Burgundy"', False
        return _check(turn, args, settle)[0], False
    if command == "confirm":
        if _draw_owed(turn):
            return DRAW_OWED.format(by=", ".join(country(p) for p in turn["vote"]["by"])), False
        if not turn["orders_due"]:
            out["ended"] = "end-turn"
            return "You have nothing to order this phase. Your turn ends.", True
        if args:
            said, problems = _check(turn, args, settle)
            if problems:
                return said + "\n\nNot confirmed: an order could not be read. Correct it and confirm again.", False
        else:
            said = ""
            if not out["report"]:
                out["report"] = _settled(turn, _orders_now(turn), out["guesses"], settle, places)
            said = out["report"]
        out["confirmed"] = _orders_now(turn)
        out["ended"] = "confirm"
        given = "; ".join(places.order_said(o) for o in out["confirmed"]) or (
            "no builds" if turn["type"] == "A" else "every unit holds")
        more = (" You may still change them if you have another turn before the phase resolves."
                if turn["kind"] == "talk" else "")
        return f"Confirmed: {given}. Your turn ends.{more}\n\nAs you last tried it:\n{said}", True
    if command == "end-turn":
        if _draw_owed(turn):
            return DRAW_OWED.format(by=", ".join(country(p) for p in turn["vote"]["by"])), False
        out["ended"] = "end-turn"
        if not turn["orders_due"]:
            return "Your turn ends.", True
        if turn["kind"] == "talk":
            return "Your turn ends. Your orders are not confirmed; you can settle them on a later turn.", True
        if turn["before"]["confirmed"] is not None:
            return "Your turn ends. The orders you confirmed earlier stand.", True
        orders = _orders_now(turn)
        return ("Your turn ends. " + ("The orders you last checked stand: " + "; ".join(places.order_said(o) for o in orders)
                                      + "." if orders else "You checked none, so your units hold.")), True
    return f"opera: no such command: {command}", False


def apply_turn(state, power, turn):
    """A player's finished turn, taken into the game: what they wrote, their orders, their word on a draw."""
    out = turn["outcome"]
    kind = turn["kind"]
    if kind == "talk" and state["talk"]:
        send(state, power, [(to, text) for to, text in out["messages"]])
    if out["propose"] and power not in state["proposals"]:
        state["proposals"].append(power)
    if out["draw"] is not None and state["vote"] and state["view"]["type"] == "M":
        state["vote"]["accepts"][power] = out["draw"]
    orders = _orders_now(turn)
    state.setdefault("checked", {})
    if orders:
        state["checked"][power] = orders
    state.setdefault("confirmed", {})
    if out["ended"] == "confirm":
        state["orders"][power] = list(out["confirmed"])
        state["confirmed"][power] = heard_from_others(state, power)
    elif kind == "orders":
        if power not in state["orders"]:
            state["orders"][power] = list(state["checked"].get(power) or [])
        state["confirmed"][power] = heard_from_others(state, power)
    state.setdefault("seen", {})[power] = turn["seen"]


# ── Recaps: a character leaving the table ───────────────────────────────────────────────────

def standing(state, power):
    """How the game ended for a player, in a line."""
    over = state["over"] or {}
    if power in state["out"] and power not in over.get("winners", []):
        return f"you were knocked out in {state.get('out_when', {}).get(power, 'the game')}"
    winners = over.get("winners") or []
    if over.get("how") == "solo" and winners == [power]:
        return "you won it outright"
    if power in winners:
        others = [country(p) for p in winners if p != power]
        return (f"you survived to the end and shared the win {len(winners)} ways, with {', '.join(others)}"
                if others else "you won it outright")
    if over.get("how") == "solo":
        return f"{country(winners[0])} won it outright"
    return "the game ended"


def reflect_prompt(state, power):
    """A character's last turn of a game, in the same conversation as all their turns: time to look back on it, and
    keep what they like of it in their memory."""
    return (f"# The game is over\n\nThe game of Opera called {state['name']} is over for you: {standing(state, power)}. "
            f"You played {country(power)}. It was a game: everyone at the table was playing, the promises and betrayals "
            "were moves in it, and it has ended.\n\n"
            "Take what time you like to look back on it and arrange your thoughts. The whole game is in /run/opera/game: "
            "history.md has every order of every phase and what came of it, and talk/ every conversation you were in, "
            "and the table's. Your notes are in your folder.\n\n"
            "Keep whatever you want to remember of it in your memory: a line with `remember`, or pages of your own in "
            "your memory's folder. You may keep as much as you like, even the whole game's moves and talk. What you "
            "learned about playing, and about the others as players, is worth keeping for the next game.\n\n"
            "When you are done, reply with a page about the game in your own voice: what happened, who you trusted, "
            "who kept their word and who did not, and what you will remember of the others. It is kept in your memory "
            "as the game's own page.")


def recap_page(state, power, who, text):
    over = standing(state, power)
    return (f"# Opera: {state['name']}\n\n*A game of Opera I played as {country(power)}, "
            f"{state['start']} to {state['ends']}: {over}. It was a game.*\n\n{text.strip()}\n")


# ── The page: the game as the owner sees it ─────────────────────────────────────────────────

YOUR_MOVE = "## Your move"
READY = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+Ready\b", re.MULTILINE)
PROPOSE = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+Propose a draw\b", re.MULTILINE)
ACCEPT = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+Accept the draw\b", re.MULTILINE)
# The page's last section, apart from the boxes of a normal turn.
ENDING = "## Ending the game"
END_EARLY = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+End the game early\b", re.MULTILINE)
GO_ON = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+Continue the game\b", re.MULTILINE)
DELETE = re.compile(r"^\s*[-*]\s+\[([ xX])\]\s+Delete this game\b", re.MULTILINE)
TO = re.compile(r"^###\s+To\s+(.+?)\s*$")
ORDER_LINE = re.compile(r"^((?:[AF] [^:\n]+?)|(?:Build|Disband) \d+)(?: \(dislodged\))?:[ \t]*(.*)$")
MARK = re.compile(r"\s+[✓✗]\s.*$")


def unit_label(unit, places):
    kind, loc = unit.split()[:2]
    return f"{kind} {places.said(loc)}"


def form_lines(state, places):
    """The owner's order lines: [(label, location or None, what they wrote)], as the page shows them."""
    power = state["you"]
    mine = state["view"]["powers"][power]
    written = state["form"].get("orders", {})
    lines = []
    if state["view"]["type"] == "A":
        word = "Build" if mine["adjust"] > 0 else "Disband"
        for i in range(1, abs(mine["adjust"]) + 1):
            label = f"{word} {i}"
            lines.append((label, None, written.get(label, "")))
        return lines
    units = {u.split()[1]: u for u in mine["units"]}
    units.update({u.split()[1]: u for u in mine["retreats"]})
    for loc in mine["orderable"]:
        unit = units.get(loc) or f"A {loc}"
        label = unit_label(unit, places)
        lines.append((label, loc, written.get(label, "")))
    return lines


def read_form(text):
    """What the owner wrote in the page's Your move: ({"to": {country: text}, "orders": {label: text}},
    ready, propose, accept)."""
    section = re.search(r"^## Your move[ \t]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not section:
        return {"to": {}, "orders": {}}, False, False, False
    body = section.group(1)
    said, orders, to, buffer = {}, {}, None, []
    def close():
        if to is not None:
            said[to] = settings.plain("\n".join(buffer)).strip()  # a link as the words it shows
    for line in body.splitlines():
        heading = TO.match(line)
        if heading:
            close()
            to, buffer = heading.group(1).strip(), []
            continue
        if line.startswith("### ") or line.startswith("> ") or re.match(r"^\s*[-*]\s+\[[ xX]\]", line):
            close()
            to, buffer = None, []
            continue
        order = ORDER_LINE.match(line)
        if order and to is None:
            orders[order.group(1)] = MARK.sub("", order.group(2)).strip()
            continue
        if to is not None:
            buffer.append(line)
    close()
    ticked = lambda pattern: bool((m := pattern.search(body)) and m.group(1) != " ")
    return {"to": said, "orders": orders}, ticked(READY), ticked(PROPOSE), ticked(ACCEPT)


def read_ending(text):
    """What the owner ticked under the page's Ending the game: (end early, continue, delete)."""
    section = re.search(r"^## Ending the game[ \t]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    body = section.group(1) if section else ""
    ticked = lambda pattern: bool((m := pattern.search(body)) and m.group(1) != " ")
    return ticked(END_EARLY), ticked(GO_ON), ticked(DELETE)


def ending(state):
    """The page's Ending the game: ending a game early, carrying on one that was, and deleting one that is
    over. Kept apart from Your move, so none is ticked by mistake on a normal turn."""
    over, you = state["over"], state["you"]
    lines = ["", ENDING, ""]
    if not over:
        shown = ", and every conversation and every player's folder is shown" if you else ""
        return lines + ["- [ ] End the game early: it stops where it is, nobody wins, and the characters will "
                        f"not remember it{shown}", "",
                        "To delete the game, end it early here; once it is over, a box to delete it takes this "
                        "one's place. Or delete its folder: visor forgets a game whose page is gone."]
    if over.get("how") == "early":
        hidden = ", and the others' talk and folders are hidden again" if you else ""
        lines += [f"- [ ] Continue the game: it goes on from where it stopped{hidden}", ""]
    return lines + ["- [ ] Delete this game: its folder and everything in it, for good"]


def owner_orders(state, places):
    """The owner's order lines read (read_order): ([(label, written, order or None, what to say)], all taken)."""
    power = state["you"]
    mine = state["view"]["powers"][power]
    every = sorted({o for legal in mine["orderable"].values() for o in legal})
    read, fine = [], True
    for label, loc, written in form_lines(state, places):
        legal = mine["orderable"][loc] if loc else every
        if loc is None and not written.strip():
            order, problem = ("WAIVE", "") if mine["adjust"] > 0 else (None, "say which unit to disband")
        else:
            order, problem = read_order(written, legal, places, home=loc)
        read.append((label, written, order, problem))
        fine = fine and order is not None
    return read, fine


def _table(state, places, link=str):
    lines = ["| Country | Played by | Supply centres | Units |", "|---|---|---|---|"]
    for power in POWERS:
        mine = state["view"]["powers"][power]
        # A link's | is escaped in a table, where it would start the next cell.
        who = link(state["players"][power]).replace("|", "\\|") if state["players"][power] else "you"
        if power in state["out"]:
            lines.append(f"| {country(power)} | {who} | out | |")
            continue
        lines.append(f"| {country(power)} | {who} | {len(mine['centers'])} | "
                     + ", ".join(unit_label(u, places) for u in mine["units"]) + " |")
    return lines


def page(state, places, map_file, waiting_on=(), news=(), link=str, last_map=None, orders_drawn=False):
    """The visor part of a game's page, below the owner's own lines: where it stands, the map,
    what is new for the owner, and what they can do now. last_map: the map of the phase before, with
    everyone's orders on it, shown above; orders_drawn: whether the map now has the owner's orders on it,
    as visor reads them."""
    view, start = state["view"], state["start"]
    phase = view["phase"]
    you = state["you"]
    lines = [f"## Opera, {phase_said(phase, start) if not state['over'] else 'the end'}", ""]
    if state["over"]:
        over = state["over"]
        winners = over.get("winners") or []
        how = over.get("how")
        if how == "early":
            lines += [f"**Ended early, in {phase_said(over['phase'], start)}:** nobody won, and the characters "
                      "will not remember it.", ""]
        else:
            lines += [{"solo": f"**{country(winners[0])} won it outright** ({link(state['players'][winners[0]]) if state['players'][winners[0]] else 'you'}).",
                       "draw": f"**A draw, agreed by everyone left:** the win is shared {len(winners)} ways.",
                       "end": f"**The end year came:** the win is shared {len(winners)} ways."}.get(how, ""), "",
                      "Sharing the win: " + ", ".join(f"{country(p)} ({link(state['players'][p]) if state['players'][p] else 'you'})"
                                                      for p in winners), ""]
    else:
        left = years_left(phase, state["ends"], start)
        who = f"**You play {country(you)}.** " if you else "**Seven characters play this one by themselves.** "
        if you and you in state["out"]:
            who = f"**You played {country(you)}, and are out of the game.** It goes on without you. "
        lines += [who + f"The game ends after New Years Eve {state['ends']} ({left} year{'s' if left != 1 else ''} after "
                  f"this one); whoever is left then shares the win. {WIN} supply centres is a win of one's own. "
                  f"Communication: {SAID[state['press']].capitalize()}.", ""]
    if last_map and state["history"]:
        lines += [f"**{state['history'][-1]['said']}: everyone's orders.**", "", f"![[{last_map}]]", ""]
    lines += [f"**{phase_said(phase, start) if not state['over'] else 'The end'}: the board now**"
              + (", with your orders as visor reads them." if orders_drawn else "."), "",
              f"![[{map_file}]]", ""] + _table(state, places, link) + [""]
    if news:
        lines += ["### New for you", ""] + [f"> **{country(m['from'])}**"
                                            + (" (to Everyone)" if m["to"] == EVERYONE else "") + f": {m['text']}"
                                            for m in news] + [""]
    if state["read"].get(you) and not state["over"]:
        lines += ["### How your last orders were read", ""] + [f"- {line}" for line in state["read"][you]] + [""]
    lines += [YOUR_MOVE, ""]
    done = lambda: "\n".join(lines + ending(state)) + "\n"
    waiting = f" Waiting for: {', '.join(waiting_on)}." if waiting_on else ""
    if state["over"] or not you or you in state["out"]:
        over = state["over"]
        lines += ["Nothing: " + (("the game was ended early." if over.get("how") == "early" else "the game is over.")
                                 if over else "you are watching." + waiting)]
        return done()
    talk, form = state["talk"], state["form"]
    if talk and not talk.get("open") and you in talk["written"]:
        lines += ["Your messages are in." + waiting]
        return done()
    if talk:
        if talk.get("open"):
            lines += ["Write under a heading to send it: it goes once this note has been left alone a little, and "
                      "answers come as they are written. Leave a heading empty to send nothing.", ""]
        else:
            lines += [f"Round {talk['round']} of {ROUNDS}. Write under a heading to send it; leave it empty to send "
                      "nothing. Everyone's messages of a round are delivered together, once all have written and you "
                      "tick Ready." + (" Orders follow this round." if talk["round"] >= ROUNDS else ""), ""]
        for power in [p for p in alive(state) if p != you] + [EVERYONE]:
            lines += [f"### To {country(power)}", "", form.get("to", {}).get(country(power), ""), ""]
        if not talk.get("open"):
            lines += ["- [ ] Ready: send these"]
            return done()
    if you in state["orders"]:
        given = "; ".join(places.order_said(o) for o in state["orders"][you]) or "nothing to order"
        lines += [f"Your orders are in: {given}." + waiting]
        return done()
    if not to_order(state, you):
        if talk:
            lines += ["- [ ] Ready: I have said what I have to say"]
        else:
            lines += ["Nothing to order this phase." + waiting]
        return done()
    mine = view["powers"][you]
    head = {"A": (f"Build up to {mine['adjust']}: write what and where (`army in Vienna`), or leave a line empty to "
                  "build nothing there." if mine["adjust"] > 0 else
                  f"Disband {-mine['adjust']}: write which unit (`army in Vienna`)."),
            "R": "Each dislodged unit retreats (`to Albania`) or disbands (`disband`).",
            "M": "Change what follows each colon, in your own words: `to Galicia`, `support Vienna to Galicia`, "
                 "`convoy Naples to Tunis`, `hold`. Visor says how it reads each one below them, and draws "
                 "them on the map."}[view["type"]]
    lines += [f"### Orders, {phase_said(phase, start)}", "", head, ""]
    read = owner_orders(state, places)[0]
    # Your lines are left exactly as you wrote them: what visor makes of each goes below, so that visor writing
    # the page back never changes a line you may be changing too (two edits to one line, merged by sync, double it).
    for label, written, order, problem in read:
        lines.append(f"{label}: {written}".rstrip())
    readings = [f"- {label}: " + (f"✓ {places.order_said(order)}" if order else f"✗ {problem}")
                for label, written, order, problem in read if written.strip()]
    if readings:
        lines += ["", "How visor reads them:", ""] + readings
    lines += ["", "> [!note]- What each can do"]
    for loc, legal in mine["orderable"].items():
        lines.append(f"> - **{places.said(loc)}:** " + "; ".join(places.order_said(o) for o in legal))
    lines += ["", "- [ ] Ready: lock these orders in" + (" (and I have said what I have to say)" if talk else ""),
              "", "- [ ] Propose a draw"]
    if state["vote"] and view["type"] == "M":
        lines += ["", f"- [ ] Accept the draw ({', '.join(country(p) for p in state['vote']['by'])} proposed it)"]
    return done()

def talk_note(a, b, messages, start):
    """A conversation's note: between two countries, or b = EVERYONE for the table's."""
    title = "Everyone" if b == EVERYONE else f"{country(a)} and {country(b)}"
    lines = [f"# {title}", ""]
    when = None
    for m in messages:
        heading = phase_said(m["phase"], start) + (f", round {m['round']}" if m.get("round") else "")
        if heading != when:
            lines += [f"## {heading}", ""]
            when = heading
        lines += [f"**{country(m['from'])}:** {m['text']}", ""]
    return "\n".join(lines)


def conversations(messages):
    """Messages by conversation: {(a, b) or (EVERYONE, EVERYONE): [messages]}, a before b."""
    found = {}
    for m in messages:
        key = (EVERYONE, EVERYONE) if m["to"] == EVERYONE else tuple(sorted((m["from"], m["to"]), key=POWERS.index))
        found.setdefault(key, []).append(m)
    return found


def history_entry(state, resolved, orders, results, places):
    """A resolved phase, kept for the history and for what players are told next."""
    mine = {}
    for power, given in orders.items():
        mine[power] = [(o, results.get(" ".join(o.split()[:2]), [])) for o in given]
    return {"phase": resolved, "said": phase_said(resolved, state["start"]), "mine": mine,
            "centres": {p: len(state["view"]["powers"][p]["centers"]) for p in POWERS}}


def history_note(state, places):
    lines = [f"# {state['name']}: what happened", ""]
    for entry in state["history"]:
        lines += [f"## {entry['said']}", ""]
        for power in POWERS:
            given = entry["mine"].get(power) or []
            if given:
                lines.append(f"- **{country(power)}:** " + "; ".join(
                    places.order_said(o) + (f" ({', '.join(r)})" if r else "") for o, r in given))
        if entry["phase"][-1] in ("M", "A") and entry["phase"][0] in ("F", "W"):
            lines += ["", "Supply centres: " + ", ".join(f"{country(p)} {n}" for p, n in entry["centres"].items())]
        lines.append("")
    return "\n".join(lines)
