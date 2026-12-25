"""Companies that split off a part of themselves, and what their shareholders got for each share.

Yahoo records a spin-off as a "split" with an odd ratio, which says what the part was worth but not which company it
became. This list does. Each entry was checked against the prices of the day: what Yahoo took off the old company's
price must equal the new company's price times the shares received.
"""

from fractions import Fraction

import pandas as pd

# The company, the first day without the part, and the shares received for each share held before.
KNOWN = {
    ("A", "2014-11-03"): {"KEYS": 1 / 2},
    ("ABT", "2013-01-02"): {"ABBV": 1},
    ("ADP", "2007-04-02"): {"BR": 1 / 4},
    ("BDX", "2022-04-01"): {"EMBC": 1 / 5},
    ("BDX", "2026-02-10"): {"WAT": 0.135},
    ("BWA", "2023-07-05"): {"PHIN": 1 / 5},
    ("CAG", "2016-11-10"): {"LW": 1 / 3},
    ("CMCSA", "2026-01-05"): {"VSNT": 1 / 25},
    ("COP", "2012-05-01"): {"PSX": 1 / 2},
    ("CTVA", "2026-10-01"): {"VYLR": 1},
    ("CXT", "2023-04-04"): {"CR": 1},
    ("DD", "2019-04-02"): {"DOW": 1 / 3},
    ("DD", "2019-06-03"): {"CTVA": 1 / 3},
    ("DD", "2025-11-03"): {"Q": 1 / 2},
    ("DHR", "2016-07-05"): {"FTV": 1 / 2},
    ("DHR", "2023-10-02"): {"VLTO": 1 / 3},
    ("DTE", "2021-07-01"): {"DTM": 1 / 2},
    ("EBAY", "2015-07-20"): {"PYPL": 1},
    ("ENOV", "2022-04-05"): {"ESAB": 1 / 3},
    ("EXC", "2022-02-02"): {"CEG": 1 / 3},
    ("FDX", "2026-06-01"): {"FDXF": 1 / 2},
    ("FTV", "2020-10-09"): {"VNT": 2 / 5},
    ("FTV", "2025-06-30"): {"RAL": 1 / 3},
    ("GE", "2019-02-26"): {"WAB": 0.005371},
    ("GE", "2023-01-04"): {"GEHC": 1 / 3},
    ("GE", "2024-04-02"): {"GEV": 1 / 4},
    ("HLT", "2017-01-04"): {"PK": 1 / 5, "HGV": 1 / 10},
    ("HON", "2018-10-01"): {"GTX": 1 / 10},
    ("HON", "2018-10-29"): {"REZI": 1 / 6},
    ("HON", "2025-10-30"): {"SOLS": 1 / 4},
    ("HON", "2026-06-29"): {"HONA": 1 / 2},
    ("HPE", "2017-04-03"): {"DXC": 0.085904},
    ("HPQ", "2015-11-02"): {"HPE": 1},
    ("IBM", "2021-11-04"): {"KD": 1 / 5},
    ("ILMN", "2024-06-25"): {"GRAL": 1 / 6},
    ("J", "2024-09-30"): {"AMTM": 1},
    ("LH", "2023-07-03"): {"FTRE": 1},
    ("MAR", "2011-11-22"): {"VAC": 1 / 10},
    ("MDU", "2023-06-01"): {"KNF": 1 / 4},
    ("MDU", "2024-11-01"): {"ECG": 1 / 4},
    ("MET", "2017-08-07"): {"BHF": 1 / 11},
    ("MMM", "2024-04-01"): {"SOLV": 1 / 4},
    ("MRK", "2021-06-03"): {"OGN": 1 / 10},
    ("MUR", "2013-09-03"): {"MUSA": 1 / 4},
    ("NOC", "2011-03-31"): {"HII": 1 / 6},
    ("O", "2021-11-15"): {"ONL": 1 / 10},
    ("PFE", "2020-11-17"): {"VTRS": 0.124079},
    ("PNR", "2018-05-01"): {"NVT": 1},
    ("REZI", "2026-08-04"): {"ADIG": 1 / 2},
    ("RTX", "2020-04-03"): {"CARR": 1, "OTIS": 1 / 2},
    ("SNX", "2020-12-01"): {"CNXC": 1},
    ("SPGI", "2026-07-01"): {"MBGL": 1},
    ("SPHR", "2023-04-21"): {"MSGE": 1},
    ("T", "2022-04-11"): {"WBD": 0.241917},
    ("TNL", "2018-06-01"): {"WH": 1},
    ("VFC", "2019-05-23"): {"KTB": 1 / 7},
    ("VNO", "2015-01-16"): {"UE": 1 / 2},
    ("VNO", "2017-07-18"): {"JBGS": 1 / 2},
    ("VYX", "2023-10-17"): {"NATL": 1 / 2},
    ("WDC", "2025-02-24"): {"SNDK": 1 / 3},
    ("WPC", "2023-11-02"): {"NLOP": 1 / 15},
    ("XPO", "2021-08-02"): {"GXO": 1},
    ("XPO", "2022-11-01"): {"RXO": 1},
    ("XRX", "2017-01-03"): {"CNDT": 1 / 5},
}
# On these days the company also merged its own shares, and Yahoo gives one ratio for both.
MERGED = {
    ("DD", "2019-06-03"): 1 / 3,
    ("ENOV", "2022-04-05"): 1 / 3,
    ("HLT", "2017-01-04"): 1 / 3,
    ("HON", "2026-06-29"): 1 / 2,
}


def is_split(ratio: float) -> bool:
    """Whether a ratio is a real split, such as 4:1 or 3:2.

    Yahoo also records a spin-off as a "split" with an odd ratio, such as 1281:1000. That moves the
    price but does not change how many shares anyone owns.
    """
    ratio = max(ratio, 1 / ratio)
    return abs(float(Fraction(ratio).limit_denominator(20)) - ratio) < 1e-4


def divide(symbol: str, splits: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Yahoo's splits as the real ones, which change how many shares someone has, and the spin-offs, which do not."""
    real, spun = {}, {}
    for at, ratio in splits[splits > 0].items():
        key = (symbol, at.date().isoformat())
        if key in KNOWN:
            merged = MERGED.get(key, 1.0)
            spun[at] = ratio / merged
            if merged != 1:
                real[at] = merged
        else:
            (real if is_split(ratio) else spun)[at] = ratio
    made = lambda found: pd.Series(found, index=splits.index[splits.index.isin(list(found))], dtype=float)  # noqa: E731
    return made(real), made(spun)
