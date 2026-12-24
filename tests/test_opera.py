#!/usr/bin/env python3
"""Tests for opera.py: an Opera note read, countries dealt, orders read forgivingly, what comes next in
a game, and its page. No engine and no model: a game's view is made up here.

    python3 tests/test_opera.py
"""

import json
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))

import opera  # noqa: E402

NAMES = {"VIE": "Vienna", "BUD": "Budapest", "TRI": "Trieste", "GAL": "Galicia", "BOH": "Bohemia",
         "TYR": "Tyrolia", "SER": "Serbia", "RUM": "Rumania", "ALB": "Albania", "ADR": "Adriatic Sea",
         "VEN": "Venice", "NAP": "Naples", "TUN": "Tunis", "ION": "Ionian Sea", "STP": "St Petersburg",
         "STP/NC": "St Petersburg (north coast)", "STP/SC": "St Petersburg (south coast)", "BOT": "Gulf Of Bothnia",
         "MAO": "Mid-Atlantic Ocean", "LYO": "Gulf Of Lyon", "NTH": "North Sea", "NAF": "North Africa",
         "FIN": "Finland", "WAR": "Warsaw"}
PLACES = opera.Places(NAMES)
VIENNA = ["A VIE H", "A VIE - GAL", "A VIE - BOH", "A VIE - TYR", "A VIE - TRI", "A VIE - BUD",
          "A VIE S A BUD - GAL", "A VIE S A BUD", "A VIE S F TRI"]
BUDAPEST = ["A BUD H", "A BUD - GAL", "A BUD - SER", "A BUD - RUM", "A BUD - VIE", "A BUD - TRI",
            "A BUD S A VIE - GAL", "A BUD S A VIE", "A BUD S F TRI"]
TRIESTE = ["F TRI H", "F TRI - ALB", "F TRI - VEN", "F TRI - ADR", "F TRI S A VIE"]
CHARACTERS = ["Mara", "Tom", "Ines", "Rook", "Vell", "Quill", "Sable"]


def power(units, centers, orderable=None, adjust=0, out=False, retreats=None):
    return {"units": units, "centers": centers, "homes": centers, "retreats": retreats or {},
            "orderable": orderable or {}, "adjust": adjust, "out": out}


def a_view(phase="S1901M", austria=None):
    powers = {p: power([f"A {p[:3]}"], [p[:3]], {p[:3]: [f"A {p[:3]} H"]}) for p in opera.POWERS}
    powers["AUSTRIA"] = austria or power(["A VIE", "A BUD", "F TRI"], ["VIE", "BUD", "TRI"],
                                         {"VIE": VIENNA, "BUD": BUDAPEST, "TRI": TRIESTE})
    return {"phase": phase, "type": phase[-1], "powers": powers, "done": False, "winner": [], "names": NAMES,
            "centres": [], "win": 18}


def a_game(press="sealed", you="AUSTRIA", phase="S1901M"):
    players = {p: name for p, name in zip(opera.POWERS, CHARACTERS)}
    if you:
        players[you] = None
    setup = {"title": "", "press": press, "start": 1901, "ends": 1910, "characters": [], "you": [], "pins": {}}
    return opera.new_state("Test", setup, players, a_view(phase))


