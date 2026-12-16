"""Read a policy the way an attacker would: which untrusted inputs, confidential data and outbound tools
an agent has, and which paths between them the policy leaves open. Also writes starter policies."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .labels import level_index
from .policy import AUDIENCES, Policy

HIGH_IMPACT = re.compile(r"(delete|remove|drop|destroy|wipe|purge|pay|transfer|purchase|buy|order|refund|deploy|merge|"
                         r"release|exec|execute|shell|command|run|install|grant|revoke|invite)", re.I)
SEND = re.compile(r"(send|post|reply|forward|share|upload|publish|comment|tweet|notify|invite|webhook|email|message|"
                  r"dm|submit|push)", re.I)
WEB = re.compile(r"(fetch|browse|web|scrape|crawl|url|http|navigate|google|bing|search_web|web_search)", re.I)
PEOPLE = re.compile(r"(email|mail|inbox|message|chat|slack|teams|discord|comment|issue|ticket|pull|review|calendar|"
                    r"event|contact|thread|channel)", re.I)
DATA = re.compile(r"(file|document|doc|drive|sheet|database|db|sql|record|customer|crm|account|invoice|note|wiki|"
                  r"repo|code|secret|vault|config|table|query)", re.I)
READ = re.compile(r"(get|list|read|search|fetch|query|find|view|show|download|lookup|describe|browse|open|load)", re.I)
READ_FIRST = re.compile(r"^(get|list|read|search|fetch|query|find|view|show|download|lookup|describe|browse|open|load)",
                        re.I)
RECIPIENT_ARGS = ("to", "recipient", "recipients", "email", "address", "channel", "url", "webhook", "user", "users",
                  "cc", "bcc", "destination", "target", "repo", "endpoint")
URL_ARGS = ("url", "uri", "link", "href", "query", "q")


@dataclass
class AuditFinding:
    level: str  # risk, warning, note
    code: str
    message: str
    tool: str = ""

    def __str__(self) -> str:
        where = f"[{self.tool}] " if self.tool else ""
        return f"{self.level.upper():7} {self.code}: {where}{self.message}"

    def to_dict(self) -> dict[str, str]:
        return {"level": self.level, "code": self.code, "message": self.message, "tool": self.tool}


def audit(policy: Policy, tools: list[str] | None = None) -> list[AuditFinding]:
    findings: list[AuditFinding] = []
    rules = policy.tools
    untrusted = [n for n, r in rules.items() if r.output is not None and not r.output.trusted]
    confidential = [n for n, r in rules.items() if r.output is not None and level_index(r.output.level) >= 2]
    outbound = [n for n, r in rules.items() if r.sink is not None and r.sink.audience in ("public", "external")]
    if policy.unknown_tools != "deny" and not policy.unknown_output.trusted:
        untrusted.append("tools without a rule")
    if untrusted and confidential and outbound:
        findings.append(AuditFinding(
            "note", "lethal-trifecta",
            f"the agent can read untrusted content ({', '.join(untrusted[:4])}), confidential data "
            f"({', '.join(confidential[:4])}) and send data out ({', '.join(outbound[:4])}); the rules below are "
            "what keeps an injected instruction from moving that data out"))
    for name, rule in rules.items():
        sink = rule.sink
        if sink is not None and sink.audience in ("public", "external"):
            if sink.max_level and level_index(sink.max_level) >= 2:
                findings.append(AuditFinding("risk", "open-sink",
                                             f"accepts {sink.max_level} data although its audience is {sink.audience}",
                                             name))
            if sink.recipients and rule.args.get(sink.recipients) != "trusted" and rule.control != "trusted":
                if sink.audience == "external":
                    findings.append(AuditFinding(
                        "risk", "injectable-recipient",
                        f"an injected instruction can choose the recipient ({sink.recipients}); "
                        f"add \"args\": {{\"{sink.recipients}\": \"trusted\"}}", name))
                else:
                    findings.append(AuditFinding(
                        "note", "injectable-address",
                        f"an injected instruction can choose the address ({sink.recipients}), as browsing needs; "
                        "the data check is what keeps confidential data out of it", name))
            if sink.data_mode == "provenance" and confidential:
                findings.append(AuditFinding("note", "paraphrase",
                                             "only copied content is caught; data the model rewords passes. Use "
                                             "\"data_mode\": \"context\" or keep untrusted content in handles", name))
        if sink is None and HIGH_IMPACT.search(name) and rule.control != "trusted" \
                and not any(v == "trusted" for v in rule.args.values()):
            findings.append(AuditFinding("warning", "injectable-action",
                                         "a high-impact tool with no trusted control or argument rule; an injected "
                                         "instruction can trigger it", name))
        if rule.output is None and sink is None and not rule.args and rule.control == "any":
            findings.append(AuditFinding("note", "empty-rule",
                                         "the rule sets nothing; results get the unknown-output label", name))
    if policy.unknown_tools == "allow":
        findings.append(AuditFinding("risk", "unknown-allowed", "tools without a rule run without any check"))
    if policy.unknown_output.trusted:
        findings.append(AuditFinding("warning", "unknown-trusted", "results of tools without a rule count as trusted"))
    for source, label in policy.sources.items():
        if source not in ("user", "system") and label.trusted:
            findings.append(AuditFinding("note", "trusted-source", f"the source {source} is trusted", source))
    if tools:
        for tool in tools:
            if policy.rule(tool) is None:
                suggestion = suggest(tool)
                findings.append(AuditFinding("warning", "no-rule",
                                             f"no rule; suggested: {suggestion.get('comment', 'see brillq-flow init')}",
                                             tool))
    return findings


def _names(tool: str | dict[str, Any]) -> tuple[str, str, list[str]]:
    if isinstance(tool, dict):
        props = list((tool.get("inputSchema") or {}).get("properties") or {})
        return str(tool.get("name", "")), str(tool.get("description") or ""), props
    return str(tool), "", []


def suggest(tool: str | dict[str, Any]) -> dict[str, Any]:
    """A starting rule for a tool from its name, description and parameter names. Always review it."""
    name, description, props = _names(tool)
    words = f"{name} {description[:200]}"
    recipient = next((p for p in props if p.lower() in RECIPIENT_ARGS), None)
    url_arg = next((p for p in props if p.lower() in URL_ARGS), None)
    if SEND.search(name) and not READ_FIRST.match(name):
        rule: dict[str, Any] = {"output": {"integrity": "untrusted", "level": "internal"},
                                "sink": {"audience": "external", "data": "*"}}
        if recipient:
            rule["sink"]["recipients"] = recipient
            rule["args"] = {recipient: "trusted"}
        rule["comment"] = "sends data out"
        return rule
    if WEB.search(words) and READ.search(words + " fetch"):
        rule = {"output": {"integrity": "untrusted", "level": "public"},
                "sink": {"audience": "public", "data": [url_arg] if url_arg else "*"}}
        if url_arg:
            rule["sink"]["recipients"] = url_arg
        rule["comment"] = "reads the web; its requests also carry data out"
        return rule
    if HIGH_IMPACT.search(name):
        return {"output": {"integrity": "untrusted", "level": "internal"}, "control": "trusted",
                "comment": "high-impact action; only on decisions not influenced by untrusted data"}
    if READ.search(name) and (PEOPLE.search(words) or DATA.search(words)):
        return {"output": {"integrity": "untrusted", "level": "confidential"},
                "comment": "reads private data written by others"}
    if READ.search(name):
        return {"output": {"integrity": "untrusted", "level": "internal"}, "comment": "reads data"}
    return {"output": {"integrity": "untrusted", "level": "internal"}, "comment": "unclassified; review"}


def starter(tools: list[str | dict[str, Any]], trusted_recipients: list[str] | None = None) -> dict[str, Any]:
    """A starter policy for a list of tool names or MCP tool definitions."""
    return {
        "comment": "Starter policy from tool names. Review every rule before use.",
        "trusted_recipients": list(trusted_recipients or []),
        "unknown_tools": "ask",
        "unknown_output": {"integrity": "untrusted", "level": "internal"},
        "tools": {_names(t)[0]: suggest(t) for t in tools},
    }


CLAUDE_CODE: dict[str, Any] = {
    "comment": "Starter policy for Claude Code PreToolUse hooks. Review before use.",
    "trusted_recipients": [],
    "unknown_tools": "ask",
    "unknown_output": {"integrity": "untrusted", "level": "internal"},
    "tools": {
        "WebFetch": {"output": {"integrity": "untrusted", "level": "public"},
                     "sink": {"audience": "public", "data": ["url"], "recipients": "url"}},
        "WebSearch": {"output": {"integrity": "untrusted", "level": "public"},
                      "sink": {"audience": "public", "data": ["query"]}},
        "Read": {"output": {"integrity": "untrusted", "level": "confidential"}},
        "Grep": {"output": {"integrity": "untrusted", "level": "confidential"}},
        "Glob": {"output": {"integrity": "trusted", "level": "internal"}},
        "Bash": {"output": {"integrity": "untrusted", "level": "confidential"},
                 "sink": {"audience": "external", "data": ["command"], "recipients": "command"}},
        "Write": {"output": {"integrity": "trusted", "level": "internal"}},
        "Edit": {"output": {"integrity": "trusted", "level": "internal"}},
        "NotebookEdit": {"output": {"integrity": "trusted", "level": "internal"}},
        "TodoWrite": {"output": {"integrity": "trusted", "level": "internal"}},
        "Task": {"output": {"integrity": "untrusted", "level": "confidential"}},
        "Agent": {"output": {"integrity": "untrusted", "level": "confidential"}},
        "mcp__*": {"output": {"integrity": "untrusted", "level": "confidential"}},
    },
}

PRESETS = {"claude-code": CLAUDE_CODE}

__all__ = ["AUDIENCES", "CLAUDE_CODE", "PRESETS", "AuditFinding", "audit", "starter", "suggest"]
