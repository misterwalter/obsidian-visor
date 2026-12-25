#!/usr/bin/env python3
"""Tests for stopping a job (dispatcher/stopping.py, game.stream) and a run (stoppable.sh). What each kind of job does
once it is stopped is in test_dispatch.py.

    python3 tests/test_stopping.py
"""

import http.server
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import game  # noqa: E402
from dispatcher.stopping import Stop  # noqa: E402


class StopTest(unittest.TestCase):
    def test_a_stop_ends_what_is_waited_on_at_once_and_whatever_is_begun_after(self):
        stop, ended = Stop(), []
        with stop.ending(lambda: ended.append("before")):
            pass
        with stop.ending(lambda: ended.append("now")):
            stop.now("enough")
            self.assertEqual(ended, ["now"], "not what was over already")
        with stop.ending(lambda: ended.append("after")):
            self.assertEqual(ended, ["now", "after"], "ended as it begins")
        stop.now("another reason")
        self.assertEqual((stop.why, stop()), ("enough", "enough"), "the first reason stays")

    def test_the_reason_is_looked_for_when_asked_and_a_rest_is_cut_short(self):
        stop, reasons = Stop(), [None, "a note arrived"]
        self.assertIsNone(stop(), "nothing to look for")
        stop.when = lambda: reasons.pop(0)
        self.assertIsNone(stop())
        self.assertEqual(stop(), "a note arrived")
        started = time.time()
        stop.wait(20)
        self.assertLess(time.time() - started, 5)


class Silent(http.server.BaseHTTPRequestHandler):
    """Ollama while it loads a model or reads a prompt: it says nothing. After `first`, when that is given."""
    first, gone = None, None

    def log_message(self, *a):
        pass

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        if Silent.first == "refuse":
            self.send_error(500)
            return
        if Silent.first:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"message": {"content": Silent.first}}).encode() + b"\n")
        self.connection.settimeout(20)
        try:
            if not self.connection.recv(1):
                Silent.gone.set()
        except OSError:
            pass


class StreamTest(unittest.TestCase):
    def setUp(self):
        Silent.first, Silent.gone = None, threading.Event()
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Silent)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address = f"127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def stopped(self, pieces):
        stop = Stop()
        threading.Timer(0.3, lambda: stop.now("enough")).start()
        started = time.time()
        with self.assertRaises(game.Stopped):
            for piece in game.stream(self.address, {"model": "m"}, stop):
                pieces.append(piece)
        self.assertLess(time.time() - started, 5, "at once, not when the model next says something")
        self.assertTrue(Silent.gone.wait(5), "and the model server sees the connection close")

    def test_a_model_that_says_nothing_yet_is_stopped_at_once(self):
        pieces = []
        self.stopped(pieces)
        self.assertEqual(pieces, [])

    def test_a_model_part_way_through_its_answer_is_stopped_at_once(self):
        Silent.first, pieces = "Once", []
        self.stopped(pieces)
        self.assertEqual([p["message"]["content"] for p in pieces], ["Once"])

    def test_one_that_cannot_be_asked_is_an_error_and_not_a_stop(self):
        Silent.first = "refuse"
        with self.assertRaisesRegex(game.GameError, "the model `m` could not be asked: HTTP 500"):
            list(game.stream(self.address, {"model": "m"}, Stop()))
        with self.assertRaisesRegex(game.GameError, "could not be asked"):
            list(game.stream("127.0.0.1:1", {"model": "m"}))


class StoppableTest(unittest.TestCase):
    """stoppable.sh, as visor-run.sh uses it: a step before the agent, the agent, a step after."""

    RUN = """
        . "$HERE/stoppable.sh"
        say() { echo "$*" >> "$OUT/said"; }
        # A step whose work is under `timeout`, in a process group of its own, as a tool's is.
        step() { say "$1 begins"; timeout 30 sleep "$2"; local code=$?; say "$1 done"; return $code; }
        stoppable step before "$BEFORE"; say "before: $?"
        if [ -n "$STOPPED" ]; then NOT_STARTED=yes; (exit 143) & else NOT_STARTED=""; sleep "$AGENT" & fi
        AGENT_PID=$!
        [ -n "$NOT_STARTED" ] || say "agent begins"
        wait_for "$AGENT_PID" "$NOT_STARTED"; say "agent: $?"
        stoppable step after "$AFTER"; say "after: $?"
        """

    def run_it(self, at=None, why="cancelled", before="0", agent="0", after="0"):
        """The run, sent the signal once it has said `at`: what it said, and what stopped.txt holds, or None."""
        with tempfile.TemporaryDirectory() as out:
            said = os.path.join(out, "said")
            def text(path):
                return open(path).read() if os.path.exists(path) else None
            process = subprocess.Popen(["bash", "-u", "-c", self.RUN], stderr=subprocess.DEVNULL,
                                       env=dict(os.environ, HERE=HERE, OUT=out, BEFORE=before, AGENT=agent, AFTER=after))
            if at:
                for _ in range(200):
                    if at in (text(said) or ""):
                        break
                    time.sleep(0.05)
                time.sleep(0.2)
                if why:
                    with open(os.path.join(out, "stop"), "w") as f:
                        f.write(why)
                process.send_signal(signal.SIGUSR1)
            process.wait(timeout=10)
            # Each test sleeps for a time of its own, so as not to see another's, run beside it.
            for long in {before, agent, after} - {"0", "x"}:
                left = subprocess.run(["pgrep", "-f", f"^(timeout 30 )?sleep {long}$"], capture_output=True, text=True).stdout
                self.assertEqual(left, "", "nothing is left running")
            return text(said).split("\n")[:-1], text(os.path.join(out, "stopped.txt"))

    def test_with_no_stop_every_step_runs_and_keeps_its_exit(self):
        said, stopped = self.run_it(before="x")
        self.assertEqual(said, ["before begins", "before done", "before: 1", "agent begins", "agent: 0", "after begins",
                                "after done", "after: 0"])
        self.assertIsNone(stopped)

    def test_stopped_before_the_agent_it_is_never_started(self):
        said, stopped = self.run_it(at="before begins", before="21")
        self.assertEqual(said[:3], ["before begins", "before: 143", "agent: 143"])
        self.assertEqual(stopped, "cancelled")

    def test_stopped_while_the_agent_works_it_ends_and_the_run_finishes(self):
        said, stopped = self.run_it(at="agent begins", agent="22")
        self.assertEqual(said[2:], ["before: 0", "agent begins", "agent: 143", "after begins", "after done", "after: 0"])
        self.assertEqual(stopped, "cancelled")

    def test_stopped_in_a_step_after_the_agent_that_step_ends(self):
        said, stopped = self.run_it(at="after begins", after="23", why=None)
        self.assertEqual(said[-3:], ["agent: 0", "after begins", "after: 143"])
        self.assertEqual(stopped, "it was told to by hand\n")


if __name__ == "__main__":
    unittest.main()
