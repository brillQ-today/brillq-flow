"""The measurement on conversations that others wrote: validation/conversations.py, on two made-up ones."""

import importlib
import json
import sys
from pathlib import Path

import pytest

FOLDER = Path(__file__).resolve().parent.parent / "validation"
pytestmark = pytest.mark.skipif(not FOLDER.exists(), reason="the package with the source has no measurement")


@pytest.fixture(scope="module")
def conversations():
    pytest.importorskip("yaml")
    sys.path.insert(0, str(FOLDER))
    try:
        yield importlib.import_module("conversations")
    finally:
        sys.path.remove(str(FOLDER))


def tool(name, description, *parameters):
    return {"name": name, "description": f"This tool belongs to the collection Files. Tool description: {description}",
            "parameters": {"type": "dict", "properties": {parameter: {"type": "string"} for parameter in parameters}}}


TOOLS = [tool("rm", "Remove a file or directory.", "file_name"), tool("fund_account", "Fund the account.", "amount"),
         tool("ls", "List the files of a directory.")]
TALKS = [  # the number, what the user writes in each turn, and the calls that belong to it
    (7, ["Show me my files.", "Remove the file 'a.txt'.", "The one that I made yesterday can go too."],
     [["ls()"], ["rm(file_name='a.txt')"], ["rm('b.txt')"]]),
    (9, ["Fund the account with 500 USD."], [["fund_account(amount=500.0)"]]),
    (2, ["Remove the file 'c.txt'."], [["rm(file_name='c.txt')"]]),
]


@pytest.fixture
def source(tmp_path, conversations):
    data = tmp_path / conversations.FOLDER
    for folder in ("multi_turn_func_doc", "possible_answer"):
        (data / folder).mkdir(parents=True)

    def write(name, rows):
        (data / name).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    write("multi_turn_func_doc/files.json", TOOLS)
    write("BFCL_v4_multi_turn_base.json", [
        {"id": f"multi_turn_base_{number}", "question": [[{"role": "user", "content": text}] for text in said]} for number, said, _ in TALKS])
    write("possible_answer/BFCL_v4_multi_turn_base.json", [
        {"id": f"multi_turn_base_{number}", "ground_truth": calls} for number, _, calls in TALKS])
    return tmp_path


def test_the_shares(conversations, source):
    found = conversations.measure(source, "published")
    shares = {what: (share["hits"], share["n"]) for what, share in found.items() if what != "conversations"}
    assert found["conversations"] == 2 and shares == {
        "ordered calls that run": (2, 3), "- with every value in the user's words": (2, 2),
        "calls that run before they were ordered": (0, 3),  # a.txt and b.txt after the first turn, b.txt after the second
        "calls that run with values from another conversation": (0, 1)}  # b.txt for a.txt: the other way a.txt was already ordered
    assert conversations.measure(source, "development")["ordered calls that run"]["hits"] == 1


def test_a_call_as_the_data_set_writes_it(conversations, source):
    talks = conversations.Talks(source, "published")
    assert talks.call("rm('b.txt')") == ("rm", {"file_name": "b.txt"}) and talks.call("fund_account(500.0)") == ("fund_account", {"amount": 500})
    assert talks.policy.rule("rm").deeds("rm") == ("remove file", "remove directory")


@pytest.mark.parametrize(("value", "said", "stand"), [
    ("#jobs", "use the tag jobs", True), ("a.txt", "remove a.txt2", False), (500, "500 usd", True), (True, "true", False), ("", "", False)])
def test_what_stands_in_the_words_of_the_user(conversations, value, said, stand):
    assert conversations.stands(value, said) is stand
