"""Home, the lists, bookmarks, the record of what was read, settings. Words, pages and shares are
worked out here from quran.json and layout.json, never taken from the app."""

import json
import time
from bisect import bisect_right
from datetime import datetime, timedelta, timezone

import pytest
from test_reader import (  # noqa: F401  (browser and open_app are fixtures)
    ASSETS,
    MOVING,
    QURAN,
    SIZES,
    at,
    browser,
    drag,
    header,
    open_app,
    ribbons,
    rows,
    settle,
    state,
    tap,
    tap_row,
    turned,
)

LAYOUT = json.loads((ASSETS / "layout.json").read_text(encoding="utf-8"))
SURAHS = QURAN["surahs"]
WORDS = [
    [s["n"], a + 1, w]
    for s in SURAHS
    for a, ayah in enumerate(s["ayahs"])
    for w in range(len(ayah["w"]))
]
NUMBER = {tuple(p): i for i, p in enumerate(WORDS)}
TOTAL = len(WORDS)
FIRSTS = {}
for _size in SIZES:
    _at, FIRSTS[_size] = 0, []
    for _page in LAYOUT["sizes"][_size]["pages"]:
        FIRSTS[_size].append(_at)
        _at += sum(n for n in _page if n > 0)
    assert _at == TOTAL
SECOND = {17: "Bani Israil", 40: "Al-Mumin", 41: "Ha-Mim As-Sajdah", 76: "Ad-Dahr", 94: "Alam Nashrah",
          99: "Az-Zilzal", 111: "Al-Lahab"}  # fmt: skip
LOCAL = timezone(timedelta(hours=3))
FRIDAY = datetime(2026, 12, 25, 10, 0, tzinfo=LOCAL)


def pages(size="11"):
    return len(FIRSTS[size])


def page_of(place, size="11"):
    return bisect_right(FIRSTS[size], NUMBER[tuple(place)])


def first_of(n, size="11"):
    return WORDS[FIRSTS[size][n - 1]]


def span(n, size="11"):
    """The word numbers of a page, [from, to)."""
    return [FIRSTS[size][n - 1], FIRSTS[size][n] if n < pages(size) else TOTAL]


def last_word(s):
    ayahs = SURAHS[s - 1]["ayahs"]
    return [s, len(ayahs), len(ayahs[-1]["w"]) - 1]


