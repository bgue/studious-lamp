"""P2-MOD2 S2: the frozen locator contract (ADR-0023 as amended by ADR-0033, 9)."""

from __future__ import annotations

import dataclasses
import pickle
from typing import get_args

import pytest
import tl_core.locators as locators
from tl_core.locators import contract as c
from tl_core.locators.fragment import FragmentError
from tl_core.util import new_ulid

DOC = new_ulid()
DRAWING = f"tlf:1/d/{DOC}@~?p=2&r=0.1,0.2,0.3,0.4"
MODEL = f"tlf:1/m/{DOC}@~?e=0abcdefghijklmnopqrstu"


def drawing(**over: object) -> c.DrawingHit:
    args: dict[str, object] = {
        "document_id": DOC,
        "fragment": DRAWING,
        "label": "P&ID 4701 sheet 2",
        "confidence": 0.9,
        "matched_on": "tag",
    }
    args.update(over)
    return c.DrawingHit(**args)  # type: ignore[arg-type]


def model(**over: object) -> c.ModelHit:
    args: dict[str, object] = {
        "document_id": DOC,
        "model_id": new_ulid(),
        "fragment": MODEL,
        "label": "Valve",
        "confidence": None,
        "matched_on": "guid",
    }
    args.update(over)
    return c.ModelHit(**args)  # type: ignore[arg-type]


def test_the_types_are_frozen_and_slotted() -> None:
    page = c.LocatorPage(hits=(drawing(), model()), index_as_of=None, next_cursor=None)
    query = c.LocatorQuery("x", frozenset({"model"}))
    for value in (drawing(), model(), page, query):
        assert hasattr(type(value), "__slots__")
        first = dataclasses.fields(value)[0].name
        with pytest.raises(dataclasses.FrozenInstanceError):
            setattr(value, first, None)
        with pytest.raises((AttributeError, TypeError)):
            value.total = 1  # type: ignore[attr-defined]
    assert get_args(c.Kind) == ("model", "drawing")


def test_the_fields_are_the_ones_the_adr_names() -> None:
    def names(cls: type) -> list[str]:
        return [f.name for f in dataclasses.fields(cls)]

    assert names(c.LocatorQuery) == ["record_id", "kinds"]
    assert names(c.DrawingHit) == ["document_id", "fragment", "label", "confidence", "matched_on"]
    assert names(c.ModelHit) == [
        "document_id",
        "model_id",
        "fragment",
        "label",
        "confidence",
        "matched_on",
    ]
    assert names(c.LocatorPage) == ["hits", "index_as_of", "next_cursor"]


def test_no_type_carries_a_total_or_a_count() -> None:
    for cls in (c.LocatorQuery, c.DrawingHit, c.ModelHit, c.LocatorPage):
        for name in [f.name for f in dataclasses.fields(cls)] + dir(cls):
            assert name not in {"total", "count", "rank", "hit_id"}


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "tlf:2/d/" + DOC + "@~",
        "not a fragment",
        f"tlf:1/d/{DOC}@~?r=0.1,0.2,0.3,0.4",  # r without p
        DRAWING + " ",
        None,
        7,
    ],
)
def test_a_bad_fragment_raises(bad: object) -> None:
    with pytest.raises((FragmentError, ValueError)):
        drawing(fragment=bad)
    with pytest.raises((FragmentError, ValueError)):
        model(fragment=bad)


def test_a_label_of_120_characters_is_the_most() -> None:
    assert drawing(label="x" * c.LABEL_MAX).label == "x" * 120
    with pytest.raises(ValueError, match="label"):
        drawing(label="x" * 121)
    with pytest.raises(ValueError, match="label"):
        model(label="x" * 121)
    with pytest.raises(ValueError, match="label"):
        drawing(label=None)


@pytest.mark.parametrize("bad", [-0.01, 1.01, float("nan"), float("inf"), True, "0.5"])
def test_confidence_is_0_to_1_or_none(bad: object) -> None:
    with pytest.raises(ValueError, match="confidence"):
        drawing(confidence=bad)
    assert drawing(confidence=0).confidence == 0
    assert drawing(confidence=1).confidence == 1
    assert drawing(confidence=None).confidence is None


def test_a_hit_names_its_document_and_what_it_matched_on() -> None:
    with pytest.raises(ValueError, match="document_id"):
        drawing(document_id="")
    with pytest.raises(ValueError, match="model_id"):
        model(model_id="")
    with pytest.raises(ValueError, match="matched_on"):
        drawing(matched_on="")


def test_hits_must_be_a_tuple() -> None:
    with pytest.raises(ValueError, match="tuple"):
        c.LocatorPage(hits=[drawing()], index_as_of=None, next_cursor=None)  # type: ignore[arg-type]


def test_the_errors_are_fixed_texts_and_survive_pickling() -> None:
    err = c.LocatorUnavailable(retry_after=12)
    assert str(err) == "locator unavailable" and err.retry_after == 12
    assert pickle.loads(pickle.dumps(err)).retry_after == 12  # noqa: S301
    assert str(c.BadCursor()) == "bad cursor"
    assert isinstance(pickle.loads(pickle.dumps(c.BadCursor())), c.BadCursor)  # noqa: S301
    assert issubclass(c.LocatorConfigError, Exception)


def test_the_contract_module_exports_exactly_the_frozen_names() -> None:
    assert sorted(c.__all__) == sorted(
        [
            "KINDS",
            "LABEL_MAX",
            "BadCursor",
            "DrawingHit",
            "Hit",
            "Kind",
            "Locator",
            "LocatorConfigError",
            "LocatorFactory",
            "LocatorPage",
            "LocatorQuery",
            "LocatorUnavailable",
            "ModelHit",
        ]
    )


def test_the_package_exports_the_public_names_only() -> None:
    assert sorted(locators.__all__) == [
        "BadCursor",
        "DrawingHit",
        "FakeLocator",
        "Hit",
        "Kind",
        "Locator",
        "LocatorConfigError",
        "LocatorFactory",
        "LocatorPage",
        "LocatorQuery",
        "LocatorUnavailable",
        "ModelHit",
        "build_locator",
        "locator_offered",
        "use_locators",
        "visible_page",
    ]
    for name in locators.__all__:
        assert hasattr(locators, name)


def test_the_protocol_has_the_one_method_of_the_adr() -> None:
    import inspect

    sig = inspect.signature(c.Locator.locate)
    assert list(sig.parameters) == ["self", "query", "viewer", "limit", "cursor"]
    assert sig.parameters["limit"].kind is inspect.Parameter.KEYWORD_ONLY
    assert sig.parameters["cursor"].kind is inspect.Parameter.KEYWORD_ONLY
    assert [n for n in vars(c.Locator) if not n.startswith("_")] == ["locate"]
