# Benchmark of photo-xl, 2026-12-26 13.20

Pictures suite version 1, seeds 20261130 and on. The model's settings are those of its note ([[models/photo-xl|photo-xl]]), decoded with the server's fast decoder. Prompts were rewritten by [[models/official|official]], the Prompt writer, for the model's prompt guide. 

> [!quote]- The prompt guide, as the Prompt writer was given it
> Tags.
>
> ## Order
>
> - one

## In all

- **3 could not be made**, so the checks passed are out of fewer pictures than a run where all were: `cat` finish; `dog` as written; `dog` as written, fast. Why is said under each.

## cat

**As written**: `A cat
with a `hat`.`

![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/cat written seed 1.png|300]] ![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/cat written seed 2.png|300]]

1024x1024, 20 steps: 0.0 s, 0.0 s (sampling 0.0 s, 0.0 s).

**Rewritten**: `tags, A cat with a `hat`.` (rewritten in 0.0 s)

![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/cat rewritten seed 1.png|300]] ![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/cat rewritten seed 2.png|300]]

1024x1024, 20 steps: 0.0 s, 0.0 s (sampling 0.0 s, 0.0 s).

**As written, fast**: `A cat
with a `hat`.`

![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/cat fast seed 1.png|300]] ![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/cat fast seed 2.png|300]]

1024x1024, 20 steps: 0.0 s, 0.0 s (sampling 0.0 s, 0.0 s).

**Fix hands** on the first picture as written, 0.0 s (1 hand redrawn):

![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/cat hands fixed.png|300]]

Finish could not run: no room


## dog

**As written**: `A dog.`

![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/dog written seed 1.png|300]]

The rest could not be made:

It could not be drawn: ComfyUI stopped while drawing:

```
loaded

OutOfMemory
```

**Rewritten**: `tags, A dog.` (rewritten in 0.0 s)

![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/dog rewritten seed 1.png|300]] ![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/dog rewritten seed 2.png|300]]

1024x1024, 20 steps: 0.0 s, 0.0 s (sampling 0.0 s, 0.0 s).

**As written, fast**: `A dog.`

![[models/benchmarks/text to image/photo-xl 2026-12-26 13.20/pictures/dog fast seed 1.png|300]]

The rest could not be made:

It could not be drawn: ComfyUI stopped while drawing:

```
loaded

OutOfMemory
```

