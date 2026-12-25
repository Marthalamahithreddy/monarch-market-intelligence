"""Who holds large parts of a company, and what ten well-known investors hold. Facts, never a reason to copy anyone.

Large US investors list their US-listed shares with the SEC four times a year (form 13F), up to 45 days after the
quarter ended. The list leaves out cash, bets on falling prices and most of what is listed abroad.
"""

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pandas as pd
import yfinance as yf

from . import feeds, funds, market, portfolio
from .cache import ttl_cache
from .config import sec_identity
from .financials import filing_url

log = logging.getLogger(__name__)
FEED = "SEC: big investors"
HOLDERS = f"{market.YAHOO}: company holders"
DAY = 24 * 3600
SHOWN = 10
GONE = 5
FEW = 5
LATE = timedelta(days=150)  # a quarter and the 45 days allowed, with some to spare
LEVEL = 0.5  # percent. A smaller change in shares is none

# id: (SEC number, name, known for). Each of them reported for September 2026 when this list was made.
INVESTORS = {
    "berkshire": (1067983, "Berkshire Hathaway", "Warren Buffett"),
    "duquesne": (1536411, "Duquesne", "Stanley Druckenmiller"),
    "appaloosa": (1656456, "Appaloosa", "David Tepper"),
    "bridgewater": (1350694, "Bridgewater", "Ray Dalio"),
    "ark": (1697748, "ARK", "Cathie Wood"),
    "soros": (1029160, "Soros Fund", "George Soros"),
    "icahn": (921669, "Icahn", "Carl Icahn"),
    "baupost": (1061768, "Baupost", "Seth Klarman"),
    "third-point": (1040273, "Third Point", "Daniel Loeb"),
    "himalaya": (1709323, "Himalaya", "Li Lu"),
}


def everyone() -> list[dict]:
    return [{"id": i, "name": name, "known_for": person} for i, (_, name, person) in INVESTORS.items()]


# --- One investor's report ------------------------------------------------------------------------


def shares_only(table: pd.DataFrame) -> pd.DataFrame:
    """One line for each security. A report repeats one for every manager, and also lists options and bonds."""
    own = table[~table["PutCall"].isin(["Put", "Call"]) & (table["Type"] == "Shares")]
    lines = own.groupby("Cusip", sort=False).agg(
        issuer=("Issuer", "first"), value=("Value", "sum"), shares=("SharesPrnAmount", "sum")
    )
    return lines[lines["shares"] > 0].sort_values("value", ascending=False)


def as_corrected(parts: list[tuple[str | None, pd.DataFrame]]) -> pd.DataFrame:
    """A quarter's report with its corrections, oldest first. One replaces the report and another adds to it."""
    table = parts[0][1]
    for kind, more in parts[1:]:
        table = pd.concat([table, more]) if kind == "NEW HOLDINGS" else more
    return shares_only(table)


def _change(now: pd.Series, before: pd.Series, symbol: str | None, days: tuple[str, str]) -> float | None:
    """Percent more or fewer shares than in the last report. None if a stock split could explain the difference."""
    was = before["shares"]
    moved = (now["value"] / now["shares"]) / (before["value"] / was)
    if not 0.77 < moved < 1.4:  # the price alone rarely moves this much, but a split does
        if not symbol:
            return None
        try:
            splits = portfolio._history(symbol, date.fromisoformat(days[0]))["splits"]
            first, last = (portfolio.split_factor(splits, date.fromisoformat(d)) for d in days)
        except Exception:
            log.warning("Splits of %s could not be checked", symbol, exc_info=True)
            return None
        was = was * first / last
    change = 100 * (now["shares"] / was - 1)
    return 0.0 if abs(change) < LEVEL else round(change, 1)


def compare(now: pd.DataFrame, before: pd.DataFrame | None, days: tuple[str, str], tickers: dict, names: dict) -> dict:
    """Every holding with its part of the whole, the largest with how they changed, and what is no longer listed."""
    whole = now["value"].sum()
    symbols = {code: tickers.get(code) for code in now.index}

    def name(code: str, issuer: str) -> str:
        return names.get(tickers.get(code)) or issuer.title()

    rows = [
        {
            "symbol": symbols[c],
            "name": name(c, r["issuer"]),
            "part": float(100 * r["value"] / whole),
            "value": float(r["value"]),
        }
        for c, r in now.iterrows()
    ]
    if before is None:
        return {"rows": rows, "gone": [], "gone_count": 0}
    # A company can get a new code, for example after a reverse split. Its name then finds the old line.
    left = {funds.plain_name(before.at[c, "issuer"]): c for c in before.index if c not in now.index}
    old = {c: c if c in before.index else left.pop(funds.plain_name(now.at[c, "issuer"]), None) for c in now.index}

    def fill(i: int) -> None:
        code = now.index[i]
        was = old[code]
        rows[i]["new"] = was is None
        rows[i]["change"] = None if was is None else _change(now.loc[code], before.loc[was], symbols[code], days)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fill, range(min(SHOWN, len(rows)))))
    gone = before.loc[list(left.values())].sort_values("value", ascending=False)
    return {
        "rows": rows,
        "gone": [{"symbol": tickers.get(c), "name": name(c, r["issuer"])} for c, r in gone.head(GONE).iterrows()],
        "gone_count": len(gone),
    }


