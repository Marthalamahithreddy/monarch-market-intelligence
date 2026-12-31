"""One small file with how someone set up MMI, for a friend or another computer of their own.

It holds saved screens, groups of watched stocks, companies saved to be compared, the user's own colours, which changes
in a report matter, and the order of a company's page. The colours are kept in the browser, so the page adds them.
Never trades, amounts, goals, notes, keys or contact details: the file is made from the few fields named here.

A file from someone else is not trusted. main.py checks its shape, names lose anything that could be a link, and it
only ever adds: what the user already has stays as it is.
"""

import re
import unicodedata
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor

from . import arrange, backup, market, newreports, rivals, screener, screens, watchlist

FORMAT = 1  # goes up when an older MMI could no longer read the file
BIGGEST = 200_000  # bytes. A full one is far smaller
MOST_SCREENS = 50
MOST_STOCKS = watchlist.LIMIT
RULES = ("debt", "figures", "claims", "own")
# "evil.com" and "https://" become plain words. "U.S. banks" and "1.5x" stay as they are.
LINK = re.compile(r"(?<=\w)\.(?=[^\W\d_]{2})|:?//+|@")


class BadSetup(Exception):
    """A file that cannot be used. The message says why, and nothing was changed."""


def plain(name: str) -> str:
    """A name from someone else as harmless text: without links and without characters that cannot be seen."""
    seen = "".join(" " if unicodedata.category(c)[0] in "CZ" else c for c in name)
    return " ".join(LINK.sub(" ", seen).split())


def _free(name: str, taken: Iterable[str], most: int) -> str:
    """The name, or with a number if there is another one by that name."""
    used = {t.casefold() for t in taken}
    n, found = 1, name[:most]
    while found.casefold() in used:
        n += 1
        found = f"{name[: most - len(str(n)) - 3].rstrip()} ({n})"
    return found


def _known(name: str, what: str, value: object, own: list[dict]) -> str | None:
    """The user's name for the same thing. It can have a number, from when this file was added before."""
    same = re.compile(rf"{re.escape(name)}( \(\d+\))?", re.IGNORECASE)
    return next((o["name"] for o in own if o[what] == value and same.fullmatch(o["name"])), None)


def _tickers(symbols: list[str]) -> list[str]:
    """In their order, once each, and written as MMI does."""
    return list(dict.fromkeys(s.upper().replace(".", "-") for s in symbols))


def _filters(of: dict) -> dict:
    """In one form, because older screens lack the scope."""
    ranges = {k: {"min": r.get("min"), "max": r.get("max")} for k, r in (of.get("ranges") or {}).items()}
    return {"scope": of.get("scope") or "sp500", "sectors": sorted(of.get("sectors") or []), "ranges": ranges}


def mine() -> dict:
    """Everything that could be shared, in the form of the file. The page lets the user leave things out."""
    rules, page = newreports.rules(), arrange.saved()
    return {
        "mmi_setup": FORMAT,
        "screens": [{"name": s["name"], "filters": _filters(s["filters"])} for s in screens.saved()][:MOST_SCREENS],
        "groups": [{"name": g["name"], "symbols": g["symbols"]} for g in watchlist.groups() if g["symbols"]],
        "rivals": [{"name": r["name"], "symbols": r["symbols"]} for r in rivals.saved()],
        "themes": [],
        "rules": None if rules == newreports.USUAL else {k: rules[k] for k in RULES},
        "page": page if page["sections"] else None,
    }


