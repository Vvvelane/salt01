"""标准化 1min bar：交易日、Session、分钟区间与逻辑价格点。

- SaltCore 的 ``ts`` 是 bar 起点（日盘最后一根为 14:59），bar 覆盖 ``[bar_start, bar_start + 1min]``。
- 交易日沿用 Saltpan 口径：17:00 以后的分钟归入下一个交易日。
- Session：按交易时段表（``market.source.session_starts``）分盘，每根 bar 属于开盘时刻不晚于它的最后一盘；
  不再用 bar 间隔推断，清淡合约盘中长时间无成交不会被误判成新盘。``session_no`` 是当日第几盘（无夜盘的日子从 1 开始）。
- 分钟内假设路径：O ≤ C 时 O→L→H→C，O > C 时 O→H→L→C。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from saltpan.sessions import NIGHT_FROM_HOUR, trading_dates

from core.schema import BAR, conform

PRICE = ["open", "high", "low", "close"]


def normalize(raw: pd.DataFrame, calendar: np.ndarray, tz: str, sessions: tuple[int, ...]) -> tuple[pd.DataFrame, dict]:
    """原始合约 1min → ``schema.BAR``；返回 (bars, 剔除计数)。

    非正价格、OHLC 不自洽（如供应商零价占位）与不在交易日历内的分钟被剔除并计数，不做修补。
    """
    frame = raw.sort_values("ts", ignore_index=True)
    if frame["ts"].duplicated().any():
        raise ValueError(f"{frame['contract'].iloc[0]} 存在重复时间戳")
    o, h, l, c = (frame[k].to_numpy(dtype="float64") for k in PRICE)
    valid = (
        np.isfinite(o) & np.isfinite(h) & np.isfinite(l) & np.isfinite(c)
        & (l > 0) & (h >= l) & (o >= l) & (o <= h) & (c >= l) & (c <= h)
    )
    day = trading_dates(frame["ts"], calendar)
    dropped = {"invalid_price": int((~valid).sum()), "outside_calendar": int((valid & day.isna()).sum())}
    keep = valid & day.notna().to_numpy()
    frame = frame.loc[keep].reset_index(drop=True)
    day = day.loc[keep].reset_index(drop=True)

    start = frame["ts"].dt.tz_localize(tz)
    session = pd.Series(np.searchsorted(sessions, session_clock(frame["ts"]), side="right"), index=frame.index)
    new_session = day.ne(day.shift()) | session.ne(session.shift())
    out = pd.DataFrame(
        {
            "trading_day": day,
            "bar_start": start,
            "bar_end": start + pd.Timedelta(minutes=1),
            "session_no": new_session.astype("int64").groupby(day).cumsum().astype("int64"),
            "session_start": new_session.to_numpy(),
            **{k: frame[k].astype("float64") for k in [*PRICE, "volume", "amount", "open_interest"]},
            "contract": frame["contract"].astype(str),
        }
    )
    return conform(out, BAR), dropped


def session_clock(stamps: pd.Series) -> np.ndarray:
    """bar 起点在交易日内的钟点（分钟）；17:00 以后的夜盘记负，使同一交易日内钟点随时间递增。"""
    hour = stamps.dt.hour.to_numpy()
    clock = hour * 60 + stamps.dt.minute.to_numpy()
    return np.where(hour < NIGHT_FROM_HOUR, clock, clock - 1440)


def day_bounds(bars: pd.DataFrame) -> dict[pd.Timestamp, tuple[int, int]]:
    """交易日 → [起, 止) 行号；要求 ``bars`` 已按时间排序。"""
    days = bars["trading_day"].to_numpy()
    if not len(days):
        return {}
    cut = np.flatnonzero(days[1:] != days[:-1]) + 1
    starts = np.r_[0, cut]
    ends = np.r_[cut, len(days)]
    return {pd.Timestamp(days[s]): (int(s), int(e)) for s, e in zip(starts, ends, strict=True)}


def logical_points(o, h, l, c) -> tuple[np.ndarray, np.ndarray]:
    """每根 bar 的 4 个逻辑价格点 ``(n, 4)`` 与是否为阴线（决定 rank→字段映射）。"""
    o, h, l, c = (np.asarray(x, dtype="float64") for x in (o, h, l, c))
    down = o > c
    second = np.where(down, h, l)
    third = np.where(down, l, h)
    return np.column_stack([o, second, third, c]), down
