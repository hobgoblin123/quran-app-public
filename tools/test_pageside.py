"""The page's side of the Android app: the widget's words and its tap, cream and the phone's text size before the
first paint, the home screen button, and "Check this phone"."""

# ruff: noqa: F811  (pytest fixtures imported from the other test files)
import json
import re
import time

import pytest
from test_home import (  # noqa: F401
    LAYOUT,
    NEED,
    at_the_end,
    first_of,
    go,
    go_home,
    home,
    looks_right,
    name,
    open_list,
    page_of,
    text,
)
from test_reader import (  # noqa: F401
    ASSETS,
    at,
    browser,
    drag,
    header,
    open_app,
    settle,
    state,
    tap,
    touch,
)

SIZE_NAMES = {"13": "Small", "11": "Medium", "9": "Large"}
TOTAL_PAGES = sum(len(s["pages"]) for s in LAYOUT["sizes"].values())
CREAM, WHITE = "rgb(251, 243, 228)", "rgb(255, 255, 255)"
ROW = '.leaf[data-k="0"] .row'
LETTERS = """document.querySelector('.leaf[data-k="0"] .qpage').style.fontSize"""

# the draws of the check alone: those into the list screen
COUNT = """(() => {
  const draw = QuranPage.draw;
  window.__drawn = [];
  QuranPage.draw = (el, book, size, page) => {
    if (el.closest('#list')) __drawn.push(`${size}/${page}`);
    return draw(el, book, size, page);
  };
})()"""


def widget(page):
    return page.evaluate("__store.widget")


def words(page):
    """What the widget should say, from the record and the book."""
    record = json.loads(page.evaluate("__store.state || 'null'")) or {
        "place": [1, 1, 0],
        "size": "11",
    }
    place = record["place"]
    return f"{name(place[0])}, page {page_of(place, record['size'])}"


def saved(page):
    return page.evaluate("__saves.map((s) => s.n)")


def root(page):
    return page.evaluate("getComputedStyle(document.documentElement).fontSize")


def ground(page):
    return page.evaluate("getComputedStyle(document.body).backgroundColor")


def scale(value):
    if value is None:
        return "delete Phone.textScale"
    return f"Phone.textScale = () => {value}"


# ---------- the widget's words ----------


def test_the_widget_names_the_continue_place(home):
    page = home()
    assert widget(page) == "Al-Fatihah, page 1"
    tap(page, "#continue")
    drag(page, 150, 0)
    settle(page)
    assert widget(page) == words(page) != "Al-Fatihah, page 1", "page turn"
    go(page, [2, 142, 0])
    assert widget(page) == words(page), "jump"
    before = widget(page)
    tap(page, "#text-size")
    tap(page, '#sheet button[data-size="9"]')
    assert widget(page) == words(page) != before, "size change"


def test_the_widget_after_finishing_the_book(home):
    page = at_the_end(home, NEED)
    assert widget(page) == words(page)
    page.keyboard.press("ArrowLeft")
    tap(page, "#end-yes")
    assert widget(page) == words(page) == "Al-Fatihah, page 1"


def test_a_kept_surah_does_not_change_the_widget(home):
    page = home(state={"place": [2, 142, 0]})
    before = widget(page)
    assert before == words(page)
    tap(page, "#kept button")
    drag(page, 150, 0)
    settle(page)
    assert header(page)[0] == "Ya-Sin"
    assert widget(page) == before


def test_the_same_words_are_written_once(home):
    page = home(state={"place": [2, 142, 0]})
    go(page, [2, 142, 1])
    go_home(page)
    open_list(page, "settings")
    tap(page, '[data-turn="scroll"]')
    assert saved(page).count("state") >= 2
    assert saved(page).count("widget") == 1


def test_the_record_is_saved_before_the_widget(home):
    page = home()
    tap(page, "#continue")
    go(page, [2, 142, 0])
    assert saved(page)[-2:] == ["state", "widget"]


