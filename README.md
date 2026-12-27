# Quran

The whole Quran in the IndoPak script, offline, for Android. No ads, no permissions, nothing collected.

| Home | Reading | Calendar |
|---|---|---|
| ![Home](docs/home.png) | ![A page](docs/page.png) | ![The reading calendar](docs/calendar.png) |

## What it does

- 9, 11 or 13 ruled lines a page.
- Four ways of turning: slide sideways, turn like a book, no animation, scroll down.
- Keeps your place, and bookmarks.
- A plan to finish by a date, and a calendar of the days read.
- A home screen widget to continue reading.
- White or cream paper.

It needs Android 13 or newer.

## Install

Download `quran-1.0.apk` from the Releases page, open it on the phone and allow the install.

To check that the file is the one released here, run `apksigner verify --print-certs quran-1.0.apk`. The
certificate's SHA-256 is

```
d7518e5b2f2604454f4e8f4dd6d2c5b0ae4ff1888e17723b054532124c3fee2c
```

## Build

With JDK 21 and Android SDK 36 (`ANDROID_HOME` set):

```bash
./gradlew assembleRelease
```

This gives `app/build/outputs/apk/release/app-release-unsigned.apk`. To sign with your own key, write a file with the
lines `storeFile=`, `storePassword=`, `keyAlias=` and `keyPassword=`, keep it outside the repository, and run

```bash
./gradlew assembleRelease -PkeystoreProperties=/path/to/keystore.properties
```

An update needs a higher version code (`-PquranVersionCode=2`) and the same key.

## Text, font and layout

The app is one Kotlin activity with a WebView that shows `app/src/main/assets`; the look is in `DESIGN.md`.
Three of those files are made by scripts, which write nothing when one of their checks fails. In this order:

| File | Command |
|---|---|
| `quran.json`, the text | `.venv/bin/python tools/build_text.py` |
| `indopak.otf`, the font | `.venv/bin/python tools/font.py` |
| `layout.json`, where lines and pages break | `python3 tools/layout.py` |

`.venv` holds `requirements.txt`. `layout.py` and the browser tests need pytest, Pillow and Playwright with Chromium.

`build_text.py` downloads its sources to `research/src/` and checks their SHA-256, except two files from
<https://tanzil.net>, which you download by hand: the Uthmani text with ayah numbers, as
`research/src/tanzil/uthmani.txt`, and the metadata file, as `research/src/tanzil/quran-data.xml`. The SHA-256 each
must have is in `tools/build_text.py`.

`tools/check_sounds.py` compares the vowels by sound. It also reads `research/src/dk.json` (the source text as
`{"surah:ayah": [words, signs at the end]}`), which no script here writes yet.

## Tests

```bash
.venv/bin/python -m pytest -q tools/test_build_text.py tools/test_font.py     # need research/src
python3 -m pytest -q tools/test_layout.py tools/test_page_art.py tools/test_home.py tools/test_plan.py tools/test_reader.py tools/test_pageside.py
```

## How the text was checked

The letters and vowel marks were compared with two other editions: the King Fahd Complex IndoPak text and Tanzil's
Uthmani text. Places where they differed, and stop signs that differed, were read in a 15-line Pakistani print, and the
text was corrected in a few places after it. The decisions are in `research/`.

If you find a mistake, please report it as an issue, with the surah, the ayah and the word.

## Credits and licences

- Text and Arabic font: [DigitalKhatt](https://github.com/DigitalKhatt/digitalkhatt-js) (text CC BY 4.0, font OFL 1.1).
- English font: [Atkinson Hyperlegible Next](https://github.com/googlefonts/atkinson-hyperlegible-next) (OFL 1.1).
- Checking: [quran-api](https://github.com/fawazahmed0/quran-api) and [Tanzil](https://tanzil.net).

The code is under the MIT licence (`LICENSE`). What is not is listed in `NOTICE.md`.
