# P2-RT1-T4 — `tl traveler` and `tl assign` read groups

Status: ready (r4 2026-12-17; S4 merged; D26 places the groups in the module packages; D30 makes the review `full`)
Tier: haiku
Kind: ticket
Review: full (the verbs gate on an access word and read under the signed-in viewer)
Labels: cli
Depends on: S4 merged
Branch: `p2/rt1-t4-cli-reads`
Worktree: `/home/user/wt/rt1-t4`

## Haiku-ability check (`01-tiers.md` section 6), r4
1 six files to read: yes. 2 interfaces in the repo (S4 views, `punch_read.py` and `tl_mod_qr/cli.py` as models): yes. 3 two test files and one pin: yes. 4 about 220 lines of code (two files of about 110, print only) and 240 of tests in four files plus two hook lines: borderline yes (every verb is one view call and a print). 5 no Sonnet-table row (reads through the views, the viewer from the session): yes. 6 no schema, no dependency (`tl-cli` already declares both modules), no interface change: yes. 7 yes.

## Goal
`tl traveler ls|show` and `tl assign ls|show|today`: read only, no write verb, plain text under the TUI and CLI display standards (property lines, no ids, `-` for none). Every verb first checks the module word (`route.view` / `assign.view`) for the actor on the project, then reads through S4's views with `session_viewer(db)`. A hidden or missing key prints the one `error: no traveler <key>` / `error: no assignment <key>` (exit 1), as `tl punch show` does.

## Where the code lives (D26; do not deviate)
`route` and `assign` are not in `IN_TREE_SURFACES`, so a `cli_groups` ref may only name the module's own package: code in `packages/tl-modules/route/src/tl_mod_route/cli.py` (`traveler_app`) and `packages/tl-modules/assign/src/tl_mod_assign/cli.py` (`assign_app`), as `tl_mod_qr/cli.py` does (it imports `tl_cli.derive_support` and `tl_cli.session`; no dependency line). Hook: in each `module.py` one line `cli_groups=("tl_mod_route.cli:traveler_app",),` (assign: `("tl_mod_assign.cli:assign_app",)`) placed directly after `offline_drafts={},` (T0a adds `read_routers` after `commands=`; keep them apart so the merge is clean). The group name comes from the attribute (`traveler_app` is `traveler`, `assign_app` is `assign`).

## Verbs and output (copy `punch_read.py` for `enter`, `require_view`, options and `ls` shape)
- `tl traveler ls --project P [--state S] [--subject KEY] [--limit N]`: `travelers: <total>`, then per row `<key>  <state>  <steps_confirmed>/<steps_total>  <route_id> v<route_version>  <subject_key>` (`cell(...)`, `-` for none). `--state` is one of `Open`, `In progress`, `Complete`, `Closed`, `Void` (a usage error otherwise, as punch does). View: `traveler_list(conn, scope, state=, subject_key=, limit=, viewer=)`.
- `tl traveler show KEY --project P`: `traveler <key>`, `state  <state>`, `route  <route_id> v<version> (<route_package>)`, `item  <subject_key>  <subject_title>`, `place  <location_ref>`, `steps  <n> of <m> confirmed`, then one line per step in file order `  <name>  <state>  <quantity>/<quantity_planned> <unit>` (`-` for none; a held step adds `  held: <held_reason>`, a refused one `  refused: <refused_reason>`). No ids, no hashes, no inspection or assignment ids (keys are fine). View: `traveler_detail`.
- `tl assign ls --project P [--state S] [--assignee user:X] [--on YYYY-MM-DD] [--limit N]`: `assignments: <total>`, then `<key>  <state>  <assignee_id>  <window_start> to <window_end>  <lines_total> lines  <traveler_key>`. `--state`: `Offered`, `Accepted`, `Done`, `Confirmed`, `Cancelled`; a bad `--on` is a usage error. View: `assignment_list`.
- `tl assign show KEY --project P`: `assignment <key>`, `state`, `assignee`, `window  <start> to <end>`, `shift`, `place`, `offered by`, `accepted`, `done`, `confirmed  <by>  <at>`, `cancelled  <reason>`, then per line `  <line_no>  <step_name or text>  <step_state>  <qty> <unit>`. View: `assignment_detail`.
- `tl assign today --project P [--day YYYY-MM-DD]`: the actor's own open assignments (`my_work_today(conn, scope, <checked actor>, <day>, viewer=)`; `--day` defaults to `date.today().isoformat()`), `today: <n>` then the `ls` line per assignment, each followed by its lines as in `show`.
Texts are cut with `cell`. The view's `ValueError` (state, day) never escapes: validate first.

