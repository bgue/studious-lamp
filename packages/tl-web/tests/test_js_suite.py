"""The node tests of the web client run under ``just gate`` (P2-VP2-S2): the viewer bridge, its
conformance test against the fake viewer, the fragment vectors, the closed shapes, the pane
start-up.

The command is the one of ``just test-js``. Node is required: a missing node fails, no skip.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
JS = ROOT / "packages" / "tl-web" / "tests" / "js"
GLOB = "packages/tl-web/tests/js/*.test.mjs"


def test_the_just_recipe_runs_the_same_command() -> None:
    recipe = (ROOT / "justfile").read_text()
    assert f"node --test '{GLOB}'" in recipe


def test_node_runs_the_js_suite() -> None:
    node = shutil.which("node")
    assert node is not None, "node is required to run the JS tests (just test-js)"
    done = subprocess.run(
        [node, "--test", GLOB], cwd=ROOT, capture_output=True, text=True, timeout=300, check=False
    )
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]
    names = {p.name for p in JS.glob("*.test.mjs")}
    assert {"bridge.test.mjs", "fragment.test.mjs", "shapes.test.mjs", "pane.test.mjs"} <= names
    assert "# fail 0" in done.stdout