def test_a_widget_that_cannot_be_written_does_not_stop_the_record(home):
    page = home(
        extra="""const keep = Phone.save;
        Phone.save = (n, t) => { if (n === 'widget') throw new Error('no widget'); keep(n, t); };"""
    )
    tap(page, "#continue")
    drag(page, 150, 0)
    settle(page)
    assert at(page) == 2
    assert state(page)["place"] == first_of(2)


# ---------- opened from the widget ----------

PLACE = [2, 142, 0]


def reader_at_the_place(page, place=PLACE):
    page.wait_for_selector(ROW, timeout=3000)
    assert page.is_visible("#view")
    assert not page.is_visible("#home") and not page.is_visible("#list")
    assert at(page) == page_of(place)
    assert header(page)[0] == name(place[0])
    assert page.evaluate("location.hash") == ""


def from_widget(page):
    page.evaluate("location.hash = 'read'")
    page.wait_for_timeout(100)


def test_read_at_start(open_app):
    page = open_app(state={"place": PLACE}, path="/index.html#read", ready=False)
    reader_at_the_place(page)


def test_read_that_arrives_while_the_book_loads(open_app):
    page = open_app(state={"place": PLACE}, ready=False, hold=("quran.json",))
    from_widget(page)
    assert page.is_visible("#home")
    page.held[0].fulfill(
        body=(ASSETS / "quran.json").read_bytes(), content_type="application/json"
    )
    reader_at_the_place(page)


def test_read_when_the_book_cannot_be_opened(open_app):
    page = open_app(path="/index.html#read", ready=False, missing=("quran.json",))
    page.wait_for_selector("#home #failure:visible")
    assert "quran.json" in text(page, "#failure")


def to_home(page):
    pass


def to_list(page):
    open_list(page, "surahs")


def to_settings(page):
    open_list(page, "settings")


def to_licences(page):
    to_settings(page)
    tap(page, "#licences-button")


def to_kept(page):
    tap(page, "#kept button")
    assert header(page)[0] == "Ya-Sin"


def to_sheet(page):
    tap(page, "#continue")
    tap(page, "#text-size")
    assert page.is_visible("#sheet")


@pytest.mark.parametrize(
    "where", [to_home, to_list, to_settings, to_licences, to_kept, to_sheet]
)
def test_read_while_running(home, where):
    page = home(state={"place": PLACE})
    where(page)
    for turn in ("first", "second"):
        from_widget(page)
        assert page.locator("dialog[open]").count() == 0, turn
        reader_at_the_place(page)
        go_home(page)


def test_read_from_the_end_of_book_question(home):
    page = at_the_end(home, NEED)
    page.keyboard.press("ArrowLeft")
    assert page.is_visible("#end")
    place = state(page)["place"]
    for turn in ("first", "second"):
        page.evaluate("location.hash = 'read'")
        page.clock.run_for(300)
        assert page.locator("dialog[open]").count() == 0, turn
        reader_at_the_place(page, place)


def test_read_with_an_unreadable_record(open_app):
    page = open_app(store={"state": "{nope"}, path="/index.html#read", ready=False)
    page.wait_for_selector("#notice:visible", timeout=3000)
    page.wait_for_selector(ROW, state="attached", timeout=3000)
    from_widget(page)
    assert page.is_visible("#notice"), "the notice was closed"
    tap(page, "#notice button")
    reader_at_the_place(page, [1, 1, 0])


# ---------- before the first paint ----------


def first_paint(open_app, store, **kw):
    """The page with the book never arriving, so that only what stands in <head> has run."""
    page = open_app(store=store, ready=False, hold=("quran.json",), **kw)
    assert page.is_disabled("#continue")
    return page


def record(**kw):
    return json.dumps(
        {"v": 1, "place": [1, 1, 0], "size": "11", "turn": "swipe", "marks": []} | kw
    )


def test_cream_at_the_first_paint(open_app):
    page = first_paint(open_app, {"state": record(paper="cream")}, extra=scale(1.3))
    assert ground(page) == CREAM
    assert root(page) == "20.8px"


