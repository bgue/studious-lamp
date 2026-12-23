# P2-SITEFORMS-T1: the definition page `/web/forms/define`

Status: ready (r4 2026-12-21; workflow W4; the stub page module `pages/forms_define.py` and its walk block are committed by S4)
Tier: haiku
Kind: ticket
Review: full (a web route that writes through commands; the commands carry the access words)
Labels: web, forms
Depends on: `p2/siteforms` head (S1 and S4 merged)
Branch: `p2/siteforms-t1`
Worktree: `/home/user/wt/sf-t1`

## Haiku-ability check (`01-tiers.md` section 6), run r4
1 files: `pages/forms_define.py` (stub), `pages/forms.py` (pattern, lines 60 to 120 and 205 to 270), `templates/forms/list.html` (pattern), `walk.py` (the T1 marker), the demo driver `p2_siteforms_c01_define.py`, `tl_core/forms/rules.py` and `message.py` signatures (pasted below): 6 (yes). 2 every interface exists (`DraftFormTemplate`, `PublishFormTemplate`, `validate_questions`, `message_problems`, `command_spec`, `run_command`): yes. 3 named tests and one demo leg decide it: yes. 4 about 250 lines, 5 files: yes. 5 no builder-table row (no access word, no schema; the commands check access): yes. 6 no schema, dependency or public-interface change (new web routes are not in the agent allow-list; `/web` is the browser client, not the API): yes. 7 verifiable from the diff plus the commands: yes.

