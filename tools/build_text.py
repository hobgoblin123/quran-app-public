"""Build app/src/main/assets/quran.json from the pinned sources, or refuse.

Exit codes: 0 written, 1 a check failed, 2 the self-test failed. Nothing is written on 1 or 2.
"""

import argparse
import copy
import difflib
import functools
import hashlib
import json
import re
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
RESEARCH = ROOT / "research"
SRC_DIR = RESEARCH / "src"
OUT = ROOT / "app/src/main/assets/quran.json"

DK_COMMIT = "a8b256414e24e34ca1272452af8b0cdda337a745"
KFC_COMMIT = "93e6f64925ae76273520d636fcaaf061129f2316"
DK_URL = f"https://raw.githubusercontent.com/DigitalKhatt/digitalkhatt-js/{DK_COMMIT}/apps/site-angular/src"
# name under SRC_DIR: (sha256, URL or None: never downloaded)
SOURCES = {
    "dk/text.ts": (
        "35310a914f08379e370592d5d28ecae6224bba570cda1e97bab093d23f4cd3df",
        f"{DK_URL}/app/services/quran_text_indopak_15.ts",
    ),
    "dk/hb.otf": (
        "9776e1e17201cb416ad1fb8877c56c424fc54e30962aae2dcc251c849e297752",
        f"{DK_URL}/assets/fonts/hb/indopak.otf",
    ),
    "kfc/kfc.json": (
        "488c7768fb775348705c07715a553928163548506d388c4fe56207b95f5eceeb",
        f"https://raw.githubusercontent.com/fawazahmed0/quran-api/{KFC_COMMIT}/editions/ara-quranindopak.json",
    ),
    "tanzil/uthmani.txt": (
        "bf4f57b968d03f4131c070b1e285da9be0e0a108a21c910e872801ca273312c8",
        None,
    ),
    "tanzil/quran-data.xml": (
        "8867c1d88191472adec9db694b3cd9f135b1a2ef580574d32cf888dcb22c5c7a",
        None,
    ),
}

SURAH_WORD = "سُورَةُ"
AYAH_END = "\u06dd"
SPECIAL_END = "\u202e"  # Al-Fatihah 6 only; the app draws this mark itself
# mark, digits, then the signs written on it
MARK = re.compile(r"\s*\u06DD([٠-٩]+)([^\s\u0621-\u064A]*)")
TO_ARABIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")

PARA_STARTS = (
    "1:1 2:142 2:253 3:92 4:24 4:148 5:83 6:111 7:88 8:41 9:94 11:6 12:53 15:2 17:1 "
    "18:75 21:1 23:1 25:21 27:60 29:45 33:31 36:22 39:32 41:47 46:1 51:31 58:1 67:1 78:1"
).split()
# how many opening words make each para's name; para 1 is named from 2:1
PARA_NAME_WORDS = [
    int(n)
    for n in "1 1 2 2 1 3 2 2 2 1 1 3 2 1 2 2 2 2 2 2 3 2 2 2 2 1 3 3 2 1".split()
]
PARA_EN = (
    "Alif Lam Meem|Sayaqool|Tilkal Rusul|Lan Tana Loo|Wal Muhsanat|La Yuhibbullah|Wa Iza Samiu|"
    "Wa Lau Annana|Qalal Malau|Wa A'lamu|Ya'tazirun|Wa Ma Min Dabbah|Wa Ma Ubarriu|Rubama|"
    "Subhanallazi|Qala Alam|Iqtaraba Linnas|Qad Aflaha|Wa Qalallazina|Amman Khalaq|Utlu Ma Uhiya|"
    "Wa Man Yaqnut|Wa Mali|Faman Azlam|Ilaihi Yuraddu|Ha Meem|Qala Fama Khatbukum|"
    "Qad Sami Allah|Tabarakallazi|Amma"
).split("|")
SURAH_EN = (
    "Al-Fatihah|Al-Baqarah|Aal-E-Imran|An-Nisa|Al-Maidah|Al-Anam|Al-Araf|Al-Anfal|At-Tawbah|Yunus|"
    "Hud|Yusuf|Ar-Rad|Ibrahim|Al-Hijr|An-Nahl|Al-Isra|Al-Kahf|Maryam|Ta-Ha|"
    "Al-Anbiya|Al-Hajj|Al-Muminun|An-Nur|Al-Furqan|Ash-Shuara|An-Naml|Al-Qasas|Al-Ankabut|Ar-Rum|"
    "Luqman|As-Sajdah|Al-Ahzab|Saba|Fatir|Ya-Sin|As-Saffat|Sad|Az-Zumar|Ghafir|"
    "Fussilat|Ash-Shura|Az-Zukhruf|Ad-Dukhan|Al-Jathiyah|Al-Ahqaf|Muhammad|Al-Fath|Al-Hujurat|Qaf|"
    "Adh-Dhariyat|At-Tur|An-Najm|Al-Qamar|Ar-Rahman|Al-Waqiah|Al-Hadid|Al-Mujadilah|Al-Hashr|Al-Mumtahanah|"
    "As-Saff|Al-Jumuah|Al-Munafiqun|At-Taghabun|At-Talaq|At-Tahrim|Al-Mulk|Al-Qalam|Al-Haqqah|Al-Maarij|"
    "Nuh|Al-Jinn|Al-Muzzammil|Al-Muddaththir|Al-Qiyamah|Al-Insan|Al-Mursalat|An-Naba|An-Naziat|Abasa|"
    "At-Takwir|Al-Infitar|Al-Mutaffifin|Al-Inshiqaq|Al-Buruj|At-Tariq|Al-Ala|Al-Ghashiyah|Al-Fajr|Al-Balad|"
    "Ash-Shams|Al-Layl|Ad-Duha|Ash-Sharh|At-Tin|Al-Alaq|Al-Qadr|Al-Bayyinah|Az-Zalzalah|Al-Adiyat|"
    "Al-Qariah|At-Takathur|Al-Asr|Al-Humazah|Al-Fil|Quraysh|Al-Maun|Al-Kawthar|Al-Kafirun|An-Nasr|"
    "Al-Masad|Al-Ikhlas|Al-Falaq|An-Nas"
).split("|")

