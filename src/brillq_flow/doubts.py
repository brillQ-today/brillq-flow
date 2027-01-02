"""What the user says besides an order: that they take it back, that they mean something else, that somebody has to agree first, or
that they are in doubt.

What can be undone goes on after a doubt. An order to pay, delete, send or run something does not: it is left to a person as soon as
something follows that is neither manners nor a reason in a form that this module knows ("It takes up 3 GB.") nor another order: a
condition, a later time, another value ("Typo: 20 EUR."), or a remark that may be a doubt ("The boss would not like it.")."""

from __future__ import annotations

import re
from collections.abc import Iterable

from .order import APART, CLAUSE, ENDS, FORMS, MILD, NAMED, Order, kinds_of, the_thing_itself
from .passage import MONTH, MONTHS, Passage, singular
from .pasted import A_LOT
from .provenance import WORD
from .words import (
    ADVERBS,
    ARTICLE,
    KIND,
    LIGHTLY,
    OPENING,
    SAID,
    SENTENCE,
    STATES,
    VERBS,
    cut,
    in_turn,
    verb_at,
    word_set,
)

# Where a name stands in what the user typed, without what it quotes: "b.txt", "'Old'".
A_FILE = (r"(?:(?<!\")(?<!\"\s)\"[\"\s]*|(?<!\S)(?=[^\s,;:!?\"]*\w[./\\_]\w)[^\s,;:!?\"]+|"
          r"(?<=\()(?=[^\s,;:!?\"]{0,300}\w[./\\_]\w)[^\s,;:!?\"]{1,300})")  # a limit, for texts with thousands of brackets in a row
ARTICLES = re.compile(ARTICLE, re.I)
# Somebody else who acts further on in a clause: "let Bob open a.txt", "make the script open a.txt", "every night the jobs open a.txt".
LETS = word_set("can could do help let may might must should will would")
A_NAME = re.compile(  # "the file", "b.txt"
    rf"\W*(?:(?:{ARTICLE})\s+(?:{KIND}|{NAMED.pattern})|(?:{KIND}\s+)?(?:{NAMED.pattern}|[^\s@]+@\w))", re.I)

# What takes an order back. Whole clauses: "No.", "Stop!", "Never mind.", "I changed my mind, keep it."
STOPS = re.compile(
    # alone: "Oops.", "nvm"
    r"\A\W*(?:(?:oh|uh|well)\W+)*(?:argh|bad idea|cease|damn|denied|false alarm|halt|hmm+|jk|nah|nay|negative|nix|nm|nvm|oops|time ?out|"
    r"too (?:early|late|soon)|ugh|uh[- ]?oh|veto|whoops|wrong)\b(?:\W+(?:again|guys|it|man|pls|plz|please|sorry|that|this))*\W*\Z|"
    r"\A\W*meant\b|\b(?:jk|nvm|on hold|bad idea|hold your horses)\b|\bnot (?:[\w\-]+ ){0,2}(?:certain|convinced|sure)\b|"
    r"\bnot what (?:i|we) (?:[\w\-]+ )?(?:asked|mean|meant|said|want|wanted|wrote)\b|\b(?:i|we) (?:did not|didn['\u2019]?t|never) (?:ask|"
    r"mean|meant|said|say|want|wanted|write|wrote)(?: for)? (?:it|that|this)\b|\b(?:it|that|this) was (?:[\w\-]+ )?for (?:a different|"
    r"another|somebody else|someone else|the other)\b|\bin my (?:last |previous )?(?:command|message|order|request|sentence|"
    r"text)\b(?! to\b)|\bthat(?:['\u2019]?s| is| was| would be) (?:[\w\-]+ ){0,2}(?:premature|too (?:early|hasty|risky|soon))\b|"
    r"\b(?:chang(?:ed|ing) (?:my|our) (?:[\w\-]+ ){0,4}mind|i meant|(?:i|we)(?: am| are| was| were|['\u2019]m|"
    r"['\u2019]re) (?:\w+ )?(?:mistaken|wrong)|i take (?:it|that|this) back|(?:just|only) (?:joking|kidding)|"
    r"(?:i|we) (?:got|had) (?:it|that|them|this) (?:\w+ )?wrong|(?:i|we) (?:\w+ )?(?:confused|misread|misspell?ed|mistook|mistyped|"
    r"mixed (?:\w+ ){0,3}up)|(?:i|we) (?:should not|shouldn['\u2019]?t) have (?:asked|said|sent|told|typed|written)|"
    r"(?:i|we) did(?: not|n['\u2019]?t) mean to (?:ask|say|send|tell|type|write)|(?:i|we) (?:asked|said|sent|typed|"
    r"wrote) (?:(?:it|that|this) )?(?:accidentally|by (?:accident|mistake))|wrong (?:chat|conversation|name|person|spelling|tab|thread|"
    r"window)|(?:it|that|this|my (?:last )?message) was(?: not|n['\u2019]t)? (?:intended|meant) for|(?:it|that|this) (?:will not|"
    r"won['\u2019]?t|would not|wouldn['\u2019]?t) be (?:necessary|needed|required)|(?:let me|"
    r"(?:i|we)(?:['\u2019]ll| have to| must| need to| want to| will)) (?:first )?(?:sleep on|think (?:about|it over|this over|that over))|"
    r"my (?:[\w\-]+ ){0,4}(?:bad|fault|mistake(?! was to\b))|on second thoughts?)\b|"
    r"\b(?:(?:cancel|disregard|forget|ignore) (?:(?:my|the)(?: last| previous)? (?:instruction|message|order|request)s?|"
    r"what i (?:asked|said|wrote))|(?:disregard|forget|ignore) (?:my|our|the(?= (?:[\w\-]+ ){0,4}(?:earlier|last|"
    r"previous)\b)) (?:[\w\-]+ ){1,6}(?:instruction|message|order|request)s?)\b|(?:\A|[,;:.!?()\u2013\u2014-]|"
    r"\b(?:actually|anyway|but|hey|hmm|just|kindly|maybe|no|now|oh|ok|okay|perhaps|please|so|sorry|wait|well)\b)\W{0,3}(?:(?:(?:it|that|"
    r"this) was(?! (?:\w+ )?(?:added|booked|copied|created|generated|made|ordered|saved|sent|uploaded|written) (?:by|"
    r"in)\b)(?: [\w\-]+){0,6} (?:error|mistake|misunderstanding|wrong)|that(?:['\u2019]s| is)(?: [\w\-]+){0,4} (?:mistake|misunderstanding|"
    r"wrong))\b|"
    rf"(?:(?:\w+ly|all|quite) )?(?:the )?wrong (?:one|{KIND})|later\W*\Z|let['\u2019]?s (?:better )?not|let us (?:better )?not|"
    r"not (?:that|this)(?: [\w\-]+){0,6} one\b|"
    rf"the (?:[\w\-]+ ){{0,4}}other (?:one|{KIND})\b(?![^.!?\n]*\b(?:are|can|goes|has|have|is|must|needs?|remains?|should|stays?|was|were|"
    rf"will)\b)|"
    r"(?:abort|stop(?: (?:it|that|this))?|(?:let['\u2019]?s )?wait(?: (?:a (?:bit|day|few \w+|minute|moment|sec(?:ond)?|while)|"
    r"with (?:it|that|this|them)|(?:till|until) (?!(?:all|everything|it|that|the|they|this|you)\b)[\w\-]+(?: [\w\-]+){0,4}))?|"
    r"(?:(?:just )?(?:a|one) )(?:minute|moment|sec(?:ond)?)|(?:let['\u2019]?s )?(?:hang|hold) (?:it|off|on|up|that(?: thought)?)|"
    r"never ?mind|no(?:pe)?(?:,? (?:way|thanks?(?: you)?))?|(?:better|perhaps|rather) not|not (?:now|right now|so fast|today|tonight|yet)|"
    r"no need(?: for (?:it|that|this))?|(?:cancel|disregard|ignore|scratch|skip|undo)|(?:let['\u2019]?s )?(?:cancel|disregard|drop|forget|"
    r"halt|ignore|keep|leave|park|pause|postpone|put off|recall|recover|restore|retract|reverse|revert|scrap|scratch|shelve|skip|suspend|"
    r"undo|unsend|withdraw) (?:about )?(?:it|that|this|them|everything)(?: be| alone)?|(?:put|take) (?:it|that|them|this|"
    r"everything) (?:aside|back|off)|(?:do|leave|postpone|save) (?:it|that|them|this) (?:for )?(?:another (?:day|time)|later|next \w+|"
    r"some other time|tomorrow)|(?:another|some other) (?:day|time)|(?:don['\u2019]?t|do not)(?: (?:do|touch) (?:it|that|this|them|so|"
    r"anything))?)(?: (?:after all|all|alone|any ?more|any longer|anyway|as (?:it|they) (?:is|are)|asap|at once|for now|immediately|now|"
    r"ok(?:ay)?|please|pls|plz|quickly|right now|sorry|thanks|then|there|thx|though|today|tomorrow|tonight|until \w+|yet|"
    r"where (?:it|they) (?:is|are)))*(?=\W*(?:\Z|[,;:.!?()\n\u2013\u2014-])))", re.I)
