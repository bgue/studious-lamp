# P2-FIELD-T10: the thread shows how a message came in: the `via` badge and the system line

Status: ready after S7 merges (r4 2026-12-19; S7 adds `ThreadMessageView.via` and the kind `system`)
Tier: haiku
Kind: ticket
Review: full (a screen text change on a shared thread view, plain and technical)
Labels: tui, web
Depends on: S7 merged. (The web thread tab draws these lines through `tl_web.present.thread_text`, which is `tl_tui.thread_text`; nothing else in the web changes.)
Branch: `p2/field-t10-thread-via-badge`
Worktree: `/home/user/wt/field-t10`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files to read: `tl_tui/thread_text.py`, its test, `tl-tui/README.md` ("Plain and technical display"), `tl_core/threads/contract.py` (the view), the web thread test, this ticket (6): yes. 2 `via` and the kind `system` are in the tree once S7 is merged: yes then. 3 the cases are listed below: yes. 4 about 40 lines of code and 120 of test, 2 files: yes. 5 no builder-table row: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
In the thread text (terminal thread tab, web `?tab=thread`), a message that came in by text or chat says so, and the echo or result line the channel wrote about a text act reads as a system line, in plain and in technical mode. A message without `via` reads exactly as before.

## Brief references (pasted; README demo clause 5; ADR-0037 d17)
`PI-311 handrail fixed` from a bound, opted-in person posts into the record thread with `via` and the binding id and no address; `YES`, `HALT`, `Y` and `STOP` are not posted (their echo shows as a system line); the web thread shows it. The thread never holds or shows an address or a binding id.

## Interfaces (after S7)
```python
class ThreadMessageView(BaseModel):  # tl_core.threads.contract
    via: Literal["sms", "chat"] | None = None
ThreadPage.kinds: list[str]  # now may hold "system"
def message_lines(page: ThreadPage, labels: Labels | None = None, *, technical: bool = True) -> list[str]  # tl_tui/thread_text.py (change)
```

## Steps
1. Plain mode (`technical=False`): the first line of a message with `via` `sms` reads `07:02 Rob Garcia (by text)  <first line>` and with `chat` `(by chat)`; the retracted line keeps no badge (`07:02 Rob Garcia  [retracted]`).
2. Technical mode: `07:02 rgarcia via=sms  <first line>` (the stored word).
3. Kind `system`: the line is `07:02 · <first line>` in both modes with no author (the author is the server), continuation lines indented as for a message, never a badge.
4. Nothing else changes: reminders, summaries, dispatch cards and edited marks keep their forms; the order of suffixes is `(edited)` last.

## Context (read these, nothing else)
`packages/tl-tui/src/tl_tui/thread_text.py` (whole), `packages/tl-tui/tests/test_thread_text.py` (whole), `packages/tl-tui/README.md` (the section "Plain and technical display"), `packages/tl-core/src/tl_core/threads/contract.py` (365 to 385), `packages/tl-web/tests/test_web_TW2.py` (grep `thread`), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-tui/src/tl_tui/thread_text.py`, `packages/tl-tui/tests/test_thread_text_via.py` (create), a thread snapshot only if an existing snapshot test fails for a reason named in the report (then the change is listed, counterpart kept: AGENTS rule on consequential pins), `docs/reports/P2-FIELD/T10.md`. Not allowed: `tl_core`, `tl_web`, `tl_cli` (the CLI thread text is a DEFERRED row), any widget.

## Tests to add (`test_thread_text_via.py`; pages built by hand with `ThreadPage` and `ThreadMessageView`)
Plain: `via` sms and chat badges as above; a message with no `via` is byte-identical to the old line (compare with a copy of the old output for three shapes); a retracted message with `via` shows no badge; a two-line body keeps its indent; an edited message with `via` ends `(edited)`. Technical: `via=sms` form. `system` kind: line form in both modes, no author, no badge, multi-line body indented. No line contains a binding id or a digit run of seven or more (a phone-number scan over every case); an unknown `via` value cannot be built (the model refuses), so no case. Existing `test_thread_text.py` and `test_thread_tab.py` stay green unchanged.

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-tui/tests/test_thread_text_via.py packages/tl-tui/tests/test_thread_text.py packages/tl-tui/tests/test_thread_tab.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T10: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T10.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the badge words `(by text)` and `(by chat)` and the dot of a system line, default as above (the tui-layout rule: a property value in plain words, no code).

## Escalation triggers
Stop and report *Blocked* if: S7 is not merged or `via` is not on the view; a snapshot elsewhere changes for a reason not about thread lines; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D26 (r4, STATE).
