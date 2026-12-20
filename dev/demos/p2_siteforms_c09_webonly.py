"""P2-SITEFORMS clause 9, webonly (unit U1: the publish leg).

A template that lists ``message`` in its channels must pass the message check. Here a template with
``answer_class: restricted`` listing ``message`` is refused at publish, and the same template with
the web channel only is published. The other legs of the clause (a signature on the web, the
message path refusing a web-only form) belong to later units: each adds a ``leg_`` function to this
module, and ``webonly`` runs every leg it finds.

Imports the world helpers of the demo and nothing else of the platform.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from p2_siteforms_world import PEOPLE, World, check


def leg_publish() -> str:
    world = World()
    try:
        author = world.api(PEOPLE["author"])
        controller = world.api(PEOPLE["controller"])
        fields: list[dict[str, Any]] = [
            {
                "id": "detail",
                "text": "What did you see?",
                "kind": "text",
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
        ]
        made = author.ok(
            "DraftFormTemplate",
            title="Restricted note",
            form_code="restricted-note",
            answer_class="restricted",
            channels=["web", "message"],
            fields=fields,
        )
        status, body = controller.command("PublishFormTemplate", template_id=made["stream_id"])
        check(
            status == 422
            and "form: a message form has no answer class, not restricted" in str(body),
            "a restricted template that lists message is refused at publish",
        )
        web = author.ok(
            "DraftFormTemplate",
            title="Restricted note, web",
            form_code="restricted-note-web",
            answer_class="restricted",
            channels=["web"],
            fields=fields,
        )
        controller.ok("PublishFormTemplate", template_id=web["stream_id"])
        check(
            world.one("SELECT status FROM cur_core_record WHERE id = :i", i=web["stream_id"])[
                "status"
            ]
            == "Published",
            "the same template for the web only is published",
        )
    finally:
        world.close()
    return "a restricted template cannot list message; for the web only it publishes"


def webonly() -> str:
    legs = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"webonly": webonly}
