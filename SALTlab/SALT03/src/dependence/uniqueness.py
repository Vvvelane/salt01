"""Sample Dependence：Label 区间的并发数与平均唯一性。

时间轴用交易日时钟（见 ``label.barrier``）：Label i 占据 [start_clock, t1_clock]，休市不计时间；
c(t) 是 t 时刻同时持有的 Label 数，ū_i = 区间内 1/c(t) 的时间平均，Σū 是冗余修正后的样本规模参考（不是严格独立的样本数）。

函数内部会自动只留下 ``event_status == eligible`` 且 ``label_status`` 为 ok 或 immature 的事件；
划分训练、验证和 Purge 应由调用方先做好。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

UNIQUENESS = ("event_id", "start_clock", "t1_clock", "t1_open", "span_days",
              "concurrency_mean", "concurrency_max", "avg_uniqueness", "n_overlap")


def uniqueness(events: pd.DataFrame) -> pd.DataFrame:
    used = events[events["event_status"].eq("eligible") & events["label_status"].isin(["ok", "immature"])
                  & events["t1_clock"].notna()]
    t0, t1 = used["start_clock"].to_numpy(dtype="float64"), used["t1_clock"].to_numpy(dtype="float64")
    if not len(used):
        return pd.DataFrame(columns=list(UNIQUENESS))
    grid = np.unique(np.r_[t0, t1])
    a, b = np.searchsorted(grid, t0), np.searchsorted(grid, t1)
    delta = np.zeros(len(grid), dtype="int64")
    np.add.at(delta, a, 1)
    np.add.at(delta, b, -1)
    c = np.cumsum(delta)[:-1]  # 第 k 段 [grid[k], grid[k+1]) 上的并发数
    width = np.diff(grid)
    inv = np.r_[0.0, np.cumsum(np.where(c > 0, width / np.maximum(c, 1), 0.0))]
    tot = np.r_[0.0, np.cumsum(c * width)]
    span = t1 - t0
    overlap = np.searchsorted(np.sort(t0), t1, side="left") - np.searchsorted(np.sort(t1), t0, side="right") - 1
    return pd.DataFrame({
        "event_id": used["event_id"].to_numpy(), "start_clock": t0, "t1_clock": t1,
        "t1_open": used["t1_open"].fillna(False).to_numpy(dtype=bool), "span_days": span,
        "concurrency_mean": (tot[b] - tot[a]) / span,
        "concurrency_max": [int(c[i:j].max()) for i, j in zip(a, b, strict=True)],
        "avg_uniqueness": (inv[b] - inv[a]) / span,
        "n_overlap": overlap,
    })
