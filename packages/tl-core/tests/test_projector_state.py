"""Projector instances are shared by every unit of work and thread (``default_registry``), so no
method but ``__init__`` may keep state on them. This reads the source of every class of every
registered projector, and of every object such an instance holds."""

from __future__ import annotations

import ast
import inspect
import textwrap
from collections.abc import Iterator
from typing import Any

from tl_core.projection.defaults import default_registry

#: ``(class, method)`` that may write to the instance, with the reason it is safe to share.
ALLOWED = {
    ("tl_core.kit.projector._Statement", "_sql"): (
        "SQL text by the tuple of columns set; it depends on the RowOp and nothing else, "
        "and two threads that miss compile the same text"
    ),
}

_MUTATORS = frozenset(
    "add append appendleft clear discard extend insert pop popitem remove setdefault update".split()
)


def _held(value: Any) -> Iterator[Any]:
    """``value`` and what is inside its containers."""
    if isinstance(value, dict):
        for item in value.values():
            yield from _held(item)
    elif isinstance(value, (list, tuple, set, frozenset)):
        for item in value:
            yield from _held(item)
    else:
        yield value


def _classes() -> set[type]:
    pending: list[Any] = list(default_registry().all())
    found: set[type] = set()
    while pending:
        one = pending.pop()
        if not type(one).__module__.startswith("tl_"):
            continue
        found.update(c for c in type(one).__mro__ if c.__module__.startswith("tl_"))
        for value in getattr(one, "__dict__", {}).values():
            pending.extend(_held(value))
    return {c for c in found if not getattr(c, "_is_protocol", False)}


def _rooted(node: ast.expr, names: set[str]) -> bool:
    while isinstance(node, (ast.Attribute, ast.Subscript)):
        node = node.value
    if isinstance(node, ast.Call):  # type(self).x
        return any(isinstance(a, ast.Name) and a.id in names for a in node.args)
    return isinstance(node, ast.Name) and node.id in names


def writes(source: str) -> set[str]:
    """The methods of the class in ``source``, but ``__init__``, that keep state on it."""
    tree = ast.parse(textwrap.dedent(source)).body[0]
    assert isinstance(tree, ast.ClassDef)
    found: set[str] = set()
    for method in tree.body:
        if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if method.name in ("__init__", "__post_init__"):
            continue
        names = {"self", "cls", tree.name}
        for node in ast.walk(method):  # a local name for one of its attributes counts too
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Attribute):
                if _rooted(node.value, names):
                    names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
        if any("cache" in ast.unparse(d) for d in method.decorator_list):
            found.add(method.name)
        for node in ast.walk(method):
            targets: list[ast.expr] = []
            if isinstance(node, (ast.Assign, ast.Delete)):
                targets = list(node.targets)
            elif isinstance(node, (ast.AugAssign, ast.AnnAssign)):
                targets = [node.target]
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                found.add(method.name)
            elif isinstance(node, ast.Call):
                called = node.func
                if ast.unparse(called) in ("setattr", "delattr", "object.__setattr__"):
                    if node.args and _rooted(node.args[0], names):
                        found.add(method.name)
                elif isinstance(called, ast.Attribute) and called.attr in _MUTATORS:
                    # ``self.update(...)`` is a method of the class, read on its own
                    own = isinstance(called.value, ast.Name) and called.value.id in ("self", "cls")
                    if not own and _rooted(called.value, names):
                        found.add(method.name)
            for target in targets:
                parts = target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target]
                for part in parts:
                    if isinstance(part, (ast.Attribute, ast.Subscript)) and _rooted(part, names):
                        found.add(method.name)
    return found


def test_no_projector_keeps_state_after_init() -> None:
    classes = _classes()
    assert len(classes) > 90  # the walk reaches the modules' projectors
    found = {
        (f"{c.__module__}.{c.__qualname__}", method)
        for c in classes
        for method in writes(inspect.getsource(c))
    }
    assert found - set(ALLOWED) == set(), "a shared projector keeps state; make it local"
    assert set(ALLOWED) - found == set(), "an allowance that nothing uses"
    assert all(ALLOWED.values())


def test_the_check_sees_each_way_to_keep_state() -> None:
    source = """
    class P:
        def __init__(self):
            self.seen = []

        def plain(self, e):
            self.last = e

        def item(self, e):
            self.by[e] = 1

        def count(self, e):
            self.n += 1

        def call(self, e):
            self.seen.append(e)

        def alias(self, e):
            seen = self.seen
            seen.append(e)

        def of_class(self, e):
            type(self).last = e

        def by_name(self, e):
            setattr(self, "last", e)

        def dropped(self):
            del self.by["a"]

        @cached_property
        def cached(self):
            return 1

        def outer(self):
            global total

        def fine(self, conn, e):
            rows = {}
            rows[e] = self.seen
            self.update(conn, e)
    """
    assert writes(source) == {
        "plain",
        "item",
        "count",
        "call",
        "alias",
        "of_class",
        "by_name",
        "dropped",
        "cached",
        "outer",
    }
