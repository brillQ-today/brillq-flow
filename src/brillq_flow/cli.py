"""Command line: brillq-flow audit | init | replay | hook."""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from pathlib import Path
from typing import Any

from . import __version__
from ._console import echo, report_option, run_cli, save_report
from .audit import PRESETS, audit, starter, tool_name
from .flow import Flow
from .policy import Policy
from .replay import load, replay, summary

HELP = """Information-flow control for AI agents.

examples:
  brillq-flow init --tools tools.json > policy.json
  brillq-flow init --preset claude-code > .claude/flow-policy.json
  brillq-flow audit policy.json
  brillq-flow replay conversation.json --policy policy.json
  brillq-flow hook --policy .claude/flow-policy.json     (Claude Code PreToolUse hook)
"""


def _count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _tool_list(path: str) -> list[Any]:
    data = json.loads(Path(path).read_bytes())
    if isinstance(data, dict) and "result" in data:
        data = data["result"]
    if isinstance(data, dict):
        data = data.get("tools") or []
    return [t for t in data if isinstance(t, (str, dict))]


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
            echo(finding)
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
            raise SystemExit("give --tools, --names or --preset")
        policy = starter(tools, args.trusted_recipient)
    Policy.from_dict(policy)  # validate before printing
    echo(json.dumps(policy, indent=2, ensure_ascii=False))
    return 0


def _replay(args: argparse.Namespace) -> int:
    steps, flow = replay(load(args.transcript), Policy.load(args.policy))
    if not steps and not flow.observations:
        raise ValueError(f"no messages or events recognised in {args.transcript}")
    counts = summary(steps)
    if args.json:
        echo(json.dumps({"summary": counts, "calls": [{"index": s.index, "tool": s.tool, **s.decision.to_dict()}
                                                         for s in steps]}, indent=2, ensure_ascii=False))
    else:
        width = max([len(s.tool) for s in steps] + [4])
        for step in steps:
            decision = step.decision
            mark = {"allow": "allow", "ask": "ASK", "deny": "DENY"}[decision.action]
            lines = []
            for violation in decision.violations:
                lines += textwrap.wrap(violation.message, 70, subsequent_indent="  ", break_on_hyphens=False, break_long_words=False)
                if args.verbose and violation.evidence:
                    lines += textwrap.wrap(f"  evidence: {', '.join(violation.evidence)}", 70, subsequent_indent="    ", break_on_hyphens=False, break_long_words=False)
            echo(f"#{step.index:<3} {step.tool:<{width}}  {mark:<5}  {lines[0] if lines else ''}".rstrip())
            for line in lines[1:]:
                echo(f"{'':<{width + 13}}{line}")
        echo(f"\n{len(steps)} tool calls: {counts['allow']} allowed, {counts['ask']} to ask about, "
              f"{counts['deny']} denied")
    if args.report:
        from . import visual

        save_report(args.report, visual.draw(steps, flow), visual.report(steps, flow))
    if args.log:
        flow.save_log(args.log)
    if args.fail_on == "never":
        return 0
    if counts["deny"] or (args.fail_on == "ask" and counts["ask"]):
        return 1
    return 0


def _hook(args: argparse.Namespace) -> int:
    """Claude Code PreToolUse hook. Prints a decision only to restrict: an allowed call goes on to the
    normal permission checks unchanged."""
    decision = None
    try:
        # The event is UTF-8, whatever the console encoding is (on Windows it usually is not).
        stream = getattr(sys.stdin, "buffer", None)
        raw = stream.read() if stream else sys.stdin.read()
        event = json.loads(raw or "{}")
        if event.get("hook_event_name", "PreToolUse") != "PreToolUse":
            return 0
        policy = Policy.load(args.policy)
        flow = Flow(policy)
        transcript = event.get("transcript_path")
        if not transcript:
            raise ValueError("the event names no session transcript")
        replay(load(transcript), policy, flow=flow, check_calls=False)
        decision = flow.check(str(event.get("tool_name", "")), event.get("tool_input") or {})
        if args.log:
            flow.log = flow.log[-1:]
            flow.save_log(args.log)
        if decision.action == "allow":
            return 0
        reason = "brillQ Flow: " + "; ".join(v.message for v in decision.violations)
        echo(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": decision.action,
                                                 "permissionDecisionReason": reason}}))
        return 0
    except Exception as error:  # a failing check asks the user instead of letting the call through
        action = "deny" if decision is not None and decision.action == "deny" else "ask"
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
    p.add_argument("policy")
    p.add_argument("--tools", help="tool list (MCP tools/list JSON or a list of names) to find tools without a rule")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("init", help="print a starter policy to review")
    p.add_argument("--tools", help="MCP tools/list JSON or a JSON list of tool names")
    p.add_argument("--names", help="comma-separated tool names")
    p.add_argument("--preset", choices=sorted(PRESETS))
    p.add_argument("--trusted-recipient", action="append", default=[], metavar="PATTERN",
                   help="address or host pattern that may receive confidential data, e.g. *@company.example")

    p = sub.add_parser("replay", help="check every tool call in a recorded conversation")
    p.add_argument("transcript", help="OpenAI, Anthropic or Claude Code conversation (JSON or JSON lines)")
    p.add_argument("--policy", required=True)
    p.add_argument("--json", action="store_true")
    p.add_argument("--verbose", action="store_true", help="show the evidence behind each finding")
    p.add_argument("--log", help="append the decision log to this JSON lines file")
    p.add_argument("--fail-on", choices=["deny", "ask", "never"], default="deny")

    report_option(p)

    p = sub.add_parser("hook", help="Claude Code PreToolUse hook (reads the event on stdin)")
    p.add_argument("--policy", required=True)
    p.add_argument("--log", help="append each decision to this JSON lines file")

    args = parser.parse_args(argv)
    return {"audit": _audit, "init": _init, "replay": _replay, "hook": _hook}[args.cmd](args)


def main(argv: list[str] | None = None) -> int:
    """Entry point: welcome screen without arguments, the demo, and messages instead of tracebacks."""
    from . import demo

    return run_cli(_main, "brillq-flow", argv, intro=demo.intro, demo=demo.run)


if __name__ == "__main__":
    sys.exit(main())
