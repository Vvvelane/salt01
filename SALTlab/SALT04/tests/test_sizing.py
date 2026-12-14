import numpy as np
import pandas as pd
import pytest
from saltcore import backtest as bt

import salt04
from salt04 import product, sizing

D = pd.DatetimeIndex(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"])


def test_round_lots_is_half_up_with_at_least_one_lot():
    assert sizing.round_lots([0.2, 0.5, 1.49, 1.5, 2.5, 7.0]).tolist() == [1, 1, 1, 2, 3, 7]


def test_volscale_clips_and_defaults_to_one():
    assert sizing.volscale([0.25, 1.0, 4.0, 0.1, 10.0, np.nan, 0.0]).tolist() == [2.0, 1.0, 0.25 * 2, 2.0, 0.5, 1.0, 1.0]


def fills():
    """两个持仓段：段 1 多 3 手（含换月），段 2 空 3 手。"""
    rows = [
        (D[0], "A1", 1, 3, 100.0, 100.5, "up", 1), (D[1], "A1", -1, 3, 104.0, 104.0, "roll", 1),
        (D[1], "A2", 1, 3, 110.0, 110.0, "roll", 1), (D[2], "A2", -1, 3, 108.0, 107.5, "down", 1),
        (D[2], "A2", -1, 3, 108.0, 107.5, "down", 2), (D[3], "A2", 1, 3, 105.0, 105.0, "end", 2),
    ]
    f = pd.DataFrame(rows, columns=["trading_day", "contract", "side", "lots", "ref_price", "price", "reason", "segment_id"])
    f["ts"] = f["trading_day"]
    f["fill_type"] = "normal"
    f["fee"] = f["price"] * f["lots"] * 10 * 1e-4
    return f


CLOSES = {D[0]: {"A1": 101.0}, D[1]: {"A1": 104.0, "A2": 110.0}, D[2]: {"A2": 107.0}, D[3]: {"A2": 105.0}}


def test_scaling_lots_scales_mark_to_market_pnl_exactly():
    f = fills()
    base = bt.daily_pnl(f, CLOSES, 10, D)
    lots = pd.Series({1: 6.0, 2: 1.5})                                 # 段 1 加倍，段 2 减半（理想线路可以不是整数）
    scaled = bt.daily_pnl(sizing.scale_fills(f, lots), CLOSES, 10, D)
    seg1 = bt.daily_pnl(f[f["segment_id"] == 1], CLOSES, 10, D)["pnl"]
    seg2 = bt.daily_pnl(f[f["segment_id"] == 2], CLOSES, 10, D)["pnl"]
    np.testing.assert_allclose(seg1 + seg2, base["pnl"])
    np.testing.assert_allclose(scaled["pnl"], 2 * seg1 + 0.5 * seg2)
    assert sizing.scale_fills(f, lots)["fee"].tolist() == pytest.approx((f["fee"] * f["segment_id"].map({1: 2, 2: 0.5})).tolist())
    with pytest.raises(ValueError):
        sizing.scale_fills(f, pd.Series({1: 2.0}))


def test_segments_take_the_first_fill_of_each_segment_and_route_lots():
    f = fills()
    with pytest.raises(ValueError):                                     # 开仓日之前没有波动数据
        sizing.segments(f, 10, pd.DataFrame({"m": 1.0, "short_history": False}, index=D))
    days = D.insert(0, pd.Timestamp("2024-01-01"))
    vol = pd.DataFrame({"m": [0.5, 1.0, 4.0, 1.0, 1.0], "short_history": False}, index=days)
    seg = sizing.segments(f, 10, vol)
    assert seg["entry_day"].tolist() == [D[0], D[2]] and seg["side"].tolist() == [1, -1]
    assert seg["L"].tolist() == [1000.0, 1080.0]                       # 开仓参考价 × 乘数
    assert seg["m"].tolist() == [0.5, 4.0] and seg["f"].tolist() == [2.0, 0.5]   # 用开仓前一交易日的 m
    seg = seg.assign(L=[400_000.0, 1_200_000.0], f=[2.0, 0.5], w=[0.5, 3.0], lots=[2.5, 1 / 1.2])   # lots = 100 万 ÷ L（理想手数）
    lots = product.route_lots(seg)
    k = salt04.CFG["orig_notional"] / salt04.CFG["notional"]                     # 原始策略的货值相对 X0
    assert list(lots.columns) == ["orig_ideal", "orig_real", "base_ideal", "base_real", "ts1_ideal", "ts1_real",
                                  "cs1_ideal", "cs1_real", "ts1cs1_ideal", "ts1cs1_real"]
    assert lots.loc[1].tolist() == pytest.approx([2.5 * k, np.floor(2.5 * k + 0.5), 2.5, 3, 5, 5, 1.25, 1, 2.5, 3])   # 2.5 四舍五入是 3；× f = 5；× w = 1.25
    assert lots.loc[2].tolist() == pytest.approx([k / 1.2, max(1, np.floor(k / 1.2 + 0.5)), 1 / 1.2, 1, 0.5 / 1.2, 1, 2.5, 3, 1.25, 1])  # 不到 1 手的至少开 1 手


def test_cross_weights_average_one_on_universe_and_segments_take_previous_day():
    normal = pd.DataFrame({"A": [0.01, 0.02], "B": [0.03, 0.02], "X": [0.001, 0.001]}, index=D[:2])
    w = sizing.cross_weights(normal, exclude=("X",))
    assert w[["A", "B"]].mean(axis=1).tolist() == pytest.approx([1.0, 1.0])  # 截面品种上平均 = 1
    assert w.loc[D[0], "A"] / w.loc[D[0], "B"] == pytest.approx(3.0)       # 和常态成反比
    assert w.loc[D[0], "X"] == pytest.approx((1 / 0.001) / ((1 / 0.01 + 1 / 0.03) / 2))   # 被排除的照算，不参与平均
    days = D.insert(0, pd.Timestamp("2024-01-01"))
    vol = pd.DataFrame({"m": 1.0, "short_history": False}, index=days)
    weight = pd.Series([0.7, 1.3, np.nan, 1.0, 1.0], index=days)
    seg = sizing.segments(fills(), 10, vol, weight)
    assert seg["w"].tolist() == pytest.approx([0.7, 1.0])                    # 开仓前一交易日；缺失按 1
