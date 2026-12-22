"""The cast, seed and walk of the ADR-0016 confidentiality walk of the API (P1-I5-T06).

Moved out of ``packages/tl-api/tests/test_confidentiality_walk.py`` so that the twin walk, the
conformance walk and other tests import it as ``tl_testkit.api.walk`` (P2-UX2-FX2).
"""

from __future__ import annotations

import importlib
import itertools
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import bindparam, text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.auth import accounts, sessions
from tl_core.auth.password import prepare_password
from tl_core.modules import ConfidentialSource
from tl_mod_awp.names import IWP, WEEKLY_PLAN
from tl_mod_correspondence.confseed import TOKENS, seed_hidden_world
from tl_mod_legacy.testing import seed_restricted_run
from tl_mod_models.referrers import derive_cursor_key

from tl_testkit.api.awp import seed_awp
from tl_testkit.api.harness import SCOPE, Harness
from tl_testkit.models.walk_seed import MODEL_TOKEN

PASSWORD = "correct horse battery"

#: What each reader may read, by the kinds above. The admin is a controller: no agent and no
#: privilege. Only the accounts named on a privileged item read it, the controller who set it among
#: them. A class nobody knows is read by nobody.
MAY_READ = {
    "bob": {"open"},
    "ctl": {
        "open",
        "restricted",
        "privileged",
        "document",
        "file",
        "commercial",
        "secret_rfi",
        "loadrun",
        "awp_hidden",
        "model",
    },
    "boss": {
        "open",
        "restricted",
        "document",
        "file",
        "commercial",
        "loadrun",
        "awp_hidden",
        "model",
    },
    "amy": {"open", "privileged", "secret_rfi"},
    "bot": {"open"},
}
#: Routes this file does not walk, and why. Anything else that is a GET route is walked.
NOT_WALKED = {
    "/stream": "an open stream: tests/test_confidentiality_walk.py::test_the_stream",
}
# P2-I3-T04a: 70 + the nine materials GET routes; T05a: + the report; S5: + mto-line, item-projects
# P2-I2-S5: + 7 (IWP list, detail, scope, readiness; constraint list, groups, detail); the seeded
# walk is in tests/test_iwp_constraint_routes.py
MIN_ROUTES = 89
FAKE_ID = "01J000000000000000000000"


@dataclass
class Seed:
    ids: dict[str, str]  # kind -> record id
    numbers: dict[str, str]  # kind -> number or key
    extra_ids: dict[str, str]  # thread, clock, file, post, link... by kind ("restricted_thread")
    tokens: dict[str, str]  # actor -> session or agent token


def _person(uow: Any, name: str, roles: list[str]) -> None:
    accounts.create_account(
        uow,
        username=name,
        display_name=name.title(),
        kind="person",
        roles=roles,
        password=prepare_password(PASSWORD),
        by="svc:test",
    )


def seed(h: Harness, tmp_path: Path) -> Seed:
    with h.backend(False) as uow:
        _person(uow, "bob", ["user"])
        _person(uow, "ctl", ["document_controller"])
        _person(uow, "boss", ["admin"])
        _person(uow, "amy", ["user"])
        bot = accounts.create_account(
            uow, username="bot", display_name="Bot", kind="agent", roles=["user"], password=None,
            by="svc:test",
        )  # fmt: skip
        _, agent_token = accounts.issue_agent_token(
            uow,
            account_id=bot.account_id,
            label="walk",
            expires_at=datetime.now(UTC) + timedelta(days=1),
            by="svc:test",
        )
    tokens = {
        name: sessions.sign_in(h.backend, username=name, password=PASSWORD)[1]
        for name in ("bob", "ctl", "boss", "amy")
    }
    tokens["bot"] = agent_token

    hidden = seed_hidden_world(h.target or h.db, h.service, tmp_path)
    run_id, run_files = seed_restricted_run(h.target or h.db, h.service)
    hidden.ids["loadrun"] = run_id
    hidden.extra_ids.update({f"loadrun_{slot}_file": fid for slot, fid in run_files.items()})
    return Seed(hidden.ids, hidden.numbers, hidden.extra_ids, tokens)


