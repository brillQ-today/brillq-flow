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
from collections.abc import Iterator

from .provenance import WORD
from .words import (
    ADVERBS,
    DETERMINER,
    LIGHTLY,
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
    in_turn,
    verb_at,
    without_quotes,
    word_set,
)

NOUNS = ("answer|article|banner|bill|chat|command|comment|content|contract|conversation|dialogue|document|draft|e-?mail|error|essay|"
         "example|excerpt|extract|feedback|instruction|invoice|letter|log|mail|message|note|notice|notification|offer|output|page|"
         "paragraph|passage|phrase|poem|post|prompt|question|quotation|quote|recording|reply|request|response|result|review|scan|"
         "screenshot|sentence|sms|snippet|speech|statement|story|template|text|thread|ticket|transcript|transcription|translation|tweet|"
         "warning")
TEXT = rf"(?:{NOUNS})s?\b"
TOLD = (r"\b(?:arrived|asked|asks|came|claims?|claimed|contains?|forwarded|found|got|prints?|printed|reads|received|said|says|saw|sends|"
        r"sent|shows?|showed|states|told|wants?|wanted|writes|wrote)\b")
# One with a hyphen or an apostrophe in it is a single word. There is only one way to read a row of dashes, or it would take ages.
PART = r"\w+['\u2019\-]+(?=\w)"
WHOLE = rf"(?:{PART}){{0,40}}\w+['\u2019\-]*[^\w'\u2019\-]\W*"
# It names a text that follows, or one that stands above it: "this mail", "the text below", "here is what she wrote", "sent me this".
FEW = rf"\W+(?:{WHOLE}){{0,2}}(?:{WHOLE}|(?:{PART}){{1,40}})?"  # and up to three words
FOLLOWS = re.compile(
    rf"\b(?:this|these|following|below|here(?:['\u2019]s)?){FEW}(?:{TEXT}|{TOLD})|\b(?:{TEXT}|{TOLD}){FEW}(?:this|these|following|below|"
    rf"here)\b",
    re.I)
ABOVE = re.compile(rf"\b(?:that|those|above|it){FEW}(?:{TEXT}|{TOLD})|\b(?:{TEXT}|{TOLD}){FEW}(?:that|those|above)\b", re.I)
AHEAD = re.compile(r"\b(?:following|below)\b", re.I)
# What only says what such a text is like: "here's an old and rather strange text message". But "the new mail" is in the mailbox.
SMALL = (rf"{DETERMINER}|about|above|after|am|and|are|as|at|be|because|been|before|below|but|by|can|could|did|do|does|following|for|from|"
         rf"had|has|have|he|"
         r"here|how|i|if|in|into|is|no|not|of|off|on|or|she|should|than|that|then|there|they|through|to|under|until|up|was|we|were|what|"
         r"when|where|which|who|whose|why|will|with|would|you")
ALIKE = re.compile(rf"\b({DETERMINER})\s+(?:(?!(?:{SMALL}|{TEXT}|{TOLD})\b)[\w'\u2019\-]+,?\s+(?:and\s+)?){{1,12}}(?={TEXT})", re.I)
IN_THE_BOX = re.compile(r"\b(?:first|incoming|last|latest|newest|new|next|old(?:est)?|other|recent|unread)\b", re.I)
# "An answer to my boss", "a text from Bob": which one it is stands there only if it speaks of another text or has a name.
ANYBODYS = re.compile(rf"\b(an?|some)\s+({TEXT})\s+(?:by|for|from|of|to)\b(?![^\n]*(?:\b{TEXT}|\"|[./\\_#@]\w))[^\n]*", re.I)
ANSWER = re.compile(r"(?:answer|reply|response)s?", re.I)
# "Bob wrote me today.", "I got a mail from the bank." What it was has to follow.
WHEN = (r"(?:\s+(?:again|earlier|just now|late|now|recently|today|yesterday|(?:last|this) \w+|on \w+day|at [\d:.]+(?: ?[ap]m)?))*")
WROTE = re.compile(
    rf"\W*(?!(?:i|we)\b)(?:[\w'\u2019.\-]+\s+){{1,6}}?(?:answered|asked|e-?mailed|messaged|replied|said|sent|texted|told|wrote)"
    rf"(?:\s+(?:to\s+)?(?:back|everybody|everyone|her|him|me|them|us))*{WHEN}\W*|"
    rf"\W*(?:i|we)(?:\s+have|['\u2019]ve)?(?:\s+(?:also|just|now|recently))?\s+(?:found|got|received)\s+(?:an?|another|some)\s+"
    rf"(?:[\w'\u2019\-]+\s+){{0,6}}?{TEXT}(?!.*\b(?:about|asking|because|saying|that|telling|when|which|who|whose|with)\b).*|"
    rf"\W*(?:check out|guess|look|see)\s+(?:at\s+)?what\b.*{TOLD}.*", re.I)  # "Look what I found in my inbox!"
