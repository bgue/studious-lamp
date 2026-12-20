"""Sec-1: nothing outside core's channel package can feed ``receive`` (P2-FIELD-S4; README D2).

``receive`` is the one trust boundary of this slice: nothing authenticates a sender beyond the
adapter's parse. So no route, tool, CLI group, web page or module may import it, name it, or parse
an inbound request through an adapter. Like the fence of ``act_as_person``, this is a convention
fence over the source tree (imports, names, attributes and string constants), not a sandbox.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
ALLOWED = ("packages/tl-core/src/tl_core/channels/", "packages/tl-testkit/")
INBOUND = "tl_core.channels.inbound"
#: What only the inbound path may call on an adapter.
ADAPTER_PARSES = {"parse_inbound", "parse_status"}
#: Constants that, given to a dynamic lookup, name the door: the package, the function, the parses.
NAMING = {"inbound", "channels.inbound", INBOUND, "receive", *ADAPTER_PARSES}
DYNAMIC = {"import_module", "__import__", "getattr", "vars", "find_spec", "import_string"}


def sources() -> Iterator[Path]:
    for pattern in ("packages/*/src/**/*.py", "packages/tl-modules/*/src/**/*.py", "dev/**/*.py"):
        for path in sorted(ROOT.glob(pattern)):
            rel = path.relative_to(ROOT).as_posix()
            if not rel.startswith(ALLOWED) and ".venv" not in rel:
                yield path


def fold(node: ast.AST) -> str | None:
    """The text of a constant expression: a string, ``"a" + "b"``, an f-string of constants, or
    ``".".join([...])`` of constants. ``None`` for anything that is computed."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = fold(node.left), fold(node.right)
        return None if left is None or right is None else left + right
    if isinstance(node, ast.JoinedStr):
        parts = [fold(v) if isinstance(v, ast.Constant) else "" for v in node.values]
        return "".join(p or "" for p in parts)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "join"
        and len(node.args) == 1
        and isinstance(node.args[0], ast.List | ast.Tuple)
    ):
        sep = fold(node.func.value)
        items = [fold(e) for e in node.args[0].elts]
        if sep is not None and all(i is not None for i in items):
            return sep.join(i for i in items if i is not None)
    return None


def offences(source: str) -> list[str]:
    """What names the door of inbound or an adapter's parse, however spelled: an import (absolute,
    relative, from the package, star), an attribute path ``channels.inbound``, a constant (also
    split with ``+``, an f-string or ``join``), or a dynamic lookup (``importlib``, ``__import__``,
    ``getattr``, ``vars``) given a constant that names it. A convention fence, not a sandbox."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if INBOUND in a.name]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [a.name for a in node.names]  # includes "*"
            from_package = module.endswith("channels") or module == "tl_core"
            if INBOUND in module or "channels.inbound" in module:
                found.append(module)
            elif "inbound" in names and from_package:
                found.append(f"{module}.inbound")
        elif isinstance(node, ast.Attribute):
            if node.attr in ADAPTER_PARSES:
                found.append(node.attr)
            inner = node.value
            if node.attr == "inbound" and (
                (isinstance(inner, ast.Name) and inner.id == "channels")
                or (isinstance(inner, ast.Attribute) and inner.attr == "channels")
            ):
                found.append("channels.inbound")
        elif isinstance(node, ast.Name) and node.id in ADAPTER_PARSES:
            found.append(node.id)
        elif isinstance(node, ast.Subscript):  # vars(m)['receive'], m.__dict__['receive']
            key = fold(node.slice)
            holder = node.value
            table = (
                isinstance(holder, ast.Call)
                and getattr(holder.func, "id", "") in ("vars", "globals")
            ) or (isinstance(holder, ast.Attribute) and holder.attr == "__dict__")
            if table and key in NAMING:
                found.append(key)
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if called in DYNAMIC:
                args = [*node.args, *(k.value for k in node.keywords)]
                folded = [fold(a) for a in args]
                for a in args:  # a ``fromlist=['inbound']``
                    if isinstance(a, ast.List | ast.Tuple):
                        folded += [fold(e) for e in a.elts]
                found += [f for f in folded if f is not None and f in NAMING]
        if isinstance(node, ast.Constant | ast.BinOp | ast.JoinedStr | ast.Call):
            text = fold(node)
            if text is not None and (INBOUND in text or text in ADAPTER_PARSES):
                found.append(text)
    return found


def test_the_tree_is_scanned_and_nothing_outside_core_reaches_inbound() -> None:
    files = list(sources())
    assert len(files) > 500  # the scan really covers the packages
    bad = {
        path.relative_to(ROOT).as_posix(): hits
        for path in files
        if (hits := offences(path.read_text()))
    }
    assert bad == {}


@pytest.mark.parametrize(
    "snippet",
    [
        "from tl_core.channels.inbound import receive",
        "import tl_core.channels.inbound.receive",
        "from tl_core.channels import inbound",
        "from tl_core.channels import inbound as i",
        "from ..channels import inbound",
        "from ..channels.inbound import receive",
        "from ...channels.inbound.receive import receive",
        "from tl_core.channels.inbound import *",
        "from tl_core.channels.inbound.receive import *",
        "import tl_core.channels\ntl_core.channels.inbound.receive(env, 'x', r)",
        "from tl_core import channels\nchannels.inbound.receive",
        "adapter.parse_inbound(request)",
        "adapter.parse_status(request)",
        "x = 'tl_core.channels.inbound.receive'",
        "x = 'tl_core.channels.' + 'inbound'",
        "x = f'tl_core.channels.{name}inbound'",
        "x = '.'.join(['tl_core', 'channels', 'inbound'])",
        "importlib.import_module('tl_core.channels.inbound')",
        "importlib.import_module('tl_core.channels.' + 'inbound')",
        "importlib.import_module('.'.join(['tl_core', 'channels', 'inbound']))",
        "getattr(channels, 'inbound')",
        "getattr(channels, 'in' + 'bound')",
        "getattr(mod, 'receive')",
        "getattr(adapter, 'parse_' + 'inbound')",
        "__import__('tl_core.channels', fromlist=['inbound'])",
        "__import__('tl_core.channels.inbound')",
        "vars(m)['receive']",
        "from tl_core.channels.inbound.receive import receive as r",
    ],
)
def test_the_scan_sees_every_way_in(snippet: str) -> None:
    assert offences(snippet) != [], snippet


@pytest.mark.parametrize(
    "snippet",
    [
        "from tl_core.channels import load_channels",
        "from tl_core.channels.notify.send import NoticeEnv",
        "from tl_core.channels.notify.reply import reply",
        "from . import grammar",
        "from .inbound import delivery",  # a sibling package of that name, not ours (no channels)
        "from .notify import send",
        "x = 'we receive the part in time'",
        "getattr(obj, 'name')",
        "from tl_core.integration.inbound.gate import accept_delivery",
    ],
)
def test_a_near_miss_is_not_an_offence(snippet: str) -> None:
    assert offences(snippet) == [], snippet


#: The one web page that is named ``channels`` and is no way in for an adapter: "My text and chat"
#: of T07a (``tl_web/pages/channels.py``), a signed-in person's own bindings page. Its router path
#: and its form posts are listed exactly, in that file only; any other path is still an offence.
OWN_BINDINGS_PAGE = "packages/tl-web/src/tl_web/pages/channels.py"
OWN_BINDINGS_ROUTES = frozenset(
    {
        "/web/me/channels",
        "/me/channels",
        *(
            f"/me/channels/{verb}"
            for verb in ("start", "confirm", "opt-out", "opt-in", "end", "notices-only")
        ),
    }
)


def channel_routes(source: str, where: str) -> list[str]:
    """The string constants of ``source`` that name a channels route, less the allowed ones."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            value = node.value.lower()
            routed = value.startswith("/") and ("/channels" in value or "/inbound/channel" in value)
            allowed = where == OWN_BINDINGS_PAGE and node.value in OWN_BINDINGS_ROUTES
            if routed and not allowed:
                found.append(node.value)
    return found


