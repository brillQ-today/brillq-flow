"""OpenAI Agents SDK: hooks that decide about the calls of each turn, and tools that wait for a person when they have to.

    flow = FlowHooks("policy.json")
    agent = Agent("Inbox", tools=[flow.guard(tool) for tool in tools])
    result = await Runner.run(agent, "What is new in my inbox?", hooks=flow)

Each of ``result.interruptions`` is a question. Show ``flow.question(item)``, then ``state.approve(item)`` or
``state.reject(item, rejection_message=flow.refuse(item))``."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary, WeakValueDictionary

from ..content import text_of
from ..decision import Decision
from ..flow import Flow
from ..policy import Policy
from ..replay import args_of, replay
from . import needed, shown

agents = needed("agents", "openai-agents")
RunHooks = needed("agents", "openai-agents", "RunHooks")


@dataclass(eq=False)
class _Run:
    """What a run has read so far, and what was decided about the calls of its last turn."""

    flow: Flow
    system: str = ""
    items: list[Any] = field(default_factory=list)
    made: dict[str, Decision] = field(default_factory=dict)
    asked: set[str] = field(default_factory=set)


def _returned(item: dict[str, Any]) -> bool:
    return str(item.get("type")).endswith("_call_output")


def _read(item: dict[str, Any]) -> dict[str, Any]:
    """A hand-off may fold the conversation into a message of the agent. That is what the agent has read, not what it says."""
    text = text_of(item.get("content")) if item.get("role") == "assistant" else ""
    return {"event": "observe", "source": "conversation", "content": text} \
        if agents.get_conversation_history_wrappers()[0] in text else item


class FlowHooks(RunHooks):  # type: ignore[valid-type, misc]
    """Goes to every run as ``hooks``; your tools go through ``guard``. One object serves any number of runs.

    A person says yes or no: the SDK has no way to change the arguments of a call. ``always_approve`` counts for the call
    that was shown; a later one that needs a person is refused. Flow reads what the model reads, so the conversation has to be
    in your hands: with ``conversation_id`` or ``previous_response_id`` the run ends with an error. The tools of
    ``mcp_servers`` and those that run at the provider do not go through ``guard``."""

    def __init__(self, policy: Policy | dict[str, Any] | str | Path, *, log_file: str | Path | None = None,
                 log_values: bool = False) -> None:
        self.policy = Policy.coerce(policy)
        self.log_file = log_file
        self.log_values = log_values
        self._tools: set[str] = set()
        self._runs: WeakKeyDictionary[Any, _Run] = WeakKeyDictionary()  # a run is known as long as its context lives
        self._calls: WeakValueDictionary[str, _Run] = WeakValueDictionary()

    def _flow(self, session: str | None = None) -> Flow:
        named = getattr(agents.get_current_trace(), "group_id", None)
        return Flow(self.policy, session=named or session, log_file=self.log_file, log_values=self.log_values)

    async def on_llm_start(self, context: Any, agent: Any, system_prompt: str | None, input_items: list[Any]) -> None:
        run = self._runs.setdefault(context, _Run(self._flow()))
        run.system = system_prompt or ""
        if input_items[:len(run.items)] == run.items:
            run.items = [*input_items]
        else:  # after a hand-off some of it may be missing, but it was read
            run.items += [item for item in input_items if item not in run.items]
        made = {item.get("call_id") for item in run.items if not _returned(item)}
        if any(_returned(item) and item.get("call_id") not in made for item in run.items):
            raise ValueError("Flow has to read the whole conversation, but it is kept at the provider: "
                             "use a session of the SDK, not conversation_id or previous_response_id")

    async def on_llm_end(self, context: Any, agent: Any, response: Any) -> None:
        if (run := self._runs.get(context)) is None:
            return
        run.flow = self._flow(run.flow.session)
        replay({"system": run.system, "input": [*map(_read, run.items)]}, flow=run.flow, check_calls=False)
        output = [item if isinstance(item, dict) else item.model_dump() for item in response.output]
        run.made = {}
        for item in output:  # what ran at the provider in this turn was read before the calls that stand after it
            mine = item.get("type") == "function_call" and item["name"] in self._tools
            steps, _ = replay([{"role": "assistant"}, item], flow=run.flow, check_calls=mine)
            run.made |= {step.decision.call: step.decision for step in steps}
        self._calls.update(dict.fromkeys(run.made, run))

    def _known(self, call: str, tool: str, args: Any) -> tuple[Flow, Decision, bool]:
        """What was decided about a call, and whether a person was asked. A question from before a restart is not known here:
        the SDK has kept it."""
        if run := self._calls.get(call):
            return run.flow, run.made[call], call in run.asked
        flow = self._flow()
        return flow, flow._recall(tool, args_of(args), call=call), True

    def guard(self, tool: Any) -> Any:
        """A copy of a function tool that runs only when the policy or a person allows the call."""
        self._tools.add(tool.name)

        async def needs_approval(context: Any, args: dict[str, Any], call: str) -> bool:
            run = self._calls.get(call)
            if run is None or run.made[call].waits:
                if run is not None:
                    run.asked.add(call)
                return True
            own = tool.needs_approval(context, args, call) if callable(tool.needs_approval) else tool.needs_approval
            return bool(await own if inspect.isawaitable(own) else own)

        async def invoke(context: Any, args: str) -> Any:
            call = context.tool_call_id
            flow, decision, asked = self._known(call, tool.name, args)
            yes = asked and context.is_tool_approved(tool.name, call)
            if yes and decision.action != "deny":
                flow.approve(decision)
            may = decision.allowed and (yes or call in self._calls)
            return await tool.on_invoke_tool(context, args) if may else decision.refusal()

        return replace(tool, needs_approval=needs_approval, on_invoke_tool=invoke)

    def question(self, item: Any) -> str:
        """What a person has to see before they answer: the call in plain words, then with its values."""
        call = item.raw_item.call_id
        if call not in self._calls:
            raise LookupError("nothing is known about this call: give these hooks to the run, and ask before you store its state")
        return shown(self._calls[call].made[call])

    def refuse(self, item: Any, note: str = "") -> str:
        """Record that a person said no. Returns what the agent is told; ``note`` is what the person wrote."""
        flow, decision, _ = self._known(item.raw_item.call_id, item.raw_item.name, item.raw_item.arguments)
        return flow.refuse(decision, note=note).refusal(note)
