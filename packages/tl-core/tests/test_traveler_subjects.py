"""``ModuleSpec.traveler_subjects`` (P2-QUAL U0a, ADR-0051 d1): the refs and their refusals."""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import replace
from types import ModuleType
from typing import Any

import pytest
from tl_core import confidentiality as cf
from tl_core.modules import (
    ModuleHookError,
    ModuleLoadError,
    ModuleSpec,
    SubjectLink,
    TravelerSubject,
    resolve_traveler_subjects,
    use_modules,
)

REF = "tl_mod_demo.subjects:THING"
CANNOT = "module 'demo': hook 'traveler_subjects' cannot be resolved"
NOT_OWN = "module 'demo': a traveler subject names a record type the module does not declare"
TWICE = "a traveler subject is declared twice"
IS_TRAVELER = "module 'route': a traveler cannot be a traveler subject"
HIDES = "module 'demo': a traveler subject that hides through another record is not supported"


def _subject(record_type: str) -> TravelerSubject:
    return TravelerSubject(record_type=record_type, values=lambda _conn, _id: {})


def _install(monkeypatch: pytest.MonkeyPatch, name: str = "demo", **attrs: Any) -> None:
    found = ModuleType(f"tl_mod_{name}.subjects")
    found.__dict__.update(attrs)
    monkeypatch.setitem(sys.modules, found.__name__, found)


def _spec(*refs: str, name: str = "demo", types: tuple[str, ...] = ("demo.Thing",)) -> ModuleSpec:
    return ModuleSpec(
        name=name, record_types=frozenset(types), projectors=list, traveler_subjects=refs
    )


def test_a_declared_subject_is_resolved_by_its_type(monkeypatch: pytest.MonkeyPatch) -> None:
    entry = _subject("demo.Thing")
    _install(monkeypatch, THING=entry)
    with use_modules([_spec(REF)]):
        assert resolve_traveler_subjects() == {"demo.Thing": entry}
    with use_modules([_spec()]):
        assert resolve_traveler_subjects() == {}


@pytest.mark.parametrize(
    "ref", ["tl_mod_other.subjects:THING", "tl_core.modules:THING", "not a ref"]
)
def test_a_subject_may_name_only_its_own_package(ref: str) -> None:
    with pytest.raises(ModuleLoadError, match="traveler_subjects") as seen:
        _spec(ref)
    assert ref not in str(seen.value)


def test_a_single_text_is_not_a_sequence_of_refs() -> None:
    with pytest.raises(ModuleLoadError, match="traveler_subjects must be a sequence"):
        ModuleSpec(
            name="demo",
            record_types=frozenset(),
            projectors=list,
            traveler_subjects=REF,
        )


def _refusal(specs: list[ModuleSpec], text: str) -> None:
    with use_modules(specs), pytest.raises(ModuleHookError) as seen:
        resolve_traveler_subjects()
    assert str(seen.value) == text


@pytest.mark.parametrize("ref", ["tl_mod_demo.nothing:THING", "tl_mod_demo.subjects:MISSING"])
def test_a_ref_that_does_not_import_is_refused(monkeypatch: pytest.MonkeyPatch, ref: str) -> None:
    _install(monkeypatch)
    _refusal([_spec(ref)], CANNOT)


def test_a_ref_that_is_not_a_subject_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, THING=_refusal)
    _refusal([_spec(REF)], CANNOT)


def test_a_type_the_module_does_not_declare_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, THING=_subject("demo.Other"))
    _refusal([_spec(REF)], NOT_OWN)


@pytest.mark.parametrize("second", [REF, "tl_mod_demo.subjects:AGAIN"])
def test_a_type_named_twice_is_refused(monkeypatch: pytest.MonkeyPatch, second: str) -> None:
    _install(monkeypatch, THING=_subject("demo.Thing"), AGAIN=_subject("demo.Thing"))
    _refusal([_spec(REF, second)], TWICE)


def test_a_traveler_is_never_a_subject(monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, "route", THING=_subject("route.Traveler"))
    spec = _spec("tl_mod_route.subjects:THING", name="route", types=("route.Traveler",))
    _refusal([spec], IS_TRAVELER)


def test_a_type_that_hides_through_another_record_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``scaffold.Scaffold`` declares a subject link (the module is renamed for the test)."""
    _install(monkeypatch, "scaffold", THING=_subject("scaffold.Scaffold"))
    spec = _spec("tl_mod_scaffold.subjects:THING", name="scaffold", types=("scaffold.Scaffold",))
    link = SubjectLink("scaffold.Scaffold", "cur_scaffold_scaffold", "id", "for_record_id")
    _refusal([replace(spec, subjects=(link,))], HIDES.replace("'demo'", "'scaffold'"))


def test_the_issue_is_the_one_linked_type_that_may_be_a_subject(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Its chain is followed whole (ADR-0051 d5 to d7). With a second subject too it is not."""
    _install(monkeypatch, "quality", THING=_subject("quality.Issue"))
    spec = _spec("tl_mod_quality.subjects:THING", name="quality", types=("quality.Issue",))
    link = SubjectLink("quality.Issue", "cur_quality_issue", "id", "subject_id")
    with use_modules([replace(spec, subjects=(link,))]):
        assert list(resolve_traveler_subjects()) == ["quality.Issue"]
    row = (
        "quality.Issue",
        "cur_quality_issue",
        "id",
        "other_id",
        frozenset({"documents.Document"}),
    )
    monkeypatch.setattr(cf, "ALSO_SUBJECT_LINKS", (*cf.ALSO_SUBJECT_LINKS, row))
    _refusal([replace(spec, subjects=(link,))], HIDES.replace("'demo'", "'quality'"))


def test_a_type_with_a_second_subject_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """A row in ``ALSO_SUBJECT_LINKS`` alone hides through another record too."""
    row = ("demo.Thing", "demo_thing", "id", "document_id", frozenset({"documents.Document"}))
    monkeypatch.setattr(cf, "ALSO_SUBJECT_LINKS", (*cf.ALSO_SUBJECT_LINKS, row))
    _install(monkeypatch, THING=_subject("demo.Thing"))
    _refusal([_spec(REF)], HIDES)


def test_the_installed_modules_resolve() -> None:
    found: Callable[[], dict[str, TravelerSubject]] = resolve_traveler_subjects
    assert "route.Traveler" not in found()
