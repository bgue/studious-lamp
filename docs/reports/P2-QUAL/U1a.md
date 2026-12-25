# P2-QUAL U1a: blocked at ruling 1 (still over the cap on both databases; the Issue spine is not built)

## Q3 (kit beside hand-written code): yes
From the first run: `kit.yaml` beside the hand-written `spec()` compiles and `just check` passes.
`tests/services/test_module_hooks.py:108` then needs the kit mark asserted only for the names the kit declares.

## Ruling 1: measured with the Issue row (probe patch, then dropped), bytes, cap 20,000
Worst viewer: a named account at level 1 (a controller). LOW is the viewer of the S6a test (account, level 0).

| statement | SQLite, worst | Postgres, worst | SQLite, LOW | Postgres, LOW |
|---|---|---|---|---|
| reference lookup, 200 ids | 20,364 | 20,571 | 20,126 | 20,333 |
| reference lookup, 100 ids | **20,064** | **20,171** | 19,826 | 19,933 |
| register list statement (technical items) | **20,202** | **20,215** | 19,964 | 19,977 |
| per-row statement | 19,760 | 19,760 | 19,522 | 19,522 |
| without the row: lookup 100 / list, worst | 19,087 / 19,225 | 19,194 / 19,238 | | |

- No chunk size helps the list statement (and at 1 id the lookup is still 19,767, 233 bytes under).
- The S6a test asks as LOW only and measures no list statement: with the row it would pass while a controller's
  statements are over. A green gate is not proof here.
- To get back under: at least 215 bytes (list, Postgres), which leaves nothing spare. HSQL-S2 is the structural cut.

## Committed (valid without the row)
- `_HIDDEN_CHUNK` 200 to 100; the S6a test expects six statements.
- `dev/tools/hidden_sql_headroom.py` also measures the lookup, on both dialects. The spare on this base is **806**, not
  1,217 (lookup 19,194, Postgres). The tool does not measure list statements (largest here 19,238).
- `DEFERRED.md` headroom row: the numbers above. Not the ruled sentence "no further row fits after this one".

## Ruling 3, by reading only (no test written; nothing below is proven)
A traveler on an issue is two hops from the root. What can hang on it, once the row and the subject exist:

| on the traveler | today | to close |
|---|---|---|
| gate inspection (`route/handlers/create.py:189`) | names the traveler: `require_short_chain` refuses the raise | name the root (allowed) |
| manual `PlanInspection` (`quality/handlers/inspection.py:143`) | refused by `require_short_chain` | nothing |
| form draft or submission (`forms/subject_depth.py:86`) | refused by depth | nothing |
| step evidence submission (`route/handlers/step.py:142`) | subject not checked | d7 (allowed) |
| `AddStep` cause (`route/handlers/acts.py:114`) | payload only, checked as the traveler's audience | nothing |
| punch item source (`quality/handlers/punch.py:81`) | refused (`SOURCE_REFUSED`) | nothing |
| requisition, scaffold request (`requisitions.py:300`) | IWP or CWP only | nothing |
| constraint on the traveler | the constraint join is not a hop; followed whole | nothing |
| **assignment line** (`assign/handlers/offer.py:96`) | accepted: 3 hops | **outside Allowed paths** |
| **scan code** (`qr/service.py:139`) | accepted: 3 hops | **outside** |
| **intake code context** (`forms/handlers/intake.py:183`) | accepted; its intake items are 4 | **outside** |
| **permit** `for_record_id` (`permits/handlers/permit.py:274`) | accepted; its gas tests are 4 | **outside** |
| **isolation** `point_record_id` (`permits/handlers/isolation.py:119`) | accepted | **outside** |

Why the open five leak: an issue has no class source, so its traveler is stored as internal (`create.py`
`subject_class`), and a chain that stops at the issue or the traveler is read by everyone.
Intake code, permit and isolation are in neither ADR-0051 d6 nor any P2-QUAL piece. d6 (assignment, QR) is planned
for U2a, so U1a alone would create issue travelers that both accept.

## Blocked: questions for the orchestrator / owner
1. Cap: HSQL-S2 before U1a (recommended; it also answers Q31), or another cut? Ruling 1 is not enough.
2. The five open rows: add `assign/handlers/offer.py`, `qr/service.py`, `forms/handlers/intake.py`,
   `permits/handlers/{permit,isolation}.py` to U1a, or give them to a piece that merges before it?
   One shared guard ("a traveler whose subject names a subject") would serve all five.

## Gates
- `just check`: exit 0. The first run failed on one long line in the tool's docstring; fixed (docstring only).
- `just gate tests/kit`: 319 passed. `just gate` of `test_hidden_sql_size.py` and `test_pins_update.py`: 39 passed.
  `just gate-pg tests/kit/test_s6a_register.py`: 6 passed.
- Mutants on the committed tree (S6a lookup test): sentinel killed; 4/4 more killed (chunk 200, last chunk dropped,
  tool drops the lookup, tool compiles one dialect only). The spec's five guard mutants have no code to mutate.
- Not run: the spec's quality and route module gates, the RT-1 walk, `gate-pg` of quality (no code of theirs changed),
  `just pins`. No permission snapshot entry, baseline, schema or generated file changes.
