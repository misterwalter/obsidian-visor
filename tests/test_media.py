#!/usr/bin/env python3
"""Tests for media.py. The tools are stand-ins (no models needed); the wall,
ffmpeg and socat are the real ones, so these also show each tool runs walled in.

    python3 tests/test_media.py
"""

import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import unittest
import wave
import zlib
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
import media  # noqa: E402
import models_for_testing  # noqa: E402

FAKE_WHISPER = textwrap.dedent('''\
    #!/usr/bin/python3
    # Stands in for whisper-cli: writes <-of>.txt, saying what it was given.
    import os, sys
    a = sys.argv
    out = a[a.index("-of") + 1] + ".txt"
    reached = []
    for path in ("@HOME@", "@HOME@/.ssh"):
        if os.path.exists(path):
            reached.append(path)
    open(out, "w").write(f"hello from the stand-in, language {a[a.index('-l') + 1]}, "
                         f"prompt given: {'--prompt' in a}, outside paths seen: {reached}\\n")
    ''')

FAKE_KOKORO = textwrap.dedent('''\
    #!/usr/bin/python3
    # Stands in for Kokoro's Python: reads the text, writes a second of silence per line.
    import sys, wave
    _, script, text_file, out, model, voices, voice, speed, lang = sys.argv
    lines = [l for l in open(text_file).read().splitlines() if l.strip()]
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(b"\\0\\0" * 24000 * len(lines))
    open("said.txt", "w").write(f"{voice} {speed} {lang}\\n" + open(text_file).read())
    ''')

# A stand-in for ComfyUI's API: checks the workflow uses only nodes it allows, and
# saves one small PNG per image asked for.
FAKE_POSE = textwrap.dedent('''\
    #!/usr/bin/python3
    # Stands in for the pose tool's Python: writes a black "skeleton" and reports one person.
    import sys
    _, script, photo, out, det, pose, parts = sys.argv[:7]
    open(out, "wb").write(b"skeleton")
    print(f"person 1: 18 of 18 body points found, 18 of them clearly ({parts})")
    ''')

FAKE_COMFY = textwrap.dedent('''\
    import http.server, json, os, struct, sys, time, zlib
    args = sys.argv
    assert args[args.index("--preview-method") + 1] == "auto", "previews on, for a picture cut off part way"
    port = int(args[args.index("--port") + 1]); out = args[args.index("--output-directory") + 1]
    assert "--disable-all-custom-nodes" in args and "--disable-api-nodes" in args, "add-ons must be off"
    assert "--enable-manager" not in args, "the add-on installer must stay off"
    open(os.path.join(out, "..", "comfy-args.json"), "w").write(json.dumps(args))
    BUILT_IN = {"CheckpointLoaderSimple", "LoraLoader", "CLIPSetLastLayer", "ModelSamplingDiscrete",
                "CLIPTextEncode", "EmptyLatentImage", "KSampler", "VAEDecode", "SaveImage",
                "UNETLoader", "EmptyFlux2LatentImage", "ModelSamplingAuraFlow", "CLIPLoader", "T5TokenizerOptions", "VAELoader",
                "CFGGuider", "KSamplerSelect", "BetaSamplingScheduler", "RandomNoise",
                "EmptySD3LatentImage", "SamplerCustomAdvanced",
                "LoadImage", "ImageScale", "ControlNetLoader", "ControlNetApplyAdvanced",
                "ImageScaleBy", "VAEEncode", "SolidMask", "MaskComposite", "GrowMask", "SetLatentNoiseMask",
                "LoraLoaderModelOnly", "ImageScaleToTotalPixels", "TextEncodeQwenImageEditPlus",
                "LoadImageTextDataSetFromFolder", "ResizeImagesByShorterEdge", "CenterCropImages",
                "MakeTrainingDataset", "TrainLoraNode", "SaveLoRA", "InstructPixToPixConditioning",
                "EmptyLTXVLatentVideo", "LTXVImgToVideo", "LTXVConditioning", "LTXVScheduler", "ManualSigmas",
                "SamplerCustom", "ModelSamplingSD3", "WanVaceToVideo",
                "UpscaleModelLoader", "ImageUpscaleWithModel",
                "SaveLatent", "LoadLatent", "LatentCrop", "LatentCompositeMasked", "LatentUpscaleBy"}
    # As ComfyUI does, a workflow that leaves out an input a node requires is refused, defaults or no.
    REQUIRED = {
        "SaveLatent": ["samples", "filename_prefix"],
        "ImageScaleToTotalPixels": ["image", "upscale_method", "megapixels", "resolution_steps"],
        "TextEncodeQwenImageEditPlus": ["clip", "prompt"],
        "UNETLoader": ["unet_name", "weight_dtype"], "CLIPLoader": ["clip_name", "type"],
        "LoraLoaderModelOnly": ["model", "lora_name", "strength_model"],
        "ModelSamplingAuraFlow": ["model", "shift"],
        "TrainLoraNode": ["model", "latents", "positive", "batch_size", "grad_accumulation_steps", "steps",
                          "learning_rate", "rank", "optimizer", "loss_function", "seed", "training_dtype",
                          "lora_dtype", "quantized_backward", "algorithm", "gradient_checkpointing",
                          "checkpoint_depth", "offloading", "existing_lora", "bucket_mode", "bypass_mode"],
        "MakeTrainingDataset": ["images", "vae", "clip"], "SaveLoRA": ["lora", "prefix"],
        "LoadImageTextDataSetFromFolder": ["folder"], "CenterCropImages": ["images", "width", "height"],
        "ResizeImagesByShorterEdge": ["images", "shorter_edge"],
        "InstructPixToPixConditioning": ["positive", "negative", "vae", "pixels"],
        "EmptyLTXVLatentVideo": ["width", "height", "length", "batch_size"],
        "LTXVImgToVideo": ["positive", "negative", "vae", "image", "width", "height", "length", "batch_size", "strength"],
        "LTXVConditioning": ["positive", "negative", "frame_rate"], "ManualSigmas": ["sigmas"],
        "LTXVScheduler": ["steps", "max_shift", "base_shift", "stretch", "terminal"],
        "SamplerCustom": ["model", "add_noise", "noise_seed", "cfg", "positive", "negative", "sampler", "sigmas",
                          "latent_image"],
        "ModelSamplingSD3": ["model", "shift"],
        "WanVaceToVideo": ["positive", "negative", "vae", "width", "height", "length", "batch_size", "strength"]}
    inputs_dir = args[args.index("--input-directory") + 1]
    def png(side=1, height=None):
        raw = (b"\\x00" + b"\\xff\\x00\\x00" * side) * (height or side)
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        return b"\\x89PNG\\r\\n\\x1a\\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, height or side, 8, 2, 0, 0, 0)) + \\
               chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    history = {}
    listening = []  # the websockets visor listens on
    def frame(opcode, data):
        size = bytes([len(data)]) if len(data) < 126 else bytes([126]) + struct.pack(">H", len(data))
        return bytes([0x80 | opcode]) + size + data
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def reply(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status); self.send_header("Content-Length", str(len(data))); self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            if self.path == "/system_stats": return self.reply(200, {"system": {}})
            if self.path.startswith("/ws?clientId=visor"):
                self.send_response(101); self.send_header("Upgrade", "websocket")
                self.send_header("Connection", "Upgrade"); self.end_headers(); self.wfile.flush()
                listening.append(self.wfile)
                while True: time.sleep(1)
            pid = self.path.rsplit("/", 1)[-1]
            return self.reply(200, {pid: history[pid]} if history.get(pid) else {})
        def do_POST(self):
            graph = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["prompt"]
            odd = {n["class_type"] for n in graph.values()} - BUILT_IN
            if odd: return self.reply(400, {"error": f"not built in: {sorted(odd)}"})
            missing = [f"{n['class_type']}.{k}" for n in graph.values() for k in REQUIRED.get(n["class_type"], [])
                       if k not in n["inputs"]]
            if missing: return self.reply(400, {"error": f"required input missing: {missing}"})
            open(os.path.join(out, "..", "graph.json"), "w").write(json.dumps(graph))
            with open(os.path.join(out, "..", "graphs.jsonl"), "a") as f:
                f.write(json.dumps(graph) + "\\n")
            pid = f"p{len(history) + 1}"
            texts = " ".join(str(n["inputs"].get("text", "")) for n in graph.values())
            seed = next((n["inputs"].get("seed", n["inputs"].get("noise_seed")) for n in graph.values()
                         if n["class_type"] in ("KSampler", "RandomNoise")), 0)
            if "STALL" in texts and seed % 2 == 0:
                # A picture that never finishes: how far it got, and a preview of it, are all that come.
                for w in listening:
                    w.write(frame(1, json.dumps({"type": "progress", "data": {"value": 3, "max": 8}}).encode()))
                    w.write(frame(2, struct.pack(">II", 1, 2) + png())); w.flush()
                history[pid] = None
                return self.reply(200, {"prompt_id": pid})
            lora = next((n for n in graph.values() if n["class_type"] == "SaveLoRA"), None)
            if lora:
                # Training: the dataset is read from the input folder, and a LoRA file is what it saves.
                folder = next(n["inputs"]["folder"] for n in graph.values()
                              if n["class_type"] == "LoadImageTextDataSetFromFolder")
                names = os.listdir(os.path.join(inputs_dir, folder))
                assert len([n for n in names if n.endswith(".txt")]) * 2 == len(names), "a caption per picture"
                os.makedirs(os.path.join(out, "loras"), exist_ok=True)
                prefix = os.path.basename(lora["inputs"]["prefix"])
                open(os.path.join(out, "loras", f"{prefix}_00001_.safetensors"), "wb").write(b"lora")
                history[pid] = {"status": {"status_str": "success", "completed": True}, "outputs": {}}
                return self.reply(200, {"prompt_id": pid})
            count = next((n["inputs"]["batch_size"] for n in graph.values()
                          if n["class_type"] in ("EmptyLatentImage", "EmptySD3LatentImage")), 1)
            # A video's frames, each a picture big enough for ffmpeg to make a clip of.
            frames = next((n["inputs"]["length"] for n in graph.values()
                           if n["class_type"] in ("EmptyLTXVLatentVideo", "LTXVImgToVideo", "WanVaceToVideo")), None)
            count = frames or count
            prefix = next(n["inputs"]["filename_prefix"] for n in graph.values() if n["class_type"] == "SaveImage")
            images = []
            # An enlarged picture comes out at the size it is brought to, or so many times the size of the one loaded.
            shape = (16 if frames else 1,)
            if "image" in graph and ("sized" in graph or "bigger" in graph or "enlarged" in graph):
                with open(os.path.join(inputs_dir, graph["image"]["inputs"]["image"]), "rb") as f:
                    shape = struct.unpack(">II", f.read(24)[16:24])
                by = graph["bigger"]["inputs"]["scale_by"] if "bigger" in graph else 4
                shape = tuple(int(side * by) for side in shape)
                if "sized" in graph:
                    shape = (graph["sized"]["inputs"]["width"], graph["sized"]["inputs"]["height"])
            elif "hands" in prefix and "image" in graph:
                with open(os.path.join(inputs_dir, graph["image"]["inputs"]["image"]), "rb") as f:
                    shape = struct.unpack(">II", f.read(24)[16:24])
            for i in range(count):
                name = f"{prefix}_{len(history) + 1:03d}_{i + 1:05d}_.png"
                open(os.path.join(out, name), "wb").write(png(*shape))
                images.append({"filename": name, "subfolder": "", "type": "output"})
            for node in graph.values():
                if node["class_type"] == "SaveLatent":
                    # What SaveLatent writes: a file in out/, under the prefix's folder.
                    prefix = node["inputs"]["filename_prefix"]
                    os.makedirs(os.path.join(out, os.path.dirname(prefix)), exist_ok=True)
                    open(os.path.join(out, f"{prefix}_{len(history) + 1:05d}_.latent"), "wb").write(
                        f"latent of seed {seed}".encode())
            history[pid] = {"status": {"status_str": "success", "completed": True},
                            "outputs": {"save": {"images": images}}}
            return self.reply(200, {"prompt_id": pid})
    http.server.ThreadingHTTPServer.daemon_threads = True
    http.server.ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
    ''')


class MediaTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        tools = os.path.join(root, "tools")
        # The stand-in looks for this account's real home, which the wall must hide.
        self.write(os.path.join(tools, "whisper.cpp", "build", "bin", "whisper-cli"),
                   FAKE_WHISPER.replace("@HOME@", os.path.realpath(os.path.expanduser("~"))), 0o755)
        self.write(os.path.join(tools, "models", "ggml-large-v3-turbo.bin"), "weights")
        self.write(os.path.join(tools, "kokoro-venv", "bin", "python"), FAKE_KOKORO, 0o755)
        self.write(os.path.join(tools, "models", "kokoro-v1.0.onnx"), "weights")
        self.write(os.path.join(tools, "models", "voices-v1.0.bin"), "voices")
        self.write(os.path.join(tools, "ComfyUI", "main.py"), FAKE_COMFY)
        self.write(os.path.join(tools, "pose-venv", "bin", "python"), FAKE_POSE, 0o755)
        self.write(os.path.join(tools, "models", "pose", "yolox_m_humanart.onnx"), "weights")
        self.write(os.path.join(tools, "models", "pose", "rtmw-x-l_384x288.onnx"), "weights")
        for name in ("photoXL_v9.safetensors", "animeXL_v6.safetensors",
                     "animeVpred_v10.safetensors"):
            self.write(os.path.join(tools, "models", "comfy", "checkpoints", name), "weights")
        self.write(os.path.join(tools, "models", "comfy", "loras", media.DMD2), "weights")
        self.settings = media.Settings({"tools": tools, "comfy_python": "/usr/bin/python3"}, root)
        self.settings.image_models, self.settings.default_image = models_for_testing.image_specs()
        self.job = os.path.join(root, "job")
        os.makedirs(self.job)

    def tearDown(self):
        self.tmp.cleanup()

    def spec(self, options):
        return media.image_spec(options, self.settings.image_models, self.settings.default_image)

    def write(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def wav(self, seconds):
        path = os.path.join(self.tmp.name, "voice note.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100)
            w.writeframes(b"\0\0\0\0" * 44100 * seconds)
        return path

    def test_a_picture_takes_as_long_as_it_takes_and_a_comfyui_too_busy_to_answer_is_asked_again(self):
        clock, looks = [0], []
        comfy = media.comfy_server(self.settings, self.job, {})
        comfy.sock, comfy.server = "a socket", mock.Mock(poll=lambda: None)
        self.write(os.path.join(self.job, "out", "fox.png"), "a fox")
        def answer(sock, method, path, body=None):
            if method == "POST":
                return 200, {"prompt_id": "1"}
            looks.append(clock[0])
            if len(looks) == 2:
                raise TimeoutError("timed out")
            return 200, ({"1": {"outputs": {"save": {"images": [{"type": "output", "filename": "fox.png"}]}}}}
                         if clock[0] > 48 * 3600 else {})
        with mock.patch.object(media, "_comfy", answer), \
             mock.patch.object(media, "time", mock.Mock(time=lambda: clock[0],
                                                        sleep=lambda _: clock.__setitem__(0, clock[0] + 3600))):
            self.assertEqual(comfy.run({}), [os.path.join(self.job, "out", "fox.png")], "after two days")
        with mock.patch.object(media, "_comfy", side_effect=TimeoutError("timed out")):
            with self.assertRaisesRegex(media.MediaError, "lost touch with ComfyUI"):
                comfy.run({})  # a workflow that may not have been taken is not sent twice

    # Transcription

    def test_transcription_runs_walled_in_and_returns_the_text(self):
        result = media.transcribe(self.settings, self.wav(3), self.job, "en")
        self.assertIn("hello from the stand-in, language en", result["text"])
        self.assertIn("prompt given: True", result["text"])
        self.assertIn("outside paths seen: []", result["text"], "the wall hides the account's files")
        self.assertAlmostEqual(result["seconds"], 3, delta=0.1)
        with wave.open(os.path.join(self.job, "audio.wav")) as w:
            self.assertEqual((w.getframerate(), w.getnchannels()), (16000, 1), "converted for whisper")

    def test_a_tool_not_yet_installed_says_so(self):
        os.remove(self.settings.whisper_model)
        with self.assertRaises(media.MediaError) as caught:
            media.transcribe(self.settings, self.wav(1), self.job)
        self.assertIn("not installed on this server yet", str(caught.exception))

    # Speech

    def test_speech_reads_the_text_and_makes_an_mp3(self):
        result = media.speak(self.settings, "First line.\n\nSecond line.", self.job, "bf_emma", "0.9", "en-gb")
        (mp3,) = result["files"]
        self.assertTrue(mp3.endswith(".mp3") and os.path.getsize(mp3) > 0)
        self.assertAlmostEqual(result["seconds"], 2, delta=0.1)
        said = open(os.path.join(self.job, "said.txt")).read()
        self.assertTrue(said.startswith("bf_emma 0.9 en-gb"))

    def test_markdown_is_read_as_prose(self):
        text = media.speech_text(textwrap.dedent('''\
            ---
            tags: draft
            ---
            # Chapter 2

            The **boat** comes in, says [[Ines|she]], and [a link](http://x) too.
            > [!note] An editing note
            ![[map.png]]
            ```
            code
            ```
            - a list item
            '''))
        self.assertEqual(text, "Chapter 2\n\nThe boat comes in, says she, and a link too.\n\na list item")

    def test_nothing_to_read_and_a_bad_speed_are_explained(self):
        with self.assertRaises(media.MediaError):
            media.speak(self.settings, "  ", self.job)
        with self.assertRaises(media.MediaError) as caught:
            media.speak(self.settings, "Hello.", self.job, speed="fast")
        self.assertIn("not a number", str(caught.exception))

    # Voices: names, patterns, lists and blends

    VOICES = ["af_bella", "af_heart", "am_adam", "am_david", "bf_emma", "bm_george", "jf_alpha"]

    def test_a_voice_line_names_voices_and_patterns_each_once_in_order(self):
        named = media.voices_named("bf_emma, af*, *m_*, AF_HEART", self.VOICES)
        self.assertEqual([label for label, _ in named],
                         ["bf_emma", "af_bella", "af_heart", "am_adam", "am_david", "bm_george"])
        self.assertEqual(media.voices_named("yes", self.VOICES), [("af_heart", "af_heart")])
        self.assertEqual(len(media.voices_named("*", self.VOICES)), 7)

    def test_a_blend_is_its_voices_each_a_share_of_the_whole(self):
        self.assertEqual(media.voices_named("(25 af_heart 75 am_david)", self.VOICES),
                         [("(25 af_heart 75 am_david)", "af_heart=0.2500+am_david=0.7500")])
        (label, _), = media.voices_named("(1 bf_emma 1 af_bella 2 am_adam)", self.VOICES)
        self.assertEqual(label, "(25 bf_emma 25 af_bella 50 am_adam)", "any number of voices, shares of any size")
        (label, _), = media.voices_named("(af_heart am_david)", self.VOICES)
        self.assertEqual(label, "(50 af_heart 50 am_david)", "no shares: an even mix")
        self.assertEqual(media.voices_named("(100 bf_emma)", self.VOICES), [("bf_emma", "bf_emma")],
                         "a blend of one voice is that voice")
        named = media.voices_named("af_heart, (25 af_heart 75 am_david), bm_*", self.VOICES)
        self.assertEqual([label for label, _ in named], ["af_heart", "(25 af_heart 75 am_david)", "bm_george"])

    def test_a_voice_line_that_cannot_be_read_says_why(self):
        for line, said in (("af_hart", "`af_hart` is not a voice on this server"),
                           ("x*", "`x*` matches none of the voices"),
                           ("(25 af_heart am_david)", "give every voice its share, or none of them"),
                           ("(af_heart 25)", "ends with a number"),
                           ("(25 50 af_heart)", "two numbers in a row"),
                           ("(0 af_heart 5 am_david)", "0 is not a share"),
                           ("(25 af_heart 75 am_dave)", "`am_dave` in `(25 af_heart 75 am_dave)` is not a voice"),
                           ("(25 af_heart", "no closing bracket"),
                           (" , ", "names no voice")):
            with self.assertRaises(media.MediaError, msg=line) as caught:
                media.voices_named(line, self.VOICES)
            self.assertIn(said, str(caught.exception), line)
        with self.assertRaises(media.MediaError) as caught:
            media.one_voice("af*", self.VOICES)
        self.assertIn("names 2 voices, and this speaks in one", str(caught.exception))
        self.assertEqual(media.one_voice("(25 af_heart 75 am_david)", self.VOICES), "af_heart=0.2500+am_david=0.7500")

    def test_a_voice_reads_in_british_english_when_it_is_mostly_british(self):
        self.assertEqual([media.language_of(v) for v in ("bf_emma", "af_heart", "jf_alpha", "bf_emma=0.6000+am_adam=0.4000",
                                                          "bf_emma=0.2500+am_adam=0.7500")],
                         ["en-gb", "en-us", "en-us", "en-gb", "en-us"])

    def test_a_blend_reaches_kokoro_as_its_voices_styles_mixed(self):
        media.speak(self.settings, "Hello.", self.job, "af_heart=0.2500+am_david=0.7500", "1.0", "en-us")
        self.assertTrue(open(os.path.join(self.job, "said.txt")).read().startswith("af_heart=0.2500+am_david=0.7500 1.0"))
        # The mixing, in speak.py itself, with Kokoro's styles as plain lists of numbers (Kokoro and
        # numpy live only in Kokoro's own Python).
        import importlib.util
        import types
        from unittest import mock

        class Style(list):
            def __mul__(self, n):
                return Style(x * n for x in self)

            def __add__(self, other):
                return Style(a + b for a, b in zip(self, other))

            def __radd__(self, other):
                return self if other == 0 else self + other

        stubs = {"kokoro_onnx": types.SimpleNamespace(Kokoro=None), "numpy": types.SimpleNamespace()}
        with mock.patch.dict(sys.modules, stubs):
            spec = importlib.util.spec_from_file_location("speak_program", os.path.join(HERE, "media", "speak.py"))
            program = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(program)
        styles = {"af_heart": Style([1.0, 1.0]), "am_david": Style([2.0, 4.0])}
        kokoro = types.SimpleNamespace(get_voice_style=styles.__getitem__)
        self.assertEqual(program.style(kokoro, "af_heart"), "af_heart", "a name is handed on as it is")
        self.assertEqual(program.style(kokoro, "af_heart=0.2500+am_david=0.7500"), [1.75, 3.25])

    # Poses

    def test_a_photo_is_traced_walled_in_and_the_skeleton_returned(self):
        photo = os.path.join(self.tmp.name, "ref.jpg")
        self.write(photo, "jpg")
        result = media.trace_pose(self.settings, photo, self.job, "wholebody")
        self.assertTrue(result["file"].endswith("skeleton.png") and os.path.exists(result["file"]))
        self.assertIn("person 1: 18 of 18 body points", result["people"])
        self.assertIn("(wholebody)", result["people"])

    def test_bad_pose_parts_and_a_missing_tool_are_explained(self):
        photo = os.path.join(self.tmp.name, "ref.jpg")
        self.write(photo, "jpg")
        with self.assertRaises(media.MediaError) as caught:
            media.trace_pose(self.settings, photo, self.job, "hands")
        self.assertIn("body or wholebody", str(caught.exception))
        os.remove(self.settings.pose_model)
        with self.assertRaises(media.MediaError) as caught:
            media.trace_pose(self.settings, photo, self.job)
        self.assertIn("not installed on this server yet", str(caught.exception))

    # Images

    def test_an_image_is_drawn_with_the_fast_add_on_and_built_in_nodes_only(self):
        result = media.generate(self.settings, {"prompt": "a lighthouse at dusk", "count": "2", "model": "photo-xl"},
                                self.job)
        self.assertEqual(len(result["files"]), 2)
        for path in result["files"]:
            with open(path, "rb") as f:
                self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["lora"]["inputs"]["lora_name"], media.DMD2)
        self.assertEqual(graph["sampler"]["inputs"]["steps"], 8)
        self.assertEqual(graph["sampler"]["inputs"]["cfg"], 1.0)
        self.assertEqual(graph["latent"]["inputs"]["width"], 1024)

    def test_each_picture_s_latent_is_saved_beside_it_and_handed_on(self):
        kept = []
        result = media.generate(self.settings, {"prompt": "a lighthouse at dusk", "count": "2", "model": "photo-xl",
                                                "seed": "5"}, self.job,
                                on_latent=lambda path, seed, n, spec: kept.append((os.path.basename(path), seed, n,
                                                                                    open(path, "rb").read())))
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["save_latent"]["class_type"], "SaveLatent")
        self.assertEqual(graph["save_latent"]["inputs"]["samples"], ["sampler", 0], "what the sampler made, before decoding")
        self.assertEqual([(seed, n, said) for _, seed, n, said in kept],
                         [(5, 1, b"latent of seed 5"), (6, 2, b"latent of seed 6")])
        self.assertEqual(len(result["latents"]), 2)
        self.assertTrue(all(path and path.endswith(".latent") for path in result["latents"]))
        self.assertNotEqual(result["latents"][0], result["latents"][1], "each picture has its own")

    def test_a_picture_cut_off_part_way_is_given_as_far_as_it_got(self):
        # The first picture is drawn whole; the second stalls part way, and the job is stopped once its
        # preview (the only one the stand-in sends) has been heard and its progress passed on: however long
        # that takes on a busy machine.
        made, cut, ready, steps = [], [], [], []
        heard = threading.Event()
        class Previews(media._Previews):
            def __setattr__(self, name, value):
                super().__setattr__(name, value)
                if name == "preview" and value:
                    heard.set()
        def stop_at_the_second():
            for _ in range(600):
                if heard.is_set() and steps:
                    return media.stop(self.job)
                time.sleep(0.1)
        threading.Thread(target=stop_at_the_second, daemon=True).start()
        def unfinished(path, seed, n, step, steps):
            with open(path, "rb") as f:
                cut.append((f.read(8), os.path.splitext(path)[1], seed, n, step, steps))
        with self.assertRaises(media.Stopped), mock.patch.object(media, "_Previews", Previews):
            media.generate(self.settings, {"prompt": "a boat STALL", "model": "photo-xl", "count": "3", "seed": "7"},
                           self.job, on_image=lambda path, seed, n: made.append((seed, n)), on_unfinished=unfinished,
                           on_ready=ready.append, on_progress=lambda n, step, of: steps.append((n, step, of)))
        self.assertEqual(made, [(7, 1)])
        self.assertEqual(cut, [(b"\x89PNG\r\n\x1a\n", ".png", 8, 2, 3, 8)])
        self.assertEqual(len(ready), 1, "said once, when ComfyUI was up")
        self.assertGreaterEqual(ready[0], 0)
        self.assertEqual(steps, [(2, 3, 8)], "how far picture 2 had got, as ComfyUI said it")

    def test_a_stop_reaches_the_tool_of_a_step_in_a_folder_inside_the_job_s(self):
        step = os.path.join(self.job, "step 1", "trace")
        os.makedirs(step)
        threading.Timer(0.3, lambda: media.stop(self.job)).start()
        started = time.time()
        with self.assertRaises(media.Stopped):
            media.walled(self.settings, step, [], ["sleep", "20"])
        self.assertLess(time.time() - started, 10)
        with self.assertRaises(media.Stopped):
            media.walled(self.settings, step, [], ["sleep", "20"])
        self.assertLess(time.time() - started, 10, "and one begun after is ended as it begins")
        media.stop(os.path.join(self.job, "gone"))   # a job that is over, its folder with it

    def test_comfyui_draws_on_the_card_its_pytorch_reaches_and_else_keeps_to_the_processor(self):
        media.generate(self.settings, {"prompt": "a boat", "model": "photo-xl"}, self.job)
        self.assertIn("--cpu", json.load(open(os.path.join(self.job, "comfy-args.json"))),
                      "this test's Python has no PyTorch, so no card")
        second = os.path.join(self.tmp.name, "second")
        os.makedirs(second)
        with mock.patch.object(media, "card", lambda settings: ("card", "Test Card, 8 GB")):
            media.generate(self.settings, {"prompt": "a boat", "model": "photo-xl"}, second)
        self.assertNotIn("--cpu", json.load(open(os.path.join(second, "comfy-args.json"))))

    def test_what_comfyui_draws_on_is_asked_of_its_own_pytorch(self):
        def python(name, says):
            path = os.path.join(self.tmp.name, name, "bin", "python")
            self.write(path, f"#!/bin/sh\necho {says}\n", 0o755)
            return path
        with mock.patch.object(media, "has_card", lambda: True):
            self.settings.comfy_python = python("cuda-venv", "card 8 Test Card")
            self.assertEqual(media.card(self.settings), ("card", "Test Card, 8 GB"))
            self.settings.gpu = "no"
            self.assertEqual(media.card(self.settings), ("processor", "`gpu = no` in visor.conf"))
            self.settings.gpu = "auto"
            self.settings.comfy_python = python("cpu-venv", "none without")
            self.assertIn("built without CUDA", media.card(self.settings)[1])
            self.settings.comfy_python = python("no-torch-venv", "Traceback; echo 'ModuleNotFoundError: torch' >&2; exit 1")
            self.assertEqual(media.card(self.settings),
                             ("processor", "ComfyUI's PyTorch could not be asked: ModuleNotFoundError: torch"),
                             "one line, whatever the tool said")
        with mock.patch.object(media, "has_card", lambda: False):
            self.assertEqual(media.card(self.settings),
                             ("processor", "this machine has no graphics card visor can use"))
        self.settings.comfy_python = os.path.join(self.tmp.name, "absent", "bin", "python")
        self.assertIsNone(media.card(self.settings), "ComfyUI not installed: nothing to say")

    @unittest.skipUnless(shutil.which("bwrap"), "needs bubblewrap")
    def test_a_python_environment_s_interpreter_is_shown_wherever_it_is_installed(self):
        # As uv makes one: the environment's python is a link to an interpreter in a folder of its own,
        # named through a link for the minor version.
        real = os.path.join(self.tmp.name, "uv-python", "cpython-3.13.18")
        self.write(os.path.join(real, "bin", "python3.13"), "#!/bin/sh\necho the interpreter answered\n", 0o755)
        base = os.path.join(self.tmp.name, "uv-python", "cpython-3.13")
        os.symlink(real, base)
        venv = os.path.join(self.tmp.name, "tools", "speech-venv")
        os.makedirs(os.path.join(venv, "bin"))
        os.symlink(os.path.join(base, "bin", "python3.13"), os.path.join(venv, "bin", "python"))
        self.write(os.path.join(venv, "pyvenv.cfg"), f"home = {os.path.join(base, 'bin')}\nversion = 3.13.0\n")
        done = media.walled(self.settings, self.job, [venv], [os.path.join(venv, "bin", "python")])
        self.assertEqual(done.stdout.strip(), "the interpreter answered")
        self.assertIsNone(media._interpreter_of(self.tmp.name), "not an environment")

    @unittest.skipUnless(shutil.which("bwrap"), "needs bubblewrap")
    def test_a_temporary_folder_deleted_since_is_passed_over(self):
        # As after an install that set TMPDIR for pip and then deleted the folder, in the same shell.
        with mock.patch.dict(os.environ, {"TMPDIR": os.path.join(self.tmp.name, "deleted")}):
            done = media.walled(self.settings, self.job, [], ["sh", "-c", "grep -c . /etc/passwd"])
        self.assertEqual(done.stdout.strip(), "3", "the wall's own account list")

    @unittest.skipUnless(shutil.which("bwrap"), "needs bubblewrap")
    def test_the_wall_shows_this_machine_s_graphics_card_only_when_asked(self):
        def devices(*gpu):
            listed = subprocess.run([os.path.join(HERE, "media_wall.sh"), self.job, *gpu, "--", "ls", "/dev"],
                                    capture_output=True, text=True).stdout.split()
            return {name for name in listed if name in ("nvidia0", "dxg", "kfd")}
        self.assertEqual(devices(), set())
        self.assertEqual(devices("--gpu"), {name for name in ("nvidia0", "dxg", "kfd") if os.path.exists("/dev/" + name)})

    def test_fix_hands_and_finish_say_which_models_they_work_with(self):
        self.assertEqual(media.improvers(self.settings.image_models),
                         sorted(n for n, s in self.settings.image_models.items() if s["kind"] in ("sdxl", "sd15", "anima")))
        with self.assertRaises(media.MediaError) as caught:
            media.check_improvable(self.settings, {"model": "chroma"})
        said = str(caught.exception)
        self.assertIn("work with the SDXL, SD 1.5 and Anima models (", said)
        self.assertIn("`photo-xl`", said)
        self.assertIn("and `chroma` is a Chroma model. Nothing was drawn", said)
        media.check_improvable(self.settings, {"model": "photo-xl"})

    # Video

    def video_weights(self):
        comfy = self.settings.comfy_models
        for folder, name in (("checkpoints", "ltxv-2b.safetensors"), ("text_encoders", "t5xxl_fp8_e4m3fn.safetensors"),
                             ("checkpoints", "wan-aio.safetensors")):
            self.write(os.path.join(comfy, folder, name), "weights")
        self.settings.video_models, self.settings.default_video = models_for_testing.video_specs()

    def frames_of(self, clip):
        return subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
                               "stream=codec_name,nb_read_frames", "-of", "csv=p=0", clip],
                              capture_output=True, text=True).stdout.strip()

    def test_a_clip_is_made_from_words_alone_as_an_mp4_of_its_frames(self):
        self.video_weights()
        result = media.video(self.settings, {"prompt": "a lantern drifts up", "seconds": "1"}, self.job)
        (clip,) = result["files"]
        self.assertEqual(self.frames_of(clip), "h264,25", "24 a second, as 8n + 1 frames, made walled in")
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["video"]["class_type"], "EmptyLTXVLatentVideo")
        self.assertEqual(graph["sigmas"], {"class_type": "ManualSigmas", "inputs": {"sigmas": "1.0, 0.725, 0.4219, 0.0"}})
        self.assertEqual(graph["clip"]["inputs"], {"clip_name": "t5xxl_fp8_e4m3fn.safetensors", "type": "ltxv"})
        self.assertEqual(graph["conditioning"]["inputs"]["frame_rate"], 24.0)
        self.assertNotIn("start", graph)

    def test_a_clip_starts_from_a_picture_kept_as_its_first_frame(self):
        self.video_weights()
        picture = os.path.join(self.tmp.name, "stall.png")
        self.write(picture, "png")
        result = media.video(self.settings, {"prompt": "she drinks", "model": "wan", "seconds": "2", "count": "2"},
                             self.job, start=picture)
        self.assertEqual([self.frames_of(clip) for clip in result["files"]], ["h264,33", "h264,33"])
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        video = graph["video"]["inputs"]
        self.assertEqual(graph["video"]["class_type"], "WanVaceToVideo")
        self.assertEqual((video["length"], video["strength"], video["control_video"], video["control_masks"]),
                         (33, 1.0, ["start", 0], ["keep", 0]))
        self.assertEqual(graph["keep"]["inputs"]["value"], 0.0, "the first frame is kept, the rest made")
        self.assertEqual(graph["start"]["inputs"]["image"], "start.png")
        self.assertTrue(os.path.isfile(os.path.join(self.job, "input", "start.png")))
        sampler = graph["sampler"]["inputs"]
        self.assertEqual((graph["shift"]["inputs"]["shift"], sampler["steps"], sampler["cfg"], sampler["sampler_name"],
                          sampler["scheduler"]), (8.0, 4, 1.0, "dpmpp_sde", "beta"))
        self.assertEqual(result["seeds"][1], result["seeds"][0] + 1)

    def test_a_clip_from_words_alone_on_wan_leaves_its_start_out(self):
        self.video_weights()
        media.video(self.settings, {"prompt": "rain on a window", "model": "wan"}, self.job)
        video = json.load(open(os.path.join(self.job, "graph.json")))["video"]["inputs"]
        self.assertEqual(video["strength"], 0.0)
        self.assertNotIn("control_video", video)

    def test_every_frame_of_a_clip_is_had_from_its_job_or_read_back_from_the_clip(self):
        self.video_weights()
        (clip,) = media.video(self.settings, {"prompt": "a lantern drifts up", "seconds": "1"}, self.job)["files"]
        beside = media.clip_frames(self.settings, clip, self.job)
        self.assertEqual((len(beside), os.path.basename(os.path.dirname(beside[0]))), (25, "clip-1-frames"))
        kept = os.path.join(self.tmp.name, "kept, by its name.mp4")
        shutil.copyfile(clip, kept)
        read = media.clip_frames(self.settings, kept, self.job)
        self.assertEqual(len(read), 25)
        self.assertTrue(read[0].startswith(os.path.join(self.job, "clip-frames")), "in the job's folder, which goes with it")
        with self.assertRaisesRegex(media.MediaError, "the clip `gone.mp4` was not found"):
            media.clip_frames(self.settings, os.path.join(self.tmp.name, "gone.mp4"), self.job)

    def test_a_clip_follows_on_from_a_video_s_last_frame(self):
        self.video_weights()
        before = os.path.join(self.tmp.name, "before.mp4")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x48:rate=8",
                        before], check=True)
        media.video(self.settings, {"prompt": "it goes on", "model": "wan"}, self.job, start=before)
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["start"]["inputs"]["image"], "last-frame.png")
        with open(os.path.join(self.job, "input", "last-frame.png"), "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")

    def test_a_clip_s_length_is_rounded_to_the_frames_its_model_makes_and_bad_lines_are_said(self):
        self.settings.video_models, self.settings.default_video = models_for_testing.video_specs()
        spec = lambda **o: media.video_spec(dict({"prompt": "x"}, **o), self.settings.video_models,
                                            self.settings.default_video)
        self.assertEqual(spec(seconds="3")["frames"], 73)
        self.assertEqual(spec(model="wan", seconds="2")["frames"], 33)
        self.assertEqual(spec(model="wan", seconds="0.1")["frames"], 5, "never less than one step")
        self.assertEqual(spec(model="wan")["frames"], 33, "two seconds when the note does not say")
        for options, said in (({"seconds": "soon"}, "is not a number"), ({"seconds": "99"}, "at most 30"),
                              ({"model": "nope"}, "is not a video model visor knows"),
                              ({"size": "big"}, "is not a size"), ({"prompt": ""}, "there is no prompt")):
            with self.assertRaises(media.MediaError, msg=options) as caught:
                spec(**options)
            self.assertIn(said, str(caught.exception))

    def test_a_model_s_prompt_prefix_clip_skip_and_v_prediction_are_used(self):
        tagged = media.comfy_graph(self.spec({"prompt": "a fox", "model": "anime-xl"}))
        self.assertTrue(tagged["positive"]["inputs"]["text"].startswith("best quality, "))
        self.assertEqual(tagged["clip_skip"]["inputs"]["stop_at_clip_layer"], -2)
        noob = self.spec({"prompt": "a fox", "model": "anime-vpred"})
        self.assertFalse(noob["fast"])
        self.assertEqual(media.comfy_graph(noob)["vpred"]["inputs"]["sampling"], "v_prediction")

    def test_chroma_is_drawn_from_its_three_files_with_its_own_sampling(self):
        comfy = os.path.join(self.settings.comfy_models)
        for folder, name in (("diffusion_models", "Chroma1-HD.safetensors"),
                             ("text_encoders", "t5xxl_fp8_e4m3fn.safetensors"), ("vae", "ae.safetensors")):
            self.write(os.path.join(comfy, folder, name), "weights")
        result = media.generate(self.settings, {"prompt": "a tiger's eye", "model": "chroma"}, self.job)
        self.assertEqual(len(result["files"]), 1)
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["clip"]["inputs"]["type"], "chroma")
        self.assertEqual(graph["sigmas"]["inputs"]["steps"], 26)
        self.assertEqual(graph["latent"]["class_type"], "EmptySD3LatentImage")
        self.assertNotIn("lora", graph)

    def test_chroma_without_its_text_encoder_says_which_file_is_missing(self):
        self.write(os.path.join(self.settings.comfy_models, "diffusion_models", "Chroma1-HD.safetensors"), "w")
        with self.assertRaises(media.MediaError) as caught:
            media.generate(self.settings, {"prompt": "x", "model": "chroma"}, self.job)
        self.assertIn("t5xxl_fp8_e4m3fn.safetensors", str(caught.exception))

    def test_auraflow_is_drawn_from_its_three_files_as_its_makers_publish_it(self):
        comfy = self.settings.comfy_models
        for folder, name in (("diffusion_models", "pony-v7-base.safetensors"),
                             ("text_encoders", "pony-v7-text-encoder.fp16.safetensors"),
                             ("vae", "pony-v7-vae.fp16.safetensors")):
            self.write(os.path.join(comfy, folder, name), "weights")
        result = media.generate(self.settings, {"prompt": "a unicorn", "model": "pony7"}, self.job)
        self.assertEqual(len(result["files"]), 1)
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["unet"]["inputs"]["unet_name"], "pony-v7-base.safetensors")
        self.assertEqual(graph["t5"]["inputs"]["min_padding"], 768)
        self.assertEqual(graph["positive"]["inputs"]["text"], "score_9, a unicorn")
        self.assertEqual(graph["latent"]["class_type"], "EmptyLatentImage", "SDXL's latent")
        self.assertEqual((graph["latent"]["inputs"]["width"], graph["latent"]["inputs"]["height"]), (1024, 1536))
        self.assertEqual({k: graph["sampler"]["inputs"][k] for k in ("steps", "cfg", "sampler_name", "scheduler")},
                         {"steps": 30, "cfg": 3.5, "sampler_name": "euler", "scheduler": "simple"})
        self.assertEqual(graph["decode"]["inputs"]["vae"], ["vae", 0])
        self.assertNotIn("lora", graph, "no fast add-on")
        skeleton = os.path.join(self.tmp.name, "skeleton.png")
        self.write(skeleton, "png")
        with self.assertRaises(media.MediaError) as caught:
            media.generate(self.settings, {"prompt": "x", "model": "pony7", "pose": skeleton}, self.job)
        self.assertIn("cannot take a pose", str(caught.exception))

    def three_files(self, model):
        spec = self.settings.image_models[model]
        for folder, name in (("diffusion_models", spec["file"]), ("text_encoders", spec["text_encoder"]), ("vae", spec["vae"])):
            self.write(os.path.join(self.settings.comfy_models, folder, name), "weights")

    def test_anima_and_moss_are_drawn_from_their_three_files_with_their_families_own_settings(self):
        for model, clip, latent, drawn in (
                ("anima", "stable_diffusion", "EmptyLatentImage", (30, 4.0, "er_sde", "simple")),
                ("moss", "moss_image", "EmptyFlux2LatentImage", (25, 2.5, "er_sde", "simple"))):
            self.three_files(model)
            job = os.path.join(self.tmp.name, model)
            os.makedirs(job)
            media.generate(self.settings, {"prompt": "a fox", "model": model, "size": "840x1220"}, job)
            graph = json.load(open(os.path.join(job, "graph.json")))
            spec = self.settings.image_models[model]
            self.assertEqual(graph["unet"]["inputs"]["unet_name"], spec["file"])
            self.assertEqual(graph["clip"]["inputs"], {"clip_name": spec["text_encoder"], "type": clip})
            self.assertEqual(graph["latent"], {"class_type": latent, "inputs": {"width": 832, "height": 1216, "batch_size": 1}},
                             "sides in sixteens")
            self.assertEqual(tuple(graph["sampler"]["inputs"][k] for k in ("steps", "cfg", "sampler_name", "scheduler")), drawn)
            self.assertEqual((graph["vae"]["inputs"]["vae_name"], graph["decode"]["inputs"]["vae"]), (spec["vae"], ["vae", 0]))
            self.assertIn("worst quality", graph["negative"]["inputs"]["text"], "the family's own, where its note has none")
            self.assertNotIn("text,", graph["negative"]["inputs"]["text"])
            self.assertNotIn("checkpoint", graph)

    def test_every_family_has_a_name_and_a_way_to_draw(self):
        self.assertEqual(set(media.models.FAMILY_NAMES), set(media.models.FAMILIES))
        for family, folder in media.models.FAMILIES.items():
            self.assertEqual(folder == "diffusion_models", family in media.SPLIT or family == "chroma", family)

    def test_a_lora_is_chained_onto_every_family_that_has_one(self):
        for model in ("photo-xl", "dreamshaper", "chroma", "pony7", "anima", "moss"):
            kind = self.settings.image_models[model]["kind"]
            loras = [{"file": f"{n}.safetensors", "strength": 0.5, "family": kind} for n in ("ink", "glow")]
            graph = media.comfy_graph(self.spec({"prompt": "a fox", "model": model, "loras": loras, "quality": "full"}))
            self.assertEqual(graph["added_lora1"]["inputs"]["model"], ["added_lora0", 0], model)
            fed = [node["inputs"]["model"] for node in graph.values() if node["class_type"] in
                   ("KSampler", "ModelSamplingAuraFlow")]
            self.assertEqual(fed, [["added_lora1", 0]], model)

    def test_the_older_models_get_their_own_settings(self):
        older = self.spec({"prompt": "a fox", "model": "anime-15"})
        self.assertEqual((older["width"], older["height"], older["steps"], older["clip_skip"]), (512, 768, 25, 2))
        self.assertIsNone(older["lora"])
        base = self.spec({"prompt": "a fox", "model": "sdxl-base"})
        self.assertEqual((base["lora"], base["steps"]), (media.DMD2, 8))
        self.assertEqual(self.spec({"prompt": "a fox", "model": "sdxl-base", "quality": "full"})["cfg"], 7.0)

    def test_a_pose_image_steers_the_figures_through_the_pose_control(self):
        self.write(os.path.join(self.settings.comfy_models, "controlnet", media.POSE_CONTROL["sdxl"]), "weights")
        skeleton = os.path.join(self.tmp.name, "skeleton.png")
        self.write(skeleton, "png")
        result = media.generate(self.settings, {"prompt": "a fox", "model": "photo-xl", "pose": skeleton,
                                                "pose strength": "0.6"}, self.job)
        self.assertEqual(len(result["files"]), 1)
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["pose_image"]["inputs"]["image"], "pose.png")
        self.assertEqual(graph["pose_control"]["inputs"]["control_net_name"], media.POSE_CONTROL["sdxl"])
        self.assertEqual(graph["posed"]["inputs"]["strength"], 0.6)
        self.assertEqual(graph["sampler"]["inputs"]["positive"], ["posed", 0])
        self.assertTrue(os.path.exists(os.path.join(self.job, "input", "pose.png")), "copied in for ComfyUI")

    def test_a_pose_needs_its_control_and_a_model_that_takes_one(self):
        skeleton = os.path.join(self.tmp.name, "skeleton.png")
        self.write(skeleton, "png")
        with self.assertRaises(media.MediaError) as caught:
            media.generate(self.settings, {"prompt": "x", "model": "photo-xl", "pose": skeleton}, self.job)
        self.assertIn(media.POSE_CONTROL["sdxl"], str(caught.exception))
        with self.assertRaises(media.MediaError) as caught:
            media.generate(self.settings, {"prompt": "x", "model": "photo-xl", "pose": "/nowhere/pose.png"}, self.job)
        self.assertIn("was not found", str(caught.exception))
        with self.assertRaises(media.MediaError):
            media.pose_strength("strong")

    def test_improving_redraws_hands_then_finishes_against_one_comfy_start(self):
        # A real 1x1 PNG, since the improver reads the image's size from its header.
        source = os.path.join(self.tmp.name, "pic.png")
        raw = b"\x00\xff\x00\x00"
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        with open(source, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 48, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
        # The stand-in tracer writes no hands file; give it one so that a hand is found.
        tools = self.settings.pose_python
        self.write(tools, FAKE_POSE.replace('open(out, "wb").write(b"skeleton")',
                   'open(out, "wb").write(b"skeleton"); open(out + ".hands.json", "w").write(\'[{"hand":"left","x":10,"y":10,"w":20,"h":20}]\')'), 0o755)
        result = media.improve(self.settings, {"prompt": "a fox", "model": "photo-xl"}, [source], self.job,
                               hands=True, finish=True)
        ((src, improved),) = result["files"]
        self.assertEqual(src, source)
        self.assertTrue(os.path.exists(improved) and improved.endswith("finished0.png"))
        self.assertEqual(result["notes"], ["1 hand redrawn, finished at 96×72"])
        graphs = [json.loads(l) for l in open(os.path.join(self.job, "graphs.jsonl"))]
        self.assertEqual([g["save"]["inputs"]["filename_prefix"] for g in graphs], ["hands", "finished"])
        self.assertEqual(graphs[0]["sampler"]["inputs"]["denoise"], media.HANDS_DENOISE)
        self.assertEqual(graphs[0]["box0"]["inputs"]["width"], 20)
        self.assertEqual(graphs[1]["bigger"]["inputs"]["scale_by"], media.FINISH_SCALE)
        self.assertEqual(graphs[1]["image"]["inputs"]["image"], "handsdone0.png", "the finish pass takes the fixed hands")

    def picture(self, width, height):
        path = os.path.join(self.tmp.name, f"{width}x{height}.png")
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        with open(path, "wb") as f:
            f.write(bytes.fromhex("89504e470d0a1a0a") + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(bytes(4))) + chunk(b"IEND", b""))
        return path

    def test_an_upscaler_enlarges_before_the_finish_pass_and_on_its_own_and_several_make_a_copy_each(self):
        crisp = {"name": "crisp", "file": "4x-crisp.safetensors", "scale": 2.0}
        soft = {"name": "soft", "file": "2x-soft.safetensors", "scale": None}
        source, seen = self.picture(64, 48), []
        for upscaler in (crisp, soft):
            self.write(os.path.join(self.settings.comfy_models, "upscale_models", upscaler["file"]), "weights")
        result = media.improve(self.settings, {"prompt": "a fox", "model": "photo-xl"}, [source], self.job, finish=True,
                               upscalers=[crisp, soft], on_image=lambda s, made, note, n: seen.append((note, n)))
        self.assertEqual(result["notes"], ["finished at 96×72, enlarged first by `crisp`", "finished at 96×72, enlarged first by `soft`"])
        self.assertEqual(seen, [(note, n) for n, note in enumerate(result["notes"], start=1)])
        self.assertEqual(len({made for _, made in result["files"]}), 2, "a copy by each")
        graphs = [json.loads(l) for l in open(os.path.join(self.job, "graphs.jsonl"))]
        self.assertEqual([g["upscaler"]["inputs"]["model_name"] for g in graphs], [crisp["file"], soft["file"]])
        self.assertEqual({g["image"]["inputs"]["image"] for g in graphs}, {"source0.png"}, "each from the same picture")
        self.assertEqual(graphs[0]["encode"]["inputs"]["pixels"], ["sized", 0])
        self.assertNotIn("bigger", graphs[0])
        # Enlarged and no more: no image model is asked for, and a note's own Scale: says how large.
        alone = os.path.join(self.tmp.name, "alone")
        result = media.improve(self.settings, {"prompt": "x", "model": "chroma"}, [source], alone, upscale=True,
                               upscalers=[crisp, soft])
        self.assertEqual(result["notes"], ["enlarged to 128×96 by `crisp`", "enlarged to 256×192 by `soft`"])
        graphs = [json.loads(l) for l in open(os.path.join(alone, "graphs.jsonl"))]
        self.assertEqual({n["class_type"] for g in graphs for n in g.values()},
                         {"LoadImage", "UpscaleModelLoader", "ImageUpscaleWithModel", "ImageScale", "SaveImage"})
        self.assertIn("upscale_models: upscale_models", open(os.path.join(alone, "model-paths.yaml")).read())
        # Both: finished, then enlarged from there.
        both = media.improve(self.settings, {"prompt": "x", "model": "photo-xl"}, [source], os.path.join(self.tmp.name, "both"),
                             finish=True, upscale=True, upscalers=[crisp])
        self.assertEqual(both["notes"], ["finished at 96×72, enlarged first by `crisp`, enlarged to 192×144 by `crisp`"])
        with self.assertRaises(media.MediaError):
            media.improve(self.settings, {"prompt": "x", "model": "photo-xl"}, [source], self.job, upscale=True)

    def test_hands_are_redrawn_in_the_saved_latent_when_there_is_one(self):
        source = os.path.join(self.tmp.name, "pic.png")
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        with open(source, "wb") as f:
            f.write(bytes.fromhex("89504e470d0a1a0a") + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 48, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(bytes(4))) + chunk(b"IEND", b""))
        self.write(self.settings.pose_python, FAKE_POSE.replace('open(out, "wb").write(b"skeleton")',
                   'open(out, "wb").write(b"skeleton"); open(out + ".hands.json", "w").write(\'[{"hand":"left","x":10,"y":10,"w":20,"h":20}]\')'), 0o755)
        latent =os.path.join(self.tmp.name, "pic.latent")
        self.write(latent, "latent")
        job = os.path.join(self.tmp.name, "latent-job")
        facts = {"model": "photo-xl", "width": 64, "height": 48}
        result = media.improve(self.settings, {"prompt": "a fox", "model": "photo-xl"}, [source], job, hands=True,
                               latents={source: (latent, facts)})
        self.assertEqual(result["notes"], ["1 hand redrawn from the saved latent"])
        (graph,) = [json.loads(l) for l in open(os.path.join(job, "graphs.jsonl"))]
        self.assertEqual(graph["latent"]["inputs"]["latent"], "source0.latent")
        self.assertNotIn("encode", graph, "the picture is not encoded again")
        self.assertEqual(graph["decode"]["inputs"]["samples"], ["put0", 0], "decoded once, at the end")
        self.assertEqual(graph["sampler0"]["inputs"]["latent_image"], ["masked0", 0])
        # A latent of another model, or of another size, is not used.
        other = os.path.join(self.tmp.name, "other-job")
        media.improve(self.settings, {"prompt": "a fox", "model": "photo-xl"}, [source], other, hands=True,
                      latents={source: (latent, dict(facts, model="someone-else"))})
        (graph,) = [json.loads(l) for l in open(os.path.join(other, "graphs.jsonl"))]
        self.assertIn("encode", graph)

    def test_hands_windows_stay_on_the_latent_grid_and_inside_the_picture(self):
        for kind in ("sdxl", "sd15"):
            for box in ({"x": 0, "y": 0, "w": 30, "h": 30}, {"x": 800, "y": 1200, "w": 30, "h": 10},
                        {"x": 300, "y": 400, "w": 300, "h": 500}):
                ((x, y, w, h, bx, by, bw, bh),) = media.hands_regions([box], 832, 1216, kind)
                self.assertTrue(all(v % 8 == 0 for v in (x, y, w, h)), (kind, box))
                self.assertTrue(0 <= x and x + w <= 832 and 0 <= y and y + h <= 1216, (kind, box))
                self.assertEqual((x + bx, y + by), (box["x"], box["y"]))

    def test_improving_with_nothing_asked_or_on_chroma_is_refused(self):
        with self.assertRaises(media.MediaError):
            media.improve(self.settings, {"prompt": "x", "model": "photo-xl"}, ["a.png"], self.job)
        with self.assertRaises(media.MediaError) as caught:
            media.improve(self.settings, {"prompt": "x", "model": "chroma"}, ["a.png"], self.job, finish=True)
        self.assertIn("chroma", str(caught.exception))

    def test_full_quality_drops_the_add_on(self):
        spec = self.spec({"prompt": "a fox", "quality": "full", "size": "832x1216", "model": "photo-xl"})
        self.assertIsNone(spec["lora"])
        self.assertEqual((spec["steps"], spec["width"], spec["height"]), (30, 832, 1216))

    def test_the_default_is_realistic_vision_at_its_own_size(self):
        spec = self.spec({"prompt": "a fox"})
        self.assertEqual((spec["name"], spec["width"], spec["height"], spec["steps"]), ("realistic-vision", 512, 768, 6))
        self.assertIsNone(spec["lora"], "an SD 1.5 model takes no SDXL add-on")

    def test_bad_image_lines_are_explained(self):
        for options, said in (({"prompt": ""}, "no prompt"), ({"prompt": "x", "model": "dalle"}, "not an image model"),
                              ({"prompt": "x", "size": "huge"}, "not a size"), ({"prompt": "x", "count": "5000"}, "between"),
                              ({"prompt": "x", "quality": "best"}, "fast or full")):
            with self.assertRaises(media.MediaError) as caught:
                self.spec(options)
            self.assertIn(said, str(caught.exception))

    # Editing, training and motion

    def edit_files(self):
        comfy = self.settings.comfy_models
        for folder, name in (("diffusion_models", "qwen_image_edit_fp8.safetensors"),
                             ("text_encoders", "qwen_vl_7b_fp8.safetensors"), ("vae", "qwen_image_vae.safetensors"),
                             ("loras", "edit-lightning-4steps.safetensors")):
            self.write(os.path.join(comfy, folder, name), "weights")

    def test_an_edit_goes_by_its_pictures_with_built_in_nodes_and_every_required_input(self):
        self.settings.edit_models, self.settings.default_edit = models_for_testing.edit_specs()
        self.edit_files()
        first, second = os.path.join(self.tmp.name, "hat.png"), os.path.join(self.tmp.name, "mara.jpg")
        self.write(first, "png")
        self.write(second, "jpg")
        result = media.edit(self.settings, {"prompt": "take the hat off", "count": "2", "seed": "5"},
                            [first, second], self.job)
        self.assertEqual((len(result["files"]), result["seeds"]), (2, [5, 6]))
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["positive"]["class_type"], "TextEncodeQwenImageEditPlus")
        self.assertEqual(graph["positive"]["inputs"]["image1"], ["scaled1", 0])
        self.assertEqual(graph["positive"]["inputs"]["image2"], ["scaled2", 0])
        self.assertNotIn("image3", graph["positive"]["inputs"])
        self.assertEqual(graph["picture2"]["inputs"]["image"], "picture2.jpg")
        self.assertEqual((graph["sampler"]["inputs"]["steps"], graph["sampler"]["inputs"]["cfg"]), (4, 1.0),
                         "the fast LoRA's own steps")
        self.assertEqual(graph["lora"]["inputs"]["lora_name"], "edit-lightning-4steps.safetensors")
        self.assertEqual(graph["latent"]["inputs"]["pixels"], ["scaled1", 0], "the first picture is the one edited")
        full = media.edit_spec({"prompt": "x", "quality": "full"}, *models_for_testing.edit_specs())
        self.assertEqual((full["steps"], full["cfg"], full["lora"]), (20, 2.5, None))

    def test_each_picture_is_edited_in_turn_by_one_start_of_the_edit_model(self):
        self.settings.edit_models, self.settings.default_edit = models_for_testing.edit_specs()
        self.edit_files()
        drawn = [os.path.join(self.tmp.name, f"drawn{i}.png") for i in range(3)]
        reference = os.path.join(self.tmp.name, "mara.jpg")
        for path in drawn + [reference]:
            self.write(path, "png")
        made, ready = [], []
        result = media.edit(self.settings, {"prompt": "make them look like picture 2", "seed": "5"},
                            drawn[:1] + [reference], self.job, on_image=lambda path, seed, n: made.append((seed, n)),
                            each=drawn, on_ready=lambda seconds: ready.append((seconds > 0, len(made))))
        self.assertEqual(ready, [(True, 0)], "once, as ComfyUI is up and before anything is made")
        self.assertEqual(len(result["files"]), 3)
        self.assertEqual(made, [(5, 1), (5, 2), (5, 3)], "one seed, each picture in turn")
        graphs = [json.loads(line) for line in open(os.path.join(self.job, "graphs.jsonl"))]
        self.assertEqual([g["picture1"]["inputs"]["image"] for g in graphs], ["each1.png", "each2.png", "each3.png"])
        self.assertEqual({g["picture2"]["inputs"]["image"] for g in graphs}, {"picture2.jpg"}, "the same reference")
        # The stand-in numbers what it saves from 1 at each start: one start numbers them 1, 2, 3.
        self.assertEqual(sorted(os.path.basename(f).split("_")[1] for f in result["files"]), ["001", "002", "003"],
                         "one start of ComfyUI for them all, the edit model loaded once")

    def test_every_model_is_loaded_at_the_size_it_is_stored_at(self):
        # On a processor ComfyUI would otherwise widen a drawing model to 32 bits whenever it fits: an 8-bit one to
        # four times its size, a 16-bit one twice; and an 8-bit text encoder to 16 bits.
        def weights(path, parts):
            table, at = {"__metadata__": {"workflow": "{}"}}, 0
            for name, (dtype, size) in parts.items():
                table[name] = {"dtype": dtype, "shape": [size], "data_offsets": [at, at + size]}
                at += size
            header = json.dumps(table).encode()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(len(header).to_bytes(8, "little") + header + bytes(at))
            return path
        comfy = self.settings.comfy_models
        # An all-in-one checkpoint, as the Rapid AIO edit models are: each part stored as it is, the decoder aside.
        whole = weights(os.path.join(comfy, "checkpoints", "aio.safetensors"), {
            "model.diffusion_model.a.weight": ("F8_E4M3", 900), "model.diffusion_model.norm": ("F32", 4),
            "text_encoders.qwen25_7b.b.weight": ("F8_E4M3", 300), "vae.c.weight": ("BF16", 50)})
        self.assertEqual(media.comfy_sizes([whole]), ["--fp8_e4m3fn-unet", "--fp8_e4m3fn-text-enc"])
        # SD 1.5's and SDXL's own names for their text encoders; 16-bit kept at 16 bits.
        sdxl = weights(os.path.join(comfy, "checkpoints", "xl.safetensors"), {
            "model.diffusion_model.a": ("F16", 500), "conditioner.embedders.0.b": ("F16", 100)})
        self.assertEqual(media.comfy_sizes([sdxl]), ["--fp16-unet", "--fp16-text-enc"])
        # Separate files are each their part whole; a LoRA, decoder or unreadable file changes nothing.
        unet = weights(os.path.join(comfy, "diffusion_models", "edit.safetensors"), {"x": ("BF16", 10)})
        reader = weights(os.path.join(comfy, "text_encoders", "reader.safetensors"), {"y": ("F8_E5M2", 10)})
        lora = weights(os.path.join(comfy, "loras", "l.safetensors"), {"z": ("F32", 10)})
        broken = os.path.join(comfy, "text_encoders", "broken.safetensors")
        self.write(broken, "not a table")
        self.assertEqual(media.comfy_sizes([unet, reader, lora, broken, os.path.join(comfy, "absent.gguf")]),
                         ["--bf16-unet", "--fp8_e5m2-text-enc"])
        self.assertEqual(media.comfy_sizes([lora]), [], "nothing known: ComfyUI chooses, as before")
        # And ComfyUI is started so, for an edit with the all-in-one model.
        self.settings.edit_models = {"aio-edit": media.models.edit_spec(models_for_testing.note(
            "edit", {"file": "aio.safetensors", "about": "Rapid AIO, all in one"}))}
        self.settings.default_edit = "aio-edit"
        self.assertTrue(self.settings.edit_models["aio-edit"]["one_file"])
        picture = os.path.join(self.tmp.name, "hat.png")
        self.write(picture, "png")
        media.edit(self.settings, {"prompt": "take the cape off"}, [picture], self.job)
        started = json.load(open(os.path.join(self.job, "comfy-args.json")))
        self.assertIn("--fp8_e4m3fn-unet", started)
        self.assertIn("--fp8_e4m3fn-text-enc", started)

    def test_an_edit_says_what_is_missing(self):
        with self.assertRaises(media.MediaError) as caught:
            media.edit(self.settings, {"prompt": "x"}, ["a.png"], self.job)
        self.assertIn("there are no edit models yet", str(caught.exception))
        self.settings.edit_models, self.settings.default_edit = models_for_testing.edit_specs()
        for options, pictures, said in (({"prompt": ""}, ["a.png"], "there is no instruction"),
                                        ({"prompt": "x"}, [], "there is no picture to edit"),
                                        ({"prompt": "x"}, [os.path.join(self.tmp.name, "a.png")], "not downloaded yet")):
            if pictures and pictures[0].startswith(self.tmp.name):
                self.write(pictures[0], "png")
            with self.assertRaises(media.MediaError) as caught:
                media.edit(self.settings, options, pictures, self.job)
            self.assertIn(said, str(caught.exception))

    def test_a_character_set_is_asked_for_each_picture_as_it_comes(self):
        self.settings.edit_models, self.settings.default_edit = models_for_testing.edit_specs()
        self.edit_files()
        ref = os.path.join(self.tmp.name, "front.png")
        self.write(ref, "png")
        seen, asked = [], []
        def plan(n):
            asked.append((n, len(seen)))
            return ({1: "from the left", 2: "smiling"}[n], [ref]) if n <= 2 else None
        media.edit(self.settings, {"seed": "1"}, [], self.job, plan=plan,
                   on_image=lambda path, seed, n: seen.append((n, seed)))
        self.assertEqual(seen, [(1, 1), (2, 2)])
        self.assertEqual(asked, [(1, 0), (2, 1), (3, 2)], "each asked for once the one before it is made")
        prompts = [json.loads(l)["positive"]["inputs"]["prompt"] for l in open(os.path.join(self.job, "graphs.jsonl"))]
        self.assertEqual(prompts, ["from the left", "smiling"])
        with self.assertRaises(media.MediaError) as caught:
            media.edit(self.settings, {"seed": "1"}, [], self.job, plan=lambda n: None)
        self.assertIn("nothing to make", str(caught.exception))

    def test_a_character_set_goes_by_pictures_of_its_own_for_each_prompt_at_the_size_asked_for(self):
        self.settings.edit_models, self.settings.default_edit = models_for_testing.edit_specs()
        self.edit_files()
        bed, drinks, front = (os.path.join(self.tmp.name, n) for n in ("bed.png", "drinks.jpg", "front.png"))
        for picture in (bed, drinks, front):
            self.write(picture, "png")
        planned = [("lying down", [front, bed]), ("serving", [front, drinks])]
        media.edit(self.settings, {"seed": "1", "size": "half"}, [], self.job,
                   plan=lambda n: planned[n - 1] if n <= 2 else None)
        graphs = [json.loads(l) for l in open(os.path.join(self.job, "graphs.jsonl"))]
        self.assertEqual([[g[f"picture{i}"]["inputs"]["image"] for i in (1, 2)] for g in graphs],
                         [["source1.png", "source2.png"], ["source1.png", "source3.jpg"]], "each picture copied in once")
        for graph in graphs:
            self.assertEqual(graph["scaled1"]["inputs"]["megapixels"], 0.5, "read at half size")
            self.assertEqual(graph["scaled2"]["inputs"]["megapixels"], 0.5)
            self.assertEqual(graph["latent"]["inputs"]["pixels"], ["scaled1", 0], "made at that size too")
        whole = media.edit_graph(dict(media.edit_spec({"prompt": "x"}, *models_for_testing.edit_specs()), seed=1),
                                 ["picture1.png"])
        self.assertEqual(whole["scaled1"]["inputs"]["megapixels"], 1.0, "full, when the note says nothing")
        quarter = media.edit_spec({"prompt": "x", "size": "Quarter"}, *models_for_testing.edit_specs())
        self.assertEqual(quarter["megapixels"], 0.25)
        with self.assertRaises(media.MediaError) as caught:
            media.edit_spec({"prompt": "x", "size": "1024x1024"}, *models_for_testing.edit_specs())
        self.assertIn("use full, half, quarter", str(caught.exception))

    def test_redraw_is_how_much_of_picture_1_is_drawn_again_from_1_to_100_percent(self):
        specs = models_for_testing.edit_specs()
        for written, denoise in (("", 1.0), ("100%", 1.0), ("50", 0.5), (" 37 % ", 0.37), ("1%", 0.01)):
            spec = media.edit_spec({"prompt": "x", "redraw": written}, *specs)
            self.assertEqual(spec["denoise"], denoise, written)
            graph = media.edit_graph(dict(spec, seed=1), ["picture1.png"])
            self.assertEqual(graph["sampler"]["inputs"]["denoise"], denoise)
        for wrong in ("0", "101", "150%", "0.5", "half", "-20"):
            with self.assertRaises(media.MediaError, msg=wrong) as caught:
                media.edit_spec({"prompt": "x", "redraw": wrong}, *specs)
            self.assertIn("must be a whole number from 1 to 100, with or without its %", str(caught.exception))

    def test_a_character_s_lora_is_drawn_with_on_models_of_its_family_only(self):
        lora = {"file": "visor-mara.safetensors", "family": "sdxl", "trigger": "mara_char", "strength": 0.8}
        on_xl = self.spec({"prompt": "x", "model": "photo-xl", "loras": [lora]})
        self.assertEqual(on_xl["loras"], [lora])
        graph = media.comfy_graph(dict(on_xl, seed=1))
        self.assertEqual(graph["added_lora0"]["inputs"]["lora_name"], "visor-mara.safetensors")
        self.assertEqual(graph["added_lora0"]["inputs"]["model"], ["lora", 0], "after the fast add-on")
        self.assertEqual(self.spec({"prompt": "x", "model": "dreamshaper", "loras": [lora]})["loras"], [])

    def test_a_lora_is_trained_from_pictures_and_captions_with_built_in_nodes(self):
        pictures = []
        for i in range(4):
            pictures.append(os.path.join(self.tmp.name, f"look{i}.png"))
            self.write(pictures[-1], "png")
        spec = {"name": "photo-xl", "file": "photoXL_v9.safetensors", "kind": "sdxl", "size": 768, "steps": 50,
                "rank": 16, "learning_rate": 0.0005, "seed": 3, "out": "visor-mara"}
        made = media.train(self.settings, spec, pictures, [f"mara_char, look {i}" for i in range(4)], self.job)
        self.assertTrue(made.endswith(".safetensors") and os.path.isfile(made))
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["train"]["inputs"]["steps"], 50)
        self.assertEqual(graph["cropped"]["inputs"]["width"], 768)
        with open(os.path.join(self.job, "input", "dataset", "002.txt")) as f:
            self.assertEqual(f.read(), "mara_char, look 1")
        with self.assertRaises(media.MediaError) as caught:
            media.train(self.settings, spec, pictures[:2], ["a", "b"], self.job)
        self.assertIn("at least 4 pictures", str(caught.exception))

    def test_a_video_is_traced_frame_by_frame_into_a_skeleton_video_and_points(self):
        clip = os.path.join(self.tmp.name, "dance.mp4")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x48:rate=8",
                        "-pix_fmt", "yuv420p", clip], check=True)
        # The stand-in tracer: the frame itself as its skeleton, and one person at fixed points.
        self.write(self.settings.pose_python, textwrap.dedent('''\
            #!/usr/bin/python3
            import json, shutil, sys
            frame, out = sys.argv[2], sys.argv[3]
            shutil.copyfile(frame, out)
            json.dump([[[1.0, 2.0, 0.9]] * 18], open(out + ".keypoints.json", "w"))
            print("person 1: 18 of 18 body points found, 18 of them clearly")
            '''), 0o755)
        seen = []
        result = media.motion(self.settings, clip, self.job, fps=4, on_frame=lambda n, total: seen.append((n, total)))
        self.assertEqual((result["frames"], result["found"]), (4, 4))
        self.assertEqual(seen[-1], (4, 4))
        self.assertTrue(os.path.getsize(result["video"]) > 0)
        points = json.load(open(result["keypoints"]))
        self.assertEqual((points["fps"], len(points["frames"]), points["frames"][0][0][0]), (4, 4, [1.0, 2.0, 0.9]))

    def test_an_image_model_not_downloaded_says_what_to_do(self):
        with self.assertRaises(media.MediaError) as caught:
            media.generate(self.settings, {"prompt": "x", "model": "photo-xl2"}, self.job)
        said = str(caught.exception)
        self.assertIn("the model `photo-xl2` is not downloaded yet", said)
        self.assertIn("In its note, `models/photo-xl2.md`, tick `Fetch`", said)
        os.remove(os.path.join(self.settings.comfyui, "main.py"))
        with self.assertRaises(media.MediaError) as caught:
            media.generate(self.settings, {"prompt": "x", "model": "photo-xl"}, self.job)
        self.assertIn("ComfyUI, an install of its own", str(caught.exception))

    def test_an_all_in_one_qwen_edit_merge_is_one_checkpoint_and_still_goes_by_its_pictures(self):
        import models
        note = models.blank("edit")
        note.update(file="qwen-edit-aio.safetensors", steps="4", cfg="1", sampler="euler_ancestral",
                    scheduler="beta", default="yes")
        self.assertEqual(models.problems_of(note), [], "text encoder and decoder inside its one file")
        self.assertEqual(os.path.relpath(models.target(note, "m"), "m"), os.path.join("checkpoints", "qwen-edit-aio.safetensors"))
        spec = models.edit_spec(note)
        self.assertEqual(models.edit_missing(spec, self.settings.comfy_models),
                         [os.path.join(self.settings.comfy_models, "checkpoints", "qwen-edit-aio.safetensors")])
        self.settings.edit_models, self.settings.default_edit = {"aio": spec}, "aio"
        self.write(os.path.join(self.settings.comfy_models, "checkpoints", "qwen-edit-aio.safetensors"), "weights")
        first, second = os.path.join(self.tmp.name, "a.png"), os.path.join(self.tmp.name, "b.png")
        self.write(first, "png")
        self.write(second, "png")
        media.edit(self.settings, {"prompt": "give him a hat", "seed": "3", "size": "half"}, [first, second], self.job)
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["checkpoint"], {"class_type": "CheckpointLoaderSimple",
                                               "inputs": {"ckpt_name": "qwen-edit-aio.safetensors"}})
        self.assertFalse({"unet", "clip", "vae", "lora"} & set(graph))
        self.assertEqual(graph["shift"]["inputs"]["model"], ["checkpoint", 0])
        self.assertEqual((graph["positive"]["inputs"]["clip"], graph["positive"]["inputs"]["vae"]),
                         (["checkpoint", 1], ["checkpoint", 2]))
        self.assertEqual(graph["positive"]["inputs"]["image2"], ["scaled2", 0], "it goes by the second picture")
        self.assertEqual(graph["scaled2"]["inputs"]["megapixels"], 0.5, "the size asked for still applies")
        self.assertEqual(graph["decode"]["inputs"]["vae"], ["checkpoint", 2])
        self.assertEqual([graph["sampler"]["inputs"][k] for k in ("steps", "cfg", "sampler_name", "scheduler")],
                         [4, 1.0, "euler_ancestral", "beta"], "the merge's own settings, from its note")
        half = dict(note, vae="qwen_image_vae.safetensors")
        self.assertEqual(len([p for p in models.problems_of(half) if p.startswith("`Text encoder:` is empty")]), 1,
                         "a three-file model names both")

    def test_instruct_pix2pix_edits_one_picture_from_one_checkpoint_with_built_in_nodes(self):
        import models
        note = models.blank("edit")
        note.update(file="ip2p.safetensors", family="instruct-pix2pix", steps="20", cfg="7.5", sampler="euler",
                    scheduler="normal", default="yes")
        self.assertEqual(models.problems_of(note), [], "one file is the whole model")
        self.settings.edit_models, self.settings.default_edit = {"pix2pix": models.edit_spec(note)}, "pix2pix"
        self.write(os.path.join(self.settings.comfy_models, "checkpoints", "ip2p.safetensors"), "weights")
        first, second = os.path.join(self.tmp.name, "a.png"), os.path.join(self.tmp.name, "b.png")
        self.write(first, "png")
        self.write(second, "png")
        result = media.edit(self.settings, {"prompt": "make it winter", "negative": "summer", "seed": "3"},
                            [first, second], self.job)
        self.assertEqual(len(result["files"]), 1)
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["edit"]["class_type"], "InstructPixToPixConditioning")
        self.assertEqual(graph["sampler"]["inputs"]["latent_image"], ["edit", 2])
        self.assertEqual((graph["sampler"]["inputs"]["steps"], graph["sampler"]["inputs"]["cfg"]), (20, 7.5))
        self.assertEqual(graph["negative"]["inputs"]["text"], "summer")
        self.assertNotIn("picture2", graph, "it goes by no other picture")

    def test_how_long_each_stage_of_a_drawing_took_is_told_from_when_comfyui_began_each_node(self):
        marks = [(100.0, "checkpoint"), (102.0, "positive"), (102.5, "sampler"), (133.5, "decode"), (138.5, "save"),
                 (139.0, None)]
        stages = media.stage_times(marks)
        self.assertEqual(stages, {"checkpoint": 2.0, "positive": 0.5, "sampler": 31.0, "decode": 5.0, "save": 0.5})
        self.assertEqual(media.timing_said(stages, 8),
                         "sampling 31 s (3.9 s a step), decoding 5.0 s, 3 s loading and saving")
        # An encode (a pass that starts from a picture) is told, and a workflow nothing was heard of says nothing.
        self.assertIn("encoding 12 s", media.timing_said({"encode": 12.0, "sampler": 30.0, "decode": 4.0}, 12))
        self.assertEqual((media.stage_times([]), media.timing_said({})), ({}, ""))

    def test_a_drawing_job_says_where_its_time_went_when_comfyui_told_it(self):
        reply = self.d_timing([{"checkpoint": 20.0, "sampler": 30.0, "decode": 6.0, "save": 0.4},
                               {"sampler": 32.0, "decode": 6.0, "save": 0.4}], 8)
        self.assertIn("Each picture took 47 s: sampling 31 s (3.9 s a step), decoding 6.0 s, 10 s loading and saving.",
                      reply)
        self.assertEqual(self.d_timing([], 8), "")
        self.assertIn("The picture took 36 s", self.d_timing([{"sampler": 30.0, "decode": 6.0}], 8))

    def decoders(self):
        """The decoder notes a server might have: a fast and a full one, as the starters are, and one of its own."""
        none = dict(dict.fromkeys(media.models.DECODER_FAMILIES, ""), about="")
        self.settings.decoders = {"fast-decoder": dict(none, sd15="taesd", sdxl="taesdxl", chroma="taef1"),
                                  "full-decoder": dict(none), "crisp": dict(none, sdxl="crisp-vae.safetensors")}
        self.settings.fast_decoder, self.settings.full_decoder = "fast-decoder", "full-decoder"

    def tiny_decoder_files(self, name):
        for part in ("encoder", "decoder"):
            self.write(os.path.join(self.settings.comfy_models, "vae_approx", f"{name}_{part}.safetensors"), "weights")

    def test_a_picture_is_decoded_by_the_note_s_decoder_else_the_server_s_fast_one(self):
        self.assertEqual(media.decoder_choice(self.settings, None, "sdxl"), (None, None), "no decoder notes: its own")
        self.decoders()
        self.assertEqual(media.decoder_choice(self.settings, None, "sdxl"), (None, None),
                         "the server's own choice, its files missing: the model's own, not a failure")
        self.tiny_decoder_files("taesdxl")
        self.assertEqual(media.decoder_choice(self.settings, None, "sdxl"), ("taesdxl", "fast-decoder"))
        self.assertEqual(media.decoder_choice(self.settings, None, "sdxl", role="full"), (None, "full-decoder"),
                         "the full one, as set up, is the model's own")
        self.assertEqual(media.decoder_choice(self.settings, "Full-Decoder", "sdxl"), (None, "full-decoder"),
                         "a note's own choice, in any case")
        self.assertEqual(media.decoder_choice(self.settings, "crisp", "sdxl"), (None, None),
                         "a decoder a note asked for, without its file: the model's own draws on")
        self.assertEqual(media.decoder_lacking(self.settings, "Crisp", "sdxl"), ["crisp-vae.safetensors"], "and it is said")
        self.assertEqual(media.decoder_lacking(self.settings, "fast-decoder", "auraflow"), [], "decoded by the SDXL line")
        self.assertEqual(media.decoder_lacking(self.settings, "fast-decoder", "sd15"),
                         ["taesd_encoder.safetensors", "taesd_decoder.safetensors"])
        self.assertEqual(media.decoder_lacking(self.settings, None, "sd15"), [], "the server's own choice is not the note's")
        self.write(os.path.join(self.settings.comfy_models, "vae", "crisp-vae.safetensors"), "weights")
        self.assertEqual(media.decoder_choice(self.settings, "crisp", "sdxl"), ("crisp-vae.safetensors", "crisp"))
        self.assertEqual(media.decoder_choice(self.settings, "crisp", "sd15"), (None, "crisp"), "empty for a family: its own")
        with self.assertRaises(media.MediaError) as caught:
            media.decoder_choice(self.settings, "nonesuch", "sdxl")
        self.assertIn("full-decoder", str(caught.exception), "what it could have been")

    def test_auraflow_is_decoded_by_a_decoder_s_sdxl_line_and_again_by_its_own_vae(self):
        self.decoders()
        self.tiny_decoder_files("taesdxl")
        self.assertEqual(media.decoder_choice(self.settings, None, "auraflow"), ("taesdxl", "fast-decoder"))
        for folder, name in (("diffusion_models", "pony-v7-base.safetensors"),
                             ("text_encoders", "pony-v7-text-encoder.fp16.safetensors"),
                             ("vae", "pony-v7-vae.fp16.safetensors")):
            self.write(os.path.join(self.settings.comfy_models, folder, name), "weights")
        latent = os.path.join(self.tmp.name, "kept.latent")
        with open(latent, "wb") as f:
            f.write(b"latent")
        media.redecode(self.settings, {"model": "pony7"}, [(latent, "src.png")], self.job)
        (graph,) = [json.loads(line) for line in open(os.path.join(self.job, "graphs.jsonl"))]
        self.assertEqual(graph["full_vae"]["inputs"]["vae_name"], "pony-v7-vae.fp16.safetensors")
        self.assertNotIn("checkpoint", graph, "a model of three files has no checkpoint to take a decoder from")

    def test_a_drawing_decodes_with_the_chosen_decoder_and_improving_both_ways_with_the_full_one(self):
        self.decoders()
        self.tiny_decoder_files("taesdxl")
        media.generate(self.settings, {"prompt": "a lighthouse", "model": "photo-xl"}, self.job)
        graph = json.load(open(os.path.join(self.job, "graph.json")))
        self.assertEqual(graph["decoder"]["inputs"]["vae_name"], "taesdxl")
        self.assertEqual(graph["decode"]["inputs"]["vae"], ["decoder", 0])
        second = os.path.join(self.tmp.name, "second")
        os.makedirs(second)
        media.generate(self.settings, {"prompt": "a lighthouse", "model": "photo-xl", "decoder": "full-decoder"}, second)
        graph = json.load(open(os.path.join(second, "graph.json")))
        self.assertNotIn("decoder", graph)
        self.assertEqual(graph["decode"]["inputs"]["vae"], ["checkpoint", 2], "the model's own")
        # Fix hands and Finish both encode and decode: with the server's full decoder, a VAE file here.
        self.settings.full_decoder = "crisp"
        self.write(os.path.join(self.settings.comfy_models, "vae", "crisp-vae.safetensors"), "weights")
        source = os.path.join(self.tmp.name, "pic.png")
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        with open(source, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 64, 48, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00")) + chunk(b"IEND", b""))
        third = os.path.join(self.tmp.name, "third")
        os.makedirs(third)
        media.improve(self.settings, {"prompt": "a fox", "model": "photo-xl"}, [source], third, finish=True)
        graphs = [json.loads(line) for line in open(os.path.join(third, "graphs.jsonl"))]
        self.assertEqual(graphs[0]["full_vae"]["inputs"]["vae_name"], "crisp-vae.safetensors")
        self.assertEqual(graphs[0]["encode"]["inputs"]["vae"], ["full_vae", 0], "encoded with it")
        self.assertEqual(graphs[0]["decode"]["inputs"]["vae"], ["full_vae", 0], "and decoded with it")

    def test_a_picture_is_decoded_again_from_its_kept_latent_without_sampling(self):
        self.decoders()
        latent = os.path.join(self.tmp.name, "kept.latent")
        with open(latent, "wb") as f:
            f.write(b"latent of seed 5")
        done = []
        result = media.redecode(self.settings, {"model": "photo-xl"}, [(latent, "src.png")], self.job,
                                on_image=lambda source, new, n: done.append((source, os.path.exists(new), n)))
        self.assertEqual(done, [("src.png", True, 1)])
        (graph,) = [json.loads(line) for line in open(os.path.join(self.job, "graphs.jsonl"))]
        self.assertEqual(graph["latent"]["class_type"], "LoadLatent")
        self.assertNotIn("sampler", graph, "nothing is sampled")
        self.assertEqual(graph["decode"]["inputs"]["vae"], ["checkpoint", 2], "the full decoder as set up: the model's own")
        self.assertEqual(result["spec"]["decoder"], "full-decoder")
        second = os.path.join(self.tmp.name, "second")
        os.makedirs(second)
        self.settings.full_decoder = "crisp"
        self.write(os.path.join(self.settings.comfy_models, "vae", "crisp-vae.safetensors"), "weights")
        media.redecode(self.settings, {"model": "photo-xl"}, [(latent, "src.png")], second)
        (graph,) = [json.loads(line) for line in open(os.path.join(second, "graphs.jsonl"))]
        self.assertEqual(graph["full_vae"]["inputs"]["vae_name"], "crisp-vae.safetensors")
        self.assertNotIn("checkpoint", graph, "no model is loaded for a VAE file")

    @staticmethod
    def d_timing(timings, steps):
        from dispatcher.media_jobs import MediaJobs
        return MediaJobs._timed(timings, steps)


class ComfyErrorTest(unittest.TestCase):
    def test_a_failure_is_said_by_its_node_kind_and_message_without_the_inputs_comfyui_keeps(self):
        messages = [["execution_start", {"prompt_id": "x"}],
                    ["execution_error", {"node_id": "sampler", "node_type": "KSampler",
                                         "exception_type": "torch.OutOfMemoryError",
                                         "exception_message": "CUDA out of memory. Tried to allocate 20.00 MiB",
                                         "current_inputs": {"latent_image": ["0., " * 5000]}}]]
        said = media.comfy_error(messages)
        self.assertEqual(said, "KSampler (sampler): torch.OutOfMemoryError: CUDA out of memory. Tried to allocate "
                               "20.00 MiB")
        self.assertLessEqual(len(media.comfy_error([["execution_interrupted", {"x": "y" * 5000}]])), 800)


if __name__ == "__main__":
    unittest.main()
