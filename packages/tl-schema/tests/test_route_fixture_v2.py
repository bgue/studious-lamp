"""The second edition of the route package (P2-RT2A T8a): ``concrete-pour`` version 2."""

from __future__ import annotations

from pathlib import Path

from tl_core.routes.model import route_hash
from tl_schema.classify import classify_packages
from tl_schema.lint import lint_documents
from tl_schema.packages import PackageDoc, RouteDef
from tl_schema.registry import load_package

PACKAGES = Path(__file__).resolve().parents[3] / "schema" / "fixtures" / "packages"
SLUMP = {
    "key": "slump",
    "name": "Slump test",
    "instruction": "Test the slump of the delivered concrete and record the result.",
    "after": ["client-hold"],
    "credit": {"weight": 5},
}


def _editions() -> tuple[PackageDoc, PackageDoc]:
    return (
        load_package(PACKAGES / "co.acme.routes@1.0.0.yaml"),
        load_package(PACKAGES / "co.acme.routes@1.1.0.yaml"),
    )


def _routes() -> tuple[RouteDef, RouteDef]:
    """Versions 1 and 2 of ``concrete-pour`` as the second edition carries them."""
    _, doc = _editions()
    v1, v2 = doc.routes
    return v1, v2


def test_the_second_edition_loads_and_lints_clean() -> None:
    first, doc = _editions()
    assert [i for i in lint_documents([doc]) if i.severity == "error"] == []
    assert (doc.package, doc.kind, doc.version) == (first.package, first.kind, "1.1.0")
    assert [(r.id, r.version) for r in doc.routes] == [("concrete-pour", 1), ("concrete-pour", 2)]


def test_version_1_keeps_the_hash_of_the_first_edition() -> None:
    first, _ = _editions()
    (old,) = first.routes
    assert route_hash(_routes()[0]) == route_hash(old)


def test_version_2_adds_slump_and_changes_only_the_rebar_weight() -> None:
    v1, v2 = (route.model_dump(mode="json") for route in _routes())
    old_steps, new_steps = v1.pop("steps"), v2.pop("steps")
    assert v2 == {**v1, "version": 2}

    at = [s["key"] for s in old_steps].index("cure") + 1
    del new_steps[at]
    assert [s["key"] for s in new_steps] == [s["key"] for s in old_steps]
    changed = [new for old, new in zip(old_steps, new_steps, strict=True) if new != old]
    rebar = next(s for s in old_steps if s["key"] == "rebar")
    assert rebar["credit"]["weight"] == 20
    assert changed == [{**rebar, "credit": {**rebar["credit"], "weight": 15}}]

    assert _routes()[1].steps[at].model_dump(mode="json", exclude_defaults=True) == SLUMP


def test_the_weights_of_the_two_versions_have_the_same_sum() -> None:
    old, new = (sum(s.credit.weight for s in r.steps if s.credit) for r in _routes())
    assert old == new == 100


def test_the_classifier_calls_the_second_edition_additive() -> None:
    report = classify_packages(*_editions())
    assert (report.worst, report.auto_adoptable, report.blocks_submit) == ("additive", True, False)
    # the classifier does not compare the ``routes`` section: only the description shows
    assert [c.code for c in report.changes] == ["description_changed"]
