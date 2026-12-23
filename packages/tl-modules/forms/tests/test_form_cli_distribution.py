"""``tl form my``, ``distribute`` and ``distributions`` (P2-SITEFORMS T3) on a dev ledger file.

Each read runs signed in as the person it names (``session_viewer`` is the reader, not
``--actor``), so an audience test proves what that person is shown.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from tl_cli.main import app
from tl_core.schema_provider import use_provider
from tl_mod_forms.errors import (
    MSG_AUDIENCE_SIZE,
    MSG_AUDIENCE_UNKNOWN,
    MSG_MESSAGE_CHANNEL,
    MSG_STEP_FORM,
)
from tl_testkit.forms.forms_world import PASSWORD, World
from tl_testkit.permits.permit_world import shared_provider
from typer.testing import CliRunner, Result

PROJECT = "P123"
TODAY = datetime.now(ZoneInfo("America/Toronto")).date().isoformat()  # the site's day


class Cli:
    def __init__(self, world: World, tmp: Path) -> None:
        self.world = world
        self.tmp = tmp

    def run(self, *argv: str, who: str = "ada") -> Result:
        """``tl form ...`` as ``who``: signed in as them, with ``--actor`` naming them too."""
        env = {"TL_ENV": "dev", "TL_SESSION_FILE": str(self.tmp / f"session-{who}.json")}
        who_actor = who if who.startswith("agent:") else f"user:{who}"
        if not who.startswith("agent:"):  # an agent with no account holds no words
            signed = CliRunner().invoke(
                app,
                ["--db", str(self.world.db), "login", who, "--password-stdin"],
                env=env,
                input=PASSWORD,
            )
            assert signed.exit_code == 0, signed.output
        result = CliRunner().invoke(
            app,
            ["--db", str(self.world.db), "form", *argv, "--actor", who_actor],
            env=env,
        )
        assert "Traceback" not in result.output
        return result

    def distribute(
        self,
        *more: str,
        who: str = "ada",
        form: str = "daily-prestart",
        audience: tuple[str, ...] = ("account:uma",),
        heading: str = "Daily pre-start",
    ) -> Result:
        argv = ["distribute", form, "--project", PROJECT, "--cadence", "daily"]
        argv += ["--from", TODAY, "--heading", heading]
        for entry in audience:
            argv += ["--to", entry]
        return self.run(*argv, *more, who=who)


@pytest.fixture
def cli(world: World, tmp_path: Path) -> Cli:
    """A published web-only template ``daily-prestart`` and a Cli on the world's ledger."""
    world.template(form_code="daily-prestart")
    return Cli(world, tmp_path)


# --- my ---------------------------------------------------------------------------------------


def test_my_shows_the_distribution_to_its_audience_member_only(cli: Cli) -> None:
    done = cli.distribute()
    assert done.exit_code == 0, done.output
    assert done.stdout.startswith("distributed P123-FDS-0001")

    shown = cli.run("my", "--project", PROJECT, who="uma")
    assert shown.exit_code == 0, shown.output
    lines = shown.stdout.splitlines()
    assert lines[0] == "my forms: 1"
    assert "Daily pre-start" in lines[1] and "/web/forms/t/" in lines[1]

    not_asked = cli.run("my", "--project", PROJECT, who="rob")
    assert not_asked.stdout.splitlines()[0] == "my forms: 0"


def test_my_refuses_a_reader_without_forms_view(cli: Cli) -> None:
    refused = cli.run("my", "--project", PROJECT, who="agent:bot")
    assert refused.exit_code != 0
    # an agent has no sign-in, so a server turns it away before the word is asked
    on_server = str(cli.world.db).startswith("postgresql")
    assert ("not signed in" if on_server else "forbidden") in refused.output


# --- distribute -------------------------------------------------------------------------------


def test_a_second_distribution_gets_a_second_key(cli: Cli) -> None:
    assert cli.distribute().stdout.startswith("distributed P123-FDS-0001")
    second = cli.distribute()
    assert second.exit_code == 0, second.output
    assert second.stdout.startswith("distributed P123-FDS-0002")


def test_an_unknown_audience_entry_is_the_commands_refusal(cli: Cli) -> None:
    done = cli.distribute(audience=("account:nobody-here",))
    assert done.exit_code != 0
    assert MSG_AUDIENCE_UNKNOWN in done.output


@pytest.mark.parametrize(
    ("label", "kwargs", "more"),
    [
        ("21 audience entries", {"audience": tuple(f"account:p{i:02d}" for i in range(21))}, ()),
        ("a heading over 60", {"heading": "h" * 61}, ()),
        ("a weekly cadence", {}, ("--cadence", "weekly")),
        ("version 0", {}, ("--version", "0")),
    ],
)
def test_a_refused_model_is_a_usage_error_with_no_traceback(
    cli: Cli, label: str, kwargs: dict[str, object], more: tuple[str, ...]
) -> None:
    done = cli.distribute(*more, **kwargs)  # type: ignore[arg-type]
    assert done.exit_code != 0, f"{label}: {done.output}"
    assert "Traceback" not in done.output
    if label == "21 audience entries":
        assert MSG_AUDIENCE_SIZE in done.output
    else:
        assert done.exit_code == 2, f"{label}: {done.output}"


def test_a_person_without_forms_distribute_is_refused(cli: Cli) -> None:
    refused = cli.distribute(who="uma")
    assert refused.exit_code != 0
    assert "forbidden" in refused.output


def test_message_on_a_web_only_template_is_the_commands_refusal(cli: Cli) -> None:
    done = cli.distribute("--surface", "message")
    assert done.exit_code != 0
    assert MSG_MESSAGE_CHANNEL in done.output


# --- distributions ----------------------------------------------------------------------------


def _key_id(world: World, key: str) -> str:
    return str(world.scalar("SELECT id FROM cur_core_record WHERE key = :k", k=key))


def test_distributions_lists_live_ones_and_withdrawn_ones_under_inactive(cli: Cli) -> None:
    assert cli.distribute().exit_code == 0
    assert cli.distribute(heading="Retired one").exit_code == 0
    withdrawn = _key_id(cli.world, "P123-FDS-0002")
    cli.world.call("ada", "WithdrawDistribution", distribution_id=withdrawn)

    active = cli.run("distributions", "--project", PROJECT, "--active")
    assert active.exit_code == 0, active.output
    assert active.stdout.splitlines()[0] == "form distributions: 1"
    assert "P123-FDS-0001" in active.stdout and "P123-FDS-0002" not in active.stdout

    inactive = cli.run("distributions", "--project", PROJECT, "--inactive")
    assert inactive.stdout.splitlines()[0] == "form distributions: 1"
    assert "P123-FDS-0002  Withdrawn" in inactive.stdout


def test_distributions_refuses_both_active_and_inactive(cli: Cli) -> None:
    both = cli.run("distributions", "--project", PROJECT, "--active", "--inactive")
    assert both.exit_code == 2
    assert "Traceback" not in both.output


def test_distributing_a_stage_form_shows_the_text(cli: Cli) -> None:
    cli.world.template(form_code="ptw-sign-on")
    with use_provider(shared_provider()):
        done = cli.distribute(form="ptw-sign-on")
    assert done.exit_code != 0, done.output
    assert MSG_STEP_FORM in done.output
