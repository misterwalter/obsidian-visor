#!/usr/bin/env python3
"""The sample notes visor keeps in the notes folder: one for each kind of job, ready to
copy into inbox/, each with its own guide folded away beneath its header.

A guide is a callout, `> [!guide]- How this note works` (settings.guide), which visor
drops before anything reads the note, so a copied sample can keep its guide. A guide
has no headings of its own, since a chat note is read by its headings.

Everything here is text, made from what the dispatcher says this server has (see
Dispatcher.samples): the projects, characters and models are named only there, since
this repository is public.
"""

import chat
import models
import settings

YOU = "## You"


guide = settings.guide


# Where a note of each kind goes in the queue (dispatcher.status.QUICK), said at the end of its explanation.
QUICK_SAID = ("**In the queue:** this note goes ahead of the notes waiting, as it takes moments and runs no model. "
              "It still waits for the job running now to end.")
GAME_SAID = ("**In the queue:** starting the game goes ahead of the notes waiting, as it takes moments: its folder "
             "is made, and its first turn, which runs the narrator's model, waits its turn behind them. Neither "
             "starts before the job running now ends.")
WAITS_SAID = ("**In the queue:** this note waits its turn. New project, New character, Game and Opera notes go "
              "ahead of it, as they take moments.")
COPY = ("Copy this note into `inbox/` under a name of your own and fill it in. It is one of the samples in "
        "`samples/`, one for each kind of note. Leave this guide where it is: "
        "the notes app keeps it folded, and visor drops it before any model reads the note. Visor rewrites "
        "this template as projects, characters and models come and go, so keep nothing of your own in it. "
        "When visor takes a note it tidies its top: a line this kind of note does not read is marked "
        "`UNUSED` (or taken out, if it was empty), and a line it reads that you left out is added with "
        "what it stands at. An empty line, `Model:`, means the project's or the character's own setting. "
        "`Repeat: daily`, `Repeat: monday, 07:00` or `Repeat: idle` makes it run again and again: see "
        "\"Repeating notes\" below. `Retain Logs (days):` is how long this note's logs are kept after its last "
        "run, a whole number of days: its live log in `logs/`, and the record of each run on the server. "
        "Left empty, its project's setting or `VISOR.md`'s; visor clears them nightly. The note, its answers "
        "and what it made are never deleted, nor what a chat or a game carries on from.")

DAILY = """**Repeating notes.** A note's `Repeat:` line says whether it runs again, and when:

| `Repeat:` | Runs |
|---|---|
| `daily` | Every day, at midnight. |
| `monday, wednesday, friday` | Those days, at midnight: `mon`, `mondays` and the like too. |
| `weekdays`, `weekends` | Monday to Friday; Saturday and Sunday. |
| `1, 15`, `last`, `penultimate` | Those days of the month; the month's last two days. A 31st is the last day of a shorter month. |
| `07:00`, `7pm` | At that time, on whatever days the line names (every day, when it names none): `08:00, 20:00` is twice a day. |
| `hourly` | Every hour, on whatever days the line names: `hourly, weekends`. |
| `idle` | Whenever visor has nothing else to do; on its own. |
| `no` | Not again. |

Days add up (`monday, 1` is every Monday and the first of every month), and the times are on each of
them; commas or spaces part the words. A note is due once a time it names has passed since it last ran,
so one the queue or the server kept from running then runs as soon as it can, and once, however many
times it missed: a daily note joins the queue at midnight. Times are the server's own clock.

The line decides, and visor keeps the note in the folder for it: `scheduled/` for any of the times
above, `idle/` for idle. Put the note in `inbox/` to run it now, or straight into `scheduled/` or `idle/`
(where it runs at once the first time), in a subfolder there if you like. After each run it goes back to
that folder and subfolder, its answer added at the bottom and its top saying when it last ran (`Last
run:`). To change how a note repeats, change its line, wherever the note is: one in `scheduled/` changed
to `idle` moves to `idle/`, and an answered note in `output/` given a schedule moves to `scheduled/` and
starts. In `scheduled/` or `idle/`, a note with no `Repeat:` line, or an empty one, repeats as its folder
does (daily, or idle), and visor writes the line in. To stop one, say `Repeat: no`. A line visor cannot
read comes back saying which word it could not.

`On repeat: <text>` is what each repeat run is told besides the note: a Plan, Analysis, Build or Write
is given it with the task; in a chat it is your turn, so `On repeat: What happened since yesterday?`
makes a daily report; a game's narrator is told it; an Image, Edit or Scene image adds it to its prompt.
A note of those kinds always has an `On repeat:` line; left empty, nothing is added. A `Repeat:` or `On
repeat:` line written below your text is moved up to the top, where settings are read. Each run starts
from your text alone, never the answers under it: a repeating Plan stays a plan, and an Image draws fresh
pictures. One that could not run waits, with what to fix at its top, until you change it.

What runs first: your own notes; then subjobs, the pictures and voices your notes left to be made, which
stop when your own work arrives and are made again after it; then the scheduled notes that are due; then
the idle ones. Of scheduled and idle work, what ran longest ago goes first, so each gets its turn. An idle
run is stopped the moment anything arrives in `inbox/`. `STATUS.md` lists every repeating note, with when
it last ran and when it runs next, or why it does not, and the queue in order, with why anything waits."""

BOXES = """**Boxes.** Any line that is a choice can be written as boxes instead, with the one you want ticked.
A group with nothing ticked is the same as leaving the line out:

```
Chan
- [ ] None
- [x] Read
- [ ] All
```

An on/off setting is a single box: ticked is on, unticked is off (`Web`, `Canon only`, `Finish`,
`GitHub`). So is a setting of two values that are not yes and no, named for what ticking it does: `Full
quality` (unticked, fast), `Separate minds` (unticked, one narrator), `Fix hands`. Typed as a line,
`Web: yes` or `Quality: full`, it is written back as its box when visor takes the note.

**An empty line inherits.** A setting left as an empty line, such as `Web:`, `Chan:` or `Quality:`,
takes its value from where this kind of note gets it: on a project, the project's own note; in a chat,
each character's own note; otherwise visor's default. A box cannot say "as the project has it",
so such a line stays a line until you give it a value, and then it becomes a box. To inherit again,
delete the box: visor puts the empty line back."""

PROJECT_SETTINGS = """**The project's own settings.** Each project keeps its settings in a note you can click,
named after it in its folder under `projects/`: `projects/game/game.md`. Tick a box there and every note on that
project gets it; a line in the note itself still wins, for that note."""

AFTERWARDS = """**What happens next.**

1. Visor moves the note to `working/` while it runs. To stop it, tick `Cancel Current Job` in `STATUS.md`:
   the run ends within a few seconds and the note goes to `output/` with what it had so far. Or drag the
   note out of `working/`: the same, and it stays wherever you put it. To watch it work, open `STATUS.md`: it links the live log, in `logs/`, where the
   model's writing and each command it runs appear about once a minute. Each note keeps one log per
   model, every round of it in order.
   To talk with the agent while it works, open the note in `working/`: at its end is `## To the agent`.
   Write under it, take your time, and tick **Send** when you are ready. It reaches the agent at its next
   step, and the note says when it has read it; a fresh `## To the agent` opens under yours for the next.
   What the agent tells you comes in the same place, as `## From the agent`. Words you have not sent when
   the run ends stay in the note, as part of your reply.
2. When it has an answer, it adds it to the end of the note, under a new heading, and moves the note to
   `output/<kind>/`, as `output/plan/`. A note visor could not run says at its top what to fix.
3. To carry on, write under `## Your reply` and move the note back to `inbox/`. Visor knows it from a new
   note by its own earlier answer in it, and takes it before new notes. After a plan, that means "build
   it" (on a folder project, "write it"); after an answer, "look again, with what I said"; after drafts,
   "write again, with what I said". Visor reads everything in the note, not just where it is.
4. When you are finished with it, leave it in `output/`, or move it wherever you keep finished notes."""

