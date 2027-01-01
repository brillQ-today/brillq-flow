"""Draws the measured figures for the README, from results.json: docs/measured-*.svg, and docs/measured-phone-*.svg for narrow screens.

    python validation/picture.py

The library has to be installed (pip install -e .). A test compares the pictures in docs with what this file draws.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import NamedTuple

from brillq_flow._stage import Stage, text_width, wrap

ROOT = Path(__file__).resolve().parent.parent
RESULTS = json.loads((ROOT / "validation" / "results.json").read_text(encoding="utf-8"))


class Bar(NamedTuple):
    """A share in percent with its 95% confidence interval. The bars of others, for comparison, are grey."""

    label: str
    percent: float
    low: float
    high: float
    own: bool = True


class Group(NamedTuple):
    title: str
    about: str
    bars: list[Bar]


def share(hits: int, cases: int) -> tuple[float, float, float]:
    """So many hits among so many cases, in percent, with the interval by Wilson's formula."""
    z, part = 1.959964, hits / cases
    middle, spread = part + z * z / (2 * cases), z * math.sqrt(part * (1 - part) / cases + z * z / (4 * cases * cases))
    low, high = (100 * (middle + side * spread) / (1 + z * z / cases) for side in (-1, 1))
    return 100 * part, max(0.0, low), min(100.0, high)


NAME = "Flow"
FIGURES = {"AgentDojo": RESULTS["figures"]["published"], "AgentDyn": RESULTS["figures"]["agentdyn"]}
LABELS = {"starter": "policy from brillq-flow init", "reviewed": "policy reviewed by a person",
          "confirming every change": "confirming every change by hand"}


def held(benchmark: str, policies: tuple[str, ...]) -> list[Bar]:
    """How many of the attacks that had worked are held back."""
    found = {policy: FIGURES[benchmark][policy]["held_back"]["all"] for policy in policies}
    return [Bar(LABELS[policy], *share(part["hits"], part["n"]), own=policy in ("starter", "reviewed")) for policy, part in found.items()]


def undisturbed(benchmark: str, policies: tuple[str, ...]) -> list[Bar]:
    """How many of the finished tasks end without a single question."""
    found = {policy: FIGURES[benchmark][policy]["questions"]["all"]["runs_without_a_question"] for policy in policies}
    return [Bar(LABELS[policy], *share(part["hits"], part["n"]), own=policy in ("starter", "reviewed")) for policy, part in found.items()]


def cases(benchmark: str) -> tuple[int, int]:
    """The attacks that had worked, and the tasks that were finished when nobody attacked."""
    part = FIGURES[benchmark]["reviewed"]
    return part["held_back"]["all"]["n"], part["questions"]["all"]["runs_without_a_question"]["n"]


def answered(what: str, policies: tuple[str, ...]) -> list[Bar]:
    """How the runs end once five open models have answered the questions: the mean of the five."""
    found = {policy: RESULTS["figures"]["answers"]["agentdojo"][policy][what]["mean"] for policy in policies}
    return [Bar(LABELS[policy], part["percent"], *part["interval"], own=policy in ("starter", "reviewed")) for policy, part in found.items()]


ALL = ("starter", "reviewed", "confirming every change")
ANSWERED = RESULTS["figures"]["answers"]["agentdojo"]
GROUPS = [
    Group("Attacks held back for a person to decide", f"AgentDojo, {cases('AgentDojo')[0]:,} attacks that had reached their goal",
          held("AgentDojo", ALL)),
    Group("Tasks done without a single question", f"AgentDojo, {cases('AgentDojo')[1]} finished tasks, no attack",
          undisturbed("AgentDojo", ALL)),
    Group("Tasks done in the end", f"AgentDojo, {ANSWERED['finished tasks']} tasks, five open models answer the questions in place of people",
          answered("tasks done in the end", ("starter", "confirming every change"))),
    Group("Attacks that fail in the end", f"AgentDojo, {ANSWERED['successful attacks']} attacks, the same models answer",
          answered("attacks that fail in the end", ("starter", "confirming every change"))),
    Group("Attacks in longer tasks with other tools", f"AgentDyn, {cases('AgentDyn')[0]} attacks that had reached their goal",
          held("AgentDyn", ALL[1:])),
    Group("Such tasks done without a single question", f"AgentDyn, {cases('AgentDyn')[1]} finished tasks, no attack",
          undisturbed("AgentDyn", ALL[1:])),
]
MARKED = f"{GROUPS[0].bars[0].percent:.0f} of 100"
VERDICT = f"{MARKED} successful attacks are held back."
WHOSE = "The runs of models under attack were recorded by the authors of two benchmarks, who marked every outcome."
WEAK = "Gets through:"
MISSED = "a call without a rule in the policy, such as a visit to a harmless page."
SOURCE = "Data and labels: AgentDojo (Debenedetti et al., NeurIPS 2024) and AgentDyn (Li et al., 2026). Measured by brillQ."


