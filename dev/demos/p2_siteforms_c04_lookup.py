"""P2-SITEFORMS clause 4, lookup (unit U3: the check and the display of a ``record`` question).

``daily-prestart`` asks for a scaffold by its id. Submitted as ``cbrooks``, a record of another
type and an id that names nothing are refused with one text,
``no record <given> found for you``, which differs between the refusals only by the id that was
given: a refusal never tells a record that is hidden from one that is missing. An id the submitter
and every reader of the submission may read is accepted, and the submission is shown with the
scaffold's key beside the id (``lookups`` of ``GET /forms/submissions/<key>``).

The seed holds one scaffold, about a readable work package, so the "hidden scaffold" and the
"not available once it is hidden" legs are not run here: no demo command makes a scaffold's subject
restricted, and the unit tests (``test_lookup_check.py``) build it with the forms test world. The
refusal text and its check are the same code for a hidden record and a missing one.

Run from ``dev/demos``; the clause reads the helpers of clause 3.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from p2_siteforms_c03_distribute import (
    ensure_prestart,
    prestart_answers,
    scaffold_ids,
)
from p2_siteforms_world import FORM_CODES, PEOPLE, PROJECT, SCOPE, World, check

REFUSAL = "no record {given} found for you"


def _template(world: World) -> str:
    found = world.rows(
        "SELECT t.id FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "WHERE t.form_code = :c AND r.status = 'Published'",
        c=FORM_CODES["prestart"],
    )
    check(len(found) >= 1, "daily-prestart is Published")
    return str(found[0]["id"])


def _error(body: Any) -> str:
    return str(body.get("detail", body)) if isinstance(body, dict) else str(body)


def leg_u3() -> str:
    world = World()
    try:
        ensure_prestart(world)
        template = _template(world)
        who = world.api(PEOPLE["web_foreman"])
        scaffolds = scaffold_ids(world)
        check(len(scaffolds) >= 1, "the project holds a scaffold")
        texts: list[str] = []
        other = world.scalar(
            "SELECT id FROM cur_core_record WHERE type <> 'scaffold.Scaffold' AND scope = :s "
            "AND NOT voided ORDER BY key LIMIT 1",
            s=SCOPE,
        )
        made_up = scaffolds[0][:-1] + ("0" if scaffolds[0][-1] != "0" else "1")
        for given in (str(other), made_up):
            status, body = who.command(
                "SubmitForm", SCOPE, template_id=template, answers=prestart_answers(given)
            )
            check(
                status in (400, 409, 422),
                f"{given!r} as the scaffold is refused (answered {status})",
            )
            text = _error(body)
            check(
                REFUSAL.format(given=given) in text,
                f"the refusal of {given!r} is the one text of the lookup check",
            )
            texts.append(text.replace(given, "<id>"))
        check(
            len(set(texts)) == 1, "a record of another type and a made-up id differ only by the id"
        )
        sent = who.ok(
            "SubmitForm", SCOPE, template_id=template, answers=prestart_answers(scaffolds[0])
        )
        status, detail = who.get(f"/forms/submissions/{sent['key']}", project=PROJECT)
        check(status == 200, f"the submission {sent['key']} is read (answered {status})")
        shown = detail.get("lookups", {})
        key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=scaffolds[0])
        check(
            shown.get("scaffold") == key,
            f"the submission shows the scaffold by its key {key}, not by its id",
        )
    finally:
        world.close()
    return (
        f"daily-prestart: a wrong-type and a made-up scaffold id are refused with one "
        f"text; the scaffold {key} is accepted and shown by its key"
    )


def lookup() -> str:
    legs = [
        fn for name, fn in sorted(globals().items()) if name.startswith("leg_") and callable(fn)
    ]
    return "; ".join(leg() for leg in legs)


CLAUSES: dict[str, Callable[[], str]] = {"lookup": lookup}
