import json
import re

import layout as lo
from playwright.sync_api import sync_playwright

SPACE = 0.1


def natural(units, i, j):
    return sum(w for w, _ in units[i:j]) + SPACE * (j - i - 1)


def spans(counts):
    at = 0
    for n in counts:
        yield at, at + n
        at += n


def test_no_single_word_left_on_the_last_line():
    # greedy gives 3 + 1
    assert lo.break_lines([(3.0, 1)] * 4, 9.5, SPACE) == [2, 2]


def test_every_word_once_and_no_line_needs_squeezing():
    units = [
        (w, t)
        for w, t in zip([4, 1, 3, 2, 4.5, 0.7, 2, 3, 1] * 5, [1, 2] * 23, strict=False)
    ]
    counts = lo.break_lines(units, 8.2, SPACE)
    assert sum(counts) == len(units)
    for i, j in spans(counts):
        gaps = sum(t for _, t in units[i:j]) - 1
        assert natural(units, i, j) + gaps * (lo.GAP_MIN - SPACE) <= 8.2 + 1e-9


def test_a_banned_line_is_not_used():
    units = [(3.0, 1)] * 6
    assert lo.break_lines(units, 9.5, SPACE) == [3, 3]
    assert (0, 3) not in set(spans(lo.break_lines(units, 9.5, SPACE, {(0, 3)})))


def surah(rows, bismillah=True):
    return bismillah, [1] * rows


def test_fatihah_alone_and_second_surah_on_a_new_page():
    assert lo.paginate([surah(4), surah(3)], 11) == [
        [0, -1, 1, 1, 1, 1],
        [0, -1, 1, 1, 1],
    ]


def test_heading_takes_two_lines_of_text_with_it():
    # after surah 2 four rows are left: heading, Bismillah and two lines still fit
    fits = lo.paginate([surah(1), surah(5), surah(3)], 11)
    assert fits[1][7:] == [0, -1, 1, 1]
    # three rows left: heading, Bismillah and one line would, so the page ends early
    early = lo.paginate([surah(1), surah(6), surah(3)], 11)
    assert early[1] == [0, -1] + [1] * 6
    assert early[2] == [0, -1, 1, 1, 1]


def test_a_one_line_surah_needs_only_that_line():
    pages = lo.paginate([surah(1), surah(6), surah(1, False)], 10)
    assert pages[1][-2:] == [0, 1]


def test_words_never_closer_than_readable_and_both_files_agree():
    # at 0.12 em neighbouring words looked like one
    js = (lo.ASSETS / "page.js").read_text(encoding="utf-8")
    assert "const GAP_FLOOR = 0.16;" in js
    assert lo.GAP_MIN == 0.16


def test_size_9_has_al_fatihah_whole_on_page_1():
    # heading, Bismillah and 8 lines of two words: 10 rows, one more than a page of size 9 holds
    ayah = {"w": [f"w{i}" for i in range(16)], "s": ""}
    quran = {
        "bismillah": "b",
        "surahs": [
            {"n": n, "bismillah": True, "ar": "x", "ayahs": [ayah]} for n in (1, 2)
        ],
    }

    def widths(texts):
        em = {"w": 3.8, " ": 0.1}
        return [
            sum(em.get(t[0], 0.1) for t in text.split()) + 0.1 * text.strip().count(" ")
            if text.strip()
            else 0.1
            for text in texts
        ]

    pages = lo.build(quran, widths, {}, {})["sizes"]["9"]["pages"]
    assert pages[0] == [0, -1] + [2] * 8
    assert pages[1][:2] == [0, -1]


# (surah, ayah, word; None = the ayah ring): top and bottom of the ink and its vertical centre, in px,
# as Android WebView 145 draws them at 56 px. Chromium 160 lifts the signs of an unrepaired font.
PHONE = {
    (2, 7, 6): (84, 145, 119.24),
    (2, 5, 0): (70, 157, 114.87),
    (33, 4, 11): (54, 140, 106.21),
    (5, 111, 3): (69, 155, 117.67),
    (7, 165, 13): (69, 161, 120.76),
    (3, 73, None): (66, 144, 112.16),
    # the one word here that needs the small hamza repair
    (35, 12, 6): (70, 159, 119.65),
    # three signs side by side over a ring, signs over the small five, kasra under the small hamza
    (3, 171, None): (74, 144, 113.31),
    (47, 4, 19): (67, 140, 111.77),
    (2, 54, 12): (65, 154, 117.36),
}

