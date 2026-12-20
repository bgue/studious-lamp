# ADR-0081 — Permit kinds are package data; the permit lifecycle stays one typed state machine

Status: accepted (owner defaults, 2026-12-20)
Date: 2026-12-19
Deciders: orchestrator (draft by the site-forms design); the owner decides. A safety module's schema is rewritten (an
enum becomes a code with a package pin), a new package section, a new command, event and access word: human gates
(§25.5: schema, contractual and safety workflow, security review) and APPROVALS lines before each merge.
Brief sections: §7.1, §9 M3, §9 M5, §25.5. Builds on ADR-0016, ADR-0031 (decisions 2, 12, 14), ADR-0032 decision 9,
ADR-0034, ADR-0040, ADR-0043 (packs), ADR-0080. Design: `docs/build-spec/module-designs/site-forms.md` section 3;
`docs/build-spec/module-designs/permits.md` sections 3 and 4.

## Context
Permit types are an enum in `schema/modules/permits/permit.yaml` and a file `schema/fixtures/permits/types.yaml` read
from the source tree (`types_table.py`). A company cannot add "roof access" or split LOTO from general isolation
without a schema change and a release. The owner asked that a permit type be "a form definition plus a workflow
binding rather than a hard-coded module". ADR-0031 rejected "permits as configured forms with a generic workflow"
because safety rules must stay code under review. Both hold if what varies per kind is data and what guards work is
code.

## Decision
1. **A kind is a row of a `permits.kinds` section of a schema package**: `code`, `label`, guard flags from a closed list
   (`gas_test`: `none` or `before_issue`; `isolation`: `none` or `verified_before_issue`; `validity`: `shift` or
   `days:2` to `days:7`), and stage form codes (`request` required, `issue` required, `sign_on` and `hand_back`
   optional) that name Published forms of the same package. Published and adopted through the registry as other packs.
2. **The permit lifecycle is unchanged code.** States, separation of duties, issue guards, shift revalidation, lapse,
   suspend and resume, `HALT`, the offline tightening list, isolation and gas-test records and the computed gas result
   stay in `permits`. A kind cannot add a state, a guard or a stage; that is code and an ADR. A Route never drives a
   permit's own lifecycle.
3. **Precautions are the kind's issue form**: `yes_no_na` questions with `fails_when: no`. `IssuePermit` refuses unless
   every one is ticked, as today; the form source pins the issue form, not a type table.
4. **The request form** holds reserved ids `for_record` (a `record` lookup to an IWP or scope item), `area`, `work` and
   `window` (`this_shift`, `next_shift`), mapped to the typed fields of `RequestPermit`; other answers are stored on
   `Permit.Requested` with the template pin. Stage forms have `answer_class` `internal`; a permit has no class of its
   own and is hidden through its subject.
5. **Sign-on is a typed command**, `SignOnPermit` (word `permits.signon`, user, never proposed), writing
   `Permit.SignedOn` `{person, shift, template pin, answers}` on an Active permit. In v1 it counts toward no guard. A
   public poster sign-on stays attendance only (ADR-0032 decision 9).
6. **Rewrite, not migration (ADR-0034).** `PermitType`, `types.yaml`, `types_table.py` and the template source
   `permits.PermitType` are removed; `permit_type` becomes `permit_kind` with `kind_package` and `kind_version` on the
   permit; the six rows move to the shipped pack `co.throughline.permits@1.0.0` (`isolation` renamed `loto`, label
   "Lockout and tagout"); fixtures, seed and the event-schema baseline are regenerated once.

## Consequences
- Contracts changed: schema `permits.Permit` (`permit_kind`, `kind_package`, `kind_version`), events
  `Permit.Requested` (`request_pin`, `answers`), `Permit.HandedBack` (`answers`), new `Permit.SignedOn`; command
  `SignOnPermit`; word `permits.signon` (user); package section `permits.kinds` and its publish checks; read
  `GET /permits/kinds`. `permits.md` sections 3 and 4 get a dated pointer to this ADR. No `SUBJECT_LINKS` change.
- Offline classes unchanged: `permits.Permit` `none` with the tightening list of ADR-0031 decision 14.
- Gates: schema merge and the safety-workflow gate (owner) on the rewrite; review of the shipped pack's six kinds;
  security review of the sign-on and request paths; the compat baseline break is an orchestrator item.

## Alternatives considered
| Option | Why not |
|---|---|
| Keep the enum, add types by schema change | Every new kind is a release; the owner asked for definitions |
| A kind as a generic workflow or a Route | Guards become skippable or reconfigurable data (ADR-0031 alternative row, ADR-0040 dial) |
| A record type `permits.Kind` edited in the product | A second definition path beside packs, with no publish review; packs already carry routes and forms |
| Kinds in `forms.Template` | The engine owns no lifecycle (ADR-0031 decision 2) |
