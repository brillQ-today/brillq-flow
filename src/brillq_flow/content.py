"""What stands in the content of a message: what a person typed, and its other parts, which somebody else may have written."""

from __future__ import annotations

from typing import Any

from .provenance import to_text

TYPED = ("text", "input_text")  # the parts of a message that a person types
ATTACHED = "attachment"  # the source of every other part
NOTE = "session note"  # of what a program wrote into the conversation,
CITED = "cited page"  # and of a page that the answer of a model names after a search at the provider
RAW = {"blob", "base64", "file_data"}  # fields that hold a picture or a file as it is
SOUND = {"data", "format"}  # and the two fields of a recording


def typed(content: Any) -> tuple[list[str], list[Any]]:
    """What a person typed in a message, part by part, and its other parts: documents, pictures, files and search results, which
    somebody else may have written."""
    if content is None or isinstance(content, str):
        return [content or ""], []
    said, rest = [], []
    for part in content if isinstance(content, (list, tuple)) else [content]:
        if isinstance(part, str):
            said.append(part)
        elif isinstance(part, dict) and part.get("type") in TYPED:
            said.append(str(part.get("text", "")))
        else:
            rest.append(part)
    return said, rest


def text_of(content: Any) -> str:
    """The text in the content of a message, whatever its blocks are."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type") in (*TYPED, "output_text"):
                parts.append(str(part.get("text", "")))
            elif isinstance(part, dict) and part.get("type") != "tool_result":  # search results, documents
                parts.append(text_in(part))
        return "\n".join(parts)
    if isinstance(content, dict):
        return str(content["text"]) if isinstance(content.get("text"), str) else text_in(content)
    return str(content)


def text_in(part: Any) -> str:
    """The text in a content block of another type; images and files as raw data are left out."""
    def readable(value: Any) -> Any:
        if isinstance(value, dict):
            kind = next((value[key] for key in ("mimeType", "mime_type", "media_type") if isinstance(value.get(key), str)), "text/")
            raw = "base64" in (value.get("type"), value.get("source_type")) or not kind.startswith("text/") or set(value) == SOUND
            return {k: readable(v) for k, v in value.items() if k != "type" and k not in RAW and not (raw and k == "data")}
        if isinstance(value, list):
            return [readable(v) for v in value]
        return None if isinstance(value, str) and value.startswith("data:") else value

    return to_text(readable(part))


def cited(part: dict[str, Any]) -> list[str]:
    """The pages that a message of the agent names as its sources. A search that ran at the provider may leave no other trace."""
    found = [about for key in ("annotations", "citations") for about in part.get(key) or () if isinstance(about, dict)]
    return [text_in(about) for about in found if about.get("url") or any(isinstance(value, dict) and value.get("url") for value in about.values())]
