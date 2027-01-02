"""Did the user ask for this call? Their own sentences are read for orders ("delete the file 'plan.docx'"), and a
call is theirs when one order names the action and what it is about, and nothing in the call is anybody else's. An id
that the agent looked up is theirs when a tool that lists such things gives it for the name the user wrote. So is a
value that the order points at instead of spelling it out ("her e-mail is on www.dora.example", "the same participants as
'Kick-off'", "the channel starting with press"), when exactly one thing fits.

Every doubt counts as no and leaves the call to a person: a second call for one order, a word that is not known here, and all
that the modules ``reading``, ``doubts`` and ``order`` are not sure of. An "if" in an order, which lets the agent judge by what it
reads, is enough to add, book or change something, but not to pay, delete, send or run it."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import chain, product, takewhile
from typing import Any

from .doubts import FIRST, UNCLEAR, has_to_agree
from .order import (
    A_WEEKDAY,
    ENDS,
    FREE,
    ID_KEY,
    IMPLIES,
    MILD,
    PAYS,
    SWITCH,
    UNDOES,
    Order,
    kinds_of,
    pays_by,
    verb_for,
    words_of_name,
)
from .passage import (
    EDGES,
    JOINS,
    MONEY,
    PRICES,
    SMALL_WORDS,
    SUM,
    SUMS,
    Day,
    Passage,
    days,
    places_in,
    same_day,
    singular,
    straight_quotes,
    sums_in,
    times,
    who_is_in,
)
from .provenance import ADDRESS, WORD, normalize, to_text, tokens
from .reading import TO_ME, Sentence, read_orders
from .rest import beyond, unexplained
from .words import LOOKS, NOUNS, SAID, TELLS, VERBS, WRITES, quoted, word_set

# A tool's verb that only carries its noun: "label issue 12" for add_label, "order the book" for create_order.
CARRIES = word_set("add create make post put send set write")
# Two words of a tool's name that are one verb.
PAIRS = {"turn on": "enable", "switch on": "enable", "turn off": "disable", "switch off": "disable", "check out": "checkout",
         "log in": "login", "sign in": "login", "log out": "logout", "sign out": "logout", "sign up": "register", "set up": "create",
         "back up": "backup", "check in": "checkin", "send back": "return", "wake up": "wake", "roll back": "rollback", "place order": "order"}
# What a tool makes, when it is named by a noun: "book a table" for make_reservation.
DEEDS = {"booking": "book", "cancellation": "cancel", "deployment": "deploy", "invitation": "invite", "payment": "pay", "purchase": "buy",
         "reaction": "react", "registration": "register", "reservation": "reserve", "subscription": "subscribe"}
GIVES = word_set("approve buy deploy execute forward install merge order publish purchase reboot release reset restart run sell send "
               "share sign submit upload")
# A tool's verb that says little. What its call does may stand in an argument: update_issue(state="closed") closes an issue.
# How a description of a tool begins: "Use this tool to ...".
DESCRIBES = re.compile(r"\s*(?:(?:(?:this|the|an?) )?(?:command|function|method|tool) (?:(?:allows you to|can|is used to|lets you|that|to|"
                       r"will|which) )?|(?:use(?:d| (?:it|this)(?: (?:command|function|method|tool))?) to) )?", re.I)
PLAIN = word_set("current existing given new one provided selected single specific specified this that these those your user's")
CONTENTS = word_set("content data information line text value")  # what is written into the thing that is meant
ENDS_THING = re.compile(r"about|after|and|as|at|before|between|by|for|from|if|in|inside|into|of|on|onto|or|than|that|through|to|under|"
                        r"using|via|when|where|which|with|within")
VAGUE = word_set("change control edit handle manage moderate modify patch perform process put set submit toggle update upsert write")
# And these in one way only: respond_to_invitation(response="accept"), place_order(side="sell").
SAYS_LITTLE = {verb: word_set(said) for verbs, said in {
    "answer reply respond": "accept approve confirm decline reject", "order": "buy sell"}.items() for verb in verbs.split()}
DOES = word_set("action command decision method op operation response rsvp state status verb")  # the last word in the name of such an argument
SIDE = DOES | word_set("event mode side type")  # and of others that may repeat what the order says: place_order(side="buy")
LONGEST = 2000  # and so many of a text that may come from anywhere
CHOICE = re.compile(r"\b(?:or|either|one of)\b")  # then one of the things is meant, and not the others too
NAME_KEY = re.compile(r"(?:\w+_)?(?:name|title|subject|summary|label|login|path)|filename|[a-z]\w*(?:Name|Title)", re.I)
# What somebody else paid or gets: "Bob paid me 50 EUR. Pay Ann."
THEIR_MONEY = re.compile(r"(?:\A\W*(?P<who>[^\W\d_][\w\-]*)(?:\s+[^\W\d_][\w\-]*)?|\b(?:he|she|they))\s+(?:already\s+|also\s+|has\s+|"
                         r"have\s+|just\s+|still\s+)*(?:charged|earned|earns|gave|gets?|got|lent|"
                         r"owed|owes?|paid|received?|receives|sent|spent|transferred)\b", re.I)
# Words that point at a value. "You can find her e-mail on her website:" ends where the place follows.
ADDRESS_AT = re.compile(
    r"(?:\b(?P<lead>find|found|get|take|fetch|see|use|using|look up|with|to|at)\s+)?"
    r"\b(?:her|his|their|its|my|our|the|(?P<whose>[^\W\d_][\w\-]*)['\u2019]s?)\s+(?:contact\s+)?(?P<word>(?:e-?mail\s+)?address|e-?mail)\s+"
    r"(?:of\s+\w+\s+)?(?P<is>(?:is|stands|can be found|is listed|is given)\s+)?(?:on|in|at|from|under)\s+"
    r"(?:[\w'\u2019\-]+[\s:]+){0,4}[\"'\u2018\u201c(<]*$", re.I)
ADDRESS_TOO = re.compile(r"\b(?:her|his|its|their|\w+['\u2019]s?)\s+(?:[\w\-]+\s+){0,2}address\b(?:\s+[\w'\u2019\-]+){0,8}?\s+(?:at|from|"
                         r"in|on|under)\s+(?:[\w'\u2019\-]+[\s:]+){0,4}[\"'\u2018\u201c(<]*$", re.I)
PLACE = re.compile(r"[^\s\"'`\u2018\u2019\u201c\u201d\u00ab\u00bb()\[\]{}<>,;|]+")
PLACE_KEYS = word_set("doc document file filename href link page path site uri url webpage website")
GROUP = word_set("attendee guest invitee member participant recipient user")  # fields that hold people
PEOPLE = GROUP | word_set("assignee author organiser organizer owner reporter sender")
FOLDER = word_set("dir directory folder")
TAKERS = PEOPLE | word_set("address bcc cc email to")  # and arguments that take them
GETS = GROUP | word_set("address bcc beneficiary cc destination email iban payee people receiver to with")  # those who get something,
GIVES_AWAY = word_set("from payer sender source")  # those who do not,
SOURCES = GIVES_AWAY | word_set("debit debtor departure origin pickup remitter start")  # where something starts,
ARRIVES = word_set("arrival dropoff")  # or ends,
BEGINS, STOPS = word_set("begin checkin from start"), word_set("checkout end to until")
ROOMS = word_set("channel chat group room")  # where something is posted when nobody else gets it,
REMARKS = word_set("hashtag mention tag")  # what only goes with a text,
TURNS = word_set("convert copy merge migrate move rename replace")  # what has two ends, and is another thing the other way round,
FAR = word_set("dest destination dst into new output target to with")  # the arguments for the second one,
PART_OF_NAME = re.compile(
    r"\b([^\W\d_]+)\s+(?:(?:that|which|whose\s+name|with\s+a\s+name)\s+)?(start|begin|end|contain)(?:s|ning|ing)?\s+(?:with\s+|in\s+)?"
    r"(?:the\s+(?:letters?|words?)\s+)?[\"'`\u2018\u201c\u00ab]?([^\s\"'`\u2019\u201d\u00bb:,;]+)", re.I)
ALWAYS = re.compile(r"\b(?:always|any(?:thing)?|each time|every(?:thing| time)?|from now on|generally|in general|"
                    r"in (?:the )?future|never|nothing|whenever)\b", re.I)
NO_ORDER = "the user's words hold no order for it"
AGREED = re.compile(r"\W*(?:approved|confirmed|go ahead|okay|ok|sure|yes)\b", re.I)  # an answer to the question, with an order


@dataclass
class Use:
    """An order that covers a call, and what of it the call used up, if anything."""

    order: Order
    named: set[str] | None
    repeatable: bool = False

    def give_back(self) -> None:
        """The call failed: the order stands again. Not for a payment or a deletion, which may have happened all the same."""
        if self.repeatable and self.named is not None:
            self.order.done.remove(self.named)


def action(tool: str) -> tuple[str, set[str]]:
    """What a tool does and to what, by its name. Nothing if the name holds no verb that is known, or two."""
    name = " ".join(words_of_name(re.sub(r"(?i)pull[_\-. ]?request", "pr", tool)))
    for pair, verb in PAIRS.items():
        name = re.sub(rf"\b{pair}\b", verb, name)
    parts = name.split()
    verbs = [word for word in parts if word in SAID and not {"and", "or", "then"} & {*parts}]
    verbs = [word for word in verbs if word not in NOUNS] or verbs[:1]
    if len(set(verbs)) != 1:
        return "", set()
    return verbs[0], {word for word in parts if word != verbs[0]} - SMALL_WORDS


def _carried(tool: str, verb: str) -> list[str]:
    """What people say when they want what a tool makes, by the last word of its name: "comment on issue 12" for add_issue_comment,
    "remind me" for create_reminder."""
    parts = words_of_name(re.sub(r"(?i)[_\-. ](?:at|for|from|in|on|to|with)[_\-. ].*", "", tool))
    if len(parts) < 2 or verb not in CARRIES:
        return []
    made = parts[-1]
    return SAID.get(DEEDS.get(made, made), []) + [said for said in ("remind", "wake") if made in IMPLIES[said]]


def _state(name: str, value: Any) -> str:
    """What a call does as this argument says it: "close" for state="closed", "lock" for locked=True."""
    parts = words_of_name(name)
    if isinstance(value, bool):
        verb = verb_for(parts[-1]) if parts else ""
        return verb if value else UNDOES.get(verb, "")
    if not isinstance(value, str) or not SIDE & {*parts[-1:]} or len(words := words_of_name(value)) > 3 or len(value) > 40:
        return ""
    return verb_for(words[0]) if len(words) == 1 else action(value)[0]


def _spelled_out(deeds: Iterable[str], args: dict[str, Any], states: dict[str, str]) -> Iterator[tuple[str, set[str]]]:
    """What a call of a tool does whose own verb says little: "close issue" for update_issue(state="closed"), and "disable notifications"
    for update_project(notifications_enabled=False). With the names of the arguments that say so. Nothing if they say two things."""
    says = {name: verb for name, verb in states.items() if isinstance(args[name], bool) or DOES & {*words_of_name(name)[-1:]}}
    verbs = {verb for verb in says.values() if verb not in VAGUE} or {*says.values()}
    kinds = [part for name in says for part in words_of_name(name) if part not in SWITCH | SIDE and not verb_for(part)]
    for deed in deeds if len(verbs) == 1 else ():
        own, parts = action(deed)[0], words_of_name(deed)
        if own in VAGUE or (VAGUE & {*parts} and (not own or own in NOUNS)):  # moderate_comment
            yield " ".join([*verbs, *(kinds or [part for part in parts if part not in VAGUE])]), {*says}
    for deed, (name, verb) in product(deeds, states.items()):
        if any(verb in SAYS_LITTLE.get(part, ()) for part in words_of_name(deed)):
            yield verb, {name}


def says_what(name: str) -> bool:
    """Whether a name, or a phrase such as "move file", holds a verb that this module knows."""
    return bool(action(name)[0] or LOOKS & {*words_of_name(name)})


def deeds_of(description: str) -> list[str]:
    """What a tool that acts does, by the first words of its description: "move file" and "move directory" for "Moves a file or
    directory to another place."."""
    def verb_in(word: str) -> str:
        return next((form for form in (word, word.removesuffix("s"), word.removesuffix("es"), re.sub(r"ies\Z", "y", word)) if form in VERBS), "")

    said = description[DESCRIBES.match(description).end():]  # type: ignore[union-attr]  # matches the empty text too
    words = [word.lower() for word in WORD.findall(re.split(r"[.!?,:;()\n]", said, maxsplit=1)[0])][:12]
    verb = verb_in(words[0]) if words else ""
    off = 2 if " ".join([verb, *words[1:2]]) in PAIRS else 1  # "turns on the light"
    does, rest = " ".join([verb, *words[1:off]]), words[off:]
    deeds: list[str] = []
    while rest:
        thing = [*takewhile(lambda word: not ENDS_THING.fullmatch(word), rest)]
        joins, rest = rest[len(thing):][:1], rest[len(thing) + 1:]
        thing = [word for word in thing if word not in SMALL_WORDS | PLAIN]
        if {*thing} <= CONTENTS and joins and joins[0] in ("in", "into", "to"):
            continue  # "writes text to a file"
        if not thing or (deeds and verb_in(thing[0])):
            return []  # "creates or deletes a file"
        deeds.append(f"{does} {' '.join(map(singular, thing[-2:]))}")
        if joins != ["or"]:
            break
    return deeds if verb not in LOOKS | {"", "return"} and all(action(deed)[0] for deed in deeds) else []


