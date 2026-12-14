"""平台分类（近 1 年）：主连 1min 里由日常交易形成的价格平台，涨跌停锁价不算平台。

一根 1min 是平台分钟，需同时满足：
1. 有真实成交（不是供应商补的零成交占位）；
2. 收盘价等于同一合约上一根有成交分钟的收盘价；
3. OHLC 最多两个价位；
4. 收盘价不在当日涨跌停价上（涨跌停价缺失的分钟保守地不算平台）；
5. high − low ≤ 1 tick（平台 ≤1 tick）或 ≤ 3 tick（平台 ≤3 tick），两组分别统计。

每个交易日算平台分钟占当天真实成交分钟的比例，再取窗口内各交易日的平均与中位数。
分类按平台 1 tick 的日平均：≥ 10% 为频繁平台型，≥ 1% 为中间型，其余为 Flow 型。
"""

from __future__ import annotations

import pandas as pd

from .data import CUTOFF, limits, main_minutes, window

CLASSES = ("频繁平台型", "中间型", "Flow 型")
TICKS = (1, 3)


def classify(daily_mean: float) -> str:
    if daily_mean >= 0.10:
        return CLASSES[0]
    return CLASSES[1] if daily_mean >= 0.01 else CLASSES[2]


def measure(spec: dict, end: str = CUTOFF) -> tuple[dict, pd.DataFrame]:
    """返回 (汇总, 逐交易日的平台占比)。"""
    start, end = window(end)
    tick = float(spec["contract"]["tick_size"])
    bars = main_minutes(spec["product_id"], start, end)
    bars = bars[bars["real"]].merge(limits(spec["product_id"]), on=["trading_day", "contract"], how="left").reset_index(drop=True)
    eps = tick * 1e-6
    unchanged = bars["contract"].eq(bars["contract"].shift()) & (bars["close"] - bars["close"].shift()).abs().le(eps)
    compressed = bars[["open", "high", "low", "close"]].nunique(axis=1).le(2)
    known = bars[["limit_up", "limit_down"]].notna().all(axis=1)
    at_limit = (bars["close"] - bars["limit_up"]).abs().le(eps) | (bars["close"] - bars["limit_down"]).abs().le(eps)
    base = unchanged & compressed & known & ~at_limit
    flat = pd.DataFrame({f"platform{k}": base & (bars["high"] - bars["low"]).le(k * tick + eps) for k in TICKS})
    days = flat.groupby(bars["trading_day"]).mean()
    summary = {"product_id": spec["product_id"], "name_cn": spec["name_cn"], "start": start, "end": end, "days": len(days), "minutes": len(bars)}
    for k in TICKS:
        summary |= {f"platform{k}_mean": float(days[f"platform{k}"].mean()), f"platform{k}_median": float(days[f"platform{k}"].median())}
    summary |= {"limit_pct": float(at_limit.mean()), "missing_limit": int((~known).sum()), "class": classify(summary["platform1_mean"])}
    return summary, days