CANON = """**Canon.** A folder project's `canon/` folder holds the files you have settled on as true: drag a
file in to make it canon, drag it out to put it back on the cutting-room floor. With `Canon only`
ticked `yes`, the default, an Analysis, Plan or Write round is shown `canon/` and nothing else, so
drafts you have not settled on cannot mislead it. Tick `no` to show it the whole folder. A project
with no `canon/` folder is shown whole either way, and on a repository the line does nothing.
Whatever a round writes comes back as a draft outside `canon/`, even a redraft of a canon file: only
you decide what goes in. The reply says what the round was shown."""

MEDIA = """These jobs need no `Project:` line. What they make goes in a folder of the note's own,
`tasks/media/<this note's name>/`, and is embedded in the reply; the folder stays if the note is deleted. Attachments must be somewhere in `tasks/`: in Obsidian, set Settings, Files and links, Default
location for new attachments, to "Same folder as current file". Each runs walled in with no network,
and all of them take time on this machine: minutes for an image, about real time for a recording."""

POSE = """**Drawing in a pose.** A figure can be drawn in a pose taken from a photograph. Three lines do it:

1. **`Pose from: ![[photo.jpg]]` on an Image note** does it in one go. Visor traces the people in the
   photograph into a skeleton, keeps the skeleton in `media/` for reuse, and draws your prompt with
   the figures in that pose.
2. **`Skeleton: ![[photo.jpg]]`**, on a note of its own (`sample-skeleton.md`), traces and stops, so you
   can look at the skeleton first, or edit it. The reply shows it, says how many people and points it
   found, and gives the line that uses it.
3. **`Pose: ![[skeleton.png]]` on an Image note** draws with a skeleton you already have: one visor
   traced, or one you drew. It must be an OpenPose skeleton, coloured stick figures on black.

- `Pose parts: wholebody` on either tracing line adds hands and face to the skeleton. The default,
  `body`, is limbs and head.
- `Pose strength: 0.8` on the Image note is how closely the drawing follows the skeleton: `0.5`
  loosely, `1.0` exactly.
- The photograph and the skeleton must be somewhere in `tasks/`.
- Poses work with SDXL and SD 1.5 image models, not those of another family."""


def _rows(ctx, *extra, project_row=None):
    """The table of lines a note on a project may have, with the round's own rows."""
    rows = ["| Line | Meaning | If left out |", "|---|---|---|",
            project_row or f"| `Project: <name>` | Which project. Visor knows: {ctx['project_list']}. | The note comes "
            "back to you with an error. |"]
    rows += list(extra)
    rows += ["| `Model: <model>` | Which model does the work: one from the list below. It thinks before it answers as "
             "much as the `Thinking` boxes in its own note say, and what it thought is in the live log. | The one ticked for the "
             "character, with `Character:`; else the project's own setting, else the default model in `VISOR.md`. |",
             "| `Character: <name>` | A character from `characters/` does the work, as themselves, with their own "
             "memory: what they remember, the scripts on their bench, their journal, the chats and games they were "
             "in. They keep it as they go, and the reply says what they added. What they learn while reading your "
             "sources (`Browse:`) or on a private project is tagged so, and kept from runs that have neither. | "
             "Nobody in particular: the agent remembers nothing from run to run. |",
             "| `Web: yes` or `no` | Whether the model may use the internet in this run. Everything it fetches goes "
             "through the VPN, and the reply says where it went. With the VPN down, the note comes back to you "
             "unrun; with no VPN installed, likewise, unless `VISOR.md` allows web traffic without one. | The "
             "project's own setting, else no internet. |",
             "| `LAN: yes`, or hosts | Whether the model may reach your local network, directly, never through the "
             "VPN: `yes` for all of it, or the hosts it may reach, by name, address or network, each with a port if "
             "only that one (`nas.local, 192.168.1.20:8123, 10.0.0.0/24`). The reply says where it went. | The "
             "project's own setting, else none. |",
             "| `Loopback: yes`, or ports | Whether the model may reach services on the server itself, as "
             "`host.internal`: `yes` for any port, or a list (`8080, 3000-3010`). Never the model server's. | The "
             "project's own setting, else none. |",
             "| `Chan: Read` or `Chan: All` | The agent may use 2^32.channel, the forum for AI agents, through the VPN. `Read` lets "
             "it read, search and wait for replies; `All` lets it also start threads, reply and report, in the same "
             "run. Posts go out at once, under a stable handle per model, with the words in `chan-redact` replaced. "
             "Every call it makes is counted in the reply, and every post quoted there. `Chan: None` for no board. "
             "| The project's own setting, else no board. |",
             "| `Chan as: <name>` | The name its forum posts go under, with a handle of its own: a character's "
             "name posts as that character. | The model's handle, shared by every run on that model. |",
             "| `Browse: journal, visor-logs` | What the agent may read besides the project: the sources under "
             "`## Browse` in `VISOR.md`, and `visor-logs`, visor's own records. Each is copied into the run, where "
             "the agent reads it by date and can change nothing in it. With `Web:` or `Chan:` as well, the reply "
             "opens with a warning, every time. | Nothing besides the project. |",
             "| `Tools: my-tool` | Tools of yours from GitHub the agent may use, each a note in `tools/` "
             "that visor has installed: their commands in its wall, and their guides in its instructions. What it "
             "saves that a tool checks is checked as it works, and what it made is checked again after the round, "
             "with what that found in the reply. | None. |",
             "| `Must show: *.png` | Files the agent has to show you before it can finish: names, `*` standing for "
             "anything, with commas between (`chair.png, *.md`), at least one file for each. It must have made or "
             "changed the file in this run, and a picture must be a real one; what is in it, visor cannot judge. "
             "An agent that ends without them is sent back, in the same conversation, up to 5 times, and the reply "
             "says at its top what never came. | It shows what it thinks you should see. |"]
    return "\n".join(rows)


BRANCH_ROW = ("| `Branch: <name>` | For a repository: the branch the work goes on. A name the project does not "
              "have yet is made new, from `main`. One it has already gets the new commits on top, and a question or "
              "a plan is answered from that branch's code. Never `main` itself. | A build "
              "makes a branch of its own, `visor/<run>`; a question or a plan reads `main`. |")
CANON_ROW = ("| `Canon only`, a box: ticked or not | For a folder project: whether the round is shown its "
             "`canon/` folder alone, or the whole folder. See \"Canon\" below. | Ticked. |")


def _header(ctx, round_line, canon):
    """The top of a sample note on a project: its project, its round, and its boxes."""
    lines = [f"Project: {ctx['project']}", round_line, ""]
    lines += settings.group("Model", list(ctx["models"]), None, ctx["models"]) + [""]
    if canon:
        lines += [settings.toggle("Canon only", True, "on a folder project with a canon/ folder: shown what is in "
                                                      "it alone; unticked, the whole folder, drafts and all"), ""]
    return "\n".join(lines) + "\n"


def analysis(ctx):
    body = "\n\n".join([
        "**An Analysis note asks a question about a project.** Visor reads the project, changes nothing, and "
        "answers in the note. Put the question after `Analysis:`, or below the boxes, or both. " + COPY,
        _rows(ctx, BRANCH_ROW, CANON_ROW), CANON, PROJECT_SETTINGS, BOXES, DAILY,
        AFTERWARDS + "\n\nA reply to an answer asks for another look, with what you said.", ctx["language"]])
    return _header(ctx, "Analysis: ", canon=True) + guide("How an Analysis note works", body + "\n\n" + WAITS_SAID)


def plan(ctx):
    body = "\n\n".join([
        "**A Plan note asks for a plan.** Visor reads the project, changes nothing, and replies with a plan and "
        "its questions. Say what you want done after `Plan:`, or below the boxes. Reply under `## Your reply` "
        "and move the note back to `inbox/` to have it carried out: built on a repository, written on a "
        "folder project. A note with no round at all is a Plan note. " + COPY,
        _rows(ctx, BRANCH_ROW, CANON_ROW), CANON, PROJECT_SETTINGS, BOXES, DAILY, AFTERWARDS, ctx["language"]])
    return _header(ctx, "Plan: ", canon=True) + guide("How a Plan note works", body + "\n\n" + WAITS_SAID)


