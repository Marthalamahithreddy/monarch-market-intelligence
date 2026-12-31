"""HTTP API. Read-only market data: there is no order or exchange code anywhere in this project."""

import asyncio
import contextlib
import datetime as dt
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Path, Query, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator, model_validator

import icon
import installed
import shortcut

from . import (
    accounts,
    afterwards,
    alerts,
    arrange,
    backup,
    blend,
    changes,
    config,
    costs,
    dividends,
    drivers,
    earnings,
    events,
    falls,
    feeds,
    financials,
    funds,
    goals,
    income,
    insiders,
    investors,
    journal,
    lasting,
    lessons,
    listings,
    many,
    market,
    match,
    mix,
    monthly,
    newer,
    newreports,
    news,
    normal,
    notices,
    outlook,
    own,
    parts,
    past,
    phrases,
    portfolio,
    practice,
    pricealerts,
    progress,
    regular,
    renamed,
    replay,
    rivals,
    rules,
    saving,
    screener,
    screens,
    selling,
    sharing,
    signs,
    soon,
    space,
    spinoffs,
    stopping,
    strategy,
    strength,
    tables,
    together,
    trend,
    tryit,
    upcoming,
    update,
    watchlist,
    year,
)
from .cache import clear_all, ttl_cache

_said = logging.StreamHandler()
_said.setFormatter(config.WithoutKeys("%(levelname)s %(name)s: %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[_said])
logging.getLogger("edgar").setLevel(logging.WARNING)  # it describes every page it reads
log = logging.getLogger(__name__)

TICKER = r"^([A-Za-z][A-Za-z0-9.\-]{0,9}|GC=F)$"  # the last one is gold
Ticker = Annotated[str, Path(pattern=TICKER)]
# Which accounts: "all", an account's number, or "person:" and a name
Scope = Annotated[str, Query(alias="in", max_length=80)]
DIST = config.ROOT / "frontend" / "dist"


async def own_prices_first():
    """What the first page shows. Yahoo wants a new visitor to introduce itself, which takes a moment as well."""
    try:
        await asyncio.to_thread(lambda: market.ask_ahead({*watchlist.saved()[0], *portfolio.held(), "SPY"}))
    except Exception:
        log.warning("The first prices did not load; each page asks for its own", exc_info=True)


async def every_15_minutes():
    """Load the market at startup. Then keep saved screens and results dates current, and send any new alerts."""
    await asyncio.sleep(3)  # the page that somebody just opened comes first
    while True:
        try:
            await asyncio.to_thread(screens.refresh, await asyncio.to_thread(screener.everything))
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


async def load_names():
    """The search box needs the list of companies, which can take a few seconds to arrive."""
    try:
        await asyncio.to_thread(market.tickers)
    except Exception:
        log.warning("The list of companies did not load; trying again when it is needed", exc_info=True)


async def watch_prices():
    """Price alerts cannot wait for the 15 minutes the rest takes."""
    while True:
        await asyncio.sleep(3 * 60)
        try:
            await asyncio.to_thread(alerts.run_prices)
        except Exception:
            log.warning("Price alerts could not be checked; trying again in 3 minutes", exc_info=True)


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
    await asyncio.sleep(20)
    while True:
        try:
            await asyncio.to_thread(prepare_reports)
        except Exception:
            log.warning("Reports could not be prepared", exc_info=True)
        for keep_current in (renamed.follow, renamed.settle):
            try:
                await asyncio.to_thread(keep_current)
            except Exception:
                log.warning("Changed tickers could not be looked up", exc_info=True)
        try:
            await asyncio.to_thread(spinoffs.learn_all)
        except Exception:
            log.warning("Spin-offs could not be looked up", exc_info=True)
        await asyncio.sleep(10 * 60)


async def know_the_calendar():
    """Days on which the exchange stays shut without a plan."""
    await asyncio.sleep(40)
    while True:
        try:
            await asyncio.to_thread(market.learn_closings)
        except Exception:
            log.warning("Unplanned closings could not be looked up", exc_info=True)
        await asyncio.sleep(10 * 60)


async def back_up_daily():
    while True:
        try:
            await asyncio.to_thread(backup.daily)
        except Exception:
            log.warning("The daily backup failed; trying again in an hour", exc_info=True)
        await asyncio.sleep(60 * 60)


async def look_for_newer():
    while True:
        try:
            await asyncio.to_thread(newer.check)
        except Exception as exc:
            log.info("Could not ask whether a newer MMI is out: %s", exc)
        await asyncio.sleep(60 * 60)


async def know_the_strong():
    """The yearly figures of all companies. They come once a week, and soon after an SEC contact is added."""
    await asyncio.sleep(15)  # prices first
    while True:
        try:
            if await asyncio.to_thread(strength.keep_current):
                screener.snapshot.clear()
        except Exception:
            log.warning("The figures of all companies did not arrive; trying again in an hour", exc_info=True)
        await asyncio.sleep(60)


async def save_space():
    while True:
        try:
            await asyncio.to_thread(space.trim_log)
            await asyncio.to_thread(space.trim)
        except Exception:
            log.warning("Old SEC files could not be deleted; trying again in an hour", exc_info=True)
        await asyncio.sleep(60 * 60)


def protect() -> None:
    """Before anything else touches the user's data or asks for prices."""
    for step in (config.keep_private, backup.on_start, market.open_notes):
        try:
            step()
        except Exception:
            log.warning("%s failed", step.__name__, exc_info=True)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(protect)
    jobs = (
        own_prices_first,
        load_names,
        every_15_minutes,
        watch_prices,
        keep_reports_ready,
        back_up_daily,
        save_space,
        look_for_newer,
    )
    jobs = (*jobs, know_the_strong, know_the_calendar)
    tasks = [asyncio.create_task(job()) for job in jobs]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="Monarch Market Intelligence (MMI)", lifespan=lifespan)
# Other websites could otherwise point their own address at this computer and read the portfolio.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.middleware("http")
async def own_pages_only(request: Request, call_next):
    """Another website, open in the same browser, must not be able to change or replace the user's data."""
    if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        return JSONResponse({"detail": "Only MMI's own pages can do that."}, status_code=403)
    return await call_next(request)


@app.exception_handler(backup.BackupFailed)
async def backup_failed(_: Request, exc: backup.BackupFailed):
    return JSONResponse({"detail": str(exc)}, status_code=507)


@app.exception_handler(update.CannotUpdate)
async def cannot_update(_: Request, exc: update.CannotUpdate):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(icon.Cannot)
@app.exception_handler(installed.Cannot)
@app.exception_handler(stopping.CannotStop)
@app.exception_handler(shortcut.Cannot)
async def cannot_set_up(_: Request, exc: shortcut.Cannot):
    return JSONResponse({"detail": str(exc)}, status_code=409)


@app.exception_handler(sharing.BadSetup)
@app.exception_handler(backup.BadBackup)
async def bad_backup(_: Request, exc: Exception):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(market.DataUnavailable)
async def unavailable(_: Request, exc: market.DataUnavailable):
    return JSONResponse({"detail": str(exc)}, status_code=404)


@app.exception_handler(portfolio.BadTrade)
@app.exception_handler(watchlist.WatchlistFull)
@app.exception_handler(rivals.BadRivals)
@app.exception_handler(watchlist.BadGroup)
@app.exception_handler(tables.BadFile)
async def bad_trade(_: Request, exc: Exception):
    return JSONResponse({"detail": str(exc)}, status_code=422)


class Range(BaseModel):
    min: float | None = None
    max: float | None = None


class Filters(BaseModel):
    scope: Literal["sp500", "all", "every"] = "sp500"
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
    amount: float = Field(100, ge=1, le=1_000_000)
    fall: float = Field(10, ge=1, le=90)

    @field_validator("strategy")
    @classmethod
    def known_strategy(cls, value):
        if value not in saving.RULES and value not in strategy.STRATEGIES:
            raise ValueError("unknown strategy")
        return value


class Part(BaseModel):
    symbol: str = Field(pattern=TICKER)
    percent: float = Field(gt=0, le=100, allow_inf_nan=False)


class Mixture(BaseModel):
    parts: list[Part] = Field(min_length=1, max_length=blend.MOST)
    fee_pct: float = Field(0.05, ge=0, le=1)


class Answer(BaseModel):
    said: str = Field(max_length=40)
    agree: bool


class PriceAlert(BaseModel):
    """At a price, or at a percentage from the price now or from what the user paid."""

    symbol: str = Field(pattern=TICKER)
    price: float | None = Field(None, gt=0, le=10_000_000, allow_inf_nan=False)
    percent: float | None = Field(None, allow_inf_nan=False)
    start: Literal["now", "cost"] | None = None


class Group(BaseModel):
    name: str = Field(max_length=40)


class Shown(BaseModel):
    last: int = Field(ge=0)


class Matters(BaseModel):
    """Which changes in a new report are worth a message. A size is in percent, and null means never."""

    debt: float | None = Field(ge=1, le=1000)
    figures: float | None = Field(ge=1, le=1000)
    claims: bool
    own: bool


class ReportRules(Matters):
    tell: bool


Section = Annotated[str, Field(pattern=r"^[a-z]{2,20}$")]


class PageOrder(BaseModel):
    """The sections of a company's page in their order, with those that are put away. Empty for the usual page."""

    sections: list[Section] = Field(max_length=40)
    away: list[Section] = Field(max_length=40)

    @model_validator(mode="after")
    def each_once(self):
        if len({*self.sections}) < len(self.sections) or len({*self.away}) < len(self.away):
            raise ValueError("Each section can be named only once.")
        if not {*self.away} <= {*self.sections}:
            raise ValueError("A section that is put away needs a place in the order too.")
        return self


class SharedRange(BaseModel):
    min: float | None = Field(None, allow_inf_nan=False)
    max: float | None = Field(None, allow_inf_nan=False)


class SharedFilters(Filters):
    sectors: list[Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z &,-]{0,39}$")]] = Field([], max_length=20)
    ranges: dict[str, SharedRange] = {}


class SharedScreen(BaseModel):
    name: str = Field(max_length=60)
    filters: SharedFilters


class SharedGroup(BaseModel):
    name: str = Field(max_length=40)
    symbols: list[Annotated[str, Field(pattern=TICKER)]] = Field(min_length=1, max_length=sharing.MOST_STOCKS)


class SharedRivals(BaseModel):
    name: str = Field(max_length=40)
    symbols: list[Annotated[str, Field(pattern=TICKER)]] = Field(min_length=2, max_length=rivals.MOST)


class SharedTheme(BaseModel):
    """Three choices from fixed lists. A colour can only be a colour, because it goes into the page."""

    name: str = Field(max_length=30)
    accent: str | None = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    surface: Literal["sky", "neutral", "paper", "accent"]
    rail: Literal["dark", "accent", "page"]


class SetUp(BaseModel):
    """A file with someone's set-up. Only what is named here is read, whatever else it holds."""

    mmi_setup: int = Field(ge=1)
    screens: list[SharedScreen] = Field([], max_length=sharing.MOST_SCREENS)
    groups: list[SharedGroup] = Field([], max_length=watchlist.GROUPS)
    rivals: list[SharedRivals] = Field([], max_length=rivals.LIMIT)
    themes: list[SharedTheme] = Field([], max_length=8)
    rules: Matters | None = None
    page: PageOrder | None = None


class Reminders(BaseModel):
    remind: bool
    reason: bool
    fed: bool | None = None  # left as it is when not given, as are the next two
    month: bool | None = None
    month_sent: bool | None = None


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
    account: int | None = None  # the first one
    source: str | None = Field(None, max_length=20)  # for shares received in a spin-off
    part: float | None = Field(None, allow_inf_nan=False)


class Account(BaseModel):
    name: str = Field(max_length=40)
    owner: str = Field("", max_length=40)
    retirement: bool = False


class Thing(BaseModel):
    account: int
    kind: str = Field(max_length=20)
    name: str = Field("", max_length=60)
    value: float = Field(allow_inf_nan=False)
    day: dt.date


class Received(BaseModel):
    source: str = Field(pattern=TICKER)
    day: dt.date
    account: int
    symbol: str = Field(pattern=TICKER)
    shares: float = Field(allow_inf_nan=False)
    cash: bool = False  # the broker paid money for the part of a share


class Regular(BaseModel):
    symbol: str = Field(pattern=TICKER)
    amount: float = Field(0, allow_inf_nan=False)
    every: Literal["week", "fortnight", "month", "dividend"]
    since: dt.date
    until: dt.date | None = None  # it still runs
    fit: float | None = Field(None, gt=0, allow_inf_nan=False)  # what reinvested dividends should add up to
    account: int | None = None  # the first one


class Regulars(Regular):
    days: list[dt.date] = Field(max_length=portfolio.LIMIT)


class Due(BaseModel):
    until: dt.date
    bought: bool


class OnStatement(BaseModel):
    symbol: str = Field(pattern=TICKER)
    shares: str = Field(pattern=r"^\d{0,12}(\.\d{0,12})?$")  # as typed, because its digits say how exact it is


class Statement(BaseModel):
    account: int
    shown: list[OnStatement] = Field(min_length=1, max_length=500)


class BeforeSplit(BaseModel):
    trades: list[int] = Field(min_length=1, max_length=portfolio.LIMIT)


class Move(BaseModel):
    symbol: str = Field(pattern=TICKER)
    day: dt.date
    shares: float = Field(allow_inf_nan=False)
    source: int
    target: int


class Correction(BaseModel):
    symbol: str = Field(pattern=TICKER)
    source: int
    target: int


class Mix(BaseModel):
    mix: dict[str, Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]]


