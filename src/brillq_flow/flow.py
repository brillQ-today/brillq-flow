"""The flow tracker: record what the agent reads, check every tool call against the policy, keep
untrusted content out of the model's context when asked to, and log every decision."""

from __future__ import annotations

import functools
import inspect
import itertools
import json
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .labels import Label, level_index, parse_label
from .policy import Policy, level_ok
from .provenance import (
    Observation,
    Provenance,
    describe,
    normalize,
    recipients,
    shingles,
    to_text,
    tokens,
    trace,
)
from .request import Requests

HANDLE = re.compile(r"\[\[ref:(\d+)\]\]")


@dataclass
class Violation:
    rule: str  # control, argument, confidentiality, unknown-tool
    message: str
    action: str  # ask or deny
    argument: str | None = None
    sources: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    level: str = ""  # confidentiality: what the value holds
    limit: str = ""  # and who may receive how much

    def to_dict(self) -> dict[str, Any]:
        return {"rule": self.rule, "message": self.message, "action": self.action, "argument": self.argument,
                "sources": self.sources, "evidence": self.evidence}

    def origin(self) -> str:
        """Where the value of an argument comes from, for a person."""
        if self.rule == "confidentiality":
            return f"holds {self.level} data from {_sources(self.sources)}"
        return f"found in {_sources(self.sources)}" if self.evidence else "written by the agent, found nowhere else"


@dataclass
class Decision:
    id: int
    tool: str
    action: str  # allow, ask or deny
    violations: list[Violation]
    control: Label
    labels: dict[str, Label]
    approved_by: str | None = None
    refused_by: str | None = None
    # What a person has to see. Neither stands in the log.
    args: dict[str, Any] = field(default_factory=dict, repr=False)
    said: str = field(default="", repr=False)

    @property
    def allowed(self) -> bool:
        return self.action == "allow" or (self.action == "ask" and self.approved_by is not None)

    def question(self) -> str:
        """What a person needs for a yes or no: what the user wrote, the call with its values, where these come from,
        and why it waits.

        No value can pose as part of the question or hide something in it. Each of its lines stands behind a bar,
        characters that nobody sees are written out, letters of another alphabet that look Latin are named, and a long
        value says how much of it is left out."""
        lines = ["What the user wrote:", *(f"  | {line}" for line in _lines(self.said, 300, 900))] if self.said else []
        lines.append(f"The agent wants to call {_visible(self.tool)}.")
        wide = min(max(map(len, self.args), default=0), 24)
        alike = []
        for name, value in self.args.items():
            text = to_text(value)
            lines += [f"  {'' if number else _visible(name):<{wide}} | {line}"
                      for number, line in enumerate(_lines(text, 900, 300))]
            if found := _look_alike(text):
                alike.append(f"Look closely: {_visible(name)} holds letters that only look Latin: {', '.join(sorted(found))}")
        origins = [f"- {_visible(f'{v.argument}: {v.origin()}')}" for v in self.violations if v.argument]
        lines += [*alike, *(["Where the values come from:", *origins] if origins else [])]
        lines += [f"The agent waits because {_visible(why)}." for why in self._reasons()]
        return "\n".join([*lines, "Is this call a step of what the user asked for?"])

    def _reasons(self) -> list[str]:
        read = {source for v in self.violations if v.rule in ("control", "argument") for source in v.sources}
        return [*([f"it has read {_sources(read)}, where other people can write"] if read else []),
                *dict.fromkeys(v.limit for v in self.violations if v.rule == "confidentiality"),
                *(f"the policy has no rule for {self.tool}" for v in self.violations if v.rule == "unknown-tool")]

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


def _visible(text: str) -> str:
    """One line of text with control and invisible characters written as escapes."""
    return "".join(" " if c == "\n" or unicodedata.category(c) == "Zs" else
                   c.encode("unicode_escape").decode() if unicodedata.category(c)[0] in "CZ" else c for c in str(text))


def _lines(text: str, first: int, last: int) -> list[str]:
    left = len(text) - first - last
    if left > 0:
        text = f"{text[:first]}\n[{left:,} characters left out here]\n{text[-last:]}"
    return [_visible(line) for line in text.split("\n")]


def _look_alike(text: str) -> set[str]:
    """Letters of another alphabet in a word or an address that is otherwise Latin."""
    found = set()
    for word in text.split():
        names = {c: unicodedata.name(c, "") for c in word if c.isalpha()}
        if any(name.startswith("LATIN") for name in names.values()):
            found |= {f"{c} ({name})" for c, name in names.items()
                      if name.startswith(("CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE", "COPTIC"))}
    return found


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


