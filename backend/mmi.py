"""MMI in the terminal: short answers from the MMI that is running on this computer.

It only reads. Every answer comes from the same place as the app's pages, through `Asked.get`, and nothing here can
change what you saved or place a trade. Setting up the command itself is in shortcut.py, and `mmi doctor` in doctor.py.
Only Python's own library is used, so that an answer takes a moment and not seconds.
"""

import argparse
import contextlib
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, build_opener

import doctor
import shortcut
import versions

PORTS = range(8000, 8010)  # as in launch.py
SHORTEST = 12  # letters of a name that still say something
READABLE = 88  # letters in a line of text. Tables may be wider.
PATIENCE = 180  # seconds. The first look at a company can take a while.
DOTS = "\u2022\u2022\u2022"
DASH = "-"
NOT_RUNNING = 'MMI is not running. Start it with its Start MMI file, or type "mmi start".'
FALL, RISE, BOLD, FAINT, NEW = "38;5;166", "38;5;32", "1", "2", "38;5;136"  # the app's colours
SPANS = {"1m": 30, "6m": 182, "1y": 365, "5y": 1826, "10y": 3652, "all": None}
PAGES = {
    "market": "/", "watchlist": "/watchlist", "portfolio": "/portfolio", "goals": "/portfolio?view=goals",
    "practice": "/practice", "replay": "/practice/replay", "compare": "/compare", "alerts": "/alerts",
    "guide": "/guide", "settings": "/settings", "status": "/status",
}  # fmt: skip


class Problem(Exception):
    """The message is for the user."""


# --- Asking MMI -------------------------------------------------------------------------------------


def clean(value):
    """Names, news and notes come from elsewhere. Nothing in them may steer the terminal."""
    if isinstance(value, str):
        return "".join(" " if c in "\n\t" else c for c in value if c in "\n\t" or unicodedata.category(c)[0] != "C")
    if isinstance(value, list):
        return [clean(v) for v in value]
    return {k: clean(v) for k, v in value.items()} if isinstance(value, dict) else value


class Asked:
    def __init__(self, port: int):
        self.url = f"http://127.0.0.1:{port}"

    def get(self, path: str, seconds: float = PATIENCE, **query):
        """What MMI answers. Straight to this computer, whatever proxy the computer uses for the internet."""
        url = f"{self.url}/api/{path}" + (f"?{urlencode(query, doseq=True)}" if query else "")
        try:
            with build_opener(ProxyHandler({})).open(url, timeout=seconds) as answer:
                return clean(json.load(answer))
        except HTTPError as exc:
            said = None
            with contextlib.suppress(ValueError, AttributeError):
                said = json.load(exc).get("detail")
            said = clean(said) if isinstance(said, str) and exc.code < 500 else None
            raise Problem(said or 'MMI had a problem with that. "mmi doctor" can say more.') from exc
        except TimeoutError as exc:
            raise Problem("MMI did not answer in time. Try again in a moment.") from exc
        except (OSError, ValueError) as exc:
            raise Problem('MMI stopped answering. "mmi doctor" can say more.') from exc


def answers(port: int) -> bool:
    try:
        return {"feeds", "sec"} <= set(Asked(port).get("status", seconds=3))
    except (Problem, TypeError, OverflowError):
        return False


def find() -> Asked | None:
    """The MMI that is running. MMI_PORT is for one that was started on a port of its own."""
    chosen = os.environ.get("MMI_PORT", "")
    ports = [int(chosen)] if chosen.isdecimal() else PORTS
    with ThreadPoolExecutor(len(ports)) as pool:
        return next((Asked(p) for p, yes in zip(ports, pool.map(answers, ports), strict=True) if yes), None)


def running() -> Asked:
    if found := find():
        return found
    raise Problem(NOT_RUNNING)


@contextlib.contextmanager
def patience():
    """Say something if an answer takes a while, and take it back."""
    if not sys.stderr.isatty():
        yield
        return
    said = threading.Event()

    def say():
        said.set()
        print("  Asking MMI. The first time can take a while.", end="", file=sys.stderr, flush=True)

    timer = threading.Timer(1.5, say)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()
        if said.is_set():
            print("\r" + " " * 48 + "\r", end="", file=sys.stderr, flush=True)


# --- Writing it down --------------------------------------------------------------------------------


