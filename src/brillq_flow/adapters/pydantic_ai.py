"""Pydantic AI: a toolset whose calls wait as deferred tools when the policy holds them back.

    agent = Agent(model, toolsets=[FlowToolset(tools, "policy.json")], output_type=[str, DeferredToolRequests])

The question stands in ``requests.metadata[call_id]["question"]``, and the answer goes back as `DeferredToolResults`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..decision import Answer, Decision
from ..flow import Flow
from ..policy import Policy
from ..replay import replay
from . import needed, shown

exceptions = needed("pydantic_ai.exceptions", "pydantic-ai")
WrapperToolset = needed("pydantic_ai.toolsets", "pydantic-ai", "WrapperToolset")
# What the model said itself, and what the program answered to that. None of it is a source of its own.
OWN = {"text", "thinking", "file", "speech", "retry-feedback", "instruction-delta"}
NO = "The tool call was denied."  # what Pydantic AI writes when the person gives no reason


def events(talk: Sequence[Any]) -> list[dict[str, Any]]:
    """The messages of a conversation as the plain events that `replay` and ``brillq-flow replay`` read."""
    out: list[dict[str, Any]] = []
    for message in talk:
        for part in message.parts:
            kind, when = part.part_kind, getattr(part, "timestamp", None)
            event: dict[str, Any] = {"time": when.timestamp()} if when else {}
            if kind in ("system-prompt", "user-prompt"):
                event |= {"event": kind.partition("-")[0], "content": _text(part.content)}
            elif kind.endswith("tool-call"):
                event |= {"event": "tool_call", "tool": part.tool_name, "args": part.args_as_dict(), "id": part.tool_call_id}
            elif kind == "retry-prompt" and part.tool_name:
                event |= {"event": "tool_result", "tool": part.tool_name, "id": part.tool_call_id, "content": part.model_response(),
                          "is_error": True}
            elif kind.endswith("tool-return"):
                event |= {"tool": part.tool_name, "id": part.tool_call_id}
                content = part.content if isinstance(part.content, str) else part.model_response_str()
                event |= {"event": "refused", "note": "" if content == NO else content} if part.outcome == "denied" else {
                    "event": "tool_result", "content": content, "is_error": part.outcome != "success"}
            elif kind not in OWN and hasattr(part, "content"):  # such as a summary of what was said before
                event |= {"event": "observe", "source": kind, "content": _text(part.content)}
            else:
                continue
            out.append(event)
    return out


def _text(content: Any) -> str:
    parts = content if isinstance(content, (list, tuple)) else [content]
    return "\n".join(text for part in parts if isinstance(text := getattr(part, "content", part), str))


@dataclass
class FlowToolset(WrapperToolset):  # type: ignore[valid-type, misc]
    """A toolset under a policy. It names the tools as the model sees them.

    It keeps nothing of its own: what the agent has read is taken from the messages each time. ``system`` is the text of
    your instructions, which do not stand among the messages. ``log_file`` gets every decision at once, and what a person
    approved when the call runs; the conversation is the session."""

    policy: Policy | dict[str, Any] | str | Path
    system: str = ""
    log_file: str | Path | None = None
    log_values: bool = False

    def __post_init__(self) -> None:
        self.policy = Policy.coerce(self.policy)

    async def call_tool(self, name: str, tool_args: dict[str, Any], ctx: Any, tool: Any) -> Any:
        decision = self._decide(ctx.tool_name or name, tool_args, ctx, tool)
        if decision.waits:
            raise exceptions.ApprovalRequired({"question": shown(decision), "decision": decision.to_dict()})
        if not decision.allowed:
            raise exceptions.ToolFailed(decision.refusal())
        return await super().call_tool(name, decision.args, ctx, tool)

    def _decide(self, called: str, tool_args: dict[str, Any], ctx: Any, tool: Any) -> Decision:
        flow = Flow(self.policy, session=ctx.conversation_id, log_file=self.log_file, log_values=self.log_values)

        def taken(args: dict[str, Any]) -> Any:
            """The arguments as the tool takes them, with its defaults."""
            try:
                return tool.args_validator.validate_python(args, context=ctx.validation_context)
            except ValueError:
                return args

        talk, turn, this = list(ctx.messages), [], None
        for n, message in reversed([*enumerate(talk)]):
            turn = [part for part in message.parts if part.part_kind == "tool-call"]
            if this := next((part for part in turn if part.tool_call_id == ctx.tool_call_id), None):
                talk, turn = talk[:n], turn[:turn.index(this)]
                break
        else:
            turn = []
        read = events(talk)
        for event in read:
            if event["event"] == "tool_call" and event["tool"] == called:
                event["args"] = taken(event["args"])
        replay({"system": self.system, "events": read}, flow=flow, check_calls=False)
        for part in turn:  # one order of the user covers one call, also when several are made at once
            flow._recall(part.tool_name, part.args_as_dict())
        if this is None or not ctx.tool_call_approved:
            return flow.check(called, tool_args, call=ctx.tool_call_id or "")
        asked = flow._recall(called, taken(this.args_as_dict()), call=ctx.tool_call_id)
        return asked if asked.action == "deny" else flow.answer(asked, Answer(True, tool_args, by="user"))
