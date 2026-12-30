"""Security labels: integrity (trusted or untrusted) and confidentiality level, with the sources they came from."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

LEVELS = ("public", "internal", "confidential", "secret")


def level_index(level: str) -> int:
    try:
        return LEVELS.index(level)
    except ValueError:
        raise ValueError(f"unknown level {level!r}; use one of {', '.join(LEVELS)}") from None


@dataclass(frozen=True)
class Label:
    """``trusted`` says whether the data may steer the agent; ``level`` how far it may travel."""

    trusted: bool = True
    level: str = "public"
    sources: frozenset[str] = field(default_factory=frozenset)  # untrusted origins

    def __post_init__(self) -> None:
        level_index(self.level)

    def join(self, *others: Label) -> Label:
        """The label of data derived from all of these: untrusted if any part is, at the highest level."""
        labels = (self, *others)
        return Label(
            trusted=all(label.trusted for label in labels),
            level=LEVELS[max(level_index(label.level) for label in labels)],
            sources=frozenset().union(*(label.sources for label in labels)),
        )

    @property
    def integrity(self) -> str:
        return "trusted" if self.trusted else "untrusted"

    def untrusted_sources(self) -> list[str]:
        return sorted(self.sources)

    def to_dict(self) -> dict[str, object]:
        return {"integrity": self.integrity, "level": self.level, "sources": sorted(self.sources)}

    def __str__(self) -> str:
        where = f" from {', '.join(sorted(self.sources))}" if self.sources else ""
        return f"{self.integrity}/{self.level}{where}"


def join_all(labels: Iterable[Label], default: Label | None = None) -> Label:
    items = list(labels)
    if not items:
        return default or Label()
    return items[0].join(*items[1:])


def parse_label(spec: object, source: str = "", default: Label | None = None) -> Label:
    """A label from "trusted", "untrusted", a level, {"integrity": ..., "level": ...} or a Label.

    A part that is left out comes from ``default``; without one, a missing integrity means untrusted and
    a missing level means internal in an object, public after a bare "trusted" or "untrusted"."""
    if isinstance(spec, Label):
        return spec

    def make(trusted: bool, level: str) -> Label:
        # Only untrusted origins are kept: they are what a decision has to explain.
        return Label(trusted, level, frozenset([source]) if source and not trusted else frozenset())

    base = default or Label(False, "internal")
    if spec is None:
        return make(base.trusted, base.level)
    if isinstance(spec, str):
        if spec in ("trusted", "untrusted"):
            return make(spec == "trusted", default.level if default else "public")
        return make(base.trusted, spec)
    if isinstance(spec, dict):
        extra = set(map(str, spec)) - {"integrity", "level", "sources", "comment"}
        if extra:
            raise ValueError(f"unknown label keys: {', '.join(sorted(extra))}")
        integrity = spec.get("integrity", base.integrity)
        if integrity not in ("trusted", "untrusted"):
            raise ValueError(f"integrity must be trusted or untrusted, not {integrity!r}")
        return make(integrity == "trusted", str(spec.get("level", base.level)))
    raise ValueError(f"cannot read a label from {spec!r}")
