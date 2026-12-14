"""single_side 与 read_totals：用合成数据检查口径统一与全合约求和。"""

from __future__ import annotations

import duckdb
import pandas as pd
import pytest

from saltcore import read_totals, single_side


def _frame(product_id: str) -> pd.DataFrame:
    return pd.DataFrame({
        "ts": pd.to_datetime(["2019-12-31", "2020-01-02"]),
        "volume": [200.0, 100.0],
        "amount": [2000.0, 1000.0],
        "open_interest": [400.0, 200.0],
        "product_id": product_id,
    })


@pytest.mark.parametrize("product_id", ["SHFE.CU", "DCE.I", "CZCE.SR", "INE.SC"])
def test_single_side_halves_double_counted_exchanges_before_2020(product_id):
    out = single_side(_frame(product_id))
    assert out["volume"].tolist() == [100.0, 100.0]
    assert out["amount"].tolist() == [1000.0, 1000.0]
    assert out["open_interest"].tolist() == [200.0, 200.0]


@pytest.mark.parametrize("product_id", ["CFFEX.IF", "GFEX.SI"])
def test_single_side_leaves_single_counted_exchanges(product_id):
    frame = _frame(product_id)
    pd.testing.assert_frame_equal(single_side(frame), frame)


def test_single_side_does_not_modify_input_and_accepts_tz_aware_time():
    frame = _frame("DCE.I").drop(columns="product_id")
    frame["ts"] = frame["ts"].dt.tz_localize("Asia/Shanghai")
    out = single_side(frame, product_id="DCE.I")
    assert frame["volume"].tolist() == [200.0, 100.0]
    assert out["volume"].tolist() == [100.0, 100.0]


def test_single_side_requires_product_id():
    with pytest.raises(ValueError):
        single_side(_frame("DCE.I").drop(columns="product_id"))


def _write_daily(folder, contract: str, rows: list[tuple[str, float, float, float]]) -> None:
    frame = pd.DataFrame(rows, columns=["时间", "成交量", "成交额", "持仓量"])
    frame["时间"] = pd.to_datetime(frame["时间"])
    for col in ("开盘价", "最高价", "最低价", "收盘价"):
        frame[col] = 100.0
    path = folder / f"{contract}.parquet"
    duckdb.sql(f"COPY (SELECT * FROM frame) TO '{path}' (FORMAT PARQUET)")


def test_read_totals_sums_all_contracts_after_unifying_units(tmp_path):
    folder = (tmp_path / "派生数据" / "DCE-大连商品交易所" / "I-铁矿石" / "0.行情数据I-铁矿石"
              / "全部合约数据I-铁矿石" / "daily")
    folder.mkdir(parents=True)
    _write_daily(folder, "I2001", [("2019-12-31", 200, 2000, 400), ("2020-01-02", 60, 600, 120)])
    _write_daily(folder, "I2005", [("2019-12-31", 100, 1000, 200), ("2020-01-02", 90, 900, 180)])

    out = read_totals(product="DCE.I", root=tmp_path)
    assert out.columns.tolist() == ["ts", "product_id", "volume", "amount", "open_interest", "contracts"]
    assert out["product_id"].unique().tolist() == ["DCE.I"]
    assert out["volume"].tolist() == [150.0, 150.0]
    assert out["open_interest"].tolist() == [300.0, 300.0]
    assert out["contracts"].tolist() == [2, 2]

    raw = read_totals(product="DCE.I", root=tmp_path, single_side=False)
    assert raw["volume"].tolist() == [300.0, 150.0]