def merged(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def name(s):
    return SURAHS[s - 1]["en"]


# ---------- helpers ----------


@pytest.fixture
def home(open_app):  # noqa: F811
    """The app on Home; with a clock, time stands still until a test moves it."""

    def make(store=None, state=None, clock=None, **kw):
        # fake time starts a minute early, so that a slow start cannot run past the moment it is stopped at
        page = open_app(
            store=store,
            state=state,
            clock=clock and clock - timedelta(minutes=1),
            home=True,
            **kw,
        )
        if clock:
            page.clock.pause_at(clock)
        return page

    return make


def again(home, page, clock=None):
    """Close the app and open it again."""
    return home(store=page.evaluate("__store"), clock=clock)


def later(page, ms):
    page.clock.run_for(ms)


def read(page):
    later(page, 10_100)


def go(page, place):
    page.evaluate("(p) => App.jump(p)", place)


def go_home(page):
    tap(page, "#home-button")


def turn_on(page):
    drag(page, 150, 0)
    later(page, 300)


def text(page, selector):
    return page.inner_text(selector).replace("\xa0", " ").strip()


def today_pages(page):
    return json.loads(page.evaluate("__store.state || '{}'")).get("days", {})


def open_list(page, which):
    tap(page, f"#to-{which}")


# ---------- acceptance ----------


def test_acceptance(open_app):  # noqa: F811
    page = open_app(home=True)
    assert text(page, "#continue").endswith("Start reading")
    # open, turn a page, close, reopen
    tap(page, "#continue")
    drag(page, 150, 0)
    settle(page)
    left = header(page)
    page = open_app(store=page.evaluate("__store"), home=True)
    assert text(page, "#continue").endswith("Continue reading")
    assert left[0] in text(page, "#continue")
    tap(page, "#continue")
    assert header(page) == left
    # read Ya-Sin
    go_home(page)
    tap(page, "#kept button")
    assert header(page)[0] == "Ya-Sin"
    drag(page, 150, 0)
    settle(page)
    assert header(page)[0] == "Ya-Sin"
    # go back to where you were
    go_home(page)
    tap(page, "#continue")
    assert header(page) == left

    # make the letters bigger
    def letter():
        return page.evaluate(
            """parseFloat(document.querySelector('.leaf[data-k="0"] .qpage').style.fontSize)"""
        )

    before = letter()
    tap(page, "#text-size")
    tap(page, '#sheet button[data-size="9"]')
    assert letter() > before * 1.15


# ---------- the two kinds of reading ----------


def test_a_kept_surah_has_its_own_place(home):
    page = home(state={"place": [2, 142, 0]})
    before = text(page, "#continue")
    tap(page, "#kept button")
    assert at(page) == page_of([36, 1, 0]) and header(page)[0] == "Ya-Sin"
    for _ in range(5):
        drag(page, 150, 0)
        settle(page)
    there = page_of([36, 1, 0]) + 5
    assert at(page) == there
    assert state(page)["place"] == [2, 142, 0]
    go_home(page)
    assert text(page, "#continue") == before
    tap(page, "#continue")
    assert at(page) == page_of([2, 142, 0])
    page = again(home, page)
    assert f"Ayah {first_of(there)[1]}" in text(page, "#kept button")
    tap(page, "#kept button")
    assert at(page) == there
    # the bookmark and the text size work on this place
    tap(page, "#mark")
    assert state(page)["marks"][0]["at"][0] == 36
    tap(page, "#text-size")
    tap(page, '#sheet button[data-size="9"]')
    assert at(page) == page_of(first_of(there), "9")
    assert state(page)["place"] == [2, 142, 0]


def test_the_continue_button_starts_as_start_reading(home):
    assert text(home(), "#continue").endswith("Start reading")
    assert text(home(state={"place": [1, 2, 0]}), "#continue").endswith(
        "Continue reading"
    )
    assert text(home(state={"round": [[0, 5]]}), "#continue").endswith(
        "Continue reading"
    )


def test_where_a_kept_surah_opens(home):
    last = first_of(page_of(last_word(36)))
    assert last[0] == 36 and last != [36, 1, 0]
    today, yesterday = "2026-12-25", "2026-12-24"

    def opens(s, place, day):
        page = home(state={"kept": [{"s": s, "at": place, "day": day}]}, clock=FRIDAY)
        line = text(page, "#kept button")
        tap(page, "#kept button")
        entry = state(page)["kept"][0]
        assert entry["day"] == today
        assert (f"Ayah {entry['at'][1]}" in line) == (entry["at"] != [s, 1, 0])
        assert at(page) == page_of(entry["at"])
        return entry["at"]

    assert opens(36, last, today) == last
    assert opens(36, last, yesterday) == [36, 1, 0]
    assert opens(36, [37, 5, 0], today) == [36, 1, 0]
    middle = first_of(page_of([36, 1, 0]) + 1)
    assert opens(36, middle, yesterday) == middle
    assert page_of([112, 1, 0]) == page_of(last_word(112))  # one page
    assert opens(112, [112, 2, 0], today) == [112, 2, 0]
    assert opens(112, [112, 2, 0], yesterday) == [112, 1, 0]


# ---------- the earlier place ----------


@pytest.mark.parametrize("reopen", [False, True])
def test_earlier_place(home, reopen):
    page = home(clock=FRIDAY)

    def step(p):
        return again(home, p, clock=FRIDAY) if reopen else p

    def shown(p):
        if not p.is_visible("#continue"):
            go_home(p)
        return text(p, "#earlier") if p.is_visible("#earlier") else None

    def label(place):
        return f"Earlier place: {name(place[0])}, page {page_of(place)}"

    go(page, [18, 1, 0])
    assert shown(page) is None  # nothing was read at Al-Fatihah
    tap(page, "#continue")
    read(page)
    page = step(page)
    go(page, [36, 1, 0])
    assert shown(page) == label([18, 1, 0])
    for place in ([55, 1, 0], [67, 1, 0], [78, 1, 0]):  # looking, not reading
        page = step(page)
        go(page, place)
        later(page, 5000)
    assert shown(page) == label([18, 1, 0])
    tap(page, "#continue")
    read(page)
    page = step(page)
    go(page, [2, 1, 0])
    assert shown(page) == label([78, 1, 0])
    page = step(page)
    assert shown(page) == label([78, 1, 0])
    tap(page, "#earlier")
    assert at(page) == page_of([78, 1, 0])
    page = step(page)
    assert shown(page) is None
    # a jump that lands on its page
    tap(page, "#continue")
    read(page)
    go(page, [18, 1, 0])
    assert shown(page) == label([78, 1, 0])
    page = step(page)
    go(page, [78, 1, 0])
    assert shown(page) is None


def test_opening_the_earlier_place_after_reading_keeps_the_way_back(home):
    page = home(state={"place": [36, 1, 0], "earlier": [18, 1, 0]}, clock=FRIDAY)
    tap(page, "#continue")
    read(page)
    go_home(page)
    tap(page, "#earlier")
    assert state(page)["earlier"] == [36, 1, 0]


# ---------- counting ----------


def test_a_page_counts_after_ten_seconds(home):
    page = home(clock=FRIDAY)
    later(page, 30_000)
    assert today_pages(page) == {}  # Home is not reading
    tap(page, "#continue")
    later(page, 9_900)
    assert today_pages(page) == {}
    later(page, 200)
    assert today_pages(page) == {"2026-12-25": 1}
    later(page, 30_000)
    assert today_pages(page) == {"2026-12-25": 1}

    def interrupted(start, end):
        had = today_pages(page)["2026-12-25"]
        turn_on(page)
        later(page, 6_000)
        start()
        later(page, 30_000)
        assert today_pages(page)["2026-12-25"] == had, "counted while interrupted"
        end()
        later(page, 9_800)
        assert today_pages(page)["2026-12-25"] == had, "the ten seconds went on"
        later(page, 300)
        assert today_pages(page)["2026-12-25"] == had + 1

    def close_sheet():
        page.evaluate("App.back()")
        page.wait_for_timeout(
            100
        )  # the dialog's close event comes with the next frame, not with the faked clock

    interrupted(lambda: tap(page, "#text-size"), close_sheet)
    interrupted(lambda: go_home(page), lambda: tap(page, "#continue"))
    hide = """(state) => {
      Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => state });
      document.dispatchEvent(new Event('visibilitychange'));
    }"""
    interrupted(
        lambda: page.evaluate(hide, "hidden"), lambda: page.evaluate(hide, "visible")
    )


def test_a_tap_on_a_row_or_the_bookmark_does_not_start_again(home):
    page = home(state={"place": [2, 1, 0]}, clock=FRIDAY)
    tap(page, "#continue")
    later(page, 6_000)
    tap_row(page, 4)
    tap(page, "#mark")
    later(page, 4_100)
    assert today_pages(page) == {"2026-12-25": 1}


def test_a_page_counts_once_a_date(home):
    page = home(state={"place": [2, 1, 0]}, clock=FRIDAY)
    tap(page, "#continue")
    read(page)
    page = again(home, page, clock=FRIDAY)
    tap(page, "#continue")
    read(page)
    for size in ("9", "11"):
        tap(page, "#text-size")
        tap(page, f'#sheet button[data-size="{size}"]')
        read(page)
    assert today_pages(page) == {"2026-12-25": 1}
    page = again(home, page, clock=FRIDAY + timedelta(days=1))
    tap(page, "#continue")
    read(page)
    assert today_pages(page) == {"2026-12-25": 1, "2026-12-26": 1}


def test_the_date_is_the_readers_at_the_moment_of_counting(home):
    night = datetime(2026, 12, 25, 2, 0, tzinfo=LOCAL)  # still the 24th in UTC
    page = home(clock=night)
    tap(page, "#continue")
    read(page)
    assert today_pages(page) == {"2026-12-25": 1}
    page = home(clock=datetime(2026, 12, 25, 23, 59, 55, tzinfo=LOCAL))
    tap(page, "#continue")
    read(page)
    assert today_pages(page) == {"2026-12-26": 1}


def test_this_week_starts_on_sunday(home):
    days = {"2026-12-19": 50, "2026-12-20": 3, "2026-12-23": 4, "2026-12-25": 6}
    page = home(state={"days": days}, clock=FRIDAY)
    assert text(page, "#days") == "6 pages today, 13 this week"
    page = home(
        state={"days": {"2026-12-26": 9, "2026-12-27": 1}},
        clock=FRIDAY + timedelta(days=2),
    )
    assert text(page, "#days") == "1 page today, 1 this week"


def cells(page):
    return page.evaluate("""() => [...document.querySelectorAll('#cells .cell')].map((c) => {
      const box = c.getBoundingClientRect(), fill = c.firstElementChild.getBoundingClientRect();
      const inner = c.clientWidth;
      return { x: box.left, share: fill.width / inner, gapRight: box.right - fill.right };
    })""")


def check_progress(page, spans):
    done = {i for a, b in spans for i in range(a, b)}
    percent = len(done) * 100 // TOTAL
    want = "Less than 1%" if done and percent < 1 else f"{percent}%"
    assert text(page, "#percent") == f"{want} of the Quran read"
    assert page.get_attribute("#cells", "aria-label") == f"{want} of the Quran read"
    starts = [NUMBER[(p["s"], p["a"], 0)] for p in QURAN["paras"]] + [TOTAL]
    got = cells(page)
    assert len(got) == 30
    assert [c["x"] for c in got] == sorted((c["x"] for c in got), reverse=True), (
        "from right to left"
    )
    for i, cell in enumerate(got):
        share = sum(1 for w in range(starts[i], starts[i + 1]) if w in done) / (
            starts[i + 1] - starts[i]
        )
        assert cell["share"] == pytest.approx(share, abs=0.04), i + 1
        if share:
            assert cell["gapRight"] == pytest.approx(1, abs=0.6), (
                "fills from its right edge"
            )


def test_percent_and_cells(home):
    page = home(clock=FRIDAY)
    check_progress(page, [])
    spans = []

    def read_pages(place, n, size):
        tap(page, "#to-settings")
        tap(page, "#size-button")
        tap(page, f'#sheet button[data-size="{size}"]')
        go(page, place)
        for i in range(n):
            read(page)
            spans.append(span(page_of(place, size) + i, size))
            turn_on(page)
        go_home(page)

    read_pages([2, 1, 0], 2, "11")
    check_progress(page, spans)  # less than 1%
    read_pages([2, 1, 0], 2, "9")  # some twice, in another size
    read_pages([3, 1, 0], 30, "11")
    read_pages([78, 1, 0], 25, "13")
    check_progress(page, spans)
    assert state(page)["round"] == merged(spans)


def test_a_kept_surah_counts_for_the_day_not_for_the_round(home):
    page = home(clock=FRIDAY)
    tap(page, "#kept button")
    read(page)
    turn_on(page)
    read(page)
    go_home(page)
    assert text(page, "#days") == "2 pages today, 2 this week"
    assert text(page, "#percent") == "0% of the Quran read"
    assert state(page).get("round", []) == []


# ---------- the end of the book ----------

NEED = -(-90 * TOTAL // 100)  # the fewest words that are 90%


def at_the_end(home, words, **extra):
    page = home(
        state={"place": first_of(pages()), "round": [[0, words]], **extra}, clock=FRIDAY
    )
    tap(page, "#continue")
    return page


@pytest.mark.parametrize("how", ["swipe", "scroll", "key"])
def test_turning_on_at_the_last_page(home, how):
    page = at_the_end(home, NEED, turn="scroll" if how == "scroll" else "swipe")
    if how == "key":
        page.keyboard.press("ArrowLeft")
    else:
        drag(page, *((0, -300) if how == "scroll" else (250, 0)))
    later(page, 300)
    assert text(page, "#end p") == "You finished the Quran."
    assert (
        at(page) == pages()
        and page.evaluate("document.getElementById('track').style.transform") == ""
    )


def test_the_flick_that_opens_the_question_does_not_answer_it(home):
    # 13 px: far enough to turn on, short enough that the browser still makes a click of it
    page = home(state={"place": first_of(pages()), "round": [[0, NEED]]})
    tap(page, "#continue")
    page.keyboard.press("ArrowLeft")
    box = page.locator("#end-yes").bounding_box()
    tap(page, "#end-no")
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    now = time.time()
    for ms, kind, points in (
        (0, "touchStart", [{"x": x, "y": y}]),
        (10, "touchMove", [{"x": x + 13, "y": y}]),
        (20, "touchEnd", []),
    ):  # its own times: a busy machine would make the flick too slow to turn
        page.cdp.send(
            "Input.dispatchTouchEvent",
            {"type": kind, "touchPoints": points, "timestamp": now + ms / 1000},
        )
    page.wait_for_timeout(500)
    assert state(page).get("finished", []) == [] and at(page) == pages()
    assert page.is_visible("#end")
    tap(page, "#end-yes")  # a touch of its own does
    assert at(page) == 1


def test_finish_and_start_again(home):
    page = at_the_end(home, NEED, earlier=[18, 1, 0])
    page.keyboard.press("ArrowLeft")
    assert text(page, "#end-no") == "Stay here"
    tap(page, "#end-no")
    assert not page.is_visible("#end") and at(page) == pages()
    assert state(page)["place"] == first_of(pages())
    page.keyboard.press("ArrowLeft")
    assert text(page, "#end-yes") == "Start again from the beginning"
    tap(page, "#end-yes")
    record = state(page)
    assert at(page) == 1 and record["place"] == [1, 1, 0]
    assert (
        record["finished"] == ["2026-12-25"]
        and record["round"] == []
        and record["earlier"] is None
    )
    go_home(page)
    assert text(page, "#finished") == "Finished once"
    page = at_the_end(home, NEED, finished=["2026-01-01"])
    page.keyboard.press("ArrowLeft")
    tap(page, "#end-yes")
    go_home(page)
    assert text(page, "#finished") == "Finished 2 times"
    assert not home().is_visible("#finished")


def test_under_ninety_percent(home):
    page = at_the_end(home, NEED - 1)
    page.keyboard.press("ArrowLeft")
    assert (
        text(page, "#end p") == "This is the last page. You have read 89% of the Quran."
    )
    assert text(page, "#end-no") == "Stay here"
    assert text(page, "#end-yes") == "Go to the beginning"
    tap(page, "#end-yes")
    record = state(page)
    assert at(page) == 1 and record["round"] == [[0, NEED - 1]]
    assert record.get("finished", []) == [] and not page.is_visible("#end")


def test_a_kept_surah_has_no_end_dialog(home):
    end = last_word(114)
    kept = [{"s": 114, "at": end, "day": "2026-12-25"}]
    page = home(state={"kept": kept, "round": [[0, TOTAL]]}, clock=FRIDAY)
    tap(page, "#kept button")
    assert at(page) == pages()
    drag(page, 250, 0)
    later(page, 300)
    assert at(page) == pages()
    page.keyboard.press("ArrowLeft")
    assert not page.is_visible("#end")


# ---------- the record ----------


def test_a_four_field_record_opens_with_all_it_holds(home):
    marks = [{"at": [2, 5, 0], "t": 2}, {"at": [18, 1, 0], "t": 1}]
    page = home(
        state={"place": [2, 142, 0], "size": "9", "turn": "scroll", "marks": marks}
    )
    assert not page.is_visible("#notice")
    assert "Al-Baqarah" in text(page, "#continue")
    assert text(page, "#kept button").startswith("Ya-Sin")
    assert page.locator("#kept button").count() == 1
    assert not page.is_visible("#earlier") and not page.is_visible("#finished")
    tap(page, "#continue")
    assert at(page) == page_of([2, 142, 0], "9")
    drag(page, 0, -250)
    settle(page)
    record = state(page)
    assert (
        record["marks"] == marks
        and record["turn"] == "scroll"
        and record["size"] == "9"
    )


GOOD = {
    "kept": [{"s": 36, "at": [36, 2, 0], "day": "2026-12-25"}],
    "earlier": [18, 1, 0],
    "since": True,
    "round": [[0, 10], [20, 30]],
    "today": {"day": "2026-12-25", "words": [[0, 10]]},
    "days": {"2026-12-25": 6},
    "finished": ["2026-01-01"],
}
WRONG = {
    "kept": [
        {},
        [{"s": 115, "at": [1, 1, 0], "day": None}],
        [{"s": 36, "at": [36, 999, 0], "day": None}],
        [{"s": 36, "at": [36, 1, 0], "day": "today"}],
        [{"s": 36, "at": [36, 1, 0], "day": None}] * 2,
        [None],
    ],
    "earlier": [[115, 1, 0], "x"],
    "since": [1],
    "round": [
        {},
        [[0, TOTAL + 1]],
        [[-1, 5]],
        [[5, 5]],
        [[0, 10], [5, 30]],
        [[20, 30], [0, 10]],
        [[0, 1.5]],
        [[0]],
    ],
    "today": [
        {"day": "2026-13-01", "words": []},
        {"day": "2026-12-25", "words": [[5, 1]]},
        3,
    ],
    "days": [
        [],
        {"2026-02-30": 1},
        {"2026-12-25": -1},
        {"2026-12-25": "6"},
        {"yesterday": 1},
    ],
    "finished": [{}, ["25-12-2026"], [1]],
}
CASES = [
    pytest.param(k, v, id=f"{k}-{i}")
    for k, values in WRONG.items()
    for i, v in enumerate(values)
]


def record_of(extra):
    base = {"v": 1, "place": [2, 5, 0], "size": "9", "turn": "swipe", "marks": []}
    return json.dumps(base | extra)


def test_a_record_with_every_field_is_fine(home):
    page = home(store={"state": record_of(GOOD)}, clock=FRIDAY)
    assert not page.is_visible("#notice")
    assert text(page, "#earlier").startswith("Earlier place: Al-Kahf")
    assert text(page, "#finished") == "Finished once"


@pytest.mark.parametrize("field, value", CASES)
def test_a_wrong_field_breaks_the_record(home, field, value):
    raw = record_of(GOOD | {field: value})
    page = home(store={"state": raw})
    assert page.evaluate("__store['state-broken']") == raw
    assert page.is_visible("text=Your saved place could not be read.")
    tap(page, "#notice button")
    assert "Al-Fatihah" in text(page, "#continue")


# ---------- lists ----------


def test_every_surah_and_para_row_opens_its_ayah(home):
    page = home()
    open_list(page, "surahs")
    assert page.locator("#list .item").count() == 114

    def open_all(which, n):
        return page.evaluate(
            """([which, n]) => Array.from({ length: n }, (_, i) => {
          App.back();
          document.getElementById('to-' + which).click();
          const row = document.querySelectorAll('#list .item')[i];
          const label = row.innerText;
          row.querySelector('.go').click();
          return { label, place: JSON.parse(__store.state).place, surah: document.getElementById('surah').textContent,
            where: document.getElementById('where').textContent,
            page: Number(document.querySelector('.leaf[data-k="0"]').dataset.page) };
        })""",
            [which, n],
        )

    page.evaluate("App.back()")
    for s, got in zip(SURAHS, open_all("surahs", 114), strict=True):
        place = [s["n"], 1, 0]
        assert got["place"] == place and got["page"] == page_of(place), s["en"]
        assert got["surah"] == s["en"] and got["where"].endswith(str(page_of(place))), (
            s["en"]
        )
        got["label"] = got["label"].replace("\xa0", " ")
        lines = [x.strip() for x in got["label"].split("\n") if x.strip()]
        assert (
            str(s["n"]) in lines[0]
            and s["en"] in got["label"]
            and s["ar"] in got["label"]
        )
        assert f"page {page_of(place)}" in got["label"]
        assert (
            (f"also {SECOND[s['n']]}" in got["label"])
            if s["n"] in SECOND
            else "also" not in got["label"]
        )
    page.evaluate("App.back()")
    for p, got in zip(QURAN["paras"], open_all("paras", 30), strict=True):
        place = [p["s"], p["a"], 0]
        assert got["place"] == place and got["page"] == page_of(place), p["en"]
        assert got["surah"] == name(p["s"]) and got["where"].startswith(
            f"Para {p['n']},"
        ), p["en"]
        want = f"{name(p['s'])}, ayah {p['a']}, page {page_of(place)}"
        got["label"] = got["label"].replace("\xa0", " ")
        assert (
            want in got["label"] and p["en"] in got["label"] and p["ar"] in got["label"]
        )


SEARCH = """(queries) => queries.map((q) => {
  const box = document.querySelector('input[type=search]');
  box.value = q;
  box.dispatchEvent(new Event('input', { bubbles: true }));
  return [...document.querySelectorAll('#list .item')].filter((e) => e.checkVisibility()).map((e) => e.dataset.hit);
})"""
SPELLINGS = {
    "Yaseen": 36, "Ya Sin": 36, "yasin": 36, "ya-sin": 36, "Baqara": 2, "Bakara": 2, "Rehman": 55, "Rahman": 55,
    "Waqia": 56, "Vaqiah": 56, "Muzammil": 73, "Juma": 62, "Jumma": 62, "Kahf": 18, "Mulk": 67, "Bani Israel": 17,
    "Dahar": 76, "Fateha": 1, "Imran": 3, "Ikhlas": 112, "Zilzal": 99, "Lahab": 111,
}  # fmt: skip


def test_search(home):
    page = home()
    open_list(page, "surahs")
    assert page.get_by_label("Name, number or page").get_attribute("type") == "search"
    assert page.is_visible("text=Tap the star to keep a surah on Home.")
    queries = [*SPELLINGS, *(s["en"] for s in SURAHS), *SECOND.values()]
    want = [*SPELLINGS.values(), *(s["n"] for s in SURAHS), *SECOND]
    got = page.evaluate(SEARCH, queries)
    bad = {
        q: hits[:3]
        for q, n, hits in zip(queries, want, got, strict=True)
        if not hits or hits[0] != f"s{n}"
    }
    assert bad == {}
    some = page.evaluate(
        SEARCH, ["36", "142", "page 36", str(pages()), "99999", "qqqq", ""]
    )
    assert some[0] == ["s36", "p36"] and some[1] == ["p142"] and some[2] == ["p36"]
    assert (
        some[3] == [f"p{pages()}"]
        and some[4] == []
        and some[5] == []
        and len(some[6]) == 114
    )
    page.fill("input[type=search]", "qqqq")
    assert page.is_visible("text=No surah found. Try a number.")
    page.fill("input[type=search]", "142")
    assert not page.is_visible("text=No surah found. Try a number.")
    assert (
        text(page, '#list .item[data-hit="p142"]')
        == f"Page 142, {name(first_of(142)[0])}"
    )
    tap(page, '#list .item[data-hit="p142"] .go')
    assert at(page) == 142 and state(page)["place"] == first_of(142)


def test_lists_open_at_the_top(home):
    page = home()
    open_list(page, "surahs")
    page.fill("input[type=search]", "Kahf")
    page.evaluate("App.back()")
    open_list(page, "surahs")
    assert page.input_value("input[type=search]") == ""
    page.evaluate("document.querySelector('#list .scroll').scrollTop = 500")
    tap(page, "#list nav button")
    open_list(page, "surahs")
    assert page.evaluate("document.querySelector('#list .scroll').scrollTop") == 0


def test_the_star_keeps_a_surah_on_home(home):
    page = home()
    open_list(page, "surahs")
    star = '#list .item[data-hit="s18"] .star'
    assert page.get_attribute(star, "aria-pressed") == "false"
    assert (
        page.get_attribute('#list .item[data-hit="s36"] .star', "aria-pressed")
        == "true"
    )
    tap(page, star)
    assert page.get_attribute(star, "aria-pressed") == "true"
    page = again(home, page)
    assert [
        t.split("\n")[0] for t in page.locator("#kept button").all_inner_texts()
    ] == ["Ya-Sin", "Al-Kahf"]
    assert SURAHS[17]["ar"] in text(page, "#kept")
    open_list(page, "surahs")
    tap(page, star)
    tap(page, '#list .item[data-hit="s36"] .star')
    page = again(home, page)
    assert page.locator("#kept button").count() == 0
    assert page.is_visible("text=My surahs")
    assert page.is_visible("text=Tap the star beside a surah to keep it here.")


def test_bookmarks(home):
    stamp = int(
        datetime(2026, 12, 25, 0, 30, tzinfo=LOCAL).timestamp() * 1000
    )  # the 24th in UTC
    marks = [
        {"at": [36, 21, 0], "t": stamp},
        {"at": [2, 5, 0], "t": stamp - 1},
        {"at": [18, 1, 0], "t": stamp - 2},
    ]
    page = home(state={"marks": marks})
    open_list(page, "bookmarks")

    def labels():
        return [
            " ".join(t.split()) for t in page.locator("#list .item").all_inner_texts()
        ]

    first = labels()
    assert [
        t.startswith(name(m["at"][0])) for t, m in zip(first, marks, strict=True)
    ] == [True] * 3
    assert (
        f"Ayah 21, page {page_of([36, 21, 0])}" in first[0]
        and "25 December 2026" in first[0]
    )
    tap(page, "#list .item:nth-child(2) .remove")
    assert state(page)["marks"] == [marks[0], marks[2]]
    assert "Removed" in labels()[1] and labels()[0] == first[0] and len(labels()) == 3
    tap(page, "#list .item:nth-child(2) .putback")
    assert state(page)["marks"] == marks and labels() == first
    tap(page, "#list .item:nth-child(1) .remove")
    page.evaluate("App.back()")
    open_list(page, "bookmarks")
    assert labels() == first[1:]
    tap(page, "#list .item:nth-child(2) .go")
    assert at(page) == page_of([18, 1, 0]) and state(page)["place"] == [18, 1, 0]
    empty = home()
    open_list(empty, "bookmarks")
    assert empty.is_visible(
        "text=No bookmarks yet. While reading, tap a line and then Bookmark."
    )


# ---------- the row on Home ----------

ROW = """([sel, i]) => {
  const q = document.querySelector(sel);
  const row = q.querySelectorAll('.row')[i];
  const origin = { x: q.getBoundingClientRect().left, y: row.getBoundingClientRect().top };
  const words = [];
  const walk = document.createTreeWalker(row, NodeFilter.SHOW_TEXT);
  for (let node; (node = walk.nextNode());) {
    for (const m of node.data.matchAll(/[^ ]+/g)) {
      const range = document.createRange();
      range.setStart(node, m.index);
      range.setEnd(node, m.index + m[0].length);
      const r = range.getBoundingClientRect();
      words.push([m[0], r.left - origin.x, r.top - origin.y, r.width]);
    }
  }
  return { font: getComputedStyle(row).fontSize, words };
}"""


@pytest.mark.parametrize("size", SIZES)
def test_the_home_row_is_the_row_of_the_page(home, size):
    places = [[1, 1, 0], [2, 1, 0], [2, 282, 20], [36, 1, 0], [96, 19, 0], [112, 1, 0]]
    page = home(state={"size": size})
    for place in places:
        go(page, place)
        i = next(i for i, r in enumerate(rows(page)) if place in r["words"])
        want = page.evaluate(ROW, ['.leaf[data-k="0"] .qpage', i])
        go_home(page)
        got = page.evaluate(ROW, ["#continue .qpage", 0])
        assert page.locator("#continue .row").count() == 1
        assert got["font"] == want["font"], place
        assert [w[0] for w in got["words"]] == [w[0] for w in want["words"]] != [], (
            place
        )
        for a, b in zip(got["words"], want["words"], strict=True):
            assert a[1:] == pytest.approx(b[1:], abs=0.6), place


# ---------- settings, back ----------


@pytest.mark.parametrize("turn", ["book", "still"])
def test_a_record_with_a_new_way_of_turning_opens(home, turn):
    page = home(store={"state": record_of({"turn": turn})})
    assert not page.is_visible("#notice")
    open_list(page, "settings")
    assert page.get_attribute(f'[data-turn="{turn}"]', "aria-pressed") == "true"


def test_choose_the_book_then_no_animation_then_slide(home):
    """The acceptance steps, in their order."""

    def choose(page, way, label):
        open_list(page, "settings")
        assert text(page, f'[data-turn="{way}"]').endswith(label)
        tap(page, f'[data-turn="{way}"]')
        page.evaluate("App.back()")
        tap(page, "#continue")

    page = home()
    tap(page, "#continue")
    turned(page, 150, 0)
    assert state(page)["turn"] == "swipe"
    turned(page, -150, 0)
    go_home(page)
    choose(page, "book", "Turn like a book")
    assert at(page) == 1
    assert turned(page, 150, 0) == 2
    assert turned(page, -150, 0) == 1
    assert turned(page, 150, 0) == 2
    page = again(home, page)  # close and open the app
    assert state(page)["turn"] == "book"
    tap(page, "#continue")
    assert at(page) == 2
    drag(page, 150, 0)
    assert page.evaluate(MOVING), "the book page falls"
    settle(page)
    assert at(page) == 3
    go_home(page)
    choose(page, "still", "No animation")
    drag(page, 150, 0)
    assert not page.evaluate(MOVING) and at(page) == 4
    go_home(page)
    choose(page, "swipe", "Slide sideways")
    page.evaluate("window.setTimeout = () => 0")  # the slide never ends
    drag(page, 150, 0)
    assert page.evaluate("document.getElementById('track').style.transition") != ""


def test_settings(home):
    page = home()
    open_list(page, "settings")
    ways = [
        ("swipe", "Slide sideways"),
        ("book", "Turn like a book"),
        ("still", "No animation"),
        ("scroll", "Scroll down"),
    ]
    buttons = page.locator("#list button[data-turn]")
    assert [b.get_attribute("data-turn") for b in buttons.all()] == [w for w, _ in ways]
    assert page.get_attribute('[data-turn="swipe"]', "aria-pressed") == "true"
    for way, label in ways[1:] + ways[:1] + ways[-1:]:
        button = f'[data-turn="{way}"]'
        assert text(page, button).endswith(label)
        tap(page, button)
        assert state(page)["turn"] == way
        assert [b.get_attribute("aria-pressed") for b in buttons.all()] == [
            str(w == way).lower() for w, _ in ways
        ]
    assert "Medium" in text(page, "#size-button") and "11 lines" in text(
        page, "#size-button"
    )
    tap(page, "#size-button")
    tap(page, '#sheet button[data-size="9"]')
    page.wait_for_function(
        "document.getElementById('size-button').textContent.includes('Large')"
    )
    assert state(page)["size"] == "9"
    for line in ("DigitalKhatt", "Atkinson Hyperlegible Next", "Pakistani copy"):
        assert line in text(page, "#list")
    tap(page, "#licences-button")
    page.wait_for_function(
        "document.querySelector('#licences').textContent.includes('SIL OPEN FONT LICENSE')"
    )
    top = page.evaluate(
        "document.querySelector('#licences').getBoundingClientRect().top"
    )
    assert top >= 50  # its text scrolls, and the camera is above
    all_of_it = text(page, "#licences")
    assert (
        "CC BY 4.0" in all_of_it
        and "https://creativecommons.org/licenses/by/4.0/" in all_of_it
    )
    assert "2024-present DigitalKhatt contributors" in all_of_it
    assert "2020-2024 The Atkinson Hyperlegible Next Project Authors" in all_of_it
    assert all_of_it.count("PREAMBLE") == 1


def test_sheet_from_settings_has_the_true_letter_sizes(home):
    def samples(p):
        return p.evaluate(
            "[...document.querySelectorAll('#sheet [lang=ar]')].map((e) => e.style.fontSize)"
        )

    page = home()
    open_list(page, "settings")
    tap(page, "#size-button")
    got = samples(page)
    page.evaluate("App.back()")
    page.evaluate("App.back()")
    tap(page, "#continue")
    tap(page, "#text-size")
    assert got == samples(page)
    assert all(float(x.removesuffix("px")) > 20 for x in got)


def test_the_home_button_stands_where_it_stands_in_the_reader(home):
    page = home()
    tap(page, "#continue")
    want = page.locator("#home-button").bounding_box()
    html = page.inner_html("#home-button")
    go_home(page)
    for which in ("surahs", "paras", "bookmarks", "settings"):
        open_list(page, which)
        assert page.locator("#list nav button").bounding_box() == want, which
        assert page.inner_html("#list nav button") == html
        tap(page, "#list nav button")
        assert page.is_visible("#continue"), which


def test_back_from_every_screen_and_dialog(home):
    page = home(state={"place": first_of(pages())})
    back = "App.back()"
    for which in ("surahs", "paras", "bookmarks", "settings"):
        open_list(page, which)
        assert page.is_visible("#list") and not page.is_visible("#continue")
        assert page.evaluate(back) is True
        assert page.is_visible("#continue") and not page.is_visible("#list"), which
    assert page.evaluate(back) is False
    open_list(page, "settings")
    for button, dialog in (
        ("#size-button", "#sheet"),
        ("#licences-button", "#licences"),
    ):
        tap(page, button)
        assert page.is_visible(dialog)
        assert page.evaluate(back) is True
        assert not page.is_visible(dialog) and page.is_visible("#list")
    page.evaluate(back)
    tap(page, "#continue")
    page.keyboard.press("ArrowLeft")
    assert page.is_visible("#end")
    assert page.evaluate(back) is True
    assert not page.is_visible("#end") and page.is_visible("#view")
    assert page.evaluate(back) is True and page.is_visible("#continue")


@pytest.mark.parametrize("missing", ["quran.json", "layout.json", "indopak.otf"])
def test_a_missing_file_is_named_on_home(home, missing):
    page = home(missing=(missing,), ready=False)
    page.wait_for_selector("#home #failure:visible")
    said = text(page, "#failure")
    assert "The book could not be opened." in said and missing in said
    for button in (
        "#continue",
        "#to-surahs",
        "#to-paras",
        "#to-bookmarks",
        "#to-settings",
    ):
        assert page.is_visible(button) and page.is_disabled(button)


# ---------- fit ----------

LOOK = """() => {
  const bad = [];
  const w = innerWidth, h = innerHeight;
  const modal = document.querySelector('dialog[open]');
  const root = modal ?? document.body;
  const seen = [];
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node; (node = walk.nextNode());) {
    const el = node.parentElement;
    if (!node.textContent.trim() || !el.checkVisibility() || el.closest('script, dialog:not([open])')) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    // only what shows: inside every box that scrolls around it
    let top = 0, bottom = h;
    for (let p = el; p && p !== document.body; p = p.parentElement)
      if (getComputedStyle(p).overflowY !== 'visible') {
        const r = p.getBoundingClientRect();
        top = Math.max(top, r.top);
        bottom = Math.min(bottom, r.bottom);
      }
    const label = node.textContent.trim().slice(0, 30);
    const arabic = el.closest('[lang=ar], .qpage');
    if (!arabic && parseFloat(getComputedStyle(el).fontSize) < 20) bad.push(`small ${label}`);
    for (const r of range.getClientRects()) {
      if (r.left < -0.5 || r.right > w + 0.5) bad.push(`off screen ${label}`);
      if (r.bottom <= top + 1 || r.top >= bottom - 1) continue;
      if (Math.max(r.top, top) < 50 && r.right > 178 && r.left < 233) bad.push(`camera ${label}`);
      // the Arabic line box is far taller than its letters
      if (!arabic) seen.push({ el, label, r: { left: r.left, right: r.right, top: Math.max(r.top, top), bottom: Math.min(r.bottom, bottom) } });
    }
  }
  seen.forEach((a, i) => seen.slice(i + 1).forEach((b) => {
    if (a.el !== b.el && a.r.left < b.r.right - 1 && b.r.left < a.r.right - 1 && a.r.top < b.r.bottom - 3 && b.r.top < a.r.bottom - 3)
      bad.push(`overlap ${a.label} / ${b.label}`);
  }));
  for (const el of root.querySelectorAll('*')) {
    if (!el.checkVisibility() || el.closest('.qpage, svg, dialog:not([open])')) continue;
    const r = el.getBoundingClientRect();
    if (el.matches('button, input')) {
      if (r.height < 56 || r.width < 56) bad.push(`target ${el.id || el.className} ${el.textContent.trim().slice(0, 20)}`);
      if (el.scrollWidth > el.clientWidth + 1) bad.push(`cut ${el.textContent.trim().slice(0, 20)}`);
    }
    if (getComputedStyle(el).overflowX !== 'visible' && el.scrollWidth > el.clientWidth + 1 && !el.matches('input'))
      bad.push(`sideways ${el.id || el.className}`);
  }
  for (const el of root.querySelectorAll('.tabs, nav')) {
    const r = el.getBoundingClientRect();
    if (r.height && (r.bottom > h + 0.5 || r.top < 0)) bad.push('bar off screen');
  }
  if (document.documentElement.scrollWidth > w) bad.push('the page scrolls sideways');
  return { bad: [...new Set(bad)].slice(0, 8), seen: seen.length };
}"""

FULL = {
    "place": [2, 142, 0],
    "earlier": [18, 1, 0],
    "round": [[0, TOTAL * 11 // 100 + 10]],
    "days": {"2026-12-25": 6, "2026-12-21": 25},
    "finished": ["2026-01-01", "2026-06-01"],
    "kept": [{"s": s, "at": [s, 21, 0], "day": "2026-12-25"} for s in (36, 74, 83)],
    "marks": [{"at": [s, 1, 0], "t": 1_798_000_000_000 - s} for s in (74, 83, 41, 2)],
}


def looks_right(page, screen):
    got = page.evaluate(LOOK)
    assert got["seen"] > 0 and got["bad"] == [], screen


def tour(page):
    looks_right(page, "home")
    for which in ("surahs", "paras", "bookmarks", "settings"):
        page.locator(f"#to-{which}").click()
        looks_right(page, which)
        if which == "surahs":
            for q in ("142", "qqqq", "Muddaththir"):
                page.fill("input[type=search]", q)
                looks_right(page, f"search {q}")
        if which in ("surahs", "paras"):
            page.fill("input[type=search]", "") if which == "surahs" else None
            page.evaluate("document.querySelector('#list .scroll').scrollTop = 1e6")
            looks_right(page, f"{which} end")
        if which == "bookmarks":
            page.locator("#list .remove").first.click()
            looks_right(page, "removed")
        if which == "settings":
            for button in ("#size-button", "#licences-button"):
                page.locator(button).click()
                looks_right(page, button)
                page.evaluate("App.back()")
        page.evaluate("App.back()")
    page.locator("#continue").click()
    jump_to = first_of(
        pages(page.evaluate("JSON.parse(__store.state).size")),
        page.evaluate("JSON.parse(__store.state).size"),
    )
    go(page, jump_to)
    page.keyboard.press("ArrowLeft")
    looks_right(page, "end of book")
    page.evaluate("App.back()")


@pytest.mark.parametrize(
    "width, height, zoom",
    [
        (411, 866, 100),
        (411, 816, 100),
        (360, 740, 100),
        (411, 866, 130),
        (360, 740, 130),
    ],
)
def test_everything_fits(home, width, height, zoom):
    page = home(state=FULL, size=(width, height), clock=None)
    page.evaluate(f"document.documentElement.style.fontSize = '{zoom}%'")
    tour(page)


def test_first_start_and_empty_lists_fit(home):
    page = home()
    looks_right(page, "first home")
    open_list(page, "bookmarks")
    looks_right(page, "no bookmarks")


def test_home_needs_no_scrolling(home):
    kept = [{"s": 36, "at": [36, 21, 0], "day": "2026-12-25"}]
    for size in SIZES:
        page = home(
            state=FULL | {"kept": kept, "size": size}, size=(411, 816), clock=FRIDAY
        )
        assert page.is_visible("#earlier") and page.is_visible("#finished")
        over = page.evaluate(
            "(() => { const e = document.querySelector('#home .scroll'); return e.scrollHeight - e.clientHeight; })()"
        )
        assert over <= 0, size


def test_ribbons_are_untouched_by_home(home):
    page = home(state={"marks": [{"at": [1, 1, 0], "t": 1}]})
    tap(page, "#continue")
    assert [r["solid"] for r in ribbons(page)] == [True]