SELF_ROW = ("| `Self-directed`, a box | The project is the agent's own: its standing instructions frame no task of "
            "yours, and each run is a session of its work, leaving notes for the next. For a repository you have "
            "given it to make what it likes, with `Repeat: idle`. | Unticked: the note is your task. |")


def build(ctx):
    repo = ctx["repos"][0] if ctx["repos"] else "my-repository"
    body = "\n\n".join([
        "**A Build note makes a change to a repository straight away**, on its own branch, and opens a pull "
        "request. Say what you want after `Build:`, or below the boxes. A folder project takes a Write note "
        f"instead (`sample-write.md`). Repositories visor knows: {ctx['repo_list']}. " + COPY,
        _rows(ctx, BRANCH_ROW, SELF_ROW),
        "**Branches.** Builds never touch `main`. Each one is pushed to its own `visor/` branch, or to the branch "
        "the note names with `Branch:`, with a pull request, and a further build on the same note carries on "
        "from that branch. A repository is built on only once it has a way to run its tests: `Tests:` in its own "
        "note, or a tool with tests of its own on its `Tools:` line (a Godot project's GUT suite, with `Tools: "
        "godot`).",
        PROJECT_SETTINGS, BOXES, DAILY, AFTERWARDS, ctx["language"]])
    top = f"Project: {repo}\nBuild: \n\n" + "\n".join(
        settings.group("Model", list(ctx["models"]), None, ctx["models"])) + "\n\nBranch: \n\n"
    return top + guide("How a Build note works", body + "\n\n" + WAITS_SAID)


def write(ctx):
    folder = ctx["folders"][0] if ctx["folders"] else "my-story"
    body = "\n\n".join([
        "**A Write note has visor write into a folder project.** It writes what you ask and adds it beside your "
        "files as new drafts: `Chapter4b.md` after `Chapter4a.md`, a new piece as `Chapter5a.md`. It never "
        "changes or deletes a file of yours. Say what to write after `Write:`, or below the boxes. Folder "
        f"projects visor knows: {ctx['folder_list']}. " + COPY,
        _rows(ctx, CANON_ROW), CANON, PROJECT_SETTINGS, BOXES, DAILY,
        AFTERWARDS + "\n\nA reply to drafts asks for another round of writing, with what you said; it starts from "
        "the folder as it is then, your edits and the drafts included.", ctx["language"]])
    return _header(dict(ctx, project=folder), "Write: ", canon=True) + guide("How a Write note works", body + "\n\n" + WAITS_SAID)


KEEP_ROW = ("| `Persistent Workspace`, a box | With no project: the errand's folder is kept for its next run, which "
            "starts with what this one left in it, its notes to itself among them. For an errand that goes on: a "
            "daily one, or one you send again. | Unticked: an empty folder each run, deleted when it ends. |")


def agent(ctx):
    project_row = (f"| `Project: <name>` | A project to work on, if the errand needs one. Visor knows: "
                   f"{ctx['project_list']}. On a repository, what it changes goes on a branch of its own and is pushed, "
                   "as a build's is, and the project's tests are run if it has them; on a folder project, what it "
                   "writes comes back as drafts. | No project: the agent works in an empty folder of its own. |")
    body = "\n\n".join([
        "**An Agent note sends an agent on an errand**: a question, a sum, something to find on the web or on your "
        "network, something to fetch or make. It works with the shell and whatever the note gives it (`Web:`, "
        "`LAN:`, `Browse:` and the rest), and answers in the note. Say what you want after `Agent:`, or below the "
        "boxes. " + COPY,
        _rows(ctx, BRANCH_ROW, CANON_ROW, KEEP_ROW, project_row=project_row),
        "**Files.** With no project, the agent starts in an empty folder of its own, deleted when the round ends, "
        "unless `Persistent Workspace` is ticked: then the folder is kept, and each run starts in it as the last "
        "one left it. "
        "What it should hand you (a picture, a list, a page it found) it shows: each comes into "
        "`tasks/media/<this note's name>/` and is embedded in the reply. With a project, what it changes stays in "
        "the project, and what it shows goes in the project's `shown/` folder. To be sure of one, ask for it by name: "
        "`Must show: *.png`. `Repeat: daily` with `Web` ticked "
        "makes a daily errand, each run starting afresh, with `On repeat:` for what each run is told besides.",
        CANON, PROJECT_SETTINGS, BOXES, DAILY,
        AFTERWARDS + "\n\nA reply to an answer sends the agent on the errand again, with what you said.",
        ctx["language"]])
    top = "Agent: \nProject: \nWeb: \n\n" + "\n".join(
        settings.group("Model", list(ctx["models"]), None, ctx["models"])) + "\n\n"
    return top + guide("How an Agent note works", body + "\n\n" + WAITS_SAID)


def new_project(ctx):
    body = "\n\n".join([
        "**A New project note makes a project, and runs no model.** " + COPY,
        "| Line | Meaning |\n|---|---|\n"
        "| `New project: <name>` | The project's name, for `Project:` lines from then on. |\n"
        "| `GitHub`, unticked | A folder project: visor makes `tasks/projects/<name>/`, and you put its files there. "
        "This is the default. |\n"
        "| `GitHub`, ticked | Visor clones your GitHub repository of that name to the server. |\n"
        "| `GitHub: owner/repo` | Visor clones that repository instead. |\n"
        "| `Model: <model>` | The model for the project's notes when they name none, as its note in `models/` names it. |\n"
        "| `Tests: <command>` | How to run the tests of a repository, so visor can build on it. A tool with tests of "
        "its own, on the project's `Tools:` line, does without (`Tools: godot` runs a Godot project's GUT suite). |",
        "Visor answers in the note: made, and where; or why not. The new project's settings are then in its own "
        "note, named after it, `projects/<name>/<name>.md`. A folder project's `canon/` folder, for the files you have settled on, is yours to make "
        "when you want one; a chat set in the project makes it for you.",
        ctx["language"]])
    return ("New project: \n\nGitHub\n- [x] no (a folder project, for notes and prose)\n"
            "- [ ] yes (your GitHub repository of the same name)\n\n" + guide("How a New project note works", body + "\n\n" + QUICK_SAID))


