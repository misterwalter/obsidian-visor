"""Visor's own Ollama: choosing, checking and installing a release (own_ollama.py), and the dispatcher's part,
which installs, serves and uses it while VISOR.md's box is ticked (dispatcher/own_ollama.py)."""

import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import textwrap
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import dispatch  # noqa: E402
import own_ollama  # noqa: E402
import server_note  # noqa: E402


def program(version, works=True):
    """A stand-in for Ollama's program: says its version as `ollama --version` does, or fails to."""
    if works:
        return f"#!/bin/sh\necho 'Warning: could not connect to a running Ollama instance'\necho 'Warning: client version is {version}'\n"
    return "#!/bin/sh\necho 'cannot run here' >&2\nexit 1\n"


def archive(version, works=True):
    """An archive laid out as Ollama's are: bin/ollama and lib/ollama."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for name, text, mode in (("bin/ollama", program(version, works), 0o755), ("lib/ollama/libggml.so", "", 0o644)):
            body = text.encode()
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(body), mode
            tar.addfile(info, io.BytesIO(body))
    return data.getvalue()


class Releases:
    """GitHub, as far as an install asks it: the latest release, its checksums and its archives."""

    def __init__(self, version, works=True, sums=True, digest=False, rocm=False):
        self.files = {"ollama-linux-amd64.tgz": archive(version, works), "ollama-linux-arm64.tgz": archive(version)}
        if rocm:
            self.files["ollama-linux-amd64-rocm.tgz"] = archive(version)
        assets = [{"name": name, "browser_download_url": f"https://example.invalid/{name}",
                   **({"digest": "sha256:" + hashlib.sha256(body).hexdigest()} if digest else {})}
                  for name, body in self.files.items()]
        if sums:
            self.sums = "".join(f"{hashlib.sha256(body).hexdigest()}  ./{name}\n" for name, body in self.files.items())
            assets.append({"name": "sha256sum.txt", "browser_download_url": "https://example.invalid/sha256sum.txt"})
        self.release = {"tag_name": f"v{version}", "assets": assets}
        self.fetched = []

    def fetch(self, url):
        self.fetched.append(url)
        if url == own_ollama.RELEASE:
            return json.dumps(self.release).encode()
        return self.sums.encode()

    def get(self, url, path, sha256):
        body = self.files[url.rsplit("/", 1)[1]]
        if hashlib.sha256(body).hexdigest() != sha256:
            raise own_ollama.Failed("checksum")
        with open(path, "wb") as f:
            f.write(body)
        self.fetched.append(url)


class ReleaseTest(unittest.TestCase):
    def test_the_archive_for_this_machine_and_with_an_amd_card_its_rocm_one(self):
        release = Releases("0.41.2", rocm=True).release
        self.assertEqual([a["name"] for a in own_ollama.archives(release, "amd64", False)], ["ollama-linux-amd64.tgz"])
        self.assertEqual([a["name"] for a in own_ollama.archives(release, "amd64", True)],
                         ["ollama-linux-amd64.tgz", "ollama-linux-amd64-rocm.tgz"])
        self.assertEqual([a["name"] for a in own_ollama.archives(release, "arm64", True)], ["ollama-linux-arm64.tgz"])

    def test_newer_releases_archives_are_tar_zst(self):
        release = {"tag_name": "v0.50.0", "assets": [{"name": "ollama-linux-amd64.tar.zst"},
                                                     {"name": "ollama-linux-amd64-jetpack6.tar.zst"}]}
        self.assertEqual([a["name"] for a in own_ollama.archives(release, "amd64", False)],
                         ["ollama-linux-amd64.tar.zst"])

    def test_a_release_with_no_archive_for_this_machine_is_said(self):
        with self.assertRaisesRegex(own_ollama.Failed, "no archive for linux-amd64"):
            own_ollama.archives({"tag_name": "v1", "assets": [{"name": "ollama-darwin.tgz"}]}, "amd64", False)

    def test_machines(self):
        self.assertEqual(own_ollama.arch("x86_64"), "amd64")
        self.assertEqual(own_ollama.arch("aarch64"), "arm64")
        with self.assertRaises(own_ollama.Failed):
            own_ollama.arch("riscv64")

    def test_checksums_from_the_release_file_else_githubs_digest_else_refused(self):
        sums = own_ollama.checksums("ab" * 32 + "  ./ollama-linux-amd64.tgz\nnot a line\n" + "CD" * 32 + " *other.tgz\n")
        self.assertEqual(sums, {"ollama-linux-amd64.tgz": "ab" * 32, "other.tgz": "cd" * 32})
        self.assertEqual(own_ollama.expected({"name": "other.tgz", "digest": "sha256:" + "ef" * 32}, sums), "cd" * 32)
        self.assertEqual(own_ollama.expected({"name": "x.tgz", "digest": "sha256:" + "EF" * 32}, sums), "ef" * 32)
        with self.assertRaisesRegex(own_ollama.Failed, "no SHA-256"):
            own_ollama.expected({"name": "x.tgz"}, sums)
        with self.assertRaisesRegex(own_ollama.Failed, "no SHA-256"):
            own_ollama.expected({"name": "x.tgz", "digest": "md5:abc"}, sums)

    def test_a_download_whose_checksum_differs_leaves_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = os.path.join(tmp, "source.tgz"), os.path.join(tmp, "got.tgz")
            with open(source, "wb") as f:
                f.write(b"what came")
            with self.assertRaisesRegex(own_ollama.Failed, "SHA-256 differs"):
                own_ollama.download("file://" + source, target, "00" * 32)
            self.assertFalse(os.path.exists(target))
            own_ollama.download("file://" + source, target, hashlib.sha256(b"what came").hexdigest())
            self.assertEqual(open(target, "rb").read(), b"what came")

    def test_the_system_services_own_settings_are_carried_over_but_never_where_it_listens_or_keeps_models(self):
        shown = ('OLLAMA_FLASH_ATTENTION=1 "OLLAMA_KV_CACHE_TYPE=q8_0" OLLAMA_HOST=0.0.0.0 '
                 'OLLAMA_MODELS=/srv/models CUDA_VISIBLE_DEVICES=0 PATH=/usr/bin')
        self.assertEqual(own_ollama.carried(shown), {"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0",
                                                     "CUDA_VISIBLE_DEVICES": "0"})
        self.assertEqual(own_ollama.carried(""), {})
        self.assertEqual(own_ollama.carried('OLLAMA_X="unclosed'), {})

    def test_the_service_serves_the_version_installed_at_its_own_address_with_its_own_models_and_home(self):
        unit = own_ollama.unit("/srv/tools/ollama", "127.0.0.1:11435", {"OLLAMA_NOTE": "50%"})
        self.assertIn("ExecStart=/srv/tools/ollama/current/bin/ollama serve\n", unit)
        self.assertIn('Environment="OLLAMA_HOST=127.0.0.1:11435"\n', unit)
        self.assertIn('Environment="OLLAMA_MODELS=/srv/tools/ollama/models"\n', unit)
        self.assertIn('Environment="HOME=/srv/tools/ollama/home"\n', unit)
        self.assertIn('Environment="OLLAMA_NOTE=50%%"\n', unit, "a percent sign is systemd's own, so doubled")
        self.assertIn("WantedBy=default.target", unit)


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = os.path.join(self.tmp.name, "ollama")

    def tearDown(self):
        self.tmp.cleanup()

    def install(self, releases, **kw):
        return own_ollama.install(self.home, fetch=releases.fetch, get=releases.get, machine="amd64",
                                  amd=kw.get("amd", False))

    def test_installed_checked_and_served_from_current_then_up_to_date(self):
        self.assertIsNone(own_ollama.installed(self.home))
        self.assertEqual(self.install(Releases("0.41.2")), "installed Ollama 0.41.2")
        self.assertEqual(own_ollama.installed(self.home), "0.41.2")
        self.assertTrue(os.access(own_ollama.binary(self.home), os.X_OK))
        self.assertTrue(os.path.isfile(os.path.join(self.home, "current", "lib", "ollama", "libggml.so")))
        for folder in ("models", "home"):
            self.assertTrue(os.path.isdir(os.path.join(self.home, folder)))
        self.assertEqual(os.listdir(os.path.join(self.home, "downloads")), [], "archives go once unpacked")
        again = Releases("0.41.2")
        self.assertEqual(self.install(again), "up to date: Ollama 0.41.2")
        self.assertEqual(again.fetched, [own_ollama.RELEASE], "nothing downloaded when up to date")

    def test_a_new_version_keeps_the_one_before_for_the_server_still_on_it_and_drops_older_ones(self):
        self.install(Releases("0.40.1"))
        self.install(Releases("0.41.0"))
        self.assertEqual(self.install(Releases("0.41.2")), "installed Ollama 0.41.2, in place of 0.41.0")
        self.assertEqual(sorted(os.listdir(os.path.join(self.home, "versions"))), ["0.41.0", "0.41.2"])
        self.assertEqual(os.readlink(os.path.join(self.home, "current")), os.path.join("versions", "0.41.2"))

    def test_with_an_amd_card_the_rocm_archive_is_unpacked_too(self):
        releases = Releases("0.41.2", rocm=True)
        self.install(releases, amd=True)
        self.assertIn("https://example.invalid/ollama-linux-amd64-rocm.tgz", releases.fetched)

    def test_githubs_own_digest_serves_when_the_release_has_no_checksum_file(self):
        self.assertEqual(self.install(Releases("0.41.2", sums=False, digest=True)), "installed Ollama 0.41.2")

    def test_a_release_with_no_checksum_at_all_is_not_installed(self):
        with self.assertRaisesRegex(own_ollama.Failed, "no SHA-256"):
            self.install(Releases("0.41.2", sums=False))
        self.assertIsNone(own_ollama.installed(self.home))
        self.assertEqual(os.listdir(os.path.join(self.home, "versions")), [], "no part left behind")

    def test_a_program_that_does_not_run_here_leaves_the_version_installed_as_it_was(self):
        self.install(Releases("0.40.1"))
        with self.assertRaisesRegex(own_ollama.Failed, "does not run here"):
            self.install(Releases("0.41.2", works=False))
        self.assertEqual(own_ollama.installed(self.home), "0.40.1")
        self.assertEqual(os.listdir(os.path.join(self.home, "versions")), ["0.40.1"])

    def test_a_tag_that_cannot_be_a_folder_is_refused(self):
        releases = Releases("0.41.2")
        releases.release["tag_name"] = "../../etc"
        with self.assertRaisesRegex(own_ollama.Failed, "tag"):
            self.install(releases)

    def test_github_not_answering_is_said(self):
        def fetch(url):
            raise OSError("no route to host")
        with self.assertRaisesRegex(own_ollama.Failed, "no route to host"):
            own_ollama.install(self.home, fetch=fetch, machine="amd64", amd=False)


class NoteTest(unittest.TestCase):
    def test_the_box_is_read_and_shown_with_what_visor_has(self):
        said = {"auto": True, "paused": False, "default_model": "small", "review": False, "reviewer": "small",
                "direct": False, "own_ollama": False, **server_note.DEFAULTS}
        text = server_note.render(said, {}, [], ["small"], ollama=["Visor's own: Ollama 0.41.2, at 127.0.0.1:11435."])
        self.assertIn("## Ollama\n\n- [ ] Own Ollama (", text)
        self.assertIn("Visor's own: Ollama 0.41.2", text)
        found, _, problems = server_note.read(text.replace("- [ ] Own Ollama", "- [x] Own Ollama"), said, ["small"])
        self.assertEqual(problems, [])
        self.assertIs(found["own_ollama"], True)
        self.assertNotIn("## Ollama", server_note.render(said, {}, [], ["small"]))


class DispatcherTest(unittest.TestCase):
    """The dispatcher's part, with systemd and the server stood in for."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        tasks = os.path.join(root, "tasks")
        for folder in dispatch.FOLDERS:
            os.makedirs(os.path.join(tasks, folder))
        self.home = os.path.join(root, "own")
        config = os.path.join(root, "visor.conf")
        with open(config, "w") as f:
            f.write(textwrap.dedent(f"""\
                [visor]
                tasks = {tasks}
                galleries = no
                ollama = 127.0.0.1:11434
                own_ollama_home = {self.home}
                """))
        self.state = os.path.join(root, "state")
        os.makedirs(self.state)
        self.logged = []
        self.d = dispatch.Dispatcher(config, self.state, other_run_active=lambda: False, log=self.logged.append)
        self.d.own_unit_dir = os.path.join(root, "units")
        # The installer: one that installs the version it is given, as the real one would, from no network.
        self.installer = os.path.join(root, "installer.py")
        self.version = "0.41.2"
        self.write_installer()
        self.d.own_program = self.installer
        self.systemctl, self.active, self.answers, self.loaded = [], False, None, {}
        def systemctl(*args):
            self.systemctl.append(args)
            if args[0] == "restart":
                self.active, self.answers = True, own_ollama.installed(self.home)
            if args[0] == "disable":
                self.active, self.answers = False, None
            return own_ollama.subprocess.CompletedProcess(args, 0 if args[0] != "is-active" or self.active else 3, "", "")
        self.d._own_systemctl = systemctl
        self.d._own_version = lambda: self.answers
        self.d._own_carried = lambda: {}
        self.d._loaded = lambda: self.loaded

    def tearDown(self):
        self.tmp.cleanup()

    def write_installer(self):
        with open(self.installer, "w") as f:
            f.write(textwrap.dedent(f"""\
                import os, sys
                home = sys.argv[2]
                folder = os.path.join(home, "versions", {self.version!r}, "bin")
                os.makedirs(folder, exist_ok=True)
                open(os.path.join(folder, "ollama"), "w").close()
                if os.path.islink(os.path.join(home, "current")):
                    os.remove(os.path.join(home, "current"))
                os.symlink(os.path.join("versions", {self.version!r}), os.path.join(home, "current"))
                print("installed Ollama {self.version}")
                """))

    def tend(self, idle=True):
        self.d.tend_own_ollama(idle)
        if self.d.own["job"]:
            self.d.own["job"].wait()
            self.d.tend_own_ollama(idle)

    def test_unticked_visor_uses_the_systems_and_installs_nothing(self):
        self.tend()
        self.assertEqual(self.d.ollama, "127.0.0.1:11434")
        self.assertIsNone(own_ollama.installed(self.home))
        self.assertIn("Visor uses the system's Ollama", "\n".join(self.d.own_ollama_lines()))

    def test_ticked_it_is_installed_when_idle_served_and_used(self):
        self.d.own_ollama = True
        self.tend(idle=False)
        self.assertIsNone(self.d.own["job"], "nothing installed under a job")
        self.assertEqual(self.d.ollama, "127.0.0.1:11434")
        self.tend()
        self.assertEqual(own_ollama.installed(self.home), "0.41.2")
        self.assertIn(("restart", own_ollama.SERVICE), self.systemctl)
        self.assertEqual(self.d.ollama, own_ollama.ADDRESS)
        self.assertEqual(self.d.ollama_command, own_ollama.binary(self.home))
        unit = open(os.path.join(self.d.own_unit_dir, own_ollama.SERVICE)).read()
        self.assertIn(f"ExecStart={own_ollama.binary(self.home)} serve", unit)
        self.assertIn("serving Ollama 0.41.2 at 127.0.0.1:11435", self.d.own["said"])
        self.assertIn("answering as 0.41.2", "\n".join(self.d.own_ollama_lines()))

    def test_a_new_version_is_served_only_once_nothing_is_loaded(self):
        self.d.own_ollama = True
        self.tend()
        self.version = "0.42.0"
        self.write_installer()
        self.d.own["check_now"] = True
        self.loaded = {"qwen4a:latest": 1.0}
        self.systemctl.clear()
        self.tend()
        self.assertEqual(own_ollama.installed(self.home), "0.42.0")
        self.assertNotIn(("restart", own_ollama.SERVICE), self.systemctl, "a model is loaded: it waits")
        self.assertIn("served once nothing is loaded", "\n".join(self.d.own_ollama_lines()))
        self.loaded = {}
        self.tend()
        self.assertIn(("restart", own_ollama.SERVICE), self.systemctl)
        self.assertIn("serving Ollama 0.42.0", self.d.own["said"])

    def test_it_is_looked_at_again_only_every_six_hours_unless_update_now(self):
        self.d.own_ollama = True
        clock = [1000.0]
        self.d.now = lambda: clock[0]
        self.tend()
        clock[0] += 3600
        self.d.tend_own_ollama(True)
        self.assertIsNone(self.d.own["job"])
        self.d.own["check_now"] = True
        self.d.tend_own_ollama(True)
        self.assertIsNotNone(self.d.own["job"])
        self.d.own["job"].wait()

    def test_a_failed_install_is_said_and_tried_again_an_hour_later(self):
        with open(self.installer, "w") as f:
            f.write("print('FAILED: GitHub did not say')\nraise SystemExit(1)\n")
        self.d.own_ollama = True
        clock = [1000.0]
        self.d.now = lambda: clock[0]
        self.tend()
        self.assertIn("FAILED: GitHub did not say", self.d.own["said"])
        self.assertEqual(self.d.ollama, "127.0.0.1:11434", "still the system's")
        clock[0] += 3599
        self.d.tend_own_ollama(True)
        self.assertIsNone(self.d.own["job"])
        clock[0] += 1
        self.d.tend_own_ollama(True)
        self.assertIsNotNone(self.d.own["job"])
        self.d.own["job"].wait()

    def test_once_installed_it_is_used_while_ticked_even_when_it_does_not_answer(self):
        self.d.own_ollama = True
        self.tend()
        self.answers = None
        self.d.tend_own_ollama(False)
        self.assertEqual(self.d.ollama, own_ollama.ADDRESS, "never slips back to the system's, to pull models there")
        self.assertIn("**not answering**", "\n".join(self.d.own_ollama_lines()))

    def test_unticked_it_is_stopped_and_visor_goes_back_to_the_systems_keeping_what_it_installed(self):
        self.d.own_ollama = True
        self.tend()
        self.d.own_ollama = False
        self.tend()
        self.assertIn(("disable", "--now", own_ollama.SERVICE), self.systemctl)
        self.assertEqual(self.d.ollama, "127.0.0.1:11434")
        self.assertEqual(own_ollama.installed(self.home), "0.41.2")
        self.assertIn("is installed and stopped", "\n".join(self.d.own_ollama_lines()))


if __name__ == "__main__":
    unittest.main()
