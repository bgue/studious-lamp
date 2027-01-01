"""The table of web routes the walks go through (``WALK``) and the routes that carry no record text.

Loaded by the ``walk`` fixture of ``conftest.py`` (no sibling imports in importlib mode), used by
``test_web_confidentiality_walk.py`` and ``test_web_plain_walk.py``. A twin ticket that adds a page
adds one entry to ``WALK`` (a route template, the kinds of record text it can carry, and a function
that builds its requests for one record or file); a route with a path parameter that is in neither
``WALK`` nor ``NO_RECORD_TEXT`` fails ``test_every_parameter_route_is_walked_or_named``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

P = "/web/p/P123"
SCOPE_Q = "?scope=project%3AP123"
#: Same length as a real record id, so the 404 for it has the same size as the 404 for a hidden one.
NEVER_ID = "01J00000000000000000000000"
NEVER_FILE = "01J00000000000000000000001"
TABS = ("details", "properties", "history", "links", "trace", "thread", "files")
#: A command in the terminal's action table that no record of these types is ever offered.
UNOFFERED = "RenameTag"

#: record kind -> the key of ``MAY_READ`` a reader needs for it (``None``: every reader reads it).
NEEDS: dict[str, str | None] = {
    "open": None, "open_rfi": None, "open_document": None, "waiting": None, "closed": None,
    "draft": None, "planted": None,
    "restricted": "restricted", "restricted_rfi": "restricted", "privileged": "privileged",
    "bogus": "bogus", "secret_rfi": "secret_rfi", "commercial": "commercial",
    "document": "document",
}  # fmt: skip
FILE_NEEDS: dict[str, str | None] = {"open_file": None, "restricted_file": "file"}
#: The words only the record's own text holds (``tl_mod_correspondence.confseed.TOKENS`` and the
#: subjects of the extra RFIs).
WORDS = {
    "restricted": "RESTOKEN", "privileged": "PRIVTOKEN", "bogus": "BOGUSTOKEN",
    "secret_rfi": "SECRETRFITOKEN", "commercial": "COMMTOKEN", "document": "DOCTOKEN",
    "restricted_rfi": "RESTSECRET", "restricted_file": "FILETOKEN",
}  # fmt: skip
FAMILY = {
    "open": "corr", "restricted": "corr", "privileged": "corr", "bogus": "corr",
    "open_rfi": "rfi", "secret_rfi": "rfi", "waiting": "rfi", "closed": "rfi", "draft": "rfi",
    "restricted_rfi": "rfi", "planted": "rfi", "commercial": "ew",
    "document": "doc", "open_document": "doc",
}  # fmt: skip
NEVER_NUMBER = {
    "rfi": "P123-RFI-9999",
    "corr": "P123-COR-9999",
    "ew": "P123-EW-9999",
    "doc": "ISO-9999",
}


@dataclass(frozen=True)
class Target:
    """One record or file the walk asks about."""

    kind: str
    id: str
    number: str  # the number or key ("" for a file)
    family: str  # rfi, corr, ew, doc, file
    needs: str | None
    markers: tuple[str, ...]  # text only this thing holds: it must not reach a reader who may not
    is_file: bool = False

    def readable_by(self, may: set[str]) -> bool:
        return self.needs is None or self.needs in may

    @property
    def never_number(self) -> str:
        return NEVER_NUMBER.get(self.family, "P123-XXX-9999")


@dataclass(frozen=True)
class Probe:
    """One request: the real one and the same one for an id that never existed."""

    method: str
    url: str
    never_url: str | None  # ``None``: a list or a page with no id to swap
    typed: tuple[str, str] = ("", "")  # text the reader typed (a filter): echoed, so swapped out
    label: str = ""
    positive: Callable[[Any], bool] | None = None  # what a visible record's answer must hold


@dataclass(frozen=True)
class Row:
    kinds: str  # the kinds of record text the route can carry
    build: Callable[[Target], list[Probe]]
    applies: Callable[[Target], bool] = lambda t: not t.is_file  # noqa: E731


def targets(w: Any) -> dict[str, Target]:
    """Every record and file kind of the world as a ``Target``."""
    found: dict[str, Target] = {}
    for kind, needs in NEEDS.items():
        words = [WORDS[kind]] if kind in WORDS else []
        found[kind] = Target(
            kind, w.ids[kind], w.numbers[kind], FAMILY[kind], needs,
            (*words, w.numbers[kind], w.ids[kind]),
        )  # fmt: skip
    files = {
        "open_file": ("open.pdf", "OPENFILETEXT"),
        "restricted_file": ("restricted.pdf", "FILETOKEN"),
    }
    for kind, needs in FILE_NEEDS.items():
        name, word = files[kind]
        file_id = w.hidden.extra_ids[kind]
        marks = (file_id, name, *([word] if needs else []))
        found[kind] = Target(kind, file_id, "", "file", needs, marks, is_file=True)
    return found


def _page(slug: str) -> Callable[[Target], list[Probe]]:
    """A log page asked for with the record's text as the filter and its number as the selection."""

    def build(t: Target) -> list[Probe]:
        word = WORDS.get(t.kind, t.number)
        base = f"{P}/{slug}"
        return [
            Probe("GET", f"{base}?q={quote(word)}", f"{base}?q={quote('NEVER' + word)}",
                  typed=(word, "NEVER" + word), label=f"{slug} filtered"),
            Probe("GET", f"{base}?sel={quote(t.number)}", f"{base}?sel={quote(t.never_number)}",
                  label=f"{slug} selected"),
        ]  # fmt: skip

    return build