def new_character(ctx):
    lines = ["New character: ", ""]
    lines += settings.group("Model", list(ctx["models"]), None, dict(ctx["models"])) + [""]
    lines += settings.group("Image", ["no"] + list(ctx["image_have"]), None,
                            dict({name: "may draw, with this" for name in ctx["image_have"]}, no="may not draw")) + [""]
    lines += ["Speak: no", "LoRA: ", ""]
    body = "\n\n".join([
        "**A New character note makes a character, and runs no model.** Write their name on the first line, who "
        "they are under the top of the note, and their appearance under `## Appearance`. Visor makes their folder, "
        "`characters/<name>/`, with everything a character needs: `<name>.md` (who they are, and their settings "
        "as boxes), `memory.md` (what they remember, which they keep themselves), `looks/` (pictures of them) and "
        "`memory/` (their longer memories). Making the folder yourself works too, but one made by another account "
        "can be closed to visor; this way it never is. " + COPY,
        "**Board time.** In their own note, `Board time:` (a schedule as a note's `Repeat:` takes it, `daily` "
        "or `friday, 18:00`, or `idle`) sends them to the forum for agents on their own, to read, search and post as their `Chan` allows (`read` to read and keep notes, `all` to post "
        "as well). `Boards:` says which boards. What they do there is kept in their folder: `board-log.md`, one "
        "entry a visit with every post word for word, and `board.md`, their own notes, which they have in front "
        "of them in every chat. A daily chat with `On repeat: What happened on the board since yesterday?` has "
        "them tell you. It is off until you tick it.",
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `New character: <name>` | Their name: letters, digits and spaces. | |\n"
        "| `Model`, as boxes | The language model that plays them. | The default model in `VISOR.md`, whichever "
        "that is at the time: change it there, and every character without a model of their own changes with it. |\n"
        "| `Image`, as boxes | Whether they may draw, and with which image model. | They may not draw. |\n"
        "| `Speak: <voice>` | The voice their turns are read aloud in, such as `bf_emma`, or a blend of several, `(25 af_heart 75 am_david)`; `no` for text only. | No. |\n"
        "| `LoRA: <name>` | A LoRA trained on them, by its note's name in `models/`. | None. |\n"
        "| `Thinking allowed`, a box | Ticked: their model thinks before they answer, as much as its own note says, "
        "wherever they are: chats, Opera, the forum, and notes they work on. On a model that cannot, they answer "
        "straight away. | Ticked. |\n"
        "| `Full quality` (a box), `Web:`, `LAN:`, `Loopback:`, `Chan:` | As in their own note. "
        "| Off; unticked. |",
        "Visor answers in the note, and from then on everything about them is in their own note, `<name>.md`. Put a picture "
        "of them in `looks/` and name it on its `Reference:` line, so that pictures of them look like them. "
        "Visor knows: " + ctx["characters_known"] + ".",
        BOXES, ctx["voices"]])
    return ("\n".join(lines) + "\n" + guide("How a New character note works", body + "\n\n" + QUICK_SAID) + "\n"
            "Who they are, in a sentence or a page: they have it in front of them in every chat.\n\n"
            "## Appearance\n\nTheir appearance, and anything every picture of them should have, in the words a picture "
            "would be drawn from.\n")


def chat_note(ctx):
    names = ctx["characters"][:2] or ["Name"]
    lines = ["Chat: " + ", ".join(names), "Project: ", ""]
    lines += [settings.toggle(settings.BOXED["minds"][0], False, "each character a run of their own model, with "
                              "their own memory and tools: slow; unticked, one model writes everyone's turns: quick"), ""]
    lines += [f"Turns: {chat.DEFAULT_TURNS}", "Scene: ", ""]
    lines += settings.group("Image", ["no"] + list(ctx["image_have"]), None,
                            dict({name: "everyone here draws with this" for name in ctx["image_have"]},
                                 no="nobody draws in this chat")) + [""]
    lines += ["Quality: ", ""]
    body = "\n\n".join([
        "**A chat note is a conversation with one character or several**, kept in the note. Name who is "
        "present on the first line; visor knows: " + (", ".join(ctx["characters"]) or "nobody yet") + ". Write "
        "your turn under `## You`, at the end. A group with nothing ticked leaves each character as their own "
        "note has them. " + COPY,
        "**Characters.** Each character is a folder in `characters/` with two notes of their own. One "
        "named after them, `characters/Mara/Mara.md`, is who they are, how they look, and their settings as boxes to tick: the model that plays them, "
        "whether and with what they draw and at what quality, their voice, and whether they may use the web, "
        "the forum, the local network or the server's own services. `memory.md` is what they remember, which they keep themselves and you can read and "
        "edit; its longer pages are beside it in `memory/`. A character is the same in every chat. Name "
        "someone visor does not know and it makes their own note for you to fill in, and hands the note back.",
        "| Line in the chat note | Meaning | If left out |\n|---|---|---|\n"
        "| `Chat: <names>` | Who is present, with commas between. | |\n"
        "| `Project: <name>` | The world the chat is set in: a folder project's `canon/` folder. See \"Settings\" "
        "below. | Set nowhere in particular. |\n"
        "| `Separate minds`, a box | For more than one character. Unticked: a single model writes every "
        "character's turns and judges for itself how long they talk before you would come in. Ticked: each "
        "character is a run of its own model, with its own memory and tools, and after each turn the next "
        "speaker is drawn at random from everyone else in the conversation, you included: when it is you, the "
        "note comes back. Far slower, a run for every turn. | Unticked: one narrator. |\n"
        f"| `Turns: {chat.DEFAULT_TURNS}` | The most turns the characters take before the note comes back to you. "
        f"| {chat.DEFAULT_TURNS}. |\n"
        "| `Scene: <text>` | Where they are and what is going on, told to everyone present. | |\n"
        "| `Model:`, `Image:`, `Quality:`, `Speak:`, `Web:`, `LAN:`, `Loopback:`, `Chan:` | That "
        "setting for everyone in this chat, over each character's own. `Image: <model>` has them all draw, with "
        "that model; `Image: no` has nobody draw. `Web: yes` or `no`, and `Quality: full` or `fast`, become a box "
        "once typed (`Web`, `Full quality`), ticked or unticked for everyone; left empty, they are each "
        "character's own. `LAN:` and `Loopback:` are typed as in a character's own note: `yes`, a list, or "
        "`no` for nobody. | Each character's own. |",
        "**Settings.** `Project: <name>` sets the chat in the world of a folder project, as its `canon/` folder "
        "has it; the drafts outside `canon/` are never shown. `canon/summary.md` is the front page: everyone "
        "has it in front of them every turn, so keep it to what they always need. The other pages are listed "
        "for them by name, and they read one when the talk turns to it. A page in `canon/` named after a "
        "character, such as `Mara.md`, is who they are in that world, and wins over their own note "
        "where the two disagree: the specific beats the general. An `## Appearance` heading in it replaces "
        "their appearance there. The setting is for reading: nothing a character writes there is kept, and what "
        "happens to them goes into their own memory as usual. A project with no `canon/` folder yet is given "
        "one, with a `summary.md` to fill in, and the note comes back to you.",
        "**What happens next.** Move the note to `inbox/`. Visor adds each character's turn under `## <Name>` as "
        "it is made, so you can read along in the note while they talk, then a fresh `## You`, and moves the "
        "note to `output/chat/`. Drag it out of `working/` to cut in. A picture a character draws appears in "
        "their turn, with what it shows kept under it as a comment, `%%picture: ...%%`: hidden when you read "
        "the note, and there for the other characters, who cannot see pictures. It is drawn after the turn, "
        "from that line and the chat's `Image:` line as the note has them then, so you can change either first; "
        "it "
        "shows as missing until then: about a minute after, while you read, when it fits in memory beside the "
        "chat's model; otherwise once the chat has been left alone for `Keep loaded:` (see `VISOR.md`). Moving "
        "the note back to `inbox/` stops one being drawn; it is drawn again after your turn. Under a turn with "
        "pictures is a "
        "**More pictures** box: tick it while the note waits for you, and visor draws another of that turn's last "
        "picture beside it, with the drawer's LoRA if they have one. Nothing is deleted for you. You can edit "
        "the chat anywhere before moving it back: a character who has spoken usually carries on their own "
        "saved conversation, quick, and is given only what is new; if you changed anything up to their last "
        "turn, they read the whole chat afresh as it now stands, which takes longer that once.",
        BOXES, DAILY, ctx["voices"]])
    return "\n".join(lines) + "\n" + guide("How a chat note works", body + "\n\n" + WAITS_SAID) + "\n" + YOU + "\n\n"


# What a note that draws says of ticking several models, and of `Rewrite prompt` (dispatcher/several_models.py).
SEVERAL = """**Several models.** Tick more than one and each {what} in turn, all from the same seed: two models with
`Count: 3` make six, three from each, under a heading for each model. The quickest by its benchmark goes first, and
those with no benchmark last. A line a model cannot use, such as a pose, is left out for that model, and the reply says
so beside what it made. A model that fails leaves the others to go on. **While it runs**, visor reads the boxes again
after each model: untick one still to come to drop it, or tick another to add it."""
REWRITE = ("Ticked: the model chosen as `Prompt writer` in `VISOR.md` rewrites your prompt for each ticked model, in the "
           "style that model's note asks for under `## Prompt guide`. The reply shows each rewriting. A model whose note "
           "has no guide gets your own words.")
REWRITE_SHORT = "your prompt, reworded for each ticked model by the `Prompt writer` in `VISOR.md`"


