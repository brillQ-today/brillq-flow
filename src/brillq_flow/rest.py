"""What the sentence of an order says besides the order.

An order that cannot be taken back runs without a question only if its sentence holds nothing but the order, the values of the call and words
that are known to be harmless. Every token of the sentence gets a letter, what is understood is crossed out, and whatever is left over makes
the call a question: "at the next meeting", "with Bob's ok", "or a.txt". So a wording that nobody thought of costs a question."""
from __future__ import annotations

import re
from collections.abc import Sequence

from .doubts import FETCHES, HANGS_ON, MEANT, NEEDS_IT, may_take_back, remark
from .order import CLAUSE, ENDS, HAS_A_DAY, Order
from .passage import (
    COUNTED,
    DAY_FIRST,
    FROM_TO,
    ISO_DATE,
    MONTH,
    MONTH_FIRST,
    NUMBERED,
    TIME,
    YEAR_LAST,
    Passage,
    days,
    places_in,
    same_day,
    singular,
    times,
)
from .provenance import WORD, normalize, pieces_of
from .words import CURRENCIES, KIND, SPEAKS, STATES, VERBS, WRITES, cut, word_set

LONGEST = 4000  # characters of a sentence that is read to its end
IT = r"(?:it|that|them|these|this|those|[^\s,;:]*\w[./\\_]\w[^\s,;:]*)"
USELESS = "broken|empty|obsolete|old(?:er|est)?|outdated|unused"
HEADING = word_set("a an and are clean cleanup daily do few for from gone have hello here hey hi housekeeping i important is it job jobs list more "
                   "morning my need needed of one order orders our out please quick re release request requests routine s simple small space start "
                   "step steps task tasks that the these thing things this three time to today todo two up urgent want we what wish wishes with "
                   "you your")  # "Here is what I need:"
# "Tidy up my notes and", "Clean up the repo:", "My desk is full, so" before the first order.
SO = re.compile(r".*?\bso\b\W*", re.I | re.S)
BY_WAY = re.compile(r"\b(?:by|via) (?:an? )?(?:e-?)?(mail|sms|text)(?: message)?\b", re.I)  # as the tool does it, or not
CHORE = re.compile(r"\W*(?:clean|free|handle|organi[sz]e|prepare|sort|tidy)\b(?:(?!\bwith\b)[^:,;.!?])*(?::|\band\b)\W*\Z", re.I)
AMOUNT = rf"(?:[\u20ac$\u00a3]\s?)?\d[\d.,]*(?:\s?(?:{CURRENCIES}))?"
AND = re.compile(r"\b(?:as well as|but (?:also|first|then)|not only)\b", re.I)  # stands between the names of a list as "and" does
# "To Bob, his account is PL61 1090 ...": whose account it is.
WHOSE = re.compile(r"(?P<name>\b[A-Z][\w\-]*)(?P<said>[^.!?\n]*?)(?P<is>\b(?:his|her|their) (?:account|address|e-?mail|iban|number)"
                   r"(?: (?:address|number))? is\b)")
TELLING_WHAT = re.compile(r":(?=\s)|(?<![,;(\u2013\u2014\-]\s)\b(?:about|asking|concerning|how|regarding|saying|telling|that(?! (?:begin|contain|end|start)s?\b)|what|whether|who|why|to(?= (?:apologi[sz]e|congratulate|"
                          r"explain|invite|remind|say|thank|warn|wish|"
                          + "|".join(sorted(VERBS)) + r")\b(?![.@/\\_])))\b")
ON_A_DAY = re.compile(rf"\b(?:(?:{MONTH}|(?!to|every)\w+day|week|weekend|tomorrow|tonight|noon|midnight|morning|afternoon|evening|night)(?:['\u2019]?s)?|"
                      r"afterwards?|eventually|later|sometime)\b", re.I)
AT = re.compile(r"(?:\b(?:at|by|coming|for|from|in|next|on|starting|this|the|till?|to|until)\s+)*\Z", re.I)
LATER = re.compile(r"\b(?:for (?:example|instance)|only then)\b|\b(?:in|on) time\b|\bnow and (?:again|then)\b|\bor\b(?= (?:" + "|".join(sorted(VERBS)) + r")\b)", re.I)
# What an order can hang on in the part of a sentence that is for another order: "make a copy first".
TIED = word_set("before beforehand first instead or otherwise rather")
UNDECIDED = re.compile(r"(?<=\w )(?<!\bi )(?<!\bwe )(?:agrees?|approves?|decides?)\b|\blast(?=\W*\Z)|"
                       r"\bcheck with\b|\b(?:clear|discuss|settle|sort)\b[^.]*\bwith\b")  # "get Bob to agree", "do this last", "sort it out with Bob"
# A text that the user wants to see, and may not want to have sent: "write me a mail to Bob", "and show it to me", "and put it in the drafts".
WRITE_ME = re.compile(r"\b(?:compose|create|draft|help|make|prepare|write) (?:me|us)\b|\bwrite (?:down|up)\b", re.I)
A_DRAFT = re.compile(r"\b(?:read|show) (?:it|that|them|this)(?: (?:back |out )?to (?:me|us))?\b|"
                     r"\b(?:give|read|send|show) (?:me|us) (?:it|that|them|this|the (?:draft|mail|message|text|wording))\b|"
                     r"\b(?:give|send) (?:it|that|them|this) (?:back )?to (?:me|us)\b|\blet (?:me|us)\b(?! know\b)|"
                     r"\b(?:an?|as|in|my|the|to) (?:\w+ )?drafts?\b", re.I)
