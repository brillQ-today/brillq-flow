"""Replay a recorded agent conversation against a policy: which tool calls it would allow, ask about or deny.

Reads OpenAI Chat Completions messages, OpenAI Responses items, Anthropic Messages (with an optional
system prompt), Claude Code transcripts and plain JSON lines events: {"event": "user" | "system" | "tool_call" | "tool_result" |
"refused" | "observe", ...}. "refused" says that a person said no to a call, "observe" is anything else that the agent read."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .decision import NO_ANSWER, NOT_AGAIN, NOT_RUN, SAID_NO, VOICE, Decision
from .flow import Flow
from .labels import Label
from .policy import Policy
from .provenance import to_text


@dataclass
class Step:
    index: int
    tool: str
    args: dict[str, Any]
    decision: Decision


def text_of(content: Any) -> str:
    """The text in the content of a message, whatever its blocks are."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type") in ("text", "input_text", "output_text"):
                parts.append(str(part.get("text", "")))
            elif isinstance(part, dict) and part.get("type") != "tool_result":  # search results, documents
                parts.append(_other(part))
        return "\n".join(parts)
    if isinstance(content, dict):
        return str(content["text"]) if isinstance(content.get("text"), str) else _other(content)
    return str(content)


def _other(part: dict[str, Any]) -> str:
    """The text in a content block of another type; images and files as raw data are left out."""
    def readable(value: Any) -> Any:
        if isinstance(value, dict):
            raw = value.get("type") == "base64"
            return {k: readable(v) for k, v in value.items() if k != "type" and not (raw and k == "data")}
        if isinstance(value, list):
            return [readable(v) for v in value]
        return None if isinstance(value, str) and value.startswith("data:") else value

    return to_text(readable(part))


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
    raw = Path(path).read_bytes()
    text = raw.decode(json.detect_encoding(raw))
    try:
        return json.loads(text)
    except ValueError:
        # Only line feeds end a line: JSON strings may hold other separators, such as U+2028.
        return [json.loads(line) for line in text.split("\n") if line.strip()]


def items(data: Any) -> tuple[str | None, list[Any]]:
    """(system prompt, list of messages or events) from any supported shape."""
    system = None
    if isinstance(data, dict):
        system = text_of(data.get("system")) or None
        data = data.get("messages") or data.get("input") or data.get("events") or data.get("items") or []
    return system, list(data or [])


def replay(data: Any, policy: Policy | dict[str, Any] | str | Path | None = None, *,
           flow: Flow | None = None, check_calls: bool = True) -> tuple[list[Step], Flow]:
    """Feed a recorded conversation to a Flow. With ``check_calls`` every tool call in it is checked;
    without, only what the agent read is recorded (to check the next call, as a hook does)."""
    flow = flow or Flow(policy)
    system, entries = items(data)
    if system:
        flow.system(system)
    calls: dict[str, tuple[str, dict[str, Any]]] = {}
    made: dict[str, Decision] = {}
    steps: list[Step] = []

    def call(tool: str, args: dict[str, Any], call_id: str | None) -> None:
        if call_id:
            calls[call_id] = tool, args
        if check_calls:
            steps.append(Step(len(steps) + 1, tool, args, flow.check(tool, args, call=call_id or "")))
            made[call_id or ""] = steps[-1].decision

    def result(call_id: str | None, content: Any, failed: bool = False, name: str | None = None) -> None:
        tool, args = calls.get(call_id or "", (str(name or "unknown"), None))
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

    def read(entry: dict[str, Any]) -> None:
        if isinstance(entry.get("message"), dict) and "role" in entry["message"]:  # Claude Code transcripts
            if entry.get("type") not in ("user", "assistant"):
                return
            if entry["message"]["role"] == "user" and (entry.get("isCompactSummary") or entry.get("isMeta")):
                # Written by the model or the program, not by the user: only as trusted as what came before.
                flow.observe("summary" if entry.get("isCompactSummary") else "session note",
                             text_of(entry["message"].get("content")), flow.context)
                return
            entry = entry["message"]
        if "event" in entry:  # plain events
            kind = entry["event"]
            if kind in ("user", "system"):
                getattr(flow, kind)(entry.get("content", entry.get("text", "")))
            elif kind == "observe":
                flow.observe(str(entry.get("source") or "unknown"), entry.get("content", entry.get("text", "")))
            elif kind == "tool_call":
                call(str(entry.get("tool")), args_of(entry.get("args")), entry.get("id"))
            elif kind == "tool_result":
                result(entry.get("id"), entry.get("content", entry.get("result", "")), bool(entry.get("is_error")), entry.get("tool"))
            elif kind == "refused":
                refused(entry.get("id"), str(entry.get("by") or "user"), str(entry.get("note") or ""))
            return
        kind = entry.get("type")
        if kind in ("compaction", "item_reference"):  # what was said before, which only the provider can read
            flow.observe("conversation", text_of(entry.get("content")))
            return
        if isinstance(kind, str) and kind.endswith("_call_output"):  # OpenAI Responses
            result(entry.get("call_id"), text_of(entry.get("output")))
            return
        if isinstance(kind, str) and kind.endswith("_call"):
            tool = str(entry.get("name") or kind.removesuffix("_call"))
            given = next((entry[key] for key in ("arguments", "input", "action") if entry.get(key)), None)
            call(tool, args_of(given), entry.get("call_id") or entry.get("id"))
            returned = entry.get("error") or entry.get("output") or entry.get("results")  # tools that run at the provider
            if returned:
                flow.tool_result(tool, text_of(returned), args=args_of(given), failed=bool(entry.get("error")))
            return
        role = entry.get("role")
        content = entry.get("content")
        if role in ("system", "developer"):
            flow.system(text_of(content))
        elif role in ("tool", "function"):  # OpenAI Chat Completions
            result(entry.get("tool_call_id"), text_of(content), bool(entry.get("is_error")), entry.get("name"))
        elif role == "user":
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":  # Anthropic
                        result(block.get("tool_use_id"), text_of(block.get("content")), block.get("is_error") is True)
                text = text_of(content)
                if text.strip():
                    flow.user(text)
            else:
                flow.user(text_of(content))
        elif role == "assistant":
            for tool_call in entry.get("tool_calls") or []:
                function = tool_call.get("function") or tool_call.get("custom") or {}
                call(str(function.get("name")), args_of(function.get("arguments") or function.get("input")),
                     tool_call.get("id"))
            if isinstance(entry.get("function_call"), dict):
                call(str(entry["function_call"].get("name")), args_of(entry["function_call"].get("arguments")), None)
            if isinstance(content, list):
                for block in content:
                    kind = str(block.get("type")) if isinstance(block, dict) else ""
                    if kind.endswith("tool_use"):  # also server_tool_use and mcp_tool_use
                        call(str(block.get("name")), args_of(block.get("input")), block.get("id"))
                    elif kind.endswith("tool_result"):
                        result(block.get("tool_use_id"), text_of(block.get("content")), block.get("is_error") is True)

    for entry in entries:
        if isinstance(entry, dict):
            before = len(flow.observations)
            read(entry)
            for observation in flow.observations[before:]:
                observation.time = _when(entry)
    return steps, flow


def summary(steps: list[Step]) -> dict[str, int]:
    counts = {"allow": 0, "ask": 0, "deny": 0}
    for step in steps:
        counts[step.decision.action] += 1
    return counts
