"""Policies: what each tool's results are labelled, where each tool sends data, and what its arguments
and the decision to call it must be trusted for."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, fields
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from .labels import LEVELS, Label, level_index, parse_label
from .request import says_what

AUDIENCES = {"user": "secret", "internal": "confidential", "external": "public", "public": "public"}
ACTIONS = ("allow", "ask", "deny")


def parse_json(text: str | bytes, where: object) -> Any:
    """The value of a JSON text from ``where``, in any Unicode encoding. An object in which a key is written twice is
    refused: which of the two counts depends on who reads the file, so a rule could vanish without a word."""
    def once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for key, value in pairs:
            if key in found:
                raise ValueError(f"{where}: the key {json.dumps(key)} is written twice in one object")
            found[key] = value
        return found

    return json.loads(text, object_pairs_hook=once)


def _object(value: Any, what: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{what} must be an object")
    return value


@dataclass
class Sink:
    """A tool that sends data somewhere. ``data`` lists the arguments that carry data ("*" for all);
    ``recipients`` names the argument, or the arguments, holding addresses or links, if any."""

    audience: str = "external"
    data: list[str] | str = "*"
    recipients: str | list[str] | None = None
    max_level: str | None = None
    data_mode: str = "provenance"

    def __post_init__(self) -> None:
        if self.audience not in AUDIENCES:
            raise ValueError(f"audience must be one of {', '.join(AUDIENCES)}")
        if self.max_level is not None:
            level_index(self.max_level)
        if self.data_mode not in ("provenance", "context"):
            raise ValueError("data_mode must be provenance or context")

        if isinstance(self.data, str) and self.data != "*":
            self.data = [self.data]
        for value in (self.data, self.recipients or []):
            if not isinstance(value, (str, list)) or not all(isinstance(name, str) for name in value):
                raise ValueError("data and recipients must be argument names")

    def data_args(self, args: dict[str, Any]) -> list[str]:
        return list(args) if "*" in self.data else [a for a in self.data if a in args]

    def recipient_args(self) -> list[str]:
        return [self.recipients] if isinstance(self.recipients, str) else list(self.recipients or [])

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
    args: dict[str, str] = field(default_factory=dict)  # argument -> "trusted", or "any" where "requested" need not look
    # "trusted": the decision to call may not follow untrusted input. "requested": it may, if the user asked for the call.
    control: str = "any"
    on_violation: str = "ask"  # or "deny"; "report": the call runs all the same, for what is private and can be undone
    records: bool = False  # it lists things as JSON, with ids that the system gave them
    does: str | list[str] = field(default_factory=list)  # "move file", where the name of the tool does not say it

    def __post_init__(self) -> None:
        self.does = [self.does] if isinstance(self.does, str) else self.does
        if not isinstance(self.does, list) or not all(isinstance(deed, str) for deed in self.does):
            raise ValueError(f"{self.name}: does must be a text such as \"move file\", or a list of them")
        for deed in self.does:
            if not says_what(deed):
                raise ValueError(f"{self.name}: does holds no verb that Flow knows, or two, in {deed!r}; write it like \"move file\" or \"send email\"")
        if self.control not in ("any", "requested", "trusted"):
            raise ValueError(f"{self.name}: control must be any, requested or trusted")
        if not isinstance(self.records, bool):
            raise ValueError(f"{self.name}: records must be true or false")
        if self.on_violation not in ("ask", "deny", "report"):
            raise ValueError(f"{self.name}: on_violation must be ask, deny or report")
        for arg, need in self.args.items():
            if need not in ("trusted", "any"):
                raise ValueError(f"{self.name}: argument {arg} must be trusted or any")

    def deeds(self, tool: str) -> tuple[str, ...]:
        """What the tool does, in words that an order of the user is compared with: those of the policy, or its name."""
        return tuple(self.does) or (tool,)

    def asked(self, args: dict[str, Any]) -> dict[str, Any]:
        """The arguments of a call that have to come from the user."""
        return {name: value for name, value in args.items() if self.args.get(name) != "any"}

    def free(self, args: dict[str, Any]) -> dict[str, Any]:
        """And those that may come from anywhere."""
        return {name: value for name, value in args.items() if self.args.get(name) == "any"}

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
        if self.records:
            out["records"] = True
        if self.does:
            out["does"] = self.does[0] if len(self.does) == 1 else list(self.does)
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
        if not recipient or re.search(r"\s", recipient) or recipient.count("@") > 1:
            return False  # not one address, so no pattern can vouch for it
        host = recipient.rpartition("@")[2]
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
        if not isinstance(data, dict):
            raise ValueError("a policy must be a JSON object")
        known = {"tools", "sources", "trusted_recipients", "unknown_tools", "unknown_output", "$schema", "comment"}
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown policy keys: {', '.join(sorted(unknown))}")
        tools = {}
        for name, spec in _object(data.get("tools"), "tools").items():
            spec = _object(spec, f"tool {name}")
            extra = set(spec) - {"output", "sink", "args", "control", "on_violation", "records", "does", "comment"}
            if extra:
                raise ValueError(f"tool {name}: unknown keys {', '.join(sorted(extra))}")
            sink = spec.get("sink")
            if sink is True:
                sink = {}
            elif sink is not None and sink is not False:
                sink = _object(sink, f"tool {name}: sink")
                extra = set(sink) - {f.name for f in fields(Sink)} - {"comment"}
                if extra:
                    raise ValueError(f"tool {name}: unknown sink keys {', '.join(sorted(extra))}")
                sink = {k: v for k, v in sink.items() if k != "comment"}
            tools[name] = ToolRule(
                name=name,
                output=parse_label(spec["output"]) if spec.get("output") is not None else None,
                sink=Sink(**sink) if isinstance(sink, dict) else None,
                args={k: str(v) for k, v in _object(spec.get("args"), f"tool {name}: args").items()},
                control=spec.get("control", "any"),
                on_violation=spec.get("on_violation", "ask"),
                records=spec.get("records", False),
                does=[] if spec.get("does") is None else spec["does"],
            )
        trusted = data.get("trusted_recipients") or []
        if isinstance(trusted, str):
            trusted = [trusted]
        if not isinstance(trusted, list) or not all(isinstance(pattern, str) for pattern in trusted):
            raise ValueError("trusted_recipients must be a list of patterns")
        policy = cls(tools=tools, trusted_recipients=list(trusted),
                     unknown_tools=data.get("unknown_tools", "ask"))
        for name, spec in _object(data.get("sources"), "sources").items():
            policy.sources[name] = parse_label(spec, default=policy.sources.get(name))
        if data.get("unknown_output") is not None:
            policy.unknown_output = parse_label(data["unknown_output"])
        return policy

    @classmethod
    def load(cls, path: str | Path) -> Policy:
        data = parse_json(Path(path).read_bytes(), path)
        try:
            return cls.from_dict(data)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from None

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
