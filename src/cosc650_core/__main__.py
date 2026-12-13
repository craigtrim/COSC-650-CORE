"""Check that Claude Code is ready for the COSC-650 notebooks (COSC-650#36).

python -m cosc650_core          reports the setup and makes no model call
python -m cosc650_core --call   also sends one short request on your plan
"""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys

from . import __version__
from .claude_pro import (
    DEFAULT_MODEL,
    NOT_SIGNED_IN,
    _auth_status,
    _child_env,
    chat,
    last_call,
    ready,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m cosc650_core",
        description="Check that Claude Code is ready for the COSC-650 notebooks.",
    )
    parser.add_argument(
        "--call",
        action="store_true",
        help="send one short request, which counts against your Claude plan",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="model for --call")
    args = parser.parse_args(argv)

    print(f"cosc-650-core {__version__}, Python {platform.python_version()}")
    claude = shutil.which("claude")
    if claude is None:
        print("claude: not found. Install it: https://code.claude.com/docs/en/setup")
        return 1
    found = subprocess.run(
        [claude, "--version"],
        env=_child_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    print(f"claude: {found.stdout.strip() or found.stderr.strip()}")
    status = _auth_status() or {}
    for key in ("loggedIn", "authMethod", "apiProvider", "subscriptionType"):
        print(f"{key}: {status.get(key)}")
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if os.environ.get(key):
            print(
                f"warning: {key} is set. The course calls leave it out, but "
                "claude commands you run yourself can use it instead of your plan."
            )
    if not ready():
        print(f"ready: no. {NOT_SIGNED_IN}")
        return 1
    print("ready: yes")
    if args.call:
        try:
            reply = chat(
                [{"role": "user", "content": "Reply with the single word: ready"}],
                model=args.model,
            )
        except RuntimeError as error:
            print(f"call failed: {error}")
            return 1
        info = last_call()
        print(f"reply: {reply}")
        print(f"requested model: {info['requested_model']}")
        print(f"resolved model: {info['resolved_model']}")
        print(f"input tokens: {info['input_tokens']}")
        print(f"output tokens: {info['output_tokens']}")
        print(f"duration_ms: {info['duration_ms']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