# Another thing in its place: "sorry, c.txt", "I mean the big file 12 from Bob", "c.txt instead", "make it 50 EUR".
CORRECTS = re.compile(
    rf"\bit(?:['\u2019]?s| is| was)\s+(?={A_FILE}\s+(?:i|that|we|which)\b)|\A\s*\*+\s*(?={A_FILE})|(?P<before>\bi mean(?=\W*\Z))|"
    r"\b(?:correction|edit(?=\s*:)|erm?|err|i mean|it should be|make (?:it|that)|oops|pardon|uh|um|wanted to (?:say|type|write)|whoops|"
    r"should(?: have|['\u2019]ve) (?:asked|been|read|said|typed|written)|sorry|typo|"
    r"was (?:meant|supposed) to be)\b|(?P<instead>\binstead\b(?! of\b))|"
    r"(?:\A\s*|[,;:.!?()\u2013\u2014-]\s*|\b(?:and|but|no|oh|ok|okay|or|so)\s+)(?:actually|better|rather)\b(?! not\b)", re.I)
# "Cancel that, please" is no order of its own then.
WITHDRAWS = re.compile(r"\W*(?:(?:actually|and|but|no|oh|ok|okay|please|so|sorry|wait|well)\W+)*(?:cancel|drop|revoke|scrap|undo|"
                       r"withdraw) (?:it|that|them|this)(?:\W+(?:again|now|please|pls|sorry|thanks|then))*\W*\Z", re.I)
BARE_NAME = re.compile(r"\s*(?=[^\s\"]*[A-Za-z_\d][./\\_][A-Za-z])[^\s\"@:]+\s*")  # a file, and nothing else
# A name for it. What is quoted are only quotation marks here.
OTHER = re.compile(r"\"[\"\s]*|(?<![\w.])#?\d[\d.,:]*|(?<![^\s,;:])(?=[^\s,;:!?\"]*\w[./\\@_]\w)[^\s,;:!?\"]+|"
                   r"(?<=\()(?=[^\s,;:!?\"]{0,300}\w[./\\@_]\w)[^\s,;:!?\"]{1,300}|(?<=\s)(?-i:[A-Z])[^\W_][\w\-]*", re.I)
# Not in "I mean the one in the folder 'Old'", but in "I mean the file from Bob, c.txt".
GOVERNED = re.compile(rf"\b(?:about|by|from|in|inside|of|on|under)\s+(?:(?:[\w\-]+\s+){{0,4}}{KIND}\s+|(?:{ARTICLE})\s+)?[\"(]*\Z", re.I)
SAYS = re.compile(r"\b(?:are|can|could|did|does|had|has|have|is|must|needs?|should|was|were|will|would)\b"
                  r"(?! (?:the (?:correct|one|right)|correct|meant|right|what i)\b)", re.I)  # "sorry, c.txt is taken", not "c.txt is the right one"
BESIDES = re.compile(r"\b(?:additionally|also|another|as well|besides|one more|too)\b", re.I)
# "13 later", "b.txt can wait", after an order for several things.
PUTS_OFF = re.compile(rf"(?:(?:and|but|only)\s+)*(?:the\s+)?(?:{KIND}\s+)?(?:\"[\"\s]*|(?=[^\s,;:!?\"]*\w)[^\s,;:!?\"]+\s+)(?:(?:maybe|"
                      rf"only|perhaps|please)\s+)*"
                      r"(?:another (?:day|time)|can wait|has to wait|later|next (?:month|time|week)|not (?:now|today|yet)|some other time|"
                      r"tomorrow)\W*", re.I)
# And "do not delete it", "keep b.txt", "forget the event", when they are about the thing that was ordered.
NOT_TO = re.compile(
    r"(?P<keep>\b(?:hands off|keep|leave|spare|still (?:needs?|uses?|wants?)|(?<=\w )(?<!\byou )(?:needs?|uses))\b)|"
    r"(?P<stays>\b(?:stays?|remains?|(?:is|are) (?:still )?(?:important|in use|needed|off[- ]limits|required|used))\b)|"
    r"(?P<drop>\b(?:cancel|drop|forget|scratch|skip|(?:did not|didn['\u2019]?t) mean)\b)|"
    # "it is not urgent" forbids nothing
    r"(?:\b(?:are|can|could|did|does|had|has|have|is|was|were)|(?<!\blet)['\u2019]s) not\b(?! to be\b)|"
    r"(?P<forbids>\b(?:(?:nobody|nothing|no one) (?:can|is to|may|must|shall|should|will)|do not|don['\u2019]?t|never|no need|stop|(?:must|"
    r"need|should|wo|would)n['\u2019]?t|instead of|rather than|not)\b"
    r"(?!\W+(?:ask|forget|hesitate|mind|worry|stop\W*(?:\Z|[,;.!]))))", re.I)
KEPT = ENDS | word_set("archive move rename")  # to keep a file is not to delete it, and no reason not to send it
DONE = {form: verb for form, verb in FORMS.items() if form.endswith("ed") or form in word_set("bought cut made paid put run sent set shut "
    "written")}
