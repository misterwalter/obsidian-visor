# The sandbox

The words for its parts, the wall, the doors and the self-check, are in
[Walls and doors, in brief](../README.md#walls-and-doors-in-brief).

## What the wall allows

The agent runs with every command approved in advance, so whatever its account
can do, the model can do unobserved. An instruction to stay in its folder is a
request. The sandbox makes it a fact, enforced by the kernel.

**Wall 1, around the agent** (`wall.sh`, using bubblewrap):

| | Inside the wall |
|---|---|
| The workspace | read and write |
| The workspace's `.git` | read-only |
| System programs, the harness, its settings | read-only |
| The home folder, SSH keys, other runs, the source clone, your notes | absent |
| The account list | root, nobody, and the agent's account as `agent`, home `/home/agent` |
| The machine's name and identity | generic: `visor`, and /etc's hostname, hosts and machine-id replaced |
| The harness and visor's own programs | at `/opt/visor`, not where they really are |
| `/tmp` | writable: a folder of the run's own, looked through for a file the agent named and did not show, then deleted |
| `/run/show` | writable, for `show`: the one way out for a file, checked again outside |
| `/run/reading` | read-only, for a note with `Browse:`: a copy of what it may read, never the folder itself |
| `/opt/tools/<name>` | read-only, for a note with `Tools:`: each tool's installed folder, its commands on the `PATH`, and its flatpak apps as commands that ask the app door ([Tools](tools.md#in-a-run)) |
| Network | none; for a note that says `Web: yes`, `LAN:` or `Loopback:`, the net door and nothing else |

`.git` is read-only because git runs hook scripts, and the runner uses git on
the workspace after the agent has finished. A hook written by the agent would
run outside the wall.

Nothing inside names the owner. The account's real name, username and home
path, the machine's name and the path of this repository on it are all
replaced, so that a model cannot tell whose machine it is on from where it is.
A project's own history keeps the authors it has. `test_wall.py` checks this
from inside a real wall.

**Wall 2, around a tool's flatpak app** (the app door, `doors/app-door.py`).
Tests are code the agent writes, and an app such as Godot runs them. As
shipped, the Godot flatpak grants itself the whole filesystem, the network,
and the right to run commands on the host. `flatpak run --sandbox` drops all
of that, and the door hands back the wall's folders alone.

**The doors.** A flatpak app cannot start inside wall 1, and the harness
needs to reach the model, so the wall has narrow openings: to the model, to
the tools' apps, and for a run given some network, to it:

- **The model door** passes `POST /v1/chat/completions` for the run's model and
  refuses everything else, and any request over 64 MB before reading it. The model server can also pull, push and delete
  models, and a pull is an outbound request to an address of the caller's
  choosing. The door records every call in `model-calls.jsonl`, outside the
  wall, so the count of calls and tokens does not rest on the agent's honesty.
- **The app door**, for a run given tools with flatpak apps, runs the app a
  tool's command asks for, one at a time, inside wall 2, with the wall's
  folders and nothing else, and sends back the output ([Tools](tools.md#the-walls)).
- **The net door** is opened only when the note says `Web: yes`, `LAN:` or
  `Loopback:`, and leads only to what it says (`doors/net-door.py`, reading
  `LAN:` and `Loopback:` as the dispatcher does, `network.py`). From inside it is
  an ordinary web proxy; the wall's network has nothing else on it, so whatever
  the agent runs, and whatever tools are added later, the door is the only way
  out. Where each request may go is decided before any connection, by what the
  destination is:
  - **The internet** (`Web: yes`) goes to one address, the VPN tunnel's proxy on
    this machine, handed the destination by name: an internet name is never
    looked up here, so not even that question leaves outside the tunnel, and with
    the tunnel down every such request fails at the door. A name the VPN's own
    resolver points at a private address, on the VPN provider's side, is reached.
    Only on a server with no VPN installed, whose owner ticked `Allow non-VPN web
    traffic` in `VISOR.md`, does the internet go directly, and then every name is
    looked up here and must have an internet address.
  - **The local network** (`LAN:`, all of it or a list of hosts) and **this
    machine** (`Loopback:`, any port or a list, reached as `host.internal`, since
    `127.0.0.1` inside the wall is the wall's own) are reached directly, never
    through the tunnel, which cannot reach them. A name is looked up here only
    if it looks local (no dot, or `.local`, `.lan`, `.home.arpa`, `.internal`,
    `.localdomain`) or the `LAN:` list names it, and the door connects to the
    very address it checked, so a name cannot be pointed elsewhere between the
    check and the connection. This machine's own network addresses count as this
    machine.
  - **Never**, whatever the note says: the model server's port (the model door is
    the only way to the model) and the tunnel's own proxy.

  It records every destination in `net-door.log`, and the report says where the
  run went: the web, the local network and this machine apart.

**The self-check.** Before every run, `inside/check-wall` is run inside the
wall. It confirms that the paths which must be hidden are hidden, that `.git`,
`/usr` and `/etc` cannot be written, that the network is closed, and that each
door passes what it should and refuses what it should not. For a run given
the web it makes one connection out through the net door, so a tunnel that is
up but carrying nothing is found before the agent starts. It asks the door for
each thing the run was not given (the internet, the local network, this
machine) and for the model server's port, and each must be refused; what the
run was given on the local network or this machine is not knocked on, which
would reach it before the agent has started. For a run given no network it
confirms there is no net door. If any check fails, the agent is not started.

**A tool's own walls** (`tool_wall.sh`). A tool's setup and self-test are code
from a repository, so each runs in a wall like the media tools': the tool's
folder, a scratch folder, and nothing of the account's, with no network unless
the tool's note gives its setup some, through the net door. The flatpak apps a
tool runs start outside, through the app door, in flatpak's own sandbox. See
[Tools](tools.md#the-walls).

**What the sandbox does not do:**

- It does not make the agent's code safe. That code runs on your machine when
  you run the project, so reviewing the diff remains the safeguard.
- It does not limit processor time or disk space.
- The agent can alter `harness-log/`, which the harness writes from inside the
  wall. Nothing in the report is taken from it.
- It rests on the kernel's namespaces, as flatpak does. A kernel flaw could
  breach it.
- The doors are visor's own programs and run outside the wall, with this
  account's whole network. That the net door leads only where a run was given
  is held by its code and its tests, not by the kernel.
- The tunnel hides this machine's address from the sites a run visits. It does
  not hide what the run asks for from the VPN provider. With no VPN, and the
  owner's leave in `VISOR.md`, nothing hides it.
- What a run given `LAN:` or `Loopback:` reaches is the owner's own: a device or
  a service that does what it is asked, with no password, does it for the agent
  too. A list of hosts or ports keeps it to those.
