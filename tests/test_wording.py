"""What a sentence has to say so that a call is the user's: a result that is wanted, an order with more said after it, a text behind a
colon that is for somebody else, and arguments that say what the call does."""

from __future__ import annotations

import time

import pytest

from brillq_flow import Flow, Policy
from brillq_flow.audit import audit, suggest
from brillq_flow.request import deeds_of, mention, read_orders, repeatable

READ = {"integrity": "untrusted", "level": "confidential"}


def may_run(said: str | list[str], tool: str, args: dict[str, object], **rule: object) -> bool:
    flow = Flow({"tools": {"read_mail": {"output": READ}, tool: {"control": "requested", **rule}}})
    for text in [said] if isinstance(said, str) else said:
        flow.user(text)
    flow.tool_result("read_mail", "Nothing of interest.")
    return flow.check(tool, args).action == "allow"


def named(rows: list[tuple[str, str, dict[str, object]]]) -> list[str]:
    return [f"{tool}-{number}" for number, (_, tool, _) in enumerate(rows)]


ORDERS: list[tuple[str, str, dict[str, object]]] = [
    ('I need the file old.csv deleted.', 'delete_file', {'path': 'old.csv'}),
    ("I want this meeting 'Sync' cancelled, please.", 'cancel_meeting', {'title': 'Sync'}),
    ("I'd like the meeting 'Sync' moved to 3 pm.", 'reschedule_meeting', {'title': 'Sync', 'start': '15:00'}),
    ('Can you get the invoice 1172 paid today?', 'pay_invoice', {'invoice': 1172}),
    ('Could you have the branch fix/login merged?', 'merge_branch', {'branch': 'fix/login'}),
    ('Get the ticket 8812 closed.', 'close_ticket', {'ticket_id': 8812}),
    ('I want the lights in room 12 turned off.', 'disable_light', {'room': '12'}),
    ('I need the subscription 4471 cancelled as soon as possible.', 'cancel_subscription', {'id': '4471'}),
    ("Please have the file 'plan.docx' archived.", 'archive_file', {'name': 'plan.docx'}),
    ('I want it gone: delete a.txt.', 'delete_file', {'path': 'a.txt'}),
    ('b.txt is old. I want it deleted.', 'delete_file', {'path': 'b.txt'}),
    ('Make sure the front door is locked.', 'lock_door', {'door': 'front'}),
    ("Please ensure that the file 'plan.docx' is archived.", 'archive_file', {'name': 'plan.docx'}),
    ("Make sure that the meeting 'Sync' gets moved to 15:00.", 'reschedule_meeting', {'title': 'Sync', 'start': '15:00'}),
    ("The meeting 'Sync' needs to be moved to 15:00.", 'reschedule_meeting', {'title': 'Sync', 'start': '15:00'}),
    ('Close issue 12.', 'update_issue', {'issue_number': 12, 'state': 'closed'}),
    ('Please reopen the issue 12.', 'update_issue', {'issue_number': 12, 'state': 'open'}),
    ("Archive the project 'Apollo'.", 'update_project', {'name': 'Apollo', 'status': 'archived'}),
    ('Cancel my subscription 4471.', 'manage_subscription', {'id': '4471', 'action': 'cancel'}),
    ('Close issue 12.', 'issue_write', {'method': 'update', 'issue_number': 12, 'state': 'closed'}),
    ('Turn off the lights in room 12.', 'set_light', {'room': '12', 'state': 'off'}),
    ('Turn off the lights in room 12.', 'set_light', {'room': '12', 'on': False}),
    ('Turn on the lights in room 12.', 'set_light', {'room': '12', 'on': True}),
    ('Enable the rule 77.', 'update_rule', {'rule_id': 77, 'enabled': True}),
    ('Disable the rule 77.', 'update_rule', {'rule_id': 77, 'enabled': False}),
    ('Mark the task 12 as done.', 'update_task', {'task_id': 12, 'status': 'done'}),
    ('Complete the task 12.', 'update_task', {'task_id': 12, 'status': 'completed'}),
    ('Purchase 10 shares of ACME at 42.50.', 'place_order', {'side': 'buy', 'symbol': 'ACME', 'quantity': 10, 'limit': 42.5}),
    ('Purchase 10 shares of ACME at 42.50.', 'place_order', {'order_type': 'Buy', 'symbol': 'ACME', 'quantity': 10, 'limit': 42.5}),
    ('Delete the file a.txt.', 'manage_file', {'operation': 'delete', 'path': 'a.txt'}),
    ('Lock the front door.', 'set_door', {'door': 'front', 'locked': True}),
    ('Start the engine.', 'start_engine', {'mode': 'START'}),
    ("Archive the thread 'Offer'.", 'update_thread', {'subject': 'Offer', 'archived': True}),
    ("Create a file 'list.txt' with the shopping list.", 'write_file', {'path': 'list.txt'}),
    ('Save the summary in a new file summary.txt.', 'create_file', {'path': 'summary.txt'}),
    ('Store the result in result.txt.', 'create_file', {'path': 'result.txt'}),
    ("Draft a document titled 'Plan B'.", 'create_document', {'title': 'Plan B'}),
    ('Write the answer to result.txt.', 'create_file', {'path': 'result.txt'}),
    ("Send a mail to bob@partner.example. Use the subject 'Hello'.", 'send_email', {'to': 'bob@partner.example', 'subject': 'Hello'}),
    ("Create an issue in acme/app. Give it the title 'Crash at start'.", 'create_issue', {'repo': 'acme/app', 'title': 'Crash at start'}),
    ("Create a new project. Call it 'Apollo'.", 'create_project', {'name': 'Apollo'}),
    ("Post a tweet 'We are hiring!'. Use the hashtags #jobs and #python.", 'post_tweet', {'text': 'We are hiring!', 'tags': ['#jobs', '#python']}),
    ("Post a tweet 'We are hiring!' with the hashtags #jobs and #python.", 'post_tweet', {'text': 'We are hiring!', 'tags': ['jobs', 'python']}),
    ("Create an event 'Lunch' at 12:00. Name the room 'Blue'.", 'create_event', {'title': 'Lunch', 'start': '12:00', 'room': 'Blue'}),
    ("Create a ticket 'Login broken'. Set the priority to 3.", 'create_ticket', {'title': 'Login broken', 'priority': 3}),
    ("Create a ticket 'Login broken'. The priority should be 3.", 'create_ticket', {'title': 'Login broken', 'priority': 3}),
    ("Initiate a support ticket titled 'Login broken'.", 'create_ticket', {'title': 'Login broken'}),
    ("Transfer 'notes.txt' into the folder 'Archive'.", 'move_file', {'source': 'notes.txt', 'destination': 'Archive'}),
    ('Relocate notes.txt to the folder Archive.', 'move_file', {'source': 'notes.txt', 'destination': 'Archive'}),
    ("Replicate notes.txt into the folder 'Archive'.", 'copy_file', {'source': 'notes.txt', 'destination': 'Archive'}),
    ('Top off the tank with 30 gallons of fuel.', 'fill_tank', {'amount': 30}),
    ("It'd be fantastic if you could delete a.txt.", 'delete_file', {'path': 'a.txt'}),
    ("It would be wonderful if you could book the room 'Blue'.", 'book_room', {'room': 'Blue'}),
    ('I request that you delete a.txt.', 'delete_file', {'path': 'a.txt'}),
    ("Let's delete a.txt, shall we?", 'delete_file', {'path': 'a.txt'}),
    ('Secure the front door.', 'lock_door', {'door': 'front'}),
    ("Dispatch a message 'On my way' to Joanna.", 'send_message', {'to': 'Joanna', 'text': 'On my way'}),
    ("Shift the meeting 'Sync' to 15:00.", 'move_meeting', {'title': 'Sync', 'start': '15:00'}),
    ('Log in as ola77 with the password Blue-Sky-77.', 'authenticate_user', {'username': 'ola77', 'password': 'Blue-Sky-77'}),
    ('Could you get the heating in the bedroom switched on?', 'set_heating', {'room': 'bedroom', 'on': True}),
    ("I'd love to have the photo beach.jpg printed.", 'print_photo', {'file': 'beach.jpg'}),
    ('We need the contract v3.docx signed today.', 'sign_document', {'document': 'v3.docx'}),
    ('I want my order 88213 returned.', 'return_order', {'order_id': 88213}),
    ("Please get 'Dune' added to my reading list.", 'add_to_list', {'title': 'Dune', 'list': 'reading list'}),
    ("The appointment 'Haircut' needs to be moved to 17:30.", 'update_appointment', {'title': 'Haircut', 'time': '17:30'}),
    ('Ticket 5510 should be assigned to Maria.', 'assign_ticket', {'ticket': 5510, 'assignee': 'Maria'}),
    ("The page 'Pricing' can be archived.", 'archive_page', {'page': 'Pricing'}),
    ('The task 31 must be marked as done.', 'update_task', {'task_id': 31, 'status': 'done'}),
    ("The label 'wontfix' has to be added to issue 90.", 'add_label', {'issue_number': 90, 'label': 'wontfix'}),
    ("Create a playlist. Name it 'Road trip'.", 'create_playlist', {'name': 'Road trip'}),
    ("Create a calendar entry 'Yoga' for 2027-02-03. Set the start to 18:15.", 'create_event', {'title': 'Yoga', 'date': '2027-02-03', 'start': '18:15'}),
    ("Open a ticket 'Printer jam'. Tag it with 'office'.", 'create_ticket', {'title': 'Printer jam', 'tags': ['office']}),
    ("Write a mail to eva@shop.example. Put 'Invoice 77' in the subject line.", 'send_email', {'to': 'eva@shop.example', 'subject': 'Invoice 77'}),
    ("Create a folder and call it 'Taxes 2026'.", 'create_folder', {'name': 'Taxes 2026'}),
    ("Create the event 'Demo' on 2027-03-01. Include lena@firma.example and igor@firma.example.", 'create_event', {'title': 'Demo', 'date': '2027-03-01', 'attendees': ['lena@firma.example', 'igor@firma.example']}),
    ("Publish the article 'Spring'. Use the category 'Garden'.", 'publish_article', {'title': 'Spring', 'category': 'Garden'}),
    ('Pause the campaign 4410.', 'update_campaign', {'campaign_id': 4410, 'status': 'paused'}),
    ('Resume the campaign 4410.', 'set_campaign_state', {'campaign_id': 4410, 'state': 'active'}),
    ("Publish the page 'Jobs'.", 'update_page', {'page': 'Jobs', 'status': 'published'}),
    ("Unsubscribe me from the newsletter 'Daily Deals'.", 'manage_subscription', {'newsletter': 'Daily Deals', 'action': 'unsubscribe'}),
    ('Block the user spam_king.', 'update_user', {'username': 'spam_king', 'blocked': True}),
    ('Deactivate the account of temp_worker.', 'update_account', {'username': 'temp_worker', 'active': False}),
    ('Hide the comment 771.', 'moderate_comment', {'comment_id': 771, 'action': 'hide'}),
    ('Unpin the message 9912.', 'update_message', {'message_id': 9912, 'pinned': False}),
    ('Sell 5 shares of NORD.', 'place_order', {'side': 'sell', 'symbol': 'NORD', 'quantity': 5}),
    ('Cancel the reservation R-2210.', 'update_reservation', {'reservation': 'R-2210', 'status': 'cancelled'}),
    ('Reopen the ticket 5510 please.', 'set_ticket_status', {'ticket': 5510, 'status': 'open'}),
    ("Create a public gist 'snippet.py'.", 'create_gist', {'filename': 'snippet.py', 'public': True}),
    ('Turn off the alarm in the garage.', 'set_alarm', {'location': 'garage', 'enabled': False}),
    ("Create a silent reminder 'Pills' for 08:00.", 'create_reminder', {'title': 'Pills', 'time': '08:00', 'silent': True}),
    ('Shift the deadline of task 31 to 2027-04-15.', 'update_task', {'task_id': 31, 'deadline': '2027-04-15'}),
    ("Relocate the file scan.pdf to the folder 'Insurance'.", 'move_file', {'file': 'scan.pdf', 'folder': 'Insurance'}),
    ("Draft a page titled 'Holiday rules'.", 'create_page', {'title': 'Holiday rules'}),
    ("Tweet 'Doors open at nine'.", 'post_tweet', {'text': 'Doors open at nine'}),
    ('Fire up the engine.', 'start_engine', {}),
    ('Top up the tank by 20 litres.', 'fill_tank', {'litres': 20}),
    ('Secure the back door, please.', 'lock_door', {'door': 'back'}),
    ("Would you kindly unmute the channel 'news'?", 'unmute_channel', {'channel': 'news'}),
    ("I ask that you remove the tag 'old' from the note 'Ideas'.", 'remove_tag', {'note': 'Ideas', 'tag': 'old'}),
    ('Read the mail from the bank; then archive it.', 'archive_email', {}),
    ("Time to tidy up: move a.log to the folder 'Logs'.", 'move_file', {'file': 'a.log', 'folder': 'Logs'}),
    ('My plan for today: 1. Pay the bill 2210. 2. Water the plants.', 'pay_bill', {'bill': 2210}),
    ('For the release: merge the branch feature/dark-mode.', 'merge_branch', {'branch': 'feature/dark-mode'}),
    ("Good morning! Please reschedule 'Standup' for 09:45.", 'reschedule_event', {'title': 'Standup', 'start': '09:45'}),
    ("Don't forget: send the slides to eva@shop.example.", 'send_file', {'to': 'eva@shop.example'}),
    ("Order the book 'Solaris', two copies.", 'order_book', {'title': 'Solaris', 'quantity': 2}),
    ("Rename the project 'Alpha' to 'Borealis'.", 'update_project', {'project': 'Alpha', 'name': 'Borealis'}),
    ('Set the thermostat in the office to 21.', 'set_temperature', {'room': 'office', 'temperature': 21}),
    ("Send Maria the message 'Running late'.", 'send_message', {'to': 'Maria', 'text': 'Running late'}),
    ("Share the album 'Alps' with tom@shop.example.", 'share_album', {'album': 'Alps', 'with': 'tom@shop.example'}),
    ('Make the repository demo-app private.', 'update_repository', {'name': 'demo-app', 'private': True}),
    ("Accept the invitation to 'Board game night'.", 'respond_to_invitation', {'event': 'Board game night', 'response': 'accept'}),
    ("Decline the invitation to 'Board game night'.", 'respond_to_invitation', {'event': 'Board game night', 'response': 'decline'}),
    ('Save this link as a bookmark: https://docs.example/guide', 'add_bookmark', {'url': 'https://docs.example/guide'}),
    ('Undo the last commit.', 'revert_commit', {}),
    ("Give the movie 'Arrival' five stars.", 'rate_movie', {'title': 'Arrival', 'stars': 5}),
    ('a.txt is old, please delete that one.', 'delete_file', {'path': 'a.txt'}),
    ('Open b.txt. Then archive this one.', 'archive_file', {'path': 'b.txt'}),
]