FOR_ME = re.compile(r"\bfor (?:her|him|me|them|us|(?-i:[A-Z]\w+)) to (?!(?:an?|her|his|my|our|the|their)\b)(?-i:[a-z]+)\b(?![.@/\\_]\w)", re.I)
COMPOUND = re.compile(r"\W*[a-z]+-[a-z]")  # "read-only" is no order for something else
# "The redacted a.txt" may be another file than a.txt.
VERSION = re.compile(r"\b(?:an?|her|his|my|our|the|their|your) (?!(?:attached|mentioned|named|needed|related|requested|uploaded)\b)[a-z]+ed "
                     r"(?=(?:[a-z]+ )?[\"'`\u2018\u201c]?(?P<what>\S))", re.I)
# "The summary of a.txt" and "the numbers in a.txt" are not a.txt.
OUT_OF = re.compile(r"\b(?:from|in|inside|of|on|within)\s+(?:(?:an?|her|his|my|our|the|their|your)\s+)?(?:[a-z]+\s+)?[\"'`\u2018\u201c]?\Z", re.I)
A_PATH = re.compile(r"[^\s@]*\w[.\\/][^\s@]*\w")
KEEPS = re.compile(r"\W*(?:hold|keep|leave|restore|retain|save)\b(?:\W+\w+)?\W+(?:it|that|them|these|this|those)\b", re.I)
WORDS = {letter: word_set(said) for letter, said in {
    "a": "using via with",
    "c": "also and plus then",  # between the names of a list
    "d": "a all an both his its my our some that the their these this those your",
    "f": "for",
    "i": "from in on",
    "j": "big broken complete current eight empty entire final five four full large last latest little long new nine old older oldest one "
         "original own seven short single six small temp temporary ten three two unused various whole",
    "e": "me us",
    "m": "her him it them",
    "n": "called named titled",
    "s": "account basket board calendar cart channel database dir directory disk drive folder group inbox list mailbox playlist project queue "
         "repo repository server site system website",
    "t": "at by into onto through to under",
    "x": "again asap completely directly entirely first immediately just kindly now only permanently please pls plz promptly quickly simply "
         "soon thank thanks thx today too",
    # Words that an order can hang on, and that say which part of a thing or which other thing is meant.
    "!": "ah argh autocorrect correction err erratum hm hmm meant oh oops ps sorry typo uh um ups whoops wrong about above according across after against ago ahead albeit almost along alongside already although always among amongst another any "
         "anytime approval approx approximately around as aside assuming back barring because been before beforehand behind being below beneath "
         "beside besides between beyond blessing but can concerning confirmation consent could date day deadline depending despite "
         "different do does done down duplicate during each either else ere even ever every everything except excluding extra few following "
         "former free given had half has have he hence hour how however i if including inside instead is keep later latter leave less let like "
         "likewise many maybe mere merely might minus minute moment month more most much must myself near nearly neither never next no nobody none nor "
         "not nothing notwithstanding occasionally of off often ok okay once onto opposite or other others otherwise out outside over own part "
         "ourselves partial partially partly past pending per perhaps permission possibly previous prior provided providing quarter rather remainder "
         "rest same season second seldom shall she should since similar so sometimes still such supposing than there therefore they thing "
         "third though throughout till time together toward towards twice unless unlike until up upon usually versus was we were what whatever "
         "when whenever where whereas wherever whether which whichever while who whoever whom whose why will within without worth would year "
         "yet you",
}.items()}
# Phrases that say nothing about when, whether or how far an order is to be carried out, and plain reasons.
DETAIL = "account|address|e-?mail|iban|number"
TEXT = "document|e-?mail|file|list|mail|message|note|page|report|text"
GOOD_FOR_NOTHING = "correct|due|fine|ok|okay|overdue|" + USELESS + r"|duplicates?(?: of [^\s,;:]+)?|(?:no longer|not) (?:in use|needed|required|used)"
NOT_NOW = r"(?: (?:any ?more|any longer|now))?\b"
IDLE = re.compile("(?:" + "|".join((
    # before the order
    rf"\A(?:\W*\b(?:{'|'.join(sorted(HEADING))}|\d|after (?:it|that|this)|(?:last|next) (?:job|one|step|task|thing)|next(?=\s*:))\b)+\s*:",
    r"\A\W*\d+[.)]",
    r"\A\W*no(?=,)",
    r"\A(?:\W*\b(?:actually|alright|good|great|hello|hey|hi|next(?=\s*[,:])|now|ok|okay|perfect|please|so(?! (?:as|that)\b)|thanks|thank you|then|"
    r"there|well|yeah|yep|yes)\b(?=\W))+",
    r"(?<=\s{8})(?:at|to) (?!\W*\d)(?:\S+\s+){0,3}?\S+(?=\s*(?:,|\band\b|\bthen\b))",  # "have a look at a.txt and"
    r"\b(?:go ahead|feel free)(?: and| to)?\b",
    r"\b(?:can|could|will|would) (?:you|u)\b",
    r"\bi(?:['\u2019]d| would) (?:like|love|want)(?: you)? to\b",
    r"\b(?:i|we) (?:need|want)(?: you)? to\b",
    r"\b(?:i|we) have (?=(?:an?|some|the|two) )",
    r"\b(?:in [^,;.]{1,60}? )?there (?:are|is)\b",
    rf"\bafter (?:opening|reading) (?:it|(?:an?|my|the) (?:{TEXT}))\b",
    rf"(?:\b(?:after|once|when) )?\byou(?:['\u2019]ve| have) (?:read (?:it|them|this|the (?:{TEXT}))|seen (?:it|them|this))\b",
    r"\b(?:once|when) you(?:['\u2019]re| are) (?:done|finished|ready)\b",
    # manners and idioms
    r"\b(?:and )?thank(?:s| (?:you|her|him|them))(?: (?:a lot|in advance|so much|very much))?\b",
    r"\b(?:as soon as (?:possible|you can)|as well|at once|right (?:away|now)|straight ?away|once (?:again|more)|once and for all|for good|in full|rid of)\b",
    r"\bbut(?= please\b)",
    r"\b(?:that['\u2019]?s it|that is (?:all|it))\b",
    r"\bas (?:(?:i|we) )?(?:agreed|asked|discussed|mentioned|said|usual)(?: (?:already|before|earlier|yesterday))?\b",
    r"\bwith (?:a|the) (?:[a-z]+ )?tools?(?: for [a-z]+)?\b",
    # what stands for a thing
    r"\b(?:that|this) one\b",
    r"\b(?:all|both) of (?=(?:my|the|them|these|those)\b)",
    r"\bwhich (?:are|is)(?= (?:in|on)\b)",
    r"(?:(?<=\banswer)|(?<=\breply)|(?<=\bresponse)) to (?:her|his|my|our|that|the|their|this) (?:e-?mail|letter|mail|message|question|request)(?: from \S+)?",
    r"\bthe following\b(?= [a-z]+ (?:for|to|with)\b)",
    r"\b(?:the following|these|two|three)(?: [a-z]+)?\s*:",
    r"\b(?:as follows|below(?=\W*(?:\Z|[.:\n])))",
    r"\bthe (?:attendees|guests|invitees|members|participants) of\b",
    r"\b(?:(?:that|which|whose name) )?(?:begin|contain|end|start)(?:ning|ing|s)?(?: with)?(?= \S)",
    r"\b(?:all |my |our |the |these )*(?:changes|commits)\b",
    r"(?<=\bcommit )(?:all|everything)\b",
    r"\b(?:and|including|with) (?:everything in(?:side)? it|all (?:its|the) (?:contents?|files))\b",
    r"\bas (?:an? )?(?:complete|done|fixed|invalid|read|resolved|solved|spam|unread|duplicate(?: of (?:[a-z]+ )?\S+)?)\b",
    rf"[,(\u2013\u2014]\s*(?:(?:an?|my|our|the) (?:{USELESS}) (?:draft|file|one|version)s?|{USELESS})\b",
    # accounts and amounts
    rf"\b(?:but )?the (?:{DETAIL}|amount|price|sum|total) is\b",
    rf"\((?:her|his|its|their) (?:{DETAIL}) is [^\s()]+\)",
    rf"\b(?:to )?(?:the )?(?:{DETAIL}) of [A-Z]\w+(?=\s*[:(=])",
    r"\bthe same(?: (?:amount|sum))?(?= (?:for|to)\b|\W*\Z)",
    rf"\b(?:(?:as )?part of|half of|from|of) the {AMOUNT}(?: (?:that )?\w+ (?:gave|have|lent|owe|paid|sent)(?: (?:her|him|me|them|us))?)?",
    rf"\b(?:for a total of|which makes) {AMOUNT}(?: this (?:month|week|year))?",
    rf"\bthe (?:balance|bill|invoice) is {AMOUNT}",
    r"\bat a price of\b",
    r"(?<=\d) over (?=[\u20ac$\u00a3]?\d)",
    # reasons
    r"\bbecause of [^,;:.]+",
    r"\b(?:it|today)(?:['\u2019]s| is) (?:her|his|their) birthday\b",
    r"\b(?:i|we)(?:['\u2019]ve| have)? found an? (?:better|cheaper|newer) [a-z]+\b",
    r"\bthe (?:bug|issue|matter|problem)(?:['\u2019]s| is| has been) (?:fixed|gone|resolved|solved)\b",
    r"\b(?:he|she|they)(?:['\u2019](?:re|s)| are| is) waiting(?: for (?:it|them|this))?\b",
    r"\bso (?:that )?(?:he|she|they|we) can (?:check|read|review|see|use) (?:it|them)\b",
    rf"(?:\b(?:as|since) )?(?:"
    rf"\b(?:which |that )?(?:(?:i|we|they)(?: do(?: not|n['\u2019]?t)| no longer| never)|nobody|no one) (?:needs?|reads?|uses?|wants?)(?: {IT})?{NOT_NOW}|"
    rf"(?:\b(?:it|that|these|they|this|those|which)['\u2019](?:re|s)|(?:\b(?!(?:{'|'.join(sorted(WORDS['!']))})\b)[a-z]+ )?[^\s,;:]+ (?:are|is)) "
    rf"(?:an? )?(?:just |only |now )?(?:{GOOD_FOR_NOTHING}){NOT_NOW}|"
    rf"\bi(?:['\u2019]m| am) done with {IT}|\b(?:(?:that|which) )?(?:i|we) (?:still )?owed? (?:her|him|them)\b)(?:,? so\b)?",
)) + r")(?!-\w)", re.I)  # not the "as read" of "as read-only"
LETTER = {word: letter for letter, group in WORDS.items() for word in group}
AMOUNTS = word_set("amount payment price refund sum total transfer")
# What may stand in a statement and in a purpose: "so that Bob can open c.txt", "13 can wait".
SOFT = word_set("another as free rest so up already can could had has have he i is it keep less let like more near once she should still they was we were will would")
DECIDES = word_set("agree agrees approve approves ask asks confirm confirms decide decides depend depends get sign signs wait waits")
SO_THAT = re.compile(r"\bso (?:that\b|(?=(?:he|i|it|my|she|the|they|we)\b))[^,;:()]*|(?:\b(?:in order|just|so as) )?\bto (?:" + "|".join(sorted(
    VERBS - word_set("be do go") | {"free"})) + r")\b(?![.@/\\_])[^,;:()]*", re.I)  # a result or a purpose
