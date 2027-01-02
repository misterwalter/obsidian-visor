# Pictures, voice and video

`media.py` runs fixed programs, never an agent, each walled in by
`media_wall.sh`: no network, nothing of the account's, only its own program, its
models, and the job's scratch folder (`~/.local/state/visor/media/<job>/`).

- `Transcribe:` converts the attached recording with ffmpeg and transcribes it
  with whisper.cpp (large-v3-turbo), starting it on a verbatim example so that it
  does not soften swearing (`WHISPER_PROMPT` in `media.py`).
- `Speak:` strips the Markdown from the text and reads it with Kokoro
  (`media/speak.py`, in Kokoro's own Python), then ffmpeg makes an MP3.
  `Voice:` takes several voices, separated by commas, and patterns (`af*`,
  `*m_*`), and the text is read once in each, an MP3 apiece
  (`media.voices_named`). A blend, `(25 af_heart 75 am_david)`, is a voice
  mixed from others: Kokoro's style for each, weighted by its share of the
  whole, summed. A character's `Speak:` and a game's `Voice:` take one voice,
  a name or a blend.
- `Image:` builds a ComfyUI workflow from built-in nodes only and runs ComfyUI
  for that one job, with `--disable-all-custom-nodes --disable-api-nodes`, never
  `--enable-manager`, and only `.safetensors` weights. It listens on a port inside
  the wall, and socat joins that to a socket in the job folder. SDXL models take
  the DMD2 add-on (8 steps rather than 30) unless the note ticks `Full quality`.
  Chroma (`Model: chroma`) uses its author's own ComfyUI workflow: the model, the
  T5 text encoder and the Flux decoder as three files, 26 beta-scheduled steps.
  AuraFlow (`Family: auraflow`, Pony V7) uses the workflow Pony V7's makers
  publish: three files too (`UNETLoader`, `CLIPLoader`, `VAELoader`), each
  prompt padded to 768 tokens (`T5TokenizerOptions`), then `KSampler`. ComfyUI
  knows each file by its weights, and applies the model's own shift (1.73) as
  it loads it. It draws in SDXL's latent space with SDXL's VAE, so a decoder
  note's `SDXL:` line decodes it (`models.DECODES_AS`). It takes no pose and no
  fast add-on.
  Anima (`Family: anima`) and MOSS-Image (`Family: moss`) are three files each
  too, and go the same way: what differs between these families, the type
  `CLIPLoader` is told and the empty latent they start from, is a row of
  `media.SPLIT`, and how each draws when its note leaves a line empty is in
  `media.DRAWS`. Their sides are rounded down to sixteens (`media.GRID`). Both
  need ComfyUI 0.42.5 or about that new: an older one does not know the files.
  Anima turned into a picture at its own 8 steps is its Turbo version, a model
  of its own; neither takes DMD2.
  `Fix hands` and `Finish` are for models that `KSampler` samples, and work with
  the families they have been tried with: SDXL, SD 1.5 and Anima
  (`models.IMPROVES`). Another model draws without them, and the reply says so.
  ComfyUI runs with `--preview-method auto`, and visor listens on its websocket
  for how far each picture has got and a preview of it: a job cut off part way
  (stopped, or ComfyUI failing) writes what it made into the note,
  with the picture it was drawing as far as it got, marked unfinished. The
  preview is a rough colour sketch at an eighth of the size, or close to the
  finished look with TAESD's decoders, as `.safetensors`, in the models
  folder's `vae_approx/`.
- `Video:` makes a short clip with a `Kind: video` model (`media.video`), from
  ComfyUI's built-in nodes alone: an `ltxv` family model (LTX-Video, one
  checkpoint with a T5 text encoder beside it, `SamplerCustom` on the note's
  `Sigmas:` through `ManualSigmas`) or a `wan` one (an all-in-one merge of Wan's
  VACE model, `KSampler` after `ModelSamplingSD3`). `From:` names the picture
  it starts from, kept as the first frame (`LTXVImgToVideo` at strength 1, or
  for Wan the picture as a one-frame control video under a mask of 0), or a
  video, whose last frame ffmpeg takes so that one clip follows on from
  another; empty, the clip comes from the words alone. The frames are saved as
  pictures and joined into an H.264 MP4 by ffmpeg, walled in like the rest.
  A `Pose:` line names an OpenPose skeleton image inside `tasks/`; the workflow
  adds the built-in ControlNet nodes with the family's pose control
  (`POSE_CONTROL`), at `Pose strength:` (default 0.8) for the first 80% of the
  steps. `Pose from:` names a photograph instead: `media/trace_pose.py` (rtmlib's
  RTMPose whole-body models through onnxruntime, in `pose-venv`, walled in with no
  network) traces the people in it into a skeleton, which is kept in `tasks/media/<note>/`
  and drawn with. A `Skeleton:` note traces and stops. This keeps the tracer outside
  ComfyUI, so no add-on is installed there. The tracer also writes a box round
  each hand it finds (`<skeleton>.hands.json`).
  `Fix hands` and `Finish`, ticked, make improved copies (`media.improve`): the
  hands pass traces the image whole-body, masks each hand's box and re-samples
  only there at high denoise with a hand prompt (`hands_graph`); the finish pass
  scales the image 1.5× and re-samples the whole at low denoise with the note's
  prompt (`finish_graph`, 8 steps: at that denoise 8 looked the same as 20 on an
  SDXL test, in under half the time; a latent upscale instead saved only the
  half-second encode and came out softer). When the picture's latent is kept (and is of the
  same model and size) the hands pass redraws in the latent instead
  (`hands_latent_graph`): each hand's window, its box with some picture around it,
  is cropped from the latent, re-sampled there, put back, and the picture is
  decoded once, with no encode; about 20% faster on two hands, and the same
  result. Both run against one ComfyUI start (`comfy_server`).
  On a note with images already, those are improved; on a fresh note, the new ones.
