import json
import re
import subprocess
from pathlib import Path

import pytest

from cosc650_core import claude_pro


@pytest.fixture(autouse=True)
def isolated_cli(monkeypatch, tmp_path):
    environment = {
        "TEMP": str(tmp_path),
        "TMP": str(tmp_path),
        "CLAUDE_CODE_OAUTH_TOKEN": "test-oauth-placeholder",
        "ANTHROPIC_API_KEY": "test-api-placeholder",
        "ANTHROPIC_AUTH_TOKEN": "test-auth-placeholder",
        "CLAUDECODE": "test-parent-placeholder",
        "COURSE_TEST_SETTING": "keep-this-setting",
    }
    monkeypatch.setattr(claude_pro.os, "environ", environment)
    monkeypatch.setattr(claude_pro.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(claude_pro.shutil, "which", lambda command: "test-claude.exe")
    monkeypatch.setattr(claude_pro, "_ready", False)
    monkeypatch.setattr(claude_pro, "_last", {})

    def unexpected_subprocess(*args, **kwargs):
        pytest.fail("An offline adapter test attempted an unconfigured CLI call.")

    monkeypatch.setattr(claude_pro.subprocess, "run", unexpected_subprocess)


def signed_in(monkeypatch, status=None):
    status = status or {"loggedIn": True, "authMethod": "claude.ai"}
    monkeypatch.setattr(claude_pro, "_auth_status", lambda: status)


LAST_KEYS = [
    "requested_model",
    "resolved_model",
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "duration_ms",
    "num_turns",
    "estimated_api_cost_usd",
]


FAKE_REPLY = {
    "result": "Reply.",
    "duration_ms": 31,
    "num_turns": 1,
    "total_cost_usd": 0.002,
    "usage": {
        "input_tokens": 3,
        "cache_creation_input_tokens": 4,
        "cache_read_input_tokens": 5,
        "output_tokens": 6,
    },
    "modelUsage": {
        "claude-sonnet-test": {"outputTokens": 6},
        "claude-haiku-test": {"outputTokens": 1},
    },
}


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (
            {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"},
            True,
        ),
        (
            {
                "loggedIn": True,
                "authMethod": "oauth_token",
                "apiProvider": "firstParty",
            },
            True,
        ),
        (
            {"loggedIn": True, "authMethod": "api_key", "apiProvider": "firstParty"},
            False,
        ),
        ({"loggedIn": True, "authMethod": "api_key_helper"}, False),
        (
            {"loggedIn": True, "authMethod": "third_party", "apiProvider": "bedrock"},
            False,
        ),
        ({"loggedIn": False, "authMethod": "none"}, False),
        (
            {
                "loggedIn": True,
                "authMethod": "claude.ai",
                "apiKeySource": "ANTHROPIC_API_KEY",
            },
            False,
        ),
        ({"loggedIn": True, "authMethod": "claude.ai", "apiKeySource": None}, True),
        (None, False),
    ],
)
def test_ready_requires_a_subscription_sign_in(monkeypatch, status, expected):
    monkeypatch.setattr(claude_pro, "_auth_status", lambda: status)

    assert claude_pro.ready() is expected


def test_ready_rechecks_until_signed_in_then_remembers(monkeypatch):
    statuses = iter([None, {"loggedIn": True, "authMethod": "claude.ai"}])
    checks = []

    def status():
        checks.append(1)
        return next(statuses)

    monkeypatch.setattr(claude_pro, "_auth_status", status)

    assert claude_pro.ready() is False
    assert claude_pro.ready() is True
    assert claude_pro.ready() is True
    assert len(checks) == 2


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("CLAUDE_CODE_OAUTH_TOKEN", None),
        ("CLAUDE_CODE_OAUTH_TOKEN", "replacement-test-token"),
        ("CLAUDE_CONFIG_DIR", "another-test-config"),
        ("CLAUDE_CODE_USE_BEDROCK", "1"),
        ("CLAUDE_CODE_USE_VERTEX", "1"),
        ("CLAUDE_CODE_USE_FOUNDRY", "1"),
        ("ANTHROPIC_PROFILE", "another-test-profile"),
        ("ANTHROPIC_BASE_URL", "https://example.invalid"),
    ],
)
def test_ready_rechecks_after_authentication_changes(monkeypatch, key, value):
    # COSC-650#36: disabling a secret or switching billing must not reuse True.
    checks = []

    def status():
        checks.append(1)
        return {"loggedIn": len(checks) == 1, "authMethod": "oauth_token"}

    monkeypatch.setattr(claude_pro, "_auth_status", status)
    assert claude_pro.ready() is True
    if value is None:
        claude_pro.os.environ.pop(key, None)
    else:
        claude_pro.os.environ[key] = value
    assert claude_pro.ready() is False
    assert len(checks) == 2
    assert claude_pro.ready() is False
    assert len(checks) == 3


