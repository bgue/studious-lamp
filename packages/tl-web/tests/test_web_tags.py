"""The tags page: ``GET /web/p/{project}/tags`` (P2-WEB B-T06).

The tag register of the terminal in the log standard: the rows and cells are
``tl_tui.tag_text``'s, the panel is its ``tag_page``, and the page has no buttons. The tags are made
through the engineering handlers in the test's own world (the standards of the acme fixture are
loaded for the classes); nothing here compares a calendar date.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import quote, urljoin

import pytest
from tl_core.auth.errors import ForbiddenError
from tl_mod_engineering.document import load_standards_file
from tl_mod_engineering.handlers.tags import (
    CreateTag,
    RecordTag,
    RenameTag,
    handle_create_tag,
    handle_record_tag,
    handle_rename_tag,
)
from tl_mod_engineering.loader import load_standards
from tl_web import present
from tl_web.log import LOGS
from tl_web.pages.tags import LIST_LIMIT, TagsWebLog, summary_of
from tl_web.reads import WebReadClient

P = "/web/p/P123"
BASE = f"{P}/tags"
SCOPE = "project:P123"
ACTOR = "user:boss"
ACME = (
    Path(__file__).resolve().parents[3]
    / "schema"
    / "fixtures"
    / "standards"
    / "co.acme.standards@1.0.0.yaml"
)
NAMES = present.tag_text.COLUMNS


def make(world: Any, handler: Any, command: Any, **fields: Any) -> Any:
    """One engineering command, run as the admin; the stream id of the tag it made or renamed."""
    with world.backend(False) as uow:
        return handler(uow, command(actor=ACTOR, source="test", scope=SCOPE, **fields)).stream_id


@pytest.fixture
def tags(fresh_world: Any) -> Iterator[Any]:
    """The acme standards, then tags: two valves, one renamed away (ended), a violation, a title
    with markup, and a number with a slash."""
    world = fresh_world
    with world.backend(False) as uow:
        load_standards(uow, load_standards_file(ACME), actor=ACTOR, source="test")
    make(world, handle_create_tag, CreateTag, number="47-FV-1001",
         class_code="ControlValve", service="Feed gas")  # fmt: skip
    make(world, handle_create_tag, CreateTag, number="47-FV-1002", class_code="ControlValve")
    hv = make(world, handle_create_tag, CreateTag, number="47-HV-1003", class_code="ManualValve")
    make(world, handle_rename_tag, RenameTag, stream_id=hv, new_number="47-HV-1004",
         reason="renumbered")  # fmt: skip
    make(world, handle_record_tag, RecordTag, number="MP/12/FV-1", service="Slash tag")
    make(world, handle_create_tag, CreateTag, number="47-FV-1005",
         service="<i>Markup</i> title")  # fmt: skip
    yield world


def listed(world: Any, who: str = "bob") -> list[Any]:
    return world.reads(who).list_tags("P123")


def labels_for(world: Any, who: str = "bob") -> Any:
    return present.load_labels(
        present.as_client(world.reads(who)), "project:P123", ("core.Record",)
    )


def test_the_tags_page_is_the_registered_log_and_answers(tags: Any, htmlkit: Any) -> None:
    assert LOGS.get("tags") is TagsWebLog
    response = tags.web("bob").client.get(BASE)
    assert response.status_code == 200
    assert htmlkit.parse(response.text).regions() == list(htmlkit.LOG_REGIONS)


def test_rows_are_the_tag_cells_by_number_and_the_ended_ones_are_absent(
    tags: Any, htmlkit: Any
) -> None:
    doc = htmlkit.parse(tags.web("bob").client.get(BASE).text)
    lines = listed(tags)
    numbers = [line.number for line in lines]
    assert "47-HV-1003" not in numbers and "47-HV-1004" in numbers
    assert len(doc.log_rows()) == len(lines) >= 4
    assert [row.get("data-number") for row in doc.log_rows()] == numbers
    labels = labels_for(tags)
    full = [present.tag_text.row_cells(line, labels) for line in lines]
    assert doc.rows("log-table") == htmlkit.project_cells(doc.headers("log-table"), NAMES, full)


def test_the_list_asks_for_the_first_five_thousand_tags(tags: Any) -> None:
    with mock.patch.object(WebReadClient, "list_tags", autospec=True, return_value=[]) as listing:
        assert tags.web("bob").client.get(BASE).status_code == 200
    assert listing.call_args.kwargs["limit"] == LIST_LIMIT == 5000


def test_a_number_with_a_slash_opens_its_panel(tags: Any) -> None:
    response = tags.web("bob").client.get(f"{BASE}/panel/MP/12/FV-1")
    assert response.status_code == 200
    assert "MP/12/FV-1" in response.text


def test_a_number_with_dots_between_slashes_opens_its_own_panel(tags: Any) -> None:
    """A browser resolves ``..`` in an address: the row must not lead to another page's form."""
    number = "../../weeks/2026-W47/do/OpenWeeklyPlan/form"
    make(tags, handle_record_tag, RecordTag, number=number, service="Dotted tag")
    client = tags.web("bob").client
    page = client.get(f"{BASE}?q=Dotted").text
    address = page.split('hx-get="', 1)[1].split('"', 1)[0]
    assert urljoin(BASE, address) == address and address.startswith(f"{BASE}/panel/")
    answer = client.get(address)
    assert answer.status_code == 200 and "Dotted tag" in answer.text


