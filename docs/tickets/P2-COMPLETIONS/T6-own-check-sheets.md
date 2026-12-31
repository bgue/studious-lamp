# P2-COMPLETIONS-T6 — runbook: the company's own check sheets (Q27)

Status: ready | tier: implementer | kind: ticket | review: lite | Branch: `p2/register-comp-t6`

## Goal
The completions runbook says how a company puts its own check sheets in place of the samples. Nothing is built: a
schema package carries forms and routes, and publishing it writes the form templates.

## Facts to write (checked at planning; paste, do not re-derive)
- The sample `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml` is never loaded by itself. A company copies it,
  writes its questions, and drafts, submits, approves, publishes and adopts it (`schema-package-change.md`, "Registry
  lifecycle").
- Keep the route ids (`subsystem-turnover` is looked up by id), the `applies_to` class codes and the step `sign` word.
- Never adopt two packages that both hold `subsystem-turnover` (subsystem create is refused) or an ITR route for the
  same class (generate is refused). So after the sample was adopted, publish a new version under the same package name.
- A form code belongs to one package. A changed question means: form `version` + 1, the step's `evidence.version` + 1,
  route `version` + 1, package version + 1. A different package name after ITRs exist leaves them "on another route".
- Publishing retires the old form template for every project at once. Change sheets before ITRs are generated; else
  adopt, then `tl traveler reconfigure` each unfinished ITR traveler.
  A step already recorded keeps the old version of the sheet.
- The walkdown keeps the question that fails on `no`: a failed answer holds the signature.

## Context (read these, nothing else)
- `docs/runbooks/completions.md`, `docs/runbooks/schema-package-change.md`
- `dev/seed/demo_project/data/co.acme.completions@1.0.0.yaml`
- `packages/tl-modules/forms/src/tl_mod_forms/handlers/template.py` (lines 440 to 545)

## Allowed paths
`docs/runbooks/completions.md` (one section `Your own check sheets`, at most 30 lines, and the line under "Before you
start" pointing to it), `docs/reports/P2-COMPLETIONS/T6.md`.

## Acceptance
On a scratch ledger: copy the sample, change one question with the four version steps, run every command of your section
and paste the outputs; `tl schema package draft` and `publish` succeed. `just check`.

## Escalation triggers
Stop and report if a fact above does not hold when run (that is a finding, not a wording change).
