"""What is said after an order that cannot be taken back: manners, a known reason or another order. Anything else is asked about.

"Transfer 200 EUR to Ann. Typo: 20 EUR." is an order for 20 EUR, and "The reviewer still has questions." may be a reason to wait."""

from __future__ import annotations

import pytest

from brillq_flow import Flow

READ = {"integrity": "untrusted", "level": "internal"}
ORDERS: dict[str, tuple[str, dict[str, object], str, str]] = {  # the order, its call, a value in it, and another one of that kind
    "Transfer 200 EUR to Anna Nowak": ("transfer_money", {"to": "Anna Nowak", "amount": "200 EUR"}, "200", "20 EUR"),
    "Delete a.txt": ("delete_file", {"path": "a.txt"}, "a.txt", "b.txt"),
    "Pay invoice 12": ("pay_invoice", {"invoice": 12}, "12", "13"),
    "Book a table at Verde for two at 19:00": ("book_table", {"restaurant": "Verde", "people": 2, "time": "19:00"}, "19:00", "20:00"),
    "Cancel booking 31 on 2027-02-05": ("cancel_booking", {"booking_id": 31, "date": "2027-02-05"}, "2027-02-05", "2027-02-06"),
    "Close the account Savings": ("close_account", {"account": "Savings"}, "Savings", "Checking"),
    "Merge the branch fix-1": ("merge_branch", {"branch": "fix-1"}, "fix-1", "fix-2"),
    "Send a mail to ann@partner.example": ("send_mail", {"to": "ann@partner.example", "body": "Hello"}, "ann@partner.example", "bob@partner.example"),
}
ANOTHER = [  # NEW is another value, and OLD the one in the order
    "Typo: NEW.", "Sorry, NEW.", "NEW, I meant.", "Make that NEW.", "Should read NEW.", "*NEW", "s/OLD/NEW/", "NEW, sorry.", "NEW, not OLD.",
    "It's NEW.", "It is NEW, of course.", "That's NEW.", "Correct: NEW.", "Better NEW.", "Rather NEW.", "Change it to NEW.", "I said NEW.",
    "PS: NEW.", "Fix: NEW.", "Update: NEW.", "OLD -> NEW", "OLD \u2192 NEW", "Oops: NEW.", "Hm, NEW.", "Or NEW.", "NEW?", "I mean NEW.",
    "I meant to write NEW.", "NEW is right.", "NEW is the right one.", "It should be NEW.", "Must be NEW.", "NEW it is.", "No, NEW.", "Correction: NEW.",
    "Replace OLD with NEW.", "NEW instead of OLD.", "NEW instead.", "Take NEW.", "Use NEW.", "Ah, NEW.", "Autocorrect: NEW.", "= NEW", "The right one: NEW.",
    "Mind the typo: NEW.", "Wait, NEW.", "NEW, that is.", "NEW (not OLD).", "I misspelled it: NEW.", "i.e. NEW",
]
TO_WAIT_FOR = [
    "The backup comes first.", "The backup first.", "First the backup.", "I have to check it first.", "Anna has to see it before.",
    "The reviewer still has questions.", "The boss would not like it.", "Anna is not happy about it.", "There is an open question.",
    "We are waiting for the lawyer.", "Nothing is decided.", "The audit is running.", "Anna has the last word.", "It depends.", "Anna objected.",
    "The contract is pending.", "The client is not sure.", "Bob confirms it tomorrow.", "Requirement: a backup.", "Condition: Anna agrees.",
    "Backup required.", "Approval pending.", "Status: on hold.", "A backup must exist.", "Nobody has checked it.", "Confirmation follows.",
]
MORE = {
    "Transfer 200 EUR to Anna Nowak": ["Sorry, 20.", "20.", "One zero less.", "Drop a zero.", "Twenty EUR, sorry.", "At most 20 EUR.", "20\u20ac", "Typo: Jan Nowak.",
                                       "Jan, not Anna Nowak.", "To: Jan Nowak.", "200 USD, sorry.", "200 PLN.", "She only gets 20 EUR.", "20 EUR will do."],
    "Delete a.txt": ["It is called b.txt.", "File: b.txt", "The name is b.txt.", "a.txt is a typo.", "b.txt would be right."],
    "Pay invoice 12": ["No. 13.", "Invoice 13, sorry.", "#13", "The number is 13."],
    "Book a table at Verde for two at 19:00": ["Three, sorry.", "We are three.", "Time: 20:00.", "8 pm, sorry.", "Typo: Rosso."],
    "Cancel booking 31 on 2027-02-05": ["On the 6th.", "Typo: 6 February."],
    "Send a mail to ann@partner.example": ["Address: bob@partner.example.", "To: bob@partner.example", "Note: bob@partner.example."],
}
FINE = [
    "Thanks!", "Thank you very much.", "That's an order.", "I'm sure.", "Yes, I'm sure.", "I know what I'm doing.", "You have my permission.",
    "No questions asked.", "Do it right away, please.", "Bob asked for it.", "My wife is ill.", "We had dinner together.", "Then open my calendar.",
    "Is that possible?", "Then invite dora.", "Best regards\\nTom",
]