class SetupTest(unittest.TestCase):
    def read(self, text):
        return opera.read_setup(text, CHARACTERS, 2026)

    def test_a_note_names_its_players_the_owner_s_choices_and_pins(self):
        setup, problems = self.read("Opera: the spring war\nCharacters: mara, Tom (france), [[Ines]], Rook, Vell, "
                                    "Quill\nYou: Austria, turkey\nCommunication: free\n")
        self.assertEqual(problems, [])
        self.assertEqual(setup["characters"], ["Mara", "Tom", "Ines", "Rook", "Vell", "Quill"])
        self.assertEqual(setup["you"], ["Austria", "Turkey"])
        self.assertEqual(setup["pins"], {"Tom": "France"})
        self.assertEqual((setup["press"], setup["start"], setup["ends"], setup["title"]),
                         ("open", 1901, 2026, "the spring war"))

    def test_what_cannot_be_played_is_said(self):
        _, problems = self.read("Opera:\nCharacters: Mara, Tom, Nobody\nCommunication: loud\nStart: soon\n")
        self.assertIn("`Nobody` is not one of visor's characters", problems[0])
        self.assertTrue(any("`Communication: loud` is not one visor knows: Set" in p for p in problems))
        self.assertTrue(any("`Start: soon` must be a year" in p for p in problems))
        _, problems = self.read("Opera:\nCharacters: " + ", ".join(CHARACTERS) + "\nYou: Austria\n")
        self.assertIn("Seven characters fill every country", problems[0])
        _, problems = self.read("Opera:\nCharacters: Mara, Tom, Ines, Rook, Vell, Quill\nStart: 1950\nEnds: 1940\n")
        self.assertIn("before the game starts", problems[0])
        _, problems = self.read("Opera:\nCharacters: Mara, Tom, Ines, Rook\n")
        self.assertIn("names 4: a game takes 7 players", problems[0])

    def test_a_character_may_be_called_anything_and_the_old_way_of_pinning_says_the_new(self):
        known = ["Press", "Start", "Tom", "Ines", "Rook", "Vell"]
        setup, problems = opera.read_setup("Opera:\nCharacters: Press (France), Start, Tom, Ines, Rook, Vell\n"
                                           "Start: 1950\nCommunication: Silence\n", known, 2026)
        self.assertEqual(problems, [])
        self.assertEqual(setup["pins"], {"Press": "France"})
        self.assertEqual((setup["start"], setup["press"]), (1950, "gunboat"), "Start: is the game's start")
        _, problems = opera.read_setup("Opera:\nCharacters: Press, Start, Tom, Ines, Rook, Vell\nTom: Turkey\n",
                                       known, 2026)
        self.assertEqual(problems, ["`Tom: Turkey`: a character's country now goes in brackets after their name on "
                                    "`Characters:`, as `Tom (Turkey)`. Take this line out."])

    def test_countries_are_dealt_with_the_pins_and_the_owner_s_choices_kept(self):
        setup, _ = self.read("Opera:\nCharacters: Mara (Turkey), Tom, Ines, Rook, Vell, Quill\nYou: Austria, Turkey\n")
        for seed in range(20):
            players, problem = opera.assign(setup, random.Random(seed))
            self.assertIsNone(problem)
            self.assertEqual(players["TURKEY"], "Mara")
            self.assertIsNone(players["AUSTRIA"], "Turkey is pinned, so the owner gets Austria")
            self.assertEqual(sorted(n for n in players.values() if n), sorted(setup["characters"]))
        setup, _ = self.read("Opera:\nCharacters: Mara (Turkey), Tom, Ines, Rook, Vell, Quill\nYou: Turkey\n")
        self.assertIn("is given to a character", opera.assign(setup)[1])

    def test_years_are_shown_from_the_game_s_own_start(self):
        self.assertEqual(opera.phase_said("S1901M"), "Spring 1901")
        self.assertEqual(opera.phase_said("F1903R", 2026), "Winter 2028, retreats")
        self.assertEqual(opera.phase_said("W1901A"), "New Years Eve 1901, builds")
        self.assertEqual(opera.map_name("F1902R"), "1902d Winter retreats")
        self.assertEqual(opera.map_name("S1901M"), "1901a Spring")
        self.assertEqual(opera.map_name("S1901R"), "1901b Summer retreats")
        self.assertEqual(opera.map_name("F1901M", 2026), "2026c Fall")
        self.assertEqual(opera.map_name("W1901A"), "1901e New Years Eve builds")
        self.assertTrue(opera.past_the_end("S1911M", 1910))
        self.assertFalse(opera.past_the_end("W1910A", 1910))
        self.assertEqual(opera.years_left("S1903M", 1910), 7)


