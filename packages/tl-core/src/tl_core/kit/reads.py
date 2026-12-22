"""The register reads: list, detail, export, record picker (piece S4). No clock is read here."""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection
from tl_schema.kit.ir import InputIR, KitModule, RecordIR

from tl_core import confidentiality

MAX_LIMIT = 500
#: One text for a missing, a hidden and another project's record.
MSG_NOT_FOUND = "no such record"


@dataclass(frozen=True)
class KitPage:
    """``rows``: per record its ``id``, ``version`` and every ``RecordIR.columns`` name."""

    rows: list[dict[str, Any]]
    total: int  # visible rows that match, before the limit


@dataclass(frozen=True)
class KitDetail:
    row: dict[str, Any]  # as in ``KitPage``
    children: dict[str, list[dict[str, Any]]]  # by ``ChildIR.name``; a hidden child is left out


@dataclass(frozen=True)
class RecordOption:
    """A record a ``record`` input may name: a screen shows the key and title and sends the id."""

    id: str
    key: str
    title: str


def list_register(
    conn: Connection,
    record: RecordIR,
    scope: str,
    *,
    today: str,
    list_name: str = "all",
    filters: Mapping[str, str] | None = None,  # filter name to its text; a flag is "true"
    limit: int = 200,
    offset: int = 0,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> KitPage:
    """``ValueError`` (fixed text, no caller's value) for an unknown list, filter or choice."""
    raise NotImplementedError("S4")


def read_register(
    conn: Connection,
    kit: KitModule,
    record: RecordIR,
    scope: str,
    key: str,
    *,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> KitDetail | None:
    """``None`` when absent, voided, in another project or hidden."""
    raise NotImplementedError("S4")


def export_register(record: RecordIR, page: KitPage, fmt: str) -> str:
    """``csv`` (header, newline ends, formula cells quoted) or ``jsonl``: every column, no id."""
    raise NotImplementedError("S4")


def record_options(
    conn: Connection,
    field: InputIR,
    scope: str,
    *,
    types: Collection[str],
    query: str = "",
    limit: int = 50,
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> list[RecordOption]:
    """The live records a ``record`` input may name, filtered by its states and to ``types``: what
    ``offers.readable_types`` gave for the person asking. No type: no option."""
    raise NotImplementedError("S4")


def resolve_record(
    conn: Connection,
    field: InputIR,
    scope: str,
    key: str,
    *,
    types: Collection[str],
    viewer: confidentiality.Viewer = confidentiality.LOWEST,
) -> str:
    """The id of the option ``key`` names; ``RecordNotFoundError`` (one text) otherwise."""
    raise NotImplementedError("S4")