def _readiness(t: Target) -> list[Probe]:
    """The readiness page asked for a record's number (no IWP has one in the walk's world): a 404,
    the same bytes as for a number that never existed."""
    url = f"{P}/readiness?number={quote(t.number)}"
    never = f"{P}/readiness?number={quote(t.never_number)}"
    return [Probe("GET", url, never, label="readiness")]


def _panel(slug: str) -> Callable[[Target], list[Probe]]:
    def build(t: Target) -> list[Probe]:
        base = f"{P}/{slug}/panel"
        return [Probe("GET", f"{base}/{quote(t.number)}", f"{base}/{quote(t.never_number)}",
                      label=f"{slug} panel")]  # fmt: skip

    return build


def _record(t: Target) -> list[Probe]:
    out: list[Probe] = []
    for tab in TABS:
        out.append(
            Probe("GET", f"{P}/records/{t.id}?tab={tab}", f"{P}/records/{NEVER_ID}?tab={tab}",
                  label=f"record {tab}",
                  positive=(lambda r, n=t.number: n in r.text) if tab == "details" else None)
        )  # fmt: skip
    return out


def _form(t: Target) -> list[Probe]:
    url = f"{P}/records/{t.id}/do/{UNOFFERED}/form"
    return [Probe("GET", url, f"{P}/records/{NEVER_ID}/do/{UNOFFERED}/form", label="action form")]


def _do(t: Target) -> list[Probe]:
    url = f"{P}/records/{t.id}/do/{UNOFFERED}"
    return [Probe("POST", url, f"{P}/records/{NEVER_ID}/do/{UNOFFERED}", label="action run")]


def _week_act(method: str, suffix: str) -> Callable[[Target], list[Probe]]:
    """A week act asked for with the record's number as the week. ``CloseWeek`` is a real week
    command, so the 404 is that of the week, not of an unknown command."""

    def build(t: Target) -> list[Probe]:
        url = f"{P}/weeks/{quote(t.number, safe='')}/do/CloseWeek{suffix}"
        never = f"{P}/weeks/{quote(t.never_number, safe='')}/do/CloseWeek{suffix}"
        return [Probe(method, url, never, label="week act")]

    return build


def _view(t: Target) -> list[Probe]:
    return [Probe("GET", f"{P}/files/{t.id}/view", f"{P}/files/{NEVER_FILE}/view", label="viewer")]


def _file(suffix: str) -> Callable[[Target], list[Probe]]:
    def build(t: Target) -> list[Probe]:
        url = f"/web/files/{t.id}/{suffix}{SCOPE_Q}"
        never = f"/web/files/{NEVER_FILE}/{suffix}{SCOPE_Q}"
        return [Probe("GET", url, never, label=f"file {suffix}")]

    return build


