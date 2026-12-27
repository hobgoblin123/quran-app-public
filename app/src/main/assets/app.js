// The reading screen. The reader's place is a word, [surah, ayah, word], saved the moment a turn is decided (state.js).
(() => {
  const TURN_PART = 0.15; // of the page, to turn when let go
  const FLICK = 0.3; // px per ms
  const FLICK_WINDOW = 100; // ms of movement the flick speed is read from
  const SLIDE = 200; // ms
  const FOLD = 420; // ms, a whole page turned like a book
  const TILT = 8; // degrees the fold leans when the page is taken at a corner
  const KEY_TILT = -5; // a key takes it at the bottom corner
  const CATCH_UP = 3; // the edge of the paper comes to the finger this much faster than the finger moves
  const TAP_MOVE = 10; // px
  const TAP_TIME = 500; // ms
  const END_PULL = 0.25; // how much of the drag the first and last page follow
  const READ_TIME = 10000; // ms in view for a page to count as read
  const NEXT_KEYS = ['ArrowLeft', 'ArrowDown', 'PageDown'];
  const PREV_KEYS = ['ArrowRight', 'ArrowUp', 'PageUp'];
  const RIBBON = 'M26 2H2l8 13-8 13h24'; // swallow tail toward the page

  const { Phone, QuranPage, Record } = globalThis; // Android's storage object, page.js and state.js
  const $ = (id) => document.getElementById(id);
  const view = $('view');
  const track = $('track');
  const sheet = $('sheet');
  const notice = $('notice');
  const home = $('home');
  const reading = $('reading');
  const list = $('list');
  const end = $('end');
  const leaves = [...track.querySelectorAll('.leaf')]; // previous, current, next
  const [under, lift, back, roll] = ['under', 'lift', 'back', 'roll'].map($);

  let book;
  let record;
  let kept = null; // the number of the kept surah being read; null: the main reading
  let watched = null; // the page whose ten seconds are running
  let clock;
  let chosen = null; // row of the current page the reader tapped
  let loose = null; // the bookmark the button put on the top line because none had been tapped: it follows the next tap
  let drag = null;
  let tilt = KEY_TILT; // of the fold in hand
  let slide = null; // { timer, end } while a page slides

  // ---------- rows ----------

  const compare = (a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2];
  const here = () => record.placeOf(kept);
  const currentPage = () => book.pageOf(record.data.size, ...here());
  const rowsOf = (page) => book.sizes[record.data.size].rows[page - 1];
  const wordsOf = (row) => book.units.slice(row.from, row.from + row.n);
  const at = ({ s, a, w }) => [s, a, w];

  function marked(row, mark) {
    const words = wordsOf(row);
    return compare(mark.at, at(words[0])) >= 0 && compare(mark.at, at(words[words.length - 1])) <= 0;
  }

  // a heading or Bismillah row stands for the next text row
  const textRow = (rows, i) => rows.findIndex((row, j) => j >= i && row.n > 0);

  function targetRow() {
    const rows = rowsOf(currentPage());
    return rows[textRow(rows, chosen ?? 0)];
  }

  // ---------- drawing ----------

  // The largest frame that fits the room between header and bar: { text width, frame width } per size.
  function fit(forSize) {
    // Home and Settings need the page's measures while the reading screen is away: it stands for that instant
    const away = reading.hidden;
    reading.hidden = false;
    const style = getComputedStyle(leaves[0].firstElementChild);
    const sum = (...names) => names.reduce((total, name) => total + parseFloat(style[name]), 0);
    const chromeX = sum('borderLeftWidth', 'borderRightWidth', 'paddingLeft', 'paddingRight');
    const chromeY = sum('borderTopWidth', 'borderBottomWidth');
    const { rows, width_em: widthEm, row_em: rowEm } = book.layout.sizes[forSize];
    const text = Math.min(view.clientWidth - chromeX, ((view.clientHeight - chromeY) * widthEm) / (rowEm * rows));
    const { clientWidth: width, clientHeight: height } = view; // the reading area
    reading.hidden = away;
    return { text, frame: text + chromeX, font: text / widthEm, width, height };
  }

  function decoration(tag, className, style) {
    const el = tag === 'svg' ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
    el.setAttribute('class', className);
    Object.assign(el.style, style);
    return el;
  }

  function decorate(leaf, page) {
    const frame = leaf.firstElementChild;
    frame.querySelectorAll('.ribbon, .plate').forEach((el) => el.remove());
    const dom = frame.querySelectorAll('.row');
    const style = getComputedStyle(frame);
    const left = parseFloat(style.borderLeftWidth);
    const right = parseFloat(style.borderRightWidth);
    const rows = rowsOf(page);
    const target = leaf.dataset.k === '0' && chosen !== null ? textRow(rows, chosen) : -1;
    rows.forEach((row, i) => {
      if (row.n <= 0) return;
      const { offsetTop: top, offsetHeight: height } = dom[i];
      const solid = record.data.marks.some((m) => marked(row, m));
      if (solid || i === target) {
        const ribbon = decoration('svg', solid ? 'ribbon solid' : 'ribbon', { top: `${top + height / 2 - 15}px`, right: `-${right}px`, width: `${right}px` });
        ribbon.setAttribute('viewBox', '0 0 26 30');
        ribbon.setAttribute('preserveAspectRatio', 'none');
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('d', `${RIBBON}z`);
        ribbon.append(path);
        frame.append(ribbon);
      }
      const sajdah = wordsOf(row).some((u) => u.mark !== null && book.quran.sajdahs.some(([s, a]) => s === u.s && a === u.a));
      if (sajdah) {
        const plate = decoration('div', 'plate', { top: `${top + 1}px`, height: `${height - 2}px`, left: `-${left}px`, width: `${left}px` });
        const word = document.createElement('span');
        word.textContent = 'Sajdah';
        plate.append(word);
        frame.append(plate);
        // small rows (13 lines) take a smaller word
        if (word.offsetHeight > height - 2) plate.style.fontSize = `${(20 * (height - 2)) / word.offsetHeight}px`;
      }
    });
  }

  function header() {
    const [s, a] = here();
    const para = book.quran.paras.findLast((p) => compare([p.s, p.a, 0], [s, a, 0]) <= 0).n;
    const where = $('where');
    const name = $('surah');
    const wide = (el) => el.scrollWidth > el.clientWidth;
    name.style.fontSize = where.style.fontSize = '';
    name.textContent = book.quran.surahs[s - 1].en;
    where.textContent = `Para ${para}, page ${currentPage()}`;
    if (wide(where)) where.textContent = `Para ${para}, p. ${currentPage()}`;
    if (loose) [name.textContent, where.textContent] = ['Which line?', 'Touch your line'];
    // with the phone's text set larger: down as far as 20 px, never under
    for (const el of [name, where]) if (wide(el)) el.style.fontSize = '20px';
  }

  // Draws what is not yet drawn and puts the three leaves in place. Does nothing without a size.
  function render() {
    if (!book || !view.clientWidth || !view.clientHeight) return;
    const { size, turn } = record.data;
    const page = currentPage();
    track.classList.toggle('book', turn === 'book');
    lay();
    const { text, frame } = fit(size);
    const key = (n) => `${n}/${size}/${text}`;
    const wanted = [page - 1, page, page + 1].map((n) => (n >= 1 && n <= book.pageCount(size) ? n : 0));
    const old = leaves.slice();
    const kept = wanted.map((n) => {
      const i = old.findIndex((leaf) => leaf && n && leaf.dataset.key === key(n));
      return i < 0 ? null : old.splice(i, 1, null)[0];
    });
    const spare = old.filter(Boolean);
    wanted.forEach((n, i) => {
      const leaf = kept[i] ?? spare.shift();
      const axis = turn === 'scroll' ? 'Y' : 'X';
      leaves[i] = leaf;
      leaf.dataset.k = i - 1;
      leaf.inert = i !== 1;
      if (turn === 'book') {
        leaf.parentElement.style.zIndex = 30 - 10 * i;
        crease(leaf, i ? 0 : view.clientWidth, 0);
      } else {
        leaf.parentElement.style.cssText = '';
        leaf.style.transform = `translate${axis}(${(i - 1) * (turn === 'scroll' ? 100 : -100)}%)`;
      }
      leaf.style.visibility = n ? '' : 'hidden';
      if (!n) {
        delete leaf.dataset.key;
        return;
      }
      const box = leaf.firstElementChild;
      box.style.width = `${frame}px`;
      if (!kept[i]) {
        QuranPage.draw(box.firstElementChild, book, size, n);
        Object.assign(leaf.dataset, { key: key(n), page: n, size });
      }
      decorate(leaf, n);
    });
    $('mark').setAttribute('aria-pressed', record.data.marks.some((m) => marked(targetRow(), m)));
    header();
    watch();
  }

  // ---------- counting ----------

  const dialogOpen = () => document.querySelector('dialog[open]') !== null;

  // Starts the ten seconds again whenever what is in view changes; called after anything that may change it.
  function watch() {
    const inView = book && !reading.hidden && !dialogOpen() && document.visibilityState === 'visible';
    const page = inView ? currentPage() : 0;
    const key = inView ? `${page}/${record.data.size}/${kept}` : null;
    if (key === watched) return;
    watched = key;
    if (loose) {
      loose = null; // a tap on another page, or tomorrow, must not move it
      header();
    }
    clearTimeout(clock);
    if (!inView) return;
    clock = setTimeout(() => {
      const { size } = record.data;
      const { firsts } = book.sizes[size];
      record.count(firsts[page - 1], firsts[page] ?? book.units.length, kept === null);
    }, READ_TIME);
  }

  document.addEventListener('visibilitychange', () => {
    watch();
    if (book && !home.hidden && document.visibilityState === 'visible') globalThis.Home.refresh(); // it may be a new day
  });

  // ---------- turning ----------

  // +1: the next page lies to the left (swipe) and the finger goes right; -1: it lies below and the finger goes up
  const scrolls = () => record.data.turn === 'scroll';
  const forward = () => (scrolls() ? -1 : 1);
  const length = () => (scrolls() ? view.clientHeight : view.clientWidth);
  const move = (px) => {
    track.style.transform = `translate${scrolls() ? 'Y' : 'X'}(${px}px)`;
  };

  // ---------- the page as paper ----------
  // The fold is a straight line: its distance p from the top left corner, its lean in degrees. The page is cut along it (.cut),
  // the cut-off part lies mirrored on the rest as the paper's back. Every transform is linear in p, so one CSS transition
  // carries them all without a script running.

  const folds = () => record.data.turn === 'book';
  const lean = (deg) => [Math.cos((deg * Math.PI) / 180), Math.sin((deg * Math.PI) / 180)];
  const flat = (deg) => Math.min(0, view.clientHeight * lean(deg)[1]);
  const gone = (deg) => view.clientWidth * lean(deg)[0] + Math.max(0, view.clientHeight * lean(deg)[1]);

  function crease(leaf, p, deg) {
    const [x, y] = lean(deg);
    leaf.parentElement.style.transform = `translate(${p * x}px, ${p * y}px) rotate(${deg}deg)`;
    leaf.style.transform = `rotate(${-deg}deg) translate(${-p * x}px, ${-p * y}px)`;
  }

  let lifted = null; // the leaf being turned

  function fold(leaf, p, deg) {
    if (lifted !== leaf) {
      lay();
      lifted = leaf;
      leaf.parentElement.append(lift, back);
      const frame = leaf.firstElementChild;
      Object.assign(back.firstElementChild.style, { left: `${frame.offsetLeft}px`, top: `${frame.offsetTop}px`, width: `${frame.offsetWidth}px`, height: `${frame.offsetHeight}px` });
      under.style.zIndex = leaf.parentElement.style.zIndex - 5;
      track.classList.add('lifted');
    }
    crease(leaf, p, deg);
    under.style.transform = leaf.parentElement.style.transform;
    back.style.transform = lift.style.transform = `translateX(${p}px) scaleX(-1) rotate(${-deg}deg)`;
    roll.style.transform = `rotate(${deg}deg) scaleX(-1) translateX(${-p}px)`;
  }

  function lay() {
    lifted = null;
    track.classList.remove('lifted', 'falling');
  }

  // d: how far the finger has gone, to the right positive
  function foldTo(d, x, y, deg, held) {
    const w = view.clientWidth;
    const leaf = leaves[d >= 0 ? 1 : 0];
    if (lifted && lifted !== leaf) crease(lifted, lifted === leaves[1] ? 0 : w, 0);
    const edge = held ? d * END_PULL : d >= 0 ? Math.min(x, d * CATCH_UP) : Math.max(x, 2 * w + d * CATCH_UP);
    const [cos] = lean(deg);
    const p = (edge + y * lean(2 * deg)[1]) / (2 * cos);
    // the lean comes in with the first pixels: a page that starts to move is still flat
    const start = d >= 0 ? flat(deg) : gone(deg);
    const part = Math.min(1, Math.abs(d) / 60);
    fold(leaf, Math.max(flat(deg), start + (p - start) * part), deg);
  }

  function finish() {
    tilt = KEY_TILT;
    if (!slide) {
      // whatever interrupts a fold held by a finger lays the page flat, and that finger turns nothing
      if (lifted) {
        drag = null;
        render();
      }
      return;
    }
    clearTimeout(slide.timer);
    const { step } = slide;
    slide = null;
    track.style.transition = track.style.transform = '';
    if (step || folds()) render();
  }

  // step: 1 next page, -1 previous, 0 slide back. The place is saved here, before anything moves.
  function settle(step) {
    const { size } = record.data;
    const page = currentPage() + step;
    const pastTheEnd = page > book.pageCount(size);
    if (page < 1 || pastTheEnd) step = 0;
    if (step) {
      record.turned(kept, book.firstOf(size, page));
      chosen = null;
      leaves[1].querySelectorAll('.ribbon:not(.solid)').forEach((el) => el.remove());
      header();
      watch();
    }
    if (pastTheEnd && kept === null) endOfBook();
    slide = { step };
    if (record.data.turn === 'still' || matchMedia('(prefers-reduced-motion: reduce)').matches) return finish();
    if (folds()) {
      if (!step && !lifted) return finish();
      if (!lifted) fold(leaves[step > 0 ? 1 : 0], step > 0 ? flat(KEY_TILT) : gone(KEY_TILT), KEY_TILT);
      const away = step > 0 || (!step && lifted === leaves[0]);
      void track.offsetWidth; // the paper lies where it is let go before it starts to fall
      track.classList.add('falling');
      track.style.setProperty('--fold', `${FOLD}ms`);
      fold(lifted, away ? gone(tilt) : flat(tilt), tilt);
      slide.timer = setTimeout(finish, FOLD);
      return;
    }
    track.style.transition = `transform ${SLIDE}ms ease-out`;
    move(step * forward() * length());
    slide.timer = setTimeout(finish, SLIDE);
  }

  const along = (e) => (scrolls() ? e.clientY : e.clientX);

  view.addEventListener('pointerdown', (e) => {
    if (!book || drag || e.button !== 0) return;
    finish();
    view.setPointerCapture(e.pointerId);
    drag = {
      id: e.pointerId,
      x: e.clientX,
      y: e.clientY,
      t: e.timeStamp,
      moved: false,
      samples: [{ t: e.timeStamp, p: along(e) }],
      on: document.elementFromPoint(e.clientX, e.clientY),
    };
  });

  view.addEventListener('pointermove', (e) => {
    if (e.pointerId !== drag?.id) return;
    drag.samples.push({ t: e.timeStamp, p: along(e) });
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) >= TAP_MOVE) drag.moved = true;
    if (!drag.moved) return;
    const d = Math.max(-length(), Math.min(length(), along(e) - drag.samples[0].p));
    const page = currentPage() + Math.sign(d * forward());
    const held = page < 1 || page > book.pageCount(record.data.size);
    if (record.data.turn === 'still') return;
    if (folds()) {
      // nothing lies before page 1: pulled back past where it began, it lies flat
      if (held && d < 0) {
        if (lifted) {
          crease(lifted, 0, 0);
          lay();
        }
        return;
      }
      const box = view.getBoundingClientRect();
      tilt = TILT * (1 - (2 * (drag.y - box.top)) / box.height);
      return foldTo(d, e.clientX - box.left, e.clientY - box.top, tilt, held);
    }
    move(held ? d * END_PULL : d);
  });

  view.addEventListener('pointerup', (e) => {
    if (e.pointerId !== drag?.id) return;
    const { samples, moved, t, on, x, y } = drag;
    drag = null;
    if (!moved && Math.hypot(e.clientX - x, e.clientY - y) < TAP_MOVE) {
      if (e.timeStamp - t >= TAP_TIME) return;
      const row = on?.closest('.row');
      if (row) choose([...row.parentElement.children].indexOf(row));
      else if (on?.closest('.ribbon:not(.solid)')) $('mark').click();
      return;
    }
    const now = { t: e.timeStamp, p: along(e) };
    const from = samples.find((s) => now.t - s.t <= FLICK_WINDOW) ?? now;
    const speed = now.t > from.t ? ((now.p - from.p) / (now.t - from.t)) * forward() : 0;
    const d = (now.p - samples[0].p) * forward();
    const far = TURN_PART * length();
    let step = 0;
    if (d > far || (d > 0 && speed > FLICK)) step = 1;
    else if (d < -far || (d < 0 && speed < -FLICK)) step = -1;
    settle(step);
  });

  view.addEventListener('pointercancel', (e) => {
    if (e.pointerId !== drag?.id) return;
    drag = null;
    settle(0);
  });

  // else the swipe counts as a fling, and the next tap on a button is eaten by stopping it
  view.addEventListener('touchmove', (e) => e.preventDefault(), { passive: false });
  // else a short flick is a click as well, and answers the question it has just opened (endOfBook)
  view.addEventListener('touchend', (e) => e.preventDefault(), { passive: false });

  addEventListener('keydown', (e) => {
    const step = Number(NEXT_KEYS.includes(e.key)) - Number(PREV_KEYS.includes(e.key));
    if (!step || !book || reading.hidden || dialogOpen()) return;
    e.preventDefault();
    finish();
    settle(step);
  });

  // ---------- bookmark, text size, Home ----------

  function choose(row) {
    const mark = loose;
    loose = null;
    chosen = chosen === row && !mark ? null : row;
    if (mark && !marked(targetRow(), mark)) {
      if (!record.data.marks.some((m) => marked(targetRow(), m))) {
        record.addMark(at(wordsOf(targetRow())[0]));
        loose = record.data.marks[0]; // the reader may have touched the line beside theirs
      }
      record.removeMarks([mark]);
    }
    render();
  }

  $('mark').addEventListener('click', () => {
    if (!book) return;
    finish();
    const row = targetRow();
    const own = record.data.marks.filter((m) => marked(row, m));
    const yes = loose && chosen !== null; // the reader has touched their line and presses again to confirm: the mark stays
    loose = null;
    if (own.length) {
      if (!yes) record.removeMarks(own);
    } else {
      record.addMark(at(wordsOf(row)[0]));
      if (chosen === null) loose = record.data.marks[0];
    }
    render();
  });

  // the end of the main reading: what the reader has read decides what is asked
  function endOfBook() {
    const done = record.done();
    const percent = record.percent() ?? 'less than 1';
    end.querySelector('p').textContent = done ? 'You finished the Quran.' : `This is the last page. You have read ${percent}% of the Quran.`;
    $('end-yes').textContent = done ? 'Start again from the beginning' : 'Go to the beginning';
    end.showModal();
    watch();
  }

  $('end-yes').addEventListener('click', () => {
    end.close();
    if (!record.done()) return globalThis.App.jump([1, 1, 0]);
    finish();
    record.finish();
    chosen = null;
    render();
  });
  $('end-no').addEventListener('click', () => end.close());

  function openSheet() {
    if (!book) return;
    finish();
    const two = book.quran.bismillah.split(' ').slice(0, 2).join(' ');
    for (const button of sheet.querySelectorAll('button')) {
      const sample = button.querySelector('[lang=ar]');
      sample.textContent = two;
      sample.style.fontSize = `${fit(button.dataset.size).font}px`;
      button.setAttribute('aria-pressed', button.dataset.size === record.data.size);
    }
    sheet.showModal();
    watch();
  }

  $('text-size').addEventListener('click', openSheet);

  sheet.addEventListener('click', (e) => {
    if (e.target === sheet) return sheet.close(); // outside the panel
    const button = e.target.closest('button');
    if (!button) return;
    record.setSize(button.dataset.size);
    chosen = null;
    sheet.close();
    render();
  });

  function show(screen) {
    finish();
    for (const el of [reading, home, list]) el.hidden = el !== screen;
    if (screen === home && book) globalThis.Home.refresh();
    render();
    watch();
  }

  // the main reading, or a kept surah's own
  function read(surah = null) {
    if (surah !== null) record.openKept(surah);
    kept = surah;
    chosen = null;
    show(reading);
  }

  $('home-button').addEventListener('click', () => show(home));
  notice.querySelector('button').addEventListener('click', () => notice.close());
  notice.addEventListener('close', () => record.save()); // told once; the unreadable record stays in state-broken
  for (const dialog of document.querySelectorAll('dialog')) dialog.addEventListener('close', watch);

  // The widget opens #read: the main reading, whatever was open. The notice stays on top.
  function fromWidget() {
    if (!book || location.hash !== '#read') return;
    history.replaceState(null, '', location.pathname); // so that the next tap changes the hash again
    for (const dialog of document.querySelectorAll('dialog[open]')) if (dialog !== notice) dialog.close();
    read();
  }
  addEventListener('hashchange', fromWidget);

  globalThis.App = {
    show,
    read,
    openSheet,
    fit,
    jump(to) {
      finish();
      record.jump(to);
      read();
    },
    // The row that holds the place, drawn into el as it stands on the page at this text size.
    row(el, place) {
      const { size } = record.data;
      const { text } = fit(size);
      if (!(text > 0)) return; // no window size yet
      const page = book.pageOf(size, ...place);
      const word = book.wordOf(...place);
      const i = book.sizes[size].rows[page - 1].findIndex((row) => row.n > 0 && word < row.from + row.n);
      el.style.width = `${text}px`;
      QuranPage.drawRow(el, book, size, page, i);
    },
    // Android's back button; false: leave the app
    back() {
      const open = document.querySelector('dialog[open]');
      if (open) open.close();
      else if (home.hidden) show(home);
      else return false;
      return true;
    },
  };

  // ---------- start ----------

  async function json(name) {
    try {
      const response = await fetch(name);
      if (!response.ok) throw new Error(String(response.status));
      return await response.json();
    } catch {
      throw new Error(name);
    }
  }

  async function start() {
    const [quran, layout] = await Promise.all([
      json('quran.json'),
      json('layout.json'),
      document.fonts.load('20px Quran').catch(() => {
        throw new Error('indopak.otf');
      }),
      document.fonts.load("20px 'Atkinson Hyperlegible Next'").catch(() => {}), // English can stand in the phone's font
    ]);
    book = QuranPage.index(quran, layout);
    record = Record.open(Phone, book);
    if (record.broken !== null) notice.showModal();
    globalThis.Home.start(book, record);
    fromWidget(); // the hash the app started with, or one that came while the book was loading
    new ResizeObserver(() => {
      drag = null;
      finish();
      track.style.transform = '';
      render();
    }).observe(view);
  }

  start().catch((error) => {
    const failure = $('failure');
    failure.textContent = `The book could not be opened. ${error.message}`;
    failure.hidden = false;
  });
})();
