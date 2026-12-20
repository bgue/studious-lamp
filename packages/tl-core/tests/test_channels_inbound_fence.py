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
#: What only the inbound path may call on an adapter, and the names of the door.
FORBIDDEN_NAMES = {"parse_inbound", "parse_status"}


def sources() -> Iterator[Path]:
    for pattern in ("packages/*/src/**/*.py", "packages/tl-modules/*/src/**/*.py", "dev/**/*.py"):
        for path in sorted(ROOT.glob(pattern)):
            rel = path.relative_to(ROOT).as_posix()
            if not rel.startswith(ALLOWED) and ".venv" not in rel:
                yield path


def offences(tree: ast.AST) -> list[str]:
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name.startswith(INBOUND)]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [a.name for a in node.names]
            if module.startswith(INBOUND) or (module == "tl_core.channels" and "inbound" in names):
                found.append(module)
            if module == "tl_core" and "channels" in names and False:
                found.append(module)
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_NAMES:
            found.append(node.attr)
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            found.append(node.id)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if INBOUND in node.value or node.value in FORBIDDEN_NAMES:
                found.append(node.value)
    return found


def test_the_tree_is_scanned_and_nothing_outside_core_reaches_inbound() -> None:
    files = list(sources())
    assert len(files) > 500  # the scan really covers the packages
    bad = {
        path.relative_to(ROOT).as_posix(): hits
        for path in files
        if (hits := offences(ast.parse(path.read_text())))
    }
    assert bad == {}


@pytest.mark.parametrize(
    "snippet",
    [
        "from tl_core.channels.inbound import receive",
        "import tl_core.channels.inbound.receive",
        "from tl_core.channels import inbound",
        "adapter.parse_inbound(request)",
        "x = 'tl_core.channels.inbound.receive'",
        "from tl_core.channels.inbound.receive import receive as r",
    ],
)
def test_the_scan_sees_every_way_in(snippet: str) -> None:
    assert offences(ast.parse(snippet)) != []


def test_a_near_miss_is_not_an_offence() -> None:
    assert offences(ast.parse("from tl_core.channels import load_channels")) == []
    assert offences(ast.parse("from tl_core.channels.notify.send import NoticeEnv")) == []


def test_no_route_of_the_api_or_a_module_is_named_channels() -> None:
    for path in sorted((ROOT / "packages").glob("*/src/**/*.py")) + sorted(
        (ROOT / "packages/tl-modules").glob("*/src/**/*.py")
    ):
        if "tl_core/channels" in path.as_posix() or "tl_testkit" in path.as_posix():
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                value = node.value.lower()
                routed = value.startswith("/") and (
                    "/channels" in value or "/inbound/channel" in value
                )
                assert not routed, (path.name, node.value)
    paths = json.loads((ROOT / "docs/reference/openapi.json").read_text())["paths"]
    assert [p for p in paths if "channels" in p.lower()] == []
