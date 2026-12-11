"""The certified schedule table reads over HTTP (P2-SCH2-T04): paging, CSV, entry and twin checks.

The ledger is built by ``ScheduleWorld`` (two published weeks of the demo network). Readers: a
person holding ``schedule.view`` through the ``user`` role, a document controller and an agent
token (``triage`` holds the same derived word; owner decision Q9 opened the reads to agents). The
twin check is another project's reader, who holds the word on a project where the certification
does not exist. A person with no ``schedule.view`` cannot be built from the shipped
role table (see the report), so ``nina`` is a ``user`` whose derived roles are emptied by a
test-only patch of ``module_roles._derived``; the word refusal (``require_word`` in
``_view_reader``) is then asserted on both routes, with a spy proving that no read ran.
"""

from __future__ import annotations

import csv
import io
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_api.tokens import add_token
from tl_core.auth import accounts, module_roles, sessions
from tl_core.auth.password import prepare_password
from tl_mod_schedule import certified, certified_csv
from tl_mod_schedule.certified import ActivityRowOut
from tl_mod_schedule.certified_csv import (
    ACTIVITY_COLUMNS,
    ACTIVITY_TEXT_COLUMNS,
    RELATIONSHIP_COLUMNS,
    RELATIONSHIP_TEXT_COLUMNS,
)
from tl_mod_schedule.names import ACTIVITY_TABLE, RELATIONSHIP_TABLE
from tl_mod_schedule.testing import ScheduleWorld
from tl_testkit.api.harness import Harness
from tl_xer.synth import Scenario, make_xer, week_pair

PASSWORD = "correct horse battery"
P = "/projects/P123"
OTHER = "/projects/OTHER"
NOT_FOUND = "no such certified schedule"


class Cast:
    """People and an agent, each with a client. ``bob`` holds ``schedule.view`` through the
    ``user`` role; ``dora`` is a document controller (the same derived word)."""

    def __init__(self, harness: Harness) -> None:
        with harness.backend() as uow:
            for name, roles in (
                ("boss", ["admin"]),
                ("dora", ["user", "document_controller"]),
                ("bob", ["user"]),
            ):
                accounts.create_account(
                    uow, username=name, display_name=name, kind="person", roles=roles,
                    password=prepare_password(PASSWORD), by="svc:test",
                )  # fmt: skip
        self.clients: dict[str, TestClient] = {}
        for name in ("boss", "dora", "bob"):
            _, token = sessions.sign_in(harness.backend, username=name, password=PASSWORD)
            client = harness.client_for(None)
            client.headers.update({"Authorization": f"Bearer {token}"})
            self.clients[name] = client
        self.agent = TestClient(harness.app, raise_server_exceptions=False)
        self.agent.headers.update(
            {"Authorization": f"Bearer {add_token(harness.settings.tokens_path, 'agent:triage')}"}
        )


@pytest.fixture
def cast(harness: Harness) -> Cast:
    return Cast(harness)


@pytest.fixture
def nina(harness: Harness, cast: Cast, monkeypatch: pytest.MonkeyPatch) -> None:
    """Test-only: a person (role ``user``) who holds no word of the schedule module.

    The shipped role table derives ``schedule.view`` for every account role, so the derived roles
    of this one holder are emptied (the role-to-roles step of ``effective_roles``); everyone else
    is untouched. ``cast.clients["nina"]`` is her client. ``cast.clients["blind"]`` is an agent
    token (P2-AGENTREAD, Q9) whose derived words are emptied the same way.
    """
    with harness.backend() as uow:
        accounts.create_account(
            uow, username="nina", display_name="nina", kind="person", roles=["user"],
            password=prepare_password(PASSWORD), by="svc:test",
        )  # fmt: skip
    _, token = sessions.sign_in(harness.backend, username="nina", password=PASSWORD)
    client = harness.client_for(None)
    client.headers.update({"Authorization": f"Bearer {token}"})
    cast.clients["nina"] = client
    blind = TestClient(harness.app, raise_server_exceptions=False)  # an agent, same patch
    blind.headers.update(
        {"Authorization": f"Bearer {add_token(harness.settings.tokens_path, 'agent:blind')}"}
    )
    cast.clients["blind"] = blind
    real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

    def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
        if holder.actor in ("user:nina", "agent:blind"):
            return frozenset()
        return real(table, holder, module)

    monkeypatch.setattr(module_roles, "_derived", derived)