- **Upscalers.** A note of its own in `models/` (`Kind: upscaler`, its file in the
  models folder's `upscale_models/`), run by ComfyUI's built-in
  `UpscaleModelLoader` and `ImageUpscaleWithModel`, which take ESRGAN, RCAN, SPAN,
  DAT, FDAT and most others published. `Finish` has one enlarge the picture, brought to
  1.5× its size, before the redraw; with none on the server it is scaled plainly, as
  before. `Upscale`, a box, only enlarges (`media.upscale_graph`), last of all, to
  the size the upscaler's `Scale:` says, or its own, and works on any model's
  pictures, since it needs no image model. `Upscaler:` ticks which; with none
  ticked, the one marked `Default`, or the only one. Several each make a copy.
  Benchmarks finish without one, so that their times and pictures stay comparable.
  The starter, `yandere-neo`, is for drawn art and free to use for anything.
- **LoRAs for a style.** `LoRA:` on an Image or Scene image note ticks any number of
  `Kind: lora` notes, chained after the model's own add-on and before any
  character's, with their trigger words first in the prompt (`Looks._style`). A
  number after the link, `- [x] [[ink]] 0.6`, stands over the strength in the
  LoRA's own note. One for another family, or not on this server, is left out for
  that model and the reply says so.
- **Drawing many and finishing the best.** Each picture an Image note draws has a
  box under it, `Finish this`, when something here could finish it. Ticked, with the
  note back in `inbox/`, only those pictures are worked on (`media_jobs.picked`):
  by whichever of `Fix hands`, `Finish`, `Upscale` and `Redecode` are ticked at the
  top, or, with none, by `Fix hands` and `Finish` for a model that takes them and
  `Upscale` for any other. Once done, the box is unticked and says when, so that it
  can be ticked again.
- **Decoders and saved latents.** A picture is the decode of what the sampler
  made, its latent, and the decoder is a model of its own: the model's own VAE
  (about 50M parameters, slow on a processor, the finest) or a tiny one such as
  TAESD (about 1M, a fraction of the time, with punchier colour, darker shadows
  and softer fine detail). A decoder is a note of its own in `models/`
  (`Kind: decoder`; a line for each family of latent, each `taesd`, `taesdxl`
  or `taef1` for the tiny one of the family or a VAE file in `vae/`, empty for
  the model's own: `models.decoders`, `media.decoder_choice`; an `auraflow`
  model is decoded by the `SDXL:` line). `VISOR.md` says
  which note is the **fast** decoder (every picture unless the note says
  otherwise, the `Decoder:` group on an Image note) and which the **full** one,
  which `Fix hands` and `Finish` use both ways, encoding and decoding, since a
  picture first decoded by a tiny one is no place to start from. A tiny decoder
  needs both of its files, `taesd_encoder` and `taesd_decoder` (TAESD, by
  madebyollin), in the models folder's `vae_approx/`: ComfyUI lists it only
  with both. A decoder whose files this server lacks gives way to the model's
  own, and its note says what is missing; when the Image note named it, the reply
  says so above the pictures (`media.decoder_lacking`). A decoder's `Fetch` is
  ticked to begin with, unlike any other model's: its files are a few MB, and
  visor knows where TAESD's for SD 1.5 and SDXL come from (`models.APPROX_FILES`).
  Each picture's latent (`SaveLatent`, after the sampler) is kept on the server,
  not in the notes, for `Keep latents:` days in `VISOR.md` (`latents.py`:
  `latents/<note>/<picture>.latent` and a `.json` of its model, size, seed and
  steps), cleared with the nightly log clearing; 0 keeps none. The reply says
  where each picture's time went, from when ComfyUI began each node: loading,
  sampling (a step's share), encoding and decoding (`media.stage_times`).
- `Redecode`, a box on an Image note that already has images (`media.redecode`):
  each picture whose latent is still kept is decoded again with the server's
  full decoder, in seconds and with no sampling, into `<note> decoded <n>.png`
  beside the original; one whose latent is gone is said. The improve graphs'
  encode node is named `encode`, so the timing line tells how long encoding took.
- **Several models** (`dispatcher/several_models.py`). An Image, Edit, Video or
  Character set note may have more than one model ticked (`Line.several` in
  `kinds.py`), or listed, `Model: pony, aom3`. Each makes the whole note in turn,
  `Count:` of its own, all from one start seed chosen as the job begins, and has a
  heading of its own in the reply. Every other kind of note takes one, and comes
  back asking when it has two.
  - The order is the quickest first, by the seconds each took in its latest
    benchmark in the note's mode (`_picture_pace`), then those with no benchmark, in
    the note's order. A record that cannot be read counts as none.
  - The note's boxes are read again after each model: one unticked before its turn
    is dropped, and one ticked is added. A Character set also goes by its
    `Variations:` and `Count:` as they are then.
  - A model that fails (not downloaded, or ComfyUI stopped) is said under its
    heading, with what it made before then, and the next goes on. The note comes
    back as failed only when every model did.
  - What a model cannot use is left out for that model and said above what it made:
    a LoRA for another family, a pose, `Fix hands` or `Finish` on a family that does not take them, and
    `Negative:` at a CFG of 1. This is so with one model ticked too.
  - `Fix hands` and `Finish` on a note that already has images: with several ticked,
    each image is improved by the model that drew it (the facts kept with its
    latent, else the link beside it in the note); with one, by that one.
- **`Rewrite prompt`**, a box on Image, Edit and Video notes: the Prompt writer in
  `VISOR.md` rewrites the note's prompt for each ticked model's `## Prompt guide`
  (`prompt_writer.rewrite_prompt`, as the benchmarks do), before anything is drawn,
  so that the writer loads once. The reply shows each rewriting, with any words it
  may have dropped. With no writer, no guide, or an answer that cannot be used, the
  prompt goes in as written, and the reply says why.
- A line that chooses a model (`Model:`, `Image model:`, `Edit model:`, `LoRA:`,
  `Decoder:`, `Upscaler:`) is written by tidying as a group of boxes, one for each model of
  that kind, each a link to the model's note; the one the note named, or the
  default, is ticked (`kinds.model_group`). A name no note answers to is left as
  written so that the note can say so, and a line with a group already stays as
  its owner ticked it.
- `Characters: Mara` on an Image note draws each character with their LoRA
  (a `lora` model note named on their `LoRA:` line), chained after the DMD2
  add-on with their trigger word in the prompt, when it suits the image model's
  family. A character without one is drawn from their description, and when
  there is an edit model the picture is then edited to look like their
  `Reference:` picture from `characters/<Name>/looks/`, beside the original.
  In a chat, a character drawing themselves uses their LoRA the same way, through
  the media door.
- `Edit:` (`media.edit`) changes the embedded picture by instruction with an
  edit model (`Kind: edit` in `models/`): Qwen-Image-Edit 2509 or later, from
  built-in nodes (`UNETLoader`, `CLIPLoader` of type `qwen_image`,
  `TextEncodeQwenImageEditPlus` with up to three pictures, `ModelSamplingAuraFlow`,
  `KSampler`), with the model's 4-step LoRA unless `Full quality` is ticked. The first
  picture is the one edited; the others, and `Characters:` references, are what
  it goes by, and each character's `## Appearance` is added to the instruction.
  `Size` (full, half or quarter) is the megapixels of every picture, and
  `Redraw: 100%` ComfyUI's denoise (`media.redraw`, 1 to 100): below 100 the
  picture starts from picture 1 itself, keeping its layout and shapes.
- **Appearances and prompt guides** (`prompt_writer.py`). Wherever visor adds a
  character's `## Appearance` to a prompt (an Image note's `Characters:`, an edit,
  a character set), the model chosen as `Prompt writer` in `VISOR.md` rewrites it in
  the style the drawing model's `## Prompt guide` asks for (image and edit model
  notes both have one): tags for a tag model, sentences for a prose one. Once for
  each appearance, guide and writer, kept in `state/appearances.json`; the reply
  shows it the first time, with any words of the appearance missing from it. Tags
  copied from the guide are taken out, and an answer that is not one plain line of
  a sensible length is not used: the appearance goes in as written, and the reply
  says why. With no writer chosen, or no guide, it goes in as written.
