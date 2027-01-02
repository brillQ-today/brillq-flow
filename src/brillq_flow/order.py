"""One order of the user: what is to be done, with which thing, for whom, and how much.

A value counts for what it stands in the order for: the number of an invoice is no amount, and whoever a mail came from does not get
one. To pay, delete, send or run something, the order has to be about the thing itself, not about the folder it stands in, a mail that
speaks of it or what is only said beside it."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from itertools import chain
from operator import itemgetter

from .passage import (
    COUNT,
    COUNTED,
    COUNTS,
    EDGES,
    EITHER,
    MONEY,
    MONTH,
    NUMBERED,
    PRICES,
    SMALL_WORDS,
    SUM,
    SUMS,
    UNITS,
    Day,
    Passage,
    amounts_in,
    numbered_in,
    one_spelling,
    places_in,
    same_day,
    singular,
    straight_quotes,
    sums_in,
    who_is_in,
)
from .pasted import FAMILIAR
from .provenance import ACCOUNT, ADDRESS, FILE_ENDINGS, WORD, normalize, pieces_of, tokens
from .words import (
    ARTICLE,
    KIND,
    SAID,
    SPEAKS,
    TELLS,
    THINGS,
    VERBS,
    WRITES,
    cut,
    quotations,
    quoted,
    without_quotes,
    word_set,
)

# What a verb says without naming it: "play 'Blue in Green'" is about a song, and "reply to Jan" about a mail.
IMPLIES = {verb: word_set(kinds) for verbs, kinds in {
    "answer reply respond tell": "comment email message sms", "authenticate log login": "account session user",
    "buy order purchase return": "item product",
    "call phone ring": "contact phone", "clone commit fork merge pull push revert": "git",
    "execute run": "code command program query script", "play": "song video podcast", "react": "reaction",
    "remind": "reminder", "subscribe unsubscribe": "subscription", "wake": "alarm"}.items() for verb in verbs.split()}
# What the user can take back themselves. For these an order may hang on an "if" that the agent judges. A booking may cost money and an
# account that is closed may be gone, so "book", "reserve" and "close" are not among them.
MILD = word_set("add append archive assign attach copy craft create draft duplicate edit format generate initiate insert make "
                "mark modify move mute open pause pin put rename replicate reschedule save schedule set star store unstar update "
                "write")
# What makes a thing go away, and what gives it out of hand or sets it going. Only the thing itself is meant then, not what it stands
# in or belongs to.
ENDS = word_set("cancel clear deactivate delete destroy disable dismiss kill remove revoke stop terminate uninstall wipe")
PAYS = word_set("pay refund reimburse transfer wire")  # ways to ask for send_money or create_payment
# What holds things that are also elsewhere. To remove a product from a cart is not to delete the product.
HOLDERS = word_set("agenda album basket bookmark cart channel chat event favorite favourite group history issue list meeting page playlist "
                   "post project queue selection shortlist site team ticket website wishlist")
MOVES = word_set("arrange create make order plan schedule send set settle submit")  # and these, when what they move is money: "send 50 EUR"
STATE = {"active": "activate", "done": "complete", "finished": "complete", "inactive": "deactivate", "off": "disable", "on": "enable"}
UNDOES = {one: other for pair in ("activate deactivate", "archive unarchive", "block unblock", "close open", "complete reopen", "enable disable",
                                  "follow unfollow", "hide unhide", "lock unlock", "mute unmute", "pause resume", "pin unpin", "star unstar",
                                  "start stop", "subscribe unsubscribe") for one, other in (pair.split(), pair.split()[::-1])}
SWITCH = SMALL_WORDS | word_set("are be can do does enable has have should use")  # what says nothing in the name of a switch


NEAR = 1000  # so many characters before an order count for it,
FREE = "free "  # marks what such a text has from an order
CLAUSE = re.compile(r"[,;:](?=\s|\Z)|[()\[\]\u2013\u2014&]|(?<=\s)-+(?=\s)|(?<!\w-)\b(?:and|then|but|so|plus)\b(?!-\w)", re.I)
SAYING = re.compile(r"(?:\b(?:says?|saying|reads|reading|writes?|(?:body|caption|comment|content|description|message|note|post|reply|"
                    r"sentence|subject|text|title|tweet|words?)(?: (?:is|of))?)|:)\s*\Z", re.I)  # what stands before a text that the user dictates,
TITLED = re.compile(r"\b(?:called|named|titled)\s*\Z", re.I)  # or before the name of what they want made
# "The message about the trip 'The key is in the safe'" gives the text too, but "a comment on the book 'The Lord of the Rings'" does not.
LABELLED = re.compile(r"\b(?:answer|comment|message|note|post|reply|sms|text|tweet)((?:\s+[\w@.'\u2019\-]+){1,12})\s*\Z", re.I)
A_WORK = re.compile(rf"{KIND}|(?:about|book|called|chapter|concerning|course|episode|essay|film|game|in|movie|named|of|on|paper|podcast|"
                    rf"regarding|report|series|"
                    r"show|song|talk|title|titled|to|with)", re.I)
GOES_TO = re.compile(r"(?:\"|\w[./\\_]\w)[^\n]*\s(?:for|to|with)\s", re.I)  # "a.txt to Ann"
AND = re.compile(r"[\"'`\u2018\u2019\u201c\u201d\u00ab\u00bb\s,;&]*(?:(?:and|or)[\"'`\u2018\u201c\u00ab\s]*)?")  # between the items of a list
GAP = re.compile(r"\{[^{}]*\}|\[[^\[\]]*\]|<[^<>]*>|\.{3}|\u2026")  # what is to be filled in
SOMEBODY = re.compile(r"[^\s@\"]{1,64}@[^\s@\"]*\w|\b(?:[A-Z]{2}\d\d|\d{4})(?: ?[A-Z\d]){4,}|#\w+|"  # an address, an account, a channel
                      r"\b(?:[A-Z][a-z]+|me|us|him|them|everyone|everybody|channel|chat|group|team)\b")
# Where a thing ends that an order names: before "from the folder 'Invoices'", "of the issue 12", "that holds b.txt", ", b.txt is better".
BESIDE = ("about|after|as|at|before|by|for|from|in|inside|into|like|of|on|once|since|than|through|to|under|when|where|which|while|who|"
          "whose|with")
# A mark only if more is said about it.
APART = re.compile(rf"(?<=\S)\sthat\b|\s(?!as well as\b)(?<!\bas well\s)(?:{BESIDE})\b|(?P<mark>[,;:\u2013\u2014])", re.I)
SAYS_MORE = re.compile(r"\b(?:is|are|was|were|has|have|had|will|can|should)\b|(?P<end>[,;:])", re.I)
RELATIVE = re.compile(r"\W*(?:that|where|which|while|who|whose)\b", re.I)  # ", which is in the folder 'Old'"
# "From the folder 'Old'", "from 'Old'".
IN_PLACE = re.compile(rf"\b(?:at|from|in|inside|of|on|to|under)\s+(?:(?:[\w\-]+\s+){{0,4}}{KIND}\s+|"
                      rf"(?:{ARTICLE})\s+)?[\"'`(\u2018\u201c\u00ab]*\Z", re.I)
# "After the meeting 'Sync'", "listed in b.txt", and "called 'Sync'".
NEXT_TO = re.compile(rf"\b(?:after|before|behind|by|for|from|in|inside|into|like|near|next to|on|same (?:\w+ )?as|since|than|through|"
                     rf"until)\s+(?:(?:{ARTICLE})\s+)?(?:(?:[\w\-]+\s+)?{KIND}\s+)?[\"'`(\u2018\u201c\u00ab]*\Z", re.I)
SAID_OF_IT = re.compile(r"\b(?:that|which)\s+(?!(?:bears?|carr(?:y|ies)|has|have|is)\b)[^,;.!?]*", re.I)
# "Half of invoice 12", "the first page of the contract no. 12".
PART_OF = re.compile(rf"(\w+) of (?:(?:{ARTICLE}) )?(?:{KIND} |(?:{COUNTED.replace(' ', '|')})s? )+(?:no\.? ?|#)?(\d+)")
CALLED = re.compile(r"\b(?:called|is|labell?ed|name|named|subject|title|titled)\W*\Z", re.I)
# A name for it: "'plan'", "a.txt", "#12", "no. 12", "the folder Old", or the next number in a list. An e-mail address is somebody.
NAMED = re.compile(rf"(?<!\w)[\"'`\u201c\u00ab]\w|(?<![@\w.\-])[\w\-]+[./\\_]\w|#\w|\b(?:{COUNTED.replace(' ', '|')})\.?\s*\d|"
                   rf"\A\W*\d+\W*\Z|\b{KIND}\s+(?!(?:{BESIDE}|address|name|number|that)\b)\w", re.I)
# When something is to be done, unlike "by tomorrow", "the report for next week" and "tomorrow's plan".
IS_FOR_LATER = re.compile(rf"(?<!\babout )(?<!\bbefore )(?<!\bby )(?<!\bfor )(?<!\bfrom )(?<!\bof )(?<!\btill )(?<!\buntil )\b(?:tomorrow|"
                          rf"tonight|later|"
                          r"(?:at|on|in) the (?:end|beginning|start) of (?:\w+ ){0,2}(?:day|month|quarter|week|year)|"
                          r"(?:another|some other) (?:day|time)|"
                          rf"in (?:an?|\d+|a few|\w+) (?:day|hour|minute|month|week|year)s?|in (?:{MONTH})|next (?:\w*day|month|quarter|"
                          rf"week|weekend|year|{MONTH}))\b(?!['\u2019]s)", re.I)
HAS_A_DAY = word_set("appointment booking calendar class concert course delivery dinner event flight lesson lunch meeting reminder "
                     "reservation session show subscription ticket trip visit")
AMOUNT = re.compile(rf"\W*(?:\d+|all|any|both|each|most|rid|some|{'|'.join(COUNT)})", re.I)  # "two of the files", "get rid of it"
ID_KEY = re.compile(r"(?:\w+_)?id_?|[a-z]\w*Id|uuid|guid|iid|number|key|identifier|sha|handle", re.I)
RECURS = re.compile(r"\b(?:daily|weekly|monthly|quarterly|yearly|annual(?:ly)?|standing|recurr\w*|repeat\w*|"
                    r"(?:every|each|per) (?:day|week|month|quarter|year))\b",
                    re.I)
# What another receiver gets: "50 EUR to Ann and 30 to Bob", "50 EUR to Ann and the receipt to Bob".
ANOTHER_SUM = re.compile(r"\W*(?:(?:another|just|only)\s+)?\d[\d.,]*\s+(?:to|for)\b", re.I)
GETS_A_SUM = re.compile(r"\b(?:gets?|needs?|receives?|wants?)\s+(?:(?:also|just|only)\s+)?\d[\d.,]*\W*\Z", re.I)
ANOTHER_THING = re.compile(
    r"\W*(?:(?:also|then)\s+)?(?:an?|her|his|its|my|our|some|that|the|their|this)\s+"
    r"(?!(?:[\w\-]+\s+)?(?:amount|money|sum)\b|same\s+(?:to|for)\b)[^\W\d].*\b(?:for|to)\W+(?:\w+\W+){0,12}\Z", re.I | re.S)
MORE_THAN = re.compile(rf"(?:{SUM.pattern})\s+(?:above|below|extra|less|more|off|over|under|worth)\b(?! than enough\b)", re.I)
# Amounts that are told and not ordered: what is reached or left in the end, what a change starts from, and a whole that only a part
# is taken of. "Send 50 EUR of the 200 EUR so that 150 EUR remain", "change it from 25 to 20".
AIM = re.compile(r"\b(?:so(?: that)? (?:i|it|that|the|there|they|this|we)|so that|till|until)\b.*|"
                 r"\bfrom [^\s\d]{0,3}\d[\d.,]*(?: \w+)?(?= to\b)", re.I)
WHOLE = re.compile(rf"\b(?:(?:from|of) (?:my|our|the|these|this|those)(?: [\w\-]+){{0,3}}|(?:sum|total) of) (?:{SUM.pattern})", re.I)
A_TOTAL = word_set("all amount balance both each payment sum total whole")
# What stands before somebody: "to" says that they get something, as "to the account of" does, and "from" or "about" does not.
ACCOUNT_OF = re.compile(r"\b(?:to|for|into|at|with)(?:\s+[\w\-]+){0,2}\s+(?:account|address|iban|inbox|mailbox)\s+of\b", re.I)
WHO = re.compile(r"\bwhom?\b", re.I)
# "Reply to Ann's mail" is for Ann.
HERS = re.compile(r"['\u2019]s?\s+(?:[\w\-]+\s+){0,2}(?:access|account|address|answer|comment|e-?mail|iban|inbox|invitation|invoice|letter|"
                  r"mail|mailbox|message|note|number|order|phone|post|question|reply|request|text|ticket|wallet)s?\b", re.I)
HANDS_OVER = PAYS | SPEAKS | WRITES | word_set("award forward give grant hand invite lend mail offer pass remit send share show transfer wire")
BILLED = re.compile(r"\b(?:bill|charge|claim|expenses?|fee|fine|invoice|membership|offer|order|payment|quote|rent|request|salary|subscription|wage)s?\b", re.I)
NO_TAKER = re.compile(r"\b(?:by|for|from|of|through|via)(?:\s+(?-i:[a-z\-]+|[A-Z][a-z]{1,3}\.?)){0,4}\s+[\"'`#\u2018\u201c\u00ab]*\Z", re.I)
GOES_IN = re.compile(r"\b(?:to|into|onto|cc|bcc)(?:\s+(?-i:[a-z\-]+)){0,4}\s+[\"'`#\u2018\u201c\u00ab]*\Z", re.I)
AS_OR_VIA = re.compile(r"\b(as|like|through|via)(?:\s+(?-i:[a-z\-]+)){0,2}\s+[\"'`#\u2018\u201c\u00ab]*\Z", re.I)
PAYS_IT = re.compile(r"\s+(?:(?:has|have|should|will|\w+ly)\s+)?(?:covers?|lent|owes?|paid|pays?|sent)\b", re.I)
WE_OWE = re.compile(r"\b(?:i|we)\s+(?:still\s+)?owe\s+(?:(?:my|our|the)\s+(?:[a-z]+\s+)?)?\Z", re.I)
TO = re.compile(r"\b(?:to|into|onto)\b", re.I)
WORKED_OUT = re.compile(r"\b(?:after|before|daily|days?|each|earlier|every|following|later|months?|monthly|next|nights?|previous|prior|till|today|tomorrow|until|"
                        r"weekend|weekly|weeks?|years?|yearly)\b", re.I)
A_WEEKDAY = re.compile(r"\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)days?|midnight|noon|now|tonight)\b", re.I)
NOUN_BEFORE = re.compile(r"\b([a-z]{3,})(?:\s+(?:called|named|no\.?|nr\.?|number))?\s*[\"'`#\u2018\u201c\u00ab]*\Z", re.I)
CHANGES = re.compile(r"\W*(?:adjust|bump|change|cut|decrease|edit|extend|increase|lower|modify|put|raise|reduce|reset|set|switch|turn|update)\s+(?:(?:an?|her|his|its|my|our|the|"
                     r"their)\s+)?(?P<what>[a-z][a-z \-]*?)\s+(?:for|in|of|on)\b.*\s(?:at|to)\s", re.I | re.S)
THEM = word_set("him me them us")  # and "her", which is no receiver of its own
IS_REACHED_AT = re.compile(r"(?:\b(?:are|at|be|is|under|via|was|were)|[=:])[\s\"'(<]*\Z", re.I)
WHAT_THEY_ARE_TOLD = re.compile(r"\b(?:about|how|if|that|to\s+(?-i:[a-z]+)|what|when|where|whether|who|why)\b", re.I)
THE_ADDRESS = re.compile(r"(?:give|forward|send|show|tell)\s+(?:to\s+)?\S+\s+(?:\S+\s+)?(?:a|my|our|the|this)\s+(?:[\w\-]+\s+)?(?:address|"
                         r"contact)\b", re.I)
ROLE = re.compile(r"\b(?:to|for|into|at|with|cc|bcc|in(?=\s+(?:[\w\-]+\s+){0,8}(?:#|(?:channel|chat|group|room)\b))|"
                  r"(?P<other>from|of|about|regarding|concerning|by(?!\s+(?:e-?mail|mail|post|phone|\w+day|tomorrow|tonight)\b)|like|than|"
                  r"(?<!\bsuch )(?<!\bwell )as(?=\s+(?-i:[A-Z]))|(?:after|before|until)(?=\s+(?-i:[A-Z])(?!\w*day\b))|because|since|"
                  r"that(?=\s+\S+\s+\w)|which|who|whom|whose))\b", re.I)
WITH_WHOM = PAYS | word_set("answer email forward mail message notify post reply respond send text write")  # "pay Ann for the dinner with Bob"
TOWARDS = re.compile(r"(?<!\w-)\b(?:(?P<surely>into|onto|over|to|under|with)|as|by|call(?:ed)?|named?)\b(?!-\w)", re.I)
MARK, ASIDE = re.compile(r"[^\w\s'\u2019\-]"), re.compile(r"\([^()]*\)")  # where another name or a part of the sentence ends, unlike "(the old one)"
FORMS = {form: verb for verb in sorted(VERBS) for form in (
    f"{verb}ed", f"{verb}d", f"{verb}ing", f"{verb.removesuffix('e')}ing", f"{verb}{verb[-1]}ing", f"{verb}{verb[-1]}ed")} | {
    "bought": "buy", "made": "make", "paid": "pay", "sent": "send", "touch": "do", "touched": "do",
    "written": "write"} | {verb: verb for verb in VERBS}


def kinds_of(things: set[str]) -> set[str]:
    """The words for what a tool works on, with the other words people have for it."""
    kinds = {singular(word) for word in things}
    return kinds | {word for group in THINGS if kinds & group for word in group}


FILE_NAME = re.compile(rf"\w\.(?:{'|'.join(sorted(FILE_ENDINGS))}|c|go|h|md|php|py|rb|rs|rtf|sh|zip)(?![\w./])", re.I)


def _speaks_of(things: set[str], said: str, text: str) -> bool:
    """Whether words name such a thing, by any word for it, or are an address, an account or the name of a file themselves."""
    kinds = kinds_of(things)
    return any(singular(word) in kinds for word in WORD.findall(normalize(said))) or (
        "email" in kinds and ADDRESS.search(said) is not None) or (
        "money" in kinds and any(ACCOUNT.fullmatch(piece) for piece in tokens(said))) or (
        "file" in kinds and FILE_NAME.search(text) is not None) or (
        "money" in kinds and SUM.search(said) is not None) or (
        "channel" in kinds and re.search(r"(?<![\w#])#[^\W\d]", said) is not None)


@dataclass
class Order:
    """One thing the user told the agent to do."""

    verb: str
    said: str  # the order without what it quotes, and what its "it" stands for
    thing: str  # the first words after the verb, up to the place or the owner of what they name, and what an "it" in them stands for
    it: list[Passage]  # the names of what such an "it" may stand for
    own: Passage  # the order itself, up to the next one
    aims: Passage  # the same without what is only said beside it: not b.txt in "delete the old files, b.txt has to stay"
    near: Passage  # what stands before it in its sentence, or what its "it" stands for
    refers: bool  # it says "it" or "them"
    hangs: bool  # its sentence has an "if" in it
    raw: str  # as it was typed, with what its "it" stands for
    head: str  # the same without a message that follows
    beside: list[tuple[int, int]] = field(default_factory=list)  # where something stands in it that is only said beside it
    sentence: str = ""  # the whole sentence, without quotations, reasons and the words that lead up to an order
    place: tuple[int, int] = (0, 0)  # where the order stands in it
    others: list[tuple[int, int]] = field(default_factory=list)  # and the other orders
    adds: Passage = field(default_factory=lambda: Passage())  # what the words right after it add: "call it 'Apollo'"
    done: list[set[str]] = field(default_factory=list)  # what it has been used for
    off: str = ""  # why it does not count: the user took it back, or wants to be asked first
    doubted: bool = False  # the same for a call that cannot be taken back: "write a mail to Bob" may become one that sends it
    later: list[str] = field(default_factory=list)  # what is said after it and is no order of its own

    def asks(self, forms: Iterable[str]) -> bool:
        start = normalize(self.said).split()[:9]
        return any(verb == self.verb and (not more or more in start) for verb, _, more in (f.partition("_") for f in forms))

    def about(self, things: set[str]) -> bool:
        """Whether it says what kind of thing it is about, for a tool whose name does."""
        return not things or bool(kinds_of(things) & IMPLIES.get(self.verb, set())) or _speaks_of(
            things, self.said, f"{self.own.text}\n{self.near.text if self.refers else ''}")

    def pays(self) -> bool:
        """Whether it is an order to pay: "send 50 EUR to Bob", not "send Bob a mail about the 50 EUR"."""
        return self.verb in PAYS or (self.verb in MOVES and (
            _speaks_of(MONEY, without_quotes(self.thing), "") or re.search(r"\d\W*\Z", self.thing) is not None))

    def means(self, verb: str, things: set[str], nouns: set[str], named: set[str], titles: set[str]) -> bool:
        """Whether the thing itself is meant: not the folder in "delete file 12 from the folder 'Invoices'", not b.txt in "delete
        a.txt, the copy of b.txt", and not the file in "write a summary of the file 'plan.docx' and publish it". ``titles`` are the names
        that the call gives to the thing itself."""
        told = any(it.tells(name) for it in self.it for name in named)
        if pays_by(verb, things):
            next_to = [*re.findall(r"\b(?:after|before)\s+(?:no\.?\s*|number\s+|#)?(\d+)", self.own.text),
                       *(number for what, number in PART_OF.findall(self.own.text) if what not in A_TOTAL), *SAID_OF_IT.findall(self.own.text)]
            others = pieces_of(" ; ".join(next_to))[0]
            if named and all(name.startswith("number:") and name[7:] in others for name in named):
                return False  # "the invoice after 12", "half of invoice 12", "invoice 13, which corrects invoice 12"
            return told or not any(it.numbers or it.pieces or it.quoted for it in self.it)
        access = re.split(r"\baccess\s+to\b", self.raw, maxsplit=1, flags=re.I)[1:] if verb == "share" != self.verb else []
        thing = Passage.of(the_thing_itself(access[0]) if access else self.thing)  # "give Ann access to the document"
        mine = {*map(singular, things - kinds_of({"email", "message"} if verb == "send" else set()))}
        if verb == "send":  # "on Slack" is the way it goes
            mine -= {word for word in mine
                     if re.search(rf"\b(?:by|in|on|over|through|via)\s+(?:the\s+)?{re.escape(word)}\b", self.own.loose)}
        said, whole = ({*map(singular, WORD.findall(part.loose))} for part in (thing, self.own))
        if "user" in kinds_of(mine) and re.search(r"\b[A-Z]\w|@", self.thing):
            said |= mine & kinds_of({"user"})  # "remove Tom Becker from the group"
        if mine and not mine & said and ((kinds_of(mine) & whole and said) or verb in ENDS or self.refers) and not (
                _speaks_of(mine - whole, thing.loose, "") or _speaks_of(mine, "", thing.text)):
            return False
        if verb == "send":
            return self.verb != "write" or "draft" not in whole
        holder = HOLDERS & {*map(singular, WORD.findall(re.split(r"\b(?:from|off)\b", self.own.loose, maxsplit=1)[-1]))}
        if (holder and self.verb in ("remove", "take") and (verb != "remove" or "user" in kinds_of(things))
                and not kinds_of(holder) & kinds_of(things | nouns)):
            return False
        names = thing.pieces | {f"text:{name}" for name in thing.quoted}
        several = len(self.it) > 1 or any(len([name for name in names if name.startswith(kind)]) > 1
                                          for kind in ("host:", "text:", "url:", "email:"))
        if several and re.match(r"\W*(?:it|this|that)\b", self.thing, re.I):
            return False
        if self.it:
            return told
        if names:
            for start, end in self.pairs[1:]:  # "share a.txt with Ann and b.txt with Bob"
                other = Passage.of(the_thing_itself(self.raw[start:end].strip()))
                names |= other.pieces | {f"text:{name}" for name in other.quoted}
            return bool(named & (names | {f"number:{number}" for number in thing.numbers}))
        if verb in ENDS and titles and all(self._names_another(name.partition(":")[2]) for name in titles):
            return False
        return not any(re.search(rf"\b(?:than|like|similar to)\W+(?:\w+\W+){{0,8}}?{re.escape(name.partition(':')[2])}", self.own.text)
                       for name in named if name[:4] != "day:")

    def _names_another(self, name: str) -> bool:
        """Whether a name only says which thing is meant by the name of another one: "the files listed in b.txt", "the meeting after
        'Sync'", "the event that clashes with 'Sync'"."""
        places = places_in(name, self.raw)
        relative = next((apart.start() for apart in APART.finditer(without_quotes(self.raw)) if RELATIVE.match(apart.group())), len(self.raw))
        return bool(places) and all(not CALLED.search(self.raw, max(start - 50, 0), start) and (
            start > relative or NEXT_TO.search(self.raw, max(start - 100, 0), start)) for start, _ in places)

    def named(self, value: Passage) -> set[str]:
        """What of a value it is about. For what cannot be taken back, a name that is only said beside it does not count."""
        own = self.own if self.verb in MILD else self.aims
        return own.names(value) | (self.near.names(value) if self.refers else set())

    def titled(self, value: Passage) -> set[str]:
        """The names that a value gives to the thing itself: all of it, if it stands in the order like that."""
        return {f"text:{value.text}"} if value.text and places_in(value.text, self.raw) else self.named(value)

    def told(self, value: Passage) -> set[str]:
        """What a text that may come from anywhere has from the order: all of it, or what the order quotes."""
        whole = len(value.text) > 1 and value.text not in SMALL_WORDS and self.own.stands(value.text)
        return {f"{FREE}text:{name}" for name in ({value.text} if whole else self.own.quoted)
                if len(name) > 1 and value.stands(straight_quotes(name)) is not None}

    @cached_property
    def dictated(self) -> list[list[str]]:
        """The texts in quotation marks that it gives for what is written: "with the body 'See you at noon'", not "about 'Plan A'".
        Those of a list are in one group, and one of them will do."""
        groups: list[list[str]] = []
        end, listed = 0, False
        for found in quotations(self.raw):
            start = self.raw.find(found, end)
            before = self.raw[:start].rstrip("\"'`\u2018\u201c\u00ab")
            listed = listed and AND.fullmatch(self.raw, end, start) is not None
            if listed:
                groups[-1].append(found)
            elif listed := SAYING.search(before) is not None or (self.verb in SAID["create"] and TITLED.search(before) is not None) or (
                    self.verb in WRITES and len(WORD.findall(found)) > 3 and (words := LABELLED.search(before)) is not None
                    and not A_WORK.fullmatch(words[1].split()[-1])):
                groups.append([found])
            end = start + len(found)
        return groups

    def misquoted(self, values: list[Passage]) -> bool:
        """Whether a call leaves out a text that it gives word for word. The gaps of one such as "Hotel {name}" may be filled in."""
        def written(text: str) -> bool:
            return all(any(part in straight_quotes(value.text) for value in values)
                       for piece in GAP.split(text) if (part := normalize(one_spelling(straight_quotes(piece))).strip(EDGES)))
        return not all(any(map(written, group)) for group in self.dictated)

    def leaves_out(self, values: list[Passage], named: set[str]) -> str:
        """What is in quotation marks and says which thing is meant, when the call leaves it out: 'Lunch' in "delete the mail from Bob
        about 'Lunch'", but not the folder in "delete a.txt from the folder 'Old'"."""
        if self.it or NAMED.search(self.thing):
            return ""
        for start, end, _ in quoted(self.raw):
            name = normalize(one_spelling(self.raw[start:end])).strip(EDGES)
            if name in self.aims.quoted and f"text:{name}" not in named and not any(name in value.text for value in values) and not (
                    IN_PLACE.search(self.raw, max(start - 100, 0), start)):
                return name
        return ""

    def used(self, named: set[str], mild: bool) -> bool:
        """Whether a call that names this was made before."""
        what = {name for name in named if not name.startswith(FREE)}
        return any((named <= before and (not mild or what == {name for name in before if not name.startswith(FREE)}))
                   or (not mild and before <= named) for before in self.done)

    def concerns(self, what: Passage, people: set[str], kinds: set[str]) -> bool:
        """Whether a later sentence is about the same thing: it has the same name, or none and only a word for what it is, if any.
        ``people`` are those whom it names, and ``kinds`` the words for what it is about."""
        parts = [self.own, self.near] if self.refers else [self.own]
        if what.pieces or what.numbers or what.quoted:
            return any(what.pieces & part.pieces or what.numbers & part.numbers or any(map(part.stands, what.quoted)) for part in parts)
        if any(not any(name in part.words for part in parts) for name in people):
            return False
        return not kinds or bool(kinds & self.kinds)

    def lacks(self, what: Passage) -> bool:
        """Whether a name, a number, a day or a time that is put in the place of another one is not in the order."""
        parts = [self.own, self.near] if self.refers else [self.own]
        if what.days or what.times:
            return not any(what.times <= part.times and all(any(same_day(day, other) for other in part.days) for day in what.days)
                           for part in parts)
        if what.pieces or what.numbers or what.quoted:
            return not self.concerns(what, set(), set())
        return not any(what.words <= part.words for part in parts)

    @cached_property
    def kinds(self) -> set[str]:
        """Its words, and "file", "email" or "money" for a name, an address or an account of that kind."""
        said, text = self.said, f"{self.own.text}\n{self.near.text if self.refers else ''}"
        return {*map(singular, WORD.findall(normalize(f"{said}\n{text}")))} | {
            kind for kind in ("file", "email", "money") if _speaks_of({kind}, said, text)}

    def instead_of(self, values: list[Passage]) -> str:
        """An address, a link, a file or an account that the order names, when the call has another one in its place."""
        given = {piece for value in values for piece in value.pieces}
        for kind in sorted({piece.partition(":")[0] for piece in given - self.own.pieces - self.near.pieces}):
            mine = {piece for piece in self.own.pieces if piece.startswith(f"{kind}:")}
            if mine and not mine & given:
                return min(mine).partition(":")[2]
        return ""

    def points(self, found: set[str], nouns: set[str]) -> bool:
        """Whether what it names is a thing, not only an amount: "delete file 12", not "delete the 12 oldest"."""
        numbered = numbered_in(kinds_of(nouns) | {"id", "no", "nr", "number", "code"},
                             self.own.text + (f"\n{self.near.text}" if self.refers else ""))
        return any(not piece.startswith("number:") or piece[7:] in numbered or len(piece) > 15  # as a phone number is
                   for piece in found)

    def sets(self, verb: str, things: set[str], named: set[str], args: Iterable[str]) -> bool:
        """Whether a number is what something is set to: "set the volume to 30", "change my phone number to 555", not "set timer 3".
        ``args`` are the names of the arguments."""
        said = {*map(singular, WORD.findall(self.own.loose))}
        speaks = {*map(singular, things)} <= said or all({*map(singular, words_of_name(name))} & said for name in args)
        if verb in ("deposit", "fill", "fund", "refuel") and named and all((SUMS | UNITS) & {*words_of_name(name)} for name in args):
            return True  # "fill the tank with 30 gallons"
        return speaks and verb in ("change", "set", "update") and bool(named) and not any(map(ID_KEY.fullmatch, args)) and (
            re.search(r"\b(?:at|by|for|of|to)\W+\d", self.own.text) is not None)

    def switches(self, name: str, on: bool, words: set[str]) -> bool:
        """Whether it says that this is to be on, or off: "turn off the light", "create a private repository"."""
        parts = words_of_name(name)
        if "recurring" in parts:
            return on == (RECURS.search(self.said) is not None)
        verb = next((verb for part in parts if (verb := verb_for(part))), "")
        wanted = verb if on else UNDOES.get(verb, "")
        rest = {singular(part) for part in parts if part not in SWITCH and not (wanted and verb_for(part) == verb)}
        if not rest <= {*map(singular, words)}:  # "delete the branch" does not say delete_remote
            return False
        if wanted:
            return self.asks(SAID[wanted]) or (on and wanted in words)  # "create the event and notify all guests"
        return bool(rest) and on != self.asks(chain(*(SAID[off] for off in ("disable", "hide", "mute", "remove", "stop"))))

    def sums(self, receivers: list[str]) -> set[str]:
        """How much money it is about, for these receivers when it names several: "100 EUR to Ann and 50 EUR to Bob"."""
        own, typed = (AIM.sub(" ", text[len(self.verb):]) for text in (self.own.text, self.raw))
        theirs, paid, given = [], False, False  # does somebody before them get a sum?
        for clause in (typed[start:end] for start, end in cut(CLAUSE, typed, 0, len(typed))):
            place = min((start for who in receivers for start, _ in places_in(who, clause)), default=None)
            if place is not None:
                theirs.append(one_spelling(clause))
                if paid and given and not SUM.search(clause):
                    if another := ANOTHER_SUM.match(clause):  # "50 EUR to Ann and 30 to Bob"
                        return pieces_of(another.group())[0]
                    if GETS_A_SUM.search(clause):  # "50 EUR to Ann, Bob gets 30"
                        return pieces_of(clause)[0]
                    if ANOTHER_THING.match(clause, 0, place):  # "50 EUR to Ann and the receipt to Bob"
                        return {"another thing"}
            paid = paid or SUM.search(clause) is not None
            given = given or SOMEBODY.search(clause) is not None or (place is None and re.search(r"\bto\s+\w", clause, re.I) is not None)
        if MORE_THAN.search(own):  # "50 EUR less than last month"
            return {"another amount"}
        for text in (normalize(" ".join(theirs)), own):
            if (rest := WHOLE.sub(" ", text)) != text and (part := sums_in(rest)):
                return part  # "50 of the 80 EUR"
        return sums_in(normalize(" ".join(theirs)), own) or sums_in(self.near.text)

    @cached_property
    def pairs(self) -> list[tuple[int, int]]:
        """The parts of it that each say what goes to whom: "a.txt with Ann and b.txt with Bob"."""
        spoken = without_quotes(self.raw)
        parts = [(start, end) for start, end in cut(CLAUSE, spoken, 0, len(spoken)) if GOES_TO.search(spoken, start, end)]
        return parts if len(parts) > 1 else []

    def _in_one_pair(self, places: list[tuple[int, int]], others: list[str]) -> bool:
        """Whether what else a call names stands beside one of these places, or in none of the pairs."""
        things = [place for name in others for place in places_in(name, self.raw)]
        with_them = [pair for pair in self.pairs if any(pair[0] <= start < pair[1] for start, _ in places)]
        return not with_them or not any(first <= start < last for start, _ in things for first, last in self.pairs) or any(
            first <= start < last for start, _ in things for first, last in with_them)

    def misplaces(self, parts: set[str], value: Passage, takes: bool, sums: set[str], others: list[str], facts: str) -> bool:
        """Whether the user wrote a value for something else: the number of the invoice, not the amount, or the address that a
        mail came from, not the one it goes to. ``parts`` are the words in the name of its argument, ``takes`` says that it
        holds receivers, ``sums`` is how much is to be paid, for a tool that pays, ``others`` what else the call names, and ``facts``
        what the user wrote besides their orders."""
        own = self.own.text[len(self.verb):]
        if value.numbers and parts & SUMS:
            return not value.numbers <= sums if sums else bool(value.numbers & numbered_in(NUMBERED, own))
        if parts & NUMBERED and not value.rest and value.numbers & sums - pieces_of(SUM.sub(" ", own))[0]:
            return True
        if not takes:
            return False
        for who in who_is_in(value):
            places = places_in(who, self.raw)
            if not places and self.verb not in MILD and (ahead := places_in(who, self.sentence[:self.place[0]])) and all(
                    NO_TAKER.search(self.sentence, 0, start) for start, _ in ahead):
                return True  # "from Ann's account, transfer 50 EUR"
            if not places:  # "Share it with Ann. Bob has access already."
                if self.verb not in MILD and (theirs := self.receivers) and THEM.isdisjoint(theirs) and not any(
                        name in who.casefold() or who.casefold() in name for name in theirs) and (said := places_in(who, facts)) and not any(
                        IS_REACHED_AT.search(facts, max(start - 50, 0), start) for start, _ in said):
                    return True
                continue
            if self.verb not in ENDS and all(self.raw.startswith(("'s", "\u2019s"), end) and not HERS.match(self.raw, end) for _, end in places):
                return True  # "share it with Ann's team"
            if self.pairs and not self._in_one_pair(places, others):
                return True  # somebody else gets this one
            if not any(self.gives(*place) for place in places) and any(not places_in(who, name) for name in self.receivers):
                return True
            if self.verb not in MILD and not any(self._may_get(*place, parts) for place in places):
                return True  # "transfer 50 EUR from Ann" when the call pays Ann
        return False

    def _may_get(self, start: int, end: int, parts: set[str]) -> bool:
        """Whether the words before a name let it be the one who gets something, as far as the verb takes it."""
        own = self.raw.partition("\n")[0]
        if start > len(own):  # "I had dinner with Ann. Send her 50 EUR.", but not "Ann owes me 50 EUR. Transfer it."
            return WE_OWE.search(self.raw, 0, start) is not None or re.search(r"\b(?:back|her|him|them)\b", own, re.I) is not None or GOES_IN.search(self.raw, 0, start) is not None
        before = bisect_right(self.roles, start, key=itemgetter(0))
        role = self.raw[:self.roles[before - 1][0]].split()[-1].lower() if before else ""
        if (how := AS_OR_VIA.search(self.raw, 0, start)) and (how[1].lower() != "as" or self.verb in HANDS_OVER):
            return False  # "save it as b.txt", and not "send a mail as Ann"
        if PAYS_IT.match(self.raw, end):
            return False  # "transfer 50 EUR, Ann pays"
        if self.changes:
            return role not in ("by", "from")  # "set the password of Ann to ..."
        if role == "for":
            return self.verb not in HANDS_OVER  # "a table for Ann", and not "pay 50 EUR for Ann"
        if self.gives(start, end):
            return True
        if self.verb in ("answer", "reply", "respond") or (self.verb in ENDS and not parts & {"destination", "to"}):
            return True  # "answer the mail from Ann", "revoke the access of Ann"
        if before == 0:
            return HERS.match(self.raw, end) is not None  # "pay Ann's invoice"
        return self.verb in PAYS | {"settle"} and role in ("from", "of", "by") and BILLED.search(self.raw, 0, self.roles[before - 1][0]) is not None

    def takes_from(self, value: Passage) -> bool:
        """Whether it names somebody only as the one who gets something: "send 50 EUR to Ann" when the call takes them from Ann."""
        def gets(start: int) -> bool:
            return GOES_IN.search(self.raw, 0, start) is not None or (
                self.verb in HANDS_OVER and not bisect_right(self.roles, start, key=itemgetter(0)) and not TO.search(self.raw))
        return any((places := places_in(who, self.raw)) and all(gets(start) for start, _ in places) for who in who_is_in(value))

    def on_days(self, values: Iterable[Passage], theirs: Passage, known: Iterable[Day] = ()) -> bool:
        """Whether the days of a call are those that the user named, or ``known`` from somebody trusted. The agent works out "next Monday"
        and "a week later", and with "from 5 to 8 May" only the last day stands beside its month."""
        mine = {*theirs.days, *known}
        return WORKED_OUT.search(self.raw) is not None or all(
            not value.days or any(same_day(day, one) or (day[1] == one[1] and str(day[2]) in theirs.numbers) for day in value.days for one in mine)
            for value in values)

    def comes_from(self, value: Passage) -> bool:
        """Whether it names a place only as the one where something starts: "a train from Oslo" when the call ends there."""
        return any((places := places_in(who, self.raw)) and all(re.search(r"\b(?:from|of)\s+(?:the\s+)?[\"'\u2018\u201c]?\Z", self.raw[:start], re.I) for start, _ in places)
                   for who in who_is_in(value))

    def beside_another(self, texts: list[str], parts: set[str], others: dict[str, list[str]]) -> bool:
        """Whether values of one argument stand beside the name of another one: "the group Sales" when the call has Sales for the user.
        ``parts`` are the words in the name of the argument, and ``others`` are the values of the others by the words in their names."""
        for text in texts:
            places = places_in(text, self.raw)
            nouns = [singular(found[1].lower()) if (found := NOUN_BEFORE.search(self.raw, max(start - 60, 0), start)) and found.start(1) else "" for start, _ in places]
            if places and all(noun and noun not in parts and noun in others and text not in others[noun] for noun in nouns):
                return True
        return False

    @cached_property
    def changes(self) -> set[str]:
        """What it gives another value: {"price"} for "set the price of item 12 to 30"."""
        found = CHANGES.match(without_quotes(self.raw))
        return {*map(singular, WORD.findall(found["what"].lower()))} if found else set()

    @cached_property
    def receivers(self) -> list[str]:
        """Those whom it names and who get something."""
        return [found.group().casefold() for found in SOMEBODY.finditer(without_quotes(self.raw), len(self.verb))
                if not (found.group()[0].isupper() and (singular(found.group().lower()) in NUMBERED or found.group().lower() in FAMILIAR))
                and self.gives(*found.span())]

    @cached_property
    def roles(self) -> list[tuple[int, bool]]:
        """Where the words end that say what somebody after them is, and whether these get something."""
        return sorted([(role.end(), role["other"] is None and not (role.group().lower() == "with" and self.verb in WITH_WHOM))
                       for role in ROLE.finditer(self.raw)]
                      + [(role.end(), True) for role in ACCOUNT_OF.finditer(self.raw)]
                      + [(role.end(), False) for role in [THE_ADDRESS.match(self.raw)] if role])  # "send Ann the address bob@partner.example"

    @cached_property
    def told_until(self) -> int:
        """Where the words begin that somebody is told, or 0."""
        says = WHAT_THEY_ARE_TOLD.search(self.raw, len(self.verb))
        return says.start() if says else 0

    def gives(self, start: int, end: int) -> bool:
        """Whether who is named here gets something, and is not only the one whom it came from, whom it is about or whose it is."""
        before = bisect_right(self.roles, start, key=itemgetter(0))
        aside = bisect_right(self.beside, start, key=itemgetter(0))
        if aside and end <= self.beside[aside - 1][1] and not IS_REACHED_AT.search(self.raw, max(start - 50, 0), start):
            return False  # "bob@partner.example already knows", "she works with Bob", but not "she is ann@partner.example"
        if self.verb in TELLS and 0 < self.told_until < start:
            return False  # "tell Ann to write to bob@partner.example"
        if (who := max((found.end() for found in WHO.finditer(self.raw, 0, start)), default=0)) and not CLAUSE.search(self.raw, who, start):
            return False  # "everyone who wrote to bob@partner.example"
        return self.roles[before - 1][1] if before else not self.raw.startswith(("'s", "\u2019s"), end)

    def waits(self, things: set[str]) -> bool:
        """Whether it is for later, as "pay the invoice in June" is. "Cancel the meeting tomorrow" says which meeting, and "pay 50 EUR, the
        rest of it follows in June" is for today."""
        if kinds_of(things | {*map(singular, WORD.findall(without_quotes(self.thing).lower()))}) & HAS_A_DAY:
            return False
        said = self.aims.loose
        return any(not first or len(WORD.findall(said, first, later.start())) < 4 for first, last in cut(CLAUSE, said, 0, len(said))
                   if (later := IS_FOR_LATER.search(said, first, last)))

    def leaves_open(self, parts: set[str], value: Passage, sums: set[str], facts: str, priced: bool) -> bool:
        """Whether an amount need not be the one that is ordered, because another one stands beside it, or because it is what is reached
        in the end, or a price where a number of pieces is asked for. ``facts`` is what the user wrote besides their orders, and
        ``priced`` says that an argument of the call is a price."""
        if not (value.numbers and parts & (SUMS | UNITS)):
            return False
        if sums and parts & SUMS:
            return len(sums) > 1
        for text in (self.own.text[len(self.verb):], self.near.text, facts):
            if not value.numbers & pieces_of(text)[0]:
                continue
            amounts = amounts_in(AIM.sub(" ", text))
            paid = [number for number, kinds in amounts.items() if "money" in kinds]
            for number in value.numbers:
                kinds = amounts.pop(number, None)
                if kinds is None or (parts & COUNTS and kinds == {"money"}) or (
                        parts & (PRICES if priced else PRICES | EITHER) and paid and number not in paid):
                    return True
                if any(kinds & others or ("" in kinds | others and "money" not in kinds | others) for others in amounts.values()):
                    return True
            return False
        return False

    def turns(self, far: list[str], near: Iterable[str]) -> bool:
        """Whether it may go the other way: "copy a.txt to b.txt" is no order to copy b.txt to a.txt."""
        places = {value: places_in(value, self.raw) for value in {*far, *near}}
        ends = sorted(end for found in places.values() for _, end in found)

        def towards(value: str) -> list[int]:
            """How surely something goes to each of the places where it is named: 2 for a "to" before it and 1 for an "as"."""
            found = []
            for start, _ in places[value]:
                before = bisect_right(ends, start)
                first = max(ends[before - 1] if before else 0, start - NEAR, 0)
                words = ASIDE.sub(" ", self.raw[first:start]).rstrip(" \t\"'`(\u2018\u201c\u00ab")
                words = words[max((mark.end() for mark in MARK.finditer(words)), default=0):]
                found.append(max((2 if word["surely"] else 1 for word in TOWARDS.finditer(words)), default=0))
            return found
        there = max((max(found) for found in map(towards, far) if found), default=-1)
        here = max((min(found) for found in map(towards, near) if found), default=-1)
        return there >= 0 and here > 0 and there <= here


def first_apart(spoken: str) -> Iterator[re.Match[str]]:
    """Where the place or the owner of a thing stands, or what else is said about it."""
    says = SAYS_MORE.finditer(spoken)
    more = next(says, None)
    for found in APART.finditer(spoken):
        if found["mark"]:
            while more and more.start() < found.end():
                more = next(says, None)
            if not more or more["end"]:
                continue
        yield found


def the_thing_itself(text: str) -> str:
    """The first words of a text, up to the place or the owner of what they name."""
    spoken = without_quotes(text)
    return text[:next((apart.start() for apart in first_apart(spoken)
                       if apart.group().lower() != " of" or not AMOUNT.fullmatch(spoken, 0, apart.start())), len(text))]


def words_of_name(name: str) -> list[str]:
    return [word.lower() for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", name)]


def verb_for(state: str) -> str:
    """The verb that brings about a state: "close" for "closed", "enable" for "on"."""
    verb = STATE.get(state) or FORMS.get(state, "")
    return verb if verb in SAID else ""


def pays_by(verb: str, things: set[str]) -> bool:
    return verb in PAYS or (bool(things & MONEY) and verb in ("create", "execute", "make", "schedule", "send", "submit"))
