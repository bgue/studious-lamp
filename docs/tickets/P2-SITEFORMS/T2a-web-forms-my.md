# P2-SITEFORMS-T2a: the phone landing page `/web/forms/my`

Status: ready, dispatch now (r5 2026-12-21; W5 with T3, one slot, two worktrees). Tmyc (`d880c0491`, source rows in `my_forms`) and S9 (`c6cce8f09`, the stage and subject pages and its `reads.py` and mirror-test edits) are merged; facts below re-checked against `docs/reports/P2-SITEFORMS/{S9,Tmyc}.md` and the tree at `a6338b26d`
Tier: haiku
Kind: ticket
Review: full (a web route over a confidentiality-adjacent read; one new read mirror and its pins)
Labels: web, forms
Depends on: `p2/siteforms` head (S4, Tmyc, S9 merged: `GET /forms/my` with source rows, stub `pages/forms_my.py`, walk block, the stage and subject pages the rows link to)
Branch: `p2/siteforms-t2a`
Worktree: `/home/user/wt/sf-t2a`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files: `pages/forms_my.py` (stub), `pages/forms.py` (lines 48 to 93 and 132 to 166: `router`, `Reader`, `_project`, `_client`, `_list`, `forms_list`; S9 moved the later lines), `templates/forms/list.html`, `reads.py` (lines 568 to 640, the forms mirrors), `tests/test_web_reads_mirror.py` (lines 60 to 100, 185 to 215), `walk.py` (the T2a marker): 6 (yes). 2 the route `list_my_forms`, `MyFormRow` exist: yes. 3 named tests and one demo leg: yes. 4 about 250 lines in 7 files (page, template, `reads.py`, the mirror test, `walk.py`, the new test, the demo leg; the report is not counted): over the letter of five files, accepted because three are one-line pin edits and the demo leg may be cut to a DEFERRED line if it takes more than one retry (yes, with that note). 5 no builder-table row: yes. 6 no schema, dependency or API change: a read mirror in the web client is not an API change (it calls the existing route function): yes. 7 verifiable from the diff plus the commands: yes.

