"""dev/release/decoy_index.py builds its hostile index on fixtures (P2-REL-T09). No server."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def test_every_release_name_is_offered_higher_and_at_the_release_version(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location(
        "decoy_index", REPO / "dev" / "release" / "decoy_index.py"
    )
    assert spec is not None and spec.loader is not None
    decoy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(decoy)
    release = tmp_path / "release"
    release.mkdir()
    for name in ("tl_core", "tl_mod_awp"):
        (release / f"{name}-0.1.0-py3-none-any.whl").write_bytes(b"")
    assert decoy.build_index(release, tmp_path / "index") == ["tl-core", "tl-mod-awp"]
    page = (tmp_path / "index" / "simple" / "tl-mod-awp" / "index.html").read_text("utf-8")
    assert "tl_mod_awp-99.0.0-py3-none-any.whl" in page
    assert "tl_mod_awp-0.1.0-py3-none-any.whl" in page
    # importing a decoy leaves its name in the marker file
    with zipfile.ZipFile(tmp_path / "index" / "files" / "tl_core-99.0.0-py3-none-any.whl") as zf:
        zf.extractall(tmp_path / "site")
    marker = tmp_path / "marker"
    subprocess.run(
        [sys.executable, "-c", "import tl_core"],
        cwd=tmp_path / "site",
        env={**os.environ, "TL_DECOY_MARKER": str(marker), "PYTHONPATH": str(tmp_path / "site")},
        check=True,
    )
    assert marker.read_text("utf-8") == "tl_core\n"