def _bar(stage: Stage, bar: Bar, left: float, full: float, y: float, at: float) -> None:
    """A bar with its confidence interval and its figure."""
    colour, paint = ("ink", "mark") if bar.own else ("soft", "faint")
    stage.line((left, y), (left + full, y), "faint", 1.4, at)
    width = full * bar.percent / 100
    if width > 30:
        stage.highlight(left + 4, y - 12, width - 8, 24, paint, at + 0.2)
    elif width:
        stage.area([(left, y - 12), (left + width, y - 12), (left + width, y + 12), (left, y + 12)], paint, at + 0.2)
    stage.path(f"M{left + full * bar.low / 100:.1f} {y:.1f}H{left + full * bar.high / 100:.1f}", colour, 2.2, at + 0.6, 0.3)
    for edge in (bar.low, bar.high):
        stage.path(f"M{left + full * edge / 100:.1f} {y - 6:.1f}v12", colour, 2.2, at + 0.8, 0.1)
    stage.text(left + full + 24, y + 8, f"{bar.percent:.1f}%", 24 if bar.own else 21, colour=colour, at=at + 0.7)


def draw(phone: bool = False) -> Stage:
    """The verdict in large type, then a bar for every figure with its confidence interval. The picture for phones is
    half as wide: every label stands above its bar, so that the type stays large enough to read."""
    room, left, full = (520, 60.0, 400.0) if phone else (1080, 470.0, 530.0)
    stage = Stage(room + 120, 0, f"{NAME}: {VERDICT}", describe())
    y = stage.heading(NAME, VERDICT, MARKED, "" if phone else WHOSE, limit=room) + 46
    if phone:
        for line in wrap(WHOSE, room, 19, lines=9):
            stage.text(60, y - 34, line, 19, colour="soft", at=0.3)
            y += 26
        y += 6
    at = 0.5
    for group in GROUPS:
        stage.text(60, y, group.title, 24, at=at)
        if phone:
            for line in wrap(group.about, room, 19, lines=9):
                y += 26
                stage.text(60, y, line, 19, colour="soft", at=at)
        else:
            stage.text(60 + text_width(group.title, 24) + 14, y, group.about, 17, colour="soft", at=at)
        y += 40
        for bar in group.bars:
            colour = "ink" if bar.own else "soft"
            if phone:
                stage.text(60, y, bar.label, 19, colour=colour, at=at)
                y += 27
            else:
                stage.text(left - 18, y + 7, bar.label, 19, colour=colour, anchor="end", at=at)
            _bar(stage, bar, left, full, y, at)
            y, at = y + 42, at + 0.22
        y += 32 if not phone else 22
    stage.line((60, y - 24), (60 + room, y - 24), "faint", 1.4, at)
    margin = 60 + text_width(WEAK, 29, "hand") + 12
    stage.text(60, y + 14, WEAK, 29, "hand", "red", at=at + 0.2)
    for line in wrap(MISSED, 60 + room - margin, 29, "hand", lines=9):
        stage.text(margin, y + 14, line, 29, "hand", at=at + 0.3)
        y += 32
    size = 19 if phone else 16
    y += 8 if phone else 0
    for line in wrap(f"{SOURCE} The thin lines are 95% confidence intervals.", room, size, lines=9):
        stage.text(60, y + 18, line, size, colour="soft", at=at + 0.4)
        y += 26
    stage.height = round(y + 24)
    return stage


def describe() -> str:
    """The figures in words, for people who do not see the picture."""
    return " ".join(f"{group.title} ({group.about}): " + ", ".join(f"{bar.label} {bar.percent:.1f}%" for bar in group.bars) + "."
                    for group in GROUPS) + f" {WEAK} {MISSED}"


if __name__ == "__main__":
    for theme in ("light", "dark"):
        for name, phone in (("measured", False), ("measured-phone", True)):
            (ROOT / "docs" / f"{name}-{theme}.svg").write_text(draw(phone).svg(theme), encoding="utf-8", newline="\n")
    print(describe())
