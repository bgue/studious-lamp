"""Sec-1: nothing outside core's channel package can feed ``receive`` (P2-FIELD-S4; README D2).

The sibling doors are fenced alike (P2-FIELD-FX5): ``tl_core.channels.stopwork`` (``handle_halt``,
``handle_confirm`` and ``handle_decline`` store a plan, then run ``SuspendPermit`` for any binding
id in a hand-built context), ``tl_core.channels.formplan`` (``handle_yes``, ``handle_press`` and
``act_form_command`` run a form's command as the person of a hand-built context),
``tl_core.channels.relay`` and ``tl_mod_channel.optout``. Each has its
own list of files that may name it (``DOORS``).

Known gaps, as for any fence over the source text (the review reads them): a copy of the package
under another name (``m = c; m.stopwork``), a computed ``import_module`` argument, a star import of
a package that re-exports a door, and ``import tl_mod_channel as m; m.optout`` (an alias of the
module, named without a call; only the ``channels`` package alias is followed).

``receive`` is the one trust boundary of this slice: nothing authenticates a sender beyond the
adapter's parse. So no route, tool, CLI group, web page or module may import it, name it, or parse
an inbound request through an adapter. Like the fence of ``act_as_person``, this is a convention
fence over the source tree (imports, names, attributes and string constants), not a sandbox.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CORE = "packages/tl-core/src/tl_core/channels/"
MODULE = "packages/tl-modules/channel/src/tl_mod_channel/"
KIT = "packages/tl-testkit/src/tl_testkit/channels/"
#: The door of ``receive``: core and four testkit files, one by one (a ``.py`` entry is that file
#: only; an entry ending in ``/`` is a directory). ``conformance.py`` parses an inbound request with
#: an adapter (``parse_inbound``); the other three call ``receive`` for a demo or a test world.
ALLOWED = (
    CORE,
    f"{KIT}inbox.py",
    f"{KIT}inbound_world.py",
    f"{KIT}stopwork_world.py",
    f"{KIT}formplan_world.py",
    f"{KIT}conformance.py",
)
INBOUND = "tl_core.channels.inbound"
#: What only the inbound path may call on an adapter.
ADAPTER_PARSES = {"parse_inbound", "parse_status"}
#: Constants that, given to a dynamic lookup, name the door: the package, the function, the parses.
NAMING = {"inbound", "channels.inbound", INBOUND, "receive", *ADAPTER_PARSES}
DYNAMIC = {"import_module", "__import__", "getattr", "vars", "find_spec", "import_string"}


@dataclass(frozen=True)
class Door:
    """A sibling door: its dotted path, the names that call it, and the files that may name it."""

    path: str
    funcs: frozenset[str]
    allowed: tuple[str, ...]  # path prefixes; a file entry names one file


#: The sibling doors. A file outside ``allowed`` may not import, name or look up the door.
DOORS = (
    Door(
        "tl_core.channels.stopwork",
        frozenset({"handle_halt", "handle_confirm", "handle_decline"}),
        (CORE, f"{KIT}inbox.py", f"{KIT}stopwork_world.py"),
    ),
    Door(
        "tl_core.channels.relay",
        frozenset(),
        (CORE, MODULE + "handlers/relay.py", KIT + "relay_world.py"),
    ),
    Door(
        "tl_mod_channel.optout",
        frozenset({"apply_opt_in", "apply_opt_out"}),
        (MODULE, f"{KIT}inbox.py", f"{KIT}inbound_world.py"),
    ),
    Door(
        "tl_core.channels.formplan",
        frozenset({"handle_yes", "handle_press", "act_form_command"}),
        (CORE, f"{KIT}formplan_world.py"),
    ),
)
#: Every leaf a ``channels`` alias may not reach: ``import tl_core.channels as c; c.inbound``.
LEAVES = {"inbound", "stopwork", "relay", "formplan"}


def listed(rel: str, entries: tuple[str, ...]) -> bool:
    """``rel`` is in ``entries``: a ``.py`` entry names that file only, a directory entry (ending
    in ``/``) every file under it. No entry matches by a shared prefix of a name."""
    return any(rel == e if e.endswith(".py") else rel.startswith(e) for e in entries)


def all_sources(root: Path = ROOT) -> Iterator[Path]:
    """Every file ``scan`` is asked about: ``sources()`` plus the files allowed for ``receive``."""
    for pattern in ("packages/*/src/**/*.py", "packages/tl-modules/*/src/**/*.py", "dev/**/*.py"):
        for path in sorted(root.glob(pattern)):
            if ".venv" not in path.relative_to(root).as_posix():
                yield path


def sources() -> Iterator[Path]:
    for path in all_sources():
        if not listed(path.relative_to(ROOT).as_posix(), ALLOWED):
            yield path


def scan(rel: str, source: str) -> list[str]:
    """What the file at ``rel`` names that it may not: the door of ``receive`` (outside ``ALLOWED``)
    and each sibling door outside its own list."""
    found = [] if listed(rel, ALLOWED) else offences(source)
    for door in DOORS:
        if not listed(rel, door.allowed):
            found += door_offences(source, door)
    return found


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
    found = [h for h in alias_offences(source) if h.endswith(".inbound")]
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


def aliases(tree: ast.AST) -> set[str]:
    """The names bound to the channels package: ``import tl_core.channels as c``,
    ``from tl_core import channels as c``."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.asname for a in node.names if a.asname and a.name == "tl_core.channels"}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] == "tl_core":
            names |= {a.asname for a in node.names if a.asname and a.name == "channels"}
    return names


