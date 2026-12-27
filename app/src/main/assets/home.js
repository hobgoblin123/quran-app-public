// The screens around the reading screen: Home, the lists, settings. The record is state.js's.
(() => {
  // surahs the Pakistani print calls otherwise (read from its page headers)
  const SECOND = { 17: 'Bani Israil', 40: 'Al-Mumin', 41: 'Ha-Mim As-Sajdah', 76: 'Ad-Dahr', 94: 'Alam Nashrah', 99: 'Az-Zilzal', 111: 'Al-Lahab' };
  const STAR = 'm12 3 2.8 5.8 6.2.9-4.5 4.4 1.1 6.3L12 17.4l-5.6 3 1.1-6.3L3 9.7l6.2-.9z';

  const $ = (id) => document.getElementById(id);
  const list = $('list');
  const title = list.querySelector('h1');
  const body = list.querySelector('.scroll');
  const foot = list.querySelector('.foot');
  const licences = $('licences');
  const DRAWN_EM = 0.02; // a row's natural width against the stored one: twice the largest difference seen in Chromium
  const PX = 0.5;
  const BLOCK = 50; // ms; longer blocks are felt as a stuck phone
  const LISTED = 20; // pages named when some do not fit
  const WEEKDAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']; // as state.js's week

  let book;
  let record;

  function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    const { attrs = {}, click, ...rest } = props;
    Object.assign(node, rest);
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
    if (click) node.addEventListener('click', click);
    node.append(...children);
    return node;
  }

  const button = (className, click, ...children) => el('button', { type: 'button', className, click }, ...children);
  const arabic = (text) => el('span', { lang: 'ar', dir: 'rtl', textContent: text });
  const lines = (...texts) => el('span', { className: 'words' }, ...texts.filter(Boolean).map((t) => el('span', { textContent: t })));

  const surah = (s) => book.quran.surahs[s - 1];
  const pageOf = (place) => book.pageOf(record.data.size, ...place);
  const paraOf = ([s, a]) => book.quran.paras.findLast((p) => p.s < s || (p.s === s && p.a <= a)).n;
  const percent = () => `${record.percent() === null ? 'Less than 1%' : `${record.percent()}%`} of the Quran read`;
  const count = (n, one = 'page') => `${n} ${n === 1 ? one : `${one}s`}`;
  const dateText = (date, parts) => date.toLocaleDateString('en-GB', parts);
  const longDate = (date) => dateText(date, { day: 'numeric', month: 'long', year: 'numeric' });
  const noon = (day) => new Date(`${day}T12:00`);
  const paint = () => {
    document.documentElement.dataset.paper = record.data.paper;
  };

  function todayLine({ done, target }) {
    if (done < target) return `Today: ${done} of ${count(target)}`;
    return target === 1 ? "Today's page is done" : `Today's ${target} pages are done`;
  }

  // ---------- Home ----------

  function cells() {
    const starts = book.quran.paras.map((p) => book.wordOf(p.s, p.a, 0));
    $('cells').setAttribute('aria-label', percent());
    $('cells').replaceChildren(...starts.map((from, i) => {
      const to = starts[i + 1] ?? book.units.length;
      const fill = el('i');
      fill.style.width = `${(100 * record.wordsIn(from, to)) / (to - from)}%`;
      return el('span', { className: 'cell' }, fill);
    }));
  }

  function refresh() {
    const { place, earlier, finished, kept, round } = record.data;
    $('home-surah').textContent = surah(place[0]).en;
    $('home-where').textContent = `Para\u00a0${paraOf(place)}, page\u00a0${pageOf(place)}`;
    const begun = round.length || place.join() !== '1,1,0';
    $('home-go').textContent = begun ? 'Continue reading' : 'Start reading';
    $('earlier').hidden = !earlier;
    if (earlier) $('earlier').textContent = `Earlier place: ${surah(earlier[0]).en}, page\u00a0${pageOf(earlier)}`;
    cells();
    $('percent').textContent = percent();
    const plan = record.plan();
    const week = record.pagesThisWeek();
    // a plan with nothing left to read says nothing
    $('days').textContent = plan?.unread ? `${todayLine(plan)}\n${count(week)} this week`
      : `${count(record.pagesToday())} today, ${week} this week`;
    $('finished').hidden = !finished.length;
    $('finished').textContent = finished.length === 1 ? 'Finished once' : `Finished ${finished.length} times`;
    $('kept').replaceChildren(...kept.map(({ s }) => {
      const at = record.resume(s);
      const ayah = at.join() === `${s},1,0` ? '' : `Ayah ${at[1]}`;
      return button('', () => globalThis.App.read(s), lines(surah(s).en, ayah), arabic(surah(s).ar));
    }));
    if (!kept.length) $('kept').append(el('p', { textContent: 'Tap the star beside a surah to keep it here.' }));
    globalThis.App.row($('continue').querySelector('.qpage'), place);
  }

  // ---------- search ----------

  const letters = (text) => text.toLowerCase().replace(/[^a-z]/g, '');
  const bare = (text) => text.toLowerCase().trim().replace(/^(al|an|ar|as|at|ad|az|ash|adh)[- ]+/, '');
  // what is left of a name however it is spelled: no article, vowels, last h or doubled letter; q as k, w as v
  const sound = (text) => letters(bare(text)).replace(/h$/, '').replace(/q/g, 'k').replace(/w/g, 'v').replace(/[aeiou]/g, '').replace(/(.)\1+/g, '$1');

  // 0 the name itself, 1 sounds the same, 2 starts so, 3 holds it, 4 no
  function rank(query, name) {
    const typed = letters(query);
    if (typed === letters(name) || typed === letters(bare(name))) return 0;
    const a = sound(query);
    const b = sound(name);
    if (a && a === b) return 1;
    if (a.length > 1 && b.startsWith(a)) return 2;
    return letters(name).includes(typed) || (a.length > 1 && b.includes(a)) ? 3 : 4;
  }

  // rows: Map of surah number to row. Returns what to show, best first.
  function search(query, rows) {
    if (!query.trim()) return [...rows.values()];
    const number = query.match(/^\s*(page\s*)?(\d+)\s*$/i);
    if (number) {
      const n = Number(number[2]);
      const found = !number[1] && rows.has(n) ? [rows.get(n)] : [];
      if (n >= 1 && n <= book.pageCount(record.data.size)) {
        const first = book.firstOf(record.data.size, n);
        const go = button('go', () => globalThis.App.jump(first), lines(`Page ${n}, ${surah(first[0]).en}`));
        found.push(el('div', { className: 'item', attrs: { 'data-hit': `p${n}` } }, go));
      }
      return found;
    }
    if (!letters(query)) return [];
    return [...rows]
      .map(([n, row]) => [Math.min(...[surah(n).en, SECOND[n]].filter(Boolean).map((name) => rank(query, name))), row])
      .filter(([tier]) => tier < 4)
      .sort((a, b) => a[0] - b[0])
      .map(([, row]) => row);
  }

  // ---------- lists ----------

  function star(s) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', STAR);
    svg.append(path);
    const kept = () => record.data.kept.some((k) => k.s === s);
    const node = button('star', () => {
      record.star(s);
      node.setAttribute('aria-pressed', kept());
    }, svg);
    node.setAttribute('aria-label', `Keep ${surah(s).en} on Home`);
    node.setAttribute('aria-pressed', kept());
    return node;
  }

  function surahs() {
    const rows = new Map(book.quran.surahs.map(({ n, en, ar }) => {
      const words = lines(en, `page\u00a0${pageOf([n, 1, 0])}`, SECOND[n] && `also ${SECOND[n]}`);
      const go = button('go', () => globalThis.App.jump([n, 1, 0]), el('span', { className: 'number', textContent: n }), words, arabic(ar));
      return [n, el('div', { className: 'item', attrs: { 'data-hit': `s${n}` } }, go, star(n))];
    }));
    const found = el('div');
    const none = el('p', { textContent: 'No surah found. Try a number.', hidden: true });
    const box = el('input', { type: 'search', id: 'search', autocomplete: 'off' });
    box.addEventListener('input', () => {
      const hits = search(box.value, rows);
      found.replaceChildren(...hits);
      none.hidden = hits.length > 0;
      body.scrollTop = 0;
    });
    found.append(...rows.values());
    body.append(el('label', { htmlFor: 'search', textContent: 'Name, number or page' }), box,
      el('p', { textContent: 'Tap the star to keep a surah on Home.' }), none, found);
  }

  function paras() {
    body.append(...book.quran.paras.map((p) => {
      const place = [p.s, p.a, 0];
      const words = lines(p.en, `${surah(p.s).en}, ayah\u00a0${p.a}, page\u00a0${pageOf(place)}`);
      return el('div', { className: 'item' },
        button('go', () => globalThis.App.jump(place), el('span', { className: 'number', textContent: p.n }), words, arabic(p.ar)));
    }));
  }

  function bookmarks() {
    const rows = record.data.marks.toSorted((a, b) => b.t - a.t).map((mark) => {
      const date = longDate(new Date(mark.t));
      const words = lines(surah(mark.at[0]).en, `Ayah\u00a0${mark.at[1]}, page\u00a0${pageOf(mark.at)}`, date);
      const go = button('go', () => globalThis.App.jump(mark.at), words);
      const remove = button('remove', () => {
        record.removeMarks([mark]);
        row.replaceChildren(el('span', { className: 'go words', textContent: 'Removed' }), putBack);
      }, 'Remove');
      const putBack = button('putback', () => {
        record.putBack(mark);
        row.replaceChildren(go, remove);
      }, 'Put back');
      const row = el('div', { className: 'item' }, go, remove);
      return row;
    });
    if (!rows.length) rows.push(el('p', { textContent: 'No bookmarks yet. While reading, tap a line and then Bookmark.' }));
    body.append(...rows);
  }

  // [name, lines] as on the text-size sheet
  const sizeName = (size) => [...document.querySelector(`#sheet [data-size="${size}"] span:last-child`).childNodes]
    .map((node) => node.textContent).filter(Boolean);

  const sizeText = () => `Text size: ${sizeName(record.data.size).join(', ')}`;

  async function showLicences() {
    const text = licences.querySelector('pre');
    licences.showModal();
    licences.scrollTop = 0;
    try {
      const response = await fetch('licences.txt');
      if (!response.ok) throw new Error(String(response.status));
      text.textContent = await response.text();
    } catch {
      text.textContent = 'The file licences.txt could not be opened.';
    }
  }

  const choice = (key, value, label, click) => {
    const node = button('choice', click, label);
    node.dataset[key] = value;
    return node;
  };
  const press = (nodes, on) => {
    for (const node of nodes) node.setAttribute('aria-pressed', on(node));
  };

  // two or more, one of them the record's
  function pick(key, entries, set) {
    const nodes = entries.map(([value, label]) => choice(key, value, label, () => {
      set(value);
      press(nodes, (node) => node.dataset[key] === value);
    }));
    press(nodes, (node) => node.dataset[key] === record.data[key]);
    return nodes;
  }

  function settings() {
    const turns = pick('turn', [['swipe', 'Slide sideways'], ['book', 'Turn like a book'], ['still', 'No animation'], ['scroll', 'Scroll down']], record.setTurn);
    const papers = pick('paper', [['white', 'White'], ['cream', 'Cream']], (paper) => {
      record.setPaper(paper);
      paint();
    });
    const size = button('wide', () => globalThis.App.openSheet(), sizeText());
    size.id = 'size-button';
    const running = record.plan();
    const plan = button('wide', () => openList('Finish by a date', planScreen), running ? `By ${longDate(noon(running.by))}` : 'No plan');
    plan.id = 'plan-button';
    const open = button('wide', showLicences, 'Licences');
    open.id = 'licences-button';
    const refused = el('p', { textContent: "This phone's home screen does not take it.", hidden: true });
    const pin = button('wide', () => {
      refused.hidden = Boolean(globalThis.Phone.pinWidget());
    }, 'Put Continue reading there');
    pin.id = 'pin-button';
    const check = button('wide', () => openList('Check this phone', checkScreen), 'Check this phone');
    check.id = 'check-button';
    body.append(
      el('h2', { textContent: 'Page turning' }), ...turns,
      el('h2', { textContent: 'Text size' }), size,
      el('h2', { textContent: 'Page colour' }), ...papers,
      el('h2', { textContent: 'Finish by a date' }), plan,
      el('h2', { textContent: "Phone's home screen" }), pin, refused,
      el('h2', { textContent: 'Credits' }),
      el('p', { textContent: 'Quran text and font from DigitalKhatt.' }),
      el('p', { textContent: 'English font: Atkinson Hyperlegible Next.' }),
      el('p', { textContent: 'The text was corrected in a few places after a printed Pakistani copy.' }),
      open,
      check,
    );
  }

  // ---------- check this phone ----------

  async function arabicLoaded() {
    try {
      const faces = await document.fonts.load('20px Quran');
      return faces.length > 0 && faces.every((face) => face.status === 'loaded');
    } catch {
      return false;
    }
  }

  // Is the page just drawn into frame as layout.json says, and inside the reading area?
  function fits(frame, size, page, { text, width, height }) {
    const { natural, row_em: rowEm } = book.layout.sizes[size];
    const stored = natural[page - 1];
    const qpage = frame.firstElementChild;
    const font = parseFloat(qpage.style.fontSize);
    const drawn = globalThis.QuranPage.measure(qpage);
    const box = frame.getBoundingClientRect();
    return drawn.length === stored.length
      && drawn.every((row, i) => Math.abs(row.natural / font - stored[i] / 100) <= DRAWN_EM
        && !row.squeezed
        && row.width <= text + PX)
      && [...qpage.querySelectorAll('.row')].every((row) => Math.abs(row.getBoundingClientRect().height - rowEm * font) <= PX)
      && box.height <= height + PX
      && box.width <= width + PX;
  }

  function versions() {
    const read = (name, pattern) => {
      const found = navigator.userAgent.match(pattern);
      return found && `${name} ${found[1]}`;
    };
    return [read('Android', /Android ([\d.]+)/), read('WebView', /Chrome\/([\d.]+)/)].filter(Boolean).join(', ');
  }

  // Draws every page of every size, hidden, as the reader does. It stops when the reader leaves the screen.
  async function checkScreen() {
    const said = el('p', { id: 'check-said' });
    const faults = el('ul', { id: 'check-faults' });
    const more = el('p');
    const frame = el('div', { className: 'qframe' }, el('div'));
    // laid out, but never seen: below the window
    const host = el('div', { id: 'check-host' }, frame);
    body.append(said, faults, more, el('p', { id: 'check-versions', textContent: versions() }), host);
    const here = () => said.isConnected && !list.hidden;

    const sizes = [...document.querySelectorAll('#sheet [data-size]')].map((node) => node.dataset.size);
    const all = sizes.flatMap((size) => Array.from({ length: book.pageCount(size) }, (_, i) => [size, i + 1]));
    const number = (n) => n.toLocaleString('en-GB');
    const progress = (n) => {
      said.textContent = `Checking page ${number(n)} of ${number(all.length)}`;
    };
    progress(1);
    const loaded = await arabicLoaded();
    if (!here()) return;
    if (!loaded) {
      said.textContent = 'The Arabic font did not load.';
      return;
    }

    let fitted;
    let at = 0;
    const bad = [];
    function some() {
      if (!here()) return;
      const start = performance.now();
      // half of BLOCK: the last page begun runs on past the limit
      while (at < all.length && performance.now() - start < BLOCK / 2) {
        const [size, page] = all[at];
        if (fitted?.size !== size) fitted = { size, ...globalThis.App.fit(size) };
        frame.style.width = `${fitted.frame}px`;
        globalThis.QuranPage.draw(frame.firstElementChild, book, size, page);
        if (!fits(frame, size, page, fitted)) bad.push(`${sizeName(size)[0]}, page ${page}`);
        at += 1;
      }
      if (at < all.length) {
        progress(at + 1);
        setTimeout(some);
        return;
      }
      host.remove();
      if (!bad.length) said.textContent = `All ${number(all.length)} pages fit on this phone.`;
      else said.textContent = bad.length === 1 ? '1 page does not fit:' : `${number(bad.length)} pages do not fit:`;
      faults.append(...bad.slice(0, LISTED).map((textContent) => el('li', { textContent })));
      if (bad.length > LISTED) more.textContent = `and ${number(bad.length - LISTED)} more`;
    }
    setTimeout(some);
  }

  // ---------- finish by a date ----------

  // The nodes are made once and only changed, so that the focus stays on what the reader pressed.
  function planScreen() {
    let undo = null; // set once the reader started from the beginning, until they leave
    const by = (which) => (which === 'none' ? null : record.offers()[which]);
    const choices = [['none', 'No plan'], ['month', 'In 30 days'], ['ramadan', 'By the end of Ramadan']]
      .map(([which, label]) => choice('plan', which, label, () => {
        record.setPlan(by(which));
        update();
      }));
    const ramadan = el('p', { id: 'ramadan' });
    const heading = el('h2', { id: 'plan-by' });
    const daily = el('p', { id: 'plan-pages' });
    const move = (id, n, label) => {
      const node = button('', () => {
        record.movePlan(n);
        update();
      }, label);
      node.id = id;
      return node;
    };
    const earlier = move('earlier-day', -1, 'One day earlier');
    const later = move('later-day', 1, 'One day later');
    const said = el('p', { id: 'plan-read' });
    const restart = button('wide', () => {
      undo = record.restart();
      update();
    }, 'Start from the beginning instead');
    restart.id = 'restart';
    const back = button('wide', () => {
      undo();
      undo = null;
      update();
    }, 'Undo');
    back.id = 'undo';
    const below = el('div', {}, heading, daily, el('div', { className: 'pair' }, earlier, later), said, restart, back);

    function update() {
      const running = record.plan();
      const offers = record.offers();
      press(choices, (node) => (node.dataset.plan === 'none' ? !running : running?.by === offers[node.dataset.plan]));
      ramadan.textContent = `${longDate(noon(offers.ramadan))}. The moon decides, so you can change the date.`;
      below.hidden = !running;
      if (!running) return;
      heading.textContent = `Finish by ${longDate(noon(running.by))}`;
      daily.textContent = `${count(running.target)} a day`;
      daily.hidden = !running.unread;
      earlier.disabled = !record.canMove(-1);
      later.disabled = !record.canMove(1);
      const read = record.percent() === null ? 'less than 1' : record.percent();
      said.textContent = undo ? 'The plan starts at the beginning.' : `You have read ${read}% of the Quran. The plan goes on from there.`;
      back.hidden = !undo;
      restart.hidden = Boolean(undo) || !record.data.round.length;
      said.hidden = !undo && !record.data.round.length;
    }

    update();
    body.append(...choices, ramadan, below);
  }

  // ---------- reading calendar ----------

  function calendar() {
    const monthOf = (day) => Number(day.slice(0, 4)) * 12 + Number(day.slice(5, 7)) - 1;
    const first = monthOf(record.firstDay());
    const last = monthOf(record.today());
    let shown = last;
    const heading = el('h2', { id: 'month', attrs: { 'aria-live': 'polite' } });
    const head = el('tr', {}, ...WEEKDAYS.map((day) => el('th', { scope: 'col', textContent: day[0], attrs: { 'aria-label': day } })));
    const grid = el('tbody');
    const lines = el('div', { id: 'month-lines' });
    const step = (id, n, label) => {
      const node = button('', () => {
        shown += n;
        update();
      }, label);
      node.id = id;
      return node;
    };
    const before = step('month-before', -1, 'Earlier month');
    const after = step('month-after', 1, 'Later month');

    function update() {
      const year = Math.floor(shown / 12);
      const month = shown % 12;
      const { blank, days } = record.month(year, month);
      heading.textContent = dateText(new Date(year, month, 1), { month: 'long', year: 'numeric' });
      // always six weeks, so that nothing below moves
      const cells = Array.from({ length: 42 }, (_, i) => {
        const day = days[i - blank];
        if (!day) return el('td');
        const said = [dateText(noon(day.date), { day: 'numeric', month: 'long' }), day.pages ? count(day.pages) : 'no reading'];
        if (day.finished) said.push('finished the Quran');
        const mark = [day.finished ? 'done' : day.pages && 'read', day.date === record.today() && 'today'].filter(Boolean).join(' ');
        return el('td', { className: mark, textContent: i - blank + 1, attrs: { 'aria-label': said.join(', ') } });
      });
      grid.replaceChildren(...Array.from({ length: 6 }, (_, week) => el('tr', {}, ...cells.slice(week * 7, week * 7 + 7))));
      const read = days.filter((d) => d.pages);
      const finishes = record.data.finished.filter((day) => monthOf(day) === shown);
      lines.replaceChildren(...[
        (read.length || finishes.length) && 'Coloured days are days you read.',
        read.length ? `${count(read.length, 'day')} read, ${count(read.reduce((n, d) => n + d.pages, 0))}` : 'No reading in this month.',
        ...finishes.map((day) => `Finished the Quran on ${dateText(noon(day), { day: 'numeric', month: 'long' })}`),
      ].filter(Boolean).map((textContent) => el('p', { textContent })));
      before.disabled = shown <= first;
      after.disabled = shown >= last;
    }

    update();
    body.append(heading, el('table', {}, el('thead', {}, head), grid), lines);
    foot.append(before, after);
  }

  $('sheet').addEventListener('close', () => {
    const size = $('size-button');
    if (size) size.textContent = sizeText();
  });
  licences.querySelector('button').addEventListener('click', () => licences.close());

  function openList(name, fill) {
    title.textContent = name;
    // a title of more than a word wraps beside the camera
    title.classList.toggle('long', name.includes(' '));
    body.replaceChildren();
    foot.replaceChildren();
    fill();
    globalThis.App.show(list);
    body.scrollTop = 0;
  }

  // ---------- start ----------

  const home = $('home-button').cloneNode(true);
  home.removeAttribute('id');
  home.addEventListener('click', () => globalThis.App.show($('home')));
  list.querySelector('nav').append(home, el('span'), el('span'));

  $('continue').addEventListener('click', () => globalThis.App.read());
  $('earlier').addEventListener('click', () => globalThis.App.jump(record.data.earlier));
  for (const [id, name, fill] of [['to-surahs', 'Surahs', surahs], ['to-paras', 'Paras', paras],
    ['to-bookmarks', 'Bookmarks', bookmarks], ['to-settings', 'Settings', settings],
    ['to-calendar', 'Reading calendar', calendar]]) {
    $(id).addEventListener('click', () => openList(name, fill));
  }
  // the row is drawn to the window's size
  addEventListener('resize', () => {
    if (book && !$('home').hidden) refresh();
  });

  globalThis.Home = {
    refresh,
    start(theBook, theRecord) {
      book = theBook;
      record = theRecord;
      paint();
      refresh();
      for (const node of document.querySelectorAll('#home button')) node.disabled = false;
    },
  };
})();
