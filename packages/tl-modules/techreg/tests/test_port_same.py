"""The kit module leaves what the hand-written module left (P2-REGISTER S1b)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tl_mod_techreg import credit_source
from tl_mod_techreg.names import ITEM_EVENTS
from tl_mod_techreg.testing import ItemWorld

from .item_script import run

DATA = Path(__file__).parent / "data" / "item_script.json"


def test_the_scripted_life_leaves_what_it_left(
    world: ItemWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    recorded = json.loads(DATA.read_text(encoding="utf-8"))
    # the recorded life puts a spool and a weld on one scope item, from before that was refused
    # (S7b; ``test_credit_source.py`` holds the rule)
    monkeypatch.setattr(credit_source, "path_taken", lambda *_: False)
    found = run(world, monkeypatch)
    assert set(found) == set(recorded)  # every recorded value is read
    for part, want in recorded.items():
        assert len(found[part]) == len(want), part
        for at, (got, expected) in enumerate(zip(found[part], want, strict=True)):
            assert got == expected, f"{part}[{at}] differs from the recorded value"
    assert {e["type"] for e in found["events"]} >= ITEM_EVENTS