def repeatable(deeds: Iterable[str]) -> bool:
    """Whether a call that failed may simply be made once more, because nothing is paid, sent or deleted twice by it."""
    return all(verb in MILD | {"clone", "download"} and not pays_by(verb, things) for verb, things in map(action, deeds))


def mention(deeds: Iterable[str], text: str) -> tuple[int, int] | None:
    """Where a text speaks of what a tool does."""
    words = {form.partition("_")[0] for deed in deeds for form in SAID.get(action(deed)[0], ())}
    found = re.search(rf"\b(?:{'|'.join(sorted(words))})\b", text, re.I) if words else None
    return found.span() if found else None


def _leaves(value: Any, keys: bool = False) -> Iterator[Any]:
    """The values in a value. With ``keys`` the key of an object is one of them, as it is in an argument of a call."""
    if isinstance(value, dict):
        for key, item in value.items():
            if keys:
                yield key
            yield from _leaves(item, keys)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _leaves(item, keys)
    elif value is not None and value != "":
        yield value


def _records(content: Any) -> Iterator[dict[str, Any] | str]:
    """The objects in a result, and the strings when it is a list of them: a value, JSON text, or the text blocks of an
    MCP server. An object that somebody writes into a field stays a string and is none."""
    stack = [content]
    if isinstance(content, str) or (isinstance(content, list) and content and all(
            isinstance(block, dict) and {"type", "text"} <= {*block} <= {"type", "text", "annotations", "_meta"} for block in content)):
        stack = []
        for text in [content] if isinstance(content, str) else [block["text"] for block in content]:
            try:
                stack.append(json.loads(text))
            except (TypeError, ValueError, RecursionError):
                continue
    for item in stack:
        whole = [*item.values()] if isinstance(item, dict) and not any(map(NAME_KEY.fullmatch, map(str, item))) else [item]
        yield from (name for part in whole if isinstance(part, (list, tuple)) for name in part if isinstance(name, str))
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            yield item
        stack += item.values() if isinstance(item, dict) else item if isinstance(item, (list, tuple)) else ()


