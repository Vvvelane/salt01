"""执行与记账的通用部分：与策略无关，只处理参数、价格、费用、盯市和指标。

策略产生成交记录 ``fills``，交给这里记账：

    trading_day, ts, contract, side(+1 买 / -1 卖), lots, ref_price, price, fee, reason, segment_id

品种参数来自 ``SALTlab/SALT04/trading_costs.json``：每个数值字段是 ``[[值, 生效日], ...]``，缺失为 null。
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

TRADE_COLUMNS = [
    "trade_id", "segment_id", "contract", "direction", "quantity",
    "entry_day", "entry_time", "entry_ref_price", "entry_price", "entry_reason",
    "exit_day", "exit_time", "exit_ref_price", "exit_price", "exit_reason",
    "gross_pnl", "slippage", "fee", "net_pnl",
]
DAILY_COLUMNS = ["trading_day", "pnl", "fee", "slippage", "position", "exposure"]


def load_instruments(path: str | Path) -> dict[str, dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def value_on(pairs: list, days) -> np.ndarray:
    """``[[值, 生效日], ...]`` 在每一天生效的值：生效日不晚于当天的最后一项；早于第一项或为 null 时是 nan。"""
    days = pd.DatetimeIndex(pd.to_datetime(list(days)))
    out = np.full(len(days), np.nan)
    for value, start in sorted(pairs, key=lambda p: p[1]):
        out[days >= pd.Timestamp(start)] = np.nan if value is None else value
    return out


def latest(pairs: list) -> float:
    """最新一个非空的值。"""
    values = [v for v, _ in sorted(pairs, key=lambda p: p[1]) if v is not None]
    if not values:
        raise ValueError("没有可用的数值")
    return float(values[-1])


def params(item: dict, days) -> dict:
    """一个品种在评价区间 ``days`` 内用的参数。

    乘数必须只有一个值；手续费、滑点用最新一个值（实盘平均）；tick 按日期取，返回与 ``days`` 对齐的数组。
    """
    multiplier = np.unique(value_on(item["multiplier"], days))
    if len(multiplier) != 1 or np.isnan(multiplier[0]):
        raise ValueError(f"乘数在评价区间内不是唯一值：{multiplier}")
    ticks = value_on(item["tick"], days)
    if np.isnan(ticks).any():
        raise ValueError("tick 在评价区间内有缺失")
    return {
        "multiplier": float(multiplier[0]),
        "fee_rate": latest(item["fee_rate"]),
        "slippage_ticks": latest(item["slippage_ticks"]),
        "ticks": ticks,
    }


def lots_for_notional(notional: float, price: float, multiplier: float) -> int:
    """货值向上取整的手数，至少 1 手。"""
    if not (notional > 0 and price > 0 and multiplier > 0):
        raise ValueError("notional、price、multiplier 必须为正")
    return max(1, math.ceil(round(notional / (price * multiplier), 9)))


def fill_price(ref_price: float, side: int, slippage_ticks: float, tick: float) -> float:
    """成交价 = 参考价向不利方向偏移 ``滑点 tick 数 × tick``（买加卖减）。"""
    return ref_price + side * slippage_ticks * tick


def fee(price: float, lots: int, multiplier: float, fee_rate: float) -> float:
    """单边手续费 = 成交价 × 手数 × 乘数 × 费率。"""
    return price * lots * multiplier * fee_rate


def close_table(main_daily: pd.DataFrame, roll_table: pd.DataFrame) -> dict:
    """``{交易日: {合约: 收盘价}}``：主连每天的收盘，加上换月日新合约的收盘。"""
    table: dict = {}
    for r in main_daily.itertuples(index=False):
        table.setdefault(pd.Timestamp(r.trading_day), {})[r.contract] = float(r.close)
    for r in roll_table.itertuples(index=False):
        table[pd.Timestamp(r.roll_day)][r.new_contract] = float(r.new_close)
    return table


def daily_pnl(fills: pd.DataFrame, closes: dict, multiplier: float, days) -> pd.DataFrame:
    """逐交易日盯市，``days`` 内每天一行：``trading_day, pnl, fee, slippage, position, exposure``。

        pnl_D = Σ昨日持仓 × (收盘_D − 收盘_{D-1}) × 乘数 + Σ当天成交 方向 × 手数 × (收盘_D − 成交价) × 乘数 − 当天手续费

    pnl 已扣手续费和滑点（成交价里含滑点）；``fee``、``slippage`` 是当天两项成本的金额，只用于拆分。
    ``position`` 是收盘持仓手数（正多负空），``exposure`` 是收盘持仓的名义货值（带方向）。
    没有收盘价的日子（合约当天没有 1min）不盯市，价差在下一个有收盘价的日子一并计入；敞口用最近的收盘价。
    """
    by_day = {d: g for d, g in fills.groupby("trading_day")} if len(fills) else {}
    held: dict[str, int] = {}
    prev: dict[str, float] = {}
    rows = []
    for day in pd.DatetimeIndex(days):
        today = closes.get(day, {})
        pnl = sum(
            q * (today[c] - prev[c]) * multiplier for c, q in held.items() if q and c in today and c in prev
        )
        day_fee = day_slip = 0.0
        for f in by_day[day].itertuples(index=False) if day in by_day else ():
            if f.contract not in today:
                raise ValueError(f"{f.contract} 在 {day:%Y-%m-%d} 有成交但没有收盘价")
            pnl += f.side * f.lots * (today[f.contract] - f.price) * multiplier - f.fee
            day_fee += f.fee
            day_slip += abs(f.price - f.ref_price) * f.lots * multiplier
            held[f.contract] = held.get(f.contract, 0) + f.side * f.lots
        prev.update(today)
        exposure = sum(q * prev[c] * multiplier for c, q in held.items() if q and c in prev)
        rows.append((day, pnl, day_fee, day_slip, sum(held.values()), exposure))
    return pd.DataFrame(rows, columns=DAILY_COLUMNS)


def round_trips(fills: pd.DataFrame, multiplier: float) -> pd.DataFrame:
    """交易表：一行一笔交易，一开一平，一个盈亏；这是原始记录，不合并。

    ``direction`` 正多负空，``quantity`` 手数；``*_day`` 是交易日，``*_time`` 是成交那根 1min 的时间；
    ``*_ref_price`` 是不含滑点的参考价（触发价、跳空时的开盘价、换月或收尾时的收盘价），``*_price`` 是含滑点的成交价。
    ``gross_pnl`` 按参考价算，``net_pnl = gross_pnl − slippage − fee``。

    被换月剪断的标注：``exit_reason == "roll"``（这一行在换月时被切断），``entry_reason == "roll"``（这一行是换月接上的）。
    同一持仓阶段的各行 ``segment_id`` 相同；需要按阶段看时，在统计或展示时按 ``segment_id`` 合并。
    """
    open_: dict[str, object] = {}
    rows = []
    for f in fills.itertuples(index=False):
        o = open_.pop(f.contract, None)
        if o is None:
            open_[f.contract] = f
            continue
        if o.side == f.side or o.lots != f.lots:
            raise ValueError(f"{f.contract} 的成交无法配成一开一平：{o} / {f}")
        gross = o.side * (f.ref_price - o.ref_price) * o.lots * multiplier
        slippage = (abs(o.price - o.ref_price) + abs(f.price - f.ref_price)) * o.lots * multiplier
        rows.append({
            "segment_id": o.segment_id, "contract": f.contract, "direction": o.side, "quantity": o.lots,
            "entry_day": o.trading_day, "entry_time": o.ts, "entry_ref_price": o.ref_price, "entry_price": o.price,
            "entry_reason": o.reason,
            "exit_day": f.trading_day, "exit_time": f.ts, "exit_ref_price": f.ref_price, "exit_price": f.price,
            "exit_reason": f.reason,
            "gross_pnl": gross, "slippage": slippage, "fee": o.fee + f.fee, "net_pnl": gross - slippage - o.fee - f.fee,
        })
    if open_:
        raise ValueError(f"有未平仓的成交：{list(open_)}")
    out = pd.DataFrame(rows, columns=TRADE_COLUMNS[1:])
    out.insert(0, "trade_id", np.arange(1, len(out) + 1))
    return out


def metrics(pnl: pd.Series, capital: float, days_per_year: float) -> dict:
    """一条逐日盈亏序列（按交易日排好）在本金 ``capital`` 下的指标，不复利：仓位不随净值变，收益也不滚入本金。

        r_t           = pnl_t / capital
        sharpe        = mean(r) / std(r, ddof=1) × √days_per_year
        annual_return = Σ pnl / capital / 年数，年数 = 天数 / days_per_year
        max_drawdown  = max(1 − E_t / 截至 t 的最高净值)，E_t = capital + 截至 t 的累计 pnl
    净值跌破 0 时回撤超过 100%。不减无风险利率：按名义货值算的期货盈亏本身就是超额收益。
    """
    p = np.asarray(pnl, dtype="float64")
    r = p / capital
    equity = capital + np.cumsum(p)
    std = r.std(ddof=1) if len(r) > 1 else np.nan
    peak = np.maximum.accumulate(np.r_[capital, equity])[1:]
    years = len(p) / days_per_year
    return {
        "sharpe": r.mean() / std * math.sqrt(days_per_year) if std and std > 0 else np.nan,
        "annual_return": p.sum() / capital / years if len(p) else np.nan,
        "max_drawdown": float((1 - equity / peak).max()) if len(p) else np.nan,
        "final_equity": float(equity[-1]) if len(p) else capital,
    }
