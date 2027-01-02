#!/usr/bin/env python3
"""The models visor can use: each a note of the owner's in the notes' models folder.

Which models a server has, and what the owner calls them and thinks of them, are
the owner's business, so they live in the notes and never in this repository. A
model's note says what kind of model it is and how to run it, a line to a setting,
then `## About` in the owner's own words, and for a model that is given prompts, a
`## Prompt guide`. Visor reads the notes, writes each back in a standard form once it
has been left alone a while (as it does a character's own note), and adds what it found
on the server: `On this server: yes`. What it cannot read among the settings it keeps,
marked `UNUSED`.

    Kind: image                        Kind: language
    File: some-model.safetensors       Thinking
    Family: sdxl                       - [ ] off
    Fast: yes                          - [x] on
    ...                                ## Modelfile: FROM qwen3:8b

A model's name is its note's file name, and nothing else. A language or vision model is
registered in Ollama under that name, from the recipe in its note.

Every list of models visor shows or checks against is made from these notes: the
samples, a character's own note, what a run is told, the settings each harness is
given (harness_settings), and what the media door offers.
"""

import configparser
import json
import os
import re

import notefiles
import settings

PANEL_HINT = ("*(Optional. What this model is good for, in your own words: it is shown beside the model's name "
              "wherever visor offers a choice of models.)*")
ABOUT = "## About"
# How to write a prompt for a model that draws, edits or makes video, in the owner's words: a section of its own, so
# that it can be as long as they like, with lists and headings in it.
PROMPT_GUIDE = "## Prompt guide"
GUIDE_HINT = ("*(Optional. How to write a prompt for this model, in your own words and as long as you like: tags or "
              "sentences, in what order, an example. Whatever writes a prompt for it is given all of this.)*")
# A language model's recipe, in its note: the Modelfile Ollama registers it from.
MODELFILE = "## Modelfile"
# The results of the benchmarks a language model has had: a table visor adds a row to, kept as it is (benchmarks.py).
BENCHMARKS = "## Benchmarks"
# Where the parts of a model come from: a table in its note, a row for each.
DOWNLOADS = "## Downloads"
DOWNLOADS_HINT = ("*(Where each of this model's other files comes from, for `Fetch`: the address it "
                  "downloads from and its SHA-256, as `Download:` and `SHA-256:` above are for the main file.)*")
DECODER_HINT = "*(Where each of this decoder's files comes from, for `Fetch`: the address it downloads from and its SHA-256.)*"
# The lines that name a part of a model, a file of its own beside the main one, and the folder of the
# models folder it goes in (ComfyUI's layout): (key, the line as written, folder). Each can be fetched
# as the main file is, from its row in the note's Downloads table.
PARTS = (("text encoder", "Text encoder", "text_encoders"), ("vae", "VAE", "vae"), ("fast lora", "Fast LoRA", "loras"))
# Where a section visor reads begins: the settings are above the first, and a prompt guide, which may have headings of
# its own, runs to the next.
SECTION = re.compile("\n(?:" + "|".join(map(re.escape, (PROMPT_GUIDE, ABOUT, DOWNLOADS, MODELFILE, BENCHMARKS)))
                     + r")[ \t]*(?=\n|\Z)", re.IGNORECASE)
# The titles of the warnings visor puts at the top of a note, dropped when it is read.
BROKEN = "Visor cannot use this model until this is fixed"
NO_SYSTEM = "The recipe's `SYSTEM` line has no effect"
WARNINGS = re.compile(r"^> \[!warning\] (?:" + re.escape(BROKEN) + "|" + re.escape(NO_SYSTEM)
                      + r")[^\n]*(?:\n>[^\n]*)*\n?", re.MULTILINE)
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,40}")
YES = ("yes", "true", "on")
# The context length Ollama gives a model whose Modelfile sets no num_ctx.
OLLAMA_CONTEXT = 4096
# What visor suggests a language model's num_ctx be: what the harnesses are set for.
SUGGESTED_CONTEXT = 65536
NO = ("no", "false", "off", "")

# The on/off lines of a model's note, written as boxes of their own (read back as yes or no), and
# what ticking each does.
SWITCHES = {"fast": "it has a fast mode, in a few steps with its add-on: used unless a note ticks `Full quality`",
            "v-pred": "it is a v-prediction model",
            "default": "a note that names no model of this kind gets this one",
            "fetch": "visor downloads what is missing, one download at a time, even while a job runs",
            "delete": "visor deletes it from this server when it is next idle, and keeps this note",
            "benchmark": "visor begins a new benchmark of it when it is next idle, unticks this, and adds the result under "
                         "`## Benchmarks` below"}

# Each kind of model, and its lines: (name, what it stands at when the note leaves it out).
# "On this server" is visor's to write: what it found. Every kind has `Fetch` and `Delete` (tests/test_models.py holds
# them to it).
LINES = {
    "language": [("Fetch", "no"), ("Delete", "no"), ("Benchmark", "no")],
    "image": [("File", ""), ("Family", "sdxl"), ("Fast", "no"), ("Steps", ""), ("CFG", ""), ("Sampler", ""),
              ("Scheduler", ""), ("Clip skip", ""), ("Prefix", ""), ("Negative", ""), ("Size", ""),
              ("V-pred", "no"), ("Text encoder", ""), ("VAE", ""), ("Default", "no"), ("Download", ""), ("SHA-256", ""), ("Fetch", "no"), ("Delete", "no"),
              ("Benchmark", "no")],
    "lora": [("File", ""), ("Family", "sdxl"), ("Trigger", ""), ("Strength", "1.0"), ("Download", ""), ("SHA-256", ""), ("Fetch", "no"), ("Delete", "no")],
    "vision": [("Default", "no"), ("Fetch", "no"), ("Delete", "no")],
    "edit": [("File", ""), ("Family", "qwen-image-edit"), ("Text encoder", ""), ("VAE", ""), ("Fast LoRA", ""),
             ("Fast steps", "4"), ("Steps", "20"), ("CFG", "2.5"), ("Shift", "3"), ("Sampler", "euler"),
             ("Scheduler", "simple"), ("Default", "no"), ("Download", ""), ("SHA-256", ""), ("Fetch", "no"), ("Delete", "no"),
             ("Benchmark", "no")],
    "video": [("File", ""), ("Family", "wan"), ("Text encoder", ""), ("Steps", ""), ("CFG", ""), ("Sampler", ""),
              ("Scheduler", ""), ("Sigmas", ""), ("Shift", ""), ("Frames per second", ""), ("Size", ""), ("Prefix", ""),
              ("Negative", ""), ("Default", "no"), ("Download", ""), ("SHA-256", ""), ("Fetch", "no"), ("Delete", "no"),
              ("Benchmark", "no")],
    # An upscaler: what enlarges a finished picture, whichever model drew it.
    "upscaler": [("File", ""), ("Scale", ""), ("Default", "no"), ("Download", ""), ("SHA-256", ""), ("Fetch", "no"), ("Delete", "no")],
    # A decoder: what turns a drawing's latent into the picture, for each family of image model. A line names a tiny
    # decoder (APPROX) or a VAE file; empty, it is the model's own.
    # Left out, its Fetch is ticked, unlike every other kind's: a tiny decoder is a few MB, and no use without its files.
    "decoder": [("SD15", ""), ("SDXL", ""), ("Chroma", ""), ("Anima", ""), ("MOSS", ""), ("Fetch", "yes"), ("Delete", "no")],
}
KINDS = tuple(LINES)
# The kinds of model that are files in ComfyUI's models folder, and those that live in Ollama.
FILE_KINDS = ("image", "lora", "edit", "video", "upscaler", "decoder")
# The kinds a prompt is written for, each with a prompt guide in its note.
GUIDED = ("image", "edit", "video")
OLLAMA_KINDS = ("language", "vision")
# The image families visor can draw with, and the folder of the models folder each one's
# main file is in (ComfyUI's layout). One in diffusion_models/ is three files: the model, its text encoder and its VAE.
FAMILIES = {"sd15": "checkpoints", "sdxl": "checkpoints", "chroma": "diffusion_models", "auraflow": "diffusion_models",
            "anima": "diffusion_models", "moss": "diffusion_models"}
# How each is named to the owner.
FAMILY_NAMES = {"sd15": "SD 1.5", "sdxl": "SDXL", "chroma": "Chroma", "auraflow": "AuraFlow", "anima": "Anima", "moss": "MOSS"}
# The families Fix hands and Finish work with: those sampled as KSampler samples them (media._loaded_model) and tried with
# both. Chroma samples in a way of its own, and neither has been tried with AuraFlow or MOSS.
IMPROVES = ("sdxl", "sd15", "anima")
IMPROVES_SAID = ", ".join(FAMILY_NAMES[f] for f in IMPROVES[:-1]) + f" and {FAMILY_NAMES[IMPROVES[-1]]}"
# The families of model that edit a picture by instruction (media.edit).
EDIT_FAMILIES = ("qwen-image-edit", "instruct-pix2pix")
# Edit families that edit one picture with no others to go by, and whose model is always one checkpoint.
ONE_PICTURE_EDITS = ("instruct-pix2pix",)


