"""Companies that changed their ticker, as Facebook did from FB to META.

The SEC gives each company a number that never changes. MMI keeps the number behind every ticker the user follows, owns
or practises with. When the SEC's list has another ticker for that number, everything the user saved moves along.

Trades from before MMI knew the ticker are harder, because an old ticker is on no list, or belongs to somebody else
now. Reports help: their files are named after the ticker of the time, such as fb-20191231.htm. A company found that way
only counts if every one of the user's prices fits what its shares cost on those days.
"""

import json
import logging
import re
import threading
import time
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timedelta

from . import feeds, market, origins
from .cache import ttl_cache
from .config import DATA, sec_identity

log = logging.getLogger(__name__)
KEPT = DATA / "tickers.json"
LIST = "https://www.sec.gov/files/company_tickers.json"
FEED = "SEC: list of tickers"
REPORTS = "10-K,10-Q"
AROUND = timedelta(days=365)  # how far from a trade the reports are looked for
PAGES = 3  # of the SEC's answers, with 100 files each
AGAIN = 7 * 24 * 3600  # an old ticker that leads nowhere is looked for again after this long
TOLD = timedelta(days=30)  # for how long a change is mentioned
_lock = threading.RLock()


def _kept() -> dict:
    """{"known": {ticker: {cik, also}}, "changes": [{old, new, name, at}], "asked": {ticker: time}}"""
    try:
        return json.loads(KEPT.read_text())
    except (FileNotFoundError, ValueError):
        return {"known": {}, "changes": [], "asked": {}}


def _keep(kept: dict) -> None:
    feeds.keep(KEPT, lambda to: to.write_text(json.dumps(kept)))


@ttl_cache(12 * 3600)
def _listed() -> list[dict]:
    """Every company the SEC has a ticker for, with its number: [{ticker, cik, name}]"""
    import edgar
    from edgar.httprequests import get_with_retry, inspect_response

    edgar.set_identity(sec_identity())
    try:
        answer = get_with_retry(LIST)
        inspect_response(answer)
        found = [{"ticker": r["ticker"], "cik": int(r["cik_str"]), "name": r["title"]} for r in answer.json().values()]
    except Exception as exc:
        feeds.failed(FEED, exc)
        raise market.DataUnavailable("The SEC's list of tickers did not load.") from exc
    feeds.worked(FEED)
    return found


def told(symbols: set[str], today: date | None = None) -> list[str]:
    """What the pages say about recent changes to these tickers."""
    since = ((today or date.today()) - TOLD).isoformat()
    changes = [c for c in _kept()["changes"] if c["new"] in symbols and c["at"][:10] >= since]
    return [f"{c['old']} trades as {c['new']} now, so MMI changed it for you." for c in changes]


def messages(since: str) -> list[dict]:
    """The same for the list of notifications."""
    return [
        {"id": f"ticker {c['old']} {c['new']}", "symbol": c["new"], "title": f"{c['old']} is {c['new']} now"}
        | {"text": f"{c['name']} changed its ticker from {c['old']} to {c['new']}. MMI changed it for you."}
        for c in _kept()["changes"]
        if c["at"][:10] >= since
    ]


# --- A change that happens while MMI knows the company --------------------------------------------


def _in_use() -> set[str]:
    from . import portfolio, practice, watchlist

    traded: dict[str, str] = {}
    for t in portfolio.saved():
        if portfolio.kind(t["symbol"]) == "share":
            traded[t["symbol"]] = min(t["day"], traded.get(t["symbol"], t["day"]))
    mine = set()
    for symbol, day in traded.items():
        try:  # old shares can be of another company than the one with the ticker today
            if not portfolio.own_history(symbol, date.fromisoformat(day)).get("left"):
                mine.add(symbol)
        except market.DataUnavailable:
            continue
    return mine | set(watchlist.saved()[0]) | practice.symbols()


def _changed(symbol: str, known: dict, listed: list[dict]) -> dict | None:
    """The company's new line in the SEC's list, if it left this ticker behind."""
    own = [r for r in listed if r["cik"] == known["cik"]]
    if any(r["ticker"] == symbol for r in own):
        return None
    # Another kind of share that was there before, such as GOOG beside GOOGL, is not a new name.
    return next((r for r in own if r["ticker"] not in known["also"]), None)


def _trades_well(symbol: str) -> bool:
    try:
        return not market.is_behind(market.live(symbol)["price_time"], closes=5)
    except market.DataUnavailable:
        return False


def follow() -> list[dict]:
    """Keep the number of every company in use, and move along with those that changed their ticker."""
    if not sec_identity():
        return []
    listed, done = _listed(), []
    current = {r["ticker"]: r["cik"] for r in listed}
    with _lock:
        kept = _kept()
        for symbol in sorted(_in_use()):
            known = kept["known"].get(symbol)
            if known is None:
                if cik := current.get(symbol):
                    also = [r["ticker"] for r in listed if r["cik"] == cik and r["ticker"] != symbol]
                    kept["known"][symbol] = {"cik": cik, "also": also}
                continue
            line = _changed(symbol, known, listed)
            if line and _trades_well(line["ticker"]):
                _move(symbol, line["ticker"])
                kept["known"][line["ticker"]] = kept["known"].pop(symbol)
                done.append({"old": symbol, "new": line["ticker"], "name": line["name"]})
        kept["changes"] += [c | {"at": datetime.now(market.NY).isoformat(timespec="seconds")} for c in done]
        _keep(kept)
    return done


