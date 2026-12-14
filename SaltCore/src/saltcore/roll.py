"""换月与回溯复权。

价格只读一个序列：salt-data 的主连 1min，主连每天标的合约就是当天的信号合约。
假设明天的主力今天已知，换月在今天收盘完成。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .clock import read_trading_bars, to_daily


def rolls(main_daily: pd.DataFrame) -> pd.DataFrame:
    """主连日线里合约变化的地方，每次换月一行：``roll_day, old_contract, new_contract``。"""
    d = main_daily.sort_values("trading_day", ignore_index=True)
    if d["trading_day"].duplicated().any():
        raise ValueError("主连同一交易日出现多个合约，数据需核查")
    contract = d["contract"].to_numpy()
    k = np.flatnonzero(contract[1:] != contract[:-1])
    return pd.DataFrame({
        "roll_day": d["trading_day"].to_numpy()[k],
        "old_contract": contract[k],
        "new_contract": contract[k + 1],
    })


def roll_closes(roll_table: pd.DataFrame, main_daily: pd.DataFrame, calendar: np.ndarray) -> pd.DataFrame:
    """补上每个换月日两张合约的收盘价与价差：``old_close, new_close, new_close_day, gap``。

    old_close 是主连在换月日的收盘；new_close 读新合约换月日当天的 1min，取最后一根的收盘。
    新合约在换月日没有成交（成交稀少的时期）时，取它在换月日之前最后一个有成交日的收盘（换月日已知的最新价格）；
    换月日及之前从未成交时没有可比的价格，价差记 0。``new_close_day`` 是 new_close 所在的交易日（价差记 0 时为空）。
    """
    out = roll_table.copy()
    close = main_daily.set_index("trading_day")["close"]
    out["old_close"] = close.reindex(out["roll_day"]).to_numpy()
    new_close, new_day = [], []
    for r in out.itertuples(index=False):
        day = pd.Timestamp(r.roll_day)
        daily = to_daily(read_trading_bars(calendar, day, day, contract=r.new_contract))
        if daily.empty:
            daily = to_daily(read_trading_bars(calendar, calendar[0], day, contract=r.new_contract))
        daily = daily[daily["trading_day"] <= day]
        new_close.append(float(daily["close"].iloc[-1]) if len(daily) else r.old_close)
        new_day.append(daily["trading_day"].iloc[-1] if len(daily) else pd.NaT)
    out["new_close"] = new_close
    out["new_close_day"] = new_day
    out["gap"] = out["new_close"] - out["old_close"]
    return out


def back_adjust(main_daily: pd.DataFrame, roll_table: pd.DataFrame) -> pd.DataFrame:
    """回溯复权的主连日线：每次换月把此前的全部历史按 gap 平移，最新一段保持真实价格。

    输出 ``trading_day, contract, open, high, low, close, offset``：OHLC 已是复权价，
    ``offset`` 是当天要平移的量（当天之后所有换月的 gap 之和）；复权价减 offset 就是当天合约的真实价格。
    """
    d = main_daily.sort_values("trading_day", ignore_index=True)[["trading_day", "contract", "open", "high", "low", "close"]]
    gap = roll_table.set_index("roll_day")["gap"].reindex(d["trading_day"]).fillna(0.0).to_numpy()
    offset = np.cumsum(gap[::-1])[::-1]
    out = d.copy()
    for k in ("open", "high", "low", "close"):
        out[k] = d[k].to_numpy() + offset
    out["offset"] = offset
    return out
