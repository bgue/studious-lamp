# P2-SITEFORMS-T3: `tl form my`, `distribute`, `distributions`, `tl permit kinds`

Status: ready, dispatch now (r5 2026-12-21; W5 with T2a, one slot, two worktrees). S9 (`c6cce8f09`) is merged: it added `--stage` to `tl form for` and `tl form record` (cli.py lines 665 to 762) and touched nothing this ticket edits; the line ranges below were re-checked at `a6338b26d` (`publish` 366 to 421, `drafts` 573 to 607, `_read` 118, `_model` 96). Tmyc is merged: `my_forms` now carries `step` rows, so `tl form my` prints them too
Tier: haiku
Kind: ticket
Review: full (CLI verbs that read under the viewer and write through a gated command)
Labels: cli, forms, permits
Depends on: `p2/siteforms` head (S2, S4, Tmyc and S9 merged)
Branch: `p2/siteforms-t3`
Worktree: `/home/user/wt/sf-t3`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files: `tl_mod_forms/cli.py` (lines 1 to 130, 235 to 260, 366 to 420, 573 to 607: the patterns), `distribution_views.py` (signatures pasted), `my_forms.py` (signature pasted), `tl_mod_permits/cli_permit_read.py` (lines 1 to 80, 270 to 290), `tl_mod_permits/views.py` (`permit_kinds`, pasted), `test_form_publish_cli.py` (the fixture pattern): 6 (yes). 2 every call exists: yes. 3 named tests with exact output lines: yes. 4 about 260 lines, 4 files plus tests: yes (tests are two files; the diff stays under 400). 5 no builder-table row: `DistributeForm` is gated by `require_command` as the other verbs are (no new access code): yes. 6 no schema, dependency or public-interface change: yes. 7 verifiable from the diff plus the commands: yes.

## Goal
Four verbs, each a thin wrapper over a read view or an existing command, plus one bug fix found in `tl form publish`:
- `tl form my --project P [--limit N]`: what is due from the signed-in person.
- `tl form distribute FORM_CODE --project P --to ENTRY... --cadence once|daily|each_shift --from YYYY-MM-DD [--until YYYY-MM-DD] [--due HH:MM] [--surface web|message]... [--version latest|N] --heading TEXT`: runs `DistributeForm`.
- `tl form distributions --project P [--active|--inactive] [--limit N]`: the project's distributions.
- `tl permit kinds --project P`: the permit kinds in force.
- Fix (D28): `tl form publish` keeps only the keys `title format_version fields form_code bound_record_type answer_class intake purpose accepts_as` (a tuple at cli.py lines 389 to 399), so a format 3 file loses `numbering_code` and `channels` silently (`DraftFormTemplate` takes both: `numbering_code` a pattern string, `channels` a list defaulting to `["web"]`; commands.py 109 to 110) (clause 1 of the demo publishes such a file by CLI in P2-FORMS and the controller will by hand). Add the two keys to the tuple (`numbering_code`, `channels`).

## Interfaces (verbatim, abridged)
```python
# the read pattern of cli.py (abridged)
def _read(db: DbTarget, actor: str, scope: str, call: Any) -> Any: ...   # runs call(conn, viewer) read-only after forms.view
# tl_mod_forms.my_forms
def my_forms(conn, viewer, today: date, now: datetime, *, scope: str, limit: int = 100, offset: int = 0) -> Page[MyFormRow]
MyFormRow(kind, form_code: str | None, label: str, due_time: str | None, links: MyFormLinks(web: str, message: bool), key: str | None)
# tl_mod_forms.distribution_views
def distribution_list(conn, scope, *, today: date, active: bool | None = None, limit=100, offset=0, viewer=LOWEST) -> Page[DistributionRow]
DistributionRow(id, key, form_code, version_policy, audience: list[str], cadence, due_time, surfaces: list[str], active_from, active_until, heading, issued_by, state)
# the write pattern of `form publish` (abridged)
with service_errors(), open_uow(db) as uow:
    viewer = cf.viewer_for_actor(uow.conn(), who)
    with cf.use_viewer(viewer):
        cmd = _model(PublishFormTemplate, actor=who, source=SOURCE, scope=COMPANY, template_id=...)
        require_command(uow, cmd); done = handle_publish_form_template(uow, cmd)      # done.key
# tl_mod_forms.handlers.distribution
def handle_distribute_form(uow, cmd: DistributeForm) -> CommandResult        # DistributeForm fields: form_code, version_policy="latest"|int, audience, cadence, due_time?, surfaces, active_from, active_until?, heading
# tl_mod_permits.views
def permit_kinds(scope: str) -> list[PermitKindRow]    # code, label, package, version, gas_test, isolation, validity, forms: dict[stage, form_code | None]
```

