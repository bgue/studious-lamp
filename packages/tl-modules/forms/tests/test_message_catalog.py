"""The forms side of a fill by message (P2-SITEFORMS-S6; ADR-0037 d2, design 5.2 to 5.4).

``listing`` is the person's own message-capable rows, at most five; ``open_form`` and ``reload``
read the template again as the viewer and check it in full; a form that cannot be answered by
message is the link, a form the person does not hold is nothing, and the two look alike for a
stranger."""

from __future__ import annotations

from typing import Any

from tl_adapters.db import open_uow  # noqa: E402
from tl_core.channels.formfill.catalog import ListedForm, OpenedForm, Refused  # noqa: E402
from tl_core.channels.notify.send import binding as bound_of  # noqa: E402
from tl_mod_forms import message_catalog  # noqa: E402
from tl_mod_forms.commands import SaveFormDraft  # noqa: E402
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    FillField,
    chat,
    clock,
    db,
    fill_field,
    form_fields,
    sms,
)
from tl_testkit.forms.forms_world import field  # noqa: E402

__all__ = ["chat", "clock", "db", "fill_field", "sms"]


def call(f: FillField, name: str, *args: Any, who: str = "uma") -> Any:
    catalog = message_catalog.catalog()
    with open_uow(f.lab.db, readonly=True) as uow:
        found = bound_of(uow.conn(), f.binding(who))
        assert found is not None
        return getattr(catalog, name)(uow.conn(), found, *args)


def listing(f: FillField, who: str = "uma") -> list[ListedForm]:
    return call(f, "listing", f.lab.clock.now, who=who)


def open_form(f: FillField, code: str, key: str | None = None, who: str = "uma") -> Any:
    return call(f, "open_form", code, key, f.lab.clock.now, who=who)


def test_the_list_is_the_persons_own_message_forms_by_code_key_and_time(
    fill_field: FillField,
) -> None:
    fill_field.template()
    key = fill_field.distribute(due_time="06:30")
    assert listing(fill_field) == [ListedForm("daily-prestart", key, "06:30")]
    assert listing(fill_field, "rob") == listing(fill_field)  # both are in the audience
    assert listing(fill_field, "pam") == []  # a person outside it sees nothing of it


def test_a_web_only_distribution_and_a_form_for_someone_else_are_not_listed(
    fill_field: FillField,
) -> None:
    fill_field.template("web-form", channels=["web"])
    fill_field.distribute("web-form", surfaces=["web"])
    fill_field.template("rob-form")
    fill_field.distribute("rob-form", audience=["account:rob"])
    assert listing(fill_field) == []
    assert [x.code for x in listing(fill_field, "rob")] == ["rob-form"]


def test_the_list_stops_at_five(fill_field: FillField) -> None:
    for n in range(8):
        fill_field.template(f"form-{n}")
        fill_field.distribute(f"form-{n}")
    assert len(listing(fill_field)) == 5


def test_an_open_form_carries_the_pin_the_questions_and_the_web_path(
    fill_field: FillField,
) -> None:
    template = fill_field.ready()
    opened = open_form(fill_field, "daily-prestart")
    assert isinstance(opened, OpenedForm)
    assert opened.pin["template_id"] == template and opened.pin["fmt"] in (1, 2, 3)
    assert opened.pin["scope"] == "project:P123" and opened.target == {}
    assert opened.web_path == f"/web/forms/t/{template}?project=P123"
    assert [x["id"] for x in opened.fields] == [x["id"] for x in form_fields()]
    again = call(fill_field, "reload", opened.pin, fill_field.lab.clock.now)
    assert again == opened


def test_a_form_the_person_does_not_hold_and_one_that_does_not_exist_are_the_same_answer(
    fill_field: FillField,
) -> None:
    fill_field.template()
    fill_field.distribute(audience=["account:rob"])
    assert open_form(fill_field, "daily-prestart") == Refused("none")
    assert open_form(fill_field, "no-such-form") == Refused("none")
    assert isinstance(open_form(fill_field, "daily-prestart", who="rob"), OpenedForm)


def test_a_record_key_and_a_web_only_template_answer_the_link(fill_field: FillField) -> None:
    template = fill_field.ready()
    fill_field.template("web-form", channels=["web"])
    fill_field.distribute("web-form", surfaces=["web"])
    keyed = open_form(fill_field, "daily-prestart", "PRM-0001")
    assert keyed == Refused("link", f"/web/forms/t/{template}?project=P123")
    web = open_form(fill_field, "web-form")
    assert isinstance(web, Refused) and web.kind == "link" and "/web/forms/t/" in str(web.web_path)


def test_a_template_with_a_required_signature_is_never_opened_or_reloaded(
    fill_field: FillField,
) -> None:
    sign = fill_field.template(
        "sign-off", fields=[field("topic"), field("sig", "signature")], channels=["web"]
    )
    fill_field.distribute("sign-off", surfaces=["web"])
    assert open_form(fill_field, "sign-off").kind == "link"
    pin = {"template_id": sign, "scope": "project:P123", "code": "sign-off", "fmt": 3}
    assert call(fill_field, "reload", pin, fill_field.lab.clock.now) is None


def test_an_intake_template_and_a_bound_one_are_never_reloaded(fill_field: FillField) -> None:
    intake = fill_field.forms().intake_template(channels=["web", "message"])
    pin = {"template_id": intake, "scope": "project:P123", "code": "x", "fmt": 2}
    assert call(fill_field, "reload", pin, fill_field.lab.clock.now) is None
    for bad in (
        {"template_id": 7, "scope": "project:P123", "code": "x"},
        {"template_id": intake},
        {},
    ):
        assert call(fill_field, "reload", bad, fill_field.lab.clock.now) is None


def test_a_retired_template_stops_the_fill_at_the_next_message(fill_field: FillField) -> None:
    template = fill_field.ready()
    opened = open_form(fill_field, "daily-prestart")
    fill_field.forms().call("ada", "RetireFormTemplate", scope="company", template_id=template)
    assert call(fill_field, "reload", opened.pin, fill_field.lab.clock.now) is None
    assert open_form(fill_field, "daily-prestart") == Refused("none")


def test_save_draft_builds_one_command_for_the_persons_account_and_no_notes(
    fill_field: FillField,
) -> None:
    template = fill_field.ready()
    opened = open_form(fill_field, "daily-prestart")
    answers = [{"q": "ok", "value": "yes", "note": None}]
    command = call(fill_field, "save_draft", opened, answers)
    assert isinstance(command, SaveFormDraft)
    assert (command.actor, command.scope, command.template_id) == (
        "user:uma",
        "project:P123",
        template,
    )
    assert command.answers == [{"q": "ok", "value": "yes"}]
    bound = OpenedForm(opened.pin, opened.fields, {"mode": "bound"}, opened.web_path)
    assert call(fill_field, "save_draft", bound, answers) is None  # a target: not a general form
