"""Contract sizes, price ticks and dated cost assumptions for manual replay."""
from __future__ import annotations

import math
import re
from functools import lru_cache

import pandas as pd
from saltcore import read_contracts
from saltcore.read._paths import contract_info_file

from .parameters import INSTRUMENTS
from .research import read_json


def _positive(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def rules_for(product: str) -> dict:
    try:
        info = contract_info_file(product)
    except FileNotFoundError:
        info = None
    return _rules(product, str(info), info.stat().st_mtime_ns if info else 0,
                  INSTRUMENTS.stat().st_mtime_ns if INSTRUMENTS.is_file() else 0)


@lru_cache(maxsize=128)
def _rules(product: str, info_path: str, info_revision: int, cost_revision: int) -> dict:
    specs = {}
    if info_revision:
        for row in read_contracts(product=product).to_dict("records"):
            match = re.match(r"\s*(\d+(?:\.\d+)?)", str(row.get("最小报价单位说明", "")))
            size = _positive(row.get("合约乘数")) or _positive(row.get("交易单位(每手)"))
            spec = {"tick": _positive(match[1]) if match else None, "multiplier": size}
            for code in (row.get("合约代码"), row.get("交易标识")):
                if pd.notna(code):
                    specs[str(code).split(".")[0].upper()] = spec
    history = read_json(INSTRUMENTS).get(product, {}) if cost_revision else {}
    return {"contracts": specs, **{
        key: sorted(history.get(key, []), key=lambda pair: pair[1])
        for key in ("tick", "multiplier", "fee_rate", "slippage_ticks")
    }}
