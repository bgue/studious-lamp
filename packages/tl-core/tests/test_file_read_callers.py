"""The pinned set of readers of stored file bytes (P2-VP2-T19, ADR-0033 decision 7, S9).

``FileService.open_file`` and ``FileService.presign_download`` are the only two doors to stored
bytes. Every caller outside ``service.py`` must be on ``PINNED`` with a class: ``person`` (a
signed-in person's own download or CLI act, or the redemption of a signed URL that person was
issued, read again under that person's own access) or ``job`` (an in-company job reading the
company's own file). A new reader fails the first test until someone classes it; the second test
pins the outbound paths that must never import the file layer at all.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
READ_METHODS = frozenset({"open_file", "presign_download"})

PINNED: dict[tuple[str, str], str] = {
    ("packages/tl-api/src/tl_api/routes/files.py", "open_file"): "person",
    # P2-MOD2 S4: the viewer bytes route reads as the issuing person's viewer (class filter and the
    # models.view word re-checked at redemption), for the company's own viewer origin
    ("packages/tl-api/src/tl_api/routes/viewer_bytes.py", "open_file"): "person",
    ("packages/tl-cli/src/tl_cli/file.py", "open_file"): "person",
    ("packages/tl-tui/src/tl_tui/embedded.py", "open_file"): "person",
    ("packages/tl-modules/documents/src/tl_mod_documents/derivation/store.py", "open_file"): "job",
    ("packages/tl-modules/legacy/src/tl_mod_legacy/store.py", "open_file"): "job",
    ("packages/tl-modules/schedule/src/tl_mod_schedule/store.py", "open_file"): "job",
}

PENDING_PINNED: dict[tuple[str, str], str] = {
    ("packages/tl-core/src/tl_core/files/photo_attach.py", "open"): "person",
    # P2-MOD3 S2: snapshot attach opens the held upload as the signed-in person who filed the
    # command (by_module: same account and same project, kind snapshot), then re-encodes it
    ("packages/tl-modules/models/src/tl_mod_models/snapshot_attach.py", "open"): "person",
    # P2-SITEFORMS S9: the signature claim opens the held PNG as the submitter (PendingUploads.find
    # by actor and project: another account's, another project's and expired ids answer None),
    # sniffs it and copies it into a file of the submission, then releases the held row
    ("packages/tl-modules/forms/src/tl_mod_forms/signature_claim.py", "open"): "person",
}

PENDING_OWNER = "packages/tl-core/src/tl_core/files/uploads.py"
PENDING_WEB_ROUTE = "packages/tl-web/src/tl_web/uploads.py"

OUTBOUND_NO_FILES = (
    "packages/tl-core/src/tl_core/integration/executors/webhook.py",
    "packages/tl-modules/qr/src/tl_mod_qr/routes.py",
    "packages/tl-cli/src/tl_cli/awp_export.py",
    "packages/tl-cli/src/tl_cli/schema_export.py",
)
FILE_LAYER_MODULES = ("tl_core.files", "tl_adapters.objectstore")


def _source_files() -> list[Path]:
    roots = [*REPO.glob("packages/*/src"), *REPO.glob("packages/tl-modules/*/src")]
    owner = REPO / "packages/tl-core/src/tl_core/files/service.py"
    found: list[Path] = []
    for root in roots:
        found.extend(p for p in root.rglob("*.py") if p != owner)
    return sorted(found)


def _readers() -> set[tuple[str, str]]:
    seen: set[tuple[str, str]] = set()
    for path in _source_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr in READ_METHODS:
                seen.add((path.relative_to(REPO).as_posix(), node.func.attr))
    return seen


def _imports(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_only_pinned_callers_read_stored_file_bytes() -> None:
    found = _readers()
    assert found == set(PINNED), (
        "a new reader of stored files: classify it person or job; a path that sends a file "
        "outside the company needs the metadata-free copy first (ADR-0033 decision 7)\n"
        f"unpinned: {sorted(found - set(PINNED))}\n"
        f"pinned but gone: {sorted(set(PINNED) - found)}"
    )
    assert set(PINNED.values()) <= {"person", "job"}


def test_outbound_paths_do_not_import_the_file_layer() -> None:
    for rel in OUTBOUND_NO_FILES:
        path = REPO / rel
        assert path.is_file(), f"outbound path is missing, update the audit: {rel}"
        hits = sorted(
            name
            for name in _imports(path)
            if any(name == m or name.startswith(m + ".") for m in FILE_LAYER_MODULES)
        )
        assert not hits, (
            f"{rel} imports the file layer {hits}: a path that sends files out needs the "
            "metadata-free copy first (ADR-0033 decision 7)"
        )


def _imports_pending(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.ImportFrom) and node.module == "tl_core.files.uploads":
            if any(alias.name == "PendingUploads" for alias in node.names):
                return True
    return False


def _pending_openers() -> set[tuple[str, str]]:
    seen: set[tuple[str, str]] = set()
    for path in _source_files():
        rel = path.relative_to(REPO).as_posix()
        if rel == PENDING_OWNER or not _imports_pending(path):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "open"
            ):
                seen.add((rel, "open"))
    return seen


def test_only_pinned_callers_open_held_uploads() -> None:
    found = _pending_openers()
    assert found == set(PENDING_PINNED), (
        "a new reader of held uploads: classify it, or keep the bytes out of the route "
        "(P2-VP2-T24, ADR-0033 decision 7)\n"
        f"unpinned: {sorted(found - set(PENDING_PINNED))}\n"
        f"pinned but gone: {sorted(set(PENDING_PINNED) - found)}"
    )
    assert set(PENDING_PINNED.values()) <= {"person", "job"}


def test_the_upload_route_never_opens_held_bytes() -> None:
    path = REPO / PENDING_WEB_ROUTE
    assert _imports_pending(path), (
        f"{PENDING_WEB_ROUTE} no longer imports PendingUploads: update the audit"
    )
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    stores = {
        ast.unparse(node.args[0])
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "PendingUploads"
        and node.args
    }
    opens: list[int] = []
    store_gets: list[int] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr == "open":
            opens.append(node.lineno)
        elif node.func.attr == "get":
            receiver = ast.unparse(node.func.value)
            if receiver in stores or "store" in receiver:
                store_gets.append(node.lineno)
    assert not opens and not store_gets, (
        f"{PENDING_WEB_ROUTE} reads held bytes: .open() at lines {opens}, store .get() at "
        f"lines {store_gets}; the upload route only receives and finds (P2-VP2-T24)"
    )
