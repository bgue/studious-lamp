"""A changed permit kind is not auto-adopted (P2-SITEFORMS-S13): ``classify_packages`` compares
``permits.kinds`` entry by entry. Every field but the label binds what a permit of the kind must
have, loosening included."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_schema.classify import ClassificationReport, classify_packages
from tl_schema.packages import PackageDoc, PermitKindDef

PACK = (
    Path(__file__).resolve().parents[3]
    / "schema"
    / "fixtures"
    / "packages"
    / "co.throughline.permits@1.0.0.yaml"
)

Mutate = Callable[[list[dict[str, Any]]], None]


def _classify(mutate: Mutate) -> ClassificationReport:
    old = yaml.safe_load(PACK.read_text(encoding="utf-8"))
    new = copy.deepcopy(old)
    new["version"] = "2.0.0"
    mutate(new["permits.kinds"])
    return classify_packages(PackageDoc.model_validate(old), PackageDoc.model_validate(new))


def _kind(kinds: list[dict[str, Any]], code: str) -> dict[str, Any]:
    return next(k for k in kinds if k["code"] == code)


def _found(report: ClassificationReport) -> list[tuple[str, str, str]]:
    return [(c.path, c.code, c.cls) for c in report.changes]


def test_an_unchanged_pack_has_no_change() -> None:
    report = _classify(lambda kinds: None)
    assert report.changes == () and report.auto_adoptable


def test_the_order_of_the_kinds_means_nothing() -> None:
    assert _classify(lambda kinds: kinds.reverse()).changes == ()


def test_a_new_kind_is_additive() -> None:
    def add(kinds: list[dict[str, Any]]) -> None:
        kinds.append({**_kind(kinds, "general"), "code": "roof_access"})

    report = _classify(add)
    assert _found(report) == [("permits.kinds.roof_access", "permit_kind_added", "additive")]
    assert report.auto_adoptable


def test_a_removed_kind_is_a_deprecation_and_not_auto_adoptable() -> None:
    report = _classify(lambda kinds: kinds.remove(_kind(kinds, "loto")))
    assert _found(report) == [("permits.kinds.loto", "permit_kind_removed", "deprecation")]
    assert not report.auto_adoptable


def test_a_new_label_is_free() -> None:
    report = _classify(lambda kinds: _kind(kinds, "general").update(label="Any other work"))
    assert _found(report) == [("permits.kinds.general", "permit_kind_label_changed", "additive")]
    assert report.auto_adoptable


@pytest.mark.parametrize(
    ("code", "field", "value"),
    [
        ("general", "gas_test", "before_issue"),
        ("hot_work", "gas_test", "none"),  # loosening binds too
        ("general", "isolation", "verified_before_issue"),
        ("loto", "isolation", "none"),
        ("general", "validity", "shift"),
        ("hot_work", "validity", "days:7"),
    ],
)
def test_a_changed_flag_is_constraining(code: str, field: str, value: str) -> None:
    report = _classify(lambda kinds: _kind(kinds, code).update({field: value}))
    assert _found(report) == [
        (f"permits.kinds.{code}", f"permit_kind_{field}_changed", "constraining")
    ]
    assert not report.auto_adoptable


@pytest.mark.parametrize("stage", ["request", "issue", "sign_on", "hand_back"])
def test_a_changed_stage_form_is_constraining(stage: str) -> None:
    def change(kinds: list[dict[str, Any]]) -> None:
        _kind(kinds, "general")["forms"][stage] = "ptw-loto-checks"

    report = _classify(change)
    assert _found(report) == [
        ("permits.kinds.general", "permit_kind_forms_changed", "constraining")
    ]
    assert not report.auto_adoptable


def test_every_field_of_a_kind_is_covered_above() -> None:
    """A field added to ``PermitKindDef`` is binding until listed free: add its row here."""
    assert set(PermitKindDef.model_fields) == {
        "code",
        "label",
        "gas_test",
        "isolation",
        "validity",
        "forms",
    }
