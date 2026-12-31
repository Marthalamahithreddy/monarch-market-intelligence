import socket

import numpy as np
import pandas as pd
import pytest
from curl_cffi import requests

from app import (
    backup,
    events,
    fed,
    feeds,
    filed,
    inflation,
    insiders,
    market,
    newer,
    origins,
    past,
    portfolio,
    practice,
    renamed,
    screener,
    screens,
    space,
    spun,
    strength,
    watchlist,
)


@pytest.fixture(autouse=True)
def never_the_real_data(tmp_path, monkeypatch):
    """No test may read or write the user's own files."""
    for module in (events, feeds, filed, insiders, portfolio, practice, screens, watchlist):
        monkeypatch.setattr(module, "DB", tmp_path / module.DB.name)
    monkeypatch.setattr(practice, "_no_rates", 0.0)
    monkeypatch.setattr(practice, "_seen", None)
    monkeypatch.setattr(backup, "FOLDER", tmp_path / "backups")
    monkeypatch.setattr(feeds, "SAVED", tmp_path / "saved")
    monkeypatch.setattr(newer, "FILE", tmp_path / "newer.json")
    monkeypatch.setattr(space, "FOLDER", tmp_path / "sec")
    monkeypatch.setattr(strength, "SAVED", tmp_path / "saved" / "strength.json")
    monkeypatch.setattr(renamed, "KEPT", tmp_path / "tickers.json")
    monkeypatch.setattr(renamed, "sec_identity", lambda: None)
    monkeypatch.setattr(market, "CLOSINGS", tmp_path / "closings.json")
    monkeypatch.setattr(market, "_shut", None)
    monkeypatch.setattr(market, "_opened", None)
    monkeypatch.setattr(spun, "FOUND", tmp_path / "spun.json")
    monkeypatch.setattr(origins, "_names", lambda symbol: 1 / 0)  # so nothing waits for the SEC
    monkeypatch.setattr(strength, "_kept", (0.0, {}))
    monkeypatch.setattr(strength, "_tried", 0.0)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Nothing outside this computer is asked, so no test can fail because Yahoo or the SEC does not answer."""
    look_up = socket.getaddrinfo

    def only_here(host, *args, **more):
        if host in (None, "localhost", "127.0.0.1", "::1"):
            return look_up(host, *args, **more)
        raise socket.gaierror(f"no network in tests: {host}")

    def down(_, method, url, *args, **more):
        raise requests.exceptions.ConnectionError(f"no network in tests: {url}")

    monkeypatch.setattr(socket, "getaddrinfo", only_here)
    monkeypatch.setattr(requests.Session, "request", down)  # it looks up addresses by itself


@pytest.fixture(autouse=True)
def no_fed(monkeypatch):
    """The Fed's website is never asked. Its own tests put pages in its place."""

    def down(_):
        raise OSError("no network in tests")

    monkeypatch.setattr(fed, "_get", down)
    monkeypatch.setattr(fed, "_kept", {})


@pytest.fixture(autouse=True)
def nothing_known_to_be_gone():
    """What one test takes off the market still trades in the next."""
    portfolio._has_no_prices.clear()
    watchlist._left.clear()


@pytest.fixture(autouse=True)
def no_prices_from_before(monkeypatch):
    """Nor does a page get the prices of another test."""
    monkeypatch.setattr(market, "_now", {})
    monkeypatch.setattr(market, "_failed_at", -1e9)
    monkeypatch.setattr(screener, "_last", None)


@pytest.fixture(autouse=True)
def no_inflation(monkeypatch):
    """Inflation figures are never asked for either."""

    def down(*_):
        raise OSError("no network in tests")

    monkeypatch.setattr(inflation, "_get", down)
    monkeypatch.setattr(past, "_get", down)
    for saved in (inflation.months, past.returns, past.past):
        saved.clear()


@pytest.fixture(scope="session")
def bars() -> pd.DataFrame:
    """Six years of made-up daily bars with gaps, so tests never need the network."""
    rng = np.random.default_rng(7)
    n = 1500
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, n)))
    open_ = np.r_[100, close[:-1]] * np.exp(rng.normal(0, 0.004, n))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.01, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.01, n))
    index = pd.bdate_range("2018-01-01", periods=n)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close}, index=index)
