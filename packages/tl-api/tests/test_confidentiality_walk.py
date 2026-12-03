"""ADR-0016 at the HTTP edge: a walk of every GET route as five kinds of reader (P1-I5-T06).

The ledger holds one item of each class in the correspondence module (internal, restricted,
privileged, and one with a class nobody knows), a restricted document, a thread and a clock on the
hidden items, a file on one of them, a link, a feed post that tags one, and the events they made.
Every GET route of the app is then called with every combination of the names and ids of those
records, as a plain user, a document controller, an admin, a person named on the privileged item
and an agent. A response may hold the text and ids of what the reader may read and of nothing
else. An explicit list names the one route that is not walked here (the event stream, which has its
own test) and a count assertion proves the walk found the routes (L-P1-I3-11).
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import bindparam, text
from test_api_awp import seed_awp
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core import modules as core_modules
from tl_core.auth import accounts, sessions
from tl_core.auth.password import prepare_password
from tl_core.modules import ConfidentialSource
from tl_mod_awp.names import IWP, WEEKLY_PLAN
from tl_mod_correspondence.confseed import TOKENS, seed_hidden_world
from tl_mod_legacy.testing import seed_restricted_run
from tl_testkit.api.harness import SCOPE, Harness

PASSWORD = "correct horse battery"


@pytest.fixture
def harness(parity_harness: Harness) -> Harness:
    """These walks run on SQLite, and on Postgres under ``--adapters sqlite,postgres``."""
    return parity_harness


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
    },
    "boss": {"open", "restricted", "document", "file", "commercial", "loadrun", "awp_hidden"},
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
    ids: list[str] = []
    for kind in (
        "restricted",
        "privileged",
        "bogus",
        "document",
        "commercial",
        "secret_rfi",
        "loadrun",
    ):
        if kind in may:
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
    from test_awp_week_walk import progress_module

    world = seed_awp(h, rollup=False)
    progress = progress_module()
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


@pytest.fixture
def seeded(harness: Harness, tmp_path: Path) -> Seed:
    return seed(harness, tmp_path)


@pytest.fixture
def week_seeded(harness: Harness, seeded: Seed, monkeypatch: pytest.MonkeyPatch) -> Seed:
    """``seeded`` plus a weekly plan with a hidden commitment (not for tests that seed awp)."""
    seed_week(harness, seeded, monkeypatch)
    return seeded


def candidates(seed_data: Seed) -> dict[str, list[str]]:
    all_ids = [*seed_data.ids.values(), *seed_data.extra_ids.values()]
    return {
        "project": ["P123"],
        "number": [*seed_data.numbers.values(), "P123-THR-0001", "P123-THR-0002"],
        "record_id": all_ids,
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
    return out


def get_routes(h: Harness) -> list[tuple[str, list[str], list[str]]]:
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


def test_the_walk_finds_the_routes_and_the_seed_is_what_the_walk_assumes(
    harness: Harness, seeded: Seed
) -> None:
    routes = get_routes(harness)
    assert len(routes) >= MIN_ROUTES
    paths = {p for p, _, _ in routes}
    assert {"/records/{record_id}", "/feed", "/events", "/files/{file_id}/content"} <= paths
    assert "/projects/{project}/correspondence/{number}" in paths and set(NOT_WALKED) <= paths
    # P2-I3-T11: the materials GET routes are walked below as five readers, none left out
    assert {
        "/projects/{project}/materials/stock",
        "/projects/{project}/materials/movements",
        "/projects/{project}/materials/receipts",
        "/projects/{project}/materials/receipts/{number}",
        "/projects/{project}/materials/lots/{key}",
        "/projects/{project}/materials/locations",
        "/projects/{project}/materials/po-lines",
        "/projects/{project}/materials/mto-lines",
        "/projects/{project}/materials/mto-line",
        "/companies/materials/items",
        "/companies/materials/item-projects",
    } <= paths
    assert {  # P2-I2-S5: walked as five readers on a seeded ledger in test_iwp_constraint_routes.py
        "/projects/{project}/awp/iwps",
        "/projects/{project}/awp/iwps/{number}",
        "/projects/{project}/awp/iwps/{number}/scope",
        "/projects/{project}/awp/iwps/{number}/readiness",
        "/projects/{project}/constraints",
        "/projects/{project}/constraints/groups",
        "/projects/{project}/constraints/{key}",
    } <= paths
    assert {  # P2-PUNCH-T03: the punch routes; a seeded walk is in tests/test_api_punch.py
        "/projects/{project}/punch",
        "/projects/{project}/punch/{key}",
        "/projects/{project}/punch-counts",
    } <= paths
    assert {  # P2-I4B-T09b1: the scaffold reads; a seeded walk is in tests/test_api_scaffold.py
        "/projects/{project}/scaffolds",
        "/projects/{project}/scaffolds/{key}",
        "/projects/{project}/scaffold-due",
        "/projects/{project}/scaffold-export",
    } <= paths
    assert (
        {  # P2-I4A-T04c1: the requisition and work order reads, walked in test_api_requisitions.py
            "/projects/{project}/requisitions",
            "/projects/{project}/requisitions/{key}",
            "/projects/{project}/work-orders",
            "/projects/{project}/work-orders/{key}",
        }
        <= paths
    )
    assert "/records/{record_id}/actions" in paths  # P1-UX2-S1: walked below as five readers
    assert "/records/{record_id}/addable-properties" in paths  # P1-UX3 r4: walked below too
    forms_query = next(q for p, _, q in routes if p == "/schema/forms")
    assert "record_id" in forms_query  # P1-UX-S2: the parameter is walked by the test below
    # the seed: a controller sees all but the unknown class; a user sees the internal item only
    ctl = harness.client_for(None)
    ok = ctl.get(
        f"/projects/P123/correspondence/{seeded.numbers['restricted']}",
        headers={"Authorization": f"Bearer {seeded.tokens['ctl']}"},
    )
    assert ok.status_code == 200 and TOKENS["restricted"] in ok.text
    no = ctl.get(
        f"/projects/P123/correspondence/{seeded.numbers['restricted']}",
        headers={"Authorization": f"Bearer {seeded.tokens['bob']}"},
    )
    assert no.status_code == 404 and TOKENS["restricted"] not in no.text
    gone = ctl.get(
        f"/projects/P123/correspondence/{seeded.numbers['bogus']}",
        headers={"Authorization": f"Bearer {seeded.tokens['boss']}"},
    )
    assert gone.status_code == 404  # a class nobody knows is read by nobody, an admin included


def test_the_rfi_and_commercial_routes_show_each_reader_only_what_they_may_read(
    harness: Harness, seeded: Seed
) -> None:
    """P1-I6: the walk below proves nothing leaks; this proves the readable part is there."""
    client = harness.client_for(None)

    def get(reader: str, path: str) -> Any:
        return client.get(path, headers={"Authorization": f"Bearer {seeded.tokens[reader]}"})

    rfi, comm, secret = (seeded.numbers[k] for k in ("open_rfi", "commercial", "secret_rfi"))
    for reader in MAY_READ:  # the RFI is internal: everybody reads it, and its log line
        assert get(reader, f"/projects/P123/rfis/{rfi}").status_code == 200, reader
        assert rfi in get(reader, "/projects/P123/rfis").text, reader
    for reader, may in MAY_READ.items():
        for number, kind, route in (
            (comm, "commercial", "commercial"),
            (secret, "secret_rfi", "rfis"),
        ):
            found = get(reader, f"/projects/P123/{route}/{number}")
            unknown = get(reader, f"/projects/P123/{route}/{number[:-4]}0099")
            if kind in may:
                assert found.status_code == 200, (reader, number)
                continue
            assert found.status_code == unknown.status_code == 404, (reader, number)
            assert found.json()["message"].replace(number, "X") == unknown.json()[
                "message"
            ].replace(number[:-4] + "0099", "X"), reader
            assert number not in get(reader, f"/projects/P123/{route}").text, (reader, number)
    # the evidence trail of the RFI leads to the early warning for those who may read it only
    for reader, may in MAY_READ.items():
        trail = get(reader, f"/projects/P123/correspondence/{rfi}/evidence")
        assert trail.status_code == 200, reader
        assert (comm in trail.text) == ("commercial" in may), reader
        assert (secret in trail.text) is False, reader


@pytest.mark.parametrize("reader", sorted(MAY_READ))
def test_the_actions_route_tells_each_reader_only_about_the_records_they_may_read(
    harness: Harness, seeded: Seed, reader: str
) -> None:
    """P1-UX2-S1: ``GET /records/{id}/actions`` for every record of the seed, as each reader.

    A record the reader may not read answers exactly as an id that names nothing (status, body and
    headers, the id aside), and no answer holds the text or the id of anything hidden from them.
    A readable record answers 200 with its own id; an agent is offered no action at all.
    """
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens[reader]}"}
    tokens, hidden_ids = hidden_markers(seeded, reader)
    nothing = client.get(f"/records/{FAKE_ID}/actions", headers=headers)
    assert nothing.status_code == 404
    readable = 0
    for kind, record_id in sorted(seeded.ids.items()):
        found = client.get(f"/records/{record_id}/actions", headers=headers)
        if record_id in hidden_ids:
            assert found.status_code == 404, (reader, kind)
            assert found.text.replace(record_id, FAKE_ID) == nothing.text, (reader, kind)
            assert sorted(found.headers) == sorted(nothing.headers), (reader, kind)
            continue
        readable += 1
        assert found.status_code == 200, (reader, kind, found.text)
        assert found.json()["record_id"] == record_id
        if reader == "bot":
            assert found.json()["actions"] == [], (reader, kind)
        for marker in [*tokens, *hidden_ids]:
            assert marker not in found.text, (reader, kind, marker)
    assert readable >= 2  # the reader does read some, so the check can fail


@pytest.mark.parametrize("reader", sorted(MAY_READ))
def test_the_addable_properties_route_tells_each_reader_only_about_what_they_may_read(
    harness: Harness, seeded: Seed, reader: str
) -> None:
    """P1-UX3 round 4: ``GET /records/{id}/addable-properties`` for every record of the seed, as
    each reader: a hidden record answers exactly as an id that names nothing, a readable one
    answers 200 with its own id and nothing hidden, and an agent can adopt and write nothing."""
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens[reader]}"}
    tokens, hidden_ids = hidden_markers(seeded, reader)
    nothing = client.get(f"/records/{FAKE_ID}/addable-properties", headers=headers)
    assert nothing.status_code == 404
    readable = 0
    for kind, record_id in sorted(seeded.ids.items()):
        found = client.get(f"/records/{record_id}/addable-properties", headers=headers)
        if record_id in hidden_ids:
            assert found.status_code == 404, (reader, kind)
            assert found.text.replace(record_id, FAKE_ID) == nothing.text, (reader, kind)
            assert sorted(found.headers) == sorted(nothing.headers), (reader, kind)
            continue
        readable += 1
        assert found.status_code == 200, (reader, kind, found.text)
        assert found.json()["record_id"] == record_id
        if reader == "bot":
            assert found.json()["can_write"] is False, (reader, kind)
            assert not any(s["can_adopt"] for s in found.json()["adoptable"]), (reader, kind)
        for marker in [*tokens, *hidden_ids]:
            assert marker not in found.text, (reader, kind, marker)
    assert readable >= 2


def feed_cards(client: Any, token: str) -> list[dict[str, Any]]:
    """Every card of the project's feed that the token's reader is given, page by page."""
    cards: list[dict[str, Any]] = []
    before_seq: int | None = None
    for _ in range(20):
        query: dict[str, Any] = {"scope": SCOPE, "item_type": "card", "limit": 200}
        if before_seq is not None:
            query["before_seq"] = before_seq
        page = client.get(
            "/feed", params=query, headers={"Authorization": f"Bearer {token}"}
        ).json()
        cards += page["items"]
        before_seq = page.get("next_before")
        if before_seq is None:
            break
    return cards


@pytest.mark.parametrize("reader", sorted(MAY_READ))
def test_the_feed_cards_do_not_tell_a_reader_what_happened_to_what_they_may_not_read(
    harness: Harness, seeded: Seed, reader: str
) -> None:
    """A card's summary names the kind of record and the act, not a token: "ctl defined a
    commercial" or "ctl clearancegranted 2 correspondence" says that a hidden item exists, and so
    does "svc:scanner processed a file" for the file of a restricted item."""
    client = harness.client_for(None)
    cards = feed_cards(client, seeded.tokens[reader])
    assert cards, reader  # the open items make cards for everybody
    said = " ".join(str(card["summary"]) for card in cards).lower()
    assert ("commercial" in said) == ("commercial" in MAY_READ[reader]), (reader, said)
    assert ("clearancegranted" in said) == ("secret_rfi" in MAY_READ[reader]), (reader, said)

    def scans(found: list[dict[str, Any]]) -> int:
        return sum(1 for card in found if "processed" in str(card["summary"]).lower())

    plain = scans(feed_cards(client, seeded.tokens["bob"]))
    mine = scans(cards)
    assert plain > 0
    # the readers of the restricted file are given its scan card, nobody else
    assert (mine > plain) if "file" in MAY_READ[reader] else (mine == plain), (reader, mine, plain)


@pytest.mark.parametrize("reader", sorted(MAY_READ))
def test_no_get_route_shows_a_reader_what_they_may_not_read(
    harness: Harness, week_seeded: Seed, reader: str
) -> None:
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


@pytest.mark.parametrize("reader", sorted(MAY_READ))
def test_form_metadata_with_a_record_id_answers_a_hidden_record_as_no_record(
    harness: Harness, seeded: Seed, reader: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P1-UX-S2: ``record_id`` on ``/schema/forms`` binds sets for a record the reader may read,
    and for a record they may not read it is as if it had not been sent (ADR-0016)."""
    from tl_core.services import psets

    handed: list[str | None] = []
    real = psets.form_metadata

    def spy(uow: Any, scope: str, record_type: str, record_id: str | None = None) -> Any:
        handed.append(record_id)
        return real(uow, scope, record_type, record_id)

    monkeypatch.setattr(psets, "form_metadata", spy)
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens[reader]}"}
    base = {"scope": SCOPE, "record_type": "engineering.Tag"}
    bare = client.get("/schema/forms", params=base, headers=headers)
    assert bare.status_code == 200
    hidden = {"restricted", "privileged", "bogus", "document", "commercial", "secret_rfi"}
    for kind in sorted(hidden - MAY_READ[reader]):
        handed.clear()
        asked = client.get(
            "/schema/forms", params={**base, "record_id": seeded.ids[kind]}, headers=headers
        )
        assert asked.content == bare.content, (reader, kind)
        assert handed == [None], (reader, kind)
    for kind in sorted(hidden & MAY_READ[reader]):
        handed.clear()
        client.get("/schema/forms", params={**base, "record_id": seeded.ids[kind]}, headers=headers)
        assert handed == [seeded.ids[kind]], (reader, kind)


