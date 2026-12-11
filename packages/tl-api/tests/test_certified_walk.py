"""The certified schedule routes walked as five kinds of reader (P2-SCH2-T07).

Every GET route of the certified schedule (the list, the header, the activities and the
relationships as JSON, the two tables as CSV, a page past the end and a bad ``limit``) is called as:
(1) a plain person with no ``schedule.view`` (``nina``, a test-only patch of the derived roles, as
in T04), (2) a person holding ``schedule.view`` on this project (``bob``, the ``user`` role), (3) a
person holding it on another project only (``carl``, a ``viewer`` module grant on
``project:OTHER``), (4) a company admin (``boss``: reads by the platform rule, ``effective_roles``
step 2, per the orchestrator ruling D25), (5) an agent token, plus anonymous (401). Owner decision
Q9 (2026-12-11, P2-AGENTREAD) opened the reads to agent tokens: reader 5 is two agents, ``triage``
(the ``user`` role derives the word, so it reads the rows ``bob`` reads) and ``blind`` (a test-only
patch removes its derived word, so it gets the one 403 body of the other refused readers).

A hidden answer must look exactly like a missing one: the not-found text echoes nothing, and the
refusal is one body for every route. ``ScheduleWorld`` reads the project from module globals, so
``in_project`` points it at ``project:OTHER`` for the other project's rows and restores it after.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tl_api.tokens import add_token
from tl_core.auth import accounts, module_roles, sessions
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.password import prepare_password
from tl_mod_schedule import certified, testing
from tl_mod_schedule.testing import BASE, ScheduleWorld
from tl_testkit.api.harness import Harness
from tl_xer.synth import make_xer, next_week, series

PASSWORD = "correct horse battery"
P = "/projects/P123"
OTHER = "/projects/OTHER"
OTHER_SCOPE = "project:OTHER"
NOT_FOUND = "no such certified schedule"
SPIED = ("certified_list", "certified_header", "certified_activities", "certified_relationships")
REFUSED_READERS = ("nina", "carl", "blind")  # the company admin (boss) and agent triage read
Params = dict[str, Any]
Walk = tuple[str, str, Params]  # (name, path, query)


@contextmanager
def in_project(scope: str) -> Iterator[None]:
    """Point ``ScheduleWorld`` (a test helper, project-bound by module globals) at ``scope``."""
    saved_project, saved_scope = testing.PROJECT, BASE["scope"]
    testing.PROJECT = scope
    BASE["scope"] = scope
    try:
        yield
    finally:
        testing.PROJECT = saved_project
        BASE["scope"] = saved_scope


class Cast:
    """Five readers and an anonymous client, each signed in as its own account. Every non-admin
    role derives ``schedule.view`` (``derive`` in the role table), so ``nina`` and ``carl`` have
    their derived word removed by a test-only patch, as T04 does; ``carl`` then holds one viewer
    grant on ``project:OTHER`` (an explicit grant, not a patch). ``boss`` is an admin, and an
    admin holds every module word (``effective_roles`` step 2)."""

    def __init__(self, harness: Harness, monkeypatch: pytest.MonkeyPatch) -> None:
        with harness.backend() as uow:
            accounts.create_account(
                uow, username="boss", display_name="boss", kind="person", roles=["admin"],
                password=prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
            accounts.create_account(
                uow, username="bob", display_name="bob", kind="person", roles=["user"],
                password=prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
            carl = accounts.create_account(
                uow, username="carl", display_name="carl", kind="person", roles=["user"],
                password=prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
            accounts.create_account(
                uow, username="nina", display_name="nina", kind="person", roles=["user"],
                password=prepare_password(PASSWORD), by="svc:test",
            )  # fmt: skip
            # carl's word is one viewer grant on the other project only; a company admin grants it
            grant_module_role(
                uow,
                GrantModuleRole(
                    actor="user:boss", source="test", scope="company", account_id=carl.account_id,
                    project=OTHER_SCOPE, module="schedule", role="viewer", reason="test",
                ),
            )  # fmt: skip
        self.clients: dict[str, TestClient] = {}
        for name in ("boss", "bob", "carl", "nina"):
            _, token = sessions.sign_in(harness.backend, username=name, password=PASSWORD)
            client = harness.client_for(None)
            client.headers.update({"Authorization": f"Bearer {token}"})
            self.clients[name] = client
        self.clients["anon"] = harness.client_for(None)
        self.agent = TestClient(harness.app, raise_server_exceptions=False)
        self.agent.headers.update(
            {"Authorization": f"Bearer {add_token(harness.settings.tokens_path, 'agent:triage')}"}
        )
        self.blind = TestClient(harness.app, raise_server_exceptions=False)
        self.blind.headers.update(
            {"Authorization": f"Bearer {add_token(harness.settings.tokens_path, 'agent:blind')}"}
        )
        real = module_roles._derived  # pyright: ignore[reportPrivateUsage]

        def derived(table: Any, holder: Any, module: str) -> frozenset[str]:
            if holder.actor in ("user:nina", "user:carl", "agent:blind"):  # test-only: no word
                return frozenset()
            return real(table, holder, module)

        monkeypatch.setattr(module_roles, "_derived", derived)

    def get(self, who: str, path: str, params: Params | None = None) -> Any:
        client = {"agent": self.agent, "blind": self.blind}.get(who) or self.clients[who]
        return client.get(path, params=params or {})


@pytest.fixture
def cast(harness: Harness, monkeypatch: pytest.MonkeyPatch) -> Cast:
    return Cast(harness, monkeypatch)


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Spies on the four certified reads: each records its name, then runs the real read."""
    calls: list[str] = []

    def spy(name: str, real: Callable[..., Any]) -> Callable[..., Any]:
        def inner(*args: Any, **kwargs: Any) -> Any:
            calls.append(name)
            return real(*args, **kwargs)

        return inner

    for name in SPIED:
        monkeypatch.setattr(certified, name, spy(name, getattr(certified, name)))
    return calls


