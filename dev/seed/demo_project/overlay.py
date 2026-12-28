"""The schema directory the demo project reads: the fixtures plus the P200 working calendar.

The response clocks of the correspondence module count on ``<project>-default@<n>`` in the schema
directory's ``calendars/`` folder. The committed fixtures hold the P123 calendar only, so the
generator builds ``dev/data/demo-project-schema/`` (symlinks to every fixture, and a ``calendars``
folder that adds ``P200-default@1.yaml``) and points ``TL_SCHEMA_DIR`` at it. A client of the demo
ledger (``tl serve``, the TUI) needs the same ``TL_SCHEMA_DIR`` to read a clock.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from tl_schema.registry import DEFAULT_SCHEMA_DIR

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OVERLAY = ROOT / "dev" / "data" / "demo-project-schema"
CALENDAR = HERE / "data" / "P200-default@1.yaml"


def _links(source: Path) -> dict[str, Path]:
    """Path in the overlay to the fixture it stands for."""
    found = {e.name: e.resolve() for e in source.iterdir() if e.name != "calendars"}
    found |= {f"calendars/{e.name}": e.resolve() for e in (source / "calendars").iterdir()}
    return found


def _is_current(target: Path, links: dict[str, Path]) -> bool:
    calendars = target / "calendars"
    if not calendars.is_dir():
        return False
    names = {e.name for e in target.iterdir() if e.name != "calendars"}
    names |= {f"calendars/{e.name}" for e in calendars.iterdir()}
    own = calendars / CALENDAR.name
    return (
        names == {*links, f"calendars/{CALENDAR.name}"}
        and all((target / name).resolve() == fixture for name, fixture in links.items())
        and own.read_bytes() == CALENDAR.read_bytes()
    )


def build_overlay(target: Path = OVERLAY) -> Path:
    """Make the overlay directory, or leave it when it is right, and return it.

    Another generator, tour or server of this checkout may be reading it, so a directory that is
    right is never taken away, and a new one is built beside it and moved into place."""
    links = _links(Path(DEFAULT_SCHEMA_DIR))
    if _is_current(target, links):
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(prefix=f"{target.name}.", dir=target.parent))
    (fresh / "calendars").mkdir()
    for name, fixture in sorted(links.items()):
        (fresh / name).symlink_to(fixture)
    shutil.copyfile(CALENDAR, fresh / "calendars" / CALENDAR.name)
    fresh.chmod(0o755)
    if target.exists():
        shutil.rmtree(target)
    try:
        fresh.rename(target)
    except OSError:  # another build was first
        shutil.rmtree(fresh)
        if not _is_current(target, links):
            raise
    return target


def use_overlay() -> Path:
    """Build the overlay and make it the schema directory of this process."""
    target = build_overlay()
    os.environ["TL_SCHEMA_DIR"] = str(target)
    return target
