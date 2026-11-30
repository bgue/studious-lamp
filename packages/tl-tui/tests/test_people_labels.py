"""People by name (P2-UX1-U1a): ``actor_label``, the people source, the leak finder, the text sweep.

A plain screen never shows ``user:mreyes`` or a bare username: a person the labels know reads by
name, the signed-in person by their own name, anyone else ``someone``. Technical mode keeps the id.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import pytest
from fakes import FakeClient
from fakes_insp import seed_inspections
from fakes_permits import seed_permits
from fakes_punch import seed_punch
from fakes_requisitions import PROJECT as REQ_PROJECT
from fakes_requisitions import seed_requisitions
from tl_tui import labels_load
from tl_tui.display import Labels, actor_label, find_technical
from tl_tui.inspection_text import inspection_page
from tl_tui.labels_load import forget_labels, load_labels, set_signed_in, signed_in_name
from tl_tui.layout import render
from tl_tui.permit_text import permit_page
from tl_tui.punch_text import punch_page
from tl_tui.requisition_text import req_page
from tl_tui.widgets.header import header_line

PROJECT = "P123"
PEOPLE = {
    "user:mreyes": "Maria Reyes",
    "user:uma": "Uma Patel",
    "user:rob": "Rob Lee",
    "user:sue": "Sue Chan",
    "user:pam": "Pam Ito",
}


# --- actor_label ------------------------------------------------------------------------------


def test_a_user_the_labels_know_reads_by_name() -> None:
    labels = Labels().with_people({"user:mreyes": "Maria Reyes"})
    assert actor_label(labels, "user:mreyes") == "Maria Reyes"


def test_the_signed_in_person_reads_by_their_own_name_even_when_no_source_lists_them() -> None:
    labels = Labels(self_id="user:mreyes", self_name="Maria Reyes")
    assert actor_label(labels, "user:mreyes") == "Maria Reyes"


def test_the_signed_in_person_without_a_name_reads_you_never_the_username() -> None:
    assert actor_label(Labels(self_id="user:mreyes"), "user:mreyes") == "you"


def test_the_signed_in_person_falls_back_to_the_people_source_before_you() -> None:
    labels = Labels(self_id="user:mreyes").with_people({"user:mreyes": "Maria Reyes"})
    assert actor_label(labels, "user:mreyes") == "Maria Reyes"


def test_a_user_nobody_can_name_reads_someone() -> None:
    assert actor_label(Labels(), "user:mreyes") == "someone"
    other = Labels(self_id="user:rob", self_name="Rob Lee")
    assert actor_label(other, "user:mreyes") == "someone"


def test_a_service_reads_by_label_and_an_unknown_one_reads_a_service() -> None:
    labels = Labels(services={"svc:intake": "Email intake"})
    assert actor_label(labels, "svc:intake") == "Email intake"
    assert actor_label(labels, "svc:other") == "a service"
    assert actor_label(labels, "agent:other") == "a service"


def test_technical_mode_returns_the_id() -> None:
    labels = Labels(self_id="user:mreyes", self_name="Maria Reyes", people={"user:rob": "Rob"})
    for actor in ("user:mreyes", "user:rob", "user:nobody", "svc:intake"):
        assert actor_label(labels, actor, technical=True) == actor


def test_with_people_adds_to_what_is_known_and_a_later_source_wins() -> None:
    first = Labels().with_people({"user:a": "Ann", "user:b": "Bo"})
    second = first.with_people({"user:b": "Bob"}, self_id="user:a", self_name="Ann A")
    assert dict(second.people) == {"user:a": "Ann", "user:b": "Bob"}
    assert (second.self_id, second.self_name) == ("user:a", "Ann A")
    assert dict(first.people)["user:b"] == "Bo"  # the value is immutable
    assert second.with_people({}).self_id == "user:a"  # no source change keeps the person


# --- find_technical ---------------------------------------------------------------------------


def test_find_technical_flags_a_raw_user_token() -> None:
    assert find_technical("raised by user:mreyes today") == ["user:mreyes"]
    assert find_technical("by user:m.reyes-2") == ["user:m.reyes-2"]
    assert find_technical("Maria Reyes raised it") == []
    assert find_technical("user: nobody") == []


def test_find_technical_flags_a_lone_username_only_when_the_labels_know_it() -> None:
    labels = Labels().with_people(PEOPLE)
    assert find_technical("mreyes", labels) == ["mreyes"]
    assert find_technical("  mreyes ", labels) == ["mreyes"]
    assert find_technical("mreyes", Labels()) == []
    assert find_technical("mreyes", None) == []
    assert find_technical("", labels) == []
    assert find_technical("Maria Reyes", labels) == []
    odd = Labels(people={"no-prefix": "Odd"})  # a key with no username part
    assert find_technical("", odd) == [] and find_technical("   ", odd) == []


# --- the people source and the sign-in --------------------------------------------------------


class _Account:
    def __init__(self, username: str, display_name: str, kind: str = "person") -> None:
        self.username, self.display_name, self.kind = username, display_name, kind


class _Source:
    """The reads ``load_labels`` makes; ``accounts`` None means ``list_accounts`` is refused."""

    def __init__(self, accounts: list[_Account] | None) -> None:
        self.accounts = accounts
        self.calls = 0

    def list_accounts(self) -> list[_Account]:
        self.calls += 1
        if self.accounts is None:
            raise PermissionError("admin only")
        return self.accounts

    def list_correspondence_domains(self, project: str) -> list[Any]:
        return []

    def form_metadata(self, scope: str, record_type: str, record_id: str | None = None) -> Any:
        raise NotImplementedError

    def list_code_lists(self, scope: str) -> dict[str, dict[str, str]]:
        return {}


def _load(client: _Source) -> Labels:
    return load_labels(client, "project:P123", ())  # type: ignore[arg-type]


def test_people_come_from_the_account_list_when_the_viewer_may_read_it() -> None:
    client = _Source([_Account("mreyes", "Maria Reyes"), _Account("triage", "Triage", "agent")])
    labels = _load(client)
    assert dict(labels.people) == {"user:mreyes": "Maria Reyes"}
    assert labels.services["svc:triage"] == "Triage"  # an agent is a service, not a person
    assert actor_label(labels, "user:mreyes") == "Maria Reyes"


def test_a_refused_account_list_leaves_everyone_but_the_signed_in_person_someone() -> None:
    client = _Source(None)
    set_signed_in(client, "user:rob", "Rob Lee")  # type: ignore[arg-type]
    labels = _load(client)
    assert dict(labels.people) == {}
    assert actor_label(labels, "user:mreyes") == "someone"
    assert actor_label(labels, "user:rob") == "Rob Lee"


def test_sign_in_records_the_person_and_drops_the_kept_labels() -> None:
    client = _Source([_Account("mreyes", "Maria Reyes")])
    first = _load(client)
    assert _load(client) is first and client.calls == 1  # kept
    set_signed_in(client, "user:mreyes", "Maria R.")  # type: ignore[arg-type]
    again = _load(client)
    assert again is not first and client.calls == 2  # forgotten at sign-in
    assert (again.self_id, again.self_name) == ("user:mreyes", "Maria R.")
    assert signed_in_name(client) == "Maria R."  # type: ignore[arg-type]


def test_a_second_client_has_its_own_signed_in_person() -> None:
    one, two = _Source(None), _Source(None)
    set_signed_in(one, "user:a", "Ann")  # type: ignore[arg-type]
    set_signed_in(two, "user:b", "Bo")  # type: ignore[arg-type]
    assert _load(one).self_name == "Ann" and _load(two).self_name == "Bo"
    forget_labels(one)  # type: ignore[arg-type]
    assert _load(one).self_name == "Ann"  # forgetting the labels keeps who is signed in


def test_the_module_keeps_the_signed_in_person_per_client() -> None:
    assert labels_load.signed_in_name(_Source(None)) == ""  # type: ignore[arg-type]


# --- the header -------------------------------------------------------------------------------


def test_the_header_names_the_signed_in_person_in_plain_mode_and_the_id_in_technical() -> None:
    plain = header_line(
        "ACME",
        "project:P123",
        "Records",
        "embedded",
        "user:mreyes",
        80,
        technical=False,
        labels=Labels(self_id="user:mreyes", self_name="Maria Reyes"),
    )
    assert plain.rstrip().endswith("● embedded · Maria Reyes")
    tech = header_line("ACME", "project:P123", "Records", "embedded", "user:mreyes", 80)
    assert tech.rstrip().endswith("● embedded · mreyes")
    bare = header_line(
        "ACME", "project:P123", "Records", "embedded", "user:mreyes", 80, technical=False
    )
    assert "mreyes" not in bare


# --- the sweep: text builders with people fixtures --------------------------------------------

USERNAME = re.compile(
    r"user:\w+|\b(?:mreyes|uma|rob|sue|pam|ferrari|okafor)\b"
)  # names are capitalised


def _pages() -> dict[str, Callable[[Labels, bool], str]]:
    fake = FakeClient()
    punch_keys = seed_punch(fake, PROJECT)
    permit_keys = seed_permits(fake, PROJECT)
    insp_keys = seed_inspections(fake, PROJECT)
    seed_requisitions(fake)
    req_keys = [row.key for row in fake.list_requisitions(REQ_PROJECT).rows]
    pages: dict[str, Callable[[Labels, bool], str]] = {}
    for key in punch_keys:
        detail = fake.get_punch_item(PROJECT, key)
        pages[f"punch {key}"] = lambda lab, tech, d=detail: (
            render(punch_page(d, lab, technical=tech)).plain
        )
    for key in permit_keys:
        pdetail = fake.get_permit(PROJECT, key)
        gas = fake.list_gas_tests(PROJECT, key)
        pages[f"permit {key}"] = lambda lab, tech, d=pdetail, g=gas: (
            render(permit_page(d, g, lab, technical=tech)).plain
        )
    for key in insp_keys:
        idetail = fake.get_inspection(PROJECT, key)
        pages[f"inspection {key}"] = lambda lab, tech, d=idetail: (
            render(inspection_page(d, lab, technical=tech)).plain
        )
    for key in req_keys:
        rdetail = fake.get_requisition(REQ_PROJECT, key)
        pages[f"requisition {key}"] = lambda lab, tech, d=rdetail: (
            render(req_page(d, lab, technical=tech)).plain
        )
    return pages


PAGES = _pages()


@pytest.mark.parametrize("name", sorted(PAGES))
def test_a_plain_page_shows_no_username_with_people_known_or_not(name: str) -> None:
    build = PAGES[name]
    named = build(Labels().with_people(PEOPLE), False)
    assert not USERNAME.search(named), (name, USERNAME.search(named))
    assert find_technical(named, Labels().with_people(PEOPLE)) == [] or "user:" not in named
    unknown = build(Labels(), False)
    assert not USERNAME.search(unknown), (name, USERNAME.search(unknown))


def test_the_sweep_finds_people_by_name_and_the_technical_counterpart_keeps_ids() -> None:
    labels = Labels().with_people(PEOPLE)
    named = [build(labels, False) for build in PAGES.values()]
    assert any("Uma Patel" in text for text in named)
    assert any("Sue Chan" in text for text in named)
    assert any("someone" in build(Labels(), False) for build in PAGES.values())
    technical = [build(labels, True) for build in PAGES.values()]
    assert any("user:uma" in text for text in technical)
    assert not any("Uma Patel" in text for text in technical)


# --- the log filter searches what is shown ----------------------------------------------------


def _filtered_count(actor: str, name: str, text: str) -> tuple[int, str]:
    from fakes import SCOPE
    from fakes_punch import _item  # pyright: ignore[reportPrivateUsage]
    from helpers import run_pilot, screen_text, settle
    from textual.widgets import Input
    from tl_tui.app import TlApp

    client = FakeClient()
    client.load_punch(
        PROJECT, [_item(1, "Open", category="A", area="L1", system="HVAC", assignee="user:mreyes")]
    )
    seen: dict[str, Any] = {}

    async def go(pilot: Any) -> None:
        await settle(pilot)
        set_signed_in(client, actor, name)  # type: ignore[arg-type]
        app = pilot.app
        app.action_punch()
        await settle(pilot)
        app.screen.query_one("#log-filter", Input).value = text
        await settle(pilot)
        seen["count"] = len(app.screen.shown)
        seen["text"] = screen_text(app)

    run_pilot(TlApp(client, scope=SCOPE, actor=actor), go, size=(170, 44))
    return seen["count"], seen["text"]


def test_a_restricted_viewer_cannot_find_a_person_by_username_in_the_log() -> None:
    count, _ = _filtered_count("user:rob", "Rob Lee", "mreyes")
    assert count == 0
    count, text = _filtered_count("user:rob", "Rob Lee", "someone")
    assert count == 1
    assert "mreyes" not in text and "user:mreyes" not in text


def test_the_signed_in_person_finds_their_own_row_by_name_not_by_username() -> None:
    assert _filtered_count("user:mreyes", "Maria Reyes", "Maria")[0] == 1
    assert _filtered_count("user:mreyes", "Maria Reyes", "mreyes")[0] == 0