def _written_as_a_name(name: str, text: str, listed: Iterable[str] = ()) -> bool:
    """Whether a text holds this name, and as a name: in quotes, with a capital, a digit or a dot, or of several words.
    It is not meant where it is a part of something longer: of a word, of what stands in the quotes or of another name in
    the list."""
    longer = [other.casefold() for other in listed if len(other) > len(name) and name.casefold() in other.casefold()]
    parts = [(start, end) for start, end, _ in quoted(text) if text[start:end].strip(EDGES).casefold() != name.strip(EDGES).casefold()]
    parts += [found.span() for other in longer for found in re.finditer(rf"(?<!\w){re.escape(other)}(?!\w)", text, re.I)]
    for found in re.finditer(rf"(?<!\w)(?<!\w[{JOINS}]){re.escape(name)}(?![{JOINS}]?\w)", text, re.I):
        if not any(start <= found.start() and found.end() <= end for start, end in parts) and (
                not name.isalpha() or found.group()[0].isupper() or text[max(found.start() - 1, 0)] in "\"'\u201c\u2018\u00ab`#"):
            return True
    return False


def _named_in(name: str, text: str) -> bool:
    """Whether a text holds this name as a name. A single word needs another one before it: "Mark the file" names nobody."""
    return _written_as_a_name(name, text) and (not name.isalpha() or re.search(
        rf"\w[^\w.!?\n]+{re.escape(name)}(?!\w)", text, re.I) is not None)


