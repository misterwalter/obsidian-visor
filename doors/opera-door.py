#!/usr/bin/env python3
"""The opera door: the one way from a character's turn in a game of Opera (inside the wall) to the game.

Inside the wall, a player runs visor's opera commands (inside/opera): message, check, confirm, end-turn, draw,
where, near, path, situation. Each sends one request here. The door keeps the turn as the dispatcher wrote it
(turn.json, opera.turn_for), does what was asked (opera.turn_command) and writes the turn back, with what the
player has done in it so far. Nothing of the game itself changes here: the dispatcher takes the finished turn
into the game when the run ends (opera.apply_turn). What would happen with some orders is asked of the rules
engine, on a copy of the game that is never saved (opera_engine.py try), in a folder of the door's own, walled
like any tool. `confirm` and `end-turn` end the turn: the door leaves a closing message where the runner looks
for one (inside/finish's folder), and the run ends at once.

One request at a time.

Usage: opera-door.py <socket path> <turn dir> <finish dir> <engine dir> --python PYTHON --game GAME_JSON
                     [--sandbox yes|no]

<turn dir> holds turn.json; <engine dir> is where the engine is asked, a folder only the door uses.
"""

import argparse
import json
import os
import shutil
import socketserver
import sys
import threading
import types

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import media  # noqa: E402
import opera  # noqa: E402

ENGINE = os.path.join(HERE, "opera_engine.py")
COMMANDS = ("message", "check", "confirm", "end-turn", "draw", "where", "near", "path", "situation")


def log(text):
    sys.stderr.write(f"opera-door: {text}\n")
    sys.stderr.flush()


class Door(socketserver.StreamRequestHandler):
    turn_file = None
    finish = None
    engine = None   # the folder the engine is asked in
    python = None
    game = None     # the game's game.json, copied for each question
    sandbox = True
    lock = threading.Lock()

    def handle(self):
        line = self.rfile.readline(1 << 20).decode("utf-8", errors="replace").strip()
        try:
            request = json.loads(line)
            assert isinstance(request, dict) and request.get("command") in COMMANDS
            args = [str(a) for a in request.get("args") or []]
        except (ValueError, AssertionError, TypeError):
            log(f"REFUSED: not a request: {line[:200]}")
            return self.reply({"error": "the opera door takes one JSON request: {command, args}"})
        with self.lock:
            with open(self.turn_file, encoding="utf-8") as f:
                turn = json.load(f)
            try:
                said, ended = opera.turn_command(turn, request["command"], args, self.settle)
            except (media.MediaError, OSError, ValueError, KeyError) as error:
                log(f"{request['command']}: {error}")
                return self.reply({"error": f"the rules engine could not be asked: {str(error).strip()[:400]}"})
            write(self.turn_file, json.dumps(turn, indent=1))
            log(f"{request['command']} {json.dumps(args)[:300]}" + (" (ended the turn)" if ended else ""))
            if ended:
                write(os.path.join(self.finish, "message"), said + "\n")
        return self.reply({"said": said, "ended": ended})

    def settle(self, orders):
        """What the rules engine says would happen with these orders, on a fresh copy of the game."""
        shutil.rmtree(self.engine, ignore_errors=True)
        os.makedirs(self.engine)
        shutil.copyfile(self.game, os.path.join(self.engine, "game.json"))
        with open(os.path.join(self.engine, "request.json"), "w", encoding="utf-8") as f:
            json.dump({"orders": orders}, f)
        media.walled(types.SimpleNamespace(sandbox=self.sandbox, gpu="no"), self.engine,
                     [media._venv_root(self.python), ENGINE], [self.python, ENGINE, "try"], timeout=600)
        with open(os.path.join(self.engine, "reply.json"), encoding="utf-8") as f:
            return json.load(f)

    def reply(self, answer):
        self.wfile.write((json.dumps(answer) + "\n").encode("utf-8"))


def write(path, text):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("socket")
    parser.add_argument("turn")
    parser.add_argument("finish")
    parser.add_argument("engine")
    parser.add_argument("--python", required=True)
    parser.add_argument("--game", required=True)
    parser.add_argument("--sandbox", default="yes")
    args = parser.parse_args(argv)
    Door.turn_file = os.path.join(args.turn, "turn.json")
    Door.finish, Door.engine, Door.python, Door.game = args.finish, args.engine, args.python, args.game
    Door.sandbox = args.sandbox.lower() != "no"
    os.makedirs(args.finish, exist_ok=True)
    if os.path.exists(args.socket):
        os.remove(args.socket)
    with Server(args.socket, Door) as server:
        os.chmod(args.socket, 0o600)
        log(f"open for {json.load(open(Door.turn_file, encoding='utf-8'))['power']}")
        server.serve_forever()


if __name__ == "__main__":
    main(sys.argv[1:])
