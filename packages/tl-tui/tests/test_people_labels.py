"""People by name (P2-UX1-U1a): ``actor_label``, the people source, the leak finder, the text sweep.

A plain screen never shows ``user:mreyes`` or a bare username: a person the labels know reads by
name, the signed-in person by their own name, anyone else ``someone``. Technical mode keeps the id.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
from tl_core.auth.project_people import PersonView
from tl_testkit.tui.fakes import FakeClient
from tl_testkit.tui.fakes_insp import seed_inspections
from tl_testkit.tui.fakes_permits import seed_permits
from tl_testkit.tui.fakes_punch import seed_punch
from tl_testkit.tui.fakes_requisitions import PROJECT as REQ_PROJECT
from tl_testkit.tui.fakes_requisitions import seed_requisitions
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
    """The reads ``load_labels`` makes. ``accounts`` None: ``list_accounts`` is refused.
    ``members`` None: ``project_people`` is refused; ``source`` is the setting value."""

    def __init__(
        self,
        accounts: list[_Account] | None,
        members: list[PersonView] | None = None,
        source: str | None = None,
    ) -> None:
        self.accounts = accounts
        self.members = members
        self.source = source
        self.calls = 0
        self.member_calls: list[str] = []

    def list_accounts(self) -> list[_Account]:
        self.calls += 1
        if self.accounts is None:
            raise PermissionError("admin only")
        return self.accounts

    def get_setting(self, key: str) -> Any:
        assert key == "ui.people_source"
        if self.source is None:
            raise KeyError(key)
        return SimpleNamespace(effective=SimpleNamespace(value=self.source))

    def project_people(self, project: str) -> list[PersonView]:
        self.member_calls.append(project)
        if self.members is None:
            raise PermissionError("closed")
        return self.members

    def list_correspondence_domains(self, project: str) -> list[Any]:
        return []

    def form_metadata(self, scope: str, record_type: str, record_id: str | None = None) -> Any:
        raise NotImplementedError

    def list_code_lists(self, scope: str) -> dict[str, dict[str, str]]:
        return {}


def _load(client: _Source) -> Labels:
    return load_labels(client, "project:P123", ())  # type: ignore[arg-type]


def test_under_the_admin_source_people_come_from_the_account_list() -> None:
    client = _Source(
        [_Account("mreyes", "Maria Reyes"), _Account("triage", "Triage", "agent")], source="admin"
    )
    labels = _load(client)
    assert dict(labels.people) == {"user:mreyes": "Maria Reyes"}
    assert client.member_calls == []  # the project read is not made
    assert labels.services["svc:triage"] == "Triage"  # an agent is a service, not a person
    assert actor_label(labels, "user:mreyes") == "Maria Reyes"


def test_under_the_default_source_people_are_the_project_members_not_the_account_list() -> None:
    accounts = [_Account("mreyes", "Maria Reyes"), _Account("ghost", "Gus Host")]
    members = [PersonView(actor="user:mreyes", display_name="Maria Reyes")]
    for source in (None, "members", "authors", "nonsense"):  # unset, unreadable or unknown too
        labels = _load(_Source(accounts, members, source))
        assert dict(labels.people) == {"user:mreyes": "Maria Reyes"}, source
        assert actor_label(labels, "user:ghost") == "someone"  # an admin's list is not used


def test_the_account_list_never_names_people_under_members_even_when_the_member_read_fails() -> (
    None
):
    accounts = [_Account("mreyes", "Maria Reyes"), _Account("triage", "Triage", "agent")]
    refused = _load(_Source(accounts, None, "members"))
    assert dict(refused.people) == {} and refused.services["svc:triage"] == "Triage"
    at_company = load_labels(_Source(accounts, [], "members"), "company", ())  # type: ignore[arg-type]
    assert dict(at_company.people) == {}


def test_the_member_read_is_asked_for_the_project_of_the_scope_and_not_for_company() -> None:
    client = _Source(None, [PersonView(actor="user:a", display_name="Ann")])
    _load(client)
    assert client.member_calls == ["P123"]
    load_labels(client, "company", ())  # type: ignore[arg-type]
    assert client.member_calls == ["P123"]


def test_a_remote_session_learns_its_own_name_from_the_member_read() -> None:
    client = _Source(None, [PersonView(actor="user:rob", display_name="Rob Lee")])
    set_signed_in(client, "user:rob")  # type: ignore[arg-type]  # a remote sign-in knows no name
    labels = _load(client)
    assert labels.self_name == "Rob Lee"
    assert actor_label(labels, "user:rob") == "Rob Lee"


def test_the_session_name_wins_over_the_read() -> None:
    client = _Source(None, [PersonView(actor="user:rob", display_name="Robert")])
    set_signed_in(client, "user:rob", "Rob Lee")  # type: ignore[arg-type]
    assert _load(client).self_name == "Rob Lee"


def test_a_refused_member_read_leaves_everyone_but_the_signed_in_person_someone() -> None:
    client = _Source(None, None)
    set_signed_in(client, "user:rob", "Rob Lee")  # type: ignore[arg-type]
    labels = _load(client)
    assert dict(labels.people) == {}
    assert actor_label(labels, "user:mreyes") == "someone"


def test_a_setting_change_drops_the_kept_labels_and_switches_the_source() -> None:
    client = _Source(
        [_Account("mreyes", "Maria Reyes")],
        [PersonView(actor="user:rob", display_name="Rob Lee")],
        source="members",
    )
    first = _load(client)
    assert dict(first.people) == {"user:rob": "Rob Lee"} and _load(client) is first
    client.source = "admin"
    assert _load(client) is first  # kept: nothing told us
    forget_labels(client)  # type: ignore[arg-type]
    assert dict(_load(client).people) == {"user:mreyes": "Maria Reyes"}


def test_a_refused_account_list_leaves_everyone_but_the_signed_in_person_someone() -> None:
    client = _Source(None)
    set_signed_in(client, "user:rob", "Rob Lee")  # type: ignore[arg-type]
    labels = _load(client)
    assert dict(labels.people) == {}
    assert actor_label(labels, "user:mreyes") == "someone"
    assert actor_label(labels, "user:rob") == "Rob Lee"


def test_sign_in_records_the_person_and_drops_the_kept_labels() -> None:
    client = _Source([_Account("mreyes", "Maria Reyes")], [])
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
    from textual.widgets import Input
    from tl_testkit.tui.fakes import SCOPE
    from tl_testkit.tui.fakes_punch import _item  # pyright: ignore[reportPrivateUsage]
    from tl_testkit.tui.helpers import run_pilot, screen_text, settle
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


# --- materials, live status, banners, jobs ----------------------------------------------------


def test_materials_who_names_a_person_and_never_cuts_the_username() -> None:
    from tl_tui.materials_text import who

    named = Labels().with_people({"user:ana": "Ana Cruz"})
    assert who(named, "user:ana") == "Ana Cruz"
    assert who(None, "user:ana") == "someone"
    assert who(Labels(), "user:ana") == "someone"
    assert who(named, "user:ana", True) == "user:ana"  # technical mode keeps the id
    assert who(Labels(self_id="user:ana"), "user:ana") == "you"
    assert who(Labels(services={"svc:sync": "Sync"}), "svc:sync") == "Sync"
    assert who(None, "agent:planner") == "planner"
    assert who(None, None) == "—"


def test_the_receipt_page_names_the_people_of_a_receipt() -> None:
    from tl_testkit.tui.fakes_materials_seed import PROJECT as MAT_PROJECT
    from tl_testkit.tui.fakes_materials_seed import seed_materials
    from tl_tui.receipt_text import receipt_page

    fake = FakeClient()
    seed_materials(fake)
    detail = next(iter(fake._materials[MAT_PROJECT].receipt_details.values()))  # pyright: ignore[reportPrivateUsage]
    named = Labels().with_people({"user:ana": "Ana Cruz", "user:uma": "Uma Patel"})
    text = render(receipt_page(detail, named)).plain
    assert "user:" not in text and "ana" not in text.replace("Ana Cruz", "")
    assert "Ana Cruz" in text or "Uma Patel" in text
    bare = render(receipt_page(detail, Labels())).plain
    assert "someone" in bare and "Ana" not in bare and "user:" not in bare
    technical = render(receipt_page(detail, named, technical=True)).plain
    assert "user:ana" in technical or "user:uma" in technical


def test_the_movement_log_does_not_find_a_person_by_username() -> None:
    from textual.widgets import Input
    from tl_testkit.tui.fakes import SCOPE
    from tl_testkit.tui.helpers import run_pilot, screen_text, settle
    from tl_tui.app import TlApp

    def count(actor: str, text: str) -> tuple[int, str]:
        from tl_testkit.tui.fakes_materials_seed import seed_materials

        client = FakeClient()
        seed_materials(client)
        seen: dict[str, Any] = {}

        async def go(pilot: Any) -> None:
            await settle(pilot)
            pilot.app.action_movements()
            await settle(pilot)
            pilot.app.screen.query_one("#log-filter", Input).value = text
            await settle(pilot)
            seen["n"] = len(pilot.app.screen.shown)
            seen["text"] = screen_text(pilot.app)

        run_pilot(TlApp(client, scope=SCOPE, actor=actor), go, size=(170, 44))
        return seen["n"], seen["text"]

    assert count("user:rob", "ana")[0] == 0
    n, text = count("user:rob", "someone")
    assert n > 0 and "user:ana" not in text
    assert count("user:ana", "you")[0] > 0  # the signed-in person's own rows


def test_live_status_and_job_lines_name_people() -> None:
    from test_live import event
    from tl_testkit.tui.fakes_derivation import FakeDerivationSupport  # noqa: F401
    from tl_tui.derive_text import job_detail_lines
    from tl_tui.live import describe_changes

    bob = [event(1, "Record.Updated", "R1", 2)]
    named = Labels().with_people({"user:bob": "Bob Ng"})
    assert describe_changes(bob, named) == "Record changed by Bob Ng"
    assert describe_changes(bob) == "Record changed by someone"
    assert describe_changes(bob, named, True) == "Record changed by user:bob"
    assert "user:" not in describe_changes(bob, Labels(self_id="user:bob"))

    fake = FakeClient()
    job = fake._add_job("P123", "D1", "DOC-1", "queued")  # pyright: ignore[reportPrivateUsage]
    alice = Labels().with_people({"user:alice": "Alice Wu"})
    assert "by Alice Wu" in job_detail_lines(job, alice)[1]
    assert "by someone" in job_detail_lines(job)[1]
    assert "by user:alice" in job_detail_lines(job, alice, True)[1]


def test_the_record_banner_and_edit_conflict_name_people() -> None:
    from test_record_view import Host
    from textual.widgets import Static
    from tl_testkit.tui.helpers import run_pilot, settle
    from tl_tui.widgets.record_view import RecordView

    client = FakeClient.with_valve_example()
    app = Host(client)
    seen: dict[str, str] = {}

    async def go(pilot: Any) -> None:
        await settle(pilot)
        view = app.query_one(RecordView)
        named = Labels().with_people({"user:bob": "Bob Ng"})
        view.note_remote_update("user:bob", 3, None, named)
        seen["named"] = str(view.query_one("#rv-banner", Static).render())
        view.note_remote_update("user:bob", 3)
        seen["bare"] = str(view.query_one("#rv-banner", Static).render())
        app.display_mode.technical = True
        view.note_remote_update("user:bob", 3, None, named)
        seen["tech"] = str(view.query_one("#rv-banner", Static).render())

    run_pilot(app, go, size=(120, 40))
    assert "Updated by Bob Ng" in seen["named"]
    assert "Updated by someone" in seen["bare"] and "user:bob" not in seen["bare"]
    assert "Updated by user:bob" in seen["tech"]


def test_a_screen_reads_its_people_labels_off_the_ui_thread() -> None:
    import threading

    from tl_testkit.tui.fakes import SCOPE
    from tl_testkit.tui.fakes_materials_seed import seed_materials
    from tl_testkit.tui.helpers import run_pilot, settle
    from tl_tui.app import TlApp

    for opener in ("action_punch", "action_movements", "action_receipts", "action_stock"):
        client = FakeClient()
        seed_punch(client, PROJECT)
        seed_materials(client)
        threads: list[str] = []
        original = client.list_accounts

        def spy(original: Any = original, threads: list[str] = threads) -> Any:
            threads.append(threading.current_thread().name)
            return original()

        client.list_accounts = spy  # type: ignore[method-assign]

        async def go(
            pilot: Any, opener: str = opener, client: Any = client, threads: list[str] = threads
        ) -> None:
            await settle(pilot)
            forget_labels(client)  # the first draw of the screen reads them afresh
            threads.clear()
            getattr(pilot.app, opener)()
            await settle(pilot)

        run_pilot(TlApp(client, scope=SCOPE, actor="user:rob"), go, size=(170, 44))
        assert threads, opener  # the labels were read for this screen
        assert "MainThread" not in threads, (opener, threads)
