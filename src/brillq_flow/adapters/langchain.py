"""LangChain and LangGraph: Flow asks where `HumanInTheLoopMiddleware` would, in the same format, but only about the calls that
the policy holds back. Whoever can answer that middleware can answer this one.

    agent = create_agent(model, tools, middleware=[flow_middleware("policy.json")], checkpointer=InMemorySaver())
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..content import text_of, typed
from ..decision import Answer, Decision
from ..flow import Flow
from ..policy import Policy
from ..replay import replay
from . import needed, shown

middleware = needed("langchain.agents.middleware", "langchain")
messages = needed("langchain_core.messages", "langchain")
config = needed("langgraph.config", "langchain")
types = needed("langgraph.types", "langchain")
ANSWERS = ["approve", "edit", "reject"]
MARK = "brillq_flow"  # on a message that stands for a call to which a person said no
LISTED = {"tool_use", "function_call", "tool_call", "tool_call_chunk", "invalid_tool_call"}  # the calls in `AIMessage.tool_calls`


def _at_the_provider(message: Any) -> list[dict[str, Any]]:
    """What the model read while it wrote a message: a search, a page or a file that was looked up at the provider. It stands in the
    content, beside the text and the calls of your own tools, or in what the provider adds to the message."""
    blocks = [*(message.content if isinstance(message.content, list) else ()), *(message.additional_kwargs.get("tool_outputs") or ())]
    rest = [block for block in blocks if isinstance(block, dict) and block.get("type") not in LISTED]
    about = {"annotations": message.additional_kwargs.get("annotations")}
    grounds = message.response_metadata.get("grounding_metadata")
    return [*([{"role": "assistant", "content": rest, **about}] if rest or about["annotations"] else ()),
            *([{"event": "attachment", "content": grounds}] if grounds else ())]


def events(talk: Sequence[Any]) -> list[dict[str, Any]]:
    """The messages of a conversation as the entries that `replay` and ``brillq-flow replay`` read.

    The word of the user is the text of a human message that bears no name and that no other middleware wrote. What comes
    with it, such as a file or a picture, and anything else that stands there as a human message, such as the summary of what
    was said before, is only something that the agent read."""
    out: list[dict[str, Any]] = []
    for message in talk:
        if isinstance(message, messages.AIMessage):
            out += _at_the_provider(message)
            out += [{"event": "tool_call", "tool": call["name"], "args": call["args"], "id": call["id"]} for call in message.tool_calls]
        elif isinstance(message, messages.ToolMessage):
            refused = message.additional_kwargs.get(MARK)
            out.append({"event": "refused", "id": message.tool_call_id, **refused} if refused else {
                "event": "tool_result", "tool": message.name, "id": message.tool_call_id, "content": text_of(message.content),
                "is_error": message.status == "error"})
        elif isinstance(message, messages.SystemMessage):
            out.append({"event": "system", "content": text_of(message.content)})
        elif isinstance(message, messages.HumanMessage) and not message.name and not message.additional_kwargs.get("lc_source"):
            said, rest = typed(message.content)
            out += [{"event": "attachment", "content": text_of([part])} for part in rest]
            if said or not rest:
                out.append({"event": "user", "content": "\n".join(said)})
        else:
            source = message.name or message.additional_kwargs.get("lc_source") or message.type
            # A name on a message does not make it the word of the user or of the developer.
            out.append({"event": "observe", "source": message.type if source in ("user", "system") else source,
                        "content": text_of(message.content)})
    return out


def _thread() -> str | None:
    try:
        return str(config.get_config()["configurable"]["thread_id"])
    except (RuntimeError, KeyError):  # outside a graph, or a graph without threads
        return None


def request(decisions: Sequence[Decision]) -> dict[str, Any]:
    """What a person is asked, as LangChain's `HITLRequest`."""
    return {"action_requests": [{"name": made.tool, "args": made.args, "description": shown(made)} for made in decisions],
            "review_configs": [{"action_name": made.tool, "allowed_decisions": ANSWERS} for made in decisions]}


