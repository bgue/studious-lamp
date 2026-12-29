# P2-QUAL SR2: fixes of the DONE security review   kind: piece x2   review: full + security   tier: builder

Base `p2/register-t7` @005b56f1b. Two pieces, no shared file: SR2a (`p2/register-sr2a`: F2, F3), SR2b (`p2/register-sr2b`: F1, F4).
Reviewer's probes to read first: `/tmp/claude-0/-home-user-studious-lamp/c1e9f617-74c2-581f-aa0c-d2601bd9e1da/scratchpad/qdone/test_p1.py` to `test_p4.py` (F1, F2 in p1; F3 in p4; F4 in p2, p4). Turn each into a test of the repository.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, `docs/reference/viewer-contract`, viewer pages of tl-web, `test_web_imports.py`, the three shipped route packages, schema, events, commands, access words. No baseline, pin or permission snapshot refreshed: report what would move.

## SR2a: a check never outlives the work it checked (F2, F3 MD)
Today: a step without `sign` is confirmed while the step before it is only recorded, so a deficiency closes on a check of a fix that was refused and redone. And a verification recorded before the work was redone can still be signed.
1. `TravelerSubject` gains `ordered: bool = False`: the steps of such a traveler are confirmed and waived in order. `ISSUE_SUBJECT` sets it. Scope items and register items stay as they are (their steps run beside each other on site).
2. In an ordered traveler `require_signed_before` holds for every step, signed or not (D20 as it is for signed steps everywhere): each included step before it is Confirmed or Waived, else `MSG_BEFORE`.
3. In an ordered traveler a step is not confirmed when an included step before it (`steps_before`) has a `Step.Recorded` later than this step's newest fact of the open attempt: `recorded before <name> (<key>) was done again; refuse it and record it again`. A refusal stays free. A waiver of the step stays free of this rule.
   Order is the traveler's own (`Fact.version`), never a clock. Rule 2 already bars confirming before the redone step is confirmed; rule 3 catches the check recorded earlier.
4. Both rules sit in `check_step`, so `SignIssueStep`, `ConfirmStep` on an issue's traveler, web, API and proposals meet them. An offer never offers what is refused (kit conformance, `issue_steps._signable`, the web traveler page): a stale step is offered to be refused, not signed.
5. A reopened signed step still leaves later signatures standing (STATE Q21, the owner's).
Tests, both databases: the reviewer's F2 and F3 sequences on the shipped NCR and deficiency; CAR effectiveness, calibration disposition, qsr accept once each (parametrized); redone twice; a waived step before; a left-out step before; the refuse-and-record-again way out ends in Closed; a scope item traveler unchanged; offers equal what is accepted.
Mutants: rule 3 compares with `>=` or the wrong step; `ordered` ignored.
Docs: `docs/tickets/P2-QUAL/ADR-AMENDMENTS.md` (the ordered traveler, one paragraph), the reference page of issues or routes that says who may confirm when.
Gates: `just check`; `just gate` on quality, route, assign, techreg tests; `tests/kit`; the API, web, TUI and MCP files that name traveler or issue acts; `just gate-pg` on quality and route; `just demo P2-QUAL`.

## SR2b: route editions follow each other, and a partial rebuild leaves the envelope alone (F1, F4 MD)
**F1.** `load_package_forms` refuses a form whose version is not above the one held, and editions repeat forms unchanged: 1.1.0 and 1.2.0 cannot be published over 1.0.0.
1. A form whose template held by the same package has the same version and the same content is left as it is: no event, no new template, still Published. Same version with other content, a lower version, a code of another origin: refused as today. "Same content" compares what the loader writes (fields, title, channels, format, numbering, answer class, kind data), by the hash the module already has if it covers all of it, else field by field; not the package's text.
2. A held template that was retired by a person or by a later edition is not revived in silence: refused with a text naming the form.
3. Look at every other loader or check a second edition meets (`PackageLoader`s, kinds, checklists, analyse and submit steps, retire of the earlier edition, `submission.py` on drafts) and say in the report what holds.
Tests: 1.0.0 to 1.1.0 to 1.2.0 and 1.0.0 to 1.2.0 published and adopted on one ledger with an open NCR; that NCR keeps its route and is walked to Closed with its forms; a new deficiency and a calibration failure then raise their issues; same version with changed content refused; replay equals live.
**F4.** `tl projections rebuild --only <projector>` replays part of the events; each `touch_record` then sets the envelope's version lower than the ledger has, and the record refuses every later command.
4. One place, not the nineteen copies: after a partial rebuild `cur_core_record` is as it was before it, in every column and row, unless the projector that owns the envelope is itself in the set. Do it inside the rebuild's own transaction, set-based, on both databases, without reading the table into memory.
   If a ledger was already damaged by an earlier partial rebuild, a full rebuild repairs it; say so in the runbook or reference page that names `--only`.
5. The verb's closing check ("subject check: 0 records differ") also says when an envelope version differs from the ledger's stream version (one set-based statement), and then exits non-zero.
Tests: `--only quality_issue`, `quality_inspection`, `quality_punch_item` and one kit module's projector, then a command on a record of each succeeds; envelope rows equal before and after; a table a ledger lacks is still created; a damaged ledger is reported.
Mutants: the envelope restore skipped; the content comparison always true.
Gates: `just check`; `just gate` on forms, schemareg, quality tests, tl-adapters tests; the CLI files of `projections` and forms; `tests/kit`; `dev/tests`; `just gate-pg` on forms, schemareg, quality, tl-adapters.

## Both
Size: about 150 production lines each; past 300 stop and report. Report `docs/reports/P2-QUAL/SR2a.md` or `SR2b.md`, at most 50 lines, no model names.
