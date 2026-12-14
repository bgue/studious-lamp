# P2-MOD3-T7a (plan id M7, part 1) — demo seeds and `dev/demos/P2-MOD3.sh`

Status: ready (r4, 2026-12-14; checklist run: 5 files plus report, about 400 lines: seeds about 50, seed test about 90, script about 240; copies the shape of `P2-MOD2.sh`)
Tier: haiku
kind: ticket
review: full
Labels: dev, seed, tests
Depends on: S1, S2, S3, S4, T4a, T4e, T6, T9b1 merged (in the tree). Runs fully only when T7b1, T7b2 (the drivers) and T9b2 (clause 9, web mirror) are merged; it is written against the driver modes named below
Branch: `p2/mod3-t7a-demo-seeds-script`
Approver: none (data generator and a script)

## Goal
The demo project P200 gets what the P2-MOD3 demo reads (two scopes on the public stored model, one standing for a real IWP), and `dev/demos/P2-MOD3.sh` runs the nine clauses of the plan's Demo on both backends: it starts the real server, signs the people in, starts and stops servers, calls the driver modes, and prints `PASS clause N: ...` only after the driver's check passed.

## Brief references (pasted)
- Plan Demo (docs/tickets/P2-MOD3/README.md): 1 labour requisition from a fragment (record, `xref` columns, Viewpoint, Locations tab; the requisition rows have no photo field, so the photo is shown in clause 2's punch part); 2 the same for material, general, punch, RFI, inspection; 3 restricted model with an internal target: a reader of both is refused whole, ledger length unchanged, a reader of neither gets the refusal a missing model gets; 4 prefill: a reader of the scope's linked IWP gets it filled, a fragment with no scope fills nothing; 5 an agent files `propose_create_from_fragment`, a person accepts; 6 the snapshot is re-encoded, kept on the Viewpoint, hidden with its model; 7 `upload_missing` and `too_late` refuse whole, a repeated key writes once; 8 `attach-view` replaces the `xref`; 9 navigation off by default, on a place lists the records a reader may see.
- D-lines (STATE.md): D3 CreateFromFragment answers the target's result; D17 the web `viewer/records` is POST; D20 prefill: a link is selected only if it is one of the options this reader gets.
- T4b is merged (owner approval 2026-12-14, APPROVALS line a9ffee78c): clause 2's punch (with its photo), RFI and inspection parts, the punch `area` prefill and the photo refusals of clause 7 run unconditionally; no probe, no skip (D24).

## Seeds: constants (pinned by the test and copied by the drivers; the drivers import nothing from `dev.seed`)
```python
SCOPE_LINKED = "Pump house, level 1"   # AddScope on the public model, link_id = the first awp.IWP by key (the one seeded IWP of the demo)
SCOPE_PLAIN = "Pump house, level 2"    # AddScope on the public model, no link
```
Read-only interfaces (verbatim):
```python
# tl_mod_models/commands.py
class AddScope(_Located): model_id: str; title: str; link_id: str | None = None   # _Located: actor, source, scope
# dev/seed/demo_project/models.py (existing): build(world, rng); public_model_id = str(model_public.stream_id) is a local of build
# dev/seed/demo_project/release.py (the way a seed finds IWPs): world.rows("SELECT r.id AS id, r.key AS key FROM cur_core_record r WHERE r.type = 'awp.IWP' ORDER BY r.key")
# a scope is added as ENGINEER inside `with world.on(day), cf.system_view():` exactly as RegisterModel is in build(), with handle_add_scope from tl_mod_models.handlers
```

## Context (read these, nothing else)
- `dev/seed/demo_project/models.py` (the whole file) and `dev/seed/demo_project/release.py` (lines 38-54)
- `tests/tools/test_demo_project_models.py` (lines 1-110 and 177-203: the child-process generator and the constants pin)
- `dev/demos/P2-MOD2.sh` (the whole file: copy its header, helpers, `run_backend`, people and server setup; its clause bodies are replaced)
- `dev/demos/p2_mod2_demo.py` (lines 1-20 and 463-475: how a driver mode is named and called)
may explore: none

## Allowed paths
- `dev/seed/demo_project/models.py` (the two scopes, after the models are registered, before the punch items; the two constants; update the module docstring and the `needs` tuple only if a handler import requires it)
- `tests/tools/test_demo_project_models.py` (the pins below; a pin elsewhere in `tests/tools/test_demo_project*.py` that this moves is listed in the report)
- `dev/demos/P2-MOD3.sh` (create, mode 755 as `P2-MOD2.sh`)
- `tests/tools/test_demo_p2_mod3_script.py` (create: the script text pins below)
- `docs/reports/P2-MOD3/T7a.md` (create)

## Steps
1. Seeds: add the two scopes on the public model (`AddScope`, ENGINEER). `SCOPE_LINKED` takes `link_id` from the first IWP by key; the section needs the awp section to have run, so the section's `register(... needs=...)` is unchanged but its ORDER position (last) already follows `awp`. If the generator is run without `awp`, the section skips the link and adds only `SCOPE_PLAIN` (no IWP: no link).
2. Script, copied from `P2-MOD2.sh` and adapted: header comment lists the nine clauses (the plan's Demo, with the note that clause 9's web mirror needs T9b2 merged); `CLAUSES` default `1 2 3 4 5 6 7 8 9`; `PROJECT=P200`; the generator sections: the smallest list that gives IWPs, requisitions, punch, models and the documents (start from `core,engineering,documents,awp,schedule,constraints,release,materials,quality,requisitions,models`; drop what the generator does not need and say so in the report); people: `mokafor` (admin), `ipetrov` (controller), `lhartmann` (user), `gwhitfield` (read-only client), the agent account `triage`; grants as `P2-MOD2.sh` plus the modules the creates need (`requisitions`, `quality`, `awp` view, `files`/upload: find the exact `tl admin roles grant` lines by trying the driver's first mode; if a grant is not obvious stop, see Escalation); the pane settings as `P2-MOD2.sh` (viewer origin, `viewer.pane.allowed`, `viewer.pane.enabled`); export `P2_MOD3_PASSWORD`, `P2_MOD3_WORKDIR`, `TL_DB`, `TL_API_URL`, `TL_DEMO_URL`; one server with `TL_WEB=on` and `TL_LOCATOR=xref`.
3. Clause table (the driver modes are fixed here; T7b1 builds `p2_mod3_demo.py`, T7b2 builds `p2_mod3_views.py`; each mode prints `ok ...` lines and ends with `RESULT <line>`, a miss exits 1):
   | Clause | Call | Notes |
   |---|---|---|
   | 1 | `p2_mod3_demo.py labor` | one server run |
   | 2 | `p2_mod3_demo.py others` | material, general, punch with a photo, RFI, inspection |
   | 3 | `p2_mod3_demo.py refuse` | restricted model (MDL-0002), the three readers |
   | 4 | `p2_mod3_demo.py prefill` | the linked scope and the plain scope |
   | 5 | `p2_mod3_views.py agent` | MCP in process as `triage`, accept as a person |
   | 6 | `p2_mod3_views.py snapshot` | upload, re-encode bounds, hidden with the model |
   | 7 | `p2_mod3_demo.py late` | repeated key; `upload_missing`, `too_late` on a punch create with a photo |
   | 8 | `p2_mod3_views.py attach` | `attach-view` replaces the `xref` |
   | 9 | `p2_mod3_views.py nav` | off by default; then on; reverse read GET and the web mirror POST |
   A driver that does not exist yet fails its clause with the shell's own error: that is expected until T7b1 and T7b2 merge. With `CLAUSES` set to a list that excludes a clause, its driver is not called.
4. Everything the shell does itself stays shell: `start_server`, `stop_server`, `drop_pg`, `fail`, `clause`, `want`, `driver`, the throw-away Postgres database, the platform settings scratch copy (copy the awk block), process groups, the trap. No new helper beyond these.
5. End: `P2-MOD3 demo: all clauses passed on <backends> (<CLAUSES>; <n> s)`; any miss prints `DEMO FAILED: ...` and exits non-zero.

## Acceptance
```
just check
bash -n dev/demos/P2-MOD3.sh
just gate tests/tools/test_demo_project_models.py tests/tools/test_demo_project.py
```
Expected: clean; syntax ok; `gate: PASS`. Do not run `just demo P2-MOD3` (the drivers are other tickets); do not run the full generator.

## Tests to add (the first three in `test_demo_project_models.py`, on the existing module-scoped run)
- two scopes on the public model with the pinned titles; the linked one has `link_id` equal to the id of the first `awp.IWP` by key when the run includes `awp`, the plain one has none; the hidden model has no scope;
- a run without `awp` (the existing minimal sections) holds only `SCOPE_PLAIN` and no `link_id`;
- the two constants pinned by value in the existing constants test;
- in `tests/tools/test_demo_p2_mod3_script.py` (no test runs a demo): read `dev/demos/P2-MOD3.sh` and asserts it is executable, starts with `set -euo pipefail` after the header comment, names the nine driver calls of the table (text match), and lists `CLAUSES` default `1 2 3 4 5 6 7 8 9`.

## Report requirements
Standard plus: the generator sections you settled on and why each is there; the grant lines; elapsed seconds of the `models` section; the `bash -n` line.

## Escalation triggers
Stop and report *Blocked* if: the generator needs a section not in the list above or fails with it; a grant line for a module is not found in `P2-MOD2.sh`, `P2-VP1.sh` or `docs/runbooks/accounts-and-access.md`; `handle_add_scope` is refused for a reason not named here; a pin outside Allowed paths breaks.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
