"""The ratchet of append validation (P2-TOOLS-PV1): known violations, and nothing outside them.

The root ``conftest.py`` fails a session that collected a violation not in ``payload_known.toml``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from tl_adapters import _payload_check as pc

pytest_plugins = ["pytester"]

KNOWN_FILE = Path(__file__).with_name("payload_known.toml")


def test_a_violation_outside_the_list_is_found() -> None:
    known = {("A.B", "k", "required")}
    seen = [("A.B", "k", "required"), ("A.B", "k", "type"), ("A.C", "k", "required")]
    assert pc.unlisted(seen, known) == [("A.B", "k", "type"), ("A.C", "k", "required")]


def test_every_listed_violation_has_a_reason_and_appears_once() -> None:
    entries = pc.known_entries(KNOWN_FILE)
    triples = [(e["event"], e["key"], e["reason"]) for e in entries]
    assert len(triples) == len(set(triples))
    assert all(e["why"].strip() for e in entries)
    assert pc.load_known(KNOWN_FILE) == set(triples)


def test_a_listed_event_with_a_key_is_still_in_the_catalog() -> None:
    catalog = {event for event, _version in pc.payload_classes()}
    for event, _key, reason in pc.load_known(KNOWN_FILE):
        assert (event in catalog) == (reason != pc.NO_CLASS), event


SESSION = """
import pytest
from tl_adapters import _payload_check as pc

class Event:
    schema_version, payload = 1, {}
    def __init__(self, name):
        self.event_type = name

@pytest.mark.parametrize("name", ["Listed.Event", "New.Event"])
def test_appends(name):
    pc.validate_events([Event(name)])
"""
LISTED = '[[known]]\nevent = "Listed.Event"\nkey = "-"\nreason = "no payload class"\nwhy = "x"\n'


def _session(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, listed: str | None
) -> None:
    """A test session under the root ``conftest.py``, with its own known list (or none)."""
    root = Path(__file__).resolve().parents[2]
    monkeypatch.setenv("TL_PAYLOAD_VALIDATION", "collect")
    pytester.makeconftest((root / "conftest.py").read_text(encoding="utf-8"))
    if listed is not None:
        place = pytester.mkdir("tests").joinpath("tools")
        place.mkdir()
        place.joinpath("payload_known.toml").write_text(listed, encoding="utf-8")


@pytest.mark.parametrize("workers", [(), ("-n", "2")])
def test_the_session_fails_on_an_unlisted_violation(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, workers: tuple[str, ...]
) -> None:
    _session(pytester, monkeypatch, LISTED)
    pytester.makepyfile(SESSION)
    result = pytester.runpytest_subprocess(*workers)
    result.assert_outcomes(passed=2)  # no test failed: the session does
    assert result.ret == 1
    result.stdout.fnmatch_lines(["FAILED payload ratchet: New.Event - no payload class"])
    assert "Listed.Event -" not in result.stdout.str()


def test_a_missing_list_knows_no_violation(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    _session(pytester, monkeypatch, None)
    pytester.makepyfile(SESSION)
    result = pytester.runpytest_subprocess()
    assert result.ret == 1
    result.stdout.fnmatch_lines(["FAILED payload ratchet: Listed.Event - no payload class"])


def test_a_session_with_a_failed_test_still_names_the_violation(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    _session(pytester, monkeypatch, LISTED)
    pytester.makepyfile(SESSION + "\ndef test_fails():\n    assert False\n")
    result = pytester.runpytest_subprocess()
    result.assert_outcomes(passed=2, failed=1)
    assert result.ret == 1
    result.stdout.fnmatch_lines(["FAILED payload ratchet: New.Event - no payload class"])