def alias_offences(source: str) -> list[str]:
    """``c.inbound``, ``c.stopwork``, ``c.relay`` of an alias of the channels package."""
    tree = ast.parse(source)
    names = aliases(tree)
    return [
        f"{n.value.id}.{n.attr}"
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute)
        and n.attr in LEAVES
        and isinstance(n.value, ast.Name)
        and n.value.id in names
    ]


def under(module: str, path: str) -> bool:
    """``path`` is ``module`` or a part of it, at dots: ``.a.b.`` is in ``.x.a.b.c.``."""
    return f".{path}." in f".{module}."


def door_offences(source: str, door: Door) -> list[str]:
    """What names ``door`` however spelled: an import (absolute, relative, from the package, star),
    an attribute path, a name of its callers, a constant (also split), or a dynamic lookup given a
    constant that names it. Also the alias form of the channels package. A convention fence."""
    parent, leaf = door.path.rsplit(".", 1)
    last = parent.rsplit(".", 1)[-1]  # "channels" or "tl_mod_channel"
    tail = f"{last}.{leaf}"
    naming = {leaf, tail, door.path, *door.funcs}
    found = [h for h in alias_offences(source) if h.endswith(f".{leaf}")]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if under(a.name, door.path)]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [a.name for a in node.names]  # includes "*"
            if under(module, door.path) or under(module, tail):
                found.append(module)
            elif leaf in names and module.split(".")[-1] == last:
                found.append(f"{module}.{leaf}")
            found += [n for n in names if n in door.funcs]
        elif isinstance(node, ast.Attribute):
            inner = node.value
            if node.attr in door.funcs:
                found.append(node.attr)
            elif node.attr == leaf and (
                (isinstance(inner, ast.Name) and inner.id == last)
                or (isinstance(inner, ast.Attribute) and inner.attr == last)
            ):
                found.append(tail)
        elif isinstance(node, ast.Name) and node.id in door.funcs:
            found.append(node.id)
        elif isinstance(node, ast.Subscript):  # vars(m)['handle_halt'], m.__dict__['handle_halt']
            holder = node.value
            table = (
                isinstance(holder, ast.Call)
                and getattr(holder.func, "id", "") in ("vars", "globals")
            ) or (isinstance(holder, ast.Attribute) and holder.attr == "__dict__")
            if table and fold(node.slice) in naming:
                found.append(str(fold(node.slice)))
        elif isinstance(node, ast.Call):
            func = node.func
            called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
            if called in DYNAMIC:
                args = [*node.args, *(k.value for k in node.keywords)]
                folded = [fold(a) for a in args]
                for a in args:  # a ``fromlist=['stopwork']``
                    if isinstance(a, ast.List | ast.Tuple):
                        folded += [fold(e) for e in a.elts]
                found += [f for f in folded if f is not None and f in naming]
        if isinstance(node, ast.Constant | ast.BinOp | ast.JoinedStr | ast.Call):
            text = fold(node)
            # exact: a docstring that talks about the door is no way in
            if text is not None and (
                text in door.funcs or text == door.path or text.startswith(door.path + ".")
            ):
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


def test_nothing_outside_its_list_reaches_a_sibling_door() -> None:
    """``stopwork``, ``relay`` and ``optout``: only the files of ``DOORS`` may name them."""
    bad = {
        rel: hits
        for path in all_sources()
        if (hits := scan(rel := path.relative_to(ROOT).as_posix(), path.read_text()))
    }
    assert bad == {}


