# P2-SCH2 S1 — Certification record: schema, event, projector, setting, words, registry reads

kind: piece
review: full
branch: p2/sch-s1-certification-schema
worktree: /home/user/wt/sch/s1
Depends on: `p2/sch`. Gated: schema, setting, access words (APPROVALS lines before merge). Labels: schema, core.
Rules: ADR-0034 (final shape, no migration, regenerate fixtures); `packages/tl-modules/schedule/AGENTS.md`; ADR-0010 (module
storage: `create_module_record`, a row in `cur_core_record` plus the module table joined on `id`).

## Why
The owner wants current and past **certified** schedules readable from our database (README, Objective). Nothing records
that a person certified a snapshot. This piece freezes the record, its event, the kind list, the two words and the
registry reads that S2, T01 and every later ticket are written against.

## Goal
1. **Schema** `schema/modules/schedule/certification.yaml` (add it to `module.yaml` imports; copy the conventions of
   `schedule_snapshot.yaml`). Class `Certification`: record type `schedule.Certification`, table
   `cur_schedule_certification`, `tl:offline: none`, no workflow, no numbering pattern (the key is `<schedule code>#C<n>`,
   built by S2 from `next_certification_number`). Fields: `id`, `scope`, `schedule_id` (indexed), `schedule_code`,
   `number` (int, 1 or more), `snapshot_id` (indexed), `snapshot_number`, `kind` (text, at most 32), `note` (at most 500,
   null ok), `certified_by` (actor text, at most 64), `certified_at` (timestamp text as `published_at` is stored),
   `data_date`, `source_sha256`, `typed_sha256` (the last three copied from the snapshot, null ok).
   Unique index `(schedule_id, number)`; index `(schedule_id, kind, number)`. No `superseded` column: supersession is
   derived by reading, never written.
2. **Event** in `schema/modules/schedule/events.yaml`: `Certification.Made` {schedule_id, snapshot_id, snapshot_number,
   number, kind, note, data_date, source_sha256, typed_sha256}, appended on the new record's stream with
   `Record.Created`, `feed_policy: none`, payload names `record_id`. It is the only event type of the record; there is no
   update, withdraw or supersede event. Valid time: follow `docs/tickets/P2-PUNCH/STATE.md` D19 (the frozen baseline never
   grows); read it with `grep -n D19`.
