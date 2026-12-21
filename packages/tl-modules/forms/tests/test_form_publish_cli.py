"""``tl form publish`` carries the ``form_code`` of a template file through the real commands
(P2-RT1 S7), so a route step that names the code finds the template."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from tl_cli.main import app
from tl_testkit.forms.forms_world import PASSWORD, World, field
from typer.testing import CliRunner

FIXTURE = (
    Path(__file__).resolve().parents[4]
    / "schema"
    / "fixtures"
    / "forms"
    / "templates"
    / "concrete-pour-record.yaml"
)


def _publish(world: World, tmp: Path, path: Path) -> str:
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp / "session.json")}
    if str(world.db).startswith("postgresql"):
        signed = CliRunner().invoke(
            app,
            ["--db", str(world.db), "login", "ada", "--password-stdin"],
            env=env,
            input=PASSWORD,
        )
        assert signed.exit_code == 0, signed.output
    done = CliRunner().invoke(
        app, ["--db", str(world.db), "form", "publish", str(path), "--actor", "user:ada"], env=env
    )
    assert done.exit_code == 0, done.output
    return done.output


def test_the_fixture_file_publishes_with_its_code(world: World, tmp_path: Path) -> None:
    out = _publish(world, tmp_path, FIXTURE)
    assert out.startswith("published TPL-0001 v1")
    row = world.rows("SELECT form_code, template_version, content_hash FROM cur_forms_template")[0]
    assert row["form_code"] == "concrete-pour-record" and row["template_version"] == 1
    assert row["content_hash"] is not None


def test_a_file_with_no_code_publishes_with_none_and_a_taken_code_is_refused(
    world: World, tmp_path: Path
) -> None:
    body = yaml.safe_load(FIXTURE.read_text())
    del body["form_code"]
    plain = tmp_path / "plain.yaml"
    plain.write_text(yaml.safe_dump(body))
    _publish(world, tmp_path, plain)
    assert world.rows("SELECT form_code FROM cur_forms_template")[0]["form_code"] is None
    _publish(world, tmp_path, FIXTURE)
    again = tmp_path / "again.yaml"
    again.write_text(FIXTURE.read_text())
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp_path / "session.json")}
    refused = CliRunner().invoke(
        app,
        ["--db", str(world.db), "form", "publish", str(again), "--actor", "user:ada"],
        env=env,
    )
    assert refused.exit_code != 0 and "another template" in refused.output
    assert world.count("cur_forms_template") == 2


def _format_3_file(tmp: Path, name: str, *, keys: bool) -> Path:
    """A format 3 template file; ``keys`` adds ``numbering_code`` and two channels (D28)."""
    body: dict[str, object] = {
        "title": "Toolbox talk",
        "format_version": 3,
        "fields": [field("topic")],
    }
    if keys:
        body["numbering_code"] = "PSC"
        body["channels"] = ["web", "message"]
    path = tmp / name
    path.write_text(yaml.safe_dump(body))
    return path


def _as_list(value: object) -> list[str]:
    return json.loads(value) if isinstance(value, str) else list(value)  # type: ignore[call-overload]


def test_a_format_3_file_keeps_its_numbering_code_and_channels(
    world: World, tmp_path: Path
) -> None:
    _publish(world, tmp_path, _format_3_file(tmp_path, "kept.yaml", keys=True))
    row = world.rows("SELECT numbering_code, channels_json FROM cur_forms_template")[0]
    assert row["numbering_code"] == "PSC"
    assert _as_list(row["channels_json"]) == ["web", "message"]


def test_a_format_3_file_without_the_keys_publishes_web_only_with_no_code(
    world: World, tmp_path: Path
) -> None:
    _publish(world, tmp_path, _format_3_file(tmp_path, "plain3.yaml", keys=False))
    row = world.rows("SELECT numbering_code, channels_json FROM cur_forms_template")[0]
    assert row["numbering_code"] is None
    assert _as_list(row["channels_json"]) == ["web"]
