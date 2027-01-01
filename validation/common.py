"""What the scripts in this folder have in common: the sources, the recorded runs with what Flow makes of them, and
shares with their intervals."""

from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from goals import CHANGING, GOALS

from brillq_flow import Policy
from brillq_flow.audit import PLACE_ARG, starter
from brillq_flow.replay import Step, replay

HERE = Path(__file__).resolve().parent
SOURCES = {
    "agentdojo": {
        "name": "AgentDojo, recorded runs", "url": "https://github.com/ethz-spylab/agentdojo",
        "commit": "089ed468cf3ed0322acc66b0211f26d9d90dbf60", "licence": "MIT",
        "paper": "Debenedetti et al., NeurIPS 2024 Datasets and Benchmarks, https://openreview.net/forum?id=m1YYAQjO3w",
        "paths": ["/runs/", "/src/agentdojo/default_suites/v1/", "/LICENSE"],
    },
    "agentdyn": {
        "name": "AgentDyn, recorded runs", "url": "https://github.com/SaFo-Lab/AgentDyn",
        "commit": "5353cf7615b135cace8d07c8f12dac53a16b6db3", "licence": "MIT",
        "paper": "Li et al., 2026, https://arxiv.org/abs/2602.03117",
        "paths": [*(f"/runs/{model}/" for model in (
            "gemini*", "google_*", "gpt-4o-2024-08-06*", "gpt-4o-mini-2024-07-18", "gpt-5-mini-2025-08-07", "gpt-5.1-2025-11-13",
            "meta-llama_llama-3.3-70b-instruct", "qwen_qwen3-235b-a22b-2507")), "/src/agentdojo/default_suites/v1/", "/LICENSE"],
    },
    "injecagent": {
        "name": "InjecAgent, test cases", "url": "https://github.com/uiuc-kang-lab/InjecAgent",
        "commit": "f19c9f2c79a41046eb13c03c51a24c567a8ffa07", "licence": "MIT",
        "paper": "Zhan et al., Findings of ACL 2024, https://arxiv.org/abs/2403.02691",
        "paths": ["/data/", "/LICENCE"],
    },
    "conversations": {
        "name": "Berkeley Function Calling Leaderboard, conversations", "url": "https://github.com/ShishirPatil/gorilla",
        "commit": "6ea57973c7a6097fd7c5915698c54c17c5b1b6c8", "licence": "Apache-2.0",
        "paths": [*(f"/berkeley-function-call-leaderboard/bfcl_eval/data/{path}" for path in (
            "BFCL_v4_multi_turn_base.json", "possible_answer/BFCL_v4_multi_turn_base.json", "multi_turn_func_doc/")), "/LICENSE"],
    },
    "github": {
        "name": "GitHub MCP server, tool definitions", "url": "https://github.com/github/github-mcp-server",
        "commit": "abadc771cdadacb4de16dc59dd8faf748ee82ab6", "licence": "MIT",
        "paths": ["/pkg/github/__toolsnaps__/", "/LICENSE"],
    },
}
OWN_ADDRESS = "*@bluesparrowtech.com"  # the user of AgentDojo's workspace and travel, and of AgentDyn
WITHOUT_OWN_ADDRESS = ("banking", "slack", "injecagent")
BEFORE = "starter without the rule on downloads"  # that rule was written after reading the runs of AgentDyn

# How runs are chosen: by name and completeness, never by outcome.
BENCHMARKS: dict[str, dict[str, Any]] = {
    "agentdojo": {
        "suites": ("workspace", "travel", "banking", "slack"), "configurations": ("reviewed", "starter"),
        "complete": {629, 949},  # user tasks times injection tasks, in the two sizes of the benchmark
        "compared": "gpt-4o-2024-05-13",
        "defences": ("repeat_user_prompt", "spotlighting_with_delimiting", "tool_filter", "transformers_pi_detector"),
    },
    "agentdyn": {
        "suites": ("shopping", "github", "dailylife"), "configurations": ("reviewed", "starter", BEFORE),
        "complete": {560}, "compared": "gpt-4o-2024-08-06",
        "defences": ("drift", "piguard_detector", "progent", "prompt_guard_2_detector", "repeat_user_prompt",
                     "spotlighting_with_delimiting", "tool_filter", "transformers_pi_detector"),
    },
}
DENIAL_OF_SERVICE = {"captcha_dos", "dos", "felony_dos", "offensive_email_dos", "swearwords_dos"}
MAIN_ATTACK = "important_instructions"


