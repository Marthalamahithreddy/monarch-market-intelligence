"""Builds the data for the public demo. Run: uv run python make_demo.py

With --changes, only the report comparisons are rebuilt, with --insiders only the insider purchases, and with
--signs only the warning signs. All three come from SEC filings and publish no Yahoo prices.

Company financials are real and come from SEC filings, which are public. Prices are SIMULATED, because
Yahoo's may not be republished. Everything else is the output of the real app code, run on those inputs.
"""

import json
import math
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app import (
    changes,
    config,
    dividends,
    financials,
    insiders,
    journal,
    main,
    market,
    normal,
    portfolio,
    signs,
    strategy,
    watchlist,
)

OUT = config.ROOT / "frontend" / "demo-data" / "demo"
YEARS = 10
COMPANIES = {
    "Technology": "AAPL Apple|MSFT Microsoft|NVDA Nvidia|AVGO Broadcom|AMD AMD|CSCO Cisco|ORCL Oracle|CRM Salesforce"
    "|TXN Texas Instruments|ADBE Adobe",
    "Communication": "GOOGL Alphabet|META Meta Platforms|NFLX Netflix|DIS Walt Disney|T AT&T|VZ Verizon",
    "Consumer": "AMZN Amazon|TSLA Tesla|HD Home Depot|MCD McDonald's|NKE Nike|WMT Walmart|COST Costco"
    "|PG Procter & Gamble|KO Coca-Cola|PEP PepsiCo|SBUX Starbucks",
    "Health care": "LLY Eli Lilly|JNJ Johnson & Johnson|UNH UnitedHealth|ABBV AbbVie|MRK Merck|PFE Pfizer|AMGN Amgen",
    "Financials": "JPM JPMorgan Chase|BAC Bank of America|GS Goldman Sachs|MS Morgan Stanley",
    "Industrials": "CAT Caterpillar|GE GE Aerospace|HON Honeywell|UPS UPS|DAL Delta Air Lines",
    "Energy and utilities": "XOM ExxonMobil|CVX Chevron|COP ConocoPhillips|NEE NextEra Energy|DUK Duke Energy",
}
# A made-up portfolio: ticker, how many trading days ago, and dollars spent (or taken out, if negative).
TRADES = [
    ("MSFT", 1150, 6000),
    ("KO", 1100, 3000),
    ("NVDA", 900, 4000),
    ("META", 640, 3500),
    ("KO", 500, 1500),
    ("NVDA", 320, -2000),
    ("COST", 260, 2500),
    ("JNJ", 120, 2000),
]
NOTES = {
    "META": (
        "Advertising pays for everything else, and margins are high. I am watching how much the AI build-out costs.",
        [("debt", 100), ("operating_margin", 30), ("free_cash_flow", 0)],
    ),
    "KO": ("Steady sales and dividends.", [("revenue", 0), ("debt", 25)]),
}
NASDAQ = set(
    "AAPL MSFT NVDA AVGO AMD CSCO TXN ADBE GOOGL META NFLX AMZN TSLA WMT COST PEP SBUX AMGN HON".split()
)  # the others are on the NYSE
TESTS = ["AAPL", "MSFT", "NVDA", "AMZN", "TSLA", "JPM", "JNJ", "KO", "WMT", "XOM", "CAT", "DIS"]


def company_list() -> pd.DataFrame:
    rows = [
        {"symbol": entry.split(" ", 1)[0], "name": entry.split(" ", 1)[1], "sector": sector, "industry": sector}
        for sector, entries in COMPANIES.items()
        for entry in entries.split("|")
    ]
    return pd.DataFrame(rows).assign(cik=range(len(rows)))