class OrdersTest(unittest.TestCase):
    def read(self, text, legal=VIENNA, home="VIE"):
        return opera.read_order(text, legal, PLACES, home)

    def test_orders_are_read_in_many_ways(self):
        for written in ("A VIE - GAL", "a vie - gal", "to Galicia", "Galicia", "gal", "-> galicia", "move to galicia",
                        "Vienna to Galicia", "vie-gal", "attack Galicia", "Galcia"):
            self.assertEqual(self.read(written)[0], "A VIE - GAL", written)
        for written in ("support Budapest to Galicia", "s bud gal", "supprt budapest -> galicia", "S A BUD - GAL"):
            self.assertEqual(self.read(written)[0], "A VIE S A BUD - GAL", written)
        for written in ("hold", "", "h", "stay", "  "):
            self.assertEqual(self.read(written)[0], "A VIE H", repr(written))
        self.assertEqual(self.read("support Budapest")[0], "A VIE S A BUD")

    def test_the_unit_s_own_place_said_anywhere_the_rules_own_names_and_a_line_said_twice_are_read(self):
        adriatic = ["F ADR - ION", "F ADR - ALB", "F ADR - VEN", "F ADR - TRI", "F ADR H"]
        places = opera.Places(NAMES, {"ionian": "ION", "adriatic": "ADR", "lyons": "LYO", "mid": "MAO", "no": "NAF",
                                      "s": "STP"})
        for written in ("to ion from adr", "ion from adr", "ionian", "Adriatic -> Ionian", "to the ionian",
                        "adr - ion adr - ion"):
            self.assertEqual(opera.read_order(written, adriatic, places, home="ADR")[0], "F ADR - ION", written)
        self.assertEqual(self.read("gal gal")[0], "A VIE - GAL", "said twice, read once")
        self.assertEqual(opera.read_order("no", ["WAIVE", "A VIE B"], places)[0], "WAIVE",
                         "an alias that is a word of orders is never a place")
        self.assertEqual(opera.read_order("s bud gal", VIENNA, places, home="VIE")[0], "A VIE S A BUD - GAL")

    def test_a_build_reads_f_and_a_as_the_kind_of_unit(self):
        builds = ["A TRI B", "F TRI B", "A VIE B", "WAIVE"]
        for written in ("f in in tri", "f trieste", "F Tri", "fleet in Trieste", "build a fleet in trieste"):
            self.assertEqual(opera.read_order(written, builds, PLACES)[0], "F TRI B", written)
        for written in ("a tri", "army trieste", "a trieste"):
            self.assertEqual(opera.read_order(written, builds, PLACES)[0], "A TRI B", written)
        self.assertIn("it could be any of", opera.read_order("trieste", builds, PLACES)[1], "neither said: asked")

    def test_what_cannot_be_done_says_what_can(self):
        order, said = self.read("to Rome")
        self.assertIsNone(order)
        self.assertEqual(said, "visor could not read `rome` as a place. It can go to: Bohemia, Budapest, Galicia, "
                               "Trieste, Tyrolia")
        order, said = self.read("to Serbia")
        self.assertIsNone(order)
        self.assertIn("it cannot reach Serbia. It can go to: Bohemia, Budapest, Galicia, Trieste, Tyrolia", said)
        order, said = self.read("support Trieste to Venice")
        self.assertIn("it cannot give that support. It can support: A Budapest to Galicia", said)

    def test_coasts_are_read_or_asked_about(self):
        legal = ["F BOT - STP/SC", "F BOT - FIN", "F BOT H"]
        self.assertEqual(self.read("to St Petersburg", legal, "BOT")[0], "F BOT - STP/SC", "only one coast fits")
        legal = ["F MAO - STP/NC", "F MAO - STP/SC", "F MAO H"]
        order, said = self.read("stp", legal, "MAO")
        self.assertIsNone(order)
        self.assertIn("it could be any of", said)
        self.assertEqual(self.read("stp nc", legal, "MAO")[0], "F MAO - STP/NC")
        self.assertEqual(self.read("St Petersburg (north coast)", legal, "MAO")[0], "F MAO - STP/NC")

    def test_convoys_retreats_and_builds(self):
        fleet = ["F ION C A NAP - TUN", "F ION H", "F ION - TUN"]
        self.assertEqual(self.read("convoy naples to tunis", fleet, "ION")[0], "F ION C A NAP - TUN")
        army = ["A NAP - TUN VIA", "A NAP H", "A NAP - ROM"]
        self.assertEqual(self.read("to Tunis", army, "NAP")[0], "A NAP - TUN VIA")
        retreats = ["A SER R ALB", "A SER R RUM", "A SER D"]
        self.assertEqual(self.read("to albania", retreats, "SER")[0], "A SER R ALB")
        self.assertEqual(self.read("disband", retreats, "SER")[0], "A SER D")
        builds = ["A VIE B", "WAIVE", "A BUD B", "F TRI B"]
        self.assertEqual(self.read("army in Vienna", builds, None)[0], "A VIE B")
        self.assertEqual(self.read("fleet Trieste", builds, None)[0], "F TRI B")
        self.assertEqual(self.read("nothing", builds, None)[0], "WAIVE")