def test_a_post_that_names_a_hidden_item_does_not_resolve_the_tag(
    harness: Harness, seeded: Seed
) -> None:
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens['bob']}"}
    for kind in ("restricted", "privileged", "bogus"):
        made = client.post(
            "/commands/PostToFeed",
            json={"scope": SCOPE, "body": f"see #{seeded.numbers[kind]}"},
            headers=headers,
        )
        assert made.status_code == 200, made.text
        assert [e["event_type"] for e in made.json()["events"]] == ["Feed.Posted"]
        assert seeded.ids[kind] not in made.text


def test_commands_that_name_a_hidden_record_answer_not_found(
    harness: Harness, seeded: Seed
) -> None:
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens['bob']}"}
    for kind in ("restricted", "privileged", "bogus"):
        body: dict[str, Any] = {
            "scope": SCOPE,
            "from_id": seeded.ids["open"],
            "to_id": seeded.ids[kind],
            "relation": "references",
        }
        hidden = client.post("/commands/AddLink", json=body, headers=headers)
        unknown = client.post("/commands/AddLink", json={**body, "to_id": FAKE_ID}, headers=headers)
        assert hidden.status_code == unknown.status_code == 404
        assert hidden.json()["error"] == unknown.json()["error"]
        # the answer repeats the id the caller sent, and says nothing else
        assert hidden.text.replace(seeded.ids[kind], FAKE_ID) == unknown.text
    # the module's own commands: the same answer for a hidden item (or its clock) and for none
    for kind in ("restricted", "privileged"):
        for command, field, hidden_id in (
            ("CloseCorrespondence", "stream_id", seeded.ids[kind]),
            ("VoidDraft", "stream_id", seeded.ids[kind]),
            ("PauseClock", "clock_id", seeded.extra_ids[f"{kind}_clock"]),
        ):
            results = [
                client.post(
                    f"/commands/{command}",
                    json={"scope": SCOPE, field: sid, "reason": "x"},
                    headers=headers,
                )
                for sid in (hidden_id, FAKE_ID)
            ]
            assert [r.status_code for r in results] == [404, 404], (command, results[0].text)
            assert results[0].text.replace(hidden_id, FAKE_ID) == results[1].text


