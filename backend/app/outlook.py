"""What a share could return over five years, if its profit grows by so much and people pay so much for that profit.

Both numbers are guesses, so the reader can change them. The app's own guesses are careful ones: growth is pulled
towards what is ordinary, and the price of profit goes only halfway back to what is usual. The page says so.

A rising price is shown but never counts. For 500 companies over 15 years, shares above their 200-day average that
had also beaten the market went on to beat it in the next year 50% of the time. Those that were below it and had
lagged did so 51% of the time.
"""

import logging
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from statistics import mean, median

import yfinance as yf
from yfinance.data import YfData

from . import dividends, drivers, feeds, financials, market, normal, screener, upcoming
from .cache import ttl_cache
from .indicators import sma
from .screener import clean

log = logging.getLogger(__name__)
YEARS = 5
USUAL_RETURN = 10.0  # percent a year: about what the S&P 500 has returned since 1926, with dividends
USUAL_GROWTH = 6.0  # percent a year: about how fast the profits of large US companies have grown
SAFE = 4.0  # percent a year, if the government bond's yield cannot be loaded
GROWTH = (-5.0, 15.0)  # few companies grow faster than this for five years
PRICED = (8.0, 35.0)  # times profit
WORSE_GROWTH, WORSE_PRICED = 5.0, 0.2  # how far off the guesses may easily be
APART = 1.5  # the highest forecast over the lowest
TOO_GOOD = 20.0  # percent a year. The market rarely leaves this much lying around
MOST_RISKS = 4


# --- The sums -------------------------------------------------------------------------------------


def yearly(growth: float, now: float, later: float, pays: float) -> float:
    """Percent a year from profit growth, a change in what people pay for profit, and dividends."""
    return 100 * ((1 + growth / 100) * (later / now) ** (1 / YEARS) - 1) + pays


def cases(growth: float, now: float, later: float, pays: float) -> dict:
    """The guesses as they are, and with both somewhat worse or better."""
    return {
        "middle": yearly(growth, now, later, pays),
        "low": yearly(growth - WORSE_GROWTH, now, later * (1 - WORSE_PRICED), pays),
        "high": yearly(growth + WORSE_GROWTH, now, later * (1 + WORSE_PRICED), pays),
    }


def lean(found: dict, safe: float) -> str:
    """Bullish beats what the whole market usually returns. Bearish does not even beat a government bond."""
    if found["middle"] >= USUAL_RETURN:
        return "bullish"
    return "bearish" if found["middle"] < safe else "neutral"


def doubts(side: str, found: dict, safe: float, facts: dict) -> list[str]:
    """Everything that makes the outlook less sure. Any of them makes the confidence low."""
    out = []
    luck = {"bullish": found["low"] < safe, "bearish": found["high"] >= USUAL_RETURN, "neutral": True}
    if luck[side]:
        out.append("numbers only a little different would change the answer")
    if found["middle"] > TOO_GOOD:
        out.append("a return this high usually means that investors see a problem these numbers do not show")
    if facts["losses"]:
        out.append("it made a loss in at least one of the last five years")
    if facts["apart"] is None:
        out.append("no analysts' forecasts were found")
    elif facts["apart"] >= APART:
        out.append("analysts disagree widely about next year")
    if facts["short"]:
        out.append("there are few years of figures to go by")
    return out


def _inside(value: float, limits: tuple[float, float]) -> float:
    return min(max(value, limits[0]), limits[1])


def our_growth(ahead: float | None, past: float | None) -> float | None:
    """Between next year's forecast, the company's own past, and what is ordinary. Fast growth seldom lasts."""
    known = [_inside(v, GROWTH) for v in (ahead, past) if v is not None]
    return float(round(mean([*known, USUAL_GROWTH]))) if known else None


def our_multiple(now: float, usual: float | None, alike: float | None) -> float | None:
    """Halfway from what people pay today to what is usual for this company and for similar ones."""
    known = [_inside(v, PRICED) for v in (usual, alike) if v is not None]
    return float(round(math.sqrt(now * mean(known)))) if known else None


# --- What is known --------------------------------------------------------------------------------


