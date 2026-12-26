# Benchmark of quick-edit, 2026-12-26 13.20

Pictures suite version 1, seeds 20261130 and on. The model's settings are those of its note ([[models/quick-edit|quick-edit]]), decoded with the server's fast decoder. The checks were answered by looker, a vision model, which can be wrong: look at the pictures. No prompt was rewritten: the model's note has nothing under `## Prompt guide`. 

## In all

- **1 could not be made**, so the checks passed are out of fewer pictures than a run where all were: `lost` as written. Why is said under each.
- Checks passed as written: 2 of 4.
- Checks passed as written, fast: 2 of 4.
- The edits meant to change a part of the picture changed 12.5% of it on average, as written: near 0 is an edit that did nothing, near 100 a picture drawn afresh.

## By what it tests

| Tests | As written | As written, fast |
|---|---|---|
| blue | 2/4 | 2/4 |

## blue

From: ![[models/benchmarks/image edits/cup.png|300]]

**As written**: `Make it blue.`

![[models/benchmarks/image edits/quick-edit 2026-12-26 13.20/pictures/blue written seed 1.png|300]] ![[models/benchmarks/image edits/quick-edit 2026-12-26 13.20/pictures/blue written seed 2.png|300]]

1024x1024, 20 steps: 0.0 s, 0.0 s (sampling 0.0 s, 0.0 s); changed 12.5%, 12.5% of the picture (meant to change a part).

- Is it blue? yes, yes
- Is it a cup? no, no

Not drawn rewritten: the model's note has nothing under `## Prompt guide`.

**As written, fast**: `Make it blue.`

![[models/benchmarks/image edits/quick-edit 2026-12-26 13.20/pictures/blue fast seed 1.png|300]] ![[models/benchmarks/image edits/quick-edit 2026-12-26 13.20/pictures/blue fast seed 2.png|300]]

1024x1024, 20 steps: 0.0 s, 0.0 s (sampling 0.0 s, 0.0 s); changed 12.5%, 12.5% of the picture (meant to change a part).

- Is it blue? yes, yes
- Is it a cup? no, no


## lost

**As written**: `Paint it.`

It could not be drawn: its picture, `nowhere.png`, is not beside the prompt note

Not drawn rewritten: the model's note has nothing under `## Prompt guide`.

