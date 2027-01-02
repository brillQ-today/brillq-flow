"""The flow tracker: record what the agent reads, check every tool call against the policy, keep
untrusted content out of the model's context when asked to, and log every decision."""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import functools
import inspect
import itertools
import json
import queue
import re
import secrets
import threading
import time
from collections.abc import Awaitable, Callable, Generator, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import log as files
from .content import ATTACHED, NOTE, text_in, typed
from .decision import (
    DECIDES,
    NOBODY,
    Answer,
    Decision,
    Source,
    Violation,
    call_key,
    named_sources,
    visible,
)
from .labels import Label, level_index, parse_label
from .passage import days
from .policy import Policy, level_ok
from .provenance import (
    Observation,
    Provenance,
    cite,
    describe,
    excerpt,
    holds,
    normalize,
    recipients,
    shingles,
    telling,
    to_text,
    tokens,
    trace,
)
from .request import Requests, Use, mention, repeatable

HANDLE = re.compile(r"\[\[ref:(\d+)\]\]")
TOO_LATE = Answer(False, by=NOBODY, note="no answer in time")
ROUNDS = 3  # how often one call may become a question again because a person edits it
Spot = tuple[Observation, str | None]  # what was read, and the piece it shares with a value: "" all of it, None nothing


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
    number: int = 0  # of the observation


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


