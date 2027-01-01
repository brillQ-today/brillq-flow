# Security of brillQ Flow

brillQ Flow checks every tool call of an agent and holds back those that untrusted data may have caused, or that carry confidential data to a place that may not have it. A security problem here is a tool call that goes through although the policy forbids it.

## Report a vulnerability

Please do not open a public issue for it. Write to [hello@brillq.today](mailto:hello@brillq.today?subject=Security%20of%20brillq-flow), or use **Report a vulnerability** on the [security page](https://github.com/brillQ-today/brillq-flow/security) where GitHub shows that button.

A good report names the commit or version you used, the smallest input that shows the problem (made-up data, please), what happens, and what an attacker gains by it.

We aim to answer within five working days, to say whether we can repeat the problem and what happens next. The correction comes with a test that fails without it, and with your name in the changelog if you want it there. The date of publication is agreed with you.

## Versions we look after

The `main` branch and the latest release.

## What counts as a vulnerability

- an argument that has to be trusted, is copied from untrusted data as it stands, and is allowed;
- confidential content copied into a call that may not carry it, and allowed;
- an approval that counts for another call or for other arguments than the person saw, also through one of the adapters;
- text of a tool, or text in the user's message that is marked as somebody else's, that counts as the user's order;
- a question to a person that hides or forges a part of the call;
- the Claude Code hook letting a call pass because the check itself failed;
- content kept behind a handle (`store`, `quarantine`) that reaches the model without `reveal`.

In every brillQ library also: a report page that runs a script or loads something, input that reaches the terminal as a control sequence, and a small input that keeps the tool busy without end or fills the memory.

## What it touches

| | |
|---|---|
| Network | none |
| Files | reads the policy and the conversation you name, in the hook the session transcript that the event names; `log_file`, `save_log` and `--log` add to the file you name, `export_log` replaces it. The values of the arguments stay out of it unless `log_values=True`, but the reasons name the receivers of confidential data. Writes the report you ask for |
| Programs | none |
| Environment | `NO_COLOR`, `FORCE_COLOR`, `CLICOLOR_FORCE` and `TERM` for the colours, `BRILLQ_DEBUG` to show full errors |
| Data run as code | never: no `eval`, `exec` or `pickle` |
| Other packages | none at run time. Each module in `brillq_flow.adapters` imports the package that it is for |

## Known limits

These follow from how the library works. They are not vulnerabilities, and the [README](README.md) has more of them; ideas for narrowing them are welcome as ordinary [issues](https://github.com/brillQ-today/brillq-flow/issues).

- **A value that the model rewords, spells out, encodes or reverses counts as written by the model**, which is trusted only while the context is.
- **Short copies inside a longer text are not recognised**: keys under 16 characters, numbers under 11 digits, phrases under six words.
- **It sees the arguments, not what a tool does with them.** A shell command that sends a file it opens itself, or an address that it puts together from variables, goes past the check.
- **Whoever controls a page or an entry that the user's order points at controls the value**, such as the address on "her page". `"control": "trusted"` switches that off.
- **A pasted text without any sign counts as the user's own.** Flow recognises such a text by quotation marks, code fences and tags, by the header of a mail and by the words around it, in English. A program that knows what was pasted hands it over with `flow.tool_result("paste", text)`.
- **An argument that the policy marks `"any"` may hold anything**, the attacker's words included. Flow checks only that what the user dictated for it is there.
- **The policy decides.** `brillq-flow audit` lists the paths that a policy leaves open.
- **The log is a plain file.** Who can write to it can change it, and nothing in it proves that it is complete.

## Where the code comes from

Install brillQ Flow from [this repository](https://github.com/brillQ-today/brillq-flow). Releases on PyPI are built here, by the [release workflow](.github/workflows/release.yml), and PyPI names this repository as the publisher of each file. A package called `brillq-flow` that does not show this, or that lies in another place, is not ours.