@pytest.fixture
def world(harness: Harness) -> ScheduleWorld:
    made = ScheduleWorld(harness.db, harness.root / "objects")
    made.define()
    return made


def pair(world: ScheduleWorld) -> tuple[str, str]:
    one, two = world.two_weeks()
    world.publish(one)
    world.publish(two)
    return one, two


def leaf_path(leaf: str, schedule: str = "MAIN", number: int = 1, project: str = P) -> str:
    return f"{project}/certified-schedules/{schedule}/{number}/{leaf}"


def get(cast: Cast, who: str, leaf: str, **params: Any) -> Any:
    client = cast.agent if who == "agent" else cast.clients[who]
    return client.get(leaf_path(leaf), params=params)


def get_at(cast: Cast, who: str, path: str, **params: Any) -> Any:
    client = cast.agent if who == "agent" else cast.clients[who]
    return client.get(path, params=params)


# --- paging --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("leaf", "count_key"),
    [("activities", "activity_count"), ("relationships", "relationship_count")],
)
def test_paging_by_next_offset_visits_every_row_once(
    cast: Cast, world: ScheduleWorld, leaf: str, count_key: str
) -> None:
    _, two = pair(world)
    world.certify(two)
    full = get(cast, "bob", leaf, limit=5000).json()
    total = full["total"]
    assert total > 3
    assert full["header"][count_key] == total
    seen: list[dict[str, Any]] = []
    offset: int | None = 0
    while offset is not None:
        page = get(cast, "bob", leaf, limit=3, offset=offset).json()
        assert page["limit"] == 3 and page["offset"] == offset and page["total"] == total
        assert len(page["rows"]) <= 3
        seen.extend(page["rows"])
        offset = page["next_offset"]
    assert len(seen) == total
    assert seen == full["rows"]
    if leaf == "activities":
        assert len({row["activity_id"] for row in seen}) == total