def one_file(family, text_encoder, vae):
    """Whether an edit model is one checkpoint in the models folder's checkpoints/, its text encoder and
    decoder inside: always for a one-picture family, and for a Qwen-Image-Edit one when its note names
    neither (an all-in-one merge). Otherwise it is three files: a diffusion model in diffusion_models/,
    its text encoder and its decoder."""
    return family.lower() in ONE_PICTURE_EDITS or not (text_encoder or vae)
# The tiny decoders ComfyUI knows by name, when the models folder's vae_approx/ has their encoder and decoder files
# (TAESD, by madebyollin): the first part of each file's name. The decoder note names one for a family of image model;
# any other name is a VAE file in vae/.
APPROX = {"taesd": "SD 1.5", "taesdxl": "SDXL", "taef1": "Flux and Chroma"}
# Where each tiny decoder's two files come from, {the file's name without its ending: (address, SHA-256)}: what a decoder
# note's Downloads row says until its owner writes another. None for taef1, which is published as .pth alone (that can run
# code when loaded) or in a layout ComfyUI does not read.
_TAESD = "https://huggingface.co/madebyollin/{0}/resolve/main/{0}_{1}.safetensors"
APPROX_FILES = {
    "taesd_encoder": (_TAESD.format("taesd", "encoder"), "160d90c61c3a5ce50fe2cbe6404b3429f5763772d61b38523cc37e1525b4e19f"),
    "taesd_decoder": (_TAESD.format("taesd", "decoder"), "f0fb51dd10d41c26612c070fa0b52ea0215a5ff90792134b4971109dd713c019"),
    "taesdxl_encoder": (_TAESD.format("taesdxl", "encoder"), "9f37c0b28f72ec4ca835dc7dbf05255bdf323cde8cf12a304674f106466c98ef"),
    "taesdxl_decoder": (_TAESD.format("taesdxl", "decoder"), "f6013131e7eb412ef20113f1acc2ea7d3e47e53196ca0530fa65d9b61d814b61"),
}
# What a decoder note has a line for: the image families (FAMILIES), in the order of its lines.
DECODER_FAMILIES = ("sd15", "sdxl", "chroma", "anima", "moss")
# A family that draws in another's latent space, and so is decoded by that family's line of a decoder note: AuraFlow
# (Pony V7) draws in SDXL's, with SDXL's VAE.
DECODES_AS = {"auraflow": "sdxl"}


def decoder_family(family):
    """The decoder note's line an image model of this family is decoded by."""
    return DECODES_AS.get(family, family)
# The families of model that make video (media.video), each one checkpoint in the models folder's
# checkpoints/: an LTX-Video one holds its decoder, and takes a T5 text encoder of its own (`Text
# encoder:`); a Wan one, as an all-in-one merge, holds its text encoder and decoder too.
VIDEO_FAMILIES = ("ltxv", "wan")
# `Ollama:` was a language or vision model's name in Ollama, before that was its note's: read from an older
# note only to become its recipe (read). `Prompt guide:` was a line among the settings, before it had a section.
# `Thinks` and `Max tokens:` were a language model's, before its `Thinking` boxes and before answers had no cap.
WORDS = ("kind", "on this server", "ollama", "prompt guide", "thinking", "thinks", "max tokens") + tuple(dict.fromkeys(n.lower() for lines in LINES.values() for n, _ in lines))
# A model note's guide (settings.guide), folded away below its settings: what the model is and where it is named,
# then a row for each of its lines (the line, what it does, what it stands at when left empty).
LEAD = {"language": "**A language model, `{name}`.** It writes and answers. A note or a project names it on "
                    "its `Model:` line.",
        "image": "**An image model, `{name}`.** It draws pictures. An Image note names it on its `Model:` line.",
        "lora": "**A LoRA, `{name}`.** An add-on that teaches the image models of its family a character or a "
                "style. An Image note names it under `LoRA`, with any strength of its own after it, and a "
                "character's note on its `LoRA:` line.",
        "vision": "**A vision model, `{name}`.** It looks at pictures, to check them and caption them.",
        "edit": "**An edit model, `{name}`.** It changes a picture by instruction. An Edit or Character set note "
                "names it on its `Model:` line.",
        "video": "**A video model, `{name}`.** It makes a short video from what happens and a picture or video to "
                 "start from. A Video note names it on its `Model:` line.",
        "upscaler": "**An upscaler, `{name}`.** It enlarges a finished picture, whichever model drew it, and sharpens it as it "
                    "was trained to. An Image note names it under `Upscaler`, for its `Upscale` and `Finish` boxes.",
        "decoder": "**A decoder, `{name}`.** It turns what a drawing model made, its latent, into the picture. A tiny "
                   "one is quick and a little rougher; a full one is slow and finer. An Image note names it on its "
                   "`Decoder:` line, and `VISOR.md` says which one is the fast one and which the full one."}
HOW = ("Its name is this note's file name{ollama}. Change a value after its colon: a minute after you stop editing, "
       "visor writes the note back in this form, with any line you left out added. `On this server` is visor's, "
       "what it found here. `## About` is yours: its first sentence is shown beside the model's name wherever "
       "visor offers a choice of models.")
FETCH = ("**Fetch.** Give the address the file downloads from and its SHA-256, and tick `Fetch`: visor downloads "
         "it through the VPN, one download at a time and even while a job runs, and keeps it only if the hash matches. A model of several files "
         "has a row for each of the others under `## Downloads`.")
DECODER_FETCH = ("**Fetch.** Each file the lines above name has a row under `## Downloads`: give the address it downloads from and "
                 "its SHA-256. Visor fills in those it knows, the tiny decoders for SD 1.5 and SDXL. It downloads them through the "
                 "VPN, one at a time and even while a job runs, and keeps a file only if the hash matches. Until a family's files "
                 "are here, its pictures are decoded by the model's own decoder.")
RECIPE = ("**Its recipe**, a `## Modelfile` section at the end with a code block, is registered in Ollama under "
          "this note's name whenever it changes. `FROM` says which weights it is made from: a model in Ollama's "
          "library, such as `qwen3:8b`, or a file. `PARAMETER num_ctx` is its context length, how "
          "much it can see at once, and the one place that is set: visor reads it back from Ollama for the agents, "
          f"chats and games. The harnesses are set for {SUGGESTED_CONTEXT}: much less and they spend their time "
          "summarising, more takes more memory, and Ollama gives no more than the weights were trained for. With "
          f"none, Ollama uses {OLLAMA_CONTEXT}. A `SYSTEM` line has no effect: visor sends its own instructions "
          "with every request.")
SEER_RECIPE = ("**Its recipe**, a `## Modelfile` section at the end with a code block, is registered in Ollama under "
               "this note's name whenever it changes. `FROM` says which weights it is made from: a model in Ollama's "
               "library, such as `qwen2.5vl:7b`, or a file.")
_STEPS = ("`Steps:`, `CFG:`, `Sampler:`, `Scheduler:`", "How it draws: how many steps, how closely it follows the "
          "prompt, and ComfyUI's sampler and scheduler.")
_FILE_ROWS = [("`Download:`, `SHA-256:`", "Where the main file comes from, and its hash, for `Fetch`.", ""),
              ("`Default`, a box", "Ticked: a note that names no model of this kind gets this one.", "Unticked"),
              ("`Fetch`, a box", "Ticked: visor downloads what is missing, one download at a time, even while a job runs.", "Unticked"),
              ("`Delete`, a box", "Ticked: visor deletes the files this note names from this server when it is next "
                                  "idle, keeping any another note names too, then unticks it and `Fetch`. The note "
                                  "stays: tick `Fetch` to download them again.", "Unticked")]
# Deleting a language or vision model: the model, and the weights its recipe is made from, unless another note
# uses them (then nothing, since visor would only register the model again from them).
_THINKING = ("`Thinking`, boxes", "How much the model thinks before it answers. The choices are the levels Ollama reports for it, "
                                "filled in once Ollama has the model. Tick one: everything that uses this model does so at "
                                "that level. More thinking is slower, and usually better. Two notes can be made `FROM` the "
                                "same weights at different levels, and take no more space than one.", "The model's own default")
