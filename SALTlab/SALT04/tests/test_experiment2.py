"""试验二的分析函数：相邻 N 拆解、PBO、随机组合与理论波动、持仓天数。"""

import numpy as np
import pandas as pd
import pytest
from saltcore import backtest as bt

from salt04 import analysis

DAYS = pd.bdate_range("2020-01-01", periods=600)


def test_neighbor_parts_add_up_and_episodes_are_classified_by_how_they_end():
    rng = np.random.default_rng(1)
    pos_a = np.full(600, 3)
    pos_b = np.full(600, 3)
    pos_a[100:], pos_b[103:] = -3, -3          # 快的第 100 天反手，慢的第 103 天才跟上：lag
    pos_a[300:305] = 3                          # 两边都是空头时，快的短暂翻多又回来，慢的没动：whipsaw
    pos_b[400:420] = -4                         # 方向相同、手数不同：size
    rows = [pd.DataFrame({"trading_day": DAYS, "n": n, "position": pos, "pnl": rng.normal(0, 1000, len(DAYS))})
            for n, pos in ((6, pos_a), (7, pos_b))]
    daily = pd.concat(rows)
    row = analysis.neighbors(daily, reps=200).iloc[0]
    parts = row[["lag", "whipsaw", "other", "intraday", "size"]].sum()
    assert parts == pytest.approx(row["d_pnl"])
    assert (row["lag_episodes"], row["whipsaw_episodes"], row["other_episodes"]) == (1, 1, 0)
    eps = analysis.divergence_episodes(daily, 6, 7).set_index("start")
    assert eps.loc[DAYS[100], "kind"] == "lag" and eps.loc[DAYS[100], "end"] == DAYS[103]     # 含慢的追上的那一天
    assert eps.loc[DAYS[300], "kind"] == "whipsaw" and eps.loc[DAYS[300], "end"] == DAYS[305]


def test_erc_equalizes_risk_contributions_and_min_variance_matches_two_uncorrelated_assets():
    rng = np.random.default_rng(6)
    a = rng.normal(size=(500, 4)) @ np.diag([1, 2, 3, 4]) + rng.normal(size=(500, 1))
    cov = np.cov(a, rowvar=False)
    w = analysis.erc_weights(cov)
    rc = w * (cov @ w)
    assert w.sum() == pytest.approx(1) and rc.max() / rc.min() == pytest.approx(1, abs=1e-6)
    mv = analysis.min_variance_weights(np.diag([1.0, 4.0]))
    assert mv == pytest.approx([0.8, 0.2], abs=1e-6)                     # 不相关时权重 ∝ 1/方差


def test_walk_forward_equal_weight_is_the_average_and_uses_only_past_data():
    rng = np.random.default_rng(7)
    days = pd.bdate_range("2021-10-08", periods=760)
    pnl = pd.DataFrame(rng.normal(0, 1000, (760, 3)), index=days, columns=list("ABC"))
    seen = []
    out, weights = analysis.walk_forward(pnl, {"ew": lambda h: (seen.append(len(h)), np.ones(h.shape[1]))[1]})
    first_oos = days[analysis.half_year_periods(days) == 3][0]
    assert out.index[0] == first_oos
    np.testing.assert_allclose(out["ew"], pnl.loc[first_oos:].sum(axis=1))
    assert weights.loc[("ew", 3)].tolist() == [1.0, 1.0, 1.0]
    assert min(seen) > 200                                               # 每段只用之前两个半年


def test_sharpe_diff_is_zero_for_identical_series_and_paired_tests_give_intervals():
    rng = np.random.default_rng(8)
    x = pd.Series(rng.normal(10, 100, 800), index=pd.bdate_range("2020-01-01", periods=800))
    r = analysis.sharpe_diff_test(x, x, reps=200)
    assert r["sharpe_diff"] == 0 and r["ci_low"] == 0 and r["ci_high"] == 0
    pnl = pd.DataFrame({1: x, 2: x + rng.normal(5, 20, 800)})
    table, _ = analysis.paired_tests(pnl, ref=1, reps=300)
    row = table.loc[2]
    assert row["ci_low"] == pytest.approx(row["mean_diff"] - 1.96 * row["se"])
    assert row["t"] == pytest.approx(row["mean_diff"] / row["se"])


