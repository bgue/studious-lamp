# P2-FIELD-S3: the notifier: fixed templates, classes, caps, quiet hours, safety fan-out, feed fallback, meters

Status: ready to stack (r1b; r3 2026-12-19 folds the S2a review notes F2, F3; stacks on S2b; dispatched in W3 beside S6a; T05, T08 merged first)
kind: piece
tier: builder
review: full
Labels: core, security (content rule), spend
Depends on: S1, S2a, S2b; T05 (`tl_core/channels/resolver.py`: `resolve_assignee`, `AccountRef`) and T08 (`tl_core/channels/limits.py`: `segments`, `cap_state`, `allows`, `alert_crossed`, `window_open`, `parse_quiet_hours`, `in_quiet`, `quiet_end`, `parse_price`, `DEFAULT_QUIET`, `LimitsError`) merged or stacked.
Branch: `p2/field-s3-notifier`
Worktree: `/home/user/wt/field-s3`
Approver: owner (APPROVALS id `P2-FIELD-S3`, gate G3): template set against the content rule, feed policy rows, caps and meter values, spend.

## Goal
A punch item raised for a resolved, bound, opted-in assignee puts one fixed-template line on that person's preferred kind (SMS or chat direct), within the per-person and per-record caps and outside quiet hours; the same notice is always in the web feed; an opt-out, a cap, quiet hours, an unbound recipient, a failed send, the kill switch or a hard stop sends nothing and says why in the feed. A safety notice fans out to every recipient on their own route. Every send is metered in units and checked against the volume and spend caps; non-safety sends stop at the cap and fall back to the feed. The clock is injected.

## Brief references (pasted, abridged; ADR-0038 d1 to d12; ADR-0035 d7, d10, d14; ADR-0037 d13, d16; README D7, D13, D14)
- Templates: a closed set in core, filled with record key, record kind word and link only; nothing above `internal`; no agent path to the notifier. Example `Throughline: punch item PI-311 needs you. https://tl.example/r/PI-311`. English only, keyed by language (D11). One opt-out line naming `START`; one `HELP` line; the fixed `unknown_key` line (S4 uses it).
- Classes: `safety` (sent to every recipient not opted out, no quiet hours, exempt from the spend and volume stops, own higher daily cap), `blocking` (within caps, outside quiet hours), `fyi` (web feed only). Caps per channel kind (`sms`, `chat_direct`): `per_person_per_day`, one `blocking` notice per record per person per `record_window_minutes`; extras to the feed. A non-safety notice goes to one route, the preferred active kind (default chat direct, then SMS); safety to every active kind.
- Quiet hours per project and kind, project local zone; blocking notices held are sent at the end within the cap.
- Safety fan-out (d9): each recipient judged alone; one route recorded per recipient (`sms`, `chat` or `feed_only` with reason `opted_out`, `no_binding`, `safety_cap`, `send_failed`); the feed entry is created in the same transaction as the act; when an `issued_by` party or every `permits.suspend` holder is feed-only, the project admins get a feed alert naming the role and reason. README D13 defines the parties.
- Rate limits are data: `RateLimited(retry_after)` waits on the injected clock and retries within the budget, not a failure; `Blocked` is an opt-out reason `blocked`; a final failure goes to the feed. Kill switch `channel.kill_switch` read per batch beside `integration.kill_switch`.
- Metering (T08 `segments`): a segment is 160 characters, or 70 when the text has a character outside the basic SMS alphabet; chat is one unit per message; both counted per project per month in `ch_meter`; cap hard stop for non-safety; alert at 80 percent to project admins; price per unit 0 on the fakes.

