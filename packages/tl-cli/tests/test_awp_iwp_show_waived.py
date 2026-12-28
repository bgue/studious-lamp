"""P2-I5-T12a: `tl awp iwp show` lists each waived constraint with who waived it and why."""

# ruff: noqa: F811
from __future__ import annotations

import pytest
from sqlalchemy import text
from test_awp_progress import Built, built  # noqa: F401
from tl_adapters.db import open_uow
from tl_core.constraints import raise_constraint
from tl_core.constraints.commands import ClearConstraint
from tl_core.constraints.handlers import handle_clear_constraint
from tl_mod_awp.readiness import engine
from tl_testkit.awp.s3_checks import readiness


def raise_check(b: Built) -> str:
    with open_uow(b.w.db) as uow:
        made = raise_constraint(
            uow,
            subject_id=b.iwp,
            phase="start",
            severity="blocking",
            category="materials",
            source="check",
            check_name="t12a",
            facts_hash="a" * 64,
            by_module="awp",
        )
    return str(made.constraint_id)


def clear(b: Built, constraint: str, who: str, reason: str) -> None:
    cmd = ClearConstraint(
        actor=f"user:{who}",
        source="test",
        scope="project:P123",
        constraint=constraint,
        reason=reason,
    )
    with open_uow(b.w.db) as uow:
        handle_clear_constraint(uow, cmd)


def test_a_waived_constraint_is_listed_with_who_and_why(built: Built) -> None:
    lines = built.cli.ok("iwp", "show", built.number)
    assert "waived constraints 0" in lines
    assert "open constraints 0" in lines
    cid = raise_check(built)
    assert "open constraints 1" in built.cli.ok("iwp", "show", built.number)
    clear(built, cid, "ada", "accepted risk, pipe is lined")
    lines = built.cli.ok("iwp", "show", built.number)
    assert "open constraints 0" in lines
    at = lines.index("waived constraints 1")
    assert lines[at + 1].endswith("waived by user:ada: accepted risk, pipe is lined")
    assert lines[at + 1].startswith("  P123-")
    assert lines[at + 2].startswith("signoffs ")


def test_a_cleared_constraint_that_was_not_waived_is_not_listed(built: Built) -> None:
    with open_uow(built.w.db) as uow:
        made = raise_constraint(
            uow,
            subject_id=built.iwp,
            phase="start",
            severity="blocking",
            category="materials",
            source="manual",
            check_name=None,
            facts_hash=None,
            by_module="awp",
            owner="user:uma",
        )
    clear(built, str(made.constraint_id), "ada", "done")
    lines = built.cli.ok("iwp", "show", built.number)
    assert "waived constraints 0" in lines
    assert not [ln for ln in lines if "waived by" in ln]


@pytest.mark.parametrize("waived", [True, False])
def test_hash_and_sign_off_name_the_waived_checks(
    built: Built, monkeypatch: pytest.MonkeyPatch, waived: bool
) -> None:
    """P2-REQ1-R2 (review F9): what a signer on the command line is shown beside the hash."""
    monkeypatch.setattr(engine, "load_checks", dict)  # the fresh run at sign-off asks nothing
    readiness(built.w, built.iwp, True)
    detail = "0/1 met; waived" if waived else "0/1 met"
    with open_uow(built.w.db) as uow:
        uow.conn().execute(
            text(
                "INSERT INTO cur_awp_readiness_check (row_id, scope, iwp_id, name, version, "
                "state, detail, as_of_seq) VALUES ('r', 'project:P123', :i, 'zz_stock', '1', "
                "'blocked', :d, 1)"
            ),
            {"i": built.iwp, "d": detail},
        )
    built.w.set_status(built.iwp, "Ready")
    said = built.cli.ok("iwp", "hash", built.number)
    assert said[1:] == (["waived zz_stock"] if waived else [])
    digest = said[0].removeprefix("record hash ")
    signed = built.cli.ok("iwp", "sign-off", built.number, "--hash", digest, "--actor", "user:ada")
    assert signed[0].startswith("sign-off ")
    assert signed[1:] == (["waived zz_stock"] if waived else [])
