"""P2-VP2 S1 (FRAG-0): the fragment parser beyond the vector file."""

from __future__ import annotations

import json
import pickle
import random
import re
from pathlib import Path

import pytest
from tl_core.locators import fragment as fr
from tl_core.util import new_ulid

TEXT = "That location is not available."
ROOT = next(
    p
    for p in Path(__file__).resolve().parents
    if (p / "docs").is_dir() and (p / "pyproject.toml").is_file()
)
VECTORS = ROOT / "docs/reference/viewer-contract/fragment-vectors.json"
GID_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_$"
D = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
EXAMPLES = [
    v["input"]
    for v in json.loads(VECTORS.read_text(encoding="utf-8"))["accept"]
    if v["id"].startswith("ex")
]


def _gid(rng: random.Random) -> str:
    return rng.choice("0123") + "".join(rng.choice(GID_ALPHABET) for _ in range(21))


def _num(rng: random.Random, lo: int = 0, hi: int = 1000) -> str:
    """A number in its one spelling: no trailing zero in the fraction, no negative zero."""
    whole = rng.randint(lo, hi)
    frac = rng.choice(["", "", "5", "25", "125", "0625", "1", "9999"])
    if whole == 0 and lo < 0:
        whole = 1
    return f"{whole}.{frac}" if frac else str(whole)


def _valid(rng: random.Random) -> str:
    rev = rng.choice(["~", new_ulid()])
    if rng.random() < 0.3:
        parts = []
        if rng.random() < 0.7:
            parts.append(f"p={rng.randint(1, 9999)}")
            if rng.random() < 0.7:
                x0, y0 = rng.choice(["0", "0.25", "0.5"]), rng.choice(["0", "0.125"])
                parts.append(f"r={x0},{y0},{rng.choice(['0.75', '1'])},{rng.choice(['0.5', '1'])}")
        return f"tlf:1/d/{new_ulid()}@{rev}" + ("?" + "&".join(parts) if parts else "")
    parts = []
    if rng.random() < 0.5:
        parts.append(f"s={new_ulid()}")
    if rng.random() < 0.6:
        n = rng.randint(1, 200)
        parts.append("e=" + ".".join(dict.fromkeys(_gid(rng) for _ in range(n))))
    if rng.random() < 0.5:
        lows = [_num(rng, -500, 0) for _ in range(3)]
        parts.append("b=" + ",".join(lows + [str(int(float(x)) + 1000) for x in lows]))
    if rng.random() < 0.5:
        vec = [_num(rng, -500, 500) for _ in range(9)]
        if rng.random() < 0.5:
            parts.append("c=p," + ",".join(vec) + f",{rng.randint(1, 179)}")
        else:
            parts.append("c=o," + ",".join(vec) + f",{_num(rng, 1, 500)}")
    return f"tlf:1/m/{new_ulid()}@{rev}" + ("?" + "&".join(parts) if parts else "")


def test_generated_valid_fragments_round_trip() -> None:
    rng = random.Random(7)
    kinds = set()
    for _ in range(300):
        text = _valid(rng)
        frag = fr.parse_fragment(text)
        kinds.add(type(frag))
        assert fr.print_fragment(frag) == text
        assert fr.parse_fragment(fr.print_fragment(frag)) == frag
    assert kinds == {fr.ModelFragment, fr.DrawingFragment}


def test_random_strings_raise_only_fragment_error_or_reprint_stably() -> None:
    rng = random.Random(11)
    pool = "tlf:1/md@~?&=.,-0123456789abcxyzGE$_% \t\n\x00\x7fé中\ud800"
    cases: list[str] = []
    for _ in range(600):
        cases.append("".join(rng.choice(pool) for _ in range(rng.randint(0, 80))))
    for _ in range(400):
        cases.append("".join(chr(rng.randint(0, 0x2FFF)) for _ in range(rng.randint(0, 60))))
    for _ in range(1000):
        base = list(rng.choice(EXAMPLES))
        for _ in range(rng.randint(1, 4)):
            op = rng.choice("dir")
            i = rng.randrange(len(base) + 1)
            if op == "d" and base:
                del base[min(i, len(base) - 1)]
            elif op == "i":
                base.insert(i, rng.choice(pool))
            elif base:
                base[min(i, len(base) - 1)] = rng.choice(pool)
        cases.append("".join(base))
    assert len(cases) == 2000
    parsed = 0
    for text in cases:
        try:
            frag = fr.parse_fragment(text)
        except fr.FragmentError as err:
            assert err.reason in fr.REASONS
            continue
        parsed += 1
        assert fr.print_fragment(frag) == text
    assert parsed < len(cases)