def test_the_stream(harness: Harness, seeded: Seed) -> None:
    """The open stream of events holds nothing of what the reader may not read."""
    import time

    import httpx2

    with harness.live("user:alice") as server:
        for reader in ("bob", "boss", "bot"):
            tokens, ids = hidden_markers(seeded, reader)
            text = ""
            deadline = time.monotonic() + 3
            with httpx2.Client(base_url=server.base_url, timeout=httpx2.Timeout(8)) as client:
                with client.stream(
                    "GET",
                    "/stream",
                    headers={"Authorization": f"Bearer {seeded.tokens[reader]}"},
                    params={"after": 0, "scope": SCOPE},
                ) as response:
                    assert response.status_code == 200
                    for line in response.iter_lines():
                        text += line + "\n"
                        if time.monotonic() > deadline:
                            break
            assert "event:" in text or text  # something arrived
            for token in tokens:
                assert token not in text, (reader, token)
            for hidden_id in ids:
                assert hidden_id not in text, (reader, hidden_id)


def test_the_numbers_were_allocated_by_the_numbering_counter_not_typed(
    harness: Harness, seeded: Seed
) -> None:
    assert sorted(seeded.numbers[k] for k in ("open", "restricted", "privileged", "bogus")) == [
        "P123-COR-0001",
        "P123-COR-0002",
        "P123-COR-0003",
        "P123-COR-0004",
    ]


