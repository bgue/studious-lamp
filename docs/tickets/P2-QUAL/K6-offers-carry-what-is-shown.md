# P2-QUAL K6: an offer carries what the person is shown   kind: piece   review: full + security   tier: builder

Base and branch `p2/register-q3b` (worktree `/home/user/wt/register-q3b`), before Q3b steps 1 to 5. Answers Q3b's report B1 and B2 (decisions D17, D18 in `STATE.md`).
Contract: `tl_core/actions.py` (P1-UX2), ADR-0051 d3, D16: a person signs what they were shown and no more.
**Not touched:** `packages/tl-modules/models/**`, `tl_core/viewer`, viewer pages, `test_web_imports.py`; the kit's declaration format (`tl_schema/kit`), its generator, `kit.yaml`. No baseline, pin or snapshot refresh.

## Build
1. `ActionOffer` gains two optional fields, both empty by default:
   - `shows: list[str]`: lines the person reads before acting (at most 20, each at most 300 characters, one line of plain text);
   - `carries: dict[str, str]`: input name to value, sent back as it was shown (at most 5; a name that is no input of the command is a defect: the screen refuses to open the form).
   The hook that makes the offer runs as the viewer; it writes into both only what that viewer may read. Say so in the docstring. An offer without them is as today, byte for byte on both screens.
2. Web (`tl_web/actions.py`, `action_form.html`): the form is drawn from the offer read for that request: `shows` as a list above the questions, a carried input as a hidden field and not as a box.
   The POST takes the carried value from the form (what was shown), never from the offer it reads again. An action with `shows` or `carries` always opens its form, also when nothing is left to ask. Text is escaped as everywhere.
3. Terminal (`log_actions.py`, `widgets/record_page.py`, `widgets/register_page.py`, and the register log if it runs acts): the same, from the offer the panel or page was drawn with. The dialog shows the lines; `build` gets the carried values with the answers.
   A page that reads its offers again shows the new lines before it can send the new value.
4. API: the fields appear in `GET /records/{id}/actions` and wherever an offer is returned; `openapi.json` regenerated (additions only). The command line does not change: a carried input is an ordinary option there.
5. Conformance (`tl_testkit/kit/conformance.py`, `docs/reference/module-kit.md`):
   - `KitCase.exempt` takes `"<Command> version"` (the act writes another stream) and `"<Command> offers"` (offered by a rule of its own), each with a reason. An exemption that is not needed fails, as the other legs do.
     Without the version leg the rule holds as now. With the offers leg the lead need not be offered the command, but an offered command is still never refused for state or word.
   - `KitCase.before: Mapping[str, Callable[[KitWorld, str], None]]`: brings the record `make` gives to where that command can run; used by every rule that runs the command. A name that is no act fails.
   Test them as the present legs are tested: on the probe module, each with the rule broken and seen to fail.

## Tests
Web and terminal, on a probe or fake hook: lines shown and escaped (`<b>`, a long line, 20 lines); hidden field not drawn as a box; the value sent is the one shown when the offer has changed since; carries only: the form opens;
a carried name that is no input: refused, nothing sent; an offer without the fields renders as before (existing snapshots unchanged). A value a person alters in the form is only an assertion: the command decides (say so in the docstring).
## Mutants (sentinel plus 4)
POST takes the value from the offer read again; carried input drawn as a box; exemption accepted without a reason; offered-then-refused no longer checked under the offers leg.
## Gates
`flock … just check`; `just gate tests/kit packages/tl-modules/quality/tests packages/tl-modules/scaffold/tests`; the tl-web, tl-tui, tl-api test files that name actions, offers, record pages or registers; `just pins`.
## Stop
A TUI snapshot must change; the declaration format must change; production lines past 200.
Report `docs/reports/P2-QUAL/K6.md`, at most 45 lines.
