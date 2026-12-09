"""Provided test, P2-VP2 T01b: the three kit pages (ADR-0033, 1, 5, 5a). T01d tests the host."""

from __future__ import annotations

import json
import re
from pathlib import Path

from tl_core.locators import fragment as fr

ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
KIT = ROOT / "docs/reference/viewer-contract"
PLAN = ROOT / "docs/build-spec/viewer-contract-kit.md"
HOST = ROOT / "dev/viewer-kit/fake-host.html"
VECTORS = json.loads((KIT / "fragment-vectors.json").read_text(encoding="utf-8"))
SANDBOX = "allow-scripts allow-same-origin allow-downloads"
TYPES = ("ready", "hello", "open", "show", "clear", "close", "result") + (
    "selection-changed",
    "create-from-selection",
    "attach-view",
    "navigate",
    "need-packet",
)
NAV_ONLY = ("show", "clear", "navigate")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def flat(text: str) -> str:
    return " ".join(text.split())


def test_grammar_page_holds_the_eight_examples_and_every_reason() -> None:
    page = read(KIT / "fragment.md")
    wanted = {f"ex{i}" for i in range(1, 9)}
    examples = [v["input"] for v in VECTORS["accept"] if v["id"] in wanted]
    assert len(examples) == 8 and all(e in page for e in examples)
    assert "That location is not available." in page and "fragment-vectors.json" in page
    assert all(reason in page for reason in fr.REASONS)


def test_bridge_page_has_the_twelve_row_table() -> None:
    page = read(KIT / "bridge.md")
    assert all(f"`{t}`" in page for t in TYPES)
    for kind in TYPES:
        rows = re.findall(rf"^\| `{kind}`[^\n]*$", page, re.M)
        assert len(rows) == 1, kind
        assert ("(Nav)" in rows[0]) == (kind in NAV_ONLY), kind


def test_bridge_page_names_every_cap_rule_and_file() -> None:
    page = read(KIT / "bridge.md")
    for word in (
        "tl: 1",
        "64 KiB",
        "2 MiB",
        "16 KiB",
        "targetOrigin",
        "event.source",
        "Version rule",
        "ttl_seconds",
        "capabilities",
        "frozen",
        "tl: 2",
    ):
        assert word in page, word
    assert "bridge-messages.schema.json" in page and "samples/bodies/" in page
    assert "samples/" in page and "Navigation" in page


def test_bridge_page_carries_what_a_packet_is_as_written() -> None:
    section = read(PLAN).split("## What a packet is", 1)[1].split("\n## ", 1)[0]
    text = flat(section.split("\n", 1)[1])  # the heading line is an instruction, not text
    assert len(text) > 2000 and "A packet is one small bundle" in text
    page = flat(read(KIT / "bridge.md"))
    assert "What a packet is" in page and text in page


def test_bridge_page_has_both_sequences_and_every_hostile_case() -> None:
    page = read(KIT / "bridge.md")
    for title in (
        "person opens a record, the pane follows",
        "person clicks an element, goes to a record",
    ):
        assert title in page, title
    cases = page.split("## Hostile cases", 1)[1]
    assert len(re.findall(r"^\d+\. ", cases, re.M)) >= 24
    asserted = cases.split("## Asserted, not dropped", 1)[1]
    assert len(re.findall(r"^- ", asserted, re.M)) >= 3


def test_constraints_sheet() -> None:
    page = read(KIT / "embedding-constraints.md")
    for word in (f'sandbox="{SANDBOX}"', 'allow=""', 'referrerpolicy="no-referrer"'):
        assert word in page
    for word in ("SharedArrayBuffer", "single-threaded", "Range", "popup", "fullscreen"):
        assert word in page
    for word in ("Access-Control-Allow-Origin", "Accept-Ranges", "416", "need-packet"):
        assert word in page


def test_no_viewer_library_in_the_kit() -> None:
    dirs = [d for d in (KIT, HOST.parent) if d.is_dir()]
    files = [p for d in dirs for p in d.rglob("*") if p.is_file()]
    code = re.compile(
        r"import\s[^\n]*from\s+['\"][^'\"]*(xeokit|web-ifc)|require\(['\"][^'\"]*(xeokit|web-ifc)"
        r"|<script[^>]*src=[^>]*(xeokit|web-ifc)",
        re.I,
    )
    assert files and not [p.name for p in files if code.search(read(p))]
    assert not [p.name for p in files if p.suffix in {".wasm", ".js", ".mjs", ".map"}]
