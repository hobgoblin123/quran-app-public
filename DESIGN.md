# Quran app design

An offline Quran in the old South Asian (IndoPak) script. It should feel like a printed copy: the page is the design,
everything around it stays quiet. English text is at least 20 px and touch targets at least 56 px. Light only; the warm
page is a second light paper, not a dark mode.

The one bold thing is the page frame: a band of tan and brown interlace with small maroon stars, drawn as vector art. It
appears on the reading page and on the Continue panel of Home, nowhere else.

## Stylesheets
- `app/src/main/assets/page.css`
- `app/src/main/assets/app.css`

## Colours
| Value | Name | Used for |
|---|---|---|
| `#000000` | `--ink` | Arabic text, English body text |
| `#FFFFFF` | `--paper` | the page and every screen |
| `#FBF3E4` | `--paper-warm` | the page and every screen when Page colour is Cream |
| `#7A1F1F` | `--maroon` | stars in the frame, main buttons, the "I stopped here" ribbon |
| `#4A2C17` | `--brown` | secondary text, interlace lines in the frame |
| `#E3C49A` | `--tan` | frame ground, thin borders |
| `#DCE86A` | `--ayah` | fill behind the ayah number |
| `#8C7B6B` | `--rule` | thin rule between two lines of the page |

Cream is switched in one place: `data-paper="cream"` on the root makes `--paper` take `--paper-warm`. Everything that is paper
reads `--paper`; the white panel of the surah heading (`head.svg`) has `--paper` multiplied over it on cream; on white that box is not made.

The shades of the fold, `--brown` thinned out: `rgb(74 44 23 / 45%)`, `rgb(74 44 23 / 38%)`, `rgb(74 44 23 / 34%)`,
`rgb(74 44 23 / 12%)`, `rgb(74 44 23 / 10%)`, `rgb(74 44 23 / 7%)`, `rgb(74 44 23 / 4%)`; and the light on the rolled paper,
`rgb(255 255 255 / 75%)`.

Days in the reading calendar:

| Day | Look |
|---|---|
| read | `--tan` ground, bold number |
| the Quran was finished | `--maroon` ground, `--paper` bold number |
| today | `--brown` outline round the cell, on top of either |
| any other | plain |

Contrast on white: ink 21, maroon 10.3, brown 12.6. Brown on tan 7.6. Ink on the ayah yellow 15.8. The rule and the tan are never text.

## Fonts
| Font | Used for |
|---|---|
| `Quran` | all Arabic: DigitalKhatt IndoPak (`indopak.otf`), no fallback font behind it |
| `Atkinson Hyperlegible Next` | all English text and Western numbers |

## Sizes, corners and parts
- The page is laid out at build time in rows; sizes are 13, 11 (default) and 9 rows. All lengths on the page derive from its text width.
- At 411 px screen width: text width 341, row height 64, Arabic 34 px at 11 rows.
- Arabic is right-aligned, English left-aligned, both flush with the same page edge.
- Square corners on the page; buttons have a 6 px corner. No shadows, except the shading of the fold in `--brown` in "Turn like a book", only while a page turns; the back of the turning page shows the frame faintly and never mirrored words.
- No motion except the page turn (none with "No animation"); with reduced motion the page changes at once when let go.

## Icon and widget
Icon: the star of `star.svg` on white (`res/drawable/ic_star.xml`; one colour for themed icons), and the same on the starting screen, on warm paper when Page colour is Cream.
Widget "Continue reading": white, thin tan border, the system's corners, the reader's place in ink (16 px or more) over a maroon bar with white words.

## Existing strays

None: every colour and font in the stylesheets is named above.
