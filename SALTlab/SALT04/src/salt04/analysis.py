"""评估与检验：都从逐日盯市 daily 算，以元为准；评价区间是 26 个品种相同的 5 年（2021-10-08–2026-09-30）。

1. 每日盈亏：逐日盯市盈亏（已扣手续费和滑点，空仓为 0）；成本前 = 加回手续费和滑点。组合 = 各品种同一交易日相加。
2. 指标：总盈亏、日均、日标准差、最大回撤（累计盈亏相对前高点，元）；Sharpe = 日均 / 日标准差 × √每年交易日数，只是换个尺度。
3. 时间节点用半年：从评价区间第一个交易日起每满半年一段。
"""

from __future__ import annotations

import itertools
import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter
from saltcore import backtest as bt


def days_per_year(days) -> float:
    """区间内平均每年的交易日数（约 243）。"""
    days = pd.DatetimeIndex(days)
    return len(days) / ((days[-1] - days[0]).days / 365.25)


def evaluate(daily: pd.DataFrame, trades: pd.DataFrame, capital: float, by=("product", "n")) -> pd.DataFrame:
    """相对本金的指标，每组一行：sharpe、annual_return（总盈亏 / 本金 / 年数）、max_drawdown（累计盈亏从前高回落的
    最大金额 / 本金，前高含起点 0）、trades_per_year。单品种 ``metrics.csv`` 里的前三列给 Recipe 参数页用。

    回撤和年化收益用同一个固定本金做分母：回测每笔固定货值、不复利，赚到的钱不会加大仓位。
    不用 ``bt.metrics`` 的 max_drawdown：那是按净值前高算的账户口径，赚过钱以后分母变大，同样的回撤金额显得更小。"""
    by = list(by)
    days = pd.DatetimeIndex(np.sort(daily["trading_day"].unique()))
    dpy = days_per_year(days)
    pnl = daily.groupby([*by, "trading_day"], sort=True)["pnl"].sum()

    def one(p: pd.Series) -> pd.Series:
        m = bt.metrics(p, capital, dpy)
        cum = p.cumsum().to_numpy()
        drawdown = float((np.maximum.accumulate(np.r_[0.0, cum])[1:] - cum).max())
        return pd.Series({"sharpe": m["sharpe"], "annual_return": m["annual_return"], "max_drawdown": drawdown / capital})

    out = pnl.groupby(level=by).apply(one).unstack()
    out = out.reset_index().merge(trades_per_year(trades, days, by), on=by)
    return out[[*by, "sharpe", "annual_return", "max_drawdown", "trades_per_year"]]


def plot_heatmap(ax, grid: pd.DataFrame, title: str, diverging: bool, percent: bool = False, annotate: bool = False) -> None:
    """``grid`` 每行一个品种或时间段、每列一个 N 的热力图。

    有正有负（Sharpe、收益）时以 0 为中点，红正蓝负；只有大小（回撤、交易次数）时单色由浅到深。
    """
    values = grid.to_numpy(dtype="float64")
    lim = np.nanmax(np.abs(values))
    if diverging:
        im = ax.imshow(values, cmap="RdBu_r", vmin=-lim, vmax=lim, aspect="auto")
    else:
        im = ax.imshow(values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(grid.shape[1]), grid.columns, fontsize=8)
    ax.set_yticks(range(grid.shape[0]), grid.index, fontsize=8)
    ax.set_title(title)
    ax.set_xlabel("N")
    ax.figure.colorbar(im, ax=ax, format=PercentFormatter(1) if percent else None)
    if annotate:                                     # 百分比标整数 %，其余保留一位小数；都不显示 -0
        for (i, j), v in np.ndenumerate(values):
            if np.isfinite(v):
                label = f"{round(v * 100)}%" if percent else f"{round(v, 1) + 0.0:.1f}"
                ax.text(j, i, label, ha="center", va="center", fontsize=7,
                        color="white" if abs(v) > 0.6 * lim else "black")


def portfolio_daily(daily: pd.DataFrame) -> pd.DataFrame:
    """每个 (n, 交易日) 一行：各品种当天的盈亏、手续费、滑点相加（元）。"""
    return daily.groupby(["n", "trading_day"], sort=True)[["pnl", "fee", "slippage"]].sum().reset_index()