## Goal
A signed-in person opens `/web/forms/define`, pastes a template as JSON, presses Check and sees the problems listed by question id (or "No problems"), presses Save draft to make a Draft company template, and presses Publish on the saved draft. Demo clause 1 (README): `jdoe` drafts, the administrator `mokafor` publishes (STATE D15: `forms` has no company roles; a refusal of `jdoe` or `lhartmann` publishing is the command's own text, shown as the status line).

Decision (supervisor, r4): the page takes JSON, not YAML. `tl-web` does not declare `pyyaml` and a YAML paste admits alias bombs inside the 64 KiB body cap; the CLI (`tl form publish FILE`) keeps YAML. Say so in the page's one help line ("Paste the template as JSON; to publish a YAML file use `tl form publish`"). Owner may want YAML later (STATE Q10).

## Interfaces (verbatim, abridged)
```python
# tl_core.forms.rules
def validate_questions(fields: list[dict[str, Any]], *, fmt: int = 1) -> list[str]: ...   # one text per problem, each names its question
# tl_core.forms.message
def message_problems(fields, *, answer_class, max_fields=15, max_text_fields=5) -> list[str]: ...
# tl_mod_forms.commands (both company scope; the command's own access word applies)
class DraftFormTemplate: title, format_version=3, fields, form_code?, bound_record_type?, answer_class?, intake?,
                         purpose?, accepts_as?, numbering_code?, channels=["web"]   # extra keys are refused (extra="forbid")
class PublishFormTemplate: template_id: str, expected_version: int | None
# the run pattern of the fill pages (tl_web/pages/forms.py _run_fill, abridged)
spec = command_spec(name); command = spec.model.model_validate({"actor": principal.actor, "source": "web", "scope": "company", ...})
result = run_command(request.app.state.ctx, spec, command, principal=principal, path=request.url.path)   # raises FormsError
# result.stream_id is the template id; result.key is `TPL-0007`. Refusals: `_refused(request, exc)` -> status_fragment(request, str(exc), 409|422)
```

## Steps
1. `pages/forms_define.py` (replace the stub body; keep `router = web_router()`): `Reader = Annotated[str, Depends(guard("forms.read"))]` as in `forms.py`. Routes: `GET /forms/define` (page, no project needed, the company scope); `POST /forms/define/check`; `POST /forms/define/draft`; `POST /forms/define/publish`, each POST with `dependencies=[Depends(csrf.verify)]`, form field `template_json` (at most 60,000 characters, as `MAX_ANSWERS_JSON`; longer is the status line "the template did not come through; reload the page and try again", 422) and, for publish, the hidden field `template_id`.
2. Parse: `json.loads` inside `try` for `ValueError` and `RecursionError`; the result must be an object holding `title` and `fields` (a list of objects); keep only the keys of `DraftFormTemplate` (`title format_version fields form_code bound_record_type answer_class intake purpose accepts_as numbering_code channels`), drop `null` values as `tl form publish` does, and refuse any other key with the status line `the template has a key the page does not know: <key>` (the key name is shown, never a value).
3. Check: `validate_questions(fields, fmt=format_version)`; if `channels` holds `message`, also `message_problems(fields, answer_class=answer_class)`. Show each problem as one list item (autoescaped; Jinja2 default) under "Problems"; none: the line "No problems". Check writes nothing.
4. Draft: build `DraftFormTemplate` (scope `company`), `run_command`; on success show "Saved <key> as a draft" and a Publish form carrying `template_id` (the `stream_id`) and the pasted text; a `FormsError` or pydantic `ValidationError` (use `exc.errors()[0]["msg"]` only, never the input) is the status line.
5. Publish: build `PublishFormTemplate(template_id=...)`; success "Published <key>"; a refusal (a person without the word, a clash with a type code, a message problem) is the status line with the command's own fixed text.
6. Template `templates/forms/define.html` (extends `base.html`; copy the structure of `forms/list.html`; no inline script, no `on*` attribute, no `style=`; the page carries the csrf hidden input as `fill.html` does). One `<textarea name="template_json" rows="24">`; buttons Check, Save draft. Use the existing `status_fragment` for answers if the page posts with `forms.js`-free plain forms: a plain form POST that re-renders the page with the result is allowed and simpler.
7. `packages/tl-web/tests/walk.py`: under the marker line `# --- P2-SITEFORMS T1 rows (/web/forms/define)` add the four entries (key `("GET", "/web/forms/define")` and the three POST paths, value = a reason string like the neighbours: "the definition page shows what the person pasted back, escaped, and the command's own refusal text; no record text; the readers and agents are walked in test_web_forms_define.py").
8. `dev/demos/p2_siteforms_c01_define.py`: add `leg_web_define()` (the clause runs every `leg_` function): as `jdoe` (`world.web(PEOPLE["author"])` or the roster key the file uses for jdoe), GET the page (200), POST check with a template whose `record` lookup type is wrong and read the problem text, POST draft with the corrected one and read the `Saved TPL-` line; as `mokafor` POST publish with the `template_id`; read `GET /forms/templates` as the API to see it Published. Use only the helpers of `p2_siteforms_world.py` and `p2_field_world.py`: `world.web(PEOPLE["author"])` gives a `Web` with `get(path) -> (status, text)` and `post(path, **fields) -> (status, text, headers)` (the csrf token is added); if the page needs a header or a body shape the helper cannot send, say so in *Blocked* (do not edit the world).

## Context (read these, nothing else)
`packages/tl-web/src/tl_web/pages/forms_define.py`; `packages/tl-web/src/tl_web/pages/forms.py` (lines 1 to 122, 205 to 285); `packages/tl-web/src/tl_web/templates/forms/list.html`; `packages/tl-web/tests/walk.py` (lines 325 to 345 and 465 to 471); `dev/demos/p2_siteforms_c01_define.py` (lines 76 to 160); `packages/tl-web/tests/test_web_forms_write.py` (the fixtures only, first 60 lines).

## Allowed paths
`packages/tl-web/src/tl_web/pages/forms_define.py`; `packages/tl-web/src/tl_web/templates/forms/define.html` (create); `packages/tl-web/tests/walk.py` (the T1 block only); `packages/tl-web/tests/test_web_forms_define.py` (create); `dev/demos/p2_siteforms_c01_define.py` (the new leg only); `docs/reports/P2-SITEFORMS/T1.md` (create). Not allowed: `forms.py`, `reads.py`, `routers.py` (the stub is already listed), any module package, `schema/**`, the world module.

## Acceptance
```
cd /home/user/wt/sf-t1
just check
mkdir -p .gate && just gate packages/tl-web/tests/test_web_forms_define.py packages/tl-web/tests/test_web_auth.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_forms_pages.py packages/tl-web/tests/test_web_forms_write.py tests/tools/test_demo_p2_siteforms_script.py dev/tests | tee .gate/summary.txt
CLAUSES="1" TL_DEMO_BACKENDS=sqlite just demo P2-SITEFORMS
```
Expected: `just check` exit 0 except the one owner-held red line `tl_schema.compat --check` (name it, do not touch it); `gate: PASS`; the demo prints `PASS clause 1`. `test_web_auth.py::test_every_parameter_route_is_walked_or_named` must pass with your four entries.

## Tests to add (`packages/tl-web/tests/test_web_forms_define.py`, reuse the fixtures of `test_web_forms_write.py`)
- GET as a reader: 200, the textarea and both buttons, no inline script, no `on*` attribute, the standard `/web` headers; an agent token gets the closed guard's answer (copy the assertion of `test_web_forms_pages.py`).
- Check: a template with a `record` question and no `lookup` lists the problem naming the question id; a clean one says "No problems"; nothing is written (no `Template` row added).
- Check with `<script>alert(1)</script>` as a question text: the page shows it escaped.
- Draft then publish as an administrator: both succeed and the template is Published; publish as a plain `user` answers the command's own refusal text as the status line and the template stays Draft.
- Not JSON, a JSON list, an unknown key, a body over 60,000 characters, a missing csrf token: each the fixed line or the csrf refusal, nothing written.
- A refusal never echoes a pasted value (use a distinctive marker in a field text and assert it is absent from the refusal page).

## Report
`docs/reports/P2-SITEFORMS/T1.md`, at most 30 lines; deviations first; the demo's last 3 lines; candidate learnings.

## Escalation triggers
Stop and write *Blocked* if: a command refuses `jdoe` drafting (an access question: orchestrator and owner); `run_command` needs a project for company scope; `walk.py` needs an edit outside the T1 block; the page needs a script (it must not); the diff passes 400 lines.

## Blocked
(implementer writes here)

## Decision
(supervisor writes here)
