"""SALT04 参数结果；只读取保存的指标，不运行回测。"""

from __future__ import annotations

import pandas as pd
from fastapi import APIRouter

from .research import WORKSPACE, read_json, records

router = APIRouter(prefix="/api/salt04")
SALT04 = WORKSPACE / "SALTlab/SALT04"
ROUTE = "base_ideal"            # SALT04 的基准理想线路：每个持仓段 100 万 ÷ 单手货值，不取整（见 SALT04 product.py）
INSTRUMENTS = SALT04 / "trading_costs.json"
METRICS = ["sharpe", "annual_return", "max_drawdown"]


def _metrics(product: str):
    """一个品种的 <交易所>/<品种>/output/table/metrics.csv。"""
    exchange, code = product.split(".")
    return SALT04 / exchange / code / "output" / "table" / "metrics.csv"


def _metric_files(instruments: dict) -> dict:
    return {product: path for product in instruments if (path := _metrics(product)).is_file()}


def available_products() -> set[str]:
    """Products listed in SALT04 with saved parameter metrics."""
    return set(_metric_files(read_json(INSTRUMENTS)))


def _read(product: str, path) -> pd.DataFrame:
    """一个品种 metrics.csv 里 ROUTE 线路的各 N。"""
    frame = pd.read_csv(path, usecols=["route", "n", *METRICS])
    return frame[frame["route"] == ROUTE].drop(columns="route").assign(product=product)


@router.get("")
def parameters() -> dict:
    instruments = read_json(INSTRUMENTS)
    frames = [_read(product, path) for product, path in _metric_files(instruments).items()]
    table = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["product", "n", *METRICS])
    available = set(table["product"])
    # 沿用品种配置的顺序，保持各图的品种轴一致。
    products = [
        {"id": product, "code": product.split(".")[1], "name": item["name_cn"]}
        for product, item in instruments.items() if product in available
    ]
    return {
        "source": "SALT04",
        "products": products,
        "ns": sorted(int(n) for n in table["n"].unique()),
        "rows": records(table.sort_values(["product", "n"])),
    }
