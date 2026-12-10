# P2-VP2-T32 — regenerate two TUI snapshots that lag merged P2-VP2 changes (done-gate r10)

Status: ready (r10, supervisor)
Tier: haiku
review: lite
Labels: tests
Depends on: S3, S4 merged (both are)
Branch: `p2/vp2-t32-snapshots`
Approver: none (test data only; no source, schema or pin line changes)

## Goal
Two TUI snapshots were recorded before P2-VP2 and no longer match the screen. Both differences are the expected, known ones. Regenerate exactly these two and nothing else.

1. `test_snapshots_settings.py::test_the_settings_list_snapshot` (120x40). The list is longer: S3, S6 and S2 added settings rows (`ui.web.viewer_pane`, `ui.web.viewer_navigation`, `viewer.*`, the photo slot rows), below the fold. The visible rows keep their text. Only the scrollbar thumb moves.
2. `test_module_roles_log.py::test_the_module_roles_log_snapshot_170x40`. S4 added the Models module, which has a derived role row.

The 80x24 roles snapshot and the change-form snapshot pass today and stay untouched. `correspondence.view` (T14b) is an access word, not a settings row and not a module: it appears on neither screen.

## Expected snapshot diff (text view, `-` old, `+` new; the reviewer checks the report against this, nothing more may differ)
Settings list, two lines only (scrollbar cells, the thumb moves one row up and changes glyph):
```
- awp.constraint.auto_raise                  true                 bool      Default
- awp.constraint.default_owners              []                   list      Default   ▁▁
+ awp.constraint.auto_raise                  true                 bool      Default   ▅▅
+ awp.constraint.default_owners              []                   list      Default
```
Module roles log 170x40:
```
- Amy A    Documents    Superuser  Boss B      2026-10-09 10:00 │15 of 15 modules
+ Amy A    Documents    Superuser  Boss B      2026-10-09 10:00 │16 of 16 modules
+ │Models          user (derived)          (one new row after line 16 of the screen text)
- │                                        (one trailing blank bordered line less, line 38)
```
If a row other than these appears or disappears (a changed setting name, a role, a count other than 15 to 16), stop: a real change, not lag.

## Context (read these, nothing else)
- `packages/tl-tui/tests/test_snapshots_settings.py` and `packages/tl-tui/tests/test_module_roles_log.py` (lines 285-310), read only

## Allowed paths
- `packages/tl-tui/tests/__snapshots__/test_snapshots_settings/test_the_settings_list_snapshot.raw`
- `packages/tl-tui/tests/__snapshots__/test_module_roles_log/test_the_module_roles_log_snapshot_170x40.raw`
- `docs/reports/P2-VP2/T32.md` (create)

## Steps
1. From the worktree root, once, by exact node ids (never a whole file or directory: `--snapshot-update` on a file deletes the "unused" snapshots of its other tests):
   `.venv/bin/python -m pytest "packages/tl-tui/tests/test_snapshots_settings.py::test_the_settings_list_snapshot" "packages/tl-tui/tests/test_module_roles_log.py::test_the_module_roles_log_snapshot_170x40" --snapshot-update -q -p no:cacheprovider`
2. `git status --short` must list exactly the two `.raw` files. If `snapshot_report.html` shows (tracked file), `git checkout snapshot_report.html`.
3. Print the text-level diff of each `.raw` (an SVG) with this script, saved outside the repo, run with `.venv/bin/python -I <script> <path>`; paste its output in the report:
```python
import re, sys, html, subprocess, difflib
def text(s):
    rows = {}
    for m in re.finditer(r'<text[^>]*?x="([\d.]+)" y="([\d.]+)"[^>]*>(.*?)</text>', s):
        rows.setdefault(float(m.group(2)), []).append((float(m.group(1)), html.unescape(re.sub(r"<[^>]+>", "", m.group(3)))))
    return [("".join(t for _, t in sorted(rows[y]))).replace("\xa0", " ").rstrip() for y in sorted(rows)]
old = subprocess.run(["git", "show", "HEAD:" + sys.argv[1]], capture_output=True, text=True).stdout
print("\n".join(difflib.unified_diff(text(old), text(open(sys.argv[1]).read()), lineterm="", n=0)))
```
4. Compare it with "Expected snapshot diff" above. Differences: stop (Escalation).
5. Run the same two node ids again without `--snapshot-update`: both pass.

## Acceptance
```
.venv/bin/python -m pytest "packages/tl-tui/tests/test_snapshots_settings.py::test_the_settings_list_snapshot" "packages/tl-tui/tests/test_module_roles_log.py::test_the_module_roles_log_snapshot_170x40" -q -p no:cacheprovider
just gate packages/tl-tui/tests/test_snapshots_settings.py packages/tl-tui/tests/test_module_roles_log.py
```
Expected: `2 passed`; `gate: PASS`. (`just check` has nothing to check: no code changed; run it anyway once.)

## Tests to add
None (the two regenerated snapshots are the tests).

## Report requirements
Standard report, at most 30 lines; first line deviations or none. Paste both text-level diffs in full (they are short). A reviewer must read these diffs and match them to the expected lines: the raw `.raw` diff is about 190 lines of SVG and says nothing by itself.

## Escalation triggers
- Any difference in the text diff beyond the expected lines; a third file changed; either test fails after regeneration.

## Blocked
## Decision