def test_auth_status_runs_without_api_keys(monkeypatch):
    seen = []

    def run(command, **kwargs):
        seen.append((command, kwargs["env"]))
        return subprocess.CompletedProcess(
            command, 0, '{"loggedIn": true, "authMethod": "claude.ai"}', ""
        )

    monkeypatch.setattr(claude_pro.subprocess, "run", run)

    assert claude_pro._auth_status() == {"loggedIn": True, "authMethod": "claude.ai"}
    command, env = seen[0]
    assert command == ["test-claude.exe", "auth", "status", "--json"]
    assert not {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE"} & env.keys()
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "test-oauth-placeholder"
    assert env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] == "1"


def test_chat_returns_none_and_calls_nothing_when_not_signed_in(monkeypatch):
    monkeypatch.setattr(claude_pro, "_auth_status", lambda: None)

    assert claude_pro.chat([{"role": "user", "content": "Hello"}]) is None
    assert claude_pro.last_call() == dict.fromkeys(LAST_KEYS)


def test_chat_sends_one_user_message_verbatim_with_joined_system(monkeypatch):
    signed_in(monkeypatch)
    calls = []

    def run(prompt, system, model, timeout):
        calls.append((prompt, system, model, timeout))
        return FAKE_REPLY

    monkeypatch.setattr(claude_pro, "_run_claude", run)

    reply = claude_pro.chat(
        [
            {"role": "system", "content": "Classify the ticket."},
            {"role": "system", "content": "Reply in JSON."},
            {"role": "user", "content": "Ticket: I was charged twice."},
        ],
        model="haiku",
        timeout=9,
    )

    assert reply == "Reply."
    assert calls == [
        (
            "Ticket: I was charged twice.",
            "Classify the ticket.\n\nReply in JSON.",
            "haiku",
            9,
        )
    ]


def test_chat_without_system_message_uses_default(monkeypatch):
    signed_in(monkeypatch)
    calls = []
    monkeypatch.setattr(
        claude_pro, "_run_claude", lambda *args: calls.append(args) or FAKE_REPLY
    )

    claude_pro.chat([{"role": "user", "content": "Hello"}])

    assert calls == [("Hello", claude_pro.DEFAULT_SYSTEM, "sonnet", 120)]


def test_chat_writes_a_multi_turn_conversation_as_a_transcript(monkeypatch):
    signed_in(monkeypatch)
    calls = []
    monkeypatch.setattr(
        claude_pro, "_run_claude", lambda *args: calls.append(args) or FAKE_REPLY
    )

    claude_pro.chat(
        [
            {"role": "user", "content": "Name a port."},
            {"role": "assistant", "content": "7700."},
            {"role": "user", "content": "And the gossip port?"},
        ]
    )

    assert calls[0][0] == (
        "User: Name a port.\n\nAssistant: 7700.\n\nUser: And the gossip port?"
    )


def test_last_call_records_resolved_model_usage_and_estimate(monkeypatch):
    signed_in(monkeypatch)
    monkeypatch.setattr(claude_pro, "_run_claude", lambda *args: FAKE_REPLY)

    claude_pro.chat([{"role": "user", "content": "Hello"}])

    info = claude_pro.last_call()
    assert list(info) == LAST_KEYS
    assert info == {
        "requested_model": "sonnet",
        "resolved_model": ["claude-haiku-test", "claude-sonnet-test"],
        "input_tokens": 3,
        "output_tokens": 6,
        "cache_read_input_tokens": 5,
        "cache_creation_input_tokens": 4,
        "duration_ms": 31,
        "num_turns": 1,
        "estimated_api_cost_usd": 0.002,
    }


def test_last_call_names_a_single_resolved_model(monkeypatch):
    signed_in(monkeypatch)
    reply = {**FAKE_REPLY, "modelUsage": {"claude-sonnet-test": {"outputTokens": 6}}}
    monkeypatch.setattr(claude_pro, "_run_claude", lambda *args: reply)

    claude_pro.chat([{"role": "user", "content": "Hello"}], model="sonnet")

    assert claude_pro.last_call()["resolved_model"] == "claude-sonnet-test"


def test_failed_call_raises_and_records_the_error(monkeypatch):
    signed_in(monkeypatch)

    def run(*args):
        raise RuntimeError("claude -p failed: Usage limit reached.")

    monkeypatch.setattr(claude_pro, "_run_claude", run)

    with pytest.raises(RuntimeError, match="Usage limit reached."):
        claude_pro.chat([{"role": "user", "content": "Hello"}])
    info = claude_pro.last_call()
    assert list(info) == LAST_KEYS
    assert info["requested_model"] == "sonnet"
    assert all(info[key] is None for key in LAST_KEYS[1:])


