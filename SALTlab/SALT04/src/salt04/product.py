"""品种层的线路：定义、每个持仓段在各线路的手数、指标、文件位置。生成过程写在各品种的 backtest.ipynb 里，一步一步调用这里和 ``sizing``。

信号只跑一次：``run_days`` 按 X0（``CFG["notional"]``）货值开理想手数（不取整），就是 ``base_ideal``；其余线路按持仓段换手数后重新逐日盯市。
线路 = 仓位规则 × 执行：

    仓位规则（每段货值）            执行
    orig    100 万（原始策略）        ideal  不取整
    base    X0                      ideal  不取整
    ts1     X0 × f       仓位·时序1   real   四舍五入、至少 1 手
    cs1     X0 × w       仓位·截面1
    ts1cs1  X0 × w × f   两者叠加

f、w 见 ``sizing``。原始策略用 orig（和 base 同一个规则，只是 X0 = 100 万），策略 Mom_N_pAll0–3 分别用 base、ts1、cs1、ts1cs1（见 ``scaffold.STRATEGIES``）。原始记录写在品种文件夹 ``<交易所>/<品种>/``：``fills.csv``、``trades.csv``（都是 base_ideal）。
后面 notebook 会读的整合文件写在同一个品种文件夹的 ``output/``（``output_dir``）：

    table/segments.csv   每个 (N, 持仓段)：开仓日、方向、开仓价、单手货值 L、m、f、w、每手盈亏，以及各线路的手数 lots_<线路>
    table/daily.csv      每个 (N, 交易日)：各线路的盈亏 pnl_<线路>、收盘持仓货值 exposure_<线路>（带方向）；base_ideal 另有手续费、滑点
    table/metrics.csv    每个 (线路, N)：总盈亏、成本前盈亏、成本、Sharpe、年化收益、最大回撤（都除以 X0）、年均交易次数
    table/prices.csv     主连收盘与回溯复权收盘
    account/account.csv  每个 (N, 交易日)：保证金率、各线路的保证金占用 margin_<线路> = 保证金率 × |货值|
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from saltcore import backtest as bt

from .analysis import days_per_year
from .run import CFG, SALT04_ROOT
from .sizing import round_lots

SIZING = {                      # 仓位规则: (说明, 每段货值相对 X0 的倍数)
    "orig": ("原始策略：每段 100 万（CFG['orig_notional']）", lambda s: np.full(len(s), CFG["orig_notional"] / CFG["notional"])),
    "base": ("等货值：X0", lambda s: np.ones(len(s))),
    "ts1": ("仓位·时序1：X0 × f", lambda s: s["f"].to_numpy()),
    "cs1": ("仓位·截面1：X0 × w", lambda s: s["w"].to_numpy()),
    "ts1cs1": ("时序1 + 截面1：X0 × w × f", lambda s: (s["w"] * s["f"]).to_numpy()),
}
EXECUTION = {"ideal": "不取整", "real": "四舍五入、至少 1 手"}
ROUTES = {f"{k}_{e}": f"{v[0]}，{EXECUTION[e]}" for k, v in SIZING.items() for e in EXECUTION}
BASE = "base_ideal"             # run_days 原样的那条线路


def route_capital(route: str) -> float:
    """这条线路单个品种的本金（指标的分母）：orig 是 CFG['orig_notional']，其余是 X0。"""
    return CFG["orig_notional"] if route.startswith("orig") else CFG["notional"]


def route_lots(seg: pd.DataFrame) -> pd.DataFrame:
    """每个持仓段在各线路的手数（以 segment_id 为索引）。``seg`` 要有 run_days 的理想手数 ``lots``、波动倍数 ``f``、截面权重 ``w``。"""
    q = seg["lots"].to_numpy(dtype="float64")                         # run_days 的理想手数 = X0 ÷ L
    lots = {}
    for k, (_, mult) in SIZING.items():
        ideal = q * mult(seg)
        lots[f"{k}_ideal"], lots[f"{k}_real"] = ideal, round_lots(ideal)
    return pd.DataFrame(lots, index=seg["segment_id"])[list(ROUTES)]


def route_metrics(daily: pd.DataFrame, capital: float, n_segments: int, days) -> dict:
    """一条线路的逐日盯市（``backtest.daily_pnl`` 的输出）在固定本金下的指标：
    总盈亏、成本前盈亏、成本、Sharpe、年化收益、最大回撤（前高含起点 0，÷ 本金）、回撤金额、年均交易次数。"""
    p = daily["pnl"]
    m = bt.metrics(p.reset_index(drop=True), capital, days_per_year(days))
    cum = p.cumsum().to_numpy()
    drawdown = float((np.maximum.accumulate(np.r_[0.0, cum])[1:] - cum).max())
    years = len(days) / days_per_year(days)
    cost = float((daily["fee"] + daily["slippage"]).sum())
    return {"total_pnl": float(p.sum()), "gross_pnl": float(p.sum()) + cost, "cost": cost, "sharpe": m["sharpe"],
            "annual_return": m["annual_return"], "max_drawdown": drawdown / capital, "max_drawdown_cny": drawdown,
            "trades_per_year": n_segments / years}


def folder(product: str) -> Path:
    """品种文件夹 <交易所>/<品种>/。"""
    exchange, code = product.split(".")
    return SALT04_ROOT / exchange / code


def output_dir(product: str) -> Path:
    """品种的产出 <交易所>/<品种>/output/（table/、account/）。"""
    return folder(product) / "output"
