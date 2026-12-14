"""账户层：沿用策略的成交和逐日盯市，改为追踪账户权益、保证金占用和风险度。与策略无关。

输入两张「交易日 × 品种」的表，都来自 ``backtest.daily_pnl``：逐日盈亏 ``pnl``（元，已扣手续费和滑点）
和收盘持仓货值 ``exposure``（元，带方向）；再加每个品种的保证金率和本金。一个账户里的全部品种共用一份本金。

    权益_t       = 本金 + 截至 t 的累计盈亏            （逐日盯市：浮盈浮亏每天计入权益）
    保证金占用_t  = Σ 保证金率 × |持仓货值_t|
    可用资金_t    = 权益_t − 保证金占用_t
    风险度_t      = 保证金占用_t ÷ 权益_t              （权益 ≤ 0 时记为无穷大）
    总货值_t      = Σ |持仓货值_t|，净货值_t = Σ 持仓货值_t，账户杠杆_t = 总货值_t ÷ 权益_t

状态按严重程度：穿仓（权益 ≤ 0）> 追保（风险度 ≥ 100%）> 危险（风险度 ≥ 80%）> 正常。
只记录，不强平、不补钱：之后的盈亏照策略原样继续，看的是「如果照做，账户会经历什么」。
价格用收盘价，与策略逐日盯市一致；交易所实际按结算价追保。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import value_on

STATUS = ["正常", "危险", "追保", "穿仓"]            # 由轻到重
DANGER, CALL = 0.8, 1.0
ACCOUNT_COLUMNS = ["trading_day", "pnl", "equity", "margin", "available", "risk", "gross", "net", "leverage", "status"]


def margin_rates(items: dict, days) -> pd.DataFrame:
    """每个交易日、每个品种的保证金率（交易日 × 品种）。

    现在按品种参数 json 的 ``margin_rate``（``[[值, 生效日], ...]``）取；以后改读交易所逐日数据时只改这里。
    """
    days = pd.DatetimeIndex(days)
    return pd.DataFrame({p: value_on(item["margin_rate"], days) for p, item in items.items()}, index=days)


def track(pnl: pd.DataFrame, exposure: pd.DataFrame, rates: pd.DataFrame, capital: float,
          danger: float = DANGER, call: float = CALL) -> pd.DataFrame:
    """一个账户逐日一行：``trading_day, pnl, equity, margin, available, risk, gross, net, leverage, status``。

    ``pnl``、``exposure`` 的行（交易日）和列（品种）必须一致；``rates`` 按它们对齐，有持仓的日子保证金率不能缺。
    """
    if not (pnl.index.equals(exposure.index) and list(pnl.columns) == list(exposure.columns)):
        raise ValueError("pnl 和 exposure 的交易日或品种不一致")
    if not capital > 0:
        raise ValueError("本金必须为正")
    r = rates.reindex(index=pnl.index, columns=pnl.columns)
    held = exposure.abs()
    if (r.isna() & (held > 0)).any().any():
        raise ValueError("有持仓的日子缺保证金率")
    margin = (held * r.fillna(0.0)).sum(axis=1)
    equity = capital + pnl.sum(axis=1).cumsum()
    gross = held.sum(axis=1)
    positive = equity > 0
    risk = np.where(positive, margin / equity.where(positive, 1.0), np.inf)
    leverage = np.where(positive, gross / equity.where(positive, 1.0), np.inf)
    status = np.select([~positive, risk >= call, risk >= danger], ["穿仓", "追保", "危险"], "正常")
    return pd.DataFrame({
        "trading_day": pnl.index, "pnl": pnl.sum(axis=1).to_numpy(), "equity": equity.to_numpy(),
        "margin": margin.to_numpy(), "available": (equity - margin).to_numpy(), "risk": risk,
        "gross": gross.to_numpy(), "net": exposure.sum(axis=1).to_numpy(), "leverage": leverage, "status": status,
    }, columns=ACCOUNT_COLUMNS)


def capital_needed(account: pd.DataFrame, capital: float, danger: float = DANGER, call: float = CALL) -> dict:
    """事后看，这条路径上「从不进入某个状态」至少要多少本金（元）。由账户表反推，不重跑。

        不穿仓：本金 > max(−累计盈亏)
        不追保：本金 ≥ max(保证金占用 − 累计盈亏)
        不危险：本金 ≥ max(保证金占用 ÷ 危险线 − 累计盈亏)
    只对这一条历史路径成立：大回撤如果早一点出现，需要的本金会更多。
    """
    cum = account["equity"].to_numpy() - capital
    m = account["margin"].to_numpy()
    return {"不穿仓": float(max((-cum).max(), 0.0)), "不追保": float(max((m - cum).max(), 0.0)),
            "不危险": float(max((m / danger - cum).max(), 0.0))}


def episodes(account: pd.DataFrame, pnl: pd.DataFrame | None = None, lookback: int = 5, top: int = 3) -> pd.DataFrame:
    """把连续的非「正常」交易日合成一段，每段一行：``start, end, days, worst, max_risk, min_equity``。

    给了逐品种盈亏 ``pnl``（交易日 × 品种）时，再加 ``top_losers``：从开始前 ``lookback`` 个交易日到段末，
    亏得最多的 ``top`` 个品种和金额（万元），用来看危险从哪里来。
    """
    cols = ["start", "end", "days", "worst", "max_risk", "min_equity", "top_losers"]
    bad = (account["status"] != "正常").to_numpy()
    if not bad.any():
        return pd.DataFrame(columns=cols)
    edges = np.flatnonzero(np.diff(np.r_[0, bad.astype(int), 0]))
    rank = {s: i for i, s in enumerate(STATUS)}
    rows = []
    for a, b in zip(edges[::2], edges[1::2]):                          # [a, b) 是一段连续的非正常日
        seg = account.iloc[a:b]
        row = {"start": seg["trading_day"].iloc[0], "end": seg["trading_day"].iloc[-1], "days": b - a,
               "worst": max(seg["status"], key=rank.get), "max_risk": float(seg["risk"].max()),
               "min_equity": float(seg["equity"].min()), "top_losers": ""}
        if pnl is not None:
            loss = pnl.iloc[max(a - lookback, 0):b].sum().sort_values().head(top)
            row["top_losers"] = "、".join(f"{p} {v / 1e4:+.0f}" for p, v in loss.items() if v < 0)
        rows.append(row)
    return pd.DataFrame(rows, columns=cols)
