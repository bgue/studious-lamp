"""dev/release/release_files.py and install.sh on fixtures in tmp_path (P2-REL-T09 round 2).

No build, no network: `uv` is a stub on PATH that records where it ran and with what.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

RELEASE = Path(__file__).resolve().parents[2] / "dev" / "release"
WHEEL = "tl_cli-0.1.0-py3-none-any.whl"
METADATA = "tl_cli-0.1.0.dist-info/METADATA"
RECORD = "tl_cli-0.1.0.dist-info/RECORD"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("release_files", RELEASE / "release_files.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release_files = _load()


def _wheel(directory: Path) -> Path:
    metadata = (
        "Metadata-Version: 2.4\nName: tl-cli\nRequires-Dist: tl-core\nRequires-Dist: Tl_Mod.Qr>=0\n"
        "Requires-Dist: typer>=1\nRequires-Dist: segno[x]; extra == 'labels'\n"
        "Requires-Dist: tl-lake[s3] ; extra == 'labels'\n\nRequires-Dist: tl-api\n"
    )
    path = directory / WHEEL
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("tl_cli/main.py", "x = 1\n")
        zf.writestr(METADATA, metadata)
        zf.writestr(RECORD, f"tl_cli/main.py,sha256=keep,6\n{METADATA},sha256=old,1\n{RECORD},,\n")
    return path


def test_release_files_pins_our_requirements_and_lists_every_wheel(tmp_path: Path) -> None:
    path = _wheel(tmp_path)
    assert release_files.main([str(tmp_path), "0.1.0"]) == 0
    with zipfile.ZipFile(path) as zf:
        metadata = zf.read(METADATA)
        record = zf.read(RECORD).decode()
        assert zf.read("tl_cli/main.py") == b"x = 1\n"
    head, body = metadata.decode().split("\n\n", 1)
    assert head.splitlines()[2:] == [
        "Requires-Dist: tl-core==0.1.0",
        "Requires-Dist: Tl_Mod.Qr==0.1.0",
        "Requires-Dist: typer>=1",
        "Requires-Dist: segno[x]; extra == 'labels'",
        "Requires-Dist: tl-lake[s3]==0.1.0 ; extra == 'labels'",
    ]
    assert body == "Requires-Dist: tl-api\n"  # the description is left alone
    digest = base64.urlsafe_b64encode(hashlib.sha256(metadata).digest()).rstrip(b"=").decode()
    assert record.splitlines() == [
        "tl_cli/main.py,sha256=keep,6",
        f"{METADATA},sha256={digest},{len(metadata)}",
        f"{RECORD},,",
    ]
    listed = (tmp_path / "requirements.txt").read_text("utf-8").splitlines()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert [line for line in listed if not line.startswith("#")] == [
        f"./{WHEEL}  # sha256:{digest}"
    ]
    assert list(tmp_path.glob("*.tmp")) == []


def _sums(folder: Path) -> None:
    names = sorted(p.name for p in folder.iterdir() if p.name != "SHA256SUMS")
    lines = [f"{hashlib.sha256((folder / n).read_bytes()).hexdigest()}  {n}\n" for n in names]
    (folder / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A release folder whose path has a space."""
    release = tmp_path / "a release"
    release.mkdir()
    _wheel(release)
    release_files.main([str(release), "0.1.0"])
    shutil.copy(RELEASE / "install.sh", release / "install.sh")
    _sums(release)
    return release