def test_pbo_is_low_when_one_n_wins_everywhere_and_near_half_for_noise():
    rng = np.random.default_rng(0)
    noise = pd.DataFrame(rng.normal(0, 1, (2000, 20)))
    assert 0.3 <= analysis.pbo(noise) <= 0.7
    skill = noise.copy()
    skill[0] += 0.3                           # 第 0 列在每一段都明显更好
    assert analysis.pbo(skill) < 0.05


def test_random_portfolios_use_daily_pnl_per_million_and_match_bt_metrics():
    rng = np.random.default_rng(2)
    pnl = pd.DataFrame(rng.normal(300, 20_000, (len(DAYS), 4)), index=DAYS, columns=list("ABCD"))
    out = analysis.random_portfolios(pnl, 1e6, ks=[1, 4], draws=50)
    dpy = analysis.days_per_year(DAYS)
    single = out[out["k"] == 1].set_index("products")
    assert sorted(single.index) == list("ABCD")
    for p in "ABCD":
        assert single.loc[p, "mean_daily"] == pytest.approx(pnl[p].mean())
        assert single.loc[p, "sharpe"] == pytest.approx(bt.metrics(pnl[p], 1e6, dpy)["sharpe"])
        cum = pnl[p].cumsum().to_numpy()                                          # 回撤按元：累计盈亏离前高点（含 0）最远多少
        assert single.loc[p, "max_drawdown"] == pytest.approx((np.maximum.accumulate(np.r_[0, cum])[1:] - cum).max())
    full = out[out["k"] == 4].iloc[0]
    assert full["mean_daily"] == pytest.approx(pnl.mean(axis=1).mean())          # 组合 = 品种的平均
    assert full["std_daily"] == pytest.approx(pnl.mean(axis=1).std())


def test_theory_std_for_one_product_and_the_full_set():
    rng = np.random.default_rng(3)
    pnl = pd.DataFrame(rng.normal(0, 10_000, (len(DAYS), 3)), index=DAYS, columns=list("ABC"))
    theory = analysis.diversification_theory(pnl, 1e6, ks=[1, 3]).set_index("k")
    assert theory.loc[1, "theory_std"] == pytest.approx(np.sqrt(pnl.var().mean()))
    assert theory.loc[3, "theory_std"] == pytest.approx(pnl.mean(axis=1).std())


def test_half_year_periods_start_from_the_first_trading_day():
    days = pd.to_datetime(["2021-10-08", "2022-04-07", "2022-04-08", "2022-10-07", "2022-10-10"])
    assert analysis.half_year_periods(days).tolist() == [1, 1, 2, 2, 3]


def test_paired_tests_find_a_real_difference_and_not_noise():
    rng = np.random.default_rng(4)
    base = rng.normal(0, 10_000, 1200)
    noise = pd.DataFrame({n: base + rng.normal(0, 3_000, 1200) for n in range(1, 11)})
    _, overall = analysis.paired_tests(noise, ref=1, reps=500)
    assert overall["p_any"] > 0.05
    better = noise.copy()
    better[7] += 1_000                                                        # 第 7 列每天多赚 1000
    table, overall = analysis.paired_tests(better, ref=1, reps=500)
    assert overall["best"] == 7 and overall["p_best"] < 0.01
    assert table.loc[7, "p_single"] < 0.01


def test_daily_stats_match_bt_metrics():
    rng = np.random.default_rng(5)
    d = pd.DataFrame({"product": "X", "n": 6, "trading_day": DAYS, "pnl": rng.normal(100, 5_000, len(DAYS)),
                      "fee": 10.0, "slippage": 5.0})
    row = analysis.daily_stats(d).iloc[0]
    m = bt.metrics(d["pnl"], 1e6, analysis.days_per_year(DAYS))
    assert row["sharpe"] == pytest.approx(m["sharpe"])
    cum = d["pnl"].cumsum().to_numpy()
    assert row["max_drawdown"] == pytest.approx((np.maximum.accumulate(np.r_[0, cum])[1:] - cum).max())
    assert row["gross_pnl"] - row["total_pnl"] == pytest.approx(15.0 * len(DAYS))


def test_holding_days_merge_roll_continuations():
    days = pd.bdate_range("2024-01-01", periods=10)
    trades = pd.DataFrame({"product": "X", "n": 6, "segment_id": [1, 1, 2],
                           "entry_day": [days[0], days[3], days[5]], "exit_day": [days[3], days[5], days[9]]})
    out = analysis.holding_days(trades, days).iloc[0]
    assert out["avg_hold_days"] == pytest.approx((5 + 4) / 2)       # 段 1 从第 0 天到第 5 天，段 2 从第 5 天到第 9 天
