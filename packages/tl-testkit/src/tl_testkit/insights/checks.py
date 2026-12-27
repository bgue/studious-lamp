"""The Checks read (P2-INS-S2): five sources, one shape, no leak, no write.

``seed_world`` writes the rows each source reads straight into the current-state tables (the
sources are pure reads of those tables), so the file needs no ledger. ``dev/accept/P2-INS/S2.py``
reuses it.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Connection, text
from tl_adapters.db import open_uow
from tl_core.confidentiality import Viewer
from tl_core.insights import checks as core_checks
from tl_core.insights.checks import (
    record_facts,
)
from tl_core.insights.types import CheckFinding, RecordFacts
from tl_core.util import new_ulid
from tl_mod_awp import insight_checks as awp_checks
from tl_mod_correspondence import insight_checks as clock_checks
from tl_mod_materials import insight_checks as material_checks

from tl_testkit.subjects import fill_subjects

SCOPE = "project:P123"
HIDDEN_LINE = awp_checks.HIDDEN_LINE
SOURCES = (
    awp_checks.findings,
    core_checks.constraint_findings,
    core_checks.expected_link_findings,
    clock_checks.findings,
    material_checks.findings,
)
USER = Viewer(actor="user:bob", level=0, account="user:bob")


def record(
    conn: Connection, type_: str, key: str, *, scope: str = SCOPE, status: str | None = None
) -> str:
    rid = new_ulid()
    conn.execute(
        text(
            "INSERT INTO cur_core_record (id, key, type, scope, title, status, version, last_seq, "
            "created_at, updated_at) VALUES (:i, :k, :t, :s, :k, :st, 1, 1, "
            "'2026-10-01T00:00:00Z', '2026-10-01T00:00:00Z')"
        ),
        {"i": rid, "k": key, "t": type_, "s": scope, "st": status},
    )
    fill_subjects(conn, [rid])
    return rid


def seed_world(conn: Connection) -> dict[str, str]:
    """An IWP with a blocked check, an open constraint, a missing expected link and a short
    take-off line; a correspondence item with an overdue clock (a clock hangs on an item, and an
    item is the only record that can have one); one visible and one hidden record named by the
    blocked check."""
    ids = {"iwp": record(conn, "awp.IWP", "P123-IWP-PIP-0042", status="Draft")}
    ids["doc"] = record(conn, "core.Record", "P123-DOC-0001")
    ids["hidden"] = record(conn, "correspondence.Correspondence", "P123-COR-SECRET-0007")
    refs = [
        {"record_id": ids["doc"], "record_type": "core.Record", "key": "P123-DOC-0001"},
        {"record_id": ids["hidden"], "record_type": "x", "key": "P123-COR-SECRET-0007"},
    ]
    conn.execute(
        text(
            "INSERT INTO cur_awp_readiness (iwp_id, scope, evaluated_at, today, ready, facts_hash,"
            " as_of_seq) VALUES (:i, :s, '2026-10-02T08:00:00Z', '2026-10-02', :r, :h, 1)"
        ),
        {"i": ids["iwp"], "s": SCOPE, "h": "0" * 64, "r": False},
    )
    for name, state, detail, via in (
        ("documents_current", "blocked", "stale: P123-COR-SECRET-0007", refs),
        ("materials_reserved", "pending", "2 requests open", []),
        ("scaffold_tagged", "ok", "all tagged", []),
        ("permits", "n_a", "no permit module", []),
        ("tools", "unknown", "could not read", []),
    ):
        conn.execute(
            text(
                "INSERT INTO cur_awp_readiness_check (row_id, scope, iwp_id, name, version, state,"
                " detail, count_ok, count_total, resolve_via_json, as_of_seq) VALUES (:r, :s, :i,"
                " :n, '1', :st, :d, 5, 7, :v, 1)"
            ),
            {"r": new_ulid(), "s": SCOPE, "i": ids["iwp"], "n": name, "st": state, "d": detail,
             "v": json.dumps(via)},
        )  # fmt: skip
    ids["constraint"] = record(conn, "core.Constraint", "P123-CON-0001", status="Open")
    conn.execute(
        text(
            "INSERT INTO cur_core_constraint (id, scope, subject_id, phase, severity, category, "
            "source, description_text, effective_at, last_seq) VALUES (:c, :s, :i, 'ready', "
            "'blocking', 'engineering', 'manual', :d, '2026-09-01', 1)"
        ),
        {"c": ids["constraint"], "s": SCOPE, "i": ids["iwp"], "d": "x" * 200},
    )
    # a clock hangs on a correspondence item (hidden for everyone unless the item says internal)
    ids["corr"] = record(conn, "correspondence.Correspondence", "P123-COR-0003")
    conn.execute(
        text(
            "INSERT INTO cur_correspondence_correspondence (id, scope, number, direction, medium, "
            "received_via, confidentiality, last_seq) VALUES (:i, :s, 'P123-COR-0003', 'in', "
            "'letter', 'manual', 'internal', 1)"
        ),
        {"i": ids["corr"], "s": SCOPE},
    )
    clock = record(conn, "correspondence.ResponseClock", "P123-CLK-0001")
    conn.execute(
        text(
            "INSERT INTO cur_correspondence_response_clock (id, scope, item_id, item_number, label,"
            " kind, start_on, duration_days, day_type, calendar, due_on, state, last_seq) VALUES "
            "(:c, :s, :i, 'P123-COR-0003', 'Answer due', 'response_from_them', '2026-09-01', 10, "
            "'calendar', 'default', '2026-09-11', 'running', 1)"
        ),
        {"c": clock, "s": SCOPE, "i": ids["corr"]},
    )
    mto = record(conn, "materials.MTO", "P123-MTO-0001")
    item = record(conn, "materials.ProjectItem", "ELB-90")
    ids["line"] = record(conn, "materials.MTOLine", "P123-MTO-0001/001")
    conn.execute(
        text(
            "INSERT INTO cur_materials_mto_line (id, scope, mto_id, line_no, project_item_id, qty, "
            "uom, work_package_id, reserved_qty, issued_qty, last_seq) VALUES (:l, :s, :m, 1, :p,"
            " 10, 'ea', :w, 4, 0, 1)"
        ),
        {"l": ids["line"], "s": SCOPE, "m": mto, "p": item, "w": ids["iwp"]},
    )
    return ids


@contextmanager
def world(db: Any) -> Iterator[tuple[Connection, dict[str, str], RecordFacts]]:
    with open_uow(db) as uow:
        conn = uow.conn()
        ids = seed_world(conn)
        facts = record_facts(conn, ids["iwp"], USER)
        assert facts is not None
        yield conn, ids, facts


def finding(source: str, severity: str, since: str | None, label: str = "x") -> CheckFinding:
    return CheckFinding(
        source=source, subject_id="s", state="open", text=label, since=since,
        severity=severity,  # pyright: ignore[reportArgumentType]
    )  # fmt: skip
