"""Build app/src/main/assets/layout.json: where every line and page breaks, in three text sizes.

Exit codes: 0 written, 1 a check failed, 2 the self-test failed. Nothing is written on 1 or 2.
"""

import argparse
import copy
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "app/src/main/assets"
QURAN = ASSETS / "quran.json"
OUT = ASSETS / "layout.json"
FONT = ASSETS / "indopak.otf"  # built by tools/font.py

# name: rows on a page, text width in em (341 px on a 411 px screen: 28.8, 34 and 41.6 px letters)
SIZES = {"13": (13, 11.85), "11": (11, 10.03), "9": (9, 8.2)}
# page 1 where it differs: Al-Fatihah whole on one page, in letters 9/10 the size
FIRST = {"9": (10, 9.11)}
ROW_EM = 1.88
GAP_MIN = 0.16
GAP_WANTED = 0.3
GAP_CAP = 0.9  # page.js draws no wider; here only for the report
TEXT_PX = 341
NATURAL_PX = 34  # the stored widths must match the drawing within half a pixel at this letter size
BASMALA_PROBE = ("بِسْمِ", 1.21)  # width in em in the pinned font
INDEX_MS = 300

HEADING, BISMILLAH = 0, -1
AYAH_END = "\u06dd"
SURAH_WORD = "سُورَةُ"
TO_ARABIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

# costs of a line a surah should not have, far above any uneven gap
LONE_WORD = 1e6
BANNED = 1e7


# ---------- breaking ----------


def break_lines(units, width, space, banned=frozenset()):
    """How many units go on each line of one surah, the gaps as even as possible over the whole surah.

    units: (width in em with its inner spaces, words and marks in it). banned: (from, to) lines to avoid.
    """
    end = len(units)
    best = [0.0] + [float("inf")] * end
    back = [0] * (end + 1)
    for j in range(1, end + 1):
        ink, tokens = 0.0, 0
        for i in range(j - 1, -1, -1):
            ink += units[i][0]
            tokens += units[i][1]
            natural = ink + space * (j - i - 1)
            gaps = tokens - 1
            if natural + gaps * (GAP_MIN - space) > width:
                break
            gap = space + (width - natural) / gaps if gaps else 3.0
            if j - i == 1 and end > 1:
                cost = LONE_WORD
            elif j == end and gap >= GAP_WANTED:
                cost = 0.0
            else:
                # steeper below: the words of this font almost touch long before the minimum
                cost = (
                    (min(gap, 3.0) - GAP_WANTED) / (0.2 if gap > GAP_WANTED else 0.1)
                ) ** 4
            if (i, j) in banned:
                cost += BANNED
            if best[i] + cost < best[j]:
                best[j], back[j] = best[i] + cost, i
        if best[j] == float("inf"):
            raise ValueError(f"word {j - 1} does not fit a line of {width} em")
    counts, j = [], end
    while j:
        counts.append(j - back[j])
        j = back[j]
    return counts[::-1]


def paginate(surahs, rows, first=None):
    """surahs: (has a Bismillah line, words per text line). Returns pages of rows as in layout.json.

    first: rows on page 1, if it holds another number.
    """
    pages = [[]]
    for n, (bismillah, counts) in enumerate(surahs):
        head = [HEADING, BISMILLAH] if bismillah else [HEADING]
        # Al-Fatihah stands alone
        if pages[-1] and (
            n == 1 or len(pages[-1]) + len(head) + min(2, len(counts)) > rows
        ):
            pages.append([])
        for row in head + counts:
            if len(pages[-1]) == (first if first and len(pages) == 1 else rows):
                pages.append([])
            pages[-1].append(row)
    return pages


# ---------- the text ----------


def surah_units(surah):
    """One list of tokens per word; the ayah mark rides on the last word of its ayah."""
    units = []
    for a, ayah in enumerate(surah["ayahs"], 1):
        units += [[w] for w in ayah["w"]]
        # Al-Fatihah 6 has no ring and no number in print
        bare = surah["n"] == 1 and a == 6
        units[-1].append(
            ayah["s"] if bare else AYAH_END + str(a).translate(TO_ARABIC) + ayah["s"]
        )
    return units


