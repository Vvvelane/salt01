"""固定约定：``config/afml_part1_v8.json``（行情、尺度、研究品种与时间划分）。

可调参数（k_E、k_G、k_L、T）不在这里，写在各品种 ``pipeline.ipynb`` 第一格，随产物写入 ``params.json``。
以 ``_`` 开头的键是说明，读取时去掉。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

SALT03_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = SALT03_ROOT / "config"
DEFAULT_CONFIG = CONFIG_DIR / "afml_part1_v8.json"
CODE_VERSION = "v8.5-2"
ES_TIERS = ("Dense", "Balanced")  # ES1 的两档 k_E：Dense 多样本、Balanced 均衡（取值在 pipeline.ipynb 第一格）
CONFIGS = ("ES0_DailyAll", *(f"ES1_DailyClose_{m}_{t}" for m in ("Fixed", "Dynamic_ATR") for t in ES_TIERS))
LABEL_TYPE = "L1_Dynamic_ATR"  # 唯一的 Label 类型（2026-12-10 固定）：B = k_L·O·Q^ATR_D；产物在 label/<LABEL_TYPE>/<Label 组>/


def _strip(value):
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if not k.startswith("_")}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def load_config(path: str | Path | None = None) -> dict:
    return _strip(json.loads(Path(path or DEFAULT_CONFIG).read_text(encoding="utf-8")))


def products(cfg: dict) -> list[str]:
    """研究品种。"""
    return list(cfg["scope"]["products"])


def window(cfg: dict, calendar) -> dict:
    """品种的时间划分；``calendar`` 是品种交易日历（主力合约时间表的日期，升序）。

    - ``start``：Development 起点 = Hold-out 起点往前 ``stats_years`` 年。事件（ES、Gap、Label、Event）从这里开始，
      更早的市场对现在未必有用，所以不出事件。起点之前不足 ``min_warmup_days`` 个交易日的品种（上市晚），
      起点推到第 ``min_warmup_days`` + 1 个交易日，保证预热至少这么多天；
    - ``warm_start``：预热起点 = ``start`` 往前 ``stats_years`` 年，上市更晚的实际从上市第一天起。预热数据只作历史：
      q、atr 的 EWM 预热，Q_D、G_D 的五年滚动中位数，以及之后特征的回看窗口；不出事件，不计入样本与统计；
    - ``holdout_start``：Hold-out 起点（含）；``end``：数据末日（含）。
    """
    scope = cfg["scope"]
    years = pd.DateOffset(years=scope["stats_years"])
    holdout = pd.Timestamp(scope["holdout_start"])
    days = pd.DatetimeIndex(np.asarray(calendar, dtype="datetime64[ns]"))
    start = holdout - years
    n = scope["min_warmup_days"]
    if days.searchsorted(start) < n:
        start = days[n]
    return {"warm_start": start - years, "start": start, "holdout_start": holdout, "end": pd.Timestamp(scope["data_end"])}


def period(days: pd.Series, w: dict) -> pd.Series:
    """每个交易日属于 预热 / Development / Hold-out（``window``）。"""
    d = pd.to_datetime(days)
    return pd.Series(np.where(d >= w["holdout_start"], "Hold-out", np.where(d >= w["start"], "Development", "预热")),
                     index=days.index, name="段")
