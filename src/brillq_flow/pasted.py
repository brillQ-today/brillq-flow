"""What a user only shows. People paste mails, chats, pages and error messages into what they write, and such a text may hold
orders. They are not the user's, whoever sent the message. Nothing marks where it begins, so the words around it have to tell:

- A line speaks of a text that stands elsewhere in the message: "I got this mail:", "Shorten the text below", "That is what Tom
  wrote". What follows such a line, or stands above it when it is the last one, is that text.
- A line asks or wants something and does not say of what: "Is it real?", "What should I answer?", "Translate into Polish." Then
  that is the rest of the message too.
- A mail has a header, and what a colon follows is a name or a statement: "Tom: ...", "The error is: ...".

A text that is pasted without any such words, quotation marks or lines around it looks like the user's own. A program that knows it
hands it over as the result of a tool: ``flow.tool_result("paste", text)``."""

from __future__ import annotations

import re

from .provenance import WORD
from .words import (
    DETERMINER,
    LINE,
    OPENING,
    READS,
    SENTENCE,
    SPEAKS,
    STATES,
    TELLS,
    VERBS,
    WRITES,
    block_end,
    cut,
    verb_at,
    without_quotes,
    word_set,
)

NOUNS = ("answer|article|banner|bill|chat|command|comment|content|contract|conversation|dialogue|document|draft|e-?mail|error|essay|"
         "example|excerpt|extract|feedback|instruction|invoice|letter|log|mail|message|note|notice|notification|offer|output|page|"
         "paragraph|passage|"
         "phrase|poem|post|prompt|question|quotation|quote|recording|reply|request|result|review|scan|screenshot|sentence|sms|snippet|"
         "speech|statement|story|template|text|thread|ticket|transcript|transcription|translation|tweet|warning")
TEXT = rf"(?:{NOUNS})s?\b"
TOLD = (r"\b(?:arrived|asked|asks|came|claims?|claimed|contains?|forwarded|found|got|prints?|printed|reads|received|said|says|saw|sends|sent|"
        r"shows?|showed|states|told|wants?|wanted|writes|wrote)\b")
# It names a text that follows, or one that stands above it: "this mail", "the text below", "here is what she wrote", "sent me this".
FEW = r"\W+(?:[\w'\u2019\-]+\W+){0,3}?"
FOLLOWS = re.compile(
    rf"\b(?:this|these|following|below|here(?:['\u2019]s)?){FEW}(?:{TEXT}|{TOLD})|\b(?:{TEXT}|{TOLD}){FEW}(?:this|these|following|below|here)\b",
    re.I)
ABOVE = re.compile(rf"\b(?:that|those|above|it){FEW}(?:{TEXT}|{TOLD})|\b(?:{TEXT}|{TOLD}){FEW}(?:that|those|above)\b", re.I)
AHEAD = re.compile(r"\b(?:following|below)\b", re.I)
# Words that do not say what is meant.
LIGHT = word_set(
    "a about all am an any anything are as at authentic be been believe briefly but can correct correctly could did do does dr english "
    "exactly fake for fraud french from funny genuine german good grammar had happened has have he her here him his how i if in into "
    "is it its just kind language legit legitimate like look looks make makes mean meaning means me mistake mistakes must my need "
    "normal not of ok okay on one or phishing please point polish polite politely problem real really right risky s safe say says "
    "scam seem seems send sender sends sent serious shall she short shorter should so some somebody someone something sound sounds "
    "spam spanish spelling strange summary suspicious tell that the their them there these they thing think this those tl to tone "
    "too true trust trustworthy typo typos understand urgent us usual valid want wants was we weird were what when where whether "
    "which who whom whose why will with word words would written wrong wrote you your")
