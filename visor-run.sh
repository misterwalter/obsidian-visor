#!/usr/bin/env bash
# One run: fresh clone -> branch -> baseline tests -> agent, inside the wall
# -> tests -> report.
#
#   visor-run.sh <repo> <task.md> <model> <harness> [options]
#
# <repo>        a local clone of the project to work on; each run copies it afresh
#               (with --folder, a plain folder instead, such as one synced as notes).
#               `-` for no project, with --agent: the run works in an empty folder of its
#               own, deleted when it ends, and hands over what it made with `show`
# <harness>     the agent loop to use: pi (see harness/)
# --prepared DIR  with `-` and --agent: the folder starts as a copy of DIR (a project made ready for the errand),
#               and is kept, as $RESULTS/<run>/workspace with its changes.diff, when the round ends, to be
#               looked at or graded: a benchmark's step, whose next step starts from what this one left
# --character DIR  an agent's round done by a character, as themselves: DIR holds you.md (who they are and the
#               front page of their memory, for the instructions), name, and self/, the copy of their memory,
#               bench and journal this run may know (memory.py), which the wall shows at /run/self. The
#               dispatcher puts back what the run changed there
# --keep DIR    with `-` and --agent: the folder starts as a copy of DIR (empty if there is none) and goes back to
#               DIR when the round ends, for the errand's next run (`- [x] Persistent Workspace`)
# --opera DIR   in place of --agent: a character's turn in a game of Opera (opera.py), with `-`, --keep (their folder
#               for the game) and --character. DIR is the turn as the dispatcher made it: turn.json (none for the
#               game's last turn, when they look back on it), rules.md for the instructions, and what the wall shows
#               at /run/opera to read (guides/, map.md, game/). The task file is what they are told this turn. Their
#               commands go to the opera door (doors/opera-door.py), told the game's GAME_JSON and its engine's Python
#               by VISOR_OPERA_GAME and VISOR_OPERA_PYTHON; `confirm` or `end-turn` ends the run
# --plan-only   the agent may read but not edit; its plan and questions are the output
# --analysis    the agent may read but not edit; its answer to the task is the output
# --write       write prose into a folder project; what it writes comes back as drafts
# --agent       an errand: the agent does what the task asks, and its answer is the output.
#               On a project, what it changes is kept as a build's is (a branch, pushed),
#               or on a folder as drafts; the project's tests, if it has them, are run
# --folder      <repo> is a plain folder, not a repository. Visor keeps the folder's
#               history itself (folders.py); a run never writes to the folder except
#               to add drafts when it finishes, and never overwrites a file there
# --canon       with --folder: the run is shown the folder's canon/ alone, the files the
#               owner has settled on, and nothing else in the folder
# --notes FILE  the owner's replies from an earlier round, appended to the prompt
# --continue RUN  start from the branch an earlier run left, instead of from main
# --branch NAME  the branch the work goes on: one the project already has, to put more
#               commits on it, or a new name, made from main. Never main itself.
#               Without it the run makes a branch of its own, visor/<run>
# --fork RUN    carry on the conversation of RUN, an earlier part of this round that
#               was paused, instead of starting a new one (harnesses that can)
# --carry FILE  carry on the conversation in FILE, a plain file the dispatcher keeps (a player's in a game of
#               Opera), instead of starting a new one; the dispatcher moves this run's back over it after
# --after RUN   this is a later part of a round, and RUN the part before it, which was paused or sent back: what it left
#               in /tmp, what it tried to show and what is still to be shown are carried on
# --must-show PATTERNS  files the owner asked to be shown, as a note's `Must show: *.png, report.md` (showing.py): the
#               agent cannot `finish` before it has shown one for each, and when it ends without them it is sent back,
#               in the same conversation and folder, up to VISOR_SHOW_TRIES times (5)
# --live-log FILE  append a readable account of the run to FILE as it goes (livelog.py)
# --thinking LEVEL  ask the model to think first, at one of the levels its note in models/ lists (pi only)
# --chat        a chat turn: <repo> is the character's folder (its memory and anything
#               the owner put there), the task file is what has been said that the
#               character has not heard, and the answer is its next turn. No clone, no
#               branch, no tests.
# --narrator    with --chat: one model plays every character present. <repo> is a folder
#               holding each character's folder, and the answer is a script of their turns
# --persona FILE  who the character is, or whom the narrator plays, for the system prompt
# --setting DIR  with --chat: the canon of the world the conversation is set in, copied
#               into the workspace as setting/ for the model to read. Nothing written
#               there is kept
# --draw FILE   who may draw, where their pictures go and how (the media door's cast file)
# --chan read|all  the agent may read 2^32.channel, the forum for agents, or read and post
#               on it, through the chan door (doors/chan-door.py), which leads only
#               there, through the VPN tunnel
# --self-directed  a build on the agent's own project: its standing instructions frame no task of the
#               owner's (prompts/self.md, prompts/self-session.md); the practical ones are the same
# --chan-as NAME  the name, and the handle, the agent's forum posts go under: a character's, or a note's own
# --web         the agent may use the internet, through the net door (doors/net-door.py), which
#               leads into the VPN tunnel, or directly where the dispatcher says there is no VPN
#               and the owner allowed that (VISOR_NET_ROUTE). Without it, or --lan or --loopback,
#               there is no network
# --safe-search off|moderate|strict  the level of DuckDuckGo's safe search the agent is told to
#               search with, when it has the web (default moderate)
# --lan HOSTS   the agent may reach the local network through the net door, directly: yes for
#               all of it, or a list of names, addresses and networks, each with a port if only that
# --loopback PORTS  the agent may reach this machine's services through the net door, as
#               host.internal: yes for any port, or a list; never the model server's or the tunnel's
# --reading DIR  what the owner lets this run read besides the project: a copy the dispatcher
#               made (sources.py), one folder per source and .sources.json saying what each is.
#               The wall shows it at /run/reading, read-only; `browse` reads it by date
# --tool NAME=DIR  a tool the owner installed (tools.py), at DIR: shown read-only in the wall at
#               /opt/tools/NAME, its commands on the PATH, its flatpak apps through the app door
#               (doors/app-door.py), its guide in the instructions; what the agent saves that its check
#               covers is checked as it works (model-door.py), and what it made, after the round. Repeatable
# --tests CMD   how to run the project's tests. Without it, a tool the run was given that has tests of its
#               own runs them (a tool note's `## Tests`), as a Godot tool runs a project's GUT suite.
#               `--tests none`: the project has none; a build is made, and nothing checks it
set -u
# What a run leaves in the notes (drafts, pictures) is the owner's group's to change too: the
# owner edits the notes from another account. The dispatcher starts runs so; this is for runs by hand.
umask 002

REPO_SRC="${1:?repo required}"; [ "$REPO_SRC" = - ] || REPO_SRC="$(realpath "$REPO_SRC")"
SCRATCH=no; [ "$REPO_SRC" = - ] && SCRATCH=yes
TASK="$(realpath "${2:?task file required}")"
MODEL="${3:?model required}"; HARNESS="${4:?harness required: pi}"; shift 4
ROUND="build"; NOTES=""; CONTINUE=""; BRANCH=""; FORK=""; CARRY=""; TESTS=""; LIVE_LOG=""; FOLDER=no; CANON=no; SETTING=""; THINKING=""; WEB=no; SAFE_SEARCH=moderate; LAN=""; LOOPBACK=""; CHAN=""; CHAN_AS=""; PERSONA=""; DRAW=""; NARRATOR=no; READING=""; SELF=no; PREPARED=""; KEEP=""; CHARACTER=""; OPERA=""; PART_AFTER=""; MUST_SHOW=""; TOOLS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --plan-only) ROUND="plan" ;;
    --analysis) ROUND="analysis" ;;
    --write) ROUND="write" ;;
    --agent) ROUND="agent" ;;
    --folder) FOLDER=yes ;;
    --canon) CANON=yes ;;
    --setting) SETTING="$(realpath "$2")"; shift ;;
    --notes) NOTES="$(realpath "$2")"; shift ;;
    --continue) CONTINUE="$2"; shift ;;
    --branch) BRANCH="$2"; shift ;;
    --fork) FORK="$2"; shift ;;
    --carry) CARRY="$2"; shift ;;
    --after) PART_AFTER="$2"; shift ;;
    --must-show) MUST_SHOW="$2"; shift ;;
    --live-log) LIVE_LOG="$2"; shift ;;
    --thinking) THINKING="$2"; shift ;;
    --web) WEB=yes ;;
    --safe-search) SAFE_SEARCH="$2"; shift ;;
    --lan) LAN="$2"; shift ;;
    --loopback) LOOPBACK="$2"; shift ;;
    --self-directed) SELF=yes ;;
    --reading) READING="$(realpath "$2")"; shift ;;
    --prepared) PREPARED="$(realpath "$2")"; shift ;;
    --keep) KEEP="$(realpath -m "$2")"; shift ;;
    --character) CHARACTER="$(realpath "$2")"; shift ;;
    --opera) ROUND="opera"; OPERA="$(realpath "$2")"; shift ;;
    --chan) CHAN="$2"; shift ;;
    --chan-as) CHAN_AS="$2"; shift ;;
    --chat) ROUND="chat" ;;
    --narrator) NARRATOR=yes ;;
    --persona) PERSONA="$(realpath "$2")"; shift ;;
    --draw) DRAW="$2"; shift ;;
    --tests) TESTS="$2"; shift ;;
    --tool) TOOLS+=("$2"); shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

HERE="$(dirname "$(realpath "$0")")"
[ -f "$HERE/harness/$HARNESS.sh" ] || { echo "unknown harness: $HARNESS" >&2; exit 2; }
export PATH="$HERE/bin:$HOME/.npm-global/bin:$PATH"
# pi: no version check, no usage report, no catalogue refresh. None could leave
# the wall anyway; this saves it trying.
export PI_OFFLINE=1 PI_TELEMETRY=0 PI_SKIP_VERSION_CHECK=1
NAME="$(basename "$TASK" .md)"
# Where runs work and leave their evidence: visor's settings (`work`, `results`), handed
# over by the dispatcher; these are the defaults.
WORKS="${VISOR_WORK:-/srv/code/work}"
RESULTS="${VISOR_RESULTS:-/srv/code/results}"
export VISOR_WORK="$WORKS"
# The run's name, also its branch's and part of its sockets' paths (runs.py): the note, the
# model as Ollama names it (qwen3:8b) made safe for all three, the harness and the minute,
# numbered if a run in the same minute has it already. Its results folder is made with it.
RUN="$(python3 "$HERE/runs.py" name "$NAME" "$MODEL" "$HARNESS" "$WORKS" "$RESULTS")" \
  || { echo "could not make the run's folder in $RESULTS" >&2; exit 1; }
WORK="$WORKS/$RUN"
OUT="$RESULTS/$RUN"
# The run's sockets go in a folder only this account can enter: the login session's own
# runtime folder, or with none (no systemd user session), a folder of this account's under /tmp.
RUNTIME="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
if [ ! -d "$RUNTIME" ] || [ ! -w "$RUNTIME" ]; then
  RUNTIME="/tmp/visor-$(id -u)"
  mkdir -p -m 700 "$RUNTIME" 2>/dev/null || true
  # /tmp is everyone's: the folder is used only if it is no link, this account's, and closed to others.
  if [ -L "$RUNTIME" ] || [ ! -O "$RUNTIME" ] || [ "$(stat -c %a "$RUNTIME")" != 700 ]; then
    echo "no private folder for the run's sockets: $RUNTIME is not this account's alone" >&2; exit 1
  fi
fi
WALL="$RUNTIME/visor-$RUN"
CALLS="$OUT/model-calls.jsonl"
# The model server, as visor.conf has it (`ollama`); the ollama program is pointed at it too.
MODEL_SERVER="${VISOR_OLLAMA:-127.0.0.1:11434}"
export OLLAMA_HOST="$MODEL_SERVER"
# The ollama program, of the same Ollama as the server: visor's own (own_ollama.py) when it uses that.
OLLAMA="${VISOR_OLLAMA_COMMAND:-ollama}"
# The VPN tunnel's proxy on this machine (examples/wireproxy.conf).
VPN_PROXY="${VISOR_VPN_PROXY:-127.0.0.1:25344}"
# The way to the internet, as the dispatcher found it: tunnel, direct (no VPN installed, and the
# owner allowed going without one in VISOR.md), or none.
NET_ROUTE="${VISOR_NET_ROUTE:-tunnel}"
case "$NET_ROUTE" in tunnel|direct|none) ;; *) echo "VISOR_NET_ROUTE is tunnel, direct or none, not $NET_ROUTE" >&2; exit 2 ;; esac
# What the run may reach through the net door, as the wall's check is told it: web, lan, loopback, or none.
NET_GIVEN="$( { [ "$WEB" = yes ] && echo web; [ -n "$LAN" ] && echo lan; [ -n "$LOOPBACK" ] && echo loopback; } | paste -sd, -)"
NET_GIVEN="${NET_GIVEN:-none}"
# DuckDuckGo's safe search, as the run's instructions give its search address (board.SAFE_SEARCH).
case "$SAFE_SEARCH" in off) SAFE_KP=-2 ;; moderate) SAFE_KP=-1 ;; strict) SAFE_KP=1 ;;
  *) echo "--safe-search takes off, moderate or strict, not $SAFE_SEARCH" >&2; exit 2 ;; esac
