"""ADR-0016 on the create routes and the two new logs: five kinds of reader (P2-VP1-S1).

The readers are those of ``test_web_confidentiality_walk.py`` (``READERS``): ``boss`` the admin
controller, ``ctl`` the document controller, ``bob`` the plain user, ``amy`` the person named on a
privileged item, and ``bot`` the agent. The world is ``ReqWorld`` of ``conftest.py`` (the hidden
world plus requisitions): a restricted IWP, a requisition and a work order for it. Whoever reads
``restricted`` (``MAY_READ``: ``ctl`` and ``boss``) reads them; ``bob`` and ``amy`` do not.

Over the form route, the submit route, both logs (with their panels) and a requisition record
page (with its seven tabs): a hidden record, a missing record and an unknown key answer with equal
status, headers and body; the ``record`` field offers only IWPs the reader may read; a submit that
names the hidden IWP writes nothing and answers as a key that never existed; no marker string of
the hidden requisition appears in an answer to a reader who may not read it; the agent behind the
cookie is 401 on every new route; a project the reader has no role in is the 404 page on both
routes.
"""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.auth import module_roles

P = "/web/p/P123"
NEW = f"{P}/new/RaiseRequisition"
READERS = ("boss", "ctl", "bob", "amy", "bot")
PEOPLE = ("boss", "ctl", "bob", "amy")
IGNORED_HEADERS = {"date", "set-cookie"}
TABS = ("details", "properties", "history", "links", "trace", "thread", "files")
NEVER_ID = "01J00000000000000000000000"  # as long as a real id
MISSING_REQ = "P123-REQ-LAB-9999"  # as long as a real key
MISSING_WO = "P123-WO-9999"
MISSING_IWP = "P123-IWP-PIP-9999"
RAISED = "Requisition.Raised"


@pytest.fixture(scope="module")
def rw(req_world_ro: Any) -> Any:
    return req_world_ro


@pytest.fixture(autouse=True)
def _labour(labour: Any) -> None:
    """Every test of the walk has the labour row in the table."""


def same(hidden: Any, never: Any) -> None:
    """Status, every header but ``Date`` and ``Set-Cookie``, and the body, equal."""
    assert hidden.status_code == never.status_code
    a = {k: v for k, v in hidden.headers.items() if k not in IGNORED_HEADERS}
    b = {k: v for k, v in never.headers.items() if k not in IGNORED_HEADERS}
    assert a == b, "the headers of a hidden record differ from those of a missing one"
    assert hidden.content == never.content


def swapped(response: Any, *words: str) -> bytes:
    body = response.content
    for word in words:
        if word:
            body = body.replace(word.encode(), b"@")
    return body


class Session:
    """A reader: the signed-in client and what the reader may read."""

    def __init__(self, rw: Any, k: Any, name: str) -> None:
        self.name = name
        self.rw = rw
        self.web = rw.world.web(name)
        self.cleared = "restricted" in k.MAY_READ[name]  # ctl and boss read the restricted IWP

    def get(self, path: str, **params: str) -> Any:
        return self.web.client.get(path, params=params or None)

    def post(self, path: str, data: dict[str, str] | None = None) -> Any:
        return self.web.client.post(path, data=data, headers=self.web.headers())

    def good(self, iwp_key: str, **more: str) -> dict[str, str]:
        return {
            "variant": "labor", "subject": "Walking subject", "craft": "Pipefitter",
            "headcount": "6", "start_date": "2026-11-02", "end_date": "2026-11-13",
            "priority": "normal", "for_record_id": iwp_key, **more,
        }  # fmt: skip

    def hidden_things(self) -> list[str]:
        """The words of the hidden requisition, its work order and its IWP."""
        rw = self.rw
        return [
            rw.marks["hidden"], rw.req["hidden"], rw.req_id["hidden"], rw.wo["hidden"],
            rw.wo_id["hidden"], rw.iwp_key["hidden"], rw.iwp["hidden"], "IWP hidden",
        ]  # fmt: skip


@pytest.fixture(scope="module")
def sessions(rw: Any, k: Any) -> Any:
    cache: dict[str, Session] = {}

    def get(name: str) -> Session:
        if name not in cache:
            cache[name] = Session(rw, k, name)
        return cache[name]

    return get


