"""Module doc and runbooks of the field channel (P2-FIELD-T15b): facts the text must keep true."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from tl_mod_channel.module import CHANNEL_COMMANDS

ROOT = Path(__file__).resolve().parents[2]
MODEL_NAME = re.compile(r"\b(claude|sonnet|opus|haiku|anthropic)\b", re.IGNORECASE)
CITED = re.compile(r"\b(?:packages|tests|dev|docs)/[A-Za-z0-9_./-]+\.(?:py|md|sh|yaml|toml)\b")
MODULE_DOC = "docs/modules/channel/README.md"
PRELIVE = "docs/runbooks/field-channel-prelive.md"
KILL = "docs/runbooks/channel-kill-switch.md"
HASH_KEY = "docs/runbooks/channel-hash-key.md"
FILES = (MODULE_DOC, PRELIVE, KILL, HASH_KEY)
# What the pre-live checklist (G8) must carry, as phrases of the text.
PRELIVE_ROWS = (
    "test_field_walk.py",
    "Postgres",
    "provider",
    "region",
    "hash key",
    "kill switch",
    "per-address reply limit",
    "send after commit",
    "verifier",
    "listener",
    "killed",
    "L1",
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


@pytest.mark.parametrize("rel", FILES)
def test_no_model_name_and_every_cited_path_exists(rel: str) -> None:
    text = read(rel)
    assert MODEL_NAME.search(text) is None
    assert [p for p in CITED.findall(text) if not (ROOT / p).exists()] == []


def test_the_module_doc_names_every_channel_setting_and_command() -> None:
    text = read(MODULE_DOC)
    keys = re.findall(
        r"^\s*- key: (channel\.[a-z_.]+)", read("schema/settings/platform.yaml"), re.M
    )
    assert len(keys) >= 19
    assert [k for k in keys if k not in text] == []
    assert [c.model.__name__ for c in CHANNEL_COMMANDS if c.model.__name__ not in text] == []
    for needle in (PRELIVE, KILL, HASH_KEY, "docs/adr/0035", "docs/adr/0038"):
        assert needle in text, needle


def test_the_prelive_checklist_carries_every_row_and_marks_walks_as_not_run() -> None:
    text = read(PRELIVE)
    assert [row for row in PRELIVE_ROWS if row not in text] == []
    assert "not run" in text and "G8" in text


def test_the_kill_switch_runbook_says_what_it_drops() -> None:
    text = read(KILL)
    for needle in ("channel.kill_switch", "STOP", "HALT", "killed", "feed"):
        assert needle in text, needle


def test_the_hash_key_runbook_points_at_the_prelive_checklist() -> None:
    assert PRELIVE in read(HASH_KEY)