## Built facts (tree `5bfa60ed5`; ls before use)
- Worker pattern: `packages/tl-core/src/tl_core/integration/rules/engine.py` `RulesWorker` (`run_once`, `read_outbox(conn, cursor, limit)`, a cursor row, `clock` injected); the notifier is a `NoticeWorker` of the same shape with `ch_cursor` (S2a). Kill switch `tl_core/integration/killswitch.py` `kill_switch_on`. Action jobs and egress: `tl_core/integration/actions/`; the fakes need no egress.
- Source event: `PunchItem.Raised` (stream `quality.PunchItem`, payload `record_id`, `assignee` free text, `area`, `raised_by`; `schema/modules/quality/events.yaml` line 28). A free-text assignee goes through the resolver (T5, ADR-0036 d8).
- `POLICY_EVENT_TYPES` rows for any new card kind; web feed entries are made through the feed module (`tl_core/feed/`), read its card builders before writing one.
- Channel tables and settings: S2a. Opt-out and bindings: S2b `apply_opt_out`, `own_bindings`. Adapters: S1 types and `load_channels(allow_fakes=True)`.

## Design fixed by the supervisor
Package `tl_core/channels/notify/` (`templates.py`, `classes.py`, `caps.py`, `worker.py`, `fanout.py`, `sources.py`, `meter.py`) and `tl_core/channels/service.py` (`send_notice(...)`). `sources.py` is the closed table (D7), first row `PunchItem.Raised`. `NoticeWorker.run_once(clock)` reads after its cursor under the kill switch, resolves recipients, checks caps and quiet hours with the T8 functions, writes `ch_notice` and `Channel.MessageSent` (ids only, D4), sends through the adapter of the binding's kind, and always writes the feed entry. `fanout.safety(conn, permit_ids, actor, clock)` is called by S6b. The budget hook `allow(kind, class, units)` reads `cap_state` over `ch_meter`. **S2a review notes (r3, binding):**
- F2 json settings on read: `channel.quiet_hours` and `channel.spend.price_per_unit` are `json` values an admin can set badly. The notifier reads each through `parse_quiet_hours(value, kind)` and `parse_price(value, adapter)` on every batch; a `LimitsError` falls back safely and never stops the batch: quiet hours to `DEFAULT_QUIET` (held, not off: the safer side for a person at night), price to 0; one line to the log with the setting key and no value, and one admin-visible feed line per project per day. A test sets each to garbage (a list, a string, a bad time, an extra key, a negative price) and checks the fallback, that a `blocking` notice is held at 22:00, and that a send is metered at price 0.
- F3 no generic exposure: `channel.Binding` is a record only for the stream (`Record.Created`). The notifier adds no feed card, list row or search entry for a binding; a test that the feed cards and the generic record list, search and feed read no `channel.Binding` and no binding id (exclude by type in the surface if one does, in `feed/cards.py` rows only; any other file is Blocked, name it). The walk rows stay written, not run.
- Meter units come from `segments(body, kind)` (T08), not from the adapter receipt: the fake SMS counts ASCII against non-ASCII on its own, so an accented letter can differ; a test pins the core count.
Decision envelope: D? the retry budget and backoff of a send, default 3 tries; D? whether a cap overflow notice is one feed line per window, default one.

## Context (at most 10)
`integration/rules/engine.py` (400 to 470); `integration/killswitch.py`; `tl_core/feed/cards.py` (55 to 130); S2a and S2b reports; `docs/adr/0038` d1 to d12 (pasted above); `docs/adr/0037` d13, d16 (pasted); T5 and T8 files.

## Allowed paths
`packages/tl-core/src/tl_core/channels/notify/**`, `tl_core/channels/service.py`; `packages/tl-core/src/tl_core/feed/cards.py` (rows only); tests `packages/tl-core/tests/test_channels_notify_*.py` (top level); `docs/reports/P2-FIELD/S3.md`. Not allowed: `confidentiality.py`, `SUBJECT_LINKS`, schema, settings values (S2a owns them), any module.

## Pins
`just pins` only if a row moves; `tests/tools/test_no_sqlite_imports.py` (core files import no sqlite: SQL goes through the existing connection helpers); the feed walk once if a card kind is added; `dev/tests/test_gate_coverage.py`.

