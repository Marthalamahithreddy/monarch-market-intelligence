"""Why the user owns a stock, and what would prove them wrong. The app checks the second part."""

import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime

from . import market, watchlist
from .financials import financials, latest_pair
from .portfolio import connect

log = logging.getLogger(__name__)
MOST = 8  # conditions per stock

# What can be checked: the figure, whether it matters above or below the limit, and the words for it.
KINDS = {
    "debt": ("debt_change", "above", "Debt grew more than {}% in a year"),
    "revenue": ("revenue_change", "below", "Revenue growth over a year fell below {}%"),
    "operating_margin": ("operating_margin", "below", "Operating margin fell below {}%"),
    "net_margin": ("net_margin", "below", "Net margin fell below {}%"),
    "free_cash_flow": ("free_cash_flow", "below", "Free cash flow turned negative"),
    "shares": ("shares_change", "above", "Share count grew more than {}% in a year"),
    "price_below": ("price", "below", "Price fell below ${}"),
    "price_above": ("price", "above", "Price rose above ${}"),
}


def _connect():
    con = connect()
    con.execute("CREATE TABLE IF NOT EXISTS notes (symbol TEXT PRIMARY KEY, text TEXT NOT NULL, written TEXT NOT NULL)")
    # `known` marks a condition that was already true when it was written, which is not news.
    con.execute(
        """CREATE TABLE IF NOT EXISTS conditions (id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, kind TEXT NOT NULL,
           value REAL NOT NULL, met_since TEXT, known INTEGER NOT NULL DEFAULT 0)"""
    )
    return con


def in_words(kind: str, value: float) -> str:
    return KINDS[kind][2].format(f"{value:g}" if abs(value) < 1e6 else f"{value:,.0f}")


def figures(symbol: str) -> dict:
    """The latest values of everything that can be checked. A figure that is not known is left out."""
    out = {}
    try:
        out["price"] = watchlist.latest_quote(symbol)["price"]
    except Exception:
        log.warning("No price for %s", symbol, exc_info=True)
    try:
        rows = latest_pair(financials(symbol))
        now, before = rows[-1], rows[0] if len(rows) > 1 else None
        out["period_end"] = now["period_end"]
        out |= {k: now[k] for k in ("operating_margin", "net_margin", "free_cash_flow")}
        for line in ("debt", "revenue", "shares"):
            if before and before[line] and before[line] > 0 and now[line] is not None:
                out[f"{line}_change"] = 100 * (now[line] / before[line] - 1)
    except Exception:
        log.warning("No figures for %s", symbol, exc_info=True)
    return {k: v for k, v in out.items() if v is not None}


def is_met(kind: str, value: float, now: dict) -> bool | None:
    """None when the figure is not known, so a failed source neither raises nor clears a warning."""
    figure, side, _ = KINDS[kind]
    if figure not in now:
        return None
    return now[figure] > value if side == "above" else now[figure] < value


def save(symbol: str, text: str, conditions: list[tuple[str, float]]) -> None:
    now, today = figures(symbol), datetime.now(market.NY).isoformat(timespec="seconds")
    with closing(_connect()) as con, con:
        con.execute(
            "INSERT INTO notes VALUES (?, ?, ?) ON CONFLICT(symbol) DO UPDATE SET text=excluded.text",
            (symbol, text, today),
        )
        old = {(k, v): i for i, k, v in con.execute("SELECT id, kind, value FROM conditions WHERE symbol=?", (symbol,))}
        for key, i in old.items():
            if key not in conditions:
                con.execute("DELETE FROM conditions WHERE id=?", (i,))
        for kind, value in dict.fromkeys(conditions):
            if (kind, value) not in old:
                met = is_met(kind, value, now)
                con.execute(
                    "INSERT INTO conditions (symbol, kind, value, met_since, known) VALUES (?, ?, ?, ?, ?)",
                    (symbol, kind, value, today if met else None, int(bool(met))),
                )


def delete(symbol: str) -> None:
    with closing(_connect()) as con, con:
        con.execute("DELETE FROM notes WHERE symbol=?", (symbol,))
        con.execute("DELETE FROM conditions WHERE symbol=?", (symbol,))


def saved() -> list[tuple[str, str, str]]:
    with closing(_connect()) as con:
        return con.execute("SELECT symbol, text, written FROM notes ORDER BY symbol").fetchall()


def view(only: str | None = None) -> list[dict]:
    """Every note, with each condition checked against the latest figures."""
    notes = [n for n in saved() if only in (None, n[0])]
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(figures, [n[0] for n in notes]))
    return [
        {"symbol": s, "text": text, "written": written, "conditions": _checked(s, now)}
        for (s, text, written), now in zip(notes, found, strict=True)
    ]


def _checked(symbol: str, now: dict) -> list[dict]:
    today = datetime.now(market.NY).isoformat(timespec="seconds")
    out = []
    with closing(_connect()) as con, con:
        for i, kind, value in con.execute(
            "SELECT id, kind, value FROM conditions WHERE symbol=? ORDER BY id", (symbol,)
        ).fetchall():
            met = is_met(kind, value, now)
            if met:
                con.execute("UPDATE conditions SET met_since=? WHERE id=? AND met_since IS NULL", (today, i))
            elif met is False:
                con.execute("UPDATE conditions SET met_since=NULL, known=0 WHERE id=?", (i,))
            row = con.execute("SELECT met_since, known FROM conditions WHERE id=?", (i,)).fetchone()
            figure = KINDS[kind][0]
            out.append(
                {
                    "id": i,
                    "kind": kind,
                    "value": value,
                    "text": in_words(kind, value),
                    "now": now.get(figure),
                    "period_end": None if figure == "price" else now.get("period_end"),
                    "met": met,
                    "met_since": row and row[0],
                    "known": bool(row and row[1]),
                }
            )
    return out
