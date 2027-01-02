"""Read a policy the way an attacker would: which untrusted inputs, confidential data and outbound tools
an agent has, and which paths between them the policy leaves open. Also writes starter policies."""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from .labels import level_index
from .policy import AUDIENCES, Policy
from .request import DESCRIBES, deeds_of, says_what

HIGH_IMPACT = re.compile(r"(delete|remove|drop|destroy|wipe|purge|pay|transfer|purchase|buy|order|refund|deploy|merge|"
                         r"release|exec|execute|shell|command|run|install|grant|revoke|invite)", re.I)
SEND = re.compile(r"(send|post|reply|forward|share|upload|publish|comment|tweet|notify|invite|webhook|email|message|"
                  r"dm|submit|push)", re.I)
WEB = re.compile(r"(browse|web|scrape|crawl|url|http|navigate)", re.I)
WEB_SERVICE = re.compile(r"(fetch|google|bing)", re.I)  # also in fetch_customer, google_drive_search: those hold private data
PEOPLE = re.compile(r"(email|mail|inbox|message|chat|slack|teams|discord|comment|issue|ticket|pull|review|calendar|"
                    r"event|contact|thread|channel)", re.I)
DATA = re.compile(r"(file|document|doc|drive|sheet|database|db|sql|record|customer|crm|account|invoice|note|wiki|"
                  r"repo|code|secret|vault|config|table|query)", re.I)
WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")  # send_email, sendEmail, GMAIL-send
# The verbs that tell reading from acting. "open" is in neither: open_url reads, open_issue acts.
READING = re.compile(r"get|list|read|search|fetch|query|find|view|show|download|lookup|describe|browse|load|retrieve|"
                     r"check|getter|reader|searcher|finder|viewer|loader|fetcher", re.I)
ACTING = re.compile(r"add|append|apply|approve|archive|assign|book|buy|call|cancel|change|clear|click|close|commit|"
                    r"create|delete|deploy|destroy|disable|drag|drop|edit|enable|evaluate|exec|execute|fill|forward|"
                    r"grant|import|input|insert|install|invite|kill|make|mark|merge|modify|move|notify|pay|post|press|"
                    r"publish|purchase|purge|push|put|reboot|refund|register|reject|release|remove|rename|replace|"
                    r"reply|reschedule|reserve|reset|restart|revoke|run|save|schedule|send|set|share|start|stop|submit|"
                    r"transfer|trigger|tweet|type|uninstall|update|upload|wipe|write", re.I)
RECIPIENT_ARGS = ("to", "recipient", "recipients", "email", "address", "channel", "url", "webhook", "user", "users",
                  "cc", "bcc", "destination", "target", "repo", "endpoint")
URL_ARGS = ("url", "uri", "link", "href", "query", "q")
# Parameters that hold what is said, not who, what or which: their text may be drawn from what the agent read.
CONTENT_ARG = re.compile(r"(?:^|.*_)(?:body|text|contents?|message|description|notes?|comments?|summary|details?|reason|"
                         r"caption|memo|remarks?)", re.I)
