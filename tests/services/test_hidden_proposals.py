# ruff: noqa: F811 - the imported fixture `db` is every test's argument
"""A proposal that names a hidden record is not listed, however much else it names (ADR-0016)."""

from __future__ import annotations

from typing import Any

import pytest
from test_hidden_post_links import (
    BLIND,
    CLEARED,
    SCOPE,
    db,  # the fixture
    item,
    reading,
)
from tl_adapters.db import DbTarget, open_uow
from tl_core.proposals.types import ProposalView
from tl_core.services import proposals
from tl_core.util import new_ulid

__all__ = ["db"]  # the fixture, imported for pytest


def proposed(command: dict[str, Any]) -> ProposalView:
    return ProposalView(
        proposal_id=new_ulid(), scope=SCOPE, tool="t", agent="agent:bot", command_type="X",
        command=command, summary="s", status="pending", decided_by=None, reason=None,
        result_stream_id=None, seq=1,
    )  # fmt: skip


def deep(ident: str) -> dict[str, Any]:
    value: Any = ident
    for _ in range(12):
        value = [{"a": value}]
    return {"a": value}


@pytest.mark.parametrize("shape", ["last of 1200", "deep", "in a locator"])
def test_a_hidden_record_is_found_wherever_the_command_names_it(db: DbTarget, shape: str) -> None:
    hidden, shown = item(db, "restricted")[0], item(db)[0]

    def command(ident: str) -> dict[str, Any]:
        return {
            "last of 1200": {"lines": [new_ulid() for _ in range(1200)], "for_record_id": ident},
            "deep": deep(ident),
            "in a locator": {"fragment": f"tlf:1/m/{ident}@~"},
        }[shape]

    views = [proposed(command(hidden)), proposed(command(shown))]
    for name in (*BLIND, *CLEARED):
        with reading(db, name), open_uow(db, readonly=True) as uow:
            seen = proposals._readable(uow.conn(), views)  # pyright: ignore[reportPrivateUsage]
        assert seen == (views if name in CLEARED else views[1:]), name
