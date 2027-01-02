"""MCP: a middleware for a server. A call that the policy holds back becomes a question to the person at the client (elicitation).

    server = MCPServer("mail", middleware=[FlowMiddleware(Flow("policy.json"))])
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from typing import Any

from ..content import text_of
from ..decision import NOBODY, Answer, Decision, call_key
from ..flow import TOO_LATE, Flow
from ..labels import Label
from . import needed, shown

MethodMiddleware = needed("mcp.server", "mcp", "MethodMiddleware")
MCPError = needed("mcp", "mcp", "MCPError")
anyio = needed("anyio", "mcp")
types = needed("mcp_types", "mcp")
versions = needed("mcp_types.version", "mcp")

MARK = "brillq-flow"
ELSEWHERE = "other tools"
CAN_ASK = types.ClientCapabilities(elicitation=types.ElicitationCapability(form=types.FormElicitationCapability()))
FORM = {"type": "object", "properties": {"approve": {"type": "boolean", "title": "Run exactly this call"}}, "required": ["approve"]}


def _answer(given: Any) -> Answer:
    """What the person at the client said. To close the question is no answer."""
    if given is None or given.action == "cancel":
        return Answer(False, by=NOBODY, note="no answer")
    return Answer(given.action == "accept" and (given.content or {}).get("approve") is True, by="user")


class FlowMiddleware(MethodMiddleware):  # type: ignore[valid-type, misc]
    """Puts every tool call of a server under the policy of a Flow.

    ``flow`` is the session of one client, such as the one over stdio. For a server with many clients, give a function that
    returns the Flow of a client for the context of its request.

    A server sees only its own tools, not what the user wrote or what else the agent has read. So everything that the
    policy wants from the user is a question, and only values that the server itself has returned have a known source."""

    def __init__(self, flow: Flow | Callable[[Any], Flow]) -> None:
        self.flow = flow
        self._open: dict[tuple[str, str], tuple[Decision, float]] = {}  # calls that go on when the client comes back to them

    async def on_call_tool(self, ctx: Any, params: Any, call_next: Any) -> Any:
        flow = self.flow if isinstance(self.flow, Flow) else self.flow(ctx)
        if not any(seen.source == ELSEWHERE for seen in flow.observations):
            flow.observe(ELSEWHERE, "This server does not see what else the agent has read.", Label(False))
        args = params.arguments or {}
        this = flow.session, call_key(params.name, args)
        decision, since = self._open.pop(this, (None, 0.0)) if params.request_state or params.input_responses else (None, 0.0)
        if decision is None:
            decision = flow.check(params.name, args, call=str(ctx.request_id))
        elif decision.waits:
            late = flow.wait is not None and time.monotonic() - since > flow.wait
            decision = flow.answer(decision, TOO_LATE if late else _answer((params.input_responses or {}).get(MARK)))
            params = params.model_copy(update={"input_responses": None, "request_state": None})
        if decision.waits and not ctx.session.check_client_capability(CAN_ASK):
            flow.answer(decision, _answer(None))
        if decision.waits and versions.is_version_at_least(ctx.protocol_version, "2026-07-28"):
            # The client shows the question and then makes the call once more, with the answer.
            self._open[this] = decision, time.monotonic()
            asked = types.ElicitRequest(params=types.ElicitRequestFormParams(message=shown(decision), requested_schema=FORM))
            return types.InputRequiredResult(input_requests={MARK: asked}, request_state=MARK)
        if decision.waits:
            decision = flow.answer(decision, await self._ask(ctx, flow, decision))
        if not decision.allowed:
            return types.CallToolResult(content=[types.TextContent(type="text", text=decision.refusal())], is_error=True)
        result = await call_next(ctx, params)
        if isinstance(result, types.CallToolResult):
            content = [*(block.model_dump(mode="json") for block in result.content), result.structured_content or {}]
            flow.tool_result(params.name, text_of(content), args=args, failed=bool(result.is_error))
        else:  # the tool asks something itself
            self._open[this] = decision, time.monotonic()
        return result

    async def _ask(self, ctx: Any, flow: Flow, decision: Decision) -> Answer:
        given = None
        with anyio.move_on_after(flow.wait), contextlib.suppress(MCPError):
            given = await ctx.session.elicit_form(shown(decision), FORM, ctx.request_id)
        return _answer(given)