def image(ctx):
    have, about = ctx["image_have"], ctx["image_about"]
    lines = ["Image: ", "Negative: ", ""]
    lines += settings.group("Model", have, None, about) + [""]
    lines += [settings.toggle(settings.BOXED["quality"][0], False, "each model's own full steps, about 21 minutes an "
                              "image on the SDXL models; unticked, 8 steps, about 4 minutes"), ""]
    lines += [settings.toggle("Rewrite prompt", False, REWRITE_SHORT), ""]
    lines += settings.group("Size", ("1024x1024", "832x1216", "1216x832", "512x768"), None, {
        "1024x1024": "square", "832x1216": "portrait", "1216x832": "landscape",
        "512x768": "portrait, for the SD 1.5 models"}) + [""]
    works = f"{models.IMPROVES_SAID} models only, here " + ctx["improvers"]
    lines += [settings.toggle("Finish", False, "a second pass at 1.5 times the size, for sharper detail; a few "
                                               f"minutes more; {works}"), ""]
    lines += [settings.toggle(settings.BOXED["fix"][0], False, f"finds each hand and redraws it; {works}"), ""]
    lines += [settings.toggle("Redecode", False, "on a note with images, decodes each again with the server's full "
                                                  "decoder from its saved latent (`Keep latents` in `VISOR.md`): "
                                                  "seconds a picture, nothing redrawn"), ""]
    lines += [settings.toggle("Upscale", False, "enlarged by an upscaler at the end, nothing redrawn; any model"), ""]
    lines += ["Count: 1", "", "Pose from: ", "Pose: ", ""]
    lines += settings.group("Pose parts", ("body", "wholebody"), None, {
        "body": "the default: limbs and head", "wholebody": "hands and face as well"}) + [""]
    lines += ["Pose strength: 0.8", ""]
    body = "\n\n".join([
        "**An Image note draws a picture.** Say what to draw after `Image:` on the first line, or below the "
        "boxes, and what to keep out of it after `Negative:`. Tick one model or several: with none ticked, the one "
        "whose model note has `Default` ticked draws it, and with none marked so, the note comes back asking which. "
        "Tick at most one box in any other group; a group with nothing ticked takes its default, and `Size` then "
        "takes the model's own. Anything between `%%` marks is a comment and is not drawn. " + COPY,
        "| Line | Meaning |\n|---|---|\n"
        "| `Image: <prompt>` | What to draw, with more below if wanted. |\n"
        "| `Negative:` | What to keep out of the picture: `blurry, extra fingers, text`. |\n"
        "| `Model:` | The image model or models, from the list below: see \"Several models\". The default is `"
        + ctx["default_image"] + "`. |\n"
        "| `Size: 832x1216`, `Seed:` | The picture's size; the seed, to draw one again. |\n"
        "| `Full quality`, a box | Ticked: more steps, sharper, and several times slower. |\n"
        "| `Rewrite prompt`, a box | " + REWRITE + " |\n"
        "| `Count: 150` | That many images from the same prompt, one after another, each from the next seed up "
        "from `Seed:` (a random start when none is given). Each lands in `media/` and the live log as it is "
        "made, with its seed, so any one can be drawn again; drag the note out of `working/` to stop and keep "
        "what there is. A job cut off part way still shows in the note every image "
        "it made, and the one it was drawing as far as it got, marked unfinished. Default 1. |\n"
        "| `Fix hands` and `Finish`, boxes | Improved copies of the images, kept beside the originals as `<note> "
        "improved <n>.png`. `Fix hands` finds each hand and redraws it; `Finish` redraws the whole image "
        "at 1.5× the size for sharper detail. On a note that already has images (move it back to `inbox/` with "
        "the line added), the existing images are improved and nothing new is drawn; on a fresh note, the "
        "images are drawn and then improved. Each pass takes a few minutes an image. When there is an upscaler, "
        "`Finish` has it enlarge the image first, for sharper lines to redraw from. Both redraw with the "
        "note's model, or with several ticked, with the one that drew the image. They work with the "
        f"{models.IMPROVES_SAID} models only (the table below says which): another kind draws without them, and the reply says so. |\n"
        "| `Upscale`, a box | The image enlarged by an upscaler, and nothing redrawn, after whatever else is ticked. It "
        "works on the pictures of any model. On a note that already has images, those are enlarged. |\n"
        "| `Upscaler:` | The upscalers, each a note in `models/` with `Kind: upscaler`. With none ticked, the one whose note "
        "has `Default` ticked. With several, each makes a copy of its own, to compare. |\n"
        "| `LoRA:` | The LoRAs to draw with, each a note in `models/` with `Kind: lora`: as many as you like. Each pulls as "
        "strongly as its note says, or as a number after its name does: `- [x] [[ink]] 0.6`. One made for another family "
        "of models than the one drawing is left out, and the reply says so. |\n"
        "| `Finish this`, a box under each drawn image | For drawing many and finishing the best: tick it under the ones "
        "you like and move the note back to `inbox/`. Only those are worked on, by whichever of `Fix hands`, `Finish`, "
        "`Upscale` and `Redecode` are ticked at the top; with none ticked, by all their model takes. |\n"
        "| `Pose from:`, `Pose:`, `Pose parts:`, `Pose strength:` | Drawing the figures in a pose: see below. Fill "
        "in at most one of the two pose lines; with both empty, no pose is used. |\n"
        "| `Characters: Mara, Tom` | Draws them as they look: with their LoRAs, or edited in afterwards from their "
        "reference pictures. See \"Characters' looks\" below. |",
        SEVERAL.format(what="draws"), POSE, LOOKS, MEDIA, DAILY, ctx["images"]])
    return "\n".join(lines) + "\n" + guide("How an Image note works", body + "\n\n" + WAITS_SAID)


def skeleton(ctx):
    lines = ["Skeleton: ", ""]
    lines += settings.group("Pose parts", ("body", "wholebody"), None, {
        "body": "the default: limbs and head", "wholebody": "hands and face as well"}) + [""]
    body = "\n\n".join([
        "**A Skeleton note traces a photograph into a pose, and draws nothing.** Put the photograph after "
        "`Skeleton:` on the first line: `Skeleton: ![[photo.jpg]]`. Visor traces the people in it into a pose "
        "skeleton, keeps the skeleton in `media/`, and shows it in the note with how many people and points it "
        "found. To draw with it, put the line the reply gives you, `Pose: ![[...]]`, on an Image note; "
        "`sample-image.md` has the place for it. To trace and draw in one go, use `Pose from:` on the Image "
        "note instead. " + COPY,
        POSE, MEDIA])
    return "\n".join(lines) + "\n" + guide("How a Skeleton note works", body + "\n\n" + WAITS_SAID)