class Sum(BaseModel):
    """One amount in one month: more than zero comes in, less than zero is taken out."""

    month: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    amount: float = Field(allow_inf_nan=False)
    name: str = Field("", max_length=40)


class Goal(BaseModel):
    name: str = Field(max_length=60)
    amount: float = Field(allow_inf_nan=False)
    until: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    monthly: float = Field(0, allow_inf_nan=False)
    stocks: float = Field(allow_inf_nan=False)
    bonds: float = Field(0, allow_inf_nan=False)
    counts: str = Field(max_length=20)
    saved: float = Field(0, allow_inf_nan=False)
    fee: float = Field(0, allow_inf_nan=False)
    tax: float = Field(0, allow_inf_nan=False)
    rise: float = Field(0, allow_inf_nan=False)
    sums: list[Sum] = Field([], max_length=40)


class Asking(BaseModel):
    ask: bool


class Start(BaseModel):
    cash: float = Field(allow_inf_nan=False)


class Order(BaseModel):
    symbol: str = Field(pattern=TICKER)
    side: Literal["buy", "sell"]
    shares: float | None = Field(None, allow_inf_nan=False)
    dollars: float | None = Field(None, allow_inf_nan=False)
    limit: float | None = Field(None, allow_inf_nan=False)
    stop: float | None = Field(None, allow_inf_nan=False)
    then_stop: float | None = Field(None, allow_inf_nan=False)
    then_target: float | None = Field(None, allow_inf_nan=False)
    why: Literal[practice.WHY] | None = None