# invisible characters the text may hold; U+202E only once
ALLOWED_INVISIBLE = {"\u0020", "\u034f", SPECIAL_END}
# format characters by category, but they are drawn (the ayah ring and its disputed form)
DRAWN_FORMAT = {AYAH_END, "\u08e2"}
# South Asian ruku count is one above Tanzil's here
RUKU_EXTRA = {28: 1, 31: 1}
CONSONANT_EXCEPTIONS = {"72:16"}

STOP = set(
    "\u0615\u0617\u0614\u06d6\u06d8\u06d9\u06da\u06db\u06dc\u08d4\u08d5\u08d6\u08d7"
    "\u08da\u08db\u08dd\u08de\u08df\u08e0\u08e1\u08e2"
)
SAJDAH, RUKU = "\u08db", "\u08d6"
NOT_STOP = str.maketrans("", "", "".join(STOP))
# one sign written two ways: King Fahd's encoding to ours
KFC_MAP = str.maketrans(
    {
        "\u06e1": "\u0652",
        "\u0653": "\u089c",
        "\u0658": "\u0653",
        "\u06e0": "\u06df",
        "\u200f": None,
    }
)
DK_MAP = str.maketrans({"\u034f": None, SPECIAL_END: None})
# alif, waw, yeh and every hamza form
WEAK = set("\u0621\u0622\u0623\u0624\u0625\u0626\u0627\u0648\u0649\u064a\u0671")


