"""Command line: brillq-flow audit | init | replay | log | hook."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import textwrap
from pathlib import Path
from typing import Any

from . import __version__
from ._console import echo, one_line, report_option, run_cli, save_report
from .audit import PRESETS, audit, starter, tool_name
from .decision import VOICE, moment, visible
from .flow import Flow
from .log import read_log, records
from .policy import Policy, parse_json
from .replay import load, replay, summary

HELP = """Information-flow control for AI agents.

examples:
  brillq-flow init --tools tools.json > policy.json
  brillq-flow init --preset claude-code > .claude/flow-policy.json
  brillq-flow audit policy.json
  brillq-flow replay conversation.json --policy policy.json
  brillq-flow log decisions.jsonl
  brillq-flow hook --policy .claude/flow-policy.json     (Claude Code PreToolUse hook)
"""


def _count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _tool_list(path: str) -> list[Any]:
    data = parse_json(Path(path).read_bytes(), path)
    if isinstance(data, dict) and "result" in data:
        data = data["result"]
    if isinstance(data, dict):
        data = data.get("tools") or []
    if not isinstance(data, list):
        raise ValueError(f'{path}: the tools have to be a list, alone or under the key "tools"')
    if not data:
        raise ValueError(f"{path}: the list holds no tools")
    for number, tool in enumerate(data, 1):
        named = isinstance(tool, (str, dict))
        try:
            named = named and bool(tool_name(tool))
        except (ValueError, AttributeError, TypeError):
            named = False
        if not named:
            raise ValueError(f"{path}: tool {number} of the list has no name, or is not built as a tool definition")
    return data


def _audit(args: argparse.Namespace) -> int:
    policy = Policy.load(args.policy)
    names = None
    if args.tools:
        names = [tool_name(t) for t in _tool_list(args.tools)]
    findings = audit(policy, names)
    if args.json:
        echo(json.dumps([f.to_dict() for f in findings], indent=2))
    else:
        order = {"risk": 0, "warning": 1, "note": 2}
        for finding in sorted(findings, key=lambda f: (order[f.level], f.tool)):
            echo(one_line(finding))  # whatever the name of a tool holds
        risks = sum(f.level == "risk" for f in findings)
        warnings = sum(f.level == "warning" for f in findings)
        echo(f"\n{_count(len(policy.tools), 'rule')}, {_count(risks, 'risk')}, {_count(warnings, 'warning')}")
    return 1 if any(f.level == "risk" for f in findings) else 0


def _init(args: argparse.Namespace) -> int:
    if args.preset:
        policy: dict[str, Any] = json.loads(json.dumps(PRESETS[args.preset]))
        policy["trusted_recipients"] = list(args.trusted_recipient)
    else:
        tools: list[Any] = []
        if args.tools:
            tools += _tool_list(args.tools)
        if args.names:
            tools += [n.strip() for n in args.names.split(",") if n.strip()]
        if not tools:
            raise ValueError("give --tools, --names or --preset")
        policy = starter(tools, args.trusted_recipient)
    Policy.from_dict(policy)  # validate before printing
    echo(json.dumps(policy, indent=2, ensure_ascii=False))
    return 0


def _replay(args: argparse.Namespace) -> int:
    # The same conversation under the same policy is one session, however often it is looked at.
    session = hashlib.sha256(b"\0".join(Path(path).read_bytes() for path in (args.transcript, args.policy))).hexdigest()[:12]
    steps, flow = replay(load(args.transcript), flow=Flow(Policy.load(args.policy), session=session))
    if not steps and not flow.observations:
        raise ValueError(f"no messages or events recognised in {args.transcript}")
    counts = summary(steps)
    if args.json:
        echo(json.dumps({"summary": counts, "calls": [
            {"index": s.index, "tool": s.tool, **s.decision.to_dict(), "in_plain_words": s.decision.in_plain_words()} for s in steps]},
            indent=2, ensure_ascii=False))
    else:
        width = max([len(one_line(s.tool)) for s in steps] + [4])
        for step in steps:
            decision = step.decision
            mark = {"allow": "allow", "ask": "ASK", "deny": "DENY"}[decision.action]
            lines = []
            for violation in decision.violations:
                lines += textwrap.wrap(one_line(violation.message), 70, subsequent_indent="  ", break_on_hyphens=False,
                                       break_long_words=False)
                found = [f"  evidence: {', '.join(violation.evidence)}"] if violation.evidence else []
                found += [f"  {source.name}{f' ({source.place})' if source.place else ''}, number {source.number}: {source.quote}"
                          for source in decision.sources if (source.rule, source.argument) == (violation.policy, violation.argument)]
                for text in found if args.verbose else ():
                    lines += textwrap.wrap(one_line(text), 70, subsequent_indent="    ", break_on_hyphens=False, break_long_words=False)
            echo(f"#{step.index:<3} {one_line(step.tool):<{width}}  {mark:<5}  {lines[0] if lines else ''}".rstrip())
            for line in lines[1:]:
                echo(f"{'':<{width + 13}}{line}")
        echo(f"\n{_count(len(steps), 'tool call')}: {counts['allow']} allowed, {counts['ask']} to ask about, "
              f"{counts['deny']} denied")
    if args.report:
        from . import visual

        save_report(args.report, visual.draw(steps, flow), visual.report(steps, flow))
    if args.log and not (Path(args.log).exists() and any(record.get("session") == session for record in records(args.log))):
        flow.save_log(args.log)
    if args.fail_on == "never":
        return 0
    if counts["deny"] or (args.fail_on == "ask" and counts["ask"]):
        return 1
    return 0


def _log(args: argparse.Namespace) -> int:
    """One line for every record: when, in which session, about which decision, and what."""
    found = read_log(args.file)
    if found and all(record.get("event") == "unreadable" for record in found):
        raise ValueError(f"{args.file} is no log of decisions: none of its lines is a record")
    if args.json:
        echo(json.dumps(found, indent=2, ensure_ascii=False))
        return 0
    for record in found:
        if record.get("event") == "unreadable":
            echo(f"line {record['line']} is no record; the program was cut off while it wrote it")
            continue
        if record.get("event") == "decision":
            number, what = record.get("id"), f"{record.get('tool')}  {str(record.get('action')).upper()}"
            reasons = record.get("violations")
            given = [str(reason.get("message")) for reason in reasons if isinstance(reason, dict)] if isinstance(reasons, list) else []
            why = "; ".join(given) or record.get("because")
        else:
            number = record.get("decision") or record.get("call") or "-"
            what = {"approve": "approved", "refuse": "refused", "edit": "edited"}.get(str(record.get("event")), str(record.get("event")))
            what, why = f"{what} by {record['by']}" if record.get("by") else what, record.get("note")
        echo(visible(f"{moment(record.get('time')) or '-'}  {record.get('session', '-')}  {number}  {what}{f'  {why}' if why else ''}"))
    return 0


def _hook(args: argparse.Namespace) -> int:
    """Claude Code PreToolUse hook. Prints a decision only to restrict: an allowed call goes on to the
    normal permission checks unchanged."""
    flow = None
    try:
        # The event is UTF-8, whatever the console encoding is (on Windows it usually is not).
        stream = getattr(sys.stdin, "buffer", None)
        raw = stream.read() if stream else sys.stdin.read()
        event = json.loads(raw or "{}")
        if event.get("hook_event_name", "PreToolUse") != "PreToolUse":
            return 0
        flow = Flow(Policy.load(args.policy), log_file=args.log, session=event.get("session_id"))
        transcript = event.get("transcript_path")
        if not transcript:
            raise ValueError("the event names no session transcript")
        replay(load(transcript), flow=flow, check_calls=False)
        if agent := event.get("agent_id"):  # a call of a sub-agent: what it has read stands in a file of its own, beside the session
            own = Path(transcript).with_suffix("") / "subagents" / f"agent-{str(agent).removeprefix('agent-')}.jsonl"
            if own.is_file():
                replay(load(own), flow=flow, check_calls=False)
            else:
                flow._note("sub-agent", "")
        decision = flow.check(str(event.get("tool_name", "")), event.get("tool_input") or {})
        if decision.action == "allow":
            return 0
        reason = VOICE + decision.in_plain_words()
        echo(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": decision.action,
                                                 "permissionDecisionReason": reason}}))
        return 0
    except Exception as error:  # a failing check asks the user instead of letting the call through
        action = "deny" if flow is not None and any(made.action == "deny" for made in flow.decisions) else "ask"
        echo(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": action,
                                                 "permissionDecisionReason": f"brillQ Flow could not check this "
                                                                             f"call: {error or type(error).__name__}"}}))
        return 0


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brillq-flow", description=HELP,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"brillq-flow {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)
    report_option(sub.add_parser("demo", help="a short tour on built-in sample data, no setup needed"))

    p = sub.add_parser("audit", help="find the paths a policy leaves open")
    p.add_argument("policy", help="policy file (JSON)")
    p.add_argument("--tools", help="tool list (MCP tools/list JSON or a list of names) to find tools without a rule")
    p.add_argument("--json", action="store_true", help="print JSON")

    p = sub.add_parser("init", help="print a starter policy to review")
    p.add_argument("--tools", help="MCP tools/list JSON or a JSON list of tool names")
    p.add_argument("--names", help="comma-separated tool names")
    p.add_argument("--preset", choices=sorted(PRESETS), help="rules for the tools that this agent brings along")
    p.add_argument("--trusted-recipient", action="append", default=[], metavar="PATTERN",
                   help="address or host pattern that may receive confidential data, e.g. *@company.example")

    p = sub.add_parser("replay", help="check every tool call in a recorded conversation")
    p.add_argument("transcript", help="OpenAI, Anthropic or Claude Code conversation (JSON or JSON lines)")
    p.add_argument("--policy", required=True, help="policy file (JSON)")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--verbose", action="store_true", help="show the evidence behind each finding")
    p.add_argument("--log", help="add the decisions to this JSON lines file, if they are not in it yet")
    p.add_argument("--fail-on", choices=["deny", "ask", "never"], default="deny",
                   help="exit code 1 when a call is denied (default), also when a person would be asked, or never")

    report_option(p)

    p = sub.add_parser("log", help="read a log of decisions")
    p.add_argument("file", help="JSON lines, as written by --log or by a program")
    p.add_argument("--json", action="store_true", help="print JSON")

    p = sub.add_parser("hook", help="Claude Code PreToolUse hook (reads the event on stdin)")
    p.add_argument("--policy", required=True, help="policy file (JSON)")
    p.add_argument("--log", help="add each decision to this JSON lines file")

    args = parser.parse_args(argv)
    try:
        return {"audit": _audit, "init": _init, "replay": _replay, "log": _log, "hook": _hook}[args.cmd](args)
    except json.JSONDecodeError:
        raise
    except ValueError as error:  # it may hold a name from a file, which gets no line of its own
        raise ValueError(one_line(error)) from error


def main(argv: list[str] | None = None) -> int:
    """Entry point: welcome screen without arguments, the demo, and messages instead of tracebacks."""
    from . import demo

    return run_cli(_main, "brillq-flow", argv, intro=demo.intro, demo=demo.run)
