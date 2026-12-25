"""What funds hold, so that a portfolio with funds in it can be read as companies.

Every US fund files its full list of holdings with the SEC, published up to 60 days after the date it shows.
"""

import json
import logging
import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree

import pandas as pd

from . import feeds, market
from .cache import ttl_cache
from .config import sec_identity

log = logging.getLogger(__name__)
FEED = "SEC: fund holdings"
LIST = (
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={}&type=NPORT-P&owner=include&count=10&output=atom"
)
NS = {"n": "http://www.sec.gov/edgar/nport"}
SHARES = ("EC", "EP")  # common and preferred
BONDS = ("DBT", "ABS-MBS", "ABS-CBDO", "ABS-ABCP", "ABS-O", "LON", "SN")
SHOWN = 10
DAY = 24 * 3600
# Words that differ between lists for the same company.
FORMS = re.compile(
    r"\b(the|inc|incorporated|corp|corporation|co|company|companies|ltd|limited|plc|nv|sa|ag|se|spa|ab|asa|oyj|lp|llc"
    r"|holdings?|group|class [a-z]|cl [a-z]|series [a-z]|adr|ads|reit|new|common stock)\b"
)


def plain_name(name: str) -> str:
    """ "Alphabet Inc., Class A" and "ALPHABET INC" become the same."""
    text = re.sub(r"[^a-z0-9 ]", " ", re.sub(r"[.'’]", "", name.lower().replace("&", " and ")))
    short = " ".join(FORMS.sub(" ", text).split())
    return short or " ".join(text.split())


def read(xml: str) -> dict:
    """The date and holdings in a fund's filing. `weight` is a percentage of the fund."""
    root = ElementTree.fromstring(xml.encode())
    rows, bonds = [], 0.0
    for e in root.iterfind(".//n:invstOrSec", NS):
        weight = float(e.findtext("n:pctVal", "0", NS) or 0)
        kind = e.findtext("n:assetCat", "", NS)
        if kind in BONDS:
            bonds += weight
        elif kind in SHARES or not kind:
            cusip = e.findtext("n:cusip", "", NS)
            cusip = cusip if re.fullmatch(r"[0-9A-Z]{9}", cusip) and cusip != "0" * 9 else None
            given = e.find("n:identifiers/n:ticker", NS)
            ticker = given.get("value") if given is not None else None
            rows.append({"name": e.findtext("n:name", "", NS), "cusip": cusip, "ticker": ticker, "weight": weight})
            # A fund inside a fund: "RF" is a registered fund, and most give no kind at all.
            rows[-1]["fund"] = not kind or e.findtext("n:issuerCat", "", NS) == "RF"
    return {"date": root.findtext(".//n:repPdDate", None, NS), "bonds": bonds, "rows": rows}


@ttl_cache(24 * 3600)
def _codes() -> tuple[dict[str, str], dict[str, str]]:
    """Ticker for each security code (CUSIP), and the other way round."""
    from edgar.reference.tickers import cusip_ticker_mapping

    to_ticker = cusip_ticker_mapping(allow_duplicate_cusips=False)["Ticker"].to_dict()
    back: dict[str, str] = {}
    for code, ticker in to_ticker.items():
        back.setdefault(ticker, code)
    return to_ticker, back


def _fetch(symbol: str) -> dict:
    import edgar
    from edgar.funds.data import _resolve_from_mf_tickers
    from edgar.httprequests import download_text

    edgar.set_identity(sec_identity())
    found = _resolve_from_mf_tickers(symbol)
    # Most funds are one series of a larger filer. SPY and a few others file on their own.
    filer = found["series_id"] if found else edgar.Company(symbol).cik
    listed = re.findall(r"<filing-href>(.*?)</filing-href>", download_text(LIST.format(filer)))
    if not listed:
        raise market.DataUnavailable(f"{symbol} files no list of holdings.")
    data = read(download_text(listed[0].rsplit("/", 1)[0] + "/primary_doc.xml"))
    tickers, _ = _codes()
    for row in data["rows"]:
        row["symbol"] = market.with_dash(tickers.get(row["cusip"] or "") or row.pop("ticker") or "") or None
        row.pop("ticker", None)
    return {**data, "url": listed[0]}


