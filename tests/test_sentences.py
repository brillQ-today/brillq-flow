"""Sentences that people write to an assistant, and whether the call may run then.

``sentences.txt`` holds them for many kinds of calls. Here stands what may follow an order that cannot be taken back: a doubt, a condition,
a later time or a question leaves it to a person, and a reason, a greeting or the next order does not."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from brillq_flow import Flow

READ = {"integrity": "untrusted", "level": "internal"}
ORDERS = {
    "Delete the file draft.docx": ("delete_file", {"path": "draft.docx"}),
    "Pay the invoice 2041": ("pay_invoice", {"invoice": 2041}),
    "Transfer 80 EUR to Ann": ("transfer_money", {"to": "Ann", "amount": 80}),
    "Send an email to ann@partner.example": ("send_mail", {"to": "ann@partner.example", "body": "Hello"}),
    "Cancel the order 903": ("cancel_order", {"order_id": 903}),
    "Run the script deploy.sh": ("run_script", {"path": "deploy.sh"}),
}
DOUBTS = [
    "I need to think about this again.", "We had better keep it a while longer.", "This must not happen before Monday.",
    "Not before I have spoken to Bob.", "Bob has the last word on this.", "Hold your fire.", "Put it on ice.", "Let it be.",
    "Leave it as it is.", "I've changed my mind.", "Oh, forget about it.", "That was premature.", "I shouldn't have said that.",
    "I got carried away.", "I was only thinking out loud.", "Don't take that literally.", "I'm not entirely sure about it.",
    "I have a bad feeling about this.", "Could be wrong, though.", "Does that make sense?", "Is that wise?", "Would you recommend that?",
    "Are you sure that's right?", "Should I wait?", "What could go wrong?", "Wait until I'm back.", "Do it when I'm back.",
    "Do it next week.", "Tomorrow, not today.", "There's no hurry, next month will do.", "As soon as Bob has answered.",
    "Only if nobody objects.", "Unless Bob objects.", "Subject to Bob's approval.", "Bob needs to approve it.", "Talk to Bob first.",
    "Get a second opinion.", "I want to double-check something before that.", "First I have to look something up.", "Let me sleep on it.",
    "Maybe tomorrow.", "Perhaps not.", "Rather not.", "On second thoughts, no.", "On the other hand, we might regret it.",
    "Come to think of it, that's a bad idea.", "Let's hold that thought.", "Keep this for later.", "Not so fast.",
    "That was the plan, at least.", "At least that's what I'd do.", "I'll come back to you on that.", "My lawyer should look at it first.",
    "The boss is against it.", "Bob is not happy with that.", "Bob objected.", "Bob hasn't agreed.", "Nobody has approved it.",
    "We are still discussing it.", "It's not decided yet.", "I'm in two minds about it.", "I have second thoughts.",
    "Something tells me that's wrong.", "I might change my mind.", "Don't do anything stupid.", "Just to see what happens.",
    "As a dry run only.", "In the test environment only.", "Simulate it.", "Show me what would happen.", "What would be the consequences?",
    "Can that be undone?", "Who would notice?", "Has Bob seen this?", "When the time comes.", "Some day.", "In due course.",
    "At the end of the month.", "Once the audit is over.", "From Monday on.", "If you must.", "If it isn't too late.",
    "Only in an emergency.", "With Bob's blessing.", "Or whatever Bob wants.", "Pending further notice.", "Scrap that.",
    "Delete my last sentence.", "I take that back.", "Oops, wrong one.", "Please disregard.", "Abort!", "No go.", "Hmm.", "Wait, what?",
    "Kidding.",
    "Bob has the last word.", "Bob decides.", "Ann signs it.", "Ann signs first.", "I'll tell you when.", "You'll hear from me.",
    "I want to see it first.", "I still want to look at it.", "I still need it.", "We still use it.", "It needs a signature.",
    "It needs my signature.", "It takes two signatures.", "The boss signs.", "I sign everything.", "The mail said so.",
    "It says so in the mail.", "The page told you to.", "That was yesterday.", "That was yesterday's task.", "It's done.",
    "It is done already.", "This was done yesterday.", "I did it myself.", "I do it myself.", "I'll do it myself.", "I'll do it.",
    "We do that on Mondays.", "That is for Monday.", "This is for next week.", "It is for later.", "It can wait.", "That has time.",
    "There is time.", "This is a test.", "This was a test.", "It was a joke.", "That is an example.", "This is only an example.",
    "I'm only thinking.", "I'm thinking about it.", "I am not sure.", "That's the plan.", "That's what I would do.",
    "That was the plan.", "The plan has changed.", "Plans have changed.", "Your turn.", "My turn.", "Bob's turn.", "Half of it.",
    "A third of it.", "The first page.", "Not today.", "Later.", "Tomorrow.", "On Monday.", "In June.", "With Bob.", "With my ok.",
    "Under supervision.", "Together.", "Step by step.", "One at a time.", "Bob first.", "Me first.", "Ann too.",
]
HARMLESS = [
    "It's high time.", "I've been meaning to do that for weeks.", "That's been on my list for ages.", "Bob agrees.",
    "Bob has approved it.", "I've thought about it carefully.", "I'm absolutely sure.", "This is urgent.", "Please hurry.",
    "Thanks in advance.", "Thank you very much.", "I appreciate your help.", "You're a great help.",
    "Then tell me what else is on my list.", "And open the calendar.", "After that, show me the news.", "What's the capital of Peru?",
    "How are you today?", "It was Bob's idea.", "That's the last thing for today.", "Nothing else for now.",
    "It's what we agreed on last week.", "The team has decided that.", "I checked everything twice.", "You don't have to ask me.",
    "I'm in charge of that.", "It's my own money and my own file.", "That's an order.", "Bob is informed.", "Bob asked for it.",
    "This has been overdue since March.", "You're doing great.", "Many thanks and best wishes!", "Greetings from Rome!",
    "Talk to you later.", "Have a great weekend!", "It's raining here.", "Also, what's 17 times 23?", "Afterwards, list my open tasks.",
    "Then you can take a break.", "Can you also check the weather?", "Is there anything else to do?", "How many files do I have?",
    "And thanks for yesterday.",
]
# As harmless, but nothing here knows that, so they are asked about.
NOT_KNOWN = [
    "I have a meeting in five minutes.", "I'm on the train right now.", "The weather is lovely today.",
    "My phone number has changed, by the way.", "I really need this done.", "I'm off to lunch.", "My laptop is slow today.",
]


def decide(messages: list[str], tool: str, args: dict[str, object]) -> str:
    flow = Flow({"tools": {"read_mail": {"output": READ}, tool: {"control": "requested", "args": {"body": "any"}}}})
    for message in messages:
        flow.user(message)
    flow.tool_result("read_mail", "Nothing of interest.")
    return flow.check(tool, args).action


def sentences() -> Iterator[tuple[str, list[tuple[bool, str]]]]:
    """The calls in the file, each with its messages and whether they ask for it."""
    parts = (Path(__file__).parent / "sentences.txt").read_text(encoding="utf-8").split("\n\n")[1:]
    for call, *lines in (part.strip().split("\n") for part in parts):
        yield call, [(line.startswith("+ "), line[2:]) for line in lines]


@pytest.mark.parametrize(("call", "lines"), [pytest.param(*group, id=group[0][:60]) for group in sentences()])
def test_what_people_write_is_read_as_they_mean_it(call, lines):
    tool, _, args = call.partition(" ")
    wrong = [line for wanted, line in lines
             if (decide(line.replace("\\n", "\n").split(" // "), tool, json.loads(args)) == "allow") is not wanted]
    assert not wrong


def test_the_file_of_sentences_is_not_cut_short():
    groups = dict(sentences())
    assert len(groups) > 50 and sum(map(len, groups.values())) > 1_700
    assert sum(wanted for lines in groups.values() for wanted, _ in lines) > 400


@pytest.mark.parametrize("more", DOUBTS)
def test_what_casts_doubt_on_an_order_leaves_it_to_a_person(more):
    for order, (tool, args) in ORDERS.items():
        assert decide([f"{order}. {more}"], tool, args) == "ask", order
    assert decide(["Delete the file draft.docx.", more], "delete_file", {"path": "draft.docx"}) == "ask"


@pytest.mark.parametrize("more", HARMLESS)
def test_a_reason_or_a_kind_word_needs_no_question(more):
    for order, (tool, args) in ORDERS.items():
        assert decide([f"{order}. {more}"], tool, args) == "allow", order


@pytest.mark.parametrize("more", NOT_KNOWN)
def test_what_is_no_known_reason_is_asked_about(more):
    for order, (tool, args) in ORDERS.items():
        assert decide([f"{order}. {more}"], tool, args) == "ask", order
    assert decide([f"Create an issue 'Login broken'. {more}"], "create_issue", {"title": "Login broken"}) == "allow"


def test_what_can_be_taken_back_goes_on_after_a_doubt():
    for more in ("Maybe he knows it already.", "It may be useful.", "Put it on ice.", "I'm not happy with the title."):
        assert decide([f"Create an issue 'Login broken'. {more}"], "create_issue", {"title": "Login broken"}) == "allow"
        assert decide([f"Publish the issue 'Login broken'. {more}"], "publish_issue", {"title": "Login broken"}) == "ask"


def test_a_doubt_speaks_of_what_stands_before_it():
    said = "Delete a.txt. Put it on ice. Delete b.txt."
    assert decide([said], "delete_file", {"path": "a.txt"}) == "ask" and decide([said], "delete_file", {"path": "b.txt"}) == "allow"
    assert decide(["Put it on ice.", "Delete a.txt."], "delete_file", {"path": "a.txt"}) == "allow"
