# The dispatcher

The dispatcher turns notes in a shared notes folder into runs, and puts each
run's answer back in the note. The folder a note is in says whose turn it is:

| Folder | Meaning |
|---|---|
| `inbox/` | A new task, or one you have replied to. The dispatcher takes it: New project, New character, Game and Opera notes first, as they take moments, then replies, then new notes, oldest first. It tells a reply from a new note by its own earlier answer in it. |
| `working/` | A run is in progress. Leave the note alone, except to talk with the agent at its end (below). |
| `output/` | The dispatcher has answered: a folder for each kind of note, `output/plan/`, `output/image/`. Reply under `## Your reply` and move the note back to `inbox/` to carry on. |
| `scheduled/`, `idle/` | Repeating notes, between their runs. |

The first lines of a note say what to do:

| Line | Meaning | If left out |
|---|---|---|
| `Project: <name>` | Which project, by its name in the settings. | The note comes back with an error; an `Agent:` note works in a folder of its own. |
| `Analysis:` / `Plan:` / `Build:` / `Agent:` | The round: answer a question, propose a plan, make the change, or run an errand (below). | `Plan:` |
| `Model: <name>` | Which model: a language model's note in `models/`. | The project's setting, else the default model (VISOR.md). |
| `Web: yes`, or `- [x] Web` | The run may use the internet, through the VPN tunnel and nothing else. With the tunnel down, the note comes back unrun; with no VPN installed, likewise, unless `VISOR.md` allows going without one. An on/off line typed as `yes` or `no` (`Web`, `Canon only`, `Finish`) is written back as a single box when visor takes the note; left empty, it is the project's setting. | No network at all. |
| `LAN: yes`, or hosts | The run may reach the local network, directly: all of it, or the hosts listed, by name, address or network, each with a port if only that one (`nas.local, 192.168.1.20:8123, 10.0.0.0/24`). | The project's setting, else none. |
| `Loopback: yes`, or ports | The run may reach services on the server itself, as `host.internal`: any port, or those listed (`8080, 3000-3010`). Never the model server's. | The project's setting, else none. |

A note replied to and moved back to `inbox/` gets a build round, or another
analysis round if it was a question, or another errand if it was one. The whole
discussion goes with it, and a further build carries on from that model's
earlier branch.

**Errands.** An `Agent:` note sends an agent to do what it says: a question, a
sum, something to find on the web or the local network, something to fetch or
make. It is given what the note gives it (`Web:`, `LAN:`, `Loopback:`,
`Browse:`, `Chan:`, `Tools:`), with the shell and its tools (`prompts/agent.md`). With no
`Project:` line it works in an empty folder of its own, made for the round and
deleted when it ends (`prompts/scratch.md`, and `-` for the runner's
`<repo>`): what it should hand over it shows, and that lands in the note's own
folder in `media/`, as a media job's pictures do, embedded in the reply. A
pause carries the folder over to the next part. With `- [x] Persistent
Workspace`, the folder outlives the round: it is kept under the note's name in
`workspaces` (beside `work`, `/srv/code/workspaces` by default; the runner's
`--keep`), each run starts in a copy of it, and what the run leaves goes back
there when it ends, for the next run, whether a reply sends the errand again or
`Repeat:` does. The agent is told so, given a list of what is there, and asked
to leave the next run what it should know. A run that breaks off leaves the
kept folder as it was. Unticking the box, or deleting the note, leaves the folder
where it is; delete it on the server when it is no longer wanted. With a project, it works there
as the project's rounds do: on a repository its changes go on a branch of its
own, pushed, with a pull request if the project is on GitHub, and the tests
are run before and after if the project has them (none are needed); on a folder
project what it writes comes back as drafts. Its answer goes in the note under
`## Answer`, and with `Repeat:` each run starts afresh.

**Links.** A setting may name what it means by an Obsidian link or embed, in
any of its forms: `[[Mara]]`, `![[front.png]]`, `![[front.png|300]]`,
`[[front.png|shown]]`, `[[Mara#Looks]]`, `[[characters/Mara/Mara]]` or a
Markdown `[shown](front.png)` each count as the name of what they point to
(`settings.named`), in a note's top, a character's or project's config and
`VISOR.md` alike. A config visor writes back keeps the form the owner wrote. A
`Tests:` command's shell test, `[[ -f x ]]`, has a space inside its brackets,
which no link has, and stays as it is. Model notes are left out: their values
name files on the server, outside the notes.

