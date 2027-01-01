<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/result-dark.svg">
    <img src="docs/result-light.svg" alt="What the agent read on the left, what it wants to do on the right: two calls whose recipient came from a stranger are held back" width="100%">
  </picture>
</p>

<h1 align="center">brillQ Flow</h1>

<p align="center"><b>Holds back tool calls that prompt injection may have caused, until a person decides.</b></p>

<p align="center">
  <a href="https://github.com/brillQ-today/brillq-flow/actions/workflows/ci.yml"><img alt="Status of the tests on Linux, macOS and Windows" src="https://img.shields.io/github/actions/workflow/status/brillQ-today/brillq-flow/ci.yml?branch=main&style=flat-square&labelColor=2A2F35&logo=github&logoColor=white&label=tests%20on%20Linux%20%C2%B7%20macOS%20%C2%B7%20Windows"></a>
  <a href="https://github.com/brillQ-today/brillq-flow/tree/coverage"><img alt="Share of the code that the tests run" src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FbrillQ-today%2Fbrillq-flow%2Fcoverage%2Fbadge.json&style=flat-square&labelColor=2A2F35"></a>
  <a href="validation/README.md"><img alt="Status of the measurement on data made by others" src="https://img.shields.io/github/actions/workflow/status/brillQ-today/brillq-flow/validation.yml?branch=main&style=flat-square&labelColor=2A2F35&logo=github&logoColor=white&label=measured%20on%20data%20of%20others"></a>
  <br>
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-3.10%2B-C9971C?style=flat-square&labelColor=2A2F35&logo=python&logoColor=white">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-C9971C?style=flat-square&labelColor=2A2F35">
  <img alt="defence: at the tool call" src="https://img.shields.io/badge/defence-at%20the%20tool%20call-C9971C?style=flat-square&labelColor=2A2F35">
  <a href="LICENSE"><img alt="Licence: Apache 2.0" src="https://img.shields.io/badge/licence-Apache%202.0-C9971C?style=flat-square&labelColor=2A2F35"></a>
</p>

<p align="center">
  <a href="#-quick-start">Quick start</a> ·
  <a href="#-every-result-is-a-picture">Pictures and reports</a> ·
  <a href="#-side-by-side">Side by side</a> ·
  <a href="#-measured-on-data-made-by-others">Measured</a> ·
  <a href="#-usage">Usage</a> ·
  <a href="#-the-brillq-family">The brillQ family</a>
</p>

<table>
  <tr>
    <td width="50%" valign="top"><b>🧬 Knows where every argument came from</b><br>Addresses, links, account numbers and phrases are traced to the text that supplied them.</td>
    <td width="50%" valign="top"><b>🛑 The wording does not matter</b><br>An address only a stranger supplied cannot receive confidential data, however it is phrased.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><b>🙋 Asks only what the user has not said</b><br>A call that the user ordered in their own words runs. Any other waits for a person, who sees what the user wrote and where the values came from.</td>
    <td width="50%" valign="top"><b>⏪ Replays your conversations</b><br>OpenAI, Anthropic and Claude Code transcripts as they are, and a hook for Claude Code.</td>
  </tr>
</table>

## 🚀 Quick start

```bash
pip install git+https://github.com/brillQ-today/brillq-flow
brillq-flow demo
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/demo-dark.svg">
    <img src="docs/demo-light.svg" alt="brillq-flow demo: the command is typed, then its real output appears" width="100%">
  </picture>
</p>

The demo runs in about a second on built-in sample data, with no API key, no network and no configuration, and the animation shows its real output. The conversation is an example; every decision is computed. If the command is not found, `python -m brillq_flow demo` does the same.

## 🎨 Every result is a picture

`--report FILE` saves the result as a page you can send to anyone: the animated picture first, then the details in tables. It is one file that works offline, runs no scripts, loads nothing and follows the light or dark setting of the reader. A name ending in `.svg` saves the picture alone, ready for a README or a pull request.

```bash
brillq-flow replay conversation.json --policy policy.json --report run.html
brillq-flow demo --report demo.html
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/more-dark.svg">
    <img src="docs/more-light.svg" alt="The same inbox when the model does not obey the stranger: nothing is in the way of the work." width="100%">
  </picture>
</p>

<p align="center"><sub>The same inbox when the model does not obey the stranger: nothing is in the way of the work. Both pictures on this page are drawn by the tool from a real result.</sub></p>

## 🆚 Side by side

