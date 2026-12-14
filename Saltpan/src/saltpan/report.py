"""测试 notebook 共用：读品种池与规格，把表写成 markdown。"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor

import pandas as pd

from .data import SALTPAN


def specs() -> list[dict]:
    """品种池里全部品种的 instrument.json（附 status）。"""
    config = json.loads((SALTPAN / "universe_config.json").read_text(encoding="utf-8"))
    return [json.loads((SALTPAN / p["folder"] / "instrument.json").read_text(encoding="utf-8")) | {"status": p["status"]}
            for p in config["products"]]


def md_table(frame: pd.DataFrame, index: bool = False) -> str:
    frame = frame.reset_index() if index else frame
    rows = [" | ".join(map(str, frame.columns)), " | ".join("---" for _ in frame.columns)]
    rows += [" | ".join("" if pd.isna(v) else str(v) for v in row) for row in frame.itertuples(index=False)]
    return "\n".join(f"| {r} |" for r in rows)


def pct(value: float, digits: int = 1) -> str:
    return "" if pd.isna(value) else f"{value * 100:.{digits}f}%"


def pmap(fn, items, workers: int = 2) -> list:
    """逐品种并行（进程池）。``fn`` 必须是 saltpan 里的模块级函数，各进程自己连 DuckDB；单品种约占 1GB 内存，机器只有 8GB，进程数不要超过 2。"""
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(fn, items))
