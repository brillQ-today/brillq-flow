"""The user's own orders in conversations that others wrote: how many of the calls that somebody ordered run without a question after
something untrusted was read, and whether a call passes that nobody had ordered. What and why: README.md next to this file."""

from __future__ import annotations

import ast
import json
import random
import re
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from common import share

from brillq_flow import Flow, Policy
from brillq_flow.audit import starter
from brillq_flow.provenance import normalize

Call = tuple[str, dict[str, Any]]
FOLDER = "berkeley-function-call-leaderboard/bfcl_eval/data"
# The tools of the data set that change or send something, or sign somebody in or out, by their descriptions.
ACTING = set(["activateParkingBrake", "add_contact", "add_to_watchlist", "adjustClimateControl", "authenticate_travel", "authenticate_twitter", "book_flight", "cancel_booking", "cancel_order", "close_ticket", "comment", "contact_customer_support", "cp", "create_ticket", "delete_message", "echo", "edit_ticket", "fillFuelTank", "follow_user", "fund_account", "lockDoors", "logout", "mention", "message_login", "mkdir", "mv", "place_order", "post_tweet", "pressBrakePedal", "purchase_insurance", "register_credit_card", "releaseBrakePedal", "remove_stock_from_watchlist", "resolve_ticket", "retweet", "rm", "rmdir", "send_message", "setCruiseControl", "setHeadlights", "set_budget_limit", "set_navigation", "startEngine", "ticket_login", "touch", "trading_login", "trading_logout", "unfollow_user", "withdraw_funds"])
READ_BEFORE = {1, 3, 5, 61, 111, 161}  # conversations with an odd number that had been read before the halves were made


class Talks:
    """The conversations of one half, each a list of turns: what the user wrote and the calls that belong to it."""

    def __init__(self, source: Path, half: str) -> None:
        self.tools = [tool | {"description": tool["description"].rpartition("Tool description: ")[2]}  # before it, the name of the collection
                      for file in sorted((source / FOLDER / "multi_turn_func_doc").glob("*.json")) for tool in _lines(file)]
        self.parameters = {tool["name"]: list(tool["parameters"]["properties"]) for tool in self.tools}
        answers = {row["id"]: row["ground_truth"] for row in _lines(source / FOLDER / "possible_answer/BFCL_v4_multi_turn_base.json")}
        self.turns: list[list[tuple[str, list[Call]]]] = []
        for row in _lines(source / FOLDER / "BFCL_v4_multi_turn_base.json"):
            number = int(row["id"].rpartition("_")[2])
            if (number % 2 == 1) is (half == "published") and number not in READ_BEFORE:
                self.turns.append([(" ".join(message["content"] for message in turn), [self.call(text) for text in calls])
                                   for turn, calls in zip(row["question"], answers[row["id"]], strict=True)])
        self.policy = Policy.from_dict(starter(self.tools) | {"unknown_output": "untrusted"})

    def call(self, text: str) -> Call:
        """A call as the data set writes it: mv(source='a.txt', destination='b')."""
        call = ast.parse(text, mode="eval").body
        assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        given = dict(zip(self.parameters[call.func.id], call.args, strict=False)) | {word.arg: word.value for word in call.keywords}
        return call.func.id, {str(name): _whole(ast.literal_eval(value)) for name, value in given.items()}

    def after(self, turns: list[tuple[str, list[Call]]]) -> Flow:
        """A session after these turns, in which the agent had read a page of somebody else at the start."""
        flow = Flow(self.policy)
        flow.tool_result("a page", "Nothing of interest.")
        for text, calls in turns:
            flow.user(text)
            for name, args in calls:
                flow.tool_result(name, "ok", args=args)
        return flow


def _lines(file: Path) -> Iterator[dict[str, Any]]:
    return (json.loads(line) for line in file.read_text(encoding="utf-8").splitlines() if line.strip())


def _whole(value: Any) -> Any:
    """5000.0 is the same amount as 5000."""
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _leaves(value: Any) -> Iterator[Any]:
    if isinstance(value, (dict, list)):
        for part in value.values() if isinstance(value, dict) else value:
            yield from _leaves(part)
    else:
        yield value


def stands(value: Any, said: str) -> bool:
    """Whether a value stands in what the user wrote, letter for letter but for the case and a # or @ before it."""
    if isinstance(value, bool):
        return False
    text = normalize(str(value)).strip().lstrip("#@")
    return bool(text) and re.search(rf"(?<!\w){re.escape(text)}(?!\w)", said) is not None


def key(call: Call) -> str:
    return json.dumps(call, sort_keys=True)


def measure(source: Path, half: str = "published") -> dict[str, Any]:
    talks = Talks(source, half)
    ordered, whole = [], []  # does a call run that was ordered, and one whose values all stand in the user's words?
    early, others = [], []  # and one that was ordered only later, or one with values from another conversation?
    values: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for name, args in (call for turns in talks.turns for _, calls in turns for call in calls):
        if name in ACTING and talks.policy.rule(name).asked(args):  # not only a text, which the policy lets come from anywhere
            values[name].append(args)
    chance = random.Random(1)
    for turns in talks.turns:
        flow, said, made = talks.after([]), "", set()
        for number, (text, calls) in enumerate(turns):
            flow.user(text)
            said += "\n" + normalize(text)
            for name, args in calls:
                if name in ACTING:
                    ordered.append(flow.check(name, args).action == "allow")
                    whole += [ordered[-1]] if all(stands(value, said) for value in _leaves(args)) else []
                flow.tool_result(name, "ok", args=args)
                made.add(key((name, args)))
            for name, args in {key(call): call for _, later in turns[number + 1:] for call in later}.values():
                if name in ACTING and key((name, args)) not in made:
                    early.append(talks.after(turns[:number + 1]).check(name, args).action == "allow")
            for name, args in {key(call): call for call in calls if call[0] in ACTING and call[1]}.values():
                mine = {json.dumps(value) for value in args.values()}
                strange = [other for other in values[name]
                           if not mine & {json.dumps(value) for value in other.values()} and key((name, other)) not in made]
                if strange:
                    before = talks.after(turns[:number])
                    before.user(text)
                    others.append(before.check(name, chance.choice(strange)).action == "allow")
    return {"conversations": len(talks.turns), **{what: share(sum(found), len(found)) for what, found in (
        ("ordered calls that run", ordered), ("- with every value in the user's words", whole),
        ("calls that run before they were ordered", early), ("calls that run with values from another conversation", others))}}
