"""The certified schedule read routes over HTTP (P2-SCH2-T03): the list and one header.

The ledger is built by ``ScheduleWorld`` (three published weeks of the demo network, certified
as a baseline and two updates). Readers: a person holding ``schedule.view`` through the ``user``
role (``bob``) and an agent token (``triage``: the same derived word; owner decision Q9 opened the
reads to agents). A person with no ``schedule.view`` cannot be built from the
shipped role table, so ``nina`` is a ``user`` whose derived roles are emptied by a test-only patch
of ``module_roles._derived``; the refusal is then asserted on both routes, with spies proving that
no read ran.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_adapters.db import open_uow
from tl_api.tokens import add_token
from tl_core.auth import accounts, module_roles, sessions
from tl_core.auth.password import prepare_password
from tl_mod_schedule import certified
from tl_mod_schedule.testing import BASE, ScheduleWorld
from tl_testkit.api.harness import Harness
from tl_xer.synth import make_xer, next_week, series

PASSWORD = "correct horse battery"
P = "/projects/P123"
OTHER = "/projects/OTHER"
NOT_FOUND = "no such certified schedule"
SCOPE = BASE["scope"]


class Cast:
    """``bob`` and the agent ``triage`` hold ``schedule.view`` through the ``user`` role."""

    def __init__(self, harness: Harness) -> None:
        with harness.backend() as uow:
            accounts.create_account(
                uow, username="bob", display_name="bob", kind="person", roles=["user"],
                password=prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
        self.clients: dict[str, TestClient] = {}
        _, token = sessions.sign_in(harness.backend, username="bob", password=PASSWORD)
        client = harness.client_for(None)
        client.headers.update({"Authorization": f"Bearer {token}"})
        self.clients["bob"] = client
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


def three_published(world: ScheduleWorld) -> tuple[str, str, str]:
    one, two = world.two_weeks()
    world.publish(one)
    world.publish(two)
    three = world.upload(make_xer(next_week(series(3, 2)[1], 3, 1)), name="three.xer")
    world.publish(three)
    return one, two, three


def certify_three(world: ScheduleWorld) -> None:
    one, two, three = three_published(world)
    world.certify(one, kind="baseline", at=datetime(2026, 10, 10, 9, tzinfo=UTC))
    world.certify(two, kind="update", at=datetime(2026, 10, 12, 9, tzinfo=UTC))
    world.certify(three, kind="update", at=datetime(2026, 10, 15, 23, 59, 59, tzinfo=UTC))


def get_at(cast: Cast, who: str, path: str, **params: Any) -> Any:
    client = cast.agent if who == "agent" else cast.clients[who]
    return client.get(path, params=params)


def list_path(project: str = P) -> str:
    return f"{project}/certified-schedules"


def header_path(schedule: str = "MAIN", number: int = 3, project: str = P) -> str:
    return f"{project}/certified-schedules/{schedule}/{number}"


def read(world: ScheduleWorld, function: Any, *args: Any, **kwargs: Any) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        return function(uow.conn(), SCOPE, *args, **kwargs)


def numbers(page: Any) -> list[tuple[str, int]]:
    return [(r["kind"], r["number"]) for r in page["rows"]]


# --- the list ---------------------------------------------------------------------------------


def test_the_list_defaults_to_current_and_takes_the_filters(
    cast: Cast, world: ScheduleWorld
) -> None:
    certify_three(world)
    current = get_at(cast, "bob", list_path()).json()
    assert numbers(current) == [("baseline", 1), ("update", 3)]
    assert current["total"] == 2 and current["next_offset"] is None
    assert current == get_at(cast, "bob", list_path(), status="current").json()

    everything = get_at(cast, "bob", list_path(), status="all").json()
    assert numbers(everything) == [("baseline", 1), ("update", 3), ("update", 2)]
    by_number = {r["number"]: r for r in everything["rows"]}
    assert (by_number[2]["status"], by_number[2]["superseded_by_number"]) == ("past", 3)
    assert numbers(get_at(cast, "bob", list_path(), status="past").json()) == [("update", 2)]

    update = get_at(cast, "bob", list_path(), kind="update", schedule="MAIN").json()
    assert numbers(update) == [("update", 3)]

    paged = get_at(cast, "bob", list_path(), status="all", limit=1).json()
    assert numbers(paged) == [("baseline", 1)] and paged["next_offset"] == 1
    tail = get_at(cast, "bob", list_path(), status="all", limit=1, offset=1).json()
    assert numbers(tail) == [("update", 3)] and tail["next_offset"] == 2


def test_as_of_gives_what_was_in_force_on_the_day(cast: Cast, world: ScheduleWorld) -> None:
    certify_three(world)

    def in_force(day: str) -> list[tuple[str, int]]:
        return numbers(get_at(cast, "bob", list_path(), as_of=day).json())

    assert in_force("2026-10-12") == [("baseline", 1), ("update", 2)]
    assert in_force("2026-10-15") == [("baseline", 1), ("update", 3)]
    assert in_force("2026-10-09") == []
    assert get_at(cast, "bob", list_path(), as_of="2026-02-30").status_code == 422


def test_bad_paging_and_day_are_422_never_clamped(cast: Cast, world: ScheduleWorld) -> None:
    certify_three(world)
    for params in (
        {"limit": 5001},
        {"limit": 0},
        {"offset": 10**9 + 1},
        {"as_of": "2026-02-30"},
        {"as_of": "2026-10-1"},
        {"status": "later"},
    ):
        answer = get_at(cast, "bob", list_path(), **params)
        assert answer.status_code == 422, params


def test_an_unknown_schedule_filter_is_the_404_not_an_empty_list(
    cast: Cast, world: ScheduleWorld
) -> None:
    certify_three(world)
    answer = get_at(cast, "bob", list_path(), schedule="NOPE")
    assert answer.status_code == 404
    assert answer.json()["error"] == "schedule_not_found"
    assert NOT_FOUND in answer.text


# --- the header -------------------------------------------------------------------------------


def test_the_header_equals_certified_header_and_its_paths_answer_200(
    cast: Cast, world: ScheduleWorld
) -> None:
    certify_three(world)
    answer = get_at(cast, "bob", header_path())
    assert answer.status_code == 200
    expected = read(world, certified.certified_header, "MAIN", 3).model_dump()
    assert answer.json() == expected
    assert answer.json()["status"] == "current"
    for path in (expected["activities_path"], expected["relationships_path"]):
        assert path.startswith("/projects/P123/")
        assert get_at(cast, "bob", path).status_code == 200


# --- refusals ---------------------------------------------------------------------------------


@pytest.mark.usefixtures("nina")
def test_a_person_without_schedule_view_is_403_before_any_read(
    cast: Cast, world: ScheduleWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    certify_three(world)
    assert get_at(cast, "bob", list_path()).status_code == 200  # the world is readable by a holder
    calls: list[str] = []
    for name in ("certified_list", "certified_header"):
        real = getattr(certified, name)

        def spy(*args: Any, _real: Any = real, _name: str = name, **kwargs: Any) -> Any:
            calls.append(_name)
            return _real(*args, **kwargs)

        monkeypatch.setattr(certified, name, spy)
    refused = [
        get_at(cast, "nina", list_path()),
        get_at(cast, "nina", list_path(), schedule="NOPE"),
        get_at(cast, "nina", header_path()),
        get_at(cast, "nina", header_path("NOPE", 1)),  # not a 404: refused first
    ]
    for answer in refused:
        assert answer.status_code == 403
        assert answer.json()["error"] == "forbidden"
    assert refused[0].content == refused[1].content
    assert refused[2].content == refused[3].content
    for path in (list_path(), header_path(), header_path("NOPE", 1)):
        answer = get_at(cast, "blind", path)  # an agent without the word: the same refusal
        assert answer.status_code == 403 and answer.json()["error"] == "forbidden"
        assert answer.content == refused[0].content
    assert calls == []  # no read ran
    assert get_at(cast, "bob", header_path()).status_code == 200 and calls


def test_an_agent_with_the_word_reads_what_a_person_with_it_reads(
    cast: Cast, world: ScheduleWorld
) -> None:
    certify_three(world)
    for path in (list_path(), header_path(), header_path(number=1)):
        agent, person = get_at(cast, "agent", path), get_at(cast, "bob", path)
        assert agent.status_code == person.status_code == 200, path
        assert agent.content == person.content, path
    miss = get_at(cast, "agent", header_path("NOPE", 1))
    assert (
        miss.status_code == 404 and NOT_FOUND in miss.text
    )  # past the word, a missing one is a 404


def test_unknown_and_other_project_answer_one_404(cast: Cast, world: ScheduleWorld) -> None:
    certify_three(world)
    misses = [
        get_at(cast, "bob", header_path(project=OTHER)),
        get_at(cast, "bob", header_path("NOPE", 1)),
        get_at(cast, "bob", header_path("MAIN", 99)),
    ]
    for answer in misses:
        assert answer.status_code == 404
        assert NOT_FOUND in answer.text
    assert misses[0].content == misses[1].content == misses[2].content
    list_miss = get_at(cast, "bob", list_path(), schedule="NOPE")
    assert list_miss.status_code == 404 and list_miss.content == misses[0].content


def test_both_routes_are_get_only(cast: Cast, world: ScheduleWorld) -> None:
    certify_three(world)
    for path in (list_path(), header_path()):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            answer = cast.clients["bob"].request(method, path)
            assert answer.status_code == 405, (method, path)


# --- the route pins ---------------------------------------------------------------------------


def test_the_two_routes_are_pinned_and_documented_with_their_operation_ids(
    harness: Harness,
) -> None:
    order = (Path(__file__).parent / "expected" / "route_order.txt").read_text(encoding="utf-8")
    pinned = [line for line in order.splitlines() if "certified-schedules" in line]
    assert "GET /projects/{project}/certified-schedules" in pinned
    assert "GET /projects/{project}/certified-schedules/{schedule}/{number}" in pinned
    document = harness.app.openapi()
    listing = document["paths"]["/projects/{project}/certified-schedules"]["get"]
    header = document["paths"]["/projects/{project}/certified-schedules/{schedule}/{number}"]["get"]
    assert listing["operationId"] == "list_certified_schedules"
    assert header["operationId"] == "get_certified_schedule"