def test_the_open_link_goes_to_the_tags_record_page(tags: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(tags.web("bob").client.get(BASE).text)
    tag = next(line for line in listed(tags) if line.number == "47-FV-1001")
    assert f"{P}/records/{quote(tag.id, safe='')}" in [href for href, _ in doc.links()]


def test_an_unknown_number_is_the_404(tags: Any) -> None:
    assert tags.web("bob").client.get(f"{BASE}/panel/47-FV-9999").status_code == 404


def test_another_projects_tags_are_not_shown_and_its_panel_is_the_404(tags: Any) -> None:
    client = tags.web("bob").client
    assert client.get("/web/p/OTHER/tags").status_code == 200  # an empty list of its own
    assert client.get("/web/p/OTHER/tags/panel/47-FV-1001").status_code == 404


def test_a_read_the_route_refuses_answers_the_404(tags: Any) -> None:
    refused = ForbiddenError("tag.read")
    client = tags.web("bob").client
    with mock.patch.object(WebReadClient, "list_tags", side_effect=refused):
        assert client.get(BASE).status_code == 404
    with mock.patch.object(WebReadClient, "get_tag", side_effect=refused):
        assert client.get(f"{BASE}/panel/47-FV-1001").status_code == 404


def test_markup_in_a_title_is_escaped(tags: Any) -> None:
    page = tags.web("bob").client.get(BASE).text
    assert "<i>Markup</i>" not in page
    assert "&lt;i&gt;Markup&lt;/i&gt; title" in page


def test_the_panel_and_the_actions_have_no_button(tags: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(tags.web("bob").client.get(f"{BASE}?sel=47-FV-1001").text)
    panel, actions = doc.by_id("log-panel"), doc.by_id("log-actions")
    assert panel is not None and actions is not None
    assert panel.find_all("button") == [] and actions.find_all("button") == []


def test_plain_mode_shows_no_class_code_and_the_admin_technical_one_does(tags: Any) -> None:
    plain = tags.web("bob").client.get(f"{BASE}?sel=47-FV-1001").text
    assert "Control valve" in plain and "ControlValve" not in plain
    technical = tags.web("boss").client.get(f"{BASE}?sel=47-FV-1001&mode=technical").text
    assert "ControlValve" in technical


def test_the_summary_counts_the_tags_and_says_they_carry_no_class(tags: Any, htmlkit: Any) -> None:
    doc = htmlkit.parse(tags.web("bob").client.get(BASE).text)
    assert doc.status() == summary_of(len(listed(tags)))
    assert doc.status().endswith("tags carry no confidentiality class")


def test_the_summary_wording_for_one_tag_and_at_the_limit() -> None:
    assert summary_of(1) == "1 tag · tags carry no confidentiality class"
    assert summary_of(0) == "0 tags · tags carry no confidentiality class"
    assert summary_of(LIST_LIMIT).endswith(" · the first 5000 by number")
    assert not summary_of(LIST_LIMIT - 1).endswith("by number")
