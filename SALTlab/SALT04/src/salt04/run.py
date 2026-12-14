"""读数据一次、跑整组 N、写结果。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from saltcore import backtest as bt
from saltcore import clock, read_limits, roll, scan

from .nline import run_days

SALT04_ROOT = Path(__file__).resolve().parents[2]

CFG = {
    "n_grid": range(1, 31),                 # N=1–30（2026-11-27 起；之前是 1–20）
    "notional": 800_000,                    # X0：每次开新方向的目标货值（2026-11-28 起 80 万：24 个品种里取整偏差 q95 超过 15% 的只剩 CU；研究层只当单位）
    "orig_notional": 1_000_000,             # 原始策略（研究起点：26 个品种、每段 100 万）的 X0；只用于 orig 线路
    "n_stat": range(5, 21),                 # notebook 里跨 N 的统计量只用 N=5–20；N=1–4、21–30 只画在图上作参考
    "capital": 3_000_000,                   # 实际能投入的资金：所有账户图的本金（外部给定的硬约束）
    "trigger_ticks": 1,                     # 超过突破价几个 tick 才算触发
    "start": "2021-10-08",                  # 评价区间（交易日，两端包含）：26 个品种都是这 5 年
    "end": "2026-09-30",
    "warmup_days": 10,                      # 给最大的 N 预热之外再多读几个交易日
    "instruments": SALT04_ROOT / "trading_costs.json",
    "output": SALT04_ROOT / "output" / "table",
}


@dataclass
class ProductData:
    """一个品种一次读入、所有 N 共用的数据。"""

    product: str
    calendar: np.ndarray    # 官方交易日历
    days: pd.DatetimeIndex  # 评价区间的全部交易日
    points: dict            # 交易日 → (价格点, 点在 bar 内的序号, 所在 bar 的时间)，只含评价区间
    daily: pd.DataFrame     # 主连日线（真实价格），含预热
    rolls: pd.DataFrame     # 换月日、新旧合约、两张合约当天收盘与价差
    adjusted: pd.DataFrame  # 回溯复权的主连日线与每天的 offset，只用于算触发价
    closes: dict            # {交易日: {合约: 收盘价}}，盯市用
    params: dict            # 乘数、手续费、滑点、与 days 对齐的 tick
    limits: pd.DataFrame    # 交易日、合约、涨跌停价、是否估算；信号成交碰到同方向的板就推迟
    dropped_bars: int       # 读取区间内剔除的无效分钟数


def load(product: str, start=None, end=None, cfg: dict = CFG) -> ProductData:
    """起止均为交易日（两端包含），默认 ``cfg`` 的评价区间；主连读一次，再补各换月日新合约的 1min。"""
    calendar = clock.read_calendar()
    n_max = max(cfg["n_grid"])
    # 日盘分钟（8 点到 17 点之间）的日期就是它的交易日；夜盘分钟属于下一个交易日，可能只有半天，不能当终点
    last_day_bar = pd.Timestamp(scan(product=product, kind="main", freq="1min").one().query(
        "select max(ts) as last from bars where hour(ts) >= 8 and hour(ts) < 17")["last"].iloc[0])
    cal = calendar.astype("datetime64[D]")
    end_day = min(last_day_bar.normalize(), pd.Timestamp(cfg["end"] if end is None else end).normalize())
    k1 = int(np.searchsorted(cal, np.datetime64(end_day.date()), side="right")) - 1
    end_day = pd.Timestamp(calendar[k1])
    k0 = int(np.searchsorted(cal, np.datetime64(pd.Timestamp(cfg["start"] if start is None else start).date())))
    if k0 > k1:
        raise ValueError("评价区间内没有交易日")
    warm = pd.Timestamp(cal[max(k0 - (n_max + 1 + cfg["warmup_days"]), 0)])

    bars = clock.read_trading_bars(calendar, warm, end_day, product=product)
    daily = clock.to_daily(bars)
    rolls = roll.roll_closes(roll.rolls(daily), daily, calendar)
    adjusted = roll.back_adjust(daily, rolls)

    days = pd.DatetimeIndex(calendar[k0:k1 + 1])
    points = {d: v for d, v in clock.day_points(bars).items() if d in days}

    item = bt.load_instruments(cfg["instruments"])[product]
    closes = bt.close_table(daily, rolls)
    return ProductData(product, calendar, days, points, daily, rolls, adjusted, closes, bt.params(item, days),
                       _limit_table(product, daily, rolls, closes, days, calendar), bars.attrs["dropped"])


def _limit_table(product: str, daily: pd.DataFrame, rolls: pd.DataFrame, closes: dict, days,
                 calendar: np.ndarray) -> pd.DataFrame:
    """评价区间内用到的 (交易日, 合约) 的涨跌停价：主连当天的合约，加换月日的新合约。

    读 ``saltcore.read_limits``；没有这一行的，按最近一次已知的涨跌停比例（相对该合约自己前一交易日收盘）折成价格估算，
    ``estimated = True``。比例只用合约自己前一交易日收盘已知的行算，换月第一天的跳价不进比例。
    换月日的新合约在主连里没有前一交易日收盘，需要估算时读它自己前一交易日的 1min；读不到就不估算（限价为空）。
    """
    d = daily.sort_values("trading_day", ignore_index=True)
    prev_day = dict(zip(d["trading_day"], d["trading_day"].shift(1)))
    rows = pd.concat([
        d[["trading_day", "contract"]],
        rolls[["roll_day", "new_contract"]].set_axis(["trading_day", "contract"], axis=1),
    ]).drop_duplicates().sort_values(["trading_day", "contract"], ignore_index=True)
    rows["anchor"] = [closes.get(prev_day[day], {}).get(c, np.nan) for day, c in zip(rows["trading_day"], rows["contract"])]
    rows = rows.merge(read_limits(product), on=["trading_day", "contract"], how="left")
    ratio_up = (rows["limit_up"] / rows["anchor"] - 1).ffill().bfill().to_numpy()   # 最近已知的比例；开头缺时用之后第一个已知的
    ratio_dn = (1 - rows["limit_down"] / rows["anchor"]).ffill().bfill().to_numpy()
    missing = rows["limit_up"].isna() | rows["limit_down"].isna()
    for i in np.flatnonzero(missing & rows["anchor"].isna()):
        rows.loc[i, "anchor"] = _own_prev_close(calendar, rows.at[i, "trading_day"], rows.at[i, "contract"])
    rows["limit_up"] = rows["limit_up"].where(~missing, rows["anchor"] * (1 + ratio_up))
    rows["limit_down"] = rows["limit_down"].where(~missing, rows["anchor"] * (1 - ratio_dn))
    rows["estimated"] = missing
    return rows[rows["trading_day"].isin(days)][["trading_day", "contract", "limit_up", "limit_down", "estimated"]]


def _own_prev_close(calendar: np.ndarray, day, contract: str) -> float:
    """``contract`` 自己在 ``day`` 前一个交易日最后一根 1min 的收盘；没有就是 NaN。"""
    k = int(np.searchsorted(calendar, np.datetime64(pd.Timestamp(day)))) - 1
    if k < 0:
        return np.nan
    prev = pd.Timestamp(calendar[k])
    bars = clock.read_trading_bars(calendar, prev, prev, contract=contract)
    return float(bars["close"].iloc[-1]) if len(bars) else np.nan


def _flag_limits(fills: pd.DataFrame, limits: pd.DataFrame) -> pd.DataFrame:
    """给每笔成交加一列标注 ``limit_estimated``：这一天、这张合约判断涨跌停用的限价是估算的。"""
    j = fills.merge(limits, on=["trading_day", "contract"], how="left", validate="many_to_one")
    out = fills.copy()
    out["limit_estimated"] = j["estimated"].eq(True).to_numpy()
    return out


def backtest(data: ProductData, n: int, cfg: dict = CFG) -> dict:
    """某个 N 的三张原始表：成交 fills、交易 trades（一开一平）、逐日盯市 daily。不算任何指标。"""
    fills = _flag_limits(run_days(data, n, cfg), data.limits)
    return {
        "fills": fills,
        "trades": bt.round_trips(fills, data.params["multiplier"]),
        "daily": bt.daily_pnl(fills, data.closes, data.params["multiplier"], data.days),
    }


def stack(runs: dict[int, dict], product: str) -> dict[str, pd.DataFrame]:
    """各 N 的 fills、trades、daily 各拼成一张，带 product、n 列。"""
    return {name: pd.concat([r[name].assign(product=product, n=n) for n, r in runs.items()], ignore_index=True)
            for name in ("fills", "trades", "daily")}


def save_outputs(tables: dict[str, pd.DataFrame], product: str, cfg: dict = CFG) -> None:
    """每张表写成 output/table/<品种>/<表名>.csv。"""
    folder = Path(cfg["output"]) / product
    folder.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(folder / f"{name}.csv", index=False)