class Page:
    """Lines and tables for a person. Colour only repeats what a sign or a word already says."""

    def __init__(self, hide: bool = False, color: bool = False, width: int = 100):
        self.hide, self.color, self.width = hide, color, width
        self.lines: list[str] = []

    def paint(self, text: str, how: str | None) -> str:
        return f"\033[{how}m{text}\033[0m" if self.color and how and text.strip() else text

    def say(self, text: str = "", how: str | None = None) -> None:
        """A sentence, broken between words where the window ends, or sooner so that it stays easy to read."""
        line, most = "", min(self.width, READABLE)
        for word in text.split(" "):
            if line and len(line) + 1 + len(word) > most:
                self.lines.append(self.paint(line, how))
                line = word
            else:
                line = f"{line} {word}" if line else word
        self.lines.append(self.paint(line, how))

    def title(self, text: str) -> None:
        if self.lines:
            self.lines.append("")
        self.say(text, BOLD)

    def table(self, head: list[str], rows: list[list], left: int = 1) -> None:
        """The first `left` columns hold words. The last of them gives way if the window is narrow, or goes."""
        cells = [[c if isinstance(c, tuple) else (c, None) for c in row] for row in rows]
        wide = [max(len(x) for x in [h, *(r[i][0] for r in cells)]) for i, h in enumerate(head)]
        over = sum(wide) + 2 * (len(wide) - 1) - self.width
        if over > 0:
            fits = wide[left - 1] - over
            if left > 1 and fits < SHORTEST:  # "Apple I..." helps nobody, and the symbol is still there
                head, *rows = ([*r[: left - 1], *r[left:]] for r in (head, *rows))
                return self.table(head, rows, left - 1)
            wide[left - 1] = max(SHORTEST, fits)

        def put(text: str, i: int) -> str:
            text = text if len(text) <= wide[i] else text[: wide[i] - 1].rstrip() + "\u2026"
            return text.ljust(wide[i]) if i < left else text.rjust(wide[i])

        if any(head):
            self.lines.append(self.paint("  ".join(put(h, i) for i, h in enumerate(head)).rstrip(), FAINT))
        for row in cells:
            self.lines.append("  ".join(self.paint(put(t, i), how) for i, (t, how) in enumerate(row)).rstrip())

    # The user's own amounts. `price` and `percent` are not hidden, as in the app.
    def dollars(self, value: float | None, plus: bool = False) -> str:
        return DASH if value is None else f"{sign(value, plus, 0)}${DOTS if self.hide else f'{abs(value):,.0f}'}"

    def count(self, value: float) -> str:
        return DOTS if self.hide else f"{value:,.4f}".rstrip("0").rstrip(".")

    def told(self, text: str) -> str:
        """A message that was written with amounts in it."""
        return re.sub(r"\$\d[\d,]*(\.\d+)?", f"${DOTS}", text) if self.hide else text

    def gain(self, value: float | None):
        return self.dollars(value, plus=True), tone(value, 0)

    def text(self) -> str:
        return "\n".join(line.rstrip() for line in self.lines)


def sign(value: float, plus: bool, digits: int) -> str:
    """Nothing in front of what rounds to zero."""
    return "" if not round(abs(value), digits) else "\u2212" if value < 0 else "+" if plus else ""


def tone(value: float | None, digits: int) -> str | None:
    return None if value is None or not round(value, digits) else FALL if value < 0 else RISE


def percent(value: float | None, digits: int = 1, plus: bool = False) -> str:
    return DASH if value is None else f"{sign(value, plus, digits)}{abs(value):,.{digits}f}%"


def change(value: float | None, digits: int = 1):
    return percent(value, digits, plus=True), tone(value, digits)


def price(value: float | None) -> str:
    return DASH if value is None else f"{sign(value, False, 2)}${abs(value):,.2f}"


def compact(value: float | None) -> str:
    if value is None:
        return DASH
    sizes = ((1e12, "T"), (1e9, "B"), (1e6, "M"))
    size, unit = next((s for s in sizes if abs(value) >= s[0]), (1, ""))
    n = abs(value) / size
    return f"{sign(value, False, 2)}${n:,.{0 if n >= 100 or not unit else 1 if n >= 10 else 2}f}{unit}"