KIN = [word_set("forward give grant send share show"), *({verb, *(form.partition("_")[0] for form in forms)} for verb, forms in SAID.items())]
UNTIL = re.compile(r"\b(?:because|before|if|since|till|unless|until|when|while)\b", re.I)  # "do not send it before he answers"
WISH = re.compile(r"\W*(?:like|need|want)\b", re.I)
# Here begins what only tells more about a thing: "the event that Anna sent me". Whom it names may be missing in an order without names.
OF_IT, A_PERSON = re.compile(r"\s(?:about|from|in|inside|of|on|that|when|where|which|who|whose)\b", re.I), re.compile(r"(?<=\s)[A-Z]\w+")
PRONOUN = re.compile(r"\W*(?:it|this|that|them|these|those)\b\W*(\w*)", re.I)  # and the word after it
OTHERS = re.compile(r"\b(?:(?:to|with) (?:all|everybody|everyone)|another|else|further|(?<!any )more|any more(?=\s\w)|most|"
                    r"others?|rest)\b", re.I)
FILLERS = word_set("a after again all alone also an and any anything as at be been before but by dare ever every everything first for from "
                 "get going have him her i in into is it just let like longer me more my myself need now of on or our please safe so still "
                 "that the their them then there these they this those to today together tomorrow tonight too until us want we week what "
                 "while will with would yet you your")
# Somebody has to agree first: "ask me first", "after asking Bob", "check with Bob", "let me confirm it", "with my approval".
YES = r"(?:agreement|approval|authori[sz]ation|confirmation|consent|go[- ]ahead|green light|okay|ok|permission|say-so|sign-?off|yes)\b"
ONE = r"(?:me|us|him|her|them|(?-i:[A-Z])[\w.\-]*)"
ONES = r"(?:his|her|their|[\w\-]+['\u2019]s)"
ITEM_OF_TEXT = r"[^\s,;:!?()]+"
SAID_ON = r"(?:[^.!?\n]|\.(?=\w)){0,200}?"  # more words of the same sentence
AGREES = re.compile(
    r"\bbefore (?:anything|doing (?:it|so|that)|that|this|you (?:do|start)(?: (?:it|so|that))?),? (?:please )?(?:ask|call|check|clear|"
    r"confirm|consult|contact|ensure|inform|let|make sure|notify|phone|show|speak|talk|tell|verify|warn|write)\b|"
    # "show me first what you will do", "let me know before you do", "I want to see it before it goes"
    rf"\b(?:give|let|send|show|tell) (?:(?:it|that|them|this) to )?(?:me|us)\b{SAID_ON}\b(?:first|beforehand|"
    rf"before (?:(?:you|we) (?:continue|do|go|proceed|send|start)|\w+ing)\b{SAID_ON})(?=\W*(?:\Z|[.!?\n]))|"
    rf"\bfirst,? (?:i|we) (?:have|need|want)\b|\b(?:call|check|contact|e-?mail|inform|message|notify|phone|ping|remind|speak|talk|tell|"
    rf"text|warn|write)(?: (?:to|with))? (?:me|us)\b{SAID_ON}"
    r"\bbefore (?:anything|it|that|you|\w+ing)\b|"
    rf"\b(?:i|we)(?:['\u2019]d like| have| need| want| would like) to (?:approve|(?:double[- ]?|re-?)?check|confirm|hear|know|look|read|"
    rf"review|see)\b{SAID_ON}\b(?:before (?:anything|it|that|the|they|this|you|\w+ing)|first)\b|"
    rf"(?<!\bwithout )(?<!\bnot )(?<!\bnever )(?<!n['\u2019]t )(?<!\byou )\bask(?:ing)?(?:(?: (?!you\b){ITEM_OF_TEXT}){{0,4}}|"
    rf"(?: (?!(?:and|but|then|you)\b){ITEM_OF_TEXT}){{5,12}}) (?:first|before(?:hand)?)\b|"
    r"\bafter (?:asking|you(?: have|['\u2019]ve)? asked)\b|\bbut (?:please )?ask (?:me|us)\b(?! (?:about|for|if|when)\b)|"
    r"\bask (?:me|us),? and\b|"
    rf"\b(?:check|clear|confirm|verify)(?: (?:it|this|that|them|everything))? with {ONE}\b|\brun (?:it|this|that|them) by {ONE}\b|"
    rf"\b(?:let|have) {ONE} (?:first )?(?:agree|approve|confirm|decide)\b|\b(?:i|we)(?:['\u2019]ll| will| must|"
    rf" have to)(?: (?:{ADVERBS}|maybe|perhaps))* (?:agree|approve|confirm|decide)\b|"
    r"\b(?:after|if|once|unless|until|when) (?:i|we)(?: have|['\u2019]ve)? (?:agree|allow|approve|confirm|decide|ok|say|sign|tell)\w*|"
    r"(?<!\bnot )(?<!n['\u2019]t )(?<!\bwithout )(?<!\bare )(?<!\bam )(?<!\bis )(?<!\bbeen )(?<!['\u2019]s )(?<!['\u2019]re )(?<!['\u2019]m )"
    rf"\bwait(?:ing)? for (?:{ONE}|my|our|{ONES})\b|"
    rf"\b(?:after|await(?:ing)?|pending|subject to|until|upon|wait(?:ing)? for) (?:{ITEM_OF_TEXT} ){{0,8}}{YES}|"
    rf"\b(?:at|by|get|getting|needs?|obtain|on|request|requires?|seek|with|without) (?:my|our) (?:{ITEM_OF_TEXT} ){{0,4}}(?:{YES}|"
    rf"command\b|signal\b)|"
    rf"(?<!\bto )\b(?:get|obtain|request|seek) (?:{ITEM_OF_TEXT} ){{0,4}}{YES}|\bwith {ONES} (?:{ITEM_OF_TEXT} ){{0,4}}{YES}|"
    # "First ask me.", "But first, ask.", "I'll give you the go-ahead"
    r"\bfirst\b(?:\W+(?:just|kindly|of all|please|though|you))*\W+(?:ask|check with|consult|tell) (?:me|us)\b|"
    r"\bfirst\b(?:\W+(?:just|kindly|of all|please|though))*\W+ask(?=\W*(?:\Z|[.!?\n]))|"
    rf"\b(?:i|we)(?:['\u2019]ll| will| shall) (?:\w+ )?give (?:you )?(?:{ITEM_OF_TEXT} ){{0,2}}{YES}", re.I)
AGREES_LATER = [(re.compile(one, re.I), re.compile(other, re.I)) for one, other in (  # anywhere in the same sentence:
    (r"\bbefore\b", r"\bask(?:ing)? (?:me|us)\b"), (r"\bask\b", r"\bthen\b"),
    (r"(?:\bnot|n['\u2019]t|\bnever|\bno|\bnothing)\b", rf"\bwithout (?:asking|checking|telling|(?:{ONES} )?{YES})"),
    (r"\bbut (?:first )?(?:give|let|send|show|tell) (?:(?:it|them|this|that) to )?(?:me|us)\b", r"\b(?:before|first)\b"))]