def test_every_allowed_file_of_a_door_exists_and_uses_it() -> None:
    """A stale entry would widen the fence for no reason: each listed file names its door."""
    for door in DOORS:
        for entry in door.allowed:
            target = ROOT / entry
            files = [target] if target.is_file() else sorted(target.rglob("*.py"))
            assert files, entry
            if target.is_file():
                assert door_offences(target.read_text(), door), entry


def test_every_allowed_file_of_the_door_of_receive_exists_and_uses_it() -> None:
    """The same for ``receive``: a listed file that no longer names it is a stale entry."""
    for entry in ALLOWED:
        target = ROOT / entry
        assert target.exists(), entry
        if entry.endswith(".py"):
            assert offences(target.read_text()), entry
        else:
            assert any(offences(p.read_text()) for p in target.rglob("*.py")), entry


def test_a_file_entry_is_exact_and_a_directory_entry_is_a_prefix() -> None:
    assert listed(KIT + "inbox.py", (KIT + "inbox.py",))
    assert not listed(KIT + "inbox.pyc", (KIT + "inbox.py",))
    assert not listed(KIT + "inbox.py.orig.py", (KIT + "inbox.py",))
    assert listed(CORE + "inbound/x.py", (CORE,))
    assert not listed(CORE.rstrip("/") + "_x/y.py", (CORE,))


@pytest.mark.parametrize(
    "snippet,door",
    [
        ("from tl_core.channels.stopwork import handle_halt", 0),
        ("from tl_core.channels.stopwork.confirm import handle_confirm", 0),
        ("import tl_core.channels.stopwork", 0),
        ("from tl_core.channels import stopwork", 0),
        ("from tl_core.channels import stopwork as s", 0),
        ("from ..channels import stopwork", 0),
        ("from ..channels.stopwork import *", 0),
        ("import tl_core.channels\ntl_core.channels.stopwork.handle_halt", 0),
        ("run(handle_decline)", 0),
        ("s.handle_confirm(uow, ctx)", 0),
        ("x = 'tl_core.channels.' + 'stopwork'", 0),
        ("importlib.import_module('tl_core.channels.stopwork')", 0),
        ("getattr(mod, 'handle_halt')", 0),
        ("__import__('tl_core.channels', fromlist=['stopwork'])", 0),
        ("vars(m)['handle_halt']", 0),
        ("import tl_core.channels as c\nc.stopwork.handle_halt", 0),
        ("from tl_core import channels as c\nc.stopwork", 0),
        ("from tl_core.channels.relay import relay", 1),
        ("from tl_core.channels.relay.send import relay", 1),
        ("from tl_core.channels import relay", 1),
        ("from ..channels import relay", 1),
        ("import tl_core.channels as c\nc.relay.relay", 1),
        ("importlib.import_module('tl_core.channels.' + 'relay')", 1),
        ("from tl_mod_channel.optout import apply_opt_out", 2),
        ("from tl_mod_channel import optout", 2),
        ("import tl_mod_channel.optout", 2),
        ("import tl_mod_channel\ntl_mod_channel.optout.apply_opt_in(uow, b, by)", 2),
        ("importlib.import_module('tl_mod_channel.optout')", 2),
        ("apply_opt_out(uow, 'b', 'r', by)", 2),
    ],
)
def test_the_scan_sees_every_way_into_a_sibling_door(snippet: str, door: int) -> None:
    assert door_offences(snippet, DOORS[door]) != [], snippet


def test_the_alias_form_of_the_channels_package_is_seen() -> None:
    """Open row F13: ``import tl_core.channels as c; c.inbound`` names the door of ``receive``."""
    assert alias_offences("import tl_core.channels as c\nc.inbound.receive(env, 'x', r)") != []
    assert alias_offences("from tl_core import channels as ch\nch.inbound") != []
    assert alias_offences("import tl_core.channels as c\nc.load_channels()") == []
    assert alias_offences("import numpy as c\nc.inbound") == []
    assert offences("import tl_core.channels as c\nc.inbound.receive(env, 'x', r)") != []


