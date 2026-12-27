"""The plan to finish by a date, the reading calendar and the cream page. Pages, targets, percent and
month layouts are worked out here from quran.json, layout.json and Python's calendar, never taken from the app."""

# ruff: noqa: F811 (pytest fixtures imported by name)

import calendar
import io
import math
from datetime import date, datetime, timedelta

import pytest
from PIL import Image
from test_home import (  # noqa: F401  (home is a fixture)
    FRIDAY,
    FULL,
    GOOD,
    LOCAL,
    LOOK,
    TOTAL,
    again,
    first_of,
    go,
    go_home,
    home,
    later,
    merged,
    name,
    page_of,
    pages,
    read,
    record_of,
    span,
    text,
    turn_on,
)
from test_reader import (  # noqa: F401  (browser and open_app are fixtures)
    ASSETS,
    SIZES,
    at,
    browser,
    drag,
    open_app,
    state,
    tap,
)

CREAM, WHITE = (0xFB, 0xF3, 0xE4), (255, 255, 255)

TODAY = FRIDAY.date()


def on(y, m, d, hour=10, minute=0, second=0):
    return datetime(y, m, d, hour, minute, second, tzinfo=LOCAL)


def long_date(d):
    return f"{d.day} {d:%B %Y}"


def pages_in(spans, size="11"):
    """Pages at least half of whose words are in the ranges."""
    done = {i for a, b in spans for i in range(a, b)}
    n = 0
    for page in range(1, pages(size) + 1):
        a, b = span(page, size)
        n += sum(1 for w in range(a, b) if w in done) * 2 >= b - a
    return n


def target(start, today, by, size="11"):
    return math.ceil((pages(size) - pages_in(start, size)) / ((by - today).days + 1))


def today_line(done, want):
    unit = "page" if want == 1 else "pages"
    if done >= want:
        return "Today's page is done" if want == 1 else f"Today's {want} pages are done"
    return f"Today: {done} of {want} {unit}"


def line(page):
    """The first of Home's lines about pages."""
    return text(page, "#days").split("\n")[0]


def plan_of(by, day=TODAY, words=()):
    return {"by": str(by), "day": str(day), "words": [list(w) for w in words]}


def open_plan(page):
    if not page.is_visible("#continue"):
        go_home(page) if page.is_visible("#view") else tap(page, "#list nav button")
    tap(page, "#to-settings")
    tap(page, "#plan-button")


def choose(page, which):
    open_plan(page)
    tap(page, f'[data-plan="{which}"]')
    tap(page, "#list nav button")


def marked(page):
    return page.evaluate(
        "[...document.querySelectorAll('[data-plan][aria-pressed=true]')].map((b) => b.dataset.plan)"
    )


def read_pages(page, n):
    for _ in range(n):
        read(page)
        turn_on(page)


# ---------- the worked example, then the counting ----------


def test_worked_example(home):
    assert pages("11") == 1456
    page = home(clock=FRIDAY)
    choose(page, "month")
    assert line(page) == "Today: 0 of 49 pages"
    tap(page, "#continue")
    read_pages(page, 3)
    go_home(page)
    assert line(page) == "Today: 3 of 49 pages"
    assert text(page, "#days").split("\n")[1] == "3 pages this week"
    page = again(home, page, clock=FRIDAY + timedelta(days=1))
    assert line(page) == "Today: 0 of 51 pages"
    tap(page, "#continue")
    read(page)
    go_home(page)
    assert line(page) == "Today: 1 of 51 pages"