## Pins
`packages/tl-cli/tests/test_module_cli_groups.py`: `OLD_GROUPS` gains `"traveler"` and `"assign"` (comments: P2-RT1 T4). Not expected to move, in the gate: `tests/services/test_module_hooks.py`, `tests/services/test_module_conformance.py`, `tests/tools/test_registry_by_hooks.py`, `packages/tl-cli/tests/test_module_cli_collisions.py`. `tests/confidentiality/test_twin_walk.py` does not move (its CLI list is fixed, not read from the groups; if it does, report it).

## Context (read these, nothing else)
`packages/tl-cli/src/tl_cli/punch_read.py`, `packages/tl-modules/qr/src/tl_mod_qr/cli.py` (lines 1 to 60), `packages/tl-cli/src/tl_cli/derive_support.py` (`fail`, `scope_of`, `acting`, `cell`, `service_errors`), `packages/tl-cli/tests/test_cli_punch.py` (lines 1 to 110: the `Cli` class with a signed-in person), `.claude/skills/tui-layout/SKILL.md`, `docs/reports/P2-RT1/S4.md`.

## Allowed paths
`packages/tl-modules/route/src/tl_mod_route/cli.py`, `packages/tl-modules/assign/src/tl_mod_assign/cli.py` (create); the `cli_groups` line of both `module.py`; `packages/tl-cli/tests/test_traveler_cli.py`, `packages/tl-cli/tests/test_assign_cli.py` (create); the `OLD_GROUPS` pin; `docs/reports/P2-RT1/T4.md`. Do not edit `tests/confidentiality/test_rt1_walk.py` (D29).

## Tests to add
Each verb on a world made by `tl_mod_assign.walk_world.WalkWorld` on a file ledger (people, editions, build, classify; fixtures as `test_rt1_walk.py` lines 60 to 90) and `Cli` as in `test_cli_punch.py` (sign in as `rob`, `dora`, `ada`): exact output lines for the open traveler and assignment; empty outputs (`travelers: 0`, `today: 0` on a day outside the window); each filter; `--state` and `--on` usage errors; the walk as the readers that have a CLI session (`user` rob, `controller` dora, `admin` ada): rob's `ls` totals and lists exclude the restricted traveler and assignment, `show` of the restricted key as rob prints exactly what `show` of a never-made key prints (stdout, stderr and exit code, key swapped), dora and ada read both; no output holds a 32-hex id, `SECRET_WORD` (for rob) or a traceback; the word check is called (`require_word` patched to refuse gives `error: forbidden: ...` and no read; a real account without the word only if `grant_module_role` makes one easily, else say so in the report); the groups hold no write verb (`app.registered_commands` names are exactly `ls`, `show`, and `today` for assign).

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-cli/tests/test_traveler_cli.py packages/tl-cli/tests/test_assign_cli.py packages/tl-cli/tests/test_module_cli_groups.py packages/tl-cli/tests/test_module_cli_collisions.py packages/tl-cli/tests/test_cli_punch.py tests/services/test_module_hooks.py tests/services/test_module_conformance.py tests/tools/test_registry_by_hooks.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T4: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T4.md` (deviations first, at most 60 lines).

## Gates and approvals
No MCP tool, no API route, no word.

## Escalation triggers
Stop and report *Blocked* if: a view differs from the S4 signatures; module load refuses the hook ref; a verb needs a write or a word not named here; a file outside Allowed paths must change (a consequential pin is the one exception); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D26 (hooks name the module package), D29 (own test files), D30 (review full), r4.
