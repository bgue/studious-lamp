"""P2-KIT-S13: the ``Block`` text of a command, and the words a kit module is loaded with."""

from __future__ import annotations

from dataclasses import replace

import pytest
from pydantic import BaseModel, Field, ValidationError
from tl_core.kit.fields import Block
from tl_core.kit.module import module_spec
from tl_core.modules import ModuleLoadError
from tl_mod_scaffold._kit import KIT


class Note(BaseModel):
    text: Block = Field(max_length=10)


@pytest.mark.parametrize(
    ("typed", "kept"), [("a\nb\tc", "a\nb\tc"), ("a\r\nb", "a\nb"), ("abcdefghij", "abcdefghij")]
)
def test_a_block_keeps_newline_and_tab(typed: str, kept: str) -> None:
    assert Note(text=typed).text == kept


@pytest.mark.parametrize("bad", ["\x00", "\x1b", "\u202e", "\r", "\u2028", "\x0b"])
def test_a_block_refuses_control_and_direction_characters(bad: str) -> None:
    with pytest.raises(ValidationError, match="must not hold control"):
        Note(text=f"a{bad}b")


@pytest.mark.parametrize("blank", ["", " ", "\n\t\r\n"])
def test_a_block_refuses_blank_text(blank: str) -> None:
    with pytest.raises(ValidationError, match="must not be blank"):
        Note(text=blank)


@pytest.mark.parametrize("key", ["view_word", "export_word"])
def test_an_unknown_word_stops_the_load_and_names_the_record(key: str) -> None:
    first, *rest = KIT.records
    broken = replace(KIT, records=(replace(first, **{key: "scaffold.nowhere"}), *rest))
    with pytest.raises(ModuleLoadError) as caught:
        module_spec(broken, (), commands="x:y")
    message = str(caught.value)
    assert "'scaffold'" in message and "scaffold.Scaffold" in message
    assert "scaffold.nowhere" in message
