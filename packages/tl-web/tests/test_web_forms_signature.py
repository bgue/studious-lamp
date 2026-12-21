"""A signature on the fill page (P2-SITEFORMS S9, part C; Sec-18): the page offers the pad, the
upload route holds the PNG and the submit claims it into a file of the submission.

The pad's script is walked in ``js/signature.test.mjs``; here the server half: the data the page
hands the script, the whole path through ``POST /web/uploads/p/P123`` and the submit, and the one
refusal text for every id the person may not name.
"""

from __future__ import annotations

import json
from types import ModuleType
from typing import Any

import pytest
from sqlalchemy import text
from tl_mod_forms.errors import MSG_SIGNATURE

PROJECT = "P123"
PNG_HEAD = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
NEVER = "01J00000000000000000000000"  # 26 characters: an id with no upload behind it


def body(head: bytes, n: int) -> bytes:
    return (head + b"%08d" % n).ljust(200, b"x")


def field(fid: str, kind: str = "text", *, required: bool = True, **more: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": fid, "text": f"Question {fid}", "kind": kind, "required": required, "unit": None,
        "min": None, "max": None, "choices": None, "fails_when": None, "section": None,
        "help": None, "visible_when": None,
    }  # fmt: skip
    return {**base, **more}


@pytest.fixture
def signed(forms_world: Any) -> Any:
    fw = forms_world
    made = fw.run(
        "boss", "DraftFormTemplate", scope="company", title="Sign-off",
        fields=[field("topic"), field("sign", "signature", text="Sign here"),
                field("witness", "signature", required=False)],
    )  # fmt: skip
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=made.stream_id)
    fw.ids["signed"] = str(made.stream_id)
    return fw


def upload(web: Any, data: bytes, project: str = PROJECT) -> Any:
    return web.client.post(
        f"/web/uploads/p/{project}",
        files={"file": ("pad.png", data, "image/png")},
        headers=web.headers(),
    )


def submit(web: Any, fw: Any, answers: list[dict[str, Any]], **more: str) -> Any:
    return web.client.post(
        f"/web/forms/t/{fw.ids['signed']}/submit",
        params={"project": PROJECT},
        headers=web.headers(),
        data={"csrf": web.csrf, "draft_id": "", "answers_json": json.dumps(answers), **more},
    )


def answers(sign: str | None, **more: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"q": "topic", "value": "Ladders"}]
    if sign is not None:
        out.append({"q": "sign", "value": sign})
    return out + [{"q": q, "value": v} for q, v in more.items()]


def count(fw: Any, table: str) -> int:
    """Rows of a table; ``cur_files`` counts the signature files only (the world seeds others)."""
    where = " WHERE filename LIKE 'signature-%'" if table == "cur_files" else ""
    with fw.world.backend(True) as uow:
        return int(uow.conn().execute(text(f"SELECT count(*) FROM {table}{where}")).scalar_one())


def state(fw: Any) -> tuple[int, int, int]:
    return count(fw, "events"), count(fw, "cur_files"), count(fw, "pending_upload")


def test_the_page_hands_the_pad_its_questions_and_the_upload_route(
    signed: Any, htmlkit: ModuleType
) -> None:
    web = signed.world.web("bob")
    got = web.client.get(f"/web/forms/t/{signed.ids['signed']}", params={"project": PROJECT})
    assert got.status_code == 200
    doc = htmlkit.parse(got.text)
    pad = doc.by_id("signatures")
    assert pad is not None
    assert pad.attrs["data-upload-url"] == f"/web/uploads/p/{PROJECT}"
    assert json.loads(pad.attrs["data-signature"]) == [
        {"id": "sign", "text": "Sign here", "required": True},
        {"id": "witness", "text": "Question witness", "required": False},
    ]
    scripts = [n.attrs.get("src") for n in doc.all() if n.tag == "script" and n.attrs.get("src")]
    assert "/web/static/signature.js" in scripts and "/web/static/forms.js" in scripts
    assert [n for n in doc.inline_problems() if n != "script without src"] == ["script with a body"]
    model = json.loads(doc.by_id("form-model").text())  # type: ignore[union-attr]
    assert [e["name"] for e in model["pages"][0]["elements"]] == [
        "topic"
    ]  # the model leaves them out
    assert (
        "need the terminal" not in got.text
    )  # a signature is drawn here, not left to the terminal
    static = web.client.get("/web/static/signature.js")
    assert static.status_code == 200 and "javascript" in static.headers["content-type"]


def test_a_page_with_no_signature_loads_no_pad_script(
    forms_world_ro: Any, htmlkit: ModuleType
) -> None:
    fw = forms_world_ro
    got = fw.world.web("bob").client.get(
        f"/web/forms/t/{fw.ids['talk']}", params={"project": PROJECT}
    )
    assert "signature.js" not in got.text and htmlkit.parse(got.text).by_id("signatures") is None


