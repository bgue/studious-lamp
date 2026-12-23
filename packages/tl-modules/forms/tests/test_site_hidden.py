"""A project that is hidden from the caller answers as one that does not exist, on the surfaces
that work out a site day or shift (P2-SITEFORMS-S12): ``GET /forms/my`` and
``/forms/distributions``, ``tl form my`` and ``distributions``, and a permit request (the command
and the request form). Every account role holds ``read``
on every project, so to close one the role table is cut (as ``test_my_forms_routes`` does): then
P123, which has a zone of its own and a distribution, is as closed to ``nil`` as P999, where
nothing was ever written."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tl_adapters.db import open_uow
from tl_cli.main import app
from tl_core import confidentiality as cf
from tl_core.auth import module_roles, sessions
from tl_core.auth.errors import ForbiddenError
from tl_core.schema_provider import use_provider
from tl_core.settings.service import set_setting
from tl_mod_forms import bound
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import PASSWORD, World
from tl_testkit.permits.permit_world import shared_provider
from typer.testing import CliRunner

PROJECT, MISSING = "P123", "P999"


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Harness, World, Path]]:
    tmp = tmp_path_factory.mktemp("site-hidden")
    with use_provider(shared_provider()):
        h = Harness.build(tmp)
        world = World(h.target or h.db)
        world.people()
        world.person("nil", ("user",))
        world.template(form_code="daily-prestart")
        world.call(
            "ada",
            "DistributeForm",
            form_code="daily-prestart",
            audience=["account:uma"],
            cadence="daily",
            active_from="2026-01-01",
            heading="Open",
        )
        with open_uow(world.db) as uow:
            set_setting(
                uow,
                key="project.time_zone",
                layer=f"project:{PROJECT}",
                value="America/Vancouver",
                actor="user:ada",
                source="test",
                reason="test",
            )
        yield h, world, tmp
        h.close()


@pytest.fixture(autouse=True)
def no_words(monkeypatch: pytest.MonkeyPatch) -> None:
    """The ``user`` role holds no word, on every project."""
    table = module_roles.load_role_table()
    cut = dataclasses.replace(table, roles={**table.roles, "user": frozenset()})
    monkeypatch.setattr(module_roles, "load_role_table", lambda: cut)


def _named_alike(text: str, project: str) -> str:
    return text.replace(project, "<project>")


@pytest.mark.parametrize("path", ["/forms/my", "/forms/distributions"])
def test_the_routes(site: tuple[Harness, World, Path], path: str) -> None:
    h, _, _ = site
    client = h.client_for(None)
    token = sessions.sign_in(h.backend, username="nil", password=PASSWORD)[1]
    client.headers.update({"Authorization": f"Bearer {token}"})
    hidden, missing = (client.get(path, params={"project": p}) for p in (PROJECT, MISSING))
    assert hidden.status_code == missing.status_code == 403
    assert _named_alike(hidden.text, PROJECT) == _named_alike(missing.text, MISSING)


def _run(site: tuple[Harness, World, Path], project: str, *argv: str) -> tuple[int, str]:
    _, world, tmp = site
    env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(tmp / "session-nil.json")}
    base = ["--db", str(world.db)]
    signed = CliRunner().invoke(
        app, [*base, "login", "nil", "--password-stdin"], env=env, input=PASSWORD
    )
    assert signed.exit_code == 0, signed.output
    got = CliRunner().invoke(
        app, [*base, *argv, "--project", project, "--actor", "user:nil"], env=env
    )
    assert "Traceback" not in got.output
    return got.exit_code, _named_alike(got.output, project)


REQUEST = (
    "permit", "request", "--type", "general", "--area", "A1", "--location", "Pump room",
    "--description", "Weld", "--holder", "Rob", "--from", "2027-01-15", "--until", "2027-01-15",
)  # fmt: skip


@pytest.mark.parametrize(
    "argv", [("form", "my"), ("form", "distributions"), REQUEST], ids=["my", "list", "permit"]
)
def test_the_command_line(site: tuple[Harness, World, Path], argv: tuple[str, ...]) -> None:
    with use_provider(shared_provider()):
        hidden = _run(site, PROJECT, *argv)
        missing = _run(site, MISSING, *argv)
    assert hidden[0] != 0 and hidden == missing
    assert "forbidden" in hidden[1] or "needs the" in hidden[1]


def test_a_permit_raised_through_its_form(site: tuple[Harness, World, Path]) -> None:
    _, world, _ = site
    said: list[str] = []
    for project in (PROJECT, MISSING):
        with use_provider(shared_provider()), open_uow(world.db) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), "user:nil")
            with cf.use_viewer(viewer), pytest.raises(ForbiddenError) as caught:
                bound.raise_record(
                    uow,
                    record_type="permits.Permit",
                    kind="general",
                    answers=[],
                    actor="user:nil",
                    scope=f"project:{project}",
                    source="test",
                    now=datetime(2027, 1, 15, 0, 30, tzinfo=UTC),
                    viewer=viewer,
                )
        said.append(_named_alike(str(caught.value), project))
    assert said[0] == said[1]
