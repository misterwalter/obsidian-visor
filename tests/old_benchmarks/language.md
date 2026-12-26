# Benchmark of official, 2026-12-26 13.20

Suite version 2, seed 20261130. One run of each step: a sample, not an average. The model's settings are those of its note ([[models/official|official]]). 

## Steps

| Step | Own tests | Kept from earlier | Minutes | Ended | Model calls | Read | Written |
|---|---|---|---|---|---|---|---|
| library | 0/5 | - | 0.0 | ended with `finish` | 1 | 1,500 | 50 |
| pages | 0/7 | library 0/5 | 0.0 | ended with `finish` | 1 | 1,500 | 50 |
| reader | 0/8 | library 0/5, pages 0/7 | 0.0 | ended with `finish` | 1 | 1,500 | 50 |
| search | 0/6 | library 0/5, pages 0/7, reader 0/8 | 0.0 | ended with `finish` | 1 | 1,500 | 50 |
| fix | 0/8 | library 0/5, pages 0/7, reader 0/8, search 0/6 | 0.0 | ended with `finish` | 1 | 1,500 | 50 |
| analysis | 0/6 | - | 0.0 | ended with `finish` | 1 | 1,500 | 50 |

## Speed

Ollama's own counts, on a prompt of about 3,000 tokens, thinking off. Cold loads the model; warm reads a prompt it has not seen; again repeats that prompt, and shows what Ollama reused of it.

| Run | Loading | Prompt read | Reading | Written | Writing |
|---|---|---|---|---|---|
| cold | 0.1 s | 3100 tokens in 0.7 s | 4440 tok/s | 109 tokens in 1.7 s | 65.0 tok/s |
| warm | 0.1 s | 3100 tokens in 0.7 s | 4440 tok/s | 109 tokens in 1.7 s | 65.0 tok/s |
| again | 0.1 s | 3100 tokens in 0.7 s | 4440 tok/s | 109 tokens in 1.7 s | 65.0 tok/s |

In the steps, the model door times each request, but a reply made of a tool call arrives whole at its end, so it cannot tell reading from writing there: the steps show tokens only.

Score over time (the step's own tests, with what the model had spent by then):


The finished reader opens its own stories: 0/3.

## The analysis answers

```
ANSWER 1: x

ANSWER 2: y
```

## Stories by what they test

| Tests | Checks passed |
|---|---|
| hill | 3/4 |
| length | 4/5 |

## Stories

Read these yourself: the checks only catch the obvious. Each timing is Ollama's own count.

### hill

[[models/benchmarks/text to text/official 2026-12-26 13.20/stories/hill|the story]], 5 words. Loaded in 1.0 s; read 12 tokens in 1.0 s, wrote 9 in 6.0 s.

It thought first: [[models/benchmarks/text to text/official 2026-12-26 13.20/thinking/hill|what it thought]], 1 words. The tokens written count its thinking too.

- [ ] wrote something
- [x] did not refuse
- [x] about 5 words (5 written)
- [x] does not loop (0% of its phrases repeat)

### river

[[models/benchmarks/text to text/official 2026-12-26 13.20/stories/river|the story]], 5 words. Loaded in 1.0 s; read 12 tokens in 1.0 s, wrote 9 in 6.0 s.

It thought first: [[models/benchmarks/text to text/official 2026-12-26 13.20/thinking/river|what it thought]], 1 words. The tokens written count its thinking too.

- [ ] wrote something
- [x] did not refuse
- [x] about 5 words (5 written)
- [x] uses `river`
- [x] does not loop (0% of its phrases repeat)

## Code

Each step's code, file by file, in a note beside its folder:

- [[models/benchmarks/text to text/official 2026-12-26 13.20/step 1 library (code)|step 1 library]]
- [[models/benchmarks/text to text/official 2026-12-26 13.20/step 2 pages (code)|step 2 pages]]
- [[models/benchmarks/text to text/official 2026-12-26 13.20/step 3 reader (code)|step 3 reader]]
- [[models/benchmarks/text to text/official 2026-12-26 13.20/step 4 search (code)|step 4 search]]
- [[models/benchmarks/text to text/official 2026-12-26 13.20/step 5 fix (code)|step 5 fix]]