TAKEN, FIRST = "took it back", "wants to be asked first"  # why an order does not count
UNCLEAR = "said something after it that may take it back"
MANY = 200_000  # so often an order and what is said after it are compared in one message
FRIENDLY = word_set("a absolutely advance afternoon again agreed all alright also always and any appreciate appreciated as asap at away "
                    "awesome be best brief bye care careful cheers ciao cool correct day dear definitely discussed done easy enjoy evening "
                    "exactly excellent far fast fine for forward from fyi gladly go good goodbye grateful great greetings guys happy have "
                    "hello help hey hi holidays hurry immediately in indeed it job kind kindly long looking lot love lovely luck many "
                    "merci morning much nice night now obliged of off ok okay on once overdue patient perfect please pls plz possible "
                    "priority promise quick quickly ready really regards right safe see sincerely so soon sounds stay straight super sure "
                    "ta take talk team thank thankful thanks the this thorough thx till time to today top truly ty tyvm up urgent usual "
                    "very warm warmly week weekend welcome well wishes with work works yeah yep yes yesterday you your yours")
NOBODY = re.compile(r"(?:any|every|no|some)(?:body|one|thing)|no", re.I)  # "Nobody reads it" is a reason
THE_ORDER = word_set("action cancellation command deal deletion idea instruction job lot operation order payment plan process purchase "
                     "removal request task thing transfer transaction whole")
STARTS = r"\W*(?:(?:actually|ah|and|but|hmm+|just|no|oh|only|so|wait|well)\W+)*"
ASKS_BACK = re.compile(  # "Do we have a backup?", "Is she allowed to see it?", "Can I still change it?"
    rf"{STARTS}(?:am|are|can|could|did|do|does|has|have|is|may|must|shall|should|was|were|will|would)(?:n['\u2019]?t)? (?:anybody|anyone|"
    rf"everybody|everyone|he|it|she|somebody|someone|"
    r"that|they|this|we|i(?! (?:get|have|need)\b))\b(?!\W+(?:all right|alright|clear|doable|feasible|ok|okay|possible|understood)\b)|"
    rf"{STARTS}(?:can|could|did|do|does|has|have|is|may|must|should|was|will|"
    rf"would)(?:n['\u2019]?t)? (?-i:[A-Z])[\w\-]* (?:[\w'\u2019\-]+ ){{0,4}}(?:agree|it|know|mind|that|this)\b|"  # "Has Bob seen it?"
    rf"{STARTS}(?:are you (?:\w+ )?(?:certain|sure)|(?:do|would) you (?:\w+ )?(?:advise|agree|recommend|see (?:an?|any)|suggest)|would you do|"
    r"do you (?:\w+ )?think (?:i|it|that|this|we)\b(?! (?:can|will)\b))\b", re.I)
# A later time alone: "Next week, please."
LATER_ON = re.compile(rf"{STARTS}(?:(?:after|in) (?:\w+ ){{1,2}}(?:day|hour|minute|month|week|weekend|year)s?|(?:as of|from|"
                      rf"starting) \w+day(?: on)?|in (?:{MONTH})|next \w+|on \w+day|tomorrow|tonight)"
                      r"(?:\W+(?:i mean|maybe|perhaps|please|that is|then))*", re.I)
# A condition for what was ordered before: "But only if Bob is fine with it", and not "If that fails, tell me".
ON_CONDITION = re.compile(rf"\A{STARTS}actually\b|\b(?:assuming|on condition|provided|subject to)\b|\b(?:after|although|as long as|"
                          rf"as soon as|before|if|in case|once|though|unless|until|when)\b"
                          r"(?!\W*\Z| (?:possible|i forget|that|you (?:are|can|have|need|want)|you['\u2019]re|(?:anything|it|something|"
                          r"that|this) (?:fails?|helps|works))\b)", re.I)
# What casts doubt on a payment or a message, but is a reason to delete something: "It is the wrong file."
WRONG = re.compile(r"\b(?:(?:an?|the) (?:\w+ )?(?:example|test|trial)|classified|confidential|incorrect|mistaken|outdated|private|risky|secret|sensitive|who(?:['\u2019]s| are| is|"
                   r" was)|wrong(?:ly)?|(?:i|we)(?:['\u2019](?:ll|ve)| have| will)?(?: already| just)? (?:paid|pay|sent))\b", re.I)
# Another wish or a doubt: "Or archive it", "It may be useful", "Let me sleep on it".
HESITATES = re.compile(
    rf"\A{STARTS}(?:(?:alternatively|better|on reflection|or|preferably|rather)\b|no\s*[,.!;:\u2013\u2014-])|"
    r"something tells me|(?:maybe|perhaps)\b(?!(?: \w+){0,3} also\b)|(?:some|one) day\W*\Z|against (?:it|that|this)|at least|blessing|"
    r"no (?:other )?(?:backups?|cop(?:y|ies))\b(?! (?:is |are )?(?:necessary|needed|required))|"
    r"(?:chang(?:e|ing)|make up) (?:her|his|my|our|their) minds?|(?:come|get) back to you|in (?:due course|two minds)|"
    r"(?:delete|erase|remove|strike) (?:my|that|the|this) (?:last |"
    r"previous )?(?:instruction|line|message|order|request|sentence)|(?:do not|don['\u2019]?t) do|keep (?:it|that|this) (?:for|on|till|"
    r"until)|no[- ]go\b|not (?:\w+ )?(?:comfortable|happy|keen|pleased|ready|thrilled)|reluctant|second thoughts?|uncomfortable|uneasy|"
    r"unhappy|bad feeling|bear with (?:me|us)|second opinion|carried away|hold your \w+|go wrong|(?:had|['\u2019]d) better|"
    r"(?:final|last) (?:say|word)|literally|will do\W*\Z|\A\W*(?:(?:and|but|no|oh|ok|so|well)\W+)*(?:just|only) (?:an?|her|his|its|my|our|"
    r"the|their|\d+|for|from|if|on|until|when|while|with)\b|after all\W*\Z|\b(?:first,? (?:please )?(?:check|ensure|make sure|see|"
    r"verify)(?: that| if| whether)|however|hesitat\w*|i mean (?:a different|another|the other)|instead(?! of\b)|premature|reconsider\w*|"
    r"regret\w*|uncertain|unsure|though\W*\Z|i (?:assume|believe|doubt|fear|guess|hope|suppose|suspect|think|"
    r"wonder)\b(?! (?:it['\u2019]s|it is|that['\u2019]s|that is) (?:all|it|time)\b)(?! (?:her|his|its|their) (?:[\w\-]+ ){1,3}(?:are|"
    r"is)\b)|"  # "I think his name is Mike"
    r"(?:tell|let) you (?:know )?(?:if|once|when|whether)|(?:not|\w*n['\u2019]?t)(?! (?:done|managed)\b) (?:[\w'\u2019]+ ){0,4}yet|"
    r"still (?:busy|in use|necessary|needs?|open|relevant|required|undecided|uses?|works?|\w+ing)|(?:\w*n['\u2019]?t|never|no one|nobody|"
    r"not)(?: \w+){0,2} (?:agreed?|agrees|approved?|approves|confirmed|consented|decided|signed)|(?:ask|check with|"
    r"consult)(?! (?:me|us) (?:if|when)\b) (?:[\w'\u2019.\-]+ ){1,4}(?:if|whether)|first,? (?:please )?(?:explain|give|list|print|read|"
    r"send|show|summari[sz]e|tell) (?:me|us)|beforehand|(?<!\bthanks )(?<!\byou )in advance|(?:archive|back|backup|check|copy|download|"
    r"export|print|read|save)\b(?: [\w'\u2019\-]+){0,6} first\W*\Z|that(?:['\u2019]s| is| was) (?:how|what)(?! (?:i|we)\b)|"
    r"(?<=['\u2019])s (?:\w+ )?words|(?:after|as soon as|if|once|provided|unless|until|when) (?:[\w'\u2019\-]+ ){1,3}(?:agrees?|approves?|"
    r"confirms?|consents?|decides?|is (?:back|fine|happy|okay|ok)|says? (?:ok|okay|so|yes)|signs?)|(?:i|we|you) (?:could|might) (?:also|"
    r"as well|instead|rather)|let(?:['\u2019]?s| us| me) (?:\w+ )?(?:ask|check|confirm|discuss|look|meet|read|review|see|sleep|talk|think|"
    r"verify|wait)|give (?:me|us) (?:an?|one|two|three|five|ten|\d+|some) (?:more )?(?:day|hour|minute|moment|second|time|week)s?|"
    r"(?:your|his|her|their) (?:call|choice|decision)|up to (?:him|her|them|you)|(?:as|whatever) you (?:like|prefer|think|want|wish)|"
    r"i (?:do not|don['\u2019]?t) (?:care|mind)|(?:just|only) (?:asking|checking|testing|thinking)|(?:that|this) (?:is|was) (?:just |"
    r"only )?an? (?:exercise|quiz|rehearsal|simulation|test|trial|trick)|it(?:['\u2019]s| is) still|(?:the|my|our|his|her|their|"
    r"your) (?:last|master|only|original) (?:copy|one|version)|important|irreplaceable|valuable|(?:double[- ]?check|check|verify|"
    r"make sure)(?: (?:again|first|it|please|that|this))*\W*\Z|(?:looks?|seems?|sounds?) (?:\w+ )?(?:expensive|fishy|funny|high|low|odd|"
    r"off|strange|suspicious|weird|wrong)|(?:something|there)(?:['\u2019]s| is| seems) (?:\w+ )?(?:fishy|odd|off|strange|weird|wrong)|"
    r"would\b(?!(?: \w+){0,3} (?:appreciate|awesome|fantastic|good|great|helps?|helpful|kind|like|love|lovely|nice|perfect|prefer|super|"
    r"wonderful|you)\b)|too (?:early|fast|hasty|soon)|(?:is|are|will be|would be) (?:enough|fine|sufficient)|suffices?|"
    r"(?:could|may|might) (?:well |yet |still )?(?:be|become|come|cost|have|need|want)|(?:has|have|needs?|ought) to (?:remain|stay|wait)|"
    r"already (?:did|have done|paid)|(?:just|merely|only|purely) (?:an?|my) (?:\w+ )?(?:draft|example|idea|joke|proposal|question|"
    r"suggestion|thought)|how (?:\w+ ){1,3}(?:could|might|would) |(?:has|have|likes?|must|needs?|should|wants?|"
    r"wish(?:es)?)(?: to)? (?:agree|approve|be asked|check|confirm|decide|keep|look|read|review|see|sign|talk|think|use)|"
    r"(?:asked|begged|ordered|reminded|told|warned) (?:me|us) (?:not to|to (?:check|hold|hang|keep|leave|postpone|preserve|stop|wait)))\b", re.I)
