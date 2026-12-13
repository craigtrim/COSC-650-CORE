"""Test COSC-650#36 against a fake `claude` on PATH. Nothing reaches Claude."""

import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest

from cosc650_core import __main__ as check
from cosc650_core import claude_pro

FAKE = Path(__file__).with_name("fake_claude.py")


@pytest.fixture
def fake_cli(monkeypatch, tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if os.name == "nt":
        wrapper = bin_dir / "claude.cmd"
        wrapper.write_text(f'@"{sys.executable}" "{FAKE}" %*\r\n', encoding="utf-8")
    else:
        wrapper = bin_dir / "claude"
        wrapper.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n', encoding="utf-8"
        )
        wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    found = shutil.which("claude")
    # Never let a test reach a real Claude Code install.
    assert found and Path(found).parent == bin_dir, found

    work = tmp_path / "tmp"
    work.mkdir()
    monkeypatch.setattr(claude_pro.tempfile, "tempdir", str(work))
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    monkeypatch.setenv("FAKE_CLAUDE_AUTH", "claude.ai")
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-api-placeholder")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "test-auth-placeholder")
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "test-oauth-placeholder")
    monkeypatch.setattr(claude_pro, "_ready", False)
    monkeypatch.setattr(claude_pro, "_last", {})

    def runs():
        if not log.exists():
            return []
        return [
            json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()
        ]

    return runs


def test_chat_end_to_end_through_the_command_line(fake_cli):
    reply = claude_pro.chat(
        [{"role": "user", "content": "Ticket: résumé upload fails."}]
    )

    assert reply == "Fake reply: café."
    status, call = fake_cli()
    assert status["argv"] == ["auth", "status", "--json"]
    assert status["saw_api_key"] is False
    assert call["argv"][:12] == [
        "-p",
        "--output-format",
        "json",
        "--model",
        "sonnet",
        "--tools",
        "",
        "--setting-sources",
        "",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
    ]
    assert call["argv"][12] == "--system-prompt-file"
    assert call["cwd_files"] == ["system.txt"]
    assert call["stdin"] == "Ticket: résumé upload fails."
    assert call["system"] == claude_pro.DEFAULT_SYSTEM
    assert call["env"] == {
        "ANTHROPIC_API_KEY": None,
        "ANTHROPIC_AUTH_TOKEN": None,
        "CLAUDECODE": None,
        "CLAUDE_CODE_OAUTH_TOKEN": "test-oauth-placeholder",
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
        "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
    }
    assert os.environ["ANTHROPIC_API_KEY"] == "test-api-placeholder"
    info = claude_pro.last_call()
    assert info["requested_model"] == "sonnet"
    assert info["resolved_model"] == "claude-sonnet-test"
    assert info["input_tokens"] == 3
    assert info["estimated_api_cost_usd"] == 0.0012


@pytest.mark.parametrize("auth", ["none", "api_key", "third_party"])
def test_no_subscription_sign_in_means_fixture_mode(fake_cli, monkeypatch, auth):
    monkeypatch.setenv("FAKE_CLAUDE_AUTH", auth)

    assert claude_pro.chat([{"role": "user", "content": "Hello"}]) is None
    assert [run["argv"][:2] for run in fake_cli()] == [["auth", "status"]]


def test_tool_call_end_to_end(fake_cli, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "tool")
    tools = [
        {
            "type": "function",
            "function": {
                "name": "calculator",
                "description": "Evaluate arithmetic.",
                "parameters": {"type": "object", "properties": {}},
            },
        }
    ]

    message = claude_pro.chat_with_tools([{"role": "user", "content": "2+2?"}], tools)

    assert message["tool_calls"][0]["function"] == {
        "name": "calculator",
        "arguments": '{"expression": "2+2"}',
    }
    assert "Evaluate arithmetic." in fake_cli()[-1]["system"]


@pytest.mark.parametrize(
    ("mode", "message"),
    [
        ("is_error", "claude -p failed: Failed to authenticate."),
        ("limit", "claude -p failed: Usage limit reached."),
        ("not_json", "claude -p failed: unknown option"),
    ],
)
def test_cli_failures_raise(fake_cli, monkeypatch, mode, message):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)

    with pytest.raises(RuntimeError) as error:
        claude_pro.chat([{"role": "user", "content": "Hello"}])
    assert str(error.value) == message
    assert claude_pro.last_call()["resolved_model"] is None


def test_check_command_reports_setup_without_personal_details(fake_cli, capsys):
    assert check.main([]) == 0
    out = capsys.readouterr().out

    assert "claude: 2.1.340 (Claude Code)" in out
    assert "authMethod: claude.ai" in out
    assert "warning: ANTHROPIC_API_KEY is set" in out
    assert "ready: yes" in out
    assert "EMAIL-NOT-TO-PRINT" not in out
    assert {run["argv"][0] for run in fake_cli()} == {"auth"}


def test_check_command_call_prints_the_resolved_model(fake_cli, capsys):
    assert check.main(["--call", "--model", "haiku"]) == 0
    out = capsys.readouterr().out

    assert "requested model: haiku" in out
    assert "resolved model: claude-haiku-test" in out


def test_check_command_fails_when_not_signed_in(fake_cli, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_CLAUDE_AUTH", "none")

    assert check.main(["--call"]) == 1
    assert "ready: no." in capsys.readouterr().out
