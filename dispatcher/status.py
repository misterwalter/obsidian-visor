"""What waits and what runs: the queue, in the order it runs (work_queue), running one piece of it,
STATUS.md, and the sample notes."""

import datetime
import fcntl
import glob
import json
import os
import re
import subprocess
import threading
import time
import traceback

import board
import kinds
import media
import models
import notefiles
import runs
import samples
import schedule
import server_note
import tools

from dispatcher.notes import (
                              _changed, _link, _stamp, error_said, FLAG, HERE, IDLE, MEDIA_ROUNDS, SCHEDULED,
                              parse_header, split_note, unflagged, write_file)
import dispatcher.server
from dispatcher.server import lock_said, visor_job
from dispatcher.stopping import TICKED


# Harnesses that can carry on a saved conversation (visor-run.sh --fork).
# The kinds of note that go ahead of the rest of the queue (queue): each makes something and runs no model, so
# it takes moments. A game's first turn, which does run one, waits behind the notes already there, as a turn
# asked for (start_game).
QUICK = ("new project", "new character", "game", "opera")
# How the queue is ordered, as STATUS.md says it above the queue (work_queue).
QUEUE_ORDER = ("In the order it runs: yours (New project, New character, Game and Opera notes first, as they take "
               "moments; then your other notes, the game turns you asked for, and what your Ready in an "
               "Opera game lets happen), then subjobs (the "
               "pictures and voices your notes left to make), then scheduled work that is due, then idle work. "
               "Of scheduled and idle work, whatever ran longest ago goes first.")

# What STATUS.md says above its downloads and updates (upkeep_status).
UPKEEP_SAID = ("What visor does beside your notes: the models and tools it fetches, its own updates, and the jobs "
               "it set up to run on this server by themselves. A model's download starts at visor's next look, "
               "one at a time, even while a job runs. Registering a model from its recipe, deleting one, and "
               "installing a tool wait until visor is idle. Each model's and tool's own note says more.")
# STATUS.md's second line: when visor last wrote it, in the server's own time zone. It is written at least every
# HEARTBEAT seconds, by the main loop or, while a job keeps that busy, by its own thread (dispatch.heartbeat):
# a stamp much older than that means visor, the server or sync has stopped.
STAMP = "Last updated at %H:%M on %Y-%m-%d"
STAMPED = re.compile(r"^Last updated at (\d\d:\d\d) on (\d{4}-\d\d-\d\d)$", re.M)
HEARTBEAT = 1800
RECENT_DAYS = 7          # how far back `Recent` in it goes
STANDING_EVERY = 300     # seconds between asking systemd about the standing jobs


def _server_line(path):
    """What a model's note says after `On this server:`, as visor last wrote it there; '' when it says nothing."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            found = re.search(r"^On this server: (.*)$", f.read(), re.M)
    except OSError:
        return ""
    return found.group(1).strip() if found else ""


def _minute(text):
    """The first `YYYY-MM-DD HH:MM` in a text, such as systemd's `Thu 2026-11-27 04:41:12 CET`; None if none."""
    found = re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d", text or "")
    return found.group(0) if found else None


