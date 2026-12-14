"""仓位：每个持仓段开多少手。信号（``run_days`` 的成交）不变，只按持仓段换手数。

``run_days`` 只在开仓时用一次手数，触发、涨跌停推迟、换月都不看手数；手续费和成交价里的滑点都和手数成正比。
所以同一份成交按持仓段换手数后再逐日盯市，和用新手数重跑回测完全一样，各条线路都从同一份成交换算出来。

    单手货值  L = 开仓参考价 × 乘数
    理想手数  q* = X0 ÷ L（不取整）
    现实手数  max(1, 四舍五入(q*))，四舍五入 = floor(x + 0.5)；至少 1 手是做不到更少，不是选择
    波动倍数  f = clip(1 ÷ m, 0.5, 2)，m = 开仓前一交易日收盘的 ATR ÷ 常态（算不出 m 时 f = 1）        ← 仓位·时序1
    截面权重  w = (1 ÷ 常态) ÷ 截面品种 (1 ÷ 常态) 的平均，取开仓前一交易日（算不出时 w = 1）         ← 仓位·截面1

截面权重只在 ``CS_UNIVERSE``（全部品种去掉 ``CS_EXCLUDE``）上归一，平均 = 1，所以总货值和等货值相同；被排除的品种也照算 w
（相对同一个平均），只是不参与归一。w 和当前持仓无关：每个品种在自己开仓那天用当天的 w，持仓期间不变。

ATR 是真实波幅 ÷ 昨收，取最近 100 个交易日、λ = 0.94 的指数加权平均；常态是过去一个日历年里 ATR 的中位数
（至少 200 个值），不够一年时用到当天为止的全部已有历史（至少 20 个值）。只用当天及以前的价格。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from saltcore import clock, roll

LAM, WIN, MIN_NORMAL, MIN_FALLBACK = 0.94, 100, 200, 20
C, LOW, HIGH = 1.0, 0.5, 2.0
VOL_YEARS = 2                     # 波动往前读的年数：100 日 EWMA + 一年里至少 200 个 ATR，约 300 个交易日才完整
CS_EXCLUDE = ("CFFEX.IC", "CFFEX.T")  # 截面1 的归一不含：一手大于 X0、执行不了理想；T 的常态波动太小，w 约 9.6（2026-11-28 定）


def round_lots(q) -> np.ndarray:
    """四舍五入、至少 1 手（0.5 进位）。"""
    return np.maximum(1.0, np.floor(np.asarray(q, dtype="float64") + 0.5))


def volscale(m, c: float = C, low: float = LOW, high: float = HIGH) -> np.ndarray:
    """波动倍数 f = clip(m^(−c), low, high)；m 缺失时 f = 1。"""
    m = np.asarray(m, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        f = np.clip(np.power(m, -c), low, high)
    return np.where(np.isfinite(m) & (m > 0), f, 1.0)


def _ewma(x: pd.Series) -> pd.Series:
    """最近 WIN 个交易日的有限窗指数加权平均（权重归一，w[0] 给当天）；窗口里有缺值就记 NaN。"""
    w = LAM ** np.arange(WIN)
    w = w / w.sum()
    a = x.to_numpy(dtype=float)
    out = np.full(len(a), np.nan)
    for i in range(WIN - 1, len(a)):
        s = a[i - WIN + 1:i + 1][::-1]
        if np.isfinite(s).all():
            out[i] = s @ w
    return pd.Series(out, index=x.index)


def vol_table(product: str, start, end, calendar=None) -> pd.DataFrame:
    """每个交易日的 ``atr``、``normal``、``m`` 和 ``short_history``（常态用了「全部已有历史」）。从 ``start`` 前 VOL_YEARS 年读起。"""
    calendar = clock.read_calendar() if calendar is None else calendar
    bars = clock.read_trading_bars(calendar, pd.Timestamp(start) - pd.DateOffset(years=VOL_YEARS), pd.Timestamp(end),
                                   product=product)
    daily = clock.to_daily(bars)
    adj = roll.back_adjust(daily, roll.roll_closes(roll.rolls(daily), daily, calendar))
    adj = adj.sort_values("trading_day").set_index("trading_day")
    prev = adj["close"].shift(1) - adj["offset"]                       # 昨收，按今天合约的价位
    tr = (np.maximum(adj["high"], adj["close"].shift(1)) - np.minimum(adj["low"], adj["close"].shift(1))) / prev
    atr = _ewma(tr)
    normal = atr.rolling("365D", min_periods=MIN_NORMAL).median()
    fallback = atr.expanding(min_periods=MIN_FALLBACK).median()
    t = pd.DataFrame({"atr": atr, "normal": normal.fillna(fallback)}, index=adj.index)
    t["short_history"] = normal.isna() & fallback.notna()
    t["m"] = t["atr"] / t["normal"]
    return t


def normals(products, start, end, calendar=None) -> pd.DataFrame:
    """各品种每个交易日的常态（``vol_table`` 的 normal），每列一个品种。"""
    calendar = clock.read_calendar() if calendar is None else calendar
    return pd.DataFrame({p: vol_table(p, start, end, calendar)["normal"] for p in products})


def cross_weights(normal: pd.DataFrame, exclude=CS_EXCLUDE) -> pd.DataFrame:
    """截面权重 w = (1 ÷ 常态) ÷ 截面品种 (1 ÷ 常态) 的平均（每天一行、每列一个品种）；被排除的品种照算，不参与平均。"""
    inv = 1 / normal
    universe = [c for c in normal.columns if c not in exclude]
    return inv.div(inv[universe].mean(axis=1), axis=0)


def segments(fills: pd.DataFrame, multiplier: float, vol: pd.DataFrame | None = None, weight: pd.Series | None = None) -> pd.DataFrame:
    """每个持仓段一行：开仓那笔成交的交易日、时间、方向、参考价、成交类型、手数 ``lots``（run_days 的理想手数），单手货值 ``L``，平仓日；
    给了 ``vol`` 时再加开仓前一交易日的 ``m`` 和 ``f``，再给了 ``weight``（这个品种每天的截面权重）时加开仓前一交易日的 ``w``。
    反手时平旧仓那笔属于旧段，每段第一笔才是开仓。"""
    g = fills.groupby("segment_id", sort=True)
    first = g.first()
    seg = pd.DataFrame({
        "entry_day": first["trading_day"], "entry_ts": first["ts"], "side": first["side"], "entry_ref_price": first["ref_price"],
        "entry_fill_type": first["fill_type"] if "fill_type" in first else "normal", "lots": first["lots"],
        "exit_day": g["trading_day"].last(),
    })
    if (g["lots"].nunique() != 1).any():
        raise ValueError("同一持仓段内手数不一致")
    seg["L"] = seg["entry_ref_price"] * multiplier
    if vol is not None:
        k = vol.index.get_indexer(pd.DatetimeIndex(seg["entry_day"]))
        if (k <= 0).any():
            raise ValueError("开仓日之前没有波动数据")
        seg["m"] = vol["m"].to_numpy()[k - 1]                           # 开仓前一交易日收盘
        seg["short_history"] = vol["short_history"].to_numpy()[k - 1]
        seg["f"] = volscale(seg["m"])
        if weight is not None:
            w = weight.reindex(vol.index).to_numpy()[k - 1]
            seg["w"] = np.where(np.isfinite(w) & (w > 0), w, 1.0)
    return seg.reset_index()


def scale_fills(fills: pd.DataFrame, lots: pd.Series) -> pd.DataFrame:
    """按持仓段换手数：``lots`` 以 segment_id 为索引；手续费按新旧手数之比缩放（手续费和手数成正比）。"""
    new = fills["segment_id"].map(lots)
    if new.isna().any():
        raise ValueError("有持仓段没有给手数")
    out = fills.copy()
    out["fee"] = fills["fee"] * (new / fills["lots"]).to_numpy()
    out["lots"] = new.to_numpy(dtype="float64")
    return out