def walk(quran, pages):
    """(page, row, n, surah number, from, to): from and to count the surah's units."""
    surah, at = 0, 0
    for p, page in enumerate(pages):
        for r, n in enumerate(page):
            if n == HEADING:
                surah, at = surah + 1, 0
            yield p, r, n, surah, at, at + max(n, 0)
            at += max(n, 0)


def row_texts(quran, pages):
    units = [surah_units(s) for s in quran["surahs"]]
    for p, r, n, s, i, j in walk(quran, pages):
        if n == HEADING:
            yield p, r, f"{SURAH_WORD} {quran['surahs'][s - 1]['ar']}"
        elif n == BISMILLAH:
            yield p, r, quran["bismillah"]
        else:
            yield p, r, " ".join(t for unit in units[s - 1][i:j] for t in unit)


def build(quran, widths, meta, banned):
    units = [surah_units(s) for s in quran["surahs"]]
    words = sorted({t for u in units for unit in u for t in unit} | {" "})
    em = dict(zip(words, widths(words), strict=True))
    space = em[" "]
    sized = [
        [(sum(em[t] for t in unit) + space * (len(unit) - 1), len(unit)) for unit in u]
        for u in units
    ]
    sizes = {}
    for name, (rows, width) in SIZES.items():
        first_rows, first_width = FIRST.get(name, (rows, width))
        # surah 1 is page 1, alone
        widest = [first_width] + [width] * (len(quran["surahs"]) - 1)
        while True:
            surahs = [
                (
                    s["bismillah"],
                    break_lines(
                        sized[i], widest[i], space, banned.get((name, i + 1), set())
                    ),
                )
                for i, s in enumerate(quran["surahs"])
            ]
            pages = paginate(surahs, rows, first_rows)
            texts = list(row_texts(quran, pages))
            natural = [[] for _ in pages]
            too_wide = 0
            # the font spaces and joins some neighbours wider than the sum of the words: measure whole rows
            for (p, _, n, s, i, j), (_, _, text), w in zip(
                walk(quran, pages), texts, widths([t for _, _, t in texts]), strict=True
            ):
                natural[p].append(round(w * 100))
                if (
                    n > 0
                    and w - (len(text.split(" ")) - 1) * (space - GAP_MIN)
                    > widest[s - 1]
                ):
                    if (i, j) in banned.setdefault((name, s), set()):
                        raise ValueError(
                            f"size {name} surah {s}: no break without squeezing"
                        )
                    banned[name, s].add((i, j))
                    too_wide += 1
            if not too_wide:
                break
        sizes[name] = {
            "rows": rows,
            "width_em": width,
            "row_em": ROW_EM,
            "pages": pages,
            "natural": natural,
        }
        if name in FIRST:
            sizes[name]["first"] = {"rows": first_rows, "width_em": first_width}
    return {**meta, "sizes": sizes}


# ---------- the browser ----------

HARNESS = """<!DOCTYPE html><meta charset=utf-8><link rel=stylesheet href=page.css>
<style>body{margin:0;width:411px;background:#fff}</style>
<div class=qframe><div id=page></div></div><script src=page.js></script>"""

# Widths in em as the DOM sets them: a canvas places U+08E2, a sign from another run, 0.1 em closer.
WIDTHS_JS = """async (texts) => {
  await document.fonts.load('100px Quran', texts.join(''));
  const box = document.createElement('div');
  box.className = 'qpage';
  box.style.fontSize = '100px';
  const spans = texts.map((t) => {
    const line = box.appendChild(document.createElement('div'));
    const span = line.appendChild(document.createElement('span'));
    span.style.whiteSpace = 'nowrap';
    span.textContent = t || '';
    return span;
  });
  document.body.append(box);
  const widths = spans.map((s) => (s.textContent === ' ' ? null : s.getBoundingClientRect().width / 100));
  box.remove();
  const c = document.createElement('canvas').getContext('2d');
  c.font = '100px Quran';
  return widths.map((w) => w ?? c.measureText(' ').width / 100);
}"""

