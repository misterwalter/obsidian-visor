# Why it is set up this way

A CPU-only machine reads a prompt at 30 to 50 tokens a second, so every token
the harness spends on itself is paid for in minutes, on every run.

| First request | Tokens | Wait before work starts |
|---|---|---|
| Harness defaults | 19,870 | about 11 minutes |
| This setup, a project's rules included | about 8,200 | 3 to 5 minutes |

With the defaults and a 32K context, the agent ran out of room after reading
three files, and the first run failed for that reason.

- **Own system prompt** in place of the built-in one, holding every standing
  instruction: how to work, the test commands, and the project's own rules from
  its `AGENTS.md` or `CLAUDE.md`. The harness keeps the system prompt whole when
  it summarises a long conversation. The first message does not survive a
  summary, and an agent that had lost its test command went looking for its
  test program across the system.
- **The task at the end of the system prompt,** under `# Your task`, whole and
  as given (`task.txt` in the run's results), with what an earlier part or the
  discussion with the owner adds. The first message only points to it. An agent
  whose task had gone in a summary spent hours redoing its last steps, with no
  idea it was done. A chat is the exception: its conversation is its task.
- **Three or four tools:** a build, writing or chat round has bash, read, edit
  and write; a plan or analysis round bash, read and ls. pi's own grep and find
  are left out: they need ripgrep and fd, which are not installed, and the
  shell's grep and find do the same work. The list is in `harness/pi.sh`. A guard checks the first request of every run and
  stops the run if the harness offered anything else, which a harness update
  could cause.
- **Nothing discovered from the project.** pi runs with its extensions, skills
  and project settings switched off: an agent loop that starts whatever a
  project names would be downloading and running a package nobody approved. The
  one extension it is given is visor's own, `pi/in-order.ts`.
- **A reply's commands in order.** pi runs all the tool calls of one reply at the
  same time; `pi/in-order.ts` has them run one after another. A model that made a
  file, showed it and finished in one reply lost the file. Under a pi that no
  longer has what the extension uses, it says so in the run's `agent.err` and
  the commands run as pi runs them.
- **Usage reporting off.** The harness's own web tools are among those
  excluded: a run given the web fetches pages with `curl`, through the net door.
- **Tool output truncated** at 16,000 characters, so one large file cannot fill
  the context.
- **No cap on the length of one reply.** pi gives up after 5 minutes of silence
  unless `httpIdleTimeoutMs` is 0, and the model is silent while it reads a prompt.
- **Memory watch.** The model leaves about 5 GB of a 62 GB machine free. The
  runner logs memory every minute and stops a run that swaps hard for three
  minutes.

## When the harness summarises

A harness summarises the conversation when it nears the end of the context
window, and on this hardware one summary costs 25 to 40 minutes.

In pi the point is a setting: it summarises when the context passes the window
less `compaction.reserveTokens`, 16,384 as set here (`pi/settings.json`). The
window is the model's context length as Ollama loads it, its `num_ctx` but no
more than its weights were trained for, which the runner asks of Ollama at the
start of each run and writes into that run's copy of pi's list of models. With
a window of 65,536, pi summarises at 49,152 tokens. After a summary the
conversation starts again at about 22,000 tokens (the instructions and tools,
the summary, and the latest 12,000 tokens kept, `compaction.keepRecentTokens`),
so a window much under 45,000 summarises after nearly every reply, and the agent
does little else. What a model thought stays in the conversation too, so one that
thinks a lot comes to its summaries sooner.

A reply may be as long as what is left of the window (`maxTokens` is the window's
length in that same copy of the list, and pi asks for no more than fits). One
that is cut short all the same is asked for again, once, after a summary. Read
the settings again after a harness upgrade.