@pytest.mark.parametrize(
    ("messages", "error"),
    [
        ("Hello", TypeError),
        ({"role": "user", "content": "Hello"}, TypeError),
        ([], ValueError),
        ([{"role": "system", "content": "Only a system message."}], ValueError),
        ([{"role": "human", "content": "Hello"}], ValueError),
        ([{"role": "user", "content": ["Hello"]}], TypeError),
        ([{"role": "user", "content": None}], ValueError),
        (
            [{"role": "user", "content": "Hi"}, {"role": "tool", "content": "4"}],
            ValueError,
        ),
    ],
)
def test_chat_rejects_messages_it_cannot_send(monkeypatch, messages, error):
    signed_in(monkeypatch)

    with pytest.raises(error):
        claude_pro.chat(messages)


def test_model_must_be_named(monkeypatch):
    signed_in(monkeypatch)

    with pytest.raises(ValueError, match="model must be"):
        claude_pro.chat([{"role": "user", "content": "Hello"}], model=" ")


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "calculator",
            "description": "Evaluate a basic arithmetic expression.",
            "parameters": {
                "type": "object",
                "properties": {"expression": {"type": "string"}},
                "required": ["expression"],
            },
        },
    }
]


def test_tool_loop_round_trip_uses_openai_messages(monkeypatch):
    signed_in(monkeypatch)
    calls = []
    results = iter(
        [
            {
                "answer": "",
                "tool_calls": [{"name": "calculator", "args": {"expression": "2+2"}}],
            },
            {"answer": "2 + 2 is 4.", "tool_calls": []},
        ]
    )

    def run(prompt, system, model, timeout):
        calls.append((prompt, system))
        return {**FAKE_REPLY, "result": json.dumps(next(results))}

    monkeypatch.setattr(claude_pro, "_run_claude", run)
    messages = [
        {"role": "system", "content": "Use the tools."},
        {"role": "user", "content": "What is 2+2?"},
    ]

    first = claude_pro.chat_with_tools(messages, TOOLS)

    assert first["role"] == "assistant"
    assert first["content"] is None
    (call,) = first["tool_calls"]
    assert re.fullmatch(r"call_[0-9a-f]{8}", call["id"])
    assert call["type"] == "function"
    assert call["function"] == {
        "name": "calculator",
        "arguments": '{"expression": "2+2"}',
    }
    assert calls[0][0] == "User: What is 2+2?"
    assert calls[0][1].startswith("Use the tools.\n\nA program can run these tools")
    assert "Evaluate a basic arithmetic expression." in calls[0][1]

    messages += [first, {"role": "tool", "tool_call_id": call["id"], "content": "4"}]
    final = claude_pro.chat_with_tools(messages, TOOLS)

    assert final == {"role": "assistant", "content": "2 + 2 is 4."}
    assert calls[1][0] == (
        "User: What is 2+2?\n\n"
        f'Assistant asked for calculator({{"expression": "2+2"}}), id {call["id"]}\n\n'
        f"Tool result for id {call['id']}: 4"
    )


def test_tool_specs_may_be_bare_function_dicts(monkeypatch):
    signed_in(monkeypatch)
    systems = []

    def run(prompt, system, model, timeout):
        systems.append(system)
        return {**FAKE_REPLY, "result": '{"answer": "Done.", "tool_calls": []}'}

    monkeypatch.setattr(claude_pro, "_run_claude", run)

    claude_pro.chat_with_tools(
        [{"role": "user", "content": "Go."}], [TOOLS[0]["function"]]
    )

    assert '"name": "calculator"' in systems[0]


@pytest.mark.parametrize(
    "tools", [[], "calculator", [{"description": "no name"}], [{"type": "function"}]]
)
def test_tool_specs_must_name_each_tool(monkeypatch, tools):
    signed_in(monkeypatch)

    with pytest.raises((TypeError, ValueError)):
        claude_pro.chat_with_tools([{"role": "user", "content": "Go."}], tools)


def test_tool_reply_retries_garbled_output_at_most_three_times(monkeypatch):
    signed_in(monkeypatch)
    results = iter(
        [
            "<parameter>refunds",
            "bad tool_calls output",
            '{"answer": "Try the refund policy.", "tool_calls": []}',
        ]
    )
    calls = []

    def run(*args):
        calls.append(args)
        return {**FAKE_REPLY, "result": next(results)}

    monkeypatch.setattr(claude_pro, "_run_claude", run)

    reply = claude_pro.chat_with_tools([{"role": "user", "content": "Go."}], TOOLS)

    assert reply == {"role": "assistant", "content": "Try the refund policy."}
    assert len(calls) == 3
    assert calls[0] == calls[1] == calls[2]
    assert claude_pro.last_call()["output_tokens"] == 6


