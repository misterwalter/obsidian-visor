#!/usr/bin/env python3
"""Tools: a note in tools/, which says where its program comes from and holds the scripts that check, test and
use it, installed by visor into walls of its own (tools.py, dispatcher/tool_notes.py, tool_wall.sh,
doors/app-door.py). GitHub is a folder of repositories here, and flatpak a stand-in that keeps a list of apps and
says what it was asked to run; the walls are real."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
import dispatch  # noqa: E402
import tools  # noqa: E402

FAKE_FLATPAK = textwrap.dedent('''\
    #!/usr/bin/env python3
    # Stands in for flatpak: the apps it has are files in APPS, and what it was asked is kept in ASKED.
    import json, os, sys
    APPS, ASKED = {apps!r}, {asked!r}
    args = sys.argv[1:]
    with open(ASKED, "a") as f:
        f.write(json.dumps({{"args": args, "cwd": os.getcwd(), "display": os.environ.get("DISPLAY")}}) + "\\n")
    if args[0] == "info":
        app = os.path.join(APPS, args[-1])
        if not os.path.exists(app):
            sys.exit(1)
        print(open(app).read().strip())
    elif args[0] == "install":
        open(os.path.join(APPS, args[-1]), "w").write("c0ffee" * 6 + "\\n")
    elif args[0] == "update":
        app = os.path.join(APPS, args[-1])
        newer = os.path.join(APPS, args[-1] + ".newer")
        if os.path.exists(newer):
            os.replace(newer, app)
    elif args[0] == "run":
        given = [a for a in args[1:] if not a.startswith("--")]
        print("the app ran with:", " ".join(args[1:]), flush=True)
        if "--abort" in args:
            os.abort()
''')

FAKE_XVFB = textwrap.dedent('''\
    #!/usr/bin/env python3
    # Stands in for Xvfb: says display 7 on -displayfd, as Xvfb does once it is ready, and waits to be stopped.
    import os, sys, time
    args = sys.argv[1:]
    os.write(int(args[args.index("-displayfd") + 1]), b"7\\n")
    time.sleep(60)
''')


def load_app_door():
    """doors/app-door.py, as a module (its name has a dash)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("app_door", os.path.join(tools.HERE, "doors", "app-door.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fake_xvfb(folder):
    """FAKE_XVFB as `Xvfb` in a folder: its path."""
    path = os.path.join(folder, "Xvfb")
    with open(path, "w") as f:
        f.write(FAKE_XVFB)
    os.chmod(path, 0o755)
    return path


GUIDE = "Run `hello` to be greeted. " * 40
FENCE = "```"


def block(code, language="bash"):
    return f"{FENCE}{language}\n{code.rstrip()}\n{FENCE}\n"


def tool_note(settings_lines, sections="", about="Says hello."):
    """A tool's note as an owner writes it: About, then the settings, then its sections."""
    return f"## About\n\n{about}\n\n## Settings\n\n{settings_lines}\n\n{sections}"


# The hello tool's own sections: its program, data.txt, comes from its repository; its command, setup and
# self-test from the note.
HELLO = ("## Guide\n\n" + GUIDE + "\n\n## Setup\n\n" + block("echo built > {tool}/built.txt")
         + "\n## Self-test\n\n" + block("hello") + "\n## Commands\n\n### hello\n\n"
         + block("# Says hello, once setup has run\ncat /opt/tools/hello/built.txt /opt/tools/hello/data.txt\n"
                 "echo hello"))


class ToolNoteTest(unittest.TestCase):
    def test_a_note_reads_back_as_it_was_written_its_own_sections_kept_exactly(self):
        sections = (HELLO + "\n## Check (*.greeting)\n\n" + block("greet-check {file}")
                    + "\n## Notes of mine\n\nAnything, kept as I wrote it.\n")
        tool, problems = tools.read(tool_note("Repo: me/hello\nBranch: dev\nNetwork: vpn\n- [x] Fetch", sections))
        self.assertEqual(problems, [])
        written = tools.render("hello", tool, "no", report=["> [!info] What it gives a run", "> - Commands: `hello`", ""])
        self.assertTrue(written.startswith("## About\n\nSays hello.\n\n## Settings\n\n"), written)
        self.assertTrue(written.rstrip().endswith("Anything, kept as I wrote it."))
        self.assertIn(sections.strip(), written, "every section after the settings, exactly as the owner wrote it")
        read, problems = tools.read(written)
        self.assertEqual(problems, [])
        self.assertEqual({k: read[k] for k in ("repo", "branch", "network", "fetch", "update", "delete", "about")},
                         {"repo": "me/hello", "branch": "dev", "network": "vpn", "fetch": "yes", "update": "no",
                          "delete": "no", "about": "Says hello."})
        self.assertEqual(read["parts"], tool["parts"])
        self.assertEqual(tools.render("hello", read, "no", report=["> [!info] What it gives a run",
                                                                   "> - Commands: `hello`", ""]), written,
                         "and written back the same")

    def test_its_sections_are_read_by_their_headings(self):
        sections = ("## Guide\n\nUse it well.\n\n## Rules\n\nTyped GDScript.\n\n## Starter\n\n### start.greeting\n\n"
                    + block("hello\n", "") + "\n## Prepare\n\n" + block("greet-import")
                    + "\n## Tests\n\n" + block("greet-test") + "\n## Check (*.gd)\n\n" + block("check-all")
                    + "\n## Final (*.greeting)\n\n### Check it\n\n" + block("greet-check {file}")
                    + "\n### Its words (shown as written)\n\n" + block("cat {file}")
                    + "\n## Commands\n\n### greet\n\n" + block("echo hi") + "\n### probe\n\n"
                    + block("print('hi')", "python") + "\n## Files\n\n### lib/greet.gd\n\n"
                    + block("extends Node\n\tfunc _ready():\n\t\tpass", "gdscript"))
        parts = tools.read(tool_note("Flatpak: godot = org.godotengine.Godot", sections))[0]["parts"]
        self.assertEqual(parts["guide"], "Use it well.")
        self.assertEqual(parts["rules"], "Typed GDScript.")
        self.assertEqual(parts["starter"], [("start.greeting", "", "hello")])
        self.assertEqual((parts["prepare"], parts["tests"]), ("greet-import", "greet-test"))
        self.assertEqual(parts["check"], {"files": "*.gd", "run": "check-all"})
        self.assertFalse(tools.each_file(parts["check"]["run"]), "a check with no {file} looks at the whole workspace")
        self.assertEqual(parts["final"], [{"files": "*.greeting", "run": "greet-check {file}", "show": "quote"},
                                          {"files": "*.greeting", "run": "cat {file}", "show": "text"}])
        self.assertEqual([c[:2] for c in parts["commands"]], [("greet", "bash"), ("probe", "python")])
        self.assertEqual(parts["files"], [("lib/greet.gd", "gdscript", "extends Node\n\tfunc _ready():\n\t\tpass")],
                         "tabs kept")
        with tempfile.TemporaryDirectory() as folder:
            manifest = tools.write_note_files(folder, {"settings": dict(tools.blank(), flatpak="godot = org.x.Godot"),
                                                       "parts": parts})
            self.assertEqual(open(os.path.join(folder, tools.COMMANDS_DIR, "probe")).read(),
                             "#!/usr/bin/env python3\nprint('hi')\n", "a block's language gives its #! line")
            self.assertTrue(os.access(os.path.join(folder, tools.COMMANDS_DIR, "greet"), os.X_OK))
            self.assertEqual(open(os.path.join(folder, "lib", "greet.gd")).read(),
                             "extends Node\n\tfunc _ready():\n\t\tpass\n")
            self.assertEqual(open(os.path.join(folder, ".visor", "rules.md")).read(), "Typed GDScript.\n")
            self.assertEqual(manifest["starter"], ".visor/starter/start.greeting")
            self.assertEqual(manifest["needs"]["flatpak"], {"godot": "org.x.Godot"})
            self.assertEqual((manifest["prepare"], manifest["tests"]), ("greet-import", "greet-test"))

    def test_the_starter_tool_notes_read_with_nothing_wrong(self):
        folder = os.path.join(tools.HERE, "examples", "tools")
        for name in sorted(os.listdir(folder)):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                tool, problems = tools.read(f.read())
            self.assertEqual(problems, [], name)
            self.assertFalse(tools.ticked(tool, "fetch"), f"{name}: nothing is installed until the owner ticks it")
            self.assertTrue(tool["about"], name)
        with open(os.path.join(folder, "godot.md"), encoding="utf-8") as f:
            godot = tools.read(f.read())[0]
        self.assertEqual(tools.apps_of_line(godot["flatpak"]), {"godot": "org.godotengine.Godot"})
        self.assertEqual([name for name, _, _ in godot["parts"]["commands"]],
                         ["gut-test", "godot-check", "godot-check-all", "godot-run", "godot-doc", "godot-import"])
        self.assertFalse(tools.each_file(godot["parts"]["check"]["run"]), "every script, at once")
        self.assertTrue(godot["parts"]["tests"] and godot["parts"]["prepare"] and godot["parts"]["rules"])

    def test_what_is_wrong_with_a_note_is_said(self):
        _, problems = tools.read(tool_note("Repo: not a repo\nNetwork: maybe\nFlatpak: godot = nope\nDisplay: yes",
                                           "## Commands\n\n" + block("echo no name") + "\n## Setup\n\nNo code here.\n"))
        said = " ".join(problems)
        for wanted in ("`Repo: not a repo` is not a repository", "`Network: maybe` must be one of no, vpn, direct",
                       "`nope` in `Flatpak:` is not a flatpak app id", "no `### ` heading above it",
                       "`## Setup` has no code block"):
            self.assertIn(wanted, said)
        _, problems = tools.read(tool_note("Network: no"))
        self.assertIn("The note names nothing to install", " ".join(problems))

    def test_a_note_written_the_old_way_is_read_and_written_back_the_new_way(self):
        old = ("Repo: me/hello\nBranch: main\nNetwork: no\n\n- [x] Fetch\n- [ ] Update\n- [ ] Delete\n\n"
               "On this server: yes\n\n## About\n\nMine.\n\n## README, from the repository\n\n### Hello\n")
        tool, _ = tools.read(old)
        self.assertEqual((tool["repo"], tool["fetch"], tool["about"]), ("me/hello", "yes", "Mine."))
        written = tools.render("hello", tool, "no")
        self.assertTrue(written.startswith("## About\n\nMine.\n\n## Settings\n"), written)
        self.assertNotIn("README", written, "visor's old copy of a README is gone")

    def test_a_hook_has_its_placeholders_filled_and_bash_s_own_left_alone(self):
        self.assertEqual(tools.filled('check {file} "${file}" {task}', {"file": "a.gd", "task": "/t"}),
                         'check a.gd "${file}" /t')
        self.assertTrue(tools.each_file("check {file}"))
        self.assertFalse(tools.each_file('for f in ${file}; do :; done'))

    def test_an_exit_status_says_what_it_most_often_means(self):
        self.assertEqual(tools.exit_said(1), "exit 1")
        self.assertEqual(tools.exit_said(127), "exit 127, a command it runs was not found, or could not start")
        self.assertEqual(tools.exit_said(134), "exit 134, a crash (SIGABRT)")
        self.assertEqual(tools.exit_said(-11), "exit -11, a crash (SIGSEGV)")
        self.assertEqual(tools.exit_said(137), "exit 137, killed (SIGKILL), most often for want of memory")
        self.assertEqual(tools.exit_said(143), "exit 143, stopped by SIGTERM")
        self.assertEqual(tools.exit_said(255), "exit 255")

    def test_the_app_door_starts_a_screen_of_the_server_s_xvfb_and_says_plainly_when_there_is_none(self):
        door = load_app_door()
        with tempfile.TemporaryDirectory() as folder:
            screen, number = door.start_screen(fake_xvfb(folder))
            self.assertIsNotNone(screen, number)
            self.assertEqual(number, 7, "the display Xvfb chose, the first free one")
            door.stop_screen(screen)
            self.assertIsNotNone(screen.poll(), "stopped when the app is done")
            screen, said = door.start_screen(os.path.join(folder, "no-xvfb"))
        self.assertIsNone(screen)
        self.assertIn("this server has no Xvfb", said)
        self.assertIn("`sudo apt install xvfb`", said)

    def test_final_is_a_step_or_a_list_of_them_each_after_the_first_taking_the_files_before_it(self):
        self.assertEqual(tools.steps_of({"files": "*.json", "run": "a {file}"}),
                         [{"files": "*.json", "run": "a {file}", "show": "quote"}])
        self.assertEqual(tools.steps_of([{"files": "*.json", "run": "a"}, {"run": "b", "show": "text"},
                                         {"files": "*.txt", "run": "c"}]),
                         [{"files": "*.json", "run": "a", "show": "quote"}, {"files": "*.json", "run": "b", "show": "text"},
                          {"files": "*.txt", "run": "c", "show": "quote"}])
        for wrong in ([], [{"run": "a"}], [{"files": "*", "run": "a", "show": "loud"}], "a", [{"files": "*"}]):
            self.assertIsNone(tools.steps_of(wrong), wrong)


@unittest.skipUnless(shutil.which("bwrap") and shutil.which("git") and shutil.which("socat"),
                     "installing a tool needs bubblewrap, socat and git")
class ToolInstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.tasks = os.path.join(root, "tasks")
        for folder in dispatch.FOLDERS:
            os.makedirs(os.path.join(self.tasks, folder))
        self.agent_tools = os.path.join(root, "agent-tools")
        self.apps, self.asked = os.path.join(root, "apps"), os.path.join(root, "flatpak-asked.jsonl")
        os.makedirs(self.apps)
        flatpak = os.path.join(root, "flatpak")
        with open(flatpak, "w") as f:
            f.write(FAKE_FLATPAK.format(apps=self.apps, asked=self.asked))
        os.chmod(flatpak, 0o755)
        self.repo = os.path.join(root, "github", "me", "hello")
        os.makedirs(self.repo)
        self.git("init", "--quiet", "--initial-branch=main")
        self.commit({"data.txt": "the program's own data\n"}, "First version")
        self.config = os.path.join(root, "visor.conf")
        with open(self.config, "w") as f:
            f.write(textwrap.dedent(f"""\
                [visor]
                tasks = {self.tasks}
                results = {root}/results
                work = {root}/work
                github_url = {root}/github/{{repo}}
                agent_tools = {self.agent_tools}
                flatpak = {flatpak}
                """))
        self.state = os.path.join(root, "state")
        self.clock = time.time() + 1000
        self.logged = []
        self.d = dispatch.Dispatcher(self.config, self.state, now=lambda: self.clock,
                                     other_run_active=lambda: False, log=self.logged.append)
        self.d.vpn_up = lambda: True

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, "-c", "user.name=Anon", "-c", "user.email=anon@example.invalid",
                        *args], check=True, capture_output=True)

    def commit(self, files, message):
        for name, text in files.items():
            path = os.path.join(self.repo, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", message)

    def note(self, text, name="hello"):
        path = os.path.join(self.tasks, "tools", name + ".md")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def hello(self, settings_lines="Repo: me/hello\n- [x] Fetch", sections=HELLO):
        return self.note(tool_note(settings_lines, sections))

    def read(self, name="hello"):
        with open(os.path.join(self.tasks, "tools", name + ".md")) as f:
            return f.read()

    def tend(self):
        """One idle moment, and the install it starts, to its end."""
        self.d.sync_tools()
        self.d.tend_tools(idle=True)
        if self.d.tool_job:
            self.d.tool_job["process"].wait(timeout=120)
            self.d.tend_tools(idle=True)

    def installed(self, name="hello"):
        return tools.current(self.agent_tools, name)

    def test_a_tool_is_installed_from_its_note_and_repository_tested_and_said_in_the_note(self):
        self.hello()
        self.tend()
        folder = self.installed()
        self.assertIsNotNone(folder, self.read())
        self.assertEqual(open(os.path.join(folder, "built.txt")).read(), "built\n")
        self.assertEqual(open(os.path.join(folder, "data.txt")).read(), "the program's own data\n")
        self.assertFalse(os.path.exists(os.path.join(folder, ".git")))
        note = self.read()
        self.assertTrue(note.startswith("## About\n\nSays hello.\n\n## Settings\n"), note)
        self.assertIn("On this server: yes: `", note)
        self.assertIn("First version", note)
        self.assertIn("its self-test passed", note)
        self.assertIn("> - Commands: `hello`, Says hello, once setup has run", note)
        self.assertIn(f"> - Its standing guide: about {round(len(GUIDE.strip()) / 4):,} tokens", note)
        self.assertIn("- [x] Fetch", note)
        self.assertIn(HELLO.strip(), note, "the note's own sections stay as written")
        self.assertIn("`hello`: yes: `", "\n".join(self.d.tools_section()))
        # Looked at again when visor next looks for its own updates: nothing new, nothing done.
        self.clock += self.d.wait("update_every")
        self.tend()
        self.assertEqual(self.installed(), folder)
        self.assertTrue(any("up to date" in line for line in self.logged), self.logged)

    def test_a_tool_with_no_repository_is_its_note_alone(self):
        sections = ("## Commands\n\n### greet\n\n" + block("# Greets\necho greetings") + "\n## Self-test\n\n"
                    + block("greet"))
        self.note(tool_note("- [x] Fetch", sections), name="greeter")
        self.tend()
        folder = self.installed("greeter")
        self.assertIsNotNone(folder, self.read("greeter"))
        self.assertIn("On this server: yes: version `", self.read("greeter"))
        status, said = tools.walled("greeter", folder, "greet", tools.COMMANDS_DIR, self.tmp.name)
        self.assertEqual((status, said.strip()), (0, "greetings"))

    def test_a_changed_script_installs_it_again_and_a_changed_guide_is_only_read_again(self):
        self.hello()
        self.tend()
        first = self.installed()
        self.note(self.read().replace("Run `hello` to be greeted.", "Run hello.", 1))
        self.tend()
        self.assertEqual(self.installed(), first, "a guide alone installs nothing")
        self.assertTrue(open(os.path.join(first, ".visor", "guide.md")).read().startswith("Run hello."))
        self.note(self.read().replace("echo hello", "echo hello there"))
        self.tend()
        second = self.installed()
        self.assertNotEqual(second, first, "a changed script is a new version")
        self.assertTrue(os.path.isdir(first), "the version before stays, for a round still using it")
        self.note(self.read().replace("echo hello there", "echo hi"))
        self.tend()
        self.assertFalse(os.path.exists(first), "and the one before that goes")
        self.assertTrue(os.path.isdir(second))

    def test_it_follows_its_branch_and_keeps_the_version_before_until_a_new_one_passes(self):
        self.hello(sections=HELLO.replace("echo hello", "grep -q good /opt/tools/hello/data.txt && echo hello"))
        self.commit({"data.txt": "good\n"}, "Good data")
        self.tend()
        first = self.installed()
        self.assertIsNotNone(first, self.read())
        self.commit({"data.txt": "broken\n"}, "Break it")
        self.clock += self.d.wait("update_every")
        self.tend()
        self.assertEqual(self.installed(), first)
        note = self.read()
        self.assertRegex(note, r"could not be installed, so runs keep this one: its self-test failed \(exit 1\) "
                               r"after (under a second|\d+ s)")
        self.assertIn("> [!failure] What it printed, at the end", note)
        # The same broken commit is not tried again at every look.
        self.clock += self.d.wait("update_every")
        self.tend()
        self.assertEqual(self.installed(), first)
        self.commit({"data.txt": "good again\n"}, "Mend it")
        self.clock += self.d.wait("update_every")
        self.tend()
        self.assertNotEqual(self.installed(), first)
        note = self.read()
        self.assertIn("Mend it", note)
        self.assertIn("> - New since the version before: Mend it (`", note)
        self.assertNotIn("[!failure]", note)

    def test_update_looks_now_and_clears(self):
        self.hello()
        self.tend()
        self.commit({"data.txt": "newer\n"}, "Newer data")
        self.note(self.read().replace("- [ ] Update", "- [x] Update"))
        self.tend()
        self.assertIn("Newer data", self.read())
        self.assertIn("- [ ] Update", self.read())

    def test_its_self_test_cannot_change_the_tool_and_its_setup_can(self):
        self.hello(sections=HELLO.replace("\n## Self-test\n\n" + block("hello"),
                                          "\n## Self-test\n\n" + block("touch {tool}/changed")))
        self.tend()
        self.assertIsNone(self.installed())
        note = self.read()
        self.assertIn("On this server: no: its self-test failed", note)
        self.assertIn("Read-only file system", note)
        self.assertEqual(os.listdir(os.path.join(self.agent_tools, "hello")), [".lock"])

    def test_flatpak_apps_go_through_the_door_a_missing_one_is_installed_as_network_allows_and_kept_up_to_date(self):
        sections = HELLO.replace(block("echo built > {tool}/built.txt"), block(
            "cd {job} && fakeapp --path {tool} --out={job}/pages && echo built > {tool}/built.txt"))
        self.hello("Repo: me/hello\nFlatpak: fakeapp = org.example.FakeApp\n- [x] Fetch", sections)
        self.tend()
        self.assertIsNone(self.installed())
        self.assertIn("it runs `org.example.FakeApp`, a flatpak app this server does not have, and with "
                      "`Network: no` visor may not install it", self.read())
        self.note(self.read().replace("Network: no", "Network: direct"))
        self.tend()
        folder = self.installed()
        self.assertIsNotNone(folder, self.read())
        asked = [json.loads(line) for line in open(self.asked)]
        self.assertIn(["install", "--user", "--noninteractive", "flathub", "org.example.FakeApp"],
                      [a["args"] for a in asked])
        run = next(a for a in asked if a["args"][0] == "run")
        # The paths the wall gave, as this machine has them, and only those folders opened to the app.
        part = run["args"][run["args"].index("--path") + 1]
        self.assertEqual(os.path.dirname(part), os.path.join(self.agent_tools, "hello"))
        self.assertTrue(part.endswith(".part"))
        self.assertEqual(run["args"][:3], ["run", "--user", "--sandbox"])
        self.assertIn(f"--filesystem={part}", run["args"])
        self.assertTrue(any(a.startswith("--out=") and a.endswith("/scratch/pages") for a in run["args"]), run)
        self.assertTrue(run["cwd"].endswith("/scratch"), run)
        self.assertIn("> - Runs `org.example.FakeApp`, from flatpak (`c0ffeec0ff`), kept up to date", self.read())
        # At visor's next look for updates, the app is updated, and a new version of it is a new version of the tool.
        open(os.path.join(self.apps, "org.example.FakeApp.newer"), "w").write("beef" * 10 + "\n")
        self.clock += self.d.wait("update_every")
        self.tend()
        self.assertIn(["update", "--user", "--noninteractive", "-y", "org.example.FakeApp"],
                      [json.loads(line)["args"] for line in open(self.asked)])
        self.assertNotEqual(self.installed(), folder)
        self.assertIn("> - Runs `org.example.FakeApp`, from flatpak (`beefbeefbe`)", self.read())

    def test_a_failed_install_says_why_in_the_note_with_what_its_apps_did(self):
        open(os.path.join(self.apps, "org.example.FakeApp"), "w").write("c0ffee\n")
        self.hello("Repo: me/hello\nFlatpak: fakeapp = org.example.FakeApp\n- [x] Fetch",
                   HELLO.replace(block("echo built > {tool}/built.txt"), block("fakeapp --abort {tool}")))
        self.tend()
        self.assertIsNone(self.installed())
        note = self.read()
        self.assertRegex(note, r"its setup failed \(exit 134, a crash \(SIGABRT\)\) after (under a second|\d+ s)")
        self.assertIn("> [!failure] What it printed, at the end", note)
        self.assertIn("> the app ran with:", note)
        self.assertIn("> [!failure] What the app door saw: each app it ran then, and how that ended", note)
        self.assertRegex(note, r"> \[\d\d:\d\d:\d\d\] fakeapp: --abort /opt/tools/hello")
        self.assertRegex(note, r"> \[\d\d:\d\d:\d\d\] fakeapp: exit ")

    def test_delete_removes_it_and_keeps_the_note(self):
        self.hello()
        self.tend()
        self.assertIsNotNone(self.installed())
        self.note(self.read().replace("- [ ] Delete", "- [x] Delete").replace("- [x] Fetch", "- [ ] Fetch"))
        self.tend()
        self.assertFalse(os.path.exists(os.path.join(self.agent_tools, "hello")))
        self.assertFalse(os.path.exists(os.path.join(self.agent_tools, "mirrors", "hello.git")))
        note = self.read()
        self.assertIn("- [ ] Delete", note)
        self.assertIn("- [ ] Fetch", note)
        self.assertIn("Deleted from this server on", note)
        self.assertIn(HELLO.strip(), note, "and its sections with it")

    def test_a_repository_with_no_such_branch_is_said_in_the_note(self):
        self.hello("Repo: me/hello\nBranch: nowhere\n- [x] Fetch")
        self.tend()
        self.assertIn("On this server: no: the repository has no branch `nowhere`: check `Branch:`.", self.read())

    def test_a_note_with_problems_says_them_and_installs_nothing(self):
        self.hello("Repo: not a repo\n- [x] Fetch")
        self.tend()
        self.assertIn("> [!warning] Visor cannot install this tool until this is fixed\n> - `Repo: not a repo`",
                      self.read())
        self.assertTrue(self.read().startswith("## About\n\nSays hello.\n\n> [!warning]"), "said under About")
        self.assertIsNone(self.d.tool_job)
        self.assertIn("## Tools", "\n".join(self.d.tools_section()))
        self.d.sync_tools()
        self.assertEqual(self.read().count("[!warning]"), 1, "said once, however often it is written back")

    def fake_apt(self, packages):
        """apt-get and apt-cache stand-ins, first on the PATH: Ubuntu's archive is a folder of packages built here,
        {name: {path: text}}, and each needs libc6, which this machine has. What apt-get was asked is kept."""
        root = self.tmp.name
        archive, fakes = os.path.join(root, "archive"), os.path.join(root, "fake-apt")
        os.makedirs(archive)
        os.makedirs(fakes)
        for name, files in packages.items():
            build = os.path.join(root, "build", name)
            os.makedirs(os.path.join(build, "DEBIAN"))
            with open(os.path.join(build, "DEBIAN", "control"), "w") as f:
                f.write(f"Package: {name}\nVersion: 1.0-1\nArchitecture: all\nMaintainer: Anon <anon@example.invalid>\n"
                        "Description: a stand-in\n")
            for path, text in files.items():
                os.makedirs(os.path.dirname(os.path.join(build, path)), exist_ok=True)
                with open(os.path.join(build, path), "w") as f:
                    f.write(text)
                os.chmod(os.path.join(build, path), 0o755)
            subprocess.run(["dpkg-deb", "--build", "--root-owner-group", build,
                            os.path.join(archive, f"{name}_1.0-1_all.deb")], check=True, capture_output=True)
        self.apt_asked = os.path.join(root, "apt-asked.jsonl")
        with open(os.path.join(fakes, "apt-get"), "w") as f:
            f.write(textwrap.dedent(f'''\
                #!/usr/bin/env python3
                import glob, json, shutil, sys
                args = sys.argv[1:]
                open({self.apt_asked!r}, "a").write(json.dumps(args) + "\\n")
                while args[0] == "-o":
                    args = args[2:]
                for name in args[1:]:
                    found = glob.glob({archive!r} + "/" + name + "_*.deb")
                    if not found:
                        sys.exit("E: Unable to locate package " + name)
                    shutil.copy(found[0], ".")
                '''))
        with open(os.path.join(fakes, "apt-cache"), "w") as f:
            f.write("#!/bin/sh\nfor a in \"$@\"; do case \"$a\" in -*|depends) ;; *) echo \"$a\"; echo '  Depends: libc6'; "
                    "echo '  Depends: <virtual-thing>';; esac; done\necho libc6\necho '<virtual-thing>'\n")
        for name in ("apt-get", "apt-cache"):
            os.chmod(os.path.join(fakes, name), 0o755)
        path = os.environ["PATH"]
        os.environ["PATH"] = fakes + os.pathsep + path
        self.addCleanup(os.environ.__setitem__, "PATH", path)

    @unittest.skipUnless(shutil.which("dpkg-deb") and shutil.which("dpkg-query"), "Apt: needs dpkg")
    def test_ubuntu_packages_it_needs_are_fetched_as_network_allows_and_unpacked_for_its_walls(self):
        self.fake_apt({"visor-greeter": {"usr/bin/greeter": "#!/bin/sh\necho greeted, with $LD_LIBRARY_PATH\n",
                                         "usr/lib/x86_64-linux-gnu/libgreet.so.1": ""}})
        self.hello("Repo: me/hello\nApt: visor-greeter\n- [x] Fetch",
                   HELLO.replace("\n## Self-test\n\n" + block("hello"), "\n## Self-test\n\n" + block("greeter")))
        self.tend()
        self.assertIsNone(self.installed())
        self.assertIn("it needs `visor-greeter` from Ubuntu's archive, and with `Network: no` visor may not fetch them",
                      self.read())
        self.note(self.read().replace("Network: no", "Network: direct"))
        self.tend()
        folder = self.installed()
        self.assertIsNotNone(folder, self.read())
        asked = [json.loads(line) for line in open(self.apt_asked)]
        self.assertEqual(asked, [["download", "visor-greeter"]], "only what this machine lacks: not libc6")
        self.assertTrue(os.path.isfile(os.path.join(folder, tools.APT_DIR, "root", "usr", "bin", "greeter")))
        self.assertFalse(os.path.exists(os.path.join(folder, tools.APT_DIR, "root.debs")), "the packages themselves go")
        self.assertIn("> - Ubuntu packages, unpacked for it and never installed: `visor-greeter` 1.0-1", self.read())
        # Its self-test ran the program in the tool's wall, with the package's libraries found.
        status, said = tools.walled("hello", folder, "greeter", tools.COMMANDS_DIR, self.tmp.name)
        self.assertEqual(status, 0, said)
        self.assertIn("greeted, with /opt/tools/hello/.visor-apt/root/usr/lib/x86_64-linux-gnu:", said)

    def test_an_app_that_needs_a_screen_is_given_one_of_the_server_s_xvfb_each_time_it_runs(self):
        fakes = os.path.join(self.tmp.name, "fake-xvfb")
        os.makedirs(fakes)
        fake_xvfb(fakes)
        path = os.environ["PATH"]
        os.environ["PATH"] = fakes + os.pathsep + path
        self.addCleanup(os.environ.__setitem__, "PATH", path)
        open(os.path.join(self.apps, "org.example.FakeApp"), "w").write("c0ffee\n")
        self.hello("Repo: me/hello\nFlatpak: fakeapp = org.example.FakeApp\nDisplay: yes\n- [x] Fetch",
                   HELLO.replace("\n## Self-test\n\n" + block("hello"), "\n## Self-test\n\n" + block("fakeapp --draw {job}")))
        self.tend()
        folder = self.installed()
        self.assertIsNotNone(folder, self.read())
        drew = next(json.loads(line) for line in open(self.asked) if "--draw" in json.loads(line)["args"])
        self.assertIn("--socket=x11", drew["args"], "the app is handed its screen")
        self.assertIn("--nosocket=wayland", drew["args"])
        self.assertEqual(drew["display"], ":7", "and that screen alone")
        self.assertIn("> - Runs `org.example.FakeApp`, from flatpak (`c0ffee`), on a screen of its own each time "
                      "(the server's Xvfb)", self.read())


def load_model_door():
    """doors/model-door.py, as a module (its name has a dash)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("model_door", os.path.join(tools.HERE, "doors", "model-door.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The greeting tool's note, for a round given it: a starter, a check as the agent saves, steps after the round,
# a step before the agent starts, tests, rules, and its flatpak app.
GREETING = ("## Guide\n\nWrite a greeting, starting with hello.\n\n## Rules\n\nGreet kindly.\n\n"
            "## Starter\n\n### start.greeting\n\n" + block("hello", "")
            + "\n## Prepare\n\n" + block("echo prepared > {job}/prepared.txt")
            + "\n## Tests\n\n" + block("grep -q hello {job}/*.greeting && echo all greetings pass")
            + "\n## Check (*.greeting)\n\n" + block("greet-check {file}")
            + "\n## Final (*.greeting)\n\n### Draw it\n\n" + block("greet-draw {file}")
            + "\n## Commands\n\n### hello\n\n" + block("# Says hi\necho hi")
            + "\n### greet-check\n\n" + block('# Checks a greeting\ngrep -q "^hello" "$1" || { echo "$1: a greeting '
                                             'starts with hello"; exit 1; }')
            + "\n### greet-draw\n\n" + block('# Draws a greeting\nprintf PNG > "${1%.greeting}.png" && echo "drew '
                                            '${1##*/}"'))


@unittest.skipUnless(shutil.which("bwrap") and shutil.which("socat"), "a run with tools needs bubblewrap and socat")
class ToolRunTest(unittest.TestCase):
    """A round given a tool: its folder and commands in the agent's wall, its flatpak app through the app door, what
    the agent saves checked as it works (the model door), and what it made checked after the round."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.tool = os.path.join(root, "agent-tools", "hello", "abc-1")
        tool, problems = tools.read(tool_note("Flatpak: fakeapp = org.example.FakeApp", GREETING))
        self.assertEqual(problems, [])
        tools.write_note_files(self.tool, tools.definition(tool))
        self.work = os.path.join(root, "work", "run1")
        os.makedirs(os.path.join(self.work, ".git"))
        self.out = os.path.join(root, "results", "tools")
        self.apps, self.asked = os.path.join(root, "apps"), os.path.join(root, "flatpak-asked.jsonl")
        os.makedirs(self.apps)
        open(os.path.join(self.apps, "org.example.FakeApp"), "w").write("c0ffee\n")
        self.flatpak = os.path.join(root, "flatpak")
        with open(self.flatpak, "w") as f:
            f.write(FAKE_FLATPAK.format(apps=self.apps, asked=self.asked))
        os.chmod(self.flatpak, 0o755)
        self.assertEqual(tools.prepare(self.out, self.work, True, [("hello", self.tool)]), [])

    def tearDown(self):
        self.tmp.cleanup()

    def test_prepare_says_what_the_round_needs_of_its_tools(self):
        prompt = open(os.path.join(self.out, "prompt.md")).read()
        self.assertTrue(prompt.startswith("# Tools\nThe owner has given this run the tools below"))
        self.assertIn("Whenever you save a file a tool checks, visor checks it for you", prompt)
        self.assertIn("## hello\n\nIts folder, read-only: /opt/tools/hello\n", prompt)
        self.assertIn("- `greet-check`: Checks a greeting\n", prompt)
        self.assertIn("to copy and change rather than start from nothing: /opt/tools/hello/.visor/starter/start.greeting",
                      prompt)
        self.assertIn("Write a greeting, starting with hello.", prompt)
        self.assertEqual(open(os.path.join(self.out, "binds")).read(), f"{self.tool}\t/opt/tools/hello\n")
        self.assertEqual(open(os.path.join(self.out, "path")).read(), "/opt/tools/hello/.visor/commands\n")
        door = json.load(open(os.path.join(self.out, "door.json")))
        self.assertEqual(door, {"apps": {"fakeapp": "org.example.FakeApp"}, "screens": [],
                                "maps": [f"/opt/tools/hello={self.tool}:ro", f"{self.work}={self.work}"]})
        self.assertEqual([c["run"] for c in json.load(open(os.path.join(self.out, "checks.json")))],
                         ["greet-check {file}"])
        self.assertEqual([[s["run"] for s in c["steps"]] for c in json.load(open(os.path.join(self.out, "finals.json")))],
                         [["greet-draw {file}"]])
        self.assertEqual([c["run"] for c in json.load(open(os.path.join(self.out, "prepare.json")))],
                         ["echo prepared > {job}/prepared.txt"])
        self.assertEqual(open(os.path.join(self.out, "rules.md")).read(), "Greet kindly.\n")
        self.assertTrue(os.access(os.path.join(self.out, "apps", "fakeapp"), os.X_OK))

    def test_its_step_before_the_agent_and_its_tests_run_on_the_whole_workspace(self):
        log = open(os.path.join(self.tmp.name, "hooks.log"), "w+")
        self.assertEqual(tools.run_hooks(self.out, self.work, "prepare", log=log), 0)
        self.assertEqual(open(os.path.join(self.work, "prepared.txt")).read(), "prepared\n")
        open(os.path.join(self.work, "a.greeting"), "w").write("goodbye\n")
        self.assertEqual(tools.run_hooks(self.out, self.work, "tests", log=log), 1)
        open(os.path.join(self.work, "a.greeting"), "w").write("hello\n")
        self.assertEqual(tools.run_hooks(self.out, self.work, "tests", log=log), 0)
        log.seek(0)
        self.assertIn("all greetings pass", log.read())

    def test_in_the_agent_s_wall_the_tool_is_read_only_its_commands_run_and_its_app_goes_through_the_door(self):
        import getpass
        home = os.path.join(self.tmp.name, "home", getpass.getuser())
        os.makedirs(os.path.join(home, ".npm-global", "bin"))
        wall, logs = os.path.join(self.tmp.name, "wall"), os.path.join(self.tmp.name, "logs")
        os.makedirs(logs)
        os.makedirs(wall)
        shutil.copytree(os.path.join(self.out, "apps"), os.path.join(wall, "apps"))
        door = json.load(open(os.path.join(self.out, "door.json")))
        args = [a for name, app in door["apps"].items() for a in ("--app", f"{name}={app}")]
        args += [a for given in door["maps"] for a in ("--map", given)]
        app_door = subprocess.Popen([sys.executable, os.path.join(tools.HERE, "doors", "app-door.py"),
                                     os.path.join(wall, "apps.sock"), "--flatpak", self.flatpak, *args],
                                    stderr=subprocess.DEVNULL)
        self.addCleanup(app_door.wait)
        self.addCleanup(app_door.terminate)
        for _ in range(100):
            if os.path.exists(os.path.join(wall, "apps.sock")):
                break
            time.sleep(0.05)
        env = dict(os.environ, HOME=home, VISOR_TOOL_BINDS=os.path.join(self.out, "binds"),
                   VISOR_TOOL_PATH="/opt/tools/hello/.visor/commands")
        done = subprocess.run([os.path.join(tools.HERE, "wall.sh"), self.work, wall, logs, "rw", "bash", "-c",
                               f'echo "$PATH"; hello; touch /opt/tools/hello/x 2>&1; '
                               f'cd {self.work} && fakeapp --path /opt/tools/hello --out={self.work}/pages'],
                              capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertTrue(done.stdout.startswith("/run/visor/apps:/opt/tools/hello/.visor/commands:/opt/visor/inside:"),
                        done.stdout)
        self.assertIn("\nhi\n", done.stdout)
        self.assertIn("Read-only file system", done.stdout)
        run = [json.loads(line) for line in open(self.asked)][-1]
        self.assertEqual(run["args"][:3], ["run", "--user", "--sandbox"])
        self.assertIn(f"--filesystem={self.tool}:ro", run["args"])
        self.assertIn(f"--filesystem={self.work}", run["args"])
        self.assertEqual(run["args"][run["args"].index("--path") + 1], self.tool)
        self.assertIn(f"--out={self.work}/pages", run["args"])
        self.assertEqual(run["cwd"], self.work)

    def test_what_the_agent_saves_is_checked_as_it_works_and_it_is_told_what_was_found(self):
        door = load_model_door().Door
        door.tool_checks = json.load(open(os.path.join(self.out, "checks.json")))
        door.work, door.told, door.tool_seen, door.tool_told = self.work, [], {}, {}
        greeting = os.path.join(self.work, "cards", "a.greeting")
        os.makedirs(os.path.dirname(greeting))
        open(greeting, "w").write("goodbye\n")
        asked = {"messages": [{"role": "system", "content": "x"}, {"role": "user", "content": "go"}]}
        door.with_tool_checks(asked)
        (at, said), = door.told
        self.assertEqual(at, 2)
        self.assertIn("Visor checked cards/a.greeting with `greet-check cards/a.greeting` after your last change, and "
                      "it found problems (exit 1)", said)
        self.assertIn(f"{greeting}: a greeting starts with hello", said)
        door.with_tool_checks(asked)
        self.assertEqual(len(door.told), 1, "nothing changed, nothing said")
        open(greeting, "w").write("hello there\n")
        door.with_tool_checks(asked)
        self.assertEqual(door.told[-1][1], "Visor checked cards/a.greeting again with `greet-check cards/a.greeting`: "
                                           "no problems now.")

    def test_a_check_of_the_whole_workspace_runs_once_when_what_it_covers_changes(self):
        door = load_model_door().Door
        entry = json.load(open(os.path.join(self.out, "checks.json")))[0]
        script = 'cd {job}\nfor f in *.greeting; do grep -q "^hello" "$f" || echo "$f"; done'
        door.tool_checks = [dict(entry, run=script, each=tools.each_file(script))]
        self.assertFalse(door.tool_checks[0]["each"])
        door.work, door.told, door.tool_seen, door.tool_told = self.work, [], {}, {}
        for name in ("a", "b"):
            open(os.path.join(self.work, f"{name}.greeting"), "w").write("hello\n")
        asked = {"messages": [{"role": "user", "content": "go"}]}
        door.with_tool_checks(asked)
        self.assertEqual(door.told, [], "a first look that finds nothing says nothing")
        open(os.path.join(self.work, "b.greeting"), "w").write("goodbye\n")
        door.with_tool_checks(asked)
        (_, said), = door.told
        self.assertIn("Visor checked the `*.greeting` files with hello's check after your last change. It passed, "
                      "and it said this:\n\nb.greeting", said)
        open(os.path.join(self.work, "b.greeting"), "w").write("hello again\n")
        door.with_tool_checks(asked)
        self.assertIn("again with hello's check: no problems now.", door.told[-1][1])

    def test_after_the_round_what_it_made_is_checked_again_and_an_errand_s_files_are_kept(self):
        old = os.path.join(self.work, "old.greeting")
        open(old, "w").write("goodbye\n")
        os.utime(old, (time.time() - 600, time.time() - 600))
        started = os.path.join(self.out, "started")
        open(started, "w").close()
        os.utime(started, (time.time() - 60, time.time() - 60))
        open(os.path.join(self.work, "new.greeting"), "w").write("hello\n")
        show = os.path.join(self.tmp.name, "shown")
        os.makedirs(show)
        self.assertEqual(tools.final(self.out, self.work, os.stat(started).st_mtime, show), 1)
        said = open(os.path.join(self.out, "final.md")).read()
        # A step that passes and still says something is shown open: a warning leaves the exit status alone.
        self.assertIn("- `new.greeting`, by hello's `greet-draw new.greeting`: passed, and it said something.\n"
                      "  > [!quote] What it said\n", said)
        self.assertIn("  > drew new.greeting", said)
        self.assertNotIn("old.greeting", said, "only what the round made")
        self.assertEqual(open(os.path.join(self.work, "new.png")).read(), "PNG")
        self.assertEqual(os.listdir(show), ["new.greeting"])
        # Kept once: not again when the agent showed it as it is, beside it when it has changed since.
        tools.final(self.out, self.work, os.stat(started).st_mtime, show)
        self.assertEqual(os.listdir(show), ["new.greeting"])
        open(os.path.join(self.work, "new.greeting"), "w").write("hello again\n")
        tools.final(self.out, self.work, os.stat(started).st_mtime, show)
        self.assertEqual(sorted(os.listdir(show)), ["new 2.greeting", "new.greeting"])

    def test_a_check_that_passes_and_still_warns_is_told_as_something_to_deal_with(self):
        door = load_model_door().Door
        entry = json.load(open(os.path.join(self.out, "checks.json")))[0]
        door.tool_checks = [dict(entry, run='echo "{file}:3: warning: beat 2 is said by the wrong person"')]
        door.work, door.told, door.tool_seen, door.tool_told = self.work, [], {}, {}
        open(os.path.join(self.work, "a.greeting"), "w").write("hello\n")
        door.with_tool_checks({"messages": [{"role": "user", "content": "go"}]})
        (_, said), = door.told
        self.assertIn("Visor checked a.greeting with `echo \"a.greeting:3: warning: beat 2 is said by the wrong "
                      "person\"` after your last change. It passed, and it said this:", said)
        self.assertIn("Deal with every warning in it before you go on.", said)
        self.assertNotIn("no problems", said)

    def test_after_the_round_the_steps_run_in_order_and_a_text_step_s_words_are_in_the_reply(self):
        finals = json.load(open(os.path.join(self.out, "finals.json")))
        finals[0]["steps"] = tools.steps_of([{"files": "*.greeting", "run": "greet-check {file}"},
                                             {"run": "cat {file}", "show": "text"}, {"run": "greet-draw {file}"}])
        json.dump(finals, open(os.path.join(self.out, "finals.json"), "w"))
        open(os.path.join(self.work, "good.greeting"), "w").write("hello\n## Page 1\nMara: hi\n")
        open(os.path.join(self.work, "bad.greeting"), "w").write("goodbye\n")
        self.assertEqual(tools.final(self.out, self.work, time.time() - 60), 2)
        said = open(os.path.join(self.out, "final.md")).read()
        self.assertIn("- `good.greeting`, by hello's `greet-check good.greeting`: passed.\n"
                      "- `good.greeting`, by hello's `cat good.greeting`:\n\n  > [!note] What it wrote\n  > hello\n"
                      "  > ## Page 1\n  > Mara: hi\n\n- `good.greeting`, by hello's `greet-draw good.greeting`: passed, "
                      "and it said something.", said)
        self.assertNotIn("\n## ", said, "the reply's own sections are not broken by a script's headings")
        self.assertIn("- `bad.greeting`, by hello's `greet-check bad.greeting`: **failed** (exit 1).", said)
        self.assertIn("- `bad.greeting`, by hello's `cat bad.greeting`: not run, as `greet-check bad.greeting` failed.",
                      said)
        self.assertTrue(os.path.exists(os.path.join(self.work, "good.png")))
        self.assertFalse(os.path.exists(os.path.join(self.work, "bad.png")))

    def test_every_picture_the_steps_make_goes_to_the_note_named_after_its_file(self):
        finals = json.load(open(os.path.join(self.out, "finals.json")))
        finals[0]["steps"] = tools.steps_of([
            {"files": "*.greeting", "run": "mkdir -p {dir}/out/{name} && cp {file} {dir}/out/{name}/page_001.png"
                                           " && echo two > {dir}/out/{name}/page_002.png"},
            {"run": "greet-check {file}"}])
        json.dump(finals, open(os.path.join(self.out, "finals.json"), "w"))
        os.makedirs(os.path.join(self.work, "out", "old"))
        open(os.path.join(self.work, "out", "old", "page_001.png"), "w").write("from before")
        open(os.path.join(self.work, "one.greeting"), "w").write("hello one\n")
        open(os.path.join(self.work, "two.greeting"), "w").write("goodbye\n")
        pictures = os.path.join(self.tmp.name, "shown")
        os.makedirs(pictures)
        self.assertEqual(tools.final(self.out, self.work, time.time() - 60, pictures=pictures), 2)
        # Both files' pages, the one whose check then failed too, and nothing the steps did not make.
        self.assertEqual(sorted(os.listdir(pictures)), ["one-page_001.png", "one-page_002.png",
                                                        "two-page_001.png", "two-page_002.png"])
        self.assertEqual(open(os.path.join(pictures, "two-page_001.png")).read(), "goodbye\n")
        self.assertIn("**failed**", open(os.path.join(self.out, "final.md")).read())

    def test_when_the_agent_is_done_what_its_checks_still_find_is_kept_for_the_part_that_carries_on(self):
        still = os.path.join(self.out, tools.STILL)
        open(os.path.join(self.work, "good.greeting"), "w").write("hello\n")
        open(os.path.join(self.work, "bad.greeting"), "w").write("goodbye\n")
        self.assertEqual(tools.recheck(self.out, self.work, time.time() - 60), 1)
        said = open(still).read()
        self.assertIn("`greet-check bad.greeting` (exit 1):", said)
        self.assertIn("bad.greeting: a greeting starts with hello", said)
        self.assertNotIn("good.greeting", said)
        open(os.path.join(self.work, "bad.greeting"), "w").write("hello again\n")
        self.assertEqual(tools.recheck(self.out, self.work, time.time() - 60), 0)
        self.assertFalse(os.path.exists(still), "nothing left, nothing to tell")

    def test_a_check_can_read_the_round_s_task_as_the_agent_was_given_it(self):
        task = os.path.join(self.tmp.name, "card.md")
        open(task, "w").write('A card.\n\nMara: "Happy birthday, Tom!"\n')
        out = os.path.join(self.tmp.name, "results", "tools-2")
        self.assertEqual(tools.prepare(out, self.work, True, [("hello", self.tool)], task=task), [])
        self.assertIn(f"{tools.TASK_INSIDE}={out}/task:ro", json.load(open(os.path.join(out, "door.json")))["maps"])
        entry = dict(json.load(open(os.path.join(out, "checks.json")))[0], run="grep '^Mara:' {task}; touch {task}")
        open(os.path.join(self.work, "a.greeting"), "w").write("hello\n")
        status, said = tools.check_file(entry, os.path.join(self.work, "a.greeting"), self.work)
        self.assertIn('Mara: "Happy birthday, Tom!"', said)
        self.assertIn("Read-only file system", said, "the task is the owner's: no check changes it")


if __name__ == "__main__":
    unittest.main()
