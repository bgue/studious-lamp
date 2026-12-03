"""The text of the document screens: rows, detail, re-pin summary, choices (P1-I2)."""

from __future__ import annotations

from tl_mod_documents.views import DocumentView
from tl_testkit.tui.fakes import FakeClient
from tl_tui.display import Labels
from tl_tui.document_text import (
    COLUMNS,
    current_text,
    detail_lines,
    issued_choices,
    link_line,
    next_choice,
    parse_recipients,
    repin_lines,
    row_cells,
    stale_links,
    summary_line,
)

# The code lists of the document type and the discipline, as load_labels reads them from the form.
LABELS = Labels(code_labels={"doc_type": {"ISO": "Isometric"}, "discipline": {"PIP": "Piping"}})


def docs() -> dict[str, DocumentView]:
    client = FakeClient()
    client.seed_documents("P123")
    return {d: client.get_document("P123", d) for d in ("ISO-1234", "ISO-2000", "ISO-3000")}


def test_a_row_has_one_cell_per_column() -> None:
    found = docs()
    assert len(COLUMNS) == 6 and COLUMNS[:3] == ("Number", "Title", "State")
    assert COLUMNS[5] == "Discipline"
    # Without labels a code is the fallback; with the code lists the plain words show.
    assert row_cells(found["ISO-1234"]) == (
        "ISO-1234", "Isometric, line 47-P-101", "Issued", "B, Issued for construction", "ISO", "PIP"
    )  # fmt: skip
    assert row_cells(found["ISO-1234"], LABELS) == (
        "ISO-1234", "Isometric, line 47-P-101", "Issued", "B, Issued for construction",
        "Isometric", "Piping",
    )  # fmt: skip
    assert row_cells(found["ISO-2000"])[3] == "—" and current_text(found["ISO-2000"]) == "—"


def test_the_detail_lists_revisions_files_and_the_links_with_the_stale_one_marked() -> None:
    lines = detail_lines(docs()["ISO-1234"], LABELS)
    assert lines[0] == "ISO-1234 · Isometric, line 47-P-101"
    assert lines[1] == "Issued"
    assert lines[2] == "Revision B, Issued for construction · Isometric · Piping"
    assert "Current revision  B, Issued for construction" in lines
    assert "Document type     Isometric" in lines
    assert "Revisions (2)" in lines
    assert "Rev  State    Purpose                  Date        Files" in lines
    assert "A    Issued   Issued for review        2026-10-01  pdf" in lines
    assert "B    Current  Issued for construction  2026-10-10  pdf" in lines
    assert "Links (2, 1 stale)" in lines
    assert "47-FV-1001  Record  A         ! Stale: now B" in lines
    assert "47-FV-1002  Record  floating  Floating" in lines
    assert not any("core.Record" in line or "scheme" in line for line in lines)


def test_the_technical_lines_show_the_scheme_the_record_and_the_version_only_when_asked() -> None:
    view = docs()["ISO-1234"]
    plain = detail_lines(view, LABELS)
    technical = detail_lines(view, LABELS, technical=True)
    assert [line for line in technical if line not in plain] == [
        "Technical details",
        "Revision scheme  alpha",
        "Record id        DOC-ISO-1234",
        "Version          9",
    ]
    assert not any(
        "scheme" in line or line.startswith(("Record id", "Version", "Technical")) for line in plain
    )


def test_a_document_with_no_revision_says_so() -> None:
    lines = detail_lines(docs()["ISO-2000"])
    assert "No revisions yet" in lines and "Current revision  —" in lines
    assert "No links" in lines and not any(line.startswith("Links (") for line in lines)


def test_only_a_stale_pinned_link_can_be_re_pinned() -> None:
    found = docs()["ISO-1234"]
    assert [link.link_id for link in stale_links(found)] == ["LINK-STALE"]
    assert link_line(found.links[1]).strip().endswith("floats")


def test_the_repin_dialog_body_quotes_the_module() -> None:
    client = FakeClient()
    client.seed_documents("P123")
    link = client.get_document("P123", "ISO-1234").links[0]
    diff = client.document_diff("P123", "ISO-1234", "A", "B")
    assert repin_lines(link, diff) == [
        "Re-pin 47-FV-1001 to ISO-1234",
        "from A (IFR) to B (IFC)",
        "",
        "What changed:",
        "  status IFR to IFC",
        "  issued B (IFC, 2026-10-10): For construction",
        "  pdf changed: sheet-A.pdf, 1 KB, 3 pages to sheet-B.pdf, 2 KB, 5 pages",
    ]


def test_a_transmittal_is_offered_the_issued_revisions_newest_first() -> None:
    found = docs()
    assert issued_choices(found["ISO-1234"]) == [
        ("ISO-1234@B IFC", "REV-ISO-1234-B"),
        ("ISO-1234@A IFR", "REV-ISO-1234-A"),
    ]
    assert issued_choices(found["ISO-2000"]) == []


def test_recipients_are_read_from_one_line() -> None:
    assert parse_recipients("Site:Acme:site@acme.test; Ana ;; Bo::bo@x.test") == [
        ("Site", "Acme", "site@acme.test"),
        ("Ana", None, None),
        ("Bo", None, "bo@x.test"),
    ]
    assert parse_recipients("  ") == []


def test_the_filters_cycle_through_the_values_present() -> None:
    assert next_choice(None, ["Issued", "Registered", "Issued"]) == "Issued"
    assert next_choice("Issued", ["Issued", "Registered"]) == "Registered"
    assert next_choice("Registered", ["Issued", "Registered"]) is None
    assert next_choice("Gone", ["Issued"]) is None
    assert next_choice(None, []) is None


def test_the_summary_line_names_each_filter() -> None:
    assert summary_line(3, 3, state=None, doc_type=None, include_void=False, text="") == (
        "3 of 3 documents"
    )
    assert summary_line(1, 3, state="Issued", doc_type="ISO", include_void=True, text=" x ") == (
        '1 of 3 documents  state Issued  type ISO  incl. void  filter "x"'
    )
    assert summary_line(
        1, 3, state=None, doc_type="ISO", include_void=False, text="", labels=LABELS
    ) == ("1 of 3 documents  type Isometric")  # the filter still compares the code 'ISO'