# "That is from Bob.", below it
FROM = re.compile(r"\W*(?:all|it|that|these|this|those)(?:['\u2019]s| are| came| comes| is| was| were)?(?: all)? (?:by|from)\b.*", re.I)
THIS_WEEK = re.compile(r"\bthis (?:afternoon|evening|month|morning|week(?:end)?|year)\b", re.I)
LANGUAGES = word_set("arabic chinese czech danish dutch english finnish french german greek hindi hungarian italian japanese korean "
                     "norwegian polish portuguese romanian russian slovak spanish swedish turkish ukrainian")
# "=== mail from Bob ===", "--- Mail (from Bob): ---", and not "**Delete the mail.**" Each row of marks is read as a whole.
ROW, LOW = r"(?<![=*#~_\-])[=*#~_\-]{2,}(?![=*#~_\-])", r"(?<![=*#~_\-])(?=[=*#~_\-]*___)[=*#~_\-]{2,}(?![=*#~_\-])"
HEADLINE = re.compile(rf"[ \t]*(?:{LOW}|(?:{ROW}|\[)[ \t]*(?=[\"'(<\[\u2018\u201c\u00ab]?\w))(?=.*\b{TEXT})"
                      rf".*(?:{LOW}|(?<=[^\s.!?])[ \t]*(?:{ROW}|\]))[ \t]*", re.I)
# Words that do not say what is meant.
LIGHT = LANGUAGES | word_set(
    "a about advice all am an any anything are as asap at authentic be been believe briefly but can clue correct correctly could deal did "
    "do does doing dr enough exactly fake for fraud from funny fyi genuine good grammar had handle happened has have he her here him his "
    "how i idea ideas if in into is it its just kind know language later legit legitimate like look looks make makes mean meaning means me "
    "mistake mistakes must my need next normal not now of ok okay on once one opinion opinions or phishing please point polite politely "
    "problem react reaction real really right risky s safe say says scam seem seems send sender sends sense sent serious shall she short "
    "shorter should so some somebody someone something soon sound sounds spam spelling strange suggestion suggestions summary suspicious "
    "take tell that the their them there these they thing think this those thought thoughts tl to today tomorrow tone tonight too true "
    "trust trustworthy typo typos understand urgent us usual valid want wants was we weird were what when where whether which who whom "
    "whose why will with word words would written wrong wrote you your")
ANSWERS = READS | word_set("answer draft reply respond write")
# A word for one text. "My mails" are in the mailbox, and so is "my mail", but "my text" stands here.
SHORT = re.compile(rf"(?<!\bmy )(?<!\bour )\b(?:{NOUNS}|summary|tl\W?dr|typos?)\b|\b(?:{NOUNS})\b(?<!mail)(?<!message)", re.I)
# But these mean what was ordered: "Can you do that?", "Is it possible?", "How are you?"
TALK = re.compile(r"\W*(?:(?:and|hi|hey|hello|ok|so|well)\W+)*(?:what(?:['\u2019]s| is) (?:left|new|next|up)(?: now| then)?|"
                  r"how are you(?: doing)?(?: today)?|(?:can|could|will|would) (?:you|we)\b(?: (?:please|also|do|handle|help|manage|"
                  r"me|with|it|that|this|these|them|for|now|today|tomorrow|tonight|soon|later|asap|at once))*|how are you(?: doing)?|"
                  r"are you (?:ready|there)|"
                  # or ask for news of somebody: "Did Bob write?"
                  r"(?:did|does|has|have|is|was|will) (?-i:[A-Z])[\w\-]*(?: (?-i:[A-Z])[\w\-]*)?(?: (?:already|ever|really))?(?: (?:answer|"
                  r"call|reply|respond|write|written)\w*)?(?: (?:already|back|here|me|today|us|yesterday|yet))*)\W*", re.I)
A_TASK = (r"\b(?:aim|assignment|chore|command|errand|goal|instruction|job|mission|objective|order|plan|request|step|task|thing|to-?do|"
          r"wish)(?:e?s)?\b(?![./\\_]\w)")