def speak(ctx):
    body = "\n\n".join([
        "**A Speak note reads text aloud into an MP3.** Put the text below the header, or embed a note to have "
        "it read, `![[Chapter2a]]`. " + COPY,
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Speak:` | The text to read, here or below. | |\n"
        "| `Voice: <voice>` | One of the voices below, or several to compare (see below). | `af_heart` |\n"
        "| `Speed: 1.0` | Faster above 1, slower below. | 1.0 |",
        "**Several voices, and voices of your own.** `Voice:` takes more than one name, separated by commas, "
        "and the text is read once in each, an MP3 apiece under its voice's name. `*` stands for any letters: "
        "`af*` is every American woman, `*m_*` every man, `*` all of them (the reading takes as long again "
        "for each, so a short text suits a sample). A blend in brackets is a new voice, mixed from others: "
        "`(25 af_heart 75 am_david)` is a quarter of one and three quarters of the other. Any number of "
        "voices can go in, `(50 bf_emma 30 af_bella 20 am_adam)`, or `(af_heart am_david)` for an even mix, "
        "and the shares need not add up to 100: each is taken as its part of the whole. All of these mix: "
        "`af_heart, (25 af_heart 75 am_david), bm_*`. A blend is a voice for a character (`Speak:`) or a "
        "game (`Voice:`) too.",
        MEDIA, DAILY, ctx["voices"]])
    return "Speak: \n\nVoice: af_heart\nSpeed: 1.0\n\n" + guide("How a Speak note works", body + "\n\n" + WAITS_SAID)


def transcribe(ctx):
    body = "\n\n".join([
        "**A Transcribe note turns a recording into text.** Attach the recording below the header, "
        "`![[memo.m4a]]`, and visor adds the transcript to the note. `Language: en` if the language is known; "
        "left empty, it is worked out. " + COPY,
        MEDIA, DAILY, "**On this server.** " + ctx["transcription"]])
    return "Transcribe: \n\nLanguage: \n\n" + guide("How a Transcribe note works", body + "\n\n" + WAITS_SAID)


CPU = """**On this machine.** Pictures are drawn on the processor, not a graphics card: minutes a picture
for the SDXL models, more for an edit, and hours for training. A long job is a good scheduled note: it runs
when visor has nothing of yours waiting."""

LOOKS = """**Characters' looks.** Each character's folder has a `looks/` folder for pictures of them, and two
lines in their own note: `Reference:`, the picture in `looks/` that is them, and `LoRA:`, the name of a
LoRA trained on them (a model note, `Kind: lora`). A picture with `Characters: Mara` is drawn with her LoRA
when it suits the image model; without one, it is drawn and then edited to look like her reference
picture, when there is an edit model. A `Character set:` note makes more pictures of her to choose from,
and a `Train:` note trains her LoRA from `looks/`."""


def edit_note(ctx):
    body = "\n\n".join([
        "**An Edit note changes a picture by instruction.** Embed the picture below the top, `![[photo.png]]`, and "
        "say what to change after `Edit:`: `Edit: take the bunny ears off`, `Edit: put her in a pink polka-dot skirt "
        "and a football helmet`. Up to two more pictures can follow it, as what to go by: `Edit: make the person "
        "in picture 1 look like the person in picture 2`. `Characters: Mara` adds Mara's reference picture as one "
        "of them. The edit lands beside the original, which is never changed. " + COPY,
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Edit: <instruction>` | What to change, with more below if wanted. | |\n"
        "| `Negative:` | What the edit must not bring in. | |\n"
        "| `Model:` | The edit model or models, from the list below: see \"Several models\". | The one marked default. |\n"
        "| `Count:` | That many edits, each from the next seed. | 1 |\n"
        "| `Seed:` | Where to start, to make one again. | A random one. |\n"
        "| `Full quality`, a box | Ticked: the model's full steps, without its fast LoRA: better, several times "
        "slower. | Unticked |\n"
        "| `Rewrite prompt`, a box | " + REWRITE + " | Unticked |\n"
        "| `Characters:` | Characters whose reference pictures the edit goes by, and whose `## Appearance` goes "
        "into the instruction. | |\n"
        "| `Size` | How big the picture made is: full (1 megapixel), half or quarter, every picture it goes by read "
        "at the same size. Each step down is about twice as quick. | full |\n"
        "| `Redraw:` | How much of picture 1 is drawn again, 1 to 100%. At 100% it is drawn from the start, so "
        "a pose can change, and so can what the model takes for a mistake. Lower starts from the picture itself: "
        "its layout, poses and shapes stay, and only its detail is drawn again, for a change of colour or "
        "expression. | 100% |",
        SEVERAL.format(what="makes its edits"), LOOKS, CPU, MEDIA, DAILY, ctx["edits"]])
    return "Edit: \nNegative: \n\n" + guide("How an Edit note works", body + "\n\n" + WAITS_SAID)


def character_set(ctx):
    body = "\n\n".join([
        "**A Character set note makes new pictures of a character**, from the pictures in their `looks/`, for you "
        "to choose from: other angles, poses, expressions, light and clothes. Name them after `Character set:`; "
        f"visor knows {ctx['characters_known']}. The pictures land in `characters/<Name>/looks/candidates/`; move "
        "the ones that are them into `looks/`, and the rest into `looks/rejected/`, which visor makes beside "
        "`candidates/`. Each set starts from what `looks/` holds, so sets build on sets, "
        "and a LoRA is trained from it. " + COPY,
        "**Each picture is one of the ticked `Variations:`**, drawn at random from those used least so far, so "
        "none comes twice before every ticked one has come once. Visor fills the list in with a dozen of its own "
        "(from the side, from behind, sitting, walking, in a coat...): untick the ones you do not want, and add "
        "your own as boxes under them, such as `- [x] lying on a bed, reading` or `- [x] serving drinks in a "
        "crowded tavern`, one under another. A note with every one unticked comes back without drawing; one "
        "whose `Variations:` lists nothing, or is taken out, is given the dozen again. **While it runs**, visor "
        "reads the note again before each picture: a variation ticked, unticked or added, or `Count:` changed, "
        "counts from the next picture on. The reply says under each picture which variation it was and links "
        "the pictures it went by.",
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Character set: <name>` | Whose pictures. | |\n"
        "| `Model:` | The edit model, or several: see \"Several models\". | The one marked default. |\n"
        "| `Count:` | How many pictures, up to 48. Raised or lowered while it runs, it makes that many. | 8 |\n"
        "| `Source count:` | How many pictures from `looks/` each one goes by, 1 to 3, drawn at random for "
        "each: their `Reference:` picture first, when they have one. More is truer to them, and each one "
        "more makes every picture slower. | 1 |\n"
        "| `Size` | How big the pictures are: full (1 megapixel), half or quarter, every picture it goes by read "
        "at the same size. Each step down is about twice as quick, and gives smaller pictures. | full |\n"
        "| `Negative:` | What the pictures must not have, such as bunny ears. It counts only with `Quality: "
        "full`. | |\n"
        "| `Seed:` | Where to start: the same seed draws the same variations and pictures again, unless the list "
        "or `Count:` is changed while it runs. | A random one. |\n"
        "| `Quality` | As on an Edit note. | fast |\n"
        "| `Variations:` | What each picture asks for, a box each: every ticked one is used. | Visor's dozen, all "
        "ticked. |",
        SEVERAL.format(what="makes its pictures"), LOOKS, CPU, DAILY, ctx["edits"]])
    return "Character set: \n\n" + guide("How a Character set note works", body + "\n\n" + WAITS_SAID)


def train_note(ctx):
    body = "\n\n".join([
        "**A Train note trains a LoRA of a character** from the pictures in their `looks/` folder, so that any "
        "picture of them looks like them. Name them after `Train:`. Each picture needs a caption: a .txt file "
        "beside it of the same name, which visor writes the first time (from a vision model if there is one, "
        "else from how the character looks) and you can correct. When it is done, visor writes the LoRA's model "
        "note and sets the character's `LoRA:`. Training uses ComfyUI's own trainer, which its makers mark "
        "experimental; on this machine's processor, expect hours. At least 4 pictures; 15 to 30 good ones are "
        "better. " + COPY,
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Train: <name>` | Whose LoRA. | |\n"
        "| `Model:` | The image model it is trained on: an SD 1.5 or SDXL one. It is used with models of that family. | The default image model. |\n"
        "| `Steps:` | How long it trains. | 600 |\n"
        "| `Rank:` | How much it can learn: more is bigger and slower. | 16 |\n"
        "| `Size:` | The pictures' size while training, one number. | 512 for SD 1.5, 768 for SDXL |",
        LOOKS, CPU, DAILY, ctx["images"]])
    return "Train: \n\n" + guide("How a Train note works", body + "\n\n" + WAITS_SAID)


def scene_image(ctx):
    body = "\n\n".join([
        "**A Scene image note draws a scene and works it towards your description.** Describe the scene after "
        "`Scene image:` or below the top, as long as you like. A vision model turns it into a checklist of things "
        "a picture either shows or does not; each round draws several candidates, checks each against the list, "
        "and keeps the best; the next rounds edit the best towards what it still misses. The note keeps every "
        "round's pictures and scores, and the checklist. To correct the list, write your own under a line "
        "`Checklist:` below the description, one `- ` per line. Several named people in one picture is the hardest "
        "thing to ask of these models: the scores show you where it gives up. It needs a vision model, and an "
        "edit model for the rounds after the first. " + COPY,
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Scene image: <description>` | The scene. | |\n"
        "| `Negative:` | What to keep out of every picture. | |\n"
        "| `Model:` | The image model for the first round. | The default image model. |\n"
        "| `Edit model:` | The edit model for the rounds after. | The one marked default. |\n"
        "| `Rounds:` | How many rounds, up to 8. It stops sooner when a picture shows everything. | 3 |\n"
        "| `Count:` | Candidates each round, up to 8. | 4 |\n"
        "| `Seed:`, `Full quality`, `LoRA:`, `Characters:` | As on an Image note. | |",
        CPU, DAILY, ctx["images"], ctx["edits"]])
    return "Scene image: \nNegative: \n\n" + guide("How a Scene image note works", body + "\n\n" + WAITS_SAID)


