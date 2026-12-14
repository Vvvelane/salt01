"""交易日历与信息可用时钟。

- 品种交易日历取主力合约时间表的日期（每个交易日一行，含 REVIEW 日）。
- ``available_at``：交易日 D 的完整 1min 在 D 日 ``delivery_local_time`` 交付后才可用；D 日的 q、atr、Q_D、G_D
  在这之后才用于下一交易日。不能因为数据库里有整天数据就假设 D 日盘中已知。
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def to_ns(values) -> np.ndarray:
    """时间戳 → int64 纳秒（带时区时为 UTC 纪元），与存储精度无关。"""
    return pd.DatetimeIndex(values).as_unit("ns").asi8


def product_calendar(schedule: pd.DataFrame) -> np.ndarray:
    return np.asarray(schedule["trading_day"].drop_duplicates().sort_values(), dtype="datetime64[D]")


def delivery_times(days, cfg: dict) -> pd.Series:
    """交易日 D 的数据交付时点（D 日本地时间 ``delivery_local_time``）。"""
    market = cfg["market"]
    clock = pd.Timedelta(f"{market['delivery_local_time']}:00")
    stamps = pd.DatetimeIndex(pd.to_datetime(days)).normalize() + clock
    return pd.Series(stamps.tz_localize(market["timezone"]), index=getattr(days, "index", None))
