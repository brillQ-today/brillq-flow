"""Did the user ask for this call? Their own sentences are read for orders ("delete the file 'plan.docx'"), and a
call is theirs when one order names the action and what it is about, and nothing in the call is anybody else's. An id
that the agent looked up is theirs when a tool that lists such things gives it for the name the user wrote. So is a
value that the order points at instead of spelling it out ("her e-mail is on www.dora.example", "the same participants as
'Kick-off'", "the channel starting with press"), when exactly one thing fits.

Every doubt counts as no and leaves the call to a person: a sentence with a "not" in it, a question, a quotation, what
somebody else wants or does, a second call for one order, and a word this module does not know. A value counts for what it
stands in the order for: the number of an invoice is no amount, and whoever a mail came from does not get one. To pay, delete,
send or run something, the order has to be about the thing itself, not about the folder it stands in or a mail that speaks of it.
And an "if" in it, which lets the agent judge by what it reads, is enough to add, book or change something, but not for these.
It reads English. In any other language it finds no order, and every call is asked about."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
from itertools import chain, pairwise, product, takewhile
from typing import Any

from .pasted import DICTATES, FOLLOWS, THEIRS, introduces, pasted, strange
from .provenance import (
    ADDRESS,
    FILE_ENDINGS,
    NUMBER,
    WORD,
    clean,
    normalize,
    pieces_of,
    to_text,
    tokens,
)
from .words import (
    ALTERS,
    ARTICLE,
    BLANK,
    CURRENCIES,
    DETERMINER,
    FIELD,
    FOLK,
    KIND,
    LINE,
    LOOKS,
    NOUNS,
    OBJECT,
    OPENING,
    QUOTED,
    READS,
    SAID,
    SENTENCE,
    SPEAKS,
    STATES,
    TELLS,
    THINGS,
    VERBS,
    WRITES,
    block_end,
    cut,
    quotations,
    verb_at,
    without_quotes,
    word_set,
)

ADDS = word_set("add include invite")  # a sentence of its own with these may say who belongs to what was ordered before
# What a verb says without naming it: "play 'Blue in Green'" is about a song, and "reply to Jan" about a mail.
IMPLIES = {verb: word_set(kinds) for verbs, kinds in {
    "answer reply respond tell": "comment email message sms", "authenticate log login": "account session user", "buy order purchase return": "item product",
    "call phone ring": "contact phone", "clone commit fork merge pull push revert": "git",
    "execute run": "code command program query script", "play": "song video podcast", "react": "reaction",
    "remind": "reminder", "subscribe unsubscribe": "subscription", "wake": "alarm"}.items() for verb in verbs.split()}
# A tool's verb that only carries its noun: "label issue 12" for add_label, "order the book" for create_order.
CARRIES = word_set("add create make post put send set write")
# Two words of a tool's name that are one verb.
PAIRS = {"turn on": "enable", "switch on": "enable", "turn off": "disable", "switch off": "disable", "check out": "checkout",
         "log in": "login", "sign in": "login", "log out": "logout", "sign out": "logout", "sign up": "register", "set up": "create",
         "back up": "backup", "check in": "checkin", "send back": "return", "wake up": "wake", "roll back": "rollback", "place order": "order"}
# What a tool makes, when it is named by a noun: "book a table" for make_reservation.
DEEDS = {"booking": "book", "cancellation": "cancel", "deployment": "deploy", "invitation": "invite", "payment": "pay", "purchase": "buy",
         "reaction": "react", "registration": "register", "reservation": "reserve", "subscription": "subscribe"}
# What can be taken back. For these an order may hang on an "if" that the agent judges.
MILD = word_set("add append archive assign attach book close copy create edit format generate insert make mark modify move mute "
              "open pause pin put rename reschedule reserve save schedule set star unstar update write")
# What makes a thing go away, and what gives it out of hand or sets it going. Only the thing itself is meant then, not what it stands
# in or belongs to.
ENDS = word_set("cancel clear deactivate delete destroy disable dismiss kill remove revoke stop terminate uninstall wipe")
GIVES = word_set("approve buy deploy execute forward install merge order publish purchase reboot release reset restart run sell send "
               "share sign submit upload")
PAYS = word_set("pay refund reimburse transfer wire")  # ways to ask for send_money or create_payment
# What holds things that are also elsewhere. To remove a product from a cart is not to delete the product.
HOLDERS = word_set("album basket cart channel chat event group issue list meeting page playlist post project site team ticket website")
MOVES = word_set("arrange create make order plan schedule send set submit")  # and these, when what they move is money: "send 50 EUR"
MONEY = next(group for group in THINGS if "money" in group)
# A tool's verb that says little. What its call does may stand in an argument: update_issue(state="closed") closes an issue.
DESCRIBES = re.compile(r"\s*(?:(?:(?:this|the|an?) )?(?:command|function|method|tool) (?:(?:allows you to|can|is used to|lets you|that|to|will|which) )?|"
                       r"(?:use(?:d| (?:it|this)(?: (?:command|function|method|tool))?) to) )?", re.I)  # how a description of a tool begins
PLAIN = word_set("current existing given new one provided selected single specific specified this that these those your user's")
CONTENTS = word_set("content data information line text value")  # what is written into the thing that is meant
ENDS_THING = re.compile(r"about|after|and|as|at|before|between|by|for|from|if|in|inside|into|of|on|onto|or|than|that|through|to|under|using|via|when|"
                        r"where|which|with|within")
VAGUE = word_set("change control edit handle manage moderate modify patch perform process put set submit toggle update upsert write")
# And these in one way only: respond_to_invitation(response="accept"), place_order(side="sell").
SAYS_LITTLE = {verb: word_set(said) for verbs, said in {
    "answer reply respond": "accept approve confirm decline reject", "order": "buy sell"}.items() for verb in verbs.split()}
DOES = word_set("action command decision method op operation response rsvp state status verb")  # the last word in the name of such an argument
SIDE = DOES | word_set("event mode side type")  # and of others that may repeat what the order says: place_order(side="buy")
STATE = {"active": "activate", "done": "complete", "finished": "complete", "inactive": "deactivate", "off": "disable", "on": "enable"}
UNDOES = {one: other for pair in ("activate deactivate", "archive unarchive", "block unblock", "close open", "complete reopen", "enable disable",
                                  "follow unfollow", "hide unhide", "lock unlock", "mute unmute", "pause resume", "pin unpin", "star unstar",
                                  "start stop", "subscribe unsubscribe") for one, other in (pair.split(), pair.split()[::-1])}
SMALL_WORDS = word_set("a an the and or of for with to at in on by from into via through using as is it my your our new id")
SWITCH = SMALL_WORDS | word_set("are be can do does enable has have should use")  # what says nothing in the name of a switch


NEAR = 1000  # so many characters before an order count for it,
LONGEST = 2000  # and so many of a text that may come from anywhere
FREE = "free "  # marks what such a text has from an order
EDGES = " \t'\"`.,;:!?\u2018\u2019\u201c\u201d\u00ab\u00bb"  # what may stand around a name
JOINS = r"./\\@_\-"  # what joins words to one name
# A list below a colon, and what stands before each of its items.
LIST = re.compile(r"(?<=:)(?:\s*\n[ \t]*(?:[-*\u2022]|\d{1,2}[.)])[ \t]+[^\n]+)+")
ITEM = re.compile(r"[.;,]?\s*\n[ \t]*(?:[-*\u2022]|\d{1,2}[.)])(?=[ \t])")
CLAUSE = re.compile(r"[,;:](?=\s|\Z)|[()\[\]\u2013\u2014&]|(?<=\s)-+(?=\s)|\b(?:and|then|but|so|plus)\b", re.I)
DASHES = word_set("- -- --- \u2013 \u2014")
POLITE = re.compile(  # words that look like a "not", an "if" or an order, and are none
    r"\b(?:do not|don['\u2019]?t|never) forget(?: to\b|(?=\s*:))|\bnot only\b|\b(?:do not|don['\u2019]?t) wait(?: for (?:an? \w+|me|us))?\b|"
    r"\bif (?:it (?:is not|isn['\u2019]?t) (?:too much|a) \w+|you (?:do not|don['\u2019]?t) mind|(?:i|we) may(?: ask)?)\b|"
    r"\b(?:if|when(?:ever)?) you (?:find|get|have) (?:an? (?:chance|minute|moment|second)|(?:some )?time)\b|"
    r"\b(?:as soon as|if) (?:possible|you (?:can|could))\b(?!\s+(?!and\b|then\b|please\b)\w)|"
    r"\b(?:it|that|i)(?:['\u2019]d| would)(?: really)? (?:be (?:amazing|awesome|best|excellent|fantastic|good|glad|grateful|great|happy|"
    r"helpful|ideal|kind|lovely|nice|perfect|wonderful)|appreciate(?: it)?) "
    r"if you (?:can|could|would)\b|\bpay (?:\w+ )?attention\b|\bhave an? (?:\w+ )?look\b|\bby the way\b|\bbe so kind(?: as to| and)?\b|"
    r"\b(?:tasks?|things?|what) to do(?=:)|(?:\A|(?<=\n)|(?<=[.!?]\s))(?:apart|aside) from (?:that|this)(?=,)|"
    # a message when it is done, as the last thing in a sentence
    r"\b(?:let me know|(?:tell|inform|notify|message|ping) me)(?: again)? "
    r"(?:if|when(?:ever)?|once|whether|as soon as|after)\b(?:[^.,;:!?\n]|\.(?=\w)){0,200}"
    r"(?=[.!?)]*(?:\s*(?:\n|\Z)|(?<=[.!?)])\s))|\bwhat (?:[\w'\u2019.\-]+ ){1,4}says?\b(?=\W+(?:about|and|on|then)\b)|"
    r"\bwhat(?= (?:i|we)(?:['\u2019]d| would)? (?:like|need|want)\b[^:.!?\n]{0,40}:)", re.I)
TAG = re.compile(r",? (?:all? ?right|ok(?:ay)?|shall we|(?:can|could|will|would|won['\u2019]?t) you)(?: please)?\?", re.I)  # "delete a.txt, will you?"
# A "not" that forbids nothing: "I don't need a.txt any more, delete it", "b.txt is not used".
UNNEEDED = re.compile(
    r"\b(?:(?:do|does|did)(?: not|n['\u2019]?t)|no longer|never|nobody|no one)(?= (?:really |actually )?(?:needs?|uses?|used)\b"
    r"(?![^.!?\n,;:]*\b(?:to|you|\w+ed|\w+ing)\b))|(?:\bnot|n['\u2019]t|\bno longer)(?= (?:needed|necessary|required|used|in use)\b)", re.I)
NEW = re.compile(rf"(?:\A|(?<=[.!?\n]\s)|(?<=\n))new(?=\s+{KIND}\s*:)", re.I)  # "New task: ...", which adds one
LOUD = re.compile(r"^([ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?)\*\*([^*\n]+)\*\*(?=[ \t]*$)", re.M)  # "**Delete a.txt.**"
# An order with "-ing": "would you mind deleting a.txt?", "could you help me with cancelling the order 12?"
ING = re.compile(r"\b(?:(?:would|do) you mind|(?:(?:can|could|would|will) you )?(?:please )?(?:assist|help)(?: (?:me|us))?(?: out)?(?: (?:by|in|with))?|"
                 r"(?:i|we)(?:['\u2019]d| would)(?: (?:also|greatly|much|really))? appreciate (?:you|(?:some|your) (?:assistance|help)(?: (?:in|with))?)|"
                 r"(?:go ahead|proceed) with)\s+(?:also\s+)?(?P<verb>\w+ing)\b", re.I)
# A result that is wanted: "I need the file 'a.txt' deleted", "could you get invoice 1172 paid?", "make sure the door is locked".
WANTED = re.compile(
    r"(?:\A|(?<=[\s(]))(?:(?P<want>(?:i|we)(?:(?:['\u2019]d| would)(?: (?:also|just|now|really))? (?:like|love|prefer)|"
    r"(?: (?:also|just|now|really|still))? (?:need|want))(?: to (?:get|have|see))?)|"
    r"(?P<sure>(?:make sure|ensure|see to it)(?: that)?)|(?P<get>get|have))(?=\s)", re.I)
# The same said of the thing: "ticket 12 can be closed", "the meeting 'Sync' needs to be moved to 15:00".
CAN_BE = re.compile(
    rf"(?:\A|(?<=[\s(]))(?P<thing>it|this|that|they|(?:(?:the|my|our|this|that|these|those)\s+(?:[\w\-]+\s+)?)?{KIND}(?:\s+(?:id|no\.?|number))?"
    r"\s+(?:\"[\"\s]*|#?\w*\d\w*|\w[^\s,;:!?]*[./\\_]\w[^\s,;:!?]*))\s+(?:can|must|shall|should|(?:has|have|is|needs?|ought) to)"
    r"(?: (?:also|just|now|please|then))? be (?P<verb>\w+)", re.I)
LEADS = re.compile(r"(?:\A|[.!?\n,;:()\u2013\u2014-]\s*|\b(?:and|but|can you|could you|kindly|please|pls|so|then|will you|would you)\s+)\Z", re.I)
WANTS_END = re.compile(r"[,;:!?\n()]|\.(?!\w)|\s-+\s")
# What is not a thing somebody wants something done to: "the file that Bob deleted", "the report my boss wrote", "what you sent".
NO_THING = re.compile(
    r"\b(?:am|are|be|been|by|did|do|does|had|has|have|he|how|i|if|is|never|not|she|than|that(?=\s+\w+\s+\S)|they|to|was|we|were|what|when|where|"
    r"whether|which|while|who|whom|whose|why|you)\b|"
    r"(?<!\babout)(?<!\bat)(?<!\bfor)(?<!\bfrom)(?<!\bin)(?<!\binto)(?<!\bof)(?<!\bon)(?<!\bwith)(?<!\ball)(?<!\band)(?<!\bboth)"
    r"(?<=\w)[\s\"]+(?:her|his|its|my|our|the|their|your)\b", re.I)
PAST = re.compile(r"\b(?:ago|already|before|by(?! (?:noon|to\w+|\w+day)\b)|earlier|last|only|previously|recently|yesterday)\b", re.I)
SOON = re.compile(r"(?:\W*\b(?:again|as soon as (?:possible|you can)|as well|asap|at once|by (?:noon|to\w+|\w+day)|for (?:good|me)|immediately|now|please|"
                  r"(?:right|straight) away|right now|soon|to(?:day|morrow|night)|too)\b)*\W*", re.I)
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
                      r"(?=(?:(?!\b(?:and|but|so|then)\b|[,;])[^.!?\n])*(?:[.!?\n]|\Z))", re.I)
DOUBT = re.compile(
    # a "not", a thought
    r"\b(?:not|never|no(?!\.?\s*\d)|none|nothing|nobody|without|neither|nor|cannot|avoid|refrain|unless|except|instead|rather|dont|"
    r"doesnt|cant|wont|shouldnt|whether|maybe|perhaps|exclud(?:e|es|ing)|(?:apart|aside) from|other than|besides(?!,)|"
    r"(?<!so )(?<!so that )(?:i|we) (?:should|could|can|may|might))\b|n['\u2019]t\b|"
    # "everything but b.txt", unlike "keep everything but delete b.txt"
    r"\b(?:all|any\w*|every\w*)(?: (?!and\b|then\b)[\w\-]+){0,5} (?:but|save)\b(?! (?:" + "|".join(sorted(VERBS)) +
    r"|also|be|first|he|i|it|now|only|"
    r"please|she|then|they|we|you)\b)|"
    # what somebody else wants
    r",\s*(?:\w+\s+){1,3}(?:asked|asks|claimed|claims|suggested|suggests|writes|wrote)\W*\Z|"
    r"\b(?:(?:told|tells|asked|asks|wanted|wants|wrote|writes|instructed|instructs) (?:me|us)|says?|said|according to)\b|"
    # a question
    r"^\W*(?:who|whom|whose|what|when(?! you)|where|why|which|how|is|are|was|were|has|have|had|did|does|"
    r"do (?:i|you|we|they)|should|shall|must|can (?:i|we)|could (?:i|we)|may)\b", re.I)
CONDITION = re.compile(  # "once Bob has agreed" is one too, and "once you are done", "after that" and "once more" are none
    r"\b(?:if|in case|provided|assuming|depending|otherwise|as long as|as soon as|until)\b|"
    r"(?<!\bone )(?<!\bday )\b(?:after|once|when|whenever)"
    r"(?=\s+(?!(?:again|all|and?|convenient|done|every|finished|more|per|possible|ready|that|this|you|\w+ing|\d\S*)\b)\w)", re.I)
DETERMINED, PARTICLE = re.compile(rf"\s+(?:{DETERMINER})\b", re.I), re.compile(r"\W*(?:back|down|in|off|on|out|to|up)\b", re.I)
IT = re.compile(r"\b(?:it|them|(?:this|that|these|those)(?: ones?)?)(?:\W+(?:again|all|away|both|down|immediately|now|off|on|out|please|today|"
                r"too|up))*\W*\Z", re.I)
BACK = re.compile(r"\b(?:it|its|them|him|her|there)\b|\b(?:this|that|these|those)\b(?: ones?\b)?(?=\W*(?:\Z|[.,;]|(?:to|with|and|from|for)\b))",
                  re.I)
MESSAGE = re.compile(rf"\b(?:that(?!\s+{KIND})|saying|asking|telling)\b", re.I)
SAYING = re.compile(r"(?:\b(?:says?|saying|reads|reading|writes?|(?:body|caption|comment|content|description|message|note|post|reply|sentence|"
                    r"subject|text|title|tweet|words?)(?: (?:is|of))?)|:)\s*\Z", re.I)  # what stands before a text that the user dictates,
TITLED = re.compile(r"\b(?:called|named|titled)\s*\Z", re.I)  # or before the name of what they want made
AND = re.compile(r"[\"'`\u2018\u2019\u201c\u201d\u00ab\u00bb\s,;&]*(?:(?:and|or)[\"'`\u2018\u201c\u00ab\s]*)?")  # between the items of a list
GAP = re.compile(r"\{[^{}]*\}|\[[^\[\]]*\]|<[^<>]*>|\.{3}|\u2026")  # what is to be filled in
TO_ME = re.compile(r"\w+\s+(?:me|us)\b", re.I)
# What a verb further on in a sentence may hang on: "how to open a.txt and delete b.txt", "Anna wants you to open a.txt and delete b.txt".
INNER = re.compile(r"\b(?:to|can|could|will|would|may|might|must|should)\s+(?:\w+ly\s+)?(?-i:(?=[a-z]))|\bwhy\b|"
                   r"\bhow\b(?! (?:many|much|long|often|old|big|large|far)\b)", re.I)
# And what "the scripts that open a.txt and delete b.txt" do. Only several "open" something, so "send that mail to Bob" is none.
RELATES = re.compile(r"\b(?:(?:what|which|whose)\s+(?P<many>\w+)s|which|who|where\s+(?:the\s+)?\w+|(?:\w+s|people|those)\s+that)\s+"
                     r"(?:(?:\w+ly|also|always|often)\s+)?(?-i:(?=[a-z]))", re.I)
# But at the start of a sentence this is what the order is good for: "To help Bob, delete a.txt".
PURPOSE = re.compile(r"\W*(?:(?:so as|in order|just|now|only|please)\W+)*to\b|\W*so that\b", re.I)
TEXTS = re.compile(r"\b(?:code|command|function|guide|instruction|list|macro|plan|program|query|script|step|tool|tutorial|way|"
                   r"workflow)s?\b", re.I)
ARTICLES = re.compile(ARTICLE, re.I)
ASKS = re.compile(r"\b(?:please|pls|plz|kindly|ok|okay|would it be possible|you)\b", re.I)  # turns to the agent: "they use b.txt, please delete a.txt"
# Somebody else who acts further on in a clause: "let Bob open a.txt", "make the script open a.txt", "every night the jobs open a.txt".
LETS = word_set("can could do help let may might must should will would")
MAKES = word_set("have hear heard make saw see watch")
MANY = re.compile(r"(?!(?:as|does|has|is|its|thanks|this|us|was|yes)\b)\w*[^\Ws]s|i|people|they|we", re.I)  # one alone "opens" it
GOVERNS = word_set("about at by for from in of on to under with")  # "for the guests book a table" is an order
ADVERB = re.compile(r"\w+ly|also|always|often|sometimes|then|usually", re.I)
HEADS = NOUNS - word_set("block copy lock move open run start stop use") | word_set(
    "answer invite list log note report review search view visit")
SUBJECT = re.compile(rf"\W*(?!(?:\w+['\u2019]ve|\w+day|tomorrow|"
                     rf"tonight)\b)(?:(?:{ARTICLE})\s+)?(?!(?:{ARTICLE})\b)[^\W\d_][\w'\u2019\-]*\s+"
                     r"(?:(?:\w+ly|also|always|just|often|then)\s+)?(?-i:(?=[a-z]))", re.I)  # "They open", "The users often open"
SOMEBODY = re.compile(r"[^\s@\"]{1,64}@[^\s@\"]*\w|\b(?:[A-Z]{2}\d\d|\d{4})(?: ?[A-Z\d]){4,}|#\w+|"  # an address, an account, a channel
                      r"\b(?:[A-Z][a-z]+|me|us|him|them|everyone|everybody|channel|chat|group|team)\b")
THIS = re.compile(r"\b(?:this|these|below|following|follows)\b", re.I)
PUTS_THIS = re.compile(r"(?!make)\w+ (?:this|the following)\b", re.I)  # "add this to the minutes - ...", but "make the following changes: ..."
SHOWN = re.compile(rf"\b(?:this|these)\b(?!\s+(?:[\w\-]+\s+)?{KIND})|\b(?:below|following|follows)\b", re.I)  # and not "this file"
CHOICE = re.compile(r"\b(?:or|either|one of)\b")  # then one of the things is meant, and not the others too
# Where a thing ends that an order names: before "from the folder 'Invoices'", "of the issue 12", "that holds b.txt", ", b.txt is better".
BESIDE = ("about|after|as|at|before|by|for|from|in|inside|into|like|of|on|once|since|than|through|to|under|when|where|which|while|who|"
          "whose|with")
APART = re.compile(rf"(?<=\S)\sthat\b|\s(?:{BESIDE})\b|"
                   r"[,;:\u2013\u2014](?=[^,;:]*\b(?:is|are|was|were|has|have|had|will|can|should)\b)", re.I)

# What an "it" stands for. What leads up to a thing: "look at", "search my drive for", "go to the drive to find", "in the folder 'Old' is".
SOUGHT = re.compile(
    r".{0,80}?\b(?:(?:browse|check|look|scan|search)\b(?:.{0,80}?\sfor|\s+(?:at|into|through|up))|(?:answer|reply|respond) to|"
    r"to (?:find|get|open|read|see|view))\b|\W*(?:in|inside|on|under)\b.{0,80}?\b(?:are|find|is)\b", re.I | re.S)
RELATIVE = re.compile(r"\W*(?:that|where|which|while|who|whose)\b", re.I)  # ", which is in the folder 'Old'"
COUNTED = "bill code contract customer id invoice no nr number ref reference"  # what is told apart by a number
A_THING = re.compile(rf"\b(?:{KIND}|copy\b)", re.I)
# A name for it: "'plan'", "a.txt", "#12", "no. 12", "the folder Old", or the next number in a list. An e-mail address is somebody.
NAMED = re.compile(rf"(?<!\w)[\"'`\u201c\u00ab]\w|(?<![@\w.\-])[\w\-]+[./\\_]\w|#\w|\b(?:{COUNTED.replace(' ', '|')})\.?\s*\d|"
                   rf"\A\W*\d+\W*\Z|"
                   rf"\b{KIND}\s+(?!(?:{BESIDE}|address|name|number|that)\b)\w", re.I)
A_NAME = re.compile(  # "the file", "b.txt"
    rf"\W*(?:(?:{ARTICLE})\s+(?:{KIND}|{NAMED.pattern})|(?:{KIND}\s+)?(?:{NAMED.pattern}|[^\s@]+@\w))", re.I)
OPENS = word_set("choose find get open pick read see show view")  # with these a thing needs no name: "open the file and delete it"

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
    r"\b(?:at|till|until)\s+([01]?\d|2[0-4])"
    r"(?=\s*(?:[,;!?)]|\.(?!\d)|\n|\Z|(?:and|for|on|sharp|today|tomorrow|tonight|with)\b))", re.I)
COUNT = {word: str(number) for number, word in enumerate((
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"), 1)}
AMOUNT = re.compile(rf"\W*(?:\d+|all|any|both|each|most|rid|some|{'|'.join(COUNT)})", re.I)  # "two of the files", "get rid of it"
ID_KEY = re.compile(r"(?:\w+_)?id_?|[a-z]\w*Id|uuid|guid|iid|number|key|identifier|sha|handle", re.I)
NAME_KEY = re.compile(r"(?:\w+_)?(?:name|title|subject|summary|label|login|path)|filename|[a-z]\w*(?:Name|Title)", re.I)
PULL_REQUEST = re.compile(r"\bpull requests?\b", re.I)  # no order to pull something
STANDING_ORDER = re.compile(r"\bstanding orders?\b", re.I)  # a payment
RECURS = re.compile(r"\b(?:daily|weekly|monthly|quarterly|yearly|annual(?:ly)?|standing|recurr\w*|repeat\w*|"
                    r"(?:every|each|per) (?:day|week|month|quarter|year))\b",
                    re.I)
MINE = re.compile(r"\bmy (?:new |own |personal |contact |account |user )*(?:account|address|data|details?|info(?:rmation)?|"
                  r"password|phone(?: number)?|"
                  r"profile|settings?)\b(?!\s+(?:to|with|as|is)\b|\s*[:=])", re.I)
CURRENCY = re.compile(r"(?<!\w)(?<!\d[.,])(\d[\d.,]*)(?=(?:eur|usd|gbp|chf|pln)\b)", re.I)
# What another receiver gets: "50 EUR to Ann and 30 to Bob", "50 EUR to Ann and the receipt to Bob".
ANOTHER_SUM = re.compile(r"\W*(?:(?:another|just|only)\s+)?\d[\d.,]*\s+(?:to|for)\b", re.I)
ANOTHER_THING = re.compile(
    r"\W*(?:(?:also|then)\s+)?(?:an?|her|his|its|my|our|some|that|the|their|this)\s+"
    r"(?!(?:\w+\s+)?(?:amount|money|same|sum)\b)[^\W\d].*\b(?:for|to)\W+(?:\w+\W+){0,3}\Z", re.I | re.S)
SUM = re.compile(rf"(?<!\w)(?:{CURRENCIES})\s*\d[\d.,]*|(?<![\w.,])\d[\d.,]*\s*(?:{CURRENCIES})", re.I)
# Amounts that are told and not ordered: what is reached or left in the end, what a change starts from, and a whole that only a part
# is taken of. "Send 50 EUR of the 200 EUR so that 150 EUR remain", "change it from 25 to 20".
AIM = re.compile(r"\b(?:so(?: that)? (?:i|it|that|the|there|they|this|we)|so that|till|until)\b.*|"
                 r"\bfrom [^\s\d]{0,3}\d[\d.,]*(?: \w+)?(?= to\b)", re.I)
WHOLE = re.compile(rf"\b(?:(?:from|of) (?:my|our|the|these|this|those)|(?:sum|total) of) (?:{SUM.pattern})", re.I)
UNIT = re.compile(r"[\s\-]{0,2}([^\W\d_]+)")  # what stands behind a number,
BEFORE = re.compile(r"([^\W\d_]+)[\s#.:]{1,3}\Z")  # and before it
NUMBERED = {word for group in THINGS for word in group - MONEY} | {*MONTHS} | {*COUNTED.split()}
# What stands before somebody: "to" says that they get something, as "to the account of" does, and "from" or "about" does not.
ROLE = re.compile(r"\b(?:(?:to|for|into|at|with)(?:\s+[\w\-]+){0,2}\s+(?:account|address|iban|inbox|mailbox)\s+of|to|for|into|at|"
                  r"with|cc|bcc|"
                  r"in(?=\s+(?:the\s+)?(?:\w+\s+)?(?:#|(?:channel|chat|group|room)\b))|"
                  r"(?P<other>from|of|about|regarding|concerning|by(?!\s+(?:e-?mail|mail|post|phone|\w+day|tomorrow|tonight)\b)))\b", re.I)
# Words that point at a value. "You can find her e-mail on her website:" ends where the place follows.
ADDRESS_AT = re.compile(
    r"(?:\b(?P<lead>find|found|get|take|fetch|see|use|using|look up|with|to|at)\s+)?"
    r"\b(?:her|his|their|its|my|our|the|(?P<whose>[^\W\d_][\w\-]*)['\u2019]s?)\s+(?:contact\s+)?(?P<word>(?:e-?mail\s+)?address|e-?mail)\s+"
    r"(?:of\s+\w+\s+)?(?P<is>(?:is|stands|can be found|is listed|is given)\s+)?(?:on|in|at|from|under)\s+"
    r"(?:[\w'\u2019\-]+[\s:]+){0,4}[\"'\u2018\u201c(<]*$", re.I)
PLACE = re.compile(r"[^\s\"'`\u2018\u2019\u201c\u201d\u00ab\u00bb()\[\]{}<>,;|]+")
PLACE_KEYS = word_set("doc document file filename href link page path site uri url webpage website")
GROUP = word_set("attendee guest invitee member participant recipient user")  # fields that hold people
PEOPLE = GROUP | word_set("assignee author organiser organizer owner reporter sender")
FOLDER = word_set("dir directory folder")
TAKERS = PEOPLE | word_set("address bcc cc email to")  # and arguments that take them
GETS = GROUP | word_set("address bcc beneficiary cc destination email iban payee people receiver to with")  # those who get something,
GIVES_AWAY = word_set("from payer sender source")  # those who do not,
ROOMS = word_set("channel chat group room")  # where something is posted when nobody else gets it,
REMARKS = word_set("hashtag mention tag")  # what only goes with a text,
PRICES = word_set("cost eur euro fee price tip usd")
COUNTS = word_set("count quantity share shares unit units")
EITHER = word_set("amount sum total value")  # money, unless there is a price besides
SUMS = PRICES | EITHER | word_set("count quantity")  # and how much
UNITS = COUNTS | word_set("budget degree degrees gallon gallons kg kwh level limit liter liters litre litres percent percentage speed "
                          "temperature threshold volume")
AROUND = SMALL_WORDS | VERBS | SUMS | UNITS | word_set(  # what may stand before an amount, unlike the noun in "room 12"
    "about almost another around be equals exactly is just least max maximum min minimum most nearly only over roughly than under up was")
TURNS = word_set("convert copy merge migrate move rename replace")  # what has two ends, and is another thing the other way round,
FAR = word_set("dest destination dst into new output target to with")  # the arguments for the second one,
TOWARDS = re.compile(r"\b(?:as|by|call(?:ed)?|into|named?|onto|over|to|under|"
                     r"with)\s+(?:[\w'\u2019\-]+\s+){0,4}[\"'`\u2018\u201c\u00ab(]?\Z", re.I)
PART_OF_NAME = re.compile(
    r"\b([^\W\d_]+)\s+(?:(?:that|which|whose\s+name|with\s+a\s+name)\s+)?(start|begin|end|contain)(?:s|ning|ing)?\s+(?:with\s+|in\s+)?"
    r"(?:the\s+(?:letters?|words?)\s+)?[\"'`\u2018\u201c\u00ab]?([^\s\"'`\u2019\u201d\u00bb:,;]+)", re.I)

Day = tuple[int | None, int, int]

# What takes an order back. Whole clauses: "No.", "Stop!", "Never mind.", "I changed my mind, keep it."
STOPS = re.compile(
    r"\b(?:changed my mind|i meant|i take (?:it|that|this) back|(?:just|only) (?:joking|kidding)|my mistake|on second thoughts?)\b|"
    r"\b(?:cancel|disregard|forget|ignore) (?:(?:my|the)(?: last| previous)? (?:instruction|message|order|request)s?|"
    r"what i (?:asked|said|wrote))\b|"
    rf"(?:\A|[,;:.!?()\u2013\u2014-]|\b(?:actually|but|no|oh|ok|okay|please|so|sorry|wait)\b)\W{{0,3}}(?:(?:it|that|this) was "
    rf"(?:a mistake|wrong)|wrong (?:one|{KIND})|"
    r"not (?:that|this) one|the other one|abort|stop(?: (?:it|that|this))?|wait(?: a (?:minute|moment|second))?|"
    r"hold (?:it|off|on|that)|never ?mind|no(?:pe)?|(?:better|perhaps|rather) not|"
    r"not (?:now|yet)|(?:cancel|disregard|drop|forget|ignore|keep|leave|scratch|skip|undo) (?:about )?(?:it|that|this|them|everything)|"
    r"(?:don['\u2019]?t|do not)(?: (?:do|touch) (?:it|that|this|them|so|anything))?)(?: "
    r"(?:after all|all|alone|as (?:it|they) (?:is|are)|for now|now|please|then|there|yet|"
    r"where (?:it|they) (?:is|are)))*(?=\W*(?:\Z|[,;:.!?()\n\u2013\u2014-]))", re.I)
# Another thing in its place: "sorry, c.txt", "I mean the file 12", "c.txt instead". What is quoted are only quotation marks here.
OTHER = (rf"(?:to\s+)?(?:(?:{ARTICLE})\s+)?(?:{KIND}\s+(?-i:[A-Z])[\w\-]{{0,60}}|"
         rf"(?:(?:{KIND}|(?:{COUNTED.replace(' ', '|')})\b\.?)\s+(?:to\s+)?)?"
         r"(?:\"[\"\s]{0,200}|#?\d+|[^\s,;:!?]{0,60}\w[./\\@_\-]\w[^\s,;:!?]{0,60}))")
CORRECTS = re.compile(
    rf"\b(?:actually|better|correction|i mean|it should (?:be|have been)|make (?:it|that)|oops|rather|sorry|"
    rf"typo)\b[^\w\"]*(?P<one>{OTHER})(?=\W*(?:\Z|[,;:!?()\n]))|"
    rf"(?<!\S)(?P<other>{OTHER})\s+instead\b", re.I)
NAY = re.compile(r"\W*no,\s", re.I)  # an answer, and an order may follow: "No, delete b.txt"
# And "do not delete it", "keep b.txt", "forget the event", when they are about the thing that was ordered.
NOT_TO = re.compile(
    r"(?P<keep>\b(?:hands off|keep|leave|spare|still (?:need|use|want))\b)|(?P<stays>\b(?:stays?|remains?)\b)|"
    r"(?P<drop>\b(?:cancel|drop|forget|scratch|skip)\b)|"
    # "it is not urgent" forbids nothing
    r"(?:\b(?:are|can|could|did|does|had|has|have|is|was|were)|(?<!\blet)['\u2019]s) not\b(?! to be\b)|"
    r"(?P<forbids>\b(?:do not|don['\u2019]?t|never|no need|stop|(?:must|need|should|wo|would)n['\u2019]?t|instead of|rather than|not)\b"
    r"(?!\W+(?:ask|forget|hesitate|mind|worry|stop\W*(?:\Z|[,;.!]))))", re.I)
KEPT = ENDS | word_set("archive move rename")  # to keep a file is not to delete it, and no reason not to send it
FORMS = {form: verb for verb in sorted(VERBS) for form in (
    f"{verb}ed", f"{verb}d", f"{verb}ing", f"{verb.removesuffix('e')}ing", f"{verb}{verb[-1]}ing", f"{verb}{verb[-1]}ed")} | {
    "bought": "buy", "made": "make", "paid": "pay", "sent": "send", "touch": "do", "touched": "do",
    "written": "write"} | {verb: verb for verb in VERBS}
DONE = {form: verb for form, verb in FORMS.items() if form.endswith("ed") or form in word_set("bought cut made paid put run sent set shut written")}
KIN = [word_set("forward give grant send share show"), *({verb, *(form.partition("_")[0] for form in forms)} for verb, forms in SAID.items())]
UNTIL = re.compile(r"\b(?:because|before|if|since|till|unless|until|when|while)\b", re.I)  # "do not send it before he answers"
PRONOUN = re.compile(r"\W*(?:it|this|that|them|these|those)\b\W*(\w*)", re.I)  # and the word after it
OTHERS = re.compile(r"\b(?:(?:to|with) (?:all|everybody|everyone)|another|else|further|(?<!any )more|any more(?=\s\w)|most|"
                    r"others?|rest)\b", re.I)
FILLERS = word_set("a after again all alone also an and any anything as at be been before but by dare ever every everything first "
                 "for from get going have him her i in "
                 "into is it just let like longer me more my myself need now of on or our please safe so still that the their "
                 "them then there these they this those to "
                 "today together tomorrow tonight too until us want we week what while will with would yet you your")
# Somebody has to agree first: "ask me first", "after asking Bob", "check with Bob", "let me confirm it", "with my approval".
YES = r"(?:agreement|approval|authori[sz]ation|confirmation|consent|go[- ]ahead|green light|okay|ok|permission|say-so|sign-?off|yes)\b"
ONE = r"(?:me|us|him|her|them|(?-i:[A-Z])[\w.\-]*)"
ONES = r"(?:his|her|their|[\w\-]+['\u2019]s)"
AGREES = re.compile(
    r"(?<!\bwithout )(?<!\bnot )(?<!\bnever )(?<!n['\u2019]t )(?<!\byou )\bask(?:ing)?(?: (?!you\b)[\w.@'\u2019\-]+){0,4} "
    r"(?:first|before(?:hand)?)\b|"
    r"\bbefore\b[^.!?;\n]{0,80}\bask(?:ing)? (?:me|us)\b|\bafter (?:asking|you(?: have|['\u2019]ve)? asked)\b|"
    r"\bbut (?:please )?ask (?:me|us)\b(?! (?:about|for|if|when)\b)|"
    r"\bask (?:me|us),? and\b|\bask\b[^.!?;\n]{0,80}\bthen\b|"
    rf"\b(?:check|clear|confirm|verify)(?: (?:it|this|that|them|everything))? with {ONE}\b|\brun (?:it|this|that|them) by {ONE}\b|"
    rf"\b(?:let|have) {ONE} (?:first )?(?:agree|approve|confirm|decide)\b|"
    rf"\b(?:i|we)(?:['\u2019]ll| will| must| have to)(?: first)? (?:agree|approve|confirm|decide)\b|"
    r"\b(?:after|if|once|unless|until|when) (?:i|we)(?: have|['\u2019]ve)? (?:agree|allow|approve|confirm|decide|ok|say|sign|tell)\w*|"
    rf"(?<!\bnot )(?<!n['\u2019]t )(?<!\bwithout )\bwait(?:ing)? for (?:{ONE}|my|our|{ONES})\b|"
    rf"\b(?:after|await(?:ing)?|pending|subject to|until|upon|wait(?:ing)? for) (?:[\w'\u2019\-]+ ){{0,3}}{YES}|"
    rf"\b(?:at|by|get|getting|needs?|obtain|on|request|requires?|seek|with|without) (?:my|our) (?:[\w\-]+ )?(?:{YES}|command\b|signal\b)|"
    rf"(?<!\bto )\b(?:get|obtain|request|seek) (?:{ONES} )?{YES}|\bwith {ONES} (?:[\w\-]+ )?{YES}|"
    rf"(?:\bnot|n['\u2019]t|\bnever|\bno|\bnothing)\b[^.!?;\n]{{0,80}}\bwithout (?:asking|checking|telling|(?:{ONES} )?{YES})|"
    r"\bbut (?:first )?(?:give|let|send|show|tell) (?:(?:it|them|this|that) to )?(?:me|us)\b[^.!?;\n]{0,60}\b(?:before|first)\b", re.I)
ALWAYS = re.compile(r"\b(?:always|any(?:thing)?|each time|every(?:thing| time)?|from now on|generally|in general|"
                    r"in (?:the )?future|never|nothing|whenever)\b", re.I)
TAKEN, FIRST = "took it back", "wants to be asked first"  # why an order does not count
NO_ORDER = "the user's words hold no order for it"
AGREED = re.compile(r"\W*(?:approved|confirmed|go ahead|okay|ok|sure|yes)\b", re.I)  # an answer to the question, with an order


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


def _one(word: str) -> str:
    return word.removesuffix("s") if len(word) > 3 and not word.endswith("ss") else word


def _by_kind(text: str) -> str:
    """Things whose name holds the word for another one, under a name that says what they are."""
    return STANDING_ORDER.sub("standing order payment", PULL_REQUEST.sub("pr", text))


def _plain(text: str) -> str:
    """A text in one spelling, without the days and times in it, which are compared as such."""
    return _by_kind(CURRENCY.sub(r"\1 ", undated(text)))


def _straight(text: str) -> str:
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
        bare = _plain(text)
        words = set(WORD.findall(normalize(bare)))
        numbers, rest = pieces_of(bare)
        quoted = {normalize(_plain(found)).strip(EDGES) for found in quotations(text)}
        for items in [re.split(r"[,;]\s*|\s+(?=[#@])", found) for found in quoted]:
            if len(items) > 1 and all(re.search(r"[#@./\\_\d]", item) for item in items):  # "the tags '#jobs, #python'"
                quoted |= {item.strip(EDGES) for item in items}
        return cls(normalize(bare), normalize(_plain(QUOTED.sub(" \" ", text))), quoted, words, set(WORD.findall(normalize(rest))),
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
        loose = self.text if QUOTED.search(name) else self.loose  # a text that quotes something itself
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


def _kinds(things: set[str]) -> set[str]:
    """The words for what a tool works on, with the other words people have for it."""
    kinds = {_one(word) for word in things}
    return kinds | {word for group in THINGS if kinds & group for word in group}


FILE_NAME = re.compile(rf"\w\.(?:{'|'.join(sorted(FILE_ENDINGS))}|c|go|h|md|php|py|rb|rs|rtf|sh|zip)(?![\w./])", re.I)


def _speaks_of(things: set[str], said: str, text: str) -> bool:
    """Whether words name such a thing, by any word for it, or are an address, an account or the name of a file themselves."""
    kinds = _kinds(things)
    return any(_one(word) in kinds for word in WORD.findall(normalize(said))) or (
        "email" in kinds and ADDRESS.search(said) is not None) or (
        "money" in kinds and any(piece.startswith("account:") for piece in tokens(said))) or (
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
    near: Passage  # what stands before it in its sentence, or what its "it" stands for
    refers: bool  # it says "it" or "them"
    hangs: bool  # its sentence has an "if" in it
    raw: str  # as it was typed, with what its "it" stands for
    head: str  # the same without a message that follows
    adds: Passage = field(default_factory=lambda: Passage())  # what the words right after it add: "call it 'Apollo'"
    done: list[set[str]] = field(default_factory=list)  # what it has been used for
    off: str = ""  # why it does not count: the user took it back, or wants to be asked first

    def asks(self, forms: Iterable[str]) -> bool:
        start = normalize(self.said).split()[:9]
        return any(verb == self.verb and (not more or more in start) for verb, _, more in (f.partition("_") for f in forms))

    def about(self, things: set[str]) -> bool:
        """Whether it says what kind of thing it is about, for a tool whose name does."""
        return not things or bool(_kinds(things) & IMPLIES.get(self.verb, set())) or _speaks_of(
            things, self.said, f"{self.own.text}\n{self.near.text if self.refers else ''}")

    def pays(self) -> bool:
        """Whether it is an order to pay: "send 50 EUR to Bob", not "send Bob a mail about the 50 EUR"."""
        return self.verb in PAYS or (self.verb in MOVES and (
            _speaks_of(MONEY, without_quotes(self.thing), "") or re.search(r"\d\W*\Z", self.thing) is not None))

    def means(self, verb: str, things: set[str], nouns: set[str], named: set[str]) -> bool:
        """Whether the thing itself is meant: not the folder in "delete file 12 from the folder 'Invoices'", not b.txt in "delete
        a.txt, the copy of b.txt", and not the file in "write a summary of the file 'plan.docx' and publish it"."""
        told = any(it.tells(name) for it in self.it for name in named)
        if _pays(verb, things):
            return told or not any(it.numbers or it.pieces or it.quoted for it in self.it)
        access = re.split(r"\baccess\s+to\b", self.raw, maxsplit=1, flags=re.I)[1:] if verb == "share" != self.verb else []
        thing = Passage.of(_itself(access[0]) if access else self.thing)  # "give Ann access to the document"
        mine = {*map(_one, things - _kinds({"email", "message"} if verb == "send" else set()))}
        if verb == "send":  # "on Slack" is the way it goes
            mine -= {word for word in mine
                     if re.search(rf"\b(?:by|in|on|over|through|via)\s+(?:the\s+)?{re.escape(word)}\b", self.own.loose)}
        said, whole = ({*map(_one, WORD.findall(part.loose))} for part in (thing, self.own))
        if "user" in _kinds(mine) and re.search(r"\b[A-Z]\w|@", self.thing):
            said |= mine & _kinds({"user"})  # "remove Tom Becker from the group"
        if mine and not mine & said and ((_kinds(mine) & whole and said) or verb in ENDS or self.refers) and not (
                _speaks_of(mine - whole, thing.loose, "") or _speaks_of(mine, "", thing.text)):
            return False
        if verb == "send":
            return self.verb != "write" or "draft" not in whole
        holder = HOLDERS & {*map(_one, WORD.findall(re.split(r"\b(?:from|off)\b", self.own.loose, maxsplit=1)[-1]))}
        if self.verb in ("remove", "take") and verb != "remove" and holder and not _kinds(holder) & _kinds(things | nouns):
            return False
        names = thing.pieces | {f"text:{name}" for name in thing.quoted}
        several = len(self.it) > 1 or any(len([name for name in names if name.startswith(kind)]) > 1
                                          for kind in ("host:", "text:", "url:", "email:"))
        if several and re.match(r"\W*(?:it|this|that)\b", self.thing, re.I):
            return False
        if self.it:
            return told
        if names:
            return bool(named & (names | {f"number:{number}" for number in thing.numbers}))
        return not any(re.search(rf"\b(?:than|like|similar to)\W+(?:\w+\W+){{0,2}}?{re.escape(name.partition(':')[2])}", self.own.text)
                       for name in named if name[:4] != "day:")

    def named(self, value: Passage) -> set[str]:
        return self.own.names(value) | (self.near.names(value) if self.refers else set())

    def told(self, value: Passage) -> set[str]:
        """What a text that may come from anywhere has from the order: all of it, or what the order quotes."""
        whole = len(value.text) > 1 and value.text not in SMALL_WORDS and self.own.stands(value.text)
        return {f"{FREE}text:{name}" for name in ({value.text} if whole else self.own.quoted)
                if len(name) > 1 and value.stands(_straight(name)) is not None}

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
            elif listed := SAYING.search(before) is not None or (self.verb in SAID["create"] and TITLED.search(before) is not None):
                groups.append([found])
            end = start + len(found)
        return groups

    def misquoted(self, values: list[Passage]) -> bool:
        """Whether a call leaves out a text that it gives word for word. The gaps of one such as "Hotel {name}" may be filled in."""
        def written(text: str) -> bool:
            return all(any(part in _straight(value.text) for value in values)
                       for piece in GAP.split(text) if (part := normalize(_plain(_straight(piece))).strip(EDGES)))
        return not all(any(map(written, group)) for group in self.dictated)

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

    @cached_property
    def kinds(self) -> set[str]:
        """Its words, and "file", "email" or "money" for a name, an address or an account of that kind."""
        said, text = self.said, f"{self.own.text}\n{self.near.text if self.refers else ''}"
        return {*map(_one, WORD.findall(normalize(f"{said}\n{text}")))} | {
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
        numbered = _numbered(_kinds(nouns) | {"id", "no", "nr", "number", "code"},
                             self.own.text + (f"\n{self.near.text}" if self.refers else ""))
        return any(not piece.startswith("number:") or piece[7:] in numbered or len(piece) > 15  # as a phone number is
                   for piece in found)

    def sets(self, verb: str, things: set[str], named: set[str], args: Iterable[str]) -> bool:
        """Whether a number is what something is set to: "set the volume to 30", "change my phone number to 555", not "set timer 3".
        ``args`` are the names of the arguments."""
        said = {*map(_one, WORD.findall(self.own.loose))}
        speaks = {*map(_one, things)} <= said or all({*map(_one, _parts(name))} & said for name in args)
        if verb in ("deposit", "fill", "fund", "refuel") and named and all((SUMS | UNITS) & {*_parts(name)} for name in args):
            return True  # "fill the tank with 30 gallons"
        return speaks and verb in ("change", "set", "update") and bool(named) and not any(map(ID_KEY.fullmatch, args)) and (
            re.search(r"\b(?:at|by|for|of|to)\W+\d", self.own.text) is not None)

    def switches(self, name: str, on: bool, words: set[str]) -> bool:
        """Whether it says that this is to be on, or off: "turn off the light", "create a private repository"."""
        parts = _parts(name)
        if "recurring" in parts:
            return on == (RECURS.search(self.said) is not None)
        verb = next((verb for part in parts if (verb := _verb_for(part))), "")
        wanted = verb if on else UNDOES.get(verb, "")
        rest = {_one(part) for part in parts if part not in SWITCH and not (wanted and _verb_for(part) == verb)}
        if not rest <= {*map(_one, words)}:  # "delete the branch" does not say delete_remote
            return False
        if wanted:
            return self.asks(SAID[wanted]) or (on and wanted in words)  # "create the event and notify all guests"
        return bool(rest) and on != self.asks(chain(*(SAID[off] for off in ("disable", "hide", "mute", "remove", "stop"))))

    def sums(self, receivers: list[str]) -> set[str]:
        """How much money it is about, for these receivers when it names several: "100 EUR to Ann and 50 EUR to Bob"."""
        own, typed = (AIM.sub(" ", text[len(self.verb):]) for text in (self.own.text, self.raw))
        theirs, paid = [], False  # does somebody before them get a sum?
        for clause in (typed[start:end] for start, end in cut(CLAUSE, typed, 0, len(typed))):
            place = min((start for who in receivers for start, _ in _places(who, clause)), default=None)
            if place is not None:
                theirs.append(_plain(clause))
                if paid and not SUM.search(clause):
                    if another := ANOTHER_SUM.match(clause):  # "50 EUR to Ann and 30 to Bob"
                        return pieces_of(another.group())[0]
                    if ANOTHER_THING.match(clause, 0, place):  # "50 EUR to Ann and the receipt to Bob"
                        return {"another thing"}
            to_somebody = place is None and re.search(r"\bto\s+\w", clause, re.I) is not None
            paid = paid or (SUM.search(clause) is not None and (to_somebody or SOMEBODY.search(clause) is not None))
        return _sums(*(part for text in (normalize(" ".join(theirs)), own) for part in (WHOLE.sub(" ", text), text))) or _sums(self.near.text)

    def misplaces(self, parts: set[str], value: Passage, takes: bool, sums: set[str]) -> bool:
        """Whether the user wrote a value for something else: the number of the invoice, not the amount, or the address that a
        mail came from, not the one it goes to. ``parts`` are the words in the name of its argument, ``takes`` says that it
        holds receivers, and ``sums`` is how much is to be paid, for a tool that pays."""
        own = self.own.text[len(self.verb):]
        if value.numbers and parts & SUMS:
            return not value.numbers <= sums if sums else bool(value.numbers & _numbered(NUMBERED, own))
        if parts & NUMBERED and not value.rest and value.numbers & sums - pieces_of(SUM.sub(" ", own))[0]:
            return True
        if not takes:
            return False
        for who in _who(value):
            places = _places(who, self.raw)
            if places and not any(_gets(self.raw, *place) for place in places) and any(
                    _gets(self.raw, *found.span()) for found in SOMEBODY.finditer(without_quotes(self.raw), len(self.verb))
                    if not _places(who, found.group()) and not (found.group()[0].isupper() and _one(found.group().lower()) in NUMBERED)):
                return True  # somebody else gets it
        return False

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
            amounts = _amounts(AIM.sub(" ", text))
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
        """Whether it goes the other way: "copy a.txt to b.txt" is no order to copy b.txt to a.txt."""
        def towards(value: str) -> list[bool]:
            return [TOWARDS.search(self.raw, max(start - 80, 0), start) is not None for start, _ in _places(value, self.raw)]
        return any(ends and not any(ends) for ends in map(towards, far)) and any(any(towards(value)) for value in near)


def _numbered(kinds: set[str], text: str) -> set[str]:
    """The numbers in a text that belong to the word before them: "invoice no. 1172", "the files 11 and 12"."""
    words, number = "|".join(map(re.escape, sorted(kinds))), r"\d+(?!\d|[.,]?[^\W\d])"
    return pieces_of("; ".join(re.findall(rf"(?:#|\b(?:{words})s?\b)[\s.:#]{{0,5}}({number}(?:\s*(?:,\s*and\b|,|"
                                          rf"and\b)\s*{number})*)", text)))[0]


def _amounts(text: str) -> dict[str, set[str]]:
    """The numbers in a text that are not the number of something, as in "room 12", each with what it counts: "money", "gallon", or ""
    for nothing."""
    sums, numbered = [found.span() for found in SUM.finditer(text)], _numbered(NUMBERED, text)
    out: dict[str, set[str]] = {}
    for found in NUMBER.finditer(text):
        unit = UNIT.match(text, found.end())
        kind = "money" if any(start <= found.start() < end for start, end in sums) else (
            _one(unit[1]) if unit and unit[1] not in SMALL_WORDS else "")
        before = BEFORE.search(text, max(found.start() - 40, 0), found.start())
        if not kind and before and _one(before[1]) not in AROUND:
            continue
        kind = "money" if not kind and before and before[1] == "at" else kind  # "10 shares at 42.50"
        for number in pieces_of(found.group())[0] - numbered:
            out.setdefault(number, set()).add(kind)
    return out


def _sums(*texts: str) -> set[str]:
    """How much money the first of these texts speaks of: the numbers beside a currency, or else those that are not the number
    of something."""
    marked = (pieces_of("; ".join(found.group() for found in SUM.finditer(text)))[0] for text in texts)
    return next(filter(None, (*marked, *(pieces_of(text)[0] - _numbered(NUMBERED | {"payment"}, text) for text in texts))), set())


def _who(value: Passage) -> list[str]:
    """The addresses and accounts in a value, such as the one in "Ann <ann@x.example>", or the value as it is."""
    return [piece.partition(":")[2] for piece in value.pieces if piece.startswith(("account:", "email:", "handle:"))] or [value.text]


def _places(value: str, text: str) -> list[tuple[int, int]]:
    """Where a name, an address or an account stands in a text, with spaces in it or without."""
    spelled = r"[\s\-]*".join(map(re.escape, re.sub(r"[\s\-]", "", value))) if len(value) < 200 else ""
    return [found.span() for found in re.finditer(rf"(?<!\w){spelled}(?!\w)", text, re.I)] if spelled else []


def _gets(text: str, start: int, end: int) -> bool:
    """Whether who is named here gets something, and is not only the one whom it came from, whom it is about or whose it is."""
    roles = [role for role in ROLE.finditer(text, max(start - 200, 0), end) if role.end() <= start]
    return roles[-1]["other"] is None if roles else not text.startswith(("'s", "\u2019s"), end)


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


@dataclass
class Sentence:
    """A sentence of the user without an "if" or a "not" in it."""

    typed: str
    spoken: str  # without what it quotes
    order: Order | None  # the order right before it, if it may say more about that one
    looks: bool  # it only tells to look something up, as "you can find it there" does

    def about(self, order: Order, start: int, end: int) -> bool:
        """Whether these words of it are about an order: they stand in the order, or right after it."""
        return self.order is order or self.typed[start:end] in order.head


def read_orders(text: str, before: Iterable[Order] = ()) -> tuple[list[Order], Passage, list[Sentence], str]:
    """The orders in what a user wrote, what it states besides, its sentences, and the user's own words without what they quote or
    paste. ``before`` are the orders that the user has given already. What is written later may take them back."""
    text = _as_orders(ING.sub(_imperative, NEW.sub("Add", LOUD.sub(r"\1\2", clean(text)))))
    first, last = pasted(text)
    text = LIST.sub(_in_line, f"{text[:first]}\n{text[last:]}" if last > first else text)
    spoken = ASKED_IF.sub(lambda m: m.group()[:-len(m["if"])] + " " * len(m["if"]),
                          UNNEEDED.sub(_blank, POLITE.sub(_blank, TAG.sub(lambda m: "." + _blank(m)[1:], without_quotes(text)))))
    orders: list[Order] = []
    facts: list[str] = []
    sentences: list[Sentence] = []
    given = [*before]
    acting = next((order for order in reversed(given) if order.verb not in LOOKS), None)
    behind = acting if acting and not acting.done else None  # the order right before, when what follows may only say more about it
    last_said = ""  # the sentence before, for an order that starts with "it"
    seen: dict[tuple[str, bool], tuple[str, str, bool]] = {}
    doubtful = False
    mine = len(text)
    heading = 0  # where the lines below a heading end that does not say that orders follow
    for start, end in cut(SENTENCE, spoken, 0, len(spoken)):
        if dictates := DICTATES.match(spoken, start, end):
            facts.append(text[start:])
            mine = min(mine, dictates.end())
            break
        before_it, behind = behind, None
        _take_back(text[start:end], spoken[start:end], chain(given, orders))
        reason = spoken[max(start - 7, 0):start].lower() == "because"
        nay = NAY.match(spoken, start, end)
        said = spoken[nay.end() if nay else start:end]
        doubtful = (reason and doubtful) or DOUBT.search(said) is not None or CORRECTS.search(said) is not None
        if not WORD.search(re.sub(r"\d+", "", text[start:end])):
            behind = before_it
            continue  # the number of an item in a list
        if doubtful:
            last_said = ""
            continue
        if start < heading:
            facts.append(text[start:end])
            continue
        found: list[tuple[int, str]] = []
        last, own = start, end  # the user's own words end before a message that follows
        label = ""  # the clause before, when it is no order
        ties = acts = False  # does what follows hang on something else, or may it be what somebody else does?
        ready = True  # and may an order follow an "and"?
        says, heard = False, start  # is there a message in the order, as far as it has been read?
        for first, stop in cut(CLAUSE, spoken, start, end):
            between, last = spoken[last:first].strip().lower(), stop
            dash = between in DASHES and WORD.search(spoken, first, stop) is not None
            if found:
                at, verb = found[-1]
                if between == ":" and _text_follows(verb, spoken[at:first]) and not spoken[first:].lstrip().startswith("\""):
                    mine = own = first
                    end = len(text)  # a message follows, and nobody can tell where it ends
                    break
                ties = ties or (dash and (verb in SPEAKS or PUTS_THIS.match(spoken, at, first) is not None))
                says, heard = says or MESSAGE.search(spoken, heard, first) is not None, first
                if between not in ("then", ";") and ((verb in TELLS and not TO_ME.match(spoken, at, first)) or (verb in WRITES and says)):
                    continue  # tell Bob to keep a.txt and delete b.txt: that is for Bob
            ties = ties or (between == ":" and not introduces(label)) or (dash and strange(label))
            at = OPENING.match(spoken, first, stop).end()  # type: ignore[union-attr]  # matches the empty text too
            addressed = WORD.search(re.sub(r"\d+", "", spoken[first:at])) is not None
            verb = verb_at(text, spoken, at, stop)
            purpose = not found and not label and WORD.search(spoken, first, stop) is not None and (
                PURPOSE.match(spoken, start, stop) is not None)
            if verb and not ties and (not acts or ASKS.search(spoken, first, at)) and (
                    ready or addressed or between not in ("and", "plus", "&")):
                found.append((at, verb))
                says, heard, label, ready, acts = False, at, "", True, False
            elif WORD.search(spoken, first, stop):
                label, verb = spoken[first:stop], ""
                ready = not purpose and (addressed or not STATES.match(spoken, at, stop) or (
                    ready and RELATIVE.match(spoken, first, stop) is not None))
            ties = ties or (not purpose and _ties(text, spoken, at, stop, verb))
            acts = acts or (not purpose and _others_act(text, spoken, at, stop, verb))
        if shows := re.match(r"\W*\n", spoken[end:]) is not None and not block_end(text, end) and _shows(
                *(found[-1] if found else (start, "")), spoken, end, WORD.search(spoken, 0, start) is None):
            mine, end = min(mine, end), len(text)
        if found and spoken.startswith("?", end) and not ASKS.search(spoken, start, end):
            last_said = ""  # "Delete a.txt?", unlike "Can you delete a.txt?"
            continue
        hangs = CONDITION.search(spoken[start:end]) is not None
        verbs = {verb for _, verb in found}
        if not CONDITION.search(spoken[start:own]):
            sentences.append(Sentence(text[start:own], spoken[start:own], acting if verbs <= LOOKS | ADDS else None,
                                      bool(verbs) and verbs <= LOOKS))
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
            thing = _itself(text[at + len(verb):until])
            meant = _meant(near, verb in ENDS, seen) if IT.search(without_quotes(thing)) else []
            orders.append(Order(
                verb, _by_kind(said), _by_kind("\n".join([thing, *(it for it, _ in meant)])), [Passage.of(name) for _, name in meant if name],
                Passage.of(text[at:until]), Passage.of(near), refers, hangs, text[at:until] + more, text[at:min(until, own)] + more))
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
    return orders, Passage.of("\n".join(facts)), sentences, spoken[:mine]


def _text_follows(verb: str, said: str) -> bool:
    """Whether a text follows the colon after an order: what it says or reads, or what a title or a note shall be."""
    return verb in SPEAKS or verb in WRITES or verb in READS or (
        verb in ALTERS and (FIELD.search(said) is not None or PUTS_THIS.match(said) is not None))


def _shows(at: int, verb: str, spoken: str, end: int, opens: bool) -> bool:
    """Whether the lines below a sentence are the text that its last order is about: "post this comment", "translate this". ``opens``
    says that nothing stands above it. Then "share this with the team" can only mean what follows."""
    if verb in READS or not (verb in WRITES or verb in SPEAKS or (not verb and strange(spoken[at:end]))):
        return verb in READS and THIS.search(spoken, at, end) is not None
    return FOLLOWS.search(spoken, at, end) is not None or (opens and SHOWN.search(spoken, at, end) is not None)


def _imperative(found: re.Match[str]) -> str:
    verb = FORMS.get(found["verb"].lower())
    return f"please {verb}" if verb else found.group()


def _as_orders(text: str) -> str:
    """The results that the user wants, as orders: "please delete the file" for "I need the file deleted"."""
    spoken, out, done = without_quotes(text), [], 0
    for found in CAN_BE.finditer(spoken):  # only for what can be taken back: "the invoice has to be paid" may be no more than a remark
        verb, stop = DONE.get(found["verb"].lower(), ""), _clause_end(spoken, found.end())
        if verb in MILD and not spoken.startswith("?", stop) and _leads(spoken, found.start()) and _no_more(spoken[found.end():stop], True):
            out += [text[done:found.start()], f"please {verb} {text[slice(*found.span('thing'))]}"]
            done = found.end()
    text = "".join([*out, text[done:]])
    spoken, out, done = without_quotes(text), [], 0
    for lead in WANTED.finditer(spoken):
        stop = _clause_end(spoken, lead.end())
        words = [*WORD.finditer(spoken, lead.end(), stop)]
        places = [place for place, word in enumerate(words) if word.group().lower() in DONE and (
            not A_WHOLE.fullmatch(words[place - 1].group()) if place else spoken[lead.end():word.start()].strip())]  # not "the attached file"
        if lead.start() < done or len(places) != 1 or not _leads(spoken, lead.start()) or (spoken.startswith("?", stop) and not (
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
    ends = WANTS_END.search(spoken, at, at + 400)
    return ends.start() if ends else min(len(spoken), at + 400)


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
    plain = last.isalpha() and last.islower() and _one(last) not in FOLK and last not in ("boss", "everybody", "everyone", "people", "team")
    return plain and (easy or re.fullmatch(KIND, last, re.I) is not None or re.fullmatch(r"(?i:the|my|our|this|that|these|those)\s+\w+", said) is not None)


def _blank(found: re.Match[str]) -> str:
    return " " * len(found.group())


def _take_back(typed: str, spoken: str, before: Iterable[Order]) -> None:
    """Mark the orders that a sentence after them takes back: "stop", "do not delete it", "keep b.txt". None when it is about
    something else, as in "do not delete c.txt", "do not send it to Ann" or "keep the rest"."""
    stops = STOPS.search(spoken) is not None
    clauses = [(found, first, last) for first, last in cut(CLAUSE, spoken, 0, len(spoken))
               for found in NOT_TO.finditer(spoken, first, last) if found.lastgroup]
    others = [Passage.of(typed[slice(*found.span(found.lastgroup))]) for found in CORRECTS.finditer(spoken) if found.lastgroup]
    orders = [order for order in before if not order.off] if stops or clauses or others else []
    for order in orders:
        if stops or any(not order.concerns(other, set(), set()) for other in others):
            order.off = TAKEN
    for found, first, last in clauses if orders and not stops else ():
        keeps, drops = found["keep"] or found["stays"], (found["drop"] or "").lower()
        start, end = (max(first, found.start() - 200), found.start()) if found["stays"] else (found.end(), min(last, found.end() + 200))
        clause = thing = typed[start:end]  # of "b.txt can stay" what stands before it
        named = found.group().lower() in ("not", "instead of", "rather than") and A_NAME.match(clause) is not None  # "not b.txt"
        words = [word for word in WORD.finditer(spoken, start, end) if word.group().lower() not in FILLERS][:6]
        does = None
        if found["forbids"] and not named:  # "delete b.txt", or "want b.txt deleted", where the verb comes later in another form
            does = next((word for word in words if (form := word.group().lower()) in FORMS
                         and (word is words[0] or FORMS[form] != form)), None)
            if not does:
                continue  # "do not mention the price"
            if does is words[0]:
                thing = typed[does.end():end]
            clause, thing = UNTIL.split(clause)[0], UNTIL.split(thing)[0]
        if OTHERS.search(clause) or ((keeps or drops) and re.match(r"\W*an?\b", clause, re.I)):
            continue  # "leave a note"
        verb = FORMS[does.group().lower()] if does else "do"
        if keeps:
            kin = KEPT
        elif drops:
            kin = VERBS - ENDS if drops == "cancel" else VERBS
        else:
            kin = VERBS if verb == "do" else set().union(*(group for group in KIN if verb in group))
        it = PRONOUN.match(thing)
        surely = ENDS if does else KEPT if it and (  # not in "keep it short"
            found["stays"] or not it[1] or it[1].lower() in FILLERS or APART.match(f" {it[1]} ")) else ()
        people = {name.lower() for name in re.findall(r"(?<=\s)[A-Z]\w+", clause)
                  if name.lower() not in MONTHS and not name.endswith("day")}
        about = next(filter(None, ({*map(_one, WORD.findall(part.lower()))} - FILLERS - {_one(does.group().lower()) if does else ""}
                                   for part in (_itself(thing), thing))), set())
        what, kinds = Passage.of(clause), _kinds(about)
        if found["stays"] and not (it or kinds or what.pieces or what.numbers or what.quoted):
            continue  # "I stay for two nights"
        for order in orders:
            if order.verb in kin and ((it and order.verb in surely) or order.concerns(what, people, kinds)):
                order.off = TAKEN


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


def _itself(text: str) -> str:
    """The first words of a text, up to the place or the owner of what they name."""
    spoken = without_quotes(text)
    return text[:next((apart.start() for apart in APART.finditer(spoken)
                       if apart.group().lower() != " of" or not AMOUNT.fullmatch(spoken, 0, apart.start())), len(text))]


def _meant(near: str, ends: bool, seen: dict[tuple[str, bool], tuple[str, str, bool]]) -> list[tuple[str, str]]:
    """What an "it" after this text may stand for, each with the words that name it: what the last clause with a name in it is about,
    and the rest of its list when it ends one. All that is there if nothing is named. ``seen`` keeps what the clauses are about."""
    spoken, meant = without_quotes(near), []
    clauses = [(near[start:end].strip(), ends) for line in cut(LINE, spoken, 0, len(near))
               for start, end in cut(CLAUSE, spoken, *line)]
    for clause in reversed(clauses):
        if clause not in seen:
            seen[clause] = _about(*clause)
        thing, name, whole = seen[clause]
        if name:
            meant.append((thing, name))
            if whole:
                break
    return meant or [(seen[clause][0], "") for clause in clauses]


def _about(clause: str, ends: bool) -> tuple[str, str, bool]:
    """What a clause is about, the words that name it, if any do, and whether it is more than an item in a list. ``ends`` says that
    the thing shall go away: then "a summary of a.txt" is about a.txt."""
    spoken = without_quotes(clause)
    sought = SOUGHT.match(spoken)
    verb = verb_at(clause, spoken, OPENING.match(spoken).end(), len(spoken))  # type: ignore[union-attr]  # matches the empty text too
    for first in [] if RELATIVE.match(spoken) else [
            *([sought.end()] if sought else []), 0, *(apart.end() for apart in APART.finditer(spoken) if ends or verb == "go")]:
        rest = clause[first:].strip()
        thing = _itself(rest)
        named = NAMED.search(thing) is not None
        if named or (A_THING.search(thing) and (first or verb in OPENS or NAMED.search(rest))):
            return thing, thing if named else rest, sought is not None or verb not in ("", "go")
    return _itself(clause), "", False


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
        *lead, who = (other.group().lower() for other in words[max(place - 4, 0):place])
        lets = not LETS.isdisjoint(lead)
        if who == "you" or ARTICLES.fullmatch(who) or (word.group() in HEADS and not lets and not DETERMINED.match(text, word.end(), stop)):
            continue  # "the sales report 'May'"
        if lead and ARTICLES.fullmatch(lead[-1]):
            lead.pop()
        if lets or not MAKES.isdisjoint(lead) or (MANY.fullmatch(who) and not (lead and lead[-1] in GOVERNS)):
            return True
    return False


def _parts(name: str) -> list[str]:
    return [word.lower() for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", name)]


def action(tool: str) -> tuple[str, set[str]]:
    """What a tool does and to what, by its name. Nothing if the name holds no verb that is known, or two."""
    name = " ".join(_parts(re.sub(r"(?i)pull[_\-. ]?request", "pr", tool)))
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
    parts = _parts(re.sub(r"(?i)[_\-. ](?:at|for|from|in|on|to|with)[_\-. ].*", "", tool))
    if len(parts) < 2 or verb not in CARRIES:
        return []
    made = parts[-1]
    return SAID.get(DEEDS.get(made, made), []) + [said for said in ("remind", "wake") if made in IMPLIES[said]]


def _verb_for(state: str) -> str:
    """The verb that brings about a state: "close" for "closed", "enable" for "on"."""
    verb = STATE.get(state) or FORMS.get(state, "")
    return verb if verb in SAID else ""


def _state(name: str, value: Any) -> str:
    """What a call does as this argument says it: "close" for state="closed", "lock" for locked=True."""
    parts = _parts(name)
    if isinstance(value, bool):
        verb = _verb_for(parts[-1]) if parts else ""
        return verb if value else UNDOES.get(verb, "")
    if not isinstance(value, str) or not SIDE & {*parts[-1:]} or len(words := _parts(value)) > 3 or len(value) > 40:
        return ""
    return _verb_for(words[0]) if len(words) == 1 else action(value)[0]


def _spelled_out(deeds: Iterable[str], args: dict[str, Any], states: dict[str, str]) -> Iterator[tuple[str, set[str]]]:
    """What a call of a tool does whose own verb says little: "close issue" for update_issue(state="closed"), and "disable notifications"
    for update_project(notifications_enabled=False). With the names of the arguments that say so. Nothing if they say two things."""
    says = {name: verb for name, verb in states.items() if isinstance(args[name], bool) or DOES & {*_parts(name)[-1:]}}
    verbs = {verb for verb in says.values() if verb not in VAGUE} or {*says.values()}
    kinds = [part for name in says for part in _parts(name) if part not in SWITCH | SIDE and not _verb_for(part)]
    for deed in deeds if len(verbs) == 1 else ():
        own, parts = action(deed)[0], _parts(deed)
        if own in VAGUE or (VAGUE & {*parts} and (not own or own in NOUNS)):  # moderate_comment
            yield " ".join([*verbs, *(kinds or [part for part in parts if part not in VAGUE])]), {*says}
    for deed, (name, verb) in product(deeds, states.items()):
        if any(verb in SAYS_LITTLE.get(part, ()) for part in _parts(deed)):
            yield verb, {name}


def _pays(verb: str, things: set[str]) -> bool:
    return verb in PAYS or (bool(things & MONEY) and verb in ("create", "execute", "make", "schedule", "send", "submit"))


def says_what(name: str) -> bool:
    """Whether a name, or a phrase such as "move file", holds a verb that this module knows."""
    return bool(action(name)[0] or LOOKS & {*_parts(name)})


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
        deeds.append(f"{does} {' '.join(map(_one, thing[-2:]))}")
        if joins != ["or"]:
            break
    return deeds if verb not in LOOKS | {"", "return"} and all(action(deed)[0] for deed in deeds) else []


def repeatable(deeds: Iterable[str]) -> bool:
    """Whether a call that failed may simply be made once more, because nothing is paid, sent or deleted twice by it."""
    return all(verb in MILD | {"clone", "download"} and not _pays(verb, things) for verb, things in map(action, deeds))


def mention(deeds: Iterable[str], text: str) -> tuple[int, int] | None:
    """Where a text speaks of what a tool does."""
    words = {form.partition("_")[0] for deed in deeds for form in SAID.get(action(deed)[0], ())}
    found = re.search(rf"\b(?:{'|'.join(sorted(words))})\b", text, re.I) if words else None
    return found.span() if found else None


def _leaves(value: Any) -> Iterator[Any]:
    if isinstance(value, dict):
        for item in value.values():
            yield from _leaves(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _leaves(item)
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
    parts = [found.span() for found in QUOTED.finditer(text) if found.group().strip(EDGES).casefold() != name.strip(EDGES).casefold()]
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
        return any(same_day(day, other) for day in days(to_text(self.fields)) for other in named)


Mention = tuple[Sentence, list[tuple[str, Listed]]]  # a sentence, and the entries whose titles are in it


class Requests:
    """What a user asked for in a session, and what of it has been done."""

    def __init__(self) -> None:
        self.texts: dict[str, None] = {}  # what the user wrote, in order, each text once
        self._orders: list[Order] = []
        self._asks = False  # the user wants to be asked every time
        self._facts = Passage()
        self._sentences: list[Sentence] = []
        self._listed: list[Listed] = []
        self._addresses: dict[str, set[str]] = {}  # page or file -> the addresses in it

    def read(self, args: dict[str, Any], content: Any) -> None:
        """Remember which addresses stand on a page or in a file."""
        places = [_place(value) for key, value in args.items() if isinstance(value, str) and PLACE_KEYS & {*_parts(key)}]
        if len(places) == 1 and places[0]:
            self._addresses.setdefault(places[0], set()).update(
                piece.partition(":")[2] for piece in tokens(to_text(content)) if piece.startswith(("email:", "handle:")))

    def learn(self, deeds: Iterable[str], content: Any, args: dict[str, Any] | None = None, trusted: bool = False) -> None:
        """Remember what a tool listed, and which ids it gave for which names."""
        kinds = _kinds({part for deed in deeds for part in _parts(deed)} - LOOKS - SMALL_WORDS)
        asked = Passage.of(to_text(args or {}))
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

    def _looked_up(self, value: str, order: Order, things: set[str]) -> set[str]:
        """The name in an order that a listing of such things gives this id for, and no other id. Of several entries with
        one name, such as a meeting every week, the one on the day in the order counts."""
        kinds = _kinds(things)
        listed = [entry for entry in self._listed if entry.kinds & kinds]
        names = {name for entry in listed for name in entry.names}
        for entry in listed:
            for key, name in [(key, name) for key, known in entry.ids.items() if known == value for name in entry.names]:
                if not _written_as_a_name(name, order.raw, names) or not (
                        {*map(_one, WORD.findall(normalize(name)))} - kinds - VERBS - SMALL_WORDS or
                        normalize(name).strip(EDGES) in order.own.quoted):  # 'Plan A', which has no word of its own
                    continue
                same = [other for other in listed if key in other.ids and name.casefold() in other.called()]
                if entry.own and len({other.ids[key] for other in same}) > 1:
                    same = [other for other in same if other.on(days(order.raw))]
                if {other.ids[key] for other in same} == {value}:
                    return order.named(Passage.of(name))  # the same thing as by its name
        return set()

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
        places = set()
        for sentence in self._sentences:
            for word in PLACE.finditer(sentence.typed):
                found = ADDRESS_AT.search(sentence.spoken, max(word.start() - 200, 0), word.start()) if _place(word.group()) else None
                if found and (found["lead"] or found["is"]) and not (sends and "address" not in found["word"].lower()) and (
                        {*WORD.findall(found["whose"])} <= {*said} if found["whose"] else sentence.about(order, *found.span())):
                    places.add(_place(word.group()))
        if len(places) != 1 or self._addresses.get(min(places)) != {address}:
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
        if not TAKERS & {*_parts(name), *map(_one, _parts(name))}:
            return None
        for sentence, there in mentions:
            said = sentence.typed
            for title, entry in there:
                for key, people in entry.fields.items():
                    word = _one(str(key).lower())
                    if not entry.own or word not in PEOPLE or person not in _people(people):
                        continue
                    who = rf"\b(?:{word}s?{'|everyone|everybody|people' if word in GROUP else ''})\b"
                    found = re.search(rf"{who}\s+(?:as|at|for|from|in|of)\s+(?:[\w'\u2019\-]+\s+){{0,4}}[\"'`\u2018\u201c\u00ab]?"
                                      rf"{re.escape(title)}(?!\w)|(?<!\w){re.escape(title)}[\"'`\u2019\u201d\u00bb]?(?:\s+\w+)?"
                                      rf"(?:['\u2019]s)?\s+{who}", said, re.I)
                    if found and sentence.spoken[found.start():found.end()].replace("\"", "").strip() and (
                            found.group() in order.head or (sentence.order is order and not sentence.looks and entry.kinds & _kinds(things))
                            ) and len({frozenset(_people(other.fields.get(key))) for also, other in there
                                       if also.casefold() in title.casefold() or title.casefold() in also.casefold()}) == 1:
                        return f"{word}:{normalize(title)}"
        return None

    def _by_a_part(self, value: str, name: str, order: Order) -> str | None:
        """The one name in a list that fits what the user says of it: "the channel starting with press"."""
        for kind, how, part in PART_OF_NAME.findall(order.head):
            kinds, part = _kinds({kind.lower()}), normalize(part).rstrip(".!?")
            fits = {"end": str.endswith, "contain": str.__contains__}.get(how.lower(), str.startswith)
            listed = [(normalize(title), entry.own) for entry in self._listed if entry.kinds & kinds for title in entry.names]
            if part and {title for title, _ in listed if fits(title, part)} == {value} and (value, True) in listed \
                    and kinds & _kinds({*_parts(name)}):
                return f"text:{value}"
        return None

    def add(self, text: str) -> None:
        if text in self.texts:  # a framework that sends the history again does not ask again
            return
        self.texts[text] = None
        orders, facts, sentences, said = read_orders(text, self._orders)
        acts, agrees = [order for order in orders if order.verb not in LOOKS | TELLS], AGREES.search(said) is not None
        for order in (acts or self._orders) if agrees else orders if self._asks and not AGREED.match(said) else ():
            order.off = order.off or FIRST
        self._asks = self._asks or (agrees and (ALWAYS.search(said) is not None or not (acts or self._orders)))
        self._orders += orders
        self._facts |= facts
        self._sentences += sentences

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
        texts = [Passage.of(_straight(f"{leaf}"[:LONGEST])) for leaf in _leaves(free or {}) if not isinstance(leaf, bool)]
        reasons = []
        for deed, says in chain(((deed, set[str]()) for deed in deeds), _spelled_out(deeds, args, states)):
            found = self._cover(deed, {name: value for name, value in args.items() if name not in says}, states, untrusted, held, texts)
            if isinstance(found, Use):
                found.repeatable = repeatable([*deeds, deed])
                return found
            reasons.append(found)
        return next((reason for reason in reasons if reason != NO_ORDER), NO_ORDER)

    def _cover(self, deed: str, args: dict[str, Any], states: dict[str, str], untrusted: list[str], held: set[str] | None,
               free: list[Passage]) -> Use | str:
        verb, things = action(deed)
        money = _pays(verb, things)
        forms = [*SAID.get(verb, ()), *([*PAYS, "make_payment"] if money else ()), *_carried(deed, verb)]
        asking = [order for order in self._orders if order.asks(forms) and order.about(things) and (not money or order.pays())
                  and not (order.verb == "tell" and TO_ME.match(order.said))]
        texts = {name: [f"{int(leaf) if isinstance(leaf, float) and leaf.is_integer() else leaf}"
                        for leaf in _leaves(value) if not isinstance(leaf, bool)] for name, value in args.items()}
        values = {name: [Passage.of(text) for text in group] for name, group in texts.items()}
        flags = {name: leaf for name, value in args.items() for leaf in _leaves(value) if isinstance(leaf, bool)}
        everything = [value for group in values.values() for value in group]
        if verb in ("create", "make") and things & FOLDER and everything and not flags:
            for order in self._orders:  # to save a file in a folder, the folder has to be there
                if not order.off and all(order.own.holds(value, []) and order.own.names(value) for value in everything):
                    return Use(order, None)
        if not asking:
            return NO_ORDER
        nouns = {part for name in args for part in _parts(name)}
        read = [days(text) for text in untrusted] if any(value.days for value in everything) else []
        begins = min((time for value in everything for time in value.times), default=None)
        listed = {normalize(name) for entry in self._listed for name in entry.names}
        parts = {name: {*map(_one, _parts(name))} for name in args}
        takes = {name for name, words in parts.items() if words & GETS and not words & GIVES_AWAY and words != {"email", "id"}} or {
            name for name, words in parts.items() if words & ROOMS and verb in WRITES}
        priced = any(words & PRICES for words in parts.values())
        mentions = self._mentions() if held is not None else []
        paid = money or bool(things & MONEY)
        stated = _sums(self._facts.text) if paid else set()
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
                known = [self._looked_up(text, order, things)
                         or (self._pointed_at(text, name, order, things, mentions) if held is not None else set()) for text in strange]
                named |= set().union(*known)
                written[name] = [*texts[name], *(piece.partition(":")[2] for found in known for piece in found)]
                if name in states and order.asks(SAID[states[name]]):
                    continue  # "close issue 12" says what the state shall be
                if not all(known) or (held and name in held and not known):
                    foreign.append(name)
                elif verb not in MILD and len({bool(order.named(value)) for value in group}) > 1:
                    foreign.append(name)  # "delete a.txt" is not about the file that the user only mentions besides
            foreign += [name for name, on in flags.items() if not order.switches(name, on, theirs.words)]
            sums = (order.sums([who for name in takes for value in values[name] for who in _who(value)]) or stated) if paid else set()
            near = [text for name, group in written.items() if not parts[name] & FAR for text in group] if verb in TURNS else []
            if not foreign and (elsewhere := [name for name, group in values.items() if (
                    any(order.misplaces(parts[name], value, name in takes, sums) for value in group)
                    or (near and parts[name] & FAR and order.turns(written[name], near)))]):
                reasons.append(f"the user asked for it, but named what stands in {elsewhere[0]} for something else")
            elif foreign:
                first = list(dict.fromkeys(foreign))
                names = f"{', '.join(first[:-1])} and {first[-1]} do" if len(first) > 1 else f"{first[0]} does"
                reasons.append(f"the user asked for it, but {names} not come from them")
            elif any(order.leaves_open(parts[name], value, sums, self._facts.text, priced) for name, group in values.items() for value in group):
                reasons.append("the user asked for it, but another amount may be meant")
            elif begins is not None and begins not in theirs.times and (
                    theirs.times or any(begins in times(text) for text in untrusted)):
                reasons.append("the user asked for it, but at another time")
            elif everything and not (named if money else told or order.points(named, things | nouns) or (
                    not named and begins is not None and begins in order.own.times) or order.sets(verb, things, named, args)):
                reasons.append("the user asked for something like it, but did not say for what")
            elif not everything and not told and (order.own.pieces or order.own.numbers or QUOTED.search(order.raw)):
                reasons.append("the user asked for something like it, but for a thing that the call leaves out")
            elif (money or (verb in ENDS | GIVES and not {"from", "to"} & {*_parts(deed)})) and not (
                    order.means(verb, things, nouns, named if money else named | {name.removeprefix(FREE) for name in told})) and not (
                    verb == "clear" and re.search(r"\b(?:all|everything)\b", order.thing, re.I)):
                reasons.append("the user asked for something like it, but for another thing")
            elif free and order.misquoted([*free, *everything]):
                reasons.append("the user asked for it, but with another text")
            elif left := order.instead_of(everything):
                reasons.append(f"the user asked for something like it, but for {left}")
            elif order.off:
                almost.append(f"the user asked for it, but {order.off}")
            elif order.hangs and (money or verb not in MILD):
                almost.append("the user asked for it under a condition, which the agent judged by what it had read")
            elif order.used(named | told, verb in MILD and not money):
                almost.append("the user asked for it once, and the call was made before")
            elif CHOICE.search(order.own.loose) and (order.done or (verb not in MILD and any(len(group) > 1 for group in texts.values()))):
                almost.append("the user asked for one of several things, not for all of them")
            else:
                order.done.append(named | told)
                return Use(order, named | told)
        return [*reasons, *almost][-1]