Visor writes links too: where a reply, a game's or Opera's page, or a line it
fills in (`Model:`, a trained `LoRA:`, a game's `Characters:`) names a
character, a model, a project or a file in the notes, it links to it by its
path from the tasks folder, shown by its name: `[[characters/Mara/Mara|Mara]]`
(`config.link`). The path keeps it from being taken for another file of the
same name, and Obsidian finds it wherever the vault begins. Something that is
not there is named in plain words, since clicking a link to nothing makes an
empty note. What a model or a voice is given has its links as the words they
show (`settings.plain`): a chat's turns, a game's story, an Opera message, a
prompt (where a link to a file is what the note attaches, and is left out:
`notes.prompt_words`) and text read aloud.

**Tidying.** As visor takes a note it tidies the top of it for its kind, and a
note waiting in `scheduled/` or `idle/` is tidied the same way once it has been
left alone a minute (`tidy_repeating`), so that it shows every setting there is
before it next runs, after an update too; a repeating note that failed still
waits for the owner's change, which visor's tidying is not. It tidies the top
(`kinds.py`). A line that does nothing here is marked `UNUSED Project: game`:
one this kind does not read, a second copy of a setting, or a name visor does
not know among the settings (`settings.scan` reads on past it). A blank one is
taken out. A line the kind reads and the note leaves out is added, with its
default (`Full quality` unticked), or empty where the value comes from a
project's or character's own note. An empty line inherits, and stays a line,
since one box cannot say "as the project has it"; an on/off line typed as yes or
no, or a setting of two values typed as one of them (`Quality: full`), becomes
its box. The parser passes over `UNUSED` lines, so marking one never moves where
the header ends; only the owner takes a prefix off.

**Tests, and trying again.** A build is checked by the project's tests, before
and after the agent. With `Tests:` empty in its own note, visor looks for a
command the first time it builds (`projects.detect_tests`: npm, cargo, go,
make, pytest, unittest), keeps it, and says so there. `Tests: none` builds
without tests, and every reply on such a build says nothing checked it. A build
whose tests passed before it and fail after it is tried again at once, on its
own branch, with the end of the test output as its instructions, up to the
note's `Tries:` times (default 2); each try is its own section in the note.

**Showing files.** Inside the wall a run has `show FILE...` (`inside/show`),
or a folder for every file in it, which copies pictures, video, audio, PDF and
text, each up to 50 MB, into a folder of the run's own, bound in at `/run/show`
and writable even on a read-only round. Every round has it, on any project, and
so does a character in a chat; a turn of Opera does not. Afterwards the
dispatcher checks each again (a regular file, a kind the notes app shows, at
most 200 MB and 40 files a round), copies it into the project's folder in the
notes under `shown/`, named after the note, and embeds it in the reply. An
errand with no project's, and a chat's, go in the note's own folder in
`media/`; a chat's are embedded under the turn. Text the notes app does not show
comes in as a note of its own: a `.txt` as it is (`list.txt.md`), a `.csv`,
`.json`, `.log` or script in a code block (`chair.py.md`). One over 1 MB comes in
as the file it is, and the reply says where. The kinds and limits are in one
file, `showing.py`, which the wall shows to `show` and `finish` too.

An agent that forgets to show what it made is covered after it finishes
(`autoshow.py`, outside the wall): a file it tried to show before it was there;
one it made that its closing message names, by path or by name; and the
pictures, video, sound and PDFs it made or changed outside hidden folders and
installed packages. Files in its `/tmp` count when named: `/tmp` is a folder of
the run's own, kept until this has looked and then deleted. On a folder project
what it wrote is its drafts already, so there only the first and `/tmp` count.
An agent may end on a thought, without a word: it meant to show a file and
stopped, or wrote its whole answer as a thought. The files that thought names
count too, and if nothing at all was shown even so, an errand or a chat turn
brings out all the media and text it made, since its folder goes with it.
In a round of several parts it looks once the last part is done, back to where
the first began, and each part finds `/tmp` as the one before left it. What the
agent tried to show and could not, and what there was no room for, the reply
says, file by file.

A reply's commands run one after another, in the order the model wrote them
(`pi/in-order.ts`, a small extension of pi's). pi by itself runs them all at
once: a model that made a file, showed it and finished in one reply had `show`
look before the file was there, and the round was over before it could read so.

**Files a round must show.** `Must show: *.png, report.md` on a note is names of
files, `*` standing for anything, and the round is not done until at least one
file for each is shown. One counts when its name fits, it is not empty, a
picture, film, sound or PDF is one by its first bytes (a PNG is read to its end:
one cut short does not count), and the round made or changed it. What the file
shows, or which program made it, visor cannot tell; an exact name asks for more
than `*.png` does. The agent is told so at the start, and `finish` is refused
until then. One that ends with a reply instead has what
it made and did not show shown for it; with nothing that fits, it is sent back,
in the same conversation and folder, as a tool's check sends one back, up to 5
times (`VISOR_SHOW_TRIES` for the runner). The reply says how often, and at its
top what never came. A name no note can show (`*.blend`) is handed back before
anything runs.

**What a run cost.** Each reply says how many tokens the model read and wrote,
and in how many minutes, from the model door's record of every call: the
measure of which model is worth what on this machine.

**Repeating notes.** A note's `Repeat:` line is a schedule, read by
`schedule.py` for every kind of job that repeats (notes, games, characters'
board time): days (`monday, friday`, `weekdays`, `weekends`, `1, 15`, `last`,
`penultimate`), times (`07:00`, `7pm`), `hourly` and `daily`, or `idle` alone,
or `no`. Days add up, and the times are on each of them (midnight when none is
given). A scheduled job is due once a time it names has passed since its last
run, so one that missed its time, the queue being long or the server off, runs
late and once; a daily one joins the queue at midnight. Times are the server's
clock. The line decides, wherever the note is, and visor keeps the note in the
folder for it (`file_repeating`): `scheduled/` for a schedule, `idle/` for idle.
A note can start in `inbox/` (it runs at once) or in either folder, in a
subfolder there too (it runs at once the first time), and after each run it
goes back to the folder its line names, in the same subfolder. One in
`scheduled/` changed to `idle` moves to `idle/`; an answered note in `output/`
given a schedule or `idle` moves there and starts. In `scheduled/` or `idle/`, a
note with no line, or an empty one, repeats as its folder does (daily, or idle),
and visor writes the line in. A line visor cannot read is handed back, naming
the word.
`On repeat:` is told to each repeat run: an agent's task, a chat's turn for the
owner, a game's narrator, an Image's, Edit's or Scene image's prompt; a note
of those kinds always has the line, empty until it is filled in, whether it
repeats yet or not, and the other kinds mark it `UNUSED`. The owner's notes always go first, then scheduled notes due,
then idle ones; of those due, the one whose last run started longest ago goes
first (never run first of all), so each gets its turn however long a pass
takes. An idle run is stopped the moment anything lands in `inbox/`, through the
same stop a dragged-out note uses. Each run starts from the owner's text alone:
a repeating Plan stays a plan, a build starts afresh, and an Image draws new
pictures and improves nothing from before. A repeating note that could not run
waits, flagged, until the owner changes it. One whose run failed (not stopped,
not paused) waits half an hour before it runs again, twice as long after each
failure in a row up to 8 hours, or until the owner changes it; a run that works
ends the wait. When each last started, and whether
it failed, is kept in the state folder's `repeat.json`; `STATUS.md` lists each:
ran today, running, waiting and where in line, or stuck.

**A note that repeats for months stays light** (`_keep_light`, after each run):
the note keeps its last 5 replies, under a line counting those taken out; its
live log keeps its last 3 files (a log runs on into `<name> 2.md` at 5 MB, and is
always written in its newest file); and its last 10 runs stay claimed, so that
older workspaces and records are deleted a day later, as any unclaimed run is.
What it made is never taken: its pictures in `media/<note>/`, its commits.

**A self-directed build** (`- [x] Self-directed` on a Build note) is for a
repository given to an agent to make what it likes, usually with `Repeat: idle`
and a `Branch:` of its own that every session builds on. Its standing
instructions frame no task of the owner's (`prompts/self.md`,
`prompts/self-session.md`, with the practical part of `prompts/repository.md`):
each run is a session of its own work, which reads its notes first and leaves
notes for the next. `Chan as: <name>` on an agent note posts on the forum under
that name, with a handle of its own (a character's name posts as that
character); without it, posts go under the model's handle, which every run on
that model shares.

**A character at work** (`Character: Gordon` on any agent note: Plan,
Analysis, Build, Write or Agent) has the round done by that character, as
themselves. Their instructions open with who they are (`memory.you`): their
name, not a part they play, what the owner wrote about them in their note, and
the round's own instructions begin "You are Gordon, working…" in place of "You
are a careful software engineer…". A note with no `Model:` runs on theirs, and
on the board they post under their name. Their memory is in front of them, and
theirs to keep, in their folder in `characters/` (`memory.py`):

- `memory.md`, the front page, in their instructions all run. `remember "a
  line"` (`--under "HEADING"`) adds a line the moment they learn it; they
  change or take one out with the edit tool, a line at a time, and are told
  never to rewrite the whole file, which at a few tokens a second is minutes of
  copying. Past about 1,000 tokens they are asked to shorten it in that run.
- `memory/`, pages linked from it, read when the work turns to them.
- `bench/`, the scripts they write to help themselves, last on their PATH in every
  run of theirs and never in the project.
- `journal/`, an entry for each round: what visor knows of it (the note, the
  task, the model, how long, what changed, the tests, the pull request), then
  their own sentence or two, said with `journal "..."` during the run.
- `records/`, made for the run, read-only: the chats they are in, the games and
  Opera games they played, their board notes and visits, as the notes have them.
  `search WORDS` finds a line in any of it, and in what `Browse:` gives.

The wall shows all of it at `/run/self`, a copy made for each part, with the
journal and records read-only. When the part ends, visor puts back what
it changed: a line or page taken out is gone, one added or rewritten comes back, and a page the owner changed meanwhile stays theirs, the run's
version beside it. A `memory.md` that is there but
cannot be read (not UTF-8, over 400 KB, or closed to visor's account) is never
written over: the note comes back saying so.
The reply ends with what changed (**Gordon's memory, from
this run:**), so a strange idea is seen the day it arrives.

**What a character knows is tagged with what they could read.** Every line,
page, script, journal entry and record carries an Obsidian tag for each of the
owner's sources the run had (`Browse:`, the note's and the character's own
standing `Browse:` line) and for its project when the project's note has
`Private` ticked: `- the sister visits in March #from/journal`. A thing is
shown to a run only when the run has every one of its tags, so what Gordon read
in the journal while doing one note is not in his head on the board in another,
though his games are. A line rewritten in a run gets all of that run's tags;
visor never takes a tag off, and the owner may, to let a line go everywhere.
Chats keep the same memory the same way (`remember` there too, and a chat set in
a private project's world tags what is learned in it); an Opera game reads only
the front page's untagged lines.

**A note that cannot run** (no job type, a model visor does not know, a line it
cannot read, a media job that fails) gets a warning at its very top saying what
is wrong and what to do, and goes to `output/<kind>/` with nothing added at its
bottom, so that once fixed and moved back to `inbox/` it runs as the note it
was. Visor takes the warning off as it takes the note again. `STATUS.md` lists
every such note under "Needs you", with a link to it.

The dispatcher keeps a sample note for each kind of job in the notes folder's
`samples/` (`samples_folder` in `visor.conf`), ready to copy into `inbox/`, its
choices as boxes to tick: `sample-plan.md`, `sample-image.md` and so on, the
list in `samples.py`. Samples kept at the top of the notes folder by an older
visor are taken away from there. Each carries the documentation for
its kind of note in a folded callout, `> [!guide]- How this note works`, which
the notes app shows closed and visor drops before anything reads the note: no
model is shown it, nothing draws it or reads it aloud, so a copy can keep it.
The dispatcher puts any sample back if it goes missing, and rewrites it when
what it lists changes. It rewrites `STATUS.md`, at the top of the notes folder, when something changes,
and at least every half hour however little has: its second line, `Last updated at 14:32 on 2026-12-08`
in the server's time zone (`STAMP` and `HEARTBEAT` in `dispatcher/status.py`), says when. A long job keeps
the main loop waiting on it, so a thread of its own (`heartbeat` in `dispatch.py`) looks at the stamp once
a minute and writes the file again when it is half an hour old. A stamp much older than that means visor,
the server or sync has stopped. The stamp alone never makes a rewrite, so sync is not kept busy. While a job
of visor's runs, a **Cancel Current Job** box is under it ("Stopping a job", below).

## The queue

Everything waiting to run is one list, in the order it runs (`work_queue` in
`dispatch.py`), and `STATUS.md` shows it under **Queue**, with why anything
waits:

1. **Yours:** notes in `inbox/`, and game turns you asked for. Quick notes go
   first (`QUICK` in `dispatcher/status.py`): New project, New character, Game
   and Opera. Each makes something and runs no model, so it takes moments,
   and a project made this way is there for the Build that names it. They
   still wait for the job running now to end. A Game note's first turn runs
   the narrator, so starting the game ticks its Go and the turn waits behind
   the notes already there. Then replies, then the rest, each oldest first.
   Every sample's explanation ends by saying where its kind goes.
2. **Subjobs:** what a job leaves to be made, never asked for by you: a game's
   pictures and voices, a chat's pictures, More pictures. A chat's pictures are
   named when the character asks for them, embedded at once, and drawn after
   the turn (the media door queues them in the run's
   `pictures-queued.jsonl`), never during it. A game's or a chat's are made
   in your reading time: a minute after the turn, beside its model, when they
   fit in the memory free (`state/footprints.json` keeps what each image model
   and the voice took the last time, learned as they run), and they stop when
   your next turn is asked for. Each is drawn from its `%%picture:` line and
   the game's `Image model:` (a chat's `Image:`) as the note has them when it
   starts, not as they were when it was queued. Those that do not fit, or have
   not run yet,
   wait until it has been left alone for `Keep loaded:`, and the model is
   unloaded for them. More pictures does not wait. They are all in
   `state/subjobs.json`, and one that fails is listed under Needs you.
3. **Scheduled:** repeating notes due, scheduled games, characters' scheduled
   board time; what ran longest ago first.
4. **Idle:** a game's memory first, then idle notes, idle games and idle board
   time, what ran longest ago first. One you cancelled has had its place: it
   goes behind the others, a game's memory too.

An update or a restart (`VISOR.md`) happens between any two jobs, never during
one: a server with idle work has no quiet pass to wait for.

## Downloads and updates

What visor does beside the notes is under **Downloads and updates** in
`STATUS.md` (`upkeep_status` in `dispatcher/status.py`), said from what each
part already keeps, so that it never says otherwise than they do:

- **Now:** a model being fetched, with how much has come; a tool being
  installed, at its stage; one of visor's standing jobs holding the run lock.
- **Waiting:** each model and tool whose note says it waits (to be fetched
  or installed when visor is next idle, or for the VPN), a standing job or a
  job started by hand waiting for the run lock, and visor's own new commits.
- **Did not work:** a model whose download failed, a tool whose install did,
  as their notes say; the version before stays for runs.
- **Set up to run by itself:** visor's standing jobs, its systemd timers
  (`systemd/*.timer`, which `install.sh` sets up): when each last ran, how that ended, and when it runs next.
- **Recent:** tools installed and visor's own updates, the last week.

A model's download, a file or an `ollama pull`, takes only the network and
the disk, so it starts whether a job is running or not, one at a time. While a
job runs, a thread looks in on it every minute (`downloads_beside_jobs` in
`dispatch.py`) and starts the next, so a model of several files comes one file
after another, not one a job; the notes catch up after the job. Registering a
model from its recipe (`ollama create`), deleting one, and installing a tool
take more of the machine, and wait for visor to be idle.

A standing job that takes the run lock is known by its service in
`systemd/` (`visor_job` in `dispatcher/server.py`), and named as visor's own,
never as a job started by hand.

## Talking with an agent while it works

While a Plan, Analysis, Build or Write round runs, visor adds `## To the agent`
to the end of its note in `working/`, with a **Send** box. Write under it and
tick Send when ready; visor looks at the note every few seconds while a run goes,
and sends it `Settle game:` seconds after the tick (`VISOR.md`). It is marked
`*(sent 14:03)*`, a fresh `## To the agent` opens under it, and once the agent has
it the mark says `read by the agent at 14:05`. The agent's own `tell "…"`
(`inside/tell`, through `/run/tell`, a folder of the run's own) comes into the
same place as `## From the agent, 14:07`. The live log has both, in order. When
the run ends, an empty `## To the agent` is taken away; one with words in it
stays, unsent, as part of your reply. Talk lives in `talk.py`.

An agent ends its round by replying with no command in it, or with `finish "…"`
(`inside/finish`, through `/run/finish`): the runner ends the round within a
second, and what it gave `finish` closes its final message. Without it, an agent
that looked for a command to hand its work in ran one again and again until the
run was stopped as stuck. The report says `(ended with finish)`.

The message reaches the agent through the model door, not the harness: the
dispatcher writes it in the run's `talk/to-agent.jsonl`, and the door adds it to
the agent's next request as a message from the owner, after everything the
agent has so far, recording in `talk/delivered.jsonl` when it went. The harness
never has it in its own history, so the door puts it back in the same place in
every later request (a harness only ever adds to the end of its conversation);
once the harness has summarised the conversation shorter than that, it is not
put back. Nothing more crosses the
wall than before: text going in, and a folder of messages coming out.

## Stopping a job

Tick **Cancel Current Job** in `STATUS.md`, under Running, and the job running
now stops, whatever it is. It is then handled as when it ends by itself, with
what it has so far:

- a note goes to `output/`, or back to `scheduled/` or `idle/`, saying it was
  cancelled;
- scheduled work waits for its next time, and idle work goes to the end of the
  line (with nothing else waiting, that is at once);
- pictures or a voice for a game or a chat that were not made yet are not made,
  and are listed under Needs you;
- a turn you asked for in a game keeps what was written, or with nothing
  written yet, gives your action back; a turn in Opera counts if the character
  had played, and else is taken again;
- a benchmark goes to the back of the queue and goes on from where it was when
  its turn comes, which is at once with nothing else waiting. To have it stay
  stopped, tick **Freeze Benchmark** in its `results.md` first
  ([Benchmarks](benchmarks.md#adding-to-a-benchmark)).

No job has a time limit: it takes as long as it takes, and one that is stuck runs
until you cancel it, with the rest of the queue waiting behind it. Downloads are
not jobs, and go on. A run also stops when its note is taken out
of `working/`, and an idle one when anything arrives in `inbox/`.

All of these work the same way (`dispatcher/stopping.py`). A thread looks for a
reason to stop every two seconds while a job runs, and then ends at once what
the job is waiting on: a model's answer, by closing its connection; a tool, by
killing it (`media.stop`); a run, by writing why to `stop` in its results folder
and sending it a signal. Ollama drops a request whose connection closes. While
it loads the model that takes a moment; while it reads the prompt, it first
finishes the part it is on, which can take a while on a processor. An agent
that is ended has its request dropped the same way, by the model door.

The signal ends what the run is at (`stoppable.sh`): the agent, or a step that
can take long, such as the project's tests. Before the agent has started, it is
not started. The run then finishes as any other: tests, commits pushed, drafts
delivered, a report, and a section in the note saying why it stopped.
An idle run stops the same way when anything arrives in `inbox/`, and its reply
says "Gave way to your inbox", never that you stopped it. While a note is in
`inbox/`, settling or not, no idle work starts: it would only be stopped again.
The note stays wherever the owner put it; deleted outright, it comes back to
`output/`. By hand, `kill -USR1` to the run's `visor-run.sh` does the same.

## The live log

Each run writes a live log into the notes folder's `logs/`, one file per note
and model (`<note> - small.md`), every part and round appended in order.
`livelog.py` follows the harness's event stream and appends once a minute: the
model's text as it streams, its thinking if it has any, and each tool call as a
collapsed callout with its arguments and the start of its result. It only ever
appends, so a synced folder sees one small change a minute. Past 5 MB a log
carries on in `<note> - small 2.md`. The full record stays in
`/srv/code/results/<run>/`.

What visor asks a model itself, outside a run, keeps its thinking too: a game's
narrator and its memory keeper and the board's characters each
add what the model thought to their live log, folded under "Thinking", before
what came of it, even when the answer was stopped or failed (`game.ask`,
`narrate_into`). Those jobs ask a model that thinks not to, for speed, so there
is usually none. Opera's players take their turns as runs of their own
(`visor-run.sh --opera`, docs/opera.md), each told in their own live log; in a
game the owner plays, those logs are kept in the game's hidden record until it
ends, as their talk and folders are.

## Review

With `review = yes`, every finished build is followed by a review round: the
reviewer model reads the branch, the diff, the checks from the report and the
builder's own claims, and answers point by point against the task. The review
is added to the note under its own heading. To review an earlier build by hand:

```bash
python3 dispatch.py review <build run> <project> [model]
```

- Runs one read-only round on that build's branch and prints where the answer is.
