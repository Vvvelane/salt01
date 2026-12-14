"""SALT04：N 根线参数稳健性回测。目的与实现见 SALT04/README.md。"""

from .run import CFG, backtest, load, save_outputs, stack

__all__ = ["CFG", "backtest", "load", "save_outputs", "stack"]