def test_tool_reply_keeps_last_raw_output_when_retries_are_exhausted(monkeypatch):
    signed_in(monkeypatch)
    calls = []
    monkeypatch.setattr(
        claude_pro,
        "_run_claude",
        lambda *args: (
            calls.append(args) or {**FAKE_REPLY, "result": "unreadable tool_calls"}
        ),
    )

    reply = claude_pro.chat_with_tools([{"role": "user", "content": "Go."}], TOOLS)

    assert reply == {"role": "assistant", "content": "unreadable tool_calls"}
    assert len(calls) == 3


def test_tools_need_a_sign_in(monkeypatch):
    monkeypatch.setattr(claude_pro, "_auth_status", lambda: None)

    with pytest.raises(RuntimeError, match="not signed in"):
        claude_pro.chat_with_tools([{"role": "user", "content": "Go."}], TOOLS)


def test_cli_uses_isolated_directory_prompt_file_and_pro_environment(
    monkeypatch, tmp_path
):
    calls = []

    def run(command, **kwargs):
        folder = Path(kwargs["cwd"])
        system_file = Path(command[-1])

        assert folder.parent == tmp_path
        assert system_file == folder / "system.txt"
        assert system_file.read_text(encoding="utf-8") == "Policy: café."
        assert {key: value for key, value in kwargs.items() if key != "env"} == {
            "input": "Customer: résumé.",
            "cwd": str(folder),
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "timeout": 17,
        }
        assert {
            "CLAUDE_CODE_OAUTH_TOKEN": "test-oauth-placeholder",
            "COURSE_TEST_SETTING": "keep-this-setting",
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
            "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
        }.items() <= kwargs["env"].items()
        assert (
            not {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE"}
            & kwargs["env"].keys()
        )
        assert command == [
            "test-claude.exe",
            "-p",
            "--output-format",
            "json",
            "--model",
            "haiku",
            "--tools",
            "",
            "--setting-sources",
            "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--system-prompt-file",
            str(system_file),
        ]
        assert "--bare" not in command
        calls.append(folder)
        return subprocess.CompletedProcess(
            command, 0, '{"result": "Reply.", "usage": {"input_tokens": 2}}', ""
        )

    monkeypatch.setattr(claude_pro.subprocess, "run", run)

    reply = claude_pro._run_claude("Customer: résumé.", "Policy: café.", "haiku", 17)

    assert reply == {"result": "Reply.", "usage": {"input_tokens": 2}}
    assert len(calls) == 1
    assert not calls[0].exists()
    assert claude_pro.os.environ["ANTHROPIC_API_KEY"] == "test-api-placeholder"


@pytest.mark.parametrize("timeouts", [1, 2])
def test_cli_retries_one_timeout_then_cleans_up(monkeypatch, timeouts):
    folders = []

    def run(command, **kwargs):
        folders.append(Path(kwargs["cwd"]))
        assert (folders[-1] / "system.txt").is_file()
        if len(folders) <= timeouts:
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return subprocess.CompletedProcess(command, 0, '{"result": "Reply."}', "")

    monkeypatch.setattr(claude_pro.subprocess, "run", run)

    if timeouts == 2:
        with pytest.raises(
            RuntimeError, match="claude -p took longer than 5 seconds, twice"
        ):
            claude_pro._run_claude("Question", "System", "sonnet", 5)
    else:
        assert claude_pro._run_claude("Question", "System", "sonnet", 5) == {
            "result": "Reply."
        }
    assert len(folders) == 2
    assert folders[0] == folders[1]
    assert not folders[0].exists()


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr", "message"),
    [
        (1, '{"result": "Usage limit reached."}', "", "Usage limit reached."),
        (
            0,
            '{"result": "Failed to authenticate.", "is_error": true}',
            "",
            "Failed to authenticate.",
        ),
        (1, "Not JSON.", "Bad settings.\n", "Bad settings."),
        (0, "Not JSON.", "", "Not JSON."),
    ],
)
def test_cli_reports_errors_and_removes_prompt_directory(
    monkeypatch, returncode, stdout, stderr, message
):
    folders = []

    def run(command, **kwargs):
        folders.append(Path(kwargs["cwd"]))
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    monkeypatch.setattr(claude_pro.subprocess, "run", run)

    with pytest.raises(RuntimeError, match=re.escape(f"claude -p failed: {message}")):
        claude_pro._run_claude("Question", "System", "sonnet", 5)
    assert len(folders) == 1
    assert not folders[0].exists()


def test_cli_must_be_installed(monkeypatch):
    monkeypatch.setattr(claude_pro.shutil, "which", lambda command: None)

    assert claude_pro.ready() is False
    with pytest.raises(RuntimeError, match="Install Claude Code first"):
        claude_pro._run_claude("Question", "System", "sonnet", 5)
