"""事件组装：按配置把 ES 选择、Gap 资格与 Label 连成一张表。

| 配置 | 选择 |
|---|---|
| ``ES0_DailyAll`` | 全部 ES0 候选 |
| ``ES1_DailyClose_Fixed_<档>`` | ``fixed_<档>_event`` |
| ``ES1_DailyClose_Dynamic_ATR_<档>`` | ``atr_<档>_event`` |

档为 Dense / Balanced（``core.ES_TIERS``），列前缀见 ``es.ES1``。

``event_status``：eligible（R_gap ≤ k_G，R_gap 用品种自己的跳空尺度 G_D，k_G 由调用方给出）、excluded_gap、invalid_scale、invalid_data（没有合法首开盘或前收盘、没有下一交易日等）。
Gap 排除不影响 ES 的 Reset；被排除的候选保留记录，不进入之后的研究（其 Label 只作对比）。进入研究的样本 = eligible 且 ``label_status == ok``。
"""

from __future__ import annotations

import pandas as pd

from es import ES1
from gap import gap_eligible

SELECT = {"ES0_DailyAll": None} | {config: prefix for prefix, config in ES1.items()}
ES_COLUMNS = ["event_id", "instrument_id", "sampling_day", "event_time", "available_at", "sample_contract", "sample_close",
              "q", "atr"]
GAP_COLUMNS = ["event_id", "entry_day", "entry_contract", "entry_roll", "calendar_days", "entry_time", "entry_open",
               "prior_close_entry_contract", "gap_rel", "gap_scale", "gap_ratio", "gap_status"]
LABEL_COLUMNS = ["event_id", "label_status", "reference_price", "upper_barrier", "lower_barrier", "touch", "y", "ret",
                 "exit_gap", "t1_actual_bar", "start_clock", "t1_clock", "holding_days", "t1_open"]


def assemble(es: pd.DataFrame, gap: pd.DataFrame, labels: pd.DataFrame, config_id: str, k_g: float) -> pd.DataFrame:
    prefix = SELECT[config_id]
    rows = es if prefix is None else es[es[f"{prefix}_event"].astype(bool)]
    out = rows[ES_COLUMNS].copy()
    out.insert(2, "es_config_id", config_id)
    if prefix is None:
        out["event_direction"], out["cycle_id"], out["event_H"] = pd.NA, pd.NA, pd.NA
        out["s_plus"] = out["s_minus"] = pd.NA
    else:
        out["event_direction"] = rows[f"{prefix}_direction"].to_numpy()
        for col in ("cycle_id", "s_plus", "s_minus"):
            out[col] = rows[f"{prefix}_{col}"].to_numpy()
        out["event_H"] = rows[f"{prefix}_h"].to_numpy()
    out = out.merge(gap[GAP_COLUMNS], on="event_id", how="left", validate="one_to_one")
    eligible = gap_eligible(out, k_g)
    status = pd.Series("invalid_data", index=out.index)
    status[out["gap_status"].eq("invalid_scale")] = "invalid_scale"
    status[out["gap_status"].eq("ok")] = "excluded_gap"
    status[eligible] = "eligible"
    out["gap_eligible"], out["event_status"] = eligible, status
    return out.merge(labels[LABEL_COLUMNS], on="event_id", how="left", validate="one_to_one")
