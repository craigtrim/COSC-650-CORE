"""Create a Claude Code token from a notebook, with no terminal.

create_token() runs Claude Code's own `claude setup-token` in a pseudo-terminal,
shows its sign-in link, passes the code from the sign-in page back to it and
returns the token it prints. check_token() sends one short request with a token
to show that it works. Nothing here stores the token.

https://github.com/craigtrim/COSC-650-CORE/issues/3, the same change as
https://github.com/craigtrim/COSC-651-CORE/issues/1
"""

from __future__ import annotations

import html
import os
import re
import select
import shutil
import signal
import struct
import time

from .claude_pro import DEFAULT_MODEL, DEFAULT_SYSTEM, _child_env, _run_claude

# Terminal escapes: OSC (ended by BEL or ST), CSI, and two-character escapes.
_ESCAPES = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-?]*[ -/]*[@-~]|\x1b[^\[\]]"
)
# Matched on the raw output, so a link wrapped in an OSC 8 hyperlink yields its
# full URL. The lookahead waits for the character after the link, so a read
# that ends partway through it doesn't match a cut-off link
# (https://github.com/craigtrim/COSC-651-CORE/pull/3#issuecomment-7783453234).
_SIGN_IN_LINK = re.compile(
    r"https://[^\s\x07\x1b]*oauth/authorize\?[^\s\x07\x1b]+(?=[\s\x07\x1b])"
)
_TOKEN = re.compile(r"sk-ant-oat\d+-[A-Za-z0-9_-]+")
_TOKEN_SHOWN = re.compile(r"export CLAUDE_CODE_OAUTH_TOKEN")


# A window 1000 columns wide, so Claude Code never wraps the link or the token
# across lines (https://github.com/craigtrim/COSC-650-CORE/issues/3).
_ROWS, _COLUMNS = 50, 1000

_INSTALL = "Install Claude Code first: https://code.claude.com/docs/en/setup"


def create_token(*, link_timeout: float = 60, token_timeout: float = 120) -> str:
    """Run `claude setup-token`, ask for the sign-in code and return the token.

    Linux and macOS only, Google Colab included. The token is returned, never
    printed or stored.
    """
    claude = shutil.which("claude")
    if claude is None:
        raise RuntimeError(_INSTALL)
    if os.name != "posix":
        raise RuntimeError(
            "create_token() runs on Linux or macOS, such as Google Colab. On this "
            "computer, run `claude setup-token` in a terminal instead."
        )

    # Imported here because Windows has none of these modules, and importing
    # cosc650_core has to keep working there.
    import fcntl
    import pty
    import termios

    # _child_env() already drops the API keys. An older token in the runtime
    # changes what `setup-token` asks, so it goes too
    # (https://github.com/craigtrim/COSC-650-CORE/issues/3).
    env = _child_env()
    env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
    env["TERM"] = "xterm-256color"

    pid, fd = pty.fork()
    if pid == 0:
        try:
            size = struct.pack("HHHH", _ROWS, _COLUMNS, 0, 0)
            fcntl.ioctl(0, termios.TIOCSWINSZ, size)
            os.execve(claude, [claude, "setup-token"], env)
        except BaseException as error:
            os.write(2, f"Couldn't start {claude}: {error}\n".encode())
        finally:
            os._exit(127)

    terminal = _Terminal(fd)
    try:
        link = terminal.read_until(_SIGN_IN_LINK, link_timeout)
        if link is None:
            raise RuntimeError(
                "Claude Code didn't show a sign-in link. This is what it showed:\n"
                + terminal.text()[-2000:]
            )
        _show_link(link.group(0))

        # On its own line, because Colab scrolls a long input() prompt out of
        # view (https://github.com/craigtrim/COSC-650-CORE/issues/3).
        print("Paste the code from the sign-in page below and press Enter.")
        code = input("Code: ").strip()
        if not code:
            raise RuntimeError("No code was pasted. Run the cell again.")
        os.write(fd, code.encode())
        time.sleep(1)
        os.write(fd, b"\r")

        terminal.read_until(_TOKEN_SHOWN, token_timeout)
        terminal.read_until(None, 2)
        found = _TOKEN.findall(terminal.text())
        if not found:
            raise RuntimeError(
                "No token came back. This is what Claude Code showed:\n"
                + terminal.text()[-2000:]
            )
    finally:
        try:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass
        try:
            os.close(fd)
        except OSError:
            pass

    print("Token created.")
    return max(found, key=len)


def check_token(token: str, model: str = DEFAULT_MODEL, timeout: float = 120) -> str:
    """Send one short request signed in with `token` and return Claude's reply."""
    token = (token or "").strip()
    if not token:
        raise ValueError("There's no token to check.")
    reply = _run_claude(
        "Reply with the single word ready.",
        DEFAULT_SYSTEM,
        model,
        timeout,
        token=token,
    )
    return reply["result"]


class _Terminal:
    """Collect what the child prints to its pseudo-terminal."""

    def __init__(self, fd: int) -> None:
        self.fd = fd
        self.output = ""

    def read_until(self, pattern: re.Pattern[str] | None, seconds: float):
        """Read until `pattern` matches or `seconds` pass; None just waits."""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if pattern is not None and (found := pattern.search(self.output)):
                return found
            ready, _, _ = select.select([self.fd], [], [], 0.5)
            if ready:
                try:
                    chunk = os.read(self.fd, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                self.output += chunk.decode("utf-8", "replace")
        return pattern.search(self.output) if pattern is not None else None

    def text(self) -> str:
        return _ESCAPES.sub("", self.output)


def _show_link(url: str) -> None:
    """Show the sign-in link as a link in a notebook, or as text elsewhere."""
    try:
        from IPython import get_ipython
        from IPython.display import HTML, display
    except ImportError:
        get_ipython = None
    if get_ipython is not None and get_ipython() is not None:
        href = html.escape(url, quote=True)
        display(
            HTML(
                f'<p><a href="{href}" target="_blank" rel="noopener">'
                "Open the Claude sign-in page</a></p>"
            )
        )
    else:
        print(f"Open this link to sign in: {url}")
