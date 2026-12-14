import numpy as np
import pandas as pd
import pytest

from saltcore import account

DAYS = pd.DatetimeIndex(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"])


def frames():
    pnl = pd.DataFrame({"A": [0.0, -30.0, -40.0, 50.0], "B": [0.0, 10.0, -50.0, 0.0]}, index=DAYS)
    exposure = pd.DataFrame({"A": [100.0, 100.0, -100.0, 0.0], "B": [-200.0, -200.0, -200.0, -200.0]}, index=DAYS)
    rates = pd.DataFrame({"A": 0.2, "B": 0.1}, index=DAYS)
    return pnl, exposure, rates


def test_equity_is_capital_plus_cumulative_pnl_and_margin_uses_absolute_exposure():
    pnl, exposure, rates = frames()
    t = account.track(pnl, exposure, rates, capital=200.0)
    assert t["equity"].tolist() == [200.0, 180.0, 90.0, 140.0]
    assert t["margin"].tolist() == pytest.approx([40.0, 40.0, 40.0, 20.0])       # 0.2×100 + 0.1×200；空仓不占
    assert t["available"].tolist() == pytest.approx([160.0, 140.0, 50.0, 120.0])
    assert t["gross"].tolist() == [300.0, 300.0, 300.0, 200.0]
    assert t["net"].tolist() == [-100.0, -100.0, -300.0, -200.0]
    assert t["leverage"].iloc[2] == pytest.approx(300 / 90)


def test_status_thresholds_and_negative_equity():
    pnl, exposure, rates = frames()
    t = account.track(pnl, exposure, rates, capital=50.0)                   # 权益 50, 30, −60, −10；第 1 天风险度正好 0.8
    assert t["status"].tolist() == ["危险", "追保", "穿仓", "穿仓"]
    assert np.isinf(t["risk"].iloc[2]) and np.isinf(t["leverage"].iloc[3])
    t = account.track(pnl, exposure, rates, capital=60.0)                   # 权益 60, 40, −50, 0 → 风险度 0.67, 1.0
    assert t["status"].tolist()[:2] == ["正常", "追保"]
    t = account.track(pnl, exposure, rates, capital=150.0)                  # 权益 150, 130, 40, 90 → 风险度 …, 1.0, 0.22
    assert t["status"].tolist() == ["正常", "正常", "追保", "正常"]
    t = account.track(pnl, exposure, rates, capital=155.0)                  # 第 3 天权益 45，风险度 0.89
    assert t["status"].iloc[2] == "危险"


def test_capital_needed_is_the_smallest_capital_that_avoids_each_status():
    pnl, exposure, rates = frames()
    t = account.track(pnl, exposure, rates, capital=1000.0)
    need = account.capital_needed(t, capital=1000.0)
    assert need == pytest.approx({"不穿仓": 110.0, "不追保": 150.0, "不危险": 160.0})
    for name, status in (("不追保", "追保"), ("不危险", "危险")):
        assert status not in account.track(pnl, exposure, rates, capital=need[name] + 1e-6)["status"].tolist()
    assert "追保" in account.track(pnl, exposure, rates, capital=need["不追保"] - 1)["status"].tolist()


def test_episodes_merge_consecutive_days_and_name_the_losers():
    pnl, exposure, rates = frames()
    t = account.track(pnl, exposure, rates, capital=55.0)                   # 权益 55, 35, −55, −5
    ep = account.episodes(t, pnl, lookback=1)
    assert len(ep) == 1
    row = ep.iloc[0]
    assert (row["start"], row["end"], row["days"], row["worst"]) == (DAYS[1], DAYS[3], 3, "穿仓")
    assert row["top_losers"].startswith("B ") and "A " in row["top_losers"]   # 窗口内 B 合计 −40、A −20，亏得多的在前


def test_missing_rate_on_a_held_day_is_an_error():
    pnl, exposure, rates = frames()
    rates.loc[DAYS[1], "A"] = np.nan
    with pytest.raises(ValueError):
        account.track(pnl, exposure, rates, capital=100.0)


def test_margin_rates_follow_json_pairs():
    items = {"X": {"margin_rate": [[0.1, "2024-01-03"], [0.15, "2024-01-05"]]}}
    r = account.margin_rates(items, DAYS)
    assert np.isnan(r.at[DAYS[0], "X"]) and r["X"].tolist()[1:] == [0.1, 0.1, 0.15]