def _answer(client: Any, command: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
    return client.post(f"/commands/{command}", json={"scope": SCOPE, **body}, headers=headers)


def test_every_command_on_a_hidden_link_post_or_record_answers_as_for_nothing(
    harness: Harness, seeded: Seed
) -> None:
    """The commands that take an id (the link lifecycle, the feed, the generic record commands)
    answer a plain user the same for a hidden id as for one that names nothing: same status, same
    error, same text but for the id they sent (review of P1-I5)."""
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens['bob']}"}
    cases: list[tuple[str, str, dict[str, Any], str]] = []
    link = seeded.extra_ids["link"]
    for name, extra in (
        ("AcceptLink", {}),
        ("DeclineLink", {"reason": "x"}),
        ("RepinLink", {"pin": "A"}),
        ("VerifyLink", {}),
        ("FlagLink", {"status": "stale", "reason": "x"}),
        ("RetractLink", {"reason": "x"}),
    ):
        cases.append((name, "link_id", extra, link))
    for kind in ("restricted", "privileged"):
        post = seeded.extra_ids[f"{kind}_post"]
        for name, extra in (
            ("ReactToPost", {"reaction": "ack"}),
            ("EditPost", {"body": "rewritten"}),
            ("RetractPost", {"reason": "x"}),
        ):
            cases.append((name, "post_id", extra, post))
    for kind in ("restricted", "privileged", "bogus"):
        record = seeded.ids[kind]
        for name, extra in (
            ("UpdateRecord", {"expected_version": 1, "changes": {"title": "x"}}),
            ("VoidRecord", {"expected_version": 1, "reason": "x"}),
            ("TransitionWorkflow", {"expected_version": 1, "transition": "x"}),
        ):
            cases.append((name, "stream_id", extra, record))
    assert len(cases) >= 20
    for name, field, extra, hidden_id in cases:
        results = [
            _answer(client, name, {field: target, **extra}, headers)
            for target in (hidden_id, FAKE_ID)
        ]
        assert results[0].status_code == results[1].status_code, (name, results[0].text[:200])
        assert results[0].status_code == 404, (name, results[0].status_code, results[0].text[:200])
        assert results[0].text.replace(hidden_id, FAKE_ID) == results[1].text, name


