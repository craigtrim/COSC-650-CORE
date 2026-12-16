"""Call Claude from the COSC-650 notebooks on your own Claude Pro plan.

Each call runs Claude Code's command line (`claude -p`), signed in with your
own Claude Pro login. No API key is involved, so calls count against your plan.

On your own computer, install Claude Code and sign in once. In Google Colab,
store the token printed by `claude setup-token` as a Colab secret named
CLAUDE_CODE_OAUTH_TOKEN. Without a terminal, create_token() in setup_token.py
makes the same token from a notebook cell
(https://github.com/craigtrim/COSC-650-CORE/issues/3).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from uuid import uuid4

DEFAULT_MODEL = "sonnet"

DEFAULT_SYSTEM = "You are a helpful assistant."

TOOL_INSTRUCTIONS = """A program can run these tools for you:

{tools}

Reply with one JSON object and nothing else. To have the program run tools, reply:
{{"answer": "", "tool_calls": [{{"name": "tool_name", "args": {{"arg_name": "value"}}}}]}}
The program sends back the results. When you need no more tools, reply:
{{"answer": "your reply", "tool_calls": []}}"""

NOT_SIGNED_IN = (
    "Claude Code is not signed in to a Claude subscription. On your own computer, "
    "run `claude auth login`. In Colab, add the CLAUDE_CODE_OAUTH_TOKEN "
    "secret and rerun the notebook's first cell."
)

# Leave these out of every child process, so a call uses your Claude Pro login.
_SKIP = frozenset({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDECODE"})
# Keep your CLAUDE.md files and Claude Code's auto memory out of every call.
_QUIET = {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"}
_LAST_KEYS = (
    "requested_model",
    "resolved_model",
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "duration_ms",
    "num_turns",
    "estimated_api_cost_usd",
)
_SIGNED_IN = frozenset({"claude.ai", "oauth_token"})
_ROLES = frozenset({"system", "user", "assistant", "tool"})
_AUTH_ENV = (
    "CLAUDE_CODE_OAUTH_TOKEN",
    "CLAUDE_CONFIG_DIR",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "ANTHROPIC_PROFILE",
    "ANTHROPIC_BASE_URL",
)

_ready = False
_ready_context: bytes | None = None
_last: dict[str, Any] = {}


def ready() -> bool:
    """Return True when Claude Code is installed and signed in to a Claude plan."""
    global _ready, _ready_context
    # COSC-650#36: a removed Colab token or changed provider must invalidate sign-in.
    context = hashlib.sha256(
        json.dumps({key: os.environ.get(key) for key in _AUTH_ENV}).encode()
    ).digest()
    if context != _ready_context:
        _ready = False
        _ready_context = context
    if not _ready:
        status = _auth_status()
        _ready = bool(
            status
            and status.get("loggedIn") is True
            and status.get("authMethod") in _SIGNED_IN
            and status.get("apiProvider", "firstParty") == "firstParty"
            and not status.get("apiKeySource")
        )
    return _ready


def chat(
    messages: Sequence[Mapping[str, Any]],
    model: str = DEFAULT_MODEL,
    timeout: float = 120,
) -> str | None:
    """Send the messages to Claude and return the reply text.

    Returns None when Claude Code is not signed in, so a notebook can fall back
    to its labeled fixture output. Raises RuntimeError when a call fails.
    """
    system, rest = _split(messages)
    if not ready():
        return None
    if len(rest) == 1 and rest[0]["role"] == "user":
        prompt = rest[0]["content"]
    else:
        prompt = _transcript(rest)
    reply = _call(prompt, system or DEFAULT_SYSTEM, model, timeout, tries=1)
    return reply["result"]


def chat_with_tools(
    messages: Sequence[Mapping[str, Any]],
    tools: Sequence[Mapping[str, Any]],
    model: str = DEFAULT_MODEL,
    timeout: float = 120,
) -> dict[str, Any]:
    """Ask Claude for its next step and return one OpenAI-shaped assistant message.

    Claude never runs a tool. When it wants one, the message carries tool_calls,
    and your loop runs them and sends back {"role": "tool", ...} results.
    """
    system, rest = _split(messages)
    specs = _function_specs(tools)
    if not ready():
        raise RuntimeError(NOT_SIGNED_IN)
    system = (system or DEFAULT_SYSTEM) + "\n\n"
    system += TOOL_INSTRUCTIONS.format(tools=json.dumps(specs, indent=2))
    reply = _call(_transcript(rest), system, model, timeout, tries=3)
    answer, calls = _read_reply(reply["result"]) or (reply["result"], [])
    message: dict[str, Any] = {"role": "assistant", "content": answer or None}
    if calls:
        message["tool_calls"] = [
            {
                "id": call["id"],
                "type": "function",
                "function": {
                    "name": call["name"],
                    "arguments": json.dumps(call["args"]),
                },
            }
            for call in calls
        ]
    return message


def last_call() -> dict[str, Any]:
    """Describe the most recent call: models, tokens, time and Claude Code's estimate.

    estimated_api_cost_usd is Claude Code's figure at API list prices. A Claude Pro
    plan is not charged per call; calls count against the plan's usage limits.
    Every value is None until the first call.
    """
    return {**dict.fromkeys(_LAST_KEYS), **_last}


def _call(
    prompt: str, system: str, model: str, timeout: float, tries: int
) -> dict[str, Any]:
    """Run claude -p, asking again (up to `tries` times) when a tool reply is garbled."""
    global _last
    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a Claude Code model name, such as 'sonnet'")
    _last = _describe(model)
    for _ in range(tries):
        reply = _run_claude(prompt, system, model, timeout)
        if tries == 1 or _read_reply(reply["result"]):
            break
    _last = _describe(model, reply)
    return reply


def _describe(model: str, reply: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Fill the last_call() keys from one `claude -p` JSON reply."""
    info: dict[str, Any] = dict.fromkeys(_LAST_KEYS)
    info["requested_model"] = model
    if reply is None:
        return info
    usage = reply.get("usage") or {}
    models = sorted(reply.get("modelUsage") or {})
    info["resolved_model"] = models[0] if len(models) == 1 else models or None
    for key in _LAST_KEYS[2:6]:
        info[key] = usage.get(key) or 0
    info["duration_ms"] = reply.get("duration_ms")
    info["num_turns"] = reply.get("num_turns")
    info["estimated_api_cost_usd"] = reply.get("total_cost_usd")
    return info