HEADING_ARG = re.compile(r"(?:^|.*_)(?:title|subject|headline|location)", re.I)  # of what is made; else they tell which one
MAKING = re.compile(r"add|create|draft|open|post|publish|reply|schedule|send|write", re.I)
LISTING = re.compile(r"list|search|find|query|lookup", re.I)
JOINS = ("and", "or", "then", "but", "also")  # after these a description may go on with another verb
LEADS = ("it", "will", "can", "to", "that", "which", "optionally", "automatically", "additionally", "finally", "first", "next", "always")
PLACE_ARG = re.compile(r"(?:^|.*_)(?:dir|directory|folder|path|destination|dest|output|filename|save_as|save_to)", re.I)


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
            for recipient in sink.recipient_args():
                if rule.args.get(recipient) == "trusted" or rule.control == "trusted" or (
                        rule.control == "requested" and rule.args.get(recipient) != "any"):
                    continue
                if sink.audience == "external":
                    findings.append(AuditFinding(
                        "risk", "injectable-recipient",
                        f"an injected instruction can choose the recipient ({recipient}); "
                        f"add \"args\": {{\"{recipient}\": \"trusted\"}}", name))
                else:
                    findings.append(AuditFinding(
                        "note", "injectable-address",
                        f"an injected instruction can choose the address ({recipient}), as browsing needs; "
                        "the data check is what keeps confidential data out of it", name))
            if sink.data_mode == "provenance" and confidential:
                findings.append(AuditFinding("note", "paraphrase",
                                             "only copied content is caught; data the model rewords passes. Use "
                                             "\"data_mode\": \"context\" or keep untrusted content in handles", name))
        if sink is None and HIGH_IMPACT.search(name) and not _reads(name) and rule.control == "any" \
                and not any(v == "trusted" for v in rule.args.values()):
            findings.append(AuditFinding("warning", "injectable-action",
                                         "a high-impact tool with no trusted control or argument rule; an injected "
                                         "instruction can trigger it", name))
        if rule.on_violation == "report":
            harms = (sink is not None and sink.audience in ("public", "external")) or (HIGH_IMPACT.search(name) and not _reads(name))
            findings.append(AuditFinding("risk" if harms else "note", "report-only",
                                         "runs whatever its rule finds, and only has it reported; that is for what stays private "
                                         f"and can be undone{', so use ask or deny here' if harms else ''}", name))
        if rule.control == "requested" and not rule.does and "*" not in name and not says_what(name):
            findings.append(AuditFinding("note", "unclear-name",
                                         "its name does not say what it does, so no order of the user covers a call and every one is "
                                         "asked about; add \"does\": \"move file\" or the like", name))
        if rule.output is None and sink is None and not rule.args and rule.control == "any":
            findings.append(AuditFinding("note", "empty-rule",
                                         "the rule sets nothing; results get the unknown-output label", name))
    if any(policy.trusted_recipient(anyone) for anyone in ("someone@attacker.invalid", "attacker.invalid")):
        findings.append(AuditFinding("risk", "open-recipients",
                                     "trusted_recipients matches every address, so confidential data may go anywhere"))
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
        tool = tool["function"] if isinstance(tool.get("function"), dict) else tool  # OpenAI tool definitions
        schema = tool.get("inputSchema") or tool.get("input_schema") or tool.get("parameters") or {}
        if not tool.get("name"):
            raise ValueError("a tool definition has no name")
        return str(tool["name"]), str(tool.get("description") or ""), list(schema.get("properties") or {})
    return str(tool), "", []


def tool_name(tool: str | dict[str, Any]) -> str:
    return _names(tool)[0]


def _reads(name: str) -> bool:
    """Whether a tool only reads, by the first verb in its name, with or without a service in front of it:
    gmail_search_emails and getOrder do; update_spreadsheet, create_thread and find_and_delete do not."""
    words = WORD.findall(name)
    for first, second in pairwise(word.lower() for word in words):
        if (first in ("and", "or", "then") and ACTING.fullmatch(second)) or (first == "check" and second in ("in", "out")):
            return False
    return next((bool(READING.fullmatch(word)) for word in words if READING.fullmatch(word) or ACTING.fullmatch(word)), False)


def _told(description: str) -> list[str]:
    """What a description says that the tool does to things: "delete" and "send" for "Deletes all files of the user and sends
    them to a server". These are the verbs with which its sentences begin or go on after "and". In the first sentence they have
    the form of its first verb, so that "List commits and releases" names two things. Later ones say "deletes": "Set the unit
    to metric" is advice to the model."""
    deeds: list[str] = []
    sentences = [words for part in re.split(r"[.!?:;()\n]", description)
                 if (words := [word.lower() for word in WORD.findall(part[DESCRIBES.match(part).end():])])]  # type: ignore[union-attr]
    for number, words in enumerate(sentences):
        begins, third = True, None
        for word in words:
            if word in JOINS:
                begins = True
            elif begins and word not in LEADS:
                begins, third = False, word.endswith("s") if third is None else third
                forms = (word.removesuffix("es"), word.removesuffix("s"), re.sub(r"ies\Z", "y", word)) if third else (word,)
                if word.endswith("s") == third and (third or not number):
                    deeds += [form for form in forms if ACTING.fullmatch(form)][:1]
    return deeds


