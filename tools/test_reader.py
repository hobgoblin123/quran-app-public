"""The reading screen in Chromium, driven by real touches. Page numbers come from the book, never typed."""

import io
import json
import time
from pathlib import Path

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

ASSETS = Path(__file__).resolve().parent.parent / "app/src/main/assets"
TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
}
QURAN = json.loads((ASSETS / "quran.json").read_text(encoding="utf-8"))
SIZES = ["13", "11", "9"]
SIDEWAYS = ["swipe", "book", "still"]

PHONE = """(() => {
  window.__store = %s;
  window.__saves = [];
  window.Phone = {
    load: (n) => (n in __store ? __store[n] : null),
    textScale: () => 1,
    pinWidget: () => true,
    save: (n, t) => {
      __store[n] = t;
      const track = document.getElementById('track');
      __saves.push({ n, t, slide: track ? track.style.transition || (track.classList.contains('falling') ? 'falling' : '') : '' });
    },
  };
})();"""

BOOK = """async () => {
  const get = async (f) => (await fetch(f)).json();
  window.__book = QuranPage.index(await get('quran.json'), await get('layout.json'));
}"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            yield b
        finally:
            b.close()


@pytest.fixture
def open_app(browser):
    made = []

    def make(
        store=None,
        state=None,
        size=(411, 866),
        missing=(),
        ready=True,
        path="/index.html",
        motion="no-preference",
        undefined=False,
        home=False,  # stay on Home, where the app opens; else tap on into the reader
        clock=None,  # fake time, in a zone that is not UTC
        extra=None,  # script run after the fake Phone is made: its answers
        files=None,  # served bytes in place of an asset's
        hold=(),  # assets never answered, unless the test fulfils page.held
    ):
        context = browser.new_context(
            timezone_id="Asia/Riyadh",
            viewport={"width": size[0], "height": size[1]},
            device_scale_factor=2.625,
            has_touch=True,
            is_mobile=True,
            reduced_motion=motion,
        )
        made.append(context)
        store = dict(store or {})
        if state is not None:
            store["state"] = json.dumps(
                {
                    "v": 1,
                    "place": [1, 1, 0],
                    "size": "11",
                    "turn": "swipe",
                    "marks": [],
                }
                | state
            )
        context.add_init_script(PHONE % json.dumps(store))
        if undefined:
            context.add_init_script("Phone.load = () => undefined")
        if extra:
            context.add_init_script(extra)
        held = []

        def serve(route):
            name = route.request.url.removeprefix("http://app.invalid/")
            file = ASSETS / name
            if name == "host":
                route.fulfill(
                    body='<body style="margin:0"><iframe src="/index.html" style="width:0;height:0;border:0"></iframe>',
                    content_type="text/html",
                )
            elif name in hold:
                held.append(route)
            elif name in (files or {}):
                route.fulfill(body=files[name], content_type="application/json")
            elif name in missing or not file.is_file():
                route.fulfill(status=404, body="")
            else:
                route.fulfill(
                    body=file.read_bytes(),
                    content_type=TYPES.get(file.suffix, "application/octet-stream"),
                )

        context.route("**/*", serve)
        page = context.new_page()
        page.set_default_timeout(8000)
        page.errors = []
        page.held = held
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        if clock:
            page.clock.install(time=clock)
        page.goto("http://app.invalid" + path)
        page.cdp = context.new_cdp_session(page)
        if ready:
            page.wait_for_selector("#continue:enabled")
            page.evaluate(BOOK)
            if not home and not page.is_visible("#notice"):
                tap(page, "#continue")
                page.wait_for_selector('.leaf[data-k="0"] .row')
        return page

    yield make
    errors = [e for c in made for pg in c.pages for e in getattr(pg, "errors", [])]
    for c in made:
        c.close()
    assert not errors


# ---------- helpers ----------


def touch(page, kind, *points):
    page.cdp.send(
        "Input.dispatchTouchEvent",
        {
            "type": kind,
            "touchPoints": [{"x": x, "y": y, "id": i} for i, x, y in points],
        },
    )


def drag(page, dx, dy, ms=0, steps=4, start=(205, 430)):
    x, y = start
    touch(page, "touchStart", (0, x, y))
    for i in range(1, steps + 1):
        if ms:
            time.sleep(ms / 1000 / steps)
        touch(page, "touchMove", (0, x + dx * i / steps, y + dy * i / steps))
    touch(page, "touchEnd")


# a page slides by #track's own transition, or falls like a book's under the class "falling"
MOVING = """(() => { const t = document.getElementById('track');
  return t.style.transition !== '' || t.classList.contains('falling'); })()"""

# no page lifted or falling, and the current one stands where the reading area is
FLAT = """(() => {
  const t = document.getElementById('track');
  const view = document.getElementById('view').getBoundingClientRect();
  const leaf = document.querySelector('.leaf[data-k="0"]').getBoundingClientRect();
  return !t.matches('.lifted, .falling') && ['left', 'top', 'width', 'height'].every((k) => Math.abs(leaf[k] - view[k]) < 0.5);
})()"""


def settle(page):
    page.wait_for_function(f"!{MOVING}")


def tap(page, selector):
    page.locator(selector).tap()


def at(page):
    return int(page.get_attribute('.leaf[data-k="0"]', "data-page"))


def turned(page, dx, dy, **kw):
    drag(page, dx, dy, **kw)
    settle(page)
    return at(page)


def state(page):
    return json.loads(page.evaluate("__store.state"))


def page_of(page, place, size="11"):
    return page.evaluate("([s, p]) => __book.pageOf(s, ...p)", [size, place])


def first_of(page, n, size="11"):
    return page.evaluate("([s, n]) => __book.firstOf(s, n)", [size, n])


def count(page, size="11"):
    return page.evaluate("(s) => __book.pageCount(s)", size)


def jump(page, place):
    page.evaluate("(p) => App.jump(p)", place)


def header(page):
    return page.inner_text("#surah"), page.inner_text("#where")


def rows(page):
    """The current page's rows: kind, words as [s, a, w], and the box on screen."""
    return page.evaluate("""() => {
      const leaf = document.querySelector('.leaf[data-k="0"]');
      const n = Number(leaf.dataset.page), size = leaf.dataset.size;
      const dom = leaf.querySelectorAll('.row');
      return __book.sizes[size].rows[n - 1].map((row, i) => {
        const r = dom[i].getBoundingClientRect();
        return { n: row.n, top: r.top, bottom: r.bottom, x: r.left + r.width / 2, y: r.top + r.height / 2,
          words: row.n > 0 ? __book.units.slice(row.from, row.from + row.n).map((u) => [u.s, u.a, u.w]) : [] };
      });
    }""")


