"""Builds the data for the public website. Run: uv run python make_site.py

With --changes, --insiders or --signs, only that part is rebuilt, and with --companies only the accounts.
With --new, only companies that are in the list below and have no saved data yet are read.
It reads one company at a time, because several at once make a laptop hot. It can be stopped and goes on with --new.

Everything here comes from SEC filings, which are public. It holds no prices: Yahoo's may not be republished, so
the website draws its map and charts from company accounts.
"""

import json
import sys
import time
from datetime import datetime

import pandas as pd

from app import changes, config, dividends, financials, insiders, parts, signs, spun

OUT = config.ROOT / "frontend" / "site-data" / "site"
COMPANIES = {
    "Technology": "AAPL Apple|MSFT Microsoft|NVDA Nvidia|AVGO Broadcom|AMD AMD|CSCO Cisco|ORCL Oracle|CRM Salesforce"
    "|TXN Texas Instruments|ADBE Adobe|INTC Intel|IBM IBM|QCOM Qualcomm|MU Micron|PLTR Palantir|UBER Uber|PYPL PayPal",
    "Communication": "GOOGL Alphabet|META Meta Platforms|NFLX Netflix|DIS Walt Disney|T AT&T|VZ Verizon"
    "|CMCSA Comcast|WBD Warner Bros. Discovery|TMUS T-Mobile US|CHTR Charter Communications",
    "Consumer": "AMZN Amazon|TSLA Tesla|HD Home Depot|MCD McDonald's|NKE Nike|WMT Walmart|COST Costco"
    "|PG Procter & Gamble|KO Coca-Cola|PEP PepsiCo|SBUX Starbucks|F Ford|GM General Motors|TGT Target|LOW Lowe's"
    "|TJX TJX|BKNG Booking Holdings|CCL Carnival|RCL Royal Caribbean|KHC Kraft Heinz|MDLZ Mondelez|PM Philip Morris"
    "|MO Altria|KR Kroger",
    "Health care": "LLY Eli Lilly|JNJ Johnson & Johnson|UNH UnitedHealth|ABBV AbbVie|MRK Merck|PFE Pfizer|AMGN Amgen"
    "|ABT Abbott|TMO Thermo Fisher|GILD Gilead|BMY Bristol Myers Squibb|CVS CVS Health|HCA HCA Healthcare",
    "Financials and real estate": "JPM JPMorgan Chase|BAC Bank of America|GS Goldman Sachs|MS Morgan Stanley"
    "|BRK-B Berkshire Hathaway|V Visa|MA Mastercard|AXP American Express|WFC Wells Fargo|C Citigroup"
    "|AMT American Tower|O Realty Income",
    "Industrials": "CAT Caterpillar|GE GE Aerospace|HON Honeywell|UPS UPS|DAL Delta Air Lines"
    "|BA Boeing|RTX RTX|LMT Lockheed Martin|DE Deere|UNP Union Pacific|FDX FedEx|UAL United Airlines|MMM 3M",
    "Energy and utilities": "XOM ExxonMobil|CVX Chevron|COP ConocoPhillips|NEE NextEra Energy|DUK Duke Energy"
    "|OXY Occidental Petroleum|KMI Kinder Morgan|SO Southern Company|D Dominion Energy",
}
NASDAQ = set(
    "AAPL MSFT NVDA AVGO AMD CSCO TXN ADBE GOOGL META NFLX AMZN TSLA WMT COST PEP SBUX AMGN HON "
    "INTC QCOM MU PLTR PYPL CMCSA WBD TMUS CHTR BKNG KHC MDLZ GILD UAL".split()
)  # the others are on the NYSE


REAL_ESTATE = {"AMT", "O"}  # their profit says little about what they can pay out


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
    splits = splits[[spun.is_split(r) for r in splits]]  # Yahoo lists spin-offs among them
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


def build_companies(symbols: list[str]) -> None:
    def one(c) -> None:
        profile = {
            "symbol": c.symbol,
            "name": c.name,
            "exchange": "Nasdaq" if c.symbol in NASDAQ else "NYSE",
            "sector": c.sector,
        }
        data = accounts(c.symbol)
        kind = "Real Estate" if c.symbol in REAL_ESTATE else c.sector.split(" and ")[0]  # as in the app
        about = {
            "financials": data,
            "dividends": dividend_part(yearly_dividends(c.symbol), data["annual"], kind),
            "parts": parts.parts(c.symbol),
        }
        write(f"company/{c.symbol}", {"profile": profile, **about})

    everyone = company_list()
    for company in everyone[everyone["symbol"].isin(symbols)].itertuples():
        one(company)
    saved = [json.loads((OUT / "company" / f"{s}.json").read_text()) for s in everyone["symbol"]]
    write("companies", [d["profile"] | latest(d["financials"]["annual"]) for d in saved])


def build_changes(symbols: list[str]) -> None:
    for symbol in symbols:
        found = changes.changes(symbol)
        numbers = [r["numbers"] for r in found["reports"] if r["numbers"]]
        if any(not any(line["url"] for line in n["lines"]) for n in numbers):
            raise RuntimeError(f"{symbol}'s numbers fell back to Yahoo, which must not be published.")
        write(f"changes/{symbol}", found)


def build_insiders(symbols: list[str]) -> None:
    for symbol in symbols:
        write(f"insiders/{symbol}", insiders.insiders(symbol))


def build_signs(symbols: list[str]) -> None:
    for symbol in symbols:
        write(f"signs/{symbol}", signs.signs(symbol))


PARTS = {
    "--companies": build_companies,
    "--changes": build_changes,
    "--insiders": build_insiders,
    "--signs": build_signs,
}

if __name__ == "__main__":
    if not config.sec_identity():
        sys.exit("Add your SEC contact first, in the app's Settings or in .env: everything here comes from the SEC.")
    everyone, asked = list(company_list()["symbol"]), sys.argv[1:]
    for name in [a for a in asked if a != "--new"] or PARTS:
        folder = OUT / name.removeprefix("--").replace("companies", "company")
        for left in [p for p in folder.glob("*.json") if p.stem not in everyone]:
            left.unlink()  # no longer in the list
        symbols = [s for s in everyone if "--new" not in asked or not (folder / f"{s}.json").exists()]
        started = time.monotonic()
        PARTS[name](symbols)
        size = sum(p.stat().st_size for p in folder.iterdir()) / 1e6
        print(f"{name}: {len(symbols)} read in {time.monotonic() - started:.0f} s, {size:.1f} MB in all", flush=True)
