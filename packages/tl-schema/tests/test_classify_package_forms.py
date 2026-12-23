"""A pack release that changes a form is not auto-adopted (P2-SITEFORMS-S15):
``classify_packages`` compares ``forms`` entry by entry. ``version`` and ``title`` are free (every
republished form carries a higher version); every other field binds, whether a kind names the form
or not."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_schema.classify import ClassificationReport, classify_packages
from tl_schema.packages import FormDef, PackageDoc

PACK = (
    Path(__file__).resolve().parents[3]
    / "schema"
    / "fixtures"
    / "packages"
    / "co.throughline.permits@1.0.0.yaml"
)
CHECKS = "ptw-hot-work-checks"

Mutate = Callable[[list[dict[str, Any]]], None]
Found = list[tuple[str, str, str]]


def _unchanged(forms: list[dict[str, Any]]) -> None:
    pass


def _classify(mutate: Mutate = _unchanged, *, both: Mutate = _unchanged) -> ClassificationReport:
    """The shipped pack against its next release: every form at version 2, then ``mutate``.
    ``both`` changes the pack before the two are told apart."""
    old = yaml.safe_load(PACK.read_text(encoding="utf-8"))
    both(old["forms"])
    new = copy.deepcopy(old)
    new["version"] = "2.0.0"
    for form in new["forms"]:
        form["version"] = 2
    mutate(new["forms"])
    return classify_packages(PackageDoc.model_validate(old), PackageDoc.model_validate(new))


def _form(forms: list[dict[str, Any]], code: str) -> dict[str, Any]:
    return next(f for f in forms if f["form_code"] == code)


def _beyond_versions(report: ClassificationReport) -> Found:
    return [(c.path, c.code, c.cls) for c in report.changes if c.code != "form_version_changed"]


def test_a_release_that_only_moves_the_versions_is_adoptable() -> None:
    report = _classify()
    assert len(report.changes) == 14
    assert {(c.code, c.cls) for c in report.changes} == {("form_version_changed", "additive")}
    assert report.auto_adoptable


def _drop_first(forms: list[dict[str, Any]]) -> None:
    del _form(forms, CHECKS)["fields"][0]


def _reword_first(forms: list[dict[str, Any]]) -> None:
    _form(forms, CHECKS)["fields"][0]["text"] = "Somebody is watching"


def _add_question(forms: list[dict[str, Any]]) -> None:
    fields = _form(forms, CHECKS)["fields"]
    fields.append({**fields[0], "id": "one_more"})


@pytest.mark.parametrize("mutate", [_drop_first, _reword_first, _add_question])
def test_a_changed_question_is_constraining(mutate: Mutate) -> None:
    report = _classify(mutate)
    assert _beyond_versions(report) == [(f"forms.{CHECKS}", "form_fields_changed", "constraining")]
    assert not report.auto_adoptable


def test_the_order_of_the_questions_means_nothing() -> None:
    report = _classify(lambda forms: _form(forms, CHECKS)["fields"].reverse())
    assert _beyond_versions(report) == []
    assert report.auto_adoptable


def test_a_form_shared_by_every_kind_changes_once() -> None:
    def second(forms: list[dict[str, Any]]) -> None:  # the shipped form holds one question
        fields = _form(forms, "ptw-sign-on")["fields"]
        fields.append({**fields[0], "id": "one_more"})

    report = _classify(lambda forms: _form(forms, "ptw-sign-on")["fields"].pop(), both=second)
    assert _beyond_versions(report) == [
        ("forms.ptw-sign-on", "form_fields_changed", "constraining")
    ]


def test_an_added_form_is_additive() -> None:
    def add(forms: list[dict[str, Any]]) -> None:
        forms.append({**_form(forms, CHECKS), "form_code": "ptw-roof-checks"})

    report = _classify(add)
    assert _beyond_versions(report) == [("forms.ptw-roof-checks", "form_added", "additive")]
    assert report.auto_adoptable


def test_a_removed_form_is_a_deprecation_and_not_auto_adoptable() -> None:
    report = _classify(lambda forms: forms.remove(_form(forms, CHECKS)))
    assert _beyond_versions(report) == [(f"forms.{CHECKS}", "form_removed", "deprecation")]
    assert not report.auto_adoptable


@pytest.mark.parametrize(
    ("code", "field", "value"),
    [
        ("ptw-hot-work-request", "channels", ["web"]),
        ("ptw-general-request", "channels", ["web", "message"]),
        (CHECKS, "answer_class", "restricted"),
        (CHECKS, "numbering_code", "HW"),
        (CHECKS, "bound_record_type", "awp.IWP"),
    ],
)
def test_a_changed_setting_is_constraining(code: str, field: str, value: object) -> None:
    report = _classify(lambda forms: _form(forms, code).update({field: value}))
    assert _beyond_versions(report) == [(f"forms.{code}", f"form_{field}_changed", "constraining")]
    assert not report.auto_adoptable


def test_a_new_title_is_free() -> None:
    report = _classify(lambda forms: _form(forms, CHECKS).update(title="Before the flame"))
    assert _beyond_versions(report) == [(f"forms.{CHECKS}", "form_title_changed", "additive")]
    assert report.auto_adoptable


def test_every_field_of_a_form_is_covered_above() -> None:
    """A field added to ``FormDef`` is binding until listed free: add its row here."""
    compared = {
        "version",
        "title",
        "format_version",  # one allowed value today, so it has no row
        "fields",
        "numbering_code",
        "channels",
        "answer_class",
        "bound_record_type",
    }
    assert set(FormDef.model_fields) == compared | {"form_code"}  # the key of an entry
