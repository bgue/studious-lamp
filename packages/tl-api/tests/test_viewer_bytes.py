"""``GET /viewer-bytes/{token}``: the bytes of a stored model (ADR-0033 decision 4; P2-MOD2 S4).

A ledger with a public document, a restricted one and people of every kind; the token is issued by
``issue_token`` under the key the web mount put on ``app.state``. Every refusal is one 404, and the
whole answer (status, body, every header) is compared with and without ``Range``.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from starlette.requests import ClientDisconnect
from tl_api.app import create_app
from tl_api.auth import Forbidden
from tl_api.main import redact_code_paths
from tl_api.routes import viewer_bytes as vb
from tl_api.tokens import TokenStore
from tl_core import confidentiality as cf
from tl_core.auth import accounts, module_roles
from tl_core.auth.password import prepare_password
from tl_core.settings import set_setting
from tl_core.settings.checks import WRITE_CHECKS
from tl_core.viewer.bytes_token import issue_token, token_id
from tl_mod_documents.handlers.documents import (
    SetDocumentConfidentiality,
    handle_set_document_confidentiality,
)
from tl_mod_documents.testing import DocumentsWorld
from tl_mod_models.names import VIEW
from tl_testkit.api.harness import Harness

ORIGIN = "https://viewer.example.org"
PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
DATA = bytes(range(256)) * 40 + b"tail"  # 10244 bytes, every byte value in it
PASSWORD = "correct horse battery"
WHOLE_404 = (404, b"not found")


@dataclass
class Rig:
    h: Harness
    dw: DocumentsWorld
    client: TestClient
    key: bytes
    accounts: dict[str, str]
    open_file: str
    open_revision: str
    open_document: str
    secret_file: str

    def token(
        self,
        file_id: str | None = None,
        who: str = "bob",
        *,
        project: str = PROJECT,
        ttl: int = 300,
        at: int | None = None,
    ) -> str:
        return issue_token(
            self.key,
            file_id=file_id or self.open_file,
            project=project,
            account=self.accounts[who],
            issued_at=int(time.time()) if at is None else at,
            ttl_seconds=ttl,
        )

    def get(self, token: str, **headers: str) -> Any:
        return self.client.get(f"/viewer-bytes/{token}", headers=headers)


def whole(response: Any) -> tuple[int, bytes, dict[str, str]]:
    return response.status_code, response.content, dict(response.headers)


def configure(h: Harness, **values: Any) -> None:
    """Company settings written before the first request (the app reads the origin once)."""
    with patch.dict(WRITE_CHECKS, clear=True), h.backend(False) as uow:
        for key, value in values.items():
            set_setting(
                uow, key=key.replace("__", "."), layer="company", value=value,
                actor="system:test", source="test", reason="t", accept_risk=True,
            )  # fmt: skip


def build_rig(h: Harness, *, origin: str | None = ORIGIN) -> Rig:
    if origin is not None:
        configure(h, viewer__origin=origin)
    ids: dict[str, str] = {}
    people = (
        ("bob", ["user"], "person"),
        ("ctl", ["document_controller"], "person"),
        ("boss", ["admin"], "person"),
        ("sim1", ["user"], "sim"),
        ("bot", ["user"], "agent"),
    )
    with h.backend(False) as uow:
        for name, roles, kind in people:
            made = accounts.create_account(
                uow, username=name, display_name=name.title(), kind=kind, roles=roles,  # type: ignore[arg-type]
                password=prepare_password(PASSWORD, username=name) if kind != "agent" else None,
                by="svc:test",
            )  # fmt: skip
            ids[name] = made.account_id
    dw = DocumentsWorld(h.db, h.root / "objects")
    with cf.system_view():
        dw.register("DOC-0001")
        dw.register("DOC-0002", confidentiality="restricted")
        files: dict[str, str] = {}
        for number, data in (("DOC-0001", DATA), ("DOC-0002", b"restricted bytes")):
            dw.create_revision(number)
            dw.attach(number, "A", data=data)
            dw.issue(number, "A")
            rev = dw.revision(number, "A")
            row = dw.rows("SELECT file_id FROM cur_files WHERE record_id = :r", r=rev.id)
            files[number] = str(row[0]["file_id"])
    client = TestClient(h.app, base_url="http://127.0.0.1", raise_server_exceptions=False)
    h._clients.append(client)  # pyright: ignore[reportPrivateUsage]
    return Rig(
        h, dw, client, h.app.state.viewer_bytes_key, ids,
        files["DOC-0001"], dw.revision("DOC-0001", "A").id, dw.document("DOC-0001").id,
        files["DOC-0002"],
    )  # fmt: skip


@pytest.fixture
def rig(harness: Harness) -> Rig:
    return build_rig(harness)


# --- the happy path --------------------------------------------------------------------------


def test_a_get_serves_the_stored_bytes_with_the_exact_headers(rig: Rig) -> None:
    response = rig.get(rig.token())
    assert response.status_code == 200 and response.content == DATA
    headers = response.headers
    assert headers["access-control-allow-origin"] == ORIGIN
    assert headers["vary"] == "Origin"
    assert (
        headers["access-control-expose-headers"] == "Accept-Ranges, Content-Length, Content-Range"
    )
    assert headers["cache-control"] == "private, no-store"
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["content-type"] == "application/octet-stream"
    assert headers["accept-ranges"] == "bytes"
    assert headers["content-length"] == str(len(DATA))
    assert "access-control-allow-credentials" not in headers and "set-cookie" not in headers


def test_a_head_gives_the_length_and_no_body(rig: Rig) -> None:
    response = rig.client.head(f"/viewer-bytes/{rig.token()}")
    assert response.status_code == 200 and response.content == b""
    assert response.headers["content-length"] == str(len(DATA))
    assert response.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize(
    ("spec", "first", "last"),
    [
        ("bytes=0-99", 0, 99),
        ("bytes=1000-1999", 1000, 1999),
        ("bytes=10000-", 10000, len(DATA) - 1),
        ("bytes=-100", len(DATA) - 100, len(DATA) - 1),
        ("bytes=10-99999999", 10, len(DATA) - 1),
    ],
)
def test_one_range_is_a_206_with_its_content_range(
    rig: Rig, spec: str, first: int, last: int
) -> None:
    response = rig.get(rig.token(), Range=spec)
    assert response.status_code == 206
    assert response.content == DATA[first : last + 1]
    assert response.headers["content-range"] == f"bytes {first}-{last}/{len(DATA)}"
    assert response.headers["content-length"] == str(last - first + 1)
    assert response.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize("spec", ["bytes=0-1,5-9", "bytes=99999-", "bytes=-0"])
def test_several_ranges_and_an_unsatisfiable_one_are_416(rig: Rig, spec: str) -> None:
    for method in ("get", "head"):
        response = getattr(rig.client, method)(
            f"/viewer-bytes/{rig.token()}", headers={"Range": spec}
        )
        assert response.status_code == 416 and response.content == b""
        assert response.headers["content-range"] == f"bytes */{len(DATA)}"
        assert response.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize("spec", ["items=0-5", "bytes=9-3", "bytes=abc", "bytes=-"])
def test_a_range_header_that_is_no_range_is_ignored(rig: Rig, spec: str) -> None:
    response = rig.get(rig.token(), Range=spec)
    assert response.status_code == 200 and response.content == DATA


def test_the_range_parser_edges() -> None:
    assert vb.parse_range(None, 10) is None
    assert vb.parse_range("bytes=0-0", 10) == (0, 0)
    assert vb.parse_range("bytes=9-", 10) == (9, 9)
    with pytest.raises(vb.Unsatisfiable):
        vb.parse_range("bytes=10-", 10)
    with pytest.raises(vb.Unsatisfiable):
        vb.parse_range("bytes=0-", 0)  # an empty file has no byte to name


# --- CORS ------------------------------------------------------------------------------------


def test_the_preflight_is_the_same_for_a_valid_and_a_garbage_token(rig: Rig) -> None:
    valid = rig.client.options(f"/viewer-bytes/{rig.token()}")
    garbage = rig.client.options("/viewer-bytes/not-a-token")
    assert whole(valid) == whole(garbage)
    assert valid.status_code == 204
    h = valid.headers
    assert h["access-control-allow-methods"] == "GET, HEAD"
    assert h["access-control-allow-headers"] == "Range"
    assert h["access-control-max-age"] == "600"
    assert h["access-control-allow-origin"] == ORIGIN and h["vary"] == "Origin"


def test_the_preflight_reads_no_token(rig: Rig) -> None:
    with patch.object(vb, "verify_token", side_effect=AssertionError("read a token")):
        assert rig.client.options(f"/viewer-bytes/{rig.token()}").status_code == 204


def test_cors_headers_are_exact_on_200_206_404_and_options_and_never_allow_credentials(
    rig: Rig,
) -> None:
    answers = [
        rig.get(rig.token()),
        rig.get(rig.token(), Range="bytes=0-9"),
        rig.get("garbage"),
        rig.client.options("/viewer-bytes/garbage"),
        rig.client.head(f"/viewer-bytes/{rig.token()}"),
    ]
    assert [a.status_code for a in answers] == [200, 206, 404, 204, 200]
    for answer in answers:
        assert answer.headers["access-control-allow-origin"] == ORIGIN
        assert answer.headers["vary"] == "Origin"
        assert answer.headers["access-control-expose-headers"] == (
            "Accept-Ranges, Content-Length, Content-Range"
        )
        assert answer.headers["cache-control"] == "private, no-store"
        assert answer.headers["x-content-type-options"] == "nosniff"
        assert answer.headers["content-type"] == "application/octet-stream"
        assert answer.headers["accept-ranges"] == "bytes"
        assert "access-control-allow-credentials" not in answer.headers
        assert answer.headers["access-control-allow-origin"] != "*"


def test_a_request_origin_is_never_echoed(rig: Rig) -> None:
    for method in ("get", "options"):
        response = getattr(rig.client, method)(
            f"/viewer-bytes/{rig.token()}", headers={"Origin": "https://evil.example"}
        )
        assert response.headers["access-control-allow-origin"] == ORIGIN


def test_with_no_viewer_origin_no_allow_origin_header_is_set(harness: Harness) -> None:
    rig = build_rig(harness, origin=None)
    for answer in (rig.get(rig.token()), rig.get("garbage"), rig.client.options("/viewer-bytes/x")):
        assert "access-control-allow-origin" not in answer.headers
        assert answer.headers["vary"] == "Origin"


# --- one refusal -----------------------------------------------------------------------------


def swapped(rig: Rig, other_file: str) -> str:
    """A valid token's payload and mac with the file id of another file written into the payload."""
    version, body, mac = rig.token().split(".")
    import base64

    raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode()
    raw = raw.replace(rig.open_file, other_file)
    forged = base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
    return f"{version}.{forged}.{mac}"


