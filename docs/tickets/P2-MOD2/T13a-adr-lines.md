# P2-MOD2-T13a — five stale lines in the ADRs, the new-module runbook and one code comment

Status: ready (r4; S2 S5 S6 merged; the part of T13 that needs no route: T13b follows S7)
Tier: haiku
kind: ticket
review: lite
Labels: docs
Depends on: S2, S5, S6 (merged)
Branch: `p2/mod2-t13a-adr-lines`
Approver: none (the ADR lines record owner answers that are already in `docs/reports/APPROVALS.md` and the tranche file)

## Goal
Six small text fixes that make the ADRs and the runbook say what is built. Nothing else changes: no decision is reopened, no new rule is written. A reader opening ADR-0023, ADR-0033 or the new-module runbook finds the factory, the guard hook, the accepted status and the right path.

## Brief references (pasted, abridged)
- Owner acceptance: ADR-0033 and ADR-0023 "accepted in full by the owner (2026-12-09)"; ADR-0033 decision 9: "ADR-0023 is accepted as amended here".
- Built (S2 report): `tl_core.locators.contract.LocatorFactory = Callable[[Connection], Locator]`; the entry-point group `throughline.locators` names a factory `(conn) -> Locator`, built per request by `build_locator(conn)`; the contract (Protocol, factory) is frozen at S2's merge (gate 8, owner).
- Built (S6 report): `ModuleSpec.pset_guards: Mapping[str, str]` = `{pset name: "tl_mod_<name>[.sub]:<Attr>"}`; called in `_set_pset_values` after validation and the `NoChanges` check, before the append, in the same transaction; fails closed (a guard that raises refuses with one fixed text); an all-`None` clear skips it; two installed modules naming one pset is a load error. The Models module registers `{"xref": "tl_mod_models.xref_guard:check_xref"}`. Core interface approved by the owner 2026-12-12 (APPROVALS line, S6).
- Owner principle 2026-12-11 (D5): an agent may read what a person holding the same word may read; the viewer filter is the only cap; certification-like words are held by explicit grant only. S5 allow lines: `locations.read`, `models.view`.
- S1 fact: `PackageRegistry.from_directory` reads only the `*.yaml` files at the top of `schema/fixtures/`; the live package is `schema/fixtures/tl.spatial@1.0.0.yaml`; `schema/fixtures/packages/` is not read.

## Edits (exact; each is a replacement of the text named, in the file named)
1. `docs/adr/0033-viewer-host-and-fragment-contract.md`, decision 6 (line 298 to 299): replace `(\`schema/fixtures/packages/\`)` with `(\`schema/fixtures/\`, file \`tl.spatial@1.0.0.yaml\`; amended 2026-12-12: the registry reads only the top of the directory)`. After the last sentence of decision 6 (ends `can be corrected later.`) add one sentence: `A module may name a guard for a pset write (\`ModuleSpec.pset_guards\`, amended 2026-12-12, owner-approved with P2-MOD2 S6): it runs after validation in the same transaction, fails closed, and the Models module registers the \`xref\` guard that refuses a reference to a model the writer cannot read or that is stricter than the record.`
2. `docs/adr/0023-drawings-model-locator.md`, header: `Status: proposed (2026-11-07, ...)` becomes `Status: accepted 2026-12-09 by the owner, as amended by ADR-0033 decision 9 (proposed 2026-11-07; touches confidentiality, so it was a human gate under §25.5)`.
3. Same file, decision 1: after the sentence ending with `-> LocatorPage\`.` add a sentence: `The entry point of group \`throughline.locators\` names a factory \`(conn) -> Locator\` (\`tl_core.locators.contract.LocatorFactory\`), built per request from the request's read connection so a locator may read promoted columns; the Protocol and the factory are the frozen contract (amended 2026-12-12, P2-MOD2 S2, owner gate 8).`
4. Same file, decision 5 (line 35): replace `and an agent sees \`internal\` documents only.` with `and an agent reads exactly as a person holding the same access word would: the viewer filter is the only cap (amended 2026-12-12, owner principle of 2026-12-11; \`locations.read\` and \`models.view\` are agent actions, no Models command is).`
5. `docs/runbooks/new-module.md`: in the hooks table (lines 60 to 63) add one row after `cli.py`: `| \`module.py\` | \`pset_guards\` | \`{"<pset>": "tl_mod_<name>:<guard>"}\`: a guard run on every write of that pset, after validation, same transaction, fails closed. Core allows no second module on one pset. Example: Models guards \`xref\`. |`. Do not touch the other lines. (The text `ADR-0029` in lines 65 and 111 names a different ADR than the one in the tree; leave it and say so in the report.)
6. `packages/tl-modules/models/src/tl_mod_models/names.py` line 40, the comment `#: Access words (...). No agent list names any of them.` becomes `#: Access words (\`schema/settings/access-words.yaml\`). \`models.view\` is an agent action (a read, decided by the word and the viewer filter); no write word is.` Comment only, no code change.

## Context (read these, nothing else)
- the six files named above (read only the lines you edit and their neighbours)

## Allowed paths
- `docs/adr/0033-viewer-host-and-fragment-contract.md`, `docs/adr/0023-drawings-model-locator.md`, `docs/runbooks/new-module.md`
- `packages/tl-modules/models/src/tl_mod_models/names.py` (the one comment)
- `docs/reports/P2-MOD2/T13a.md` (create)
Not allowed: any other file, any code, `AGENTS.md`, the generated docs.

## Acceptance
```
just check
just gate packages/tl-modules/models/tests/test_module_spec.py
```
Expected: clean; `gate: PASS`. Run each once and paste the last lines.

## Tests to add
None (text only). Report: the diff stat, and for each of the six edits one line `done` or why not; the `ADR-0029` mismatch noted.

## Escalation triggers
Stop and report *Blocked* if: the quoted text is not found where named (name what is there); an edit needs more than one sentence; a pin or doc test fails on the wording.

## Blocked
(implementer writes here)

## Decision
r4 supervisor: ADR-0029 in the plan row is a different ADR (delegation by policy); the `pset_guards` line goes to ADR-0033 decision 6 (its home: the `xref` write) and to the new-module runbook (the hook table). Raised to the orchestrator as Q9.