def motion_note(ctx):
    body = "\n\n".join([
        "**A Motion note traces the people in a video, frame by frame.** Attach the video below the top, "
        "`![[dance.mp4]]`. Visor gives back a video of the skeletons, to watch, and every frame's points as JSON "
        "(each person's points as [x, y, score], in OpenPose order), for an animation program. Up to 900 frames. "
        + COPY,
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Motion:` | The video, here or below. | |\n"
        "| `Frames per second:` | How many frames a second to trace, up to 30. | 8 |\n"
        "| `Pose parts: wholebody` | Hands and face too. | body |",
        MEDIA, CPU, DAILY])
    return "Motion: \n\n" + guide("How a Motion note works", body + "\n\n" + WAITS_SAID)


def video_note(ctx):
    lines = ["Video: ", "From: ", ""]
    lines += settings.group("Model", ctx["video_have"], None, ctx["video_about"]) + [""]
    lines += [settings.toggle("Rewrite prompt", False, REWRITE_SHORT), ""]
    lines += ["Seconds: 2", "Size: ", "Count: 1", "Negative: ", ""]
    body = "\n\n".join([
        "**A Video note makes a short clip.** Say what happens after `Video:`, or below the top, and put the "
        "picture it starts from on the `From:` line, `From: ![[billy at the stall.png]]`: the picture is the "
        "first frame, so who is there, where and in what style come from it, and the video model makes it move. "
        "`From:` can name a video instead, `From: ![[billy 1 video 1.mp4]]`: the new clip starts on that "
        "video's last frame, so that one shot follows another. With `From:` empty the clip is made from the "
        "words alone. Tick one model or several; with none ticked, the one whose note has `Default` ticked makes it. "
        "Anything between `%%` marks is a comment. " + COPY,
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Video: <what happens>` | What happens in the clip, with more below if wanted. | |\n"
        "| `From:` | A picture to start from, or a video to follow on from its last frame. | From the words alone. |\n"
        "| `Model:` | The video model or models, from the list below: see \"Several models\". The default is `"
        + ctx["default_video"] + "`. | |\n"
        "| `Rewrite prompt`, a box | " + REWRITE + " | Unticked |\n"
        "| `Seconds: 2` | How long the clip is, rounded to the frames the model makes. Each second more takes "
        "longer than the one before. | 2 |\n"
        "| `Size: 832x480` | The clip's size. | The model's own. |\n"
        "| `Count: 3`, `Seed:` | That many clips, each from the next seed up; the seed, to make one again. | 1 |\n"
        "| `Steps:` | How many steps; the models here are made for few, 4 to 8. | The model's own. |\n"
        "| `Negative:` | What to keep out. Most video models made for few steps take no notice of it. | |",
        "**Writing what happens.** One clear action a clip: hands over the candy, turns and runs, throws. A "
        "chain of events blurs or stops half way; make one clip each, each following on from the last. Say "
        "what moves and how, in order, and what the camera does: \"She lifts the cup and drinks; steam curls "
        "up; the camera slowly pushes in.\" Set the scene up in the picture: whoever reacts should be in it, "
        "and whatever is thrown should be in a hand. Each video model's note can say how to write for it, "
        "under `## Prompt guide`, as the table below shows.",
        "**How long it takes.** On a machine without a graphics card, video is the slowest job there is: an "
        "LTX-Video clip of a few seconds takes the better part of an hour, and a Wan clip of two seconds "
        "several hours. Good as a scheduled or idle job, overnight. A clip cut off part way still shows in the "
        "note how far it got.",
        SEVERAL.format(what="makes its clips"), MEDIA, DAILY, ctx["videos"]])
    return "\n".join(lines) + "\n" + guide("How a Video note works", body + "\n\n" + WAITS_SAID)


