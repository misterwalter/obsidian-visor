# Stopping a run: visor-run.sh reads this in. Visor writes why in $OUT/stop and sends the run USR1 (rounds._run); by
# hand, `kill -USR1` to visor-run.sh does the same. The signal ends what the run is waiting on, the agent or a step
# that can take long, and the run then finishes as any other, with what there is. Before the agent has started, it is
# not started, nor any step that was still to come before it. Tests: tests/test_stopping.py.

STOPPED=""   # yes, once the run was told to stop
WAITING=""   # the process it waits on now

# A process and everything under it, whichever process group each is in (`timeout` makes one of its own).
tree_of() {
  local child
  echo "$1"
  for child in $(pgrep -P "$1"); do tree_of "$child"; done
}

told_to_stop() {
  [ -z "$STOPPED" ] || return 0
  STOPPED=yes
  if [ -s "$OUT/stop" ]; then cat "$OUT/stop"; else echo "it was told to by hand"; fi > "$OUT/stopped.txt"
  [ -z "$WAITING" ] || kill $(tree_of "$WAITING") 2>/dev/null
}
trap told_to_stop USR1

# Wait for a process, started in the background, that a stop may end: its exit status. $2: not empty when the run was
# stopped before the process was started, which is then left to end by itself.
wait_for() {
  local code
  WAITING="$1"
  # Told to stop between its start and here: the signal found nothing to end.
  [ -z "$STOPPED" ] || [ -n "${2:-}" ] || kill $(tree_of "$1") 2>/dev/null
  wait "$1"; code=$?
  # 138 is the signal, 128 + USR1, cutting the wait short; the process ends a moment after.
  while [ "$code" = 138 ]; do wait "$1"; code=$?; done
  WAITING=""
  return "$code"
}

# One step of a run: a command or a function. A stop ends it (143), and one that came before the agent started
# (AGENT_PID, in visor-run.sh) keeps it from being run at all. One that ended the agent leaves the steps after it to
# be done, as after any agent.
stoppable() {
  local already="$STOPPED"
  [ -z "$already" ] || [ -n "${AGENT_PID:-}" ] || return 143
  "$@" &
  wait_for "$!" "$already"
}
