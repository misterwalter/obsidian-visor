"""What stops the job running now, whatever the reason: Cancel Current Job in STATUS.md, its note taken out of
working/, an idle job giving way to the owner's work.

The main loop waits on a job until it ends, so one thread looks for a reason beside it while it runs (_job). When there
is one, the job's Stop ends, at once, what the job is waiting on: a model's answer (its connection closed, on which
Ollama drops the request, also while it loads the model or reads the prompt), a run (sent a signal, visor-run.sh) or a
tool (killed, media.stop). What is being stopped never has to ask whether it should be.

A cancelled job is handled as it is when it ends: a note goes where its kind goes, to output/ or back to scheduled/ or
idle/, with what the job had; repeating work waits for its next time, or at the end of the line; and what was still to
be made is not made. Only a benchmark is kept unfinished: it goes to the back of the queue, and goes on when its turn
comes again, unless the owner froze it (dispatcher/benchmark_runs.py).
"""

import contextlib
import os
import re
import threading

from dispatcher.notes import CANCELLED, GAVE_WAY, TAKEN_OUT

BUTTON = "Cancel Current Job"
TICKED = re.compile(r"^\s*[-*+]\s+\[[xX]\]\s+" + BUTTON, re.M)
LOOK = 2  # seconds between looks for a reason to stop, while a job runs


class Stop:
    """What a job is stopped by. why: the reason, once there is one; from then on the job stays stopped, and whatever
    it begins to wait on is ended as it begins. when: a function that finds the reason, or None."""

    def __init__(self):
        self.why = self.when = None
        self._ends, self._lock, self._stopped = [], threading.Lock(), threading.Event()

    def now(self, why):
        """Stop the job, from any thread."""
        with self._lock:
            if self.why:
                return
            self.why, ends = why, list(self._ends)
        self._stopped.set()
        for end in ends:
            end()

    def __call__(self):
        """Look for a reason to stop, and stop if there is one: why, or None."""
        why = None if self.why or not self.when else self.when()
        if why:
            self.now(why)
        return self.why

    @contextlib.contextmanager
    def ending(self, end):
        """While the job waits on something: end() ends it, called from another thread, even just after it is over."""
        with self._lock:
            self._ends.append(end)
            late = self.why
        try:
            if late:
                end()
            yield
        finally:
            with self._lock:
                self._ends.remove(end)

    def wait(self, seconds):
        """Rest that long, or until the job is stopped."""
        self._stopped.wait(seconds)


class Stopping:
    """Mixed into Dispatcher (dispatch.py): its methods share the Dispatcher's settings and state. self.stop is the
    Stop of the job running now."""

    @contextlib.contextmanager
    def _job(self):
        """While one of visor's jobs runs: a Stop of its own, and the thread that looks for a reason to use it."""
        self.stop, ended = Stop(), threading.Event()
        def watch():
            while not self.stop.why and not ended.wait(min(LOOK, self.watch_every)):
                self._upkeep(self._look_for_a_stop)
        watching = threading.Thread(target=watch, name="stopping", daemon=True)
        watching.start()
        try:
            yield
        finally:
            ended.set()
            watching.join()
            self.stop = Stop()

    def _look_for_a_stop(self):
        try:
            with open(os.path.join(self.tasks, "STATUS.md"), encoding="utf-8", errors="replace") as f:
                ticked = TICKED.search(f.read())
        except OSError:
            ticked = None  # no STATUS.md: there is no box to tick
        if ticked:
            self._cancel()
            self.write_status()  # it says so
        else:
            self.stop()

    def _cancel(self):
        self.log(f"{BUTTON}: ticked in STATUS.md; stopping what runs")
        self.stop.now(CANCELLED)

    def _cancel_lines(self, ticked):
        """STATUS.md's lines on it, under what is running: the box, or that it was ticked."""
        if not self.holding_lock:
            return []
        if ticked or self.stop.why == CANCELLED:
            return ["", "**Cancelling it**, as you asked."]
        return ["", f"- [ ] {BUTTON}", "", "Tick it, and the job stops as soon as visor sees it. It is then handled as "
                "if it had ended by itself, with what it has so far, and the queue goes on." + self._bench_cancel_said()]

    @contextlib.contextmanager
    def _stops_when(self, reason):
        """While something runs that has a reason of its own to stop: reason() says why, or None."""
        before, self.stop.when = self.stop.when, reason
        try:
            yield
        finally:
            self.stop.when = before

    # Reasons

    def _note_stops(self, path):
        """Why a note's job should stop: the note was taken out of working/, or it is idle and something arrived."""
        return (TAKEN_OUT if not os.path.exists(path) else
                GAVE_WAY if self.idle_run and self._inbox_waiting() else None)

    def _gives_way(self):
        """Why a job that gives way to the owner's own work should stop: some of it is ready to run."""
        return GAVE_WAY if self._owner_waiting() else None