def _without_handles(value: Any) -> Any:
    if isinstance(value, str):
        return HANDLE.sub(" ", value)
    if isinstance(value, dict):
        return {k: _without_handles(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_without_handles(v) for v in value]
    return value


def _without_values(entry: dict[str, Any]) -> dict[str, Any]:
    """A decision for the log: the kind of each piece of evidence, not the key or text itself, and no quotation."""
    def kind(evidence: str) -> str:
        return evidence if evidence == "a phrase" else "the whole value" if evidence.startswith("the whole value") \
            else evidence.partition(" ")[0]

    return {**entry, "violations": [{**v, "evidence": [*map(kind, v["evidence"])]} for v in entry["violations"]],
            "sources": [{k: v for k, v in s.items() if k not in ("part", "place", "quote")} for s in entry["sources"]]}


def _within(seconds: float, approver: Callable[[Decision], Any], decision: Decision) -> Any:
    """What an approver answers in time."""
    answers: queue.SimpleQueue[tuple[Any, BaseException | None]] = queue.SimpleQueue()
    context = contextvars.copy_context()

    def ask() -> None:
        try:
            answers.put((context.run(approver, decision), None))
        except BaseException as error:
            answers.put((None, error))

    threading.Thread(target=ask, daemon=True).start()  # a person who never answers does not keep the program alive
    try:
        answer, error = answers.get(timeout=seconds)
    except queue.Empty:
        raise TimeoutError from None
    if error is not None:
        raise error
    return answer


class Flow:
    """Tracks one agent session.

    Everything the model reads goes through ``observe`` (or ``user``, ``system``, ``tool_result``).
    Before a tool runs, ``check`` decides allow, ask or deny. Untrusted content can instead be kept
    out of the model's context with ``store``: the model then sees a handle such as ``[[ref:1]]``,
    which ``check`` and ``call`` resolve with the stored label.

    ``approver`` is asked about every call that needs a person: it gets the `Decision` and returns ``True``, ``False``
    or an `Answer`. Without one within ``wait`` seconds the call is refused. ``log_file`` names a file that gets every
    entry of the log at once, ``session`` the session in it."""

    def __init__(self, policy: Policy | dict[str, Any] | str | Path | None = None, *,
                 approver: Callable[[Decision], Any] | None = None, wait: float | None = None,
                 log_file: str | Path | None = None, session: str | None = None, log_values: bool = False) -> None:
        self.policy = Policy.coerce(policy)
        self.approver = approver
        self.wait = wait
        self.session = session or secrets.token_hex(6)
        self.log_values = log_values
        self.observations: list[Observation] = []
        self.decisions: list[Decision] = []
        self.vault: dict[str, Stored] = {}
        self._context = Label(True, "public")
        self._in_view: list[Observation] = []  # what makes up the context
        self._requests = Requests()
        self._declassified = _Declassified()
        self._entries: list[dict[str, Any]] = []
        self._log_file = Path(log_file).absolute() if log_file is not None else None
        self._saved: dict[Path, tuple[int, int]] = {}  # file -> how many entries it has got, and its length then
        self._saving = threading.Lock()
        self._ids = itertools.count(1 + (files.last_decision(self._log_file) if self._log_file else 0))
        self._refs = itertools.count(1)

    # What the model reads --------------------------------------------------------------------

    @property
    def context(self) -> Label:
        """The label of everything in the model's context: untrusted once it has read untrusted data."""
        return self._context

    def observe(self, source: str, content: Any, label: Label | dict[str, Any] | str | None = None, *,
                in_context: bool = True, args: dict[str, Any] | None = None) -> Observation:
        if not isinstance(label, Label):
            default = self.policy.source_label(source) if source in self.policy.sources else self._returned(source, args)
            label = default if label is None else parse_label(label, source, default)
        if not label.trusted and not label.sources:
            label = Label(False, label.level, frozenset([source]))
        place = ", ".join(" ".join(to_text(value).split()) for value in (args or {}).values() if value not in (None, ""))
        observation = Observation.make(len(self.observations) + 1, source, label, content, in_context, place=place[:200])
        self.observations.append(observation)
        if in_context:
            self._context = self._context.join(label)
            self._in_view.append(observation)
        rule = self.policy.rule(source)
        if label.trusted:
            self._requests.days |= days(to_text(content))
        if source == "user" and label.trusted:
            self._requests.add(to_text(content))
            return observation
        if args is not None:
            self._requests.read(args, content)
        if rule is not None and rule.records:
            self._requests.learn(rule.deeds(source), content, args, label.trusted)
        return observation

    def user(self, text: Any) -> Observation:
        """Record a message of the user: its text, or its content blocks. Only what a person typed is the word of the user. A
        document, a picture or a search result beside it is something that the agent read, and nobody vouches for it."""
        said, rest = typed(text)
        seen = [self._note(ATTACHED, text_in(part)) for part in rest]
        if not rest or any(part.strip() for part in said):
            seen.append(self.observe("user", "\n".join(said), self.policy.source_label("user")))
        return seen[-1]

    def _note(self, source: str, content: Any) -> Observation:
        """Record something that the agent read and that nobody vouches for, unless the policy names its source."""
        source = NOTE if source in ("user", "system") else source  # nothing gets their label by its name
        known = self.policy.source_label(source) if source in self.policy.sources else None
        return self.observe(source, content, known or Label(False, self.policy.unknown_output.level).join(self.policy.output_label(source)))

    def system(self, text: Any) -> Observation:
        return self.observe("system", text, self.policy.source_label("system"))

    def tool_result(self, tool: str, content: Any, *, label: Label | dict[str, Any] | str | None = None,
                    args: dict[str, Any] | None = None, failed: bool = False) -> Observation:
        """Record what a tool returned. ``args`` are the arguments it was called with: they say which page, file or list
        this is, and which call it answers. After a call that ``failed`` the user's order for it still stands.

        A result is at most as trusted as these arguments: a tool that repeats a value of a stranger does not vouch for it.
        Without ``args`` it is at most as trusted as all that the agent has read. The text of an error is never trusted. A
        ``label`` of your own that says "trusted" counts as you give it, but for an error."""
        call = None
        if args is not None:
            with contextlib.suppress(KeyError):  # a recorded call may name a handle of another session
                args = self.resolve(args)
            key = call_key(tool, args)
            call = next((made for made in reversed(self.decisions) if made.key == key and not made.outcome), None)
            rule = self.policy.rule(tool)
            order: Use | str | None = None
            if call is not None:
                call.outcome, order = "failed" if failed else "done", call.order
            elif rule is not None and rule.control == "requested":  # made before this session, or unchecked
                order = self._requests.cover(rule.deeds(tool), rule.asked(args), [], set(), rule.free(args))
            if failed and isinstance(order, Use):
                order.give_back()
        given = self._returned(tool, args, call)
        given = given if label is None else parse_label(label, tool, given)
        return self.observe(tool, content, Label(False, given.level, given.sources) if failed else given, args=args)

    def _returned(self, tool: str, args: dict[str, Any] | None, call: Decision | None = None) -> Label:
        """The label of what a tool returns to a call with ``args``."""
        label = self.policy.output_label(tool)
        if not label.trusted:
            return label
        if call is not None:
            held = [*call.labels.values()]
        elif args is not None:
            held = [self._label_of(value)[0] for value in args.values()]
        else:  # nobody says which call it answers: the agent chose the arguments after all that it has read
            held = [self._context, *(about for made in self.decisions if made.tool == tool and not made.outcome
                                     for about in made.labels.values())]
        strange = [about for about in held if not about.trusted]  # the strangers wrote where these were read, not in the tool
        return Label(False, label.level, frozenset().union(*(about.sources for about in strange))) if strange else label

    def clear_context(self) -> None:
        """Start a fresh model context (a new sub-agent, a cleared conversation). Observations stay for provenance."""
        self._context = Label(True, "public")
        self._in_view = []
        self._event("clear-context")

    # Keeping untrusted content out of the context ----------------------------------------------

    def store(self, source: str, content: Any, *, label: Label | dict[str, Any] | str | None = None,
              args: dict[str, Any] | None = None) -> str:
        """Keep content out of the model's context and return a handle the model can pass to tools. When a tool returned it,
        ``args`` are the arguments of the call, and count as in ``tool_result``."""
        default = self.policy.source_label(source) if source in self.policy.sources else self._returned(source, args)
        label = default if label is None else parse_label(label, source, default)
        ref = f"[[ref:{next(self._refs)}]]"
        self.vault[ref] = Stored(ref, source, content, label, len(self.observations) + 1)
        self.observations.append(Observation.make(len(self.observations) + 1, source, label, content, False))
        return ref

    def reveal(self, ref: str) -> Any:
        """Show stored content to the model: the context takes on its label."""
        stored = self.vault[ref]
        self._context = self._context.join(stored.label)
        self._in_view.append(self.observations[stored.number - 1])
        self._event("reveal", ref=ref, label=stored.label.to_dict())
        return stored.content

    def quarantine(self, fn: Callable[..., Any], *inputs: Any, source: str = "quarantine") -> str:
        """Run ``fn`` (for example a model with no tools) on stored content, or on values of your own, and store its result
        under the joined label of its inputs, without the result entering the context."""
        label = Label(True, "public").join(*(self._label_of(item)[0] for item in inputs))
        result = fn(*(self._resolve(item)[0] for item in inputs))
        return self.store(source, result, label=Label(label.trusted, label.level, label.sources | {source}
                                                       if not label.trusted else frozenset()))

    def _resolve(self, value: Any) -> tuple[Any, list[Label]]:
        if isinstance(value, str):
            refs = [f"[[ref:{n}]]" for n in HANDLE.findall(value)] if self.vault else []  # with nothing stored it is only text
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

    def check(self, tool: str, args: dict[str, Any] | None = None, *, call: str = "") -> Decision:
        """Decide whether the model may call ``tool`` with ``args`` now. ``call`` is the id of the call, for the log."""
        return self._check(tool, dict(args or {}), call)

    def _recall(self, tool: str, args: dict[str, Any], *, call: str = "", refused_by: str | None = None) -> Decision:
        """Make a decision again that an earlier run of the program has made. It gets no number and no place in the log."""
        decision = self._check(tool, args, call, recalled=True)
        decision.refused_by = refused_by
        return decision

    def _check(self, tool: str, args: dict[str, Any], call: str = "", typed: Iterable[str] = (), recalled: bool = False) -> Decision:
        """``typed`` names arguments that a person wrote while they answered a question."""
        rule = self.policy.rule(tool)
        found: list[tuple[Violation, list[Spot]]] = []
        labels: dict[str, Label] = {}
        provenance: dict[str, Provenance | None] = {}
        for name, value in args.items():
            labels[name], provenance[name] = self._label_of(value)
        if rule is None:
            if self.policy.unknown_tools != "allow":
                found.append((Violation("unknown-tool", f"{tool} has no rule in the policy", self.policy.unknown_tools,
                                        policy=f"unknown_tools: {self.policy.unknown_tools}"),
                              [spot for name in args for spot in self._foreign(args[name], provenance[name])]))
            return self._decide(tool, args, found, labels, "", call, recalled)
        on = rule.on_violation
        resolved = self.resolve(args)
        asked, free = rule.asked(resolved), rule.free(resolved)
        untrusted = [o.text for o in self.observations if not o.label.trusted]
        deeds = rule.deeds(tool)
        order = self._requests.cover(deeds, asked, untrusted, free=free) if rule.control == "requested" else ""
        if rule.control != "any" and not self._context.trusted and isinstance(order, str):
            found.append((Violation(
                "control", f"the decision to call {tool} came after the agent read untrusted data from "
                f"{named_sources(self._context.sources)}{order and '; ' + order}", on,
                sources=sorted(self._context.sources), policy=f"tools.{rule.name}.control: {rule.control}"),
                self._read_before(tool, args, provenance)))
        for name, need in rule.args.items():
            if need != "trusted" or name not in labels or labels[name].trusted or name in typed:
                continue
            prov = provenance.get(name)
            evidence = [f"reference {s.ref}" for s in self._handles(args[name]) if not s.label.trusted]
            evidence = (evidence + [describe(p) for p in sorted(prov.untrusted if prov else ())])[:5]
            if not evidence and prov and prov.generated:
                reason = (f"{name} is not found in anything trusted and was written after the agent read untrusted "
                          f"data from {named_sources(labels[name].sources)}")
            else:
                reason = f"{name} comes from untrusted data ({named_sources(labels[name].sources)})"
            found.append((Violation("argument", reason, on, name, sorted(labels[name].sources), evidence,
                                    policy=f"tools.{rule.name}.args.{name}: trusted"),
                          self._foreign(args[name], prov) or [(o, None) for o, _ in self._read_before(tool, {}, {})]))
        if rule.sink is not None:
            sink = rule.sink
            receivers = recipients([self._resolve(args.get(name))[0] for name in sink.recipient_args()])
            maximum = self.policy.max_level(sink, receivers)
            for name in sink.data_args(args):
                label = labels[name]
                if sink.data_mode == "context":
                    label = label.join(Label(True, self._context.level))
                if level_ok(label.level, maximum):
                    continue
                prov = provenance.get(name)
                copied = [(o, p) for o, p, level in (prov.levels(self._declassified) if prov else [])
                          if level > level_index(maximum)]
                handles = [s for s in self._handles(args[name]) if not level_ok(s.label.level, maximum)]
                origins = sorted({o.source for o, _ in copied} | {s.source for s in handles})
                if not origins and sink.data_mode == "context":
                    origins = ["the context"]
                where = ", ".join(receivers) if receivers else f"a {sink.audience} destination"
                evidence = sorted({describe(p) for _, p in copied})[:5]
                found.append((Violation(
                    "confidentiality", f"{name} carries {label.level} data from {named_sources(origins)} to {where}, "
                    f"which may receive {maximum} data at most", on, name, origins, evidence,
                    label.level, f"{where} may receive {maximum} data at most",
                    f"tools.{rule.name}.sink.{f'max_level: {maximum}' if sink.max_level else f'audience: {sink.audience}'}",
                    receivers), [*((self.observations[s.number - 1], "") for s in handles), *copied]
                    or [(o, "") for o in self._in_view if not level_ok(o.label.level, maximum)]))
        if found and rule.control != "trusted" and all(v.rule != "confidentiality" for v, _ in found):
            # Nothing else is in the way, and the user may have said where such a value is found.
            held = {v.argument for v, _ in found if v.argument}
            order = self._requests.cover(deeds, asked if rule.control == "requested" else
                                         {name: value for name, value in asked.items() if name in held}, untrusted, held,
                                         free if rule.control == "requested" else None)
            if isinstance(order, Use):
                found = []
        return self._decide(tool, args, found, labels, order, call, recalled, answered=bool(typed))

    def _deeds(self, tool: str) -> tuple[str, ...]:
        rule = self.policy.rule(tool)
        return rule.deeds(tool) if rule else (tool,)

    def _handles(self, value: Any) -> list[Stored]:
        return [self.vault[f"[[ref:{number}]]"] for number in HANDLE.findall(to_text(value)) if self.vault]

    def _foreign(self, value: Any, provenance: Provenance | None) -> list[Spot]:
        """Where the pieces of a value stand that came only from untrusted data."""
        found: list[Spot] = [(self.observations[s.number - 1], "") for s in self._handles(value) if not s.label.trusted]
        for piece in telling(provenance.untrusted if provenance else ()):
            found += [(o, piece) for o in self.observations if not o.label.trusted and holds(o, piece)][:1]
        return found

    def _read_before(self, tool: str, args: dict[str, Any], provenance: dict[str, Provenance | None]) -> list[Spot]:
        """What untrusted text may have led to a call: one that holds a value of it, else the last one that speaks of what
        the tool does, else the last one."""
        read = [o for o in self._in_view if not o.label.trusted]
        held = [spot for name in args for spot in self._foreign(args[name], provenance[name]) if spot[0] in read]
        speaks = [o for o in read if mention(self._deeds(tool), o.raw)] or read
        return held[:1] or [(o, "") for o in speaks[-1:]]

    def _decide(self, tool: str, args: dict[str, Any], found: list[tuple[Violation, list[Spot]]], labels: dict[str, Label],
                order: Use | str, call: str, recalled: bool, answered: bool = False) -> Decision:
        violations = [violation for violation, _ in found]
        actions = {violation.action for violation in violations}
        action = "deny" if "deny" in actions else "ask" if "ask" in actions else "allow"
        used = order if isinstance(order, Use) else None
        decision = Decision(0 if recalled else next(self._ids), tool, action, violations, self._context, labels,
                            because="" if action != "allow" else "reported" if violations else "ordered" if used else "", call=call,
                            args=self.resolve(args), said="\n".join(self._requests.texts), session=self.session, order=used)
        decision.sources = self._sources(tool, decision.args, found)
        for violation, spots in found:  # for the question, and those first that no pattern of ``trusted_recipients`` knows
            violation.found = sorted(dict.fromkeys(piece for _, piece in spots if piece),
                                     key=lambda piece: self.policy.trusted_recipient(piece.partition(":")[2]))[:60]
        if action == "ask" and not answered:
            self._answered_before(decision)
        self.decisions.append(decision)
        if recalled:
            return decision
        entry = {"event": "decision", **{k: v for k, v in decision.to_dict().items() if v not in (None, "")}}
        self._write({**entry, "args": json.loads(json.dumps(args, default=str))} if self.log_values else _without_values(entry))
        return decision

    def _answered_before(self, decision: Decision) -> None:
        """A question that a person has answered is not asked again for exactly the same call: after a no until the user
        writes something else, and after a yes when the call failed and may simply be made once more."""
        before = next((made for made in reversed(self.decisions) if made.key == decision.key), None)
        if before is None or before.reasons() != decision.reasons():
            return
        if before.said == decision.said and (before.because == "refused" or before.refused_by not in (None, NOBODY)):
            decision.action, decision.because = "deny", "refused"
        elif before.outcome == "failed" and (before.approved_by or before.because == "approved") and repeatable(self._deeds(decision.tool)):
            decision.action, decision.because = "allow", "approved"

    def _sources(self, tool: str, args: dict[str, Any], found: list[tuple[Violation, list[Spot]]]) -> list[Source]:
        """Where the data behind a decision comes from, the source that decides first."""
        out: dict[tuple[str, str | None, int], Source] = {}
        for violation, spots in sorted(found, key=lambda pair: DECIDES.index(pair[0].rule)):
            for observation, piece in spots[:3]:
                if piece:
                    part, quote = cite(piece, to_text(args.get(violation.argument) if violation.argument else [*args.values()]),
                                       observation.raw)
                else:
                    spot = mention(self._deeds(tool), observation.raw) if violation.rule == "control" else None
                    part, quote = "", "" if piece is None else excerpt(observation.raw, *(spot or ()))
                out.setdefault((violation.rule, violation.argument, observation.id), Source(
                    violation.policy, violation.argument, visible(part), observation.source, visible(observation.place),
                    observation.id, observation.time and round(observation.time, 3), visible(quote)))
        return [*out.values()]

    def approve(self, decision: Decision, *, by: str = "user", note: str = "") -> Decision:
        if decision.action == "deny":
            raise FlowViolation(decision)
        decision.approved_by, decision.refused_by = by, None
        self._event("approve", decision, by=by, note=note)
        return decision

    def refuse(self, decision: Decision, *, by: str = "user", note: str = "") -> Decision:
        """Record that a person said no. Exactly the same call is refused without a question until the user writes again."""
        decision.approved_by, decision.refused_by = None, by
        self._event("refuse", decision, by=by, note=note)
        return decision

    def answer(self, decision: Decision, answer: Answer | bool) -> Decision:
        """Take what a person said to a question, and return the decision that counts.

        ``True``, or an `Answer` with ``approved=True``, is a yes; everything else is a no. A yes counts for exactly the call
        that was shown. With other arguments the call is decided again: what the person typed is theirs, and their yes
        covers the reasons that stood in the question. Any other reason makes the returned decision a question again."""
        said = answer if isinstance(answer, Answer) else Answer(answer is True)
        if said.approved is not True:
            return self.refuse(decision, by=said.by, note=said.note)
        if said.args is None or call_key(decision.tool, said.args) == decision.key:
            return self.approve(decision, by=said.by, note=said.note)
        if decision.action == "deny":
            raise FlowViolation(decision)
        changed = {name for name in {*decision.args, *said.args}
                   if name not in said.args or name not in decision.args or said.args[name] != decision.args[name]}
        self._event("edit", decision, by=said.by, note=said.note, arguments=sorted(changed))
        edited = self._check(decision.tool, dict(said.args), decision.call,
                             {name for name in changed if not HANDLE.search(to_text(said.args.get(name)))})
        if edited.action == "ask" and edited.reasons() <= decision.reasons():
            self.approve(edited, by=said.by, note=said.note)
        return edited

    # Calls ---------------------------------------------------------------------------------------

    def _settle(self, tool: str, args: dict[str, Any]) -> Generator[Decision, Any, Decision]:
        """Decide about a call. Yields every question, takes the answer to it, and returns the decision if the call may run."""
        decision = self.check(tool, args)
        for _ in range(ROUNDS):
            if self.approver is None or not decision.waits:
                break
            decision = self.answer(decision, (yield decision))
        if decision.action == "deny":
            raise FlowViolation(decision)
        if not decision.allowed:
            raise ApprovalRequired(decision)
        return decision

    def _ask(self, decision: Decision) -> Any:
        assert self.approver is not None  # `_settle` has looked
        try:
            return self.approver(decision) if self.wait is None else _within(self.wait, self.approver, decision)
        except TimeoutError:
            return TOO_LATE

    def call(self, tool: str, args: dict[str, Any], fn: Callable[..., Any], *, store: bool = False) -> Any:
        """Check, ask the approver if needed, run ``fn(**args)`` with handles resolved, and record the result.

        The approver gets the decision (``decision.question()`` is the text for a person) and returns ``True`` or an
        `Answer`; any other answer refuses the call. When ``fn`` is asynchronous, the return value is to be awaited, and
        the result is recorded then. For an asynchronous approver there is ``acall``."""
        questions = self._settle(tool, args)
        try:
            asked = next(questions)
            while True:
                answer = self._ask(asked)
                if inspect.isawaitable(answer):
                    if inspect.iscoroutine(answer):
                        answer.close()
                    raise TypeError("the approver must return True or False, not something to await (`acall` awaits it)")
                asked = questions.send(answer)
        except StopIteration as settled:
            decision: Decision = settled.value
        try:
            result = fn(**decision.args)
        except Exception as error:
            self._failed(decision, error)
            raise
        return self._record_later(decision, result, store) if inspect.isawaitable(result) else self._record(decision, result, store)

    async def acall(self, tool: str, args: dict[str, Any], fn: Callable[..., Any], *, store: bool = False) -> Any:
        """``call`` in asynchronous code: the approver, ``fn`` or both may be asynchronous."""
        questions = self._settle(tool, args)
        try:
            asked = next(questions)
            while True:
                asked = questions.send(await self._ask_later(asked))
        except StopIteration as settled:
            decision: Decision = settled.value
        try:
            result = fn(**decision.args)
        except Exception as error:
            self._failed(decision, error)
            raise
        return await self._record_later(decision, result, store) if inspect.isawaitable(result) else self._record(decision, result, store)

    async def _ask_later(self, decision: Decision) -> Any:
        async def answer() -> Any:
            # With a time limit, a plain function gets a thread, so that everything else goes on meanwhile.
            given = self._ask(decision) if self.wait is None else await asyncio.to_thread(self._ask, decision)
            return await given if inspect.isawaitable(given) else given

        try:
            return await asyncio.wait_for(answer(), self.wait)
        except (TimeoutError, asyncio.TimeoutError):
            return TOO_LATE

    async def _record_later(self, decision: Decision, result: Awaitable[Any], store: bool) -> Any:
        try:
            value = await result
        except Exception as error:
            self._failed(decision, error)
            raise
        return self._record(decision, value, store)

    def _record(self, decision: Decision, result: Any, store: bool) -> Any:
        if store:
            decision.outcome = "done"
            return self.store(decision.tool, result, label=self._returned(decision.tool, decision.args, decision))
        self.tool_result(decision.tool, result, args=decision.args)
        return result

    def _failed(self, decision: Decision, error: Exception) -> None:
        """An error is something that the agent reads too."""
        self.tool_result(decision.tool, f"{type(error).__name__}: {error}", args=decision.args, failed=True)

    def guard(self, tool: str | None = None, *, store: bool = False) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator: every call of the function goes through ``call`` under the tool's name, or through ``acall`` when it is
        asynchronous."""

        def wrap(fn: Callable[..., Any]) -> Callable[..., Any]:
            name = tool or fn.__name__
            signature = inspect.signature(fn)

            def bind(*args: Any, **kwargs: Any) -> tuple[dict[str, Any], Callable[..., Any]]:
                bound = signature.bind(*args, **kwargs)
                extra = next((p.name for p in signature.parameters.values() if p.kind is p.VAR_KEYWORD), "")
                named = {k: v for k, v in bound.arguments.items() if k != extra}
                more = bound.arguments.get(extra, {})  # the policy sees **kwargs under their own names

                def run(**resolved: Any) -> Any:
                    if {*resolved} != {*named, *more}:  # a person added an argument or took one out
                        return fn(**resolved)
                    bound.arguments.update({k: resolved[k] for k in named})
                    if more:
                        bound.arguments[extra] = {k: resolved[k] for k in more}
                    return fn(*bound.args, **bound.kwargs)

                return {**named, **more}, run

            if inspect.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def later(*args: Any, **kwargs: Any) -> Any:
                    values, run = bind(*args, **kwargs)
                    return await self.acall(name, values, run, store=store)

                return later

            @functools.wraps(fn)
            def guarded(*args: Any, **kwargs: Any) -> Any:
                values, run = bind(*args, **kwargs)
                return self.call(name, values, run, store=store)

            return guarded

        return wrap

    # Log ----------------------------------------------------------------------------------------

    @property
    def log(self) -> list[dict[str, Any]]:
        """What was decided in this session, in order."""
        return [*self._entries]

    def _write(self, entry: dict[str, Any]) -> None:
        self._entries.append({"time": round(time.time(), 3), "session": self.session, **entry})
        if self._log_file is not None:
            self._add_to(self._log_file)

    def _event(self, event: str, decision: Decision | None = None, **fields: Any) -> None:
        about = {"decision": decision.id or None, "call": decision.call or None} if decision is not None else {}
        self._write({"event": event, **{k: v for k, v in {**about, **fields}.items() if v is not None}})

    def _add_to(self, path: Path) -> None:
        with self._saving:
            count, _ = self._saved.get(path, (0, 0))
            if fresh := self._entries[count:]:
                self._saved[path] = count + len(fresh), files.append(path, fresh)

    def save_log(self, path: str | Path) -> None:
        """Add to a file those entries of the log that it does not hold yet. Other sessions may write to the same file."""
        path = Path(path).absolute()
        if not path.exists() or path.stat().st_size < self._saved.get(path, (0, 0))[1]:
            self._saved.pop(path, None)  # somebody emptied it or took it away
        self._add_to(path)

    def export_log(self, path: str | Path) -> None:
        """Write the whole log of this session to a file of its own. It takes the place of what was there, in one step."""
        path = Path(path).absolute()
        entries = self.log
        self._saved[path] = len(entries), files.replace(path, entries)
