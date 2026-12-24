"""Calls every data feed once and prints what came back. Run: uv run python check_feeds.py"""

from concurrent.futures import ThreadPoolExecutor

from app import config, financials, market


def sec():
    if not config.sec_identity():
        return "SKIPPED: set SEC_IDENTITY in .env"
    data = financials.financials("AAPL")
    if data["source"] != "sec":
        raise RuntimeError(data["note"])
    last = data["annual"][-1]
    return f"{len(data['annual'])} years, latest {last['period_end']}, revenue {last['revenue']:,.0f}"


def daily():
    df = market.daily("AAPL", 5, False)
    return f"{len(df)} days, last {df.index[-1].date()} close {df['Close'].iloc[-1]:.2f}"


FEEDS = {
    "S&P 500 members (Wikipedia)": lambda: f"{len(market.members())} listings",
    "Quotes (Yahoo)": lambda: f"{len(market.quotes())} stocks, AAPL {market.quotes()['AAPL']['regularMarketPrice']}",
    "Daily prices (Yahoo)": daily,
    "Statements (Yahoo)": lambda: f"{len(financials.annual_from_yahoo('AAPL'))} years",
    "News (Yahoo)": lambda: f"{len(market.profile('AAPL')['news'])} headlines",
    "Company search (FinanceDatabase)": lambda: f"{len(market.directory())} companies",
    "Newly listed companies (Nasdaq)": lambda: f"{len(market._fetch_listed())} stocks and funds",
    "Filings (SEC EDGAR)": sec,
}


def check(item):
    name, feed = item
    try:
        return name, feed(), True
    except Exception as exc:
        return name, f"FAILED: {type(exc).__name__}: {exc}", False


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(check, FEEDS.items()))
    for name, detail, _ in results:
        print(f"{name:34} {detail}")
    raise SystemExit(0 if all(ok for *_, ok in results) else 1)