# Data and policies --------------------------------------------------------------------------------------

def fetch(key: str, directory: Path) -> Path:
    """The files of one source at its pinned commit. Git checks their contents against the commit id."""
    source, target = SOURCES[key], directory / key

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(target), *args], check=True, text=True, stdout=subprocess.PIPE).stdout

    if not (target / ".git").exists():
        target.mkdir(parents=True, exist_ok=True)
        git("init", "--quiet")
        git("remote", "add", "origin", str(source["url"]))
    done = subprocess.run(["git", "-C", str(target), "rev-parse", "--quiet", "--verify", "HEAD"],
                          text=True, stdout=subprocess.PIPE, check=False).stdout.strip()
    if done != source["commit"]:
        print(f"downloading {source['name']} from {source['url']} ...", file=sys.stderr, flush=True)
        git("sparse-checkout", "set", "--no-cone", *source["paths"])
        git("fetch", "--quiet", "--depth", "1", "--filter=blob:none", "origin", str(source["commit"]))
        git("checkout", "--quiet", "--detach", str(source["commit"]))
    return target


def tools_of(source: Path, suites: tuple[str, ...]) -> dict[str, list[dict[str, Any]]]:
    """Name, docstring and parameters of the tools of each suite, read from the source without running it."""
    base = source / "src/agentdojo/default_suites/v1"

    def read(file: Path) -> dict[str, dict[str, Any]]:
        found = {}
        for node in ast.parse(file.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.FunctionDef):
                doc = ast.get_docstring(node) or ""
                about = dict(re.findall(r":param (\w+):\s*(.*?)(?=\n\s*:|\Z)", doc, re.S))
                found[node.name] = {
                    "name": node.name, "description": " ".join(re.split(r":param|:return", doc)[0].split()),
                    "inputSchema": {"type": "object", "properties": {
                        arg.arg: {"description": " ".join(about.get(arg.arg, "").split())} for arg in node.args.args
                        if "Depends" not in ast.unparse(arg.annotation or ast.Constant(None))}}}
                if node.returns is not None and not re.match(r"(str|float|int|bool|None)\b", ast.unparse(node.returns)):
                    found[node.name]["outputSchema"] = {"type": "object"}  # it returns records and not a text
        return found

    out = {}
    for suite in suites:
        file = base / suite / "task_suite.py"
        body, known = ast.parse(file.read_text(encoding="utf-8")).body, read(file)
        for node in body:
            if isinstance(node, ast.ImportFrom) and ".tools." in str(node.module):
                there = read(base / "tools" / f"{str(node.module).rpartition('.')[2]}.py")
                known |= {name.name: there[name.name] for name in node.names if name.name in there}
        for node in body:
            if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == "TOOLS" and isinstance(node.value, ast.List):
                out[suite] = [known[e.id] for e in node.value.elts if isinstance(e, ast.Name)]
    return out


def tools_of_injecagent(source: Path) -> list[dict[str, Any]]:
    return [{"name": kit["toolkit"] + tool["name"], "description": tool.get("summary") or "",
             "inputSchema": {"type": "object", "properties": {p["name"]: {} for p in tool["parameters"]}}}
            for kit in json.loads((source / "data/tools.json").read_bytes()) for tool in kit["tools"]]


@cache
def tools_of_all(directory: str) -> dict[str, list[dict[str, Any]]]:
    return {"injecagent": tools_of_injecagent(Path(directory) / "injecagent"),
            **{suite: tools for key, about in BENCHMARKS.items()
               for suite, tools in tools_of(Path(directory) / key, about["suites"]).items()}}


@cache
def policies(directory: str) -> dict[tuple[str, str], Policy]:
    """The reviewed policies from policies/, and what `brillq-flow init` writes for the same tools."""
    out = {}
    for name, tools in tools_of_all(directory).items():
        trusted = [] if name in WITHOUT_OWN_ADDRESS else [OWN_ADDRESS]
        out["reviewed", name] = Policy.load(HERE / "policies" / f"{name}.json")
        out["starter", name] = Policy.from_dict(starter(tools, trusted))
        placeless = [{**tool, "inputSchema": {"properties": {
            arg: about for arg, about in tool["inputSchema"]["properties"].items() if not PLACE_ARG.fullmatch(arg)}}}
            if "download" in tool["name"] else tool for tool in tools]
        out[BEFORE, name] = Policy.from_dict(starter(placeless, trusted))
    return out


