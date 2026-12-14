"""品种产物的位置与读取。产物由各品种 ``pipeline.ipynb`` 写入，src 不写文件。

``<交易所>/<品种>/outputs/<模块>/[<参数组或配置>/]``，每个文件夹一张 csv 加一个 ``params.json``：

    outputs/
    ├── market/                                     daily.csv（部署合约、日 OHLC、收益、TR、q、atr；含预热）、rolls.csv
    ├── es/                                         es.csv（ES0 全部候选；ES1 四个配置的 CUSUM 状态与事件标记）
    ├── gap/                                        gap.csv（首开盘、同合约前收盘、G_D、R_gap；不含 k_G）
    ├── label/L1_Dynamic_ATR/<Label 组>/            labels.csv（对全部 ES0 候选生成一次）
    └── event/<配置>/L1_Dynamic_ATR/<Label 组>/     events.csv（按配置组装：ES 选择 + Gap 资格 + Label）

CSV 中的时点带 +08:00 偏移；``*_day`` 列是交易日（无时区）。读回时按列名还原。
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from .config import SALT03_ROOT

TIMEZONE = "Asia/Shanghai"
TIME_COLUMNS = {
    "available_at", "mapping_available_at", "first_bar_start",
    "event_time", "entry_time", "label_start", "t1_vertical_bar", "t1_actual_bar",
}
FILES = {"market": ("daily", "rolls"), "es": ("es",), "gap": ("gap",), "label": ("labels",), "event": ("events",)}


def product_dir(product_id: str, root: Path = SALT03_ROOT) -> Path:
    """品种目录 ``<交易所>/<品种>``；目录名可带下划线后缀的标注（``<品种>_备注``）。"""
    exchange, code = product_id.split(".")
    for folder in (root / exchange).glob(f"{code}*"):
        if folder.name == code or folder.name.startswith(f"{code}_"):
            return folder
    return root / exchange / code


def label_set_name(k_l: float, horizon: int) -> str:
    return f"kL{k_l:.3g}_T{int(horizon)}"  # √2 → kL1.41


def output_dir(folder: Path, module: str, sub: str | None = None) -> Path:
    path = folder / "outputs" / module
    return path / sub if sub else path


def read_output(folder: Path, module: str, name: str | None = None, sub: str | None = None) -> pd.DataFrame:
    path = output_dir(folder, module, sub) / f"{name or FILES[module][0]}.csv"
    frame = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    for col in frame.columns:
        if col in TIME_COLUMNS:
            frame[col] = pd.to_datetime(frame[col], utc=True).dt.tz_convert(TIMEZONE)
        elif col.endswith("_day"):
            frame[col] = pd.to_datetime(frame[col])
    return frame


def read_params(folder: Path, module: str, sub: str | None = None) -> dict:
    return json.loads((output_dir(folder, module, sub) / "params.json").read_text(encoding="utf-8"))