@dataclass
class Estate:
    world: ScheduleWorld  # project:P123 (used outside in_project)
    other: ScheduleWorld  # project:OTHER (used inside in_project only)
    other_third: str  # OTHER's published snapshot, not yet certified


def build_estate(harness: Harness) -> Estate:
    """P123: MAIN certified as 1 (baseline) and 2 (update); a published snapshot never certified
    (its number 3 is not issued); an uploaded snapshot that is voided (number 4 not issued).
    OTHER: MAIN certified as 1 and 2; a published snapshot not yet certified."""
    world = ScheduleWorld(harness.db, harness.root / "objects")
    world.define()
    one, two = world.two_weeks()
    world.publish(one)
    world.publish(two)
    world.certify(one, kind="baseline")
    world.certify(two, kind="update")
    third = world.upload(make_xer(next_week(series(3, 2)[1], 3, 1)), name="three.xer")
    world.publish(third)
    # another seed: a file of the same schedule must differ (same SHA-256 is refused)
    fourth = world.upload(make_xer(next_week(series(3, 2)[1], 4, 1)), name="four.xer")
    world.void(fourth)
    other = ScheduleWorld(harness.db, harness.root / "objects")
    with in_project(OTHER_SCOPE):
        other.define()
        one, two = other.two_weeks()
        other.publish(one)
        other.publish(two)
        other.certify(one, kind="baseline")
        other.certify(two, kind="update")
        other_third = other.upload(make_xer(next_week(series(3, 2)[1], 3, 1)), name="three.xer")
        other.publish(other_third)
    return Estate(world, other, other_third)


@pytest.fixture
def estate(harness: Harness, cast: Cast) -> Estate:
    return build_estate(harness)


