#!/usr/bin/env python3
"""Whole rounds in which an agent makes a file for the owner: the real runner, wall and pi, with a stand-in for the
model server that answers from a script. What went wrong before was between the parts, each right by itself: a reply's
commands ran at the same time, so `show` looked for a file that was still being made, and `finish` ended the round.

    python3 tests/test_show_rounds.py
"""

import http.server
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
PAUSED = 75
PIXEL = ("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwAD"
         "hgGAWjR9awAAAABJRU5ErkJggg==")


def bash(command):
    return "bash", {"command": command}


def draw(path, wait=0):
    """A shell command that makes a picture of one pixel, unlike any other: its path follows it in the file."""
    return f"sleep {wait}; echo {PIXEL} | base64 -d > {path}; printf {path} >> {path}"


def calls(made, turn=0):
    return [{"index": i, "id": f"c{turn}-{i}", "type": "function",
             "function": {"name": name, "arguments": json.dumps(given)}} for i, (name, given) in enumerate(made)]


class Model(http.server.BaseHTTPRequestHandler):
    """Answers each request with the next reply of the server's script: text, the tool calls made in one reply, or
    the reply as it is sent (a thought, with no words)."""
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def answer(self, body, kind="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer(b'{"models":[]}')

    def do_POST(self):
        asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if "chat/completions" not in self.path:
            return self.answer(json.dumps({"parameters": "num_ctx 32768", "model_info": {"x.context_length": 32768},
                                           "capabilities": ["completion", "tools"], "details": {}}).encode())
        if not asked.get("messages"):
            return self.answer(b'{"error":"no messages"}', status=400)   # the wall's check knocks with one
        self.server.asked.append(asked["messages"])
        turn = sum(1 for m in asked["messages"] if m["role"] == "assistant")
        reply = self.server.script[min(turn, len(self.server.script) - 1)]
        if isinstance(reply, dict):
            delta, why = {"role": "assistant", **reply}, "tool_calls" if "tool_calls" in reply else "stop"
        elif isinstance(reply, str):
            delta, why = {"role": "assistant", "content": reply}, "stop"
        else:
            delta, why = {"role": "assistant", "content": None, "tool_calls": calls(reply, turn)}, "tool_calls"
        def chunk(delta, why=None, **more):
            return b"data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "fake", "choices": [
                {"index": 0, "delta": delta, "finish_reason": why}], **more}).encode() + b"\n\n"
        self.answer(chunk(delta) + chunk({}, why, usage={"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110})
                    + b"data: [DONE]\n\n", "text/event-stream")


@unittest.skipUnless(shutil.which("bwrap") and os.path.exists(os.path.expanduser("~/.npm-global/bin/pi")),
                     "needs bubblewrap and pi")
class ShowRoundsTest(unittest.TestCase):
    def setUp(self):
        # Not in /tmp, which the wall hides from what it runs.
        self.top = tempfile.mkdtemp(prefix="visor-show-rounds.", dir=os.path.expanduser("~"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        self.server.asked = []
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        with open(os.path.join(HERE, "pi", "models.json")) as f:
            listed = json.load(f)
        first = listed["providers"]["ollama"]["models"][0]
        listed["providers"]["ollama"]["models"] = [dict(first, id="fake", name="fake")]
        os.makedirs(os.path.join(self.top, "set", "pi"))
        with open(os.path.join(self.top, "set", "pi", "models.json"), "w") as f:
            json.dump(listed, f)
        with open(os.path.join(self.top, "ollama"), "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(self.top, "ollama"), 0o755)
        # A name of its own: the run is called after it, and so are its sockets, where every test's are.
        self.task = os.path.join(self.top, os.path.basename(self.top).rpartition(".")[2] + ".md")
        with open(self.task, "w") as f:
            f.write("Agent: make the thing\n")

    def run_round(self, script, *flags, source="-", tries="5"):
        """A round as the dispatcher runs one: a part after another, while it is paused. Returns each part's results."""
        self.server.script, results = script, os.path.join(self.top, "results")
        env = dict(os.environ, VISOR_OLLAMA=f"127.0.0.1:{self.server.server_port}", VISOR_SHOW_TRIES=tries,
                   VISOR_OLLAMA_COMMAND=os.path.join(self.top, "ollama"),
                   VISOR_HARNESS_SETTINGS=os.path.join(self.top, "set"), VISOR_WORK=os.path.join(self.top, "work"),
                   VISOR_RESULTS=results, VISOR_FOLDERS=os.path.join(self.top, "folders"))
        parts = []
        while True:
            later = ["--fork", parts[-1], "--after", parts[-1]] if parts else []
            if parts and "--agent" in flags:
                later += ["--continue", parts[-1]]
            # Into a file, as the dispatcher has it: a pipe would be held open by what the runner leaves asleep.
            with open(os.path.join(self.top, "said"), "w") as said:
                done = subprocess.run([os.path.join(HERE, "visor-run.sh"), source, self.task, "fake", "pi", *flags, *later],
                                      env=env, stdout=said, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=120)
            (new,) = set(os.listdir(results)) - set(parts)
            parts.append(new)
            if done.returncode != PAUSED:
                self.assertEqual(done.returncode, 0, self.read(self.top, "said")[-2500:])
                return [os.path.join(results, part) for part in parts]

    def shown(self, part):
        return sorted(name for name in os.listdir(os.path.join(part, "shown")) if not name.startswith("."))

    def read(self, *path):
        with open(os.path.join(*path)) as f:
            return f.read()

    def test_a_file_made_shown_and_finished_with_in_one_reply_is_shown(self):
        (part,) = self.run_round([[bash(draw("chart.png", wait=2)), bash("show chart.png"), bash("finish 'Here it is.'")],
                                  "x"], "--agent")
        self.assertEqual(self.shown(part), ["chart.png"])
        self.assertIn("Here it is.", self.read(part, "final-message.md"))
        self.assertFalse(os.path.exists(os.path.join(part, "tmp")), "its /tmp goes with the round")

    def test_an_analysis_of_a_folder_project_shows_a_file_and_one_left_in_tmp_is_found(self):
        story = os.path.join(self.top, "story")
        os.makedirs(story)
        with open(os.path.join(story, "one.md"), "w") as f:
            f.write("Once.\n")
        (part,) = self.run_round([[bash(draw("/tmp/a.png")), bash("show /tmp/a.png")], [bash("echo x,y > /tmp/table.csv")],
                                  "The words are in one.md, the table in /tmp/table.csv."],
                                 "--analysis", "--folder", source=story)
        self.assertEqual(self.shown(part), ["a.png", "table.csv"])

    def test_a_file_an_agent_only_thought_of_giving_is_shown(self):
        (part,) = self.run_round([{"content": "I'll make both files for you.", "tool_calls": calls(
                                      [bash("echo '- tent' > /tmp/list.md; echo a,b > here.csv; echo x > /tmp/other.md")])},
                                  {"reasoning": "Done: here.csv, and `/tmp/list.md`. Would you like me to show them?"}], "--agent")
        self.assertEqual(self.read(part, "final-message.md"), "I'll make both files for you.\n")
        self.assertEqual(self.shown(part), ["here.csv", "list.md"])

    def test_finish_is_refused_until_what_the_note_asks_for_is_shown(self):
        (part,) = self.run_round([[bash("finish 'All done.'")], [bash(draw("fake.txt")), bash("show fake.txt")],
                                  [bash("finish 'Now?'")], [bash(draw("chair.png")), bash("show chair.png")],
                                  [bash("finish 'The chair is drawn.'")], "x"], "--agent", "--must-show", "*.png")
        self.assertEqual(self.shown(part), ["chair.png", "fake.txt"])
        self.assertIn("The chair is drawn.", self.read(part, "final-message.md"))
        self.assertEqual(self.read(part, "must-show", "left"), "")
        said = json.dumps(self.server.asked[-1])
        self.assertIn("finish: not yet. The owner asked for these files", said)
        self.assertIn("*.png: nothing shown has such a name", said)
        self.assertIn("# What you must show", self.read(part, "system-prompt.txt"))

    def test_a_round_that_ends_without_it_is_sent_back_with_its_folder_and_its_tmp(self):
        first, second = self.run_round(
            [[bash("echo 'half a script' > /tmp/script.py; echo kept > here.txt")], "I will draw it next.",
             [bash("cat /tmp/script.py here.txt"), bash(draw("/tmp/chair.png")), bash("show /tmp/chair.png")], "Drawn."],
            "--agent", "--must-show", "*.png")
        self.assertIn("**PAUSED: it ended without showing `*.png`, which the note asks for, so it carries on to do that "
                      "(try 1 of 5).** Not finished and not failed: it was sent back", self.read(first, "report.md"))
        self.assertIn("YOU ARE NOT DONE YET", self.read(second, "prompt.txt"))
        self.assertIn("half a script\\nkept", json.dumps(self.server.asked[-1]))
        self.assertEqual(self.shown(second), ["chair.png"])
        self.assertEqual((self.read(second, "must-show", "left"), self.read(second, "must-show", "tries")), ("", "1\n"))

    def test_one_it_made_and_did_not_show_is_shown_for_it_and_one_never_made_ends_the_round_in_the_end(self):
        first, last = self.run_round([[bash(draw("/tmp/chair.png"))], "I drew a chair, and have no words."],
                                     "--agent", "--must-show", "*.png, *.md", tries="1")
        self.assertEqual(self.shown(first), ["chair.png"], "without asking it again")
        self.assertEqual(self.read(first, "must-show", "again"), "*.md: nothing shown has such a name\n")
        self.assertEqual(self.read(last, "must-show", "left"), "*.md: nothing shown has such a name\n")
        self.assertIn("- agent minutes: 0   agent exit: 0", self.read(last, "report.md"))


if __name__ == "__main__":
    unittest.main()
