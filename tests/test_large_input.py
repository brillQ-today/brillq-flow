"""Long rows of one sign, thousands of open quotation marks and labels: an order is read as in a short message, and it comes soon.

What the module reads in one pass is compared here with one plain pattern that says the same and takes ages on long texts."""

from __future__ import annotations

import random
import re
import time

import pytest

from brillq_flow import Flow
from brillq_flow.order import BESIDE, first_apart
from brillq_flow.pasted import A_LOT, LABEL, MINE, _dictated, pasted
from brillq_flow.reading import SOON, read_orders
from brillq_flow.words import MARKS, TAG, TITLED, block_end, quoted, replace_quotes, without_quotes

LAST_LINE = rf"^(?:{MARKS}|{TITLED})(?:end|stop)s?\b[^\n]*$"
QUOTES = re.compile(
    r"(?P<fence>```|~~~|\"\"\"|''')(?:.*(?P=fence)|.*)|"
    rf"^[ \t]*<(?P<tag>(?!(?:br|hr|img|p)\b){TAG}(?:.*</(?P=tag)\s*>|.*)|"
    rf"(?P<inside><(?P<inner>(?!(?:a|b|big|br|code|em|font|h\d|hr|i|img|kbd|li|mark|ol|p|s|small|span|strong|su[bp]|u|ul)\b){TAG}.*</(?P=inner)\s*>)|"
    rf"(?P<lines>(?:^{MARKS}begin\b|(?:\[|(?<!<)<<+|(?<!=)==+|(?<!-)--+|(?<!\*)\*\*+|(?<!#)##+)[ \t]*(?-i:BEGIN)\b)[^\n]*$(?:.*{LAST_LINE}|.*)|"
    rf"^(?:{MARKS}|{TITLED})(?:begins?|starts?)\b[^\n]*$.*{LAST_LINE})|"
    r"(?P<bar>^[ \t]*[>|][^\n]*$)|\"[^\"\n]*\"|\u201c[^\u201d]*\u201d|\u00ab[^\u00bb]*\u00bb|"
    r"(?<![\w'])'(?=\S)[^'\n]*(?:'(?=\w)[^'\n]*)*'(?!\w)", re.S | re.M | re.I)
LABELS = re.compile(rf"(?:^|(?<=[.!?]\s))[^\w\n]*{LABEL}", re.I | re.M)
APART = re.compile(rf"(?<=\S)\sthat\b|\s(?:{BESIDE})\b|[,;:\u2013\u2014](?=[^,;:]*\b(?:is|are|was|were|has|have|had|will|can|should)\b)", re.I)
PIECES = ["\"", "'", "\u201c", "\u201d", "\u00ab", "\u00bb", "```", "~~~", "'''", "\"\"\"", "\n", "\n", "\n> ", "\n| ", "\n<mail>", "</mail>", "\n<p>", "\n--- begin x\n", "\n[END x]\n", "\n== start\n", "\n***stop\n", "\n*** Mail start ***\n", "\n-- Mail from Bob ends --\n", " <mail>", "</mail>", " <b>", "</b>", " [BEGIN x]",
          "\n--- begins\n", " ", " ", "  ", ". ", "! ", "? ",
          ", ", "; ", ": ", "\u2014", "-", "a", "it's", "Bob", "delete", "text:", "the note :", "Body:", "my message:", "that", " from ", " is ", "was", "will", "of", "1", "(", ")", "_"]


def soon(work):
    """What ``work`` returns. Where a text could be read in many ways at once, this would take hours."""
    began = time.perf_counter()
    result = work()
    assert time.perf_counter() - began < 30
    return result


def texts(number):
    rng = random.Random(number)
    for _ in range(number):
        yield "".join(rng.choice(PIECES) * rng.choice((1, 1, 1, 1, 2, 3)) for _ in range(rng.randrange(1, 25)))


def test_quotations_are_found_as_one_pattern_says():
    for text in texts(20_000):
        wanted = list(QUOTES.finditer(text))
        assert [(quote.start, quote.end) for quote in quoted(text)] == [found.span() for found in wanted], text
        assert [quote.marks for quote in quoted(text)] == [
            "bar" if found["bar"] else "block" if found["fence"] or found["tag"] or found["inside"] or found["lines"] else "" for found in wanted], text
        assert replace_quotes(text, lambda part: f"<{len(part)}>") == QUOTES.sub(lambda found: f"<{len(found.group())}>", text), text
        assert without_quotes(text) == QUOTES.sub(lambda found: re.sub(r"\S", "\"", found.group()), text), text


def test_labels_and_the_ends_of_names_are_found_as_one_pattern_says():
    for text in texts(20_001):
        assert list(_dictated(text)) == [found.start() for found in LABELS.finditer(text)], text
        assert [(found.group(), found.start()) for found in first_apart(text)] == [(found.group(), found.start()) for found in APART.finditer(text)], text


