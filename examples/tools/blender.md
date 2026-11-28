## About

A Blender tool for visor's agents: they make 3D models by writing Python scripts for Blender, which runs on
the server with no window. One script per model; the kit frames, lights, draws and saves what it builds,
and checks it as the agent works. People come from MakeHuman's add-on (MPFB).

This is for **whoever runs the agents**: what the tool gives a round, how to set it up in a tool note, what
to ask of it, what comes back, and what it costs. What the agent itself reads is `agent/guide.md` and
`agent/topics/`.

### What a round gets

Commands, on the agent's PATH:

| Command | What it does |
|---|---|
| `blender-new NAME` | Writes `NAME.py`, a small stool that passes its check, to start from. |
| `blender-check FILE.py` | Runs the script in an empty scene: errors at their line, then warnings (parts that float apart, sizes out of scale, parts with no material, Blender 2.8/3.x names that are gone, the starter left as it was). |
| `blender-describe FILE.py` | What the script builds, in words: each part's size, place and colour, and which parts touch. |
| `blender-render FILE.py` | Saves `out/NAME/NAME.blend` and draws `out/NAME/NAME.png`: four views (three-quarter, front, right side, top). |
| `blender-run FILE.py` | Runs a script and shows what it prints: a probe. |
| `blender-doc WHAT [WORD]` | Blender's Python API, read from the Blender installed: classes, operators, bmesh. |
| `blender-guide [TOPIC]` | The longer guide: kit, shapes, materials, makehuman. |

And `import kit` in a script: shapes at their real size (`kit.box`, `kit.cylinder`, `kit.cone`,
`kit.sphere`), `kit.material`, `kit.bevel`, `kit.smooth`, and `kit.human` for a person.

- **As the agent works**, visor runs `blender-check --quiet` on every `.py` it saves and tells it what was
  found, problems and warnings alike.
- **When it says it is done**, visor checks again, and sends it back (twice at most) while anything is found.
- **After the round**, for each `.py` the round made: `blender-render` (the picture goes to your note),
  `blender-describe` (its words go in the reply), then the check.

### Setting it up

Tick `Fetch` below. `Network:` covers installing only: Blender comes from Flathub (`org.blender.Blender`),
and setup downloads the add-ons, so it needs `vpn` or `direct`. Runs never have the internet from this tool.

Two choices are at the top of `## Setup`, in its script, for you to change:

- **`add-ons`**: Blender add-ons to install, commas between. Each is an id from Blender's extensions platform
  (`mpfb` is MakeHuman), or a link to an extension's zip. Empty: none. An add-on that will not turn on fails
  the install, and this note says why; the version before stays in use.
- **`makehuman packs`**: with `mpfb`, which of MakeHuman's asset packs to keep on the server. `all` (the
  default) is every CC0 pack: 34 of them, clothes, hair, skins, glasses, hats, masks, beards, poses and body
  shapes, about 1.2 GB zipped, with the system assets (267 MB: skins, eyes, basic hair and clothes, which
  `kit.human` needs) always among them. `system` keeps the system assets alone. Or name packs, commas
  between, as MakeHuman's asset pack pages name them (`shirts01, hair01`), or give a link to a pack's zip; a
  CC-BY pack named this way asks for credit when its models are shared.

Changing either installs the tool again (a minute, plus any downloads).

### Asking for models

Give the round `Tools: blender`. Then, in the task:

- **Name each model** you want and what it is: "a wooden dining chair", "a desk lamp with a round base".
  One script, and one picture, per model.
- **Give sizes when they matter** ("a stool, 0.6 m high"); otherwise the agent picks real-world ones.
- **Expect simple shapes.** Models are made of boxes, cylinders, spheres and cones, joined and coloured,
  sometimes bent with bmesh. No textures, sculpting or painting. Small local models manage furniture and
  simple objects; detailed or organic things are a stretch, people only through `kit.human`.
- **A person** (`kit.human`) is MakeHuman's: choose sex, age, build, hair and clothes; poses are few
  ("sit", "arms down", or standing with arms out).

### What comes back