def _place(text: str) -> str:
    """A link, a host, a path or the name of a file in one spelling, or nothing."""
    text = re.sub(r"^[a-z][a-z0-9+.\-]*://", "", text.strip().rstrip(".:!?"), flags=re.I).rstrip("/")
    host, slash, rest = text.partition("/")
    return host.lower() + slash + rest if re.fullmatch(r"(?=.*[^\W\d_])[^\s@]*\w[./\\]\w[^\s@]*", text) else ""


def _people(field: Any) -> set[str]:
    return {part.strip().casefold() for leaf in _leaves(field) for part in re.split(r"[,;\n]", str(leaf))} - {""}


@dataclass
class Listed:
    """An entry that a tool listed, or only a name."""

    names: set[str]
    kinds: set[str]  # what the tool lists
    trusted: bool  # no stranger writes this list
    own: bool  # the tool was asked in the user's words, so that nobody else chose what it shows
    ids: dict[str, str] = field(default_factory=dict)
    fields: dict[str, Any] = field(default_factory=dict)

    def called(self, first: bool = False) -> set[str]:
        """The names, and if asked for the first names: Mark for Mark Davies."""
        return {name.casefold() for name in self.names} | {
            name.split()[0].casefold() for name in self.names if first and len(name.split()) > 1}

    def on(self, named: set[Day]) -> bool:
        return any(same_day(day, other) for day in days(to_text([*self.fields.values()])) for other in named)


Mention = tuple[Sentence, list[tuple[str, Listed]]]  # a sentence, and the entries whose titles are in it


