"""Provided test, P2-VP2 T01d: the fake host page of the viewer contract kit (ADR-0033, 5)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
KIT = ROOT / "docs/reference/viewer-contract"
HOST = ROOT / "dev/viewer-kit/fake-host.html"
SANDBOX = "allow-scripts allow-same-origin allow-downloads"
SCRIPT_LINES = 200  # outside the SAMPLES block


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def script_of(html: str) -> str:
    found = re.findall(r"<script([^>]*)>(.*?)</script>", html, re.S)
    assert len(found) == 1 and "src=" not in found[0][0]  # one inline script, no dependency
    return found[0][1]


def samples_block(body: str) -> str:
    return body.split("// SAMPLES-BEGIN", 1)[1].split("// SAMPLES-END", 1)[0]


def test_fake_host_is_one_dependency_free_file(tmp_path: Path) -> None:
    html = read(HOST)
    body = script_of(html)
    for word in (f'sandbox="{SANDBOX}"', 'allow=""', 'referrerpolicy="no-referrer"', "<iframe"):
        assert word in html
    assert "event.origin" in body and "event.source" in body
    assert not re.search(r"postMessage\([^)]*['\"]\*['\"]\s*\)", body)  # never a "*" target
    assert "innerHTML" not in body  # every printed value goes in with textContent
    node = shutil.which("node")
    assert node, "node 22 is on PATH (STATE D14)"
    script = tmp_path / "host.js"
    script.write_text(body, encoding="utf-8")
    run = subprocess.run([node, "--check", str(script)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    outside = body.replace(samples_block(body), "")
    assert len(outside.strip().splitlines()) <= SCRIPT_LINES


def test_fake_host_embeds_the_four_samples_unchanged() -> None:
    block = samples_block(script_of(read(HOST))).strip()
    match = re.fullmatch(r"const SAMPLES = (.*);", block, re.S)
    assert match is not None
    files = {p.stem: json.loads(read(p)) for p in (KIT / "samples").glob("*.json")}
    assert json.loads(match.group(1)) == files and len(files) == 4


def test_fake_host_speaks_the_twelve_type_bridge() -> None:
    html = read(HOST)
    body = script_of(html)
    for kind in ("hello", "need-packet", "navigate", "show", "clear", "close", "ready", "open"):
        assert re.search(rf"[\"']{kind}[\"']", body), kind
    assert "capabilities" in body
    box = re.search(r"<input[^>]*type=\"checkbox\"[^>]*>", html)
    assert box is not None and "Navigation on" in html  # the tick box and its label
    assert not re.search(r"\bchecked\b", box.group(0))  # off by default
