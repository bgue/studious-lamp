"""The word, the command row, the exclusion and the event of the sign-on (P2-SITEFORMS S3, G2b)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import yaml
from tl_core.auth.access_words import load_access_words
from tl_mod_permits.module import COMMANDS, PROPOSABLE, spec
from tl_mod_permits.names import PERMIT_SIGNED_ON, SIGNON, WORDS

ROOT = Path(__file__).resolve().parents[4]
EXCLUSIONS = ROOT / "tests" / "tools" / "proposable_exclusions.toml"
EVENTS = ROOT / "schema" / "modules" / "permits" / "events.yaml"


def test_the_word_is_a_user_word_in_the_table_and_in_the_module() -> None:
    assert SIGNON == "permits.signon" and SIGNON in WORDS
    assert load_access_words().get(SIGNON) == "user"


def test_the_command_row_is_reserved_and_never_proposed() -> None:
    row = next(c for c in COMMANDS if c.model.__name__ == "SignOnPermit")
    assert row.access == SIGNON and row.meta == {"delegation": "excluded:reserved"}
    assert dict(spec().command_words)["SignOnPermit"] == SIGNON
    assert "SignOnPermit" not in {p.model.__name__ for p in PROPOSABLE}
    listed = tomllib.loads(EXCLUSIONS.read_text(encoding="utf-8"))["commands"]
    assert listed["SignOnPermit"] == "a person signs on in person"


def test_the_event_names_the_person_the_shift_and_a_valid_time_slot() -> None:
    body = yaml.safe_load(EVENTS.read_text(encoding="utf-8"))["classes"]["PermitSignedOnPayload"]
    attrs = body["attributes"]
    assert body["annotations"]["tl:event_type"] == PERMIT_SIGNED_ON == "Permit.SignedOn"
    assert {"record_id", "person", "shift", "form_pin", "answers", "at", "feed_policy"} <= set(
        attrs
    )
    assert attrs["at"]["annotations"]["tl:valid_time"] == "at"
    assert attrs["feed_policy"]["equals_string"] == "none"
    assert attrs["answers"]["annotations"]["tl:webhook"] == "omit"  # an answer is never webhooked