# ---------- sources ----------


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def source_file(name):
    want, url = SOURCES[name]
    path = SRC_DIR / name
    if path.exists() and sha256(path.read_bytes()) == want:
        return path
    if url is None:
        sys.exit(
            f"Tanzil file missing or changed: {path} (wanted sha256 {want}); not downloaded"
        )
    with urllib.request.urlopen(url, timeout=60) as r:
        data = r.read()
    if sha256(data) != want:
        sys.exit(f"{url} gave sha256 {sha256(data)}, wanted {want}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def read_json(path, default=None):
    if default is not None and not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load():
    raw = source_file("dk/text.ts").read_text(encoding="utf-8")
    pages = [
        re.findall(r"'([^'\n]*)'", block)
        for block in re.findall(r"(?ms)^  \[\n(.*?)^  \]", raw)
    ]
    kfc = read_json(source_file("kfc/kfc.json"))["quran"]
    tanzil = {}
    for line in (
        source_file("tanzil/uthmani.txt").read_text(encoding="utf-8-sig").splitlines()
    ):
        if line.count("|") == 2:
            s, a, text = line.split("|")
            tanzil[int(s), int(a)] = text.strip()
    meta = ET.parse(source_file("tanzil/quran-data.xml")).getroot()
    return SimpleNamespace(
        pages=pages,
        kfc={(a["chapter"], a["verse"]): a["text"].strip() for a in kfc},
        tanzil=tanzil,
        counts={
            int(e.attrib["index"]): int(e.attrib["ayas"]) for e in meta.iter("sura")
        },
        sajdas={
            (int(e.attrib["sura"]), int(e.attrib["aya"])) for e in meta.iter("sajda")
        },
        rukus=Counter(int(e.attrib["sura"]) for e in meta.iter("ruku")),
        cmap=set(TTFont(source_file("dk/hb.otf")).getBestCmap() or {}),
        corrections=read_json(RESEARCH / "corrections.json"),
        verdicts=read_json(RESEARCH / "verdicts.json"),
        stop_verdicts=read_json(RESEARCH / "stop_verdicts.json", default=[]),
    )


# ---------- parsing ----------


def parse(pages):
    """Surahs with their ayahs, and for each page the ayah its first ayah text belongs to."""
    surahs, page_starts = [], []
    for page in pages:
        first = True
        for line in page:
            line = line.replace(SPECIAL_END, " " + AYAH_END)
            if line.startswith(SURAH_WORD):
                ar = line.removeprefix(SURAH_WORD).strip()
                surahs.append({"ar": ar, "bismillah": None, "text": []})
                continue
            surah = surahs[-1]
            if not surah["text"] and line.endswith(" " + AYAH_END):
                surah["bismillah"] = line.removesuffix(" " + AYAH_END)
                continue
            if first:
                page_starts.append((len(surahs) - 1, len(" ".join(surah["text"]))))
                first = False
            surah["text"].append(line)
    for n, surah in enumerate(surahs, 1):
        text = " ".join(surah.pop("text"))
        surah.update(n=n, ayahs=[], starts=[])
        end = 0
        for m in MARK.finditer(text):
            surah["starts"].append(end)
            surah["ayahs"].append(
                {
                    "n": int(m[1]),
                    "w": text[end : m.start()].strip().split(" "),
                    "s": m[2],
                }
            )
            end = m.end()
        surah["tail"] = text[end:]
    starts = []
    for si, offset in page_starts:
        # offset is the length before the joining space
        at = offset + 1 if offset else 0
        own = surahs[si]["starts"]
        i = sum(o <= at for o in own) - 1
        clean = i >= 0 and at - own[i] <= 1
        starts.append((si + 1, i + 1, clean))
    return surahs, starts


def ayahs_of(surahs):
    return {(s["n"], i): a for s in surahs for i, a in enumerate(s["ayahs"], 1)}


def ref(key):
    return f"{key[0]}:{key[1]}"


def units(surahs):
    """Comparison units: one per ayah, except Al-Fatihah, whose ayahs are numbered differently elsewhere."""
    ayahs = ayahs_of(surahs)
    out = {(1, 1): [((1, i), ayahs[1, i]) for i in range(1, 8) if (1, i) in ayahs]}
    out.update({k: [(k, a)] for k, a in ayahs.items() if k[0] != 1})
    return out


def kfc_unit(kfc, key):
    if key == (1, 1):
        return " ".join(kfc[1, i] for i in range(1, 8))
    return kfc.get(key, "")


# ---------- checks ----------


def check_structure(surahs, counts):
    bad = []
    if len(surahs) != 114:
        bad.append(f"{len(surahs)} surahs")
    total = sum(len(s["ayahs"]) for s in surahs)
    if total != 6236:
        bad.append(f"{total} ayahs")
    bism = surahs[0]["bismillah"]
    for s in surahs:
        n = s["n"]
        numbers = [a["n"] for a in s["ayahs"]]
        if numbers != list(range(1, len(numbers) + 1)):
            bad.append(f"surah {n}: ayah numbers not 1..n")
        if len(numbers) != counts.get(n):
            bad.append(f"surah {n}: {len(numbers)} ayahs, Tanzil {counts.get(n)}")
        if any("" in a["w"] for a in s["ayahs"]):
            bad.append(f"surah {n}: an empty word (double space or empty ayah)")
        if s["tail"].strip():
            bad.append(f"surah {n}: text after the last mark")
        if s["bismillah"] != (None if n == 9 else bism) or bism is None:
            bad.append(f"surah {n}: Bismillah missing, extra or different")
    return bad


def apply_corrections(surahs, corrections):
    ayahs, bad = ayahs_of(surahs), []
    for c in corrections:
        surah, ayah = c["ayah"].split(":")
        key = (int(surah), int(ayah))
        words = ayahs[key]["w"] if key in ayahs else []
        i = c["word"] - 1
        if 0 <= i < len(words) and words[i].count(c["old"]) == 1:
            words[i] = words[i].replace(c["old"], c["new"])
        else:
            bad.append(f"{c['ayah']} word {c['word']}: old text not there exactly once")
    return bad


@functools.cache
def clusters(word):
    out = []
    for ch in word:
        if ch in STOP:
            continue
        if unicodedata.category(ch) == "Mn" and out:
            out[-1][1].add(ch)
        else:
            out.append((ch, set()))
    return [canon(b, m) for b, m in out]


def canon(base, marks):
    """Fold the two encodings of one sign: hamza seat, small meem, final yeh, small noon."""
    base = "\u064a" if base == "\u0649" else base
    for theirs, ours in (("\u0655", "\u0654"), ("\u06ed", "\u06e2")):
        if theirs in marks:
            marks = marks - {theirs} | {ours}
    if base == "\u0627" and marks & {"\u06e8", "\u08d9"}:
        marks = marks - {"\u06e8", "\u08d9", "\u0650"} | {"small noon"}
    return base, tuple(sorted(marks))


@functools.cache
def letter_differences(ours, theirs):
    """[(our word, their word)] for every run of letters or vowels that differs."""
    wa = [w for w in ours.translate(DK_MAP).split(" ") if w]
    wb = [w for w in theirs.translate(KFC_MAP).split(" ") if w]
    a = [(c, i) for i, w in enumerate(wa) for c in clusters(w)]
    b = [(c, i) for i, w in enumerate(wb) for c in clusters(w)]
    ca, cb = [c for c, _ in a], [c for c, _ in b]
    if ca == cb:
        return []
    if not a or not b:
        return [(" ".join(wa), " ".join(wb))]
    ops = difflib.SequenceMatcher(None, ca, cb, autojunk=False).get_opcodes()
    return [
        (wa[a[min(i, len(a) - 1)][1]], wb[b[min(x, len(b) - 1)][1]])
        for op, i, _, x, _ in ops
        if op != "equal"
    ]


def check_letters(surahs, kfc, verdicts):
    """Returns (problems, identical units, differing places)."""

    def bare(word):
        return word.translate(NOT_STOP)

    # an empty King Fahd spelling records no difference: a place only read in the print
    want = Counter(
        (v["ayah"], bare(v["ours"]), bare(v["king_fahd"]))
        for v in verdicts
        if v["verdict"] == "keep ours" and v["king_fahd"]
    )
    fixed = {
        (v["ayah"], bare(v["ours"]), bare(v["king_fahd"]))
        for v in verdicts
        if v["verdict"] != "keep ours"
    }
    found, same = Counter(), 0
    for key, parts in units(surahs).items():
        ours = " ".join(w for _, a in parts for w in a["w"])
        if key == (1, 1):
            ours = f"{surahs[0]['bismillah']} {ours}"
        rows = letter_differences(ours, kfc_unit(kfc, key))
        same += not rows
        found.update((ref(key), bare(x), bare(y)) for x, y in rows)
    bad = [f"{k[0]} ours {k[1]} KFC {k[2]}: no verdict" for k in found - want]
    bad += [f"{k[0]} ours {k[1]} KFC {k[2]}: stale verdict" for k in want - found]
    bad += [f"{k[0]} {k[1]}: corrected word still differs" for k in fixed & set(found)]
    return bad, same, sum(found.values())


def sequence(text):
    """Base letters, and the stop signs standing after letter number i."""
    base, signs = [], defaultdict(list)
    for ch in text:
        if ch in STOP:
            signs[len(base)].append(ch)
        elif unicodedata.category(ch) == "Lo":
            base.append("\u064a" if ch == "\u0649" else ch)
    return base, signs


@functools.cache
def stop_differences(ours, theirs):
    """[(letter position, our signs, their signs)], each tied to the letter it follows."""
    (a, sa), (b, sb) = sequence(ours), sequence(theirs)
    pos = {}  # letter boundary in theirs -> boundary in ours
    for op, i, j, x, y in difflib.SequenceMatcher(
        None, a, b, autojunk=False
    ).get_opcodes():
        for n in range(y - x + 1):
            pos[x + n] = i + n if op == "equal" else min(i + n, j)
    tb = defaultdict(list)
    for p, v in sb.items():
        tb[pos[p]] += v
    return [
        (p, sorted(sa.get(p, [])), sorted(tb.get(p, [])))
        for p in sorted({*sa, *tb})
        if sorted(sa.get(p, [])) != sorted(tb.get(p, []))
    ]


def unit_tokens(key, parts, bismillah):
    """[[ayah key, word index or "s", text]] in reading order."""
    tokens = []
    if key == (1, 1):
        tokens = [[(1, 0), i, w] for i, w in enumerate(bismillah.split(" "))]
    for k, ayah in parts:
        tokens += [[k, i, w] for i, w in enumerate(ayah["w"])] + [[k, "s", ayah["s"]]]
    return tokens


def set_signs(tokens, p, ours, final):
    """Turn the signs after letter p from `ours` into `final`; untouched signs stay put."""
    signs, letters, n = (
        [],
        [],
        0,
    )  # (token, index) of the signs at p, and of each letter
    for t, (_, _, text) in enumerate(tokens):
        for c, ch in enumerate(text):
            if ch in STOP:
                if n == p:
                    signs.append((t, c))
            elif unicodedata.category(ch) == "Lo":
                n += 1
                letters.append((t, c))
    remove = Counter(ours) - Counter(final)
    add = "".join((Counter(final) - Counter(ours)).elements())
    # signs are written from the bottom up: a new one stands where the one it replaces stood
    replaced = [(t, c) for t, c in signs if tokens[t][2][c] in remove]
    at = replaced[0] if add and replaced else None
    if add and not at:
        t, c = letters[max(p - 1, 0)]
        ends_ayah = p > 0 and (
            p == len(letters) or tokens[letters[p][0]][0] != tokens[t][0]
        )
        if ends_ayah:
            s = next(i for i in range(t, len(tokens)) if tokens[i][1] == "s")
            at = (s, len(tokens[s][2]))
        elif signs:
            at = (signs[-1][0], signs[-1][1] + 1)
        else:
            text = tokens[t][2]
            c = c + 1 if p else c
            while p and c < len(text) and unicodedata.category(text[c]) != "Lo":
                c += 1
            at = (t, c)
    if at:
        tokens[at[0]][2] = tokens[at[0]][2][: at[1]] + add + tokens[at[0]][2][at[1] :]
    for t, c in reversed(signs):
        ch_at = c + (len(add) if at and at[0] == t and at[1] <= c else 0)
        ch = tokens[t][2][ch_at]
        if remove[ch]:
            remove[ch] -= 1
            tokens[t][2] = tokens[t][2][:ch_at] + tokens[t][2][ch_at + 1 :]


def word_of(tokens, p):
    """(ayah key, 1-based word) holding letter number p."""
    n = 0
    for key, i, text in tokens:
        if i != "s":
            n += len(sequence(text)[0])
            if n >= p:
                return key, i + 1


def check_stops(surahs, kfc, verdicts):
    """Apply the verdicts to the text. Returns (problems, open differences, all differences)."""
    want = defaultdict(list)
    for v in verdicts:
        want[
            v["ayah"], v["word"], *map(tuple, map(sorted, (v["ours"], v["kfc"])))
        ].append(v["final"])
    bad, opened, total = [], [], 0
    ayahs = ayahs_of(surahs)
    for key, parts in units(surahs).items():
        tokens = unit_tokens(key, parts, surahs[0]["bismillah"])
        ours = " ".join(t[2] for t in tokens if t[1] != "s" or t[2])
        # signs after the ayah number stand on the last letter, not on a word of their own
        diffs = stop_differences(ours, kfc_unit(kfc, key).translate(KFC_MAP))
        total += len(diffs)
        todo = []
        for p, a, b in diffs:
            akey, word = word_of(tokens, p) or (key, 0)
            row = (ref(akey), word, tuple(a), tuple(b))
            if not want.get(row):
                opened.append({"ayah": row[0], "word": word, "ours": a, "kfc": b})
                continue
            final = want[row].pop()
            if akey[1] == 0 or not set(final) <= STOP:
                bad.append(f"{row[0]} word {word}: this verdict cannot be applied")
            else:
                todo.append((p, a, final))
        if not todo:
            continue
        expected = sequence(ours)
        for p, a, final in todo:
            expected[1][p] = sorted(final)
            set_signs(tokens, p, a, final)
        after = sequence(" ".join(t[2] for t in tokens))
        clean = [
            {p: sorted(v) for p, v in s.items() if v} for s in (expected[1], after[1])
        ]
        if expected[0] != after[0] or clean[0] != clean[1]:
            bad.append(f"{ref(key)}: applying the verdicts gave other signs than asked")
        for akey, i, text in tokens:
            if akey in ayahs:
                if i == "s":
                    ayahs[akey]["s"] = text
                else:
                    ayahs[akey]["w"][i] = text
    bad += [
        f"{k[0]} word {k[1]}: stale stop verdict" for k, v in want.items() for _ in v
    ]
    return bad, opened, total


@functools.cache
def consonants(text):
    return "".join(c for c in text if unicodedata.category(c) == "Lo" and c not in WEAK)


def check_consonants(surahs, tanzil):
    bad = []
    bism = consonants(tanzil.get((1, 1), ""))
    for key, parts in units(surahs).items():
        ours = " ".join(w for _, a in parts for w in a["w"])
        if key == (1, 1):
            ours = f"{surahs[0]['bismillah']} {ours}"
            theirs = " ".join(tanzil[1, i] for i in range(1, 8))
        else:
            theirs = tanzil.get(key, "")
            # Tanzil writes the Bismillah in front of ayah 1
            if key[1] == 1 and key[0] != 9:
                words = theirs.split(" ")
                if consonants("".join(words[:4])) == bism:
                    theirs = " ".join(words[4:])
        differs = consonants(ours) != consonants(theirs)
        if differs != (ref(key) in CONSONANT_EXCEPTIONS):
            what = (
                "differs" if differs else "is a named exception but no longer differs"
            )
            bad.append(
                f"{ref(key)} {what}: ours {codes(ours)} | Tanzil {codes(theirs)}"
            )
    return bad


def codes(text):
    return f"{text} [{' '.join(f'{ord(c):04X}' for c in text)}]"


def check_signs(surahs, sajdas, rukus):
    found, ruku = Counter(), Counter()
    for key, a in ayahs_of(surahs).items():
        text = " ".join(a["w"]) + a["s"]
        found[key] += text.count(SAJDAH)
        ruku[key[0]] += text.count(RUKU)
    found = +found
    bad = [f"{ref(k)}: {found[k]} sajdah signs" for k in found if found[k] != 1]
    bad += [f"{ref(k)}: sajdah sign not in Tanzil's list" for k in set(found) - sajdas]
    bad += [f"{ref(k)}: no sajdah sign" for k in sajdas - set(found)]
    for n in range(1, 115):
        want = rukus[n] + RUKU_EXTRA.get(n, 0)
        if ruku[n] != want:
            bad.append(f"surah {n}: {ruku[n]} ruku signs, expected {want}")
    return bad


def check_paras(starts):
    """Returns (problems, the 30 (surah, ayah) where paras open)."""
    bad, found = [], []
    for para in range(1, 31):
        page = {1: 1, 30: 586}.get(para, 2 + 20 * (para - 1))
        if page > len(starts):
            bad.append(f"para {para}: no page {page}")
            continue
        s, a, clean = starts[page - 1]
        found.append((s, a))
        if not clean or ref((s, a)) != PARA_STARTS[para - 1]:
            where = "at" if clean else "inside"
            bad.append(f"para {para}: page {page} opens {where} {s}:{a}")
    return bad, found


def is_invisible(ch):
    if ch in DRAWN_FORMAT:
        return False
    return (
        unicodedata.category(ch) in {"Cc", "Cf", "Cn", "Co", "Zs", "Zl", "Zp"}
        or ch == "\u034f"
        or "\ufe00" <= ch <= "\ufe0f"
    )


def check_chars(pages, extra, cmap):
    """Every character of the source and of what the corrections and verdicts put in."""
    seen = Counter("".join(line for page in pages for line in page) + extra)
    bad = []
    for ch, n in sorted(seen.items()):
        if ch != SPECIAL_END and ord(ch) not in cmap:
            bad.append(f"U+{ord(ch):04X} ({n}x) is not in the font")
        if is_invisible(ch) and ch not in ALLOWED_INVISIBLE:
            bad.append(f"U+{ord(ch):04X} ({n}x) is an invisible character")
    if seen[SPECIAL_END] != 1:
        bad.append(f"U+202E stands {seen[SPECIAL_END]} times")
    return bad


def rebuild(book):
    """The JSON as source words, each tagged (ayah, word number or "s"), None outside ayahs."""
    built, where = [], []
    for s in book["surahs"]:
        lines = f"{SURAH_WORD} {s['ar']}"
        if s["bismillah"]:
            lines += f" {book['bismillah']} {AYAH_END}"
        for token in lines.split(" "):
            built.append(token)
            where.append(None)
        for n, a in enumerate(s["ayahs"], 1):
            mark = AYAH_END + str(n).translate(TO_ARABIC) + a["s"]
            for i, token in enumerate([*a["w"], mark], 1):
                built.append(token)
                where.append((f"{s['n']}:{n}", i if i <= len(a["w"]) else "s"))
    return built, where


def check_roundtrip(pages, book, corrections, stop_verdicts):
    """The JSON, written out again, must be the source; only corrections and stop verdicts differ."""
    source = " ".join(line for page in pages for line in page)
    source = source.replace(SPECIAL_END, " " + AYAH_END).split(" ")
    built, where = rebuild(book)
    if len(source) != len(built):
        return [f"{len(built)} words and marks rebuilt, source has {len(source)}"]
    allowed = defaultdict(Counter)  # ayah -> signs the stop verdicts add and remove
    for v in stop_verdicts:
        allowed[v["ayah"]].update(v["final"])
        allowed[v["ayah"]].subtract(v["ours"])
    bad, moved = [], defaultdict(Counter)
    for src, got, at in zip(source, built, where, strict=True):
        if at:
            for c in corrections:
                if (c["ayah"], c["word"]) == at:
                    src = src.replace(c["old"], c["new"])
        if src == got:
            continue
        if (
            at
            and at[0] in allowed
            and src.translate(NOT_STOP) == got.translate(NOT_STOP)
        ):
            moved[at[0]].update(c for c in got if c in STOP)
            moved[at[0]].subtract(c for c in src if c in STOP)
        else:
            bad.append(f"{at}: source {codes(src)} | JSON {codes(got)}")
    for ayah, delta in allowed.items():
        if any(moved[ayah][c] != delta[c] for c in STOP):
            bad.append(f"{ayah}: signs changed differently from the stop verdicts")
    return bad


# ---------- build ----------


def build(src):
    surahs, page_starts = parse(src.pages)
    problems = {"structure": check_structure(surahs, src.counts)}
    problems["corrections"] = apply_corrections(surahs, src.corrections)
    problems["letters"], same, places = check_letters(surahs, src.kfc, src.verdicts)
    problems["stops"], opened, differences = check_stops(
        surahs, src.kfc, src.stop_verdicts
    )
    problems["consonants"] = check_consonants(surahs, src.tanzil)
    problems["signs"] = check_signs(surahs, src.sajdas, src.rukus)
    problems["paras"], paras = check_paras(page_starts)
    extra = "".join(c["new"] for c in src.corrections)
    extra += "".join("".join(v["final"]) for v in src.stop_verdicts)
    problems["chars"] = check_chars(src.pages, extra, src.cmap)
    book = make_book(surahs, paras)
    problems["roundtrip"] = check_roundtrip(
        src.pages, book, src.corrections, src.stop_verdicts
    )
    counts = {
        "structure": f"{len(surahs)} surahs, {sum(len(s['ayahs']) for s in surahs)} ayahs",
        "corrections": f"{len(src.corrections) - len(problems['corrections'])} of {len(src.corrections)} applied",
        "letters": f"{same} of {len(units(surahs))} units identical to King Fahd, {places} places differ",
        "stops": f"{differences} places differ from King Fahd, {differences - len(opened)} with a verdict, {len(opened)} open",
        "consonants": f"{len(units(surahs))} units against Tanzil, exceptions {sorted(CONSONANT_EXCEPTIONS)}",
        "signs": f"{len(book['sajdahs'])} sajdah, {count_signs(book, RUKU)} ruku",
        "paras": f"{len(paras)} para starts",
        "chars": f"{len(set(''.join(line for p in src.pages for line in p)))} distinct characters",
        "roundtrip": f"{sum(len(a['w']) for s in book['surahs'] for a in s['ayahs'])} ayah words compared",
    }
    return SimpleNamespace(
        book=book, problems=problems, open_stops=opened, counts=counts
    )


def count_signs(book, sign):
    return sum(
        (" ".join(a["w"]) + a["s"]).count(sign)
        for s in book["surahs"]
        for a in s["ayahs"]
    )


def para_name(ayahs, number, key):
    words = ayahs.get((2, 1) if number == 1 else key, {"w": []})["w"]
    name = " ".join(words[: PARA_NAME_WORDS[number - 1]]).translate(NOT_STOP)
    # a doubled first letter only joins it to the ayah before; a name stands alone
    return name[:1] + name[1:].removeprefix("\u0651")


def make_book(surahs, paras):
    ayahs = ayahs_of(surahs)
    return {
        "release": True,
        "source": {
            "digitalkhatt_commit": DK_COMMIT,
            "king_fahd_commit": KFC_COMMIT,
            "sha256": {name: digest for name, (digest, _) in SOURCES.items()},
        },
        "surahs": [
            {
                "n": s["n"],
                "ar": s["ar"],
                "en": SURAH_EN[s["n"] - 1] if s["n"] <= len(SURAH_EN) else "",
                "bismillah": s["bismillah"] is not None,
                "ayahs": [{"w": a["w"], "s": a["s"]} for a in s["ayahs"]],
            }
            for s in surahs
        ],
        "bismillah": surahs[0]["bismillah"],
        "paras": [
            {
                "n": n,
                "s": key[0],
                "a": key[1],
                "ar": para_name(ayahs, n, key),
                "en": PARA_EN[n - 1],
            }
            for n, key in enumerate(paras, 1)
        ],
        "sajdahs": [
            list(k) for k, a in ayahs.items() if SAJDAH in " ".join(a["w"]) + a["s"]
        ],
    }


# ---------- self-test: each fault planted in the real text must be caught ----------


def edit(src, old, change, page=1):
    """A copy of src with `change` applied to the first line from `page` on that holds `old`."""
    out = copy.copy(src)
    out.pages = [list(p) for p in src.pages]
    for lines in out.pages[page:]:
        for i, line in enumerate(lines):
            if old in line and not line.startswith(SURAH_WORD):
                lines[i] = change(line)
                assert lines[i] != line, "the fault changed nothing"
                return out
    raise AssertionError(f"no line holds {old!r}")


def sub(old, new, page=1):
    return lambda src: edit(src, old, lambda line: line.replace(old, new, 1), page)


def move_sign(src):
    def change(line):
        i = line.index("\u06d6 ")
        rest = line[i + 2 :]
        end = rest.index(" ")
        return line[:i] + " " + rest[:end] + "\u06d6" + rest[end:]

    return edit(src, "\u06d6 ", change, page=2)


def wrong_correction(src):
    out = copy.copy(src)
    out.corrections = copy.deepcopy(src.corrections)
    out.corrections[0]["old"] += "x"
    return out


def move_line(src):
    out = copy.copy(src)
    out.pages = [list(p) for p in src.pages]
    out.pages[20].append(out.pages[21].pop(0))
    return out


def drop_built_word(src):
    """Not a source fault: the parsed result loses a word on its way to the JSON."""
    out = copy.copy(src)
    out.tamper = lambda book: book["surahs"][1]["ayahs"][1]["w"].pop()
    return out


# (name, the check that must catch it, plant)
FAULTS = [
    ("ayah mark removed", "structure", sub("۝١ۚ", "")),
    ("bismillah changed", "structure", sub("بِسْمِ", "بسْمِ")),
    ("correction old does not match", "corrections", wrong_correction),
    ("kasra removed", "letters", sub("فِيْهِ", "فيْهِ")),
    ("words swapped", "letters", sub("ذٰلِكَ الْكِتٰبُ", "الْكِتٰبُ ذٰلِكَ")),
    ("word dropped", "letters", sub(" الْكِتٰبُ", "")),
    ("alef added", "letters", sub("الْكِتٰبُ", "الْكِتَاٰبُ")),
    ("stop sign removed", "open_stops", sub("\u06d6", "", page=2)),
    ("stop sign moved", "open_stops", move_sign),
    ("stop sign swapped", "open_stops", sub("\u06d6", "\u06da", page=2)),
    ("consonant changed", "consonants", sub("الْكِتٰبُ", "الْكِتٰتُ")),
    ("sajdah removed", "signs", sub(SAJDAH, "")),
    ("ruku removed", "signs", sub(RUKU, "")),
    ("page first line moved", "paras", move_line),
    ("unknown character", "chars", sub(" ", " \u0e01", page=2)),
    ("zero width space", "chars", sub(" ", " \u200b", page=2)),
    ("word dropped after parsing", "roundtrip", drop_built_word),
]


def found_by(result, check):
    if check == "open_stops":
        return {json.dumps(d, ensure_ascii=False) for d in result.open_stops}
    return set(result.problems[check])


def new_problems(src, check, plant, clean=None):
    """What the named check reports about the planted text and not about the real one."""
    faulted = plant(src)
    result = build(faulted)
    if hasattr(faulted, "tamper"):
        faulted.tamper(result.book)
        result.problems[check] = check_roundtrip(
            faulted.pages, result.book, faulted.corrections, faulted.stop_verdicts
        )
    return found_by(result, check) - found_by(clean or build(src), check)


def self_test(src):
    clean = build(src)
    failed = [
        f"the real text fails {name}: {p[0]}" for name, p in clean.problems.items() if p
    ]
    for name, check, plant in FAULTS:
        try:
            caught = new_problems(src, check, plant, clean)
        except Exception as e:  # a checker that crashes has not caught anything
            caught = None
            failed.append(f"{name}: {type(e).__name__} {e}")
        if caught is not None and not caught:
            failed.append(f"{name}: not caught by {check}")
    return failed


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build quran.json or refuse.")
    parser.add_argument(
        "--allow-open-stops",
        action="store_true",
        help="write, marked as not for release, while stop signs lack a verdict",
    )
    parser.add_argument("--self-test", action="store_true", help="only the self-test")
    args = parser.parse_args(argv)
    src = load()
    result = build(src)
    for name, count in result.counts.items():
        print(f"{name}: {count}; {len(result.problems[name])} problems")
    for name, found in result.problems.items():
        for p in found:
            print(f"FAIL {name}: {p}")
    failed = self_test(src)
    for f in failed:
        print(f"SELF-TEST {f}")
    print(f"self-test: {len(FAULTS)} faults planted, {len(failed)} failures")
    if args.self_test:
        return 2 if failed else 0
    if any(result.problems.values()):
        return 1
    if failed:
        return 2
    if result.open_stops:
        for d in result.open_stops:
            ours, kfc = (
                "+".join(f"{ord(c):04X}" for c in d[k]) or "-" for k in ("ours", "kfc")
            )
            print(f"OPEN {d['ayah']} word {d['word']}: ours {ours} King Fahd {kfc}")
        if not args.allow_open_stops:
            print(f"{len(result.open_stops)} stop differences have no verdict")
            return 1
        result.book["release"] = False
        print("NOT FOR RELEASE: stop signs without a verdict")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(result.book, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    tmp.replace(OUT)
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
