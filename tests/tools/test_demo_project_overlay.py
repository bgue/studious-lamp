"""The demo project's schema directory is left alone while it is right."""

from __future__ import annotations

from pathlib import Path

from tl_schema.registry import DEFAULT_SCHEMA_DIR

from dev.seed.demo_project.overlay import CALENDAR, build_overlay


def test_a_right_overlay_is_not_built_again(tmp_path: Path) -> None:
    target = build_overlay(tmp_path / "deep" / "overlay")
    before = target.stat().st_ino
    assert build_overlay(target).stat().st_ino == before
    assert [p.name for p in target.parent.iterdir()] == ["overlay"]


def test_the_overlay_is_every_fixture_and_the_project_calendar(tmp_path: Path) -> None:
    target = build_overlay(tmp_path / "overlay")
    source = Path(DEFAULT_SCHEMA_DIR)
    assert {p.name for p in target.iterdir()} == {p.name for p in source.iterdir()}
    calendars = {p.name for p in (source / "calendars").iterdir()} | {CALENDAR.name}
    assert {p.name for p in (target / "calendars").iterdir()} == calendars


def test_a_wrong_overlay_is_built_again(tmp_path: Path) -> None:
    target = build_overlay(tmp_path / "overlay")
    own = target / "calendars" / CALENDAR.name
    own.write_text("old", encoding="utf-8")
    build_overlay(target)
    assert own.read_bytes() == CALENDAR.read_bytes()
    (target / "left-over").mkdir()
    build_overlay(target)
    assert not (target / "left-over").exists()