def walk(project: str) -> list[Walk]:
    """The eight GET calls on one project's schedule MAIN 1: the list, the header, the activities
    and the relationships (JSON, and the two tables as CSV), a page past the end and a bad limit."""
    base = f"{project}/certified-schedules"
    return [
        ("list", base, {}),
        ("header", f"{base}/MAIN/1", {}),
        ("activities", f"{base}/MAIN/1/activities", {"limit": 3}),
        ("activities.csv", f"{base}/MAIN/1/activities", {"format": "csv", "limit": 3}),
        ("relationships", f"{base}/MAIN/1/relationships", {"limit": 3}),
        ("relationships.csv", f"{base}/MAIN/1/relationships", {"format": "csv", "limit": 3}),
        ("past the end", f"{base}/MAIN/1/activities", {"limit": 3, "offset": 10**6}),
        ("bad limit", f"{base}/MAIN/1/activities", {"limit": 0}),
    ]


# --- reader 2: the word on this project reads -------------------------------------------------


def test_the_holder_reads_every_call_of_its_project(
    cast: Cast, estate: Estate, reads: list[str]
) -> None:
    total = cast.get("bob", f"{P}/certified-schedules/MAIN/1/activities").json()["total"]
    for name, path, params in walk(P):
        answer = cast.get("bob", path, params)
        if name == "bad limit":
            assert answer.status_code == 422, name
        else:
            assert answer.status_code == 200, name
        if name == "past the end":
            assert answer.json()["rows"] == [] and answer.json()["total"] == total
        if name == "activities.csv":
            assert answer.headers["content-type"].startswith("text/csv")
    assert reads, "the holder's reads ran"
    assert cast.get("bob", f"{P}/certified-schedules").json()["total"] == 2


# --- readers 1, 3 and 4: refused, one body for every call -------------------------------------


def test_every_refused_reader_gets_one_403_body_for_every_call(
    cast: Cast, estate: Estate, reads: list[str]
) -> None:
    bodies: set[bytes] = set()
    for who in REFUSED_READERS:
        for name, path, params in walk(P):
            answer = cast.get(who, path, params)
            assert answer.status_code == 403, (who, name)
            assert answer.json()["error"] == "forbidden", (who, name)
            bodies.add(answer.content)
    assert len(bodies) == 1, "the refusal is one body for every route and every refused reader"
    assert reads == [], "no read ran for a refused reader"


def test_an_agent_with_the_word_reads_the_rows_a_person_with_it_reads(
    cast: Cast, estate: Estate, reads: list[str]
) -> None:
    """Owner decision Q9: ``schedule.certified.read`` is in ``AGENT_ACTIONS``, so the agent passes
    the guard, then the same word ``schedule.view`` on the project as a person. Every call answers
    as it does for ``bob``: the same status and the same body."""
    for name, path, params in walk(P):
        agent = cast.get("agent", path, params)
        person = cast.get("bob", path, params)
        assert agent.status_code == (422 if name == "bad limit" else 200), name
        assert agent.status_code == person.status_code, name
        assert agent.content == person.content, name
    assert reads, "the agent's reads ran"
    assert cast.get("agent", f"{P}/certified-schedules").json()["total"] == 2


def test_anonymous_gets_401_on_every_call(cast: Cast, estate: Estate) -> None:
    for name, path, params in walk(P):
        assert cast.get("anon", path, params).status_code == 401, name


# --- reader 3: the word on the other project reads that project only --------------------------


def test_the_word_on_another_project_reads_that_project(cast: Cast, estate: Estate) -> None:
    for name, path, params in walk(OTHER):
        answer = cast.get("carl", path, params)
        assert answer.status_code == (422 if name == "bad limit" else 200), name
    assert cast.get("carl", walk(OTHER)[0][1]).json()["total"] == 2


# --- the twin: a hidden or missing answer is one 404 ------------------------------------------


