"""The reader's lists for today: ``GET /web/p/{project}/today`` (P2-WEB A-S1).

One link per list the reader may open, most with the number of rows of the page it links. Each
count comes from the read that page itself makes, as the reader, so a hidden record is in no count.
A list whose read is refused (``ForbiddenError``) has no entry; a register entry shows only when
``list_registers`` names its slug. The six office lists (proposals, weekly plans, look-ahead,
commercial register, form submissions, tags) have no count: each links when its read is not
refused. Each list is read once. Any other error is not caught.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from fastapi import Request, Response
from tl_api.auth import PRINCIPAL_KEY
from tl_api.routes.route import site_today
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.types import Principal
from tl_mod_permits.names import ACTIVE

from tl_web.app import PROJECT_ID, render
from tl_web.pages import channels, inspections, permits
from tl_web.reads import WebReadClient
from tl_web.webroute import not_found_page, web_router

router = web_router()

#: The most rows the linked pages show; a longer list is counted as ``500+``.
CAP = 500
#: The register entries: slug, list, label.
REGISTERS = (
    ("scaffolds", "due", "Scaffold inspections due"),
    ("issues", "open", "Open issues"),
)


def _read[T](read: Callable[[], T]) -> T | None:
    """What ``read`` gives, or ``None`` when the reader is refused it."""
    try:
        return read()
    except ForbiddenError:
        return None


def _items(count: int, cut: bool = False) -> str:
    """The count in words, with ``+`` when the list was cut."""
    return f"{count}{'+' if cut else ''} {'item' if count == 1 and not cut else 'items'}"


def _entries(request: Request, project: str) -> list[tuple[str, str]]:
    """``(link, text)`` of every entry the reader gets, in page order."""
    principal: Principal = request.scope[PRINCIPAL_KEY]
    client = WebReadClient(request.app.state.ctx, principal, path=request.url.path)
    base = f"/web/p/{project}"
    found: list[tuple[str, str]] = []

    def add(url: str, label: str, count: str | None = None) -> None:
        found.append((url, f"{label}: {count}" if count else label))

    day = site_today(request.app.state.ctx, project).isoformat()
    mine = _read(
        lambda: inspections.listed(client, project, actor=principal.actor, mine=True, today=day)
    )
    if mine is not None:
        rows, cut = mine
        add(f"{base}/inspections?mine=true&day=today", "Inspections today", _items(len(rows), cut))
    live = _read(lambda: permits.listed(client, project, everything=False))
    if live is not None:
        rows, cut = live  # lapsed and suspended permits are live rows too: say how many are Active
        active = sum(row.state == ACTIVE for row in rows)
        add(f"{base}/permits", "Live permits", f"{_items(len(rows), cut)} ({active} active)")
    registers = _read(lambda: client.list_registers(project)) or []
    held = {r.slug for r in registers}
    for slug, list_name, label in REGISTERS:
        if slug not in held:
            continue
        page = _read(partial(client.list_register, project, slug, list_name=list_name, limit=CAP))
        if page is not None:
            count = _items(min(page.total, CAP), page.total > CAP)
            add(f"{base}/registers/{slug}?list={list_name}", label, count)
    work = _read(lambda: client.my_work_today(project))
    if work is not None:
        add(f"{base}/my-work", "My work", _items(len(work)))
    if _read(lambda: client.feed_page(f"project:{project}", limit=1)) is not None:
        add(f"{base}/feed", "Feed")
    if _read(lambda: client.list_travelers(project, limit=1)) is not None:
        add(f"{base}/travelers", "Travelers")
    if registers:
        add(f"{base}/registers", "Registers")
    office = (
        (
            f"{base}/proposals",
            "Proposals",
            lambda: client.list_proposals(f"project:{project}", limit=1),
        ),
        (f"{base}/weeks", "Weekly plans", lambda: client.list_weekly_plans(project, limit=1)),
        (f"{base}/look-ahead", "Look-ahead", lambda: client.list_schedules(project)),
        (
            f"{base}/commercial",
            "Commercial register",
            lambda: client.list_commercial(project, limit=1),
        ),
        (
            f"{base}/submissions",
            "Form submissions",
            lambda: client.list_form_submissions(project, limit=1),
        ),
        (f"{base}/tags", "Tags", lambda: client.list_tags(project, limit=1)),
    )
    for url, label, read in office:
        if _read(read) is not None:
            add(url, label)
    add(f"/web/forms/my?project={project}", "My forms")
    add(channels.PAGE, "Text and chat")
    return found


@router.get("/p/{project}/today")
def today_page(request: Request, project: str) -> Response:
    if not PROJECT_ID.fullmatch(project):
        return not_found_page(request)
    return render(request, "today.html", project=project, entries=_entries(request, project))