def pairs(s: Session) -> list[tuple[str, Any, Any]]:
    """``(label, answer about the hidden thing, answer about a thing that never existed)``."""
    rw = s.rw
    out: list[tuple[str, Any, Any]] = []
    for tab in TABS:
        for kind, hid, ids in (
            ("requisition", rw.req_id["hidden"], NEVER_ID),
            ("work order", rw.wo_id["hidden"], NEVER_ID),
        ):
            out.append(
                (f"{kind} record {tab}", s.get(f"{P}/records/{hid}", tab=tab),
                 s.get(f"{P}/records/{ids}", tab=tab))
            )  # fmt: skip
    out += [
        ("requisition panel", s.get(f"{P}/requisitions/panel/{rw.req['hidden']}"),
         s.get(f"{P}/requisitions/panel/{MISSING_REQ}")),
        ("work order panel", s.get(f"{P}/work-orders/panel/{rw.wo['hidden']}"),
         s.get(f"{P}/work-orders/panel/{MISSING_WO}")),
        ("requisition log selected", s.get(f"{P}/requisitions", sel=rw.req["hidden"]),
         s.get(f"{P}/requisitions", sel=MISSING_REQ)),
        ("work order log selected", s.get(f"{P}/work-orders", sel=rw.wo["hidden"]),
         s.get(f"{P}/work-orders", sel=MISSING_WO)),
        ("submit for the hidden IWP", s.post(NEW, s.good(rw.iwp_key["hidden"])),
         s.post(NEW, s.good(MISSING_IWP))),
    ]  # fmt: skip
    return out


def test_the_cleared_readers_are_the_two_of_the_json_walk(k: Any) -> None:
    assert [n for n in READERS if "restricted" in k.MAY_READ[n]] == ["boss", "ctl"]
    assert set(READERS) == set(k.READERS)


@pytest.mark.parametrize("reader", ["bob", "amy"])
def test_a_hidden_requisition_work_order_and_submit_answer_as_one_that_never_existed(
    sessions: Any, reader: str
) -> None:
    s = sessions(reader)
    checked = 0
    for label, hidden, never in pairs(s):
        try:
            same(hidden, never)
        except AssertionError as exc:
            raise AssertionError(f"{reader}: {label}: {exc}") from exc
        checked += 1
    assert checked == len(TABS) * 2 + 5
    # and the answers are what they should be: the 404 page, and a 422 for the submit
    answers = {label: hidden for label, hidden, _ in pairs(s)}
    assert answers["requisition record details"].status_code == 404
    assert answers["requisition panel"].status_code == 404
    assert answers["submit for the hidden IWP"].status_code == 422


@pytest.mark.parametrize("reader", ["boss", "ctl"])
def test_a_cleared_reader_reads_the_hidden_requisition_and_its_work_order(
    sessions: Any, reader: str
) -> None:
    s = sessions(reader)
    rw = s.rw
    page = s.get(f"{P}/records/{rw.req_id['hidden']}", tab="details")
    assert page.status_code == 200
    assert s.get(f"{P}/records/{rw.wo_id['hidden']}", tab="details").status_code == 200
    panel = s.get(f"{P}/requisitions/panel/{rw.req['hidden']}")
    assert panel.status_code == 200 and rw.marks["hidden"] in panel.text
    wpanel = s.get(f"{P}/work-orders/panel/{rw.wo['hidden']}")
    assert wpanel.status_code == 200 and rw.wo["hidden"] in wpanel.text
    assert rw.req["hidden"] in s.get(f"{P}/requisitions").text
    assert rw.wo["hidden"] in s.get(f"{P}/work-orders").text
    never = s.get(f"{P}/requisitions/panel/{MISSING_REQ}")
    assert never.status_code == 404  # the control: a key that never existed


@pytest.mark.parametrize("reader", ["bob", "amy"])
def test_no_marker_of_the_hidden_requisition_is_in_any_answer(sessions: Any, reader: str) -> None:
    s = sessions(reader)
    rw = s.rw
    words = s.hidden_things()
    answers = [h for _, h, _ in pairs(s)]
    answers += [
        s.get(f"{P}/requisitions"), s.get(f"{P}/work-orders"),
        s.get(f"{P}/requisitions", mode="technical"), s.get(f"{P}/work-orders", mode="technical"),
        s.get(f"{P}/requisitions", kind="labor"), s.get(f"{P}/requisitions", state="Approved"),
        s.get(f"{P}/work-orders", state="Open"),
        s.get(f"{P}/records/{rw.req_id['hidden']}", tab="details", mode="technical"),
        s.post(f"{NEW}/form", {"variant": "labor"}),
        s.post(NEW, s.good(rw.iwp_key["hidden"])),
        s.post(NEW, s.good(rw.iwp["hidden"])),  # the id of the hidden IWP in place of its key
    ]  # fmt: skip
    assert len(answers) >= 25
    for n, response in enumerate(answers):
        for word in words:
            assert word.encode() not in response.content, (
                f"{reader}: {word} in answer {n} ({response.status_code})"
            )
    # the control: a reader who may read them sees the words
    cleared = sessions("ctl")
    assert rw.marks["hidden"] in cleared.get(f"{P}/requisitions/panel/{rw.req['hidden']}").text


