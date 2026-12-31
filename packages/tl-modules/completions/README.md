# tl-mod-completions

Systems, subsystems and the turnover traveler (ADR-0090), on the module kit
(`docs/build-spec/module-kit.md`).

- Fields: `schema/modules/completions/system.yaml` and `events.yaml`.
- Behaviour: `schema/modules/completions/kit.yaml`; `just gen` writes `src/tl_mod_completions/_kit.py`.
- `handlers/create.py`: `CreateSystem`. `traveler_subject.py`: what a route reads of a system.
- `members.py`: the member read and the ITR plan. `handlers/members.py`: `AssignMembers`,
  `RemoveMembers`, `GenerateItrs`. The first two ask `completions.system.edit` and no engineering word:
  they write the member link as the module (ADR-0090 d4).
- `holds.py`: what holds the certificate (`checks_of`, `blockers`). Runbook: `docs/runbooks/completions.md`.
- `attest.py`: what a certificate signature covered, counts and a fingerprint kept in the signing event.
  Counts already stored stay in history when a covered record is restricted later; the record page then
  shows `n/a`, the history still holds the numbers.
- Agent tools `propose_system` and `propose_members`: `packages/tl-mcp/src/tl_mcp/completions_tools.py`.
- What the tests need to know: `src/tl_mod_completions/testing.py`.
- Package of the turnover route and walkdown form: `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml`.
