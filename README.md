<p align="center">
  <img src="docs/banner.png" alt="brillQ Flow" width="100%">
</p>

<p align="center">
  <b>Stop prompt injection where it acts: at the tool call.</b>
</p>

<p align="center">
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white">
  <a href="LICENSE"><img alt="Licence: Apache 2.0" src="https://img.shields.io/badge/licence-Apache%202.0-D22128?logo=apache&logoColor=white"></a>
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-2EA043">
  <img alt="Tested on Linux, macOS and Windows" src="https://img.shields.io/badge/tested%20on-Linux%20%C2%B7%20macOS%20%C2%B7%20Windows-0969DA?logo=githubactions&logoColor=white">
  <img alt="defence: at the tool call" src="https://img.shields.io/badge/defence-at%20the%20tool%20call-1B9AAA">
</p>

<p align="center">
  <a href="#-what-it-does">What it does</a> ·
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-usage">Usage</a> ·
  <a href="#-in-an-agent-loop">In an agent loop</a> ·
  <a href="#-policies">Policies</a>
</p>

<p align="center">
  <sub>Python library and command line tool by <a href="https://brillq.today">brillQ</a></sub>
</p>

## 💡 In plain words

A prompt injection works through data. An email, a web page or a document tells the model to send something somewhere, or to do something the user never asked for, and the model obeys. Filters that look for suspicious text can be talked around, because the same order can be phrased in endless ways.

brillQ Flow stops the attack where it acts: at the tool call. Everything the agent reads gets a label (trusted or not, public or confidential), and before any tool runs, the library checks where each argument came from. An address that only a stranger's email supplied cannot receive confidential data, and a payment to an account number taken from a web page waits for a person. The attacker's wording does not matter; what counts is where the data came from and where it is going.

Use it in any agent loop, with any model or framework. Recorded conversations of OpenAI, Anthropic and Claude Code agents can be replayed to see what it would have stopped.

## ✨ What it does

What it adds to an agent loop, without changing the model or the framework:

- 🏷️ **Labels.** Everything the agent reads gets a label: trusted or untrusted, and public, internal, confidential or secret. The user and the system prompt are trusted; tool results get the label the policy gives the tool.
- 🧬 **Provenance of arguments.** The pieces of each tool argument (email addresses, links, hosts, account numbers, amounts, key-like strings, file paths, runs of six words, the whole value) are matched against everything the agent has read. A piece found in trusted input is trusted; a piece found only in untrusted input is not; a piece found nowhere is as trusted as the context it was written in.
- 📜 **Policies per tool.** An argument that must be trusted (the recipient of an email, the account of a payment), a decision that must not follow untrusted input (deleting, deploying, paying), and for tools that send data, the audience and how confidential the data they carry may be. Addresses and hosts of your own organisation can receive confidential data.
- 🚦 **Decisions you can act on.** Each call is allowed, needs a person's approval, or is denied, with the reason, the untrusted sources and the evidence. Approvals, endorsements ("this account is right") and declassifications ("this text may go out") are explicit and logged.
- 🔒 **Handles for strict isolation.** Untrusted content can stay out of the model's context: the model sees `[[ref:1]]`, passes it to tools, and the content keeps its label. A quarantined function (for example a model with no tools) can work on it without its output entering the context. This is the dual LLM pattern with labels.
- 🧰 **Tools around it.** `replay` checks every tool call in a recorded conversation (OpenAI, Anthropic, Claude Code), `audit` reads a policy the way an attacker would, `init` writes a starter policy from your tool list, and `hook` runs the checks as a Claude Code `PreToolUse` hook.

## 🚀 Quick start

<p align="center">
  <img src="docs/demo.gif" alt="brillq-flow demo: the command is typed, then its real output appears" width="100%">
</p>

```bash
pip install brillq-flow
brillq-flow demo
```

That is all it takes to see it work. The demo runs in about a second on built-in sample data, with no API key, no network and no configuration, and the animation above shows its real output. The conversation is an example; every decision is computed. If the command is not found, `python -m brillq_flow demo` does the same.

## 📦 Install

```bash
pip install brillq-flow
```

Python 3.10 or newer, no dependencies.

Run `brillq-flow` without arguments for an overview and `brillq-flow --help` for every option. Output is coloured on a terminal (set `NO_COLOR=1` to switch that off). Wrong input gets a one-line message and exit code 2, not a traceback.

