# T6 runbook, module pages, deferred rows, the crew access word

kind: ticket | tier: implementer | review: lite | Branch `p2/register-rt2a-t6` off `p2/register` (T5 merged) | Worktree `/home/user/wt/rt2a-t6`
Size docs only. Owner class: `docs/reference/access-words.md` (words) and the `AGENTS.md` proposal.

## Goal
A person can run crews and assignments from the pages; the deferred list says what is left.

## Context (read these only)
`packages/tl-modules/assign/README.md`, `packages/tl-modules/route/README.md`, `dev/demos/P2-RT2A.sh`,
`docs/reports/P2-RT2A/S10.md`, the rows of `docs/build-spec/DEFERRED.md` naming RT-2a, `docs/templates/runbook.md`.

## Do
- New `docs/runbooks/route-and-assign.md` (at most 90 lines, plain English): form and change a crew (`tl assign form`, `add-member`,
  `end-member`, `set-foreman`, `disband`); offer to a person or crew; accept, decline, counter, answer; on the way, on site, done;
  missed and offer again; who may confirm, and why a crew member never may; "when you are refused" with each fixed text from
  `tl_mod_assign/errors.py` and what to do. State only what the code does; run each `tl` command once with `--help` to check its name.
- One line in `docs/runbooks/README.md`.
- `assign/README.md`: web acts (T3a, T3b, S10), the demo line, status line. `route/README.md`: step guards and crews in two lines.
- `docs/reference/access-words.md`: one row `| `assign.crew.manage` | `controller` | assign |`, value as
  `schema/settings/access-words.yaml`. Add no other row.
- `docs/build-spec/DEFERRED.md`: mark closed (naming the piece) the rows on ConfirmStep under an open line (S1) and the offer page
  filter (T2). Keep the rows on agent tools, agent reads, offline photo window, `form_code`. Add rows: the access words page lacks
  the other `route.*` and `assign.*` words; one replaced assignment can be named by two new offers; a counter rejected and re-made
  with the same days and another shift is answered as seen; web pages show `done_at` for reports as UTC minutes.
- Root `AGENTS.md`: do **not** edit. Put the proposed one-row text ("Crews and assignment states", paths, runbook, demo) in the
  report under `Proposed AGENTS.md row (owner)`.

## Tests
| Rule | Fails if |
|---|---|
| every command and path in the runbook exists | `ls` or `--help` fails |
| refusal texts equal `errors.py` | a text differs |

## Gate
`just check`; `just gate dev/tests`. No list to join.

## Allowed paths
The five doc files above, `packages/tl-modules/{assign,route}/README.md`, `docs/reports/P2-RT2A/T6.md`.
