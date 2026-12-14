"""数据完整度、活跃度与流动性（全部历史），以及建议起点。只看主连，交易日口径同 ``saltpan.data``。

数据缺失率（主连 1min，逐交易日）
- 应有分钟：``instrument.json`` 当前交易时段里 06:00–17:00 的各段，商品期货扣除 10:15–10:30 小节休（中金所没有小节休）。
  只看日盘：夜盘是后来陆续开设的、时长也改过，salt-data 的交易时段配置没有历史版本，按当前夜盘计算会把早年误判为缺失。
- 缺失分钟：应有分钟里没有真实成交的分钟（供应商补的零成交占位行，或者整行没有）。价格停在当日涨跌停价上的无成交分钟是封板，
  不算缺失，从分子分母里一起去掉；涨跌停价缺失的日子（多为 2010 年以前）不做这一步。
- 交易日历：主力表时间表里，从该品种首个有成交的交易日到截止日的全部交易日；主连当天一根真实 1min 都没有的日子缺失率为 1。
- 缺失率 ≥ ``DEAD`` 的交易日算完全缺失，只做统计，不参与起点：个别日子整天没数据（临时停牌、供应商漏数）不代表这一段不能用。

流动性（只用有成交的主连 1min；日成交量取主连日线）
- 日成交量（手）；日成交额 = Σ 成交量 × 收盘价 × 合约乘数（1min 的 amount 在郑商所大面积不自洽，见 测试1/amount）。
- 日内振幅（tick）= 当天成交量最大那张合约的（最高 − 最低）/ tick，即价格分辨率。
- Roll 价差（tick）：Roll (1984) S = 2·sqrt(−cov(Δp_t, Δp_{t−1}))，Δp 是同一合约、间隔 ≤ 5 分钟的相邻两根 1min 的收盘价差；
  自协方差非负时为空值。
- 跨节跳空 / 振幅：同一合约相邻两根间隔 > 5 分钟（小节休、午休、夜盘到日盘、隔夜）时 |开盘 − 上一根收盘| 的合计，
  除以日内振幅的合计。

建议起点（测试0）。门槛是最小要求，只用来剔除最差的一段，不用来卡死；参数在一定范围内变动时起点基本不变，见 测试0。
- 完整：从这一天起 ``MISSING_WINDOW`` 个交易日的平均缺失率 < ``MISSING_MAX``；
- 成交量：从这一天起 ``VOLUME_WINDOW`` 个交易日的主连日成交量中位数 ≥ ``VOLUME_MIN`` 手。用中位数而不是均值，
  是为了不让上市初期少数几天的巨量把整个窗口拉过门槛；
- 建议起点：两条同时满足的第一个交易日，不早于主连 1min 的真实首日（往前看的窗口会让起点早于首日几天）。
- 不达标阶段：建议起点以后，两条里任意一条不满足的连续交易日，只列出，不推迟起点。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import (
    CUTOFF,
    contract_daily,
    limits,
    main_daily,
    main_minutes,
    schedule,
    window,
)

MISSING_WINDOW = 30
MISSING_MAX = 0.25
DEAD = 0.9
VOLUME_WINDOW = 90
VOLUME_MIN = 10_000
GAP = pd.Timedelta(minutes=5)
BREAK = (10 * 60 + 15, 10 * 60 + 30)


def _minute(text: str) -> int:
    hour, minute = map(int, text.split(":"))
    return hour * 60 + minute


def day_slots(spec: dict) -> np.ndarray:
    """日盘应有的 1min（bar 起点的当日分钟数）。"""
    slots = []
    for item in spec["sessions"]["values"]:
        start, end = _minute(item["start_time"]), _minute(item["end_time"])
        if 6 * 60 <= start < 17 * 60:
            slots += [k for k in range(start, end) if spec["exchange"] == "CFFEX" or not BREAK[0] <= k < BREAK[1]]
    return np.array(slots)


def calendar(product_id: str, end: str = CUTOFF) -> pd.DatetimeIndex:
    """主力表时间表里，从首个有成交的交易日到 ``end`` 的全部交易日。"""
    days = contract_daily(product_id)
    first = pd.Timestamp(days.loc[days["volume"] > 0, "trading_day"].min())
    sched = schedule(product_id)["trading_day"]
    return pd.DatetimeIndex(sched[(sched >= first) & (sched <= pd.Timestamp(end))])


def missing(spec: dict, bars: pd.DataFrame, days: pd.DatetimeIndex) -> pd.Series:
    """逐交易日的数据缺失率（日盘，去掉封板分钟）。"""
    slots = day_slots(spec)
    clock = bars["ts"].dt.hour * 60 + bars["ts"].dt.minute
    seen = bars.assign(slot=clock)[["trading_day", "slot", "contract", "close", "real"]]
    # 日线缺了的日子（如 2006-01-26/27）其 1min 会并到下一个交易日，同一分钟只算一次，有成交的优先
    seen = seen.sort_values("real").drop_duplicates(["trading_day", "slot"], keep="last")
    grid = pd.MultiIndex.from_product([days, slots], names=["trading_day", "slot"]).to_frame(index=False)
    grid = grid.merge(seen, on=["trading_day", "slot"], how="left").fillna({"real": False})
    # 无成交分钟的价格：当天前一根的收盘（占位行自带的收盘），开盘前没有就取当天之后第一根
    by = grid.groupby("trading_day")
    grid["price"] = by["close"].ffill().fillna(by["close"].bfill())
    grid["contract"] = by["contract"].ffill().fillna(by["contract"].bfill())
    grid = grid.merge(limits(spec["product_id"]), on=["trading_day", "contract"], how="left")
    half = spec["contract"]["tick_size"] / 2
    locked = ~grid["real"].astype(bool) & ((grid["price"] >= grid["limit_up"] - half) | (grid["price"] <= grid["limit_down"] + half))
    count = grid.assign(real=grid["real"].astype(bool), locked=locked).groupby("trading_day")[["real", "locked"]].sum()
    return 1 - count["real"] / (len(slots) - count["locked"]).clip(lower=1)


def daily(spec: dict, end: str = CUTOFF) -> pd.DataFrame:
    """每个交易日：缺失率、主连日成交量、成交额（元）、日内振幅（tick），以及汇总 Roll 价差与跨节跳空用的合计量。"""
    days = calendar(spec["product_id"], end)
    bars = main_minutes(spec["product_id"], end=end)
    tick = spec["contract"]["tick_size"]
    real = bars[bars["real"]].reset_index(drop=True)

    same = real["contract"].eq(real["contract"].shift())
    near = real["ts"].diff() <= GAP
    step = (real["close"].diff() / tick).where(same & near)
    prev = step.shift()
    pair = step.notna() & prev.notna()
    sums = pd.DataFrame({
        "trading_day": real["trading_day"],
        "turnover": real["volume"] * real["close"] * spec["contract"]["multiplier"],
        "jump": ((real["open"] - real["close"].shift()).abs() / tick).where(same & ~near),
        "x": step.where(pair), "y": prev.where(pair), "xy": (step * prev).where(pair), "n": pair.astype(int),
    }).groupby("trading_day").sum()
    contracts = real.groupby(["trading_day", "contract"]).agg(high=("high", "max"), low=("low", "min"), volume=("volume", "sum"))
    top = contracts.sort_values("volume").groupby("trading_day").tail(1).reset_index("contract")

    out = pd.DataFrame({
        "missing": missing(spec, bars, days),
        "volume": main_daily(spec["product_id"]).set_index("trading_day")["volume"].reindex(days).fillna(0),
        "range": (top["high"] - top["low"]).reindex(days) / tick,
    }, index=days.rename("trading_day"))
    return out.join(sums).fillna({c: 0 for c in sums.columns})


def _summary(days: pd.DataFrame, key) -> pd.DataFrame:
    groups = days.groupby(key)
    total = groups[["x", "y", "xy", "n", "jump", "range"]].sum()
    cov = total["xy"] / total["n"] - total["x"] / total["n"] * total["y"] / total["n"]
    return groups.agg(
        days=("missing", "size"), dead_days=("missing", lambda s: int((s >= DEAD).sum())),
        missing=("missing", "mean"), volume=("volume", "median"), turnover=("turnover", "median"), range=("range", "median"),
    ).assign(turnover=lambda f: f["turnover"] / 1e8, roll=2 * np.sqrt(-cov.where(cov < 0)), jump=total["jump"] / total["range"])


def monthly(days: pd.DataFrame) -> pd.DataFrame:
    """每个月：交易日数、完全缺失天数、平均缺失率，日成交量、日成交额（亿元）、日内振幅的中位数，Roll 价差、跨节跳空 / 振幅。"""
    return _summary(days, days.index.to_period("M").rename("month"))


def yearly(days: pd.DataFrame) -> pd.DataFrame:
    return _summary(days, days.index.year.rename("year"))


def recent(days: pd.DataFrame) -> pd.Series:
    """近 1 年（``data.window``）合在一起的同一套汇总。"""
    start, end = window()
    days = days[(days.index >= pd.Timestamp(start)) & (days.index <= pd.Timestamp(end))]
    return _summary(days, np.zeros(len(days), dtype=int)).iloc[0]


def _ahead(series: pd.Series, window: int, how: str) -> pd.Series:
    """从当天起 ``window`` 个交易日（含当天）的统计量；末尾不满一个窗口为 NaN。"""
    return getattr(series[::-1].rolling(window), how)()[::-1]


def qualified(days: pd.DataFrame, missing_max: float = MISSING_MAX, missing_window: int = MISSING_WINDOW,
              volume_min: float = VOLUME_MIN, volume_window: int = VOLUME_WINDOW) -> pd.DataFrame:
    """每个交易日：从当天起的窗口是否完整（complete）、成交量是否达标（liquid），末尾不满一个窗口的日子 evaluated 为 False。"""
    miss = _ahead(days["missing"], missing_window, "mean")
    vol = _ahead(days["volume"], volume_window, "median")
    return pd.DataFrame({"complete": miss < missing_max, "liquid": vol >= volume_min, "evaluated": miss.notna() & vol.notna()})


def _runs(flag: pd.Series) -> pd.DataFrame:
    """布尔序列里连续为 True 的段：起止日与交易日数。"""
    idx = flag[flag].groupby((flag != flag.shift()).cumsum()[flag]).apply(lambda s: (s.index[0], s.index[-1], len(s)))
    return pd.DataFrame(idx.tolist(), columns=["start", "end", "days"])


def starts(days: pd.DataFrame, **params) -> dict:
    """完整起点、成交量起点与建议起点（两条同时满足的第一个交易日），都不早于主连 1min 的真实首日；从未满足时为 None。"""
    q = qualified(days, **params)
    q = q[q.index >= days.index[(days["missing"] < 1).argmax()]]
    ok = q["complete"] & q["liquid"]

    def first(flag: pd.Series):
        return flag.idxmax() if flag.any() else None

    return {"complete": first(q["complete"]), "volume": first(q["liquid"]), "start": first(ok)}


def stages(days: pd.DataFrame, start, **params) -> pd.DataFrame:
    """建议起点以后不达标的连续时段：起止、交易日数，其中窗口缺失率不达标、成交量不达标、完全缺失的天数。末尾不满一个窗口的日子不评估。"""
    q = qualified(days, **params)[days.index >= start]
    fail = q["evaluated"] & ~(q["complete"] & q["liquid"])
    frame = _runs(fail)
    return frame.assign(
        incomplete=[int((~q.loc[a:b, "complete"]).sum()) for a, b in zip(frame["start"], frame["end"])],
        illiquid=[int((~q.loc[a:b, "liquid"]).sum()) for a, b in zip(frame["start"], frame["end"])],
        dead=[int((days.loc[a:b, "missing"] >= DEAD).sum()) for a, b in zip(frame["start"], frame["end"])],
    )


def latest(days: pd.DataFrame) -> dict:
    """截止日前最近一个窗口：平均缺失率、日成交量中位数，以及是否都达标。"""
    miss = days["missing"].iloc[-MISSING_WINDOW:].mean()
    vol = days["volume"].iloc[-VOLUME_WINDOW:].median()
    return {"missing": miss, "volume": vol, "ok": bool(miss < MISSING_MAX and vol >= VOLUME_MIN)}
