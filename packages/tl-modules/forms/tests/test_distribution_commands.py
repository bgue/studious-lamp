"""Distribution commands and the audience (P2-SITEFORMS S4; ADR-0080 decision 2)."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError
from tl_adapters.db import open_uow
from tl_core.auth import accounts
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.services.errors import RecordNotFoundError
from tl_core.text import MESSAGE as CLEAN_TEXT_MESSAGE
from tl_mod_forms.audience import MAX_AUDIENCE, resolve_audience
from tl_mod_forms.errors import (
    MSG_ACTIVE_WINDOW,
    MSG_AUDIENCE_GRAMMAR,
    MSG_AUDIENCE_SIZE,
    MSG_AUDIENCE_UNKNOWN,
    MSG_MESSAGE_CHANNEL,
    MSG_NO_PUBLISHED_FORM,
    MSG_PROJECT,
    MSG_UNKNOWN,
    MSG_VERSION_NOT_PUBLISHED,
    FormRuleError,
    FormsScopeError,
    FormStateError,
)
from tl_mod_forms.names import DISTRIBUTION_TABLE
from tl_testkit.forms.forms_world import SCOPE, World, field

TOMORROW = "2026-12-22"
TODAY = "2026-12-21"


def distribute_fields(**more: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "form_code": "daily-prestart",
        "audience": ["account:uma"],
        "cadence": "daily",
        "active_from": TODAY,
        "heading": "Daily pre-start",
    }
    return {**base, **more}


@pytest.fixture
def form(world: World) -> World:
    """A Published general form `daily-prestart` (web only) and `toolbox` (web and message)."""
    world.template(form_code="daily-prestart")
    world.template(
        form_code="toolbox",
        format_version=3,
        channels=["web", "message"],
        fields=[field("topic", "text")],
    )
    return world


def refused(world: World, who: str, name: str, **fields: Any) -> BaseException:
    with pytest.raises(Exception) as caught:
        world.call(who, name, **fields)
    return caught.value


# --- distribute ---------------------------------------------------------------------------------


def test_distribute_issues_a_keyed_record_and_one_event_with_every_field(form: World) -> None:
    made = form.call(
        "ada",
        "DistributeForm",
        **distribute_fields(
            audience=["role:user", "word:forms.submit", "account:uma"],
            cadence="each_shift",
            due_time="06:30",
            active_until=TOMORROW,
            surfaces=["web"],
        ),
    )
    assert made.key == "P123-FDS-0001"
    events = form.events(made.stream_id)
    assert [e["event_type"] for e in events] == ["Record.Created", "Distribution.Issued"]
    issued = events[1]["payload"]
    assert issued == {
        "record_id": made.stream_id,
        "active_from": TODAY,
        "active_until": TOMORROW,
        "audience": ["role:user", "word:forms.submit", "account:uma"],
        "cadence": "each_shift",
        "due_time": "06:30",
        "feed_policy": "none",
        "form_code": "daily-prestart",
        "heading": "Daily pre-start",
        "surfaces": ["web"],
        "version_policy": "latest",
    }
    row = form.rows(f"SELECT * FROM {DISTRIBUTION_TABLE} WHERE id = :i", i=made.stream_id)[0]
    assert (row["form_code"], row["cadence"], row["due_time"]) == (
        "daily-prestart",
        "each_shift",
        "06:30",
    )
    assert row["withdrawn_at"] is None and row["issued_by"] == "user:ada"
    assert form.key(made.stream_id) == "P123-FDS-0001"
    second = form.call("ada", "DistributeForm", **distribute_fields())
    assert second.key == "P123-FDS-0002"


def test_the_audience_is_stored_as_typed_and_never_as_the_people_it_names(form: World) -> None:
    made = form.call("ada", "DistributeForm", **distribute_fields(audience=["role:user"]))
    payload = form.events(made.stream_id)[1]["payload"]
    row = form.rows(f"SELECT audience_json FROM {DISTRIBUTION_TABLE}")[0]
    assert payload["audience"] == ["role:user"]
    assert row["audience_json"] == '["role:user"]'
    assert "uma" not in str(payload) and "uma" not in row["audience_json"]


def test_a_pinned_version_and_the_message_surface(form: World) -> None:
    made = form.call(
        "ada",
        "DistributeForm",
        **distribute_fields(form_code="toolbox", version_policy=1, surfaces=["web", "message"]),
    )
    payload = form.events(made.stream_id)[1]["payload"]
    assert payload["version_policy"] == "1"
    assert payload["surfaces"] == ["web", "message"]


def test_one_refusal_text_for_each_rule(form: World) -> None:
    def text_of(**more: Any) -> tuple[type[BaseException], str]:
        caught = refused(form, "ada", "DistributeForm", **distribute_fields(**more))
        return type(caught), str(caught)

    assert text_of(form_code="no-such-form") == (FormRuleError, MSG_NO_PUBLISHED_FORM)
    assert text_of(version_policy=7) == (FormRuleError, MSG_VERSION_NOT_PUBLISHED)
    assert text_of(surfaces=["web", "message"]) == (FormRuleError, MSG_MESSAGE_CHANNEL)
    assert text_of(audience=["uma"]) == (FormRuleError, MSG_AUDIENCE_GRAMMAR)
    assert text_of(audience=["role:"]) == (FormRuleError, MSG_AUDIENCE_GRAMMAR)
    assert text_of(audience=["group:uma"]) == (FormRuleError, MSG_AUDIENCE_GRAMMAR)
    assert text_of(audience=["role:foreman"]) == (FormRuleError, MSG_AUDIENCE_UNKNOWN)
    assert text_of(audience=["word:forms.nothing"]) == (FormRuleError, MSG_AUDIENCE_UNKNOWN)
    assert text_of(audience=["word:admin"]) == (FormRuleError, MSG_AUDIENCE_UNKNOWN)
    assert text_of(audience=["account:nobody"]) == (FormRuleError, MSG_AUDIENCE_UNKNOWN)
    assert text_of(audience=[]) == (FormRuleError, MSG_AUDIENCE_SIZE)
    assert text_of(active_until="2026-12-20") == (FormRuleError, MSG_ACTIVE_WINDOW)
    assert form.count("cur_forms_distribution") == 0


def test_a_draft_a_bound_form_and_a_retired_form_have_no_published_version(world: World) -> None:
    world.template(publish=False, form_code="drafty")
    made = world.template(form_code="gone")
    world.call("ada", "RetireFormTemplate", template_id=made)
    for code in ("drafty", "gone"):
        caught = refused(world, "ada", "DistributeForm", **distribute_fields(form_code=code))
        assert str(caught) == MSG_NO_PUBLISHED_FORM


def test_an_unknown_and_an_inactive_account_get_the_same_words(form: World) -> None:
    form.person("gone", ("user",))
    with open_uow(form.db) as uow:
        row = uow.conn().execute(
            __import__("sqlalchemy").text(
                "SELECT account_id FROM cur_account WHERE username='gone'"
            )
        )
        account_id = str(row.scalar_one())
        accounts.disable(uow, account_id=account_id, by="user:ada", reason="left")
    inactive = refused(
        form, "ada", "DistributeForm", **distribute_fields(audience=["account:gone"])
    )
    unknown = refused(form, "ada", "DistributeForm", **distribute_fields(audience=["account:zed"]))
    assert str(inactive) == str(unknown) == MSG_AUDIENCE_UNKNOWN


def test_an_agent_account_is_not_an_audience_entry(form: World) -> None:
    form.agent("agent-bot")
    caught = refused(
        form, "ada", "DistributeForm", **distribute_fields(audience=["account:agent-bot"])
    )
    assert str(caught) == MSG_AUDIENCE_UNKNOWN


def test_twenty_entries_pass_and_twenty_one_do_not(form: World) -> None:
    ok = [f"account:uma{n}" for n in range(MAX_AUDIENCE)]
    for n in range(MAX_AUDIENCE):
        form.person(f"uma{n}", ("user",))
    made = form.call("ada", "DistributeForm", **distribute_fields(audience=ok))
    stored = form.events(made.stream_id)[1]["payload"]["audience"]
    assert stored == ok and len(stored) == MAX_AUDIENCE
    form.person("uma20", ("user",))
    caught = refused(
        form, "ada", "DistributeForm", **distribute_fields(audience=[*ok, "account:uma20"])
    )
    assert (type(caught), str(caught)) == (FormRuleError, MSG_AUDIENCE_SIZE)


def test_repeated_entries_count_once(form: World) -> None:
    made = form.call(
        "ada", "DistributeForm", **distribute_fields(audience=["role:user", "role:user"])
    )
    assert form.events(made.stream_id)[1]["payload"]["audience"] == ["role:user"]


def test_a_heading_over_sixty_characters_or_with_a_control_character_is_refused(
    form: World,
) -> None:
    with pytest.raises(ValidationError):
        form.command("ada", "DistributeForm", **distribute_fields(heading="x" * 61))
    with pytest.raises(ValidationError) as caught:
        form.command("ada", "DistributeForm", **distribute_fields(heading="two\nlines"))
    assert CLEAN_TEXT_MESSAGE in str(caught.value)
    form.command("ada", "DistributeForm", **distribute_fields(heading="x" * 60))


def test_the_command_shapes_refuse_a_bad_version_time_surface_and_extra_field(form: World) -> None:
    for bad in (
        {"version_policy": 0},
        {"version_policy": True},
        {"version_policy": "newest"},
        {"due_time": "24:00"},
        {"due_time": "6:30"},
        {"surfaces": []},
        {"surfaces": ["web", "web"]},
        {"surfaces": ["sms"]},
        {"cadence": "weekly"},
        {"form_code": "Bad Code"},
        {"record_id": "01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"},
    ):
        with pytest.raises(ValidationError):
            form.command("ada", "DistributeForm", **distribute_fields(**bad))


def test_only_a_controller_distributes_and_only_in_a_project(form: World) -> None:
    for who in ("uma", "vera", "dora"):
        assert isinstance(
            refused(form, who, "DistributeForm", **distribute_fields()), ForbiddenError
        )
    caught = refused(form, "ada", "DistributeForm", scope="company", **distribute_fields())
    assert (type(caught), str(caught)) == (FormsScopeError, MSG_PROJECT)
    assert form.count("cur_forms_distribution") == 0


# --- withdraw -----------------------------------------------------------------------------------


def test_withdraw_marks_the_row_once(form: World) -> None:
    made = form.call("ada", "DistributeForm", **distribute_fields())
    done = form.call("bea", "WithdrawDistribution", distribution_id=made.stream_id)
    assert [e["event_type"] for e in form.events(made.stream_id)][-1] == "Distribution.Withdrawn"
    withdrawn = form.events(made.stream_id)[-1]["payload"]
    assert withdrawn == {"feed_policy": "none", "record_id": made.stream_id}
    row = form.rows(f"SELECT * FROM {DISTRIBUTION_TABLE}")[0]
    assert row["withdrawn_by"] == "user:bea" and row["withdrawn_at"] is not None
    assert done.version == made.version + 1
    again = refused(form, "ada", "WithdrawDistribution", distribution_id=made.stream_id)
    assert isinstance(again, FormStateError)
    assert "Withdrawn" in str(again)


def test_withdraw_checks_the_version_the_scope_and_the_record(form: World) -> None:
    made = form.call("ada", "DistributeForm", **distribute_fields())
    stale = refused(
        form, "ada", "WithdrawDistribution", distribution_id=made.stream_id, expected_version=9
    )
    assert type(stale).__name__ == "StaleVersionError"
    other_project = refused(
        form, "ada", "WithdrawDistribution", scope="project:P999", distribution_id=made.stream_id
    )
    template = form.template()
    wrong_type = refused(form, "ada", "WithdrawDistribution", distribution_id=template)
    absent = refused(
        form, "ada", "WithdrawDistribution", distribution_id="01J9Z6Q4W3X2Y1V0T9S8R7Q6P2"
    )
    for caught in (other_project, wrong_type, absent):
        assert isinstance(caught, RecordNotFoundError) and str(caught) == MSG_UNKNOWN
    assert isinstance(
        refused(form, "uma", "WithdrawDistribution", distribution_id=made.stream_id),
        ForbiddenError,
    )


# --- resolve_audience ---------------------------------------------------------------------------


def names(world: World, entries: list[str], scope: str = SCOPE, **kw: Any) -> set[str]:
    with open_uow(world.db, readonly=True) as uow:
        return resolve_audience(uow.conn(), entries, scope, **kw)


def test_resolve_audience_for_each_kind_of_entry(world: World) -> None:
    everyone = {"ada", "bea", "uma", "rob", "dora", "vera"}
    assert names(world, ["account:uma"]) == {"uma"}
    assert names(world, ["account:uma", "account:rob"]) == {"uma", "rob"}
    # an admin holds every role; a `user` account role derives the `user` role on every module
    assert names(world, ["role:user"]) == everyone
    assert names(world, ["role:viewer"]) == {"ada", "bea"}
    assert names(world, ["role:superuser"]) == {"ada", "bea"}
    assert names(world, ["word:forms.distribute"]) == {"ada", "bea"}
    assert names(world, ["word:forms.submit"]) == everyone
    assert names(world, ["word:controller"]) == {"ada", "bea"}
    assert names(world, ["role:superuser", "account:uma"]) == {"ada", "bea", "uma"}


def test_resolve_audience_reads_grants_in_the_project_only(world: World) -> None:
    with open_uow(world.db) as uow:
        found = uow.conn().execute(
            __import__("sqlalchemy").text("SELECT account_id FROM cur_account WHERE username='uma'")
        )
        grant_module_role(
            uow,
            GrantModuleRole(
                actor="user:ada",
                source="test",
                scope="company",
                account_id=str(found.scalar_one()),
                project=SCOPE,
                module="forms",
                role="superuser",
                reason="test",
            ),
        )
    assert names(world, ["role:superuser"]) == {"ada", "bea", "uma"}
    assert names(world, ["word:forms.distribute"]) == {"ada", "bea", "uma"}
    assert names(world, ["role:superuser"], "project:P999") == {"ada", "bea"}


def test_resolve_audience_gives_no_one_for_an_unknown_entry_or_a_missing_person(
    world: World,
) -> None:
    assert names(world, ["role:foreman"]) == set()
    assert names(world, ["word:forms.nothing"]) == set()
    assert names(world, ["account:nobody"]) == set()
    assert names(world, ["uma"]) == set()
    assert names(world, []) == set()


def test_resolve_audience_only_narrows_to_the_asked_people(world: World) -> None:
    assert names(world, ["role:user"], only={"uma"}) == {"uma"}
    assert names(world, ["account:rob"], only={"uma"}) == set()
    assert names(world, ["role:user"], only=set()) == set()


def test_resolve_audience_uses_the_account_list_it_is_given(world: World) -> None:
    from tl_core.auth.queries import list_accounts

    with open_uow(world.db, readonly=True) as uow:
        everyone = list_accounts(uow.conn())
        given = [a for a in everyone if a.username == "uma"]
        assert resolve_audience(uow.conn(), ["role:user"], SCOPE, accounts=given) == {"uma"}
        assert resolve_audience(uow.conn(), ["account:rob"], SCOPE, accounts=given) == set()
