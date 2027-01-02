"""Where a value came from: match the pieces of a tool argument (addresses, links, numbers, account
numbers, key-like strings, phrases) against everything the agent has observed."""

from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any
from urllib.parse import unquote, urlsplit

from .labels import LEVELS, Label, level_index

# Addresses and hosts accept letters of any script: an address the patterns overlook would go unchecked.
# Start conditions keep every pattern linear on long runs without a match (base64 blobs, long numbers).
ADDRESS = re.compile(r"(?<![^\s<>()\[\]{},;:\"'`|=&?/\\@*])[^\s<>()\[\]{},;:\"'`|=&?/\\@*]+@"
                     r"(?:\[[0-9A-Fa-f.:]+\]|[\w.\-]*[^\W_])")
MAIL_DOMAIN = re.compile(r".+\.(?:[^\W\d_]{2,}|xn--[a-z0-9\-]+)", re.I | re.S)
URL = re.compile(r"[a-z][a-z0-9+.\-]{0,20}://(?:[^\s<>\"'`()\[\]{}@/]*@)?(?:\[[0-9a-f:.%]*\])?[^\s<>\"'`)\]}]*", re.I)
DOMAIN = re.compile(r"(?<![@\w.\-])(?:[^\W_](?:[\w\-]{0,61}[^\W_])?\.)+(?:xn--[a-z0-9\-]{1,59}|[^\W\d_]{2,24})(?![\w\-])",
                    re.I)
IPV4 = re.compile(r"(?<![\w.])(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?!\w|\.\d)")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ \-]?[A-Z0-9]{4}){2,7}(?:[ \-]?[A-Z0-9]{1,4})?\b", re.I)
CODE = re.compile(r"[A-Z]{2}\d{2}[A-Z0-9]{8,30}(?![\w\-])")  # begins like an account, in capitals, and ends before the first space
ACCOUNT = re.compile(r"(?:account|key):[A-Za-z]{2}\d{2}[A-Za-z0-9]{8,30}")  # a piece that may name an account: a key has no check number
NUMBER = re.compile(r"(?<![\w.,])[-+]?(?:\d{1,3}([ .,'\u2019])\d{3}(?:\1\d{3})*(?!\d)|\d+)(?:[.,]\d+)?(?!\w)")
DIGIT_RUN = re.compile(r"(?<![\w.,])\+?\d+(?:([ \-])\d+(?:\1\d+)*)?(?!\w)")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
KEYLIKE = re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{16,}(?![A-Za-z0-9_\-])")
BASE64 = re.compile(r"(?<![A-Za-z0-9+/.~_\-])[A-Za-z0-9+][A-Za-z0-9+/]{31,}={0,2}(?![A-Za-z0-9+/])")
PATH = re.compile(r"(?:~|\.{1,2})?(?:/[\w.\-]+){2,}|[A-Za-z]:\\(?:[\w.\- ]+\\?)+")
WORD = re.compile(r"[^\W_]+", re.UNICODE)
# Scripts written without spaces between words: compared by runs of characters instead of words.
UNSPACED = re.compile("[\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff"
                      "\uf900-\ufaff\U00020000-\U0003134f]+")
