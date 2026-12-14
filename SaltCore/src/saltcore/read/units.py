"""成交量口径统一：2020-01-01 起上期所、大商所、郑商所、能源中心由双边统计改为单边统计。

这四个交易所 2020 年以前公布的 Volume、Amount、Open Interest 是双边口径（买卖各算一次），数值是单边的两倍；
中金所一直是单边，广期所 2022 年上市时已是单边。持仓是存量，2019-12-31 → 2020-01-02 一夜减半即为证据。
"""

from __future__ import annotations

import pandas as pd

SINGLE_SIDE_FROM = pd.Timestamp("2020-01-01")
DOUBLE_COUNTED_EXCHANGES = frozenset({"SHFE", "DCE", "CZCE", "INE"})
SIDE_COLUMNS = ("volume", "amount", "open_interest")


def single_side(
    frame: pd.DataFrame,
    *,
    product_id: str | None = None,
    time_col: str = "ts",
) -> pd.DataFrame:
    """返回新 DataFrame：2020-01-01 之前双边统计的 volume / amount / open_interest 除以 2。

    交易所取 ``product_id`` 列（``EXCHANGE.CODE``）；表里没有这一列时用参数 ``product_id``。
    ``time_col`` 可以是无时区（按北京时间理解）或带时区的时间。不在表里的量列直接跳过。
    2019-12-31 收盘到 2020-01-02 开盘之间没有交易，按时点切分与按交易日切分结果相同。
    """
    if product_id is None and "product_id" not in frame.columns:
        raise ValueError("表里没有 product_id 列时必须传入 product_id")
    out = frame.copy()
    ids = out["product_id"] if product_id is None else pd.Series(product_id, index=out.index)
    exchange = ids.astype(str).str.split(".").str[0].str.upper()
    ts = pd.to_datetime(out[time_col])
    cutoff = SINGLE_SIDE_FROM if ts.dt.tz is None else SINGLE_SIDE_FROM.tz_localize("Asia/Shanghai")
    mask = (exchange.isin(DOUBLE_COUNTED_EXCHANGES) & (ts < cutoff)).to_numpy()
    columns = [c for c in SIDE_COLUMNS if c in out.columns]
    if mask.any() and columns:
        out[columns] = out[columns].astype("float64")
        out.loc[mask, columns] = out.loc[mask, columns] * 0.5
    return out
