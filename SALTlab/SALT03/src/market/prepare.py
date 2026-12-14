"""一个品种的行情准备：从预热起点读到数据末日，得到部署合约、换月、研究路径、日级表与尺度。

只计算、不写文件；1min 研究路径只在内存里，Gap 与 Label 需要它。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.config import window

from .bars import day_bounds
from .clock import product_calendar
from .contracts import deploy, load_bars, mapping_table, roll_table
from .daily import daily_table
from .path import build_path
from .scale import daily_scales
from .source import instrument, main_schedule, session_starts


@dataclass
class Market:
    product_id: str
    name_cn: str
    window: dict
    calendar: np.ndarray
    sessions: tuple[int, ...]
    daily: pd.DataFrame
    rolls: pd.DataFrame
    segments: pd.DataFrame
    path: pd.DataFrame
    bars: dict[str, pd.DataFrame]
    dropped: dict[str, int]


def prepare_market(product_id: str, cfg: dict, data_root=None) -> Market:
    """读预热起点到数据末日的行情（时间划分见 ``core.window``）：主力映射、部署合约、换月、研究路径、日级表与尺度 q、atr。"""
    schedule = main_schedule(product_id, data_root)
    full = product_calendar(schedule)
    w = window(cfg, full)
    mapping = mapping_table(schedule, full, cfg)
    mapping = mapping[mapping["trading_day"].between(w["warm_start"], w["end"])].reset_index(drop=True)
    sessions = session_starts(product_id)
    bars, dropped = load_bars(mapping, full, cfg, sessions, data_root)
    deployment = deploy(mapping, bars, cfg)
    daily = daily_table(deployment, bars)
    rolls = roll_table(daily)
    path, segments = build_path(bars, deployment, rolls)
    daily = daily_scales(daily, cfg)
    bounds = {c: day_bounds(f) for c, f in bars.items()}
    daily["event_time"] = [
        bars[c]["bar_end"].iloc[bounds[c][d][1] - 1] if n > 0 else pd.NaT
        for c, d, n in zip(daily["contract"], daily["trading_day"], daily["bar_count"], strict=True)
    ]
    return Market(
        product_id=product_id, name_cn=instrument(product_id)["name_cn"], window=w,
        calendar=np.asarray(mapping["trading_day"], dtype="datetime64[D]"), sessions=sessions,
        daily=daily, rolls=rolls, segments=segments, path=path, bars=bars,
        dropped={k: sum(c[k] for c in dropped.values()) for k in ("invalid_price", "outside_calendar")},
    )