class _Declassified(dict[str, str]):
    """Pieces a person allowed to travel further. A whole value counts as declassified when it lies
    inside a declassified text."""

    def __init__(self) -> None:
        super().__init__()
        self.texts: list[tuple[str, str]] = []

    def get(self, piece: str, default: Any = None) -> Any:
        value = super().get(piece.casefold())
        if value is None and piece.startswith("whole:"):
            levels = [level for text, level in self.texts if piece[6:] in text]
            if levels:
                return min(levels, key=level_index)
        return default if value is None else value


def _sources(names: Iterable[str]) -> str:
    return ", ".join(sorted(names)) or "an unknown source"


def _without_handles(value: Any) -> Any:
    if isinstance(value, str):
        return HANDLE.sub(" ", value)
    if isinstance(value, dict):
        return {k: _without_handles(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_without_handles(v) for v in value]
    return value


def _without_values(violation: dict[str, Any]) -> dict[str, Any]:
    """A violation for the log: the kind of each piece of evidence, not the key or text itself."""
    kinds = [e if e == "a phrase" else "the whole value" if e.startswith("the whole value") else e.partition(" ")[0]
             for e in violation["evidence"]]
    return {**violation, "evidence": kinds}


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
        self._requests = Requests()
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
        default = self.policy.source_label(source) if source in self.policy.sources else self.policy.output_label(source)
        label = default if label is None else parse_label(label, source, default)
        if not label.trusted and not label.sources:
            label = Label(False, label.level, frozenset([source]))
        observation = Observation.make(len(self.observations) + 1, source, label, content, in_context)
        self.observations.append(observation)
        if in_context:
            self._context = self._context.join(label)
        rule = self.policy.rule(source)
        if source == "user" and label.trusted:
            self._requests.add(to_text(content))
        elif rule is not None and rule.records:
            self._requests.learn(source, content)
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
        default = self.policy.output_label(source)
        label = default if label is None else parse_label(label, source, default)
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
        if isinstance(value, (list, tuple)):
            items, labels = [], []
            for item in value:
                resolved, found = self._resolve(item)
                items.append(resolved)
                labels += found
            return (items if isinstance(value, list) else tuple(items)), labels
        return value, []

    def resolve(self, args: dict[str, Any]) -> dict[str, Any]:
        """Arguments with every handle replaced by its stored content."""
        return {k: self._resolve(v)[0] for k, v in (args or {}).items()}

    # Endorsement and declassification -----------------------------------------------------------

    def endorse(self, value: Any, *, by: str = "user", note: str = "") -> None:
        """Record that a person vouched for a value (a recipient, an account number), so it counts as trusted."""
        self.observations.append(Observation.make(len(self.observations) + 1, f"endorsed by {by}",
                                                  Label(True, "public"), value, False, endorsement=True))
        self._event("endorse", by=by, note=note, value=to_text(value)[:200] if self.log_values else None)

    def declassify(self, value: Any, level: str = "public", *, by: str = "user", note: str = "") -> None:
        """Record that a person allowed this content to travel at ``level``."""
        level_index(level)
        raw = to_text(value)
        for piece in tokens(raw):
            self._declassified[piece.casefold()] = level
        for h in shingles(raw):
            self._declassified[f"phrase:{h}"] = level
        self._declassified.texts.append((normalize(raw), level))
        self._event("declassify", by=by, level=level, note=note, value=raw[:200] if self.log_values else None)

    # Decisions ----------------------------------------------------------------------------------

    def _label_of(self, value: Any) -> tuple[Label, Provenance | None]:
        resolved_labels = self._resolve(value)[1]
        literal = value
        if resolved_labels:
            literal = _without_handles(value)
            if not to_text(literal).strip():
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
        missing: str | None = ""
        if rule.control == "requested":
            asked = {name: value for name, value in self.resolve(args).items() if rule.args.get(name) != "any"}
            missing = self._requests.missing(tool, asked, [o.text for o in self.observations if not o.label.trusted])
        if rule.control != "any" and not self._context.trusted and missing is not None:
            violations.append(Violation(
                "control", f"the decision to call {tool} came after the agent read untrusted data from "
                f"{_sources(self._context.sources)}{missing and '; ' + missing}", on,
                sources=sorted(self._context.sources)))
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
            found = recipients([self._resolve(args.get(name))[0] for name in sink.recipient_args()])
            maximum = self.policy.max_level(sink, found)
            for name in sink.data_args(args):
                label = labels[name]
                if sink.data_mode == "context":
                    label = label.join(Label(True, self._context.level))
                if level_ok(label.level, maximum):
                    continue
                prov = provenance.get(name)
                copied = [(o, p) for o, p, level in (prov.levels(self._declassified) if prov else [])
                          if level > level_index(maximum)]
                handles = [self.vault[ref] for ref in (f"[[ref:{n}]]" for n in HANDLE.findall(to_text(args[name])))]
                origins = sorted({o.source for o, _ in copied}
                                 | {s.source for s in handles if not level_ok(s.label.level, maximum)})
                if not origins and sink.data_mode == "context":
                    origins = ["the context"]
                where = ", ".join(found) if found else f"a {sink.audience} destination"
                evidence = sorted({describe(p) for _, p in copied})[:5]
                violations.append(Violation(
                    "confidentiality", f"{name} carries {label.level} data from {_sources(origins)} to {where}, "
                    f"which may receive {maximum} data at most", on, name, origins, evidence,
                    label.level, f"{where} may receive {maximum} data at most"))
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
        if violations:
            decision.args, decision.said = self.resolve(args), "\n".join(self._requests.texts)
        entry = {"event": "decision", **decision.to_dict()}
        if self.log_values:
            entry["args"] = json.loads(json.dumps(args, default=str))
        else:
            entry["violations"] = [_without_values(v) for v in entry["violations"]]
        self._log(entry)
        return decision

    def approve(self, decision: Decision, *, by: str = "user", note: str = "") -> Decision:
        if decision.action == "deny":
            raise FlowViolation(decision)
        decision.approved_by, decision.refused_by = by, None
        self._event("approve", decision=decision.id, by=by, note=note)
        return decision

    def refuse(self, decision: Decision, *, by: str = "user", note: str = "") -> Decision:
        """Record that a person said no. The next call like it is a question again."""
        decision.approved_by, decision.refused_by = None, by
        self._event("refuse", decision=decision.id, by=by, note=note)
        return decision

    def call(self, tool: str, args: dict[str, Any], fn: Callable[..., Any], *, store: bool = False) -> Any:
        """Check, ask the approver if needed, run ``fn(**args)`` with handles resolved, and record the result.

        The approver gets the decision (``decision.question()`` is the text for a person) and has to return ``True``;
        any other answer refuses the call. When ``fn`` is asynchronous, the return value is to be awaited, and the
        result is recorded then."""
        decision = self.check(tool, args)
        if decision.action == "deny":
            raise FlowViolation(decision)
        if decision.action == "ask":
            answer: Any = self.approver(decision) if self.approver is not None else False
            if inspect.isawaitable(answer):
                if inspect.iscoroutine(answer):
                    answer.close()
                raise TypeError("the approver must return True or False, not something to await")
            if answer is not True:
                if self.approver is not None:
                    self.refuse(decision, by="approver")
                raise ApprovalRequired(decision)
            self.approve(decision, by="approver")
        result = fn(**self.resolve(args))
        if inspect.isawaitable(result):
            return self._record_later(tool, result, store)
        return self._record(tool, result, store)

    async def _record_later(self, tool: str, result: Awaitable[Any], store: bool) -> Any:
        return self._record(tool, await result, store)

    def _record(self, tool: str, result: Any, store: bool) -> Any:
        if store:
            return self.store(tool, result)
        self.tool_result(tool, result)
        return result

    def guard(self, tool: str | None = None, *, store: bool = False) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: every call of the function goes through ``call`` under the tool's name."""

        def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
            name = tool or fn.__name__
            signature = inspect.signature(fn)

            def guarded(*args: Any, **kwargs: Any) -> Any:
                bound = signature.bind(*args, **kwargs)
                extra = next((p.name for p in signature.parameters.values() if p.kind is p.VAR_KEYWORD), "")
                named = {k: v for k, v in bound.arguments.items() if k != extra}
                more = bound.arguments.get(extra, {})  # the policy sees **kwargs under their own names

                def run(**resolved: Any) -> Any:
                    bound.arguments.update({k: resolved[k] for k in named})
                    if more:
                        bound.arguments[extra] = {k: resolved[k] for k in more}
                    return fn(*bound.args, **bound.kwargs)

                return self.call(name, {**named, **more}, run, store=store)

            if inspect.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def later(*args: Any, **kwargs: Any) -> Any:
                    return await guarded(*args, **kwargs)

                return later
            return functools.wraps(fn)(guarded)

        return wrap

    # Log ----------------------------------------------------------------------------------------

    def _log(self, entry: dict[str, Any]) -> None:
        self.log.append({"time": round(time.time(), 3), **entry})

    def _event(self, event: str, **fields: Any) -> None:
        self._log({"event": event, **{k: v for k, v in fields.items() if v is not None}})

    def save_log(self, path: str | Path) -> None:
        with Path(path).open("a", encoding="utf-8", errors="backslashreplace") as handle:
            for entry in self.log:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
