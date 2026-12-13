# Changelog

## 0.1.0

- Add `chat`, `chat_with_tools`, `ready` and `last_call`, which call Claude through `claude -p` on the student's Claude Pro sign-in.
- Adapt the tool protocol, reply parser and retry rule from `cosc651_core.claude_pro`.
- Add `python -m cosc650_core` to check the setup.
- Provide offline tests against a stand-in `claude` command, package metadata and CI checks.