class TurnsTest(unittest.TestCase):
    def test_a_sealed_round_waits_for_everyone_then_is_delivered_together(self):
        state = a_game()
        step = opera.next_step(state)
        self.assertEqual(step, ("talk", ["ENGLAND", "FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"]))
        opera.send(state, "ENGLAND", [("AUSTRIA", "Hello"), ("AUSTRIA", "Twice"), ("EVERYONE", "All of you")])
        self.assertEqual(len(state["pending"]), 2, "one a country and one to everyone a round")
        self.assertEqual(state["messages"], [], "nothing is delivered before the round ends")
        for p in ("FRANCE", "GERMANY", "ITALY", "RUSSIA", "TURKEY"):
            opera.send(state, p, [])
        self.assertEqual(opera.next_step(state), ("wait", "your messages"))
        opera.send(state, "AUSTRIA", [("ENGLAND", "Hi back")])
        self.assertEqual(opera.next_step(state), ("deliver",))
        opera.deliver(state)
        self.assertEqual(len(state["messages"]), 3)
        self.assertEqual(state["talk"]["round"], 2)
        for p in opera.POWERS:
            opera.send(state, p, [])
        opera.deliver(state)
        self.assertIsNone(state["talk"])
        self.assertEqual(opera.next_step(state)[0], "orders")

    def test_open_talk_runs_until_everyone_has_had_their_say(self):
        state = a_game(press="open", you=None)
        for p in opera.POWERS:
            opera.send(state, p, [])
        self.assertEqual(opera.next_step(state), ("orders now",))
        opera.send(state, "ENGLAND", [("FRANCE", "Channel?")])
        self.assertEqual(opera.next_step(state), ("talk", ["FRANCE"]), "France has something to answer")
        opera.send(state, "FRANCE", [("ENGLAND", "Yes"), ("EVERYONE", "Peace")])
        self.assertEqual(opera.next_step(state)[1], ["AUSTRIA", "ENGLAND", "GERMANY", "ITALY", "RUSSIA", "TURKEY"])

    def test_gunboat_has_no_talk_and_retreats_never_do(self):
        self.assertEqual(opera.next_step(a_game(press="gunboat", you=None))[0], "orders")
        self.assertEqual(opera.next_step(a_game(you=None, phase="F1901R"))[0], "orders")

    def test_orders_wait_for_the_owner_then_the_phase_resolves(self):
        state = a_game(press="gunboat")
        for p in opera.POWERS[1:]:
            state["orders"][p] = []
        self.assertEqual(opera.next_step(state), ("wait", "your orders"))
        state["orders"]["AUSTRIA"] = []
        self.assertEqual(opera.next_step(state), ("resolve",))

    def test_one_country_wins_and_a_tie_at_the_end_year_is_a_win_for_nobody(self):
        state = a_game(you=None)
        self.assertIsNone(opera.verdict(state), "it goes on")
        state["view"] = a_view("S1911M")   # the year after the last
        self.assertEqual(opera.verdict(state), {"how": "end", "winners": ["AUSTRIA"], "first": ["AUSTRIA"], "centres": 3})
        state["view"]["powers"]["TURKEY"]["centers"] = ["CON", "ANK", "SMY"]
        tied = opera.verdict(state)
        self.assertEqual((tied["winners"], tied["first"]), ([], ["AUSTRIA", "TURKEY"]))
        state["over"] = tied
        self.assertEqual(opera.standing(state, "TURKEY"),
                         "you lost: nobody won, as Austria and you tied for the most supply centres at the end year, 3 each")
        self.assertIn("**Nobody won, as Austria (Mara) and Turkey (Sable) tied for the most supply centres at the end year, "
                      "3 each.** Everyone lost.", opera.page(state, PLACES, "m.svg"))
        state["out"] = [p for p in opera.POWERS if p != "ITALY"]
        self.assertEqual(opera.verdict(state), {"how": "solo", "winners": ["ITALY"]}, "the last one left")
        state["out"], state["view"] = [], dict(a_view(), winner=["FRANCE"])
        self.assertEqual(opera.verdict(state), {"how": "solo", "winners": ["FRANCE"]}, "18 supply centres, any year")

    def test_losing_last_is_losing_as_losing_first_is(self):
        state = a_game(you=None)
        state["out"], state["out_when"] = ["ITALY"], {"ITALY": "Fall 1902"}
        self.assertEqual(opera.standing(state, "ITALY"), "you lost: you were knocked out in Fall 1902")
        state["over"] = {"how": "end", "winners": ["FRANCE"], "first": ["FRANCE"], "centres": 9, "phase": "W1910A"}
        self.assertEqual(opera.standing(state, "FRANCE"),
                         "you won, with the most supply centres at the end year: 9")
        self.assertEqual(opera.standing(state, "TURKEY"),
                         "you lost: France won, with the most supply centres at the end year: 9")
        self.assertIn("**France (Ines) won, with the most supply centres at the end year: 9.** Everyone else lost.",
                      opera.page(state, PLACES, "m.svg"))

    def test_a_game_from_before_draws_went_plays_on_and_one_that_ended_shared_still_says_so(self):
        state = a_game(press="gunboat")
        state["proposals"], state["vote"] = ["FRANCE"], {"by": ["ENGLAND"], "accepts": {}}
        state["view"]["powers"]["FRANCE"]["orderable"] = {}
        self.assertNotIn("FRANCE", opera.next_step(state)[1], "nothing to order, and no vote to give")
        self.assertNotIn("draw is proposed", opera.turn_prompt(state, "ENGLAND", "orders", PLACES))
        self.assertNotIn("draw", opera.page(state, PLACES, "m.svg").replace("draws them on the map", ""))
        opera.begin_phase(state, a_view("F1901M"))
        state["over"] = {"how": "draw", "winners": ["AUSTRIA", "FRANCE"], "phase": "F1901M"}
        self.assertIn("**Austria (you) and France (Ines) shared the win.**\n", opera.page(state, PLACES, "m.svg"))