def _panels(t: Target) -> list[Probe]:
    """The panel route of every log page in ``WALK``, each asked for this record's number."""
    slugs = [
        m[1].rsplit("/", 1)[1]
        for m in WALK
        if m[1].startswith("/web/p/{project}/") and m[1].count("/") == 4
    ]
    return [p for slug in slugs for p in _panel(slug)(t)]


def _files_only(t: Target) -> bool:
    return t.is_file


#: ``(method, route template)`` -> the row. Every GET and POST route with a path parameter is here
#: or in ``NO_RECORD_TEXT``.
WALK: dict[tuple[str, str], Row] = {
    ("GET", "/web/p/{project}/rfis"): Row("rfi subjects, numbers, states", _page("rfis")),
    ("GET", "/web/p/{project}/correspondence"): Row(
        "letters, RFIs, early warnings, transmittals", _page("correspondence")
    ),
    ("GET", "/web/p/{project}/documents"): Row("document numbers and titles", _page("documents")),
    # --- P2-WEB A rows
    ("GET", "/web/p/{project}/today"): Row("counts of the reader's own lists", _page("today")),
    ("GET", "/web/p/{project}/inspections"): Row(
        "inspection keys, titles, states, inspectors", _page("inspections")
    ),
    ("GET", "/web/p/{project}/permits"): Row(
        "permit keys, subjects, states, holders", _page("permits")
    ),
    ("GET", "/web/p/{project}/feed"): Row(
        "post text, card summaries, record labels", _page("feed")
    ),
    # --- P2-WEB B rows
    ("GET", "/web/p/{project}/proposals"): Row(
        "proposal summaries, agents, commands", _page("proposals")
    ),
    ("GET", "/web/p/{project}/weeks"): Row(
        "week keys, states, PPC, and the week panel with IWP keys, foremen, hours, outcomes",
        _page("weeks"),
    ),
    ("GET", "/web/p/{project}/look-ahead"): Row(
        "activity ids and names, IWP numbers", _page("look-ahead")
    ),
    ("GET", "/web/p/{project}/commercial"): Row(
        "commercial numbers, subjects, values, time bars", _page("commercial")
    ),
    ("GET", "/web/p/{project}/submissions"): Row(
        "form keys, titles, authors, answers", _page("submissions")
    ),
    ("GET", "/web/p/{project}/tags"): Row("tag numbers, titles, classes", _page("tags")),
    ("GET", "/web/p/{project}/weeks/{week}/do/{command}/form"): Row(
        "the questions of a week act: IWP keys and titles, foremen, hours, miss reasons",
        _week_act("GET", "/form"),
    ),
    ("POST", "/web/p/{project}/weeks/{week}/do/{command}"): Row(
        "the answer to a week act", _week_act("POST", "")
    ),
    # --- T09 rows (CWP register): add them under this line
    ("GET", "/web/p/{project}/cwps"): Row("cwp numbers, titles, states, CWAs", _page("cwps")),

    # --- T09b rows (CWA register): add them under this line
    ("GET", "/web/p/{project}/cwas"): Row("CWA codes, titles and locations", _page("cwas")),

    # --- T10 rows (WBS tree): add them under this line
    ("GET", "/web/p/{project}/wbs"): Row(
        "WBS codes and titles, cost codes, CWP numbers and titles", _page("wbs")
    ),

    # --- T11 rows (packages): add them under this line
    ("GET", "/web/p/{project}/packages"): Row(
        "package numbers, subjects and the CWP numbers that require them", _page("packages")
    ),

    # --- T16 rows (path): add them under this line
    ("GET", "/web/p/{project}/path"): Row(
        "step numbers, area codes and titles, reasons, CWP numbers, version dates and who",
        _page("path"),
    ),

    # --- T12 rows (stock): add them under this line
    ("GET", "/web/p/{project}/stock"): Row(
        "lot keys and heat numbers, item titles, location codes and titles, quantities, the MTR "
        "file name, reservations and movements of the lot panel",
        _page("stock"),
    ),

    # --- T12b rows (movements): add them under this line
    ("GET", "/web/p/{project}/movements"): Row(
        "movement dates and kinds, lot keys, item codes, signed quantities, locations, who, "
        "reasons",
        _page("movements"),
    ),

    # --- T13 rows (receipts): add them under this line
    ("GET", "/web/p/{project}/receipts"): Row(
        "receipt numbers, subjects, locations and dates, the receipt lines, delivery, "
        "inspection and files",
        _page("receipts"),
    ),

    # --- T13b rows (MTO lines): add them under this line
    ("GET", "/web/p/{project}/mto"): Row(
        "take-off line keys with the item titles, quantities, work packages and need-by dates, "
        "the line panel with its source, coverage, reservations and open receipts",
        _page("mto"),
    ),

    # --- T14 rows (items): add them under this line
    ("GET", "/web/p/{project}/items"): Row(
        "item codes and titles, categories, units, project counts and the projects of the "
        "item panel with their quantities",
        _page("items"),
    ),

    # --- T14b rows (locations): add them under this line
    ("GET", "/web/p/{project}/locations"): Row(
        "location codes and titles, kinds, parent paths, lot keys and heat numbers, item codes, "
        "on-hand quantities, child location codes and titles",
        _page("locations"),
    ),

    # --- TW1 rows (IWP log): add them under this line
    ("GET", "/web/p/{project}/iwps"): Row(
        "IWP numbers, subjects, foremen, planned starts, scope counts, hours and the IWP panel "
        "with its scope rows and sign-offs",
        _page("iwps"),
    ),

    # --- TW2 rows (constraint log): add them under this line
    ("GET", "/web/p/{project}/constraints"): Row(
        "constraint keys, subject keys, owners, descriptions, and the constraint panel with its "
        "facts and description",
        _page("constraints"),
    ),

    # --- TW3 rows (readiness): add them under this line
    ("GET", "/web/p/{project}/readiness"): Row(
        "the readiness page of one IWP: check names, detail, and the record keys of the references",
        _readiness,
    ),

    # --- VP1 S1 rows (requisition and work order logs): add them under this line
    ("GET", "/web/p/{project}/requisitions"): Row(
        "requisition keys, subjects, kinds, states, requesters and the requisition panel with its "
        "kind fields and work order key",
        _page("requisitions"),
    ),
    ("GET", "/web/p/{project}/work-orders"): Row(
        "work order keys, kinds, states, assignees, dates, hours and the work order panel",
        _page("work-orders"),
    ),

    # --- KIT-S10 rows (the registers of kit modules): add them under this line
    ("GET", "/web/p/{project}/registers"): Row(
        "the register names of the project", _page("registers")
    ),
    ("GET", "/web/p/{project}/registers/{slug}"): Row(
        "a register's keys, subjects, states and typed columns, and the panel with its children",
        _page("registers/scaffolds"),
    ),
    ("GET", "/web/p/{project}/registers/{slug}/panel/{number:path}"): Row(
        "the panel of one register record with its child rows", _panel("registers/scaffolds")
    ),
    ("GET", "/web/p/{project}/registers/{slug}/export"): Row(
        "the register's rows as csv or jsonl", _page("registers/scaffolds/export")
    ),
    ("GET", "/web/p/{project}/registers/{slug}/options/{command}/{field}"): Row(
        "keys and titles of the records a command may name",
        _page("registers/scaffolds/options/RegisterScaffold/request_id"),
    ),
    ("GET", "/web/p/{project}/{log}/panel/{number:path}"): Row(
        "the panel of one row of a log: details, files, clocks, links", _panels
    ),
    ("GET", "/web/p/{project}/records/{record_id}"): Row(
        "the record page and its seven tabs: details, properties, history, links, trace, "
        "thread, files", _record
    ),  # fmt: skip
    ("GET", "/web/p/{project}/records/{record_id}/do/{command}/form"): Row(
        "the questions of an action on a record", _form
    ),
    ("POST", "/web/p/{project}/records/{record_id}/do/{command}"): Row(
        "the answer to running an action on a record", _do
    ),
    ("GET", "/web/p/{project}/files/{file_id}/view"): Row(
        "a file name and its download link", _view, _files_only
    ),
    ("GET", "/web/files/{file_id}/content"): Row(
        "the bytes of a file", _file("content"), _files_only
    ),
    ("GET", "/web/files/{file_id}/page1.png"): Row(
        "page 1 of a file", _file("page1.png"), _files_only
    ),
}  # fmt: skip

