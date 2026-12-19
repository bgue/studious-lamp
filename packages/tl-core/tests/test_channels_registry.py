"""The channel adapter registry (P2-FIELD-S1)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from tl_core.channels import registry
from tl_core.channels.registry import ChannelLoadError, fakes_allowed, load_channels
from tl_core.channels.types import (
    MAX_ADAPTERS,
    ChannelAdapter,
    ChannelCapabilities,
    ChannelRequest,
    DeliveryStatus,
    InboundInteraction,
    InboundMessage,
    OutboundMessage,
    SendReceipt,
)


class Adapter:
    def __init__(self, name: str, *, edit: bool = False) -> None:
        self.name = name
        self.capabilities = ChannelCapabilities(
            address_kind="phone_e164", rooms=("direct",), max_body_chars=160, edit=edit
        )

    def send(self, message: OutboundMessage) -> SendReceipt:
        raise NotImplementedError

    def parse_inbound(self, request: ChannelRequest) -> InboundMessage | InboundInteraction | None:
        return None

    def parse_status(self, request: ChannelRequest) -> DeliveryStatus | None:
        return None


class EditingAdapter(Adapter):
    def edit(self, receipt: SendReceipt, message: OutboundMessage) -> SendReceipt:
        return receipt


class Entry:
    def __init__(self, name: str, factory: Callable[[], Any]) -> None:
        self.name = name
        self._factory = factory
        self.loads = 0

    def load(self) -> Callable[[], Any]:
        self.loads += 1
        return self._factory


def entry(name: str, adapter_name: str | None = None) -> Entry:
    return Entry(name, lambda: Adapter(adapter_name or name))


def load(*entries: Entry, **kw: Any) -> dict[str, ChannelAdapter]:
    return load_channels(entries, **kw)  # type: ignore[arg-type]


def test_an_empty_group_loads_as_empty() -> None:
    assert load() == {}


def test_adapters_are_keyed_by_name_and_sorted() -> None:
    found = load(entry("zeta"), entry("alpha"))
    assert list(found) == ["alpha", "zeta"]
    assert isinstance(found["alpha"], ChannelAdapter)


def test_two_adapters_with_one_name_are_refused() -> None:
    with pytest.raises(ChannelLoadError, match="twice"):
        load(entry("alpha"), entry("alpha"))


def test_a_result_that_does_not_satisfy_the_protocol_is_refused() -> None:
    with pytest.raises(ChannelLoadError, match="ChannelAdapter"):
        load(Entry("alpha", lambda: object()))


def test_an_adapter_named_differently_from_its_entry_point_is_refused() -> None:
    with pytest.raises(ChannelLoadError, match="entry-point name"):
        load(entry("alpha", "beta"))


@pytest.mark.parametrize("name", ["A-upper", "x", "1abc", "has_underscore", "a" * 33, ""])
def test_an_entry_point_name_outside_the_pattern_is_refused(name: str) -> None:
    with pytest.raises(ChannelLoadError, match="not valid"):
        load(entry(name))


def test_capabilities_must_be_a_capabilities_record() -> None:
    bad = Adapter("alpha")
    bad.capabilities = object()  # type: ignore[assignment]
    with pytest.raises(ChannelLoadError, match="ChannelCapabilities"):
        load(Entry("alpha", lambda: bad))


def test_edit_exists_exactly_when_the_capability_says_so() -> None:
    assert "alpha" in load(Entry("alpha", lambda: EditingAdapter("alpha", edit=True)))
    with pytest.raises(ChannelLoadError, match="edit"):
        load(Entry("alpha", lambda: Adapter("alpha", edit=True)))
    with pytest.raises(ChannelLoadError, match="edit"):
        load(Entry("alpha", lambda: EditingAdapter("alpha", edit=False)))


def test_a_plugin_that_fails_to_load_is_an_error_with_the_type_only() -> None:
    def boom() -> Any:
        raise RuntimeError("secret detail")

    with pytest.raises(ChannelLoadError) as info:
        load(Entry("alpha", boom))
    assert "RuntimeError" in str(info.value) and "secret" not in str(info.value)


def test_more_than_the_maximum_adapters_is_refused() -> None:
    many = [entry(f"ad{i:02}") for i in range(MAX_ADAPTERS)]
    assert len(load(*many)) == MAX_ADAPTERS
    with pytest.raises(ChannelLoadError, match="more than"):
        load(*many, entry("zz-extra"))


def test_a_fake_adapter_is_refused_without_the_dev_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(registry.FAKES_ENV, raising=False)
    with pytest.raises(ChannelLoadError, match="dev flag"):
        load(entry("fake-x"))
    with pytest.raises(ChannelLoadError, match="dev flag"):
        load(entry("real"), entry("fake-x"), allow_fakes=False)


def test_a_fake_adapter_is_not_even_loaded_without_the_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(registry.FAKES_ENV, raising=False)
    touched: list[str] = []

    def factory() -> Any:
        touched.append("loaded")
        return Adapter("fake-x")

    fake = Entry("fake-x", factory)
    with pytest.raises(ChannelLoadError):
        load(fake)
    with pytest.raises(ChannelLoadError):
        load(fake, allow_fakes=False)
    assert fake.loads == 0  # entry.load() imports the plugin module: never without the flag
    assert touched == []
    assert "fake-x" in load(fake, allow_fakes=True)
    assert fake.loads == 1 and touched == ["loaded"]


def test_a_fake_adapter_loads_with_allow_fakes_true(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(registry.FAKES_ENV, raising=False)
    assert list(load(entry("fake-x"), entry("real"), allow_fakes=True)) == ["fake-x", "real"]


def test_a_fake_adapter_loads_with_the_env_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(registry.FAKES_ENV, "1")
    assert fakes_allowed() is True
    assert "fake-x" in load(entry("fake-x"))
    with pytest.raises(ChannelLoadError):
        load(entry("fake-x"), allow_fakes=False)


def test_the_dev_flag_is_off_by_default_and_only_the_value_one_turns_it_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert registry.FAKES_ENV == "TL_CHANNEL_FAKES"
    monkeypatch.delenv(registry.FAKES_ENV, raising=False)
    assert fakes_allowed() is False
    for value in ("", "0", "true", "yes", "2"):
        monkeypatch.setenv(registry.FAKES_ENV, value)
        assert fakes_allowed() is False, value
        with pytest.raises(ChannelLoadError):
            load(entry("fake-x"))


def test_a_name_that_merely_contains_fake_is_not_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(registry.FAKES_ENV, raising=False)
    assert "unfake-sms" in load(entry("unfake-sms"))


def test_the_default_group_is_read_from_the_entry_points_without_the_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The testkit table names modules that land with the fakes; a group holding only
    # ``fake-*`` entries is refused (flag off) before any of them is imported.
    monkeypatch.delenv(registry.FAKES_ENV, raising=False)
    try:
        assert isinstance(load_channels(), dict)
    except ChannelLoadError as exc:
        assert "dev flag" in str(exc)


# F1: every read of the plugin is inside the one error type
class RaisingName(Adapter):
    @property  # type: ignore[override]
    def name(self) -> str:
        raise RuntimeError("secret name detail")

    @name.setter
    def name(self, value: str) -> None:
        pass


class RaisingCapabilities(Adapter):
    @property  # type: ignore[override]
    def capabilities(self) -> ChannelCapabilities:
        raise RuntimeError("secret caps detail")

    @capabilities.setter
    def capabilities(self, value: ChannelCapabilities) -> None:
        pass


class RaisingEdit(Adapter):
    @property
    def edit(self) -> Any:
        raise RuntimeError("secret edit detail")


class RaisingSend(Adapter):
    @property  # type: ignore[override]
    def send(self) -> Any:  # pyright: ignore[reportIncompatibleMethodOverride]
        raise RuntimeError("secret send detail")


@pytest.mark.parametrize("cls", [RaisingName, RaisingCapabilities, RaisingEdit, RaisingSend])
def test_a_property_that_raises_is_one_load_error_without_its_text(cls: type[Adapter]) -> None:
    with pytest.raises(ChannelLoadError) as info:
        load(Entry("alpha", lambda: cls("alpha")))
    assert "RuntimeError" in str(info.value) and "secret" not in str(info.value)


@pytest.mark.parametrize("method", ["send", "parse_inbound", "parse_status"])
@pytest.mark.parametrize("bad", [1, "send", object()])
def test_a_protocol_method_that_is_not_callable_is_refused(method: str, bad: Any) -> None:
    broken = Adapter("alpha")
    setattr(broken, method, bad)
    with pytest.raises(ChannelLoadError, match=f"{method} must be callable"):
        load(Entry("alpha", lambda: broken))


def test_a_protocol_method_set_to_none_is_refused() -> None:
    broken = Adapter("alpha")
    broken.send = None  # type: ignore[assignment,method-assign]
    with pytest.raises(ChannelLoadError):
        load(Entry("alpha", lambda: broken))


def test_a_callable_object_is_an_acceptable_method() -> None:
    ok = Adapter("alpha")
    ok.send = lambda message: None  # type: ignore[assignment,method-assign,misc,return-value]
    assert "alpha" in load(Entry("alpha", lambda: ok))


# F4: an adapter may not declare a confirm word or the stop-work verb
@pytest.mark.parametrize("word", ["Y", "YES", "NO", "HALT", "halt", "yes", "ＹＥＳ"])
def test_an_adapter_declaring_a_confirm_word_or_halt_is_refused(word: str) -> None:
    bad = Adapter("alpha")
    bad.capabilities = ChannelCapabilities(
        address_kind="chat_user_id", rooms=("direct",), max_body_chars=160,
        reserved_optout_words=("LEAVE", word),
    )  # fmt: skip
    with pytest.raises(ChannelLoadError, match="reserved_optout_words"):
        load(Entry("alpha", lambda: bad))


def test_an_adapter_declaring_its_own_words_loads() -> None:
    ok = Adapter("alpha")
    ok.capabilities = ChannelCapabilities(
        address_kind="chat_user_id", rooms=("direct",), max_body_chars=160,
        reserved_optout_words=("LEAVE", "ABANDON"),
    )  # fmt: skip
    assert "alpha" in load(Entry("alpha", lambda: ok))
