"""Label：从下一交易日首开盘起的对称 Triple Barrier（L1 Dynamic ATR，尺度 Q^ATR_D）。"""

from .barrier import LABELS, triple_barrier

__all__ = ["LABELS", "triple_barrier"]
