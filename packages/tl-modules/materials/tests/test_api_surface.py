"""A hidden record reads as one that never existed, in views and in commands (ADR-0016)."""

from __future__ import annotations

from tl_mod_materials import api, picks
from tl_testkit.materials import acc_s3


def test_hidden_record_never_existed(world3: acc_s3.World) -> None:
    acc_s3.check_hidden(world3)


def test_reads_are_re_exported() -> None:
    names = {"Coverage", "ItemFacts", "POCover", "Pick", "Taken"}
    names |= {"coverage", "item_facts", "pick_fifo", "po_cover"}
    assert names | {"post_movements", "PostedMovement"} <= set(api.__all__)
    for name in names:
        assert getattr(api, name) is getattr(picks, name), name