_OLLAMA_DELETE = ("`Delete`, a box", "Ticked: visor removes it from Ollama when it is next idle, with the weights "
                                     "its recipe is made from, then unticks it and `Fetch`. What another note uses "
                                     "too stays. The note stays: tick `Fetch` to bring it back.", "Unticked")
ROWS = {
    "language": [
        _THINKING,
        ("`Fetch`, a box", "Ticked: visor gets the weights through Ollama (directly, not through the VPN).",
         "Unticked"),
        _OLLAMA_DELETE,
        ("`Benchmark`, a box", "Ticked: visor tests the model when it is next idle: it writes the stories "
                               "of the prompts in `models/benchmarks/text to text/`, and builds a small story reader in "
                               "steps, graded by tests it does not see. The result is a row under `## Benchmarks`, "
                               "with the date, and a link to the details. The box is unticked as it begins: each tick is "
                               "a new benchmark. About an hour, with the model and its server to itself "
                               "([Benchmarks](docs/benchmarks.md)).",
         "Unticked")],
    "image": [
        ("`File:`", "The model's file, in the models folder's `checkpoints/` (one of three files, as Chroma, AuraFlow, Anima and MOSS "
                    "are, in `diffusion_models/`).", ""),
        ("`Family:`", f"What kind of model it is: {', '.join(FAMILIES)}. An Image note's `Fix hands` and `Finish` "
                      f"work with the {IMPROVES_SAID} models, {{improves}}.", "sdxl"),
        ("`Fast`, a box", "Ticked: an SDXL model draws in 8 steps with its speed-up add-on, unless a note ticks "
                          "`Full quality`.", "Unticked"),
        (*_STEPS, "30, 4, dpmpp_2m_sde, karras (Anima: 30, 4, er_sde, simple; MOSS: 25, 2.5, er_sde, simple)"),
        ("`Clip skip:`", "How many of the text encoder's last layers to skip: Pony models want 2.", "None skipped"),
        ("`Prefix:`", "Words put before every prompt, such as Pony's `score_9, score_8_up,`.", ""),
        ("`Negative:`", "What to keep out, when a note says nothing after its own `Negative:`.", "Visor's own"),
        ("`Size:`", "Its picture size, as 832x1216, when a note asks for none.", "1024x1024 (SD 1.5: 512x768)"),
        ("`V-pred`, a box", "Ticked: it is a v-prediction model, as some SDXL fine-tunes are.", "Unticked"),
        ("`Text encoder:`, `VAE:`", "The other two files of a model of three: Chroma, AuraFlow, Anima or MOSS.", ""),
        *_FILE_ROWS,
        ("`## Prompt guide`, below", "How to write a prompt for it, in your words and as long as you like: tags or "
                                     "sentences, in what order, an example. Narrators and characters are given it "
                                     "when they write one, and the Prompt writer chosen in `VISOR.md` rewrites "
                                     "characters' appearances to suit it.", ""),
        ("`Benchmark`, a box", "Ticked: visor tests the model when it is next idle: it draws each prompt in "
                               "`models/benchmarks/text to image/`, in the ways and as many times as `VISOR.md`'s benchmark "
                               "settings say: in fast mode if it has one, in full mode, and as the Prompt writer rewrites it "
                               "for this model's prompt guide; each is timed, and Fix hands and Finish on one. The "
                               "pictures are for you to judge: nothing checks them. The result is a row under "
                               "`## Benchmarks`, with a link to the pictures. The box is unticked as it begins: each tick "
                               "is a new benchmark. Hours, on a processor ([Benchmarks](docs/benchmarks.md)).", "Unticked")],
    "lora": [
        ("`File:`", "The LoRA's file, in the models folder's `loras/`.", ""),
        ("`Family:`", f"The image models it adds onto: {', '.join(FAMILIES)}.", "sdxl"),
        ("`Trigger:`", "The words it was trained on, put into the prompt whenever it is used.", ""),
        ("`Strength:`", "How strongly it pulls, from 0 to 2, where an Image note gives no other.", "1.0"),
        _FILE_ROWS[0], *_FILE_ROWS[2:]],
    "vision": [
        _THINKING,
        _FILE_ROWS[1],
        ("`Fetch`, a box", "Ticked: visor gets the weights through Ollama (directly, not through the VPN).",
         "Unticked"),
        _OLLAMA_DELETE],
    "edit": [
        ("`File:`", "The model's file: in `diffusion_models/` beside its text encoder and VAE, or in `checkpoints/` "
                    "when it is one file with them inside.", ""),
        ("`Family:`", f"What kind of model it is: {', '.join(EDIT_FAMILIES)}.", "qwen-image-edit"),
        ("`Text encoder:`, `VAE:`", "Its other two files. Leave both empty when `File:` holds them.", ""),
        ("`Fast LoRA:`, `Fast steps:`", "Its speed-up add-on, and the steps it takes with it, used unless a note "
                                        "ticks `Full quality`.", "None, 4"),
        (*_STEPS, "20, 2.5, euler, simple"),
        ("`Shift:`", "How its sampling leans towards the big shapes first.", "3"),
        *_FILE_ROWS,
        ("`## Prompt guide`, below", "An explanation of what inputs the model expects, usually a question of prose vs "
                                     "tags, as long as you like. The Prompt writer chosen in `VISOR.md` rewrites "
                                     "characters' appearances to match.", ""),
        ("`Benchmark`, a box", "Ticked: visor tests the model when it is next idle: it makes each edit in "
                               "`models/benchmarks/image edits/`, in the ways and as many times as `VISOR.md`'s benchmark "
                               "settings say: in fast mode if it has a fast LoRA, in full mode, and as the Prompt writer "
                               "rewrites it for this model's prompt guide; the vision model answers each edit's `Check:` questions, "
                               "and how much of the picture changed is measured. "
                               "The result is a row under `## Benchmarks`, with a link to the pictures. The box is unticked "
                               "as it begins: each tick is a new benchmark ([Benchmarks](docs/benchmarks.md)).", "Unticked")],
    "video": [
        ("`File:`", "The model's file, in the models folder's `checkpoints/`.", ""),
        ("`Family:`", f"What kind of model it is: {', '.join(VIDEO_FAMILIES)}.", "wan"),
        ("`Text encoder:`", "An LTX-Video model's T5 text encoder. A Wan merge holds its own.", ""),
        (*_STEPS, "Its family's own"),
        ("`Sigmas:`", "The noise schedule a model made for few steps was trained with, as numbers from 1 down to 0.",
         "Worked out from `Steps:`"),
        ("`Shift:`", "How its sampling leans towards the big shapes first.", "Its family's own"),
        ("`Frames per second:`, `Size:`", "The video's speed and size, as 832x480.", "Its family's own"),
        ("`Prefix:`, `Negative:`", "As for an image model: words before every prompt, and what to keep out.", ""),
        *_FILE_ROWS,
        ("`## Prompt guide`, below", "How to write a prompt for it, in your words and as long as you like.", ""),
        ("`Benchmark`, a box", "Ticked: visor tests the model when it is next idle: it makes each clip in "
                               "`models/benchmarks/text to video/`, as many times as `VISOR.md`'s benchmark settings say, as "
                               "written and as the Prompt writer rewrites it for this model's prompt guide. A video model has "
                               "full mode only, so with that unticked there it waits. The "
                               "vision model answers each prompt's `Check:` questions of the last frame and `Keep:` "
                               "questions of the first, middle and last, "
                               "and how much the clip moves is measured. The result is a row under `## Benchmarks`, "
                               "with a link to the clips. The box is unticked as it begins: each tick is a new benchmark "
                               "([Benchmarks](docs/benchmarks.md)).",
         "Unticked")],
    "upscaler": [
        ("`File:`", "The upscaler's file, in the models folder's `upscale_models/`.", ""),
        ("`Scale:`", "How many times larger each side of the picture comes out, such as 2 or 1.5: what the upscaler makes is "
                     "brought to that size.", "The upscaler's own, mostly 2 or 4"),
        *_FILE_ROWS],
    "decoder": [
        (", ".join(f"`{name}:`" for name, _ in LINES["decoder"] if name.lower() in DECODER_FAMILIES), f"The decoder for an image model of that family: a tiny one, {', '.join('`' + n + '`' for n in APPROX)} "
                                         "(files in the models folder's `vae_approx/`), or a VAE file in `vae/`. "
                                         "Empty: the model's own.", "The model's own"),
        (*_FILE_ROWS[2][:2], "Ticked"), _FILE_ROWS[3]]}


