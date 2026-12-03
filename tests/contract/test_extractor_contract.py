"""Tests of the extractor contract checks, which live in `tl_testkit.contract.extractor`."""

from __future__ import annotations

from tl_core.derivation import MAX_COLUMNS, MAX_ROWS


def test_contract_types_import() -> None:
    assert MAX_ROWS > 0 and MAX_COLUMNS > 0