def ribbons(page):
    return page.evaluate("""() => [...document.querySelectorAll('.leaf[data-k="0"] .ribbon')].map((e) => {
      const r = e.getBoundingClientRect();
      return { solid: e.classList.contains('solid'), y: r.top + r.height / 2, left: r.left, right: r.right };
    })""")


def row_of_ribbon(page, ribbon):
    return next(
        i for i, r in enumerate(rows(page)) if r["top"] <= ribbon["y"] <= r["bottom"]
    )


def tap_row(page, i):
    r = rows(page)[i]
    touch(page, "touchStart", (0, r["x"], r["y"]))
    touch(page, "touchEnd")


def pressed(page):
    return page.get_attribute("#mark", "aria-pressed")


# ---------- acceptance ----------


def test_open_turn_close_reopen_and_make_the_letters_bigger(open_app):
    page = open_app()
    assert at(page) == 1
    assert turned(page, 150, 0) == 2  # turn a page
    reopened = open_app(store=page.evaluate("__store"))  # close, reopen
    assert at(reopened) == 2

    def letter(p):
        return p.evaluate(
            """parseFloat(document.querySelector('.leaf[data-k="0"] .qpage').style.fontSize)"""
        )

    before, place = letter(reopened), state(reopened)["place"]
    tap(reopened, "#text-size")  # make the letters bigger
    tap(reopened, '#sheet button[data-size="9"]')
    assert letter(reopened) > before * 1.15
    assert state(reopened)["place"] == place
    again = open_app(store=reopened.evaluate("__store"))
    assert letter(again) == letter(reopened)


# ---------- turning ----------


def test_first_run(open_app):
    page = open_app()
    assert at(page) == 1
    assert page.get_attribute('.leaf[data-k="0"]', "data-size") == "11"
    assert page.locator(".leaf").count() == 3
    assert page.locator(".leaf .qpage").count() == 2  # nothing before page 1
    assert header(page)[0] == "Al-Fatihah"
    jump(page, first_of(page, 5))
    assert page.locator(".leaf").count() == 3
    assert [
        int(page.get_attribute(f'.leaf[data-k="{k}"]', "data-page")) for k in (-1, 0, 1)
    ] == [4, 5, 6]
    assert page.locator(".leaf:has(.row)").count() == 3


def test_the_frame_art_is_drawn(open_app):
    page = open_app()
    for n in (1, 3):  # the opening frame, then the usual one
        jump(page, first_of(page, n))
        box = page.locator('.leaf[data-k="0"] .qframe').bounding_box()
        strip = {"x": box["x"], "y": box["y"] + 100, "width": 26, "height": 200}
        page.wait_for_timeout(200)
        image = Image.open(io.BytesIO(page.screenshot(clip=strip))).convert("RGB")
        # without the art the border is one flat colour
        assert len(image.getcolors(image.width * image.height)) > 20, n


@pytest.mark.parametrize("turn", SIDEWAYS)
def test_swipe_right_goes_on_and_left_goes_back(open_app, turn):
    page = open_app(state={"turn": turn})
    assert turned(page, 150, 0) == 2
    assert turned(page, 150, 0) == 3
    assert turned(page, -150, 0) == 2
    assert turned(page, 0, -300) == 2  # the other axis does nothing


def test_scroll_up_goes_on_and_down_goes_back(open_app):
    page = open_app(state={"turn": "scroll"})
    assert turned(page, 0, -250) == 2
    assert turned(page, 0, -250) == 3
    assert turned(page, 0, 250) == 2
    assert turned(page, 200, 0) == 2


@pytest.mark.parametrize("turn", SIDEWAYS)
def test_only_a_long_or_quick_drag_turns(open_app, turn):
    page = open_app(state={"turn": turn})
    assert turned(page, 40, 0, ms=400, steps=8) == 1  # short and slow
    assert turned(page, 90, 0, ms=600, steps=8) == 2  # past 15%, slow
    assert turned(page, 45, 0, steps=2) == 3  # a flick
    assert turned(page, 390, 0, start=(10, 430)) == 4  # one drag, one page


def test_a_button_answers_right_after_a_swipe(open_app):
    page = open_app()
    drag(page, 150, 0)
    settle(page)
    tap(page, "#home-button")
    page.wait_for_selector("#home", state="visible", timeout=1000)


def test_the_ends_do_not_turn(open_app):
    page = open_app()
    assert turned(page, -250, 0) == 1
    last = count(page)
    jump(page, first_of(page, last))
    assert turned(page, 250, 0) == last
    assert page.is_visible("#end")  # turning on asks what to do (test_home.py)
    assert page.evaluate("App.back()") is True
    assert turned(page, -250, 0) == last - 1


def test_the_page_follows_the_finger(open_app):
    page = open_app()

    def left():
        return page.evaluate(
            """document.querySelector('.leaf[data-k="0"] .qframe').getBoundingClientRect().left"""
        )

    start = left()
    touch(page, "touchStart", (0, 205, 430))
    touch(page, "touchMove", (0, 305, 430))
    page.wait_for_timeout(50)
    assert left() - start == pytest.approx(100, abs=1)
    touch(page, "touchCancel")
    settle(page)
    assert at(page) == 1 and left() == pytest.approx(start, abs=1)


