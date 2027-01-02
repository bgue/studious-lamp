# Report — B-S1: demo of the office pages

Branch `p2/register-web-b-s1`, on `82a70d45f`. One commit: `P2-WEB-B-S1: demo script and driver`.

## Deviations
- Written after the units merged, so it is green; there was no red run.
- No product fault found. Nothing outside the allowed paths changed.
- The driver imports the HTTP helpers and `World` of `p2_web_a_demo.py` (no copy), so the script
  exports `P2_WEB_A_PASSWORD`.
- Clause 6: the seed links no IWP to any activity. The driver links one Issued IWP to the first
  activity of the window (`LinkActivity`, as `lhartmann`), once.
- Clauses 2 and 7: the week is opened by the JSON API, because seed weeks W44 and W45 are not
  closed and the web "Open this week" is then not offered. Commit, Done, Missed and Close are web
  forms. The web Open act is not driven (pinned by the B-S2 tests).
- Clause 3: the seed has no commercial item; the driver raises, issues and assesses one.
- Clause 4 uses seed forms (a sent talk by `cbrooks`, others' drafts, restricted ones).
- Clause 8 known limit: every signed-in person may open all six lists, so "a refused page is not
  linked" cannot be driven over HTTP (`test_web_today.py` pins it).
- No `just gate`: no package or test file changed.

## Changed files
- `dev/demos/P2-WEB-B.sh`, `dev/demos/p2_web_b_demo.py` (new)
- `docs/reports/P2-WEB/B-S1.md`

## Results
| Clause | What passed | SQLite | Postgres |
|---|---|---|---|
| 1 | agent proposals read only; restricted one absent, not counted | PASS | PASS |
| 2 | open week, commitments, PPC | PASS | PASS |
| 3 | value and time bar; plain reader empty and 404 | PASS | PASS |
| 4 | sent form read; drafts and restricted absent | PASS | PASS |
| 5 | tag list opens the record page | PASS | PASS |
| 6 | look-ahead of the picked schedule with IWPs | PASS | PASS |
| 7 | commit, done, missed, close; stale form refused | PASS | PASS |
| 8 | today links the six pages | PASS | PASS |

## Commands
- `TL_DEMO_BACKENDS=sqlite just demo P2-WEB-B`: all passed, 146 s.
- `TL_DEMO_BACKENDS=postgres just demo P2-WEB-B`: all passed, 752 s (the seed alone 697 s, run
  beside `just check`).
- `just check`: exit 0.
- `pyright dev/demos/p2_web_b_demo.py`: 0 errors.
- `pytest dev/tests/test_no_cross_dir_sys_path.py`: 8 passed. No dev test pins this demo's name.

## Mutation check (temporary product edits, reverted; SQLite, clauses 1 and 7)
| Mutant | Result |
|---|---|
| `list_proposals` skips the viewer filter | killed: clause 1, the restricted proposal is a row |
| `weeks.py` does not compare the plan version | killed: clause 7, the stale form answered 200 |