class Weeks(BaseModel):
    """On from `week` of a round of Replay the past, with this percentage of the money in the stock."""

    round: int
    week: int = Field(ge=0, lt=replay.WEEKS)
    part: Literal[0, 50, 100]
    weeks: int = Field(1, ge=1, le=replay.WEEKS)


class Trades(BaseModel):
    trades: list[Trade] = Field(min_length=1, max_length=portfolio.LIMIT)
    account: int | None = None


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
def get_market(wait: bool = False):
    """At once, with the prices from before if newer ones take a while. With `wait`, the newer ones."""
    table, renewing = (screener.snapshot(), False) if wait else screener.at_once()
    # Plain values already, and too many to look through again
    return JSONResponse({**table, "renewing": renewing, "strength": strength.state()})


@app.post("/api/screen")
def run_screen(filters: Filters):
    return {"symbols": screener.apply_filters(screener.everything(), filters.model_dump())}


@app.get("/api/screens")
def list_screens(wait: bool = False):
    if not wait and screener.at_once()[1]:
        return screens.saved()  # as they were at the last look. The page asks again once new prices are in
    return screens.refresh(screener.everything())


@app.post("/api/screens", status_code=201)
def save_screen(screen: NewScreen):
    return screens.save(screen.name.strip(), screen.filters.model_dump(), screener.everything())


@app.delete("/api/screens/{screen_id}", status_code=204)
def delete_screen(screen_id: int):
    if not screens.delete(screen_id):
        raise HTTPException(404, "That screen no longer exists.")


@app.get("/api/rivals")
def list_rivals():
    """Companies saved to be compared again."""
    return rivals.saved()


@app.post("/api/rivals", status_code=201)
def save_rivals(body: SharedRivals):
    rivals.save(body.name, body.symbols)
    return rivals.saved()


