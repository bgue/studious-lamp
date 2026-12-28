# P2-QUAL Q3b: step acts from the issue. BLOCKED; only the screen fixes (step 6) are built

## Deviations
- Steps 1 to 5 are not built: no command, handler or offer. Two limits of the kit stop them (below).
- Step 6 is built. Also outside its named files: `record_text.py` and `record_view.py` (the terminal header showed the same `—`), `pages/travelers.py`.
- On the web the generic `Status` row is dropped only when the declared fields are shown (they say the status).

## Blocked
**B1. The kit cannot fill `traveler_version` from a screen (spec step 4 says stop).**
An input has `label, max, pattern, choices, record, in, required, kind, help` (`tl_schema/kit/compile.py`, `input`). Every input becomes a typed box
(`kit_ui._field`). A screen hands `ActionUi.build` the answers, the record id and the issue's version only. The issue's version does not move when a step fact is written.

**B2. The conformance suite refuses a step command (`tl_testkit/kit/conformance.py`; "the kit cannot declare" in the spec's Stop).**
- `commands_work`: every act must move the version of the record it acts on. A step act writes the traveler's stream only. Seen in an uncommitted probe (one command,
  `RecordIssueStep`): `rule commands_work: RecordIssueStep in  did not move the record's version`.
- `offers` (read, not probed: the probe offered unconditionally): the lead must be offered every act in every state. Step 5 withholds Sign, Refuse and Reopen until a step is done.
- `commands_work` also runs each act on the record `make` gives, so `CASE` needs an issue with a done, a finished and a ready step (test route change).

## Decisions needed
| | Question | Proposal |
|---|---|---|
| 1 | How does a screen send the traveler version and show what is signed? | A kit input the screen fills from the register's detail (hidden on both screens), and a computed section with recorder, time and evidence. Touches `tl_schema/kit` (ir, compile, generate), `kit_ui`, terminal register page and log, `tl_web/actions.py`, `action_form.html`. Its own piece |
| 2 | May the suite take an act that writes another stream and is offered by its own rule? | A `KitCase.exempt` leg for each (`<Command> version`, `<Command> offers`), with tests and `module-kit.md`, as Q2 changed `tl_testkit/kit` |

Rejected for 1: an issue event on every step act, so that `expected_version` serves. Facts written by the route commands would not move it, against D16.
If 1 waits: build the five commands with `SignIssueStep` for command line and API only and not offered on screens (2 is still needed).

## Built (step 6)
- `details/quality.py`: the terminal record view and panel say `Status Open` once (read from the register; no row for a reader without its word).
- No `—` in the header state line of an issue, terminal and web. Other types unchanged.
- The web traveler page of an issue has no "Offer work" link.
- Tests: `tl-web/tests/test_web_issue_page.py` (plain and technical, control records), `tl-tui/tests/test_issue_record.py`. SQLite only, as the other screen tests.

## Mutants (on the two new test files; the spec's six guard the unbuilt commands)
Sentinel (issue renderer not registered) killed, 5 fail. 2/2 killed: web keeps the generic row (2), link offered on an issue (1).

## Gates
- `just check` 0. `just gate` on 17 screen test files and `test_issue_kit.py`: PASS, 280 passed, 2 skipped. `just pins` PASS, 252 passed, headroom 13538.
- Not run: `gate-pg`, quality tests as a whole, `tests/kit`, `tests/confidentiality` (no quality, core or kit code changed).

## Permission snapshot
No entry now (no command added). When the commands exist: `RecordIssueStep`, `SignIssueStep`, `RefuseIssueStep`, `ReopenIssueStep`, `WaiveIssueStep`, each
`{"delegation": "excluded:reserved", "module": "quality", "word": "quality.issue.edit"}`; each also needs a line in `tests/tools/proposable_exclusions.toml`
and the name lists (`tests/services/test_insp_s2_rules.py`, tl-api `test_commands.py`, `test_api_proposals.py`).
