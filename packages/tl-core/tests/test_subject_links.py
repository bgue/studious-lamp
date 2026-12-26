"""P2-HSQL D: ``ModuleSpec.subjects`` is checked when the spec is built, fail closed, and the
kit declares the link of a ``with_record`` record itself."""

from __future__ import annotations

import subprocess
import sys
from typing import Any

import pytest
from tl_core import confidentiality as cf
from tl_core.modules import (
    ChildSource,
    ConfidentialSource,
    ModuleLoadError,
    ModuleSpec,
    SubjectLink,
    use_modules,
)

LINK = SubjectLink("demo.Thing", "cur_demo_thing", "id", "about_id")


def _spec(*links: SubjectLink, name: str = "demo", types: tuple[str, ...] = ("demo.Thing",)):
    return ModuleSpec(name=name, record_types=frozenset(types), projectors=list, subjects=links)


def test_a_declared_link_is_read_after_the_cores_own_at_call_time() -> None:
    with use_modules([]):
        core = cf.subject_links()
    assert core == cf.core_subject_links()
    with use_modules([_spec(LINK)]):
        assert cf.subject_links() == (*core, LINK)


@pytest.mark.parametrize(
    "change",
    [
        {"record_type": "Thing"},
        {"record_type": "demo.Thing'"},
        {"table": "cur_demo_thing; --"},
        {"id_column": "Id"},
        {"column": "about id"},
        {"column": ""},
    ],
)
def test_an_unusable_name_is_refused(change: dict[str, Any]) -> None:
    values = {"record_type": "demo.Thing", "table": "cur_demo_thing", "id_column": "id"}
    with pytest.raises(ModuleLoadError, match="unusable name"):
        SubjectLink(**{**values, "column": "about_id", **change})


def test_a_link_to_the_record_itself_is_refused() -> None:
    with pytest.raises(ModuleLoadError, match="names the record as its subject"):
        SubjectLink("demo.Thing", "cur_demo_thing", "id", "id")


SOURCE = ConfidentialSource(frozenset({"demo.Thing"}), "cur_demo_thing", "id", "class")


@pytest.mark.parametrize(("field", "item"), [("subjects", LINK), ("confidential", SOURCE)])
def test_a_one_shot_iterable_keeps_its_rows(field: str, item: object) -> None:
    given: dict[str, Any] = {field: (x for x in [item])}
    spec = ModuleSpec(name="demo", record_types=frozenset({"demo.Thing"}), projectors=list, **given)
    for _ in range(2):
        assert tuple(getattr(spec, field)) == (item,)


@pytest.mark.parametrize(
    ("field", "item"),
    [
        ("subjects", ("demo.Thing", "cur_demo_thing", "id", "about_id")),
        ("confidential", ("demo.Thing", "cur_demo_thing", "id", "class")),
    ],
)
def test_an_item_of_another_kind_is_refused(field: str, item: object) -> None:
    given: dict[str, Any] = {field: [item]}
    with pytest.raises(ModuleLoadError, match=f"{field} must hold"):
        ModuleSpec(name="demo", record_types=frozenset({"demo.Thing"}), projectors=list, **given)


CHILD = ChildSource(frozenset({"demo.Kid"}), "cur_demo_kid", "id", "thing_id")


def _source(children: Any) -> ConfidentialSource:
    return ConfidentialSource(
        frozenset({"demo.Thing"}), "cur_demo_thing", "id", "class", children=children
    )


def test_a_one_shot_iterable_of_children_keeps_them() -> None:
    source = _source(x for x in [CHILD])
    for _ in range(2):
        assert source.children == (CHILD,)


def test_a_child_of_another_kind_is_refused() -> None:
    item: Any = ("demo.Kid", "cur_demo_kid", "id", "thing_id")
    with pytest.raises(ModuleLoadError, match="children must hold ChildSource"):
        _source([CHILD, item])


def test_a_type_of_another_module_is_refused() -> None:
    with pytest.raises(ModuleLoadError, match="not one of its record types"):
        _spec(SubjectLink("other.Thing", "cur_demo_thing", "id", "about_id"))


@pytest.mark.parametrize(
    "table", ["cur_other_thing", "cur_demothing", "demo_thing", "cur_core_record"]
)
def test_a_table_that_is_not_the_modules_is_refused(table: str) -> None:
    with pytest.raises(ModuleLoadError, match="must start with 'cur_demo_'"):
        _spec(SubjectLink("demo.Thing", table, "id", "about_id"))


def test_a_type_declared_twice_in_one_module_is_refused() -> None:
    again = SubjectLink("demo.Thing", "cur_demo_other", "id", "about_id")
    with pytest.raises(ModuleLoadError, match="declared twice"):
        _spec(LINK, again)


def test_a_second_module_cannot_declare_the_type_of_the_first() -> None:
    """It would have to own the type, and a type starts with its module's name."""
    with pytest.raises(ModuleLoadError, match="must start with 'other.'"):
        _spec(
            SubjectLink("demo.Thing", "cur_other_thing", "id", "about_id"),
            name="other",
            types=("demo.Thing",),
        )


def test_a_type_the_core_declares_is_refused() -> None:
    link = SubjectLink("models.Scope", "cur_models_scope", "id", "document_id")
    with pytest.raises(ModuleLoadError, match="declared twice"):
        _spec(link, name="models", types=("models.Scope",))


def test_a_fresh_process_loads_every_module() -> None:
    """The specs are built and checked under the lock of ``load_modules``: a check that asked it
    for the links would hang here."""
    code = (
        "from tl_core.modules import load_modules\n"
        "load_modules()\n"
        "from tl_core.confidentiality import subject_links\n"
        "print(len(subject_links()))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=True
    )
    assert int(done.stdout.split()[-1]) >= 22