@pytest.mark.parametrize(
    "snippet",
    [
        "from tl_core.channels import load_channels",
        "from tl_core.channels.notify.send import NoticeEnv",
        "from tl_core.integration.stopwork import x",
        "from .relay import something",  # a sibling named relay in a package with no channels
        "from tl_core.threads.relay import x",
        "x = 'the relay is off'",
        '"""Uses tl_core.channels.relay to choose the people."""',
        "from tl_mod_other.optout import apply_opt_out_x",
        "getattr(obj, 'name')",
    ],
)
def test_a_near_miss_is_not_a_sibling_door_offence(snippet: str) -> None:
    for door in DOORS:
        assert door_offences(snippet, door) == [], snippet


@pytest.mark.parametrize(
    "source,where",
    [
        ("from tl_core.channels.stopwork import handle_halt", "packages/tl-api/src/tl_api/x.py"),
        ("from tl_core.channels.relay import relay", "packages/tl-web/src/tl_web/x.py"),
        ("from tl_mod_channel.optout import apply_opt_out", "packages/tl-cli/src/tl_cli/x.py"),
        ("from tl_core.channels.stopwork import handle_halt", "dev/demos/x.py"),
        # tl-testkit is no longer open to the sibling doors: only the listed files
        ("from tl_core.channels.stopwork import handle_halt", KIT + "fake_sms.py"),
        ("from tl_mod_channel.optout import apply_opt_out", KIT + "relay_world.py"),
        # the door of receive is four testkit files, not the package
        ("from tl_core.channels.inbound import receive", KIT + "notify_world.py"),
        ("from tl_core.channels.inbound import receive", KIT + "relay_world.py"),
        ("from tl_core.channels.inbound import receive", KIT + "fake_sms.py"),
        ("from tl_core.channels.inbound import receive", "packages/tl-testkit/src/tl_testkit/x.py"),
        ("adapter.parse_inbound(request)", KIT + "inbox.py.orig.py"),
        ("from tl_core.channels.relay import relay", MODULE + "handlers/consent.py"),
        ("import tl_core.channels as c\nc.stopwork", "packages/tl-mcp/src/tl_mcp/x.py"),
        ("from tl_core.channels.inbound import receive", "packages/tl-web/src/tl_web/x.py"),
    ],
)
def test_the_scan_flags_a_file_outside_the_list(source: str, where: str) -> None:
    assert scan(where, source) != [], where


@pytest.mark.parametrize(
    "source,where",
    [
        ("from tl_core.channels.stopwork import handle_halt", CORE + "inbound/x.py"),
        ("from tl_core.channels.stopwork import handle_halt", KIT + "inbox.py"),
        ("from tl_core.channels.relay import relay", MODULE + "handlers/relay.py"),
        ("from tl_mod_channel.optout import apply_opt_out", MODULE + "handlers/consent.py"),
        ("from tl_core.channels.inbound import receive", KIT + "inbound_world.py"),
        ("from tl_core.channels.inbound import receive", KIT + "stopwork_world.py"),
        ("adapter.parse_inbound(request)", KIT + "conformance.py"),
    ],
)
def test_the_scan_lets_a_listed_file_through(source: str, where: str) -> None:
    assert scan(where, source) == [], where


def test_a_planted_violation_in_a_tree_is_flagged(tmp_path: Path) -> None:
    """Mutation proof: a file that imports ``handle_halt`` from the stopwork door, put under
    ``packages/tl-api/src``, is what the tree scan reports; the same file in core is not."""
    bad = tmp_path / "packages/tl-api/src/tl_api/planted.py"
    bad.parent.mkdir(parents=True)
    bad.write_text("from tl_core.channels.stopwork import handle_halt\n")
    ok = tmp_path / "packages/tl-core/src/tl_core/channels/planted.py"
    ok.parent.mkdir(parents=True)
    ok.write_text("from tl_core.channels.stopwork import handle_halt\n")
    hits = {
        rel: scan(rel, path.read_text())
        for path in all_sources(tmp_path)
        if (rel := path.relative_to(tmp_path).as_posix())
    }
    assert hits["packages/tl-api/src/tl_api/planted.py"] != []
    assert hits["packages/tl-core/src/tl_core/channels/planted.py"] == []


def test_a_planted_testkit_file_naming_receive_is_flagged(tmp_path: Path) -> None:
    """A testkit file that is not one of the four may not import ``receive``; the four may."""
    for name in ("zz_planted.py", "inbox.py"):
        path = tmp_path / (KIT + name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("from tl_core.channels.inbound import receive\n")
    hits = {
        p.name: scan(p.relative_to(tmp_path).as_posix(), p.read_text())
        for p in all_sources(tmp_path)
    }
    assert hits["zz_planted.py"] != [] and hits["inbox.py"] == []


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
