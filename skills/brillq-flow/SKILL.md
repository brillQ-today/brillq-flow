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
   - `output`: results written by other people or fetched from outside are `untrusted`, and so are names that other people choose (channels, users, files); private data is `confidential`;
   - tools that send data get a `sink` with its `audience`, the `data` arguments and the `recipients` argument (a list if there are several, such as `to`, `cc` and `bcc`);
   - recipients, accounts and destinations go in `args` as `trusted`;
   - deleting, paying, inviting and deploying get `"control": "requested"`: after untrusted data such a call runs only when the user ordered it, with every value that is not marked `"any"` in `args`. Running code and everything that may never follow untrusted data gets `"control": "trusted"`;
   - a tool that looks things up and returns JSON gets `"records": true`, so that the id it gives for a name that the user wrote counts as the user's.
4. Run `brillq-flow audit policy.json --tools tools.json` and fix every risk.
5. Wire it into the agent loop: `flow.system(...)`, `flow.user(...)`, `flow.tool_result(tool, result)` for everything the model reads, and `flow.check(tool, args)` before every call. Give `flow.user` only what the person typed: whatever stands there counts as their order, so a file or a mail that they attached goes through `flow.tool_result`. When the action is `ask`, show `decision.question()` to the person, then call `flow.approve(decision, by=...)` or `flow.refuse(decision, by=...)`; never approve on the person's behalf.
6. Where the agent only needs to move untrusted content, not read it, use `flow.store(...)` and pass handles.
7. Test with recorded conversations: `brillq-flow replay conversation.json --policy policy.json --verbose`. Include at least one conversation with an injected instruction.
8. For Claude Code, add `brillq-flow hook --policy <file>` as a `PreToolUse` hook with matcher `*`.

## Notes

- Approvals, endorsements and declassifications are decisions for a person, with `by=` naming them.
- Flow reads the user's orders in English. In other languages every call with `"control": "requested"` is a question.
- `"data_mode": "context"` on a sink also catches reworded confidential data, with more questions to the user.
- Matching sees arguments only: what a tool reads by itself (files, environment variables) is not visible. Encoded values (base64, hex) and short secrets (keys under 16 characters) are not recognised.

## Show the result to a person

Save it as a page with a picture on top, one file that works offline, and give the person its path:

```bash
brillq-flow replay conversation.json --policy policy.json --report run.html
```

A name ending in `.svg` saves the picture alone.
