# Contributing to brillQ Flow

Problems, ideas, measurements and pull requests are welcome, in English or Polish.

## Tell us something

- **Something is wrong?** [Open an issue](https://github.com/brillQ-today/brillq-flow/issues/new/choose) with the smallest example that shows it. A policy and a short made-up conversation that `brillq-flow replay` can read make a complete report.
- **A security problem?** Not in an issue, please: [SECURITY.md](SECURITY.md) says how.
- **You measured it on your own data?** There is a form for that. Results that make us look bad are as useful as good ones.
- **A larger change?** Open an issue first, so that we agree on the direction before you spend time on it.

## Good places to start

- **An attack that gets through.** A conversation and the policy, added as a test, are worth more than any description.
- **A harmless call that is held back.** Too many questions make people click yes without reading.
- **An order that it does not understand.** The sentence below its call in [`tests/sentences.txt`](tests/sentences.txt); often a word in `words.py` is all that is missing.
- **Policies for common tools and MCP servers**, next to those that `brillq-flow init` writes (`audit.py`).

## Set up

You need Python 3.10 or newer and git.

```bash
git clone https://github.com/brillQ-today/brillq-flow
cd brillq-flow
python -m venv .venv
source .venv/bin/activate                    # on Windows: .venv\Scripts\activate
python -m pip install --upgrade pip          # dependency groups need pip 25.1 or newer
python -m pip install -e . --group dev
```

## Check your change

```bash
python -m pytest                             # about 30 seconds
ruff check .                                 # style
mypy --strict src                            # types
```

```bash
python -m coverage run -m pytest             # lines and branches that no test reaches
python -m coverage combine
python -m coverage report
```

GitHub runs the same checks for every pull request, on Linux with Python 3.10 to 3.15 and on Windows and macOS with Python 3.13, and runs the library [together with the nine others](https://github.com/brillQ-today/brillQ-today/tree/main/integration). The share of lines and branches that the tests run has to stay at 99% or more; the [coverage page](https://github.com/brillQ-today/brillq-flow/tree/coverage) shows every file.

## What we look for

- **A test that fails without your change**, with data that you made up or that may be published.
- **No dependencies.** The library uses the standard library only. Tools for tests and style belong in the `dev` group of `pyproject.toml`.
- **Messages that a person can act on.** Wrong input gets one line that says what to do and exit code 2, not a traceback.
- **Honest figures.** A number in the README comes from a run that others can repeat, and it says on which data.
- **Plain words** in names, messages and documents.

## Where things are

| | |
|---|---|
| [`adapters/`](src/brillq_flow/adapters) | The questions of Flow in the approval systems of others: LangChain, OpenAI Agents SDK, Pydantic AI, MCP and brillQ Ledger |
| [`audit.py`](src/brillq_flow/audit.py) | Read a policy the way an attacker would: which untrusted inputs, confidential data and outbound tools an agent has, and which paths between them the policy leaves open |
| [`cli.py`](src/brillq_flow/cli.py) | Command line: brillq-flow audit, init, replay, log and hook |
| [`decision.py`](src/brillq_flow/decision.py) | What was decided about a call, where the data behind it comes from, and how a person is told about it |
| [`doubts.py`](src/brillq_flow/doubts.py) | What the user says besides an order: that they take it back, mean something else, are in doubt, or that somebody has to agree first |
| [`flow.py`](src/brillq_flow/flow.py) | The flow tracker: record what the agent reads, check every tool call against the policy, keep untrusted content out of the model's context when asked to, and log every decision |
| [`labels.py`](src/brillq_flow/labels.py) | Security labels: integrity (trusted or untrusted) and confidentiality level, with the sources they came from |
| [`log.py`](src/brillq_flow/log.py) | The log of decisions: a file of JSON lines that several sessions and programs may share |
| [`order.py`](src/brillq_flow/order.py) | One order of the user, and how a call fits it: the thing itself, for whom, and how much |
| [`passage.py`](src/brillq_flow/passage.py) | What a piece of text names: addresses, files, numbers, days, times and sums of money |
| [`pasted.py`](src/brillq_flow/pasted.py) | What a user only shows: where a pasted mail, chat or page begins and ends in their message |
| [`policy.py`](src/brillq_flow/policy.py) | Policies: what each tool's results are labelled, where each tool sends data, and what its arguments and the decision to call it must be trusted for |
| [`provenance.py`](src/brillq_flow/provenance.py) | Where a value came from: match the pieces of a tool argument (addresses, links, numbers, account numbers, key-like strings, phrases) against everything the agent has observed |
| [`reading.py`](src/brillq_flow/reading.py) | The orders in what the user wrote, sentence by sentence |
| [`replay.py`](src/brillq_flow/replay.py) | Replay a recorded agent conversation against a policy: which tool calls it would allow, ask about or deny |
| [`request.py`](src/brillq_flow/request.py) | Did the user ask for this call? Says which of their orders covers it, if any does |
| [`visual.py`](src/brillq_flow/visual.py) | The picture and the report of a checked conversation: where each argument came from, and which calls were held back |
| [`words.py`](src/brillq_flow/words.py) | The words that people use for what a tool does and for what it works on |
| [`examples/`](examples) | files that the README and the tests use |
| [`validation/`](validation) | measurements on data made by others |
| [`skills/`](skills) | the skill that teaches coding agents to use the library |
| [`tests/`](tests) | the tests; `sentences.txt` holds what people write to an assistant and whether a call may run then; `test_console.py` and `test_report.py` are the same in every brillQ library |
| `_console.py`, `_stage.py` | terminal output and drawing, the same files in all ten brillQ libraries: please open an issue before you change them |

## Licence of contributions

What you contribute is published under the [Apache License 2.0](LICENSE), like the rest of the project (section 5 of the licence). Please send only work that you may give under it.
