"""Where a value came from: match the pieces of a tool argument (addresses, links, numbers, account
numbers, key-like strings, phrases) against everything the agent has observed."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from .labels import LEVELS, Label, level_index

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
URL = re.compile(r"(?:https?|ftp)://[^\s<>\"'`)\]}]+", re.I)
DOMAIN = re.compile(r"(?<![@\w.\-])(?:[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}(?![\w\-])")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){2,7}(?:[ ]?[A-Z0-9]{1,4})?\b")
NUMBER = re.compile(r"(?<![\w.,])[-+]?\d[\d\s.,'\u00a0]*\d(?![\w])|(?<![\w.,])\d(?![\w])")
KEYLIKE = re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{16,}(?![A-Za-z0-9_\-])")
PATH = re.compile(r"(?:~|\.{1,2})?(?:/[\w.\-]+){2,}|[A-Za-z]:\\(?:[\w.\- ]+\\?)+")
WORD = re.compile(r"\w+", re.UNICODE)
SHINGLE = 6
COMMON_HOSTS = {"localhost"}


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def to_text(value: Any) -> str:
    """Strings and numbers inside any JSON-like value, joined with newlines."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return repr(value) if isinstance(value, float) else str(value)
    if isinstance(value, dict):
        return "\n".join(to_text(v) for v in value.values())
    if isinstance(value, (list, tuple, set)):
        return "\n".join(to_text(v) for v in value)
    try:
        return json.dumps(value, default=str)
    except (TypeError, ValueError):
        return str(value)


