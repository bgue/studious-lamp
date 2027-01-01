# P2-WEB A: plan check r1 (on 447eb374d) and the orchestrator's answers

All findings are accepted. "Fix" is what the specs must say after round 2.

| # | Sev | Where | Finding | Fix |
|---|---|---|---|---|
| F1 | HI | A-S2, A-T04 | The record page prints the stored status (`record_text.header_parts`); Lapsed is only derived in `permits/views.py`, so a lapsed permit reads "Active" where the links land | `pages/record.py` is in A-T04: for `permits.Permit` the state line is `get_permit(...).row.state` plus "as of"; no status without the word |
| F2 | HI | A-S4 | `version=None` is weaker than the terminal, which sends `detail.version` (`permit_log.py:306`, `inspection_log.py:238`); a stale Resume could lift a newer suspension | Web rows carry `?version=` like register commands; both logs set `row_version` from the detail. Trap: `action_form` calls `find_base`, which raises for a command outside a register. Test: stale Resume refused. New Sec row |
| F3 | HI | A-T03, A-T04 | `/requisitions` and its panel answer 403 "requisitions.view needs the word", not the one 404; the panel route is in `log.py` | One opt-in `WebLog` class flag (ForbiddenError gives the 404 page, page and panel), landed before the page tickets |
| F4 | HI | A-S1 | Travelers and Feed have no read, so they show to people without the word | Gate on `list_travelers(limit=1)` and `feed_page(limit=1)`; `limit=1` for RFIs, Correspondence, Documents, Requisitions too where they stay |
| F5 | HI | A-T03, A-S1 | "Today" is `date.today()`, the server day; `my_work_today` uses `sitetime.site_day` | One `site_today(ctx, project)` helper in `tl_api`, used by both |
| F6 | HI | A-T01 | `p2_field_world.py` runs on a TestClient, not `tl serve`; its helpers make no inspection, scaffold or issue | Make it a piece; name the world builder of each clause; one world; clause 5 is pinned by existing tests |
| F7 | HI | README | The `next` list and sign-in code need the owner's sign-off | Gate A-G2: the exact pattern list of A-S2 |
| F8 | MD | A-S0 | The walk compares the bytes of two requests; "as of HH:MM" can roll over between them | One line in A-G1 that freezes the page's clock in `test_web_confidentiality_walk.py` |
| F9 | MD | W2 | `present.py` and `tl.css` are edited by several units and are not in "Shared files" | All `present.py` re-exports in A-T02; list both files |
| F10 | MD | A-T02 | The guard of these routes is `document.read` | `_call_view(route, _view_reader, "document.read")`; the `len(MIRRORS) == 77` pin becomes 84 |
| F11 | MD | A-T02, A-T03 | `test_declared_dependencies` scans TYPE_CHECKING imports | Declare `tl-mod-quality` too, or take the types through `tl_api.routes.insp` |
| F12 | MD | A-T03, A-S1 | Cut at 500 by key before the day filter: the newest inspections drop silently, and yesterday's undone ones vanish | `day=today` reads `state="Scheduled"` and keeps `scheduled_for <= today`; "first 500 shown" when cut |
| F13 | MD | A-T03 | "Record result" shows on state alone | Only when `RecordInspectionResult` is in `detail.actions` |
| F14 | MD | A-S2 | The "form is due" text lands on a bare `forms.Distribution` record page | Redirect that type to `/web/forms/my?project=` |
| F15 | MD | A-S2 | The one-use review link (`&fill=`) arrives signed out and is dropped at sign-in: answers sent by text are lost | See OQ1 |
| F16 | MD | A-S3 | A new `.tl-card` rule restyles sign-in, scan, forms and confirm, and the viewer pages load `tl.css` | Use `.tl-feed-item` |
| F17 | MD | A-S1 | The Today link misses `my_work`, `assignment`, `traveler`, `travelers`, `registers`, `forms/my` | One include in those six templates |
| F18 | MD | A-T05, A-S1 | Phone rules cover `.tl-log` only; a tapped row loads its panel below the whole list | Also `.tl-today`, `.tl-home`, `.tl-links`, `.tl-record`; under 600 px the panel comes first and the actions bar is sticky |
| F19 | MD | A-T06 | `assignment_confirm.py` and `confirm.html` print raw `done_at`; the zone is read on every call | Add both; one zone read and a pure formatter |
| F20 | MD | A-T03, A-T04 | Five kinds of reader, not one; the walk world has no permit or inspection | Five readers in both new test files |
| F21 | LO | A-T05 | The model pane's fixed rail (40 px) covers the cards' right edge | A right margin on `.tl-log` when the pane is present |
| F22 | LO | waves | A-T01 depends on A-S0 but shares W0; A-T07 depends on all but shares W5 | Drop the first dependency; A-T06 earlier |

## Scope
- Cut Cancel and Reinspect from A-S4, and hide the "Plan an inspection" button in A (scheduling is in B, so both are dead ends on the web).
- Add to A-T04 a link from a live permit to its hand-back form (`stage=hand_back`).
- `today` drops the desk logs (RFIs, Correspondence, Documents, Requisitions); Registers stays.
- A-S0 becomes a ticket of exact text. A-T07 folds into the DONE round.
- Trim A-T02, A-T03, A-T06 to 6 context files, or say why not.

## Owner points and the default the plan uses
| # | Question | Default |
|---|---|---|
| OQ1 | Should the code of a form started by text survive the sign-in? | Yes, if the code is bound to the person it was sent to and works only for that account; the spec shows where that is checked. If it is not bound: no, and the page says the answers are kept and how to get them |
| OQ2 | May a permit controller resume a suspended permit from a phone? | Yes (the written default of W4, 2026-12-20), with the version check of F2, a reason and a confirm step |
| OQ3, OQ4 | The return list (A-G2), the test lines (A-G1) | Built on the branch; merged only after the owner's yes |
| OQ5 | One extra tap after a text link | Yes (W6) |
| OQ6 | "Button wording" | Dropped: no source |
