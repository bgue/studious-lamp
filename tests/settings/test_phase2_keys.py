"""The twelve platform settings of Phase 2 (W0-B1, requisitions): type, default, bounds, lock.

The expectations are written out here from the W0-B1 report, not read back from the file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tl_core.services.errors import InvalidSettingValueError
from tl_core.settings.layers import allows_layer
from tl_core.settings.registry import load_definitions
from tl_core.settings.types import SettingDefinition
from tl_core.settings.values import check_definition, normalise

from tests.pins import pin

PLATFORM = Path(__file__).resolve().parents[2] / "schema" / "settings" / "platform.yaml"

#: key -> (type, default, minimum, maximum, choices, pattern, risk)
PHASE2: dict[str, tuple[str, Any, Any, Any, Any, Any, str]] = {
    "awp.iwp.ready_lead_weeks": ("int", 4, 0, 52, None, None, "normal"),
    "awp.backlog.target_weeks": ("int", 4, 0, 52, None, None, "normal"),
    "awp.iwp.size_hours": ("list", [60, 850], None, None, None, None, "normal"),
    "awp.release.signoff_roles": (
        "list",
        ["superuser"],
        None,
        None,
        ["user", "superuser"],
        None,
        "advanced",
    ),
    "awp.release.allow_unknown_checks": ("bool", False, None, None, None, None, "advanced"),
    # P2-I5 S1: the pattern holds package@version
    "awp.rules_of_credit.set": (
        "string",
        "",
        None,
        None,
        None,
        "^[A-Za-z0-9][A-Za-z0-9._-]{0,63}@[0-9]+\\.[0-9]+\\.[0-9]+$|^$",
        "normal",
    ),
    "awp.constraint.aging_days": ("int", 14, 1, 365, None, None, "normal"),
    "awp.constraint.auto_raise": ("bool", True, None, None, None, None, "normal"),
    "awp.constraint.default_owners": (
        "list",
        [],
        None,
        None,
        None,
        "^user:[A-Za-z0-9._-]{1,64}$",
        "normal",
    ),
    "materials.receipt.mtr_required_categories": (
        "list",
        [],
        None,
        None,
        None,
        "^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$",
        "normal",
    ),
    "scaffold.inspection.interval_days": ("int", 7, 1, 90, None, None, "normal"),
    "requisitions.forecast.weeks": ("int", 8, 1, 52, None, None, "normal"),
}
OLD_KEYS = 17


@pytest.fixture(scope="module")
def definitions() -> dict[str, SettingDefinition]:
    return {d.key: d for d in load_definitions(PLATFORM)}


#: The two keys P2-I5 S1 added and the P2-INSP S1 key: none is old or wave-0.
P2_I5 = {"awp.pack.pdf", "tui.landing", "quality.inspections.required_for_iwp"}
P2_QR = {"api.public_base_url", "qr.codes_per_record_max"}
#: P2-QUAL U4b: what an accept result with an unfit instrument does.
P2_QUAL = {"quality.calibration.block_mode"}
#: The nine keys P2-PTW S1 added (permit to work; the safety lead owns the values).
P2_PTW = {
    "permits.shift_hours",
    "permits.shift_start",
    "permits.gas_test.valid_minutes",
    "permits.required_for_iwp",
    "permits.gas.o2_min_pct",
    "permits.gas.o2_max_pct",
    "permits.gas.lel_max_pct",
    "permits.gas.h2s_max_ppm",
    "permits.gas.co_max_ppm",
}


#: The seven keys P2-FORMS S2 added (forms and public intake).
P2_FORMS = {
    "forms.draft_saves_max",
    "forms.intake.enabled",
    "forms.intake.rate_per_address_per_hour",
    "forms.intake.rate_per_code_per_hour",
    "forms.intake.pending_per_code_max",
    "forms.intake.retention_days",
    "forms.intake.code_max_days",
}


#: P2-UX1 U1b: where the names of people come from.
P2_UX1 = {"ui.people_source"}
#: P2-VP2 S6: the upload bounds and the late-accept window with a photo; S2: the viewer pane;
#: S3: the two personal switches.
P2_VP2 = {
    "web.upload.rate_per_10min",
    "web.upload.held_max_count",
    "web.upload.held_max_bytes",
    "forms.late_accept_hours_with_photo",
    "viewer.origin",
    "viewer.entry_path",
    "viewer.pane.allowed",
    "viewer.pane.enabled",
    "viewer.navigation.enabled",
    "ui.web.viewer_pane",  # S3: the two personal switches
    "ui.web.viewer_navigation",
}
#: P2-SCH2 S1: the words a certifier may pick.
P2_SCH2 = {"schedule.certification_kinds"}
#: P2-MOD2 S4: the lifetime and the size bound of the signed address of a stored model's bytes.
P2_MOD2 = {"viewer.bytes_ttl_seconds", "viewer.bytes_max_size"}

#: P2-SITEFORMS S7: the fill by message (switch, form limits, idle wait, review length).
P2_SITEFORMS = {
    "forms.message.enabled",
    "forms.message.max_fields",
    "forms.message.max_text_fields",
    "forms.message.idle_minutes",
    "forms.message.review_segments",
    "project.time_zone",  # S12: the site's zone
}

#: P2-FIELD S2a: the channel module (proof, notices, relay, spend and volume caps, retention).
P2_FIELD = {
    "channel.binding_idle_days",
    "channel.countries",
    "channel.inbound_dedupe_hours",
    "channel.kill_switch",
    "channel.notices.per_person_per_day",
    "channel.notices.record_window_minutes",
    "channel.notices.safety_per_person_per_day",
    "channel.proof.code_digits",
    "channel.proof.max_attempts",
    "channel.proof.sends_per_hour",
    "channel.proof.ttl_minutes",
    "channel.quiet_hours",
    "channel.rebind_cooloff_hours",
    "channel.relay.enabled",
    "channel.relay.max_segments",
    "channel.reply_max_hours",
    "channel.retention_days",
    "channel.spend.alert_percent",
    "channel.spend.monthly_cap_usd",
    "channel.spend.price_per_unit",
    "channel.volume.monthly_cap_units",
}


def test_the_platform_file_defines_the_keys_of_every_phase_2_increment_up_to_p2_field(
    definitions: dict[str, SettingDefinition],
) -> None:
    assert len(PHASE2) == 12
    # telemetry.retention_days is the P2-INS S2 key: neither old nor wave-0.
    # idempotency.retention_days is the P2-X1 S1 key: neither old nor wave-0.
    # ai.agents.max_pending_per_project is the P2-X2 S2 key: neither old nor wave-0 (the +3).
    assert len(definitions) == pin("settings_keys")
    assert pin("settings_keys") == OLD_KEYS + len(PHASE2) + 3 + len(P2_I5) + len(P2_QR) + len(
        P2_PTW
    ) + len(P2_FORMS) + len(P2_UX1) + len(P2_VP2) + len(P2_SCH2) + len(P2_MOD2) + len(
        P2_FIELD
    ) + len(P2_SITEFORMS) + len(P2_QUAL)
    assert P2_QUAL <= set(definitions)
    assert set(PHASE2) <= set(definitions) and P2_I5 <= set(definitions)
    assert P2_QR <= set(definitions) and P2_PTW <= set(definitions)
    assert P2_FORMS <= set(definitions) and P2_UX1 <= set(definitions)
    assert P2_VP2 <= set(definitions) and P2_SCH2 <= set(definitions)
    assert P2_MOD2 <= set(definitions) and P2_FIELD <= set(definitions)
    assert P2_SITEFORMS <= set(definitions)
    assert len(set(definitions) - set(PHASE2)) == (
        OLD_KEYS
        + 3
        + len(P2_I5)
        + len(P2_QR)
        + len(P2_PTW)
        + len(P2_FORMS)
        + len(P2_UX1)
        + len(P2_VP2)
        + len(P2_SCH2)
        + len(P2_MOD2)
        + len(P2_FIELD)
        + len(P2_SITEFORMS)
        + len(P2_QUAL)
    )


def test_the_p2_i5_keys_have_their_defaults_scopes_and_choices(
    definitions: dict[str, SettingDefinition],
) -> None:
    pack = definitions["awp.pack.pdf"]
    assert (pack.type, pack.default) == ("bool", False)
    assert set(pack.scopes) == {"platform", "company", "project"}
    landing = definitions["tui.landing"]
    assert (landing.type, landing.default) == ("enum", "default")
    assert set(landing.scopes) == {"platform", "user"}
    assert landing.validation is not None and landing.validation.choices == ["default", "iwp_mine"]
    assert normalise(landing, "iwp_mine") == "iwp_mine"
    with pytest.raises(InvalidSettingValueError, match="not one of"):
        normalise(landing, "x")


@pytest.mark.parametrize("key", sorted(PHASE2))
def test_each_key_has_its_type_default_bounds_and_risk(
    definitions: dict[str, SettingDefinition], key: str
) -> None:
    kind, default, minimum, maximum, choices, pattern, risk = PHASE2[key]
    found = definitions[key]
    assert found.type == kind
    assert found.default == default
    assert found.risk == risk
    validation = found.validation
    assert (validation.minimum if validation else None) == minimum
    assert (validation.maximum if validation else None) == maximum
    assert (validation.choices if validation else None) == choices
    assert (validation.pattern if validation else None) == pattern


@pytest.mark.parametrize("key", sorted(PHASE2))
def test_each_key_is_set_at_every_scope_lockable_and_live(
    definitions: dict[str, SettingDefinition], key: str
) -> None:
    found = definitions[key]
    assert found.scopes == ["platform", "company", "project"]
    assert found.lockable is True
    assert found.effect == "live"
    assert found.sensitivity == "normal"
    assert found.since == "0.1.0"
    assert found.owner == "platform"
    assert found.description.strip() and found.docs and found.docs.strip()


@pytest.mark.parametrize("key", sorted(PHASE2))
def test_each_definition_is_coherent_and_its_default_is_a_valid_value(
    definitions: dict[str, SettingDefinition], key: str
) -> None:
    found = definitions[key]
    check_definition(found)
    assert normalise(found, found.default) == found.default


@pytest.mark.parametrize(
    ("key", "low", "high"),
    [
        ("awp.iwp.ready_lead_weeks", 0, 52),
        ("awp.backlog.target_weeks", 0, 52),
        ("awp.constraint.aging_days", 1, 365),
        ("scaffold.inspection.interval_days", 1, 90),
    ],
)
def test_an_integer_bound_accepts_the_edges_and_refuses_one_past_them(
    definitions: dict[str, SettingDefinition], key: str, low: int, high: int
) -> None:
    found = definitions[key]
    assert normalise(found, low) == low and normalise(found, high) == high
    with pytest.raises(InvalidSettingValueError, match="below the minimum"):
        normalise(found, low - 1)
    with pytest.raises(InvalidSettingValueError, match="above the maximum"):
        normalise(found, high + 1)


@pytest.mark.parametrize(
    "key", [k for k, v in PHASE2.items() if v[0] == "int"] + ["awp.constraint.auto_raise"]
)
def test_a_wrong_type_is_refused(definitions: dict[str, SettingDefinition], key: str) -> None:
    found = definitions[key]
    for wrong in ("4", 4.5, None, [1], True if found.type == "int" else 1):
        with pytest.raises(InvalidSettingValueError, match="takes a"):
            normalise(found, wrong)


def test_the_size_hours_pair_is_a_list_of_numbers_without_a_range_check(
    definitions: dict[str, SettingDefinition],
) -> None:
    found = definitions["awp.iwp.size_hours"]
    assert normalise(found, [10, 20]) == [10, 20]
    assert normalise(found, [100, 50]) == [100, 50]  # the module checks low < high
    with pytest.raises(InvalidSettingValueError):
        normalise(found, "60,850")
    with pytest.raises(InvalidSettingValueError):
        normalise(found, [{"low": 1}])


def test_signoff_roles_are_limited_to_the_choices(
    definitions: dict[str, SettingDefinition],
) -> None:
    found = definitions["awp.release.signoff_roles"]
    assert normalise(found, ["user", "superuser"]) == ["user", "superuser"]
    assert normalise(found, []) == []
    with pytest.raises(InvalidSettingValueError, match="not one of"):
        normalise(found, ["viewer"])
    with pytest.raises(InvalidSettingValueError, match="not one of"):
        normalise(found, ["superuser", "admin"])


@pytest.mark.parametrize(
    ("value", "good"),
    [
        ("", True),
        ("co.acme.awp@1.1.0", True),
        ("a" * 64 + "@10.20.30", True),
        ("a" * 65 + "@1.0.0", False),
        ("COAA 2024", False),
        ("co acme", False),
        ("co.acme.awp", False),
        ("co.acme.awp@1.1", False),
        ("-dash@1.0.0", False),
        ("semi;colon@1.0.0", False),
    ],
)
def test_the_rules_of_credit_edition_is_empty_or_package_at_version(
    definitions: dict[str, SettingDefinition], value: str, good: bool
) -> None:
    found = definitions["awp.rules_of_credit.set"]
    if good:
        assert normalise(found, value) == value
    else:
        with pytest.raises(InvalidSettingValueError, match="pattern"):
            normalise(found, value)


@pytest.mark.parametrize(
    ("key", "good", "bad"),
    [
        (
            "awp.constraint.default_owners",
            ["user:alice", "user:a.b-c_1"],
            ["alice", "agent:x", "user:"],
        ),
        (
            "materials.receipt.mtr_required_categories",
            ["PIPE", "a.b-c_1"],
            ["", "-x", "a b", "x" * 65],
        ),
    ],
)
def test_list_items_follow_the_item_pattern(
    definitions: dict[str, SettingDefinition], key: str, good: list[str], bad: list[str]
) -> None:
    found = definitions[key]
    assert normalise(found, good) == good
    assert normalise(found, []) == []
    for item in bad:
        with pytest.raises(InvalidSettingValueError, match="pattern"):
            normalise(found, [good[0], item])


def test_the_two_risky_keys_are_the_only_advanced_ones_among_the_new_twelve(
    definitions: dict[str, SettingDefinition],
) -> None:
    assert {k for k in PHASE2 if definitions[k].risk == "advanced"} == {
        "awp.release.signoff_roles",
        "awp.release.allow_unknown_checks",
    }


def test_p2_qr_keys_have_their_defaults_scopes_and_bounds(
    definitions: dict[str, SettingDefinition],
) -> None:
    base = definitions["api.public_base_url"]
    assert (base.type, base.default, base.lockable, list(base.scopes)) == (
        "string",
        "",
        False,
        ["platform"],
    )
    cap = definitions["qr.codes_per_record_max"]
    assert (cap.type, cap.default, cap.lockable) == ("int", 20, True)
    assert list(cap.scopes) == ["platform", "company", "project"]
    assert cap.validation is not None
    assert (cap.validation.minimum, cap.validation.maximum) == (1, 100)


@pytest.mark.parametrize(
    "value",
    ["", "https://tl.example.com", "https://tl.example.com:8443", "http://localhost:8000"]
    + ["http://127.0.0.1", "http://localhost"],
)
def test_public_base_url_accepts(definitions: dict[str, SettingDefinition], value: str) -> None:
    assert normalise(definitions["api.public_base_url"], value) == value


@pytest.mark.parametrize(
    "value",
    [
        "http://tl.example.com",
        "https://tl.example.com/",
        "https://tl.example.com/path",
        "https://tl.example.com?x=1",
        "https://user@tl.example.com",
        "http://localhost/",
        "ftp://tl.example.com",
    ],
)
def test_public_base_url_refuses(definitions: dict[str, SettingDefinition], value: str) -> None:
    with pytest.raises(InvalidSettingValueError):
        normalise(definitions["api.public_base_url"], value)


def test_p2_forms_keys_have_their_defaults_scopes_and_bounds(
    definitions: dict[str, SettingDefinition],
) -> None:
    expected = {
        "forms.draft_saves_max": (50, ["platform", "company"], True, 1, 500),
        "forms.intake.enabled": (False, ["platform"], False, None, None),
        "forms.intake.rate_per_address_per_hour": (20, ["platform"], False, 1, 1000),
        "forms.intake.rate_per_code_per_hour": (60, ["platform"], False, 1, 10000),
        "forms.intake.pending_per_code_max": (200, ["platform", "company"], True, 1, 5000),
        "forms.intake.retention_days": (30, ["platform", "company"], True, 1, 90),
        "forms.intake.code_max_days": (90, ["platform", "company"], True, 1, 365),
    }
    assert set(expected) == P2_FORMS
    for key, (default, scopes, lockable, low, high) in expected.items():
        d = definitions[key]
        assert (d.default, list(d.scopes), d.lockable) == (default, scopes, lockable), key
        if low is None:
            assert d.type == "bool" and d.validation is None, key
        else:
            assert d.validation is not None, key
            assert (d.validation.minimum, d.validation.maximum) == (low, high), key


def test_the_p2_mod2_keys_are_company_integers_with_their_bounds_and_are_live(
    definitions: dict[str, SettingDefinition],
) -> None:
    ttl = definitions["viewer.bytes_ttl_seconds"]
    size = definitions["viewer.bytes_max_size"]
    assert (ttl.type, ttl.default, ttl.effect) == ("int", 300, "live")
    assert ttl.validation is not None and (ttl.validation.minimum, ttl.validation.maximum) == (
        60,
        900,
    )
    assert (size.type, size.default, size.effect) == ("int", 2 * 1024**3, "live")
    assert size.validation is not None
    assert (size.validation.minimum, size.validation.maximum) == (1, 8 * 1024**3)
    for definition in (ttl, size):
        assert set(definition.scopes) == {"platform", "company"}  # company scope, as viewer.origin
        assert not definition.lockable and definition.sensitivity == "normal"
        # only the company layer takes a value, and a platform admin alone writes it (D5)
        assert allows_layer(definition, "company")
        assert not allows_layer(definition, "project") and not allows_layer(definition, "user")
    with pytest.raises(InvalidSettingValueError):
        normalise(ttl, 59)
    with pytest.raises(InvalidSettingValueError):
        normalise(ttl, 901)
    with pytest.raises(InvalidSettingValueError):
        normalise(size, 0)
    assert normalise(ttl, 60) == 60 and normalise(size, 8 * 1024**3) == 8 * 1024**3