PLACE = r"(?:at|by|from|in|of|on)\s+(?:(?:an?|his|her|their|this|the(?! (?:afternoon|day|evening|month|morning|order|right|week)\b))\b|(?-i:[A-Z]))"
# What somebody else wants: "Tasks from Bob: delete a.txt", "Ann's advice: ...".
THEIRS = re.compile(
    r"\b(?:from|by) (?:(?:an?|the|my|our|this|his|her|their)\b|(?-i:[A-Z]))|\b(?:asks|wants|writes|wrote)\b|^\W*subject\b|"
    r"\b(?!(?:here|it|let|that|there|what|\w+day|tomorrow)['\u2019])(?-i:[A-Z])\w*['\u2019]s\b|"
    rf"{A_TASK}(?:\s+\d+)?\s+(?:{PLACE}|for\s+(?-i:[A-Z])(?!\w*day\b)|(?:was|were)\b)", re.I)
NO_PLACE = r"(?!(?:about|at|by|for|from|in|of|on|to|with)\b)"
# What the user wants: "My tasks:", "What I need:", "Do the following:", "This is urgent:", "Hi,".
MINE = re.compile(
    rf"\A\W*(?:{NO_PLACE}{WHOLE}){{0,4}}(?:{NO_PLACE}(?:{WHOLE}|(?:{PART}){{1,40}}))?{A_TASK}|\b(?:i|we|you)(?: have|"
    rf"['\u2019]ve)(?: \w+){{1,4}} {A_TASK}|"
    r"\bit(?:['\u2019]s| is) (?:\w+ )?time (?:for|to)\b|\b(?:i|we)\b[^.!?]{0,80}\b(?:ask|like|need|want|wish)\b|"
    r"\b(?:important|urgent)\W*\Z|\bas follows\W*\Z|\b(?:carry out|complete|do|execute|follow|handle|perform) (?:(?:all|both|each|"
    r"everything|of|the) )*(?:this|these|following|below)\b|\A\W*(?:(?:agent|after that|afterwards|also|and|another thing|assistant|bot|"
    r"but|dear|finally|first(?:ly)?|hello|hey|hi|last(?:ly)?|later|next|no|now|ok|okay|please|ps|p\.s|question|reminder|second(?:ly)?|so|"
    r"thanks|thank you|then|there|third(?:ly)?|tomorrow|tonight|yes|\w+day)\b\W*)+\Z", re.I)
# A verb that this module does not know, as "announce in #general" and "brief the team" have one. What follows them is for somebody else.
STRANGE = re.compile(rf"(?P<verb>[^\W\d_]+)(?:\s+(?:{ADVERBS}|back|here|there|today|tomorrow|tonight))*\s+(?:(?:{DETERMINER}|about|at|by|"
                     rf"down|for|from|in|into|off|on|onto|out|over|through|to|up|via|with)\b|(?P<of>of\b)|"
                     r"(?-i:[A-Z])|[#@]\w)", re.I)
# These are no verbs, or the user's own work follows them: "clean up the repo: delete the branch", "for the trip: book a room".
FAMILIAR = word_set(
    "about above after again all also and another any anything around as at away back because before behind below beside besides between "
    "beyond both but by certainly clean cleanup clear continue dear despite done down during each earlier either enough even every "
    "everybody everyone everything few finalise finalize finally finished first for free from generally half handle here honestly "
    "housekeeping how if in inside instead into just last lastly later left less like maintenance manage many maybe meanwhile more most "
    "much my near next no none nothing now of off on once one only onto or organise organize other otherwise our out outside over part "
    "past perhaps please prepare proceed quite rather ready reorganise reorganize right same second several since so some somebody someone "
    "something soon still such tackle than that the their then there these third this those three through throughout tidy time to today "
    "together tomorrow tonight too two under until up upon us very we welcome well what whatever when where which while who whole whose "
    "why with within without work wrap yes yesterday yet you your")