@pytest.mark.parametrize(
    "store, undefined",
    [
        ({"state": record(paper="white")}, False),
        ({}, False),
        ({}, True),
        ({"state": "{nope"}, False),
        ({"state": "null"}, False),
    ],
)
def test_white_at_the_first_paint(open_app, store, undefined):
    page = first_paint(open_app, store, undefined=undefined)
    assert ground(page) == WHITE


@pytest.mark.parametrize(
    "value, size",
    [
        (2.0, "20.8px"),
        (1.3, "20.8px"),
        (1.15, "18.4px"),
        (0.85, "16px"),
        (None, "16px"),
    ],
)
def test_the_phone_text_size(open_app, value, size):
    page = open_app(extra=scale(value))
    assert root(page) == size
    assert page.evaluate(LETTERS) == open_app().evaluate(LETTERS)


# ---------- the home screen button ----------

REFUSED = "This phone's home screen does not take it."


@pytest.mark.parametrize("takes", [True, False])
def test_pin_the_widget(home, takes):
    page = home(
        extra=f"window.__pins = 0; Phone.pinWidget = () => {{ __pins += 1; return {str(takes).lower()}; }}"
    )
    open_list(page, "settings")
    assert "Phone's home screen" in page.locator("#list h2").all_inner_texts()
    assert REFUSED not in text(page, "#list")
    for n in (1, 2):
        page.locator("#pin-button").tap()
        assert page.evaluate("__pins") == n
        assert text(page, "#list").count(REFUSED) == (0 if takes else 1)


# ---------- check this phone ----------


def start_check(page):
    page.evaluate(COUNT)
    open_list(page, "settings")
    page.locator("#check-button").click()


def done(page):
    page.wait_for_function(
        "!/^Checking/.test(document.getElementById('check-said').textContent || 'Checking')",
        timeout=200_000,
    )
    return text(page, "#check-said")


def drawn(page):
    return page.evaluate("__drawn.length")


def test_the_check_of_every_page(home):
    page = home()
    start_check(page)
    assert text(page, "#list h1") == "Check this phone"
    said = text(page, "#check-said")
    assert re.fullmatch(rf"Checking page [\d,]+ of {TOTAL_PAGES:,}", said), said
    assert done(page) == f"All {TOTAL_PAGES:,} pages fit on this phone."
    assert drawn(page) == TOTAL_PAGES == page.evaluate("new Set(__drawn).size")


def pages_with(surah):
    """(size, page) of every page with a row of this surah."""
    out = []
    for size, sizes in LAYOUT["sizes"].items():
        n_surah = 0
        for i, rows in enumerate(sizes["pages"]):
            for n in rows:
                n_surah += n == 0
                if n_surah == surah:
                    out.append((size, i + 1))
    return set(out)


def line(size, page):
    return f"{SIZE_NAMES[size]}, page {page}"


def test_the_check_names_the_planted_faults(home):
    layout = json.loads(json.dumps(LAYOUT))
    layout["sizes"]["11"]["natural"][217][3] += 3  # one stored width, 0.03 em
    layout["sizes"]["13"]["natural"][499].append(500)  # one row more
    # page 1 of Large in larger type on a short page: rows squeezed, all else as it should be
    layout["sizes"]["9"]["first"] = {"rows": 3, "width_em": 6}
    planted = [{("11", 218)}, {("13", 500)}, {("9", 1)}]
    planted += [pages_with(114), pages_with(97), pages_with(93)]
    every = set().union(*planted)
    assert len(every) == sum(map(len, planted)) <= 20
    page = home(files={"layout.json": json.dumps(layout).encode()})
    page.add_style_tag(
        content="""
        /* only while justify's spacing is set, so the natural width is untouched: too wide */
        .row[data-surah="114"] .line[style*="word-spacing"] { word-spacing: 1em !important; }
        .row[data-surah="97"] { height: calc(var(--row) + 1px) !important; }
        .qframe:has([data-surah="93"]) { padding-bottom: 300px; }"""
    )
    start_check(page)
    said = done(page)
    listed = page.locator("#check-faults li").all_inner_texts()
    order = list(SIZE_NAMES)
    want = [line(*p) for p in sorted(every, key=lambda p: (order.index(p[0]), p[1]))]
    assert listed == want
    assert said == f"{len(every)} pages do not fit:"