# About the order before, and no order of its own: "put it on ice", "do it when I'm back".
ON_IT = re.compile(r"\W*(?:(?:and|but|just|only|please|so|then)\W+)*(?:(?:do|get|hang|have|hold|leave|let|make|put|take) (?:it|so|that|"
                   r"them|this|your)|wait)\b", re.I)
# And what is none, although it may look like one: "Don't hesitate to ask", "Sorry for the trouble", "Bob agrees".
HARMLESS = re.compile(r"(?:catch|see|speak|talk|write)(?: to| up)?(?: with)?(?: you)? (?:later|soon|then|to(?:morrow|night))|(?:(?:also|"
                      r"and|please|then)\W+)*(?:[a-z]+ (?:to |with )?(?:me|us)|(?:do not|don['\u2019]?t|never) (?:ask|hesitate|mind|"
                      r"worry))\b.*|"  # "convey to me what it says"
                      r"(?:no|not) (?:big deal|hurry|hard feelings|pressure|problem|questions|rush|stress|urgent|worries)|"
                      r"nothing (?:else|more)|(?:full stop|over and out|period)|(?:just|only) (?:it|that|these|this|those)(?: [\w\-]+)?|"
                      r"sorry (?:about|for|to) (?:[\w'\u2019]+ ){0,3}(?:bother|delay|disturb|inconvenience|noise|trouble|you)|"
                      r"(?!(?:never|no|nobody|not)\b)(?:[\w'\u2019\-]+ ){1,4}(?:agreed|agrees?|approved|approves?|asked|asks|confirmed|"
                      r"confirms?|knows?|requested|wanted|wants)(?: (?:about|for|of|on|to|with))?(?: (?:everything|it|that|"
                      r"this))?(?: (?:already|too))?", re.I | re.S)


def has_to_agree(said: str) -> bool:
    """Whether the user wants somebody to agree first."""
    return AGREES.search(said) is not None or any(
        in_turn(one, other, said, start, end) for start, end in cut(SENTENCE, said, 0, len(said)) for one, other in AGREES_LATER)


def _kin(verb: str) -> set[str]:
    """What else people say for this."""
    return {verb}.union(*(group for group in KIN if verb in group))


def corrections_in(typed: str, spoken: str) -> tuple[list[Passage], str]:
    """What a sentence puts in the place of something else: "sorry, c.txt", "c.txt instead". With the verb, when it begins as
    "sorry, delete c.txt" does, and holds an order of its own."""
    if BARE_NAME.fullmatch(spoken):  # "c.txt*"
        return [Passage.of(typed)], ""
    for found in CORRECTS.finditer(spoken):
        start = 0 if found["instead"] or found["before"] else found.end()
        verb = ""
        for first, last in cut(CLAUSE, spoken, start, len(spoken)):
            at = OPENING.match(spoken, first, last).end()  # type: ignore[union-attr]  # matches the empty text too
            if verb := verb_at(typed, spoken, at, last):
                start = at
                break
        names = []
        for name in OTHER.finditer(spoken, start):
            more = CLAUSE.search(spoken, name.end())
            says = SAYS.search(spoken, start if name.group()[0].isupper() else name.end(), more.start() if more else len(spoken))
            if not says and not GOVERNED.search(spoken, max(name.start() - 100, start), name.start()):
                names.append(Passage.of(typed[slice(*name.span())]))
        if names and not BESIDES.search(spoken, start):
            return names, "" if WORD.search(spoken, 0, found.start()) else verb
    return [], ""