def guide_text(name, model):
    """The guide folded into a model's note."""
    kind = model["kind"]
    improves = ("this one among them" if (model.get("family") or "").lower() in IMPROVES else "not this one")
    table = "| Line | Meaning | If left out |\n|---|---|---|\n" + "".join(
        f"| {line} | {meaning.format(improves=improves)} | {default} |\n" for line, meaning, default in ROWS[kind])
    how = HOW.format(ollama=", and what it is registered as in Ollama" if kind in OLLAMA_KINDS else "")
    parts = [LEAD[kind].format(name=name) + " " + how, table.rstrip("\n")]
    parts.append(RECIPE if kind == "language" else SEER_RECIPE if kind == "vision" else
                 DECODER_FETCH if kind == "decoder" else FETCH if kind in FILE_KINDS else "")
    article = "an" if kind[0] in "aeiou" else "a"
    return settings.guide(f"How {article} {kind} model's note works", "\n\n".join(p for p in parts if p))


def system_ignored(model):
    """Whether a language model's recipe has a SYSTEM line, which visor's own instructions always replace."""
    return bool(re.search(r"^\s*SYSTEM\b", model.get("modelfile") or "", re.MULTILINE | re.IGNORECASE))


# The kinds of model a `Benchmark` box tests (dispatcher/benchmarks.py), each keeping its results under `## Benchmarks`.
BENCHMARKED = ("language", "image", "edit", "video")


def blank(kind):
    model = dict({name.lower(): default for name, default in LINES[kind]}, kind=kind, about="", unused=[])
    if kind in OLLAMA_KINDS:
        model.update({"modelfile": "", "thinking": "", "levels": {}, "boxes": []})
    if kind in BENCHMARKED:
        model["benchmarks"] = ""
    if kind in GUIDED:
        model["prompt guide"] = ""
    return model


def take_section(text, heading, until=re.compile(r"\n## ")):
    """(text without a section, the section's body) for a `## ` section of a note, wherever it stands, up to the
    next heading `until` finds."""
    found = re.search(r"\n" + re.escape(heading) + r"[ \t]*(?=\n|\Z)", text, re.IGNORECASE)
    if not found:
        return text, ""
    rest = text[found.end():]
    following = until.search(rest)
    body, after = (rest[:following.start()], rest[following.start():]) if following else (rest, "")
    return text[:found.start()] + after, body.strip()


def read(text):
    """What a model's note says: (the model's settings, problems). Settings are the note's
    own words, lower-cased keys; read_* turn them into what the rest of visor uses."""
    text, results = take_section(text, BENCHMARKS)
    text, _, recipe = text.partition("\n" + MODELFILE)  # at the end, with or without an About before it
    text = WARNINGS.sub("", settings.drop_guide(text))
    said = _standing(SECTION.split(text, maxsplit=1)[0]).get("kind") or ""
    kind = said.lower()
    if kind not in LINES:
        return None, [f"`Kind: {said}` is not a kind of model visor knows: use {', '.join(KINDS)}."]
    model = blank(kind)
    listed, unused = "", []
    if kind in GUIDED:
        text, guide = take_section(text, PROMPT_GUIDE, until=SECTION)
        model["prompt guide"] = guide.replace(GUIDE_HINT, "").strip()
    if kind in FILE_KINDS:
        text, listed = take_section(text, DOWNLOADS)
    top, _, about = text.partition("\n" + ABOUT)
    if kind in GUIDED:
        top, older = _guide_lines(top, kind)
        for guide in older:
            if not model["prompt guide"]:
                model["prompt guide"] = guide
            elif guide != model["prompt guide"]:
                unused += [line.strip() for line in f"Prompt guide: {guide}".splitlines() if line.strip()]
    found = _standing(top)
    model.update({k: v for k, v in found.items() if k in model and k != "prompt guide"}, kind=kind)
    model["unused"] = unused + unused_lines(top, kind)
    if kind in BENCHMARKED:
        model["benchmarks"] = results
    model["about"] = about.replace(PANEL_HINT, "").strip()
    downloads = downloads_of(listed)
    if downloads:
        model["downloads"] = downloads
    if kind in OLLAMA_KINDS:
        settle_thinking(model, _thinking_boxes(top))
        model["modelfile"] = modelfile_of(recipe)
        if not model["modelfile"] and found.get("ollama"):
            # An older note named a model in Ollama to use as it is: now its recipe is made from it.
            model["modelfile"] = f"FROM {found['ollama']}"
    return model, problems_of(model)


# ── How much a model thinks: its `Thinking` boxes ──

# What the boxes say when Ollama does not report a model's levels, but says that it can think; and the level of one that
# cannot.
OFF, ON = "off", "on"


def levels_of(reported, capabilities):
    """The thinking levels a model has, from what Ollama's /api/show says of it: {"names": as its note shows them,
    "default": the one it uses when asked for none, "reported": whether Ollama said so itself}. reported: its `thinking`
    ({"values": [false, "low", ...], "default": ...}), or None; capabilities: its list, or None when Ollama did not
    answer, and then there is nothing to say ({})."""
    def name(value):
        return ON if value is True else OFF if value is False or value is None else str(value).strip().lower()
    names = list(dict.fromkeys(name(value) for value in (reported or {}).get("values") or []))
    if names:
        default = name(reported.get("default"))
        return {"names": names, "default": default if default in names else names[-1], "reported": True}
    if capabilities is None:
        return {}
    return ({"names": [OFF, ON], "default": ON, "reported": False} if "thinking" in capabilities else
            {"names": [OFF], "default": OFF, "reported": True})


def _thinking_boxes(top):
    """A note's `Thinking` boxes, [(ticked, level)]: a level typed on the line is one box, ticked."""
    for entry in settings.scan(top, WORDS)[0]:
        if entry["key"] == "thinking":
            boxes = entry["boxes"] if entry["boxes"] is not None else [(True, entry["value"].strip())] * bool(entry["value"].strip())
            return [(on, level.lower()) for on, level in boxes]
    return []


def settle_thinking(model, boxes, levels=None, standing=None):
    """Set the level a model thinks at, from its note's boxes: `thinking`, and the `levels` there are to choose from.
    levels: what Ollama last said of them (levels_of), else those the boxes name; standing: the level before, which gives
    way to a second one ticked. A level the model does not have is no choice, and the model's own default stands."""
    model["boxes"] = boxes
    model["levels"] = levels = levels or ({"names": [level for _, level in boxes], "default": "", "reported": True} if boxes else {})
    names = levels.get("names") or []
    chosen = settings.choose([(on and level in names, level) for on, level in boxes], standing, unticking=True)[0]
    model["thinking"] = next((level for level in (chosen, standing, levels.get("default")) if level and level in names), "")


def can_think(model):
    """Whether a model has any level to think at."""
    return any(name != OFF for name in (model.get("levels") or {}).get("names") or [])


def thinking(model, allowed=True):
    """The level a model thinks at when it is asked something, or None: it is set to `off`, it cannot, or whoever it
    speaks for may not (a character without `Thinking allowed`)."""
    level = model.get("thinking") or ""
    return level if allowed and level not in ("", OFF) else None


def think(model, allowed=True):
    """The same as Ollama's own API takes it (`think`): a level, true, or false; None leaves it out, for a model that cannot
    think or whose levels visor does not know yet."""
    if not can_think(model):
        return None
    level = thinking(model, allowed)
    return False if level is None else True if level == ON else level


def _thinking_group(model):
    """The `Thinking` boxes of a note, as lines: none until Ollama has said what there is to choose from."""
    levels = model.get("levels") or {}
    names, notes = levels.get("names") or [], {}
    if not names:
        return []
    if levels.get("default"):
        notes[levels["default"]] = "the model's own default"
    if names == [OFF]:
        notes[OFF] = "this model cannot think"
    elif not levels.get("reported"):
        bare = not re.search(r"^\s*RENDERER\b", model.get("modelfile") or "", re.MULTILINE | re.IGNORECASE)
        notes[ON] = ("the model's own default; Ollama names no levels for this recipe"
                     + (", which has no `RENDERER` line" if bare else ""))
    return ["", *settings.group("Thinking", names, model.get("thinking"), notes)]


def _standing(top):
    """The settings a note's top gives, {name: value}: of one written twice, the last."""
    return {e["key"]: e["value"].strip() for e in settings.scan(top, WORDS)[0] if e["boxes"] is None}


def _own(kind):
    """The names of a kind of model's lines, visor's own among them."""
    return ("kind", "on this server", *(("ollama", "thinking") if kind in OLLAMA_KINDS else ()),
            *(name.lower() for name, _ in LINES[kind]))


