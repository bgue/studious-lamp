"""The fine access words (wave0.md section 2): 22 words, each naming a table word."""

from __future__ import annotations

from pathlib import Path

import pytest
from tl_core.auth.access_words import (
    DEFAULT_ACCESS_WORDS_FILE,
    TABLE_WORDS,
    AccessWordError,
    load_access_words,
    parse_access_words,
    table_word,
)

#: Every word of specs/m3-wbs-cwp.md section 3 (`awp.rollup` there is a job kind, not a word).
AWP = {
    "awp.view": "read",
    "awp.wbs.configure": "controller",
    "awp.path.configure": "controller",
    "awp.cwa.edit": "user",
    "awp.cwp.edit": "user",
    "awp.cwp.release": "controller",
    "awp.cwp.close": "controller",
    "awp.void": "controller",
    "awp.package.edit": "user",
}
#: The words of the IWP commands (P2-I2 S2, S3).
AWP_IWP = {
    "awp.iwp.edit": "user",
    # P2-I2 S3: sign-off, issue and hold
    "awp.iwp.signoff": "controller",
    "awp.iwp.issue": "controller",
    "awp.iwp.hold": "controller",
}
#: The two words of the core constraint (ADR-0024); `awp.constraint.edit` is gone.
CORE_CONSTRAINT = {"core.constraint.edit": "user", "core.constraint.view": "read"}
#: The weekly cycle, progress, closeout and subcontract words and the waive word (P2-I5 S1).
AWP_WEEK = {
    "awp.week.plan": "user",
    "awp.week.commit": "user",
    "awp.week.close": "controller",
    "awp.progress.record": "user",
    "awp.closeout.record": "user",
    "awp.closeout.close": "controller",
    "awp.subcontract.assign": "controller",
    "awp.subcontract.progress": "user",
    "awp.worker.run": "controller",
    "core.constraint.waive": "controller",
}
#: Every word of specs/m4-materials.md section 3.
MATERIALS = {
    "materials.view": "read",
    "materials.library.edit": "controller",
    "materials.item.adopt": "user",
    "materials.location.configure": "controller",
    "materials.po.edit": "user",
    "materials.receive": "user",
    "materials.receipt.decide": "user",
    "materials.void": "controller",
    "materials.move": "user",
    "materials.reserve": "user",
    "materials.adjust": "controller",
    "materials.mto.publish": "controller",
    "materials.mto.assign": "user",
}
#: The three words of QR scan codes (P2-QR S1).
QR = {
    "qr.view": "read",
    "qr.issue": "user",
    "qr.revoke": "controller",
}

#: The four words of the Models module (P2-VP2 S4, and the wrapper word of P2-MOD3 S1; no agent
#: holds one).
MODELS = {
    "models.view": "read",
    "models.register": "user",
    "models.retire": "controller",
    "models.annotate": "user",
}

#: The one word of the correspondence module the RFI create form asks (P2-VP2 T14b).
CORRESPONDENCE = {"correspondence.view": "read"}