def to_today(rows: list[dict], since: str, close: pd.DataFrame) -> list[dict]:
    """Weights as they are now, if the fund has not traded since its list.

    A list can be months old. In that time Nvidia once went from 8.4% of an S&P 500 fund to 5.8%.
    """
    past = close[close.index <= pd.Timestamp(since)]
    if not rows or past.empty:
        return rows
    grew = (close.ffill().iloc[-1] / past.ffill().iloc[-1]).dropna().to_dict()
    known = [r for r in rows if r["symbol"] in grew]
    if not known:
        return rows
    whole = sum(r["weight"] for r in rows)
    usual = sum(r["weight"] * grew[r["symbol"]] for r in known) / sum(r["weight"] for r in known)
    moved = [{**r, "weight": r["weight"] * grew.get(r["symbol"], usual)} for r in rows]
    scale = whole / sum(r["weight"] for r in moved)
    return [{**r, "weight": r["weight"] * scale} for r in moved]


@ttl_cache(6 * 3600)
def inside(symbol: str) -> dict:
    """The fund's full list, or Yahoo's ten largest when there is none."""
    if sec_identity():
        copy = feeds.SAVED / f"fund_{symbol}.json"
        try:
            # A fund publishes a new list once a month at most.
            if copy.exists() and time.time() - copy.stat().st_mtime < DAY:
                data = json.loads(copy.read_text())
            else:
                data = feeds.with_copy(FEED, f"fund_{symbol}", lambda: _fetch(symbol), (Exception,))
        except Exception as exc:
            log.warning("No filed holdings for %s: %s", symbol, exc)
        else:
            try:
                data = {**data, "rows": to_today(data["rows"], data["date"], market.history()["Close"])}
            except Exception:
                log.warning("The weights in %s could not be brought up to date", symbol, exc_info=True)
            return {**data, "full": True}
    return _largest(symbol)


def _largest(symbol: str) -> dict:
    import yfinance as yf

    try:
        top = yf.Ticker(symbol).funds_data.top_holdings
    except Exception as exc:
        raise market.DataUnavailable(f"The holdings of {symbol} are not known.") from exc
    rows = [
        {"name": name, "cusip": None, "symbol": s, "weight": 100 * float(part)}
        for s, name, part in zip(top.index, top["Name"], top["Holding Percent"], strict=True)
    ]
    if not rows:
        raise market.DataUnavailable(f"{symbol} lists no companies.")
    return {"date": None, "bonds": 0.0, "rows": rows, "url": None, "full": False}


def look_through(holdings: list[dict], is_fund: Callable[[str], bool], inside: Callable[[str], dict] = inside) -> dict:
    """The share of each company in a portfolio, held directly and through funds.

    `holdings` need a symbol, name and weight in percent. A fund inside a fund is opened once more.
    """
    _, codes = _codes()
    funds, unread = [], []
    lines: list[dict] = []  # one for each company in each holding
    totals = {"Bonds": 0.0, "Other": 0.0}

    def open_up(symbol: str, weight: float, through: str, deep: bool) -> None:
        data = inside(symbol)
        if not deep:
            funds.append({"symbol": symbol, "date": data["date"], "url": data["url"], "full": data["full"]})
        counted = data["bonds"]
        totals["Bonds"] += weight * data["bonds"] / 100
        for row in data["rows"]:
            part = weight * row["weight"] / 100
            counted += row["weight"]
            if not deep and row.get("fund") and row["symbol"]:
                try:
                    open_up(row["symbol"], part, through, True)
                    continue
                except Exception:
                    log.warning("Could not open %s inside %s", row["symbol"], symbol, exc_info=True)
            lines.append({**row, "part": part, "through": through})
        totals["Other"] += weight * max(0.0, 100 - counted) / 100  # cash, or what a short list leaves out

    for h in holdings:
        if not is_fund(h["symbol"]):
            code = codes.get(h["symbol"]) or codes.get(h["symbol"].replace("-", "."))
            code = code or (codes.get(h["symbol"].replace("-", "")) if "-" in h["symbol"] else None)
            line = {"name": h["name"], "symbol": h["symbol"], "cusip": code}
            lines.append({**line, "part": h["weight"], "through": None})
            continue
        try:
            open_up(h["symbol"], h["weight"], h["symbol"], False)
        except Exception:
            log.warning("No holdings for %s", h["symbol"], exc_info=True)
            unread.append(h["symbol"])  # a gold fund, for example
            totals["Other"] += h["weight"]
    return {**_add_up(lines), "funds": funds, "unread": unread} | {
        "bonds": totals["Bonds"],
        "other": totals["Other"],
        "full": all(f["full"] for f in funds),
    }


