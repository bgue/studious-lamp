"""The P2-FIELD driver world and clauses 1 to 3 (P2-FIELD-T12): pure parts, no ledger, no demo.

The world is loaded with TL_DB unset (it reads the ledger only when a driver makes one). The
script's password literal must be the seed's password (T06 review F5), and the world and clause
files must stay off the inbound door: they text through ``tl_testkit`` only (the Sec-1 fence).
"""

from __future__ import annotations

import importlib
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from dev.seed.demo_project.core import PASSWORD

ROOT = Path(__file__).resolve().parents[2]
DEMOS = ROOT / "dev" / "demos"
SCRIPT = DEMOS / "P2-FIELD.sh"
WORLD = DEMOS / "p2_field_world.py"
CLAUSE_A = DEMOS / "p2_field_demo_a.py"


@pytest.fixture
def demos(monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("TL_DB", raising=False)
    monkeypatch.syspath_prepend(str(DEMOS))
    return DEMOS


def test_the_clock_is_set_and_advanced(demos: Path) -> None:
    world = importlib.import_module("p2_field_world")
    clock = world.Clock(datetime(2026, 11, 6, 20, 0, tzinfo=UTC))
    assert clock() == datetime(2026, 11, 6, 20, 0, tzinfo=UTC)
    clock.advance(seconds=90)
    assert clock() == datetime(2026, 11, 6, 20, 1, 30, tzinfo=UTC)
    clock.set(datetime(2026, 1, 1, tzinfo=UTC))
    assert clock() == datetime(2026, 1, 1, tzinfo=UTC)


def test_check_prints_ok_when_it_holds_and_raises_when_not(
    demos: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    world = importlib.import_module("p2_field_world")
    world.check(True, "a thing holds")
    assert capsys.readouterr().out == "ok a thing holds\n"
    with pytest.raises(AssertionError, match="no such thing"):
        world.check(False, "no such thing")


def test_clause_module_a_exposes_bind_notice_and_stop(demos: Path) -> None:
    module = importlib.import_module("p2_field_demo_a")
    assert set(module.CLAUSES) == {"bind", "notice", "stop"}
    assert all(callable(fn) for fn in module.CLAUSES.values())


def test_the_script_password_is_the_seed_password() -> None:
    found = re.search(r"P2_FIELD_PASSWORD=(\S+)", SCRIPT.read_text(encoding="utf-8"))
    assert found is not None
    assert found.group(1) == PASSWORD


@pytest.mark.parametrize("path", [WORLD, CLAUSE_A])
def test_the_driver_files_do_not_reach_the_inbound_door(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    assert "tl_core.channels.inbound" not in source
    assert "parse_inbound" not in source


def test_a_press_carries_an_id_unique_to_its_world(
    demos: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The fake chat counts its own ids from ``in-1`` in each process; the ledger's replay rows
    outlive the process, so the world's press must not use that counter (it was the full-run miss
    of clause 4: a first press taken for a replay of clause 3's and left unanswered)."""
    import json
    from types import SimpleNamespace

    from tl_testkit.channels import inbox
    from tl_testkit.channels.fake_chat import FakeChat

    world = importlib.import_module("p2_field_world")
    seen: list[dict[str, str]] = []
    monkeypatch.setattr(
        inbox, "deliver", lambda env, adapter, request: seen.append(json.loads(request.body))
    )
    me = SimpleNamespace(chat=FakeChat(), seq=0, run="abcd1234", receive_env=None)
    world.World.press(me, "u-1", "ref-1", "confirm")
    world.World.press(me, "u-1", "ref-1", "confirm")
    ids = [body["id"] for body in seen]
    assert ids == ["abcd1234-0001", "abcd1234-0002"]
    assert not any(i.startswith("in-") for i in ids)
    assert seen[0]["message_ref"] == "ref-1" and seen[0]["action_id"] == "confirm"
