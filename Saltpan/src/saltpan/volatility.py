"""波动与资金效率（近 1 年）：每个交易日取当天主连 1min 里成交量最大的那张合约（与 ``activity`` 的日内振幅同一口径），只用有成交的 1min。

- 日振幅（tick）=（最高 − 最低）/ tick；
- 前收盘 = 同一合约前一交易日的收盘价（逐合约日线）；该合约前一交易日没有成交时为空，当天不参与下面三项的统计；
- 价格振幅 = 日振幅 × tick / 前收盘；
- 跳空振幅 = |开盘 − 前收盘| / 前收盘，开盘取当天第一根有成交 1min 的开盘价（有夜盘时就是夜盘开盘）；
- 保证金率 = 该合约当天的交易所投机保证金率（每日结算参数；中金所按百分数记录，换成小数），不含期货公司加收。
  结算参数在部分交易所部分日期没有数据；保证金率不会经常变，所以缺数据的交易日按已有的值回填：
  先用前一个已知值向后填，开头没有已知值的日子再用第一个已知值向前填；
- 振幅/保证金 = 价格振幅 / 保证金率（每个交易日各自算，再统计）：普通一天的最高最低之差，相当于一手保证金的多少。

汇总：日振幅（tick）取日中位数与日平均；价格振幅、跳空振幅、振幅/保证金都是先按交易日算出，再取日中位数、日平均与 90% 分位；
保证金率取日平均（回填之后），每个交易日权重相同，即按这一年里各档保证金率生效的天数占比加权。
"""

from __future__ import annotations

import pandas as pd

from .activity import calendar
from .data import CUTOFF, contract_daily, main_minutes, settlement, window

STATS = ("range_pct", "gap_pct", "range_margin")


def daily(spec: dict, end: str = CUTOFF) -> pd.DataFrame:
    """逐交易日：合约、日振幅（tick）、价格振幅、跳空振幅、保证金率、振幅/保证金。"""
    start, end = window(end)
    product_id, tick = spec["product_id"], float(spec["contract"]["tick_size"])
    bars = main_minutes(product_id, start, end)
    per = (bars[bars["real"]].groupby(["trading_day", "contract"])
           .agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), volume=("volume", "sum")).reset_index())
    top = per.sort_values("volume").groupby("trading_day").tail(1)
    days = calendar(product_id, end)
    top = top.assign(prev_day=top["trading_day"].map(pd.Series(days[:-1], index=days[1:])))
    closes = contract_daily(product_id)[["contract", "trading_day", "close"]]
    closes = closes.assign(trading_day=pd.to_datetime(closes["trading_day"])).rename(columns={"trading_day": "prev_day", "close": "prev_close"})
    top = top.merge(closes, on=["contract", "prev_day"], how="left").merge(
        settlement(product_id)[["trading_day", "contract", "margin_rate"]], on=["trading_day", "contract"], how="left")
    prev = top["prev_close"].where(top["prev_close"] > 0)
    out = pd.DataFrame({
        "trading_day": top["trading_day"], "contract": top["contract"], "range_tick": (top["high"] - top["low"]) / tick,
        "range_pct": (top["high"] - top["low"]) / prev, "gap_pct": (top["open"] - prev).abs() / prev,
        "margin_rate": top["margin_rate"] / (100 if spec["exchange"] == "CFFEX" else 1),
    })
    out = out.sort_values("trading_day").set_index("trading_day")
    out = out.assign(margin_known=out["margin_rate"].notna(), margin_rate=out["margin_rate"].ffill().bfill())
    return out.assign(range_margin=out["range_pct"] / out["margin_rate"])


def measure(spec: dict, end: str = CUTOFF) -> dict:
    """近 1 年的汇总（见模块说明）。"""
    days = daily(spec, end)
    out = {"product_id": spec["product_id"], "name_cn": spec["name_cn"], "days": len(days),
           "range_tick_median": float(days["range_tick"].median()), "range_tick_mean": float(days["range_tick"].mean()), "margin_rate_mean": float(days["margin_rate"].mean()),
           "margin_rate_min": float(days["margin_rate"].min()), "margin_rate_max": float(days["margin_rate"].max()),
           "margin_days": int(days["margin_known"].sum())}
    for col in STATS:
        values = days[col].dropna()
        out |= {f"{col}_median": float(values.median()), f"{col}_mean": float(values.mean()), f"{col}_p90": float(values.quantile(0.9)),
                f"{col}_days": len(values)}
    return out