def test_a_missing_or_unissued_number_is_one_404_with_one_body(cast: Cast, estate: Estate) -> None:
    with in_project(OTHER_SCOPE):
        estate.other.certify(estate.other_third, kind="update")  # OTHER's MAIN 3 now exists
    assert cast.get("bob", f"{OTHER}/certified-schedules/MAIN/3").status_code == 200  # control
    base = f"{P}/certified-schedules"
    misses = [
        f"{base}/NOPE/1",  # an unknown schedule
        f"{base}/MAIN/99",  # an unknown number
        f"{base}/MAIN/3",  # another project's number (OTHER has 3); never certified here
        f"{base}/MAIN/4",  # a voided snapshot: no number was ever issued
    ]
    bodies: set[bytes] = set()
    for path in misses:
        for leaf, params in (
            ("", {}),
            ("/activities", {}),
            ("/activities", {"format": "csv"}),
            ("/relationships", {}),
            ("/relationships", {"format": "csv"}),
        ):
            answer = cast.get("bob", path + leaf, params)
            assert answer.status_code == 404, (path, leaf, params)
            assert NOT_FOUND in answer.text, (path, leaf)
            bodies.add(answer.content)
    listed = cast.get("bob", base, {"schedule": "NOPE"})
    assert listed.status_code == 404
    bodies.add(listed.content)
    assert len(bodies) == 1, "a missing and an unissued answer are the same body"


def test_totals_count_only_their_own_project(cast: Cast, estate: Estate) -> None:
    assert cast.get("bob", f"{P}/certified-schedules").json()["total"] == 2
    assert cast.get("bob", f"{OTHER}/certified-schedules", {"status": "all"}).json()["total"] == 2
    with in_project(OTHER_SCOPE):
        estate.other.certify(estate.other_third, kind="update")
    assert cast.get("bob", f"{OTHER}/certified-schedules", {"status": "all"}).json()["total"] == 3
    assert cast.get("bob", f"{P}/certified-schedules", {"status": "all"}).json()["total"] == 2
    assert cast.get("bob", f"{OTHER}/certified-schedules").json()["total"] == 2  # current pair


def test_a_certification_in_another_project_after_a_read_leaves_this_list_unchanged(
    cast: Cast, estate: Estate
) -> None:
    before = cast.get("bob", f"{P}/certified-schedules").json()
    with in_project(OTHER_SCOPE):
        estate.other.certify(estate.other_third, kind="update")
    assert cast.get("bob", f"{P}/certified-schedules").json() == before
    assert cast.get("bob", f"{P}/certified-schedules/MAIN/3").status_code == 404


# --- nothing walked writes --------------------------------------------------------------------


def test_nothing_walked_writes(cast: Cast, estate: Estate) -> None:
    before = estate.world.scalar("SELECT MAX(seq) FROM events")
    for who in ("bob", "nina", "carl", "boss", "agent", "blind", "anon"):
        for project in (P, OTHER):
            for _name, path, params in walk(project):
                cast.get(who, path, params)
    assert estate.world.scalar("SELECT MAX(seq) FROM events") == before


# --- reader 4: a company admin reads by the platform rule ---------------------------------------


def test_a_company_admin_reads_every_call_by_the_platform_rule(
    cast: Cast, estate: Estate, reads: list[str]
) -> None:
    """Orchestrator ruling D25 (2026-12-10): a company admin reads certified schedules by the
    platform rule like every other module. ``effective_roles`` step 2 gives an admin account
    every module word, so ``boss`` walks the same calls as ``bob``: 200 on the reading calls,
    422 on the bad-limit call."""
    for name, path, params in walk(P):
        answer = cast.get("boss", path, params)
        if name == "bad limit":
            assert answer.status_code == 422, name
        else:
            assert answer.status_code == 200, name
    assert reads, "the admin's reads ran"
    assert cast.get("boss", f"{P}/certified-schedules").json()["total"] == 2