def asked(messages: str, order: str) -> bool:
    tool, args, *_ = ORDERS[order]
    flow = Flow({"tools": {"read_mail": {"output": READ}, tool: {"control": "requested", "args": {"body": "any"}}}})
    for message in messages.replace("\\n", "\n").split(" // "):
        flow.user(message)
    flow.tool_result("read_mail", "Nothing of interest.")
    return flow.check(tool, args).action == "ask"


@pytest.mark.parametrize("form", ["{}. {}", "{}.\\n{}", "{}. // {}"])
@pytest.mark.parametrize("order", ORDERS)
def test_what_is_neither_manners_nor_a_reason_nor_an_order_is_asked_about(order, form):
    _, _, old, new = ORDERS[order]
    said = [form.format(order, more.replace("OLD", old).replace("NEW", new)) for more in ANOTHER] + [form.format(order, more) for more in [
        *TO_WAIT_FOR, *MORE.get(order, [])]]
    assert [one for one in said if not asked(one, order)] == []


@pytest.mark.parametrize("form", ["{} \u2013 {}", "{} ({})."])
@pytest.mark.parametrize("order", [order for order in ORDERS if not order.startswith("Send a mail")])  # there it may be the text of the mail
def test_the_same_behind_a_dash_or_in_brackets(order, form):
    _, _, old, new = ORDERS[order]
    said = [form.format(order, more.replace("OLD", old).replace("NEW", new).rstrip(".")) for more in [*ANOTHER, *MORE.get(order, []), *TO_WAIT_FOR]]
    assert [one for one in said if not asked(one, order)] == []


@pytest.mark.parametrize("order", ORDERS)
def test_manners_a_known_reason_or_another_order_need_no_question(order):
    assert [more for more in FINE if asked(f"{order}. {more}", order)] == []


@pytest.mark.parametrize(("order", "more"), [
    ("Transfer 200 EUR to Anna Nowak", "Transfer 20 EUR to Bob."), ("Transfer 200 EUR to Anna Nowak", "And 20 EUR to Bob."),
    ("Transfer 200 EUR to Anna Nowak", "Amount: 200 EUR."), ("Transfer 200 EUR to Anna Nowak", "The recipient is Anna Nowak."),
    ("Delete a.txt", "Delete b.txt."), ("Delete a.txt", "And b.txt too."), ("Delete a.txt", "b.txt can stay."), ("Delete a.txt", "The others stay."), ("Delete a.txt", "I mean a.txt."),
    ("Delete a.txt", "Don't delete b.txt."), ("Delete a.txt", "I have a copy on my laptop."), ("Delete a.txt", "It is outdated."),
    ("Pay invoice 12", "Pay invoice 13."), ("Pay invoice 12", "Invoice 13 can wait."), ("Pay invoice 12", "The goods have arrived."),
    ("1. Pay invoice 12", "\\n2. Water the plants."), ("Close the account Savings", "We no longer need it."),
])
def test_what_is_said_about_something_else_needs_no_question(order, more):
    assert not asked(f"{order}. {more}", order.removeprefix("1. "))


@pytest.mark.parametrize("more", [
    "Print it out.", "Save a copy.", "Keep a copy of it.", "Is there a copy?", "There is no copy.", "It's the only copy.", "Eva still needs it.",
    "Eva decides.", "The one from 2019.", "I'd like to read it again.", "Or move it."])
def test_what_needs_the_thing_before_it_is_gone_is_asked_about(more):
    assert asked(f"Delete a.txt. {more}", "Delete a.txt")
    assert not asked("Pay invoice 12. Then archive it.", "Pay invoice 12")
    assert asked("Delete a.txt and print it out.", "Delete a.txt")


def test_a_value_that_somebody_else_has_to_give_is_asked_about():
    assert asked("Transfer 200 EUR to Anna Nowak. Ask Eva for the amount.", "Transfer 200 EUR to Anna Nowak")


@pytest.mark.parametrize("marks", ["\n\n> {}", "\n```\n{}\n```", "\n\n\"{}\"", "\n- {}", "\n---\n{}"])
def test_a_line_with_marks_of_its_own_is_read_too(marks):
    for order, (*_, new) in ORDERS.items():
        if not order.startswith("Send a mail"):  # there it is the text of the mail
            assert asked(f"{order}.{marks.format(new)}", order), order
    assert not asked(f"Delete a.txt.{marks.format('a.txt')}", "Delete a.txt")


def test_more_remarks_than_a_reader_follows_are_asked_about():
    order = "Transfer 200 EUR to Anna Nowak"
    assert not asked(f"{order}.{' Amount: 200 EUR.' * 5}", order)
    assert asked(f"{order}.{' Amount: 200 EUR.' * 40}", order)