class PromptsTest(unittest.TestCase):
    def test_every_player_is_told_the_end_year_that_one_wins_and_how_to_play(self):
        state = a_game()
        said = opera.rules(state, "FRANCE", "Ines")
        self.assertIn("You play France", said)
        self.assertIn("Austria: the owner", said)
        self.assertIn("ends after New Years Eve 1910, and the country with the most supply centres wins", said)
        self.assertIn("Only one country can win, and every other loses. There are no draws and no shared wins.", said)
        self.assertIn("Losing last is just as bad as losing first", said)
        self.assertIn("You must be aggressive to win.", said)
        self.assertIn("Support is cut when the supporting unit is attacked", said)
        self.assertIn("/run/opera/guides", said)
        listed = opera.rules(state, "FRANCE", "Ines", guides=["Basics.md", "Openings/France.md"])
        self.assertIn("\n- /run/opera/guides/Basics.md\n- /run/opera/guides/Openings/France.md\n", listed,
                      "each guide by its path, those in folders too")
        self.assertNotIn("JSON", said)
        self.assertIn("talk (`message`)", said)
        self.assertNotIn("`message`", opera.rules(a_game(press="gunboat"), "FRANCE", "Ines"), "no talk, no word of it")
        last = opera.rules(state, "FRANCE", "Ines", looking_back=True)
        self.assertIn("You play France", last)
        self.assertIn("the game's commands are gone", last)
        self.assertNotIn("`check`", last)
        now = opera.turn_prompt(state, "FRANCE", "talk", PLACES)
        self.assertIn("The game ends after New Years Eve 1910: 9 years after this one. The first with 18 supply centres "
                      "wins, or else whoever has the most then; everyone else loses.", now)
        self.assertIn("This is your first turn of the game.", now)
        self.assertIn("Talk, round 1 of 2", now)

    def test_a_turn_says_only_what_is_new_since_the_last(self):
        state = a_game(you=None)
        state["messages"] = [{"phase": "S1901M", "round": 1, "from": "ENGLAND", "to": "FRANCE", "text": "Old news"}]
        state["seen"]["FRANCE"] = {"history": 0, "messages": 1}
        state["messages"].append({"phase": "S1901M", "round": 2, "from": "GERMANY", "to": "EVERYONE", "text": "Fresh"})
        now = opera.turn_prompt(state, "FRANCE", "talk", PLACES)
        self.assertIn("- Germany, to Everyone: Fresh", now)
        self.assertNotIn("Old news", now)
        self.assertNotIn("first turn", now)

    def test_looking_back_on_a_game_points_at_all_of_it(self):
        state = a_game(you=None)
        state["over"] = {"how": "solo", "winners": ["ENGLAND"], "phase": "W1910A"}
        said = opera.reflect_prompt(state, "FRANCE")
        self.assertIn("is over for you: you lost: England won it outright.", said)
        self.assertIn("/run/opera/game", said)
        self.assertIn("even the whole game's moves and talk", said)


# A corner of the board, as the engine's `map` gives it.
MAP = {"army": {"VIE": ["BUD", "GAL", "TRI", "BOH", "TYR"], "BUD": ["VIE", "GAL", "TRI", "SER", "RUM"],
                "TRI": ["VIE", "BUD", "ALB", "VEN", "SER", "TYR"], "GAL": ["VIE", "BUD", "RUM", "WAR", "BOH"],
                "SER": ["BUD", "TRI", "ALB", "RUM"], "ALB": ["TRI", "SER"], "VEN": ["TRI", "TYR"],
                "TYR": ["VIE", "TRI", "VEN", "BOH"], "BOH": ["VIE", "GAL", "TYR"], "RUM": ["BUD", "GAL", "SER"],
                "WAR": ["GAL"], "ADR": [], "ION": [], "STP": ["FIN"], "STP/NC": [], "STP/SC": [], "FIN": ["STP"]},
       "fleet": {"TRI": ["ALB", "VEN", "ADR"], "ALB": ["TRI", "ADR", "ION"], "VEN": ["TRI", "ADR"],
                 "ADR": ["TRI", "ALB", "VEN", "ION"], "ION": ["ALB", "ADR", "TUN", "NAP"], "TUN": ["ION"],
                 "NAP": ["ION"], "STP/SC": ["BOT", "FIN"], "STP/NC": [], "BOT": ["STP/SC", "FIN"],
                 "FIN": ["STP/SC", "BOT"], "VIE": [], "BUD": []},
       "kind": {"VIE": "LAND", "BUD": "LAND", "TRI": "COAST", "GAL": "LAND", "SER": "LAND", "ALB": "COAST",
                "VEN": "COAST", "TYR": "LAND", "BOH": "LAND", "RUM": "LAND", "WAR": "LAND", "ADR": "WATER",
                "ION": "WATER", "TUN": "COAST", "NAP": "COAST", "STP": "COAST", "BOT": "WATER", "FIN": "COAST"}}


