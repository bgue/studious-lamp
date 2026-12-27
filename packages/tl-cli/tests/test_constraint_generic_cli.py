"""P2-REQ1-C2 at the command line: ``tl wf`` offers nothing on a constraint and refuses it."""

from __future__ import annotations

import importlib
from pathlib import Path

from tl_adapters.db import as_target, create_schema, open_uow
from tl_cli.main import app
from tl_core import confidentiality as cf
from tl_core.constraints.commands import RaiseConstraint
from tl_core.constraints.handlers import handle_raise_constraint
from typer.testing import CliRunner

SCOPE = "project:P123"


def test_wf_show_and_transition(tmp_path: Path) -> None:
    db = as_target(str(tmp_path / "tl.db"))
    create_schema(db)
    world = importlib.import_module("tl_testkit.awp.awp_world").World(db)
    world.people()
    world.editions()
    cmd = RaiseConstraint(
        actor="user:uma",
        source="test",
        scope=SCOPE,
        subject=world.iwp(discipline="PIP", title="Spools"),
        phase="ready",
        severity="blocking",
        category="materials",
        owner="user:uma",
        due_at="2026-12-01",
    )
    with open_uow(db) as uow, cf.use_viewer(cf.viewer_for_actor(uow.conn(), cmd.actor)):
        key = str(handle_raise_constraint(uow, cmd).key)

    runner = CliRunner()
    where = ["--db", str(db), "wf"]
    shown = runner.invoke(app, [*where, "show", "--project", "P123", key])
    assert shown.exit_code == 0, shown.output
    assert "state: Open" in shown.output
    assert "option " not in shown.output
    moved = runner.invoke(app, [*where, "transition", "--project", "P123", key, "withdraw"])
    assert moved.exit_code == 1
    assert moved.output.strip().splitlines() == [
        "error: TransitionWorkflow cannot change a core.Constraint record: it changes through "
        "the constraint commands"
    ]