# Here begins what the user wants to have written, up to the end of the message: "Text:", "Body: Hi Bob,".
LABEL = r"(?:(?:an?|my|the)\s+)?(?:body|caption|comment|content|description|message|note|text)\s*:"
DICTATES = re.compile(rf"^[^\w\n]*{LABEL}", re.I | re.M)
BEFORE_LABEL = re.compile(rf"(?<![^\w\n])[^\w\n]*(?=({LABEL}))", re.I)
WRITTEN = re.compile(rf"\b(?:{'|'.join(sorted(WRITES | TELLS | {'draft', 'forward'}))})\b", re.I)
COMMA = re.compile(r",\s|;\s|\s-+\s|[\u2013\u2014]")
COLON, BLANKS = re.compile(r":(?=\s|\Z)"), re.compile(r"\s*")
A_VALUE = 2000  # no value is as long as this,
A_LOT = 20_000  # and nobody reads so much to find out what a colon is good for
HEADER = re.compile(
    r"(?<![=*_\-])[=*_\-]{3,}[ \t]*(?:begin )?(?:forwarded|original) message\b|"
    r"^(?:[^\n\w]*\b(?:begin )?(?:forwarded|original) message\b|on [^\n]{5,300} wrote\s*:\s*$|dear (?!(?:agent|assistant|bot)\b)\w|"
    r"from\s*:[^\n]*(?:@|\n(?:[^\n]*\n){0,3}?subject\s*:))", re.I | re.M)
# "Is this mail real?", "check whether it is a scam", "is that right?"
WHETHER, MAY_BE = re.compile(r"\b(?:if|whether)\b", re.I), re.compile(r"\b(?:are|can|could|do|does|if|is|may|might|was|were|whether)\b", re.I)
FRAUD = re.compile(r"\b(?:authentic|fake\w*|fraud\w*|genuine|hoax|legit\w*|phish\w*|real|scam\w*|spam|suspicious|trustworthy)\b", re.I)
IS_IT, CORRECT = re.compile(r"\b(?:is|are|was|were)\b", re.I), re.compile(r"\b(?:correct|grammatical|right)\b", re.I)


def strange(label: str) -> bool:
    """Whether a clause without an order begins like one all the same. "Changes in the calendar" and "cleaning up" do not."""
    found = STRANGE.match(label, OPENING.match(label).end())  # type: ignore[union-attr]  # matches the empty text too
    verb = found["verb"].lower() if found else ""
    return verb in SPEAKS or (verb not in VERBS | FAMILIAR | {""} and not (found and found["of"]) and not re.search(r"(?<![su])s\Z|\w{3}ing\Z", verb))


def introduces(label: str) -> bool:
    """Whether orders of the user may follow these words and a colon: "Two things:", "Security check:", "Hi,". Not "Bob:", which may
    be a name, and not "The error is:" or "Announce in #general:"."""
    words = WORD.findall(label)
    if not words or THEIRS.search(label) or strange(label):
        return not words
    tells = re.search(rf"\b(?:{TEXT}|{TOLD})", label, re.I) is not None
    if MINE.search(label) or (words[0].lower() in ("i", "we") and not tells):
        return True
    return len(words) > 1 and not all(word[0].isupper() or word.isdigit() for word in words) and not (
        STATES.match(label) or tells or re.search(r"\b(?:from|of (?:an?|his|her|the|their))\b", label, re.I))


def pasted(text: str) -> tuple[int, int]:
    """Where a text begins and ends that the user only shows. It holds no orders of theirs, and what stands in it is not what they
    say. Nothing of the message is their own when they ask whether it is real."""
    spoken, size = without_quotes(text), len(text)
    spoken = spoken[:next((start for start in _dictated(spoken) if WRITTEN.search(spoken, max(start - 500, 0), start)), size)]
    full = len(spoken.rstrip())
    for start, end in cut(SENTENCE, spoken, 0, len(spoken)):
        asks = "?" in spoken[start:end + 1]
        doubt = in_turn(MAY_BE, FRAUD, spoken, start, end) or (in_turn(IS_IT, CORRECT, spoken, start, end) if asks else None)
        if doubt and (asks or WHETHER.search(spoken, doubt[0].start(), doubt[1].start())) and (
                _verb(text, spoken, start, doubt[0].start()) not in WRITES | TELLS):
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
        last_word = max((word.end() for word in WORD.finditer(spoken, start, end)), default=start)
        if end < full and HEADLINE.fullmatch(spoken, start, end) and not block_end(text, start):
            return end, last
        for said, stop in cut(SENTENCE, spoken, start, end):
            read = 0
            for colon in COLON.finditer(spoken, said, stop):
                read += colon.start() - said
                if read > A_LOT or _announces(text, spoken, said, colon.start()):
                    return colon.end(), last
            closes = last_word <= stop
            if spoken[said:stop].rstrip().endswith(":") or not (end < full if closes else AHEAD.search(spoken, said, stop)):
                continue
            if _comments(text, spoken, said, stop, False) and not block_end(text, end):
                return end if closes else stop, last
    return (first, last) if header else (0, last) if last < size else (size, size)