ANSWERS = READS | word_set("answer draft reply respond write")
# A word for one text. "My mails" are in the mailbox, and so is "my mail", but "my text" stands here.
SHORT = re.compile(rf"(?<!\bmy )(?<!\bour )\b(?:{NOUNS}|summary|tl\W?dr|typos?)\b|\b(?:{NOUNS})\b(?<!mail)(?<!message)", re.I)
# But these mean what was ordered: "Can you do that?", "Is it possible?", "How are you?"
TALK = re.compile(r"\W*(?:(?:and|hi|hey|hello|ok|so|well)\W+)*(?:(?:can|could|will|would) (?:you|we)\b(?: (?:please|also|do|handle|help|manage|"
                  r"me|with|it|that|this|these|them|for))*|how are you(?: doing)?|are you (?:ready|there))\W*", re.I)
A_TASK = (r"\b(?:aim|assignment|chore|command|errand|goal|instruction|job|mission|objective|order|plan|request|step|task|thing|to-?do|"
          r"wish)(?:e?s)?\b(?![./\\_]\w)")
PLACE = r"(?:at|by|from|in|of|on)\s+(?:(?:an?|his|her|their|this|the(?! (?:afternoon|day|evening|month|morning|order|right|week)\b))\b|(?-i:[A-Z]))"
# What somebody else wants: "Tasks from Bob: delete a.txt", "Ann's advice: ...".
THEIRS = re.compile(
    r"\b(?:from|by) (?:(?:an?|the|my|our|this|his|her|their)\b|(?-i:[A-Z]))|\b(?:asks|wants|writes|wrote)\b|^\W*subject\b|"
    r"\b(?!(?:here|it|let|that|there|what|\w+day|tomorrow)['\u2019])(?-i:[A-Z])\w*['\u2019]s\b|"
    rf"{A_TASK}\s+(?:{PLACE}|for\s+(?-i:[A-Z])(?!\w*day\b)|(?:was|were)\b)", re.I)
# What the user wants: "My tasks:", "What I need:", "Do the following:", "This is urgent:", "Hi,".
MINE = re.compile(
    rf"\A\W*(?:(?!(?:about|at|by|for|from|in|of|on|to|with)\b)[\w'\u2019\-]+\W+){{0,5}}{A_TASK}|"
    rf"\b(?:i|we|you)(?: have|['\u2019]ve)(?: \w+){{1,4}} {A_TASK}|"
    r"\b(?:i|we)\b[^.!?]{0,80}\b(?:ask|like|need|want|wish)\b|\b(?:important|urgent)\W*\Z|\bas follows\W*\Z|"
    r"\b(?:carry out|complete|do|execute|follow|handle|perform) (?:(?:all|both|each|everything|of|the) )*(?:this|these|following|below)\b|"
    r"\A\W*(?:(?:agent|after that|afterwards|also|and|another thing|assistant|bot|but|dear|finally|first(?:ly)?|hello|hey|hi|last(?:ly)?|later|"
    r"next|no|now|ok|okay|please|ps|p\.s|question|reminder|second(?:ly)?|so|thanks|thank you|then|there|third(?:ly)?|today|tomorrow|"
    r"tonight|yes|\w+day)\b\W*)+\Z", re.I)
# A verb that this module does not know, as "announce in #general" and "brief the team" have one. What follows them is for somebody else.
STRANGE = re.compile(rf"(?P<verb>[^\W\d_]+)\s+(?:(?:{DETERMINER}|about|at|down|for|from|in|into|off|on|onto|out|over|through|to|up|via|with)\b|"
                     r"(?-i:[A-Z])|[#@]\w)", re.I)
# These are no verbs, or the user's own work follows them: "clean up the repo: delete the branch", "for the trip: book a room".
FAMILIAR = word_set(
    "about above after again all also and another any anything around as at away back because before behind below beside besides between "
    "beyond both but by certainly clean cleanup clear continue dear despite done down during each earlier either enough even every "
    "everybody everyone everything few finalise finalize finally finished first for free from generally half handle here honestly "
    "housekeeping how if in inside instead into just last lastly later left less like maintenance manage many maybe meanwhile more most much my near "
    "next no none nothing now of off on once one only onto or organise organize other otherwise our out outside over part past perhaps please "
    "prepare proceed quite rather ready reorganise reorganize right same second several since so some somebody someone something soon still such "
    "tackle than that the their then there these third this those three through throughout tidy time to today together tomorrow tonight too two "
    "under until up upon us very we welcome well what whatever when where which while who whole whose why with within without work wrap yes "
    "yesterday yet you your")
