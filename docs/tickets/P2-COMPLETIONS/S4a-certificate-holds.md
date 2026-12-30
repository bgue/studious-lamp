# S4a certificate holds: what stops `mc`, and the read of open category A items

kind: piece | review: full (security) | Branch: `p2/register-comp-s4a` | Depends on: S3 merged (`7ad10cb9b` or later) |
Stop: 260 production lines (docstrings, blanks and generated files not counted)
Gates: owner class G3 (a hold on a signature). Pending; do not record approval. S4 was split: this piece holds the
signature, S4b shows why. Plan: `README.md` "Re-plan r1". Contract: ADR-0090 d3, d5, d8, d9. Lines are at S3's
`7ad10cb9b`.

## Goal
A subsystem's sign step can be neither recorded, confirmed nor waived while its ITRs are not complete, a tag is replaced,
a category A item is open, or the recorded walkdown failed. One function computes it; S4b's table prints the same answer.

## Facts
- `TravelerSubject.blockers` (`tl_core/modules.py:146`) gets `(conn, subject ids)`, no viewer, one call for a list, and
  answers step keys only. `route/readiness.py:343` calls it for acts and reads; an error propagates.
- One answer stops all three acts: record (`handlers/step.py:151`, only while the step is `not_ready`), confirm
  (`confirm.py:229`), waive (`acts.py:113`), completion (`confirm.py:276`). Refusing is never held. The words are
  route's fixed `MSG_LINKED`; do not edit them (DEFERRED row in T3).
- A refused step opens a new attempt with no fact (`route/projectors/__init__.py:27`). A step in state `done` takes a second
  fact from another person (`step.py:156`).
- `live_step_states` (`route/subject_reads.py:79`) filters by the current viewer; a hidden traveler is left out. `itrs` already
  means the class's one ITR route of the same package for the member's class (`members.py:99` `_is_of`).
- A punch item is hidden with its `source_id`, an issue with its root `subject_id` (`quality/module.py:230`, `:241`).
  Neither has a class of its own. `RaisePunchItem` refuses a traveler as source, but a failed
  inspection of a traveler raises its items from the traveler (corrected after the review, F1); an issue
  raised on a tag's traveler has the tag as `subject_id` (`quality/handlers/issue.py` `root_of`).
- `quality.insp_rules.failed_questions(questions, answers)` (`:49`) names the failed answers; `quality.handlers.issue_shown.
  form_changed(conn, facts)` (`:78`) says whether a sheet was sent again, returned or voided after it was recorded.

## Viewer rule (settled)
Every read of `holds.py` runs inside `use_viewer(confidentiality.LOWEST)` and passes `viewer=LOWEST` where a function takes
one, whoever asks. So a reader, a recorder, a signer and an agent get one answer, and the answer never depends on what the
signer may see. No read of a module row goes round the filter, and no exception is asked for. A record it drops must HOLD:
- a dropped traveler: the member reads `due`, which holds;
- a dropped or unreadable member: hold when the number of live member links of the subsystem (a count over `cur_links` alone)
  differs from the members read. This also catches a link whose tag row is missing (`members.py:25` joins it);
- a dropped punch item or issue: `complete=False` below; a dropped sheet or template: hold.
What leaves `holds.py` about a dropped record is one flag, never an id, key, type or number (Q33). The two steps that meet a
dropped id (the link count; the ids given to `hidden_among`) follow `confidentiality.not_hidden_for` and `visible_rows`, which
do the same inside the filter and return nothing of it.

## `tl_mod_quality/api.py`: `open_category_a`
```python
@dataclass(frozen=True)
class OpenItem:      # id, key, kind ("punch" | "deficiency"), state
@dataclass(frozen=True)
class OpenItems:     # items: tuple[OpenItem, ...] (by key), complete: bool
def open_category_a(conn, record_ids: Sequence[str], *, link_source: str,
                    viewer: Viewer = LOWEST) -> dict[str, OpenItems]:  # an entry for every record id
```
- An item counts for record R when its `source_id` (punch) or `subject_id` (issue) is R, or a record with a live
  `belongs_to` link (status not `retracted`, source `link_source`) to R. A join on `cur_links`, never a list of members.
- Punch: `category='A'`, not voided, state `Open` (NULL status) or `Cleared`. Issue: `issue_type='deficiency'`,
  `category='A'`, `issue_status='Open'`, not voided. The scope of the item is the scope of R.
- Two statements for any number of ids (200 per batch), plus the filter's own. Select the matching ids, then
  `confidentiality.hidden_among(conn, ids, viewer)`: hidden ones are dropped and set `complete=False` for their record.
  Items are not capped here. Do not raise at 500 as `open_punch_for` does.

## `members.py`
- `members_of(conn, system_ids) -> dict[str, list[Member]]`: the present statement with `l.to_id IN :systems`, and the scope
  taken from the system's own record, not a parameter. `members()` becomes a call of it. Same filter, same order.
- `itr_routes(scope, *, strict=False)`: `strict` lets the `PackageError` of `members.py:75` out. Today an unreadable
  package makes its classes read `no_route`, which would pass.
- Split `plan_itrs` so one batched read serves many systems; keep its signature for `GenerateItrs`. `Planned` gains
  `traveler: SubjectTraveler | None` (today it drops the traveler and its `complete` flag).