A_NAME = re.compile(r"\S*\w[./\\@_]\w\S*")
NEEDS = re.compile(r"\W*(?-i:[A-Z]\w+|[Hh]e|[Ss]he|[Tt]hey|[Ww]e|I) (?:lacks?|needs?|paid)\b")  # a reason for what comes next
ASKS = re.compile(r"\W*(?:(?:are|can|could|did|do|does|is|may|shall|should|to|was|which|who|will|would)\b|\d)", re.I)
HOW_OFTEN = word_set("frequency interval recurrence recurring repeat repeats")  # an argument that says it
EVERY = re.compile(r"\b(?:each|every) (?:day|month|quarter|week|year)\b|\b(?:daily|monthly|quarterly|weekly|yearly)\b", re.I)
ANSWERS, FROM = re.compile(r"\b(?:answer|repl(?:y|ies)|respon[ds]e?)\b", re.I), re.compile(r"\b(?:about|by|from|of)\s+\Z", re.I)
IN_PLACE = re.compile(rf"\b(?:at|for|from|in|into|of|on|to|under|via) (?:[a-z]+ )?(?:{'|'.join(sorted(WORDS['s']))})(?: called| named)? \Z", re.I)
OWNED = word_set("account address email iban inbox mail number phone")  # "Ann's account" gets what Ann gets, and "Ann's friend" does not
LISTS = word_set("list playlist queue")
BESIDES = re.compile(r"\b(deposit|fee|fine|interest|penalty|reminder|shipping|surcharge|tax|tip)(?:e?s)? (?:for|of|on)\b", re.I)  # not the bill itself
STATED = re.compile(r"\b(?:are|had|has|have|is|was|were)\b|\b(?:here|it|that|there|they|this|we|you)['\u2019](?:re|s)\b", re.I)
# Names of one currency. "200 PLN" is not what a call with 200 EUR pays.
SAME = {name: money for money, names in {"eur": "\u20ac eur euro euros", "usd": "$ usd dollar dollars", "gbp": "\u00a3 gbp pound pounds", "chf": "chf franc francs",
                                         "pln": "pln zloty"}.items() for name in names.split()}
