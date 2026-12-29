"""Builds the data for the public website. Run: uv run python make_site.py

With --changes, --insiders or --signs, only that part is rebuilt, and with --companies only the accounts.

Everything here comes from SEC filings, which are public. It holds no prices: Yahoo's may not be republished, so
the website draws its map and charts from company accounts.
"""

import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pandas as pd

from app import changes, config, dividends, financials, insiders, parts, portfolio, signs

OUT = config.ROOT / "frontend" / "site-data" / "site"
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
NASDAQ = set(
    "AAPL MSFT NVDA AVGO AMD CSCO TXN ADBE GOOGL META NFLX AMZN TSLA WMT COST PEP SBUX AMGN HON".split()
)  # the others are on the NYSE


def company_list() -> pd.DataFrame:
    rows = [
        {"symbol": entry.split(" ", 1)[0], "name": entry.split(" ", 1)[1], "sector": sector, "industry": sector}
        for sector, entries in COMPANIES.items()
        for entry in entries.split("|")
    ]
    return pd.DataFrame(rows).assign(cik=range(len(rows)))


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


def dividend_part(paid: dict[str, float], annual: list[dict], sector: str) -> dict:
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
        "yield": None,  # it needs a price, and the website has none of its own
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


def rounded(value):
    if isinstance(value, float):
        return float(f"{value:.6g}")
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    return [rounded(v) for v in value] if isinstance(value, list) else value


def write(name: str, data) -> None:
    path = OUT / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rounded(data), separators=(",", ":")))


def accounts(symbol: str) -> dict:
    """The financials the app shows, without what it works out from Yahoo's prices."""
    data = financials.financials(symbol)
    if data["source"] != "sec":
        raise RuntimeError(f"{symbol} fell back to Yahoo, which must not be published.")
    return data | {"valuation": []}


def latest(annual: list[dict]) -> dict:
    """What the website's map and table show. Growth from a loss is left out, because the percentage means nothing."""
    before, now = annual[-2:]
    profit, last = now["net_income"], before["net_income"]
    return {
        "year": now["period_end"],
        "sales": now["revenue"],
        "sales_growth": now["revenue_growth"],
        "profit": profit,
        "profit_growth": 100 * (profit / last - 1) if last and last > 0 and profit is not None else None,
    }


def build_companies() -> None:
    companies = company_list()
    with ThreadPoolExecutor(3) as pool:
        found = dict(zip(companies["symbol"], pool.map(accounts, companies["symbol"]), strict=True))
        paid = dict(zip(companies["symbol"], pool.map(yearly_dividends, companies["symbol"]), strict=True))
    shutil.rmtree(OUT / "company", ignore_errors=True)
    everyone = []
    for c in companies.itertuples():
        profile = {
            "symbol": c.symbol,
            "name": c.name,
            "exchange": "Nasdaq" if c.symbol in NASDAQ else "NYSE",
            "sector": c.sector,
        }
        data = found[c.symbol]
        everyone.append(profile | latest(data["annual"]))
        about = {
            "financials": data,
            "dividends": dividend_part(paid[c.symbol], data["annual"], c.sector),
            "parts": parts.parts(c.symbol),
        }
        write(f"company/{c.symbol}", {"profile": profile, **about})
    write("companies", everyone)
    print(f"{len(everyone)} companies")


def build_changes() -> None:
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


def build_insiders() -> None:
    symbols = company_list()["symbol"]
    with ThreadPoolExecutor(2) as pool:
        found = dict(zip(symbols, pool.map(insiders.insiders, symbols), strict=True))
    shutil.rmtree(OUT / "insiders", ignore_errors=True)
    for symbol, data in found.items():
        write(f"insiders/{symbol}", data)
    print(f"{sum(len(d['buys']) for d in found.values())} insider purchases at {len(found)} companies")


def build_signs() -> None:
    symbols = company_list()["symbol"]
    with ThreadPoolExecutor(2) as pool:
        found = dict(zip(symbols, pool.map(signs.signs, symbols), strict=True))
    folder = OUT / "signs"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for symbol, data in found.items():
        (folder / f"{symbol}.json").write_text(json.dumps(data, separators=(",", ":")))
    print(f"{sum(len(d['signs']) for d in found.values())} warning signs at {len(found)} companies")


PARTS = {
    "--companies": build_companies,
    "--changes": build_changes,
    "--insiders": build_insiders,
    "--signs": build_signs,
}

if __name__ == "__main__":
    if not config.sec_identity():
        sys.exit("Add your SEC contact first, in the app's Settings or in .env: everything here comes from the SEC.")
    for part in [PARTS[a] for a in sys.argv[1:]] or PARTS.values():
        part()