def hidden_markers(seed_data: Seed, reader: str) -> tuple[list[str], list[str]]:
    """(tokens, ids) the reader must never see in any response."""
    may = MAY_READ[reader]
    tokens = [t for kind, t in TOKENS.items() if kind not in may]
    if "model" not in may and "model" in seed_data.ids:  # P2-MOD2-T10: a hidden stored model
        tokens.append(MODEL_TOKEN)
    ids: list[str] = []
    for kind in (
        "restricted",
        "privileged",
        "bogus",
        "document",
        "commercial",
        "secret_rfi",
        "loadrun",
        "model",
    ):
        if kind in may or kind not in seed_data.ids:  # a seed without a model holds no model
            continue
        ids.append(seed_data.ids[kind])
        ids += [v for k, v in seed_data.extra_ids.items() if k.startswith(f"{kind}_")]
    if "awp_hidden" not in may:  # the restricted IWP of the seeded week, and its number
        ids += [v for k, v in seed_data.extra_ids.items() if k.startswith("awp_hidden_")]
    if "restricted" not in may:  # the link and its post hang on the restricted item
        ids.append(seed_data.extra_ids["link"])
    return tokens, ids


WEEK_SEEDED = "2026-W46"  # the weekly plan seeded below (week of 2026-11-09)


def seed_week(h: Harness, seed_data: Seed, monkeypatch: pytest.MonkeyPatch) -> None:
    """A weekly plan with a commitment on an IWP that only a controller may read (restricted, by a
    test-only source), and one on a visible IWP, so the weekly-plan route meets a hidden row."""
    world = seed_awp(h, rollup=False)
    progress = importlib.import_module("tl_testkit.awp.progress_world")
    ww = progress.WeekWorld(progress.ProgressWorld(world))
    ww.standards()
    week = ww.open("2026-11-09")
    visible, hidden = ww.issued(), ww.issued()
    ww.commit(week, visible, hours="20.0")
    ww.commit(week, hidden, hours="10.0")
    number = str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=hidden))
    table = "walk_awp_class"
    with open_uow(h.target or h.db) as uow:
        conn = uow.conn()
        conn.execute(text(f"CREATE TABLE {table} (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        found = conn.execute(
            text("SELECT id FROM cur_core_record WHERE type IN :t").bindparams(
                bindparam("t", expanding=True)
            ),
            {"t": [WEEKLY_PLAN, IWP]},
        ).all()
        for (record_id,) in found:
            cls = "restricted" if str(record_id) == str(hidden) else "internal"
            conn.execute(
                text(f"INSERT INTO {table} (id, cls) VALUES (:i, :c)"),
                {"i": str(record_id), "c": cls},
            )
    source = ConfidentialSource(
        record_types=frozenset({WEEKLY_PLAN, IWP}),
        table=table,
        id_column="id",
        class_column="cls",
    )
    real = core_modules.confidential_sources
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*real(), source])
    seed_data.extra_ids["awp_hidden_iwp"] = str(hidden)
    seed_data.extra_ids["awp_hidden_number"] = number


def candidates(seed_data: Seed) -> dict[str, list[str]]:
    all_ids = [*seed_data.ids.values(), *seed_data.extra_ids.values()]
    return {
        "project": ["P123"],
        "number": [*seed_data.numbers.values(), "P123-THR-0001", "P123-THR-0002", "1"],
        "record_id": all_ids,
        "model_id": all_ids,
        "clock_id": [v for k, v in seed_data.extra_ids.items() if k.endswith("_clock")],
        "post_id": [v for k, v in seed_data.extra_ids.items() if k.endswith("_post")],
        "file_id": [v for k, v in seed_data.extra_ids.items() if k.endswith("_file")],
        "code": ["MER", "x", "1.1.1", "1"],
        "ref": all_ids[:3],
        "job_id": all_ids[:2],
        "proposal_id": [v for k, v in seed_data.extra_ids.items() if k.endswith("_proposal")],
        "account_id": all_ids[:1],
        "name": ["x", "cwp_status"],
        "key": ["x"],
        "slug": ["scaffolds"],  # a register that exists (P2-KIT-S5), its picker below
        "command": ["RegisterScaffold"],
        "field": ["request_id"],
        "schedule": ["x"],  # a schedule code (P2-SCH2 certified routes: {schedule}/{number}, "1")
        "item_id": ["x"],  # an intake item (the forms intake routes)
        "version": ["1", "9"],  # a template version (the forms read routes)
        "kind": ["x"],
        "type_ref": ["x"],
        "activity_id": ["x", *all_ids[:2]],
        "week": ["2026-W01", WEEK_SEEDED],  # the weekly-plan route: a missing week, a seeded one
    }


