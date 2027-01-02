"""A legacy load's plan knows the rule on record ids (P2-READY S3b, G2)."""

from __future__ import annotations

import pytest
from pydantic import BaseModel
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_engineering.imports import apply as engineering_apply
from tl_mod_legacy.errors import LoadRefusedError
from tl_mod_legacy.testing import ADMIN, PROJECT, LegacyWorld

ID = new_ulid()
TAG_HEADER = "TAG NO,SERVICE,TYPE,SIZE (IN),MATERIAL,MFR,FAIL,FAT WITNESS,P&ID,REMARKS,ISSUED"
DOC_HEADER = (
    "DOC NO,TITLE,DOC TYPE,DISCIPLINE,ORIGINATOR,REV,STATUS,REV DATE,FILE PATH,CHECKED BY,REMARKS"
)


def tag_file(bad: str = "Service two") -> bytes:
    rows = [
        f"47-FV-100{n},{service},CV,4,316,Acme,FC,,PID-4701,,2024-03-01"
        for n, service in ((1, "Service one"), (2, bad), (3, "Service three"))
    ]
    return ("\n".join([TAG_HEADER, *rows]) + "\n").encode()


def doc_file(bad: str) -> bytes:
    rows = [
        f"{number},{title},ISOMETRIC,PIPING,,,,,,,"
        for number, title in (("ISO-0901", "One"), ("ISO-0902", bad), ("ISO-0903", "Three"))
    ]
    return ("\n".join([DOC_HEADER, *rows]) + "\n").encode()


@pytest.mark.parametrize(
    ("loader", "data", "column"),
    [
        ("test-tags", tag_file(f"Skid {ID}"), "SERVICE"),
        ("test-docs", doc_file(f"See {ID}"), "TITLE"),
    ],
)
def test_the_plan_names_the_line_and_the_load_writes_the_other_two(
    world: LegacyWorld, loader: str, data: bytes, column: str
) -> None:
    run = world.open(loader, "file.csv", data)
    world.service.extract(PROJECT, run.id, actor=ADMIN)
    world.service.profile(PROJECT, run.id, actor=ADMIN)
    planned, plan = world.service.plan(PROJECT, run.id, actor=ADMIN)
    assert plan.invalid == [(3, f"{column}: {MSG_RECORD_ID}")]
    assert (planned.plan_new, planned.plan_invalid) == (2, 1)
    done = world.service.load(PROJECT, run.id, actor=ADMIN)
    assert (done.created, done.skipped_invalid) == (2, 1)


class _Number(BaseModel):
    number: int


def test_a_command_the_model_refuses_is_a_recorded_clean_failure(
    world: LegacyWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = world.through_plan("test-tags", "file.csv", tag_file())

    def refused(*args: object, **more: object) -> None:
        _Number.model_validate({"number": "a secret cell"})

    monkeypatch.setattr(engineering_apply, "apply_plan", refused)
    with pytest.raises(LoadRefusedError, match="number: Input should be") as caught:
        world.service.load(PROJECT, run.id, actor=ADMIN)
    assert "secret" not in str(caught.value)
    assert world.run(run.id).state == "Planned"
    failed = world.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'LoadRun.Failed'",
        i=run.id,
    )
    assert len(failed) == 1 and "secret" not in str(failed[0]["payload"])