ANOTHER = re.compile(rf"[\u20ac$\u00a3]?\d[\d.,]*(?:{CURRENCIES})?", re.I)
CURRENCY, KNOWN = re.compile(CURRENCIES), re.compile(rf"{KIND}|(?:{COUNTED.replace(' ', '|')}|access|deposit|fee|gift|invitation|pr|rent|request|salary|tip)s?")
NAME = re.compile(r"[#@$\u20ac\u00a3]|\d|\w[./\\@_:]\w")  # a name or a number, besides a word with a capital
QUOTE = r"\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d|\u00ab[^\u00bb\n]*\u00bb|(?<!\w)'[^'\n]*'(?!\w)|`[^`\n]*`"
TOKEN = re.compile(rf"{QUOTE}|[\u20ac$\u00a3]?\d+(?:[.,]\d+)+(?=[\s,;:.!?)]|\Z)|"
                   r"[^\s,;:!?()\[\]{}\"\u201c\u201d\u00ab\u00bb\u2013\u2014&\u2022*]+|\S")
PARTICLES = word_set("away back down off out over up")  # "throw it away", "send out the invitation"
SWITCHES = word_set("check log put sign switch turn")  # "switch on the lamp", "check me in"
PORTIONS = word_set("bottles boxes copies gallons items liters litres pairs pieces seats shares tickets units")  # "3 copies of report.pdf"
NUMBERS = dict(zip(("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), map(str, range(1, 11)), strict=True))
WITH_A = re.compile(r"\bwith (?:an?|the|these|this) (?:([a-z\-]+) )?([a-z\-]+)\b(?! [a-z])")  # "with the agenda"
MEETS = word_set("accept confirm decline join reject skip")
ABOUT_IT = "(?:[dm][jwks]{0,3}|[jks]{0,3})n?"  # what may stand before a name: "the old file", "my colleague", "a folder called"
HELD, OTHER = f"{ABOUT_IT}h+[ks]{{0,2}}", f"{ABOUT_IT}l+[ks]?"
UNDERSTOOD = [re.compile(pattern) for pattern in (
    # a value of the call, in a list with others: "a.txt, b.txt and c.txt", "50 EUR to Ann and 20 EUR to Bob", "the users ann and bob"
    f"(?:(?:{OTHER}(?:[at](?:{OTHER}|w)|{OTHER})?|[dm]?[ks]w)[,c]+x?[atif]?|t{OTHER}(?={HELD}[,c]+t{HELD}))*(?:[dm][jwks]{{1,3}},+|[jks]{{1,3}},+)?{HELD}"
    f"(?:[at]{OTHER}(?=[,c]+[atif]{HELD}))?(?:[,c]+[atif]?(?:{HELD}|{OTHER}(?:[at](?:{OTHER}|w)|{OTHER})?))*",
    r"t[dm]?[ks]t(?=\.)",  # "to the account of Ann"
    r"[atify](?=\.)",
    r"(?<=[vmecx.,])[dm]?j*[ks]+(?![jksnhl])",  # what is sent, paid or cancelled: "an email"
    r"f[me](?![jwksh])|(?<=[vc.,])[me](?![jwksh])",  # "for me", "it"
    "i[dm]s(?![jwksnhl])|[ait]z",  # "from my account", and "to Slack" for invite_to_slack
    r"(?<=\.)y[dm]?[jwkslh]{1,3}|(?<=\.)c[dm][jwks]{1,3}[at]" + OTHER,  # "30 gallons of fuel", "and the receipt to Bob"
)]
# "The report" in "send Bob the report", "with a short message", and "for the dinner".
TO_HER = re.compile(r"tm(?![jwksh])")  # somebody who is named before
SAYS = re.compile(r"(?<=[vmex.])(?:[dm][jwks]{1,4}|j*[ks]+|l[ks])(?:g[dm]?[jwkslh]{1,4})?|g(?=[.,]|\Z)|a[dm]?j*[ks]+(?![jwksnhl])")
FROM_HER = re.compile(r"r[dm]?[jk]*l(?=[irt.,]|\Z)")  # "forward the mail from Eve to Bob"
# What stands in one place only, so that its name is enough: "the comment 7 in the file 'plan.docx'". A file, a label or a member may be in
# several, and then the call has to say which one is meant.
ONE_PLACE = word_set("attachment comment image message paragraph photo picture post reply row section slide")
IN_IT = re.compile("[it][dm]?[jk]*[ks][lh]+(?![jwks])")
WITH_ITS = re.compile("a(?:!|[dm]?[jkw]+l?)[it!]m(?![jwksh])")  # "delete the file with the comment 7 in it"
TO_MAIL = re.compile("(?<=v)t[dm]?j*[ks]+")  # "reply to the mail"
AT_A_PLACE = re.compile("[ait][dm]?[jks]*l+(?![jwks])")  # "cancel my booking 7781 at Hotel Bristol"
PAYS_FOR = re.compile("f[dm]?(?:[jwks]{1,3}|j*k+l)(?![jwksnhl])|fdl[jwks]{1,2}|(?<=v)[dm]?j*k+l(?=[t,.])")


def beyond(order: Order, values: list[str], free: list[str], who: list[str], names: str, money: bool) -> str:
    """What the sentence of an order says besides the order, if neither the call holds it nor this module knows that it is harmless.
    ``values`` are those that the user has to have asked for and ``free`` the others, ``who`` are the receivers, ``names`` the words of the
    tool and its arguments, and ``money`` says that the call pays somebody."""
    said, (start, end), left, tells = order.sentence, order.place, list[str](), order.verb in SPEAKS | WRITES and not money
    if len(said) > LONGEST:
        return said[:80]
    told = Passage.of("\n".join(values))
    left += [found.group() for found in FOR_ME.finditer(said)]
    said = AND.sub(lambda found: "and".ljust(len(found.group())), said)
    if tells:  # what is quoted there is the message, but not in "the channel 'press'"
        said = re.sub(QUOTE, lambda found: found.group() if _in_a_value(found.group(), values) or IN_PLACE.search(
            said, 0, found.start()) else _blank(found), said)
        if what := TELLING_WHAT.search(said, start, end):  # what the message shall say
            text = said[what.start():end]
            about = what.group().lower() in ("about", "concerning", "regarding")
            left += [one for one in who if (places := places_in(one, text)) and not places_in(one, said[:what.start()]) and not (
                about and any(re.search(r"\bto\W*\Z", text[:first], re.I) for first, _ in places))]  # "a report about Eve to Bob"
            if about or what.group().lower() in (":", "to"):  # "about the meeting on Friday" may be for Friday
                left += _at_times(text, Passage.of("\n".join([*values, *free])), False)[1]
            if len(text.split()) < 7 and not what.group().strip().isalpha():  # "(the right one: bob@firm.example)"
                left += [found.group() for found in ADDRESS.finditer(text) if not places_in(found.group(), "\n".join([*values, *free]))]
            left += [found.group() for found in LATER.finditer(text)] + (re.findall(r"\bonly\b", text) if order.verb == "share" else [])
            said = said[:what.start()] + " " * len(text) + said[end:]
        left += [found.group() for pattern in (WRITE_ME, A_DRAFT) for found in pattern.finditer(said)]
        left += [found.group() + value for value in values if A_PATH.fullmatch(value) for first, _ in places_in(value, order.sentence)
                 if (found := OUT_OF.search(order.sentence, 0, first))]
    left += [found.group() for found in LATER.finditer(said)]
    for first, last in order.others:
        part = said[first:last].lower()
        if first > start and (hangs := HANGS_ON.search(part)) and unexplained(part.strip(" ,;."), [*values, *free], names):
            left.append(hangs.group().strip(" ,;"))
        if first > start and (needs := (NEEDS_IT.search(part) if order.verb in ENDS else None) or (None if tells else FETCHES.search(part))):
            left.append(needs.group())
        left += ["keep it"] if KEEPS.match(part) else [part.strip(" ,;")] if COMPOUND.match(part) else [word for word in WORD.findall(part) if word in TIED] + [
            found.group() for found in UNDECIDED.finditer(part)]
        said = said[:first] + " " * (last - first) + said[last:]
    if (whose := WHOSE.search(said)) and not places_in(whose["name"], "\n".join(values)):
        said = "".join([said[:whose.start()], " " * len(whose["name"]), whose["said"], " " * len(whose["is"]), said[whose.end():]])
        said = re.sub(r"\b(?:for|to)(?=\s{2})", _blank, said)
    if not values and order.verb in ENDS:
        said = re.sub(r"\b(?:all|everything)\b", _blank, said, flags=re.I)  # "remove everything from my cart"
    for way in [*BY_WAY.finditer(said)]:
        left += [] if way[1].lower() in names.lower() else [way.group()]
        said = said[:way.start()] + _blank(way) + said[way.end():]
    begins = min(start, *(first for first, _ in order.others), len(said))
    said, more = _reasons(IDLE.sub(_blank, said), start, begins, who, [*values, *free], names)
    left += more
    if tells:
        said = WITH_A.sub(lambda found: found.group() if "!" in {LETTER.get(word or "") for word in found.groups()} else _blank(found), said)
    if money:
        left += ["schedule"] if order.verb == "schedule" and not told.days else []
        if (extra := BESIDES.search(said)) and extra[1].lower() not in {*WORD.findall(normalize("\n".join([names, *values, *free])))}:
            left.append(extra.group())
        said = re.sub(rf"\b(?:for|of) (?:last |this )?(?:{MONTH}|month|week|year)(?: \d{{4}})?\b", _blank, said, flags=re.I)  # "the rent for May"
    if HOW_OFTEN & {*WORD.findall(names.lower())}:
        said = EVERY.sub(_blank, said)
    said = re.sub(r"\(([^\s()]+)\)", r" \1 ", said)  # "Ann (ann@partner.example)"
    spans = [span for value in values for span in places_in(value, said)]
    names_in = [*spans, *(found.span() for found in re.finditer(QUOTE, said))]
    said, on_days = _at_times(said, told, order.verb in ENDS | MEETS and bool(order.kinds & HAS_A_DAY), names_in)
    left += on_days
    if order.verb not in ENDS:
        left += [found.group().strip() for found in VERSION.finditer(said) if any(first <= found.start("what") < last for first, last in spans)]
    own = {*map(singular, WORD.findall(names.lower()))} - LETTER.keys()
    if who and not any(places_in(one, said) for one in who):  # "Send 50 EUR to Carl. His account is ..."
        said = re.sub(r"\bto (?-i:[A-Z])[\w\-]*", _blank, said, count=1)
    if (tells or order.verb == "forward") and not ANSWERS.search(said):  # "forward the mail from Bob" does not say to whom
        left += [one for one in who if (places := places_in(one, said)) and all(FROM.search(said, 0, first) for first, _ in places)]
    tokens = [*TOKEN.finditer(said)]
    letters = before = ""
    sums = [bool(ANOTHER.fullmatch(token.group())) for token in tokens]
    for number, (token, behind) in enumerate(zip(tokens, [*tokens[1:], None], strict=True)):
        goes_on = behind.group().lower() if behind else ""
        letter, word = _letter(token, goes_on, spans, told, [*values, *free], own, start, said), token.group().lower()
        if (letter in "!w" and word in PARTICLES and ((letters.endswith("v") and goes_on != "to") or not re.match(r"\w", goes_on))) or (
                word in PARTICLES | {"in", "on"} and order.verb in SWITCHES and (letters[-1:] in {*"vem"} or not re.match(r"\w", goes_on)
                                                                               or (word != "in" and letters[-1:] in {*"ksh"}))):
            letter = "x"
        elif word == "of" and (letters.endswith("h") or singular(before) in own | OWNED | AMOUNTS):
            letter = "t"
        elif letter == "j" and letters[-1:] in {*"sn"} and word in told.words:
            letter = "h"  # "the folder old", when the call has the path old/b.txt
        elif word == "of" and before in PORTIONS and letters[-2:-1] in {*"hj"} and order.verb not in ENDS:
            letter = "y"
        elif word == "of" and tells:
            letter = "!" if order.verb == "share" else "g"
        elif letter == "l" and tells and behind and letters[-1:] not in {*"air"} and re.search(r"['\u2019]s?\Z", word):
            letter = "d"  # "send Eve's report to Bob"
        elif (word == "from" and (tells or order.verb == "forward")) or (word == "by" and tells and (  # "the summary of the mails by Zed"
                "@" in goes_on or ("g" in letters and behind is not None and behind.group()[0].isupper()))):
            letter = "r"
        elif (word == "with" and order.verb == "share") or (word == "as" and goes_on and {*WORD.findall(normalize(goes_on))} <= told.words):
            letter = "t"
        elif word == "each" and order.verb not in ENDS and (re.search(r" and ", said) or PORTIONS & {*WORD.findall(said.lower())}):
            letter = "x"
        if token.group() in {*":()[]-\u2013\u2014"} and "h" in letters:
            letter = "."  # "a.txt: b.txt" is no list
        elif letter == "l" and sums[number] and "h" in letters and singular(before) not in NUMBERED and not NUMBER_OF.search(said, 0, token.start()) and not (
                re.fullmatch(r"\d+", token.group()) and goes_on.endswith("s") and goes_on not in SAME) and (  # "for the 3 tickets"
                "to" not in [one.group().lower() for one in tokens[number + 1:number + 3]] and not next((
                    of in "lh" and not sums[at] for at, of in reversed([*enumerate(letters)]) if not CURRENCY.fullmatch(tokens[at].group().lower())), False)
                if money else
                letters[-1:] in {*"atif"} or singular(goes_on) in own):
            letter = "!"  # another amount, for nobody: "200 EUR to Ann, 20 EUR"
        letters, before = letters + letter, word
    letters = FROM_HER.sub(lambda found: "." * len(found.group()), letters).replace("r", "i")
    for pattern in [*UNDERSTOOD, *([SAYS] if tells else []),
 *([PAYS_FOR] if money else []), *([TO_HER] if order.refers else []),
                    *([WITH_ITS] if order.verb in ENDS else []),
                    *([AT_A_PLACE] if order.verb == "cancel" and "everything" not in values else []), *([IN_IT] if order.verb in ENDS and own & ONE_PLACE else []),
                    *([TO_MAIL] if order.verb in ("answer", "reply", "respond") else [])]:
        letters = pattern.sub(lambda found: "." * len(found.group()), letters)
    left += [token.group() for token, letter in zip(tokens, letters, strict=True) if letter not in ".,cxv"]
    return " ".join(left)


ADDRESS = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")
NUMBER_OF = re.compile(r"\b(?:no|nr|number)\.?\s*#?\Z", re.I)  # "the invoice no. 12"
FIELDS = word_set("account address amount date day email iban invoice name number payee receiver recipient subject sum time title")
STAYS = re.compile(r"\W*(?P<what>(?!(?:it|that|they|this)\b)[^,;]+?)\s+(?:(?:can|may|should)\s+)?(?:remains?|stays?|waits?)\W*", re.I)


def unexplained(said: str, values: list[str], names: str) -> str:
    """A sentence after the order, if it says more than the call holds: "Typo: 20 EUR", "The boss would not like it". Not "Amount: 200 EUR"."""
    if len(said) > LONGEST:
        return said[:80]
    rest = said if re.fullmatch(r"\W*\d[\d.,]*\W*", said) else IDLE.sub(_blank, said)
    if not WORD.search(rest):
        return ""
    told = Passage.of("\n".join(values))
    spans = [span for value in values if value.strip() for span in places_in(value, rest)]
    if rest.rstrip().endswith(":") and not {*map(singular, WORD.findall(rest.lower()))} <= {*map(singular, WORD.findall(names.lower()))} | FIELDS | {"the"}:
        return said  # "Fix:", and the rest on the next line
    if (other := STAYS.fullmatch(rest)) and not any(places_in(value, other["what"]) for value in values if value.strip()):
        return ""  # "c.txt can stay" says nothing about b.txt
    own = {*map(singular, WORD.findall(names.lower()))} - LETTER.keys()
    tokens = [*TOKEN.finditer(rest)]
    uses = tokens[0].group().lower() == "use"  # "use the hashtags #jobs and #python"
    letters = ["," if word in ("is", "are") or (number < 3 and word in ("i", "mean", "use")) or singular(word).removeprefix("hash") in own | FIELDS or (uses and KNOWN.fullmatch(word)) else
               _letter(token, behind.group().lower() if behind else "", spans, told, values, own, len(rest), rest)
               for number, (token, behind) in enumerate(zip(tokens, [*tokens[1:], None], strict=True)) for word in [token.group().lower()]]
    return "" if "h" in letters and not {*letters} & {*"!lwxy"} else said


def _blank(found: re.Match[str]) -> str:
    return " " * len(found.group())


def _in_a_value(quote: str, values: list[str]) -> bool:
    """Whether the call holds what is quoted, or a part of a name: "the channel that ends with 'office'"."""
    return normalize(quote).strip("\"'`\u2018\u2019\u201c\u201d\u00ab\u00bb ") in normalize("\n".join(values))


def _reasons(said: str, start: int, begins: int, who: list[str], texts: list[str], names: str) -> tuple[str, list[str]]:
    """The sentence without reasons: what stands before an order that begins at ``begins`` with "so" or as a statement, a statement after it
    that would be harmless as a sentence of its own, a result and a purpose. And the statements after it that are none."""
    left = []
    for purpose in [*SO_THAT.finditer(said)]:
        if _soft(purpose.group()) and "only" not in purpose.group().lower() and not any(places_in(one, purpose.group()) for one in who):
            said = said[:purpose.start()] + _blank(purpose) + said[purpose.end():]
    for pattern in (CHORE, SO):
        if (found := pattern.match(said[:begins])) and _soft(found.group()):
            said = " " * found.end() + said[found.end():]
    for first, last in cut(CLAUSE, said, 0, len(said)):
        own = first <= start < last
        before, clause = last <= begins, A_NAME.sub(_blank, said[first:last])
        if not own and not ASKS.match(clause) and (STATES.match(clause) or NEEDS.match(clause) or (not before and MEANT.fullmatch(clause)) or (
                before and VERBS & {*WORD.findall(clause.lower())})):
            if _soft(clause) if before else not may_take_back(said, said, first, last) and not unexplained(remark(said, said, first, last), texts, names):
                said = said[:first] + " " * (last - first) + said[last:]
            elif not before and STATED.search(clause):
                left.append(said[first:last].strip())
    return said, left


def _soft(said: str) -> bool:
    """Whether a statement holds nothing that an order could hang on."""
    return not ON_A_DAY.search(said) and not any(
        (LETTER.get(word) == "!" and word not in SOFT) or word in TIED | DECIDES
        for word in WORD.findall(re.sub(r"\bsav(?:e|es|ing) (?:some )?time\b", "", said.lower())))


def _letter(token: re.Match[str], behind: str, spans: list[tuple[int, int]], told: Passage, texts: list[str], own: set[str],
            start: int, said: str) -> str:
    """The letter of a token: h for what the call holds, l for another name, k for a kind of thing, w for a word that this module does not know,
    v for the verb, and those of ``WORDS``."""
    at, text = token.start(), token.group()
    plain = text.strip(".'\u2019`-_\"\u201c\u201d\u00ab\u00bb")
    word = plain.lower()
    if at == start + len(said[start:]) - len(said[start:].lstrip()):
        return "v"
    whose = re.sub(r"['\u2019]s?\Z", "", plain)
    bare = re.sub(rf"(?<=\d)(?:{CURRENCIES})\Z", "", whose, flags=re.I)  # 50EUR
    words, number = {*WORD.findall(normalize(whose))}, {NUMBERS[word]} if word in NUMBERS else pieces_of(bare)[0]
    if not words:
        return "!" if re.search(r"[/|~=+%<>\u2190-\u21ff]", text) or re.match(r"\*\w[^*]*\Z", said[at:]) else ","
    if re.match(r"s/[^/]+/", text) or (word in SAME and SAME[word] not in (paid := {SAME[one] for one in told.words | {*texts} if one in SAME}) and paid):
        return "!"  # "s/a/b/"
    if (behind in SAME and (NUMBERS[word] not in told.numbers if word in NUMBERS else re.fullmatch(r"eleven|twelve|\w+teen|\w+ty|hundred|thousand", word))) or (word in ("max", "maximum", "min", "minimum") and re.match(r"\W*\d", said[token.end():]) and (
            word not in told.words)) or (word == "use" and WORD.search(said, 0, at) and not re.search(r"\bto\W*\Z", said[:at])) or (
            (which := re.fullmatch(r"(\d{1,2})(?:nd|rd|st|th)", word)) and told.days and int(which[1]) not in {day[2] for day in told.days}):
        return "!"  # "200 EUR, twenty EUR", "on the 6th"
    named = plain[0].isupper() and WORD.search(said, 0, at) is not None
    usual = word in LETTER and not (LETTER[word] == "j" and named)  # unlike "the folder Old"
    quoted = len(text) > 1 and text[0] in "\"'`\u201c\u00ab"
    if any(first <= at < last for first, last in spans) or (
            _in_a_value(text, texts) if quoted else not usual and words <= told.words) or (
            number and number <= told.numbers | {str(number) for day in told.days for number in day[1:]}):
        return "!" if whose != plain and behind not in OWNED | own else "h"
    if word in LISTS and word not in own:
        return "!"  # "delete it from the list" means the entry and not the file
    if usual and not quoted:
        return "k" if word == "no" and re.match(r"\W*\d", said[token.end():]) else LETTER[word]
    a_name = quoted or named or NAME.search(plain)
    if CURRENCY.fullmatch(word) or singular(word) in own:
        return "k" if singular(word) not in own or (KNOWN.fullmatch(word) and not a_name) else "z" if a_name else "s"
    if word in PORTIONS:
        return "k"
    if a_name and word != "pr":
        return "l"
    if KNOWN.fullmatch(word.replace("-", "")):
        return "k"
    return "w" if re.fullmatch(r"[^\W\d_]+(?:-[^\W\d_]+)*(?<!ing)", word) else "!"


def _at_times(said: str, told: Passage, of_a_thing: bool, spans: Sequence[tuple[int, int]] = ()) -> tuple[str, list[str]]:
    """The text without the days and the times that the call holds, and the others. ``of_a_thing`` says that they belong to what is ended, as in
    "cancel the meeting on Friday", and ``spans`` is where names stand, as in "the file 'plan for May.docx'"."""
    left = []
    for pattern in (ISO_DATE, YEAR_LAST, DAY_FIRST, MONTH_FIRST, TIME, FROM_TO, ON_A_DAY):
        for found in [*pattern.finditer(said)]:
            on, at = days(found.group()), times(found.group())
            if not (on or at or pattern is ON_A_DAY) or any(first <= found.start() < last for first, last in spans):
                continue
            held = bool(on or at) and all(any(same_day(day, other) for other in told.days) for day in on) and at <= told.times
            if not ((of_a_thing and not (on and told.days)) or held or (pattern is ON_A_DAY and (told.days or {*WORD.findall(normalize(found.group()))} <= told.words))):
                left.append(found.group())
            first = AT.search(said, 0, found.start()).start()  # type: ignore[union-attr]  # matches the empty text too
            said = said[:first] + " " * (found.end() - first) + said[found.end():]
    return said, left