def summary(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """组合每个 N 一行：各品种逐日盈亏相加后的 ``daily_stats``、年均交易次数，
    以及开盘跳空（open）与被涨跌停推迟（delay）的成交笔数。"""
    fills = tables["fills"]
    days = pd.DatetimeIndex(np.sort(tables["daily"]["trading_day"].unique()))
    out = daily_stats(tables["daily"], by=["n"]).merge(trades_per_year(tables["trades"], days, by=["n"]), on="n")
    for kind in ("open", "delay"):
        out[f"{kind}_fills"] = out["n"].map(fills["fill_type"].eq(kind).groupby(fills["n"]).sum()).astype(int)
    return out


def half_year_periods(days) -> np.ndarray:
    """每个交易日属于第几个半年段（从 1 起）：从最早的交易日起每满半年切一段，例如 2021-10-08–2022-04-07 是第 1 段。"""
    days = pd.DatetimeIndex(days)
    start = days.min()
    months = (days.year - start.year) * 12 + (days.month - start.month) - (days.day < start.day).astype(int)
    return np.asarray(months // 6) + 1


def daily_stats(daily: pd.DataFrame, by=("product", "n")) -> pd.DataFrame:
    """按 ``by`` 分组，每组一行，都从逐日盈亏算（元）：成本后与成本前的总盈亏、成本、日均盈亏、日盈亏标准差、
    Sharpe（= 日均 / 日标准差 × √每年交易日数，只是换个尺度）、最大回撤（元，从 0 起算的累计盈亏相对前高点）。"""
    by = list(by)
    d = daily.assign(gross=daily["pnl"] + daily["fee"] + daily["slippage"], cost=daily["fee"] + daily["slippage"])
    dpy = days_per_year(d["trading_day"].unique())
    g = d.groupby([*by, "trading_day"], sort=True)[["pnl", "gross", "cost"]].sum()

    def one(x):
        cum = x["pnl"].cumsum()
        return pd.Series({"total_pnl": x["pnl"].sum(), "gross_pnl": x["gross"].sum(), "cost": x["cost"].sum(),
                          "mean_daily": x["pnl"].mean(), "std_daily": x["pnl"].std(),
                          "sharpe": x["pnl"].mean() / x["pnl"].std() * math.sqrt(dpy),
                          "max_drawdown": float((np.maximum.accumulate(np.r_[0.0, cum.to_numpy()])[1:] - cum.to_numpy()).max())})

    return g.groupby(level=by).apply(one).reset_index()


def block_bootstrap_means(d: np.ndarray, block: int = 20, reps: int = 2000, seed: int = 0) -> np.ndarray:
    """移动区块自助法：``d`` 每行一个交易日、每列一个序列；每次把交易日按 ``block`` 天一块有放回地抽，拼回原长度，
    算每列的均值（所有列用同一组日期，保留列之间的相关）。返回 ``reps × 列数`` 的均值，先减去均值、即在「均值为 0」下重抽。"""
    d = np.asarray(d, dtype="float64")
    T = len(d)
    centered = d - d.mean(axis=0)
    rng = np.random.default_rng(seed)
    nblocks = -(-T // block)
    out = np.empty((reps, d.shape[1]))
    for r in range(reps):
        starts = rng.integers(0, T - block + 1, nblocks)
        out[r] = centered[(starts[:, None] + np.arange(block)).ravel()[:T]].mean(axis=0)
    return out


def paired_tests(pnl: pd.DataFrame, ref, block: int = 20, reps: int = 2000, seed: int = 0) -> tuple[pd.DataFrame, dict]:
    """拿每一列和参照列 ``ref`` 比：每日盈亏之差 dₜ = 该列ₜ − 参照ₜ，原假设是 dₜ 的均值为 0（没有区别）。

    用移动区块自助法（``block_bootstrap_means``）估计 dₜ 均值的标准误 ``se``：
    - 每列一行：日均差、``se``、95% 置信区间（日均差 ± 1.96 × se）、t（= 日均差 / se）、``p_single`` 是只比这一对时的双边 p 值；
    - 汇总 ``p_best``：「最好的那一列比参照好」是不是运气——在所有列都和参照没区别的前提下，
      最大的 t 至少这么大的概率（White 2000 的 Reality Check，学生化）；``p_any``：任意一列和参照有区别（最大的 |t|）。
    看完所有列再挑出最好的，就该用 ``p_best``，不能用那一列的 ``p_single``。
    """
    d = pnl.sub(pnl[ref], axis=0).drop(columns=ref).to_numpy(dtype="float64")
    mean = d.mean(axis=0)
    boot = block_bootstrap_means(d, block, reps, seed)
    se = boot.std(axis=0, ddof=1)
    t = mean / se
    tb = boot / se
    table = pd.DataFrame({"mean_diff": mean, "se": se, "ci_low": mean - 1.96 * se, "ci_high": mean + 1.96 * se,
                          "t": t, "p_single": (np.abs(tb) >= np.abs(t)).mean(axis=0)}, index=pnl.columns.drop(ref))
    best = table["t"].idxmax()
    overall = {"ref": ref, "best": best, "t_best": float(t.max()), "p_best": float((tb.max(axis=1) >= t.max()).mean()),
               "p_any": float((np.abs(tb).max(axis=1) >= np.abs(t).max()).mean())}
    return table, overall


def trades_per_year(trades: pd.DataFrame, days, by=("product", "n")) -> pd.DataFrame:
    """按 ``by`` 分组，每组一行 ``trades_per_year``：不同 (product, n, segment_id) 的个数 / 年数，换月切开的几行只算一笔。"""
    years = len(days) / days_per_year(days)
    count = trades.drop_duplicates(["product", "n", "segment_id"]).groupby(list(by)).size()
    return (count / years).rename("trades_per_year").reset_index()


def holding_days(trades: pd.DataFrame, days) -> pd.DataFrame:
    """每个 (product, n) 一行 ``avg_hold_days``：持仓阶段（换月续接合并成一段）从开仓到平仓的平均交易日数。"""
    pos = pd.Series(np.arange(len(days)), index=pd.DatetimeIndex(days))
    seg = trades.groupby(["product", "n", "segment_id"]).agg(entry=("entry_day", "min"), exit=("exit_day", "max"))
    held = pos.reindex(pd.to_datetime(seg["exit"])).to_numpy() - pos.reindex(pd.to_datetime(seg["entry"])).to_numpy()
    return seg.assign(avg_hold_days=held).groupby(["product", "n"])["avg_hold_days"].mean().reset_index()


def _episodes(diff: np.ndarray, sa: np.ndarray, sb: np.ndarray) -> list[tuple]:
    """方向分歧阶段：收盘方向不同的连续交易日，加上之后方向重新一致的那一天。每段 (起, 止, 结局)，止含收敛日。"""
    div = sa != sb
    T = len(div)
    out, i = [], 0
    while i < T:
        if not div[i]:
            i += 1
            continue
        j = i
        while j + 1 < T and div[j + 1]:
            j += 1
        if j + 1 >= T:
            out.append((i, j, "other"))                    # 到区间结束还没收敛
        elif sb[j + 1] == sa[j]:
            out.append((i, j + 1, "lag"))                  # 慢的跟上：慢的变成快的方向
        elif sa[j + 1] == sb[j]:
            out.append((i, j + 1, "whipsaw"))              # 快的被打回：快的回到慢的方向
        else:
            out.append((i, j + 1, "other"))
        i = j + 1
    return out


def neighbors(daily: pd.DataFrame, block: int = 20, reps: int = 1000, seed: int = 0) -> pd.DataFrame:
    """一个品种相邻两个 N（``n`` 与更慢的 ``n_next``）的比较，每对一行，差额都是「慢减快」。

    触发价随 N 单调：N+1 的上触发价不低于 N、下触发价不高于 N，所以 N+1 只会和 N 同时或更晚反手，成交价相同或更差。
    ``d_pnl`` 按方向分歧阶段（收盘方向不同的连续交易日，加上之后方向重新一致的那一天）的结局拆开，相加等于 ``d_pnl``：

    - ``lag`` 慢的跟上：慢的最后也变成快的方向，晚一步，一般亏；
    - ``whipsaw`` 快的被打回：快的回到慢的方向，慢的躲过一次来回，一般赚；
    - ``other`` 其他结局，或到区间结束还没收敛；
    - ``intraday`` 同日先后：其余收盘持仓相同的日子（同一天内两边反手的时点不同，以及手续费）；
    - ``size`` 其余方向相同、手数不同的日子（整数手、换月沿用手数）。

    另给出各类阶段的个数、净额最大的一个阶段占各部分绝对值之和的比例 ``top1_share``，
    以及这一对的配对检验（逐日差额的均值是否为 0，区块自助法）``t``、``p``：|t| > 2 算显著的突变。
    """
    pnl = daily.pivot(index="trading_day", columns="n", values="pnl").sort_index()
    pos = daily.pivot(index="trading_day", columns="n", values="position").sort_index()
    ns = sorted(pnl.columns)
    diffs = np.column_stack([(pnl[b] - pnl[a]).to_numpy() for a, b in zip(ns[:-1], ns[1:])])
    boot = block_bootstrap_means(diffs, block, reps, seed)
    se = boot.std(axis=0, ddof=1)
    rows = []
    for k, (a, b) in enumerate(zip(ns[:-1], ns[1:])):
        diff = diffs[:, k]
        la, lb = pos[a].to_numpy(), pos[b].to_numpy()
        eps = _episodes(diff, np.sign(la), np.sign(lb))
        used = np.zeros(len(diff), dtype=bool)
        parts = {"lag": 0.0, "whipsaw": 0.0, "other": 0.0}
        counts = {"lag": 0, "whipsaw": 0, "other": 0}
        totals = []
        for i, j, kind in eps:
            v = diff[i:j + 1].sum()
            parts[kind] += v
            counts[kind] += 1
            totals.append(v)
            used[i:j + 1] = True
        rest = ~used
        size = diff[rest & (la != lb)].sum()
        intraday = diff[rest & (la == lb)].sum()
        mass = sum(abs(x) for x in totals) + abs(size) + abs(intraday)
        rows.append({"n": a, "n_next": b, "d_pnl": diff.sum(), "lag": parts["lag"], "whipsaw": parts["whipsaw"],
                     "other": parts["other"], "intraday": intraday, "size": size,
                     "lag_episodes": counts["lag"], "whipsaw_episodes": counts["whipsaw"], "other_episodes": counts["other"],
                     "top1_share": max((abs(x) for x in totals), default=0.0) / mass if mass else np.nan,
                     "corr": pnl[a].corr(pnl[b]), "t": diff.mean() / se[k],
                     "p": float((np.abs(boot[:, k] / se[k]) >= abs(diff.mean() / se[k])).mean())})
    return pd.DataFrame(rows)


def pbo(pnl: pd.DataFrame, blocks: int = 10) -> float:
    """回测过拟合概率 PBO（CSCV，Bailey、Borwein、López de Prado、Zhu 2017）。``pnl`` 每行一个交易日、每列一个 N。

    交易日按时间等分成 ``blocks`` 段，任取一半段作样本内、其余作样本外，遍历所有取法；每次在样本内选 Sharpe 最高的 N，
    看它在样本外的相对排名 ω = 名次 / (N 的个数 + 1)，名次 1 = 最差。PBO = ω ≤ 0.5 的比例：
    约 0.5 = 样本内选最好的 N 和随便挑一个差不多；越接近 0，样本内最好的 N 在样本外也越靠前。
    """
    x = pnl.to_numpy(dtype="float64")
    parts = np.array_split(np.arange(len(x)), blocks)

    def sharpe(rows):
        r = x[rows]
        with np.errstate(invalid="ignore", divide="ignore"):
            return r.mean(axis=0) / r.std(axis=0, ddof=1)

    low = []
    for ins in itertools.combinations(range(blocks), blocks // 2):
        i = np.concatenate([parts[k] for k in ins])
        o = np.concatenate([parts[k] for k in range(blocks) if k not in ins])
        best = int(np.nanargmax(sharpe(i)))
        so = sharpe(o)
        low.append((1 + np.sum(so < so[best])) / (len(so) + 1) <= 0.5)
    return float(np.mean(low))


def half_rank_corr(pnl: pd.DataFrame) -> float:
    """前后两半时间各 N 的 Sharpe 排名相关（Spearman）。``pnl`` 每行一个交易日、每列一个 N。"""
    h = len(pnl) // 2
    first, second = pnl.iloc[:h], pnl.iloc[h:]
    return float((first.mean() / first.std()).rank().corr((second.mean() / second.std()).rank()))


def curve_agreement(grid: pd.DataFrame) -> float:
    """每行一条曲线（如一个品种的 Sharpe 随 N），各行减去自己的均值后两两相关，取平均。

    接近 0 = 各品种的形状互不相关；明显为正 = 存在跨品种共同的形状。
    """
    g = grid.sub(grid.mean(axis=1), axis=0).to_numpy(dtype="float64")
    c = np.corrcoef(g)
    return float(c[np.triu_indices_from(c, 1)].mean())


def divergence_episodes(daily: pd.DataFrame, n: int, n_next: int) -> pd.DataFrame:
    """两个 N 的方向分歧阶段（含收敛日），每段一行：起止交易日、交易日数、结局 ``kind``（lag / whipsaw / other）、
    分歧时两边的方向、``n_next − n`` 的净盈亏差；按差额绝对值从大到小排。"""
    pnl = daily.pivot(index="trading_day", columns="n", values="pnl").sort_index()
    pos = np.sign(daily.pivot(index="trading_day", columns="n", values="position").sort_index())
    diff = (pnl[n_next] - pnl[n]).to_numpy()
    sa, sb = pos[n].to_numpy(), pos[n_next].to_numpy()
    days = pnl.index
    rows = [{"start": days[i], "end": days[j], "days": j - i + 1, "kind": kind, "dir_n": int(sa[i]), "dir_next": int(sb[i]),
             "d_pnl": diff[i:j + 1].sum()} for i, j, kind in _episodes(diff, sa, sb)]
    out = pd.DataFrame(rows, columns=["start", "end", "days", "kind", "dir_n", "dir_next", "d_pnl"])
    return out.reindex(out["d_pnl"].abs().sort_values(ascending=False).index).reset_index(drop=True)


def episode_context(episodes: pd.DataFrame, main_daily: pd.DataFrame, roll_days, fills: pd.DataFrame, ns) -> pd.DataFrame:
    """给分歧阶段加上当时的行情：主连从阶段前一天收盘到阶段最后一天收盘的涨跌 ``move``、阶段内最大的单日涨跌幅
    ``max_day``（按同一合约算，换月日除外）、是否含换月日、两个 N 在阶段内被涨跌停推迟的成交笔数。"""
    d = main_daily.sort_values("trading_day").set_index("trading_day")
    close = d["close"]
    same = d["contract"].eq(d["contract"].shift())
    ret = close.pct_change().where(same)
    rolls = set(pd.to_datetime(list(roll_days)))
    delay = fills[fills["n"].isin(list(ns)) & fills["fill_type"].eq("delay")]
    out = episodes.copy()
    out["move"] = [close.loc[e] / close.shift(1).loc[s] - 1 for s, e in zip(out["start"], out["end"])]
    out["max_day"] = [ret.loc[s:e].abs().max() for s, e in zip(out["start"], out["end"])]
    out["roll"] = [any(x in rolls for x in close.loc[s:e].index) for s, e in zip(out["start"], out["end"])]
    out["delay_fills"] = [int(delay["trading_day"].between(s, e).sum()) for s, e in zip(out["start"], out["end"])]
    return out


def random_portfolios(pnl: pd.DataFrame, notional: float, ks, draws: int = 2000, seed: int = 0) -> pd.DataFrame:
    """随机组合：每个 k 随机抽 ``draws`` 个 k 个品种的组合（组合数不超过 ``draws`` 时全部枚举），每个组合一行。

    ``pnl`` 每行一个交易日、每列一个品种的逐日盈亏。本金 = k × ``notional``，都换算成「每 100 万本金」的逐日盈亏（元），
    也就是所选品种逐日盈亏的平均。每个组合：日均盈亏 ``mean_daily``、日盈亏标准差 ``std_daily``、Sharpe、
    最大回撤（元）、各半年段盈亏的标准差 ``halfyear_std`` 与最差的半年 ``worst_halfyear``。
    """
    r = pnl.to_numpy(dtype="float64") / notional * 1_000_000
    days = pd.DatetimeIndex(pnl.index)
    dpy = days_per_year(days)
    period = half_year_periods(days)
    names = np.asarray(pnl.columns)
    rng = np.random.default_rng(seed)
    P = r.shape[1]
    out = []
    for k in ks:
        if math.comb(P, k) <= draws:
            idx = np.array(list(itertools.combinations(range(P), k)))
        else:
            idx = np.array([rng.choice(P, k, replace=False) for _ in range(draws)])
        w = np.zeros((P, len(idx)))
        w[idx, np.arange(len(idx))[:, None]] = 1.0 / k
        x = r @ w                                                  # 每列一个组合：每 100 万本金的逐日盈亏
        cum = np.cumsum(x, axis=0)
        peak = np.maximum.accumulate(np.vstack([np.zeros(len(idx)), cum]), axis=0)[1:]
        half = pd.DataFrame(x).groupby(period).sum()
        sd = x.std(axis=0, ddof=1)
        out.append(pd.DataFrame({
            "k": k, "mean_daily": x.mean(axis=0), "std_daily": sd, "sharpe": x.mean(axis=0) / sd * math.sqrt(dpy),
            "max_drawdown": (peak - cum).max(axis=0), "halfyear_std": half.std(ddof=1).to_numpy(),
            "worst_halfyear": half.min().to_numpy(), "products": ["|".join(names[s]) for s in idx],
        }))
    return pd.concat(out, ignore_index=True)


def diversification_theory(pnl: pd.DataFrame, notional: float, ks) -> pd.DataFrame:
    """随机抽 k 个品种时，「每 100 万本金」逐日盈亏标准差的理论值：√(σ̄²/k + (1 − 1/k)·c̄)。

    σ̄² 是单品种逐日盈亏方差的平均，c̄ 是两两协方差的平均；k 很大时趋于 √c̄（分散不掉的部分）。另给出两两相关的平均 ``rho``。
    """
    x = pnl / notional * 1_000_000
    cov = x.cov().to_numpy()
    P = len(cov)
    var_bar = np.trace(cov) / P
    cov_bar = (cov.sum() - np.trace(cov)) / (P * (P - 1))
    corr = x.corr().to_numpy()
    ks = np.asarray(list(ks))
    return pd.DataFrame({"k": ks, "theory_std": np.sqrt(var_bar / ks + (1 - 1 / ks) * cov_bar),
                         "rho": corr[np.triu_indices(P, 1)].mean()})


def plot_by_k(table: pd.DataFrame, theory: pd.DataFrame | None = None, title: str = "") -> None:
    """``random_portfolios`` 的结果：每个指标随 k 的中位数（线）和 10%–90% 范围（阴影）；日盈亏标准差上叠加理论曲线。"""
    metrics = ["mean_daily", "std_daily", "halfyear_std", "sharpe", "max_drawdown", "worst_halfyear"]
    titles = {"mean_daily": "Mean daily PnL per 1M (CNY)", "std_daily": "Std of daily PnL per 1M (CNY)",
              "halfyear_std": "Std of half-year PnL per 1M (CNY)", "sharpe": "Sharpe (from daily PnL)",
              "max_drawdown": "Max drawdown per 1M (CNY)", "worst_halfyear": "Worst half-year PnL per 1M (CNY)"}
    q = table.groupby("k")[metrics].quantile([0.1, 0.5, 0.9]).unstack()
    fig, axes = plt.subplots(2, 3, figsize=(15, 7), sharex=True)
    for ax, m in zip(axes.flat, metrics, strict=True):
        ax.fill_between(q.index, q[(m, 0.1)], q[(m, 0.9)], color="#2a6fdb", alpha=0.2, label="10%–90%")
        ax.plot(q.index, q[(m, 0.5)], color="#2a6fdb", marker="o", markersize=3, label="Median")
        if m == "std_daily" and theory is not None:
            ax.plot(theory["k"], theory["theory_std"], color="#d63b2f", linewidth=1.2, label="Theory")
        ax.set_title(titles[m])
        ax.grid(alpha=0.3)
        if m in ("mean_daily", "worst_halfyear"):
            ax.axhline(0, color="0.5", linewidth=0.8)
    for ax in axes[1]:
        ax.set_xlabel("Number of products k")
    axes[0, 1].legend(frameon=False, fontsize=9)
    fig.suptitle(title)
    fig.tight_layout()


def erc_weights(cov: np.ndarray, iters: int = 500) -> np.ndarray:
    """等风险贡献（每个品种对组合方差的贡献相同）的权重，和为 1；循环坐标下降（Griveau-Billion 等 2013）。"""
    n = len(cov)
    x = np.ones(n) / np.sqrt(np.diag(cov))
    b = np.ones(n) / n
    for _ in range(iters):
        for i in range(n):
            c = cov[i] @ x - cov[i, i] * x[i]
            x[i] = (-c + np.sqrt(c * c + 4 * cov[i, i] * b[i])) / (2 * cov[i, i])
    return x / x.sum()


def min_variance_weights(cov: np.ndarray, iters: int = 3000) -> np.ndarray:
    """只做多的最小方差权重（权重 ≥ 0、和为 1），投影梯度下降。"""
    n = len(cov)
    w = np.ones(n) / n
    step = 1.0 / np.linalg.eigvalsh(cov).max()
    for _ in range(iters):
        v = w - step * (cov @ w)
        u = np.sort(v)[::-1]                                   # 投影回单纯形（Duchi 等 2008）
        css = np.cumsum(u)
        k = np.nonzero(u * np.arange(1, n + 1) > css - 1)[0][-1]
        w = np.maximum(v - (css[k] - 1) / (k + 1), 0)
    return w


def shrunk_cov(x: np.ndarray, shrink: float = 0.5) -> np.ndarray:
    """样本协方差向对角线收缩：(1 − shrink) × 样本协方差 + shrink × 只留方差。固定 0.5，不调参。"""
    c = np.cov(x, rowvar=False)
    return (1 - shrink) * c + shrink * np.diag(np.diag(c))


def walk_forward(pnl: pd.DataFrame, schemes: dict, lookback: int = 2) -> tuple[pd.DataFrame, pd.DataFrame]:
    """样本外滚动：每个半年段开始时，只用之前 ``lookback`` 个半年的逐日盈亏定权重，用到这个半年结束。

    ``pnl`` 每行一个交易日、每列一个品种（每 100 万货值的逐日盈亏）；``schemes`` 是 {名字: 函数(历史盈亏矩阵) → 权重}，
    权重会被缩放成和为品种数，即总货值和等权一样。返回 (每个方案的组合逐日盈亏，只含样本外的日子; 每段的权重)。
    """
    period = half_year_periods(pnl.index)
    x = pnl.to_numpy(dtype="float64")
    P = x.shape[1]
    daily, weights = {}, []
    for name, fn in schemes.items():
        series = []
        for k in range(lookback + 1, period.max() + 1):
            hist = x[(period >= k - lookback) & (period < k)]
            w = np.asarray(fn(hist), dtype="float64")
            w = w / w.sum() * P
            rows = period == k
            series.append(pd.Series(x[rows] @ w, index=pnl.index[rows]))
            weights.append(pd.Series(w, index=pnl.columns, name=(name, k)))
        daily[name] = pd.concat(series)
    return pd.DataFrame(daily), pd.DataFrame(weights)


def sharpe_diff_test(a: pd.Series, b: pd.Series, block: int = 20, reps: int = 2000, seed: int = 0) -> dict:
    """两条逐日盈亏的 Sharpe 之差（a − b，按每年交易日年化）及 95% 置信区间、双边 p 值：
    两条序列用同一组日期做移动区块自助重抽（Ledoit、Wolf 2008 的思路）。"""
    x = np.column_stack([a.to_numpy(dtype="float64"), b.to_numpy(dtype="float64")])
    dpy = days_per_year(a.index)
    T = len(x)
    rng = np.random.default_rng(seed)
    nblocks = -(-T // block)

    def sr(m):
        return m.mean(axis=0) / m.std(axis=0, ddof=1) * math.sqrt(dpy)

    diff = float(np.subtract(*sr(x)))
    boot = np.empty(reps)
    for r in range(reps):
        starts = rng.integers(0, T - block + 1, nblocks)
        s = sr(x[(starts[:, None] + np.arange(block)).ravel()[:T]])
        boot[r] = s[0] - s[1]
    lo, hi = np.percentile(boot, [2.5, 97.5])
    p = 2 * min((boot <= 0).mean(), (boot >= 0).mean())
    return {"sharpe_diff": diff, "ci_low": float(lo), "ci_high": float(hi), "p": float(min(p, 1.0))}
