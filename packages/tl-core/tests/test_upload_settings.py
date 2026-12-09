"""Provided test, P2-VP2 S6 (PHOTO-1a + W2a-1): the upload and late-window settings rows."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
ROWS = {
    r["key"]: r
    for r in yaml.safe_load(
        (ROOT / "schema/settings/platform.yaml").read_text(encoding="utf-8")
    )["settings"]
}
MIB = 1024 * 1024


@pytest.mark.parametrize(
    ("key", "default"),
    [
        ("web.upload.rate_per_10min", 120),
        ("web.upload.held_max_count", 100),
        ("web.upload.held_max_bytes", 500 * MIB),
        ("forms.late_accept_hours_with_photo", 168),
        ("idempotency.retention_days", 14),
    ],
)
def test_the_row_exists_with_the_owner_confirmed_default(key: str, default: int) -> None:
    row = ROWS[key]
    assert row["type"] == "int" and row["default"] == default
    assert set(row["scopes"]) >= {"platform", "company"}
    assert "project" not in row["scopes"] and row["lockable"] is True
    assert row["validation"]["minimum"] <= default <= row["validation"]["maximum"]


def test_the_photo_window_is_at_least_72_hours_and_below_the_retention_default() -> None:
    row = ROWS["forms.late_accept_hours_with_photo"]
    assert row["validation"]["minimum"] == 72
    # 72 <= window < retention_days * 24, for the defaults and for the widest the bounds allow
    # at the default retention
    retention_hours = ROWS["idempotency.retention_days"]["default"] * 24
    assert row["default"] < retention_hours and row["validation"]["maximum"] < retention_hours


def test_retention_stays_inside_its_old_range() -> None:
    assert ROWS["idempotency.retention_days"]["validation"]["maximum"] == 90


def test_the_idempotency_schema_text_no_longer_says_default_7() -> None:
    text = (ROOT / "schema/core/idempotency.yaml").read_text(encoding="utf-8")
    assert "default 7" not in text and "default 14" in text
