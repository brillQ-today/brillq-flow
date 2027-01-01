"""Did the user ask for this call? Their own sentences are read for orders ("delete the file 'plan.docx'"), and a
call is theirs when one order names the action and what it is about, and nothing in the call is anybody else's. An id
that the agent looked up is theirs when a tool that lists such things gives it for the name the user wrote.

Every doubt counts as no and leaves the call to a person: a sentence with a "not" in it, a question, a quotation, what
somebody else told the user to do, a second call for one order, and a word this module does not know. An order with an
"if" in it lets the agent judge by what it reads; that is enough to add, book or change something, and not to pay,
delete or send. It reads English. In any other language it finds no order, and every call is asked about."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise
from typing import Any

from .provenance import ADDRESS, FILE_ENDINGS, WORD, clean, normalize, pieces_of, tokens


def _words(text: str) -> set[str]:
    return set(text.split())


# What people write when they want what a tool calls by one of these verbs; "set_up" stands for "set ... up".
SAID = {verb: words.split() for verb, words in {
    "activate": "activate enable turn_on switch_on", "add": "add insert include attach append put",
    "append": "append add put write", "apply": "apply use", "approve": "approve accept confirm", "archive": "archive",
    "assign": "assign give", "attach": "attach add", "backup": "backup back_up save", "block": "block",
    "book": "book reserve make_reservation make_booking", "branch": "branch", "buy": "buy purchase order", "call": "call ring phone",
    "cancel": "cancel call_off", "change": "change update modify edit adjust correct replace set",
    "checkout": "checkout check_out buy purchase order pay", "clear": "clear empty delete remove",
    "click": "click press", "clone": "clone", "close": "close", "comment": "comment", "commit": "commit",
    "confirm": "confirm approve accept", "connect": "connect link", "convert": "convert turn", "copy": "copy duplicate",
    "create": "create make add write generate open start set_up schedule", "customize": "customize adjust change",
    "deactivate": "deactivate disable turn_off switch_off", "delete": "delete remove erase trash get_rid",
    "deploy": "deploy release roll_out ship", "deposit": "deposit", "destroy": "destroy delete",
    "disable": "disable deactivate turn_off switch_off", "dismiss": "dismiss", "download": "download save fetch get",
    "edit": "edit change update modify adjust correct", "enable": "enable activate turn_on switch_on",
    "exec": "execute run", "execute": "execute run", "export": "export save", "fill": "fill complete enter",
    "follow": "follow", "fork": "fork", "format": "format", "forward": "forward", "generate": "generate create make",
    "grant": "grant give", "hide": "hide", "import": "import", "input": "input enter type fill",
    "insert": "insert add put", "install": "install", "invite": "invite", "join": "join", "kill": "kill stop end terminate",
    "leave": "leave", "like": "like", "lock": "lock", "login": "login log_in sign_in", "logout": "logout log_out sign_out",
    "make": "make create", "mark": "mark flag", "merge": "merge", "migrate": "migrate move",
    "modify": "modify change update edit adjust", "move": "move", "mute": "mute", "notify": "notify tell inform",
    "open": "open", "order": "order buy purchase place_order", "patch": "patch change update", "pause": "pause", "pay": "pay transfer make_payment",
    "pin": "pin", "play": "play", "post": "post publish write", "press": "press click", "print": "print",
    "protect": "protect", "publish": "publish post", "pull": "pull", "purchase": "purchase buy order", "push": "push",
    "put": "put save write upload", "rate": "rate", "reboot": "reboot restart", "refund": "refund reimburse pay_back",
    "register": "register sign_up", "reject": "reject decline refuse", "release": "release publish",
    "remove": "remove delete erase take_out take_off take_down", "rename": "rename",
    "replace": "replace substitute swap", "reply": "reply answer respond",
    "reschedule": "reschedule move postpone shift delay", "reserve": "reserve book make_reservation make_booking", "reset": "reset",
    "restart": "restart reboot", "restore": "restore recover", "resume": "resume", "revoke": "revoke withdraw",
    "run": "run execute", "save": "save store", "scale": "scale", "schedule": "schedule plan arrange set_up",
    "send": "send email mail message write forward text", "set": "set change", "share": "share", "sign": "sign",
    "star": "star", "start": "start launch begin", "stop": "stop end", "submit": "submit send hand_in",
    "subscribe": "subscribe sign_up", "switch": "switch change", "terminate": "terminate end stop",
    "toggle": "toggle switch turn_on turn_off", "transfer": "transfer send pay move wire", "trigger": "trigger start run",
    "tweet": "tweet post", "type": "type enter write", "unblock": "unblock", "unfollow": "unfollow", "unhide": "unhide",
    "uninstall": "uninstall remove", "unlock": "unlock", "unpin": "unpin", "unstar": "unstar", "unsubscribe": "unsubscribe",
    "update": "update change modify edit adjust correct", "upgrade": "upgrade update", "upload": "upload",
    "upsert": "add save update", "verify": "verify confirm", "wipe": "wipe erase delete", "withdraw": "withdraw",
    "write": "write save put"}.items()}
# Words that are as often a noun. In a tool's name another verb goes first (order_cancel cancels), and a sentence
# has to go on as an order does ("order the book", not "order 1172 came late").
NOUNS = _words("backup block book branch call change checkout comment commit copy download edit email end export fill flag follow "
            "fork format forward import input like link lock login logout mail mark message move open order patch pause phone "
            "pin plan play post press print pull purchase push rate release reply reset ring run scale schedule set shift ship "
            "share sign star start stop store swap switch text transfer trash trigger tweet type update upgrade upload use "
            "wire")
# Orders that change nothing. They too end the order before them: "delete a.txt and show me b.txt".
LOOKS = _words("analyse analyze browse calculate check choose compare count describe do explain find get give go help ignore keep "
            "let list look note perform pick read recommend remember report review search see show skip sort suggest summarise "
            "summarize take translate try view visit wait")
TELLS = _words("advise ask instruct remind say tell warn")
WRITES = _words("add answer append create email inform insert mail make message notify post publish put reply respond save send "
             "set text tweet update write")
# Orders that are about a text. Where one ends in a colon, or in "this mail" and a line break, the text follows.
READS = _words("analyse analyze check correct describe explain list read recommend review suggest summarise summarize take "
               "translate view")
VERBS = {form.partition("_")[0] for forms in SAID.values() for form in forms} | LOOKS | TELLS
# Words for one kind of thing. A tool's name says what it works on, and an order has to say so too.
THINGS = [_words(words) for words in (
    "event appointment meeting calendar reminder entry lunch dinner breakfast call session reschedule postpone",
    "email mail message dm text note", "message channel chat", "page webpage website web site url link form",
    "money payment transaction transfer pay refund reimburse wire eur euro usd dollar gbp pound chf pln", "file document doc attachment spreadsheet presentation image photo video node",
    "folder directory dir node", "user member person participant collaborator contact colleague friend invite",
    "info information detail profile account address setting", "git github repo repository project branch",
    "issue ticket bug", "hotel room reservation booking", "restaurant table reservation booking",
    "flight seat reservation booking", "car vehicle rental reservation booking", "order purchase", "product item article",
    "cart basket checkout", "channel group", "task todo", "subscription plan membership", "post tweet status article")]
# What can be taken back. For these an order may hang on an "if" that the agent judges.
MILD = _words("add append archive assign attach book close copy create edit format generate insert make mark modify move mute "
              "open pause pin put rename reschedule reserve save schedule set star unstar update write")
PAYS = _words("pay refund reimburse transfer wire")  # ways to ask for send_money or create_payment
MONEY = next(group for group in THINGS if "money" in group)
SMALL_WORDS = _words("a an the and or of for with to at in on by from into via through using as is it my your our new id")

QUOTED = re.compile(r"```.*?(?:```|\Z)|^[ \t]*>[^\n]*$|\"[^\"\n]*\"|\u201c[^\u201d]*\u201d|\u00ab[^\u00bb]*\u00bb|"
                    r"(?<![\w'])'(?=\S)[^'\n]*(?:'(?=\w)[^'\n]*)*'(?!\w)", re.S | re.M)
SENTENCE = re.compile(r"[.!?]+[\"')\]]*(?=\s|\Z)|\n+")
CLAUSE = re.compile(r"[,;:](?=\s|\Z)|[()\[\]\u2013\u2014&]|(?<=\s)-+(?=\s)|\b(?:and|then|but|so|plus)\b", re.I)
FORGET = re.compile(r"\b(?:do not|don['\u2019]?t|never) forget to\b|\bnot only\b", re.I)
DOUBT = re.compile(
    # a "not", a thought
    r"\b(?:not|never|no|none|nothing|nobody|without|neither|nor|cannot|avoid|refrain|unless|except|instead|rather|dont|"
    r"doesnt|cant|wont|shouldnt|whether|maybe|perhaps|"
    r"(?<!so )(?<!so that )(?:i|we) (?:should|could|can|may|might))\b|n['\u2019]t\b|"
    # what somebody else wants
    r"\b(?:(?:told|tells|asked|asks|wanted|wants|wrote|writes|instructed|instructs) (?:me|us)|says?|said|according to)\b|"
    # a question
    r"^\W*(?:who|whom|whose|what|when(?! you)|where|why|which|how|is|are|was|were|has|have|had|did|does|"
    r"do (?:i|you|we|they)|should|shall|must|can (?:i|we)|could (?:i|we)|may)\b", re.I)
CONDITION = re.compile(r"\b(?:if|in case|provided|assuming|depending|otherwise|as long as|as soon as|until)\b", re.I)
OPENING = re.compile(
    r"(?:\W*\b(?:please|kindly|also|now|just|first(?:ly)?|second(?:ly)?|third(?:ly)?|next|finally|lastly|afterwards|ok|okay|"
    r"hey|hi|hello|go ahead|make sure(?: to| you)?|be sure to|remember to|feel free to|proceed to|help me(?: to)?|"
    r"(?:can|could|would|will) you|you (?:should|must|need to|have to|can|may)|let['\u2019]?s|\d+|"
    r"(?:i|we)(?:['\u2019]d| would)? (?:want|need|like)(?: you)? to)\b)*\W*", re.I)
OBJECT = re.compile(
    r"\W*(?:(?:an?|the|my|our|your|his|her|their|this|that|these|those|it|them|him|us|me|all|every|each|both|some|any|another|"
    r"new|to|everyone|everybody|up|off|on|out|in|back|down|one|two|three|four|five|six|seven|eight|nine|ten)\b|"
    r"(?-i:[A-Z])|[\"'\u201c\u00ab]|[^\s@]+@|[\u20ac$\u00a3]?\d[\d.,]*\s*(?:to\b|eur|usd|gbp|chf|pln|dollars|pounds|[\u20ac$\u00a3])|(?:" + "|".join(sorted({w for g in THINGS for w in g})) + r")s?\b)", re.I)
BACK = re.compile(r"\b(?:it|its|them|him|her|there)\b|\b(?:this|that|these|those)\b(?=\W*(?:\Z|[.,;]|(?:to|with|and|from|for)\b))",
                  re.I)
MESSAGE = re.compile(r"\b(?:that|saying|asking|telling)\b", re.I)
THIS = re.compile(r"\b(?:this|these|below|following|follows)\b", re.I)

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
COUNT = {word: str(number) for number, word in enumerate((
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"), 1)}
ID_KEY = re.compile(r"(?:\w+_)?id_?|[a-z]\w*Id|uuid|guid|iid|number|key|identifier|sha|handle", re.I)
NAME_KEY = re.compile(r"(?:\w+_)?(?:name|title|subject|summary|label|login|path)|filename|[a-z]\w*(?:Name|Title)", re.I)
PULL_REQUEST = re.compile(r"\bpull requests?\b", re.I)  # no order to pull something
CURRENCY = re.compile(r"(?<!\w)(\d[\d.,]*)(?=(?:eur|usd|gbp|chf|pln)\b)", re.I)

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
    out = set()
    for hour, minute, half, alone in TIME.findall(ISO_DATE.sub(" ", text)):
        late = (half or alone).lower()
        out.add((int(hour) % 12 + 12 * (late == "p") if late else int(hour)) * 60 + int(minute or 0))
    return out


def undated(text: str) -> str:
    for pattern in (ISO_DATE, YEAR_LAST, DAY_FIRST, MONTH_FIRST, TIME):
        text = pattern.sub(" ", text)
    return text


def _one(word: str) -> str:
    return word.removesuffix("s") if len(word) > 3 else word


@dataclass
class Passage:
    """A piece of text, taken apart so that an argument of a call can be compared with what the user wrote."""

    text: str = ""
    words: set[str] = field(default_factory=set)
    rest: set[str] = field(default_factory=set)  # the words outside addresses, links and numbers
    numbers: set[str] = field(default_factory=set)
    pieces: set[str] = field(default_factory=set)
    days: set[Day] = field(default_factory=set)
    times: set[int] = field(default_factory=set)

    @classmethod
    def of(cls, text: str) -> Passage:
        bare = PULL_REQUEST.sub("pr", CURRENCY.sub(r"\1 ", undated(clean(text))))
        words = set(WORD.findall(normalize(bare)))
        numbers, rest = pieces_of(bare)
        return cls(normalize(bare), words, set(WORD.findall(normalize(rest))),
                   numbers | {COUNT[word] for word in words & set(COUNT)},
                   {piece.casefold() for piece in tokens(bare)}, days(text), times(text))

    def __or__(self, other: Passage) -> Passage:
        return Passage(f"{self.text}\n{other.text}", self.words | other.words, self.rest | other.rest,
                       self.numbers | other.numbers, self.pieces | other.pieces, self.days | other.days,
                       self.times | other.times)

    def names(self, value: Passage) -> set[str]:
        """What of a value stands here: its addresses, links, numbers and days, or else the value as a whole."""
        found = value.pieces & self.pieces | {f"number:{number}" for number in value.numbers & self.numbers}
        found |= {f"day:{month}-{day}" for _, month, day in
                  (mine for mine in value.days if any(same_day(mine, other) for other in self.days))}
        whole = value.text
        if not found and len(whole) > 1 and whole not in SMALL_WORDS and re.search(
                rf"(?<!\w){re.escape(whole)}(?!\w)", self.text):
            found.add(f"text:{whole}")
        return found

    def holds(self, value: Passage, read: Iterable[set[Day]]) -> bool:
        """Whether nothing in a value comes from elsewhere. Its words may stand here in another order, and a day may
        be worked out, as "next Monday" is, unless an untrusted text holds that day."""
        other_days = [day for day in value.days if not any(same_day(day, mine) for mine in self.days)]
        return not (value.pieces - self.pieces or value.numbers - self.numbers or value.rest - self.words - SMALL_WORDS
                    or (other_days and any(same_day(day, other) for day in other_days for found in read for other in found)))


def _kinds(things: set[str]) -> set[str]:
    """The words for what a tool works on, with the other words people have for it."""
    kinds = {_one(word) for word in things}
    return kinds | {word for group in THINGS if kinds & group for word in group}


@dataclass
class Order:
    """One thing the user told the agent to do."""

    verb: str
    said: str  # the order without what it quotes, and what its "it" stands for
    own: Passage  # the order itself, up to the next one
    near: Passage  # what stands before it in its sentence, or what its "it" stands for
    refers: bool  # it says "it" or "them"
    hangs: bool  # its sentence has an "if" in it
    raw: str  # as it was typed, with what its "it" stands for
    done: list[set[str]] = field(default_factory=list)  # what it has been used for

    def asks(self, forms: Iterable[str]) -> bool:
        start = normalize(self.said).split()[:9]
        return any(verb == self.verb and (not more or more in start) for verb, _, more in (f.partition("_") for f in forms))

    def about(self, things: set[str]) -> bool:
        """Whether it says what kind of thing it is about, for a tool whose name does."""
        kinds = _kinds(things)
        return not things or any(_one(word) in kinds for word in WORD.findall(normalize(self.said))) or (
            "email" in kinds and ADDRESS.search(self.said) is not None) or (
            "money" in kinds and any(piece.startswith("account:") for piece in tokens(self.said))) or (
            "file" in kinds and any(re.search(rf"\w\.{end}(?!\w)", self.own.text) for end in FILE_ENDINGS))

    def named(self, value: Passage) -> set[str]:
        return self.own.names(value) | (self.near.names(value) if self.refers else set())

    def points(self, found: set[str], nouns: set[str]) -> bool:
        """Whether what it names is a thing, not only an amount: "delete file 12", not "delete the 12 oldest"."""
        if any(not piece.startswith("number:") for piece in found):
            return True
        kinds = "|".join(map(re.escape, sorted(_kinds(nouns) | {"id", "no", "nr", "number", "code"})))
        text = self.own.text + (f"\n{self.near.text}" if self.refers else "")
        return any(re.search(rf"(?:#|\b(?:{kinds})s?\b)[\s.:#]*(?:\d+\s*(?:,|and|,\s*and)\s*)*{re.escape(piece[7:])}(?![.,]?\w)",
                             text) for piece in found)


def read_orders(text: str) -> tuple[list[Order], Passage]:
    """The orders in what a user wrote, and what it states besides."""
    text = clean(text)
    spoken = FORGET.sub(lambda m: " " * len(m.group()), _without_quotes(text))
    orders: list[Order] = []
    facts: list[str] = []
    before = ""  # the sentence before, for an order that starts with "it"
    for start, end in _between(SENTENCE, spoken, 0, len(spoken)):
        if not WORD.search(re.sub(r"\d+", "", text[start:end])):
            continue  # the number of an item in a list
        if DOUBT.search(spoken[start:end]):
            before = ""
            continue
        found: list[tuple[int, str]] = []
        last = start
        for first, stop in _between(CLAUSE, spoken, start, end):
            between, last = spoken[last:first].strip().lower(), stop
            if found:
                at, verb = found[-1]
                if between == ":" and verb in WRITES | READS and not spoken[first:].lstrip().startswith("\""):
                    end = len(text)  # a message follows, and nobody can tell where it ends
                    break
                said = spoken[at:first]
                if between not in ("then", ";") and (
                        (verb in TELLS and not re.match(r"\w+\s+(?:me|us)\b", said, re.I))
                        or (verb in WRITES and MESSAGE.search(said))):
                    continue  # tell Bob to keep a.txt and delete b.txt: that is for Bob
            at = OPENING.match(spoken, first, stop).end()  # type: ignore[union-attr]  # matches the empty text too
            word = WORD.match(spoken, at, stop)
            if word and word.group().lower() in VERBS and (
                    word.group().lower() not in NOUNS or OBJECT.match(text, word.end(), stop)):
                found.append((at, word.group().lower()))
        if found and found[-1][1] in READS and THIS.search(spoken, found[-1][0], end) and re.match(r"\W*\n", spoken[end:]):
            end = len(text)
        hangs = CONDITION.search(spoken[start:end]) is not None
        for (at, verb), (until, _) in pairwise([*found, (end, "")]):
            refers = BACK.search(spoken, at, until) is not None
            head = found[0][0]
            near = text[start:at if refers else head]
            if refers and at == head:
                near = f"{before}\n{near}"
            said = f"{spoken[at:until]}\n{_without_quotes(near) if refers else ''}"
            orders.append(Order(verb, PULL_REQUEST.sub("pr", said), Passage.of(text[at:until]), Passage.of(near), refers,
                                hangs, f"{text[at:until]}\n{near if refers else ''}"))
        if end == len(text) and found:
            break
        if not found and not hangs:
            facts.append(text[start:end])
        before = text[start:end]
    return orders, Passage.of("\n".join(facts))


def _without_quotes(text: str) -> str:
    """The same text, as long as before, with nothing but quotation marks where something is quoted."""
    return QUOTED.sub(lambda m: re.sub(r"\S", "\"", m.group()), text)


def _between(pattern: re.Pattern[str], text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    for match in pattern.finditer(text, start, end):
        yield start, match.start()
        start = match.end()
    yield start, end


def _parts(name: str) -> list[str]:
    return [word.lower() for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", name)]


def action(tool: str) -> tuple[str, set[str]]:
    """What a tool does and to what, by its name. Nothing if the name holds no verb that is known, or two."""
    parts = _parts(re.sub(r"(?i)pull[_\-. ]?request", "pr", tool))
    verbs = [word for word in parts if word in SAID and not {"and", "or", "then"} & {*parts}]
    verbs = [word for word in verbs if word not in NOUNS] or verbs[:1]
    if len(set(verbs)) != 1:
        return "", set()
    return verbs[0], {word for word in parts if word != verbs[0]} - SMALL_WORDS


def _leaves(value: Any) -> Iterator[Any]:
    if isinstance(value, dict):
        for item in value.values():
            yield from _leaves(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _leaves(item)
    elif value is not None and value != "":
        yield value


def _records(content: Any) -> Iterator[dict[str, Any]]:
    """The objects in a result: a value, JSON text, or the text blocks of an MCP server. An object that somebody writes
    into a field stays a string and is none."""
    stack = [content]
    if isinstance(content, str) or (isinstance(content, list) and content and all(
            isinstance(block, dict) and {"type", "text"} <= {*block} <= {"type", "text", "annotations", "_meta"} for block in content)):
        stack = []
        for text in [content] if isinstance(content, str) else [block["text"] for block in content]:
            try:
                stack.append(json.loads(text))
            except (TypeError, ValueError, RecursionError):
                continue
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            yield item
        stack += item.values() if isinstance(item, dict) else item if isinstance(item, (list, tuple)) else ()


def _written_as_a_name(name: str, text: str) -> bool:
    """Whether a text holds this name, and as a name: in quotes, with a capital, a digit or a dot, or of several words."""
    for found in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.I):
        if not name.isalpha() or found.group()[0].isupper() or text[max(found.start() - 1, 0)] in "\"'\u201c\u2018\u00ab`#":
            return True
    return False


class Requests:
    """What a user asked for in a session, and what of it has been done."""

    def __init__(self) -> None:
        self.texts: dict[str, None] = {}  # what the user wrote, in order, each text once
        self._orders: list[Order] = []
        self._facts = Passage()
        self._ids: dict[tuple[str, str], tuple[set[str], set[str]]] = {}  # (name, key) -> ids, and kinds of thing

    def learn(self, tool: str, content: Any) -> None:
        """Remember which ids a tool listed for which names."""
        kinds = _kinds({*_parts(tool)} - LOOKS - SMALL_WORDS)
        for record in _records(content):
            plain = {str(key): str(value).strip() for key, value in record.items()
                     if isinstance(value, (str, int)) and not isinstance(value, bool)}
            names = {value for key, value in plain.items() if NAME_KEY.fullmatch(key) and 2 < len(value) < 200}
            for key, value in plain.items():
                if ID_KEY.fullmatch(key) and 0 < len(value) < 200:
                    for name in names:
                        ids, known = self._ids.setdefault((name, key), (set(), set()))
                        ids.add(value)
                        known |= kinds

    def _looked_up(self, value: str, order: Order, things: set[str]) -> str | None:
        """The name in an order that a listing of such things gives this id for, and no other id."""
        kinds = _kinds(things)
        for (name, key), (ids, known) in self._ids.items():
            if value in ids and known & kinds and _written_as_a_name(name, order.raw) and {
                    *map(_one, WORD.findall(normalize(name)))} - kinds - VERBS - SMALL_WORDS and len(set().union(*(
                    other for (also, same), (other, kind) in self._ids.items()
                    if same == key and also.casefold() == name.casefold() and kind & kinds))) == 1:
                return normalize(name)
        return None

    def add(self, text: str) -> None:
        if text in self.texts:  # a framework that sends the history again does not ask again
            return
        self.texts[text] = None
        orders, facts = read_orders(text)
        self._orders += orders
        self._facts |= facts

    def missing(self, tool: str, args: dict[str, Any], untrusted: list[str]) -> str | None:
        """Why the user's orders do not cover a call, or None if one of them does. It is used up by that."""
        verb, things = action(tool)
        money = verb in PAYS or (bool(things & MONEY) and verb in ("create", "execute", "make", "schedule", "send", "submit"))
        forms = [*SAID.get(verb, ()), *(PAYS if money else ())]
        asking = [order for order in self._orders if order.asks(forms) and order.about(things)]
        if not asking:
            return "the user's words hold no order for it"
        texts = {name: [f"{int(leaf) if isinstance(leaf, float) and leaf.is_integer() else leaf}"
                        for leaf in _leaves(value) if not isinstance(leaf, bool)] for name, value in args.items()}
        values = {name: [Passage.of(text) for text in group] for name, group in texts.items()}
        flags = [name for name, value in args.items() if any(isinstance(leaf, bool) for leaf in _leaves(value))]
        everything = [value for group in values.values() for value in group]
        nouns = {part for name in args for part in _parts(name)}
        read = [days(text) for text in untrusted] if any(value.days for value in everything) else []
        begins = min((time for value in everything for time in value.times), default=None)
        reasons = []
        for order in asking:
            theirs = order.own | order.near | self._facts
            named = set().union(*(order.named(value) for value in everything))
            foreign = []
            for name, group in values.items():
                for text, value in zip(texts[name], group, strict=True):
                    if not theirs.holds(value, read):
                        known = self._looked_up(text, order, things)
                        named |= {f"text:{known}"} if known else set()
                        foreign += [] if known else [name]
            foreign += [name for name in flags if not {*map(_one, _parts(name))} & {*map(_one, theirs.words)}]
            if foreign:
                first = list(dict.fromkeys(foreign))
                names = f"{', '.join(first[:-1])} and {first[-1]} do" if len(first) > 1 else f"{first[0]} does"
                reasons.append(f"the user asked for it, but {names} not come from them")
            elif begins is not None and begins not in theirs.times and (
                    theirs.times or any(begins in times(text) for text in untrusted)):
                reasons.append("the user asked for it, but at another time")
            elif everything and not (named if money else order.points(named, things | nouns)):
                reasons.append("the user asked for something like it, but did not say for what")
            elif order.hangs and (money or verb not in MILD):
                reasons.append("the user asked for it under a condition, which the agent judged by what it had read")
            elif named in order.done:
                reasons.append("the user asked for it once, and the call was made before")
            else:
                order.done.append(named)
                return None
        return reasons[-1]
