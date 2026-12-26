"""The full demo project: no drift after its live writes, nor after a full rebuild (P2-HSQL-T).

On SQLite the project comes from the demo world cache of ``tests/tools``; on Postgres it is
generated."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from subject_cases import stored  # pyright: ignore
from tl_adapters.db import DbTarget, is_postgres, open_uow, rebuild_projections
from tl_core.modules import load_modules
from tl_core.projection import subject

ROOT = Path(__file__).resolve().parents[2]


def _cache() -> Any:
    """The demo world cache, loaded from its ``conftest.py`` under a name of its own."""
    name = "demo_world_cache_of_tools"
    found = importlib.util.spec_from_file_location(name, ROOT / "tests" / "tools" / "conftest.py")
    assert found is not None and found.loader is not None
    module = importlib.util.module_from_spec(found)
    sys.modules[name] = module
    found.loader.exec_module(module)
    return module.DemoWorldCache(ROOT / ".gate" / module.CACHE_DIRNAME)


@pytest.mark.timeout(2400)  # the whole project is generated on Postgres
def test_the_demo_project_has_no_drift(new_db: Callable[[], DbTarget], tmp_path: Path) -> None:
    db = new_db()
    run = subprocess.run if is_postgres(db) else _cache()
    done = run(
        [sys.executable, "-m", "dev.seed.demo_project", "--db", str(db),
         "--objects", str(tmp_path / "objects")],
        cwd=ROOT,
        env={**os.environ, "TL_ENV": "dev", "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=1800,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-2000:]
    live = stored(db)
    declaring = {link[0] for link in subject._links(load_modules())}
    with open_uow(db, readonly=True) as uow:
        assert subject.subject_drift(uow.conn()) == []
        from sqlalchemy import text

        kinds = dict(uow.conn().execute(text("SELECT id, type FROM cur_core_record")).all())
    assert sorted(live) == sorted(kinds)
    assert len({kinds[i] for i, about in live.items() if about} & declaring) >= 12
    rebuild_projections(db)
    assert stored(db) == live
    with open_uow(db, readonly=True) as uow:
        assert subject.subject_drift(uow.conn()) == []
