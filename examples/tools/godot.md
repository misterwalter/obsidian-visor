## About

Godot 4, the game engine, for agents working on Godot projects: from Flathub, kept up to date by visor.

What a round with it gets:

- **Before the agent starts**, the project's import cache is built.
- **As the agent saves a script**, every script is compiled, and the agent is told what no longer compiles, and again when it does.
- **Its tests** are the project's GUT suite (GUT 9.x in `addons/gut/`, and a `.gutconfig.json`), run before the agent starts and after it is done, when the project's own note gives no `Tests:` of its own.
- **Its commands**: `godot-check`, `gut-test`, `godot-run`, `godot-doc`, `godot-import`, and `godot` itself, headless, in a sandbox of its own with the project and nothing else.
- **Rules** for a Godot project with no `AGENTS.md` of its own: typed GDScript, scenes, tests and probes.

To give it to every round on a Godot project, write `Tools: godot` in that project's note.

## Settings

Flatpak: godot = org.godotengine.Godot
Network: vpn

- [ ] Fetch

## Guide

### Godot 4, not Godot 3
This project is written for Godot 4. Much of what is written about Godot describes Godot 3, and its syntax no longer compiles:
- `setget` is gone. Write `var speed : float = 0.25: set = set_speed`.
- `export var` and `onready var` are now `@export var` and `@onready var`.
- `yield(...)` is now `await`.
- `connect("signal", self, "_method")` is now `signal_name.connect(_method)`.
- In a shader, `hint_color` is now `source_color`, and comments are `//`, never `#`.
- A `ShaderMaterial` takes its shader from a file: `material.shader = preload("res://shaders/x.gdshader")`.
When an error surprises you, look at how the project's own scripts do the same thing, and copy that.
Before you call a method or set a property you are not sure of, look it up: `godot-doc Node2D` lists that class's own methods, properties and signals, one line each, exact for the Godot this project runs on; `godot-doc Node2D look` finds the members whose name holds "look" in Node2D and every class it inherits from; `godot-doc look_at` says which classes have it.

### Checking your work
Godot runs here headless, in a sandbox of its own, with no screen: `godot --headless --path . ...` works, but these commands do what you need, and say plainly what went wrong. They take no other options.
- `godot-check FILE` compiles one script or shader and prints its errors with file and line, for example `godot-check scripts/player.gd` or `godot-check shaders/water.gdshader`. Use it after every edit, on every file you change, not only on new ones. It takes a few seconds.
- `gut-test --only FILE` runs the test files whose name contains FILE, for example `gut-test --only test_inventory`.
- `gut-test --test NAME` runs the test functions whose name contains NAME, in any file, for example `gut-test --test test_player_jumps`.
- `gut-test` runs the whole suite. It takes under a minute.
- `godot-import` rebuilds the import cache. Run it after adding a script, scene or asset, before the tests.
- `godot-run FILE` runs one script headless and prints what it printed: a probe, to find out how something behaves instead of guessing. It runs for at most two minutes.

