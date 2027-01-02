# Changelog

## 0.1.0

First public release.

- Labels with integrity and four confidentiality levels; context label of everything the model has read.
- Provenance of tool arguments by matching addresses, links, hosts, account numbers, amounts, key-like strings, paths, phrases and whole values against everything observed.
- Per-tool policies: trusted arguments, trusted or requested control, sinks with audiences, data arguments, recipients and data modes; trusted recipient patterns; patterns in tool names; `does` for a tool whose name does not say what it does (`"move file"` for `mv`).
- The user's own orders: with `"control": "requested"` a call runs after untrusted data when the user ordered it in their own words, with its values, once. A strict reader of English sentences decides, without a model. It also reads a wanted result ("I need the file deleted"), what the next sentence adds ("Call it 'Apollo'") and arguments that say what a call does (`state="closed"`). With `"records": true` the id that a tool lists for a name that the user wrote counts as the user's.
- What an order covers: a name counts whole ("plan" is not 'plan.docx'), an "it" stands for the thing that was named last, a value counts for what it stands there for (the number of an invoice is no amount), and of several amounts only the one that is ordered does ("50 EUR of the 200 EUR"). A switch has to be set as the user said, and a text that they dictate has to stand in the call. Where something is paid, deleted, given away or run, the order has to be about the thing itself.
- What is no order: what a sentence tells about others or about a text, what follows a colon, a dash or a line break in a comment or a mail, and a mail, a chat or a page that the user pastes, which the words, marks, tags, fences and headers around it show. An order that the user takes back ("no, don't") or corrects ("sorry, I mean file 13"), or that waits for a yes ("but ask me first"), does not count until they give it again. Neither does one to pay, delete, send or run something when a condition, a later time, a doubt or a remark that the reader does not understand goes with it.
- An order may point at a value: the only address on a page that the user names, the participants of an entry, the one list entry with a given beginning, a person in a trusted list. Where two would fit, none does.
- `Flow` with `check`, `call`, `acall`, `guard`, approvals, refusals, endorsements and declassifications.
- One approver for all questions, plain or asynchronous: it returns `True`, `False` or an `Answer` with a note or other arguments, which are decided again. No answer within `wait` seconds is a no. After a no, exactly the same call is refused without a question until the user writes something else.
- Adapters that put the questions into LangChain and LangGraph, the OpenAI Agents SDK, Pydantic AI, MCP servers and brillQ Ledger (`brillq_flow.adapters`).
- A log that holds every decision once: `log_file=` writes each one as soon as it is made, `save_log` adds what a file does not hold yet, `export_log` replaces a file with a full copy in one step. Numbers go on after a restart, each record names its session, programs that write at the same time do not mix their records, and a line that a crash has cut off is reported. `read_log` and `brillq-flow log` read it.
- `Decision.question()`: what the user wrote, the call with its values, where these come from and why the call waits, for the person who decides. Values cannot pose as part of the text, and letters that only look Latin are pointed out.
- `Decision.in_plain_words()`: the same in a few sentences for somebody who does not know the policy. All sentences stand in one table, `WORDS`, that can be replaced. `together` makes one question of several calls of one tool.
- `Decision.sources`: the message, page or tool result behind a decision, the one that decides first, with the argument, the part of its value, the place, a short quotation and the rule of the policy. `refusal()` tells the agent why a call did not run.
- Handles (`store`, `resolve`, `reveal`, `quarantine`) to keep untrusted content out of the model's context.
- `"on_violation": "report"`: a call that stays private and can be undone runs, and the decision says what stood against it.
- `replay` for OpenAI Chat Completions, OpenAI Responses, Anthropic Messages, Claude Code transcripts and plain events.
- `audit`, starter policies from tool lists that ask about every tool whose name they cannot place and take from its description what it does, a Claude Code preset and a Claude Code `PreToolUse` hook.
- Measured on recorded attacks of AgentDojo and AgentDyn, next to LangChain's `HumanInTheLoopMiddleware`, with the answers of five open models to the questions, on InjecAgent, on the tools of GitHub's MCP server and on the orders in 194 conversations written by others (`validation/`).
- Example policy and conversation in `examples/`, Agent Skill in `skills/brillq-flow`.
- `brillq-flow demo`: a tour on built-in sample data that needs no setup, and an overview when the command is run without arguments.
- Coloured output on terminals (switched off by `NO_COLOR`), one-line messages instead of tracebacks for wrong input, and `python -m brillq_flow` as a second way to start the tool.
- Visual reports: `brillq-flow replay conversation.json --policy policy.json --report run.html` saves the result as an animated picture (`.svg`) or a self-contained page (`.html`), in light and dark.
