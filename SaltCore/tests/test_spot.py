"""read_spot：用合成的 salt-data 目录检查读取与缺文件。"""

from __future__ import annotations

import pandas as pd

from saltcore import read_spot

HEADER = "合约代码,现货价格,近期合约期货代码,近期合约期货价格,主力合约期货代码,主力合约期货价格,近期合约基差,主力合约基差,近期合约基差比率,主力合约基差比率,时间\n"


def _product(tmp_path, rows: list[str] | None) -> str:
    folder = tmp_path / "派生数据" / "DCE-大连商品交易所" / "JM-焦煤"
    (folder / "0.行情数据JM-焦煤").mkdir(parents=True)
    if rows is not None:
        (folder / "3.现货日度.csv").write_text(HEADER + "".join(r + "\n" for r in rows), encoding="utf-8")
    return str(tmp_path)


def test_read_spot(tmp_path):
    root = _product(tmp_path, [
        "JM,1200,jm2501,1100,jm2505,1150,-100,-50,-0.08,-0.04,2025-01-03",
        "JM,1100,jm2501,1000,jm2505,1050,-100,-50,-0.09,-0.05,2025-01-02",
    ])
    out = read_spot("DCE.JM", root=root)
    assert out.columns.tolist() == ["trading_day", "spot_price"]
    assert out["trading_day"].tolist() == list(pd.to_datetime(["2025-01-02", "2025-01-03"]))
    assert out["spot_price"].tolist() == [1100.0, 1200.0]


def test_read_spot_without_file_returns_empty(tmp_path):
    out = read_spot("JM", root=_product(tmp_path, None))
    assert out.empty and out.columns.tolist() == ["trading_day", "spot_price"]