def _fetch(symbol: str) -> dict:
    """Analysts' average forecasts of profit per share, for this financial year and the next."""
    YfData.cache_get.cache_clear()  # yfinance would repeat its first answer until the app restarts
    ticker = yf.Ticker(symbol)
    table = ticker.earnings_estimate
    if table is None or table.empty or "+1y" not in table.index:
        raise market.DataUnavailable(f"No forecasts found for {symbol}.")
    trend = ticker.eps_trend
    before = clean(trend.loc["+1y", "90daysAgo"]) if trend is not None and "+1y" in trend.index else None
    this, then = table.loc["0y"], table.loc["+1y"]
    return {
        "last": clean(this["yearAgoEps"]),
        "this": clean(this["avg"]),
        "next": clean(then["avg"]),
        "low": clean(then["low"]),
        "high": clean(then["high"]),
        "analysts": int(then["numberOfAnalysts"]) if then["numberOfAnalysts"] == then["numberOfAnalysts"] else 0,
        "before": before,
        "currency": this.get("currency"),
        "adjusted": this.get("methodology") == "normalized",
    }


def forecasts(symbol: str) -> dict | None:
    try:
        feed = f"{market.YAHOO}: analysts' forecasts"
        found = feeds.with_copy(feed, f"forecast_{symbol}", lambda: _fetch(symbol), (market.DataUnavailable,))
    except Exception:
        log.warning("No forecasts for %s", symbol, exc_info=True)
        return None
    return found if found["analysts"] >= 3 else None


def _grew(now: float | None, before: float | None) -> float | None:
    """Growth in percent, which means nothing from a loss."""
    return 100 * (now / before - 1) if now is not None and before and before > 0 else None


def sales_growth(annual: list[dict]) -> tuple[float | None, int]:
    """The middle one of up to five yearly growth rates, and how many there are.

    From the first year to the last would mostly show whether the first was a bad one, such as 2020.
    """
    rates = [
        _grew(b["revenue"], a["revenue"])
        for a, b in zip(annual[-6:], annual[-5:] if len(annual) > 5 else annual[1:], strict=False)
        if a["revenue"] and b["revenue"]
    ]
    return (median(rates), len(rates)) if len(rates) >= 2 else (None, 0)


def ordinary_profit(ahead: dict) -> tuple[float | None, bool]:
    """This year's expected profit per share, and whether it is an ordinary year.

    One that sticks out from both the last year and the next holds a one-off, such as a large charge or gain.
    """
    last, this, then = ahead["last"], ahead["this"], ahead["next"]
    if this is None:
        return None, False
    if last and then and last > 0 and then > 0 and (this < 0.8 * min(last, then) or this > 1.1 * max(last, then)):
        return (last + then) / 2, False
    return this, True


def profit_multiple(price: float, trailing: float | None, ahead: dict | None) -> tuple[float | None, float]:
    """Price over this year's expected profit, and what makes past multiples fit it.

    The past year's reported profit can hold one-off charges, which would make a share look dear. Forecasts
    leave them out, so where they do, past multiples are lowered to match.
    """
    each = ordinary_profit(ahead)[0] if ahead and ahead["currency"] == "USD" else None
    if not each or each <= 0:
        return trailing, 1.0
    now = price / each
    fit = _inside(now / trailing, (0.6, 1.0)) if ahead["adjusted"] and trailing else 1.0
    return now, fit


# --- In words -------------------------------------------------------------------------------------


def _say(value: float, digits: int = 0) -> str:
    return f"{value:.{digits}f}%"


