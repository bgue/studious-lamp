"""dev/release/check_wheels.py on fixture wheels in tmp_path (P2-REL-T03).

No real build, no network.
"""

from __future__ import annotations

import hashlib
import importlib.util
import tomllib
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

from tests.pins import pin

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "dev" / "release" / "check_wheels.py"

CORE_YAML = "tl_schema/_data/schema/core/core.yaml"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_wheels", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check_wheels = _load()


def _repo(root: Path, names: tuple[str, ...]) -> Path:
    """A repo-shaped tree: one workspace member per name, packages/<name>/pyproject.toml."""
    root.mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        '[tool.uv.workspace]\nmembers = ["packages/*"]\n', encoding="utf-8"
    )
    for name in names:
        (root / "packages" / name).mkdir(parents=True)
        (root / "packages" / name / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    return root


def _wheel(
    directory: Path,
    dist: str,
    version: str,
    drop: tuple[str, ...] = (),
    extra: dict[str, bytes] | None = None,
    requires: tuple[str, ...] | None = None,
    body: str = "",
) -> None:
    """Write a tiny wheel with the members the real build ships for `dist`.

    `drop` removes members from that set and `extra` adds members to it. `requires` are the
    Requires-Dist lines (by default tl_cli requires the other wheels of `_clean`), `body` the text
    after the METADATA headers. The directory's requirements.txt is written again.
    """
    if requires is None:
        requires = ("tl-schema==0.1.0", "tl-core==0.1.0") if dist == "tl_cli" else ()
    headers = f"Metadata-Version: 2.1\nName: {dist}\nVersion: {version}\n"
    headers += "".join(f"Requires-Dist: {name}\n" for name in requires)
    members: dict[str, bytes] = {
        f"{dist}/__init__.py": b"",
        f"{dist}-{version}.dist-info/METADATA": f"{headers}\n{body}".encode(),
    }
    if dist == "tl_schema":
        members[CORE_YAML] = b"name: core\n"
    if dist == "tl_cli":
        members["tl_cli/main.py"] = b"def main():\n    pass\n"
    for name in drop:
        del members[name]
    members.update(extra or {})
    directory.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(directory / f"{dist}-{version}-py3-none-any.whl", "w") as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    _list(directory)


def _line(wheel: Path) -> str:
    return f"./{wheel.name}  # sha256:{hashlib.sha256(wheel.read_bytes()).hexdigest()}\n"


def _list(directory: Path) -> None:
    """requirements.txt as the release scripts write it: every wheel by file and sha256."""
    lines = "".join(_line(wheel) for wheel in sorted(directory.glob("*.whl")))
    (directory / "requirements.txt").write_text("# the release\n" + lines, encoding="utf-8")
    (directory / "install.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    (directory / "SHA256SUMS").write_text(f"{'0' * 64}  requirements.txt\n", encoding="utf-8")


def _clean(directory: Path) -> None:
    _wheel(directory, "tl_schema", "0.1.0")
    _wheel(directory, "tl_cli", "0.1.0")
    _wheel(directory, "tl_core", "0.1.0")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return _repo(tmp_path / "repo", ("tl-schema", "tl-cli", "tl-core"))


@pytest.fixture
def wheels(tmp_path: Path) -> Path:
    directory = tmp_path / "release-0.1.0"
    _clean(directory)
    return directory


def test_clean_directory_passes(wheels: Path, repo: Path) -> None:
    count, problems = check_wheels.check(wheels, repo)
    assert count == 3
    assert problems == []


def test_forbidden_file_name_is_reported(wheels: Path, repo: Path) -> None:
    _wheel(wheels, "tl_core", "0.1.0", extra={"tl_core/tokens.json": b"{}"})
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [
        "tl_core-0.1.0-py3-none-any.whl: tl_core/tokens.json: secret-like file name"
    ]


def test_forbidden_path_is_reported(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    _wheel(wheels, "tl_core", "0.1.0", extra={"tl_core/dev/data/notes.txt": b"x\n"})
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [
        "tl_core-0.1.0-py3-none-any.whl: tl_core/dev/data/notes.txt: path under dev/data/ or .gate/"
    ]


def test_tl_schema_without_core_yaml_is_reported(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_schema-0.1.0-py3-none-any.whl").unlink()
    _wheel(wheels, "tl_schema", "0.1.0", drop=(CORE_YAML,))
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [f"tl_schema-0.1.0-py3-none-any.whl: missing {CORE_YAML}"]


def test_tl_cli_without_main_is_reported(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_cli-0.1.0-py3-none-any.whl").unlink()
    _wheel(wheels, "tl_cli", "0.1.0", drop=("tl_cli/main.py",))
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["tl_cli-0.1.0-py3-none-any.whl: missing tl_cli/main.py"]


def test_version_mismatch_is_reported(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    _wheel(wheels, "tl_core", "0.2.0")
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [
        "version mismatch: tl_cli-0.1.0-py3-none-any.whl is 0.1.0, "
        "tl_core-0.2.0-py3-none-any.whl is 0.2.0, "
        "tl_schema-0.1.0-py3-none-any.whl is 0.1.0"
    ]


def test_wheel_count_must_match_workspace(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    _list(wheels)
    _, problems = check_wheels.check(wheels, repo)
    assert "tl_cli-0.1.0-py3-none-any.whl: requires tl-core, which has no wheel here" in problems
    problems = [line for line in problems if "requires tl-core" not in line]
    assert problems == ["wheel count: 2 wheels, workspace has 3 members"]


def test_demo_and_password_on_one_line_is_reported(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    _wheel(
        wheels,
        "tl_core",
        "0.1.0",
        extra={"tl_core/defaults.py": b"# Demo Account PASSWORD: demo\n"},
    )
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [
        "tl_core-0.1.0-py3-none-any.whl: tl_core/defaults.py: line mentions demo and password"
    ]


def test_demo_and_password_on_different_lines_is_not_reported(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    text = b"demo accounts are listed in the docs\npassword hashing is argon2\n"
    _wheel(wheels, "tl_core", "0.1.0", extra={"tl_core/defaults.py": text})
    _, problems = check_wheels.check(wheels, repo)
    assert problems == []


def test_cli_prints_ok_and_exits_zero(
    wheels: Path, repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert check_wheels.main([str(wheels), "--repo", str(repo)]) == 0
    assert capsys.readouterr().out == "OK 3 wheels\n"


def test_cli_prints_problems_and_exits_one(
    wheels: Path, repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    _wheel(wheels, "tl_cli", "0.1.0", requires=("tl-schema==0.1.0",))
    assert check_wheels.main([str(wheels), "--repo", str(repo)]) == 1
    assert capsys.readouterr().out == "wheel count: 2 wheels, workspace has 3 members\n"


def test_allowlist_is_exactly_the_documented_dev_seed() -> None:
    # Growing the allowlist fails this test on purpose: a new entry needs a reviewer.
    reason = (
        "dev seed; created only by `tl init --dev`; "
        "the prod server refuses an enabled demo account (P2-REL-S2)"
    )
    expected = {
        (
            "tl_core",
            "tl_core/auth/password.py",
            "Only the documented demo seed passes ``enforce_policy=False``; "
            "the password must still be",
        ): reason,
        (
            "tl_core",
            "tl_core/auth/seed.py",
            "from tl_core.auth.types import DEMO_PASSWORD, DEMO_USERNAME, AccountView",
        ): reason,
        (
            "tl_core",
            "tl_core/auth/seed.py",
            "Idempotent: an existing ``demo`` account is returned untouched "
            "(its password and status stay).",
        ): reason,
        (
            "tl_core",
            "tl_core/auth/seed.py",
            "prepared = pw.prepare_password(DEMO_PASSWORD, enforce_policy=False)",
        ): reason,
        (
            "tl_core",
            "tl_core/auth/types.py",
            'DEMO_PASSWORD = "demo"  # noqa: S105 - documented dev seed, '
            "refused outside dev (see above)",
        ): reason,
    }
    assert check_wheels.DEV_SEED_ALLOWLIST == expected
    assert len(expected) == 5


def test_allowed_dev_seed_line_passes(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    text = (
        b'DEMO_PASSWORD = "demo"  # noqa: S105 - documented dev seed, '
        b"refused outside dev (see above)\n"
    )
    _wheel(wheels, "tl_core", "0.1.0", extra={"tl_core/auth/types.py": text})
    _, problems = check_wheels.check(wheels, repo)
    assert problems == []


def test_dev_seed_line_outside_tl_core_is_reported(wheels: Path, repo: Path) -> None:
    text = b"prepared = pw.prepare_password(DEMO_PASSWORD, enforce_policy=False)\n"
    _wheel(wheels, "tl_cli", "0.1.0", extra={"tl_cli/auth/types.py": text})
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [
        "tl_cli-0.1.0-py3-none-any.whl: tl_cli/auth/types.py: line mentions demo and password"
    ]


def test_new_demo_password_line_in_tl_core_is_reported(wheels: Path, repo: Path) -> None:
    wheels.joinpath("tl_core-0.1.0-py3-none-any.whl").unlink()
    text = b'DEMO_PASSWORD = "demo"  # a second seed line\n'
    _wheel(wheels, "tl_core", "0.1.0", extra={"tl_core/auth/types.py": text})
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [
        "tl_core-0.1.0-py3-none-any.whl: tl_core/auth/types.py: line mentions demo and password"
    ]


def _not_installed(name: str) -> str:
    return (
        f"{name.replace('_', '-')}: not installed by tl-cli or tl-tui "
        f"(no Requires-Dist chain reaches {name}-0.1.0-py3-none-any.whl)"
    )


def _extra_member(wheels: Path, **tl_cli: object) -> None:
    """A fourth member, tl_mod_extra, in the wheel directory; `tl_cli` rebuilds the tl_cli wheel."""
    _wheel(wheels, "tl_mod_extra", "0.1.0")
    if tl_cli:
        _wheel(wheels, "tl_cli", "0.1.0", **tl_cli)  # type: ignore[arg-type]


@pytest.fixture
def repo4(tmp_path: Path) -> Path:
    return _repo(tmp_path / "repo4", ("tl-schema", "tl-cli", "tl-core", "tl-mod-extra"))


def test_a_wheel_no_install_brings_is_reported_by_name(wheels: Path, repo4: Path) -> None:
    _extra_member(wheels)
    _, problems = check_wheels.check(wheels, repo4)
    assert problems == [_not_installed("tl_mod_extra")]


def test_a_wheel_reached_through_another_passes(wheels: Path, repo4: Path) -> None:
    _extra_member(wheels)
    _wheel(wheels, "tl_core", "0.1.0", requires=("Tl_Mod.Extra==0.1.0",))
    _, problems = check_wheels.check(wheels, repo4)
    assert problems == []


def test_a_wheel_reached_from_tl_tui_passes(wheels: Path, tmp_path: Path) -> None:
    repo = _repo(tmp_path / "r", ("tl-schema", "tl-cli", "tl-core", "tl-tui", "tl-mod-extra"))
    _extra_member(wheels)
    _wheel(wheels, "tl_tui", "0.1.0", requires=("tl-mod-extra==0.1.0",))
    _, problems = check_wheels.check(wheels, repo)
    assert problems == []


def test_an_extra_or_a_line_of_the_description_brings_nothing(wheels: Path, repo4: Path) -> None:
    _extra_member(
        wheels,
        requires=("tl-schema==0.1.0", "tl-core==0.1.0", 'tl-mod-extra==0.1.0; extra == "web"'),
        body="Requires-Dist: tl-mod-extra\n",
    )
    _, problems = check_wheels.check(wheels, repo4)
    assert problems == [_not_installed("tl_mod_extra")]


def test_no_wheel_is_excused_from_the_install(
    wheels: Path, repo4: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An entry needs a reason and a reviewer: this pins the list, then shows what an entry does.
    assert check_wheels.NOT_INSTALLED == {}
    _extra_member(wheels)
    monkeypatch.setitem(check_wheels.NOT_INSTALLED, "tl-mod-extra", "a reason")
    _, problems = check_wheels.check(wheels, repo4)
    assert problems == []


def test_every_workspace_member_comes_with_the_install() -> None:
    # The same rule on the pyproject files, so a new package is caught before any wheel is built.
    requires: dict[str, set[str]] = {}
    for member in check_wheels.workspace_members(REPO):
        project = tomllib.loads((member / "pyproject.toml").read_text("utf-8"))["project"]
        requires[project["name"]] = {
            check_wheels.requirement_name(line) for line in project.get("dependencies", [])
        }
    missing = check_wheels.not_installed(requires)
    assert missing == [], (
        f"neither tl-cli nor tl-tui brings {missing}: add each to the dependencies of "
        "packages/tl-cli/pyproject.toml and to [tool.uv.sources] of pyproject.toml"
    )


def test_real_workspace_matches_the_manifest() -> None:
    # The count check derives its expectation from [tool.uv.workspace]; this pins the real repo.
    assert len(check_wheels.workspace_members(REPO)) == pin("workspace_members")


@pytest.mark.parametrize(
    "requirement",
    ["tl-core", "tl-core>=0.1.0", "tl-core==0.1.1", "tl-core==0.1.0,>=0", "Tl_Core",
     'tl-core; extra == "web"', "tl-core==0.1.*"],
)  # fmt: skip
def test_an_own_requirement_without_the_release_version_is_reported(
    wheels: Path, repo: Path, requirement: str
) -> None:
    _wheel(wheels, "tl_schema", "0.1.0", requires=(requirement,))
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [
        f"tl_schema-0.1.0-py3-none-any.whl: requires '{requirement}' without ==0.1.0"
    ]


def test_an_own_requirement_with_an_extra_and_the_version_passes(wheels: Path, repo: Path) -> None:
    _wheel(wheels, "tl_schema", "0.1.0", requires=("tl-core[web]==0.1.0", "httpx>=1"))
    _, problems = check_wheels.check(wheels, repo)
    assert problems == []


def test_an_own_requirement_with_no_wheel_is_reported(wheels: Path, repo: Path) -> None:
    _wheel(wheels, "tl_schema", "0.1.0", requires=('tl-ghost==0.1.0; extra == "x"',))
    _, problems = check_wheels.check(wheels, repo)
    wheel = "tl_schema-0.1.0-py3-none-any.whl"
    assert problems == [f"{wheel}: requires tl-ghost, which has no wheel here"]


def _requirements(wheels: Path) -> list[str]:
    return (wheels / "requirements.txt").read_text("utf-8").splitlines(keepends=True)


def test_a_missing_requirements_file_is_reported(wheels: Path, repo: Path) -> None:
    (wheels / "requirements.txt").unlink()
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["requirements.txt: missing"]


def test_a_wheel_missing_from_the_requirements_file_is_reported(wheels: Path, repo: Path) -> None:
    lines = [line for line in _requirements(wheels) if "tl_core" not in line]
    (wheels / "requirements.txt").write_text("".join(lines), encoding="utf-8")
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["requirements.txt: tl_core-0.1.0-py3-none-any.whl is not listed"]


def test_a_wrong_hash_is_reported(wheels: Path, repo: Path) -> None:
    with zipfile.ZipFile(wheels / "tl_core-0.1.0-py3-none-any.whl", "a") as zf:
        zf.writestr("tl_core/late.py", "x = 1\n")
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["requirements.txt: wrong sha256 for tl_core-0.1.0-py3-none-any.whl"]


@pytest.mark.parametrize(
    "added",
    ["tl-core", "tl-core==0.1.0", "--extra-index-url https://example.invalid/simple",
     "./tl_core-0.1.0-py3-none-any.whl"],
)  # fmt: skip
def test_any_other_line_of_the_requirements_file_is_reported(
    wheels: Path, repo: Path, added: str
) -> None:
    with (wheels / "requirements.txt").open("a", encoding="utf-8") as handle:
        handle.write(added + "\n")
    _, problems = check_wheels.check(wheels, repo)
    assert problems == [f"requirements.txt: not a wheel line: {added}"]


def test_a_listed_file_that_is_not_there_is_reported(wheels: Path, repo: Path) -> None:
    with (wheels / "requirements.txt").open("a", encoding="utf-8") as handle:
        handle.write(f"./tl_gone-0.1.0-py3-none-any.whl  # sha256:{'0' * 64}\n")
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["requirements.txt: tl_gone-0.1.0-py3-none-any.whl is not in the folder"]


def test_a_file_name_version_that_is_not_the_metadata_version_is_reported(
    wheels: Path, repo: Path
) -> None:
    (wheels / "tl_core-0.1.0-py3-none-any.whl").rename(wheels / "tl_core-0.2.0-py3-none-any.whl")
    _list(wheels)
    _, problems = check_wheels.check(wheels, repo)
    wheel = "tl_core-0.2.0-py3-none-any.whl"
    assert problems == [f"{wheel}: the file name says 0.2.0, METADATA says 0.1.0"]


def test_a_repeated_line_of_the_requirements_file_is_reported(wheels: Path, repo: Path) -> None:
    with (wheels / "requirements.txt").open("a", encoding="utf-8") as handle:
        handle.write(_line(wheels / "tl_core-0.1.0-py3-none-any.whl"))
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["requirements.txt: tl_core-0.1.0-py3-none-any.whl is listed twice"]


@pytest.mark.parametrize("content", [None, "", "\n"])
def test_a_missing_or_empty_sums_file_is_reported(
    wheels: Path, repo: Path, content: str | None
) -> None:
    (wheels / "SHA256SUMS").unlink()
    if content is not None:
        (wheels / "SHA256SUMS").write_text(content, encoding="utf-8")
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["SHA256SUMS: missing or empty"]


def test_a_missing_install_script_is_reported(wheels: Path, repo: Path) -> None:
    (wheels / "install.sh").unlink()
    _, problems = check_wheels.check(wheels, repo)
    assert problems == ["install.sh: missing"]
