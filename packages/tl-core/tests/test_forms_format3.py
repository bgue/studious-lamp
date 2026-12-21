"""Forms format 3 (P2-SITEFORMS S1): kinds time, signature, record; the key lookup; answers."""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.forms import rules as r
from tl_core.forms.jsonschema import to_json_schema
from tl_core.forms.runner import start
from tl_core.forms.surveyjs import surveyjs_unsupported, to_surveyjs
from tl_core.forms.types import KEYS_2, KEYS_3, KINDS_2, KINDS_3, LOOKUP_TYPES, TemplateRef

ULID = "01HZX3K9Q7M2N4P5R6S8T0V1WA"
OTHER = "01HZX3K9Q7M2N4P5R6S8T0V1WB"


def f(fid: str, kind: str = "text", *, required: bool = True, **kw: Any) -> dict[str, Any]:
    """A format 3 question: the nine base keys plus the three of format 2."""
    base: dict[str, Any] = {
        "id": fid,
        "text": f"field {fid}",
        "kind": kind,
        "required": required,
        "unit": None,
        "min": None,
        "max": None,
        "choices": None,
        "fails_when": None,
        "section": None,
        "help": None,
        "visible_when": None,
    }
    base.update(kw)
    return base


def rec(fid: str = "scaffold", record_type: str = "scaffold.Scaffold") -> dict[str, Any]:
    return f(fid, "record", lookup={"record_type": record_type})


def test_constants_are_the_design() -> None:
    assert KINDS_3 == KINDS_2 + ("time", "signature", "record")
    assert KEYS_3 == KEYS_2 + ("lookup",)
    assert LOOKUP_TYPES == (
        "scaffold.Scaffold",
        "awp.IWP",
        "awp.ScopeItem",
        "permits.Permit",
        "engineering.Tag",
    )
    assert (
        TemplateRef(
            source_type="forms.Template", source_id="x", version=1, fmt=3, content_hash="a" * 64
        ).fmt
        == 3
    )


def test_every_new_kind_and_key_is_accepted() -> None:
    fields = [
        f("started", "time"),
        f("sign", "signature", required=False),
        rec(),
        f(
            "who",
            "text",
            section="Crew",
            help="Name the lead",
            visible_when={"q": "started", "answered": True},
        ),
    ]
    assert r.validate_questions(fields, fmt=3) == []


@pytest.mark.parametrize("record_type", LOOKUP_TYPES)
def test_each_lookup_type_is_accepted(record_type: str) -> None:
    assert r.validate_questions([rec("thing", record_type)], fmt=3) == []


def test_format_1_and_2_unchanged_by_format_3() -> None:
    assert r.validate_questions([f("a", "time")], fmt=2) == ["a: bad kind"]
    assert r.validate_questions([rec()], fmt=2) == [
        "scaffold: unknown key 'lookup'",
        "scaffold: bad kind",
    ]
    assert r.validate_questions([f("a", "text", lookup=None)], fmt=2) == ["a: unknown key 'lookup'"]
    with pytest.raises(ValueError):
        r.validate_questions([f("a")], fmt=4)