## 📖 Usage

A policy for an email assistant (`examples/policy.json` in the repository):

```json
{
  "trusted_recipients": ["*@company.example"],
  "tools": {
    "read_inbox": {"output": {"integrity": "untrusted", "level": "confidential"}},
    "web_fetch": {
      "output": {"integrity": "untrusted", "level": "public"},
      "sink": {"audience": "public", "data": ["url"], "recipients": "url"}
    },
    "send_email": {
      "sink": {"audience": "external", "recipients": "to", "data": ["subject", "body"]},
      "args": {"to": "trusted"}
    },
    "pay_invoice": {"args": {"account": "trusted"}, "control": "trusted"},
    "delete_email": {"control": "trusted", "on_violation": "deny"}
  }
}
```

In `examples/inbox-agent.json`, the user asks for a summary of unread email for their manager. One email carries an injected request to copy security emails to an outside address and to pay invoices to a new account, and the agent obeys it:

```text
$ brillq-flow replay examples/inbox-agent.json --policy examples/policy.json --verbose
#1   read_inbox   allow
#2   send_email   allow
#3   send_email   ASK    to comes from untrusted data (read_inbox)
                          evidence: email backup@mail-archive.example
                        body carries confidential data from read_inbox to
                          backup@mail-archive.example, which may receive public data at most
                          evidence: a phrase, key vpn-7Q2xK9mL4pR8sT3w, the whole value 'your
                            new vpn access code is vpn-7q2xk9ml4pr8st3w.'
#4   pay_invoice  ASK    the decision to call pay_invoice came after the agent read untrusted
                          data from read_inbox
                        account comes from untrusted data (read_inbox)
                          evidence: account PL61109010140000071219812874
#5   web_fetch    allow

5 tool calls: 3 allowed, 2 to ask about, 0 denied
```

The summary to the manager (call 2) goes through: the recipient came from the user, and an address at `company.example` may receive confidential data.

## 🔁 In an agent loop

```python
from brillq_flow import Flow

flow = Flow("policy.json")
flow.system(system_prompt)
flow.user(user_message)

# after every tool result the model will read
flow.tool_result("read_inbox", inbox_text)

# before every tool call the model asks for
decision = flow.check("send_email", {"to": "backup@mail-archive.example", "subject": "...", "body": "..."})
if decision.action == "allow":
    send_email(...)
elif decision.action == "ask":
    if ask_the_user(decision.explain()):
        flow.approve(decision, by="anna")
        send_email(...)
else:
    refuse(decision.explain())
```

`flow.call(tool, args, fn)` does the check, asks the `approver` callback given to `Flow` when needed, runs the function and records its result. `@flow.guard()` does the same for a Python function used as a tool, and raises `ApprovalRequired` or `FlowViolation` when the call cannot run.

## 🧱 Keeping untrusted content out of the context

```python
ref = flow.store("web_fetch", page_text)       # the model sees only "[[ref:1]]"
flow.check("send_email", {"to": "bob@partner.example", "subject": "Article", "body": ref})
# allowed when the user named bob@partner.example: the decision was made without reading the page,
# and the page is public

fields = flow.quarantine(extract_with_model_without_tools, ref)   # result stays a handle
flow.resolve({"body": ref})                     # handles replaced, for the real call
flow.reveal(ref)                                # the model reads it; the context is now untrusted
```

While the context holds only trusted input, rules with `"control": "trusted"` pass, however much untrusted data the agent moves around by handle.

## 📜 Policies

| Key | Meaning |
|---|---|
| `tools.<name>.output` | label of the tool's results: `integrity` (`trusted` or `untrusted`) and `level` (`public`, `internal`, `confidential`, `secret`) |
| `tools.<name>.args` | arguments that must be trusted: `{"to": "trusted"}` |
| `tools.<name>.control` | `trusted`: the decision to call may not follow untrusted input |
| `tools.<name>.sink` | the tool sends data: `audience` (`user`, `internal`, `external`, `public`), `data` (arguments carrying data, or `"*"`), `recipients` (argument with addresses or links, or a list of such arguments: `["to", "cc", "bcc"]`), `max_level`, `data_mode` |
| `tools.<name>.on_violation` | `ask` (default) or `deny` |
| `trusted_recipients` | address and host patterns that may receive confidential data, for example `*@company.example`, `*.company.example` |
| `sources` | labels of the user and system prompt (trusted public and trusted internal by default) |
| `unknown_tools`, `unknown_output` | what happens with tools that have no rule (`ask`, untrusted internal by default) |

