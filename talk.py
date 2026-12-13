#!/usr/bin/env python3
"""Talking with an agent while it works, in the note it is working on.

While a Plan, Analysis, Build or Write round runs, its note in working/ ends with a place
for the owner to write to the agent:

    ---

    ## To the agent

    (the owner writes here)

    - [ ] Send

Ticking Send sends it: visor gives it to the model door, which puts it in the agent's next
request (doors/model-door.py), marks it `*(sent 14:03)*` and opens a fresh `## To the agent`
under it. When the agent has it, the mark says so: `*(sent 14:03 · read by the agent at
14:05)*`. What the agent says with `tell` comes in above the open one, as `## From the
agent, 14:07`. When the run ends, an empty open one is taken away; one with words in it
stays, unsent, as part of the owner's reply.

This module is the note's side, with no side effects; dispatch.py watches and sends. It is also how visor reads
what an agent leaves in a folder of the run's own, with `tell` or `finish` (handed):

    talk.py finished FINAL MESSAGE   what `finish` left in MESSAGE, put in FINAL after what the agent last said
"""

import os
import re
import stat
import sys

# The longest message each way out takes, in characters, as inside/tell and inside/finish say.
TELL_LIMIT, FINISH_LIMIT = 20_000, 100_000

SEPARATOR = "\n---\n\n"
TO = "## To the agent"
FROM = "## From the agent"
BOX = re.compile(r"^[ \t]*[-*+][ \t]+\[([ xX])\][ \t]+Send[ \t]*$", re.MULTILINE)
MARK = re.compile(r"^\*\(sent (\d\d:\d\d)\)\* %%message (\d+)%%[ \t]*$", re.MULTILINE)


def handed(path, limit):
    """What an agent left in a file, up to `limit` characters. The agent can put anything there, at any moment, and
    visor reads it outside the wall: a link would be followed to whatever visor's account can read, and a pipe would
    never end. So what was opened is what is looked at, and anything but a plain file is refused. Raises OSError."""
    opened = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not stat.S_ISREG(os.fstat(opened).st_mode):
            raise OSError("it is not a plain file")
        with open(opened, "rb", closefd=False) as f:
            # Four bytes a character, at the most.
            return f.read(limit * 4).decode("utf-8", errors="replace")[:limit]
    finally:
        os.close(opened)


def finished(said, message):
    """An agent's final message: what it last said in its reply, then what it gave `finish`, once if the two are the
    same."""
    said, message = said.strip(), message.strip()
    return message if not said or said in message else said if message in said else said + "\n\n" + message


def blank():
    return SEPARATOR + TO + "\n\n\n- [ ] Send\n"


def _open(text):
    """The open `## To the agent`: (where its separator starts, where its box line starts, the box
    match), or None. Open means its section still has a Send box."""
    at = text.rfind(SEPARATOR + TO)
    if at < 0:
        return None
    start = at + len(SEPARATOR)
    end = text.find(SEPARATOR, start)
    end = len(text) if end < 0 else end
    box = BOX.search(text, start, end)
    return (at, box) if box else None


def opened(text):
    """The note with a place to write to the agent at its end, unless it has one open."""
    return text if _open(text) else text.rstrip() + "\n" + blank()


def ready(text):
    """What the owner has written in the open place, if they have ticked Send; else None."""
    found = _open(text)
    if not found or found[1].group(1) == " ":
        return None
    at, box = found
    words = text[at + len(SEPARATOR) + len(TO):box.start()].strip()
    return words


def unticked(text):
    """The note with the open Send box unticked: ticked with nothing written, there is nothing to send."""
    found = _open(text)
    if not found:
        return text
    box = found[1]
    return text[:box.start()] + "- [ ] Send" + text[box.end():]


def sent(text, number, stamp):
    """The note with the open message marked sent, and a fresh place to write under it."""
    found = _open(text)
    if not found:
        return text
    box = found[1]
    text = text[:box.start()] + f"*(sent {stamp})* %%message {number}%%" + text[box.end():]
    return text.rstrip() + "\n" + blank()


def read(text, number, stamp):
    """The note with a sent message marked as read by the agent."""
    return re.sub(rf"^\*\(sent (\d\d:\d\d)\)\* %%message {number}%%[ \t]*$",
                  lambda m: f"*(sent {m.group(1)} · read by the agent at {stamp})* %%message {number}%%",
                  text, count=1, flags=re.MULTILINE)


def told(text, message, stamp):
    """The note with what the agent told the owner, above the open place to write, or at the end."""
    section = SEPARATOR + f"{FROM}, {stamp}\n\n{message.strip()}\n"
    found = _open(text)
    if not found:
        return text.rstrip() + "\n" + section
    at = found[0]
    return text[:at].rstrip() + "\n" + section + text[at:]


def closed(text):
    """The note as the run ends: the open place taken away if nothing is written in it, or its words
    kept, unsent; and any message the agent never read marked so."""
    text = MARK.sub(lambda m: f"*(sent {m.group(1)} · the run ended before the agent read it)* "
                              f"%%message {m.group(2)}%%", text)
    found = _open(text)
    if not found:
        return text
    at, box = found
    words = text[at + len(SEPARATOR) + len(TO):box.start()].strip()
    if not words:
        return text[:at].rstrip() + "\n" + text[box.end():].lstrip("\n")
    return (text[:box.start()] + "*(not sent: the run ended first. It is part of your reply when you move this "
            "note back.)*" + text[box.end():])


def main(argv):
    if len(argv) != 3 or argv[0] != "finished":
        print("\n".join(__doc__.strip().splitlines()[-1:]), file=sys.stderr)
        return 2
    try:
        message = handed(argv[2], FINISH_LIMIT)
    except OSError as error:
        print(f"what it gave `finish` was not read: {error}", file=sys.stderr)
        return 1
    with open(argv[1], encoding="utf-8", errors="replace") as f:
        said = f.read()
    with open(argv[1], "w", encoding="utf-8") as f:
        f.write(finished(said, message) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
