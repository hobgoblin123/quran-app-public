import copy
import json

import build_text as bt
import pytest

SRC = bt.load()
FINAL = bt.build(SRC)  # the text as it ships
SRC.stop_verdicts = []  # the tests of the machinery start with every difference open
CLEAN = bt.build(SRC)
PARA_STARTS = (
    "1:1 2:142 2:253 3:92 4:24 4:148 5:83 6:111 7:88 8:41 9:94 11:6 12:53 15:2 17:1 "
    "18:75 21:1 23:1 25:21 27:60 29:45 33:31 36:22 39:32 41:47 46:1 51:31 58:1 67:1 78:1"
).split()

FAULTS = [
    "ayah mark removed",
    "bismillah changed",
    "correction old does not match",
    "kasra removed",
    "words swapped",
    "word dropped",
    "alef added",
    "stop sign removed",
    "stop sign moved",
    "stop sign swapped",
    "consonant changed",
    "sajdah removed",
    "ruku removed",
    "page first line moved",
    "unknown character",
    "zero width space",
    "word dropped after parsing",
]


def test_every_named_fault_is_planted():
    assert [name for name, _, _ in bt.FAULTS] == FAULTS


@pytest.mark.parametrize("name", FAULTS)
def test_fault_is_caught(name):
    check, plant = next((c, p) for n, c, p in bt.FAULTS if n == name)
    assert bt.new_problems(SRC, check, plant, CLEAN), f"{check} did not catch: {name}"


def test_clean_text_passes_everything_but_open_stops():
    result = CLEAN
    assert {k: v for k, v in result.problems.items() if v} == {}
    assert result.open_stops


def test_shape():
    book = CLEAN.book
    assert len(book["surahs"]) == 114
    assert sum(len(s["ayahs"]) for s in book["surahs"]) == 6236
    assert [s["n"] for s in book["surahs"] if not s["bismillah"]] == [9]
    assert [f"{p['s']}:{p['a']}" for p in book["paras"]] == PARA_STARTS
    assert len(book["sajdahs"]) == 15 and book["sajdahs"][0] == [7, 206]
    assert book["surahs"][0]["ayahs"][5]["s"] == "\u08e2\u06d9"
    assert book["paras"][13]["ar"].startswith("\u0631\u064f\u0628\u064e")


def test_para_name_drops_the_doubling_that_joins_it_to_the_ayah_before():
    assert CLEAN.book["paras"][4]["ar"].startswith("\u0648\u064e")


def test_self_test_passes():
    assert bt.self_test(SRC) == []


def with_verdicts(verdicts):
    src = copy.copy(SRC)
    src.stop_verdicts = verdicts
    return bt.build(src)


def test_open_stops_become_final_text():
    """Every open difference given final = King Fahd's signs must leave none open."""
    opened = CLEAN.open_stops
    verdicts = [dict(d, final=d["kfc"]) for d in opened]
    done = with_verdicts(verdicts)
    assert done.open_stops == []
    # King Fahd has signs our font lacks and no sajdah sign at 22:77: those checks must speak up
    assert {k for k, v in done.problems.items() if v} <= {"signs", "chars"}
    assert done.problems["signs"] == ["22:77: no sajdah sign"]
    assert done.book != CLEAN.book


def test_keeping_ours_changes_nothing():
    opened = CLEAN.open_stops
    done = with_verdicts([dict(d, final=d["ours"]) for d in opened])
    assert done.open_stops == [] and done.book == CLEAN.book
    assert not any(done.problems.values())


def signs_at(book, surah, ayah, word=None):
    a = book["surahs"][surah - 1]["ayahs"][ayah - 1]
    text = a["s"] if word is None else a["w"][word - 1]
    return "".join(c for c in text if c in bt.STOP)


def test_the_shipped_text_has_no_open_stops_and_no_problems():
    assert FINAL.open_stops == []
    assert {k: v for k, v in FINAL.problems.items() if v} == {}


def test_the_five_places_changed_after_the_print():
    book = FINAL.book
    assert signs_at(book, 40, 59, 6) == "\u0617"
    assert signs_at(book, 2, 215, 3) == "\u0615"
    assert signs_at(book, 10, 108, 18) == "\u0615"
    assert signs_at(book, 79, 27) == "\u08df"
    # bottom sign first: the zay stands under the other one, as in 2:136
    assert signs_at(book, 87, 16) == "\u0617\u06d6"
    changed = [
        (s["n"], i)
        for s, t in zip(book["surahs"], CLEAN.book["surahs"], strict=True)
        for i, (a, b) in enumerate(zip(s["ayahs"], t["ayahs"], strict=True), 1)
        if a != b
    ]
    assert changed == [(2, 215), (10, 108), (40, 59), (79, 27), (87, 16)]


def test_stale_stop_verdict_is_a_problem():
    stale = {"ayah": "2:2", "word": 1, "ours": ["\u06da"], "kfc": [], "final": []}
    assert with_verdicts([stale]).problems["stops"]


def run(tmp_path, monkeypatch, *args, before="old"):
    out = tmp_path / "quran.json"
    out.write_text(before)
    monkeypatch.setattr(bt, "OUT", out)
    monkeypatch.setattr(bt, "load", lambda: SRC)
    return bt.main(list(args)), out.read_text()


def test_open_stops_fail_the_build_and_leave_the_file(tmp_path, monkeypatch):
    assert run(tmp_path, monkeypatch) == (1, "old")


def test_allow_open_stops_writes_not_for_release(tmp_path, monkeypatch, capsys):
    code, text = run(tmp_path, monkeypatch, "--allow-open-stops")
    assert code == 0 and json.loads(text)["release"] is False
    assert "NOT FOR RELEASE" in capsys.readouterr().out


def test_failed_self_test_exits_2_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(bt, "self_test", lambda src: ["planted"])
    assert run(tmp_path, monkeypatch, "--allow-open-stops") == (2, "old")


def test_wrong_hash_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(bt, "SRC_DIR", tmp_path)
    (tmp_path / "tanzil").mkdir()
    (tmp_path / "tanzil/uthmani.txt").write_text("x")
    with pytest.raises(SystemExit, match="Tanzil"):
        bt.source_file("tanzil/uthmani.txt")


def test_para_opening_cleanly_at_the_wrong_ayah_is_caught():
    starts = bt.parse(SRC.pages)[1]
    starts[21] = (2, 143, True)
    assert bt.check_paras(starts)[0] == ["para 2: page 22 opens at 2:143"]


def test_invisible_character_the_font_holds_is_still_caught():
    assert 0x200D in SRC.cmap
    found = bt.check_chars(SRC.pages, "\u200d", SRC.cmap)
    assert found == ["U+200D (1x) is an invisible character"]


def test_one_mark_lost_after_parsing_is_caught():
    book = copy.deepcopy(CLEAN.book)
    words = book["surahs"][1]["ayahs"][1]["w"]
    words[0] = words[0][:-1]
    found = bt.check_roundtrip(SRC.pages, book, SRC.corrections, [])
    assert len(found) == 1 and found[0].startswith("('2:2', 1)")
