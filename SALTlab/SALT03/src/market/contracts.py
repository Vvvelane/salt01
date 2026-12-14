"""主力映射、实际部署合约与换月表。

部署规则：
1. ``mapped(D)``：主力合约时间表 ``最终代码``，按 ``available_lag_trading_days`` 取在 D-1 日终交付时
   已经可用的那一行。最终代码为空（REVIEW）时不切换，沿用上一部署合约（``carried``），不做数据前值填充。
2. 部署合约变化时新开一段（``segment_id``）。换月表由 SaltCore ``roll`` 生成：
   T = 旧合约最后一个有行情的交易日，价差 = 新合约在 T 的收盘 − 旧合约在 T 的收盘。新合约在 T 没有成交时取它在 T 之前
   最后一个有成交日的收盘（``ref_new_day`` 记这一天），T 及之前从未成交时价差记 0。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from saltcore import clock, roll

from core.schema import DEPLOYMENT, ROLLS, conform

from . import source
from .bars import day_bounds, normalize
from .clock import delivery_times


def mapping_table(schedule: pd.DataFrame, calendar: np.ndarray, cfg: dict) -> pd.DataFrame:
    """每个交易日可用于部署的主力映射。"""
    lag = cfg["market"]["contract_map"]["available_lag_trading_days"]
    table = schedule.set_index("trading_day").reindex(pd.DatetimeIndex(calendar))
    shifted = table.shift(lag)
    days = pd.Series(pd.DatetimeIndex(calendar))
    # 该行映射在 (源交易日 - 1 + lag) 的日终交付时可用；lag=0 即 D-1 交付时点
    available = delivery_times(days.shift(1), cfg)
    return pd.DataFrame(
        {
            "trading_day": days,
            "mapped_contract": shifted["contract"].to_numpy(),
            "mapping_status": shifted["status"].to_numpy(),
            "mapping_available_at": available.to_numpy(),
        }
    )


def load_bars(
    mapping: pd.DataFrame, calendar: np.ndarray, cfg: dict, sessions: tuple[int, ...], root=None
) -> tuple[dict[str, pd.DataFrame], dict[str, dict]]:
    """读取每张被映射合约的 1min：主力期，加上成为主力前一个交易日（新合约首日的 ret、TR 要用前一日收盘）。"""
    mapped = mapping.dropna(subset=["mapped_contract"])
    spans = {
        str(c): (rows["trading_day"].min(), rows["trading_day"].max())
        for c, rows in mapped.groupby("mapped_contract", sort=False)
    }
    return read_spans(spans, calendar, cfg, sessions, root=root)


def read_spans(
    spans: dict[str, tuple], calendar: np.ndarray, cfg: dict, sessions: tuple[int, ...], *, before: int = 1, after: int = 0, root=None
) -> tuple[dict[str, pd.DataFrame], dict[str, dict]]:
    """经 SaltCore 读取每张合约在 [首日 − before, 末日 + after] 个交易日内的 1min 并标准化。"""
    days = pd.DatetimeIndex(calendar)
    out, dropped = {}, {}
    for contract, (first_day, last_day) in spans.items():
        first, last = days.get_loc(pd.Timestamp(first_day)), days.get_loc(pd.Timestamp(last_day))
        start = days[max(0, first - before)].date()
        end = days[min(len(days) - 1, last + after)].date()
        raw = source.contract_bars(contract, start, end, root)
        out[contract], dropped[contract] = normalize(raw, calendar, cfg["market"]["timezone"], sessions)
    return out, dropped


def deploy(mapping: pd.DataFrame, bars: dict[str, pd.DataFrame], cfg: dict) -> pd.DataFrame:
    """逐交易日确定实际部署合约与段号。"""
    bounds = {c: day_bounds(f) for c, f in bars.items()}
    available = delivery_times(mapping["trading_day"], cfg)

    def count(contract, day):
        b = bounds.get(contract, {}).get(day)
        return 0 if b is None else b[1] - b[0]

    rows = []
    current, has_bars, segment = None, False, -1
    for item in mapping.itertuples(index=False):
        day, target = item.trading_day, item.mapped_contract
        status = "mapped"
        if pd.isna(target):
            target, status = current, "carried"
        if target is None:
            rows.append({"trading_day": day, "contract": None, "deploy_status": "unmapped", "segment_id": -1})
            continue
        if current is None or (target != current and not has_bars):
            # 尚无任何行情时不存在需要拼接的价格路径
            current, segment = target, 0
        elif target != current:
            current, segment = target, segment + 1
        n = count(current, day)
        first = bars[current]["bar_start"].iloc[bounds[current][day][0]] if n else pd.NaT
        rows.append({
            "trading_day": day, "contract": current, "deploy_status": status if n else "no_bars",
            "segment_id": segment, "bar_count": n, "first_bar_start": first,
        })
        has_bars = has_bars or n > 0

    deployment = mapping.merge(pd.DataFrame(rows), on="trading_day", how="left")
    deployment["bar_count"] = deployment["bar_count"].fillna(0).astype("int64")
    deployment["available_at"] = available.to_numpy()
    return conform(deployment, DEPLOYMENT)


def roll_table(daily: pd.DataFrame) -> pd.DataFrame:
    """换月表：SaltCore ``roll`` 的结果，加上新合约的段号与首个交易日；列名沿用 SALT03 已有产物。"""
    d = daily[daily["bar_count"] > 0].reset_index(drop=True)
    out = roll.roll_closes(roll.rolls(d), d, clock.read_calendar())
    k = d["trading_day"].searchsorted(out["roll_day"], side="right")
    out.insert(0, "roll_id", d["segment_id"].to_numpy()[k])
    out.insert(1, "effective_trading_day", d["trading_day"].to_numpy()[k])
    out = out.rename(columns={"roll_day": "reference_trading_day", "old_close": "ref_price_old",
                              "new_close": "ref_price_new", "new_close_day": "ref_new_day", "gap": "roll_gap"})
    return conform(out, ROLLS)