def test_an_uploaded_png_is_claimed_into_a_file_of_the_submission(signed: Any) -> None:
    fw = signed
    web = fw.world.web("bob")
    sent = upload(web, body(PNG_HEAD, 1))
    assert sent.status_code == 201 and sent.json()["media_type"] == "image/png"
    upload_id = sent.json()["upload_id"]
    got = submit(web, fw, answers(upload_id))
    assert got.status_code == 303, got.text
    with fw.world.backend(True) as uow:
        conn = uow.conn()
        payload = json.loads(
            conn.execute(
                text("SELECT payload FROM events WHERE event_type = 'Submission.Submitted'")
            ).scalar_one()
        )
        stored = {a["q"]: a["value"] for a in payload["answers"]}
        files = conn.execute(
            text(
                "SELECT file_id, record_id, content_type, uploaded_by FROM cur_files "
                "WHERE filename LIKE 'signature-%'"
            )
        ).all()
    assert stored["sign"] != upload_id and "witness" not in stored
    assert [(f.file_id, f.content_type, f.uploaded_by) for f in files] == [
        (stored["sign"], "image/png", "user:bob")
    ]
    assert count(fw, "pending_upload") == 0  # released with the submit
    again = submit(web, fw, answers(upload_id))  # a replay: the upload is gone
    assert again.status_code == 422 and MSG_SIGNATURE in again.text


def test_every_id_the_person_may_not_name_is_refused_with_the_same_bytes(signed: Any) -> None:
    fw = signed
    bob, ctl = fw.world.web("bob"), fw.world.web("ctl")
    theirs = upload(ctl, body(PNG_HEAD, 2)).json()["upload_id"]
    jpeg = upload(bob, body(JPEG_HEAD, 3)).json()["upload_id"]
    other_project = upload(bob, body(PNG_HEAD, 4), "OTHER")
    first = upload(bob, body(PNG_HEAD, 5)).json()["upload_id"]
    assert submit(bob, fw, answers(first)).status_code == 303
    with fw.world.backend(True) as uow:
        file_id = (
            uow.conn()
            .execute(text("SELECT file_id FROM cur_files WHERE filename LIKE 'signature-%'"))
            .scalar_one()
        )
    causes = {"another account's": theirs, "a JPEG": jpeg, "a made-up id": NEVER,
              "a file id": str(file_id), "not an id": "../../etc/passwd"}  # fmt: skip
    if other_project.status_code == 201:  # held for a project the person cannot use here
        causes["another project's"] = other_project.json()["upload_id"]
    before = state(fw)
    bodies = {}
    for name, value in causes.items():
        got = submit(bob, fw, answers(value))
        assert got.status_code == 422, (name, got.status_code, got.text)
        assert MSG_SIGNATURE in got.text or "signature" in got.text, name
        bodies[name] = got.content
    assert state(fw) == before, "a refusal wrote something"
    refused = {n: b for n, b in bodies.items() if n != "not an id"}
    assert len(set(refused.values())) == 1, {n: b.decode()[-45:] for n, b in refused.items()}
    assert all(value not in bodies[name].decode() for name, value in causes.items())  # no echo


def test_a_draft_keeps_the_upload_id_and_opens_again(signed: Any, htmlkit: ModuleType) -> None:
    fw = signed
    web = fw.world.web("bob")
    upload_id = upload(web, body(PNG_HEAD, 6)).json()["upload_id"]
    saved = web.client.post(
        f"/web/forms/t/{fw.ids['signed']}/draft",
        params={"project": PROJECT},
        headers=web.headers(),
        data={"csrf": web.csrf, "draft_id": "", "answers_json": json.dumps(answers(upload_id))},
    )
    assert saved.status_code == 200, saved.text
    assert count(fw, "pending_upload") == 1 and count(fw, "cur_files") == 0  # not claimed yet
    draft = saved.headers["x-draft-id"]
    page = web.client.get(
        f"/web/forms/t/{fw.ids['signed']}", params={"project": PROJECT, "draft": draft}
    )
    assert page.status_code == 200
    kept = json.loads(htmlkit.parse(page.text).by_id("answers_json").attrs["value"])  # type: ignore[union-attr]
    assert {"q": "sign", "value": upload_id} in kept


def test_a_required_signature_missing_is_the_required_answer_refusal(signed: Any) -> None:
    fw = signed
    got = submit(fw.world.web("bob"), fw, answers(None))
    assert got.status_code == 422 and "sign" in got.text and MSG_SIGNATURE not in got.text