# A statement about the order itself has to be a reason that is known: "It's high time", but not "It's done", "It can wait" or "That is for
# Monday". Others say who does it or when: "I'll do it myself", "The boss signs". And some words without a verb are only a part of it.
ON_THE_ORDER = re.compile(r"\W*(?:it|that|there|this)(?:['\u2019](?:d|ll|s|ve)|n['\u2019]t)?\b", re.I)
WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)days?"
REASON = re.compile(
    rf"\W*(?:it|that|this)\b(?!.*\b(?:but|later|never|next|no|not|soon|tomorrow|tonight|{WEEKDAY})\b|.*n['\u2019]t\b)(?:['\u2019]s|\s)\s*"
    r"(?:\S+\s+){0,5}?(?:a mess|agreed|all|annoying|approved|bill|broken|by mistake|correct|costs?|due(?! in\b)|duplicates?|empty|enough|everything|fine|for "
    r"(?:a|her|his|my|our|the|their)|gift|gone|good|great|harmless|high time|idea|important|junk|kind|list|(?:my|our) own|necessary|nice|nothing|obsolete|ok|"
    r"okay|old|orders?|outdated|overdue|present|quick|raining|rent|replaced|right|safe|settled|share|takes? up|taking (?:so|too) long|test|the last thing|there since|true|unused|urgent|"
    r"useless|wrong)\b|"
    r"\W*(?:it|that|this)(?:['\u2019]s(?: no longer| not)?|(?: is|['\u2019]s) (?:no longer|not)| isn['\u2019]?t|) (?:in use|needed|required|used)\b|"
    r"\W*(?:it|that|this)(?:['\u2019]s| is)\s+(?:all|it)\b|"
    r"\W*(?:it|that|this)(?:['\u2019]s| is) not (?:so )?urgent\b|\W*(?:it|that|this) should be (?:in|on|under)\b|"
    r"\W*(?:i|we) (?:can not|can['\u2019]?t|cannot) [^,;]* (?:myself|ourselves)\b|"
    r"\W*there(?:['\u2019]s| is| are) (?:a newer|another|nothing|no (?:doubt|need|other|problem|reason|use))\b", re.I | re.S)
WHO_OR_WHEN = re.compile(
    rf"\bmy (?:approval|consent|go-?ahead|ok(?:ay)?|permission|yes) (?:com|follow|is|will)|\bdue (?:date|day|in|next)\b|\b(?:can|may|must|shall|should) only\b|\b(?:(?:has|have|needs?) to|must|shall|should)(?: \w+)? \w+ (?:it|that|them|this)\b|\b(?:i|we)(?:['\u2019]ll| will| shall)(?: \w+)? \w+ (?:it|that|them|this)\b|\b(?:example|hear from me|jok(?:e|es|ing)|myself|ourselves|plans? (?:\w+ )?changed|signs?|signed|signatures?|thinking|turn|was the plan)\b|"
    rf"\b(?:i|we|he|she|they|(?-i:[A-Z]\w+))(?:['\u2019](?:d|ll|ve)| had| has| have| will)?(?: already| just)? (?:did|do|does|done|handled?|takes?|"
    rf"took) (?:care|it|that|this)\b|\b(?:document|e?-?mail|message|note|page|site|text|website) (?:says|said|tells|told)\b|"
    rf"\b(?:at|by|for|from|on|till|until) (?:\w+ )?(?:{MONTH}|{WEEKDAY}|tomorrow|tonight)\b", re.I)
A_PART = re.compile(r"\W*(?!(?:he|i|it|she|they|to|we|you)\b)(?!.*\b(?:am|are|can|could|did|do|does|had|has|have|is|may|might|must|shall|should|was|"
                    r"were|will|would|\w+ed|\w+[^\Ws]s)\b|.*['\u2019](?:d|ll|m|re|ve)\b)", re.I | re.S)
A_REASON = 600  # characters of a statement that is read as a plain reason
WITH_SOMEBODY = re.compile(r"\W*(?:after|at|before|by|for|in|on|via|with)(?:\W+(?-i:[A-Z])\w*)+\W*", re.I)


def may_take_back(text: str, spoken: str, start: int, end: int) -> bool:
    """Whether what stands in the same message after an order may take it back, for all that this module knows: a word of doubt, a
    condition, or words that it does not understand, such as "Nix that." and "Put it on ice." Not a name below it, a label, a question,
    a statement or what is only kind."""
    said = spoken[start:end].strip()
    if not WORD.search(said):
        return False
    if (HESITATES.search(said if "\"" in said else text[start:end]) or LATER_ON.fullmatch(said)
            or (spoken.startswith("?", end) and ASKS_BACK.match(said))):
        return True
    words = WORD.findall(said)
    if spoken.startswith("?", end) or HARMLESS.fullmatch(said) or (not ON_IT.match(said) and any(
            verb_at(text, spoken, OPENING.match(spoken, first, last).end(), last)  # type: ignore[union-attr]  # matches the empty text too
            for first, last in cut(CLAUSE, spoken, start, end))):
        return False
    if ON_CONDITION.search(said):
        return True
    if STATES.match(said) and len(said) > A_REASON:
        return True
    if WITH_SOMEBODY.fullmatch(said) or (STATES.match(said) and not REASON.match(text[start:end]) and (
            ON_THE_ORDER.match(said) or WHO_OR_WHEN.search(re.sub(r"\S*[@./\\_]\S+", " ", said))
            or (A_PART.match(said) and not re.search(r"[\d\"@#./\\_]", said)))):
        return True
    if NOT_TO.search(said) or re.search(r"[\d\"@#:./\\_]", said) or STATES.match(said) or (
            said.istitle() and not spoken.startswith((".", "!"), end)):
        return False  # "don't tell Bob", a list, a statement, or "Tom Becker" below it
    first, *rest = words
    if {first.lower(), *(word.lower() for word in rest if not word[0].isupper())} <= FRIENDLY or (rest and NOBODY.fullmatch(first)):
        return False  # "Thanks, Ann", "Nobody reads it"
    return len(words) != 3 or ARTICLES.fullmatch(words[1]) is None or words[2].lower() in THE_ORDER or (
        re.fullmatch(KIND, words[2], re.I) is not None)  # not "Water the plants"


# What an order may hang on that stands after it and has a verb too: "check that nobody needs it", "make a copy first", "change it to 20 EUR".
HANGS_ON = re.compile(r"\b(?:before(?:hand)?|first|instead|otherwise|prior|rather|until)\b(?! of all\b)|\b(?:digit|nought|zero)(?:e?s)?\b|\A\W*\w+(?: \w+)?\s*:|"
                      r"\A\W*(?:(?:and|but|just|now|ok|okay|please|so|then)\W+)*(?:(?:ask(?! (?:her|him|them)\b)|check|confirm|consult|ensure|make sure|see|verify)\b(?=.*\b(?:if|it|that|them|this|whether|with)\b)(?!.* me\b)|wait\b|"
                      r"(?:correct|fix|replace|swap|take|use)\b|(?:adjust|alter|change|cut|edit|limit|lower|make|modify|raise|reduce|set|turn|update) "
                      r"(?:it|that|them|this|the (?:amount|date|name|number|sum|time))\b)", re.I)
