#!/usr/bin/env python3
"""Asking a model that can see pictures: visor's own questions, through Ollama.

These are not runs: no agent, no tools, nothing the model says is acted on but its
answer to a narrow question. What it is shown is the owner's own pictures and words. It
checks a picture against a list of things it should show, captions a picture for
training, and turns a long description
into such a list. A vision model is a note in the models folder, `Kind: vision`.
"""

import base64
import re

import game
import models

SEED = 1  # so that the same question of the same picture gets the same answer, also from a model that thinks


class VisionError(Exception):
    """The vision model could not be asked, or gave no answer that could be read."""


def ask(address, model, prompt, pictures=(), stop=None):
    """One question, with pictures, and the model's answer as text. model: its note's settings; it thinks first at the
    level ticked there. At temperature 0 when it does not think; a model that thinks does so at its own, as one may go round
    in circles at 0. stop: the job's Stop, which ends it: game.Stopped is raised then (game.stream)."""
    images = []
    for path in pictures:
        with open(path, "rb") as f:
            images.append(base64.b64encode(f.read()).decode())
    think = models.think(model)
    body = {"model": model["ollama"], "stream": False, **({} if think is None else {"think": think}),
            "options": {"seed": SEED} if think else {"seed": SEED, "temperature": 0},
            "messages": [{"role": "user", "content": prompt, **({"images": images} if images else {})}]}
    try:
        (reply,) = game.stream(address, body, stop)
    except game.GameError as error:
        raise VisionError(str(error))
    answer = ((reply.get("message") or {}).get("content") or "").strip()
    if not answer and reply.get("done_reason") == "length":
        raise VisionError(game.filled(model["ollama"]))
    return answer


def checklist(address, model, description, stop=None):
    """A description of a picture as a list of separate things a picture shows or does not."""
    answer = ask(address, model,
                 "Break this description of a picture into a list of short, separate statements, each one a "
                 "single thing someone could check just by looking at the picture: who is there, what they "
                 "look like and wear, where they are, what is around them. One statement per line, each line "
                 "starting with '- '. Nothing that cannot be seen. Nothing else in your answer.\n\n"
                 f"The description:\n{description.strip()}", stop=stop)
    items = [re.sub(r"^\s*[-*\d.)]+\s*", "", line).strip() for line in answer.splitlines()
             if re.match(r"^\s*([-*]|\d+[.)])\s+\S", line)]
    if not items:
        raise VisionError("the vision model gave no list of things to check.")
    return items[:30]


def check(address, model, picture, items, stop=None):
    """Which of the items a picture shows: a list of booleans, one per item."""
    numbered = "\n".join(f"{i}. {item}" for i, item in enumerate(items, start=1))
    answer = ask(address, model,
                 "Look at the picture. For each numbered statement below, say whether the picture shows it. "
                 "Answer with one line per statement, as `1: yes` or `1: no`, and nothing else.\n\n" + numbered,
                 [picture], stop=stop)
    said = {int(n): word.lower() == "yes" for n, word in re.findall(r"(\d+)\s*[:.)-]\s*(yes|no)\b", answer, re.I)}
    return [said.get(i, False) for i in range(1, len(items) + 1)]


def caption(address, model, picture, trigger, stop=None):
    """A training caption for a picture of a character: their trigger word, then what is seen."""
    answer = ask(address, model,
                 "Describe this picture in one sentence for training an image model: the person's pose, "
                 "expression, clothes, the setting and the light. Do not describe their face or name them. "
                 "Answer with the sentence alone.", [picture], stop=stop)
    return f"{trigger}, {answer.strip().rstrip('.')}"