CHAN_HOST="${VISOR_CHAN_HOST:-}"
CHAN_TRIPCODES="${VISOR_CHAN_TRIPCODES:-$HOME/.config/visor/chan-tripcodes}"
CHAN_REDACT="${VISOR_CHAN_REDACT:-$HOME/.config/visor/chan-redact}"
# The forum's house secret, set in VISOR.md: the chan door sends it, and it never enters the wall.
CHAN_HOUSE="${VISOR_CHAN_HOUSE:-$HOME/.config/visor/chan-house}"
case "$CHAN" in ""|read|all) ;; *) echo "--chan takes read or all, not $CHAN" >&2; exit 2 ;; esac
if [ -n "$CHAN" ] && [ -z "$CHAN_HOST" ]; then
  echo "a run given the board needs the forum's address in VISOR_CHAN_HOST, which visor gives it (board.FORUM)" >&2
  exit 2
fi
mkdir -p "$OUT/harness-log" "$WORKS"

say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$OUT/run.log"; }

# From here on the run takes visor's signal to stop. Visor sends it once it has read the run's name, below.
. "$HERE/stoppable.sh"
say "run $RUN  ($ROUND round)"
if [ -n "$BRANCH" ] && { [ "$FOLDER" = yes ] || [ "$ROUND" = chat ]; }; then
  say "a branch can be named for a repository only (--branch): a folder and a chat have none"; exit 2
fi
if [ "$SCRATCH" = yes ] && { { [ "$ROUND" != agent ] && [ "$ROUND" != opera ]; } || [ "$FOLDER" = yes ] || [ -n "$BRANCH" ] || [ -n "$TESTS" ]; }; then
  say "no project (- for <repo>) is for an errand (--agent) or an Opera turn (--opera) alone, in a folder of its own: no --folder, --branch or --tests"; exit 2
fi
if [ "$ROUND" = opera ] && { [ "$SCRATCH" != yes ] || [ -z "$KEEP" ] || [ -z "$CHARACTER" ] || [ ! -f "$OPERA/rules.md" ]; }; then
  say "--opera is a character's turn (--character), with no project (-) and their folder for the game (--keep), and names a folder holding rules.md"; exit 2
fi
if [ "$SCRATCH" = yes ] && [ -n "$CONTINUE" ] && [[ ! "$CONTINUE" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*$ ]]; then
  say "--continue names an earlier run, not a path: $CONTINUE"; exit 2
fi
if [ -n "$PREPARED" ] && { [ "$SCRATCH" != yes ] || [ -n "$CONTINUE" ] || [ ! -d "$PREPARED" ]; }; then
  say "--prepared is for an errand with no project (- and --agent), starting from a folder that is there, and not from an earlier part (--continue)"; exit 2
fi
if [ -n "$KEEP" ] && { [ "$SCRATCH" != yes ] || [ -n "$PREPARED" ]; }; then
  say "--keep is for an errand with no project (- and --agent), whose folder is kept for its next run; not with --prepared"; exit 2
fi
if [ -n "$CHARACTER" ]; then
  { [ "$ROUND" != chat ] && [ -d "$CHARACTER/self" ] && [ -f "$CHARACTER/you.md" ] && [ -s "$CHARACTER/name" ]; } \
    || { say "--character is for an agent's round, and names a folder holding self/, you.md and name"; exit 2; }
  CHAR_NAME="$(head -n 1 "$CHARACTER/name")"
  export VISOR_SELF_DIR="$CHARACTER/self"
fi
# A turn of Opera: what it reads of the game, which the wall shows at /run/opera, read-only.
[ "$ROUND" = opera ] && export VISOR_OPERA_DIR="$OPERA"
if [ "$SELF" = yes ] && [ "$ROUND" != build ]; then
  say "--self-directed is for a build round, on the agent's own project"; exit 2
fi
if [ "$ROUND" = write ] && [ "$FOLDER" != yes ]; then
  say "a write round is for a folder project (--folder); a repository takes a build round"; exit 2
fi
if [ "$ROUND" = build ] && [ "$FOLDER" = yes ]; then
  say "a folder project takes a write round (--write), not a build"; exit 2
fi
if [ "$CANON" = yes ] && { [ "$FOLDER" != yes ] || [ ! -d "$REPO_SRC/canon" ]; }; then
  say "--canon is for a folder project with a canon/ folder"; exit 2
fi
if [ -n "$SETTING" ] && { [ "$ROUND" != chat ] || [ ! -d "$SETTING" ]; }; then
  say "--setting is for a chat (--chat), and names a folder"; exit 2
