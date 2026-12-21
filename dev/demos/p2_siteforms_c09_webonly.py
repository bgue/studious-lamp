"""P2-SITEFORMS clause 9, webonly (unit U1: the publish leg).

A template that lists ``message`` in its channels must pass the message check. Here a template with
``answer_class: restricted`` listing ``message`` is refused at publish, and the same template with
the web channel only is published. The other legs of the clause (a signature on the web, the
message path refusing a web-only form) belong to later units: each adds a ``leg_`` function to this
module, and ``webonly`` runs every leg it finds.

Imports the world helpers of the demo and nothing else of the platform.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from p2_siteforms_world import PEOPLE, PROJECT, World, check
from tl_adapters.objectstore.fs import FsObjectStore
from tl_core.files.service import FileService


def leg_publish() -> str:
    world = World()
    try:
        author = world.api(PEOPLE["author"])
        publisher = world.api(PEOPLE["authority"])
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
        status, body = publisher.command("PublishFormTemplate", template_id=made["stream_id"])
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
        publisher.ok("PublishFormTemplate", template_id=web["stream_id"])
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


def leg_signature() -> str:
    """A signature on the web (S9 part C; Sec-18): the page draws it, the upload route holds it,
    the submit turns it into a file of the submission, and no other id is accepted in its place."""
    world = World()
    try:
        store_dir = Path(tempfile.mkdtemp(prefix="sig-demo-"))
        store = FsObjectStore(store_dir, secret=b"s")
        world.app.state.ctx.files = FileService(store, secret=b"s", scan_inline=True)
        world.app.state.ctx.objects = store
        author = world.api(PEOPLE["author"])
        publisher = world.api(PEOPLE["authority"])
        fields: list[dict[str, Any]] = [
            {
                "id": q,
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
            for q, text, kind in (("area", "Where?", "text"), ("sign", "Sign here", "signature"))
        ]
        made = author.ok(
            "DraftFormTemplate",
            title="Handover sign-off",
            form_code="handover-sign-off",
            channels=["web"],
            fields=fields,
        )
        publisher.ok("PublishFormTemplate", template_id=made["stream_id"])
        template = str(made["stream_id"])
        web = world.web(PEOPLE["web_foreman"])
        other = world.web(PEOPLE["sms_foreman"])
        status, page = web.get(f"/web/forms/t/{template}?project={PROJECT}")
        check(
            status == 200 and 'id="signatures"' in page and "signature.js" in page,
            "the fill page of the template offers the signature pad",
        )

        def upload(who: Any, body: bytes) -> str:
            sent = who.client.post(
                f"/web/uploads/p/{PROJECT}",
                files={"file": ("pad.png", body, "image/png")},
                headers={"X-CSRF-Token": who.csrf, "Origin": "http://127.0.0.1"},
            )
            check(sent.status_code == 201, f"the upload route holds the PNG ({sent.status_code})")
            return str(sent.json()["upload_id"])

        def submit(who: Any, sign: str) -> tuple[int, str]:
            answers = [{"q": "area", "value": "Bay 4"}, {"q": "sign", "value": sign}]
            status, text, _ = who.post(
                f"/web/forms/t/{template}/submit?project={PROJECT}",
                draft_id="",
                answers_json=json.dumps(answers),
            )
            return status, text

        png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"demo-signature".ljust(200, b"x")
        theirs = upload(other, png + b"-theirs")
        before = world.scalar("SELECT count(*) FROM events")
        refused = [
            submit(web, theirs),  # another person's upload
            submit(web, "01J00000000000000000000000"),  # an id nobody uploaded
        ]
        check(
            all(s == 422 and "that signature could not be used" in t for s, t in refused)
            and refused[0] == refused[1],
            "another person's upload and a made-up id are refused with the same text",
        )
        check(
            world.scalar("SELECT count(*) FROM events") == before,
            "and nothing was written for either",
        )
        mine = upload(web, png)
        status, _ = submit(web, mine)
        check(status == 303, f"cbrooks sends her own signature ({status})")
        files = world.rows(
            "SELECT file_id, record_id, content_type FROM cur_files "
            "WHERE filename LIKE 'signature-%'"
        )
        check(
            len(files) == 1 and files[0]["content_type"] == "image/png",
            "the submission holds the PNG as a file of its own",
        )
        stored = world.one(
            "SELECT payload FROM events WHERE event_type = 'Submission.Submitted' "
            "AND stream_id = :i",
            i=files[0]["record_id"],
        )
        check(
            files[0]["file_id"] in str(stored["payload"]) and mine not in str(stored["payload"]),
            "the answer is the file id, not the upload id",
        )
        check(
            world.scalar("SELECT count(*) FROM pending_upload WHERE id = :i", i=mine) == 0,
            "the held upload is released",
        )
    finally:
        world.close()
    return "a signature is drawn, held, claimed into a file at submit; any other id is refused"


def webonly() -> str:
    legs = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"webonly": webonly}
