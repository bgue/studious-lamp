"""Provided test, P2-VP2 T01b: the kit pages and the fake host page (ADR-0033 decisions 1 and 5)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from tl_core.locators import fragment as fr

ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
KIT = ROOT / "docs/reference/viewer-contract"
HOST = ROOT / "dev/viewer-kit/fake-host.html"
VECTORS = json.loads((KIT / "fragment-vectors.json").read_text(encoding="utf-8"))
SANDBOX = "allow-scripts allow-same-origin allow-downloads"
TYPES = ("ready", "open", "selection-changed", "create-from-selection", "attach-view", "result")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def script_of(html: str) -> str:
    found = re.findall(r"<script([^>]*)>(.*?)</script>", html, re.S)
    assert len(found) == 1 and "src=" not in found[0][0]  # one inline script, no dependency
    return found[0][1]


def test_grammar_page_holds_the_eight_examples_and_every_reason() -> None:
    page = read(KIT / "fragment.md")
    wanted = {f"ex{i}" for i in range(1, 9)}
    examples = [v["input"] for v in VECTORS["accept"] if v["id"] in wanted]
    assert len(examples) == 8 and all(e in page for e in examples)
    assert "That location is not available." in page and "fragment-vectors.json" in page
    assert all(reason in page for reason in fr.REASONS)


def test_bridge_page_names_every_type_cap_and_hostile_case() -> None:
    page = read(KIT / "bridge.md")
    assert all(f"`{t}`" in page for t in TYPES)
    for word in (
        "tl: 1",
        "64 KiB",
        "2 MiB",
        "16 KiB",
        "targetOrigin",
        "event.source",
        "Version rule",
    ):
        assert word in page
    assert "bridge-messages.schema.json" in page and "samples/" in page
    cases = page.split("## Hostile cases", 1)[1]
    assert len(re.findall(r"^\d+\. ", cases, re.M)) >= 15


def test_constraints_sheet() -> None:
    page = read(KIT / "embedding-constraints.md")
    for word in (f'sandbox="{SANDBOX}"', 'allow=""', 'referrerpolicy="no-referrer"'):
        assert word in page
    for word in ("SharedArrayBuffer", "single-threaded", "Range", "popup", "fullscreen"):
        assert word in page


def test_fake_host_is_one_dependency_free_file(tmp_path: Path) -> None:
    html = read(HOST)
    body = script_of(html)
    for word in (f'sandbox="{SANDBOX}"', 'allow=""', 'referrerpolicy="no-referrer"', "<iframe"):
        assert word in html
    assert "event.origin" in body and "event.source" in body
    assert not re.search(r"postMessage\([^)]*['\"]\*['\"]\s*\)", body)  # never a "*" target
    node = shutil.which("node")
    assert node, "node 22 is on PATH (STATE D14)"
    script = tmp_path / "host.js"
    script.write_text(body, encoding="utf-8")
    run = subprocess.run([node, "--check", str(script)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr


def test_fake_host_embeds_the_four_samples_unchanged() -> None:
    body = script_of(read(HOST))
    block = body.split("// SAMPLES-BEGIN", 1)[1].split("// SAMPLES-END", 1)[0].strip()
    match = re.fullmatch(r"const SAMPLES = (.*);", block, re.S)
    assert match is not None
    files = {p.stem: json.loads(read(p)) for p in (KIT / "samples").glob("*.json")}
    assert json.loads(match.group(1)) == files and len(files) == 4


def test_no_viewer_library_in_the_kit() -> None:
    files = [p for d in (KIT, HOST.parent) for p in d.rglob("*") if p.is_file()]
    code = re.compile(
        r"import\s[^\n]*from\s+['\"][^'\"]*(xeokit|web-ifc)|require\(['\"][^'\"]*(xeokit|web-ifc)"
        r"|<script[^>]*src=[^>]*(xeokit|web-ifc)",
        re.I,
    )
    assert files and not [p.name for p in files if code.search(read(p))]
    assert not [p.name for p in files if p.suffix in {".wasm", ".js", ".mjs", ".map"}]
