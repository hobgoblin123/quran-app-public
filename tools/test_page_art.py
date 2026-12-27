"""The frame, the surah heading and the page box, as Chromium draws them on a 411 px screen at 2.625.

Needs quran.json and layout.json in the assets (run tools/layout.py first).
"""

import io
import json

import layout as lo
import pytest
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

MAROON, YELLOW = (0x7A, 0x1F, 0x1F), (0xDC, 0xE8, 0x6A)

ART = ("frame.svg", "frame-opening.svg", "head.svg", "star.svg")

QURAN = json.loads(lo.QURAN.read_bytes())
LAYOUT = json.loads(lo.OUT.read_bytes())


def fulfil(body, kind):
    return lambda route: route.fulfill(body=body, content_type=kind)


def serve_art(page):
    for name in ART:
        path = lo.ASSETS / name
        if path.exists():
            page.route(f"**/{name}", fulfil(path.read_bytes(), "image/svg+xml"))


def open_page(browser):
    page = lo.open_harness(browser, scale=2.625)
    serve_art(page)
    assert lo.check_font(page) == []
    page.evaluate(lo.INDEX_JS, [QURAN, LAYOUT])
    return page


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        try:
            yield b
        finally:
            b.close()


@pytest.fixture(scope="module")
def page(browser):
    return open_page(browser)


def draw(page, size, n):
    page.evaluate(
        "async ([s, n]) => { QuranPage.draw(document.getElementById('page'), book, s, n);"
        " await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); }",
        [size, n],
    )


def sample_pages(size):
    pages = LAYOUT["sizes"][size]["pages"]
    rows = LAYOUT["sizes"][size]["rows"]
    mid = next(i for i, p in enumerate(pages, 1) if i > 2 and 0 in p[1:])
    top = next(i for i, p in enumerate(pages, 1) if i > 2 and p[0] == 0)
    empty = next(i for i, p in enumerate(pages, 1) if i > 2 and rows - len(p) >= 2)
    return sorted({1, 2, mid, top, empty, len(pages)})


@pytest.mark.parametrize("size", list(LAYOUT["sizes"]))
def test_page_box_keeps_its_size(page, size):
    for n in sample_pages(size):
        draw(page, size, n)
        got = page.evaluate(
            """() => {
            const f = document.querySelector('.qframe').getBoundingClientRect();
            const t = document.getElementById('page').getBoundingClientRect();
            const end = document.querySelector('.end');
            return { frame: f.width, width: t.width, height: t.height,
              rows: document.querySelectorAll('.row').length, end: end ? end.getBoundingClientRect().bottom - t.bottom : null };
        }"""
        )
        assert got["frame"] == 411, n
        assert abs(got["width"] - 341) <= 1 and abs(got["height"] - 704) <= 1, (n, got)
        sizes = LAYOUT["sizes"][size]
        holds = (sizes.get("first", sizes) if n == 1 else sizes)["rows"]
        assert (got["end"] is not None) == (holds - got["rows"] >= 2), (n, got)
        assert got["end"] is None or abs(got["end"]) <= 1, (n, got)


def shot(page, clip):
    return Image.open(io.BytesIO(page.screenshot(clip=clip))).convert("RGB")


@pytest.mark.parametrize("size", list(LAYOUT["sizes"]))
def test_every_heading_lies_in_the_white_panel(page, size):
    pages = LAYOUT["sizes"][size]["pages"]
    seen, bad = 0, []
    for n, rows in enumerate(pages, 1):
        if 0 not in rows:
            continue
        draw(page, size, n)
        for k in range(rows.count(0)):
            head = page.evaluate(
                """(k) => {
                const row = document.querySelectorAll('.row.head')[k];
                const r = row.getBoundingClientRect();
                const c = document.createElement('canvas').getContext('2d');
                const em = parseFloat(document.getElementById('page').style.fontSize);
                c.font = `${em}px Quran`; c.textRendering = 'geometricPrecision';
                return { name: row.textContent, x: r.x, y: r.y - .1 * em, width: r.width, height: r.height + .35 * em,
                  gap: (c.measureText(' ').width + parseFloat(row.firstChild.style.wordSpacing || 0)) / em };
            }""",
                k,
            )
            clip = {key: head[key] for key in ("x", "y", "width", "height")}
            with_name = shot(page, clip)
            hide = "(k) => { document.querySelectorAll('.row.head .line')[k].style.visibility = 'VIS'; }"
            page.evaluate(hide.replace("VIS", "hidden"), k)
            without = shot(page, clip)
            page.evaluate(hide.replace("VIS", ""), k)
            ink = (
                ImageChops.difference(with_name, without)
                .convert("L")
                .point(lambda v: 255 if v > 96 else 0)
            )
            white = (
                without.convert("L").point(lambda v: 255 if v > 245 else 0).convert("L")
            )
            assert ink.getbbox(), head["name"]
            outside = sum(ImageChops.subtract(ink, white).histogram()[1:])
            if outside or head["gap"] > 0.3 + 1e-4:
                bad.append((n, head["name"], outside, round(head["gap"], 3)))
            seen += 1
    assert seen == len(QURAN["surahs"])
    assert bad == [], f"{len(bad)} headings, first {bad[:5]}"


@pytest.mark.parametrize("size", list(LAYOUT["sizes"]))
def test_frame_is_drawn_and_the_opening_pages_have_their_own(page, size):
    for n, colour in ((3, MAROON), (1, YELLOW), (2, YELLOW), (4, MAROON)):
        draw(page, size, n)
        box = page.evaluate(
            "() => document.querySelector('.qframe').getBoundingClientRect().toJSON()"
        )
        got = shot(
            page, {"x": box["x"] + 13, "y": box["y"] + 13, "width": 1, "height": 1}
        ).getpixel((1, 1))
        assert all(abs(a - b) <= 8 for a, b in zip(got, colour, strict=True)), (n, got)