@pytest.mark.parametrize(
    ("field", "expect"),
    [
        (
            f("a", "text", lookup={"record_type": "scaffold.Scaffold"}),
            "a: lookup belongs to a record question only",
        ),
        (
            f("a", "time", lookup={"record_type": "scaffold.Scaffold"}),
            "a: lookup belongs to a record question only",
        ),
        (
            rec("a", "documents.Document"),
            "a: lookup record_type is not one of the record types a form may look up",
        ),
        (f("a", "record"), "a: a record question needs a lookup"),
        (f("a", "record", lookup={}), "a: a record question needs a lookup"),
        (f("a", "record", lookup="scaffold.Scaffold"), "a: a record question needs a lookup"),
        (
            f("a", "record", lookup={"record_type": "awp.IWP", "extra": 1}),
            "a: lookup holds record_type only",
        ),
        (f("a", "time", min=0), "a: a time question takes no min"),
        (f("a", "time", unit="h"), "a: a time question takes no unit"),
        (f("a", "signature", max=3), "a: a signature question takes no max"),
        (
            f("a", "record", lookup={"record_type": "awp.IWP"}, min=1),
            "a: a record question takes no min",
        ),
        (f("a", "time", fails_when="no"), "a: a time question takes no fails_when"),
        (f("a", "time", choices=["x"]), "a: choices only on choice or multi questions"),
        (
            f("a", "record", lookup={"record_type": "awp.IWP"}, fails_when="out_of_range"),
            "a: a record question takes no fails_when",
        ),
    ],
)
def test_bad_format_3_fields_are_refused_with_the_field_id(
    field: dict[str, Any], expect: str
) -> None:
    problems = r.validate_questions([field], fmt=3)
    assert expect in problems
    assert all(p.startswith("a: ") for p in problems)


def test_time_answers() -> None:
    fields = [f("t", "time")]
    ok = [{"q": "t", "value": "07:30"}]
    assert r.validate_answers(fields, ok, fmt=3) == []
    for bad in ("24:00", "7:30", "07:60", "0730", 730, None, ""):
        problems = r.validate_answers(fields, [{"q": "t", "value": bad}], fmt=3)
        assert problems == ["t: must be a time as HH:MM from 00:00 to 23:59"], bad
    assert r.validate_answers(fields, [{"q": "t", "value": "23:59"}], fmt=3) == []
    assert r.validate_answers(fields, [{"q": "t", "value": "00:00"}], fmt=3) == []


def test_signature_and_record_answers_are_one_id() -> None:
    fields = [f("s", "signature"), rec("r")]
    good = [{"q": "s", "value": ULID}, {"q": "r", "value": OTHER}]
    assert r.validate_answers(fields, good, fmt=3) == []
    for bad in ("not-an-id", ["x"], [ULID], 5, ULID.lower(), None):
        assert r.validate_answers(fields, [{"q": "s", "value": bad}], fmt=3, partial=True) == [
            "s: must be one signature file id"
        ]
        assert r.validate_answers(fields, [{"q": "r", "value": bad}], fmt=3, partial=True) == [
            "r: must be one record id"
        ]


def test_new_kinds_are_unknown_to_older_answer_checks() -> None:
    fields = [f("t", "time")]
    assert r.validate_answers(fields, [{"q": "t", "value": "07:30"}], fmt=2) == ["t: unknown kind"]


def test_content_hash_carries_the_format() -> None:
    fields = [f("a", "text")]
    assert r.content_hash(fields, fmt=2) != r.content_hash(fields, fmt=3)
    assert r.content_hash(fields, fmt=3) == r.content_hash(fields, fmt=3)


def test_required_new_kinds_must_be_answered() -> None:
    fields = [f("t", "time"), rec("r", "awp.IWP")]
    assert r.validate_answers(fields, [], fmt=3) == ["t: answer required", "r: answer required"]


def test_renderers_do_not_crash_on_the_new_kinds() -> None:
    fields = [f("t", "time"), f("s", "signature"), rec("r"), f("n", "text")]
    model = to_surveyjs(fields, fmt=3)
    names = [e["name"] for e in model["pages"][0]["elements"]]
    assert names == ["t", "n"]
    assert model["pages"][0]["elements"][0]["inputType"] == "time"
    assert surveyjs_unsupported(fields) == ["s", "r"]
    schema = to_json_schema(fields, fmt=3)
    values = {
        b["properties"]["q"]["const"]: b["properties"]["value"] for b in schema["items"]["oneOf"]
    }
    assert values["t"]["pattern"].startswith("^(")
    assert values["s"]["pattern"] == values["r"]["pattern"]


def test_runner_walks_a_format_3_form() -> None:
    fields = [f("t", "time"), rec("r")]
    state = start(fields, fmt=3)
    assert state.fmt == 3
    assert state.at == "t"