@app.delete("/api/rivals/{which}", status_code=204)
def delete_rivals(which: int):
    if not rivals.delete(which):
        raise HTTPException(404, "These companies are no longer saved.")


@app.get("/api/watchlist")
def get_watchlist():
    return {**watchlist.view(), "groups": watchlist.groups(), "alerts": pricealerts.marks()}


@app.get("/api/watchlist/events")
def get_watchlist_events():
    return events.view()


@app.get("/api/watchlist/news")
def get_watchlist_news():
    return news.view()


@app.get("/api/watchlist/upcoming")
def get_upcoming():
    return upcoming.view()


@app.get("/api/alerts")
def get_alerts():
    found = {"prices": pricealerts.view(), "history": pricealerts.history()}
    return {**found, **notices.view(), "channels": list(alerts.channels())}


@app.get("/api/alerts/unseen")
def get_unseen():
    return notices.unseen()


@app.put("/api/alerts/seen", status_code=204)
def set_seen(shown: Shown):
    notices.seen(shown.last)


@app.get("/api/alerts/reports")
def get_report_rules():
    return {**newreports.rules(), "symbols": sorted(alerts.followed()), "channels": list(alerts.channels())}


@app.put("/api/alerts/reports", status_code=204)
def set_report_rules(body: ReportRules):
    newreports.choose(body.model_dump())


@app.get("/api/alerts/reports/try/{symbol}")
def try_report_rules(symbol: Ticker):
    """What the rules would have said about the newest reports. Nothing is kept or sent."""
    return newreports.tried(symbol.upper().replace(".", "-"))


@app.post("/api/alerts/prices", status_code=204)
def add_price_alert(alert: PriceAlert):
    pricealerts.add(alert.symbol.upper().replace(".", "-"), alert.price, alert.percent, alert.start)


@app.put("/api/alerts/prices/{alert_id}", status_code=204)
def change_price_alert(alert_id: int, alert: PriceAlert):
    symbol = alert.symbol.upper().replace(".", "-")
    if not pricealerts.add(symbol, alert.price, alert.percent, alert.start, instead_of=alert_id):
        raise HTTPException(404, "That alert is no longer waiting.")


@app.delete("/api/alerts/prices/{alert_id}", status_code=204)
def remove_price_alert(alert_id: int):
    if not pricealerts.remove(alert_id):
        raise HTTPException(404, "That alert no longer exists.")


@app.get("/api/alerts/cost/{symbol}")
def get_cost(symbol: Ticker):
    """What the user paid for a share on average, or null."""
    return {"cost": portfolio.average_cost(symbol.upper().replace(".", "-"))}


@app.post("/api/groups", status_code=201)
def add_group(body: Group):
    return {"id": watchlist.add_group(body.name)}


@app.put("/api/groups/{group}", status_code=204)
def rename_group(group: int, body: Group):
    if not watchlist.rename_group(group, body.name):
        raise HTTPException(404, "That group no longer exists.")


@app.delete("/api/groups/{group}", status_code=204)
def delete_group(group: int):
    if not watchlist.delete_group(group):
        raise HTTPException(404, "That group no longer exists.")


@app.put("/api/groups/{group}/{symbol}", status_code=204)
def join_group(group: int, symbol: Ticker):
    if not watchlist.join(group, symbol.upper()):
        raise HTTPException(404, "That group no longer exists.")


@app.delete("/api/groups/{group}/{symbol}", status_code=204)
def leave_group(group: int, symbol: Ticker):
    watchlist.leave(group, symbol.upper())


@app.get("/api/page-order")
def get_page_order():
    return arrange.saved()


@app.put("/api/page-order", status_code=204)
def set_page_order(body: PageOrder):
    arrange.save(body.sections, body.away)


@app.get("/api/reminders")
def get_reminders():
    return {**upcoming.reminders(), **monthly.choices(), "channels": list(alerts.channels())}


@app.put("/api/reminders", status_code=204)
def set_reminders(body: Reminders):
    upcoming.set_reminders(body.remind, body.reason, body.fed)
    monthly.choose(body.month, body.month_sent)


@app.get("/api/reminders/month")
def get_last_month():
    """The message about last month as it would be now. Nothing is kept or sent."""
    return monthly.last()


@app.put("/api/watchlist", status_code=204)
def set_watchlist_threshold(body: Threshold):
    watchlist.set_threshold(body.threshold)


@app.put("/api/watchlist/{symbol}", status_code=204)
def watch(symbol: Ticker):
    watchlist.add(symbol.upper())


@app.delete("/api/watchlist/{symbol}", status_code=204)
def unwatch(symbol: Ticker):
    watchlist.remove(symbol.upper())


@app.get("/api/portfolio")
def get_portfolio(scope: Scope = "all", against: Literal["sp500", "nasdaq", "dow"] = "sp500", real: bool = False):
    return accounts.view(scope, against, real)


@app.delete("/api/portfolio", status_code=204)
def delete_portfolio(scope: Scope = "all"):
    going = accounts.within(scope)
    backup.before("deleting every trade")
    portfolio.delete_all(going)


@app.post("/api/portfolio/trades", status_code=204)
def add_trade(trade: Trade):
    new = portfolio.tidy(trade.model_dump())
    portfolio.add([new], trade.account)
    renamed.settle({new["symbol"]})


@app.post("/api/portfolio/trades/check")
def check_trade(trade: Trade):
    """The prices of that day, and whether the trade fits them. Nothing is saved."""
    return portfolio.on_day(portfolio.tidy(trade.model_dump()))


@app.delete("/api/portfolio/trades/{trade_id}", status_code=204)
def delete_trade(trade_id: int):
    backup.before("deleting a trade")
    if not portfolio.delete(trade_id):
        raise HTTPException(404, "That trade no longer exists.")


