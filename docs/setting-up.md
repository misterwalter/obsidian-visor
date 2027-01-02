# Setting up

On the server, as the account the agent will use, from a clone of this
repository:

```bash
mkdir -p ~/.config/visor
cp examples/visor.conf ~/.config/visor/visor.conf
./install.sh
```

- `mkdir -p` makes the settings folder, without complaint if it exists.
- `cp` puts the example settings where visor looks. Edit the copy: at the
  least `tasks`, the notes folder, and one `[project ...]` section. It names
  your projects, so it stays on the server and out of this repository.
- `install.sh` enables and starts this account's services: the dispatcher
  (`visor-dispatch`), the VPN tunnel (`visor-vpn`, only when its program and
  settings are there). It says which it enabled,
  and for any it did not, why. It is safe to run again, and it downloads
  nothing but Opera's rules engine: the `diplomacy` package, from PyPI, once,
  when it is missing.
  On a machine without a systemd user session nothing depends on systemd,
  and it prints the three commands to start at boot instead.

One step needs an administrator, once:

```bash
sudo loginctl enable-linger AGENT_ACCOUNT
```

- Lets that account's services start when the server boots, with nobody
  logged in. Without it they start only when the account logs in, and stop
  when it logs out. `loginctl show-user AGENT_ACCOUNT -p Linger` shows whether
  it is on.

## Models

Each model visor may use is a note in the notes' `models/` folder, named by
its file name: `Kind: language` or `Kind: vision` with a recipe, or `Kind: image`
with its file (`models.py`). A language or vision model's recipe goes in its
note, as a `## Modelfile` section whose `FROM` line says which weights it is made
from (`FROM qwen3:8b`): the dispatcher registers it in Ollama under the note's
name (`ollama create`) when it changes, while idle, and with `Fetch` ticked pulls
what it needs. So a new text model is a note, with nothing to do on the server.
A note named as the model it is made from (`qwen3.md`, `FROM qwen3`) uses that
model as it is. Visor never registers a recipe over a model of the same name it
did not make: the note says so, and renaming it is the way out. An older note's
`Ollama:` line becomes its recipe, `FROM` that model, when visor writes it back;
the name it was registered under before is then listed in `VISOR.md` with the
models no note names, to delete or keep.

