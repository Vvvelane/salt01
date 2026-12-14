"""品种日级合计：同一品种当天全部真实合约的成交量、成交额、持仓量之和。

主连或部署合约的量在换月前后会因为交易从旧合约搬到新合约而塌陷；搬仓发生在品种内部，
全部合约相加后总量不受影响，是成交量与持仓的连续序列。数据来自全部合约日线（不含主连、指数）。
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ._time import TimeLike
from .bars import read_bars
from .units import single_side as to_single_side

TOTAL_COLUMNS = ["ts", "product_id", "volume", "amount", "open_interest", "contracts"]


def read_totals(
    *,
    product: str,
    start: TimeLike = None,
    end: TimeLike = None,
    start_year: int | None = None,
    single_side: bool = True,
    root: str | Path | None = None,
) -> pd.DataFrame:
    """读取一个品种的日级合计，每个交易日一行。

    ``volume`` / ``amount`` / ``open_interest`` 为当天该品种全部合约之和；``contracts`` 为当天有日线记录的合约数。
    ``single_side=True``（默认）先按 :func:`single_side` 把 2020 年以前的双边口径统一为单边，再求和。
    ``ts`` 为交易日（日线文件的日期）。
    """
    frame = read_bars(
        product=product, kind="all", freq="daily", start=start, end=end, start_year=start_year, root=root
    ).one()
    if frame.empty:
        return pd.DataFrame(columns=TOTAL_COLUMNS)
    if single_side:
        frame = to_single_side(frame)
    sums = frame.groupby("ts")[["volume", "amount", "open_interest"]].sum(min_count=1)
    sums["contracts"] = frame.groupby("ts")["contract"].size()
    sums.insert(0, "product_id", frame["product_id"].iloc[0])
    return sums.reset_index()[TOTAL_COLUMNS]