FONT_JS = """async ([text]) => {
  await document.fonts.load('100px Quran', text).catch(() => {});
  const face = [...document.fonts].find((f) => f.family.includes('Quran'));
  const c = document.createElement('canvas').getContext('2d');
  c.font = '100px Quran'; c.direction = 'rtl';
  return { status: face ? face.status : 'none', ok: document.fonts.check('100px Quran', text), width: c.measureText(text).width / 100 };
}"""

INDEX_JS = """([quran, layout]) => {
  const t = performance.now();
  globalThis.book = QuranPage.index(quran, layout);
  return performance.now() - t;
}"""

LOOKUP_JS = """(ayahs) => Object.fromEntries(Object.keys(book.sizes).map((size) => {
  const firsts = Array.from({ length: book.pageCount(size) }, (_, i) => book.firstOf(size, i + 1));
  return [size, {
    pages: ayahs.map(([s, a]) => book.pageOf(size, s, a, 0)),
    firsts,
    back: firsts.map(([s, a, w]) => book.pageOf(size, s, a, w)),
  }];
}))"""

# Draws pages with page.js and reads back what stands in the DOM. Two rows whose ink boxes meet are
# drawn again, each alone on its own canvas at the places the DOM put them, and compared pixel by pixel.
ROWS_JS = """({ size, pages, lower, font }) => {
  const el = document.getElementById('page');
  el.style.fontFamily = font || '';
  const pad = 40, zoom = 2;
  const space = document.createElement('canvas').getContext('2d');
  space.textRendering = 'geometricPrecision';
  // each word at the place the DOM gave it; U+08E2 is a run of its own there, so it is one here too
  const alone = (line, dx, baseline, px, width, height) => {
    const canvas = new OffscreenCanvas(width * zoom, height * zoom);
    const c = canvas.getContext('2d', { willReadFrequently: true });
    c.scale(zoom, zoom);
    c.font = `${px}px Quran`; c.direction = 'rtl'; c.textAlign = 'right';
    c.textRendering = 'geometricPrecision';
    const range = document.createRange();
    const walker = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      for (const part of node.data.matchAll(/\u08e2|[^ \u08e2]+/g)) {
        range.setStart(node, part.index);
        range.setEnd(node, part.index + part[0].length);
        c.fillText(part[0], range.getBoundingClientRect().right + dx, baseline);
      }
    }
    return c.getImageData(0, 0, canvas.width, canvas.height).data;
  };
  return pages.map((page) => {
    QuranPage.draw(el, book, size, page);
    const rows = [...el.querySelectorAll('.row')];
    if (lower && rows[lower]) rows[lower].style.cssText = 'position:relative;top:20px';
    const m = QuranPage.measure(el);
    const px = parseFloat(el.style.fontSize);
    space.font = `${px}px Quran`;
    const box = el.getBoundingClientRect();
    const out = rows.map((row, i) => {
      const text = row.textContent;
      const gaps = text.split(' ').length - 1;
      return {
        text,
        kind: row.classList.contains('head') ? 'head' : row.classList.contains('bism') ? 'bism' : 'text',
        natural: m[i].natural / px,
        gap: gaps ? (space.measureText(' ').width + (parseFloat(row.firstChild.style.wordSpacing) || 0)) / px : null,
        squeezed: m[i].squeezed,
        space: space.measureText(' ').width / px,
        shared: 0,
      };
    });
    for (let i = 0; i + 1 < rows.length; i += 1) {
      const y0 = Math.floor(m[i + 1].top) - 1, y1 = Math.ceil(m[i].bottom) + 1;
      if (y1 - y0 <= 2) continue;
      const [a, b] = [i, i + 1].map((k) => alone(
        rows[k].firstChild,
        pad - box.left,
        rows[k].getBoundingClientRect().top - box.top + 1.3 * px - y0,
        px, Math.ceil(box.width) + 2 * pad, y1 - y0));
      for (let k = 3; k < a.length; k += 4) if (a[k] > 64 && b[k] > 64) out[i].shared += 1;
    }
    return out;
  });
}"""