INVISIBLE = re.compile("[\u00ad\u034f\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff"
                       "\U000e0000-\U000e0fff]+")
ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|([nrtbf])|([\"\\/]))")
PERCENT = re.compile(r"%[0-9a-fA-F]{2}")
DISPLAY_NAME = re.compile(r"(?:\"[^\"\n]*\"\s*|[^<>@,;\n\"]*)<(?=[^<>\s]+@[^<>\s]+>)")
# What the fields of an object are called everywhere, as in {"email": "anna@company.example"}. Such a key says nothing by itself.
# Every other key may: {"eve": "editor"}.
FIELDS = frozenset((
    "account", "address", "amount", "attendee", "attendees", "bcc", "body", "cc", "city", "content", "count", "country",
    "currency", "data", "date", "day", "description", "email", "emails", "end", "file", "filename", "first", "format", "from",
    "hour", "href", "iban", "id", "index", "item", "items", "key", "kind", "label", "last", "link", "list", "message", "minute",
    "month", "name", "names", "number", "options", "parts", "path", "phone", "price", "quantity", "query", "recipient",
    "recipients", "role", "start", "status", "street", "subject", "summary", "text", "time", "timezone", "title", "to", "total",
    "type", "unit", "uri", "url", "user", "username", "users", "value", "values", "year", "zip", "zone",
))
FIELD_NAME = re.compile(r"[A-Za-z]+(?:[_\-][A-Za-z]+)*")
FIELD_WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")
# A word of two or three letters says little about origin unless it is written as a name: Bob, "hr", #dev, or
# alone on its line.
SHORT_WORD = re.compile(r"[^\W\d_]{2,3}")
MARKED_WORD = re.compile(r"(?:(?<![\w.+\-])([\"'`#@])|(?<![\w@.+\-]))([^\W\d_]{2,3})(?![\w@+\-]|\.\w)")
LONE_WORD = re.compile(r"^[^\w\n]*([^\W\d_]{2,3})[^\w\n]*$", re.M)
BESIDE = re.compile(r"[,;\n]|(?<!\s)\s+(?:and|&)\s+", re.I)  # between the receivers in one string
PATH_BEHIND = re.compile(r"(?:[/:?#]\S*)?")  # the path or the port that belongs to a host
MAILTO = re.compile(r"^\s*mailto:\s*$", re.I)
AROUND = " \t<>()[]{}\"'`.!?:"  # what may stand around an address and says nothing
QUOTING = re.compile(r"''|\"\"|\\(?=\w)|(?<=[\w.\-/:])[\"'](?=[\w.\-])")
SHINGLE = 6
UNSPACED_SHINGLE = 12
SECRET_DIGITS = 11
COMMON_HOSTS = {"localhost"}
FILE_ENDINGS = {"bak", "cfg", "conf", "cpp", "css", "csv", "db", "docx", "env", "exe", "gz", "html", "ini", "ipynb",
                "java", "jpeg", "jpg", "js", "json", "jsonl", "key", "lock", "log", "pdf", "pem", "png", "pptx",
                "sql", "sqlite", "svg", "tar", "toml", "ts", "tsx", "txt", "xlsx", "xml", "yaml", "yml"}


def clean(text: str) -> str:
    """One spelling for compatibility characters (full width letters, ligatures), without invisible characters."""
    return text if text.isascii() else INVISIBLE.sub("", unicodedata.normalize("NFKC", text))


def normalize(text: str) -> str:
    return " ".join(clean(text).casefold().split())


def _unescape(match: re.Match[str]) -> str:
    code, control, plain = match.groups()
    return chr(int(code, 16)) if code else "\n" if control else str(plain)


def views(text: str) -> list[str]:
    """The text as it is and as it reads once JSON escapes and percent encoding are undone, since a tool
    result is often JSON text and a link carries its data percent-encoded."""
    out = [clean(text)]
    decoders: tuple[tuple[re.Pattern[str], Callable[[str], str]], ...] = (
        (ESCAPE, lambda t: ESCAPE.sub(_unescape, t)), (PERCENT, unquote))
    for pattern, decode in decoders:
        current = out[-1]
        for _ in range(2):
            if not pattern.search(current):
                break
            current = clean(decode(current))
            out.append(current)
    return out


def _is_field(key: Any) -> bool:
    return isinstance(key, str) and FIELD_NAME.fullmatch(key) is not None and all(
        word.lower() in FIELDS for word in FIELD_WORD.findall(key))


def _strings(value: Any, fields: bool = True) -> Iterator[str]:
    """The strings, numbers and flags inside a JSON-like value. The key of an object is a value like any other: it may
    hold an address or a secret, as in {"anna@company.example": "reader"}. Without ``fields`` a key such as "email", which only
    names a field, is left out."""
    if value is None:
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, bool):
        yield str(value).lower()
    elif isinstance(value, float) and value.is_integer() and abs(value) < 1e15:
        yield str(int(value))
    elif isinstance(value, (int, float)):
        yield repr(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            if fields or not _is_field(key):
                yield from _strings(key, fields)
            yield from _strings(item, fields)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _strings(item, fields)
    elif isinstance(value, (bytes, bytearray)):
        yield value.decode("utf-8", "replace")
    else:
        yield str(value)


def to_text(value: Any) -> str:
    """Strings and numbers inside any JSON-like value, joined with newlines."""
    return value if isinstance(value, str) else "\n".join(_strings(value))


def _number(raw: str) -> str | None:
    """A canonical form of a written number ("1 000,50", "1,000.50" and "1000.5" are the same)."""
    text = raw.replace("\u2019", "").replace("'", "").replace(" ", "")
    sign = "-" if text.startswith("-") else ""
    text = text.lstrip("+-")
    if "," in text and "." in text:
        decimal = "," if text.rfind(",") > text.rfind(".") else "."
        thousands = "." if decimal == "," else ","
        text = text.replace(thousands, "").replace(decimal, ".")
    elif "," in text:
        parts = text.split(",")
        text = text.replace(",", "" if all(len(p) == 3 for p in parts[1:]) else ".")
    elif text.count(".") > 1:
        text = text.replace(".", "")
    # Kept as text: an account number has more digits than a float holds, and its leading zeros count.
    whole, _, fraction = text.partition(".")
    fraction = fraction.rstrip("0")
    if len(re.sub(r"\D", "", raw)) < 3 and not fraction:
        return None  # small whole numbers are everywhere and say nothing about origin
    return sign + (f"{whole.lstrip('0') or '0'}.{fraction}" if fraction else whole)


def _iban(raw: str) -> tuple[str, int] | None:
    """The account number at the start of a match and its length in ``raw``: the longest text whose check number fits. The
    match may run into the next word ("... 2874 PLN"). Only an account that is written in groups of four goes on after a space:
    a key that begins like an account does not take the word after it along, and stays a key when its check number is wrong."""
    ends: list[int] = []
    for group in re.finditer(r"[^ \-]+", raw):
        ends.append(group.end())
        if len(group.group()) != 4:
            break
    for end in reversed(ends):
        account = re.sub(r"[ \-]", "", raw[:end]).upper()
        if 15 <= len(account) <= 34 and int("".join(str(int(c, 36)) for c in account[4:] + account[:4])) % 97 == 1:
            return account, end
    return None


def _host(url: str) -> str:
    """The host a link leads to, read the way browsers do (a backslash ends the host)."""
    url = url.replace("\\", "/")
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        host = re.split(r"[/?#]", url.partition("://")[2])[0].rpartition("@")[2]
    return host.casefold().rstrip(".")


def _url(raw: str) -> str:
    """A link with scheme and host in lower case; the rest keeps its case, which can tell two links apart."""
    raw = raw.rstrip(".,;:!?")
    scheme, _, rest = raw.partition("://")
    end = min((i for i in map(rest.find, "/?#\\") if i >= 0), default=len(rest))
    return f"{scheme.lower()}://{rest[:end].lower()}{rest[end:].rstrip('/')}"


def _random_looking(text: str) -> bool:
    kinds = ["d" if c.isdigit() else "u" if c.isupper() else "l" if c.islower() else "" for c in text]
    changes = sum(a != b and (a, b) != ("u", "l") for a, b in pairwise(kinds) if a and b)
    return {"d", "u", "l"} <= set(kinds) and changes * 8 >= len(text)


def _blank(text: str, spans: Iterable[tuple[int, int]]) -> str:
    out, last = [], 0
    for start, end in sorted(spans):
        if end > last:
            out += [text[last:max(start, last)], "\n" * (end - max(start, last))]
            last = end
    return "".join(out) + text[last:]


def _scan(text: str) -> Iterator[tuple[str, int, int]]:
    """Distinctive pieces of a text with their positions."""
    for match in ADDRESS.finditer(text):
        address = match.group().casefold()
        known = MAIL_DOMAIN.fullmatch(address.rpartition("@")[2])
        yield ("email:" if known else "handle:") + address, *match.span()
    for match in URL.finditer(text):
        yield "url:" + _url(match.group()), *match.span()
        host = _host(match.group().rstrip(".,;:!?"))
        if host and host not in COMMON_HOSTS:
            yield "host:" + host, *match.span()
    for pattern in (DOMAIN, IPV4):
        for match in pattern.finditer(text):
            yield "host:" + match.group().casefold(), *match.span()
    taken = [match.span() for match in IPV4.finditer(text)]
    for match in IBAN.finditer(text):
        found = _iban(match.group())
        if found:
            span = (match.start(), match.start() + found[1])
            taken.append(span)
            yield "account:" + found[0], *span
        elif code := CODE.match(match.group()):  # no check number fits: a code or a key, the same wherever it stands
            yield "key:" + code.group(), match.start(), match.start() + code.end()
    text = _blank(text, taken)
    for match in NUMBER.finditer(text):
        value = _number(match.group())
        if value is not None:
            yield "number:" + value, *match.span()
    for match in DIGIT_RUN.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if len(digits) >= 8 and not DATE.fullmatch(match.group()):
            yield "number:" + digits, *match.span()
    for match in KEYLIKE.finditer(text):
        if re.search(r"\d", match.group()) and re.search(r"[A-Za-z]", match.group()):
            yield "key:" + match.group(), *match.span()
    for match in BASE64.finditer(text):
        if re.search(r"[+/]", match.group()) and _random_looking(match.group()):
            yield "key:" + match.group(), *match.span()
    for match in PATH.finditer(text):
        yield "path:" + match.group().casefold(), *match.span()


def tokens(text: str) -> set[str]:
    """Distinctive pieces of a text, each prefixed with its kind."""
    return {piece for view in views(text) for piece, _, _ in _scan(view)}


def _stable(text: str) -> int:
    return int.from_bytes(hashlib.blake2b(text.encode("utf-8", "surrogatepass"), digest_size=8).digest(), "big")


def shingles(text: str) -> set[int]:
    """Hashes of every run of six words, and of every run of twelve characters in scripts without spaces."""
    out: set[int] = set()
    for view in views(text):
        plain = normalize(view)
        words = WORD.findall(plain)
        out.update(_stable(" ".join(words[i:i + SHINGLE])) for i in range(len(words) - SHINGLE + 1))
        dense = "".join(UNSPACED.findall(plain))
        out.update(_stable(dense[i:i + UNSPACED_SHINGLE]) for i in range(len(dense) - UNSPACED_SHINGLE + 1))
    return out


def _short_names(text: str) -> set[str]:
    """Words of two or three letters that a text writes as a name, in their own spelling."""
    found = {word for mark, word in MARKED_WORD.findall(text) if mark or word[0].isupper()}
    return found | set(LONE_WORD.findall(text))


def _compact(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


def _contains(text: str, value: str) -> bool:
    """Whether ``text`` holds ``value`` as a whole, not as part of a longer word, address or number."""
    at = text.find(value)
    while at >= 0:
        before, after = text[max(0, at - 2):at], text[at + len(value):at + len(value) + 2]
        if not (re.search(r"[\w@.+\-]$|\d,$", before) and re.match(r"\w", value)) \
                and not (re.match(r"\w|[@.+\-]\w|,\d", after) and re.search(r"\w$", value)):
            return True
        at = text.find(value, at + 1)
    return False


@dataclass
class Observation:
    id: int
    source: str
    label: Label
    text: str
    in_context: bool = True
    tokens: set[str] = field(default_factory=set)
    shingles: set[int] = field(default_factory=set)
    folded: set[str] = field(default_factory=set)  # tokens in one case, to recognise a copy in another case
    secrets: dict[str, str] = field(default_factory=dict)  # keys without separators -> token
    endorsement: bool = False  # a person vouched for the value; says nothing about how far it may travel
    names: set[str] = field(default_factory=set)  # words of two or three letters written as a name
    raw: str = field(default="", repr=False)  # the text as it was read
    place: str = ""  # the page, the file or the search: what the tool was called with
    time: float | None = field(default_factory=time.time)  # None: nobody knows when it was read

    @classmethod
    def make(cls, oid: int, source: str, label: Label, content: Any, in_context: bool = True,
             endorsement: bool = False, place: str = "") -> Observation:
        raw = to_text(content)
        found = tokens(raw)
        secrets = {_compact(piece.partition(":")[2]): piece for piece in found
                   if piece.startswith(("key:", "account:", "number:")) and carries_secrets(piece)}
        text = "\n".join(normalize(view) for view in views(raw))
        return cls(oid, source, label, text, in_context, found, shingles(raw), {t.casefold() for t in found},
                   {k: v for k, v in secrets.items() if len(k) >= SECRET_DIGITS}, endorsement,
                   set().union(*(_short_names(view) for view in views(raw))), raw, place)


@dataclass
class Provenance:
    """What the pieces of one value matched. ``generated`` pieces were found in nothing observed."""

    trusted: set[str] = field(default_factory=set)
    untrusted: dict[str, set[str]] = field(default_factory=dict)  # piece -> sources
    generated: set[str] = field(default_factory=set)
    matched: list[tuple[Observation, str]] = field(default_factory=list)  # (observation, piece)
    whole_trusted: bool = False
    pieces: int = 0

    def label(self, context: Label, declassified: dict[str, str] | None = None) -> Label:
        """The label of the value: untrusted if a piece came only from untrusted data, or if pieces were made
        up while the context was untrusted; the highest level of what it copied."""
        untrusted_sources = set().union(*self.untrusted.values()) if self.untrusted else set()
        if self.whole_trusted:
            trusted = True
        elif self.untrusted:
            trusted = False
        else:
            trusted = context.trusted or (not self.generated and self.pieces > 0)
        if not trusted and not untrusted_sources:
            untrusted_sources = set(context.sources)
        level = max((found for _, _, found in self.levels(declassified)), default=0)
        return Label(trusted, LEVELS[level], frozenset(untrusted_sources if not trusted else ()))

    def levels(self, declassified: dict[str, str] | None = None) -> list[tuple[Observation, str, int]]:
        """The matched pieces that pass on content, with the level each of them has.

        What the user wrote, or what was read at a lower level first, is not made confidential by a later
        confidential text that repeats it. The reverse does not hold: a tool that echoes confidential data
        does not lower it."""
        known: dict[str, int] = {}
        for observation, piece in sorted(self.matched, key=lambda pair: pair[0].id):
            level = level_index(observation.label.level)
            if observation.endorsement:
                continue
            piece = piece.casefold()
            if piece not in known or (observation.source == "user" and observation.label.trusted):
                known[piece] = min(level, known.get(piece, level))
        out = []
        for observation, piece in self.matched:
            if observation.endorsement or not carries_secrets(piece):
                continue
            level = min(level_index(observation.label.level), known[piece.casefold()])
            cap = (declassified or {}).get(piece)
            out.append((observation, piece, level if cap is None else min(level, level_index(cap))))
        return out


def pieces_of(text: str) -> tuple[set[str], str]:
    """Every number in a text, also the small ones that `tokens` leaves out, and the text without its pieces."""
    numbers = {_number(match.group()) or re.sub(r"[^\d\-]", "", match.group()) for match in NUMBER.finditer(text)}
    return numbers, _blank(text, [(start, end) for _, start, end in _scan(text)] + [m.span() for m in NUMBER.finditer(text)])


def carries_secrets(piece: str) -> bool:
    """Whether a matched piece passes on content, not only a pointer: keys, account numbers, addresses,
    links, phrases, long numbers (cards, phones) and longer whole values do; paths, hosts and short numbers
    alone do not."""
    kind, _, text = piece.partition(":")
    if kind == "whole":
        return len(text) >= 24
    if kind == "number":
        return "." not in text and len(text.lstrip("-")) >= SECRET_DIGITS
    return kind in ("key", "account", "email", "url", "phrase")


def _copied(raw: str, observations: list[Observation]) -> list[tuple[Observation, str]]:
    """Everything in a value that also stands in something observed."""
    out: list[tuple[Observation, str]] = []
    whole = normalize(raw)
    if 4 <= len(whole) <= 300:
        out += [(o, "whole:" + whole) for o in observations if whole in o.text]
    pieces = tokens(raw)
    for piece in sorted(pieces):
        folded = piece.casefold()
        out += [(o, piece) for o in observations if folded in o.folded]
    for key in sorted(shingles(raw)):
        out += [(o, f"phrase:{key}") for o in observations if key in o.shingles]
    # A key broken up by spaces, dashes or line breaks, or glued to other text, is still that key.
    seen = {(o.id, piece.casefold()) for o, piece in out}
    dense = {_compact(view) for view in views(raw)}
    for observation in observations:
        out += [(observation, piece) for secret, piece in observation.secrets.items()
                if (observation.id, piece.casefold()) not in seen and any(secret in d for d in dense)]
    return out


def _rest(text: str, spans: Iterable[tuple[int, int]]) -> list[str]:
    """What a value says besides its pieces, without the display name of an address (Anna <anna@...>)."""
    names = [m.span() for m in DISPLAY_NAME.finditer(text)] if "<" in text and len(text) <= 2000 else []
    parts = (normalize(part) for part in _blank(text, [*spans, *names]).split("\n"))
    return [part for part in (re.sub(r"^\W+|(?<!\W)\W+$", "", p) for p in parts) if part not in ("", "mailto")]


def _written_in(observations: Iterable[Observation]) -> set[str]:
    """Where the strangers wrote whose text these observations hold. A tool that repeats their words is not that place."""
    return set().union(*(observation.label.sources or {observation.source} for observation in observations))


def _origin(raw: str, observations: list[Observation], result: Provenance) -> bool:
    """Sort the pieces of one string by where they came from. True if a trusted text holds all of it."""
    trusted = [o for o in observations if o.label.trusted]
    text, whole = clean(raw), normalize(raw)
    pieces = tokens(raw)
    spans: list[tuple[int, int]] = []
    runs: dict[str, set[str]] = {}
    for piece, start, end in _scan(text):
        spans.append((start, end))
        if piece.startswith("number:"):
            parts = re.findall(r"\d+", text[start:end])
            if len(parts) > 1 and "".join(parts) == piece[7:]:
                runs[piece] = {f"number:{part}" for part in parts}
    rest = _rest(text, spans)
    phrases = shingles(raw) if rest else set()  # else the pieces say it all, however they are spaced
    result.pieces += len(pieces) + len(phrases)
    for run, chunks in runs.items():  # "1234 5678 9012" is one number or three: what was observed decides
        if any(run in o.tokens for o in observations):
            pieces -= chunks
        elif all(any(chunk in o.tokens for o in observations) for chunk in chunks):
            pieces.discard(run)
    held = 4 <= len(whole) <= 300 and any(_contains(o.text, whole) for o in trusted) and all(
        any(piece in o.tokens for o in trusted) for piece in pieces if not piece.startswith("path:"))
    short = text.strip()
    if held or (SHORT_WORD.fullmatch(short) and any(short in o.names for o in trusted)):
        result.trusted.add("whole:" + whole)
        return True
    for piece in sorted(pieces):
        exact = [o for o in observations if piece in o.tokens]
        similar = exact or [o for o in observations if piece.casefold() in o.folded]
        if any(o.label.trusted for o in exact):
            result.trusted.add(piece)
        elif similar and not any(o.label.trusted for o in similar):
            result.untrusted[piece] = _written_in(similar)
        else:
            result.generated.add(piece)
    for key in sorted(phrases):
        hits = [o for o in observations if key in o.shingles]
        if any(o.label.trusted for o in hits):
            result.trusted.add(f"phrase:{key}")
        elif hits:
            result.untrusted[f"phrase:{key}"] = _written_in(hits)
        else:
            result.generated.add(f"phrase:{key}")
    if not pieces and not phrases:
        sources = _written_in(o for o in observations if not o.label.trusted and _contains(o.text, whole)) \
            if 4 <= len(whole) <= 300 else set()
        if sources and not any(whole in o.text for o in trusted):
            result.untrusted["whole:" + whole] = sources
        else:
            result.generated.add("text:" + whole[:40])
    elif not result.untrusted and not result.generated:
        for part in rest:
            if not any(_contains(o.text, part) for o in trusted):
                result.generated.add("text:" + part[:40])
                break
    return False


def trace(value: Any, observations: Iterable[Observation]) -> Provenance:
    """Match a value against everything observed. Every string in a list or object has to be trusted for
    the value to be; an empty value holds nothing that could be untrusted."""
    observations = list(observations)
    result = Provenance(matched=_copied(to_text(value), observations))
    parts = [part for part in _strings(value, fields=False) if normalize(part)]
    result.whole_trusted = all([_origin(part, observations, result) for part in parts])
    # A key in groups reads like words that the model wrote. It is still the key, and as trusted as where it stands.
    own = {piece.casefold() for piece in (*result.trusted, *result.untrusted, *result.generated)}
    broken: dict[str, list[Observation]] = {}
    for observation, piece in result.matched:
        if piece.startswith(("key:", "account:", "number:")) and piece.casefold() not in own:
            broken.setdefault(piece, []).append(observation)
    for piece, holders in broken.items():
        if not any(holder.label.trusted for holder in holders):
            result.untrusted[piece] = _written_in(holders)
    return result


def recipients(value: Any) -> list[str]:
    """Email addresses and hosts in a value, for audience checks. What stands beside them is a receiver of its own, so that
    it cannot pass unnoticed next to a trusted one: a part of a list in which no address is recognised, and in a string with
    an email address every name, number or second "@host" beside it. A text without any address names nobody."""
    out: list[str] = []
    parts = [clean(part) for part in _strings(value, fields=False) if normalize(part)]
    for part in parts:
        found: list[str] = []
        for view, text in enumerate(dict.fromkeys((part, QUOTING.sub("", part)))):  # a shell joins 'a.example'.b.example
            whole, spans = text, []
            for match in URL.finditer(text):
                spans.append(match.span())
                found.append(_host(match.group().rstrip(".,;:!?")) or match.group())
            text = _blank(text, spans)
            mail = [match.span() for match in ADDRESS.finditer(text)]
            found += [match.group().casefold() for match in ADDRESS.finditer(text)]
            text = _blank(text, mail)
            for match in [*DOMAIN.finditer(text), *IPV4.finditer(text)]:
                host = match.group().casefold()
                if not (" " in part and host.rpartition(".")[2] in FILE_ENDINGS):
                    spans.append(match.span())
                    found.append(host)
            if not view and (mail or spans):
                found += _beside(whole, [*spans, *mail], bool(mail))
        if not found and (len(parts) > 1 or not re.search(r"\s", part.strip())):
            found.append(normalize(part)[:80])
        out += found
    return list(dict.fromkeys(out))


def _beside(text: str, spans: list[tuple[int, int]], listed: bool) -> list[str]:
    """The receivers in a text beside the addresses and hosts at ``spans``. A text with an email address is ``listed``: it
    names receivers, and each thing beside the address is one. Any other text is a list when each part between its commas
    is a host or one word, and else a command or a sentence, in which only the hosts count."""
    if "<" in text and len(text) <= 2000:
        text = DISPLAY_NAME.sub(lambda name: " " * (len(name.group()) - 1) + "<", text)
    rest, taken, last = [], [], 0
    for start, end in sorted(spans):
        end = PATH_BEHIND.match(text, end).end()  # type: ignore[union-attr]
        if end > last:
            rest += [text[last:max(start, last)], " " * (end - max(start, last))]
            taken.append((max(start, last), end))
            last = end
    left, names, at, host = "".join(rest) + text[last:], [], 0, 0
    for cut in [*BESIDE.finditer(left), None]:
        stop = cut.start() if cut else len(left)
        name = normalize(MAILTO.sub("", left[at:stop]).strip(AROUND))[:80]
        while host < len(taken) and taken[host][1] <= at:
            host += 1
        if not listed and name and (re.search(r"\s", name) or (host < len(taken) and taken[host][0] < stop)):
            return []  # several words, or a word beside a host: a command or a sentence
        names.append(name)
        at = cut.end() if cut else stop
    return [name for name in names if name]


TELLING = ("email", "handle", "account", "url", "key", "number", "host", "path", "whole", "phrase")


def telling(pieces: Iterable[str]) -> list[str]:
    """Matched pieces, the ones that say most to a person first."""
    return sorted(pieces, key=lambda piece: (TELLING.index(piece.partition(":")[0]), piece))


def holds(observation: Observation, piece: str) -> bool:
    """Whether a matched piece stands in something observed."""
    kind, _, text = piece.partition(":")
    if kind == "phrase":
        return int(text) in observation.shingles
    return text in observation.text if kind == "whole" else piece.casefold() in observation.folded


def _phrase(key: str, value: str) -> str:
    """The words in a value that a phrase stands for, which is known by their hash alone."""
    for view in views(value):
        plain = normalize(view)
        words, dense = WORD.findall(plain), "".join(UNSPACED.findall(plain))
        runs = [" ".join(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)]
        runs += [dense[i:i + UNSPACED_SHINGLE] for i in range(len(dense) - UNSPACED_SHINGLE + 1)]
        if found := next((run for run in runs if str(_stable(run)) == key), ""):
            return found
    return ""


def _spot(piece: str, text: str) -> tuple[str, int, int] | None:
    """Where a text holds a piece: the text as it reads there, the start and the end."""
    kind, _, wanted = piece.partition(":")
    if kind not in ("phrase", "whole"):
        return next(((view, start, end) for view in views(text) for other, start, end in _scan(view)
                     if other.casefold() == piece.casefold()), None)
    words = WORD.findall(wanted)
    pattern = re.compile(r"[\W_]+".join(map(re.escape, words)) if words else re.escape(wanted), re.I)
    for view in (*views(text), *map(normalize, views(text))):
        if found := pattern.search(view):
            return view, *found.span()
    return None


def excerpt(text: str, start: int = 0, end: int = 60, around: int = 60) -> str:
    """A place in a text with whole words around it, on one line."""
    end = min(end, start + 2 * around)
    first, last = max(0, start - around), min(len(text), end + around)
    while 0 < first < start and not text[first - 1].isspace():
        first += 1
    while end < last < len(text) and not text[last].isspace():
        last -= 1
    before, after = "\u2026 " if first else "", " \u2026" if last < len(text) else ""
    return before + " ".join(text[first:last].split()) + after


def cite(piece: str, value: str, text: str) -> tuple[str, str]:
    """What of a value a matched piece is, and the place in a text that says the same."""
    if piece.startswith("phrase:"):
        piece = f"phrase:{_phrase(piece[7:], value)}"
    here, there = _spot(piece, value), _spot(piece, text)
    return here[0][here[1]:here[2]] if here else piece.partition(":")[2], excerpt(*there) if there else excerpt(clean(text))


def describe(piece: str) -> str:
    kind, _, text = piece.partition(":")
    if kind == "phrase":
        return "a phrase"
    if kind == "whole":
        return f"the whole value {text[:60]!r}"
    return f"{kind} {text[:60]}"