- In the note: the picture of each model, four views on one sheet, and its description in the reply.
- The script, `NAME.py`: in a project or folder round it is committed; in an errand it is shown in the
  note. It rebuilds the model exactly: `blender-render NAME.py` (or `blender -b --python NAME.py`, with
  `agent/lib/agentkit` on Python's path for `import kit`).
- `out/NAME/NAME.blend`, to open in Blender: kept in a project or folder round. An errand's folder goes
  with the round, so there the script is what is kept.

### Costs

Measured on a test server (8 threads, no graphics card), Blender 5.3:

- Disk: Blender's flatpak about 1.2 GB, installed once. The tool's folder with MakeHuman: about 670 MB
  with the system assets alone, about 3 GB with every CC0 pack; each pack is kept zipped and unpacked.
  The zips are carried from one version of the tool to the next, so a new commit downloads nothing again
  (it copies them, which takes a little while for 1.5 GB).
- Install: setup under a minute, downloads included (MakeHuman's assets come from
  files.makehumancommunity.org; its files2 mirror was 50 times slower); the self-test about 20 s. Without
  add-ons, setup takes 5 s.
- Per model: a check 3 s (5 s with a person); a drawing 10 to 15 s for furniture or a person, on the
  processor (Cycles, 24 samples, denoised, four views at 512 pixels).
- The agent's standing guide: about 950 tokens.

### How it works

- `agent/lib/bt.sh` (under `## Files`) starts Blender in the background, from its factory settings, with
  `agent/lib/boot.py`, which turns the add-ons on and runs one mode; the commands are thin.
- Inside Blender: `build.py` runs the script and says its errors; `look.py` measures what it built (the
  warnings and the description); `stage.py` draws it; `api.py` (setup) lists the API for `blender-doc`.
- `agent/lib/addons.py` (setup) downloads and unpacks the add-ons into `addons/`; `enable.py` turns them on
  each run, from that folder, read-only, so nothing is kept in Blender's own settings.
- `agent/lib/agentkit/kit.py`: the helpers agents' scripts import.
- `agent/lib/selftest.sh`: run on every install; a version that fails it is never used.

### Licences

Blender and MPFB are GPL-3.0; MakeHuman's system assets and every pack `all` brings are CC0. Models made
with them are yours.

## Settings

Flatpak: blender = org.blender.Blender
Carry: .addons-cache
Network: vpn

- [ ] Fetch

## Guide

You make a 3D model by writing a Python script for Blender: one script per model, `NAME.py`. The script
builds the model's parts in an empty scene and does nothing else. The kit frames the model, lights it,
draws it and saves it. Blender has no window here: these commands are how you work with it.

### Start
`blender-new NAME` writes `NAME.py`, a small stool that passes its check. Make it the model you were asked
for: replace the stool's parts with yours, and keep the shape of the script. One file per model asked for.

### The loop
1. Plan the parts in a comment at the top of the script: each part, its size in metres, and where it sits.
2. Write the script.
3. `blender-check NAME.py`: errors at their line, then what looks wrong. Visor runs it every time you save
   and tells you what it found: fix all of it, warnings too.
4. `blender-describe NAME.py`: what you built, in words: each part's size and place, and what floats
   apart. Read it against the task: is everything asked for there, at its size?
5. Again, until the check says nothing and the description matches the task.

You do not need to draw the model: when you are done, every model is drawn from four sides and shown to
the owner. `blender-render NAME.py` draws it now (10 to 20 seconds).

### The space
- Sizes are in metres. A chair seat is about 0.45 m high, a table 0.75 m, a door 2 m, a mug 0.1 m.
- z is up, and the model stands on the floor, z = 0: nothing below it.
- The model's front faces -y, toward whoever looks at the front view. x runs from left to right.
- A part's location is its centre: a box 0.04 m high at z = 0.45 runs from z 0.43 to 0.47.
- Parts that belong together touch: a leg's top meets the seat's underside. The check says what floats.

### The kit's shapes
`import kit` at the top. Each makes a part at its real size, puts it in the scene, and returns it:
```python
import kit
top = kit.box("Top", size=(1.2, 0.7, 0.04), location=(0, 0, 0.73), color=(0.5, 0.33, 0.2))
leg = kit.cylinder("Leg", radius=0.025, depth=0.71, location=(0.55, 0.3, 0.355), color=(0.2, 0.2, 0.2))
ball = kit.sphere("Ball", radius=0.1, location=(0, 0, 0.1), color=(0.9, 0.1, 0.1))
shade = kit.cone("Shade", radius=0.2, radius_top=0.08, depth=0.25, location=(0, 0, 1.5))
kit.material(shade, (0.95, 0.9, 0.7), roughness=0.6)
kit.bevel(top, 0.004)          # rounds the edges a little
```
`size` is (width x, depth y, height z). `rotation=(x, y, z)` turns a part, in degrees: a cylinder stands
along z, and `rotation=(90, 0, 0)` lays it along y. `color` is (red, green, blue), each 0 to 1.
More: `blender-guide kit`; other shapes (bmesh, modifiers, curves): `blender-guide shapes`.

### Blender's own Python
`bpy` and `bmesh` work as usual, for anything the kit does not make. This is Blender 5. Much of what is
written about Blender is for 2.8 to 3.x, and some of its names are gone: the check names the old ones it
sees, with what to write instead. Before you use a class, a property or an operator you are not sure of,
look it up: `blender-doc Object`, `blender-doc Object loc`, `blender-doc primitive_cylinder_add`.
Operators that need a window, a 3D view or edit mode do not work here: make geometry with the kit,
`bmesh`, or `bpy.data`. To find something out, write a probe, `probe_NAME.py`, that prints what you want
to know: `blender-run probe_NAME.py` shows it. A probe is no model: it is never checked as one, or drawn.

### People
`kit.human("Anna", gender=0.0, age=0.4, hair="long01", clothes=["female_casualsuit01", "shoes01"])` makes
a person with MakeHuman, when the tool has it, standing at `location`. With `pose="sit"`, `location` is the
top of the seat the person sits on. Read `blender-guide makehuman` before you make one.

### Done
When every model asked for checks clean and its description matches the task, say in your answer what you
made, a line per model, and anything you could not make.

## Setup

```bash
# Your choices, read by the setup below:
# - add-ons: Blender add-ons to install, commas between: ids from extensions.blender.org (mpfb is
#   MakeHuman), or links to an extension's zip; empty for none;
# - makehuman packs: with mpfb, MakeHuman's asset packs to keep: all (every CC0 pack: clothes, hair,
#   skins, poses; about 1.5 GB, downloaded once), system (skins, eyes, basic hair and clothes; 267 MB),
#   or pack names, commas between (shirts01, hair01), or links to a pack's zip.
cat > {tool}/.visor-options.json <<'CHOICES'
{"add-ons": "mpfb", "makehuman packs": "all"}
CHOICES
bash {tool}/agent/lib/setup.sh
```

## Self-test

```bash
bash {tool}/agent/lib/selftest.sh
```

## Check (*.py)

```bash
blender-check {file} --quiet
```

## Final (*.py)

### blender-render

```bash
blender-render {file}
```

### blender-describe (shown as written)

```bash
blender-describe {file}
```

### blender-check

```bash
blender-check {file} --quiet
```

## Commands

### blender-check

```bash
#!/usr/bin/env bash
# Runs the model script in an empty scene; says its errors at their line, and what looks wrong.
exec bash "/opt/tools/blender/agent/lib/bt.sh" check "$@"
```

### blender-describe

```bash
#!/usr/bin/env bash
# What the script builds, in words: each part, its size and place, and what floats apart.
exec bash "/opt/tools/blender/agent/lib/bt.sh" describe "$@"
```

### blender-doc

```bash
#!/usr/bin/env bash
# Blender's Python API, exact for the Blender installed: classes, operators, bmesh.
exec python3 "/opt/tools/blender/agent/lib/tool.py" doc "$@"
```

### blender-guide

```bash
#!/usr/bin/env bash
# The longer guide, a topic at a time: kit, materials, shapes, makehuman.
exec python3 "/opt/tools/blender/agent/lib/tool.py" guide "$@"
```

### blender-new

```bash
#!/usr/bin/env bash
# Writes NAME.py, a small model that passes blender-check, to start from.
exec python3 "/opt/tools/blender/agent/lib/tool.py" new "$@"
```

### blender-render

```bash
#!/usr/bin/env bash
# Saves out/NAME/NAME.blend and draws out/NAME/NAME.png, four views of the model. Slow: 10 to 20 seconds.
exec bash "/opt/tools/blender/agent/lib/bt.sh" render "$@"
```

### blender-run

```bash
#!/usr/bin/env bash
# Runs a script in an empty scene and shows what it prints: a probe, to find out how something behaves.
exec bash "/opt/tools/blender/agent/lib/bt.sh" run "$@"
```

## Files

### agent/lib/addons.py

```python
"""At setup, plain Python: the add-ons the tool note's `Add-ons:` line names, downloaded and unpacked into
the tool's folder, for every run to turn on (enable.py).

    python3 addons.py BLENDER_VERSION        (setup.sh passes the version of the Blender installed)

`Add-ons:` (visor writes it to .visor-options.json) is a list, commas or spaces between: ids from Blender's
extensions platform (extensions.blender.org: `mpfb` is MakeHuman), or links to an extension's zip. With
mpfb come MakeHuman's asset packs, as `MakeHuman packs:` asks (packs_asked). Downloads are kept in
.addons-cache (visor carries it from one version of the tool to the next), so a new commit downloads
nothing again. Network: the tool note's `Network:`, through visor's proxy (https_proxy)."""
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.request
import zipfile

TOOL = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(TOOL, ".addons-cache")
REPO = os.path.join(TOOL, "addons")
DATA = os.path.join(TOOL, "addons-data")
LISTING = "https://extensions.blender.org/api/v1/extensions/"
OPTIONS = os.path.join(TOOL, ".visor-options.json")

# Data an add-on needs that is not in its own zip: downloaded with it, unpacked into addons-data/<id>/.
# MakeHuman's asset packs for MPFB: the system assets (skins, eyes, eyebrows, teeth, basic hair and clothes,
# 267 MB), which kit.human needs, and every other pack that is CC0 (about 1.2 GB more, zipped): clothes,
# hair, skins, poses, body shapes. The tool note's `MakeHuman packs:` line chooses: all, system, or names.
SYSTEM_PACK = "makehuman_system_assets"
CC0_PACKS = ["system_clothes_materials01", "system_hair_materials01", "animal01", "arms01", "cheek01", "ears01",
             "hands01", "nose01", "poses01", "poses02", "skins01", "skins02", "skins03", "bodyparts01",
             "bodyparts04", "bodyparts05", "dress01", "equipment01", "eyebrows01", "eyelashes01", "glasses01",
             "gloves01", "hair01", "hats01", "hats02", "masks01", "pants01", "shirts01", "shoes01", "skirts01",
             "suits01", "suits02", "underwear01", "underwear04"]


def pack_urls(pack):
    """Where a MakeHuman pack is, by its name or a link to its zip: each from the first of its links that
    answers (files2 is a mirror, far slower when last measured)."""
    if re.match(r"https?://", pack):
        return [pack]
    return [f"https://{host}.makehumancommunity.org/asset_packs/{pack}/{pack}_cc0.zip" for host in ("files", "files2")]


def packs_asked():
    """The MakeHuman packs the note asks for, the system assets first: [name or link]."""
    try:
        with open(OPTIONS, encoding="utf-8") as f:
            value = json.load(f).get("makehuman packs", "all")
    except (OSError, ValueError):
        value = "all"
    words = [w for w in re.split(r"[,\s]+", value.strip()) if w]
    if not words or words == ["system"]:
        return [SYSTEM_PACK]
    if words == ["all"]:
        return [SYSTEM_PACK] + CC0_PACKS
    return [SYSTEM_PACK] + [w for w in words if w not in ("system", SYSTEM_PACK)]


class Stop(Exception):
    pass


def asked():
    """The add-ons the note names: [id or link]. Without visor (no options file): those given on the command
    line after the version, else none."""
    if len(sys.argv) > 2:
        return sys.argv[2:]
    try:
        with open(OPTIONS, encoding="utf-8") as f:
            value = json.load(f).get("add-ons", "")
    except (OSError, ValueError):
        return []
    return [item for item in re.split(r"[,\s]+", value) if item]


def _version(text):
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def download(url, sha256=None):
    """A file, from the cache when it is there: its path."""
    os.makedirs(CACHE, exist_ok=True)
    name = (sha256 or hashlib.sha256(url.encode()).hexdigest())[:24] + "-" + re.sub(r"[^\w.-]", "_",
                                                                                  url.rsplit("/", 1)[-1])[:60]
    path = os.path.join(CACHE, name.split("?")[0])
    if os.path.exists(path):
        return path
    print(f"downloading {url}")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "blender-tool"}),
                                    timeout=600) as answer, open(path + ".part", "wb") as f:
            shutil.copyfileobj(answer, f, 1 << 20)
    except OSError as error:
        raise Stop(f"could not download {url}: {error}. Downloads need the internet: `Network: direct` or "
                   "`vpn` in the tool note")
    if sha256:
        digest = hashlib.sha256()
        with open(path + ".part", "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
        if digest.hexdigest() != sha256:
            os.remove(path + ".part")
            raise Stop(f"{url} did not download as it should (its sha256 is not the one the platform gives)")
    os.replace(path + ".part", path)
    return path


def download_any(urls):
    """The same file from the first of its links that gives it: its path."""
    for url in urls[:-1]:
        try:
            return download(url)
        except Stop as stop:
            print(f"{stop}; trying the next link")
    return download(urls[-1])


def listing():
    print(f"looking up the add-ons on {LISTING}")
    try:
        with urllib.request.urlopen(urllib.request.Request(LISTING, headers={"User-Agent": "blender-tool"}),
                                    timeout=120) as answer:
            return json.load(answer).get("data", [])
    except (OSError, ValueError) as error:
        raise Stop(f"could not read Blender's extensions platform ({LISTING}): {error}. It needs the internet: "
                   "`Network: direct` or `vpn` in the tool note")


def _manifest_id(zip_path):
    """An extension zip's id and where its blender_manifest.toml sits in it: (id, folder in the zip)."""
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if name.endswith("blender_manifest.toml") and name.count("/") <= 1:
                text = z.read(name).decode("utf-8", "replace")
                found = re.search(r'^id\s*=\s*"([^"]+)"', text, re.MULTILINE)
                if found:
                    return found.group(1), name[: -len("blender_manifest.toml")]
    raise Stop(f"{os.path.basename(zip_path)} is not a Blender extension: it has no blender_manifest.toml")


def unpack(zip_path, target, inside="", fresh=True):
    """A zip's files, from the folder `inside` it, into target: afresh, or (fresh False) beside what is there."""
    if fresh:
        shutil.rmtree(target, ignore_errors=True)
    os.makedirs(target, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        for member in z.infolist():
            if not member.filename.startswith(inside) or member.is_dir():
                continue
            relative = member.filename[len(inside):]
            if not relative or ".." in relative.split("/") or relative.startswith("/"):
                continue
            path = os.path.join(target, relative)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with z.open(member) as source, open(path, "wb") as f:
                shutil.copyfileobj(source, f)


def main():
    if len(sys.argv) < 2:
        print("usage: addons.py BLENDER_VERSION [ID or LINK...]")
        return 2
    blender = _version(sys.argv[1])
    wanted = asked()
    shutil.rmtree(REPO, ignore_errors=True)
    shutil.rmtree(DATA, ignore_errors=True)
    os.makedirs(REPO)
    enabled = []
    if not wanted:
        print("no add-ons asked for")
    try:
        platform = None
        for item in wanted:
            if re.match(r"https?://", item):
                zip_path = download(item)
            else:
                platform = platform if platform is not None else listing()
                entries = [e for e in platform if e.get("id") == item]
                if not entries:
                    raise Stop(f"`{item}` is not an add-on on Blender's extensions platform: give its id as the "
                               "platform shows it (extensions.blender.org/add-ons/<id>/), or a link to its zip")
                entry = entries[0]
                if _version(entry.get("blender_version_min", "0")) > blender:
                    raise Stop(f"{item} {entry.get('version')} needs Blender {entry['blender_version_min']} or "
                               f"newer, and this one is {sys.argv[1]}")
                sha = (entry.get("archive_hash") or "").removeprefix("sha256:") or None
                zip_path = download(entry["archive_url"], sha)
            addon_id, inside = _manifest_id(zip_path)
            unpack(zip_path, os.path.join(REPO, addon_id), inside)
            record = {"id": addon_id}
            if addon_id == "mpfb":
                packs = packs_asked()
                print(f"mpfb: MakeHuman's asset packs: {', '.join(packs)}")
                for pack in packs:
                    unpack(download_any(pack_urls(pack)), os.path.join(DATA, addon_id), fresh=False)
                record["data"] = os.path.join("addons-data", addon_id)
                record["packs"] = packs
            enabled.append(record)
            print(f"add-on {addon_id}: unpacked")
    except Stop as stop:
        print(f"Add-ons: {stop}")
        return 1
    with open(os.path.join(REPO, "enabled.json"), "w", encoding="utf-8") as f:
        json.dump(enabled, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

### agent/lib/agentkit/kit.py

```python
"""The kit's helpers for model scripts: `import kit`.

Shapes are made at their real size, in metres, with no scale left on the object, centred on `location`,
turned by `rotation` in degrees, and put in the scene. Each returns its object. `color` is (r, g, b),
each 0 to 1.

    kit.box("Seat", size=(0.45, 0.45, 0.04), location=(0, 0, 0.45), color=(0.55, 0.35, 0.2))
    kit.cylinder("Leg", radius=0.02, depth=0.45, location=(0.2, 0.2, 0.225))
    kit.sphere("Knob", radius=0.03, location=(0, 0, 1))
    kit.cone("Shade", radius=0.2, radius_top=0.08, depth=0.25, location=(0, 0, 1.5))
    kit.material(obj, (0.8, 0.1, 0.1), roughness=0.4, metallic=0.0)
    kit.smooth(obj); kit.bevel(obj, 0.005)
    kit.human("Person", gender=1.0, age=0.5, location=(0, 0, 0), pose="sit")   # MakeHuman (MPFB)
"""
import math
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_MATERIALS = {}


def _object(name, mesh, location, rotation):
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = Euler([math.radians(a) for a in rotation])
    bpy.context.collection.objects.link(obj)
    return obj


def _from_bmesh(name, made):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    made(bm)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def material(obj, color, roughness=0.5, metallic=0.0, name=None):
    """Give an object a plain material of a colour (the same colour and finish share one material)."""
    color = tuple(float(c) for c in color[:3])
    key = (color, round(roughness, 3), round(metallic, 3), name)
    made = _MATERIALS.get(key)
    if made is None or made.name not in bpy.data.materials:
        made = bpy.data.materials.new(name or "Colour %.2f %.2f %.2f" % color)
        made.use_nodes = True
        bsdf = next(n for n in made.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        made.diffuse_color = (*color, 1.0)
        _MATERIALS[key] = made
    obj.data.materials.clear()
    obj.data.materials.append(made)
    return made


def box(name, size=(1, 1, 1), location=(0, 0, 0), rotation=(0, 0, 0), color=None):
    """A box, size (x, y, z) in metres: x is width, y depth, z height."""
    def made(bm):
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((*size, 1.0)))
    obj = _object(name, _from_bmesh(name, made), location, rotation)
    if color is not None:
        material(obj, color)
    return obj


def cylinder(name, radius=0.5, depth=1.0, location=(0, 0, 0), rotation=(0, 0, 0), color=None, segments=32):
    """A cylinder standing up (along z): depth is its height. rotation=(90, 0, 0) lays it along y."""
    return cone(name, radius, radius, depth, location, rotation, color, segments)


def cone(name, radius=0.5, radius_top=0.0, depth=1.0, location=(0, 0, 0), rotation=(0, 0, 0), color=None,
         segments=32):
    """A cone, or a cylinder narrower at the top (radius_top), standing up along z."""
    def made(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments, radius1=radius,
                              radius2=radius_top, depth=depth)
    obj = _object(name, _from_bmesh(name, made), location, rotation)
    if color is not None:
        material(obj, color)
    return obj


def sphere(name, radius=0.5, location=(0, 0, 0), rotation=(0, 0, 0), color=None, segments=32):
    def made(bm):
        bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=max(8, segments // 2), radius=radius)
    obj = _object(name, _from_bmesh(name, made), location, rotation)
    smooth(obj)
    if color is not None:
        material(obj, color)
    return obj


def smooth(obj):
    """Shade an object's faces smooth (curved surfaces stop looking faceted)."""
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    return obj


def bevel(obj, width=0.005, segments=2):
    """Round an object's edges a little: a modifier, so the size stays as it was."""
    modifier = obj.modifiers.new("Bevel", "BEVEL")
    modifier.width = width
    modifier.segments = segments
    modifier.limit_method = "ANGLE"
    return obj


# ── MakeHuman (MPFB) ──────────────────────────────────────────────────────────

def _mpfb(service):
    """One of MPFB's services, when the tool has MakeHuman's add-on on."""
    for name in list(sys.modules):
        if name.endswith(".mpfb") and name.startswith("bl_ext."):
            module = __import__(f"{name}.services.{service.lower()}", fromlist=[service])
            return getattr(module, service)
    raise RuntimeError("kit.human needs MakeHuman's add-on (mpfb), and this tool was installed without it: "
                       "say so in your answer, or build the person from the kit's shapes")


# Bones of MPFB's default rig, turned for a pose: (bone, (x, y, z) degrees, in the bone's own axes).
ARMS_DOWN = [("upperarm01.L", (0, 0, -55)), ("upperarm01.R", (0, 0, 55))]
POSES = {
    "sit": [("upperleg01.L", (-90, 0, 0)), ("upperleg01.R", (-90, 0, 0)),
            ("lowerleg01.L", (90, 0, 0)), ("lowerleg01.R", (90, 0, 0))] + ARMS_DOWN,
    "arms down": ARMS_DOWN,
}
SIT_DEPTH = 0.09   # metres from the hip joints down to what they sit on: half a thigh's thickness
FOOT_SOLE = 0.02   # metres: a bare foot this far above the floor stands on it, in shoes


def human(name="Person", gender=0.5, age=0.5, muscle=0.5, weight=0.5, height=0.5, location=(0, 0, 0),
          rotation=(0, 0, 0), skin=True, eyes=True, hair=None, clothes=None, pose=None):
    """A person, made by MakeHuman (MPFB), about 1.6 to 1.9 m tall, standing on z = 0 at location, facing -y
    (the front view). gender 0 is female, 1 male; age 0.5 is about 25 years; muscle, weight and height 0 to
    1, 0.5 the average. skin: True for one that fits, or a skin's file name. eyes: True for eyes. hair,
    clothes: file names of MakeHuman assets (kit.assets("hair") lists them). pose: "sit", "arms down", or
    None (MakeHuman's own: standing, arms out). Returns the body; with a pose, the rig is its parent."""
    HumanService = _mpfb("HumanService")
    HumanObjectProperties = __import__(HumanService.__module__.rsplit(".services.", 1)[0] +
                                       ".entities.objectproperties", fromlist=["HumanObjectProperties"]
                                       ).HumanObjectProperties
    TargetService = _mpfb("TargetService")
    body = HumanService.create_human(feet_on_ground=True, scale=0.1)
    for key, value in (("gender", gender), ("age", age), ("muscle", muscle), ("weight", weight),
                       ("height", height)):
        HumanObjectProperties.set_value(key, float(value), entity_reference=body)
    TargetService.reapply_macro_details(body)
    if skin:
        sex = "male" if gender >= 0.5 else "female"
        group = "young" if age < 0.6 else "middleage" if age < 0.8 else "old"
        found = (_asset(skin, "skins") if isinstance(skin, str) else
                 _asset(f"{group}_caucasian_{sex}", "skins") or _asset(f"young_caucasian_{sex}", "skins"))
        if found:
            HumanService.set_character_skin(found, body, skin_type="MAKESKIN")
        elif isinstance(skin, str):
            raise RuntimeError(f"no skin called {skin}: kit.assets('skins') lists them")
    rig = None
    if pose:
        if pose not in POSES:
            raise RuntimeError(f"no pose called {pose!r}: the kit has {', '.join(POSES)}")
        # The rig first: what is put on the body after it (eyes, hair, clothes) moves with it.
        HumanService.add_builtin_rig(body, "default")
        rig = body.parent
        rig.name = name + " rig"
    added = []
    if eyes:
        found = _asset("low-poly", "eyes")
        if found:
            added.append(("eyes", HumanService.add_mhclo_asset(found, body, asset_type="Eyes")))
    for kind, wanted, asset_type in (("hair", hair, "Hair"), ("clothes", clothes, "Clothes")):
        for item in ([wanted] if isinstance(wanted, str) else wanted or []):
            found = _asset(item, kind)
            if not found:
                raise RuntimeError(f"no {kind} called {item}: kit.assets('{kind}') lists them")
            added.append((item, HumanService.add_mhclo_asset(found, body, asset_type=asset_type)))
    body.name = name
    # What was put on the body is named after it, so the description says whose it is.
    for label, part in added:
        if part is not None and hasattr(part, "name"):
            part.name = f"{name} {label}"
    top = rig or body
    if rig:
        for bone, turn in POSES[pose]:
            if bone in rig.pose.bones:
                rig.pose.bones[bone].rotation_mode = "XYZ"
                rig.pose.bones[bone].rotation_euler = [math.radians(a) for a in turn]
    top.rotation_euler = Euler([math.radians(a) for a in rotation])
    top.location = (0, 0, 0)
    bpy.context.view_layer.update()
    if pose == "sit":
        # location is the point of the seat under the person: the hip joints go just above it.
        hips = [rig.matrix_world @ rig.pose.bones[b].head for b in ("upperleg01.L", "upperleg01.R")]
        seat = (hips[0] + hips[1]) / 2 - Vector((0, 0, SIT_DEPTH))
        top.location = Vector(location) - seat
        _feet_down(rig, body)
    else:
        top.location = location
    bpy.context.view_layer.update()
    return body


def _lowest(body):
    bpy.context.view_layer.update()
    evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        return min((evaluated.matrix_world @ v.co).z for v in mesh.vertices)
    finally:
        evaluated.to_mesh_clear()


def _feet_down(rig, body, most=35.0):
    """A sitter's feet onto the floor (z = 0), as far as the seat allows: the thighs tilt down from level,
    up to `most` degrees, the shins staying upright. On a tall seat the feet hang, as they would."""
    def tilt(degrees):
        for side in ("L", "R"):
            rig.pose.bones[f"upperleg01.{side}"].rotation_euler.x = math.radians(-90 + degrees)
            rig.pose.bones[f"lowerleg01.{side}"].rotation_euler.x = math.radians(90 - degrees)
        return _lowest(body)
    if tilt(0) <= FOOT_SOLE:
        return
    low, high = 0.0, most
    if tilt(high) > FOOT_SOLE:
        return   # a tall seat: as low as the legs go
    for _ in range(7):
        middle = (low + high) / 2
        if tilt(middle) > FOOT_SOLE:
            low = middle
        else:
            high = middle
    tilt(high)


def _stem(path):
    return path.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()


def _asset(name, kind):
    """A MakeHuman asset of a kind, by its name (the file name without .mhclo or .mhmat): its path, or None.
    The exact name first, then the first that starts with it."""
    paths = assets(kind, full=True)
    wanted = name.lower().rsplit(".", 1)[0] if name.lower().endswith((".mhclo", ".mhmat")) else name.lower()
    exact = [p for p in paths if _stem(p) == wanted]
    begun = [p for p in paths if _stem(p).startswith(wanted)]
    return (exact or begun or [None])[0]


def assets(kind, full=False):
    """MakeHuman's assets of a kind ("skins", "eyes", "hair", "clothes", "eyebrows", "eyelashes", "teeth"...):
    their names, as kit.human takes them (full: their paths)."""
    AssetService = _mpfb("AssetService")
    found = AssetService.list_mhmat_assets(kind) if kind == "skins" else AssetService.list_mhclo_assets(kind)
    paths = sorted(str(p) for p in found)
    return paths if full else sorted({_stem(p) for p in paths})
```

### agent/lib/api.py

```python
"""Inside Blender, at setup: this Blender's Python API, written as plain lists for blender-doc to search.

    types.txt   each class: `class Object(ID): what it is`, then a line for each of its own properties
                and functions, indented
    ops.txt     each operator, with its parameters and their defaults
    bmesh.txt   each bmesh.ops function, with the first lines of what it says of itself
Exact for the Blender installed: read from it, never from a manual for another version."""
import os

import bmesh
import bpy


def _type_of(prop):
    kind = prop.type.lower()
    if prop.type in ("POINTER", "COLLECTION") and prop.fixed_type:
        kind = ("collection of " if prop.type == "COLLECTION" else "") + prop.fixed_type.identifier
    elif prop.type == "ENUM":
        items = [item.identifier for item in prop.enum_items][:12]
        kind = "enum " + "|".join(items) + ("|..." if len(prop.enum_items) > 12 else "")
    elif getattr(prop, "array_length", 0):
        kind = f"{kind}[{prop.array_length}]"
    return kind + (", read-only" if prop.is_readonly else "")


def _default(prop):
    try:
        if prop.type == "ENUM":
            return repr(prop.default_flag) if prop.is_enum_flag else repr(prop.default)
        if getattr(prop, "array_length", 0):
            return repr(tuple(round(v, 4) if isinstance(v, float) else v for v in prop.default_array))
        if prop.type in ("FLOAT", "INT", "BOOLEAN", "STRING"):
            value = prop.default
            return repr(round(value, 4) if isinstance(value, float) else value)
    except (AttributeError, TypeError):
        pass
    return None


def _function(function):
    params = [p for p in function.parameters if not p.is_output]
    outs = [p for p in function.parameters if p.is_output]
    shown = ", ".join(p.identifier + ("" if p.is_required else "=…") for p in params)
    back = (" -> " + ", ".join(_type_of(p) for p in outs)) if outs else ""
    return f"  .{function.identifier}({shown}){back} — {function.description}".rstrip(" —")


def types():
    lines = []
    for name in sorted(dir(bpy.types)):
        cls = getattr(bpy.types, name, None)
        rna = getattr(cls, "bl_rna", None)
        if rna is None or rna.identifier != name:
            continue
        base = f"({rna.base.identifier})" if rna.base else ""
        lines.append(f"class {name}{base}: {rna.description}".rstrip(": "))
        inherited = {p.identifier for p in rna.base.properties} if rna.base else set()
        own_functions = {f.identifier for f in rna.base.functions} if rna.base else set()
        for prop in rna.properties:
            if prop.identifier == "rna_type" or prop.identifier in inherited:
                continue
            lines.append(f"  .{prop.identifier}: {_type_of(prop)} — {prop.description}".rstrip(" —"))
        for function in rna.functions:
            if function.identifier not in own_functions:
                lines.append(_function(function))
    return lines


def ops():
    lines = []
    for group in sorted(dir(bpy.ops)):
        if group.startswith("_"):
            continue
        for name in sorted(dir(getattr(bpy.ops, group))):
            try:
                rna = getattr(getattr(bpy.ops, group), name).get_rna_type()
            except (AttributeError, KeyError, RuntimeError):
                continue
            params = []
            for prop in rna.properties:
                if prop.identifier == "rna_type":
                    continue
                default = _default(prop)
                params.append(prop.identifier + (f"={default}" if default is not None else ""))
            lines.append(f"bpy.ops.{group}.{name}({', '.join(params)}) — {rna.description}".rstrip(" —"))
    return lines


def bmesh_ops():
    lines = []
    for name in sorted(dir(bmesh.ops)):
        if name.startswith("_"):
            continue
        doc = (getattr(bmesh.ops, name).__doc__ or "").strip().splitlines()
        lines.append(f"bmesh.ops.{name}: " + " ".join(line.strip() for line in doc[:3]))
    return lines


def write(folder):
    os.makedirs(folder, exist_ok=True)
    for filename, made in (("types.txt", types), ("ops.txt", ops), ("bmesh.txt", bmesh_ops)):
        lines = made()
        with open(os.path.join(folder, filename), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        print(f"{filename}: {len(lines)} line(s)")
    with open(os.path.join(folder, "version.txt"), "w", encoding="utf-8") as f:
        f.write(bpy.app.version_string + "\n")
    return 0
```

### agent/lib/boot.py

```python
"""Inside Blender, first (bt.sh): the add-ons this tool was installed with, then the one thing asked.

    blender -b --factory-startup --python boot.py -- MODE ARGS...

MODE: check FILE [--quiet] | describe FILE | render FILE [--out DIR] | run FILE | api DIR | addons
Exit status: 0 done (warnings may have been said), 1 a problem in the model, 2 a wrong command."""
import os
import sys

sys.dont_write_bytecode = True   # the tool's folder is read-only when a run uses it
LIB = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.dirname(os.path.dirname(LIB))
sys.path[:0] = [LIB, os.path.join(LIB, "agentkit")]

import build    # noqa: E402
import enable   # noqa: E402
import look     # noqa: E402


def _starter(path):
    """Whether a script is still the kit's starter, word for word."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f, \
                open(os.path.join(TOOL, "agent", "starter.py"), encoding="utf-8") as g:
            return f.read().split() == g.read().split()
    except OSError:
        return False


def _probe(path):
    """Whether a script is a probe (probe_*.py, test_*.py, or in probes/): left alone by the check and never
    drawn, whatever it builds, for a probe finds something out and is no model. Its errors show when it is
    run (blender-run)."""
    name = os.path.basename(path)
    return name.startswith(("probe", "test")) or f"{os.sep}probes{os.sep}" in os.path.abspath(path)


def check(args):
    if not args:
        print("usage: blender-check FILE.py [--quiet]")
        return 2
    path, quiet = args[0], "--quiet" in args[1:]
    name = os.path.basename(path)
    if _probe(path):
        if not quiet:
            print(f"{name}: a probe, which the check leaves alone: blender-run {name} runs it")
        return 0
    errors = build.run(path)
    old = [f"{name}:{line}: warning: {said}" for line, said in build.old_names(path)]
    if errors:
        # An old name is often why it failed: said with the error.
        print("\n".join(errors + old))
        print(f"1 problem(s), {len(old)} warning(s)")
        return 1
    parts, others = look.facts()
    problems = []
    if not parts:
        problems.append(f"{name}: error: the script builds nothing that can be seen: make objects, and put them "
                        "in the scene (kit.box(...) does both; else bpy.context.collection.objects.link(obj)). "
                        "A probe, to find something out, is no model: name it probe_NAME.py, and it is left alone")
    warnings = old + [f"{name}: warning: {said}" for said in look.warnings(parts, others)]
    if _starter(path):
        warnings.append(f"{name}: warning: this is still the starter, word for word: build your own model over it")
    if quiet and not problems and not warnings:
        return 0
    for line in problems + warnings:
        print(line)
    if problems or warnings:
        print(f"{len(problems)} problem(s), {len(warnings)} warning(s)")
    else:
        low, high = look.bounds(parts)
        size = high - low
        print(f"{name}: clean: {len(parts)} part(s), {size.x:.2f} x {size.y:.2f} x {size.z:.2f} m")
    return 1 if problems else 0


def describe(args):
    if not args:
        print("usage: blender-describe FILE.py")
        return 2
    if _probe(args[0]):
        print(f"{os.path.basename(args[0])}: a probe, not a model")
        return 0
    errors = build.run(args[0])
    if errors:
        print("\n".join(errors))
        return 1
    print("\n".join(look.describe(os.path.basename(args[0]))))
    return 0


def render(args):
    if not args:
        print("usage: blender-render FILE.py [--out DIR]")
        return 2
    path = args[0]
    name = os.path.basename(path)
    stem = name[:-3] if name.endswith(".py") else name
    out = (args[args.index("--out") + 1] if "--out" in args[1:-1]
           else os.path.join(os.path.dirname(os.path.abspath(path)), "out", stem))
    if _probe(path):
        return 0   # a probe: never drawn, and nothing to say of it
    errors = build.run(path)
    if errors:
        print("\n".join(errors))
        return 1
    import stage
    said, drew = stage.render(name, out)
    print("\n".join(said))
    return 0 if drew else 1


def run(args):
    if not args:
        print("usage: blender-run FILE.py")
        return 2
    errors = build.run(args[0], quiet=False)
    if errors:
        print("\n".join(errors))
        return 1
    return 0


def api(args):
    import api as lists
    return lists.write(args[0] if args else os.path.join(TOOL, "agent", "lists"))


def addons(args):
    """The self-test's: each add-on listed is on."""
    said = enable.enable(TOOL)
    for addon in enable.listed(TOOL):
        print(f"add-on {addon['id']}: " + ("on" if enable.module(addon["id"]) in
                                           bpy_addons() else "OFF"))
    print("\n".join(said))
    return 1 if said else 0


def bpy_addons():
    import bpy
    return set(bpy.context.preferences.addons.keys())


MODES = {"check": check, "describe": describe, "render": render, "run": run, "api": api, "addons": addons}


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not args or args[0] not in MODES:
        print("boot.py needs a mode: " + ", ".join(MODES))
        return 2
    if args[0] != "addons":
        # An add-on that cannot be turned on is the self-test's to say; a model that needs it fails itself,
        # with the kit's own words (kit.human).
        enable.enable(TOOL)
    return MODES[args[0]](args[1:])


sys.exit(main())
```

### agent/lib/bt.sh

```bash
#!/usr/bin/env bash
# The commands' shared part: Blender in the background, from a fresh start every time, with the kit's boot
# script, which turns on the add-ons the tool was installed with and then does the one thing asked.
#   bt.sh MODE [ARGS...]     MODE: check, describe, render, run, api, addons (see boot.py)
# `blender` is visor's app door when visor runs the kit, or Blender itself on the PATH.
set -u
TOOL="$(realpath "$(dirname "$(realpath "$0")")/../..")"
mode="${1:?bt.sh needs a mode}"; shift

# Blender's own lines around ours are not the model's problems, and a small model reads them as its own.
# The folder the agent works in is left out of paths, so they read as the agent wrote them.
here="$(pwd)/"
tidy() {
  grep -v -E '^Blender [0-9]+\.[0-9]+|^Read prefs|^Read blend|^Blender quit|^$|^Fra:[0-9]+ |^ *Time: |^ *Saving: |^Saved: "|^Warning: Unable to open|^Color management|^(OIDN|Cycles|Denoiser)|^I[0-9]+ [0-9:.]+ +[a-z_]+\.cc|^Error: Not freed memory|^Memory statistics|^Peak memory|^Total memory|^ *(Synchronizing|Updating|Loading|Rendering|Finished|Sample)\b|AL lib|ALSA|^unregister_class|^register_class|^addon_utils|^Info: (Deleted|Saved)|^Writing: ' \
    | grep -v -E '^[0-9]{2}:[0-9]{2}\.[0-9]{3} +[A-Za-z_.]+ +\| ([^E]|E[^R])' \
    | grep -v -E '^\[(INFO |WARN |DEBUG|TRACE)\] |^Log config does not exist|^Will rewrite log config|^OBJ import of ' \
    | sed -e "s#$here##g"
}

# Blender does not start in this folder: what names a file, or the folder after --out, goes to it whole.
args=()
while [ $# -gt 0 ]; do
  case "$1" in
    --out) args+=("$1" "$(realpath -m "${2:-.}")"); shift 2 || shift ;;
    -*) args+=("$1"); shift ;;
    *) if [ -e "$1" ] || [[ "$1" == *.py ]] || [[ "$1" == */* ]]; then args+=("$(realpath -m "$1")"); else args+=("$1"); fi
       shift ;;
  esac
done

blender -b --factory-startup --python-exit-code 3 \
  --python "$TOOL/agent/lib/boot.py" -- "$mode" "${args[@]}" 2>&1 | tidy
exit "${PIPESTATUS[0]}"
```

### agent/lib/build.py

```python
"""Inside Blender: the agent's script, run in an empty scene, and what went wrong said at its own line.

A model script builds objects and nothing else: the kit gives it the empty scene, and frames, lights,
renders and saves what it built. Errors are said as `NAME.py:LINE: error: ...`, with a hint for the
mistakes old examples teach (Blender 2.7x-3.x names that are gone)."""
import io
import os
import re
import sys
import traceback

import bpy

# Old names a model learnt from examples for older Blender, and what this Blender has instead. Each is a
# regular expression over one line of the script, and what to say.
OLD = [
    (r"\bscene\.objects\.link\(", "`scene.objects.link(obj)` is gone: `bpy.context.collection.objects.link(obj)`"),
    (r"\.select\s*=\s*(True|False)", "`obj.select = ...` is gone: `obj.select_set(True)`"),
    (r"\bscene\.objects\.active\s*=", "`scene.objects.active = obj` is gone: "
                                       "`bpy.context.view_layer.objects.active = obj`"),
    (r"\bscene\.update\(\)", "`scene.update()` is gone: `bpy.context.view_layer.update()`"),
    (r"primitive_cube_add\([^)]*\bradius\s*=", "`primitive_cube_add` takes `size=` (the whole edge), not `radius=`"),
    (r"\bview_align\s*=", "`view_align=` is gone: `align='WORLD'`"),
    (r"\buv_textures\b", "`uv_textures` is gone: `mesh.uv_layers`"),
    (r"\.draw_type\b", "`draw_type` is gone: `display_type`"),
    (r"\buse_auto_smooth\b", "`mesh.use_auto_smooth` is gone since Blender 4.1: `kit.smooth(obj)`, or "
                             "`bpy.ops.object.shade_auto_smooth()`"),
    (r"['\"]BLENDER_RENDER['\"]", "rendering is the kit's: leave render settings out of a model script"),
    (r"\bbpy\.ops\.render\.render\b", "rendering is the kit's: `blender-render FILE` draws the model"),
    (r"\bsave_as_mainfile\b|\bsave_mainfile\b", "saving is the kit's: `blender-render FILE` saves FILE's .blend"),
    (r"\bbpy\.data\.cameras\.new\b|\bcamera_add\b", "the kit frames the model itself: a camera the script "
                                                    "adds is left out of the pictures"),
    (r"\bbpy\.data\.lights\.new\b|\blight_add\b", "the kit lights the model itself: a light the script adds "
                                                  "is left out of the pictures"),
]

# Inputs of the Principled BSDF renamed in Blender 4.0, which old examples still use.
RENAMED_INPUTS = {"Specular": "Specular IOR Level", "Subsurface": "Subsurface Weight",
                  "Transmission": "Transmission Weight", "Clearcoat": "Coat Weight",
                  "Clearcoat Roughness": "Coat Roughness", "Sheen": "Sheen Weight", "Emission": "Emission Color",
                  "Subsurface Color": "Base Color"}


def empty_scene():
    """The scene a model script starts in: nothing in it (Blender's own cube, camera and light gone)."""
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for things in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for thing in list(things):
            if thing.users == 0:
                things.remove(thing)


def old_names(path):
    """Lines of the script that use names older Blender had: [(line, what to say)]."""
    found = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return found
    for number, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        for pattern, said in OLD:
            if re.search(pattern, code):
                found.append((number, said))
    return found


def _hint(error):
    """A line more for an error old examples teach, or ""."""
    text = str(error)
    key = re.search(r'key "([^"]+)" not found', text)
    if key and key.group(1) in RENAMED_INPUTS:
        return (f'hint: the material input "{key.group(1)}" is called "{RENAMED_INPUTS[key.group(1)]}" now; or let '
                "`kit.material(obj, (r, g, b), roughness=0.5, metallic=0.0)` set the material up")
    if key:
        return ("hint: no such name in that list: print its names to see what it has, e.g. "
                "`print(bpy.data.objects.keys())` or `print(node.inputs.keys())`")
    if ".poll() failed" in text or "context is incorrect" in text:
        return ("hint: that operator needs a window, a 3D view or another mode, and there is none here: make "
                "geometry with the kit's shapes (`kit.box`, `kit.cylinder`...), `bmesh`, or `bpy.data`")
    attribute = re.search(r"has no attribute '(\w+)'", text)
    if attribute:
        return (f"hint: look it up: `blender-doc {attribute.group(1)}` says which classes have "
                f"`{attribute.group(1)}`, and `blender-doc Object` lists what an Object has")
    return ""


def run(path, quiet=True):
    """Run a model script in the empty scene. Returns the lines saying what went wrong; [] when it ran.
    quiet: what the script prints is kept to itself (a check that passes says nothing; only blender-run, a
    probe, shows it)."""
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except (OSError, UnicodeDecodeError) as error:
        return [f"{name}: error: cannot read it: {error}"]
    try:
        code = compile(source, path, "exec")
    except SyntaxError as error:
        lines = [f"{name}:{error.lineno or 1}: error: SyntaxError: {error.msg}"]
        if error.text:
            lines.append("    " + error.text.rstrip())
        return lines
    empty_scene()
    argv, sys.argv = sys.argv, [path]
    stdout = sys.stdout
    if quiet:
        sys.stdout = io.StringIO()
    try:
        exec(code, {"__name__": "__main__", "__file__": path})
    except SystemExit:
        pass
    except Exception as error:  # noqa: BLE001 -- whatever the script raised is the agent's to see
        frames = [f for f in traceback.extract_tb(error.__traceback__) if os.path.abspath(f.filename) ==
                  os.path.abspath(path)]
        where = f"{name}:{frames[-1].lineno}" if frames else name
        lines = [f"{where}: error: {type(error).__name__}: {error}".rstrip()]
        if frames and frames[-1].line:
            lines.append("    " + frames[-1].line.strip())
        hint = _hint(error)
        if hint:
            lines.append("    " + hint)
        return lines
    finally:
        sys.argv = argv
        sys.stdout = stdout
    return []
```

### agent/lib/enable.py

```python
"""Inside Blender: the add-ons this tool was installed with, turned on for this run.

Setup (addons.py) unpacked them into the tool's folder, `addons/`, and listed them in addons/enabled.json.
Blender starts from its factory settings every run, so each run adds that folder as a read-only extension
repository and enables each add-on from it: nothing is kept in Blender's own preferences."""
import json
import os
import sys

import bpy

REPO = "tool_addons"   # an add-on's module is bl_ext.tool_addons.<id>


def listed(tool):
    try:
        with open(os.path.join(tool, "addons", "enabled.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def module(addon_id):
    return f"bl_ext.{REPO}.{addon_id}"


def enable(tool):
    """Turn on every add-on listed. Returns the lines saying which could not be, [] when all were."""
    addons = listed(tool)
    if not addons:
        return []
    import addon_utils
    preferences = bpy.context.preferences
    preferences.use_preferences_save = False
    preferences.extensions.repos.new(name="Tool add-ons", module=REPO,
                                     custom_directory=os.path.join(tool, "addons"), source="SYSTEM")
    said = []
    for addon in addons:
        name = module(addon["id"])
        try:
            done = addon_utils.enable(name, default_set=True)
        except Exception as error:  # noqa: BLE001 -- an add-on's own failure, said and carried on past
            done, why = None, f"{type(error).__name__}: {error}"
        else:
            why = "it did not load"
        if done is None:
            said.append(f"add-on {addon['id']} could not be turned on: {why}")
            continue
        data = addon.get("data")
        if addon["id"] == "mpfb" and data:
            said += _mpfb_assets(name, os.path.join(tool, data))
    return said


def _mpfb_assets(name, folder):
    """MakeHuman's asset packs, unpacked by setup into the tool's folder: MPFB's second place to look."""
    try:
        prefs = bpy.context.preferences.addons[name].preferences
        prefs.mpfb_second_root = folder
        location = sys.modules[f"{name}.services.locationservice"].LocationService
        location.update_second_root()
        assets = sys.modules.get(f"{name}.services.assetservice")
        if assets and hasattr(assets.AssetService, "update_all_asset_lists"):
            assets.AssetService.update_all_asset_lists()
    except Exception as error:  # noqa: BLE001
        return [f"add-on mpfb: its assets in {folder} could not be found by it: {type(error).__name__}: {error}"]
    return []
```

### agent/lib/look.py

```python
"""Inside Blender: what a model script built, as facts, as warnings, and as words.

Sizes are world sizes in metres, after modifiers. Two parts "touch" when their bounding boxes meet,
give or take a little (TOUCH): close enough to say what floats apart, not a collision test."""
import bpy
from mathutils import Vector

SOLID = {"MESH", "CURVE", "SURFACE", "META", "FONT"}
TOUCH = 0.005             # metres: closer than this, two parts touch
TOO_BIG, TOO_SMALL = 50.0, 0.02
MANY_FACES = 2_000_000


def _corners(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    return [evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box]


def _faces(obj, depsgraph):
    if obj.type != "MESH":
        return None
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        return len(mesh.polygons), len(mesh.vertices)
    finally:
        evaluated.to_mesh_clear()


def _colour(material):
    """A material's colour, as three numbers, from its Principled BSDF or its viewport colour."""
    tree = getattr(material, "node_tree", None)
    if tree:
        for node in tree.nodes:
            if node.type == "BSDF_PRINCIPLED":
                if node.inputs["Base Color"].is_linked:
                    return None   # an image or other nodes give it its colour
                return tuple(round(c, 2) for c in node.inputs["Base Color"].default_value[:3])
    return tuple(round(c, 2) for c in material.diffuse_color[:3])


def facts():
    """What is in the scene: (parts, others). parts: a dict a solid object, with its box and what it is made
    of; others: the names of what is not a solid (empties, armatures, cameras, lights)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    parts, others = [], []
    for obj in bpy.context.scene.objects:
        if obj.type not in SOLID or obj.hide_render:
            others.append((obj.name, obj.type))
            continue
        corners = _corners(obj, depsgraph)
        low = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
        high = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
        counted = _faces(obj, depsgraph)
        materials = [slot.material for slot in obj.material_slots if slot.material]
        parts.append({"name": obj.name, "type": obj.type.lower(), "low": low, "high": high,
                      "faces": counted[0] if counted else None, "verts": counted[1] if counted else None,
                      "materials": [(m.name, _colour(m)) for m in materials],
                      "negative": any(s < 0 for s in obj.scale), "parent": obj.parent.name if obj.parent else None})
    return parts, others


def bounds(parts):
    low = Vector((min(p["low"].x for p in parts), min(p["low"].y for p in parts), min(p["low"].z for p in parts)))
    high = Vector((max(p["high"].x for p in parts), max(p["high"].y for p in parts),
                   max(p["high"].z for p in parts)))
    return low, high


def _gap(a, b):
    """How far apart two parts' boxes are, in metres: 0 when they meet."""
    out = [max(0.0, a["low"][i] - b["high"][i], b["low"][i] - a["high"][i]) for i in range(3)]
    return Vector(out).length


def pieces(parts):
    """The parts in groups that touch, biggest first: [[part, ...], ...]."""
    if not parts:
        return []
    size = max((bounds(parts)[1] - bounds(parts)[0]).length, 0.01)
    near = max(TOUCH, size * 0.005)
    left, groups = list(parts), []
    while left:
        group, edge = [left.pop(0)], 0
        while edge < len(group):
            for other in [p for p in left if _gap(group[edge], p) <= near]:
                left.remove(other)
                group.append(other)
            edge += 1
        groups.append(group)
    return sorted(groups, key=lambda g: -sum((p["high"] - p["low"]).length for p in g))


def _names(group, most=4):
    names = [p["name"] for p in group]
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def warnings(parts, others):
    """What looks wrong in what was built: lines to tell the agent. A model can be meant this way; these
    are the things that are usually mistakes."""
    said = []
    for name, kind in others:
        if kind in ("CAMERA", "LIGHT"):
            said.append(f"{name}: the {kind.lower()} the script adds is left out: blender-render frames and lights "
                        "the model itself")
    if not parts:
        return said
    low, high = bounds(parts)
    size = high - low
    if max(size) > TOO_BIG:
        said.append(f"the model is {max(size):.1f} m across: Blender's unit is the metre, and a chair is about "
                    "0.9 m high. Make it its real size")
    elif max(size) < TOO_SMALL:
        said.append(f"the model is {max(size) * 1000:.0f} mm across: Blender's unit is the metre, and a chair is "
                    "about 0.9 m high. Make it its real size")
    if low.z > 0.01:
        said.append(f"the model's lowest point is z = {low.z:.2f}, above the floor: it stands on the floor, "
                    f"z = 0. Move it down {low.z:.2f} m")
    elif low.z < -0.01:
        said.append(f"the model's lowest point is z = {low.z:.2f}, under the floor: it stands on the floor, "
                    f"z = 0. Move it up {-low.z:.2f} m")
    groups = pieces(parts)
    for group in groups[1:]:
        gap = min(_gap(p, q) for p in group for q in groups[0])
        one = len(group) == 1
        said.append(f"{_names(group)} {'touches' if one else 'touch'} nothing of the rest: {gap:.2f} m from "
                    f"{_names(groups[0], 2)}. Move {'it' if one else 'them'} until {'it meets' if one else 'they meet'}"
                    f" the part {'it belongs' if one else 'they belong'} to (or leave {'it' if one else 'them'}, "
                    f"if meant to stand apart)")
    for part in parts:
        if part["faces"] == 0:
            said.append(f"{part['name']} has no faces, so it does not render: give it some, or delete it")
        elif not part["materials"]:
            said.append(f"{part['name']} has no material, so it renders plain grey: "
                        f"kit.material(obj, (0.6, 0.4, 0.2))")
        if part["negative"]:
            said.append(f"{part['name']} has a negative scale, which turns its faces inside out: rotate it instead")
    faces = sum(p["faces"] or 0 for p in parts)
    if faces > MANY_FACES:
        said.append(f"{faces:,} faces in all: that is slow to draw; fewer segments, or fewer subdivisions")
    return said


def _m(value):
    return f"{round(value, 2) + 0.0:.2f}"   # + 0.0: never "-0.00"


def describe(name):
    """What was built, in words, for the agent and the owner."""
    parts, others = facts()
    if not parts:
        return [f"{name} builds nothing that can be seen."] + (
            [f"It has: {', '.join(n + ' (' + k.lower() + ')' for n, k in others)}."] if others else [])
    low, high = bounds(parts)
    size = high - low
    lines = [f"{name} builds {len(parts)} part(s): {_m(size.x)} m wide (x), {_m(size.y)} m deep (y), "
             f"{_m(size.z)} m high (z), from z {_m(low.z)} to {_m(high.z)}."]
    for part in parts:
        box = part["high"] - part["low"]
        centre = (part["high"] + part["low"]) / 2
        shown = [("" if n.startswith("Colour") else n + ", ") + ("textured" if c is None else
                                                                 "colour (%.2f, %.2f, %.2f)" % c)
                 for n, c in part["materials"][:2]]
        more = len(part["materials"]) - 2
        made = ", ".join(shown) + (f" and {more} more material(s)" if more > 0 else "") or "no material"
        faces = f", {part['faces']:,} faces" if part["faces"] is not None else ""
        parent = f", on {part['parent']}" if part["parent"] else ""
        lines.append(f"- {part['name']}: {part['type']}, {_m(box.x)} x {_m(box.y)} x {_m(box.z)} m, centre "
                     f"({_m(centre.x)}, {_m(centre.y)}, {_m(centre.z)}){faces}, {made}{parent}")
    if others:
        lines.append("Also: " + ", ".join(f"{n} ({k.lower()})" for n, k in others) + ".")
    groups = pieces(parts)
    if len(groups) == 1:
        lines.append("All its parts touch: it is one piece.")
    else:
        lines.append(f"It is in {len(groups)} pieces that do not touch: " +
                     "; ".join(f"[{_names(g)}]" for g in groups) + ".")
    return lines
```

### agent/lib/selftest.sh

```bash
#!/usr/bin/env bash
# The kit's self-test, in a scratch folder: the add-ons turn on, the starter checks clean but for being the
# starter, is described, drawn and saved, and blender-doc answers. With MakeHuman's add-on, a person is made.
set -eu
TOOL="$(realpath "$(dirname "$(realpath "$0")")/../..")"
cd "${JOB:-$(mktemp -d)}"
fail() { echo "$1"; [ -n "${2:-}" ] && printf '%s\n' "$2"; exit 1; }

said="$(bash "$TOOL/agent/lib/bt.sh" addons)" || fail "an add-on did not turn on:" "$said"
printf '%s\n' "$said"

blender-new selftest >/dev/null
said="$(blender-check selftest.py --quiet)" || fail "the starter fails its check:" "$said"
others="$(printf '%s\n' "$said" | grep -v -E "still the starter|^[0-9]+ problem|^$" || true)"
[ -z "$others" ] || fail "the check finds more than that it is the starter:" "$others"
printf '%s\n' "$said" | grep -q "still the starter" || fail "the check does not say the starter is the starter:" "$said"

said="$(blender-describe selftest.py)" || fail "blender-describe failed:" "$said"
printf '%s\n' "$said" | grep -q "one piece" || fail "blender-describe does not see the stool as one piece:" "$said"

printf 'import kit\nkit.box("Box", size=(1, 1, 1), location=(0, 0, 0.5))\nkit.box("Away", size=(0.2, 0.2, 0.2), location=(3, 0, 0.1), color=(1, 0, 0))\n' > apart.py
said="$(blender-check apart.py --quiet)" || fail "a clean script with warnings fails its check:" "$said"
printf '%s\n' "$said" | grep -q "touches nothing" || fail "the check does not say what floats apart:" "$said"
printf '%s\n' "$said" | grep -q "no material" || fail "the check does not say what has no material:" "$said"

printf 'import kit\nprint("built it")\nkit.box("Box", size=(1, 1, 1), location=(0, 0, 0.5), color=(1, 0, 0))\n' > talks.py
said="$(blender-check talks.py --quiet)" || fail "a clean script that prints fails its check:" "$said"
[ -z "$said" ] || fail "the check passes on what a clean script prints, which visor takes for a finding:" "$said"
blender-run talks.py | grep -q "built it" || fail "blender-run does not show what a script prints"

printf 'import kit\nkit.box("Test", size=(1, 1, 1), location=(0, 0, -2))\nprint("probed")\n' > probe_box.py
said="$(blender-check probe_box.py --quiet)" || fail "a probe fails its check:" "$said"
[ -z "$said" ] || fail "the check takes a probe for a model:" "$said"
blender-run probe_box.py | grep -q "probed" || fail "blender-run does not run a probe"

printf 'import bpy\nx = bpy.data.objects["nothing"]\n' > broken.py
said="$(blender-check broken.py --quiet)" && fail "a script that fails passes its check:" "$said"
printf '%s\n' "$said" | grep -q "^broken.py:2: error: KeyError" || fail "an error is not said at its line:" "$said"

said="$(blender-render selftest.py)" || fail "blender-render failed:" "$said"
[ -s out/selftest/selftest.png ] || fail "blender-render drew no picture:" "$said"
[ -s out/selftest/selftest.blend ] || fail "blender-render saved no .blend:" "$said"

blender-doc primitive_cube_add | grep -q "size=" || fail "blender-doc does not know primitive_cube_add"
blender-doc Object select_set | grep -q "select_set" || fail "blender-doc does not know Object.select_set"

if grep -q '"mpfb"' "$TOOL/addons/enabled.json" 2>/dev/null; then
  printf 'import kit\nkit.human("Person", gender=1.0, hair="short02", clothes=["male_casualsuit01", "shoes01"])\n' \
    > person.py
  said="$(blender-check person.py --quiet)" || fail "kit.human fails its check:" "$said"
  said="$(blender-describe person.py)" || fail "blender-describe fails on a person:" "$said"
  printf '%s\n' "$said" | grep -q -E "1\.[6-9][0-9] m high" || fail "the person is not a person's height:" "$said"
  printf '%s\n' "$said" | grep -q "Person short02" || fail "the person has no hair:" "$said"
  printf 'import kit\nkit.box("Seat", size=(0.4, 0.4, 0.04), location=(0, 0, 0.43), color=(0.4, 0.3, 0.2))\n'\
'for x in (-0.18, 0.18):\n    for y in (-0.18, 0.18):\n'\
'        kit.box("Leg", size=(0.04, 0.04, 0.41), location=(x, y, 0.205), color=(0.4, 0.3, 0.2))\n'\
'kit.human("Sitter", location=(0, 0, 0.45), pose="sit")\n' > sitter.py
  said="$(blender-check sitter.py --quiet)" || fail "a sitting person fails its check:" "$said"
  [ -z "$said" ] || fail "a person sitting on a seat is not clean:" "$said"
fi
echo "self-test passed"
```

### agent/lib/setup.sh

```bash
#!/usr/bin/env bash
# Setup, once a version (visor runs it with the tool's folder writable): the add-ons the tool note's
# `Add-ons:` line names, downloaded and unpacked, then this Blender's API listed for blender-doc.
set -eu
TOOL="$(realpath "$(dirname "$(realpath "$0")")/../..")"
version="$(blender -b --factory-startup --python-expr 'import bpy; print("VERSION", bpy.app.version_string)' 2>&1 \
  | sed -n 's/^VERSION //p' | head -n 1)"
[ -n "$version" ] || { echo "Blender did not start: blender -b printed no version"; exit 1; }
echo "Blender $version"
python3 -u "$TOOL/agent/lib/addons.py" "$version"   # -u: each line as it happens, so a slow download shows
bash "$TOOL/agent/lib/bt.sh" api "$TOOL/agent/lists"
```

### agent/lib/stage.py

```python
"""Inside Blender: what a model script built, saved, then framed, lit and drawn from four sides into one picture.

Cycles on the processor, at few samples with denoising: no screen or graphics card needed. The views are
a three-quarter view from the front right, then the front, the right side and the top, square, in a grid
of two by two. Cameras and lights the script made are left out: the kit's own frame every model alike."""
import math
import os

import bpy
import numpy
from mathutils import Vector

import look

SIDE = 512            # pixels, each view
SAMPLES = 24
VIEWS = (("three-quarter", Vector((1.0, -1.25, 0.75)), False), ("front", Vector((0, -1, 0)), True),
         ("right side", Vector((1, 0, 0)), True), ("top", Vector((0, 0, 1)), True))


def _material(name, colour, roughness):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*colour, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    return material


def _settings(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = True
    scene.render.resolution_x = scene.render.resolution_y = SIDE
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"
    # Colours as the script gave them: Blender's default view (AgX) washes them out.
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("Kit sky") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.78, 0.82, 0.88, 1.0)
    background.inputs["Strength"].default_value = 0.9


def _stage(low, high):
    """A floor under the model and a sun over it: the same for every model."""
    size = max((high - low).length, 0.1)
    bpy.ops.mesh.primitive_plane_add(size=size * 30, location=((low.x + high.x) / 2, (low.y + high.y) / 2, low.z))
    floor = bpy.context.active_object
    floor.name = "Kit floor"
    floor.data.materials.append(_material("Kit floor", (0.55, 0.55, 0.56), 0.9))
    sun_data = bpy.data.lights.new("Kit sun", "SUN")
    sun_data.energy = 3.5
    sun_data.angle = math.radians(12)
    sun = bpy.data.objects.new("Kit sun", sun_data)
    sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(35))
    bpy.context.scene.collection.objects.link(sun)


def _camera(low, high, direction, ortho):
    centre, half = (low + high) / 2, (high - low) / 2
    radius = max(half.length, 0.05)
    data = bpy.data.cameras.new("Kit camera")
    camera = bpy.data.objects.new("Kit camera", data)
    bpy.context.scene.collection.objects.link(camera)
    direction = direction.normalized()
    if ortho:
        data.type = "ORTHO"
        # What the camera sees across: the model's extent across the view, with a margin.
        across = [abs(v) for v in (half.x, half.y, half.z)]
        if abs(direction.x) > 0.5:
            span = max(across[1], across[2])
        elif abs(direction.y) > 0.5:
            span = max(across[0], across[2])
        else:
            span = max(across[0], across[1])
        data.ortho_scale = max(span * 2 * 1.2, 0.05)
        distance = radius * 4
    else:
        data.lens = 50
        fov = 2 * math.atan(data.sensor_width / 2 / data.lens)
        distance = radius / math.sin(fov / 2) * 1.08
    data.clip_start = max(distance / 1000, 0.001)
    data.clip_end = distance * 10 + radius * 10
    camera.location = centre + direction * distance
    camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    return camera


def _stitch(paths, target):
    """Views, side by side, two by two, into one PNG."""
    images = [bpy.data.images.load(p) for p in paths]
    grid = numpy.ones((SIDE * 2, SIDE * 2, 4), dtype=numpy.float32)
    for i, image in enumerate(images):
        pixels = numpy.empty(SIDE * SIDE * 4, dtype=numpy.float32)
        image.pixels.foreach_get(pixels)
        pixels = pixels.reshape(SIDE, SIDE, 4)
        row, col = divmod(i, 2)
        # Blender's rows run from the bottom up: the first view goes top left.
        grid[(1 - row) * SIDE:(2 - row) * SIDE, col * SIDE:(col + 1) * SIDE] = pixels
    sheet = bpy.data.images.new("Kit sheet", SIDE * 2, SIDE * 2, alpha=True)
    sheet.pixels.foreach_set(grid.ravel())
    sheet.filepath_raw = target
    sheet.file_format = "PNG"
    sheet.save()


def render(name, out):
    """Save the model as out/NAME.blend, then draw it into out/NAME.png. Returns the lines to print, and
    whether it drew."""
    parts, _ = look.facts()
    if not parts:
        return [f"{name}: nothing to draw: the script builds nothing that can be seen"], False
    os.makedirs(out, exist_ok=True)
    stem = name[:-3] if name.endswith(".py") else name
    blend = os.path.join(out, stem + ".blend")
    for obj in [o for o in bpy.context.scene.objects if o.type in ("CAMERA", "LIGHT")]:
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.preferences.filepaths.save_version = 0   # no NAME.blend1 beside it
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(blend), copy=True)
    low, high = look.bounds(parts)
    scene = bpy.context.scene
    _settings(scene)
    _stage(low, high)
    views = []
    for i, (label, direction, ortho) in enumerate(VIEWS):
        scene.camera = _camera(low, high, direction, ortho)
        path = os.path.abspath(os.path.join(out, f".view-{i}.png"))
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        views.append(path)
    picture = os.path.join(out, stem + ".png")
    _stitch(views, os.path.abspath(picture))
    for path in views:
        os.remove(path)
    return [f"Drew {picture}: {', '.join(v[0] for v in VIEWS)} (top left to bottom right); saved {blend}"], True
```

### agent/lib/tool.py

```python
"""blender-new, blender-doc and blender-guide: plain Python, no Blender started, so they answer at once.

blender-doc searches the lists setup wrote from the Blender installed (api.py, in agent/lists/)."""
import os
import re
import shutil
import sys

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTS = os.path.join(AGENT, "lists")
TOPICS = os.path.join(AGENT, "topics")
HELP = ("-h", "--help")
MOST = 60   # lines blender-doc prints at most


def new(args):
    if len(args) != 1 or args[0] in HELP:
        print("usage: blender-new NAME\nWrites NAME.py, a small model that passes blender-check. Start here.")
        return 0 if args and args[0] in HELP else 2
    name = args[0][:-3] if args[0].endswith(".py") else args[0]
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        print(f"{name}: a model's NAME is letters, digits and _, starting with a letter: chair, red_car")
        return 2
    target = name + ".py"
    if os.path.exists(target):
        print(f"{target} exists already, and blender-new won't overwrite it. Edit it, or pick another NAME.")
        return 1
    shutil.copyfile(os.path.join(AGENT, "starter.py"), target)
    print(f"Wrote {target}: a small stool that passes blender-check. Read it, then make it the model asked for.")
    return 0


def _read(filename):
    try:
        with open(os.path.join(LISTS, filename), encoding="utf-8") as f:
            return f.read().splitlines()
    except OSError:
        return []


def _classes(lines):
    """{name: (its line, [its member lines])} from types.txt."""
    found, current = {}, None
    for line in lines:
        if line.startswith("class "):
            name = re.match(r"class (\w+)", line).group(1)
            current = found[name] = (line, [])
        elif current is not None:
            current[1].append(line)
    return found


def _bases(classes, name):
    chain = []
    while name in classes:
        chain.append(name)
        base = re.match(r"class \w+\((\w+)\)", classes[name][0])
        name = base.group(1) if base else None
    return chain


def doc(args):
    if not args or args[0] in HELP:
        print("usage: blender-doc WHAT [WORD]\n"
              "  blender-doc Object            what an Object has: its own properties and functions\n"
              "  blender-doc Object loc        what an Object and the classes it comes from have, named *loc*\n"
              "  blender-doc primitive_cube_add   an operator's parameters, with their defaults\n"
              "  blender-doc mesh.primitive    every operator whose name starts so\n"
              "  blender-doc bmesh create      bmesh.ops functions named *create*\n"
              "  blender-doc select_set        which classes have it\n"
              "Exact for the Blender installed here. The kit's own helpers: blender-guide kit")
        return 0 if args else 2
    types, ops, bm = _read("types.txt"), _read("ops.txt"), _read("bmesh.txt")
    if not types:
        print("blender-doc has no lists: setup writes them (agent/lib/api.py); ask the owner to install the tool "
              "again.")
        return 1
    classes = _classes(types)
    what = args[0].removeprefix("bpy.types.").removeprefix("bpy.ops.")
    word = " ".join(args[1:]).lower()
    out = []
    if what == "bmesh":
        out = [line for line in bm if word in line.lower()]
    elif what in classes:
        chain = _bases(classes, what)
        if word:
            for name in chain:
                out += [f"{name}{line.strip()}" for line in classes[name][1] if word in line.lower()]
        else:
            out = [classes[what][0]] + classes[what][1]
            if len(chain) > 1:
                out.append(f"  (and what {', then '.join(chain[1:])} have: blender-doc {chain[1]})")
    else:
        dotted = what if "." in what else None
        out = [line for line in ops if (line.startswith(f"bpy.ops.{dotted}") if dotted
                                        else re.search(rf"\.{re.escape(what)}\(", line))]
        if not out:
            out = [f"{name}.{what}" for name, (_, members) in classes.items()
                   if any(re.match(rf"  \.{re.escape(what)}\b", m) for m in members)]
            if out:
                out = [f"{what} is in: " + ", ".join(sorted(out)[:40])]
        if not out:
            low = what.lower()
            out = ([line for line in ops if low in line.split("(")[0].lower()] +
                   [line for line in bm if low in line.split(":")[0].lower()] +
                   [c for c in classes if low in c.lower()])
    if not out:
        print(f'Nothing called "{args[0]}" in this Blender. Try a shorter word, or a class name: blender-doc Object')
        return 1
    print("\n".join(out[:MOST]))
    if len(out) > MOST:
        print(f"... and {len(out) - MOST} more: add a WORD to narrow it")
    return 0


def guide(args):
    topics = sorted(f[:-3] for f in os.listdir(TOPICS) if f.endswith(".md")) if os.path.isdir(TOPICS) else []
    if not args or args[0] in HELP or args[0] not in topics:
        if args and args[0] not in HELP:
            print(f'No topic called "{args[0]}". The topics:')
        for topic in topics:
            with open(os.path.join(TOPICS, topic + ".md"), encoding="utf-8") as f:
                first = f.readline().lstrip("# ").strip()
            print(f"{topic}: {first}")
        return 0 if not args or args[0] in HELP else 2
    with open(os.path.join(TOPICS, args[0] + ".md"), encoding="utf-8") as f:
        print(f.read().rstrip())
    return 0


if __name__ == "__main__":
    sys.exit({"new": new, "doc": doc, "guide": guide}[sys.argv[1]](sys.argv[2:]))
```

### agent/starter.py

```python
"""A small wooden stool: the kit's starter. Make it the model you were asked for.

Sizes are in metres. z is up, the model stands on z = 0, and its front faces -y (the front view).
Every part should touch the part it hangs on: blender-check says what floats."""
import kit

WOOD = (0.55, 0.36, 0.2)
SEAT_HEIGHT = 0.45

seat = kit.cylinder("Seat", radius=0.18, depth=0.04, location=(0, 0, SEAT_HEIGHT - 0.02), color=WOOD)
kit.bevel(seat, 0.006)

# Three legs, spread under the seat, from the floor up to its underside.
for i, (x, y) in enumerate([(0.11, 0.0), (-0.055, 0.095), (-0.055, -0.095)], start=1):
    kit.cylinder(f"Leg {i}", radius=0.018, depth=SEAT_HEIGHT - 0.04, location=(x, y, (SEAT_HEIGHT - 0.04) / 2),
                 color=WOOD)
```

### agent/topics/kit.md

````markdown
# kit: the kit's helpers, in full

`import kit` in a model script. Every shape is made at its real size in metres, centred on `location`,
turned by `rotation` (x, y, z) in degrees, put in the scene, and returned. `color` is (r, g, b), 0 to 1;
left out, the part has no material yet (the check says so).

- `kit.box(name, size=(x, y, z), location=(0, 0, 0), rotation=(0, 0, 0), color=None)`
- `kit.cylinder(name, radius=0.5, depth=1.0, location, rotation, color, segments=32)`: standing along z;
  `depth` is its height.
- `kit.cone(name, radius=0.5, radius_top=0.0, depth=1.0, location, rotation, color, segments=32)`: a
  `radius_top` above 0 makes a cylinder narrower at the top (a lampshade, a cup).
- `kit.sphere(name, radius=0.5, location, rotation, color, segments=32)`: shaded smooth.
- `kit.material(obj, color, roughness=0.5, metallic=0.0, name=None)`: a plain material, replacing the
  part's own. Low roughness is shiny (0.1 glossy paint), metallic 1.0 is metal.
- `kit.smooth(obj)`: curved parts look curved, not faceted.
- `kit.bevel(obj, width=0.005, segments=2)`: rounds the edges a little; the size stays.
- `kit.human(...)`: a person, with MakeHuman: `blender-guide makehuman`.

A part turned on its side: `kit.cylinder("Rung", radius=0.012, depth=0.4, location=(0, 0.2, 0.2),
rotation=(0, 90, 0))` lies along x; `rotation=(90, 0, 0)` lies along y.

A row of the same part: a loop.
```python
for i in range(4):
    kit.box(f"Slat {i + 1}", size=(0.4, 0.02, 0.06), location=(0, 0.2, 0.55 + i * 0.1), color=WOOD)
```

Names: give each part a name that says what it is ("Seat", "Leg 1"): the description and the check use
them, and so does the owner.
````

### agent/topics/makehuman.md

````markdown
# makehuman: people, with MakeHuman's add-on

When the tool has MakeHuman's add-on (the owner's choice), `kit.human` makes a person: a whole body,
skinned, with eyes, about 1.6 to 1.9 m tall, facing -y (the front view). Without it, kit.human says so:
say it in your answer, or build the figure from the kit's shapes.

```python
import kit
person = kit.human("Anna", gender=0.0, age=0.4, muscle=0.5, weight=0.45, height=0.5,
                   location=(0, 0, 0), hair="long01", clothes=["female_casualsuit01", "shoes01"])
```
- `gender`: 0.0 female, 1.0 male, between for between. `age`: 0.5 is about 25 years, 0.0 a child, 1.0 old.
- `muscle`, `weight`, `height`: 0.0 to 1.0, 0.5 the average.
- `skin=True` picks a skin for the sex and age; or name one, e.g. `skin="young_african_male"`.
- `hair`: one name. `clothes`: a name or a list of them; shoes are clothes too.
- Names of what this tool has: `kit.assets("hair")`, `kit.assets("clothes")`, `kit.assets("skins")`.
  Print them in a probe (`blender-run`). Among them: hair `short02`, `bob01`, `long01`, `ponytail01`,
  `afro01`; clothes `male_casualsuit01` to `06`, `female_casualsuit01`, `female_elegantsuit01`,
  `male_worksuit01`, `shoes01` to `06`, `fedora01`.
- `rotation=(0, 0, 180)` turns the person round to face +y; `(0, 0, 90)` to face +x.

**Standing** (`pose=None`, MakeHuman's own pose, arms held out a little): `location` is the point on the
floor between the feet.

**Sitting** (`pose="sit"`: thighs forward, knees bent, arms down): `location` is the point on the seat the
person sits on, its top surface. Make the seat first, then put the person on it:
```python
seat = kit.box("Seat", size=(0.45, 0.45, 0.04), location=(0, 0, 0.45), color=(0.3, 0.2, 0.1))
kit.human("Anna", gender=0.0, location=(0, 0.05, 0.47), pose="sit")   # 0.47: the seat's top
```
The feet hang where the legs put them: a seat about 0.45 m high puts them on the floor.

`pose="arms down"`: standing, arms by the sides.

The body is one part, named as you name it; its eyes, hair and clothes are parts of their own, on it
("Anna eyes", "Anna long01"). The description shows each.
````

### agent/topics/materials.md

````markdown
# materials: colour and finish

`kit.material(obj, (r, g, b), roughness=0.5, metallic=0.0)` covers most things:
- wood: `(0.55, 0.36, 0.2)`, roughness 0.6; dark wood `(0.25, 0.15, 0.08)`
- painted metal: any colour, roughness 0.35; bare steel `(0.75, 0.75, 0.77)`, metallic 1.0, roughness 0.3
- brass `(0.85, 0.65, 0.3)`, metallic 1.0, roughness 0.25
- fabric: roughness 0.9; plastic: roughness 0.4; glossy paint or ceramic: roughness 0.15
- rubber or tyres: `(0.03, 0.03, 0.03)`, roughness 0.8

A part of several colours is several parts, each with its own material.

**Blender's own material nodes**, for more: every material has a "Principled BSDF" node. Its inputs were
renamed in Blender 4, and old examples use the old names:
- "Specular" is "Specular IOR Level"; "Subsurface" is "Subsurface Weight"
- "Transmission" is "Transmission Weight" (glass: 1.0, with roughness 0.0)
- "Emission" is "Emission Color", with "Emission Strength" (a lamp's bulb: strength 5)
- "Clearcoat" is "Coat Weight"; "Sheen" is "Sheen Weight"
```python
mat = kit.material(bulb, (1.0, 0.95, 0.8))
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Emission Color"].default_value = (1.0, 0.9, 0.7, 1.0)
bsdf.inputs["Emission Strength"].default_value = 5.0
```
`print(bsdf.inputs.keys())` in a probe (`blender-run`) lists every input this Blender has.

No textures or images here: colour and finish only.
````

### agent/topics/shapes.md

````markdown
# shapes: other shapes, with bmesh, operators and modifiers

**Blender's own shapes.** The `primitive_*_add` operators work here: each adds a part, selected and
active, at `location`. Look up their parameters first: `blender-doc mesh.primitive`.
```python
import bpy, kit
bpy.ops.mesh.primitive_torus_add(major_radius=0.04, minor_radius=0.008, location=(0.06, 0, 0.05),
                                 rotation=(1.5708, 0, 0))   # radians here, not degrees
handle = bpy.context.active_object
handle.name = "Handle"
kit.material(handle, (0.9, 0.9, 0.85))
```

**A shape from its corners.** List the vertices (x, y, z) and the faces (each a list of vertex numbers,
counter-clockwise seen from outside):
```python
import bpy
verts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0.5, 0.5, 0.8)]
faces = [(0, 3, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]
mesh = bpy.data.meshes.new("Roof")
mesh.from_pydata(verts, [], faces)
roof = bpy.data.objects.new("Roof", mesh)
bpy.context.collection.objects.link(roof)
```

**bmesh**, to change a shape: extrude, inset, scale parts of it. `blender-doc bmesh extrude` lists the
functions; each takes the bmesh first, then names.
```python
import bmesh, bpy, kit
mesh = bpy.data.meshes.new("Vase")
bm = bmesh.new()
bmesh.ops.create_circle(bm, cap_ends=True, segments=32, radius=0.1)
grown = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
top = [g for g in grown["geom"] if isinstance(g, bmesh.types.BMVert)]
bmesh.ops.translate(bm, vec=(0, 0, 0.3), verts=top)
bmesh.ops.scale(bm, vec=(0.7, 0.7, 1), verts=top)     # narrower at the top
bm.to_mesh(mesh)
bm.free()
vase = bpy.data.objects.new("Vase", mesh)
bpy.context.collection.objects.link(vase)
kit.material(vase, (0.2, 0.4, 0.7), roughness=0.15)
```

**Modifiers** change a part without changing its mesh: `obj.modifiers.new(name, TYPE)`.
- `"MIRROR"`: the other half, mirrored across x (build one side of a symmetric thing).
- `"ARRAY"`: copies in a row: `.count`, `.relative_offset_displace = (1.1, 0, 0)`.
- `"SUBSURF"`: smoother and rounder: `.levels = 2` (each level is four times the faces).
- `"SOLIDIFY"`: gives a flat surface a thickness: `.thickness = 0.005`.
- `"BOOLEAN"`: cuts one part out of another: `.operation = "DIFFERENCE"`, `.object = cutter`; then hide
  the cutter from the pictures with `cutter.hide_render = True`.
````
