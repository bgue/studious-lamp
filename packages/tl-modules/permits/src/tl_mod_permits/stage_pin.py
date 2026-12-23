"""The pin of a stage form and the check of the answers given to it (P2-SITEFORMS S3).

A stage form (request, sign-on, hand-back) is the form a permit kind names for that stage, read
from the package the permit is pinned to (``kinds.stage_form``). A command that carries answers
carries the pin of that form, ``{form_code, version, template_hash}``, so the answers can be read
later against the exact questions they answered. ``check_pin`` refuses any other form, version or
hash with one fixed text; ``check_answers`` keeps the answers to the question ids of the form,
leaves the reserved ones to their typed fields and applies the generic rules of the form's format.
No text of an answer is ever echoed.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from typing import Any

from tl_core.forms import rules
from tl_core.forms.registry import UNCHECKED_STEP_KINDS

from tl_mod_permits.errors import PermitRuleError
from tl_mod_permits.kinds import StageForm

MSG_PIN = "the form does not match this kind"
MSG_NOT_A_QUESTION = "an answer names a question the form does not have"
MSG_RESERVED = "an answer names a question that has its own field"
MSG_ANSWERS = "the answers do not fit the form"
MSG_TWICE = "a question is answered more than once"
MSG_UNCHECKED = "this step cannot take an answer that names a file or a record"
_HASH = re.compile(r"^[0-9a-f]{64}$")
_KEYS = frozenset({"form_code", "version", "template_hash"})


def pin_of(form: StageForm) -> dict[str, Any]:
    """The pin of ``form``: its code, version and the content hash of its fields."""
    return {
        "form_code": form.form_code,
        "version": form.version,
        "template_hash": form.template_hash,
    }


def check_pin(form: StageForm, pin: dict[str, Any]) -> dict[str, Any]:
    """``pin`` as it is stored when it is exactly the pin of ``form``; else ``PermitRuleError``."""
    version = pin.get("version")
    well_formed = (
        set(pin) == _KEYS
        and isinstance(pin["form_code"], str)
        and isinstance(version, int)
        and not isinstance(version, bool)
        and isinstance(pin["template_hash"], str)
        and _HASH.fullmatch(pin["template_hash"]) is not None
    )
    if not well_formed or pin != pin_of(form):
        raise PermitRuleError(MSG_PIN)
    return pin_of(form)


def check_answers(
    form: StageForm, answers: list[dict[str, Any]], reserved: Collection[str]
) -> list[dict[str, Any]]:
    """The answers to store: those of the form's own questions, none of the ``reserved`` ids (the
    typed fields carry those), every one valid under the form's rules and every required
    question that is not reserved answered. ``PermitRuleError`` with a fixed text otherwise; the
    problems name a question id, never a value."""
    ids = {str(f["id"]) for f in form.fields}
    sent = [str(a.get("q")) for a in answers]
    if any(q not in ids for q in sent):
        raise PermitRuleError(MSG_NOT_A_QUESTION)
    if any(q in reserved for q in sent):
        raise PermitRuleError(MSG_RESERVED)
    if len(set(sent)) != len(sent):
        raise PermitRuleError(MSG_TWICE)
    # nothing here looks a record up or claims a file (a package published before rule K007)
    unchecked = {str(f["id"]) for f in form.fields if f.get("kind") in UNCHECKED_STEP_KINDS}
    if any(q in unchecked for q in sent):
        raise PermitRuleError(MSG_UNCHECKED)
    fields = [dict(f) for f in form.fields if str(f["id"]) not in reserved]
    problems = rules.validate_answers(fields, answers, fmt=form.format_version)
    if problems:
        raise PermitRuleError(f"{MSG_ANSWERS}: " + "; ".join(problems))
    return [{"q": a["q"], "value": a.get("value"), "note": a.get("note")} for a in answers]


__all__ = [
    "MSG_ANSWERS",
    "MSG_NOT_A_QUESTION",
    "MSG_PIN",
    "MSG_RESERVED",
    "MSG_TWICE",
    "MSG_UNCHECKED",
    "check_answers",
    "check_pin",
    "pin_of",
]