- `Character set: Mara` edits her `looks/` pictures into new ones, into
  `looks/candidates/`. Each is one of the note's ticked `Variations:` (angle,
  pose, expression, light, clothes, or anything the owner writes), drawn at random
  from those the run has used least. `Variations:` is a list, a box an item, every
  ticked one counting (`kinds.LISTS`); tidying fills it in with a built-in dozen
  (`kinds.VARIATIONS`) where the note leaves it out or lists nothing, and a note
  with every one unticked comes back undrawn. Each picture goes by `Source count:`
  pictures drawn at random from `looks/` (1 to 3, her `Reference:` first when she
  has one); `Size` (full, half or quarter: `media.EDIT_SIZES`) sets the
  megapixels of the pictures it makes and reads, each step down about twice as
  quick. Each instruction ends with her `## Appearance`. The job's seed fixes
  both draws. `media.edit` asks the job for each picture as it
  comes (`plan`), and the job reads the note in `working/` again each time, so a
  variation ticked, unticked or added, or `Count:` changed, counts from the next
  picture on; with every one unticked, it stops there. The reply and the live log
  give each picture's variation and link its sources by name. Every picture goes in
  `looks/candidates/`, and `looks/rejected/` is made beside it: the owner sorts them
  by hand, the good ones into `looks/` and the rest into `rejected/`.
