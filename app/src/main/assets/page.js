// Draws one page of the Quran from quran.json and layout.json. It decides nothing about breaks.
(() => {
  const AYAH_END = '\u06dd';
  const SURAH_WORD = 'سُورَةُ';
  const HEADING = 0;
  const BISMILLAH = -1;
  const BASELINE = 1.3; // em below the row's top; page.css gives the font the same ascent
  const GAP_CAP = 0.9; // em
  const HEAD_GAP = 0.3; // em; a name in the panel is one phrase, not a justified row
  const GAP_FLOOR = 0.16; // em; layout.py breaks lines on the same minimum
  const RING_DROP = 0.2; // em of ink below the baseline; more than this and the font has set the ring lower

  const arabic = (n) => String(n).replace(/\d/g, (d) => String.fromCharCode(0x660 + Number(d)));

  function index(quran, layout) {
    const units = []; // one per word; the ayah mark rides on the last word of its ayah
    const starts = []; // starts[surah - 1][ayah - 1]: number of the ayah's first word
    for (const surah of quran.surahs) {
      const own = [];
      starts.push(own);
      surah.ayahs.forEach((ayah, i) => {
        own.push(units.length);
        // Al-Fatihah 6 has no ring and no number in print
        const bare = surah.n === 1 && i === 5;
        ayah.w.forEach((word, w) => {
          const last = w === ayah.w.length - 1;
          units.push({ word, s: surah.n, a: i + 1, w, bare, mark: last ? (bare ? ayah.s : AYAH_END + arabic(i + 1) + ayah.s) : null });
        });
      });
    }
    const sizes = {};
    for (const [size, { pages }] of Object.entries(layout.sizes)) {
      let surah = 0;
      let at = 0;
      const firsts = [];
      const rows = pages.map((page) => {
        firsts.push(at);
        return page.map((n) => {
          if (n === HEADING) surah += 1;
          const row = { n, surah, from: at };
          if (n > 0) at += n;
          return row;
        });
      });
      sizes[size] = { rows, firsts };
    }
    return {
      quran,
      layout,
      units,
      sizes,
      pageCount: (size) => sizes[size].rows.length,
      wordOf: (s, a, w) => starts[s - 1][a - 1] + w,
      // pages count from 1, surahs and ayahs from 1, words from 0
      pageOf(size, s, a, w) {
        const g = starts[s - 1][a - 1] + w;
        const { firsts } = sizes[size];
        let lo = 0;
        let hi = firsts.length - 1;
        while (lo < hi) {
          const mid = (lo + hi + 1) >> 1;
          if (firsts[mid] <= g) lo = mid;
          else hi = mid - 1;
        }
        return lo + 1;
      },
      firstOf(size, page) {
        const { s, a, w } = units[sizes[size].firsts[page - 1]];
        return [s, a, w];
      },
    };
  }

  const canvas = () => document.createElement('canvas').getContext('2d');

  function ink(font) {
    const ctx = canvas();
    ctx.font = `${font}px Quran`;
    ctx.direction = 'rtl';
    ctx.textRendering = 'geometricPrecision'; // as the page is set; else the space comes out rounded
    return (text) => ctx.measureText(text);
  }

  function rowElement(book, row, measure, font) {
    const div = document.createElement('div');
    const line = document.createElement('span');
    div.className = 'row';
    line.className = 'line';
    div.dataset.surah = row.surah;
    div.append(line);
    if (row.n === HEADING) {
      div.classList.add('head');
      line.textContent = `${SURAH_WORD} ${book.quran.surahs[row.surah - 1].ar}`;
    } else if (row.n === BISMILLAH) {
      div.classList.add('bism');
      line.textContent = book.quran.bismillah;
    } else {
      let text = '';
      book.units.slice(row.from, row.from + row.n).forEach((unit, i) => {
        text += (i ? ' ' : '') + unit.word;
        if (unit.mark === null) return;
        const mark = document.createElement('span');
        mark.className = 'mark';
        mark.textContent = unit.mark;
        if (unit.bare) mark.classList.add('bare');
        else if (measure(unit.mark).actualBoundingBoxDescent > RING_DROP * font) mark.classList.add('low');
        line.append(`${text} `, mark);
        text = '';
      });
      line.append(text);
    }
    return div;
  }

  const gapsIn = (line) => line.textContent.split(' ').length - 1;

  // The type of a page, set on el, which has its final width.
  function typeset(el, book, size, page) {
    const sizes = book.layout.sizes[size];
    el.classList.add('qpage');
    const { rows, width_em: widthEm } = (page === 1 && sizes.first) || sizes;
    const width = el.getBoundingClientRect().width;
    const font = width / widthEm;
    el.style.fontSize = `${font}px`;
    el.style.setProperty('--row', `${sizes.row_em}em`);
    const measure = ink(font);
    return { rows, rowEm: sizes.row_em, width, font, measure, onPage: book.sizes[size].rows[page - 1] };
  }

  function justify(el, { width, font, measure }) {
    const space = measure(' ').width;
    const lines = [...el.querySelectorAll('.line')];
    const naturals = lines.map((line) => line.getBoundingClientRect().width);
    lines.forEach((line, i) => {
      const gaps = gapsIn(line);
      const cap = line.parentElement.classList.contains('head') ? HEAD_GAP : GAP_CAP;
      // the font's own space is wider than the minimum gap, so a full row may draw its gaps closer
      const extra = gaps ? Math.max(GAP_FLOOR * font - space, Math.min((width - naturals[i]) / gaps, cap * font - space)) : 0;
      if (gaps) line.style.wordSpacing = `${extra}px`;
      const wide = naturals[i] + gaps * extra;
      if (wide > width + 0.5) line.style.transform = `scaleX(${width / wide})`;
    });
  }

  // Needs the font loaded and el visible with its final width.
  function draw(el, book, size, page) {
    el.classList.toggle('opening', page <= 2);
    const type = typeset(el, book, size, page);
    const { rows, rowEm, font, measure, onPage } = type;
    el.style.height = `${rowEm * rows}em`;
    el.replaceChildren(...onPage.map((row) => rowElement(book, row, measure, font)));
    const empty = rows - onPage.length;
    if (empty >= 2) {
      const end = document.createElement('div');
      end.className = 'end';
      end.style.height = `${rowEm * empty}em`;
      el.append(end);
    }
    justify(el, type);
  }

  // Row i of a page alone, as it stands on the page when el is as wide as the page.
  function drawRow(el, book, size, page, i) {
    const type = typeset(el, book, size, page);
    el.style.height = `${type.rowEm}em`;
    el.replaceChildren(rowElement(book, type.onPage[i], type.measure, type.font));
    justify(el, type);
  }

  // Per row, as really drawn: px; natural is the width with the font's own spaces; top and bottom are of the ink, from el's top.
  function measure(el) {
    const font = parseFloat(el.style.fontSize);
    const lines = [...el.querySelectorAll('.line')];
    const drawn = lines.map((line) => ({ width: line.getBoundingClientRect().width, spacing: line.style.wordSpacing, transform: line.style.transform }));
    for (const line of lines) line.style.wordSpacing = line.style.transform = '';
    const naturals = lines.map((line) => line.getBoundingClientRect().width);
    lines.forEach((line, i) => {
      line.style.wordSpacing = drawn[i].spacing;
      line.style.transform = drawn[i].transform;
    });
    const metrics = ink(font);
    const top = el.getBoundingClientRect().top;
    return lines.map((line, i) => {
      const baseline = line.parentElement.getBoundingClientRect().top - top + BASELINE * font;
      const m = metrics(line.textContent);
      return {
        natural: naturals[i],
        width: drawn[i].width,
        squeezed: drawn[i].transform !== '',
        top: baseline - m.actualBoundingBoxAscent,
        bottom: baseline + m.actualBoundingBoxDescent,
      };
    });
  }

  globalThis.QuranPage = { index, draw, drawRow, measure };
})();