@app.delete("/api/portfolio/stocks/{symbol}", status_code=204)
def delete_stock(symbol: Ticker, scope: Scope = "all"):
    going = accounts.within(scope)
    backup.before("removing a stock")
    if not portfolio.delete_stock(symbol.upper().replace(".", "-"), going):
        raise HTTPException(404, "That is no longer in your portfolio.")


@app.put("/api/portfolio/file")
async def look_at_file(request: Request, account: int | None = None, sheet: str | None = None):
    """What is in a CSV or Excel file. Nothing is saved."""
    data = await _body(request, tables.BIGGEST, "That file is larger than 5 MB. Save only your trades.")
    return await asyncio.to_thread(portfolio.look, data, account, sheet)


@app.post("/api/portfolio/import", status_code=204)
def import_trades(body: Trades):
    """Saves the trades the user chose from a file: all of them, or none if one cannot be right."""
    new = [portfolio.tidy(t.model_dump()) for t in body.trades]
    backup.before("importing trades")
    portfolio.add(new, body.account)


@app.get("/api/portfolio/copy")
def copy_trades(scope: Scope = "all"):
    name = f"mmi-trades-{dt.date.today()}.csv"
    headers = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
    return Response(portfolio.as_csv(accounts.trades(scope)), media_type="text/csv; charset=utf-8", headers=headers)


@app.get("/api/portfolio/inside")
def portfolio_inside(scope: Scope = "all"):
    return funds.of_portfolio(_held(scope))


@app.get("/api/portfolio/falls")
def portfolio_falls(scope: Scope = "all"):
    return falls.of_portfolio(_held(scope))


@app.get("/api/portfolio/income")
def portfolio_income(scope: Scope = "all"):
    return income.of_portfolio([h for h in _held(scope) if h["kind"] == "share"])


@app.get("/api/portfolio/costs")
def portfolio_costs(scope: Scope = "all"):
    return costs.of_portfolio(_held(scope))


@app.get("/api/portfolio/new-money")
def new_money(amount: Annotated[float, Query(ge=0, le=1e12, allow_inf_nan=False)] = 0, scope: Scope = "all"):
    split = accounts.whole(scope)
    if split is None:
        raise HTTPException(503, "A price is missing, so your mix cannot be worked out right now.")
    return mix.plan(split, amount)


@app.put("/api/portfolio/mix", status_code=204)
def save_mix(body: Mix):
    mix.save(body.mix)


@app.get("/api/portfolio/spin-offs")
def get_spin_offs(scope: Scope = "all"):
    return spinoffs.waiting(scope)


@app.post("/api/portfolio/spin-offs", status_code=204)
def add_spin_off(r: Received):
    source, symbol = (s.upper().replace(".", "-") for s in (r.source, r.symbol))
    spinoffs.add(source, r.day, r.account, symbol, r.shares, r.cash)


@app.get("/api/portfolio/regular")
def get_regular(scope: Scope = "all"):
    return regular.view(scope)


@app.post("/api/portfolio/regular/look")
def look_at_regular(body: Regular):
    """Every purchase of a plan. Nothing is saved."""
    return regular.look(body.model_dump())


@app.post("/api/portfolio/regular", status_code=204)
def add_regular(body: Regulars):
    regular.add(body.model_dump(exclude={"days"}), body.days)


@app.put("/api/portfolio/regular/{number}", status_code=204)
def answer_regular(number: int, body: Due):
    if not regular.answer(number, body.until, body.bought):
        raise HTTPException(404, "MMI no longer asks about that.")


@app.delete("/api/portfolio/regular/{number}", status_code=204)
def stop_regular(number: int):
    if not regular.stop(number):
        raise HTTPException(404, "MMI no longer asks about that.")


@app.get("/api/portfolio/match")
def to_match(account: int):
    return match.holds(account)


@app.post("/api/portfolio/match")
def match_broker(body: Statement):
    """What the broker shows next to what MMI has, and what could explain a difference. Nothing is saved."""
    return match.check(body.account, [s.model_dump() for s in body.shown])


@app.post("/api/portfolio/match/split", status_code=204)
def correct_before_split(body: BeforeSplit):
    match.as_they_were(body.trades)


@app.get("/api/portfolio/goals")
def get_goals():
    return goals.view()


@app.get("/api/portfolio/goals/check")
def check_goals():
    return goals.check()


@app.post("/api/portfolio/goals", status_code=201)
def add_goal(body: Goal):
    return {"id": goals.add(body.model_dump())}


@app.put("/api/portfolio/goals/{goal}", status_code=204)
def change_goal(goal: int, body: Goal):
    if not goals.change(goal, body.model_dump()):
        raise HTTPException(404, "That goal no longer exists.")


@app.delete("/api/portfolio/goals/{goal}", status_code=204)
def delete_goal(goal: int):
    if not goals.delete(goal):
        raise HTTPException(404, "That goal no longer exists.")


@app.get("/api/portfolio/lasting")
def will_it_last(
    spend: Annotated[float, Query(allow_inf_nan=False)],
    years: int,
    stocks: Annotated[float, Query(allow_inf_nan=False)],
    counts: Annotated[str, Query(max_length=20)] = goals.TYPED,
    saved: Annotated[float, Query(allow_inf_nan=False)] = 0,
    fee: Annotated[float, Query(allow_inf_nan=False)] = 0,
    tax: Annotated[float, Query(allow_inf_nan=False)] = 0,
    bonds: Annotated[float, Query(allow_inf_nan=False)] = 0,
    sums: Annotated[str, Query(max_length=8_000)] = "[]",
):
    """How long money would have lasted in the past. Nothing is saved. `sums` is a list as a goal has it."""
    try:
        single = [x.model_dump() for x in TypeAdapter(list[Sum]).validate_json(sums)]
    except ValidationError as wrong:
        raise portfolio.BadTrade("Each one-time sum needs an amount and a month.") from wrong
    return lasting.view(counts, saved, spend, years, stocks, fee, tax, bonds, single)


