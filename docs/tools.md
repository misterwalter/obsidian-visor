# Tools

A tool is a program for agents to use, and the scripts that check, test and
use it, all in one note in the notes' `tools/` folder (`tools.py`,
`dispatcher/tool_notes.py`). The note says where the program comes from: a
GitHub repository, flatpak apps, Ubuntu packages, or nothing at all for a tool
that is its scripts alone. Nothing for visor is kept in a repository: a
repository is only ever the program.

Visor ships starter tool notes for public programs (`examples/tools/`:
Godot), written into `tools/` once, with `Fetch` unticked: nothing is
installed until you tick it, and one you delete is not offered again.

## The note

```
## About

What the tool is for, in your own words: always first, kept as you write it.

## Settings

Repo: owner/my-tool
Branch: main
Flatpak: app = org.example.App
Apt: some-package
Display: no
Carry: .cache
Network: no

- [x] Fetch
- [ ] Update
- [ ] Delete

On this server: ...

## Guide
## Rules
## Starter
## Setup
## Self-test
## Prepare
## Check (*.json)
## Tests
## Final (*.json)
## Commands
## Files
```

`## About` and every section after `## Settings` are yours, kept exactly as you
write them: visor writes back `## Settings` alone, with `On this server:`
under it. A note written the old way, settings at the top and About at the
bottom, is read, and written back this way.

### The settings

- `Repo:` a GitHub repository with the program: `owner/name`, or `name` alone
  for one of `github_owner`'s. Visor fetches it with the server's own GitHub
  access (`github_url` in visor.conf), directly, as it clones a project and
  updates itself: the key it pushes run results with. One added to the GitHub
  account reaches every repository on it, private ones included. The commit is
  exported, with no history, as the top of the tool's folder. Left out, the
  tool has no repository.
- `Branch:` the branch it installs and follows. `main` when left out.
- `Flatpak:` the flatpak apps it runs, each a command in a run:
  `godot = org.godotengine.Godot`, several with commas; an id alone is a
  command named after its last part (`org.example.App` is `app`). One missing
  is installed from Flathub when `Network:` allows, and each is kept up to
  date (below).
- `Apt:` Ubuntu packages its programs need, fetched and unpacked into its
  folder, never installed (below).
- `Display:` `yes`: its apps get a screen to draw on, the server's Xvfb.
- `Carry:` paths kept from the version before, for its setup to start from (a
  cache it built, say).