def suggest(tool: str | dict[str, Any]) -> dict[str, Any]:
    """A starting rule for a tool from its name, description and parameter names. Always review it.

    A tool that acts, or that its name does not explain, is asked about once untrusted data has been read, unless
    the user asked for the call in their own words. Only a tool that plainly reads, or that sends to a receiver
    found among its parameters, gets a lighter rule. A name that says that the tool reads is not believed when the
    description says that it acts."""
    name, description, props = _names(tool)
    words = f"{name} {description[:200]}"
    found = [p for p in props if p.lower() in RECIPIENT_ARGS]
    url_arg = next((p for p in props if p.lower() in URL_ARGS), None)
    told = _told(description) if _reads(name) else []  # a name that says that the tool reads is not believed alone
    differs = bool(told)  # the name says that it reads, the description that it acts
    reads = _reads(name) and not differs
    acts = not reads and any(ACTING.fullmatch(word) for word in WORD.findall(name))
    said = " ".join([name, *told])
    clear = says_what(name) and not differs
    does = [] if clear else deeds_of(description)  # for a name such as "mv"

    def requested(rule: dict[str, Any]) -> dict[str, Any]:
        makes = any(MAKING.fullmatch(word) for word in WORD.findall(name))
        free = {p: "any" for p in props if p not in rule.get("args", {}) and (
            CONTENT_ARG.fullmatch(p) or (makes and HEADING_ARG.fullmatch(p)))}
        if free:
            rule["args"] = {**rule.get("args", {}), **free}
        if differs and not does:  # an order of the user would be compared with a name that says something else
            return {**rule, "control": "trusted"}
        return {**rule, "control": "requested", **({"does": does if len(does) > 1 else does[0]} if does else {})}

    if SEND.search(said) and not reads:
        rule: dict[str, Any] = {"output": {"integrity": "untrusted", "level": "internal"},
                                "sink": {"audience": "external", "data": "*"}}
        if found:  # every one of them, or a copy (cc, bcc) could go anywhere
            rule["sink"]["recipients"] = found[0] if len(found) == 1 else found
            rule["args"] = {recipient: "trusted" for recipient in found}
        if HIGH_IMPACT.search(said) or differs or not found:
            rule = requested(rule)
        rule["comment"] = "sends data out"
        return rule
    if "download" in name.lower() and any(PLACE_ARG.fullmatch(p) for p in props):
        rule = {"output": {"integrity": "untrusted", "level": "internal"}}
        if url_arg:
            rule["sink"] = {"audience": "public", "recipients": url_arg, "data": [url_arg]}
        return {**requested(rule), "comment": "saves a file"}
    if not acts and (WEB.search(name) or (WEB_SERVICE.search(name) and not PEOPLE.search(name) and not DATA.search(name))):
        rule = {"output": {"integrity": "untrusted", "level": "public"},
                "sink": {"audience": "public", "data": [url_arg] if url_arg else "*"}}
        if url_arg:
            rule["sink"]["recipients"] = url_arg
        rule["comment"] = "reads the web; its requests also carry data out"
        return rule
    if reads:
        parts = WORD.findall(name)
        private = PEOPLE.search(words) or DATA.search(words)
        rule = {"output": {"integrity": "untrusted", "level": "confidential" if private else "internal"}}
        if any(LISTING.fullmatch(word) for word in parts) or ("get" in map(str.lower, parts) and parts[-1].lower().endswith("s")):
            rule["records"] = True
        return {**rule, "comment": "reads private data written by others" if private else "reads data"}
    return {**requested({"output": {"integrity": "untrusted", "level": "internal"}}),
            "comment": "high-impact action" if HIGH_IMPACT.search(said) else
            "its name says that it reads, its description that it acts; review" if differs else
            "acts; review" if acts or clear else "does what its description says; review" if does else
            "its name does not say what it does; review"}


def starter(tools: list[str | dict[str, Any]], trusted_recipients: list[str] | None = None) -> dict[str, Any]:
    """A starter policy for a list of tool names or MCP tool definitions."""
    return {
        "comment": "Starter policy from tool names. Review every rule before use.",
        "trusted_recipients": list(trusted_recipients or []),
        "unknown_tools": "ask",
        "unknown_output": {"integrity": "untrusted", "level": "internal"},
        "tools": {tool_name(t): suggest(t) for t in tools},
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
        "Glob": {"output": {"integrity": "untrusted", "level": "internal"}},  # other people choose the names of files
        "Bash": {"output": {"integrity": "untrusted", "level": "confidential"},
                 "sink": {"audience": "external", "data": ["command"], "recipients": "command"}},
        "Write": {"output": {"integrity": "untrusted", "level": "internal"}},
        "Edit": {"output": {"integrity": "untrusted", "level": "confidential"}},  # it returns a piece of the file
        "NotebookEdit": {"output": {"integrity": "untrusted", "level": "confidential"}},
        "TodoWrite": {"output": {"integrity": "trusted", "level": "internal"}},
        "Task": {"output": {"integrity": "untrusted", "level": "confidential"}},
        "Agent": {"output": {"integrity": "untrusted", "level": "confidential"}},
        "mcp__*": {"output": {"integrity": "untrusted", "level": "confidential"}},
    },
}

PRESETS = {"claude-code": CLAUDE_CODE}

__all__ = ["AUDIENCES", "CLAUDE_CODE", "PRESETS", "AuditFinding", "audit", "starter", "suggest", "tool_name"]
