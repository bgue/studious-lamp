# P2-MOD2-T02a — `ClientInterface.locations` on the embedded client, the HTTP client and the fake

Status: ready (r5; S7 merged d6231f1a6; the web mirror is T02b, a disjoint ticket)
Tier: haiku
kind: ticket
review: full
Labels: tui, api, tests
Depends on: S7 (merged)
Branch: `p2/mod2-t02a-clients`
Approver: none (no route, word, setting or allow line is added; a read method over an existing route)

## Goal
The terminal's one client interface can ask where a record sits: `client.locations(record_id, ...)` answers `LocationsBody` (the S7 body) through the embedded client (calls the one shared `read_locations`, D24), through `ApiClient` over HTTP (`RemoteClient` passes it through), and through `FakeClient`. T08 (TUI section) reads it next.

## Brief references (pasted, abridged)
- S7 (`docs/reports/P2-MOD2/S7.md`): `tl_api.routes.locations.read_locations(uow, principal, record_id, kinds, limit, cursor) -> LocationsBody` holds the order: record under the viewer (hidden = missing: `RecordNotFoundError("no record '<id>'")`), then the word `models.view` on the record's project (`ForbiddenError`), then `locations_for`. Bodies: `OpenLinkBody(kind, url)`, `LocationHitBody(kind, fragment, label, confidence, matched_on, notice, open)`, `LocationsBody(hits, next_cursor, index_as_of, offered)`; no total, count or has_more. Route `GET /records/{record_id}/locations?kinds=&limit=&cursor=` (limit 1 to 50, default 20). Errors on the wire: 404 `record_not_found`, 403 `forbidden`, 400 `bad_cursor` (`BadCursor`), 503 `locator_unavailable` with `Retry-After` (`LocatorUnavailable`).
- D30: the embedded client has an actor, not a `Principal`. It builds one that gives back the same holder: `holder = holder_for_actor(uow.conn(), self.actor)`; `Principal(actor=holder.actor, account_id=holder.account_id or "", kind=holder.kind, roles=list(holder.account_roles), via="dev_token")`. `holder_for_principal` of it equals `holder` (an empty id is "no live account" exactly as `None` is: `module_roles._account_is_live`). A holder whose kind is not `person` or `sim` raises `ForbiddenError` (the embedded client is a person's; an agent actor is refused at construction already). No other access logic is written here.
- D31: a rebuilt `LocatorUnavailable` carries 30 s, not the header's value (S7 open question 4). Nothing is changed for it here.

## Interfaces (verbatim from repo)
```python
# tl_tui/client.py, class ClientInterface (Protocol): add, near get_record_by_id
    def locations(
        self,
        record_id: str,
        *,
        kinds: Sequence[Literal["model", "drawing"]] | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> LocationsBody:
        """Where a record sits: the places the viewer may read, one page (no total)."""
        ...
# tl_api/client/records.py, class RecordsApi: same parameters, same defaults, same names (the test
#   test_every_interface_method_is_served_with_its_signature compares them):
#   data = self._get_json(f"/records/{quote(record_id)}/locations", {"kinds": list(kinds) if kinds else None, "limit": limit, "cursor": cursor})
#   return self._model(LocationsBody, data)
# tl_api.routes.locations: LocationsBody, read_locations, CURSOR_MAX; tl_core.auth.module_roles: holder_for_actor
```
Follow the placement of the nearest existing method for imports (see `get_requisition` in `embedded.py` and `client/requisitions.py` for how the route models are imported).

## Build
1. `client.py`: the Protocol method above (import `LocationsBody` the way the requisition bodies are imported).
2. `embedded.py`: a module function `_principal_for(conn, actor) -> Principal` (D30, the formula above; raises `ForbiddenError` for a kind other than person or sim) and `EmbeddedClient.locations(...)`: `with self._uow(True) as uow:` `principal = _principal_for(uow.conn(), self.actor)`, `return read_locations(uow, principal, record_id, tuple(kinds or ()), limit, cursor)`. Errors propagate unchanged. Do not copy the order of checks.
3. `tl_api/client/records.py`: the HTTP method above.
4. `tl_testkit/tui/fakes.py`: `FakeClient.locations(...)` appends `"locations"` to `self.calls`; `FakeClient.load_locations(record_id, body: LocationsBody)` stores a body; `FakeClient.hide_locations(record_id)` makes a record read as missing. An unknown or hidden record raises `RecordNotFoundError(f"no record {record_id!r}")`; a record with nothing loaded answers `LocationsBody(hits=[], next_cursor=None, index_as_of=None, offered=False)`. The fake filters by `kinds` and clamps nothing else.
5. Tests: one new file `packages/tl-tui/tests/test_locations_client.py`.

## Tests to add (`test_locations_client.py`, sqlite; the HTTP and embedded halves share one ledger)
- the principal round trip: for a real account (`ada` admin, `uma` user in the S7 rig) and for a dev actor with no account, `holder_for_principal(<built principal>) == holder_for_actor(conn, actor)` (copy the build into the test through the client, not a second copy of the formula: call a small private helper in `embedded.py` named `_principal_for(conn, actor)` that both the method and the test use);
- on the ledger of `packages/tl-api/tests/test_api_locations.py` (rig, lines 100 to 215: copy the few lines you need; `TL_LOCATOR=xref`): `EmbeddedClient.locations(record)` for `uma` equals `ApiClient.locations(record)` for `uma` field for field (use `harness.api()`); a hidden record and an unknown id raise the same `RecordNotFoundError` text; a person without `models.view` gets `ForbiddenError` from both;
- `RemoteClient(harness.api()).locations` is served (the existing signature test covers the match: run it);
- `FakeClient`: loaded body returned, `kinds` filter, hidden and unknown raise one error, `calls` records it.

## Context (read these, nothing else)
- `packages/tl-api/src/tl_api/routes/locations.py` (all), `packages/tl-tui/src/tl_tui/embedded.py` (lines 392 to 440, 2610 to 2635, 2700 to 2720), `packages/tl-api/src/tl_api/client/requisitions.py` (lines 1 to 40), `packages/tl-api/tests/test_api_locations.py` (lines 1 to 215), `packages/tl-tui/tests/test_remote_client.py` (lines 20 to 55)
may explore: none

## Allowed paths
- `packages/tl-tui/src/tl_tui/client.py`, `packages/tl-tui/src/tl_tui/embedded.py`
- `packages/tl-api/src/tl_api/client/records.py`
- `packages/tl-testkit/src/tl_testkit/tui/fakes.py`
- `packages/tl-tui/tests/test_locations_client.py` (create)
- `docs/reports/P2-MOD2/T02a.md` (create)
Not allowed: `tl_api/routes/*`, `errors.py`, `openapi.json`, `reads.py` (T02b), any auth or module code, any pin or snapshot (none moves; if one does, stop).

## Acceptance
```
just check
just gate packages/tl-tui/tests/test_locations_client.py packages/tl-tui/tests/test_remote_client.py packages/tl-tui/tests/test_embedded_client.py packages/tl-tui/tests/test_fakes_requisitions.py
```
Expected: clean; `gate: PASS`. Run each once and paste the last lines. Do not run a wider gate.

## Report requirements
Deviations first; diff stat; the round-trip test result; one mutation line: build the principal with `account_id=holder.account_id or "x"` and the round-trip test fails.

## Escalation triggers
Stop and report *Blocked* if: the principal cannot reproduce the holder (say which field differs); a change to `read_locations` or any route file is needed; the signature test finds a difference you cannot remove in the three files; `FakeClient` cannot satisfy `ClientInterface` without a file outside Allowed paths.

## Blocked
(implementer writes here)

## Decision
r5 supervisor: T02 of the plan is split in two by checklist 4 (the clients and the web mirror are 7 files together). The mirror needs no `ClientInterface` change, so T02b is disjoint. The HTTP method sits in `records.py` (no new file, no mixin line). D30 builds the principal from the holder so the embedded client and the route agree on who asks; the reviewer checks the round-trip test, not the formula.