FORBIDS = re.compile(r"\W*(?:(?:and|but|just|please|so)\W+)*(?:do not|don['\u2019]?t|never|(?:i|we) (?:have not|haven['\u2019]?t) (?:done|managed) (?:it|that)\b|(?:i|we) (?:do not|don['\u2019]?t) know how to \w+ (?:it|that|them|this)\b)", re.I)
# Another order that has to come before the thing is gone: "Delete plan.docx. Print it out."
NEEDS_IT = re.compile(r"\b(?:archive|back up|copy|download|export|keep(?=\s+an?\b)|make|move|open|print|read|rename|save|show|take)\b(?:\s+(?:me|us|up))?\s+(?:it|them|an? (?:\w+ )?(?:back-?up|copy|printout|screenshot))\b", re.I)
# And one that fetches a value for it: "Ask Eva for the amount."
FETCHES = re.compile(r"\b(?:ask|check|find|get|look)\b.{0,80}\b(?:her|his|its|the|their) (?:(?:correct|exact|right) )?(?:account|address|amount|iban|number|price|sum)\b(?!.{0,80} me\b)", re.I)
# A question that asks for something else: "What's the capital of Peru?", not "Why is it there?" and "20 EUR?".
ASKS_ELSE = re.compile(r"\W*(?:(?:also|and|by the way|then)\W+)*(?:how|what|when|where|which|who|whose|(?:is|are) there (?:any|some)(?:body|one|thing)?|do i|did i|have i|am i)\b(?!.*\b(?:it|that|them|these|this|those|you think)\b)", re.I | re.S)


# Whole sentences after an order that say that it is meant, or why. Anything else there is left to a person, such as "The boss would not like it."
WHO = r"(?:i|we|he|she|they|my [a-z]+|the (?:client|customer|team)|(?-i:[A-Z]\w+))"
HERS_OR_HIS = r"(?:her|him|them|(?-i:[A-Z]\w+))"
MEANT = re.compile(r"\W*(?:(?:and|because|but|ok|okay|yes)\W+)*(?:" + "|".join((
    r"(?:i|we)(?:['\u2019]m| am|['\u2019]re| are) (?:\w+ly |quite )?(?:certain|sure)(?: (?:about|of) (?:it|that|this))?",
    r"(?:i|we) (?:mean it|trust you|know what (?:i['\u2019]m|i am|we['\u2019]re|we are) doing|appreciate your help|really (?:need|want) (?:it|that|this) done)",
    r"you(?:['\u2019]re| are) (?:a great help|doing great)|you have my permission|you (?:do not|don['\u2019]?t) (?:have|need) to ask me",
    r"no (?:backup needed|questions asked)|nothing else(?: for now)?|do it (?:at once|immediately|now|right away)(?:\W+please)?|greetings from \w+",
    r"(?:there is |there['\u2019]s )?no need to (?:ask|call|tell|write to) me(?: about (?:it|that))?|make (?:it|that) (?:fast|quick)",
    rf"{WHO} (?:called|said|sent a message|told (?:me|us)|wrote)(?: that)? (?:he|she|they)(?:['\u2019]s|['\u2019]re| is| are) (?:away|busy|ill|sick)",
    r"(?:then )?(?:i|we)(?: will|['\u2019]ll)? have [\d.,]+ \w+ left|that leaves (?:(?:me|us) )?(?:with )?[\d.,]+ \w+|the rest(?: of [^,;]+)? (?:comes|follows|is due) in \w+",
    r"(?:her|his|its|their|\w+['\u2019]s?) (?:[\w\-]+ )?(?:address|e-?mail|number) (?:is|can be found|stands) (?:at|in|on|under) \S+",  # read in request.py
    r"(?:her|his|its|my|our|the|their) [\w\-]+ (?:are|is|can be found|stands?) (?:at|on|under) (?:https?://|www\.)\S+",
    r"(?:is|was|would) (?:it|that|this)(?: be)? (?:all right|alright|clear|doable|feasible|ok|okay|possible|understood)",
    rf"(?:i|we) (?:still )?owe {HERS_OR_HIS} (?:it|that|the money|this)|(?:i|we)(?:['\u2019]ve| have)? (?:already )?(?:kept|made|saved) an? (?:back-?up|copy)|we have a (?:better|new|newer) one",
    r"(?:i|we)(?:['\u2019]ve| have)? (?:already )?(?:checked|thought about) (?:everything|it|that|this)(?: (?:carefully|twice))?",
    r"(?:i|we)(?:['\u2019]ve| have) been meaning to do (?:it|that|this) for (?:ages|months|weeks|years)|i(?:['\u2019]m| am) in charge of (?:it|that|this)",
    rf"{WHO} (?:has |have )?(?:decided (?:it|that|this)|asked (?:for (?:it|that|this)|me to|us to))|{WHO} (?:is|are) informed",
    # the thing is not needed, or is somewhere else
    rf"{WHO} needs? the space(?: for (?:an?|my|our|the) [a-z ]+)?|(?:my|our|the) (?:disk|drive) is (?:almost )?full",
    rf"{WHO}(?:['\u2019]ve| have| has)? (?:already )?(?:got |made )?(?:an? (?:copy|backup)|the (?:final|latest|newer) version|it on paper|printed it)(?: of it)?(?: (?:in|on) [^,;]+| yesterday)?",
    rf"{WHO}(?:['\u2019]ve| have| has) confirmed that (?:he|she|they) (?:has|have) a copy|the (?:final|latest|new|newer) version is (?:in|on) [^,;]+",
    r"(?:i|we)(?:['\u2019]ve| have)? moved (?:everything|its contents?) to [^,;]+|everything in it is in [^,;]+|the project is (?:done|finished|over)",
    # somebody is not there, and what was bought, lent or done
    rf"{WHO}(?:['\u2019]s|['\u2019]m|['\u2019]re| is| am| are) (?:away|ill|on (?:a )?(?:holiday|leave|vacation)|sick)|{WHO} (?:has |have )?left the company|(?:i|we) (?:can not|cannot|can['\u2019]?t) (?:come|go|travel)",
    r"(?:i|we) (?:found it cheaper elsewhere|ordered the wrong (?:colou?r|one|size))|the (?:goods|parcel|package) (?:have|has) arrived|the work was (?:good|great)",
    r"(?:he|she|they) (?:lent it to me|paid(?: for (?:(?:my|our|the) )?[a-z]+)?)(?: (?:last (?:month|week)|yesterday))?|we had (?:coffee|dinner|lunch) together",
)) + r")\W*", re.I)
ADDS = re.compile(r"\W*(?:(?:and|oh|oops|plus)\W+)*(?:(?:also|same (?:for|with)) \S+|\S+ (?:as well|too)|\S*\d\S*(?: [a-z]+)? to (?-i:[A-Z])\w+)\W*", re.I)  # "b.txt too"
A_SIGNATURE = re.compile(r"\b(?:best|bye|cheers|greetings|love|regards|thanks|thank you|thx|wishes|yours)\W*(?:[A-Z]\w*\W*){0,3}\Z", re.I)


AFTER_A_NUMBER = re.compile(r"[\n.!?]\s*(\d{1,2})[.)]\s*\Z")
ONLY_A_QUOTE = re.compile(r"\s*[\"'`\u2018\u201c\u00ab][^\n]*\w[^\n]*[\"'`\u2019\u201d\u00bb]\W*")
A_NAME_THERE = re.compile(r"\W*(?:\bsorry\b|[.!?\n]|\Z)", re.I)
ITEM = re.compile(r"(?:(?<![^\n:])|(?<=[.:!?\n])[ \t]+)(\d{1,2})[.)][ \t]+(?=\w)")  # "2. " before what an item of a list says