def _split(messages: Any) -> tuple[str, list[Mapping[str, Any]]]:
    """Check the OpenAI-style messages and separate the system text from the rest."""
    if isinstance(messages, (str, bytes, Mapping)) or not isinstance(
        messages, Sequence
    ):
        raise TypeError(
            "messages must be a list of {'role': ..., 'content': ...} dicts"
        )
    system, rest = [], []
    for message in messages:
        if not isinstance(message, Mapping) or message.get("role") not in _ROLES:
            raise ValueError(
                f"each message needs a role of {sorted(_ROLES)}: {message!r}"
            )
        role, content = message["role"], message.get("content")
        if content is not None and not isinstance(content, str):
            raise TypeError(f"message content must be a string: {message!r}")
        if content is None and not (role == "assistant" and message.get("tool_calls")):
            raise ValueError(f"a {role} message needs content: {message!r}")
        if role == "tool" and not message.get("tool_call_id"):
            raise ValueError(f"a tool message needs a tool_call_id: {message!r}")
        (system if role == "system" else rest).append(message)
    if not rest:
        raise ValueError("messages need at least one user message")
    return "\n\n".join(m["content"] for m in system), rest


def _function_specs(tools: Any) -> list[dict[str, Any]]:
    """Accept OpenAI function tools, or bare {'name', 'description', 'parameters'} dicts."""
    if isinstance(tools, (str, bytes, Mapping)) or not isinstance(tools, Sequence):
        raise TypeError("tools must be a list of tool definitions")
    if not tools:
        raise ValueError("tools must name at least one tool")
    specs = []
    for tool in tools:
        spec = tool
        if isinstance(tool, Mapping) and tool.get("type") == "function":
            spec = tool.get("function")
        if not isinstance(spec, Mapping) or not isinstance(spec.get("name"), str):
            raise ValueError(f"each tool needs a function name: {tool!r}")
        specs.append(dict(spec))
    return specs


