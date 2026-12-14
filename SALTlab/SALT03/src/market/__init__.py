"""行情、交易日历、主力映射、换月与价格视图——ES / Gap / Label 共用的唯一底层。"""

from .bars import day_bounds, logical_points, normalize, session_clock
from .clock import delivery_times, product_calendar, to_ns
from .contracts import deploy, load_bars, mapping_table, read_spans, roll_table
from .daily import daily_table
from .path import build_path, offset_array, segment_offsets
from .prepare import Market, prepare_market
from .scale import daily_scales, fixed_q, trailing_median
from .source import ContractSpec, contract_spec, instrument

__all__ = [
    "ContractSpec",
    "Market",
    "build_path",
    "contract_spec",
    "daily_scales",
    "daily_table",
    "day_bounds",
    "delivery_times",
    "deploy",
    "fixed_q",
    "instrument",
    "load_bars",
    "logical_points",
    "mapping_table",
    "normalize",
    "offset_array",
    "prepare_market",
    "product_calendar",
    "read_spans",
    "roll_table",
    "segment_offsets",
    "session_clock",
    "to_ns",
    "trailing_median",
]