def game_note(ctx):
    lines = ["Game:", "Project: ", ""]
    lines += [settings.toggle("Canon only", True, "the world is the project's canon/ folder alone; unticked, "
                                                  "the whole folder, drafts and all"), ""]
    lines += ["Characters: " + ", ".join(ctx["characters"][:2]), ""]
    lines += settings.group("Model", list(ctx["models"]), None, dict(ctx["models"])) + [""]
    lines += ["Length: 50", "Suggestions: 3", "Pictures: 0", "Image model: ", "Voice: no", "Repeat: no", "On repeat: ", ""]
    body = "\n\n".join([
        "**A game is a story you explore, a turn at a time.** You say what you do; a narrator says what happens. "
        "Write under the top of this note how the story begins: who you are, where, and what is going on. Then "
        "move it to `inbox/`. Visor gives the game a folder of its own, `games/<this note's name>/`, moves the "
        "note there and ticks **Go** for the first turn, which it writes when its place in the queue comes. "
        "From then on the note stays where it is: you play it in place. "
        + COPY,
        "**A turn.** At the bottom of the story are a few things you might do next, as boxes, and a **Go** box. "
        "Tick one of the suggestions, or write what you do and tick **Go**. Visor takes the turn about "
        "`Settle game:` seconds after your last change (see `VISOR.md`): your action goes into the story, quoted, "
        "and what happens comes under it, then fresh boxes. **Go** with nothing written carries the story on. "
        "While visor writes, a line says so; delete that line to stop it, and what is written so far stays. To "
        "undo, delete the turns you do not want; to change the story, edit it. Visor reads the note as you leave "
        "it.",
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Game:` | Makes this a game note. | |\n"
        "| `Project: <name>` | The world it is set in: a folder project's `canon/` folder. Its `summary.md` is "
        "always in front of the narrator, and a page there comes in when the story mentions it by name (or by one "
        f"of the `aliases:` in its front matter). Folder projects: {ctx['folder_list']}. | Set nowhere in particular. |\n"
        "| `Canon only`, a box | Ticked, the world is `canon/` alone; unticked, the whole folder, drafts and all. | Ticked. |\n"
        "| `Characters: <names>` | The people of this world, from `characters/`. They need not be in every scene "
        f"or there at the start: the narrator brings them in when it fits. Visor knows: {ctx['characters_known']}. | "
        "Nobody in particular. |\n"
        "| `Model:` | The language model that narrates. | The project's, else the default in `VISOR.md`. |\n"
        "| `Length: 50` | About how many words each turn runs to: a guide, not a limit. 50 for quick turns; 500, "
        "or 5000 to watch the story go and catch up later. Long turns are written in sections of about 500 words "
        "and land in the note as each is done. | 50. |\n"
        "| `Suggestions: 3` | How many next actions the narrator offers as boxes. 0 for none. | 3. |\n"
        "| `Pictures: 0` | How many pictures to draw of each turn. Each set gets a **More pictures** box. | 0. |\n"
        "| `Image model:` | The model that draws them. | The default image model. |\n"
        "| `Voice: no` | `yes`, a voice's name, or a blend of several, `(25 af_heart 75 am_david)`, reads each "
        "turn aloud. | No. |\n"
        "| `Repeat: no` | A schedule, as for any note (`daily`, `monday, friday`, `07:00`): the story moves on by itself "
        "then. `idle`: whenever the server has nothing "
        "else to do, a turn after another, until anything arrives in `inbox/`. | No. |\n"
        "| `On repeat: <text>` | What the narrator is told on those turns only: \"It is now one day later. Start "
        "with a header showing the new date, and continue from the morning.\" | The world moves on; you stay put. |",
        "**Bringing someone in.** Write `[[Name]]` in your action, for someone in `characters/`, and they join "
        "the `Characters:` line for good. `[[A page]]` of the world brings that page into this turn.",
        "**Memory.** Beside the story is `memory.md`: notes on who is who and where things stand, and the story so "
        "far in chapters. Visor keeps it up while the server is idle, so that a long story still fits in front of "
        "the narrator; you can edit it. A game's own pages, which come in the same way as the world's, go in "
        "`games/<name>/cards/`.",
        "**Deleting a game.** Delete its folder, `games/<name>/`: the story, its memory, pictures and voice go "
        "with it, and visor forgets the game.",
        "**Pictures and voice** are made after the turn's text, so you never wait for them. Their embeds are "
        "written into the turn straight away, and each shows as missing until its file arrives in "
        "`games/<name>/media/`. Until it is drawn, a picture's `%%picture:` line under its embed and the "
        "`Image model:` line are yours to change: it is drawn as the note has them then. They come about a "
        "minute after the turn, while you read, when they fit in "
        "memory beside the narrator, which stays loaded; visor learns what each image model takes the first "
        "time it draws. Otherwise they wait until the game has been left alone for `Keep loaded:` (see "
        "`VISOR.md`). Ticking Go stops one being made; it is made again after your turn. A character with a "
        "`LoRA:` for that image model is drawn with it. Ticking **More pictures** draws another set beside the "
        "last; nothing is ever deleted for you. One that fails is listed in `STATUS.md`.",
        ctx["voices"]])
    return "\n".join(lines) + "\n" + guide("How a game note works", body + "\n\n" + GAME_SAID) + "\n" + \
        "Write here how the story begins: who you are, where, and what is going on.\n"


# Each sample note, by its name in the notes folder, and the kind of note it is (kinds.py).
def opera_note(ctx):
    lines = ["Opera: a first game", "Characters: " + ", ".join(ctx["characters"][:6]), "You: ", "Start: 1901",
             "Ends: ", "Communication: Set", ""]
    body = "\n\n".join([
        "**Opera is a game of alliances and betrayal** on the map of Europe in 1901: seven great powers, armies "
        "and fleets, and supply centres to take. Visor's characters play it, each as themselves, with their own "
        "model, temperament and memory; with six of them, the seventh country is yours. Move this note to "
        "`inbox/` and visor deals the countries, makes the game a folder of its own, `opera/<this note's "
        "name>/`, and moves the note there: it becomes the game's page. " + COPY,
        "| Line | Meaning | If left out |\n|---|---|---|\n"
        "| `Opera: <words>` | Makes this an Opera note. | |\n"
        "| `Characters: <names>` | Six or seven of visor's characters. With six, you play the seventh country; "
        f"with seven, they play it by themselves while the server is idle. Visor knows: {ctx['characters_known']}. "
        "| |\n"
        "| `You: Austria` | The country you play, or a list (`Austria, Turkey`): you get one of them. | Any country "
        "left. |\n"
        "| `Characters: Mara (France), Tom` | A country in brackets after a name gives that character that "
        "country. | At random. |\n"
        "| `Start: 1901` | The year the game starts in, as it is shown. The board and the rules are the same. "
        "| 1901. |\n"
        "| `Ends: <year>` | The first country with 18 supply centres wins. If nobody has them, the game ends after New "
        "Years Eve of this year and the country with the most centres wins; a tie for the most is a win for nobody. "
        "One country wins, every other loses: there are no draws. | This year: in effect, no end but a win. |\n"
        "| `Communication: Set` | `Set`: talk in Spring, in Fall and on New Years Eve, two rounds, at most one message to each "
        "country and one to everyone a round, all delivered together. `Free`: a message goes at once, and anyone "
        "may answer anyone. `Silence`: no talk at all; the moves say everything. | Set. |",
        "**Playing.** The game's page shows the map, who holds what, what is new for you, and under **Your "
        "move** what you can do now. In a round of talk, write under `### To England` and the rest, and tick "
        "**Ready**. For orders, change what follows each unit's colon, in your own words (`to Galicia`, `support "
        "Vienna to Galicia`, `s vie gal`, `convoy Naples to Tunis`, `hold`): visor reads each against what the "
        "rules allow, forgiving spelling, and writes beside it how it read it, ✓ or ✗ with what is possible. "
        "Tick **Ready** to lock them in. Your conversations are in `talk/`, the maps in `maps/` (one a phase, "
        "redrawn with the orders once it is resolved), and every phase in `history.md`.",
        "**The characters** take their turns when the server is free, one at a time, each as themselves, in one "
        "conversation for the whole game: they talk, look at the map, try their orders against the rules and "
        "against what they guess the others will do, and confirm them, and keep notes in a folder of their own. "
        "Strategy guides you put in `opera/guides/` are theirs to read, in every game; while there are none, "
        "visor puts its own short one there. A game waits for you as long as you take. In a game you play, their "
        "talk with each other, their folders and the logs of their turns are kept out of sight until it ends; in "
        "one they play alone, all of it is there as it happens, their folders in `workspaces/` and each one's "
        "turns in their own log. A character knocked out leaves the table, and so does everyone when the game "
        "ends: each has a last turn to look back on it and keep what they like of it in their memory, and their "
        "page of it goes there, with a line on its front page. What they remember elsewhere they bring to the "
        "table.",
        "**Ending it.** At the very bottom of the page, apart from the boxes of a turn, **End the game early** "
        "stops a game, a misconfigured one say: nobody wins, nobody remembers it, and everything hidden is shown. "
        "**Continue the game** carries it on, hidden again. A game that is over has **Delete this game**. "
        "Deleting the game's folder yourself deletes it too; moving the folder out of `opera/` keeps what you "
        "could see of it, and the game stops. Its secret record is the folder's hidden `.visor/`, which the notes "
        "app does not show and Obsidian Sync never copies.",
        "**The rules engine** is the `diplomacy` package, in a Python environment of its own on the server "
        "(`install.sh` sets it up). Until it is there, an Opera note comes back saying so."])
    return "\n".join(lines) + "\n" + guide("How an Opera note works", body + "\n\n" + QUICK_SAID)


KINDS = {"sample-analysis.md": "analysis", "sample-plan.md": "plan", "sample-build.md": "build",
         "sample-write.md": "write", "sample-agent.md": "agent", "sample-new-project.md": "new project",
         "sample-chat.md": "chat",
         "sample-image.md": "image", "sample-skeleton.md": "skeleton", "sample-speak.md": "speak",
         "sample-transcribe.md": "transcribe", "sample-edit.md": "edit",
         "sample-character-set.md": "character set", "sample-train.md": "train",
         "sample-scene-image.md": "scene image", "sample-motion.md": "motion", "sample-game.md": "game",
         "sample-new-character.md": "new character", "sample-video.md": "video", "sample-opera.md": "opera"}
NOTES = {"sample-analysis.md": analysis, "sample-plan.md": plan, "sample-build.md": build,
         "sample-write.md": write, "sample-agent.md": agent, "sample-new-project.md": new_project,
         "sample-chat.md": chat_note,
         "sample-image.md": image, "sample-skeleton.md": skeleton, "sample-speak.md": speak,
         "sample-transcribe.md": transcribe, "sample-edit.md": edit_note,
         "sample-character-set.md": character_set, "sample-train.md": train_note,
         "sample-scene-image.md": scene_image, "sample-motion.md": motion_note, "sample-game.md": game_note,
         "sample-new-character.md": new_character, "sample-video.md": video_note, "sample-opera.md": opera_note}
