"""Sent forms and their answers, read only: ``GET /web/p/{project}/submissions`` (P2-WEB B-T05).

The log of the terminal's form submissions, in the log standard of ``tl_web.log``. The rows are
what ``WebReadClient.list_form_submissions`` gives the viewer: a sent form, and the viewer's own
drafts (a draft is listed for its author alone). A submission the viewer may not read is not among
the rows, not in the count and not in a link; its panel answers as the one 404 page, as a key that
never existed does.

``?sel=<key>`` (or a panel URL) of a sheet older than the page of rows is read by its key and its
row added; a ``sel`` that is not found selects nothing.

The page has no button and no Open link: accepting and returning a form are not built yet. A
record answer is shown as the record's key (or ``not available``), never as the id it is stored by.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any

from fastapi import Request, Response
from tl_api.errors import body_for
from tl_core.auth.errors import ForbiddenError

from tl_web import present
from tl_web.log import WebLog, register
from tl_web.webroute import web_router

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from tl_mod_forms.views import SubmissionDetail, SubmissionRow, TemplateRow

router = web_router()

#: The templates read for the titles and the question texts (one page).
TEMPLATE_LIMIT = 500
#: The submissions read for the log (one page).
SUBMISSION_LIMIT = 500


class SubmissionWebLog(WebLog["SubmissionRow"]):
    LOG_NAME = "Form submissions"
    HIDE_FORBIDDEN = True
    SEL_OR_NOTHING = True

    def __init__(self, request: Request, project: str, *, technical: bool = False) -> None:
        super().__init__(request, project, technical=technical)
        self._summary = ""
        self._wanted = ""  # the number asked for (``sel`` or a panel URL)
        self._template_map: dict[str, TemplateRow] | None = None

    def _templates(self) -> dict[str, TemplateRow]:
        """The templates the viewer may list, by id, read once. A reader who may not list them
        gets none: the titles are then blank."""
        if self._template_map is None:
            try:
                rows = self.client.list_form_templates(limit=TEMPLATE_LIMIT).rows
            except ForbiddenError:
                rows = []
            self._template_map = {t.id: t for t in rows}
        return self._template_map

    def _titles(self) -> dict[str, str]:
        return {tid: t.title or "" for tid, t in self._templates().items()}

    def columns(self) -> Sequence[str]:
        return present.form_runner_text.SUBMISSION_COLUMNS

    def drop_order(self) -> Sequence[str]:
        return present.form_runner_text.SUBMISSION_DROP

    def load_rows(self) -> list[SubmissionRow]:
        page = self.client.list_form_submissions(self.project, limit=SUBMISSION_LIMIT)
        self._summary = present.form_runner_text.submission_summary(
            present.form_runner_text.counts_of(page.rows), page.total, len(page.rows)
        )
        rows = list(page.rows)
        if self._wanted and all(self.row_record(r)[0] != self._wanted for r in rows):
            rows += self._read_wanted()
        return rows

    def _read_wanted(self) -> list[SubmissionRow]:
        """The asked-for row by its key, when the viewer may read it; else nothing."""
        if "\0" in self._wanted:  # no key holds one; Postgres refuses it
            return []
        try:
            row = self.client.get_form_submission(self.project, self._wanted).row
        except Exception as exc:
            answer = body_for(exc)
            if answer is None or answer[0] != 404:
                raise
            return []
        # the read also takes an id: only the row whose number was asked for is added
        return [row] if self.row_record(row)[0] == self._wanted else []

    def _render_page(self, q: str, sel: str, notice: str | None) -> Response:
        self._wanted = sel
        return super()._render_page(q, sel, notice)

    def row_for(self, number: str) -> SubmissionRow | None:
        self._wanted = number
        return super().row_for(number)

    def row_key(self, row: SubmissionRow) -> str:
        return row.id

    def row_open_key(self, row: SubmissionRow) -> str | None:
        return None  # no record page for a submission yet

    def row_record(self, row: SubmissionRow) -> tuple[str, str]:
        title = self._titles().get(row.template_id or "", "")
        return (row.key or row.id, title)

    def row_cells(self, row: SubmissionRow) -> Sequence[str]:
        return present.form_runner_text.submission_cells(row, self._titles(), self.labels)

    def actions_for(self, row: SubmissionRow) -> Sequence[Any]:
        return []  # accept and return are not built

    def _selected_context(self, row: SubmissionRow | None) -> dict[str, Any]:
        context = super()._selected_context(row)
        if row is not None and not row.key:  # a draft has no number and no id in the crumb
            _, title = self.row_record(row)
            context["crumb"] = present.breadcrumb_text(
                self.project,
                self.LOG_NAME,
                present.form_runner_text.DRAFT_NUMBER,
                title or None,
                1000,
            )
        return context

    def panel_page(self, row: SubmissionRow) -> present.Page | None:
        detail = self.client.get_form_submission(self.project, row.key or row.id)
        template = self._templates().get(detail.row.template_id or "")
        fields = self._fields(template, detail.row.template_version)
        shown = dataclasses.replace(
            detail, answers=[self._shown_answer(a, detail) for a in detail.answers]
        )
        return present.form_runner_text.submission_page(
            shown,
            template,
            fields,
            self.labels,
            technical=self.technical,
            panel=False,
        )

    def _fields(
        self, template: TemplateRow | None, version: int | None
    ) -> Sequence[Mapping[str, Any]]:
        """The questions of the template version the submission was made on. Empty when there is
        no template, or the viewer may not read it; the answers then show their ids as texts."""
        if template is None or template.key is None:
            return ()
        wanted = version or template.version
        if wanted is None:
            return ()
        try:
            body = self.client.get_form_template_version(template.key, wanted)
        except ForbiddenError:
            return ()
        except Exception as exc:
            if body_for(exc) is None:
                raise
            return ()
        return tuple(body.get("fields") or ())

    @staticmethod
    def _shown_answer(answer: dict[str, Any], detail: SubmissionDetail) -> dict[str, Any]:
        """A record answer is shown as what the viewer may see of the record (its key, or
        ``not available``), not as the id it is stored by."""
        q = str(answer.get("q"))
        if q in detail.lookups:
            return {**answer, "value": detail.lookups[q]}
        return answer

    def summary_text(self) -> str:
        return self._summary


register("submissions", SubmissionWebLog)


@router.get("/p/{project}/submissions")
def submissions_page(
    request: Request, project: str, q: str = "", sel: str = "", mode: str = ""
) -> Response:
    return SubmissionWebLog.page(request, project, q=q, sel=sel, mode=mode)
