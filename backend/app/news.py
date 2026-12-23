"""Everything that happened lately at companies the user follows or owns, in one list.

The browser remembers what was already shown, so this returns the whole period every time.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import alerts, events, insiders, market, portfolio, signs, watchlist

log = logging.getLogger(__name__)
DAYS = 14


def _of(symbol: str, moves: list[dict], since: str) -> tuple[list[dict], bool]:
    """One company's news, and whether every source answered."""
    filed, complete = events.safe_filings(symbol), True
    try:
        warned = signs.since(symbol, since)
    except market.DataUnavailable:
        warned, complete = [], False
    explained = {s["filing"] for s in warned}
    out = [
        {
            "id": f["id"],
            "kind": "report" if f["form"] in events.REPORTS else "filing",
            "symbol": symbol,
            "text": "; ".join(f["events"]),
            "at": f["accepted"],
            "url": f["url"],
        }
        for f in filed or []
        # A report stays in the list, because it leads to what changed in it.
        if f["important"] and f["accepted"][:10] >= since and (f["form"] in events.REPORTS or f["id"] not in explained)
    ]
    out += [
        {"id": s["id"], "kind": "sign", "symbol": symbol, "text": s["title"], "at": s["filed"], "url": s["url"]}
        for s in warned
    ]
    complete = complete and filed is not None
    try:
        for b in insiders.alerts_for(symbol, since):
            text = f"{b['name']} ({b['role']}) bought {alerts.dollars(b['value'])} of its shares"
            out.append(
                {
                    "id": f"insider {b['id']}",
                    "kind": "insider",
                    "symbol": symbol,
                    "text": text,
                    "at": b["filed"],
                    "url": b["url"],
                }
            )
    except market.DataUnavailable:
        complete = False
    for m in moves:
        if m["date"] >= since:
            up = m["change_pct"] > 0
            out.append(
                {
                    "id": f"{symbol} {m['date']} {'up' if up else 'down'}",
                    "kind": "move",
                    "symbol": symbol,
                    "text": f"{'Rose' if up else 'Fell'} {abs(m['change_pct']):.1f}% to ${m['close']:,.2f}",
                    "at": m["date"],
                    "url": None,
                }
            )
    return out, complete


def view() -> dict:
    since = (datetime.now(market.NY).date() - timedelta(days=DAYS)).isoformat()
    watched = watchlist.view()
    symbols = {s["symbol"] for s in watched["stocks"]}
    owned = sorted(set(portfolio.held()) - symbols)
    with ThreadPoolExecutor(4) as pool:
        extra = [m for _, moves in pool.map(lambda s: watchlist._stock(s, watched["threshold"]), owned) for m in moves]
        moves = [*watched["moves"], *extra]
        everyone = sorted({*symbols, *owned})
        found = list(pool.map(lambda s: _of(s, [m for m in moves if m["symbol"] == s], since), everyone))
    items = [i for company, _ in found for i in company]
    items += [
        {"id": c["id"], "kind": "reason", "symbol": c["symbol"], "text": c["words"], "at": c["at"], "url": None}
        for c in alerts.proved_wrong(since)
    ]
    items.sort(key=lambda i: i["at"], reverse=True)
    # What the user said would prove them wrong matters most, so it leads.
    items.sort(key=lambda i: ["reason", "sign"].index(i["kind"]) if i["kind"] in ("reason", "sign") else 2)
    return {"until": datetime.now(market.NY).date().isoformat(), "items": items, "complete": all(ok for _, ok in found)}
