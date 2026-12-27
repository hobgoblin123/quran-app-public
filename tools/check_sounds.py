"""Check the vowels of our Quran text against Tanzil's, by sound.

The two editions spell the same recitation differently, so each word of both is spelled out as sounds
(letter, doubled, vowel). Tanzil's side is then rewritten by named rules into what our edition's spelling
must give at that place, and the two must be equal. No rule accepts "either way": where a rule applies,
our text without it is reported too.

Exit 0 only if the self-test caught the planted faults and every remaining difference stands in OPEN.
"""

import json
import random
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path

RESEARCH = Path(__file__).resolve().parent.parent / "research"

SHADDA, SUKUN, LONG_A = "\u0651", "\u0652", "\u0670"
SHORT = {"\u064e": "a", "\u0650": "i", "\u064f": "u"}
TANWIN = {"\u064b": "an", "\u064d": "in", "\u064c": "un"}
VOWELS = SHORT | TANWIN
OUR_VOWELS = VOWELS | {LONG_A: "a:", "\u0656": "i:", "\u0657": "u:"}
HAMZA_MARKS = {"\u0654", "\u0655"}
MADDA = {"\u0653", "\u089c"}
SILENT, JOINING_NOON = "\u06df", "\u08d9"
SMALL_WAW, SMALL_YEH, SMALL_HIGH_YEH, SMALL_HIGH_NOON = (
    "\u06e5",
    "\u06e6",
    "\u06e7",
    "\u06e8",
)
SPELLING_MARKS = {
    *OUR_VOWELS,
    *HAMZA_MARKS,
    *MADDA,
    SHADDA,
    SUKUN,
    SILENT,
    JOINING_NOON,
    SMALL_HIGH_YEH,
    SMALL_HIGH_NOON,
}
# Our stop signs. After a STOP sign, or an ayah end without a sign, the next word is written as a fresh start;
# after a JOIN sign as joined. The last sign decides, except that "la" always joins.
STOP_SIGNS = "\u0615\u06d8\u06da\u08d7\u08dd\u08de\u08df"
LA = "\u06d9"
JOIN_SIGNS = LA + "\u0617\u06d6\u08d5"
# Not compared: joiner, small meem, small seen, footnote, three dots, ruku, sajdah, ayah end, recitation dots.
OTHER_MARKS = (
    "\u034f\u06e2\u06ed\u06dc\u06e3\u0614\u06db\u08d6\u08db\u08e2\u06ea\u06eb\u06ec"
)

Key = tuple[int, int]
Sound = tuple[str, bool, str]
Cluster = tuple[str, set[str]]
Text = dict[Key, list[str]]
Place = tuple[Key, int, str, str, str, str]

