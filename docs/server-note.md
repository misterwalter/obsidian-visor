# `VISOR.md`: the server's own note

Beside `STATUS.md`, visor keeps `VISOR.md`. `STATUS.md` says what is running;
`VISOR.md` says how the server is, and lets you steer it from the notes:

- **You:** `Preferred name:` and `Pronouns:`, what the models here call you
  (`owner.py`). Every prompt visor writes speaks of "the owner"; with a name,
  each is given to the model with the name in its place, and opens by saying
  who you are, your pronouns, and to call you by name: agents' rounds, chats,
  games, Opera and the board alike. Only visor's own words change, never what a
  note says. Left empty, nothing changes.
- **Version:** the three newest commits it runs, the new ones waiting upstream
  (it looks every `Update check every:` seconds, auto-update on or off) and how
  the last update went.

Each on/off setting is a single box: ticked is on, unticked is off.

- **Auto-update** (ticked to begin with) and **Update now**, which pulls what
  is waiting at the next idle moment and then clears.
- **Pause:** take no new notes until it is unticked. A run going now finishes;
  models are still synced and the notes still written. `STATUS.md` says it is
  paused.
- **Restart:** restart visor once, when nothing is running, then clear.
- **Network:** whether a VPN is installed, and up; what goes through it and what
  never does; and **Allow non-VPN web traffic**, unticked to begin with. On a
  server with no VPN installed, ticking it lets what needs the internet (a run's
  web, the forum, image downloads) go out from the server's own address, with a
  warning at the top of the note for as long as it does. Where a VPN is
  installed it does nothing, and says so: a VPN that is down never means going
  without one.
- **Review**, and the **Default model** and **Reviewer** groups, as in
  `visor.conf`.
- **Galleries** (ticked to begin with): a `_gallery.md` in every folder of the
  notes that holds media (a picture, sound or video), a page to scroll through
  what the folder holds. A folder of notes and PDFs alone has none, even when
  folders inside it have media.
  Each has links to the galleries
  of the folders inside it, then each note, picture, sound, video and PDF in it,
  embedded, in counting order (`3.png` before `11.png`). The underscore puts it
  first in the list of files. Visor keeps them up to date within a pass or two
  of a file coming or going, and reads them all afresh hourly. Unticked, it takes
  its galleries away. A `_gallery.md` is a gallery and nothing else, wherever it
  is: visor never reads one as a note to run or a setting. One that holds
  anything but visor's own links and embeds is yours, and is left alone
  (`gallery.py`).
- **Prompt writer:** the language model that rewrites a character's appearance
  into the style an image or edit model's `## Prompt guide` asks for, wherever visor
  adds it to a prompt, and a note's whole prompt where the note ticks `Rewrite
  prompt` (`prompt_writer.py`); `none` (the default) puts both in as
  written. A 4B model or bigger rewrote faithfully when tested.
- **Keep latents:** days (7 to begin with, 0 to 365) each picture's latent stays
  on the server, outside the notes, so that it can be decoded again or have its
  hands redrawn without drawing it afresh (`latents.py`); 0 keeps none. Cleared
  with the nightly log clearing.
- **Fast decoder** and **Full decoder**, shown when the models folder has
  decoder notes (`Kind: decoder`): which one decodes every picture unless an
  Image note's `Decoder:` names another (fast), and which one `Fix hands` and
  `Finish` use, both ways (full). The starters, `fast-decoder` (TAESD) and
  `full-decoder` (the model's own), are the first choices
  ([Pictures](media.md)).
- **Benchmark seeds:** how many times (2 to begin with, 1 to 8) a benchmark
  makes each picture, edit or clip, each with a seed of its own.
- **Benchmark in fast mode**, **Benchmark in full mode** and **Benchmark
  rewritten prompts**, all ticked to begin with: which modes a benchmark makes
  each prompt in, and whether as the Prompt writer rewrites it too. With the
  seeds, they are read while a benchmark runs as well as between jobs, and it
  goes by a change after the picture it is on
  ([Benchmarks](benchmarks.md#what-is-made-of-each-prompt)).
- **Benchmarks catch up**, unticked to begin with: whether visor adds to
  finished benchmarks by itself, with how many are behind and about how many
  hours that is ([Benchmarks](benchmarks.md#adding-to-a-benchmark)).
- **Safe search:** DuckDuckGo's level (off, moderate or strict; moderate to
  begin with, its own default) for what searches the web here: a character's
  `SEARCH` on the board, and a run given the web, whose instructions give the
  search address with it. A character's own note can set their own.
- **House secret:** the forum's house secret, which labels the posts of your
  agents and characters `## House ##` on 2^32.channel. Written after the colon,
  it is moved into `chan_house` on the server and shown only as `(set)`; `none`
  takes it away ([The forum](forum.md#the-house-secret)).
- **Timing**, each in seconds with what it does, its recommended value and its
  range: `Check every:` (60, between passes), `Settle:` (120, before a note is
  taken), `Settle settings:` (60, before a settings note is read),
  `Update check every:` (600), `Memory retry:` (300), `Live log every:` (60)
  and `Health every:` (600).
- **Browse:** the sources a note may let its agent read ([Browse](browse.md)).
- **Models no note names:** each model on the server no note in `models/`
  names, in Ollama or in ComfyUI's folder, with its size and the boxes
  `Make a note` and `Delete`, done while idle; a model with both ticked waits.
  Then visor's own built-in files, apart, with no boxes
  ([Setting up](setting-up.md#models)).
- **Tools:** each tool in `tools/`, and what this server has of it
  ([Tools](tools.md)).
- **Health:** Ollama answering, and which version, the graphics card and what uses it, free disk
  for results and image models, free memory, anything `dispatch.py check`
  finds missing, and visor's standing jobs (its systemd timers): when
  each last ran, how that ended, and when it runs next. What is being fetched,
  installed or updated now is in `STATUS.md`, under **Downloads and updates**.

Visor reads it once it has been left alone for `Settle settings:`, takes what you
set, and writes it back with one box ticked a group. A note written by an older
visor, with yes and no boxes, is read too: unticking the ticked one of the two
chooses the other. A value it cannot take is
named in a warning at the top, and what was set before stays. What you set is
kept in the state folder's `server.json`, over `visor.conf`; paths and anything
secret stay in `visor.conf` only.
