"""The flow tracker: record what the agent reads, check every tool call against the policy, keep
untrusted content out of the model's context when asked to, and log every decision."""

from __future__ import annotations

import functools
import inspect
import itertools
import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .labels import Label, level_index, parse_label
from .policy import Policy, level_ok
from .provenance import (
    Observation,
    Provenance,
    carries_secrets,
    describe,
    normalize,
    recipients,
    shingles,
    to_text,
    tokens,
    trace,
)

HANDLE = re.compile(r"\[\[ref:(\d+)\]\]")


@dataclass
class Violation:
    rule: str  # control, argument, confidentiality, unknown-tool
    message: str
    action: str  # ask or deny
    argument: str | None = None
    sources: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"rule": self.rule, "message": self.message, "action": self.action, "argument": self.argument,
                "sources": self.sources, "evidence": self.evidence}


@dataclass
class Decision:
    id: int
    tool: str
    action: str  # allow, ask or deny
    violations: list[Violation]
    control: Label
    labels: dict[str, Label]
    approved_by: str | None = None

    @property
    def allowed(self) -> bool:
        return self.action == "allow" or (self.action == "ask" and self.approved_by is not None)

    def explain(self) -> str:
        if not self.violations:
            return f"{self.tool}: allowed"
        lines = [f"{self.tool}: {self.action}"]
        lines += [f"- {v.message}" for v in self.violations]
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "tool": self.tool, "action": self.action, "approved_by": self.approved_by,
                "control": self.control.to_dict(), "arguments": {k: v.to_dict() for k, v in self.labels.items()},
                "violations": [v.to_dict() for v in self.violations]}


class FlowViolation(Exception):
    def __init__(self, decision: Decision) -> None:
        super().__init__(decision.explain())
        self.decision = decision


class ApprovalRequired(FlowViolation):
    """The call needs a person's approval; ``decision`` says why."""


@dataclass
class Stored:
    ref: str
    source: str
    content: Any
    label: Label


class _Declassified(dict):
    """Pieces a person allowed to travel further. A whole value counts as declassified when it lies
    inside a declassified text."""

    def __init__(self) -> None:
        super().__init__()
        self.texts: list[tuple[str, str]] = []

    def get(self, piece: str, default: Any = None) -> Any:
        value = super().get(piece)
        if value is None and piece.startswith("whole:"):
            levels = [level for text, level in self.texts if piece[6:] in text]
            if levels:
                return min(levels, key=level_index)
        return default if value is None else value


def _sources(names: set[str] | list[str]) -> str:
    names = sorted(names)
    return ", ".join(names) if names else "an unknown source"


