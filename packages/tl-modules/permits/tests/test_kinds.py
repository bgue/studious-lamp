"""Permit kinds as package data (P2-SITEFORMS S2): the rules read from the shipped pack, the pin
a permit keeps, and what a project has in force."""

from __future__ import annotations

import pytest
from tl_core.schema_provider import use_provider
from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.kinds import MSG_KIND_UNAVAILABLE, adopted_kinds, kind_rule
from tl_testkit.permits.permit_world import (
    ACME,
    SHIPPED,
    FixedRegistry,
    kinds_provider,
    variant,
)

PACKAGE, VERSION = "co.throughline.permits", "1.0.0"
P123 = "project:P123"

#: What the six kinds demand, written out here (the old ``types.yaml``, with ``isolation`` renamed
#: ``loto``): code -> (gas test, isolation, longest days, precautions as (id, text)).
GOLDEN = {
    "hot_work": (
        True,
        False,
        1,
        [
            ("fire_watch", "Fire watch named"),
            ("extinguisher", "Extinguisher at the work"),
            ("combustibles_cleared", "Combustibles cleared"),
            ("spark_containment", "Spark containment in place"),
        ],
    ),
    "confined_space": (
        True,
        True,
        1,
        [
            ("attendant", "Attendant named"),
            ("rescue_plan", "Rescue plan in place"),
            ("ventilation", "Ventilation running"),
            ("entry_log", "Entry log at the opening"),
        ],
    ),
    "work_at_height": (
        False,
        False,
        7,
        [
            ("fall_protection", "Fall protection in use"),
            ("exclusion_zone", "Exclusion zone below"),
            ("tool_lanyards", "Tool lanyards fitted"),
            ("scaffold_tag", "Scaffold tag checked"),
        ],
    ),
    "excavation": (
        False,
        False,
        7,
        [
            ("services_located", "Underground services located"),
            ("shoring", "Shoring or batter in place"),
            ("barriers", "Barriers around the opening"),
            ("spoil_set_back", "Spoil set back from the edge"),
        ],
    ),
    "loto": (
        False,
        True,
        7,
        [
            ("points_listed", "Isolation points listed"),
            ("locks_tags_applied", "Locks and tags applied"),
            ("zero_energy_proven", "Zero energy proven"),
        ],
    ),
    "general": (False, False, 7, [("jha_attached", "Job hazard assessment attached")]),
}


@pytest.mark.parametrize("code", sorted(GOLDEN))
def test_the_six_shipped_kinds_demand_what_the_old_table_did(code: str) -> None:
    gas, isolation, days, precautions = GOLDEN[code]
    rule = kind_rule(PACKAGE, VERSION, code)
    assert (rule.needs_gas_test, rule.needs_isolation, rule.max_days) == (gas, isolation, days)
    assert [(p.id, p.text) for p in rule.precautions] == precautions
    assert (rule.package, rule.version, rule.code) == (PACKAGE, VERSION, code)
    slug = code.replace("_", "-")
    assert rule.forms == {
        "request": f"ptw-{slug}-request",
        "issue": f"ptw-{slug}-checks",
        "sign_on": "ptw-sign-on",
        "hand_back": "ptw-hand-back",
    }


def test_the_old_isolation_kind_is_now_loto() -> None:
    codes = [k.code for k in adopted_kinds(P123)]
    assert codes == sorted(GOLDEN) and "isolation" not in codes
    assert kind_rule(PACKAGE, VERSION, "loto").label == "Lockout and tagout"


def test_roof_access_is_a_company_kind_with_no_sign_on_or_hand_back() -> None:
    with use_provider(kinds_provider(SHIPPED, ACME)):
        rule = kind_rule("co.acme.permits", "1.1.0", "roof_access")
    assert (rule.needs_gas_test, rule.needs_isolation, rule.max_days) == (False, False, 7)
    assert [p.id for p in rule.precautions] == [
        "edge_protection",
        "anchor_points",
        "roof_load_checked",
    ]
    assert set(rule.forms) == {"request", "issue"}


@pytest.mark.parametrize(
    ("package", "version", "code"),
    [
        ("co.nobody.permits", "1.0.0", "general"),  # a package that is not registered
        (PACKAGE, "9.9.9", "general"),  # a version that is not registered
        (PACKAGE, VERSION, "welding"),  # a code the package does not carry
    ],
)
def test_an_unregistered_package_or_unknown_code_is_one_refusal(
    package: str, version: str, code: str
) -> None:
    with pytest.raises(PermitRuleError) as caught:
        kind_rule(package, version, code)
    assert str(caught.value) == MSG_KIND_UNAVAILABLE


def test_a_process_with_no_registry_has_no_kinds() -> None:
    class Bare:
        def effective(self, scope: str) -> object:
            return object()

    with use_provider(Bare()):  # type: ignore[arg-type]
        assert adopted_kinds(P123) == []
        with pytest.raises(PermitRuleError):
            kind_rule(PACKAGE, VERSION, "general")


def test_a_project_that_pins_another_version_lists_that_versions_kinds() -> None:
    later = variant(
        version="1.1.0", kinds={"hot_work": {"gas_test": "none", "label": "Hot work 2"}}
    )
    provider = kinds_provider()
    provider.attach_registry(FixedRegistry([later], {"project:P200": {PACKAGE: "1.1.0"}}))
    with use_provider(provider):
        pinned = {k.code: k for k in adopted_kinds("project:P200")}
        assert pinned["hot_work"].version == "1.1.0" and not pinned["hot_work"].needs_gas_test
        assert pinned["hot_work"].label == "Hot work 2"
        # another project has no pin: the directory's version is in force, a ledger-only one is not
        other = {k.code: k for k in adopted_kinds(P123)}
        assert other["hot_work"].version == "1.0.0" and other["hot_work"].needs_gas_test
        # the rule a permit pinned to 1.0.0 keeps, whatever a project pins later
        assert kind_rule(PACKAGE, VERSION, "hot_work").needs_gas_test


def test_a_package_kept_out_of_the_directory_is_in_force_only_where_pinned() -> None:
    acme = variant(ACME, version="1.1.0")
    provider = kinds_provider()
    provider.attach_registry(FixedRegistry([acme], {"project:P200": {"co.acme.permits": "1.1.0"}}))
    with use_provider(provider):
        assert "roof_access" in [k.code for k in adopted_kinds("project:P200")]
        assert "roof_access" not in [k.code for k in adopted_kinds(P123)]
