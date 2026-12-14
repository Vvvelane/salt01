"""分段连续价格路径与三种价格视图。

研究路径由各部署合约的原始 1min 按交易日拼成：换月日 T 全天属于旧合约 X，下一个交易日起属于新合约 Y。
不物化全历史 Back-Adjusted 表。

每段记录累计换月价差 ``cum_gap``。以段 a 为锚的价格坐标：

    adj_t = raw_t + cum_gap[a] - cum_gap[k(t)]

- SUM 状态平移 C^Y = C^X + G_r：当前段为锚；
- Feature Backward Alignment P^X + G_r：锚 = 冻结计划合约所在段；
- Label Forward Alignment P^Y - G_r：锚 = 入场合约所在段。
合成价格只用于价格点变化与路径判断，不是可挂单的真实价格。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.schema import PATH, SEGMENTS, conform

from .bars import day_bounds


def build_path(
    bars: dict[str, pd.DataFrame], deployment: pd.DataFrame, rolls: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    bounds = {c: day_bounds(f) for c, f in bars.items()}
    pieces = []
    for day in deployment[deployment["bar_count"] > 0].itertuples(index=False):
        s, e = bounds[day.contract][day.trading_day]
        pieces.append(bars[day.contract].iloc[s:e].assign(segment_id=day.segment_id))

    path = pd.concat(pieces, ignore_index=True)
    if not path["bar_start"].is_monotonic_increasing or path["bar_start"].duplicated().any():
        raise ValueError("研究路径的 bar_start 必须严格递增")
    path.insert(0, "bar_index", np.arange(len(path), dtype="int64"))

    gaps = rolls.set_index("roll_id")["roll_gap"]
    seg = path.groupby("segment_id", sort=True).agg(
        contract=("contract", "first"),
        first_bar_index=("bar_index", "min"),
        last_bar_index=("bar_index", "max"),
        start_trading_day=("trading_day", "min"),
        end_trading_day=("trading_day", "max"),
    ).reset_index()
    # 首段为 0，之后逐段累加该段换月的价差
    seg["cum_gap"] = np.r_[0.0, seg["segment_id"].iloc[1:].map(gaps).to_numpy(dtype="float64")].cumsum()
    path = path.merge(seg[["segment_id", "cum_gap"]], on="segment_id", how="left")
    return conform(path, PATH), conform(seg, SEGMENTS)


def segment_offsets(segments: pd.DataFrame, anchor: int) -> pd.Series:
    """各段相对锚段 ``anchor`` 的价格偏移。"""
    seg = segments.set_index("segment_id")
    return seg.loc[anchor, "cum_gap"] - seg["cum_gap"]


def offset_array(segments: pd.DataFrame, anchor: int) -> np.ndarray:
    """``segment_id`` → 偏移的查表数组（``segment_id`` 从 0 连续编号）。"""
    offsets = segment_offsets(segments, anchor)
    table = np.full(int(segments["segment_id"].max()) + 1, np.nan)
    table[offsets.index.to_numpy()] = offsets.to_numpy()
    return table
