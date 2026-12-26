Kind: image
File: DreamShaper_8_pruned.safetensors
Family: sd15
Steps: 25
CFG: 7.0
Sampler: dpmpp_2m
Scheduler: karras
Clip skip:
Prefix:
Negative:
Size: 512x768
Text encoder:
VAE:
Download: https://huggingface.co/Lykon/DreamShaper/resolve/main/DreamShaper_8_pruned.safetensors
SHA-256: 879db523c30d3b9017143d56705015e15a2cb5628762c11d086fed9538abd7fd

- [ ] Fast (it has a fast mode, in a few steps with its add-on: used unless a note ticks `Full quality`)
- [ ] V-pred (it is a v-prediction model)
- [x] Default (a note that names no model of this kind gets this one)
- [ ] Fetch (visor downloads what is missing, one download at a time, even while a job runs)
- [ ] Delete (visor deletes it from this server when it is next idle, and keeps this note)
- [ ] Benchmark (visor begins a new benchmark of it when it is next idle, unticks this, and adds the result under `## Benchmarks` below)

On this server:

## Prompt guide

Comma-separated descriptive phrases, the subject first, then the setting, the light, the colours and the style, under about 60 words; SD 1.5 reads little past the first 75 tokens. Example: a red fox in a snowy birch forest, morning light, soft mist, oil painting, warm colours

## About

DreamShaper 8 (SD 1.5): general, painterly to photographic, with some fun AI jank if you're into that, and quick on a processor (about 2 GB).