The recipe's `PARAMETER num_ctx` is the model's context length, and the one
place it is set: visor reads it back from Ollama for the harnesses, the model
door, chats and games, so all of them agree with what Ollama loads. Ollama
loads no more than the weights were trained for, the length written in the
model file itself, and cuts a longer `num_ctx` down to that; visor goes by the
shorter, and the model's note says when that happens. A longer context then
needs weights made for one: some are trained long, and some files are built
with YaRN, which stretches what the model was trained for (Ollama 0.12.6 and
later apply it; earlier ones do not, or wrongly). The harnesses are set for
65536 (see [When the harness summarises](harness.md#when-the-harness-summarises)).
A model with none gets Ollama's default, 4096, and its note says so.

Sampling is the recipe's too: its `PARAMETER temperature`, `top_k`, `top_p`,
`min_p` and `repeat_penalty` lines, or, where it has none, those of the model it
is made `FROM`. Every job that uses the model goes by them, agents, chats and
games alike. The one exception is what visor asks a model itself where the same
question should get the same answer: a vision model's checks (`vision.py`) and
the Prompt writer's rewrites. Those have a fixed seed, and temperature 0 unless the
model thinks, since a model that thinks can go round in circles at 0.

How much a model thinks is set in its note, under `Thinking`: a box for each
level Ollama reports for it, filled in once Ollama has the model, with its own
default ticked to begin with. Everything that uses the model goes by the one
ticked. Ollama knows the levels from the recipe's `RENDERER` line, or that of the
model it is made `FROM`; for a recipe with none the boxes are plain `off` and `on`.
To have a model at two levels, make two notes `FROM` the same weights: they
take no more space than one. No answer has a cap on its length but the model's
context.

An empty folder gets the starter notes in `examples/models/`, and a folder with
no model of some kind (no edit model, say) gets that kind's starter, once: one
you delete is not offered again. One small model of each kind, enough for every
kind of note on a modest machine: `small` (qwen3:8b) for agent rounds and chats,
`looker` (qwen2.5vl:3b) to see pictures, `dreamshaper` (DreamShaper 8) to draw
and `pix2pix` (InstructPix2Pix) to edit, about 18 GB in all. Each has `Fetch`
unticked, all but the decoders (about 20 MB): tick it in its note and visor downloads it, one download at a time,
even while a job runs. Until then a
job that needs it comes back at once, saying which note to change. The image and
edit starters come from Hugging Face, checked against their published SHA-256s.
Which models a server has, and what the owner calls them, stay in the notes and
out of this repository.

Every kind of model note has a `Fetch` and a `Delete` box. Ticking `Delete` frees the
model's space: while idle, visor deletes the
files the note names, or removes the model from Ollama with the weights its recipe
is made from, keeping anything another note names too or visor's own features
use. It then unticks `Delete` and `Fetch`, and the note stays, saying what went,
so ticking `Fetch` brings the model back. With `Fetch` and `Delete` both ticked,
visor does neither, and the note says so, until one is unticked.

Models on the server that no note names (pulled by hand, or left by a note since
renamed or deleted) are listed in `VISOR.md`, under "Models no note names", each
with its size and two boxes. `Make a note` has visor write its note in `models/`,
guessing its kind and family from the folder it is in and the names inside the
file (`models.guess`), with its SHA-256 for a later `Fetch`; the note's About
says what was guessed; a model Ollama says writes no text (an embedding model)
is offered no note. `Delete` deletes it. A file deleted from there cannot be
fetched again without its address, so the way back is to make its note first,
give it `Download:`, and delete it there. What is in use is never listed: besides
what the notes name as visor reads them, anything any note in `models/` mentions
as plain text (`models.raw_names`), even one visor cannot read, keeps a file or
model off the list, and names are compared in any capitals. While a model note is
still changing, as when sync is bringing it over, or the folder cannot be read,
nothing is listed and nothing deleted from the list; and before each deletion
visor reads every note again. Models in Ollama made from the same weights (an old
name and the note's own, after a rename) are said to share them, since deleting
one frees nothing while the other stays, and the total counts each copy once. Visor's own files (the SDXL speed-up,
the pose ControlNets, whisper's, Kokoro's and the pose tracer's models:
`media.built_in`) are listed apart, under "Built into visor", and cannot be
deleted from it.

- A model of several files (an edit model's text encoder, VAE and fast LoRA, or
  Chroma's text encoder and VAE) has a `## Downloads` table in its note, a row
  for each of the other files the note names, with its address and SHA-256 (a
  decoder's note has a row for every file, as it has no main one):
  visor fetches each the same way as the main file (`Download:`, `SHA-256:`),
  one at a time, into the folder its line calls for (`models.files`).
- Every model is loaded at the size it is stored at (`media.comfy_sizes`).
  Visor reads how the drawing model and the text encoder are stored, from the
  table at the head of each `.safetensors` file, a separate file or one part of
  an all-in-one checkpoint, and starts ComfyUI with the options that keep them
  so (`--fp8_e4m3fn-unet`, `--bf16-text-enc`...). On a CPU, ComfyUI would
  otherwise widen a drawing model to 32 bits whenever it fits, four times the
  size of an 8-bit one, and an 8-bit text encoder to 16. Training is the one
  exception: it sets the sizes it trains at itself.
- An image, edit or video model's note has a `## Prompt guide` section: how to
  write a prompt for it, in the owner's words, as long as they like, with lists
  and headings if they want them: tags or sentences, in what order, with an
  example. It ends at the next of visor's own headings (`## About`, usually). An
  older note's `Prompt guide:` line is moved there, with whatever was written on
  below it, up to the next setting. A game's
  narrator is given the guide of the model that draws the game when it writes a
  picture's line, and a chat's characters, and its narrator, that of the model
  each draws with; with no guide, they write a plain sentence.
- Visor writes each model note back in a standard form. What it cannot read among
  the settings, a plain sentence, a name it does not know, a value given a line
  that is set again further down, it keeps and marks `UNUSED`.
- Harness settings need no installing. The sandbox hands pi this repo's
  settings files every time it starts it, with the list of models made
  from the model notes, so a run cannot pick up a copy that has drifted.

## Visor's own Ollama

The Ollama installed for the whole system is root's, so visor can neither update
nor restart it. With `Own Ollama` ticked in `VISOR.md`, visor keeps a copy of its
own, with no root (`own_ollama.py`, `dispatcher/own_ollama.py`):

- While idle, it asks GitHub for Ollama's latest release and downloads the
  archive for this machine (with the ROCm one on a machine with an AMD card),
  directly, not through the VPN. Each archive is checked against the SHA-256
  the release publishes, and one with none is refused. It is unpacked into
  `<tools>/ollama/versions/<version>`, and its program must run before
  `current` points at it. The version before stays; older ones go.
- It serves `current` as a systemd user service, `visor-ollama.service`, at
  `own_ollama_address` (127.0.0.1:11435 by default), since the system's keeps
  11434. Its models are in `<tools>/ollama/models`, its key in
  `<tools>/ollama/home`. The system service's own `OLLAMA_*` settings and the
  graphics cards it is given are carried over, so that both run models alike.
- Visor uses it once it is installed, and stays with it while the box is
  ticked. Runs, the model door and the ollama program they use all follow.
  The net door never leads to it, nor to the system's.
- It looks for a newer release every six hours, and when `Update now` is
  ticked. A new version is installed while idle, and served once no model is
  loaded, so an update never cuts a job or a chat short.
- Its models are its own: the notes with `Fetch` ticked are pulled into it
  while idle, which takes their disk space and their download again.
- Unticked, visor stops it and goes back to the system's, keeping what it
  installed and pulled.

`own_ollama_home` and `own_ollama_address` in visor.conf move it. The system's
Ollama keeps running beside it, holding nothing while it has no model loaded.

## Installs to approve yourself

Not done by `install.sh`, because each is an install you should approve yourself:

```bash
npm install -g --prefix ~/.npm-global @earendil-works/pi-coding-agent
ollama pull <weights named on the FROM line of a Modelfile>
```

- `npm install -g --prefix ~/.npm-global` installs the agent loop for the
  current user, in `~/.npm-global`: the one folder of yours the wall shows a
  run, read-only, and where visor looks for it. Installed anywhere else, runs
  cannot find it. Add `@<version>` to the name to install one exact version.
- Godot is a tool (`tools/godot.md`): tick its `Fetch`, with `Network: vpn` or
  `direct`, and visor installs it from Flathub for the current user, with no
  sudo, and keeps it up to date ([Godot projects](godot.md)).
- `ollama pull` downloads model weights, about 50 GB each.

`python3 dispatch.py check` says what this machine has of everything visor
needs, and for what is missing, what to do: run it first on a new machine, and
again whenever something does not work.

Transcription, speech, pictures and poses each run on a tool of their own,
installed beside visor: [Installing the media tools](media-tools.md).

The sandbox needs `bwrap` (bubblewrap) and `socat`. Flatpak depends on the
first, and most systems ship the second. `visor-run.sh` names any program it
cannot find and stops.

To update by hand, `git pull` and `./install.sh` again. With auto-update on, visor does both itself ([Running](running.md)).

## The system's journal

Visor keeps its own log in the notes, and nothing about the server's work only
on the server. Two things it cannot set itself, because they are the system's:
how the system's journal keeps what Ollama and visor's own services print, and
whether visor may read Ollama's part of it. Both are once, by an administrator:

```bash
sudo mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=volatile\nRuntimeMaxUse=50M\n' | sudo tee /etc/systemd/journald.conf.d/visor.conf
sudo systemctl restart systemd-journald
sudo usermod -aG systemd-journal AGENT_ACCOUNT
```

- The first three keep the journal in memory only, at most 50 MB, gone when the
  server restarts: enough to see what just went wrong, and nothing kept. This
  is the whole machine's journal, not only visor's.
- The last lets visor's account read Ollama's lines, which it copies into its
  own log when they say something went wrong. It takes effect at its next login
  (a restart of the server, with lingering on).

VISOR.md's `## Logs` says how the journal keeps things here, and whether visor
can read Ollama's part.

## Sharing the notes with your own account

The notes are written by two accounts: visor's, and whichever one brings your
edits onto the server (a sync tool, or you over SSH). They share a group, and
each must leave what it makes writable by that group, or the other cannot add,
rename or delete in it. Visor does: it runs with umask `002`, and once at start
opens up anything of its own in the notes made before that. The other account
by default makes folders only it can write in. Give it umask `002` too, or give
every folder in the notes a default ACL, which what is made in it afterwards
takes whoever makes it (the `acl` package):

```bash
sudo find /srv/notes -type d -exec setfacl -m d:g::rwx {} +
sudo chmod -R g+w /srv/notes
```

The first is for what is made from now on; the second opens what is there
already. A program that sets permissions itself, rather than leaving them to the
system, can still make a folder closed: tell it not to (Syncthing: "Ignore
Permissions" on the folder).

A folder visor needs and cannot write in is listed under "Needs you" in
`STATUS.md`, with the `chmod g+w` that opens it; work that writes there waits,
and the rest of the queue goes on.

## The web, through a VPN

A note that says `Web: yes` gives its run the internet, and only through a VPN
tunnel. The tunnel is wireproxy: a WireGuard client that runs as an ordinary
program and offers the tunnel as a proxy on this machine. It needs no root and
leaves the machine's own network as it was. Without it everything else works,
and a note that asks for the web comes back unrun.

On a machine with no VPN installed at all (no wireproxy, no `wireproxy.conf`,
nothing answering at the tunnel's address), `VISOR.md`'s `## Network` has a box,
`Allow non-VPN web traffic`: ticked, what needs the internet (a run's web, the
forum, image downloads) goes out from the machine's own address, with a warning
at the top of the note for as long as it does. Where a VPN is installed the box
does nothing: a tunnel that is down, or broken, never means going without one.
`## Network` always says which it is. Installing the tunnel is an install to
approve yourself:

```bash
mkdir -p /srv/code/tools/wireproxy && cd /srv/code/tools/wireproxy
curl -fL -o wireproxy_linux_amd64.tar.gz https://github.com/windtf/wireproxy/releases/download/v1.1.3/wireproxy_linux_amd64.tar.gz
echo "e88c1d090740373fc606c1bafd81d9a5eadc642cce5667616e20e9d7a444f51c  wireproxy_linux_amd64.tar.gz" | sha256sum -c -
tar -xzf wireproxy_linux_amd64.tar.gz wireproxy
```

- `mkdir -p` makes the folder, without complaint if it exists; `&&` enters it
  only if that worked.
- `curl` downloads the release. `-f` fails on a server error rather than saving
  the error page, `-L` follows GitHub's redirect, `-o` names the saved file.
- `sha256sum -c -` checks the download against the fingerprint the project
  published for it, read from the `echo`. It must print `OK`.
- `tar -xzf ... wireproxy` unpacks that one file from the archive.

```bash
cp examples/wireproxy.conf ~/.config/visor/wireproxy.conf    # then edit it
./install.sh
```

- The settings name your VPN provider's WireGuard file, which holds your key.
  Keep that file on the server, `chmod 600`, and out of any repository.
- `install.sh` enables the tunnel as a service once the program and its
  settings are there. `systemctl --user status visor-vpn` shows it.

**What does not go through the tunnel.** The tunnel shields what a run fetches,
and the image models visor fetches for a model note (`Fetch` ticked on an image,
edit, video or LoRA model, a decoder or an upscaler). Three things go straight from the server's own address:
language models, which Ollama downloads itself (`Fetch` ticked on a language
model's note runs `ollama pull`, and a `## Modelfile` whose `FROM` is not here
has Ollama fetch it) and which cannot be led through the tunnel; a `New project:`
cloned from GitHub; and the self-update's `git fetch`. None of them is started
by an agent. Nor do the local network and this machine, which a note reaches
only when it says `LAN:` or `Loopback:`, and then directly ([The
sandbox](sandbox.md)).