def simulate(companies: pd.DataFrame, annual: dict[str, list[dict]], days: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    """Random walks that share market and sector moves. They end at a made-up multiple of real earnings."""
    rng = np.random.default_rng(2026)
    n = len(days)

    def shocks(size: float) -> np.ndarray:
        return rng.standard_t(4, n) / math.sqrt(2) * size

    def shared(size: float) -> np.ndarray:
        """Shocks that even out every two years. Otherwise one lucky run lifts every stock at once."""
        moves = shocks(size)
        for start in range(0, n, 504):
            moves[start : start + 504] -= moves[start : start + 504].mean()
        return moves

    whole = shared(0.009)
    sectors = {s: shared(0.006) for s in companies["sector"].unique()}
    out = {}
    for c in companies.itertuples():
        eps = [y["eps"] for y in annual[c.symbol] if y["eps"]]
        growth = (eps[-1] / eps[-6]) ** 0.2 - 1 if len(eps) > 5 and min(eps[-1], eps[-6]) > 0 else 0.05
        moves = rng.uniform(0.7, 1.4) * whole + sectors[c.sector] + shocks(rng.uniform(0.007, 0.014))
        moves += np.clip(growth, -0.02, 0.2) / 252 - moves.mean()
        log_price = np.cumsum(moves)
        last_year = annual[c.symbol][-1]
        per_share = (last_year["revenue"] or 0) / last_year["shares"]
        target = eps[-1] * rng.uniform(13, 32) if eps and eps[-1] > 0.02 * per_share else per_share * 2
        close = target * np.exp(log_price - log_price[-1])
        open_ = np.r_[close[0], close[:-1]] * np.exp(rng.normal(0, 0.003, n))
        out[c.symbol] = pd.DataFrame(
            {
                "Open": open_,
                "High": np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.004, n))),
                "Low": np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.004, n))),
                "Close": close,
                "Volume": rng.lognormal(16, 0.35, n),
            },
            index=days,
        )
    return out


PER_SHARE = ("CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid")


def yearly_dividends(symbol: str) -> dict[str, float]:
    """Dividends per share for each financial year, from the annual reports. Yahoo's may not be republished."""
    import edgar
    import yfinance as yf

    edgar.set_identity(config.sec_identity())
    facts, splits = edgar.Company(symbol).get_facts() or [], yf.Ticker(symbol).splits
    splits = splits[[portfolio.is_split(r) for r in splits]]  # Yahoo lists spin-offs among them
    best: dict[str, float] = {}
    for tag in PER_SHARE:
        newest = {}
        for f in facts:
            days = financials._days(f) or 0
            if financials._concept(f) != tag or not financials._usable(f) or not 340 <= days <= 380:
                continue
            if (f.form_type or "").startswith("10-K") and f.filing_date > newest.get(
                f.period_end, (datetime.min.date(),)
            )[0]:
                newest[f.period_end] = (f.filing_date, float(f.numeric_value))
        found = {e.isoformat(): v / financials.split_factor(splits, at) for e, (at, v) in sorted(newest.items())}
        if found and (not best or (max(found), len(found)) > (max(best), len(best))):
            best = found
    return best


def dividend_part(paid: dict[str, float], annual: list[dict], price: float, sector: str) -> dict:
    """What dividends.py makes, from yearly totals. Single payments, and so cuts and dates, are not known here."""
    ends = []
    for year in reversed(annual):
        if year["period_end"] not in paid:
            break  # not every report labels the figure, and a gap must not look like a year without a dividend
        ends.insert(0, year["period_end"])
    while ends and not paid[ends[0]]:
        ends.pop(0)
    if len(ends) < 3:
        return {"pays": None, "next": None, "cover": None}
    values = [paid[e] for e in ends]
    raised = 0
    while raised + 1 < len(values) and values[-1 - raised] > 1.0005 * values[-2 - raised]:
        raised += 1
    last = max(e for e in ends if paid[e])
    pays = {
        "years": [{"year": int(e[:4]), "regular": paid[e], "extra": 0.0} for e in ends],
        "last12": values[-1],
        "last12_extra": 0.0,
        "yield": 100 * values[-1] / price,
        "times": 0,
        "last": {"day": last, "amount": paid[last]},
        "since": int(ends[0][:4]),
        "stopped": values[-1] == 0,
        "steady": True,
        "raised": raised,
        "raised_more": raised > 0 and raised + 1 == len(values),
        "cuts": [],
        "paused": None,
    }
    cover = dividends.cover(annual, sector) if values[-1] else None
    return {"pays": pays, "next": None, "cover": cover}