## Tests to add
Template set: every template holds only key, kind, link (a property test over random record titles, places, names: none appears). Routing: preferred kind, one route for non-safety, every kind for safety; opted-out gets nothing (safety included) and a feed entry; unbound, no-match resolver: feed only. Caps: the 7th of a day and a second in the window go to the feed. Quiet hours with the injected clock: 22:00 held, sent 06:00; safety at 02:00 sent; DST day. Fan-out: per-recipient routes; admin alert when the `issued_by` party is feed-only; the feed entry in the same transaction. Failures: send failure after the budget, rate limit waits then sends, `Blocked` opts out. Kill switch per batch. Meters: units, 80 percent alert once, hard stop for non-safety, safety exempt but counted. Injected clock only (a test that sets none fails on a wall-clock read). Hidden: a recipient who cannot read the record gets nothing and no feed card. Walk rows `::notice`, `::feed`, `::events` written, not run. r3: the F2 garbage-setting tests and the F3 no-binding-card test (notes above).

## Mutation cap
Sentinel (a template includes the record title) plus at most 5: opt-out skipped for safety; quiet hours ignore safety exemption inverted; cap off by one; kill switch read once at start; hard stop applied to safety.

## Gate
`just check`, then once `just gate packages/tl-core/tests/test_channels_notify_*.py tests/tools/test_no_sqlite_imports.py dev/tests/test_gate_coverage.py` (names pinned, created by this piece) and `just gate-pg packages/tl-core/tests/test_channels_notify_*.py`; the feed walk if a card kind is added.

## Report / Escalation
As S2a. Blocked if: the worker needs a ledger hook the outbox lacks; a template needs a record title; a `SUBJECT_LINKS` row seems needed; the meter needs a schema change (S2a owns tables); two failed gates.

## r4 continuation (2026-12-19; binding; the builder's checkpoint report is `docs/reports/P2-FIELD/S3.md` on the branch)
The builder stopped at about 2,590 diff lines (1,380 source, 1,185 tests) with the code green on SQLite and nothing gated. Rulings:
1. **No split.** S3a and S3b stay one piece and one review (the S2b precedent: the owner accepted about 2,900 lines). Size is shown to the owner at G3, owner review pending. The reviewer may read the diff in the order S3a then S3b.
2. **What is left (the whole of the continuation, no new feature):** `just check`; the gate below once; `just gate-pg` on the notify tests; the sentinel and the 5 mutants (the report lists them); confirm the walk rows `::notice`, `::feed`, `::events` are in `tests/confidentiality/test_field_walk.py` (commit `69cd6a1dc` says they are; report item 7 says not: reconcile in the final report); the report brought to 60 lines; PERMISSION DELTA (none expected). A builder that is still alive does this itself; otherwise the orchestrator starts a continuation builder on the branch.
3. **The four open questions, answered:** project zone: the default `America/Toronto` stands, a project-zone setting is a DEFERRED row. Admin alerts reach every reader of the project feed (a post has no addressee): accepted for this slice, a role-addressed item is a DEFERRED row, shown at G3 (the alert text holds role, reason and actor text only; the content test pins it). Safety fan-out sends one notice per permit per party: kept (each key stays addressable, the safety day cap is 20); T13 and S6b count it so. `ch_notice` has no reason column: kept, reasons live in the feed line and the returned `Route`.
4. **The seams other pieces read (frozen unless the review changes them):** `tl_core.channels.service` exports `NoticeEnv`, `NoticeRequest`, `Bound`, `send_notice`, `attempt`, `held_notices`, `release`; `notify.fanout.safety(uow, env, permit_ids, actor)`; `notify.templates.render` and ids `NOTICE_BLOCKING`, `NOTICE_SAFETY`, `OPTOUT_CONFIRM`, `HELP`, `UNKNOWN_KEY`. S4 adds `notify/reply.py` and S6b adds template rows; S5 may promote private names. A review fix that renames any of these is announced in the report so STATE can tell the other specs.
5. The send path is not reachable from a reply to an unknown number or about no record (`send_notice` is record-bound): that is S4's `reply.py`, not a change here.

## Blocked
(builder writes here)

## Decision
D7, D13, D14 (plan); D23 (r4, STATE).
