#!/usr/bin/env python3
"""Media jobs: transcription, speech and images. Each is a fixed program run on a
note's inputs, never an agent: whisper.cpp, Kokoro, ComfyUI, and ffmpeg between
them. Every one runs inside media_wall.sh, with no network, seeing only its own
program, its models, and the job's scratch folder.

The dispatcher calls these with a job folder of their own and copies what they
make into the notes afterwards; nothing here writes to the notes.

ComfyUI is the one with a history of trouble: its add-ons ("custom nodes") are
arbitrary Python from the internet. Visor starts it with every add-on disabled,
builds each workflow itself from built-in nodes only, loads only .safetensors
weights (the older formats can run code when loaded), and talks to it through a
socket in the job folder, since it has no network to listen on.
"""

import base64
import collections
import configparser
import contextlib
import fnmatch
import glob
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import wave

import models
import settings

HERE = os.path.dirname(os.path.realpath(__file__))
AUDIO = (".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".webm", ".mp4", ".mov", ".aac")
# A starting prompt sets the transcript's style. Whisper learned from subtitles that
# sometimes softened swearing; an example of verbatim speech keeps it verbatim.
WHISPER_PROMPT = ("A verbatim transcript, every word as spoken, swearing and explicit words included, "
                  "uncensored: \"Oh, fuck, that was so damn bad. Shit, we need to leave.\"")


class MediaError(Exception):
    """Why a media job could not be done, told to the owner in the note."""


class Stopped(MediaError):
    """The owner stopped the job while it ran."""


class Settings:
    def __init__(self, section=None, state_dir="/tmp"):
        get = (section or {}).get
        tools = get("tools", "/srv/code/tools")
        self.whisper = get("whisper", f"{tools}/whisper.cpp/build/bin/whisper-cli")
        self.whisper_dir = get("whisper_dir", f"{tools}/whisper.cpp")
        self.whisper_model = get("whisper_model", f"{tools}/models/ggml-large-v3-turbo.bin")
        self.whisper_prompt = WHISPER_PROMPT
        self.threads = get("threads", "16")
        self.kokoro_python = get("kokoro_python", f"{tools}/kokoro-venv/bin/python")
        self.kokoro_model = get("kokoro_model", f"{tools}/models/kokoro-v1.0.onnx")
        self.kokoro_voices = get("kokoro_voices", f"{tools}/models/voices-v1.0.bin")
        self.comfyui = get("comfyui", f"{tools}/ComfyUI")
        self.comfy_python = get("comfy_python", f"{tools}/comfy-venv/bin/python")
        self.comfy_models = get("comfy_models", f"{tools}/models/comfy")
        self.pose_python = get("pose_python", f"{tools}/pose-venv/bin/python")
        self.pose_detector = get("pose_detector", f"{tools}/models/pose/yolox_m_humanart.onnx")
        self.pose_model = get("pose_model", f"{tools}/models/pose/rtmw-x-l_384x288.onnx")
        self.work = get("work", os.path.join(state_dir, "media"))
        self.sandbox = (get("sandbox", "yes") or "yes").lower() != "no"
        # The graphics card, when this machine has one: shown to every tool's wall, and used by those
        # whose install can. "no" keeps every tool on the processor.
        self.gpu = (get("gpu", "auto") or "auto").strip().lower()
        # The image models, from the owner's model notes (models.py): {name: spec}, and the
        # one a note that names none gets. Set by whoever made these settings.
        self.image_models, self.default_image = {}, None
        # The models that edit a picture by instruction, and the one an Edit note gets.
        self.edit_models, self.default_edit = {}, None
        # The models that make video, and the one a Video note gets.
        self.video_models, self.default_video = {}, None
        # The decoders (models.py, kind decoder): {name: what it names for each family}, and which one is the fast
        # one, drawn with when a note names none, and which the full one, that a finished picture is improved with.
        self.decoders, self.fast_decoder, self.full_decoder = {}, None, None
        # The upscalers (models.py, kind upscaler), and the one used when a note names none.
        self.upscalers, self.default_upscaler = {}, None


def settings_from(config_path, state_dir):
    """The media settings in visor.conf, with the image models from the owner's notes."""
    parser = configparser.ConfigParser()
    parser.read(config_path)
    settings = Settings(parser["media"] if parser.has_section("media") else None, state_dir)
    found = models.load(models.folder_from(config_path))
    settings.image_models, settings.default_image = models.images(found)
    settings.edit_models, settings.default_edit = models.edits(found)
    settings.video_models, settings.default_video = models.videos(found)
    settings.upscalers, settings.default_upscaler = models.upscalers(found)
    settings.decoders = models.decoders(found)
    settings.fast_decoder = "fast-decoder" if "fast-decoder" in settings.decoders else None
    settings.full_decoder = "full-decoder" if "full-decoder" in settings.decoders else None
    return settings


# ── Running a tool walled in ──────────────────────────────────────────────────

def _venv_root(python):
    """A Python environment's folder, from its interpreter's path (…/venv/bin/python)."""
    return os.path.dirname(os.path.dirname(python))


def _interpreter_of(venv):
    """Where a Python environment's own interpreter is installed, when that is outside /usr, which
    every wall shows already: uv's, pyenv's, one built by hand. Its pyvenv.cfg names the folder
    (`home = .../bin`). None for anything else."""
    try:
        with open(os.path.join(venv, "pyvenv.cfg"), encoding="utf-8") as f:
            home = next((line.split("=", 1)[1].strip() for line in f if line.split("=", 1)[0].strip() == "home"), "")
    except OSError:
        return None
    # As the environment names it, which may go through a link (uv's, for the minor version): the wall
    # shows it by that name and by the real one.
    base = os.path.dirname(home.rstrip("/")) if home else ""
    return (base if base and not (os.path.realpath(base) + "/").startswith("/usr/") and os.path.isdir(base)
            else None)


def walled(settings, job, readable, command, timeout=None, background=False, log=None):
    """Run command inside media_wall.sh, able to read `readable` and write only `job`. A Python
    environment among `readable` brings its interpreter's folder with it, wherever that is. timeout: seconds, for a
    look at whether something works; a job's own tools are given none, and take as long as they take."""
    tool = os.path.basename(command[0])
    if settings.sandbox:
        wall = [os.path.join(HERE, "media_wall.sh"), job]
        for path in readable:
            wall += ["--ro", path]
            interpreter = _interpreter_of(path)
            if interpreter:
                wall += ["--ro", interpreter]
        if settings.gpu != "no":
            wall.append("--gpu")
        command = wall + ["--"] + list(command)
    if background:
        out = open(log, "wb") if log else subprocess.DEVNULL
        return subprocess.Popen(command, cwd=job, stdout=out, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
    # Each tool runs in its own session, so a stop can end it and everything under it.
    process = subprocess.Popen(command, cwd=job, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               stdin=subprocess.DEVNULL, text=True, start_new_session=True)
    _running[job] = process
    try:
        if stopped(job):
            _end(process)  # told to stop before this tool was there to be ended
        outs, errs = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _end(process)
        raise MediaError(f"`{tool}` did not finish within {timeout // 60} minutes and was stopped.")
    finally:
        _running.pop(job, None)
    if stopped(job):
        raise Stopped("stopped")
    done = subprocess.CompletedProcess(command, process.returncode, outs, errs)
    if done.returncode != 0:
        tail = (done.stderr or done.stdout).strip()[-800:]
        raise MediaError(f"`{tool}` failed (exit {done.returncode}):\n\n```\n{tail}\n```")
    return done


# Tools running now, by job folder, so that stop() can reach them.
_running = {}


# ── The graphics card ─────────────────────────────────────────────────────────

# Asked of ComfyUI's own Python, inside the wall: whether its PyTorch can use a graphics card, and which.
_ASK_TORCH = ("import torch\n"
              "if torch.cuda.is_available():\n"
              "    card = torch.cuda.get_device_properties(0)\n"
              "    print('card', round(card.total_memory / 2 ** 30), card.name)\n"
              "else:\n"
              "    print('none', 'cuda' if torch.version.cuda or torch.version.hip else 'without')\n")
# What PyTorch said, by ComfyUI's Python and when its environment's packages last changed.
_cards = {}


# What a tool's own program said when started inside its wall, by what was asked and when its files changed.
_starts = {}


def starts(settings, readable, command):
    """Why a tool's program does not start inside its wall, in a line (an interpreter the wall cannot
    see, a module it cannot import), or None when it does. Asked once, and again when the program or
    its environment's packages change."""
    program = command[0]
    packages = glob.glob(os.path.join(_venv_root(program), "lib", "python*", "site-packages"))
    try:
        changed = max([os.path.getmtime(program)] + [os.path.getmtime(path) for path in packages])
    except OSError:
        changed = 0
    key = (tuple(command), tuple(readable), changed)
    if key not in _starts:
        os.makedirs(settings.work, exist_ok=True)
        job = tempfile.mkdtemp(prefix="check-", dir=settings.work)
        try:
            walled(settings, job, readable, command, timeout=120)
            _starts[key] = None
        except MediaError as error:
            said = [line.strip() for line in str(error).splitlines() if line.strip() and not line.startswith("```")]
            _starts[key] = said[-1][:200] if said else "it did not start"
        finally:
            shutil.rmtree(job, ignore_errors=True)
    return _starts[key]


def whisper_on_card(settings):
    """Whether whisper.cpp transcribes on the graphics card: built with CUDA (its CUDA library is
    beside the program), with a card for the wall to pass on."""
    return (settings.gpu != "no" and has_card()
            and bool(glob.glob(os.path.join(os.path.dirname(settings.whisper), "libggml-cuda.so*"))))


def has_card():
    """Whether this machine has a graphics card's devices for the wall to pass on: NVIDIA's, WSL's, AMD's."""
    return any(os.path.exists(device) for device in ("/dev/nvidia0", "/dev/dxg", "/dev/kfd"))


def card(settings):
    """What ComfyUI draws on: ("card", "NVIDIA GeForce RTX 4070 Laptop GPU, 8 GB") or ("processor", why),
    or None while ComfyUI is not installed. Asked of its PyTorch once, and again when its packages change."""
    if not os.path.exists(settings.comfy_python):
        return None
    if settings.gpu == "no":
        return ("processor", "`gpu = no` in visor.conf")
    if not has_card():
        return ("processor", "this machine has no graphics card visor can use")
    key = (settings.comfy_python, max((os.path.getmtime(path) for path in glob.glob(
        os.path.join(_venv_root(settings.comfy_python), "lib", "python*", "site-packages"))), default=0))
    if key not in _cards:
        _cards[key] = _ask_card(settings)
    return _cards[key]


def _ask_card(settings):
    os.makedirs(settings.work, exist_ok=True)
    job = tempfile.mkdtemp(prefix="card-", dir=settings.work)
    try:
        said = walled(settings, job, [_venv_root(settings.comfy_python)],
                      [settings.comfy_python, "-c", _ASK_TORCH], timeout=300).stdout.split()
    except MediaError as error:
        # The tool's last line says why (a missing module, say): one line, for a line of a note.
        said = [line.strip() for line in str(error).splitlines() if line.strip() and not line.startswith("```")]
        return ("processor", f"ComfyUI's PyTorch could not be asked: {said[-1][:200] if said else 'no answer'}")
    finally:
        shutil.rmtree(job, ignore_errors=True)
    if said[:1] == ["card"] and len(said) > 2:
        return ("card", f"{' '.join(said[2:])}, {said[1]} GB")
    if said[1:2] == ["cuda"]:
        return ("processor", "ComfyUI's PyTorch cannot reach the card")
    return ("processor", "ComfyUI's PyTorch is built without CUDA: install PyTorch's CUDA build in its environment")


def _end(process):
    try:
        os.killpg(process.pid, 15)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, 9)


def stop(job):
    """End whatever tool is running for this job, or for a step of it, in a folder inside the job's; and mark the job
    stopped. Safe to call from another thread, also once the job is over; the tool's caller then gets Stopped."""
    try:
        with open(os.path.join(job, "stop"), "w") as f:
            f.write("stopped")
    except FileNotFoundError:
        return  # the job is over, and its folder gone
    for running, process in list(_running.items()):
        if running == job or running.startswith(job + os.sep):
            _end(process)


def enough(job):
    """Have a job that makes several things end after the one it has just made, from the callback it gives that to. What
    it runs on is not ended: a ComfyUI kept warm for the next job goes on, once go_on has cleared this."""
    with open(os.path.join(job, "stop"), "w") as f:
        f.write("enough")


def go_on(job):
    """Let a job's folder be used again after enough."""
    try:
        os.remove(os.path.join(job, "stop"))
    except FileNotFoundError:
        pass


def stopped(job):
    """Whether a job was told to stop: itself, or the job it is a step of, up to three folders up (a hand traced, to
    improve a picture, by one of the note's models)."""
    return any(os.path.exists(os.path.join(job, *[".."] * up, "stop")) for up in range(4))


def _require(*paths, what):
    missing = [p for p in paths if not os.path.exists(p)]
    if missing:
        raise MediaError(f"{what} is not installed on this server yet: missing `{missing[0]}`.")


def _audio_seconds(wav_path):
    with wave.open(wav_path) as w:
        return w.getnframes() / w.getframerate()


def _to_wav(settings, job, source, out_name, rate=16000):
    walled(settings, job, [], ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", source,
                               "-ar", str(rate), "-ac", "1", "-c:a", "pcm_s16le", out_name])
    return os.path.join(job, out_name)


# ── Transcription ─────────────────────────────────────────────────────────────

