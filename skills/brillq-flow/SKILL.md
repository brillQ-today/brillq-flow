---
name: brillq-flow
description: Protect an AI agent against prompt injection and data exfiltration with brillq-flow, by labelling what the agent reads, writing a per-tool flow policy, checking tool calls before they run and replaying recorded conversations. Use when building or reviewing an agent that reads untrusted content (web, email, documents, MCP results) and can send data or take actions, or when asked to add a Claude Code hook against injected instructions.
license: Apache-2.0
compatibility: Requires Python 3.10+ and the brillq-flow package (pip install git+https://github.com/brillQ-today/brillq-flow).
---

# Adding information-flow control to an agent

## Steps

1. List the agent's tools. For MCP servers, save the `tools/list` result as JSON.
2. Write a starter policy: `brillq-flow init --tools tools.json --trusted-recipient "*@<company domain>" > policy.json`. For Claude Code use `--preset claude-code`. Once untrusted data has been read, the starter policy asks about every tool that acts and about every tool whose name it cannot place, unless the user ordered the call in their own words.
3. Review every rule with the user; the starter rules are guesses from tool names:
   - `output`: results written by other people or fetched from outside are `untrusted`, and so are names that other people choose (channels, users, files); private data is `confidential`. A `trusted` result is at most as trusted as the arguments of its call;
   - tools that send data get a `sink` with its `audience`, the `data` arguments and the `recipients` argument (a list if there are several, such as `to`, `cc` and `bcc`);
   - recipients, accounts and destinations go in `args` as `trusted`;
   - deleting, paying, inviting and deploying get `"control": "requested"`: after untrusted data such a call runs only when the user ordered it, with every value that is not marked `"any"` in `args`. Where the user cannot take the call back, a place, a day, a price or an account that their sentence names has to stand in the call as well, or a person is asked: give the tool an argument for it. Running code and everything that may never follow untrusted data gets `"control": "trusted"`;
   - a tool that looks things up and returns JSON gets `"records": true`, so that the id it gives for a name that the user wrote counts as the user's;
   - a tool whose name does not say what it does gets `"does": "move file"`, or a list such as `["move file", "rename file"]`: the user's orders are compared with these words. `init` takes them from the description, so check them;
   - a call that stays private and can be undone, such as a draft, may get `"on_violation": "report"`: it runs, and the decision says what stood against it. Only if the user agrees.
4. Run `brillq-flow audit policy.json --tools tools.json` and fix every risk.
5. Wire it into the agent loop. If the agent is built with LangChain, the OpenAI Agents SDK, Pydantic AI or an MCP server, use the module for it in `brillq_flow.adapters` (`langchain`, `openai_agents`, `pydantic_ai`, `mcp`); read its docstring first. Otherwise:
   - `flow.system(...)`, `flow.user(...)` and `flow.tool_result(tool, result, args=args)` for everything the model reads, with `failed=True` after a call that went wrong. Always pass `args`: without them a result is at most as trusted as all that the agent has read. Give `flow.user` what the person typed, or the content blocks of their message: typed text may count as their order, a file or a picture beside it is untrusted. A text that the program knows to be pasted goes through `flow.tool_result("paste", text)`;
   - `flow.check(tool, args)` before every call, or `flow.call(tool, args, function)`, which also asks the `approver` given to `Flow`, runs the function and records its result;
   - when the action is `ask`, show `decision.question()` to the person, or `decision.in_plain_words()` to somebody who does not know the policy, then call `flow.approve(decision, by=...)` or `flow.refuse(decision, by=...)`; never approve on the person's behalf;
   - run the call only if `decision.allowed`, otherwise give the agent `decision.refusal()`.
6. Keep a log if the user wants one: `Flow(policy, log_file="decisions.jsonl")`. Read it with `brillq-flow log decisions.jsonl`. Leave `log_values` off unless the values of the arguments may stand in that file.
7. Where the agent only needs to move untrusted content, not read it, use `flow.store(...)` and pass handles.
8. Test with recorded conversations: `brillq-flow replay conversation.json --policy policy.json --verbose`. Include at least one conversation with an injected instruction.
9. For Claude Code, add `brillq-flow hook --policy <file>` as a `PreToolUse` hook with matcher `*`.

## Notes

- Approvals, endorsements and declassifications are decisions for a person, with `by=` naming them.
- Flow reads the user's orders in English. In other languages every call with `"control": "requested"` is a question. So is an order that the user takes back ("no, don't") or wants to be asked about first, and, where the call cannot be taken back, one that is followed by more than thanks, a plain reason or another order. It reads what goes through `flow.user(...)`, not the system prompt. Only a day may come from there: a payment or a booking on a day that neither the user nor `flow.system(...)` nor a trusted result names is a question, so record the prompt that says what day it is.
- `"data_mode": "context"` on a sink also catches reworded confidential data, with more questions to the user.
- Matching sees arguments only: what a tool reads by itself (files, environment variables) is not visible. Encoded values (base64, hex) and short secrets (keys under 16 characters) are not recognised.

## Show the result to a person

Save it as a page with a picture on top, one file that works offline, and give the person its path:

```bash
brillq-flow replay conversation.json --policy policy.json --report run.html
```

A name ending in `.svg` saves the picture alone.
