# Benchmarks

A language model's note has a `Benchmark` box. Tick it and visor tests that model when the server is idle,
then adds a row to the table under `## Benchmarks` at the end of the note (date, suite version, results, a
link to the details) and unticks the box. It takes about an hour or more on a processor, with the model to
itself; it gives way to your own notes, and a step stopped for that is run again from its start. Cancelled in
`STATUS.md`, its box is unticked, and ticked again it carries on from the step it was on.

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
   Ollama, so its timings are Ollama's own: loading, reading the prompt, writing. A model that thinks first
   (its note's `Thinks`) does so here, and what it thought is kept in `thinking/`, apart from the stories, which
   the reader reads; the details link it, and say when the answer stopped at `Max tokens` rather than ending on
   its own: a story left empty because its thinking used every token is said as that.
2. **A story reader, built in rounds.** The model builds a small command-line reader for those stories in
   Python: `library.py` (read the folder), `pages.py` (split into pages), `reader.py` (list, read with bookmarks),
   then search and chapters added to it, then a round that fixes edge cases. Each is a fresh agent round on the
   folder the one before left: the model's own code, so an early failure carries on and shows. A step is graded
   by tests the model never sees (`suite/steps/<step>/hidden/`), run on a copy.
3. **Analysis.** A read-only round answers questions about a finished reference reader (`suite/reference/`),
   in `ANSWER n:` lines a script checks.
4. **Smoke.** The model's own reader must open its own stories.

A step takes as long as it takes. At the minutes in `snapshots` (`suite/suite.json`) the folder is graded as it
stands, so the details show the score over time and what the model had spent by then; at the end, whether it ended
on its own or with `finish`. Until 25 December 2026 a step was stopped at 180 minutes; one that was says so. Each round runs with a fixed seed (the model door puts it
in every request), so the same model and settings should repeat, but one run of each step is one sample.

## Reading the result

Every kind of benchmark writes `results.md`, in the run's folder, as soon as it begins, with everything it will have:
what is still to come shows as `…`, and a picture or clip under the name it will have, as a missing file until it is
made. Left open, it fills in as the run goes, a picture at a time. Its first line says whether the run is going,
waiting for your own work, or cancelled, and is gone when the run is over (`_bench_report` in
`dispatcher/benchmarks.py`, from the plan each kind makes at its start).

A picture, edit or clip that could not be made says why in its place, and the run goes on. When a benchmark that was
stopped carries on, it is tried again, on a ComfyUI started afresh, after everything not made yet: once, so that one
that always fails cannot take up all the time between your own notes. Cancel the benchmark and tick its box again, and
it is tried once more. Fix hands and Finish go the same way.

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

## Files

`suite/` is the fixed material, `grading.py` prepares a step and grades it, `dispatcher/benchmarks.py` is the
job. `visor-run.sh --prepared DIR` starts a round in a copy of a folder and keeps it afterwards; `_run` in
`dispatcher/rounds.py` takes the snapshots' minutes and what to do at each. Tests: `test_grading.py`.

## Image models

An image model's note has the `Benchmark` box too. Its benchmark draws each prompt note in
`models/benchmarks/text to image/` (fifteen to begin with, from `suite/pictures/`: among them counted objects, words on
a sign, which colour goes with which thing, open hands, and what to leave out), each with the same seeds for every
model, as many as `Benchmark seeds` in `VISOR.md` says (2):

- **As written**, at full quality.
- **Rewritten** by `VISOR.md`'s Prompt writer for the model's `## Prompt guide` (`prompt_writer.rewrite_prompt`),
  at full quality: whether the rewrite helps the model follow a prompt. Left out, and said why, when there is no
  writer, the note has no guide or the writer failed; a benchmark that was stopped tries those again when it carries
  on, with the guide and the writer of then. The guide, folded, exactly as the writer was given it, the rewritten
  prompt and the time it took are in the details. Every prompt is rewritten first, before anything is drawn, so the
  writer is loaded once and has the memory to itself; an edit or video model's benchmark does all the same.
- **As written, fast**, when the model has a fast mode: what the speed costs.

The pictures are for you to judge: no vision model looks at them, as one does at an edit or a clip.

A prompt note is a `Size:` line (portrait, landscape or square, at the family's own size), `Improve: yes` on one (Fix
hands, then Finish, timed on its first picture), and the prompt. The default ones also have `Tests:` and `Check:`
lines, which say what to look for; visor does nothing with them for an image model. Visor adds a line under
`## Samples` at its end for each model benchmarked, with that model's pictures of it, so the prompt note is where
models are compared by eye. Every picture is decoded with the server's fast decoder and timed by ComfyUI's own stages.

The row on the note: seconds a picture; seconds a sampling step; Fix hands and Finish; hours. `results.md` has every
picture, side by side, with its prompt and its timings. One ComfyUI draws them all, so that the model is loaded once.
The job is `dispatcher/picture_benchmarks.py`; tests are in `test_benchmarks.py` and `test_dispatch.py`.

## Edit models

An edit model's note has the `Benchmark` box too. Its benchmark makes each edit in `models/benchmarks/image edits/`
(ten to begin with, from `suite/edits/`, with the three pictures they start from: a cafe table, a portrait and a
shop front, drawn for this by an image model): changing a colour, adding and removing something, changing an
expression or a pose, moving a person into another scene, restyling the whole picture, and changing a word on a sign.
Each is made as written, rewritten by the Prompt writer for the model's prompt guide, and fast when the model has a
fast LoRA, with the same seeds for every model (`Benchmark seeds`).

An edit note is a `Picture:` line (the picture, embedded, kept beside the note), a `Change:` line (`local` for an
edit meant to change a part of the picture, `whole` for one meant to change all of it), `Check:` lines (each a question
the server's vision model answers yes or no of each edit; it can be wrong, so look at the pictures), and the
instruction. Besides its answers, each edit is measured for how much of the picture it changed
(`media.picture_change`, the mean difference of its pixels, worked out with ComfyUI's Python): an edit meant to be
local that changes 0% did nothing, and one that changes a lot drew a new picture instead of editing the old. The
row gives that for the local edits and the whole ones apart.

## Video models

A video model's note has the `Benchmark` box too. Its benchmark makes each clip in `models/benchmarks/text to
video/`, as written and rewritten by the Prompt writer, with the same seeds for every model. A video prompt note is an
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