# (rule, pattern in Tanzil's word followed by a space and its next word, the spelling that sounds as ours writes it)
SPELLING_RULES = [
    (
        "name Allah: Tanzil leaves out the long a",
        r"(?<=ل)([\u0650\u0651]*ل[\u0651\u064e]{2})(?=ه[\u064e\u0650\u064f](م[\u0651\u064e]{2})? )",
        rf"\1{LONG_A}",
    ),
    (
        "alef read only when stopping (Tanzil's small bar): ours writes a plain alef",
        "ا\u06e0",
        "ا",
    ),
    (
        "silent letter beside a hamza with i: ours puts it before, Tanzil after",
        "إِي\u06df",
        "ا\u06dfئِ",
    ),
    (
        "question hamza before the article: ours keeps the linking alef",
        "ءَا\u0653ل",
        "ءَ\u0670ا\u06dfل",
    ),
    (
        "final -'a: before a linking alef: ours writes it short, as read",
        "ءَا(?= ٱ)",
        "ءَ",
    ),
    (
        "silent alef after -wa before a linking alef: ours leaves out the silent sign",
        "وَا\u06df(?= ٱ)",
        "وَا",
    ),
    (
        "t after a vowelless heavy t (\u0637): ours doubles it",
        r"طت([\u064e\u064f])",
        r"طتّ\1",
    ),
]
# The opening letters: ours writes the long a and the doubling heard in the letters' names.
OPENING = {
    "الٓمٓ": "المّ",
    "الٓمٓصٓ": "المّص",
    "الٓمٓر": "المّرَٰ",
    "الٓر": "الرَٰ",
    "كٓهيعٓصٓ": "كهَٰيَٰعص",
    "طه": "طَٰهَٰ",
    "طسٓمٓ": "طَٰسمّ",
    "طسٓ": "طَٰس",
    "يسٓ": "يَٰس",
    "حمٓ": "حَٰم",
    "نٓ": "ن",
}
# One spelling in one ayah: what it is -> {ayah: (Tanzil's, the one that sounds as ours writes it)}.
LISTED = {
    "opening letters with the vowel that joins them to 3:2": {(3, 1): ("الٓمٓ", "المَّ")},
    "silent alef that Tanzil does not have": {
        (3, 158): ("لَإِلَى", "لَإِالَى"),
        (9, 47): ("وَلَأَوْضَعُوا\u06df", "وَلَا\u06dfأَوْضَعُوا\u06df"),
        (20, 76): ("جَزَآءُ", "جَزَآءُا"),
        (37, 68): ("لَإِلَى", "لَا\u06dfإِلَى"),
        (39, 34): ("جَزَآءُ", "جَزَآءُا"),
    },
    "silent waw that Tanzil does not have": {
        (20, 71): ("وَلَأُصَلِّبَنَّكُمْ", "وَلَأُو\u06dfصَلِّبَنَّكُمْ"),
        (26, 49): ("وَلَأُصَلِّبَنَّكُمْ", "وَلَأُو\u06dfصَلِّبَنَّكُمْ"),
    },
    "alef read only when stopping: ours marks it silent": {
        (18, 38): ("لَّٰكِنَّا\u06e0", "لَّٰكِنَّا\u06df"),
        (76, 15): ("قَوَارِيرَا\u06e0", "قَوَارِيرَا\u06df"),
    },
    "tanwin on a hamza that ours seats on the last alef": {
        (9, 57): ("مَلْجَـًٔا", "مَلْجَأً"),
        (12, 31): ("مُتَّكَـًٔا", "مُتَّكَأً"),
        (17, 31): ("خِطْـًٔا", "خِطْأً"),
        (28, 34): ("رِدْءًا", "رِدْأً"),
        (73, 6): ("وَطْـًٔا", "وَطْأً"),
    },
    "question hamza that ours writes on the alef of the article": {
        (10, 51): ("ءَآلْـَٰٔنَ", "ءَٰلْـَٰٔنَ"),
        (10, 59): ("ءَآللَّهُ", "ءَٰللَّهُ"),
        (10, 91): ("ءَآلْـَٰٔنَ", "ءَٰلْـَٰٔنَ"),
    },
    "hamza without a seat": {(2, 72): ("فَٱدَّٰرَْٰٔتُمْ", "فَٱدَّٰرَءْتُمْ")},
    "e-sound of majreha, which ours writes as a long i": {
        (11, 41): ("مَجْر۪ىٰهَا", "مَجْرِۦى\u06dfهَا")
    },
    "pause without breath: ours keeps the tanwin": {(18, 1): ("عِوَجَا", "عِوَجًا")},
    "softened second hamza, which ours writes in full": {
        (41, 44): ("ءَا\u06ecعْجَمِىٌّ", "ءَأَعْجَمِىٌّ")
    },
    "fresh start on a hamza: ours writes the long i it turns into": {
        (46, 4): ("ٱئْتُونِى", "إِيتُونِى")
    },
    "long u before a linking alef: ours writes it short, as read": {
        (59, 9): ("تَبَوَّءُو", "تَبَوَّءُ")
    },
    "two teeth for one doubled y": {(68, 6): ("بِأَييِّكُمُ", "بِأَيِّى\u06dfكُمُ")},
    "words written apart or together": {
        (37, 130): ("إِلْ يَاسِينَ", "إِلْيَاسِينَ"),
        (72, 16): ("وَأَلَّوِ", "وَأَن لَّوِ"),
    },
}
# Handed back, not explained by a rule: (ayah, word) -> (our spelling, what is known). A changed spelling is open again.
NO_JOIN = "no joining doubling on the w although no stop sign asks for a stop; "
TWO_READINGS = "u where Tanzil has a: two known readings, marked in our text"
OPEN = {
    ((2, 41), 17): ("وَاِيَّايَ", NO_JOIN + "the print has it so (verdicts.json)"),
    ((2, 208), 8): ("وَلَا", NO_JOIN + "the print has it so (page 32, line 8)"),
    ((2, 231), 11): ("وَلَا", NO_JOIN + "the print has it so (page 37, line 6)"),
    ((2, 231), 26): ("وَاذْكُرُوْا", NO_JOIN + "the print has it so (verdicts.json)"),
    ((3, 24), 10): ("وَغَرَّهُمْ", NO_JOIN + "the print has it so (verdicts.json)"),
    ((3, 130), 9): ("وَاتَّقُوا", NO_JOIN + "the print has it so (page 66, line 14)"),
    ((30, 54), 5): ("ضُؔعْفٍ", TWO_READINGS),
    ((30, 54), 10): ("ضُؔعْفٍ", TWO_READINGS),
    ((30, 54), 17): ("ضُؔعْفًا", TWO_READINGS),
    ((82, 14), 1): ("وَاِنَّ", NO_JOIN + "the print has it so (verdicts.json)"),
}