fi
if [ ${#TOOLS[@]} -gt 0 ] && [ "$ROUND" = chat ]; then
  say "--tool is for an agent's round, not a chat"; exit 2
fi
if [ -n "$MUST_SHOW" ] && { [ "$ROUND" = chat ] || [ "$ROUND" = opera ]; }; then
  say "--must-show is for an agent's round, not a chat or a turn of Opera"; exit 2
fi
# The part of this round before this one, when there was one: where its results are.
EARLIER=""
if [ -n "$PART_AFTER" ]; then
  [[ "$PART_AFTER" =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*$ ]] || { say "--after names an earlier run, not a path: $PART_AFTER"; exit 2; }
  if [ -d "$RESULTS/$PART_AFTER" ]; then EARLIER="$RESULTS/$PART_AFTER"
  else say "WARNING: the results of $PART_AFTER, the part before this one, are gone"; fi
fi
TOOL_NAMES=""
[ ${#TOOLS[@]} -gt 0 ] && TOOL_NAMES="$(printf '%s\n' "${TOOLS[@]}" | cut -d= -f1 | paste -sd, - | sed 's/,/, /g')"
if [ -n "$READING" ]; then
  [ -f "$READING/.sources.json" ] || { say "--reading names a folder with no .sources.json: $READING"; exit 2; }
  READ_NAMES="$(jq -r 'keys_unsorted | join(", ")' "$READING/.sources.json")"
  # The wall shows it read-only (wall.sh); the check below proves it.
  export VISOR_READING_DIR="$READING"
fi
# Rounds that change files: their work is committed, and for a folder delivered as drafts.
case "$ROUND" in build|write|agent|chat|opera) WRITES=yes ;; *) WRITES=no ;; esac
if [ "$ROUND" = chat ]; then
  [ -n "$PERSONA" ] && [ -f "$PERSONA" ] || { echo "a chat turn needs --persona FILE" >&2; exit 2; }
  [ -z "$DRAW" ] || [ -n "${VISOR_CONFIG:-}" ] || VISOR_CONFIG="$HOME/.config/visor/visor.conf"
fi

# The live log, for the owner to read while the run goes: a heading now, the
# agent's work as it happens, the outcome at the end.
live_note() { [ -z "$LIVE_LOG" ] || python3 "$HERE/livelog.py" note "$LIVE_LOG" "$1"; }
if [ -n "$LIVE_LOG" ]; then
  mkdir -p "$(dirname "$LIVE_LOG")" && touch "$LIVE_LOG" \
    || { say "cannot write the live log $LIVE_LOG"; exit 1; }
  live_note "
## $(date '+%Y-%m-%d %H:%M') · $ROUND round$([ "$SELF" = yes ] && echo ", self-directed")${CHARACTER:+ · as $CHAR_NAME} · $MODEL${THINKING:+ · thinking $THINKING}$([ "$WEB" = yes ] && echo " · web")${LAN:+ · LAN: $LAN}${LOOPBACK:+ · loopback: $LOOPBACK}${CHAN:+ · board: $CHAN}${READING:+ · browse: $READ_NAMES}${TOOL_NAMES:+ · tools: $TOOL_NAMES}

\`$RUN\`${FORK:+ · carries on the conversation of \`$FORK\`}${CONTINUE:+ · builds on \`$CONTINUE\`}
"
fi

# shellcheck source=/dev/null
. "$HERE/harness/$HARNESS.sh"

if [ -n "$THINKING" ] && [ "${HARNESS_THINKS:-no}" != yes ]; then
  say "$HARNESS cannot ask the model to think (--thinking)"; exit 2
fi

FORK_SESSION=""
if [ -n "$FORK" ]; then
  [ "${HARNESS_FORKS:-no}" = yes ] || { say "$HARNESS cannot carry on an earlier conversation (--fork)"; exit 2; }
  # The earlier part's conversation, copied to where the wall lets the harness read it.
  # A subfolder, so that this run's own conversation stays the only one at the top.
  earlier="$(python3 "$HERE/runs.py" conversation "$RESULTS" "$FORK")" \
    || { say "expected one conversation, a plain file, in $RESULTS/$FORK/harness-log"; exit 1; }
  mkdir -p "$OUT/harness-log/earlier"
  FORK_SESSION="$OUT/harness-log/earlier/$(basename "$earlier")"
  cp "$earlier" "$FORK_SESSION"
  say "carrying on the conversation of $FORK"
elif [ -n "$CARRY" ]; then
  [ "${HARNESS_FORKS:-no}" = yes ] || { say "$HARNESS cannot carry on an earlier conversation (--carry)"; exit 2; }
  # A link would be followed to whatever visor's account can read: only a plain file is a conversation.
  { [ -f "$CARRY" ] && [ ! -L "$CARRY" ]; } || { say "expected a conversation, a plain file, at $CARRY"; exit 1; }
  mkdir -p "$OUT/harness-log/earlier"
  FORK_SESSION="$OUT/harness-log/earlier/$(basename "$CARRY")"
  cp "$CARRY" "$FORK_SESSION"
  say "carrying on the conversation in $CARRY"
fi

for tool in bwrap socat python3 jq flock git "$HARNESS"; do
  command -v "$tool" > /dev/null || { say "missing program: $tool"; exit 1; }
done
# A run given the web gets a third door, which leads into the VPN tunnel. The tunnel must be
# there first: an agent told it has the web is not started without it, nor without any way out.
if [ "$WEB" = yes ] || [ -n "$CHAN" ]; then
  if [ "$NET_ROUTE" = none ]; then
    say "there is no VPN on this server, and VISOR.md does not allow web traffic without one, and this run was given the web -- not started"
    exit 1
  fi
  if [ "$NET_ROUTE" = tunnel ] && ! timeout 5 bash -c "echo > /dev/tcp/${VPN_PROXY%:*}/${VPN_PROXY##*:}" 2>/dev/null; then
    say "the VPN tunnel is not running at $VPN_PROXY, and this run was given the web -- not started (systemctl --user status visor-vpn)"
    exit 1
  fi
fi
# The doors are handed these paths, and a socket's path can hold nothing unusual.
for path in "$WORK" "$WALL"; do
  [[ "$path" =~ ^[A-Za-z0-9_./-]+$ ]] \
    || { say "only letters, digits, dot, dash and underscore may appear in: $path"; exit 1; }
done
# The system allows a socket's path 107 characters, and the doors' names take 11.
[ "${#WALL}" -le 90 ] || { say "the task name is too long for a socket path: $WALL"; exit 1; }

if [ "$ROUND" = chat ]; then
  # A character's folder is its working copy: memory.md and whatever the owner left
  # there. The wall needs a .git to make read-only; an empty one serves.
  mkdir -p "$WORK" && cp -a "$REPO_SRC/." "$WORK/" 2>/dev/null
  # The world it is set in, for reading: never copied back.
  if [ -n "$SETTING" ]; then
    rm -rf "$WORK/setting" && mkdir -p "$WORK/setting" && cp -a "$SETTING/." "$WORK/setting/"
  fi
  [ -d "$WORK/.git" ] || git -C "$WORK" init --quiet
  CLONE_FROM=""
elif [ "$SCRATCH" = yes ]; then
  # No project: a folder of the errand's own, empty, or as the part of the round before this one left it
  # (--continue), moved here. It is deleted when the round ends, unless it is kept (--keep): then it starts as
  # the errand's last round left it, and goes back there. An empty .git, for the wall, as a chat's.
  if [ -n "$CONTINUE" ] && [ -d "$WORKS/$CONTINUE" ]; then
    mv "$WORKS/$CONTINUE" "$WORK" || { say "could not move the folder of $CONTINUE to $WORK"; exit 1; }
    say "carrying on in the folder $CONTINUE left"
  elif [ -n "$PREPARED" ]; then
    # A project made ready, as it is: its own history is not the agent's to see. The baseline is committed, so
    # that what the round changed can be told at the end.
    mkdir -p "$WORK" && cp -a "$PREPARED/." "$WORK/" && rm -rf "$WORK/.git"
    git -C "$WORK" init --quiet
    git -C "$WORK" add -A
    git -C "$WORK" -c user.name=visor -c user.email=visor@localhost commit --quiet --allow-empty -m "prepared" 
    say "starting in a copy of the prepared folder $(basename "$PREPARED")"
  elif [ -n "$KEEP" ]; then
    # A copy, so that a round that breaks off leaves the kept folder as it was. The baseline is committed, so
    # that what the round changed can be told at the end.
    [ -z "$CONTINUE" ] || say "WARNING: the folder of $CONTINUE is gone; starting from the kept one"
    mkdir -p "$WORK" && { [ ! -d "$KEEP" ] || cp -a "$KEEP/." "$WORK/"; } && rm -rf "$WORK/.git"
    git -C "$WORK" init --quiet
    git -C "$WORK" add -A
    git -C "$WORK" -c user.name=visor -c user.email=visor@localhost commit --quiet --allow-empty -m "kept"
    say "starting in the kept folder $KEEP ($(find "$WORK" -mindepth 1 -not -path "$WORK/.git*" | wc -l) entries)"
  else
    [ -z "$CONTINUE" ] || say "WARNING: the folder of $CONTINUE is gone; starting from an empty one"
    mkdir -p "$WORK"
  fi
  [ -d "$WORK/.git" ] || git -C "$WORK" init --quiet
  CLONE_FROM=""
elif [ "$FOLDER" = yes ]; then
  # Visor's own history of the folder, brought up to date first: the run clones that,
  # so it starts from the folder exactly as the owner left it.
  HISTORY="$(python3 "$HERE/folders.py" snapshot "$REPO_SRC" $([ "$CANON" = yes ] && echo --canon) 2> "$OUT/folder.log")" \
    || { say "could not record the folder $REPO_SRC: $(tail -n 3 "$OUT/folder.log" | paste -sd' ' -)"; exit 1; }
  CLONE_FROM="$HISTORY"
else
  stoppable git -C "$REPO_SRC" pull --quiet --ff-only origin main || say "WARNING: could not update $REPO_SRC"
  CLONE_FROM="$REPO_SRC"
fi
if [ -n "$CLONE_FROM" ]; then
  # No reflog in the workspace: its history is the record, and the workspace goes with the run's logs.
  git clone --quiet -c core.logAllRefUpdates=false "$CLONE_FROM" "$WORK" || { say "clone failed"; exit 1; }
fi
cd "$WORK" || exit 1
TARGET=""
if [ "$ROUND" = chat ] || [ "$SCRATCH" = yes ]; then
  :  # no branch: a chat's work is its reply and its memory file, and an errand's with no project its answer
else
  # The branch this run works on: the one its note named, or one of its own. The
  # same step locks the workspace against a push to any other (take_branch.sh).
  taken="$("$HERE/take_branch.sh" "$REPO_SRC" "$WORK" "$RUN" ${BRANCH:+--branch "$BRANCH"} \
            ${CONTINUE:+--continue "$CONTINUE"} 2>&1)" || { say "$taken"; exit 1; }
  say "$taken"
  TARGET="$(git branch --show-current)"
fi
# Where this run's own work begins, for the checks on it afterwards.
START="$(git rev-parse --verify --quiet HEAD || echo none)"
# Where the round began, and when, which for a later part is where and when its first did: what is new since is the
# round's own (autoshow.py).
mkdir -p "$OUT/round"
if [ -n "$EARLIER" ] && [ -f "$EARLIER/round/base" ]; then cp -p "$EARLIER/round/base" "$EARLIER/round/started" "$OUT/round/"
else echo "$START" > "$OUT/round/base"; touch "$OUT/round/started"; fi

if [ "$WRITES" = yes ]; then ACCESS="rw"; else ACCESS="ro"; fi

# The tools the owner gave this run: what each needs, worked out from what its note said (tools.py prepare) into
# $OUT/tools: the folders the wall shows, the PATH, the app door's apps, folders and screens, the checks, the steps
# before the agent and the tests, the rules for a project with none, a copy of the task, what the agent is told.
TOOL_TESTS=""; TOOL_PREPARE=""
if [ ${#TOOLS[@]} -gt 0 ]; then
  python3 "$HERE/tools.py" prepare "$OUT/tools" "$WORK" "$ACCESS" --task "$TASK" "${TOOLS[@]}" 2> "$OUT/tools.log" \
    || { say "the tools could not be made ready: $(paste -sd' ' "$OUT/tools.log")"; exit 1; }
  export VISOR_TOOL_BINDS="$OUT/tools/binds" VISOR_TOOL_PATH="$(cat "$OUT/tools/path")"
  [ "$(jq length "$OUT/tools/tests.json")" -gt 0 ] && TOOL_TESTS=yes
  [ "$(jq length "$OUT/tools/prepare.json")" -gt 0 ] && TOOL_PREPARE=yes
fi

# The project's own rules for contributors, whichever name it keeps them under.
RULES=""
for f in AGENTS.md CLAUDE.md; do
  [ -f "$f" ] && { RULES="$WORK/$f"; break; }
done
# A project with none gets its tools' own rules, when a tool has some (a tool note's `## Rules`): shown to the
# agent and never written into the project; its own AGENTS.md always takes their place.
[ -z "$RULES" ] && [ -f "$OUT/tools/rules.md" ] && [ "$ROUND" != chat ] && RULES="$OUT/tools/rules.md"
[ -n "$RULES" ] || [ "$FOLDER" = yes ] || [ "$ROUND" = chat ] || [ "$SCRATCH" = yes ] \
  || say "WARNING: no AGENTS.md or CLAUDE.md -- the agent gets no project rules"

# What kind of project: a repository runs the test command it was given, inside the wall, or its tools' own
# tests; a chat, a scratch folder or a folder of notes has none.
if [ "$ROUND" = chat ]; then
  KIND="chat"
  ENGINE="a conversation"
elif [ "$SCRATCH" = yes ]; then
  KIND="scratch"
  ENGINE="a folder of its own"
elif [ "$FOLDER" = yes ]; then
  KIND="folder"
  ENGINE="a folder of notes"
else
  KIND="plain"
  ENGINE="$(python3 --version 2>&1)"
  if [ -z "$TESTS" ] && [ "$ROUND" = build ] && [ -z "$TOOL_TESTS" ]; then
    say "a build round needs --tests CMD, or a tool with tests of its own"; exit 1
  fi
fi
# Rounds that measure the project's tests, before the agent and after: a build always (`--tests none` says the
# project has none), and an errand on a repository that has them. The others change no code, or have none.
TESTED=no
[ "$ROUND" = build ] && TESTED=yes
[ "$ROUND" = agent ] && [ "$KIND" = plain ] && { { [ -n "$TESTS" ] && [ "$TESTS" != none ]; } \
                                               || { [ -z "$TESTS" ] && [ -n "$TOOL_TESTS" ]; }; } \
  && TESTED=yes


# visor's own commands this run has (inside/): said in its instructions (bin/commands-said), and set up below.
# A chat talks in its own way, and a turn of Opera hands nothing over but its moves.
TALKS=no; [ "$ROUND" != chat ] && [ "$ROUND" != opera ] && TALKS=yes
SHOWS=no; [ "$ROUND" != opera ] && SHOWS=yes
# The files the owner asked to be shown (`Must show:`), less what the parts before this one have shown (showing.py).
MUST_TRY=0; MUST_SAID=""
if [ -n "$MUST_SHOW" ]; then
  python3 "$HERE/showing.py" asked "$OUT/must-show" "$WORK" "$EARLIER" "$MUST_SHOW" 2> "$OUT/must-show.log" \
    || { say "could not work out what must be shown: $(tail -n 2 "$OUT/must-show.log" | paste -sd' ' -)"; exit 1; }
  [ -s "$OUT/must-show/tries" ] && MUST_TRY="$(cat "$OUT/must-show/tries")"
  MUST_SAID="$(sed 's/.*/`&`/' "$OUT/must-show/patterns" | paste -sd, - | sed 's/,/, /g')"
fi
COMMANDS=()
[ "$SHOWS" = yes ] && COMMANDS+=(show)
[ "$TALKS" = yes ] && COMMANDS+=(tell finish)
[ -n "$READING" ] && COMMANDS+=(browse)
[ -n "$CHAN" ] && COMMANDS+=(chan)
[ -n "$DRAW" ] && COMMANDS+=(image)
# A character keeps their memory with a command, a line at a time; an agent's round keeps a journal too, which a
# turn of Opera does not: the game is its record.
[ -n "$CHARACTER" ] && [ "$ROUND" != opera ] && COMMANDS+=(remember search journal)
if [ "$ROUND" = opera ]; then
  # Their moves in the game, through the opera door; the game's last turn, looking back on it, has none.
  [ -f "$OPERA/turn.json" ] && COMMANDS+=($([ "$(jq -r '.press' "$OPERA/turn.json")" = gunboat ] || echo message) check confirm end-turn where near path situation)
  COMMANDS+=(remember search)
fi
[ "$ROUND" = chat ] && COMMANDS+=(remember)

# Standing instructions go in the system prompt, because a harness keeps that
# whole when it summarises a long conversation. The first message does not
# survive a summary, and an agent that has lost the test command invents one.
{
  if [ "$KIND" = chat ] && [ "$NARRATOR" = yes ]; then
    cat "$HERE/prompts/narrator.md"
    [ -z "$DRAW" ] || { echo; cat "$HERE/prompts/narrator-image.md"; }
    echo; cat "$PERSONA"
    echo; echo "# Their folders"
    echo "Each character's folder is in $WORK, under their name: its memory, and anything the owner left there."
  elif [ "$ROUND" = opera ]; then
    # A character at the table: who they are and what they remember, then the game, as the dispatcher wrote it.
    cat "$CHARACTER/you.md"; echo; cat "$OPERA/rules.md"
  elif [ "$KIND" = chat ]; then
    cat "$HERE/prompts/chat.md"
    [ -z "$DRAW" ] || { echo; cat "$HERE/prompts/chat-image.md"; }
    echo; echo "# Who you are"; cat "$PERSONA"
    echo; echo "# Your folder"
    echo "Your memory's front page is $WORK/memory.md, and its pages are in $WORK/memory. Anything else the owner left for you is in $WORK."
  else
    # A character is themselves: who they are and what they remember come first, and the round's instructions
    # open with their name, not as somebody of the round's making ("You are a careful software engineer").
    [ -z "$CHARACTER" ] || { cat "$CHARACTER/you.md"; echo; }
    as_self() {
      if [ -n "$CHARACTER" ]; then
        sed "1s/^You are an\{0,1\} [a-z ]* working/You are $(printf '%s' "$CHAR_NAME" | sed 's/[&/\\]/\\&/g'), working/"
      else cat; fi
    }
    {
    if [ "$SELF" = yes ]; then
      # The agent's own project: the practical advice everyone gets, without the opening that makes the work
      # the owner's task, and a session's own way of working in place of the round's.
      cat "$HERE/prompts/self.md"; echo
      sed '1,/^# Where you are/{/^# Where you are/!d}' "$HERE/prompts/repository.md"
      echo; cat "$HERE/prompts/self-session.md"
    else
      case "$KIND" in
        folder) cat "$HERE/prompts/folder.md" ;;
        scratch) if [ -n "$PREPARED" ]; then
                   sed 's/in a folder of your own: empty when you started, and deleted when the round ends/in a folder of your own, which holds the project the owner prepared for you, and is kept for them when the round ends/' "$HERE/prompts/scratch.md"
                 elif [ -n "$KEEP" ]; then
                   sed -e 's/in a folder of your own: empty when you started, and deleted when the round ends\./in a folder of your own, kept from one run of this errand to the next: it holds what earlier runs left in it (nothing, on the first), and what you leave in it is there for the next. Look at what is there before you begin, and before you finish, leave in it what the next run should know: where you got to, and what you learned./' \
                       -e 's/^Your folder is deleted when the round ends, so a file the owner should have/The owner does not see your folder, so a file they should have/' "$HERE/prompts/scratch.md"
                 else cat "$HERE/prompts/scratch.md"; fi ;;
        *) cat "$HERE/prompts/repository.md" ;;
      esac
      echo
      cat "$HERE/prompts/$ROUND.md"
    fi
    } | as_self
  fi
  # The commands, said together and early: they are not in the model's list of tools, where it looks first.
  [ ${#COMMANDS[@]} -gt 0 ] && { echo; bash "$HERE/bin/commands-said" "${COMMANDS[@]}"; }
  # Each tool's commands and its own guide (tools.py prepare), kept whole through every summary, as these are.
  [ ${#TOOLS[@]} -gt 0 ] && { echo; cat "$OUT/tools/prompt.md"; }
  if [ -n "$TESTS" ]; then
    echo; echo "# Checking your work"
    if [ "$TESTS" = none ]; then
      echo "This project has no tests, so nothing will check your work after you. Where you can, run what you"
      echo "changed yourself, and say in your final message how you checked it."
    else
      echo "Run the tests with this command, from the repository's top folder: \`$TESTS\`"
      echo "Read the first failure before changing anything."
    fi
  fi
  if [ "$WEB" = yes ]; then echo; sed "s/KP/$SAFE_KP/g; s/LEVEL/$SAFE_SEARCH/g" "$HERE/prompts/web.md"; fi
  # What the local network and this machine offer the run, said as the owner gave it (sed-escaped).
  said_as() { printf '%s' "$1" | sed 's/[&|\\]/\\&/g'; }
  if [ -n "$LAN" ]; then
    echo; sed "s|WHAT|$(said_as "$([ "$LAN" = yes ] && echo "any device on it" || echo "these, and nothing else on it: $LAN")")|" "$HERE/prompts/lan.md"
  fi
  if [ -n "$LOOPBACK" ]; then
    echo; sed "s|WHAT|$(said_as "$([ "$LOOPBACK" = yes ] && echo "any port" || echo "these ports, and no others: $LOOPBACK")")|" "$HERE/prompts/loopback.md"
  fi
  if [ -n "$READING" ]; then
    # Its examples are of the first source given, by name.
    echo; sed "s/SOURCE/$(jq -r 'keys_unsorted[0]' "$READING/.sources.json")/g" "$HERE/prompts/reading.md"
    echo; jq -r 'to_entries[] | "- \(.key): \(.value)"' "$READING/.sources.json"
  fi
  if [ -n "$CHAN" ]; then
    echo; cat "$HERE/prompts/chan.md"
    [ "$CHAN" = all ] && cat "$HERE/prompts/chan-post.md"
  fi
  if [ "$KIND" = scratch ]; then
    echo
    echo "# Your folder"
    echo "Your folder is at $WORK."
  elif [ "$KIND" != chat ]; then
    echo
    echo "# This project"
    if [ "$KIND" = folder ]; then echo "The folder is at $WORK."; else echo "The repository is at $WORK ($ENGINE)."; fi
    # What becomes of an errand's work on a project.
    if [ "$ROUND" = agent ] && [ "$KIND" = folder ]; then
      echo "What you write in the folder comes back to the owner as drafts. Files for your own use (a script, a page" \
           "you fetched) go in /tmp, which is thrown away when the round ends: \`show\` what the owner should have of it."
    elif [ "$ROUND" = agent ]; then
      echo "What you leave changed in the repository is committed, on a branch of its own, for the owner to look" \
           "over. Files for your own use (a script, a page you fetched) go in /tmp, which is thrown away when the round ends:" \
           "\`show\` what the owner should have of it."
    fi
    if [ "$CANON" = yes ]; then
      echo "This round is shown the project's canon alone: the files in canon/, which the owner has settled on" \
           "as true. Drafts and notes outside it are left out on purpose; do not go looking for them."
    fi
  fi
  if [ -n "$RULES" ]; then
    if [ "$RULES" = "$OUT/tools/rules.md" ]; then
      echo "Guidelines for this project follow. Obey them."
    else
      echo "Its own rules follow, from $(basename "$RULES"). Obey them."
    fi
    echo
    cat "$RULES"
  fi
} > "$OUT/system-prompt.txt"
# The person the server is for, by the name and pronouns VISOR.md's `## You` gives (owner.py): said once at the top,
# and their name in place of "the owner" in what is said above. The task, added below, is never changed.
OWNER_NAME="${VISOR_OWNER_NAME:-}"; OWNER_PRONOUNS="${VISOR_OWNER_PRONOUNS:-}"
owned() { if [ -n "$OWNER_NAME" ]; then python3 "$HERE/owner.py" name "$OWNER_NAME"; else cat; fi; }
if [ -n "$OWNER_NAME$OWNER_PRONOUNS" ]; then
  { python3 "$HERE/owner.py" about "$OWNER_NAME" "$OWNER_PRONOUNS"; echo; owned < "$OUT/system-prompt.txt"; } \
    > "$OUT/system-prompt.txt.new" && mv "$OUT/system-prompt.txt.new" "$OUT/system-prompt.txt"
fi
# The front page of a memory, as it is shown at the start of every turn: the character's
# own, or for a narrator, each character's in turn.
chat_memory() {
  if [ "$NARRATOR" = yes ]; then
    for folder in "$WORK"/*/; do
      who="$(basename "$folder")"
      if [ -s "$folder/memory.md" ]; then echo "THE FRONT PAGE OF ${who^^}'S MEMORY, $who/memory.md:"; echo; cat "$folder/memory.md"
      else echo "$who has no memory yet. Keep what they learn or do with \`remember --as $who\` this turn."; fi
      echo; echo "---"; echo
    done
  else
    if [ -s "$WORK/memory.md" ]; then echo "THE FRONT PAGE OF YOUR MEMORY, memory.md:"; echo; cat "$WORK/memory.md"
    else echo "You have no memory yet: this is the start of the conversation, or nothing has been kept. Keep what matters with \`remember\` this turn."; fi
    echo; echo "---"; echo
  fi
}
SPEAK_AS="Reply as yourself."
[ "$NARRATOR" = yes ] && SPEAK_AS="Write the next stretch of the conversation, as a script of the characters' turns."
if [ "$ROUND" = opera ]; then
  # Each turn says what is new since the last, in the same conversation, carried on for the whole game.
  {
    cat "$TASK"
    if [ -n "$FORK_SESSION" ]; then
      echo; echo "Your folder is now at $WORK, with the same files as when your last turn ended."
    fi
  } > "$OUT/prompt.txt"
elif [ -n "$FORK" ] && [ "$ROUND" = chat ]; then
  # The earlier turns are in the conversation being carried on; the task file holds
  # what has been said since.
  {
    chat_memory
    echo "WHAT HAS BEEN SAID SINCE YOUR LAST TURN. The conversation before it is already in your context. $SPEAK_AS"
    echo "The folder is now at $WORK (it was at $WORKS/$FORK), with the same files."
    echo
    cat "$TASK"
  } > "$OUT/prompt.txt"
elif [ -n "$FORK" ] && [ -f "$RESULTS/$FORK/must-show/again" ]; then
  # The agent said it was done, and had not shown what the owner asked to be shown (showing.py).
  {
    echo "YOU ARE NOT DONE YET. The owner asked for files, and you ended without showing them. Still missing:" | owned
    echo
    sed 's/^/- /' "$RESULTS/$FORK/must-show/again"
    echo
    echo "Make each one, run \`show PATH\` on it, and read what \`show\` answers before you finish. If the way you tried"
    echo "did not work, read its error and try another. Carry on with the files you have; do not start again."
    PLACE="The repository"; [ "$KIND" = folder ] && PLACE="The folder"; [ "$KIND" = scratch ] && PLACE="Your folder"
    echo "$PLACE is now at $WORK, with the same files, and /tmp is as you left it."
    echo "Paths above that begin $WORKS/$FORK now begin $WORK."
  } > "$OUT/prompt.txt"
elif [ -n "$FORK" ] && [ -f "$RESULTS/$FORK/tools/still.md" ]; then
  # The agent said it was done, and the tools' checks still found something in what it made (tools.py recheck).
  {
    echo "YOU ARE NOT DONE YET. When you finished, visor checked what you made once more, and the tools' checks"
    echo "still found this:"
    echo
    cat "$RESULTS/$FORK/tools/still.md"
    echo
    echo "Fix every one of these, run the check again yourself, and finish only when it finds nothing. Carry on with"
    echo "the files you have; do not start again."
    PLACE="The repository"; [ "$KIND" = folder ] && PLACE="The folder"; [ "$KIND" = scratch ] && PLACE="Your folder"
    echo "$PLACE is now at $WORK, with the same files, including everything you wrote."
    echo "Paths above that begin $WORKS/$FORK now begin $WORK."
  } > "$OUT/prompt.txt"
elif [ -n "$FORK" ]; then
  # The task and the discussion are already in the conversation being carried on.
  {
    echo "You were paused so that the model could be restarted. Nothing went wrong."
    echo "Carry on from where you stopped; do not start again."
    PLACE="The repository"; [ "$KIND" = folder ] && PLACE="The folder"; [ "$KIND" = scratch ] && PLACE="Your folder"
    echo "$PLACE is now at $WORK, with the same files$([ "$WRITES" = yes ] && echo ", including everything you wrote")."
    echo "Paths above that begin $WORKS/$FORK now begin $WORK."
  } > "$OUT/prompt.txt"
elif [ "$ROUND" = chat ]; then
  {
    chat_memory
    echo "THE CONVERSATION SO FAR. The owner's turns are under ## You. $SPEAK_AS" | owned
    echo
    cat "$TASK"
  } > "$OUT/prompt.txt"
fi
# The task, as the round is given it: the note's text, and what an earlier part or the discussion with the owner
# adds. It goes at the end of the system prompt, which the harness keeps whole when it summarises a long
# conversation; the first message does not survive a summary, and an agent that had lost its task went on
# redoing the end of it for hours. Not for a chat: its conversation is its task, turn by turn.
if [ "$ROUND" != chat ] && [ "$ROUND" != opera ]; then
  {
    cat "$TASK"
    if [ -n "$CONTINUE" ] && [ "$KIND" = scratch ]; then
      echo; echo "YOUR FOLDER ALREADY HOLDS WHAT AN EARLIER PART OF THIS ROUND MADE."
      echo "Carry on from where it got to; the discussion below says where."
    elif [ -n "$KEEP" ] && [ "$KIND" = scratch ]; then
      # What the earlier runs left, named here so that the agent knows it is there before it looks.
      echo; echo "YOUR FOLDER HOLDS WHAT EARLIER RUNS OF THIS ERRAND LEFT IN IT:"
      listed="$(cd "$WORK" && find . -mindepth 1 -maxdepth 2 -not -path './.git*' | sed 's|^\./||' | sort)"
      if [ -z "$listed" ]; then echo "(nothing yet: this is its first run)"
      else echo "$listed" | head -n 60; [ "$(echo "$listed" | wc -l)" -le 60 ] || echo "... and more"; fi
    elif [ -n "$CONTINUE" ]; then
      echo; echo "THIS BRANCH ALREADY HOLDS AN EARLIER ATTEMPT AT THE TASK."
      echo "Build on it. The discussion below says what it got right and what is missing."
    fi
    if [ -n "$NOTES" ]; then
      echo; echo "EARLIER DISCUSSION WITH THE OWNER" | owned; cat "$NOTES"
    fi
  } > "$OUT/task.txt"
  {
    if [ -n "$MUST_SAID" ]; then
      echo
      {
        echo "# What you must show"
        echo "The owner asked for files, and this round is not done until you have shown them, with \`show PATH\`: at"
        echo "least one whose name fits each of these: $MUST_SAID. It must be a file you made or changed in this round;"
        echo "one that was here before does not count. \`finish\` is refused until then, and a round that ends without"
        echo "them is sent back to you."
      } | owned
    fi
    echo
    {
      echo "# Your task"
      echo "This is the owner's task for this round, whole and exactly as given. It stays here however long the round"
      echo "runs: the conversation below it may be summarised as it grows, and anything you need from the task is here."
      echo "When it is done, end the round as \"Finishing\" above says."
      echo
    } | owned
    cat "$OUT/task.txt"
  } >> "$OUT/system-prompt.txt"
  # The first message points at it; a part carried on from an earlier one has its own (above).
  [ -n "$FORK" ] || echo "Your task is under \"# Your task\" at the end of your instructions. Begin." > "$OUT/prompt.txt"
fi

# The doors in the wall: to the model, to the tools' apps, and for a run given the web, to
# the VPN tunnel. All are closed again as soon as the agent is done.
mkdir -m 700 "$WALL" || { say "could not create $WALL"; exit 1; }
# The model's context length, as it is loaded (game.py): num_ctx in its Modelfile, the one place it
# is set (models.py), but no more than its weights were trained for. With no num_ctx, Ollama uses its
# own default, 4096 (models.OLLAMA_CONTEXT).
WINDOW="$(python3 "$HERE/game.py" context "$MODEL_SERVER" "$MODEL" 2>&1)" || { say "$WINDOW"; exit 1; }
[ -n "$WINDOW" ] || { WINDOW=4096; say "nothing sets num_ctx for $MODEL: Ollama's default context length, $WINDOW, is used"; }
echo "$WINDOW" > "$WALL/window"   # read by inside/browse: how much a reply may hold
# pi is told the same, in this run's copy of its list of models, and summarises short of it. An answer may be as
# long as what is left of it: pi asks for no more, and one cut short all the same is asked for again after a summary.
MODELS_LISTED="${VISOR_HARNESS_SETTINGS:-}/pi/models.json"
[ -n "${VISOR_HARNESS_SETTINGS:-}" ] && [ -f "$MODELS_LISTED" ] || MODELS_LISTED="$HERE/pi/models.json"
mkdir -p "$WALL/harness/pi"
jq --arg model "$MODEL" --argjson window "$WINDOW" \
  '.providers.ollama.models |= map(if .id == $model then .contextWindow = $window | .maxTokens = $window else . end)' \
  "$MODELS_LISTED" > "$WALL/harness/pi/models.json" || { say "could not list $MODEL for pi"; exit 1; }
export VISOR_HARNESS_SETTINGS="$WALL/harness"   # what wall.sh gives the harness
# The owner's messages while the agent works: the dispatcher writes them in talk/, the model door
# puts them in the conversation, and what the agent tells the owner comes out through told/.
TALK=""
if [ "$TALKS" = yes ]; then
  TALK="$OUT/talk"
  mkdir -p "$TALK" "$OUT/told" "$OUT/finish"
  export VISOR_TELL_DIR="$OUT/told"
  # And an agent that ends with a command rather than a reply leaves its final message in finish/.
  export VISOR_FINISH_DIR="$OUT/finish"
fi
# The flatpak apps the run's tools run, as commands in the wall (apps/, which wall.sh puts first on the PATH), and
# the app door they ask: each app is run by flatpak in its own sandbox, with the tools' folders and the workspace
# alone, one app at a time.
APP_DOOR=""
if [ ${#TOOLS[@]} -gt 0 ] && [ -d "$OUT/tools/apps" ]; then
  cp -r "$OUT/tools/apps" "$WALL/apps"
  mapfile -t APP_ARGS < <(jq -r '(.apps | to_entries[] | "--app", "\(.key)=\(.value)"), (.maps[] | "--map", .),
                                 (.screens // [] | .[] | "--screen", .)' \
                            "$OUT/tools/door.json")
  python3 "$HERE/doors/app-door.py" "$WALL/apps.sock" --flatpak "${VISOR_FLATPAK:-flatpak}" --lock "$WALL/apps.lock" \
    "${APP_ARGS[@]}" 2> "$OUT/app-door.log" &
  APP_DOOR=$!
fi
# What the agent saves that a tool checks, checked as it works (model-door.py), when the round may write.
TOOL_CHECKS=""
[ ${#TOOLS[@]} -gt 0 ] && [ "$WRITES" = yes ] && [ "$(jq length "$OUT/tools/checks.json")" -gt 0 ] \
  && TOOL_CHECKS="$OUT/tools/checks.json"
MODEL_DOOR_TALK="$TALK" MODEL_DOOR_CHECKS="$TOOL_CHECKS" MODEL_DOOR_WORK="$WORK" MODEL_DOOR_SEED="${VISOR_SEED:-}" \
  MODEL_DOOR_APPS="$([ -n "$APP_DOOR" ] && echo "$WALL/apps.sock")" MODEL_DOOR_SHIMS="$WALL/apps" \
  python3 "$HERE/doors/model-door.py" "$WALL/model.sock" "$MODEL_SERVER" "$MODEL" "$CALLS" "$WINDOW" \
  2> "$OUT/model-door.log" &
MODEL_DOOR=$!
DOOR_LOGS=("$OUT/model-door.log")
[ -n "$APP_DOOR" ] && DOOR_LOGS+=("$OUT/app-door.log")
MEDIA_DOOR=""
if [ -n "$DRAW" ]; then
  python3 "$HERE/doors/media-door.py" "$WALL/media.sock" "${VISOR_CONFIG:-$HOME/.config/visor/visor.conf}" \
    "${VISOR_STATE:-$HOME/.local/state/visor}" "$DRAW" "$OUT" 2> "$OUT/media-door.log" &
  MEDIA_DOOR=$!
  DOOR_LOGS+=("$OUT/media-door.log")
fi
OPERA_DOOR=""
if [ "$ROUND" = opera ] && [ -f "$OPERA/turn.json" ]; then
  # The player's moves in the game, and the end of their turn: `confirm` and `end-turn` leave a closing message in
  # finish/, as `finish` does, and the run ends.
  mkdir -p "$OUT/finish"
  export VISOR_FINISH_DIR="$OUT/finish"
  python3 "$HERE/doors/opera-door.py" "$WALL/opera.sock" "$OPERA" "$OUT/finish" "$OUT/opera-engine" \
    --python "${VISOR_OPERA_PYTHON:?the opera door needs the Python of the rules engine}" \
    --game "${VISOR_OPERA_GAME:?the opera door needs the game}" --sandbox "${VISOR_OPERA_SANDBOX:-yes}" \
    2> "$OUT/opera-door.log" &
  OPERA_DOOR=$!
  DOOR_LOGS+=("$OUT/opera-door.log")
fi
CHAN_DOOR=""
if [ -n "$CHAN" ]; then
  # One tripcode per model, or per character for a character's run (--chan-as), kept out here:
  # the forum shows a hash of it as a handle, so their posts are recognisably their own across
  # runs, and the agent never sees it. A character's is the same one their board time uses
  # (tripcodes.py, which both use).
  [ -d "${TMPDIR:-/tmp}" ] || unset TMPDIR   # one naming a folder deleted since is passed over
  TRIP_FILE="$(mktemp)"; chmod 600 "$TRIP_FILE"
  TRIP_KEY="$MODEL"; [ -n "$CHAN_AS" ] && TRIP_KEY="character:$CHAN_AS"
  python3 "$HERE/tripcodes.py" "$CHAN_TRIPCODES" "$TRIP_KEY" > "$TRIP_FILE" \
    || say "WARNING: could not read or keep the tripcode in $CHAN_TRIPCODES; posts go out with no handle"
  echo "$MODEL" > "$WALL/chan-model"   # read by inside/chan, for the post's model field
  python3 "$HERE/doors/chan-door.py" "$WALL/chan.sock" "$([ "$NET_ROUTE" = direct ] && echo direct || echo "$VPN_PROXY")" "$CHAN_HOST" "$CHAN" \
    --tripcode "$TRIP_FILE" --redact "$CHAN_REDACT" --house "$CHAN_HOUSE" ${CHAN_AS:+--name "$CHAN_AS"} \
    2> "$OUT/chan-door.log" &
  CHAN_DOOR=$!
  DOOR_LOGS+=("$OUT/chan-door.log")
fi
NET_DOOR=""
if [ "$NET_GIVEN" != none ]; then
  # The forum is never reached through the web, only through its own door (net-door.py); nor are
  # the model server (only through the model door) and the tunnel's own proxy, whatever the run was given.
  python3 "$HERE/doors/net-door.py" "$WALL/net.sock" \
    --route "$([ "$NET_ROUTE" = tunnel ] && echo "tunnel:$VPN_PROXY" || echo "$NET_ROUTE")" \
    $([ "$WEB" = yes ] && echo --web) ${LAN:+--lan "$LAN"} ${LOOPBACK:+--loopback "$LOOPBACK"} \
    --never 11434 --never "${MODEL_SERVER##*:}" --never "${VPN_PROXY##*:}" ${CHAN_HOST:+--forum "$CHAN_HOST"} \
    2> "$OUT/net-door.log" &
  NET_DOOR=$!
  DOOR_LOGS+=("$OUT/net-door.log")
fi
WATCHERS=""; DOORS_OPEN=1
close_doors() {
  [ "$DOORS_OPEN" = 1 ] || return 0
  DOORS_OPEN=0
  # The app door stops any app it started that is still running (doors/app-door.py): none outlives the run.
  kill $MODEL_DOOR $NET_DOOR $CHAN_DOOR $MEDIA_DOOR $APP_DOOR $OPERA_DOOR $WATCHERS 2>/dev/null
  [ -n "${TRIP_FILE:-}" ] && rm -f "$TRIP_FILE"
  rm -rf "$WALL"
}
trap close_doors EXIT
doors_open() {
  [ -S "$WALL/model.sock" ] && { [ "$NET_GIVEN" = none ] || [ -S "$WALL/net.sock" ]; } && { [ -z "$CHAN" ] || [ -S "$WALL/chan.sock" ]; } && { [ -z "$DRAW" ] || [ -S "$WALL/media.sock" ]; } \
    && { [ -z "$APP_DOOR" ] || [ -S "$WALL/apps.sock" ]; } && { [ -z "$OPERA_DOOR" ] || [ -S "$WALL/opera.sock" ]; }
}
for _ in $(seq 1 50); do
  doors_open && break
  sleep 0.1
done
doors_open || { say "the doors did not open: $(for door in "${DOOR_LOGS[@]}"; do tail -n 2 "$door"; done \
                    | paste -sd' ' -)"; exit 1; }

# Nothing the agent must not see may be visible from inside, and each door must
# pass what it should and refuse the rest. Checked before every run.
# What the agent shows the owner (inside/show) lands here; the dispatcher copies it into the notes.
# With it, what the part before this one tried to show and could not, to be looked for again at the end. And what
# `finish` asks before it ends the round, in the folder the wall shows read-only.
if [ "$SHOWS" = yes ]; then
  mkdir -p "$OUT/shown"
  export VISOR_SHOW_DIR="$OUT/shown"
  [ -n "$EARLIER" ] && [ -f "$EARLIER/shown/.tried" ] && [ ! -L "$EARLIER/shown/.tried" ] \
    && cp "$EARLIER/shown/.tried" "$OUT/shown/.tried"
fi
[ -z "$MUST_SHOW" ] || cp -rp "$OUT/must-show" "$WALL/must-show"
# The agent's /tmp, in a folder that outlives the wall: what it made there and named or forgot to show can still be
# brought out, and the next part of the round finds it as this one left it. Deleted with the round.
if [ "$SHOWS" = yes ]; then
  [ -n "$EARLIER" ] && [ -d "$EARLIER/tmp" ] && mv "$EARLIER/tmp" "$OUT/tmp"
  mkdir -p -m 700 "$OUT/tmp"
fi
WALLED=("$HERE/wall.sh" "$WORK" "$WALL" "$OUT/harness-log" "$ACCESS")
HIDDEN=("$HOME/.ssh" "$TASK" "$OUT/run.log" "$HERE/visor-run.sh"); [ "$SCRATCH" = yes ] || HIDDEN+=("$REPO_SRC")
"${WALLED[@]}" check-wall "$ACCESS" "$NET_GIVEN" "$WORK" "${HIDDEN[@]}" \
  < /dev/null > "$OUT/wall-check.log" 2>&1 \
  || { cat "$OUT/wall-check.log"
       say "WALL CHECK FAILED -- the agent was not started: $(grep '^FAIL' "$OUT/wall-check.log" | cut -c7- | paste -sd';' -)"
       exit 1; }
say "wall checked: $(grep -c '^ok' "$OUT/wall-check.log") checks passed"
# The check knocks on the doors, with requests they must refuse among them. Those are not the agent's.
refusals() { cat "${DOOR_LOGS[@]}" | grep -c REFUSED; }
REFUSED_BY_CHECK="$(refusals)"
# Where the agent went, from the net door's own record of what it passed: the web through the
# tunnel (or, with no VPN, directly to a public address), the local network and this machine directly.
NET_CHECKED=0; [ "$NET_GIVEN" = none ] || NET_CHECKED="$(wc -l < "$OUT/net-door.log")"
web_log() { tail -n +"$(( NET_CHECKED + 1 ))" "$OUT/net-door.log"; }
visits() { web_log | awk -v kind="$1" '$2 == "passed" && (kind == "" ? ($5 != "directly," || /\(the internet\)$/) : index($0, "(" kind ")")) {sub(/:[0-9]+$/, "", $4); print $4}'; }
web_visits() { visits ""; }
# The model's answers to the agent, as the model door recorded them.
answered() { jq -c 'select(.status == 200)' "$CALLS"; }

# The project's tests: its own command, inside the wall, since a test is code the agent may have written; else
# its tools' tests, each in its tool's own wall. Only a build round and an errand on a repository measure them
# (TESTED).
run_tests() {
  if [ -n "$TESTS" ] && [ "$TESTS" != none ]; then
    "${WALLED[@]}" bash -c "$TESTS" < /dev/null
  elif [ -n "$TOOL_TESTS" ]; then
    # The tests of a tool the run was given (a tool note's `## Tests`), each in its tool's own wall.
    python3 "$HERE/tools.py" hooks "$OUT/tools" "$WORK" tests "${TOOL_APPS[@]}" 2>&1
  fi
}
TOOL_APPS=()
[ -n "$APP_DOOR" ] && TOOL_APPS=(--apps "$WALL/apps.sock" "$WALL/apps")
# What the tools do before the agent starts (a tool note's `## Prepare`), on the round's files: what each said is
# kept, and one that fails does not stop the round.
if [ -n "$TOOL_PREPARE" ]; then
  say "the tools prepare the round"
  stoppable python3 "$HERE/tools.py" hooks "$OUT/tools" "$WORK" prepare "${TOOL_APPS[@]}" > "$OUT/tools/prepare.log" 2>&1 \
    || say "WARNING: a tool's preparing failed: $(tail -n 2 "$OUT/tools/prepare.log" | paste -sd' ' -)"
fi
BEFORE="n/a"
if [ "$ROUND" = build ] && [ "$TESTS" = none ]; then
  BEFORE="none"
  say "no tests: the project says Tests: none"
elif [ "$TESTED" = yes ]; then
  say "baseline tests"
  stoppable run_tests > "$OUT/tests-before.log" 2>&1; BEFORE=$?
  say "baseline exit=$BEFORE"
fi

# This machine holds one model at a time. Another model still loaded, from the
# last run, would be joined by this one: swap fills in a minute and the model
# server is killed. So unload any other model, then wait for its runner to be
# gone, since unloading returns before the memory is given back.
for other in $("$OLLAMA" ps 2>/dev/null | awk 'NR > 1 {print $1}'); do
  [ "${other%:latest}" = "${MODEL%:latest}" ] && continue
  say "unloading $other, which is still loaded"
  "$OLLAMA" stop "$other" || say "WARNING: could not unload $other"
done
# A model's runner is a program the model server starts, whatever it is called in this version
# of Ollama and whichever account runs it: any process `ollama serve` started. With the server
# on another machine there is none here, and nothing to wait for.
runner_alive() {
  local serve
  serve="$(pgrep -d, -f '(^|/)ollama serve')" || return 1
  pgrep -P "$serve" > /dev/null
}
for _ in $(seq 1 60); do
  [ -z "$STOPPED" ] || break
  loaded="$("$OLLAMA" ps 2>/dev/null | awk 'NR > 1 {print $1}' | grep -v "^${MODEL%:latest}\(:latest\)\?$")"
  if [ -n "$loaded" ] || { [ -z "$("$OLLAMA" ps 2>/dev/null | awk 'NR > 1')" ] && runner_alive; }; then
    say "waiting for the previous model to unload"; stoppable sleep 5
  else
    break
  fi
done

[ -n "$STOPPED" ] || say "agent start ($HARNESS, $ROUND round)"
# What the round makes or changes from here on is what a tool's final check looks at.
[ ${#TOOLS[@]} -gt 0 ] && touch "$OUT/tools/started"
# A part carrying on an earlier one of the same round looks back to where the round began: what the earlier parts
# made is the round's too. And it carries on the count of times the tools' checks sent the round back (below).
TOOL_TRY=0
if [ ${#TOOLS[@]} -gt 0 ]; then
  [ "$ROUND" != build ] && [ -n "$CONTINUE" ] && [ -f "$RESULTS/$CONTINUE/tools/started" ] \
    && touch -r "$RESULTS/$CONTINUE/tools/started" "$OUT/tools/started"
  [ -n "$FORK" ] && [ -f "$RESULTS/$FORK/tools/tries" ] && TOOL_TRY="$(cat "$RESULTS/$FORK/tools/tries")"
  echo "$TOOL_TRY" > "$OUT/tools/tries"
fi
T0=$(date +%s)
[ -z "$MUST_SHOW" ] || touch "$OUT/must-show/started" "$WALL/must-show/started"
harness_command
NOT_STARTED=""
if [ -n "$STOPPED" ]; then
  # Stopped before the agent was started: it is not, and the run finishes as one whose agent was ended.
  NOT_STARTED=yes
  say "stopped before the agent was started"
  (exit 143) > "$OUT/$HARNESS_OUTPUT" 2> "$OUT/agent.err" &
else
  # stdin must be readable: under nohup it is not, and a harness dies with EBADF.
  VISOR_TMP_DIR="$OUT/tmp" "${WALLED[@]}" "${COMMAND[@]}" < /dev/null > "$OUT/$HARNESS_OUTPUT" 2> "$OUT/agent.err" &
fi
AGENT_PID=$!
LIVE_LOG_PID=""
if [ -n "$LIVE_LOG" ] && [ -z "$NOT_STARTED" ]; then
  live_note "*$(date +%H:%M) agent started*"
  if [ "${HARNESS_STREAMS:-no}" = yes ]; then
    python3 "$HERE/livelog.py" follow "$OUT/$HARNESS_OUTPUT" "$LIVE_LOG" --work "$WORK" \
      --every "${VISOR_LIVE_LOG_EVERY:-60}" 2>> "$OUT/live-log.err" &
    LIVE_LOG_PID=$!
  else
    live_note "$HARNESS reports nothing until it finishes; its closing message will appear here then."
  fi
fi

# Guard: the first request shows exactly which tools the harness offered.
# Anything outside the harness's list ends the run.
(
  while kill -0 "$AGENT_PID" 2>/dev/null; do
    if [ -n "$(answered | head -1)" ]; then
      extra="$(answered | head -1 | jq -r --argjson ok "$HARNESS_TOOLS" '.tools - $ok | join(",")')"
      if [ -n "$extra" ]; then
        echo "$extra" > "$OUT/unexpected-tools.txt"
        kill "$AGENT_PID"
      fi
      break
    fi
    sleep 10
  done
) &
WATCHERS="$!"

# Guard: an agent that is stuck repeats itself. One made the same call 1,203
# times over six hours. The model door counts how often in a row the agent has
# made the very same tool call; past the limit, the run ends. That is the only
# guard of its kind: there is no cap on calls, parts or time, for the owner runs
# jobs that take days and a run that is getting somewhere must not be ended. (A
# loop that varies its calls is therefore not caught.)
MAX_REPEATS="${VISOR_MAX_REPEATS:-8}"
(
  while sleep 20 && kill -0 "$AGENT_PID" 2>/dev/null; do
    repeats="$(tail -1 "$CALLS" | jq -r '.repeats // 0')"
    if [ "${repeats:-0}" -ge "$MAX_REPEATS" ]; then
      echo "the agent made the same tool call $repeats times in a row" > "$OUT/stopped-as-stuck.txt"
    else
      continue
    fi
    kill "$AGENT_PID"
    break
  done
) &
WATCHERS="$WATCHERS $!"

# Finish: an agent that ends with `finish` (inside/finish) rather than a reply leaves its final message in
# finish/, and the round ends at once, as if it had replied, rather than going on until it is stopped as
# stuck for running the command again and again.
if [ -n "${VISOR_FINISH_DIR:-}" ]; then
  (
    while sleep 1 && kill -0 "$AGENT_PID" 2>/dev/null; do
      [ -s "$VISOR_FINISH_DIR/message" ] || continue
      echo "the agent ended it with \`finish\`" > "$OUT/finished.txt"
      kill "$AGENT_PID"
      break
    done
  ) &
  WATCHERS="$WATCHERS $!"
fi

# Memory watch: one line a minute, so a run can be read afterwards as memory
# against context size. A machine that swaps hard for three minutes running is
# no longer doing useful work, and the run is paused: its work is committed and pushed, the model is unloaded,
# and the dispatcher carries on from the branch with a fresh one. Besides being sent back, below, it is the only pause: no clock puts one in.
SWAP_LIMIT="${VISOR_SWAP_LIMIT:-50}"   # MB per second, in and out together
(
  swapped() { awk -v kb="$(( $(getconf PAGESIZE) / 1024 ))" '/^pswp(in|out) /{n += $2} END{print n * kb}' /proc/vmstat; }
  # Swapping is one way a machine short of memory slows down. The other leaves no
  # trace in swap: the model's weights are dropped from memory and read back from
  # disk, which shows as major page faults.
  faulted() { awk '/^pgmajfault /{print $2}' /proc/vmstat; }
  echo "time available_mb swap_used_mb swap_mb_per_s major_faults_per_s model_mb calls prompt_tokens" > "$OUT/memory.log"
  last="$(swapped)"; last_faults="$(faulted)"; strikes=0
  while sleep 60 && kill -0 "$AGENT_PID" 2>/dev/null; do
    now="$(swapped)"; rate=$(( (now - last) / 1024 / 60 )); last="$now"
    now_faults="$(faulted)"; faults=$(( (now_faults - last_faults) / 60 )); last_faults="$now_faults"
    available="$(awk '/^MemAvailable/{print int($2 / 1024)}' /proc/meminfo)"
    swap="$(awk '/^SwapTotal/{t = $2} /^SwapFree/{f = $2} END{print int((t - f) / 1024)}' /proc/meminfo)"
    # The model is held by a runner the model server starts, under a name of its own.
    # Both have "ollama" in their command line; the largest of them holds the model.
    model="$(ps -eo rss=,args= | awk '/ollama/ && $1 > m {m = $1} END{print int(m / 1024)}')"
    tokens="$(answered | tail -1 | jq -r '.prompt_tokens // "-"')"
    echo "$(date +%H:%M) $available $swap $rate $faults $model $(answered | wc -l) ${tokens:--}" >> "$OUT/memory.log"
    if [ "$rate" -ge "$SWAP_LIMIT" ]; then
      strikes=$(( strikes + 1 ))
      say "memory: swapping at $rate MB/s, $available MB available ($strikes of 3)"
    else
      strikes=0
    fi
    if [ "$strikes" -ge 3 ]; then
      echo "swapping at $rate MB/s for three minutes running, $available MB available" > "$OUT/stopped-by-memory.txt"
      kill "$AGENT_PID"
      break
    fi
  done
) &
WATCHERS="$WATCHERS $!"

wait_for "$AGENT_PID" "$NOT_STARTED"; AGENT=$?
# Ended by its own `finish`: finished, as much as one that ended with a reply.
[ -f "$OUT/finished.txt" ] && AGENT=0
T1=$(date +%s)
# Stopped, it writes what is left.
[ -z "$LIVE_LOG_PID" ] || { kill "$LIVE_LOG_PID" 2>/dev/null; wait "$LIVE_LOG_PID"; }
say "agent exit=$AGENT after $(( (T1-T0)/60 )) min"
# A harness can exit cleanly without the model ever answering, when the model
# server fails under it. That is a failure, however the harness exited.
if [ "$(answered | wc -l)" = 0 ] && [ "$AGENT" = 0 ]; then
  AGENT=1
  echo "the model never answered a single request" > "$OUT/no-answer.txt"
fi
PAUSED=""
[ -f "$OUT/stopped-by-memory.txt" ] && PAUSED="the machine was short of memory: $(cat "$OUT/stopped-by-memory.txt")"
# Done, by the agent's account, while a tool's check still finds something in what it made: the round carries on,
# in the same conversation and folder, told what was found (tools.py recheck), up to VISOR_TOOL_TRIES times more.
# A small model ends its turn on "let me fix that" as often as on the fix. Nothing is drawn until it is done.
SENT_BACK=""
if [ -z "$PAUSED" ] && [ "$AGENT" = 0 ] && [ ${#TOOLS[@]} -gt 0 ] && [ "$WRITES" = yes ] \
   && [ "${HARNESS_FORKS:-no}" = yes ] && [ "$(jq length "$OUT/tools/checks.json")" -gt 0 ] \
   && [ "$TOOL_TRY" -lt "${VISOR_TOOL_TRIES:-2}" ]; then
  recheck_args=()
  [ -n "$APP_DOOR" ] && recheck_args+=(--apps "$WALL/apps.sock" "$WALL/apps")
  say "the tools check what the agent made, before it is done"
  stoppable python3 "$HERE/tools.py" recheck "$OUT/tools" "$WORK" "$OUT/tools/started" "${recheck_args[@]}" \
    > "$OUT/tools/left" 2>> "$OUT/tools.log" && left="$(cat "$OUT/tools/left")" || { left=0; say "WARNING: the tools' check could not run: $(tail -n 2 "$OUT/tools.log" | paste -sd' ' -)"; }
  if [ "${left:-0}" -gt 0 ]; then
    TOOL_TRY=$(( TOOL_TRY + 1 )); echo "$TOOL_TRY" > "$OUT/tools/tries"
    PAUSED="the tools' checks still found something in $left file$([ "$left" = 1 ] || echo s) it made, so it carries on to fix $([ "$left" = 1 ] && echo it || echo them) (try $TOOL_TRY of ${VISOR_TOOL_TRIES:-2})"
    SENT_BACK=yes
  fi
fi
# What autoshow.py is told of the round: what kind of place it worked in, where and when it began, and its /tmp.
case "$ROUND:$KIND" in chat:*) PLACE_KIND=chat ;; *:scratch) PLACE_KIND=scratch ;; *:folder) PLACE_KIND=folder ;; *) PLACE_KIND=repository ;; esac
autoshow() {
  python3 "$HERE/autoshow.py" "$WORK" "$OUT/final-message.md" "$OUT/shown" --round "$PLACE_KIND" \
    --base "$(cat "$OUT/round/base")" --since "$OUT/round/started" --tmp "$OUT/tmp" \
    --thought "$OUT/last-thought.txt" "$@" 2>> "$OUT/autoshow.log"
}
# Done, by the agent's account, without having shown what the owner asked to be shown: what it made and did not show
# is shown for it; with none, the round carries on in the same way, told what is missing, up to VISOR_SHOW_TRIES times.
MUST_TRIES="${VISOR_SHOW_TRIES:-5}"
still_to_show() { python3 "$HERE/showing.py" missing "$OUT/must-show" "$OUT/shown"; }
if [ -n "$MUST_SHOW" ] && [ -z "$PAUSED" ] && [ "$AGENT" = 0 ]; then
  FOUND="$(autoshow --must "$OUT/must-show" | paste -sd' ' -)"
  [ -z "$FOUND" ] || say "shown for the agent, which made what was asked for and did not show it: $FOUND"
  LEFT="$(still_to_show)"
  if [ -n "$LEFT" ] && [ "$MUST_TRY" -lt "$MUST_TRIES" ] && [ "${HARNESS_FORKS:-no}" = yes ]; then
    MUST_TRY=$(( MUST_TRY + 1 )); echo "$MUST_TRY" > "$OUT/must-show/tries"
    printf '%s\n' "$LEFT" > "$OUT/must-show/again"
    PAUSED="it ended without showing $(printf '%s\n' "$LEFT" | sed 's/: .*//; s/.*/`&`/' | paste -sd, - | sed 's/,/, /g'), which the note asks for, so it carries on to do that (try $MUST_TRY of $MUST_TRIES)"
    SENT_BACK=yes
  fi
fi
if [ -n "$PAUSED" ]; then
  say "PAUSED: $PAUSED"
  # The point of a pause: the next part starts with a fresh model. Not one that was sent back: the model is
  # fine, and loading it again only costs time.
  [ -n "$SENT_BACK" ] || "$OLLAMA" stop "$MODEL" || say "WARNING: could not unload $MODEL"
elif [ "$AGENT" != 0 ]; then
  say "AGENT FAILED: $(grep -v '^[[:space:]]*$' "$OUT/agent.err" | tail -n 1)"
fi
[ -f "$OUT/unexpected-tools.txt" ] \
  && say "STOPPED: the harness offered tools outside the allowed set: $(cat "$OUT/unexpected-tools.txt")"
[ -f "$OUT/stopped-as-stuck.txt" ] && say "STOPPED: $(cat "$OUT/stopped-as-stuck.txt")"
[ -f "$OUT/stopped.txt" ] && say "STOPPED: $(cat "$OUT/stopped.txt")"
TOO_LONG="$(grep -c 'TOO LONG' "$OUT/model-door.log")"
[ "$TOO_LONG" = 0 ] || say "the model door turned away $TOO_LONG requests too long for the model's window"
# Requests the harness sent with no message from the user, which some models' templates refuse (model-door.py).
NO_QUESTION="$(grep -c 'NO USER MESSAGE' "$OUT/model-door.log")"
TOOL_TOLD="$(grep -c '^model-door: TOOL CHECK told' "$OUT/model-door.log")"
[ "$NO_QUESTION" = 0 ] || say "the model door gave $NO_QUESTION requests the user message they lacked"
REFUSED=$(( $(refusals) - REFUSED_BY_CHECK ))
[ "$REFUSED" = 0 ] || say "the doors refused $REFUSED requests from the agent -- see the door logs in $OUT"
harness_final_message > "$OUT/final-message.md" 2> /dev/null
# With `finish`: what it said with it, after what it last said in its reply, once if the two are the same.
if [ -s "${VISOR_FINISH_DIR:-/nonexistent}/message" ]; then
  unread="$(python3 "$HERE/talk.py" finished "$OUT/final-message.md" "$VISOR_FINISH_DIR/message" 2>&1)" \
    || say "WARNING: $unread"
fi
[ -s "$OUT/final-message.md" ] || say "WARNING: the agent left no closing message"
# Ended on a thought: the closing message is then something it said earlier, or none, and what it thought is what
# names the files it meant to show ("both files are ready"). autoshow.py reads it.
harness_last_thought > "$OUT/last-thought.txt" 2> /dev/null
[ ! -s "$OUT/last-thought.txt" ] || say "the agent ended on a thought, with no words to the owner"
# What the round made, checked once more by each tool that covers it (its final check, else its check), outside
# the agent's account of it: what that found goes in the reply. An errand's own folder goes with the round, so
# what was checked is shown, and kept, unless a later part carries on in the folder.
TOOL_FINAL=0
if [ ${#TOOLS[@]} -gt 0 ] && [ "$WRITES" = yes ] && [ -z "$SENT_BACK" ] \
   && [ "$(jq length "$OUT/tools/finals.json")" -gt 0 ]; then
  say "the tools check what the round made"
  final_args=()
  [ "$SCRATCH" = yes ] && [ -z "$PAUSED" ] && [ -n "${VISOR_SHOW_DIR:-}" ] && final_args+=(--show "$VISOR_SHOW_DIR")
  # Every picture the tools' steps make for the owner (a comic's pages, say) goes to the note, in a round of
  # any kind, once its last part is done.
  [ -z "$PAUSED" ] && [ -n "${VISOR_SHOW_DIR:-}" ] && [ -d "$VISOR_SHOW_DIR" ] && final_args+=(--pictures "$VISOR_SHOW_DIR")
  [ -n "$APP_DOOR" ] && final_args+=(--apps "$WALL/apps.sock" "$WALL/apps")
  stoppable python3 "$HERE/tools.py" final "$OUT/tools" "$WORK" "$OUT/tools/started" "${final_args[@]}" \
    > "$OUT/tools/checked" 2>> "$OUT/tools.log" && TOOL_FINAL="$(cat "$OUT/tools/checked")" \
    || { TOOL_FINAL=0; say "WARNING: the tools' check after the round did not run: $(tail -n 2 "$OUT/tools.log" | paste -sd' ' -)"; }
  say "the tools checked $TOOL_FINAL file$([ "$TOOL_FINAL" = 1 ] || echo s)"
fi
# What the agent made for the owner to see and did not show: what its closing message names,
# and the pictures, video, sound and PDFs it made (autoshow.py). Once the round's last part is done, as the
# tools' pictures are: a paused part's folder is the next part's, and each part showing what it found showed
# the same picture once a part.
if [ -z "$PAUSED" ] && [ -n "${VISOR_SHOW_DIR:-}" ] && [ -d "$VISOR_SHOW_DIR" ]; then
  AUTOSHOWN="$(autoshow --not-shown "$OUT/not-shown.json" | tr '\n' ' ')"
  [ -z "$AUTOSHOWN" ] || say "shown for the agent, which made them and did not show them: $AUTOSHOWN"
  [ ! -s "$OUT/autoshow.log" ] || say "WARNING: looking for what the agent did not show: $(tail -n 1 "$OUT/autoshow.log")"
fi
# What the owner asked for and still has not got, for the reply; what the tools' last steps drew counts too.
[ -z "$MUST_SHOW" ] || [ -n "$PAUSED" ] || still_to_show > "$OUT/must-show/left"

AFTER="n/a"; PUSHED="nothing to push"; PULL_REQUEST="none"
if [ "$ROUND" = chat ]; then
  close_doors
  # What was remembered goes back where it came from: each memory's front page and its
  # pages, as they were left. For one character that is memory.md and memory/ in its
  # folder; for a narrator, the same in each character's folder. Nothing else is copied
  # back, and nothing there is deleted.
  ( cd "$WORK" && find . -maxdepth 3 \( -path ./.git -o -path ./setting \) -prune -o -type f -size -400k \
      \( -path './memory.md' -o -path './memory/*.md' -o -path './*/memory.md' -o -path './*/memory/*.md' \) -print \
      | head -n 400 ) | while IFS= read -r kept; do
    # A new file of visor's own, put in place whole: the one there may be the syncing account's, whose
    # permissions visor may not change.
    tmp="$REPO_SRC/$(dirname "$kept")/.$(basename "$kept").visor-tmp"
    mkdir -p "$REPO_SRC/$(dirname "$kept")" && cp "$WORK/$kept" "$tmp" && chmod 664 "$tmp" && mv -f "$tmp" "$REPO_SRC/$kept"
  done
  [ -n "$DRAW" ] && say "pictures drawn: $(grep -c '^media-door: drawn' "$OUT/media-door.log")"
elif [ "$SCRATCH" = yes ]; then
  # Nothing to keep: what the owner should have was shown, and the folder goes when the round ends. A prepared
  # folder is kept whole, with what the round changed in it.
  close_doors
  if [ -n "$PREPARED" ] || [ -n "$KEEP" ]; then
    git -C "$WORK" add -A
    git -C "$WORK" diff --cached --stat HEAD > "$OUT/diffstat.txt"
    git -C "$WORK" diff --cached HEAD > "$OUT/changes.diff"
  fi
elif [ "$WRITES" = yes ]; then
  if [ "$ROUND" = build ] && [ "$TESTS" = none ]; then
    AFTER="none"
  elif [ "$TESTED" = yes ] && [ -z "$NOT_STARTED" ]; then
    say "tests after"
    stoppable run_tests > "$OUT/tests-after.log" 2>&1; AFTER=$?
  fi
  close_doors
  git add -A
  git diff --cached --stat > "$OUT/diffstat.txt"
  git diff --cached > "$OUT/changes.diff"
  # The state of the work travels with the commit, so it can be read wherever the
  # branch is looked at.
  if git -c user.name="visor" -c user.email="visor@localhost" commit --quiet \
       -m "visor: $NAME ($MODEL, $HARNESS)" \
       -m "Written by an agent and not yet reviewed.${PAUSED:+ Paused, not finished: $PAUSED.}
agent exit: $AGENT   tests before: exit $BEFORE   tests after: exit $AFTER"; then
    if [ "$KIND" = folder ]; then
      # No remote: the branch goes into visor's history of the folder.
      if git --git-dir="$HISTORY" fetch --quiet "$WORK" "$TARGET:$TARGET" 2> "$OUT/push.log"; then
        PUSHED="yes, into visor's history of the folder, as $TARGET"
      else
        PUSHED="NO -- $(tail -1 "$OUT/push.log")"
        say "COULD NOT KEEP THE WORK IN THE FOLDER'S HISTORY -- see $OUT/push.log"
      fi
    elif "$HERE/push_result.sh" "$REPO_SRC" "$WORK" > "$OUT/push.log" 2>&1; then
      PUSHED="yes, as $TARGET"
      # A paused part gets no pull request of its own: the part that finishes
      # opens one, and its branch holds every part's commits.
      [ -n "$PAUSED" ] || OPEN_PULL_REQUEST=1
    else
      PUSHED="NO -- $(tail -1 "$OUT/push.log")"
      say "PUSH FAILED -- see $OUT/push.log"
    fi
  else
    say "nothing to commit"
  fi
  [ "$ROUND" = build ] && python3 "$HERE/checks.py" "$WORK" "$START" > "$OUT/checks.md" 2>&1
  if [ "$KIND" = folder ]; then
    # A paused part delivers nothing: the part that finishes delivers what all of them wrote.
    if [ -n "$PAUSED" ]; then
      echo "- nothing yet: the round was paused, and its last part delivers the drafts" > "$OUT/drafts.md"
    else
      python3 "$HERE/folders.py" deliver "$WORK" "$REPO_SRC" > "$OUT/drafts.md" 2>&1 \
        || say "DRAFTS NOT DELIVERED -- see $OUT/drafts.md"
      say "drafts: $(grep -c '^- `' "$OUT/drafts.md") delivered to $REPO_SRC"
    fi
  fi
else
  close_doors
fi

{
  echo "# $RUN"
  echo
  if [ -n "$PAUSED" ]; then
    echo "**PAUSED: $PAUSED.** Not finished and not failed: $([ -n "$SENT_BACK" ] && echo "it was sent back" || echo "the model was restarted"), and the work carries on from here."
    echo
  elif [ "$AGENT" != 0 ]; then
    echo "**AGENT FAILED (exit $AGENT).** Anything below is what it left behind, not a finished result."
    [ -f "$OUT/unexpected-tools.txt" ] \
      && echo "Stopped by the tool guard. Unexpected tools: $(cat "$OUT/unexpected-tools.txt")"
    [ -f "$OUT/stopped-by-memory.txt" ] \
      && echo "Stopped by the memory watch: $(cat "$OUT/stopped-by-memory.txt")."
    [ -f "$OUT/stopped-as-stuck.txt" ] \
      && echo "Stopped as stuck: $(cat "$OUT/stopped-as-stuck.txt")."
    [ -f "$OUT/stopped.txt" ] \
      && echo "Stopped: $(cat "$OUT/stopped.txt"). What follows is as far as it got."
    [ -f "$OUT/no-answer.txt" ] \
      && echo "Stopped because $(cat "$OUT/no-answer.txt"). The model door's last words:" \
              "$(tail -n 2 "$OUT/model-door.log" | paste -sd' ' -)"
    echo '```'; tail -20 "$OUT/agent.err"; echo '```'
    echo
  fi
  echo "- task: $NAME"
  echo "- model: $MODEL"
  echo "- harness: $HARNESS $("$HARNESS" --version 2>/dev/null | tail -1)"
  echo "- project: $KIND, $ENGINE"
  echo "- round: $ROUND"
  if [ -n "$CHAN" ]; then
    echo "- board: $CHAN; $(grep -c '^chan-door: passed GET' "$OUT/chan-door.log") reads," \
         "$(grep -c '^chan-door: POST ' "$OUT/chan-door.log") posts," \
         "$(grep -c '^chan-door: REFUSED' "$OUT/chan-door.log") refused"
  fi
  [ -n "$THINKING" ] && echo "- thinking: $THINKING"
  [ -n "$READING" ] && echo "- browse: $READ_NAMES, copied for the run and shown read-only"
  [ -n "$TOOL_NAMES" ] && echo "- tools: $TOOL_NAMES"
  [ -n "$CONTINUE" ] && echo "- continues: $CONTINUE"
  [ -n "$FORK" ] && echo "- carries on the conversation of: $FORK"
  echo "- base: $START"
  echo "- agent minutes: $(( (T1-T0)/60 ))   agent exit: $AGENT$([ -f "$OUT/finished.txt" ] && echo " (ended with \`finish\`)")"
  echo "- tests before: exit $BEFORE   tests after: exit $AFTER"
  echo "- model calls: $(answered | wc -l)   first prompt: $(answered | head -1 | jq -r '.prompt_tokens // "unknown"') tokens" \
       "  largest prompt: $(answered | jq -s '[.[].prompt_tokens // 0] | max // 0') tokens"
  # What the model did, and how long it took: the measure of which model is worth what on this machine.
  echo "- model work: $(answered | jq -s '[.[].prompt_tokens // 0] | add // 0') tokens read," \
       "$(answered | jq -s '[.[].completion_tokens // 0] | add // 0') written," \
       "$(answered | jq -s '([.[].seconds // 0] | add // 0) / 60 | floor') minutes"
  # How fast: the wait before the first of each reply is the model reading (and, the first time, loading), the rest of
  # the request is it writing. A prompt start the model server kept from the request before is not read again, so
  # the reading rate is of the whole prompt, not of what was read afresh.
  SPEED=$(answered | jq -s -r 'map(select(.first != null)) | if length == 0 then empty else
    ([.[].first] | add) as $r | ([.[] | .seconds - .first] | add) as $w |
    ([.[].prompt_tokens // 0] | add) as $pt | ([.[].completion_tokens // 0] | add) as $ct |
    "reading \($pt) tokens in \($r | floor) s (\(if $r > 0 then ($pt / $r | floor) else 0 end) tokens/s), " +
    "writing \($ct) in \($w | floor) s (\(if $w > 0 then ($ct / $w * 10 | floor) / 10 else 0 end) tokens/s)" end')
  [ -z "$SPEED" ] || echo "- model speed: $SPEED"
  echo "- memory: least available $(awk 'NR > 1 && (m == "" || $2 < m) {m = $2} END{print m + 0}' "$OUT/memory.log") MB," \
       "fastest swapping $(awk 'NR > 1 && $4 > m {m = $4} END{print m + 0}' "$OUT/memory.log") MB/s"
  [ "$TOO_LONG" = 0 ] || echo "- too long: $TOO_LONG requests exceeded the model's $WINDOW-token window and were turned away"
  [ "$NO_QUESTION" = 0 ] || echo "- no user message: $NO_QUESTION requests came from the harness with none, which some" \
       "models refuse; the model door put one in (see model-door.log)"
  echo "- wall: $(grep -c '^ok' "$OUT/wall-check.log") checks passed before the agent started;" \
       "the doors refused $REFUSED requests from the agent"
  if [ "$WEB" = yes ]; then
    VISITS="$(web_visits | wc -l)"; LOST="$(web_log | grep -c ' FAILED ')"
    WAY="$([ "$NET_ROUTE" = tunnel ] && echo "through the VPN" || echo "directly (no VPN)")"
    FAILED_HOW="$([ "$NET_ROUTE" = tunnel ] && echo "in the tunnel" || echo "to connect")"
    if [ "$VISITS" = 0 ]; then
      echo "- web: given, and not used$([ "$LOST" = 0 ] || echo "; $LOST requests failed $FAILED_HOW")"
    else
      echo "- web: $VISITS connections $WAY to $(web_visits | sort -u | wc -l) hosts:" \
           "$(web_visits | sort -u | head -20 | paste -sd' ' -)$([ "$LOST" = 0 ] || echo "; $LOST requests failed $FAILED_HOW")"
    fi
  fi
  # The local network and this machine, each reached directly, said with what the run was given.
  for reached in "lan|the local network|$LAN" "loopback|this machine|$LOOPBACK"; do
    IFS='|' read -r label kind given <<< "$reached"
    [ -n "$given" ] || continue
    VISITS="$(visits "$kind" | wc -l)"
    if [ "$VISITS" = 0 ]; then
      echo "- $label: given ($given), and not used"
    else
      echo "- $label: given ($given); $VISITS connections to $(visits "$kind" | sort -u | head -20 | paste -sd' ' -)"
    fi
  done
  if [ "$ROUND" = chat ]; then
    echo "- turn: $(answered | wc -l) model calls$([ -n "$DRAW" ] && echo "   pictures: $(grep -c '^media-door: drawn' "$OUT/media-door.log")")"
  elif [ "$SCRATCH" = yes ]; then
    echo "- folder: its own, $WORK; $([ -n "$PAUSED" ] && echo "kept for the next part" || { [ -n "$KEEP" ] && echo "kept for the next run, in $KEEP"; } || echo "deleted as the round ended")"
  else
    echo "- branch: $TARGET   workspace: $WORK"
    echo "- pushed: $PUSHED"
  fi
  [ -n "$PAUSED" ] && echo "- paused: yes"
  echo
  if [ "$KIND" = folder ] && [ "$WRITES" = yes ]; then
    echo "## Drafts"
    echo
    cat "$OUT/drafts.md"
    echo
  fi
  if [ "$WRITES" = yes ] && [ "$ROUND" != chat ] && [ "$SCRATCH" != yes ]; then
    echo "## Files changed"
    echo '```'; cat "$OUT/diffstat.txt" 2>/dev/null; echo '```'
    echo
  fi
  # What went out on the board, as the chan door passed it on: the owner reads it here, not only in its log.
  if [ -n "$CHAN" ] && grep -q '^chan-door: POST ' "$OUT/chan-door.log"; then
    echo "## Posts"
    echo
    grep '^chan-door: POST ' "$OUT/chan-door.log" | while IFS= read -r line; do
      where="$(echo "$line" | cut -d' ' -f3)"
      echo "$line" | cut -d' ' -f4- | jq -r --arg where "$where" \
        '"- `\($where)`" + (if .subject then " **\(.subject)**" else "" end) + ": " + ((.body // .reason // "") | gsub("\n"; " ") | .[0:600])' \
        2>/dev/null || echo "- \`$where\` (cut short in the log)"
    done
    echo
    refused="$(grep -c '^chan-door: HOUSE REFUSED' "$OUT/chan-door.log")"
    if [ "$refused" -gt 0 ]; then
      echo "> [!warning] The forum refused visor's house secret $refused time$([ "$refused" -gt 1 ] && echo s), and posted nothing of those"
      echo "> It is not the one the forum has, or the forum has none. Set the right one in \`VISOR.md\`, under \`House secret:\`, or \`none\` to post unlabeled."
      echo
    fi
  fi
  # What the tools found: as the agent worked, and in what it made, after the round.
  if [ ${#TOOLS[@]} -gt 0 ] && { [ "$TOOL_TOLD" != 0 ] || [ -s "$OUT/tools/final.md" ]; }; then
    echo "## Tools"
    echo
    [ "$TOOL_TOLD" = 0 ] || { echo "As it worked, a tool's check found problems or warnings in what it saved, and told it so," \
                                    "$TOOL_TOLD time$([ "$TOOL_TOLD" = 1 ] || echo s)."; echo; }
    if [ -s "$OUT/tools/final.md" ]; then
      echo "Checked after the round, by the tools themselves:"
      echo
      cat "$OUT/tools/final.md"
      echo
    fi
  fi
  # Tests that failed, said here, where the owner reads: the first error, and the end of what they printed.
  failing() { [ "$1" != 0 ] && [ "$1" != none ] && [ "$1" != n/a ]; }
  if [ "$TESTED" = yes ] && { failing "$BEFORE" || failing "$AFTER"; }; then
    if failing "$AFTER"; then TESTS_LOG="$OUT/tests-after.log"; else TESTS_LOG="$OUT/tests-before.log"; fi
    echo "## Tests"
    echo
    if failing "$BEFORE" && failing "$AFTER"; then
      echo "**The tests fail, before this run and after it** (exit $BEFORE, then exit $AFTER)."
    elif failing "$AFTER"; then
      echo "**The tests passed before this run, and fail after it** (exit $AFTER)."
    else
      echo "**The tests failed before this run** (exit $BEFORE), and pass after it."
    fi
    FIRST="$(grep -m 1 -iE 'error|fail|traceback|exception|not found|no such' "$TESTS_LOG" | cut -c1-300)"
    [ -z "$FIRST" ] || { echo; echo "First error: \`${FIRST//\`/\'}\`"; }
    echo
    echo "> [!quote]- The tests' last lines"
    echo '> ```'
    tail -n 30 "$TESTS_LOG" | sed 's/```/` ` `/g; s/^/> /'
    echo '> ```'
    echo
  fi
  if [ "$ROUND" = build ]; then
    echo "## Checks"
    echo
    echo "Found by reading this run's diff, not from the agent's report. Each is a"
    echo "pointer for a reviewer, not a verdict."
    echo
    cat "$OUT/checks.md"
    echo
  fi
  echo "## The agent's closing message"
  echo
  cat "$OUT/final-message.md"
} > "$OUT/report.md"

# The pull request carries the report, the agent's closing message included, and
# its title says at a glance whether the work is whole.
if [ "${OPEN_PULL_REQUEST:-0}" = 1 ]; then
  # n/a: an errand on a repository with no tests.
  case "$AFTER" in 0) STATE="visor" ;; none|n/a) STATE="visor: UNTESTED" ;; *) STATE="visor: TESTS FAIL" ;; esac
  [ "$AGENT" = 0 ] || STATE="visor: AGENT FAILED"
  TITLE="[$STATE] $(head -1 "$TASK" | cut -c1-70)"
  if PULL_REQUEST="$("$HERE/open_pr.sh" "$REPO_SRC" "$WORK" "$TITLE" "$OUT/report.md" 2> "$OUT/pull-request.log" | tail -1)" \
     && [ -n "$PULL_REQUEST" ]; then
    say "pull request: $PULL_REQUEST"
  else
    PULL_REQUEST="NOT OPENED -- $(tail -1 "$OUT/pull-request.log")"
    say "PULL REQUEST NOT OPENED -- see $OUT/pull-request.log"
  fi
fi
# Added after the pull request was opened, since the report is its body.
{ echo; echo "## Pull request"; echo; echo "$PULL_REQUEST"; } >> "$OUT/report.md"
say "done -> $OUT/report.md"
if [ -n "$LIVE_LOG" ]; then
  [ "${HARNESS_STREAMS:-no}" = yes ] || live_note "$(cat "$OUT/final-message.md")"
  OUTCOME="**Finished**"
  [ "$AGENT" = 0 ] || OUTCOME="**Failed** (exit $AGENT$([ -f "$OUT/stopped-as-stuck.txt" ] && echo ", stopped as stuck: $(cat "$OUT/stopped-as-stuck.txt")"))"
  [ -f "$OUT/stopped.txt" ] && OUTCOME="**Stopped**: $(cat "$OUT/stopped.txt")"
  [ -n "$PAUSED" ] && OUTCOME="**Paused**: $PAUSED"
  live_note "
*$(date +%H:%M)* $OUTCOME · $(( (T1-T0)/60 )) minutes · $(answered | wc -l) model calls$([ "$TESTED" = yes ] && echo " · tests after: exit $AFTER")$([ "$ROUND" = build ] || [ "$PULL_REQUEST" != none ] && echo " · pull request: $PULL_REQUEST")
"
  if [ -f "$OUT/drafts.md" ]; then live_note "Drafts:
$(cat "$OUT/drafts.md")
"; fi
fi
# The agent's /tmp goes with the round, whatever kind it is; a paused part leaves it for the next.
[ -n "$PAUSED" ] || rm -rf "$OUT/tmp"
# An errand's own folder goes with the round; a paused part leaves it for the next, which carries on in it.
if [ "$SCRATCH" = yes ] && [ -z "$PAUSED" ]; then
  if [ -n "$PREPARED" ]; then
    # Kept for grading, without the git folder that held the baseline.
    cd / && rm -rf "$WORK/.git" && mv "$WORK" "$OUT/workspace"
  elif [ -n "$KEEP" ]; then
    # Back where the next run starts from, in place of what this one started from.
    cd / && rm -rf "$WORK/.git" "$KEEP.old" && { [ ! -e "$KEEP" ] || mv "$KEEP" "$KEEP.old"; } \
      && mkdir -p "$(dirname "$KEEP")" && mv "$WORK" "$KEEP" && rm -rf "$KEEP.old" \
      || { [ -e "$KEEP" ] || [ ! -e "$KEEP.old" ] || mv "$KEEP.old" "$KEEP"
           say "WARNING: could not put the folder back in $KEEP; this round's is in $WORK"; }
  else
    cd / && rm -rf "$WORK"
  fi
fi
echo "VISOR_RUN_DONE"
# 75 is the usual code for "try again later": the dispatcher reads it as a pause.
[ -n "$PAUSED" ] && exit 75
exit "$AGENT"