3. **Setting** `schedule.certification_kinds` in `schema/settings/platform.yaml`: type list, default
   `[baseline, update, recovery]`, scopes `[platform, company, project]`, lockable, per-item pattern
   `^[a-z][a-z0-9_-]{0,31}$` (as `feed.signal_tags`), docs: the words a certifier may pick; removing a word later does not
   change certifications already made; at most 12 words (state where the bound is enforced; if the definition cannot bound
   a list, S2's handler does and says so in its report).
4. **Words** in `schema/settings/access-words.yaml`, block `schedule:`: `schedule.view: read`, `schedule.certify: controller`.
   The six existing commands keep their coarse words.
5. **Module code** `packages/tl-modules/schedule`: `names.py` (`CERTIFICATION = "schedule.Certification"`,
   `CERTIFICATION_TABLE`, `CERTIFICATION_MADE = "Certification.Made"`, `KINDS_SETTING`, `VIEW_WORD`, `CERTIFY_WORD`,
   `NOTE_MAX = 500`, `KIND_MAX = 32`), `RECORD_TYPES` gains the type, `projectors/certification.py` (insert on
   `Certification.Made`, nothing else; registered in `module.projectors()`), `module.py` `generic_commands[CERTIFICATION] =
   frozenset()` (no generic command may touch it; the guards test must say so).
6. **Registry reads** `registry.py`, frozen once merged (T01 and S2 are written against these exact names):
```python
@dataclass(frozen=True)
class CertificationRow:
    id: str; scope: str; key: str; schedule_id: str; schedule_code: str; number: int
    snapshot_id: str; snapshot_number: int; kind: str; note: str | None
    certified_by: str; certified_at: str; data_date: str | None
    source_sha256: str | None; typed_sha256: str | None

def get_certification(conn, schedule_id: str, number: int) -> CertificationRow | None
def certifications_of(conn, schedule_id: str) -> list[CertificationRow]            # number ascending, all kinds
def list_certifications(conn, scope: str, *, schedule_id: str | None = None, kind: str | None = None,
                        limit: int | None = None, offset: int = 0) -> list[CertificationRow]  # schedule_code, kind, number DESC
def count_certifications(conn, scope: str, *, schedule_id: str | None = None, kind: str | None = None) -> int
def next_certification_number(conn, schedule_id: str) -> int                         # as next_number for snapshots
```
   Every read takes `scope` or a `schedule_id` the caller has already scoped; the scope filter is in the SQL, not after it.
7. `just gen` and `just compat-update` (additive); commit sources and generated output together.

## Allowed paths
- `schema/modules/schedule/{certification,events,module}.yaml`; `schema/settings/platform.yaml` (one key);
  `schema/settings/access-words.yaml` (the `schedule:` block); `tests/tools/valid_time_baseline.toml` only as D19 allows;
  `docs/build-spec/specs/offline-classes.md` (one row)
- `packages/tl-schema/src/tl_schema/generated/**` (`just gen` output only); `packages/tl-schema/compat/event-schemas.json`
- `packages/tl-modules/schedule/src/tl_mod_schedule/{names,registry,module}.py`, `projectors/certification.py`,
  `projectors/__init__.py`; `packages/tl-modules/schedule/tests/test_certification_schema.py`, `test_certification_projector.py`,
  `test_certification_registry.py` (create)
- `packages/tl-schema/tests/test_schedule_certification_schema.py` (create)
- Pinned lists, union form, each named in the report with old and new count: the offline-classes, DDL, generate and
  views tests of `packages/tl-schema/tests`, `packages/tl-core/tests/auth/test_access_words.py` (two words),
  `packages/tl-core/tests/test_settings_definitions.py` and `tests/settings/test_phase2_keys.py` (one key),
  `tests/services/test_modules.py`, and any other test that fails only because the type, event, word or key now exists
- `docs/reports/P2-SCH2/S1.md` (create)
Not allowed: handlers, commands, rules, views, routes, CLI, MCP, TUI, web; `tl_core/modules.py`; `pyproject.toml` and
`uv.lock` (S2); any other module.

## Tests to add
- Schema: class, table, unique `(schedule_id, number)`, the event type, offline class `none`, no workflow; no field named
  `superseded*`, `withdrawn*`, `status` or `state`.
- Projector (shared `world` fixture, both adapters): `Certification.Made` gives the expected row; replaying the events
  gives the same rows; a second `Made` for an existing `(schedule_id, number)` is refused by the index, never overwritten.
- Registry: `list_certifications` orders and filters by kind and schedule, never returns another scope's row (two scopes);
  `count_certifications` equals the unpaged list; `next_certification_number` is 1, then max + 1; a page never repeats or
  skips a row.
- Setting: default, a project override, a value with an upper-case or over-long word refused.
- Words: both load, with table words `read` and `controller`.

## Gate
`just check`; then `just gate packages/tl-schema/tests` (the schema pins) and
`just gate packages/tl-core/tests/auth/test_access_words.py packages/tl-core/tests/test_settings_definitions.py tests/settings/test_phase2_keys.py tests/services/test_modules.py packages/tl-modules/schedule/tests`
(two runs, one at a time), then `just gate-pg packages/tl-modules/schedule/tests`. Name only paths that exist.

## Mutation cap
One sentinel plus at most 3: the unique index removed; the projector overwrites instead of refusing a duplicate number;
`list_certifications` loses its scope filter. Three lines in the report.

## Report
Builder return at most 15 lines; report at most 60 lines at `docs/reports/P2-SCH2/S1.md`; first line: deviations or none;
every pinned file changed with old and new count. Commit `P2-SCH2-S1: ...` with the session trailers; no model names in
committed text.
