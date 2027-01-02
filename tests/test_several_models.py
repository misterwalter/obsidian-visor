#!/usr/bin/env python3
"""Tests for a drawing note with several models ticked, and for its prompt rewritten for each
(dispatcher/several_models.py), with stand-ins for ComfyUI and the Prompt writer.

    python3 tests/test_several_models.py
"""

import json
import os
import re
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))
import dispatch  # noqa: E402
import media  # noqa: E402
import models_for_testing  # noqa: E402
import test_dispatch  # noqa: E402

MODELS = os.path.join("models", "{}.md")


def link(name):
    return f"[[models/{name}|{name}]]"


def boxes(*ticked, of=("anime-xl", "chroma", "photo-xl", "realistic-vision")):
    return "Model:\n" + "".join(f"- [{'x' if n in ticked else ' '}] {link(n)}\n" for n in of) + "\n"


class SeveralModelsTest(unittest.TestCase):
    """On the dispatcher the tests of test_dispatch.py set up, borrowed without its tests."""
    maxDiff = None

    def run_note(self, text, name="pic.md", hook=None, fails=()):
        """A note run with stand-ins that work out the real spec of what they are asked. self.asked: each model's go, as
        {"model", "prompt", "seed", "count", ...}. hook(model, n) after the nth thing a model makes; fails: models that
        fail after their first."""
        self.asked, self.improved, self.treated, self.statuses = [], [], [], []
        def make(spec_of, known, options, job, on_made, count=None, kept=None):
            spec = spec_of(options, *known)
            self.asked.append(dict(options, model=spec["name"], spec=spec, job=job))
            made = []
            for n in range(1, (count or spec["count"]) + 1):
                made.append(self.made(job, f"{spec['name']}-{n}.{'mp4' if spec_of is media.video_spec else 'png'}"))
                on_made(made[-1], spec["seed"] + n - 1, n)
                if hook:
                    hook(spec["name"], n)
                if media.stopped(job):
                    raise media.Stopped("stopped")
                if spec["name"] in fails:
                    raise media.MediaError("ComfyUI failed: KSampler (3): OutOfMemory")
            return {"files": made, "spec": spec, "seeds": [spec["seed"] + i for i in range(len(made))]}
        def generate(settings, options, job, on_image=None, **_):
            result = make(media.image_spec, (settings.image_models, settings.default_image), options, job, on_image)
            result["spec"]["decoder"] = options.get("decoder")
            return result
        def video(settings, options, job, start=None, on_video=None, **_):
            return make(media.video_spec, (settings.video_models, settings.default_video), options, job, on_video)
        def edit(settings, options, pictures, job, on_image=None, each=None, plan=None, **_):
            planned = []
            while plan and (this := plan(len(planned) + 1)) is not None:
                planned.append(this[0])
            result = make(media.edit_spec, (settings.edit_models, settings.default_edit),
                          dict(options, prompt=planned[0]) if plan else options, job, on_image, count=len(planned))
            self.asked[-1]["planned"] = planned
            return result
        def improve(settings, options, images, job, hands=False, finish=False, latents=None, on_image=None, upscale=False,
                    upscalers=(), **_):
            self.improved.append((options["model"], [os.path.basename(i) for i in images], options["prompt"]))
            self.treated.append((hands, finish, upscale, [u["name"] for u in upscalers]))
            self.statuses += re.findall(r"image job, .*?one after another", self.read("", "STATUS.md"))
            for n, image in enumerate(images, start=1):
                on_image(image, self.made(job, f"improved{n}.png"), "finished", n)
        with mock.patch.multiple(media, generate=generate, video=video, edit=edit, improve=improve):
            self.note("inbox", name, text)
            self.clock += 1000
            self.d.once()
        return self.read("output", name)

    def drew(self):
        return [asked["model"] for asked in self.asked]

    def give_guide(self, model, guide):
        path = os.path.join(self.tasks, MODELS.format(model))
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(dispatch.models.GUIDE_HINT, text)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(dispatch.models.GUIDE_HINT, guide))
        self.d.load_models()

    def benchmarked(self, model, seconds, kind="image", version="fast", stamp="2026-12-01 1000"):
        self.d._bench_records()[f"text to {kind}/{model} {stamp}"] = {
            "kind": kind, "model": model, "stamp": stamp, "pictures": {f"cat|{version}": [{"seed": 1, "seconds": seconds}]},
            "rewrites": {}, "improved": {}, "failed": {}}

    # ── One after another ──

    def test_each_ticked_model_makes_the_count_from_the_same_seed_under_a_heading_of_its_own(self):
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl") + "Count: 3\n")
        self.assertEqual(self.drew(), ["anime-xl", "photo-xl"])
        self.assertEqual({asked["count"] for asked in self.asked}, {"3"})
        first = int(self.asked[0]["seed"])
        self.assertEqual({asked["seed"] for asked in self.asked}, {str(first)})
        reply = note.split("## Images, ")[1]
        self.assertIn("2 models, one after another, each from the same seed · took 0 minutes\n\n### anime-xl\n\n", reply)
        anime, photo = reply.split("### anime-xl\n\n")[1].split("### photo-xl\n\n")
        for model, part, start in (("anime-xl", anime, 1), ("photo-xl", photo, 4)):
            self.assertTrue(part.startswith(f"{link(model)} · 1024×1024 · 8 steps with DMD2 · 3 images, seeds {first} to "
                                            f"{first + 2} · took 0 minutes"), part)
            for n in range(3):
                self.assertIn(f"![[pic image {start + n}.png]] seed {first + n} · {link(model)}", part)
        self.assertNotIn("default", reply)
        log = open(os.path.join(self.tasks, "logs", "pic - image.md")).read()
        self.assertIn(f"Model 1 of 2: {link('anime-xl')}\n", log)
        self.assertIn(f"Model 2 of 2: {link('photo-xl')}\n", log)
        self.assertEqual(os.listdir(self.d.media.work), [], "nothing left behind")

    def test_one_model_replies_as_it_always_did(self):
        note = self.run_note("Image: a fox\nModel: anime-xl\n")
        self.assertRegex(note, r"## Images, [-0-9: ]+\n\n\[\[models/anime-xl\|anime-xl\]\] · 1024×1024")
        self.assertNotIn("###", note)

    def test_the_seed_the_note_gives_is_every_model_s(self):
        self.run_note("Image: a fox\nModel: photo-xl, anime-xl\nSeed: 41\n")
        self.assertEqual([(a["model"], a["seed"]) for a in self.asked], [("anime-xl", "41"), ("photo-xl", "41")])

    def test_status_says_which_model_is_at_work_and_how_much_it_made(self):
        said = []
        def hook(model, n):
            said.append(re.search(r"image job, [^,]+, [^:]+: \d+ made", self.read("", "STATUS.md")).group(0))
        self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl") + "Count: 2\n", hook=hook)
        self.assertEqual(said, [f"image job, model {m} of 2, {link(name)}: {n} made"
                                for m, name in ((1, "anime-xl"), (2, "photo-xl")) for n in (1, 2)])
        self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl") + "- [x] Finish\n", name="b.md")
        self.assertEqual(self.statuses, [f"image job, model {m} of 2, {link(name)}: finished: 1 image, one after another"
                                         for m, name in ((1, "anime-xl"), (2, "photo-xl"))], "while it improves them too")

    def test_a_model_that_fails_is_said_in_its_place_and_the_next_goes_on(self):
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl") + "Count: 3\n", fails=("anime-xl",))
        self.assertEqual(self.drew(), ["anime-xl", "photo-xl"])
        self.assertNotIn("Visor could not", note)
        self.assertIn(" · 1 failed\n", note)
        anime, photo = note.split("### anime-xl\n\n")[1].split("### photo-xl\n\n")
        self.assertTrue(anime.startswith("**It failed:** ComfyUI failed: KSampler (3): OutOfMemory\n\nWhat it made before then:"
                                         "\n\n![[pic image 1.png]] seed "), anime)
        self.assertEqual(photo.count("![[pic image"), 3)

    def test_a_note_whose_every_model_failed_comes_back_with_what_was_made(self):
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl"), fails=("anime-xl", "photo-xl"))
        self.assertIn("Visor could not draw this: ComfyUI failed: KSampler (3): OutOfMemory", note, "the same reason, said once")
        made = note.split("## Made before it was cut off")[1]
        self.assertIn(link("anime-xl"), made)
        self.assertIn(link("photo-xl"), made)
        note = self.run_note("Image: a fox\nModel: nonesuch, anime-xl\n", name="b.md", fails=("anime-xl",))
        self.assertIn("every model failed.", note)
        self.assertIn("nonesuch: `Model: nonesuch` is not an image model visor knows", note)
        self.assertIn(f"{link('anime-xl')}: ComfyUI failed", note)

    def test_a_name_visor_does_not_know_does_not_keep_the_others_from_drawing(self):
        note = self.run_note("Image: a fox\nModel: nonesuch, anime-xl\n")
        self.assertEqual(self.drew(), ["anime-xl"])
        self.assertIn("### nonesuch\n\n**It failed:** `Model: nonesuch` is not an image model visor knows", note)

    def test_models_ticked_and_unticked_while_it_runs_count_from_the_next_on(self):
        def hook(model, n):
            if model == "anime-xl":
                path = os.path.join(self.d.folder("working"), "pic.md")
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                text = text.replace(f"- [x] {link('photo-xl')}", f"- [ ] {link('photo-xl')}").replace(
                    f"- [ ] {link('realistic-vision')}", f"- [x] {link('realistic-vision')}")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl"), hook=hook)
        self.assertNotIn("default", note.split("## Images")[1])
        self.assertEqual(self.drew(), ["anime-xl", "realistic-vision"])
        self.assertEqual(self.asked[0]["seed"], self.asked[1]["seed"])
        self.assertIn(f"Unticked while this ran, so not used: {link('photo-xl')}.", note)

    def test_a_model_ticked_beside_the_default_the_note_left_to_visor_is_not_called_the_default(self):
        def hook(model, n):
            path = os.path.join(self.d.folder("working"), "pic.md")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            with open(path, "w", encoding="utf-8") as f:
                f.write(text.replace(f"- [ ] {link('photo-xl')}", f"- [x] {link('photo-xl')}"))
        note = self.run_note("Image: a fox\n", hook=hook)
        self.assertEqual(self.drew(), ["realistic-vision", "photo-xl"])
        self.assertEqual(note.count("(the default image model: the note named none)"), 1)

    def test_a_job_cancelled_in_its_second_model_shows_what_both_made_and_starts_no_third(self):
        self.d.watch_every = 0.05
        def hook(model, n):
            if model == "photo-xl":
                self.cancelled()
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl", "realistic-vision"), hook=hook)
        self.assertEqual(self.drew(), ["anime-xl", "photo-xl"])
        self.assertIn("The image job was cancelled in `STATUS.md`.", note)
        self.assertIn(f"![[pic image 1.png]] seed {self.asked[0]['seed']} · {link('anime-xl')}\n- [ ] Finish this\n\n"
                      f"![[pic image 2.png]] seed {self.asked[0]['seed']} · {link('photo-xl')}", note)

    def test_two_models_where_one_is_meant_come_back_asked_about(self):
        self.character("Mara", "A ferry pilot.")
        for name, top in (("t.md", "Train: Mara\n"), ("s.md", "Scene image: a quay\n")):
            note = self.run_note(top + boxes("anime-xl", "photo-xl"), name=name)
            self.assertIn("visor could not read the top of the note: under `Model`, 2 boxes are ticked (anime-xl, photo-xl): "
                          "tick one.", note)
        self.assertEqual(self.asked, [])

    # ── The quickest first ──

    def test_the_quickest_by_its_benchmarks_runs_first_and_those_with_none_last(self):
        self.benchmarked("photo-xl", 100)
        self.benchmarked("anime-xl", 900)
        self.benchmarked("anime-xl", 50, stamp="2026-11-01 1000")  # an older one, before it slowed down
        self.run_note("Image: a fox\n" + boxes("anime-xl", "chroma", "photo-xl"))
        self.assertEqual(self.drew(), ["photo-xl", "anime-xl", "chroma"])

    def test_the_order_goes_by_the_mode_the_note_asks_for(self):
        for model, fast, full in (("anime-xl", 100, 300), ("photo-xl", 90, 900)):
            self.benchmarked(model, fast)
            self.d._bench_records()[f"text to image/{model} 2026-12-01 1000"]["pictures"]["cat|written"] = [
                {"seed": 1, "seconds": full}]
        self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl"))
        self.assertEqual(self.drew(), ["photo-xl", "anime-xl"])
        self.run_note("Image: a fox\n" + boxes("anime-xl", "photo-xl") + "- [x] Full quality\n", name="b.md")
        self.assertEqual(self.drew(), ["anime-xl", "photo-xl"])

    def test_a_benchmark_record_that_makes_no_sense_never_stops_a_job(self):
        broken = {"kind": "image", "model": "anime-xl"}
        for n, record in enumerate((broken, dict(broken, stamp="x"), dict(broken, stamp="x", pictures=None),
                                    dict(broken, stamp="x", pictures={"cat|fast": [{"seed": 1, "seconds": "soon"}]}),
                                    dict(broken, stamp="x", pictures={"cat|fast": []}))):
            self.d._bench_records().clear()
            self.d._bench_records()["text to image/anime-xl x"] = record
            with self.subTest(record=record):
                self.assertEqual(self.d._quickest_first("image", ["anime-xl", "photo-xl"], None), ["anime-xl", "photo-xl"])

    # ── What a model cannot use ──

    def test_what_a_model_cannot_use_is_left_out_for_it_alone_and_said_beside_its_pictures(self):
        with open(os.path.join(self.tasks, "inbox", "pose.png"), "wb") as f:
            f.write(b"png")
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "chroma") + "Pose: ![[pose.png]]\nNegative: blurry\n"
                             "- [x] Fix hands\n- [x] Finish\n")
        anime, chroma = self.asked
        self.assertTrue(anime["pose"].endswith("pose.png"))
        self.assertIsNone(chroma["pose"])
        self.assertEqual([(m, those) for m, those, _ in self.improved], [("anime-xl", ["pic image 1.png"])])
        by_anime, by_chroma = note.split("### anime-xl\n\n")[1].split("### chroma\n\n")
        self.assertIn("**Left out, as this model cannot use it:** `Negative:`, which counts for nothing at a CFG of 1, as in "
                      "fast mode (`Full quality` has it count).\n\n![[pic image 1.png]]", by_anime)
        self.assertIn("#### Improved, ", by_anime)
        self.assertIn("**Left out, as this model cannot use it:** the pose, which only the SDXL and SD 1.5 models take, and this "
                      "is a Chroma one; `Fix hands` and `Finish`, which only the SDXL, SD 1.5 and Anima models take, and this is a "
                      "Chroma one.\n\n![[pic image 2.png]]", by_chroma)

    def test_one_model_alone_draws_without_what_it_cannot_use(self):
        note = self.run_note("Image: a fox\nModel: chroma\n- [x] Fix hands\n")
        self.assertEqual(self.drew(), ["chroma"])
        self.assertIn("cannot use it:** `Fix hands`, which only", note)

    def test_a_decoder_whose_files_are_missing_gives_way_to_each_model_s_own_and_that_is_said(self):
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "realistic-vision") + "Decoder: fast-decoder\n")
        self.assertEqual(sorted(self.drew()), ["anime-xl", "realistic-vision"], "nothing fails for want of it")
        for model, tiny in (("anime-xl", "taesdxl"), ("realistic-vision", "taesd")):
            part = note.split(f"### {model}\n\n")[1].split("\n### ")[0]
            self.assertIn(f"**Decoded by the model's own decoder:** {link('fast-decoder')} needs `{tiny}_encoder.safetensors` and "
                          f"`{tiny}_decoder.safetensors` for this model, and this server does not have them.\n\n![[", part)
        plain = self.run_note("Image: a fox\nModel: anime-xl\n", name="plain.md")
        self.assertNotIn("Decoded by the model's own", plain, "a note that asked for no decoder is told nothing")

    # ── Pictures there already ──

    def test_several_ticked_improve_each_picture_by_the_model_that_drew_it_and_one_improves_them_all(self):
        self.run_note("Image: a fox\n" + boxes("anime-xl", "chroma", "photo-xl"))
        note = self.read("output", "pic.md")
        note = self.run_note(note.replace("- [ ] Finish\n", "- [x] Finish\n"))
        self.assertEqual(self.asked, [], "nothing drawn anew")
        self.assertEqual(self.improved, [("anime-xl", ["pic image 1.png"], "a fox"), ("photo-xl", ["pic image 3.png"], "a fox")])
        self.assertIn(f"pic image 2.png]] is as it was: {link('chroma')}, which drew it, takes neither `Fix hands` nor "
                      "`Finish`.", note)
        start = note.index("## Images, ")
        only = note[:start].replace(f"- [x] {link('anime-xl')}", f"- [ ] {link('anime-xl')}").replace(
            f"- [x] {link('chroma')}", f"- [ ] {link('chroma')}") + note[start:].split("---")[0]
        self.run_note(only)
        self.assertEqual([(m, those) for m, those, _ in self.improved],
                         [("photo-xl", ["pic image 1.png", "pic image 2.png", "pic image 3.png"])])

    def add(self, loras=(), upscalers=(), here=True):
        """LoRA and upscaler notes, and their files when this server has them. (The starter upscaler goes: a default too.)"""
        starter = os.path.join(self.tasks, MODELS.format("yandere-neo"))
        if os.path.exists(starter):
            os.remove(starter)
        self.d.media.comfy_models = os.path.join(self.tmp.name, "comfy-models")
        models_for_testing.write_notes(self.d.models_folder, {}, {}, {}, loras=loras, video={}, upscalers=upscalers)
        for folder, names, table in (("loras", loras, models_for_testing.LORA),
                                     ("upscale_models", upscalers, models_for_testing.UPSCALER)):
            for name in names if here else ():
                path = os.path.join(self.d.media.comfy_models, folder, table[name]["file"])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as f:
                    f.write(b"weights")
        self.d.load_models()

    @staticmethod
    def tick(note, picture, box="Finish this"):
        """The note with the box under a picture ticked."""
        before, rest = note.split(f"![[{picture}]]", 1)
        assert f"- [ ] {box}" in rest.split("![[")[0], rest
        return f"{before}![[{picture}]]" + rest.replace(f"- [ ] {box}", f"- [x] {box}", 1)

    def test_only_the_pictures_ticked_are_finished_and_their_boxes_say_when(self):
        note = self.run_note("Image: a fox\nModel: anime-xl\nCount: 3\n")
        self.assertEqual(note.count("- [ ] Finish this\n"), 3)
        self.assertEqual(note.count("*Tick `Finish this` under the ones you like"), 1)
        note = self.run_note(self.tick(self.tick(note, "pic image 1.png"), "pic image 3.png"))
        self.assertEqual(self.asked, [], "nothing drawn anew")
        self.assertEqual(self.improved, [("anime-xl", ["pic image 1.png", "pic image 3.png"], "a fox")])
        self.assertEqual(self.treated, [(True, True, False, [])], "with nothing ticked at the top, all its model takes")
        self.assertIn("hands redrawn and finished", note)
        self.assertEqual(len(re.findall(r"- \[ \] Finish this \(finished [\d :-]+, below\)\n", note)), 2)
        self.assertEqual(note.count("- [ ] Finish this\n"), 1)
        # Another, with what to do ticked at the top: that alone, and the two before are left be.
        note = self.run_note(self.tick(note, "pic image 2.png").replace("- [ ] Finish\n", "- [x] Finish\n"))
        self.assertEqual((self.improved[0][1], self.treated), (["pic image 2.png"], [(False, True, False, [])]))
        # And one done before can be ticked again.
        self.run_note(self.tick(note, "pic image 1.png"))
        self.assertEqual(self.improved[0][1], ["pic image 1.png"])

    def test_a_ticked_picture_that_is_gone_is_said(self):
        note = self.tick(self.run_note("Image: a fox\nModel: anime-xl\n"), "pic image 1.png")
        os.remove(os.path.join(self.tasks, "media", "pic", "pic image 1.png"))
        note = self.run_note(note)
        self.assertEqual((self.asked, self.improved), ([], []))
        self.assertIn("`Finish this` is ticked under `pic image 1.png`, which is no longer in `media/`.", note)

    def test_a_model_that_takes_no_finishing_has_its_pictures_enlarged_when_there_is_an_upscaler(self):
        note = self.run_note("Image: a fox\nModel: chroma\n")
        self.assertNotIn("Finish this", note, "nothing here could")
        self.add(upscalers=("crisp", "soft"))
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "chroma"), name="two.md")
        for picture in ("two image 1.png", "two image 2.png"):
            note = self.tick(note, picture)
        note = self.run_note(note, name="two.md")
        self.assertEqual([m for m, _, _ in self.improved], ["anime-xl", "chroma"])
        self.assertEqual(self.treated, [(True, True, False, ["crisp"]), (False, False, True, ["crisp"])])
        self.assertIn(f"two image 2.png]] was enlarged and no more: {link('chroma')}, which drew it, takes neither", note)

    def test_upscale_enlarges_what_any_model_drew_with_each_upscaler_ticked(self):
        self.add(upscalers=("crisp", "soft"))
        fresh = self.run_note("Image: a fox\nModel: chroma\n- [x] Upscale\n")
        self.assertIn(f"- [x] {link('crisp')}\n- [ ] {link('soft')}\n", fresh, "the default, ticked")
        self.assertNotIn("Finish this", fresh)
        self.assertEqual((self.drew(), self.treated), (["chroma"], [(False, False, True, ["crisp"])]))
        self.assertIn(f"{link('crisp')} · enlarged · 1 image", fresh)
        self.run_note(f"Image: a fox\nModel: anime-xl\n- [x] Finish\n\nUpscaler:\n- [x] {link('crisp')}\n- [x] {link('soft')}\n",
                      name="both.md")
        self.assertEqual(self.treated, [(False, True, False, ["crisp", "soft"])])

    def test_an_upscaler_that_is_not_there_is_said_before_anything_is_drawn(self):
        # The starter's note is there from the beginning, and its file is not: nobody who ticked no upscaler is told.
        starter = self.run_note("Image: a fox\nModel: anime-xl\n- [x] Finish\n", name="starter.md")
        self.assertIn(f"- [ ] {link('yandere-neo')}\n", starter)
        self.assertNotIn("Not used", starter)
        os.remove(os.path.join(self.tasks, MODELS.format("yandere-neo")))
        self.d.load_models()
        none = self.run_note("Image: a fox\nModel: anime-xl\n- [x] Upscale\n", name="none.md")
        self.assertIn("there is nothing to enlarge with: an upscaler is a note in `models/`, with `Kind: upscaler`.", none)
        self.add(upscalers=("crisp",), here=False)
        absent = self.run_note("Image: a fox\nModel: anime-xl\n- [x] Upscale\n", name="absent.md")
        self.assertIn(f"{link('crisp')} is not on this server yet. Tick `Fetch` in its note.", absent)
        self.assertEqual(self.asked, [])
        wrong = self.run_note("Image: a fox\nModel: anime-xl\nUpscaler: sharp\n- [x] Upscale\n", name="wrong.md")
        self.assertIn("`Upscaler: sharp` is not an upscaler visor knows: use `crisp`.", wrong)
        finished = self.run_note(f"Image: a fox\nModel: anime-xl\n- [x] Finish\n\nUpscaler:\n- [x] {link('crisp')}\n", name="finished.md")
        self.assertEqual(self.treated, [(False, True, False, [])], "finished all the same")
        self.assertIn(f"**Not used, as this server does not have it yet:** {link('crisp')}.", finished)

    # ── LoRAs ──

    def test_ticked_loras_draw_with_the_models_of_their_family_as_strongly_as_the_note_says(self):
        self.add(loras=("ink", "glow", "mara-lora"))
        ticked = f"LoRA:\n- [x] {link('glow')}\n- [x] {link('ink')} 0.4\n- [x] {link('mara-lora')}\n\n"
        note = self.run_note("Image: a fox\n" + boxes("anime-xl", "realistic-vision") + ticked)
        by = {asked["model"]: asked for asked in self.asked}
        self.assertEqual([(l["file"], l["strength"]) for l in by["anime-xl"]["loras"]],
                         [("ink.safetensors", 0.4), ("visor-mara.safetensors", 0.8)])
        self.assertEqual(by["anime-xl"]["prompt"], "ink wash, mara_char, a fox")
        self.assertEqual((by["realistic-vision"].get("loras"), by["realistic-vision"]["prompt"]), (None, "a fox"))
        self.assertIn(f"- [x] {link('ink')} 0.4\n", note, "left as its owner wrote it")
        anime, photo = note.split("### anime-xl\n")[1].split("### realistic-vision\n")
        self.assertIn(f"· LoRA {link('ink')} at 0.4, {link('mara-lora')} at 0.8", anime)
        self.assertIn(f"**Left out, as this model cannot use it:** {link('glow')}, a LoRA for Anima models", anime)
        self.assertIn(f"{link('ink')}, a LoRA for SDXL models", photo)

    def test_a_lora_visor_does_not_know_or_have_is_said(self):
        self.add(loras=("ink",), here=False)
        note = self.run_note("Image: a fox\nModel: anime-xl\nLoRA: wash\n")
        self.assertIn("`LoRA: wash` is not a LoRA visor knows: use `ink`.", note)
        self.assertEqual(self.asked, [])
        note = self.run_note("Image: a fox\nModel: anime-xl\nLoRA: ink\n", name="ink.md")
        self.assertEqual(self.asked[0]["prompt"], "a fox")
        self.assertIn(f"{link('ink')}, a LoRA this server does not have yet", note)

    # ── The prompt, rewritten ──

    def rewriting(self, note, answers, writer="official", **more):
        """A note with `Rewrite prompt` ticked, run: what the writer was asked, in order with what was drawn."""
        self.order = []
        def ask(who, asked, keep=0):
            self.order.append(("rewritten", asked[1]["content"]))
            return next(a for guide, a in answers.items() if guide in asked[1]["content"])
        self.d._ask_writer = ask
        if writer and not self.d.prompt_writer:
            self.d.once()
            self.edit_server_note("Prompt writer\n- [x] none (appearances go in as written)\n- [ ] official",
                                  "Prompt writer\n- [ ] none (appearances go in as written)\n- [x] official")
        return self.run_note(note, hook=lambda model, n: self.order.append(("drew", model)), **more)

    def test_the_prompt_is_rewritten_for_each_model_s_guide_before_anything_is_drawn(self):
        self.give_guide("anime-xl", "Booru tags only.")
        self.give_guide("photo-xl", "Plain sentences.")
        note = self.rewriting("Image: a red fox asleep in snow\n" + boxes("anime-xl", "photo-xl", "realistic-vision")
                              + "- [x] Rewrite prompt\n",
                              {"Booru tags": "red_fox, sleeping, snow", "Plain sentences": "A red fox lies asleep in the snow."})
        self.assertEqual([step[0] for step in self.order], ["rewritten"] * 2 + ["drew"] * 3)
        self.assertEqual({a["model"]: a["prompt"] for a in self.asked},
                         {"anime-xl": "red_fox, sleeping, snow", "photo-xl": "A red fox lies asleep in the snow.",
                          "realistic-vision": "a red fox asleep in snow"})
        self.assertIn(f"**Prompt, rewritten by {link('official')}:** red_fox, sleeping, snow *(It may have left out: asleep.)*",
                      note)
        self.assertIn(f"**Prompt, rewritten by {link('official')}:** A red fox lies asleep in the snow.\n", note)
        self.assertIn(f"**Prompt as written,** though `Rewrite prompt` is ticked: {link('realistic-vision')}'s note says "
                      "nothing under `## Prompt guide`.", note)

    def test_models_with_the_same_guide_share_one_rewriting(self):
        for model in ("anime-xl", "photo-xl"):
            self.give_guide(model, "Booru tags only.")
        self.rewriting("Image: a red fox\n" + boxes("anime-xl", "photo-xl") + "- [x] Rewrite prompt\n", {"Booru": "red_fox, solo"})
        self.assertEqual([step[0] for step in self.order], ["rewritten", "drew", "drew"])

    def test_the_prompt_is_as_written_when_the_box_is_not_ticked_or_nobody_can_rewrite_it(self):
        self.give_guide("anime-xl", "Booru tags only.")
        note = self.rewriting("Image: a red fox\nModel: anime-xl\n- [x] Rewrite prompt\n", {}, writer=None)
        self.assertEqual(self.asked[0]["prompt"], "a red fox")
        self.assertIn("**Prompt as written,** though `Rewrite prompt` is ticked: no `Prompt writer` is chosen in `VISOR.md`.", note)
        note = self.rewriting("Image: a red fox\nModel: anime-xl\n", {}, name="b.md")
        self.assertEqual((self.asked[0]["prompt"], self.order), ("a red fox", [("drew", "anime-xl")]))
        self.assertNotIn("Prompt", note.split("## Images")[1])
        note = self.rewriting("Image: a red fox\nModel: anime-xl\n- [x] Rewrite prompt\n", {"Booru": "Sure!\nHere it is"}, name="c.md")
        self.assertEqual(self.asked[0]["prompt"], "a red fox")
        self.assertIn("could not rewrite it for this model, as it answered on several lines.", note)

    # ── The other kinds of note ──

    def more_edit_models(self):
        """An edit model that takes one picture, beside the usual one."""
        models_for_testing.write_notes(os.path.join(self.tasks, "models"), language={}, image={}, video={}, edit={
            "pix": {"file": "pix2pix.safetensors", "family": "instruct-pix2pix", "about": "InstructPix2Pix"}})
        self.d.load_models()

    def test_an_edit_note_edits_with_each_model(self):
        self.more_edit_models()
        with open(os.path.join(self.tasks, "inbox", "hat.png"), "wb") as f:
            f.write(b"png")
        note = self.run_note("Edit: take the hat off\nModel: pix, quick-edit\nCount: 2\nSize: half\n\n![[hat.png]]\n", name="hat.md")
        self.assertEqual([(a["model"], a["count"]) for a in self.asked], [("pix", "2"), ("quick-edit", "2")])
        self.assertEqual(self.asked[0]["seed"], self.asked[1]["seed"])
        pix, quick = note.split("## Edited, ")[1].split("### pix\n\n")[1].split("### quick-edit\n\n")
        self.assertIn("`Size:` and `Redraw:` make no difference to", pix)
        self.assertNotIn("make no difference", quick)
        self.assertIn(f"![[hat edit 3.png]] seed {self.asked[0]['seed']} · {link('quick-edit')}", quick)

    def test_an_edit_s_instruction_is_rewritten_too(self):
        self.give_guide("quick-edit", "Say it as an order.")
        with open(os.path.join(self.tasks, "inbox", "hat.png"), "wb") as f:
            f.write(b"png")
        self.rewriting("Edit: no hat please\n- [x] Rewrite prompt\n\n![[hat.png]]\n", {"as an order": "Remove the hat."}, name="hat.md")
        self.assertEqual(self.asked[0]["prompt"], "Remove the hat.")

    def test_a_video_note_makes_its_clips_with_each_model_and_ends_on_how_to_follow_on(self):
        note = self.run_note("Video: she waves\nModel: ltx, wan\nCount: 2\nNegative: blurry\n", name="wave.md")
        self.assertEqual([(a["model"], a["count"]) for a in self.asked], [("ltx", "2"), ("wan", "2")])
        self.assertEqual(self.asked[0]["seed"], self.asked[1]["seed"])
        ltx, wan = note.split("## Video, ")[1].split("### ltx\n\n")[1].split("### wan\n\n")
        self.assertIn("![[wave video 1.mp4]]", ltx)
        self.assertIn("![[wave video 4.mp4]]", wan)
        self.assertEqual(note.count("To follow on from a clip"), 1)
        self.assertIn("start a new Video note with `From: ![[wave video 4.mp4]]`", wan)

    def test_a_character_set_makes_its_count_with_each_model_of_the_same_variations(self):
        self.character("Mara", "A ferry pilot.")
        self.looks("Mara", "front.png")
        self.more_edit_models()
        models_for_testing.write_notes(os.path.join(self.tasks, "models"), language={}, image={}, video={}, edit={
            "slow-edit": dict(models_for_testing.EDIT["quick-edit"], file="other.safetensors", default="no")})
        self.d.load_models()
        note = self.run_note("Character set: Mara\nModel: quick-edit, slow-edit\nCount: 3\n", name="set.md")
        self.assertEqual(self.drew(), ["quick-edit", "slow-edit"])
        self.assertEqual(self.asked[0]["planned"], self.asked[1]["planned"])
        self.assertEqual(len(self.asked[0]["planned"]), 3)
        self.assertEqual(len(os.listdir(os.path.join(self.tasks, "characters", "Mara", "looks", "candidates"))), 6)
        self.assertEqual(note.count("Move the ones that are"), 1)
        self.assertLess(note.index("Move the ones that are"), note.index("### quick-edit"))
        self.assertNotIn("Rewrite prompt", note, "a character set's instruction is visor's own")


# What test_dispatch.py's tests are set up with, but not the tests.
for _name, _value in vars(test_dispatch.DispatchTest).items():
    if not _name.startswith(("test_", "__")) and _name not in vars(SeveralModelsTest):
        setattr(SeveralModelsTest, _name, _value)


if __name__ == "__main__":
    unittest.main()