_CATCH_ALL = "the 404 page: one text for every unknown path, it reads no record"
#: Routes with a path parameter that carry no record text, and why.
NO_RECORD_TEXT: dict[tuple[str, str], str] = {
    (method, "/web/{rest:path}"): _CATCH_ALL
    for method in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD")
} | {
    **{
        (method, path): (
            "the forms pages: a template id or a record key selects them; the five readers, the "
            "one 404 and the closed agent answer are walked in "
            "test_web_forms_confidentiality_walk.py and test_web_forms_write.py"
        )
        for method, path in (
            ("GET", "/web/forms/t/{template_id}"),
            ("POST", "/web/forms/t/{template_id}/draft"),
            ("POST", "/web/forms/t/{template_id}/submit"),
            ("GET", "/web/forms/for/{key}"),
            ("POST", "/web/forms/for/{key}/submit"),
            ("GET", "/web/forms/done/{key}"),
        )
    },
    **{
        (method, path): (
            "the create routes: a command and a variant select a row of CREATE_UI and the answer "
            "is a form, a status line or the one 404 page; the five readers, the one 404 (the "
            "hidden requisition, the hidden IWP and an unknown key answer alike), the closed agent "
            "answer and the CSRF refusal are walked in test_web_create_walk.py and "
            "test_web_create.py"
        )
        for method, path in (
            ("POST", "/web/p/{project}/new/{command}/form"),
            ("POST", "/web/p/{project}/new/{command}"),
        )
    },
    ("POST", "/web/p/{project}/records/{record_id}/attach-view"): (
        "the attach-view route: a fragment selects a place, the record id is the path's (never the "
        "body's); the answer is the one 404 page, a status line or the attached view's status; "
        "the five readers, the one 404 and the closed agent answer are walked in "
        "test_web_attach_view.py"
    ),
    ("POST", "/web/p/{project}/records/{record_id}/thread/{message_id}/relay"): (
        "the send-as-text route: the path names a record and one of the viewer's own messages; the "
        "answer is a redirect carrying two counts (the record id is the path's), the one 404 page "
        "(a record the viewer may not read, an unknown record and an unknown message alike, the "
        "record checked before anything else), or a status line with one fixed text; no body or "
        "title is echoed; the hidden-as-missing answer, the fixed texts, the CSRF refusal and the "
        "closed agent answer are walked in test_web_channels_relay.py"
    ),
    ("GET", "/web/p/{project}/models"): (
        "the Models list: model titles are not a kind of record this walk builds; the reader's "
        "view of the models is walked in test_web_models_page.py"
    ),
    ("GET", "/web/q/{code}"): (
        "the scan card: a code, not a record key, selects it; the five readers, the one miss and "
        "the sign-in bounce are walked in test_scan_page.py"
    ),
    ("POST", "/web/uploads/p/{project}"): (
        "the upload route answers an upload id, a hash, a size and a media type, never record "
        "text; the file name is not echoed; the five readers, the one 404 and the closed agent "
        "answer are walked in test_web_uploads_walk.py"
    ),
    ("GET", "/web/p/{project}/pane"): (
        "the viewer pane answers one frame element or an empty body, from settings only (never "
        "from a record); the five readers, the same answer for every reason and the closed agent "
        "answer are walked in test_pane_walk.py"
    ),
    ("POST", "/web/p/{project}/viewer/open"): (
        "a fragment selects a model, not a record key; the answer is the one refusal or a packet "
        "whose label is the title of a model the reader may read (the resolver filters by the "
        "viewer); the readers, the one refusal and the closed agent answer are walked in "
        "test_viewer_open.py"
    ),
    ("POST", "/web/p/{project}/viewer/records"): (
        "a fragment selects a model, not a record key; the answer is the one refusal or the first "
        "page of the records the reader may read at that model: each row a type, a number, a "
        "title, a location text and a link the server builds (the reader's filter decides who "
        "sees a row); the readers, the one refusal and the closed agent answer are walked in "
        "test_viewer_records.py"
    ),
    # --- P2-RT1 T1a rows (traveler pages): the ticket adds its entries under this line
    ("GET", "/web/p/{project}/travelers"): (
        "the list holds a traveler key, a subject key and route text, never a record id; the "
        "readers' rows and the filters are walked in test_web_traveler.py"
    ),
    ("GET", "/web/p/{project}/travelers/{key}"): (
        "a traveler key selects one traveler; the answer shows its route text, step names and "
        "instructions and the step states, and no record id; the readers, the hidden and the "
        "missing key are walked in test_web_traveler.py"
    ),
    # --- P2-RT1 T1b rows (record a step): the ticket adds its entries under this line
    ("POST", "/web/p/{project}/travelers/{key}/steps/{step_key}/record"): (
        "the record-step route: a traveler key and a step key select it, the form's quantity and "
        "assignment are checked by the command; the one 404 for a hidden or missing traveler, the "
        "status line for a refusal and the closed agent answer are walked in "
        "test_web_record_step.py"
    ),
    # --- P2-RT1 T2a rows (my work, assignment): the ticket adds its entries under this line
    ("GET", "/web/p/{project}/my-work"): (
        "the caller's own open assignments whose window holds the day (the rows come from the "
        "route's my-work list, which is the caller's own work only): each a key link, window, "
        "shift, place, state and lines (a traveler key as a link), no record id; the readers, the "
        "empty answer and the closed agent answer are walked in test_web_assignment.py"
    ),
    ("GET", "/web/p/{project}/assignments/{key}"): (
        "an assignment key selects one assignment; the page shows its window, shift, place, "
        "state, step and work lines (a traveler key as a link), people by display name and the "
        "acts by state, and no record id; the readers, the one 404 and the closed agent answer are "
        "walked in test_web_assignment.py"
    ),
    # --- P2-RT1 T2b rows (accept, done, offer): the ticket adds its entries under this line
    ("POST", "/web/p/{project}/assignments/{key}/accept"): (
        "a write of an assignment by key: the answer is the refusal of the command or the status "
        "line 'Accepted' (no record text); the readers, the hidden-equals-missing answer and the "
        "closed agent answer are walked in test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/done"): (
        "a write of an assignment by key: the answer is the refusal of the command or the status "
        "line 'Marked done' (no record text); the readers, the hidden-equals-missing answer and "
        "the closed agent answer are walked in test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/decline"): (
        "a write of an assignment by key: the answer is the refusal of the command, the fixed "
        "check text or the status line 'Declined' (no record text); the readers, the "
        "hidden-equals-missing answer and the closed agent answer are walked in "
        "test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/counter"): (
        "a write of an assignment by key: the answer is the refusal of the command, the fixed "
        "check text or the status line 'Counter sent' (no record text); the readers, the "
        "hidden-equals-missing answer and the closed agent answer are walked in "
        "test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/answer"): (
        "a write of an assignment by key: the answer is the refusal of the command, the fixed "
        "check text or the status line 'Counter accepted' or 'Counter rejected' (no record text); "
        "the readers, the hidden-equals-missing answer and the closed agent answer are walked in "
        "test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/on-the-way"): (
        "a write of an assignment by key: the answer is the refusal of the command, the workflow's "
        "refusal of an open start constraint or the status line 'On the way' (no record text); the "
        "readers, the hidden-equals-missing answer and the closed agent answer are walked in "
        "test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/on-site"): (
        "a write of an assignment by key: the answer is the refusal of the command or the status "
        "line 'On site' (no record text); the readers, the hidden-equals-missing answer and the "
        "closed agent answer are walked in test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/cancel"): (
        "a write of an assignment by key: the answer is the refusal of the command, the fixed "
        "check text or the status line 'Cancelled' (no record text; the reason is never echoed); "
        "the readers, the hidden-equals-missing answer and the closed agent answer are walked in "
        "test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/missed"): (
        "a write of an assignment by key: the answer is the refusal of the command, the fixed "
        "check text or the status line 'Marked missed' (no record text; the reason is never "
        "echoed); the readers, the hidden-equals-missing answer and the closed agent answer are "
        "walked in test_web_assignment_acts.py"
    ),
    ("GET", "/web/p/{project}/travelers/{key}/offer"): (
        "the offer form for one traveler: the page reads the traveler first (a hidden one is the "
        "one 404), then lists the people and the steps that can be offered; the readers, the "
        "hidden-equals-missing answer and the closed agent answer are walked in "
        "test_web_assignment_acts.py"
    ),
    ("POST", "/web/p/{project}/travelers/{key}/offer"): (
        "an offer of a traveler's steps: the answer is the refusal of the command, the fixed "
        "check text or the status line 'Work offered' (no record text); the readers, the "
        "hidden-equals-missing answer and the closed agent answer are walked in "
        "test_web_assignment_acts.py"
    ),
    # --- P2-RT1 T2c rows (confirm): the ticket adds its entries under this line
    ("GET", "/web/p/{project}/assignments/{key}/confirm"): (
        "the confirm page shows the step lines of one assignment: the step names, the traveler "
        "keys, the state, the quantity and the count of recorders; the fact event ids it carries "
        "are in hidden inputs only and are not record text; the readers, the one 404 and the "
        "closed agent answer are walked in test_web_assignment_confirm.py"
    ),
    ("POST", "/web/p/{project}/assignments/{key}/confirm"): (
        "the confirm POST answers the one refusal of the command or the status line 'Confirmed'; "
        "it names no record text, and the traveler and step come from the server's read; the "
        "readers, the one 404 and the closed agent answer are walked in "
        "test_web_assignment_confirm.py"
    ),
    # --- P2-REGISTER S10 rows (check, refuse, void)
    **{
        (method, path): (
            "the check page shows one recorded step (name, quantity, count of recorders, never "
            "who); the POSTs answer the command's refusal, a fixed text or a status word, with "
            "no record text; the traveler comes from the server's read; the one 404 for a "
            "hidden traveler and the closed agent answer are walked in test_web_step_confirm.py"
        )
        for method, path in (
            ("GET", "/web/p/{project}/travelers/{key}/steps/{step_key}/confirm"),
            ("POST", "/web/p/{project}/travelers/{key}/steps/{step_key}/confirm"),
            ("POST", "/web/p/{project}/travelers/{key}/steps/{step_key}/refuse"),
            ("POST", "/web/p/{project}/travelers/{key}/void"),
        )
    },
    # --- P2-RT2A W6a rows (reconfigure page): the preview GET and the apply POST
    **{
        (method, path): (
            "the reconfigure page shows the preview of one traveler (version, package, step names "
            "from the traveler or the key, why in words, earned percents, no record id); the POST "
            "answers the command's refusal or the status line 'Reconfigured'; the one 404 for a "
            "hidden traveler and the closed agent answer are walked in test_web_reconfigure.py"
        )
        for method, path in (
            ("GET", "/web/p/{project}/travelers/{key}/reconfiguration"),
            ("POST", "/web/p/{project}/travelers/{key}/reconfiguration"),
        )
    },
    # --- P2-RT2A W6c row (the due list): the travelers of one project, keys and words only
    ("GET", "/web/p/{project}/reconfiguration-due"): (
        "the due list shows one row per traveler the reader may read (key, item key, version, why "
        "in words) and a More link with the key of the last one examined; no count; the hidden "
        "traveler and the agent are walked in test_web_reconfiguration_due.py"
    ),
    # --- P2-RT2A W6b row (set the location): the place is record text and is never echoed
    ("POST", "/web/p/{project}/travelers/{key}/location"): (
        "the set-location POST answers the command's refusal, the fixed text for a place that is "
        "not one line of at most 40 characters, or the status line 'Location set'; the place is "
        "never echoed; the hidden traveler, the agent and the readers are walked in "
        "test_web_location.py"
    ),
    # --- P2-SITEFORMS T1 rows (/web/forms/define): the ticket adds its entries under this line
    **{
        (method, path): (
            "the definition page shows what the person pasted back, escaped, and the command's own "
            "refusal text; no record text; the readers and agents are walked in "
            "test_web_forms_define.py"
        )
        for method, path in (
            ("GET", "/web/forms/define"),
            ("POST", "/web/forms/define/check"),
            ("POST", "/web/forms/define/draft"),
            ("POST", "/web/forms/define/publish"),
        )
    },
    # --- P2-SITEFORMS T2a rows (/web/forms/my): the ticket adds its entries under this line
    ("GET", "/web/forms/my"): (
        "the page lists the viewer's own rows of GET /forms/my: a distribution heading is "
        "controller text (never record text), a step row shows a record key the source already "
        "filtered for the viewer, a draft shows its template title; the five readers and the agent "
        "are walked in test_web_forms_my.py"
    ),
}