- `Network:` what its setup may reach: `no` (the default), `vpn` (the internet
  through the VPN tunnel) or `direct` (from the server's own address).
  Installing a missing app, updating one, and fetching packages need one. It
  covers installing only: what a run may reach is its own note's to say.
- `Fetch` installs it when visor is next idle, and keeps it up to date.
- `Update` looks for a new version now, and clears.
- `Delete` deletes it from the server, every version and its mirror, and
  unticks both. The note stays. Both ticked does neither.

Visor writes back `On this server:`, what it has of the tool, and below it what
the tool gives a run: its commands, what its standing guide costs in reading
time, its rules, the step before the agent, its tests, its check, its steps
after the round, the flatpak apps it runs and whether each has a screen and is
kept up to date, the Ubuntu packages unpacked for it, and what is new since the
version before. When an install fails, the note says why: the step, how long it
ran, its exit status and what that most often means (127, a command not found;
134, a crash), and, open below, the end of what the tool printed and what the
app door saw: each app it ran then, and how that ended. When something in the
note itself is wrong, that is said under `## About`, and nothing is installed.
`VISOR.md` lists every tool under `## Tools`.

### The sections

Each section is found by its `## ` heading. A hook's code block is bash, with
these filled in (never bash's own `${...}`):

- `{tool}` the tool's folder, `/opt/tools/<name>` in every wall, so its
  scripts can also name it outright;
- `{job}` the folder it works in: a scratch folder, `/job`, for setup and the
  self-test; the run's workspace for the rest;
- for a check and the steps after a round, `{file}` the file, `{dir}` its
  folder, `{name}` its name up to the first dot;
- `{task}` a file holding the round's task, as the agent was given it,
  read-only. A tool can check what was made against what was asked, whether
  or not the agent wrote its plan down.

| Section | What visor does with it |
|---|---|
| `## Guide` | Put whole in the agent's system prompt, which a harness keeps through every summary. Its reading cost is in the note. |
| `## Rules` | A project's rules, shown to the agent, when the project has no `AGENTS.md` or `CLAUDE.md` of its own. |
| `## Starter` | `### a-file.json`, then its code block: a small file that works, for the agent to copy. |
| `## Setup` | Run once a version, with the tool's folder writable and the network `Network:` gives. |
| `## Self-test` | Run once a version, read-only, with no network. A version that fails it is never used. |
| `## Prepare` | Run on the round's files before the agent starts (and before its tests): an import, say. One that fails is said, and stops nothing. |
| `## Check (*.json)` | Run as the agent saves a file the pattern covers, and when it says it is done (below). Silent when all is well: anything it says, warnings too, is told to the agent as something to fix. A check that names no `{file}` looks at the whole workspace, once, whenever any file it covers has changed, and says nothing of a first look that finds nothing. |
| `## Tests` | The round's tests, before the agent starts and after it is done, when the project's note gives no `Tests:` of its own; then a build needs no `Tests:`, and an errand on the project runs them too. |
| `## Final (*.json)` | After the round, for each file the round made that the pattern covers: `### a step` each, in order, up to one that fails. `### Its script (shown as written)` puts what a step printed in the reply as it is; any other is shown as a check's result. Left out, a check of a file at a time is run again instead. |
| `## Commands` | `### a-name`, then its code block: a command for the agent, on its `PATH`. Its first comment line says what it does, in the note and the prompt. |
| `## Files` | `### a/path`, then its code block: a file the scripts use, at that path in the tool's folder. |

A command or file keeps its code block whole, tabs and all; its line ends are
made Unix's, as an editor on Windows can give it others, which bash cannot
read; one whose block names its language (`bash`, `sh`, `python`) and starts
with no `#!` is given one. A long script is best a command, or a file, that a
hook runs. Any other section is the owner's, and visor leaves it alone.

## Installing

Each step runs when visor is idle, as a job in the background (`python3
tools.py install SPEC`), one tool at a time:

1. Fetch the branch into a mirror, `<agent_tools>/mirrors/<name>.git`, for a
   tool with a repository.
2. When visor looks for its own updates, or `Update` is ticked, update each
   flatpak app the tool runs, as `Network:` allows.
3. A version is the repository's commit, the note's settings and scripts
   (About, Guide and Rules aside), and the commits of its flatpak apps. The
   same again, stop: it is up to date. One that failed before is not tried
   again until the branch or the note changes, or `Update` is ticked.
4. Export the commit as a plain folder, with no history, into
   `<agent_tools>/<name>/<version>-<time>.part`, and write the note's files
   beside it: its commands in `.visor/commands/`, its files at their paths, its
   starter, guide and rules, and what visor read of the note,
   `.visor/tool.json`, which every round reads.
5. Install a missing flatpak app from Flathub if `Network:` allows; fetch the
   Ubuntu packages; with `Display: yes`, check that the server has Xvfb.
6. Copy what `Carry:` lists from the version installed.
7. Run its setup in a wall, with the tool's folder writable and the network
   `Network:` gives.
8. Run its self-test in a wall, read-only, with no network.
9. Only then point `<agent_tools>/<name>/current` at it. The version before
   stays, for a round that began with it; any older one goes.

A changed guide or rule installs nothing: it is written into the version
installed, and read at the next round.

## Packages and screens

Visor runs with no root, so it installs nothing into the system.

- **`Apt:`** what a tool needs from Ubuntu is fetched with `apt-get download`,
  which needs no root, as the note's `Network:` allows: the packages named,
  and whatever they need that this server lacks, unpacked into the tool's
  folder, `.visor-apt/`, never installed. Their programs are on the `PATH` in
  every wall the tool is in, each run with its packages' libraries found. A
  program that looks for its own files at a fixed place in `/usr` does not find
  them there: that one needs to be told where they are. This works on Ubuntu,
  Pop!_OS, Debian and their kin, which have apt.
- **`Display: yes`** each flatpak app the tool runs gets a screen of its own
  each time it runs. The app door starts the server's Xvfb on the first free
  display, hands the app that display alone, and stops it when the app ends,
  so the tool's commands need not know: an app just finds a display.
  Rendering is in software (llvmpipe), with full OpenGL. Xvfb is the one
  thing visor cannot install itself: it is installed on the server once
  (`sudo apt install xvfb`), and an install of a tool that needs a screen on a
  server without it fails, saying so.

## The walls

A tool's setup, self-test, step before the agent, check, tests and steps
after the round each run in a wall of their own (`tool_wall.sh`), like the
media tools' (`media_wall.sh`): the tool's folder at `/opt/tools/<name>`,
the folder it works in, and nothing of the account's. Only that folder, and for
setup the tool's folder, can be written. There is no network, unless setup is
given some by `Network:`: then the net door is the one way out, leading only
to the internet, never to the model server, the tunnel's own proxy or the
forum, as for a run.

A flatpak app cannot start inside a wall, so it starts outside, through the
app door (`doors/app-door.py`). Inside, each app the note names is a command
(`inside/app-request`), which asks the door. The door runs the app with
`flatpak run --user --sandbox`, which drops the app's own wide permissions,
and gives it the wall's folders alone: read-only where the wall's are. Paths
are turned from the wall's into this machine's, in the arguments and in the
folder it starts in. An app with a screen is given an Xvfb of its own for the
run, and no other display of this machine's. One app runs at a time, and every
request is logged outside. An app whose caller goes away is stopped, and so is
any still running when the door closes at the end of a run: nothing a round
started outlives it.

## In a run

A note's `Tools:` line gives an agent's round the tools it names, each one
visor has installed: `Tools: my-tool`, or several, `Tools: my-tool,
other-tool`. A note with no `Tools:` line gets its project's, the line in the
project's own note; `Tools: none` gives it none. A tool visor has no note for,
or has not installed, is said in the note handed back, and nothing is
started. The dispatcher gives the runner each one's installed folder
(`--tool NAME=FOLDER`), and the runner works out what the round needs of it
from what visor read of its note (`tools.py prepare`):

- **In the agent's wall** (`wall.sh`), each tool's folder is read-only at
  `/opt/tools/<name>`, its commands first on the `PATH`, and before them its
  flatpak apps, as commands that ask the run's app door. The door gives an app
  the tools' folders, read-only, and the workspace, writable when the round is.
- **What the agent is told:** each tool's commands, a line each, its starter,
  what it checks, its own guide, whole, in the system prompt, and its rules
  when the project has none.
- **Before the agent starts,** each tool's `## Prepare` runs on the workspace,
  and then the tests, the project's own or its tools'.
- **As the agent works,** the model door looks before each request for files a
  tool's check covers that have changed, checks them in the tool's own wall,
  with the workspace at its own path, and tells the agent what the check found
  when that is not what it was last told: the problems, what a check that
  passed still said (a warning leaves the exit status alone), or that there
  are none. A small model does not run a check it is told to run; this one runs
  itself. The reply says how often it found something.
- **When the agent says it is done,** each tool's check runs once more on what
  the round made or changed. When one still finds anything, a problem or a
  warning, the round carries on in a new part, the same conversation, with what
  was found at its head and the agent told to fix it and finish only when the
  check finds nothing. Two such tries a round (`VISOR_TOOL_TRIES`); the reply
  says how many were used. This needs a harness that carries a conversation on
  (pi), and a round that writes.
- **After the round,** each file a tool's `## Final` covers that the round made
  or changed is put through its steps, the same way, and what each said goes in
  the reply, under what the tools found, beside the agent's own account: a
  check's result, open unless it passed silently; a step shown as written, its
  words as written. What a step makes, such as pages, is the round's: committed
  on a repository. Every picture, video, sound or PDF the steps make or change
  for a file is shown in the note, all of them, in order, each named after that
  file (`story.comic.json`'s `out/story/page_001.png` comes in as
  `story-page_001.png`), so two files' pages never take each other's place. A
  step that fails stops the steps after it, so a tool puts the step that makes
  what the owner wants first, and its strictest check last. An errand with no
  project loses its folder when the round ends, so each file checked is shown
  too, and kept in the notes: once, not again beside a copy the agent showed as
  it is.