def transcribe(settings, audio, job, language="auto"):
    """The words spoken in an audio file. Returns {"text", "seconds"}."""
    _require(settings.whisper, settings.whisper_model, what="Transcription (whisper.cpp)")
    source = os.path.join(job, "input" + os.path.splitext(audio)[1].lower())
    shutil.copyfile(audio, source)
    wav = _to_wav(settings, job, os.path.basename(source), "audio.wav")
    walled(settings, job, [settings.whisper_dir, os.path.dirname(settings.whisper), settings.whisper_model],
           [settings.whisper, "-m", settings.whisper_model, "-f", "audio.wav", "-otxt", "-of", "transcript",
            "-l", language or "auto", "-t", str(settings.threads), "-np", "--prompt", settings.whisper_prompt])
    with open(os.path.join(job, "transcript.txt"), encoding="utf-8", errors="replace") as f:
        text = f.read().strip()
    return {"text": text, "seconds": _audio_seconds(wav)}


# ── Speech ────────────────────────────────────────────────────────────────────

def speech_text(markdown):
    """Markdown as it should be read aloud: no front matter, markup, links' targets or code."""
    text = re.sub(r"\A---\n.*?\n---\n", "", markdown, flags=re.DOTALL)
    text = re.sub(r"%%.*?%%", "", text, flags=re.DOTALL)                        # comments, hidden in the notes app
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    text = re.sub(r"^>[ \t]*\[![^\]]*\][-+]?.*$", "", text, flags=re.MULTILINE)  # callout headings
    text = re.sub(r"!\[\[[^\]]*\]\]|!\[[^\]]*\]\([^)]*\)", "", text)           # embeds
    text = settings.plain(text)                                                 # a link as the words it shows
    text = re.sub(r"<[^>]+>", "", text)
    # [ \t], not \s: a pattern that may cross a line end swallows the blank line before it.
    text = re.sub(r"^[ \t]{0,3}(#{1,6}[ \t]*|>[ \t]?|[-*+][ \t]+|\d+\.[ \t]+)", "", text, flags=re.MULTILINE)
    text = re.sub(r"(\*\*|__|\*|_|~~|`)", "", text)
    text = re.sub(r"^[ \t]*([-*_][ \t]*){3,}$", "", text, flags=re.MULTILINE)  # rules
    return re.sub(r"\n{3,}", "\n\n", text).strip()


DEFAULT_VOICE = "af_heart"
VOICE_HELP = ("a voice's name (`af_heart`); a pattern, `*` standing for any letters (`af*` every American woman, "
              "`*m_*` every man); a blend in brackets, how much of each then its name (`(25 af_heart 75 am_david)`, "
              "or `(af_heart am_david)` for an even mix); or several of these, separated by commas")


def voices_named(line, known):
    """What a `Voice:` line names, in order and each once: [(label, voice)], voice as speak takes it, a
    name or a blend, `af_heart=0.25+am_david=0.75`. known: the voices on this server ([] when it cannot
    say, and then names are taken as written). `yes` is the default voice. Raises MediaError, saying how."""
    found = {}
    for item in re.findall(r"\([^)]*\)?|[^,(]+", line or ""):
        item = item.strip()
        if not item:
            continue
        if item.startswith("("):
            if not item.endswith(")"):
                raise MediaError(f"`{item}` has no closing bracket: a blend is `(25 af_heart 75 am_david)`.")
            parts, weight = [], None
            for word in item[1:-1].replace(",", " ").split():
                try:
                    number = float(word)
                except ValueError:
                    parts.append((_voice(word, known, item), weight))
                    weight = None
                    continue
                if weight is not None:
                    raise MediaError(f"`{item}` has two numbers in a row: each share comes before its voice's name.")
                if not 0 < number < float("inf"):
                    raise MediaError(f"in `{item}`, {word} is not a share: give each voice a number above 0.")
                weight = number
            if not parts:
                raise MediaError(f"`{item}` names no voice: a blend is `(25 af_heart 75 am_david)`.")
            if weight is not None:
                raise MediaError(f"`{item}` ends with a number: each share comes before its voice's name.")
            if len({w is None for _, w in parts}) > 1:
                raise MediaError(f"in `{item}`, give every voice its share, or none of them for an even mix.")
            shares = [w or 1 for _, w in parts]
            mixed = {}
            for (name, _), share in zip(parts, shares):
                mixed[name] = mixed.get(name, 0) + share / sum(shares)
            if len(mixed) == 1:
                found.setdefault(next(iter(mixed)), next(iter(mixed)))
                continue
            label = "(" + " ".join(f"{round(share * 100)} {name}" for name, share in mixed.items()) + ")"
            found.setdefault(label, "+".join(f"{name}={share:.4f}" for name, share in mixed.items()))
        elif "*" in item:
            if not known:
                raise MediaError(f"`{item}` is a pattern, and visor cannot see which voices this server has.")
            matched = [v for v in known if fnmatch.fnmatchcase(v.lower(), item.lower())]
            if not matched:
                raise MediaError(f"`{item}` matches none of the voices on this server.")
            for name in matched:
                found.setdefault(name, name)
        else:
            name = DEFAULT_VOICE if item.lower() in ("yes", "on", "true") else _voice(item, known, item)
            found.setdefault(name, name)
    if not found:
        raise MediaError(f"`Voice:` names no voice. It takes {VOICE_HELP}.")
    return list(found.items())


def _voice(word, known, item):
    name = word.lower()
    if known and name not in known:
        raise MediaError(f"`{word}`{f' in `{item}`' if item != word else ''} is not a voice on this server. "
                         f"`Voice:` takes {VOICE_HELP}.")
    return name


def one_voice(line, known):
    """The one voice a character or a game speaks in: a name or a blend, as speak takes it."""
    named = voices_named(line, known)
    if len(named) != 1:
        raise MediaError(f"`{line.strip()}` names {len(named)} voices, and this speaks in one: a name, or a blend "
                         "in brackets such as `(25 af_heart 75 am_david)`.")
    return named[0][1]


def language_of(voice):
    """The language a voice reads in when the note names none: British English for a British voice
    (or a blend mostly of them), else American English. Kokoro's other voices read English text with
    their own accent this way."""
    shares = [(float(share or 1), name) for name, _, share in (p.partition("=") for p in voice.split("+"))]
    return "en-gb" if max(shares)[1][:1] == "b" else "en-us"


def speak(settings, text, job, voice="af_heart", speed="1.0", language="en-us"):
    """Read text aloud, in a voice's name or a blend (voices_named). Returns {"files": [mp3], "seconds"}."""
    _require(settings.kokoro_python, settings.kokoro_model, settings.kokoro_voices, what="Speech (Kokoro)")
    if not text.strip():
        raise MediaError("there is no text to read: write it below the header, or embed a note with `![[…]]`.")
    try:
        float(speed)
    except ValueError:
        raise MediaError(f"`Speed: {speed}` is not a number: use 1.0 for normal, 0.8 slower, 1.2 faster.")
    with open(os.path.join(job, "text.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    walled(settings, job, [_venv_root(settings.kokoro_python), settings.kokoro_model, settings.kokoro_voices,
                           os.path.join(HERE, "media")],
           [settings.kokoro_python, os.path.join(HERE, "media", "speak.py"), "text.txt", "speech.wav",
            settings.kokoro_model, settings.kokoro_voices, voice, str(speed), language])
    seconds = _audio_seconds(os.path.join(job, "speech.wav"))
    walled(settings, job, [], ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", "speech.wav",
                               "-codec:a", "libmp3lame", "-q:a", "4", "speech.mp3"])
    return {"files": [os.path.join(job, "speech.mp3")], "seconds": seconds}


# ── Poses ─────────────────────────────────────────────────────────────────────

def trace_pose(settings, photo, job, parts="body"):
    """The people in a photograph as an OpenPose skeleton image. Returns {"file", "people"}."""
    _require(settings.pose_python, settings.pose_detector, settings.pose_model, what="Photo to pose (rtmlib)")
    if parts not in ("body", "wholebody"):
        raise MediaError(f"`Pose parts: {parts}` is not one visor knows: use body or wholebody.")
    source = os.path.join(job, "photo" + os.path.splitext(photo)[1].lower())
    shutil.copyfile(photo, source)
    done = walled(settings, job, [_venv_root(settings.pose_python), os.path.dirname(settings.pose_detector),
                                  os.path.join(HERE, "media")],
                  [settings.pose_python, os.path.join(HERE, "media", "trace_pose.py"), os.path.basename(source),
                   "skeleton.png", settings.pose_detector, settings.pose_model, parts])
    report = done.stdout.strip()
    if "no people found" in report:
        raise MediaError(f"no people were found in `{os.path.basename(photo)}`. The tracer needs a clear view "
                         "of a body; try a photo where the person is larger in the frame.")
    return {"file": os.path.join(job, "skeleton.png"), "people": report}


# ── Images ────────────────────────────────────────────────────────────────────

# "Fast" image models are SDXL ones that can take the DMD2 add-on, which cuts 30 steps to 8:
# on a CPU, the difference between a quarter of an hour and a few minutes per image.
DMD2 = "dmd2_sdxl_4step_lora_fp16.safetensors"
# A pose control per model family: the note gives a skeleton image, and the model draws its
# figures in that pose. Checked against the authors' published files when downloaded.
POSE_CONTROL = {"sdxl": "controlnet-openpose-sdxl-xinsir.safetensors",
                "sd15": "control_v11p_sd15_openpose_fp16.safetensors"}
NEGATIVE = "lowres, blurry, deformed, bad anatomy, extra limbs, watermark, text, signature"
# How a family of image model draws where its note does not say, as its makers or ComfyUI's own workflow for it have it.
# (MOSS draws lettering well, so its negative leaves "text" out.)
DRAWS = {"anima": {"steps": 30, "cfg": 4.0, "sampler": "er_sde", "scheduler": "simple",
                   "negative": "worst quality, low quality, score_1, score_2, score_3, blurry, jpeg artifacts, sepia"},
         "moss": {"steps": 25, "cfg": 2.5, "sampler": "er_sde", "scheduler": "simple",
                  "negative": "worst quality, bad anatomy, watermark, jpeg artifacts"}}
# The families that are three files, a model, its text encoder and its VAE, and sample as KSampler does: the type
# CLIPLoader is told (ComfyUI knows AuraFlow's T5 and Anima's Qwen3 by their weights, whatever the type), the tokens each
# prompt is padded to, and the empty latent it starts from. Each one's own shift is applied by ComfyUI as it loads.
SPLIT = {"auraflow": {"type": "stable_diffusion", "pad": 768, "latent": "EmptyLatentImage"},
         "anima": {"type": "stable_diffusion", "latent": "EmptyLatentImage"},
         "moss": {"type": "moss_image", "latent": "EmptyFlux2LatentImage"}}
# The pixels a picture's sides are a multiple of, where it is not 8.
GRID = {"anima": 16, "moss": 16}
# Where ComfyUI saves a picture's latent, in the job's out/ (SaveLatent): kept by latents.py, so that the picture
# can be decoded again, or its hands redrawn, without sampling it again.
LATENT_PREFIX = "latents/visor"


def built_in(settings):
    """The model files visor's own features use, named in its code and settings rather than in a model's
    note: [(path, what it is for)]. VISOR.md lists them apart from the models no note names, and offers no
    way to delete them, since a feature would quietly stop working."""
    comfy = settings.comfy_models
    return [(os.path.join(comfy, "loras", DMD2), "the speed-up an SDXL image model with `Fast` ticked draws with"),
            (os.path.join(comfy, "controlnet", POSE_CONTROL["sdxl"]), "drawing an SDXL model's figures in a pose"),
            (os.path.join(comfy, "controlnet", POSE_CONTROL["sd15"]), "drawing an SD 1.5 model's figures in a pose"),
            (settings.whisper_model, "transcribing speech, with whisper.cpp"),
            (settings.kokoro_model, "reading aloud, with Kokoro"),
            (settings.kokoro_voices, "Kokoro's voices"),
            (settings.pose_detector, "finding the people in a picture, to trace their poses"),
            (settings.pose_model, "tracing a pose")]


def _number(options, key, default, low, high):
    """A whole number from a note's line, as an image, video or edit job reads one: the default when
    the line is empty; else between low and high, or the owner is told what is wrong."""
    value = options.get(key)
    if value is None or str(value).strip() == "":
        return default
    try:
        n = int(str(value).strip())
    except ValueError:
        raise MediaError(f"`{key.capitalize()}: {value}` is not a whole number.")
    if not low <= n <= high:
        raise MediaError(f"`{key.capitalize()}:` must be between {low} and {high}.")
    return n


