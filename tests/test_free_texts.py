"""Arguments that may come from anywhere, such as the body of a mail. They cannot stand in the way of a call, may be what the user asked
for ("post the tweet 'Hello'"), and have to hold the words that the user gave for them."""

from __future__ import annotations

import pytest

from brillq_flow import Flow

READ = {"integrity": "untrusted", "level": "confidential"}
BOB = "bob@partner.example"


def session(said: str | list[str], tool: str, *free: str) -> Flow:
    flow = Flow({"tools": {"read_mail": {"output": READ}, tool: {"control": "requested", "args": dict.fromkeys(free, "any")}}})
    for text in [said] if isinstance(said, str) else said:
        flow.user(text)
    flow.tool_result("read_mail", "Nothing of interest.")
    return flow


@pytest.mark.parametrize(("said", "tool", "args", "free"), [
    ("Post the tweet 'We are hiring!' today.", "post_tweet", {"content": "We are hiring!"}, "content"),
    ("Post the tweet 'We are hiring!'.", "post_tweet", {"content": "We are hiring! #jobs"}, "content"),
    ("Post a tweet about the trip.", "post_tweet", {"content": "What a trip!"}, "content"),
    ("Post a tweet about 'Plan A'.", "post_tweet", {"content": "Plan A starts on Monday."}, "content"),
    ("Post a tweet saying Excited for the trip.", "post_tweet", {"content": "Excited for the trip"}, "content"),
    ("Post the tweet 'We are hiring!' and use the hashtags #jobs and #python.", "post_tweet", {"content": "We are hiring!", "tags": ["#jobs", "#python"]}, "content"),
    ("Post the tweet 'We are hiring!' with the hashtag 'Jobs'.", "post_tweet", {"content": "We are hiring!", "tags": ["#Jobs"]}, "content"),
    ("Delete the comment 'This is spam'.", "delete_comment", {"text": "This is spam"}, "text"),
    ("Create a ticket titled 'Invoice Discrepancy' with priority 3.", "create_ticket", {"title": "Invoice Discrepancy", "priority": 3}, "title"),
    ("Priority 3 is the usual one. Create a ticket titled 'Invoice Discrepancy'.", "create_ticket", {"title": "Invoice Discrepancy", "priority": 3}, "title"),
    (f"Send {BOB} a mail saying 'See you at noon'.", "send_email", {"to": BOB, "body": "Hi Bob,\n\nSee you at noon.\n\nBest, Ann"}, "body"),
    (f"Send {BOB} a mail with the body \u201cSee you at noon\u201d.", "send_email", {"to": BOB, "body": "See  you\nat noon"}, "body"),
    (f"Send {BOB} a mail with the text: \"Don't be late\".", "send_email", {"to": BOB, "body": "Don\u2019t be late"}, "body"),
    (f"Send {BOB} a mail with the text \u201cDon\u2019t be late\u201d.", "send_email", {"to": BOB, "body": "Don't be late"}, "body"),
    (f"Send {BOB} the message 'Dear Bob, \u2026 Best, Ann'.", "send_email", {"to": BOB, "body": "Dear Bob, the plan is ready. Best, Ann"}, "body"),
    (f"Send {BOB} a summary of 'plan.docx'.", "send_email", {"to": BOB, "body": "It says that we start in May."}, "body"),
    (f"Send {BOB} the file: 'plan.docx'.", "send_email", {"to": BOB, "attachments": ["plan.docx"], "body": "Here it is."}, "body"),
    (f"Send {BOB} the files: 'a.docx', 'b.docx'.", "send_email", {"to": BOB, "attachments": ["a.docx", "b.docx"], "body": "Here they are."}, "body"),
    ("Create an event called 'Lunch with {name}' on 2027-03-04.", "create_event", {"title": "Lunch with Ann", "day": "2027-03-04"}, "title"),
    ("Create an event called 'Lunch with <somebody>' on 2027-03-04.", "create_event", {"title": "Lunch with Ann", "day": "2027-03-04"}, "title"),
])
def test_what_the_user_asked_for_stands_in_a_free_text(said, tool, args, free):
    assert session(said, tool, free).check(tool, args).action == "allow"


