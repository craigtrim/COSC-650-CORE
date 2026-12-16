"""Test COSC-650#36 against a fake `claude` on PATH. Nothing reaches Claude."""

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from cosc650_core import __main__ as check
from cosc650_core import check_token, claude_pro, create_token, setup_token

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


# create_token() and check_token(): https://github.com/craigtrim/COSC-650-CORE/issues/3
posix_only = pytest.mark.skipif(os.name != "posix", reason="needs a pseudo-terminal")
FAKE_LINK = "https://claude.ai/oauth/authorize?code=true&client_id=test&state=s1"
FAKE_TOKEN = "sk-ant-oat01-Test_token-0123456789abcdefABCDEF"
CODE = "test-code-0123#state-s1"


@pytest.fixture
def pasted(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": CODE)


@posix_only
def test_create_token_returns_the_token_without_printing_it(fake_cli, pasted, capsys):
    assert create_token(link_timeout=10, token_timeout=10) == FAKE_TOKEN

    started, code = fake_cli()
    assert started == {
        "argv": ["setup-token"],
        "saw_token": False,
        "saw_api_key": False,
        "term": "xterm-256color",
        "quiet": "1",
    }
    assert code == {"code": CODE}
    shown = capsys.readouterr().out
    assert FAKE_LINK in shown
    assert "Paste the code from the sign-in page below" in shown
    assert "Token created." in shown
    assert FAKE_TOKEN not in shown


@posix_only
def test_create_token_reports_the_screen_when_no_link_appears(
    fake_cli, pasted, monkeypatch
):
    monkeypatch.setenv("FAKE_CLAUDE_SETUP", "no-link")

    with pytest.raises(RuntimeError, match="Sign-in is unavailable right now"):
        create_token(link_timeout=1, token_timeout=1)


@posix_only
def test_create_token_reports_the_screen_when_no_token_comes_back(
    fake_cli, pasted, monkeypatch
):
    monkeypatch.setenv("FAKE_CLAUDE_SETUP", "no-token")

    with pytest.raises(RuntimeError, match="invalid code"):
        create_token(link_timeout=10, token_timeout=1)
    assert fake_cli()[-1] == {"code": CODE}


@posix_only
def test_create_token_stops_when_no_code_is_pasted(fake_cli, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt="": "  ")

    with pytest.raises(RuntimeError, match="No code was pasted"):
        create_token(link_timeout=10, token_timeout=1)


def test_create_token_requires_claude_code(monkeypatch):
    monkeypatch.setattr(setup_token.shutil, "which", lambda command: None)

    with pytest.raises(RuntimeError, match="Install Claude Code first:"):
        create_token()


def test_create_token_points_windows_users_to_the_terminal(monkeypatch):
    monkeypatch.setattr(setup_token.shutil, "which", lambda command: "claude")
    monkeypatch.setattr(setup_token.os, "name", "nt")

    with pytest.raises(RuntimeError, match="claude setup-token"):
        create_token()


def test_check_token_signs_the_call_in_with_the_token(fake_cli):
    assert check_token(" test-token\n") == "Fake reply: café."

    (call,) = fake_cli()
    assert call["stdin"] == "Reply with the single word ready."
    assert call["argv"][call["argv"].index("--model") + 1] == "sonnet"
    assert call["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "test-token"
    assert call["env"]["ANTHROPIC_API_KEY"] is None
    assert call["env"]["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"
    assert os.environ["CLAUDE_CODE_OAUTH_TOKEN"] == "test-oauth-placeholder"


@pytest.mark.parametrize("token", [None, "", "  "])
def test_check_token_rejects_a_missing_token(token):
    with pytest.raises(ValueError, match="no token"):
        check_token(token)


def test_importing_the_package_loads_no_terminal_modules():
    shown = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, cosc650_core; "
            "print(sorted({'pty', 'termios'} & set(sys.modules)))",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=Path(__file__).parent,
    )

    assert shown.stdout.strip() == "[]"
