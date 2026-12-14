"""The web upload route ``POST /web/uploads/p/{project}`` (P2-VP2 S8): signature, size, CSRF,
rate, held bound and the answers. The route is not in ``PAGE_MODULES`` yet (the supervisor's line at
merge), so the app is built with it mounted the way ``test_web_log_standard.py`` mounts its page.
"""

from __future__ import annotations

import hashlib
import io
import logging
from functools import partial
from types import SimpleNamespace
from typing import Any

import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from sqlalchemy import text
from tl_api.auth import BODY_LIMITS
from tl_core.files.uploads import SNAPSHOT_MAX_BYTES, PendingUploads
from tl_core.services.settings import ChangeSetting
from tl_core.services.settings import handle_change_setting as _handle_change_setting
from tl_web import uploads

handle_change_setting = partial(_handle_change_setting, check_writer=False)

MIB = 1024 * 1024
OWN = "http://127.0.0.1"
NAME = "secret-site-photo-7731.jpg"
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01"
PNG_HEAD = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
WEBP_HEAD = b"RIFF\x24\x00\x00\x00WEBPVP8 "


def body(head: bytes, n: int = 0, size: int = 200) -> bytes:
    return (head + b"%08d" % n).ljust(size, b"x")


def jpeg(n: int = 0, size: int = 200) -> bytes:
    return body(JPEG_HEAD, n, size)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def up(light_world: Any) -> SimpleNamespace:
    """The world's app with the upload route mounted, and helpers that act as a signed-in person."""
    world = light_world
    world.app = world.make_app()

    def setting(key: str, value: int) -> None:
        with world.backend(False) as uow:
            handle_change_setting(
                uow,
                ChangeSetting(
                    actor="user:boss", source="test", scope="company", key=key, layer="company",
                    value=value, reason="test", accept_risk=True,
                ),
            )  # fmt: skip

    def post(
        web: Any,
        data: bytes | None = None,
        *,
        project: str = "P123",
        name: str = NAME,
        content_type: str = "image/jpeg",
        fields: dict[str, str] | None = None,
        files: Any = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        sent = files if files is not None else {"file": (name, data, content_type)}
        return web.client.post(
            f"/web/uploads/p/{project}",
            files=sent,
            data=fields or {},
            headers=web.headers() if headers is None else headers,
        )

    def rows() -> list[Any]:
        with world.backend(True) as uow:
            from sqlalchemy import text

            return list(
                uow.conn().execute(text("SELECT id, account_id, project_id FROM pending_upload"))
            )

    return SimpleNamespace(world=world, setting=setting, post=post, rows=rows)


def error_of(response: Any) -> str:
    return str(response.json()["error"])


# --- the three types, from the bytes ---------------------------------------------------------


@pytest.mark.parametrize(
    ("head", "media_type"),
    [(JPEG_HEAD, "image/jpeg"), (PNG_HEAD, "image/png"), (WEBP_HEAD, "image/webp")],
)
def test_an_image_is_201_with_the_media_type_of_its_bytes(
    up: Any, head: bytes, media_type: str
) -> None:
    web = up.world.web("bob")
    data = body(head, 1)
    response = up.post(web, data, content_type="text/plain", name="x.txt")
    assert response.status_code == 201
    assert response.headers["cache-control"] == "private, no-store"
    got = response.json()
    assert set(got) == {"upload_id", "sha256", "size", "media_type", "repeated"}
    assert (got["sha256"], got["size"], got["media_type"], got["repeated"]) == (
        sha(data),
        len(data),
        media_type,
        False,
    )
    assert [(r.id, r.account_id, r.project_id) for r in up.rows()] == [
        (got["upload_id"], "user:bob", "P123")
    ]


def test_a_png_sent_as_a_jpeg_is_a_png(up: Any) -> None:
    web = up.world.web("bob")
    response = up.post(web, body(PNG_HEAD), name="x.jpg", content_type="image/jpeg")
    assert response.status_code == 201 and response.json()["media_type"] == "image/png"


@pytest.mark.parametrize(
    "data",
    [
        b"GIF89a\x01\x00\x01\x00" + b"x" * 60,
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"<html><script>alert(1)</script></html>",
    ],
)
def test_gif_svg_and_html_named_as_a_jpeg_are_422(up: Any, data: bytes) -> None:
    response = up.post(up.world.web("bob"), data, name="a.jpg", content_type="image/jpeg")
    assert response.status_code == 422 and error_of(response) == "not_an_image"
    assert up.rows() == []


def test_an_empty_file_a_third_kind_and_a_wrong_hash_are_422(up: Any) -> None:
    web = up.world.web("bob")
    assert error_of(up.post(web, b"")) == "empty"
    third = up.post(web, jpeg(1), fields={"kind": "video"})
    assert (third.status_code, error_of(third)) == (422, "kind_not_supported")
    wrong = up.post(web, jpeg(1), fields={"sha256": sha(b"other")})
    assert (wrong.status_code, error_of(wrong)) == (422, "hash_mismatch")
    right = up.post(web, jpeg(1), fields={"sha256": sha(jpeg(1)), "kind": "photo"})
    assert right.status_code == 201
    assert len(up.rows()) == 1


def test_the_same_bytes_again_answer_the_same_id(up: Any) -> None:
    web = up.world.web("bob")
    first = up.post(web, jpeg(1)).json()
    again = up.post(web, jpeg(1), name="other-name.jpg")
    assert again.status_code == 201
    assert again.json() == {**first, "repeated": True}
    assert len(up.rows()) == 1


# --- sizes -----------------------------------------------------------------------------------


def test_a_body_over_16_mib_is_413_payload_too_large(up: Any) -> None:
    response = up.post(up.world.web("bob"), jpeg(1, 16 * MIB + 1))
    assert response.status_code == 413 and error_of(response) == "payload_too_large"
    assert up.rows() == []


def test_a_15_mib_file_passes_and_one_byte_over_is_413_file_too_large(up: Any) -> None:
    web = up.world.web("bob")
    over = up.post(web, jpeg(1, 15 * MIB + 1))
    assert over.status_code == 413 and error_of(over) == "file_too_large"
    assert up.rows() == []
    assert up.post(web, jpeg(1, 15 * MIB)).status_code == 201


def test_the_body_limit_rows_are_in_order_and_the_others_are_unchanged(up: Any) -> None:
    prefixes = [p for p, _ in BODY_LIMITS]
    assert prefixes.index("/web/uploads/") < prefixes.index("/web/")
    assert dict(BODY_LIMITS)["/web/uploads/"] == 16 * MIB
    assert (
        dict(BODY_LIMITS)["/web/"] == 64 * 1024 and dict(BODY_LIMITS)["/web/sign-in"] == 16 * 1024
    )
    web = up.world.web("bob")
    headers = web.headers()
    big = {"x": "y" * (64 * 1024 + 1)}
    assert web.client.post("/web/sign-out", data=big, headers=headers).status_code == 413
    assert (
        web.client.post(
            "/web/nowhere", data={"x": "y" * (16 * 1024 + 1)}, headers=headers
        ).status_code
        == 404
    )
    sign_in = up.world.client().post(
        "/web/sign-in",
        data={"username": "bob", "password": "x" * (16 * 1024 + 1)},
        headers={"Origin": OWN},
    )
    assert sign_in.status_code == 413 and error_of(sign_in) == "payload_too_large"
    # the same size is fine under /web/uploads/ (a bad upload, not a 413)
    assert up.post(web, files={"file": ("a", b"x" * (100 * 1024), "text/plain")}).status_code == 422


# --- the form --------------------------------------------------------------------------------


def test_two_files_an_unknown_field_and_no_file_are_422_bad_upload(up: Any) -> None:
    web = up.world.web("bob")
    two = up.post(
        web,
        files=[
            ("file", ("a.jpg", jpeg(1), "image/jpeg")),
            ("file", ("b.jpg", jpeg(2), "image/jpeg")),
        ],
    )
    unknown = up.post(web, jpeg(1), fields={"note": "hello"})
    nofile = up.post(web, files={"sha256": (None, sha(b"x"))})
    other_name = up.post(web, files={"photo": ("a.jpg", jpeg(1), "image/jpeg")})
    as_text = up.post(web, files={"file": (None, "just text")})
    for response in (two, unknown, nofile, other_name, as_text):
        assert response.status_code == 422 and error_of(response) == "bad_upload"
    json_body = web.client.post("/web/uploads/p/P123", json={"file": "x"}, headers=web.headers())
    assert json_body.status_code == 422 and error_of(json_body) == "bad_upload"
    assert up.rows() == []


# --- CSRF, sessions --------------------------------------------------------------------------


def test_csrf_is_refused_before_any_body_is_read(up: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    web = up.world.web("bob")

    async def never(*_: Any) -> Any:
        raise AssertionError("the form was read before the CSRF check")

    monkeypatch.setattr(uploads, "_read_form", never)
    monkeypatch.setattr(uploads, "_admit", never)
    huge = jpeg(1, 12 * MIB)
    refusals = {
        "no header": {"Origin": OWN},
        "a wrong token": {"Origin": OWN, "X-CSRF-Token": "nope"},
        "another session's token": {"Origin": OWN, "X-CSRF-Token": up.world.web("ctl").csrf},
        "a foreign origin": {"Origin": "http://evil.example", "X-CSRF-Token": web.csrf},
        "no origin": {"X-CSRF-Token": web.csrf},
    }
    bodies = set()
    for what, headers in refusals.items():
        response = up.post(web, huge, headers=headers)
        assert response.status_code == 403 and error_of(response) == "csrf_refused", what
        bodies.add(response.content)
    assert len(bodies) == 1
    # the token in a form field is not a token here
    in_form = up.post(web, huge, fields={"csrf": web.csrf}, headers={"Origin": OWN})
    assert in_form.status_code == 403
    assert up.rows() == []


def test_no_session_is_the_answer_of_every_other_web_post(up: Any) -> None:
    anonymous = up.world.client()
    other = anonymous.post("/web/sign-out", headers={"Origin": OWN})
    response = anonymous.post(
        "/web/uploads/p/P123",
        files={"file": ("a.jpg", jpeg(1), "image/jpeg")},
        headers={"Origin": OWN},
    )
    assert response.status_code == other.status_code
    assert up.rows() == []


def test_an_agent_token_behind_the_cookie_is_the_existing_401(up: Any) -> None:
    web = up.world.web("bot")
    agent = up.post(web, jpeg(1))
    sign_out = web.client.post("/web/sign-out", headers=web.headers())
    assert agent.status_code == sign_out.status_code == 401
    assert up.rows() == []


def test_a_get_is_not_the_route(up: Any) -> None:
    web = up.world.web("bob")
    assert web.client.get("/web/uploads/p/P123").status_code in {404, 405}


# --- project, rate, bound --------------------------------------------------------------------


def test_a_bad_project_id_is_the_one_404_page(up: Any) -> None:
    web = up.world.web("bob")
    missing = web.client.get("/web/nowhere")
    for project in ("bad%20id", "-x", "a" * 65):
        response = up.post(web, jpeg(1), project=project)
        assert response.status_code == 404 and response.content == missing.content


def test_the_rate_is_read_on_each_request_and_counts_repeats(up: Any) -> None:
    up.setting("web.upload.rate_per_10min", 2)
    web = up.world.web("bob")
    assert up.post(web, jpeg(1)).status_code == 201
    assert up.post(web, jpeg(1)).json()["repeated"] is True  # a repeat counts
    third = up.post(web, jpeg(2))
    assert third.status_code == 429 and error_of(third) == "rate_limited"
    assert 1 <= int(third.headers["retry-after"]) <= 600
    assert third.headers["cache-control"] == "private, no-store"
    assert len(up.rows()) == 1
    # per person: another account is not held back
    assert up.post(up.world.web("ctl"), jpeg(2)).status_code == 201
    up.setting("web.upload.rate_per_10min", 3)  # the setting is live: no restart
    assert up.post(web, jpeg(2)).status_code == 201


def test_a_404_does_not_count_against_the_rate(up: Any) -> None:
    up.setting("web.upload.rate_per_10min", 1)
    web = up.world.web("bob")
    for _ in range(3):
        assert up.post(web, jpeg(1), project="bad%20id").status_code == 404
    assert up.post(web, jpeg(1)).status_code == 201


def test_the_held_bound_refuses_the_third_distinct_file_but_not_a_repeat(up: Any) -> None:
    up.setting("web.upload.held_max_count", 2)
    web = up.world.web("bob")
    first = up.post(web, jpeg(1)).json()
    assert up.post(web, jpeg(2)).status_code == 201
    third = up.post(web, jpeg(3))
    assert third.status_code == 429 and error_of(third) == "held_full"
    assert 1 <= int(third.headers["retry-after"]) <= 3600
    again = up.post(web, jpeg(1))
    assert again.status_code == 201 and again.json() == {**first, "repeated": True}
    assert len(up.rows()) == 2


# --- what is never said ----------------------------------------------------------------------


def test_no_answer_log_line_or_header_carries_the_file_name_or_another_hash(
    up: Any, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    bob, ctl = up.world.web("bob"), up.world.web("ctl")
    mine, theirs = jpeg(1), jpeg(2)
    answers = [
        up.post(bob, mine),
        up.post(ctl, theirs),
        up.post(bob, b"GIF89a" + b"x" * 40),
        up.post(bob, b""),
        up.post(bob, mine, fields={"sha256": sha(b"other")}),
        up.post(bob, theirs),  # bob sends bytes that only ctl holds: a new upload of his own
    ]
    for response in answers:
        shown = response.text + str(dict(response.headers))
        assert NAME not in shown and "7731" not in shown
    refusals = [r for r in answers if r.status_code != 201]
    for response in refusals:  # a refusal names no hash at all
        assert sha(mine) not in response.text and sha(theirs) not in response.text
    assert answers[5].json()["upload_id"] != answers[1].json()["upload_id"]
    assert NAME not in caplog.text and "7731" not in caplog.text
    assert sha(theirs) not in "".join(r.getMessage() for r in caplog.records)


def test_the_route_is_out_of_the_openapi_schema(up: Any) -> None:
    schema = up.world.app.openapi()
    assert not any("uploads" in path for path in schema["paths"] if path.startswith("/web"))


# --- snapshots (P2-MOD3 S2) ------------------------------------------------------------------


def picture(width: int = 3000, height: int = 2000, *, tagged: bool = True) -> bytes:
    info = PngInfo()
    info.add_text("Comment", "SECRET-OPERATOR")
    out = io.BytesIO()
    Image.new("RGB", (width, height), "navy").save(
        out, format="PNG", pnginfo=info if tagged else None
    )
    return out.getvalue()


def snapshot_rows(up: Any) -> list[Any]:
    with up.world.backend(True) as uow:
        return list(
            uow.conn().execute(
                text("SELECT id, kind, content_sha256, size_bytes, media_type FROM pending_upload")
            )
        )


def test_a_snapshot_is_201_held_as_the_reencoded_copy_of_kind_snapshot(up: Any) -> None:
    web = up.world.web("bob")
    sent = picture(5000, 3000)
    response = up.post(web, sent, fields={"kind": "snapshot", "sha256": sha(sent)})
    assert response.status_code == 201
    got = response.json()
    assert got["media_type"] == "image/png" and got["repeated"] is False
    assert got["sha256"] != sha(sent) and got["size"] != len(sent)  # the copy's, not the sent
    [row] = snapshot_rows(up)
    assert (row.id, row.kind, row.content_sha256, row.size_bytes) == (
        got["upload_id"],
        "snapshot",
        got["sha256"],
        got["size"],
    )
    held = PendingUploads(up.world.app.state.ctx.objects)
    with up.world.backend(True) as uow:
        found = held.find(uow, actor="user:bob", project="P123", upload_id=got["upload_id"])
        assert found is not None
        stored = held.open(found).read()
    assert sha(stored) == got["sha256"] and b"SECRET" not in stored
    image = Image.open(io.BytesIO(stored))
    assert (image.format, max(image.size), image.info) == ("PNG", 4096, {})


def test_the_same_snapshot_again_answers_the_same_id_and_another_account_cannot_find_it(
    up: Any,
) -> None:
    bob = up.world.web("bob")
    sent = picture(600, 400)
    first = up.post(bob, sent, fields={"kind": "snapshot"}).json()
    again = up.post(bob, sent, fields={"kind": "snapshot"}).json()
    assert again == {**first, "repeated": True}
    assert len(snapshot_rows(up)) == 1
    held = PendingUploads(up.world.app.state.ctx.objects)
    with up.world.backend(True) as uow:
        for actor, project in (("user:ctl", "P123"), ("user:bob", "P999")):
            assert (
                held.find(uow, actor=actor, project=project, upload_id=first["upload_id"]) is None
            )
        assert held.find(uow, actor="user:bob", project="P123", upload_id=first["upload_id"])


def test_a_photo_and_a_snapshot_of_the_same_account_sit_side_by_side(up: Any) -> None:
    web = up.world.web("bob")
    assert up.post(web, jpeg(1)).status_code == 201
    assert up.post(web, picture(60, 40), fields={"kind": "snapshot"}).status_code == 201
    assert sorted(r.kind for r in snapshot_rows(up)) == ["photo", "snapshot"]


def test_the_declared_hash_of_a_snapshot_is_that_of_the_bytes_sent(up: Any) -> None:
    web = up.world.web("bob")
    sent = picture(60, 40)
    wrong = up.post(web, sent, fields={"kind": "snapshot", "sha256": sha(b"other")})
    assert (wrong.status_code, error_of(wrong)) == (422, "hash_mismatch")
    assert snapshot_rows(up) == []


def test_a_snapshot_that_is_not_a_picture_the_server_can_take_is_422(up: Any) -> None:
    web = up.world.web("bob")
    webp = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(webp, format="WEBP")
    gif = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(gif, format="GIF")
    cases = {
        "webp": (webp.getvalue(), "snapshot_type"),
        "gif": (gif.getvalue(), "not_an_image"),
        "a jpeg signature on nothing": (jpeg(1), "image_refused"),
        "17 megapixels": (picture(5000, 3400, tagged=False), "image_refused"),
    }
    for name, (data, code) in cases.items():
        response = up.post(web, data, fields={"kind": "snapshot"})
        assert (response.status_code, error_of(response)) == (422, code), name
        assert "SECRET" not in response.text and str(len(data)) not in response.json()["message"]
    assert snapshot_rows(up) == []


def test_a_snapshot_over_2_mib_is_413_file_too_large(up: Any) -> None:
    web = up.world.web("bob")
    over = up.post(web, jpeg(1, SNAPSHOT_MAX_BYTES + 1), fields={"kind": "snapshot"})
    assert (over.status_code, error_of(over)) == (413, "file_too_large")
    assert snapshot_rows(up) == []


def test_a_snapshot_counts_against_the_rate_and_the_held_bound(up: Any) -> None:
    web = up.world.web("bob")
    up.setting("web.upload.held_max_count", 1)
    assert up.post(web, picture(60, 40), fields={"kind": "snapshot"}).status_code == 201
    full = up.post(web, picture(61, 40), fields={"kind": "snapshot"})
    assert (full.status_code, error_of(full)) == (429, "held_full")
    other = up.post(web, jpeg(2))  # a photo is counted with it
    assert (other.status_code, error_of(other)) == (429, "held_full")
    up.setting("web.upload.rate_per_10min", 3)
    limited = up.post(web, picture(62, 40), fields={"kind": "snapshot"})
    assert (limited.status_code, error_of(limited)) == (429, "rate_limited")  # 3 starts used
