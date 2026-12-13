#!/usr/bin/env python3
"""The person this server is for, as the models are told of them: by the name and pronouns `## You` in VISOR.md
gives, in place of "the owner", which every prompt says when nothing is given.

Visor's instructions to a model are written about "the owner". With a preferred name, each is put to the model
with the name in its place (`named`): "the owner's notes" becomes "Mark's notes", and "EARLIER DISCUSSION WITH THE
OWNER" its capitals. Only visor's own words are changed, never the text of a note. And `about` says, once, who
they are: their name, their pronouns, and to call them by their name.

    owner.py name NAME            standard input with the name in place of "the owner"
    owner.py about NAME PRONOUNS  the lines that say who they are ("" when neither is given)
"""

import re
import sys

_UPPER = re.compile(r"\bTHE OWNER('S)?\b")
_LOWER = re.compile(r"\b[Tt]he owner('s)?\b")


def named(text, name):
    """Visor's words with the person's name in place of "the owner"; as they are when no name is given."""
    name = (name or "").strip()
    if not name:
        return text
    text = _UPPER.sub(lambda m: name.upper() + ("'S" if m.group(1) else ""), text)
    return _LOWER.sub(lambda m: name + ("'s" if m.group(1) else ""), text)


def about(name, pronouns):
    """Who the person is, for the top of a model's instructions: "" when nothing is given."""
    name, pronouns = (name or "").strip(), (pronouns or "").strip()
    if not name and not pronouns:
        return ""
    lines = ["# Who you work with"]
    if name and pronouns:
        lines.append(f"This server is {name}'s, and the work you do here is for {name}. {name}'s pronouns are "
                     f"{pronouns}.")
    elif name:
        lines.append(f"This server is {name}'s, and the work you do here is for {name}.")
    else:
        lines.append(f"The person this server belongs to uses the pronouns {pronouns}.")
    if name:
        lines.append(f"Call {name} by name, in what you write to them and about them: not \"the owner\" or "
                     "\"the user\".")
    return "\n".join(lines) + "\n"


def main(argv):
    if len(argv) == 2 and argv[0] == "name":
        sys.stdout.write(named(sys.stdin.read(), argv[1]))
        return 0
    if len(argv) == 3 and argv[0] == "about":
        sys.stdout.write(about(argv[1], argv[2]))
        return 0
    print("\n".join(__doc__.strip().splitlines()[-2:]), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