@app.get("/api/portfolio/year")
def portfolio_year(
    of: Annotated[int | None, Query(ge=1980, le=2200)] = None,
    scope: Scope = "all",
    against: Literal["sp500", "nasdaq", "dow"] = "sp500",
    real: bool = False,
):
    return year.view(of, scope, against, real)


def _held(scope: str) -> list[dict]:
    """What the user owns and MMI can look into. A company that left the market can share its ticker with a new one."""
    return [h for h in portfolio.view(accounts.trades(scope))["holdings"] if not h["left"]]


@app.get("/api/portfolio/sell/{symbol}")
def sell_check(
    symbol: Ticker, shares: Annotated[float | None, Query(allow_inf_nan=False)] = None, scope: Scope = "all"
):
    return selling.check(symbol.upper().replace(".", "-"), shares, scope)


@app.get("/api/portfolio/sold")
def what_was_sold(scope: Scope = "all", against: Literal["sp500", "nasdaq", "dow"] = "sp500"):
    """What the shares that were sold did afterwards."""
    return afterwards.view(scope, against)


@app.post("/api/accounts", status_code=201)
def add_account(body: Account):
    return {"id": accounts.add(body.name, body.owner, body.retirement)}


@app.put("/api/accounts/{account}", status_code=204)
def change_account(account: int, body: Account):
    if not accounts.change(account, body.name, body.owner, body.retirement):
        raise HTTPException(404, "That account no longer exists.")


@app.delete("/api/accounts/{account}", status_code=204)
def delete_account(account: int):
    if not accounts.delete(account):
        raise HTTPException(404, "That account no longer exists.")


@app.post("/api/portfolio/own", status_code=201)
def add_own(thing: Thing):
    return {"id": own.add(thing.model_dump())}


@app.put("/api/portfolio/own/{own_id}", status_code=204)
def change_own(own_id: int, thing: Thing):
    if not own.change(own_id, thing.model_dump()):
        raise HTTPException(404, "That is no longer there.")


@app.delete("/api/portfolio/own/{own_id}", status_code=204)
def delete_own(own_id: int):
    backup.before("deleting cash or another thing")
    if not own.delete(own_id):
        raise HTTPException(404, "That is no longer there.")


@app.post("/api/portfolio/moves", status_code=204)
def move_shares(m: Move):
    backup.before("moving shares")
    accounts.move(m.symbol.upper().replace(".", "-"), m.day, m.shares, m.source, m.target)


@app.delete("/api/portfolio/moves/{move_id}", status_code=204)
def undo_move(move_id: int):
    backup.before("undoing a move")
    if not accounts.undo_move(move_id):
        raise HTTPException(404, "That move no longer exists.")


@app.post("/api/portfolio/correct", status_code=204)
def correct_account(c: Correction):
    backup.before("changing the account of trades")
    accounts.correct(c.symbol.upper().replace(".", "-"), c.source, c.target)


@app.get("/api/practice")
def get_practice():
    return practice.view()


@app.post("/api/practice", status_code=204)
def start_practice(body: Start):
    practice.start(body.cash)


@app.delete("/api/practice", status_code=204)
def close_practice():
    backup.before("closing the practice portfolio")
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
    after = {"stop": order.stop, "then_stop": order.then_stop, "then_target": order.then_target}
    after["why"] = order.why
    return practice.place(symbol, order.side, order.shares, order.dollars, order.limit, **after)


@app.delete("/api/practice/orders/{order_id}", status_code=204)
def cancel_order(order_id: int):
    if not practice.cancel(order_id):
        raise HTTPException(409, "That order is no longer waiting.")


@app.get("/api/practice/lessons")
def practice_lessons():
    return lessons.view()


@app.get("/api/practice/replay")
def get_replay():
    return replay.view()


@app.post("/api/practice/replay", status_code=201)
def new_replay():
    return replay.begin()


@app.post("/api/practice/replay/weeks")
def play_weeks(body: Weeks):
    return replay.play(body.round, body.week, body.part, body.weeks)


@app.get("/api/practice/replay/business")
def replay_business():
    return replay.business()


@app.get("/api/practice/rules")
def get_rules():
    return rules.view()


@app.get("/api/practice/rules/progress")
def rules_progress():
    return progress.view()


@app.get("/api/practice/rules/waiting")
def rules_waiting():
    return {"count": rules.waiting()}


@app.post("/api/practice/rules", status_code=201)
def start_rule(req: Backtest):
    symbol = req.symbol.upper().replace(".", "-")
    return {"id": rules.start(symbol, req.strategy, req.amount, req.fall, req.fee_pct / 100)}


@app.post("/api/practice/rules/{rule_id}/answer")
def answer_rule(rule_id: int, answer: Answer):
    return {"order": rules.answer(rule_id, answer.said, answer.agree)}


@app.delete("/api/practice/rules/{rule_id}", status_code=204)
def stop_rule(rule_id: int):
    backup.before("stopping a rule you practise")
    if not rules.stop(rule_id):
        raise HTTPException(404, "You no longer practise that rule.")


@app.delete("/api/practice/rules/{rule_id}/orders/{order_id}", status_code=204)
def cancel_rule_order(rule_id: int, order_id: int):
    if not practice.cancel(order_id, rule_id):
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
    backup.before("deleting a note")
    journal.delete(symbol.upper())


@app.get("/api/search")
def search(q: Annotated[str, Query(max_length=60)] = ""):
    return market.search(q)


