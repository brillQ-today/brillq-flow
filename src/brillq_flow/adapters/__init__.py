"""The questions of Flow in the approval systems of others. Each module here is one of them, and needs its package only when it
is imported: `langchain`, `openai_agents`, `pydantic_ai`, `mcp` and `ledger`."""

from __future__ import annotations

import importlib
from typing import Any

from ..decision import Decision


def needed(module: str, extra: str, name: str = "") -> Any:
    """A module of another package, or a name in it, or else what to install."""
    try:
        found = importlib.import_module(module)
        return getattr(found, name) if name else found
    except (ImportError, AttributeError) as error:
        raise ImportError(f"this needs {module.partition('.')[0]}: pip install 'brillq-flow[{extra}]'") from error


def shown(decision: Decision) -> str:
    """What a person sees: first in plain words, then the call with its values."""
    return f"{decision.in_plain_words()}\n\n{decision.question()}"