@pytest.mark.parametrize("n", [6001, 100_000])
def test_over_length_is_too_long(n: int) -> None:
    with pytest.raises(fr.FragmentError) as err:
        fr.parse_fragment("é" * n)
    assert err.value.reason == "too_long"


def test_adversarial_long_run_is_refused_not_hung() -> None:
    with pytest.raises(fr.FragmentError) as err:
        fr.parse_fragment("tlf:1/m/" + "a" * 5000)
    assert err.value.reason == "bad_doc"
    with pytest.raises(fr.FragmentError) as err2:
        fr.parse_fragment(f"tlf:1/m/{D}@~?e=" + "a" * 5000)
    assert err2.value.reason == "bad_id"


def test_no_pattern_has_a_nested_quantifier() -> None:
    src = (Path(fr.__file__)).read_text(encoding="utf-8")
    for pattern in re.findall(r're\.compile\(r"([^"]*)"\)', src):
        assert not re.search(r"[+*]\)[+*{]|\}\)[+*{]", pattern), pattern


def test_one_text_for_every_reason() -> None:
    for reason in sorted(fr.REASONS):
        err = fr.FragmentError(reason)
        assert str(err) == TEXT and err.reason == reason
        assert str(pickle.loads(pickle.dumps(err))) == TEXT
        assert pickle.loads(pickle.dumps(err)).reason == reason
    with pytest.raises(ValueError):
        fr.FragmentError("not a reason")
    assert issubclass(fr.FragmentError, ValueError)


def test_a_ledger_issued_id_is_accepted_everywhere_an_id_goes() -> None:
    doc, rev, scope = new_ulid(), new_ulid(), new_ulid()
    text = f"tlf:1/m/{doc}@{rev}?s={scope}"
    frag = fr.parse_fragment(text)
    assert isinstance(frag, fr.ModelFragment)
    assert (frag.doc, frag.rev, frag.scope) == (doc, rev, scope)
    assert fr.print_fragment(frag) == text


def test_the_vector_file_names_no_viewer_library() -> None:
    text = VECTORS.read_text(encoding="utf-8").lower()
    assert "xeokit" not in text and "web-ifc" not in text and "webifc" not in text
    src = Path(fr.__file__).read_text(encoding="utf-8").lower()
    assert "xeokit" not in src and "web-ifc" not in src


def _respellings(x: str) -> list[str]:
    return [x + "0" if "." in x else x + ".0", "0" + x.lstrip("-"), x + "e0", "+" + x]


def test_a_respelled_number_is_refused_and_no_number_is_rewritten() -> None:
    rng = random.Random(3)
    for _ in range(40):
        text = f"tlf:1/m/{D}@~?b={_num(rng, 1, 9)},0,0,100,100,100"
        assert fr.print_fragment(fr.parse_fragment(text)) == text
        first = text.split("b=")[1].split(",")[0]
        for bad in _respellings(first):
            with pytest.raises(fr.FragmentError) as err:
                fr.parse_fragment(text.replace(f"b={first},", f"b={bad},", 1))
            assert err.value.reason == "bad_number", bad


def test_every_accepted_vector_text_is_never_rewritten() -> None:
    for v in json.loads(VECTORS.read_text(encoding="utf-8"))["accept"]:
        assert fr.print_fragment(fr.parse_fragment(v["input"])) == v["input"]


def test_print_refuses_a_fragment_that_would_not_parse_back() -> None:
    with pytest.raises(fr.FragmentError):
        fr.print_fragment(
            fr.DrawingFragment(doc=D, rev="~", page=None, region=("0", "0", "1", "1"))
        )
    with pytest.raises(fr.FragmentError):
        fr.print_fragment(
            fr.ModelFragment(
                doc=D,
                rev="~",
                scope=None,
                elements=(),
                box=("1", "1", "1", "0", "0", "0"),
                camera=None,
            )
        )


def test_double_fault_reasons_are_stable() -> None:
    cases = [
        ("tlf:2/m/%\u00e9", "bad_char"),
        ("tlf:2/m/%", "percent"),
        ("tlf:1/m/bad@bad?x", "bad_doc"),
        (f"tlf:1/m/{D}@bad?x", "bad_rev"),
        (f"tlf:1/m/{D}@~?x=1&s", "malformed"),
        (f"tlf:1/m/{D}@~?e=bad&s={D}", "key_order"),
        (f"tlf:1/d/{D}@~?r=1,1,0,0&p=0", "key_order"),
    ]
    for text, reason in cases:
        with pytest.raises(fr.FragmentError) as err:
            fr.parse_fragment(text)
        assert err.value.reason == reason, text
