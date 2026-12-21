"""P2-SITEFORMS clause 1, define (unit U1: the publish legs).

``jdoe`` drafts ``daily-prestart`` as a format 3 template (a section, a ``visible_when`` condition,
a ``time`` question, a ``record`` lookup to a scaffold, the numbering code ``PSC``, the channels web
and message) through the API; a wrong lookup type is refused with the problem listed by field id;
the corrected template is saved; ``mokafor`` (the administrator) publishes it. A code that is
another record's key (``PTW``) and a choice label ``Stop work`` on a message template are refused
at publish, each naming the code or the field. The definition-page leg is the web unit's (T1): it
adds its own ``leg_`` function to this module, and ``define`` runs every leg it finds.

Imports the world helpers of the demo and nothing else of the platform: every write is a command of
the JSON API as a roster person.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from p2_siteforms_world import PEOPLE, World, check

CODE_CLASH = "PTW"
STOP_LABEL = "Stop work"


def question(fid: str, text: str, kind: str, **more: Any) -> dict[str, Any]:
    """One format 3 question with every key written out."""
    base: dict[str, Any] = {
        "id": fid,
        "text": text,
        "kind": kind,
        "required": True,
        "unit": None,
        "min": None,
        "max": None,
        "choices": None,
        "fails_when": None,
        "section": None,
        "help": None,
        "visible_when": None,
    }
    base.update(more)
    return base


def prestart_fields(lookup_type: str = "scaffold.Scaffold") -> list[dict[str, Any]]:
    """The fields of ``daily-prestart``: a section, a condition, a time and a scaffold lookup."""
    return [
        question(
            "scaffold",
            "Which scaffold are you working from?",
            "record",
            section="Work area",
            lookup={"record_type": lookup_type},
        ),
        question("started", "What time did the crew start?", "time", section="Work area"),
        question(
            "hazard",
            "What is the main hazard today?",
            "choice",
            choices=["Falls", "Lifting", "Electrical", "Weather"],
            section="Hazards",
        ),
        question(
            "fall_plan",
            "How will falls be controlled?",
            "text",
            section="Hazards",
            visible_when={"q": "hazard", "is": "Falls"},
        ),
    ]


def draft(who: Any, title: str, fields: list[dict[str, Any]], **more: Any) -> tuple[int, Any]:
    return who.command("DraftFormTemplate", title=title, fields=fields, **more)


def leg_publish() -> str:
    world = World()
    try:
        author = world.api(PEOPLE["author"])
        publisher = world.api(PEOPLE["authority"])
        stored = world.scalar("SELECT COUNT(*) FROM cur_forms_template")
        wrong = draft(author, "Daily prestart", prestart_fields("documents.Document"))
        check(
            wrong[0] == 422 and "scaffold: lookup record_type is not one of" in str(wrong[1]),
            "a lookup type outside the list is refused with the field id",
        )
        check(
            world.scalar("SELECT COUNT(*) FROM cur_forms_template") == stored,
            "the refused template is not stored",
        )
        made = author.ok(
            "DraftFormTemplate",
            title="Daily prestart",
            form_code="daily-prestart",
            numbering_code="PSC",
            channels=["web", "message"],
            fields=prestart_fields(),
        )
        template = str(made["stream_id"])
        row = world.one("SELECT * FROM cur_forms_template WHERE id = :i", i=template)
        check(
            row["format_version"] == 3 and row["numbering_code"] == "PSC",
            "the corrected template is saved as format 3 with the code PSC",
        )
        publisher.ok("PublishFormTemplate", template_id=template)
        check(
            world.one("SELECT status FROM cur_core_record WHERE id = :i", i=template)["status"]
            == "Published",
            "mokafor publishes it (a company template: the administrator)",
        )
        clash = author.ok(
            "DraftFormTemplate",
            title="Permit to work",
            form_code="ptw-clash",
            numbering_code=CODE_CLASH,
            fields=[question("note", "What is the permit for?", "text")],
        )
        status, body = publisher.command("PublishFormTemplate", template_id=clash["stream_id"])
        check(
            status == 422 and f"numbering code {CODE_CLASH}" in str(body),
            "a code that is another record's key is refused at publish, naming the code",
        )
        label = author.ok(
            "DraftFormTemplate",
            title="Stop check",
            form_code="stop-label",
            numbering_code="SLC",
            channels=["web", "message"],
            fields=[
                question("action", "What will you do?", "choice", choices=[STOP_LABEL, "Carry on"])
            ],
        )
        status, body = publisher.command("PublishFormTemplate", template_id=label["stream_id"])
        check(
            status == 422 and "action: a choice begins with a word" in str(body),
            "a choice label Stop work on a message template is refused, naming the field",
        )
        check(
            world.scalar(
                "SELECT COUNT(*) FROM cur_core_record r JOIN cur_forms_template t ON t.id = r.id "
                "WHERE r.status = 'Published' AND t.form_code IN ('ptw-clash', 'stop-label')"
            )
            == 0,
            "neither refused template was published",
        )
    finally:
        world.close()
    return "daily-prestart defined as format 3 and published; PTW and Stop work refused"


WEB_TITLE = "Web define check"
#: The pasted template, written out as the page receives it (the driver imports no JSON module).
SCAFFOLD_FIELD = (
    '{"id": "scaffold", "text": "Which scaffold are you working from?", "kind": "record", '
    '"required": true, "unit": null, "min": null, "max": null, "choices": null, '
    '"fails_when": null, "section": null, "help": null, "visible_when": null, '
    '"lookup": {"record_type": "%s"}}'
)
NOTE_FIELD = (
    '{"id": "note", "text": "Anything else to note?", "kind": "text", "required": false, '
    '"unit": null, "min": null, "max": null, "choices": null, "fails_when": null, '
    '"section": null, "help": null, "visible_when": null}'
)
TEMPLATE = '{"title": "Web define check", "form_code": "web-define", "fields": [%s, %s]}'


def between(page: str, before: str, after: str) -> str:
    """The text of ``page`` from ``before`` to the next ``after`` ("" when either is missing)."""
    start = page.find(before)
    if start < 0:
        return ""
    start += len(before)
    end = page.find(after, start)
    return page[start:end] if end >= 0 else ""


def leg_web_define() -> str:
    """The definition page (T1): jdoe checks and saves in the browser, mokafor publishes from it,
    and the JSON API lists the template as Published."""
    world = World()
    try:
        author = world.web(PEOPLE["author"])
        status, page = author.get("/web/forms/define")
        check(status == 200 and 'name="template_json"' in page, "jdoe opens the definition page")
        wrong = TEMPLATE % (SCAFFOLD_FIELD % "documents.Document", NOTE_FIELD)
        status, page, _ = author.post("/web/forms/define/check", template_json=wrong)
        check(
            status == 200 and "scaffold: lookup record_type is not one of" in page,
            "the check lists the wrong lookup type by its field id",
        )
        good = TEMPLATE % (SCAFFOLD_FIELD % "scaffold.Scaffold", NOTE_FIELD)
        status, page, _ = author.post("/web/forms/define/draft", template_json=good)
        key = between(page, "Saved ", " as a draft")
        template_id = between(page, 'name="template_id" value="', '"')
        check(
            status == 200 and key.startswith("TPL-") and template_id != "",
            "jdoe saves the corrected template as a draft",
        )
        publisher = world.web(PEOPLE["authority"])
        status, page, _ = publisher.post(
            "/web/forms/define/publish", template_id=template_id, template_json=good
        )
        check(
            status == 200 and f"Published {key}" in page,
            "mokafor publishes the draft from the page",
        )
        status, body = world.api(PEOPLE["authority"]).get("/forms/templates", state="Published")
        rows = body.get("rows", []) if isinstance(body, dict) else []
        check(
            status == 200
            and any(r.get("title") == WEB_TITLE and r.get("state") == "Published" for r in rows),
            "the template list shows it Published",
        )
        return f"web define: {key} checked, saved and published from the page"
    finally:
        world.close()


def define() -> str:
    legs = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"define": define}
