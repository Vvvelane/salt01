"""Gap Filter：首开盘跳空比值 R_gap；k_G 只在事件组装时使用。"""

from .first_open import first_open, gap_eligible, opening_clocks

__all__ = ["first_open", "gap_eligible", "opening_clocks"]