def clusters(word: str) -> list[Cluster]:
    """Letters, each with the marks on it. A mark this file does not know, or one before any letter, stops the check."""
    out: list[Cluster] = []
    for ch in word:
        if unicodedata.category(ch) == "Lo" or ch in "ـ" + SMALL_WAW + SMALL_YEH:
            out.append((ch, set()))
        elif ch in SPELLING_MARKS or ch in STOP_SIGNS + JOIN_SIGNS + OTHER_MARKS:
            out[-1][1].add(ch)
        else:
            raise ValueError(f"unknown mark U+{ord(ch):04X} in {word}")
    return out


def sound(letter: str, marks: set[str], vowel: str) -> Sound:
    if letter in "ءأإؤئ" or marks & HAMZA_MARKS:
        letter = "ء"
    elif letter == "ـ":
        letter = "ن" if SMALL_HIGH_NOON in marks else "ي"
    letter = {"ى": "ي", SMALL_YEH: "ي", SMALL_WAW: "و"}.get(letter, letter)
    return letter, SHADDA in marks, vowel


def silent(letter: str) -> Sound:
    """A written letter that is not read; kept, so that a lost one shows."""
    return f"({letter.replace('ى', 'ي').replace('ٱ', 'ا')})", False, ""


def lengthen(out: list[Sound]) -> None:
    letter, doubled, vowel = out[-1]
    out[-1] = letter, doubled, vowel + ":"


def is_linking(letters: list[Cluster], i: int) -> bool:
    """Our edition has no sign for a linking alef inside a word: it is the alef before a letter that closes the syllable."""
    if i + 1 == len(letters) or letters[i][1] & MADDA:
        return False
    after = letters[i + 1][1]
    return SHADDA in after or not after & OUR_VOWELS.keys()


def restore_tanwin(letters: list[Cluster]) -> None:
    """A small noon under the next word's linking alef: the tanwin before it is written as one vowel."""
    _, marks = letters[-2 if letters[-1][0] == "ا" else -1]
    for vowel in marks & SHORT.keys():
        marks ^= {
            vowel,
            next(t for t, name in TANWIN.items() if name == SHORT[vowel] + "n"),
        }


def our_sounds(word: str, following: str) -> list[Sound]:
    letters, out = clusters(word), []
    before_linking = (
        following[:1] == "ا"
        and following[1:2] not in OUR_VOWELS
        and following[1:2] != SUKUN
    )
    if JOINING_NOON in following:
        restore_tanwin(letters)
    for i, (letter, marks) in enumerate(letters):
        # A letter with two vowels, or a vowel and a sukun, gets a name no rule expects.
        vowel = "+".join(
            OUR_VOWELS.get(m, "")
            for m in sorted(marks)
            if m == SUKUN or m in OUR_VOWELS
        )
        before = out[-1][2] if out else ""
        if letter == "ا" and (vowel or SUKUN in marks):
            out.append(sound("ء", marks, vowel))
        elif vowel or SHADDA in marks or marks & HAMZA_MARKS or letter not in "اويى":
            out.append(sound(letter, marks, vowel))
        elif SILENT in marks:
            out.append(silent(letter))
        elif letter == "ا":
            if before == "a" and not is_linking(letters, i):
                lengthen(out)
            else:
                out.append(silent(letter))
        elif SUKUN in marks:
            if before == ("u" if letter == "و" else "i"):
                lengthen(out)
            else:
                out.append(sound(letter, marks, ""))
        elif before == "a:":
            continue  # the seat of a standing alef
        elif before == "a" and letter != "و":
            lengthen(out)
        elif (
            before == ("u" if letter == "و" else "i")
            and before_linking
            and [c for c, _ in letters[i + 1 :]] in ([], ["ا"])
        ):
            lengthen(out)
        else:
            out.append(silent(letter))
    return out


