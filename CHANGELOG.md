# Changelog

## 0.1.0

First public release.

- Labels with integrity and four confidentiality levels; context label of everything the model has read.
- Provenance of tool arguments by matching addresses, links, hosts, account numbers, amounts, key-like strings, paths, phrases and whole values against everything observed.
- Per-tool policies: trusted arguments, trusted or requested control, sinks with audiences, data arguments, recipients and data modes; trusted recipient patterns; patterns in tool names.
- The user's own orders: with `"control": "requested"` a call runs after untrusted data when the user ordered it in their own words, with its values, once. A strict reader of English sentences decides, without a model. With `"records": true` the id that a tool lists for a name that the user wrote counts as the user's.
- `Flow` with `check`, `call`, `guard`, approvals, refusals, endorsements, declassifications and a decision log.
- `Decision.question()`: what the user wrote, the call with its values, where these come from and why the call waits, in plain words for the person who decides. Values cannot pose as part of the text, and letters that only look Latin are pointed out.
- Handles (`store`, `resolve`, `reveal`, `quarantine`) to keep untrusted content out of the model's context.
- `replay` for OpenAI Chat Completions, OpenAI Responses, Anthropic Messages, Claude Code transcripts and plain events.
- `audit`, starter policies from tool lists that ask about every tool whose name they cannot place, a Claude Code preset and a Claude Code `PreToolUse` hook.
- Measured on recorded attacks of AgentDojo and AgentDyn, on InjecAgent and on the tools of GitHub's MCP server (`validation/`).
- Example policy and conversation in `examples/`, Agent Skill in `skills/brillq-flow`.
- `brillq-flow demo`: a tour on built-in sample data that needs no setup, and an overview when the command is run without arguments.
- Coloured output on terminals (switched off by `NO_COLOR`), one-line messages instead of tracebacks for wrong input, and `python -m brillq_flow` as a second way to start the tool.
- Visual reports: `brillq-flow replay conversation.json --policy policy.json --report run.html` saves the result as an animated picture (`.svg`) or a self-contained page (`.html`), in light and dark.