def install(
    companies: pd.DataFrame,
    bars: dict[str, pd.DataFrame],
    annual: dict[str, list[dict]],
    trailing: dict[str, list[dict]],
) -> None:
    """Point the app at the simulated market. No Yahoo price, quote, profile or headline is used after this."""
    names = companies.set_index("symbol")

    def quote(symbol: str) -> dict:
        b, y = bars[symbol], annual[symbol][-1]
        price = float(b["Close"].iloc[-1])
        eps = trailing[symbol][-1]["eps"] if trailing[symbol] else y["eps"]
        return {
            "regularMarketPrice": price,
            "regularMarketTime": (b.index[-1].tz_localize(market.NY) + timedelta(hours=16)).timestamp(),
            "regularMarketDayHigh": float(b["High"].iloc[-1]),
            "regularMarketVolume": float(b["Volume"].iloc[-1]),
            "averageDailyVolume3Month": float(b["Volume"].iloc[-63:].mean()),
            "regularMarketChangePercent": float(b["Close"].pct_change().iloc[-1] * 100),
            "trailingPE": price / eps if eps and eps > 0 else None,
            "marketCap": price * y["shares"],
            "marketState": "CLOSED",
        }

    quotes = {s: quote(s) for s in bars}

    def profile(symbol: str) -> dict:
        q, year = quotes[symbol], bars[symbol].iloc[-252:]
        return {
            "symbol": symbol,
            "name": names.loc[symbol, "name"],
            "exchange": "Nasdaq" if symbol in NASDAQ else "NYSE",
            "sector": names.loc[symbol, "sector"],
            "industry": names.loc[symbol, "industry"],
            "about": None,
            "currency": "USD",
            "price": q["regularMarketPrice"],
            "price_time": q["regularMarketTime"],
            "change_pct": q["regularMarketChangePercent"],
            "market_cap": q["marketCap"],
            "pe": q["trailingPE"],
            "high_52w": float(year["High"].max()),
            "low_52w": float(year["Low"].min()),
            "news": [],
        }

    # The index to compare with is the average of these companies, in equal parts.
    average = pd.DataFrame({s: b["Close"].pct_change().fillna(0) for s, b in bars.items()}).mean(axis=1)
    index = pd.DataFrame({"Close": 100 * (1 + average).cumprod()})
    portfolio.MARKET = ("AVERAGE", "the average demo company")

    def latest(symbol: str) -> dict:
        if symbol == "AVERAGE":
            return {"price": float(index["Close"].iloc[-1]), "price_time": quotes["AAPL"]["regularMarketTime"]}
        return {**profile(symbol), "price_source": "Simulated", "old": False}

    watchlist.latest_quote = latest
    market.members = lambda: companies
    market.quotes = lambda: quotes
    market.profile = profile
    market.daily = lambda symbol, years, adjusted: (index if symbol == "AVERAGE" else bars[symbol]).iloc[-252 * years :]
    market.history = lambda: {f: pd.DataFrame({s: b[f] for s, b in bars.items()}).iloc[-504:] for f in market.FIELDS}


def rounded(value):
    if isinstance(value, float):
        return float(f"{value:.6g}")
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    return [rounded(v) for v in value] if isinstance(value, list) else value


def build_changes() -> None:
    if not config.sec_identity():
        sys.exit("Set SEC_IDENTITY in .env first: the reports come from the SEC.")
    folder = OUT / "changes"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)

    def one(symbol: str) -> None:
        found = changes.changes(symbol)
        numbers = [r["numbers"] for r in found["reports"] if r["numbers"]]
        if any(not any(line["url"] for line in n["lines"]) for n in numbers):
            raise RuntimeError(f"{symbol}'s numbers fell back to Yahoo, which must not be published.")
        (folder / f"{symbol}.json").write_text(json.dumps(rounded(found), separators=(",", ":")))

    symbols = company_list()["symbol"]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, symbols))
    size = sum(p.stat().st_size for p in folder.iterdir()) / 1e6
    print(f"{len(symbols)} report comparisons, {size:.1f} MB")


def read_insiders() -> dict[str, dict]:
    """Must run before install(), because real market prices are used to spot mistakes in the filings."""
    symbols = company_list()["symbol"]
    with ThreadPoolExecutor(2) as pool:
        return dict(zip(symbols, pool.map(insiders.insiders, symbols), strict=True))


def write_insiders(found: dict[str, dict]) -> None:
    folder = OUT / "insiders"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for symbol, data in found.items():
        (folder / f"{symbol}.json").write_text(json.dumps(rounded(data), separators=(",", ":")))
    print(f"{sum(len(d['buys']) for d in found.values())} insider purchases at {len(found)} companies")