def test_repin_a_link_from_a_hidden_post_and_a_taken_post_id_say_nothing_about_the_record(
    harness: Harness, seeded: Seed
) -> None:
    """RepinDocumentLink, AddLink from a hidden post and a post id that is taken (review)."""
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens['bob']}"}
    link, post = seeded.extra_ids["link"], seeded.extra_ids["restricted_post"]
    repin = [
        _answer(client, "RepinDocumentLink", {"link_id": target, "pin": "A"}, headers)
        for target in (link, FAKE_ID)
    ]
    assert [r.status_code for r in repin] == [404, 404], repin[0].text
    assert repin[0].text.replace(link, FAKE_ID) == repin[1].text
    adds = [
        _answer(
            client,
            "AddLink",
            {"from_id": target, "to_id": seeded.ids["open"], "relation": "references"},
            headers,
        )
        for target in (post, FAKE_ID)
    ]
    assert [r.status_code for r in adds] == [404, 404], adds[0].text
    assert adds[0].text.replace(post, FAKE_ID) == adds[1].text
    taken = _answer(
        client, "PostToFeed", {"post_id": seeded.ids["restricted"], "body": "hi"}, headers
    )
    assert (
        taken.status_code == 409 and "found" not in taken.text
    )  # says taken, not what or at what version


