"""HTTP API. Read-only market data: there is no order or exchange code anywhere in this project."""

import asyncio
import contextlib
import datetime as dt
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import (
    alerts,
    changes,
    config,
    dividends,
    drivers,
    earnings,
    events,
    falls,
    feeds,
    financials,
    funds,
    income,
    insiders,
    journal,
    market,
    news,
    normal,
    outlook,
    portfolio,
    practice,
    screener,
    screens,
    selling,
    signs,
    strategy,
    trend,
    upcoming,
    watchlist,
)
from .cache import clear_all, ttl_cache

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("edgar").setLevel(logging.WARNING)  # it describes every page it reads
log = logging.getLogger(__name__)

TICKER = r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$"
Ticker = Annotated[str, Path(pattern=TICKER)]
DIST = config.ROOT / "frontend" / "dist"


async def every_15_minutes():
    """Load the market at startup. Then keep saved screens and results dates current, and send any new alerts."""
    while True:
        try:
            snap = await asyncio.to_thread(screener.snapshot)
            await asyncio.to_thread(screens.refresh, snap["rows"])
        except Exception:
            log.warning("Screen refresh failed; trying again in 15 minutes", exc_info=True)
        try:
            await asyncio.to_thread(alerts.run)
        except Exception:
            log.warning("Alerts could not be checked; trying again in 15 minutes", exc_info=True)
        try:
            await asyncio.to_thread(upcoming.view)
        except Exception:
            log.warning("Coming results could not be checked; trying again in 15 minutes", exc_info=True)
        await asyncio.sleep(15 * 60)


_prepared: dict[str, str | None] = {}


def prepare_reports() -> None:
    """Read the filings of followed companies in advance, because the first time is slow."""
    for symbol in sorted({*watchlist.saved()[0], *portfolio.held()}):
        try:
            newest = next((f["id"] for f in events.filings(symbol) if f["form"] in events.REPORTS), None)
            if symbol in _prepared and _prepared[symbol] == newest:
                continue
            if symbol in _prepared:
                changes.changes.clear()  # a new report came out
            changes.changes(symbol)
            insiders.insiders(symbol)
            signs.signs(symbol)
        except market.DataUnavailable:
            pass  # a fund, for example, has no reports
        except Exception:
            log.warning("Could not prepare %s", symbol, exc_info=True)
            continue
        _prepared[symbol] = newest


async def keep_reports_ready():
    while True:
        try:
            await asyncio.to_thread(prepare_reports)
        except Exception:
            log.warning("Reports could not be prepared", exc_info=True)
        await asyncio.sleep(10 * 60)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    tasks = [asyncio.create_task(every_15_minutes()), asyncio.create_task(keep_reports_ready())]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="Monarch Market Intelligence (MMI)", lifespan=lifespan)
# Other websites could otherwise point their own address at this computer and read the portfolio.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.exception_handler(market.DataUnavailable)
async def unavailable(_: Request, exc: market.DataUnavailable):
    return JSONResponse({"detail": str(exc)}, status_code=404)


@app.exception_handler(portfolio.BadTrade)
async def bad_trade(_: Request, exc: portfolio.BadTrade):
    return JSONResponse({"detail": str(exc)}, status_code=422)


class Range(BaseModel):
    min: float | None = None
    max: float | None = None


class Filters(BaseModel):
    sectors: list[str] = []
    ranges: dict[str, Range] = {}

    @field_validator("ranges")
    @classmethod
    def known_fields(cls, value):
        unknown = set(value) - set(screener.NUMERIC_FIELDS)
        if unknown:
            raise ValueError(f"unknown filter: {', '.join(sorted(unknown))}")
        return value