## Goal
A person opens `/web/forms/my?project=P200` on a phone and sees, in this order: "Due" (distribution rows: the controller's heading, the due time, an Open link), "On your records" (rows of kind `step`: the record key and the form code, an Open link), "Your drafts" (title, a Continue link), or "Nothing is due." Each link is the row's `links.web`. Demo clause 3 (web leg): `cbrooks` sees the distributed `daily-prestart` there; `pnair` (not asked) does not.

What a `step` row is now (Tmyc, S3, S9): `kind` is always `step` for a source row; `label` and `key` are the record key (a permit key, later a traveler key from S8), `form_code` the form, `due_time` is `None`, `links.web` is `/web/forms/for/<key>?project=<P>&stage=<stage>` for a permit stage (S9 opens that page: sign-on and hand-back; one permit can have two rows with the same key and different form codes) or the source's own `web` (`/web/forms/t/<id>?project=<P>&subject=<key>` from S8; S9 part B opens it). A link holds `&`: it must reach the page as autoescaped `&amp;` in `href`. The row has no stage field: show `<label> · <form_code>` so two rows of one key are told apart.

## Interfaces (verbatim, abridged)
```python
# tl_mod_forms.routes (the route this page mirrors; closed to agents)
@router.get("/forms/my", operation_id="list_my_forms")
def list_my_forms(ctx, _actor, project: str, limit: int = 100, offset: int = 0) -> views.Page[my_forms.MyFormRow]
# tl_mod_forms.my_forms
Kind = Literal["distribution", "step", "draft"]
MyFormLinks(web: str, message: bool);  MyFormRow(kind, form_code: str | None, label: str, due_time: str | None, links: MyFormLinks, key: str | None = None)
# tl_web.reads (the pattern to copy, one line each)
MIRRORS: dict[str, str] = {..., "list_form_submissions": "list_form_submissions", ...}
def list_form_submissions(self, project: str, **filters) -> Any:
    return self._call_forms(forms_routes.list_form_submissions, project, project=project, **filters)
```

## Steps
1. `reads.py`: add `def list_my_forms(self, project: str, *, limit: int = 100, offset: int = 0) -> Any: return self._call_forms(forms_routes.list_my_forms, project, project=project, limit=limit, offset=offset)` beside the other forms reads, and the `MIRRORS` row `"list_my_forms": "list_my_forms"`.
2. `tests/test_web_reads_mirror.py`: raise `len(MIRRORS) == 68` to `69` (the file says twin tickets do this in their own ticket) and add the case `"list_my_forms": ((P,), {}, {"project": P})` beside `list_form_submissions` (the equality test then proves the mirror returns what the JSON route returns for the same viewer).
3. `pages/forms_my.py`: keep `router = web_router()`; `Reader = Annotated[str, Depends(guard("forms.read"))]`; `GET /forms/my` (`project` query as `forms.py`; a bad or missing project is `not_found_page`), `run_in_threadpool` over a sync `_page(request, project)` that calls `client.list_my_forms(chosen, limit=100)` through `_client` (copy it from `forms.py` lines 89 to 93; do not import private names from that module) and renders `forms/my.html`. Group rows by `kind`. A link is shown as an anchor only if its `web` value starts with `/web/` (else the row shows the label with no link). No row text is put into any attribute but `href`.
4. `templates/forms/my.html` (create; extend `base.html`; structure of `list.html`): `<h1>My forms</h1>`; the three groups as `<ul class="tl-forms-list">`, each `<li>` the label (autoescaped) and, for a step row, ` · ` and the form code, `<span class="tl-forms-meta">due 06:30</span>` when `due_time`, `text me` hint when `links.message` (the words "also by text"), and the anchor "Open" (draft: "Continue"). The empty state "Nothing is due." A link back to `/web/forms?project=<project>` ("All forms"). No script, no `on*`, no `style=`.
5. `walk.py`: under `# --- P2-SITEFORMS T2a rows (/web/forms/my)` add `("GET", "/web/forms/my"): "<reason>"` in the neighbours' form: "the page lists the viewer's own rows of GET /forms/my: a distribution heading is controller text (never record text), a step row shows a record key the source already filtered for the viewer, a draft shows its template title; the five readers and the agent are walked in test_web_forms_my.py".
6. `dev/demos/p2_siteforms_c03_distribute.py`: add `leg_web_my()` after `leg_u3` runs the distribution (the clause runs every `leg_`; call `ensure_prestart` and the helpers the file has; if `leg_u3` leaves the distribution in place, reuse it, else make the same distribution with your own heading): `cbrooks` GET `/web/forms/my?project=P200` is 200 and holds the heading and an anchor to `/web/forms/t/`; `pnair` GET holds neither and says "Nothing is due.".

## Context (read these, nothing else)
`packages/tl-web/src/tl_web/pages/forms_my.py`; `packages/tl-web/src/tl_web/pages/forms.py` (lines 48 to 93, 132 to 166); `packages/tl-web/src/tl_web/templates/forms/list.html`; `packages/tl-web/src/tl_web/reads.py` (lines 568 to 640); `packages/tl-web/tests/test_web_reads_mirror.py` (lines 60 to 100, 185 to 215); `packages/tl-web/tests/walk.py` (the marker at line 483); `dev/demos/p2_siteforms_c03_distribute.py` (lines 95 to 200); `packages/tl-web/tests/test_web_forms_pages.py` (lines 1 to 60, the fixtures).

## Allowed paths
`packages/tl-web/src/tl_web/pages/forms_my.py`; `packages/tl-web/src/tl_web/templates/forms/my.html` (create); `packages/tl-web/src/tl_web/reads.py` (the one method and the one `MIRRORS` row); `packages/tl-web/tests/test_web_reads_mirror.py` (the count and the case); `packages/tl-web/tests/walk.py` (the T2a block only); `packages/tl-web/tests/test_web_forms_my.py` (create); `dev/demos/p2_siteforms_c03_distribute.py` (the new leg only); `docs/reports/P2-SITEFORMS/T2a.md` (create). Not allowed: `forms.py`, `routers.py`, any module package, `schema/**`, the world.

## Acceptance
```
cd /home/user/wt/sf-t2a
just check
mkdir -p .gate && just gate packages/tl-web/tests/test_web_forms_my.py packages/tl-web/tests/test_web_reads_mirror.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_forms_pages.py tests/tools/test_demo_p2_siteforms_script.py dev/tests | tee .gate/summary.txt
CLAUSES="3" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS
```
Expected: `just check` exit 0 except the one owner-held red line `tl_schema.compat --check` (name it, do not touch it); `gate: PASS`; `PASS clause 3` (its web legs; the message leg and the CLI legs are other items and print their DEFERRED or green lines as the script says).

## Tests to add (`test_web_forms_my.py`; fixtures as `test_web_forms_pages.py`; distribute through `world.call(..., "DistributeForm", ...)` as `test_my_forms.py` does)
- A person in the audience sees the heading, the due time and an Open anchor whose href equals the route row's `links.web`; a person not in the audience sees "Nothing is due." and not the heading.
- A draft shows under "Your drafts" with the template title and a Continue anchor; another person's draft is absent.
- Step rows (monkeypatch `WebReadClient.list_my_forms` to return a `Page` with `step` rows): shown under "On your records" with the key and the form code; two rows of one permit key (a sign-on and a hand-back form) are both shown; a permit-stage row's `web` (`/web/forms/for/P200-PTW-0007?project=P200&stage=sign_on`) renders as an anchor whose `href` holds `&amp;` and nothing unescaped; an anchor whose `web` does not start with `/web/` renders as text only.
- A heading holding `<script>` is escaped; no inline script, no `on*`, no `style=`; the standard `/web` headers.
- An agent token gets the closed guard's answer; a missing or bad `project` is the 404 page with the same bytes as a missing page.
- A hidden record's step row never reaches the page: the stub client returns only what the route returned (assert the page calls `list_my_forms` once and renders no other read).

## Report
`docs/reports/P2-SITEFORMS/T2a.md`, at most 30 lines; deviations first; the demo's last 3 lines; the two pin edits (mirror count, case); whether the demo leg ran or was cut (then one DEFERRED line is the orchestrator's).

## Escalation triggers
Stop and write *Blocked* if: the equality test of the mirror fails (the page must show what the route shows); the guard cannot close agents; a pin outside Allowed paths moves; the diff passes 400 lines.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