def test_the_check_without_the_arabic_font(home):
    page = home()
    page.add_style_tag(
        content="@font-face { font-family: Quran; src: url(nothing.otf); }"
    )
    start_check(page)
    assert done(page) == "The Arabic font did not load."
    assert drawn(page) == 0


@pytest.mark.parametrize(
    "agent, said",
    [
        (
            "Mozilla/5.0 (Linux; Android 17; Pixel 8; wv) AppleWebKit/537.36 Version/4.0 Chrome/145.0.7632.45 Mobile",
            "Android 17, WebView 145.0.7632.45",
        ),
        ("Mozilla/5.0 (X11) Chrome/145.0.7632.45", "WebView 145.0.7632.45"),
        ("something else", ""),
    ],
)
def test_the_versions_below_the_check(home, agent, said):
    page = home(
        extra=f"Object.defineProperty(navigator, 'userAgent', {{ get: () => {json.dumps(agent)} }})"
    )
    start_check(page)
    assert page.inner_text("#check-versions").strip() == said


def leave_by_home(page):
    tap(page, "#list nav button")


def leave_by_back(page):
    page.evaluate("App.back()")


def leave_by_widget(page):
    page.evaluate("location.hash = 'read'")


@pytest.mark.parametrize("leave", [leave_by_home, leave_by_back, leave_by_widget])
def test_leaving_stops_the_check(home, leave):
    page = home()
    start_check(page)
    page.wait_for_function("__drawn.length > 20")
    leave(page)
    page.wait_for_timeout(200)
    then = drawn(page)
    page.wait_for_timeout(500)
    assert drawn(page) == then < TOTAL_PAGES, "pages were drawn after the reader left"


def test_a_tap_is_answered_while_the_check_runs(home):
    page = home()
    open_list(page, "settings")
    box = page.locator("#list nav button").bounding_box()
    page.evaluate(COUNT)
    page.locator("#check-button").click()
    page.wait_for_function("__drawn.length > 20", timeout=60_000)
    start = time.monotonic()
    touch(page, "touchStart", (0, box["x"] + 20, box["y"] + 20))
    touch(page, "touchEnd")
    page.wait_for_selector("#continue", state="visible", timeout=60_000)
    took = time.monotonic() - start
    assert took < 0.2, f"the tap on Home was answered after {took:.2f} s"
    assert drawn(page) < TOTAL_PAGES


# ---------- at the largest text ----------


def bottom(page):
    page.evaluate("document.querySelector('#list .scroll').scrollTop = 1e6")


def test_the_new_parts_fit_at_130_percent(home):
    layout = json.loads(json.dumps(LAYOUT))
    for i in range(25):
        layout["sizes"]["13"]["natural"][i][0] += 3
    page = home(
        extra=scale(1.3) + "; Phone.pinWidget = () => false",
        files={"layout.json": json.dumps(layout).encode()},
    )
    assert root(page) == "20.8px"
    open_list(page, "settings")
    looks_right(page, "settings")
    page.locator("#pin-button").click()
    bottom(page)
    looks_right(page, "settings, bottom")
    page.locator("#check-button").click()
    page.wait_for_function(
        "/^Checking page/.test(document.getElementById('check-said').textContent)"
    )
    looks_right(page, "checking")
    assert done(page) == "25 pages do not fit:"
    assert page.locator("#check-faults li").count() == 20
    assert "and 5 more" in text(page, "#list")
    looks_right(page, "faults")
    bottom(page)
    looks_right(page, "faults, bottom")


def test_the_good_end_fits_at_130_percent(home):
    page = home(extra=scale(1.3))
    start_check(page)
    assert done(page) == f"All {TOTAL_PAGES:,} pages fit on this phone."
    looks_right(page, "all fit")
