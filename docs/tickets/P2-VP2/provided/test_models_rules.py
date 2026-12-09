"""Provided test, P2-VP2 S5: the class rules and the external notice are pure tables."""

from __future__ import annotations

import itertools

import pytest
from tl_mod_models.errors import ModelsRuleError
from tl_mod_models.notice import EXTERNAL_NOTICE, notice_for
from tl_mod_models.rules import check_model_class, xref_allowed

CLASSES = ("internal", "restricted", "privileged")
RANK = {name: rank for rank, name in enumerate(CLASSES)}
TEXT = "An external model is always internal."


def test_the_notice_is_one_fixed_text() -> None:
    assert EXTERNAL_NOTICE == "external, access not enforced by the platform"
    assert notice_for("external") == EXTERNAL_NOTICE
    assert notice_for("stored") is None


@pytest.mark.parametrize(("model", "record"), list(itertools.product((None, *CLASSES), CLASSES)))
def test_a_stored_model_may_not_be_stricter_than_the_record(model: str | None, record: str) -> None:
    assert xref_allowed("stored", model, record) is (RANK[model or "internal"] <= RANK[record])


@pytest.mark.parametrize("model", (None, "internal"))
@pytest.mark.parametrize("record", CLASSES)
def test_an_external_model_is_referenced_by_internal_records_only(
    model: str | None, record: str
) -> None:
    assert xref_allowed("external", model, record) is (record == "internal")


@pytest.mark.parametrize("model", ("restricted", "privileged"))
def test_an_external_model_that_is_stricter_is_referenced_by_nothing(model: str) -> None:
    assert not any(xref_allowed("external", model, record) for record in CLASSES)


@pytest.mark.parametrize(
    "args",
    [("odd", None, "internal"), ("stored", "secret", "internal"), ("stored", None, "secret")],
)
def test_a_word_outside_the_closed_sets_is_refused(args: tuple[str, str | None, str]) -> None:
    assert xref_allowed(*args) is False


def test_the_class_a_model_may_take() -> None:
    assert check_model_class("stored", "privileged") == "privileged"
    assert check_model_class("stored", None) == "internal"
    assert check_model_class("external", None) == "internal"
    assert check_model_class("external", "internal") == "internal"
    for stricter in ("restricted", "privileged"):
        with pytest.raises(ModelsRuleError) as refused:
            check_model_class("external", stricter)
        assert str(refused.value) == TEXT
    with pytest.raises(ModelsRuleError):
        check_model_class("stored", "secret")