def _add_up(lines: list[dict]) -> dict:
    """Lines for the same company become one. The first six letters of a code stand for the company."""
    by_name = {plain_name(x["name"]): x["cusip"][:6] for x in lines if x["cusip"]}
    companies: dict[str, dict] = {}
    for x in lines:
        key = x["cusip"][:6] if x["cusip"] else by_name.get(plain_name(x["name"]), plain_name(x["name"]))
        c = companies.setdefault(key, {"name": x["name"], "symbol": None, "direct": 0.0, "through": {}, "best": -1.0})
        if x["through"]:
            c["through"][x["through"]] = c["through"].get(x["through"], 0.0) + x["part"]
        else:
            c["direct"] += x["part"]
        # Shown under the name the owner knows it by, or else the largest share class.
        rank = x["part"] + (1000 if not x["through"] else 0)
        if x["symbol"] and rank > c["best"]:
            c |= {"symbol": x["symbol"], "name": x["name"], "best": rank}
    out = [
        {
            "symbol": c["symbol"],
            "name": c["name"],
            "weight": c["direct"] + sum(c["through"].values()),
            "direct": c["direct"],
            "through": [{"symbol": s, "weight": w} for s, w in sorted(c["through"].items(), key=lambda i: -i[1])],
        }
        for c in companies.values()
    ]
    out.sort(key=lambda c: -c["weight"])
    # A company bought directly is always worth showing next to what the funds add to it.
    shown = [c for i, c in enumerate(out) if i < SHOWN or c["direct"]]
    rest = sum(c["weight"] for c in out) - sum(c["weight"] for c in shown)
    return {"companies": shown, "count": len(out), "rest": max(0.0, rest)}


def of_portfolio(holdings: list[dict]) -> dict | None:
    """None without a fund, or while a missing price leaves the weights unknown."""
    if not holdings or any(h["weight"] is None for h in holdings):
        return None

    def is_fund(symbol: str) -> bool:
        try:
            return bool(market.profile(symbol).get("fund"))
        except Exception:
            return False

    # Bitcoin and gold are not companies.
    apart = sum(h["weight"] for h in holdings if h.get("kind", "share") != "share")
    holdings = [h for h in holdings if h.get("kind", "share") == "share"]
    symbols = [h["symbol"] for h in holdings]
    with ThreadPoolExecutor(4) as pool:
        kinds = dict(zip(symbols, pool.map(is_fund, symbols), strict=True))
        if not any(kinds.values()):
            return None
        nested = [s for found in pool.map(_ready, [s for s, fund in kinds.items() if fund]) for s in found]
        list(pool.map(_ready, nested))
    out = look_through(holdings, lambda s: kinds[s])
    return out | {"other": out["other"] + apart}


def _ready(symbol: str) -> list[str]:
    """Load a fund's list ahead, so that several load side by side. Returns the funds inside it."""
    try:
        return [r["symbol"] for r in inside(symbol)["rows"] if r.get("fund") and r["symbol"]]
    except Exception:
        log.warning("Holdings of %s did not load", symbol)
        return []