@app.get("/api/tickers")
def tickers(q: Annotated[str, Query(max_length=60)] = "", limit: Annotated[int, Query(ge=1, le=20_000)] = 50):
    """Every stock and fund listed in the US, to choose one from."""
    return market.browse(q, limit)


@app.get("/api/company/{symbol}")
def company(symbol: Ticker):
    return market.with_price_now(market.profile(symbol.upper()))


@app.get("/api/company/{symbol}/prices")
def prices(symbol: Ticker, years: Literal["5", "10", "all"] = "5"):
    """Daily closes, or one a week where there are more than ten years, with how many shares changed hands."""
    quote = market.profile(symbol.upper())
    bars = market.daily(symbol.upper(), market.ALL_YEARS if years == "all" else int(years), False)
    close = market.closes_to_now(bars["Close"], quote["price"], quote["price_time"])
    return market.with_volume(market.with_drops(close), market.traded(bars, symbol.upper()))


@app.get("/api/company/{symbol}/dip")
def company_dip(symbol: Ticker, years: Literal["10", "all"]):
    """How usual a fall this deep was over a longer time than the five years that come with the page."""
    quote = market.profile(symbol.upper())
    close = market.daily(symbol.upper(), market.ALL_YEARS if years == "all" else int(years), False)["Close"]
    return {"dip": normal.dip(market.closes_to_now(close, quote["price"], quote["price_time"]))}


@app.get("/api/company/{symbol}/intraday")
def intraday(symbol: Ticker, days: Literal["1", "5"] = "1"):
    return trend.intraday(symbol.upper(), int(days))


@app.get("/api/company/{symbol}/range/{which}")
def company_range(symbol: Ticker, which: Literal["1d", "5d", "1m", "6m", "ytd", "1y", "5y", "10y", "all"]):
    return trend.span(symbol.upper(), which)


@app.get("/api/company/{symbol}/returns")
def company_returns(symbol: Ticker):
    return trend.against_market(symbol.upper())


@app.get("/api/company/{symbol}/past")
def company_past(symbol: Ticker):
    return tryit.past(symbol.upper())


@app.get("/api/company/{symbol}/dollar")
def company_dollar(symbol: Ticker):
    return tryit.dollar(symbol.upper())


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


@app.get("/api/company/{symbol}/parts")
def company_parts(symbol: Ticker):
    return parts.parts(symbol.upper())


@app.get("/api/company/{symbol}/changes")
def company_changes(symbol: Ticker):
    return changes.changes(symbol.upper())


Phrase = Annotated[str, Query(min_length=2, max_length=300)]


@app.get("/api/company/{symbol}/phrase")
def company_phrase(symbol: Ticker, q: Phrase):
    """The annual reports in which the company used a phrase."""
    try:
        return phrases.look(symbol.upper(), q)
    except phrases.NotSearchable as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/company/{symbol}/phrase/{accession}")
def company_phrase_sentence(
    symbol: Ticker, accession: Annotated[str, Path(pattern=r"^\d{10}-\d{2}-\d{6}$")], q: Phrase
):
    """The sentence with the phrase in one of those reports."""
    try:
        return phrases.sentence(symbol.upper(), q, accession)
    except phrases.NotSearchable as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/listings")
def get_listings():
    return listings.view()


@app.get("/api/soon")
def get_soon():
    return soon.view()


@app.get("/api/investors")
def get_investors():
    return investors.everyone()


@app.get("/api/investors/{who}")
def get_investor(who: str):
    return investors.investor(who)


@app.get("/api/company/{symbol}/holders")
def company_holders(symbol: Ticker):
    return investors.holders(symbol.upper())


@app.get("/api/company/{symbol}/insiders")
def company_insiders(symbol: Ticker, longer: bool = False):
    if longer:
        return insiders.insiders(symbol.upper(), insiders.LOOK_BACK * insiders.YEAR)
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


@app.get("/api/newer")
def newer_version():
    return newer.view()


@app.get("/api/update")
def get_update():
    return update.view()


@app.post("/api/update", status_code=202)
def start_update():
    update.start()
    return update.view()


@app.put("/api/newer", status_code=204)
def ask_for_newer(body: Asking):
    newer.set_asking(body.ask)


@app.get("/api/terminal")
def get_command():
    return shortcut.view()


@app.post("/api/terminal")
def add_command():
    return {"said": shortcut.add()}


@app.delete("/api/terminal")
def remove_command():
    return {"said": shortcut.remove()}


class Opening(BaseModel):
    """Only what the user changed. What a page shows can be out of date."""

    icon: bool | None = None
    sign_in: bool | None = None


@app.get("/api/opening")
def get_opening():
    return {
        **icon.view(),
        "can_stop": stopping.stop is not None,
        "installed": installed.here(),
        "data": str(config.DATA),
    }


@app.put("/api/opening")
def change_opening(body: Opening):
    """Without its icon, MMI cannot start by itself either."""
    said = None
    if body.icon is not None:
        said = icon.add() if body.icon else icon.remove()
    if body.sign_in is not None and body.icon is not False:
        said = icon.set_sign_in(body.sign_in)
    return {"said": said}


@app.post("/api/stop", status_code=202)
def stop_mmi():
    stopping.soon()
    return {"stopping": True}


@app.post("/api/remove", status_code=202)
def remove_mmi():
    """The program only. What the user saved stays."""
    stopping.allowed()
    installed.begin_removing(f"http://127.0.0.1:{update.port}")
    return {"data": str(config.DATA)}


@app.get("/api/space")
def saved_files():
    return {"used": space.used(), "limit": space.LIMIT}


@app.delete("/api/space")
def clear_saved_files():
    return {"freed": space.trim(0)}