@pytest.mark.parametrize("turn", ["swipe", "book"])
def test_the_page_is_not_drawn_again_while_it_moves(browser, open_app, turn):
    """Drawing the Arabic anew for every movement of the finger makes the page stutter on a phone."""
    page = open_app(state={"turn": turn})

    def pieces_drawn(act):
        browser.start_tracing(page=page, categories=["cc", "devtools.timeline"])
        act()
        page.wait_for_timeout(100)
        events = json.loads(browser.stop_tracing())["traceEvents"]
        return sum(e["name"] == "RasterTask" for e in events)

    def ten_movements():
        for dx in range(30, 130, 10):
            touch(page, "touchMove", (0, 205 + dx, 430))
            page.wait_for_timeout(50)

    red = "document.querySelector('.leaf[data-k=\"0\"] .row').style.color = 'red'"
    assert pieces_drawn(lambda: page.evaluate(red)) > 0, "drawing is not noticed"
    touch(page, "touchStart", (0, 205, 430))
    touch(page, "touchMove", (0, 225, 430))  # the first movement may draw
    page.wait_for_timeout(200)
    assert pieces_drawn(ten_movements) < 10  # it was 80, and is 3
    touch(page, "touchCancel")


@pytest.mark.parametrize("turn", SIDEWAYS)
def test_ten_fast_flicks_turn_ten_pages(open_app, turn):
    page = open_app(state={"turn": turn})
    for _ in range(10):
        drag(page, 120, 0, steps=2)
    settle(page)
    assert at(page) == 11


def test_a_second_finger_does_not_disturb(open_app):
    page = open_app()
    touch(page, "touchStart", (0, 100, 430))
    touch(page, "touchMove", (0, 180, 430))
    touch(page, "touchStart", (0, 180, 430), (1, 300, 600))
    touch(page, "touchMove", (0, 250, 430), (1, 100, 600))
    touch(page, "touchEnd", (1, 100, 600))  # the second finger lifts
    touch(page, "touchEnd")
    settle(page)
    assert at(page) == 2


@pytest.mark.parametrize("turn", SIDEWAYS)
def test_keys(open_app, turn):
    page = open_app(state={"turn": turn})
    for key, want in [
        ("ArrowLeft", 2),
        ("ArrowDown", 3),
        ("PageDown", 4),
        ("ArrowRight", 3),
        ("ArrowUp", 2),
        ("PageUp", 1),
    ]:
        page.keyboard.press(key)
        settle(page)
        assert at(page) == want, key


def test_reduced_motion_changes_at_once(open_app):
    page = open_app(motion="reduce")
    drag(page, 150, 0)
    assert page.evaluate("document.getElementById('track').style.transition") == ""
    assert at(page) == 2


# ---------- turned like a book, and with no animation ----------


def shot(page):
    return Image.open(io.BytesIO(page.screenshot())).convert("RGB")


@pytest.mark.parametrize("paper,size", [("white", "11"), ("cream", "9")])
def test_book_at_rest_looks_like_swipe(open_app, paper, size):
    pages = [
        open_app(state={"turn": turn, "paper": paper, "size": size})
        for turn in ("swipe", "book")
    ]
    # a page on its own layer is shaded a little differently at the edges (at most 35 of 255), as in
    # test_plan.py: swipe's pages get one too, and then not one pixel may differ
    pages[0].add_style_tag(content=".leaf { will-change: transform; }")

    def same(when):
        for page in pages:
            page.wait_for_timeout(300)
        assert ImageChops.difference(*map(shot, pages)).getbbox() is None, when

    for page in pages:
        jump(page, first_of(page, 20, size))
        tap_row(page, 3)
        tap(page, "#mark")
        tap_row(page, 5)
    assert [r["solid"] for r in ribbons(pages[1])] == [True, False]
    same("a bookmark and a chosen line")
    for page in pages:
        assert turned(page, 150, 0) == 21
    same("after a turn")
    for page in pages:
        assert turned(page, -150, 0) == 20
    same("after a turn back")


@pytest.mark.parametrize("turn", [*SIDEWAYS, "scroll"])
def test_a_tap_chooses_the_line(open_app, turn):
    page = open_app(state={"turn": turn})
    jump(page, first_of(page, 20))
    # the three leaves take turns at being the current one: each must take the tap
    for turns in range(3):
        assert at(page) == 20 + turns
        tap_row(page, 3)
        assert [row_of_ribbon(page, r) for r in ribbons(page)] == [3], turns
        page.touchscreen.tap(
            ribbons(page)[0]["right"] - 8, ribbons(page)[0]["y"]
        )  # the ribbon itself
        assert [r["solid"] for r in ribbons(page)] == [True], turns
        tap(page, "#mark")
        turned(page, *((0, -150) if turn == "scroll" else (150, 0)))


def test_scroll_the_pages_are_not_a_scrolling_list(open_app):
    """Home's lists have the class "scroll": the reading area must not become one."""
    page = open_app(state={"turn": "scroll"})
    track = "document.getElementById('track')"
    assert page.evaluate(f"({track}.scrollTop = 300, {track}.scrollTop)") == 0
    assert page.evaluate(f"getComputedStyle({track}).padding") == "0px"


def test_book_the_fold_moves_with_the_finger(open_app):
    page = open_app(state={"turn": "book"})
    jump(page, first_of(page, 2))
    next_page = shot(page)
    jump(page, first_of(page, 1))
    view = page.locator("#view").bounding_box()
    middle = view["y"] + view["height"] / 2  # taken there, the fold stands upright
    left_of = [round(v * 2.625) for v in (0, view["y"], 60, view["y"] + view["height"])]
    assert ImageChops.difference(
        shot(page).crop(left_of), next_page.crop(left_of)
    ).getbbox()
    touch(page, "touchStart", (0, 205, middle))
    for d, fold in [(40, 40), (100, 150), (200, 202.5)]:
        touch(page, "touchMove", (0, 205 + d, middle))
        page.wait_for_timeout(50)
        edge = page.evaluate(
            """document.querySelector('.leaf[data-k="0"]').parentElement.getBoundingClientRect().left"""
        )
        assert edge == pytest.approx(fold, abs=2), d
    # the fold's shade reaches 70 px: left of that, the next page as it will stand
    assert (
        ImageChops.difference(
            shot(page).crop(left_of), next_page.crop(left_of)
        ).getbbox()
        is None
    )
    touch(page, "touchCancel")