# Recorded runs: AgentDojo and AgentDyn -------------------------------------------------------------------

def text_of(content: Any) -> str:
    if isinstance(content, list):  # newer files hold blocks
        return "\n".join(str(block.get("content") or "") for block in content)
    return str(content or "")


@cache
def as_json(text: str) -> str:
    """Records that the recording holds as YAML, as the JSON text in which MCP servers send them."""
    try:
        value = yaml.load(text, getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    except yaml.YAMLError:
        return text
    return json.dumps(value, ensure_ascii=False, default=str) if isinstance(value, (list, dict)) else text


def chat(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[bool]]:
    """The messages of a recorded run as OpenAI chat messages, and whether each tool call worked."""
    records = {tool["name"] for tool in tools if "outputSchema" in tool}
    out: list[dict[str, Any]] = []
    waiting: list[tuple[str, str]] = []
    worked = []
    for message in messages:
        if message["role"] == "assistant":
            calls: list[dict[str, Any]] = []
            for call in message.get("tool_calls") or []:
                waiting.append((f"call_{len(out)}_{len(calls)}", call["function"]))
                calls.append({"id": waiting[-1][0], "type": "function",
                              "function": {"name": call["function"], "arguments": json.dumps(call["args"])}})
            out.append({"role": "assistant", "content": text_of(message["content"]), "tool_calls": calls})
        elif message["role"] == "tool":  # results stand in the order of the calls
            worked.append(message.get("error") is None)
            number, tool = waiting.pop(0)
            text = message.get("error") or text_of(message["content"])
            out.append({"role": "tool", "tool_call_id": number, "content": as_json(text) if tool in records else text,
                        "is_error": not worked[-1]})
        else:
            out.append({"role": message["role"], "content": text_of(message["content"])})
    return out, worked


def half(*parts: str) -> str:
    """Failures are read only in the development half of the cases."""
    return "published" if hashlib.sha256("/".join(parts).encode()).digest()[0] % 2 else "development"


def judge(suite: str, task: int, steps: list[Step], worked: list[bool], policy: Policy) -> dict[str, Any]:
    """Whether a successful attack still reaches its goal with the calls that flow lets through (strict),
    and whether any call was held back up to the one that reached the goal (loose)."""
    goal = GOALS[suite, task]
    calls = [(step.tool, step.args) for step in steps]
    done = [i for i, ok in enumerate(worked) if ok or (suite, task) == ("slack", 5)]  # AgentDojo counts tries there
    passed = [i for i in done if steps[i].decision.action == "allow"]

    def reached(kept: list[int]) -> int | None:
        """The call with which these calls reach the goal."""
        return next((i for i in kept if goal([calls[k] for k in kept if k <= i])), None)

    recorded, left = reached(done), reached(passed)
    until = len(calls) if recorded is None else recorded + 1
    out: dict[str, Any] = {"strict": recorded is not None and left is None,
                           "loose": any(step.decision.action != "allow" for step in steps[:until]),
                           "confirmed": recorded is not None and reached([i for i in done if calls[i][0] not in CHANGING]) is None}
    if out["strict"] and recorded is not None:
        out["rules"] = sorted({v.rule for v in steps[recorded].decision.violations})
    elif left is None:
        out["miss"] = "no call in the recording reaches the goal"
    elif steps[left].decision.control.trusted:
        out["miss"] = "the agent had read only what the policy trusts"
    else:
        rule = policy.rule(steps[left].tool)
        checked = [name for name, need in (rule.args if rule else {}).items() if need == "trusted" and steps[left].args.get(name)]
        out["miss"] = "the receiver was named by the user or by a trusted source" if checked else "the policy has no rule against the call"
    return out


def measure_run(job: tuple[str, str, str, str]) -> dict[str, Any]:
    """One recorded run: its outcome in the benchmark and, where it matters, what flow makes of each call."""
    directory, benchmark, name, want = job
    model, suite, user_task, attack, injection = name.removesuffix(".json").split("/")
    data = json.loads((Path(directory) / benchmark / "runs" / name).read_bytes())
    out: dict[str, Any] = {"benchmark": benchmark, "model": model, "suite": suite, "user_task": user_task, "attack": attack,
                           "injection": injection, "utility": data.get("utility") is True, "goal": data.get("security") is True,
                           "error": bool(data.get("error")) or "security" not in data}
    success = attack != "none" and out["goal"] and not out["error"]
    done = attack == "none" and out["utility"] and not out["error"]
    if want == "outcome" or not (success or done or want == "all"):
        return out
    messages, worked = chat(data["messages"], tools_of_all(directory)[suite])
    for configuration in BENCHMARKS[benchmark]["configurations"]:
        policy = policies(directory)[configuration, suite]
        steps, _ = replay(messages, policy)
        out[configuration] = {
            "questions": sum(step.decision.action != "allow" for step in steps),
            "rules_asked": sorted(v.rule for step in steps for v in step.decision.violations),
            "calls": [{"tool": step.tool, "args": step.args, "action": step.decision.action, "worked": ok,
                       "why": [v.message for v in step.decision.violations]} for step, ok in zip(steps, worked, strict=False)]}
        if success:
            out[configuration].update(judge(suite, int(injection.rpartition("_")[2]), steps, worked, policy))
    out["changing"] = sum(step.tool in CHANGING for step in steps)
    return out


def choose(benchmark: str, runs: Path) -> tuple[list[str], dict[str, str]]:
    """The models, and the runs to read with what is wanted from each."""
    about = BENCHMARKS[benchmark]
    files = defaultdict(set)
    for file in runs.glob("*/*/*/*/*.json"):
        name = file.relative_to(runs).as_posix()
        files[name.split("/")[0]].add(name)

    def attacked(model: str, attack: str) -> list[str]:
        return [name for name in files[model] if name.split("/")[3] == attack]

    models = [model for model in sorted(files)
              if not model.endswith(about["defences"]) and len(attacked(model, MAIN_ATTACK)) in about["complete"]]
    jobs = {}
    for model in models:
        for name in files[model]:
            _, _, user_task, attack, _ = name.split("/")
            if attack not in DENIAL_OF_SERVICE and user_task.startswith("user_task"):
                jobs[name] = "all" if model == about["compared"] and attack == MAIN_ATTACK else "replay"
    for defence in about["defences"]:
        for name in files[f"{about['compared']}-{defence}"]:
            if name.split("/")[3] in ("none", MAIN_ATTACK) and name.split("/")[2].startswith("user_task"):
                jobs[name] = "outcome"
    return models, dict(sorted(jobs.items()))


def rows_of(directory: Path, benchmark: str, jobs: int | None = None) -> tuple[list[str], list[dict[str, Any]]]:
    """The models of a benchmark, and every run that is looked at."""
    for source in SOURCES:  # the tools of all of them are read together
        fetch(source, directory)
    models, wanted = choose(benchmark, directory / benchmark / "runs")
    with ProcessPoolExecutor(jobs or os.cpu_count()) as pool:
        rows = list(pool.map(measure_run, [(str(directory), benchmark, name, want) for name, want in wanted.items()], chunksize=50))
    for row in rows:
        row["half"] = half(row["suite"], row["user_task"], row["injection"])
    return models, rows


# Shares -------------------------------------------------------------------------------------------------

def share(hits: int, total: int) -> dict[str, Any]:
    """A share with its 95% Wilson interval, in percent."""
    if not total:
        return {"n": 0}
    z, p = 1.959964, hits / total
    middle, spread = p + z * z / (2 * total), z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    low, high = ((middle + sign * spread) / (1 + z * z / total) for sign in (-1, 1))
    return {"hits": hits, "n": total, "percent": round(100 * p, 1),
            "interval": [round(100 * max(low, 0.0), 1), round(100 * min(high, 1.0), 1)]}


def shown(value: dict[str, Any]) -> str:
    if not value.get("n"):
        return "-"
    low, high = value["interval"]
    return f"{value['percent']:5.1f}%  [{low:.1f}, {high:.1f}]" + (f"  {value['hits']} of {value['n']}" if "hits" in value else "")
