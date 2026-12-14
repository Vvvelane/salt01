"""由 1min 聚合的日级事实。

- ``daily_table``：每个交易日 D 只用当日部署合约 c_D 自身的行情：
  ``ret = C_D / C_{D-1} - 1``、``tr_rel = TR / C_{D-1}``，C_{D-1} 是 c_D 在前一交易日的最后收盘。
  前一交易日 c_D 没有行情或价格非正时保持缺失，不用其他合约替代分母。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.schema import DAILY, conform

from .bars import day_bounds


def daily_table(deployment: pd.DataFrame, bars: dict[str, pd.DataFrame]) -> pd.DataFrame:
    bounds = {c: day_bounds(f) for c, f in bars.items()}
    days = pd.DatetimeIndex(deployment["trading_day"])
    rows = []
    for i, item in enumerate(deployment.itertuples(index=False)):
        rec = {"open": np.nan, "high": np.nan, "low": np.nan, "close": np.nan, "prev_close": np.nan}
        if item.bar_count > 0:
            frame, b = bars[item.contract], bounds[item.contract]
            s, e = b[item.trading_day]
            day = frame.iloc[s:e]
            rec |= {"open": day["open"].iloc[0], "high": day["high"].max(), "low": day["low"].min(), "close": day["close"].iloc[-1]}
            prev = b.get(days[i - 1]) if i > 0 else None
            if prev is not None:
                rec["prev_close"] = frame["close"].iloc[prev[1] - 1]
        rows.append(rec)
    out = pd.concat([deployment.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    prev = out["prev_close"].where(out["prev_close"] > 0)
    tr = np.maximum.reduce([
        (out["high"] - out["low"]).to_numpy(),
        (out["high"] - prev).abs().to_numpy(),
        (out["low"] - prev).abs().to_numpy(),
    ])
    out["tr_rel"] = tr / prev
    out["ret"] = out["close"] / prev - 1
    return conform(out, DAILY)

