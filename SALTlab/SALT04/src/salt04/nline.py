"""N 根线盘中法：每天开盘前定好触发价，再在 1min 逻辑价格点上逐点扫描触发与换月。

只有这部分是本项目专用的；交易日、日线合成、换月、记账、指标都在 SaltCore（clock / roll / backtest）。
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from saltcore import backtest as bt

FILL_COLUMNS = ["trading_day", "ts", "contract", "side", "lots", "ref_price", "price", "fee", "reason", "segment_id",
                "fill_type"]
SESSION_GAP = np.timedelta64(3, "h")    # 距前一根 1min 超过 3 小时算开盘（夜盘开盘、夜盘之后的日盘开盘）；午休、小休不算


def levels(adjusted: pd.DataFrame, n: int) -> pd.DataFrame:
    """每个交易日开盘前已知的突破价与类型，已换回当天合约的真实价格。

    ``adjusted`` 是 ``saltcore.roll.back_adjust`` 的结果。在复权价上算，再减当天的 offset：
        a = 前 N 根最高价，c = 前 N+1 根第二高的最高价，b = 前 N+1 根实体上沿
        up = min(a, max(b, c))，类型 A（= a）、C（= c）、B（其余）
        做空对称：最低、第二低、实体下沿，max / min 互换
    此前不足 N+1 根或窗口里有缺价时为 NaN（不触发）。
    """
    o, h, l, c = (adjusted[k].to_numpy(dtype="float64") for k in ("open", "high", "low", "close"))
    size = len(adjusted)
    up = np.full(size, np.nan)
    dn = np.full(size, np.nan)
    up_type = np.full(size, "", dtype=object)
    dn_type = np.full(size, "", dtype=object)
    if size > n + 1:
        i = np.arange(n + 1, size)

        def window(x):                                  # 第 i 天之前的 n+1 根，每个 i 一行
            return sliding_window_view(x, n + 1)[i - n - 1]

        hi, lo = window(h), window(l)
        a, c2 = hi[:, 1:].max(axis=1), np.sort(hi, axis=1)[:, -2]
        b = np.maximum(window(o), window(c)).max(axis=1)
        up[i] = np.minimum(a, np.maximum(b, c2))
        up_type[i] = np.where(up[i] == a, "A", np.where(up[i] == c2, "C", "B"))
        a2, c3 = lo[:, 1:].min(axis=1), np.sort(lo, axis=1)[:, 1]
        b2 = np.minimum(window(o), window(c)).min(axis=1)
        dn[i] = np.maximum(a2, np.minimum(b2, c3))
        dn_type[i] = np.where(dn[i] == a2, "A", np.where(dn[i] == c3, "C", "B"))
    offset = adjusted["offset"].to_numpy(dtype="float64")
    return pd.DataFrame(
        {"up": up - offset, "up_type": up_type, "dn": dn - offset, "dn_type": dn_type},
        index=pd.DatetimeIndex(adjusted["trading_day"], name="trading_day"),
    )


def scan_day(points, ranks, stamps, up_trigger: float, dn_trigger: float, position: int,
             block_up: float = np.inf, block_dn: float = -np.inf, waiting: int = 0) -> tuple[list[dict], int]:
    """一个交易日的逻辑价格点，从开盘到收盘逐点找触发（始终在场，相反信号反手）。

    1. 仓位与触发价：空仓时上、下都找，先到的触发；多头只找下，空头只找上。
    2. 参考价：只有开盘（夜盘开盘、日盘开盘，距前一根超过 ``SESSION_GAP``）的第一个点是跳过去的，用该点价格；
       上一个点已经在触发价以外（刚被涨跌停挡住）也用该点价格；其余（含盘中分钟之间的跳空）都当作价格连续走过触发价，用触发价。
    3. 涨跌停：买的参考价在涨停上、卖的在跌停上（``block_up`` / ``block_dn``，已含半个 tick 的容差）就不成交，
       直接跳到第一个离开板的点，再回到第 1 步：那个点仍在触发价以外就按它的价格成交（delay）；回到区间里就当没触发。
    4. 成交分类 ``fill_type``：delay = 被涨跌停推迟；open = 开盘跳空触发；其余 normal。

    ``waiting`` 是前一天收盘时仍被挡住的方向；返回 ``(events, 今天收盘时仍被挡住的方向)``。触发价是 NaN 时没有事件。
    """
    events = []
    i = 0
    while True:
        best = None
        if position <= 0:
            hit = points[i:] >= up_trigger
            if hit.any():
                best = (i + int(hit.argmax()), 1)
        if position >= 0:
            hit = points[i:] <= dn_trigger
            if hit.any() and (best is None or i + int(hit.argmax()) < best[0]):
                best = (i + int(hit.argmax()), -1)
        if best is None:
            return events, 0
        k, direction = best
        waited = waiting == direction and k == i              # 上一个点已经在触发价以外：刚被挡住
        opening = ranks[k] == 0 and (k == 0 or stamps[k] - stamps[k - 1] > SESSION_GAP)
        if opening or waited:
            ref = points[k]
        else:
            ref = up_trigger if direction > 0 else dn_trigger
        if (ref >= block_up) if direction > 0 else (ref <= block_dn):
            off = (points[k + 1:] < block_up) if direction > 0 else (points[k + 1:] > block_dn)
            if not off.any():
                return events, direction
            i, waiting = k + 1 + int(off.argmax()), direction
            continue
        kind = "delay" if waited else ("open" if opening else "normal")
        events.append({"ts": stamps[k], "direction": direction, "ref_price": float(ref), "fill_type": kind})
        position, i, waiting = direction, k + 1, 0


def run_days(data, n: int, cfg: dict) -> pd.DataFrame:
    """某个 N 下评价区间内的全部成交（``FILL_COLUMNS``）。

    每个交易日：用当天的触发价逐点扫描，反手 = 平旧 + 开新；信号成交被当天主力合约的涨跌停挡住时推迟（见 ``scan_day``）。
    换月日收盘按两张合约的收盘价平旧开新、同手数同方向，假设一定能成交；评价区间最后一天收盘把仍持有的仓位平掉。
    """
    p = data.params
    mult, fee_rate, slip = p["multiplier"], p["fee_rate"], p["slippage_ticks"]
    lv = levels(data.adjusted, n).reindex(data.days)
    up = lv["up"].to_numpy() + cfg["trigger_ticks"] * p["ticks"]
    dn = lv["dn"].to_numpy() - cfg["trigger_ticks"] * p["ticks"]
    daily = data.daily.set_index("trading_day")
    rolls = data.rolls.set_index("roll_day")
    # 当天主力合约的涨跌停，留半个 tick 容差；没有限价（NaN）时比较为假，不会挡住
    main = pd.MultiIndex.from_arrays([data.days, daily["contract"].reindex(data.days).to_numpy()])
    lim = data.limits.set_index(["trading_day", "contract"]).reindex(main)
    block_up = lim["limit_up"].to_numpy() - 0.5 * p["ticks"]
    block_dn = lim["limit_down"].to_numpy() + 0.5 * p["ticks"]

    fills = []
    position = lots = segment = waiting = 0

    def add(day, k, ts, contract, side, q, ref, reason, seg, kind="normal"):
        price = bt.fill_price(ref, side, slip, p["ticks"][k])
        fills.append((day, pd.Timestamp(ts), contract, side, q, ref, price, bt.fee(price, q, mult, fee_rate),
                      reason, seg, kind))

    last_k = last_day = None
    for k, day in enumerate(data.days):
        if day not in daily.index:                      # 这天没有 1min（如镍 2022-03-10）：不检查触发
            continue
        last_k, last_day = k, day
        contract = daily.at[day, "contract"]
        points, ranks, stamps = data.points[day]
        events, waiting = scan_day(points, ranks, stamps, up[k], dn[k], position, block_up[k], block_dn[k], waiting)
        for e in events:
            reason = "up" if e["direction"] > 0 else "down"
            if position:
                add(day, k, e["ts"], contract, -position, lots, e["ref_price"], reason, segment, e["fill_type"])
            lots = cfg["notional"] / (e["ref_price"] * mult)          # 理想手数：货值 ÷ 单手货值，不取整；四舍五入在 sizing 里
            segment += 1
            add(day, k, e["ts"], contract, e["direction"], lots, e["ref_price"], reason, segment, e["fill_type"])
            position = e["direction"]
        if position and day in rolls.index:
            r, ts = rolls.loc[day], daily.at[day, "last_ts"]
            add(day, k, ts, r["old_contract"], -position, lots, r["old_close"], "roll", segment)
            add(day, k, ts, r["new_contract"], position, lots, r["new_close"], "roll", segment)
    if position:
        add(last_day, last_k, daily.at[last_day, "last_ts"], daily.at[last_day, "contract"],
            -position, lots, daily.at[last_day, "close"], "end", segment)
    return pd.DataFrame(fills, columns=FILL_COLUMNS)
