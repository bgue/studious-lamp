# T13 register docs: runbook, reference, package pages   kind: piece   review: full   base: p2/register-t12b
Branch `p2/register-t13`, worktree `/home/user/wt/register-t13`. Documents only. Readers: a document controller or QC lead with no
code knowledge (runbook); a developer or administrator (reference); an agent (package pages).

## Read first
`AGENTS.md`, skill `throughline-docs`; precedent `docs/runbooks/completions.md`, `docs/reference/completions.md`,
`packages/tl-modules/completions/{README,AGENTS}.md`; design `docs/build-spec/module-designs/technical-register.md`;
`schema/modules/techreg/kit.yaml`; `tl_mod_techreg/{errors,names,rules,values,credit_source}.py`, `imports/`, `handlers/`; the demo
`dev/demos/P2-REGISTER.sh` and its three drivers; reports of S3 to S9, S7a, T12b; section "P2-REGISTER" rows of `DEFERRED.md`.

## Files
1. `docs/runbooks/technical-register.md`, at most 120 lines: what the register holds; who may do what (access words by role, as in
   `quality-issues.md`); adopt a pack; import a file (map, plan, apply; what the plan's words mean); create, revise, supersede, void; the
   class of an item and who sees it; travelers for many items, their hold inspections; "CHANGED - check before work" and how it ends;
   how items earn a scope item's progress, and why another way is refused; the report; what to do for each refusal a person meets
   (table `Text | Meaning | What to do`); known limits, those owed before first site use marked so.
2. `docs/reference/technical-register.md`, at most 100 lines: record type and states, events, commands with their words and doors (CLI, API,
   MCP), pack section `item_types`, import mapping and file words, credit arithmetic with the example of demo clause 6, settings, caps.
3. `packages/tl-modules/techreg/README.md` (extend; keep what is there) and a new `packages/tl-modules/techreg/AGENTS.md`, at most 25 lines:
   the rules an agent must not break here (member links are source `rule`; the one unfiltered read; one credit path; revise keeps the
   traveler; class is the item's own), each with the test that holds it.
4. `docs/runbooks/README.md`: one index line. `docs/modules/techreg/README.md` if the module has one (known limits).
Do not repeat what a generated page or an ADR says: link to it.

## Must hold
- Every command in the runbook was run by you on a scratch copy of the demo project, on SQLite, and its output seen. A command that does not
  do what the text needs goes in the report, not around it.
- Every quoted refusal is in the code, character for character; check with a script and say how many.
- The limits of Q23, Q33 and Q34 are told in plain words: a total counts restricted items; the package's history shows who and when.
- Plain words; no ticket ids in the runbook; no model names; no real people or companies.

## Allowed paths
The files above and `docs/reports/P2-REGISTER/T13.md`. No code, schema, demo or test. `AGENTS.md` at the root is the owner's: propose the
row for this package in the report.
## Gates
`uv run python dev/tools/audit_docs.py --package techreg` (no new finding), `just check`, `just gate dev/tests`, one after the other.
## Report
`docs/reports/P2-REGISTER/T13.md`, <= 40 lines: commands run, texts checked, faults found.
