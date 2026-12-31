"""A record a viewer may not read is indistinguishable from one that never existed, through every
channel (outside review 2026-11-09, section 1, "Harness").

Two ledgers are built from one deterministic script (``twin_world``): A holds the secret items of
the reader, B never had them (nor links, posts, proposals, clocks or files that point at them) and
holds filler events on a stream every reader skips, so ``seq`` and ids line up. Each reader who may
not read the secret items then walks both worlds, every API GET route, the event stream, the MCP
read tools, CLI reads, ``lake_query`` and the webhooks of each payload mode, and the answers are
compared byte for byte (ids of B mapped to A, volatile headers dropped). Any difference fails and
names the channel, the route and the reader. A call where A took more than twice as long as B is
flagged in the output (a timing channel), not failed.
"""

from __future__ import annotations

import json
import os
import time
import warnings
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, create_schema, open_uow
from twin_channels import (
    LEAKS,
    MASKS,
    Call,
    Failure,
    Twinning,
    api_calls,
    cli_calls,
    diff,
    explained_by,
    lake_calls,
    mask,
    mask_chain_columns,
    mcp_calls,
    sse_calls,
    sync_world_lake,
    webhook_calls,
)
from twin_world import (
    World,
    build_world,
    fingerprint,
    freeze,
    head_seq,
    load_walk,
    secret_kinds,
    webhook_bodies,
)

#: Readers whose secret items are the same share a pair of worlds.
GROUPS = {
    "bob+bot": ("bob", "bot"),
    "ctl": ("ctl",),
    "boss": ("boss",),
    "amy": ("amy",),
}


@pytest.fixture(autouse=True)
def _frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TL_SCHEMA_DIR", raising=False)
    freeze(monkeypatch)