### Probes
To learn something about the project (what a scene holds, a node's properties, what a function returns), write a small script in `probes/`, run it with `godot-run`, and read what it prints. A probe extends SceneTree and ends by calling `quit()`:
```gdscript
extends SceneTree

func _initialize() -> void:
	var player = load("res://scenes/player.tscn").instantiate()
	print("speed: ", player.speed)
	for child in player.get_children():
		print(child.name, " ", child.get_class())
	quit()
```
Print only what you need to know. Delete a probe once it has told you what you wanted, unless it is worth keeping as a test.

When a test run fails, narrow it with `--only` or `--test` and read the first error before changing anything.
When a test you wrote fails, decide first whether the code or the test is wrong. Never change what the owner asked for, such as a speed or a threshold, only to make your own test pass.

## Rules

- Use snake_case for files, functions and variables; PascalCase for `class_name` and node names.
- GDScript should always be explicitly typed. Don't use `var speed := 200.0` or `func jump()`. Use explicitly typed: `var speed : float = 200.0`, `func jump() -> void:`. Avoid using the := operator as it makes code less obvious. Write out types to make code more readable. `var pos : Vector2 = Vector2.ZERO` might seem dumb, but it's better to be dumb than confusing.
- Comment to document summaries of functionality, lessons learned, decisions, and exceptions.
- Avoid special cases and embrace emergent behavior. Almost everything that you write is a game that is meant to have multiple interlocking systems producing exciting and dynamic results. If you are trying to make a fire spread across a field, don't try to animate or time out when each patch of grass would catch fire, instead build or use a fire system that can have fire spreading.
- One scene, one job. Keep scenes small, each with the script that runs it beside it.
- What a thing is made of (its model, collision shapes, child nodes) lives in its scene, not its script. A script adds behaviour to what its scene already holds, and never creates its own parts in `_ready()`. For example, `vehicle.gd` must not add a vehicle model; `vehicle.tscn` holds the model as a child, so `car.tscn`, `plane.tscn`, and `bike.tscn` can all inherit it and swap the model. Spawning things while the game runs is fine, by instancing their scene: `preload("res://pickup.tscn").instantiate()`. Only tests and probes build nodes in code.
- To make a new scene, or rearrange a big one, write a probe that builds it once and saves it with `PackedScene.pack()` and `ResourceSaver.save()`, then delete the probe. Otherwise, change a `.tscn` only by small, exact edits: a property's value, a node's script.
- Never embed shaders into scripts or scenes, use shader resources instead.
- When assembling visuals, don't sweat the making things look good unless instructed to. Just use GradientTexture2D and NoiseTexture2D when working on 2D aspects and CSGBox3D, CSGSphere3D, and CSGCylinder3D as well as MeshInstance3D with BoxMesh and SphereMesh and similar for 3D.
- Similarly, don't worry about generating sounds or music, just create spaces for them with AudioStreamPlayer and the like in the project so humans can slot them in later.
- A value someone will want to tune is an `@export` variable, not a number buried in code.
- Use a signal when a node tells others something happened; call a method when one node asks another to act.
- Paths are `res://` paths. Never write in `.godot/`: it is the editor's cache.
- Tests go in `test/`, named `test_*.gd`, extending `GutTest`. A bug you fix gets a test that would have caught it.
- Probes go in `probes/`. Delete one once it has answered; one worth keeping becomes a test in `test/`.

## Setup

```bash
# The class reference, dumped by this Godot itself, once for each version installed (godot-doc reads it).
mkdir -p {tool}/docs
godot --headless --doctool {tool}/docs > {tool}/docs.log 2>&1
find {tool}/docs -name Node.xml | grep -q . || { echo "Godot did not dump its class reference:"; tail -n 5 {tool}/docs.log; exit 1; }
```

## Self-test

```bash
# A tiny project: a script that compiles, one that does not, a probe, and the class reference.
cd {job}
printf 'config_version=5\n\n[application]\n\nconfig/name="selftest"\n' > project.godot
printf 'extends Node\n\nfunc speed() -> float:\n\treturn 2.0\n' > good.gd
printf 'extends Node\n\nfunc speed() -> float:\n\treturn undefined_name\n' > bad.gd
printf 'extends SceneTree\n\nfunc _initialize() -> void:\n\tprint("probe says hi")\n\tquit()\n' > probe.gd
godot-import > /dev/null 2>&1
godot-check good.gd | grep -q "CHECK PASSED" || { echo "godot-check failed a good script"; godot-check good.gd; exit 1; }
if godot-check bad.gd > bad.txt; then echo "godot-check passed a broken script"; cat bad.txt; exit 1; fi
godot-run probe.gd | grep -q "probe says hi" || { echo "godot-run printed nothing"; godot-run probe.gd; exit 1; }
godot-check-all > all.txt && { echo "godot-check-all passed a broken project"; cat all.txt; exit 1; }
grep -q "res://bad.gd:" all.txt || { echo "godot-check-all named no file"; cat all.txt; exit 1; }
godot-doc Node2D | grep -q position || { echo "godot-doc knows no Node2D"; godot-doc Node2D; exit 1; }
echo "self-test passed"
```

## Prepare

```bash
# The import cache, built before the agent starts: without it, class_name lookups fail.
cd {job}
[ -f project.godot ] || exit 0
godot-import
```

## Check (*.gd)

```bash
# Every script, compiled at once whenever one has changed; silent when they all compile.
cd {job}
[ -f project.godot ] || exit 0
said="$(godot-check-all)" || { printf '%s\n' "$said"; exit 1; }
```

## Tests

```bash
# The project's GUT tests, before the agent starts and after it is done.
cd {job}
gut-test
```

## Commands

### gut-test

```bash
# Runs the project's GUT tests, headless: --only NAME for the files whose name holds NAME, --test NAME for the tests
# Usage: gut-test [--only NAME | --test NAME]. Exit status 0 means tests ran and every one passed.
set -u
. /opt/tools/godot/lib/project.sh
select=()
if [ $# -gt 0 ]; then
  case "$1" in
    --only) flag="-gselect" ;;
    --test) flag="-gunit_test_name" ;;
    --help|-h) sed -n '2,3p' "$0" | sed 's/^# //'; exit 0 ;;
    *) echo "gut-test: unknown option: $1" >&2; exit 2 ;;
  esac
  name="${2:?$1 needs a name}"
  [[ "$name" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "gut-test: not a name: $name" >&2; exit 2; }
  select=("$flag=$name")
fi
# What GUT needs, said plainly before Godot is started: its own errors about a missing script say little.
if [ ! -f "$proj/addons/gut/gut_cmdln.gd" ]; then
  echo "gut-test: FAILED: GUT is not in this project's addons/gut/. Put GUT 9.x, the release for Godot 4"
  echo "gut-test: (github.com/bitwes/Gut), in addons/gut/ and commit it."
  exit 1
fi
if [ ! -f "$proj/.gutconfig.json" ]; then
  echo "gut-test: FAILED: the project has no .gutconfig.json, so GUT has no folders to look for tests in."
  echo 'gut-test: Add one at its top, such as {"dirs": ["res://test/"], "include_subdirs": true}.'
  exit 1
fi
output="$(godot --headless --path "$proj" -s res://addons/gut/gut_cmdln.gd -gexit "${select[@]}" 2>&1)"
status=$?
printf '%s\n' "$output"
# GUT exits 0 when a name matches no test file, which would read as a pass.
if [ "$status" = 0 ] && ! grep -qaE '^Tests +[1-9]' <<< "$output"; then
  echo "gut-test: FAILED: no tests ran. --only takes part of a test FILE's name;"
  echo "gut-test: --test takes part of a test FUNCTION's name."
  exit 1
fi
exit "$status"
```

### godot-check

```bash
# Compiles one script (.gd) or shader (.gdshader) in the running project and prints its errors, with file and line
# Usage: godot-check FILE, as res://scripts/x.gd, scripts/x.gd or its whole path. Exit status 0 means it compiled.
set -u
[ "${1:-}" = --help ] && { sed -n '2,3p' "$0" | sed 's/^# //'; exit 0; }
[ $# -eq 1 ] || { echo "usage: godot-check FILE" >&2; exit 2; }
. /opt/tools/godot/lib/project.sh
script="${1#res://}"; script="${script#"$proj"/}"
[[ "$script" =~ ^[A-Za-z0-9_./-]+\.(gd|gdshader)$ ]] && [[ "$script" != /* ]] && [[ "/$script/" != *"/../"* ]] \
  || { echo "godot-check: not a script or shader inside the project: $1" >&2; exit 2; }
checker=/opt/tools/godot/lib/check_script.gd
output="$(godot --headless --path "$proj" -s "$checker" -- "res://$script" 2>&1)"
status=$?
# Drop the lines that point into the checker itself, and say each thing once: a broken script is compiled twice
# on the way to the verdict.
output="$(grep -av -e 'GDScript backtrace' -e 'check_script\.gd' <<< "$output" | awk '!seen[$0]++')"
# A shader's verdict is read from what the engine printed while compiling it.
if grep -qaE '^CHECK COMPILED: ' <<< "$output"; then
  if grep -qaE 'SHADER ERROR|Shader compilation failed' <<< "$output"; then
    output="$(grep -av '^CHECK COMPILED: ' <<< "$output")
CHECK FAILED: res://$script did not compile. The errors are above."
    status=1
  else
    output="$(grep -av '^CHECK COMPILED: ' <<< "$output")
CHECK PASSED: res://$script compiles."
  fi
fi
printf '%s\n' "$output"
# The verdict must be there in words as well as in the exit status: a Godot that died before giving one failed.
if ! grep -qaE '^CHECK (PASSED|FAILED): ' <<< "$output"; then
  echo "godot-check: FAILED: Godot gave no verdict"
  exit 1
fi
if [ "$status" = 0 ] && ! grep -qaE '^CHECK PASSED: ' <<< "$output"; then
  echo "godot-check: FAILED: exit status 0 without a pass"
  exit 1
fi
exit "$status"
```

### godot-check-all

```bash
# Compiles every script of the project (not addons/) in one start of Godot, and says each error once, a line each
# Usage: godot-check-all. Prints "res://scripts/x.gd:3: Parse Error: ..." for each, then how many were checked.
set -u
[ "${1:-}" = --help ] && { sed -n '2,3p' "$0" | sed 's/^# //'; exit 0; }
. /opt/tools/godot/lib/project.sh
output="$(godot --headless --path "$proj" -s /opt/tools/godot/lib/check_all.gd 2>&1)"
status=$?
# Godot says an error on one line and where it was on the next: one line for both, each said once.
awk '
  /^SCRIPT ERROR: / { error = substr($0, 15); next }
  error != "" && /^ *at: .*\(res:\/\/[^)]*\)/ {
    where = $0; sub(/.*\(/, "", where); sub(/\).*/, "", where)
    if (where !~ /check_all\.gd/) { line = where ": " error; if (!seen[line]++) print line }
    error = ""; next
  }
  /^CHECKED [0-9]+ scripts/ { verdict = $0 }
  END { if (verdict != "") print verdict }
' <<< "$output"
if ! grep -qaE '^CHECKED [0-9]+ scripts' <<< "$output"; then
  echo "godot-check-all: FAILED: Godot gave no verdict: $(tail -n 2 <<< "$output" | paste -sd' ' -)"
  exit 1
fi
exit "$status"
```

### godot-run

```bash
# Runs one GDScript headless in the project and prints what it printed: a probe, to see how something behaves
# Usage: godot-run FILE. The script extends SceneTree and ends with quit(); it may run for two minutes.
set -u
[ "${1:-}" = --help ] && { sed -n '2,3p' "$0" | sed 's/^# //'; exit 0; }
[ $# -eq 1 ] || { echo "usage: godot-run FILE" >&2; exit 2; }
. /opt/tools/godot/lib/project.sh
LIMIT=120; HEAD=80; TAIL=120
script="${1#res://}"; script="${script#"$proj"/}"
[[ "$script" =~ ^[A-Za-z0-9_./-]+\.gd$ ]] && [[ "$script" != /* ]] && [[ "/$script/" != *"/../"* ]] \
  || { echo "godot-run: not a .gd script inside the project: $1" >&2; exit 2; }
[ -f "$proj/$script" ] || { echo "godot-run: there is no $script in the project" >&2; exit 2; }
output="$(timeout --kill-after=10 "$LIMIT" godot --headless --path "$proj" -s "res://$script" 2>&1)"
status=$?
lines="$(wc -l <<< "$output")"
if [ "$lines" -gt $((HEAD + TAIL)) ]; then
  head -n "$HEAD" <<< "$output"
  echo "... ($((lines - HEAD - TAIL)) lines left out: print less, or only what you need to know) ..."
  tail -n "$TAIL" <<< "$output"
else
  printf '%s\n' "$output"
fi
if [ "$status" = 124 ] || [ "$status" = 137 ]; then
  echo "godot-run: STOPPED after ${LIMIT} seconds. A probe must end itself: call quit() when it has printed what"
  echo "godot-run: it needs, for example at the end of _initialize()."
fi
exit "$status"
```

### godot-doc

```bash
# The class reference for this Godot, short: a class's members, those holding a word, or the classes with one
# Usage: godot-doc CLASS | godot-doc CLASS WORD | godot-doc WORD
set -u
[ "${1:-}" = --help ] && { sed -n '2,3p' "$0" | sed 's/^# //'; exit 0; }
[ $# -ge 1 ] && [ $# -le 2 ] || { echo "usage: godot-doc CLASS | godot-doc CLASS WORD | godot-doc WORD" >&2; exit 2; }
for word in "$@"; do
  [[ "$word" =~ ^[A-Za-z0-9_@]+$ ]] || { echo "godot-doc: not a name: $word" >&2; exit 2; }
done
exec python3 /opt/tools/godot/lib/godot_doc.py /opt/tools/godot/docs "$@"
```

### godot-import

```bash
# Rebuilds the project's import cache (.godot/): run it after adding a script, scene or asset, before the tests
# Usage: godot-import
set -u
[ "${1:-}" = --help ] && { sed -n '2,3p' "$0" | sed 's/^# //'; exit 0; }
. /opt/tools/godot/lib/project.sh
exec godot --headless --path "$proj" --import
```

## Files

### lib/project.sh

```bash
# Where the Godot project is: the folder holding project.godot, here or above. Sourced by the commands.
proj="$PWD"
while [ "$proj" != / ] && [ ! -f "$proj/project.godot" ]; do proj="$(dirname "$proj")"; done
if [ ! -f "$proj/project.godot" ]; then
  echo "$(basename "$0"): there is no project.godot in $PWD or above it: run this inside a Godot project" >&2
  exit 2
fi
```

### lib/check_script.gd

```gdscript
extends SceneTree
## Loads one script the way the running project would, autoloads and all, and says
## whether it compiled. Hands one shader to the shader compiler.
##
## Godot's own --check-only is no use for this: it parses before the project's
## autoloads exist, so it fails a good script that names one and can exit 0 on a
## script that did not compile.
##
##   godot --headless --path <project> -s <this file> -- res://path/to/file
##
## Exit status: 0 compiled, 1 did not, 2 called wrongly. The engine prints the
## errors themselves, with file and line, above the verdict.
##
## A shader is different. The engine compiles it, prints any errors, and offers
## no way to ask afterwards whether it worked. So for a shader this prints
## CHECK COMPILED and leaves the verdict to bin/godot-check, which reads what
## the engine printed.


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() != 1:
		printerr("check_script: expected one script path, got %d" % args.size())
		quit(2)
		return
	var path := args[0]
	if not FileAccess.file_exists(path):
		print("CHECK FAILED: no such file: %s" % path)
		quit(1)
		return
	if path.ends_with(".gdshader"):
		var shader := Shader.new()
		shader.code = FileAccess.get_file_as_string(path)
		# Setting the code compiles nothing. Asking for the uniforms does, and that
		# is when the engine prints the errors.
		shader.get_shader_uniform_list()
		print("CHECK COMPILED: %s" % path)
		quit(0)
		return
	# Read from disk, never from a cache: the file has usually just been edited.
	var script := ResourceLoader.load(path, "", ResourceLoader.CACHE_MODE_IGNORE) as Script
	if script == null or not _compiled(script):
		print("CHECK FAILED: %s did not compile. The errors are above." % path)
		quit(1)
		return
	print("CHECK PASSED: %s compiles." % path)
	quit(0)


## A script that did not compile is still handed back by the loader, as an empty
## shell, so being handed one proves nothing. One that can be instantiated did
## compile. One that cannot is either broken or abstract, and compiling it again
## is the call that says which.
func _compiled(script: Script) -> bool:
	return script.can_instantiate() or script.reload() == OK
```

### lib/check_all.gd

```gdscript
extends SceneTree
## Loads every script of the project, as the running project would, autoloads and all, and says which did
## not compile: check_script.gd for all of them at once, in one start of Godot. A plugin's scripts, in
## addons/, are not the project's, and are left alone.
##
##   godot --headless --path <project> -s <this file>
##
## Prints "CHECK FAILED: <path>" for each that did not compile, then "CHECKED <n> scripts, <m> did not
## compile". The engine prints each error itself, with file and line. Exit status: 0 all compiled, 1 not.


func _initialize() -> void:
	var paths := _scripts("res://")
	var failed := 0
	for path in paths:
		# Read from disk, never from a cache: the file has usually just been edited.
		var script := ResourceLoader.load(path, "", ResourceLoader.CACHE_MODE_IGNORE) as Script
		if script == null or not (script.can_instantiate() or script.reload() == OK):
			print("CHECK FAILED: %s" % path)
			failed += 1
	print("CHECKED %d scripts, %d did not compile" % [paths.size(), failed])
	quit(1 if failed else 0)


func _scripts(folder: String) -> PackedStringArray:
	var found := PackedStringArray()
	for name in DirAccess.get_files_at(folder):
		if name.ends_with(".gd"):
			found.append(folder.path_join(name))
	for sub in DirAccess.get_directories_at(folder):
		if sub.begins_with(".") or (folder == "res://" and sub == "addons"):
			continue
		found.append_array(_scripts(folder.path_join(sub)))
	return found
```

### lib/godot_doc.py

```python
#!/usr/bin/env python3
"""The Godot class reference, short: what godot-doc prints, from the XML that the installed Godot's
--doctool dumps (exact for that version: signatures, properties, signals, constants; Godot keeps the
descriptions to its editor, so there are none).

    godot_doc.py DOCS CLASS          a class's own members, one line each, and what it inherits from
    godot_doc.py DOCS CLASS WORD     the members whose name holds WORD, in the class and what it inherits
    godot_doc.py DOCS WORD           the classes with a member named WORD (or holding it)

Every reply is short: a small model reads it, and its context is small.
"""

import difflib
import os
import sys
import xml.etree.ElementTree as ET

MOST_LINES = 120
MOST_FOUND = 40


def index(docs):
    """Every class's XML file, by name."""
    found = {}
    for top, _, names in os.walk(docs):
        for name in names:
            if name.endswith(".xml"):
                found.setdefault(name[:-4], os.path.join(top, name))
    return found


def load(classes, name):
    try:
        return ET.parse(classes[name]).getroot()
    except (KeyError, ET.ParseError, OSError):
        return None


def param(p):
    said = f"{p.get('name')}: {p.get('type')}"
    return said + (f" = {p.get('default')}" if p.get("default") is not None else "")


def method(m):
    ret = m.find("return")
    params = ", ".join(param(p) for p in sorted(m.findall("param"), key=lambda p: int(p.get("index", 0))))
    qualifiers = f" {m.get('qualifiers')}" if m.get("qualifiers") else ""
    return f"{m.get('name')}({params}) -> {ret.get('type') if ret is not None else 'void'}{qualifiers}"


def member(m):
    return f"{m.get('name')}: {m.get('type')}" + (f" = {m.get('default')}" if m.get("default") else "")


def signal(s):
    params = ", ".join(param(p) for p in sorted(s.findall("param"), key=lambda p: int(p.get("index", 0))))
    return f"{s.get('name')}({params})"


def chain(classes, name):
    """A class and what it inherits from, in order."""
    found, seen = [], set()
    while name and name not in seen:
        seen.add(name)
        found.append(name)
        root = load(classes, name)
        name = root.get("inherits") if root is not None else None
    return found


def entries(root):
    """A class's own members as (kind, name, line)."""
    found = []
    for c in root.findall("constructors/constructor"):
        found.append(("constructor", c.get("name"), method(c).replace(" -> " + root.get("name"), "")))
    for m in root.findall("methods/method"):
        found.append(("method", m.get("name"), method(m)))
    for p in root.findall("members/member"):
        found.append(("property", p.get("name"), member(p)))
    for s in root.findall("signals/signal"):
        found.append(("signal", s.get("name"), signal(s)))
    enums = {}
    for c in root.findall("constants/constant"):
        if c.get("enum"):
            enums.setdefault(c.get("enum"), []).append(c.get("name"))
        else:
            found.append(("constant", c.get("name"), f"{c.get('name')} = {c.get('value')}"))
    for enum, names in enums.items():
        found.append(("enum", enum, f"{enum}: {', '.join(names)}"))
    return found


def short(classes, name):
    root = load(classes, name)
    lines = [f"{name}" + (f": inherits {' < '.join(chain(classes, name)[1:])}" if root.get("inherits") else "")
             + " (signatures only: this server's reference has no descriptions)"]
    heads = {"constructor": "Constructors", "method": "Methods", "property": "Properties", "signal": "Signals",
             "constant": "Constants", "enum": "Enums"}
    found = entries(root)
    for kind, head in heads.items():
        these = [line for k, _, line in found if k == kind]
        if not these:
            continue
        if kind == "constant" and len(these) > 20:
            lines += [f"{head}: {len(these)} (ask for one: godot-doc {name} NAME)"]
            continue
        if kind == "enum":
            these = [t if len(t) <= 200 else t[:200] + " ..." for t in these]
        lines += [f"{head}:"] + [f"  {t}" for t in these]
    if root.get("inherits"):
        lines.append(f"Inherited members: godot-doc {root.get('inherits')}. One name across them all: godot-doc {name} WORD")
    return lines


def within(classes, name, word):
    word = word.lower()
    lines = [f"Members of {name} and what it inherits whose name holds `{word}`:"]
    for owner in chain(classes, name):
        root = load(classes, owner)
        if root is None:
            continue
        for kind, member_name, line in entries(root):
            if word in (member_name or "").lower():
                lines.append(f"  {owner}.{line}  ({kind})")
    if len(lines) == 1:
        lines.append(f"  none. Its own members: godot-doc {name}")
    return lines


def anywhere(classes, word):
    exact, near = [], []
    for name in sorted(classes):
        root = load(classes, name)
        if root is None:
            continue
        for kind, member_name, line in entries(root):
            if (member_name or "").lower() == word.lower():
                exact.append(f"  {name}.{line}  ({kind})")
            elif word.lower() in (member_name or "").lower() and len(near) < MOST_FOUND:
                near.append(f"  {name}.{line}  ({kind})")
    lines = []
    if exact:
        lines += [f"Classes with `{word}`:"] + exact[:MOST_FOUND]
        if len(exact) > MOST_FOUND:
            lines.append(f"  ... and {len(exact) - MOST_FOUND} more")
    elif near:
        lines += [f"No member is named `{word}`. Some whose name holds it:"] + near
    else:
        guess = difflib.get_close_matches(word, list(classes), n=5, cutoff=0.6)
        lines.append(f"No class or member is called `{word}`." + (f" Classes close to it: {', '.join(guess)}." if guess else ""))
    return lines


def main(argv):
    if len(argv) < 2 or len(argv) > 3:
        print("usage: godot-doc CLASS | godot-doc CLASS WORD | godot-doc WORD")
        return 2
    docs, words = argv[0], argv[1:]
    classes = index(docs)
    by_lower = {name.lower(): name for name in classes}
    name = by_lower.get(words[0].lower())
    if name and len(words) == 1:
        lines = short(classes, name)
    elif name:
        lines = within(classes, name, words[1])
    elif len(words) == 1:
        lines = anywhere(classes, words[0])
    else:
        guess = difflib.get_close_matches(words[0], list(classes), n=5, cutoff=0.6)
        lines = [f"There is no class {words[0]}." + (f" Close to it: {', '.join(guess)}." if guess else "")]
    if len(lines) > MOST_LINES:
        lines = lines[:MOST_LINES] + [f"... {len(lines) - MOST_LINES} more lines: narrow it, godot-doc {words[0]} WORD"]
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
