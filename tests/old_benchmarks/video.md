# Benchmark of ltx, 2026-12-26 13.20

Pictures suite version 1, seeds 20261130 and on. The model's settings are those of its note ([[models/ltx|ltx]]), decoded with the server's fast decoder. The checks were answered by looker, a vision model, which can be wrong: look at the pictures. No prompt was rewritten: the model's note has nothing under `## Prompt guide`. 

## In all

- Checks passed as written: 2 of 2.
- What the clips as written had to keep on their first, middle and last frames held 2 times of 2.
- Movement: 12.5% between frames on average (near 0, a clip that hardly moves); first to last frame: 12.5% (very high on a short clip, one that falls apart).

## By what it tests

| Tests | As written |
|---|---|
| hands | 4/4 |

## wave

**As written**: `She waves.`

![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/wave written seed 1.mp4|300]] ![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/wave written seed 2.mp4|300]]

Seed 1, first, middle and last frames: ![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/frames/wave written seed 1 first.png|160]] ![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/frames/wave written seed 1 middle.png|160]] ![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/frames/wave written seed 1 last.png|160]]

Seed 2, first, middle and last frames: ![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/frames/wave written seed 2 first.png|160]] ![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/frames/wave written seed 2 middle.png|160]] ![[models/benchmarks/text to video/ltx 2026-12-26 13.20/videos/frames/wave written seed 2 last.png|160]]

Movement 12.5%, 12.5%; first to last 12.5%, 12.5%; 2.04 s at 24 frames a second.

1024x1024, 20 steps: 0.0 s, 0.0 s (sampling 0.0 s, 0.0 s).

- Is she waving? yes, yes
- Throughout: Is it a woman? kept, kept

Not drawn rewritten: the model's note has nothing under `## Prompt guide`.

