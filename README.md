# COSC-650: Core

[![PyPI version](https://img.shields.io/pypi/v/cosc-650-core)](https://pypi.org/project/cosc-650-core/)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://pypi.org/project/cosc-650-core/)
[![CI](https://github.com/craigtrim/COSC-650-CORE/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/craigtrim/COSC-650-CORE/actions/workflows/ci.yml)
[![License](https://img.shields.io/pypi/l/cosc-650-core)](https://github.com/craigtrim/COSC-650-CORE/blob/master/LICENSE)

The Claude Pro adapter for COSC-650, Applied LLM Systems at Maryville University. From Week 3 the course notebooks call Claude through it, signed in to each student's own Claude Pro plan through Claude Code. Student starters live in [COSC-650-LABS](https://github.com/craigtrim/COSC-650-LABS), with direct Google Colab links. Canvas holds the assignment requirements and links to those notebooks.

## Install

Use Python 3.11 or later, and run this again to get the latest release:

```bash
python -m pip install --upgrade cosc-650-core
```

A course notebook's first code cell installs it with `%pip install -q --upgrade cosc-650-core`.

## Sign in

Install [Claude Code](https://code.claude.com/docs/en/setup) and sign in with your Claude Pro account by running `claude auth login`. In Google Colab, create a token on your own computer with `claude setup-token` and store it as the Colab secret `CLAUDE_CODE_OAUTH_TOKEN`; the notebook's first cell copies it into the environment. If you can't run a terminal on your own computer, create the token in Colab instead (below). Check the setup with:

```bash
python -m cosc650_core
```

Add `--call` to send one short request, which counts against your plan.

## Create a token in Colab

<!-- https://github.com/craigtrim/COSC-650-CORE/issues/3 -->
The optional notebook [`week-00/claude_pro_token.ipynb`](https://colab.research.google.com/github/craigtrim/COSC-650-LABS/blob/main/week-00/claude_pro_token.ipynb) in COSC-650-LABS installs Claude Code and runs these two functions:

```python
from cosc650_core import check_token, create_token

token = create_token()
print(check_token(token))
```

`create_token()` shows the Claude sign-in link, asks for the code the sign-in page gives you and returns the token without printing or storing it. `check_token()` replies `ready` when the token works. It runs on Linux and macOS, Colab included; on Windows, run `claude setup-token` in a terminal instead.

## Use the adapter

```python
from cosc650_core import chat, last_call, ready

if ready():
    print(chat([{"role": "user", "content": "Name one cause of hallucination."}]))
    print(last_call()["resolved_model"])
```

`chat(messages)` takes OpenAI-style messages and returns the reply text, or `None` when Claude Code is not signed in, so a notebook can fall back to its labeled fixtures. `chat_with_tools(messages, tools)` returns one OpenAI-shaped assistant message, with `tool_calls` when Claude asks for a tool; your loop runs the tool and sends back a `{"role": "tool", ...}` message. `last_call()` reports the requested and resolved model, token counts, duration, turns and Claude Code's API-price estimate, which is not a charge on a Pro plan. The default model is `sonnet`.

Each call runs `claude -p` from an empty temporary folder with Claude Code's tools, settings, MCP servers, slash commands, saved sessions, CLAUDE.md files and auto memory turned off. `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `CLAUDECODE` are left out of the call, so it uses your Claude Pro sign-in and counts against that plan's usage limits. The tool protocol, reply parser and retry rule come from [cosc-651-core](https://github.com/craigtrim/COSC-651-CORE).

## Develop

From a virtual environment in a checkout:

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check .
python -m ruff format --check .
python -m build
```

The tests run offline against a stand-in `claude` command and make no Claude requests. They cover the adapter contract from [COSC-650#36](https://github.com/craigtrim/COSC-650/issues/36), including credential removal and provider changes after a successful sign-in check. See [CHANGELOG.md](https://github.com/craigtrim/COSC-650-CORE/blob/master/CHANGELOG.md) for changes. The package is released under the [MIT license](https://github.com/craigtrim/COSC-650-CORE/blob/master/LICENSE).
