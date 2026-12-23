"""Technical indicators. Each value at time t uses only data up to and including t."""

import numpy as np
import pandas as pd


def sma(close, n: int):
    return close.rolling(n, min_periods=n).mean()


def _wilder(x, n: int):
    return x.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(close, n: int = 14):
    """Wilder's RSI. Works on a Series or on a DataFrame with one column per stock."""
    change = close.diff()
    gain = _wilder(change.clip(lower=0), n)
    loss = _wilder(-change.clip(upper=0), n)
    return 100 * gain / (gain + loss).replace(0, np.nan)


def atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int = 14) -> pd.Series:
    """Average true range: the typical size of one day's move, including overnight gaps."""
    prev = close.shift()
    true_range = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return _wilder(true_range, n)
