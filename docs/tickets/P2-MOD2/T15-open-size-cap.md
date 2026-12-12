# P2-MOD2-T15 — `viewer/open` leaves out a source the bytes route would refuse

Status: ready (r4; follow-up named by the orchestrator after S4: a token is issued for a file over `viewer.bytes_max_size`, then the bytes route answers 404)
Tier: haiku
kind: ticket
review: full
Labels: web, security
Depends on: S4 (merged)
Branch: `p2/mod2-t15-open-size-cap`
Approver: none (no new route, word or setting: it applies the existing `viewer.bytes_max_size` earlier)

## Goal
`POST /web/p/{project}/viewer/open` no longer hands the viewer a signed address that cannot be served. A stored file larger than `viewer.bytes_max_size` is left out of the packet before any token is issued; if no stored source is left, the answer is the one refusal. The bytes route stays as it is (it still refuses the same file at redemption).

## Brief references (pasted, abridged)
S4 report: bytes route 404s "a file over `viewer.bytes_max_size`"; `bytes_max_size(conn)` reads the setting (default 2147483648, bound 1 to 8589934592; out-of-range reads as the default). S3: `Resolved.stored_files: tuple[StoredFile(file_id, size)]`; `Resolved` is a frozen dataclass; `build_open_packet` checks the source count and the TTL BEFORE it calls `sign`, and raises `PacketError` when a stored model has no stored files; `viewer_open._open` turns `PacketError` into `refusal()`. Every refusal is one answer, byte for byte, whatever the cause (Sec1, Sec2).

## Interfaces (verbatim)
```python
# tl_web/viewer_open.py, in _open, after the resolver:
        resolved = resolve_fragment(uow, f"project:{project}", fragment, viewer=viewer_for(principal))
        if resolved is None:
            return refusal()
        conn = uow.conn()
        ttl = bytes_ttl(conn)
        base = public_base_url(conn) or (...)
        capabilities = ...
# tl_api.routes.viewer_bytes:  def bytes_max_size(conn: Connection) -> int
# tl_mod_models.resolve:       @dataclass(frozen=True) class StoredFile: file_id: str; size: int
```

## Build
1. `packages/tl-web/src/tl_web/viewer_open.py`: import `bytes_max_size` next to `bytes_ttl` and `dataclasses.replace`. Inside the same `with` block, after `conn = uow.conn()`: `cap = bytes_max_size(conn)`; `resolved = replace(resolved, stored_files=tuple(f for f in resolved.stored_files if f.size <= cap))`. Nothing else changes: an external model has no stored files and is unaffected; a stored model with no file left is refused by `build_open_packet` (`PacketError`), the existing path. A file of exactly the cap stays in (the bytes route refuses only `size > cap`).
2. `packages/tl-web/tests/test_viewer_open.py`: add (copy the setting write and reset of `test_the_ttl_row_sets_the_lifetime_and_the_address_is_read_at_use`, lines 216 to 236, for `viewer.bytes_max_size`):
   - cap at exactly the file's size: the packet is built and its source address is served by the bytes route with 200 (the cap is inclusive);
   - cap one byte under the file's size: the answer equals, byte for byte (status, headers that matter, body), the refusal of an unknown fragment, and NO token was issued (the log capture of `test_an_issue_is_logged_without_the_token` is the pattern: no `viewer open:` line);
   - an external model with the cap at 1 still hands its locator over unchanged.

## Context (read these, nothing else)
- `packages/tl-web/src/tl_web/viewer_open.py` (all), `packages/tl-web/tests/test_viewer_open.py` (lines 1 to 215, 279 to 290 and 501 to 523), `packages/tl-api/src/tl_api/routes/viewer_bytes.py` (lines 60 to 110, `bytes_max_size`), `packages/tl-modules/models/src/tl_mod_models/resolve.py` (lines 20 to 60)
may explore: none

## Allowed paths
- `packages/tl-web/src/tl_web/viewer_open.py`, `packages/tl-web/tests/test_viewer_open.py`
- `docs/reports/P2-MOD2/T15.md` (create)
Not allowed: `viewer_bytes.py`, `packet.py`, `resolve.py`, `platform.yaml`, any pin or snapshot (none moves).

## Acceptance
```
just check
just gate packages/tl-web/tests/test_viewer_open.py packages/tl-api/tests/test_viewer_bytes.py
```
Expected: clean; `gate: PASS`. Run each once and paste the last lines.

## Tests to add
The three tests of step 2. Report: deviations first, the diff stat (the source change is about 4 lines), one mutation line: drop the `replace` line and the "one byte under" test fails.

## Escalation triggers
Stop and report *Blocked* if: `replace` cannot be used on `Resolved` (say why); the refusal for a too-large model differs from the unknown-fragment refusal in any byte; a test needs a settings change outside `viewer.bytes_max_size`.

## Blocked
(implementer writes here)

## Decision
r4 supervisor: the file size comes from `list_files` at resolve time and the bytes route re-reads it at redemption, so a file that grows between the two is refused there, as before. The plain-http dev packet (`packet._url` accepts `https` only) is NOT fixed in product code: the demo sets `api.public_base_url` to an https address and rewrites it for curl (D22).
