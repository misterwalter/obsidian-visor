# pi as the agent loop. Sourced by visor-run.sh, which has set
# MODEL, ROUND and OUT.
#
# Settings: pi/settings.json and pi/models.json, which the wall puts where the
# harness looks. pi has no limit on time of its own, and visor puts none on it: a run goes on for as long as
# it is getting somewhere.

# The only tools the agent may be offered. visor-run.sh checks the first request
# against this list. pi has no plan mode: a round that changes nothing gets
# tools that cannot change anything, plus the shell, which the wall keeps
# read-only in those rounds, so that the agent can run the tests.
# Not pi's grep or find: they need ripgrep and fd, which are not installed, and try
# to download them, which the wall stops. Every call to its grep failed. The shell's
# own grep and find do the same work.
if [ "$ROUND" = build ] || [ "$ROUND" = write ] || [ "$ROUND" = agent ] || [ "$ROUND" = chat ] || [ "$ROUND" = opera ]; then
  HARNESS_TOOLS='["bash","edit","read","write"]'
else
  HARNESS_TOOLS='["bash","ls","read"]'
fi

# pi can carry on an earlier conversation: visor-run.sh --fork.
HARNESS_FORKS=yes
# pi reports each event as it happens, which the live log follows.
HARNESS_STREAMS=yes
# pi can ask a model to think first (--thinking), where pi/models.json says it can. A level pi has no name for
# (`on`, of a model that only thinks or does not) goes by `medium` there (models.harness_settings).
HARNESS_THINKS=yes
case "$THINKING" in
  ""|off|minimal|low|medium|high|xhigh|max) PI_THINKING="${THINKING:-off}" ;;
  *) PI_THINKING=medium ;;
esac

# What the harness writes to stdout: a stream of events, one JSON object per line.
HARNESS_OUTPUT="agent-output.jsonl"

# Fills COMMAND with the program and arguments to start inside the wall.
harness_command() {
  # Everything pi would otherwise discover for itself is switched off: extensions,
  # skills, prompt templates, themes, the project's own instruction files (they are
  # already in the system prompt) and anything in the project's .pi folder. The one extension is visor's own, which
  # runs a reply's commands in order (pi/in-order.ts).
  COMMAND=(pi --mode json --provider ollama --model "$MODEL" --thinking "$PI_THINKING"
    --system-prompt "$(cat "$OUT/system-prompt.txt")"
    --tools "$(jq -r 'join(",")' <<< "$HARNESS_TOOLS")"
    --no-extensions -e /home/agent/.pi/agent/in-order.ts --no-skills --no-prompt-templates --no-themes
    --no-context-files --no-approve --offline
    --session-dir "$OUT/harness-log")
  # A copy of the earlier part's conversation, as a new conversation in this run's folder.
  [ -n "$FORK_SESSION" ] && COMMAND+=(--fork "$FORK_SESSION")
  COMMAND+=(-- "$(cat "$OUT/prompt.txt")")
}

# Prints the agent's closing message, from what the harness wrote to stdout.
harness_final_message() {
  # The closing message is often a one-line sign-off after the real answer, so
  # start from the last substantial one of the last three.
  jq -rs '[.[] | select(.type == "message_end" and .message.role == "assistant")
           | [.message.content[]? | select(.type == "text") | .text] | join("")
           | select(test("\\S"))] as $t
          | ($t | length) as $n
          | if $n == 0 then empty else
              ([range([$n - 3, 0] | max; $n)] | map(select(($t[.] | length) >= 400)) | last // ($n - 1)) as $i
              | $t[$i:] | join("\n\n") end' "$OUT/$HARNESS_OUTPUT"
}

# Prints what the agent last thought, if it ended on that: a last reply with no words and no call in it, as when a
# model writes its answer as a thought. An empty line if it thought nothing either; nothing if it ended in words.
harness_last_thought() {
  jq -rs '[.[] | select(.type == "message_end" and .message.role == "assistant") | [.message.content[]?]] | last // []
          | if any(.type == "toolCall" or (.type == "text" and (.text | test("\\S")))) then empty
            else map(select(.type == "thinking") | .thinking) | join("\n") end' "$OUT/$HARNESS_OUTPUT"
}
