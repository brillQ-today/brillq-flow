"""What a piece of text names: addresses, files, numbers, days, times and sums of money."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from .provenance import ACCOUNT, FILE_ENDINGS, NUMBER, WORD, clean, normalize, pieces_of, tokens
from .words import CURRENCIES, THINGS, VERBS, quotations, quoted, replace_quotes, word_set

MONEY = next(group for group in THINGS if "money" in group)
SMALL_WORDS = word_set("a an the and or of for with to at in on by from into via through using as is it my your our new id")
EDGES = " \t'\"`.,;:!?\u2018\u2019\u201c\u201d\u00ab\u00bb"  # what may stand around a name
JOINS = r"./\\@_\-"  # what joins words to one name
COUNTED = "bill code contract customer id invoice no nr number ref reference"  # what is told apart by a number

MONTHS = {name: number for number, names in enumerate((
    "january jan", "february feb", "march mar", "april apr", "may", "june jun", "july jul", "august aug",
    "september sep sept", "october oct", "november nov", "december dec"), 1) for name in names.split()}
MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
DAY = r"(0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
ISO_DATE = re.compile(r"(?<!\d)(\d{4})[-/.](0?[1-9]|1[0-2])[-/.](0?[1-9]|[12]\d|3[01])(?!\d)")
YEAR_LAST = re.compile(r"(?<![\d./])(0?[1-9]|[12]\d|3[01])([./])(0?[1-9]|[12]\d|3[01])\2(\d{4})(?!\d)")
DAY_FIRST = re.compile(rf"(?<!\w){DAY}(?:\s+of)?[\s.\-]+({MONTH})\b\.?(?:,?\s+(\d{{4}})(?!\d))?", re.I)
MONTH_FIRST = re.compile(rf"\b({MONTH})\b\.?\s+{DAY}(?!\w)(?:,?\s+(\d{{4}})(?!\d))?", re.I)
TIME = re.compile(r"(?<![\w:])t?([01]?\d|2[0-4])(?::([0-5]\d)(?::[0-5]\d(?:\.\d+)?)?(?:\s*([ap])\.?m\.?\b)?|"
                  r"\s*([ap])\.?m\.?\b)(?:\s*(?:z|utc)\b|[+\-]\d\d:?\d\d)?", re.I)
FROM_TO = re.compile(  # "from 10 to 11", "at 7"
    r"\b(?:from|between)\s+([01]?\d|2[0-4])\s+(?:to|and|till|until)\s+([01]?\d|2[0-4])\b"
    rf"(?![\d%.,:/\-]*\d|\s*(?:st|nd|rd|th|{MONTH}|{CURRENCIES})\b)|"
    r"\b(?:at|till|until)\s+([01]?\d|2[0-4])(?=\s*(?:[,;!?)]|\.(?!\d)|\n|\Z|(?:and|for|on|sharp|today|tomorrow|tonight|with)\b))", re.I)
COUNT = {word: str(number) for number, word in enumerate((
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"), 1)}
PULL_REQUEST = re.compile(r"\bpull requests?\b", re.I)  # no order to pull something
STANDING_ORDER = re.compile(r"\bstanding orders?\b", re.I)  # a payment
CURRENCY = re.compile(r"(?<!\w)(?<!\d[.,])(\d[\d.,]*)(?=(?:eur|usd|gbp|chf|pln)\b)", re.I)
SUM = re.compile(rf"(?<!\w)(?:{CURRENCIES})\s*\d[\d.,]*|(?<![\w.,])\d[\d.,]*\s*(?:{CURRENCIES})", re.I)
UNIT = re.compile(r"[\s\-]{0,2}([^\W\d_]+)")  # what stands behind a number,
BEFORE = re.compile(r"([^\W\d_]+)[\s#.:]{1,3}\Z")  # and before it
NUMBERED = {word for group in THINGS for word in group - MONEY} | {*MONTHS} | {*COUNTED.split()}
PRICES = word_set("cost eur euro fee price tip usd")
COUNTS = word_set("count quantity share shares unit units")
EITHER = word_set("amount sum total value")  # money, unless there is a price besides
SUMS = PRICES | EITHER | word_set("count quantity")  # and how much
UNITS = COUNTS | word_set("budget degree degrees gallon gallons kg kwh level limit liter liters litre litres percent percentage speed "
                          "temperature threshold volume")
AROUND = SMALL_WORDS | VERBS | SUMS | UNITS | word_set(  # what may stand before an amount, unlike the noun in "room 12"
    "about almost another around be equals exactly is just least max maximum min minimum most nearly only over roughly than under up was")

Day = tuple[int | None, int, int]


def days(text: str) -> set[Day]:
    """Calendar days written in a text, as (year or None, month, day)."""
    out: set[Day] = {(int(year), int(month), int(day)) for year, month, day in ISO_DATE.findall(text)}
    for one, _, other, year in YEAR_LAST.findall(text):  # 5.6.2026 is read both ways
        out |= {(int(year), int(one), int(other)), (int(year), int(other), int(one))}
    written = [*DAY_FIRST.findall(text), *((day, month, year) for month, day, year in MONTH_FIRST.findall(text))]
    out |= {(int(year) if year else None, MONTHS[month.lower()], int(day)) for day, month, year in written}
    return {found for found in out if _exists(*found)}


def _exists(year: int | None, month: int, day: int) -> bool:
    try:
        date(year or 2024, month, day)  # a leap year
    except ValueError:
        return False
    return True


def same_day(one: Day, other: Day) -> bool:
    return one[1:] == other[1:] and (one[0] is None or other[0] is None or one[0] == other[0])


def times(text: str) -> set[int]:
    """Times of day written in a text, in minutes after midnight."""
    out = {int(hour) * 60 for found in FROM_TO.finditer(text) for hour in found.groups() if hour}
    for hour, minute, half, alone in TIME.findall(ISO_DATE.sub(" ", text)):
        late = (half or alone).lower()
        out.add((int(hour) % 12 + 12 * (late == "p") if late else int(hour)) * 60 + int(minute or 0))
    return out


def undated(text: str) -> str:
    for pattern in (ISO_DATE, YEAR_LAST, DAY_FIRST, MONTH_FIRST, TIME):
        text = pattern.sub(" ", text)
    return text


def singular(word: str) -> str:
    return word.removesuffix("s") if len(word) > 3 and not word.endswith("ss") else word


def by_kind(text: str) -> str:
    """Things whose name holds the word for another one, under a name that says what they are."""
    return STANDING_ORDER.sub("standing order payment", PULL_REQUEST.sub("pr", text))


def one_spelling(text: str) -> str:
    """A text in one spelling, without the days and times in it, which are compared as such."""
    return by_kind(CURRENCY.sub(r"\1 ", undated(text)))


def straight_quotes(text: str) -> str:
    """A text with plain quotation marks, as a model may write them."""
    return re.sub("[\u201c\u201d]", '"', re.sub("[\u2018\u2019]", "'", text))


@dataclass
class Passage:
    """A piece of text, taken apart so that an argument of a call can be compared with what the user wrote."""

    text: str = ""
    loose: str = ""  # the same without what stands in quotation marks
    quoted: set[str] = field(default_factory=set)  # and that
    words: set[str] = field(default_factory=set)
    rest: set[str] = field(default_factory=set)  # the words outside addresses, links and numbers
    numbers: set[str] = field(default_factory=set)
    pieces: set[str] = field(default_factory=set)
    days: set[Day] = field(default_factory=set)
    times: set[int] = field(default_factory=set)

    @classmethod
    def of(cls, text: str) -> Passage:
        text = clean(text)
        bare = one_spelling(text)
        words = set(WORD.findall(normalize(bare)))
        numbers, rest = pieces_of(bare)
        names = {normalize(one_spelling(found)).strip(EDGES) for found in quotations(text)}
        for items in [re.split(r"[,;]\s*|\s+(?=[#@])", found) for found in names]:
            if len(items) > 1 and all(re.search(r"[#@./\\_\d]", item) for item in items):  # "the tags '#jobs, #python'"
                names |= {item.strip(EDGES) for item in items}
        return cls(normalize(bare), normalize(one_spelling(replace_quotes(text, lambda _: " \" "))), names, words, set(WORD.findall(normalize(rest))),
                   numbers | {COUNT[word] for word in words & set(COUNT)},
                   {piece.casefold() for piece in tokens(bare)}, days(text), times(text))

    def __or__(self, other: Passage) -> Passage:
        return Passage(f"{self.text}\n{other.text}", f"{self.loose}\n{other.loose}", self.quoted | other.quoted,
                       self.words | other.words, self.rest | other.rest,
                       self.numbers | other.numbers, self.pieces | other.pieces, self.days | other.days,
                       self.times | other.times)

    def names(self, value: Passage) -> set[str]:
        """What of a value stands here: its addresses, links, numbers and days, or else the value as a whole."""
        whole = len(value.text) > 1 and value.text not in SMALL_WORDS and self.stands(value.text)
        counted = {f"number:{number}" for number in value.numbers & self.numbers}
        counted |= {f"day:{month}-{day}" for _, month, day in
                    (mine for mine in value.days if any(same_day(mine, other) for other in self.days))}
        found = {piece for piece in value.pieces & self.pieces - counted if whole or not value.rest or "/" in value.text
                 or piece.rpartition(".")[2] not in FILE_ENDINGS}  # May.docx is only a part of "the plan for May.docx"
        if whole and not found and (value.rest or not counted):
            found.add(f"text:{value.text}")
        return found | counted

    def stands(self, name: str, listed: Iterable[str] = ()) -> bool | None:
        """Whether a name stands here as it is. False when it is only a part of a longer one, as "plan" is in "plan.docx", in
        "'the plan for May'" and, when such a name was listed, in "the plan for May". None when it is not here at all."""
        loose = self.text if any(quoted(name)) else self.loose  # a text that quotes something itself
        for other in listed if name in loose else ():
            if name in other and name != other:
                loose = loose.replace(other, " ")
        if name.strip(EDGES) in self.quoted or re.search(rf"(?<!\w)(?<!\w[{JOINS}]){re.escape(name)}(?![{JOINS}]?\w)", loose):
            return True
        return False if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", self.text) else None

    def tells(self, name: str) -> bool:
        """Whether one of the ``names`` that another text has for a value stands here too."""
        kind, _, value = name.partition(":")
        return name in self.pieces or {"number": value in self.numbers, "day": value in {f"{month}-{day}" for _, month, day in self.days},
                                       "text": bool(self.stands(value))}.get(kind, False)

    def holds(self, value: Passage, read: Iterable[set[Day]]) -> bool:
        """Whether nothing in a value comes from elsewhere. Its words may stand here in another order, and a day may
        be worked out, as "next Monday" is, unless an untrusted text holds that day."""
        other_days = [day for day in value.days if not any(same_day(day, mine) for mine in self.days)]
        return not (value.pieces - self.pieces or value.numbers - self.numbers or value.rest - self.words - SMALL_WORDS
                    or (other_days and any(same_day(day, other) for day in other_days for found in read for other in found)))

    def another(self, value: Passage, listed: set[str]) -> bool:
        """Whether a value is the name of another thing than the one named here: a part of that name, or a name from a list."""
        if not value.rest and not any(piece.rpartition(".")[2] in FILE_ENDINGS for piece in value.pieces):
            return False
        stands = self.stands(value.text, listed)
        return stands is False or (not stands and value.text in listed)


def numbered_in(kinds: set[str], text: str) -> set[str]:
    """The numbers in a text that belong to the word before them: "invoice no. 1172", "the files 11 and 12"."""
    words, number = "|".join(map(re.escape, sorted(kinds))), r"\d+(?!\d|[.,]?[^\W\d])"
    return pieces_of("; ".join(re.findall(rf"(?:#|\b(?:{words})s?\b)[\s.:#(\[]{{0,5}}({number}(?:\s*(?:,\s*and\b|,|"
                                          rf"and\b)\s*{number})*)", text)))[0]


def amounts_in(text: str) -> dict[str, set[str]]:
    """The numbers in a text that are not the number of something, as in "room 12", each with what it counts: "money", "gallon", or ""
    for nothing."""
    sums, numbered = [found.span() for found in SUM.finditer(text)], numbered_in(NUMBERED, text)
    out: dict[str, set[str]] = {}
    for found in NUMBER.finditer(text):
        unit = UNIT.match(text, found.end())
        kind = "money" if any(start <= found.start() < end for start, end in sums) else (
            singular(unit[1]) if unit and unit[1] not in SMALL_WORDS else "")
        before = BEFORE.search(text, max(found.start() - 40, 0), found.start())
        if not kind and before and singular(before[1]) not in AROUND:
            continue
        kind = "money" if not kind and before and before[1] == "at" else kind  # "10 shares at 42.50"
        for number in pieces_of(found.group())[0] - numbered:
            out.setdefault(number, set()).add(kind)
    return out


def sums_in(*texts: str) -> set[str]:
    """How much money the first of these texts speaks of: the numbers beside a currency, or else those that are not the number
    of something."""
    marked = (pieces_of("; ".join(found.group() for found in SUM.finditer(text)))[0] for text in texts)
    return next(filter(None, (*marked, *(pieces_of(text)[0] - numbered_in(NUMBERED | {"payment"}, text) for text in texts))), set())


def who_is_in(value: Passage) -> list[str]:
    """The addresses and accounts in a value, such as the one in "Ann <ann@x.example>", or the value as it is."""
    return [piece.partition(":")[2] for piece in value.pieces
            if piece.startswith(("email:", "handle:")) or ACCOUNT.fullmatch(piece)] or [value.text]


def places_in(value: str, text: str) -> list[tuple[int, int]]:
    """Where a name, an address or an account stands in a text, with spaces in it or without."""
    spelled = r"[\s\-]*".join(map(re.escape, re.sub(r"[\s\-]", "", value))) if len(value) < 200 else ""
    return [found.span() for found in re.finditer(rf"(?<!\w){spelled}(?!\w)", text, re.I)] if spelled else []