def answers(response: Mapping[str, Any], decisions: Sequence[Decision]) -> list[Answer]:
    """What a person said, from LangChain's `HITLResponse`: one answer for every question, in the same order."""
    given = response["decisions"]
    if len(given) != len(decisions):
        raise ValueError(f"calls that wait for an answer: {len(decisions)}, answers that came: {len(given)}")
    return [_answer(answer, made) for answer, made in zip(given, decisions)]


def _answer(answer: Mapping[str, Any], decision: Decision) -> Answer:
    if answer["type"] == "approve":
        return Answer(True, by="user")
    if answer["type"] == "reject":
        return Answer(False, by="user", note=answer.get("message") or "")
    if answer["type"] != "edit":
        raise ValueError(f"an answer is one of {', '.join(ANSWERS)}, not {answer['type']!r}")
    action = answer["edited_action"]
    if action["name"] != decision.tool:
        raise ValueError(f"the question was about {decision.tool}; a call of {action['name']} is another question")
    return Answer(True, action["args"], by="user")


def ask(decision: Decision) -> Answer:
    """An approver for a graph of your own: ``Flow(policy, approver=ask)``. The node waits in an ``interrupt``. When it goes on,
    LangGraph runs it again from its start."""
    return answers(types.interrupt(request([decision])), [decision])[0]


def flow_middleware(policy: Policy | dict[str, Any] | str | Path, *, system: str = "", log_file: str | Path | None = None,
                    log_values: bool = False) -> Any:
    """A middleware for ``create_agent``: every tool call of a turn is decided, and the questions of the turn are one interrupt.

    It keeps nothing of its own. What the agent has read is taken from the messages each time, so a conversation goes on
    after a restart, and with any checkpointer. ``system`` is the system prompt, which does not stand among the messages.
    ``log_file`` gets the decisions of a turn once its questions are answered; the thread is the session."""
    rules = Policy.coerce(policy)

    def decide(state: Any, runtime: Any) -> dict[str, Any] | None:
        talk = state["messages"]
        last = max((n for n, message in enumerate(talk) if isinstance(message, messages.AIMessage)), default=None)
        if last is None or not talk[last].tool_calls:
            return None
        flow = Flow(rules, session=_thread(), log_file=log_file, log_values=log_values)
        flow._log_file = None  # LangGraph runs this once before the answers and once after them: written at the end, it stands there once
        replay({"system": system, "events": [*events(talk[:last]), *_at_the_provider(talk[last])]}, flow=flow, check_calls=False)
        return _review(flow, talk[last], log_file)

    return middleware.after_model(decide, name="FlowMiddleware")


def _review(flow: Flow, message: Any, log_file: str | Path | None) -> dict[str, Any] | None:
    made = [flow.check(call["name"], call["args"], call=call["id"] or "") for call in message.tool_calls]
    said = [""] * len(made)
    while waiting := [n for n, decision in enumerate(made) if decision.waits]:
        asked = [made[n] for n in waiting]
        for n, answer in zip(waiting, answers(types.interrupt(request(asked)), asked)):
            made[n], said[n] = flow.answer(made[n], answer), answer.note
    if log_file is not None:
        flow.save_log(log_file)
    calls = [{**call, "args": decision.args} for call, decision in zip(message.tool_calls, made)]
    if calls == message.tool_calls and all(decision.allowed for decision in made):
        return None
    return {"messages": [message.model_copy(update={"tool_calls": calls}), *(
        messages.ToolMessage(decision.refusal(note), name=call["name"], tool_call_id=call["id"], status="error", additional_kwargs={
            MARK: {"by": decision.refused_by, "note": note}} if decision.refused_by else {})
        for call, decision, note in zip(calls, made, said) if not decision.allowed)]}