def image_spec(options, image_models, default=None):
    """What to generate, from the note's lines, with the model's own settings filled in.
    image_models is {name: spec} (Settings.image_models)."""
    name = (options.get("model") or default or "").strip().lower()
    if not image_models:
        raise MediaError("there are no image models yet: each is a note in the notes' `models/` folder, "
                         "with `Kind: image`.")
    if not name:
        raise MediaError("the note names no image model, and none is marked as the default. Say which on the "
                         f"`Model:` line: {', '.join(sorted(image_models))}; or tick `Default` in the note of "
                         "the one to use when a note names none.")
    if name not in image_models:
        raise MediaError(f"`Model: {name}` is not an image model visor knows: use "
                         f"{', '.join(sorted(image_models))}.")
    model = dict(DRAWS.get(image_models[name]["kind"], {}), **image_models[name])
    prompt = (options.get("prompt") or "").strip()
    if not prompt:
        raise MediaError("there is no prompt: write what to draw after `Image:` or below the header.")
    sdxl = model["kind"] == "sdxl"
    big, grid = model["kind"] != "sd15", GRID.get(model["kind"], 8)
    quality = (options.get("quality") or "fast").strip().lower()
    if quality not in ("fast", "full"):
        raise MediaError(f"`Quality: {quality}` is not one visor knows: use fast or full.")
    fast = sdxl and model.get("fast") and quality == "fast"
    width, height = model.get("width", 1024 if big else 512), model.get("height", 1024 if big else 768)
    if options.get("size"):
        m = re.fullmatch(r"\s*(\d{3,4})\s*[x×]\s*(\d{3,4})\s*", options["size"])
        if not m:
            raise MediaError(f"`Size: {options['size']}` is not a size: write it as 832x1216.")
        width, height = int(m.group(1)), int(m.group(2))
        if not (256 <= width <= 2048 and 256 <= height <= 2048):
            raise MediaError("a size must be between 256 and 2048 pixels each way.")
    width, height = width // grid * grid, height // grid * grid
    return {
        "name": name, "file": model["file"], "kind": model["kind"],
        "prompt": model.get("prefix", "") + prompt,
        "negative": (options.get("negative") or model.get("negative", NEGATIVE)).strip(),
        "text_encoder": model.get("text_encoder"), "vae": model.get("vae"),
        "width": width, "height": height,
        "count": _number(options, "count", 1, 1, 1000),
        "seed": _number(options, "seed", int(time.time() * 1000) % 2**32, 0, 2**32 - 1),
        "steps": _number(options, "steps", 8 if fast else model.get("steps", 30), 1, 150),
        "cfg": 1.0 if fast else model.get("cfg", 4.0),
        "sampler": "lcm" if fast else model.get("sampler", "dpmpp_2m_sde"),
        "scheduler": "sgm_uniform" if fast else model.get("scheduler", "karras"),
        "lora": DMD2 if fast else None,
        "clip_skip": model.get("clip_skip"),
        "vpred": bool(model.get("vpred")),
        "fast": bool(fast),
        "pose": options.get("pose"),
        "pose_strength": pose_strength(options.get("pose strength")),
        # The characters' own LoRAs (models.py, kind lora): [{"file", "strength"}], for this model's family.
        "loras": [l for l in options.get("loras") or [] if l.get("family", model["kind"]) == model["kind"]],
    }


def decoder_choice(settings, asked, family, role="fast"):
    """What a drawing of this family is decoded with: (the VAE or tiny decoder's name, or None for the model's own,
    and the decoder note's name, or None when no decoder is in use). `asked` is the note's `Decoder:`; left out, it is
    the server's fast decoder (role "fast") or its full one (role "full"). No decoder notes at all: the model's own.
    One whose files this server lacks, the note's choice or the server's own, gives way to the model's own decoder, so that
    no note stops for want of a small file: decoder_lacking says so for the note's choice, and the decoder's own note says
    what is missing."""
    decoders = settings.decoders or {}
    name = (asked or (settings.fast_decoder if role == "fast" else settings.full_decoder) or "").strip().lower()
    if not decoders or not name:
        return None, None
    if name not in decoders:
        raise MediaError(f"`Decoder: {name}` is not a decoder visor knows: use {', '.join(sorted(decoders))}.")
    family = models.decoder_family(family)
    if models.decoder_missing(decoders[name], family, settings.comfy_models):
        return None, None
    return decoders[name].get(family) or None, name


def decoder_lacking(settings, asked, family):
    """The files this server lacks of the decoder a note asks for (its `Decoder:`), for an image model of this family: then
    the model's own decodes instead (decoder_choice). [] when it has them all, or the note asks for none."""
    decoder = (settings.decoders or {}).get((asked or "").strip().lower())
    return [os.path.basename(path) for path in models.decoder_missing(
        decoder, models.decoder_family(family), settings.comfy_models)] if decoder else []


def pose_strength(value):
    if value is None or str(value).strip() == "":
        return 0.8
    try:
        strength = float(str(value).strip())
    except ValueError:
        raise MediaError(f"`Pose strength: {value}` is not a number: use 0.8 to follow the pose, 0.5 loosely, 1.0 exactly.")
    if not 0.0 < strength <= 2.0:
        raise MediaError("`Pose strength:` must be above 0 and at most 2.")
    return strength


def comfy_graph(spec):
    """A ComfyUI workflow, in its API form, from built-in nodes only."""
    if spec["kind"] == "chroma":
        return _chroma_graph(spec)
    graph = {}
    model, clip, vae = _loaded_model(graph, spec)
    graph["positive"] = {"class_type": "CLIPTextEncode", "inputs": {"text": spec["prompt"], "clip": clip}}
    graph["negative"] = {"class_type": "CLIPTextEncode", "inputs": {"text": spec["negative"], "clip": clip}}
    positive, negative = ["positive", 0], ["negative", 0]
    if spec["pose"]:
        # The skeleton image, scaled to the canvas, steers both prompts through the pose control.
        graph["pose_image"] = {"class_type": "LoadImage", "inputs": {"image": spec["pose"]}}
        graph["pose_scaled"] = {"class_type": "ImageScale", "inputs": {
            "image": ["pose_image", 0], "upscale_method": "lanczos", "width": spec["width"], "height": spec["height"],
            "crop": "center"}}
        graph["pose_control"] = {"class_type": "ControlNetLoader", "inputs": {"control_net_name": POSE_CONTROL[spec["kind"]]}}
        graph["posed"] = {"class_type": "ControlNetApplyAdvanced", "inputs": {
            "positive": positive, "negative": negative, "control_net": ["pose_control", 0], "image": ["pose_scaled", 0],
            "strength": spec["pose_strength"], "start_percent": 0.0, "end_percent": 0.8, "vae": vae}}
        positive, negative = ["posed", 0], ["posed", 1]
    graph["latent"] = {"class_type": SPLIT.get(spec["kind"], {}).get("latent", "EmptyLatentImage"),
                       "inputs": {"width": spec["width"], "height": spec["height"], "batch_size": 1}}
    graph["sampler"] = {"class_type": "KSampler", "inputs": {
        "model": model, "positive": positive, "negative": negative, "latent_image": ["latent", 0],
        "seed": spec["seed"], "steps": spec["steps"], "cfg": spec["cfg"], "sampler_name": spec["sampler"],
        "scheduler": spec["scheduler"], "denoise": 1.0}}
    graph["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": _decoder(graph, spec, vae)}}
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "visor"}}
    graph["save_latent"] = {"class_type": "SaveLatent", "inputs": {"samples": ["sampler", 0],
                                                                    "filename_prefix": LATENT_PREFIX}}
    return graph


# Every model is loaded at the size it is stored at. Left to choose, ComfyUI on a processor widens a drawing model to
# 32 bits whenever twice its size would fit in memory, so an 8-bit one can take four times its size and a 16-bit one
# twice; and it widens an 8-bit text encoder to 16 bits. So visor reads how each part is stored, from the table at the
# head of each .safetensors file (no weights are read), and starts ComfyUI told to keep it so (comfy_sizes).
#
# Which part a weight is, by its name in an all-in-one checkpoint; a file in diffusion_models/ or text_encoders/ is
# that part whole. A decoder, LoRA or pose control is left to ComfyUI: each is small.
PARTS = {"unet": ("model.diffusion_model.",), "text-enc": ("text_encoders.", "cond_stage_model.", "conditioner.")}
# How safetensors names a way of storing numbers, and how ComfyUI's options name it.
STORED = {"F8_E4M3": "fp8_e4m3fn", "F8_E5M2": "fp8_e5m2", "BF16": "bf16", "F16": "fp16", "F32": "fp32"}


def safetensors_table(path):
    """The table at the head of a .safetensors file: {weight name: {"dtype", "shape", "data_offsets"}}, or None when
    it cannot be read."""
    try:
        with open(path, "rb") as f:
            size = int.from_bytes(f.read(8), "little")
            table = json.loads(f.read(size)) if 0 < size < 1 << 27 else None
    except (OSError, ValueError):
        return None
    return {k: v for k, v in table.items() if k != "__metadata__" and isinstance(v, dict)} if isinstance(table, dict) else None


def stored_sizes(paths):
    """How the drawing model ("unet") and text encoder ("text-enc") among these weight files are stored, each by the
    numbers most of its bytes are: {part: "fp8_e4m3fn" | "fp8_e5m2" | "bf16" | "fp16" | "fp32"}. A part none of them
    has, or stored some other way, is left out."""
    counted = {part: collections.Counter() for part in PARTS}
    for path in paths:
        folder = os.path.basename(os.path.dirname(path))
        whole = {"diffusion_models": "unet", "text_encoders": "text-enc"}.get(folder)
        if folder not in ("diffusion_models", "text_encoders", "checkpoints"):
            continue
        for name, tensor in (safetensors_table(path) or {}).items():
            part = whole or next((p for p, prefixes in PARTS.items() if name.startswith(prefixes)), None)
            if part:
                start, end = tensor.get("data_offsets") or (0, 0)
                counted[part][tensor.get("dtype")] += end - start
    return {part: STORED[c.most_common(1)[0][0]] for part, c in counted.items()
            if c and c.most_common(1)[0][0] in STORED}


def comfy_sizes(paths):
    """ComfyUI's options that keep the drawing model and text encoder among these files at the size they are stored
    at (stored_sizes): such as ["--fp8_e4m3fn-unet", "--fp8_e4m3fn-text-enc"]."""
    return [f"--{size}-{part}" for part, size in sorted(stored_sizes(paths).items(), reverse=True)]


def _chroma_graph(spec):
    """Chroma's own workflow, as its author publishes it for ComfyUI: the model, the T5 text
    encoder and the Flux decoder are separate files, and sampling is the custom kind."""
    graph = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": spec["file"],
                                                        "weight_dtype": "default"}},
        "shift": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["unet", 0], "shift": 1.0}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": spec["text_encoder"], "type": "chroma"}},
        "t5": {"class_type": "T5TokenizerOptions", "inputs": {"clip": ["clip", 0], "min_padding": 1, "min_length": 0}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": spec["vae"]}},
        "positive": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["prompt"], "clip": ["t5", 0]}},
        "negative": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["negative"], "clip": ["t5", 0]}},
        "guider": {"class_type": "CFGGuider", "inputs": {"model": ["shift", 0], "positive": ["positive", 0],
                                                         "negative": ["negative", 0], "cfg": spec["cfg"]}},
        "pick": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": spec["sampler"]}},
        "sigmas": {"class_type": "BetaSamplingScheduler",
                   "inputs": {"model": ["shift", 0], "steps": spec["steps"], "alpha": 0.45, "beta": 0.45}},
        "noise": {"class_type": "RandomNoise", "inputs": {"noise_seed": spec["seed"]}},
        "latent": {"class_type": "EmptySD3LatentImage",
                   "inputs": {"width": spec["width"], "height": spec["height"], "batch_size": 1}},
        "sampler": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["pick", 0], "sigmas": ["sigmas", 0],
            "latent_image": ["latent", 0]}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "visor"}},
        "save_latent": {"class_type": "SaveLatent", "inputs": {"samples": ["sampler", 0],
                                                                "filename_prefix": LATENT_PREFIX}},
    }
    graph["shift"]["inputs"]["model"], clip = _with_loras(graph, spec, ["unet", 0], ["clip", 0])
    graph["t5"]["inputs"]["clip"] = clip
    graph["decode"]["inputs"]["vae"] = _decoder(graph, spec, ["vae", 0])
    return graph


class _UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path, timeout=60):
        super().__init__("localhost", timeout=timeout)
        self.socket_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def _comfy(sock, method, path, body=None):
    conn = _UnixHTTP(sock)
    try:
        conn.request(method, path, json.dumps(body) if body is not None else None,
                     {"Content-Type": "application/json"} if body is not None else {})
        reply = conn.getresponse()
        data = reply.read()
        return reply.status, (json.loads(data) if data.strip() else {})
    except http.client.HTTPException as error:  # the connection dropped mid-answer
        raise OSError(f"ComfyUI dropped the connection: {error!r}") from error
    finally:
        conn.close()


def _ask(sock, job, method, path, body=None):
    """A request to ComfyUI once it is up: any failure to talk to it is told to the owner. One that only looks and has
    no answer within a minute is no failure, as it may be too busy drawing to answer: (None, {}), to look again."""
    try:
        return _comfy(sock, method, path, body)
    except TimeoutError if method == "GET" else ():
        return None, {}
    except (OSError, ValueError) as error:
        raise MediaError(f"lost touch with ComfyUI ({error}):\n\n```\n{_tail(job)}\n```")


# Who visor is to ComfyUI: the workflows it sends, and the messages it hears back about them.
CLIENT = "visor"


def stage_times(marks):
    """How long each node of a workflow took, in seconds, by its name, from when ComfyUI said each began
    (`[(time, node)]`, the last a None: the end). A node it did not run (kept from the last picture) is absent;
    {} when the marks are too few to say."""
    stages = {}
    for (began, node), (ended, _) in zip(marks, marks[1:]):
        if node:
            stages[node] = stages.get(node, 0.0) + (ended - began)
    return stages


# What each node of the workflows here is called (comfy_graph, finish_graph, hands_graph), by what it does.
SAMPLING, DECODING, ENCODING, SAVING = ("sampler",), ("decode",), ("encode",), ("save",)


