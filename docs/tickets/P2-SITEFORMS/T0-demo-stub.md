# P2-SITEFORMS-T0: `dev/demos/P2-SITEFORMS.sh`, the dispatcher, the world module and their text test (every clause red)

Status: ready (r1 2026-12-20)
Tier: haiku
Kind: ticket
Review: lite (a shell script, a dispatcher and a thin helper module with a text test, no access path; precedent P2-FIELD-T01)
Labels: dev, demo
Depends on: none (the script is read by its test, never run)
Branch: `p2/siteforms-t0`
Worktree: `/home/user/wt/sf-t0`

## Haiku-ability check (`01-tiers.md` section 6), run r1
1 files to read: `P2-FIELD.sh`, `p2_field_demo.py`, `test_demo_p2_field_script.py`, `p2_field_world.py` (names only), this ticket: yes (5). 2 the model script, dispatcher and test are in the tree: yes. 3 the test is specified below and written with the script: yes. 4 about 240 lines of shell, 60 of dispatcher, 50 of world, 100 of test, 4 files: yes by coherence (process v3 rule 2; one copy of a model). 5 no builder-table row: yes. 6 no schema, dependency or interface change: yes. 7 a reviewer verifies from the diff and `bash -n`: yes. Not in this ticket: the seed section `siteforms` (ticket T0b, r2), so the script is red at the generator (expected, as P2-FIELD-T01).

## Goal
The P2-SITEFORMS demo exists first and runs red (process v3 3e). `dev/demos/P2-SITEFORMS.sh` (mode 0755) is a copy of `dev/demos/P2-FIELD.sh` re-pointed at the ten clauses below; `dev/demos/p2_siteforms_demo.py` is the dispatcher: it knows the ten clause names and the module that holds each, none of which exists yet, so every clause fails with a fixed `RED` line until the units write them; `dev/demos/p2_siteforms_world.py` is the thin shared helper module (constants, re-exports of the P2-FIELD world and the RT-1 helpers).

## Brief references (pasted; README "Demo")
Ten clauses, each `PASS clause N: <RESULT>` printed only after its driver call passed, on both backends; message legs on the fake SMS and the fake chat, with the injected clock:
```
 1 define      2 kinds      3 distribute  4 lookup   5 permit
 6 confirm     7 stop       8 hidden      9 webonly 10 cost
```
Titles for the header comment: 1 define: a format 3 template is pasted, problems are listed by field id, a controller publishes it, a code `PTW` and a choice label `Stop work` on a message template are refused; 2 a permit kind is data: `co.throughline.permits@1.0.0` lists six kinds, the stage forms are read-only, `co.acme.permits@1.1.0` adds `roof_access`, a pack naming an unknown flag is refused; 3 distribute and fill on a phone: `daily-prestart` to `role:foreman`, each shift, due 06:30, web and message, numbered `P200-PSC-0001`, the "form due" text at 06:30; 4 lookup: a scaffold key on a restricted IWP and a missing key are refused with the same text, a readable scaffold is accepted, a re-classed one shows `not available`; 5 a permit by text end to end (request, approve, issue on the web, sign-on in chat, hand-back, close); 6 confirm guards (wrong codes, a bare `Y`, a redelivered `YES`, idle 30 minutes, `that changed`, web link for issue forms); 7 `STOP` and `HALT` win inside a fill; 8 hidden equals missing (same line, same length, no fill row, no event, same 404 bytes, equal counts); 9 web-only forms (signature, `answer_class: restricted` cannot list `message`); 10 cost (the hard stop gives one line with the web link; every prompt and reply is metered).
People: author `jdoe`, controller `lhartmann` (holds `forms.template.publish` and `forms.distribute`), foremen `rgarcia` (SMS) and `cbrooks` (web), worker `pnair` (chat), approver `lchen`, permit authority `mokafor`. The seed section `siteforms` (T0b) creates `jdoe`; the others are roster people (`core`, `channel` sections).

## Interfaces (fixed here)
Driver CLI: `uv run python dev/demos/p2_siteforms_demo.py <name>` where `<name>` is one of the ten words above. Each prints `ok ...` lines and a last line `RESULT <line>`; a miss exits 1. `--list` prints the ten names in order, one per line, exit 0. An unknown name prints `unknown clause` to stderr, exit 2. One module per clause, written by the unit that turns it green, named `p2_siteforms_c<NN>_<name>` (`p2_siteforms_c01_define`, `p2_siteforms_c02_kinds`, `p2_siteforms_c03_distribute`, `p2_siteforms_c04_lookup`, `p2_siteforms_c05_permit`, `p2_siteforms_c06_confirm`, `p2_siteforms_c07_stop`, `p2_siteforms_c08_hidden`, `p2_siteforms_c09_webonly`, `p2_siteforms_c10_cost`). Each exposes `CLAUSES: dict[str, Callable[[], str]]`; a callable prints its `ok` lines and returns the RESULT text, raising `AssertionError` on a miss. (A clause several units own, such as 3, 5, 8 and 9, holds one `leg_<unit>` function per unit and the clause function runs the legs it has.)
```python
CLAUSE_MODULES: dict[str, str]  # name -> module name, the mapping above
def run(name: str, import_module: Callable[[str], Any] = importlib.import_module) -> int:
    """0 on pass; 1 with `RED <name>: driver module <module> is not written yet` on stderr when the
    module is missing (ModuleNotFoundError whose .name is that module), or on AssertionError."""
def main(argv: list[str]) -> int: ...
```
`p2_siteforms_world.py` (standard library plus the two imports below; no clause code):
```python
PROJECT = "P200"; SCOPE = f"project:{PROJECT}"; ZONE = "America/Toronto"
PEOPLE = {"author": "jdoe", "controller": "lhartmann", "sms_foreman": "rgarcia", "web_foreman": "cbrooks",
          "chat_worker": "pnair", "approver": "lchen", "authority": "mokafor"}
FORM_CODES = {"prestart": "daily-prestart", "hot_work": "ptw-hot-work-request",
              "sign_on": "ptw-sign-on", "hand_back": "ptw-hand-back", "jha": "job-hazard-assessment"}
PASSWORD_ENV = "P2_SITEFORMS_PASSWORD"
# re-exports (names only, no copy): from p2_field_world import Api, Clock, World, check, miss
# and from p2_rt1_world import refused, json_of  (open both files to confirm the names exist; if a name is
# missing from one, import it from the other and say so in the report)
```