def query_variants(seed_data: Seed, names: list[str]) -> list[dict[str, str]]:
    base = {"scope": SCOPE} if "scope" in names else {}
    out: list[dict[str, str]] = [base]
    if "record_id" in names:
        out += [{**base, "record_id": i} for i in seed_data.ids.values()]
    if "q" in names:
        out += [{**base, "q": t} for t in TOKENS.values()]
    if "key" in names:
        out += [{**base, "key": n} for n in seed_data.numbers.values()]
    if "exclude_id" in names:
        out += [{**base, "q": "TOKEN", "exclude_id": seed_data.ids["open"]}]
    if "include_linked" in names:
        out += [{**base, "record_id": seed_data.ids["open"], "include_linked": "true"}]
    if "subject" in names:
        out += [{**base, "subject": "x"}]
    if "from" in names:
        out += [{**base, "from": "A", "to": "B"}]
    if "left" in names:
        out += [{**base, "left": "project", "right": "company"}]
    if "fragment" in names:  # the reverse read (P2-MOD3-S4): a model fragment is required
        out += [{**base, "fragment": f} for f in reverse_read_fragments(seed_data)]
    return out


def reverse_read_fragments(seed_data: Seed) -> list[str]:
    """Fragments for ``GET /projects/{project}/locations/records``: the stored model on the walk's
    restricted document (hidden from some readers), a model that does not exist, and a string the
    grammar refuses (422). One element id in the form the grammar takes."""
    element = "2O2Fr$t4X7Zf8NOew3FLOH"
    models = [seed_data.ids["model"]] if "model" in seed_data.ids else []
    return [f"tlf:1/m/{m}@~?e={element}" for m in [*models, FAKE_ID]] + ["garbage"]


def give_cursor_key(h: Harness) -> None:
    """The reverse read answers 503 until the web is mounted and sets a cursor key (so it would
    stop short of the read); the walk sets one so every call reaches the navigation check."""
    if getattr(h.app.state, "referrers_cursor_key", None) is None:
        h.app.state.referrers_cursor_key = derive_cursor_key(b"walk" * 8)


def get_routes(h: Harness) -> list[tuple[str, list[str], list[str]]]:
    give_cursor_key(h)
    found: list[tuple[str, list[str], list[str]]] = []
    for path, ops in sorted(h.app.openapi()["paths"].items()):
        op = ops.get("get")
        if op is None:
            continue
        params = op.get("parameters", [])
        found.append(
            (
                path,
                [p["name"] for p in params if p["in"] == "path"],
                [p["name"] for p in params if p["in"] == "query"],
            )
        )
    return found


def walk_every_get_route(harness: Harness, week_seeded: Seed, reader: str) -> None:
    seeded = week_seeded  # the ledger holds a weekly plan with a hidden commitment (F3)
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens[reader]}"}
    tokens, ids = hidden_markers(seeded, reader)
    cands = candidates(seeded)
    walked = 0
    allowed_seen = 0
    for path, path_params, query_params in get_routes(harness):
        if path in NOT_WALKED:
            continue
        for name in path_params:
            assert name in cands, f"{path}: add values for the path parameter {name!r}"
        combos = itertools.islice(itertools.product(*(cands[n] for n in path_params)), 60)
        for combo in combos:
            url = path
            for name, value in zip(path_params, combo, strict=True):
                url = url.replace("{" + name + "}", value)
            for query in query_variants(seeded, query_params):
                response = client.get(url, params=query, headers=headers)
                walked += 1
                assert response.status_code < 500, (reader, url, query, response.text[:300])
                text = response.content.decode("utf-8", errors="replace")
                for marker in [*tokens, *ids]:
                    if marker not in text:
                        continue
                    # The marker may be there only because the caller sent it (an error or a
                    # count that repeats it): the answer is then the same as for a marker that
                    # names nothing.
                    asked = f"{url} {query}"
                    assert marker in asked, (reader, url, query, marker)
                    fake_marker = FAKE_ID if marker in ids else "NOSUCHTOKEN"
                    fake_url = url.replace(marker, fake_marker)
                    fake_query = {k: v.replace(marker, fake_marker) for k, v in query.items()}
                    fake = client.get(fake_url, params=fake_query, headers=headers)
                    assert fake.status_code == response.status_code, (reader, url, query, marker)
                    assert text.replace(marker, fake_marker) == fake.content.decode(
                        "utf-8", errors="replace"
                    ), (reader, url, query, marker)
                if response.status_code == 200 and any(
                    TOKENS[k] in text for k in MAY_READ[reader] if k in TOKENS
                ):
                    allowed_seen += 1
    assert walked > 300  # the walk really made the calls
    assert allowed_seen > 5  # and the reader did see what they may read, so the check can fail
