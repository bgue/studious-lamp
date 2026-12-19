"""The channel adapter registry (ADR-0035 d2; the pattern of ``tl_core.qr.registry``).

Adapters are plugins found through the entry-point group ``throughline.channels``. A plugin that
fails to load, does not satisfy the protocol, is named differently from its entry point, or shares a
name with another raises :class:`ChannelLoadError`: never a silent gap. The message keeps the
exception type only; the full text goes to the server log. An adapter named ``fake-*`` (a test
double, shipped by ``tl-testkit``) is refused unless the dev flag is on.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterable
from importlib.metadata import EntryPoint, entry_points

from tl_core.channels.reserved import ReservedWordError, reserved_set
from tl_core.channels.types import (
    ADAPTER_NAME_PATTERN,
    CHANNEL_ENTRY_POINT,
    MAX_ADAPTERS,
    ChannelAdapter,
    ChannelCapabilities,
)

log = logging.getLogger(__name__)

#: The dev flag: ``1`` lets ``fake-*`` adapters load. Off by default.
FAKES_ENV = "TL_CHANNEL_FAKES"
FAKE_PREFIX = "fake-"

_NAME = re.compile(ADAPTER_NAME_PATTERN)


class ChannelLoadError(Exception):
    """An installed channel adapter could not be loaded, or two claim one name."""


def _is_capabilities(value: object) -> bool:
    return isinstance(value, ChannelCapabilities)


def _refuse(name: str, why: str) -> ChannelLoadError:
    return ChannelLoadError(f"channel adapter {name!r}: {why}")


def _check(name: str, produced: object) -> None:
    """Raise :class:`ChannelLoadError` unless ``produced`` is a well-formed adapter.

    Every read of the plugin's attributes happens here, so a property that raises is caught by the
    caller and reported as one load error (the exception type only).
    """
    if not isinstance(produced, ChannelAdapter):
        raise _refuse(name, "its entry point must return a ChannelAdapter")
    for method in ("send", "parse_inbound", "parse_status"):
        if not callable(getattr(produced, method)):
            raise _refuse(name, f"{method} must be callable")
    if produced.name != name:
        raise _refuse(name, "its name must equal its entry-point name")
    capabilities = produced.capabilities
    if not _is_capabilities(capabilities):
        raise _refuse(name, "capabilities must be a ChannelCapabilities")
    if callable(getattr(produced, "edit", None)) != capabilities.edit:
        raise _refuse(name, "edit must exist exactly when capabilities.edit")
    try:
        reserved_set(capabilities.reserved_optout_words)
    except ReservedWordError as exc:
        raise _refuse(name, f"reserved_optout_words: {exc}") from exc


def fakes_allowed() -> bool:
    """The dev flag read from the environment (off unless ``TL_CHANNEL_FAKES`` is ``1``)."""
    return os.environ.get(FAKES_ENV) == "1"


def load_channels(
    entry_points_: Iterable[EntryPoint] | None = None, *, allow_fakes: bool | None = None
) -> dict[str, ChannelAdapter]:
    """The adapters by name, sorted by name.

    ``entry_points_`` is an iterable of entry points (a test injects plugins); the default reads
    the group ``throughline.channels``. ``allow_fakes`` defaults to the env flag. Raises
    :class:`ChannelLoadError` for a plugin that does not load or does not return a
    ``ChannelAdapter``, whose name is not its entry-point name, whose ``edit`` method and
    ``capabilities.edit`` disagree, for a duplicate name, for a ``fake-*`` adapter without the flag,
    and when more than ``MAX_ADAPTERS`` are installed.
    """
    points = entry_points(group=CHANNEL_ENTRY_POINT) if entry_points_ is None else entry_points_
    ordered = sorted(points, key=lambda e: e.name)
    if len(ordered) > MAX_ADAPTERS:
        raise ChannelLoadError(f"more than {MAX_ADAPTERS} channel adapters are installed")
    fakes = fakes_allowed() if allow_fakes is None else allow_fakes
    found: dict[str, ChannelAdapter] = {}
    for entry in ordered:
        if _NAME.fullmatch(entry.name) is None:
            raise ChannelLoadError(f"channel adapter {entry.name!r}: the name is not valid")
        if entry.name.startswith(FAKE_PREFIX) and not fakes:
            raise ChannelLoadError(
                f"channel adapter {entry.name!r} is a test double and the dev flag is off"
            )
        try:
            produced = entry.load()()
            _check(entry.name, produced)
        except ChannelLoadError:
            raise
        except Exception as exc:
            log.warning("channel adapter %r cannot be loaded: %s", entry.name, exc, exc_info=True)
            raise ChannelLoadError(
                f"channel adapter {entry.name!r} cannot be loaded: {type(exc).__name__}"
            ) from exc
        if entry.name in found:
            raise ChannelLoadError(f"channel adapter {entry.name!r} is declared twice")
        found[entry.name] = produced
    return dict(sorted(found.items()))