## Output (exact; `cell(value, width)` from `tl_cli.derive_support` prints `-` for none and cuts with `…`)
- `tl form my`: first line `my forms: <total>`; then per row `<kind>  <due or ->  <form_code or ->  <label cut 40>  <links.web>` (a `step` row has `-` for due, the record key as label and the stage in its link).
- `tl form distribute`: `distributed <key>`.
- `tl form distributions`: `form distributions: <total>`; then `<key>  <state>  <cadence>  <due or ->  <heading cut 40>  <form_code>  <audience joined by ,>`.
- `tl permit kinds`: `permit kinds: <n>`; then `<code>  <package>@<version>  gas <gas_test>  isolation <isolation>  validity <validity>  forms <stage>=<form_code or -> ...` (stages in the order request issue sign_on hand_back); `permit kinds: 0` when the project has none. Reads `permits.view` first like the other permit reads (`require_view`), then the view; no viewer filter applies (reference data).
- A `ValidationError` of the command model is a usage error (exit 2) through the existing `_model`; `--to` is repeatable; `--surface` defaults to `web`; `--version` is `latest` or a whole number.

## Steps
1. `tl_mod_forms/cli.py`: the three form verbs and the publish key fix (add `distribute` and `distributions` and `my` near `drafts`; read the clock once with `datetime.now(UTC)` and pass `today=now.date()` and `now`).
2. `tl_mod_permits/cli_permit_read.py`: `permit_kinds_cmd` registered as `permit_app.command("kinds")(...)` at the foot of the file, beside the four others.
3. Tests (create): `packages/tl-modules/forms/tests/test_form_cli_distribution.py` (reuse the world and runner of `test_form_publish_cli.py`) and `packages/tl-modules/permits/tests/test_permit_kinds_cli.py` (reuse the world of the existing permit CLI tests; find one with `rg -l "permit_app" packages/tl-modules/permits/tests`).

## Context (read these, nothing else)
`packages/tl-modules/forms/src/tl_mod_forms/cli.py` (the line ranges above); `packages/tl-modules/forms/tests/test_form_publish_cli.py`; `packages/tl-modules/permits/src/tl_mod_permits/cli_permit_read.py` (lines 1 to 80, 270 to 290); `packages/tl-modules/forms/src/tl_mod_forms/distribution_views.py` (lines 25 to 70); one existing permit CLI test (found by the `rg`); `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-modules/forms/src/tl_mod_forms/cli.py`; `packages/tl-modules/permits/src/tl_mod_permits/cli_permit_read.py`; `packages/tl-modules/forms/tests/test_form_cli_distribution.py` (create); `packages/tl-modules/permits/tests/test_permit_kinds_cli.py` (create); `packages/tl-modules/forms/tests/test_form_publish_cli.py` (one added test for the key fix); `docs/reports/P2-SITEFORMS/T3.md` (create). Not allowed: any view, handler, command or route; `tl_cli` itself; `schema/**`; docs references (the CLI reference page is T7's).

## Acceptance
```
cd /home/user/wt/sf-t3
just check
mkdir -p .gate && just gate packages/tl-modules/forms/tests/test_form_cli_distribution.py packages/tl-modules/forms/tests/test_form_publish_cli.py packages/tl-modules/permits/tests/test_permit_kinds_cli.py packages/tl-cli/tests tests/tools | tee .gate/summary.txt
```
Expected: `just check` exit 0 except the one owner-held red line `tl_schema.compat --check` (name it, do not touch it); `gate: PASS`. If a CLI listing pin (command names or help text) in `packages/tl-cli/tests` or `tests/tools` moves, update that one line in the same diff, list it in the report (rule 12) and name the file; any other file outside Allowed paths stops you.

## Tests to add
S9 learning: in a dev ledger `tl form for` read as the file's owner, not `--actor`. Before writing the `my` audience tests, check which viewer `_read` uses with `--actor` in the test world of `test_form_publish_cli.py` (it uses `acting(db, actor)`); if a person outside the audience still sees the row, that is a *Blocked*, not a test to weaken.
- `my`: the audience member's first line is `my forms: 1` and the row line holds the heading and `/web/forms/t/`; a person not asked gets `my forms: 0`; a person without `forms.view` gets the `forbidden` line the other form reads give.
- `distribute`: success prints `distributed P123-FDS-0001`; a second call a second key; an unknown audience entry, 21 entries, a heading over 60 characters, `--cadence weekly`, `--version 0`: each exit 2 or the command's fixed text (assert the text, never a traceback); a person without `forms.distribute` gets `forbidden`; `--surface message` for a web-only template is the command's refusal.
- `distributions`: `--active` lists only live ones; a withdrawn one appears under `--inactive`; a hidden one is absent from rows and total.
- `permit kinds`: with the shipped pack adopted the six codes in code order and each line's `forms` stages; with no pack `permit kinds: 0`; a person without `permits.view` gets `error: forbidden`.
- `publish` (the D28 fix): a YAML file with `numbering_code: PSC` and `channels: [web, message]` publishes and the stored template holds both (read it back through the view the test file already uses); the same file without the two keys still publishes with `web` only and no code.

## Report
`docs/reports/P2-SITEFORMS/T3.md`, at most 25 lines; deviations first; the pin lines edited, if any.

## Escalation triggers
Stop and write *Blocked* if: `require_command` refuses a controller who holds `forms.distribute`; a verb needs a new view or handler; a listing pin outside the two directories moves; the diff passes 400 lines.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