def _guide_lines(top, kind):
    """(a note's top without its `Prompt guide:` line, the guide written there, if any, in a list): where an older note
    kept it, before it had a section of its own. The lines below it, to the next setting or box, are more of it."""
    lines = top.splitlines()
    entries = settings.scan(top, (*_own(kind), "prompt guide"), unused=True)[0]
    ends = sorted([e["first"] for e in entries] + [len(lines)]
                  + [i for i, line in enumerate(lines) if line.startswith(settings.UNUSED)])
    guides, taken = [], set()
    for entry in entries:
        if entry["key"] == "prompt guide" and not entry["unused"]:
            end = next(i for i in ends if i > entry["first"])
            guides.append("\n".join([entry["value"], *lines[entry["first"] + 1:end]]).strip())
            taken.update(range(entry["first"], end))
    return "\n".join(line for i, line in enumerate(lines) if i not in taken), [guide for guide in guides if guide]


def unused_lines(top, kind):
    """What stands among a note's settings that visor makes nothing of, as written: a line it does not read (an older
    note's `Context:`, or a plain sentence), another kind of model's setting, and one written again further down with
    another value, which is the one that counts. Kept, and marked UNUSED, so that nothing the owner wrote goes missing."""
    lines, entries, start = top.splitlines(), [], 0
    while start < len(lines):
        found, stopped = settings.scan("\n".join(lines[start:]), WORDS, top_only=True, unused=True)
        entries += [(entry, "\n".join(lines[start + entry["first"]:start + entry["last"] + 1])) for entry in found]
        if start + stopped < len(lines) and lines[start + stopped].strip():
            entries.append((None, lines[start + stopped]))  # a plain line, where the scan ends
        start += stopped + 1
    standing, own, kept = _standing(top), _own(kind), []
    for entry, written in entries:
        if entry and entry["key"] == "thinking" and kind in OLLAMA_KINDS and not entry["unused"]:
            continue  # its boxes, whichever way they are written
        if entry and not (entry["unused"] or entry.get("unknown") or entry["boxes"]):
            if entry["key"] == "thinks" or entry["key"] == "max tokens" and entry["value"].strip() == "8192":
                continue  # an older note's, as visor wrote them: the `Thinking` boxes say it now, and answers have no cap
            key, value = entry["key"], entry["value"].strip()
            if not value or entry.get("toggle") or key == "on this server" or key in own and value == standing.get(key):
                continue
        kept.append(re.sub(r"^\s*UNUSED\s+", "", written.strip()))
    return kept


def downloads_of(section):
    """A note's Downloads table: {a part's key: (the address, the SHA-256)}, read by the part each row
    names, so that the file column is only for the owner to see."""
    keys, rows = {label.lower(): key for key, label, _ in PARTS}, {}
    # (a decoder's files, parts_of: each key is its label in lower case)
    keys.update({key: key for family in DECODER_FAMILIES for key in (family, f"{family} encoder", f"{family} decoder")})
    for line in section.splitlines():
        cells = [cell.strip().strip("`").strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].lower() in keys and (cells[2] or cells[3]):
            rows[keys[cells[0].lower()]] = (cells[2], cells[3])
    return rows


def parts_of(model):
    """The files a model's note names beside its main one, which a decoder has none of: [(key, label, file, folder of the
    models folder)], each with a row in the note's Downloads table."""
    if model["kind"] != "decoder":
        return [(key, label, model[key], folder) for key, label, folder in PARTS if model.get(key)]
    found = []
    for label in (name for name, _ in LINES["decoder"] if name.lower() in DECODER_FAMILIES):
        named = (model.get(label.lower()) or "").strip()
        if named.lower() in APPROX:
            found += [(f"{label.lower()} {part}", f"{label} {part}", f"{named.lower()}_{part}.safetensors", "vae_approx")
                      for part in ("encoder", "decoder")]
        elif named:
            found.append((label.lower(), label, named, "vae"))
    return found


def source_of(model, key, file):
    """Where one of parts_of's files comes from, (address, SHA-256): as its row says, else as visor knows a tiny decoder's."""
    said = (model.get("downloads") or {}).get(key)
    return said or (APPROX_FILES.get(os.path.splitext(file)[0]) if model["kind"] == "decoder" else None) or ("", "")


def files(model, models_dir):
    """Every file a model's note names, as visor fetches them: [{"what" (the line naming it), "file",
    "download", "sha-256", "target"}], the main file first, then each part the note names."""
    found = [] if model["kind"] == "decoder" else [
        {"what": "File", "file": model["file"], "download": model.get("download", ""),
         "sha-256": model.get("sha-256", ""), "target": target(model, models_dir)}]
    for key, label, file, folder in parts_of(model):
        address, sha = source_of(model, key, file)
        path = os.path.join(models_dir, folder, file)
        if folder == "vae_approx":
            # (one there in another format counts, and is the note's: decoder_missing)
            path = _approx_file(models_dir, os.path.splitext(file)[0]) or path
        found.append({"what": label, "file": file, "download": address, "sha-256": sha, "target": path})
    return found


def _approx_file(models_dir, stem):
    """The file of a tiny decoder in vae_approx/, in whichever format it is there, or None."""
    folder = os.path.join(models_dir, "vae_approx")
    return next((os.path.join(folder, f) for f in sorted(os.listdir(folder) if os.path.isdir(folder) else [])
                 if f.startswith(stem + ".")), None)


def problems_of(model):
    """What is wrong with a model's settings, said so the owner can fix it in the note."""
    kind, problems = model["kind"], []
    def number(key, low, high, whole=True):
        value = model.get(key, "")
        if value == "":
            return
        try:
            n = int(value) if whole else float(value)
        except ValueError:
            problems.append(f"`{key.capitalize()}: {value}` is not a {'whole ' if whole else ''}number.")
            return
        if not low <= n <= high:
            problems.append(f"`{key.capitalize()}:` must be between {low} and {high}.")
    def yes_no(key):
        if model.get(key, "").lower() not in YES + NO:
            problems.append(f"`{key.capitalize()}: {model[key]}` must be yes or no.")
    if kind in OLLAMA_KINDS and not re.search(r"^FROM\s+\S", model.get("modelfile") or "", re.MULTILINE | re.IGNORECASE):
        problems.append("its recipe has no `FROM` line: add a `## Modelfile` section at the end, with a code block "
                        "saying which weights it is made from, such as `FROM qwen3:8b`.")
    if kind in BENCHMARKED:
        yes_no("benchmark")
    if kind == "edit":
        if not model["file"]:
            problems.append("`File:` is empty: say the model's file.")
        if model["family"].lower() not in ONE_PICTURE_EDITS and bool(model["text encoder"]) != bool(model["vae"]):
            empty = "Text encoder" if not model["text encoder"] else "VAE"
            problems.append(f"`{empty}:` is empty: name both the text encoder and the VAE when the model is three "
                            "files, or neither when `File:` holds them (an all-in-one merge).")
        if model["file"] and not model["file"].endswith(".safetensors"):
            problems.append("`File:` must be a .safetensors file: the older formats can run code when loaded.")
        if model["family"].lower() not in EDIT_FAMILIES:
            problems.append(f"`Family: {model['family']}` is not one visor can edit with: use {', '.join(EDIT_FAMILIES)}.")
        number("steps", 1, 150), number("fast steps", 1, 50), number("cfg", 0, 30, whole=False)
        number("shift", 0, 20, whole=False), yes_no("default")
    if kind == "vision":
        yes_no("default")
    if kind == "decoder":
        for family in DECODER_FAMILIES:
            named = model.get(family, "")
            if named and named.lower() not in APPROX and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]*\.safetensors", named):
                problems.append(f"`{next(n for n, _ in LINES['decoder'] if n.lower() == family)}: {named}` is neither a tiny "
                                f"decoder ({', '.join(APPROX)}) nor a .safetensors file in the models folder's vae/: "
                                "name one, or leave it empty for the model's own.")
    if kind == "video":
        if not model["file"]:
            problems.append("`File:` is empty: say the model's file, as it is in the models folder's checkpoints/.")
        elif not model["file"].endswith(".safetensors"):
            problems.append("`File:` must be a .safetensors file: the older formats can run code when loaded.")
        if model["family"].lower() not in VIDEO_FAMILIES:
            problems.append(f"`Family: {model['family']}` is not one visor makes video with: use {', '.join(VIDEO_FAMILIES)}.")
        if model["family"].lower() == "ltxv" and not model["text encoder"]:
            problems.append("an ltxv model needs its `Text encoder:` named: a T5 one, such as Chroma's.")
        number("steps", 1, 100), number("cfg", 0, 30, whole=False), number("shift", 0, 100, whole=False)
        number("frames per second", 1, 60)
        if model["size"] and not re.fullmatch(r"\d{3,4}x\d{3,4}", model["size"]):
            problems.append(f"`Size: {model['size']}` is not a size: write it as 832x480.")
        if model["sigmas"] and not re.fullmatch(r"\s*\d*\.?\d+(\s*,\s*\d*\.?\d+)+\s*", model["sigmas"]):
            problems.append(f"`Sigmas: {model['sigmas']}` is not a list of numbers: write them as 1.0, 0.725, 0.4219, 0.")
        yes_no("default")
    if kind in ("image", "lora"):
        if not model["file"]:
            problems.append("`File:` is empty: say the model's file name, as it is in the models folder.")
        elif not model["file"].endswith(".safetensors"):
            problems.append("`File:` must be a .safetensors file: the older formats can run code when loaded.")
        if model["family"].lower() not in FAMILIES:
            problems.append(f"`Family: {model['family']}` is not one visor can draw with: use {', '.join(FAMILIES)}.")
    if kind == "image":
        yes_no("fast"), yes_no("v-pred"), yes_no("default")
        number("steps", 1, 150), number("cfg", 0, 30, whole=False), number("clip skip", 1, 12)
        if model["size"] and not re.fullmatch(r"\d{3,4}x\d{3,4}", model["size"]):
            problems.append(f"`Size: {model['size']}` is not a size: write it as 832x1216.")
        if FAMILIES.get(model["family"].lower()) == "diffusion_models" and not (model["text encoder"] and model["vae"]):
            problems.append(f"a {model['family'].lower()} model needs its `Text encoder:` and `VAE:` files named too.")
    if kind == "lora":
        number("strength", 0, 2, whole=False)
    if kind == "upscaler":
        if not model["file"]:
            problems.append("`File:` is empty: say the upscaler's file name, as it is in the models folder's upscale_models/.")
        elif not model["file"].endswith(".safetensors"):
            problems.append("`File:` must be a .safetensors file: the older formats can run code when loaded.")
        number("scale", 1, 8, whole=False), yes_no("default")
    yes_no("fetch"), yes_no("delete")
    return problems