# --- awp (P2-I1-T11): every awp route as five readers -----------------------------------------
#
# No awp record has a class (D22), so the test gives some one with a test-only confidential source
# (a table of ids and classes); it covers the WBS nodes, the areas and the packages of the seed.

AWP_RESTRICTED_CWP = "P123-CWP-PIP-0002"  # on node 1.1.2
AWP_PRIVATE_CWP = "P123-CWP-PIP-0004"  # on node 1.2.3
AWP_RESTRICTED_NODE = "1.1.2"
AWP_RESTRICTED_AREA = "A2"
AWP_READS_RESTRICTED = {"ctl", "boss"}  # a document controller and an admin
AWP_READS_PRIVATE = {"amy"}  # the one account named on the privileged package


@dataclass
class AwpSeed:
    ids: dict[str, str]
    reports_run: bool


@pytest.fixture
def awp_seeded(harness: Harness, seeded: Seed, monkeypatch: pytest.MonkeyPatch) -> AwpSeed:
    from sqlalchemy import bindparam, text
    from test_api_awp import seed_awp
    from tl_adapters.db import open_uow
    from tl_core import confidentiality as cf
    from tl_core.modules import ConfidentialSource, confidential_sources

    world = seed_awp(harness, rollup=True)
    cwps = {
        r["key"]: r["id"]
        for r in world.rows("SELECT id, key FROM cur_core_record WHERE type = 'awp.CWP'")
    }
    ids = {
        "restricted_cwp": cwps[AWP_RESTRICTED_CWP],
        "private_cwp": cwps[AWP_PRIVATE_CWP],
        "node": world.id_of(AWP_RESTRICTED_NODE),
        "area": world.id_of(AWP_RESTRICTED_AREA, "awp.CWA"),
    }
    wanted = {
        ids["restricted_cwp"]: "restricted",
        ids["private_cwp"]: "privileged",
        ids["node"]: "restricted",
        ids["area"]: "restricted",
    }
    types = ["awp.WBSNode", "awp.CWA", "awp.CWP", "awp.EWPRef", "awp.PWPRef"]
    with open_uow(world.db) as uow:
        conn = uow.conn()
        conn.execute(text("CREATE TABLE t11_class (id TEXT PRIMARY KEY, cls TEXT NOT NULL)"))
        conn.execute(
            text("CREATE TABLE t11_clear (record_id TEXT NOT NULL, account TEXT NOT NULL)")
        )
        found = conn.execute(
            text("SELECT id FROM cur_core_record WHERE type IN :t").bindparams(
                bindparam("t", expanding=True)
            ),
            {"t": types},
        )
        for (record_id,) in found.all():
            conn.execute(
                text("INSERT INTO t11_class (id, cls) VALUES (:i, :c)"),
                {"i": record_id, "c": wanted.get(record_id, "internal")},
            )
        conn.execute(
            text("INSERT INTO t11_clear (record_id, account) VALUES (:r, :a)"),
            {"r": ids["private_cwp"], "a": "user:amy"},
        )
    source = ConfidentialSource(
        record_types=frozenset(types),
        table="t11_class",
        id_column="id",
        class_column="cls",
        clearance_table="t11_clear",
    )
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*confidential_sources(), source])
    return AwpSeed(ids, True)