def a_turn(state, power="AUSTRIA", kind="talk"):
    state["map"] = MAP
    return opera.turn_for(state, power, kind, PLACES)


class Settle:
    """Stands in for the rules engine's `try`: what it was asked, and a reply as if every move bounced."""

    def __init__(self, reply=None):
        self.asked, self.reply = [], reply

    def __call__(self, orders):
        self.asked.append(orders)
        if self.reply is not None:
            return self.reply
        results = {" ".join(o.split()[:2]): (["bounce"] if " - " in o else []) for g in orders.values() for o in g}
        return {"refused": {}, "results": results, "taken": orders, "after": {}, "phase": "F1901M"}


class MapTest(unittest.TestCase):
    def test_where_says_what_a_place_is_who_is_there_and_what_your_unit_may_do(self):
        turn = a_turn(a_game())
        said = opera.where(turn, "vienna")
        self.assertIn("Vienna (VIE), inland.", said)
        self.assertIn("Standing there: your A Vienna.", said)
        self.assertIn("An army can move from here to: Budapest (BUD), Galicia (GAL)", said)
        self.assertIn("Fleets cannot go there: it is inland.", said)
        self.assertIn("A Vienna to Galicia (`A VIE - GAL`)", said)
        self.assertIn("Armies cannot go there.", opera.where(turn, "ADR"))
        coasts = opera.where(turn, "St Petersburg")
        self.assertIn("A fleet on its south coast (STP/SC) can move to: Gulf Of Bothnia (BOT), Finland (FIN).", coasts)
        self.assertIn("no place called `Narnia`", opera.where(turn, "Narnia"))

    def test_near_counts_moves_and_names_who_could_strike_next(self):
        turn = a_turn(a_game())
        said = opera.near(turn, "Galicia", 1)
        self.assertIn("- 1 move away: Bohemia; Budapest [your A]; Rumania; Vienna [your A]; Warsaw", said)
        self.assertNotIn("2 moves away", said)
        self.assertIn("these could move into Galicia or support a move into it: your A Vienna; your A Budapest.", said)
        self.assertIn("2 moves away", opera.near(turn, "Galicia"))

    def test_a_path_is_the_shortest_way_for_an_army_or_a_fleet(self):
        turn = a_turn(a_game())
        self.assertIn("An army from Vienna to Albania: 2 moves, on an empty board and without convoys: "
                      "Vienna → Trieste → Albania.", opera.path(turn, "Vienna", "Albania"))
        self.assertIn("A fleet from Trieste to Tunis: 3 moves", opera.path(turn, "Trieste", "Tunis"))
        self.assertIn("An army cannot get from Vienna to Tunis", opera.path(turn, "Vienna", "Tunis", "army"))

    def test_the_whole_map_reads_as_a_note(self):
        note = opera.map_note(MAP, NAMES)
        self.assertIn("## Trieste (TRI), coast", note)
        self.assertIn("- army: VIE, BUD, ALB, VEN, SER, TYR", note)
        self.assertIn("- fleet STP/SC: BOT, FIN", note)


