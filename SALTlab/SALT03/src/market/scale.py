"""尺度：由同合约日收益与相对 True Range 构造。

- ``q``   = Q^STD_D = EWMStd_span(r_D)；
- ``atr`` = Q^ATR_D = EWMA_span(TR_rel_D)：一天之内价格实际走过的宽度（含开盘跳空）。

r_D = C_D / C_{D-1} − 1、TR_rel_D = TR_D / C_{D-1}，C 都是当日部署合约 c_D 自身的收盘（``market.daily``），换月价差不进入。
跳过缺失观测（``ignore_na``），至少 ``min_periods`` 个有效观测；D 日的值在 D 日数据交付（``available_at``）后可用。
D 日观测缺失时不更新，D 日可用的就是此前最新的值（向前沿用，不伪造观测）。

五年滚动中位数（``trailing_median``）是一个共用的操作：每个交易日 D 取 (D − 5 年, D] 内已有观测的中位数，
不足五年用已有历史，逐日更新。只往前看，Hold-out 的事件按同一规则；五年中位数逐日变化很慢，可以当作固定尺度。用在两处：

- Q_D = ``q`` 日值的五年滚动中位数（``fixed_q``）：ES1 Fixed 的 H = k_E · Q_D · P_base；
- G_D = 首开盘跳空 |O − C| / C 的五年滚动中位数（``gap.first_open``）：R_gap = |O − C| / (C · G_D)。

当前用法：ES1 Dynamic ATR 与 Label（L1 Dynamic ATR）用 ``atr``；``q`` 只用于 Q_D。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRAILING_YEARS = 5


def daily_scales(daily: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """``daily`` 加两列 ``q``、``atr``：D 日交付后可用的最新值（未预热时为空）。"""
    span, min_periods = cfg["scale"]["span"], cfg["scale"]["min_periods"]
    out = daily.copy()
    ewm = dict(span=span, min_periods=min_periods, adjust=True, ignore_na=True)
    out["q"] = out["ret"].dropna().ewm(**ewm).std().reindex(out.index).ffill()
    out["atr"] = out["tr_rel"].dropna().ewm(**ewm).mean().reindex(out.index).ffill()
    return out


def trailing_median(obs_day, obs_value, at_day, years: int = TRAILING_YEARS) -> np.ndarray:
    """五年滚动中位数：每个 ``at_day`` = D，观测日在 (D − years 年, D] 内的有效观测值的中位数。

    历史不足 ``years`` 年就用已有历史，满了以后滚动；没有观测为 NaN。Q_D（``fixed_q``）与 G_D（``gap.first_open``）共用。
    """
    obs = pd.DataFrame({"d": pd.to_datetime(pd.Series(obs_day)).to_numpy(), "v": np.asarray(obs_value, dtype="float64")})
    obs = obs[np.isfinite(obs["v"]) & obs["d"].notna()].sort_values("d")
    d = obs["d"].to_numpy(dtype="datetime64[ns]")
    v = obs["v"].to_numpy()
    at = pd.to_datetime(pd.Series(at_day)).reset_index(drop=True)
    out = np.full(len(at), np.nan)
    for i, t in enumerate(at):
        if pd.isna(t):
            continue
        hi = np.searchsorted(d, np.datetime64(t, "ns"), side="right")
        lo = np.searchsorted(d, np.datetime64(t - pd.DateOffset(years=years), "ns"), side="right")
        if hi > lo:
            out[i] = np.median(v[lo:hi])
    return out


def fixed_q(daily: pd.DataFrame) -> pd.Series:
    """Q_D（index = trading_day）：``q`` 日值的五年滚动中位数。ES1 Fixed 新 Cycle 领取起点当天的 Q_D，周期内不变。"""
    days = daily["trading_day"]
    return pd.Series(trailing_median(days, daily["q"], days), index=pd.DatetimeIndex(days))