AWP_GET_PATHS = [
    "/projects/P123/awp/cwps",
    "/projects/P123/awp/cwps/P123-CWP-PIP-0001",
    f"/projects/P123/awp/cwps/{AWP_RESTRICTED_CWP}",
    f"/projects/P123/awp/cwps/{AWP_PRIVATE_CWP}",
    "/projects/P123/awp/cwas",
    "/projects/P123/awp/wbs",
    "/projects/P123/awp/wbs/1",
    f"/projects/P123/awp/wbs/{AWP_RESTRICTED_NODE}",
    "/projects/P123/awp/path",
    "/projects/P123/awp/path/versions",
    "/projects/P123/awp/packages",
    "/projects/P123/awp/reports/cwp_status",
    "/projects/P123/awp/reports/wbs_vs_cost_code",
    "/projects/P123/awp/reports/cwa_sequence",
]


def awp_may_read(reader: str, kind: str) -> bool:
    if kind == "private_cwp":
        return reader in AWP_READS_PRIVATE
    return reader in AWP_READS_RESTRICTED


@pytest.mark.parametrize("reader", sorted(MAY_READ))
def test_every_awp_get_route_shows_a_reader_only_what_they_may_read(
    harness: Harness, seeded: Seed, awp_seeded: AwpSeed, reader: str
) -> None:
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens[reader]}"}
    answers = {p: client.get(p, headers=headers) for p in AWP_GET_PATHS}
    assert all(a.status_code < 500 for a in answers.values()), reader
    for path, response in answers.items():
        # an agent's word may close a route (403); nobody gets anything else but an answer or a 404
        allowed = (200, 403, 404) if reader == "bot" else (200, 404)
        assert response.status_code in allowed, (reader, path, response.status_code)
    blob = " ".join(a.text for a in answers.values() if a.status_code == 200)
    if reader != "bot":
        assert "P123-CWP-PIP-0001" in blob  # the reader does read some
    hidden = {
        "restricted_cwp": (AWP_RESTRICTED_CWP, awp_seeded.ids["restricted_cwp"]),
        "private_cwp": (AWP_PRIVATE_CWP, awp_seeded.ids["private_cwp"]),
        "node": (f'"code":"{AWP_RESTRICTED_NODE}"', awp_seeded.ids["node"]),
        "area": (f'"code":"{AWP_RESTRICTED_AREA}"', awp_seeded.ids["area"]),
    }
    for kind, markers in hidden.items():
        if awp_may_read(reader, kind):
            continue
        for marker in markers:
            assert marker not in blob, (reader, kind, marker)
    detail_restricted = answers[f"/projects/P123/awp/cwps/{AWP_RESTRICTED_CWP}"]
    detail_private = answers[f"/projects/P123/awp/cwps/{AWP_PRIVATE_CWP}"]
    assert (detail_restricted.status_code == 200) == awp_may_read(reader, "restricted_cwp")
    assert (detail_private.status_code == 200) == awp_may_read(reader, "private_cwp")
    assert (answers[f"/projects/P123/awp/wbs/{AWP_RESTRICTED_NODE}"].status_code == 200) == (
        awp_may_read(reader, "node")
    )