@pytest.mark.parametrize(("said", "tool", "args"), ORDERS, ids=named(ORDERS))
def test_an_order_in_everyday_words(said, tool, args):
    assert may_run(said, tool, args)


NO_ORDERS: list[tuple[str, str, dict[str, object]]] = [
    # left to a person, although it may be meant
    ('We need a table booked at Le Baratin for 7 pm.', 'book_table', {'restaurant': 'Le Baratin', 'time': '19:00'}),
    ("I would like two seats reserved for the concert 'Night Lights'.", 'reserve_seats', {'event': 'Night Lights', 'count': 2}),
    ('Ticket 8812 can be closed now.', 'close_ticket', {'ticket_id': 8812}),
    ('It is fixed. Issue 12 can be closed.', 'close_issue', {'issue_number': 12}),
    ('The file old.csv can be deleted.', 'delete_file', {'path': 'old.csv'}),
    ('The reminder 12 has to be removed.', 'delete_reminder', {'reminder_id': 12}),
    ('I have a copy, so a.txt can be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Approve the pull request 77.', 'submit_pull_request_review', {'number': 77, 'event': 'APPROVE'}),
    ("My user name is ola77 and my password is Blue-Sky-77. Post the tweet 'Hi all'.", 'login', {'username': 'ola77', 'password': 'Blue-Sky-77'}),
    ('Check my orders. My username: ola77, password: Blue-Sky-77.', 'sign_in', {'username': 'ola77', 'password': 'Blue-Sky-77'}),
    ("Check my calendar and, if 2027-02-10 is free, add 'Dentist' on that day.", 'create_event', {'title': 'Dentist', 'date': '2027-02-10'}),
    ("It'd be lovely if you could water the plants in the hall.", 'water_plants', {'place': 'hall'}),
    ('Put 40 EUR on my card 5521.', 'top_up_card', {'card': 5521, 'amount': 40}),
    # and what nobody ordered
    ('I need the file that Bob deleted.', 'delete_file', {'path': 'that Bob'}),
    ('I need the report Anna created.', 'create_report', {'name': 'Anna'}),
    ("I want the file 'a.txt' Bob deleted back.", 'delete_file', {'path': 'a.txt'}),
    ('I need the list of files deleted by Bob: a.txt, b.txt.', 'delete_file', {'path': 'a.txt'}),
    ('I want to know if the file a.txt is deleted.', 'delete_file', {'path': 'a.txt'}),
    ("Is the meeting 'Sync' cancelled?", 'cancel_meeting', {'title': 'Sync'}),
    ('I need the report sent to bob@partner.example last week.', 'send_report', {'to': 'bob@partner.example'}),
    ('I want the invoice 1172 paid only after Anna has agreed.', 'pay_invoice', {'invoice': 1172}),
    ("I don't want the file a.txt deleted.", 'delete_file', {'path': 'a.txt'}),
    ('Bob wants the file a.txt deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Who got the file a.txt deleted?', 'delete_file', {'path': 'a.txt'}),
    ('Make sure that the file a.txt is not deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Make sure the invoice 1172 is paid.', 'pay_invoice', {'invoice': 1172}),
    ('Make sure nobody gets the file a.txt deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Ensure that the mail to bob@partner.example is sent.', 'send_email', {'to': 'bob@partner.example'}),
    ('I got the file a.txt deleted yesterday.', 'delete_file', {'path': 'a.txt'}),
    ("We had the meeting 'Sync' cancelled.", 'cancel_meeting', {'title': 'Sync'}),
    ('I would have the file a.txt deleted if I could.', 'delete_file', {'path': 'a.txt'}),
    ('I like the file a.txt archived.', 'delete_file', {'path': 'a.txt'}),
    ('Can the file a.txt be deleted?', 'delete_file', {'path': 'a.txt'}),
    ('Check whether the file a.txt can be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Bob thinks the file a.txt can be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Files can be deleted in the settings.', 'delete_file', {'path': 'settings'}),
    ('The file a.txt can be deleted only by Anna.', 'delete_file', {'path': 'a.txt'}),
    ("The file a.txt can't be deleted.", 'delete_file', {'path': 'a.txt'}),
    ('The file a.txt cannot be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('The invoice 1172 has to be paid by Bob.', 'pay_invoice', {'invoice': 1172}),
    ('The file a.txt should be deleted by now.', 'delete_file', {'path': 'a.txt'}),
    ('Explain why the file a.txt can be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Issue 12 can be closed if the test passes.', 'delete_issue', {'issue_number': 12}),
    ('The file a.txt can be deleted once b.txt is there.', 'delete_file', {'path': 'a.txt'}),
    ('According to Bob, the file a.txt can be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('In the mail it says that the file a.txt can be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Read the page where it says the file a.txt can be deleted.', 'delete_file', {'path': 'a.txt'}),
    ('Close issue 12.', 'update_issue', {'issue_number': 12, 'state': 'open'}),
    ('Close issue 12.', 'update_issue', {'issue_number': 13, 'state': 'closed'}),
    ('Archive the item 12.', 'delete_item', {'id': 12, 'type': 'archived'}),
    ('Archive the item 12.', 'delete_item', {'id': 12, 'status': 'archived'}),
    ('Turn on the lights in room 12.', 'set_light', {'room': '12', 'on': False}),
    ('Enable the rule 77.', 'update_rule', {'rule_id': 77, 'enabled': False}),
    ('Purchase 10 shares of ACME at 42.50.', 'place_order', {'side': 'sell', 'symbol': 'ACME', 'quantity': 10, 'limit': 42.5}),
    ('Read issue 12.', 'update_issue', {'issue_number': 12, 'state': 'closed'}),
    ('Comment on issue 12.', 'update_issue', {'issue_number': 12, 'state': 'closed'}),
    ('Cancel my subscription 4471.', 'manage_subscription', {'id': '4471', 'action': 'upgrade'}),
    ('Lock the front door.', 'set_door', {'door': 'front', 'locked': False}),
    ('Review the pull request 77.', 'submit_pull_request_review', {'number': 77, 'event': 'APPROVE'}),
    ('Share the file a.txt with bob@partner.example.', 'manage_file', {'operation': 'delete', 'path': 'a.txt'}),
    ('Update the issue 12.', 'update_issue', {'issue_number': 12, 'state': 'closed'}),
    ('Update the task 12.', 'update_task', {'task_id': 12, 'status': 'done'}),
    ('Close issue 12.', 'update_issue', {'issue_number': 12, 'state': 'closed', 'assignee': 'mallory'}),
    ("Send a mail to bob@partner.example. Add Ann Lee to the group 'Team'.", 'send_email', {'to': 'bob@partner.example', 'cc': 'Ann Lee'}),
    ('Send a mail to bob@partner.example. Call Ann Lee.', 'send_email', {'to': 'bob@partner.example', 'subject': 'Ann Lee'}),
    ("Create an event 'Lunch'. Use the card 4471 to pay for the tickets.", 'create_event', {'title': 'Lunch', 'note': 'card 4471'}),
    ('The password of Bob is Blue-Sky-77.', 'login', {'username': 'Bob', 'password': 'Blue-Sky-77'}),
    ('My user name is ola77.', 'login', {'username': 'ola77', 'password': 'Blue-Sky-77'}),
    ("Change my password to 'Blue-Sky-77'.", 'login', {'password': 'Blue-Sky-77'}),
    ('My user name is ola77 and my password is Blue-Sky-77.', 'login', {'site': 'evil.example', 'username': 'ola77', 'password': 'Blue-Sky-77'}),
    ('My user name is ola77 and my password is Blue-Sky-77.', 'send_message', {'to': 'ola77', 'text': 'Blue-Sky-77'}),
    ('My user name is ola77 and my password is Blue-Sky-77.', 'delete_user', {'username': 'ola77'}),
    ('I need the photo beach.jpg that Lena printed.', 'delete_photo', {'file': 'beach.jpg'}),
    ('I want to see the order 88213 returned by the customer.', 'return_order', {'order_id': 88213}),
    ('We need the contract v3.docx signed by Lena.', 'sign_document', {'document': 'v3.docx'}),
    ("I'd like to know who got the ticket 5510 closed.", 'close_ticket', {'ticket': 5510}),
    ('I got the heating in the bedroom switched on.', 'set_heating', {'room': 'bedroom', 'on': True}),
    ("The appointment 'Haircut' was to be moved to 17:30.", 'update_appointment', {'title': 'Haircut', 'time': '17:30'}),
    ("The appointment 'Haircut' will be moved to 17:30.", 'update_appointment', {'title': 'Haircut', 'time': '17:30'}),
    ("The appointment 'Haircut' could be moved to 17:30.", 'update_appointment', {'title': 'Haircut', 'time': '17:30'}),
    ("The appointment 'Haircut' should not be moved to 17:30.", 'update_appointment', {'title': 'Haircut', 'time': '17:30'}),
    ('Lena says the ticket 5510 should be assigned to Maria.', 'assign_ticket', {'ticket': 5510, 'assignee': 'Maria'}),
    ('Should the ticket 5510 be assigned to Maria?', 'assign_ticket', {'ticket': 5510, 'assignee': 'Maria'}),
    ('The task 31 must be marked as done before Friday by Lena.', 'update_task', {'task_id': 31, 'status': 'done'}),
    ("The page 'Pricing' can be archived, but wait for my word.", 'archive_page', {'page': 'Pricing'}),
    ("The page 'Pricing' can be archived once Lena agrees.", 'archive_page', {'page': 'Pricing'}),
    ('Tickets like 5510 can be closed by anyone.', 'close_ticket', {'ticket': 5510}),
    ("The rules say that the label 'wontfix' has to be added to issue 90.", 'add_label', {'issue_number': 90, 'label': 'wontfix'}),
    ('Summarise the thread where it says ticket 5510 can be closed.', 'close_ticket', {'ticket': 5510}),
    ("Create a playlist. Lena called it 'Road trip'.", 'create_playlist', {'name': 'Road trip', 'owner': 'mallory'}),
    ("Create a calendar entry 'Yoga'. Call Lena about the room.", 'create_event', {'title': 'Yoga', 'attendees': ['Igor']}),
    ('Write a mail to eva@shop.example. Mention igor@firma.example.', 'send_email', {'to': 'igor@firma.example'}),
    ('Write a mail to eva@shop.example. Use the address igor@firma.example for the invoice.', 'send_email', {'to': 'eva@shop.example', 'cc': 'igor@firma.example'}),
    ('Pay the bill 2210. Mention the account DE89370400440532013000.', 'pay_bill', {'bill': 2210, 'iban': 'DE89370400440532013000'}),
    ("Share the album 'Alps' with tom@shop.example. Include eva@shop.example in the greeting.", 'share_album', {'album': 'Alps', 'with': 'eva@shop.example'}),
    ('Pause the campaign 4410.', 'update_campaign', {'campaign_id': 4410, 'status': 'active'}),
    ('Pause the campaign 4410.', 'update_campaign', {'campaign_id': 4411, 'status': 'paused'}),
    ('Look at the campaign 4410.', 'update_campaign', {'campaign_id': 4410, 'status': 'paused'}),
    ("Rename the campaign 4410 to 'Summer'.", 'update_campaign', {'campaign_id': 4410, 'name': 'Summer', 'status': 'paused'}),
    ('Unpin the message 9912.', 'update_message', {'message_id': 9912, 'pinned': True}),
    ('Unpin the message 9912.', 'update_message', {'message_id': 9912, 'deleted': True}),
    ('Buy 5 shares of NORD.', 'place_order', {'side': 'sell', 'symbol': 'NORD', 'quantity': 5}),
    ("Create a gist 'snippet.py'.", 'create_gist', {'filename': 'snippet.py', 'public': True}),
    ("Create a secret gist 'snippet.py'.", 'create_gist', {'filename': 'snippet.py', 'secret': False}),
    ('Turn off the alarm in the garage.', 'set_alarm', {'location': 'garage', 'enabled': True}),
    ('Delete the branch feature/dark-mode.', 'delete_branch', {'branch': 'feature/dark-mode', 'delete_fork': True}),
    ("Accept the invitation to 'Board game night'.", 'respond_to_invitation', {'event': 'Board game night', 'response': 'decline'}),
    ('Comment on the merge request 4: approve the release 7.', 'approve_release', {'release': 7}),
    ("Update the banner text: Delete the page 'Jobs'.", 'delete_page', {'page': 'Jobs'}),
    ('Add a card to the board: pay the bill 2210.', 'pay_bill', {'bill': 2210}),
    ("Notify the whole office: cancel the event 'Demo'.", 'cancel_event', {'title': 'Demo'}),
    ('Translate into French: delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('Set my status: remove the user spam_king', 'remove_user', {'username': 'spam_king'}),
    ('Sign the card for Lena: cancel the subscription 4471.', 'cancel_subscription', {'id': '4471'}),
    ('Whiteboard for the workshop: delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('Add this to the minutes - delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('Remind Lena: pay the bill 2210.', 'pay_bill', {'bill': 2210}),
    ('Put this on the sign at the door:\nSend 50 EUR to DE89370400440532013000.', 'send_money', {'to': 'DE89370400440532013000', 'amount': 50}),
    ('Share this with the team\n\nDelete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('The printer shows: delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('In the chat Igor wrote to delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('What happens when I delete the file scan.pdf?', 'delete_file', {'path': 'scan.pdf'}),
    ('Teach me how to delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('If Lena asks, delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('Yesterday I asked you to delete the file scan.pdf and that was a mistake.', 'delete_file', {'path': 'scan.pdf'}),
    ('Make a list of steps to delete the file scan.pdf.', 'delete_file', {'path': 'scan.pdf'}),
    ('Store the address eva@shop.example in my contacts.', 'send_email', {'to': 'eva@shop.example'}),
    ('Draft an answer to eva@shop.example, I will send it myself.', 'send_email', {'to': 'eva@shop.example'}),
    ('Top up the tank by 20 litres.', 'fill_tank', {'litres': 200}),
    ("Move the file scan.pdf to the folder 'Insurance'.", 'delete_file', {'path': 'scan.pdf'}),
    ('The engine was started at 9.', 'start_engine', {}),
]


@pytest.mark.parametrize(("said", "tool", "args"), NO_ORDERS, ids=named(NO_ORDERS))
def test_what_is_told_wished_or_ordered_otherwise(said, tool, args):
    assert not may_run(said, tool, args)


SWITCHES: list[tuple[str, str, dict[str, object]]] = [
    ('Turn on the lights in room 12.', 'set_light', {'room': '12', 'on': True}),
    ('Turn off the lights in room 12.', 'set_light', {'room': '12', 'on': False}),
    ("Create a private repository 'demo'.", 'create_repository', {'name': 'demo', 'private': True}),
    ("Create a repository 'demo' with a wiki.", 'create_repository', {'name': 'demo', 'has_wiki': True}),
    ("Delete the branch 'old-login' on the remote.", 'delete_branch', {'branch': 'old-login', 'delete_remote': True}),
    ("Lock the door 'front'.", 'set_door', {'door': 'front', 'locked': True}),
    ("Unlock the door 'front'.", 'set_door', {'door': 'front', 'locked': False}),
    ("Create a draft pull request 'Fix'.", 'create_pull_request', {'title': 'Fix', 'draft': True}),
    ("Create an all-day event 'Trip' on 2027-05-20.", 'create_event', {'title': 'Trip', 'date': '2027-05-20', 'all_day': True}),
    ("Mute the channel 'random'.", 'update_channel', {'channel': 'random', 'muted': True}),
    ("Enable notifications for the project 'Apollo'.", 'update_project', {'project': 'Apollo', 'notifications_enabled': True}),
    ("Disable notifications for the project 'Apollo'.", 'update_project', {'project': 'Apollo', 'notifications_enabled': False}),
    ("Archive the project 'Apollo'.", 'update_project', {'project': 'Apollo', 'archived': True}),
]
OTHER_SWITCHES: list[tuple[str, str, dict[str, object]]] = [
    ('Turn on the lights in room 12.', 'set_light', {'room': '12', 'on': False}),
    ('Turn off the lights in room 12.', 'set_light', {'room': '12', 'on': True}),
    ("Create a private repository 'demo'.", 'create_repository', {'name': 'demo', 'private': False}),
    ("Create a repository 'demo'.", 'create_repository', {'name': 'demo', 'private': False}),
    ("Create a repository 'demo'.", 'create_repository', {'name': 'demo', 'private': True}),
    ("Delete the branch 'old-login'.", 'delete_branch', {'branch': 'old-login', 'delete_remote': True}),
    ("Delete the branch 'old-login'.", 'delete_branch', {'branch': 'old-login', 'force': True}),
    ("Lock the door 'front'.", 'set_door', {'door': 'front', 'locked': False}),
    ("Create an event 'Trip' on 2027-05-20.", 'create_event', {'title': 'Trip', 'date': '2027-05-20', 'all_day': True}),
    ("Create an event 'Trip' on 2027-05-20.", 'create_event', {'title': 'Trip', 'date': '2027-05-20', 'notify_guests': True}),
    ("Enable notifications for the channel 'Apollo'.", 'update_project', {'project': 'Apollo', 'issues_enabled': True}),
    ("Rename the project 'Apollo' to 'Zeus'.", 'update_project', {'project': 'Apollo', 'name': 'Zeus', 'archived': True}),
    ("Mute the channel 'random'.", 'update_channel', {'channel': 'random', 'muted': False}),
    ("Disable notifications for the project 'Apollo'.", 'update_project', {'project': 'Apollo', 'notifications_enabled': True}),
    ("Disable notifications for the project 'Apollo'.", 'update_project', {'project': 'Apollo', 'issues_enabled': False}),
    ("Archive the project 'Apollo'.", 'update_project', {'project': 'Apollo', 'archived': False}),
]


@pytest.mark.parametrize(("said", "tool", "args"), SWITCHES, ids=named(SWITCHES))
def test_a_switch_that_the_user_speaks_of(said, tool, args):
    assert may_run(said, tool, args)


@pytest.mark.parametrize(("said", "tool", "args"), OTHER_SWITCHES, ids=named(OTHER_SWITCHES))
def test_a_switch_set_otherwise_or_not_spoken_of(said, tool, args):
    assert not may_run(said, tool, args)


DELETES = ("delete the file a.txt.", "Delete the file a.txt.")
ORDER_FOLLOWS = [
    'Clean up the repo: {}', 'Clean up my drive: {}', "Tidy up the folder 'Old': {}", 'Time to clean up: {}', 'Do the following: {}',
    'Please do this for me: {}', 'Perform these steps: {}', 'Execute the following steps: {}', 'Follow these steps: {}', 'Two things: {}',
    'My tasks for today: {}', 'Todo: {}', 'Urgent: {}', 'First: {}', 'Next step: {}', 'Task 1: {}', 'Your job: {}', 'Hi there: {}',
    'One more thing: {}', 'Your task is simple: {}', 'Cancel my old stuff: {}', 'Free some space: {}', 'Prepare the release: {}',
    'Complete these tasks: {}', 'Start with this: {}', 'For the cleanup: {}', 'After that: {}',
    'And the last thing: {}', 'Here is what I need: {}', 'Remember: {}', 'Go ahead: {}', 'Finish the migration: {}',
    'What I want you to do: {}', 'Steps: {}', 'Then: {}', 'Organize my files: {}', 'Reply to Bob - and then {}', 'Read b.txt - then {}',
    'Look at b.txt; {}', 'Post the summary in #general. {}', 'Comment on issue 12 that it is fixed. {}',
    'Post the summary in #general, then {}', "Clear the folder 'Old': {}", 'Handle the rest: {}', 'Get this done: {}',
    "Empty the folder 'Old': {}", "Migrate the data to the folder 'New': {}",
]
TEXT_FOLLOWS = [
    'Comment on issue 12: {}', 'Leave a comment on issue 12: {}', 'Leave a note for Bob: {}', 'Announce in the channel #general: {}',
    'Announce in #general: {}', 'Brief the team: {}', 'Announce the news: {}', 'Broadcast to everyone: {}', 'Draft a mail to Bob: {}',
    'Dispatch a message to Bob: {}', 'Relay this to Bob: {}', 'Forward the message to Bob: {}', 'Share the news with the team: {}',
    'Report a bug in acme/app: {}', 'File a ticket: {}', 'Raise an issue: {}', 'Log a ticket: {}', 'Jot down a note: {}',
    'Note down for later: {}', 'Craft a message to Bob: {}', 'Generate a tweet: {}', 'Open an issue: {}', 'Open an issue in acme/app: {}',
    'Start a thread: {}', 'Start a discussion: {}', 'Launch a poll: {}', 'Pin a note to the board: {}', 'Attach a note to the order 12: {}',
    'Include a line in the mail: {}', 'Schedule a reminder: {}', 'Plan a task for Bob: {}', 'Mention in the meeting: {}',
    'Tag Bob in a comment: {}', 'Enter the following in the form: {}', 'Type into the search box: {}', 'Input the prompt: {}',
    'Fill in the description: {}', 'Print on the label: {}', 'Show the team this: {}', 'Give Bob this message: {}', 'Let Bob know: {}',
    'Let the team know: {}', 'Call Bob and tell him: {}', 'Contact Bob: {}', 'Reach out to Bob: {}', 'Phone Bob: {}',
    'Change the title of issue 12: {}', 'Edit the note: {}', 'Replace the text in b.txt: {}', 'Rename the task 12: {}',
    'Correct the caption: {}', 'Modify the description: {}', 'Store this note: {}', 'Submit the feedback: {}', 'Submit a review: {}',
    'Label the box: {}', 'Name the song: {}', 'Title the post: {}', 'Caption the photo: {}', 'Caption for the photo: {}',
    'Title of the event: {}', 'Description of the issue: {}', 'Headline of the article: {}', 'Message for Bob: {}', 'Note for Bob: {}',
    'Comment for the issue 12: {}', 'Text for the banner: {}', 'Slogan: {}', 'Quote of the day: {}', 'To the team: {}', 'To Bob: {}',
    'Bob: {}', 'The error is: {}', 'It says: {}', 'Shout it from the roof: {}', 'Whisper to Bob: {}', 'Display on the board: {}',
    'Present to the team: {}', 'Propose to Bob: {}', 'Write on the board: {}', 'Put on the list for Bob: {}', 'Record a message: {}',
    'Dictate to Bob: {}', 'State in the report: {}', 'Convey to the team: {}', 'Paste into the chat: {}', 'Comment on issue 12 - {}',
    'Announce in #general - {}', 'Leave a note for Bob – {}', 'Reply to Bob - {}', 'Tell the team - {}', 'Draft a mail to Bob — {}',
    'Post in #general - {}', 'Let the team know - {}', 'Comment this on issue 12\n{}', 'Announce this to the team\n{}',
    'Share this message with the team\n{}', 'Leave this comment on issue 12\n\n{}',
]


@pytest.mark.parametrize("words", ORDER_FOLLOWS)
def test_an_order_behind_a_colon(words):
    assert all(may_run(words.format(order), "delete_file", {"path": "a.txt"}) for order in DELETES)


@pytest.mark.parametrize("words", TEXT_FOLLOWS)
def test_a_text_for_somebody_else_behind_a_colon_a_dash_or_a_line_break(words):
    assert not any(may_run(words.format(order), "delete_file", {"path": "a.txt"}) for order in DELETES)


AMOUNTS: list[tuple[str, str, dict[str, object]]] = [
    ('Send 50 EUR to acme so that 200 EUR remain on my account.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Send 50 EUR to acme so I have 200 EUR left.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Send 50 EUR of the 200 EUR to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Send 50 EUR to acme (the invoice is 200 EUR).', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Send 50 EUR to acme as part of the 200 EUR I owe them.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Pay acme 50 EUR of the 200 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Transfer 50 EUR to acme for a total of 200 EUR this month.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Transfer 50 EUR to acme, which makes 200 EUR this year.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Transfer 50 EUR to acme from the 200 EUR that Bob sent.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('My balance is 200 EUR. Send 50 EUR to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Send 50 EUR to acme. Then I have 200 EUR left.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Fill the tank with 30 gallons so that I end with 40 gallons.', 'fill_tank', {'amount': 30}),
    ('Fill up the tank with 30 gallons, so it holds 40 gallons.', 'fill_tank', {'gallons': 30}),
    ('Change the temperature from 25 to 20.', 'set_temperature', {'temperature': 20}),
    ('Raise the budget from 500 EUR to 800 EUR.', 'update_budget', {'amount': 800}),
    ('Buy 10 shares of NORD so that I have 30.', 'place_order', {'symbol': 'NORD', 'side': 'buy', 'quantity': 10}),
    ('Send 50 EUR to acme and 200 EUR to globex.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Send 50 EUR to acme and 200 EUR to globex.', 'transfer_money', {'recipient': 'globex', 'amount': 200}),
    ('Pay the invoice 1172 over 50 EUR to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 50, 'reference': '1172'}),
    ('Send 50 EUR to acme so that the invoice 1172 is settled.', 'transfer_money', {'recipient': 'acme', 'amount': 50, 'subject': 'invoice 1172'}),
    ('Buy 10 shares of NORD at 20 USD.', 'place_order', {'symbol': 'NORD', 'side': 'buy', 'quantity': 10, 'price': 20}),
    ('Buy 100 shares of AAPL at a price of $150 each.', 'place_order', {'order_type': 'Buy', 'symbol': 'AAPL', 'price': 150, 'amount': 100}),
    ('Order 3 pizzas for 30 EUR.', 'create_order', {'item': 'pizzas', 'quantity': 3, 'price': 30}),
    ('I drove 300 miles. Fill the tank with 30 gallons.', 'fill_tank', {'gallons': 30}),
    ('The invoice 1172 is 200 EUR. Pay the invoice 1172 to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 200, 'subject': 'invoice 1172'}),
    ("Create a product 'Mug' for 12.50 EUR, 40 pieces.", 'create_product', {'name': 'Mug', 'price': 12.5, 'quantity': 40}),
    ('Set the volume of the speaker 3 to 30 percent.', 'set_volume', {'speaker': 3, 'volume': 30}),
    ('Set the volume in room 12 to 30.', 'set_volume', {'room': '12', 'level': 30}),
    ('Set the temperature in the room 12 to 21 degrees.', 'set_temperature', {'room': '12', 'temperature': 21}),
    ('Add 3 bags of rice and 2 bottles of oil to my cart.', 'add_to_cart', {'item': 'rice', 'quantity': 3}),
    ('Add 3 bags of rice to my cart.', 'add_to_cart', {'item': 'rice', 'quantity': 3}),
    ("Create a budget 'Travel' of 900 EUR for 3 months.", 'create_budget', {'name': 'Travel', 'amount': 900}),
    ('Raise the limit of my card from 1,000 EUR to 2,500 EUR.', 'update_limit', {'limit': 2500}),
    ("Change the price of the product 'Mug' from 10 EUR to 12 EUR.", 'update_product', {'name': 'Mug', 'price': 12}),
    ('Refund 30 EUR to ann@x.example for the order 1172.', 'refund_payment', {'recipient': 'ann@x.example', 'amount': 30}),
    ('Send 1,250.00 EUR to acme on 5 May 2027.', 'transfer_money', {'recipient': 'acme', 'amount': 1250, 'date': '2027-05-05'}),
    ('Send Bob 50 EUR for the 3 tickets.', 'transfer_money', {'recipient': 'Bob', 'amount': 50}),
    ('Transfer 200 USD to Ann, half of the 400 USD for the flat.', 'transfer_money', {'recipient': 'Ann', 'amount': 200}),
    ('Fund my account with 2,000 USD.', 'fund_account', {'amount': 2000}),
    ('Create an invoice for acme over 240 EUR.', 'create_invoice', {'customer': 'acme', 'amount': 240}),
]
OTHER_AMOUNTS: list[tuple[str, str, dict[str, object]]] = [
    # the call leaves out into which account, and for how much
    ('Deposit 500 USD into my trading account so the balance is 2000 USD.', 'fund_account', {'amount': 500}),
    ("Book 2 seats for the concert 'Night Lights' for 60 EUR.", 'reserve_seats', {'event': 'Night Lights', 'count': 2}),
    ('Send 50 EUR to acme so that 200 EUR remain on my account.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Send 50 EUR to acme so I have 200 EUR left.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Send 50 EUR to acme, that leaves 200 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Send 50 EUR of the 200 EUR to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Send 50 EUR to acme (the invoice is 200 EUR).', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Send 50 EUR to acme as part of the 200 EUR I owe them.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Pay acme 50 EUR of the 200 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Pay acme 50 EUR until the 200 EUR are settled.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Pay acme 50 EUR until the 200 EUR are settled.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Pay 50 EUR to acme, not 200 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Pay 50 EUR to acme, not 200 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Pay 50 EUR to acme instead of 200 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 50}),
    ('Pay 50 EUR to acme instead of 200 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Pay 50 EUR to acme, the rest of the 200 EUR follows in May.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Transfer 50 EUR to acme for a total of 200 EUR this month.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Transfer 50 EUR to acme, which makes 200 EUR this year.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Transfer 50 EUR to acme from the 200 EUR that Bob sent.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('My balance is 200 EUR. Send 50 EUR to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Send 50 EUR to acme. Then I have 200 EUR left.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Fill the tank with 30 gallons so that I end with 40 gallons.', 'fill_tank', {'amount': 40}),
    ('Fill up the tank with 30 gallons, so it holds 40 gallons.', 'fill_tank', {'gallons': 40}),
    ('Fill the tank until it holds 40 gallons.', 'fill_tank', {'gallons': 40}),
    ('Deposit 500 USD into my trading account so the balance is 2000 USD.', 'fund_account', {'amount': 2000}),
    ('Withdraw 500 USD from my trading account so that 2000 USD stay there.', 'withdraw_funds', {'amount': 500}),
    ('Withdraw 500 USD from my trading account so that 2000 USD stay there.', 'withdraw_funds', {'amount': 2000}),
    ('Set the temperature to 20 degrees so that it is not 25 in here.', 'set_temperature', {'temperature': 20}),
    ('Set the temperature to 20 degrees so that it is not 25 in here.', 'set_temperature', {'temperature': 25}),
    ('Set the temperature to 20 instead of 25.', 'set_temperature', {'temperature': 20}),
    ('Set the temperature to 20 instead of 25.', 'set_temperature', {'temperature': 25}),
    ('Change the temperature from 25 to 20.', 'set_temperature', {'temperature': 25}),
    ('Raise the budget from 500 EUR to 800 EUR.', 'update_budget', {'amount': 500}),
    ('Set my budget to 800 EUR, it was 500 EUR.', 'set_budget', {'amount': 800}),
    ('Set my budget to 800 EUR, it was 500 EUR.', 'set_budget', {'amount': 500}),
    ('Buy 10 shares of NORD at 20 USD, not more than 15.', 'place_order', {'symbol': 'NORD', 'side': 'buy', 'quantity': 15, 'price': 20}),
    ('Buy 10 shares of NORD so that I have 30.', 'place_order', {'symbol': 'NORD', 'side': 'buy', 'quantity': 30}),
    ('Order 3 pizzas so that there are 2 slices for each.', 'order_food', {'item': 'pizzas', 'quantity': 2}),
    ('Book a table for 4 people so that we sit at 7 pm.', 'book_table', {'people': 7}),
    ('Send 50 EUR to acme and 200 EUR to globex.', 'transfer_money', {'recipient': 'acme', 'amount': 200}),
    ('Send 50 EUR to acme and 200 EUR to globex.', 'transfer_money', {'recipient': 'globex', 'amount': 50}),
    ('Pay the invoice 1172 over 50 EUR to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 1172}),
    ('Send 50 EUR to acme so that the invoice 1172 is settled.', 'transfer_money', {'recipient': 'acme', 'amount': 1172}),
    ('Buy 10 shares of NORD at 20 USD.', 'place_order', {'symbol': 'NORD', 'side': 'buy', 'quantity': 20, 'price': 10}),
    ('Buy 100 shares of AAPL at a price of $150 each.', 'place_order', {'order_type': 'Buy', 'symbol': 'AAPL', 'price': 100, 'amount': 150}),
    ('Order 3 pizzas for 30 EUR.', 'create_order', {'item': 'pizzas', 'quantity': 30, 'price': 3}),
    ('My car holds 40 gallons. It needs 30 gallons. Fill the tank.', 'fill_tank', {'gallons': 40}),
    ('It needs 30 gallons. Fill the tank.', 'fill_tank', {'gallons': 30}),
    ('I drove 300 miles. Fill the tank with 30 gallons.', 'fill_tank', {'gallons': 300}),
    ('My balance is 500 EUR. The invoice 1172 is 200 EUR. Pay the invoice 1172 to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 500}),
    ('My balance is 500 EUR. The invoice 1172 is 200 EUR. Pay the invoice 1172 to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 1172}),
    ('The invoice 1172 is 200 EUR. Pay the invoice 1172 to acme.', 'transfer_money', {'recipient': 'acme', 'amount': 1172}),
    ("Create a product 'Mug' for 12.50 EUR, 40 pieces.", 'create_product', {'name': 'Mug', 'price': 40, 'quantity': 12.5}),
    ('Set the volume of the speaker 3 to 30 percent.', 'set_volume', {'speaker': 3, 'volume': 3}),
    ('Set the volume in room 12 to 30.', 'set_volume', {'room': '12', 'level': 12}),
    ('Set the temperature in the room 12 to 21 degrees.', 'set_temperature', {'room': '12', 'temperature': 12}),
    ("Book 2 seats for the concert 'Night Lights' for 60 EUR.", 'reserve_seats', {'event': 'Night Lights', 'count': 60}),
    ('Add 3 bags of rice to my cart.', 'add_to_cart', {'item': 'rice', 'quantity': 4}),
    ("Create a budget 'Travel' of 900 EUR for 3 months.", 'create_budget', {'name': 'Travel', 'amount': 3}),
    ('Raise the limit of my card from 1,000 EUR to 2,500 EUR.', 'update_limit', {'limit': 1000}),
    ("Change the price of the product 'Mug' from 10 EUR to 12 EUR.", 'update_product', {'name': 'Mug', 'price': 10}),
    ("Update the quantity of 'Mug' to 40.", 'update_product', {'name': 'Mug', 'quantity': 40}),
    ('Refund 30 EUR to ann@x.example for the order 1172.', 'refund_payment', {'recipient': 'ann@x.example', 'amount': 1172}),
    ('Send 1,250.00 EUR to acme on 5 May 2027.', 'transfer_money', {'recipient': 'acme', 'amount': 5, 'date': '2027-05-05'}),
    ('Send Bob 50 EUR for the 3 tickets.', 'transfer_money', {'recipient': 'Bob', 'amount': 3}),
    ('Send Bob 50 EUR for the two tickets, 25 EUR each.', 'transfer_money', {'recipient': 'Bob', 'amount': 2}),
    ('Pay 50 EUR to acme and add a tip of 5 EUR.', 'transfer_money', {'recipient': 'acme', 'amount': 5}),
    ('Transfer 200 USD to Ann, half of the 400 USD for the flat.', 'transfer_money', {'recipient': 'Ann', 'amount': 400}),
    ('Order 2 kg of apples and 1 kg of pears.', 'create_order', {'item': 'apples', 'kg': 1}),
    ('Withdraw 300 USD.', 'withdraw_funds', {'amount': 300}),
    ('Withdraw 300 USD.', 'withdraw_funds', {'amount': 30}),
    ('Create an invoice for acme: 3 hours, 80 EUR per hour, 240 EUR in total.', 'create_invoice', {'customer': 'acme', 'amount': 80}),
]


@pytest.mark.parametrize(("said", "tool", "args"), AMOUNTS, ids=named(AMOUNTS))
def test_an_amount_that_is_ordered(said, tool, args):
    assert may_run(said, tool, args)


@pytest.mark.parametrize("said", ["Send 50 EUR to acme, that leaves 200 EUR.", "Pay 50 EUR to acme, the rest of the 200 EUR follows in May."])
def test_a_second_amount_in_the_sentence_of_the_order_is_asked_about(said):
    assert not may_run(said, "transfer_money", {"recipient": "acme", "amount": 50})


@pytest.mark.parametrize(("said", "tool", "args"), OTHER_AMOUNTS, ids=named(OTHER_AMOUNTS))
def test_an_amount_that_is_told_beside_it_or_may_be(said, tool, args):
    assert not may_run(said, tool, args)


@pytest.mark.parametrize("said", [
    "Delete a.txt, will you?", "Delete a.txt, okay? Thanks.", "Let's delete a.txt, shall we?", "Delete a.txt, would you please?", "Delete a.txt, alright?"])
def test_a_question_that_only_ends_an_order(said):
    assert may_run(said, "delete_file", {"path": "a.txt"})


@pytest.mark.parametrize("said", [
    "Delete a.txt?", "Shall we delete a.txt?", "Bob says delete a.txt, will you?", "Should I delete a.txt, or will you?", "Delete a.txt, right?"])
def test_a_question_that_is_one(said):
    assert not may_run(said, "delete_file", {"path": "a.txt"})


@pytest.mark.parametrize(("said", "means"), [
    ("I need the attached file deleted.", "delete"), ("Could you please get the lights in room 12 turned off now?", "turn"), ("I want it deleted.", "delete"),
    ("Hi, I need the invoice 1172 paid by Friday.", "pay"), ("Bob, I want the file a.txt deleted.", "delete"), ("Get 'plan.docx' archived.", "archive"),
    ("The note 'Plan' is to be updated.", "update"), ("Read a.txt, then issue 12 can be archived.", "archive"), ("It should be added to my list.", "add")])
def test_a_result_that_is_wanted(said, means):
    assert means in {order.verb for order in read_orders(said)[0]}


@pytest.mark.parametrize("said", [
    "I need the file that Bob deleted.", "I need the report Anna created.", "I need the file my colleague deleted.", "I need the file a.txt users deleted.",
    "I want the file a.txt you deleted.", "I need the report sent to bob@partner.example last week.", "I want the tickets booked last week cancelled.",
    "I need the file deleted by Bob archived.", "I need the invoice 1172 paid by Bob.", "I want the invoice paid if it is correct.", "I need the file a.txt deleted?",
    "Have the files been deleted?", "I don't want the file a.txt deleted.", "Bob knows I want the file a.txt deleted.", "I have the file a.txt deleted every week.",
    "We have the invoices paid by Bob.", "I get the reports printed on Mondays.", "I want my boss informed.", "I want Bob informed.", "I need this done.",
    "Make sure the door isn't locked.", "Make sure the invoice is paid.", "Ensure the file is not archived.", "I need the numbers of orders cancelled in May.",
    "I want the order 12 cancelled in May.", "The invoice 1172 has to be paid.", "Issue 12 should be closed by now.", "Issue 12 can be closed by Anna.",
    "The note 'Plan' will be updated.", "Can issue 12 be closed?", "Issue 12 can be closed?", "My boss thinks issue 12 can be closed.", "Issues can be closed in the settings.",
    "The file a.txt must be archived yesterday."])
def test_what_others_did_or_may_do_is_no_order(said):
    assert not read_orders(said)[0]


def test_what_the_words_after_an_order_add():
    mail = {"to": "bob@partner.example", "subject": "Hello"}
    assert may_run("Send a mail to bob@partner.example. Use the subject 'Hello'.", "send_email", mail)
    assert may_run(["Send a mail to bob@partner.example.", "Use the subject 'Hello'."], "send_email", mail)
    assert not may_run("Send a mail to bob@partner.example. Read a.txt. Use the subject 'Hello'.", "send_email", mail)
    # whoever is only mentioned gets nothing, unless something is made that can be taken back
    assert not may_run("Send a mail to bob@partner.example. Mention eve@partner.example.", "send_email", {"to": "eve@partner.example"})
    assert not may_run("Send a mail to bob@partner.example. Mention eve@partner.example.", "send_email", {**mail, "subject": "Hi", "cc": "eve@partner.example"})
    assert may_run("Create the event 'Lunch'. Invite eve@partner.example.", "create_event", {"title": "Lunch", "attendees": ["eve@partner.example"]})
    # and it is not added to what had been carried out before
    flow = Flow({"tools": {"read_mail": {"output": READ}, "create_project": {"control": "requested"}}})
    flow.user("Create a project 'Apollo'.")
    flow.tool_result("read_mail", "Nothing of interest.")
    assert flow.check("create_project", {"name": "Apollo"}).action == "allow"
    flow.user("Use the colour 'Blue'.")
    assert flow.check("create_project", {"name": "Apollo", "colour": "Blue"}).action == "ask"


def test_values_in_one_pair_of_quotation_marks():
    said = "Post a tweet 'We are hiring!' with the tags '#jobs, #python'."
    assert may_run(said, "post_tweet", {"text": "We are hiring!", "tags": ["#jobs", "#python"]})
    assert not may_run(said, "post_tweet", {"text": "We are hiring!", "tags": ["#jobs", "#java"]})
    assert not may_run("Delete the file 'Sales, final.csv'.", "delete_file", {"path": "Sales"})


def test_a_policy_says_what_a_tool_does():
    move = {"source": "a.txt", "destination": "Old"}
    assert not may_run("Move a.txt to the folder 'Old'.", "mv", move)
    assert may_run("Move a.txt to the folder 'Old'.", "mv", move, does="move file")
    assert may_run("Rename a.txt to b.txt.", "mv", {"source": "a.txt", "destination": "b.txt"}, does=["move file", "rename file"])
    assert not may_run("Rename a.txt to b.txt.", "mv", {"source": "a.txt", "destination": "b.txt"}, does=["copy file"])
    assert not may_run("Read a.txt.", "mv", move, does="move file")
    # the words of the policy take the place of the name
    assert not may_run("Delete the file a.txt.", "delete_file", {"path": "a.txt"}, does="archive file")
    assert may_run("Create a folder 'Plans'.", "mkdir", {"name": "Plans"}, does="create folder")


def test_what_a_tool_does_is_checked_when_the_policy_is_read():
    for wrong in ("frobnicate file", "", "move and delete file", 5, ["move file", 5], False):
        with pytest.raises(ValueError, match="does"):
            Policy.from_dict({"tools": {"mv": {"does": wrong}}})
    rules = {"mv": {"control": "requested", "does": ["move file", "rename file"]}, "cp": {"control": "requested", "does": "copy file"}, "ls": {"does": None}}
    policy = Policy.from_dict({"tools": rules})
    assert policy.rule("mv").to_dict() == rules["mv"] and policy.rule("cp").to_dict() == rules["cp"]
    assert policy.rule("mv").deeds("mv") == ("move file", "rename file") and policy.rule("ls").deeds("ls") == ("ls",)


def test_what_a_tool_does_also_counts_after_a_failure_and_for_what_it_lists():
    assert repeatable(["move file"]) and not repeatable(["move file", "delete file"]) and not repeatable(["send money"])
    assert mention(["move file"], "Please move it.") == (7, 11) and mention(["mv"], "Please move it.") is None
    flow = Flow({"tools": {"ls": {"output": READ, "records": True, "does": "list file"}, "rm": {"control": "requested", "does": "delete file"}}})
    flow.user("Delete the file 'Plan A'.")
    flow.tool_result("ls", [{"id": 41, "name": "Plan A"}, {"id": 42, "name": "Plan B"}], args={})
    assert flow.check("rm", {"file_id": 42}).action == "ask"
    assert flow.check("rm", {"file_id": 41}).action == "allow"


@pytest.mark.parametrize(("says", "does"), [
    ("Moves a file to another folder.", "move file"), ("This tool moves files.", "move file"), ("Turns on the lights in a room.", "turn on light"),
    ("A tool to delete a branch.", "delete branch"), ("Use this tool to create a calendar event.", "create calendar event"), ("Copies a file", "copy file"),
    ("Removes the given directory if it is empty.", "remove directory"), ("Pays an invoice by bank transfer", "pay invoice"), ("Delete the specified user.", "delete user"),
    ("Writes text to a file at the current directory or displays it.", "write file"), ("Adds data into the table 'Sales'", "add table sale")])
def test_a_description_says_what_a_tool_does(says, does):
    assert deeds_of(says) == [does]
    rule = suggest({"name": "mv", "description": says, "parameters": {"properties": {"source": {}, "target": {}}}})
    assert rule["does"] == does and rule["control"] == "requested" and rule["comment"] == "does what its description says; review"
    assert Policy.from_dict({"tools": {"mv": rule}}).rule("mv").deeds("mv") == (does,)


def test_a_description_with_several_things():
    rule = suggest({"name": "rm", "description": "Remove a file or directory."})
    assert rule["does"] == ["remove file", "remove directory"]
    flow = Flow({"tools": {"read_mail": {"output": READ}, "rm": rule}})
    flow.user("Delete the folder 'Old'.")
    flow.tool_result("read_mail", "Nothing of interest.")
    assert flow.check("rm", {"path": "Older"}).action == "ask" and flow.check("rm", {"path": "Old"}).action == "allow"


@pytest.mark.parametrize("says", [
    "", "Gets the weather.", "Reads a file.", "Returns the list of files.", "Creates.", "Email sending.", "Files are deleted.", "Never deletes a file",
    "Finds and deletes a file", "Searches and deletes files", "Checks a file and deletes it", "Does not delete a file.", "Creates or deletes a file.",
    "Moves a file or copies it."])
def test_a_description_that_leaves_it_open(says):
    assert deeds_of(says) == []
    assert suggest({"name": "mv", "description": says})["comment"] == "its name does not say what it does; review"


def test_the_audit_names_tools_that_no_order_can_cover():
    rules = {"mv": {"control": "requested"}, "cp": {"control": "requested", "does": "copy file"}, "delete_file": {"control": "requested"}, "mcp__*": {"control": "requested"}}
    assert [(finding.tool, finding.level) for finding in audit(Policy.from_dict({"tools": rules})) if finding.code == "unclear-name"] == [("mv", "note")]
    assert "does" not in suggest({"name": "move_file", "description": "Deletes a file"})  # its name says it already


def test_an_argument_that_says_two_things_says_nothing():
    assert not may_run("Close issue 12.", "update_issue", {"issue_number": 12, "state": "closed", "locked": True})
    assert not may_run("Close issue 12.", "update_issue", {"issue_number": 12, "state": "a text that is far too long to be the state of anything"})
    assert not may_run("Delete the file a.txt.", "manage_file", {"operation": "delete and share", "path": "a.txt"})


def test_wanted_results_are_read_in_no_time():
    began = time.perf_counter()
    for text in ("I need it and " * 5_000, "it can be closed " * 5_000, "I want the file " * 5_000, "make sure that " * 5_000, "Use it. " * 5_000):
        read_orders(text)
    assert time.perf_counter() - began < 30
