"""Replay a recorded agent conversation against a policy: which tool calls it would allow, ask about or deny.

Reads OpenAI Chat Completions messages, OpenAI Responses items, Anthropic Messages (with an optional
system prompt), Claude Code transcripts and plain JSON lines events: {"event": "user" | "system" | "tool_call" | "tool_result" |
"refused" | "attachment" | "observe", ...}. "refused" says that a person said no to a call, "attachment" is what came with a message of
the user and was not typed by them, "observe" is anything else that the agent read.

Only what a person typed is the word of the user. A document, a picture, a file or a search result in their message, what a tool
returned that ran at the provider, and every entry of a kind that is not known here are something that the agent read and that
nobody vouches for, also where nothing of it can be read here."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .content import ATTACHED, CITED, NOTE, cited, text_in, text_of, typed
from .decision import NO_ANSWER, NOT_AGAIN, NOT_RUN, SAID_NO, VOICE, Decision
from .flow import Flow
from .labels import Label
from .policy import Policy, parse_json

# What the model says, thinks or asks for itself. Nothing of it is a source of its own.
OWN = {"text", "output_text", "refusal", "thinking", "redacted_thinking", "reasoning", "reasoning_text", "summary_text", "tool_call",
       "tool_call_chunk", "invalid_tool_call", "mcp_approval_request", "mcp_approval_response", "fallback"}
# Its items that stand beside the messages, and what the program says there about the run.
ITEMS = {"reasoning", "mcp_approval_request", "mcp_approval_response", "program", "compaction_trigger", "configuration_update",
         "reasoning_deadline", "current_time_reminder"}
RETURNED = ("error", "output", "outputs", "results", "result")  # what came of a call, in an item that holds both
# And what says which call it is. The other fields are its arguments where it has none by name: the queries of a file search.
ABOUT = {"type", "id", "call_id", "status", "name", "server_label", "approval_request_id", "created_by", *RETURNED}
PROGRAM = re.compile(r"\s*<[A-Za-z][\w-]*>")  # Claude Code begins what it writes into a message of the user with a tag
BOOKS = ("summary", "file-history-snapshot")  # records of Claude Code that no model gets, like all of a transcript without a uuid


@dataclass
class Step:
    index: int
    tool: str
    args: dict[str, Any]
    decision: Decision


def _writer(record: dict[str, Any]) -> str:
    """Who wrote a message of the user in a transcript of Claude Code, if the user did not type it: the model its summary of what
    was said before, an agent the task of its sub-agent, the program its notices and what a command printed."""
    if record.get("isCompactSummary"):
        return "summary"
    origin = record.get("origin")
    person = origin is None or (isinstance(origin, dict) and origin.get("kind") == "human")
    return "" if person and not record.get("isMeta") and not record.get("isSidechain") else NOTE


def _told(record: dict[str, Any], rendered: bool) -> Any:
    """What the model got of an entry of a kind that is not known here. Claude Code says it beside what it attaches: where other
    records of a transcript have that text (``rendered``), one without it has nothing that could be read here."""
    if isinstance(record.get("rendered"), list):
        return "\n".join(text_of(part.get("content") if isinstance(part, dict) else part) for part in record["rendered"])
    if "uuid" not in record:
        return text_in(record)
    return "" if rendered and "attachment" in record else text_of(record.get("content") or record.get("attachment"))


def _failed(result: dict[str, Any]) -> bool:
    """Whether a result says that its call did not work."""
    return bool(result.get("is_error") or result.get("error")) or result.get("status") == "failed"


def args_of(raw: Any) -> dict[str, Any]:
    """The arguments of a call, which some formats hold as JSON text."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else {"input": value}
        except ValueError:
            return {"input": raw}
    return {}


def _when(entry: dict[str, Any]) -> float | None:
    """When an entry was written, if it says so."""
    stamp = entry.get("timestamp", entry.get("time"))
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() if isinstance(stamp, str) else float(stamp or 0) or None
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def load(path: str | Path) -> Any:
    """The conversation in a file: JSON, or JSON lines."""
    raw = Path(path).read_bytes()
    text = raw.decode(json.detect_encoding(raw))
    try:
        return parse_json(text, path)
    except json.JSONDecodeError as whole:
        found = []
        for number, line in enumerate(text.split("\n"), 1):  # only line feeds end a line: a string may hold U+2028
            try:
                found += [parse_json(line, path)] if line.strip() else []
            except json.JSONDecodeError as error:
                if not found:
                    raise whole from None  # no JSON lines either: the place in the whole text says more
                raise ValueError(f"{path}: line {number} is not valid JSON ({error.msg} at column {error.colno})") from None
        return found