class Status:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state."""

    # Held while STATUS.md is read and written: the main loop and the heartbeat thread both write it.
    status_lock = threading.Lock()

    # The notes in inbox/

    def queue(self):
        """Notes ready to take, in the order they will be taken."""
        # Quick notes first (QUICK: each makes something and runs no model), then replies, then new notes,
        # each oldest first. A reply is a note that visor has already answered in: its own sections are in it.
        quick, replies, fresh = [], [], []
        for name in os.listdir(self.folder("inbox")):
            path = os.path.join(self.folder("inbox"), name)
            if not notefiles.is_note(name) or not os.path.isfile(path):
                continue
            (quick if self._is_quick(path) else replies if self._is_reply(path) else fresh).append(
                (_changed(path), path))
        return [path for _, path in sorted(quick) + sorted(replies) + sorted(fresh)]

    def _is_quick(self, path):
        """Whether a note is of a kind that goes ahead of the rest of the queue (QUICK)."""
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return kinds.kind_of(parse_header(split_note(unflagged(f.read()))[0])) in QUICK
        except OSError:
            return False

    # The queue: everything waiting to run, in the order it will (once, and STATUS.md)

    def work_queue(self):
        """Everything waiting to run, in the order it will (QUEUE_ORDER): the owner's notes and the game turns
        they asked for; then subjobs; then scheduled work due; then idle work. Within scheduled and idle work,
        what ran longest ago goes first; a game's memory goes before other idle work, unless it was cancelled:
        then it waits its turn as that does. Each is a dict:
        what ("note", "turn", "subjob", "memory", "benchmark"...), class ("yours", "subjob", "scheduled", "idle"),
        target (a note's path, or a subjob), game (a game's name), how, ready, why (when not ready),
        said (how STATUS.md names it)."""
        def item(what, class_, target, said, ready=True, why="", last="", **more):
            found = {"what": what, "class": class_, "target": target, "said": said, "ready": ready, "why": why,
                     "last": last, "how": None, "game": None}
            found.update(more)
            return found
        items = []
        for path in self.queue():
            settled = self.settled(path)
            items.append(item("note", "yours", path, _link(path), settled, "" if settled else "still arriving"))
        def open_(folder):
            """(ready, why) for work that writes in a folder."""
            return (False, self._closed_said(folder)) if self._is_closed(folder) else (True, "")
        for name, path in self._games_asked():
            items.append(item("turn", "yours", path, f"{_link(path)}, the turn you asked for",
                              *open_(os.path.dirname(path)), how="asked", game=name))
        operas = self._opera_work()
        for class_, name, path, said, last, power in operas:
            if class_ == "yours":
                items.append(item("opera", "yours", path, said, *open_(os.path.dirname(path)), game=name, power=power))
        for job in self._subjobs()["jobs"]:
            ready, why = self._subjob_ready(job)
            items.append(item("subjob", "subjob", job, self._subjob_said(job), ready, why))
        runs = self._repeat_runs()
        due = self.repeat_due()
        later = {SCHEDULED: [], IDLE: []}
        for path in due:
            how = self._repeat_home(path)[0]
            later[how].append(item("note", how, path, _link(path), how=how,
                                   last=runs.get(os.path.basename(path), {}).get("last", "")))
        for how in (SCHEDULED, IDLE):
            for last, name, path in self._games_repeating(how):
                later[how].append(item("turn", how, path, f"{_link(path)}, a turn by itself", *open_(os.path.dirname(path)),
                                       how=how, game=name, last=last))
        board_scheduled, board_idle = self._board_due()
        for how, visits in ((SCHEDULED, board_scheduled), (IDLE, board_idle)):
            for last, name, ready, why in visits:
                later[how].append(item("board", how, name, f"{name}'s visit to the board", ready, why, last=last,
                                       how=how))
        for class_, name, path, said, last, power in operas:
            if class_ == IDLE:
                later[IDLE].append(item("opera", IDLE, path, said, *open_(os.path.dirname(path)), how=IDLE, game=name,
                                        last=last, power=power))
        memories = []
        for name, path in self._games_to_summarise():
            cancelled = self._game_state(name).get("memory cancelled", "")
            (later[IDLE] if cancelled else memories).append(
                item("memory", IDLE, path, f"{_link(path)}, its memory", *open_(os.path.dirname(path)), how=IDLE,
                     game=name, last=cancelled))
        items += sorted(later[SCHEDULED], key=lambda i: i["last"])
        idle = memories + sorted(later[IDLE], key=lambda i: i["last"])
        for work in self.benchmark_queue():
            idle.append(item("benchmark", IDLE, work["model"], work["said"], not work["held"], f"because {work['held']}",
                             how=IDLE, run=work["run"]))
        if self._inbox_waiting():
            # A note in inbox/ still settling stops an idle run the moment it starts: so none starts, only to be
            # cut off, one after another, until the note is taken.
            for waiting in idle:
                if waiting["ready"]:
                    waiting["ready"], waiting["why"] = False, "waits: something is arriving in `inbox/`"
        return items + idle

    def run_work(self, work):
        """One piece of work that is not an owner's note in inbox/, under the run lock like any run."""
        lock = open(os.path.join(self.state_dir, "run.lock"), "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            self.write_status()
            return self.lock_wait_said()
        what, target = work["what"], work["target"]
        self.holding_lock, self.idle_run = True, work["class"] == IDLE
        try:
            with self._job():
                if what == "turn":
                    message = self.game_turn(work["game"], target, work["how"])
                elif what == "memory":
                    message = self.summarise_game(work["game"], target)
                elif what == "board":
                    message = self.board_visit(target, work["how"])
                elif what == "opera":
                    message = self.opera_step(work["game"], target, work.get("power"))
                elif what == "benchmark":
                    message = self.run_benchmark(target, work.get("run"))
                else:
                    message = self.run_subjob(target)
        except Exception:
            trace = traceback.format_exc()
            message = f"{work['said']}: FAILED:\n{trace}"
            if what == "turn":
                state = self.load_state(os.path.basename(target))
                if state.get("running"):
                    state["running"] = None
                    self.save_state(state)
                try:
                    if os.path.exists(target):
                        self._game_failed(work["game"], target, "something went wrong in visor itself, not in the "
                                                                "note; change the note, or tick Go again, to try "
                                                                "again.\n\n" + error_said(trace))
                except OSError as failure:
                    # Never let the telling of one failure stop the dispatcher: were the turn first in the
                    # queue again, nothing after it would ever run. It is passed over until the note changes.
                    game_state = self._game_state(work["game"])
                    game_state["failed"] = _changed(target) if os.path.exists(target) else None
                    self._game_save(work["game"], game_state)
                    message += f"\nAnd the note could not be told: {failure}"
            elif what == "benchmark":
                self.benchmark_failed(target, trace)
            elif what == "subjob":
                # Never tried again for ever: said in STATUS.md, and taken off the list.
                kept = self._subjobs()
                kept["jobs"] = [j for j in kept["jobs"] if j.get("id") != target.get("id")]
                kept["failed"].append({"owner": target.get("owner") or "", "folder": target.get("folder") or "",
                                       "files": target.get("files") or [], "when": _stamp(),
                                       "said": "something went wrong in visor itself: "
                                               + trace.strip().splitlines()[-1]})
                self._subjobs_save(kept)
        finally:
            self.holding_lock = self.idle_run = False
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()
        self._upkeep(self.write_status)
        return message

    def samples(self):
        """Every sample note, by name: each kind of job, from what this server has. Project
        and character names live only in the server's settings: this repository is public."""
        names = sorted(self.projects)
        folders_ = [n for n in names if self.projects[n]["folder"]]
        repos = [n for n in names if not self.projects[n]["folder"]]
        listed = lambda these: ", ".join(f"`{n}`" for n in these) or "none yet"
        have = sorted(self._images_on_disk())
        ctx = {"project": names[0] if names else "my-project", "project_list": listed(names),
               "folders": folders_, "folder_list": listed(folders_), "repos": repos, "repo_list": listed(repos),
               "models": {name: self._about(name) for name in sorted(self.models)},
               "characters": self.known_characters(), "image_have": have,
               "image_about": {name: self._about(name, "image")
                               + ("; the default" if name == self.media.default_image else "") for name in have},
               "default_image": self.media.default_image or "none: name one on each note, or mark one "
                                                            "`Default` ticked in its model note",
               "image_default": self.media.default_image,
               "video_have": sorted(self._videos_on_disk()),
               "video_about": {name: self._about(name, "video")
                               + ("; the default" if name == self.media.default_video else "")
                               for name in self._videos_on_disk()},
               "default_video": self.media.default_video or "none: name one on each note, or mark one "
                                                            "`Default` ticked in its model note",
               "videos": self.video_models_table(),
               "improvers": listed(media.improvers(self.media.image_models)),
               "language": self.language_models(), "images": self.image_models(), "voices": self.voices(),
               "transcription": self.transcription(), "edits": self.edit_models_table(),
               "characters_known": ", ".join(self.known_characters()) or "nobody yet"}
        # Each as visor would tidy it, so that a copy taken as it stands has nothing to mark or add.
        return {name: kinds.tidy(make(ctx), samples.KINDS[name]) for name, make in samples.NOTES.items()}

    def ensure_sample(self):
        """Keep the sample notes in their folder, samples/: put one back if it is gone, and bring it up
        to date when what it describes has changed, such as a model downloaded."""
        if not os.path.isdir(self.samples_folder):
            os.makedirs(self.samples_folder)
            os.chmod(self.samples_folder, 0o2775)
        for name, text in self.samples().items():
            path = os.path.join(self.samples_folder, name)
            try:
                with open(path, encoding="utf-8") as f:
                    current = f.read()
            except FileNotFoundError:
                current = None
            if current != text:
                write_file(path, text)
                self.log(f"wrote {name}" if current is None else f"updated {name}")

    def lock_wait_said(self):
        """What visor's log says while another job holds the run lock: visor's own standing job (visor_job) by
        its name, else one started by hand; then its command."""
        holder = self.lock_holder() or "just ended"
        job = visor_job(holder)
        who = "visor's own `" + job[0] + "`" if job else "a job started by hand"
        return f"{who} holds the run lock; waiting for it: {holder}"

    # Downloads and updates: what visor does beside the notes (STATUS.md)

    def upkeep_status(self):
        """STATUS.md's `## Downloads and updates`: what visor fetches, installs and updates beside the notes, going
        now, waiting, or failed; the standing jobs it set up on this server; and what it did lately. Said from what
        each part of visor already keeps (a model's note, a tool's state, visor's own version), so that this says
        nothing they do not."""
        now, waiting, failed, recent = [], [], [], []
        # The run lock: a standing job of visor's holding it, or one waiting for it (one started by hand is
        # said under `## Running`, as before).
        holder = self.lock_holder()
        if holder and visor_job(holder):
            now.append(f"- {lock_said(holder)[0].upper() + lock_said(holder)[1:]}: running now. Notes wait for it "
                       "to finish.")
        for command in self.lock_waiters():
            waiting.append(f"- {lock_said(command)[0].upper() + lock_said(command)[1:]}: waits for what runs now to "
                           "finish, and runs before the next note.")
        # Models: the one being fetched; the others as their notes say.
        fetching = self.fetching or {}
        failures = {key if isinstance(key, str) else key[0] for key in self.fetch_said}
        for name, (model, _, path) in sorted(getattr(self, "model_notes", {}).items()):
            if not model:
                continue
            line = _server_line(path)
            if fetching.get("name") == name:
                part = fetching.get("part")
                size = (os.path.getsize(part) if part and not fetching.get("ollama") and os.path.exists(part)
                        else None)
                what = fetching.get("what") or f"downloading `{fetching.get('file')}`"
                now.append(f"- Model {_link(path)}: {what}, since {fetching['started']}"
                           + (f", {tools.size_said(size)} so far" if size else "") + ".")
            elif line.startswith("waiting"):
                waiting.append(f"- Model {_link(path)}: {line}.")
            elif (name in failures and (model.get("fetch") or "").lower() in models.YES
                  and not line.startswith("yes")):
                failed.append(f"- Model {_link(path)}: {line}.")
        # Tools: the install going now; the others as their notes say.
        tool_state = self._tool_state()
        since = (datetime.datetime.now() - datetime.timedelta(days=RECENT_DAYS)).strftime("%Y-%m-%d %H:%M")
        for name, (tool, _, path) in sorted(getattr(self, "tool_notes", {}).items()):
            if not tool:
                continue
            kept = tool_state.get(name, {})
            if self.tool_job and self.tool_job["name"] == name:
                now.append(f"- Tool {_link(path)}: {self._tool_stage()}, since {self.tool_job['started']}.")
                continue
            found = self._tool_found(name, tool)[0]
            if found.startswith("waiting"):
                waiting.append(f"- Tool {_link(path)}: {found}.")
            asked, gone = self._asked(tool), kept.get("failed")
            if gone and asked and gone.get("asked") == asked:
                failed.append(f"- Tool {_link(path)}, {gone.get('at', '')}: {gone.get('said', '').rstrip('.')}."
                              + (" Runs keep the version before." if kept.get("installed") else ""))
            installed = kept.get("installed") or {}
            if installed.get("at") and installed["at"] >= since:
                recent.append((installed["at"], f"Tool {_link(path)}: installed `{installed['commit'][:7]}`, "
                                                f"{installed['subject']}."))
        # Visor's own code.
        behind = self.version.get("behind") or []
        if behind:
            waiting.append(f"- Visor's own code: {len(behind)} new commit{'s' if len(behind) != 1 else ''}, "
                           + ("taken at its next look for updates, between one job and the next."
                              if self.self_update else
                              f"kept until you tick `Update now` in {_link(server_note.NAME)} (auto-update is off)."))
        last = self.version.get("last") or ""
        if _minute(last) and _minute(last) >= since:
            recent.append((_minute(last), f"Visor's own code: {last[len(_minute(last)):].lstrip(', ')}"))
        standing = self.standing_said()
        lines = ["## Downloads and updates", "", UPKEEP_SAID, ""]
        for title, found in (("Now", now), ("Waiting", waiting), ("Did not work", failed),
                             ("Set up to run by itself", standing),
                             ("Recent", [f"- {when}: {said}" for when, said in sorted(recent, reverse=True)])):
            if found:
                lines += [f"**{title}**", ""] + found + [""]
        if len(lines) == 4:
            lines += ["Nothing is being fetched, installed or updated, and nothing waits to be.", ""]
        return lines

    def standing_said(self):
        """A line for each of visor's standing jobs (_standing_jobs): what it does, when it last ran and how that
        ended, and when it runs next. STATUS.md and VISOR.md's health both say them so."""
        return [f"- `{name}` ({what[:1].lower() + what[1:]}): "
                + (f"last ran {ran}, and {ended}" if ran else "not run yet") + (f"; next {next_}" if next_ else "")
                + "." for name, what, ran, ended, next_ in self._standing_jobs()]

    def _standing_jobs(self):
        """Visor's standing jobs on this server, each a systemd timer of its own (`systemd/*.timer` here, which
        install.sh sets up): [(its name, what it does, when it last ran, how that ended, when it runs next)].
        Asked of systemd at most every STANDING_EVERY seconds; none where systemd cannot be asked, or the timer
        is not set up."""
        kept = self.__dict__.get("_standing")
        if kept and 0 <= self.now() - kept[0] < STANDING_EVERY:
            return kept[1]
        found = []
        for timer in sorted(glob.glob(os.path.join(dispatcher.server.UNITS, "*.timer"))):
            name = os.path.basename(timer)[:-len(".timer")]
            shown = self._systemd_show(name)
            if shown:
                found.append((name,) + shown)
        self._standing = (self.now(), found)
        return found

    def _systemd_show(self, name):
        """What systemd says of one of visor's timers and the service it starts: (what it does, when it last
        ran, how that ended, when it runs next), the times as `YYYY-MM-DD HH:MM`. None when it is not set up
        here, or systemd cannot be asked."""
        def show(unit, properties):
            try:
                done = subprocess.run(["systemctl", "--user", "show", unit, "--property=" + ",".join(properties)],
                                      capture_output=True, text=True, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                return None
            if done.returncode != 0:
                return None
            return dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
        timer = show(f"{name}.timer", ["LoadState", "LastTriggerUSec", "NextElapseUSecRealtime"])
        service = show(f"{name}.service", ["Description", "Result", "ExecMainStatus", "ActiveState"])
        if not timer or not service or timer.get("LoadState") != "loaded":
            return None
        if service.get("ActiveState") in ("activating", "active", "reloading"):
            ended = "is running now"
        elif service.get("Result") == "success":
            ended = "it ended well"
        else:
            ended = (f"it FAILED ({service.get('Result') or 'no reason given'}, exit "
                     f"{service.get('ExecMainStatus') or '?'})")
        return (service.get("Description") or name, _minute(timer.get("LastTriggerUSec")), ended,
                _minute(timer.get("NextElapseUSecRealtime")))

    def write_status(self):
        path = os.path.join(self.tasks, "STATUS.md")
        running = []
        recent = []
        for filename in sorted(os.listdir(self.tasks_state)):
            if filename.endswith(".json"):
                with open(os.path.join(self.tasks_state, filename), encoding="utf-8") as f:
                    state = json.load(f)
                if state.get("running"):
                    r = state["running"]
                    doing = (r["doing"] if r.get("doing") else f"{r['round']} job" if r["round"] in MEDIA_ROUNDS else
                             f"a visit, with the {r['model']} model" if r["round"] == "board time" else
                             f"{r['round']} round on the {r['model']} model")
                    doing += f", {r['who']} speaking" if r.get("who") else ""
                    running.append(f"- {r.get('said') or _link(state['note'])}: {doing}, since {r['started']}"
                                   + (f" · live log: {_link(r['log'])}" if r.get("log") else ""))
                recent += [(run["finished"], state["note"], run) for run in state.get("runs", [])]
        recent.sort(key=lambda item: (item[0], item[1]), reverse=True)
        # The queue, in the order it runs, with why anything waits (work_queue); and each thing's place in
        # it, which the sections on repeating work give.
        queue = self.work_queue()
        places = {work["target"]: n for n, work in enumerate(queue, 1) if isinstance(work["target"], str)}
        queued = [f"{n}. {work['said']} · {work['class']}" + (f" · waits {work['why']}" if not work["ready"] else "")
                  for n, work in enumerate(queue, 1)]
        if not running and self.other_run_active():
            going = self.runs_going()
            running = ([f"A run visor did not start (by hand, or left from before visor last restarted): `{c[:400]}`. "
                        "Visor waits for it to finish." for c in going] or
                       ["A run started outside visor, by hand. Visor waits for it to finish."])
        elif not running and self.lock_holder():
            holder = self.lock_holder()
            job = visor_job(holder)
            running = [f"Visor's own `{job[0]}`: {job[1][:1].lower() + job[1][1:]} (`{holder}`). Visor waits for "
                       "it to finish, then takes what is waiting." if job else
                       f"A job started by hand, outside visor: `{holder}`. Visor waits for it to "
                       "finish, then takes what is waiting."]
        needs = []
        closed = self.unwritable()
        if closed:
            needs = ["## Needs you", "",
                     "Visor cannot write in " + ("these folders" if len(closed) > 1 else "this folder")
                     + ". Made or renamed by another account, a folder is closed to visor's group. "
                     + ("**Nothing can run until it is opened:** no note can be taken or handed back. "
                        if set(closed) & {self.folder(name) for name in ("inbox", "working", "output")} else "")
                     + "On the server, as the account that owns them:", "", "```",
                     "chmod g+w " + " ".join("'" + path + "'" for path in closed), "```", "",
                     "`chmod g+w` lets the folder's group, which visor is in, add and rename files there.", ""]
        flagged_ = self._flagged()
        if flagged_:
            needs += ([] if needs else ["## Needs you", ""]) + [
                "These could not run. Each says at its top what to fix; then move it back to `inbox/`.", ""] + [
                f"- {_link(p)} (in `{os.path.relpath(os.path.dirname(p), self.tasks)}/`)" for p in flagged_] + [""]
        games_, games_need = self._games_status(places)
        operas_, operas_need = self._operas_status()
        games_ += operas_
        if operas_need:
            needs += ([] if needs else ["## Needs you", ""]) + ["Opera games waiting for you:", ""] + operas_need + [""]
        stuck = []
        for _, story in self.games():
            try:
                with open(story, encoding="utf-8", errors="replace") as f:
                    if f.read(len(FLAG)) == FLAG:
                        stuck.append(story)
            except OSError:
                pass
        if stuck or games_need:
            needs += ([] if needs else ["## Needs you", ""])
            if stuck:
                needs += ["These games could not take a turn. Each says at its top what to fix; change the note, or "
                          "tick Go, to try again.", ""] + [f"- {_link(p)}" for p in stuck] + [""]
            if games_need:
                needs += ["Pictures or voices that did not come. Each embed stays in its note, empty: take it out "
                          "of the note, or draw another with More pictures and take out the empty one, and it goes "
                          "from this list.", ""] + games_need + [""]
        if self.paused:
            needs = [f"**Paused** in {_link(server_note.NAME)}: visor takes no new notes until it says no there.",
                     ""] + needs
        visits = []
        for name, how, character in self.board_goers():
            state = self._board_state(name)
            last = state.get("last")
            log = os.path.relpath(os.path.join(self.characters_folder, name, board.LOG), os.path.dirname(self.tasks))
            visits.append(f"- {name}: " + (f"last visit {last[:16]}" if last else "no visit yet")
                          + self._when_said(character.get("board time"), self._repeated(state), places.get(name))
                          + f" · [[{log[:-3]}|board log]]")
        upkeep = []
        def said_upkeep():
            upkeep.extend(self.upkeep_status())
        # A side matter: what goes wrong in it is logged, and STATUS.md is written without it.
        self._upkeep(said_upkeep)
        body = ["# Visor", ""] + needs + [
                "## Running", ""] + (running or ([] if self.holding_lock else ["Nothing."]))
        rest = [""] + upkeep + [
                "## Queue", "", QUEUE_ORDER, ""] + (queued or ["Nothing."]) + [""] + self._repeat_status(places) + (
                ["## Games", ""] + games_ + [""] if games_ else []) + (
                ["## Board time", ""] + visits + [""] if visits else []) + [
                "## Recent", ""] + ([f"- {when}: {_link(note)}, {run['round']} on {run['model']}, exit {run['exit']}"
                                     for when, note, run in recent[:8]] or ["Nothing yet."]) + [""]
        body[1:1] = ["", time.strftime(STAMP, time.localtime(self.now()))]
        with self.status_lock:
            old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
            # A tick made since it was last looked at is taken in here, not written over.
            ticked = self.holding_lock and not self.stop.why and TICKED.search(old or "")
            text = "\n".join(body + self._cancel_lines(ticked) + rest)
            # Rewritten when something changed, and at least every HEARTBEAT however little has, so that its
            # stamp tells the owner visor is still there; never only for the stamp, so sync is not kept busy.
            if old is None or STAMPED.sub("", old) != STAMPED.sub("", text) or self.status_stale(old):
                write_file(path, text)
        if ticked:
            self._cancel()

    def status_stale(self, old=None):
        """Whether STATUS.md's stamp (STAMP) is HEARTBEAT old or more, or it has none. old: its text, read if None."""
        if old is None:
            try:
                with open(os.path.join(self.tasks, "STATUS.md"), encoding="utf-8") as f:
                    old = f.read(400)
            except OSError:
                return False  # nothing to keep fresh; the main loop writes it
        found = STAMPED.search(old)
        if not found:
            return True
        try:
            written = time.mktime(time.strptime(f"{found.group(2)} {found.group(1)}", "%Y-%m-%d %H:%M"))
        except ValueError:
            return True
        return self.now() - written >= HEARTBEAT

    def _flagged(self):
        """The notes visor could not run, each with what to fix at its top."""
        found = []
        for folder in self.output_folders() + [self.folder(SCHEDULED), self.folder(IDLE)]:
            try:
                names = notefiles.names(folder)
            except FileNotFoundError:
                continue
            for name in names:
                try:
                    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                        if f.read(len(FLAG)) == FLAG:
                            found.append(os.path.join(folder, name))
                except OSError:
                    pass
        return found

    def _repeat_status(self, places):
        """STATUS.md's lines on the repeating notes: when each last ran, and when it runs next or its place
        in the queue; running now; or why it does not run. places: {what is in the queue: its place there}."""
        running = {os.path.basename(p) for p in os.listdir(self.folder("working"))} if self.repeat_run else set()
        lines = []
        for how in (SCHEDULED, IDLE):
            for path, ok, last, stuck in self.repeat_notes(how):
                line = self._repeat_said(path)
                if not ok:
                    said_how, _, problem = schedule.read(line)
                    said = (f"says `Repeat: {line}`: it moves to `{said_how}/` once you leave it alone" if said_how else
                            f"will not run: {problem}" if problem else
                            f"does not repeat: its `Repeat:` line says `{line}`, so it will not run")
                elif stuck:
                    said = "could not run: it says at its top what to fix, and waits until you change it"
                elif self._waiting_to_retry(path):
                    failures = self._repeat_runs().get(os.path.basename(path), {}).get("failures", 1)
                    said = (f"its last {'run' if failures == 1 else f'{failures} runs'} failed (see its reply); it "
                            f"runs again at {time.strftime('%H:%M', time.localtime(self._waiting_to_retry(path)))} "
                            "at the soonest, or as soon as you change it")
                else:
                    said = ((f"last ran {last[:16]}" if last else "never run yet")
                            + self._when_said(line, schedule.stamp(last), places.get(path)))
                lines.append(f"- {_link(path)}: {said}")
        for name in sorted(running):
            path = os.path.join(self.folder("working"), name)
            how = self._repeat_of(path)
            if how:
                lines.insert(0, f"- {_link(name)}: `{self._repeat_said(path)}`, running now"
                                + (", and stops as soon as anything arrives in `inbox/`" if how == IDLE else ""))
        return (["## Repeating", ""] + lines + [""]) if lines else []
