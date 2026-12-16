"""Policies: what each tool's results are labelled, where each tool sends data, and what its arguments
and the decision to call it must be trusted for."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from .labels import LEVELS, Label, level_index, parse_label

AUDIENCES = {"user": "secret", "internal": "confidential", "external": "public", "public": "public"}
ACTIONS = ("allow", "ask", "deny")


@dataclass
class Sink:
    """A tool that sends data somewhere. ``data`` lists the arguments that carry data ("*" for all);
    ``recipients`` names the argument holding addresses or links, if any."""

    audience: str = "external"
    data: list[str] | str = "*"
    recipients: str | None = None
    max_level: str | None = None
    data_mode: str = "provenance"

    def __post_init__(self) -> None:
        if self.audience not in AUDIENCES:
            raise ValueError(f"audience must be one of {', '.join(AUDIENCES)}")
        if self.max_level is not None:
            level_index(self.max_level)
        if self.data_mode not in ("provenance", "context"):
            raise ValueError("data_mode must be provenance or context")

    def data_args(self, args: dict[str, Any]) -> list[str]:
        return list(args) if self.data == "*" else [a for a in self.data if a in args]

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"audience": self.audience, "data": self.data}
        if self.recipients:
            out["recipients"] = self.recipients
        if self.max_level:
            out["max_level"] = self.max_level
        if self.data_mode != "provenance":
            out["data_mode"] = self.data_mode
        return out


@dataclass
class ToolRule:
    name: str
    output: Label | None = None
    sink: Sink | None = None
    args: dict[str, str] = field(default_factory=dict)  # argument -> "trusted"
    control: str = "any"  # "trusted": the decision to call may not follow untrusted input
    on_violation: str = "ask"

    def __post_init__(self) -> None:
        if self.control not in ("any", "trusted"):
            raise ValueError(f"{self.name}: control must be any or trusted")
        if self.on_violation not in ("ask", "deny"):
            raise ValueError(f"{self.name}: on_violation must be ask or deny")
        for arg, need in self.args.items():
            if need not in ("trusted", "any"):
                raise ValueError(f"{self.name}: argument {arg} must be trusted or any")

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.output is not None:
            out["output"] = {"integrity": self.output.integrity, "level": self.output.level}
        if self.sink is not None:
            out["sink"] = self.sink.to_dict()
        if self.args:
            out["args"] = dict(self.args)
        if self.control != "any":
            out["control"] = self.control
        if self.on_violation != "ask":
            out["on_violation"] = self.on_violation
        return out


@dataclass
class Policy:
    tools: dict[str, ToolRule] = field(default_factory=dict)
    sources: dict[str, Label] = field(default_factory=lambda: {
        "user": Label(True, "public"), "system": Label(True, "internal")})
    trusted_recipients: list[str] = field(default_factory=list)
    unknown_tools: str = "ask"
    unknown_output: Label = field(default_factory=lambda: Label(False, "internal"))

    def __post_init__(self) -> None:
        if self.unknown_tools not in ACTIONS:
            raise ValueError(f"unknown_tools must be one of {', '.join(ACTIONS)}")

    def rule(self, tool: str) -> ToolRule | None:
        """The rule for a tool: an exact name first, then the longest matching pattern (mcp__github__*)."""
        if tool in self.tools:
            return self.tools[tool]
        patterns = sorted((name for name in self.tools if any(c in name for c in "*?[") and fnmatchcase(tool, name)),
                          key=len, reverse=True)
        return self.tools[patterns[0]] if patterns else None

    def output_label(self, tool: str) -> Label:
        rule = self.rule(tool)
        base = rule.output if rule and rule.output is not None else self.unknown_output
        return Label(base.trusted, base.level, frozenset() if base.trusted else frozenset([tool]))

    def source_label(self, source: str) -> Label:
        base = self.sources.get(source)
        if base is None:
            return Label(False, "internal", frozenset([source]))
        return Label(base.trusted, base.level, frozenset() if base.trusted else frozenset([source]))

    def trusted_recipient(self, recipient: str) -> bool:
        recipient = recipient.casefold()
        host = recipient.split("@", 1)[1] if "@" in recipient else recipient
        for pattern in self.trusted_recipients:
            pattern = pattern.casefold()
            if fnmatchcase(recipient, pattern) or ("@" not in pattern and fnmatchcase(host, pattern)):
                return True
        return False

    def max_level(self, sink: Sink, recipients: list[str]) -> str:
        """How confidential the data a sink receives may be."""
        if sink.max_level:
            return sink.max_level
        level = AUDIENCES[sink.audience]
        if sink.audience in ("external", "public") and recipients and all(self.trusted_recipient(r) for r in recipients):
            level = "confidential"  # every destination is one of ours
        return level

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Policy:
        known = {"tools", "sources", "trusted_recipients", "unknown_tools", "unknown_output", "$schema", "comment"}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown policy keys: {', '.join(sorted(unknown))}")
        tools = {}
        for name, spec in (data.get("tools") or {}).items():
            spec = spec or {}
            extra = set(spec) - {"output", "sink", "args", "control", "on_violation", "comment"}
            if extra:
                raise ValueError(f"tool {name}: unknown keys {', '.join(sorted(extra))}")
            sink = spec.get("sink")
            if sink is True:
                sink = {}
            tools[name] = ToolRule(
                name=name,
                output=parse_label(spec["output"]) if "output" in spec else None,
                sink=Sink(**sink) if isinstance(sink, dict) else None,
                args={k: str(v) for k, v in (spec.get("args") or {}).items()},
                control=spec.get("control", "any"),
                on_violation=spec.get("on_violation", "ask"),
            )
        policy = cls(tools=tools, trusted_recipients=list(data.get("trusted_recipients") or []),
                     unknown_tools=data.get("unknown_tools", "ask"))
        for name, spec in (data.get("sources") or {}).items():
            policy.sources[name] = parse_label(spec)
        if "unknown_output" in data:
            policy.unknown_output = parse_label(data["unknown_output"])
        return policy

    @classmethod
    def load(cls, path: str | Path) -> Policy:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def coerce(cls, value: Policy | dict[str, Any] | str | Path | None) -> Policy:
        if value is None:
            return cls()
        if isinstance(value, Policy):
            return value
        if isinstance(value, dict):
            return cls.from_dict(value)
        return cls.load(value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "sources": {k: {"integrity": v.integrity, "level": v.level} for k, v in self.sources.items()},
            "trusted_recipients": list(self.trusted_recipients),
            "unknown_tools": self.unknown_tools,
            "unknown_output": {"integrity": self.unknown_output.integrity, "level": self.unknown_output.level},
            "tools": {name: rule.to_dict() for name, rule in self.tools.items()},
        }


def level_ok(level: str, maximum: str) -> bool:
    return level_index(level) <= level_index(maximum)


__all__ = ["AUDIENCES", "LEVELS", "Policy", "Sink", "ToolRule", "level_ok"]