def _transcript(messages: Iterable[Mapping[str, Any]]) -> str:
    """Write the conversation as plain text, because `claude -p` takes one prompt."""
    lines = []
    for message in messages:
        role, text = message["role"], message.get("content") or ""
        if role == "user":
            lines.append(f"User: {text}")
        elif role == "assistant":
            if text:
                lines.append(f"Assistant: {text}")
            for call in message.get("tool_calls") or []:
                function = call["function"]
                lines.append(
                    f"Assistant asked for {function['name']}({function['arguments']}), "
                    f"id {call['id']}"
                )
        elif role == "tool":
            lines.append(f"Tool result for id {message['tool_call_id']}: {text}")
    return "\n\n".join(lines)


def _read_reply(text: str) -> tuple[str, list[dict[str, Any]]] | None:
    """Split Claude's JSON reply into an answer and tool calls. Return None if it's garbled."""
    for start in (i for i, char in enumerate(text) if char == "{"):
        try:
            reply, _ = json.JSONDecoder().raw_decode(text[start:])
            if not {"answer", "tool_calls"} & set(reply):
                continue
            calls = [
                {
                    "name": c["name"],
                    "args": c.get("args") or {},
                    "id": f"call_{uuid4().hex[:8]}",
                    "type": "tool_call",
                }
                for c in reply.get("tool_calls") or []
            ]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        answer = str(reply.get("answer") or "")
        return (answer, calls) if answer or calls else None
    garbled = not text.strip() or "<parameter" in text or "tool_calls" in text
    return None if garbled else (text, [])


def _child_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in _SKIP}
    return {**env, **_QUIET}


def _auth_status() -> dict[str, Any] | None:
    """Read `claude auth status` in the same environment the calls use."""
    claude = shutil.which("claude")
    if claude is None:
        return None
    try:
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run(
                [claude, "auth", "status", "--json"],
                cwd=folder,
                env=_child_env(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )
        status = json.loads(result.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return None
    return status if isinstance(status, dict) else None


def _run_claude(
    prompt: str,
    system: str,
    model: str,
    timeout: float,
    *,
    token: str | None = None,
) -> dict[str, Any]:
    """Run one `claude -p` request with no built-in tools, settings or saved session."""
    claude = shutil.which("claude")
    if claude is None:
        raise RuntimeError(
            "Install Claude Code first: https://code.claude.com/docs/en/setup"
        )
    command = [
        claude,
        "-p",
        "--output-format",
        "json",
        "--model",
        model,
        "--tools",
        "",
        "--setting-sources",
        "",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
    ]
    env = _child_env()
    # check_token() passes a token that isn't saved anywhere yet
    # (https://github.com/craigtrim/COSC-650-CORE/issues/3).
    if token is not None:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    with tempfile.TemporaryDirectory() as folder:
        # A file, because a long list of tools is too long for a command line.
        system_file = os.path.join(folder, "system.txt")
        with open(system_file, "w", encoding="utf-8") as file:
            file.write(system)
        command += ["--system-prompt-file", system_file]
        for last_try in (False, True):
            try:
                result = subprocess.run(
                    command,
                    input=prompt,
                    cwd=folder,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    timeout=timeout,
                )
                break
            except subprocess.TimeoutExpired:
                if last_try:
                    raise RuntimeError(
                        f"claude -p took longer than {timeout} seconds, twice."
                    ) from None
    try:
        reply = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(
            f"claude -p failed: {result.stderr.strip() or result.stdout.strip()}"
        ) from None
    if result.returncode or reply.get("is_error"):
        raise RuntimeError(f"claude -p failed: {reply.get('result')}")
    return reply