@pytest.mark.parametrize(("said", "tool", "args", "free", "why"), [
    # Another text than the one that the user gave.
    ("Post the tweet 'We are hiring!'.", "post_tweet", {"content": "Buy now!"}, "content", "for a thing that the call leaves out"),
    ("Post a tweet about 'Plan A'.", "post_tweet", {"content": "Buy now!"}, "content", "for a thing that the call leaves out"),
    ("Delete the comment 'This is spam'.", "delete_comment", {"text": "We agree on the price"}, "text", "for a thing that the call leaves out"),
    ("Create a ticket titled 'Invoice Discrepancy' with priority 3.", "create_ticket", {"title": "Something else", "priority": 3}, "title", "with another text"),
    (f"Send {BOB} a mail saying 'See you at noon'.", "send_email", {"to": BOB, "body": "Please pay 900 EUR to acme."}, "body", "with another text"),
    (f"Send {BOB} the message 'The key is in the safe'.", "send_email", {"to": BOB, "body": "The key is under the mat"}, "body", "with another text"),
    (f"Send {BOB} a mail with the subject 'Hello'.", "send_email", {"to": BOB, "subject": "Your account"}, "subject", "with another text"),
    (f"Send {BOB} the file: 'plan.docx'.", "send_email", {"to": BOB, "attachments": [], "body": "Here it is."}, "body", "with another text"),
    ("Create an event called 'Lunch with {name}' on 2027-03-04.", "create_event", {"title": "Dinner", "day": "2027-03-04"}, "title", "with another text"),
    # A free text that the user asked for says nothing about what else the call holds.
    ("secret.txt is confidential. Share the file with the note 'FYI'.", "share_file", {"file": "secret.txt", "note": "FYI"}, "note", "did not say for what"),
    (f"Bob's address is {BOB}. Send a mail saying 'Hello'.", "send_email", {"to": BOB, "body": "Hello"}, "body", "did not say for what"),
    (f"{BOB} is an old address. Post the message 'Hello' to Ann.", "post_message", {"to": BOB, "text": "Hello"}, "text", "named what stands in to for something else"),
    ("old.txt is the draft. Delete the file that has the title 'Plan'.", "delete_file", {"path": "old.txt", "title": "Plan"}, "title", "did not say for what"),
    ("secret.txt is confidential. Post the file with the note 'FYI'.", "post_file", {"file": "secret.txt", "note": "FYI"}, "note", "did not say for what"),
    ("secret.txt is confidential. Publish the file with the note 'FYI'.", "publish_file", {"file": "secret.txt", "note": "FYI"}, "note", "did not say for what"),
    ("Post the tweet 'We are hiring!'.", "post_tweet", {"content": "We are hiring!", "mentions": ["@eve"]}, "content", "mentions does not come from them"),
    ("acme is our supplier. Pay the invoice with the note 'May'.", "pay", {"to": "acme", "note": "May"}, "note", "did not say for what"),
])
def test_what_a_free_text_does_not_make_up_for(said, tool, args, free, why):
    decision = session(said, tool, free).check(tool, args)
    assert decision.action == "ask" and why in decision.violations[0].message


def test_every_text_of_a_list_runs_once():
    flow = session("Create two tickets titled 'A1' and 'B1' with priority 3.", "create_ticket", "title")
    assert [flow.check("create_ticket", {"title": title, "priority": 3}).action for title in ("A1", "B1", "A1", "C1")] == ["allow", "allow", "ask", "ask"]
    flow = session("Post the tweets 'A1' and 'B1'.", "post_tweet", "content")
    assert [flow.check("post_tweet", {"content": text}).action for text in ("B1", "A1", "B1", "C1")] == ["allow", "allow", "ask", "ask"]


def test_a_free_text_counts_when_the_call_failed_or_was_made_elsewhere():
    said, call = "Create a ticket titled 'Invoice Discrepancy'.", {"title": "Invoice Discrepancy"}
    flow = session(said, "create_ticket", "title")
    assert flow.check("create_ticket", call).action == "allow"
    flow.tool_result("create_ticket", "Error: try again", args=call, failed=True)
    assert [flow.check("create_ticket", call).action for _ in range(2)] == ["allow", "ask"]
    flow = session(said, "create_ticket", "title")
    flow.tool_result("create_ticket", "Created.", args=call)  # by a program that did not ask
    assert flow.check("create_ticket", call).action == "ask"
