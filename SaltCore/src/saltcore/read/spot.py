"""日度现货参考价：salt-data 每个品种的 ``3.现货日度.csv``（生意社，经 AKShare 入库）。"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ._paths import product_path

SPOT_FILE = "3.现货日度.csv"
COLUMNS = ["trading_day", "spot_price"]


def read_spot(product: str, root: str | Path | None = None) -> pd.DataFrame:
    """每个日期一行：``trading_day, spot_price``，按日期升序。

    没有现货数据的品种返回空表，缺的日子就是没有这一行，不补、不估。
    只有日期；生意社每日现期表页面标注的时间为当日 16:30。单位与期货报价一致，但规格不一定相同（如 FU 油品不同、I 现货为湿吨、SH 现货为未折百的液碱）。
    """
    path = product_path(product, root).parent / SPOT_FILE
    if not path.is_file():
        return pd.DataFrame(columns=COLUMNS)
    frame = pd.read_csv(path, usecols=["时间", "现货价格"]).rename(columns={"时间": "trading_day", "现货价格": "spot_price"})
    frame["trading_day"] = pd.to_datetime(frame["trading_day"], format="%Y-%m-%d")
    return frame.sort_values("trading_day", ignore_index=True)[COLUMNS]
