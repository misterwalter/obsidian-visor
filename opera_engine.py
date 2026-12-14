#!/usr/bin/env python3
"""Opera's board and rules: the `diplomacy` package (AGPL), run by its own Python, which visor
never imports. Visor installs it apart (install.sh) and asks this script one thing at a time.

    opera_engine.py COMMAND        (in a folder holding request.json; the answer goes to reply.json)

game.json in the same folder is the game, in the package's own saved form. Commands:

    new       a game at Spring 1901
    view      where everything stands: the phase, each country's units and centres, what each
              unit may be ordered, the provinces' names
    check     which of some orders the rules refuse, and why: {"power", "orders"}
    process   the phase resolved: {"orders": {power: [orders]}, "orders_map": file, "said": text}.
              Before resolving, the board with these orders on it is drawn to orders_map
    draw      the map as it stands: {"out": file, "said": text, "orders": {power: [orders]}}, with the
              orders given drawn on it, if any (the owner's, before the phase resolves); not saved
    end       the game declared over, as a draw among those left
    map       where each place leads: {"army": {place: [places]}, "fleet": {...}, "kind": {place: "LAND",
              "COAST" or "WATER"}}, for a player's questions about the map (opera.py)
    try       what would happen if the phase resolved with these orders: {"orders": {power: [orders]}},
              any unit not given one holding. Nothing is saved: {"refused": {order: why}, "results": {unit:
              [results]}, "after": {power: {"units", "centers", "retreats"}}, "phase": the next phase}
"""

import json
import os
import re
import sys

from diplomacy import Game
from diplomacy.engine.renderer import Renderer
from diplomacy.utils.export import from_saved_game_format, to_saved_game_format

GAME = "game.json"
WIN = 18  # supply centres for a game of one's own: more than half of the 34


def load():
    with open(GAME, encoding="utf-8") as f:
        return from_saved_game_format(json.load(f))


def save(game):
    with open(GAME + ".tmp", "w", encoding="utf-8") as f:
        json.dump(to_saved_game_format(game), f)
    os.replace(GAME + ".tmp", GAME)


def names(game):
    """Every place's name, by its code: {"VIE": "Vienna", "STP/NC": "St Petersburg (north coast)"}."""
    found = {}
    for name, code in game.map.loc_name.items():
        shown = " ".join(w.capitalize() if w not in ("OF", "COAST)") else w.lower() for w in name.split())
        shown = re.sub(r"\((\w+) coast\)", lambda m: f"({m.group(1).lower()} coast)", shown, flags=re.IGNORECASE)
        found.setdefault(code.upper(), shown.replace("Mid-atlantic", "Mid-Atlantic"))
    return found


def aliases(game):
    """The everyday names the rules know each place by, beside its own: {"ionian": "ION", "lyons": "LYO",
    "mid": "MAO"}. Only plain words, for places the map has."""
    codes = {code.upper() for code in game.map.loc_name.values()}
    found = {}
    for alias, code in game.map.aliases.items():
        alias, code = alias.strip(), code.strip().upper()
        if code in codes and re.fullmatch(r"[A-Z][A-Z .'-]*", alias):
            found.setdefault(alias.lower(), code)
    return found


def view(game):
    possible = game.get_all_possible_orders()
    powers = {}
    for name, power in game.powers.items():
        orderable = game.get_orderable_locations(name)
        powers[name] = {
            "units": list(power.units), "centers": list(power.centers), "homes": list(power.homes or []),
            "retreats": {unit: list(places) for unit, places in (power.retreats or {}).items()},
            "orderable": {loc: sorted(possible.get(loc, [])) for loc in orderable},
            "adjust": len(power.centers) - len(power.units) if game.phase_type == "A" else 0,
            "out": not power.units and not power.centers,
        }
    winner = [name for name, power in game.powers.items() if len(power.centers) >= WIN]
    return {"phase": game.get_current_phase(), "type": game.phase_type, "powers": powers,
            "done": bool(game.is_game_done), "winner": winner, "names": names(game), "aliases": aliases(game),
            "centres": sorted(game.map.scs), "win": WIN}