def _move(old: str, new: str) -> None:
    """Everything saved under one ticker, under another."""
    from . import backup, journal, portfolio, practice, pricealerts, rivals, watchlist

    backup.before(f"{old} became {new}")
    places = [
        (portfolio.connect, [("trades", "symbol"), ("trades", "source"), ("moves", "symbol"), ("regular", "symbol")]),
        (journal._connect, [("notes", "symbol"), ("conditions", "symbol")]),
        (practice._connect, [("orders", "symbol"), ("rules", "symbol"), ("rule_orders", "symbol")]),
        (watchlist._connect, [("stocks", "symbol"), ("members", "symbol")]),
        (pricealerts._connect, [("price_alerts", "symbol")]),
    ]
    for connect, columns in places:
        with closing(connect()) as con, con:
            for table, column in columns:
                # A second note under the new ticker stays apart, so that no words are lost.
                con.execute(f"UPDATE OR IGNORE {table} SET {column}=? WHERE {column}=?", (new, old))
                if table in ("stocks", "members"):  # followed under both, so once is enough
                    con.execute(f"DELETE FROM {table} WHERE {column}=?", (old,))
    rivals.rename(old, new)


# --- An old ticker in the user's own trades -------------------------------------------------------


def _filer(symbol: str, day: date) -> int | None:
    """The number of the company whose reports from around that day carry this ticker in the names of their files."""
    named, found = re.compile(rf"{re.escape(symbol.replace('-', ''))}[-_]?\d", re.I), Counter()
    around = {"startdt": str(day - AROUND), "enddt": str(day + AROUND), "forms": REPORTS}
    for page in range(PAGES):
        hits = origins._ask(symbol, day, **around, **{"from": 100 * page})
        for hit in hits:
            if named.match(hit["_id"].partition(":")[2]) and hit["_source"].get("ciks"):
                found[int(hit["_source"]["ciks"][0])] += 1
        if found or len(hits) < 100:
            break
    best = found.most_common(2)
    return best[0][0] if best and (len(best) == 1 or best[0][1] >= 2 * best[1][1]) else None


def _fits(trades: list[dict], history: dict) -> bool:
    """Whether the user paid and got about what these shares cost on each of the days."""
    from . import portfolio

    seen = [t for t in trades if date.fromisoformat(t["day"]) in set(history["close"].index.date)]
    return bool(seen) and not any(portfolio._odd(t, history) for t in seen)


def today_as(symbol: str, trades: list[dict]) -> str | None:
    """The ticker that the company behind old trades has now. None if it has none, or if that is not certain."""
    from . import portfolio

    if not sec_identity() or time.time() - _kept()["asked"].get(symbol, 0) < AGAIN:
        return None
    first = min(date.fromisoformat(t["day"]) for t in trades)
    try:
        import edgar

        edgar.set_identity(sec_identity())
        cik = _filer(symbol, first)
        new = origins._ticker(cik) if cik else None
        if new and new != symbol and _fits(trades, portfolio.own_history(new, first)):
            return new
    except Exception:
        log.warning("The company behind %s could not be looked up", symbol, exc_info=True)
        return None  # not an answer, so it is asked again soon
    with _lock:
        kept = _kept()
        kept["asked"][symbol] = time.time()
        _keep(kept)
    return None


def settle(symbols: set[str] | None = None) -> list[dict]:
    """Gives old trades the ticker their company has today, where that is certain."""
    from . import backup, portfolio

    done = []
    with _lock:
        for symbol in sorted({t["symbol"] for t in portfolio.saved() if portfolio.kind(t["symbol"]) == "share"}):
            trades = [t for t in portfolio.saved() if t["symbol"] == symbol]
            if symbols is not None and symbol not in symbols:
                continue
            try:
                old = portfolio.of_another(symbol, trades)
            except market.DataUnavailable:
                continue
            if not old or not (new := today_as(symbol, old)):
                continue
            backup.before(f"{symbol} became {new}")
            whole = len(old) == len(trades)
            with closing(portfolio.connect()) as con, con:
                con.executemany("UPDATE trades SET symbol=? WHERE id=?", [(new, t["id"]) for t in old])
                if whole:
                    con.execute("UPDATE trades SET source=? WHERE source=?", (new, symbol))
                    con.execute("UPDATE moves SET symbol=? WHERE symbol=?", (new, symbol))
            done.append({"old": symbol, "new": new, "name": portfolio.called(new)})
        if done:
            kept = _kept()
            kept["changes"] += [c | {"at": datetime.now(market.NY).isoformat(timespec="seconds")} for c in done]
            _keep(kept)
    return done