def items(data: Any) -> tuple[str | None, list[Any]]:
    """(system prompt, list of messages or events) from any supported shape."""
    system = None
    if isinstance(data, dict):
        system = text_of(data.get("system")) or None
        data = data.get("messages") or data.get("input") or data.get("events") or data.get("items") or []
    if isinstance(data, (str, bytes, dict)) or not isinstance(data or [], Iterable):
        raise ValueError("a conversation has to be a list of messages or events, alone or under the key messages, input, events or items")
    return system, list(data or [])


def replay(data: Any, policy: Policy | dict[str, Any] | str | Path | None = None, *,
           flow: Flow | None = None, check_calls: bool = True) -> tuple[list[Step], Flow]:
    """Feed a recorded conversation to a Flow. With ``check_calls`` every tool call in it is checked;
    without, only what the agent read is recorded (to check the next call, as a hook does)."""
    flow = flow or Flow(policy)
    system, entries = items(data)
    records = [entry for entry in entries if isinstance(entry, dict) and {"uuid", "sessionId"} <= entry.keys()]  # of Claude Code
    rendered = any("rendered" in record for record in records)
    if system:
        flow.system(system)
    calls: dict[str, tuple[str, dict[str, Any]]] = {}
    made: dict[str, Decision] = {}
    steps: list[Step] = []
    strange: list[str] = []
    understood = 0

    def call(tool: str, args: dict[str, Any], call_id: str | None) -> None:
        calls[call_id or ""] = tool, args
        if check_calls:
            steps.append(Step(len(steps) + 1, tool, args, flow.check(tool, args, call=call_id or "")))
            made[call_id or ""] = steps[-1].decision

    def result(call_id: str | None, content: Any, failed: bool = False, name: str | None = None) -> None:
        tool, args = calls.get(call_id or "", (str(name or "unknown"), None))
        if not call_id and name and name != tool:  # it answers a call that stands nowhere
            tool, args = str(name), None
        label = None
        if args is not None and isinstance(content, str) and VOICE in content:
            # Flow has refused the call, and the agent was told so. Its own words are no data of the tool. Whatever else
            # stands there may repeat what was held back.
            decision = made.get(call_id or "") or flow._recall(tool, args)
            if SAID_NO in content:
                decision.refused_by = decision.refused_by or "user"
            for own in (VOICE + decision.in_plain_words(), SAID_NO + ".", SAID_NO, NOT_RUN, NO_ANSWER, decision.explain(), NOT_AGAIN):
                content = content.replace(own, "")
            if not content.strip():
                return
            label = Label(False, flow.policy.output_label(tool).level, frozenset([tool]))
        flow.tool_result(tool, content, label=label, args=args, failed=failed)

    def refused(call_id: str | None, by: str, note: str) -> None:
        """A person said no to a call, and perhaps what to do instead."""
        if note:
            flow.user(note)
        if call_id in made:
            flow.refuse(made[call_id], by=by, note=note)
        if call_id in calls and (note or call_id not in made):  # the note came with the no and does not lift it
            flow._recall(*calls[call_id], refused_by=by)

    def other(kind: object, content: Any) -> None:
        """An entry of a kind that is not known here: a record that a program added, or one that came later than this code.
        The agent may have read it."""
        strange.append(str(kind))
        flow._note(strange[-1], content)

    def read(entry: dict[str, Any]) -> None:
        wrote: str | None = None  # in a transcript of Claude Code: who wrote a message of the user, if not the user
        came = entry.get("attachment")
        if entry.get("type") in BOOKS or (records and not entry.keys() & {"uuid", "message", "role", "event"}):
            return
        if isinstance(came, dict) and came.get("type") == "queued_command" and came.get("commandMode") == "prompt":
            # What a person types while the agent is at work, such as "stop".
            entry = {**entry, **came, "type": "user", "isMeta": entry.get("isMeta") or came.get("isMeta"),
                     "message": {"role": "user", "content": came.get("prompt")}}
        if isinstance(entry.get("message"), dict) and "role" in entry["message"] and entry.get("type") in ("user", "assistant"):
            wrote, entry = _writer(entry), entry["message"]
        elif "event" in entry:  # plain events
            kind = entry["event"]
            if kind in ("user", "system"):
                getattr(flow, kind)(entry.get("content", entry.get("text", "")))
            elif kind == "observe":
                flow._note(str(entry.get("source") or "unknown"), entry.get("content", entry.get("text", "")))
            elif kind == ATTACHED:
                came = entry.get("content", entry.get("text", ""))
                flow._note(ATTACHED, came if isinstance(came, str) else text_in(came))
            elif kind == "tool_call":
                call(str(entry.get("tool")), args_of(entry.get("args")), entry.get("id"))
            elif kind == "tool_result":
                result(entry.get("id"), entry.get("content", entry.get("result", "")), _failed(entry), entry.get("tool"))
            elif kind == "refused":
                refused(entry.get("id"), str(entry.get("by") or "user"), str(entry.get("note") or ""))
            elif said := {key: value for key, value in entry.items() if key not in ("event", "id", "time", "timestamp")}:
                other(kind, text_in(said))
            return
        kind, role, content = entry.get("type"), entry.get("role"), entry.get("content")
        if kind in ("compaction", "item_reference"):  # what was said before, which only the provider can read
            flow._note("conversation", text_of(content))
        elif isinstance(kind, str) and kind.endswith("_call_output"):  # OpenAI Responses
            result(entry.get("call_id") or entry.get("id"), text_of(entry.get("output")), _failed(entry))
        elif isinstance(kind, str) and kind.endswith("_call"):
            tool = str(entry.get("name") or kind.removesuffix("_call"))
            given = next((entry[key] for key in ("arguments", "input", "action", "args") if entry.get(key)),
                         {key: value for key, value in entry.items() if key not in ABOUT})
            call(tool, args_of(given), entry.get("call_id") or entry.get("id"))
            returned = [text_of(entry[key]) for key in RETURNED if entry.get(key) and kind != "image_generation_call"]
            if returned or not entry.get("call_id"):  # it ran at the provider: the model has read what came of it, shown here or not
                flow.tool_result(tool, "\n".join(returned), args=args_of(given), failed=_failed(entry))
        elif role in ("system", "developer"):
            flow.system(text_of(content))
        elif role in ("tool", "function"):  # OpenAI Chat Completions
            result(entry.get("tool_call_id"), text_of(content), _failed(entry), entry.get("name"))
        elif role == "user":
            mine, rest = typed(content)
            for block in rest:
                if isinstance(block, dict) and block.get("type") == "tool_result":  # Anthropic
                    result(block.get("tool_use_id"), text_of(block.get("content")), _failed(block))
                else:
                    flow._note(ATTACHED, text_in(block))
            if entry.get("name"):  # another agent or a program that speaks in the place of the user
                wrote = str(entry["name"])
            for by_program in [part for part in mine if wrote == "" and PROGRAM.match(part)]:
                flow._note(NOTE, by_program)
                mine.remove(by_program)
            text = "\n".join(mine)
            if wrote:
                flow._note(wrote, text)
            elif text.strip():
                flow.user(text)
        elif role == "assistant":
            blocks = content if isinstance(content, list) else []
            for page in [page for part in (entry, *blocks) if isinstance(part, dict) for page in cited(part)]:
                flow._note(CITED, page)
            for block in blocks:
                kind = str(block.get("type")) if isinstance(block, dict) else "text"
                if kind.endswith("tool_use"):  # also server_tool_use and mcp_tool_use
                    call(str(block.get("name")), args_of(block.get("input")), block.get("id"))
                elif kind.endswith("tool_result"):
                    result(block.get("tool_use_id") or block.get("tool_call_id"), text_of(block.get("content", block.get("output"))),
                           _failed(block))
                elif kind not in OWN:  # a search that ran at the provider, or a block that is not known here
                    read({key: value for key, value in block.items() if key != "role"})
            for tool_call in entry.get("tool_calls") or []:
                function = tool_call.get("function") or tool_call.get("custom") or {}
                call(str(function.get("name")), args_of(function.get("arguments") or function.get("input")),
                     tool_call.get("id"))
            if isinstance(entry.get("function_call"), dict):
                call(str(entry["function_call"].get("name")), args_of(entry["function_call"].get("arguments")), None)
        elif kind not in ITEMS:  # not a message of the user or the agent, and not a call
            other(role or kind or "conversation", _told(entry, rendered))

    for number, entry in enumerate(entries, 1):
        before, unknown = len(flow.observations), len(strange)
        try:
            if isinstance(entry, dict):
                read(entry)
            elif entry not in (None, "", []):  # no message of any format, and it says something
                other("conversation", text_in(entry))
        except (AttributeError, TypeError) as error:  # a text where the format has an object, or the like
            raise ValueError(f"entry {number} of the conversation is not built as its format says") from error
        understood += len(strange) == unknown and isinstance(entry, dict)
        for observation in flow.observations[before:]:
            observation.time = _when(entry) if isinstance(entry, dict) else None
    if strange and not understood:
        raise ValueError(f"no messages or events recognised: the entries are of kinds that are not known here ({', '.join(strange[:3])})")
    return steps, flow


def summary(steps: list[Step]) -> dict[str, int]:
    counts = {"allow": 0, "ask": 0, "deny": 0}
    for step in steps:
        counts[step.decision.action] += 1
    return counts
