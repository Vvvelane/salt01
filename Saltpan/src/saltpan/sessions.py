"""交易日归属：17:00 以后的分钟（夜盘开盘段）归入日历上严格晚于当天的下一个交易日；
其余分钟（含跨零点的夜盘尾段、周六凌晨）归入不早于当天的第一个交易日。"""

from __future__ import annotations

import numpy as np
import pandas as pd

NIGHT_FROM_HOUR = 17


def trading_dates(ts: pd.Series, calendar: np.ndarray) -> pd.Series:
    day = ts.dt.normalize().to_numpy(dtype="datetime64[D]")
    night = (ts.dt.hour >= NIGHT_FROM_HOUR).to_numpy()
    idx = np.where(
        night,
        np.searchsorted(calendar, day, side="right"),
        np.searchsorted(calendar, day, side="left"),
    )
    ok = idx < len(calendar)
    out = np.full(len(ts), np.datetime64("NaT"), dtype="datetime64[D]")
    out[ok] = calendar[idx[ok]]
    return pd.Series(pd.to_datetime(out), index=ts.index, name="trading_date")
