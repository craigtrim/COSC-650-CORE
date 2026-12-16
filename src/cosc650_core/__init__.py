"""Claude Pro adapter for the COSC-650 notebooks (COSC-650#36)."""

# setup_token added in https://github.com/craigtrim/COSC-650-CORE/issues/3

from importlib.metadata import version

from .claude_pro import DEFAULT_MODEL, chat, chat_with_tools, last_call, ready
from .setup_token import check_token, create_token

__version__ = version("cosc-650-core")

__all__ = [
    "DEFAULT_MODEL",
    "__version__",
    "chat",
    "chat_with_tools",
    "check_token",
    "create_token",
    "last_call",
    "ready",
]