- New state `no_class`: a tag with no class code and no live traveler, which reads `no_route` today. Q22 lets a class
  without an ITR pass, not a tag nobody has classed. `GenerateItrs` skips it as it skips `no_route`.

## `holds.py` (new)
```python
Check = (name, label, ok: bool, done: int | None, total: int | None, items: tuple[str, ...])
def checks_of(conn, system_ids) -> dict[str, tuple[Check, ...]]   # fixed order, below
def blockers(conn, system_ids) -> dict[str, set[str]]             # checks_of, turned into step keys
```
| name | label | Holds when |
|---|---|---|
| `readable` | Every tag and item can be checked | the count differs, `complete` is false, or a package in force cannot be read. Then every number is `None` and `items` empty in ALL checks |
| `tags` | Tags in the subsystem | no member |
| `current` | Tags replaced or deleted | any member `ended` (Q25) |
| `itrs` | ITRs complete | any member `due`, `other_route`, `ambiguous` or `no_class` (Q36); any `itrs` member not finished; no member in state `itrs` at all |
| `category_a` | Category A items open | any item of `open_category_a([system], link_source="module")` |
| `walkdown` | Walkdown has no failed answer | see below; with no walkdown yet it is ok |
- `no_route` does not hold and is not in the ITR totals (Q22). A member is finished when its traveler has `complete`, a route
  that resolves, at least one step, and every step `confirmed` or `waived`. `complete=False` is not finished. ITR total:
  members in `itrs`, `due`, `other_route`, `ambiguous`, `no_class`; done: the finished ones.
- `items`: tag numbers or item keys that hold, all of them (S4b cuts the list).
- Held keys: every included step of the subsystem's live traveler whose `RouteDef` step has `sign`; every included step when
  the route does not resolve. Not the literal `mc`: a later route version must not open by a new key. A system (`kind`
  `system`) and a subsystem with no live traveler give no entry.
- Walkdown (Q31): for each held step in state `done`, the newest fact of its current attempt
  (`route.handlers.common.facts_of`, `attempt_facts`). Hold when it names no sheet, when the sheet is hidden, when
  `form_changed(conn, [fact])`, or when `failed_questions` of the template's fields and the sheet's answers is not empty.
  So another person's new walkdown, or a refusal and a new attempt, clears it. Older facts do not count.
- Statements: fixed for one subsystem whatever its tags up to 200; for a list, fixed plus a few per subsystem whose step is
  `done`. `itr_routes` once per scope.
`traveler_subject.py`: `blockers=blockers`; the docstring says why it needs no viewer parameter. New dependency
`tl-mod-quality` (`quality` never imports completions).

## Tests, SQLite and Postgres (`completions_world`; extend `walkdown(..., value="yes")` and add `finish_itrs`)
- `mc` is refused with `MSG_LINKED` and writes nothing for record, confirm (recorded first, the hold made after) AND waive (a
  controller with the sign word), parametrised over: no member; `due`; `other_route`; `ambiguous`; `ended`; `no_class`; only a vessel; a
  finished traveler with `complete=False`; one
  ITR step recorded and not confirmed; a punch A on the subsystem, on a member; Cleared; a deficiency A on the subsystem, on a
  member, on the member's ITR traveler; an unreadable package.
- Not held: a vessel beside finished pumps; a punch B; a Verified or Void punch; a closed deficiency; an item on a tag of
  another subsystem or on a tag with only a manual link; a waived ITR step. Then record, confirm and `Complete`.
- Walkdown "no": confirm and waive refused, refuse allowed; a second person's "yes" clears it; refuse and record again clears
  it; a sheet voided or returned after recording holds.
- Hidden, with the REAL filter (a `ConfidentialSource` stood in for `engineering.Tag`, as
  `packages/tl-mcp/tests/test_issue_tools.py:128` does): a restricted member with everything finished holds for a plain
  user, a document controller and an admin alike, and no answer holds its number, key or a count. The same for a restricted
  sheet, and for an item whose subject row is missing. No test widens a viewer to get green.
- `test_sign_mc.py` signs an empty subsystem today: give it finished members; its assertions stay.
- Statements equal for 3 and 60 members, and for 1 and 5 subsystems with nothing recorded (`count_statements`).
- `open_category_a` in quality's tests: both ends of the join, two records at once, `complete`, the default viewer.
- One sentinel and at most 5 mutants: drop the link count test; count `other_route` as done; drop `Cleared`; ignore
  `complete`; use the oldest fact for the walkdown.

## Gate paths
`uv lock && uv sync --all-packages`; `just check`; `just gate packages/tl-modules/completions/tests
packages/tl-modules/quality/tests packages/tl-modules/route/tests tests/tools`; `just gate-pg` on completions and quality;
`just gate-changed`; `just pins`.

## Allowed paths
`packages/tl-modules/completions/**`, `packages/tl-modules/quality/src/tl_mod_quality/api.py`, one new test file in quality's
tests, `docs/modules/completions/**`, `docs/modules/quality/README.md`, `uv.lock`, generated output, pin files,
`docs/reports/P2-COMPLETIONS/S4a.md`. No edit of core, route or engineering, of quality's `_blockers` (Q24), of the model
or drawing viewers, or of `packages/tl-web/tests/test_web_imports.py`. Baselines and the permission snapshot are not yours.

## Stop
Past 260 lines; if a hold needs a route or core change; if a filtered-out record can be made to pass; or if a permission or
confidentiality question comes up that this spec does not answer.
