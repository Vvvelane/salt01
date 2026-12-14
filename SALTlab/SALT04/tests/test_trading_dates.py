"""交易日读取边界：周末夜盘、长假、换月收盘与回测末日。"""

from __future__ import annotations

import duckdb
import pandas as pd
import pytest
from saltcore import backtest as bt
from saltcore import clock, roll

from salt04 import run


@pytest.fixture
def market(tmp_path, monkeypatch):
    calendar = pd.to_datetime([
        "2024-09-26", "2024-09-27", "2024-09-30", "2024-10-08", "2024-10-09",
    ]).to_numpy(dtype="datetime64[ns]")
    stamps = pd.to_datetime([
        "2024-09-26 14:59", "2024-09-26 21:00", "2024-09-27 14:59",
        "2024-09-27 21:00", "2024-09-28 01:00", "2024-09-30 09:00", "2024-09-30 14:59",
        "2024-09-30 21:00", "2024-10-01 01:00", "2024-10-08 09:00", "2024-10-08 14:59",
        "2024-10-08 21:00",
    ])
    prices = [100.0 + i for i in range(len(stamps))]
    frame = pd.DataFrame({"时间": stamps, "合约代码": "AG2412"})
    for col in ("开盘价", "最高价", "最低价", "收盘价"):
        frame[col] = prices
    for col in ("成交量", "成交额", "持仓量"):
        frame[col] = 1.0
    market_dir = (tmp_path / "派生数据" / "SHFE-上海期货交易所" / "AG-白银" / "0.行情数据AG-白银")
    for kind in ("主要连续合约数据", "全部合约数据"):
        folder = market_dir / f"{kind}AG-白银" / "1min"
        folder.mkdir(parents=True)
        path = folder / "AG2412.parquet"
        duckdb.sql(f"COPY (SELECT * FROM frame) TO '{path}' (FORMAT PARQUET)")
    pd.DataFrame({"交易日期": pd.DatetimeIndex(calendar).strftime("%Y%m%d"),
                  "合约代码": "AG2412.SHF", "涨停价": 200.0, "跌停价": 50.0}).to_csv(
        market_dir.parent / "4.涨跌停价格.csv", index=False)
    monkeypatch.setenv("SALT_DATA_ROOT", str(tmp_path))
    monkeypatch.setattr(clock, "read_calendar", lambda: calendar)
    return calendar, frame


@pytest.mark.parametrize("day, expected", [
    ("2024-09-30", ["2024-09-27 21:00", "2024-09-28 01:00", "2024-09-30 09:00", "2024-09-30 14:59"]),
    ("2024-10-08", ["2024-09-30 21:00", "2024-10-01 01:00", "2024-10-08 09:00", "2024-10-08 14:59"]),
])
def test_read_keeps_the_whole_trading_day_and_excludes_the_next_night(market, day, expected):
    calendar, _ = market
    bars = clock.read_trading_bars(calendar, pd.Timestamp(day), pd.Timestamp(day), product="SHFE.AG")
    assert bars["ts"].tolist() == pd.to_datetime(expected).tolist()
    assert bars["trading_day"].eq(pd.Timestamp(day)).all()


@pytest.mark.parametrize("day, close", [("2024-09-30", 106.0), ("2024-10-08", 110.0)])
def test_roll_uses_the_new_contract_day_session_close(market, day, close):
    calendar, _ = market
    day = pd.Timestamp(day)
    main_daily = pd.DataFrame({"trading_day": [day], "close": [100.0]})
    changes = pd.DataFrame({"roll_day": [day], "old_contract": ["AG2406"], "new_contract": ["AG2412"]})
    out = roll.roll_closes(changes, main_daily, calendar)
    assert out.loc[0, "new_close"] == close
    assert out.loc[0, "gap"] == close - 100.0


@pytest.mark.parametrize("end", ["2024-09-30", pd.Timestamp("2024-09-30"), "2024-10-06"])
def test_load_end_is_a_trading_date_including_the_day_session(market, end):
    cfg = dict(run.CFG, n_grid=[1], warmup_days=0)
    data = run.load("SHFE.AG", start="2024-09-30", end=end, cfg=cfg)
    assert data.days.tolist() == [pd.Timestamp("2024-09-30")]
    assert data.daily.iloc[-1]["last_ts"] == pd.Timestamp("2024-09-30 14:59")
    assert len(data.points[pd.Timestamp("2024-09-30")][0]) == 16


def test_end_after_the_data_stops_at_the_last_trading_day_with_a_day_session(market):
    cfg = dict(run.CFG, n_grid=[1], warmup_days=0)
    data = run.load("SHFE.AG", start="2024-09-30", cfg=cfg)                 # 终点用 CFG 的 2026-09-30，数据没到
    # 最后一根是10月8日夜盘，属于10月9日；10月9日没有日盘，终点取10月8日。
    assert data.days[-1] == pd.Timestamp("2024-10-08")
    assert data.daily.iloc[-1]["trading_day"] == pd.Timestamp("2024-10-08")


def test_estimated_limit_of_the_new_contract_on_roll_day_uses_its_own_previous_close(market, tmp_path):
    calendar, _ = market
    daily = pd.DataFrame({"trading_day": pd.to_datetime(["2024-09-26", "2024-09-27", "2024-09-30"]),
                          "contract": "AG2406", "close": 50.0})
    rolls = pd.DataFrame({"roll_day": [pd.Timestamp("2024-09-30")], "old_contract": ["AG2406"],
                          "new_contract": ["AG2412"], "new_close": [106.0]})
    # 旧合约有限价（±10%），新合约换月日没有，要估算
    pd.DataFrame({"交易日期": ["20240927", "20240930"], "合约代码": "AG2406.SHF", "涨停价": 55.0, "跌停价": 45.0}).to_csv(
        tmp_path / "派生数据" / "SHFE-上海期货交易所" / "AG-白银" / "4.涨跌停价格.csv", index=False)
    days = pd.to_datetime(["2024-09-27", "2024-09-30"])
    out = run._limit_table("SHFE.AG", daily, rolls, bt.close_table(daily, rolls), days, calendar)
    row = out.set_index(["trading_day", "contract"]).loc[(pd.Timestamp("2024-09-30"), "AG2412")]
    assert row["estimated"]
    # AG2412 自己 9 月 27 日的收盘是 102，不是主连（AG2406）的 50
    assert row["limit_up"] == pytest.approx(102.0 * 1.1)
    assert row["limit_down"] == pytest.approx(102.0 * 0.9)