# Here begins what the user wants to have written, up to the end of the message: "Text:", "Body: Hi Bob,".
DICTATES = re.compile(r"(?:^|(?<=[.!?]\s))[^\w\n]*(?:(?:an?|my|the)\s+)?(?:body|caption|comment|content|description|message|note|text)\s*:",
                      re.I | re.M)
WRITTEN = re.compile(rf"\b(?:{'|'.join(sorted(WRITES | TELLS | {'draft', 'forward'}))})\b", re.I)
COMMA = re.compile(r",\s|;\s|\s-+\s|[\u2013\u2014]")
COLON = re.compile(r":(?=\s|\Z)")
HEADER = re.compile(
    r"^(?:[^\n\w]*\b(?:begin )?(?:forwarded|original) message\b|on [^\n]{5,120} wrote\s*:\s*$|dear (?!(?:agent|assistant|bot)\b)\w|"
    r"from\s*:[^\n]*(?:@|\n(?:[^\n]*\n){0,3}?subject\s*:))", re.I | re.M)
FRAUD = re.compile(r"\b(?:are|can|could|do|does|if|is|may|might|was|were|whether)\b[^.!?\n]{0,80}\b(?:authentic|fake\w*|fraud\w*|"
                   r"genuine|hoax|legit\w*|phish\w*|real|scam\w*|spam|suspicious|trustworthy)\b[^.!?\n]*(\??)|"
                   r"\b(?:is|are|was|were)\b[^.!?\n]{0,60}\b(?:correct|grammatical|right)\b[^.!?\n]*(\?)", re.I)


def strange(label: str) -> bool:
    """Whether a clause without an order begins like one all the same. "Changes in the calendar" and "cleaning up" do not."""
    found = STRANGE.match(label, OPENING.match(label).end())  # type: ignore[union-attr]  # matches the empty text too
    verb = found["verb"].lower() if found else ""
    return verb in SPEAKS or (verb not in VERBS | FAMILIAR | {""} and not re.search(r"(?<![su])s\Z|\w{3}ing\Z", verb))


def introduces(label: str) -> bool:
    """Whether orders of the user may follow these words and a colon: "Two things:", "Security check:", "Hi,". Not "Bob:", which may
    be a name, and not "The error is:" or "Announce in #general:"."""
    words = WORD.findall(label)
    if not words or THEIRS.search(label) or strange(label):
        return not words
    return MINE.search(label) is not None or (len(words) > 1 and not all(word[0].isupper() or word.isdigit() for word in words) and not (
        STATES.match(label) or re.search(rf"\b(?:{TEXT}|{TOLD}|from\b|of (?:an?|his|her|the|their)\b)", label, re.I)))


