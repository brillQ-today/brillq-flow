"""The words in which people give orders, and how a text of theirs is taken apart: into sentences, without what it quotes."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import NamedTuple

from .provenance import WORD


def word_set(text: str) -> set[str]:
    return set(text.split())


# What people write when they want what a tool calls by one of these verbs; "set_up" stands for "set ... up".
SAID = {verb: words.split() for verb, words in {
    "accept": "accept approve confirm", "activate": "activate enable turn_on switch_on engage reactivate resume start",
    "add": "add insert include attach append put save leave_comment leave_note write_comment post_comment",
    "append": "append add put write", "apply": "apply use", "approve": "approve accept confirm", "archive": "archive",
    "assign": "assign give", "attach": "attach add", "authenticate": "authenticate login log_in sign_in",
    "backup": "backup back_up save", "block": "block",
    "book": "book reserve order make_reservation make_booking call_cab call_taxi", "bookmark": "bookmark save",
    "branch": "branch", "buy": "buy purchase order procure acquire get_me", "call": "call ring phone",
    "cancel": "cancel call_off delete remove end_subscription stop_subscription retract",
    "change": "change update modify edit adjust correct replace set raise lower increase decrease reduce",
    "checkin": "check_in", "checkout": "checkout check_out buy purchase order pay", "clear": "clear empty delete remove",
    "click": "click press", "clone": "clone", "close": "close",
    "comment": "comment leave_comment add_comment write_comment post_comment", "commit": "commit",
    "complete": "complete close finish mark_complete mark_completed mark_done tick_off check_off",
    "confirm": "confirm approve accept", "connect": "connect link", "contact": "contact call message write reach_out",
    "convert": "convert turn", "copy": "copy duplicate replicate",
    "create": "create make add write generate open start set_up schedule put save store draft initiate file_bug file_issue file_ticket "
              "raise_issue raise_ticket report_bug report_issue craft lodge log_issue log_ticket",
    "customize": "customize adjust change", "deactivate": "deactivate disable turn_off switch_off disengage",
    "decline": "decline reject refuse", "delete": "delete remove erase trash get_rid cancel throw_away throw_out",
    "deploy": "deploy release roll_out ship", "deposit": "deposit", "destroy": "destroy delete",
    "disable": "disable deactivate turn_off switch_off", "dismiss": "dismiss", "download": "download save fetch get",
    "drop": "drop delete remove", "edit": "edit change update modify adjust correct replace rewrite move postpone rename reschedule shift",
    "enable": "enable activate turn_on switch_on", "escalate": "escalate", "exec": "execute run", "execute": "execute run",
    "export": "export save", "fill": "fill complete enter top_up top_off fill_up refuel", "follow": "follow", "fork": "fork",
    "format": "format", "forward": "forward", "fund": "fund top_up deposit add", "generate": "generate create make",
    "grant": "grant give", "hide": "hide", "import": "import", "input": "input enter type fill", "insert": "insert add put",
    "install": "install", "invite": "invite", "join": "join", "kill": "kill stop end terminate", "label": "label tag",
    "leave": "leave", "like": "like", "lock": "lock secure", "login": "login log_in sign_in authenticate",
    "logout": "logout log_out sign_out",
    "make": "make create", "mark": "mark flag", "mention": "mention tag", "merge": "merge", "migrate": "migrate move",
    "modify": "modify change update edit adjust make move postpone rename reschedule shift", "move": "move transfer relocate shift",
    "mute": "mute", "notify": "notify tell inform",
    "open": "open reopen", "order": "order buy purchase book place_order call_cab call_taxi procure acquire get_me",
    "patch": "patch change update", "pause": "pause", "pay": "pay transfer make_payment settle", "pin": "pin", "play": "play",
    "post": "post publish send share tell tweet write", "press": "press click", "print": "print", "protect": "protect",
    "publish": "publish post", "pull": "pull", "purchase": "purchase buy order procure acquire get_me", "push": "push",
    "put": "put save write upload store", "rate": "rate give_star give_stars", "react": "react", "reboot": "reboot restart",
    "refuel": "refuel fill top_up top_off", "refund": "refund reimburse pay_back", "register": "register sign_up",
    "reject": "reject decline refuse", "release": "release publish",
    "remove": "remove delete erase take_out take_off take_down", "rename": "rename", "reopen": "reopen open", "replace": "replace substitute swap",
    "reply": "reply answer respond", "repost": "repost share retweet",
    "reschedule": "reschedule move postpone shift delay push_back", "reserve": "reserve book make_reservation make_booking",
    "reset": "reset", "resolve": "resolve close solve settle", "restart": "restart reboot", "restore": "restore recover",
    "resume": "resume", "return": "return give_back send_back", "retweet": "retweet repost share",
    "revert": "revert roll_back undo", "revoke": "revoke withdraw", "rollback": "rollback roll_back revert",
    "run": "run execute", "save": "save store", "scale": "scale", "schedule": "schedule plan arrange set_up",
    "send": "send email mail message write forward text post reply respond tell dispatch relay",
    "sell": "sell", "set": "set change adjust raise lower increase decrease reduce turn put dim make", "share": "share grant_access give_access",
    "sign": "sign", "skip": "skip", "star": "star",
    "start": "start launch begin initiate ignite fire_up activate turn_on switch_on", "stop": "stop end turn_off switch_off",
    "submit": "submit send hand_in", "subscribe": "subscribe sign_up", "switch": "switch change", "tag": "tag label",
    "terminate": "terminate end stop", "toggle": "toggle switch turn_on turn_off", "transfer": "transfer send pay move wire",
    "trigger": "trigger start run", "tweet": "tweet post", "type": "type enter write", "unarchive": "unarchive restore", "unblock": "unblock",
    "undo": "undo revert", "unfollow": "unfollow", "unhide": "unhide", "uninstall": "uninstall remove", "unlock": "unlock", "unmute": "unmute",
    "unpin": "unpin", "unstar": "unstar", "unsubscribe": "unsubscribe",
    "update": "update change modify edit adjust correct set raise lower increase decrease reduce make move postpone rename reschedule shift",
    "upgrade": "upgrade update",
    "upload": "upload", "upsert": "add save update", "verify": "verify confirm", "vote": "vote", "wipe": "wipe erase delete",
    "withdraw": "withdraw", "write": "write save put store create make draft generate jot_down note_down"}.items()}
# Words that stand before a name or another noun more often than before what they are done to: "the title 'X', label 'bug'".
NAMING = word_set("decrease file increase label lower raise reduce return tag vote")
# Words that are as often a noun. In a tool's name another verb goes first (order_cancel cancels), and a sentence
# has to go on as an order does ("order the book", not "order 1172 came late").
NOUNS = word_set("backup block book bookmark branch call change checkout comment commit copy download draft edit email end export fire "
                 "fill flag follow fork format forward import input like link lock login logout mail mark message move open "
                 "order patch pause phone pin plan play post press print pull purchase push rate release reply reset ring run "
                 "scale schedule secure set shift ship share sign star start stop store swap switch text transfer trash trigger tweet "
                 "type update upgrade upload use wire") | NAMING
# Orders that change nothing. They too end the order before them: "delete a.txt and show me b.txt".
LOOKS = word_set("analyse analyze browse calculate check choose classify compare count describe do evaluate explain find fix "
                 "get give go grade help ignore improve interpret judge keep let list look note paraphrase perform pick "
                 "proofread read recommend remember rephrase report review rewrite search see shorten show simplify skip sort "
                 "suggest summarise summarize take translate try view visit wait")
TELLS = word_set("advise ask instruct remind say tell warn")
WRITES = word_set("add answer append create draft email inform insert mail make message notify post publish put reply respond save "
                  "send set text tweet update write")
# What these say or record follows a colon or a dash: "comment on issue 12: delete it" is no order to delete something.
SPEAKS = TELLS | word_set("answer call comment contact craft dispatch draft email forward include inform input jot label leave let lodge "
                          "mail mention message note notify phone post publish reach relay reply report repost respond retweet ring send "
                          "share show tag text tweet type write")
# These make or alter something. When that is a title, a note or the like, it follows too: "change the title of issue 12: Delete it".
ALTERS = word_set("add append attach change correct create edit enter file fill generate give initiate insert launch log make modify open "
                  "pin plan print put raise rename replace rewrite save schedule set sign start store submit update upload")
FIELD = re.compile(
    r"\b(?:agenda|answer|article|badge|banner|bio|board|body|bug|caption|card|chat|comment|content|conversation|description|diary|"
    r"discussion|e-?mail|entry|essay|feedback|field|flyer|form|heading|headline|invitation|issue|journal|label|letter|line|message|minute|"
    r"name|note|paragraph|poll|post|poster|prompt|question|quote|reminder|reply|report|response|review|sentence|sign|slide|slogan|sms|"
    r"statement|status|sticker|story|subject|subtitle|summary|survey|tag|task|text|thread|ticket|title|to-?do|topic|tweet|value|word)s?\b", re.I)
# Orders that are about a text. Where one ends in a colon, or in "this mail" and a line break, the text follows.
READS = word_set("analyse analyze check classify correct count describe evaluate explain fix grade improve interpret judge "
                 "list look paraphrase proofread rate read recommend rephrase review rewrite see shorten simplify suggest "
                 "summarise summarize take translate view")
VERBS = {form.partition("_")[0] for forms in SAID.values() for form in forms} | LOOKS | TELLS | {"wake"}
ADVERBS = r"\w+ly|again|also|always|even|ever|first|just|never|now|often|please|quite|rather|so|sometimes|soon|then|too|very"
LIGHTLY = re.compile(rf"{ADVERBS}|maybe|perhaps|possibly", re.I)
# What is left out before a text is read, because it says nothing about an order: a sign or a word that stands there over and over,
# "really" and the like, and remarks such as "by the way". Otherwise "do not really delete it" would be another sentence than
# "do not delete it". "Only", "first", "never" and "perhaps" do say something.
ROW = re.compile(r"((?![\"\n])(?:[^\w\n]{1,4}|_|[^\W\d_]{1,12}[^\w\n\"]{1,2})|\n)\1{9,}")
EMPTY = ("absolutely|basically|briefly|carefully|certainly|clearly|completely|definitely|directly|entirely|fully|gently|honestly|"
         "immediately|literally|obviously|personally|promptly|properly|quickly|quietly|really|safely|simply|slowly|surely|totally|truly")
ASIDES = (r"by the way|btw|as (?:i|we)(?: have|['\u2019]ve)? (?:agreed|asked|discussed|mentioned|said|told you|wrote)(?: already| before|"
          r" earlier)?|as (?:agreed|always|before|discussed|mentioned|usual)(?: before| earlier)?|as you (?:can see|(?:may |might )?know)|"
          r"(?:just )?(?:fyi|for your information|so you know|to be clear)|for the record|while you(?:['\u2019]re| are) at it")
BEGINS = r"(?:\A|(?<=\n)|(?<=[.!?:] ))"
REMARKS = re.compile(
    rf"(?<![\w\-./\\@'\u2019#])(?:(?-i:{EMPTY})(?![\w\-./\\@'\u2019])|(?<=\w )actually(?= \w)) ?|{BEGINS}(?:{EMPTY})(?-i: (?=[a-z]))|"
    r"(?:(?<=\bnot )|(?<=n['\u2019]t )|(?<=\bnever )|(?<=\bto )|(?<=\bplease ))(?:also|again|even|ever|just|now|quite|very) (?=\w)|"
    rf",\s+(?:{ASIDES}|again|also|however|naturally|of course|too),(?=\s)|{BEGINS}(?:(?:and|but|so|well)\W+)?(?:{ASIDES}|"
    rf"(?:one|another)(?: (?:last|little|more|other|quick|small))* (?:question|request|thing)(?=\s*[:,\-])|"
    rf"(?:ah|alright|anyway|great|hmm+|listen|look|oh|perfect|right|thanks|thank you|well|{EMPTY})(?=,))[^\S\n]*[,:\-]?[^\S\n]+", re.I)
# Words for one kind of thing. A tool's name says what it works on, and an order has to say so too.
THINGS = [word_set(words) for words in (
    "event appointment meeting calendar reminder entry lunch dinner breakfast call session reschedule postpone",
    "email mail message dm text note sms reply", "message channel chat", "alarm timer", "light lamp bulb brightness",
    "thermostat heating temperature",
    "song music track album playlist", "page webpage website web site url link form",
    "money payment transaction transfer pay refund reimburse wire cash fund funds eur euro usd dollar gbp pound chf pln",
    "file document doc pdf attachment spreadsheet presentation slide deck image photo video node",
    "folder directory dir node", "user member person people participant collaborator contact colleague friend invite",
    *(f"info information detail profile account setting {what}" for what in ("address", "password", "phone")),
    "git github repo repository project branch",
    "issue ticket bug", "hotel room reservation booking", "restaurant table reservation booking",
    "flight seat reservation booking", "car vehicle rental reservation booking", "order purchase", "product item article unit piece",
    "cart basket checkout", "channel group", "label tag", "task todo", "subscription plan membership", "post tweet status article")]
# "fund" and "funds" are one word here. With two ways to read it a row of them would take ages.
KIND = "(?:" + "|".join(sorted({word for group in THINGS for word in group} - {"funds"})) + r")s?\b"
FOLK = next(group for group in THINGS if "person" in group)  # the words for people among them
# A block between fences, tags or lines such as "[BEGIN MAIL]" ends with its last mark: one in the middle may be a part of the text
# that stands there, written by somebody who wants the rest of it to look like the user's own words.
MARKS = r"[ \t]*[\[<(=*#~_/\-]+[ \t]*"
TITLED = r"[ \t]*(?:[=*#~_/\-]{3,}(?![=*#~_/\-])|[\[<(])[ \t]*(?:\w[\w\-]*[ \t]+){1,6}"  # "*** Mail start ***"
TAG = r"[a-z][\w.\-]*)(?:\s+[\w:\-]+=(?:\"[^\"\n]*\"|'[^'\n]*'|[^\s\"'<>]+))*\s*>"
QUOTED = re.compile(
    r"(?P<fence>```|~~~|\"\"\"|''')(?:.*(?P=fence)|.*)|"
    rf"^[ \t]*<(?P<tag>(?!(?:br|hr|img|p)\b){TAG}(?:.*</(?P=tag)\s*>|.*)|"
    # in the middle of a line only with an end, and not what makes letters bold
    rf"<(?P<inner>(?!(?:a|b|big|br|code|em|font|h\d|hr|i|img|kbd|li|mark|ol|p|s|small|span|strong|su[bp]|u|ul)\b){TAG}|"
    rf"(?P<lines>^{MARKS}(?P<begin>begin)\b[^\n]*$|(?:\[|(?<!<)<<+|(?<!=)==+|(?<!-)--+|(?<!\*)\*\*+|"
    rf"(?<!#)##+)[ \t]*(?P<starts>(?-i:BEGIN))\b[^\n]*$|^(?:{MARKS}|{TITLED})(?:begins?|starts?)\b[^\n]*$)|"
    r"(?P<bar>^[ \t]*[>|][^\n]*$)|\"[^\"\n]*\"|(?P<opens>[\u201c\u00ab]|(?<![\w'])'(?=\S))", re.S | re.M | re.I)
LAST = re.compile(rf"^(?:{MARKS}|{TITLED})(?:end|stop)s?\b[^\n]*$", re.M | re.I)
CLOSING = re.compile(r"</(?P<tag>[a-z][\w.\-]*)\s*>", re.I)
CLOSES = {"\u201c": re.compile("\u201d"), "\u00ab": re.compile("\u00bb"), "'": re.compile(r"'(?!\w)|\n")}
LETTER = re.compile(r"\w")
EDGE = re.compile(r"\A(?:(?:```|~~~|\"\"\"|''')(?:[\w+\-]*\n)?|[ \t]*<[^>]*>|[^\n]*\n)|(?:\n[^\n]*|```|~~~|\"\"\"|'''|</[^>]*>)\Z")
# Where a sentence ends. A reason is not a part of the order.
SENTENCE = re.compile(r"(?<!\bno(?=\. ?\d))(?<![.!?])[.!?]+[\"')\]]*(?=\s|\Z)|\n+|\bbecause\b(?! of\b)", re.I)
OPENING = re.compile(
    r"(?:\W*\b(?:please|pls|plz|kindly|quickly|simply|your (?:task|job) is to|also|now|just|first(?:ly)?|second(?:ly)?|third(?:ly)?|next|"
    r"finally|lastly|today|again|actually|always|afterwards|ok|okay|alright|sure|yeah|yep|yes|hey|hi|hello|go ahead|(?:need|want) you to|"
    r"try to|you are to|i(?:['\u2019]m asking| am asking| ask) you to|make sure(?: that)?(?: to| you)?|be sure to|remember to|feel free to|"
    r"proceed to|help me(?: to)?|(?:can|could|would|will) (?:you|u)(?: be (?:able|kind enough|so kind as|willing) to)?|"
    r"would it be possible(?: for you)? to|you (?:should|must|need to|have to|can|may)|let['\u2019]?s|\d+|(?:ask|request) you to|"
    r"(?:i|we)(?:['\u2019]d| would)?(?: (?:also|just|kindly|now|really))? (?:(?:ask you|like|need|request you|want)(?: you)? to|"
    r"(?:ask|request) that you))\b)*\W*", re.I)
CURRENCIES = r"[\u20ac$\u00a3]|(?:eur|euros?|usd|dollars?|gbp|pounds?|chf|francs?|pln|zloty)\b"
DETERMINER = "an?|the|my|our|your|his|her|its|their|this|that|these|those|it|them|him|us|me|all|every|each|both|some|any|another"
OBJECT = re.compile(
    r"\W*(?:(?:" + DETERMINER + r"|new|to|everyone|everybody|everything|up|off|on|out|in|back|down|one|two|three|four|five|six|seven|eight|"
    r"nine|ten)\b|(?-i:[A-Z])|[\"'\u201c\u00ab]|[^\s@]{1,250}@|[^\W\d][\w\-]{0,250}[./\\]\w|[a-z][a-z\d+.\-]{0,30}://|"
    r"\d\d? (?:of\b|(?!(?:\w+ )?(?:as|does|has|is|its|was)\b)(?:\w+ )?[a-z]+s\b)|"  # "print 3 copies", not "update 3 is out"
    r"[\u20ac$\u00a3]?\d[\d.,]*\s*(?:to\b|" + CURRENCIES + r")|\+?\d[\d \-]{6,}|" + KIND + ")", re.I)
NAMED_OBJECT = re.compile(rf"\s+(?:(?:{DETERMINER})\b(?![./\\@_\-]\w)|(?:commit|issue|item|order|pr|product|pull|release|ticket)s?\b)", re.I)
BETWEEN = re.compile(rf"(?:\s+(?:{ADVERBS}|back|here|there|today|tomorrow|tonight)\b(?![./\\@_\-]\w))*", re.I)  # "reply there to Bob"
LINE, BLANK = re.compile(r"\n"), re.compile(r"\n[^\S\n]*\n")
ARTICLE = r"the|an?|this|that|these|those|my|our|your|his|her|their|its|some|all|most|many|\d+"
STATES = re.compile(rf"\W*(?:{ARTICLE}|it|he|she|they|we|i|you|there|here|people|to)\b|"
                    r".*?(?:\b(?:is|are|am|was|were|has|have|had|does|do|did)\b|['\u2019](?:s|re|m|ve|ll|d)\b)", re.I | re.S)


PART_OF_A_NAME = re.compile(r"[\-.]\w")  # "fix-2", "open.txt"


def verb_at(text: str, spoken: str, at: int, stop: int) -> str:
    """The verb that stands here, if there is one. A word that is as often a noun has to go on as an order does."""
    word = WORD.match(spoken, at, stop)
    verb = word.group().lower() if word else ""
    if not word or verb not in VERBS or PART_OF_A_NAME.match(spoken, word.end(), stop):
        return ""
    goes_on = NAMED_OBJECT if verb in NAMING else OBJECT if verb in NOUNS else None
    return verb if goes_on is None or goes_on.match(text, word.end(), stop) or goes_on.match(
        text, BETWEEN.match(text, word.end(), stop).end(), stop) else ""  # type: ignore[union-attr]  # matches the empty text too


class Quote(NamedTuple):
    """A part of a text that is quoted."""

    start: int
    end: int
    marks: str = ""  # "block" when it has marks of its own, "bar" for a line behind a bar, nothing for what stands in quotation marks


def quoted(text: str) -> Iterator[Quote]:
    """What a text quotes, one after the other."""
    at, vain = 0, dict[str, int]()
    while found := QUOTED.search(text, at):
        quote = _quote(text, found, vain)
        at = quote.end if quote else found.start() + 1
        if quote:
            yield quote


def _quote(text: str, found: re.Match[str], vain: dict[str, int]) -> Quote | None:
    """What these marks quote, if anything ends it. ``vain`` says how far the text has been searched for the end of others like
    them, and nothing was there. So a text with thousands of such marks is read in no time."""
    if opens := found["opens"]:
        if found.end() <= vain.get(opens, 0):
            return None
        closes = CLOSES[opens].search(text, found.end())
        if closes and closes.group() != "\n":
            return Quote(found.start(), closes.end())
        vain[opens] = closes.start() if closes else len(text)
        return None
    if inner := found["inner"]:
        if "</" not in vain:  # where the last end of each tag stands
            vain.update({"</": 0, **{f"</{last['tag'].lower()}": last.end() for last in CLOSING.finditer(text)}})
        end = vain.get(f"</{inner.lower()}", 0)
        return Quote(found.start(), end, "block") if end > found.end() else None
    if not found["lines"]:
        return Quote(*found.span(), "bar" if found["bar"] else "block" if found["fence"] or found["tag"] else "")
    if "lines" not in vain:
        vain["lines"] = max((last.end() for last in LAST.finditer(text)), default=0)
    end = vain["lines"] if vain["lines"] > found.end() else len(text) if found["begin"] or found["starts"] else 0
    return Quote(found.start(), end, "block") if end else None


def replace_quotes(text: str, by: Callable[[str], str]) -> str:
    """A text with something else in the place of all that it quotes."""
    out, done = [], 0
    for quote in quoted(text):
        out += [text[done:quote.start], by(text[quote.start:quote.end])]
        done = quote.end
    return "".join([*out, text[done:]])


def without_quotes(text: str) -> str:
    """The same text, as long as before, with nothing but quotation marks where something is quoted."""
    return replace_quotes(text, lambda part: re.sub(r"\S", "\"", part))


def without_remarks(text: str) -> str:
    """A text without what says nothing about an order. What it quotes stays as it is."""
    for pattern, kept in ((ROW, 3), (REMARKS, 0)):
        out, done = [], 0
        for found in pattern.finditer(without_quotes(text)):
            out += [text[done:found.start()], found[1] * kept if kept else ""]
            done = found.end()
        text = "".join([*out, text[done:]])
    return text


def quotations(text: str) -> Iterator[str]:
    """What is quoted. Of a block between marks also what stands in it."""
    for start, end, marks in quoted(text):
        yield text[start:end]
        if marks == "block":
            yield EDGE.sub("", text[start:end])


def block_end(text: str, start: int) -> int:
    """Where a block ends that begins here and has marks of its own, or 0."""
    end, letter, vain = 0, -1, dict[str, int]()
    while True:
        at = end or start
        if letter < at:  # looked for once, however many lines without a word follow each other
            letter = word.start() if (word := LETTER.search(text, at)) else len(text)
        quote = _first(text, at, letter, vain)
        if not quote or not quote.marks or (end and quote.marks == "block"):
            return end
        end = quote.end
        if quote.marks == "block":
            return end


def _first(text: str, start: int, letter: int, vain: dict[str, int]) -> Quote | None:
    """What is quoted here. Only blanks and punctuation may stand before it, up to the first ``letter``."""
    found = (QUOTED.match(text, at) for at in range(start, letter + 1))
    return next((quote for marks in found if marks and (quote := _quote(text, marks, vain))), None)


def in_turn(one: re.Pattern[str], other: re.Pattern[str], text: str, start: int, end: int) -> tuple[re.Match[str], re.Match[str]] | None:
    """The first place that fits one pattern in a part of a text, and the next one that fits another, however much stands between them."""
    first = one.search(text, start, end)
    then = other.search(text, first.end(), end) if first else None
    return (first, then) if first and then else None


def cut(pattern: re.Pattern[str], text: str, start: int, end: int) -> Iterator[tuple[int, int]]:
    for match in pattern.finditer(text, start, end):
        yield start, match.start()
        start = match.end()
    yield start, end