def reasons(facts: dict) -> list[dict]:
    """What speaks for the share and against it. A figure that is neither good nor bad is left out."""
    out = []

    def add(up: bool, text: str) -> None:
        out.append({"up": up, "text": text})

    ahead, past, sales, moved = facts["ahead"], facts["past"], facts["sales"], facts["moved"]
    if ahead is not None and (ahead >= 10 or ahead < 3):
        verb = f"grow {_say(ahead)}" if ahead >= 0 else f"fall {_say(-ahead)}"
        add(ahead >= 10, f"Analysts expect profit to {verb} next year.")
    if moved is not None and abs(moved) >= 3:
        verb = "raised" if moved > 0 else "cut"
        add(
            moved > 0,
            f"Analysts have {verb} their profit forecast for next year by {_say(abs(moved))} in three months.",
        )
    if past is not None and (past >= 8 or past < 2):
        verb = f"grown {_say(past)}" if past >= 0 else f"shrunk {_say(-past)}"
        add(past >= 8, f"Sales have {verb} in a typical year of the last {facts['past_years']}.")
    if sales is not None and (sales >= 8 or sales <= -1):
        verb = f"up {_say(sales)}" if sales >= 0 else f"down {_say(-sales)}"
        add(sales >= 8, f"Sales in its latest quarter were {verb} from a year earlier.")
    if facts["now"] and facts["usual"] and not facts["property"] and abs(facts["now"] / facts["usual"] - 1) > 0.1:
        less = facts["now"] < facts["usual"]
        word = "less" if less else "more"
        text = f"People pay {word} than usual for its profit: {facts['now']:.0f} times, against {facts['usual']:.0f}."
        add(less, text)
    if facts["pays"] >= 2:
        add(True, f"Its dividend adds {_say(facts['pays'], 1)} a year.")
    return out


def risks(facts: dict) -> list[str]:
    """What could go wrong, from this company's own figures. The most serious come first."""
    out = []
    if facts["loss"]:
        out.append("It made a loss over the past year.")
    if facts["cover"] is not None and facts["cover"] > 100:
        out.append("It pays more in dividends than it can spare, so they could be cut.")
    if facts["debt"] is not None and facts["debt"] >= 4:
        out.append(f"Its debt is {facts['debt']:.0f} times the cash its business brings in each year.")
    if facts["now"] and facts["usual"] and not facts["property"] and facts["now"] > 1.15 * facts["usual"]:
        drop = 100 * (1 - facts["usual"] / facts["now"])
        out.append(f"If people went back to paying what they usually do, the price would be {_say(drop)} lower.")
    if facts["results"]:
        out.append(f"Results are due around {facts['results']}, and can move the price a lot.")
    if facts["apart"] and facts["apart"] >= APART:
        out.append("Analysts are far apart, so surprises are likely.")
    if facts["times"] and facts["times"] >= 1.3:
        out.append(f"It usually falls more than the market: about {facts['times']:.1f}% for every 1%.")
    if facts["drop"] is not None and facts["drop"] <= -25:
        out.append(f"It has fallen {_say(-facts['drop'])} from a high within the past five years. It can happen again.")
    return out[:MOST_RISKS]


# --- Putting it together --------------------------------------------------------------------------


def _try(what: str, symbol: str, work, otherwise=None):
    try:
        return work()
    except Exception:
        log.warning("No %s for the outlook of %s", what, symbol, exc_info=True)
        return otherwise


def _bond() -> float:
    close = market.daily(drivers.DRIVERS["rates"][0], YEARS, True)["Close"]
    return float(close.iloc[-1])


def _debt(annual: list[dict], sector: str | None) -> float | None:
    if sector == "Financial Services" or not annual:
        return None  # lending is a bank's business
    debt, cash = annual[-1]["debt"], annual[-1]["operating_cash_flow"]
    return debt / cash if debt and cash and cash > 0 else None


def _results(symbol: str, today: date) -> str | None:
    day = upcoming.next_results(symbol)["date"]
    if not day or date.fromisoformat(day) > today + timedelta(days=14):
        return None
    return f"{date.fromisoformat(day):%B} {date.fromisoformat(day).day}"


