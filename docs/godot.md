# Godot projects

Godot is a tool, like any other ([Tools](tools.md)): the starter note
`tools/godot.md`, which visor writes into the notes' `tools/` folder from
`examples/tools/godot.md`, with `Fetch` unticked. Tick it, and visor installs
it, with the flatpak Godot it runs, and keeps both up to date. Give it to every
round on a Godot project with `Tools: godot` in the project's own note, or to
one round with that line in the round's note.

What a round given it has, all said in the note itself:

- **Before the agent starts,** the project's import cache is built
  (`godot-import`), as a fresh clone has none and `class_name` lookups fail
  without it.
- **As the agent saves a script,** every script of the project is compiled at
  once (`godot-check-all`, about a second, `addons/` left out), and when that
  changes, the agent is told what no longer compiles, file, line and error, or
  that everything compiles again. A first look that finds nothing says
  nothing.
- **Its tests** are the project's GUT suite (`gut-test`): GUT 9.x in
  `addons/gut/`, and a `.gutconfig.json` at the project's top saying where the
  tests are, such as `{"dirs": ["res://test/"], "include_subdirs": true}`. They
  run before the agent starts and after it is done, when the project's note
  gives no `Tests:` of its own, so a build on a Godot project needs none.
- **Its commands:** `godot-check FILE` compiles one script or shader;
  `gut-test --only NAME` or `--test NAME` runs part of the suite; `godot-run
  FILE` runs a probe, a script that extends `SceneTree` and ends with
  `quit()`, for two minutes at most; `godot-doc CLASS [WORD]` is the installed
  Godot's class reference, short, dumped by Godot itself when the tool is
  installed; `godot-import` rebuilds the import cache. And `godot` itself,
  headless, in flatpak's own sandbox with the project and nothing else.
- **Rules** for a Godot project with no `AGENTS.md` of its own: typed
  GDScript, one scene one job, tests in `test/`, probes in `probes/`.

Godot's `--check-only` is not used: it parses before the project's autoloads
exist, so it fails good scripts that name one, and can exit 0 on a script that
did not compile. The checker loads the script as the running project would,
autoloads and all.
