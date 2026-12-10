#!/usr/bin/env python3
"""Visor's own Ollama: a copy of the model server that visor's account installs, runs and keeps up to date
itself, with no root (VISOR.md's `Own Ollama` box, dispatcher/own_ollama.py).

Ollama installed for the whole system belongs to root: its program in /usr/local/bin, its service the system's,
its models its own account's. Visor runs as an ordinary account, so it can neither update that copy nor restart
it. Ollama's Linux release is a self-contained archive, though, the program and the libraries it loads, and any
account can run `ollama serve`. So visor keeps its own:

    <home>/versions/<version>/   one release, unpacked: bin/ollama and lib/ollama
    <home>/current               a link to the version that is served
    <home>/models                the models it has (OLLAMA_MODELS)
    <home>/home                  its home folder, where it keeps its key (HOME)
    <home>/downloads             archives on their way in, gone once unpacked

`install` asks GitHub for Ollama's latest release, and when that is not the version installed, downloads the
archive for this machine (with the ROCm one beside it on a machine with an AMD card), checks each against the
SHA-256 the release publishes, unpacks it into a folder of its own, checks that the program in it runs, and only
then points `current` at it. Nothing unverified is ever unpacked: an archive the release gives no checksum for is
refused. The version before stays, for the server still running on it until visor restarts it; any older one goes.

The service that serves it is a systemd user service (`visor-ollama.service`, `unit`), which visor writes, starts
and restarts when it is idle. It answers at an address of its own (127.0.0.1:11435 by default), since the system's
Ollama keeps 11434 and visor cannot stop it.

Usage: own_ollama.py install HOME     prints what it did on its last line; exit 0 when installed or up to date
       own_ollama.py version HOME     prints the version installed, or nothing
"""

import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import urllib.request

RELEASE = "https://api.github.com/repos/ollama/ollama/releases/latest"
SERVICE = "visor-ollama.service"
ADDRESS = "127.0.0.1:11435"
CHECKSUMS = "sha256sum.txt"
# What the release's archives are called: tgz in older releases, tar.zst in newer ones.
ARCHIVE = r"ollama-linux-{arch}{extra}\.(?:tgz|tar\.zst)"
# Settings of the system's Ollama service that are carried over to visor's own, so that both run models the
# same way: Ollama's own (flash attention, the cache's type and the like) and which graphics cards it uses.
# Where to listen and where models are kept are visor's own, never carried over.
CARRIED = re.compile(r"^(OLLAMA_\w+|CUDA_VISIBLE_DEVICES|HIP_VISIBLE_DEVICES|ROCR_VISIBLE_DEVICES|GPU_DEVICE_ORDINAL)$")
NOT_CARRIED = ("OLLAMA_HOST", "OLLAMA_MODELS")
TIMEOUT = 60


class Failed(Exception):
    """Why an install could not be done, for the owner."""


def arch(machine=None):
    """This machine's architecture as Ollama's archives name it."""
    machine = (machine or platform.machine()).lower()
    if machine in ("x86_64", "amd64"):
        return "amd64"
    if machine in ("aarch64", "arm64"):
        return "arm64"
    raise Failed(f"Ollama publishes no Linux build for this machine's processor, `{machine}`")


def amd_card():
    """Whether this machine has an AMD graphics card that ROCm can drive: its kernel driver's device, and no
    NVIDIA one, whose libraries the main archive already has."""
    return os.path.exists("/dev/kfd") and not os.path.exists("/dev/nvidia0")


def archives(release, machine, amd):
    """The release's assets to install, in order: the archive for this machine, then with amd its ROCm one.
    Raises Failed when the release has no archive for this machine."""
    assets = release.get("assets") or []
    def find(extra):
        pattern = re.compile(ARCHIVE.format(arch=re.escape(machine), extra=extra) + "$")
        return next((a for a in assets if pattern.match(a.get("name") or "")), None)
    main = find("")
    if main is None:
        raise Failed(f"Ollama's release {release.get('tag_name', '')} has no archive for linux-{machine}")
    rocm = find("-rocm") if amd else None
    return [main] + ([rocm] if rocm else [])


def checksums(text):
    """sha256sum's lines, `<hex>  <name>`, as {name: hex}; a name's leading `./` or `*` taken off."""
    found = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            found[re.sub(r"^\*?(\./)?", "", parts[1])] = parts[0].lower()
    return found


def expected(asset, sums):
    """The SHA-256 an asset must have: from the release's checksum file, else the digest GitHub keeps for it.
    Raises Failed when there is neither: nothing unverified is installed."""
    if asset["name"] in sums:
        return sums[asset["name"]]
    digest = asset.get("digest") or ""
    if digest.startswith("sha256:") and re.fullmatch(r"[0-9a-fA-F]{64}", digest[7:]):
        return digest[7:].lower()
    raise Failed(f"Ollama's release gives no SHA-256 for `{asset['name']}`, so it was not installed")


def version_of(tag):
    """A release's version, from its tag: v0.41.2 is 0.41.2."""
    return tag[1:] if tag.startswith("v") else tag


def installed(home):
    """The version installed and served from home, or None."""
    target = os.path.join(home, "current")
    if not os.path.islink(target) or not os.path.isfile(binary(home)):
        return None
    return os.path.basename(os.readlink(target).rstrip("/"))


def binary(home):
    """The program of the version installed."""
    return os.path.join(home, "current", "bin", "ollama")


def _request(url):
    return urllib.request.Request(url, headers={"User-Agent": "visor", "Accept": "application/vnd.github+json"})


def latest(fetch=None):
    """Ollama's latest release, as GitHub describes it."""
    fetch = fetch or (lambda url: urllib.request.urlopen(_request(url), timeout=TIMEOUT).read())
    try:
        return json.loads(fetch(RELEASE))
    except (OSError, ValueError) as error:
        raise Failed(f"GitHub did not say which release of Ollama is the latest: {error}")


