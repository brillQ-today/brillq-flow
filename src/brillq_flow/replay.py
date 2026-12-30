"""Replay a recorded agent conversation against a policy: which tool calls it would allow, ask about or deny.

Reads OpenAI Chat Completions messages, OpenAI Responses items, Anthropic Messages (with an optional
system prompt), Claude Code transcripts and plain JSON lines events ({"event": "user" | "system" | "tool_call" | "tool_result", ...})."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .flow import Decision, Flow
from .policy import Policy
from .provenance import to_text


@dataclass
class Step:
    index: int
    tool: str
    args: dict[str, Any]
    decision: Decision


def _text(content: Any) -> str:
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


def _args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else {"input": value}
        except ValueError:
            return {"input": raw}
    return {}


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
        system = _text(data.get("system")) or None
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
    names: dict[str, str] = {}
    steps: list[Step] = []

    def call(tool: str, args: dict[str, Any], call_id: str | None) -> None:
        if call_id:
            names[call_id] = tool
        if check_calls:
            steps.append(Step(len(steps) + 1, tool, args, flow.check(tool, args)))

    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if isinstance(entry.get("message"), dict) and "role" in entry["message"]:  # Claude Code transcripts
            if entry.get("type") not in ("user", "assistant"):
                continue
            if entry["message"]["role"] == "user" and (entry.get("isCompactSummary") or entry.get("isMeta")):
                # Written by the model or the program, not by the user: only as trusted as what came before.
                flow.observe("summary" if entry.get("isCompactSummary") else "session note",
                             _text(entry["message"].get("content")), flow.context)
                continue
            entry = entry["message"]
        if "event" in entry:  # plain events
            kind = entry["event"]
            if kind in ("user", "system"):
                getattr(flow, kind)(entry.get("content", entry.get("text", "")))
            elif kind == "tool_call":
                call(str(entry.get("tool")), _args(entry.get("args")), entry.get("id"))
            elif kind == "tool_result":
                flow.tool_result(str(entry.get("tool") or names.get(entry.get("id", ""), "unknown")),
                                 entry.get("content", entry.get("result", "")))
            continue
        kind = entry.get("type")
        if isinstance(kind, str) and kind.endswith("_call_output"):  # OpenAI Responses
            flow.tool_result(names.get(entry.get("call_id", ""), "unknown"), _text(entry.get("output")))
            continue
        if isinstance(kind, str) and kind.endswith("_call"):
            tool = str(entry.get("name") or kind.removesuffix("_call"))
            given = next((entry[key] for key in ("arguments", "input", "action") if entry.get(key)), None)
            call(tool, _args(given), entry.get("call_id") or entry.get("id"))
            result = entry.get("output") or entry.get("results")  # tools that run at the provider
            if result:
                flow.tool_result(tool, _text(result))
            continue
        role = entry.get("role")
        content = entry.get("content")
        if role in ("system", "developer"):
            flow.system(_text(content))
        elif role in ("tool", "function"):  # OpenAI Chat Completions
            flow.tool_result(names.get(entry.get("tool_call_id", ""), entry.get("name") or "unknown"), _text(content))
        elif role == "user":
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":  # Anthropic
                        flow.tool_result(names.get(block.get("tool_use_id", ""), "unknown"), _text(block.get("content")))
                text = _text(content)
                if text.strip():
                    flow.user(text)
            else:
                flow.user(_text(content))
        elif role == "assistant":
            for tool_call in entry.get("tool_calls") or []:
                function = tool_call.get("function") or tool_call.get("custom") or {}
                call(str(function.get("name")), _args(function.get("arguments") or function.get("input")),
                     tool_call.get("id"))
            if isinstance(entry.get("function_call"), dict):
                call(str(entry["function_call"].get("name")), _args(entry["function_call"].get("arguments")), None)
            if isinstance(content, list):
                for block in content:
                    kind = str(block.get("type")) if isinstance(block, dict) else ""
                    if kind.endswith("tool_use"):  # also server_tool_use and mcp_tool_use
                        call(str(block.get("name")), _args(block.get("input")), block.get("id"))
                    elif kind.endswith("tool_result"):
                        flow.tool_result(names.get(block.get("tool_use_id", ""), "unknown"),
                                         _text(block.get("content")))
    return steps, flow


def summary(steps: list[Step]) -> dict[str, int]:
    counts = {"allow": 0, "ask": 0, "deny": 0}
    for step in steps:
        counts[step.decision.action] += 1
    return counts