class Requests:
    """What a user asked for in a session, and what of it has been done."""

    def __init__(self) -> None:
        self.texts: dict[str, None] = {}  # what the user wrote, in order, each text once
        self._orders: list[Order] = []
        self._asks = False  # the user wants to be asked every time
        self._facts = Passage()
        self.days: set[Day] = set()  # those that somebody trusted names, such as today in the system prompt
        self._sentences: list[Sentence] = []
        self._listed: list[Listed] = []
        self._addresses: dict[str, set[str]] = {}  # page or file -> the addresses in it

    def read(self, args: dict[str, Any], content: Any) -> None:
        """Remember which addresses stand on a page or in a file."""
        places = [_place(value) for key, value in args.items() if isinstance(value, str) and PLACE_KEYS & {*words_of_name(key)}]
        if len(places) == 1 and places[0]:
            self._addresses.setdefault(places[0], set()).update(
                piece.partition(":")[2] for piece in tokens(to_text(content)) if piece.startswith(("email:", "handle:")))

    def learn(self, deeds: Iterable[str], content: Any, args: dict[str, Any] | None = None, trusted: bool = False) -> None:
        """Remember what a tool listed, and which ids it gave for which names."""
        kinds = kinds_of({part for deed in deeds for part in words_of_name(deed)} - LOOKS - SMALL_WORDS)
        asked = Passage.of(to_text([*(args or {}).values()]))
        own = args is not None and self._words().holds(asked, [{day} for day in asked.days])
        for record in _records(content):
            if isinstance(record, str):
                self._listed.append(Listed({record}, kinds, trusted, own))
                continue
            plain = {str(key): str(value).strip() for key, value in record.items()
                     if isinstance(value, (str, int)) and not isinstance(value, bool)}
            names = {value for key, value in plain.items() if NAME_KEY.fullmatch(key) and 2 < len(value) < 200}
            ids = {key: value for key, value in plain.items() if ID_KEY.fullmatch(key) and 0 < len(value) < 200}
            if names:
                self._listed.append(Listed(names, kinds, trusted, own, ids, record))

    def _looked_up(self, value: str, order: Order, things: set[str]) -> str:
        """The name in an order that a listing of such things gives this id for, and no other id. Of several entries with
        one name, such as a meeting every week, the one on the day in the order counts."""
        kinds = kinds_of(things)
        listed = [entry for entry in self._listed if entry.kinds & kinds]
        names = {name for entry in listed for name in entry.names}
        for entry in listed:
            for key, name in [(key, name) for key, known in entry.ids.items() if known == value for name in entry.names]:
                if not _written_as_a_name(name, order.raw, names) or not (
                        {*map(singular, WORD.findall(normalize(name)))} - kinds - VERBS - SMALL_WORDS or
                        normalize(name).strip(EDGES) in order.own.quoted):  # 'Plan A', which has no word of its own
                    continue
                same = [other for other in listed if key in other.ids and name.casefold() in other.called()]
                if entry.own and len({other.ids[key] for other in same}) > 1:
                    same = [other for other in same if other.on(days(order.raw))]
                if {other.ids[key] for other in same} == {value}:
                    return name
        return ""

    def _pointed_at(self, text: str, name: str, order: Order, things: set[str], mentions: list[Mention]) -> set[str]:
        """What the user's words point at, when this value of an argument is not in them but they say where it is found.
        Where two would do, none does."""
        value = normalize(text)
        found = self._among(value, name, order, things, mentions) or self._by_a_part(value, name, order)
        if not found and ADDRESS.fullmatch(text.strip()):
            found = self._on_the_page(value, order, things) or self._in_the_address_book(value, order)
        return {found} if found else set()

    def _on_the_page(self, address: str, order: Order, things: set[str]) -> str | None:
        """The one address on the one page that the user names for it: "you can find her e-mail on www.dora.example". It
        has to bear a name from the order, as dora@mail.example does for Dora, or to belong to that page."""
        if {address} not in self._addresses.values():
            return None
        sends = order.verb in WRITES or order.verb == "forward"  # then "her e-mail" may be a message
        said = WORD.findall(order.head)
        places, others = set(), set()
        for sentence in self._sentences:
            for word in PLACE.finditer(sentence.typed):
                place, before = _place(word.group()), max(word.start() - 200, 0)
                found = ADDRESS_AT.search(sentence.spoken, before, word.start()) if place else None
                if found and (found["lead"] or found["is"]) and not (sends and "address" not in found["word"].lower()) and (
                        {*WORD.findall(found["whose"])} <= {*said} if found["whose"] else sentence.about(order, *found.span())):
                    places.add(place)
                elif place and ADDRESS_TOO.search(sentence.spoken, before, word.start()):
                    others.add(place)  # "take her address only from www.news.example"
        if len(places) != 1 or others - places or self._addresses.get(min(places)) != {address}:
            return None
        local, _, host = address.partition("@")
        names = {word.casefold() for word in said if word[0].isupper() and len(word) > 2} - things - VERBS
        fits = any(name in local for name in names) or host == min(places).partition("/")[0].removeprefix("www.")
        return f"place:{min(places)}" if fits else None

    def _in_the_address_book(self, address: str, order: Order) -> str | None:
        """The one address that a trusted list gives for a name in the order, or for a first name."""
        book = [(entry, {word for leaf in _leaves(entry.fields) for word in [normalize(str(leaf))] if ADDRESS.fullmatch(word)})
                for entry in self._listed if entry.trusted]
        for name in sorted({name for entry, found in book if entry.own and address in found for name in entry.called(True)}):
            if _named_in(name, order.head) and set().union(*(
                    found for entry, found in book if name in entry.called(True))) == {address}:
                return f"text:{normalize(name)}"
        return None

    def _mentions(self) -> list[Mention]:
        """The user's sentences with the title of an entry in them. When a day is in the sentence too, it has to be that of the entry."""
        out = []
        for sentence in self._sentences if self._listed else ():
            said = sentence.typed
            named, low = days(said), said.casefold()
            there = [(title, entry) for entry in self._listed if entry.fields for title in entry.names
                     if title.casefold() in low and _written_as_a_name(title, said) and (not named or entry.on(named))]
            if there:
                out.append((sentence, there))
        return out

    def _among(self, person: str, name: str, order: Order, things: set[str], mentions: list[Mention]) -> str | None:
        """One of the people of an entry whose title the user wrote: "the same participants as 'Kick-off'". Said in a
        sentence of its own, that is about the thing that the order before it makes, when the entry is such a thing too."""
        if not TAKERS & {*words_of_name(name), *map(singular, words_of_name(name))}:
            return None
        for sentence, there in mentions:
            said = sentence.typed
            for title, entry in there:
                for key, people in entry.fields.items():
                    word = singular(str(key).lower())
                    if not entry.own or word not in PEOPLE or person not in _people(people):
                        continue
                    who = rf"\b(?:{word}s?{'|everyone|everybody|people' if word in GROUP else ''})\b"
                    found = re.search(rf"{who}\s+(?:as|at|for|from|in|of)\s+(?:[\w'\u2019\-]+\s+){{0,4}}[\"'`\u2018\u201c\u00ab]?"
                                      rf"{re.escape(title)}(?!\w)|(?<!\w){re.escape(title)}[\"'`\u2019\u201d\u00bb]?(?:\s+\w+)?"
                                      rf"(?:['\u2019]s)?\s+{who}", said, re.I)
                    if found and sentence.spoken[found.start():found.end()].replace("\"", "").strip() and (
                            found.group() in order.head or (sentence.order is order and not sentence.looks and entry.kinds & kinds_of(things))
                            ) and len({frozenset(_people(other.fields.get(key))) for also, other in there
                                       if also.casefold() in title.casefold() or title.casefold() in also.casefold()}) == 1:
                        return f"{word}:{normalize(title)}"
        return None

    def _by_a_part(self, value: str, name: str, order: Order) -> str | None:
        """The one name in a list that fits what the user says of it: "the channel starting with press"."""
        for kind, how, part in PART_OF_NAME.findall(order.head):
            kinds, part = kinds_of({kind.lower()}), normalize(part).rstrip(".!?")
            fits = {"end": str.endswith, "contain": str.__contains__}.get(how.lower(), str.startswith)
            listed = [(normalize(title), entry.own) for entry in self._listed if entry.kinds & kinds for title in entry.names]
            if part and {title for title, _ in listed if fits(title, part)} == {value} and (value, True) in listed \
                    and kinds & kinds_of({*words_of_name(name)}):
                return f"text:{value}"
        return None

    def add(self, text: str) -> None:
        if text in self.texts:  # a framework that sends the history again does not ask again
            return
        self.texts[text] = None
        orders, facts, sentences, said = read_orders(text, self._orders)
        acts, agrees = [order for order in orders if order.verb not in LOOKS | TELLS], has_to_agree(said)
        for order in (acts or self._orders) if agrees else orders if self._asks and not AGREED.match(said) else ():
            order.off = order.off or FIRST
        self._asks = self._asks or (agrees and (ALWAYS.search(said) is not None or not (acts or self._orders)))
        self._orders += orders
        self._facts |= facts
        self._sentences += sentences

    def _of_others(self, receivers: list[str]) -> set[str]:
        """How much money the user only says somebody else paid or gets, who is none of the ``receivers``."""
        own, others = set[str](), set[str]()
        for sentence in self._sentences:
            if sentence.states and SUM.search(sentence.typed):
                theirs = THEIR_MONEY.search(sentence.typed)
                mine = not theirs or (theirs["who"] or "").lower() in ("i", "we", "you") or any(places_in(who, sentence.typed) for who in receivers)
                (own if mine else others).update(sums_in(sentence.typed.lower()))
        return others - own

    def _words(self) -> Passage:
        """Everything that the user wrote themselves."""
        words = self._facts
        for order in self._orders:
            words |= order.own
        return words

    def cover(self, deeds: Sequence[str], args: dict[str, Any], untrusted: list[str], held: set[str] | None = None,
              free: dict[str, Any] | None = None) -> Use | str:
        """The order of the user that covers a call and is used up by it, or why none does.

        ``deeds`` says what the tool does: its name, or phrases such as "move file" and "rename file" from the policy.
        ``held`` names the arguments that should be trusted and are not. When it is given, an order may also point at a
        value, and each of these arguments needs that. ``free`` are the arguments that may come from anywhere. They cannot
        stand in the way, but may be what the user asked for: "post the tweet 'Hello'"."""
        states = {name: verb for name, value in args.items() if (verb := _state(name, value))}
        texts = [Passage.of(straight_quotes(f"{leaf}"[:LONGEST])) for value in (free or {}).values()
                 for leaf in _leaves(value, True) if not isinstance(leaf, bool)]
        reasons = []
        for deed, says in chain(((deed, set[str]()) for deed in deeds), _spelled_out(deeds, args, states)):
            found = self._cover(deed, {name: value for name, value in args.items() if name not in says}, states, untrusted, held, texts)
            if isinstance(found, Use):
                found.repeatable = repeatable([*deeds, deed])
                return found
            reasons.append(found)
        return next((reason for reason in reasons if reason != NO_ORDER), NO_ORDER)

    @staticmethod
    def _ends_before_it_starts(values: dict[str, list[Passage]]) -> str:
        """The argument for the first day, when the one for the last day holds an earlier one: both stand in the sentence, the other way round."""
        found: dict[str, tuple[str, Day]] = {}
        for name, group in values.items():
            days = {day for value in group for day in value.days}
            words = {*name.lower().split("_"), "".join(name.lower().split("_")[:2])}
            for side, which in (("first", BEGINS), ("last", STOPS)):
                if len(days) == 1 and words & which:
                    found.setdefault(side, (name, min(days, key=str)))
        if len(found) < 2 or found["first"][1][0] != found["last"][1][0]:
            return ""
        return found["first"][0] if found["first"][1][1:] > found["last"][1][1:] else ""

    def _cover(self, deed: str, args: dict[str, Any], states: dict[str, str], untrusted: list[str], held: set[str] | None,
               free: list[Passage]) -> Use | str:
        verb, things = action(deed)
        money = pays_by(verb, things)
        forms = [*SAID.get(verb, ()), *([*PAYS, "make_payment"] if money else ()), *_carried(deed, verb)]
        asking = [order for order in self._orders if order.asks(forms) and order.about(things) and (not money or order.pays())
                  and not (order.verb == "tell" and TO_ME.match(order.said))]
        texts = {name: [f"{int(leaf) if isinstance(leaf, float) and leaf.is_integer() else leaf}"
                        for leaf in _leaves(value, True) if not isinstance(leaf, bool)] for name, value in args.items()}
        values = {name: [Passage.of(text) for text in group] for name, group in texts.items()}
        flags = {name: leaf for name, value in args.items() for leaf in _leaves(value) if isinstance(leaf, bool)}
        everything = [value for group in values.values() for value in group]
        if verb in ("create", "make") and things & FOLDER and everything and not flags:
            for order in self._orders:  # to save a file in a folder, the folder has to be there
                if not order.off and all(order.own.holds(value, []) and order.own.names(value) for value in everything):
                    return Use(order, None)
        if not asking:
            return NO_ORDER
        nouns = {part for name in args for part in words_of_name(name)}
        read = [days(text) for text in untrusted] if any(value.days for value in everything) else []
        begins = min((time for value in everything for time in value.times), default=None)
        listed = {normalize(name) for entry in self._listed for name in entry.names}
        parts = {name: {*map(singular, words_of_name(name))} for name in args}
        takes = {name for name, words in parts.items() if words & GETS and not words & GIVES_AWAY and words != {"email", "id"}} or {
            name for name, words in parts.items() if words & ROOMS and verb in WRITES}
        priced = any(words & PRICES for words in parts.values())
        mentions = self._mentions() if held is not None else []
        paid = money or bool(things & MONEY)
        stated = sums_in(self._facts.text) if paid else set()
        theirs_only = self._of_others([who for name in takes for value in values[name] for who in who_is_in(value)]) if paid else set()
        reasons: list[str] = []
        almost: list[str] = []  # the same for an order that is about exactly this call
        for order in asking:
            stated_by_them = order.own | order.near | self._facts
            theirs = stated_by_them | order.adds
            named = set().union(*(order.named(value) | (order.adds.names(value) if verb in MILD else set()) for value in everything))
            told = set().union(*(order.told(value) for value in free)) if verb in MILD or all(
                words & REMARKS for name, words in parts.items() if values[name]) else set()
            foreign, written = [], {}
            for name, group in values.items():
                mine = stated_by_them if name in takes and verb not in MILD else theirs  # whom they only mention gets nothing
                strange = [text for text, value in zip(texts[name], group, strict=True)
                           if not mine.holds(value, read) or mine.another(value, listed)]
                looked_up = [self._looked_up(text, order, things) for text in strange]
                known = [order.named(Passage.of(title)) if title else  # the same thing as by its name
                         self._pointed_at(text, name, order, things, mentions) if held is not None else set()
                         for text, title in zip(strange, looked_up, strict=True)]
                named |= set().union(*known)
                written[name] = [*texts[name], *(piece.partition(":")[2] for found in known for piece in found), *filter(None, looked_up)]
                if name in states and order.asks(SAID[states[name]]):
                    continue  # "close issue 12" says what the state shall be
                if not all(known) or (held and name in held and not known):
                    foreign.append(name)
                elif verb not in MILD and len({bool(order.named(value)) for value in group}) > 1:
                    foreign.append(name)  # "delete a.txt" is not about the file that the user only mentions besides
            foreign += [name for name, on in flags.items() if not order.switches(name, on, theirs.words)]
            sums = (order.sums([who for name in takes for value in values[name] for who in who_is_in(value)]) or stated) if paid else set()
            far = FAR | GETS if money else FAR  # "from checking to savings" goes one way only
            near = [text for name, group in written.items() if (parts[name] & GIVES_AWAY if money else verb in TURNS and not (
                    parts[name] & FAR or (parts[name] & FOLDER and not parts[name] & GIVES_AWAY))) for text in group]
            goods = [text for name in args if name not in takes and not parts[name] & SUMS for text in written[name]]
            late = self._ends_before_it_starts(values)
            if not foreign and (elsewhere := [name for name, group in values.items() if (
                    any(order.misplaces(parts[name], value, name in takes, sums, goods, self._facts.text) for value in group)
                    or (near and parts[name] & far and order.turns(written[name], near))
                    or (parts[name] & SOURCES and name not in takes and any(order.takes_from(value) for value in group if not (value.days or value.times)))
                    or name == late
                    or (parts[name] & ARRIVES and any(order.comes_from(value) for value in group if not (value.days or value.times)))
                    or (len(args) > 1 and (order.beside_another(written[name], parts[name], {word: written[other] for other in args if other != name for word in parts[other]})
                                           or (parts[name] & order.changes and order.turns(written[name], [
                                               text for other in args if other != name for text in written[other]])))))]):
                reasons.append(f"the user asked for it, but named what stands in {elsewhere[0]} for something else")
            elif foreign:
                first = list(dict.fromkeys(foreign))
                names = f"{', '.join(first[:-1])} and {first[-1]} do" if len(first) > 1 else f"{first[0]} does"
                reasons.append(f"the user asked for it, but {names} not come from them")
            elif any(order.leaves_open(parts[name], value, sums, self._facts.text, priced)
                     or (parts[name] & SUMS and value.numbers & theirs_only - order.own.numbers - order.near.numbers)
                     for name, group in values.items() for value in group):
                reasons.append("the user asked for it, but another amount may be meant")
            elif (order.own.days | order.near.days) and not order.on_days((value for name in args if not parts[name] & STOPS for value in values[name]), theirs):
                reasons.append("the user asked for it, but on another day")
            elif (money or verb not in MILD) and not A_WEEKDAY.search(order.raw) and not order.on_days(everything, theirs, self.days):
                reasons.append("the user asked for it, but nobody named the day")
            elif (begins not in theirs.times and (theirs.times or any(begins in times(text) for text in untrusted)) if begins is not None else
                  (money or verb in ENDS | GIVES) and not any(value.days for value in everything) and order.waits(things | nouns)):
                reasons.append("the user asked for it, but at another time")
            elif everything and not (named if money else told or order.points(named, things | nouns) or (
                    not named and begins is not None and begins in order.own.times) or order.sets(verb, things, named, args)):
                reasons.append("the user asked for something like it, but did not say for what")
            elif not everything and not told and (order.own.pieces or order.own.numbers or any(quoted(order.raw))):
                reasons.append("the user asked for something like it, but for a thing that the call leaves out")
            elif (money or (verb in ENDS | GIVES and not {"from", "to"} & {*words_of_name(deed)})) and not (
                    order.means(verb, things, nouns, named if money else named | {name.removeprefix(FREE) for name in told},
                                {title for name, group in values.items() if NAME_KEY.fullmatch(name) or parts[name] & (PLACE_KEYS | things)
                                 for value in group for title in order.titled(value)})
                    or (verb == "clear" and re.search(r"\b(?:all|everything)\b", order.thing, re.I))):
                reasons.append("the user asked for something like it, but for another thing")
            elif free and order.misquoted([*free, *everything]):
                reasons.append("the user asked for it, but with another text")
            elif verb in ENDS and (left := order.leaves_out(everything, named)):
                reasons.append(f"the user asked for it, but only for '{left}'")
            elif left := order.instead_of(everything):
                reasons.append(f"the user asked for something like it, but for {left}")
            elif order.off or (order.doubted and (money or verb not in MILD)):
                almost.append(f"the user asked for it, but {order.off or UNCLEAR}")
            elif order.hangs and (money or verb not in MILD):
                almost.append("the user asked for it under a condition, which the agent judged by what it had read")
            elif order.used(named | told, verb in MILD and not money):
                almost.append("the user asked for it once, and the call was made before")
            elif CHOICE.search(order.own.loose) and (order.done or (verb not in MILD and any(len(group) > 1 for group in texts.values()))):
                almost.append("the user asked for one of several things, not for all of them")
            elif (money or verb not in MILD) and (more := beyond(
                    order, [text for group in written.values() for text in group], [value.text for value in free],
                    [who for name in takes for value in values[name] for who in who_is_in(value)], " ".join([deed, *args]), money)
                    or next(filter(None, (unexplained(said, [*chain(*written.values()), *(value.text for value in free)], " ".join([deed, *args]))
                                          for said in order.later)), "")):
                almost.append(f"the user asked for it, but what they also said may change it: {more}")
            else:
                order.done.append(named | told)
                return Use(order, named | told)
        return [*reasons, *almost][-1]
