"""Finds what the user should hear about, for the list in the app and for Telegram or email.

Each alert is sent once per channel. It is only counted as sent after the channel accepts it.
"""

import logging
import smtplib
import sqlite3
from contextlib import closing
from datetime import date, datetime, timedelta
from email.message import EmailMessage

import requests

from . import (
    events,
    feeds,
    insiders,
    journal,
    market,
    monthly,
    newreports,
    notices,
    portfolio,
    practice,
    pricealerts,
    renamed,
    rules,
    signs,
    upcoming,
    watchlist,
)
from .config import setting

log = logging.getLogger(__name__)
RECENT = 4  # days. Covers a long weekend with the computer off, without sending old news


class DeliveryFailed(Exception):
    """Carries a message that is safe to show: never an address, a key or a password."""


def telegram(subject: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{setting('TELEGRAM_BOT_TOKEN')}/sendMessage"
    body = {"chat_id": setting("TELEGRAM_CHAT_ID"), "text": text[:4000], "disable_web_page_preview": True}
    try:
        answer = requests.post(url, json=body, timeout=20)
    except requests.RequestException:
        raise DeliveryFailed("Telegram did not respond.") from None  # the original error contains the token
    if answer.status_code != 200:
        hint = {401: "check TELEGRAM_BOT_TOKEN", 404: "check TELEGRAM_BOT_TOKEN"}
        why = hint.get(answer.status_code, "check TELEGRAM_CHAT_ID, and send your bot a message first")
        raise DeliveryFailed(f"Telegram refused the message: {why}.")


def email(subject: str, text: str) -> None:
    user = setting("SMTP_USER")
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = subject, user, setting("ALERT_EMAIL") or user
    message.set_content(text)
    try:
        host, port = setting("SMTP_HOST") or "smtp.gmail.com", int(setting("SMTP_PORT") or 465)
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            server.login(user, setting("SMTP_PASSWORD"))
            server.send_message(message)
    except smtplib.SMTPAuthenticationError:
        raise DeliveryFailed("The mail server refused the login. Gmail needs an app password.") from None
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        raise DeliveryFailed(f"The email could not be sent ({type(exc).__name__}).") from None


def channels() -> dict:
    out = {}
    if setting("TELEGRAM_BOT_TOKEN") and setting("TELEGRAM_CHAT_ID"):
        out["Telegram"] = telegram
    if setting("SMTP_USER") and setting("SMTP_PASSWORD"):
        out["Email"] = email
    return out


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(watchlist.DB, timeout=10)
    con.execute("CREATE TABLE IF NOT EXISTS sent (channel TEXT, id TEXT, at TEXT, PRIMARY KEY (channel, id))")
    return con


def _claim(channel: str, ids: list[str]) -> set[str]:
    """Reserve alerts before sending, so the app and the background job cannot both send one."""
    now = datetime.now(market.NY).isoformat()
    with closing(_connect()) as con, con:
        return {
            i for i in ids if con.execute("INSERT OR IGNORE INTO sent VALUES (?, ?, ?)", (channel, i, now)).rowcount
        }


def _release(channel: str, ids: set[str]) -> None:
    with closing(_connect()) as con, con:
        con.executemany("DELETE FROM sent WHERE channel=? AND id=?", [(channel, i) for i in ids])


def _signed(value: float) -> str:
    return f"{value:+.1f}%"


def _filing_lines(filed: list[dict]) -> list[str]:
    return [f"- {'; '.join(f['events'])}: {f['url']}" for f in filed]


def _move_text(move: dict, why: dict | None) -> str:
    day = date.fromisoformat(move["date"])
    verb = "rose" if move["change_pct"] > 0 else "fell"
    lines = [
        f"{move['symbol']} ({move['name']}) {verb} {abs(move['change_pct']):.1f}% on {day:%b} {day.day}, "
        f"to ${move['close']:,.2f}"
    ]
    if why is None or why["filings"] is None:
        lines.append("SEC filings could not be checked.")
    elif why["filings"]:
        lines += ["Filed with the SEC since the previous close:", *_filing_lines(why["filings"])]
    else:
        lines.append("No SEC filing that day.")
    if why and why["news"]:
        lines += ["Headlines:", *[f"- {n['title']}: {n['url']}" for n in why["news"][:2]]]
    if why and why["market_pct"] is not None:
        typical = f"Typical S&P 500 stock that day: {_signed(why['market_pct'])}."
        if why["sector_pct"] is not None:
            typical += f" Typical {why['sector']} stock: {_signed(why['sector_pct'])}."
        lines.append(typical)
    return "\n".join(lines)


def proved_wrong(since: str) -> list[dict]:
    """Conditions from the journal that became true. The user's own words and holdings are not sent."""
    try:
        # A reason for owning a stock no longer matters once it is sold, unless the user still follows it.
        sold = set(portfolio.symbols()) - set(portfolio.held()) - set(watchlist.saved()[0])
        notes = [n for n in journal.view() if n["symbol"] not in sold]
    except Exception:
        log.warning("The journal could not be checked", exc_info=True)
        return []
    out = []
    for note in notes:
        for c in note["conditions"]:
            if not c["met"] or c["known"] or c["met_since"][:10] < since:
                continue
            period = f", in the report to {c['period_end']}" if c["period_end"] else ""
            out.append(
                {
                    "symbol": note["symbol"],
                    "at": c["met_since"],
                    "words": c["text"],
                    "id": f"journal {note['symbol']} {c['kind']} {c['value']:g} {c['met_since'][:10]}",
                    "title": f"{note['symbol']}: check your reason",
                    "text": f"{note['symbol']}: a condition you set is now true{period}. {c['text']}.",
                }
            )
    return out


def dollars(value: float) -> str:
    return f"${value / 1e6:,.1f} million" if value >= 999_500 else f"${value:,.0f}"


def _insider_text(symbol: str, buy: dict) -> str:
    first, last = (date.fromisoformat(buy["days"][i]) for i in (0, -1))
    when = f"on {last:%b} {last.day}" if first == last else f"from {first:%b} {first.day} to {last:%b} {last.day}"
    lines = [
        f"{symbol}: {buy['name']} ({buy['role']}) bought {dollars(buy['value'])} of its shares {when}, "
        f"at about ${buy['price']:,.2f} each."
    ]
    if buy["together"] >= insiders.SEVERAL:
        lines.append(f"{buy['together']} insiders have reported buying within {insiders.TOGETHER} days.")
    return "\n".join([*lines, buy["url"]])


def _insider_buys(symbols: set[str], since: str) -> list[dict]:
    """Notable purchases by executives and directors of companies the user follows or owns."""
    out = []
    for symbol in sorted(symbols):
        try:
            found = insiders.alerts_for(symbol, since)
        except market.DataUnavailable:
            continue  # already recorded on the data status page
        out += [
            {
                "id": f"insider {b['id']}",
                "symbol": symbol,
                "title": f"{symbol} insider bought",
                "text": _insider_text(symbol, b),
            }
            for b in found
        ]
    return out


def _signs(symbols: set[str], since: str) -> list[dict]:
    """Serious events at companies the user follows or owns, in the company's own words."""
    out = []
    for symbol in sorted(symbols):
        try:
            found = signs.since(symbol, since)
        except market.DataUnavailable:
            continue  # already recorded on the data status page
        for s in found:
            lines = [f"{symbol}: {s['title']}."]
            if s["words"]:
                lines.append(f"In its own words: {s['words']}")
            if s["settled"]:
                lines.append(f"{s['settled']['text']} on {s['settled']['date']}.")
            title = f"{symbol} {'update' if s['good'] else 'warning sign'}"
            text = "\n".join([*lines, s["url"]])
            out.append({"id": s["id"], "symbol": symbol, "title": title, "text": text, "filing": s["filing"]})
    return out


def _results() -> list[dict]:
    """Reminders before results. A problem here must not hold back the other alerts."""
    try:
        with closing(_connect()) as con:
            sent = [i for (i,) in con.execute("SELECT id FROM sent WHERE id LIKE 'results %' ORDER BY at DESC")]
        return upcoming.messages(sent)
    except Exception:
        log.warning("Results reminders could not be checked", exc_info=True)
        return []


def _since() -> str:
    return (datetime.now(market.NY).date() - timedelta(days=RECENT)).isoformat()


def _prices() -> list[dict]:
    """Price alerts that came true. A problem here must not hold back the other alerts."""
    try:
        pricealerts.check()
        return pricealerts.reached(_since())
    except Exception:
        log.warning("Price alerts could not be checked", exc_info=True)
        return []


def _rules() -> list[dict]:
    """Rules the user practises that want an answer."""
    try:
        return rules.messages()
    except Exception:
        log.warning("The practised rules could not be checked", exc_info=True)
        return []


def _orders() -> list[dict]:
    """Practice orders that had to wait, and have now traded or ended."""
    try:
        return practice.messages(_since())
    except Exception:
        log.warning("The practice orders could not be checked", exc_info=True)
        return []


def _month() -> list[dict]:
    """The message about the month that ended. Only listed in the app, unless the user wants it sent too."""
    try:
        return monthly.messages()
    except Exception:
        log.warning("The monthly message could not be made", exc_info=True)
        return []


def followed() -> set[str]:
    """Everything the user follows or owns."""
    return {*watchlist.saved()[0], *portfolio.held()}


def pending() -> list[dict]:
    """Every alert from the last few days, sent or not: {id, title, text}."""
    watched = watchlist.view()
    found = events.view(watched)
    since = _since()
    everyone = followed()
    warnings = _signs(everyone, since)
    explained = {s["filing"] for s in warnings}
    out, covered = [*proved_wrong(since), *warnings], set()
    for m in watched["moves"]:
        if m["date"] < since:
            continue
        why = found["reasons"].get(f"{m['symbol']} {m['date']}")
        covered |= {f["id"] for f in (why or {}).get("filings") or []}
        way = "up" if m["change_pct"] > 0 else "down"
        out.append(
            {
                "id": f"{m['symbol']} {m['date']} {way}",
                "symbol": m["symbol"],
                "title": f"{m['symbol']} {way} {abs(m['change_pct']):.1f}%",
                "text": _move_text(m, why),
            }
        )
    for f in found["filings"]:
        # The warning sign says more about the same filing.
        if f["accepted"][:10] >= since and f["id"] not in explained:
            what = "; ".join(f["events"])
            out.append(
                {
                    "id": f["id"],
                    "symbol": f["symbol"],
                    "title": f"{f['symbol']} filing",
                    "text": f"{f['symbol']}: {what}\n{f['url']}",
                    "covered": f["id"] in covered,
                }
            )
    return (
        out
        + _results()
        + _insider_buys(everyone, since)
        + _prices()
        + _orders()
        + renamed.messages(since)
        + _rules()
        + _month()
    )


def _reports() -> list[dict]:
    """What moved in new reports, by the user's own rules."""
    try:
        return newreports.messages(followed(), _since())
    except Exception:
        log.warning("The new reports could not be checked", exc_info=True)
        return []


def run() -> dict[str, str]:
    """Find what is new, list it in the app and send it. Returns what happened on each channel."""
    waiting = pending()
    notices.keep(waiting)
    results = _send(waiting)
    # Reading a new report can take a minute, so everything else goes out first.
    if late := _reports():
        notices.keep(late, whole=False)
        for name, result in _send(late).items():
            if result != "nothing new" and not results.get(name, "").startswith("failed"):
                results[name] = result
    return results


def run_prices() -> dict[str, str]:
    """Only the price alerts, which are looked at more often than the rest."""
    waiting = _prices()
    if not waiting:
        return {}
    notices.keep(waiting, whole=False)
    return _send(waiting)


def _send(waiting: list[dict]) -> dict[str, str]:
    ready, results = channels(), {}
    waiting = [a for a in waiting if not a.get("stays")]
    for name, send in ready.items():
        mine = _claim(name, [a["id"] for a in waiting])
        # A filing already described under a move is not repeated.
        new = [a for a in waiting if a["id"] in mine and not a.get("covered")]
        if not new:
            results[name] = "nothing new"
        for start in range(0, len(new), 6):
            batch = new[start : start + 6]
            titles = [a["title"] for a in batch]
            subject = "MMI: " + ", ".join(titles[:3]) + (f" and {len(titles) - 3} more" if len(titles) > 3 else "")
            try:
                send(subject, "\n\n".join(a["text"] for a in batch) + "\n\nNot investment advice.")
            except DeliveryFailed as exc:
                feeds.failed(f"{name}: alerts", exc)
                unsent = {a["id"] for a in new[start:]}
                _release(name, unsent | {a["id"] for a in waiting if a["id"] in mine and a.get("covered")})
                results[name] = f"failed: {exc}"
                break
            feeds.worked(f"{name}: alerts")
            results[name] = f"sent {start + len(batch)}"
    return results
