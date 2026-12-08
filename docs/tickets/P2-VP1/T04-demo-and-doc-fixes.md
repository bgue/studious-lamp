# P2-VP1-T04 — demo project check, test docstring, report commit line

Status: ready
Tier: haiku
kind: ticket
review: lite
Labels: docs, tests
Depends on: T01c (merged), T03 (merged)
Branch: `p2/vp1-t04-demo-and-doc-fixes`
Worktree: `/home/user/wt/t04`

## Goal
Three one-line fixes from the P2-VP1 reviews. (F1, security review) Demo clause 3 posts `variant=nosuch` to the unknown
project, so it is answered by the missing-row 404 and never reaches the project check; it must post a variant that has a
row. (F3, T01c review) The docstring of the general-form test lists a helper that was removed. (F4, T01c review) The
T01c report's `Commit(s)` line is a placeholder.

## Interfaces (verbatim from repo @b4b9b4d5)
`dev/demos/P2-VP1.sh` line 272 (the only line to change; `variant=labor` is a real `CREATE_UI` row):
```bash
  fetch "$workdir/jar-amy" no-project POST /web/p/-no-such-project/new/RaiseRequisition/form -H "Origin: $TL_DEMO_URL" -H "X-CSRF-Token: $csrf" -d variant=nosuch
```
`packages/tl-web/tests/test_web_create_general.py` lines 3-5:
```
The row is the real ``CREATE_UI`` entry (``("RaiseRequisition", "general")``); nothing here
monkeypatches the table. The helpers (``send``, ``raised``, ``json_message``, ``req_world``) are
copies of the ones in ``test_web_create.py``, kept here so this file imports no other test module.
```
`docs/reports/P2-VP1/T01c.md` line 3:
```
Branch: `p2/vp1-t01c-general`   Commit(s): merge of `p2/vp1` (e3735651), then the retry commit `P2-VP1-T01c: ...`
```

## Context (read these, nothing else)
- the three files named in Allowed paths (only the lines above)
may explore: (none)

## Allowed paths
- `dev/demos/P2-VP1.sh` (line 272 only)
- `packages/tl-web/tests/test_web_create_general.py` (docstring only)
- `docs/reports/P2-VP1/T01c.md` (line 3 only)
- `docs/reports/P2-VP1/T04.md` (create)
Not allowed: any other line of these files, any other file.

## Steps
1. Line 272: replace `-d variant=nosuch` with `-d variant=labor`. Leave the `no-row` fetches (variant=nosuch) as they are.
2. Docstring: delete ``json_message``, from the helper list, so it reads
   ``(``send``, ``raised``, ``req_world``)``. Re-wrap only if a line passes 100 columns.
3. T01c report line 3: replace the text after `Commit(s):` with
   `b75ced56 (form), 5b2f6c09 (report), 1101068b (merge of p2/vp1), b7c5a04b (retry)`.
4. Run the acceptance commands; paste the clause 3 lines.

## Acceptance
```
just check
just gate packages/tl-web/tests/test_web_create_general.py
bash dev/demos/P2-VP1.sh
```
Expected: `just check` clean; gate `PASS`; the demo prints `PASS clause 3` with the line
`the create form of an unknown project` met as 404, which with `variant=labor` can only come from the project check.
Save the gate summary with `| tee .gate/summary.txt`. If the demo needs a server or Postgres that is not up, write
*Blocked* with the first error line and stop; do not edit the demo further.

## Tests to add
None. The demo is the check for F1 and the gate keeps the docstring file importable.

## Report requirements
Standard report (`docs/templates/haiku-report.md`), at most 60 lines. First line: deviations or none. Paste the three
diffs and the clause 3 output lines. Commit `P2-VP1-T04: fix the unknown-project demo check and two doc lines`.

## Escalation triggers
- Clause 3 fails after the change: the unknown-project body differs from the missing-row body, or the status is not 404.
  Write *Blocked* with both bodies' first lines; do not change source to make it pass.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
