"""Gap：D 日收盘候选到下一交易日 D' 首个预定开盘的跳空。只存 R_gap；阈值 k_G 在事件组装时使用。

- 入场合约 = D' 的部署合约（主力映射与换月顺延在 D 日交付时已知，``market.deploy``）。
- C = 入场合约自己在 D 日的最后收盘；换月时用新合约自己的收盘，不拿旧合约收盘与新合约开盘相减。
- O = 入场合约在 D' 的第一根 1min 的 open，且这根 bar 必须在预定开盘时刻（有夜盘为夜盘开盘，否则为日盘开盘）；
  不在预定开盘时刻（开盘分钟没有成交）记 ``missing_open``，不用之后任意一根 bar 冒充。
- R_gap = |O − C| / (C · G_D)：G_D 是品种自己的跳空尺度 = 可判断跳空 |O − C| / C 的五年滚动中位数
  （``market.trailing_median``；按开盘日 ``entry_day`` ≤ D 计入历史，即截至 D 日已经发生的跳空）。
  预热数据里每个有当日收盘的交易日（与 ES0 候选同一口径）的首开盘跳空也按同样规则计算，只计入 G_D 的历史，不输出。没有历史时 ``invalid_scale``。与 Q、Label、ES 无关。

``gap_status``：ok / no_next_day / entry_unmapped / missing_close / missing_open / invalid_scale。
"""

from __future__ import annotations

import pandas as pd

from market.bars import day_bounds, session_clock
from market.scale import trailing_median


def opening_clocks(sessions: tuple[int, ...]) -> set[int]:
    """预定开盘钟点（分钟；夜盘记负）：夜盘开盘与日盘第一个开盘。"""
    day = [s for s in sessions if s >= 0]
    night = [s for s in sessions if s < 0]
    return {min(day), *([min(night)] if night else [])}


def first_open(es: pd.DataFrame, daily: pd.DataFrame, bars: dict[str, pd.DataFrame], sessions: tuple[int, ...]) -> pd.DataFrame:
    bounds = {c: day_bounds(f) for c, f in bars.items()}
    allowed = opening_clocks(sessions)
    days = daily["trading_day"].reset_index(drop=True)
    nxt = dict(zip(days.iloc[:-1], days.iloc[1:], strict=True))
    deploy = daily.set_index("trading_day")[["contract", "deploy_status"]]

    first_event = es["sampling_day"].min() if len(es) else daily["trading_day"].max() + pd.Timedelta(days=1)
    warm = daily[(daily["trading_day"] < first_event) & (daily["close"] > 0)]
    warm = warm.rename(columns={"trading_day": "sampling_day", "contract": "sample_contract"})
    warm = warm.assign(event_id=None)[["event_id", "sampling_day", "sample_contract"]]
    source = pd.concat([warm, es[["event_id", "sampling_day", "sample_contract"]]], ignore_index=True)

    rows = []
    for ev in source.itertuples(index=False):
        d = ev.sampling_day
        rec = {"event_id": ev.event_id, "sampling_day": d, "sample_contract": ev.sample_contract}
        d2 = nxt.get(d)
        if d2 is None:
            rows.append(rec | {"gap_status": "no_next_day"})
            continue
        contract, status = deploy.loc[d2, "contract"], deploy.loc[d2, "deploy_status"]
        rec |= {"entry_day": d2, "calendar_days": (d2 - d).days}
        if pd.isna(contract) or status == "unmapped":
            rows.append(rec | {"gap_status": "entry_unmapped"})
            continue
        rec |= {"entry_contract": contract, "entry_roll": contract != ev.sample_contract}
        frame, b = bars.get(contract), bounds.get(contract, {})
        if d not in b:
            rows.append(rec | {"gap_status": "missing_close"})
            continue
        c = float(frame["close"].iloc[b[d][1] - 1])
        rec["prior_close_entry_contract"] = c
        if d2 not in b:
            rows.append(rec | {"gap_status": "missing_open"})
            continue
        first = frame.iloc[b[d2][0]]
        rec |= {"entry_open": float(first["open"]), "entry_time": first["bar_start"]}
        if int(session_clock(pd.Series([first["bar_start"]]))[0]) not in allowed:
            rows.append(rec | {"gap_status": "missing_open"})
            continue
        if not c > 0:
            rows.append(rec | {"gap_status": "missing_close"})
            continue
        g = abs(rec["entry_open"] - c)
        rows.append(rec | {"gap_abs": g, "gap_rel": g / c, "gap_status": "ok"})

    cols = ["event_id", "sampling_day", "entry_day", "calendar_days", "sample_contract", "entry_contract", "entry_roll",
            "prior_close_entry_contract", "entry_open", "entry_time", "gap_abs", "gap_rel", "gap_scale", "gap_ratio",
            "gap_status"]
    out = pd.DataFrame(rows).reindex(columns=cols)
    out["entry_roll"] = out["entry_roll"].astype("boolean")
    hist = out["gap_status"].eq("ok")                                   # 预热 + 事件的全部可判断跳空
    scale = trailing_median(out.loc[hist, "entry_day"], out.loc[hist, "gap_rel"], out["sampling_day"])
    out = out.assign(gap_scale=scale)[out["event_id"].notna()].reset_index(drop=True)
    ok = out["gap_status"].eq("ok")
    valid = ok & (out["gap_scale"] > 0)
    out.loc[valid, "gap_ratio"] = out.loc[valid, "gap_rel"] / out.loc[valid, "gap_scale"]
    out.loc[ok & ~valid, "gap_status"] = "invalid_scale"
    return out


def gap_eligible(gap: pd.DataFrame, k_g: float) -> pd.Series:
    """R_gap ≤ k_G 合格（等于保留；k_G 不随 Label、ES 变）。只有 ``gap_status == ok`` 的行可能合格。"""
    return gap["gap_status"].eq("ok") & (gap["gap_ratio"] <= k_g)

