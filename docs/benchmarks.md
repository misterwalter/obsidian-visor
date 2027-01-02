# Benchmarks

A language model's note has a `Benchmark` box. Tick it and visor tests that model when the server is idle,
with a row in the table under `## Benchmarks` at the end of the note (date, suite version, results, a link to
the details). The box is unticked as the benchmark begins: each tick is a new benchmark. It takes about an hour
or more on a processor, with the model to itself; it gives way to your own notes, and a step stopped for that is
run again from its start.

A benchmark is never closed: prompts you write later can be added to it, and what failed can be tried again
([Adding to a benchmark](#adding-to-a-benchmark)).

It measures on several axes at once, because none says enough: tests passed, tokens read and written, time,
how the score grows with time, and speed. Nothing is turned into one number.

## Where it all is

`models/benchmarks/` has a folder for each kind of model: `text to text/` (language models), `text to image/`
(image models), `image edits/` (edit models) and, later, `text to video/`. Each holds that kind's prompt notes at its
top, which are yours to change, and a folder for each run, `<model> <date>/`. The default prompts are there from the
start, written once: a folder you empty stays empty. (Benchmarks from before each kind had a folder are moved into
them once, with every link to them.)

## What it does

1. **Stories.** The model writes the story of each prompt note in `models/benchmarks/text to text/`: the notes
   start with a short, a medium and a long one (`suite/writing/`), and are yours to edit, delete or add to, to
   set your own priorities. They stay in your notes, never in the repository. A prompt note is a `Words:` line
   (about how long), an `Include:` line (words the story must use), and the prompt. A script checks that the
   story is not empty or a refusal, is about as long as asked, uses the words, and does not loop. Whether it is
   any good is for you to read: each is kept in `models/benchmarks/text to text/<model> <date>/stories/`. Written straight from
   Ollama, so its timings are Ollama's own: loading, reading the prompt, writing. What a model thought first
   is kept in `thinking/`, apart from the stories, which the reader reads; the details link it. Nothing caps the
   answer: it may run to the end of the model's context, and the details say when it filled that before it ended
   on its own, as a story left empty because its thinking took all the room.
2. **A story reader, built in rounds.** The model builds a small command-line reader for those stories in
   Python: `library.py` (read the folder), `pages.py` (split into pages), `reader.py` (list, read with bookmarks),
   then search and chapters added to it, then a round that fixes edge cases. Each is a fresh agent round on the
   folder the one before left: the model's own code, so an early failure carries on and shows. A step is graded
   by tests the model never sees (`suite/steps/<step>/hidden/`), run on a copy.
3. **Analysis.** A read-only round answers questions about a finished reference reader (`suite/reference/`),
   in `ANSWER n:` lines a script checks.
4. **Smoke.** The model's own reader must open its own stories.

Stories, steps and analysis all run at the thinking level ticked in the model's note, as its other work does, so a
benchmark says what the model can do as you have it set up. The level is in the row's `Suite` cell and at the top of
the details. To compare two levels of one model, make a second note `FROM` the same weights with the other ticked.
Only the speed test has thinking off, always, so that it times nothing but writing. Results from before suite
version 3 ran their steps and analysis with thinking off.

A step takes as long as it takes. At the minutes in `snapshots` (`suite/suite.json`) the folder is graded as it
stands, so the details show the score over time and what the model had spent by then; at the end, whether it ended
on its own or with `finish`. Until 25 December 2026 a step was stopped at 180 minutes; one that was says so. Each round runs with a fixed seed (the model door puts it
in every request), so the same model and settings should repeat, but one run of each step is one sample.

## Reading the result

Every kind of benchmark writes `results.md`, in the run's folder, as soon as it begins, with everything it will have:
what is still to come shows as `…`, and a picture or clip under the name it will have, as a missing file until it is
made. Left open, it fills in as the run goes, a picture at a time. Its top says how the benchmark stands: running,
waiting for its turn, or finished, and then what could still be added to it, with about how long that would take.
Everything in it says when it was made.

Under that are its two boxes and `## Notes`, which is yours: write in it down to the line that says where your
notes end, and visor keeps it as you left it. While you write, visor leaves the file alone, until a minute after
your last change. The rest of the file it writes afresh each time something is made, so anything you write there is
lost.

The row on the note says how it went at a glance. A language model's `results.md` has, for each step: its own
tests, what it kept of the earlier steps (a later step can break an earlier one), minutes, how it ended, tokens
read and written, and speed (tokens a second reading the prompt and writing the answer, from the model door's
timing of each request: the wait before a reply begins is the model reading). Reading speed counts the whole
prompt, including any start Ollama kept from the request before, so it can look faster than the model's
processor really is; the stories' timings are Ollama's own counts of what it read afresh. Tokens carry to other
hardware: tokens divided by a card's speed estimates the time there.

Each coding step's code is kept in the run's folder as `step N <name>/`, the folder the next step started
from, and beside it as a note, `step N <name> (code).md`, which the notes app can show: every file the model
wrote in a code block, under its name and its path, what changed since the step before, and what was left out
(the stories it was given, the benchmark's own tests as it gave them). `results.md` links each step's note.
Runs from before code notes get theirs too: visor looks for step folders without one once an hour. Nothing
under `models/benchmarks/` is read as naming a model, so code there is never taken for a recipe.

The hidden tests are public in the repository, so a future model may have seen them. If a model ever does
suspiciously well, a new suite version with new steps starts a new column: the row says which version it ran.

## Adding to a benchmark

This is the same for every kind of model.

**What can be added.** A benchmark is behind when there is something it could make and has not:

- a prompt note added since, known by its name. Changing a prompt's words asks for nothing, nor does changing the
  model's prompt guide or `VISOR.md`'s Prompt writer; renaming a prompt makes it a new one. One you delete is not
  made again, and what was made of it stays;
- more seeds, when `Benchmark seeds` is raised, and more versions, when you tick one of `VISOR.md`'s boxes
  ([What is made of each prompt](#what-is-made-of-each-prompt)). Lowered or unticked, nothing is taken away: what they
  no longer ask for stays, and is not made again if you delete it;
- what failed;
- a picture, clip or story whose file is gone. If a link leads to any file of the right kind, that counts as the one
  made, so you can move them, rename them, or put another in its place;
- a version that was not possible then and is now, as the rewritten ones are once the model has a prompt guide.

For a language model the stories are added to; its coding steps, once run, are not run again.

**When it is made.** Tick `Make them now` in `results.md`: it works on any benchmark, once, even a frozen one. Or
tick `Benchmarks catch up` in `VISOR.md` (off to begin with), and visor does it by itself when it has no other idle
work, an hour after your last change, for each model's newest benchmark. `VISOR.md` says how many are behind and about
how many hours that is. Benchmarks you asked for go first, one already begun before a new one; then those catching
up, the quickest first.

What is added is made with the prompt, the guide, the Prompt writer and the model's settings of now, and shows the
words it was made from; made with other settings than the rest, it says which. The benchmark's row on the model's note
is brought up to date in its place, and `Hours` counts only the time spent working.

**Failures.** What fails is tried again three times, after everything else (a coding step at once, as the next ones
build on it; pictures each time on a ComfyUI started afresh). If it still fails, visor freezes the benchmark and says
why in its notes. A failure is trouble with the tools: the model server or ComfyUI answering with an error, not
starting, or cutting something off part way. A result you may not like is no failure, and is never made again: a bad
picture, a story that is a refusal, an answer that filled the model's context, a step whose tests do not pass or that
visor stopped as stuck.

**Freezing.** Tick `Freeze Benchmark` in `results.md` and visor does nothing more for that benchmark by itself. One
that is running finishes the picture, clip, story or step it is on, then stops. Untick it, and what is left goes back
in the queue, what failed with its tries afresh. Only you unfreeze one, whether you or visor froze it.

**Cancelling** in `STATUS.md` only stops what is running: the benchmark goes to the back of the queue, and with
nothing else waiting it goes on at once. To have it stay stopped, freeze it first.

Benchmarks from before visor could add to them are taken in as they are: what they made and when is read from their
`results.md` and the dates of their files.

## What is made of each prompt

For an image, edit or video model, `VISOR.md` says, for every benchmark alike:

- **`Benchmark seeds`** (2 to begin with, 1 to 8): how many times each prompt is made in each way below, each with a
  seed of its own, the same seeds for every model.
- **`Benchmark in fast mode`**: in the model's fast mode, for the models that have one: an SDXL image model with `Fast`
  ticked, an edit model with a `Fast LoRA:`.
- **`Benchmark in full mode`**: at full quality. A model with only one mode, as every video model is, has this one.
- **`Benchmark rewritten prompts`**: in each mode ticked, the prompt also as the Prompt writer rewrites it for the
  model's `## Prompt guide`: whether that helps the model follow a prompt.

All three are ticked to begin with. The prompt as you wrote it is always made, in each mode ticked. The soonest done
comes first: every prompt is rewritten, then everything fast is made, then everything full, then Fix hands and Finish,
which are for full pictures. So for a first look at many models, untick `Benchmark in full mode`, and tick it again when
you know which are worth the hours: each benchmark is then behind by its full pictures, to be [added](#adding-to-a-benchmark)
like anything else.

A change reaches a benchmark that is running, once you have left `VISOR.md` alone for a minute and the picture it is on
is done. A model the boxes leave nothing to make for waits: its place in `STATUS.md`'s queue says why, and it begins, or
goes on, by itself once a box it can use is ticked.

While a benchmark has fast pictures only, its row on the model's note gives their times and says `fast` after each; the
full ones take their place. About how long is left is worked out from what the benchmark has made; in a mode it has made
nothing in yet, from the other's times and how many steps each takes.

## Files

`suite/` is the fixed material, `grading.py` prepares a step and grades it, `dispatcher/benchmarks.py` is the
job, `dispatcher/benchmark_runs.py` the record of each benchmark (kept in the state folder), what is left of it and
which runs next, and `benchmark_page.py` reads and writes the top of `results.md`. `visor-run.sh --prepared DIR`
starts a round in a copy of a folder and keeps it afterwards; `_run` in `dispatcher/rounds.py` takes the snapshots'
minutes and what to do at each. Tests: `test_grading.py`, `test_benchmarks.py`, and `test_benchmark_runs.py` for a
benchmark's life: begun, stopped, frozen, tried again, added to.

## Image models

An image model's note has the `Benchmark` box too. Its benchmark draws each prompt note in
`models/benchmarks/text to image/` (fifteen to begin with, from `suite/pictures/`: among them counted objects, words on
a sign, which colour goes with which thing, open hands, and what to leave out), as `VISOR.md` says
([What is made of each prompt](#what-is-made-of-each-prompt)):

- **As written** and **As written, fast**: at full quality, and in the model's fast mode when it has one. Beside each
  other they show what the speed costs.
- **Rewritten** and **Rewritten, fast**: the same, of the prompt as `VISOR.md`'s Prompt writer rewrites it for the
  model's `## Prompt guide` (`prompt_writer.rewrite_prompt`). Left out, and said why, when there is no
  writer, the note has no guide or the writer's answer could not be used. The guide, folded, exactly as the writer was
  given it, the rewritten prompt and the time it took are in the details. Every prompt is rewritten once, before
  anything is drawn, so the writer is loaded once and has the memory to itself; an edit or video model's benchmark does
  all the same.

The pictures are for you to judge: no vision model looks at them, as one does at an edit or a clip.

A prompt note is a `Size:` line (portrait, landscape or square, at the family's own size), `Improve: yes` on one (Fix
hands, then Finish, timed on its first full picture), and the prompt. The default ones also have `Tests:` and `Check:`
lines, which say what to look for; visor does nothing with them for an image model. Visor adds a line under
`## Samples` at its end for each model benchmarked, with that model's pictures of it, so the prompt note is where
models are compared by eye. Every picture is decoded with the server's fast decoder and timed by ComfyUI's own stages.

The row on the note: seconds a picture; seconds a sampling step; Fix hands and Finish; hours. `results.md` has every
picture, side by side, with its prompt and its timings. One ComfyUI draws them all, so that the model is loaded once.
The job is `dispatcher/picture_benchmarks.py`; tests are in `test_benchmarks.py`, `test_benchmark_runs.py` and
`test_dispatch.py`.

## Edit models

An edit model's note has the `Benchmark` box too. Its benchmark makes each edit in `models/benchmarks/image edits/`
(ten to begin with, from `suite/edits/`, with the three pictures they start from: a cafe table, a portrait and a
shop front, drawn for this by an image model): changing a colour, adding and removing something, changing an
expression or a pose, moving a person into another scene, restyling the whole picture, and changing a word on a sign.
Each is made as `VISOR.md` says ([What is made of each prompt](#what-is-made-of-each-prompt)): as written and
rewritten by the Prompt writer for the model's prompt guide, at full quality, and fast when the model has a fast LoRA.

An edit note is a `Picture:` line (the picture, embedded, kept beside the note), a `Change:` line (`local` for an
edit meant to change a part of the picture, `whole` for one meant to change all of it), `Check:` lines (each a question
the server's vision model answers yes or no of each edit; it can be wrong, so look at the pictures), and the
instruction. Besides its answers, each edit is measured for how much of the picture it changed
(`media.picture_change`, the mean difference of its pixels, worked out with ComfyUI's Python): an edit meant to be
local that changes 0% did nothing, and one that changes a lot drew a new picture instead of editing the old. The
row gives that for the local edits and the whole ones apart.

## Video models

A video model's note has the `Benchmark` box too. Its benchmark makes each clip in `models/benchmarks/text to
video/`, as written and rewritten by the Prompt writer, in full mode, the only one a video model has
([What is made of each prompt](#what-is-made-of-each-prompt)). A video prompt note is an
optional `Start:` line (a picture beside the note that the clip starts from; without it, the clip comes from the words alone),
`Seconds:` (how long), `Check:` lines (asked of the last frame, where the clip arrives), `Keep:` lines (asked of the
first, middle and last frames: one holds only when it holds on all three, which catches a subject that vanishes or
turns into something else), and the prompt. From eight frames spread through each clip, the script measures how
much it moves (the change from frame to frame: near 0 is a clip that hardly moves) and how far its last frame is
from its first (very high on a short clip, one that falls apart). The details show each clip with its first,
middle and last frames.

## What the prompts test

Every default prompt looks for one flaw, said on its `Tests:` line, from the ones most models get right (the
"easy one" of each kind) to ones few or none get right yet, so that the benchmark still has something to show as
models get better. The details sum the checks up by what each prompt tests, for every kind but an image model's, whose
pictures are not checked. Your own prompts can do the same: write a `Tests:` line, and the summary groups them by it.

A story prompt's lines, each told to the model and checked in what it writes: `Words:` (about how long), `Include:`
(words to use), `Avoid:` (words not to use), `Without:` (letters not to use at all), `Paragraphs:` and `Chapters:`
(exactly how many).