## Steps
1. Copy `dev/demos/P2-FIELD.sh`; rename `P2_FIELD_*` to `P2_SITEFORMS_*`, header comment as above (clause list, driver, `CLAUSES`, `TL_DEMO_BACKENDS`, people), `CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"` and the validation case for 1 to 10, `PROJECT=P200`.
2. Keep the seed list in one variable near the top: `SECTIONS="core,engineering,documents,correspondence,awp,schedule,constraints,release,materials,quality,permits,requisitions,scaffold,weekly,progress,route,forms,channel,siteforms"` (check the model's list and the order in `dev/seed/demo_project/registry.py`; `siteforms` does not exist yet, so the generator step fails: expected, the demo is red; T0b adds it). Sign in `jdoe lhartmann rgarcia cbrooks pnair lchen mokafor`.
3. `export TL_CHANNEL_FAKES=1` beside the other exports. Keep the server start, process groups, throw-away Postgres, `quiet`, `driver` and `want` helpers unchanged.
4. One `if want N; then step ...; driver N p2_siteforms_demo.py <name>; clause N "$RESULT"; fi` block per clause, in order. The closing line reads `P2-SITEFORMS demo: all clauses passed on ...`.
5. `dev/demos/p2_siteforms_demo.py` per Interfaces: standard library only, no import from `tl_*`.
6. `dev/demos/p2_siteforms_world.py` per Interfaces. It must import cleanly in the test environment: the test loads it with `importlib.util.spec_from_file_location` after putting `dev/demos` on `sys.path`.

## Context (read these, nothing else)
`dev/demos/P2-FIELD.sh` (whole), `dev/demos/p2_field_demo.py` (whole), `tests/tools/test_demo_p2_field_script.py` (whole), `dev/demos/p2_field_world.py` (the names near lines 1 to 20 and the `class World`, `Api`, `Clock`, `check` heads), `docs/templates/haiku-report.md`, this ticket. `justfile` `demo` recipe: `bash dev/demos/{{id}}.sh` finds the script by name.

## Allowed paths
`dev/demos/P2-SITEFORMS.sh` (create, mode 0755), `dev/demos/p2_siteforms_demo.py` (create), `dev/demos/p2_siteforms_world.py` (create), `tests/tools/test_demo_p2_siteforms_script.py` (create), `docs/reports/P2-SITEFORMS/T0.md` (create). Nothing else.

## Tests to add (`tests/tools/test_demo_p2_siteforms_script.py`, as the P2-FIELD test)
- The script exists, is executable with mode 755, starts with `#!/usr/bin/env bash`, and has `set -euo pipefail` as its first code line after the header comment.
- `DRIVER_CALLS` holds the ten strings `p2_siteforms_demo.py define` ... `p2_siteforms_demo.py cost`; each is in the script text, in order.
- `CLAUSES="${CLAUSES:-1 2 3 4 5 6 7 8 9 10}"`, `for backend in ${TL_DEMO_BACKENDS:-sqlite postgres}` and `export TL_CHANNEL_FAKES=1` are in the text; `bash -n` passes; the text contains `siteforms` once in `SECTIONS`.
- Driver: `--list` prints exactly the ten names in order (subprocess, exit 0); an unknown name exits 2 with `unknown clause` on stderr; `run("define", import_module=raiser)` where `raiser` raises `ModuleNotFoundError(name="p2_siteforms_c01_define")` returns 1 and stderr holds `RED define`; a fake module whose `CLAUSES` has the name and returns `"x"` makes `run` return 0 and print `RESULT x`; `CLAUSE_MODULES` values are exactly the ten module names above. No test pins that a real clause is red.
- World: the module loads; `PEOPLE` has the seven roles; `FORM_CODES` has five codes; no name is defined twice.

## Acceptance
```
just check
mkdir -p .gate && just gate tests/tools/test_demo_p2_siteforms_script.py tests/tools/test_demo_p2_field_script.py | tee .gate/summary.txt
```
Expected: `gate: PASS`; `just check` clean. The script is not run. Commits `P2-SITEFORMS-T0: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report at `docs/reports/P2-SITEFORMS/T0.md` (deviations first, at most 15 lines).

## Decision envelope
D? the dispatcher accepts `--list` only as the first argument, default yes. D? the `RED` line goes to stderr, default yes. D? a name missing from `p2_field_world` is imported from `p2_rt1_world`, default yes, said in the report.

## Escalation triggers
Stop and report *Blocked* if: the model script has no place for the dev flag; `just demo P2-SITEFORMS` would not find the script; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
