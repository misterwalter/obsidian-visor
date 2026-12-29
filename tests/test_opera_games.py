#!/usr/bin/env python3
"""Tests for Opera games run by the dispatcher (dispatcher/operas.py), with the real rules engine and a
stand-in for the characters' turns: it plays each turn with the real commands (opera.turn_command), as the opera
door would, and leaves what a run leaves. The engine is the `diplomacy` package in a Python of its own: these tests
use the one VISOR_OPERA_PYTHON names, or ~/opera-venv, and are skipped without it.

    VISOR_OPERA_PYTHON=~/opera-venv/bin/python python3 tests/test_opera_games.py
"""

import hashlib
import json
import os
import re
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import dispatch  # noqa: E402
import opera  # noqa: E402
import models_for_testing  # noqa: E402

PYTHON = os.environ.get("VISOR_OPERA_PYTHON") or os.path.expanduser("~/opera-venv/bin/python")
CAST = ["Mara", "Tom", "Ines", "Rook", "Vell", "Quill", "Sable"]


@unittest.skipUnless(os.path.exists(PYTHON), "needs a Python with the diplomacy package: VISOR_OPERA_PYTHON")
class OperaGamesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.tasks = os.path.join(root, "tasks")
        for folder in dispatch.FOLDERS:
            os.makedirs(os.path.join(self.tasks, folder))
        config = os.path.join(root, "visor.conf")
        with open(config, "w") as f:
            f.write(textwrap.dedent(f"""\
                [visor]
                tasks = {self.tasks}
                default_model = official
                results = {root}/results
                work = {root}/work
                opera_python = {PYTHON}

                [media]
                sandbox = no
                """))
        models_for_testing.write_notes(os.path.join(self.tasks, "models"))
        self.state = os.path.join(root, "state")
        os.makedirs(self.state)
        with open(os.path.join(self.state, "starters.json"), "w") as f:
            json.dump(["dreamshaper", "looker", "pix2pix", "small"], f)
        self.clock = time.time() + 1000
        self.logged = []
        self.d = dispatch.Dispatcher(config, self.state, now=lambda: self.clock, other_run_active=lambda: False,
                                     log=self.logged.append)
        self.d._unload_models = lambda: None
        self.d._in_ollama = lambda: None
        self.d._ollama_version = lambda: None
        self.d._loaded = lambda: {}
        self.d.keep_warm = lambda *a: None
        self.d.context_of = lambda address, model: (8192, None)
        self.d.vpn_up = lambda: True
        self.d._opera_run = self.run_turn
        self.asked, self.runs = [], 0
        self.play = self.plain_turn
        for name in CAST:
            self.d.sync_character(name)

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def settle(orders):
        """Stands in for the rules engine's `try` (doors/opera-door.py asks the real one)."""
        return {"refused": {}, "results": {}, "taken": orders, "after": {}, "phase": ""}

    def run_turn(self, cmd, env):
        """A stand-in for a character's turn (visor-run.sh --opera): what the run is given, a turn played with the
        real commands (self.play), notes left in their folder, and what a run leaves for the next to carry on."""
        flag = lambda name: cmd[cmd.index(name) + 1] if name in cmd else None
        folder, keep, own = flag("--opera"), flag("--keep"), flag("--character")
        with open(os.path.join(own, "name")) as f:
            who = f.read().strip()
        with open(cmd[2]) as f:
            told = f.read()
        self.runs += 1
        run = f"run-{self.runs}"
        out = os.path.join(self.d.results, run)
        os.makedirs(os.path.join(out, "harness-log"))
        carried = ""
        if flag("--carry"):
            with open(flag("--carry")) as f:
                carried = f.read()
        with open(os.path.join(out, "harness-log", "session.jsonl"), "w") as f:
            f.write(carried + f"{run}\n")
        os.makedirs(keep, exist_ok=True)
        with open(os.path.join(keep, "notes.md"), "a") as f:
            f.write(f"{who}'s plans\n")
        turn_file = os.path.join(folder, "turn.json")
        if not os.path.exists(turn_file):
            self.asked.append((who, "recap", told, cmd))
            with open(os.path.join(out, "final-message.md"), "w") as f:
                f.write(f"I am {who}, and I remember the game.\n")
            with open(os.path.join(own, "self", "memory.md"), "a") as f:
                f.write("- Opera is long.\n")
            return run, 0
        with open(turn_file) as f:
            turn = json.load(f)
        self.asked.append((who, turn["kind"], told, cmd))
        died = self.play(who, turn)   # a run that dies: (its exit, why the stuck watcher stopped it, or None)
        if self.d.stop.why:
            with open(os.path.join(out, "stopped.txt"), "w") as f:
                f.write(self.d.stop.why)
        with open(turn_file, "w") as f:
            json.dump(turn, f)
        if died:
            if died[1]:
                with open(os.path.join(out, "stopped-as-stuck.txt"), "w") as f:
                    f.write(died[1] + "\n")
            return run, died[0]
        return run, 0

    def plain_turn(self, who, turn):
        """Every character alike: a word to the first two they may write to, and each unit's first order, confirmed."""
        do = lambda *args: opera.turn_command(turn, args[0], list(args[1:]), self.settle)
        for to in turn["recipients"][:2]:
            do("message", opera.country(to), f"{who} says hello")
        mine = turn["powers"][turn["power"]]
        orders = [legal[0] for legal in mine["orderable"].values() if legal and legal[0] != "WAIVE"]
        if turn["type"] == "A":
            orders = orders[:max(mine["adjust"], 0)]
        do("confirm", *orders) if orders else do("confirm")

    def start(self, text, name="Grand"):
        with open(os.path.join(self.tasks, "inbox", name + ".md"), "w") as f:
            f.write(text)
        said = self.d.once()
        return said, os.path.join(self.tasks, "opera", name, name + ".md")

    def run_until(self, done, most=200):
        for _ in range(most):
            if done():
                return
            if self.d.once() is None and not done():
                return
        self.fail("the game did not get there")

    def page(self, path):
        with open(path) as f:
            return f.read()

    def write_page(self, path, old, new):
        text = self.page(path)
        self.assertIn(old, text)
        with open(path, "w") as f:
            f.write(text.replace(old, new, 1))

    def state_of(self, name="Grand"):
        return self.d._opera_load(name)

    def test_the_guides_folder_is_there_from_the_start_with_visors_guide_while_the_owner_has_none(self):
        guides = os.path.join(self.tasks, "opera", "guides")
        default = os.path.join(guides, opera.DEFAULT_GUIDE_NAME)
        self.d.once()
        self.assertTrue(os.path.exists(default), "there before any game is played")
        # Visor's guide of before, as it wrote it, becomes the one of now; one the owner changed stays theirs.
        with open(default, "w") as f:
            f.write("# Before\n")
        self.d.once()
        self.assertEqual(self.page(default), "# Before\n", "changed by the owner")
        with mock.patch.object(opera, "OLD_GUIDES", (hashlib.sha1(b"# Before\n").hexdigest(),)):
            self.d.once()
        self.assertEqual(self.page(default), opera.DEFAULT_GUIDE)
        os.remove(default)
        with open(os.path.join(guides, "Mine.md"), "w") as f:
            f.write("# My guide\n")
        self.d.once()
        self.assertFalse(os.path.exists(default), "the owner's own guide is there: visor's stays away")
        os.remove(os.path.join(guides, "Mine.md"))
        self.d.once()
        self.assertTrue(os.path.exists(default), "with no guides left, visor's is back")
        os.remove(default)
        os.makedirs(os.path.join(guides, "Openings", "Deep"))
        with open(os.path.join(guides, "Openings", "Deep", "France.md"), "w") as f:
            f.write("# France\n")
        os.makedirs(os.path.join(guides, ".hidden"))
        with open(os.path.join(guides, ".hidden", "Not.md"), "w") as f:
            f.write("# Not a guide\n")
        self.d.once()
        self.assertFalse(os.path.exists(default), "a guide in a folder is a guide")
        self.assertEqual(self.d._opera_guide_names(guides), [os.path.join("Openings", "Deep", "France.md")])

    def test_characters_play_on_the_default_model_and_the_page_says_when_it_cannot_think(self):
        def tick(who, *boxes):
            path = os.path.join(self.tasks, "characters", who, who + ".md")
            text = self.page(path)
            for box in boxes:
                self.assertIn(f"- [ ] {box}\n", text)
                text = text.replace(f"- [ ] {box}\n", f"- [x] {box}\n", 1)
            with open(path, "w") as f:
                f.write(text)
        tick("Mara", "high")
        tick("Tom", "high", "writer")
        _, path = self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        self.run_until(lambda: self.state_of()["view"]["phase"] == "F1901M")
        ran = {who: cmd for who, _, _, cmd in self.asked}
        self.assertEqual({who: cmd[3] for who, cmd in ran.items()},
                         {who: self.d.models["writer" if who == "Tom" else "official"] for who in CAST})
        self.assertEqual(ran["Tom"][ran["Tom"].index("--thinking") + 1], "high")
        self.assertNotIn("--thinking", ran["Mara"])
        said = "*(official cannot think, so it was not asked to.)*\n"
        self.assertEqual(self.page(path).count(said), 1)
        self.d.chosen_model = "writer"
        self.asked.clear()
        self.run_until(lambda: len(self.asked) >= len(CAST))
        self.assertEqual({cmd[3] for _, _, _, cmd in self.asked}, {self.d.models["writer"]}, "the game carries on, on it")
        self.assertNotIn("cannot think", self.page(path))

    def test_a_turn_whose_run_dies_once_they_have_played_counts_with_the_orders_they_last_checked(self):
        plain, stuck = self.play, []
        def play(who, turn):
            if who == "Mara" and not stuck:
                stuck.append(turn["power"])
                do = lambda *args: opera.turn_command(turn, args[0], list(args[1:]), self.settle)
                mine = turn["powers"][turn["power"]]
                self.checked = [legal[-1] for legal in mine["orderable"].values() if legal]
                do("check", *self.checked)
                self.assertNotIn("You asked exactly this before", do("near", "Paris")[0])
                self.assertIn("You asked exactly this before", do("near", "Paris")[0], "the same look, the same answer")
                return 143, "the agent made the same tool call 8 times in a row"
            return plain(who, turn)
        self.play = play
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        self.run_until(lambda: self.state_of()["view"]["phase"] == "F1901M")
        state = self.state_of()
        self.assertNotIn("problem", state, "the turn counted")
        spring = state["history"][0]
        self.assertEqual(spring["phase"], "S1901M")
        self.assertEqual(sorted(o for o, _ in spring["mine"][stuck[0]]), sorted(self.checked),
                         "the orders they last checked stood")
        log = self.page(self.d.live_log("Grand.md", "opera"))
        self.assertIn("Mara's turn ended when their run did (stopped as stuck: the agent made the same tool call 8 "
                      "times in a row): their orders as they last checked them stand.", log)
        self.assertEqual(sum(1 for who, _, _, _ in self.asked if who == "Mara"), 1, "not taken again")

    def test_status_says_whose_turn_is_running_while_it_runs(self):
        plain, seen = self.play, []
        def play(who, turn):
            if not seen:
                self.d.other_run_active = lambda: True   # the turn's own run, going
                self.d.write_status()
                self.d.other_run_active = lambda: False
                with open(os.path.join(self.tasks, "STATUS.md")) as f:
                    seen.append((who, turn, f.read()))
            return plain(who, turn)
        self.play = play
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        self.run_until(lambda: seen)
        who, turn, status = seen[0]
        self.assertIn(f"- [[Grand]]: {who} ({opera.country(turn['power'])}) settles their orders, on the official "
                      "model, since", status)
        self.assertIn("· live log: [[", status)
        self.assertNotIn("by hand", status)
        self.d.once()
        with open(os.path.join(self.tasks, "STATUS.md")) as f:
            self.assertNotIn("settles their orders, on the", f.read(), "over once the run is")

    def test_a_run_that_dies_before_they_have_played_is_taken_again(self):
        plain, died = self.play, []
        def play(who, turn):
            if who == "Mara" and not died:
                died.append(who)
                return 1, None
            return plain(who, turn)
        self.play = play
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        self.run_until(lambda: self.state_of().get("problem"))
        self.assertIn("Mara's turn did not finish: exit 1", self.state_of()["problem"])
        self.d.now = lambda: time.time() + 3600
        self.run_until(lambda: self.state_of()["view"]["phase"] == "F1901M")
        self.assertEqual(sum(1 for who, kind, _, _ in self.asked if who == "Mara"), 2, "taken again")

    def test_a_cancelled_turn_counts_if_they_had_played_and_else_is_taken_again_last_in_line(self):
        plain, cancelled = self.play, []
        def play(who, turn):
            if who == "Mara" and len(cancelled) < 2:
                cancelled.append(who)
                if len(cancelled) == 2:
                    plain(who, turn)
                    turn["outcome"]["ended"] = None   # cut off before they ended it
                self.d.stop.now(dispatch.CANCELLED)
                return 143, None
            return plain(who, turn)
        self.play = play
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        said = []
        while len(cancelled) < 1:
            self.clock += 60
            said.append(self.d.once())
        self.assertIn("cancelled before it was played; it is taken again, last in line", said[-1])
        state = self.state_of()
        self.assertNotIn("problem", state, "not a failure")
        self.assertEqual(state["due"]["since"], state["last"])
        while len(cancelled) < 2:
            self.clock += 60
            said.append(self.d.once())
        self.assertIn("Mara", said[-1])
        self.assertIn("the run ended it (it was cancelled in STATUS.md)", said[-1])
        self.run_until(lambda: self.state_of()["view"]["phase"] == "F1901M")
        self.assertEqual(sum(1 for who, _, _, _ in self.asked if who == "Mara"), 2)

    def test_a_game_only_characters_play_runs_by_itself_to_its_end_and_they_remember_it(self):
        said, page = self.start("Opera: a quick one\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\nEnds: 1901\n")
        self.assertIn("started the Opera game Grand", said)
        self.assertTrue(os.path.exists(page), "the note is the game's page")
        self.assertIn("**Seven characters play this one by themselves.**", self.page(page))
        self.assertTrue(os.path.exists(os.path.join(self.tasks, "opera", "Grand", "maps", "Grand 1901a Spring.svg")))
        self.run_until(lambda: self.state_of()["over"] and not self.state_of()["recap_due"])
        state = self.state_of()
        self.assertEqual(state["over"]["how"], "end")
        held = {p: len(mine["centers"]) for p, mine in state["view"]["powers"].items()}
        most = [p for p in opera.POWERS if held[p] == max(held.values())]
        self.assertGreater(len(most), 1, "played alike, they end level")
        self.assertEqual((state["over"]["first"], state["over"]["winners"]), (most, []), "a tie is a win for nobody")
        text = self.page(page)
        self.assertTrue(text.startswith("Opera: a quick one\n"), "the owner's lines stay at the top")
        self.assertRegex(text, r"\*\*Nobody won, as .+ tied for the most supply centres at the end year, \d each\.\*\* "
                               r"Everyone lost\.")
        self.assertIn("The first with 18 supply centres wins", self.asked[0][2])
        with open(os.path.join(self.tasks, "opera", "Grand", "maps", "Grand 1901a Spring.svg")) as f:
            spring = f.read()
        self.assertIn("Spring 1901", spring, "the map says the phase as the game shows it")
        self.assertIn(">PAR</text>", spring, "each province carries the code its orders use")
        self.assertNotIn("<!DOCTYPE", spring)
        history = self.page(os.path.join(self.tasks, "opera", "Grand", "history.md"))
        self.assertIn("## Spring 1901", history)
        self.assertIn("## Fall 1901", history)
        folders = os.listdir(os.path.join(self.tasks, "opera", "Grand", "workspaces"))
        self.assertEqual(sorted(folders), sorted(CAST), "watched, each player's folder is there")
        with open(os.path.join(self.tasks, "opera", "Grand", "workspaces", "Mara", "notes.md")) as f:
            self.assertIn("Mara's plans", f.read())
        self.assertTrue(os.path.exists(os.path.join(self.tasks, "opera", "guides", opera.DEFAULT_GUIDE_NAME)),
                        "a guide to read, while the owner has put none there")
        for name in CAST:
            home = os.path.join(self.tasks, "characters", name)
            with open(os.path.join(home, "memory", "Opera - Grand.md")) as f:
                kept = f.read()
            self.assertRegex(kept, r"\*A game of Opera I played as .+: you lost: nobody won, as ")
            self.assertIn("It was a game.*", kept)
            self.assertIn(f"I am {name}, and I remember the game.", kept)
            with open(os.path.join(home, "memory.md")) as f:
                front = f.read()
            self.assertIn("## Games\n\n- [[Opera - Grand]]: a game of Opera I played as", front)
            self.assertIn("Opera is long.", front, "what they kept themselves, looking back")
        kinds = [kind for _, kind, _, _ in self.asked]
        self.assertNotIn("talk", kinds, "gunboat: no talk")
        self.assertEqual(kinds.count("recap"), 7, "each looked back on it, once")
        mara = [cmd for who, _, _, cmd in self.asked if who == "Mara"]
        self.assertNotIn("--carry", mara[0], "the first turn starts their conversation")
        self.assertTrue(all("--carry" in cmd for cmd in mara[1:]), "every later one carries it on")
        session = mara[1][mara[1].index("--carry") + 1]
        self.assertEqual(session, os.path.join(self.d._opera_dir("Grand"), "sessions", "mara.jsonl"))
        with open(session) as f:
            self.assertEqual(len(f.read().splitlines()), len(mara), "one conversation, every turn of theirs in it")
        kept = [r for r in os.listdir(self.d.results) if os.listdir(os.path.join(self.d.results, r, "harness-log"))]
        self.assertEqual(kept, [], "no run keeps a copy: each conversation is only in the game's record")
        self.assertEqual(mara[0][mara[0].index("--live-log") + 1], self.d.live_log("Grand.md", "Mara"),
                         "watched, their turns are told in their own log as they happen")
        self.assertEqual(self.d.once(), None, "nothing more to do")

    def test_the_owner_plays_sealed_talk_and_orders_written_in_their_own_words(self):
        _, page = self.start("Opera:\nCharacters: " + ", ".join(CAST[:6]) + "\nYou: Austria\nEnds: 1902\n")
        state = self.state_of()
        self.assertEqual(state["you"], "AUSTRIA")
        self.run_until(lambda: opera.next_step(self.state_of())[0] == "wait")
        text = self.page(page)
        self.assertIn("**You play Austria.**", text)
        self.assertIn("Round 1 of 2", text)
        self.assertNotIn("says hello", text, "a sealed round is delivered once everyone has written")
        # Round 1: a word to England, and Ready.
        self.write_page(page, "### To England\n\n", "### To England\n\nShall we share the Channel?\n")
        self.write_page(page, "- [ ] Ready: send these", "- [x] Ready: send these")
        self.run_until(lambda: self.state_of()["talk"] and self.state_of()["talk"]["round"] == 2
                       and opera.next_step(self.state_of())[0] == "wait")
        text = self.page(page)
        self.assertIn("### New for you", text)
        self.assertIn("says hello", text)
        talk = sorted(os.listdir(os.path.join(self.tasks, "opera", "Grand", "talk")))
        self.assertIn("Austria and England.md", talk)
        self.assertTrue(all("Austria" in t or t == "Everyone.md" for t in talk), f"only the owner's: {talk}")
        self.assertFalse(os.path.exists(os.path.join(self.tasks, "opera", "Grand", "workspaces")), "their folders hidden")
        self.assertTrue(os.listdir(os.path.join(self.tasks, "opera", "Grand", ".visor", "workspaces")), "kept apart")
        logs = {cmd[cmd.index("--live-log") + 1] for _, _, _, cmd in self.asked}
        self.assertTrue(all("/.visor/logs/" in log for log in logs), f"and the logs of their turns: {logs}")
        with open(self.d.live_log("Grand.md", "opera")) as f:
            self.assertNotIn("says hello", f.read(), "nor in the live log")
        state = self.state_of()
        hidden = [m for m in state["messages"] if "AUSTRIA" not in (m["from"], m["to"]) and m["to"] != "EVERYONE"]
        self.assertTrue(hidden, "the characters talked among themselves, out of the owner's sight")
        self.assertIn({"phase": "S1901M", "round": 1, "from": "AUSTRIA", "to": "ENGLAND",
                       "text": "Shall we share the Channel?"}, state["messages"])
        # Round 2: nothing to say.
        self.write_page(page, "- [ ] Ready: send these", "- [x] Ready: send these")
        self.run_until(lambda: opera.next_step(self.state_of()) == ("wait", "your orders"))
        text = self.page(page)
        self.assertIn("### Orders, Spring 1901", text)
        self.write_page(page, "A Vienna:", "A Vienna: to galcia")
        self.write_page(page, "A Budapest:", "A Budapest: supprt vienna -> galicia")
        self.write_page(page, "F Trieste:", "F Trieste: to Rome")
        self.write_page(page, "- [ ] Ready: lock these orders in", "- [x] Ready: lock these orders in")
        self.d.once()
        text = self.page(page)
        self.assertIn("A Vienna: to galcia\n", text, "the line as written")
        self.assertIn("- A Vienna: ✓ A Vienna to Galicia", text)
        self.assertIn("A Budapest: supprt vienna -> galicia\n", text, "the line as written")
        self.assertIn("- A Budapest: ✓ A Budapest supports A Vienna to Galicia", text)
        self.assertIn("F Trieste: to Rome\n", text, "the line as written")
        self.assertIn("- F Trieste: ✗ it cannot reach Rome. It can go to: Adriatic Sea, Albania, Venice", text)
        self.assertIn("- [ ] Ready: lock these orders in", text, "not taken while a line cannot be read")
        self.assertNotIn("AUSTRIA", self.state_of()["orders"])
        # The board now shows the orders visor can read, and only the owner's.
        self.assertIn("**Spring 1901: the board now**, with your orders as visor reads them.", text)
        drawn_orders = self.state_of()["drawn"]["orders"]
        self.assertEqual(list(drawn_orders), ["AUSTRIA"], "only the owner's")
        self.assertEqual(sorted(drawn_orders["AUSTRIA"]), ["A BUD S A VIE - GAL", "A VIE - GAL"])
        board = os.path.join(self.tasks, "opera", "Grand", "maps", "Grand 1901a Spring.svg")
        with open(board) as f:
            drawn = f.read()
        self.assertIn("Spring 1901", drawn)
        self.write_page(page, "F Trieste: to Rome", "F Trieste: hold")
        self.write_page(page, "- [ ] Ready: lock these orders in", "- [x] Ready: lock these orders in")
        self.run_until(lambda: self.state_of()["view"]["phase"] != "S1901M")
        state = self.state_of()
        self.assertIn("A GAL", state["view"]["powers"]["AUSTRIA"]["units"])
        spring = os.path.join(self.tasks, "opera", "Grand", "maps", "Grand 1901a Spring.svg")
        with open(spring) as f:
            self.assertIn("Spring 1901", f.read())
        self.assertIn("A Vienna to Galicia", self.page(os.path.join(self.tasks, "opera", "Grand", "history.md")))
        # Last phase's map, everyone's orders on it, above the board now.
        text = self.page(page)
        self.assertIn("**Spring 1901: everyone's orders.**\n\n![[Grand 1901a Spring.svg]]", text)
        self.assertLess(text.index("everyone's orders"), text.index("the board now"))

    def test_open_talk_goes_on_while_anyone_has_something_to_answer(self):
        answered = set()
        plain = self.play
        def play(who, turn):
            if turn["kind"] == "talk" and "# Messages since your last turn\nNone." not in turn["prompt"]:
                if who not in answered:
                    opera.turn_command(turn, "message", ["Everyone", f"{who} answers"], self.settle)
                answered.add(who)
                opera.turn_command(turn, "end-turn", [], self.settle)
                return
            plain(who, turn)
        self.play = play
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Free\n")
        self.run_until(lambda: self.state_of()["view"]["phase"] == "F1901M")
        said = [m["text"] for m in self.state_of()["messages"] if m["phase"] == "S1901M"]
        self.assertTrue(any("says hello" in t for t in said), "the first to talk opened it")
        self.assertGreaterEqual(sum("answers" in t for t in said), 6, "the rest answered what came to them")
        self.assertEqual(len(answered), 7, "and talk ended once nobody had anything left to answer")
        everyone = os.path.join(self.tasks, "opera", "Grand", "talk", "Everyone.md")
        with open(everyone) as f:
            self.assertIn("answers", f.read())

    def test_a_player_s_commands_go_through_the_opera_door_to_the_real_rules(self):
        import subprocess
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Set\n")
        state = self.state_of()
        state["map"] = self.d._engine("Grand", "map")
        folder = self.d._opera_turn_folder("Grand", state, "GERMANY", "talk", opera.places_of(state["view"]))
        self.assertIn("## Munich (MUN), land", self.page(os.path.join(folder, "map.md")))
        self.assertTrue(os.path.exists(os.path.join(folder, "guides", opera.DEFAULT_GUIDE_NAME)))
        here = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
        sock, finish = os.path.join(self.tmp.name, "opera.sock"), os.path.join(self.tmp.name, "finish")
        door = subprocess.Popen([sys.executable, os.path.join(here, "doors", "opera-door.py"), sock, folder, finish,
                                 os.path.join(self.tmp.name, "engine"), "--python", PYTHON, "--sandbox", "no",
                                 "--game", os.path.join(self.tasks, "opera", "Grand", ".visor", "game.json")],
                                stderr=subprocess.PIPE)
        try:
            for _ in range(100):
                if os.path.exists(sock):
                    break
                time.sleep(0.05)
            run = lambda *args: subprocess.run(["bash", os.path.join(here, "inside", args[0])] + list(args[1:]),
                                               capture_output=True, text=True, env=dict(os.environ, OPERA_DOOR=sock))
            done = run("check", "Munich to Burgundy", "A PAR - BUR", "A MAR S A PAR - BUR")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("- yours: A Munich to Burgundy: fails (bounce)", done.stdout)
            self.assertIn("- France's: A Paris to Burgundy: succeeds", done.stdout)
            self.assertIn("Fleets cannot go there: it is inland.", run("where", "Munich").stdout)
            self.assertIn("A fleet from Kiel to Tunis: 6 moves", run("path", "Kiel", "Tunis", "fleet").stdout)
            self.assertIn("Queued for France", run("message", "France", "Burgundy stays empty?").stdout)
            done = run("confirm")
            self.assertIn("Confirmed: A Munich to Burgundy. Your turn ends.", done.stdout)
            self.assertIn("Confirmed: A Munich to Burgundy", self.page(os.path.join(finish, "message")),
                          "the run ends with it")
            self.assertIn("Your turn is over", run("check", "A KIE H").stdout)
        finally:
            door.kill()
            door.wait()
            door.stderr.close()
        with open(os.path.join(folder, "turn.json")) as f:
            turn = json.load(f)
        self.assertEqual(turn["outcome"]["confirmed"], ["A MUN - BUR"])
        self.assertEqual(turn["outcome"]["messages"], [["FRANCE", "Burgundy stays empty?"]])

    def test_a_note_that_cannot_start_comes_back_saying_why(self):
        said, _ = self.start("Opera:\nCharacters: Mara, Tom, Ines\n", name="Small")
        self.assertIn("handed back Small.md", said)
        with open(os.path.join(self.tasks, "output", "opera", "Small.md")) as f:
            self.assertIn("a game takes 7 players", f.read())
        self.d.opera_python = os.path.join(self.tmp.name, "nowhere", "bin", "python")
        said, _ = self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\n", name="Bare")
        self.assertIn("the game's rules engine is not installed", said)

    def test_pins_stay_where_the_owner_wrote_them(self):
        cast = ["Mara (Turkey)", "Tom (France)"] + CAST[2:]
        self.start("Opera:\nCharacters: " + ", ".join(cast) + "\nCommunication: Silence\n")
        self.assertEqual(self.state_of()["players"]["TURKEY"], "Mara")
        self.assertEqual(self.state_of()["players"]["FRANCE"], "Tom")
        page = self.page(os.path.join(self.tasks, "opera", "Grand", "Grand.md"))
        self.assertIn("Characters: Mara (Turkey), Tom (France),", page)
        self.assertNotIn("UNUSED", page)
        said, _ = self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nMara: Turkey\n", name="Old")
        self.assertIn("handed back Old.md", said)
        with open(os.path.join(self.tasks, "output", "opera", "Old.md")) as f:
            self.assertIn("as `Mara (Turkey)`", f.read())

    def test_every_answer_due_is_in_line_at_once_each_keeping_its_place(self):
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        line = lambda: [i for i in self.d.work_queue() if i["what"] == "opera"]
        first = line()
        self.assertEqual(sorted(i["power"] for i in first), sorted(opera.POWERS), "all seven orders in line")
        self.d.once()
        rest = line()
        self.assertEqual(len(rest), 6)
        self.assertEqual({i["last"] for i in rest}, {first[0]["last"]}, "the rest keep their place in the line")
        for _ in range(6):
            said = self.d.once()
        self.assertIn("Spring 1901 resolved", said, "resolved straight after the last answer, not a turn later")
        self.assertEqual(self.state_of()["view"]["phase"], "F1901M")
        fall = line()
        self.assertEqual(len(fall), 7)
        self.assertGreater(fall[0]["last"], first[0]["last"], "the next round joins the line when it became due")

    # Where a game is kept, and how one ends

    def folder(self, name="Grand"):
        return os.path.join(self.tasks, "opera", name)

    def tick(self, page, label):
        self.write_page(page, f"- [ ] {label}", f"- [x] {label}")

    def status(self):
        return self.page(os.path.join(self.tasks, "STATUS.md"))

    def sync_deletes(self, name="Grand"):
        """What Obsidian Sync does on the server when the owner deletes a game's folder: the notes it
        knows go, and what it never syncs, the hidden files, stays behind, holding the folders up."""
        for root, dirs, files in os.walk(self.folder(name)):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for file in files:
                if not file.startswith("."):
                    os.remove(os.path.join(root, file))
        open(os.path.join(self.folder(name), ".Grand.md.visor-tmp"), "w").close()

    def test_a_game_is_kept_whole_in_its_own_folder_its_record_hidden(self):
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        record = os.path.join(self.folder(), ".visor")
        self.assertTrue(os.path.exists(os.path.join(record, "state.json")))
        self.assertTrue(os.path.exists(os.path.join(record, "game.json")), "the rules engine's game is there too")
        self.assertFalse(os.path.exists(os.path.join(self.state, "opera")), "nothing of it in visor's state folder")

    def test_a_game_whose_page_is_gone_is_forgotten_and_its_folder_tidied_away(self):
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        self.d.once()
        self.sync_deletes()
        self.d.once()
        self.assertFalse(os.path.exists(self.folder()), "the record, visor's leftovers and the empty folders went")
        self.assertIn("opera Grand: its page is gone, so visor has forgotten the game", self.logged)
        self.assertNotIn("Grand", self.status())
        said, _ = self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        self.assertIn("started the Opera game Grand", said, "the name is free again")
        # A folder the owner keeps something of their own in stays, with that in it.
        os.remove(os.path.join(self.folder(), "Grand.md"))
        with open(os.path.join(self.folder(), "my notes.md"), "w") as f:
            f.write("Mara lied about Munich.\n")
        self.d.once()
        self.assertEqual(sorted(os.listdir(self.folder())), ["history.md", "maps", "my notes.md"],
                         "the record and the empty talk/ went; the notes it still holds stay")

    def test_a_step_running_when_the_page_goes_is_thrown_away(self):
        _, page = self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        plain = self.play
        def play(who, turn):
            if os.path.exists(page):
                self.sync_deletes()  # the owner deletes the game while a character takes their turn
            plain(who, turn)
        self.play = play
        said = self.d.once()
        self.assertIn("its page went while a step ran, so the step was thrown away and the game forgotten", said)
        self.assertFalse(os.path.exists(self.folder()), "never written back")

    def test_games_kept_in_the_state_folder_before_move_in_beside_their_notes(self):
        self.start("Opera:\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n")
        before = os.path.join(self.state, "opera")
        os.makedirs(before)
        os.rename(os.path.join(self.folder(), ".visor"), os.path.join(before, "grand"))
        # And one whose folder the owner deleted under the old layout: it came back empty.
        os.makedirs(os.path.join(before, "gone"))
        with open(os.path.join(before, "gone", "state.json"), "w") as f:
            json.dump({"name": "Gone"}, f)
        os.makedirs(os.path.join(self.folder("Gone"), "maps"))
        self.d.once()
        self.assertTrue(os.path.exists(os.path.join(self.folder(), ".visor", "state.json")))
        self.assertIn("opera Grand: its record moved in beside its notes, to .visor/", self.logged)
        self.assertFalse(os.path.exists(before))
        self.assertFalse(os.path.exists(self.folder("Gone")), "the empty folder went with its record")
        self.run_until(lambda: self.state_of()["view"]["phase"] != "S1901M")

    def test_ending_early_shows_everything_and_carrying_on_hides_it_again(self):
        _, page = self.start("Opera:\nCharacters: " + ", ".join(CAST[:6]) + "\nYou: Austria\nEnds: 1902\n")
        self.run_until(lambda: opera.next_step(self.state_of())[0] == "wait")
        self.tick(page, "Ready: send these")
        self.run_until(lambda: self.state_of()["talk"] and self.state_of()["talk"]["round"] == 2
                       and opera.next_step(self.state_of())[0] == "wait")
        text = self.page(page)
        self.assertIn("## Ending the game\n\n- [ ] End the game early:", text)
        self.assertGreater(text.index("## Ending the game"), text.index("## Your move"), "apart, at the bottom")
        talk = os.path.join(self.folder(), "talk")
        theirs = lambda: [t for t in os.listdir(talk) if "Austria" not in t and t != "Everyone.md"]
        self.assertEqual(theirs(), [])
        asked = len(self.asked)
        self.tick(page, "End the game early")
        self.d.once()
        state = self.state_of()
        self.assertEqual(state["over"], {"how": "early", "winners": [], "phase": "S1901M"})
        text = self.page(page)
        self.assertIn("**Ended early, in Spring 1901:** nobody won, and the characters will not remember it.", text)
        self.assertIn("- [ ] Continue the game:", text)
        self.assertIn("- [ ] Delete this game:", text)
        self.assertNotIn("End the game early", text)
        self.assertTrue(theirs(), "every conversation shown")
        self.assertTrue(os.listdir(os.path.join(self.folder(), "workspaces")), "and every player's folder")
        self.assertIn("[[Grand]]: Opera, ended early", self.status())
        self.assertIsNone(self.d.once(), "nothing more to do")
        self.assertEqual(len(self.asked), asked, "nobody wrote what they remember")
        self.assertFalse(os.path.exists(os.path.join(self.tasks, "characters", "Mara", "memory", "Opera - Grand.md")))
        self.tick(page, "Continue the game")
        self.d.once()
        self.assertIsNone(self.state_of()["over"])
        self.assertEqual(theirs(), [], "the others' talk hidden again")
        self.assertFalse(os.path.exists(os.path.join(self.folder(), "workspaces")), "and their folders")
        self.assertIn("- [ ] End the game early:", self.page(page))
        self.assertEqual(opera.next_step(self.state_of()), ("wait", "your messages"), "it goes on from there")

    def test_a_game_that_is_over_can_be_deleted_and_one_ended_early_carried_on_to_its_end(self):
        _, page = self.start("Opera: a quick one\nCharacters: " + ", ".join(CAST) + "\nCommunication: Silence\n"
                             "Ends: 1901\n")
        text = self.page(page)
        self.assertIn("- [ ] End the game early: it stops where it is, nobody wins, and the characters will not "
                      "remember it\n", text, "nothing hidden to show in a game they play by themselves")
        self.tick(page, "End the game early")
        self.d.once()
        self.assertEqual(self.state_of()["over"]["how"], "early")
        self.tick(page, "Continue the game")
        self.d.once()
        self.run_until(lambda: self.state_of()["over"] and not self.state_of()["recap_due"])
        self.assertEqual(self.state_of()["over"]["how"], "end")
        self.assertTrue(os.path.exists(os.path.join(self.tasks, "characters", "Mara", "memory", "Opera - Grand.md")),
                        "a game carried on to its end is remembered")
        text = self.page(page)
        self.assertNotIn("Continue the game", text)
        self.tick(page, "Delete this game")
        self.d.once()
        self.assertFalse(os.path.exists(self.folder()))
        self.assertIn("opera Grand: deleted, as its page asked", self.logged)
        self.assertNotIn("Grand", self.status())


if __name__ == "__main__":
    unittest.main()