def timing_said(stages, steps=None):
    """What the stages of a drawing took, for the note: `sampling 31 s (3.9 s a step), decoding 5 s, 2 s besides`.
    "" when nothing was heard."""
    if not stages:
        return ""
    def total(names):
        return sum(stages.get(n, 0.0) for n in names)
    sampling, decoding, encoding = total(SAMPLING), total(DECODING), total(ENCODING)
    rest = sum(stages.values()) - sampling - decoding - encoding
    parts = []
    if sampling:
        parts.append(f"sampling {sampling:.0f} s" + (f" ({sampling / steps:.1f} s a step)" if steps else ""))
    if encoding:
        parts.append(f"encoding {encoding:.0f} s")
    if decoding:
        parts.append(f"decoding {decoding:.1f} s")
    if rest >= 0.5:
        parts.append(f"{rest:.0f} s loading and saving")
    return ", ".join(parts)


# How much of a picture an edit changed (picture_change), run with ComfyUI's Python, which has Pillow: the mean
# difference of every pixel's colours from the other picture's, as a share of the most it could be.
_CHANGE = (
    "import sys\n"
    "from PIL import Image, ImageChops, ImageStat\n"
    "a, b = (Image.open(p).convert('RGB') for p in sys.argv[1:3])\n"
    "if a.size != b.size:\n"
    "    b = b.resize(a.size)\n"
    "print(round(sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3 / 255 * 100, 1))\n")


def picture_change(settings, before, after):
    """How much an edit changed a picture, 0 to 100: near 0 it did nothing; near 100 it drew something else. The
    edited picture is compared at the first's size. None when it cannot be worked out."""
    try:
        done = subprocess.run([settings.comfy_python, "-I", "-c", _CHANGE, before, after], capture_output=True,
                              text=True, timeout=120)
        return float(done.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def comfy_error(messages):
    """What went wrong, from the messages ComfyUI keeps of a workflow that failed: the node, the error's kind and its
    message, without the inputs it also keeps (whole tensors, thousands of characters of zeros)."""
    for event, data in messages or []:
        if event == "execution_error" and isinstance(data, dict):
            said = f"{data.get('node_type') or 'a node'} ({data.get('node_id')}): {data.get('exception_type') or 'error'}"
            message = str(data.get("exception_message") or "").strip()
            return (said + (f": {message}" if message else ""))[:800]
    return json.dumps(messages)[-800:]


class _Previews(threading.Thread):
    """What ComfyUI tells visor while it draws, over its websocket: how far the picture has got
    (step, of steps) and a preview of it as it stands. With `--preview-method auto` the preview is a
    small rough sketch in colour, or close to the finished look when TAESD's decoders are in the
    models folder's vae_approx/. Kept so that a picture cut off part way can still be shown."""

    def __init__(self, sock_path):
        super().__init__(daemon=True)
        self.sock_path, self.sock = sock_path, None
        self.step = None      # (step, steps) of the picture being drawn
        self.preview = None   # (image bytes, extension)
        self.marks = []       # [(time, node)]: when each node of the workflow began; node None when it ended

    def run(self):
        try:
            self._listen()
        except (OSError, ValueError):
            pass  # no previews: a picture cut off is then said, not shown

    def _listen(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self.sock_path)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(f"GET /ws?clientId={CLIENT} HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\n"
                          f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        reader = self.sock.makefile("rb")
        if b" 101 " not in reader.readline():
            return
        while reader.readline() not in (b"\r\n", b""):
            pass
        message, kind = b"", None
        while True:
            head = reader.read(2)
            if len(head) < 2:
                return
            final, opcode, length = head[0] & 0x80, head[0] & 0x0F, head[1] & 0x7F
            if length >= 126:
                length = int.from_bytes(reader.read(2 if length == 126 else 8), "big")
            mask = reader.read(4) if head[1] & 0x80 else None
            data = reader.read(length)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 8:  # closed
                return
            if opcode == 9:  # a ping, answered
                pong = os.urandom(4)
                self.sock.sendall(bytes([0x8A, 0x80 | len(data)]) + pong + bytes(b ^ pong[i % 4] for i, b in enumerate(data)))
                continue
            if opcode in (1, 2):
                message, kind = data, opcode
            elif opcode == 0:
                message += data
            else:
                continue
            if final:
                self._heard(kind, message)

    def _heard(self, kind, data):
        if kind == 1:
            said = json.loads(data)
            if said.get("type") == "progress":
                step = said.get("data") or {}
                self.step = (step.get("value"), step.get("max"))
            elif said.get("type") == "executing":
                self.marks.append((time.time(), (said.get("data") or {}).get("node")))
            return
        event = int.from_bytes(data[:4], "big")
        if event == 1:  # a preview: its format (1 JPEG, 2 PNG), then the picture
            self.preview = (data[8:], ".png" if int.from_bytes(data[4:8], "big") == 2 else ".jpg")
        elif event == 4:  # a preview with metadata: its length, the metadata as JSON, then the picture
            size = int.from_bytes(data[4:8], "big")
            about = json.loads(data[8:8 + size])
            self.preview = (data[8 + size:], ".png" if "png" in str(about.get("image_type", "")) else ".jpg")

    def close(self):
        try:
            self.sock and self.sock.close()
        except OSError:
            pass


def _numbered(on_progress, n):
    """on_progress(n, step, steps) for the nth of a job's pictures, as ComfyUI's run calls it (step, steps)."""
    return (lambda step, steps: on_progress(n, step, steps)) if on_progress else None


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def generate(settings, options, job, on_progress=None, on_image=None, on_unfinished=None, on_ready=None,
             on_latent=None, server=None):
    """Draw images: Count: of them, from Seed: upwards. Returns {"files", "spec", "seeds"}.
    options["pose"], if given, is the path of a pose skeleton image; it is copied into
    the job for ComfyUI to load. on_image(path, seed, n) is called as each is done; when the
    job is cut off (stopped, or ComfyUI failing) part way through a picture,
    on_unfinished(path, seed, n, step, steps) is given ComfyUI's last preview of it, before
    the error is raised. step and steps are None when ComfyUI did not say. on_ready(seconds) once
    ComfyUI is up; on_progress(n, step, steps) as picture n gets further; on_latent(path, seed, n, spec) after
    on_image, with the latent the picture was decoded from and the spec it was drawn with. server: a comfy_server
    already started (its job folder must be `job`), drawn against without starting ComfyUI again."""
    pose = options.get("pose")
    if pose:
        if not os.path.isfile(pose):
            raise MediaError(f"the pose image `{os.path.basename(pose)}` was not found.")
        os.makedirs(os.path.join(job, "input"), exist_ok=True)
        shutil.copyfile(pose, os.path.join(job, "input", "pose" + os.path.splitext(pose)[1].lower()))
        options = dict(options, pose="pose" + os.path.splitext(pose)[1].lower())
    spec = image_spec(options, settings.image_models, settings.default_image)
    spec["decode_with"], spec["decoder"] = decoder_choice(settings, options.get("decoder"), spec["kind"])
    if spec["pose"] and spec["kind"] not in POSE_CONTROL:
        raise MediaError(f"`{spec['name']}` cannot take a pose: the pose controls are for the SDXL and SD 1.5 models.")
    # One image at a time, each from the next seed, so that a large count neither fills
    # memory nor holds everything back until the end: on_image gets each as it is done,
    # and a stop between images keeps the ones made.
    files, seeds, timings, latents = [], [], [], []
    with (contextlib.nullcontext(server) if server is not None else comfy_server(settings, job, spec)) as comfy:
        if on_ready:
            on_ready(comfy.started_in)
        for i in range(spec["count"]):
            if i and stopped(job):
                break
            this = dict(spec, seed=(spec["seed"] + i) % 2**32)
            had = set(_files_under(os.path.join(job, "out", "latents")))
            try:
                (made,) = comfy.run(comfy_graph(this), _numbered(on_progress, i + 1))
            except MediaError:
                cut = comfy.unfinished(f"unfinished-{i + 1}")
                if cut and on_unfinished:
                    on_unfinished(cut[0], this["seed"], i + 1, *(cut[1] or (None, None)))
                raise
            files.append(made)
            seeds.append(this["seed"])
            timings.append(dict(comfy.stages))
            new = sorted(set(_files_under(os.path.join(job, "out", "latents"))) - had)
            latents.append(new[-1] if new else None)
            if on_image:
                on_image(made, this["seed"], i + 1)
            if on_latent and latents[-1]:
                on_latent(latents[-1], this["seed"], i + 1, this)
    return {"files": files, "spec": spec, "seeds": seeds, "timings": timings, "latents": latents}


# ── Improving an image: finish (a higher-resolution pass) and fix hands (redrawn) ──

FINISH_SCALE = 1.5        # the finish pass redraws at this many times the size
FINISH_DENOISE = 0.4      # how much it may change: detail, not composition
FINISH_STEPS = 8          # at that denoise only a few of them are sampled; 8 looked as good as 20, in under half the time
HANDS_DENOISE = 0.75      # a hand is redrawn almost from scratch, inside its box
HANDS_PROMPT = "detailed hand, five fingers, correct anatomy, natural pose"
HANDS_NEGATIVE = "deformed hand, extra fingers, missing fingers, fused fingers, extra limbs, blurry"
# The families Fix hands and Finish work with (models.py says why), and their names.
IMPROVES, IMPROVES_SAID = models.IMPROVES, models.IMPROVES_SAID


def improvers(image_models):
    """The image models Fix hands and Finish work with, by name."""
    return sorted(name for name, spec in image_models.items() if spec["kind"] in IMPROVES)


def check_improvable(settings, options):
    """Say, before anything is drawn, when the note's model is one Fix hands and Finish do not work with."""
    spec = image_spec(dict(options, pose=None, prompt=options.get("prompt") or "-"), settings.image_models,
                      settings.default_image)
    if spec["kind"] not in IMPROVES:
        able = improvers(settings.image_models)
        raise MediaError(f"`Fix hands` and `Finish` work with the {IMPROVES_SAID} models"
                         + (f" ({', '.join(f'`{n}`' for n in able)} on this server)" if able else "")
                         + f", and `{spec['name']}` is a {models.FAMILY_NAMES[spec['kind']]} model. Nothing was drawn: untick them to "
                         "draw with it, or tick one of those models.")


def _decoder(graph, spec, own):
    """The VAE the final decode uses: the spec's decode_with (a tiny decoder's name or a VAE file), loaded; else
    `own`, the model's own, as the caller has it."""
    if not spec.get("decode_with"):
        return own
    graph["decoder"] = {"class_type": "VAELoader", "inputs": {"vae_name": spec["decode_with"]}}
    return ["decoder", 0]


def _with_loras(graph, spec, model, clip):
    """The model and its text encoder with the spec's LoRAs chained onto both, the fast add-on first: (model, clip) references."""
    if spec["lora"]:
        graph["lora"] = {"class_type": "LoraLoader", "inputs": {
            "model": model, "clip": clip, "lora_name": spec["lora"], "strength_model": 1.0, "strength_clip": 1.0}}
        model, clip = ["lora", 0], ["lora", 1]
    for i, extra in enumerate(spec.get("loras") or []):
        graph[f"added_lora{i}"] = {"class_type": "LoraLoader", "inputs": {
            "model": model, "clip": clip, "lora_name": extra["file"], "strength_model": float(extra["strength"]),
            "strength_clip": float(extra["strength"])}}
        model, clip = [f"added_lora{i}", 0], [f"added_lora{i}", 1]
    return model, clip


def _loaded_model(graph, spec):
    """The model, from its checkpoint or its three files (SPLIT), with the LoRAs, CLIP skip and v-prediction the spec asks
    for: the front of every workflow but Chroma's. Returns (model, clip, vae) references. With the spec's vae_file, a pass that encodes
    and decodes a picture (improve) does both with it, a VAE file or the full decoder's own."""
    split = SPLIT.get(spec["kind"])
    if split:
        graph["unet"] = {"class_type": "UNETLoader", "inputs": {"unet_name": spec["file"], "weight_dtype": "default"}}
        graph["clip"] = {"class_type": "CLIPLoader", "inputs": {"clip_name": spec["text_encoder"], "type": split["type"]}}
        model, clip, vae = ["unet", 0], ["clip", 0], ["vae", 0]
        if split.get("pad"):
            graph["t5"] = {"class_type": "T5TokenizerOptions", "inputs": {
                "clip": clip, "min_padding": split["pad"], "min_length": split["pad"]}}
            clip = ["t5", 0]
        if not spec.get("vae_file"):
            graph["vae"] = {"class_type": "VAELoader", "inputs": {"vae_name": spec["vae"]}}
    else:
        graph["checkpoint"] = {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": spec["file"]}}
        model, clip, vae = ["checkpoint", 0], ["checkpoint", 1], ["checkpoint", 2]
    if spec.get("vae_file"):
        graph["full_vae"] = {"class_type": "VAELoader", "inputs": {"vae_name": spec["vae_file"]}}
        vae = ["full_vae", 0]
    model, clip = _with_loras(graph, spec, model, clip)
    if spec["clip_skip"]:
        graph["clip_skip"] = {"class_type": "CLIPSetLastLayer",
                              "inputs": {"clip": clip, "stop_at_clip_layer": -spec["clip_skip"]}}
        clip = ["clip_skip", 0]
    if spec["vpred"]:
        graph["vpred"] = {"class_type": "ModelSamplingDiscrete",
                          "inputs": {"model": model, "sampling": "v_prediction", "zsnr": True}}
        model = ["vpred", 0]
    return model, clip, vae


def _enlarged(graph, upscaler, size=None):
    """The graph's `image` enlarged by an upscaler (models.upscalers), and brought to size, (width, height), when given."""
    graph["upscaler"] = {"class_type": "UpscaleModelLoader", "inputs": {"model_name": upscaler["file"]}}
    graph["enlarged"] = {"class_type": "ImageUpscaleWithModel", "inputs": {"upscale_model": ["upscaler", 0], "image": ["image", 0]}}
    if not size:
        return ["enlarged", 0]
    graph["sized"] = {"class_type": "ImageScale", "inputs": {"image": ["enlarged", 0], "upscale_method": "lanczos",
                                                              "width": size[0], "height": size[1], "crop": "disabled"}}
    return ["sized", 0]


def upscale_graph(image_name, upscaler, width, height):
    """An image of this size enlarged by an upscaler, and nothing redrawn: to its note's `Scale:`, else by its own."""
    graph = {"image": {"class_type": "LoadImage", "inputs": {"image": image_name}}}
    scale = upscaler.get("scale")
    bigger = _enlarged(graph, upscaler, (round(width * scale), round(height * scale)) if scale else None)
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": bigger, "filename_prefix": "upscaled"}}
    return graph


def finish_graph(spec, image_name, upscaler=None, size=None):
    """Redraw an image at FINISH_SCALE times its size with the same prompt: the "hires fix". upscaler: what enlarges it
    first, from size, (width, height), for sharper lines to redraw from; else it is plainly scaled."""
    graph = {}
    model, clip, vae = _loaded_model(graph, spec)
    graph["positive"] = {"class_type": "CLIPTextEncode", "inputs": {"text": spec["prompt"], "clip": clip}}
    graph["negative"] = {"class_type": "CLIPTextEncode", "inputs": {"text": spec["negative"], "clip": clip}}
    graph["image"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    graph["bigger"] = {"class_type": "ImageScaleBy", "inputs": {"image": ["image", 0], "upscale_method": "lanczos",
                                                                 "scale_by": FINISH_SCALE}}
    bigger = ["bigger", 0]
    if upscaler:
        del graph["bigger"]
        grid = GRID.get(spec["kind"], 8)
        bigger = _enlarged(graph, upscaler, tuple(int(side * FINISH_SCALE) // grid * grid for side in size))
    graph["encode"] = {"class_type": "VAEEncode", "inputs": {"pixels": bigger, "vae": vae}}
    graph["sampler"] = {"class_type": "KSampler", "inputs": {
        "model": model, "positive": ["positive", 0], "negative": ["negative", 0], "latent_image": ["encode", 0],
        "seed": spec["seed"], "steps": FINISH_STEPS, "cfg": spec["cfg"],
        "sampler_name": spec["sampler"], "scheduler": spec["scheduler"], "denoise": FINISH_DENOISE}}
    graph["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": vae}}
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "finished"}}
    return graph


def hands_graph(spec, image_name, boxes, width, height):
    """Redraw the hands inside their boxes, the rest of the image untouched."""
    graph = {}
    model, clip, vae = _loaded_model(graph, spec)
    graph["positive"] = {"class_type": "CLIPTextEncode",
                         "inputs": {"text": f"{HANDS_PROMPT}, {spec['prompt']}", "clip": clip}}
    graph["negative"] = {"class_type": "CLIPTextEncode",
                         "inputs": {"text": f"{HANDS_NEGATIVE}, {spec['negative']}", "clip": clip}}
    graph["image"] = {"class_type": "LoadImage", "inputs": {"image": image_name}}
    # One mask: black everywhere, white in each hand's box, edges feathered.
    graph["mask"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": width, "height": height}}
    mask = ["mask", 0]
    for i, box in enumerate(boxes):
        graph[f"box{i}"] = {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": max(8, box["w"]), "height": max(8, box["h"])}}
        graph[f"mask{i}"] = {"class_type": "MaskComposite", "inputs": {
            "destination": mask, "source": [f"box{i}", 0], "x": box["x"], "y": box["y"], "operation": "or"}}
        mask = [f"mask{i}", 0]
    graph["soft"] = {"class_type": "GrowMask", "inputs": {"mask": mask, "expand": 6, "tapered_corners": True}}
    graph["encode"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["image", 0], "vae": vae}}
    graph["masked"] = {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["encode", 0], "mask": ["soft", 0]}}
    graph["sampler"] = {"class_type": "KSampler", "inputs": {
        "model": model, "positive": ["positive", 0], "negative": ["negative", 0], "latent_image": ["masked", 0],
        "seed": spec["seed"] + 1, "steps": max(spec["steps"], 12 if spec["fast"] else 24), "cfg": spec["cfg"],
        "sampler_name": spec["sampler"], "scheduler": spec["scheduler"], "denoise": HANDS_DENOISE}}
    graph["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": vae}}
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "hands"}}
    return graph


