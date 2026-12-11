"""The open packet of the viewer bridge (ADR-0033 decision 2; ``bridge.md``, "What a packet is").

``build_open_packet`` turns a ``Resolved`` into the JSON object the page hands to the viewer
unchanged: the canonical fragment, a plain label (1 to 120 characters), 1 to 20 sources (signed
ones first, in file order, then external ones), the capabilities (a sorted list of a closed set)
and ``ttl_seconds`` (60 to 900) when a source is signed. Nothing else is in it: no record id, no
account, no count. The caller maps ``PacketError`` to the one refusal.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from tl_mod_models.names import STORED
from tl_mod_models.resolve import Resolved, clean_label

MAX_SOURCES = 20
MIN_TTL = 60
MAX_TTL = 900
MAX_URL = 2000
CAPABILITIES = frozenset({"navigate"})
SIGNED = "signed"
EXTERNAL_MODE = "external"


class PacketError(ValueError):
    """The packet cannot be built; the text names no input."""

    def __init__(self) -> None:
        super().__init__("no packet")


def _url(value: object) -> str:
    if not isinstance(value, str) or not value.startswith("https://") or len(value) > MAX_URL:
        raise PacketError
    return value


def build_open_packet(
    resolved: Resolved,
    *,
    sign: Callable[[str], str],
    capabilities: frozenset[str] | set[str] | list[str] | tuple[str, ...],
    ttl_seconds: int | None,
) -> dict[str, Any]:
    """The open packet of ``resolved``; ``sign(file_id)`` gives the URL of a signed source."""
    label = clean_label(resolved.label)
    caps = set(capabilities)
    if not label or not caps <= CAPABILITIES:
        raise PacketError
    count = len(resolved.stored_files) + len(resolved.locators)
    if not 1 <= count <= MAX_SOURCES:  # before any token is issued
        raise PacketError
    if resolved.model.storage == STORED and not resolved.stored_files:
        raise PacketError
    if resolved.stored_files and (
        type(ttl_seconds) is not int or not MIN_TTL <= ttl_seconds <= MAX_TTL
    ):
        raise PacketError
    sources: list[dict[str, str]] = [
        {"url": _url(sign(f.file_id)), "mode": SIGNED} for f in resolved.stored_files
    ]
    sources += [{"url": _url(u), "mode": EXTERNAL_MODE} for u in resolved.locators]
    packet: dict[str, Any] = {
        "fragment": resolved.fragment,
        "label": label,
        "sources": sources,
        "capabilities": sorted(caps),
    }
    if resolved.stored_files:
        packet["ttl_seconds"] = ttl_seconds
    return packet
