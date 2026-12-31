# P2-COMPLETIONS-T7 — demo clauses 9 to 13

Status: ready (2026-12-31, on the S9 branch)
Tier: builder | kind: ticket | review: full | Branch: `p2/register-comp-t7`

## Goal
`just demo P2-COMPLETIONS` shows slice 1b on both databases, continuing from clause 8.

## Clauses (each ends in one `PASS clause N:` line)
| N | What is shown |
|---|---|
| 9 | the signed certificate of clause 6 shows the covered counts and `no change`; `tl report completions` as a viewer lists every ITR step; a person without `completions.view` is refused |
| 10 | withdrawal by a person without the sign word is refused; `rpatel` withdraws with a reason; the page shows it |
| 11 | one verified ITR sheet is voided: recording the walkdown is refused and the page names the tag |
| 12 | `RedoItrs` for that tag, generate, record, verify; walkdown; a confirm without the code is refused; signed again; redo refused while signed |
| 13 | the package as `1.1.0` with one changed pump question is published and adopted; a newly generated pump ITR asks it |

## Context (read these, nothing else)
- `dev/demos/P2-COMPLETIONS.sh`, `dev/demos/p2_completions_demo.py`
- `docs/runbooks/completions.md`
- `schema/modules/completions/kit.yaml` (`WithdrawCertificate`, `RedoItrs`); `docs/reports/P2-COMPLETIONS/{S8,S9,S10,S11}.md`;
  `completions/tests/{test_redo.py,test_withdraw.py,test_attest.py}` for calls and texts

## Allowed paths
`dev/demos/P2-COMPLETIONS.sh`, `dev/demos/p2_completions_demo_b.py` (create, at most 380 lines; import the helpers of the
first file), `docs/reports/P2-COMPLETIONS/T7.md`.

## Acceptance
`TL_DEMO_BACKENDS="sqlite postgres" just demo P2-COMPLETIONS` prints 13 `PASS` lines per database; `just check`.

## Escalation triggers
Stop if a clause needs a change in `packages/`, or the driver passes 380 lines.
