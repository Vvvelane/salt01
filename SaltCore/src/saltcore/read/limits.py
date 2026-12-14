"""交易所每日公布的涨跌停价：salt-data 每个品种的 ``4.涨跌停价格.csv``。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ._paths import product_path

LIMITS_FILE = "4.涨跌停价格.csv"
COLUMNS = ["trading_day", "contract", "limit_up", "limit_down"]


def read_limits(product: str, root: str | Path | None = None) -> pd.DataFrame:
    """每个 (交易日, 合约) 一行：``trading_day, contract, limit_up, limit_down``。

    没有这份数据的品种返回空表，缺的日子和合约就是没有这一行，不补、不估。
    涨停价不高于跌停价、或价格非正的行是源数据错误，两列都置为 NaN，行保留。
    """
    path = product_path(product, root).parent / LIMITS_FILE
    if not path.is_file():
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.read_csv(path, usecols=["交易日期", "合约代码", "涨停价", "跌停价"]).rename(columns={
        "交易日期": "trading_day", "合约代码": "contract", "涨停价": "limit_up", "跌停价": "limit_down",
    })
    frame["trading_day"] = pd.to_datetime(frame["trading_day"].astype(str), format="%Y%m%d")
    frame["contract"] = frame["contract"].str.split(".").str[0].str.upper()
    frame = frame.drop_duplicates(["trading_day", "contract"]).sort_values(["trading_day", "contract"], ignore_index=True)
    bad = ~((frame["limit_up"] > 0) & (frame["limit_down"] > 0) & (frame["limit_up"] > frame["limit_down"]))
    frame.loc[bad, ["limit_up", "limit_down"]] = float("nan")
    return frame[COLUMNS]
