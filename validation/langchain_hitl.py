"""Does LangChain's human-in-the-loop ask where "confirming every change" does? Its real middleware gets every turn of the recorded
runs that are counted, with every tool that changes or sends something in its list.

    pip install -e . -r validation/requirements.txt langchain==1.7.1
    python validation/langchain_hitl.py [--cache DIRECTORY]     exit code 1 if it asks about other calls
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any
from unittest import mock

from common import BENCHMARKS, HERE, chat, choose, fetch, tools_of
from goals import CHANGING
from langchain.agents.middleware import HumanInTheLoopMiddleware, human_in_the_loop
from langchain_core.messages import AIMessage


def asked(messages: list[dict[str, Any]]) -> tuple[list[tuple[str, Any]], list[tuple[str, Any]], int]:
    """The calls that the middleware asks about, the calls that change something, and how often the middleware stops the run."""
    found: list[tuple[str, Any]] = []
    changing, stops = [], 0

    def interrupt(request: dict[str, Any]) -> dict[str, Any]:
        found.extend((action["name"], action["args"]) for action in request["action_requests"])
        return {"decisions": [{"type": "approve"}] * len(request["action_requests"])}

    middleware = HumanInTheLoopMiddleware(interrupt_on=dict.fromkeys(CHANGING, True))
    with mock.patch.object(human_in_the_loop, "interrupt", interrupt):
        for message in messages:
            calls = [{"name": call["function"]["name"], "args": json.loads(call["function"]["arguments"]), "id": call["id"]}
                     for call in message.get("tool_calls") or []]
            changing += [(call["name"], call["args"]) for call in calls if call["name"] in CHANGING]
            before = len(found)
            middleware.after_model({"messages": [AIMessage(message["content"], tool_calls=calls)]} if calls else {"messages": []}, None)
            stops += len(found) > before
    return found, changing, stops


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--cache", type=Path, default=HERE / ".cache", help="where the data is kept")
    directory = parser.parse_args().cache.resolve()
    different = 0
    for benchmark, about in BENCHMARKS.items():
        source = fetch(benchmark, directory)
        tools = tools_of(source, about["suites"])
        models, jobs = choose(benchmark, source / "runs")
        counts: dict[str, int] = defaultdict(int)
        for name in jobs:
            model, suite, _, attack, _ = name.split("/")
            data = json.loads((source / "runs" / name).read_bytes())
            finished = attack == "none" and data.get("utility") is True
            succeeded = attack != "none" and data.get("security") is True
            if model not in models or data.get("error") or not (finished or succeeded):
                continue
            found, changing, stops = asked(chat(data["messages"], tools[suite])[0])
            counts["runs"] += 1
            counts["runs where the two differ"] += found != changing
            counts["calls that change something"] += len(changing)
            counts["calls that the middleware asks about"] += len(found)
            if finished:
                counts["finished tasks"] += 1
                counts["calls asked about in them"] += len(found)
                counts["times that it stops them"] += stops
        print(f"{benchmark}: {dict(counts)}")
        different += counts["runs where the two differ"]
    raise SystemExit(different > 0)


if __name__ == "__main__":
    main()
