"""``tl permit kinds --project P`` (P2-SITEFORMS T3): the kinds in force, the access word, and the
stage forms, on a dev ledger file made by the permits ``World`` (as ``test_cli_permit_read.py``)."""

from __future__ import annotations

import re
from pathlib import Path

from tl_adapters.db import DbTarget
from tl_cli.main import app
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_testkit.permits.permit_world import PASSWORD, World
from typer.testing import CliRunner, Result

STAGES = ["request", "issue", "sign_on", "hand_back"]
LINE = re.compile(
    r"^(?P<code>\S+)  \S+@\S+  gas \S+  isolation \S+  validity \S+  forms (?P<forms>.+)$"
)


def on_server(db: DbTarget) -> bool:
    return str(db).startswith("postgresql")


def kinds(db: DbTarget, tmp: Path, *argv: str, who: str = "user:vera") -> Result:
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp / "session.json")}
    if on_server(db) and who.startswith("user:"):
        # a server is never a file the caller owns: sign in as the actor first (ADR-0009 add. 3)
        signed = CliRunner().invoke(
            app,
            ["--db", str(db), "login", who.removeprefix("user:"), "--password-stdin"],
            env=env,
            input=PASSWORD,
        )
        assert signed.exit_code == 0, signed.output
    result = CliRunner().invoke(
        app,
        ["--db", str(db), "permit", "kinds", "--project", "P123", "--actor", who, *argv],
        env=env,
    )
    assert "Traceback" not in result.output
    return result


def test_the_shipped_pack_lists_its_kinds_in_code_order_with_a_form_per_stage(
    db: DbTarget, tmp_path: Path
) -> None:
    World(db).people()
    shown = kinds(db, tmp_path)
    assert shown.exit_code == 0, shown.output
    lines = shown.stdout.splitlines()
    assert lines[0] == f"permit kinds: {len(lines) - 1}" and len(lines) - 1 == 6
    codes = []
    for line in lines[1:]:
        found = LINE.match(line)
        assert found is not None, line
        codes.append(found["code"])
        stages = [part.split("=")[0] for part in found["forms"].split("  ")]
        assert stages == STAGES, line
    assert codes == sorted(codes)


def test_with_no_pack_in_force_the_count_is_zero(db: DbTarget, tmp_path: Path) -> None:
    World(db).people()
    empty = tmp_path / "no-packs"
    empty.mkdir()
    with use_provider(DirectorySchemaProvider(empty)):
        shown = kinds(db, tmp_path)
    assert shown.exit_code == 0, shown.output
    assert shown.stdout.strip() == "permit kinds: 0"


def test_a_reader_without_permits_view_is_refused(db: DbTarget, tmp_path: Path) -> None:
    World(db).people()
    refused = kinds(db, tmp_path, who="agent:bot")
    assert refused.exit_code != 0
    # an agent has no sign-in, so a server turns it away before the word is asked
    assert ("error: not signed in" if on_server(db) else "error: forbidden") in refused.output
