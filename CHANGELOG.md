# Changelog

## 0.2.0

- Add `create_token()`, which runs `claude setup-token` from a notebook cell and returns the token, for students who can't run a terminal ([#3](https://github.com/craigtrim/COSC-650-CORE/issues/3)).
- Add `check_token()`, which sends one short request signed in with a token.
- `_run_claude` takes an optional keyword-only `token`; `chat` and `chat_with_tools` are unchanged.

## 0.1.0

- Add `chat`, `chat_with_tools`, `ready` and `last_call`, which call Claude through `claude -p` on the student's Claude Pro sign-in.
- Adapt the tool protocol, reply parser and retry rule from `cosc651_core.claude_pro`.
- Add `python -m cosc650_core` to check the setup.
- Provide offline tests against a stand-in `claude` command, package metadata and CI checks.
