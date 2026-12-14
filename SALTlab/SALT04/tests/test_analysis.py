"""组合逐日盈亏、组合汇总的计数口径（换月续接只算一笔、成交分类）；成交的估算限价标注。"""

import pandas as pd
import pytest

from salt04 import analysis, run


@pytest.fixture
def tables():
    daily = pd.DataFrame([
        ("A", 6, "2020-12-31", 100.0, 1.0, 0.5, 1, 1e6),
        ("A", 6, "2021-01-04", -50.0, 0.0, 0.0, 1, 1e6),
        ("B", 6, "2020-12-31", 0.0, 0.0, 0.0, 0, 0.0),
        ("B", 6, "2021-01-04", 30.0, 2.0, 1.0, -1, -1e6),
    ], columns=["product", "n", "trading_day", "pnl", "fee", "slippage", "position", "exposure"])
    daily["trading_day"] = pd.to_datetime(daily["trading_day"])
    trades = pd.DataFrame({"product": ["A", "A", "B"], "n": 6, "segment_id": [1, 1, 1]})   # A 的第 1 段被换月切成两行
    fills = pd.DataFrame({"n": 6, "fill_type": ["open", "delay", "normal"]})
    return {"daily": daily, "trades": trades, "fills": fills}


def test_portfolio_daily_adds_products_on_the_same_day(tables):
    port = analysis.portfolio_daily(tables["daily"])
    assert port["pnl"].tolist() == [100.0, -20.0]
    assert port["fee"].tolist() == [1.0, 2.0]
    assert port["slippage"].tolist() == [0.5, 1.0]


def test_summary_counts_roll_continuations_once_and_fill_types(tables):
    row = analysis.summary(tables).set_index("n").loc[6]
    years = 2 / analysis.days_per_year(tables["daily"]["trading_day"].unique())
    assert row["trades_per_year"] * years == pytest.approx(2)
    assert row["total_pnl"] == 80.0
    assert row["gross_pnl"] == pytest.approx(84.5)                  # 加回手续费 3 和滑点 1.5
    assert row["max_drawdown"] == 20.0                               # 累计 100 → 80
    assert (row["open_fills"], row["delay_fills"]) == (1, 1)


def test_trades_per_year_by_product(tables):
    days = pd.DatetimeIndex(tables["daily"]["trading_day"].unique())
    per = analysis.trades_per_year(tables["trades"], days).set_index("product")
    years = 2 / analysis.days_per_year(days)
    assert (per["trades_per_year"] * years).tolist() == pytest.approx([1, 1])


def test_fills_are_marked_when_the_limit_of_that_day_and_contract_is_estimated():
    day = pd.Timestamp("2024-10-08")
    fills = pd.DataFrame({"trading_day": day, "contract": ["A", "B", "C"]})
    limits = pd.DataFrame({"trading_day": [day, day], "contract": ["A", "B"], "limit_up": [100.0, 120.0],
                           "limit_down": [80.0, 90.0], "estimated": [False, True]})
    out = run._flag_limits(fills, limits)
    assert out["limit_estimated"].tolist() == [False, True, False]


def test_product_evaluation_is_relative_to_each_products_own_capital(tables):
    per = analysis.evaluate(tables["daily"], tables["trades"], 1_000_000).set_index("product")
    years = 2 / analysis.days_per_year(tables["daily"]["trading_day"].unique())
    assert per.loc["A", "annual_return"] * years * 1_000_000 == pytest.approx(50)
    assert per.loc["A", "max_drawdown"] == pytest.approx(50 / 1_000_000)          # 回撤金额 ÷ 固定本金，不是 ÷ 前高净值
    assert (per["trades_per_year"] * years).tolist() == pytest.approx([1, 1])
