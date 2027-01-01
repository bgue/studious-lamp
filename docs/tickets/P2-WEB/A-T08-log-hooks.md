# A-T08: two log hooks and the page clock

Status: ready | Tier: haiku | review: full | Labels: tui, tests | Depends on: nothing
Branch `p2/register-web-t08` | Worktree `/home/user/wt/web-t08` | no owner gate

## Goal
A log can answer "no access" as the one 404, can show links under its panel, and pages have one patchable clock.

## Do
1. `src/tl_web/log.py`, class `WebLog`: `HIDE_FORBIDDEN: ClassVar[bool] = False`. Import `ForbiddenError` from
   `tl_core.auth.errors`. In the classmethod `page` and in the module route `panel` (`/p/{project}/{log}/panel/{number:path}`),
   when the log class has the flag, a `ForbiddenError` from building the answer returns `not_found_page(request)`; without the
   flag it propagates as now (403 status line).
2. Same class: hook `def panel_links(self, row: Row) -> list[tuple[str, str]]` (url, label; default `[]`). `_selected_context`
   adds `"panel_links"` (`[]` when `row is None`), computed **after** `panel_page(row)`, so a page may reuse its detail read.
3. `templates/panel_body.html`, at the end:
```
{% if panel_links %}<p class="tl-links">{% for url, label in panel_links %}<a class="tl-btn" href="{{ url }}">{{ label }}</a> {% endfor %}</p>{% endif %}
```
4. `src/tl_web/webroute.py` (imports `from datetime import UTC, datetime`):
```python
def page_now() -> datetime:
    """The instant a page prints as "as of": one seam, so a byte-equality walk can hold it."""
    return datetime.now(UTC)
```

## Context (read these, nothing else)
- `log.py`, `webroute.py`, `templates/panel_body.html`, `pages/requisitions.py`, `tests/test_web_requisition_log.py`

## Allowed paths
- `log.py`, `webroute.py`, `templates/panel_body.html`, `tests/test_web_log_hooks.py` (create), `docs/reports/P2-WEB/A-T08.md`

## Acceptance
```
just check
just gate packages/tl-web/tests
```
## Tests to add
With `monkeypatch.setattr(RequisitionWebLog, "HIDE_FORBIDDEN", True)`, a person without `requisitions.view` gets on the page and
on a panel URL the same bytes as for an unknown page (404); without the flag the 403 stays. A subclass or patched `panel_links`
shows its link, escaped, with no `id`.

## Escalation triggers
- The 403 is raised before `page` or `panel` runs (a dependency): stop.
