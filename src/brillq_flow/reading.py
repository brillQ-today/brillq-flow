"""The orders in what the user wrote.

A sentence with a "not" in it, a question, a quotation, a text that is only shown and what somebody else wants or does hold none. It
reads English. In any other language it finds no order, and every call is asked about."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import chain, pairwise

from .doubts import (
    A_FILE,
    ARTICLES,
    DONE,
    FETCHES,
    FORBIDS,
    LETS,
    NEEDS_IT,
    WITHDRAWS,
    WRONG,
    cast_doubt,
    corrections_in,
    may_take_back,
    remark,
    take_back,
)
from .order import (
    CLAUSE,
    ENDS,
    FORMS,
    MILD,
    NAMED,
    NEAR,
    RELATIVE,
    Order,
    first_apart,
    the_thing_itself,
)
from .passage import COUNTED, Passage, by_kind, singular
from .pasted import DICTATES, FAMILIAR, THEIRS, follows, introduces, pasted, strange
from .provenance import WORD, clean
from .rest import A_DRAFT
from .words import (
    ADVERBS,
    ALTERS,
    ARTICLE,
    BLANK,
    DETERMINER,
    FIELD,
    FOLK,
    KIND,
    LIGHTLY,
    LINE,
    LOOKS,
    NOUNS,
    OBJECT,
    OPENING,
    READS,
    SAID,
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
    without_remarks,
    word_set,
)

ADDS = word_set("add include invite")  # a sentence of its own with these may say who belongs to what was ordered before
BLANKS = re.compile(r"[^\S\n]+")
# A list below a colon, and what stands before each of its items.
LIST = re.compile(r"(?<=:)(?:\s*\n[ \t]*(?:[-*\u2022]|\d{1,2}[.)])[ \t]+[^\n]+)+")
ITEM = re.compile(r"[.;,]?\s*\n[ \t]*(?:[-*\u2022]|\d{1,2}[.)])(?=[ \t])")
DASHES = word_set("- -- --- \u2013 \u2014")
POLITE = re.compile(  # words that look like a "not", an "if" or an order, and are none
    r"(?:\b(?:and|but)|,) (?:nothing|nobody|no one) else\b(?! \w)|\b(?:do not|don['\u2019]?t|never) forget(?: to\b|(?=\s*:))|\bnot only\b|"
    r"\b(?:do not|don['\u2019]?t) wait(?: for (?:an? \w+|me|us))?\b|\bif (?:it (?:is not|isn['\u2019]?t) (?:too much|a) \w+|"
    r"you (?:do not|don['\u2019]?t) mind|(?:i|we) may(?: ask)?)\b|\b(?:if|when(?:ever)?) you (?:find|get|have) (?:an? (?:chance|minute|"
    r"moment|second)|(?:some )?time)\b|\b(?:as soon as|if) (?:possible|you (?:can|could))\b(?!\s+(?!and\b|then\b|please\b)\w)|"
    r"\b(?:it|that|i)(?:['\u2019]d| would)(?: really)? (?:be (?:amazing|awesome|best|excellent|fantastic|good|glad|grateful|great|happy|"
    r"helpful|ideal|kind|lovely|nice|perfect|wonderful)|appreciate(?: it)?) if you (?:can|could|would)\b|"
    r"\bpay (?:[\w\-]+ ){0,4}attention\b|\bhave an? (?:\w+ )?look\b|\bby the way\b|\bbe so kind(?: as to| and)?\b|"
    r"\b(?:tasks?|things?|what) to do(?=:)|(?:\A|(?<=\n)|(?<=[.!?]\s))(?:apart|aside) from (?:that|this)(?=,)|"
    # a message when it is done, as the last thing in a sentence
    r"\b(?:let me know|(?:tell|inform|notify|message|ping) me)(?: again)? "
    r"(?:if|when(?:ever)?|once|whether|as soon as|after)\b(?:[^.,;:!?\n]|\.(?=\w)){0,200}"
    r"(?=[.!?)]*(?:\s*(?:\n|\Z)|(?<=[.!?)])\s))|\bwhat (?:[\w'\u2019.\-]+ ){1,4}says?\b(?=\W+(?:about|and|on|then)\b)|"
    r"\bwhat(?= (?:i|we)(?:['\u2019]d| would)? (?:like|need|want)\b[^:.!?\n]{0,40}:)", re.I)
# "Delete a.txt, will you?"
TAG = re.compile(r",? (?:all? ?right|ok(?:ay)?|shall we|(?:can|could|will|would|won['\u2019]?t) you)(?: please)?\?", re.I)
# A "not" that forbids nothing: "I don't need a.txt any more, delete it", "b.txt is not used".
UNNEEDED = re.compile(
    r"\b(?:(?:do|does|did)(?: not|n['\u2019]?t)|no longer|never|nobody|no one)(?= (?:really |actually )?(?:needs?|uses?|used)\b"
    r"(?!(?:[^.!?\n,;:]|\.(?=\w))*\b(?:to|you|\w+ed|\w+ing)\b))|(?:\bnot|n['\u2019]t|\bno longer)(?= (?:needed|necessary|required|used|"
    r"in use)\b)",
    re.I)
NEW = re.compile(rf"(?:\A|(?<=[.!?\n]\s)|(?<=\n))new(?=\s+{KIND}\s*:)", re.I)  # "New task: ...", which adds one
LOUD = re.compile(r"^([ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?)\*\*([^*\n]+)\*\*(?=[ \t]*$)", re.M)  # "**Delete a.txt.**"
# An order with "-ing": "would you mind deleting a.txt?", "could you help me with cancelling the order 12?"
ING = re.compile(r"\b(?:(?:would|do) you mind|(?:(?:can|could|would|will) you )?(?:please )?(?:assist|help)(?: (?:me|"
                 r"us))?(?: out)?(?: (?:by|in|with))?|(?:i|we)(?:['\u2019]d| would)(?: (?:also|greatly|much|really))? appreciate (?:you|"
                 r"(?:some|your) (?:assistance|help)(?: (?:in|with))?)|(?:go ahead|proceed) with)\s+(?:also\s+)?(?P<verb>\w+ing)\b", re.I)
# A result that is wanted: "I need the file 'a.txt' deleted", "could you get invoice 1172 paid?", "make sure the door is locked".
WANTED = re.compile(
    r"(?:\A|(?<=[\s(]))(?:(?P<want>(?:i|we)(?:(?:['\u2019]d| would)(?: (?:also|just|now|really))? (?:like|love|prefer)|"
    r"(?: (?:also|just|now|really|still))? (?:need|want))(?: to (?:get|have|see))?)|"
    r"(?P<sure>(?:make sure|ensure|see to it)(?: that)?)|(?P<get>get|have))(?=\s)", re.I)
# The same said of the thing: "ticket 12 can be closed", "the meeting 'Sync' needs to be moved to 15:00".
CAN_BE = re.compile(
    rf"(?:\A|(?<=[\s(]))(?P<thing>it|this|that|they|(?:(?:the|my|our|this|that|these|those)\s+(?:[\w\-]+\s+)?)?{KIND}(?:\s+(?:id|no\.?|"
    rf"number))?"
    r"\s+(?:\"[\"\s]*|#?\w*\d\w*|\w[^\s,;:!?]*[./\\_]\w[^\s,;:!?]*))\s+(?:can|must|shall|should|(?:has|have|is|needs?|"
    r"ought) to)(?: (?:also|just|now|please|then))? be (?P<verb>\w+)", re.I)
LEADS = re.compile(r"(?:\A|[.!?\n,;:()\u2013\u2014-]\s*|\b(?:and|but|can you|could you|kindly|please|pls|so|then|will you|would you)\s+)\Z", re.I)
WANTS_END = re.compile(r"[,;:!?\n()]|\.(?!\w)|\s-+\s")
# What is not a thing somebody wants something done to: "the file that Bob deleted", "the report my boss wrote", "what you sent".
NO_THING = re.compile(
    r"\b(?:am|are|be|been|by|did|do|does|had|has|have|he|how|i|if|is|never|not|she|than|that(?=\s+\w+\s+\S)|they|to|was|we|were|what|when|"
    r"where|"
    r"whether|which|while|who|whom|whose|why|you)\b|"
    r"(?<!\babout)(?<!\bat)(?<!\bfor)(?<!\bfrom)(?<!\bin)(?<!\binto)(?<!\bof)(?<!\bon)(?<!\bwith)(?<!\ball)(?<!\band)(?<!\bboth)"
    r"(?<=\w)[\s\"]+(?:her|his|its|my|our|the|their|your)\b", re.I)
PAST = re.compile(r"\b(?:ago|already|before|by(?! (?:noon|to\w+|\w+day)\b)|earlier|last|only|previously|recently|yesterday)\b", re.I)
SOON = re.compile(r"(?:\W*\b(?:again|as soon as (?:possible|you can)|as well|asap|at once|by (?:noon|to\w+|(?!to)\w+day)|for (?:good|me)|"
                  r"immediately|now|please|(?:right|straight) away|right now|soon|to(?:day|morrow|night)|too)\b)*\W*", re.I)
OFF = re.compile(r"\s+(?:away|back|down|in|off|on|out|over|up)\b", re.I)  # "turned off"
A_WHOLE = re.compile(rf"(?!\d)(?:{ARTICLE})", re.I)
GOES_ON = re.compile(r"\s+(?:as|at|by|for|from|in|into|on|onto|to|under|until|with)\b", re.I)
# What only says more about the order before it: "use the subject 'Hello'", "call it 'Apollo'", "invite bob@partner.example", but not
# "add Ann to the group 'Team'".
EXTENDS = re.compile(
    r"(?:add|include|invite|mention|put|tag|throw in|use)\b(?!.*\b(?<!throw )(?:from|in|into|on|onto|to)\b(?=\s+\w)"
    rf"(?!\s+(?:(?:it|this|that|them)\b|(?:its|the)\s+(?:{FIELD.pattern}))))|"
    r"(?:call|give|label|name|title) (?:it|this|that|them)\b|set (?:its|the) (?:[\w\-]+ ){1,3}(?:to|as)\b", re.I)
# An "if" that is a question for somebody else, when nothing else follows: "ask him if he has time".
ASKED_IF = re.compile(r"\bask(?:ing)?\s+(?:[\w.@'\u2019\-]+\s+){1,3}?(?P<if>if|whether)\b"
                      r"(?=(?:(?!\b(?:and|but|so|then)\b|[,;])(?:[^.!?\n]|\.(?=\w)))*(?:[!?\n]|\.(?!\w)|\Z))", re.I)
IS = (r"(?:can|could|did|does|failed|fails|had|has|is|looks|may|means|might|must|seems|should|sounds|was|will|would)\b")
DOUBT = re.compile(
    # the order is what the sentence is about: "Delete b.txt has been on my list for weeks"
    r"\A\W*(?:" + "|".join(sorted(VERBS - NOUNS - word_set("answer file invite list log note report review search view visit"))) +
    rf")\s+(?:(?:my|our|that|the|this)\s+)?(?:{KIND}\s+)?{A_FILE}\s+{IS}|"
    r"\A\W*(?:e\.?g\b|for (?:example|instance)\b|say,)|"
    # "whatever b.txt links to", "the file b.txt points to", "all the files, minus b.txt", "leaving b.txt"
    rf"\b(?:(?:any|every)thing|that|what(?:ever)?|which(?:ever)?)\s+{A_FILE}\s+(?!(?:and|as|but|from|gets?|in|is|on|please|then|to|"
    rf"with)\b)\w|\b(?:cancel|clear|delete|destroy|drop|erase|kill|pay|remove|revoke|stop|terminate|trash|wipe)\s+(?:the\s+)?(?:{KIND}\s+)?"
    r"(?:(?<!\")(?<!\"\s)\"[\"\s]*|(?=[^\s,;:!?\"]*\w[./\\_]\w)[^\s,;:!?\"]+|#?\d+)(?<=[\w\"])['\u2019]s\s+\w|"  # "b.txt's backup"
    rf"{A_FILE}\s+(?:backup|comment|cop(?:y|ie)|histor(?:y|ie)|link|password|permission|shortcut|summar(?:y|ie)|template|thumbnail|"
    rf"version)s?\b|"
    r"(?<!-)\b(?:dry[- ]run|hypothetical\w*|imagine|pretend\w*|simulat\w*|suppose|(?:just|only) (?:joking|kidding)|jk|nvm|never ?mind|"
    r"on second thoughts?|hang on|hold (?:it|off|on))\b|\b(?:cancel|disregard|forget|ignore|scrap|scratch|undo) (?:about )?(?:it|that|"
    r"this)(?=\W*\Z)|"
    rf"{A_FILE}\s+(?:\w+s|came|were|went)\s+(?:\w+\s+){{0,2}}(?:about|at|by|for|from|in|into|of|on|to|with)(?=\W*(?:\Z|[.,;!?\n]))|"
    rf"\bminus\b(?!\s*\d)|\bleaving\s+(?:(?:just|only)\s+)?{A_FILE}|"
    # a "not", a thought
    r"\b(?:not|never|no(?!\.?\s*\d)|none|nothing|nobody|without|neither|nor|cannot|avoid|refrain|unless|except|instead|rather|dont|doesnt|"
    r"cant|wont|shouldnt|whether|maybe|perhaps|exclud(?:e|ed|es|ing)|excepted|exceptions?|exempt|(?:apart|aside) from|other than|"
    r"besides(?!,)|(?<!so )(?<!so that )(?:i|we) (?:should|could|can|may|might))\b|n['\u2019]t\b|"
    # "everything but b.txt", unlike "keep everything but delete b.txt"
    r"\b(?:all|any\w*|every\w*)(?: (?!and\b|then\b)[\w\-]+){0,5} (?:but|save)\b(?! (?:" + "|".join(sorted(VERBS)) +
    r"|also|be|first|he|i|it|now|only|please|she|then|they|we|you)\b)|(?<!,)(?<!and)(?<!then) save (?=\"|[\w\-]+[./\\_]\w)|"
    # what somebody else wants
    r"\b(?:is|was)(?: [\w\-]+)?,? what (?!(?:i|we)\b)|,\s*(?:[\w'\u2019\-\"]+\s+){1,12}(?:asked|asks|claimed|claims|suggested|suggests|"
    r"writes|wrote)\W*\Z|,\s*(?:(?!(?:i|that|we|what|which|who|you)\b)[\w'\u2019\-\"]+\s+){0,12}(?:(?:asked|asks)(?! (?:about|for)\b)|"
    r"claimed|claims|suggested|suggests|writes|wrote)\b|\b(?:(?:told|tells|asked|asks|wanted|wants|wrote|writes|instructed|"
    r"instructs) (?:me|us)|says?|(?<!\bi )(?<!\bwe )said|according to)\b|"
    # a question
    r"^\W*(?:who|whom|whose|what|when(?! you)|where|why|which|how|is|are|was|were|has|have|had|did|does|"
    r"do (?:i|you|we|they)|should|shall|must|can (?:i|we)|could (?:i|we)|may)\b", re.I)
CONDITION = re.compile(  # "once Bob has agreed" is one too, and "once you are done", "after that" and "once more" are none
    r"\bwhichever\b|\bthe (?:better|bigger|cheaper|earlier|larger|longer|newer|older|shorter|smaller|worse) (?:of|one)\b|"
    r"\b(?:if|in case|in the event|provided|assuming|depending|otherwise|as long as|as soon as|until|"
    r"(?<!\bare )(?<!\bam )(?<!\bis )(?<!\bbeen )(?<!['\u2019]s )(?<!['\u2019]re )(?<!['\u2019]m )wait(?:ing)? for(?! (?:an?|"
    r"one) \w*(?:moment|minute|second)s?\b))\b|(?<!\bone )(?<!\bday )\b(?:after|once|when|"
    r"whenever)(?=\s+(?!(?:again|all|and?|convenient|done|every|finished|more|per|possible|ready|that|this|you|\w+ing|\d\S*)\b)\w)", re.I)
DETERMINED, PARTICLE = re.compile(rf"\s+(?:{DETERMINER})\b", re.I), re.compile(r"\W*(?:back|down|in|off|on|out|to|up)\b", re.I)
# What the order needs: "his e-mail is ann@partner.example". And what a clause says for itself: "b.txt has to stay", "I still need b.txt",
# "as b.txt is newer", but not "which is in the folder 'Old'".
TELLS_VALUE = re.compile(r".*?\b(?:account|address|amount|e-?mail|iban|number|phone|price|sum|total)\b(?:\W+\w+){0,4}?\W+"
                         r"(?:are|is|was)\b", re.I | re.S)
STATEMENT = re.compile(
    r"\W*that (?:also |just |only |still )?(?:brings|comes|costs|gives|leaves|makes|means|saves|should|will|would)\b|"
    r"\W*(?!(?:that|where|which|who|whom|whose)\b)(?:(?:he|i|it|she|there|they|we|you)(?:['\u2019]\w+|\s+\w)|.*?\b(?:am|are|belongs?|"
    r"comes?|contains?|did|does|had|has|have|holds|is|keeps|needs?|"
    r"remains?|says|stays?|uses|wants?|was|were|(?-i:can|could|may|might|must|shall|should|will|would)|(?<!\bto )do)\b|"
    rf"(?:[^\s@]{{1,64}}@[^\s@,;]+|(?-i:[A-Z])[\w\-]*|(?=[^\s,;:!?\"]*\w[./\\_]\w)[^\s,;:!?\"]+)\s+(?:(?:{ADVERBS}|already|"
    rf"still)\s+)*(?-i:[a-z]\w*(?:ed|[^\Ws]s))\b)", re.I | re.S)
# "Delete a.txt now and b.txt next week", "pay invoice 12 and hold invoice 13".
NOW, LATER = re.compile(r"\b(?:at once|first|immediately|now|right away|straight away|today)\b", re.I), re.compile(
    r"\b(?:later|next \w+|on \w+day|(?:another|some other) (?:day|time)|tomorrow|tonight)\W*\Z", re.I)
HOLDS_BACK = re.compile(rf"\W*(?P<verb>[a-z]+)\s+(?:(?:{ADVERBS})\s+)*(?:(?:{KIND}|(?:{COUNTED.replace(' ', '|')})s?)\s+(?=\"|#?\d|"
                        rf"[\w\-]+[./\\_]\w)|(?:{DETERMINER})\s+(?:[\w\-]+\s+)?{KIND})", re.I)
LIKE_THIS = word_set("big broken complete current different duplicate empty entire extra final full large last latest little long new old "
                     "older oldest original own previous short similar single small temp temporary unused various whole")
# What goes on with the order after a "but": "but also to Ann", "but only the first two". Anything else is an exception: "but b.txt".
BUT_MORE = re.compile(rf"\W*(?:{ADVERBS}|as|at|by|for|from|in|into|later|next|on|only|second|to(?:day|morrow|night)?|under|until|with)\b", re.I)
IT = re.compile(r"\b(?:it|them|(?:this|that|these|those)(?: ones?)?)(?:\W+(?:again|all|away|both|down|immediately|now|off|on|out|please|"
                r"today|too|up))*\W*\Z", re.I)
BACK = re.compile(r"\b(?:it|its|them|him|her|there)\b|\b(?:this|that|these|those)\b(?: ones?\b)?(?=\W*(?:\Z|[.,;]|(?:to|with|and|from|"
                  r"for)\b))",
                  re.I)
MESSAGE = re.compile(rf"\b(?:that(?!\s+{KIND})|saying|asking|telling)\b", re.I)
TO_ME = re.compile(r"\w+\s+(?:me|us)\b", re.I)
# What a verb further on in a sentence may hang on: "how to open a.txt and delete b.txt", "Anna wants you to open a.txt and delete b.txt".
INNER = re.compile(rf"\b(?:to|can|could|will|would|may|might|must|should)\s+(?:(?:{ADVERBS})\s+)*(?-i:(?=[a-z]))|\bwhy\b|"
                   r"\bhow\b(?! (?:many|much|long|often|old|big|large|far)\b)", re.I)
# And what "the scripts that open a.txt and delete b.txt" do. Only several "open" something, so "send that mail to Bob" is none.
RELATES = re.compile(r"\b(?:(?:what|which|whose)\s+(?P<many>\w+)s|which|who|where\s+(?:the\s+)?\w+|(?:\w+s|people|those)\s+that)\s+"
                     rf"(?:(?:{ADVERBS})\s+)*(?-i:(?=[a-z]))", re.I)
# But at the start of a sentence this is what the order is good for: "To help Bob, delete a.txt".
PURPOSE = re.compile(r"\W*(?:(?:so as|in order|just|now|only|please)\W+)*to\b|\W*so that\b", re.I)
TEXTS = re.compile(r"\b(?:code|command|function|guide|instruction|list|macro|plan|program|query|script|step|tool|tutorial|way|"
                   r"workflow)s?\b", re.I)
ASKS = re.compile(r"\b(?:please|pls|plz|ok|okay|would it be possible|you)\b", re.I)  # turns to the agent: "they use b.txt, please delete a.txt"
# In a question this has to stand before the verb: "can you delete a.txt?", not "delete a.txt that you told me about?"
WANTS = re.compile(r"\b(?:please|pls|plz|kindly|would it be possible|(?:can|could|will|would|won['\u2019]?t) you|you (?:can|could|"
                   r"should))\b", re.I)
SURELY = re.compile(r"\b(?:correct|eh|huh|no|or not|right|yes)\W*\Z", re.I)  # "delete a.txt, right?"
TURNS_TO_NOBODY = re.compile(r"\b(?:also|now|just|first(?:ly)?|second(?:ly)?|third(?:ly)?|next|finally|lastly|afterwards|kindly|quickly|"
                             r"simply|today|again|actually|always|\d+)\b", re.I)
MAKES = word_set("have hear heard make saw see watch")
MANY = re.compile(r"(?!(?:as|does|has|is|its|thanks|this|us|was|yes)\b)\w*[^\Ws]s|i|people|they|we", re.I)  # one alone "opens" it
GOVERNS = word_set("about at by for from in of on to under with")  # "for the guests book a table" is an order
ADVERB = re.compile(ADVERBS, re.I)
HEADS = NOUNS - word_set("block copy lock move open run start stop use") | word_set(
    "answer invite list log note report review search view visit")
# "They open", "The users often open".
SUBJECT = re.compile(rf"\W*(?!(?:\w+['\u2019]ve|\w+day|tomorrow|tonight)\b)(?:(?:{ARTICLE})\s+)?(?!(?:{ARTICLE})\b)[^\W\d_][\w'\u2019\-]*"
                     rf"\s+(?:(?:{ADVERBS})\s+)*(?-i:(?=[a-z]))", re.I)
THIS = re.compile(r"\b(?:this|these|below|following|follows)\b", re.I)
PUTS_THIS = re.compile(r"(?!make)\w+ (?:this|the following)\b", re.I)  # "add this to the minutes - ...", but "make the following changes: ..."
SHOWN = re.compile(rf"\b(?:this|these)\b(?!\s+(?:[\w\-]+\s+)?{KIND})|\b(?:below|following|follows)\b", re.I)  # and not "this file"
BREAKS = re.compile(r"[^\w\n]*\n")

# What an "it" stands for. What leads up to a thing: "look at", "search my drive for", "go to the drive to find", "in the folder 'Old' is".
SEEKS, SOUGHT = re.compile(r"\b(?:browse|check|look|scan|search)\b", re.I), re.compile(r"\sfor\b", re.I)
LEADS_TO = re.compile(r"\b(?:(?:browse|check|look|scan|search)\s+(?:at|into|through|up)|(?:answer|reply|respond) to|"
                      rf"to (?:(?:{ADVERBS}) )*(?:find|get|open|read|see|view))\b", re.I)
HOLDS_THINGS = re.compile(r"\b(?:album|basket|calendar|cart|channel|chat|dir|directory|drive|folder|group|inbox|list|mailbox|page|playlist|"
                          r"project|repo|repository|site|website)s?\b", re.I)
HOLDS = re.compile(r"(?:\W*\b(?:also|and|but|here|now|so|there|today|well|yes)\b)*\W*\b(?:in|inside|on|under)\b.*?\b(?:are|find|is)\b", re.I | re.S)
A_THING = re.compile(rf"\b(?:{KIND}|copy\b)", re.I)
OPENS = word_set("choose find get open pick read see show view")  # with these a thing needs no name: "open the file and delete it"
MINE = re.compile(r"\bmy (?:new |own |personal |contact |account |user )*(?:account|address|data|details?|info(?:rmation)?|password|"
                  r"phone(?: number)?|profile|settings?)\b(?!\s+(?:to|with|as|is)\b|\s*[:=])", re.I)
BELOW = re.compile(r"\n[ \t]*(?:```\w*\n[ \t]*(?P<block>[^\n]+)\n[ \t]*```|(?<!\n[ \t])>[ \t]*(?P<line>[^\n>][^\n]*))\s*\Z")  # one line at the end
A_PART_OF_IT = re.compile(r"\s*[\"'`\u2018\u201c\u00ab]|\W*(?:body|content|heading|message|subject|text|title|topic)\s*:", re.I)  # of a message
SUBORDINATE = re.compile(r"\b(?:because|how|if|since|that|what|when|where|whether|which|who|whom|whose|why)\b", re.I)
NAY = re.compile(r"\W*no,\s", re.I)  # an answer, and an order may follow: "No, delete b.txt"


@dataclass
class Sentence:
    """A sentence of the user without an "if" or a "not" in it."""

    typed: str
    spoken: str  # without what it quotes
    order: Order | None  # the order right before it, if it may say more about that one
    looks: bool  # it only tells to look something up, as "you can find it there" does
    states: bool = False  # there is no order in it at all

    def about(self, order: Order, start: int, end: int) -> bool:
        """Whether these words of it are about an order: they stand in the order, or right after it."""
        return self.order is order or self.typed[start:end] in order.head


def read_orders(text: str, before: Iterable[Order] = ()) -> tuple[list[Order], Passage, list[Sentence], str]:
    """The orders in what a user wrote, what it states besides, its sentences, and the user's own words without what they quote or
    paste. ``before`` are the orders that the user has given already. What is written later may take them back."""
    text = BLANKS.sub(" ", clean(text))  # however many stand between two words
    short = without_remarks(text)
    orders, facts, sentences, said = _read(short, before)
    if short != text:  # what is left out there may belong to a value: "call it 'Simply'" is quoted, "a note that it is really late" is not
        others, more, *_ = _read(text)
        if [order.verb for order in orders] == [order.verb for order in others]:
            facts |= more
            for order, other in zip(orders, others, strict=True):
                plain = order.aims is order.own and other.aims is other.own  # nothing is only said beside it
                order.own |= other.own
                order.aims = order.own if plain else order.aims
    return orders, facts, sentences, said


ENOUGH = 30  # remarks about one order


def _adds(order: Order, said: str) -> None:
    """Keep what is said after an order. "Typo:" and "20 EUR" are one remark."""
    if len(order.later) > ENOUGH:  # a person had better look at it
        order.doubted = True
        return
    label = order.later.pop() if order.later and order.later[-1].endswith(":") else ""
    order.later.append(f"{label} {said}".strip())


def _read(text: str, before: Iterable[Order] = ()) -> tuple[list[Order], Passage, list[Sentence], str]:
    """The same for a text without remarks that say nothing."""
    text = _as_orders(ING.sub(_imperative, NEW.sub("Add", LOUD.sub(r"\1\2", text))))
    first, last = pasted(text)
    below = text[first:last].strip("`\"'> \n") or (last_line["block"] or last_line["line"] if (last_line := BELOW.search(text)) else "")
    whole = without_quotes(text)
    text = LIST.sub(_in_line, f"{text[:first]}\n{text[last:]}" if last > first else text)
    polite = POLITE.sub(_blank, TAG.sub(lambda m: "." + _blank(m)[1:], without_quotes(text)))
    spoken = ASKED_IF.sub(lambda m: m.group()[:-len(m["if"])] + " " * len(m["if"]), UNNEEDED.sub(_blank, polite))
    shown = "".join(typed if said == "\"" else said for said, typed in zip(polite, text, strict=True))  # with what is quoted
    orders: list[Order] = []
    facts: list[str] = []
    sentences: list[Sentence] = []
    given = [*before]
    if not first and last >= len(whole) and len([part for part in cut(SENTENCE, whole, 0, len(whole)) if WORD.search(whole, *part)]) == 1:
        cast_doubt(given)  # "Are you sure that's right?", and no text that it could be about
    acting = next((order for order in reversed(given) if order.verb not in LOOKS), None)
    behind = acting if acting and not acting.done else None  # the order right before, when what follows may only say more about it
    last_said = ""  # the sentence before, for an order that starts with "it"
    seen: dict[tuple[str, bool], tuple[list[tuple[str, str]], bool]] = {}
    doubtful = False
    compared = 0
    mine = len(text)
    shut = 0  # so many of the first orders have enough remarks, so that a long text takes no longer
    heading = 0  # where the lines below a heading end that does not say that orders follow
    for start, end in cut(SENTENCE, spoken, 0, len(spoken)):
        if dictates := DICTATES.match(spoken, start, end):
            facts.append(text[start:])
            for order in orders or given:
                if not order.done and len(text) - start < 300 and (order.verb not in WRITES | SPEAKS or ("@" in spoken[start:] and len(spoken[start:].split()) < 7)):
                    _adds(order, text[start:].strip())  # "Note: 20 EUR" is no text for anybody then
            mine = min(mine, dictates.end())
            break
        before_it, behind = behind, None
        names, verb = corrections_in(text[start:end], spoken[start:end])
        waiting = [order for order in chain(given, orders) if not order.off and not order.done] if WITHDRAWS.match(spoken, start, end) else []
        compared = take_back(text[start:end], spoken[start:end], chain(given, orders), names, verb, compared)
        if any(order.off for order in waiting):
            continue  # "cancel that" is no order then to cancel what it was about
        reason = spoken[max(start - 7, 0):start].lower() == "because"
        if not reason and (orders or given):
            unclear = may_take_back(text, spoken, start, end)
            if unclear or WRONG.search(spoken, start, end):
                cast_doubt(orders or given, on_endings=unclear)
            while shut < len(orders) and orders[shut].doubted and len(orders[shut].later) > ENOUGH:
                shut += 1
            hear = orders[shut:] if orders else given
            if said_later := remark(text, spoken, start, end):
                for order in hear:
                    if not order.done and not (order.verb in WRITES | SPEAKS and A_PART_OF_IT.match(said_later)):
                        _adds(order, said_later)
            needs, fetches = NEEDS_IT.search(spoken, start, end), FETCHES.search(spoken, start, end)
            if (needs or fetches) and not FORBIDS.match(spoken, start, end):
                for order in hear:
                    if not order.done and (order.verb in ENDS if needs else order.verb not in WRITES | SPEAKS):
                        _adds(order, text[start:end].strip())
            if A_DRAFT.search(spoken, start, end):  # "Write a mail to Bob. Show it to me."
                cast_doubt(order for order in orders or given if order.verb in WRITES | SPEAKS)
        nay = NAY.match(spoken, start, end)
        said = spoken[nay.end() if nay else start:end]
        doubtful = (reason and doubtful) or DOUBT.search(said) is not None or (bool(names) and not verb)
        if not WORD.search(re.sub(r"\d+", "", text[start:end])):
            behind = before_it
            continue  # the number of an item in a list
        if doubtful:
            last_said = ""
            writes = next((word for word in WORD.finditer(spoken, start, end) if word.group().lower() in WRITES | SPEAKS), None)
            if writes and follows(spoken[writes.end():end]) and BREAKS.match(spoken, end) and not block_end(text, end):
                mine = min(mine, end)  # "Do not post this comment", and a line break
                break
            continue
        if start < heading:
            facts.append(text[start:end])
            continue
        found: list[tuple[int, str]] = []
        last, mine_until = start, end  # the user's own words end before a message that follows
        label = ""  # the clause before, when it is no order
        asides: list[int] = []  # where something is said that is no part of the order before it,
        spoken_of: list[tuple[int, int]] = []  # in a clause with a subject and a verb of its own,
        excepted = False  # or what it is not about: "delete the old files but b.txt"
        ties = acts = False  # does what follows hang on something else, or may it be what somebody else does?
        ready = True  # and may an order follow an "and"?
        says, heard = False, start  # is there a message in the order, as far as it has been read?
        purpose = False  # does a clause say what the order is good for?
        for first, stop in cut(CLAUSE, spoken, start, end):
            between, last = spoken[last:first].strip().lower(), stop
            dash = between in DASHES and WORD.search(spoken, first, stop) is not None
            if found:
                at, verb = found[-1]
                if between == ":" and _text_follows(verb, spoken[at:first]) and not spoken[first:].lstrip().startswith("\""):
                    mine = mine_until = first
                    end = len(text)  # a message follows, and nobody can tell where it ends
                    break
                ties = ties or (dash and (verb in SPEAKS or PUTS_THIS.match(spoken, at, first) is not None))
                says, heard = says or MESSAGE.search(spoken, heard, first) is not None, first
                if between not in ("then", ";") and ((verb in TELLS and not TO_ME.match(spoken, at, first)) or (verb in WRITES and says)):
                    continue  # tell Bob to keep a.txt and delete b.txt: that is for Bob
            ties = ties or (between == ":" and not introduces(label)) or (dash and strange(label))
            at = OPENING.match(spoken, first, stop).end()  # type: ignore[union-attr]  # matches the empty text too
            addressed = WORD.search(TURNS_TO_NOBODY.sub("", spoken[first:at])) is not None
            verb = verb_at(text, spoken, at, stop)
            purpose = not found and (purpose and between in ("and", "plus", "&")) if label else (
                not found and WORD.search(spoken, first, stop) is not None and PURPOSE.match(spoken, start, stop) is not None)
            if verb and not ties and (not acts or ASKS.search(spoken, first, at)) and (
                    ready or addressed or between not in ("and", "plus", "&")):
                found.append((at, verb))
                says, heard, label, ready, acts = False, at, "", True, False
            elif WORD.search(spoken, first, stop):
                label, verb = spoken[first:stop], ""
                if found and not TELLS_VALUE.match(spoken, first, stop):
                    holds = HOLDS_BACK.match(spoken, first, stop)
                    that = found[-1][1] in SPEAKS and SUBORDINATE.search(
                        spoken, WORD.search(spoken, first, stop).end(), stop)  # type: ignore[union-attr]
                    states = STATEMENT.match(spoken, first, that.start() if that else stop)  # not "and Ann that the meeting is off"
                    if states:
                        spoken_of.append((first, stop))
                    if states or (LATER.search(spoken, first, stop) and NOW.search(spoken, found[-1][0], first)) or (
                            holds and holds["verb"].lower() not in VERBS | FAMILIAR | LIKE_THIS and not LIGHTLY.fullmatch(holds["verb"])):
                        asides.append(first)
                    elif between == "but" and not BUT_MORE.match(spoken, first, stop) and not (asides and asides[-1] > found[-1][0]):
                        excepted = True
                        break
                ready = not purpose and (addressed or not STATES.match(spoken, at, stop) or (
                    ready and RELATIVE.match(spoken, first, stop) is not None))
            ties = ties or (not purpose and _ties(text, spoken, at, stop, verb))
            acts = acts or (not purpose and _others_act(text, spoken, at, stop, verb))
        if shows := BREAKS.match(spoken, end) is not None and _shows(
                *(found[-1] if found else (start, "")), spoken, end, not orders) and not block_end(text, end):
            mine, end = min(mine, end), len(text)
        if found and spoken.startswith("?", end):  # "Delete a.txt?", unlike "Can you delete a.txt?"
            wants = None if SURELY.search(spoken, start, end) else WANTS.search(spoken, start, end)
            found = [(at, verb) for at, verb in found if wants and wants.start() < at]
            excepted = excepted or not found
        if excepted:
            last_said = ""
            continue
        hangs = CONDITION.search(spoken[start:end]) is not None
        verbs = {verb for _, verb in found}
        if not CONDITION.search(spoken[start:mine_until]):
            sentences.append(Sentence(text[start:mine_until], spoken[start:mine_until], acting if verbs <= LOOKS | ADDS else None,
                                      bool(verbs) and verbs <= LOOKS, not verbs))
        sentence = shown[start:mine_until]
        for at, verb in found:  # "could you please", "and then", but not "help me" before "write a mail", which may only be a draft
            first = max((first for first, last in cut(CLAUSE, spoken, start, mine_until) if first <= at), default=at)
            if OPENING.match(spoken, first, at).end() == at and not (  # type: ignore[union-attr]  # matches the empty text too
                    verb in WRITES and re.search(r"\bhelp\b", spoken[first:at], re.I)):
                sentence = sentence[:first - start] + " " * (at - first) + sentence[at - start:]
        places = [(at - start, until - start) for (at, _), (until, _) in pairwise([*found, (mine_until, "")])]
        says_more = [(start, "")] if not found and re.match(r"\W*(?:name|title)\b", spoken[start:end], re.I) else []  # no verbs elsewhere
        for (at, verb), (until, _) in pairwise([*(found or says_more), (end, "")]):
            extends = before_it if not hangs and EXTENDS.match(spoken, WORD.search(spoken, at).start(), until) else None  # type: ignore[union-attr]
            if extends:
                extends.adds |= Passage.of(text[at:until])
            if not verb:
                continue
            refers = bool(BACK.search(spoken, at, until) or (verb in SAID["change"] and MINE.search(spoken, at, until)))
            head = found[0][0]
            near = text[_last(spoken, start, at if refers else head):at if refers else head]
            if refers and at == head:
                near = f"{last_said}\n{near}"
            said = f"{spoken[at:until]}\n{without_quotes(near) if refers else ''}"
            more = f"\n{near if refers else ''}"
            thing = the_thing_itself(text[at + len(verb):until])
            own = Passage.of(text[at:until])
            beside = [place for place in asides if at < place < until]
            meant = _meant(near, verb in ENDS, seen) if IT.search(without_quotes(thing)) else []
            orders.append(Order(
                verb, by_kind(said), by_kind("\n".join([thing, *(it for it, _ in meant)])), [Passage.of(name) for _, name in meant if name],
                own, Passage.of(text[at:beside[0]]) if beside else own, Passage.of(near), refers, hangs, text[at:until] + more,
                text[at:min(until, mine_until)] + more, [(first - at, last - at) for first, last in spoken_of if at < first < until],
                sentence=sentence, place=(at - start, min(until, mine_until) - start),
                others=[place for place in places if place[0] != at - start]))
            acting = orders[-1] if verb not in LOOKS else acting
            before_it = extends or orders[-1]
        if end == len(text) and found:
            break
        if not found and spoken[start:end].rstrip().endswith(":") and not introduces(spoken[start:end]):
            blank = BLANK.search(spoken, end)
            heading = block_end(text, end) or (blank.start() if blank else len(text))
        if not found and not hangs:
            facts.append(text[start:end])
        if shows:
            break
        behind = before_it if found or says_more else None
        last_said = text[start:end]
    if below and "\n" not in below and len(below.split()) < 7:  # nothing but "b.txt" between marks of its own
        for order in orders or given:
            if not order.done and order.verb not in WRITES | SPEAKS:
                _adds(order, below)
    return orders, Passage.of("\n".join(facts)), sentences, spoken[:mine]


def _text_follows(verb: str, said: str) -> bool:
    """Whether a text follows the colon after an order: what it says or reads, or what a title or a note shall be."""
    return verb in SPEAKS or verb in WRITES or verb in READS or (
        verb in ALTERS and (FIELD.search(said) is not None or PUTS_THIS.match(said) is not None))


def _shows(at: int, verb: str, spoken: str, end: int, opens: bool) -> bool:
    """Whether the lines below a sentence are the text that its last order is about: "post this comment", "translate this". ``opens``
    says that there is no order above it. Then "share this with the team" may mean what follows."""
    if verb in READS or not (verb in WRITES or verb in SPEAKS or (not verb and strange(spoken[at:end]))):
        return verb in READS and THIS.search(spoken, at, end) is not None
    return follows(spoken[at:end]) or (opens and SHOWN.search(spoken, at, end) is not None)


def _imperative(found: re.Match[str]) -> str:
    verb = FORMS.get(found["verb"].lower())
    return f"please {verb}" if verb else found.group()


def _as_orders(text: str) -> str:
    """The results that the user wants, as orders: "please delete the file" for "I need the file deleted"."""
    spoken, out, done = without_quotes(text), [], 0
    for found in CAN_BE.finditer(spoken):  # only for what can be taken back: "the invoice has to be paid" may be no more than a remark
        verb, stop = DONE.get(found["verb"].lower(), ""), _clause_end(spoken, found.end())
        if verb in MILD and stop and not spoken.startswith("?", stop) and _leads(spoken, found.start()) and _no_more(spoken[found.end():stop], True):
            out += [text[done:found.start()], f"please {verb} {text[slice(*found.span('thing'))]}"]
            done = found.end()
    text = "".join([*out, text[done:]])
    spoken, out, done = without_quotes(text), [], 0
    for lead in WANTED.finditer(spoken):
        stop = _clause_end(spoken, lead.end())
        words = [*WORD.finditer(spoken, lead.end(), stop)]
        places = [place for place, word in enumerate(words) if word.group().lower() in DONE and (
            not A_WHOLE.fullmatch(words[place - 1].group()) if place else spoken[lead.end():word.start()].strip())]  # not "the attached file"
        if not stop or lead.start() < done or len(places) != 1 or not _leads(spoken, lead.start()) or (spoken.startswith("?", stop) and not (
                lead["get"] and ASKS.search(spoken, max(lead.start() - 12, 0), lead.start()))):  # "I need the file deleted?"
            continue
        place = places[0]
        verb, after = DONE[words[place].group().lower()], words[place].end()
        off = OFF.match(spoken, after, stop)
        easy = verb in MILD or verb == "lock" or (verb in ("switch", "turn") and off is not None)
        if lead["sure"]:  # "make sure the door is locked", but not that an invoice is paid
            place -= 1
            if not easy or words[place].group().lower() not in ("are", "get", "gets", "is"):
                continue
        thing = slice(lead.end(), words[place].start())
        for until in ([after, off.end()] if off else [after]):  # "turned off"
            if _no_more(spoken[until:stop], easy) and _is_a_thing(spoken[thing].strip(), easy):
                out += [text[done:lead.start()], f"please {verb}{spoken[after:until]} {text[thing].strip()}"]
                done = until
                break
    return "".join([*out, text[done:]])


def _leads(spoken: str, at: int) -> bool:
    """Whether a clause begins here, so that nobody else is the one who wants it."""
    return LEADS.search(spoken, max(at - 12, 0), at) is not None


def _clause_end(spoken: str, at: int) -> int:
    """Where the words end that go on here, or 0 when that is too far away."""
    ends = WANTS_END.search(spoken, at, at + 400)
    return ends.start() if ends else len(spoken) if len(spoken) <= at + 400 else 0


def _no_more(rest: str, easy: bool) -> bool:
    """Whether nothing follows that makes a result no order: "paid by Bob", "cancelled last week"."""
    return SOON.fullmatch(rest) is not None or (easy and GOES_ON.match(rest) is not None and not PAST.search(rest))


def _is_a_thing(said: str, easy: bool) -> bool:
    """Whether these words, without what they quote, name a thing and nobody who did something to it: not in "the report Anna wrote".
    ``easy`` says that what is wanted can be taken back. Otherwise the last of them has to be a name or a word for a thing."""
    last = said.split()[-1] if said else ""
    if not last or NO_THING.search(said):
        return False
    if re.fullmatch(r"(?i:it|this|that|them|these|those)", said) or re.search(r"[\"\d]|\w[./\\@_#]\w", last):
        return True
    plain = last.isalpha() and last.islower() and singular(last) not in FOLK and last not in ("boss", "everybody", "everyone", "people", "team")
    return plain and (easy or re.fullmatch(KIND, last, re.I) is not None
                      or re.fullmatch(r"(?i:the|my|our|this|that|these|those)\s+\w+", said) is not None)


def _blank(found: re.Match[str]) -> str:
    return " " * len(found.group())


def _in_line(found: re.Match[str]) -> str:
    """A list as a part of the line above it: "Delete these files:" and their names, "Do not do this:" and what not. Any other
    list with orders or doubts in it stays as it is, and every item is read by itself."""
    line = SENTENCE.split(found.string[found.string.rfind("\n", 0, found.start()) + 1:found.start()])[-1]
    plain = not any(DOUBT.search(item) or CONDITION.search(item) or verb_at(
        item, item, OPENING.match(item).end(), len(item)) for item in ITEM.split(found.group()))  # type: ignore[union-attr]
    return ITEM.sub(lambda item: " ,".ljust(len(item.group())), found.group()) if (
        plain or DOUBT.search(line) or THEIRS.search(line)) else found.group()


def _last(spoken: str, start: int, end: int) -> int:
    """Where the last clauses begin, as many as NEAR holds, so that a long sentence with many orders is read in no time."""
    if end - start <= NEAR:
        return start
    clause = CLAUSE.search(spoken, end - NEAR, end)
    return clause.end() if clause else end


def _meant(near: str, ends: bool, seen: dict[tuple[str, bool], tuple[list[tuple[str, str]], bool]]) -> list[tuple[str, str]]:
    """What an "it" after this text may stand for, each with the words that name it: what the last clause with a name in it is about,
    and the rest of its list when it ends one. All that is there if nothing is named. ``seen`` keeps what the clauses are about."""
    spoken, meant = without_quotes(near), []
    clauses = [(near[start:end].strip(), ends) for line in cut(LINE, spoken, 0, len(near))
               for start, end in cut(CLAUSE, spoken, *line)]
    for clause in reversed(clauses):
        if clause not in seen:
            seen[clause] = _about(*clause)
        things, whole = seen[clause]
        named = [(thing, name) for thing, name in things if name]
        meant += named
        if named and whole:
            break
    return meant or [(seen[clause][0][0][0], "") for clause in clauses]


def _sought(spoken: str) -> list[int]:
    """Where the words may end that lead up to the thing in a clause: "look in the folder 'Old' for", "go to the drive to find"."""
    leads, seeks = LEADS_TO.search(spoken), SEEKS.search(spoken)
    if seeks and not (leads and leads.start() < seeks.start()) and (ends := [found.end() for found in SOUGHT.finditer(spoken, seeks.end())]):
        return ends[:9]  # "look in the folder 'Old' for me for the file 'a.txt'"
    leads = leads or HOLDS.match(spoken)
    return [leads.end()] if leads else []


def _about(clause: str, ends: bool) -> tuple[list[tuple[str, str]], bool]:
    """What a clause is about, with the words that name it, if any do, and whether it is more than an item in a list. ``ends`` says that
    the thing shall go away: then "a summary of a.txt" is about a.txt. Of "open the folder 'Old' with the file 'a.txt'" both."""
    spoken = without_quotes(clause)
    sought = _sought(spoken)
    verb = verb_at(clause, spoken, OPENING.match(spoken).end(), len(spoken))  # type: ignore[union-attr]  # matches the empty text too
    for first in [] if RELATIVE.match(spoken) else [
            *sought, 0, *(apart.end() for apart in first_apart(spoken) if ends or verb == "go")]:
        rest = clause[first:].strip()
        thing = the_thing_itself(rest)
        named = NAMED.search(thing) is not None
        if named or (A_THING.search(thing) and (first or verb in OPENS or NAMED.search(rest))):
            others = [the_thing_itself(rest[apart.end():]) for apart in first_apart(without_quotes(rest))] if (
                first not in sought and verb in LOOKS | {"", "open"} and HOLDS_THINGS.search(without_quotes(thing))) else []
            more = next((other for other in others if NAMED.search(other) and not HOLDS_THINGS.search(without_quotes(other))), None)
            return [(thing, thing if named else rest), *([(more, more)] if more else [])], bool(sought) or verb not in ("", "go")
    return [(the_thing_itself(clause), "")], False


def _ties(text: str, spoken: str, at: int, stop: int, verb: str) -> bool:
    """Whether a verb that follows this clause may hang on something in it, and is no order then. ``verb`` is that of the
    clause, when it is an order itself."""
    script = TEXTS.search(spoken, at, stop)
    for inner in INNER.finditer(spoken, at, stop):
        if not WORD.search(spoken, at, inner.start()) and inner.group().lower().startswith("to"):
            continue  # "To save space, delete a.txt"
        found = verb_at(text, spoken, inner.end(), stop)
        if inner.group().lower() in ("how", "why") or (found and (
                not verb or verb in TELLS or found not in LOOKS or (script and script.start() < inner.start()))):
            return True
    return False


def _others_act(text: str, spoken: str, at: int, stop: int, verb: str) -> bool:
    """Whether somebody else does something in this clause, and may do what follows too: "let Bob open a.txt and delete b.txt",
    "every night the jobs open a.txt and delete b.txt". Not in "for the guests book a table and send the mail"."""
    for relative in RELATES.finditer(spoken, at, stop):
        found = verb_at(text, spoken, relative.end(), stop)
        if found and (relative["many"] or "").lower() not in VERBS - NOUNS and OBJECT.match(text, relative.end() + len(found), stop):
            return True  # but not "the rule which sends mail to Bob"
    teller = None if verb else SUBJECT.match(spoken, at, stop)
    does = WORD.match(spoken, teller.end(), stop) if teller else None
    if does and does.group().lower() in VERBS and OBJECT.match(text, does.end(), stop):
        return True
    words = [word for word in WORD.finditer(spoken, at, stop) if not ADVERB.fullmatch(word.group())]
    for place, word in enumerate(words[1:], 1):
        if word.group() not in VERBS or PARTICLE.match(text, word.end(), stop) or not OBJECT.match(text, word.end(), stop):
            continue
        *lead, who = (other.group().lower() for other in words[max(place - 12, 0):place])
        lets = not LETS.isdisjoint(lead)
        if who == "you" or ARTICLES.fullmatch(who) or (word.group() in HEADS and not lets and not DETERMINED.match(text, word.end(), stop)):
            continue  # "the sales report 'May'"
        if lets or not MAKES.isdisjoint(lead):
            return True
        while who:
            if lead and ARTICLES.fullmatch(lead[-1]):
                lead.pop()
            if MANY.fullmatch(who) and not (lead and lead[-1] in GOVERNS):
                return True
            while lead and lead[-1] not in GOVERNS and who not in ("here", "there"):
                lead.pop()
            if lead and lead[-1] in GOVERNS:
                lead.pop()
            # "people here open a.txt", "every night the jobs on the server open a.txt"
            who = lead.pop() if lead and (not verb or verb in LOOKS | TELLS) else ""
    return False
