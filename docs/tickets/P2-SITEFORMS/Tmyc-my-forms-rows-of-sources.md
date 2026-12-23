# P2-SITEFORMS-Tmyc: my forms lists the due rows of every form source (legs b and c)

Status: ready (r4 2026-12-21; workflow W4; S3 merged; no schema, no new route)
Tier: haiku
Kind: ticket
Review: full (a confidentiality-adjacent read: the filter is the sources' own, the union must add nothing)
Labels: forms, read
Depends on: `p2/siteforms` head (S3 and S4 merged)
Branch: `p2/siteforms-tmyc`
Worktree: `/home/user/wt/sf-tmyc`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files: `my_forms.py`, `test_my_forms.py` (fixtures, first 60 lines), `tl_core/forms/registry.py` (pasted), `tl_core/forms/types.py` (`FormSource`, pasted), `tl_mod_permits/form_source.py` lines 388 to 450 (the producer, read only): 5 (yes). 2 interfaces exist (`load_form_sources`, `my_rows` on the permit source, `MyFormRow`): yes. 3 named tests with a stub source: yes. 4 about 120 lines, 2 files: yes. 5 no builder-table row: the viewer filter and the cap run inside each source (S3, reviewed); this ticket only merges rows: yes. 6 no schema, dependency or public-interface change: `MyFormRow.kind` keeps its three values (decision below), so the OpenAPI schema does not move: yes. 7 verifiable from the diff plus the commands: yes.

## Goal
`my_forms` returns, beside the distributions and drafts, one row for every record form due from the viewer that a registered form source reports through its optional method `my_rows(conn, viewer, now, scope) -> list[dict]` (D16). Today only the permit source has the method (rows `{record_id, key, stage, form_code, kind}`: a sign-on for an Active permit not yet signed this shift, a hand-back for a permit the viewer holds). The route and assign source (leg b) is the piece S8; it needs nothing more from `my_forms.py`.

Decisions (supervisor, r4):
1. The row kind is `step` for every row from a source (a record's evidence form due from the viewer: an assignment step, a permit stage). No new `kind` value: the response schema, the OpenAPI file and its baseline do not move.
2. `label` is the record key (`P200-PTW-0007`), `key` is the same, `form_code` is the source's, `due_time` is `None`. `links.web` is the row's own `web` value when the row carries one that is a string starting with `/web/` (S8's rows do: a step's evidence form is a general fill with a subject), else `/web/forms/for/<key>?project=<project>&stage=<stage>` (the stage part only when the row has a `stage`; the pages that open both are the piece S9, so the links are dead until S9 merges: say so in the report). Add one test for the row-carried `web` and one for a `web` that does not start with `/web/` (ignored, the default link is used). `links.message` is true when the newest Published template of `form_code` lists `message` in `channels` (one query per distinct code; bound templates count: do not reuse `_newest_published`, which skips bound templates).
3. A source whose `my_rows` raises is skipped, with `log.warning("form source %r my_rows failed: %s", record_type, type(exc).__name__)` (exception type only, never the message, as `registry.py` does). One bad source must not close the page; its rows are missing, nothing else.
4. Order of the page: distributions, then source rows (record type order of `load_form_sources()`, each source's own order), then drafts. `total` counts all rows the viewer is shown, before `limit` and `offset`.

## Interfaces (verbatim, abridged)
```python
# tl_core.forms.registry
def load_form_sources(entry_points_=None) -> dict[str, FormSource]: ...   # by record type, sorted
# the optional method (a convention, like `fields`, `problems`, `arguments`; types.py stays frozen)
def my_rows(self, conn: Connection, viewer: Viewer, now: datetime, scope: str) -> list[dict[str, Any]]
#   rows {record_id, key, stage, form_code, kind}; the viewer's filter is applied BEFORE the source's cap
# tl_mod_forms.my_forms (today)
Kind = Literal["distribution", "step", "draft"]
@dataclass(frozen=True) class MyFormLinks: web: str; message: bool
@dataclass(frozen=True) class MyFormRow: kind: Kind; form_code: str | None; label: str; due_time: str | None; links: MyFormLinks; key: str | None = None
def my_forms(conn, viewer, today, now, *, scope, limit=100, offset=0) -> Page[MyFormRow]
#   rows = [*_distribution_rows(...), *_draft_rows(...)]   <- insert `_source_rows(conn, viewer, now, scope)` between the two
```

## Steps
1. `my_forms.py`: add `_source_rows(conn, viewer, now, scope) -> list[MyFormRow]` as decided; the module docstring's two sentences about legs (b) and (c) are rewritten ("(b) and (c) come from the optional `my_rows` of each form source"). Keep the early return for a viewer who is not a person (agent, nobody): no source is called for them.
2. Defensive reading of a row: a row missing `key` or `form_code`, or with a non-string, is skipped (never raised); at most 1000 source rows are kept in all; no row text is ever read from the record by this code.
3. Tests in `packages/tl-modules/forms/tests/test_my_forms_sources.py` (create; copy the imports and the `world` fixture style of `test_my_forms.py`; inject sources with `monkeypatch.setattr(my_forms_module, "load_form_sources", lambda: {...})`, stub classes defined in the test file).

## Context (read these, nothing else)
`packages/tl-modules/forms/src/tl_mod_forms/my_forms.py`; `packages/tl-modules/forms/tests/test_my_forms.py` (lines 1 to 80); `packages/tl-core/src/tl_core/forms/registry.py`; `packages/tl-modules/permits/src/tl_mod_permits/form_source.py` (lines 388 to 450, read only); `docs/reports/P2-SITEFORMS/S3.md` ("Built", the `my_rows` line); `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-modules/forms/src/tl_mod_forms/my_forms.py`; `packages/tl-modules/forms/tests/test_my_forms_sources.py` (create); `packages/tl-modules/forms/tests/test_my_forms.py` (the docstring only, if it still says leg (c) is not built); `docs/reports/P2-SITEFORMS/Tmyc.md` (create). Not allowed: `routes.py`, `views.py`, any source module, `schema/**`, `docs/reference/openapi*`.

## Acceptance
```
cd /home/user/wt/sf-tmyc
just check
mkdir -p .gate && just gate packages/tl-modules/forms/tests packages/tl-modules/permits/tests/test_stage_bindings.py packages/tl-api/tests/test_openapi_baseline.py | tee .gate/summary.txt
just gate-pg packages/tl-modules/forms/tests/test_my_forms_sources.py
```
Expected: `just check` exit 0 except the one owner-held red line `tl_schema.compat --check` (name it, do not touch it); `gate: PASS`; the OpenAPI baseline test passes unedited (the proof that the schema did not move).

## Tests to add (`test_my_forms_sources.py`)
- A stub source with rows for the viewer: rows appear as kind `step`, label and key the record key, link `/web/forms/for/<key>?project=P123&stage=sign_on`, `due_time` None; the order is distributions, source rows, drafts.
- A source row for a hidden record: the stub filters by the viewer it is given (assert the viewer object passed is the caller's, not a lower one); the row is absent from `rows` and from `total`.
- `limit` and `offset` cut after the union; `total` counts the union.
- A stub that raises: the other rows still come; the log record holds the exception type and not its message (use `caplog` with a marker in the message).
- An agent viewer and `Viewer.system`: empty page, the stub's `my_rows` is never called.
- A source with no `my_rows`: skipped. A malformed row (no key; key an int): skipped.
- `links.message` true for a form code whose Published template lists `message`, false otherwise; a bound template counts.
- A `step` row and a distribution row for the same form code both show (they are different things).

## Report
`docs/reports/P2-SITEFORMS/Tmyc.md`, at most 25 lines; deviations first; say that the web link is dead until S9; candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: the permit source's rows hold a field this ticket did not expect; a hidden-record test cannot be written without a permits import (forms may not import permits: use the stub); the OpenAPI baseline test fails (then the kind value moved: never edit the baseline).

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
