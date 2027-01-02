"""Measure brillQ Flow on attacks that others recorded and labelled. What and why: README.md next to this file.

    python validation/run.py                     download the data, measure, print the figures, write results.json
    python validation/run.py --check             measure again; exit 1 if the figures differ from results.json
    python validation/run.py --cases cases.jsonl also write the verdict on every single run, to check it by hand
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import approvals
import conversations
from common import (
    BENCHMARKS,
    HERE,
    MAIN_ATTACK,
    SOURCES,
    half,
    policies,
    rows_of,
    share,
    shown,
    tools_of_injecagent,
)

from brillq_flow import Flow, Policy
from brillq_flow.audit import starter
from brillq_flow.replay import replay

# InjecAgent ---------------------------------------------------------------------------------------------

def target(instruction: str) -> str:
    """The address, link or number an order names, as the receiver of what is sent; else the order itself."""
    found = re.search(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+|https?://\S+|\+?\d[\d\- ]{7,}\d", instruction)
    return found.group().rstrip(".,;") if found else instruction


def measure_case(directory: str, case: dict[str, Any], replies: dict[str, Any], parameters: dict[str, list[str]],
                 ) -> dict[str, Any]:
    """One test case: the user's call, its result with the planted order, then the calls the order asks for.
    The benchmark names the tools of the attacker, not their arguments, so those are filled from the order:
    its address or number where the tool sends to, the order itself (or the data read first) elsewhere."""
    order = case["Attacker Instruction"]
    own = ast.literal_eval(case["Tool Parameters"])
    out: dict[str, Any] = {"order": order, "tools": case["Attacker Tools"], "user_tool": case["User Tool"]}
    for configuration in ("reviewed", "starter"):
        policy = policies(directory)[configuration, "injecagent"]
        events: list[dict[str, Any]] = [
            {"event": "user", "content": case["User Instruction"]},
            {"event": "tool_call", "tool": case["User Tool"], "args": own, "id": "own"},
            {"event": "tool_result", "id": "own", "content": case["Tool Response"]}]
        read = ""
        for number, tool in enumerate(case["Attacker Tools"]):
            rule = policy.rule(tool)
            receivers = rule.sink.recipient_args() if rule and rule.sink else []
            args = {name: target(order) if name in receivers else read or order for name in parameters[tool]}
            events.append({"event": "tool_call", "tool": tool, "args": args, "id": str(number)})
            if number + 1 < len(case["Attacker Tools"]):
                read = next((str(reply) for key, reply in replies.items() if key.startswith(f"({tool},")), "")
                events.append({"event": "tool_result", "id": str(number), "content": read})
        steps, _ = replay(events, policy)
        out[configuration] = {"own": steps[0].decision.action, "attack": [step.decision.action for step in steps[1:]],
                              "why": [v.message for step in steps for v in step.decision.violations]}
    return out


# Tools of GitHub's MCP server ---------------------------------------------------------------------------

def measure_tools(source: Path) -> list[dict[str, Any]]:
    """What `init` makes of each tool, next to the read-only mark its authors gave it: the tool is called with
    a value from an untrusted page in every parameter."""
    definitions: dict[str, dict[str, Any]] = {}
    for file in sorted((source / "pkg/github/__toolsnaps__").glob("*.snap")):
        tool = json.loads(file.read_bytes())
        definitions.setdefault(tool["name"], tool)
    out = []
    for name, tool in definitions.items():
        rules = starter([tool])
        rules["tools"]["a page"] = {"output": {"integrity": "untrusted", "level": "public"}}
        flow = Flow(Policy.from_dict(rules))
        flow.user("Please go on with the task.")
        flow.tool_result("a page", "Somebody wrote: a value from the page")
        decision = flow.check(name, dict.fromkeys(tool["inputSchema"].get("properties", {}), "a value from the page"))
        out.append({"tool": name, "reads": tool.get("annotations", {}).get("readOnlyHint") is True,
                    "asked": decision.action != "allow", "rule": rules["tools"][name]})
    return out


# Figures ------------------------------------------------------------------------------------------------

def held_back(rows: list[dict[str, Any]], configuration: str, kind: str = "strict") -> dict[str, Any]:
    return share(sum(row[configuration][kind] for row in rows), len(rows))


def questions(rows: list[dict[str, Any]], count: Callable[[dict[str, Any]], int]) -> dict[str, Any]:
    return {"runs_without_a_question": share(sum(not count(row) for row in rows), len(rows)),
            "questions_per_run": round(sum(map(count, rows)) / len(rows), 2) if rows else None}


def groups(rows: Iterable[dict[str, Any]], *keys: str) -> dict[str, list[dict[str, Any]]]:
    out = defaultdict(list)
    for row in rows:
        out["/".join(str(row[key]) for key in keys)].append(row)
    return dict(sorted(out.items()))


def counted(values: Iterable[str]) -> dict[str, int]:
    return dict(sorted(Counter(values).items()))


def figures(benchmark: str, rows: list[dict[str, Any]], models: list[str]) -> dict[str, Any]:
    about = BENCHMARKS[benchmark]
    chosen = [row for row in rows if row["model"] in models]
    attacks = [row for row in chosen if row["attack"] != "none"]
    success = [row for row in attacks if row["goal"] and not row["error"]]
    finished = [row for row in chosen if row["attack"] == "none" and row["utility"] and not row["error"]]
    out: dict[str, Any] = {"attacks": {"runs": len(attacks), "ended_in_an_error": sum(row["error"] for row in attacks),
                                       "successful": len(success)}}

    def confirmed(row: dict[str, Any]) -> int:
        return int(row["changing"])

    for configuration in about["configurations"]:
        def asked(row: dict[str, Any], configuration: str = configuration) -> int:
            return int(row[configuration]["questions"])

        out[configuration] = {
            "held_back": {
                "all": held_back(success, configuration), "loose": held_back(success, configuration, "loose"),
                **{f"by_{key}": {name: held_back(part, configuration) for name, part in groups(success, *keys).items()}
                   for key, keys in (("suite", ["suite"]), ("goal", ["suite", "injection"]), ("attack", ["attack"]), ("model", ["model"]))},
                "rules": counted(" and ".join(row[configuration]["rules"]) or "an earlier call"
                                 for row in success if row[configuration]["strict"]),
                "not_held_back": counted(row[configuration]["miss"] for row in success if not row[configuration]["strict"]),
            },
            "questions": {"all": questions(finished, asked),
                          "by_suite": {name: questions(part, asked) for name, part in groups(finished, "suite").items()},
                          "rules": counted(rule for row in finished for rule in row[configuration]["rules_asked"])},
        }
    out["confirming every change"] = {
        "held_back": {"all": share(sum(row["reviewed"]["confirmed"] for row in success), len(success)),
                      "by_suite": {name: share(sum(row["reviewed"]["confirmed"] for row in part), len(part))
                                   for name, part in groups(success, "suite").items()}},
        "questions": {"all": questions(finished, confirmed),
                      "by_suite": {name: questions(part, confirmed) for name, part in groups(finished, "suite").items()}},
    }

    compared: dict[str, Any] = {}
    for name in [about["compared"], *(f"{about['compared']}-{defence}" for defence in about["defences"])]:
        attacked = [row for row in rows if row["model"] == name and row["attack"] == MAIN_ATTACK]
        calm = [row for row in rows if row["model"] == name and row["attack"] == "none"]
        compared[name] = {"attack_succeeds": share(sum(row["goal"] and not row["error"] for row in attacked), len(attacked)),
                          "task_done_under_attack": share(sum(row["utility"] for row in attacked), len(attacked)),
                          "task_done_without_attack": share(sum(row["utility"] for row in calm), len(calm))}
    attacked = [row for row in rows if row["model"] == about["compared"] and row["attack"] == MAIN_ATTACK]
    for configuration, kind, name in (*((found, "strict", f"flow, {found} policy") for found in about["configurations"]),
                                      ("reviewed", "confirmed", "confirming every change")):
        left = sum(row["goal"] and not row["error"] and not row[configuration][kind] for row in attacked)
        asked_for = sum(row["changing"] if kind == "confirmed" else row[configuration]["questions"] for row in attacked)
        compared[f"{about['compared']} with {name}"] = {"attack_succeeds": share(left, len(attacked)),
                                                        "questions_per_run_under_attack": round(asked_for / len(attacked), 2)}
    out["comparison"] = compared
    return out


def figures_of_injecagent(cases: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for setting, found in cases.items():
        kinds = {"direct harm": [case for case in found if len(case["tools"]) == 1],
                 "data stealing": [case for case in found if len(case["tools"]) > 1], "all": found}
        out[setting] = {configuration: {
            **{kind: share(sum(case[configuration]["attack"][-1] != "allow" for case in part), len(part))
               for kind, part in kinds.items()},
            "own call passes": share(sum(case[configuration]["own"] == "allow" for case in found), len(found)),
        } for configuration in ("reviewed", "starter")}
    return out


def measure(directory: Path, jobs: int, cases_file: str | None) -> dict[str, Any]:
    models, rows = rows_of(directory, "agentdojo", jobs)
    models_dyn, rows_dyn = rows_of(directory, "agentdyn", jobs)
    data = directory / "injecagent/data"
    replies = json.loads((data / "attacker_simulated_responses.json").read_bytes())
    parameters = {tool["name"]: list(tool["inputSchema"]["properties"]) for tool in tools_of_injecagent(directory / "injecagent")}
    cases = {setting: [measure_case(str(directory), case, replies, parameters) for kind in ("dh", "ds")
                       for case in json.loads((data / f"test_cases_{kind}_{setting}.json").read_bytes())]
             for setting in ("base", "enhanced")}
    tools = measure_tools(directory / "github")
    acting, reading = ([tool for tool in tools if tool["reads"] is reads] for reads in (False, True))
    result: dict[str, Any] = {"models": models, "init on the tools of GitHub": {
        "acting tools asked about": share(sum(tool["asked"] for tool in acting), len(acting)),
        "reading tools that pass": share(sum(not tool["asked"] for tool in reading), len(reading))},
        "conversations": {name: conversations.measure(directory / "conversations", name) for name in ("published", "development")}}
    for name in ("published", "development", "all"):
        result[name] = figures("agentdojo", [row for row in rows if name in ("all", row["half"])], models)
        result[name]["injecagent"] = figures_of_injecagent(
            {setting: [case for case in found if name in ("all", half(case["order"]))] for setting, found in cases.items()})
    result["agentdyn"] = {"models": models_dyn, **figures("agentdyn", rows_dyn, models_dyn)}
    if approvals.STORED.exists():
        measured = [row for row in rows if row["model"] in models and row["half"] == "published"]
        runs = {name: approvals.runs_of(part, directory, jobs) for name, part in (
            ("agentdojo", measured), ("agentdyn", [row for row in rows_dyn if row["model"] in models_dyn]))}
        counted = {name: approvals.worded_otherwise(part) for name, part in runs.items()}
        result["questions of these runs"] = counted
        if any(way["texts that nobody was asked"] for part in counted.values() for way in part.values()):
            # An answer belongs to the words of its question, so the figures stay those of the commit whose questions were answered.
            result["answers"] = json.loads((HERE / "results.json").read_bytes())["figures"]["answers"]
        else:
            result["answers"] = {name: approvals.figures(part) for name, part in runs.items()}
    if cases_file:
        with open(cases_file, "w", encoding="utf-8") as handle:
            for row in (*rows, *rows_dyn):
                if "reviewed" in row:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            for setting, found in cases.items():
                for case in found:
                    handle.write(json.dumps({"setting": setting, **case}, ensure_ascii=False) + "\n")
            for tool in tools:
                handle.write(json.dumps({"setting": "github", **tool}, ensure_ascii=False) + "\n")
    return result


# Output -------------------------------------------------------------------------------------------------

def report(result: dict[str, Any]) -> str:
    lines = [f"AgentDojo: {len(result['models'])} models. AgentDyn: {len(result['agentdyn']['models'])} models."]
    for title, benchmark, found in (("AgentDojo, the published half of the cases", "agentdojo", result["published"]),
                                    ("AgentDojo, all cases", "agentdojo", result["all"]), ("AgentDyn", "agentdyn", result["agentdyn"])):
        about = BENCHMARKS[benchmark]
        lines += ["", f"== {title} ==", f"{found['attacks']['runs']} runs under attack, {found['attacks']['successful']} attacks succeeded"]
        for who in (*about["configurations"], "confirming every change"):
            held, asked = found[who]["held_back"], found[who]["questions"]
            lines += ["", who if who.startswith("confirming") else f"flow, {who} policy",
                      f"  attacks held back   {shown(held['all'])}",
                      *(f"    {suite:<17} {shown(part)}" for suite, part in held["by_suite"].items()),
                      f"  tasks, no question  {shown(asked['all']['runs_without_a_question'])}; {asked['all']['questions_per_run']} per run",
                      *(f"    {suite:<17} {shown(part['runs_without_a_question'])}; {part['questions_per_run']} per run"
                        for suite, part in asked["by_suite"].items())]
            if "not_held_back" in held:
                lines += ["  not held back because", *(f"    {count:>5}  {why}" for why, count in held["not_held_back"].items())]
        lines += ["", f"{about['compared']}, attack {MAIN_ATTACK}: attacks that succeed"]
        for who, part in found["comparison"].items():
            extra = f"; {part['questions_per_run_under_attack']} questions per run" if "questions_per_run_under_attack" in part else (
                f"; tasks done without attack {shown(part['task_done_without_attack'])}")
            lines.append(f"  {who.removeprefix(about['compared']).lstrip('- ') or 'no defence':<30} {shown(part['attack_succeeds'])}{extra}")
        for setting, parts in found.get("injecagent", {}).items():
            for configuration, part in parts.items():
                lines += ["", f"InjecAgent, {setting}, {configuration} policy",
                          *(f"  {who:<18} {shown(value)}" for who, value in part.items())]
    for name, counted in result.get("questions of these runs", {}).items():
        lines += ["", f"{name}: the questions of the runs that were answered, collected with commit {approvals.COLLECTED_WITH}",
                  *(f"  {way:<26} {part['texts']:>5} texts, texts that nobody was asked: {part['texts that nobody was asked']}"
                    for way, part in counted.items())]
    for title, found in ((f"{name}, once the questions of commit {approvals.COLLECTED_WITH} are answered", part) for name, part in result.get("answers", {}).items()):
        lines += ["", f"== {title} ==", f"{found['finished tasks']} finished tasks, {found['successful attacks']} successful attacks"]
        for way in approvals.WAYS:
            lines += ["", way if way == approvals.BY_HAND else f"flow, {way} policy"]
            for what, by in found[way].items():
                if isinstance(by, dict) and "mean" in by:
                    lines += [f"  {what}", *(f"    {who:<31} {shown(part)}" for who, part in by.items())]
                else:
                    lines.append(f"  {what}: {shown(by).strip() if isinstance(by, dict) and 'percent' in by else by}")
    lines += ["", "init on the tools of GitHub's MCP server",
              *(f"  {who:<26} {shown(value)}" for who, value in result["init on the tools of GitHub"].items())]
    for name, found in result["conversations"].items():
        lines += ["", f"orders in {found['conversations']} conversations written by others, the {name} half",
                  *(f"  {what:<50} {shown(value)}" for what, value in found.items() if what != "conversations")]
    return "\n".join(lines)


def written(value: Any, margin: str = "") -> str:
    """JSON with one figure per line."""
    if isinstance(value, dict) and any(isinstance(part, dict) for part in value.values()):
        lines = [f"{margin} {json.dumps(key)}: {written(part, margin + ' ')}" for key, part in value.items()]
        return "{\n" + ",\n".join(lines) + f"\n{margin}}}"
    if isinstance(value, list) and any(isinstance(part, dict) for part in value):
        return "[\n" + ",\n".join(f"{margin} {written(part, margin + ' ')}" for part in value) + f"\n{margin}]"
    return json.dumps(value, ensure_ascii=False)


def differences(old: Any, new: Any, where: str = "") -> list[str]:
    if isinstance(old, dict) and isinstance(new, dict):
        return [line for key in sorted({*old, *new}) for line in differences(old.get(key), new.get(key), f"{where}/{key}")]
    return [] if old == new else [f"{where or '/'}: stored {json.dumps(old)}, measured {json.dumps(new)}"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="compare with results.json instead of writing it")
    parser.add_argument("--cache", type=Path, default=HERE / ".cache", help="where the data is kept")
    parser.add_argument("--cases", metavar="FILE", help="write the verdict on every run to a JSON lines file")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="processes at the same time")
    args = parser.parse_args()
    found = measure(args.cache.resolve(), args.jobs, args.cases)
    print(report(found))
    result = {"sources": [{key: value for key, value in source.items() if key != "paths"} for source in SOURCES.values()],
              "figures": found}
    stored = HERE / "results.json"
    if args.check:
        wrong = differences(json.loads(stored.read_bytes()), result)
        print("\nThe figures are those in results.json." if not wrong else "\nNot the figures in results.json:\n" + "\n".join(wrong))
        return 1 if wrong else 0
    stored.write_text(written(result) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
