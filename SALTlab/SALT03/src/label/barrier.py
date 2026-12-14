"""Triple Barrier：从下一交易日首开盘起的对称障碍。

对全部 ES0 候选中有合法首开盘的样本生成一次（不看 Gap 资格），供各配置、不同 k_G 复用。

- 起点 ``label_start`` = 入场合约 D' 的首开盘 bar；参考价 P_ref = O（Gap 模块的 ``entry_open``）。
- 尺度（L1 Dynamic ATR）：``trgt`` = 按 ``event_id`` 的 Q^ATR_D（ES 表的 ``atr``），D 日交付后冻结。
  B = k_L · P_ref · trgt，U = P_ref + B，L = P_ref − B。
- 未来路径：研究路径上起点 bar 的 open 之后的逻辑点（同一分钟 O→L→H→C 或 O→H→L→C），按入场合约所在段做
  Forward Alignment（换月价差不计为涨跌）。触达含等号：P ≥ U 或 P ≤ L。
- 退出参考：分钟内连续触达取障碍价本身；在某根 bar 的 open 上直接跨过障碍（跳跃）取该 open，``exit_gap`` = True。
- 垂直期限：从 D' 首开盘起第 T 个交易日（D' 计第 1 个）的最终收盘，即该日最后一根 bar 的 close；同一逻辑点上水平优先。
- y：upper → +1，lower → −1，vertical → sign(ret)，ret = 0 归入 +1（``ret`` 保留 0）。
- 不能由数据确认结果时不赋 y：``immature``（期限超出数据末日）、``vertical_missing``（垂直日没有行情）、
  ``no_entry``（没有合法首开盘或 trgt 无效）、``entry_outside_path``。
- 交易日时钟：D 日计为日序号，日内位置按当日第几根 bar ÷ 当日 bar 数；
  ``start_clock`` 为起点 bar 的开始，``t1_clock`` 为 t1 所在 bar 的结束；``immature`` 的 t1 记为数据末端（``t1_open``）。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from market.bars import logical_points
from market.clock import to_ns
from market.path import offset_array

LABELS = (
    "event_id", "label_status", "label_start", "reference_price", "trgt", "label_scale_effective",
    "upper_barrier", "lower_barrier", "t1_vertical_day", "t1_vertical_bar", "t1_actual_bar", "t1_actual_rank",
    "exit_reference_price", "exit_gap", "touch", "ret", "y", "label_rolls", "lifespan_bars",
    "start_clock", "t1_clock", "holding_days", "t1_open",
)


def triple_barrier(gap: pd.DataFrame, path: pd.DataFrame, segments: pd.DataFrame, calendar, k_l: float, horizon: int,
                   trgt: pd.Series) -> pd.DataFrame:
    n = len(path)
    start_ns = to_ns(path["bar_start"])
    contract = path["contract"].to_numpy()
    seg = path["segment_id"].to_numpy()
    bar_start = path["bar_start"].array
    points, _ = logical_points(path["open"], path["high"], path["low"], path["close"])

    cal = pd.DatetimeIndex(calendar)
    day_pos = cal.get_indexer(pd.DatetimeIndex(path["trading_day"]))
    cut = np.flatnonzero(np.diff(day_pos)) + 1
    first, last = np.r_[0, cut], np.r_[cut, n] - 1
    span = {int(day_pos[a]): (int(a), int(b)) for a, b in zip(first, last, strict=True)}
    day_first = np.repeat(first, last - first + 1)
    day_count = np.repeat(last - first + 1, last - first + 1)
    clock_start = day_pos + (np.arange(n) - day_first) / day_count
    clock_end = day_pos + (np.arange(n) - day_first + 1) / day_count
    offsets: dict[int, np.ndarray] = {}

    entry_ns = to_ns(gap["entry_time"])   # 一次换算全部入场时间（逐事件换算是主要耗时）
    rows = []
    for e, ev in enumerate(gap.itertuples(index=False)):
        rec = {"event_id": ev.event_id}
        t = trgt.get(ev.event_id, np.nan)
        if ev.gap_status in ("no_next_day", "entry_unmapped", "missing_close", "missing_open") or not t > 0:
            rows.append(rec | {"label_status": "no_entry"})
            continue
        ref, t = float(ev.entry_open), float(t)
        i0 = int(np.searchsorted(start_ns, entry_ns[e]))
        if i0 >= n or start_ns[i0] != entry_ns[e] or contract[i0] != ev.entry_contract:
            rows.append(rec | {"label_status": "entry_outside_path"})
            continue
        b = k_l * ref * t
        upper, lower = ref + b, ref - b
        rec |= {"label_start": bar_start[i0], "reference_price": ref, "trgt": t, "label_scale_effective": k_l * t,
                "upper_barrier": upper, "lower_barrier": lower, "start_clock": clock_start[i0]}

        vpos = int(day_pos[i0]) + horizon - 1
        state = "ok"
        if vpos >= len(cal) or vpos > day_pos[-1]:
            end, state = n - 1, "immature"
        elif vpos in span:
            end = span[vpos][1]
            rec |= {"t1_vertical_day": cal[vpos], "t1_vertical_bar": bar_start[end]}
        else:
            end = int(np.searchsorted(day_pos, vpos)) - 1
            state = "vertical_missing"
            rec["t1_vertical_day"] = cal[vpos]

        anchor = int(seg[i0])
        if anchor not in offsets:
            offsets[anchor] = offset_array(segments, anchor)
        flat = (points[i0:end + 1] + offsets[anchor][seg[i0:end + 1]][:, None]).ravel()
        flat[0] = np.nan  # 起点 open 就是参考价本身
        hit_up, hit_dn = flat >= upper, flat <= lower
        ju = int(np.argmax(hit_up)) if hit_up.any() else None
        jd = int(np.argmax(hit_dn)) if hit_dn.any() else None
        if ju is not None or jd is not None:
            j = min(x for x in (ju, jd) if x is not None)
            touch = "upper" if j == ju else "lower"
        elif state == "ok":
            touch, j = "vertical", len(flat) - 1
        else:
            open_ = state == "immature"
            rows.append(rec | {"label_status": state, "t1_open": open_,
                               "t1_clock": clock_end[n - 1] if open_ else np.nan})
            continue
        t1, rank = i0 + j // 4, j % 4
        jump = touch != "vertical" and rank == 0
        exit_price = flat[j] if (touch == "vertical" or jump) else (upper if touch == "upper" else lower)
        ret = float(exit_price / ref - 1)
        rows.append(rec | {
            "label_status": "ok", "touch": touch, "ret": ret, "y": {"upper": 1, "lower": -1}.get(touch, int(np.sign(ret)) or 1),
            "t1_actual_bar": bar_start[t1], "t1_actual_rank": rank, "exit_reference_price": float(exit_price), "exit_gap": jump,
            "label_rolls": int(np.unique(seg[i0:t1 + 1]).size - 1), "lifespan_bars": t1 - i0,
            "t1_clock": clock_end[t1], "t1_open": False,
        })

    out = pd.DataFrame(rows).reindex(columns=list(LABELS))
    out["holding_days"] = out["t1_clock"] - out["start_clock"]
    for col in ("y", "t1_actual_rank", "label_rolls", "lifespan_bars"):
        out[col] = pd.array(out[col].tolist(), dtype="Int64")
    for col in ("exit_gap", "t1_open"):
        out[col] = out[col].astype("boolean")
    return out