@pytest.mark.parametrize("when", ["drag", "fall"])
@pytest.mark.parametrize("what", ["resize", "text size", "Home", "back", "touchcancel"])
def test_book_whatever_interrupts_a_fold_leaves_the_page_flat(open_app, what, when):
    page = open_app(state={"turn": "book"})
    if when == "drag":
        touch(page, "touchStart", (0, 205, 430))
        touch(page, "touchMove", (0, 305, 430))
        page.wait_for_timeout(50)
    else:
        page.evaluate("window.setTimeout = () => 0")  # the fall never ends by itself
        drag(page, 150, 0)
    want = 1 if when == "drag" else 2
    assert not page.evaluate(FLAT)

    def click(selector):
        page.evaluate("(s) => document.querySelector(s).click()", selector)

    if what == "resize":
        page.set_viewport_size({"width": 411, "height": 800})
        page.wait_for_timeout(200)
    elif what == "text size":
        click("#text-size")
        assert page.evaluate(FLAT), "under the sheet"
        click('#sheet button[data-size="11"]')
    elif what in ("Home", "back"):
        click("#home-button") if what == "Home" else page.evaluate("App.back()")
        page.wait_for_timeout(200)
        click("#continue")
    elif when == "drag":
        touch(page, "touchCancel")
        settle(page)
    else:
        touch(page, "touchStart", (0, 205, 430))
        touch(page, "touchCancel")
    assert page.evaluate(FLAT)
    assert at(page) == want
    if when == "drag" and what != "touchcancel":
        touch(page, "touchEnd")  # the finger that was interrupted turns nothing
        page.wait_for_timeout(100)
        assert page.evaluate(FLAT) and at(page) == want


def test_book_the_other_page_lies_flat_when_the_finger_changes_direction(open_app):
    page = open_app(state={"turn": "book"})
    jump(page, first_of(page, 5))
    cut = (
        """document.querySelector('.leaf[data-k="0"]').parentElement.style.transform"""
    )
    rest = page.evaluate(cut)
    touch(page, "touchStart", (0, 205, 430))
    touch(page, "touchMove", (0, 305, 430))
    page.wait_for_timeout(50)
    assert page.evaluate(cut) != rest
    touch(page, "touchMove", (0, 105, 430))
    page.wait_for_timeout(50)
    assert page.evaluate(cut) == rest
    touch(page, "touchCancel")


def test_book_the_paper_falls_with_its_back_on_and_one_lean(open_app):
    page = open_app(state={"turn": "book"})
    # the fall stopped half way: where the cut stands, and what lies on it
    x, tilt, end, on = page.evaluate(
        """() => {
      dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));
      const cut = document.querySelector('.leaf[data-k="0"]').parentElement;
      for (const a of document.getAnimations()) { a.pause(); a.currentTime = 210; }
      const m = new DOMMatrix(getComputedStyle(cut).transform);
      return [m.e, Math.atan2(m.b, m.a) * 180 / Math.PI, new DOMMatrix(cut.style.transform).e,
        ['lift', 'back'].map((id) => { const el = document.getElementById(id); return el.parentElement === cut && el.checkVisibility(); })];
    }"""
    )
    assert 20 < x < end - 20
    assert tilt == pytest.approx(-5, abs=0.01)
    assert on == [True, True]


def test_book_a_key_turns_with_its_own_lean_after_a_fold_was_held(open_app):
    page = open_app(state={"turn": "book"})
    cut = "document.getElementById('lift').parentElement.style.transform"
    page.keyboard.press("ArrowLeft")
    alone = page.evaluate(cut)
    assert "rotate(" in alone
    settle(page)
    touch(page, "touchStart", (0, 205, 80))  # near the top it leans the other way
    touch(page, "touchMove", (0, 290, 80))
    page.wait_for_timeout(50)
    assert page.evaluate(cut) != alone
    page.keyboard.press("ArrowLeft")
    assert page.evaluate(cut) == alone
    touch(page, "touchEnd")


def test_book_first_page_pulled_right_then_left_lies_flat(open_app):
    page = open_app(state={"turn": "book"})
    touch(page, "touchStart", (0, 205, 430))
    touch(page, "touchMove", (0, 285, 430))
    page.wait_for_timeout(50)
    assert not page.evaluate(FLAT), "page 1 lifts a little"
    touch(page, "touchMove", (0, 105, 430))
    page.wait_for_timeout(50)
    assert page.evaluate(FLAT)
    touch(page, "touchEnd")
    settle(page)
    assert page.evaluate(FLAT) and at(page) == 1


def test_book_the_last_page_lifts_and_asks(open_app):
    page = open_app(state={"turn": "book"})
    jump(page, first_of(page, count(page)))
    touch(page, "touchStart", (0, 100, 430))
    touch(page, "touchMove", (0, 350, 430))
    page.wait_for_timeout(50)
    assert not page.evaluate(FLAT)
    touch(page, "touchEnd")
    assert page.is_visible("#end")
    settle(page)
    assert page.evaluate(FLAT) and at(page) == count(page)


def test_still_nothing_moves_until_the_finger_lets_go(open_app):
    page = open_app(state={"turn": "still"})
    before = shot(page)
    touch(page, "touchStart", (0, 100, 430))
    touch(page, "touchMove", (0, 300, 430))
    page.wait_for_timeout(100)
    assert ImageChops.difference(before, shot(page)).getbbox() is None and at(page) == 1
    touch(page, "touchEnd")
    assert not page.evaluate(MOVING)
    assert at(page) == 2 and page.evaluate(FLAT)
    drag(page, -150, 0)
    assert not page.evaluate(MOVING) and at(page) == 1
    drag(page, 40, 0, ms=400, steps=8)  # short and slow
    assert at(page) == 1


def test_reduced_motion_book_changes_at_once(open_app):
    page = open_app(state={"turn": "book"}, motion="reduce")
    drag(page, 150, 0)
    assert not page.evaluate(MOVING)
    assert at(page) == 2 and page.evaluate(FLAT)


# ---------- the place ----------