def _fetch(cik: int) -> dict:
    import edgar

    edgar.set_identity(sec_identity())
    listed = list(edgar.Company(cik).get_filings(form=["13F-HR", "13F-HR/A"], trigger_full_load=False) or [])
    quarters = sorted({str(f.report_date) for f in listed if f.form == "13F-HR"}, reverse=True)[:2]
    if not quarters:
        raise market.DataUnavailable("this investor lists no reports")
    tables, first = {}, {}
    for q in quarters:
        filings = sorted((f for f in listed if str(f.report_date) == q), key=lambda f: (f.form, str(f.filing_date)))
        reports = [f.obj() for f in filings]
        tables[q] = as_corrected([(r.amendment_type, r.infotable) for r in reports])
        first[q] = filings[0]
    codes, _ = funds._codes()
    listing = market.tickers().set_index("symbol")["name"].to_dict()
    now, before = quarters[0], quarters[1] if len(quarters) > 1 else None
    wanted = {*tables[now].index, *(tables[before].index if before else ())}
    tickers = {c: market.with_dash(codes[c]) for c in wanted if c in codes}
    if tables[now].empty:
        raise market.DataUnavailable("the latest report lists no shares")
    found = compare(tables[now], tables[before] if before else None, (before or now, now), tickers, listing)
    return found | {
        "date": now,
        "before": before,
        "filed": str(first[now].filing_date),
        "url": filing_url(cik, first[now].accession_no),
        "value": float(tables[now]["value"].sum()),
    }


@ttl_cache(3600)
def _report(who: str) -> dict:
    copy = feeds.SAVED / f"investor_{who}.json"
    if copy.exists() and time.time() - copy.stat().st_mtime < DAY:
        return json.loads(copy.read_text())
    try:
        return feeds.with_copy(FEED, f"investor_{who}", lambda: _fetch(INVESTORS[who][0]))
    except Exception as exc:
        log.warning("The report of %s did not load", who, exc_info=True)
        raise market.DataUnavailable("This investor's report did not load. Try again in a minute.") from exc


def investor(who: str) -> dict:
    """The latest report, and which of the user's own stocks are in it. What the user owns stays on this computer."""
    if who not in INVESTORS:
        raise market.DataUnavailable("MMI does not follow that investor.")
    if not sec_identity():
        raise market.DataUnavailable("These reports come from the SEC. Add your SEC contact in Settings to see them.")
    data = _report(who)
    own = set(portfolio.held())
    rows = data["rows"]
    _, name, person = INVESTORS[who]
    return {
        **{k: data[k] for k in ("date", "before", "filed", "url", "value", "gone", "gone_count")},
        "id": who,
        "name": name,
        "known_for": person,
        "top": rows[:SHOWN],
        "count": len(rows),
        "yours": [{k: r[k] for k in ("symbol", "name", "part")} for r in rows if r["symbol"] in own],
        "late": date.today() - date.fromisoformat(data["date"]) > LATE,
    }


# --- One company's largest holders ----------------------------------------------------------------

# Yahoo's spelling, and the name people know.
KNOWN = {
    "Blackrock Inc.": "BlackRock",
    "FMR, LLC": "Fidelity (FMR)",
    "State Street Corporation": "State Street",
    "Price (T.Rowe) Associates Inc": "T. Rowe Price",
    "JPMORGAN CHASE & CO": "JPMorgan Chase",
    "Berkshire Hathaway, Inc": "Berkshire Hathaway",
}


def read_holders(table: pd.DataFrame | None) -> dict:
    if table is None or table.empty:
        return {"holders": [], "date": None}
    table = table[table["pctHeld"] > 0].sort_values("pctHeld", ascending=False)
    if table.empty:
        return {"holders": [], "date": None}
    changes = table["pctChange"].astype(float)
    # Everyone buying or selling as much at once is a stock split.
    split = not -0.3 < changes.median() < 0.45
    holders = [
        {
            "name": KNOWN.get(r["Holder"], r["Holder"]),
            "part": 100 * float(r["pctHeld"]),
            "change": None if split or pd.isna(r["pctChange"]) else round(100 * float(r["pctChange"]), 1),
            "date": str(pd.Timestamp(r["Date Reported"]).date()),
        }
        for _, r in table.head(FEW).iterrows()
    ]
    return {"holders": holders, "date": max(h["date"] for h in holders)}


@ttl_cache(6 * 3600)
def holders(symbol: str) -> dict:
    """The five largest institutions. Founders, families and governments are not in this list."""
    try:
        return feeds.with_copy(
            HOLDERS, f"holders_{symbol}", lambda: read_holders(yf.Ticker(symbol).institutional_holders)
        )
    except Exception as exc:
        log.warning("No holders for %s", symbol, exc_info=True)
        raise market.DataUnavailable("The largest holders did not load. Try again in a minute.") from exc