def modelfile_of(section):
    """A Modelfile, from its section in a note: the code block in it, or the section's text."""
    block = re.search(r"```[^\n]*\n(.*?)```", section, re.DOTALL)
    return (block.group(1) if block else section).strip()


def recipe_from(model):
    """What a language model's recipe is made from: its FROM line's value, or None."""
    found = re.search(r"^FROM\s+(\S+)", model.get("modelfile") or "", re.MULTILINE | re.IGNORECASE)
    return found.group(1) if found else None


def render(name, model, found="", problems=(), guide=True):
    """A model's note, whole: its settings, what visor found, a guide to it folded away, its prompt guide, and About.
    Its name is its file's name alone, so the note has no heading to repeat it. Without guide, the note as the starters in
    examples/models/ keep it: the guide is written in one place, here, and visor adds it when it writes the note
    back."""
    lines = []
    if problems:
        lines += [f"> [!warning] {BROKEN}"]
        lines += [f"> - {' '.join(problem.split())}" for problem in problems] + [""]
    if model["kind"] == "language" and system_ignored(model):
        lines += [f"> [!warning] {NO_SYSTEM}",
                  "> Visor sends its own instructions with every request, and Ollama uses a recipe's `SYSTEM` only "
                  "when a request has none. Take it out, or keep it for running the model yourself with `ollama run`.",
                  ""]
    lines.append(f"Kind: {model['kind']}")
    names = [n for n, _ in LINES[model["kind"]]]
    lines += [f"{n}: {model.get(n.lower(), '')}".rstrip() for n in names if n.lower() not in SWITCHES]
    lines += [settings.UNUSED + line for line in model.get("unused") or []]
    lines += _thinking_group(model) if model["kind"] in OLLAMA_KINDS else []
    boxes = [settings.toggle(n, (model.get(n.lower()) or "").lower() in YES, SWITCHES[n.lower()])
             for n in names if n.lower() in SWITCHES]
    lines += [""] + boxes
    lines += ["", f"On this server: {' '.join(found.split())}".rstrip(), ""]
    if guide:
        lines += [guide_text(name, model).rstrip("\n"), ""]
    if model["kind"] in GUIDED:
        lines += [PROMPT_GUIDE, "", model.get("prompt guide") or GUIDE_HINT, ""]
    lines += [ABOUT, "", model.get("about") or PANEL_HINT, ""]
    parts = [(label, file, *source_of(model, key, file)) for key, label, file, _ in parts_of(model)]
    if parts:
        lines += [DOWNLOADS, "", DECODER_HINT if model["kind"] == "decoder" else DOWNLOADS_HINT, "", "| Part | File | Download | SHA-256 |", "|---|---|---|---|"]
        lines += [f"| {label} | `{file}` | {address} | {sha} |" for label, file, address, sha in parts]
        lines.append("")
    if model.get("modelfile"):
        lines += [MODELFILE, "", "```", model["modelfile"], "```", ""]
    if model.get("benchmarks"):
        lines += [BENCHMARKS, "", model["benchmarks"], ""]
    return "\n".join(lines)


def load(folder):
    """Every model note in a folder: {name: (model or None, problems, path)}. The name is
    the note's, in lower case."""
    found = {}
    try:
        names = sorted(os.listdir(folder))
    except FileNotFoundError:
        return found
    for filename in names:
        stem, ext = os.path.splitext(filename)
        path = os.path.join(folder, filename)
        if not notefiles.is_note(filename) or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            model, problems = read(f.read())
        if not NAME.fullmatch(stem):
            model, problems = None, [f"`{stem}` cannot be a model's name: use letters, digits, dots and dashes."]
        elif model and model["kind"] in OLLAMA_KINDS:
            model["ollama"] = stem.lower()  # its name in Ollama is its note's
        found[stem.lower()] = (model, problems, path)
    return found


def usable(found, kind):
    """The models of one kind that have no problems: {name: model}."""
    return {name: model for name, (model, problems, _) in found.items()
            if model and not problems and model["kind"] == kind}


# ── What the rest of visor uses ───────────────────────────────────────────────

def image_spec(model):
    """An image model as media.py draws with it."""
    spec = {"file": model["file"], "kind": model["family"].lower(), "about": model.get("about", "")}
    if model.get("prompt guide"):
        spec["guide"] = model["prompt guide"]
    if model["fast"].lower() in YES:
        spec["fast"] = True
    for key, out, kind in (("steps", "steps", int), ("cfg", "cfg", float), ("clip skip", "clip_skip", int)):
        if model.get(key):
            spec[out] = kind(model[key])
    for key, out in (("sampler", "sampler"), ("scheduler", "scheduler"), ("negative", "negative"),
                     ("text encoder", "text_encoder"), ("vae", "vae")):
        if model.get(key):
            spec[out] = model[key]
    if model.get("prefix"):
        # A note cannot keep a space at the end of a line, so the one before the prompt is added here.
        spec["prefix"] = model["prefix"].rstrip() + " "
    if model["size"]:
        spec["width"], spec["height"] = (int(n) for n in model["size"].split("x"))
    if model["v-pred"].lower() in YES:
        spec["vpred"] = True
    return spec


def images(found):
    """The usable image models as media.py takes them, and the default's name: the one with
    `Default` ticked, and None when none is. Visor never picks one the owner did not."""
    usable_ = usable(found, "image")
    specs = {name: image_spec(model) for name, model in usable_.items()}
    marked = [name for name, model in sorted(usable_.items()) if model["default"].lower() in YES]
    return specs, (marked[0] if marked else None)


def languages(found):
    """The usable language models: {name: model}."""
    return usable(found, "language")


def target(model, models_dir):
    """Where the main file of a model of files goes in the models folder."""
    folder = ("upscale_models" if model["kind"] == "upscaler" else "loras" if model["kind"] == "lora" else "checkpoints" if model["kind"] == "video" else
              "checkpoints" if model["kind"] == "edit" and one_file(model["family"], model["text encoder"], model["vae"]) else
              "diffusion_models" if model["kind"] == "edit" else FAMILIES.get(model["family"].lower(), "checkpoints"))
    return os.path.join(models_dir, folder, model["file"])


def edit_spec(model):
    """An edit model as media.edit uses it."""
    return {"file": model["file"], "kind": model["family"].lower(), "text_encoder": model["text encoder"],
            "one_file": one_file(model["family"], model["text encoder"], model["vae"]),
            "vae": model["vae"], "fast_lora": model["fast lora"] or None, "fast_steps": int(model["fast steps"] or 4),
            "steps": int(model["steps"] or 20), "cfg": float(model["cfg"] or 2.5), "shift": float(model["shift"] or 3),
            "sampler": model["sampler"] or "euler", "scheduler": model["scheduler"] or "simple",
            "guide": model.get("prompt guide", ""), "about": model.get("about", "")}


def edits(found):
    """The usable edit models as media.edit takes them, and the default's name: the one with
    `Default` ticked, and None when none is."""
    usable_ = usable(found, "edit")
    specs = {name: edit_spec(model) for name, model in usable_.items()}
    marked = [name for name, model in sorted(usable_.items()) if model["default"].lower() in YES]
    return specs, (marked[0] if marked else None)