#: The seven words of the punch list (P2-PUNCH S1; an assignment is an edit, no assign word), the
#: six of checklists and inspections (P2-INSP S1) and the four of issues (ADR-0050; two are the
#: sign words of route steps, ADR-0051 d3).
QUALITY = {
    "quality.view": "read",
    "quality.issue.raise": "user",
    "quality.issue.edit": "user",
    "quality.issue.void": "controller",
    "quality.instrument.edit": "user",
    "quality.instrument.calibrate": "controller",
    "quality.instrument.fail": "controller",
    "quality.ncr.disposition": "controller",
    "quality.issue.close": "controller",
    "quality.punch.raise": "user",
    "quality.punch.edit": "user",
    "quality.punch.clear": "user",
    "quality.punch.verify": "controller",
    "quality.punch.reopen": "controller",
    "quality.punch.void": "controller",
    "quality.checklist.edit": "user",
    "quality.checklist.publish": "controller",
    "quality.inspection.plan": "user",
    "quality.inspection.record": "user",
    "quality.inspection.verify": "controller",
    "quality.inspection.cancel": "controller",
}
#: The twelve words of the requisitions module (P2-I4A S1): approval is one word, no chain.
REQUISITIONS = {
    "requisitions.view": "read",
    "requisitions.raise": "user",
    "requisitions.edit": "user",
    "requisitions.cancel": "user",
    "requisitions.approve": "controller",
    "requisitions.reject": "controller",
    "requisitions.schedule": "controller",
    "requisitions.assign": "controller",
    "requisitions.start": "user",
    "requisitions.complete": "user",
    "requisitions.close": "controller",
    "requisitions.fulfil": "user",
}
#: The twelve words of the permits module (P2-PTW S1).
PERMITS = {
    "permits.view": "read",
    "permits.request": "user",
    "permits.revalidate": "user",
    "permits.suspend": "user",
    "permits.handback": "user",
    "permits.signon": "user",
    "permits.isolation.apply": "user",
    "permits.gastest.record": "user",
    "permits.approve": "controller",
    "permits.issue": "controller",
    "permits.resume": "controller",
    "permits.close": "controller",
    "permits.isolation.verify": "controller",
}
#: The eight words of the forms module (P2-FORMS S2); `svc:intake` holds none.
FORMS = {
    "forms.view": "read",
    "forms.template.edit": "user",
    "forms.template.publish": "controller",
    "forms.submit": "user",
    "forms.review": "controller",
    "forms.void": "controller",
    "forms.intake.issue": "controller",
    "forms.intake.review": "controller",
    "forms.distribute": "controller",
}
#: The two words of certified schedules (P2-SCH2 S1); the six commands keep their coarse words.
SCHEDULE = {"schedule.view": "read", "schedule.certify": "controller"}
GOOD = "version: 1\nwords:\n  awp.view: read\n  awp.cwp.edit: user\n"

#: The ten words of the scaffold module (P2-I4B S1): the green tag is the one controller word.
SCAFFOLD = {
    "scaffold.view": "read",
    "scaffold.register": "user",
    "scaffold.design": "user",
    "scaffold.erect": "user",
    "scaffold.inspect": "user",
    "scaffold.tag.green": "controller",
    "scaffold.release": "user",
    "scaffold.modify": "user",
    "scaffold.dismantle": "user",
    "scaffold.remove": "user",
}

#: The seven words of travelers and the four of assignments (P2-RT1 S2, ADR-0040; the void word,
#: ADR-0051). Neither confirm word implies the other.
ROUTE = {
    "route.view": "read",
    "route.traveler.create": "user",
    "route.step.record": "user",
    "route.step.hold": "user",
    "route.step.confirm": "controller",
    "route.step.waive": "controller",
    "route.traveler.void": "controller",
    "route.traveler.reconfigure": "controller",
}
ASSIGN = {
    "assign.view": "read",
    "assign.offer": "user",
    "assign.accept": "user",
    "assign.confirm": "controller",
}
#: The eight words of the technical register (P2-REGISTER S1, owner item A-REG-3): one read word,
#: one user word (create) and six controller acts. Every command is `excluded:reserved`.
TECHREG = {
    "techreg.view": "read",
    "techreg.item.create": "user",
    "techreg.item.revise": "controller",
    "techreg.item.void": "controller",
    "techreg.item.classify": "controller",
    "techreg.import": "controller",
    "techreg.sample.select": "controller",
    "techreg.export": "controller",
}
#: The slice 1 words of completions (P2-COMPLETIONS S2, ADR-0090 decision 11).
COMPLETIONS = {
    "completions.view": "read",
    "completions.system.edit": "user",
    "completions.cert.sign": "controller",
}
#: The crew word (P2-RT2A S2, ADR-0070 decision 1).
CREW = {"assign.crew.manage": "controller"}
CHANNEL = {
    "channel.view": "controller",
    "channel.bind": "user",
    "channel.end": "controller",
    "channel.relay.send": "user",
    "channel.relay.optin": "user",
}


