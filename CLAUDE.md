# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

This repo is public.

## Commands

The course master's environment does not include this package. Use a fresh worktree and a unique owned run root under `D:\codex\tmp`, following the parent workspace's storage and cleanup instructions. Put the virtual environment, temporary files, distributions and downloaded caches under that run root. Set `TEMP`, `TMP`, `DOTNET_CLI_HOME`, `NUGET_PACKAGES` and `npm_config_cache` there before running tools. The commands below use `$runRoot` for that verified directory.

```powershell
C:\Python311\python.exe -m venv "$runRoot\venv"
& "$runRoot\venv\Scripts\python.exe" -m pip install -e ".[dev]"
& "$runRoot\venv\Scripts\python.exe" -m pytest --basetemp "$runRoot\pytest" -o "cache_dir=$runRoot\pytest-cache"
& "$runRoot\venv\Scripts\python.exe" -m pytest tests/test_fake_cli.py
& "$runRoot\venv\Scripts\python.exe" -m ruff check .
& "$runRoot\venv\Scripts\python.exe" -m ruff format --check .
& "$runRoot\venv\Scripts\python.exe" -m build --outdir "$runRoot\dist"
& "$runRoot\venv\Scripts\python.exe" -m twine check --strict "$runRoot\dist\*"
```

CI (`.github/workflows/ci.yml`) runs Ruff and the offline tests on Python 3.11 and 3.13 on Ubuntu and on 3.11 on Windows and macOS, then on Ubuntu builds both distributions, runs `twine check` and imports the installed wheel from outside the checkout.

## Architecture

`cosc650_core/claude_pro.py` runs each request as `claude -p --output-format json` from an empty temporary folder, with built-in tools, setting sources, MCP servers, slash commands and session persistence switched off and the system prompt passed in a file. The child environment drops `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `CLAUDECODE` and sets `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` and `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`. `ready()` reads `claude auth status --json` in that environment. `chat()` sends a single user message verbatim and flattens longer conversations into a transcript. `chat_with_tools()` emulates tool calling with `cosc-651-core`'s JSON protocol and returns an OpenAI-shaped assistant message, retrying a garbled reply up to three times. `__main__.py` is the setup check. `setup_token.py` (https://github.com/craigtrim/COSC-650-CORE/issues/3) has `create_token()`, which runs `claude setup-token` under `pty.fork()` in a 50 by 1000 window with `_child_env()` minus `CLAUDE_CODE_OAUTH_TOKEN`, shows the sign-in link, reads the code with `input()` and returns the token without printing it, and `check_token()`, which sends one request through `_run_claude(..., token=...)`. The pty modules are imported inside `create_token`, so importing the package works on Windows. `tests/fake_claude.py` stands in for `claude` in `tests/test_fake_cli.py`.

Releases go to PyPI as `cosc-650-core`; the version is set in `pyproject.toml` and recorded in `CHANGELOG.md`, and `__version__` reads it from installed metadata.