class CommandsTest(unittest.TestCase):
    def test_sealed_talk_takes_one_message_a_country_a_round_the_last_replacing(self):
        state = a_game(you=None)
        turn = a_turn(state, "FRANCE")
        said, ended = opera.turn_command(turn, "message", ["england", "Channel stays empty."], Settle())
        self.assertIn("They read it in round 2, and can answer then.", said)
        said, _ = opera.turn_command(turn, "message", ["England", "Changed my mind."], Settle())
        self.assertIn("Replaced your earlier message to England this round.", said)
        self.assertIn("not someone you can write to", opera.turn_command(turn, "message", ["France", "me"], Settle())[0])
        opera.turn_command(turn, "message", ["Everyone", "Peace."], Settle())
        opera.turn_command(turn, "end-turn", [], Settle())
        opera.apply_turn(state, "FRANCE", turn)
        self.assertEqual([(m["to"], m["text"]) for m in state["pending"]],
                         [("ENGLAND", "Changed my mind."), ("EVERYONE", "Peace.")])
        self.assertIn("FRANCE", state["talk"]["written"])

    def test_open_talk_delivers_as_the_turn_ends_and_gunboat_has_none(self):
        state = a_game(press="open", you=None)
        turn = a_turn(state, "FRANCE")
        said = opera.turn_command(turn, "message", ["England", "Hi"], Settle())[0]
        self.assertIn("England gets a turn to read it and answer", said)
        opera.turn_command(turn, "end-turn", [], Settle())
        opera.apply_turn(state, "FRANCE", turn)
        self.assertEqual(state["messages"][-1]["text"], "Hi")
        self.assertIn("ENGLAND", opera.next_step(state)[1])
        quiet = a_turn(a_game(press="gunboat", you=None), "FRANCE", "orders")
        self.assertEqual(opera.turn_command(quiet, "message", ["England", "Hi"], Settle())[0],
                         "There is no talk in this game.")

    def test_a_look_asked_again_and_answered_the_same_says_so_and_every_command_is_counted(self):
        turn = a_turn(a_game(you="FRANCE"))
        do = lambda *args: opera.turn_command(turn, args[0], list(args[1:]), Settle())[0]
        self.assertNotIn(opera.SAME_AGAIN, do("near", "Vienna"))
        self.assertNotIn(opera.SAME_AGAIN, do("near", "Budapest"), "another look")
        self.assertIn(opera.SAME_AGAIN, do("near", "Vienna"), "the same one again, answered the same")
        self.assertNotIn(opera.SAME_AGAIN, do("check", "A VIE - GAL"))
        self.assertNotIn(opera.SAME_AGAIN, do("check", "A VIE - TRI"), "other orders")
        self.assertIn(opera.SAME_AGAIN, do("check", "A VIE - TRI"))
        self.assertNotIn(opera.SAME_AGAIN, do("message", "England", "Hi"))
        self.assertNotIn(opera.SAME_AGAIN, do("message", "England", "Hi"), "only looks")
        self.assertEqual(turn["commands"], 8)
        json.dumps(turn)   # the door writes it back

    def test_check_reads_your_orders_keeps_each_unit_s_latest_and_takes_others_as_guesses(self):
        state = a_game(you="FRANCE")
        state["view"]["powers"]["RUSSIA"] = power(["A WAR"], ["WAR"], {"WAR": ["A WAR H", "A WAR - GAL"]})
        turn = a_turn(state)
        settle = Settle()
        said, _ = opera.turn_command(turn, "check", ["A VIE - GAL", "budapest supports vienna to galicia",
                                                     "F TRI - ROME"], settle)
        self.assertIn("- ✓ A Vienna to Galicia", said)
        self.assertIn("- ✓ A Budapest supports A Vienna to Galicia (read from `budapest supports vienna to galicia`)", said)
        self.assertIn("- ✗ `F TRI - ROME`", said)
        self.assertEqual(settle.asked[-1], {"AUSTRIA": ["A VIE - GAL", "A BUD S A VIE - GAL"]})
        self.assertIn("- yours: A Vienna to Galicia: fails (bounce)", said)
        self.assertIn("- yours: F Trieste holds", said)
        said, _ = opera.turn_command(turn, "check", ["Vienna to Bohemia", "A WAR H"], settle)
        self.assertEqual(settle.asked[-1], {"AUSTRIA": ["A VIE - BOH", "A BUD S A VIE - GAL"], "RUSSIA": ["A WAR H"]})
        self.assertIn("- ✓ Russia, your guess: A Warsaw holds", said)
        self.assertIn("Assumed, your guesses: Russia: A Warsaw holds. Every other unit holds.", said)

    def test_a_turn_ends_with_its_orders_confirmed_and_there_is_no_draw_to_call(self):
        state = a_game(press="gunboat", you=None)
        turn = a_turn(state, "AUSTRIA", "orders")
        self.assertEqual(opera.turn_command(turn, "draw", ["propose"], Settle()), ("opera: no such command: draw", False))
        said, ended = opera.turn_command(turn, "confirm", ["A VIE H"], Settle())
        self.assertTrue(ended)
        self.assertIn("Confirmed: A Vienna holds. Your turn ends.", said)
        self.assertEqual(opera.turn_command(turn, "check", ["A VIE H"], Settle())[0],
                         "Your turn is over: nothing more can be done in it.")
        opera.apply_turn(state, "AUSTRIA", turn)
        self.assertEqual(state["orders"]["AUSTRIA"], ["A VIE H"])

    def test_orders_never_confirmed_stand_as_last_checked_and_a_message_after_confirming_brings_another_turn(self):
        state = a_game(you=None)
        for p in opera.POWERS:
            opera.send(state, p, [])
        opera.deliver(state)
        turn = a_turn(state, "AUSTRIA")
        opera.turn_command(turn, "confirm", ["A VIE - GAL"], Settle())
        opera.apply_turn(state, "AUSTRIA", turn)
        for p in opera.POWERS[1:]:
            opera.send(state, p, [("AUSTRIA", "Galicia?")] if p == "RUSSIA" else [])
        opera.deliver(state)
        self.assertIn("AUSTRIA", opera.next_step(state)[1], "written to after confirming: one more turn")
        state["view"]["powers"]["ENGLAND"] = power(["F NAP"], ["NAP"], {"NAP": ["F NAP H", "F NAP - ION"]})
        turn = a_turn(state, "ENGLAND", "orders")
        opera.turn_command(turn, "check", ["Naples to the Ionian Sea"], Settle())
        said, _ = opera.turn_command(turn, "end-turn", [], Settle())
        self.assertIn("The orders you last checked stand: F Naples to Ionian Sea.", said)
        opera.apply_turn(state, "ENGLAND", turn)
        self.assertEqual(state["orders"]["ENGLAND"], ["F NAP - ION"])
        self.assertNotIn("ENGLAND", opera.next_step(state)[1])
        turn = a_turn(state, "AUSTRIA", "orders")
        self.assertIn("The orders you confirmed earlier stand.", opera.turn_command(turn, "end-turn", [], Settle())[0])
        opera.apply_turn(state, "AUSTRIA", turn)
        self.assertEqual(state["orders"]["AUSTRIA"], ["A VIE - GAL"])
        self.assertNotIn("AUSTRIA", opera.next_step(state)[1])

    def test_a_default_guide_is_there_to_read(self):
        self.assertTrue(opera.DEFAULT_GUIDE.startswith("# Opera basics"))
        self.assertIn("## Openings", opera.DEFAULT_GUIDE)


