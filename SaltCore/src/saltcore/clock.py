"""交易日与时间窗口：所有时间窗口都由 salt-data 的 1min 合成。

- 1min 的 ``ts`` 是 bar 起点（日盘最后一根是 14:59）。
- 交易日：17:00 以后的分钟归入日历上严格晚于当天的下一个交易日；其余分钟（含跨零点的夜盘尾段）
  归入不早于当天的第一个交易日。日历用 salt-data 官方日历，不用主力表日期。
- 分钟内假设路径：开 ≤ 收时 开→低→高→收，开 > 收时 开→高→低→收，每根 bar 4 个逻辑价格点。
- 无效 1min（成交量为 0 的占位分钟、非正价格、OHLC 不自洽）剔除，不修补；剔除数量记在 ``frame.attrs["dropped"]``。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .read import data_root, read_bars

CALENDAR_FILE = Path("代码/config/both/trading_calendar.json")
NIGHT_FROM_HOUR = 17


def read_calendar(root: str | Path | None = None) -> np.ndarray:
    """官方交易日历 → ``datetime64[ns]`` 升序数组。"""
    payload = json.loads((data_root(root) / CALENDAR_FILE).read_text(encoding="utf-8"))
    holidays = set(payload["holiday_dates"])
    days = pd.date_range(payload["start_date"], payload["end_date"])
    keep = [d for d in days if d.weekday() in payload["weekdays"] and str(d.date()) not in holidays]
    return np.asarray(keep, dtype="datetime64[ns]")


def trading_day(ts: pd.Series, calendar: np.ndarray) -> pd.Series:
    """每根 1min 所属的交易日；超出日历的为 NaT。"""
    cal = calendar.astype("datetime64[D]")
    day = ts.dt.normalize().to_numpy(dtype="datetime64[D]")
    night = (ts.dt.hour >= NIGHT_FROM_HOUR).to_numpy()
    idx = np.where(night, np.searchsorted(cal, day, side="right"), np.searchsorted(cal, day, side="left"))
    ok = idx < len(cal)
    out = np.full(len(ts), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    out[ok] = calendar[idx[ok]]
    return pd.Series(out, index=ts.index, name="trading_day")


def clean_bars(bars: pd.DataFrame, calendar: np.ndarray) -> pd.DataFrame:
    """剔除无效 1min，按时间排序，加 ``trading_day`` 列。"""
    o, h, l, c = (bars[k].to_numpy(dtype="float64") for k in ("open", "high", "low", "close"))
    valid = (
        np.isfinite(o) & np.isfinite(h) & np.isfinite(l) & np.isfinite(c)
        & (l > 0) & (h >= l) & (o >= l) & (o <= h) & (c >= l) & (c <= h)
        & (bars["volume"].to_numpy(dtype="float64") > 0)
    )
    frame = bars.loc[valid].sort_values("ts", ignore_index=True)
    frame["trading_day"] = trading_day(frame["ts"], calendar)
    frame = frame[frame["trading_day"].notna()].reset_index(drop=True)
    frame.attrs["dropped"] = int(len(bars) - len(frame))
    return frame


def read_trading_bars(calendar: np.ndarray, start, end, *, product=None, contract=None) -> pd.DataFrame:
    """按交易日区间（两端包含）读取干净的 1min，返回 ``trading_day`` 列。

    从首日前一个交易日的 17:00 读到末日的 17:00，再按交易日筛选；
    周五夜盘、跨零点及长假前后的边界都由同一份日历确定。
    """
    start_day, end_day = (pd.Timestamp(day).normalize() for day in (start, end))
    first = int(np.searchsorted(calendar, start_day.to_datetime64()))
    night_from = pd.Timedelta(hours=NIGHT_FROM_HOUR)
    start_at = pd.Timestamp(calendar[first - 1]) + night_from if first else start_day
    raw = read_bars(
        product=product, contract=contract, freq="1min", start=start_at, end=end_day + night_from,
    ).one()
    bars = clean_bars(raw, calendar)
    return bars[bars["trading_day"].between(start_day, end_day)].reset_index(drop=True)


def to_daily(bars: pd.DataFrame) -> pd.DataFrame:
    """干净的 1min（``clean_bars`` 的结果）→ 每个 (trading_day, contract) 一行：
    ``open, high, low, close, first_ts, last_ts, bars``。close 是当天最后一根 1min 的收盘。"""
    out = bars.groupby(["trading_day", "contract"], sort=True).agg(
        open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"),
        first_ts=("ts", "min"), last_ts=("ts", "max"), bars=("close", "size"),
    )
    return out.reset_index()


def logical_points(o, h, l, c) -> tuple[np.ndarray, np.ndarray]:
    """每根 bar 的 4 个逻辑价格点 ``(n, 4)`` 与是否阴线。"""
    o, h, l, c = (np.asarray(x, dtype="float64") for x in (o, h, l, c))
    down = o > c
    return np.column_stack([o, np.where(down, h, l), np.where(down, l, h), c]), down


def day_points(bars: pd.DataFrame) -> dict[pd.Timestamp, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """干净的 1min → ``{交易日: (价格点, 点在 bar 内的序号 0~3, 所在 bar 的 ts)}``，按时间展开；序号 0 是开盘点。"""
    points, _ = logical_points(bars["open"], bars["high"], bars["low"], bars["close"])
    n = len(bars)
    price, rank = points.ravel(), np.tile(np.arange(4), n)
    stamp = np.repeat(bars["ts"].to_numpy(), 4)
    days = bars["trading_day"].to_numpy()
    cut = np.flatnonzero(days[1:] != days[:-1]) + 1
    starts, ends = np.r_[0, cut], np.r_[cut, n]
    return {
        pd.Timestamp(days[s]): (price[4 * s:4 * e], rank[4 * s:4 * e], stamp[4 * s:4 * e])
        for s, e in zip(starts, ends, strict=True)
    }