def edit_missing(spec, models_dir):
    """The files an edit model needs that are not in the models folder."""
    if spec["one_file"]:
        wanted = [os.path.join(models_dir, "checkpoints", spec["file"])]
    else:
        wanted = [os.path.join(models_dir, "diffusion_models", spec["file"]),
                  os.path.join(models_dir, "text_encoders", spec["text_encoder"]),
                  os.path.join(models_dir, "vae", spec["vae"])]
    if spec["fast_lora"]:
        wanted.append(os.path.join(models_dir, "loras", spec["fast_lora"]))
    return [path for path in wanted if not os.path.exists(path)]


def video_spec(model):
    """A video model as media.video uses it: the note's own settings, those it leaves empty taken from
    its family's (media.VIDEO_FAMILY)."""
    spec = {"file": model["file"], "family": model["family"].lower(), "about": model.get("about", "")}
    for key, out, kind in (("steps", "steps", int), ("cfg", "cfg", float), ("shift", "shift", float),
                           ("frames per second", "fps", int)):
        if model.get(key):
            spec[out] = kind(model[key])
    for key, out in (("text encoder", "text_encoder"), ("sampler", "sampler"), ("scheduler", "scheduler"),
                     ("sigmas", "sigmas"), ("negative", "negative"), ("prompt guide", "guide")):
        if model.get(key):
            spec[out] = model[key]
    if model.get("prefix"):
        spec["prefix"] = model["prefix"].rstrip() + " "
    if model.get("size"):
        spec["width"], spec["height"] = (int(n) for n in model["size"].split("x"))
    return spec


def videos(found):
    """The usable video models as media.video takes them, and the default's name: the one with
    `Default` ticked, and None when none is."""
    usable_ = usable(found, "video")
    specs = {name: video_spec(model) for name, model in usable_.items()}
    marked = [name for name, model in sorted(usable_.items()) if model["default"].lower() in YES]
    return specs, (marked[0] if marked else None)


def video_missing(spec, models_dir):
    """The files a video model needs that are not in the models folder."""
    wanted = [os.path.join(models_dir, "checkpoints", spec["file"])]
    if spec.get("text_encoder"):
        wanted.append(os.path.join(models_dir, "text_encoders", spec["text_encoder"]))
    return [path for path in wanted if not os.path.exists(path)]


def decoders(found):
    """The usable decoders as media.py takes them: {name: {each of DECODER_FAMILIES: what it names for that family
    (lower case for a tiny decoder; "" for the model's own), "about"}}."""
    return {name: dict({family: (model.get(family) or "").strip() for family in DECODER_FAMILIES},
                       about=model.get("about", "")) for name, model in usable(found, "decoder").items()}


def decoder_missing(decoder, family, models_dir):
    """The files a decoder needs for an image model of this family that are not in the models folder: a tiny one
    needs its encoder and its decoder in vae_approx/ (ComfyUI lists it only when both are there), a VAE its file."""
    named = (decoder.get(family) or "").strip()
    if not named:
        return []
    if named.lower() in APPROX:
        stems = [f"{named.lower()}_{part}" for part in ("encoder", "decoder")]
        return [os.path.join(models_dir, "vae_approx", stem + ".safetensors") for stem in stems
                if not _approx_file(models_dir, stem)]
    path = os.path.join(models_dir, "vae", named)
    return [] if os.path.exists(path) else [path]


def loras(found):
    """The usable LoRAs: {name: {"file", "family", "trigger", "strength"}}."""
    return {name: {"file": m["file"], "family": m["family"].lower(), "trigger": m["trigger"],
                   "strength": float(m["strength"] or 1.0)} for name, m in usable(found, "lora").items()}


def upscalers(found):
    """The usable upscalers as media.py takes them, {name: {"file", "scale" (None: its own)}}, and the default's name: the
    one with `Default` ticked, or the only one there is; else None."""
    usable_ = usable(found, "upscaler")
    marked = [name for name, m in sorted(usable_.items()) if m["default"].lower() in YES] or (
        list(usable_) if len(usable_) == 1 else [])
    return ({name: {"file": m["file"], "scale": float(m["scale"]) if m["scale"] else None} for name, m in usable_.items()},
            marked[0] if marked else None)


def upscaler_missing(spec, models_dir):
    """The files an upscaler needs that are not in the models folder."""
    path = os.path.join(models_dir, "upscale_models", spec["file"])
    return [] if os.path.exists(path) else [path]


def vision(found):
    """The vision model to use: (name, its note's settings), the one marked default, else the first;
    (None, None) when there is none."""
    usable_ = usable(found, "vision")
    marked = [n for n, m in sorted(usable_.items()) if m["default"].lower() in YES] or sorted(usable_)
    return (marked[0], usable_[marked[0]]) if marked else (None, None)


def on_disk(spec, models_dir):
    """The files an image model needs that are not in the models folder."""
    folder = FAMILIES.get(spec["kind"], "checkpoints")
    wanted = [os.path.join(models_dir, folder, spec["file"])]
    if spec.get("text_encoder"):
        wanted.append(os.path.join(models_dir, "text_encoders", spec["text_encoder"]))
    if spec.get("vae"):
        wanted.append(os.path.join(models_dir, "vae", spec["vae"]))
    return [path for path in wanted if not os.path.exists(path)]


# The thinking levels pi knows by name. Any other goes by `medium` there, which its map turns into the model's own.
PI_LEVELS = ("minimal", "low", "medium", "high", "xhigh", "max")


def harness_settings(language, template_dir, out_dir):
    """The harness's settings, with the language models the notes list: pi's models.json, made
    from this repository's template into out_dir. Each model's context length is not among them, nor the most it
    may answer with, which is the same: visor-run.sh adds the run's, as Ollama loads the model then. The level its note
    has it think at is there under pi's name for it (harness/pi.sh asks for it by that)."""
    with open(os.path.join(template_dir, "pi", "models.json"), encoding="utf-8") as f:
        pi = json.load(f)
    entries = []
    for name, model in sorted(language.items()):
        thinks, level = can_think(model), thinking(model)
        entry = {"id": model["ollama"],
                 "compat": {"supportsStore": False, "supportsDeveloperRole": False,
                            "supportsReasoningEffort": thinks, "maxTokensField": "max_tokens"}}
        if thinks:
            # A model told only to think, on or off, takes any of the levels Ollama's other door knows as "on".
            entry.update(reasoning=True, thinkingLevelMap=dict({"off": "none"}, **(
                {level if level in PI_LEVELS else "medium": "medium" if level == ON else level} if level else {})))
        entries.append(entry)
    pi["providers"]["ollama"]["models"] = entries
    os.makedirs(os.path.join(out_dir, "pi"), exist_ok=True)
    path, text = os.path.join(out_dir, "pi", "models.json"), json.dumps(pi, indent=2) + "\n"
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return
    except FileNotFoundError:
        pass
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


def folder_from(config_path):
    """The models folder named by visor's settings (models_folder, else tasks/models)."""
    parser = configparser.ConfigParser()
    parser.read(config_path)
    visor = parser["visor"] if parser.has_section("visor") else {}
    return visor.get("models_folder") or os.path.join(visor.get("tasks", ""), "models")


# ── Deleting models, and the ones no note names ───────────────────────────────

# What a model's file ends in, among what else a models folder holds.
MODEL_FILES = (".safetensors", ".gguf", ".ckpt", ".pt", ".pth", ".bin", ".sft", ".onnx")


def size_said(size):
    """A file's size as a person reads it: 6.5 GB, 380 MB."""
    if size >= 1e9:
        return f"{size / 1e9:.1f} GB"
    return f"{max(1, round(size / 1e6))} MB"


def _same(path):
    """A file's path as visor compares two: its real path, in any capitals, so that a note naming
    `Pony.safetensors` keeps `pony.safetensors` too."""
    return os.path.normcase(os.path.realpath(path)).casefold()


def named_files(found, models_dir, but=None):
    """Every file in the models folder some note names, as its main file or a part, by its real path: the
    notes' own word, whatever they make of it, so even a note with a problem keeps what it names. but: a
    note's name to leave out, to ask what the others name."""
    return {_same(item["target"]) for name, (model, _, _) in found.items()
            if model and name != but and model["kind"] in FILE_KINDS for item in files(model, models_dir)
            if item["file"]}


def ollama_name(tag):
    """A model's name in Ollama, in full and as Ollama compares names, in any capitals: `Qwen3` is
    `qwen3:latest`."""
    tag = (tag or "").strip().casefold()
    return tag if ":" in tag.rsplit("/", 1)[-1] else tag + ":latest"