class Flow:
    """Tracks one agent session.

    Everything the model reads goes through ``observe`` (or ``user``, ``system``, ``tool_result``).
    Before a tool runs, ``check`` decides allow, ask or deny. Untrusted content can instead be kept
    out of the model's context with ``store``: the model then sees a handle such as ``[[ref:1]]``,
    which ``check`` and ``call`` resolve with the stored label."""

    def __init__(self, policy: Policy | dict[str, Any] | str | Path | None = None, *,
                 approver: Callable[[Decision], bool] | None = None, log_values: bool = False) -> None:
        self.policy = Policy.coerce(policy)
        self.approver = approver
        self.log_values = log_values
        self.observations: list[Observation] = []
        self.vault: dict[str, Stored] = {}
        self.log: list[dict[str, Any]] = []
        self._context = Label(True, "public")
        self._declassified = _Declassified()
        self._ids = itertools.count(1)
        self._refs = itertools.count(1)

    # What the model reads --------------------------------------------------------------------

    @property
    def context(self) -> Label:
        """The label of everything in the model's context: untrusted once it has read untrusted data."""
        return self._context

    def observe(self, source: str, content: Any, label: Label | dict[str, Any] | str | None = None, *,
                in_context: bool = True) -> Observation:
        if label is None:
            label = self.policy.source_label(source) if source in self.policy.sources else self.policy.output_label(source)
        else:
            label = parse_label(label, source)
        if not label.trusted and not label.sources:
            label = Label(False, label.level, frozenset([source]))
        observation = Observation.make(len(self.observations) + 1, source, label, content, in_context)
        self.observations.append(observation)
        if in_context:
            self._context = self._context.join(label)
        return observation

    def user(self, text: Any) -> Observation:
        return self.observe("user", text, self.policy.source_label("user"))

    def system(self, text: Any) -> Observation:
        return self.observe("system", text, self.policy.source_label("system"))

    def tool_result(self, tool: str, content: Any, *, label: Label | dict[str, Any] | str | None = None) -> Observation:
        return self.observe(tool, content, label if label is not None else self.policy.output_label(tool))

    def clear_context(self) -> None:
        """Start a fresh model context (a new sub-agent, a cleared conversation). Observations stay for provenance."""
        self._context = Label(True, "public")
        self._event("clear-context")

    # Keeping untrusted content out of the context ----------------------------------------------

    def store(self, source: str, content: Any, *, label: Label | dict[str, Any] | str | None = None) -> str:
        """Keep content out of the model's context and return a handle the model can pass to tools."""
        label = self.policy.output_label(source) if label is None else parse_label(label, source)
        ref = f"[[ref:{next(self._refs)}]]"
        self.vault[ref] = Stored(ref, source, content, label)
        self.observations.append(Observation.make(len(self.observations) + 1, source, label, content, False))
        return ref

    def reveal(self, ref: str) -> Any:
        """Show stored content to the model: the context takes on its label."""
        stored = self.vault[ref]
        self._context = self._context.join(stored.label)
        self._event("reveal", ref=ref, label=stored.label.to_dict())
        return stored.content

    def quarantine(self, fn: Callable[..., Any], *inputs: Any, source: str = "quarantine") -> str:
        """Run ``fn`` (for example a model with no tools) on stored content and store its result
        under the joined label of its inputs, without the result entering the context."""
        values, labels = [], []
        for item in inputs:
            value, found = self._resolve(item)
            values.append(value)
            labels += found
        label = labels[0].join(*labels[1:]) if labels else Label(True, "public")
        result = fn(*values)
        return self.store(source, result, label=Label(label.trusted, label.level, label.sources | {source}
                                                       if not label.trusted else frozenset()))

    def _resolve(self, value: Any) -> tuple[Any, list[Label]]:
        if isinstance(value, str):
            refs = [f"[[ref:{n}]]" for n in HANDLE.findall(value)]
            if not refs:
                return value, []
            missing = [r for r in refs if r not in self.vault]
            if missing:
                raise KeyError(f"unknown handle {missing[0]}")
            labels = [self.vault[r].label for r in refs]
            if value.strip() == refs[0] and len(refs) == 1:
                return self.vault[refs[0]].content, labels
            return HANDLE.sub(lambda m: to_text(self.vault[m.group(0)].content), value), labels
        if isinstance(value, dict):
            out, labels = {}, []
            for key, item in value.items():
                out[key], found = self._resolve(item)
                labels += found
            return out, labels
        if isinstance(value, list):
            items, labels = [], []
            for item in value:
                resolved, found = self._resolve(item)
                items.append(resolved)
                labels += found
            return items, labels
        return value, []

    def resolve(self, args: dict[str, Any]) -> dict[str, Any]:
        """Arguments with every handle replaced by its stored content."""
        return {k: self._resolve(v)[0] for k, v in (args or {}).items()}

    # Endorsement and declassification -----------------------------------------------------------

    def endorse(self, value: Any, *, by: str = "user", note: str = "") -> None:
        """Record that a person vouched for a value (a recipient, an account number), so it counts as trusted."""
        self.observations.append(Observation.make(len(self.observations) + 1, f"endorsed by {by}",
                                                  Label(True, "public"), value, False))
        self._event("endorse", by=by, note=note, value=to_text(value)[:200] if self.log_values else None)

    def declassify(self, value: Any, level: str = "public", *, by: str = "user", note: str = "") -> None:
        """Record that a person allowed this content to travel at ``level``."""
        level_index(level)
        raw = to_text(value)
        for piece in tokens(raw):
            self._declassified[piece] = level
        for h in shingles(raw):
            self._declassified[f"phrase:{h}"] = level
        self._declassified.texts.append((normalize(raw), level))
        self._event("declassify", by=by, level=level, note=note, value=raw[:200] if self.log_values else None)

    # Decisions ----------------------------------------------------------------------------------

    def _label_of(self, value: Any) -> tuple[Label, Provenance | None]:
        resolved_labels = self._resolve(value)[1]
        literal = value
        if resolved_labels:
            literal = HANDLE.sub(" ", to_text(value))
            if not literal.strip():
                return resolved_labels[0].join(*resolved_labels[1:]), None
        provenance = trace(literal, self.observations)
        label = provenance.label(self._context, self._declassified)
        if resolved_labels:
            label = label.join(*resolved_labels)
        return label, provenance

    def check(self, tool: str, args: dict[str, Any] | None = None) -> Decision:
        """Decide whether the model may call ``tool`` with ``args`` now."""
        args = dict(args or {})
        rule = self.policy.rule(tool)
        violations: list[Violation] = []
        labels: dict[str, Label] = {}
        provenance: dict[str, Provenance | None] = {}
        for name, value in args.items():
            labels[name], provenance[name] = self._label_of(value)
        if rule is None:
            if self.policy.unknown_tools != "allow":
                violations.append(Violation("unknown-tool", f"{tool} has no rule in the policy",
                                            self.policy.unknown_tools))
            return self._decide(tool, args, violations, labels)
        on = rule.on_violation
        if rule.control == "trusted" and not self._context.trusted:
            violations.append(Violation(
                "control", f"the decision to call {tool} came after the agent read untrusted data from "
                f"{_sources(self._context.sources)}", on, sources=sorted(self._context.sources)))
        for name, need in rule.args.items():
            if need != "trusted" or name not in labels or labels[name].trusted:
                continue
            prov = provenance.get(name)
            evidence = [describe(p) for p in sorted(prov.untrusted)][:5] if prov else []
            if prov and not prov.untrusted and prov.generated:
                reason = (f"{name} is not found in anything trusted and was written after the agent read untrusted "
                          f"data from {_sources(labels[name].sources)}")
            else:
                reason = f"{name} comes from untrusted data ({_sources(labels[name].sources)})"
            violations.append(Violation("argument", reason, on, name, sorted(labels[name].sources), evidence))
        if rule.sink is not None:
            sink = rule.sink
            found = recipients(self.resolve({"r": args.get(sink.recipients)})["r"]) if sink.recipients else []
            maximum = self.policy.max_level(sink, found)
            for name in sink.data_args(args):
                label = labels[name]
                if sink.data_mode == "context":
                    label = label.join(Label(True, self._context.level))
                if level_ok(label.level, maximum):
                    continue
                prov = provenance.get(name)
                origins = sorted({o.source for o, p in (prov.matched if prov else [])
                                  if level_index(o.label.level) > level_index(maximum) and carries_secrets(p)
                                  and self._declassified.get(p) is None})
                if not origins and sink.data_mode == "context":
                    origins = ["the context"]
                where = ", ".join(found) if found else f"a {sink.audience} destination"
                evidence = sorted({describe(p) for o, p in (prov.matched if prov else [])
                                   if level_index(o.label.level) > level_index(maximum) and carries_secrets(p)})[:5]
                violations.append(Violation(
                    "confidentiality", f"{name} carries {label.level} data from {_sources(origins)} to {where}, "
                    f"which may receive {maximum} data at most", on, name, origins, evidence))
        return self._decide(tool, args, violations, labels)

    def _decide(self, tool: str, args: dict[str, Any], violations: list[Violation],
                labels: dict[str, Label]) -> Decision:
        if any(v.action == "deny" for v in violations):
            action = "deny"
        elif violations:
            action = "ask"
        else:
            action = "allow"
        decision = Decision(next(self._ids), tool, action, violations, self._context, labels)
        entry = {"event": "decision", **decision.to_dict()}
        if self.log_values:
            entry["args"] = json.loads(json.dumps(args, default=str))
        self._log(entry)
        return decision

    def approve(self, decision: Decision, *, by: str = "user", note: str = "") -> Decision:
        if decision.action == "deny":
            raise FlowViolation(decision)
        decision.approved_by = by
        self._event("approve", decision=decision.id, by=by, note=note)
        return decision

    def call(self, tool: str, args: dict[str, Any], fn: Callable[..., Any], *, store: bool = False) -> Any:
        """Check, ask the approver if needed, run ``fn(**args)`` with handles resolved, and record the result."""
        decision = self.check(tool, args)
        if decision.action == "deny":
            raise FlowViolation(decision)
        if decision.action == "ask":
            if self.approver is not None and self.approver(decision):
                self.approve(decision, by="approver")
            else:
                raise ApprovalRequired(decision)
        result = fn(**self.resolve(args))
        if store:
            return self.store(tool, result)
        self.tool_result(tool, result)
        return result

    def guard(self, tool: str | None = None, *, store: bool = False) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: every call of the function goes through ``call`` under the tool's name."""

        def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
            name = tool or fn.__name__
            signature = inspect.signature(fn)

            @functools.wraps(fn)
            def inner(*args: Any, **kwargs: Any) -> Any:
                bound = signature.bind(*args, **kwargs)
                return self.call(name, dict(bound.arguments), fn, store=store)

            return inner

        return wrap

    # Log ----------------------------------------------------------------------------------------

    def _log(self, entry: dict[str, Any]) -> None:
        self.log.append({"time": round(time.time(), 3), **entry})

    def _event(self, event: str, **fields: Any) -> None:
        self._log({"event": event, **{k: v for k, v in fields.items() if v is not None}})

    def save_log(self, path: str | Path) -> None:
        with Path(path).open("a", encoding="utf-8") as handle:
            for entry in self.log:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