def tanzil_sounds(word: str) -> list[Sound]:
    out: list[Sound] = []
    for letter, marks in clusters(word):
        vowel = "+".join(VOWELS[m] for m in sorted(marks) if m in VOWELS)
        before = out[-1][2] if out else ""
        lengthens = {
            "و": "u",
            SMALL_WAW: "u",
            "ي": "i",
            "ى": "i",
            SMALL_YEH: "i",
            "ا": "a",
        }.get(letter)
        if letter == "ـ" and SMALL_HIGH_YEH in marks:
            lengthens = "i"
        if letter == "ـ" and not marks & SPELLING_MARKS - MADDA:
            continue
        if letter == "ٱ" or SILENT in marks:
            out.append(silent(letter))
        elif vowel or SHADDA in marks or SUKUN in marks or marks & HAMZA_MARKS:
            out.append(
                sound(
                    letter, marks, "a:" if vowel == "a" and LONG_A in marks else vowel
                )
            )
        elif before == "a" and (LONG_A in marks or letter in "اى"):
            lengthen(out)
        elif lengthens and before == lengthens:
            lengthen(out)
        elif letter == "ا" or (letter == "ى" and before == "an"):
            out.append(silent(letter))
        else:
            out.append(sound(letter, marks, "a:" if LONG_A in marks else ""))
    return out


def stops_after(word: str, ends_ayah: bool) -> bool:
    signs = [ch for ch in word if ch in STOP_SIGNS + JOIN_SIGNS]
    if LA in signs:
        return False
    return signs[-1] in STOP_SIGNS if signs else ends_ayah


def respell_listed(key: Key, words: list[str], used: Counter[str]) -> list[str]:
    text = f" {' '.join(words)} "
    for name, spellings in LISTED.items():
        if key in spellings:
            old, new = spellings[key]
            if text.count(f" {old} ") != 1:
                raise ValueError(
                    f"listed spelling not found once in Tanzil's {key}: {old}"
                )
            used["listed: " + name] += 1
            text = text.replace(f" {old} ", f" {new} ")
    return text.split()


def respell(word: str, following: str, used: Counter[str]) -> str:
    """The rules that depend on Tanzil's spelling alone."""
    if word in OPENING:
        used["opening letters: ours writes the long a and doubling of their names"] += 1
        return OPENING[word]
    for name, pattern, new in SPELLING_RULES:
        respelled, n = re.subn(pattern, new, f"{word} {following}"[: len(word) + 2])
        if n:
            used[name] += 1
            word = respelled.split(" ")[0]
    return word


def join(
    before: list[Sound],
    word: list[Sound],
    linking: bool,
    stop: bool,
    used: Counter[str],
) -> None:
    """The rules that depend on the word before and on whether our edition stops there. Changes both in place."""
    letter, doubled, vowel = word[0]
    if linking:
        if not stop:
            return
        used[
            "linking alef after a stop: ours writes the hamza and vowel it starts with"
        ] += 1
        # It starts with a in the article, else with u or i after the next vowel.
        article = word[1][0] == "ل" and (word[1][1] or not word[1][2])
        first = next(v for _, _, v in word[1:] if v)
        word[0] = "ء", False, "a" if article else "u" if first[0] == "u" else "i"
        if (
            before
            and before[-1][0] == "م"
            and before[-1][2] == "u"
            and before[-2][2] == "u"
        ):
            used["-hum, -kum before a stop: ours leaves out the helping u"] += 1
            before[-1] = "م", before[-1][1], ""
        elif (
            len(before) > 1 and before[-1] == ("ه", False, "i") and before[-2][2] == "i"
        ):
            used["-hi before a stop: ours writes the long i"] += 1
            lengthen(before)
        return
    last = next((s for s in reversed(before) if s[0][0] != "("), None)
    if last is None or (last[2] and last[2] not in TANWIN.values()):
        return
    if doubled and stop:
        used["first letter after a stop: ours leaves out the joining doubling"] += 1
        word[0] = letter, False, vowel
    elif letter in "يو" and (last[2] or last[0] == "ن") and not stop and not doubled:
        used[
            "y or w joined to a noon or tanwin of the word before: ours doubles it"
        ] += 1
        word[0] = letter, True, vowel