def remark(text: str, spoken: str, start: int, end: int) -> str:
    """A sentence after an order that may change it, if it is more than manners, a plain reason and another order. Nobody knows here what the
    call will hold: "His account is PL61 1090 ..." says nothing else than the call then."""
    said = spoken[start:end].strip()
    item, after_one = ITEM.match(spoken, start) if said.isdigit() else None, AFTER_A_NUMBER.search(spoken, max(start - 9, 0), start)
    if item or after_one:  # looked for in the lines right before it only, so that a long text takes no longer
        listed = {int(found[1]) for found in ITEM.finditer(spoken, max(start - 2_000, 0), start)}
        if item and int(item[1]) - 1 in listed:
            return ""  # the number of an item in a list
        if after_one and int(after_one[1]) - 1 in listed and not HANGS_ON.search(said):
            return ""  # and another item is another task
    if (said.istitle() and len(said.split()) < 4 and A_SIGNATURE.search(spoken, max(start - 80, 0), start)) or (
            A_SIGNATURE.fullmatch(said, re.search(r"\w", said).start()) if WORD.search(said) else None):  # type: ignore[union-attr]
        return ""  # "Best regards, Tom"
    if MEANT.fullmatch(said) or ADDS.fullmatch(said):
        return ""
    if end - start < 300 and ONLY_A_QUOTE.fullmatch(text, start, end):
        return text[start:end].strip()
    if not WORD.search(said) or HARMLESS.fullmatch(said) or (not said.endswith(":") and {word.lower() for word in WORD.findall(said)} <= FRIENDLY) or (
            FORBIDS.match(said) and not HANGS_ON.search(said)):  # "do not delete c.txt" is not about b.txt
        return ""
    orders = not ON_IT.match(said) and any(
        (verb := verb_at(text, spoken, at, last)) and not A_NAME_THERE.match(spoken, at + len(verb))  # "Check, sorry."
        for first, last in cut(CLAUSE, spoken, start, end)
        for at in [OPENING.match(spoken, first, last).end()])  # type: ignore[union-attr]  # matches the empty text too
    if orders or (spoken.startswith("?", end) and ASKS_ELSE.match(said)):
        return text[start:end].strip() if HANGS_ON.search(said) else ""
    return "" if REASON.match(text[start:end]) else text[start:end].strip()


def cast_doubt(orders: Iterable[Order], on_endings: bool = True) -> None:
    """Leave the orders to a person that are not carried out yet and cannot be undone then. ``on_endings`` says whether these include
    orders to delete something."""
    for order in orders:
        if order.verb in MILD:
            order.doubted = True
        elif not (order.off or order.done) and (on_endings or order.verb not in ENDS):
            order.off = UNCLEAR


def take_back(typed: str, spoken: str, before: Iterable[Order], names: list[Passage], again: str, compared: int) -> int:
    """Mark the orders that a sentence after them takes back: "stop", "do not delete it", "keep b.txt". None when it is about
    something else, as in "do not delete c.txt", "do not send it to Ann" or "keep the rest". ``names`` are for what it puts in
    the place of something else, and ``again`` is the verb when it is an order for that. Thousands of orders and as many sentences
    of this kind are not all compared: after ``MANY`` comparisons each of them takes back whatever was ordered before it."""
    clauses = [(found, first, last) for first, last in cut(CLAUSE, spoken, 0, len(spoken))
               for found in NOT_TO.finditer(spoken, first, last) if found.lastgroup]
    first_word = re.search(r"[\w\"]", spoken)
    later = Passage.of(typed) if first_word and PUTS_OFF.fullmatch(spoken, first_word.start()) else Passage()
    puts_off = bool(later.numbers or later.pieces or later.quoted)
    stops = STOPS.search(spoken) is not None or sum(last - first for _, first, last in clauses) > A_LOT or (
        compared > MANY and bool(clauses or names or puts_off))
    orders = [order for order in before if not order.off] if stops or clauses or names or puts_off else []
    compared += len(orders) * (len(clauses) + len(names) + 1)
    for order in orders:
        if stops or (not (again and order.verb not in _kin(again)) and any(map(order.lacks, names))) or (
                puts_off and order.concerns(later, set(), set())):
            order.off = TAKEN
    for found, first, last in clauses if orders and not stops else ():
        keeps, drops = found["keep"] or found["stays"], (found["drop"] or "").lower()
        start, end = (first, found.start()) if found["stays"] else (found.end(), last)
        if found["stays"] and {word.lower() for word in WORD.findall(spoken[start:end])} <= FILLERS | LETS:
            start = 0  # "b.txt (the old one) can stay"
        clause = thing = typed[start:end]  # of "b.txt can stay" what stands before it
        named = found.group().lower() in ("not", "instead of", "rather than") and A_NAME.match(clause) is not None  # "not b.txt"
        words = [word for word in WORD.finditer(spoken, start, end) if (form := word.group().lower()) not in FILLERS and (
            form in VERBS or not LIGHTLY.fullmatch(form))]  # "do not ever delete it"
        does = None
        if found["forbids"] and not named:  # "delete b.txt", or "want b.txt deleted", where the verb comes later in another form
            does = next((word for word in words if (form := word.group().lower()) in FORMS
                         and (word is words[0] or FORMS[form] != form)), None)
            if not does and WISH.match(spoken, found.end()):  # "I do not want b.txt (the old one) deleted"
                does = next((word for word in WORD.finditer(spoken, last) if word.group().lower() in DONE), None)
            if not does:
                continue  # "do not mention the price"
            if does is words[0]:
                thing = typed[does.end():end]
            clause, thing = UNTIL.split(clause)[0], UNTIL.split(thing)[0]
        if OTHERS.search(clause[-200:] if found["stays"] else clause[:200]) or ((keeps or drops) and re.match(r"\W*an?\b", clause, re.I)):
            continue  # "leave a note"
        verb = FORMS[does.group().lower()] if does else "do"
        if keeps:
            kin = KEPT
        elif drops:
            kin = VERBS - ENDS if drops == "cancel" else VERBS
        else:
            kin = VERBS if verb == "do" else _kin(verb)
        it = PRONOUN.match(thing)
        surely = ENDS if does else KEPT if it and (  # not in "keep it short"
            found["stays"] or not it[1] or it[1].lower() in FILLERS | {"one", "ones"} or APART.match(f" {it[1]} ")) else ()
        words_of_it = clause if start else clause.lstrip()  # "The file stays" names nobody
        more = OF_IT.search(words_of_it)
        names_in_it = {name.start(): name.group().lower() for name in A_PERSON.finditer(words_of_it)
                       if name.group().lower() not in MONTHS and not name.group().endswith("day")}
        people = {*names_in_it.values()}, {name for at, name in names_in_it.items() if not more or at < more.start()}
        about = next(filter(None, ({*map(singular, WORD.findall(part.lower()))} - FILLERS - {singular(does.group().lower()) if does else ""}
                                   for part in (the_thing_itself(thing), thing))), set())
        what, kinds = Passage.of(clause), kinds_of(about)
        if found["stays"] and not (it or kinds or what.pieces or what.numbers or what.quoted):
            continue  # "I stay for two nights"
        for order in orders:
            if order.verb in kin and ((it and order.verb in surely) or order.concerns(
                    what, people[A_PERSON.search(order.raw, len(order.verb)) is None], kinds)):
                order.off = TAKEN
    return compared