def open_harness(browser, broken_font=False, scale=1):
    """A page at app.invalid serving page.js, page.css and the app's font from memory."""
    css = (ASSETS / "page.css").read_text(encoding="utf-8")
    if broken_font:
        css = css.replace("indopak.otf", "nothing.otf")
    files = {
        "/": (HARNESS.encode(), "text/html; charset=utf-8"),
        "/page.css": (css.encode(), "text/css"),
        "/page.js": (
            (ASSETS / "page.js").read_bytes(),
            "text/javascript; charset=utf-8",
        ),
        "/indopak.otf": (FONT.read_bytes(), "font/otf"),
    }
    for art in ASSETS.glob("*.svg"):
        files[f"/{art.name}"] = (art.read_bytes(), "image/svg+xml")
    page = browser.new_page(
        viewport={"width": 411, "height": 900}, device_scale_factor=scale
    )

    def serve(route):
        found = files.get(route.request.url.removeprefix("http://app.invalid"))
        if found:
            route.fulfill(body=found[0], content_type=found[1])
        else:
            route.fulfill(status=404, body="")

    page.route("**/*", serve)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://app.invalid/")
    return page


# ---------- checks ----------


def check_font(page):
    got = page.evaluate(FONT_JS, [BASMALA_PROBE[0]])
    if (
        got["status"] == "loaded"
        and got["ok"]
        and abs(got["width"] - BASMALA_PROBE[1]) < 0.011
    ):
        return []
    return [f"the font is not the pinned one: {got}, wanted width {BASMALA_PROBE[1]}"]


def check_rules(quran, layout):
    """Heading and Al-Fatihah rules, read from the layout alone."""
    bad = []
    for name, size in layout["sizes"].items():
        pages = size["pages"]
        lines = [0] * 115
        for _, _, n, s, _, _ in walk(quran, pages):
            lines[s] += n > 0
        surah = 0
        for p, page in enumerate(pages, 1):
            if len(page) > (size.get("first", size) if p == 1 else size)["rows"]:
                bad.append(f"size {name} page {p}: {len(page)} rows")
            for r, n in enumerate(page):
                if n != HEADING:
                    continue
                surah += 1
                want = [BISMILLAH] if quran["surahs"][surah - 1]["bismillah"] else []
                rest = page[r + 1 :]
                text = rest[len(want) : len(want) + min(2, lines[surah])]
                if (
                    rest[: len(want)] != want
                    or len(text) < min(2, lines[surah])
                    or min(text, default=0) <= 0
                ):
                    bad.append(
                        f"size {name} page {p}: heading of surah {surah} without its lines"
                    )
                if surah == 2 and r != 0:
                    bad.append(
                        f"size {name} page {p}: Al-Baqarah does not start a page"
                    )
        if pages[0][0] != HEADING or HEADING in pages[0][1:] or pages[1][0] != HEADING:
            bad.append(f"size {name}: Al-Fatihah does not stand alone on page 1")
    return bad


def check_index(page, quran, layout):
    ayahs = [
        (s["n"], a) for s in quran["surahs"] for a in range(1, len(s["ayahs"]) + 1)
    ]
    got = page.evaluate(LOOKUP_JS, ayahs)
    bad = []
    for name, size in layout["sizes"].items():
        where, firsts = {}, {}
        word_at = [
            [
                (a, w)
                for a, ayah in enumerate(s["ayahs"], 1)
                for w in range(len(ayah["w"]))
            ]
            for s in quran["surahs"]
        ]
        for p, _, n, s, i, j in walk(quran, size["pages"]):
            if n <= 0:
                continue
            firsts.setdefault(p + 1, [s, *word_at[s - 1][i]])
            for a, w in word_at[s - 1][i:j]:
                if w == 0:
                    where[s, a] = p + 1
        view = got[name]
        wrong = [
            k for k, p in zip(ayahs, view["pages"], strict=True) if where.get(k) != p
        ]
        if wrong:
            bad.append(
                f"size {name}: pageOf wrong for {len(wrong)} ayahs, first {wrong[0]}"
            )
        if view["firsts"] != [firsts.get(p) for p in range(1, len(size["pages"]) + 1)]:
            bad.append(f"size {name}: firstOf disagrees with the rows")
        if view["back"] != list(range(1, len(size["pages"]) + 1)):
            bad.append(f"size {name}: a page start does not lead back to its page")
    return bad


