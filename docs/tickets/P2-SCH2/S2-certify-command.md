# P2-SCH2 S2 — `CertifyScheduleSnapshot`, the certification rules, test helper, hook declarations

Status: ready (r2: re-read against merged S1 @ac2e98d; D14, D15 applied)
kind: piece
review: full
branch: p2/sch-s2-certify-command
worktree: /home/user/wt/sch/s2
Depends on: S1 merged into `p2/sch`. Gated: a new controller-gated command and the dependency lines (APPROVALS before
merge). Labels: core, access, deps.
Rules: ADR-0034; ADR-0015 §7 (access); ADR-0021 (fine words in `command_words`); `packages/tl-modules/schedule/AGENTS.md`;
the pattern of `handlers/publish.py` (load, check, `create_module_record`/`append`, `CommandResult`) and of
`packages/tl-modules/qr/src/tl_mod_qr/module.py` (a row type with a text access word and `meta`).

## Why
S1 froze the record and its reads. Nothing writes it, nothing says which certification is current or in force on a day,
and the module's three new surfaces (routes, MCP tools, CLI group) have nowhere to hang. This piece writes the one act,
the one place that decides "current" and "past", and the hook references with stubs, so that T01 to T09 each touch their
own files only.

## Goal
1. **Command** `handlers/certify.py`: `CertifyScheduleSnapshot(Command)` with `model_config = ConfigDict(extra="forbid")`,
   `snapshot_id: str`, `kind: str`, `note: str | None = None`; `handle_certify_schedule_snapshot(uow, cmd)`. Order of checks,
   each a fixed text that echoes no file content:
   a. `load_snapshot(uow, cmd, snapshot_id)`: a snapshot of another project is the same not-found as an unknown id.
   b. State is Published or Superseded, else `SnapshotStateError` (a Valid snapshot's text says "publish it first").
   c. `kind` goes through `clean_text`, is lower-cased, at most `KIND_MAX`, and must be in the effective value of
      `schedule.certification_kinds` for the snapshot's scope (project, then company, then platform), else
      `InvalidScheduleError` with the allowed words. Only the first 12 words of the effective value count (the setting
      cannot bound a list; S1 report; D14); a longer list never blocks certifying, its extra words are not accepted.
   d. `note` through `clean_text`, at most `NOTE_MAX`; empty becomes null.
   e. If the current certification of this (schedule, kind) is already for this snapshot: `SnapshotStateError`
      ("already the current <kind> certification"). Another kind on the same snapshot is allowed.
   f. At most `limits.MAX_CERTIFICATIONS_PER_SCHEDULE = 500` per schedule (test fails when the cap is removed).
   Then: number = `next_certification_number`; key `<code>#C<n>`; `certified_by` is the command's actor, never an input;
   no time field is written: the projector stamps `certified_at` (D14, item 2b); data date and both hashes
   copied from the snapshot row; record created through `create_module_record`, event `Certification.Made`. The payload
   omits `record_id` (the stream id is made inside `create_module_record`; punch has the same gap, S1 report). If the append
   refuses the payload for it, stop and write *Blocked*: making it optional is a schema change that goes to the orchestrator (95). Nothing is
   appended to the snapshot or schedule streams. Two certifiers racing for one number: the unique index refuses the
   second; it surfaces as the existing conflict error and retries cleanly (follow how `OpenScheduleSnapshot` takes
   `next_number`). `CommandResult(stream_id=<record id>, key=<key>, ...)`.
2b. **Projector, one line.** `projectors/certification.py` stamps `certified_at = iso_utc(event.effective_at)` instead of
   `recorded_at` (D14). They are equal in production; a test or demo that sets `effective_time(...)` (FANOUT D5) can then put
   certifications on chosen days, which "in force on a day" needs. The ledger stores `effective_at`, so replay is unchanged.
   `test_certification_projector.py` gains one test (a row made inside `effective_time` carries that stamp). No schema,
   word or event-shape change.
2. **Rules** `certified_rules.py`, pure, no I/O, frozen once merged:
```python
Status = Literal["current", "past"]
def current_numbers(rows: Sequence[CertificationRow]) -> dict[str, int]        # kind -> highest number
def status_of(row: CertificationRow, rows: Sequence[CertificationRow]) -> Status
def superseded_by(row: CertificationRow, rows: Sequence[CertificationRow]) -> int | None   # next higher number of the same kind
def in_force_on(rows: Sequence[CertificationRow], day: str, *, kind: str | None = None) -> list[CertificationRow]
```
   `rows` are one schedule's certifications. `in_force_on("YYYY-MM-DD")` returns, per kind, the highest number whose
   `certified_at` is on or before 23:59 of that day (UTC, compared as dates with `common.stamp`, never as text); a day shaped
   like a date but not one (`2026-02-30`) raises `ValueError`; a day before the first returns `[]`. Sorted by kind.
3. **Access and marks.** `command_words["CertifyScheduleSnapshot"] = "schedule.certify"`. The `commands` hook rows get a
   row type with a text access word (as `QrCommand`); the six existing rows keep their coarse words, handlers and every
   test pin. The new row carries `meta={"delegation": "excluded:reserved"}`; it is not proposable (add it to
   `tests/tools/proposable_exclusions.toml`). Errors: raise the existing classes only (`SnapshotStateError`,
   `InvalidScheduleError`, `ScheduleNotFoundError`); add no class and no `tl_api/errors.py` row (D9).
4. **Test helper** `testing.py`: `ScheduleWorld.certify(snapshot_id, kind="update", note=None, *, at: datetime | None = None,
   who: str | None = None, check=True) -> CommandResult` (runs the command as the document controller the world already has,
   inside `effective_time(at)` when `at` is given; `who` for the no-word case). T01 to T08 build their days with `at`.
5. **Hooks and stubs** in `module.py`, one place, so no later ticket edits it: `read_routers` gains
   `tl_mod_schedule.routes_certified:router` and `tl_mod_schedule.routes_certified_tables:router`; `tools` gains
   `tl_mod_schedule.certified_tools:register_certified_tools`; `cli_groups` gains `tl_mod_schedule.certified_cli:certified_app`
   (the group is named `certified`). Create the four stub files: two modules with `router = APIRouter(tags=["schedule"])` and
   no route, a registrar that registers nothing, a Typer group that loads and prints help (`no_args_is_help=True`; add a
   hidden placeholder command if Typer refuses an empty group). `tl --help` and the app start must still work. The route-order
   pin must not move.
6. **Dependencies** in `packages/tl-modules/schedule/pyproject.toml`: `fastapi`, `mcp`, `typer`, exactly as `tl-mod-qr`
   declares them; **do not** declare `tl-api` (the module imports `tl_api` in T03 and T04 as the QR module does). `uv lock`
   once; this is the only piece that touches `uv.lock`. If a layering or import-cycle test fails, stop and write *Blocked*.
7. Update the module conformance and offline-class tests only where they fail because the command now exists
   (`tests/services/test_module_conformance.py`, `tests/services/test_modules_offline.py`, `tests/tools/delegation_marks.toml`
   needs no row because `meta` wins).

## Allowed paths
- `packages/tl-modules/schedule/src/tl_mod_schedule/{module,commands,names,limits,testing,certified_rules}.py`,
  `projectors/certification.py` (the one stamp line only),
  `handlers/certify.py`, `routes_certified.py`, `routes_certified_tables.py`, `certified_tools.py`, `certified_cli.py` (create)
- `packages/tl-modules/schedule/pyproject.toml`, `uv.lock`
- `packages/tl-modules/schedule/tests/test_certify.py`, `test_certified_rules.py` (create), `test_certification_projector.py` (one test added)
- `tests/tools/proposable_exclusions.toml` (one entry)
- Pinned lists, union form: conformance, command-walk and offline tests that fail only because a command exists
- `docs/reports/P2-SCH2/S2.md` (create)
Not allowed: `tl_core/modules.py`, `tl-api`, `tl-mcp`, `tl-cli` sources; schema, settings and access-word files; any file S1 owns except
`names.py`/`registry.py` reads and the one projector line; web; TUI.

## Tests to add
- `test_certify.py` (both adapters): refused for a person without the word (door test through `ScheduleWorld` as a plain
  user, and the existing controller-gate walk lists the command); a Valid snapshot, an Uploaded one and a Void one are
  refused; Published and Superseded are accepted; a kind outside the list, a kind in the wrong case (accepted lower-cased),
  an over-long note, a note with control characters (cleaned) ; the same snapshot and kind twice refused, another kind
  accepted; a snapshot of another project is the not-found of an unknown id (same text); numbers 1, 2, 3 with keys
  `MAIN#C1`...; `certified_by` is the actor; the snapshot's and schedule's events, row and typed rows are unchanged after
  certifying (hash of `sched_*` and of the snapshot row before and after); a project-level kinds override changes what is
  accepted; a 14-word list accepts only the first 12; `certified_at` follows `at` (three certifications on three days);
  the cap.
- `test_certified_rules.py` (pure, table-driven): `current_numbers`, `status_of`, `superseded_by` over a three-kind history;
  `in_force_on` on the day itself, the end of the day (`23:59` in, next day `00:00` out), before the first (`[]`), a bad day
  (`ValueError`), kind filter, a kind whose newer certification is after the day.

## Gate
`just check`; then `just gate packages/tl-modules/schedule/tests tests/services/test_module_conformance.py tests/services/test_modules_offline.py tests/tools`
and `just gate packages/tl-api/tests/test_module_hooks_api.py packages/tl-mcp/tests/test_module_tool_hooks.py packages/tl-cli/tests/test_module_cli_groups.py packages/tl-cli/tests/test_module_cli_collisions.py tests/services/test_module_ref_types.py tests/services/test_module_hooks_extra.py`
(one run at a time); `just gate-pg packages/tl-modules/schedule/tests`.

## Mutation cap
One sentinel plus at most 5: the kind check removed; the state check accepts Valid; the same-snapshot-same-kind refusal
removed; the scope check of the snapshot removed; `in_force_on` compares `<` where it needs `<=` at the end of the day.
Three lines in the report.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-SCH2/S2.md`; first line: deviations or none;
list the pinned files changed. Commit `P2-SCH2-S2: ...` with the session trailers; no model names in committed text.
