# Files that are not under the MIT licence of `LICENSE`

## Quran text

`app/src/main/assets/quran.json`, and `app/src/main/assets/layout.json`, which holds the line breaks of that text.

DigitalKhatt IndoPak, from <https://github.com/DigitalKhatt/digitalkhatt-js> and
<https://qul.tarteel.ai/resources/quran-script/digital-khatt-indopak-script-word-by-word>.
Licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changed here: the text was corrected in a few
places after a printed Pakistani copy (`research/`), and put into another file format.

The source repository carries this notice:

```
MIT License

Copyright (c) 2020–present DigitalKhatt contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Fonts

Both under the SIL Open Font License 1.1 (<https://openfontlicense.org>); the full text is in
`app/src/main/assets/licences.txt`.

- `app/src/main/assets/indopak.otf`: Copyright (c) 2024-present DigitalKhatt contributors,
  <https://github.com/DigitalKhatt/digitalkhatt-js>. Changed here: where it places some of its signs (`tools/font.py`).
- `app/src/main/assets/atkinson.ttf`: Atkinson Hyperlegible Next, Copyright 2020-2024 The Atkinson Hyperlegible Next
  Project Authors, <https://github.com/googlefonts/atkinson-hyperlegible-next>.

## Gradle wrapper

`gradlew` and `gradle/wrapper/gradle-wrapper.jar`: Apache License 2.0, <https://github.com/gradle/gradle>.
