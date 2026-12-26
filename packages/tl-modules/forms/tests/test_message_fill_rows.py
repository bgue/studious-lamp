"""Which row ``FILL`` opens (P2-SITEFORMS-S10, F3) and which project a request goes to (F4)."""

from __future__ import annotations

from typing import Any

import pytest  # noqa: E402
from sqlalchemy import Connection, text  # noqa: E402
from tl_adapters.db import open_uow  # noqa: E402
from tl_core import confidentiality  # noqa: E402
from tl_core.channels.formfill.catalog import OpenedForm, Refused  # noqa: E402
from tl_core.channels.notify.templates import FORM_NOFILL, render  # noqa: E402
from tl_core.util import new_ulid  # noqa: E402
from tl_mod_forms import message_catalog  # noqa: E402
from tl_testkit.channels.fill_world import (  # noqa: E402, I001
    FillField,
    chat,
    clock,
    db,
    fill_field,
    sms,
)
from tl_testkit.subjects import fill_subjects  # noqa: E402

__all__ = ["chat", "clock", "db", "fill_field", "sms"]
NOFILL = render(FORM_NOFILL)
CODE = "daily-prestart"


def ask(f: FillField, body: str) -> list[str]:
    before = len(f.bodies(f.lab.sms))
    f.text(body)
    return f.bodies(f.lab.sms)[before:]


def two_rows(f: FillField) -> list[str]:
    """One template, asked of ``uma`` twice (06:30, then 07:00): the two distribution keys."""
    f.template()
    return [f.distribute(due_time="06:30"), f.distribute(due_time="07:00")]


def test_a_number_opens_the_listed_row_and_not_the_first_of_its_code(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    keys = two_rows(fill_field)
    asked: list[Any] = []
    real = message_catalog.MessageCatalog.open_form

    def spy(self: Any, *args: Any) -> Any:
        asked.append(args[-1])
        return real(self, *args)

    monkeypatch.setattr(message_catalog.MessageCatalog, "open_form", spy)
    listed = ask(fill_field, "FORMS")[0]
    assert listed.index(keys[0]) < listed.index(keys[1])
    ask(fill_field, "FILL 2")
    assert asked[-1].key == keys[1] and fill_field.fill_row() is not None


def test_a_typed_code_that_fits_two_rows_gets_the_list_again(fill_field: FillField) -> None:
    keys = two_rows(fill_field)
    got = ask(fill_field, f"FILL {CODE}")
    assert len(got) == 1 and all(k in got[0] for k in keys)
    assert fill_field.fill_row() is None


def test_a_code_whose_rows_are_past_the_list_gets_the_web_link(fill_field: FillField) -> None:
    for n in range(5):
        fill_field.template(f"form-{n}")
        fill_field.distribute(f"form-{n}", due_time=f"05:0{n}")
    two_rows(fill_field)  # both due later: past the five that are listed
    got = ask(fill_field, f"FILL {CODE}")
    assert len(got) == 1 and "/web/forms/my" in got[0] and fill_field.fill_row() is None


def test_a_number_means_what_it_meant_when_sent(fill_field: FillField) -> None:
    fill_field.template("zz-form")
    fill_field.distribute("zz-form", due_time="08:00")
    ask(fill_field, "FORMS")
    fill_field.lab.clock.advance(minutes=1)
    fill_field.template("aa-form")
    fill_field.distribute("aa-form", due_time="05:00")  # now first in the list
    ask(fill_field, "FILL 1")
    assert '"code":"zz-form"' in str(fill_field.fill_row().template_pin_json).replace(" ", "")


def test_a_number_whose_row_is_gone_is_refused_never_another_row(fill_field: FillField) -> None:
    fill_field.template("zz-form")
    gone = fill_field.distribute("zz-form", due_time="06:00")
    ask(fill_field, "FORMS")
    fill_field.template("aa-form")
    fill_field.distribute("aa-form", due_time="07:00")
    found = fill_field.lab.rows("SELECT id FROM cur_core_record WHERE key = :k", k=gone)[0].id
    fill_field.forms().call("ada", "WithdrawDistribution", distribution_id=str(found))
    assert ask(fill_field, "FILL 1") == [NOFILL] and fill_field.fill_row() is None
    assert ask(fill_field, "FILL 2") == [NOFILL]  # the list that was sent had one row


def in_projects(f: FillField, seen: int) -> None:
    """``uma`` reads a record in ``seen`` projects, ``project:P00`` upward (copies of a permit)."""
    permit = f.permit()
    with open_uow(f.lab.db) as uow:
        conn = uow.conn()
        row = conn.execute(text("SELECT * FROM cur_core_record WHERE id = :i"), {"i": permit}).one()
        columns = [str(c) for c in row._mapping]
        picked = ", ".join(f":{c}" if c in ("id", "scope", "key") else c for c in columns)
        made = [new_ulid() for _ in range(seen)]
        for n in range(seen):
            conn.execute(
                text(
                    f"INSERT INTO cur_core_record ({', '.join(columns)}) "
                    f"SELECT {picked} FROM cur_core_record WHERE id = :src"
                ),
                {"id": made[n], "scope": f"project:P{n:02d}", "key": f"C-{n}", "src": permit},
            )
        fill_subjects(conn, made)


class _Made:
    command = "RequestPermit"


def search(f: FillField, monkeypatch: pytest.MonkeyPatch, asks: list[int], seen: int) -> Any:
    """``FILL ptw`` where the request form stands in the projects ``asks`` of the ``seen``."""
    in_projects(f, seen)
    chosen = {f"project:P{n:02d}" for n in asks}

    def entry(conn: Connection, scope: str, code: str) -> Any:
        found = {"mode": "raise", "kind": "general"}
        return ("permits.Permit", found) if scope in chosen else None

    monkeypatch.setattr(message_catalog, "_entry", entry)
    monkeypatch.setattr(message_catalog, "_keyed_binding", lambda *a: _Made())
    monkeypatch.setattr(message_catalog, "_raise_path", lambda scope, command: scope)
    monkeypatch.setattr(
        message_catalog,
        "_as_opened",
        lambda conn, viewer, made, pin, path: OpenedForm(pin, [], {}, path),
    )
    with open_uow(f.lab.db, readonly=True) as uow:
        viewer = confidentiality.viewer_for_actor(uow.conn(), "user:uma")
        return message_catalog._keyed(uow.conn(), viewer, "ptw", None, f.lab.clock.now)


@pytest.mark.parametrize("asks", [[1, 11], [10, 11], [0, 1, 2]])
def test_two_projects_that_fit_get_the_web_link_however_far_down(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch, asks: list[int]
) -> None:
    assert search(fill_field, monkeypatch, asks, 12) == Refused("link", "/web/forms/my")


def test_the_one_project_past_the_tenth_is_found(
    fill_field: FillField, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = search(fill_field, monkeypatch, [11], 12)
    assert isinstance(found, OpenedForm) and found.web_path == "project:P11"