def _install(
    folder: Path, *args: str, cwd: Path | None = None, **env: str
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    """Run install.sh from another directory; return the result and what the stub uv saw."""
    stub = folder.parent / "stub"
    stub.mkdir(exist_ok=True)
    calls = stub / "calls"
    calls.unlink(missing_ok=True)
    (stub / "uv").write_text(f'#!/bin/sh\npwd > "{calls}"\nprintf "%s\\n" "$@" >> "{calls}"\n')
    (stub / "uv").chmod(0o755)
    result = subprocess.run(
        ["bash", str((folder / "install.sh").relative_to(cwd) if cwd else folder / "install.sh")]
        + list(args),
        cwd=cwd or folder.parent,
        env={**os.environ, "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}", **env},
        capture_output=True,
        text=True,
        check=False,
    )
    return result, calls.read_text("utf-8").splitlines() if calls.exists() else []


COMMAND = [
    "--python", "3.12", "tl-cli", "--with-requirements", "requirements.txt",
    "--with-executables-from", "tl-tui",
]  # fmt: skip


@pytest.mark.parametrize("args", [(), ("--force",)])
def test_install_runs_one_uv_command_in_the_folder(folder: Path, args: tuple[str, ...]) -> None:
    result, calls = _install(folder, *args)
    assert result.returncode == 0, result.stderr
    assert calls == [str(folder), "tool", "install", *args, *COMMAND]
    assert f"uv tool install {' '.join([*args, *COMMAND])}\n" in result.stdout


@pytest.mark.parametrize("args", [("--index", "x"), ("--force", "x"), ("tl-core",)])
def test_install_takes_no_other_argument(folder: Path, args: tuple[str, ...]) -> None:
    result, calls = _install(folder, *args)
    assert (result.returncode, calls) == (2, [])


def _refused(folder: Path, why: str) -> None:
    result, calls = _install(folder)
    assert result.returncode == 1
    lines = result.stderr.strip().splitlines()
    assert lines[-1].startswith(f"install: {why}"), result.stderr
    assert lines[-1].endswith("nothing was installed")
    assert calls == []


MISMATCH = "a file of this folder does not match its sha256"
BAD_LINE = "requirements.txt has a line that is not a wheel of this folder"
NOT_THE_WHEELS = "requirements.txt does not list exactly the wheels of this folder"
NOT_SUMMED = "SHA256SUMS does not cover"


def _tamper(wheel: Path) -> None:
    with zipfile.ZipFile(wheel, "a") as zf:
        zf.writestr("tl_cli/evil.py", "x = 1\n")


def _add_line(folder: Path, text: str) -> None:
    with (folder / "requirements.txt").open("ab") as handle:
        handle.write(text.encode("utf-8"))
    _sums(folder)  # the sums agree: only the reading of the list can stop it


def test_a_changed_wheel_is_refused(folder: Path) -> None:
    _tamper(folder / WHEEL)
    _refused(folder, MISMATCH)


def test_a_changed_requirements_file_is_refused(folder: Path) -> None:
    with (folder / "requirements.txt").open("a", encoding="utf-8") as handle:
        handle.write("# added later\n")
    _refused(folder, MISMATCH)


def test_a_wheel_that_only_the_sums_file_vouches_for_is_refused(folder: Path) -> None:
    _tamper(folder / WHEEL)
    _sums(folder)  # the requirements file still has the old hash
    _refused(folder, MISMATCH)


@pytest.mark.parametrize(
    "line",
    [
        "tl-core\n",
        "tl-core==0.1.0\n",
        "\n",
        "--extra-index-url https://example.invalid/simple\n",
        "./tl_cli-0.1.0-py3-none-any.whl\n",
        f"./other-1.0-py3-none-any.whl  # sha256:{'0' * 64}\n",
        f"./tl_x/../../tl_x-1-py3-none-any.whl  # sha256:{'0' * 64}\n",
        f"./tl_cli-0.1.0-py3-none-any.whl  # sha256:{'0' * 63}\n",
        "# a comment\rtl-core\n",
        "# a comment\u2028tl-core\n",
        "# a comment \\\n",
    ],
)
def test_any_other_line_of_the_list_is_refused(folder: Path, line: str) -> None:
    _add_line(folder, line)
    _refused(folder, BAD_LINE)


def test_a_wheel_the_list_does_not_name_is_refused(folder: Path) -> None:
    shutil.copy(folder / WHEEL, folder / "tl_extra-0.1.0-py3-none-any.whl")
    _sums(folder)
    _refused(folder, NOT_THE_WHEELS)


def test_a_line_listed_twice_does_not_hide_a_missing_one(folder: Path) -> None:
    listed = (folder / "requirements.txt").read_text("utf-8").splitlines(keepends=True)[-1]
    shutil.copy(folder / WHEEL, folder / "tl_extra-0.1.0-py3-none-any.whl")
    _add_line(folder, listed)  # two lines, two wheels
    _refused(folder, NOT_THE_WHEELS)


def test_a_listed_wheel_that_is_not_there_is_refused(folder: Path) -> None:
    _add_line(folder, f"./tl_gone-0.1.0-py3-none-any.whl  # sha256:{'0' * 64}\n")
    _refused(folder, NOT_THE_WHEELS)


def test_a_list_without_a_wheel_line_is_refused(folder: Path) -> None:
    (folder / "requirements.txt").write_text("# nothing\n", encoding="utf-8")
    _sums(folder)
    _refused(folder, NOT_THE_WHEELS)


@pytest.mark.parametrize("dropped", ["requirements.txt", WHEEL])
def test_a_sums_file_that_leaves_out_a_file_is_refused(folder: Path, dropped: str) -> None:
    sums = folder / "SHA256SUMS"
    lines = sums.read_text("utf-8").splitlines(keepends=True)
    kept = [line for line in lines if not line.endswith(f"  {dropped}\n")]
    # a line sha256sum only warns about covers nothing
    sums.write_text("".join(kept) + f"  {dropped}\n", encoding="utf-8")
    _refused(folder, NOT_SUMMED)


@pytest.mark.parametrize("name", ["requirements.txt", "SHA256SUMS"])
def test_a_folder_without_the_list_or_the_sums_is_refused(folder: Path, name: str) -> None:
    (folder / name).unlink()
    _refused(folder, "requirements.txt or SHA256SUMS is missing")


def test_install_runs_in_its_own_folder_whatever_cdpath_says(folder: Path) -> None:
    decoy = folder.parent / "elsewhere" / folder.name
    decoy.mkdir(parents=True)
    result, calls = _install(folder, cwd=folder.parent, CDPATH=str(decoy.parent))
    assert result.returncode == 0, result.stderr
    assert calls[0] == str(folder)