HANDS_REGION = {"sdxl": 448, "sd15": 320}   # a hand is redrawn in a window at least this many pixels across


def hands_regions(boxes, width, height, kind):
    """For each hand box (x, y, w, h in pixels), the window it is redrawn in: the box with the picture around it,
    at least HANDS_REGION across (or the whole picture where that is smaller), on the latent's grid of 8 pixels.
    Returns [(window x, y, w, h, the box inside the window as x, y, w, h)]."""
    least = HANDS_REGION.get(kind, 512)
    out = []
    for box in boxes:
        w = min(width // 8 * 8, max(least, (box["w"] * 7 // 5 + 7) // 8 * 8))
        h = min(height // 8 * 8, max(least, (box["h"] * 7 // 5 + 7) // 8 * 8))
        x = min(max(0, box["x"] + box["w"] // 2 - w // 2) // 8 * 8, width // 8 * 8 - w)
        y = min(max(0, box["y"] + box["h"] // 2 - h // 2) // 8 * 8, height // 8 * 8 - h)
        out.append((x, y, w, h, box["x"] - x, box["y"] - y, box["w"], box["h"]))
    return out


def hands_latent_graph(spec, latent_name, boxes, width, height):
    """Redraw the hands in a picture's saved latent: each hand's window is cropped out of the latent, redrawn
    there (only the hand's box, the rest of the window as it was) and put back, and the picture is decoded once,
    at the end. No encode, and the sampler only works on the windows."""
    graph = {}
    model, clip, vae = _loaded_model(graph, spec)
    graph["positive"] = {"class_type": "CLIPTextEncode",
                         "inputs": {"text": f"{HANDS_PROMPT}, {spec['prompt']}", "clip": clip}}
    graph["negative"] = {"class_type": "CLIPTextEncode",
                         "inputs": {"text": f"{HANDS_NEGATIVE}, {spec['negative']}", "clip": clip}}
    graph["latent"] = {"class_type": "LoadLatent", "inputs": {"latent": latent_name}}
    current = ["latent", 0]
    for i, (x, y, w, h, bx, by, bw, bh) in enumerate(hands_regions(boxes, width, height, spec["kind"])):
        graph[f"crop{i}"] = {"class_type": "LatentCrop", "inputs": {"samples": current, "width": w, "height": h,
                                                                      "x": x, "y": y}}
        graph[f"window{i}"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": w, "height": h}}
        graph[f"box{i}"] = {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": max(8, bw), "height": max(8, bh)}}
        graph[f"in{i}"] = {"class_type": "MaskComposite", "inputs": {
            "destination": [f"window{i}", 0], "source": [f"box{i}", 0], "x": bx, "y": by, "operation": "or"}}
        graph[f"soft{i}"] = {"class_type": "GrowMask", "inputs": {"mask": [f"in{i}", 0], "expand": 6,
                                                                   "tapered_corners": True}}
        graph[f"masked{i}"] = {"class_type": "SetLatentNoiseMask", "inputs": {
            "samples": [f"crop{i}", 0], "mask": [f"soft{i}", 0]}}
        graph[f"sampler{i}"] = {"class_type": "KSampler", "inputs": {
            "model": model, "positive": ["positive", 0], "negative": ["negative", 0], "latent_image": [f"masked{i}", 0],
            "seed": spec["seed"] + 1 + i, "steps": max(spec["steps"], 12 if spec["fast"] else 24), "cfg": spec["cfg"],
            "sampler_name": spec["sampler"], "scheduler": spec["scheduler"], "denoise": HANDS_DENOISE}}
        graph[f"put{i}"] = {"class_type": "LatentCompositeMasked", "inputs": {
            "destination": current, "source": [f"sampler{i}", 0], "x": x, "y": y, "resize_source": False,
            "mask": [f"soft{i}", 0]}}
        current = [f"put{i}", 0]
    graph["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": current, "vae": vae}}
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "hands"}}
    return graph


def _png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise MediaError(f"`{os.path.basename(path)}` is not a PNG image.")
    import struct
    return struct.unpack(">II", head[16:24])


def improve(settings, options, images, job, hands=False, finish=False, latents=None, on_progress=None, on_image=None,
            upscale=False, upscalers=()):
    """Make improved copies of images: hands redrawn, then a finish pass, then enlarged by an upscaler, as asked.
    upscalers: [an upscaler with its name (models.upscalers)], which enlarge the image before its finish pass too; each
    makes a copy of its own. To be enlarged and no more, an image needs no image model. on_image(source,
    improved png, note, n) as each is done. latents: {picture: (its saved latent, facts)}: a picture of
    this model whose latent is kept has its hands redrawn in the latent, with no encode. Returns {"files": [(source, improved png)], "spec",
    "notes": [text per image]}."""
    if not (hands or finish or upscale):
        raise MediaError("nothing to improve: tick `Fix hands`, `Finish` or `Upscale`.")
    if upscale and not upscalers:
        raise MediaError("there is no upscaler to enlarge with: each is a note in `models/`, with `Kind: upscaler`.")
    if hands or finish:
        check_improvable(settings, options)
        spec = image_spec(dict(options, pose=None), settings.image_models, settings.default_image)
        # Both ways through the full decoder: a picture first decoded with a tiny one is no place to start from.
        spec["vae_file"], spec["decoder"] = decoder_choice(settings, None, spec["kind"], role="full")
    else:
        spec = {"name": upscalers[0]["name"],
                "weights": [os.path.join(settings.comfy_models, "upscale_models", u["file"]) for u in upscalers]}
    os.makedirs(os.path.join(job, "input"), exist_ok=True)
    results, notes = [], []
    with comfy_server(settings, job, spec) as comfy:
        for i, source in enumerate(images):
            name = f"source{i}.png"
            shutil.copyfile(source, os.path.join(job, "input", name))
            width, height = _png_size(source)
            current, note = name, []
            if hands:
                step = os.path.join(job, f"trace{i}")
                os.makedirs(step, exist_ok=True)
                traced = trace_pose(settings, source, step, "wholebody")
                with open(traced["file"] + ".hands.json") as f:
                    boxes = json.load(f)
                if boxes:
                    kept, facts = (latents or {}).get(source) or (None, None)
                    if (kept and spec["kind"] in HANDS_REGION and facts.get("model") == spec["name"] and (facts.get("width"), facts.get("height")) == (width, height)):
                        shutil.copyfile(kept, os.path.join(job, "input", f"source{i}.latent"))
                        graph = hands_latent_graph(spec, f"source{i}.latent", boxes, width, height)
                    else:
                        graph = hands_graph(spec, current, boxes, width, height)
                    (out,) = comfy.run(graph, on_progress)
                    current = f"handsdone{i}.png"
                    shutil.copyfile(out, os.path.join(job, "input", current))
                    note.append(f"{len(boxes)} hand{'s' if len(boxes) != 1 else ''} redrawn"
                                + (" from the saved latent" if "latent" in graph else ""))
                else:
                    note.append("no hands found to redraw")
            before, said = current, note
            for k, upscaler in enumerate((upscalers or [None]) if finish or upscale else [None]):
                current, note = before, list(said)
                if finish:
                    (out,) = comfy.run(finish_graph(spec, current, upscaler, (width, height)), on_progress)
                    current = f"finished{i}{f'-{k}' if k else ''}.png"
                    shutil.copyfile(out, os.path.join(job, "input", current))
                    note.append("finished at {}×{}".format(*_png_size(out))
                                + (f", enlarged first by `{upscaler['name']}`" if upscaler else ""))
                if upscale:
                    (out,) = comfy.run(upscale_graph(current, upscaler, *_png_size(os.path.join(job, "input", current))), on_progress)
                    current = f"upscaled{i}{f'-{k}' if k else ''}.png"
                    shutil.copyfile(out, os.path.join(job, "input", current))
                    note.append("enlarged to {}×{} by `{}`".format(*_png_size(out), upscaler["name"]))
                results.append((source, os.path.join(job, "input", current)))
                notes.append(", ".join(note))
                if on_image:
                    on_image(source, results[-1][1], notes[-1], len(results))
    return {"files": results, "spec": spec, "notes": notes}


def redecode_graph(spec, latent_name):
    """A picture decoded again from its saved latent: nothing is sampled. The decoder is the spec's vae_file when it
    names one, else the model's own: its VAE file when it has one, else loaded with its checkpoint."""
    graph = {"latent": {"class_type": "LoadLatent", "inputs": {"latent": latent_name}}}
    if spec.get("vae_file") or spec.get("vae"):
        graph["full_vae"] = {"class_type": "VAELoader", "inputs": {"vae_name": spec.get("vae_file") or spec["vae"]}}
        vae = ["full_vae", 0]
    else:
        graph["checkpoint"] = {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": spec["file"]}}
        vae = ["checkpoint", 2]
    graph["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["latent", 0], "vae": vae}}
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "redecoded"}}
    return graph


def redecode(settings, options, latents, job, on_progress=None, on_image=None):
    """Decode pictures again, with the server's full decoder, from the latents kept when they were drawn: no
    sampling, so a picture first decoded by a tiny decoder takes seconds, not minutes. latents: [(latent file,
    source picture)], all of the model `options` names. on_image(source, new png, n) as each is done. Returns
    {"files": [(source, new png)], "spec", "timings"}."""
    spec = image_spec(dict(options, pose=None, prompt=options.get("prompt") or "-"), settings.image_models,
                      settings.default_image)
    spec["vae_file"], spec["decoder"] = decoder_choice(settings, None, spec["kind"], role="full")
    os.makedirs(os.path.join(job, "input"), exist_ok=True)
    results = []
    with comfy_server(settings, job, spec) as comfy:
        for i, (latent, source) in enumerate(latents):
            name = f"redecode{i}.latent"
            shutil.copyfile(latent, os.path.join(job, "input", name))
            (out,) = comfy.run(redecode_graph(spec, name), on_progress)
            results.append((source, out))
            if on_image:
                on_image(source, out, i + 1)
    return {"files": results, "spec": spec, "timings": [getattr(comfy, "stages", None)]}


def _weights_for(settings, spec):
    if models.FAMILIES.get(spec["kind"]) == "diffusion_models":
        weights = [os.path.join(settings.comfy_models, "diffusion_models", spec["file"]),
                   os.path.join(settings.comfy_models, "text_encoders", spec["text_encoder"]),
                   os.path.join(settings.comfy_models, "vae", spec["vae"])]
    else:
        weights = [os.path.join(settings.comfy_models, "checkpoints", spec["file"])]
    if spec["lora"]:
        weights.append(os.path.join(settings.comfy_models, "loras", spec["lora"]))
    weights += [os.path.join(settings.comfy_models, "loras", extra["file"]) for extra in spec.get("loras") or []]
    if spec["pose"]:
        weights.append(os.path.join(settings.comfy_models, "controlnet", POSE_CONTROL[spec["kind"]]))
    return weights


class comfy_server:
    """ComfyUI started for one job, walled in, reached through a socket in the job folder;
    `run` sends one workflow and returns the images it saved. Several workflows can run
    against one start, which saves the minutes PyTorch takes to load."""

    def __init__(self, settings, job, spec):
        self.settings, self.job, self.spec = settings, job, spec
        self.server, self.previews = None, None
        self.started_in = None  # seconds ComfyUI took to start and answer
        self.stages = {}        # seconds each node of the last workflow took, by the node's name (stage_times)

    def __enter__(self):
        settings, job, spec = self.settings, self.job, self.spec
        main = os.path.join(settings.comfyui, "main.py")
        weights = spec.get("weights") or _weights_for(settings, spec)
        _require(main, settings.comfy_python, what="Image generation (ComfyUI, an install of its own: "
                                                   "`dispatch.py check` on the server says what is missing)")
        missing = [path for path in weights if not os.path.exists(path)]
        if missing:
            raise MediaError(
                f"the model `{spec['name']}` is not downloaded yet: there is no `{missing[0]}`. In its note, "
                f"`models/{spec['name']}.md`, tick `Fetch` (with its download address, if the note has none): "
                "visor downloads it the next time it is idle, and the note says `On this server: yes` when it is "
                "there. Then move this note back to `inbox/`.")
        for folder in ("out", "temp", "user", "input"):
            os.makedirs(os.path.join(job, folder), exist_ok=True)
        paths = os.path.join(job, "model-paths.yaml")
        with open(paths, "w") as f:
            f.write(f"visor:\n  base_path: {settings.comfy_models}\n  checkpoints: checkpoints\n  loras: loras\n"
                    "  vae: vae\n  text_encoders: text_encoders\n  diffusion_models: diffusion_models\n"
                    "  controlnet: controlnet\n  clip_vision: clip_vision\n  vae_approx: vae_approx\n"
                    "  upscale_models: upscale_models\n")
        self.sock, port = os.path.join(job, "comfy.sock"), _free_port()
        # On the graphics card when its PyTorch can reach one; told to keep to the processor otherwise,
        # since without a card it would fail looking for one.
        processor = [] if (card(settings) or ("processor",))[0] == "card" else ["--cpu"]
        # Each model at the size it is stored at (comfy_sizes); training sets the sizes it trains at itself.
        processor += comfy_sizes(weights) if spec.get("keep_sizes", True) else []
        # ComfyUI listens on a port inside the wall, where the network is its own and empty;
        # socat joins that port to a socket in the job folder, which visor can reach.
        # PyTorch on a graphics card compiles some of its parts as it goes, which fails where there is no C compiler.
        serve = ["sh", "-c", 'export TORCH_DISABLE_NATIVE_JIT=1; sock=$0; port=$1; shift; socat UNIX-LISTEN:"$sock",fork TCP:127.0.0.1:"$port" & exec "$@"',
                 self.sock, str(port), settings.comfy_python, main, *processor, "--listen", "127.0.0.1", "--port", str(port),
                 # No add-ons, no paid cloud nodes; and the built-in add-on installer stays off,
                 # since it runs only when given --enable-manager.
                 "--disable-auto-launch", "--disable-all-custom-nodes", "--disable-api-nodes", "--preview-method", "auto",
                 "--output-directory", os.path.join(job, "out"), "--temp-directory", os.path.join(job, "temp"),
                 "--user-directory", os.path.join(job, "user"), "--input-directory", os.path.join(job, "input"),
                 "--extra-model-paths-config", paths]
        readable = [settings.comfyui, _venv_root(settings.comfy_python), settings.comfy_models]
        self.server = walled(settings, job, readable, serve, background=True, log=os.path.join(job, "comfy.log"))
        began = time.time()
        try:
            self._until_it_answers()
        except MediaError:
            self.__exit__()  # stopped, or it never answered: not left running
            raise
        self.previews = _Previews(self.sock)
        self.previews.start()
        self.started_in = time.time() - began
        return self

    def alive(self):
        """Whether ComfyUI still runs: a drawing that failed may have ended it."""
        return self.server is not None and self.server.poll() is None

    def _until_it_answers(self):
        job = self.job
        while True:  # starting ComfyUI loads Python and PyTorch: up to a few minutes
            if stopped(job):
                raise Stopped("stopped")
            if self.server.poll() is not None:
                raise MediaError("ComfyUI stopped while starting:\n\n```\n" + _tail(job) + "\n```")
            try:
                if _comfy(self.sock, "GET", "/system_stats")[0] == 200:
                    return
            except OSError:
                pass
            time.sleep(0.5)

    def run(self, graph, on_progress=None, saved=None):
        """Send one workflow; returns the pictures it saved, or with saved set, the paths of
        every file under out/ it made (a workflow that saves no picture, such as training).
        on_progress(step, steps) each time ComfyUI says it has got further."""
        job, sock = self.job, self.sock
        before = set(_files_under(os.path.join(job, "out"))) if saved else set()
        if self.previews:
            self.previews.step = self.previews.preview = None  # what is heard from here on is this workflow's
            self.previews.marks = []
        self.stages = {}
        status, reply = _ask(sock, job, "POST", "/prompt", {"prompt": graph, "client_id": CLIENT})
        if status != 200 or "prompt_id" not in reply:
            raise MediaError(f"ComfyUI turned the workflow down: {json.dumps(reply)[:800]}")
        prompt_id = reply["prompt_id"]
        last = None
        while True:
            if stopped(job):
                raise Stopped("stopped")
            if self.server.poll() is not None:
                raise MediaError("ComfyUI stopped while drawing:\n\n```\n" + _tail(job) + "\n```")
            _, history = _ask(sock, job, "GET", f"/history/{prompt_id}")
            entry = history.get(prompt_id)  # absent until the workflow has finished, one way or the other
            if entry:
                self.stages = stage_times(self.previews.marks if self.previews else [])
                state = entry.get("status") or {}
                if state.get("status_str") == "error":
                    raise MediaError("ComfyUI failed: " + comfy_error(state.get("messages")))
                break
            step = self.previews.step if self.previews else None
            if on_progress and step and step[0] is not None and step != last:
                last = step
                on_progress(*step)
            time.sleep(5)
        if saved:
            made = sorted(set(_files_under(os.path.join(job, "out"))) - before)
            if not made:
                raise MediaError(f"ComfyUI finished but saved no {saved}.")
            return made
        files = []
        for output in entry["outputs"].values():
            for image in output.get("images", []):
                path = os.path.join(job, "out", image.get("subfolder", ""), image["filename"])
                if image.get("type") == "output" and path.endswith(".png") and os.path.isfile(path):
                    files.append(path)
        if not files:
            raise MediaError("ComfyUI finished but saved no images.")
        return files

    def unfinished(self, name):
        """The picture being drawn when the workflow was cut off, as far as it had got, written into
        out/ as name: (its path, (step, steps) or None), or None when ComfyUI showed none of it."""
        if not (self.previews and self.previews.preview):
            return None
        picture, ext = self.previews.preview
        path = os.path.join(self.job, "out", name + ext)
        with open(path, "wb") as f:
            f.write(picture)
        return path, self.previews.step

    def __exit__(self, *_):
        if self.previews:
            self.previews.close()
        if self.server is None:
            return
        try:
            os.killpg(self.server.pid, 15)
        except ProcessLookupError:
            return
        try:
            self.server.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(self.server.pid, 9)


# ── Motion: a video traced into a skeleton per frame ──────────────────────────

VIDEO = (".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v")
MOTION_FRAMES = 900  # the most frames one Motion note traces: at 8 a second, nearly two minutes


def motion(settings, video, job, fps=8, parts="body", on_frame=None):
    """Trace the people in a video, frame by frame: a skeleton video to watch, and every
    frame's points as JSON for an animation program. Returns {"video", "keypoints",
    "frames", "found"} (found: how many frames had a person in them)."""
    _require(settings.pose_python, settings.pose_detector, settings.pose_model, what="Motion capture (rtmlib)")
    if parts not in ("body", "wholebody"):
        raise MediaError(f"`Pose parts: {parts}` is not one visor knows: use body or wholebody.")
    source = "input" + os.path.splitext(video)[1].lower()
    shutil.copyfile(video, os.path.join(job, source))
    os.makedirs(os.path.join(job, "frames"), exist_ok=True)
    walled(settings, job, [], ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", source,
                               "-vf", f"fps={fps}", "-frames:v", str(MOTION_FRAMES + 1), "frames/%05d.png"])
    frames = sorted(n for n in os.listdir(os.path.join(job, "frames")) if n.endswith(".png"))
    if not frames:
        raise MediaError(f"no frames could be read from `{os.path.basename(video)}`.")
    if len(frames) > MOTION_FRAMES:
        raise MediaError(f"the video is longer than {MOTION_FRAMES} frames at {fps} a second: cut it shorter, or "
                         "ask for fewer frames a second with `Frames per second:`.")
    os.makedirs(os.path.join(job, "skeletons"), exist_ok=True)
    keypoints, found = [], 0
    for n, frame in enumerate(frames, start=1):
        if stopped(job):
            raise Stopped("stopped")
        out = os.path.join("skeletons", frame)
        walled(settings, job, [_venv_root(settings.pose_python), os.path.dirname(settings.pose_detector),
                               os.path.join(HERE, "media")],
               [settings.pose_python, os.path.join(HERE, "media", "trace_pose.py"), os.path.join("frames", frame), out,
                settings.pose_detector, settings.pose_model, parts])
        try:
            with open(os.path.join(job, out + ".keypoints.json"), encoding="utf-8") as f:
                people = json.load(f)
        except (OSError, ValueError):
            people = []
        found += bool(people)
        keypoints.append(people)
        if on_frame:
            on_frame(n, len(frames))
    walled(settings, job, [], ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(fps),
                               "-i", "skeletons/%05d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p", "motion.mp4"])
    with open(os.path.join(job, "motion.json"), "w", encoding="utf-8") as f:
        json.dump({"fps": fps, "parts": parts, "order": "OpenPose", "point": "[x, y, score]", "frames": keypoints}, f)
    return {"video": os.path.join(job, "motion.mp4"), "keypoints": os.path.join(job, "motion.json"),
            "frames": len(frames), "found": found}


# ── Video: a short clip from what happens, and a picture or a video to start from ──

# What each family of video model runs at when its note leaves a setting empty (models.VIDEO_FAMILIES),
# as its makers publish it: an LTX-Video model distilled for 8 steps, and a Wan all-in-one merge with
# its 4-step speed-up inside. Frames come in steps of `frames`, plus one: 8n + 1 for LTX, 4n + 1 for Wan.
VIDEO_FAMILY = {
    "ltxv": {"steps": 8, "cfg": 1.0, "sampler": "euler", "fps": 24, "width": 768, "height": 512, "frames": 8},
    "wan": {"steps": 4, "cfg": 1.0, "sampler": "dpmpp_sde", "scheduler": "beta", "shift": 8.0, "fps": 16,
            "width": 832, "height": 480, "frames": 4},
}
SECONDS = 2.0       # how long a clip is when the note does not say
MOST_SECONDS = 30   # the longest a note may ask for


def video_spec(options, video_models, default=None):
    """What to make, from the note's lines, with the model's own settings and its family's filled in."""
    name = (options.get("model") or default or "").strip().lower()
    if not video_models:
        raise MediaError("there are no video models yet: each is a note in the notes' `models/` folder, "
                         "with `Kind: video`.")
    if not name:
        raise MediaError("the note names no video model, and none is marked as the default. Say which on the "
                         f"`Model:` line: {', '.join(sorted(video_models))}; or tick `Default` in the note of "
                         "the one to use when a note names none.")
    if name not in video_models:
        raise MediaError(f"`Model: {name}` is not a video model visor knows: use {', '.join(sorted(video_models))}.")
    model = video_models[name]
    family = VIDEO_FAMILY[model["family"]]
    prompt = (options.get("prompt") or "").strip()
    if not prompt:
        raise MediaError("there is no prompt: write what happens after `Video:` or below the header.")
    width, height = model.get("width", family["width"]), model.get("height", family["height"])
    if options.get("size"):
        m = re.fullmatch(r"\s*(\d{3,4})\s*[x×]\s*(\d{3,4})\s*", options["size"])
        if not m:
            raise MediaError(f"`Size: {options['size']}` is not a size: write it as 832x480.")
        width, height = int(m.group(1)) // 32 * 32, int(m.group(2)) // 32 * 32
        if not (256 <= width <= 1920 and 256 <= height <= 1920):
            raise MediaError("a video's size must be between 256 and 1920 pixels each way.")
    seconds = options.get("seconds")
    try:
        seconds = SECONDS if seconds is None or not str(seconds).strip() else float(str(seconds).strip())
    except ValueError:
        raise MediaError(f"`Seconds: {seconds}` is not a number: write how long the clip is, such as 2 or 3.5.")
    if not 0 < seconds <= MOST_SECONDS:
        raise MediaError(f"`Seconds:` must be above 0 and at most {MOST_SECONDS}.")
    fps = model.get("fps", family["fps"])
    step = family["frames"]
    frames = max(1, round(seconds * fps / step)) * step + 1
    return {
        "name": name, "file": model["file"], "family": model["family"], "kind": model["family"],
        "text_encoder": model.get("text_encoder"),
        "prompt": model.get("prefix", "") + prompt,
        "negative": (options.get("negative") or model.get("negative", "")).strip(),
        "width": width, "height": height, "fps": fps, "frames": frames, "seconds": round((frames - 1) / fps, 2),
        "count": _number(options, "count", 1, 1, 100),
        "seed": _number(options, "seed", int(time.time() * 1000) % 2**32, 0, 2**32 - 1),
        "steps": _number(options, "steps", model.get("steps", family["steps"]), 1, 100),
        "cfg": model.get("cfg", family["cfg"]),
        "sampler": model.get("sampler", family["sampler"]),
        "scheduler": model.get("scheduler", family.get("scheduler", "simple")),
        "shift": model.get("shift", family.get("shift")),
        "sigmas": model.get("sigmas"),
        # (the pose and LoRAs of an image's spec: a video has none)
        "pose": None, "lora": None, "loras": [],
    }


def video_graph(spec, start=None):
    """A video workflow, from ComfyUI's built-in nodes: what happens (the prompt), and the picture it
    starts from, named in the job's input folder, when there is one. The frames are saved as pictures,
    which _frames_to_mp4 makes into the clip."""
    graph = _ltxv_graph(spec, start) if spec["family"] == "ltxv" else _wan_graph(spec, start)
    graph["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["checkpoint", 2]}}
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "frame"}}
    return graph


def _ltxv_graph(spec, start):
    """LTX-Video: the checkpoint holds the model and its decoder, a T5 encoder reads the prompt, and the
    first frame, given, is kept as it is (LTXVImgToVideo at strength 1)."""
    graph = {
        "checkpoint": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": spec["file"]}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": spec["text_encoder"], "type": "ltxv"}},
        "positive": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["prompt"], "clip": ["clip", 0]}},
        "negative": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["negative"], "clip": ["clip", 0]}},
    }
    size = {"width": spec["width"], "height": spec["height"], "length": spec["frames"], "batch_size": 1}
    if start:
        graph["start"] = {"class_type": "LoadImage", "inputs": {"image": start}}
        graph["video"] = {"class_type": "LTXVImgToVideo", "inputs": dict(
            size, positive=["positive", 0], negative=["negative", 0], vae=["checkpoint", 2], image=["start", 0],
            strength=1.0)}
        positive, negative, latent = ["video", 0], ["video", 1], ["video", 2]
    else:
        graph["video"] = {"class_type": "EmptyLTXVLatentVideo", "inputs": size}
        positive, negative, latent = ["positive", 0], ["negative", 0], ["video", 0]
    graph["conditioning"] = {"class_type": "LTXVConditioning", "inputs": {
        "positive": positive, "negative": negative, "frame_rate": float(spec["fps"])}}
    graph["sigmas"] = ({"class_type": "ManualSigmas", "inputs": {"sigmas": spec["sigmas"]}} if spec["sigmas"] else
                       {"class_type": "LTXVScheduler", "inputs": {"steps": spec["steps"], "max_shift": 2.05,
                                                                   "base_shift": 0.95, "stretch": True,
                                                                   "terminal": 0.1, "latent": latent}})
    graph["pick"] = {"class_type": "KSamplerSelect", "inputs": {"sampler_name": spec["sampler"]}}
    graph["sampler"] = {"class_type": "SamplerCustom", "inputs": {
        "model": ["checkpoint", 0], "add_noise": True, "noise_seed": spec["seed"], "cfg": spec["cfg"],
        "positive": ["conditioning", 0], "negative": ["conditioning", 1], "sampler": ["pick", 0],
        "sigmas": ["sigmas", 0], "latent_image": latent}}
    return graph


