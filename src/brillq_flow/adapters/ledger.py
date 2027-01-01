"""brillQ Ledger: the question waits in the file of a Ledger, so the answer may come hours later and from another program.

    ledger = Ledger("ledger.db")
    flow = Flow("policy.json", approver=through(ledger), session="mail-42")

A person answers with ``ledger.approve`` or ``brillq-ledger approve``."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..decision import Answer, Decision, call_key
from . import shown


def through(ledger: Any, *, agent: str = "brillq-flow") -> Callable[[Decision], Answer]:
    """An approver that asks in a Ledger. Until somebody has answered, the call is refused.

    After a yes, exactly the same call runs once when the agent makes it again in the same session, so give the session a
    name of its own. After a no, it stays refused until the user writes something else."""

    def approver(decision: Decision) -> Answer:
        name, said = f"approve {decision.tool}", call_key("", {"said": decision.said})
        number = 0
        while True:  # an answer is used up by one call; the next one is a question of its own
            number += 1
            action = ledger.propose(name, {"args": decision.args, "question": shown(decision), "said": said}, agent=agent,
                                    key=call_key(decision.session, {"call": decision.key, "why": sorted(decision.reasons()),
                                                                    "number": number}))
            if action.status == "pending":
                raise TimeoutError
            if action.decided_by == "policy":
                raise ValueError(f"no person was asked: a rule of the ledger has {action.status} {name!r}")
            if action.status == "rejected" and action.args["said"] == said:
                return Answer(False, by=action.decided_by, note=action.reason or "")
            used: list[Any] = []
            if action.status == "approved":
                ledger.execute(action.id, used.append)  # when two ask at once, only one of them gets here
            if used:
                return Answer(True, by=action.decided_by)

    return approver
