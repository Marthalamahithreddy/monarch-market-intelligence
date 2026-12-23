import numpy as np
import pandas as pd
import pytest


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