def day(text: str, year: bool = True) -> str:
    d = dt.date.fromisoformat(text[:10])
    return f"{d:%b} {d.day}, {d.year}" if year else f"{d:%a}, {d:%b} {d.day}"


def month(text: str) -> str:
    return f"{dt.date.fromisoformat(f'{text[:7]}-01'):%B %Y}"


def moment(at: float) -> str:
    """When a price is from, in New York, where the market is."""
    try:
        from zoneinfo import ZoneInfo

        t = dt.datetime.fromtimestamp(at, ZoneInfo("America/New_York"))
    except (ImportError, KeyError):  # no list of time zones on this computer
        return f"{dt.datetime.fromtimestamp(at, dt.UTC):%b %d, %H:%M} UTC"
    return f"{t:%b} {t.day}, {t.hour % 12 or 12}:{t:%M %p} New York time"


def first_up(text: str) -> str:
    return text[:1].upper() + text[1:]


def plural(n: int, one: str, more: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else more or one + 's'}"


def draw(values: list[float], width: int, height: int = 8) -> list[str]:
    """A line of small dots. A letter's place holds two of them across and four down."""
    across, down = 2 * width, 4 * height
    low, high = min(values), max(values)
    level = [round((v - low) / ((high - low) or 1) * (down - 1)) for v in values]
    at = [level[round(i * (len(level) - 1) / (across - 1))] for i in range(across)]
    marks = (0x01, 0x02, 0x04, 0x40), (0x08, 0x10, 0x20, 0x80)
    grid = [[0] * width for _ in range(height)]
    for x, y in enumerate(at):
        before = at[x - 1] if x else y
        for step in range(min(before, y), max(before, y) + 1) if before != y else (y,):
            if step != before or before == y:
                row = down - 1 - step
                grid[row // 4][x // 2] |= marks[x % 2][row % 4]
    return ["".join(chr(0x2800 + c) if c else " " for c in line) for line in grid]


# --- The commands. Each asks for `data`, which --json prints as it is, and writes it down ------------


def scope(mmi: Asked, name: str | None) -> str:
    """An account's name, or a person's, as the app's address calls it."""
    if not name:
        return "all"
    accounts = mmi.get("portfolio")["accounts"]
    for a in accounts:
        if a["name"].casefold() == name.casefold():
            return str(a["id"])
    for a in accounts:
        if a["owner"] and a["owner"].casefold() == name.casefold():
            return f"person:{a['owner']}"
    raise Problem(f"There is no account called {name}. You have: {', '.join(a['name'] for a in accounts)}.")


def portfolio(mmi: Asked, args) -> dict:
    return mmi.get("portfolio", **{"in": scope(mmi, args.account)})


def lately(p: Page, today: dict | None) -> None:
    if not today:
        return
    when = "Today" if today["now"] else f"On {day(today['day'], year=False)}"
    lost = "lost" if today["change"] < 0 else "gained"
    text = f"{when}, your investments {lost} {p.dollars(abs(today['change']))}, or {percent(abs(today['pct']), 2)}."
    if m := today["market"]:
        moved = "rose" if m["pct"] > 0 else "fell"
        text += f" {first_up(m['name'])} {moved} {percent(abs(m['pct']), 2)}."
    p.say(text)


def show_portfolio(p: Page, d: dict) -> None:
    if not d["holdings"]:
        total = d["together"]
        p.say(f"You have {p.dollars(total)} in cash and other things, and no shares." if total else NOTHING_OWNED)
        return
    p.title(f"Your portfolio: {p.dollars(d['together'])}")
    if t := d["total"]:
        gained = "lost" if t["gain"] < 0 else "gained"
        text = f"Your shares have {gained} {p.dollars(abs(t['gain']))} since {day(t['since'])}, dividends included."
        if t["yearly"] is not None:
            text += f" That is {percent(t['yearly'])} a year"
            m = d["market"]
            text += f". {first_up(m['name'])} made {percent(m['yearly'])}." if m and m["yearly"] is not None else "."
        p.say(text)
    lately(p, d["today"])
    p.say()
    rows = [
        [h["symbol"], h["name"], p.count(h["shares"]), price(h["price"]), change(h["change_pct"], 2),
         p.dollars(h["value"]), p.gain(h["gain"]), change(h["gain_pct"]), percent(h["weight"])]
        for h in d["holdings"]
    ]  # fmt: skip
    p.table(["", "", "Shares", "Price", "Day", "Value", "Gain", "", "Part"], rows, left=2)
    late = [h["symbol"] for h in d["holdings"] if h["old"]]
    if late:
        p.say(f"The price is out of date for {', '.join(late)}.", NEW)


NOTHING_OWNED = "Your portfolio is empty. Add what you own on the Portfolio page: mmi open portfolio"


def today(mmi: Asked, args) -> dict:
    with ThreadPoolExecutor(4) as pool:
        asked = {
            "portfolio": pool.submit(mmi.get, "portfolio"),
            "watchlist": pool.submit(mmi.get, "watchlist"),
            "alerts": pool.submit(mmi.get, "alerts"),
            "upcoming": pool.submit(mmi.get, "watchlist/upcoming"),
        }
        got = {k: v.result() for k, v in asked.items()}
    return {
        "today": got["portfolio"]["today"],
        "watchlist": got["watchlist"]["stocks"],
        "alerts": [a for a in got["alerts"]["items"] if not a["seen"]],
        "upcoming": got["upcoming"],
    }


def show_today(p: Page, d: dict) -> None:
    if t := d["today"]:
        p.title("What you own")
        lately(p, t)
        rows = [[r["symbol"], p.gain(r["change"]), change(r["pct"], 2)] for r in t["rows"][:6]]
        p.table(["", "", ""], rows)
        if len(t["rows"]) > 6:
            p.say(f"And {len(t['rows']) - 6} more: mmi portfolio", FAINT)
    if d["watchlist"]:
        p.title("What you follow")
        moved = sorted(d["watchlist"], key=lambda s: -abs(s["change_pct"] or 0))
        p.table(["", "", "", ""], [followed(s) for s in moved[:6]], left=2)
        if len(moved) > 6:
            p.say(f"And {len(moved) - 6} more: mmi watchlist", FAINT)
    if d["alerts"]:
        p.title("New messages")
        for a in d["alerts"][:5]:
            p.say(f"{day(a['at'], year=False)}: {p.told(a['text'])}")
        if len(d["alerts"]) > 5:
            p.say(f"And {len(d['alerts']) - 5} more: mmi alerts", FAINT)
    coming(p, d["upcoming"])
    if not p.lines:
        p.say("Nothing yet. Follow a stock or add what you own in MMI, and it shows up here: mmi open")


def followed(s: dict) -> list:
    return [s["symbol"], s["name"], price(s["price"]), change(s["change_pct"], 2)]


def coming(p: Page, u: dict) -> None:
    results = u["items"] or ([u["later"]] if u["later"] else [])
    rows = [(r["date"], f"{r['symbol']} results" + ("" if r["confirmed"] else " (expected)")) for r in results[:6]]
    if u["fed"] and u["fed"]["date"]:
        rows.append((u["fed"]["date"], "The Fed decides on interest rates"))
    if rows:
        p.title("Coming up")
        p.table(["", ""], [[day(date, year=False), what] for date, what in sorted(rows)], left=2)


def stock(mmi: Asked, args) -> dict:
    at = f"company/{quote(args.symbol)}"
    try:  # first, because nothing else is worth asking about a symbol that does not exist
        company = mmi.get(at)
    except Problem as exc:
        raise Problem(f"{exc}{meant(mmi, args.symbol)}") from exc

    def part(path: str, **query):
        try:
            return mmi.get(f"{at}/{path}", **query)
        except Problem:  # a new stock has no past, and a fund no results
            return None

    years = {"all": "all", "10y": "10"}.get(args.time, "5")
    with ThreadPoolExecutor(4) as pool:
        prices = pool.submit(part, "prices", years=years)
        returns, upcoming = pool.submit(part, "returns"), pool.submit(part, "upcoming")
        holdings = pool.submit(mmi.get, "portfolio").result()["holdings"]
        shown = prices.result()
        if shown and (days := SPANS[args.time]):
            since = (dt.date.fromisoformat(shown[-1]["date"]) - dt.timedelta(days=days)).isoformat()
            shown = [r for r in shown if r["date"] >= since]
        return {
            "company": company,
            "prices": shown,
            "returns": returns.result(),
            "upcoming": upcoming.result(),
            "owned": next((h for h in holdings if h["symbol"] == company["symbol"]), None),
        }


def meant(mmi: Asked, typed: str) -> str:
    """Whoever types a company's name wants its symbol."""
    with contextlib.suppress(Problem):
        if found := [f"{f['symbol']} ({f['name']})" for f in mmi.get("search", q=typed)[:3]]:
            *first, last = found
            return f" Did you mean {', '.join(first)}{' or ' if first else ''}{last}?"
    return ""


def show_stock(p: Page, d: dict) -> None:
    c = d["company"]
    p.title(f"{c['name']} ({c['symbol']})")
    p.say(", ".join(x for x in (c["exchange"], "a fund" if c["fund"] else c["industry"] or c["sector"]) if x), FAINT)
    moved, how = change(c["change_pct"], 2)
    p.lines.append(f"{p.paint(price(c['price']), BOLD)}  {p.paint(moved, how)}")
    if c["price_time"]:
        p.say(("An old price, from " if c["old"] else "From ") + moment(c["price_time"]), NEW if c["old"] else FAINT)
    shown = [r["close"] for r in d["prices"] or []]
    if len(shown) > 1:
        p.say()
        since = 100 * (shown[-1] / shown[0] - 1)
        for line in draw(shown, min(72, p.width - 11)):
            p.lines.append(p.paint(line, tone(since, 1)))
        text, _ = change(since)
        first = day(d["prices"][0]["date"])
        p.say(f"{text} since {first}, without dividends. Between {price(min(shown))} and {price(max(shown))}.")
    p.say()
    facts = [["Worth", compact(c["market_cap"])]] if c["market_cap"] else []
    pe = "it made a loss" if c["loss"] else f"{c['pe']:,.1f}" if c["pe"] else None
    facts += [["Price to earnings", pe]] if pe else []
    facts += [["Yearly fee", percent(c["fee"], 2)]] if c["fee"] is not None else []
    if c["low_52w"] and c["high_52w"]:
        facts.append(["Past year", f"{price(c['low_52w'])} to {price(c['high_52w'])}"])
    u = d["upcoming"]
    if u and u["date"]:
        facts.append(["Next results", day(u["date"]) + ("" if u["confirmed"] else " (expected)")])
    if o := d["owned"]:
        coin = c["symbol"].endswith("-USD") or "=" in c["symbol"]  # Bitcoin, Ether and gold have no shares
        owned = p.count(o["shares"]) + ("" if coin else " share" if o["shares"] == 1 else " shares")
        facts.append(["You own", f"{owned}, worth {p.dollars(o['value'])}"])
        facts.append(["Your gain", f"{p.dollars(o['gain'], plus=True)}, or {percent(o['gain_pct'], plus=True)}"])
    p.table(["", ""], facts, left=2)
    if d["returns"] and d["returns"]["rows"]:
        p.title("With dividends")
        rows = [[r["label"], change(r["stock"]), change(r["market"])] for r in d["returns"]["rows"]]
        p.table(["", c["symbol"], first_up(d["returns"]["market"])], rows)


def watchlist(mmi: Asked, args) -> dict:
    return mmi.get("watchlist")


def show_watchlist(p: Page, d: dict) -> None:
    if not d["stocks"]:
        p.say("Your watchlist is empty. Press Watch on a company's page: mmi open AAPL")
        return
    rows = [[*followed(s), change(s["month_pct"]), compact(s["market_cap"])] for s in d["stocks"]]
    p.table(["", "", "Price", "Day", "Month", "Worth"], rows, left=2)


def compare(mmi: Asked, args) -> dict:
    symbols = list(dict.fromkeys(args.symbols))
    if not 2 <= len(symbols) <= 5:
        raise Problem("Compare takes two to five different companies, such as: mmi compare KO PEP")
    with ThreadPoolExecutor(2) as pool:
        companies = pool.submit(mmi.get, "compare", tickers=symbols)
        past = pool.submit(mmi.get, "compare/past", tickers=symbols)
        out = {"companies": companies.result()}
        if wrong := [c["symbol"] for c in out["companies"] if c["error"]]:
            raise Problem(f"No data found for {', '.join(wrong)}.{meant(mmi, wrong[0])}")
        try:
            out["past"] = past.result()
        except Problem:
            out["past"] = None
    return out


def show_compare(p: Page, d: dict) -> None:
    companies = d["companies"]
    last = [c["annual"][-1] if c["annual"] else {} for c in companies]
    rows = [
        ["Price", *(price(c["price"]) for c in companies)],
        ["Last trading day", *(change(c["change_pct"], 2) for c in companies)],
        ["Worth", *(compact(c["market_cap"]) for c in companies)],
        ["Price to earnings", *("loss" if c["loss"] else f"{c['pe']:,.1f}" if c["pe"] else DASH for c in companies)],
        ["Sales, last year", *(compact(a.get("revenue")) for a in last)],
        ["Sales growth", *(change(a.get("revenue_growth")) for a in last)],
        ["Profit from each $100", *(money_of_100(a.get("net_margin")) for a in last)],
    ]
    p.table(["", *(c["symbol"] for c in companies)], rows)
    past = d["past"]
    if not past or not past["periods"]:
        return
    p.title("What $1,000 became, with dividends")
    names = {"year": "This year", "1y": "1 year", "5y": "5 years", "10y": "10 years", "20y": "20 years"}
    symbols = [c["symbol"] for c in companies] + ([past["fund"]] if past["fund"] else [])
    rows = []
    for key, of in past["periods"].items():
        found = [of["results"].get(s) for s in symbols]
        name = names.get(key) or f"Since {day(of['since'])}"
        rows.append([name, *(f"${r['worth']:,.0f}" if r else DASH for r in found)])
    p.table(["", *symbols], rows)
    if past["fund"] and past["fund"] not in (c["symbol"] for c in companies):
        p.say(f"{past['fund']} is {past['market']}.", FAINT)


def money_of_100(margin: float | None):
    return DASH if margin is None else (price(margin), FALL if margin < 0 else None)


STANDINGS = {
    "there": "You have the amount.",
    "over": "The month has passed.",
    "ahead": "On track.",
    "even": "It could go either way.",
    "behind": "Behind.",
}


def goals(mmi: Asked, args) -> list:
    return mmi.get("portfolio/goals/check")


def show_goals(p: Page, d: list) -> None:
    if not d:
        p.say("You have no goals yet. Add one on the Portfolio page: mmi open goals")
    for g in d:
        p.title(f"{g['name']}: {p.dollars(g['amount'])} by {month(g['until'])}")
        if g["have"] is None:
            p.say("What you have could not be worked out, because a price is missing.", NEW)
            continue
        rises = f", rising by {g['rise']:g}% a year" if g["monthly"] and g["rise"] else ""
        adds = f"add {p.dollars(g['monthly'])} a month{rises}"
        p.say(f"{STANDINGS[g['standing']]} You have {p.dollars(g['have'])} and {adds}.")
        for x in g["sums"]:
            way, what = "goes out" if x["amount"] < 0 else "comes in", f" ({x['name']})" if x["name"] else ""
            p.say(f"In {month(x['month'])}, {p.dollars(abs(x['amount']))} {way}{what}.")
        if r := g["result"]:
            got = f"Of all the starts since 1926, {percent(r['reached'], 0)} got there."
            p.say(f"{got} A poor result is {p.dollars(r['poor'])}, a middle one {p.dollars(r['middle'])}.")
    if any(g["result"] for g in d):
        p.say()
        p.say("An estimate, from US markets since 1926. The future can be worse.", FAINT)


def alerts(mmi: Asked, args) -> dict:
    return mmi.get("alerts")


def show_alerts(p: Page, d: dict) -> None:
    if d["prices"]:
        p.title("Waiting for a price")
        rows = [
            [a["symbol"], ("Rises to " if a["rises"] else "Falls to ") + price(a["price"]), a["words"] or "",
             f"now {price(a['now'])}"]
            for a in d["prices"]
        ]  # fmt: skip
        p.table(["", "", "", ""], rows, left=3)
    if d["items"]:
        p.title("Messages")
        for a in d["items"][:15]:
            new = "" if a["seen"] else " (new)"
            p.say(f"{day(a['at'], year=False)}{new}: {a['text']}", None if a["seen"] else NEW)
        if len(d["items"]) > 15:
            p.say(f"And {len(d['items']) - 15} older ones: mmi open alerts", FAINT)
    if not p.lines:
        p.say("No alerts yet. Set one on a company's page: mmi open AAPL")


def practice(mmi: Asked, args) -> dict:
    with ThreadPoolExecutor(2) as pool:
        account, rules = pool.submit(mmi.get, "practice"), pool.submit(mmi.get, "practice/rules")
        return {"account": account.result(), "rules": rules.result()["rules"]}


def show_practice(p: Page, d: dict) -> None:
    # Pretend money is not the user's own, so it is never hidden.
    show = Page()
    a = d["account"]
    if a["started"] and a["total"]:
        p.title(f"Practice account, pretend money: {show.dollars(a['total']['value'])}")
        text = f"You started with {show.dollars(a['start'])} on {day(a['started'])}."
        if a["market"] and a["market"]["value"]:
            text += f" In {a['market']['name']}, it would be {show.dollars(a['market']['value'])}."
        p.say(text)
        rows = [
            [h["symbol"], h["name"], show.count(h["shares"]), show.dollars(h["value"]), show.gain(h["gain"]),
             change(h["gain_pct"])]
            for h in a["holdings"]
        ]  # fmt: skip
        rows.append(["Cash", "", "", show.dollars(a["cash"]), "", ""])
        p.table(["", "", "Shares", "Value", "Gain", ""], rows, left=2)
        if a["waiting"]:
            p.say(f"{plural(len(a['waiting']), 'order is', 'orders are')} waiting.")
    for r in d["rules"]:
        p.title(f"{r['label']}, {r['symbol']}, pretend money")
        account = r["account"]
        if r["error"] or not account or not account["total"]:
            p.say(r["error"] or "It has not started yet.")
            continue
        text = f"Worth {show.dollars(account['total']['value'])} since {day(r['started'])}."
        if account["market"] and account["market"]["value"]:
            text += f" In {account['market']['name']}, it would be {show.dollars(account['market']['value'])}."
        p.say(text)
        if s := r["says"]:
            what = show.dollars(s["dollars"]) + " of" if s["dollars"] else show.count(s["shares"]) + " shares of"
            p.say(f"It says: {s['side']} {what} {r['symbol']}. {s['why']}", NEW)
    if not p.lines:
        p.say("You have no practice account yet. It takes a minute: mmi open practice")


def search(mmi: Asked, args) -> list:
    return mmi.get("search", q=" ".join(args.words)[:60])


def show_search(p: Page, d: list) -> None:
    if d:
        p.table(["", ""], [[f["symbol"], f["name"]] for f in d], left=2)
    else:
        p.say("Nothing found. Try a shorter part of the name.")


def check(mmi: None, args) -> list:
    return doctor.look(find())


def show_check(p: Page, d: list) -> None:
    marks = {"good": ("\u2713", RISE), "note": ("!", NEW), "bad": ("\u2717", FALL)}
    for c in d:
        mark, how = marks[c["state"]]
        before = len(p.lines)
        p.say(c["says"])
        p.lines[before] = f"{p.paint(mark, how)} {p.lines[before]}"
        p.lines[before + 1 :] = [f"  {line}" for line in p.lines[before + 1 :]]
    bad = sum(c["state"] == "bad" for c in d)
    p.say()
    notes = any(c["state"] == "note" for c in d)
    fine = "Nothing is broken. A line with ! is worth knowing." if notes else "Everything works."
    p.say(f"{plural(bad, 'problem')} to look at." if bad else fine, BOLD)


ANSWERS = {  # name: what to ask, how to write it down, and what to say about it
    "today": (today, show_today, "what moved, what is new and what comes next"),
    "portfolio": (portfolio, show_portfolio, "what you own, and how it is doing"),
    "stock": (stock, show_stock, "one company or fund, with a chart"),
    "compare": (compare, show_compare, "two to five companies side by side"),
    "watchlist": (watchlist, show_watchlist, "the stocks you follow"),
    "goals": (goals, show_goals, "whether your goals are on track"),
    "alerts": (alerts, show_alerts, "alerts that wait, and past messages"),
    "practice": (practice, show_practice, "your practice account and rules"),
    "search": (search, show_search, "find a company's symbol by its name"),
    "doctor": (check, show_check, "find out what is wrong with MMI"),
}
EXAMPLES = """examples:
  mmi stock AAPL --time 5y
  mmi compare KO PEP
  mmi portfolio --hide        amounts as dots, to show someone
  mmi stock AAPL --json       the same data, for a script

Nothing here can change what you saved, or place a trade.
"""


# --- Starting it ------------------------------------------------------------------------------------


def open_page(what: str | None) -> None:
    mmi = running()
    try:
        place = "" if not what else PAGES.get(what.lower()) or f"/company/{quote(symbol(what))}"
    except argparse.ArgumentTypeError as exc:
        raise Problem(f"{what} is not a page or a symbol. The pages are: {', '.join(PAGES)}.") from exc
    webbrowser.open(mmi.url + place)


def start() -> int:
    """As the Start MMI file does, without needing this window afterwards."""
    if found := find():
        webbrowser.open(found.url)
        print("MMI is already running. Opening it.")
        return 0
    env = versions.environment()
    env.pop("MMI_HOME", None)
    folder = versions.HOME / "backend"
    with contextlib.suppress(KeyboardInterrupt):
        return subprocess.run([str(shortcut.python()), "launch.py"], cwd=folder, env=env).returncode
    return 0


def stop() -> None:
    import background

    if problem := background.stop(running().url):
        raise Problem(problem)
    print("MMI has stopped.")


def set_up(add: bool) -> None:
    try:
        print(shortcut.add() if add else shortcut.remove())
    except shortcut.Cannot as exc:
        raise Problem(str(exc)) from exc


def symbol(text: str) -> str:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9.\-]{0,9}|GC=F", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a symbol. To find one by name: mmi search {text}")
    return re.sub(r"\.([A-Z])$", r"-\1", text.upper())  # BRK.B is BRK-B here, as in the app's search