def _wan_graph(spec, start):
    """Wan, as an all-in-one merge of its VACE model: one checkpoint holds the model, its text encoder and
    its decoder. The first frame, given, is kept through VACE: the picture as a control video one frame
    long, with a mask of 0 (keep) over it; WanVaceToVideo fills the frames after with grey and 1 (make)."""
    graph = {
        "checkpoint": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": spec["file"]}},
        "shift": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["checkpoint", 0], "shift": spec["shift"] or 8.0}},
        "positive": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["prompt"], "clip": ["checkpoint", 1]}},
        "negative": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["negative"], "clip": ["checkpoint", 1]}},
    }
    video = {"positive": ["positive", 0], "negative": ["negative", 0], "vae": ["checkpoint", 2],
             "width": spec["width"], "height": spec["height"], "length": spec["frames"], "batch_size": 1,
             "strength": 1.0 if start else 0.0}
    if start:
        graph["start"] = {"class_type": "LoadImage", "inputs": {"image": start}}
        graph["keep"] = {"class_type": "SolidMask", "inputs": {"value": 0.0, "width": spec["width"],
                                                               "height": spec["height"]}}
        video.update(control_video=["start", 0], control_masks=["keep", 0])
    graph["video"] = {"class_type": "WanVaceToVideo", "inputs": video}
    graph["sampler"] = {"class_type": "KSampler", "inputs": {
        "model": ["shift", 0], "positive": ["video", 0], "negative": ["video", 1], "latent_image": ["video", 2],
        "seed": spec["seed"], "steps": spec["steps"], "cfg": spec["cfg"], "sampler_name": spec["sampler"],
        "scheduler": spec["scheduler"], "denoise": 1.0}}
    return graph


