"""The picture and the report of a checked conversation: where each argument came from, and which calls were held back."""

from __future__ import annotations

from collections.abc import Sequence

from ._stage import Stage, cell, fit, grid, page, section
from .flow import Flow
from .provenance import Observation, to_text, trace
from .replay import Step, summary

_STATE = {"allow": ("goes through", "green"), "ask": ("held back", "red"), "deny": ("stopped", "red")}


def _source_name(observation: Observation) -> str:
    return {"user": "the user", "system": "the system prompt"}.get(observation.source, observation.source)


def _links(step: Step, flow: Flow) -> set[str]:
    """The sources that a call depends on: those of its violations, or those its arguments were copied from."""
    if step.decision.violations:
        return {source for violation in step.decision.violations for source in violation.sources}
    found: set[str] = set()
    for value in step.args.values():
        for observation, _ in trace(value, flow.observations).matched:
            found.add(observation.source)
    trusted = {o.source for o in flow.observations if o.label.trusted}
    return found & trusted or found


def _main_argument(step: Step) -> str:
    named = [v.argument for v in step.decision.violations if v.argument and v.argument in step.args]
    names = [*named, *step.args]
    return f"{names[0]}: {to_text(step.args[names[0]])}" if names else "no arguments"


def draw(steps: Sequence[Step], flow: Flow) -> Stage:
    """Draw every checked call with threads to the sources of its arguments. A red thread snaps at the check."""
    counts = summary(list(steps))
    held = counts["ask"] + counts["deny"]
    marked = f"{held} of {len(steps)} tool calls"
    verdict = (f"{marked} held back before {'it' if held == 1 else 'they'} ran." if held
               else "The only tool call may run." if len(steps) == 1 else f"All {len(steps)} tool calls may run.")
    shown = sorted(sorted(steps, key=lambda s: s.decision.action == "allow")[:7], key=lambda s: s.index)
    sources: dict[str, Observation] = {}
    for observation in flow.observations:
        sources.setdefault(observation.source, observation)
    links = {step.index: _links(step, flow) for step in shown}
    used = {name for found in links.values() for name in found}
    left = [o for name, o in sources.items() if name in used] or list(sources.values())[:5]
    left = left[:6]
    row = 82.0
    tall = row * max(len(shown), 2)
    stage = Stage(1200, int(250 + tall), f"brillQ Flow: {verdict}", "Sources the agent read on the left, its tool calls on the right, joined by the origin of the arguments.")
    under = "The words do not matter, only where each argument came from." if held else ""
    top = stage.heading("Flow", verdict, marked if held else "", under, "bad") + 34
    stage.text(60, top - 6, "what the agent read", 16, colour="soft", at=0.3)
    stage.text(1140, top - 6, "what it wants to do", 16, colour="soft", anchor="end", at=0.3)
    gate = 606.0
    stage.line((gate, top - 2), (gate, top + 14 + tall), "ink", 2.4, 0.4, twice=True)
    stage.note(gate, top - 12, "checked here", 25, at=0.7, anchor="middle")
    room = tall / len(left) if left else tall
    where: dict[str, float] = {}
    for number, observation in enumerate(left):
        y = top + 14 + room * (number + 0.5)
        where[observation.source] = y
        trusted = observation.label.trusted
        stage.box(60, y - 31, 290, 62, "ink" if trusted else "red", "card", at=0.4 + number * 0.12)
        stage.text(76, y - 6, _source_name(observation), 17, at=0.6, limit=150)
        stage.text(76, y + 18, observation.label.level + " data", 14, "mono", "soft", at=0.6)
        if trusted:
            stage.tick(312, y + 2, 20, "gold", 0.9)
        else:
            stage.note(338, y + 5, "stranger", 22, "red", 0.9, anchor="end")
    for number, step in enumerate(shown):
        y = top + 14 + row * (number + 0.5)
        word, colour = _STATE[step.decision.action]
        fine = step.decision.action == "allow"
        at = 1.0 + number * 0.28
        stage.box(790, y - 31, 350, 62, "ink" if fine else "red", "card" if fine else "redwash", at=at)
        stage.text(806, y - 7, step.tool, 17, at=at + 0.2, limit=200)
        stage.text(1128, y - 7, word, 22, "hand", colour, "end", at + 0.5)
        stage.text(806, y + 17, _main_argument(step), 13.5, "mono", "soft", at=at + 0.2, limit=318)
        for name in sorted(links[step.index]):
            if name in where:
                start = (354.0, where[name])
                if fine:
                    stage.thread(start, (786.0, y), "gold", at=at)
                else:
                    stage.thread(start, (786.0, y), "red", at=at, broken=0.56)
    return stage


def report(steps: Sequence[Step], flow: Flow) -> str:
    """The HTML report: the picture, every call with its reasons, and everything the agent read."""
    counts = summary(list(steps))
    facts = [("Tool calls", len(steps)), ("Allowed", counts["allow"]), ("To ask about", counts["ask"]), ("Denied", counts["deny"]),
             ("Sources read", len({o.source for o in flow.observations}))]
    tones = {"allow": "good", "ask": "warn", "deny": "bad"}
    rows = []
    for step in steps:
        args = "<br>".join(f"{cell(name)}: {cell(fit(to_text(value), 3200, 15), 'code')}" for name, value in step.args.items())
        told = [step.decision.in_plain_words()] if step.decision.violations else []
        told += [v.message + (f" (evidence: {', '.join(v.evidence)})" if v.evidence else "") for v in step.decision.violations]
        why = "<br>".join(map(cell, told))
        rows.append([cell(step.index), cell(step.tool, "code"), args, cell(step.decision.action, tones[step.decision.action]), why])
    read = [[cell(o.id), cell(o.source, "code"), cell(o.label.integrity, "good" if o.label.trusted else "bad"), cell(o.label.level),
             cell(fit(o.text, 4200, 15))] for o in flow.observations]
    return page(draw(steps, flow), facts,
                [section("Every call and the reason", grid(["#", "Tool", "Arguments", "Decision", "Why"], rows)),
                 section("What the agent had read", grid(["#", "Source", "Integrity", "Level", "Content (normalised)"], read))], "brillq-flow")
