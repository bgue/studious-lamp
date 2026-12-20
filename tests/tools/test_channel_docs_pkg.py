"""Package docs of the field channel (P2-FIELD-T15a): facts the text must keep true."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from tl_mod_channel.module import CHANNEL_COMMANDS

ROOT = Path(__file__).resolve().parents[2]
MODEL_NAME = re.compile(r"\b(claude|sonnet|opus|haiku|anthropic)\b", re.IGNORECASE)
CITED = re.compile(r"\b(?:packages|tests|dev|docs)/[A-Za-z0-9_./-]+\.(?:py|md|sh|yaml|toml)\b")
STALE = ("CHANNEL_COMMANDS = ()", "S2a has none", "belong to later pieces", "This piece (S2a)")
MODULE = "packages/tl-modules/channel"
FILES = (
    f"{MODULE}/README.md",
    f"{MODULE}/AGENTS.md",
    "packages/tl-core/README.md",
    "packages/tl-core/AGENTS.md",
)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


@pytest.mark.parametrize("rel", FILES)
def test_no_model_name_no_stale_phrase_and_every_cited_path_exists(rel: str) -> None:
    text = read(rel)
    assert MODEL_NAME.search(text) is None
    assert [s for s in STALE if s in text] == []
    assert [p for p in CITED.findall(text) if not (ROOT / p).exists()] == []


def test_the_module_readme_names_every_command_and_each_surface() -> None:
    text = read(f"{MODULE}/README.md")
    assert [c.model.__name__ for c in CHANNEL_COMMANDS if c.model.__name__ not in text] == []
    for needle in (
        "tl channel bindings",
        "tl channel status",
        "tl channel relay",
        "/web/me/channels",
        "docs/modules/channel/README.md",
        "docs/runbooks/channel-hash-key.md",
        "excluded:reserved",
    ):
        assert needle in text, needle
    assert len(text.splitlines()) <= 150


def test_the_module_agents_keep_the_address_and_command_rules() -> None:
    text = read(f"{MODULE}/AGENTS.md")
    for needle in ("ch_address", "excluded:reserved", "act_as_person", "RelayThreadMessage"):
        assert needle in text, needle


def test_the_core_docs_name_the_channel_package_and_its_doors() -> None:
    readme, rules = read("packages/tl-core/README.md"), read("packages/tl-core/AGENTS.md")
    for needle in (
        "tl_core.channels",
        "notify",
        "inbound",
        "relay",
        "stopwork",
        "act_as_person",
        "receive",
    ):
        assert needle in readme, needle
    for needle in ("receive", "act_as_person", "kill switch"):
        assert needle in rules, needle
    assert len(readme.splitlines()) <= 210
