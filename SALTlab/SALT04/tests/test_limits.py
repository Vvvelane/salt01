"""信号成交碰到同方向涨跌停时推迟；成交分类 normal / open / delay。"""

import numpy as np
import pandas as pd
from saltcore import clock

from salt04.nline import scan_day

DAY = pd.Timestamp("2024-10-08")


def points(bars, stamps=None):
    """每分钟 (开, 高, 低, 收) → 与回测相同的逻辑价格点。"""
    ts = pd.date_range("2024-10-08 09:00", periods=len(bars), freq="min") if stamps is None else pd.to_datetime(stamps)
    frame = pd.DataFrame(bars, columns=["open", "high", "low", "close"]).assign(ts=ts, trading_day=DAY)
    return clock.day_points(frame)[DAY]


def scan(bars, up=100.0, dn=50.0, position=-1, limit_up=110.0, limit_down=-np.inf, waiting=0, stamps=None):
    """默认：空头只找向上触发 100，涨停 110，tick = 1（容差半个 tick）。"""
    return scan_day(*points(bars, stamps), up, dn, position, limit_up - 0.5, limit_down + 0.5, waiting)


def test_gap_open_at_limit_waits_and_fills_where_the_board_opens():
    events, waiting = scan([(110, 110, 110, 110), (110, 110, 108, 108)])
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(108.0, "delay")]
    assert events[0]["ts"] == pd.Timestamp("2024-10-08 09:01")
    assert waiting == 0


def test_board_that_reopens_back_inside_the_range_is_not_filled_until_a_new_crossing():
    events, _ = scan([(110, 110, 110, 110), (110, 110, 95, 95), (95, 96, 94, 96), (96, 102, 96, 101)])
    assert [(e["ref_price"], e["fill_type"], pd.Timestamp(e["ts"]).minute) for e in events] == [(100.0, "normal", 3)]


def test_crossing_inside_a_bar_up_to_the_limit_still_fills_at_the_trigger():
    events, _ = scan([(99, 110, 99, 110)])
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(100.0, "normal")]


def test_board_sealed_until_close_fills_next_day_as_delay():
    events, waiting = scan([(110, 110, 110, 110), (110, 110, 110, 110)])
    assert events == [] and waiting == 1
    events, waiting = scan([(115, 116, 114, 115)], up=111.0, limit_up=121.0, waiting=1)
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(115.0, "delay")]
    # 第二天开在区间里、之后正常穿越：不是 delay
    events, _ = scan([(105, 106, 104, 105), (105, 113, 105, 112)], up=111.0, limit_up=121.0, waiting=1)
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(111.0, "normal")]


def test_trigger_equal_to_the_limit_never_fills():
    events, waiting = scan([(105, 110, 105, 110), (110, 110, 108, 108)], up=110.0)
    assert events == [] and waiting == 0


def test_sell_side_is_symmetric_at_limit_down():
    events, _ = scan([(90, 90, 90, 90), (90, 92, 90, 92)], up=200.0, dn=100.0, position=1,
                     limit_up=np.inf, limit_down=90.0)
    assert [(e["direction"], e["ref_price"], e["fill_type"]) for e in events] == [(-1, 92.0, "delay")]


def test_session_open_gap_is_open_and_intraday_gap_is_normal():
    events, _ = scan([(101, 102, 100, 101)])
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(101.0, "open")]
    events, _ = scan([(98, 99, 97, 99), (101, 102, 100, 101)])                       # 分钟之间跳空：当作连续，用触发价
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(100.0, "normal")]
    events, _ = scan([(98, 99, 97, 99), (101, 102, 100, 101)], stamps=["2024-10-07 22:59", "2024-10-08 09:00"])
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(101.0, "open")]    # 夜盘之后的日盘开盘
    events, _ = scan([(98, 99, 97, 99), (101, 102, 100, 101)], stamps=["2024-10-08 11:29", "2024-10-08 13:30"])
    assert [(e["ref_price"], e["fill_type"]) for e in events] == [(100.0, "normal")]  # 午休不算开盘
