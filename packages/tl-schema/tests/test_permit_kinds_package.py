"""The ``permits.kinds`` section of a package (P2-SITEFORMS S2, ADR-0081): shape, caps, lint K001
to K003. The field rules of the stage forms (K004 to K006) need ``tl_core`` and are tested in
``tl_mod_schemareg``."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_schema.lint import lint_documents
from tl_schema.packages import MAX_PERMIT_KINDS, PackageDoc
from tl_schema.registry import PackageError, parse_package

PACKS = Path(__file__).resolve().parents[3] / "schema" / "fixtures" / "packages"
SHIPPED = PACKS / "co.throughline.permits@1.0.0.yaml"
ACME = PACKS / "co.acme.permits@1.1.0.yaml"


def body(path: Path = SHIPPED) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


class _Plain(yaml.SafeDumper):
    """A dumper that never writes an anchor (a package may not hold one)."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def parse(data: dict[str, Any]) -> PackageDoc:
    return parse_package(yaml.dump(data, Dumper=_Plain, sort_keys=False), source="t")


def errors(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [
        (i.rule, i.path, i.message) for i in lint_documents([parse(data)]) if i.severity == "error"
    ]


def kind(data: dict[str, Any], code: str) -> dict[str, Any]:
    return next(k for k in data["permits.kinds"] if k["code"] == code)


@pytest.mark.parametrize("path", [SHIPPED, ACME])
def test_the_shipped_packs_parse_and_lint_clean(path: Path) -> None:
    doc = parse_package(path.read_text(encoding="utf-8"), source=path.name)
    assert doc.kind == "company" and doc.permit_kinds
    assert lint_documents([doc]) == []


def test_the_shipped_pack_carries_six_kinds_and_fourteen_forms() -> None:
    doc = parse_package(SHIPPED.read_text(encoding="utf-8"), source="shipped")
    assert [k.code for k in doc.permit_kinds] == [
        "hot_work",
        "confined_space",
        "work_at_height",
        "excavation",
        "loto",
        "general",
    ]
    assert len(doc.forms) == 14


def test_the_key_is_the_flat_alias_permits_dot_kinds() -> None:
    """D1: ``permits.kinds`` is a pydantic alias with a dot, read as one flat key. The field name
    and a nested ``permits: {kinds: ...}`` are not spellings of it."""
    data = body(ACME)
    assert parse(data).permit_kinds[0].code == "roof_access"
    renamed = {k if k != "permits.kinds" else "permit_kinds": v for k, v in data.items()}
    with pytest.raises(PackageError):
        parse(renamed)
    nested = {k: v for k, v in data.items() if k != "permits.kinds"}
    nested["permits"] = {"kinds": data["permits.kinds"]}
    with pytest.raises(PackageError):
        parse(nested)


def test_a_repeated_code_is_k001() -> None:
    data = body(ACME)
    data["permits.kinds"].append(dict(data["permits.kinds"][0]))
    assert [(r, p) for r, p, _ in errors(data)] == [("K001", "permits.kinds.roof_access")]


@pytest.mark.parametrize(
    ("flag", "value", "text"),
    [
        ("gas_test", "sometimes", "permit kind roof_access: gas_test 'sometimes' is not one of"),
        ("isolation", "locked", "permit kind roof_access: isolation 'locked' is not one of"),
        ("validity", "days:8", "permit kind roof_access: validity 'days:8' is not one of"),
        ("validity", "days:1", "permit kind roof_access: validity 'days:1' is not one of"),
        ("validity", "week", "permit kind roof_access: validity 'week' is not one of"),
    ],
)
def test_an_unknown_flag_is_k002_naming_the_kind_and_the_flag(
    flag: str, value: str, text: str
) -> None:
    data = body(ACME)
    kind(data, "roof_access")[flag] = value
    found = errors(data)
    assert [(r, p) for r, p, _ in found] == [("K002", f"permits.kinds.roof_access.{flag}")]
    assert found[0][2].startswith(text)


@pytest.mark.parametrize("value", ["shift", "days:2", "days:5", "days:7"])
def test_the_validity_values_of_the_list_are_clean(value: str) -> None:
    data = body(ACME)
    kind(data, "roof_access")["validity"] = value
    assert errors(data) == []


@pytest.mark.parametrize("stage", ["request", "issue"])
def test_a_stage_form_that_is_not_in_the_package_is_k003(stage: str) -> None:
    data = body(ACME)
    kind(data, "roof_access")["forms"][stage] = "ptw-elsewhere"
    found = errors(data)
    assert [(r, p) for r, p, _ in found] == [("K003", f"permits.kinds.roof_access.forms.{stage}")]
    assert "ptw-elsewhere" in found[0][2] and "roof_access" in found[0][2]


def test_an_optional_stage_form_that_is_named_must_exist_too() -> None:
    data = body(ACME)
    kind(data, "roof_access")["forms"]["sign_on"] = "ptw-sign-on"
    assert [r for r, _, _ in errors(data)] == ["K003"]
    data = body(SHIPPED)
    assert errors(data) == []


def test_twenty_one_kinds_are_refused() -> None:
    data = body(ACME)
    first = data["permits.kinds"][0]
    data["permits.kinds"] = [
        {**first, "code": f"kind_{n:02d}"} for n in range(MAX_PERMIT_KINDS + 1)
    ]
    with pytest.raises(PackageError, match="permits.kinds"):
        parse(data)
    data["permits.kinds"] = data["permits.kinds"][:MAX_PERMIT_KINDS]
    assert len(parse(data).permit_kinds) == MAX_PERMIT_KINDS


@pytest.mark.parametrize("package_kind", ["extension", "project"])
def test_only_a_company_package_carries_kinds(package_kind: str) -> None:
    data = body(ACME)
    data.update(kind=package_kind, project="P123", forms=[])
    with pytest.raises(PackageError, match="only a company package can carry permit kinds"):
        parse(data)


@pytest.mark.parametrize("code", ["Roof", "r", "1roof", "roof-access", "a" * 33])
def test_a_kind_code_is_lower_case_two_to_thirty_two(code: str) -> None:
    data = body(ACME)
    kind(data, "roof_access")["code"] = code
    with pytest.raises(PackageError, match="kind code"):
        parse(data)


def test_a_kind_with_an_unknown_key_or_a_missing_stage_is_refused() -> None:
    data = body(ACME)
    kind(data, "roof_access")["extra"] = 1
    with pytest.raises(PackageError):
        parse(data)
    data = body(ACME)
    del kind(data, "roof_access")["forms"]["issue"]
    with pytest.raises(PackageError, match="issue"):
        parse(data)


def test_a_dump_of_a_package_reads_back_under_the_one_key() -> None:
    doc = parse_package(ACME.read_text(encoding="utf-8"), source="acme")
    dumped = doc.model_dump(mode="json", exclude_none=True)
    assert "permits.kinds" in dumped and "permit_kinds" not in dumped
    assert PackageDoc.model_validate(dumped) == doc