def expected_tokens(quran, pages, upto):
    """The token stream of quran.json, as far as the first `upto` pages should reach."""
    tokens = []
    for s in quran["surahs"]:
        tokens += f"{SURAH_WORD} {s['ar']}".split(" ")
        if s["bismillah"]:
            tokens += quran["bismillah"].split(" ")
        tokens += [t for unit in surah_units(s) for t in unit]
    if upto == len(pages):
        return tokens
    return tokens[
        : sum(len(t.split(" ")) for p, _, t in row_texts(quran, pages) if p < upto)
    ]


def check_drawn(page, quran, layout, name, upto=None, lower=None, font=None):
    """Draws pages 1..upto of one size. Returns (failures by check, rows per page)."""
    size = layout["sizes"][name]
    upto = upto or len(size["pages"])
    drawn = []
    for start in range(1, upto + 1, 50):
        pages = list(range(start, min(start + 50, upto + 1)))
        drawn += page.evaluate(
            ROWS_JS, {"size": name, "pages": pages, "lower": lower, "font": font}
        )
    bad = {"text": [], "natural": [], "gaps": [], "ink": []}
    want = expected_tokens(quran, size["pages"], upto)
    got = [t for rows in drawn for row in rows for t in row["text"].split(" ")]
    if got != want:
        at = next(
            (i for i, (a, b) in enumerate(zip(got, want, strict=False)) if a != b),
            min(len(got), len(want)),
        )
        bad["text"].append(
            f"size {name}: {len(got)} tokens drawn, {len(want)} wanted, first differ at {at}: {got[at : at + 3]} for {want[at : at + 3]}"
        )
    bare_mark = quran["surahs"][0]["ayahs"][5]["s"]  # 1:6, the one mark without U+06DD
    for p, rows in enumerate(drawn, 1):
        stored = size["natural"][p - 1]
        if len(rows) != len(stored):
            bad["natural"].append(
                f"size {name} page {p}: {len(rows)} rows drawn, {len(stored)} stored"
            )
        for r, (row, natural) in enumerate(zip(rows, stored, strict=False), 1):
            at = f"size {name} page {p} row {r}"
            first = row["text"].split(" ")[0]
            if first.startswith(AYAH_END) or first == bare_mark:
                bad["text"].append(f"{at}: begins with an ayah mark")
            if abs(row["natural"] - natural / 100) * NATURAL_PX > 0.5:
                bad["natural"].append(
                    f"{at}: drawn {row['natural']:.3f} em, stored {natural / 100}"
                )
            if row["squeezed"] or (
                row["gap"] is not None and row["gap"] < GAP_MIN - 1e-4
            ):
                bad["gaps"].append(
                    f"{at}: {'squeezed' if row['squeezed'] else 'gap ' + format(row['gap'], '.3f')}"
                )
            if row["shared"]:
                bad["ink"].append(
                    f"{at}: {row['shared']} pixels shared with the row below"
                )
    return bad, drawn


def check_all(page, quran, layout):
    bad = {"font": check_font(page)}
    ms = page.evaluate(INDEX_JS, [quran, layout])
    bad["index"] = check_index(page, quran, layout)
    if ms > INDEX_MS:
        bad["index"].append(f"index() took {ms:.0f} ms")
    bad["rules"] = check_rules(quran, layout)
    drawn = {}
    for name in layout["sizes"]:
        found, drawn[name] = check_drawn(page, quran, layout, name)
        for check, lines in found.items():
            bad.setdefault(check, []).extend(lines)
    return bad, drawn, ms


# ---------- self-test: each fault planted in a few pages must be caught ----------

SLICE = 6  # pages of the middle size

# plant in the book page.js draws from
DROP_WORD = "book.units[40].word = ''"
SWAP_WORDS = "[book.units[40].word, book.units[41].word] = [book.units[41].word, book.units[40].word]"
NINE_ROWS_LETTERS = "delete book.layout.sizes['9'].first"
OFF_BY_ONE = "const f = book.pageOf; book.pageOf = (s, a, b, c) => f(s, a, b, c) + 1"