def bad_tokens(rig: Rig) -> dict[str, str]:
    good = rig.token()
    return {
        "garbage": "not-a-token",
        "empty-ish": "x",
        "expired": rig.token(at=int(time.time()) - 4000),
        "wrong file": swapped(rig, rig.secret_file),
        "tampered": good[:-3] + ("AAA" if not good.endswith("AAA") else "BBB"),
        "truncated": good[: len(good) // 2],
        "another key": issue_token(
            b"k" * 32,
            file_id=rig.open_file,
            project=PROJECT,
            account=rig.accounts["bob"],
            issued_at=int(time.time()),
            ttl_seconds=300,
        ),  # fmt: skip
        "unknown file": rig.token("01J0000000000000000000NOPE"),
        "unknown account": issue_token(
            rig.key,
            file_id=rig.open_file,
            project=PROJECT,
            account="01J000000000000000000NOACC",
            issued_at=int(time.time()),
            ttl_seconds=300,
        ),  # fmt: skip
        "slashes": "a/b/c",
    }


def test_every_bad_token_is_one_404_with_and_without_a_range(rig: Rig) -> None:
    answers: dict[tuple[str, bool], tuple[int, bytes, dict[str, str]]] = {}
    for name, token in bad_tokens(rig).items():
        plain = whole(rig.get(token))
        ranged = whole(rig.get(token, Range="bytes=0-9"))
        assert plain[:2] == WHOLE_404, name
        assert plain == ranged, name  # the range changes nothing
        answers[(name, False)] = plain
    assert len(set(map(repr, answers.values()))) == 1  # and every cause is that one answer
    head = rig.client.head("/viewer-bytes/garbage")
    assert head.status_code == 404 and head.headers["content-length"] == str(len(WHOLE_404[1]))


# --- redemption: the filter again, as the issuing account -----------------------------------


def stop(rig: Rig, name: str, *, stopped: bool = True) -> None:
    with rig.h.backend(False) as uow:
        uow.conn().execute(
            text(
                "INSERT INTO cur_agent_stop (agent, account_id, stopped, stopped_at, stopped_by, "
                "reason, last_seq) VALUES (:a, :i, :s, '2026-12-01T00:00:00Z', 'user:boss', 't', 1)"
            ),
            {"a": f"agent:{name}", "i": rig.accounts[name], "s": 1 if stopped else 0},
        )


def reclassify(rig: Rig, document_id: str, value: str | None) -> None:
    with cf.system_view(), rig.h.backend(False) as uow:
        handle_set_document_confidentiality(
            uow,
            SetDocumentConfidentiality(
                actor="user:ctl", source="test", scope=SCOPE, stream_id=document_id,
                confidentiality=value, reason="test",  # type: ignore[arg-type]
            ),
        )  # fmt: skip


def refusal_of(rig: Rig) -> tuple[int, bytes, dict[str, str]]:
    return whole(rig.get("garbage"))


def test_the_readers_who_may_read_a_file_get_it_and_the_others_the_one_404(rig: Rig) -> None:
    expected = {"bob": False, "ctl": True, "boss": True, "sim1": False, "bot": False}
    nothing = refusal_of(rig)
    for who, may in expected.items():
        answer = rig.get(rig.token(rig.secret_file, who))
        if may:
            assert answer.status_code == 200 and answer.content == b"restricted bytes", who
        else:
            assert whole(answer) == nothing, who
        # the public file is read by every person; an agent is refused the Models view word
        # (``models.view`` is not an agent action: the same refusal ``GET /models`` gives it)
        public = rig.get(rig.token(rig.open_file, who))
        if who == "bot":
            assert whole(public) == nothing, who
        else:
            assert public.content == DATA, who


def test_a_file_reclassified_after_the_issue_is_the_404(rig: Rig) -> None:
    token = rig.token()
    assert rig.get(token).status_code == 200
    reclassify(rig, rig.open_document, "restricted")
    assert whole(rig.get(token)) == refusal_of(rig)
    assert whole(rig.get(token, Range="bytes=0-4")) == refusal_of(rig)
    controller = rig.token(who="ctl")
    assert rig.get(controller).status_code == 200  # who may still read it still reads it
    reclassify(rig, rig.open_document, None)
    assert rig.get(token).content == DATA  # and nothing is remembered: it is read again


def test_a_disabled_issuing_account_is_the_404(rig: Rig) -> None:
    token = rig.token()
    assert rig.get(token).status_code == 200
    with rig.h.backend(False) as uow:
        accounts.disable(uow, account_id=rig.accounts["bob"], by="svc:test", reason="left")
    assert whole(rig.get(token)) == refusal_of(rig)
    assert whole(rig.get(token, Range="bytes=0-4")) == refusal_of(rig)


def let_agents_view_models(rig: Rig) -> None:
    """Open ``models.view`` to agents (it is not an agent action) so the stop switch is reached."""
    auth = rig.h.app.state.ctx.authorizer
    auth._agent_actions = auth._agent_actions | {VIEW}  # pyright: ignore[reportPrivateUsage]


def test_a_stopped_issuing_agent_is_the_404_and_a_running_one_reads(rig: Rig) -> None:
    let_agents_view_models(rig)
    token = rig.token(who="bot")
    assert rig.get(token).content == DATA  # an agent reads as the agent viewer
    stop(rig, "bot")
    assert whole(rig.get(token)) == refusal_of(rig)
    assert whole(rig.get(token, Range="bytes=0-4")) == refusal_of(rig)


def test_a_reader_without_the_models_view_word_is_the_404_at_redemption(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Same word, same read (ADR-0023 as amended): a token issued before the word was revoked
    fails the same way, with and without ``Range``; the word is read again at bytes time."""
    token = rig.token()
    assert rig.get(token).content == DATA
    real = module_roles.holds_word

    def revoked(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if kwargs["module"] == "models" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", revoked)
    assert whole(rig.get(token)) == refusal_of(rig)
    assert whole(rig.get(token, Range="bytes=0-4")) == refusal_of(rig)
    assert whole(rig.client.head(f"/viewer-bytes/{token}")) == (
        404, b"", whole(rig.client.head("/viewer-bytes/garbage"))[2]
    )  # fmt: skip
    monkeypatch.setattr(module_roles, "holds_word", real)
    assert rig.get(token).content == DATA


def test_a_legacy_hook_that_refuses_is_the_404_not_a_403(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``create_app(authorize_hook=...)`` raises ``tl_api.auth.Forbidden``: the one refusal."""
    token = rig.token()
    assert rig.get(token).content == DATA

    def deny(actor: str, action: str, resource: str) -> None:
        raise Forbidden("no")

    monkeypatch.setattr(rig.h.app.state.ctx, "authorize", deny)
    assert whole(rig.get(token)) == refusal_of(rig)
    assert whole(rig.get(token, Range="bytes=0-4")) == refusal_of(rig)


def test_a_get_is_served_as_a_closing_stream(rig: Rig) -> None:
    """Through ``serve``: a revert to a plain ``StreamingResponse`` is caught here."""
    from starlette.requests import Request

    token = rig.token()
    scope = {
        "type": "http", "method": "GET", "path": f"/viewer-bytes/{token}", "headers": [],
        "query_string": b"", "app": rig.h.app, "path_params": {"token": token},
    }  # fmt: skip
    response = vb.serve(Request(scope), token)
    assert isinstance(response, vb._ClosingStream)  # pyright: ignore[reportPrivateUsage]
    response._data.close()  # pyright: ignore[reportPrivateUsage]


def test_the_open_object_is_closed_when_the_client_goes_before_the_first_chunk() -> None:
    import asyncio
    import io

    data = io.BytesIO(b"abcdef")

    async def gone(message: Any) -> None:
        raise OSError("client disconnected")

    async def receive() -> Any:
        return {"type": "http.disconnect"}

    response = vb._ClosingStream(  # pyright: ignore[reportPrivateUsage]
        data,
        vb._slice(data, 0, 6, "tid"),
        status_code=200,
        headers={},  # pyright: ignore[reportPrivateUsage]
    )
    scope = {"type": "http", "method": "GET", "asgi": {"spec_version": "2.4"}}
    with pytest.raises(ClientDisconnect):
        asyncio.run(response(scope, receive, gone))
    assert data.closed  # the generator never ran; the response closed it


def test_a_file_of_another_project_than_the_token_is_the_404(rig: Rig) -> None:
    assert whole(rig.get(rig.token(project="OTHER"))) == refusal_of(rig)
    assert whole(rig.get(rig.token(project="P12"))) == refusal_of(rig)


def test_a_file_over_the_size_limit_is_refused_never_cut_short(rig: Rig) -> None:
    configure(rig.h, viewer__bytes_max_size=len(DATA) - 1)
    assert whole(rig.get(rig.token())) == refusal_of(rig)
    assert whole(rig.get(rig.token(), Range="bytes=0-4")) == refusal_of(rig)
    configure(rig.h, viewer__bytes_max_size=len(DATA))
    assert rig.get(rig.token()).content == DATA  # read at use: the next request sees the row


@pytest.mark.parametrize("state", ["quarantined", "rejected"])
def test_a_file_that_is_not_available_is_the_404(rig: Rig, state: str) -> None:
    with rig.h.backend(False) as uow:
        uow.conn().execute(
            text("UPDATE cur_files SET status = :s WHERE file_id = :f"),
            {"s": state, "f": rig.open_file},
        )
    assert whole(rig.get(rig.token())) == refusal_of(rig)


def test_a_missing_object_is_the_404_not_a_500(rig: Rig) -> None:
    sha = rig.dw.rows("SELECT sha256 FROM cur_files WHERE file_id = :f", f=rig.open_file)[0]
    path = Path(rig.h.root / "objects")
    victims = [p for p in path.rglob("*") if p.is_file() and sha["sha256"] in p.name]
    assert victims, "the object file was not found"
    for victim in victims:
        victim.unlink()
    assert whole(rig.get(rig.token())) == refusal_of(rig)


def test_the_one_token_serves_one_file_only(rig: Rig) -> None:
    token = rig.token(rig.open_file)
    assert rig.get(token).content == DATA
    # no path or query reaches another file: the token is the whole of the address
    assert rig.client.get(f"/viewer-bytes/{token}?file={rig.secret_file}").content == DATA


# --- no cookie, no leak ----------------------------------------------------------------------


def test_a_session_cookie_changes_nothing_and_none_is_set(rig: Rig) -> None:
    cookie = {"Cookie": "tl_session=whatever; other=1"}
    for token in (rig.token(), "garbage"):
        plain = rig.get(token)
        with_cookie = rig.get(token, **cookie)
        assert whole(plain) == whole(with_cookie)
        assert "set-cookie" not in with_cookie.headers


def test_no_bearer_token_is_needed_and_a_bad_one_changes_nothing(rig: Rig) -> None:
    good = rig.token()
    answer = rig.get(good, Authorization="Bearer not-a-token")
    assert answer.status_code == 200 and answer.content == DATA


def test_the_token_never_reaches_a_log_record(rig: Rig, caplog: pytest.LogCaptureFixture) -> None:
    token = rig.token()
    with caplog.at_level(logging.DEBUG):
        rig.get(token)
        rig.get(token, Range="bytes=0-4")
        rig.get("garbage-token-text")
    # the test client logs its own request line (httpx2); every record of the server is checked
    server = "\n".join(r.getMessage() for r in caplog.records if not r.name.startswith("httpx"))
    assert "viewer bytes" in server  # the filter is not hiding an empty log
    assert token not in server and "garbage-token-text" not in server
    lines = [r.getMessage() for r in caplog.records if r.name == "tl_api.viewer_bytes"]
    assert any(
        f"token_id={token_id(token)}" in m and "status=served bytes=10244" in m for m in lines
    )
    assert any(f"token_id={token_id(token)}" in m and "bytes=5" in m for m in lines)
    assert any("status=404 bytes=0" in m for m in lines)


def test_the_access_log_filter_redacts_the_token_path(rig: Rig) -> None:
    token = rig.token()
    line = f'127.0.0.1 - "GET /viewer-bytes/{token} HTTP/1.1" 200'
    clean = redact_code_paths(line)
    assert token not in clean and "/viewer-bytes/<redacted>" in clean
    assert redact_code_paths("/viewer-bytes/a.b-c_d?x=1").startswith("/viewer-bytes/<redacted>")


# --- the web off -----------------------------------------------------------------------------


def test_with_the_web_off_the_path_answers_as_any_unknown_path(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TL_WEB", "off")
    off = create_app(
        harness.backend,
        settings=harness.settings,
        tokens=TokenStore(harness.settings.tokens_path),
        files_service=harness.service,
        object_store=harness.store,
    )
    client = TestClient(off, raise_server_exceptions=False)
    unknown = client.get("/not-a-route/abc")
    for method in ("get", "head", "options"):
        answer = getattr(client, method)("/viewer-bytes/abc")
        mirror = getattr(client, method)("/not-a-route/abc")
        assert whole(answer) == whole(mirror), method
    assert unknown.status_code == 401
    assert not hasattr(off.state, "viewer_bytes_key")


def test_the_route_is_not_in_the_openapi_document(rig: Rig) -> None:
    assert not any("viewer-bytes" in path for path in rig.h.app.openapi()["paths"])


# --- the key, the settings -------------------------------------------------------------------


def test_the_route_reads_the_key_from_app_state_only(rig: Rig) -> None:
    token = rig.token()
    assert rig.get(token).status_code == 200
    rig.h.app.state.viewer_bytes_key = b"x" * 32
    assert whole(rig.get(token)) == refusal_of(rig)


def test_the_ttl_and_size_rows_fall_back_to_their_defaults(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    for value, ttl in ((120, 120), (59, 300), (901, 300), (None, 300), ("300", 300), (True, 300)):
        monkeypatch.setattr(vb, "value_of", lambda conn, key, v=value: v)
        assert vb.bytes_ttl(None) == ttl, value  # type: ignore[arg-type]
    default = vb.DEFAULT_MAX_SIZE
    cases = (
        (1, 1),
        (0, default),
        (vb.MAX_SIZE_BOUND + 1, default),
        (None, default),
        (2.5, default),
        (False, default),
    )
    for value, size in cases:
        monkeypatch.setattr(vb, "value_of", lambda conn, key, v=value: v)
        assert vb.bytes_max_size(None) == size, value  # type: ignore[arg-type]


def test_the_rows_read_at_use_default_to_300_seconds_and_2_gib(rig: Rig) -> None:
    with rig.h.backend(True) as uow:
        assert vb.bytes_ttl(uow.conn()) == 300
        assert vb.bytes_max_size(uow.conn()) == 2 * 1024**3
    configure(rig.h, viewer__bytes_ttl_seconds=600)
    with rig.h.backend(True) as uow:
        assert vb.bytes_ttl(uow.conn()) == 600  # not cached


def test_issue_token_enforces_the_ttl_bounds_the_row_promises(rig: Rig) -> None:
    for ttl in (59, 901):
        with pytest.raises(ValueError):
            rig.token(ttl=ttl)
    assert rig.token(ttl=60) and rig.token(ttl=900)