def compare(
    keys: list[Key], ours: Text, theirs: Text, used: Counter[str]
) -> list[Place]:
    """Places where consecutive ayahs of one surah differ in sound: ayah, word from 1, both spellings, both sounds."""
    places: list[Place] = []
    words: list[tuple[Key, int, str, str, bool]] = []
    for key in keys:
        respelled = respell_listed(key, theirs[key], used)
        if len(ours[key]) != len(respelled):
            places.append(
                (
                    key,
                    0,
                    " ".join(ours[key]),
                    " ".join(respelled),
                    "word count",
                    "word count",
                )
            )
            continue
        pairs = zip(ours[key], respelled, strict=True)
        words += [
            (key, n, our, their, n == len(ours[key]))
            for n, (our, their) in enumerate(pairs, 1)
        ]
    mine, expected, stop = [], [], True
    for n, (_, _, our, their, ends_ayah) in enumerate(words):
        our_next, their_next = words[n + 1][2:4] if n + 1 < len(words) else ("", "")
        mine.append(our_sounds(our, our_next))
        expected.append(tanzil_sounds(respell(their, their_next, used)))
        join(expected[n - 1] if n else [], expected[n], their[0] == "ٱ", stop, used)
        stop = (
            stops_after(our, ends_ayah) or their == "نٓ"
        )  # the noon of this letter's name is not joined
    for (key, n, our, their, _), a, b in zip(words, mine, expected, strict=True):
        if a != b:
            places.append((key, n, our, their, show(a), show(b)))
    return places


def show(sounds: list[Sound]) -> str:
    return " ".join(
        letter + (SHADDA if doubled else "") + vowel
        for letter, doubled, vowel in sounds
    )


def load() -> tuple[Text, Text]:
    """Both texts as words; our ayah-end signs on the last word; Al-Fatihah as one unit, as the editions number it differently."""
    raw = json.loads((RESEARCH / "src/dk.json").read_text(encoding="utf-8"))
    ours = {
        (int(s), int(a)): v[0].split(" ")
        for (s, a), v in ((k.split(":"), v) for k, v in raw.items())
    }
    for c in json.loads((RESEARCH / "corrections.json").read_text(encoding="utf-8")):
        s, a = map(int, c["ayah"].split(":"))
        word = ours[s, a][c["word"] - 1]
        if c["old"] not in word:
            raise ValueError(f"correction does not fit: {c['ayah']} word {c['word']}")
        ours[s, a][c["word"] - 1] = word.replace(c["old"], c["new"])
    for (s, a), words in ours.items():
        words[-1] += raw[f"{s}:{a}"][1]
    theirs: Text = {}
    for line in (
        (RESEARCH / "src/tanzil/uthmani.txt")
        .read_text(encoding="utf-8-sig")
        .splitlines()
    ):
        if line.count("|") == 2:
            s, a, text = line.split("|")
            theirs[int(s), int(a)] = text.split(" ")
    bismillah = [re.sub("[\u064e\u0651]", "", w) for w in theirs.pop((1, 1))]
    for (s, a), words in theirs.items():
        if a == 1 and s != 9:
            if [re.sub("[\u064e\u0651]", "", w) for w in words[:4]] != bismillah:
                raise ValueError(f"no Bismillah at {s}:1")
            del words[:4]
    for text, first in ((ours, 1), (theirs, 2)):
        text[1, 1] = [w for a in range(first, 8) for w in text.pop((1, a))]
    if ours.keys() != theirs.keys() or len(ours) != 6230:
        raise ValueError("the two texts do not have the same 6,230 units")
    return ours, theirs


def spots(word: str, chars: str) -> list[int]:
    return [i for i, ch in enumerate(word) if ch in chars]


def swap_char(old: str, new: str) -> Callable[[str, random.Random], str]:
    """A fault: one mark of a word replaced (or removed). A word without that mark comes back unchanged."""

    def plant(word: str, rng: random.Random) -> str:
        found = spots(word, old)
        if not found:
            return word
        i = rng.choice(found)
        return word[:i] + new + word[i + 1 :]

    return plant


def tanwin_to_single(word: str, rng: random.Random) -> str:
    found = spots(word, "".join(TANWIN))
    if not found:
        return word
    i = rng.choice(found)
    return (
        word[:i]
        + next(v for v, name in SHORT.items() if TANWIN[word[i]] == name + "n")
        + word[i + 1 :]
    )