def drop_last_mark(quran, layout):
    words = sum(
        n for page in layout["sizes"]["11"]["pages"][:SLICE] for n in page if n > 0
    )
    return f"for (let i = {words - 1}; i >= 0; i -= 1) if (book.units[i].mark) {{ book.units[i].mark = null; break; }}"


def change_stored(quran, layout):
    layout["sizes"]["11"]["natural"][0][3] += 5


def move_word_up(quran, layout):
    size = layout["sizes"]["11"]
    full = [
        (natural, p, r)
        for p, page in enumerate(size["pages"][:SLICE])
        for r, (n, natural) in enumerate(zip(page, size["natural"][p], strict=True))
        if n > 0 and r + 1 < len(page) and page[r + 1] > 1
    ]
    _, p, r = max(full)
    size["pages"][p][r] += 1
    size["pages"][p][r + 1] -= 1


def heading_last(quran, layout):
    for name, size in layout["sizes"].items():
        for p, page in enumerate(size["pages"][2:], 2):
            if HEADING in page[1:]:
                r = page.index(HEADING, 1)
                size["pages"][p + 1][:0] = page[r + 1 :]
                del page[r + 1 :]
                return
        raise AssertionError(f"no heading in the middle of a page at size {name}")


def baqarah_on_page_one(quran, layout):
    pages = layout["sizes"]["11"]["pages"]
    pages[0] += pages[1][:3]  # still within 11 rows, so only this rule can object
    del pages[1][:3]


# (name, the check that must catch it, plant in the layout, plant in the browser)
FAULTS = [
    ("a word dropped from a row", "text", None, {"js": DROP_WORD}),
    ("two words swapped", "text", None, {"js": SWAP_WORDS}),
    ("the last mark missing", "text", None, {"js": drop_last_mark}),
    ("one stored width changed", "natural", change_stored, {}),
    ("drawn with another font", "natural", None, {"font": "serif"}),
    ("a word moved to the row above", "gaps", move_word_up, {}),
    ("a row drawn 20 px too low", "ink", None, {"lower": 1}),
    ("a heading as the last row of a page", "rules", heading_last, {}),
    ("Al-Baqarah on the Fatihah page", "rules", baqarah_on_page_one, {}),
    ("font file name wrong", "font", None, {"broken_font": True}),
    ("page lookup off by one", "index", None, {"js": OFF_BY_ONE}),
    (
        "size 9 page 1 in the letter size of 9 rows",
        "gaps",
        None,
        {"js": NINE_ROWS_LETTERS, "size": "9", "upto": 1},
    ),
]


def slice_checks(
    browser,
    quran,
    layout,
    js=None,
    lower=None,
    font=None,
    broken_font=False,
    size="11",
    upto=SLICE,
):
    page = open_harness(browser, broken_font)
    try:
        bad = {"font": check_font(page), "rules": check_rules(quran, layout)}
        if broken_font:
            return bad
        page.evaluate(INDEX_JS, [quran, layout])
        if js:
            page.evaluate(f"() => {{ {js(quran, layout) if callable(js) else js}; }}")
        bad["index"] = check_index(page, quran, layout)
        bad.update(check_drawn(page, quran, layout, size, upto, lower, font)[0])
        return bad
    finally:
        page.close()


def self_test(browser, quran, layout):
    failed = [
        f"the real slice fails {k}: {v[0]}"
        for how in ({}, {"size": "9", "upto": 1})
        for k, v in slice_checks(browser, quran, layout, **how).items()
        if v
    ]
    for name, check, plant, how in FAULTS:
        try:
            planted = copy.deepcopy(layout)
            if plant:
                plant(quran, planted)
            found = slice_checks(browser, quran, planted, **how)[check]
        except Exception as e:  # a checker that crashes has not caught anything
            failed.append(f"{name}: {type(e).__name__} {e}")
            continue
        if found:
            print(f"planted {name}: caught by {check}: {found[0]}")
        else:
            failed.append(f"{name}: not caught by {check}")
    return failed


# ---------- build ----------


def font_sha256():
    return hashlib.sha256(FONT.read_bytes()).hexdigest()


