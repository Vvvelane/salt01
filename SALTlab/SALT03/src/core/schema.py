"""市场层的表结构（market 各模块之间的公共数据契约）。

时间列分两类：
- 时点（``bar_start``、``available_at`` 等）是带时区的 ``Asia/Shanghai`` 时间戳；
- ``trading_day`` 类列是交易所交易日，存为无时区的当日零点。
逻辑价格点 = (trading_day, bar_start, price_point)，``point_rank`` 是分钟内假设顺序 0–3。
"""

from __future__ import annotations

import pandas as pd

BAR = (
    "trading_day", "bar_start", "bar_end", "session_no", "session_start",
    "open", "high", "low", "close", "volume", "amount", "open_interest", "contract",
)
PATH = ("bar_index", *BAR, "segment_id", "cum_gap")
SEGMENTS = (
    "segment_id", "contract", "cum_gap",
    "first_bar_index", "last_bar_index", "start_trading_day", "end_trading_day",
)
DEPLOYMENT = (
    "trading_day", "mapped_contract", "mapping_status", "mapping_available_at",
    "contract", "deploy_status", "segment_id", "bar_count", "first_bar_start", "available_at",
)
ROLLS = (
    "roll_id", "effective_trading_day", "reference_trading_day", "old_contract", "new_contract",
    "ref_price_old", "ref_price_new", "roll_gap", "ref_new_day",
)
DAILY = (
    *DEPLOYMENT, "open", "high", "low", "close", "prev_close", "tr_rel", "ret",
)
def conform(frame: pd.DataFrame, columns: tuple[str, ...]) -> pd.DataFrame:
    """按契约排列列，多出的列保留在末尾。"""
    return frame[[*columns, *[c for c in frame.columns if c not in columns]]]