def draw(game, out, said, orders=False):
    # Each province carries its three-letter code, the one orders are written in ("A PAR - BUR").
    svg = Renderer(game).render(incl_orders=orders, incl_abbrev=True)
    svg = re.sub(r"<!DOCTYPE[^>]*>", "", svg, count=1)
    if said:
        svg = svg.replace(f">{game.get_current_phase()}<", f">{said}<")
    with open(out, "w", encoding="utf-8") as f:
        f.write(svg)


def _why(error):
    """The rules' reason for refusing an order, in plain words: "UNIT CANNOT MOVE VIA CONVOY INTO DESTINATION: A MUN -
    BEL" is "unit cannot move via convoy into destination"."""
    return str(error).rsplit(": ", 1)[0].strip().lower()


def graph(game):
    """Where an army and a fleet can go from each place, and what kind of place each is. A place with two coasts
    (St Petersburg, Spain, Bulgaria) is a fleet's by its coast: STP/NC."""
    places = sorted({loc.upper() for loc in game.map.locs})
    army, fleet, kind = {}, {}, {}
    for here in places:
        kind[here] = game.map.area_type(here)
        army[here] = [there for there in places if there != here and game.map.abuts("A", here, "-", there)]
        fleet[here] = [there for there in places if there != here and game.map.abuts("F", here, "-", there)]
    return {"army": army, "fleet": fleet, "kind": kind}


def trial(game, orders):
    """The phase resolved on a copy of the game, never saved, with these orders: {power: [orders]}. Each order is
    given alone, so the rules' reason for refusing one is its own."""
    refused = {}
    for power, given in orders.items():
        for order in given:
            game.error = []
            game.set_orders(power, [order], replace=False)
            if game.error:
                refused[order] = "; ".join(_why(e) for e in game.error)
    game.process()
    history = game.get_phase_history()
    done = history[-1] if history else None
    after = {name: {"units": list(power.units), "centers": list(power.centers),
                    "retreats": {unit: list(places) for unit, places in (power.retreats or {}).items()}}
             for name, power in game.powers.items()}
    return {"refused": refused,
            "results": {unit: [str(r) for r in results] for unit, results in (done.results if done else {}).items()},
            "taken": {p: list(o) for p, o in (done.orders if done else {}).items()},
            "after": after, "phase": game.get_current_phase()}


def main(command):
    with open("request.json", encoding="utf-8") as f:
        asked = json.load(f)
    reply = {}
    if command == "new":
        game = Game()
        save(game)
        reply = view(game)
    elif command == "view":
        reply = view(load())
    elif command == "check":
        refused = {}
        for order in asked["orders"]:
            game = load()
            game.set_orders(asked["power"], [order], replace=False)
            if game.error:
                refused[order] = "; ".join(_why(e) for e in game.error)
        reply = {"refused": refused}
    elif command == "process":
        game = load()
        for power, orders in asked["orders"].items():
            if orders:
                game.set_orders(power, orders)
        if asked.get("orders_map"):
            draw(game, asked["orders_map"], asked.get("said", ""), orders=True)
        before = game.get_current_phase()
        game.process()
        history = game.get_phase_history()
        done = history[-1] if history else None
        reply = {"resolved": before,
                 "orders": {p: list(o) for p, o in (done.orders if done else {}).items()},
                 "results": {unit: [str(r) for r in results] for unit, results in (done.results if done else {}).items()},
                 "view": view(game)}
        save(game)
    elif command == "draw":
        # With orders, the board with them on it, as they stand before the phase resolves: the game is not saved.
        game = load()
        for power, orders in (asked.get("orders") or {}).items():
            if orders:
                game.set_orders(power, orders)
        draw(game, asked["out"], asked.get("said", ""), orders=bool(asked.get("orders")))
    elif command == "end":
        game = load()
        game.draw()
        save(game)
        reply = view(game)
    elif command == "map":
        reply = graph(load())
    elif command == "try":
        reply = trial(load(), asked.get("orders") or {})
    else:
        raise SystemExit(f"opera_engine: unknown command {command}")
    with open("reply.json", "w", encoding="utf-8") as f:
        json.dump(reply, f)


if __name__ == "__main__":
    main(sys.argv[1])