def _video_weights(settings, spec):
    weights = [os.path.join(settings.comfy_models, "checkpoints", spec["file"])]
    if spec.get("text_encoder"):
        weights.append(os.path.join(settings.comfy_models, "text_encoders", spec["text_encoder"]))
    return weights


def last_frame(settings, video, job):
    """The last frame of a video, as a picture in the job's input folder: where a clip that follows it starts."""
    if not os.path.isfile(video):
        raise MediaError(f"the video `{os.path.basename(video)}` was not found.")
    folder = os.path.join(job, "input")
    os.makedirs(folder, exist_ok=True)
    source = os.path.join(folder, "previous" + os.path.splitext(video)[1].lower())
    shutil.copyfile(video, source)
    # Read from a few seconds before the end, each frame written over the one before: the last one stays.
    walled(settings, job, [], ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-sseof", "-3",
                               "-i", os.path.join("input", os.path.basename(source)), "-update", "1",
                               os.path.join("input", "last-frame.png")])
    made = os.path.join(folder, "last-frame.png")
    if not os.path.isfile(made):
        raise MediaError(f"no frame could be read from `{os.path.basename(video)}`.")
    return made


def clip_frames(settings, clip, job):
    """Every frame of a clip, as pictures, in order: those it was made from, while its job's folder has them
    (_frames_to_mp4), else read from the clip into the job folder."""
    folder = os.path.splitext(clip)[0] + "-frames"
    if not os.path.isdir(folder):
        if not os.path.isfile(clip):
            raise MediaError(f"the clip `{os.path.basename(clip)}` was not found.")
        folder, source = os.path.join(job, "clip-frames"), "clip" + os.path.splitext(clip)[1].lower()
        os.makedirs(folder, exist_ok=True)
        shutil.copyfile(clip, os.path.join(job, source))
        walled(settings, job, [], ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", source,
                                   os.path.join("clip-frames", "%05d.png")])
    frames = sorted(os.path.join(folder, name) for name in os.listdir(folder))
    if not frames:
        raise MediaError(f"no frame could be read from `{os.path.basename(clip)}`.")
    return frames


def _frames_to_mp4(settings, job, frames, fps, name):
    """A clip from the frames ComfyUI saved, in order: an MP4 any player shows, in the job folder."""
    folder = os.path.join(job, name + "-frames")
    os.makedirs(folder, exist_ok=True)
    for i, frame in enumerate(frames, 1):
        shutil.copyfile(frame, os.path.join(folder, f"{i:05d}.png"))
    out = name + ".mp4"
    walled(settings, job, [], ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-framerate", str(fps),
                               "-i", os.path.join(os.path.basename(folder), "%05d.png"), "-c:v", "libx264",
                               "-pix_fmt", "yuv420p", "-crf", "19", "-movflags", "+faststart", out])
    return os.path.join(job, out)


def video(settings, options, job, start=None, on_video=None, on_unfinished=None, on_progress=None, on_ready=None):
    """Make clips: Count: of them, from Seed: upwards, each from what happens (the prompt) and, when
    start names a picture or a video, starting from it: a picture as the first frame, a video's last
    frame as the first, so that one clip follows another. Returns {"files", "spec", "seeds", "start"}.
    on_video(path, seed, n) is called as each clip is done; a clip cut off part way gives ComfyUI's last
    preview of it to on_unfinished(path, seed, n, step, steps), as generate does, before the error;
    on_ready and on_progress as generate's. "frames": each clip's frames, as ComfyUI saved them, in order."""
    spec = video_spec(options, settings.video_models, settings.default_video)
    picture = None
    if start:
        if start.lower().endswith(VIDEO):
            picture = last_frame(settings, start, job)
        elif os.path.isfile(start):
            os.makedirs(os.path.join(job, "input"), exist_ok=True)
            picture = os.path.join(job, "input", "start" + os.path.splitext(start)[1].lower())
            shutil.copyfile(start, picture)
        else:
            raise MediaError(f"the picture `{os.path.basename(start)}` was not found.")
    files, seeds, saved = [], [], []
    with comfy_server(settings, job, dict(spec, weights=_video_weights(settings, spec))) as comfy:
        if on_ready:
            on_ready(comfy.started_in)
        for i in range(spec["count"]):
            if i and stopped(job):
                break
            this = dict(spec, seed=(spec["seed"] + i) % 2**32)
            try:
                frames = comfy.run(video_graph(this, picture and os.path.basename(picture)), _numbered(on_progress, i + 1))
            except MediaError:
                cut = comfy.unfinished(f"unfinished-{i + 1}")
                if cut and on_unfinished:
                    on_unfinished(cut[0], this["seed"], i + 1, *(cut[1] or (None, None)))
                raise
            made = _frames_to_mp4(settings, job, frames, spec["fps"], f"clip-{i + 1}")
            files.append(made)
            saved.append(list(frames))
            seeds.append(this["seed"])
            if on_video:
                on_video(made, this["seed"], i + 1)
    return {"files": files, "spec": spec, "seeds": seeds, "start": start, "frames": saved}


def _files_under(folder):
    for top, _, names in os.walk(folder):
        for name in names:
            yield os.path.join(top, name)


# ── Editing a picture by instruction ──────────────────────────────────────────
#
# An edit model (models.py, kind edit) takes a picture and an instruction, and up to two
# more pictures to go by: "make the person in picture 1 look like the person in picture 2".
# Qwen-Image-Edit (2509 and later), from ComfyUI's built-in nodes: its text encoder sees
# each picture, and the first is also where the drawing starts.

# An edit's `Size:`: how many megapixels the picture it makes has, and every picture it goes by is read at. The
# work grows with them all, so half is about twice as quick, and a quarter about four times.
EDIT_SIZES = {"full": 1.0, "half": 0.5, "quarter": 0.25}


def edit_scale(value):
    """The megapixels of an edit's `Size:` (EDIT_SIZES): full when the note leaves it empty."""
    size = (value or "full").strip().lower()
    if size not in EDIT_SIZES:
        raise MediaError(f"`Size: {value}` is not one visor knows for an edit: use {', '.join(EDIT_SIZES)}.")
    return EDIT_SIZES[size]


def redraw(value):
    """An edit's `Redraw:` as ComfyUI's denoise, from 0.01 to 1: how much of picture 1 is drawn again. 100% (the
    default) draws it all from the start; less starts from picture 1 itself, so its layout, poses and shapes
    stay and only its detail is drawn again. A whole number from 1 to 100, with or without its %."""
    text = (value or "100").strip()
    number = text[:-1].strip() if text.endswith("%") else text
    if not number.isdigit() or not 1 <= int(number) <= 100:
        raise MediaError(f"`Redraw: {value}` must be a whole number from 1 to 100, with or without its %: 100% "
                         "draws the picture again from the start, 50% keeps its layout and draws its details again.")
    return int(number) / 100