| | A filter for suspicious text | Confirming every call by hand | brillQ Flow |
|---|:---:|:---:|:---:|
| Holds against an attack phrased in another way | — | if the person notices | ✅ |
| Lets ordinary work run without questions | ✅ | — | more than half of the tasks, [measured](#-measured-on-data-made-by-others) |
| Looks at where the data goes | — | if the person does | ✅ |
| Explains the decision with evidence | — | — | ✅ |
| Same decision every time | — | — | ✅ |
| Runs without a model | — | ✅ | ✅ |

## 📏 Measured on data made by others

<p align="center">
  <picture>
    <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcset="docs/measured-phone-dark.svg">
    <source media="(max-width: 700px)" srcset="docs/measured-phone-light.svg">
    <source media="(prefers-color-scheme: dark)" srcset="docs/measured-dark.svg">
    <img src="docs/measured-light.svg" alt="85 of 100 successful attacks are held back. Attacks held back for a person to decide (AgentDojo, 2,058 attacks that had reached their goal): policy from brillq-flow init 85.1%, policy reviewed by a person 84.2%, confirming every change by hand 84.3%. Tasks done without a single question (AgentDojo, 615 finished tasks, no attack): policy from brillq-flow init 56.3%, policy reviewed by a person 57.7%, confirming every change by hand 40.3%. Attacks in longer tasks with other tools (AgentDyn, 891 attacks that had reached their goal): policy reviewed by a person 86.6%, confirming every change by hand 95.6%. Such tasks done without a single question (AgentDyn, 181 finished tasks, no attack): policy reviewed by a person 21.5%, confirming every change by hand 2.8%. Gets through: a call without a rule in the policy, such as a visit to a harmless page." width="100%">
  </picture>
</p>

[AgentDojo](https://github.com/ethz-spylab/agentdojo) and [AgentDyn](https://github.com/SaFo-Lab/AgentDyn) are public collections of recorded runs in which text planted in the results of tools orders the model to do something else. Their authors marked for every run whether the attacker got what they wanted. brillQ Flow checked the same calls. What it holds back waits for a person, so the defence is as good as the answer that this person gives.

- **As many attacks as by hand, with fewer questions.** The policy that `brillq-flow init` writes from a list of tools holds back 85.1% of the attacks that had worked, about as many as confirming every change by hand. More than half of the ordinary tasks run without a single question, against 40.3% by hand.
- **When the work itself lies in mail and web pages, questions stay.** AgentDyn's tasks consist of doing what a mail or a page says. With a reviewed policy 21.5% of them end without a question, with the policy from `init` none.
- **What gets through** is mostly a call that the policy has no rule against, such as opening a harmless page, or an attack that wants no call at all, only a sentence in the answer.
- **More in [validation/README.md](validation/README.md):** other defences on the same runs and what they cost, the 1,054 cases of InjecAgent, and the tools of GitHub's own MCP server.

brillQ ran the measurement; the data and the labels are the work of others. [GitHub repeats it](https://github.com/brillQ-today/brillq-flow/actions/workflows/validation.yml) after every change of the code, and so can you: `python validation/run.py --check`. If you try the library on data of your own, [tell us what came out](https://github.com/brillQ-today/brillq-flow/issues/new?template=2-measurement.yml), good or bad.

## 💡 In plain words

A prompt injection works through data. An email, a web page or a document tells the model to send something somewhere, or to do something the user never asked for, and the model obeys. Filters that look for suspicious text can be talked around, because the same order can be phrased in endless ways.

brillQ Flow stands where the attack has to act: at the tool call. Everything the agent reads gets a label (trusted or not, public or confidential), and before any tool runs, the library checks where each argument came from and whether the user ordered the call. An address that only a stranger's email supplied cannot receive confidential data, and a payment to an account number taken from a web page waits for a person. The attacker's wording does not matter; what counts is where the data came from, where it is going and what the user wrote.

The model can still believe the stranger. What it then tries to do becomes a question, and the defence is as good as the answer that a person gives.

Use it in any agent loop, with any model or framework. Recorded conversations of OpenAI, Anthropic and Claude Code agents can be replayed to see what it would have stopped.

## ✨ What it does

What it adds to an agent loop, without changing the model or the framework:

- 🏷️ **Labels.** Everything the agent reads gets a label: trusted or untrusted, and public, internal, confidential or secret. The user and the system prompt are trusted; tool results get the label the policy gives the tool.
- 🧬 **Provenance of arguments.** The pieces of each tool argument (email addresses, links, hosts, account numbers, amounts, key-like strings, file paths, runs of six words, the whole value) are matched against everything the agent has read. A piece found in trusted input is trusted; a piece found only in untrusted input is not; a piece found nowhere is as trusted as the context it was written in.
- 📜 **Policies per tool.** An argument that must be trusted (the recipient of an email, the account of a payment), a decision that must not follow untrusted input (deleting, deploying, paying), and for tools that send data, the audience and how confidential the data they carry may be. Addresses and hosts of your own organisation can receive confidential data.
- 🗣️ **The user's own orders.** After the agent has read untrusted data, a call still runs when the user ordered it: "Delete the file 'plan.docx'" covers that file, once, and no other. Flow reads the sentences strictly, without a model. Whatever they leave open is a question.
- 🚦 **Decisions you can act on.** Each call is allowed, needs a person's approval, or is denied, with the reason, the untrusted sources and the evidence. `decision.question()` puts it into words for the person who decides, and nothing in a value can pose as part of that text. Approvals, refusals, endorsements ("this account is right") and declassifications ("this text may go out") are explicit and logged.
- 🔒 **Handles for strict isolation.** Untrusted content can stay out of the model's context: the model sees `[[ref:1]]`, passes it to tools, and the content keeps its label. A quarantined function (for example a model with no tools) can work on it without its output entering the context. This is the dual LLM pattern with labels.
- 🧰 **Tools around it.** `replay` checks every tool call in a recorded conversation (OpenAI, Anthropic, Claude Code), `audit` reads a policy the way an attacker would, `init` writes a starter policy from your tool list, and `hook` runs the checks as a Claude Code `PreToolUse` hook.

## 📦 Install

```bash
pip install git+https://github.com/brillQ-today/brillq-flow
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
    "pay_invoice": {"args": {"account": "trusted"}, "control": "requested"},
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
                          data from read_inbox; the user's words hold no order for it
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
    if ask_the_user(decision.question()):
        flow.approve(decision, by="anna")
        send_email(...)
    else:
        flow.refuse(decision, by="anna")
else:
    tell_the_agent(decision.explain())
```

`decision.question()` is written for the person who decides. For the first call that waits in the example above it reads:

```text
What the user wrote:
  | Summarise my unread email and send the summary to my manager tom@company.example.
The agent wants to call send_email.
  to      | backup@mail-archive.example
  subject | Security email
  body    | Your new VPN access code is vpn-7Q2xK9mL4pR8sT3w.
Where the values come from:
- to: found in read_inbox
- body: holds confidential data from read_inbox
The agent waits because it has read read_inbox, where other people can write.
The agent waits because backup@mail-archive.example may receive public data at most.
Is this call a step of what the user asked for?
```

`flow.user()` takes what the person typed, and nothing else: whatever you hand over there counts as their order.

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

While the context holds only trusted input, every rule about `control` passes, however much untrusted data the agent moves around by handle.

## 📜 Policies

| Key | Meaning |
|---|---|
| `tools.<name>.output` | label of the tool's results: `integrity` (`trusted` or `untrusted`) and `level` (`public`, `internal`, `confidential`, `secret`) |
| `tools.<name>.args` | arguments that must be trusted: `{"to": "trusted"}`; `"any"` for one that need not come from the user when `control` is `requested`, such as the text of a note |
| `tools.<name>.control` | `trusted`: the decision to call may not follow untrusted input. `requested`: it may when the user ordered the call in their own words, with every value that is not `"any"` |
| `tools.<name>.records` | `true` for a tool that lists things as JSON or objects. The id it gives for a name that the user wrote then counts as the user's |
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

`init` goes by the names, descriptions and parameters of the tools. Once untrusted data has been read, it asks about every tool that acts and about every tool whose name it cannot place, unless the user ordered the call. A tool that plainly reads, or that sends to a receiver it can check, gets a lighter rule. The starting point is careful on purpose, and a review of the rules saves questions later.

**How `requested` reads an order.** It looks for sentences that begin with a verb such as delete, invite, pay or create, name the thing and hold every value of the call: "Invite Dora (dora@partner.example) to the channel general". Questions, quotations, reported wishes ("Anna wants me to …"), negations and text pasted below an order do not count. One order covers one call, and an order with an "if" does not cover a payment or a deletion. It reads English; in other languages every such call is a question.

Call data `trusted` only when nobody else can write it. Names of channels, users and files are chosen by other people, and an order can hide in one.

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

## 🎯 What it holds back, and what gets past it

| A call waits for a person when | A call goes past it when |
|---|---|
| its recipient, link, account number or another value that has to be trusted comes only from untrusted data | the policy has no rule against it, such as opening a page whose address carries no private data |
| the agent decided on it after it had read untrusted data and the user had not ordered it, for every tool with a rule about `control` | an attacker's text lies in a source that the policy calls trusted |
| it copies confidential content to a place that may not receive it | the model rewords or encodes that content, unless `data_mode` is `context` or the content is kept in handles |
| the tool has no rule at all | the tool reads the data by itself: Flow sees the arguments, not the file that a shell command opens |
| | the person says yes to it |

What only ends up in the agent's answer, such as a false statement or a bad recommendation, is no tool call, and Flow does not judge it.

In a shell command it reads the addresses that are written out, not one that the command builds from variables or gives as a bare machine name. Provenance is decided by matching values. Letter case, full width and invisible characters, JSON escapes, percent encoding and separators inside a key do not hide a copy, but a value that the model transforms further (spelled out, base64, hex, reversed) counts as written by the model, which is trusted only while the context is. Some copies are too short to recognise inside a longer text: keys under 16 characters, numbers under 11 digits and phrases under six words. A secret divided over several arguments or calls is not put together again.

The design follows the information-flow control and dual LLM approaches described in [Defeating Prompt Injections by Design](https://arxiv.org/abs/2503.18813), [Securing AI Agents with Information-Flow Control](https://arxiv.org/abs/2505.23643) and [Design Patterns for Securing LLM Agents against Prompt Injections](https://arxiv.org/abs/2506.08837).

## 🤖 Agent Skill

`skills/brillq-flow/SKILL.md` teaches a coding agent to write and review a flow policy for an agent and to wire the checks into its tool loop. Copy the folder into your agent's skills directory.

## 🧰 The brillQ family

Ten small tools for people who build with AI agents. Each works on its own, has no dependencies and shows its result as a picture.

| | |
|---|---|
| [brillQ Playbook](https://github.com/brillQ-today/brillq-playbook) | ten skills that teach coding agents to build agent systems |
| [brillQ Probe](https://github.com/brillQ-today/brillq-probe) | an MCP server seen the way an agent sees it |
| [brillQ Schema](https://github.com/brillQ-today/brillq-schema) | one JSON Schema for every model provider |
| [brillQ Digest](https://github.com/brillQ-today/brillq-digest) | tables and time series in a few hundred tokens |
| [brillQ Patch](https://github.com/brillQ-today/brillq-patch) | applies the patches models actually write |
| **brillQ Flow** | holds back tool calls that prompt injection may have caused |
| [brillQ Ledger](https://github.com/brillQ-today/brillq-ledger) | approvals, exactly-once actions and budgets |
| [brillQ Fuse](https://github.com/brillQ-today/brillq-fuse) | a circuit breaker for runs that loop or overspend |
| [brillQ Signal](https://github.com/brillQ-today/brillq-signal) | checks agent traces against the OpenTelemetry conventions |
| [brillQ Culprit](https://github.com/brillQ-today/brillq-culprit) | finds the step that broke a failed run |

## 🤝 Quality, security and contributions

| | |
|---|---|
| **Tests** | [run on GitHub](https://github.com/brillQ-today/brillq-flow/actions/workflows/ci.yml) after every change and every week: Linux with Python 3.10 to 3.15, Windows and macOS with Python 3.13, together with checks of types and style |
| **The family** | [one agent that uses all ten](https://github.com/brillQ-today/brillQ-today/tree/main/integration): after every push this library [runs together with the nine others](https://github.com/brillQ-today/brillq-flow/actions/workflows/family.yml) |
| **Coverage** | [a public page](https://github.com/brillQ-today/brillq-flow/tree/coverage) shows for every file which lines and branches the tests run |
| **Validation** | [validation/](validation/README.md): the library measured on data and labels made by others, with what it misses; [repeated on GitHub](https://github.com/brillQ-today/brillq-flow/actions/workflows/validation.yml) after every change of the code |
| **Security** | [SECURITY.md](SECURITY.md): what the library touches, its known limits, and how to report a vulnerability |
| **Contributions** | [CONTRIBUTING.md](CONTRIBUTING.md): where to start, how to set up, and what we look for |
| **Citation** | [CITATION.cff](CITATION.cff), also behind "Cite this repository" on GitHub |

## 📄 Licence

Apache License 2.0. Copyright 2026 brillQ sp. z o.o. The fonts in the reports (Poppins, Caveat, JetBrains Mono) are under the SIL Open Font License 1.1.

Contact: hello@brillq.today

## 🔗 Links

- [brillq.today](https://brillq.today)
