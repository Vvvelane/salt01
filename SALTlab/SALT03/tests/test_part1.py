"""Part1 模块的合成数据测试：时间划分、五年滚动中位数、ES1 CUSUM、Triple Barrier、uniqueness、预定开盘钟点。"""

import numpy as np
import pandas as pd

from core import window
from dependence import uniqueness
from es import cusum
from gap import opening_clocks
from label import triple_barrier
from market import trailing_median

CFG = {"scope": {"data_end": "2026-09-30", "holdout_start": "2025-10-01", "stats_years": 5, "min_warmup_days": 60}}


def test_window_min_warmup():
    old = pd.bdate_range("2014-01-01", "2026-09-30")          # 历史够长：Development 起点 = Hold-out 往前 5 年
    w = window(CFG, old)
    assert w["start"] == pd.Timestamp("2020-10-01") and w["warm_start"] == pd.Timestamp("2015-10-01")
    late = pd.bdate_range("2020-09-01", "2026-09-30")          # 起点前不足 60 个交易日：推到第 61 个交易日
    assert window(CFG, late)["start"] == late[60]


def test_trailing_median_expanding_then_rolling():
    days = pd.to_datetime(["2010-01-04", "2012-01-04", "2014-01-06", "2016-01-04"])
    out = trailing_median(days, [1.0, 3.0, np.nan, 5.0], days)
    assert np.allclose(out, [1.0, 2.0, 2.0, 4.0])              # 不足五年用已有历史；缺失不计；2016 只看 (2011, 2016]


def test_cusum_event_reset_and_restart():
    close = np.array([100, 101, 103, 104, 102, 99, 98, 98], dtype=float)
    prev = np.r_[np.nan, close[:-1]]
    prev[6] = np.nan  # 价格链断开：重新初始化
    out = cusum(close, prev, np.full(8, 0.03))  # H = 3
    assert list(out["status"]) == ["init", "ok", "event", "ok", "ok", "event", "restart", "ok"]
    assert out.loc[2, "direction"] == 1 and out.loc[2, "s_plus"] == 3  # 等于 H 也算事件
    assert out.loc[5, "direction"] == -1 and out.loc[5, "s_minus"] == -5
    assert np.isclose(out.loc[3, "h"], 103 * 0.03)  # 新 Cycle 以事件收盘为 P_base


def _path(prices_by_day):
    """每天若干根 1min bar（open=high=low=close=价格），一个合约、一个段。"""
    rows = []
    for d, prices in prices_by_day:
        for k, p in enumerate(prices):
            t = pd.Timestamp(d) + pd.Timedelta(hours=9, minutes=k)
            rows.append({"trading_day": pd.Timestamp(d), "bar_start": t.tz_localize("Asia/Shanghai"),
                         "open": p[0], "high": max(p), "low": min(p), "close": p[1], "contract": "X1"})
    path = pd.DataFrame(rows)
    path["segment_id"], path["cum_gap"] = 0, 0.0
    segments = pd.DataFrame({"segment_id": [0], "contract": ["X1"], "cum_gap": [0.0]})
    return path, segments


def _gap(entry_time, open_):
    return pd.DataFrame({"event_id": ["e"], "gap_status": ["ok"], "entry_open": [open_],
                         "entry_time": [entry_time], "entry_contract": ["X1"]})


TRGT = pd.Series({"e": 0.02})


def test_triple_barrier_touch_jump_and_vertical():
    days = ["2024-01-02", "2024-01-03", "2024-01-04"]
    cal = np.asarray(pd.DatetimeIndex(days), dtype="datetime64[D]")
    # 连续触达上障碍（分钟内）→ 退出价 = 障碍
    path, seg = _path([(days[0], [(100, 101), (101, 102.5)]), (days[1], [(102, 101)]), (days[2], [(101, 101)])])
    lab = triple_barrier(_gap(path["bar_start"][0], 100), path, seg, cal, 1.0, 2, TRGT).iloc[0]
    assert lab["touch"] == "upper" and lab["exit_reference_price"] == 102 and not lab["exit_gap"] and lab["y"] == 1
    # open 跳过下障碍 → 退出价 = 该 open
    path, seg = _path([(days[0], [(100, 100.5)]), (days[1], [(97, 97.5)]), (days[2], [(97, 97)])])
    lab = triple_barrier(_gap(path["bar_start"][0], 100), path, seg, cal, 1.0, 2, TRGT).iloc[0]
    assert lab["touch"] == "lower" and lab["exit_reference_price"] == 97 and lab["exit_gap"] and lab["y"] == -1
    # 不触达：T = 2 → 第 2 个交易日（起点日计第 1 个）的最终收盘；收益 0 归入 +1
    path, seg = _path([(days[0], [(100, 100.5)]), (days[1], [(100.5, 100)]), (days[2], [(105, 105)])])
    lab = triple_barrier(_gap(path["bar_start"][0], 100), path, seg, cal, 1.0, 2, TRGT).iloc[0]
    assert lab["touch"] == "vertical" and lab["t1_vertical_day"] == pd.Timestamp(days[1]) and lab["ret"] == 0 and lab["y"] == 1
    assert np.isclose(lab["holding_days"], 2.0)


def test_uniqueness_two_overlapping_labels():
    ev = pd.DataFrame({"event_id": ["a", "b"], "event_status": ["eligible"] * 2, "label_status": ["ok"] * 2,
                       "start_clock": [0.0, 1.0], "t1_clock": [2.0, 3.0], "t1_open": [False, False]})
    u = uniqueness(ev)
    assert np.allclose(u["avg_uniqueness"], 0.75) and list(u["n_overlap"]) == [1, 1] and list(u["concurrency_max"]) == [2, 2]


def test_opening_clocks():
    assert opening_clocks((-180, 540, 810)) == {-180, 540}
    assert opening_clocks((540, 810)) == {540}