def look(file: dict) -> dict:
    """What a file would add. `have` marks what the user has already, and `kept` what stays the user's own."""
    own = mine()
    out = {"screens": [], "groups": [], "rivals": [], "themes": [], "rules": None, "page": None}
    taken = [s["name"] for s in screens.saved()]
    for s in file["screens"]:
        name, filters = plain(s["name"]) or "Shared screen", _filters(s["filters"])
        have = _known(name, "filters", filters, own["screens"])
        taken.append(have or _free(name, taken, 60))
        out["screens"].append({"name": taken[-1], "filters": filters, "have": have is not None})
    taken = [g["name"] for g in watchlist.groups()]
    for g in file["groups"]:
        name = plain(g["name"]) or "Shared group"
        symbols = sorted(_tickers(g["symbols"]))
        have = _known(name, "symbols", symbols, own["groups"])
        taken.append(have or _free(name, taken, 40))
        out["groups"].append({"name": taken[-1], "symbols": symbols, "have": have is not None})
    taken = [r["name"] for r in rivals.saved()]
    for r in file["rivals"]:
        name, symbols = plain(r["name"]) or "Shared companies", _tickers(r["symbols"])
        if len(symbols) > 1:
            have = _known(name, "symbols", symbols, own["rivals"])
            taken.append(have or _free(name, taken, 40))
            out["rivals"].append({"name": taken[-1], "symbols": symbols, "have": have is not None})
    out["themes"] = [t | {"name": plain(t["name"])[:30] or "Shared theme"} for t in file["themes"]]
    for part in ("rules", "page"):
        if file[part] and file[part].get("sections", True):  # an empty order is the usual page
            out[part] = {**file[part], "have": file[part] == own[part]}
            out[part]["kept"] = own[part] is not None and not out[part]["have"]
    if newreports.rules()["tell"] and out["rules"] and not out["rules"]["have"]:
        out["rules"]["kept"] = True  # turned on as they are, so they are a choice too
    return out


def _missing(symbols: list[str]) -> set[str]:
    """Stocks without a price, which the watchlist does not take."""

    def known(symbol: str) -> bool:
        try:
            watchlist.latest_quote(symbol)
            return True
        except market.DataUnavailable:
            return False

    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(known, symbols))
    if symbols and not any(found):
        raise BadSetup("None of its stocks could be found right now. Try again later. Nothing was changed.")
    return {s for s, there in zip(symbols, found, strict=True) if not there}


def add(file: dict) -> dict:
    """Adds what the file has and the user has not. Everything is checked before the first change."""
    new = look(file)
    lists = [s for s in new["screens"] if not s["have"]]
    groups = [g for g in new["groups"] if not g["have"]]
    rows = screener.everything() if lists else []
    watched = watchlist.saved()[0]
    missing = _missing(sorted({s for g in groups for s in g["symbols"]} - {*watched}))
    groups = [g | {"symbols": [s for s in g["symbols"] if s not in missing]} for g in groups]
    groups = [g for g in groups if g["symbols"]]
    more = {s for g in groups for s in g["symbols"]} - {*watched}
    if len(watched) + len(more) > watchlist.LIMIT:
        raise BadSetup(
            f"The watchlist holds up to {watchlist.LIMIT} stocks. You have {len(watched)}, and these groups bring "
            f"{len(more)} more. Leave out a group. Nothing was changed."
        )
    if len(watchlist.groups()) + len(groups) > watchlist.GROUPS:
        raise BadSetup(f"You can have up to {watchlist.GROUPS} groups. Leave some out. Nothing was changed.")
    pairs = [r for r in new["rivals"] if not r["have"]]
    if len(rivals.saved()) + len(pairs) > rivals.LIMIT:
        raise BadSetup(
            f"You can save up to {rivals.LIMIT} groups of companies to compare. Leave some out. Nothing was changed."
        )
    rules, page = ({"have": True} if new[k] is None else new[k] for k in ("rules", "page"))
    use_rules, use_page = (not p["have"] and not p["kept"] for p in (rules, page))
    if lists or groups or pairs or use_rules or use_page:
        backup.before("adding a set-up from a file")
    watchlist.add_groups(groups)
    for s in lists:
        screens.save(s["name"], s["filters"], rows)
    for r in pairs:
        rivals.save(r["name"], r["symbols"])
    if use_rules:
        # Whether they bring messages is for the user to decide.
        newreports.choose({k: rules[k] for k in RULES} | {"tell": False})
    if use_page:
        arrange.save(page["sections"], page["away"])
    return {
        "screens": len(lists),
        "groups": len(groups),
        "stocks": len(more),
        "rivals": len(pairs),
        "rules": use_rules,
        "page": use_page,
        "missing": sorted(missing),
    }