def download(url, path, sha256):
    """Fetch url into path, checking its SHA-256 as it comes. Raises Failed, leaving nothing, when it differs."""
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(_request(url), timeout=TIMEOUT) as answer, open(path, "wb") as out:
            while True:
                chunk = answer.read(1 << 20)
                if not chunk:
                    break
                digest.update(chunk)
                out.write(chunk)
    except OSError as error:
        _remove(path)
        raise Failed(f"`{os.path.basename(path)}` could not be downloaded: {error}")
    if digest.hexdigest() != sha256:
        _remove(path)
        raise Failed(f"`{os.path.basename(path)}` is not what Ollama's release says it is (its SHA-256 differs), "
                     "so it was not installed")


def _remove(path):
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    else:
        try:
            os.remove(path)
        except OSError:
            pass


def install(home, fetch=None, get=download, machine=None, amd=None):
    """Install Ollama's latest release into home, unless it is the version there already. Returns what was done,
    for the owner. Raises Failed, leaving the version installed as it was, when it cannot be done."""
    release = latest(fetch)
    tag = release.get("tag_name") or ""
    version = version_of(tag)
    if not re.fullmatch(r"[0-9A-Za-z._+-]+", version or ""):
        raise Failed(f"Ollama's latest release has a tag visor cannot use as a folder's name: `{tag}`")
    if installed(home) == version:
        return f"up to date: Ollama {version}"
    wanted = archives(release, machine or arch(), amd_card() if amd is None else amd)
    sums = {}
    listed = next((a for a in release.get("assets") or [] if a.get("name") == CHECKSUMS), None)
    if listed:
        try:
            raw = (fetch or (lambda url: urllib.request.urlopen(_request(url), timeout=TIMEOUT).read()))(
                listed["browser_download_url"])
            sums = checksums(raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw)
        except OSError as error:
            raise Failed(f"Ollama's checksums could not be downloaded: {error}")
    for folder in ("versions", "models", "home", "downloads"):
        os.makedirs(os.path.join(home, folder), exist_ok=True)
    part = os.path.join(home, "versions", version + ".part")
    _remove(part)
    os.makedirs(part)
    try:
        for asset in wanted:
            sha = expected(asset, sums)
            archive = os.path.join(home, "downloads", asset["name"])
            get(asset["browser_download_url"], archive, sha)
            # tar finds the compression itself, gzip or zstd (the zstd program, which apt itself uses).
            done = subprocess.run(["tar", "-xf", archive, "-C", part], capture_output=True, text=True)
            _remove(archive)
            if done.returncode:
                raise Failed(f"`{asset['name']}` could not be unpacked: "
                             f"{(done.stderr.strip().splitlines() or ['tar said nothing'])[-1]}")
        program = os.path.join(part, "bin", "ollama")
        if not os.access(program, os.X_OK):
            raise Failed(f"Ollama {version}'s archive holds no `bin/ollama`")
        try:
            ran = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=60,
                                 env=dict(os.environ, OLLAMA_HOST="127.0.0.1:1"))
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Failed(f"Ollama {version}'s program does not run here: {error}")
        if version not in ran.stdout + ran.stderr:
            raise Failed(f"Ollama {version}'s program does not run here: "
                         f"{(ran.stdout + ran.stderr).strip()[-300:] or f'it exited with {ran.returncode}'}")
    except Failed:
        _remove(part)
        raise
    final = os.path.join(home, "versions", version)
    _remove(final)
    os.rename(part, final)
    before = installed(home)
    link = os.path.join(home, "current.new")
    _remove(link)
    os.symlink(os.path.join("versions", version), link)
    os.replace(link, os.path.join(home, "current"))
    # The version before stays, for the server still running on it until it is restarted; older ones go.
    for name in os.listdir(os.path.join(home, "versions")):
        if name not in (version, before):
            _remove(os.path.join(home, "versions", name))
    return f"installed Ollama {version}" + (f", in place of {before}" if before else "")


def carried(environment):
    """What of the system's Ollama service's environment visor's own is given: `systemctl show ollama
    --property=Environment --value`, as {name: value}."""
    try:
        words = shlex.split(environment or "")
    except ValueError:
        return {}
    found = {}
    for word in words:
        name, sep, value = word.partition("=")
        if sep and CARRIED.match(name) and name not in NOT_CARRIED:
            found[name] = value
    return found


def unit(home, address, extra=None):
    """The systemd user service that serves the version installed in home, at address."""
    def quoted(name, value):
        value = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
        return f'Environment="{name}={value}"'
    environment = {"OLLAMA_HOST": address, "OLLAMA_MODELS": os.path.join(home, "models"),
                   "HOME": os.path.join(home, "home"), **(extra or {})}
    return "\n".join([
        "[Unit]",
        "Description=Visor's own Ollama: the model server its runs use, kept up to date by visor",
        "",
        "[Service]",
        "# Written by visor (dispatcher/own_ollama.py) whenever it starts this; an edit here is overwritten.",
        f"ExecStart={binary(home)} serve",
        *[quoted(name, value) for name, value in sorted(environment.items())],
        "Restart=on-failure",
        "RestartSec=10",
        "",
        "[Install]",
        "WantedBy=default.target",
        ""])


def main(argv):
    if len(argv) == 3 and argv[1] == "install":
        try:
            print(install(argv[2]))
        except Failed as error:
            print(f"FAILED: {error}")
            return 1
        return 0
    if len(argv) == 3 and argv[1] == "version":
        print(installed(argv[2]) or "")
        return 0
    print(__doc__.split("Usage:", 1)[1].strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
