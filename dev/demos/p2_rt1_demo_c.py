"""Demo clauses 7 and 8 of P2-RT1 (ticket P2-RT1-T5c2): ``CLAUSES`` of ``p2_rt1_demo.py``.

``credit`` (7) and ``hidden`` (8); clauses 5 and 6 are in ``p2_rt1_demo_b.py``. Each is
``Callable[[World], str]`` and returns its RESULT line; ``ok <what>`` lines are printed as the
checks pass. A clause may be run twice. The shared contract is ``p2_rt1_world.py``.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_mod3_demo import normal, ok  # noqa: E402
from p2_rt1_world import (  # noqa: E402
    PROJECT,
    SCOPE,
    World,
    assignment_key,
    check,
    issue_code,
    steps_of,
)
from sqlalchemy import text  # noqa: E402
from tl_adapters.db import as_target  # noqa: E402
from tl_api.app import create_app  # noqa: E402
from tl_api.settings import ApiSettings  # noqa: E402
from tl_api.tokens import TokenStore  # noqa: E402
from tl_cli import session  # noqa: E402
from tl_cli.main import app as cli_app  # noqa: E402
from tl_core import confidentiality as cf  # noqa: E402
from tl_core.auth import sessions  # noqa: E402
from tl_core.modules import ConfidentialSource, confidential_sources  # noqa: E402
from typer.testing import CliRunner  # noqa: E402

CLASS_TABLE = "rt1_demo_class"


def earned(world: World, iwp: str) -> Decimal:
    rows = world.rows("SELECT earned_pct FROM cur_awp_iwp_progress WHERE iwp_id = :i", i=iwp)
    return Decimal(str(rows[0]["earned_pct"])) if rows else Decimal(0)


def credit(world: World) -> str:
    work = world.work()
    mo = world.api("mokafor")
    pour = steps_of(world, work.key)["pour"]
    if pour["state"] != "confirmed":
        check(pour["state"] == "done", f"run clause 5 first: the pour is {pour['state']}")
        got = earned(world, work.iwp_id)
        check(
            got == 50, f"BLOCKED: the stored figure is {got}, expected 50 before the pour confirm"
        )
        ok("earned 50: the unconfirmed pour moved nothing")
        status, history = mo.get(f"/records/{work.id}/history")
        check(status == 200, f"the history answered {status}")
        seen = [
            e["event_id"]
            for e in history
            if e["event_type"] == "Step.Recorded"
            and e["payload"]["step_key"] == "pour"
            and e["payload"]["attempt"] == pour["attempt"]
        ]
        check(bool(seen), "no Step.Recorded event for the pour")
        mo.ok("ConfirmStep", traveler_id=work.id, step_key="pour", attempt=pour["attempt"],
              seen_fact_event_ids=seen)  # fmt: skip
    got = earned(world, work.iwp_id)
    check(got == 90, f"BLOCKED: the stored figure is {got}, expected 90 after the pour confirm")
    n = world.scalar(
        "SELECT COUNT(*) AS n FROM events "
        "WHERE stream_id = :i AND event_type = 'IWP.ProgressRecorded'",
        i=work.iwp_id,
    )
    check(int(n) >= 2, f"the IWP has {n} IWP.ProgressRecorded events")
    ok(f"earned 90 after the pour; {n} IWP.ProgressRecorded events")
    return "earned 50 after the confirmed steps, 90 after the pour; unconfirmed work moved nothing"


@contextmanager
def classes(world: World) -> Iterator[None]:
    """The class table (Q9 a): ``restricted`` for the first seeded traveler's item, ``internal`` for
    every other scope item; the source is patched in for the block, the table dropped after."""
    secret = os.environ["P2_RT1_SECRET_ITEM"]
    source = ConfidentialSource(
        record_types=frozenset({"awp.ScopeItem"}),
        table=CLASS_TABLE,
        id_column="id",
        class_column="cls",
    )
    with world.backend(False) as uow:
        conn = uow.conn()
        conn.execute(text(f"DROP TABLE IF EXISTS {CLASS_TABLE}"))
        conn.execute(text(f"CREATE TABLE {CLASS_TABLE} (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        for row in conn.execute(text("SELECT id FROM cur_awp_scope_item")).all():
            cls = "restricted" if row.id == secret else "internal"
            conn.execute(
                text(f"INSERT INTO {CLASS_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": row.id, "c": cls},
            )
    try:
        with mock.patch.object(
            cf, "confidential_sources", lambda: [*confidential_sources(), source]
        ):
            yield
    finally:
        with world.backend(False) as uow:
            uow.conn().execute(text(f"DROP TABLE IF EXISTS {CLASS_TABLE}"))


def hidden(world: World) -> str:
    work = world.work()
    target = world.one(
        "SELECT t.id AS id, r.key AS key, t.subject_id AS item FROM cur_route_traveler t "
        "JOIN cur_core_record r ON r.id = t.id WHERE r.scope = :s AND t.id != :w ORDER BY r.key",
        s=SCOPE, w=work.id,
    )  # fmt: skip
    key, tid = str(target["key"]), str(target["id"])
    gone = re.sub(r"\d+$", "9999", work.key)
    akey = assignment_key(world, tid, "formwork")
    check(akey is not None, "the first seeded traveler has no assignment")
    assert akey is not None
    agone = re.sub(r"\d+$", "9999", akey)
    code = issue_code(world, tid)
    nonsense = "2" * len(code)
    os.environ["TL_WEB"] = "on"
    os.environ["P2_RT1_SECRET_ITEM"] = str(target["item"])
    target_db = as_target(os.environ["TL_DB"])
    tokens = Path(os.environ["P2_RT1_WORKDIR"]) / "hidden-tokens.json"
    cli_env = {
        "TL_ENV": "dev",
        "TL_DB": str(target_db),
        "TL_SESSION_FILE": str(tokens.parent / "hidden-session.json"),
    }

    def reader(who: str) -> TestClient:
        client = TestClient(app, raise_server_exceptions=False)
        _, token = sessions.sign_in(world.backend, username=who, password=world.password)
        client.headers.update({"Authorization": f"Bearer {token}"})
        return client

    def pair(client: TestClient, path: str, a: str, b: str) -> tuple[Any, Any]:
        return client.get(path.format(a)), client.get(path.format(b))

    def alike(got: Any, want: Any, a: str, b: str, what: str) -> None:
        check(
            got.status_code == want.status_code, f"{what}: {got.status_code} vs {want.status_code}"
        )
        check(
            normal(got.content).replace(a, b) == normal(want.content), f"{what}: the bodies differ"
        )

    with classes(world), mock.patch.dict(os.environ, cli_env):
        settings = ApiSettings(db_path=target_db, tokens_path=tokens)
        app = create_app(world.backend, settings=settings, tokens=TokenStore(tokens))
        pn, mo = reader("pnair"), reader("mokafor")
        for path, a, b in (
            (f"/projects/{PROJECT}/travelers/{{}}", key, gone),
            (f"/projects/{PROJECT}/assignments/{{}}", akey, agone),
        ):
            alike(*pair(pn, path, a, b), a, b, path)
            check(mo.get(path.format(a)).status_code == 200, f"the controller reads {path}")
        ok("JSON: the hidden traveler and assignment answer as missing ones; the controller reads")
        listed = pn.get(f"/projects/{PROJECT}/travelers").json()
        full = mo.get(f"/projects/{PROJECT}/travelers").json()
        check(
            key not in json.dumps(listed) and key in json.dumps(full), "the list shows the traveler"
        )
        check(listed["total"] == full["total"] - 1, f"total {listed['total']} vs {full['total']}")
        ok("the list and its total leave the hidden traveler out")
        web = TestClient(app, raise_server_exceptions=False)
        body = {"username": "pnair", "password": world.password}
        signed = web.post(
            "/web/sign-in",
            data=body,
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        check(
            signed.status_code == 303, f"the in-process web sign-in answered {signed.status_code}"
        )
        for path, a, b in (
            (f"/web/p/{PROJECT}/travelers/{{}}", key, gone),
            (f"/web/p/{PROJECT}/assignments/{{}}", akey, agone),
            ("/web/q/{}", code, nonsense),
        ):
            alike(*pair(web, path, a, b), a, b, path)
        ok("web: the traveler, assignment and QR card answer as missing ones")
        feed = pn.get("/feed", params={"scope": SCOPE, "limit": 200})
        check(feed.status_code == 200, f"the feed answered {feed.status_code}")
        check(key not in feed.text and tid not in feed.text, "the feed names the hidden traveler")
        ok("the feed has no line of the hidden traveler")
        runner = CliRunner()
        sess = sessions.sign_in(world.backend, username="pnair", password=world.password)
        session.save(session.StoredSession(
            target=session.db_target(target_db), username="pnair", actor=sess[0].actor,
            expires_at=session.expires_at_from(sessions.SESSION_TTL), token=sess[1],
        ))  # fmt: skip

        def show(k: str) -> Any:
            args = [
                "--db",
                str(target_db),
                "traveler",
                "show",
                k,
                "--project",
                PROJECT,
                "--actor",
                "user:pnair",
            ]
            return runner.invoke(cli_app, args)

        h, m = show(key), show(gone)
        check(
            h.exit_code == m.exit_code == 1 and h.stdout == m.stdout,
            f"CLI: {h.exit_code} {m.exit_code}",
        )
        check(h.stderr.replace(key, gone) == m.stderr, f"CLI: {h.stderr!r} vs {m.stderr!r}")
        ok("CLI: tl traveler show prints for the hidden key what it prints for the missing key")
    return "hidden equals missing on JSON, web, card, feed and CLI; the controller still reads it"


CLAUSES: dict[str, Callable[[World], str]] = {"credit": credit, "hidden": hidden}