def parser() -> argparse.ArgumentParser:
    out = argparse.ArgumentParser(
        prog="mmi",
        description="Short answers from the MMI that runs on this computer.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    out.add_argument("--version", action="version", version=f"MMI {doctor.version()}")
    commands = out.add_subparsers(dest="command", metavar="command", title="commands")
    for name, (_, _, about) in ANSWERS.items():
        one = commands.add_parser(name, help=about, description=f"{first_up(about)}.")
        how = one.add_mutually_exclusive_group()
        how.add_argument("--json", action="store_true", help="the data itself, for a script")
        if name in ("today", "portfolio", "stock", "goals"):
            how.add_argument("--hide", action="store_true", help="show your own amounts as dots")
        if name == "portfolio":
            one.add_argument("--account", metavar="NAME", help="one account, or one person's")
        if name == "stock":
            one.add_argument("symbol", type=symbol, help="such as AAPL")
            one.add_argument("--time", choices=SPANS, default="1y", type=str.lower, help="how far the chart goes back")
        if name == "compare":
            one.add_argument("symbols", type=symbol, nargs="+", metavar="symbol", help="such as KO PEP")
        if name == "search":
            one.add_argument("words", nargs="+", metavar="name", help="such as coca cola")
    one = commands.add_parser("open", help="open MMI in the browser")
    one.add_argument("page", nargs="?", help=f"a symbol, or {', '.join(PAGES)}")
    commands.add_parser("start", help="start MMI, or open the one that is running")
    commands.add_parser("stop", help="stop MMI")
    commands.add_parser("install", help='make "mmi" work in every terminal window')
    commands.add_parser("uninstall", help="take that away again")
    return out


def run(words: list[str] | None = None) -> int:
    parse = parser()
    args = parse.parse_args(words)
    if args.command is None:
        parse.print_help()
        return 0
    if args.command == "open":
        return open_page(args.page) or 0
    if args.command == "start":
        return start()
    if args.command == "stop":
        return stop() or 0
    if args.command in ("install", "uninstall"):
        return set_up(args.command == "install") or 0
    ask, show, _ = ANSWERS[args.command]
    with patience():
        data = ask(None if args.command == "doctor" else running(), args)
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        screen = sys.stdout.isatty()
        color = screen and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
        if color and sys.platform == "win32":
            os.system("")  # an older Windows console shows colours only after this
        page = Page(getattr(args, "hide", False), color, shutil.get_terminal_size().columns if screen else 160)
        show(page, data)
        print(page.text())
    return int(args.command == "doctor" and any(c["state"] == "bad" for c in data))


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        code = run()
        sys.stdout.flush()
    except Problem as exc:
        print(exc, file=sys.stderr)
        code = 1
    except KeyboardInterrupt:
        code = 130
    except BrokenPipeError:  # `mmi portfolio | head` has seen enough
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        code = 0
    sys.exit(code)


if __name__ == "__main__":
    main()
