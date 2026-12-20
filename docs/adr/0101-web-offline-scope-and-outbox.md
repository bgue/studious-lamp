# ADR-0101 — Web offline scope: a shell and an outbox, never cached pages

Status: proposed
Date: 2026-12-20
Deciders: web design session (drafts); the owner decides (device storage, delivery route as sync-class code)
Brief sections: §22; ADR-0031 (decisions 9 to 17), ADR-0030 decision 9, ADR-0016

## Context
ADR-0031 puts store and forward in the web client as a service worker whose scope is `/web/forms/` first and `/web/q/`
in a second slice, and defers it to Phase 3. The owner agreed on 2026-12-11 to a phone outbox for append-only facts
this year, not replica sync. The web increment (row 7) needs the rule for what a phone may keep, for every page it adds.

## Decision
1. **A new service worker, scope `/web/`, for the shell only**: the tree has none today (ADR-0031 only planned one at
   `/web/forms/`). The script is served from `/web/sw.js` so the path sets the scope; it caches an allow-list of shell
   files (script, style, the vendored renderer, an offline page) and the install manifest. The CSP of `/web` answers
   gains `worker-src 'self'` and `manifest-src 'self'`; the script and the manifest are `no-store`; the cache name is
   versioned and wiped on activate. A page answer is never cached; every `/web` answer keeps `Cache-Control: no-store`.
2. **A "my day" read** while online stores, per account: open assignments, today's inspections, published templates and
   bindings, and, for lowest-class non-permit records, a last-known status stamped "As of <time>. Not live." and dropped
   after `forms.offline_status_max_hours`. Permit, isolation and gas status is never included (ADR-0031 d15).
3. **The queueable set is a data table in the web client checked in a test against `capture_allowed(type, command,
   node="device")`**: `SubmitForm`, `SaveFormDraft`, `RecordInspectionResult`, `RaiseRequisition`, `SuspendPermit`, and a gas
   reading that computes as a fail. Punch is not in the first set: P2-QUAL replaces `PunchItem` with `quality.Issue`,
   and its command is one more table row once QUAL is merged. A controller act is never queued.
4. **One delivery route**, `POST /forms/deliveries` in `tl_mod_forms`, wraps command dispatch with the item's
   `Idempotency-Key`, the 72-hour window and the refusal order of ADR-0031 d11. A refused item stays on the device with
   the server's reason.
5. **Storage is keyed by account and wiped at sign-out**; delivery needs a live session; no page or answer text outside
   the queue and the "my day" payload is stored.

## Consequences
- Contracts changed: one API route in `tl_mod_forms` (no schema, event or word), a new service worker, static script and
  manifest in `tl-web`, the CSP of `/web` answers, ADR-0031's scope line (amended here).
- Tickets re-issued: P2-WEB-C (C-S1 to C-S4); the forms store-and-forward plan (P2-FORMS-SF) folds into it.
- Gates affected: sync-class code and device storage reviews, human gates at C-S1 and C-S2.

## Alternatives considered
| Option | Why not |
|---|---|
| Cache pages for offline reading | Record text and permit status on a lost phone; stale status read as live |
| Full replica sync now | Needs a local segment, merge policies and a second node kind (ADR-0031 alternatives) |
| A native app first | The same routes serve it later; a web client reaches every crew phone today |