- `Train: Mara` trains a LoRA from her `looks/` with ComfyUI's own trainer
  (`train_graph`: `LoadImageTextDataSetFromFolder`, `ResizeImagesByShorterEdge`,
  `CenterCropImages`, `MakeTrainingDataset`, `TrainLoraNode`, `SaveLoRA`, every
  required input given, since ComfyUI refuses a workflow without them). Each
  picture's caption is a .txt beside it: the owner's, else the vision model's,
  else her description, written there to be corrected. The LoRA goes into the
  models' `loras/` folder, a `lora` model note is written for it, and her `LoRA:`
  is set. ComfyUI marks its trainer experimental, and on a CPU it takes hours:
  the first training on a server is a trial.
- `Scene image:` works a long description into a picture: the vision model turns
  it into a checklist (or the note's own, under `Checklist:`), each round draws or
  edits `Count:` candidates and checks each against the list, the best is kept,
  and later rounds edit the best towards what it still misses. Every round's
  pictures and scores go in the note.
- `Motion:` (`media.motion`) cuts a video into frames with ffmpeg, traces each
  with `media/trace_pose.py` (which also writes each frame's points), and gives
  back a skeleton video (ffmpeg, libx264) and the points as JSON.

Editing needs, in the models folder: the edit model in `diffusion_models/`
(`qwen_image_edit_2509_fp8_e4m3fn.safetensors`), its text encoder in
`text_encoders/` (`qwen_2.5_vl_7b_fp8_scaled.safetensors`), its decoder in `vae/`
(`qwen_image_vae.safetensors`) and the 4-step LoRA in `loras/`: about 30 GB, from
Comfy-Org's and lightx2v's pages on Hugging Face; then a model note naming them.
An all-in-one merge of Qwen-Image-Edit, its text encoder, decoder and speed-up
merged into one checkpoint, goes in `checkpoints/` instead: its note names only
`File:`, leaving `Text encoder:` and `VAE:` empty (`models.one_file`), and is
loaded with `CheckpointLoaderSimple`. With the speed-up already inside, `Fast LoRA:`
stays empty and `Steps:` and `CFG:` say the merge's own (4 and 1, typically).
A vision model is an Ollama model (`ollama pull qwen2.5vl:7b`, about 6 GB) and a
note, `Kind: vision`, whose `## Modelfile` recipe is `FROM qwen2.5vl:7b`. It
thinks before it answers as much as its note's `Thinking` boxes say: better at
counting and comparing, and many times slower for each picture.

**The graphics card.** On a machine with one, the wall passes its devices to
each tool (`media_wall.sh --gpu`: NVIDIA's, WSL's `/dev/dxg`, AMD's), and each
uses it when its install can. ComfyUI does when its PyTorch is a CUDA build,
which visor asks of that PyTorch, inside the wall, once and again whenever its
environment's packages change (`media.card`); otherwise it is started with
`--cpu`. whisper.cpp does when it was built with CUDA. The pose tracer and Kokoro
keep to the processor. `VISOR.md`'s health says what the card is used for, and
each image model's note where it runs; a language model's note says where
Ollama last ran it, which Ollama decides for itself, putting on the card as much
as fits. `gpu = no` in `[media]` keeps every tool on the processor.

The dispatcher frees the model server's memory first, reads attachments only from
inside `tasks/`, copies results into the note's own folder in `tasks/media/`
(`media/<note>/`, which stays when the note is deleted, as its live log does), and
keeps a failed job's folder for diagnosis. Each file's name holds the note's, so an
embed finds it wherever it is; what visor left at the top of `media/` before each
note had a folder is moved into its note's folder (`sort_media`), and anything
else there is left alone. The tools' paths are in the `[media]` section of the
settings (see `examples/visor.conf`), and how to install each is in [Installing
the media tools](media-tools.md). `test_media.py` runs each step with
stand-ins for the tools, through the real wall, ffmpeg and socat.