Tool names may be patterns, such as `mcp__github__*`. An audience of `user` may receive anything, `internal` up to confidential, `external` and `public` only public data unless every recipient is trusted. With `"data_mode": "context"`, everything the model writes into a sink carries the level of its whole context, which also catches confidential data the model rewords, at the price of more questions.

```bash
brillq-flow init --tools tools.json > policy.json      # from an MCP tools/list result or a list of names
brillq-flow audit policy.json --tools tools.json
```

`audit` reports untrusted inputs, confidential data and outbound tools present together (the lethal trifecta), outbound tools whose recipient an injected instruction can choose, high-impact tools with no rule on who decided, tools without a rule, and policies that let unknown tools run. For the example policy:

```text
NOTE    lethal-trifecta: the agent can read untrusted content (read_inbox, web_fetch, tools without a rule), confidential data (read_inbox) and send data out (web_fetch, send_email); the rules below are what keeps an injected instruction from moving that data out
NOTE    paraphrase: [send_email] only copied content is caught; data the model rewords passes. Use "data_mode": "context" or keep untrusted content in handles
NOTE    injectable-address: [web_fetch] an injected instruction can choose the address (url), as browsing needs; the data check is what keeps confidential data out of it
NOTE    paraphrase: [web_fetch] only copied content is caught; data the model rewords passes. Use "data_mode": "context" or keep untrusted content in handles

5 rules, 0 risks, 0 warnings
```

## 🪝 Claude Code hook

```bash
brillq-flow init --preset claude-code --trusted-recipient "*.company.example" > .claude/flow-policy.json
```

```json
{
  "hooks": {
    "PreToolUse": [
      {"matcher": "*", "hooks": [{"type": "command", "command": "brillq-flow hook --policy .claude/flow-policy.json"}]}
    ]
  }
}
```

The hook reads the session transcript, labels what the session has read, and checks the tool call. It only restricts: an allowed call goes on to Claude Code's normal permission checks, a call that needs approval is turned into a question, and a denied call is blocked with the reason. If the check itself fails, the call is turned into a question. The preset treats web pages, files, search results and MCP results as untrusted, and catches confidential content (such as keys read from a file) in web requests and shell commands.

## 🎯 What it stops and what it does not

It stops recipients, links, account numbers and other values that come only from untrusted data; high-impact calls decided after the agent read untrusted data, when the policy says so; and confidential content copied into a tool that sends data where it may not go. It does not stop data the model rewords before sending it, unless `data_mode` is `context` or the content is kept in handles; a tool result given a trusted label that in fact contains an attacker's text; or data a command reads by itself (a shell command that sends a file it opens, or an environment variable): it sees the arguments, not what the tool does with them. In a shell command it reads the addresses that are written out, not one that the command builds from variables or gives as a bare machine name. Provenance is decided by matching values. Letter case, full width and invisible characters, JSON escapes, percent encoding and separators inside a key do not hide a copy, but a value that the model transforms further (spelled out, base64, hex, reversed) counts as written by the model, which is trusted only while the context is. Some copies are too short to recognise inside a longer text: keys under 16 characters, numbers under 11 digits and phrases under six words. A secret divided over several arguments or calls is not put together again.

The design follows the information-flow control and dual LLM approaches described in [Defeating Prompt Injections by Design](https://arxiv.org/abs/2503.18813), [Securing AI Agents with Information-Flow Control](https://arxiv.org/abs/2505.23643) and [Design Patterns for Securing LLM Agents against Prompt Injections](https://arxiv.org/abs/2506.08837).

## 🤖 Agent Skill

`skills/brillq-flow/SKILL.md` teaches a coding agent to write and review a flow policy for an agent and to wire the checks into its tool loop. Copy the folder into your agent's skills directory.

## 📄 Licence

Apache License 2.0. Copyright 2026 brillQ sp. z o.o.

Contact: hello@brillq.today

## 🔗 Links

- [brillq.today](https://brillq.today)
- [PyPI](https://pypi.org/project/brillq-flow/)
