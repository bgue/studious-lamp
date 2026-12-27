"""No serving process starts on stale stored subjects (P2-HSQL-S): the API and web server, the
MCP server, ``tl lake sync`` and ``rebuild``, ``tl webhook run`` and ``replay``, and
``tl integration serve``."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest
import tl_mcp.main
import tl_mcp.server
from sqlalchemy import Connection, text
from tl_adapters.db import DbTarget, open_uow
from tl_api import main as api_main
from tl_api import startup
from tl_cli.main import app
from tl_core.modules import load_modules, use_modules
from typer.testing import CliRunner
from typer.testing import Result as RunResult


def run(target: DbTarget, *args: str) -> RunResult:
    env = {"TL_DB": str(target), "TL_ENV": "dev", "TL_WEBHOOK_ALLOWLIST": ""}
    return CliRunner().invoke(app, list(args), env=env)


def ok(result: RunResult) -> RunResult:
    assert result.exit_code == 0, result.output
    return result


def raise_punch(target: DbTarget) -> None:
    """A punch item raised from a record: the record type with a subject."""
    ok(run(target, "record", "create", "--project", "P1", "--key", "R-1", "--title", "SECRETONE"))
    ok(run(target, "punch", "raise", "--project", "P1", "--subject", "SECRETTWO", "--from", "R-1"))


def empty_table(target: DbTarget) -> int:
    raise_punch(target)
    with open_uow(target) as uow:
        uow.conn().execute(text("DELETE FROM cur_core_subject"))
    return 2


def one_stale_row(target: DbTarget) -> int:
    raise_punch(target)
    with open_uow(target) as uow:
        done = uow.conn().execute(
            text("UPDATE cur_core_subject SET subject_id = NULL WHERE subject_id IS NOT NULL")
        )
        assert done.rowcount == 1
    return 1


def a_type_gained_a_link(target: DbTarget) -> int:
    """Written by a release whose punch items named no subject; read by this one."""
    before = [
        dataclasses.replace(
            spec,
            subjects=tuple(s for s in spec.subjects if s.record_type != "quality.PunchItem"),
        )
        for spec in load_modules()
    ]
    with use_modules(before):
        raise_punch(target)
    return 1


STATES = [empty_table, one_stale_row, a_type_gained_a_link]


@dataclasses.dataclass
class Start:
    code: int
    said: str
    served: bool


def api_server(target: DbTarget, tmp_path: Path, mp: pytest.MonkeyPatch, capsys) -> Start:
    served: list[bool] = []
    fake = SimpleNamespace(started=True, run=lambda: served.append(True))
    mp.setattr(api_main, "started_server", lambda *a: fake)
    mp.setenv("TL_ENV", "dev")
    capsys.readouterr()
    code = api_main.main(["--db", str(target), "--tokens", str(tmp_path / "tokens.json")])
    return Start(code, capsys.readouterr().err, bool(served))


def mcp_server(target: DbTarget, tmp_path: Path, mp: pytest.MonkeyPatch, capsys) -> Start:
    served: list[bool] = []
    fake = SimpleNamespace(run=lambda transport: served.append(True))
    mp.setattr(tl_mcp.server, "build_server", lambda *a, **k: fake)
    mp.setattr(tl_mcp.main, "token_from_env", lambda: "token")
    mp.setattr(tl_mcp.main, "resolve_agent", lambda *a: SimpleNamespace(actor="agent:a"))
    capsys.readouterr()
    code = tl_mcp.main.main(["--db", str(target)])
    return Start(code, capsys.readouterr().err, bool(served))


def command(*args: str) -> Callable[..., Start]:
    def start(target: DbTarget, tmp_path: Path, mp: pytest.MonkeyPatch, capsys) -> Start:
        words = [str(tmp_path / "lake") if a == "LAKE" else a for a in args]
        result = run(target, *words)
        return Start(result.exit_code, result.stderr, result.exit_code == 0)

    return start


LAKE = ("lake", "--lake-dir", "LAKE", "sync")
#: entry -> (how it is started, its exit code when it refuses)
ENTRIES: dict[str, tuple[Callable[..., Start], int]] = {
    "api": (api_server, 2),
    "mcp": (mcp_server, 2),
    "lake-sync": (command(*LAKE), 1),
    "lake-watch": (command(*LAKE, "--watch", "--max-runs", "1"), 1),
    "lake-rebuild": (command("lake", "--lake-dir", "LAKE", "rebuild", "--yes"), 1),
    "webhook-run": (command("webhook", "run", "--once"), 1),
    "integration-serve": (command("integration", "serve", "--once"), 1),
}


@pytest.fixture
def target(new_db: Callable[[], DbTarget]) -> DbTarget:
    db = new_db()
    ok(run(db, "init"))
    return db


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("entry", ENTRIES)
def test_an_entry_refuses_and_starts_after_the_rebuild(
    target: DbTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
    state: Callable[[DbTarget], int],
) -> None:
    start, refused = ENTRIES[entry]
    count = state(target)

    before = start(target, tmp_path, monkeypatch, capsys)

    assert (before.code, before.served) == (refused, False), before.said
    assert f"{count} records differ" in before.said
    assert "projections rebuild --only core_subject" in before.said
    with open_uow(target, readonly=True) as uow:
        ids = [str(r[0]) for r in uow.conn().execute(text("SELECT id FROM cur_core_record"))]
    assert ids and not any(one in before.said for one in [*ids, "SECRET", "R-1"])

    ok(run(target, "projections", "rebuild", "--only", "core_subject"))
    after = start(target, tmp_path, monkeypatch, capsys)
    assert (after.code, after.served) == (0, True), after.said


@pytest.mark.parametrize("entry", ENTRIES)
def test_a_check_that_fails_in_the_database_is_a_refusal_at_every_entry(
    target: DbTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
) -> None:
    def broken(conn: Connection) -> None:
        conn.execute(text("SELECT 1 FROM no_such_SECRET"))

    monkeypatch.setattr(startup, "subject_drift", broken)
    start, refused = ENTRIES[entry]

    result = start(target, tmp_path, monkeypatch, capsys)

    assert (result.code, result.served) == (refused, False), result.said
    assert "could not be checked" in result.said
    assert "SECRET" not in result.said and "Traceback" not in result.said


@pytest.mark.parametrize("entry", ENTRIES)
def test_a_new_empty_ledger_starts(
    target: DbTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entry: str,
) -> None:
    after = ENTRIES[entry][0](target, tmp_path, monkeypatch, capsys)
    assert (after.code, after.served) == (0, True), after.said


def files_of(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


def test_a_refused_lake_rebuild_leaves_the_old_lake_byte_for_byte(
    target: DbTarget, tmp_path: Path
) -> None:
    lake = tmp_path / "lake"
    words = ("lake", "--lake-dir", str(lake), "rebuild")
    raise_punch(target)
    ok(run(target, *words, "--yes"))
    before = files_of(lake)
    with open_uow(target) as uow:
        uow.conn().execute(text("UPDATE cur_core_subject SET subject_id = NULL"))

    for extra in (["--yes"], []):  # refused before the question about --yes
        result = run(target, *words, *extra)
        assert result.exit_code == 1 and "1 records differ" in result.stderr, result.output
        assert before and files_of(lake) == before

    ok(run(target, "projections", "rebuild", "--only", "core_subject"))
    ok(run(target, *words, "--yes"))


@pytest.mark.parametrize(
    "span",
    [["--from-seq", "1", "--to-seq", "99"], ["--since", "2000-01-01", "--until", "2999-01-01"]],
)
def test_a_webhook_replay_is_refused_and_queues_nothing(target: DbTarget, span: list[str]) -> None:
    hook = ("--project", "P1", "--name", "n", "--url", "http://127.0.0.1:9/h")
    added = ok(run(target, "webhook", "add", *hook))
    (subscription,) = [
        line.removeprefix("subscription ")
        for line in added.stdout.splitlines()
        if line.startswith("subscription ")
    ]
    one_stale_row(target)

    def queued() -> int:
        with open_uow(target, readonly=True) as uow:
            return uow.conn().execute(text("SELECT COUNT(*) FROM wh_delivery")).scalar_one()

    result = run(target, "webhook", "replay", subscription, *span)
    assert result.exit_code == 1 and "1 records differ" in result.stderr, result.output
    assert queued() == 0

    ok(run(target, "projections", "rebuild", "--only", "core_subject"))
    ok(run(target, "webhook", "replay", subscription, *span))
    assert queued() > 0


def test_a_repair_command_is_not_refused_by_the_start_check(target: DbTarget) -> None:
    one_stale_row(target)
    result = run(target, "ledger", "verify")
    assert result.exit_code == 1 and "start again" not in result.output, result.output