def test_no_route_of_the_api_or_a_module_is_named_channels() -> None:
    """A substring check of the route constants and of the generated openapi paths only: it finds a
    path written as a plain string with ``/channels`` in it. A route built from pieces, or named
    otherwise, is the review's to read (G8: no inbound route before the verifier is reviewed). The
    one exception is T07a's own-bindings page (``OWN_BINDINGS_ROUTES``)."""
    for path in sorted((ROOT / "packages").glob("*/src/**/*.py")) + sorted(
        (ROOT / "packages/tl-modules").glob("*/src/**/*.py")
    ):
        if "tl_core/channels" in path.as_posix() or "tl_testkit" in path.as_posix():
            continue
        where = path.relative_to(ROOT).as_posix()
        assert channel_routes(path.read_text(), where) == [], where
    paths = json.loads((ROOT / "docs/reference/openapi.json").read_text())["paths"]
    assert [p for p in paths if "channels" in p.lower()] == []


@pytest.mark.parametrize(
    "source,where",
    [
        ('ROUTE = "/api/channels"', "packages/tl-api/src/tl_api/routes/x.py"),
        ('ROUTE = "/inbound/channel/sms"', "packages/tl-web/src/tl_web/pages/channels.py"),
        ('ROUTE = "/web/me/channels"', "packages/tl-web/src/tl_web/pages/other.py"),
        ('ROUTE = "/web/me/channels/inbound"', "packages/tl-web/src/tl_web/pages/channels.py"),
        ('ROUTE = "/me/channels/hook"', "packages/tl-web/src/tl_web/pages/channels.py"),
        ('ROUTE = "/api/channels"', "packages/tl-web/src/tl_web/pages/channels.py"),
        ('ROUTE = "/web/me/channels"', "packages/tl-modules/x/src/x/channels.py"),
    ],
)
def test_the_allow_list_is_the_own_bindings_page_and_nothing_else(source: str, where: str) -> None:
    assert channel_routes(source, where) != []


def test_the_own_bindings_page_routes_are_allowed_in_its_own_file() -> None:
    for route in sorted(OWN_BINDINGS_ROUTES):
        assert channel_routes(f'ROUTE = "{route}"', OWN_BINDINGS_PAGE) == []
    page = (ROOT / OWN_BINDINGS_PAGE).read_text()
    assert channel_routes(page, OWN_BINDINGS_PAGE) == []