class NewScreen(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    filters: Filters


class Backtest(BaseModel):
    symbol: str = Field(pattern=TICKER)
    strategy: str
    fee_pct: float = Field(0.05, ge=0, le=1)

    @field_validator("strategy")
    @classmethod
    def known_strategy(cls, value):
        if value not in strategy.STRATEGIES:
            raise ValueError("unknown strategy")
        return value


class Reminders(BaseModel):
    remind: bool
    reason: bool


class Contact(BaseModel):
    name: str = Field(max_length=80)
    email: str = Field(max_length=120)


class Threshold(BaseModel):
    threshold: float = Field(ge=1, le=50)


class Trade(BaseModel):
    symbol: str = Field(pattern=TICKER)
    day: dt.date
    side: Literal["buy", "sell"]
    shares: float
    price: float
    fee: float = 0


class Start(BaseModel):
    cash: float = Field(allow_inf_nan=False)


class Order(BaseModel):
    symbol: str = Field(pattern=TICKER)
    side: Literal["buy", "sell"]
    shares: float | None = Field(None, allow_inf_nan=False)
    dollars: float | None = Field(None, allow_inf_nan=False)
    limit: float | None = Field(None, allow_inf_nan=False)


class File(BaseModel):
    text: str = Field(max_length=2_000_000)
    save: bool = False


class Condition(BaseModel):
    kind: str
    value: float = Field(0, ge=-1e6, le=1e9, allow_inf_nan=False)

    @field_validator("kind")
    @classmethod
    def known_kind(cls, value):
        if value not in journal.KINDS:
            raise ValueError("unknown condition")
        return value


class Note(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    conditions: list[Condition] = Field([], max_length=journal.MOST)


@app.get("/api/market")
def get_market():
    return screener.snapshot()


@app.post("/api/screen")
def run_screen(filters: Filters):
    return {"symbols": screener.apply_filters(screener.snapshot()["rows"], filters.model_dump())}


@app.get("/api/screens")
def list_screens():
    return screens.refresh(screener.snapshot()["rows"])


@app.post("/api/screens", status_code=201)
def save_screen(screen: NewScreen):
    return screens.save(screen.name.strip(), screen.filters.model_dump(), screener.snapshot()["rows"])


@app.delete("/api/screens/{screen_id}", status_code=204)
def delete_screen(screen_id: int):
    if not screens.delete(screen_id):
        raise HTTPException(404, "That screen no longer exists.")


@app.get("/api/watchlist")
def get_watchlist():
    return watchlist.view()


@app.get("/api/watchlist/events")
def get_watchlist_events():
    return events.view()


@app.get("/api/watchlist/news")
def get_watchlist_news():
    return news.view()


@app.get("/api/watchlist/upcoming")
def get_upcoming():
    return upcoming.view()


@app.get("/api/reminders")
def get_reminders():
    return {**upcoming.reminders(), "channels": list(alerts.channels())}


@app.put("/api/reminders", status_code=204)
def set_reminders(body: Reminders):
    upcoming.set_reminders(body.remind, body.reason)


@app.put("/api/watchlist", status_code=204)
def set_watchlist_threshold(body: Threshold):
    watchlist.set_threshold(body.threshold)


@app.put("/api/watchlist/{symbol}", status_code=204)
def watch(symbol: Ticker):
    try:
        watchlist.add(symbol.upper())
    except watchlist.WatchlistFull as exc:
        raise HTTPException(422, str(exc)) from exc


@app.delete("/api/watchlist/{symbol}", status_code=204)
def unwatch(symbol: Ticker):
    watchlist.remove(symbol.upper())


@app.get("/api/portfolio")
def get_portfolio():
    return portfolio.view()


@app.delete("/api/portfolio", status_code=204)
def delete_portfolio():
    portfolio.delete_all()


@app.post("/api/portfolio/trades", status_code=204)
def add_trade(trade: Trade):
    portfolio.add([portfolio.tidy(trade.model_dump())])


@app.delete("/api/portfolio/trades/{trade_id}", status_code=204)
def delete_trade(trade_id: int):
    if not portfolio.delete(trade_id):
        raise HTTPException(404, "That trade no longer exists.")


@app.post("/api/portfolio/import")
def import_trades(file: File):
    found = portfolio.preview(file.text)
    if file.save:
        portfolio.add(found["trades"])
    return found


@app.get("/api/portfolio/copy")
def copy_trades():
    name = f"mmi-trades-{dt.date.today()}.csv"
    headers = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
    return Response(portfolio.as_csv(), media_type="text/csv; charset=utf-8", headers=headers)


@app.get("/api/portfolio/inside")
def portfolio_inside():
    return funds.of_portfolio(portfolio.view()["holdings"])


@app.get("/api/portfolio/falls")
def portfolio_falls():
    return falls.of_portfolio(portfolio.view()["holdings"])


@app.get("/api/portfolio/income")
def portfolio_income():
    return income.of_portfolio(portfolio.view()["holdings"])


@app.get("/api/portfolio/sell/{symbol}")
def sell_check(symbol: Ticker, shares: Annotated[float | None, Query(allow_inf_nan=False)] = None):
    return selling.check(symbol.upper().replace(".", "-"), shares)


@app.get("/api/practice")
def get_practice():
    return practice.view()


@app.post("/api/practice", status_code=204)
def start_practice(body: Start):
    practice.start(body.cash)


@app.delete("/api/practice", status_code=204)
def close_practice():
    practice.close()


@app.get("/api/practice/inside")
def practice_inside():
    return funds.of_portfolio(practice.view().get("holdings", []))


@app.get("/api/practice/ticket/{symbol}")
def practice_ticket(symbol: Ticker):
    return practice.ticket(symbol.upper().replace(".", "-"))


@app.post("/api/practice/orders", status_code=201)
def place_order(order: Order):
    symbol = order.symbol.upper().replace(".", "-")
    return practice.place(symbol, order.side, order.shares, order.dollars, order.limit)


@app.delete("/api/practice/orders/{order_id}", status_code=204)
def cancel_order(order_id: int):
    if not practice.cancel(order_id):
        raise HTTPException(409, "That order is no longer waiting.")


@app.get("/api/journal")
def get_journal():
    return journal.view()


@app.get("/api/journal/{symbol}")
def get_note(symbol: Ticker):
    return next(iter(journal.view(symbol.upper())), None)


@app.put("/api/journal/{symbol}", status_code=204)
def save_note(symbol: Ticker, note: Note):
    watchlist.latest_quote(symbol.upper())  # refuses a stock that does not exist
    journal.save(symbol.upper(), note.text.strip(), [(c.kind, c.value) for c in note.conditions])


@app.delete("/api/journal/{symbol}", status_code=204)
def delete_note(symbol: Ticker):
    journal.delete(symbol.upper())


@app.get("/api/search")
def search(q: Annotated[str, Query(max_length=60)] = ""):
    return market.search(q)


@app.get("/api/company/{symbol}")
def company(symbol: Ticker):
    return market.profile(symbol.upper())


@app.get("/api/company/{symbol}/prices")
def prices(symbol: Ticker):
    quote = market.profile(symbol.upper())
    close = market.closes_to_now(market.daily(symbol.upper(), 5, False)["Close"], quote["price"], quote["price_time"])
    peak = close.cummax()
    return [
        {"date": d.date().isoformat(), "close": round(c, 4), "drawdown": round((c / p - 1) * 100, 2)}
        for d, c, p in zip(close.index, close, peak, strict=True)
    ]


@app.get("/api/company/{symbol}/intraday")
def intraday(symbol: Ticker, days: Literal["1", "5"] = "1"):
    return trend.intraday(symbol.upper(), int(days))


@app.get("/api/company/{symbol}/returns")
def company_returns(symbol: Ticker):
    return trend.against_market(symbol.upper())


@app.get("/api/company/{symbol}/normal")
def company_normal(symbol: Ticker):
    return normal.normal(symbol.upper())


@app.get("/api/company/{symbol}/outlook")
def company_outlook(
    symbol: Ticker,
    growth: Annotated[float | None, Query(ge=-30, le=50, allow_inf_nan=False)] = None,
    later: Annotated[float | None, Query(ge=2, le=150, allow_inf_nan=False)] = None,
):
    return outlook.outlook(symbol.upper(), growth, later)


@app.get("/api/company/{symbol}/drivers")
def company_drivers(symbol: Ticker):
    return drivers.drivers(symbol.upper())


@app.get("/api/company/{symbol}/dividends")
def company_dividends(symbol: Ticker):
    return dividends.dividends(symbol.upper())


@app.get("/api/company/{symbol}/financials")
def company_financials(symbol: Ticker):
    return financials.financials(symbol.upper())


@app.get("/api/company/{symbol}/changes")
def company_changes(symbol: Ticker):
    return changes.changes(symbol.upper())


@app.get("/api/company/{symbol}/insiders")
def company_insiders(symbol: Ticker):
    return insiders.insiders(symbol.upper())


@app.get("/api/company/{symbol}/signs")
def company_signs(symbol: Ticker):
    return signs.signs(symbol.upper())


@app.get("/api/company/{symbol}/earnings")
def company_earnings(symbol: Ticker):
    return earnings.earnings(symbol.upper())


@app.get("/api/company/{symbol}/upcoming")
def company_upcoming(symbol: Ticker):
    return upcoming.next_results(symbol.upper())


@app.get("/api/status")
def status():
    return {
        "feeds": feeds.status(),
        "alerts": list(alerts.channels()),
        "backup": bool(config.setting("ALPHA_VANTAGE_KEY")),
        "sec": bool(config.sec_identity()),
        "contact": config.contact_from(),
    }


@app.put("/api/contact", status_code=204)
def save_contact(body: Contact):
    """The contact that the SEC asks for. It is never sent back to the page."""
    try:
        config.save_contact(body.name, body.email)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    clear_all()  # answers worked out without the filings


def _compare_one(symbol: str) -> dict:
    try:
        data = financials.financials(symbol)
        return {**market.profile(symbol), "source": data["source"], "annual": data["annual"], "error": None}
    except Exception:
        log.warning("Compare failed for %s", symbol, exc_info=True)
        return {"symbol": symbol, "name": symbol, "annual": [], "error": f"No data found for {symbol}."}


@app.get("/api/compare")
def compare(tickers: Annotated[list[Annotated[str, Query(pattern=TICKER)]], Query(min_length=1, max_length=5)]):
    unique = list(dict.fromkeys(t.upper() for t in tickers))
    with ThreadPoolExecutor(3) as pool:
        return list(pool.map(_compare_one, unique))


@app.get("/api/strategies")
def list_strategies():
    return strategy.STRATEGIES


@ttl_cache(3600)
def _backtest(symbol: str, name: str, fee_pct: float) -> dict:
    return strategy.run(market.daily(symbol, 10, True), name, fee_pct / 100)


@app.post("/api/backtest")
def backtest(req: Backtest):
    try:
        return _backtest(req.symbol.upper(), req.strategy, req.fee_pct)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        return FileResponse(DIST / "index.html")
