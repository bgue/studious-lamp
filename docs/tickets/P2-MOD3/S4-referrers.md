# P2-MOD3 S4 (plan id M8) — the reverse read `referrers`: from a place in a model to the records that mention it (Sec12)

Status: ready (r1; dispatch after the plan check answer; independent of S1 and S3)
kind: piece
tier: builder
review: full
Labels: security
Depends on: P2-MOD2 merged (S1 `xref` columns, S2 contract and `visible_page` pattern, S3 `resolve`, S5 `xref_locator`)
Branch: `p2/mod3-s4-referrers`
Approver: human PR approval line (a confidentiality path: it lists records by a place); no core interface change.

## Goal
One function answers: given a model fragment, which records the reader can read say they sit there. It is the read behind the viewer's "navigate" message (the owner's navigation feature, off by default). It returns rows only once records carry `xref` values, which S1 and the create forms write.

## Brief references (pasted; ADR-0033 decision 9 "Reverse read" and Sec row S12, abridged)
"Input: one model fragment with `s`, or `e` of at most 20 ids. Steps: parse; refuse unless navigation is on for the reader; resolve document, revision and scope as the reader; read the rows of the six `xref` types whose promoted `kind` is `model` and `document_id` is that document (and `scope_id` that scope, when the fragment has no `e`) through the reader's class filter, newest first, at most 2 000; for `e`, parse each row's stored `fragment` and keep the rows that share an id. The revision is not compared: a GlobalId names the same element in every revision. Answer: at most 50 rows (type, number, title, location text, a link the server builds) and a 'More' cursor; no total. No row, a hidden model and a missing one give one text, 'No records you can see mention this place.'; a refusal gives the text of decision 1. When the cap is reached, counted after the filter, the list says 'Only the newest 2 000 records on this model were searched.'" S12: "the reverse read is in the five-reader walk and the twin test; hidden records absent, no total; nothing about the answer reaches the viewer but the fixed text; no text from the viewer in the list."

## Built facts (tree `aa5c5dd2f`)
- The six types are `XREF_TYPES` in `xref_locator.py` (three requisitions, `quality.PunchItem`, `correspondence.TechnicalItem`, `quality.Inspection`); promoted columns on `cur_core_record` are `pset__xref__<field>` and may not exist until a record carries an `xref` (`xref_locator._row` shows the check through `table_columns`; copy that guard: no column means no rows, the one text).
- Class filter for raw selects: `tl_core.confidentiality.not_hidden`, `not_hidden_each`, `visible_rows`, `hidden_sql` (read how `visible_page` and `views.py` use them; never a raw class column). `navigation_visible(conn, project, person)` is in `tl_core/viewer/pane.py`; an agent has no person, so navigation is off for an agent and the refusal is the same fixed text.
- A bad or forged cursor must not be told from an end of list by timing or text beyond the one 400 `bad_cursor` the contract already has (`BadCursor`, `tl_core/locators/contract.py`).
- Open rule from the P2-MOD2 review (F2, DEFERRED): a cursor must be keyed (HMAC, label-derived key) before any cursor-emitting read ships. `tl_core/viewer/bytes_token.py` has `derive_key(web_secret)` with a fixed label for the bytes token; this piece needs its OWN label (`b"referrers-cursor-v1"`), and the key is a PARAMETER of the function (the route and the web mirror, M9a and M9b, pass it).