def add_shadda(word: str, rng: random.Random) -> str:
    starts = [i for i, ch in enumerate(word) if unicodedata.category(ch) == "Lo"]
    ends = [*starts[1:], len(word)]
    found = [
        i for i, end in zip(starts, ends, strict=True) if SHADDA not in word[i:end]
    ]
    if not found:
        return word
    i = rng.choice(found) + 1
    return word[:i] + SHADDA + word[i:]


def drop_alef(word: str, rng: random.Random) -> str:
    """The letter goes with its own marks; stop signs stay."""
    found = spots(word, "ا")
    if not found:
        return word
    i = rng.choice(found)
    rest = word[i + 1 :]
    while rest and rest[0] in SPELLING_MARKS:
        rest = rest[1:]
    return word[:i] + rest


FAULTS = {
    "fatha to kasra": swap_char("\u064e", "\u0650"),
    "kasra to damma": swap_char("\u0650", "\u064f"),
    "vowel removed": swap_char("".join(VOWELS), ""),
    "sukun to fatha": swap_char(SUKUN, "\u064e"),
    "shadda removed": swap_char(SHADDA, ""),
    "shadda added": add_shadda,
    "long a removed": swap_char(LONG_A, ""),
    "tanwin to single vowel": tanwin_to_single,
    "alef dropped": drop_alef,
    "two neighbouring words swapped": None,
}
PLANTED, CAUGHT_AT_LEAST = 300, 0.99


def self_test(ours: Text, theirs: Text) -> bool:
    """Plant each fault in PLANTED random words of the whole text; print the share caught and every miss."""
    good = True
    every_word = [(key, i) for key, words in ours.items() for i in range(len(words))]
    for name, plant in FAULTS.items():
        rng = random.Random(name)
        rng.shuffle(every_word)
        planted, missed = 0, []
        for key, i in every_word:
            words = list(ours[key])
            if plant:
                words[i] = plant(words[i], rng)
            elif i + 1 < len(words):
                words[i], words[i + 1] = words[i + 1], words[i]
            if words == ours[key]:
                continue
            # Neighbouring ayahs too: a word's spelling depends on the one before and after it.
            around = [
                k for k in ((key[0], key[1] + d) for d in (-1, 0, 1)) if k in ours
            ]
            before = compare(around, ours, theirs, Counter())
            after = compare(around, ours | {key: words}, theirs, Counter())
            if not set(after) - set(before):
                missed.append(
                    f"{key[0]}:{key[1]} word {i + 1} {ours[key][i]} -> {words[i]}"
                )
            planted += 1
            if planted == PLANTED:
                break
        share = 1 - len(missed) / PLANTED
        good = good and planted == PLANTED and share >= CAUGHT_AT_LEAST
        print(
            f"self-test, {name}: {share:.1%} of {planted} caught",
            *missed,
            sep="\n    missed: ",
        )
    return good


def main() -> int:
    ours, theirs = load()
    good = self_test(ours, theirs)
    used: Counter[str] = Counter()
    places = []
    for surah in range(1, 115):
        places += compare(sorted(k for k in ours if k[0] == surah), ours, theirs, used)
    handed_back = [
        p
        for p in places
        if OPEN.get(p[:2], ("",))[0]
        == p[2].rstrip(STOP_SIGNS + JOIN_SIGNS + OTHER_MARKS)
    ]
    unexplained = [p for p in places if p not in handed_back]
    print(
        f"\nayahs with the same sounds: {len(ours) - len({p[0] for p in places})} of {len(ours)}"
    )
    for name, n in used.most_common():
        print(f"{n:6} {name}")
    print(f"\nhanded back: {len(handed_back)} of the {len(OPEN)} listed")
    for (s, a), n, our, their, *_ in handed_back:
        print(f"    {s}:{a} word {n}: ours {our}, Tanzil {their}: {OPEN[(s, a), n][1]}")
    print(f"unexplained: {len(unexplained)}")
    for (s, a), n, our, their, our_sound, their_sound in unexplained:
        print(
            f"    {s}:{a} word {n}: ours {our} [{our_sound}], Tanzil {their} [expected {their_sound}]"
        )
    if not good:
        print("SELF-TEST FAILED")
    return 0 if good and not unexplained and len(handed_back) == len(OPEN) else 1


if __name__ == "__main__":
    sys.exit(main())