def edit_spec(options, edit_models, default=None):
    """What an edit is, from the note's lines and the model's own settings."""
    name = (options.get("model") or default or "").strip().lower()
    if not edit_models:
        raise MediaError("there are no edit models yet: each is a note in the notes' `models/` folder, with "
                         "`Kind: edit`.")
    if not name:
        raise MediaError("the note names no edit model, and none is marked as the default. Say which on the "
                         f"`Model:` line: {', '.join(sorted(edit_models))}; or tick `Default` in the note of the "
                         "one to use when a note names none.")
    if name not in edit_models:
        raise MediaError(f"`Model: {name}` is not an edit model visor knows: use {', '.join(sorted(edit_models))}.")
    model = edit_models[name]
    prompt = (options.get("prompt") or "").strip()
    if not prompt:
        raise MediaError("there is no instruction: say what to change after `Edit:`, such as "
                         "`Edit: take the hat off`.")
    quality = (options.get("quality") or "fast").strip().lower()
    if quality not in ("fast", "full"):
        raise MediaError(f"`Quality: {quality}` is not one visor knows: use fast or full.")
    fast = quality == "fast" and bool(model.get("fast_lora"))
    return {"name": name, "file": model["file"], "kind": model["kind"], "one_file": model["one_file"],
            "text_encoder": model["text_encoder"],
            "vae": model["vae"], "lora": model.get("fast_lora") if fast else None, "fast": fast,
            "steps": model.get("fast_steps", 4) if fast else model.get("steps", 20),
            "cfg": 1.0 if fast else model.get("cfg", 2.5), "shift": model.get("shift", 3.0),
            "sampler": model.get("sampler", "euler"), "scheduler": model.get("scheduler", "simple"),
            "denoise": redraw(options.get("redraw")), "megapixels": edit_scale(options.get("size")),
            "prompt": prompt, "negative": (options.get("negative") or "").strip(), "count": _number(options, "count", 1, 1, 100),
            "seed": _number(options, "seed", int(time.time() * 1000) % 2**32, 0, 2**32 - 1)}


def pix2pix_graph(spec, pictures):
    """InstructPix2Pix's workflow: one SD 1.5 checkpoint, the picture and the instruction, from
    built-in nodes. It edits the first picture and goes by no others."""
    return {
        "checkpoint": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": spec["file"]}},
        "positive": {"class_type": "CLIPTextEncode", "inputs": {"text": spec["prompt"], "clip": ["checkpoint", 1]}},
        "negative": {"class_type": "CLIPTextEncode", "inputs": {"text": spec.get("negative", ""), "clip": ["checkpoint", 1]}},
        "picture1": {"class_type": "LoadImage", "inputs": {"image": pictures[0]}},
        "scaled1": {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": ["picture1", 0], "upscale_method": "lanczos", "megapixels": 0.4, "resolution_steps": 8}},
        "edit": {"class_type": "InstructPixToPixConditioning", "inputs": {
            "positive": ["positive", 0], "negative": ["negative", 0], "vae": ["checkpoint", 2], "pixels": ["scaled1", 0]}},
        "sampler": {"class_type": "KSampler", "inputs": {
            "model": ["checkpoint", 0], "positive": ["edit", 0], "negative": ["edit", 1], "latent_image": ["edit", 2],
            "seed": spec["seed"], "steps": spec["steps"], "cfg": spec["cfg"], "sampler_name": spec["sampler"],
            "scheduler": spec["scheduler"], "denoise": 1.0}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": ["checkpoint", 2]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "edited"}},
    }


def edit_graph(spec, pictures):
    """The workflow for one edit: pictures are file names in the job's input folder, the first
    the one edited. Built-in nodes only."""
    if spec["kind"] in models.ONE_PICTURE_EDITS:
        return pix2pix_graph(spec, pictures)
    if spec["one_file"]:  # an all-in-one merge: the diffusion model, text encoder and decoder in one checkpoint
        graph = {"checkpoint": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": spec["file"]}}}
        model, clip, vae = ["checkpoint", 0], ["checkpoint", 1], ["checkpoint", 2]
    else:
        graph = {
            "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": spec["file"],
                                                            "weight_dtype": "default"}},
            "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": spec["text_encoder"], "type": "qwen_image"}},
            "vae": {"class_type": "VAELoader", "inputs": {"vae_name": spec["vae"]}},
        }
        model, clip, vae = ["unet", 0], ["clip", 0], ["vae", 0]
    if spec["lora"]:
        graph["lora"] = {"class_type": "LoraLoaderModelOnly",
                         "inputs": {"model": model, "lora_name": spec["lora"], "strength_model": 1.0}}
        model = ["lora", 0]
    graph["shift"] = {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": model, "shift": spec["shift"]}}
    images = {}
    # Every picture at the edit's size (`Size:`, EDIT_SIZES), the first also the canvas the picture is made on.
    for i, picture in enumerate(pictures[:3], start=1):
        graph[f"picture{i}"] = {"class_type": "LoadImage", "inputs": {"image": picture}}
        graph[f"scaled{i}"] = {"class_type": "ImageScaleToTotalPixels", "inputs": {
            "image": [f"picture{i}", 0], "upscale_method": "lanczos", "megapixels": spec.get("megapixels", 1.0),
            "resolution_steps": 8}}
        images[f"image{i}"] = [f"scaled{i}", 0]
    canvas = "scaled1"
    graph["positive"] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": dict(
        {"clip": clip, "prompt": spec["prompt"], "vae": vae}, **images)}
    graph["negative"] = {"class_type": "TextEncodeQwenImageEditPlus", "inputs": dict(
        {"clip": clip, "prompt": spec.get("negative", ""), "vae": vae}, **images)}
    graph["latent"] = {"class_type": "VAEEncode", "inputs": {"pixels": [canvas, 0], "vae": vae}}
    graph["sampler"] = {"class_type": "KSampler", "inputs": {
        "model": ["shift", 0], "positive": ["positive", 0], "negative": ["negative", 0], "latent_image": ["latent", 0],
        "seed": spec["seed"], "steps": spec["steps"], "cfg": spec["cfg"], "sampler_name": spec["sampler"],
        "scheduler": spec["scheduler"], "denoise": spec.get("denoise", 1.0)}}
    graph["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["sampler", 0], "vae": vae}}
    graph["save"] = {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": "edited"}}
    return graph


def _edit_weights(settings, spec):
    if spec["one_file"]:
        weights = [os.path.join(settings.comfy_models, "checkpoints", spec["file"])]
    else:
        weights = [os.path.join(settings.comfy_models, "diffusion_models", spec["file"]),
                   os.path.join(settings.comfy_models, "text_encoders", spec["text_encoder"]),
                   os.path.join(settings.comfy_models, "vae", spec["vae"])]
    if spec["lora"]:
        weights.append(os.path.join(settings.comfy_models, "loras", spec["lora"]))
    return weights


def edit(settings, options, pictures, job, on_image=None, each=None, plan=None, on_ready=None):
    """Edit pictures[0] by the note's instruction, going by up to two more pictures. Count:
    of them, from Seed: up. With each, a list of pictures, each of them edited in turn in place
    of pictures[0], by the same instruction and going by the same others (characters edited into
    what a note drew). With plan instead, a character set: plan(n) is asked before each picture
    what the nth is, (prompt, its pictures) in place of the note's and pictures, or None when
    there are no more; so what the owner changes in the note while it runs counts from the next
    picture on. options' `size` and `redraw` (edit_scale, redraw) set how big the pictures are and how
    much of picture 1 is drawn again. All on one start of ComfyUI, which loads the edit model once. on_image(path, seed, n) as each is done;
    on_ready(seconds) once ComfyUI is up.
    Returns {"files", "spec", "seeds"}."""
    first = plan(1) if plan else None
    if plan and first is None:
        raise MediaError("there is nothing to make.")
    spec = edit_spec(dict(options, prompt=first[0]) if first else options, settings.edit_models, settings.default_edit)
    pictures = first[1] if first else pictures
    if not pictures:
        raise MediaError("there is no picture to edit: embed it in the note, `![[picture.png]]`, with the file "
                         "somewhere in `tasks/`.")
    os.makedirs(os.path.join(job, "input"), exist_ok=True)
    names = []
    for i, picture in enumerate([] if plan else pictures[:3], start=1):
        names.append(f"picture{i}{os.path.splitext(picture)[1].lower()}")
        shutil.copyfile(picture, os.path.join(job, "input", names[-1]))
    if plan:
        # Each picture copied in once, under a name of its own, however many go by it.
        copied = {}
        def planned():
            n, this = 1, first
            while this is not None:
                prompt, these = this
                for picture in these:
                    if picture not in copied:
                        copied[picture] = f"source{len(copied) + 1}{os.path.splitext(picture)[1].lower()}"
                        shutil.copyfile(picture, os.path.join(job, "input", copied[picture]))
                yield prompt, spec["seed"] + n - 1, [copied[p] for p in these[:3]]
                if stopped(job):
                    return  # not asked for the next when stopped
                n += 1
                this = plan(n)
        jobs = planned()
    elif each:
        # Each picture in turn as picture 1, the others as they are.
        firsts = []
        for k, picture in enumerate(each, start=1):
            firsts.append(f"each{k}{os.path.splitext(picture)[1].lower()}")
            shutil.copyfile(picture, os.path.join(job, "input", firsts[-1]))
        jobs = [(spec["prompt"], spec["seed"], [first] + names[1:]) for first in firsts]
    else:
        jobs = [(spec["prompt"], spec["seed"] + i, names) for i in range(spec["count"])]
    files, seeds = [], []
    with comfy_server(settings, job, dict(spec, weights=_edit_weights(settings, spec))) as comfy:
        if on_ready:
            on_ready(comfy.started_in)
        for n, (prompt, seed, these) in enumerate(jobs, start=1):
            if n > 1 and stopped(job):
                break
            (made,) = comfy.run(edit_graph(dict(spec, prompt=prompt, seed=seed % 2**32), these))
            files.append(made)
            seeds.append(seed % 2**32)
            if on_image:
                on_image(made, seed % 2**32, n)
    return {"files": files, "spec": spec, "seeds": seeds}


# ── Training a LoRA ───────────────────────────────────────────────────────────
#
# ComfyUI's own trainer (built-in, and marked experimental by its makers): pictures with a
# caption each, cropped to one size, made into a dataset and trained on an image model.
# On a CPU this is the slowest thing visor does, hours at the least: a daily note's work.
# ComfyUI refuses a workflow that leaves out an input its node requires, even one with a
# default, and passes over one it does not know: so every input is given.

def train_graph(spec):
    """The training workflow: the dataset folder is `dataset` in the job's input folder."""
    return {
        "checkpoint": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": spec["file"]}},
        "dataset": {"class_type": "LoadImageTextDataSetFromFolder", "inputs": {"folder": "dataset"}},
        "shorter": {"class_type": "ResizeImagesByShorterEdge", "inputs": {"images": ["dataset", 0],
                                                                         "shorter_edge": spec["size"]}},
        "cropped": {"class_type": "CenterCropImages", "inputs": {"images": ["shorter", 0], "width": spec["size"],
                                                                 "height": spec["size"]}},
        "made": {"class_type": "MakeTrainingDataset", "inputs": {"images": ["cropped", 0], "vae": ["checkpoint", 2],
                                                                 "clip": ["checkpoint", 1], "texts": ["dataset", 1]}},
        "train": {"class_type": "TrainLoraNode", "inputs": {
            "model": ["checkpoint", 0], "latents": ["made", 0], "positive": ["made", 1], "batch_size": 1,
            "grad_accumulation_steps": 1, "steps": spec["steps"], "learning_rate": spec["learning_rate"],
            "rank": spec["rank"], "optimizer": "AdamW", "loss_function": "MSE", "seed": spec["seed"],
            "training_dtype": "fp32", "lora_dtype": "fp32", "quantized_backward": False, "algorithm": "LoRA",
            "gradient_checkpointing": True, "checkpoint_depth": 1, "offloading": False,
            "existing_lora": "[None]", "bucket_mode": False, "bypass_mode": False}},
        "save": {"class_type": "SaveLoRA", "inputs": {"lora": ["train", 0], "prefix": f"loras/{spec['out']}",
                                                      "steps": ["train", 2]}},
    }


def train(settings, spec, pictures, captions, job):
    """Train a LoRA on an image model from pictures and their captions. spec: {"file" (the
    image model's), "kind", "size", "steps", "rank", "learning_rate", "seed", "out"}.
    Returns the path of the LoRA it saved."""
    if spec["kind"] not in ("sd15", "sdxl"):
        raise MediaError(f"a LoRA can be trained on an SD 1.5 or SDXL model, and `{spec['name']}` is {spec['kind']}.")
    if len(pictures) < 4:
        raise MediaError(f"training needs at least 4 pictures in `looks/`, and there are {len(pictures)}.")
    folder = os.path.join(job, "input", "dataset")
    os.makedirs(folder, exist_ok=True)
    for i, (picture, caption) in enumerate(zip(pictures, captions), start=1):
        name = f"{i:03d}{os.path.splitext(picture)[1].lower()}"
        shutil.copyfile(picture, os.path.join(folder, name))
        with open(os.path.join(folder, os.path.splitext(name)[0] + ".txt"), "w", encoding="utf-8") as f:
            f.write(caption)
    weights = [os.path.join(settings.comfy_models, "checkpoints", spec["file"])]
    with comfy_server(settings, job, dict(spec, name=spec["name"], weights=weights, keep_sizes=False)) as comfy:
        made = comfy.run(train_graph(spec), saved="LoRA")
    loras = [path for path in made if path.endswith(".safetensors")]
    if not loras:
        raise MediaError("the training finished but saved no LoRA file.")
    return loras[-1]


def _tail(job):
    try:
        with open(os.path.join(job, "comfy.log"), encoding="utf-8", errors="replace") as f:
            return f.read()[-1500:].strip()
    except FileNotFoundError:
        return "(no log)"