# --- CSV -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("leaf", "columns", "text_columns"),
    [
        ("activities", ACTIVITY_COLUMNS, ACTIVITY_TEXT_COLUMNS),
        ("relationships", RELATIONSHIP_COLUMNS, RELATIONSHIP_TEXT_COLUMNS),
    ],
)
def test_csv_pages_equal_the_json_pages_and_carry_the_paging_headers(
    cast: Cast,
    world: ScheduleWorld,
    leaf: str,
    columns: tuple[str, ...],
    text_columns: frozenset[str],
) -> None:
    _, two = pair(world)
    world.certify(two)
    total = get(cast, "bob", leaf, limit=3).json()["total"]
    assert total > 6
    last = ((total - 1) // 3) * 3
    for offset, next_offset in ((0, "3"), (3, "6"), (last, "")):
        js = get(cast, "bob", leaf, limit=3, offset=offset).json()
        answer = get(cast, "bob", leaf, format="csv", limit=3, offset=offset)
        assert answer.status_code == 200
        assert answer.headers["content-type"] == "text/csv; charset=utf-8"
        assert answer.headers["cache-control"] == "private"
        assert answer.headers["content-disposition"] == (
            f'attachment; filename="MAIN-C1-{leaf}-{offset}.csv"'
        )
        assert answer.headers["x-total-count"] == str(total)
        assert answer.headers["x-offset"] == str(offset)
        assert answer.headers["x-row-count"] == str(len(js["rows"]))
        assert answer.headers["x-next-offset"] == next_offset
        assert answer.text == certified_csv.csv_text(columns, js["rows"], text_columns)
        lines = list(csv.reader(io.StringIO(answer.text)))
        assert lines[0] == list(columns)
        assert len(lines) == 1 + len(js["rows"])
        assert [line[0] for line in lines[1:]] == [row[columns[0]] for row in js["rows"]]


def test_a_page_past_the_end_is_the_header_only_with_the_true_total(
    cast: Cast, world: ScheduleWorld
) -> None:
    _, two = pair(world)
    world.certify(two)
    total = get(cast, "bob", "activities", limit=3).json()["total"]
    answer = get(cast, "bob", "activities", format="csv", limit=3, offset=total + 5)
    assert answer.status_code == 200
    assert answer.text == ",".join(ACTIVITY_COLUMNS) + "\r\n"
    assert answer.headers["x-row-count"] == "0"
    assert answer.headers["x-next-offset"] == ""
    assert answer.headers["x-total-count"] == str(total)
    past = get(cast, "bob", "activities", limit=3, offset=total + 5).json()
    assert past["rows"] == [] and past["total"] == total and past["next_offset"] is None


# --- names: the formula guard and the quoting ---------------------------------------------------

TRICKY = '=HYPERLINK("http://x"), "quoted"'
COMMA = 'Pipe, "gauge", end'


def named(first: Scenario, names: dict[str, str]) -> Scenario:
    return replace(
        first,
        specs=tuple(replace(s, name=names[s.code]) if s.code in names else s for s in first.specs),
    )


def test_a_newline_in_a_name_is_quoted_and_round_trips_through_the_writer() -> None:
    # A newline cannot come from an XER file (the snapshot is Invalid), so the writer the routes
    # call is checked here on a row of the same model.
    row = ActivityRowOut(
        activity_id="A1", name="line one,\n\"two\"", wbs_id="1", wbs_path="x", calendar_id="c",
        calendar_name=None, status="Not Started", target_start=None, target_finish=None,
        early_start=None, early_finish=None, actual_start=None, actual_finish=None,
        percent_complete=0.0, remaining_duration_days=None, total_float_days=None, critical=False,
    )  # fmt: skip
    body = certified_csv.csv_text(ACTIVITY_COLUMNS, [row.model_dump()], ACTIVITY_TEXT_COLUMNS)
    lines = list(csv.reader(io.StringIO(body)))
    assert lines[1][list(ACTIVITY_COLUMNS).index("name")] == row.name


def test_a_formula_name_is_guarded_in_csv_and_untouched_in_json(
    cast: Cast, world: ScheduleWorld
) -> None:
    first, _ = week_pair()
    snap = world.upload(make_xer(named(first, {"A1010": TRICKY, "A1020": COMMA})), name="n.xer")
    world.publish(snap)
    world.certify(snap)
    rows = get(cast, "bob", "activities", limit=5000).json()["rows"]
    by_id = {row["activity_id"]: row for row in rows}
    assert by_id["A1010"]["name"] == TRICKY
    assert by_id["A1020"]["name"] == COMMA
    answer = get(cast, "bob", "activities", format="csv", limit=5000)
    lines = list(csv.reader(io.StringIO(answer.text)))
    name_at = list(ACTIVITY_COLUMNS).index("name")
    cells = {line[0]: line[name_at] for line in lines[1:]}
    assert cells["A1010"] == "'" + TRICKY
    assert cells["A1020"] == COMMA
    assert lines[0][name_at] == "name"


# --- the entry and the twin checks --------------------------------------------------------------


@pytest.mark.usefixtures("nina")
@pytest.mark.parametrize("leaf", ["activities", "relationships"])
def test_a_person_without_schedule_view_is_403_before_any_read(
    cast: Cast, world: ScheduleWorld, monkeypatch: pytest.MonkeyPatch, leaf: str
) -> None:
    _, two = pair(world)
    world.certify(two)
    assert get(cast, "bob", leaf).status_code == 200  # the world is readable by a holder
    calls: list[str] = []
    for name in ("certified_activities", "certified_relationships"):
        real = getattr(certified, name)

        def spy(*args: Any, _real: Any = real, _name: str = name, **kwargs: Any) -> Any:
            calls.append(_name)
            return _real(*args, **kwargs)

        monkeypatch.setattr(certified, name, spy)
    refused = [
        get(cast, "nina", leaf),
        get(cast, "nina", leaf, format="csv"),
        get_at(cast, "nina", path=leaf_path(leaf, "NOPE")),  # not a 404: refused first
    ]
    for answer in refused:
        assert answer.status_code == 403
        assert answer.json()["error"] == "forbidden"
    assert refused[0].content == refused[1].content == refused[2].content
    for answer in (  # an agent without the word: the same refusal, before any lookup
        get(cast, "blind", leaf),
        get(cast, "blind", leaf, format="csv"),
        get_at(cast, "blind", path=leaf_path(leaf, "NOPE")),
    ):
        assert answer.status_code == 403 and answer.content == refused[0].content
    assert calls == []  # no read ran
    assert get(cast, "bob", leaf).status_code == 200 and calls  # the spy does see a read


@pytest.mark.parametrize("leaf", ["activities", "relationships"])
def test_bad_paging_and_format_are_422(cast: Cast, world: ScheduleWorld, leaf: str) -> None:
    pair(world)
    for params in ({"limit": 5001}, {"limit": 0}, {"offset": -1}, {"format": "xml"}):
        assert get(cast, "bob", leaf, **params).status_code == 422, params


@pytest.mark.parametrize("leaf", ["activities", "relationships"])
def test_an_agent_with_the_word_reads_what_a_person_with_it_reads(
    cast: Cast, world: ScheduleWorld, leaf: str
) -> None:
    _, two = pair(world)
    world.certify(two)
    for params in ({}, {"format": "csv"}, {"limit": 2, "offset": 1}):
        agent, person = get(cast, "agent", leaf, **params), get(cast, "bob", leaf, **params)
        assert agent.status_code == person.status_code == 200, params
        assert agent.content == person.content, params
    miss = get_at(cast, "agent", path=leaf_path(leaf, "NOPE"))
    assert miss.status_code == 404  # past the word, a missing schedule is a 404


@pytest.mark.parametrize("leaf", ["activities", "relationships"])
def test_unknown_and_other_project_answer_one_404(
    cast: Cast, world: ScheduleWorld, leaf: str
) -> None:
    _, two = pair(world)
    world.certify(two)
    assert get(cast, "bob", leaf).status_code == 200
    misses = [
        get_at(cast, "bob", path=leaf_path(leaf, "NOPE")),
        get_at(cast, "bob", path=leaf_path(leaf, "MAIN", 99)),
        get_at(cast, "bob", path=leaf_path(leaf, project="/projects/OTHER")),
    ]
    for answer in misses:
        assert answer.status_code == 404
        assert NOT_FOUND in answer.text
    assert misses[0].content == misses[1].content == misses[2].content
    csv_miss = get_at(cast, "bob", path=leaf_path(leaf, "NOPE"), format="csv")
    assert csv_miss.status_code == 404 and csv_miss.content == misses[0].content


# --- rows missing after a restore -------------------------------------------------------------


@pytest.mark.parametrize("leaf", ["activities", "relationships"])
def test_rows_missing_after_a_restore_answer_409_typed_rows_missing(
    cast: Cast, world: ScheduleWorld, leaf: str
) -> None:
    _, two = pair(world)
    world.certify(two)
    with open_uow(world.db) as uow:
        for table in (ACTIVITY_TABLE, RELATIONSHIP_TABLE):
            uow.conn().execute(text(f"DELETE FROM {table} WHERE snapshot_id = :id"), {"id": two})
    for params in ({}, {"format": "csv"}):
        answer = get(cast, "bob", leaf, **params)
        assert answer.status_code == 409, params
        assert answer.json()["error"] == "typed_rows_missing"


# --- immutability -----------------------------------------------------------------------------


def test_a_first_page_is_unchanged_by_a_later_certification_of_the_same_kind(
    cast: Cast, world: ScheduleWorld
) -> None:
    one, two = pair(world)
    world.certify(one)
    before_csv = get(cast, "bob", "activities", format="csv", limit=3, offset=0).content
    before_rows = get(cast, "bob", "activities", limit=3).json()["rows"]
    before_relationships = get(cast, "bob", "relationships", limit=3).json()["rows"]
    world.certify(two)
    after_csv = get(cast, "bob", "activities", format="csv", limit=3, offset=0).content
    assert after_csv == before_csv
    assert get(cast, "bob", "activities", limit=3).json()["rows"] == before_rows
    assert get(cast, "bob", "relationships", limit=3).json()["rows"] == before_relationships