def test_the_target_stays_while_the_reader_reads(home):
    by = TODAY + timedelta(days=999)
    read_before = [span(n) for n in range(1, pages() - 2000 // 999)]
    done = merged(read_before)
    page = home(state={"round": done, "plan": plan_of(by, words=done)}, clock=FRIDAY)
    assert line(page) == "Today: 0 of 1 page"
    go(page, first_of(pages() - 1))
    read(page)
    go_home(page)
    assert line(page) == "Today's page is done"

    by = TODAY + timedelta(days=29)
    page = home(state={"plan": plan_of(by)}, clock=FRIDAY)
    want = target([], TODAY, by)
    tap(page, "#continue")
    read_pages(page, want - 1)
    go_home(page)
    assert line(page) == f"Today: {want - 1} of {want} pages"
    tap(page, "#continue")
    read_pages(page, 1)
    go_home(page)
    assert line(page) == f"Today's {want} pages are done"
    tap(page, "#continue")
    read_pages(page, 1)
    go_home(page)
    assert line(page) == f"Today's {want} pages are done"


def test_missed_days_are_spread_over_the_days_left(home):
    by = TODAY + timedelta(days=9)
    done = [span(n) for n in range(1, 101)]
    state_ = {"round": merged(done), "plan": plan_of(by, words=merged(done[:50]))}
    page = home(state=state_, clock=FRIDAY + timedelta(days=4))
    day = TODAY + timedelta(days=4)
    assert line(page) == today_line(0, target(done, day, by))
    words = page.inner_text("#home").lower()
    assert not [w for w in ("miss", "behind", "late", "fail") if w in words]


def test_the_last_day_and_the_day_after(home):
    by = TODAY + timedelta(days=1)
    page = home(state={"plan": plan_of(by)}, clock=FRIDAY + timedelta(days=1))
    assert line(page) == f"Today: 0 of {pages()} pages"
    page = home(state={"plan": plan_of(by)}, clock=FRIDAY + timedelta(days=2))
    assert text(page, "#days") == "0 pages today, 0 this week"
    open_plan(page)
    assert marked(page) == ["none"]
    assert not page.is_visible("#plan-by")
    page.evaluate("App.back()")
    tap(page, "#to-settings")
    assert text(page, "#plan-button") == "No plan"


def test_nothing_left_to_read_is_quiet(home):
    by = TODAY + timedelta(days=5)
    state_ = {"round": [[0, TOTAL]], "plan": plan_of(by, words=[[0, TOTAL]])}
    page = home(state=state_, clock=FRIDAY)
    assert text(page, "#days") == "0 pages today, 0 this week"


def test_a_page_finished_after_midnight_counts_for_the_new_day(home):
    by = TODAY + timedelta(days=29)
    page = home(state={"plan": plan_of(by)}, clock=on(2026, 12, 25, 23, 59, 53))
    tap(page, "#continue")
    read(page)
    go_home(page)
    tomorrow = TODAY + timedelta(days=1)
    assert line(page) == today_line(1, target([], tomorrow, by))
    assert state(page)["plan"] == plan_of(by, day=tomorrow)


def test_another_text_size_in_the_middle_of_the_day(home):
    by = TODAY + timedelta(days=12)
    start = [span(n) for n in range(30, 90)]
    now = merged([*start, *[span(n) for n in range(200, 231)]])
    state_ = {"round": now, "plan": plan_of(by, words=merged(start))}
    page = home(state=state_, clock=FRIDAY)
    seen = []
    for size in ("11", "9", "13"):
        tap(page, "#to-settings")
        tap(page, "#size-button")
        tap(page, f'#sheet button[data-size="{size}"]')
        tap(page, "#list nav button")
        done = pages_in(now, size) - pages_in(start, size)
        seen.append(today_line(done, target(start, TODAY, by, size)))
        assert line(page) == seen[-1], size
    assert len(set(seen)) == 3


def test_a_kept_surah_and_a_page_read_again_do_not_count(home):
    by = TODAY + timedelta(days=29)
    page = home(state={"plan": plan_of(by)}, clock=FRIDAY)
    tap(page, "#continue")
    read(page)
    go_home(page)
    before = line(page)
    assert before == today_line(1, target([], TODAY, by))
    tap(page, "#kept button")
    read_pages(page, 2)
    go_home(page)
    assert line(page) == before
    tap(page, "#continue")
    read(page)
    go_home(page)
    assert line(page) == before
    # the next day the page read before is read again: it is not new
    page = again(home, page, clock=FRIDAY + timedelta(days=1))
    tap(page, "#continue")
    read(page)
    go_home(page)
    assert line(page).startswith("Today: 0 of ")


# ---------- the plan screen ----------


def test_the_end_of_ramadan_by_the_saudi_calendar(home):
    page = home(clock=FRIDAY)
    for today, by in [
        ((2026, 12, 25), date(2027, 3, 8)),
        ((2027, 3, 8), date(2027, 3, 8)),
        ((2027, 3, 9), date(2028, 2, 25)),
        ((2030, 1, 1), date(2030, 2, 2)),
        ((2030, 2, 3), date(2031, 1, 23)),
    ]:
        page.clock.set_system_time(on(*today))
        open_plan(page)
        assert text(page, "#ramadan") == (
            f"{long_date(by)}. The moon decides, so you can change the date."
        ), today
        tap(page, '[data-plan="ramadan"]')
        assert state(page)["plan"]["by"] == str(by), today
        assert marked(page) == ["ramadan"]
        tap(page, "#list nav button")


def test_the_plan_screen_and_the_three_choices(home):
    page = home(clock=FRIDAY)
    tap(page, "#to-settings")
    assert page.inner_text("#list .scroll").index("Page turning") < page.inner_text(
        "#list .scroll"
    ).index("Text size")
    heads = page.locator("#list h2").all_inner_texts()
    assert heads == [
        "Page turning",
        "Text size",
        "Page colour",
        "Finish by a date",
        "Phone's home screen",
        "Credits",
    ]
    assert text(page, "#plan-button") == "No plan"
    tap(page, "#plan-button")
    assert text(page, "#list h1").replace("\n", " ") == "Finish by a date"
    assert page.locator("[data-plan]").all_inner_texts() == [
        "No plan",
        "In 30 days",
        "By the end of Ramadan",
    ]
    assert marked(page) == ["none"] and not page.is_visible("#plan-by")
    tap(page, '[data-plan="month"]')
    by = TODAY + timedelta(days=29)
    assert marked(page) == ["month"]
    assert text(page, "#plan-by") == f"Finish by {long_date(by)}"
    assert text(page, "#plan-pages") == f"{target([], TODAY, by)} pages a day"
    assert not page.is_visible("#restart") and not page.is_visible("#undo")
    page.evaluate("App.back()")
    tap(page, "#to-settings")
    assert text(page, "#plan-button") == f"By {long_date(by)}"
    tap(page, "#plan-button")
    tap(page, '[data-plan="none"]')
    assert marked(page) == ["none"] and not page.is_visible("#plan-by")
    assert state(page)["plan"] is None


def test_one_page_a_day(home):
    by = TODAY + timedelta(days=400)
    start = [[0, TOTAL * 9 // 10]]
    page = home(state={"plan": plan_of(by, words=start), "round": start}, clock=FRIDAY)
    assert target(start, TODAY, by) == 1
    open_plan(page)
    assert text(page, "#plan-pages") == "1 page a day"
    assert marked(page) == []


def test_choosing_the_marked_plan_again_keeps_the_day(home):
    by = TODAY + timedelta(days=29)
    page = home(state={"plan": plan_of(by)}, clock=FRIDAY)
    tap(page, "#continue")
    read(page)
    go_home(page)
    choose(page, "month")
    assert line(page) == today_line(1, target([], TODAY, by))


def test_a_new_plan_starts_from_now(home):
    page = home(clock=FRIDAY)
    tap(page, "#continue")
    read_pages(page, 2)
    go_home(page)
    choose(page, "month")
    done = merged([span(1), span(2)])
    assert line(page) == today_line(0, target(done, TODAY, TODAY + timedelta(days=29)))


@pytest.mark.parametrize(
    "today",
    [date(2028, 2, 28), date(2026, 12, 31), date(2027, 4, 30)],
    ids=str,
)
def test_one_day_earlier_and_later(home, today):
    clock = on(today.year, today.month, today.day)
    start = plan_of(today, day=today - timedelta(days=1), words=[[0, 5]])
    page = home(state={"plan": start, "round": [[0, 900]]}, clock=clock)
    open_plan(page)
    assert page.is_disabled("#earlier-day") and page.is_enabled("#later-day")
    for n, button in zip(
        (1, 2, 3, 2, 1, 0), ["#later-day"] * 3 + ["#earlier-day"] * 3, strict=True
    ):
        tap(page, button)
        plan = state(page)["plan"]
        by = today + timedelta(days=n)
        assert plan == start | {"by": str(by)}
        assert text(page, "#plan-by") == f"Finish by {long_date(by)}"
        assert text(page, "#plan-pages").startswith(f"{target([[0, 900]], today, by)} ")
    assert page.is_disabled("#earlier-day")


def test_the_farthest_date(home):
    by = TODAY + timedelta(days=399)
    page = home(state={"plan": plan_of(by)}, clock=FRIDAY)
    open_plan(page)
    tap(page, "#later-day")
    assert state(page)["plan"]["by"] == str(TODAY + timedelta(days=400))
    assert page.is_disabled("#later-day") and page.is_enabled("#earlier-day")


READER = {
    "place": [18, 1, 0],
    "earlier": [36, 1, 0],
    "since": True,
    "round": [[0, TOTAL * 11 // 100 + 10]],
}


def test_start_from_the_beginning_then_undo(home):
    by = TODAY + timedelta(days=29)
    state_ = READER | {"plan": plan_of(by, words=[[0, 100]])}
    page = home(state=state_, clock=FRIDAY)
    tap(page, "#kept button")  # a saved record, as the app itself writes it
    go_home(page)
    open_plan(page)
    assert text(page, "#plan-read") == (
        "You have read 11% of the Quran. The plan goes on from there."
    )
    assert text(page, "#restart") == "Start from the beginning instead"
    before = state(page)
    tap(page, "#restart")
    record = state(page)
    assert record["round"] == [] and record["place"] == [1, 1, 0]
    assert record["earlier"] == [18, 1, 0]
    assert record["plan"] == plan_of(by)
    assert text(page, "#plan-read") == "The plan starts at the beginning."
    assert text(page, "#plan-pages") == f"{target([], TODAY, by)} pages a day"
    assert not page.is_visible("#restart") and text(page, "#undo") == "Undo"
    tap(page, "#undo")
    assert state(page) == before
    assert text(page, "#restart") == "Start from the beginning instead"


def test_start_from_the_beginning_without_undo(home):
    by = TODAY + timedelta(days=29)
    page = home(state=READER | {"plan": plan_of(by)}, clock=FRIDAY)
    open_plan(page)
    tap(page, "#restart")
    tap(page, "#list nav button")
    assert state(page)["round"] == []
    assert text(page, "#earlier") == (
        f"Earlier place: {name(18)}, page {page_of([18, 1, 0])}"
    )
    assert text(page, "#continue").endswith("Start reading")
    open_plan(page)
    assert not page.is_visible("#undo") and not page.is_visible("#plan-read")


def test_the_place_on_the_first_page_is_not_an_earlier_place(home):
    state_ = {
        "place": [1, 3, 0],
        "round": [[0, 10]],
        "plan": plan_of(TODAY + timedelta(days=3)),
    }
    page = home(state=state_, clock=FRIDAY)
    open_plan(page)
    assert text(page, "#plan-read") == (
        "You have read less than 1% of the Quran. The plan goes on from there."
    )
    tap(page, "#restart")
    assert state(page)["earlier"] is None
    # on the first page: the earlier place already kept stays
    page = home(state=state_ | {"earlier": [18, 1, 0]}, clock=FRIDAY)
    open_plan(page)
    tap(page, "#restart")
    assert state(page)["earlier"] == [18, 1, 0]


def test_finishing_ends_the_plan(home):
    state_ = {
        "place": first_of(pages()),
        "round": [[0, TOTAL * 95 // 100]],
        "plan": plan_of(TODAY + timedelta(days=29)),
    }
    page = home(state=state_, clock=FRIDAY)
    tap(page, "#continue")
    drag(page, 250, 0)
    later(page, 300)
    tap(page, "#end-yes")
    go_home(page)
    assert state(page)["plan"] is None
    assert text(page, "#days") == "0 pages today, 0 this week"


# ---------- the record ----------

PLAN = plan_of(date(2027, 1, 20), words=[[0, 10]])
WRONG = {
    "paper-blue": {"paper": "blue"},
    "plan-by": {"plan": PLAN | {"by": "2027-02-30"}},
    "plan-day": {"plan": PLAN | {"day": "today"}},
    "plan-unsorted": {"plan": PLAN | {"words": [[20, 30], [0, 10]]}},
    "plan-no-words": {"plan": {"by": "2027-01-20", "day": "2026-12-25"}},
    "plan-number": {"plan": 30},
}


@pytest.mark.parametrize("case", WRONG)
def test_a_wrong_paper_or_plan_breaks_the_record(home, case):
    raw = record_of(GOOD | WRONG[case])
    page = home(store={"state": raw})
    assert page.evaluate("__store['state-broken']") == raw
    assert page.is_visible("text=Your saved place could not be read.")


def test_a_record_from_before_opens_with_all_it_holds(home):
    page = home(store={"state": record_of(GOOD)}, clock=FRIDAY)
    assert not page.is_visible("#notice")
    assert text(page, "#days") == "6 pages today, 6 this week"
    tap(page, "#continue")
    read(page)
    record = state(page)
    assert record["paper"] == "white" and record["plan"] is None
    for key in ("kept", "earlier", "finished"):
        assert record[key] == GOOD[key], key
    assert record["place"] == [2, 5, 0] and record["size"] == "9"


# ---------- the calendar ----------


def shown_month(page):
    return page.evaluate("""() => ({
      title: document.getElementById('month').textContent,
      head: [...document.querySelectorAll('#list th')].map((t) => [t.textContent, t.getAttribute('aria-label')]),
      weeks: [...document.querySelectorAll('#list tbody tr')].map((tr) => [...tr.cells].map((td) =>
        ({ n: td.textContent, label: td.getAttribute('aria-label'), mark: td.className,
           ground: getComputedStyle(td).backgroundColor, weight: getComputedStyle(td).fontWeight,
           outline: getComputedStyle(td).outlineStyle }))),
      lines: [...document.querySelectorAll('#month-lines p')].filter((p) => p.checkVisibility()).map((p) => p.textContent),
      before: document.getElementById('month-before').disabled,
      after: document.getElementById('month-after').disabled,
      top: document.getElementById('month-before').getBoundingClientRect().top,
    })""")


DAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def check_month(got, y, m, days, finished, today):
    assert got["title"] == f"{calendar.month_name[m]} {y}"
    assert got["head"] == [[d[0], d] for d in DAYS]
    assert len(got["weeks"]) == 6 and all(len(w) == 7 for w in got["weeks"])
    monday_first, n_days = calendar.monthrange(y, m)
    first = (monday_first + 1) % 7
    cells = [c for week in got["weeks"] for c in week]
    assert [c["n"] for c in cells] == [""] * first + [
        str(d) for d in range(1, n_days + 1)
    ] + [""] * (42 - first - n_days), (y, m)
    total, count, coloured = 0, 0, False
    for d in range(1, n_days + 1):
        cell, day = cells[first + d - 1], date(y, m, d)
        pages_, done = days.get(str(day), 0), str(day) in finished
        said = (
            f"{pages_} {'page' if pages_ == 1 else 'pages'}" if pages_ else "no reading"
        )
        want = f"{d} {calendar.month_name[m]}, {said}" + (
            ", finished the Quran" if done else ""
        )
        assert cell["label"] == want
        ground = (
            "rgb(122, 31, 31)"
            if done
            else "rgb(227, 196, 154)"
            if pages_
            else "rgba(0, 0, 0, 0)"
        )
        assert cell["ground"] == ground, want
        assert cell["weight"] == ("700" if done or pages_ else "400"), want
        assert cell["outline"] == ("solid" if day == today else "none"), want
        total += pages_
        count += pages_ > 0
        coloured |= bool(pages_ or done)
    lines = ["Coloured days are days you read."] if coloured else []
    lines.append(
        f"{count} {'day' if count == 1 else 'days'} read, {total} {'page' if total == 1 else 'pages'}"
        if count
        else "No reading in this month."
    )
    lines += [
        f"Finished the Quran on {int(f[8:])} {calendar.month_name[m]}"
        for f in finished
        if f.startswith(f"{y}-{m:02}")
    ]
    assert got["lines"] == lines, (y, m)


def test_the_months_against_pythons_calendar(home):
    today = date(2028, 3, 15)
    days = {
        "2027-03-31": 1,
        "2027-12-05": 6,
        "2027-12-31": 2,
        "2028-01-01": 3,
        "2028-02-29": 4,
        "2028-03-01": 5,
        "2028-03-15": 7,
        "2028-03-02": 0,
    }
    finished = ["2027-12-25", "2028-03-10"]
    page = home(state={"days": days, "finished": finished}, clock=on(2028, 3, 15))
    tap(page, "#to-calendar")
    assert text(page, "#list h1").replace("\n", " ") == "Reading calendar"
    months = [(2028, 3), (2028, 2), (2028, 1)] + [(2027, m) for m in range(12, 2, -1)]
    assert len(months) == 13
    for i, (y, m) in enumerate(months):
        got = shown_month(page)
        check_month(got, y, m, days, finished, today)
        assert got["after"] == (i == 0)
        assert got["before"] == (i == len(months) - 1)
        if i < len(months) - 1:
            tap(page, "#month-before")
    tap(page, "#month-after")
    check_month(shown_month(page), 2027, 4, days, finished, today)


def test_the_buttons_stay_where_they_are(home):
    finished = ["2026-05-01", "2026-05-02", "2026-05-03"]
    page = home(
        state={"days": {"2026-02-10": 1}, "finished": finished}, clock=on(2026, 8, 20)
    )
    tap(page, "#to-calendar")
    tops, weeks = [], []
    for _ in range(7):
        got = shown_month(page)
        tops.append(got["top"])
        weeks.append(sum(any(c["n"] for c in w) for w in got["weeks"]))
        if not got["before"]:
            tap(page, "#month-before")
    assert {4, 5, 6} <= set(weeks), weeks
    assert got["before"] and got["title"] == "February 2026"
    assert len(set(tops)) == 1, tops


def test_a_calendar_with_nothing_read(home):
    page = home(clock=FRIDAY)
    tap(page, "#to-calendar")
    got = shown_month(page)
    check_month(got, 2026, 12, {}, [], TODAY)
    assert got["before"] and got["after"]


def test_the_first_month_may_be_that_of_a_finish(home):
    page = home(
        state={"days": {"2026-12-01": 1}, "finished": ["2026-11-02"]}, clock=FRIDAY
    )
    tap(page, "#to-calendar")
    tap(page, "#month-before")
    assert shown_month(page)["before"]


@pytest.mark.parametrize(
    "button, screen", [("#to-calendar", "calendar"), ("#to-settings", "plan")]
)
def test_back_and_home_from_the_new_screens(home, button, screen):
    page = home()
    for leave in ("App.back()", "home"):
        tap(page, button)
        if screen == "plan":
            tap(page, "#plan-button")
        assert page.is_visible("#list")
        if leave == "home":
            tap(page, "#list nav button")
        else:
            assert page.evaluate(leave) is True
        assert page.is_visible("#continue") and not page.is_visible("#list")
    if screen == "calendar":
        tap(page, "#to-settings")
        assert not page.is_visible("#month-before")


# ---------- acceptance ----------


def test_acceptance(home):
    """A plan to the end of Ramadan shows one line on Home, a missed day spreads its pages over the days left,
    and the calendar shows the days read and the dates finished."""
    by = date(2027, 3, 8)
    page = home(state={"finished": ["2026-12-02"]}, clock=FRIDAY)
    tap(page, "#to-settings")
    tap(page, "#plan-button")
    tap(page, '[data-plan="ramadan"]')
    tap(page, "#list nav button")
    want = target([], TODAY, by)
    assert page.is_visible(f"text=Today: 0 of {want} pages")
    tap(page, "#continue")
    read_pages(page, 9)
    go_home(page)
    assert page.is_visible(f"text=Today: 9 of {want} pages")
    # a day missed
    page = again(home, page, clock=FRIDAY + timedelta(days=2))
    read_before = [span(n) for n in range(1, 10)]
    spread = target(read_before, TODAY + timedelta(days=2), by)
    assert page.is_visible(f"text=Today: 0 of {spread} pages")
    assert "miss" not in page.inner_text("#home").lower()
    tap(page, "#to-calendar")
    assert page.is_visible("text=December 2026")
    assert page.is_visible("text=1 day read, 9 pages")
    assert page.is_visible("text=Finished the Quran on 2 December")
    assert page.get_by_label("25 December, 9 pages").count() == 1
    assert page.get_by_label("26 December, no reading").count() == 1


# ---------- the cream page ----------


def set_paper(page, paper):
    tap(page, "#to-settings")
    tap(page, f'#list [data-paper="{paper}"]')
    assert page.get_attribute(f'#list [data-paper="{paper}"]', "aria-pressed") == "true"
    tap(page, "#list nav button")


def pixel(page, x, y):
    shot = page.screenshot(clip={"x": x, "y": y, "width": 1, "height": 1})
    return Image.open(io.BytesIO(shot)).convert("RGB").getpixel((1, 1))


def inside(page, selector, dx=4, dy=4):
    box = page.locator(selector).first.bounding_box()
    return pixel(page, box["x"] + dx, box["y"] + dy)


def plate(page):
    """Two points of the heading's panel, the name taken away."""
    page.evaluate(
        "document.querySelector('.leaf[data-k=\"0\"] .row.head .line').style.visibility = 'hidden'"
    )
    r = page.evaluate(
        """(() => { const e = document.querySelector('.leaf[data-k="0"] .row.head'); const b = e.getBoundingClientRect();
          return { x: b.left, y: b.top, w: b.width, h: b.height, em: parseFloat(getComputedStyle(e).fontSize) }; })()"""
    )
    y = r["y"] + r["h"] / 2
    return [pixel(page, r["x"] + r["w"] / 2, y), pixel(page, r["x"] + 1.4 * r["em"], y)]


def check_grounds(page, colour):
    assert inside(page, "#home", 2, 2) == colour, "home"
    assert inside(page, "#earlier") == colour
    tap(page, "#to-surahs")
    assert inside(page, "#list .scroll", 2, 2) == colour, "list"
    assert inside(page, "input[type=search]", 6, 10) == colour, "search"
    assert inside(page, "#list h1", 2, 2) == colour
    tap(page, "#list nav button")
    go(page, [36, 1, 0])
    page.wait_for_timeout(300)
    assert inside(page, "header", 2, 2) == colour, "reading"
    assert inside(page, '.leaf[data-k="0"] .qpage', 1, 1) == colour, "page"
    assert plate(page) == [colour, colour], "heading plate"
    tap(page, "#text-size")
    assert inside(page, "#sheet", 6, 8) == colour, "sheet"
    page.evaluate("App.back()")
    go(page, first_of(pages()))
    drag(page, 250, 0)
    later(page, 300)
    assert inside(page, "#end", 8, 8) == colour, "dialog"
    page.evaluate("App.back()")
    go_home(page)


def test_cream_everywhere_and_back_to_white(home):
    page = home(state={"earlier": [18, 1, 0]}, clock=FRIDAY)
    check_grounds(page, WHITE)
    tap(page, "#to-settings")
    assert page.locator("#list [data-paper]").all_inner_texts() == ["White", "Cream"]
    tap(page, "#list nav button")
    go(page, [1, 1, 0])  # the main place where it was, for the earlier place to show
    go_home(page)
    set_paper(page, "cream")
    assert state(page)["paper"] == "cream"
    page.evaluate("document.getElementById('earlier').hidden = false")
    check_grounds(page, CREAM)
    page = again(home, page, clock=FRIDAY)
    assert inside(page, "#home", 2, 2) == CREAM, "the choice survives"
    set_paper(page, "white")
    assert inside(page, "#home", 2, 2) == WHITE


CONTRAST = """() => {
  const rgb = (s) => s.match(/[\\d.]+/g).map(Number);
  const light = (c) => {
    const [r, g, b] = c.map((v) => (v / 255 <= 0.04045 ? v / 255 / 12.92 : (((v / 255 + 0.055) / 1.055) ** 2.4)));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ground = (el) => {
    for (let e = el; e; e = e.parentElement) {
      const c = rgb(getComputedStyle(e).backgroundColor);
      if (c.length === 3 || c[3] === 1) return c.slice(0, 3);
    }
    return [255, 255, 255];
  };
  const root = document.querySelector('dialog[open]') ?? document.body;
  const bad = [];
  let seen = 0;
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node; (node = walk.nextNode());) {
    const el = node.parentElement;
    if (!node.textContent.trim() || !el.checkVisibility() || el.closest('script, dialog:not([open])')) continue;
    const color = rgb(getComputedStyle(el).color);
    const under = ground(el);
    const fg = color.slice(0, 3).map((v, i) => v * (color[3] ?? 1) + under[i] * (1 - (color[3] ?? 1)));
    const [hi, lo] = [light(fg), light(under)].sort((a, b) => b - a);
    seen += 1;
    if ((hi + 0.05) / (lo + 0.05) < 7) bad.push(`${node.textContent.trim().slice(0, 25)} ${((hi + 0.05) / (lo + 0.05)).toFixed(1)}`);
  }
  return { bad, seen };
}"""


def test_contrast_on_cream(home):
    state_ = FULL | {
        "paper": "cream",
        "plan": plan_of(TODAY),
        "finished": ["2026-12-02"],
    }
    page = home(state=state_, clock=FRIDAY)

    def check(screen):
        got = page.evaluate(CONTRAST)
        assert got["seen"] > 0 and got["bad"] == [], screen

    # .qframe paints the paper as an image over a tan ground colour: say so to the check
    page.add_style_tag(content=".qframe { background: var(--paper) !important }")
    check("home")
    tap(page, "#to-calendar")
    check("calendar")
    tap(page, "#list nav button")
    tap(page, "#to-settings")
    check("settings")
    tap(page, "#plan-button")
    check("plan, earlier disabled")
    tap(page, "#restart")
    check("plan after restart")
    tap(page, "#list nav button")
    for which in ("surahs", "paras", "bookmarks"):
        tap(page, f"#to-{which}")
        check(which)
        tap(page, "#list nav button")
    tap(page, "#continue")
    check("reading")
    tap(page, "#text-size")
    check("sheet")


# ---------- fit ----------


def looks_right(page, screen):
    got = page.evaluate(LOOK)
    assert got["seen"] > 0 and got["bad"] == [], screen


@pytest.mark.parametrize(
    "width, height, zoom",
    [
        (411, 866, 100),
        (411, 816, 100),
        (360, 740, 100),
        (411, 866, 130),
        (360, 740, 130),
    ],
)
def test_the_new_screens_fit(home, width, height, zoom):
    days = {f"2026-12-{d:02}": 30 for d in range(1, 26)}
    state_ = FULL | {
        "days": days,
        "finished": ["2026-12-02", "2026-12-20"],
        "plan": plan_of(TODAY + timedelta(days=29)),
    }
    page = home(state=state_, size=(width, height), clock=FRIDAY)
    page.evaluate(f"document.documentElement.style.fontSize = '{zoom}%'")
    looks_right(page, "home with a plan")
    tap(page, "#to-calendar")
    looks_right(page, "calendar")
    page.evaluate("document.querySelector('#list .scroll').scrollTop = 1e6")
    looks_right(page, "calendar end")
    tap(page, "#list nav button")
    tap(page, "#to-settings")
    looks_right(page, "settings")
    page.evaluate("document.querySelector('#list .scroll').scrollTop = 1e6")
    looks_right(page, "settings end")
    tap(page, "#plan-button")
    for button in (None, "#restart", '[data-plan="ramadan"]', '[data-plan="none"]'):
        if button:
            page.locator(button).tap()
        looks_right(page, f"plan {button}")
        page.evaluate("document.querySelector('#list .scroll').scrollTop = 1e6")
        looks_right(page, f"plan {button} end")


def test_home_with_a_plan_needs_no_scrolling(home):
    kept = [{"s": 36, "at": [36, 21, 0], "day": "2026-12-25"}]
    for size in SIZES:
        for finished in ([], ["2026-06-01"]):
            state_ = FULL | {
                "kept": kept,
                "size": size,
                "finished": finished,
                "plan": plan_of(TODAY + timedelta(days=29), words=FULL["round"]),
            }
            page = home(state=state_, size=(411, 816), clock=FRIDAY)
            assert page.is_visible("#earlier") and line(page).startswith("Today: ")
            assert page.is_visible("#to-calendar")
            over = page.evaluate(
                "(() => { const e = document.querySelector('#home .scroll'); return e.scrollHeight - e.clientHeight; })()"
            )
            assert over <= 0, (size, finished, over)