## Design fixed by the supervisor (change only by *Blocked*)
- New file `tl_mod_models/referrers.py`: `referrers(uow, viewer, project, person, fragment_text, *, cursor, key, limit=50) -> ReferrersAnswer`. `ReferrersAnswer` is a frozen dataclass (no `slots`, as `locations.py`): `rows: tuple[ReferrerRow, ...]`, `next_cursor: str | None`, `message: str | None`, `refused: bool`. `ReferrerRow = {record_id, type, number, title, location_text, link}`; `link` is the server-built path of the record page; `title` and `location_text` are cleaned one-line texts as `resolve.clean_label` does.
- Texts are constants in `names.py` or a new `referrers_text.py` (S12: the viewer gets nothing but a fixed text): NONE `"No records you can see mention this place."`, CAPPED `"Only the newest 2 000 records on this model were searched."`, plus the refusal text of decision 1 (`REFUSAL_TEXT`). A refusal (unparseable, not a model fragment, `e` over 20 ids, no `s` and no `e`, navigation off for the reader) and a hidden or missing model are ONE answer: `refused=True` with the refusal text. "No row" is `refused=False` with NONE and no cursor. The two differ only in a flag the caller turns into a status, not in an observable difference between hidden and missing.
- Order: syntax first, then navigation, then resolve as the reader (`resolve_fragment`), then the read. Syntax before navigation is fine because syntax tells nothing about the data.
- Read: one SQL per record type of the six (or one with `IN`) over the promoted columns, `ORDER BY` creation time descending then id, scan at most 2 000 raw rows AFTER the class filter, then for `e` parse each row's stored fragment (`psets_json` or the column) with `parse_fragment` and keep a row when its element ids intersect the fragment's. A row whose stored fragment is unparseable or is not for the same document is dropped, never an error. `scope_id` filter applies only when the fragment has no `e`.
- Cursor: position = `(created, id)` of the last row returned, packed with the 4 bytes of `limit`-independent state and a MAC under `key` over `(project, document_id, canonical fragment, position)`; a cursor from another project, document, fragment or reader (include the viewer's clearance word in the MAC) is `BadCursor`. Constant-time compare. No cursor on an empty page (as `visible_page`: F1).
- The cap flag: when 2 000 post-filter rows were read and rows remain, `message = CAPPED` and the cursor is `None` (no continuing past the cap).
- Rows are read ONE query per type with the filter before LIMIT and before any count; no total, no count, no id gap, no `has_more` other than `next_cursor`.

## What to build
`referrers.py`, its constants, tests, report. Nothing else (the route is T9a, the web mirror T9b, the client method rides T9a).

## Context (read these, nothing else; at most 10)
ADR-0033 lines 432 to 458 and the S12 row; `tl_mod_models/{xref_locator.py, resolve.py, locations.py, views.py, names.py}`; `tl_core/locators/visible.py` (cursor and filter pattern; its cursor is the unkeyed form NOT to copy); `tl_core/viewer/bytes_token.py` (key derivation pattern); `tl_core/viewer/pane.py` (`navigation_visible`).

## Allowed paths
`packages/tl-modules/models/src/tl_mod_models/{referrers.py, names.py}`; `packages/tl-modules/models/tests/test_referrers.py` (create); `docs/reports/P2-MOD3/S4.md` (create). Not allowed: `confidentiality.py`, `tl_core/**`, `locators/**`, any route, client or web file, `pyproject.toml`.

## Tests to add
- Hits by `s` alone, by `e` sharing one of several ids, by `e` with a different revision pinned in the stored fragment (still a hit: GlobalIds are revision-free), across all six types (parametrise).
- Five readers (user, controller, agent, admin, system) with navigation on and off, a hidden record among visible ones (absent, no count change, no cursor gap), a restricted model (one refusal), a missing model id (equal refusal: class, text, flag, and read count before the filter).
- Twin: a model with no referring records and a model with only hidden referring records give equal answers.
- Bounds: 21 element ids refuses; 2 001 matching rows: the CAPPED text, 50 rows, no cursor; exactly 50 rows with more behind: a cursor; 3 pages walk to the end with no duplicate and no gap.
- Cursor: a cursor for another document, fragment or project, a truncated one, a flipped bit, and one made with another key are `BadCursor`; an empty page carries none.
- No `xref` column yet (a fresh schema with no record carrying it): NONE, no error.
- Hostile stored text: a title with a bidi control, a newline or markup is cleaned one line and never reaches the viewer (assert the answer type holds only the fixed texts as message).

## Mutation cap
Sentinel (drop the class filter: the hidden-record test fails) plus at most 5, 3 lines: (1) filter after LIMIT; (2) hidden model answers a different text than missing; (3) cursor MAC not including the fragment; (4) `e` match compares revisions; (5) navigation check skipped for an agent.

## Gate
`just check`, then once: `just gate packages/tl-modules/models/tests/test_referrers.py packages/tl-modules/models/tests/test_xref_locator.py`, and `just gate-pg packages/tl-modules/models/tests/test_referrers.py`. Run what is named, once.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-MOD3/S4.md`; first line deviations or none. Name the built signature and the key label, the SQL read counts per path, the cap behaviour, three mutation lines, gate lines, candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: the promoted columns cannot be filtered through the class filter without a `confidentiality.py` change; the reverse read can tell a hidden model from a missing one by any value, flag or read count the caller sees; a second key source is needed; two failed gates.

## Blocked
(builder writes here)

## Decision
D7 (supervisor, r1): the cursor is keyed; the key is a parameter (the DEFERRED rule F2). D6: the reverse read is person-only; an agent reads navigation as off.