@app.get("/api/backups")
def list_backups():
    return {"folder": str(backup.FOLDER), "copies": backup.copies()}


@app.post("/api/backups")
def make_backup():
    """`name` is null if there is nothing to copy yet."""
    return {"name": backup.make("manual", "Made by you")}


@app.get("/api/backups/{name}")
def save_backup(name: str):
    return Response(
        _backup(name),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )


@app.post("/api/backups/{name}/restore")
def restore_backup(name: str):
    return backup.restore(_backup(name))


def _backup(name: str) -> bytes:
    try:
        return backup.content(name)
    except FileNotFoundError:
        raise HTTPException(404, "That backup no longer exists.") from None


async def _body(request: Request, most: int, too_large: str) -> bytes:
    data = bytearray()
    async for part in request.stream():
        data += part
        if len(data) > most:
            raise HTTPException(413, too_large)
    return bytes(data)


@app.put("/api/backups/file")
async def backup_from_file(request: Request, save: bool = False):
    """A copy kept elsewhere, such as on a USB drive. Without `save` it is only looked at."""
    data = await _body(request, backup.BIGGEST, "That file is too large to be an MMI backup.")
    return await asyncio.to_thread(backup.restore if save else backup.look, data)


@app.get("/api/setup")
def my_setup():
    """What can go into a file to share. The page takes out what the user leaves out, and saves it."""
    return sharing.mine()


@app.put("/api/setup")
async def setup_from_file(request: Request, save: bool = False):
    """A set-up from a file. Without `save` it is only looked at."""
    data = await _body(request, sharing.BIGGEST, "That file is too large to be a set-up from MMI.")
    try:
        made_for = json.loads(data).get("mmi_setup")
        if type(made_for) is int and made_for > sharing.FORMAT:
            raise sharing.BadSetup("That file was made by a newer MMI. Update MMI first. Nothing was changed.")
        file = SetUp.model_validate_json(data).model_dump()
    except (ValueError, AttributeError, RecursionError) as wrong:
        raise sharing.BadSetup("That file is not a set-up from MMI, or it is damaged. Nothing was changed.") from wrong
    return await asyncio.to_thread(sharing.add if save else sharing.look, file)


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
        return {
            **market.profile(symbol),
            "source": data["source"],
            "annual": data["annual"],
            "earlier": data["earlier"],
            "currency": data["currency"],
            "in_dollars": financials.in_dollars(data["currency"]),
            "error": None,
        }
    except Exception:
        log.warning("Compare failed for %s", symbol, exc_info=True)
        return {"symbol": symbol, "name": symbol, "annual": [], "earlier": [], "error": f"No data found for {symbol}."}


@app.get("/api/compare")
def compare(tickers: Annotated[list[Annotated[str, Query(pattern=TICKER)]], Query(min_length=1, max_length=5)]):
    unique = list(dict.fromkeys(t.upper() for t in tickers))
    with ThreadPoolExecutor(3) as pool:
        return list(pool.map(_compare_one, unique))


@app.get("/api/compare/past")
def compare_past(tickers: Annotated[list[Annotated[str, Query(pattern=TICKER)]], Query(min_length=1, max_length=5)]):
    return together.past(tuple(dict.fromkeys(t.upper() for t in tickers)))


@app.get("/api/compare/mine")
def compare_mine():
    try:
        return together.mine()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/compare/similar/{symbol}")
def compare_similar(symbol: Ticker):
    return together.similar(symbol.upper())


@app.get("/api/strategies")
def list_strategies():
    return saving.RULES | strategy.STRATEGIES


@ttl_cache(3600)
def _backtest(symbol: str, name: str, fee_pct: float) -> dict:
    prices = market.daily(symbol, market.ALL_YEARS, True)
    return strategy.run(prices, name, fee_pct / 100, past.interest(prices.index))


@ttl_cache(3600)
def _saving(symbol: str, name: str, fee_pct: float, amount: float, fall: float) -> dict:
    adjusted, plain = (market.daily(symbol, market.ALL_YEARS, a) for a in (True, False))
    return saving.run(adjusted, plain, name, fee_pct / 100, amount, fall, past.interest(adjusted.index))


@app.post("/api/backtest")
def backtest(req: Backtest):
    try:
        if req.strategy in saving.RULES:
            return _saving(req.symbol.upper(), req.strategy, req.fee_pct, req.amount, req.fall)
        return _backtest(req.symbol.upper(), req.strategy, req.fee_pct)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/backtest/stocks")
def backtest_stocks(which: Literal["spread", "mine"]):
    return many.stocks(which)


@ttl_cache(6 * 3600, maxsize=600)
def _one_of_many(symbol: str, name: str, fee_pct: float, amount: float, fall: float) -> dict:
    return many.one(symbol, name, fee_pct / 100, amount, fall)


@app.post("/api/backtest/one")
def backtest_one(req: Backtest):
    """The page asks for one stock after another, so it can show how far it is and stop when it is left."""
    try:
        return _one_of_many(req.symbol.upper(), req.strategy, req.fee_pct, req.amount, req.fall)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@ttl_cache(3600)
def _mix(parts: tuple[tuple[str, float], ...], fee_pct: float) -> dict:
    return blend.test(dict(parts), fee_pct / 100)


@app.post("/api/backtest/mix")
def backtest_mix(req: Mixture):
    parts: dict[str, float] = {}
    for part in req.parts:
        symbol = part.symbol.upper().replace(".", "-")
        parts[symbol] = parts.get(symbol, 0) + part.percent
    try:
        return _mix(tuple(parts.items()), req.fee_pct)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/backtest/mix/mine")
def my_mix():
    try:
        return blend.mine()
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        return FileResponse(DIST / "index.html")