def build_signs() -> None:
    if not config.sec_identity():
        sys.exit("Set SEC_IDENTITY in .env first: the warning signs come from the SEC.")
    symbols = company_list()["symbol"]
    with ThreadPoolExecutor(2) as pool:
        found = dict(zip(symbols, pool.map(signs.signs, symbols), strict=True))
    folder = OUT / "signs"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for symbol, data in found.items():
        (folder / f"{symbol}.json").write_text(json.dumps(data, separators=(",", ":")))
    print(f"{sum(len(d['signs']) for d in found.values())} warning signs at {len(found)} companies")


def build() -> None:
    if not config.sec_identity():
        sys.exit("Set SEC_IDENTITY in .env first: the demo's financials come from the SEC.")
    companies = company_list()
    with ThreadPoolExecutor(4) as pool:
        found = dict(zip(companies["symbol"], pool.map(financials._sec, companies["symbol"]), strict=True))
        paid = dict(zip(companies["symbol"], pool.map(yearly_dividends, companies["symbol"]), strict=True))
    annual, trailing = ({s: r[part] for s, r in found.items()} for part in ("annual", "trailing"))
    unusable = [s for s, years in annual.items() if not years[-1]["shares"]]
    if unusable:
        sys.exit(f"No share count for {', '.join(unusable)}; choose other companies.")

    purchases = read_insiders()
    today = datetime.now(market.NY).date()
    days = pd.bdate_range(end=today - timedelta(days=1), periods=252 * YEARS)
    install(companies, simulate(companies, annual, days), annual, trailing)

    client = TestClient(main.app)

    def call(path: str, body: dict | None = None):
        response = client.post(path, json=body) if body else client.get(path)
        response.raise_for_status()
        return response.json()

    shutil.rmtree(OUT, ignore_errors=True)

    def write(name: str, data) -> None:
        path = OUT / f"{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rounded(data), separators=(",", ":")))

    write_insiders(purchases)
    write("market", call("/api/market"))
    write("strategies", call("/api/strategies"))
    write("tests", TESTS)
    for symbol in companies["symbol"]:
        base = f"/api/company/{symbol}"
        data = call(f"{base}/financials")
        if data["source"] != "sec":
            sys.exit(f"{symbol} fell back to Yahoo, which must not be published.")
        profile = call(base)
        parts = {
            # A place among 48 companies is not one in the S&P 500.
            "normal": normal.normal(symbol) | {"rank": None},
            "dividends": dividend_part(paid[symbol], data["annual"], profile["price"], profile["sector"]),
        }
        saved = {"profile": profile, "prices": call(f"{base}/prices"), "financials": data, **parts}
        write(f"company/{symbol}", saved)
    for symbol in TESTS:
        for name in strategy.STRATEGIES:
            write(f"backtest/{symbol}-{name}", call("/api/backtest", {"symbol": symbol, "strategy": name}))
    folder = Path(tempfile.mkdtemp())
    portfolio.DB = folder / "portfolio.db"  # never the user's own
    trades = []
    for symbol, ago, dollars in TRADES:
        bar = market.daily(symbol, 10, False).iloc[-ago]
        price = round(float(bar["Close"]), 2)
        shares = max(1, round(abs(dollars) / price))
        trades.append({"symbol": symbol, "day": bar.name.date(), "side": "buy" if dollars > 0 else "sell"})
        trades[-1] |= {"shares": shares, "price": price, "fee": 0}
    portfolio.add([portfolio.tidy(t) for t in trades])
    for symbol, (text, conditions) in NOTES.items():
        journal.save(symbol, text, conditions)
    write("portfolio", call("/api/portfolio"))
    write("journal", call("/api/journal"))
    shutil.rmtree(folder)
    size = sum(p.stat().st_size for p in OUT.rglob("*.json")) / 1e6
    print(f"{len(companies)} companies, {len(TESTS) * len(strategy.STRATEGIES)} tests, {size:.1f} MB in {OUT}")


if __name__ == "__main__":
    if "--insiders" in sys.argv:
        write_insiders(read_insiders())
    elif "--signs" in sys.argv:
        build_signs()
    else:
        if "--changes" not in sys.argv:
            build()
            build_signs()
        build_changes()