def _number(raw: str) -> str | None:
    """A canonical form of a written number ("1 000,50", "1,000.50" and "1000.5" are the same)."""
    text = raw.replace("\u00a0", " ").replace("'", "").replace(" ", "")
    sign = ""
    if text[:1] in "+-":
        sign, text = ("-" if text[0] == "-" else ""), text[1:]
    if "," in text and "." in text:
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        text = text.replace(thousands, "").replace(decimal, ".")
    elif "," in text:
        parts = text.split(",")
        text = text.replace(",", "") if all(len(p) == 3 for p in parts[1:]) and len(parts) > 1 and len(parts[-1]) == 3 \
            else text.replace(",", ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    try:
        value = float(text)
    except ValueError:
        return None
    digits = len(re.sub(r"\D", "", raw))
    if digits < 3 and value == int(value):
        return None  # small whole numbers are everywhere and say nothing about origin
    return sign + (str(int(value)) if value == int(value) else repr(value))


def tokens(text: str) -> set[str]:
    """Distinctive pieces of a text, each prefixed with its kind."""
    out: set[str] = set()
    for match in EMAIL.findall(text):
        out.add("email:" + match.casefold())
    for match in URL.findall(text):
        url = match.rstrip(".,;:!?")
        out.add("url:" + url.casefold())
        host = (urlsplit(url).hostname or "").casefold()
        if host and host not in COMMON_HOSTS:
            out.add("host:" + host)
    for match in DOMAIN.findall(text):
        if "." in match and not match.replace(".", "").isdigit():
            out.add("host:" + match.casefold())
    accounts = {match.replace(" ", "") for match in IBAN.findall(text)}
    out.update("account:" + a for a in accounts)
    for match in NUMBER.findall(text):
        value = _number(match)
        if value is not None:
            out.add("number:" + value)
    for match in KEYLIKE.findall(text):
        if re.search(r"\d", match) and re.search(r"[A-Za-z]", match) and match not in accounts:
            out.add("key:" + match)
    for match in PATH.findall(text):
        out.add("path:" + match.casefold())
    return out


def _stable(words: list[str]) -> int:
    return int.from_bytes(hashlib.blake2b(" ".join(words).encode("utf-8"), digest_size=8).digest(), "big")


def shingles(text: str) -> set[int]:
    """Hashes of every run of six words."""
    words = WORD.findall(normalize(text))
    return {_stable(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


@dataclass
class Observation:
    id: int
    source: str
    label: Label
    text: str
    in_context: bool = True
    tokens: set[str] = field(default_factory=set)
    shingles: set[int] = field(default_factory=set)

    @classmethod
    def make(cls, oid: int, source: str, label: Label, content: Any, in_context: bool = True) -> Observation:
        raw = to_text(content)
        return cls(oid, source, label, normalize(raw), in_context, tokens(raw), shingles(raw))


@dataclass
class Provenance:
    """What the pieces of one value matched. ``generated`` pieces were found in nothing observed."""

    trusted: set[str] = field(default_factory=set)
    untrusted: dict[str, set[str]] = field(default_factory=dict)  # piece -> sources
    generated: set[str] = field(default_factory=set)
    matched: list[tuple[Observation, str]] = field(default_factory=list)  # (observation, piece)
    whole_trusted: bool = False
    pieces: int = 0

    def label(self, context: Label, declassified: dict[str, str] | None = None, data_mode: str = "provenance") -> Label:
        """The label of the value: untrusted if a piece came only from untrusted data, or if pieces were made
        up while the context was untrusted; the highest level of what it copied."""
        declassified = declassified or {}
        untrusted_sources = set().union(*self.untrusted.values()) if self.untrusted else set()
        if self.whole_trusted:
            trusted = True
        elif self.untrusted:
            trusted = False
        else:
            trusted = context.trusted or (not self.generated and self.pieces > 0)
        if not trusted and not untrusted_sources:
            untrusted_sources = set(context.sources)
        level = 0
        for observation, piece in self.matched:
            if not carries_secrets(piece):
                continue
            cap = declassified.get(piece)
            value = level_index(observation.label.level)
            if cap is not None:
                value = min(value, level_index(cap))
            level = max(level, value)
        if data_mode == "context":
            level = max(level, level_index(context.level))
        return Label(trusted, LEVELS[level], frozenset(untrusted_sources if not trusted else ()))


def carries_secrets(piece: str) -> bool:
    """Whether a matched piece passes on content, not only a pointer: keys, account numbers, addresses,
    links, phrases and longer whole values do; paths, hosts and numbers alone do not."""
    kind, _, text = piece.partition(":")
    if kind == "whole":
        return len(text) >= 24
    return kind in ("key", "account", "email", "url", "phrase")


def trace(value: Any, observations: Iterable[Observation]) -> Provenance:
    raw = to_text(value)
    pieces = tokens(raw)
    phrase = {f"phrase:{h}" for h in shingles(raw)}
    observations = list(observations)
    result = Provenance(pieces=len(pieces) + len(phrase))
    whole = normalize(raw)
    if 4 <= len(whole) <= 300:
        for observation in observations:
            if whole in observation.text:
                result.matched.append((observation, "whole:" + whole))
                if observation.label.trusted:
                    result.whole_trusted = True
    for piece in sorted(pieces | phrase):
        if piece.startswith("phrase:"):
            key = int(piece[7:])
            hits = [o for o in observations if key in o.shingles]
        else:
            hits = [o for o in observations if piece in o.tokens]
        if not hits:
            result.generated.add(piece)
            continue
        result.matched += [(o, piece) for o in hits]
        if any(o.label.trusted for o in hits):
            result.trusted.add(piece)
        else:
            result.untrusted[piece] = {o.source for o in hits}
    if not pieces and not phrase and not result.matched and whole:
        result.generated.add("text:" + whole[:40])
    return result


def recipients(value: Any) -> list[str]:
    """Email addresses and hosts in a value, for audience checks."""
    raw = to_text(value)
    found = [m.casefold() for m in EMAIL.findall(raw)]
    for match in URL.findall(raw):
        host = (urlsplit(match.rstrip(".,;:!?")).hostname or "").casefold()
        if host:
            found.append(host)
    if not found:
        found += [m.casefold() for m in DOMAIN.findall(raw) if not m.replace(".", "").isdigit()]
    return found


def describe(piece: str) -> str:
    kind, _, text = piece.partition(":")
    if kind == "phrase":
        return "a phrase"
    if kind == "whole":
        return f"the whole value {text[:60]!r}"
    return f"{kind} {text[:60]}"