def ban_collisions(quran, layout, drawn, banned, turn):
    """Forbid one of each two rows that share ink, so that the surah breaks differently."""
    for name, size in layout["sizes"].items():
        rows = {(p, r): (n, s, i, j) for p, r, n, s, i, j in walk(quran, size["pages"])}
        for p, page in enumerate(drawn[name]):
            for r, row in enumerate(page):
                if not row["shared"]:
                    continue
                pair = [rows[p, r], rows[p, r + 1]]
                if turn % 2:
                    pair.reverse()
                # a heading or Bismillah line cannot break differently
                n, s, i, j = pair[0] if pair[0][0] > 0 else pair[1]
                if n > 0:
                    banned.setdefault((name, s), set()).add((i, j))


def report(quran, layout, drawn):
    for name, size in layout["sizes"].items():
        rows = list(walk(quran, size["pages"]))
        units = [
            [
                (a, w)
                for a, ayah in enumerate(s["ayahs"], 1)
                for w in range(len(ayah["w"]))
            ]
            for s in quran["surahs"]
        ]
        last = {s: (p, r) for p, r, n, s, _, _ in rows if n > 0}
        gaps, wide, capped = [], [], 0
        for p, r, n, s, i, _ in rows:
            row = drawn[name][p][r]
            if n <= 0 or row["gap"] is None or last[s] == (p, r):
                continue
            count = len(row["text"].split(" ")) - 1
            gaps.append(row["gap"])
            capped += row["gap"] > GAP_CAP - 1e-3
            width = (size.get("first", size) if p == 0 else size)["width_em"]
            free = row["space"] + (width - row["natural"]) / count
            wide.append((free, f"{s}:{units[s - 1][i][0]} page {p + 1} row {r + 1}"))
        gaps.sort()
        total = sum(len(page) for page in size["pages"])
        holds = len(size["pages"]) * size["rows"]
        holds += size.get("first", size)["rows"] - size["rows"]
        print(
            f"size {name}: {len(size['pages'])} pages, {total} rows, {holds - total} empty rows, "
            f"gap median {statistics.median(gaps):.3f} p99 {gaps[int(len(gaps) * 0.99)]:.3f} max {gaps[-1]:.3f} em, {capped} rows at the cap"
        )
        for free, at in sorted(wide, reverse=True)[:10]:
            print(f"  wide: {at}: {free:.3f} em before the cap")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build layout.json or refuse.")
    parser.add_argument("--self-test", action="store_true", help="only the self-test")
    args = parser.parse_args(argv)
    from playwright import sync_api  # pyright: ignore[reportMissingImports]

    started = time.monotonic()
    raw = QURAN.read_bytes()
    quran = json.loads(raw)
    meta = {
        "release": quran["release"],
        "text_sha256": hashlib.sha256(raw).hexdigest(),
        "font_sha256": font_sha256(),
    }
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = open_harness(browser)
            if found := check_font(page):
                print(f"FAIL font: {found[0]}")
                return 1
            banned = {}
            for turn in range(12):
                layout = build(
                    quran, lambda texts: page.evaluate(WIDTHS_JS, texts), meta, banned
                )
                if args.self_test:
                    break
                bad, drawn, ms = check_all(page, quran, layout)
                print(
                    f"round {turn + 1}: {len(bad['ink'])} row pairs share ink; {time.monotonic() - started:.0f} s"
                )
                for line in bad["ink"]:
                    print(f"  ink {line}")
                if not bad["ink"]:
                    break
                ban_collisions(quran, layout, drawn, banned, turn)
            if not args.self_test:
                for check, found in bad.items():
                    print(f"{check}: {len(found)} problems")
                    for line in found[:10]:
                        print(f"FAIL {check}: {line}")
                report(quran, layout, drawn)
                print(f"index(): {ms:.0f} ms")
                if any(bad.values()):
                    return 1
            failed = self_test(browser, quran, layout)
            for f in failed:
                print(f"SELF-TEST {f}")
            print(f"self-test: {len(FAULTS)} faults planted, {len(failed)} failures")
            if failed:
                return 2
            if args.self_test:
                return 0
        finally:
            browser.close()
    data = (json.dumps(layout, separators=(",", ":")) + "\n").encode()
    tmp = OUT.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(OUT)
    print(f"wrote {OUT} ({len(data)} bytes)")
    print(f"{time.monotonic() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
