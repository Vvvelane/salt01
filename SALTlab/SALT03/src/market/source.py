"""salt-data / SaltCore / Saltpan 的只读适配层：外部数据经这里读入，不直接拼接 salt-data 路径。

- 合约规格与交易时段来自 Saltpan（各品种 ``instrument.json``）；
- 单张合约的 1min 来自 SaltCore；
- 主力合约时间表 SaltCore 尚无公开入口，这里直接读已发布文件（``main_schedule``）。
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from saltcore import read_bars
from saltcore.features import GAP_MIN_INTERVAL
from saltcore.read._paths import product_path
from saltpan.sessions import NIGHT_FROM_HOUR

from core.config import SALT03_ROOT

SALTPAN_ROOT = SALT03_ROOT.parents[1] / "Saltpan"
UNIVERSE_FILE = "universe_config.json"
SCHEDULE_FILE = "5.主力合约时间表.csv"
RAW_COLUMNS = ["ts", "open", "high", "low", "close", "volume", "amount", "open_interest", "contract"]


@dataclass(frozen=True, slots=True)
class ContractSpec:
    """价格单位元数据（Saltpan instrument.json 的当前规则快照）。"""

    product_id: str
    tick_size: float
    multiplier: float
    currency: str
    price_unit: str

    @property
    def tick_value(self) -> float:
        return self.tick_size * self.multiplier


def _universe(saltpan_root: Path) -> list[dict]:
    payload = json.loads((saltpan_root / UNIVERSE_FILE).read_text(encoding="utf-8"))
    return payload["products"]


def instrument(product_id: str, saltpan_root: Path = SALTPAN_ROOT) -> dict:
    item = next((p for p in _universe(saltpan_root) if p["product_id"] == product_id), None)
    if item is None:
        raise KeyError(f"Saltpan universe 中没有 {product_id}")
    return json.loads((saltpan_root / item["folder"] / "instrument.json").read_text(encoding="utf-8"))


def contract_spec(product_id: str, saltpan_root: Path = SALTPAN_ROOT) -> ContractSpec:
    spec = instrument(product_id, saltpan_root)["contract"]
    return ContractSpec(product_id, float(spec["tick_size"]), float(spec["multiplier"]), "CNY", spec["quote_unit"])


def session_starts(product_id: str, saltpan_root: Path = SALTPAN_ROOT) -> tuple[int, ...]:
    """交易时段表（Saltpan instrument.json 的 ``sessions``）合并成"盘"后，各盘的开盘时刻（分钟，升序）。

    相邻时段间隔不超过 61 分钟算同一盘（10:15–10:30 小节休不算新盘），与 Saltpan / SaltCore 口径一致；
    夜盘开盘取前一日钟面，例如 21:00 → −180，日盘 09:00 → 540、13:30 → 810。
    表只有当前规则、没有历史版本；分盘只用开盘时刻，夜盘收盘时间历史上的变化不影响。
    """
    gap = GAP_MIN_INTERVAL.total_seconds() / 60
    clock = lambda text: int(text[:2]) * 60 + int(text[3:])
    starts, prev_end = [], None
    for item in instrument(product_id, saltpan_root)["sessions"]["values"]:
        start, end = clock(item["start_time"]), clock(item["end_time"]) + 1440 * item["end_day_offset"]
        if prev_end is None or (start - prev_end) % 1440 > gap:
            starts.append(start)
        prev_end = end
    return tuple(sorted(s - 1440 if s >= NIGHT_FROM_HOUR * 60 else s for s in starts))


def main_schedule(product_id: str, root: str | Path | None = None) -> pd.DataFrame:
    """主力合约时间表：每个交易日一行；``contract`` 为 ``最终代码``（REVIEW 状态为空），``status`` 为 ``状态``。"""
    path = product_path(product_id, root).parent / SCHEDULE_FILE
    raw = pd.read_csv(path, encoding="utf-8-sig", dtype=str)
    contract = raw["最终代码"].str.strip().str.upper()
    return pd.DataFrame(
        {
            "trading_day": pd.to_datetime(raw["时间"]),
            "contract": contract.where(contract.str.len() > 0),
            "status": raw["状态"].str.strip(),
        }
    ).sort_values("trading_day", ignore_index=True)


def contract_bars(contract: str, start: dt.date, end: dt.date, root: str | Path | None = None) -> pd.DataFrame:
    """单张合约的 1min 原始行情（``ts`` 为无时区北京时间、bar 起点标记）。"""
    try:
        frame = read_bars(contract=contract, start=start, end=end, freq="1min", root=root).one()
    except FileNotFoundError:
        return pd.DataFrame(columns=RAW_COLUMNS)
    return frame[RAW_COLUMNS]
