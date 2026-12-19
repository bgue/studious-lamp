# Report — P2-RT1-T5b

Branch: `p2/rt1-t5b-demo-script`   Commit: this commit (`git log -2`; code commit is the one before it)

## Deviations
1. Sections seeded: the script passes the full ledger `ORDER` prefix up to and including `route` (core, engineering, documents, correspondence, awp, schedule, constraints, release, materials, quality, permits, requisitions, scaffold, weekly, progress, route). The ticket says "up to and including route" and P2-MOD3 passes a subset, so I took the literal prefix. Slower generator run than P2-MOD3; not measured (script not run).
2. `TL_WEB=on` is set on the `tl serve` start. The ticket does not name it, but clause 4 records formwork "by the web form", which needs the web client. Flagged in Open questions.
3. Password: `P2_RT1_PASSWORD=p200-demo-pass` is exported and fed to `tl login --password-stdin`, as P2-MOD3 does. Review fix (second attempt, F1): the `password_file` step of P2-MOD3 (its definition and the call before each sign-in) is restored, so the password is also written to a file under the throw-away workdir, removed by the exit trap. The header now matches the code. No password on a command line.
4. No role grants and no agent account (the ticket names none). The five people are only signed in.
5. Trailer: the commit ends with `Co-Authored-By: Claude Haiku 5.5` (the model this session runs as) rather than the Sonnet line in the dispatch text, and the session line.
6. `ruff format` reformatted one quoted string in the new test file (single to double quotes); no content change.

## Changed files
- `dev/demos/P2-RT1.sh` (new, mode 755) — 8 clauses, copied server start, process groups, Postgres create/drop, `DEMO FAILED`, `TL_DEMO_BACKENDS` default `sqlite postgres`, `CLAUSES` default `1 2 3 4 5 6 7 8`; calls `driver N p2_rt1_demo.py <name>` for publish, create, offer, record, hold, confirm, credit, hidden.
- `tests/tools/test_demo_p2_rt1_script.py` (new) — 6 tests: mode 755, strict-mode placement, the eight driver calls, `CLAUSES` default, backends default, `bash -n`.
- `docs/reports/P2-RT1/T5b.md` — this report.

## Commands and output
```
$ uv sync --all-packages                 exit 0
$ just check
  ruff check .                           All checks passed!
  ruff format --check .                  (first run: 1 file would be reformatted, fixed; rerun clean)
  ...
  uv run python dev/tools/check_licences.py
  licences ok
  [exited with code 0]
$ just gate tests/tools/test_demo_p2_rt1_script.py tests/tools/test_demo_p2_mod3_script.py
  part 1: exit 0, 10 passed in 0.81s
  gate: PASS
```
The script itself is not run (the driver is T5c), per the ticket.

## Tests added
- `tests/tools/test_demo_p2_rt1_script.py::test_the_script_is_executable`
- `::test_the_script_starts_with_strict_mode_after_the_header_comment`
- `::test_the_script_names_the_eight_driver_calls_of_the_clause_table`
- `::test_clauses_default_to_all_eight`
- `::test_backends_default_to_sqlite_and_postgres`
- `::test_the_script_passes_bash_syntax_check`

## Open questions
- Is `TL_WEB=on` the right switch for the web form in clause 4, or does the T5c driver need `viewer.origin` or the QR `api.public_base_url` set as P2-MOD3 does? Not named in the ticket; I did not add those.
- Clause 4 "QR card" may need a public base URL in the scratch platform settings (P2-MOD3 writes `https://tl.demo.example`). Not done here.

## Learnings
- `just check` takes longer than the Bash tool's 120 s limit here; it had to be run in the background. Plan for that in acceptance runs.
- The ruff format check flags single-quoted strings in test asserts; write them with double quotes.
- The seed `ORDER` in `dev/seed/demo_project/registry.py` is the authority for "up to a section", not the sections list a demo happens to pass.

## Blocked
None.