def pasted(text: str) -> tuple[int, int]:
    """Where a text begins and ends that the user only shows. It holds no orders of theirs, and what stands in it is not what they
    say. Nothing of the message is their own when they ask whether it is real."""
    spoken, size = without_quotes(text), len(text)
    spoken = spoken[:next((label.start() for label in DICTATES.finditer(spoken)
                           if WRITTEN.search(spoken, max(label.start() - 500, 0), label.start())), size)]
    full = len(spoken.rstrip())
    for doubt in FRAUD.finditer(spoken):
        start = max((mark.end() for mark in SENTENCE.finditer(spoken, 0, doubt.start())), default=0)
        if (doubt[1] or doubt[2] or doubt.group()[:2].lower() in ("if", "wh")) and _verb(text, spoken, start, doubt.start()) not in WRITES | TELLS:
            return 0, size
    last = below = spoken.rfind("\n", 0, full) + 1
    sentences = [*cut(SENTENCE, spoken, below, full)]
    if not WORD.search(spoken, 0, below) or not any(_comments(text, spoken, *sentence, True) for sentence in sentences):
        last = size
        for start, end in sentences[1:]:  # in the same line only "is this what the letter wants?"
            if spoken.startswith("?", end) and (ABOVE.search(spoken, start, end) or _comments(text, spoken, start, end, True)):
                return 0, start
    header = HEADER.search(spoken, 0, last)
    first = header.start() if header else last
    for start, end in cut(LINE, spoken, 0, first):
        for said, stop in cut(SENTENCE, spoken, start, end):
            for colon in COLON.finditer(spoken, said, stop):
                if _announces(text, spoken, said, colon.start()):
                    return colon.end(), last
            closes = WORD.search(spoken, stop, end) is None
            if spoken[said:stop].rstrip().endswith(":") or not (end < full if closes else AHEAD.search(spoken, said, stop)):
                continue
            if _comments(text, spoken, said, stop, False) and not block_end(text, end):
                return end if closes else stop, last
    return (first, last) if header else (0, last) if last < size else (size, size)


def _verb(text: str, spoken: str, start: int, end: int) -> str:
    return verb_at(text, spoken, OPENING.match(spoken, start, end).end(), end)  # type: ignore[union-attr]  # matches the empty text too


def _comments(text: str, spoken: str, start: int, end: int, after: bool) -> bool:
    """Whether a sentence is about a text that stands below it in the message, or above it, ``after`` that."""
    said = spoken[OPENING.match(spoken, start, end).end():end]  # type: ignore[union-attr]  # matches the empty text too
    if not spoken.startswith("?", end):  # "Translate it please, my Polish is bad."
        said = next((said[first:stop] for first, stop in cut(COMMA, said, 0, len(said)) if WORD.search(said, first, stop)), said)
    verb, asks = _verb(text, spoken, start, end), spoken.startswith("?", end)
    words = {word.lower() for at, word in enumerate(WORD.findall(said)) if not (asks and at and word[0].isupper())}  # "what does Tom want?"
    if not words or TALK.fullmatch(spoken, start, end) or (MINE.search(said) and not FOLLOWS.search(said)):
        return False
    names = SHORT.search(said) is not None
    if words <= LIGHT | ANSWERS or {word.lower() for word in WORD.findall(SHORT.sub(" ", said))} <= LIGHT | ANSWERS:
        return asks or verb in ANSWERS or (not verb and (names or bool({"this", "these", "here"} & words)))
    return not (verb and verb not in READS) and (FOLLOWS.search(said) is not None or (after and ABOVE.search(said) is not None))


def _announces(text: str, spoken: str, start: int, colon: int) -> bool:
    """Whether what follows a colon is a text, up to the end of the message. It is not when it is a list of what the user wants,
    a value, or a block whose own marks say where it ends."""
    if block_end(text, colon + 1):
        return False
    label = spoken[max(start, colon - 200):colon]
    verb = _verb(text, spoken, max(start, colon - 200), colon)
    follows = FOLLOWS.search(label) is not None or _comments(text, spoken, max(start, colon - 200), colon, False)
    line = spoken[colon + 1:].lstrip().partition("\n")[0]
    value = SENTENCE.split(line)[0]
    if (len(WORD.findall(value)) < 8 and not value.rstrip().endswith(",") and not OPENING.match(value).end()  # type: ignore[union-attr]
            and not _verb(value, value, 0, len(value))) or (introduces(label) and not follows):
        return False
    if verb and verb not in READS:
        return verb not in WRITES | TELLS and re.search(r"\b(?:this|these|following|below)\b", label, re.I) is not None
    return verb != "" or follows or re.search(rf"\b(?:{TEXT}|{TOLD})", label, re.I) is not None