def test_the_shipped_table_loads_every_listed_word() -> None:
    words = load_access_words()
    expected = (
        len(AWP)
        + len(AWP_IWP)
        + len(CORE_CONSTRAINT)
        + len(MATERIALS)
        + len(QUALITY)
        + len(AWP_WEEK)
        + len(REQUISITIONS)
        + len(QR)
        + len(PERMITS)
        + len(FORMS)
        + len(SCAFFOLD)
        + len(MODELS)
        + len(SCHEDULE)
        + len(CORRESPONDENCE)
        + len(ROUTE)
        + len(ASSIGN)
        + len(CHANNEL)
        + len(TECHREG)
        + len(COMPLETIONS)
        + len(CREW)
    )
    assert len(words) == expected
    assert words["correspondence.view"] == "read"
    assert table_word("correspondence.view") == "read"
    assert "awp.constraint.edit" not in words


def test_every_word_of_the_two_module_specs_is_present_with_its_table_word() -> None:
    words = load_access_words()
    for word, table in {
        **AWP,
        **AWP_IWP,
        **CORE_CONSTRAINT,
        **MATERIALS,
        **QUALITY,
        **AWP_WEEK,
        **REQUISITIONS,
        **QR,
        **PERMITS,
        **FORMS,
        **SCAFFOLD,
        **MODELS,
        **SCHEDULE,
        **CORRESPONDENCE,
        **ROUTE,
        **ASSIGN,
        **CHANNEL,
        **TECHREG,
        **COMPLETIONS,
        **CREW,
    }.items():
        assert words.get(word) == table, word


def test_every_word_names_one_of_the_three_table_words() -> None:
    assert TABLE_WORDS == ("read", "user", "controller")
    assert set(load_access_words().values()) <= set(TABLE_WORDS)


def test_table_word_maps_fine_words_and_returns_a_table_word_unchanged() -> None:
    assert table_word("awp.cwp.release") == "controller"
    assert table_word("awp.view") == "read"
    assert table_word("materials.receive") == "user"
    for word in TABLE_WORDS:
        assert table_word(word) == word


def test_an_unknown_word_is_refused_fail_closed() -> None:
    for word in ("awp.cwp.teleport", "approve", ""):
        with pytest.raises(AccessWordError):
            table_word(word)


def test_the_loaded_table_is_read_only() -> None:
    with pytest.raises(TypeError):
        load_access_words()["awp.view"] = "controller"  # type: ignore[index]


def test_an_unknown_table_word_raises() -> None:
    with pytest.raises(AccessWordError, match="not one of"):
        parse_access_words("version: 1\nwords:\n  awp.view: approve\n")


def test_a_duplicate_word_raises() -> None:
    with pytest.raises(AccessWordError, match="twice"):
        parse_access_words("version: 1\nwords:\n  awp.view: read\n  awp.view: user\n")


@pytest.mark.parametrize(
    "text",
    [
        "version: 2\nwords:\n  awp.view: read\n",
        "version: 1\nwords: {}\n",
        "version: 1\nwords:\n  awp.view: read\nextra: 1\n",
        "version: 1\nwords:\n  AWP.View: read\n",
        "version: 1\nwords:\n  view: read\n",
        "version: 1\nwords:\n  user: user\n",
        "- a\n- list\n",
        "version: [unclosed",
    ],
)
def test_a_file_of_another_shape_raises(text: str) -> None:
    with pytest.raises(AccessWordError):
        parse_access_words(text)


def test_a_good_text_parses_and_a_file_path_loads(tmp_path: Path) -> None:
    assert dict(parse_access_words(GOOD)) == {"awp.view": "read", "awp.cwp.edit": "user"}
    path = tmp_path / "words.yaml"
    path.write_text(GOOD, encoding="utf-8")
    assert load_access_words(path) == parse_access_words(GOOD)


def test_a_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(AccessWordError, match="cannot read"):
        load_access_words(tmp_path / "missing.yaml")


def test_the_default_file_is_the_one_under_schema_settings() -> None:
    assert DEFAULT_ACCESS_WORDS_FILE.parts[-3:] == ("schema", "settings", "access-words.yaml")
