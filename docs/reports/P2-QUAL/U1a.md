# P2-QUAL U1a: blocked after step 2 (stop condition met; no code committed)

## Q3 (kit beside hand-written code): yes
`schema/modules/quality/kit.yaml` with `Issue` and `Issue.Raised`, plus `kit=KIT` and `KitProjector(KIT)` on the
hand-written spec, compiles (`wrote 3 module kit files`); `just check` exit 0. No compile refusal and no
conformance case is demanded for the module. `tests/services/test_module_hooks.py:108` breaks as the spec said
(`StopIteration` on a punch row).

## Deviation from ADR-0050 d1 found by the probe
A column named `status` is refused: `DdlError: class Issue: column 'status' clashes with the envelope in
v_quality_issue`. The probe used `issue_status`. Owner to choose the name (see Blocked 5).

## Headroom: STOP
| | bytes |
|---|---|
| `hidden_sql_headroom.py` before | 1,217 spare (largest 18,783) |
| same, with the Issue row | 240 spare (largest 19,760): the row costs 977, not 927 |
| register reference lookup of 500 ids, without the row | 19,149 |
| same, with the row | **20,126, over the 20,000 cap** |

Red with the row: `tests/kit/test_s6a_register.py::test_the_lookup_of_500_ids_stays_under_the_statement_cap_and_changes_no_answer[sqlite]`;
green without it. The headroom tool does not measure this statement, so its "240 spare" overstates what is left.
`test_the_alias_saving_keeps_headroom` (`packages/tl-core/tests/test_hidden_sql_alias_clash.py:69`) is red (Q31).

## Also outside Allowed paths (needed even once the cap is solved)
1. `packages/tl-core/src/tl_core/modules.py:791-818` refuses any traveler subject that has a `SUBJECT_LINKS` row,
   so `quality.Issue` cannot be declared (and every `CreateTraveler` would fail closed). The U0 spec (line 34)
   says U1a lifts it. Pins: `packages/tl-core/tests/test_traveler_subjects.py`.
2. ADR-0051 d7: `packages/tl-modules/route/src/tl_mod_route/handlers/step.py:142-198` checks a submission's
   readability and form, never its subject.
3. ADR-0051 d10: `.../handlers/acts.py:203-208` (`handle_void_traveler`) lets a controller void any traveler,
   issue travelers included. `create.py` (allowed) covers only the direct-create half.

## Notes for the next builder
- `Issue.Raised` cannot carry `traveler_id` as design 5.1 lists: the subject reader needs the issue row before
  the traveler exists. Take it in the projector from `Traveler.Created`.
- Kit events and traveler events must be one projector (subclass `KitProjector`), or `rebuild --only` resets
  `stage`.
- Calling route's create needs either `tl-mod-route` in `tl-mod-quality`'s dependencies (the spec names none) or
  a lookup through `module_commands()`.
- `punch.py:81` refuses a punch item raised from any `SUBJECT_LINKS` type, so the new row also refuses an issue
  as a punch source.

## Blocked: questions for the orchestrator / owner
1. Cap: do HSQL-S2 first, or land U1a on the `p2/qual-u3` stage in one merge with the PunchItem row removal
   (U3a), or something else? Recommended: HSQL-S2 first; it also answers Q31.
2. Add `tl_core/modules.py` (and its test) to Allowed paths, limited to lifting the refusal for `quality.Issue`?
3. Add `route/handlers/step.py` (d7) to Allowed paths, or give d7 to U2a?
4. Add `route/handlers/acts.py` (direct void refusal) to Allowed paths, or give it to U2b with `VoidIssue`?
5. Projection column name instead of `status`: `issue_status`?
6. May `tl-mod-quality` depend on `tl-mod-route`?

## Gates
`just check`: exit 0 (on the probe). `just gate tests/kit`: 318 passed, 1 failed (above), on the probe.
`tests/services/test_module_hooks.py` + `test_hidden_sql_size.py` on the probe: 23 passed, 1 failed (above).
Not run: `just gate-pg`, `just pins` (alone), the other spec gate paths, mutants (no code to mutate).
No permission snapshot entry, baseline or schema change is in this commit.
