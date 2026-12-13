"""Claude Pro adapter for the COSC-650 notebooks (COSC-650#36)."""

from importlib.metadata import version

from .claude_pro import DEFAULT_MODEL, chat, chat_with_tools, last_call, ready

__version__ = version("cosc-650-core")

__all__ = [
    "DEFAULT_MODEL",
    "__version__",
    "chat",
    "chat_with_tools",
    "last_call",
    "ready",
]
