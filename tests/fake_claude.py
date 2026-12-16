"""A stand-in for `claude` for COSC-650#36; tests never reach Claude.

FAKE_CLAUDE_AUTH sets what `claude auth status` reports, FAKE_CLAUDE_MODE sets
how `claude -p` answers, and FAKE_CLAUDE_LOG names a file that records each run.
"""

import json
import os
import pathlib
import sys

args = sys.argv[1:]


def record(entry):
    log = os.environ.get("FAKE_CLAUDE_LOG")
    if log:
        with open(log, "a", encoding="utf-8") as file:
            file.write(json.dumps(entry) + "\n")


if args[:2] == ["auth", "status"]:
    auth = os.environ.get("FAKE_CLAUDE_AUTH", "claude.ai")
    status = {
        "loggedIn": auth != "none",
        "authMethod": auth,
        "apiProvider": "bedrock" if auth == "third_party" else "firstParty",
        "email": "EMAIL-NOT-TO-PRINT",
    }
    if os.environ.get("ANTHROPIC_API_KEY"):
        status["apiKeySource"] = "ANTHROPIC_API_KEY"
    record({"argv": args, "saw_api_key": "ANTHROPIC_API_KEY" in os.environ})
    print(json.dumps(status))
    sys.exit(1 if auth == "none" else 0)

if args == ["--version"]:
    print("2.1.340 (Claude Code)")
    sys.exit(0)

# `claude setup-token` for create_token(), run in a pseudo-terminal:
# https://github.com/craigtrim/COSC-650-CORE/issues/3
# FAKE_CLAUDE_SETUP picks ok, no-link or no-token. The link arrives in two
# writes, split inside its query string, so a read that ends partway through
# it must not be taken as the whole link.
if args == ["setup-token"]:
    import time

    setup = os.environ.get("FAKE_CLAUDE_SETUP", "ok")
    record(
        {
            "argv": args,
            "saw_token": "CLAUDE_CODE_OAUTH_TOKEN" in os.environ,
            "saw_api_key": "ANTHROPIC_API_KEY" in os.environ,
            "term": os.environ.get("TERM"),
            "quiet": os.environ.get("CLAUDE_CODE_DISABLE_AUTO_MEMORY"),
        }
    )
    out = sys.stdout
    out.write("\x1b[2J\x1b[HOpening the browser\n")
    if setup == "no-link":
        out.write("Sign-in is unavailable right now.\n")
        out.flush()
        sys.exit(1)
    link = "https://claude.ai/oauth/authorize?code=true&client_id=test&state=s1"
    split = link.index("&")
    out.write("\x1b]8;;" + link[:split])
    out.flush()
    time.sleep(0.5)
    out.write(link[split:] + "\x1b\\" + link + "\x1b]8;;\x1b\\\n")
    out.write("Paste code here if prompted > ")
    out.flush()
    record({"code": sys.stdin.readline().strip()})
    if setup == "no-token":
        out.write("\nOAuth error: invalid code\n")
        out.flush()
        sys.stdin.readline()
        sys.exit(1)
    out.write("\nYour OAuth token (valid for 1 year):\n\n")
    out.write("sk-ant-oat01-Test_token-0123456789abcdefABCDEF\n\n")
    out.write("export CLAUDE_CODE_OAUTH_TOKEN=<token>\n")
    out.flush()
    sys.exit(0)

prompt = sys.stdin.buffer.read().decode("utf-8")
model = args[args.index("--model") + 1]
system_file = pathlib.Path(args[args.index("--system-prompt-file") + 1])
record(
    {
        "argv": args,
        "cwd": os.getcwd(),
        "cwd_files": sorted(os.listdir(".")),
        "stdin": prompt,
        "system": system_file.read_text(encoding="utf-8"),
        "env": {
            key: os.environ.get(key)
            for key in (
                "ANTHROPIC_API_KEY",
                "ANTHROPIC_AUTH_TOKEN",
                "CLAUDECODE",
                "CLAUDE_CODE_OAUTH_TOKEN",
                "CLAUDE_CODE_DISABLE_AUTO_MEMORY",
                "CLAUDE_CODE_DISABLE_CLAUDE_MDS",
            )
        },
    }
)
resolved = {"sonnet": "claude-sonnet-test", "haiku": "claude-haiku-test"}.get(
    model, model
)
reply = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "result": "Fake reply: café.",
    "num_turns": 1,
    "duration_ms": 12,
    "total_cost_usd": 0.0012,
    "usage": {
        "input_tokens": 3,
        "output_tokens": 2,
        "cache_creation_input_tokens": 5,
        "cache_read_input_tokens": 7,
    },
    "modelUsage": {resolved: {"inputTokens": 15, "outputTokens": 2}},
}
mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
if mode == "tool":
    reply["result"] = json.dumps(
        {
            "answer": "",
            "tool_calls": [{"name": "calculator", "args": {"expression": "2+2"}}],
        }
    )
elif mode == "is_error":
    reply.update(is_error=True, result="Failed to authenticate.")
elif mode == "limit":
    print(json.dumps({**reply, "is_error": True, "result": "Usage limit reached."}))
    sys.exit(1)
elif mode == "not_json":
    print("not json")
    sys.stderr.write("unknown option\n")
    sys.exit(1)
print(json.dumps(reply))
