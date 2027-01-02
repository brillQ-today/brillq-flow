"""What was decided about a call, where the data behind it comes from, and how a person is told about it."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

from .doubts import FIRST, TAKEN
from .labels import Label
from .provenance import cite, to_text
from .request import Use

# The sentences of `Decision.in_plain_words`. Another language is another table with the same keys.
WORDS = {
    "wants": "The agent wants to use {tool}.",
    "wants with": "The agent wants to use {tool} with {value} for {argument}.",
    "may": "The agent may use {tool}.",
    "may with": "The agent may use {tool} with {value} for {argument}.",
    "look closely": "Look closely: some letters in it only look like the usual ones.",
    "argument": "This comes from {source}, where other people can write, and not from the user: {quote}.",
    "made up": "Nobody gave it this: the agent wrote it itself, after it had read {source}, where other people can write.",
    "requested": "The user did not order exactly this, and before it the agent had read {source}, where other people can write: "
                 "{quote}.",
    "taken back": "The user took this order back, and before the call the agent had read {source}, where other people can write: {quote}.",
    "asks first": "The user ordered this and wants to be asked first. The agent has read {source}, where other people can write: {quote}.",
    "control": "Before the agent decided on this, it had read {source}, where other people can write: {quote}.",
    "confidentiality": "The {secret} holds private information from {owner}, and {receiver} would get it.",
    "context": "The agent wrote the {secret} after it had read private information from {owner}, and {receiver} would get it.",
    "somebody": "somebody outside",
    "unknown-tool": "Your rules say nothing about this tool.",
    "ask": "If you approve, exactly this call runs, once.",
    "deny": "Your rules forbid this, so the call does not run.",
    "refused": "A person said no to exactly this call, so it does not run.",
    "ordered": "The user asked for it: {order}.",
    "approved": "A person approved exactly this call before, and it failed, so it may run once more.",
    "reported": "Your rules let such a call run and only have it reported.",
    "free": "No rule stands against it.",
}
# Inside a sentence, strange text may not close the quotation, or pose as markup of the page that shows it.
HARMLESS = str.maketrans({**dict.fromkeys("\"`\u201c\u201d\u201e\u201f\u00ab\u00bb\u2033", "'"), "<": "\u2039", ">": "\u203a",
                          "[": "(", "]": ")", "*": "\u00b7"})
NOBODY = "nobody"  # refuses a call that no person answers in time
# What the agent is told about a call that does not run.
VOICE = "brillQ Flow: "
NOT_RUN = VOICE + "the call did not run."
SAID_NO = NOT_RUN + " The user said no"
NO_ANSWER = " It needs a yes of the user, and nobody has answered."
NOT_AGAIN = "Do not make it again unless the user asks for it."
DECIDES = ("argument", "unknown-tool", "confidentiality", "control")  # which reason comes first when there are several
BESIDE, ROOM = 60, 2400  # in a question: how much is shown on each side of a piece in a long value, and for all such pieces
NO_WORD_BEFORE, NO_WORD_AFTER = r"(?<![^\W_])", r"(?![^\W_])"


@dataclass
class Violation:
    rule: str  # control, argument, confidentiality, unknown-tool
    message: str
    action: str  # ask, deny or report
    argument: str | None = None
    sources: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    level: str = ""  # confidentiality: what the value holds
    limit: str = ""  # and who may receive how much
    policy: str = ""  # the rule as it stands in the policy
    receivers: list[str] = field(default_factory=list, repr=False)  # confidentiality: who would get the value
    found: list[str] = field(default_factory=list, repr=False)  # the pieces that the value shares with what the agent read

    def to_dict(self) -> dict[str, Any]:
        return {"rule": self.rule, "message": self.message, "action": self.action, "argument": self.argument,
                "sources": self.sources, "evidence": self.evidence, "policy": self.policy}

    def origin(self) -> str:
        """Where the value of an argument comes from, for a person."""
        if self.rule == "confidentiality":
            return f"holds {self.level} data from {named_sources(self.sources)}"
        return f"found in {named_sources(self.sources)}" if self.evidence else "written by the agent, found nowhere else"


@dataclass
class Source:
    """A place that the data behind a decision comes from."""

    rule: str  # the rule of the policy that stands against it
    argument: str | None  # None: what stood before the agent when it decided to call the tool
    part: str  # what of the value stands there
    name: str  # the tool that returned it
    place: str  # the page, the file or the search: what the tool was called with
    number: int  # its number among the things that the agent has read in the session
    time: float | None  # when it was read, if that is known
    quote: str  # the place in it, with some words around

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def __str__(self) -> str:
        what = f"{self.argument or 'the call'}{f' ({self.part})' if self.part else ''}"
        where = f"{self.name}{f' ({self.place})' if self.place else ''}, number {self.number} of what the agent read"
        when = moment(self.time)
        return f"{what}: {where}{f', at {when}' if when else ''}{f': {self.quote}' if self.quote else ''}"


@dataclass
class Answer:
    """What a person said to a question: yes, no, or yes with other arguments."""

    approved: bool
    args: dict[str, Any] | None = None  # the whole call as the person wants it, if not as it was shown
    by: str = "approver"
    note: str = ""


def call_key(tool: str, args: dict[str, Any]) -> str:
    """A name for exactly this call: another value is another name."""
    try:
        text = json.dumps([tool, args], sort_keys=True, default=repr)
    except TypeError:  # keys of several types cannot be sorted
        text = repr([tool, args])
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


@dataclass
class Decision:
    id: int  # its number in the log; 0 for one that an earlier run of the program has made
    tool: str
    action: str  # allow, ask or deny
    violations: list[Violation]
    control: Label
    labels: dict[str, Label]
    approved_by: str | None = None
    refused_by: str | None = None
    because: str = ""  # what settled it beside the rules: ordered (by the user), approved or refused (before), reported
    call: str = ""  # the id that the model or the framework gave the call
    sources: list[Source] = field(default_factory=list, repr=False)  # of the data behind it, the one that decides first
    # What a person has to see. None of it stands in the log.
    args: dict[str, Any] = field(default_factory=dict, repr=False)
    said: str = field(default="", repr=False)
    session: str = field(default="", repr=False)
    order: Use | None = field(default=None, repr=False)  # the order of the user that covers the call
    outcome: str = field(default="", repr=False)  # done or failed, once the result of the call is there

    def __post_init__(self) -> None:
        self.key = call_key(self.tool, self.args)

    @property
    def allowed(self) -> bool:
        return self.action == "allow" or (self.action == "ask" and self.approved_by is not None)

    @property
    def waits(self) -> bool:
        """Is this a question that nobody has answered?"""
        return self.action == "ask" and self.approved_by is None and self.refused_by is None

    def reasons(self) -> set[tuple[str, ...]]:
        """What a person says yes to, besides the values."""
        return {(v.rule, v.argument or "", v.level, v.limit) for v in self.violations}

    def question(self) -> str:
        """What a person needs for a yes or no: what the user wrote, the call with its values, where these come from,
        and why it waits.

        No value can pose as part of the question or hide something in it. Each of its lines stands behind a bar,
        characters that nobody sees are written out, and letters of another alphabet that look Latin are named. A value
        that holds an object is written as JSON, so that every key stands beside what it names. A long value says how
        much of it is left out: never a piece that was found in what the agent read, which is also named where the values
        come from."""
        return "\n".join([*self._said(), f"The agent wants to call {visible(self.tool)}.", *self._shown(),
                          "Is this call a step of what the user asked for?"])

    def _said(self) -> list[str]:
        return ["What the user wrote:", *(f"  | {line}" for line in _lines(self.said, 300, 900))] if self.said else []

    def _shown(self) -> list[str]:
        """The values of the call, where they come from, and why it waits."""
        lines, alike = [], []
        wide = min(max(map(len, self.args), default=0), 24)
        for name, value in self.args.items():
            text = _written(value)
            lines += [f"  {'' if number else visible(name):<{wide}} | {line}"
                      for number, line in enumerate(_lines(text, 900, 300, self._found(name, text, self.violations)))]
            if found := _look_alike(text):
                alike.append(f"Look closely: {visible(name)} holds letters that only look Latin: {', '.join(sorted(found))}")
        origins = [f"- {visible(f'{v.argument}: ')}{self._pieces(v)}{visible(v.origin())}" for v in self.violations if v.argument]
        return [*lines, *alike, *(["Where the values come from:", *origins] if origins else []),
                *(f"The agent waits because {visible(why)}." for why in self._why())]

    def _found(self, name: str, text: str, reasons: Iterable[Violation]) -> list[str]:
        """The pieces of a long value that stand in what the agent read, as the value spells them."""
        value = to_text(self.args.get(name)) if len(text) > 1200 else ""
        return [cite(piece, value, "")[0] for v in reasons if value and v.argument in (name, None) for piece in v.found]

    def _pieces(self, violation: Violation) -> str:
        """The pieces that a reason is about, in a value that is too long to be shown whole and holds more than them."""
        name = violation.argument or ""
        text = _written(self.args.get(name))
        found = self._found(name, text, [violation])
        places = _places(text, found)
        if not found or (places and not re.search(r"\w", _blank(text, places))):
            return ""
        named = [*dict.fromkeys(text[start:end] if (start := text.casefold().find(piece.casefold())) >= 0 and (end := start + len(piece))
                                else piece for piece in found)]
        return f"{', '.join(quoted(piece, 80) for piece in named[:3])}{f' and {len(named) - 3} more' if len(named) > 3 else ''}, "

    def _why(self) -> list[str]:
        read = {source for v in self.violations if v.rule in ("control", "argument") for source in v.sources}
        return [*([f"it has read {named_sources(read)}, where other people can write"] if read else []),
                *dict.fromkeys(v.limit for v in self.violations if v.rule == "confidentiality"),
                *(f"the policy has no rule for {self.tool}" for v in self.violations if v.rule == "unknown-tool")]

    def explain(self) -> str:
        """The decision and its reasons in the terms of the policy, for the agent and for whoever looks after it."""
        if not self.violations:
            return f"{self.tool}: allowed"
        lines = [f"{self.tool}: {self.action}", *(f"- {v.message}" for v in self.violations)]
        return "\n".join([*lines, *(["- a person said no to exactly this call"] if self.because == "refused" else [])])

    def refusal(self, note: str = "") -> str:
        """What to tell the agent when the call does not run. ``note`` is what the person wrote with their no."""
        said = NOT_RUN
        if self.refused_by == NOBODY:
            said += NO_ANSWER
        elif self.refused_by or self.because == "refused":
            said = f"{SAID_NO}{f': {note}' if note else '.'}"
        return "\n".join([said, *([self.explain()] if self.violations else []), NOT_AGAIN])

    def in_plain_words(self, words: Mapping[str, str] = WORDS) -> str:
        """A few short sentences for somebody who does not know the policy: what the agent wants to do, where that comes
        from, and what a yes does. ``words`` is a table like ``WORDS``, for another language."""
        why = min(self.violations, key=lambda v: DECIDES.index(v.rule), default=None)
        first = self.sources[0] if self.sources else None
        secret = next((v for v in self.violations if v.rule == "confidentiality"), None)
        given = {name: to_text(value) for name, value in self.args.items()}
        filled = sorted((name for name in given if given[name]), key=lambda name: not first or first.part not in given[name])
        name = (why.argument if why else None) or next(iter(filled), "")
        said = [f"{'may' if self.action == 'allow' else 'wants'}{' with' if given.get(name) else ''}"]
        if _look_alike(given.get(name, "")):
            said.append("look closely")
        if why is not None and why.rule != "confidentiality":
            if why.rule == "unknown-tool" and first is not None:
                said.append("argument")
            order = {TAKEN: "taken back", FIRST: "asks first"}.get(why.message.rpartition(", but ")[2], "requested")
            said.append("made up" if why.rule == "argument" and not why.evidence else
                        order if why.rule == "control" and why.policy.endswith("requested") else why.rule)
        if secret is not None:
            said.append("confidentiality" if secret.evidence else "context")
        said.append(self.because or ("free" if self.action == "allow" else self.action))
        fill = {"tool": _named(self.tool), "argument": _named(name), "value": quoted(given.get(name, "")),
                "source": "", "quote": "", "secret": "", "owner": "", "receiver": words["somebody"], "order": ""}
        if first is not None:
            fill["source"] = _named(first.name) + (f" ({quoted(first.place, 80)})" if first.place else "")
            fill["quote"] = quoted(first.quote)
        if secret is not None:
            fill["secret"] = _named(secret.argument or "")
            fill["owner"] = ", ".join(map(_named, dict.fromkeys(s.name for s in self.sources if s.argument == secret.argument
                                                                and s.rule == secret.policy)))
            fill["receiver"] = ", ".join(map(quoted, secret.receivers[:3])) or words["somebody"]
        if self.order is not None:
            fill["order"] = quoted(re.sub(r"(?:[\s,;]+(?:and|then|but|so|plus))?[\s,;]*$", "", self.order.order.raw.split("\n")[0]))
        return " ".join(words[part].format_map(fill) for part in said)

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "call": self.call, "tool": self.tool, "action": self.action, "because": self.because,
                "approved_by": self.approved_by, "refused_by": self.refused_by, "control": self.control.to_dict(),
                "arguments": {k: v.to_dict() for k, v in self.labels.items()},
                "violations": [v.to_dict() for v in self.violations], "sources": [s.to_dict() for s in self.sources]}


def together(decisions: Sequence[Decision]) -> str:
    """One question for several calls of one tool that wait, such as three payments. Each of them stands there with its
    number, its values and its reasons. A yes counts for what is shown: approve each of these decisions."""
    if len({decision.tool for decision in decisions}) != 1 or any(decision.action != "ask" for decision in decisions):
        raise ValueError("one question takes calls of one tool that wait for a person")
    lines = [*decisions[-1]._said(), f"The agent wants to call {visible(decisions[0].tool)} {len(decisions)} times."]
    for number, decision in enumerate(decisions, 1):
        lines += [f"Call {number}:", *decision._shown()]
    return "\n".join([*lines, "Are all of these calls steps of what the user asked for?"])


def visible(text: str) -> str:
    """One line of text with control and invisible characters written as escapes."""
    return "".join(" " if c == "\n" or unicodedata.category(c) == "Zs" else
                   c.encode("unicode_escape").decode() if unicodedata.category(c)[0] in "CZ" else c for c in str(text))


def quoted(text: str, most: int = 200) -> str:
    """Strange text inside a sentence: one line, cut, in quotation marks that it cannot close."""
    line = " ".join(visible(text[:4 * most]).split())
    cut = " \u2026" if len(line) > most or len(text) > 4 * most else ""
    return f'"{line[:most].rstrip().translate(HARMLESS)}{cut}"'


def _named(name: str) -> str:
    """The name of a tool or an argument as words: "send email" for send_email and sendEmail."""
    return quoted(" ".join(re.sub(r"(?<=[a-z\d])(?=[A-Z])|[_\-.]+", " ", name).split()).lower() or name, 80)


def moment(time: Any) -> str:
    """A time for a person, or nothing when it is none."""
    try:
        return datetime.fromtimestamp(time).isoformat(" ", "seconds")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _written(value: Any) -> str:
    """A value as a person reads it: each of its strings on a line of its own, and a value that holds an object as JSON, in
    which no value can pose as a key."""
    def plain(value: Any) -> Any:
        if isinstance(value, dict):
            return {key if isinstance(key, str) else to_text(key): plain(item) for key, item in value.items()}
        if isinstance(value, (list, tuple, set, frozenset)):
            return [plain(item) for item in value]
        return value if value is None or isinstance(value, (str, int, float)) else to_text(value)

    def holds_object(value: Any) -> bool:
        return isinstance(value, dict) or (isinstance(value, (list, tuple, set, frozenset)) and any(map(holds_object, value)))

    return json.dumps(plain(value), indent=2, ensure_ascii=False) if holds_object(value) else to_text(value)


def _places(text: str, pieces: Iterable[str]) -> list[tuple[int, int]]:
    """Where a text holds these pieces, as it is written or as JSON writes it. Places that touch are one."""
    found: list[tuple[int, int]] = []
    spelled = (way for piece in pieces if piece.strip() for way in (piece, json.dumps(piece, ensure_ascii=False)[1:-1]))
    for piece in dict.fromkeys(spelled):
        whole = (NO_WORD_BEFORE if piece[0].isalnum() else "") + re.escape(piece) + (NO_WORD_AFTER if piece[-1].isalnum() else "")
        found += [place.span() for place in re.finditer(whole, text, re.I)]
    places: list[tuple[int, int]] = []
    for start, end in sorted(found):
        if places and start <= places[-1][1]:
            places[-1] = places[-1][0], max(end, places[-1][1])
        else:
            places.append((start, end))
    return places


def _blank(text: str, places: Iterable[tuple[int, int]]) -> str:
    """A text without what stands at these places."""
    out, last = [], 0
    for start, end in places:
        out.append(text[last:start])
        last = end
    return "".join(out) + text[last:]


def _lines(text: str, first: int, last: int, pieces: Iterable[str] = ()) -> list[str]:
    """The lines of a text. Of a long one the middle is left out, but not the ``pieces`` that were found in what the agent
    read: a cut goes around such a piece with some words beside it, and never through it."""
    if len(text) > first + last:
        places, kept, room = _places(text, pieces), [(0, first), (len(text) - last, len(text))], ROOM
        for start, end in places:
            if not any(a <= start and end <= b for a, b in kept[:2]):
                cut = any(a < end and start < b for a, b in kept[:2])  # one of the two cuts would go through it
                line = text.find("\n", end)
                start, end = max(text.rfind("\n", 0, start) + 1, start - BESIDE), min(len(text) if line < 0 else line, end + BESIDE)
                if cut or room >= end - start:
                    kept.append((start, end))
                    room -= end - start
        shown: list[tuple[int, int]] = []
        for start, end in sorted(kept):
            for a, b in places:  # the words beside one piece do not end in the middle of another
                if a < end and start < b:
                    start, end = min(start, a), max(end, b)
            if shown and not text[shown[-1][1]:start].strip():  # they touch, or only a line break is between them
                shown[-1] = shown[-1][0], max(end, shown[-1][1])
            else:
                shown.append((start, end))
        parts, at = [], 0
        for start, end in shown:
            if start > at:
                more = sum(at <= a and b <= start for a, b in places)
                beside = f", and in them {more} more of the pieces that the agent read somewhere" if more else ""
                parts.append(f"[{start - at:,} characters left out here{beside}]")
            parts.append(text[start:end])
            at = end
        text = "\n".join(parts)
    return [visible(line) for line in text.split("\n")]


def _look_alike(text: str) -> set[str]:
    """Letters of another alphabet in a word or an address that is otherwise Latin."""
    found = set()
    for word in text.split():
        names = {c: unicodedata.name(c, "") for c in word if c.isalpha()}
        if any(name.startswith("LATIN") for name in names.values()):
            found |= {f"{c} ({name})" for c, name in names.items()
                      if name.startswith(("CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE", "COPTIC"))}
    return found


def named_sources(names: Iterable[str]) -> str:
    return ", ".join(sorted(names)) or "an unknown source"