@pytest.mark.parametrize("reader", ["bob", "amy"])
def test_a_hidden_cwp_or_node_answers_exactly_as_one_that_never_existed(
    harness: Harness, seeded: Seed, awp_seeded: AwpSeed, reader: str
) -> None:
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens[reader]}"}
    pairs = [
        (
            f"/projects/P123/awp/cwps/{AWP_RESTRICTED_CWP}",
            "/projects/P123/awp/cwps/P123-CWP-PIP-8888",
        ),
        (f"/projects/P123/awp/wbs/{AWP_RESTRICTED_NODE}", "/projects/P123/awp/wbs/8.8.8"),
    ]
    if reader == "bob":
        pairs.append(
            (
                f"/projects/P123/awp/cwps/{AWP_PRIVATE_CWP}",
                "/projects/P123/awp/cwps/P123-CWP-PIP-8888",
            )
        )
    for hidden_path, absent_path in pairs:
        hidden = client.get(hidden_path, headers=headers)
        absent = client.get(absent_path, headers=headers)
        assert hidden.status_code == absent.status_code == 404, hidden_path
        assert hidden.json()["error"] == absent.json()["error"]
        key_a, key_b = hidden_path.rsplit("/", 1)[1], absent_path.rsplit("/", 1)[1]
        assert hidden.text.replace(key_a, "X") == absent.text.replace(key_b, "X"), hidden_path
        assert sorted(hidden.headers) == sorted(absent.headers)


def test_the_awp_commands_that_take_an_id_answer_a_hidden_record_as_nothing(
    harness: Harness, seeded: Seed, awp_seeded: AwpSeed
) -> None:
    """The ids the awp commands take: a hidden correspondence item or classed awp record answers
    as an id that names nothing (status, error and text but for the id)."""
    client = harness.client_for(None)
    headers = {"Authorization": f"Bearer {seeded.tokens['bob']}"}
    cases = [
        ("RetireWbsNode", {"node": None, "reason": "x"}),
        ("ReviseWbsNode", {"node": None, "title": "x"}),
        ("MapWbsToCostCodes", {"node": None, "allocations": []}),
        ("RetireCwa", {"cwa": None, "reason": "x"}),
        ("StartCwpDevelopment", {"cwp": None}),
        ("VoidCwp", {"id": None, "reason": "x"}),
        ("UpdateExternalPackage", {"id": None, "status_text": "x"}),
    ]
    hidden_ids = [
        seeded.ids["restricted"],
        awp_seeded.ids["restricted_cwp"],
        awp_seeded.ids["node"],
    ]
    for name, body in cases:
        field = next(k for k, v in body.items() if v is None)
        for hidden_id in hidden_ids:
            answers = [
                _answer(client, name, {**body, field: target}, headers)
                for target in (hidden_id, FAKE_ID)
            ]
            assert answers[0].status_code == answers[1].status_code, (name, answers[0].text[:200])
            assert answers[0].text.replace(hidden_id, FAKE_ID) == answers[1].text, (name, hidden_id)
