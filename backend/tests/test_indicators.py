import pandas as pd
import pytest

from app.indicators import atr, rsi, sma


def test_sma_waits_for_a_full_window():
    out = sma(pd.Series([1.0, 2, 3, 4]), 3)
    assert out.isna().tolist() == [True, True, False, False]
    assert out.iloc[-1] == 3


def test_rsi_extremes_and_balance():
    up = pd.Series(range(1, 40), dtype=float)
    assert rsi(up).iloc[-1] == 100
    assert rsi(-up).iloc[-1] == 0
    zigzag = pd.Series([10.0, 11] * 200)
    assert rsi(zigzag).iloc[-1] == pytest.approx(50, abs=3)


def test_atr_counts_overnight_gaps():
    n = 60
    close = pd.Series([100.0 + 10 * i for i in range(n)])
    # Each day ranges only 2, but opens 10 above the last close: high - previous close = 11.
    assert atr(close + 1, close - 1, close).iloc[-1] == pytest.approx(11, abs=0.2)
