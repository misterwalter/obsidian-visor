"""Opera (opera.py): games of alliances and betrayal played by visor's characters, and the owner if
they like, each game a folder of its own in opera/.

A game moves a step at a time (opera_step): one character's answer, a sealed round delivered, or a
phase resolved. Each step is a piece of work in the queue (work_queue): a character's answer is idle
work, and gives way to anything new in inbox/; what the owner's Ready lets happen is theirs, and goes
first. What the owner writes in a game's page is read each pass (sync_operas).

A game is its folder, and the folder is all of it. The game itself (the rules engine's game.json and
the state: every message, notebook and order) is kept beside the notes, hidden, in the folder's
.visor/: the notes app does not show a folder whose name starts with a dot, and Obsidian Sync never
copies one. The rest of the folder shows what its reader may see: in a game only characters play,
everything as it happens; in one the owner plays, their own conversations and the table's, and the
rest once the game is over. A game whose page is gone is forgotten (tidy_operas): the owner deleted
it, or moved it out of opera/ to keep what they can see of it.
"""

import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time

import characters
import game
import livelog
import media
import memory
import notefiles
import opera
import runs

from dispatcher.notes import (_stamp, copy_in, HARNESS, HERE, IDLE, move, slug, split_note, THINKING, unflagged,
                              write_file)

ENGINE = os.path.join(HERE, "opera_engine.py")
MAPS, TALK, NOTEBOOKS, HISTORY = "maps", "talk", "memory", "history.md"
WORKSPACES, LOGS = "workspaces", "logs"   # each player's folder for the game, and (hidden) the logs of their turns
GUIDES = "guides"   # opera/guides/: for every game's players to read
SESSIONS = "sessions"
# What a character's turn of each kind is, as the queue and STATUS.md say it.
DOING = {"talk": "takes a turn", "orders": "settles their orders", "recap": "looks back on the game"}   # each player's conversation, in the game's record
RECORD = ".visor"  # the game itself, in its folder: hidden from the notes app and from Obsidian Sync
RETRY = 1800  # a step that failed is tried again after this long, or when the page changes
# What a page's name in the notes may not hold.
UNSAFE = re.compile(r'[\\/:*?"<>|#^\[\]]')


class GameGone(Exception):
    """The game's page is no longer there: the owner deleted the game, or moved it out of opera/."""


