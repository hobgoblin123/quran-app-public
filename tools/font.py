"""Build app/src/main/assets/indopak.otf: the pinned font with every sign attached again after the thing under it moved.

The font attaches a sign and afterwards moves the ring, small alif, fatha or small hamza under it. HarfBuzz up to
14.2 lets the sign follow that move, later versions (newer browsers) do not. Attached again, both draw the same.
One change is to the look: stop signs stacked at a word's end are not pushed down, because a printed Quran and
printed copies set them as high as a single one.
The lookup numbers are those of the one font file pinned in build_text.py; the asserts stop on any other.

Run with the .venv python (fontTools).
"""

import copy
import io

import build_text
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables import otTables as ot

OUT = build_text.ROOT / "app/src/main/assets/indopak.otf"


def subtables(gpos, index):
    """The subtables of one lookup, out of their extension wrappers."""
    return [
        x.ExtSubTable if x.LookupType == 9 else x
        for x in gpos.LookupList.Lookup[index].SubTable
    ]


def records(rule):
    return [(r.SequenceIndex, r.LookupListIndex) for r in rule.PosLookupRecord]


def set_records(rule, pairs):
    rule.PosLookupRecord = []
    for sequence, lookup_index in pairs:
        record = ot.PosLookupRecord()  # pyright: ignore[reportAttributeAccessIssue]  # made at run time
        record.SequenceIndex, record.LookupListIndex = sequence, lookup_index
        rule.PosLookupRecord.append(record)
    rule.PosCount = len(pairs)


def repair_ring(gpos):
    """The ring (or its stand-in) moved: its first sign, or its three side by side, attached again."""
    changed = 0
    for rule in subtables(gpos, 63):
        new = []
        for sequence, index in records(rule):
            if sequence and index in (60, 61, 62):
                new.append((sequence, 44))
            new.append((sequence, index))
            if index in (55, 56, 57):
                changed += 1
                if (1, 60) not in records(rule):
                    new.append((1, 44))
        set_records(rule, new)
    assert changed == 6, changed


def raise_stacks(gpos):
    """The invisible base at a word's end stays up under two to four signs; its room sideways stays."""
    for index, down in ((55, -150), (56, -300), (57, -450)):
        (subtable,) = subtables(gpos, index)
        value = subtable.Value[subtable.Coverage.glyphs.index("glyph00099")]
        assert value.YPlacement == down, (index, value.YPlacement)
        value.YPlacement = 0


def repair_small_hamza(gpos):
    """The small hamza below moved: the vowel under it attached again."""
    changed = 0
    lookup = gpos.LookupList.Lookup[82]
    out = []
    for wrapper in lookup.SubTable:
        rule = wrapper.ExtSubTable if wrapper.LookupType == 9 else wrapper
        if records(rule) == [(0, 80)]:
            longer = copy.deepcopy(wrapper)
            both = longer.ExtSubTable if longer.LookupType == 9 else longer
            vowel = ot.Coverage()
            vowel.glyphs = ["uni0650"]
            both.InputCoverage.append(vowel)
            both.InputGlyphCount = 2
            set_records(both, [(0, 80), (1, 65)])
            out.append(longer)
            changed += 1
        out.append(wrapper)
    lookup.SubTable, lookup.SubTableCount = out, len(out)
    for rule in subtables(gpos, 88):
        if records(rule) == [(1, 102), (2, 91)]:
            set_records(rule, [(1, 102), (2, 65), (2, 91)])
            changed += 1
    assert changed == 3, changed


def only(subtable, children=None, parents=None):
    """A copy of a sign-on-sign rule for these glyphs alone."""
    x = copy.deepcopy(subtable)
    for coverage, array, name, wanted in (
        (x.Mark1Coverage, x.Mark1Array, "Mark", children),
        (x.Mark2Coverage, x.Mark2Array, "Mark2", parents),
    ):
        if wanted:
            keep = [i for i, g in enumerate(coverage.glyphs) if g in wanted]
            assert len(keep) == len(wanted), (wanted, coverage.glyphs)
            rows = getattr(array, f"{name}Record")
            coverage.glyphs = [coverage.glyphs[i] for i in keep]
            setattr(array, f"{name}Record", [rows[i] for i in keep])
            setattr(array, f"{name}Count", len(keep))
    return x


def sign_lookup(like, subs):
    lookup = ot.Lookup()  # pyright: ignore[reportAttributeAccessIssue]
    lookup.LookupType, lookup.LookupFlag = 6, like.LookupFlag
    lookup.SubTable, lookup.SubTableCount = subs, len(subs)
    if like.LookupFlag & 0x10:
        lookup.MarkFilteringSet = like.MarkFilteringSet
    return lookup


def repair_moved_signs(gpos):
    """Small alif, fatha or tanween moved: the sign on it attached again, last of all."""
    lookups = gpos.LookupList.Lookup
    on_54 = subtables(gpos, 54)
    late = [
        sign_lookup(
            lookups[54],
            [
                only(on_54[0], parents=["uni0670"]),
                only(on_54[2], parents=["uni064E"]),
                on_54[5],
            ],
        ),
        sign_lookup(lookups[53], [only(subtables(gpos, 53)[0], children=["uni0656"])]),
    ]
    first = len(lookups)
    lookups.extend(late)
    gpos.LookupList.LookupCount = len(lookups)
    for record in gpos.FeatureList.FeatureRecord:
        if record.FeatureTag == "mkmk":
            record.Feature.LookupListIndex += range(first, len(lookups))
            record.Feature.LookupCount = len(record.Feature.LookupListIndex)


def build():
    """The repaired font as bytes, the same at every run."""
    font = TTFont(
        build_text.source_file("dk/hb.otf"), lazy=False, recalcTimestamp=False
    )
    gpos = font["GPOS"].table
    repair_ring(gpos)
    raise_stacks(gpos)
    repair_small_hamza(gpos)
    repair_moved_signs(gpos)
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def main():
    data = build()
    tmp = OUT.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(OUT)
    print(f"wrote {OUT} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