INK_JS = """async (texts) => {
  await document.fonts.load('56px Quran', texts.join(''));
  const g = Object.assign(document.createElement('canvas'), {width: 520, height: 220}).getContext('2d', {willReadFrequently: true});
  g.font = '56px Quran'; g.direction = 'rtl'; g.textAlign = 'right';
  return texts.map((t) => {
    g.clearRect(0, 0, 520, 220);
    g.fillText(t, 480, 130);
    const d = g.getImageData(0, 0, 520, 220).data;
    let n = 0, sum = 0, top = 220, bottom = 0;
    for (let i = 3; i < d.length; i += 4) if (d[i] > 110) {
      const y = Math.floor(i / 4 / 520);
      n += 1; sum += y; top = Math.min(top, y); bottom = Math.max(bottom, y);
    }
    return [top, bottom, sum / n];
  });
}"""


def test_signs_stand_at_the_heights_of_android_webview():
    quran = json.loads(lo.QURAN.read_bytes())
    texts = []
    for s, a, w in PHONE:
        surah = quran["surahs"][s - 1]
        texts.append(
            lo.surah_units({"n": s, "ayahs": surah["ayahs"][:a]})[-1][-1]
            if w is None
            else surah["ayahs"][a - 1]["w"][w]
        )
    with sync_playwright() as p:
        browser = p.chromium.launch()
        got = lo.open_harness(browser).evaluate(INK_JS, texts)
        browser.close()
    off = [
        f"{key} {text}: top, bottom, centre {[top, bottom, round(cy, 2)]}, phone {list(want)}"
        for (key, want), text, (top, bottom, cy) in zip(
            PHONE.items(), texts, got, strict=True
        )
        if abs(top - want[0]) > 2 or abs(bottom - want[1]) > 2 or abs(cy - want[2]) > 1
    ]
    assert not off, "\n".join(off)


STOP_SIGNS = "\u0614\u0615\u0617\u06d6-\u06dc\u08d5-\u08df"
# letters that end low, left clear by the signs after them; the first that stays clear is used
CARRIERS = "\u0631\u062f\u0648\u0632"

PIXELS_JS = """async (texts) => {
  await document.fonts.load('56px Quran', texts.join(''));
  const g = Object.assign(document.createElement('canvas'), {width: 520, height: 220}).getContext('2d', {willReadFrequently: true});
  g.font = '56px Quran'; g.direction = 'rtl'; g.textAlign = 'right';
  return texts.map((t) => {
    g.clearRect(0, 0, 520, 220);
    g.fillText(t, 480, 130);
    const d = g.getImageData(0, 0, 520, 220).data;
    const ink = [];
    for (let i = 3; i < d.length; i += 4) if (d[i] > 110) ink.push((i - 3) / 4);
    return ink;
  });
}"""


def sign_foot(drawn, letter):
    """Lowest row of the ink the signs add to the letter, None if it touches the letter."""
    signs = drawn - letter
    near = {i + dy * 520 + dx for i in letter for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
    if not signs or signs & near:
        return None
    return max(signs) // 520


def test_stacked_stop_signs_at_a_words_end_stand_as_high_as_one():
    quran = json.loads(lo.QURAN.read_bytes())
    # not after the small five (U+08E2): the print sets the signs over it low
    end = re.compile(f"(?<![\u08e2{STOP_SIGNS}])[{STOP_SIGNS}]{{2,}}$")
    runs = sorted(
        {
            m.group()
            for surah in quran["surahs"]
            for ayah in surah["ayahs"]
            for word in ayah["w"]
            if (m := end.search(word))
        }
    )
    assert runs
    texts = list(CARRIERS) + [
        c + tail for c in CARRIERS for run in runs for tail in (run, run[0])
    ]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        got = lo.open_harness(browser).evaluate(PIXELS_JS, texts)
        browser.close()
    ink = {t: set(pixels) for t, pixels in zip(texts, got, strict=True)}
    off = []
    for run in runs:
        name = " ".join(f"{ord(c):04X}" for c in run)
        for c in CARRIERS:
            stack = sign_foot(ink[c + run], ink[c])
            single = sign_foot(ink[c + run[0]], ink[c])
            if stack is not None and single is not None:
                if abs(stack - single) > 1:
                    off.append(f"{name}: foot at row {stack}, single {single}")
                break
        else:
            off.append(f"{name}: touches every carrier")
    assert not off, f"{len(off)} of {len(runs)} stacks wrong\n" + "\n".join(off)