class Operas:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    # Where things are

    def operas(self):
        """Each game: (its name, its page)."""
        try:
            names = sorted(os.listdir(self.opera_folder))
        except FileNotFoundError:
            return []
        found = []
        for name in names:
            page = os.path.join(self.opera_folder, name, name + ".md")
            if not name.startswith(".") and os.path.isfile(page) and os.path.exists(self._opera_file(name)):
                found.append((name, page))
        return found

    def _opera_dir(self, name):
        return os.path.join(self.opera_folder, name, RECORD)

    def _opera_page(self, name):
        return os.path.join(self.opera_folder, name, name + ".md")

    def _opera_subfolder(self, name, sub):
        """One of the game's folders in the notes, made again if the owner took it away; GameGone if the
        game's page is gone, so nothing is written back into a game the owner deleted."""
        if not os.path.isfile(self._opera_page(name)):
            raise GameGone(name)
        folder = os.path.join(self.opera_folder, name, sub)
        if not os.path.isdir(folder):
            os.makedirs(folder)
            os.chmod(folder, 0o2775)
        return folder

    def _opera_file(self, name):
        return os.path.join(self._opera_dir(name), "state.json")

    def _opera_load(self, name):
        try:
            with open(self._opera_file(name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def _opera_save(self, name, state):
        path = self._opera_file(name)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(state, f, indent=1)
        os.replace(path + ".tmp", path)

    def _engine(self, name, command, asked=None):
        """Ask the rules engine (opera_engine.py) one thing, in the game's own folder, walled like any tool."""
        job = self._opera_dir(name)
        with open(os.path.join(job, "request.json"), "w", encoding="utf-8") as f:
            json.dump(asked or {}, f)
        media.walled(self.media, job, [media._venv_root(self.opera_python), ENGINE],
                     [self.opera_python, ENGINE, command], timeout=900)
        with open(os.path.join(job, "reply.json"), encoding="utf-8") as f:
            return json.load(f)

    def _opera_ready(self):
        """Whether the rules engine is installed: its Python there, with the package in it."""
        try:
            return subprocess.run([self.opera_python, "-c", "import diplomacy"], capture_output=True,
                                  timeout=120).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def _map_file(self, name, phase, start):
        return f"{name} {opera.map_name(phase, start)}.svg"

    # Starting a game

    def start_opera(self, path):
        """An `Opera:` note in inbox/: who plays which country, the game's folder, its first map."""
        note = os.path.basename(path)
        name = os.path.splitext(note)[0]
        known = self.known_characters()
        self._tidy(path, "opera", self._tidy_ctx({}, "opera"))
        with open(path, encoding="utf-8") as f:
            owner_text = split_note(unflagged(f.read()))[0]
        setup, problems = opera.read_setup(owner_text, known, time.localtime(self.now()).tm_year)
        folder = os.path.join(self.opera_folder, name)
        if os.path.exists(folder):
            problems.insert(0, f"there is already a game called `{name}`, in `opera/{name}/`. Give this note a "
                               "name of its own and move it back to `inbox/`.")
        if not problems:
            for who in setup["characters"]:
                model = (self.sync_character(who, settled_only=False)[0].get("model") or "").lower()
                if model not in self.models:
                    problems.append(f"{who}'s model, `{model or 'none'}`, is not a language model visor knows: "
                                    f"choose one in their own note.")
        if not problems and not os.path.exists(self.opera_python):
            venv = media._venv_root(self.opera_python)
            problems.append(f"the game's rules engine is not installed on this server. Run `install.sh` there, "
                            f"which puts it in `{venv}`, or by hand: `python3 -m venv {venv} && {venv}/bin/pip "
                            "install diplomacy`.")
        players = None
        if not problems:
            players, problem = opera.assign(setup, self.opera_rng)
            if problem:
                problems.append(problem)
        if problems:
            self.hand_back(path, "opera", "Visor could not start this game: " + " ".join(problems)
                           + "\n\n`sample-opera.md` shows how an Opera note works.")
            return f"handed back {note}: {problems[0]}"
        for where in (self.opera_folder, folder, os.path.join(folder, MAPS), os.path.join(folder, TALK),
                      self._opera_dir(name)):
            if not os.path.isdir(where):
                os.makedirs(where)
                os.chmod(where, 0o2775)
        state = opera.new_state(name, setup, players, self._engine(name, "new"))
        path = move(path, folder)
        self._opera_draw(name, state)
        self._opera_save(name, state)
        self._opera_write(name, state)
        cast = ", ".join(f"{opera.country(p)}: {who or 'you'}" for p, who in players.items())
        self.log(f"opera {name}: started; {cast}")
        return f"{note}: started the Opera game {name} ({cast})"

    # The game's folder in the notes

    def _opera_draw(self, name, state, orders=None):
        """The map of the phase as it stands, into the game's maps/: with orders ({power: [orders]}), with them
        drawn on it, the owner's as visor reads them before the phase resolves, and never anyone else's."""
        phase = state["view"]["phase"]
        self._engine(name, "draw", {"out": "map.svg", "said": opera.phase_said(phase, state["start"]),
                                    "orders": orders or {}})
        target = os.path.join(self._opera_subfolder(name, MAPS), self._map_file(name, phase, state["start"]))
        copy_in(os.path.join(self._opera_dir(name), "map.svg"), target)
        state["drawn"] = {"phase": phase, "orders": orders or {}}

    def _owner_orders_now(self, state, places):
        """The owner's orders this phase as visor reads them: those locked in, else every line it can read now.
        {} when they play no country, or the game is over."""
        you = state["you"]
        if not you or state["over"] or you in state["out"] or not opera.to_order(state, you):
            return {}
        if you in state["orders"]:
            given = [o for o in state["orders"][you] if o != "WAIVE"]
        else:
            given = [order for _, _, order, _ in opera.owner_orders(state, places)[0] if order and order != "WAIVE"]
        return {you: given} if given else {}

    def _last_map(self, name, state):
        """The map of the phase before, with everyone's orders on it, when it is there."""
        if not state["history"]:
            return None
        last = self._map_file(name, state["history"][-1]["phase"], state["start"])
        return last if os.path.exists(os.path.join(self._opera_subfolder(name, MAPS), last)) else None

    def _put(self, path, text):
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    return
        except FileNotFoundError:
            pass
        write_file(path, text)

    def _opera_waiting(self, state):
        step = opera.next_step(state)
        if step[0] in ("talk", "orders"):
            return [f"{state['players'][p]} ({opera.country(p)})" for p in step[1]]
        return ["you"] if step[0] == "wait" else []

    def _opera_write(self, name, state, drafts=True):
        """The game's page, its conversations, notebooks and history, as their reader may see them. drafts:
        keep what the owner has written in the page and visor has not taken in, as they left it. GameGone if
        the page is gone: a game the owner deleted is never written back."""
        folder = os.path.join(self.opera_folder, name)
        page = self._opera_page(name)
        talk_folder = self._opera_subfolder(name, TALK)
        places = opera.places_of(state["view"])
        you = state["you"]
        secret = you is not None and not state["over"]
        self._opera_show_hidden(name, state)
        try:
            with open(page, encoding="utf-8") as f:
                current = f.read()
        except FileNotFoundError:
            current = ""
        if drafts and you and current and current != state.get("written"):
            # Whatever the owner has written and visor not yet taken in is kept, written back as they left it.
            form = opera.read_form(split_note(unflagged(current))[1])[0]
            state["form"] = {"to": form["to"], "orders": form["orders"]}
        owner_text = split_note(unflagged(current))[0] if current else f"Opera: {name}\n"
        news = []
        if you:
            news = [m for m in opera.heard(state, you)[state.get("news_seen", 0):] if m["from"] != you]
        map_file = self._map_file(name, state["view"]["phase"], state["start"])
        # The map now, redrawn with the owner's orders on it whenever visor reads them differently.
        orders = self._owner_orders_now(state, places)
        drawn = state.get("drawn") or {}
        if drawn.get("phase") != state["view"]["phase"] or drawn.get("orders", {}) != orders:
            try:
                self._opera_draw(name, state, orders)
            except (OSError, ValueError, media.MediaError) as error:
                self.log(f"opera {name}: the map with your orders could not be drawn: {error}")
        body = opera.page(state, places, map_file, self._opera_waiting(state), news, link=self.character_link,
                          last_map=self._last_map(name, state), orders_drawn=bool(orders))
        if state.get("problem"):
            body = body.replace("\n\n", f"\n\n> [!warning] The last step could not be taken\n> {state['problem']}\n\n", 1)
        text = owner_text.rstrip() + "\n\n---\n\n" + body
        self._put(page, text)
        state["written"] = text
        for (a, b), messages in opera.conversations(state["messages"]).items():
            title = "Everyone" if a == opera.EVERYONE else f"{opera.country(a)} and {opera.country(b)}"
            path = os.path.join(talk_folder, title + ".md")
            if secret and you not in (a, b) and a != opera.EVERYONE:
                # Hidden again, after a game ended early was carried on.
                if os.path.exists(path):
                    os.remove(path)
                continue
            self._put(path, opera.talk_note(a, b, messages, state["start"]))
        notebooks = os.path.join(folder, NOTEBOOKS)
        if not secret and state["notebooks"]:
            notebooks = self._opera_subfolder(name, NOTEBOOKS)
            for power, notebook in state["notebooks"].items():
                who = state["players"][power]
                self._put(os.path.join(notebooks, f"{who}.md"),
                          f"# {who}'s notebook, as {opera.country(power)}\n\n{notebook}\n")
        elif secret and os.path.isdir(notebooks):
            for who in state["players"].values():
                if who and os.path.exists(os.path.join(notebooks, f"{who}.md")):
                    os.remove(os.path.join(notebooks, f"{who}.md"))
            try:
                os.rmdir(notebooks)
            except OSError:
                pass  # the owner keeps something of their own there
        self._put(os.path.join(folder, HISTORY), opera.history_note(state, places))

    def sync_operas(self):
        """Each pass: the players' guides kept (_opera_guides); games whose page is gone forgotten (tidy_operas); then what the owner wrote in each
        game's page, once they leave it alone. Under Ending the game, in any game: End the game early,
        Continue the game, Delete this game. In a game they play: messages sent, orders read and written
        back with how each was read, Ready taken."""
        self._opera_guides()
        self.tidy_operas()
        for name, page in self.operas():
            state = self._opera_load(name)
            if not state:
                continue
            try:
                with open(page, encoding="utf-8") as f:
                    text = f.read()
            except OSError:
                continue
            if text == state.get("written") or not self.settled(page, "settle_game"):
                continue
            end, go_on, delete = opera.read_ending(split_note(unflagged(text))[1])
            over = state["over"]
            if delete and over:
                shutil.rmtree(os.path.join(self.opera_folder, name), ignore_errors=True)
                self.log(f"opera {name}: deleted, as its page asked")
                continue
            if end and not over:
                state["over"] = {"how": "early", "winners": [], "phase": state["view"]["phase"]}
                state["recap_due"] = []  # nobody remembers a game that was ended early
                said = "ended early, as its page asked: nobody won, and nobody will remember it"
            elif go_on and over and over.get("how") == "early":
                state["over"] = None
                said = "carried on, as its page asked"
            elif state["you"] and not over:
                said = self._opera_take(name, state, text)
            elif end or go_on or delete:
                said = None  # a box that does nothing now: written back unticked
            else:
                continue
            try:
                self._opera_write(name, state, drafts=False)
            except GameGone:
                continue  # tidied away next pass
            self._opera_save(name, state)
            if said:
                self.log(f"opera {name}: {said}")

    def tidy_operas(self):
        """Games kept where visor kept them before, in its state folder, move in beside their notes; and a
        game whose page is gone (deleted, or moved out of opera/) is forgotten: its hidden record taken
        away, and with it what visor left in its folder, so the folder goes too once nothing else is in it."""
        before = os.path.join(self.state_dir, "opera")
        if os.path.isdir(before):
            for entry in sorted(os.listdir(before)):
                kept = os.path.join(before, entry)
                try:
                    with open(os.path.join(kept, "state.json"), encoding="utf-8") as f:
                        name = json.load(f).get("name") or ""
                except (OSError, ValueError):
                    name = ""
                if name and os.path.isfile(self._opera_page(name)) and not os.path.exists(self._opera_dir(name)):
                    shutil.move(kept, self._opera_dir(name))
                    os.chmod(self._opera_dir(name), 0o2775)
                    self.log(f"opera {name}: its record moved in beside its notes, to {RECORD}/")
                    continue
                shutil.rmtree(kept, ignore_errors=True)
                if name and not name.startswith(".") and os.path.isdir(os.path.join(self.opera_folder, name)):
                    self._opera_forget(name)
                self.log(f"opera {name or entry}: its page is gone, so visor has forgotten the game")
            try:
                os.rmdir(before)
            except OSError:
                pass
        try:
            names = os.listdir(self.opera_folder)
        except FileNotFoundError:
            return
        for name in names:
            if not name.startswith(".") and os.path.isdir(self._opera_dir(name)) \
                    and not os.path.isfile(self._opera_page(name)):
                self._opera_forget(name)
                self.log(f"opera {name}: its page is gone, so visor has forgotten the game")

    def _opera_forget(self, name):
        """A game's hidden record, and what visor left in its folder (unfinished copies of its notes, and
        folders left empty), taken away. What the owner has there of their own stays."""
        folder = os.path.join(self.opera_folder, name)
        shutil.rmtree(self._opera_dir(name), ignore_errors=True)
        for root, _, files in os.walk(folder, topdown=False):
            for file in files:
                if file.startswith(".") and file.endswith(".visor-tmp"):
                    try:
                        os.remove(os.path.join(root, file))
                    except OSError:
                        pass
            try:
                os.rmdir(root)
            except OSError:
                pass  # something else is in it

    def _opera_take(self, name, state, text):
        """What the owner wrote, taken into the game. Returns what was done, or None."""
        form, ready, propose, accept = opera.read_form(split_note(unflagged(text))[1])
        state["form"] = {"to": form["to"], "orders": form["orders"]}
        you, talk = state["you"], state["talk"]
        if you in state["out"]:
            return None
        by_name = {opera.country(p).lower(): p for p in opera.POWERS + (opera.EVERYONE,)}
        written = [(by_name[to.lower()], said) for to, said in form["to"].items()
                   if said.strip() and to.lower() in by_name]
        done = []
        if talk and not talk.get("open"):
            if ready and you not in talk["written"]:
                sent = opera.send(state, you, written)
                state["form"]["to"] = {}
                state["news_seen"] = len(opera.heard(state, you))
                done.append(f"your messages for round {talk['round']}: {len(sent)}")
            return "; ".join(done) or None
        if talk and written:
            sent = opera.send(state, you, written)
            state["form"]["to"] = {}
            done.append(f"you sent {len(sent)} message{'s' if len(sent) != 1 else ''}")
        if ready and you not in state["orders"]:
            if opera.to_order(state, you):
                read, fine = opera.owner_orders(state, opera.places_of(state["view"]))
                if not fine:
                    done.append("Ready not taken: an order could not be read")
                    return "; ".join(done)
                state["orders"][you] = [order for _, _, order, _ in read if order and order != "WAIVE"]
                state["read"][you] = [f"{label}: {written_} → {opera.places_of(state['view']).order_said(order)}"
                                      for label, written_, order, _ in read if order and written_.strip()]
                if propose:
                    state["proposals"].append(you)
                if state["vote"] and state["view"]["type"] == "M":
                    state["vote"]["accepts"][you] = accept
                done.append("your orders are in")
            state["ready"] = True
            state["news_seen"] = len(opera.heard(state, you))
            state["form"]["orders"] = {}
        return "; ".join(done) or None

    # The queue, and STATUS.md

    def _operas_status(self):
        """STATUS.md's lines on the Opera games, and those waiting for the owner: (lines, needs)."""
        lines, needs = [], []
        for name, page in self.operas():
            state = self._opera_load(name)
            if not state:
                continue
            link = f"[[{name}]]"
            if state["over"]:
                lines.append(f"- {link}: Opera, " + ("ended early" if state["over"].get("how") == "early" else "over")
                             + (", the players writing what they remember of it" if state["recap_due"] else ""))
                continue
            step = opera.next_step(state)
            said = f"- {link}: Opera, {opera.phase_said(state['view']['phase'], state['start'])}"
            if step[0] == "wait":
                needs.append(f"- {link}: {step[1]}, {opera.phase_said(state['view']['phase'], state['start'])}")
                said += f", waiting for {step[1]}"
            elif step[0] in ("talk", "orders"):
                said += f", waiting for {', '.join(state['players'][p] for p in step[1])}"
            if state.get("problem"):
                said += f"; the last step could not be taken: {state['problem']}"
            lines.append(said)
        return lines, needs

    def _opera_work(self):
        """The games' steps that can be taken now: [(class, name, page, said, last, power)]. Every character
        whose answer is due is in line at once, each its own piece of work, all in the place the round took
        in the line when it became due (last), so a game's round does not wait a turn of the line for each
        answer. power is None for a step that needs no model."""
        found = []
        for name, page in self.operas():
            state = self._opera_load(name)
            if not state:
                continue
            step = opera.next_step(state)
            if step[0] in ("done", "wait"):
                continue
            if state.get("failed_at") and self.now() - state["failed_at"] < RETRY:
                continue
            title = f"[[{name}]]"
            if step[0] in ("talk", "orders", "recap"):
                doing = DOING[step[0]]
                since = state["due"]["since"] if state.get("due") else state.get("last", "")
                for power in self._opera_in_turn(state, step[1]):
                    found.append((IDLE, name, page, f"{title}, {state['players'][power]} ({opera.country(power)}) "
                                                    f"{doing}", since, power))
                continue
            said = f"{title}, " + {"deliver": "a round of talk delivered", "orders now": "talk over: orders",
                                   "resolve": "the moves resolved"}[step[0]]
            class_ = "yours" if state["you"] and state["you"] not in state["out"] else IDLE
            found.append((class_, name, page, said, state.get("last", ""), None))
        return found

    def _opera_in_turn(self, state, powers):
        """The characters who may answer now, those on one model together, the model that answered last
        first: a model loaded once does all its characters' answers."""
        def model_of(power):
            try:
                return (self.sync_character(state["players"][power], settled_only=False)[0].get("model") or "").lower()
            except OSError:
                return ""
        if state["press"] == "open":
            # Open talk goes to whoever has something to answer, in an order of the phase's own, so that nobody
            # always speaks first.
            order = list(powers)
            random.Random(f"{state['name']} {state['view']['phase']}").shuffle(order)
            return order
        models_ = {p: model_of(p) for p in powers}
        return sorted(powers, key=lambda p: (models_[p] != state.get("last_model"), models_[p]))

    # A step

    def opera_step(self, name, page, power=None):
        """One piece of a game's work: the answer of the character `power` (or, without one, whichever step
        comes next), then at once the steps it made possible that need no model, so they do not wait a
        turn of the line: a round of talk delivered, talk closed, the phase resolved."""
        said, went_on = self._opera_one_step(name, page, power)
        done = [said] if said else []
        while went_on:
            state = self._opera_load(name)
            if not state or opera.next_step(state)[0] not in ("deliver", "orders now", "resolve"):
                break
            said, went_on = self._opera_one_step(name, page)
            if said:
                done.append(said.removeprefix(f"opera {name}: "))
        return "; ".join(done) or None

    def _opera_one_step(self, name, page, power=None):
        """One step of a game, whichever comes next (opera.next_step), a character's answer that of `power`
        if given: (what was done, whether it went well)."""
        state = self._opera_load(name)
        if not state:
            return None, False
        places = opera.places_of(state["view"])
        step = opera.next_step(state)
        if step[0] in ("talk", "orders", "recap"):
            if power is None:
                power = self._opera_in_turn(state, step[1])[0]
            elif power not in step[1]:
                return None, False  # answered already, or no longer due
        elif power is not None:
            return None, False  # the game has moved on: what is due now is in line in its own right
        if "due" not in state:  # a new game, or one from before: what is due became due when it last moved
            state["due"] = {"key": [step[0], state["view"]["phase"], (state["talk"] or {}).get("round")],
                            "since": state.get("last", "")}
        state["last"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self.now()))
        log = self.live_log(name + ".md", "opera")
        os.makedirs(os.path.dirname(log), exist_ok=True)
        secret = state["you"] is not None
        try:
            if step[0] in ("talk", "orders", "recap"):
                said = self._opera_answer(name, state, step[0], power, places, log, secret)
            elif step[0] == "deliver":
                round_ = state["talk"]["round"]
                count = len(state["pending"])
                opera.deliver(state)
                said = f"round {round_} of talk delivered: {count} message{'s' if count != 1 else ''}"
            elif step[0] == "orders now":
                state["talk"] = None
                said = "talk over; orders next"
            elif step[0] == "resolve":
                said = self._opera_resolve(name, state, places)
            else:
                return None, False
        except game.Stopped:
            return f"opera {name}: gave way to a note in inbox/", False
        except GameGone:
            return self._opera_gone(name), False
        except (game.GameError, media.MediaError, OSError, ValueError) as error:
            if not os.path.isfile(page):
                return self._opera_gone(name), False
            state["failed_at"] = self.now()
            state["problem"] = str(error).strip().splitlines()[0] if str(error).strip() else error.__class__.__name__
            self._opera_save(name, state)
            try:
                self._opera_write(name, state)
            except GameGone:
                return self._opera_gone(name), False
            self._opera_save(name, state)
            livelog.append(log, f"*{time.strftime('%H:%M')}* **Could not:** {state['problem']}\n\n")
            return f"opera {name}: a step failed: {state['problem']}", False
        if not os.path.isfile(page):
            return self._opera_gone(name), False
        state.pop("failed_at", None)
        state.pop("problem", None)
        # When what comes next became due: its answers keep that place in the line however many go before.
        after = opera.next_step(state)
        due = [after[0], state["view"]["phase"], (state["talk"] or {}).get("round")]
        if (state.get("due") or {}).get("key") != due:
            state["due"] = {"key": due, "since": state["last"]}
        self._opera_save(name, state)
        livelog.append(log, f"*{time.strftime('%H:%M')}* {said}\n\n")
        try:
            self._opera_write(name, state)
        except GameGone:
            return self._opera_gone(name), False
        self._opera_save(name, state)
        return f"opera {name}: {said}", True

    def _opera_gone(self, name):
        """A step that ended after the game's page went: thrown away, and the game forgotten."""
        self._opera_forget(name)
        return f"opera {name}: its page went while a step ran, so the step was thrown away and the game forgotten"

    # A character's turn

    def _opera_guides(self):
        """The guides every game's players may read (opera/guides/): written by people for people, put there by the
        owner. While there are none, visor's own short one is there (opera.DEFAULT_GUIDE)."""
        folder = os.path.join(self.opera_folder, GUIDES)
        os.makedirs(folder, exist_ok=True)
        if not self._opera_guide_names(folder):
            write_file(os.path.join(folder, opera.DEFAULT_GUIDE_NAME), opera.DEFAULT_GUIDE)
            self.log(f"wrote {GUIDES}/{opera.DEFAULT_GUIDE_NAME} for the Opera players: there were no guides")
        return folder

    @staticmethod
    def _opera_guide_names(folder):
        """Each guide in folder, a note, by its path there, in folders of any depth: hidden ones left out."""
        found = []
        for top, dirs, files in os.walk(folder):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            found += [os.path.relpath(os.path.join(top, f), folder) for f in sorted(files) if notefiles.is_note(f)]
        return found

    def _opera_secret(self, state):
        """Whether the game hides its players' own from the owner now: one they play, and not over."""
        return state["you"] is not None and not state["over"]

    def _opera_folder_of(self, name, state, who):
        """A player's folder for the game, kept from turn to turn: in the game's folder for the owner to see, or
        while the owner plays and the game is on, hidden in its record."""
        where = self._opera_dir(name) if self._opera_secret(state) else os.path.join(self.opera_folder, name)
        return os.path.join(where, WORKSPACES, who)

    def _opera_log_of(self, name, state, who):
        """Where a player's turns are told as they happen: their log beside the others' (logs/), or while the owner
        plays and the game is on, hidden in the game's record until it ends."""
        if self._opera_secret(state):
            return os.path.join(self._opera_dir(name), LOGS, who + ".md")
        return self.live_log(name + ".md", who)

    def _opera_show_hidden(self, name, state):
        """What was hidden while the owner played, shown once the game is over: each player's folder and the log of
        their turns. A game ended early and carried on hides them again."""
        shown = os.path.join(self.opera_folder, name, WORKSPACES)
        hidden = os.path.join(self._opera_dir(name), WORKSPACES)
        source, dest = (shown, hidden) if self._opera_secret(state) else (hidden, shown)
        if os.path.isdir(source):
            for who in sorted(os.listdir(source)):
                if not os.path.exists(os.path.join(dest, who)):
                    os.makedirs(dest, exist_ok=True)
                    shutil.move(os.path.join(source, who), os.path.join(dest, who))
            try:
                os.rmdir(source)
            except OSError:
                pass
        logs = os.path.join(self._opera_dir(name), LOGS)
        if not self._opera_secret(state) and os.path.isdir(logs):
            for kept in sorted(os.listdir(logs)):
                target = self.live_log(name + ".md", os.path.splitext(kept)[0])
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(os.path.join(logs, kept), encoding="utf-8") as f:
                    text = f.read()
                livelog.append(target, text)
                os.remove(os.path.join(logs, kept))
            shutil.rmtree(logs, ignore_errors=True)

    def _opera_session_of(self, name, who):
        """A player's one conversation for the game, carried on turn after turn (visor-run.sh --carry): kept in the
        game's record, and gone with it."""
        return os.path.join(self._opera_dir(name), SESSIONS, slug(who) + ".jsonl")

    def _opera_self(self, name, who, character):
        """A character's own, for a turn (memory.py): their memory and bench, which they may change, their journal
        and records to read, and who they are for its instructions. A game of Opera knows only what anyone may."""
        folder = os.path.join(self.state_dir, "selves")
        os.makedirs(folder, exist_ok=True)
        dest = tempfile.mkdtemp(prefix=slug(name)[:20] + "-", dir=folder)
        home, own = os.path.join(self.characters_folder, who), os.path.join(dest, "self")
        shown = {"memory": memory.stage_memory(home, own, []), "bench": memory.stage_bench(home, own, [])}
        memory.stage_journal(home, own, [])
        records = self.stage_records(who, own, [])
        memory.save_shown(os.path.join(dest, "shown.json"), shown)
        write_file(os.path.join(dest, "name"), who + "\n")
        write_file(os.path.join(dest, "you.md"),
                   memory.you(who, (character or {}).get("who") or "", memory.front_for_prompt(own),
                              shown["memory"]["tokens"], [], memory.shelf(own, records),
                              pronouns=(character or {}).get("pronouns") or "", journal=False))
        return dest

    def _opera_unself(self, dest, who, run_name):
        """What a turn changed of a character's memory and bench, put back into their folder."""
        home, own = os.path.join(self.characters_folder, who), os.path.join(dest, "self")
        try:
            shown = memory.load_shown(os.path.join(dest, "shown.json"))
            changed = memory.merge_memory(home, own, shown["memory"], [])
            memory.merge_bench(home, own, shown["bench"], [])
            if changed.get("preferred"):
                self.log(f"{who} would like to be called {changed['preferred']}: their memory's front page says so")
        except (OSError, ValueError, KeyError) as error:
            self.log(f"{who}: could not keep what {run_name or 'their turn'} changed in their memory: {error}")
        shutil.rmtree(dest, ignore_errors=True)

    def _opera_turn_folder(self, name, state, power, kind, places):
        """What a turn reads, shown in the wall at /run/opera: the guides, the map, the game so far (its history,
        and the conversations this player was in and the table's), the instructions, and for a turn in the game,
        turn.json for the opera door."""
        folder = os.path.join(self.state_dir, "opera-turns", slug(name) + "-" + power.lower())
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(os.path.join(folder, "game", TALK))
        guides = self._opera_guides()
        shutil.copytree(guides, os.path.join(folder, "guides"),
                        ignore=lambda top, names: [n for n in names if n.startswith(".")
                                                   or (os.path.isfile(os.path.join(top, n)) and not notefiles.is_note(n))])
        write_file(os.path.join(folder, "map.md"), opera.map_note(state["map"], state["view"]["names"]))
        write_file(os.path.join(folder, "game", HISTORY), opera.history_note(state, places))
        for (a, b), messages in opera.conversations(opera.heard(state, power)).items():
            title = "Everyone" if a == opera.EVERYONE else f"{opera.country(a)} and {opera.country(b)}"
            write_file(os.path.join(folder, "game", TALK, title + ".md"), opera.talk_note(a, b, messages, state["start"]))
        who = state["players"][power]
        write_file(os.path.join(folder, "rules.md"),
                   opera.rules(state, power, who, looking_back=kind == "recap",
                               guides=self._opera_guide_names(os.path.join(folder, "guides"))))
        if kind != "recap":
            with open(os.path.join(folder, "turn.json"), "w", encoding="utf-8") as f:
                json.dump(opera.turn_for(state, power, kind, places), f, indent=1)
        return folder

    def _opera_run(self, cmd, env):
        """A turn's run (visor-run.sh --opera): (its name, its exit). An idle game's turn gives way to the owner's
        work."""
        return self._run(cmd, give_way=self.idle_run, env=env)

    def _opera_answer(self, name, state, kind, power, places, log, secret):
        """One character's turn, as themselves, in the wall: talk and orders, with their commands (opera.turn_command),
        in the same conversation as all their turns this game; or the last, looking back on the game as it ends."""
        who = state["players"][power]
        character = self.sync_character(who, settled_only=False)[0]
        model = (character.get("model") or "").lower()
        if model not in self.models:
            raise game.GameError(f"{who}'s model, `{model or 'none'}`, is not one visor knows")
        if not state.get("map"):
            state["map"] = self._engine(name, "map")
        state["last_model"] = model
        state["calls"] = state.get("calls", 0) + 1
        folder = self._opera_turn_folder(name, state, power, kind, places)
        task = os.path.join(self.tasks_state, slug(name) + "-turn.md")
        write_file(task, opera.reflect_prompt(state, power) if kind == "recap" else
                   opera.turn_prompt(state, power, kind, places))
        keep = self._opera_folder_of(name, state, who)
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        turn_log = self._opera_log_of(name, state, who)
        os.makedirs(os.path.dirname(turn_log), exist_ok=True)
        dest = self._opera_self(name, who, character)
        cmd = [self.runner, "-", task, self.models[model], HARNESS, "--opera", folder, "--keep", keep,
               "--character", dest, "--live-log", turn_log]
        thinking = THINKING.get((character.get("thinking") or "no").lower())
        if thinking and self.can_think(model):
            cmd += ["--thinking", thinking]
        session = self._opera_session_of(name, who)
        if os.path.isfile(session):
            cmd += ["--carry", session]
        env = {"VISOR_OPERA_PYTHON": self.opera_python, "VISOR_OPERA_GAME": os.path.join(self._opera_dir(name), "game.json"),
               "VISOR_OPERA_SANDBOX": "yes" if self.media.sandbox else "no"}
        self.log(f"opera {name}: {who}'s turn on {model}: {' '.join(cmd)}")
        # Said under STATUS.md's `## Running` while it goes, as every run of visor's is (opera/NAME.md: no note's).
        marker = self.load_state(f"opera/{name}.md")
        marker["running"] = {"model": model, "round": "opera", "started": _stamp(), "said": f"[[{name}]]",
                             "doing": f"{who} ({opera.country(power)}) {DOING[kind]}, on the {model} model",
                             "log": None if secret else turn_log}
        self.save_state(marker)
        self.write_status()
        try:
            run_name, exit_code = self._opera_run(cmd, env)
        finally:
            self._opera_unself(dest, who, None)
            marker["running"] = None
            self.save_state(marker)
        result = self._read_result(run_name)
        turn = None
        try:
            with open(os.path.join(folder, "turn.json"), encoding="utf-8") as f:
                turn = json.load(f)
        except (OSError, ValueError):
            pass
        if os.path.exists(os.path.join(self.results, run_name or "", "stopped.txt")):
            raise game.Stopped("gave way")   # taken again, from where their last turn ended
        if turn is None and kind != "recap":
            raise game.GameError(f"{who}'s turn left nothing behind: the opera door's turn.json is gone")
        ended = bool(turn and turn["outcome"]["ended"])
        failed = None
        if exit_code != 0 and not ended:
            # A run that died once the player had played (stopped as stuck, or crashed) still counts, as the door
            # kept it: what they wrote goes out, the orders they last checked stand. One that never got that far is
            # taken again, so that a model or server down does not play their turn for them.
            failed = self._opera_failed_why(run_name, result, exit_code)
            stuck = os.path.exists(os.path.join(self.results, run_name or "", "stopped-as-stuck.txt"))
            if not (stuck or (turn and turn.get("commands"))):
                raise game.GameError(f"{who}'s turn did not finish: {failed}")
            if turn:
                turn["outcome"]["ended"] = "failed"
            livelog.append(log, f"*{time.strftime('%H:%M')}* {who}'s turn ended when their run did ({failed})"
                                + ("." if kind == "recap" else ": their orders as they last checked them stand.")
                                + "\n\n")
        # Their conversation so far, whole in this turn's run, goes back to the game for their next turn; the copy it
        # carried on from would only grow the results folder by a whole game's talk each turn.
        shutil.rmtree(os.path.join(self.results, run_name or "", "harness-log", "earlier"), ignore_errors=True)
        now = runs.conversation(self.results, run_name or "")
        if now:
            os.makedirs(os.path.dirname(session), exist_ok=True)
            shutil.move(now, session)
        if kind == "recap":
            self._opera_remember(name, state, power, who, result.get("message") or "")
            state["recap_due"].remove(power)
            state["recapped"].append(power)
            return f"{who} ({opera.country(power)}) left the table, and looked back on the game"
        talking = kind == "talk" and state["talk"]
        before = len(state["pending"]) + len(state["messages"])
        opera.apply_turn(state, power, turn)
        sent = (state["pending"] + state["messages"])[before:] if talking else []
        if not secret:
            for m in sent:
                livelog.append(log, f"> **{opera.country(m['from'])} to {opera.country(m['to'])}:** {m['text']}\n\n")
        done = []
        if talking:
            done.append(f"{len(sent)} message{'s' if len(sent) != 1 else ''}")
        if failed:
            done.append(f"the run ended it ({failed})")
        if turn["outcome"]["ended"] == "confirm":
            done.append("orders confirmed")
        elif kind == "orders":
            done.append("orders left as they stood")
        if turn["outcome"]["draw"] is not None:
            done.append("accepted the draw" if turn["outcome"]["draw"] else "refused the draw")
        if turn["outcome"]["propose"]:
            done.append("proposed a draw")
        return f"{who} ({opera.country(power)}) took a turn" + (": " + ", ".join(done) if done else "")

    def _opera_failed_why(self, run_name, result, exit_code):
        """Why a turn's run ended without the player ending their turn, in a line: the stuck watcher's reason when it
        stopped them, else the last thing the run's log said before it wrapped up."""
        try:
            with open(os.path.join(self.results, run_name or "", "stopped-as-stuck.txt"), encoding="utf-8") as f:
                return "stopped as stuck: " + " ".join(f.read().split())[:300]
        except OSError:
            pass
        said = [l for l in (result.get("log") or "").strip().splitlines() if l.strip() and "done ->" not in l]
        return f"exit {exit_code}" + (f": {said[-1].strip()[:300]}" if said else "")

    def _opera_resolve(self, name, state, places):
        """The phase resolved by the engine: the map with the orders on it, the history, who is out, whether
        the game is over, and the next phase."""
        resolved, start = state["view"]["phase"], state["start"]
        living = opera.alive(state)
        orders = {p: state["orders"].get(p, []) for p in living}
        reply = self._engine(name, "process", {"orders": orders, "orders_map": "orders.svg",
                                               "said": opera.phase_said(resolved, start)})
        target = os.path.join(self._opera_subfolder(name, MAPS), self._map_file(name, resolved, start))
        copy_in(os.path.join(self._opera_dir(name), "orders.svg"), target)
        view = reply["view"]
        state["view"] = view
        state["history"].append(opera.history_entry(state, resolved, reply["orders"], reply["results"], places))
        said = [f"{opera.phase_said(resolved, start)} resolved"]
        vote = state["vote"]
        agreed = bool(vote) and resolved.endswith("M") and all(vote["accepts"].get(p) for p in living)
        for power in opera.POWERS:
            if view["powers"][power]["out"] and power not in state["out"]:
                state["out"].append(power)
                state.setdefault("out_when", {})[power] = opera.phase_said(resolved, start)
                said.append(f"{opera.country(power)} is out")
                if state["players"][power]:
                    state["recap_due"].append(power)
        living = opera.alive(state)
        over = None
        if view["winner"]:
            over = {"how": "solo", "winners": view["winner"]}
        elif len(living) == 1:
            over = {"how": "solo", "winners": living}
        elif agreed:
            over = {"how": "draw", "winners": living}
        elif opera.past_the_end(view["phase"], state["ends"], start):
            over = {"how": "end", "winners": living}
        if over:
            over["phase"] = resolved
            state["over"] = over
            state["recap_due"] += [p for p in living if state["players"][p] and p not in state["recap_due"]]
            said.append({"solo": f"{opera.country(over['winners'][0])} won it outright",
                         "draw": "a draw, agreed by everyone left", "end": "the end year came"}[over["how"]])
            return "; ".join(said)
        opera.begin_phase(state, view)
        self._opera_draw(name, state)
        said.append(f"now {opera.phase_said(view['phase'], start)}")
        return "; ".join(said)

    def _opera_remember(self, name, state, power, who, answer):
        """A character's page of the game in their own memory, and a line on its front page."""
        home = os.path.join(self.characters_folder, who)
        os.makedirs(os.path.join(home, characters.MEMORY_FOLDER), exist_ok=True)
        title = "Opera - " + UNSAFE.sub(" ", name).strip()
        write_file(os.path.join(home, characters.MEMORY_FOLDER, title + ".md"),
                   opera.recap_page(state, power, who, answer or "(They wrote nothing.)"))
        front = os.path.join(home, characters.MEMORY)
        try:
            with open(front, encoding="utf-8") as f:
                text = f.read()
        except FileNotFoundError:
            text = characters.MEMORY_START
        line = f"- [[{title}]]: a game of Opera I played as {opera.country(power)}; {opera.standing(state, power)}."
        if line in text:
            return
        if re.search(r"^## Games\s*$", text, re.MULTILINE):
            text = re.sub(r"^## Games\s*\n", lambda m: m.group(0) + ("\n" if not m.group(0).endswith("\n\n") else "")
                          + line + "\n", text, count=1, flags=re.MULTILINE)
        else:
            text = text.rstrip() + "\n\n## Games\n\n" + line + "\n"
        write_file(front, text)