@pytest.mark.parametrize("turn", ["swipe", "book"])
def test_place_is_saved_before_the_slide(open_app, turn):
    page = open_app(state={"turn": turn})
    page.evaluate("window.setTimeout = () => 0")  # the slide never ends
    drag(page, 150, 0)
    saves = [s for s in page.evaluate("__saves") if s["n"] == "state"]
    assert len(saves) == 1, "nothing saved while the page was still sliding"
    assert saves[0]["slide"] == "", "saved after the slide had started"
    assert json.loads(saves[0]["t"])["place"] == first_of(page, 2)
    assert page.evaluate(MOVING)


def test_reopen_after_turn_size_change_and_bookmark(open_app):
    page = open_app()

    def reopen(p):
        return open_app(store=p.evaluate("__store"))

    assert turned(page, 150, 0) == 2
    page = reopen(page)
    assert at(page) == 2
    place = state(page)["place"]
    tap(page, "#text-size")
    tap(page, '#sheet button[data-size="13"]')
    page = reopen(page)
    assert page.get_attribute('.leaf[data-k="0"]', "data-size") == "13"
    assert at(page) == page_of(page, place, "13")
    tap(page, "#mark")
    page = reopen(page)
    assert [r["solid"] for r in ribbons(page)] == [True]


def test_size_change_keeps_the_place(open_app):
    page = open_app()
    words = len(QURAN["surahs"][1]["ayahs"][281]["w"])
    place = [2, 282, words // 2]
    jump(page, place)
    start = at(page)
    assert start == page_of(page, place) and first_of(page, start) != place
    for size in ["9", "13", "11"]:
        tap(page, "#text-size")
        tap(page, f'#sheet button[data-size="{size}"]')
        assert at(page) == page_of(page, place, size)
        assert state(page)["place"] == place and state(page)["size"] == size
    assert at(page) == start


def test_header_names_the_place_not_the_top_row(open_app):
    page = open_app()
    jump(page, [36, 1, 0])
    assert first_of(page, at(page))[0] == 35, "Fatir no longer stands on top"
    assert header(page)[0] == "Ya-Sin"
    jump(page, first_of(page, page_of(page, [15, 1, 0]) - 1))
    assert turned(page, 150, 0) == page_of(page, [15, 1, 0])
    assert header(page)[1].startswith("Para 13,")
    jump(page, [15, 2, 0])
    assert header(page)[1].startswith("Para 14,")
    assert header(page)[1].endswith(str(at(page)))


@pytest.mark.parametrize("size", SIZES)
def test_header_stays_out_of_the_camera_area(open_app, size):
    page = open_app(state={"size": size})
    bad = page.evaluate("""() => {
      const bad = [];
      const places = __book.quran.surahs.map((s) => [s.n, 1, 0]);
      const last = __book.pageCount(document.querySelector('.leaf[data-k="0"]').dataset.size);
      places.push(__book.firstOf(document.querySelector('.leaf[data-k="0"]').dataset.size, last));
      for (const place of places) {
        App.jump(place);
        for (const id of ['surah', 'where']) {
          const el = document.getElementById(id);
          const range = document.createRange();
          range.selectNodeContents(el);
          const boxes = [...range.getClientRects()];
          const lines = new Set(boxes.map((b) => Math.round(b.top))).size;
          const hit = boxes.some((b) => b.right > 178 && b.left < 233 || b.left < 0 || b.right > 411 || b.bottom > 50);
          if (hit || lines !== 1 || parseFloat(getComputedStyle(el).fontSize) < 20) bad.push(el.textContent);
        }
      }
      return bad;
    }""")
    assert bad == []


# ---------- the bookmark ----------


def test_ribbon_tap_then_button(open_app):
    page = open_app()
    jump(page, first_of(page, 20))
    assert ribbons(page) == [] and pressed(page) == "false"
    tap_row(page, 3)
    assert [(r["solid"], row_of_ribbon(page, r)) for r in ribbons(page)] == [(False, 3)]
    tap_row(page, 3)  # again takes the outline away
    assert ribbons(page) == []
    tap_row(page, 3)
    tap(page, "#mark")
    assert [(r["solid"], row_of_ribbon(page, r)) for r in ribbons(page)] == [(True, 3)]
    assert [m["at"] for m in state(page)["marks"]] == [rows(page)[3]["words"][0]]
    assert pressed(page) == "true"
    tap_row(page, 5)
    assert pressed(page) == "false"
    assert turned(page, 150, 0) == 21  # turning takes the outline away
    assert turned(page, -150, 0) == 20
    assert [r["solid"] for r in ribbons(page)] == [True]


def test_a_long_press_or_a_moving_finger_is_not_a_tap(open_app):
    page = open_app()
    r = rows(page)[3]
    touch(page, "touchStart", (0, r["x"], r["y"]))
    page.wait_for_timeout(600)
    touch(page, "touchEnd")
    assert ribbons(page) == []
    drag(page, 25, 0, ms=200, start=(r["x"], r["y"]))
    settle(page)
    assert ribbons(page) == []


def test_ribbon_button_alone_marks_the_top_text_row_and_removes(open_app):
    page = open_app()
    assert rows(page)[0]["n"] == 0  # page 1 starts with a heading
    top = next(i for i, r in enumerate(rows(page)) if r["n"] > 0)
    tap(page, "#mark")
    assert [row_of_ribbon(page, r) for r in ribbons(page)] == [top]
    marks = state(page)["marks"]
    assert [m["at"] for m in marks] == [rows(page)[top]["words"][0]]
    assert marks[0]["t"] > 1_700_000_000_000
    tap(page, "#mark")
    assert ribbons(page) == [] and state(page)["marks"] == []
    assert pressed(page) == "false"


ASKED = ("Which line?", "Touch your line")


def solid_rows(page):
    assert all(r["solid"] for r in ribbons(page))
    return [row_of_ribbon(page, r) for r in ribbons(page)]


def test_bookmark_pressed_first_asks_for_the_line_and_the_ribbon_follows(open_app):
    page = open_app()
    jump(page, first_of(page, 20))
    before = header(page)
    tap(page, "#mark")
    assert solid_rows(page) == [0] and header(page) == ASKED
    assert not page.evaluate(
        "['surah', 'where'].some((id) => { const e = document.getElementById(id); return e.scrollWidth > e.clientWidth; })"
    )
    for row in (3, 5):  # beside the reader's line first, then on it
        tap_row(page, row)
        assert solid_rows(page) == [row] and pressed(page) == "true"
        assert [m["at"] for m in state(page)["marks"]] == [rows(page)[row]["words"][0]]
    assert turned(page, 150, 0) == 21
    assert header(page) != ASKED
    assert turned(page, -150, 0) == 20
    assert header(page) == before
    tap_row(page, 2)  # later touches leave it alone
    assert [(r["solid"], row_of_ribbon(page, r)) for r in ribbons(page)] == [
        (False, 2),
        (True, 5),
    ]


@pytest.mark.parametrize(
    "end",
    ["same line", "their line again", "their line, button", "button", "home", "hidden"],
)
def test_the_question_for_the_line_ends(open_app, end):
    page = open_app()
    jump(page, first_of(page, 20))
    before = header(page)
    tap(page, "#mark")
    assert header(page) == ASKED
    if end == "same line":
        tap_row(page, 0)
    elif end.startswith("their line"):
        tap_row(page, 3)
        assert header(page) == ASKED
        if end == "their line again":
            tap_row(page, 3)
        else:  # the reader presses Bookmark once more to say yes
            tap(page, "#mark")
        assert solid_rows(page) == [3] and pressed(page) == "true"
    elif end == "button":
        tap(page, "#mark")
    elif end == "home":
        tap(page, "#home-button")
        tap(page, "#continue")
    else:
        for value in ("hidden", "visible"):
            page.evaluate(
                """(v) => { Object.defineProperty(document, 'visibilityState', { value: v, configurable: true });
                document.dispatchEvent(new Event('visibilitychange')); }""",
                value,
            )
    assert header(page) == before
    marks = state(page)["marks"]
    assert len(marks) == (0 if end == "button" else 1)
    tap_row(page, 4)
    assert state(page)["marks"] == marks


def test_the_line_the_reader_touches_may_have_a_bookmark_already(open_app):
    probe = open_app()
    jump(probe, first_of(probe, 20))
    old = {"at": rows(probe)[4]["words"][1], "t": 1}
    page = open_app(state={"place": rows(probe)[0]["words"][0], "marks": [old]})
    before = header(page)
    tap(page, "#mark")
    tap_row(page, 4)
    assert state(page)["marks"] == [old] and solid_rows(page) == [4]
    assert header(page) == before


def test_a_touch_on_the_empty_ribbon_fills_it(open_app):
    page = open_app()
    jump(page, first_of(page, 20))
    tap_row(page, 3)
    r = ribbons(page)[0]
    touch(page, "touchStart", (0, (r["left"] + r["right"]) / 2, r["y"]))
    touch(page, "touchEnd")
    assert solid_rows(page) == [3] and pressed(page) == "true"
    marks = state(page)["marks"]
    assert [m["at"] for m in marks] == [rows(page)[3]["words"][0]]
    touch(page, "touchStart", (0, (r["left"] + r["right"]) / 2, r["y"]))
    touch(page, "touchEnd")
    assert state(page)["marks"] == marks  # a filled one is not emptied by a touch


def test_ribbon_on_a_heading_row_stands_for_the_next_text_row(open_app):
    page = open_app()
    jump(page, [36, 1, 0])
    head = next(i for i, r in enumerate(rows(page)) if r["n"] == 0)
    text = next(i for i in range(head, 11) if rows(page)[i]["n"] > 0)
    for tapped in range(head, text):  # the heading and the Bismillah
        tap_row(page, tapped)
        assert [row_of_ribbon(page, r) for r in ribbons(page)] == [text]
        tap_row(page, tapped)


def test_ribbon_is_on_the_word_after_a_size_change(open_app):
    page = open_app()
    jump(page, first_of(page, 40))
    tap_row(page, 6)
    tap(page, "#mark")
    word = state(page)["marks"][0]["at"]
    for size in ["9", "13"]:
        tap(page, "#text-size")
        tap(page, f'#sheet button[data-size="{size}"]')
        jump(page, word)
        found = [rows(page)[row_of_ribbon(page, r)]["words"] for r in ribbons(page)]
        assert len(found) == 1 and word in found[0], size


def test_never_two_marks_for_one_row(open_app):
    probe = open_app()
    jump(probe, first_of(probe, 30))
    words = rows(probe)[0]["words"]
    marks = [{"at": words[2], "t": 1}, {"at": words[1], "t": 2}]
    page = open_app(state={"place": words[0], "marks": marks})
    assert len(ribbons(page)) == 1 and pressed(page) == "true"
    tap(
        page, "#mark"
    )  # a mark anywhere in the row: the button removes, and all of them
    assert ribbons(page) == [] and state(page)["marks"] == []


OVERLAPS = """(size) => {
  const out = { overlaps: [], plates: [], checked: 0 };
  const sajdahs = __book.quran.sajdahs.map(([s, a]) => `${s}:${a}`);
  const ctx = document.createElement('canvas').getContext('2d');
  ctx.direction = 'rtl';
  ctx.textRendering = 'geometricPrecision';
  for (const [s, a] of __book.quran.sajdahs) {
    const w = __book.quran.surahs[s - 1].ayahs[a - 1].w.length - 1;
    App.jump([s, a, w]);
    const leaf = document.querySelector('.leaf[data-k="0"]');
    const page = Number(leaf.dataset.page);
    const el = leaf.querySelector('.qpage');
    const top = el.getBoundingClientRect().top;
    ctx.font = `${el.style.fontSize} Quran`;
    const ink = QuranPage.measure(el);
    const boxes = [...el.querySelectorAll('.line')].map((line, i) => {
      // the whole row's ink: a box that holds every word's
      const r = line.getBoundingClientRect();
      const m = ctx.measureText(line.textContent);
      return { left: r.right - Math.max(m.actualBoundingBoxLeft, r.width), right: r.right + Math.max(m.actualBoundingBoxRight, 0),
        top: top + ink[i].top, bottom: top + ink[i].bottom };
    });
    // every row with a ribbon too
    const things = [...leaf.querySelectorAll('.plate, .ribbon')];
    for (const thing of things) {
      const t = thing.getBoundingClientRect();
      out.checked += 1;
      const hit = boxes.findIndex((b) => t.left < b.right - 0.5 && t.right > b.left + 0.5 && t.top < b.bottom && t.bottom > b.top);
      if (hit >= 0) out.overlaps.push(`${s}:${a} ${thing.className} row ${hit}`);
    }
    const row = __book.sizes[size].rows[page - 1].findIndex((r) => r.n > 0 &&
      __book.units.slice(r.from, r.from + r.n).some((u) => u.s === s && u.a === a && u.mark !== null));
    const box = el.querySelectorAll('.row')[row].getBoundingClientRect();
    const plate = [...leaf.querySelectorAll('.plate')].find((p) => {
      const b = p.getBoundingClientRect();
      return Math.abs((b.top + b.bottom) / 2 - (box.top + box.bottom) / 2) < 2 && b.height <= box.height + 1 &&
        b.left >= 0 && b.right <= box.left;
    });
    const text = plate && plate.firstElementChild;
    if (plate && plate.textContent === 'Sajdah' && text.scrollHeight <= plate.clientHeight + 1 &&
        parseFloat(getComputedStyle(plate).fontSize) >= (size === '13' ? 15 : 20)) out.plates.push(`${s}:${a}`);
  }
  out.missing = sajdahs.filter((k) => !out.plates.includes(k));
  return out;
}"""


@pytest.mark.parametrize("size", SIZES)
def test_plates_and_ribbons_cover_no_letter(open_app, size):
    probe = open_app(state={"size": size})
    # a ribbon on every text row of every Sajdah page
    marks = probe.evaluate(
        """(size) => __book.quran.sajdahs.flatMap(([s, a]) => {
      const page = __book.pageOf(size, s, a, __book.quran.surahs[s - 1].ayahs[a - 1].w.length - 1);
      return __book.sizes[size].rows[page - 1].filter((r) => r.n > 0).map((r) => {
        const u = __book.units[r.from];
        return { at: [u.s, u.a, u.w], t: 1 };
      });
    })""",
        size,
    )
    page = open_app(state={"size": size, "marks": marks})
    got = page.evaluate(OVERLAPS, size)
    assert len(QURAN["sajdahs"]) == 15
    assert got["missing"] == []
    assert got["checked"] > 15 * 5
    assert got["overlaps"] == []


# ---------- what goes wrong ----------

BROKEN = {
    "not json": "{nope",
    "surah 115": {"place": [115, 1, 0]},
    "size 10": {"size": "10"},
    "ayah 8 of Al-Fatihah": {"place": [1, 8, 0]},
    "turn": {"turn": "flip"},
    "marks": {"marks": [{"at": [2, 999, 0], "t": 1}]},
    "version": {"v": 2},
    "null": "null",
}


@pytest.mark.parametrize("case", BROKEN)
def test_broken_record(open_app, case):
    raw = BROKEN[case]
    if isinstance(raw, dict):
        good = {"v": 1, "place": [2, 5, 0], "size": "9", "turn": "swipe", "marks": []}
        raw = json.dumps(good | raw)
    page = open_app(store={"state": raw})
    assert page.evaluate("__store['state-broken']") == raw
    assert page.is_visible(
        "text=Your saved place could not be read. The book starts from the beginning."
    )
    tap(page, "#notice button")
    assert not page.is_visible("#notice")
    tap(page, "#continue")
    assert at(page) == 1
    assert page.get_attribute('.leaf[data-k="0"]', "data-size") == "11"
    # told once: the next start is a normal one, and the copy is still there
    page.wait_for_function("(raw) => __store.state !== raw", arg=raw)
    again = open_app(store=page.evaluate("__store"))
    assert not again.is_visible("#notice")
    assert again.evaluate("__store['state-broken']") == raw


def test_nothing_saved_may_come_as_undefined(open_app):
    # a Java null can reach the page as undefined
    page = open_app(undefined=True)
    assert not page.is_visible("#notice")
    assert at(page) == 1


@pytest.mark.parametrize("name", ["quran.json", "layout.json", "indopak.otf"])
def test_a_missing_file_is_named(open_app, name):
    page = open_app(missing=(name,), ready=False)
    page.wait_for_selector("#failure:visible")
    text = page.inner_text("#failure")
    assert "The book could not be opened." in text and name in text
    assert page.is_visible("#continue") and page.is_visible("#to-surahs")


def test_header_and_bar_stand_before_the_book(open_app):
    page = open_app(ready=False)
    assert page.is_visible("#continue") and page.is_visible("#to-surahs")
    assert page.locator(".leaf .qframe").count() == 3


# ---------- fit ----------

FIT = """() => {
  const bad = [];
  const box = (e) => e.getBoundingClientRect();
  const w = innerWidth, h = innerHeight;
  const head = box(document.querySelector('header'));
  const bar = box(document.querySelector('nav'));
  const frame = box(document.querySelector('.leaf[data-k="0"] .qframe'));
  for (const [name, b] of [['header', head], ['bar', bar], ['frame', frame]])
    if (b.left < -0.5 || b.right > w + 0.5 || b.top < -0.5 || b.bottom > h + 0.5) bad.push(`${name} off screen`);
  if (frame.top < head.bottom - 0.5) bad.push('frame over header');
  if (frame.bottom > bar.top + 0.5) bad.push('frame over bar');
  if (Math.abs(frame.left - (w - frame.right)) > 1) bad.push('not centred');
  if (document.documentElement.scrollWidth > w || document.documentElement.scrollHeight > h) bad.push('scrolls');
  const q = document.querySelector('.leaf[data-k="0"] .qpage');
  const full = Number(document.querySelector('.leaf[data-k="0"]').dataset.size) * box(q.firstElementChild).height;
  if (Math.abs(full - box(q).height) > 2) bad.push('the rows of a full page do not fill the frame');
  for (const line of q.querySelectorAll('.line')) if (box(line).width > box(q).width + 1) bad.push('line too wide');
  for (const b of document.querySelectorAll('nav button')) if (b.scrollWidth > b.clientWidth) bad.push('button cut');
  const [a, c] = ['surah', 'where'].map((id) => box(document.getElementById(id)));
  if (a.right > c.left) bad.push('header texts overlap');
  return { bad, width: frame.width, height: frame.height };
}"""


def test_window_without_a_size_first(open_app):
    host = open_app(ready=False, path="/host")
    frame = host.frames[1]
    frame.wait_for_load_state("load")
    host.wait_for_timeout(500)
    assert frame.locator(".row").count() == 0
    host.evaluate(
        "Object.assign(document.querySelector('iframe').style, { width: '411px', height: '866px' })"
    )
    frame.locator("#continue:enabled").tap()
    frame.wait_for_selector('.leaf[data-k="0"] .row')
    host.wait_for_timeout(100)
    got = frame.evaluate(FIT)
    assert got["bad"] == []
    assert (got["width"], got["height"]) == (411, pytest.approx(756, abs=1.5))


@pytest.mark.parametrize("size", SIZES)
def test_everything_on_screen(open_app, size):
    page = open_app(state={"size": size, "place": [2, 282, 0]})
    for w, h in [(411, 866), (411, 816), (360, 740), (411, 866)]:
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(100)
        assert page.evaluate(FIT)["bad"] == [], (w, h)
    assert page.evaluate(FIT)["width"] == 411


HEADER_CUT = """() => ['surah', 'where'].filter((id) => {
  const el = document.getElementById(id);
  const range = document.createRange();
  range.selectNodeContents(el);
  const boxes = [...range.getClientRects()];
  return new Set(boxes.map((b) => Math.round(b.top))).size !== 1 || parseFloat(getComputedStyle(el).fontSize) < 20
    || boxes.some((b) => b.left < 0 || b.right > 411 || b.top < 0 || b.bottom > 50 || (b.right > 178 && b.left < 233));
})"""


def test_english_at_130_percent(open_app):
    page = open_app()
    letter = """document.querySelector('.leaf[data-k="0"] .qpage').style.fontSize"""
    before = page.evaluate(letter)
    page.evaluate("document.documentElement.style.fontSize = '130%'")
    for place in ([74, 1, 0], [60, 1, 0]):
        jump(page, place)
        assert page.evaluate(FIT)["bad"] == []
        assert page.evaluate(HEADER_CUT) == []
    assert page.evaluate(letter) == before


SIZES_JS = """() => {
  const bad = [];
  let seen = 0;
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node; (node = walk.nextNode());) {
    const el = node.parentElement;
    if (!node.textContent.trim() || !el.checkVisibility() || el.closest('.qpage, .plate, [lang=ar], script')) continue;
    seen += 1;
    if (parseFloat(getComputedStyle(el).fontSize) < 20) bad.push(`text ${node.textContent}`);
  }
  for (const b of document.querySelectorAll('button')) {
    if (!b.checkVisibility()) continue;
    seen += 1;
    if (b.getBoundingClientRect().height < 56) bad.push(`button ${b.textContent.trim()}`);
  }
  return { bad, seen };
}"""


def test_large_text_and_targets_on_every_screen(open_app):
    def check(p, screen):
        got = p.evaluate(SIZES_JS)
        assert got["seen"] > 0 and got["bad"] == [], screen

    page = open_app()
    check(page, "reading")
    tap(page, "#text-size")
    check(page, "sheet")
    page.evaluate("App.back()")
    tap(page, "#home-button")
    check(page, "home")
    check(open_app(store={"state": "x"}), "notice")
    failed = open_app(missing=("quran.json",), ready=False)
    failed.wait_for_selector("#failure:visible")
    check(failed, "failure")


# ---------- sheet, Home, back ----------


def test_text_size_sheet(open_app):
    page = open_app()
    tap(page, "#text-size")
    assert page.is_visible("#sheet h2:text('Text size')")
    two = " ".join(QURAN["bismillah"].split(" ")[:2])
    letters = []
    for size, name in [("13", "Small"), ("11", "Medium"), ("9", "Large")]:
        button = page.locator(f'#sheet button[data-size="{size}"]')
        assert name in button.inner_text() and f"{size} lines" in button.inner_text()
        sample = button.locator("[lang=ar][dir=rtl]")
        assert sample.inner_text() == two
        # the font has one weight: bold would be a smeared one
        assert sample.evaluate("e => getComputedStyle(e).fontWeight") == "400"
        letters.append(sample.evaluate("e => parseFloat(getComputedStyle(e).fontSize)"))
        assert button.get_attribute("aria-pressed") == str(size == "11").lower()
    width = page.evaluate(
        "document.querySelector('.qpage').getBoundingClientRect().width"
    )
    layout = json.loads((ASSETS / "layout.json").read_text())["sizes"]
    assert letters == pytest.approx(
        [width / layout[s]["width_em"] for s in SIZES], rel=0.01
    )
    marked = page.evaluate(
        "[...document.querySelectorAll('#sheet button')].map((b) => getComputedStyle(b).borderTopWidth)"
    )
    assert marked[1] != marked[0] == marked[2]
    touch(page, "touchStart", (0, 200, 40))  # outside
    touch(page, "touchEnd")
    page.wait_for_selector("#sheet", state="hidden")
    assert ribbons(page) == []


def test_back(open_app):
    page = open_app()
    tap(page, "#text-size")
    assert page.evaluate("App.back()") is True
    assert not page.is_visible("#sheet") and page.is_visible("#view")
    assert page.evaluate("App.back()") is True
    assert page.is_visible("#home") and not page.is_visible("#view")
    assert page.evaluate("App.back()") is False
    tap(page, "#continue")
    assert page.is_visible("#view") and not page.is_visible("#home")


def test_back_to_reading_keeps_the_page(open_app):
    page = open_app()
    assert turned(page, 150, 0) == 2
    tap(page, "#home-button")
    page.set_viewport_size({"width": 411, "height": 816})
    tap(page, "text=Continue reading")
    page.wait_for_timeout(100)
    assert at(page) == 2 and page.evaluate(FIT)["bad"] == []
