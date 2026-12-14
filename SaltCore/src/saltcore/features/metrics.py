"""在 K 线形态列之上的换算指标：按 tick / 乘数换算，以及按保证金归一。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .candle import add_candle

TICK_METRICS = ["R_tick", "R_money", "E", "G_tick", "G_money"]
MARGIN_METRICS = ["Range", "Gap"]


def add_tick_metrics(frame: pd.DataFrame, *, tick: float, multiplier: float) -> pd.DataFrame:
    """追加 ``TICK_METRICS``（缺 K 线形态列时先 ``add_candle``）。

    - R_tick = R / tick，R_money = R × multiplier（元/手）
    - E = |B| / R；R = 0（一字线）时无定义，为 NaN
    - G_tick = G / tick，G_money = G × multiplier（元/手）
    """
    out = frame if "gap" in frame.columns else add_candle(frame)
    rng = out["range"].to_numpy(dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        efficiency = np.where(rng > 0, out["body"].to_numpy(dtype="float64") / rng, np.nan)
    # 价格是 tick 的整数倍，tick 数与金额取 6 位小数去掉浮点噪声（否则 800 可能变成 799.9999999）
    return out.assign(
        R_tick=(out["range"] / tick).round(6),
        R_money=(out["range"] * multiplier).round(6),
        E=efficiency,
        G_tick=(out["gap"] / tick).round(6),
        G_money=(out["gap"] * multiplier).round(6),
    )


def add_margin_metrics(frame: pd.DataFrame, *, margin_rate: float) -> pd.DataFrame:
    """追加 ``MARGIN_METRICS``：价格变动占所需保证金的比例（缺 K 线形态列时先 ``add_candle``）。

    - Range = (H - L) / (L × margin_rate)
    - Gap = (O - C_prev) / (C_prev × margin_rate)；C_prev = O - gap，gap 为 NaN（换月、连续分钟）时 Gap 也为 NaN
    """
    if not margin_rate > 0:
        raise ValueError(f"margin_rate 必须为正：{margin_rate!r}")
    out = frame if "gap" in frame.columns else add_candle(frame)
    prev_close = out["open"] - out["gap"]
    return out.assign(
        Range=out["range"] / (out["low"] * margin_rate),
        Gap=out["gap"] / (prev_close * margin_rate),
    )