# Anything a model note says that names a file or a model in Ollama, read from its text as it is: the safety net
# under the notes as visor reads them, for a note half-written by sync, or one visor cannot read at all.
# The folder in models/ that a benchmark writes in (dispatcher/benchmarks.py).
BENCHMARK_FOLDER = "benchmarks"
_RAW_FILE = re.compile(r"[\w.+\-]+\.(?:safetensors|gguf|ckpt|pth?|bin|sft|onnx)\b", re.IGNORECASE)
_RAW_OLLAMA = re.compile(r"^\s*(?:FROM|Ollama\s*:)\s*(\S+)", re.IGNORECASE | re.MULTILINE)


def raw_names(folder, but=None):
    """What every note in the models folder names, read as plain text, its subfolders too: (file names, names in
    Ollama), both as visor compares them; and the notes it read, with when each last changed: {path: time}. None
    when the folder cannot be read. but: a note's path to leave out, to ask what the others name."""
    files_, ollama, notes = set(), set(), {}
    try:
        walked = list(os.walk(folder))
    except OSError:
        return None
    if not walked:
        return None
    for root, _, names in walked:
        # A benchmark's results, stories and code notes name no model: a line of code like `from x import y`
        # would read as a recipe's FROM.
        if os.path.relpath(root, folder).replace(os.sep, "/").split("/")[0] == BENCHMARK_FOLDER:
            continue
        for filename in names:
            if not notefiles.is_note(filename):
                continue
            path = os.path.join(root, filename)
            if but and _same(path) == _same(but):
                continue
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    text = f.read()
                notes[path] = os.path.getmtime(path)
            except OSError:
                return None
            files_ |= {name.casefold() for name in _RAW_FILE.findall(text)}
            ollama |= {ollama_name(name) for name in _RAW_OLLAMA.findall(text)}
    return files_, ollama, notes


def named_in_ollama(found, but=None):
    """Every name in Ollama some note uses, in full: a note's own model, and the weights its recipe is made
    from. but: a note's name to leave out."""
    used = set()
    for name, (model, _, _) in found.items():
        if model and name != but and model["kind"] in OLLAMA_KINDS:
            for tag in (model.get("ollama"), recipe_from(model)):
                if tag:
                    used.add(ollama_name(tag))
    return used


# What a file's own header says it is, as words its tensors' names hold: (folder, the words, kind, family), the
# first that matches. A guess, which a note written from it says it is.
GUESSES = (
    ("checkpoints", "conditioner.embedders.1", "image", "sdxl"),
    ("checkpoints", "cond_stage_model.", "image", "sd15"),
    ("checkpoints", "txt_norm", "edit", "qwen-image-edit"),
    ("checkpoints", "patch_embedding", "video", "wan"),
    ("checkpoints", "adaln_single", "video", "ltxv"),
    ("diffusion_models", "distilled_guidance_layer", "image", "chroma"),
    ("diffusion_models", "double_layers.0.attn.w1q", "image", "auraflow"),
    ("diffusion_models", "llm_adapter.blocks", "image", "anima"),
    ("diffusion_models", "shared_block_modulation", "image", "moss"),
    ("diffusion_models", "txt_norm", "edit", "qwen-image-edit"),
    ("loras", "cross_attn_output_proj", "lora", "anima"),
    ("loras", "cross_attn.output_proj", "lora", "anima"),
    ("loras", "lora_te2", "lora", "sdxl"),
    ("loras", "input_blocks", "lora", "sdxl"),
    ("loras", "down_blocks", "lora", "sd15"),
)
# What a folder's files are when the header says nothing visor knows. A folder not here holds parts of models,
# which a model's note names beside its main file (PART_FOLDERS), or what no note names at all (controls, adapters):
# neither has a note of its own.
PART_FOLDERS = ("text_encoders", "vae", "clip")
FOLDER_GUESS = {"checkpoints": ("image", "sdxl"), "diffusion_models": ("image", "chroma"), "unet": ("image", "chroma"),
                "loras": ("lora", "sdxl"), "upscale_models": ("upscaler", "")}


def header_names(path):
    """The names of the tensors in a .safetensors file, from its header alone: [] for any other file."""
    if not path.endswith(".safetensors"):
        return []
    try:
        with open(path, "rb") as f:
            length = int.from_bytes(f.read(8), "little")
            if not 0 < length < 200_000_000:
                return []
            return list(json.loads(f.read(length)))
    except (OSError, ValueError):
        return []


def guess(folder, path):
    """What a file in the models folder is: (kind, family, how visor knows), or None for a part of a model."""
    folder = folder.split("/")[0]
    if folder not in FOLDER_GUESS:
        return None
    names = header_names(path)
    for where, words, kind, family in GUESSES:
        if where == ("diffusion_models" if folder == "unet" else folder) and any(words in n for n in names):
            return kind, family, "from the names inside the file"
    kind, family = FOLDER_GUESS[folder]
    return kind, family, f"from the folder it is in, `{folder}/`, alone"


def note_name(what, taken):
    """A name for a new model note, from a file's or an Ollama model's name, unlike any in taken."""
    base = what.rsplit("/", 1)[-1]
    base = re.sub(r":latest$", "", os.path.splitext(base)[0] if "." in base and ":" not in base else base)
    base = re.sub(r"[^a-z0-9._-]+", "-", base.lower()).strip("-._")[:36] or "model"
    name, n = base, 2
    while name in taken:
        name, n = f"{base}-{n}", n + 1
    return name


def loose_files(found, models_dir, built_in=(), raw=()):
    """The model files in the models folder that no note names, nor visor's own features use: [{"id" (its path
    in the folder, as VISOR.md says it), "path", "size", "guess" (what a note for it would be, or None), "part"
    (whether a model's note could name it beside its main file)}]. raw: file names the notes' text holds
    (raw_names), whatever visor makes of the notes: a file of any of those names is kept off the list."""
    named = named_files(found, models_dir) | {_same(path) for path in built_in}
    raw = {name.casefold() for name in raw}
    loose = []
    for root, folders, names in os.walk(models_dir):
        folders[:] = sorted(f for f in folders if not f.startswith("."))
        for filename in sorted(names):
            path = os.path.join(root, filename)
            if (filename.startswith(".") or not filename.lower().endswith(MODEL_FILES) or _same(path) in named
                    or filename.casefold() in raw):
                continue
            rel = os.path.relpath(path, models_dir).replace(os.sep, "/")
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            folder = rel.rsplit("/", 1)[0] if "/" in rel else ""
            loose.append({"id": rel, "path": path, "size": size, "guess": guess(folder, path),
                          "part": folder.split("/")[0] in PART_FOLDERS})
    return loose


def loose_in_ollama(found, sizes, raw=()):
    """The models Ollama has that no note uses: [{"id" (its name in Ollama), "size"}]. raw: names the notes' text
    holds (raw_names), whatever visor makes of the notes, kept off the list too."""
    used = named_in_ollama(found) | {ollama_name(name) for name in raw}
    return [{"id": tag, "size": size} for tag, size in sorted(sizes.items()) if ollama_name(tag) not in used]


def note_for_file(item, sha, when):
    """A new note for a loose file in the models folder (loose_files), from what visor guessed of it."""
    kind, family, how = item["guess"]
    folder, _, rest = item["id"].partition("/")
    model = dict(blank(kind), file=rest, **{"sha-256": sha}, **({"family": family} if family else {}))
    about = (f"Visor found `{item['id']}` on this server ({size_said(item['size'])}), named by no note, and wrote "
             f"this note on {when}. It guessed `Kind: {kind}`{f' and `Family: {family}`' if family else ''} {how}: check "
             f"{'them' if family else 'it'}. "
             "`SHA-256:` is the file's own: give `Download:` its address, so that `Fetch` can bring it back if it "
             "is ever deleted.")
    if folder in ("diffusion_models", "unet") and (kind == "edit" or FAMILIES.get(family) == "diffusion_models"):
        about += " It is one of three files: name its `Text encoder:` and `VAE:` too."
    model["about"] = about
    return model


def note_for_ollama(item, capabilities, when):
    """A new note for a model Ollama has that no note uses (loose_in_ollama), from what Ollama says it can do."""
    kind = "vision" if "vision" in capabilities and "tools" not in capabilities else "language"
    model = dict(blank(kind), modelfile=f"FROM {item['id']}")
    can = ", ".join(capabilities) or "nothing"
    model["about"] = (f"Visor found `{item['id']}` in Ollama ({size_said(item['size'])}), used by no note, and wrote "
                      f"this note on {when}. It set `Kind:` from what Ollama says the model can do ({can}): check them. Visor registers it in Ollama "
                      "under this note's name too, from the same weights, so it takes no more space.")
    return model