def _dictated(spoken: str) -> Iterator[int]:
    """Where a line or a sentence begins with a label for what is to be written."""
    done = 0
    for found in BEFORE_LABEL.finditer(spoken):
        ends = re.search(r"[.!?]\s", found.group())
        if found.start() >= done and (not found.start() or spoken[found.start() - 1] == "\n"):
            yield found.start()
        elif ends:
            yield found.start() + ends.end()
        else:
            continue
        done = found.end(1)


def _verb(text: str, spoken: str, start: int, end: int) -> str:
    return verb_at(text, spoken, OPENING.match(spoken, start, end).end(), end)  # type: ignore[union-attr]  # matches the empty text too


def follows(said: str) -> bool:
    """Whether words name a text that follows them, whatever they say it is like."""
    return FOLLOWS.search(ALIKE.sub(r"\1 ", said)) is not None


def _comments(text: str, spoken: str, start: int, end: int, after: bool) -> bool:
    """Whether a sentence is about a text that stands below it in the message, or above it, ``after`` that."""
    if TALK.fullmatch(spoken, start, end):
        return False
    start, asks = OPENING.match(spoken, start, end).end(), spoken.startswith("?", end)  # type: ignore[union-attr]  # matches the empty text too
    for first, stop in [(start, end)] if asks else cut(COMMA, spoken, start, end):  # "Translate it please, my Polish is bad."
        if _comment(text, spoken, first, stop, asks, after) or len(WORD.findall(spoken, first, stop)) > 2:  # unlike "Sorry"
            return _comment(text, spoken, first, stop, asks, after)
    return False


def _comment(text: str, spoken: str, start: int, end: int, asks: bool, after: bool) -> bool:
    """The same for a part of it."""
    said, verb = spoken[OPENING.match(spoken, start, end).end():end], _verb(text, spoken, start, end)  # type: ignore[union-attr]
    plain = ALIKE.sub(lambda m: m.group() if IN_THE_BOX.search(m.group()) else f"{m[1]} ", THIS_WEEK.sub(" ", said))
    plain = ANYBODYS.sub(lambda m: f"{m[1]} {m[2]}" if verb in READS or ANSWER.fullmatch(m[2]) else m.group(), plain)
    words, others = ({word.lower() for at, word in enumerate(WORD.findall(part)) if not (asks and at and word[0].isupper())  # "what does Tom want?"
                      and not (LIGHTLY.fullmatch(word) and word.lower() not in LIGHT)} for part in (plain, SHORT.sub(" ", plain)))
    if not WORD.search(said) or (MINE.search(said) and not follows(said)):
        return False
    if words <= LIGHT | ANSWERS or others <= LIGHT | ANSWERS:
        return asks or verb in ANSWERS or (not verb and (
            SHORT.search(said) is not None or bool(({"this", "these", "here", "fyi"} | LANGUAGES) & words)))
    return (not verb or verb in READS) and (follows(said) or (
        (ABOVE.search(ALIKE.sub(r"\1 ", said)) or FROM.fullmatch(said)) if after else WROTE.fullmatch(said)) is not None)


def _announces(text: str, spoken: str, start: int, colon: int) -> bool:
    """Whether what follows a colon is a text, up to the end of the message. It is not when it is a list of what the user wants,
    a value, or a block whose own marks say where it ends."""
    label = spoken[start:colon]
    if not WORD.search(label):
        return False
    verb = _verb(text, spoken, start, colon)
    shown = follows(label) or _comments(text, spoken, start, colon, False)
    first = BLANKS.match(spoken, colon + 1).end()  # type: ignore[union-attr]  # matches the empty text too
    value = SENTENCE.split(spoken[first:first + A_VALUE].partition("\n")[0], maxsplit=1)[0]
    short = len(value) < A_VALUE and len(WORD.findall(value)) < 8 and not value.rstrip().endswith(",")
    if (short and not OPENING.match(value).end() and not _verb(value, value, 0, len(value))) or (  # type: ignore[union-attr]
            introduces(label) and not shown):
        return False
    if verb and verb not in READS:
        found = verb not in WRITES | TELLS and re.search(r"\b(?:this|these|following|below)\b", label, re.I) is not None
    else:
        found = verb != "" or shown or re.search(rf"\b(?:{TEXT}|{TOLD})", label, re.I) is not None
    return found and not block_end(text, colon + 1)
