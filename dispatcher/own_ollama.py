"""Visor's own Ollama (own_ollama.py): while VISOR.md's `Own Ollama` box is ticked, visor installs Ollama's latest
release in a folder of its own, serves it as a systemd user service, keeps it up to date, and uses it in place of
the system's. All of it with visor's own account, so no root is needed, ever.

Installing and updating are a job in the background (`own_ollama.py install`), started only while visor is idle.
A new version is served once it is installed, at the next idle moment when no model is loaded, so an update never
cuts a job or a chat short. Visor goes over to its own copy once it is installed, and stays with it while the box
is ticked, answering or not, so that it never slips back to the system's and pulls models into that one. Unticked,
it stops its own and goes back to the system's, keeping what it installed and the models it pulled."""

import os
import subprocess
import sys
import time
import json
import urllib.request

import own_ollama
from dispatcher.notes import _stamp, write_file

# How often visor asks GitHub for a newer Ollama, and how soon it tries again after an install that failed.
CHECK_EVERY = 6 * 3600
RETRY_EVERY = 3600
# How long a newly started server has to answer before its start is said to have failed.
START_WAIT = 60


class OwnOllama:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    def _own_systemctl(self, *args):
        env = dict(os.environ, XDG_RUNTIME_DIR=os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
        try:
            return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=60, env=env)
        except (OSError, subprocess.TimeoutExpired) as error:
            return subprocess.CompletedProcess(args, 1, "", str(error))

    def _own_active(self):
        return self._own_systemctl("is-active", "--quiet", own_ollama.SERVICE).returncode == 0

    def _own_version(self):
        """The version visor's own server says it is, or None when it does not answer."""
        try:
            with urllib.request.urlopen(f"http://{self.own_ollama_address}/api/version", timeout=3) as reply:
                return json.load(reply).get("version")
        except (OSError, ValueError, AttributeError):
            return None

    def choose_ollama(self):
        """Point visor, its runs and the ollama program it runs at the server it uses now: its own once that is
        installed and the box is ticked, else the system's (visor.conf's `ollama`)."""
        own = self.own_ollama and own_ollama.installed(self.own_ollama_home) is not None
        # Only a change of server changes anything: the address and program in use are otherwise left alone.
        if own != self.own.get("in_use", False):
            self.own["in_use"] = own
            if own:
                self.ollama, self.ollama_command = self.own_ollama_address, own_ollama.binary(self.own_ollama_home)
            else:
                self.ollama, self.ollama_command = self.system_ollama, self.system_ollama_command
            address = self.ollama
            # Context lengths are each server's own to say.
            self._contexts = {}
            whose = "visor's own Ollama" if own else "the system's Ollama"
            self.log(f"now using {whose}, at {address}")

    def _own_carried(self):
        """The system's Ollama service's own settings, for visor's to run models the same way (own_ollama.carried)."""
        try:
            shown = subprocess.run(["systemctl", "show", "ollama", "--property=Environment", "--value"],
                                   capture_output=True, text=True, timeout=30).stdout
        except (OSError, subprocess.TimeoutExpired):
            return {}
        return own_ollama.carried(shown.strip())

    def _own_start(self):
        """Write the service for the version installed, and (re)start it. Returns what happened, for the owner."""
        path = os.path.join(self.own_unit_dir, own_ollama.SERVICE)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_file(path, own_ollama.unit(self.own_ollama_home, self.own_ollama_address, self._own_carried()))
        for args in (("daemon-reload",), ("enable", own_ollama.SERVICE), ("restart", own_ollama.SERVICE)):
            done = self._own_systemctl(*args)
            if done.returncode:
                return (False, f"`systemctl --user {' '.join(args)}` failed: "
                               f"{(done.stderr.strip().splitlines() or ['it said nothing'])[-1]}")
        wanted = own_ollama.installed(self.own_ollama_home)
        for _ in range(START_WAIT):
            answered = self._own_version()
            if answered:
                if answered != wanted:
                    return False, f"it answers as Ollama {answered}, not the {wanted} installed"
                return True, f"serving Ollama {answered} at {self.own_ollama_address}"
            time.sleep(1)
        return (False, f"it was started but did not answer at {self.own_ollama_address} within {START_WAIT} seconds. "
                       f"On the server, `journalctl --user -u {own_ollama.SERVICE}` says why")

    def tend_own_ollama(self, idle):
        """Look in on an install going now; while visor is idle, install, update and (re)start its own Ollama as
        due; and stop it when the box is unticked. Then use whichever server is the one now (choose_ollama)."""
        own = self.own
        if own["job"]:
            process = own["job"]
            if process.poll() is None:
                return
            try:
                with open(own["log"], encoding="utf-8", errors="replace") as f:
                    said = ([line for line in f.read().splitlines() if line.strip()] or ["it said nothing"])[-1]
            except OSError:
                said = "it said nothing"
            if process.returncode and not said.startswith("FAILED"):
                said = f"FAILED: the install stopped (exit {process.returncode}): {said}"
            own.update(job=None, ok=process.returncode == 0, said=f"{_stamp()}, {said}")
            self.log(f"own Ollama: {said}")
            if process.returncode == 0 and said.startswith("installed"):
                own["restart"] = True
        if not self.own_ollama:
            written = os.path.exists(os.path.join(self.own_unit_dir, own_ollama.SERVICE))
            if written and idle and not self.fetching and self._own_active():
                self._own_systemctl("disable", "--now", own_ollama.SERVICE)
                own["said"] = f"{_stamp()}, stopped: the box is unticked. What it installed and its models stay."
                self.log("own Ollama: stopped, as VISOR.md's box is unticked")
            self.choose_ollama()
            return
        installed = own_ollama.installed(self.own_ollama_home)
        # An install or a restart only while visor is idle: not under a job, nor under a model being pulled.
        if idle and not self.fetching:
            wait = CHECK_EVERY if own["ok"] else RETRY_EVERY
            if own["check_now"] or own["checked"] is None or self.now() - own["checked"] >= wait:
                own.update(checked=self.now(), check_now=False)
                own["log"] = os.path.join(self.state_dir, "own-ollama.log")
                with open(own["log"], "w", encoding="utf-8") as log:
                    own["job"] = subprocess.Popen([sys.executable, self.own_program, "install",
                                                   self.own_ollama_home], stdout=log, stderr=subprocess.STDOUT,
                                                  stdin=subprocess.DEVNULL, start_new_session=True)
                self.log("own Ollama: looking for a new release, to install it")
                return
            if installed and (own["restart"] or not self._own_active()):
                # A model loaded is a job's or a chat's: the new version waits until it is unloaded.
                if own["restart"] and self._own_active() and self._loaded():
                    pass
                elif own["restart"] or own["start_failed"] is None or self.now() - own["start_failed"] >= RETRY_EVERY:
                    started, said = self._own_start()
                    own.update(restart=False, said=f"{_stamp()}, {said}",
                               start_failed=None if started else self.now())
                    self.log(f"own Ollama: {said}")
        self.choose_ollama()

    def own_ollama_lines(self):
        """VISOR.md's `## Ollama`, after its box: what visor has of its own, and how it last went."""
        own = self.own
        installed = own_ollama.installed(self.own_ollama_home)
        lines = []
        if not self.own_ollama:
            lines.append(f"Visor uses the system's Ollama, at {self.system_ollama}."
                         + (f" Its own, Ollama {installed}, is installed and stopped." if installed else ""))
        elif not installed:
            lines.append(f"Visor's own: not installed yet. It is installed when visor is next idle, from Ollama's "
                         f"releases on GitHub, into `{self.own_ollama_home}`. Until then visor uses the system's, at "
                         f"{self.system_ollama}.")
        else:
            answers = self._own_version()
            lines.append(f"Visor's own: Ollama {installed}, at {self.own_ollama_address}, "
                         + (f"answering as {answers}." if answers else "**not answering**.")
                         + (" A newer version is installed, and served once nothing is loaded." if own["restart"] else ""))
        if own["said"]:
            lines.append("")
            lines.append(f"Last: {own['said']}")
        return lines
