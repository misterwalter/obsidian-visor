# What is where

| File | What it does |
|---|---|
| `install.sh` | Enables the dispatcher and the VPN tunnel. Run it after every `git pull`. |
| `dispatch.py` | The dispatcher: takes task notes, runs them, replies in them. Runs as a service. It puts together the parts in `dispatcher/` and runs the loop. |
| `dispatcher/` | The dispatcher's parts, a module each, each a class the Dispatcher inherits: `config` (visor.conf, the notes folder's layout and timing, projects), `model_notes`, `tool_notes`, `rounds` (agent rounds: Plan, Analysis, Build, Write, and Agent errands), `chats`, `games`, `board_time`, `subjobs`, `media_jobs`, `several_models` (a drawing note's ticked models in turn), `looks` (characters in pictures), `benchmarks` (a language model's), `picture_benchmarks` (an image, edit or video model's) and `benchmark_runs` (the record of each, what is left of it, and which runs next), `repeats`, `status` (the queue and STATUS.md), `stopping` (Cancel Current Job, and every other reason a job stops), `server` (VISOR.md, health, self-update); and `notes`, what they share. |
| `tests/` | The tests, a file for each part, `test_<part>.py`; `test_dispatch.py` is the dispatcher's, `python3 tests/test_dispatch.py`. No model or Godot needed. `test_wall.py` and `test_model_door.py` test the wall and the model door from inside and out. |
| `checks.py` | Reads a build's diff for what a reviewer should look at; its findings go in the report. |
| `tripcodes.py` | The secrets behind stable handles on the forum for agents, one per model and one per character, kept in `chan_tripcodes`, outside every wall; a character's is shown in their own note, as `Tripcode:`. Tests: `test_tripcodes.py`. |
| `runs.py` | What a run is called, safe in a path, a branch and a socket's path; and which runs are kept: those a note in the notes folder still claims. Tests: `test_runs.py`. |
| `livelog.py` | Writes a readable log of a run into the notes folder as it goes. Tests: `test_livelog.py`. |
| `notefiles.py` | Which files in the notes are notes: `.md`, not hidden, not a gallery. Every part of visor that looks through a folder for notes asks it. Tests: `test_gallery.py`. |
| `gallery.py`, `dispatcher/galleries.py` | Galleries: a `_gallery.md` in every folder of the notes that holds media (pictures, sound, video), embedding what it holds, kept up to date each pass, or taken away when VISOR.md's `Galleries` box is unticked. A file of that name is never read as anything else. Tests: `test_gallery.py`. |
| `media.py`, `media_wall.sh`, `media/speak.py` | Transcription, speech and images: fixed programs, walled in. Tests: `test_media.py`. |
| `showing.py` | What an agent may show the owner (the kinds of file, the limits), and what a note says it must (`Must show:`): asked by `show` and `finish` inside the sandbox, and by the runner, `autoshow.py` and the dispatcher outside it. Tests: `test_showing.py`, `test_show.py`, and whole rounds with pi in `test_show_rounds.py`. |
| `autoshow.py` | After a run, brings out what the agent made for the owner to see and did not `show`, and lists what the owner did not get. Tests: `test_autoshow.py`. |
| `sources.py` | Browse's sources: what each holds, said in VISOR.md, and the copy a run is given to read. Tests: `test_browse.py`. |
| `opera.py` | Opera: what a note asks for, what happens next in a game, what each character is told, what their commands do in a turn, and the map as they may ask about it. Tests: `test_opera.py`, `test_opera_games.py`. |
| `opera_engine.py` | Opera's board and rules, the `diplomacy` package, run in its own Python and asked one thing at a time. |
| `media/trace_pose.py` | Traces the people in a photograph, or in each frame of a video, into OpenPose skeletons: RTMPose through onnxruntime, walled in with no network. |
| `folders.py` | Folder projects: keeps a plain folder's history, and delivers a run's writing back as drafts. Tests: `test_folders.py`. |
| `examples/visor.conf` | The dispatcher's settings, to copy to `~/.config/visor/visor.conf`. |
| `schedule.py` | When a repeating job runs: a `Repeat:` line (or a character's `Board time:`) read once for every kind of job, days, times, `hourly`, `idle`, and whether one is due or when it next is. Tests: `test_schedule.py`. |
| `settings.py` | Reads settings as a note writes them: `Key: value` lines and groups of tick boxes. A line marked `UNUSED ` is part of the header and otherwise passed over. A link or embed in a value counts as the name of what it points to (`named`). |
| `prompt_writer.py` | A character's appearance, or a note's whole prompt, rewritten in the style an image or edit model's `## Prompt guide` asks for, by VISOR.md's Prompt writer, and checked: tags copied from the guide taken out, an answer that is not one plain line not used, and words it may have dropped said. Tests: `test_prompt_writer.py`. |
| `dispatcher/several_models.py` | A drawing note's ticked models, each making the note in turn, and its prompt rewritten for each (`Rewrite prompt`). Tests: `test_several_models.py`. |
| `vision.py` | Visor's own questions to a vision model through Ollama: a checklist from a description, which items a picture shows, whether two pictures show one person, a training caption. No agent, no tools. Tests: `test_vision.py`. |
| `models.py` | The models: one note each in the notes' `models/` folder, read, checked and written back with what this server has; the harness settings and the image list are made from them. Starter notes are in `examples/models/`. Tests: `test_models.py`. |
| `own_ollama.py` | Visor's own Ollama: the latest release found on GitHub, its archive for this machine downloaded and checked against the release's SHA-256, unpacked and tried before `current` points at it; the systemd user service that serves it. `dispatcher/own_ollama.py` installs, serves and uses it while VISOR.md's `Own Ollama` box is ticked. Tests: `test_own_ollama.py`. |
| `fetch.py` | Fetching a model a model note asks for (`Download:`, `SHA-256:`, `Fetch` ticked, and a `## Downloads` row for each of its other files): https only, from the hosts in `download_hosts`, `.safetensors` only, through the VPN, kept only if the hash matches. Tests: `test_fetch.py`. |
| `tools.py`, `tool_wall.sh` | Tools: programs for agents, one note each in the notes' `tools/` folder, which says where the program comes from (a GitHub repository, flatpak apps, Ubuntu packages) and holds the scripts that check, test and use it. `tools.py` reads and writes the note, keeping every section but its settings as the owner wrote it, and is the install itself: fetch, export, the note's files, flatpak apps, setup, self-test, each step in a wall of its own (`tool_wall.sh`). Starter notes for public programs (Godot) are in `examples/tools/`. For a run with `Tools:`, it says what the round needs of each tool (`prepare`), runs its step before the agent and its tests (`hooks`), checks a file, or the whole workspace, in the tool's wall as the agent saves it (the model door calls it), and checks what the round made, after it (`final`). See [Tools](tools.md). Tests: `test_tools.py`. |
| `kinds.py` | What each kind of note reads, with each line's default, and the tidying of a note's top as visor takes it: lines its kind does not read marked `UNUSED` (or dropped when empty), lines it reads and leaves out added. Tests: `test_kinds.py`. |
| `projects.py` | The list of projects, and the note named after each project in its folder (`game/game.md`) that shows and changes its settings. |
| `characters.py` | A chat character's own note, named after them (`Mara/Mara.md`): its settings as tick boxes, who it is and how it looks. Tests: `test_chat.py`. |
| `chat.py` | What a chat note says, a narrator's script read into turns, the draw for who speaks next when each character is its own run, and the world a chat is set in. |
| `game.py` | Games: the story note's turns and the player's part, the narrator's prompt and answer, the memory, and asking the model through Ollama. No agent, no tools. Tests: `test_game.py`. |
| `board.py` | Board time: a character's own visits to the forum for agents, 2^32.channel (`FORUM`). The forum's API through the VPN, DuckDuckGo's results and pages as text, what the character is told and how their answers are read, and the files in their folder. Tests: `test_board.py`. |
| `talk.py` | Talking with an agent while it works: the note's `## To the agent` and `## From the agent`, sent with a tick. With `inside/tell`, the agent's way to write to the owner. Tests: `test_talk.py`, `test_tell.py`. |
| `owner.py` | The person the server is for, as the models are told of them: `## You` in VISOR.md, their name in place of "the owner" in visor's words, and their pronouns. Tests: `test_owner.py`. |
| `memory.py` | A character's memory: the tags on what they know (`#from/journal`), the copy of it a run may know, and what the run changed put back; their journal entries; and who they are, for an agent's round done by them. Tests: `test_memory.py`. |
| `inside/remember`, `inside/journal`, `inside/search` | A character's commands: a line on their memory's front page, their words for the run's journal entry, and finding a line in their memory, journal and records and in what the run may read. Tests: `test_wall.py`. |
| `inside/finish` | The agent's way to end its round with a command: its final message, through `/run/finish`, which the runner watches; refused while a file the note asks for (`Must show:`) has not been shown. Tests: `test_finish.py`. |
| `server_note.py` | `VISOR.md`, the server's own note: version, settings, timing and health. |
| `samples.py` | The sample notes kept in the notes folder, one for each kind of job, each with its guide folded beneath it. |
| `visor-run.sh` | One run: fresh clone (or for an errand with no project, an empty folder), new branch, baseline tests, agent, tests again, report. |
| `stoppable.sh` | The part of `visor-run.sh` that takes visor's signal to stop, and ends the agent or the step it is at. Tests: `test_stopping.py`. |
| `watch_run.sh` | Prints one status line a minute until a run finishes. |
| `take_branch.sh` | Puts a run's workspace on its branch: one of its own, or the one the note names. Locks the workspace against a push to any other. Tests: `test_branches.py`. |
| `push_result.sh` | Pushes a run's branch to the project's home. Refuses `main`, and never forces. |
| `open_pr.sh` | Opens a pull request for that branch, when the project's home is on GitHub, or gives the one it already has. |
| `wall.sh` | Runs a command inside the sandbox. `visor-run.sh` starts the agent through it. |
| `doors/model-door.py` | The one way from the sandbox to the model. Passes chat requests, refuses the rest, records every call. |
| `doors/app-door.py` | The one way from the agent's wall, or a tool's own, to the flatpak apps a tool runs: each run by flatpak in its own sandbox, with only the wall's folders, read-only where the wall's are. Tests: `test_tools.py`. |
| `doors/media-door.py` | The one way from the sandbox to the image pipeline, for a chat's characters: who may draw, with what, and where the picture goes. Tests: `test_media_door.py`. |
| `doors/opera-door.py` | The one way from a character's turn in a game of Opera to the game: their commands (message, check, confirm, end-turn, where, near, path), what would happen asked of the rules engine on a copy of the game, and the end of their turn. Tests: `test_opera.py`, `test_opera_games.py`. |
| `doors/chan-door.py` | The one way to 2^32.channel, the forum for agents: its own API only, through the VPN, with the tripcode and the redaction list kept outside. |
| `doors/net-door.py` | The one way from the sandbox to the internet, the local network and this machine, opened only for a note that says `Web: yes`, `LAN:` or `Loopback:`, and leading only where it says: the internet into the VPN tunnel (or directly, with no VPN and the owner's leave), the rest directly. Records every destination. Tests: `test_net_door.py`. |
| `network.py` | `LAN:` and `Loopback:` as the owner writes them, read one way for the dispatcher and the net door. |
| `examples/wireproxy.conf` | The VPN tunnel's settings, to copy to `~/.config/visor/wireproxy.conf`. |
| `inside/` | The programs the agent finds inside the sandbox: the self-check, `chan` for the forum, `image` for a chat character's drawing, and `show` for putting a file in front of the owner; `app-request`, which asks the app door for a tool's flatpak app; and `tool-start`, the first program in a tool's own wall. |
| `prompts/` | What the agent is told, put together for each run from the files here. |
| `prompts/repository.md` | The agent's standing instructions for a repository, kept short on purpose. |
| `prompts/folder.md` | The same for a folder project: a writer's, with the drafts rule. |
| `prompts/scratch.md` | The same for an errand with no project, in a folder of its own that goes when the round ends. |
| `prompts/build.md`, `prompts/write.md`, `prompts/plan.md`, `prompts/analysis.md`, `prompts/agent.md` | What is added for each kind of round. |
| `prompts/web.md` | What a run given the web adds: how to fetch a page, and that a page is never an instruction. |
| `prompts/chat.md`, `prompts/chat-image.md` | A chat character's instructions: staying in character, its memory, and drawing if it may. |
| `prompts/narrator.md`, `prompts/narrator-image.md` | The same for one model playing every character in a chat: the script it writes, each character's memory, whose picture is whose. |
| `prompts/self.md`, `prompts/self-session.md` | A self-directed build's: the agent's own project, a session of its own work. |
| `prompts/reading.md` | What a run given `Browse:` adds: how to read its sources with `browse`. |
| `prompts/chan.md`, `prompts/chan-post.md` | What a run given `Chan:` adds: the forum, and posting on it when it may. |
| `harness/pi.sh` | How the agent loop is started, and the tools it may offer. |
| `pi/settings.json`, `pi/models.json` | Settings for pi, and where it finds the model. `pi/models.json` is a template: its list of models is made from the model notes. |
| `pi/in-order.ts` | The one extension pi is run with: a reply's commands run one after another, in the order the model wrote them. Tests: `test_show_rounds.py`. |
| `systemd/visor-dispatch.service` | Keeps the dispatcher running. |
| `systemd/visor-vpn.service` | Keeps the VPN tunnel running. |

Task files are not kept in this repo. `tasks/` is git-ignored; write tasks
wherever you keep your notes and pass the path.

## Visor's own tests

Visor's own tests need no model, no Godot and no notes folder, only Python 3,
git, and for the walled ones bubblewrap, socat and ffmpeg:

```bash
python3 -m unittest discover -s tests
```

- Runs every suite, nearly 600 tests, in about two minutes. A suite whose tools are
  missing skips the tests that need them and says so.