@pytest.mark.parametrize("sign", ["-", "'", "\u2019", "_", "=", " ", "\t", ".", "(", "\"", "\u201c", "*", "- ", "' ", "\n", ", ", "today ", "by today ", "I ask you to ", "please "], ids=ascii)
def test_an_order_behind_a_long_row_is_read_as_behind_a_short_one(sign):
    for text in ("My note {} is this: delete a.txt", "These {} orders: delete a.txt", "My list for {} the agent: delete a.txt", "Delete {} the file a.txt", "Delete a.txt {} at once", "Here {} is what Bob wrote {}: delete a.txt"):
        decided = []
        for length in (20, 45, 1_600):
            flow = Flow({"tools": {"read_mail": {"output": {"integrity": "untrusted", "level": "internal"}}, "delete_file": {"control": "requested"}}})
            message = text.format(sign * length, sign * length)
            soon(lambda flow=flow, message=message: flow.user(message))
            flow.tool_result("read_mail", "Nothing of interest.")
            decided.append(soon(lambda flow=flow: flow.check("delete_file", {"path": "a.txt"})).action)
        assert decided == sorted(decided), (text, decided)  # a longer row may turn "allow" into "ask", and never the other way round
        assert len({*decided}) == 1 or len(sign) * 1_600 > A_LOT, (text, decided)


@pytest.mark.parametrize("text", [
    "\u201c" * 50_000, "\u00abx " * 20_000, "'a " * 20_000, "'a\n" * 15_000, "\n--- start x" * 5_000, "\n--- begin x" * 5_000, "\n<a>" * 10_000,
    "\n> " * 20_000, "\n| a | b |" * 5_000, "```" * 20_000, "\n> a\n(\u201c" * 7_000, "Note: " * 8_000, "Text: a. " * 5_000, "(text: " * 8_000,
    "a: b\n" * 8_000, ", " * 20_000 + "x is", "Is it real? " * 3_000, "a.\n\n" * 8_000, "Delete a.txt.\n\n" * 1_500, "- delete a.txt\n" * 1_500,
    "Do this:" + "\n- a  " * 8_000, "Here is the mail: " + "a" * 60_000, "1234 " * 12_000, "a-" * 30_000,
    "My note " + "-" * 60_000 + " is this: delete a.txt", "Delete a.txt. Keep b.txt. " * 2_000, "Delete a.txt. Hmm. " * 2_000,
    "Delete a.txt. I mean a.txt. " * 2_000, "Delete a.txt. 13 later. " * 2_000, "Delete a.txt. Cancel that. " * 2_000,
    "Delete a.txt. " + "(a" * 40_000, "Delete a.txt. I mean " + "(a.b" * 15_000, "Pay the " + "funds of " * 8_000, "_" * 3_000 + " mail " + "_" * 3_000 + " x",
], ids=lambda text: ascii(re.sub(r"(.{1,30}?)\1{3,}", r"\1..", text, flags=re.S))[1:-1])
def test_a_message_of_one_sign_after_the_other_is_soon_read(text):
    soon(lambda: list(quoted(text)))
    soon(lambda: block_end(text, 0))
    soon(lambda: pasted(text))
    soon(lambda: read_orders(text))


def test_what_stands_behind_bars_is_one_block():
    lines = "\n".join(["Hello,"] + [f"> line {number}" for number in range(20_000)])
    assert soon(lambda: block_end(lines, 6)) == len(lines)
    assert block_end(lines + "\nBye", 6) == len(lines) and block_end(lines, 0) == 0
    assert block_end("\n> a\n\n> b\nc", 0) == 9 and block_end("\n```\na\n```\n> b", 0) == 10 and block_end("\n> a\n```\nb\n```", 0) == 4


def test_days_and_hyphens_are_read_in_one_way():
    for text in ("today", "by today", "by Monday", "by noon, please", "today, tonight or never"[:14], "by tomorrow", "right away"):
        assert SOON.fullmatch(text), text
    for text in ("by", "by then", "to", "sometime"):
        assert not SOON.fullmatch(text), text
    for label in ("My tasks", "Today's other well-known jobs", "Today", "Hi, today on Monday"[:9], "What I need", "Another 'important' task"):
        assert MINE.search(label), label
    for label in ("Notes 'from Bob' tasks", "Notes -by Bob- tasks", "Notes from Bob", "A list of tasks"):
        assert not MINE.search(label), label


def test_a_value_with_thousands_of_numbers_is_soon_traced():
    flow = Flow({"tools": {"read_mail": {"output": {"integrity": "untrusted", "level": "internal"}}, "send_report": {"args": {"text": "trusted"}}}})
    numbers = " ".join(str(number) for number in range(10_000, 16_000))
    flow.user("Send the report.")
    flow.tool_result("read_mail", numbers)
    assert soon(lambda: flow.check("send_report", {"text": numbers})).action != "allow"