class PageTest(unittest.TestCase):
    def test_the_players_are_links_with_the_table_whole_and_a_link_in_a_message_is_words(self):
        state = a_game()
        text = opera.page(state, PLACES, "m.svg", link=lambda who: f"[[characters/{who}/{who}|{who}]]")
        row = next(line for line in text.splitlines() if line.startswith("| England |"))
        who = state["players"]["ENGLAND"]
        self.assertIn(f"| [[characters/{who}/{who}\\|{who}]] |", row, "its | escaped, or the table splits there")
        written = text.replace("### To England\n\n", "### To England\n\nAsk [[characters/Tom/Tom|Tom]] about it.\n")
        self.assertEqual(opera.read_form(written)[0]["to"]["England"], "Ask Tom about it.")

    def test_the_owner_writes_messages_then_orders_and_reads_back_how_they_were_read(self):
        state = a_game()
        text = opera.page(state, PLACES, "Test 1901a Spring.svg")
        self.assertIn("![[Test 1901a Spring.svg]]", text)
        self.assertIn("**You play Austria.**", text)
        self.assertIn("### To England", text)
        self.assertIn("- [ ] Ready: send these", text)
        written = text.replace("### To England\n\n", "### To England\n\nShall we?\n").replace("- [ ] Ready", "- [x] Ready")
        form, ready = opera.read_form(written)
        self.assertTrue(ready)
        self.assertEqual(form["to"]["England"], "Shall we?")
        state["talk"] = None
        text = opera.page(state, PLACES, "m.svg")
        self.assertIn("A Vienna:", text)
        self.assertIn("> [!note]- What each can do", text)
        filled = text.replace("A Vienna:", "A Vienna: to galcia").replace("A Budapest:", "A Budapest: to Rome")
        form, ready = opera.read_form(filled)
        self.assertEqual(form["orders"]["A Vienna"], "to galcia")
        state["form"] = form
        shown = opera.page(state, PLACES, "m.svg")
        self.assertIn("A Vienna: to galcia\n", shown, "the line as written")
        self.assertIn("- A Vienna: ✓ A Vienna to Galicia", shown)
        self.assertIn("A Budapest: to Rome\n", shown, "the line as written")
        self.assertIn("- A Budapest: ✗ visor could not read `rome` as a place. It can go to: Galicia,", shown)
        self.assertEqual(opera.read_form(shown)[0]["orders"]["A Vienna"], "to galcia", "the mark is not read back")
        read, fine = opera.owner_orders(state, PLACES)
        self.assertFalse(fine)

    def test_a_game_only_characters_play_is_watched(self):
        state = a_game(you=None)
        text = opera.page(state, PLACES, "m.svg", ["Mara (Austria)"])
        self.assertIn("Seven characters play this one by themselves", text)
        self.assertIn("Nothing: you are watching. Waiting for: Mara (Austria).", text)

    def test_conversations_and_history_read_as_notes(self):
        state = a_game(you=None)
        opera.send(state, "ENGLAND", [("FRANCE", "Channel?"), ("EVERYONE", "Hello all")])
        opera.deliver(state)
        found = opera.conversations(state["messages"])
        self.assertEqual(sorted(found), [("ENGLAND", "FRANCE"), (opera.EVERYONE, opera.EVERYONE)])
        note = opera.talk_note("ENGLAND", "FRANCE", found[("ENGLAND", "FRANCE")], 1901)
        self.assertIn("# England and France", note)
        self.assertIn("## Spring 1901, round 1", note)
        self.assertIn("**England:** Channel?", note)


if __name__ == "__main__":
    unittest.main()