@pytest.fixture(autouse=True)
def _shared_engines(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """``open_uow`` on Postgres opens an engine (a connection) for every call; the walk makes
    thousands (the seed, the markers, the CLI). Within one test each database URL gets one pooled
    engine, closed when the test ends; ``dispose`` is a no-op until then. Same statements, same
    answers, no new connection per call."""
    from tl_adapters.postgres import engine as pg_engine
    from tl_adapters.postgres import uow as pg_uow

    made: dict[str, Any] = {}

    def shared(url: str, *, pooled: bool = False) -> Any:
        if url not in made:
            engine = pg_engine.make_engine(url, pooled=True)
            made[url] = (engine, engine.dispose)
            setattr(engine, "dispose", lambda *args, **kwargs: None)  # noqa: B010
        return made[url][0]

    monkeypatch.setattr(pg_uow, "make_engine", shared)
    try:
        yield
    finally:
        for _, real in made.values():
            real()


def _target(new_db: object) -> DbTarget:
    target = new_db()  # type: ignore[operator]
    create_schema(target)
    return target  # type: ignore[no-any-return]


def _ledger_text(world: World) -> str:
    with open_uow(world.target, readonly=True) as uow:
        rows = uow.conn().execute(text("SELECT stream_id, payload FROM events"))
        return " ".join(f"{s} {p}" for s, p in rows)


def _build_pair(group: str, new_db: object, tmp_path: Path) -> tuple[World, World, Any, Twinning]:
    walk = load_walk()
    secret = secret_kinds(walk.MAY_READ[GROUPS[group][0]])
    a = build_world("A", _target(new_db), tmp_path / "a", walk, frozenset(), None)
    b = build_world("B", _target(new_db), tmp_path / "b", walk, secret, a.marks)
    return a, b, walk, Twinning(a, b)


class TwinCache:
    """One pair of worlds per (database, group) for the whole session. Every test that takes a
    pair from here only reads it (the walk, the probes of the known leaks, the webhook case: their
    one write, the webhook dispatch, and the lake sync happen once per world, see ``World``);
    ``test_twin_walk`` fails the day a read writes (it checks the head of both worlds after the
    walk). A test that writes builds its own pair (``_build_pair``)."""

    def __init__(self, factory: pytest.TempPathFactory) -> None:
        self.factory = factory
        self.adapters: dict[str, Any] = {}
        self.pairs: dict[tuple[str, str], tuple[World, World, Any, Twinning]] = {}

    def pair(self, adapter: Any, group: str) -> tuple[World, World, Any, Twinning]:
        key = (adapter.name, group)
        if key not in self.pairs:
            if adapter.name not in self.adapters:
                root = self.factory.mktemp(f"twin-{adapter.name}")
                self.adapters[adapter.name] = type(adapter)(adapter.name, root, adapter.pg_url)
            mine = self.adapters[adapter.name]
            root = self.factory.mktemp(f"twin-{adapter.name}-{group.replace('+', '-')}")
            self.pairs[key] = _build_pair(group, mine.new_db, root)
        return self.pairs[key]

    def close(self) -> None:
        for a, b, _, _ in self.pairs.values():
            a.close()
            b.close()
        for mine in self.adapters.values():
            mine.close()


@pytest.fixture(autouse=True)
def _pairs_untouched(request: pytest.FixtureRequest) -> Iterator[None]:
    """A test that takes a shared pair only reads it: every table's row count, the head seq and the
    lake files of each pair are the same after it as before."""
    if "twin_cache" not in request.fixturenames:
        yield
        return
    cache: TwinCache = request.getfixturevalue("twin_cache")
    before = {k: [fingerprint(w) for w in p[:2]] for k, p in cache.pairs.items()}
    yield
    for key, was in before.items():
        now = [fingerprint(w) for w in cache.pairs[key][:2]]
        assert now == was, f"a test wrote to the shared worlds {key}: {_delta(was, now)}"


def _delta(was: list[dict[str, int]], now: list[dict[str, int]]) -> list[str]:
    return [
        f"{i}:{k} {w.get(k)}->{n.get(k)}"
        for i, (w, n) in enumerate(zip(was, now, strict=True))
        for k in n
        if w.get(k) != n.get(k)
    ]


@pytest.fixture(scope="session")
def twin_cache(
    tmp_path_factory: pytest.TempPathFactory, request: pytest.FixtureRequest
) -> Iterator[TwinCache]:
    # the throw-away Postgres database must outlive the worlds that live in it: set it up first,
    # so it is dropped last
    if "postgres" in str(request.config.getoption("--adapters")):
        request.getfixturevalue("pg_base_url")
    cache = TwinCache(tmp_path_factory)
    try:
        yield cache
    finally:
        cache.close()


def _worlds(group: str, adapter: Any, cache: TwinCache) -> tuple[World, World, Any, Twinning]:
    return cache.pair(adapter, group)


#: What each reader walks, by channel: the walk fails if any of these changes (a route, a
#: parameter value, a tool or a command dropped or capped would shrink the walk). Pinned from the
#: walk as it was before P2-UX2-TW2 (the sums per group are the numbers it printed then), plus the
#: two GETs P2-UX2-PA1 added after that pin (/admin/module-roles/can, /admin/people/find).
#: Since then, per reader: api 1155 -> 1251 (+96) and mcp 708 -> 834 (+126).
#: P2-VP2 (Models): GET /models (1) and GET /models/{model_id} (30, every seeded id) = +31 api.
#: P2-SCH2 (certified schedules): the list route (1) and three {schedule}/{number} routes (14 each,
#: 14 values of ``number``) = +43 api; the candidate "1" it added to ``number`` is one more value
#: for each of the 18 older routes with a {number} (document-diffs and snapshots take it more than
#: once) = +22 api. Its four read tools: get_certified_schedule, list_certified_activities and
#: list_certified_relationships (26 each) and list_certified_schedules (2) = +80 mcp.
#: P2-MOD2-S5: mcp 788 -> 834 (+46), api unchanged (1251; the allow lines move no route, and the
#: locations route is S7's). Three read tools: get_locations (15 values of ``record_key``: the 12
#: hidden numbers, two real keys and "x"; ``limit`` has one) = +15, get_model (30 values of
#: ``model_id``: the 29 seeded ids and "x") = +30, list_models (no walked argument) = +1.
#: P2-MOD2-S7: api 1251 -> 1281 (+30): GET /records/{record_id}/locations, one call per value of
#: ``record_id`` (the 29 seeded ids and "x"; ``limit``, ``kinds`` and ``cursor`` walk no value).
#: P2-MOD3-S4: api 1281 -> 1284 (+3): GET /projects/{project}/locations/records, one call per
#: value of ``project`` (one: "P123") and per value of ``fragment``, a required query parameter
#: (``tl_testkit.api.walk.reverse_read_fragments``): the stored model on the restricted document
#: with one element id, a model that does not exist, and "garbage" (the 422 of the grammar). The
#: call with no ``fragment`` is the 422 of a missing parameter, already in the 1281. The walk gives
#: the harness a cursor key (``give_cursor_key``), so a call is not stopped by the 503 of a web that
#: is not mounted; navigation is off for every walked reader, so the model calls reach the
#: navigation check and the refusal. The read itself is walked as five readers, navigation on, by
#: ``packages/tl-api/tests/test_api_referrers.py``.
#: P2-RT1-T0a: api 1284 -> 1289 (+5): the five GET read routes of travelers and assignments, one
#: call each (``project`` and ``key`` take one candidate each; no query name triggers a variant).
#: P2-SITEFORMS-S2: api 1289 -> 1290 (+1): GET /permits/kinds (``project`` takes one candidate).
#: P2-SITEFORMS-S4: api 1290 -> 1293 (+3): ``GET /forms/my``, ``/forms/distributions`` and
#: ``/forms/distributions/{key}``, one call each.
#: P2-KIT: api 1293 -> 1307 (+14): the five GET routes of ``/projects/{project}/registers``, one
#: call each for the list of registers, one register, its export and one record, ten for a picker
#: (no ``q``, then each of the nine tokens). mcp 834 -> 866 (+32): list_register (2, one for each
#: value of ``register``) and get_register_record (30: the same two by the 15 values of ``key``).
#: P2-QUAL-U4b: api 1307 -> 1308 (+1): GET /quality/instruments/{key}/impact, one call.
#: P2-RT2A-S6b: api 1308 -> 1310 (+2): GET /projects/{project}/travelers/{key}/reconfiguration and
#: GET /projects/{project}/reconfiguration-due, one call each.
#: P2-RT2A-S7a: mcp 866 -> 914 (+48), api unchanged. list_travelers and list_assignments (1 each),
#: get_traveler and get_assignment (15 each, the values of ``key``) and ``crews`` as a third value
#: of ``register`` (list_register 1, get_register_record 15).
_FULL = {"api": 1310, "sse": 1, "mcp": 914, "lake": 4, "cli": 85, "webhook": 3}
WALKED: dict[str, dict[str, int]] = {
    "bob": _FULL,
    "bot": {**_FULL, "cli": 0},  # agents have no CLI session
    "ctl": _FULL,
    "boss": _FULL,
    "amy": _FULL,
}


@pytest.mark.parametrize("group", sorted(GROUPS))
def test_twin_walk(group: str, adapter: Any, twin_cache: TwinCache, tmp_path: Path) -> None:
    walk = load_walk()
    readers = GROUPS[group]
    secret = secret_kinds(walk.MAY_READ[readers[0]])
    assert all(secret_kinds(walk.MAY_READ[r]) == secret for r in readers)
    a, b, walk, tw = _worlds(group, adapter, twin_cache)
    # the twins are what the test says: same length, and B holds none of the secrets
    assert head_seq(a.target) == head_seq(b.target)
    heads = (head_seq(a.target), head_seq(b.target))
    assert a.marks.fillers == 0 and b.marks.fillers > 0
    in_a, in_b = _ledger_text(a), _ledger_text(b)
    for kind in secret - {"file", "loadrun"}:
        assert a.hidden.ids[kind] in in_a, kind
        assert a.hidden.ids[kind] not in in_b, kind
    seed = walk.Seed(a.hidden.ids, a.hidden.numbers, a.hidden.extra_ids, {})
    cands = walk.candidates(seed)
    assert len(walk.get_routes(a.h)) >= walk.MIN_ROUTES
    lakes = {id(w): sync_world_lake(w) for w in (a, b)}
    hooks = {id(a): webhook_bodies(a), id(b): webhook_bodies(b)}
    prints = [fingerprint(a), fingerprint(b)]  # the once-only writes are done: nothing moves now
    failures: list[Failure] = []
    slow: list[str] = []
    counts: dict[str, int] = {}
    per_reader: dict[str, dict[str, int]] = {}
    for reader in readers:
        walked: dict[str, tuple[list[Call], list[Call]]] = {
            "api": (
                api_calls(a, walk, reader, cands, seed),
                api_calls(b, walk, reader, cands, seed, tw),
            ),
            "sse": (sse_calls(a, reader), sse_calls(b, reader)),
            "mcp": (mcp_calls(a, reader, a.hidden), mcp_calls(b, reader, a.hidden, tw=tw)),
            "lake": (
                lake_calls(a, reader, lakes[id(a)]),
                lake_calls(b, reader, lakes[id(b)]),
            ),
            "cli": (
                cli_calls(a, reader, a.hidden, tmp_path / f"a-{reader}.json"),
                cli_calls(b, reader, a.hidden, tmp_path / f"b-{reader}.json", tw),
            ),
            "webhook": (
                webhook_calls(a, reader, hooks[id(a)]),
                webhook_calls(b, reader, hooks[id(b)]),
            ),
        }
        for channel, (left, right) in walked.items():
            bad, flags = diff(left, right, tw)
            failures += bad
            slow += flags
            counts[channel] = counts.get(channel, 0) + len(left)
            per_reader.setdefault(reader, {})[channel] = len(left)
    if slow:  # flagged, not failed: A took more than twice as long as B
        warnings.warn(f"TIMING {len(slow)} calls: " + "; ".join(slow[:5]), stacklevel=1)
    explained: dict[str, int] = {}
    unexplained: list[Failure] = []
    for failure in failures:
        names = explained_by(failure)
        for name in names:
            explained[name] = explained.get(name, 0) + 1
        if not names:
            unexplained.append(failure)
    print("calls per channel:", counts, "| known leaks seen:", explained, "| masks:", list(MASKS))
    if dump := os.environ.get("TWIN_DUMP"):
        Path(f"{dump}.{group}").write_text(json.dumps([vars(f) for f in failures], indent=0))
    assert counts["api"] > 300 * len(readers) and counts["mcp"] > 100 * len(readers)
    assert counts["cli"] >= 50 * len([r for r in readers if r != "bot"])
    # the walk is the walk it was: the same number of items per reader and channel, and the worlds
    # (which later tests of the session read again) are as long as they were
    assert per_reader == {r: WALKED[r] for r in readers}, per_reader
    assert (head_seq(a.target), head_seq(b.target)) == heads, "a read wrote to a world"
    after = [fingerprint(a), fingerprint(b)]
    assert after == prints, f"a read wrote to a world: {_delta(prints, after)}"
    assert not unexplained, f"{len(unexplained)} differences:\n" + "\n".join(
        map(str, unexplained[:12])
    )


# --- the leaks the walk found: one strict xfail each, so a fix flips it ---


def _probe(world: World, tw: Twinning | None, reader: str, kind: str) -> list[Call]:
    ask = tw.ask if tw else (lambda t: t)
    if kind == "lake":
        return lake_calls(world, reader, sync_world_lake(world))
    if kind == "webhook":
        return webhook_calls(world, reader, webhook_bodies(world))
    url = {
        "feed-card-group": "/feed",
        "transmittal-line": f"/projects/P123/transmittals/{world.hidden.numbers['transmittal']}",
    }[kind]
    client = world.h.client_for(None)
    headers = {"Authorization": f"Bearer {world.tokens[reader]}"}
    started = time.perf_counter()
    params = {"scope": "project:P123"}
    if kind == "feed-card-group":
        params |= {"item_type": "card", "limit": "200"}
    response = client.get(ask(url), params=params, headers=headers)
    return [
        Call(
            "api",
            f"GET {url}",
            reader,
            f"{response.status_code}\n{response.text}",
            time.perf_counter() - started,
        )
    ]


#: Leaks that were fixed: each is an ordinary case, not an xfail. (Its ``twin_channels.LEAKS`` entry
#: and mask stay until that module's owner removes them; the case reads the bodies itself, so the
#: mask cannot hide a regression, and the other leaks of the webhook channel do not matter here.)
FIXED = {"webhook-target"}


def _constraint_bodies(bodies: list[str]) -> list[str]:
    return [b for b in bodies if json.loads(b)["type"].startswith("tl.core.Constraint.Raised")]


@pytest.mark.parametrize("name", sorted(FIXED))
def test_a_fixed_leak_shows_no_difference(name: str, adapter: Any, twin_cache: TwinCache) -> None:
    """P2-WHR-S1: a constraint raised on a hidden target (a ``PAYLOAD_REFS`` field) reads the same
    in every webhook mode whether the target is hidden (world A) or never existed (B): the
    target fields are null in both, and the id of the target is not in the body."""
    a, b, _, _ = _worlds(LEAKS[name].group, adapter, twin_cache)
    hooks = {"A": webhook_bodies(a), "B": webhook_bodies(b)}
    secret = a.hidden.ids["restricted"]
    for who in GROUPS[LEAKS[name].group]:
        for mode in ("delta", "full"):
            left = _constraint_bodies(hooks["A"][(who, mode)])
            right = _constraint_bodies(hooks["B"][(who, mode)])
            assert left, (who, mode)
            assert secret not in "".join(left), (who, mode)
            details = [json.loads(x)["data"]["detail"] for x in left]
            assert all(d["target_id"] is None and d["target_kind"] is None for d in details)
            twin = [json.loads(x)["data"]["detail"] for x in right]
            assert [sorted(d) for d in details] == [sorted(d) for d in twin], (who, mode)
            assert all(d["target_id"] is None for d in twin), (who, mode)


@pytest.mark.parametrize(
    "name",
    [
        pytest.param(n, marks=pytest.mark.xfail(strict=True, reason=v.reason))
        for n, v in LEAKS.items()
        if n not in FIXED
    ],
)
def test_known_leak(name: str, adapter: Any, twin_cache: TwinCache) -> None:
    a, b, _, tw = _worlds(LEAKS[name].group, adapter, twin_cache)
    kind = {"dedup-flag": "lake", "webhook-target": "webhook"}.get(name, name)
    who = GROUPS[LEAKS[name].group][0]
    failures, _ = diff(_probe(a, None, who, kind), _probe(b, tw, who, kind), tw)
    assert not failures, "\n".join(map(str, failures))


# --- the allow-list is as narrow as its reasons ---

_EVENT = '{"event_type":"Transmittal.Defined","seq":7}'


def _failure(channel: str, route: str, a: str, b: str) -> Failure:
    return Failure(channel, route, "bob", a, b)


def test_a_leak_explains_only_its_own_unit_on_its_own_calls() -> None:
    route = "GET /events {'scope': 'project:P123'}"
    base = '200 {}\n{"rows":[{"seq":6}%s],"total":1}'
    a, b = base % "", base % ("," + _EVENT)
    assert explained_by(_failure("api", route, a, b)) == {"transmittal-line"}
    # another difference on the same call is not the leak's
    assert not explained_by(_failure("api", route, a, b.replace('"total":1', '"total":2')))
    assert not explained_by(_failure("api", route, a.replace('"seq":6', '"seq":5'), b))
    # the same marker on a call the leak does not name
    assert not explained_by(_failure("api", "GET /records/x/tags {}", a, b))
    assert not explained_by(_failure("mcp", route, a, b))


def test_a_mask_applies_only_to_the_calls_that_name_it() -> None:
    a, b = '{"link_total":3}', '{"link_total":2}'  # fixed: no leak explains it any more
    assert not explained_by(_failure("api", "GET /links/search {}", a, b))
    a, b = '{"deduplicated":true}', '{"deduplicated":false}'
    assert not explained_by(_failure("api", "GET /records/x {}", a, b))
    assert explained_by(_failure("api", "GET /events {}", a, b)) == {"dedup-flag"}


def test_a_numbering_counter_is_all_the_counter_mask_zeroes() -> None:
    allocated = '{"key":"K-1","pattern":"p","prefix":"K-","record_type":"t","sequence":%d}'
    assert mask("api", allocated % 5) == mask("api", allocated % 9)
    other = '{"code":"x","sequence":%d}'
    assert mask("api", other % 1) != mask("api", other % 2)


def test_the_lake_masks_the_chain_hashes_and_not_a_content_hash() -> None:
    h = "a" * 64
    cols = ["seq", "event_type", "scope", "prev_hash", "hash", "sha256"]
    data = {"columns": cols, "rows": [[1, "Internal.Redacted", "company", h, h, h]]}
    mask_chain_columns(data)
    assert data["rows"] == [[1, "Internal.Redacted", "SCOPE", "HASH", "HASH", h]]
    data = {"columns": cols, "rows": [[1, "Record.Created", "company", h, h, h]]}
    mask_chain_columns(data)
    assert data["rows"][0][2] == "company"


# --- the one difference the owner knows ---


def test_the_key_oracle_on_create_is_the_known_limit(new_db: object, tmp_path: Path) -> None:
    """Creating a record under the key of a hidden one answers 409 where no such record answers 201:
    known, accepted limit (a key is unique, so the refusal tells). The walk covers GET routes only;
    this keeps the limit named, and fails the day it is closed so the entry can go."""
    a, b, _, tw = _build_pair("bob+bot", new_db, tmp_path)  # this test writes: its own pair
    try:
        statuses: list[int] = []
        for world, key in (
            (a, a.hidden.numbers["restricted"]),
            (b, tw.ask(a.hidden.numbers["restricted"])),
        ):
            client = world.h.client_for(None)
            made = client.post(
                "/commands/CreateRecord",
                json={
                    "scope": "project:P123",
                    "record_type": "core.Record",
                    "title": "x",
                    "key": key,
                },
                headers={"Authorization": f"Bearer {world.tokens['bob']}"},
            )
            statuses.append(made.status_code)
        print("key oracle on create (A, B):", statuses)
        assert statuses[0] == 409 and statuses[1] in (200, 201)
    finally:
        a.close()
        b.close()