@ttl_cache(1800)
def _known(symbol: str) -> dict | None:
    """Every figure the outlook uses. None for a fund, whose profit is that of many companies."""
    profile = market.profile(symbol)
    if profile.get("fund"):
        return None
    today = datetime.now(market.NY).date()
    nothing = {"annual": [], "quarter": None, "valuation": []}
    with ThreadPoolExecutor(5) as pool:  # each comes from another place, and some take seconds
        books = pool.submit(_try, "figures", symbol, lambda: financials.financials(symbol), nothing)
        ahead = pool.submit(forecasts, symbol)
        link = pool.submit(_try, "market link", symbol, lambda: drivers.drivers(symbol)["market"])
        pays = pool.submit(
            _try, "dividends", symbol, lambda: dividends.dividends(symbol), {"pays": None, "cover": None}
        )
        results = pool.submit(_try, "results date", symbol, lambda: _results(symbol, today))
    books, ahead, link, pays, results = (f.result() for f in (books, ahead, link, pays, results))
    annual = books["annual"]
    past, past_years = sales_growth(annual)
    now, fit = profit_multiple(profile["price"], profile["pe"], ahead)
    history = [v["pe"] for v in financials.last_years(books["valuation"], YEARS) if v["pe"] is not None]
    if not history or not profile["pe"] or abs(history[-1] / profile["pe"] - 1) > normal.OFF:
        history = []  # counted differently from the figure shown, so it cannot be compared
    rows = _try("companies to compare", symbol, lambda: screener.at_once()[0]["rows"], [])
    alike = normal.similar(symbol, rows, profile["sector"])
    sold = next((x for x in (books["quarter"] or {}).get("lines", []) if x["line"] == "revenue"), None)
    close = market.daily(symbol, 5, False)["Close"]
    average = float(sma(close, 200).iloc[-1]) if len(close) >= 200 else None
    steady = pays["pays"] and not pays["pays"]["stopped"]
    return {
        "price": profile["price"],
        "property": profile["sector"] == "Real Estate",
        "now": now,
        "usual": fit * median(history) if len(history) >= normal.WEEKS else None,
        "alike": fit * alike["typical"] if alike else None,
        "alike_name": alike["name"] if alike else None,
        "ahead": _grew(ahead["next"], ahead["this"]) if ahead and ordinary_profit(ahead)[1] else None,
        "moved": _grew(ahead["next"], ahead["before"]) if ahead else None,
        "apart": ahead["high"] / ahead["low"] if ahead and ahead["low"] and ahead["low"] > 0 else None,
        "past": past,
        "past_years": past_years,
        "sales": _grew(sold["now"], sold["year_ago"]) if sold else None,
        "pays": (pays["pays"]["yield"] or 0.0) if steady else 0.0,
        "cover": pays["cover"]["share"] if pays["cover"] else None,
        "loss": bool(profile.get("loss")),
        "losses": any((y["net_income"] or 0) < 0 for y in annual[-5:]),
        "short": past_years < 4,
        "debt": _debt(annual, profile["sector"]),
        "results": results,
        "times": link["times"] if link and link["sure"] else None,
        "drop": 100 * float((close / close.cummax() - 1).min()),
        "trend": 100 * (profile["price"] / average - 1) if average else None,
        "safe": _try("bond yield", symbol, _bond, SAFE),
    }


def outlook(symbol: str, growth: float | None = None, later: float | None = None) -> dict:
    """`growth` and `later` are the reader's own numbers, where they changed ours."""
    facts = _known(symbol)
    if facts is None:
        return {"guess": None, "why_not": "fund", "reasons": [], "risks": [], "trend": None}
    out = {"guess": None, "why_not": None, "reasons": reasons(facts), "risks": risks(facts), "trend": facts["trend"]}
    now = facts["now"]
    ours = {
        "growth": our_growth(facts["ahead"], facts["past"]),
        "later": our_multiple(now, facts["usual"], facts["alike"]) if now else None,
    }
    if not now or ours["growth"] is None or ours["later"] is None:
        return out | {"why_not": "loss" if facts["loss"] and not now else "figures"}
    if facts["property"]:
        # Wear on buildings, which costs no cash, makes its profit look far smaller than what it earns.
        return out | {"why_not": "property"}
    used = {
        "growth": ours["growth"] if growth is None else growth,
        "later": ours["later"] if later is None else later,
    }
    found = cases(used["growth"], now, used["later"], facts["pays"])
    side = lean(found, facts["safe"])
    why = doubts(side, found, facts["safe"], facts)

    def price(case: str) -> float:
        return facts["price"] * (1 + (found[case] - facts["pays"]) / 100) ** YEARS

    out["guess"] = {
        "lean": side,
        "confidence": "low" if why else "medium",
        "doubts": why,
        "years": YEARS,
        "yearly": found,
        "price": {case: price(case) for case in found},
        "used": used,
        "ours": ours,
        "own": growth is not None or later is not None,
        "now": now,
        "pays": facts["pays"],
        "safe": facts["safe"],
        "usual_return": USUAL_RETURN,
        "from": {k: facts[k] for k in ("ahead", "past", "past_years", "usual", "alike", "alike_name")},
    }
    return out
