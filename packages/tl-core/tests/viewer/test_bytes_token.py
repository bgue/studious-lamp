"""The signed token of the viewer-bytes route (ADR-0033 decision 4, P2-MOD2 S3)."""

from __future__ import annotations

import ast
import base64
import hmac
import json
import logging
from pathlib import Path
from unittest import mock

import pytest
from tl_core.viewer import bytes_token as bt

KEY = bt.derive_key(b"web-secret-for-tests")
NOW = 1_800_000_000
FILE = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
PROJECT = "project:P123"
ACCOUNT = "user:uma"
RANDOM = bytes(range(16))


def make(**over: object) -> str:
    fields: dict[str, object] = {
        "file_id": FILE,
        "project": PROJECT,
        "account": ACCOUNT,
        "issued_at": NOW,
        "ttl_seconds": 300,
        "random_id": RANDOM,
    }
    fields.update(over)
    return bt.issue_token(KEY, **fields)  # type: ignore[arg-type]


def tamper(token: str, **change: object) -> str:
    """The token with one claim changed and the original mac kept."""
    version, body, tag = token.split(".")
    pad = "=" * (-len(body) % 4)
    claims = json.loads(base64.urlsafe_b64decode(body + pad))
    claims.update(change)
    raw = json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()
    return ".".join([version, base64.urlsafe_b64encode(raw).decode().rstrip("="), tag])


def test_round_trip() -> None:
    token = make()
    claims = bt.verify_token(KEY, token, now=NOW + 10)
    assert claims == bt.Claims(FILE, PROJECT, ACCOUNT, NOW + 300, RANDOM)
    assert token.startswith("v1.") and token.count(".") == 2 and "=" not in token


def test_expiry_is_exclusive() -> None:
    token = make()
    assert bt.verify_token(KEY, token, now=NOW + 299) is not None
    assert bt.verify_token(KEY, token, now=NOW + 300) is None
    assert bt.verify_token(KEY, token, now=NOW + 301) is None


@pytest.mark.parametrize(
    "change",
    [
        {"f": "01ARZ3NDEKTSV4RRFFQ69G5FAW"},
        {"p": "project:P999"},
        {"a": "user:other"},
        {"e": NOW + 900},
        {"r": base64.urlsafe_b64encode(bytes(16)).decode().rstrip("=")},
    ],
)
def test_a_changed_claim_fails(change: dict[str, object]) -> None:
    token = make()
    assert bt.verify_token(KEY, tamper(token, **change), now=NOW) is None
    assert bt.verify_token(KEY, token, now=NOW) is not None


def test_another_key_fails() -> None:
    other = bt.derive_key(b"another-secret")
    assert bt.verify_token(other, make(), now=NOW) is None


def test_the_key_has_its_own_label() -> None:
    assert KEY != b"web-secret-for-tests"
    assert KEY == bt.derive_key(b"web-secret-for-tests")
    assert bt.derive_key(b"a") != bt.derive_key(b"b")
    with pytest.raises(ValueError):
        bt.derive_key(b"")


def test_every_malformed_token_is_none() -> None:
    token = make()
    version, body, tag = token.split(".")
    bad = [
        "",
        "v1",
        "v1.",
        "v1..",
        token[:-4],
        token[: len(token) // 2],
        token + "A",
        f"v1.{body}",
        f"v2.{body}.{tag}",
        f"V1.{body}.{tag}",
        f"{body}.{tag}",
        f"v1.{body}.{tag}.extra",
        f"v1.{body}.!!!!",
        f"v1.!!!!.{tag}",
        f"v1.{body}=.{tag}",
        "v1." + "A" * 5000 + "." + tag,
        "é" + token,
    ]
    for text in bad:
        assert bt.verify_token(KEY, text, now=NOW) is None, text[:20]


def test_a_signed_payload_of_the_wrong_shape_is_none() -> None:
    """A payload the key signed but that is not a claim set: every shape is refused alike."""
    good = json.loads(base64.urlsafe_b64decode(make().split(".")[1] + "=" * 4))

    def signed(payload: bytes) -> str:
        body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
        mac = bt._mac(KEY, f"v1.{body}")
        return f"v1.{body}.{bt._b64(mac)}"

    def dump(claims: dict[str, object]) -> bytes:
        return json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()

    assert bt.verify_token(KEY, signed(dump(good)), now=NOW) is not None
    for payload in (
        b"not json",
        b"[]",
        b"\xff\xfe",
        dump({**good, "v": 2}),
        dump({**good, "e": "soon"}),
        dump({**good, "e": True}),
        dump({**good, "f": 7}),
        dump({**good, "r": "AAAA"}),
        dump({**good, "extra": 1}),
        dump({k: v for k, v in good.items() if k != "a"}),
    ):
        assert bt.verify_token(KEY, signed(payload), now=NOW) is None, payload


def test_ttl_bounds() -> None:
    for ttl in (59, 901, 0, -1):
        with pytest.raises(ValueError):
            make(ttl_seconds=ttl)
    for ttl in (60, 900):
        claims = bt.verify_token(KEY, make(ttl_seconds=ttl), now=NOW)
        assert claims is not None and claims.expires_at == NOW + ttl
    with pytest.raises(ValueError):
        make(random_id=b"short")


def test_two_tokens_for_one_file_differ() -> None:
    first = bt.issue_token(
        KEY, file_id=FILE, project=PROJECT, account=ACCOUNT, issued_at=NOW, ttl_seconds=300
    )
    second = bt.issue_token(
        KEY, file_id=FILE, project=PROJECT, account=ACCOUNT, issued_at=NOW, ttl_seconds=300
    )
    assert first != second
    one, two = (bt.verify_token(KEY, t, now=NOW) for t in (first, second))
    assert one is not None and two is not None and one.random_id != two.random_id
    assert len(one.random_id) == 16


def test_token_id_is_stable_and_not_a_prefix() -> None:
    token = make()
    ident = bt.token_id(token)
    assert ident == bt.token_id(token) and len(ident) == 16
    int(ident, 16)
    assert not token.startswith(ident) and ident not in token
    assert bt.token_id(make(file_id="01ARZ3NDEKTSV4RRFFQ69G5FAW")) != ident


def test_the_module_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        token = make()
        bt.verify_token(KEY, token, now=NOW)
        bt.verify_token(KEY, token + "x", now=NOW)
        bt.verify_token(KEY, token, now=NOW + 999)
    assert token not in caplog.text
    assert not [r for r in caplog.records if token in r.getMessage() or token in str(r.args)]


def test_the_mac_is_compared_in_constant_time() -> None:
    with mock.patch.object(hmac, "compare_digest", wraps=hmac.compare_digest) as spy:
        assert bt.verify_token(KEY, make(), now=NOW) is not None
        assert spy.called
        spy.reset_mock()
        assert bt.verify_token(KEY, "garbage", now=NOW) is None
        assert spy.called  # a bad shape costs the same comparison


def test_the_module_imports_no_environment_and_no_module() -> None:
    tree = ast.parse(Path(bt.__file__).read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    assert "os" not in names and "sys" not in names
    assert not [n for n in names if n.startswith(("tl_models", "tl_mod_", "tl_web", "tl_api"))]
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    used |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    assert not used & {"environ", "getenv", "os"}
