#!/usr/bin/env python3
"""Tests for models.py: model notes read, checked and written back, and what the rest
of visor is given from them.

    python3 tests/test_models.py
"""

import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
import models  # noqa: E402
import models_for_testing  # noqa: E402


class ModelsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self.tmp.name, "models")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        os.makedirs(self.folder, exist_ok=True)
        with open(os.path.join(self.folder, name), "w") as f:
            f.write(text)

    def test_a_model_of_several_files_lists_each_and_where_it_comes_from(self):
        model = dict(models.blank("edit"), file="e.safetensors", **{"text encoder": "t.safetensors", "vae": "v.safetensors"})
        text = models.render("e", model)
        self.assertIn("| Text encoder | `t.safetensors` |  |  |\n| VAE | `v.safetensors` |  |  |\n", text, "a slot for each")
        self.assertNotIn("| Fast LoRA |", text, "only the parts the note names")
        row = f"| VAE | `v.safetensors` | https://huggingface.co/x/v.safetensors | {'a' * 64} |"
        filled = text.replace("| VAE | `v.safetensors` |  |  |", row)
        read, problems = models.read(filled)
        self.assertEqual((read["downloads"], problems), ({"vae": ("https://huggingface.co/x/v.safetensors", "a" * 64)}, []))
        self.assertEqual(models.render("e", read), filled, "written back as it was")
        self.assertEqual([(f["what"], os.path.relpath(f["target"], "m"), f["download"]) for f in models.files(read, "m")],
                         [("File", os.path.join("diffusion_models", "e.safetensors"), ""),
                          ("Text encoder", os.path.join("text_encoders", "t.safetensors"), ""),
                          ("VAE", os.path.join("vae", "v.safetensors"), "https://huggingface.co/x/v.safetensors")])

    def test_an_image_model_s_prompt_guide_is_in_its_note_and_its_spec(self):
        model = dict(models.blank("image"), file="p.safetensors", **{"prompt guide": "danbooru tags: 1girl, solo"})
        text = models.render("p", model)
        self.assertIn("\n\n## Prompt guide\n\ndanbooru tags: 1girl, solo\n\n## About\n", text)
        self.assertEqual(models.image_spec(models.read(text)[0])["guide"], "danbooru tags: 1girl, solo")
        empty = models.render("q", dict(models.blank("image"), file="q.safetensors"))
        self.assertIn(f"\n\n## Prompt guide\n\n{models.GUIDE_HINT}\n\n## About\n", empty)
        for text in (empty, empty.replace(models.GUIDE_HINT, ""), empty.replace(models.GUIDE_HINT + "\n\n", "")):
            read, problems = models.read(text)
            self.assertEqual((read["prompt guide"], read["about"], problems), ("", "", []))
            self.assertNotIn("guide", models.image_spec(read))
        self.assertEqual(models.read(empty.replace(models.GUIDE_HINT, models.GUIDE_HINT + "\n\nTags."))[0]["prompt guide"],
                         "Tags.", "written below the hint")

    def test_a_prompt_guide_of_any_shape_is_kept_whole_and_an_older_note_s_line_moves_to_the_section(self):
        guides = ["Use tags.", "Order: subject, light. Example: \"1girl, solo\", then `masterpiece`: always",
                  "Use tags.\nThen the setting.\nThen the light.", "Use tags.\n\nThen the setting.",
                  "- subject first\n  - a hat\n- then the light", "> Use tags.\n> Then the light.",
                  "Use tags.\nExample: 1girl, solo\nTrigger: none", "- [ ] tags\n- [x] sentences"]
        in_the_section = ["Use tags.\n\n## Order\n\n1. Subject\n\n### Light\n\nLast.\n\n| a | b |\n|---|---|\n| 1 | 2 |",
                          "Use tags.\nNegative: never here\nSize: small", "Prompt guide: as I wrote it"]
        for kind, spec in (("image", models.image_spec), ("edit", models.edit_spec), ("video", models.video_spec)):
            model = dict(models.blank(kind), file="m.safetensors", about="Good.", family=models.blank(kind)["family"])
            if kind == "edit":
                model.update({"family": "instruct-pix2pix"})
            for guide in guides + in_the_section:
                written = models.render("m", dict(model, **{"prompt guide": guide}), "yes")
                read, problems = models.read(written)
                self.assertEqual((spec(read)["guide"], read["about"], read["unused"], problems), (guide, "Good.", [], []))
                self.assertEqual(models.render("m", read, "yes"), written)
            for guide in guides:
                for gap in (" ", "\n"):  # begun on the line, and under it
                    section = f"## Prompt guide\n\n{models.GUIDE_HINT}\n\n"
                    for without in ("", section):  # a note visor has not written back since, and one it has
                        older = models.render("m", model, "yes").replace(section, without)
                        older = older.replace("\nDownload:", f"\nPrompt guide:{gap}{guide}\nDownload:", 1)
                        read, problems = models.read(older)
                        self.assertEqual((read["prompt guide"], read["unused"], problems), (guide, [], []), older[:600])
                        self.assertEqual(models.render("m", read, "yes"),
                                         models.render("m", dict(model, **{"prompt guide": guide}), "yes"))
        both = models.render("m", dict(model, **{"prompt guide": "Tags."})).replace("\nDownload:", "\nPrompt guide: Prose.\nDownload:", 1)
        read, _ = models.read(both)
        self.assertEqual((read["prompt guide"], read["unused"]), ("Tags.", ["Prompt guide: Prose."]), "the section stands")
        about = "It writes.\n\n## Prompt guide\n\nMine.\n\n## Downloads\n\nMine too."
        model = dict(models.blank("language"), modelfile="FROM qwen3:8b", about=about)
        self.assertEqual(models.read(models.render("w", model)), (model, []), "a language model's About is its owner's")

    def test_a_model_s_on_off_lines_are_boxes_and_older_notes_are_written_so(self):
        text = models.render("fox", models.read("Kind: image\nFile: fox.safetensors\nFast: yes\nFetch: no\n")[0])
        self.assertIn("\n\n- [x] Fast (", text)
        self.assertIn("\n- [ ] Fetch (", text)
        self.assertNotIn("Fast: yes", text)
        model, problems = models.read(text)
        self.assertEqual((model["fast"], model["fetch"], model["v-pred"], problems), ("yes", "no", "no", []))
        self.assertEqual(models.render("fox", model), text)

    def test_a_note_written_back_reads_as_it_was(self):
        for kind, table in (("language", models_for_testing.LANGUAGE), ("image", models_for_testing.IMAGE)):
            for name, settings_ in table.items():
                model = models_for_testing.note(kind, settings_)
                text = models.render(name, model, found="yes")
                read, problems = models.read(text)
                if kind == "language":  # the note has the levels and the tick; which is Ollama's default, only visor remembers
                    self.assertEqual(read["levels"].get("names"), model["levels"].get("names"), name)
                    read, model = (dict(each, levels={}, boxes=[]) for each in (read, model))
                self.assertEqual((read, problems), (model, []), name)
                self.assertIn("\nOn this server: yes\n", text)

    def test_each_kind_s_note_has_its_guide_folded_away_and_read_past(self):
        for kind in models.KINDS:
            model = models.blank(kind)
            text = models.render("m", model)
            self.assertFalse(text.startswith("#"), "no heading: the name is the file's")
            self.assertIn(f"model's note works\n> **A", text, kind)
            guide = text[text.index("> [!guide]-"):models.SECTION.search(text).start()]
            self.assertTrue(all(line.startswith(">") for line in guide.strip().splitlines()), "all of it folded")
            for name, _ in models.LINES[kind]:
                self.assertIn(f"`{name}", guide, f"{kind}'s guide explains {name}")
            read, _ = models.read(text)
            self.assertEqual(read["unused"], [], "nothing in the guide is taken for a setting")

    def test_every_kind_s_note_has_a_fetch_and_a_delete_box(self):
        for kind in models.KINDS:
            self.assertIn(kind, models.FILE_KINDS + models.OLLAMA_KINDS, "one of the two ways visor fetches and deletes")
            written = models.render("m", models.blank(kind))
            for box in ("Fetch", "Delete"):
                self.assertRegex(written, rf"(?m)^- \[[ x]\] {box} \(", f"a {kind} model's {box}")
                wrong = models.read(f"Kind: {kind}\n{box}: perhaps\n")[1]
                self.assertIn(f"`{box}: perhaps` must be yes or no.", wrong, kind)
            self.assertIn("- [ ] Delete (", written, "never ticked but by the owner")

    def test_a_recipe_s_system_line_is_said_to_have_no_effect(self):
        model = dict(models.blank("language"), modelfile="FROM qwen3:8b\nSYSTEM You are terse.")
        text = models.render("coder", model)
        self.assertTrue(text.startswith("> [!warning] The recipe's `SYSTEM` line has no effect\n"))
        self.assertEqual(models.read(text), (model, []), "a warning, not a problem: the model is still offered")
        self.assertNotIn("[!warning]", models.render("coder", dict(model, modelfile="FROM qwen3:8b")))

    def test_a_language_model_is_known_to_ollama_by_its_note_s_name_and_an_older_ollama_line_is_its_recipe(self):
        self.write("coder.md", "Kind: language\nOllama: qwen3:14b\nThinks: yes\n")
        self.write("tuned.md", "Kind: language\nOllama: old-name\n\n## Modelfile\n\n```\nFROM qwen3:8b\n```\n")
        found = models.load(self.folder)
        coder, tuned = found["coder"][0], found["tuned"][0]
        self.assertEqual((coder["ollama"], coder["modelfile"], found["coder"][1]), ("coder", "FROM qwen3:14b", []))
        self.assertEqual((tuned["ollama"], tuned["modelfile"]), ("tuned", "FROM qwen3:8b"), "the recipe it had stays")
        written = models.render("coder", coder)
        self.assertNotIn("Ollama:", written.split("> [!guide]")[0], "the line is gone, its model now the recipe")
        self.assertIn("## Modelfile\n\n```\nFROM qwen3:14b\n```", written)
        self.assertEqual(models.named_in_ollama(found), {"coder:latest", "qwen3:14b", "tuned:latest", "qwen3:8b"})

    def test_a_note_in_the_owner_s_own_words_is_read(self):
        self.write("sketchy.md", "Kind: image\nFile: sketchy.safetensors\nFamily: sd15\nSteps: 20\n\n## About\n\nPencil.\n")
        found = models.load(self.folder)
        model, problems, _ = found["sketchy"]
        self.assertEqual((model["kind"], model["file"], model["steps"], model["about"], problems),
                         ("image", "sketchy.safetensors", "20", "Pencil.", []))
        specs, default = models.images(found)
        self.assertEqual(specs["sketchy"], {"file": "sketchy.safetensors", "kind": "sd15", "about": "Pencil.", "steps": 20})
        self.assertIsNone(default, "with none marked, there is no default: visor never picks one itself")

    def test_what_is_wrong_with_a_note_is_said_and_the_model_is_not_offered(self):
        self.write("a.md", "Kind: image\nFile: a.ckpt\nFamily: sd3\nSteps: lots\n")
        self.write("b.md", "Kind: language\n")
        self.write("c.md", "Kind: spaceship\n")
        self.write("bad name.md", "Kind: language\nOllama: x\n")
        found = models.load(self.folder)
        self.assertIn("`File:` must be a .safetensors file: the older formats can run code when loaded.", found["a"][1])
        self.assertIn("`Family: sd3` is not one visor can draw with: use sd15, sdxl, chroma, auraflow, anima, moss.", found["a"][1])
        self.assertIn("`Steps: lots` is not a whole number.", found["a"][1])
        self.assertIn("its recipe has no `FROM` line", found["b"][1][0])
        self.assertIsNone(found["c"][0])
        self.assertIsNone(found["bad name"][0])
        self.assertEqual((models.images(found), models.languages(found)), (({}, None), {}))
        text = models.render("a", found["a"][0], problems=found["a"][1])
        self.assertIn("> [!warning] Visor cannot use this model until this is fixed", text)

    def test_the_default_is_the_one_marked_so(self):
        models_for_testing.write_notes(self.folder)
        specs, default = models.images(models.load(self.folder))
        self.assertEqual(default, "realistic-vision")
        self.assertEqual(specs["anime-xl"]["prefix"], "best quality, ")
        self.assertEqual((specs["realistic-vision"]["width"], specs["realistic-vision"]["height"]), (512, 768))
        self.assertTrue(specs["anime-vpred"]["vpred"])

    def test_the_files_an_image_model_needs_are_looked_for_where_comfyui_keeps_them(self):
        spec = models.image_spec(models_for_testing.note("image", models_for_testing.IMAGE["chroma"]))
        comfy = os.path.join(self.tmp.name, "comfy")
        self.assertEqual(len(models.on_disk(spec, comfy)), 3)
        for folder, name in (("diffusion_models", "Chroma1-HD.safetensors"), ("text_encoders", "t5xxl_fp8_e4m3fn.safetensors"),
                             ("vae", "ae.safetensors")):
            os.makedirs(os.path.join(comfy, folder), exist_ok=True)
            open(os.path.join(comfy, folder, name), "w").close()
        self.assertEqual(models.on_disk(spec, comfy), [])

    def test_an_auraflow_model_is_three_files_and_is_known_by_its_weights(self):
        spec = models.image_spec(models_for_testing.note("image", models_for_testing.IMAGE["pony7"]))
        comfy = os.path.join(self.tmp.name, "comfy")
        self.assertEqual([os.path.relpath(p, comfy) for p in models.on_disk(spec, comfy)],
                         ["diffusion_models/pony-v7-base.safetensors", "text_encoders/pony-v7-text-encoder.fp16.safetensors",
                          "vae/pony-v7-vae.fp16.safetensors"])
        self.write("bare.md", "Kind: image\nFile: pony.safetensors\nFamily: auraflow\n")
        found = models.load(self.folder)
        self.assertIn("a auraflow model needs its `Text encoder:` and `VAE:` files named too.", found["bare"][1])
        path = os.path.join(self.tmp.name, "pony.safetensors")
        table = json.dumps({"model.double_layers.0.attn.w1q.weight": {"dtype": "F16", "shape": [1], "data_offsets": [0, 2]}})
        with open(path, "wb") as f:
            f.write(len(table).to_bytes(8, "little") + table.encode() + b"\0\0")
        self.assertEqual(models.guess("diffusion_models", path), ("image", "auraflow", "from the names inside the file"))
        self.assertEqual(models.decoder_family("auraflow"), "sdxl", "drawn in SDXL's latent space")
        for weight, family in (("net.llm_adapter.blocks.0.cross_attn.q_proj.weight", "anima"),
                               ("shared_block_modulation.weight", "moss")):
            table = json.dumps({weight: {"dtype": "F16", "shape": [1], "data_offsets": [0, 2]}})
            with open(path, "wb") as f:
                f.write(len(table).to_bytes(8, "little") + table.encode() + b"\0\0")
            self.assertEqual(models.guess("diffusion_models", path)[:2], ("image", family))

    def test_the_harness_settings_list_the_language_models_in_the_notes(self):
        models_for_testing.write_notes(self.folder)
        out = os.path.join(self.tmp.name, "harness")
        models.harness_settings(models.languages(models.load(self.folder)), HERE, out)
        pi = json.load(open(os.path.join(out, "pi", "models.json")))["providers"]["ollama"]["models"]
        self.assertEqual([m["id"] for m in pi], ["official", "second", "writer"])
        writer = pi[2]
        self.assertEqual((writer["compat"]["supportsReasoningEffort"], writer["reasoning"], writer["thinkingLevelMap"]),
                         (True, True, {"off": "none", "high": "high"}))
        self.assertFalse([m for m in pi if "contextWindow" in m or "maxTokens" in m], "visor-run.sh adds the run's own")
        self.assertNotIn("reasoning", pi[0])

    def test_a_level_pi_has_no_name_for_goes_by_one_it_has(self):
        def mapped(level, *names):
            model = dict(models.blank("language"), ollama="m", thinking=level, levels={"names": ["off", *names]})
            out = os.path.join(self.tmp.name, "harness")
            models.harness_settings({"m": model}, HERE, out)
            return json.load(open(os.path.join(out, "pi", "models.json")))["providers"]["ollama"]["models"][0].get("thinkingLevelMap")
        self.assertEqual(mapped("xhigh", "low", "xhigh"), {"off": "none", "xhigh": "xhigh"})
        self.assertEqual(mapped("on", "on"), {"off": "none", "medium": "medium"})
        self.assertEqual(mapped("ultra", "ultra"), {"off": "none", "medium": "ultra"})
        self.assertEqual(mapped("off", "on"), {"off": "none"})
        self.assertIsNone(mapped("off"), "it cannot think, so it is never told anything of it")

    def test_the_levels_are_those_ollama_reports_with_its_default(self):
        self.assertEqual(models.levels_of({"values": [False, "low", "high", "xhigh"], "default": "high"}, ["thinking"]),
                         {"names": ["off", "low", "high", "xhigh"], "default": "high", "reported": True})
        self.assertEqual(models.levels_of({"values": [False, True], "default": True}, ["thinking"]),
                         {"names": ["off", "on"], "default": "on", "reported": True})
        self.assertEqual(models.levels_of({"values": ["low", "medium", "high"], "default": "medium"}, [])["names"],
                         ["low", "medium", "high"], "one that cannot be switched off has no such box")
        self.assertEqual(models.levels_of(None, ["completion", "thinking"]),
                         {"names": ["off", "on"], "default": "on", "reported": False})
        self.assertEqual(models.levels_of(None, ["completion"])["names"], ["off"])
        self.assertEqual(models.levels_of(None, None), {}, "it did not answer: nothing is known")

    def test_the_thinking_boxes_start_at_the_model_s_default_and_keep_the_tick(self):
        levels = models.levels_of({"values": [False, "low", "high", "xhigh"], "default": "high"}, ["thinking"])
        model = dict(models.blank("language"), modelfile="FROM m:1", boxes=[])
        self.assertNotIn("Thinking\n", models.render("m", model).split("> [!guide]")[0], "nothing to choose from yet")
        models.settle_thinking(model, [], levels)
        text = models.render("m", model)
        self.assertIn("Thinking\n- [ ] off\n- [ ] low\n- [x] high (the model's own default)\n- [ ] xhigh\n\n- [ ] Fetch", text)
        def after(text, standing="high", levels=levels):
            read, problems = models.read(text)
            self.assertEqual((problems, read["unused"]), ([], []))
            models.settle_thinking(read, read["boxes"], levels, standing)
            return read["thinking"]
        self.assertEqual(after(text), "high")
        self.assertEqual(after(text.replace("- [ ] low", "- [x] low")), "low", "of two ticks, the newer")
        self.assertEqual(after(text.replace("- [x] high", "- [ ] high")), "high", "none ticked: as it was")
        self.assertEqual(after("Kind: language\nThinking: xhigh\n\n## Modelfile\n\nFROM m:1\n"), "xhigh", "typed as a line")
        self.assertEqual(after(text.replace("- [ ] low", "- [x] low"), "high", models.levels_of(None, ["thinking"])), "on",
                         "another recipe, with other levels: its default")

    def test_the_boxes_say_why_there_is_little_to_choose_from(self):
        model = dict(models.blank("language"), modelfile="FROM m:1")
        models.settle_thinking(model, [], models.levels_of(None, ["thinking"]))
        self.assertIn("Thinking\n- [ ] off\n- [x] on (the model's own default; Ollama names no levels for this recipe, which has no "
                      "`RENDERER` line)\n", models.render("m", model))
        models.settle_thinking(model, [], models.levels_of(None, []))
        self.assertIn("Thinking\n- [x] off (this model cannot think)\n", models.render("m", model))

    def test_what_ollama_is_told_of_thinking(self):
        def told(level, *names, allowed=True):
            return models.think({"thinking": level, "levels": {"names": names}}, allowed)
        self.assertEqual(told("high", "off", "high"), "high")
        self.assertIs(told("on", "off", "on"), True)
        self.assertIs(told("off", "off", "on"), False)
        self.assertIs(told("high", "off", "high", allowed=False), False)
        self.assertIsNone(told("off", "off"), "it cannot think")
        self.assertIsNone(models.think({}), "its levels are not known")

    def test_an_older_note_s_thinks_and_cap_give_way_to_the_boxes(self):
        model, problems = models.read("Kind: language\nMax tokens: 8192\n\n- [x] Thinks (it can think)\n- [x] Fetch\n\n"
                                      "## Modelfile\n\nFROM m:1\n")
        self.assertEqual((problems, model["unused"], model["fetch"]), ([], [], "yes"))
        self.assertEqual(models.read("Kind: language\nThinks: yes\nMax tokens: 32000\n")[0]["unused"], ["Max tokens: 32000"],
                         "a cap the owner chose is not lost without a word")

    def test_a_line_visor_does_not_read_is_kept_and_marked_unused(self):
        text = "Kind: language\nOllama: official\nContext: 32768\nMax tokens: 8192\n"
        model, problems = models.read(text)
        self.assertEqual((problems, model["unused"]), ([], ["Context: 32768"]))
        written = models.render("official", model)
        self.assertIn("Kind: language\nUNUSED Context: 32768\n", written)
        again, _ = models.read(written)
        self.assertEqual(models.render("official", again), written, "and it stays so")

    def test_nothing_the_owner_wrote_among_a_note_s_settings_is_lost(self):
        text = models.render("m", dict(models.blank("image"), file="m.safetensors", size="512x768"), "yes", ["broken\nin two"])
        lines = [("Kind: image\n", "Found on a forum.\n\nKind: image\n"), ("\nSteps:", "\nMind the steps.\nSteps: 9\nSteps:"),
                 ("\nSampler:", "\nExample: a fox\n- euler is best\n\nSampler:"), ("\nSize:", "\nTrigger: ohwx\nSize:"),
                 ("\nOn this server: yes\n", "\n## Mine\nOn this server: yes\nA line of mine.\n"),
                 ("\n## Prompt guide", "\n> [!note] Mine\n> too\n\n## Prompt guide")]
        for old, new in lines:
            self.assertEqual(text.count(old), 1, old)
            text = text.replace(old, new)
        model, problems = models.read(text)
        kept = ["Found on a forum.", "Mind the steps.", "Steps: 9", "Example: a fox", "- euler is best", "Trigger: ohwx",
                "## Mine", "A line of mine.", "> [!note] Mine", "> too"]
        self.assertEqual((model["unused"], problems, model["steps"], model["size"]), (kept, [], "", "512x768"))
        written = models.render("m", model, "yes")
        self.assertIn("\nSHA-256:\n" + "".join(f"UNUSED {line}\n" for line in kept) + "\n- [ ] Fast (", written)
        for again in (written, models.render("m", model, "a reason\nof two lines", ["broken\nin two"])):
            self.assertEqual(models.read(again), (model, []), "and it stays so, with nothing of visor's own taken for it")

    def test_a_decoder_note_names_a_tiny_decoder_or_a_vae_for_each_family_and_leaves_the_rest_to_the_model(self):
        self.write("crisp.md", "Kind: decoder\nSD15:\nSDXL: crisp-vae.safetensors\nChroma: TAEF1\n")
        self.write("bad.md", "Kind: decoder\nSDXL: ../elsewhere.ckpt\n")
        found = models.load(self.folder)
        self.assertEqual(found["crisp"][1], [])
        self.assertIn("`SDXL: ../elsewhere.ckpt`", found["bad"][1][0])
        self.assertEqual(models.decoders(found), {"crisp": {"sd15": "", "sdxl": "crisp-vae.safetensors", "chroma": "TAEF1", "anima": "", "moss": "",
                                                             "about": found["crisp"][0]["about"]}},
                         "only the usable ones, each family's name as written")
        written = models.render("crisp", found["crisp"][0])
        self.assertIn("- [x] Fetch (", written, "its files are small, so its Fetch is ticked until its owner unticks it")
        self.assertEqual(models.read(written.replace("- [x] Fetch", "- [ ] Fetch"))[0]["fetch"], "no")
        self.assertEqual(models.read(written)[0]["sdxl"], "crisp-vae.safetensors")

    def test_the_files_a_decoder_needs_are_the_tiny_one_s_encoder_and_decoder_or_the_vae(self):
        decoder = {"sd15": "", "sdxl": "taesdxl", "chroma": "Crisp.safetensors"}
        here = os.path.join(self.tmp.name, "comfy")
        self.assertEqual(models.decoder_missing(decoder, "sd15", here), [], "empty: the model's own needs nothing")
        self.assertEqual([os.path.basename(p) for p in models.decoder_missing(decoder, "sdxl", here)],
                         ["taesdxl_encoder.safetensors", "taesdxl_decoder.safetensors"],
                         "ComfyUI offers a tiny decoder only when it has both, for an edit and a picture alike")
        os.makedirs(os.path.join(here, "vae_approx"))
        with open(os.path.join(here, "vae_approx", "taesdxl_decoder.pth"), "w"):
            pass
        self.assertEqual([os.path.basename(p) for p in models.decoder_missing(decoder, "sdxl", here)],
                         ["taesdxl_encoder.safetensors"], "either format counts")
        self.assertEqual(models.decoder_missing(decoder, "chroma", here), [os.path.join(here, "vae", "Crisp.safetensors")])

    def test_a_decoder_s_note_lists_its_files_and_where_visor_knows_they_come_from(self):
        older = "Kind: decoder\nSD15:\nSDXL: taesdxl\nChroma: crisp.safetensors\n\nOn this server: yes\n\n## About\n\nMine.\n"
        model, problems = models.read(older)
        self.assertEqual((problems, model["fetch"], model["delete"]), ([], "yes", "no"), "a note from before decoders had the boxes")
        written = models.render("d", model)
        address, sha = models.APPROX_FILES["taesdxl_encoder"]
        self.assertIn(f"| SDXL encoder | `taesdxl_encoder.safetensors` | {address} | {sha} |", written)
        self.assertIn("| Chroma | `crisp.safetensors` |  |  |", written, "a slot for the one visor does not know")
        self.assertNotIn("| SD15", written, "the model's own decoder needs no file")
        again = models.read(written)[0]
        self.assertEqual(models.render("d", again), written, "written back as it was")
        mine = written.replace(address, "https://huggingface.co/me/mirror.safetensors")
        here = os.path.join(self.tmp.name, "comfy")
        self.assertEqual([(f["what"], os.path.relpath(f["target"], here), f["download"]) for f in models.files(models.read(mine)[0], here)],
                         [("SDXL encoder", os.path.join("vae_approx", "taesdxl_encoder.safetensors"), "https://huggingface.co/me/mirror.safetensors"),
                          ("SDXL decoder", os.path.join("vae_approx", "taesdxl_decoder.safetensors"), models.APPROX_FILES["taesdxl_decoder"][0]),
                          ("Chroma", os.path.join("vae", "crisp.safetensors"), "")], "the owner's own address stands")
        for item in models.files(again, here)[:2]:
            self.assertIsNone(__import__("fetch").problem(item), item["file"])

    def test_an_upscaler_is_a_file_with_the_size_it_brings_a_picture_to(self):
        crisp, problems = models.read("Kind: upscaler\nFile: 4x-crisp.safetensors\nScale: 2\n")
        self.assertEqual(problems, [])
        soft, _ = models.read("Kind: upscaler\nFile: 2x-soft.safetensors\n")
        found = {"crisp": (crisp, [], "crisp.md"), "soft": (soft, [], "soft.md")}
        specs = {"crisp": {"file": "4x-crisp.safetensors", "scale": 2.0}, "soft": {"file": "2x-soft.safetensors", "scale": None}}
        self.assertEqual(models.upscalers(found), (specs, None), "two, and neither marked")
        self.assertEqual(models.upscalers({"soft": found["soft"]})[1], "soft", "the only one there is")
        soft["default"] = "yes"
        self.assertEqual(models.upscalers(found)[1], "soft")
        self.assertEqual(models.target(crisp, "here"), os.path.join("here", "upscale_models", "4x-crisp.safetensors"))
        for text, said in (("File: a.pth", ".safetensors"), ("Scale: 2", "`File:` is empty"), ("File: a.safetensors\nScale: 20", "cale")):
            problems = models.read("Kind: upscaler\n" + text + "\n")[1]
            self.assertTrue(problems and said in problems[0], (text, problems))

    def test_the_starter_notes_are_valid_and_name_nothing_personal(self):
        found = models.load(os.path.join(HERE, "examples", "models"))
        self.assertTrue(found)
        for name, (model, problems, _) in found.items():
            self.assertEqual(problems, [], name)
            with open(os.path.join(HERE, "examples", "models", name + ".md")) as f:
                self.assertEqual(f.read(), models.render(name, model, guide=False),
                                 f"{name} is in the form visor writes, but for the guide visor adds to it")
        self.assertEqual(models.images(found)[1], "dreamshaper")
        # One of each kind, small enough for a modest machine, each fetchable from its note.
        self.assertEqual(sorted(m["kind"] for m, _, _ in found.values()), ["decoder", "decoder", "edit", "image", "language", "upscaler", "video", "vision"])
        self.assertEqual(models.edits(found)[1], "pix2pix")
        seer, looker = models.vision(found)
        self.assertEqual((seer, looker["ollama"]), ("looker", "looker"), "its name in Ollama is its note's")
        self.assertEqual(models.recipe_from(found["looker"][0]), "qwen2.5vl:3b")
        for name in ("dreamshaper", "pix2pix", "yandere-neo"):
            self.assertIsNone(__import__("fetch").problem(found[name][0]), name)
            self.assertEqual(found[name][0]["fetch"], "no", "nothing large downloads without the owner's say")


if __name__ == "__main__":
    unittest.main()