@pytest.mark.parametrize("reader", PEOPLE)
def test_the_logs_list_the_rows_the_json_route_lists_and_count_only_those(
    rw: Any, sessions: Any, htmlkit: Any, reader: str
) -> None:
    s = sessions(reader)
    api = rw.world.api(reader)
    for slug, path, key, summary in (
        ("requisitions", "/projects/P123/requisitions", "key", "requisition"),
        ("work-orders", "/projects/P123/work-orders", "key", "work order"),
    ):
        sent = api.get(path, params={"limit": 500})
        assert sent.status_code == 200, (reader, slug)
        want = [r[key] for r in sent.json()["rows"]]
        page = htmlkit.parse(s.get(f"{P}/{slug}").text)
        got = [r.get("data-number") for r in page.log_rows()]
        assert sorted(got) == sorted(want), f"{reader} {slug}: rows differ from the JSON route"
        hidden = rw.req["hidden"] if slug == "requisitions" else rw.wo["hidden"]
        assert (hidden in got) is s.cleared
        count = len(want)
        assert page.status() == f"{count} {summary}" + ("" if count == 1 else "s")


@pytest.mark.parametrize("reader", PEOPLE)
def test_the_record_field_offers_only_the_iwps_the_reader_may_read(
    sessions: Any, htmlkit: Any, reader: str
) -> None:
    s = sessions(reader)
    rw = s.rw
    form = s.post(f"{NEW}/form", {"variant": "labor"})
    assert form.status_code == 200
    select = htmlkit.parse(form.text).by_id("f-for_record_id")
    got = {o.attrs["value"] for o in select.find_all("option") if o.attrs["value"]}
    want = {rw.iwp_key["open"], rw.iwp_key["other"]} | (
        {rw.iwp_key["hidden"]} if s.cleared else set()
    )
    assert got == want
    assert (rw.iwp_key["hidden"] in form.text) is s.cleared
    assert ("IWP hidden" in form.text) is s.cleared


@pytest.mark.parametrize("reader", PEOPLE)
def test_a_submit_naming_the_hidden_iwp_writes_only_for_a_reader_who_may_read_it(
    rw: Any, sessions: Any, htmlkit: Any, reader: str
) -> None:
    s = sessions(reader)
    w = rw.world
    before = w.events()
    never = s.post(NEW, s.good(MISSING_IWP))
    assert w.events() == before  # a key that never existed writes nothing
    response = s.post(NEW, s.good(rw.iwp_key["hidden"]))
    assert never.status_code == 422
    if s.cleared:
        assert response.status_code == 200  # the positive control: they may read the IWP
        assert w.events() > before
    else:
        assert response.status_code == 422 and w.events() == before
        assert htmlkit.parse(response.text).status() == htmlkit.parse(never.text).status()
        assert "choose one of the listed records" in response.text


def test_the_agent_behind_the_cookie_is_401_on_every_new_route(sessions: Any) -> None:
    s = sessions("bot")
    rw = s.rw
    asked = [
        s.post(f"{NEW}/form", {"variant": "labor"}),
        s.post(NEW, s.good(rw.iwp_key["open"])),
        s.post(f"{P}/new/NoSuchCommand"),
        s.get(f"{P}/requisitions"),
        s.get(f"{P}/work-orders"),
        s.get(f"{P}/requisitions/panel/{rw.req['open']}"),
        s.get(f"{P}/work-orders/panel/{rw.wo['approved']}"),
        s.get(f"{P}/records/{rw.req_id['open']}", tab="details"),
    ]
    assert [a.status_code for a in asked] == [401] * len(asked)
    for answer in asked:
        for word in s.hidden_things():
            assert word.encode() not in answer.content


@pytest.mark.parametrize("suffix", ["", "/form"])
@pytest.mark.parametrize("reader", PEOPLE)
def test_a_project_the_reader_has_no_role_in_is_the_404_page_on_both_routes(
    rw: Any, sessions: Any, monkeypatch: pytest.MonkeyPatch, reader: str, suffix: str
) -> None:
    """Every account role derives ``user`` in every project, so the reader's lack of a role in
    ``OTHER`` is made by taking the words away there (as the API walk does for ``vic``)."""
    s = sessions(reader)
    real = module_roles.holds_word

    def no_role_in_other(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if kwargs.get("scope") == "project:OTHER" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", no_role_in_other)
    events = rw.world.events()
    refused = s.post(f"/web/p/OTHER/new/RaiseRequisition{suffix}", s.good(rw.iwp_key["open"]))
    missing = s.post(f"{P}/new/NoSuchCommand{suffix}", s.good(rw.iwp_key["open"]))
    assert refused.status_code == 404
    same(refused, missing)
    assert rw.world.events() == events
