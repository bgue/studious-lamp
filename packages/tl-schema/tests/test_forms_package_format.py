"""The ``forms`` section of a package and its lint rules F001, F003, F004 (P2-SITEFORMS S1)."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError
from tl_schema.lint import lint_documents
from tl_schema.packages import MAX_FORMS, FormDef, PackageDoc
from tl_schema.registry import PackageError, parse_package

PACKAGE = (
    Path(__file__).resolve().parents[3]
    / "schema/fixtures/packages/co.throughline.site-forms@1.0.0.yaml"
)


def _data() -> dict[str, Any]:
    return copy.deepcopy(yaml.safe_load(PACKAGE.read_text(encoding="utf-8")))


def _doc(data: dict[str, Any]) -> PackageDoc:
    return PackageDoc.model_validate(data)


def _errors(data: dict[str, Any]) -> list[tuple[str, str]]:
    return [(i.rule, i.path) for i in lint_documents([_doc(data)]) if i.severity == "error"]


def test_the_fixture_package_loads_and_lints_clean() -> None:
    doc = parse_package(PACKAGE.read_text(encoding="utf-8"), source="fixture")
    assert doc.key() == "co.throughline.site-forms@1.0.0" and doc.kind == "company"
    assert [f.form_code for f in doc.forms] == [
        "pre-use-check",
        "toolbox-talk",
        "job-hazard-assessment",
        "concrete-pour-record",
    ]
    assert all(f.format_version == 3 and f.version == 1 for f in doc.forms)
    assert [i for i in lint_documents([doc]) if i.severity == "error"] == []


def test_a_package_without_forms_is_unchanged() -> None:
    data = _data()
    del data["forms"]
    assert _doc(data).forms == []


def test_f001_a_repeated_code_and_version() -> None:
    data = _data()
    data["forms"].append(copy.deepcopy(data["forms"][0]))
    assert ("F001", "forms.pre-use-check.v1") in _errors(data)


def test_a_new_version_of_a_code_is_not_f001() -> None:
    data = _data()
    again = copy.deepcopy(data["forms"][3])
    again["version"] = 2
    data["forms"].append(again)
    assert not any(rule == "F001" for rule, _ in _errors(data))


def test_f003_two_codes_with_one_numbering_code() -> None:
    data = _data()
    data["forms"][1]["numbering_code"] = "PUC"
    found = _errors(data)
    assert ("F003", "forms.toolbox-talk.v1.numbering_code") in found
    assert not any(rule == "F003" and "pre-use" in path for rule, path in found)


def test_one_code_on_two_versions_of_one_form_is_fine() -> None:
    data = _data()
    again = copy.deepcopy(data["forms"][0])
    again["version"] = 2
    data["forms"].append(again)
    assert not any(rule == "F003" for rule, _ in _errors(data))


@pytest.mark.parametrize("code", ["P", "ABCDE", "ab", "P1", "AB-C"])
def test_f004_a_numbering_code_that_is_not_two_to_four_capitals(code: str) -> None:
    data = _data()
    data["forms"][0]["numbering_code"] = code
    assert ("F004", "forms.pre-use-check.v1.numbering_code") in _errors(data)


def test_a_form_has_no_intake_and_no_other_key() -> None:
    for key in ("intake", "purpose", "accepts_as", "visible"):
        data = _data()
        data["forms"][0][key] = "public"
        with pytest.raises(ValidationError):
            _doc(data)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("format_version", 2),
        ("format_version", 4),
        ("form_code", "Bad Code"),
        ("form_code", "x" * 41),
        ("version", 0),
        ("title", " "),
        ("channels", []),
        ("channels", ["web", "web"]),
        ("channels", ["sms"]),
        ("answer_class", "secret"),
        ("fields", []),
        ("fields", [{"id": "a"}] * 61),
    ],
)
def test_the_shape_of_a_form_is_checked(key: str, value: Any) -> None:
    data = _data()
    data["forms"][0][key] = value
    with pytest.raises(ValidationError):
        _doc(data)


def test_channels_default_to_web() -> None:
    form = FormDef.model_validate({**_data()["forms"][3]})
    assert form.channels == ["web"]
    data = _data()["forms"][3]
    del data["channels"]
    assert FormDef.model_validate(data).channels == ["web"]


def test_at_most_twenty_forms() -> None:
    data = _data()
    one = data["forms"][0]
    data["forms"] = [{**one, "form_code": f"form-{i}"} for i in range(MAX_FORMS)]
    assert len(_doc(data).forms) == MAX_FORMS
    data["forms"].append({**one, "form_code": "one-more"})
    with pytest.raises(ValidationError):
        _doc(data)


def test_only_a_company_package_carries_forms() -> None:
    data = _data()
    data["kind"] = "project"
    data["project"] = "P123"
    with pytest.raises(ValidationError):
        _doc(data)


def test_parse_package_names_a_bad_form(tmp_path: Path) -> None:
    data = _data()
    data["forms"][0]["format_version"] = 2
    with pytest.raises(PackageError):
        parse_package(yaml.safe_dump(data), source="x")
