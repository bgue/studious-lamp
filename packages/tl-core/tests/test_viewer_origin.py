"""The viewer origin rules and the pinned public suffix list (P2-VP2-S2; ADR-0033 decision 5)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest
from tl_core.settings import checks
from tl_core.settings.registry import definitions
from tl_core.viewer import origin as o
from tl_core.viewer.origin import (
    REFUSE_IP,
    REFUSE_NO_DOMAIN,
    REFUSE_NO_PRODUCT,
    REFUSE_SAME_DOMAIN,
    REFUSE_SAME_ORIGIN,
    REFUSE_SHAPE,
    REFUSE_SHARED_HOST,
    SHARED_PATH_HOSTS,
    check_viewer_origin,
    registrable_domain,
)

VIEWER = Path(o.__file__).resolve().parent
DAT = VIEWER / "data" / "public_suffix_list.dat"
PRODUCT = "https://app.example.com"

# (value, product origin, dev, the answer): the table of the rules
TABLE: list[tuple[str, str, bool, str | None]] = [
    ("https://viewer.example.org", PRODUCT, False, None),
    ("https://viewer.example.org:8443", PRODUCT, False, None),
    ("https://xn--bcher-kva.example", PRODUCT, False, None),
    ("", PRODUCT, False, None),  # empty is "no viewer": it is how the setting is cleared
    ("", "", False, None),
    # the product's own origin and the same registrable domain
    (PRODUCT, PRODUCT, False, REFUSE_SAME_ORIGIN),
    ("https://viewer.example.com", PRODUCT, False, REFUSE_SAME_DOMAIN),
    ("https://example.com", PRODUCT, False, REFUSE_SAME_DOMAIN),
    ("https://deep.er.example.com", PRODUCT, False, REFUSE_SAME_DOMAIN),
    ("https://app.example.com:8443", PRODUCT, False, REFUSE_SAME_DOMAIN),  # same host, other port
    # a multi-label suffix: the same domain under co.uk, a different one under it
    ("https://viewer.example.co.uk", "https://app.example.co.uk", False, REFUSE_SAME_DOMAIN),
    ("https://viewer.other.co.uk", "https://app.example.co.uk", False, None),
    ("https://co.uk", "https://app.example.co.uk", False, REFUSE_NO_DOMAIN),
    ("https://viewer", PRODUCT, False, REFUSE_NO_DOMAIN),  # one label: no registrable domain
    # a private suffix of the list is its own boundary (a shared hosting domain)
    ("https://viewer.github.io", "https://app.github.io", False, None),
    ("https://app.github.io", "https://app.github.io", False, REFUSE_SAME_ORIGIN),
    # development: http on localhost and 127.0.0.1 only, an IP address only
    ("http://localhost:5173", "http://localhost:8000", True, None),
    ("http://localhost", "", True, None),
    ("http://127.0.0.1:5173", "http://127.0.0.1:8000", True, None),
    ("http://localhost:8000", "http://localhost:8000", True, REFUSE_SAME_ORIGIN),
    ("http://localhost", PRODUCT, False, REFUSE_SHAPE),
    ("http://127.0.0.1", PRODUCT, False, REFUSE_SHAPE),
    ("http://viewer.example.org", PRODUCT, True, REFUSE_SHAPE),  # http is never a real host
    ("https://203.0.113.5", PRODUCT, False, REFUSE_IP),
    ("https://203.0.113.5", PRODUCT, True, None),
    ("https://localhost", PRODUCT, False, REFUSE_NO_DOMAIN),
    # the shape
    ("https://viewer.example.org/", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org/app", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org?x=1", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org#top", PRODUCT, False, REFUSE_SHAPE),
    ("https://user@viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    ("https://user:pw@viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org:443", PRODUCT, False, REFUSE_SHAPE),  # never the browser's form
    ("https://viewer.example.org:0443", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org:65536", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org:", PRODUCT, False, REFUSE_SHAPE),
    ("https://Viewer.example.org", PRODUCT, False, REFUSE_SHAPE),  # upper case
    ("HTTPS://viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org.", PRODUCT, False, REFUSE_SHAPE),
    ("https://-viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer..example.org", PRODUCT, False, REFUSE_SHAPE),
    ("https://bücher.example", PRODUCT, False, REFUSE_SHAPE),
    ("https://[::1]", PRODUCT, True, REFUSE_SHAPE),
    ("https://1.2.3", PRODUCT, True, REFUSE_SHAPE),  # a browser reads this as an address
    ("https://0x7f.1", PRODUCT, True, REFUSE_SHAPE),
    (" https://viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    ("https://viewer.example.org\n", PRODUCT, False, REFUSE_SHAPE),
    ("ftp://viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    ("viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    ("//viewer.example.org", PRODUCT, False, REFUSE_SHAPE),
    # a shared path-style host (many tenants on one origin): the host and any subdomain
    ("https://storage.googleapis.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://tenant.storage.googleapis.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://raw.githubusercontent.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://tenant.raw.githubusercontent.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://githubusercontent.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://tenant.githubusercontent.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://cdn.jsdelivr.net", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://tenant.cdn.jsdelivr.net", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://unpkg.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://tenant.unpkg.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://cdnjs.cloudflare.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://tenant.cdnjs.cloudflare.com", PRODUCT, False, REFUSE_SHARED_HOST),
    ("https://viewer.example.com", "https://app.other.org", False, None),  # an owner's own host
    ("https://notunpkg.com", PRODUCT, False, None),  # a suffix match is on a label, not a string
    ("https://s3.amazonaws.com", PRODUCT, False, REFUSE_NO_DOMAIN),  # already a public suffix
    ("https://web.app", PRODUCT, False, REFUSE_NO_DOMAIN),
    # fail closed: no web address set means nothing to be different from
    ("https://viewer.example.org", "", False, REFUSE_NO_PRODUCT),
    ("https://viewer.example.org", "", True, None),
    ("https://viewer.example.org", "not an address", False, REFUSE_NO_PRODUCT),
]


@pytest.mark.parametrize(("value", "product", "dev", "expected"), TABLE)
def test_the_origin_table(value: str, product: str, dev: bool, expected: str | None) -> None:
    assert check_viewer_origin(value, product_origin=product, dev=dev) == expected


def test_the_table_has_at_least_twenty_cases_and_every_refusal_is_used() -> None:
    assert len(TABLE) >= 20
    used = {row[3] for row in TABLE}
    assert {
        REFUSE_SHAPE,
        REFUSE_IP,
        REFUSE_NO_PRODUCT,
        REFUSE_SAME_ORIGIN,
        REFUSE_SAME_DOMAIN,
        REFUSE_NO_DOMAIN,
        REFUSE_SHARED_HOST,
    } <= used


def test_every_shared_host_and_a_subdomain_is_refused() -> None:
    for host in SHARED_PATH_HOSTS:
        for value in (f"https://{host}", f"https://a.b.{host}", f"https://{host}:8443"):
            answer = check_viewer_origin(value, product_origin=PRODUCT, dev=False)
            assert answer == REFUSE_SHARED_HOST


def test_a_refusal_is_one_fixed_text_that_never_echoes_the_value() -> None:
    texts = {row[3] for row in TABLE if row[3]}
    assert len(texts) == 7
    for value, _, _, expected in TABLE:
        if expected and value.strip():
            assert value not in expected


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("example.com", "example.com"),
        ("a.b.example.com", "example.com"),
        ("a.b.example.co.uk", "example.co.uk"),
        ("co.uk", None),
        ("com", None),
        ("EXAMPLE.Com", "example.com"),
        ("a.unknownsuffix", "a.unknownsuffix"),  # an unknown suffix: the list's default rule
        ("x.a.unknownsuffix", "a.unknownsuffix"),
        ("unknownsuffix", None),
        ("a.b.ck", "a.b.ck"),  # the wildcard rule *.ck makes b.ck the suffix
        ("b.ck", None),
        ("www.ck", "www.ck"),  # the exception rule !www.ck makes ck the suffix
        ("x.www.ck", "www.ck"),
        ("viewer.github.io", "viewer.github.io"),  # the private section counts
        ("", None),
        ("a..b", None),
    ],
)
def test_registrable_domain(host: str, expected: str | None) -> None:
    assert registrable_domain(host) == expected


def test_the_list_is_read_once() -> None:
    first = o.suffix_rules()
    assert o.suffix_rules() is first
    assert "co.uk" in first.plain and "ck" in first.wildcard and "www.ck" in first.exception


# --- the pinned list --------------------------------------------------------------------------


def test_the_pinned_file_matches_the_hash_and_size_of_its_notice() -> None:
    notice = (VIEWER / "PSL.md").read_text(encoding="utf-8")
    data = DAT.read_bytes()
    assert hashlib.sha256(data).hexdigest() in notice
    assert f"{len(data)} bytes" in notice
    assert "MPL-2.0" in notice and "2025-12-28" in notice and "by a ticket" in notice


def test_the_pinned_file_is_the_unmodified_list() -> None:
    text = DAT.read_text(encoding="utf-8")
    assert text.startswith("// This Source Code Form is subject to the terms of the Mozilla Public")
    assert "// ===BEGIN ICANN DOMAINS===" in text and "// ===END PRIVATE DOMAINS===" in text
    store = Path(
        "/nix/store/7w67asczqr61prk2i4c2yrc4xcwi0vbj-publicsuffix-list-0-unstable-2025-12-28"
        "/share/publicsuffix/public_suffix_list.dat"
    )
    if store.exists():
        assert store.read_bytes() == DAT.read_bytes()


# --- the settings write checks -----------------------------------------------------------------


def test_turning_the_pane_on_while_the_company_has_not_allowed_it_is_refused() -> None:
    allowed = {"viewer.pane.allowed": False}
    with pytest.raises(ValueError, match="has not allowed the viewer pane"):
        checks.check_pane_enabled(True, allowed.__getitem__)
    checks.check_pane_enabled(False, allowed.__getitem__)  # off is always fine
    checks.check_pane_enabled(True, {"viewer.pane.allowed": True}.__getitem__)
    assert checks.WRITE_CHECKS["viewer.pane.enabled"] is checks.check_pane_enabled


def test_the_origin_write_check_is_the_origin_function() -> None:
    read = {"api.public_base_url": PRODUCT}.__getitem__
    checks.check_origin_setting("https://viewer.example.org", read)
    checks.check_origin_setting("", read)
    with pytest.raises(ValueError, match="different domain"):
        checks.check_origin_setting("https://viewer.example.com", read)
    with pytest.raises(ValueError, match="https://host"):
        checks.check_origin_setting("https://viewer.example.org/", read)
    assert checks.WRITE_CHECKS["viewer.origin"] is checks.check_origin_setting


# --- the rows ----------------------------------------------------------------------------------


def test_the_seven_viewer_rows_and_no_other() -> None:
    rows = dict(definitions())
    viewer = {k for k in rows if k.startswith("viewer.")}
    assert viewer == {
        "viewer.origin",
        "viewer.entry_path",
        "viewer.pane.allowed",
        "viewer.pane.enabled",
        "viewer.navigation.enabled",
        # P2-MOD2 S4 (ADR-0033 decision 4): the bytes route's two typed rows
        "viewer.bytes_ttl_seconds",
        "viewer.bytes_max_size",
    }
    assert {k for k in rows if k.startswith("ui.web.")} == {
        "ui.web.viewer_pane",
        "ui.web.viewer_navigation",
    }  # the two personal switches (P2-VP2 S3)
    pane, nav = rows["ui.web.viewer_pane"], rows["ui.web.viewer_navigation"]
    assert (pane.type, pane.default, pane.effect) == ("bool", True, "live")
    assert (nav.type, nav.default, nav.effect) == ("bool", False, "live")
    origin = rows["viewer.origin"]
    assert (origin.type, origin.default, origin.effect, origin.risk) == (
        "string",
        "",
        "restart",
        "dangerous",
    )
    assert "company" in origin.scopes and "project" not in origin.scopes
    path = rows["viewer.entry_path"]
    assert (path.default, path.effect) == ("/", "restart")
    assert (rows["viewer.pane.allowed"].type, rows["viewer.pane.allowed"].default) == (
        "bool",
        False,
    )
    enabled = rows["viewer.pane.enabled"]
    assert (enabled.default, "project" in enabled.scopes, "company" in enabled.scopes) == (
        False,
        True,
        False,
    )
    navigation = rows["viewer.navigation.enabled"]
    assert (navigation.default, "project" in navigation.scopes) == (True, True)


def test_the_entry_path_pattern_takes_a_path_only() -> None:
    pattern = definitions()["viewer.entry_path"].validation
    assert pattern is not None and pattern.pattern is not None
    ok = re.compile(pattern.pattern)
    for good in ("/", "/viewer/", "/app/index.html", "/a-b_c.d~e"):
        assert ok.fullmatch(good), good
    for bad in ("", "viewer", "https://x.example/", "/a?b=1", "/a#b", "/a b", "/a\\b", "/a:b"):
        assert not ok.fullmatch(bad), bad


# --- no viewer library named -------------------------------------------------------------------


def test_no_viewer_library_is_named_in_what_this_piece_adds() -> None:
    web = VIEWER.parents[3] / "tl-web"
    files = [
        *VIEWER.glob("*.py"),
        VIEWER / "PSL.md",
        DAT,
        web / "src" / "tl_web" / "pane.py",
        web / "src" / "tl_web" / "static" / "viewerbridge.js",
        *(web / "tests" / "js").glob("*.mjs"),
    ]
    needles = ("xeo" + "kit", "web" + "-ifc", "web" + "ifc")
    assert len(files) >= 10
    for path in files:
        text = path.read_text(encoding="utf-8").lower()
        assert not [n for n in needles if n in text], path
