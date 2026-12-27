// The reader's saved record and every rule about it. No DOM, no timers. Every change is saved as it is made.
(() => {
  const NEW_PART = 0.5; // of a page's words: not yet counted today, the page adds to the day; read this round, it is read for the plan
  const MONTH_PLAN = 30; // days, today the first
  const FARTHEST = 400; // days from today that a plan's date can be moved to
  const FINISHED = 90; // percent read that counts as the whole book
  const WEEK_START = 0; // Sunday

  // the phone's date, never UTC
  const dateOf = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const validDate = (s) => typeof s === 'string' && /^\d{4}-\d\d-\d\d$/.test(s) && dateOf(new Date(`${s}T12:00`)) === s;

  // whole calendar days
  const addDays = (s, n) => {
    const d = new Date(`${s}T12:00`);
    d.setDate(d.getDate() + n);
    return dateOf(d);
  };
  const daysFrom = (a, b) => (Date.parse(b) - Date.parse(a)) / 864e5; // both read as UTC midnight

  // The next 29 Ramadan by the Saudi calendar, today or later. 29, not 30: a month may have 29 days and the sighting
  // may put the start a day later, so 29 is never too late. By day, not by year: a year can hold two Ramadans.
  function ramadan(today) {
    const hijri = new Intl.DateTimeFormat('en-u-ca-islamic-umalqura-nu-latn', { month: 'numeric', day: 'numeric' });
    for (let n = 0; ; n += 1) {
      const date = addDays(today, n);
      const parts = Object.fromEntries(hijri.formatToParts(new Date(`${date}T12:00`)).map((p) => [p.type, p.value]));
      if (parts.month === '9' && parts.day === '29') return date;
    }
  }

  // word numbers as sorted [from, to) ranges that neither touch nor overlap
  function merge(ranges, range) {
    const out = [];
    for (const [a, b] of [...ranges, range].sort((x, y) => x[0] - y[0])) {
      const last = out[out.length - 1];
      if (last && a <= last[1]) last[1] = Math.max(last[1], b);
      else out.push([a, b]);
    }
    return out;
  }

  const within = (ranges, from, to) => ranges.reduce((n, [a, b]) => n + Math.max(0, Math.min(b, to) - Math.max(a, from)), 0);

  // Throws nothing: { record, broken } where broken is the raw text that could not be read.
  function open(phone, book) {
    const total = book.units.length;
    const startOf = (s) => [s, 1, 0];

    function validPlace(p) {
      if (!Array.isArray(p) || p.length !== 3 || !p.every(Number.isInteger)) return false;
      const ayah = book.quran.surahs[p[0] - 1]?.ayahs[p[1] - 1];
      return Boolean(ayah) && p[2] >= 0 && p[2] < ayah.w.length;
    }

    const validRanges = (list) => Array.isArray(list) && list.every((r, i) => Array.isArray(r) && r.length === 2 && r.every(Number.isInteger)
      && r[0] >= 0 && r[0] < r[1] && r[1] <= total && (i === 0 || r[0] > list[i - 1][1]));

    const checks = {
      place: validPlace,
      size: (v) => Object.hasOwn(book.sizes, v),
      turn: (v) => ['swipe', 'book', 'still', 'scroll'].includes(v),
      marks: (v) => Array.isArray(v) && v.every((m) => validPlace(m?.at) && Number.isFinite(m.t)),
      kept: (v) => Array.isArray(v) && new Set(v.map((k) => k?.s)).size === v.length
        && v.every((k) => Boolean(book.quran.surahs[k?.s - 1]) && validPlace(k.at) && (k.day === null || validDate(k.day))),
      earlier: (v) => v === null || validPlace(v),
      since: (v) => typeof v === 'boolean',
      round: validRanges,
      today: (v) => (v?.day === null || validDate(v?.day)) && validRanges(v.words),
      days: (v) => Boolean(v) && typeof v === 'object' && !Array.isArray(v)
        && Object.entries(v).every(([day, n]) => validDate(day) && Number.isInteger(n) && n >= 0),
      finished: (v) => Array.isArray(v) && v.every(validDate),
      paper: (v) => ['white', 'cream'].includes(v),
      // words: the round as it stood when that day began
      plan: (v) => v === null || (validDate(v?.by) && validDate(v.day) && validRanges(v.words)),
    };
    // the first four are in every record; a later field that is missing takes its start value
    const start = () => ({
      v: 1, place: [1, 1, 0], size: '11', turn: 'swipe', marks: [],
      kept: [{ s: 36, at: startOf(36), day: null }], earlier: null, since: false,
      round: [], today: { day: null, words: [] }, days: {}, finished: [],
      paper: 'white', plan: null,
    });
    const needed = ['place', 'size', 'turn', 'marks'];

    let data = start();
    let broken = null;
    const raw = phone.load('state');
    if (raw !== null && raw !== undefined) { // a Java null can arrive as either
      try {
        const saved = JSON.parse(raw);
        const ok = saved.v === 1 && Object.entries(checks).every(([key, valid]) => (Object.hasOwn(saved, key) ? valid(saved[key]) : !needed.includes(key)));
        if (!ok) throw new Error('invalid');
        data = { ...data, ...saved };
      } catch {
        broken = raw;
        phone.save('state-broken', raw);
      }
    }

    const pageOf = (place) => book.pageOf(data.size, ...place);
    let shown; // the widget's words as last written
    // the place "Continue reading" would open
    function tellWidget() {
      const text = `${book.quran.surahs[data.place[0] - 1].en}, page ${pageOf(data.place)}`;
      if (text === shown) return;
      try {
        phone.save('widget', text);
        shown = text;
      } catch {
        // the record matters more; the next save tries again
      }
    }
    const save = () => {
      phone.save('state', JSON.stringify(data));
      tellWidget();
    };
    const keptOf = (s) => data.kept.find((k) => k.s === s);
    const today = () => dateOf(new Date());

    // where a kept surah opens: where the reader was, unless that has left the surah or they were done with it on an earlier date
    function resume(s) {
      const { at, day } = keptOf(s);
      const ayahs = book.quran.surahs[s - 1].ayahs;
      const lastPage = pageOf([s, ayahs.length, ayahs[ayahs.length - 1].w.length - 1]);
      return at[0] !== s || (pageOf(at) === lastPage && day !== today()) ? startOf(s) : at;
    }

    function jump(place) {
      const to = pageOf(place);
      if (to !== pageOf(data.place)) {
        if (data.since) data.earlier = data.place;
        data.since = false;
      }
      if (data.earlier && pageOf(data.earlier) === to) data.earlier = null;
      data.place = place;
      save();
    }

    const read = () => within(data.round, 0, total);

    // pages of the present size read, if these ranges are what was read
    const pagesIn = (ranges) => book.sizes[data.size].firsts.filter((from, i, firsts) => {
      const to = firsts[i + 1] ?? total;
      return within(ranges, from, to) >= (to - from) * NEW_PART;
    }).length;

    // null without a plan, or when its date is over
    function plan() {
      const day = today();
      if (!data.plan || data.plan.by < day) return null;
      const start = data.plan.day === day ? data.plan.words : data.round;
      const before = pagesIn(start);
      const unread = book.pageCount(data.size) - before;
      return { by: data.plan.by, unread, target: Math.ceil(unread / (daysFrom(day, data.plan.by) + 1)), done: pagesIn(data.round) - before };
    }

    const canMove = (n) => data.plan.by >= addDays(today(), -n) && data.plan.by <= addDays(today(), FARTHEST - n);

    tellWidget();

    return {
      data, // read it; change it only through what follows
      broken,
      save,
      resume,
      jump,
      // kept: the number of the kept surah being read, or null for the main reading
      placeOf: (kept) => (kept === null ? data.place : keptOf(kept).at),
      turned(kept, place) {
        if (kept === null) data.place = place;
        else Object.assign(keptOf(kept), { at: place, day: today() });
        save();
      },
      openKept(s) {
        Object.assign(keptOf(s), { at: resume(s), day: today() });
        save();
      },
      star(s) {
        data.kept = keptOf(s) ? data.kept.filter((k) => k.s !== s) : [...data.kept, { s, at: startOf(s), day: null }];
        save();
      },
      setSize(size) {
        data.size = size;
        save();
      },
      setTurn(turn) {
        data.turn = turn;
        save();
      },
      addMark(at) {
        data.marks = [{ at, t: Date.now() }, ...data.marks];
        save();
      },
      removeMarks(gone) {
        data.marks = data.marks.filter((m) => !gone.includes(m));
        save();
      },
      putBack(mark) {
        data.marks = [...data.marks, mark].sort((a, b) => b.t - a.t);
        save();
      },
      // a page stood long enough in view: its words are [from, to)
      count(from, to, main) {
        const day = today();
        if (data.today.day !== day) data.today = { day, words: [] };
        if (to - from - within(data.today.words, from, to) >= (to - from) * NEW_PART) data.days[day] = (data.days[day] ?? 0) + 1;
        data.today.words = merge(data.today.words, [from, to]);
        // before the words below are added: a new date's plan starts from what was read before it
        if (data.plan && data.plan.day !== day) Object.assign(data.plan, { day, words: data.round });
        if (main) {
          data.round = merge(data.round, [from, to]);
          data.since = true;
        }
        save();
      },
      read,
      wordsIn: (from, to) => within(data.round, from, to),
      // whole percent, rounded down; null when something was read but not yet 1%
      percent: () => (read() && read() * 100 < total ? null : Math.floor((read() * 100) / total)),
      done: () => read() * 100 >= total * FINISHED,
      pagesToday: () => data.days[today()] ?? 0,
      pagesThisWeek() {
        const now = new Date();
        let n = 0;
        for (let back = (now.getDay() - WEEK_START + 7) % 7; back >= 0; back -= 1) {
          n += data.days[dateOf(new Date(now.getFullYear(), now.getMonth(), now.getDate() - back))] ?? 0;
        }
        return n;
      },
      finish() {
        data.finished.push(today());
        Object.assign(data, { round: [], earlier: null, since: false, place: [1, 1, 0], plan: null });
        save();
      },
      setPaper(paper) {
        data.paper = paper;
        save();
      },
      today,
      plan,
      offers: () => ({ month: addDays(today(), MONTH_PLAN - 1), ramadan: ramadan(today()) }),
      // null: no plan. The date it already has is left alone, so that the day's target does not move.
      setPlan(by) {
        if (by !== null && data.plan?.by === by) return;
        data.plan = by === null ? null : { by, day: today(), words: data.round };
        save();
      },
      canMove,
      movePlan(n) {
        if (!canMove(n)) return;
        data.plan.by = addDays(data.plan.by, n);
        save();
      },
      // Forgets this round; returns what puts it back.
      restart() {
        const { round, place, earlier, since } = data;
        const copy = { day: data.plan.day, words: data.plan.words };
        const left = pageOf(place) === 1 ? earlier : place;
        Object.assign(data, { round: [], place: [1, 1, 0], earlier: left && pageOf(left) !== 1 ? left : null, since: false });
        Object.assign(data.plan, { day: today(), words: [] });
        save();
        return () => {
          Object.assign(data, { round, place, earlier, since });
          if (data.plan) Object.assign(data.plan, copy);
          save();
        };
      },
      // month from 0. blank: the empty places before the 1st.
      month(year, month) {
        const blank = (new Date(year, month, 1).getDay() - WEEK_START + 7) % 7;
        const days = Array.from({ length: new Date(year, month + 1, 0).getDate() }, (_, i) => {
          const date = dateOf(new Date(year, month, i + 1));
          return { date, pages: data.days[date] ?? 0, finished: data.finished.includes(date) };
        });
        return { blank, days };
      },
      // the date of the first reading or finish; today when there is none
      firstDay: () => [...Object.keys(data.days).filter((d) => data.days[d]), ...data.finished, today()].sort()[0],
    };
  }

  globalThis.Record = { open };
})();
