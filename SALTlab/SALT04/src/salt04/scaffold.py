"""用模板生成的 notebook。notebook 本身自包含；本文件只负责把模板写出来（和 SALT03 的 ``pipeline/scaffold.py`` 同一做法）。

``SALT04/策略/`` 的结构：

    数据/                         所有策略共用的数据和规则研究（品种与成本、换月），手写
    原始策略/                     研究的起点：26 个品种、每段 100 万（启发后面的策略）；研究多三部分：运气检验、品种数、每笔交易
    <策略>/                       完整策略 Mom_N_pAll0–3（见 ``STRATEGIES``），和原始策略并列
        0_设计.ipynb               仓位函数怎么来的（pAll1、pAll2 有），手写
        1_研究.ipynb               理想：组合随 N、每个半年、每个品种（``research``）；结果写进 output/
        2_执行.ipynb               理想 vs 现实、账户（``execution``）；结果写进 output/
        output/                   这个策略给 test 用的结果
    test/                         四个策略之间的比较（``compare``、``showcase``），只读各策略的 output

策略名 = 因子_方法_总体持仓编号：Mom（动量）_N（N 根线）_pAll（全部品种一起的总体持仓规则）0–3。
各策略用同一份信号，只差每个持仓段的货值（``product.SIZING``）。四个策略的品种都是 26 个去掉 ``sizing.CS_EXCLUDE``（IC、T）的 24 个，
X0 = ``CFG["notional"]``；原始策略是 26 个品种、X0 = ``CFG["orig_notional"]``（100 万）。

在 SALT04 下：

    uv run python -m salt04.scaffold                 # 只写还不存在的模板 notebook
    uv run python -m salt04.scaffold --overwrite     # 覆盖（输出会清空，要重新运行）
    uv run python -m salt04.scaffold --products      # 写 26 个品种的 backtest.ipynb（总是覆盖）
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .run import CFG as _CFG
from .run import SALT04_ROOT

STRATEGY_ROOT = SALT04_ROOT / "策略"
KERNEL = {
    "kernelspec": {"display_name": "salt01-workspace (3.12.13)", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.12.13"},
}

# 策略：rule 是 output 里的仓位规则（线路 = <rule>_ideal / <rule>_real）；mult 是每段货值相对 X0 的倍数（segments.csv 的列）
# all = True：26 个品种、X0 = CFG["orig_notional"]，研究多三部分（只有原始策略）
STRATEGIES = {
    "原始策略": {"rule": "orig", "title": "研究起点：26 个品种、每段 100 万", "cell": "100 万", "mult": None, "design": False, "all": True},
    "Mom_N_pAll0": {"rule": "base", "title": "等货值", "cell": "X0", "mult": None, "design": False, "all": False},
    "Mom_N_pAll1": {"rule": "ts1", "title": "时序：按同一品种自己的波动定仓（原变种一）", "cell": "X0 × f", "mult": 'SEG["f"]', "design": True, "all": False},
    "Mom_N_pAll2": {"rule": "cs1", "title": "截面：品种之间按常态波动分配", "cell": "X0 × w", "mult": 'SEG["w"]', "design": True, "all": False},
    "Mom_N_pAll3": {"rule": "ts1cs1", "title": "时序 + 截面", "cell": "X0 × w × f", "mult": 'SEG["w"] * SEG["f"]', "design": False, "all": False},
}
COMPARED = [k for k in STRATEGIES if k.startswith("Mom_N_pAll")]        # test 里比较的四个策略
BASE = "Mom_N_pAll0"
RULE_TEXT = ("f = clip(1 ÷ m, 0.5, 2)，m = 开仓前一交易日的 ATR ÷ 常态；"
             "w = (1 ÷ 常态) ÷ 24 个品种 (1 ÷ 常态) 的平均，也取开仓前一交易日（见 `salt04.sizing`）")
UNIVERSE_TEXT = "24 个品种：26 个去掉 IC、T（`sizing.CS_EXCLUDE`：IC 一手大于 X0、执行不了理想；T 的常态波动太小）"
ALL_TEXT = "26 个品种（数据层的全部品种），X0 = 100 万（`CFG[\"orig_notional\"]`）"
GROUPS = ["第 1 组：一手 < 5 万", "第 2 组：一手 5–10 万", "第 3 组：一手 10–50 万"]
GROUPS_ALL = GROUPS + ["第 4 组：一手 > 50 万"]


def folder(name: str) -> Path:
    """策略的文件夹：策略/<策略>/。"""
    return STRATEGY_ROOT / name


def _scope(spec: dict) -> tuple[str, str]:
    """策略 notebook 开头的品种和 X0：(代码, 说明)。"""
    if spec["all"]:
        return '\nX0 = salt04.CFG["orig_notional"]                                      # 原始策略：每段 100 万', ALL_TEXT
    return UNIVERSE, UNIVERSE_TEXT


COMMON = '''import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from IPython.display import display
from saltcore import backtest as bt

import salt04
from salt04 import product, sizing
from salt04.analysis import days_per_year, half_year_periods
from salt04.run import SALT04_ROOT

X0 = salt04.CFG["notional"]                                             # 每个持仓段的目标货值 X0 / 单个品种的本金
N_STAT = list(salt04.CFG["n_stat"])                                     # 跨 N 的统计量只用 N = 5–20
C = salt04.CFG["capital"]                                               # 实际能投入的资金：账户图的本金
ITEMS = json.loads(Path(salt04.CFG["instruments"]).read_text(encoding="utf-8"))
PRODUCTS = list(ITEMS)
CODE = {p: p.split(".")[1] for p in PRODUCTS}
NAME = {p: f"{p.split('.')[1]} {ITEMS[p]['name_cn']}" for p in PRODUCTS}
INK, INK2, GRID, SHADE = "#0b0b0b", "#52514e", "#e4e3df", "#f0efec"
GREY, BLUE = "#52514e", "#2a78d6"
GAIN, LOSS = "#d6453d", "#2a78d6"                                       # 挣钱红、亏钱蓝（热力图、柱子）
METRICS = ["年化盈亏", "Sharpe", "最大回撤"]                              # 金额（万元）；表里写成「金额（占本金 %）」
UNIT = {"年化盈亏": "万元/年", "Sharpe": "", "最大回撤": "万元"}
QS = [("最低", 0), ("q01", .01), ("q05", .05), ("q25", .25), ("q50", .5), ("q75", .75), ("q95", .95), ("q99", .99), ("最高", 1)]
plt.rcParams["font.sans-serif"] = ["Heiti SC", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
pd.set_option("display.width", 250)
pd.set_option("display.max_columns", 40)
pd.set_option("display.max_rows", 200)'''

HELPERS = '''

CAPITAL = X0 * len(PRODUCTS)                                             # 组合本金 = 品种数 × X0
SETTING = f"X0 = {X0 / 1e4:.0f} 万 · {len(PRODUCTS)} 个品种 · 组合本金 {CAPITAL / 1e4:.0f} 万 · 实际资金 C = {C / 1e4:.0f} 万"
print("设定：" + SETTING + f" · 跨 N 统计 N = {N_STAT[0]}–{N_STAT[-1]}")
median_lot = pd.Series(lot)
EDGES = [(0, 5, "第 1 组：一手 < 5 万"), (5, 10, "第 2 组：一手 5–10 万"), (10, 50, "第 3 组：一手 10–50 万"), (50, np.inf, "第 4 组：一手 > 50 万")]
GROUP = {name: median_lot[(median_lot >= lo) & (median_lot < hi)].sort_values().index.tolist() for lo, hi, name in EDGES}
GROUP = {k: v for k, v in GROUP.items() if v}
assert sum(len(v) for v in GROUP.values()) == len(PRODUCTS)


def qstats(x):
    """一组数的统计量：最低、q01 … q99、最高、平均。"""
    x = pd.Series(x).dropna()
    return {**{k: x.quantile(q) for k, q in QS}, "平均": x.mean()}


def stats(pnl):
    """一条逐日盈亏（元）：年化盈亏（万元/年）、Sharpe、最大回撤（万元，前高含起点 0）。百分比 = 金额 ÷ 本金，见 ``show``。"""
    p = pnl.to_numpy()
    c = np.cumsum(p)
    dd = (np.maximum.accumulate(np.maximum(c, 0)) - c).max()
    sd = p.std(ddof=1)
    return {"年化盈亏": p.sum() / (len(p) / DPY) / 1e4, "Sharpe": p.mean() / sd * np.sqrt(DPY) if sd > 0 else np.nan, "最大回撤": dd / 1e4}


def show(t, m, capital):
    """金额（万元）的表 → 「金额（占本金 %）」；Sharpe 保留三位小数。"""
    if m == "Sharpe":
        return t.round(3)
    return t.map(lambda v: f"{v:.1f}（{v * 1e4 / capital * 100:.2f}%）" if pd.notna(v) else "")


def mtitle(m, capital=None):
    """图标题：金额指标写单位；给了本金就说明右轴是百分比。"""
    if m == "Sharpe":
        return "Sharpe"
    if capital is None:
        return f"{m}（{UNIT[m]}）"
    return f"{m}（{UNIT[m]}；右轴 = 占本金 {capital / 1e4:.0f} 万的 %）"


def pct_axis(ax, capital):
    """右边加一条百分比轴：金额（万元）÷ 本金。"""
    k = capital / 1e4 / 100
    ax.secondary_yaxis("right", functions=(lambda v: v / k, lambda v: v * k)).tick_params(labelsize=8, colors=INK2)


def heat(ax, grid, title, fmt, capital=None):
    """格子带数字的热力图：挣钱红、亏钱蓝，以 0 为中心；竖线标出 N = 5–20。给了本金，每格写「金额（占本金 %）」，色条左边也是 %。"""
    v = grid.to_numpy(dtype=float)
    lim = float(np.nanmax(np.abs(v)))
    im = ax.imshow(v, cmap="RdBu_r", vmin=-lim, vmax=lim, aspect="auto")
    ax.set_xticks(range(grid.shape[1]), grid.columns, fontsize=8)
    ax.set_yticks(range(grid.shape[0]), grid.index, fontsize=9)
    for (i, j), x in np.ndenumerate(v):
        if np.isfinite(x):
            text = fmt.format(x) if capital is None else f"{fmt.format(x)}\\n（{x * 1e4 / capital * 100:.2f}%）"     # 金额（占本金 %）
            ax.text(j, i, text, ha="center", va="center", fontsize=6.5 if capital is None else 7, linespacing=1.1,
                    color="white" if abs(x) > 0.6 * lim else INK)
    cols = list(grid.columns)
    if N_STAT[0] in cols and N_STAT[-1] in cols:
        for x in (cols.index(N_STAT[0]) - 0.5, cols.index(N_STAT[-1]) + 0.5):
            ax.axvline(x, color=INK, lw=1.2)
        ax.set_xlabel("N（竖线之间是 N = 5–20）", color=INK2)
    ax.set_title(title, fontsize=12, color=INK)
    cb = ax.figure.colorbar(im, ax=ax, shrink=0.8)
    if capital is not None:
        k = capital / 1e4 / 100
        cb.ax.secondary_yaxis("left", functions=(lambda u: u / k, lambda u: u * k)).set_ylabel("%", color=INK2)


def shade(ax):
    """N = 5–20 以外打灰底：只作参考，不进统计量。"""
    ax.axvspan(NS[0] - 0.5, N_STAT[0] - 0.5, color=SHADE, lw=0, zorder=0)
    ax.axvspan(N_STAT[-1] + 0.5, NS[-1] + 0.5, color=SHADE, lw=0, zorder=0)
    ax.set_xlim(NS[0] - 0.5, NS[-1] + 0.5)


def style(ax, zero=True):
    if zero:
        ax.axhline(0, color=INK2, lw=0.8)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.spines[["top", "right"]].set_visible(False)'''


# 策略 notebook：品种 = 24 个（去掉 sizing.CS_EXCLUDE）
UNIVERSE = """
PRODUCTS = [p for p in PRODUCTS if p not in sizing.CS_EXCLUDE]           # 策略的品种：24 个"""


def _cell(kind: str, cid: str, text: str) -> dict:
    src = text.strip("\n").splitlines(keepends=True)
    if kind == "markdown":
        return {"cell_type": "markdown", "id": cid, "metadata": {}, "source": src}
    return {"cell_type": "code", "execution_count": None, "id": cid, "metadata": {}, "outputs": [], "source": src}


def _fill(text: str, tokens: dict) -> str:
    for k, v in tokens.items():
        text = text.replace(f"__{k}__", v)
    return text


def _book(cells: list) -> dict:
    return {"cells": cells, "metadata": KERNEL, "nbformat": 4, "nbformat_minor": 5}


LOT = '''
    prices = pd.read_csv(t / "prices.csv", parse_dates=["trading_day"])
    lot[p] = (prices["close"] * float(bt.value_on(ITEMS[p]["multiplier"], prices["trading_day"].iloc[-1:])[0]) / 1e4).median()'''

CONVENTION = ("**设定**（X0、品种数、组合本金、实际资金 C）印在第一个代码格的输出和主要图的标题里，X0 不同的试验金额不能直接比。"
              "**口径：** 都是成本后；组合本金 = 品种数 × X0，品种本金 = X0；年化盈亏和最大回撤写成金额（万元），括号里或右轴是占本金的 %；"
              "热力图和柱子挣钱红、亏钱蓝。图画 N = 1–30，**灰底的 N = 1–4、21–30 只作参考**；跨 N 的统计只用 N = 5–20（`CFG[\"n_stat\"]`）。"
              "统计量一律是：最低、q01、q05、q25、q50、q75、q95、q99、最高、平均。只给表和图，不下结论。")


# ================================================================ 策略 · 1_研究（理想）
def research(name: str) -> dict:
    spec = STRATEGIES[name]
    tok = {"STRATEGY": name, "RULE": spec["rule"], "TITLE": spec["title"], "CELL": spec["cell"]}
    cells = []
    md = lambda cid, t: cells.append(_cell("markdown", cid, _fill(t, tok)))
    code = lambda cid, t: cells.append(_cell("code", cid, _fill(t, tok)))
    design = "[0_设计](0_设计.ipynb) → " if spec["design"] else ""
    rule = f"{RULE_TEXT}。" if spec["mult"] else ""
    scope_code, scope_text = _scope(spec)
    count = 26 if spec["all"] else 24
    where = ("原始策略是研究的起点（启发后面的四个策略 Mom_N_pAll0–3），和它们并列；四个策略之间的比较在 [test](../test/Mom_N_pAll0-3_理想对比.ipynb)。" if spec["all"] else
             "各策略把结果写进自己的 `output/`，四个策略的比较在 [test/Mom_N_pAll0-3_理想对比](../test/Mom_N_pAll0-3_理想对比.ipynb)。")
    extra_list = ("- **第四部分：哪个 N 更好是不是运气**：和 N = 6 配对检验、PBO、前后两半排名相关；\n"
                  "- **第五部分：品种数**：随机抽 k 个品种，组合的波动和 Sharpe 怎么变；\n"
                  "- **第六部分：每笔交易**：每笔盈亏和持仓时间（N = 5、10、15）。\n") if spec["all"] else ""
    md("intro", f"""# __STRATEGY__ · 1_研究：__TITLE__（理想；{count} 个品种，2021-10-08 到 2026-09-30，N = 1–30）

研究链：{design}**1_研究（本页）** → [2_执行](2_执行.ipynb)。{where}

- **策略**：N 根线的信号；每个持仓段的货值 = __CELL__；理想线路（不取整）`__RULE___ideal`。{rule}
- **品种**：{scope_text}。

- **第一部分：组合随 N**：成本前和成本后的年化盈亏、成本占比、Sharpe、最大回撤、交易次数；
- **第二部分：每个半年**：半年 × N 的 Sharpe、年化盈亏、半年内回撤；半年和 N 各解释多少差别；
- **第三部分：每个品种**：品种 × N 的 Sharpe 和年化盈亏（按单手货值分组）；
{extra_list}
最后把组合逐日的盈亏、保证金、货值和随 N 的指标写进 `output/`。

{CONVENTION}""")
    code("setup", COMMON + scope_code + '''

STRATEGY = "__STRATEGY__"
I = "__RULE___ideal"                                                     # 本页的线路
OUTDIR = SALT04_ROOT / "策略" / STRATEGY / "output"

frames, lot = [], {}
for p in PRODUCTS:
    t = product.output_dir(p) / "table"
    d = pd.read_csv(t / "daily.csv", usecols=["n", "trading_day", f"pnl_{I}", f"exposure_{I}"], parse_dates=["trading_day"])
    a = pd.read_csv(product.output_dir(p) / "account" / "account.csv", usecols=["n", "trading_day", f"margin_{I}"], parse_dates=["trading_day"])
    frames.append(d.merge(a, on=["n", "trading_day"]).assign(product=p))''' + LOT + '''
D = pd.concat(frames, ignore_index=True)
PNL = D.pivot_table(index=["n", "trading_day"], columns="product", values=f"pnl_{I}")[PRODUCTS]
MET = pd.concat([m[m["route"] == I].assign(product=p) for p in PRODUCTS for m in [pd.read_csv(product.output_dir(p) / "table" / "metrics.csv")]])
DAYS = pd.DatetimeIndex(np.sort(D["trading_day"].unique()))
NS = sorted(D["n"].unique())
DPY = days_per_year(DAYS)
YEARS = len(DAYS) / DPY
HALF = pd.Series(half_year_periods(DAYS), index=DAYS)
HLABEL = {k: f"{g.index[0]:%y-%m-%d} 到 {g.index[-1]:%y-%m-%d}" for k, g in HALF.groupby(HALF)}''' + HELPERS + '''
ORDER = [p for g in GROUP.values() for p in g]


def drawdown(x):
    c = np.cumsum(np.asarray(x))
    return float((np.maximum.accumulate(np.maximum(c, 0)) - c).max())


print(f"策略 {STRATEGY}：线路 {I}；{DAYS[0]:%Y-%m-%d} 到 {DAYS[-1]:%Y-%m-%d}，{len(DAYS)} 个交易日（{YEARS:.2f} 年），N = {NS[0]}–{NS[-1]}。")''')

    md("p1-md", """# 第一部分：组合随 N

- 年化盈亏：成本后（蓝）和成本前（灰），差就是成本；
- 成本占成本前盈亏的比例（成本前不大于 0 时不画）；
- Sharpe、最大回撤（前高含起点 0）。

表里还有年均开仓次数（品种合计），最后一行是 N = 5–20 的中位数。""")
    code("p1-code", '''port = PNL.sum(axis=1)
tot = MET.groupby("n")[["gross_pnl", "cost", "trades_per_year"]].sum()
rows = {}
for n in NS:
    st = stats(port.loc[n])
    g, c = tot.loc[n, "gross_pnl"], tot.loc[n, "cost"]
    rows[n] = {"成本后年化盈亏": st["年化盈亏"], "成本前年化盈亏": g / YEARS / 1e4, "成本": c / YEARS / 1e4,
               "成本占成本前（%）": c / g * 100 if g > 0 else np.nan, "Sharpe": st["Sharpe"], "最大回撤": st["最大回撤"],
               "年均开仓次数": tot.loc[n, "trades_per_year"]}
T1 = pd.DataFrame(rows).T.rename_axis("N")
fig, axes = plt.subplots(2, 2, figsize=(16, 9), sharex=True, layout="constrained")
for ax in axes.flat:
    shade(ax)
axes[0, 0].plot(NS, T1["成本前年化盈亏"], color=GREY, lw=2, marker="o", ms=3.5, label="成本前")
axes[0, 0].plot(NS, T1["成本后年化盈亏"], color=BLUE, lw=2, marker="o", ms=3.5, label="成本后")
axes[0, 0].legend(frameon=False)
axes[0, 1].plot(NS, T1["成本占成本前（%）"], color="#eb6834", lw=2, marker="o", ms=3.5)
axes[1, 0].plot(NS, T1["Sharpe"], color=BLUE, lw=2, marker="o", ms=3.5)
axes[1, 1].plot(NS, T1["最大回撤"], color=BLUE, lw=2, marker="o", ms=3.5)
titles = (f"年化盈亏（万元/年；右轴 = 占本金 {CAPITAL / 1e4:.0f} 万的 %）", "成本占成本前盈亏（%）", "Sharpe", "最大回撤（万元；右轴 = 占本金的 %）")
for ax, title in zip(axes.flat, titles):
    ax.set_title(title, fontsize=12, color=INK)
    style(ax)
pct_axis(axes[0, 0], CAPITAL)
pct_axis(axes[1, 1], CAPITAL)
for ax in axes[1]:
    ax.set_xlabel("N（灰底只作参考）", color=INK2)
fig.suptitle(f"{STRATEGY}（理想）· {SETTING}", fontsize=12, color=INK)
plt.show()
T1x = pd.concat([T1, T1.loc[N_STAT].median().to_frame("N = 5–20 中位").T])
money = ["成本后年化盈亏", "成本前年化盈亏", "成本", "最大回撤"]
T1s = pd.DataFrame({c: show(T1x[[c]], "年化盈亏", CAPITAL)[c] if c in money else T1x[c].round(2) for c in T1x.columns})
print("金额：万元（括号里是占组合本金的 %）")
display(T1s.T)''')

    md("p2-md", """# 第二部分：每个半年

从 2021-10-08 起每满半年一段，共 10 段。三张热力图：组合在每个半年 × N 的 Sharpe、年化盈亏、半年内的最大回撤。

下面两张表：每个半年在 N = 5–20 的 16 个 N 里盈亏为正的有几个；半年 × N（N = 5–20）的 Sharpe 格子里，差别有多少来自半年（行均值）、多少来自 N（列均值）、多少是两者交叉（平方和占比）。""")
    code("p2-code", '''sr, pnl, dd = {}, {}, {}
for n in NS:
    s = port.loc[n]
    g = s.groupby(HALF.reindex(s.index).to_numpy())
    sr[n] = g.mean() / g.std() * np.sqrt(DPY)
    pnl[n] = g.sum() / (g.size() / DPY) / 1e4
    dd[n] = g.apply(drawdown) / 1e4
SR, PNLH, DDH = (pd.DataFrame(x).rename(index=HLABEL) for x in (sr, pnl, dd))
fig, axes = plt.subplots(3, 1, figsize=(24, 23), layout="constrained")
heat(axes[0], SR, "组合 Sharpe：半年 × N", "{:+.2f}")
heat(axes[1], PNLH, "组合年化盈亏：半年 × N（每格：万元/年（占本金 %））", "{:+.0f}", capital=CAPITAL)
heat(axes[2], -DDH, "组合半年内最大回撤：半年 × N（每格：万元（占本金 %），画成负数）", "{:.0f}", capital=CAPITAL)
fig.suptitle(f"{STRATEGY}（理想）· {SETTING}", fontsize=12, color=INK)
plt.show()
print("每个半年：N = 5–20 里盈亏为正的 N 个数")
display(pd.DataFrame({"盈亏为正的 N": (PNLH[N_STAT] > 0).sum(axis=1)}).T)
g = SR[N_STAT]
total = ((g - g.values.mean()) ** 2).values.sum()
row = len(N_STAT) * ((g.mean(axis=1) - g.values.mean()) ** 2).sum()
col = len(g) * ((g.mean(axis=0) - g.values.mean()) ** 2).sum()
display(pd.DataFrame({"平方和占比（%）": {"半年": row / total * 100, "N": col / total * 100, "交叉": (total - row - col) / total * 100}}).T.round(1))''')

    md("p3-md", """# 第三部分：每个品种

每个品种自己在 N = 1–30 的 Sharpe 和年化盈亏（每格：万元/年（占本金 X0 的 %）），从上到下按单手货值分组（点线分开）。""")
    code("p3-code", '''sr_p = pd.DataFrame({n: PNL.loc[n].mean() / PNL.loc[n].std() * np.sqrt(DPY) for n in NS}).loc[ORDER].rename(index=NAME)
pnl_p = pd.DataFrame({n: PNL.loc[n].sum() / YEARS / 1e4 for n in NS}).loc[ORDER].rename(index=NAME)
fig, axes = plt.subplots(2, 1, figsize=(24, 28), layout="constrained")
heat(axes[0], sr_p, "品种 Sharpe：品种 × N", "{:+.2f}")
heat(axes[1], pnl_p, "品种年化盈亏：品种 × N（每格：万元/年（占本金 X0 的 %））", "{:+.1f}", capital=X0)
for ax in axes:
    for k in np.cumsum([len(v) for v in GROUP.values()])[:-1]:
        ax.axhline(k - 0.5, color=INK, lw=0.8, ls=":")
fig.suptitle(f"{STRATEGY}（理想）· {SETTING}", fontsize=12, color=INK)
plt.show()''')

    if spec["all"]:
        code("extra-setup", '''from salt04 import analysis

SEG = pd.concat([pd.read_csv(product.output_dir(p) / "table" / "segments.csv", usecols=["n", "entry_day", "exit_day", "net_per_lot", f"lots_{I}"],
                             parse_dates=["entry_day", "exit_day"]).assign(product=p) for p in PRODUCTS], ignore_index=True)
SEG["盈亏（万）"] = SEG["net_per_lot"] * SEG[f"lots_{I}"] / 1e4                    # 每笔（每个持仓段）成本后盈亏，X0 货值''')
        md("p4-md", """# 第四部分：哪个 N 更好是不是运气（N = 5–20）

- **配对检验**：每个 N 和 N = 6（实盘六根线）比，逐日盈亏之差的均值是不是 0（移动区块自助法，20 天一块）。`p_single` 是只比这一对的 p；看完 15 个再挑最好的，要看 `p_best`（White Reality Check）；`p_any` 是任意一个和 N = 6 不同。
- **PBO**：把 5 年切成 10 段，任取 5 段选 Sharpe 最高的 N，看它在另外 5 段排在后一半的比例；约 0.5 = 和随便挑一个差不多。
- **前后两半的排名相关**：前一半的 Sharpe 排名和后一半的排名相关多少。
- 每个品种也做一遍：26 个品种里有几个品种 `p_best` < 0.05（全是运气的话，大约 1 个）。""")
        code("p4-code", '''P = port.unstack(level=0)[N_STAT]                                               # 每行一个交易日、每列一个 N
tests, overall = analysis.paired_tests(P, ref=6)
tests = tests.assign(**{"日均差 × 年化（万/年）": tests["mean_diff"] * DPY / 1e4})[["日均差 × 年化（万/年）", "t", "p_single"]]
display(tests.round(3).T)
print(f"最好的 N = {overall['best']}（t = {overall['t_best']:.2f}）；p_best = {overall['p_best']:.3f}，p_any = {overall['p_any']:.3f}；"
      f"PBO = {analysis.pbo(P):.2f}；前后两半排名相关 = {analysis.half_rank_corr(P):+.2f}")
lucky = {}
for p in PRODUCTS:
    _, o = analysis.paired_tests(PNL[p].unstack(level=0)[N_STAT], ref=6, reps=1000)
    lucky[NAME[p]] = o["p_best"]
lucky = pd.Series(lucky)
print(f"每个品种自己：p_best < 0.05 的有 {int((lucky < 0.05).sum())} 个（{', '.join(lucky[lucky < 0.05].index) or '无'}）")''')

        md("p5-md", """# 第五部分：品种数（N = 10）

每个 k 随机抽 2000 个 k 个品种的等权组合（不够 2000 个就全部枚举），都换成「每 100 万本金」：看日盈亏标准差、Sharpe、最差的半年随 k 怎么变。日盈亏标准差上叠加理论曲线（用品种平均方差和平均相关算的）。N = 10 是 5–20 的中间；其他 N 的形状相同（旧版 summary A 节）。""")
        code("p5-code", '''pn = PNL.loc[10]
KS = sorted({k for k in (1, 2, 3, 4, 6, 8, 10, 13, 16, 20) if k < len(PRODUCTS)} | {len(PRODUCTS)})
rand = analysis.random_portfolios(pn, X0, KS, draws=2000)
theory = analysis.diversification_theory(pn, X0, KS)
analysis.plot_by_k(rand, theory, title="N = 10：随机抽 k 个品种的等权组合（每 100 万本金）")
plt.show()
cols = ["mean_daily", "std_daily", "sharpe", "worst_halfyear", "max_drawdown"]
med = rand.groupby("k")[cols].median().join(theory.set_index("k")["theory_std"])
med.columns = ["日均盈亏（元）", "日盈亏标准差（元）", "Sharpe", "最差半年（元）", "最大回撤（元）", "理论标准差（元）"]
print("每个 k 的中位数（每 100 万本金）")
display(med.round(2))''')

        md("p6-md", """# 第六部分：每笔交易（N = 5、10、15）

每笔 = 一个持仓段（开仓到反手或期末），X0 货值，成本后盈亏（万元）；持仓 = 开仓日到平仓日的交易日数。统计量是全部品种的所有交易合在一起。""")
        code("p6-code", '''pos = pd.Series(np.arange(len(DAYS)), index=DAYS)
SEG["持仓（交易日）"] = pos.reindex(SEG["exit_day"]).to_numpy() - pos.reindex(SEG["entry_day"]).to_numpy()
rows = []
for n in (5, 10, 15):
    s = SEG[SEG["n"] == n]
    win, loss = s.loc[s["盈亏（万）"] > 0, "盈亏（万）"], s.loc[s["盈亏（万）"] <= 0, "盈亏（万）"]
    rows.append({"N": n, "项目": "每笔盈亏（万）", **qstats(s["盈亏（万）"])})
    rows.append({"N": n, "项目": "持仓（交易日）", **qstats(s["持仓（交易日）"])})
    print(f"N = {n}：{len(s)} 笔，胜率 {len(win) / len(s):.1%}，平均盈利 {win.mean():.2f} 万、平均亏损 {loss.mean():.2f} 万（比 {win.mean() / -loss.mean():.2f}）")
display(pd.DataFrame(rows).set_index(["N", "项目"]).round(2))
fig, axes = plt.subplots(1, 3, figsize=(17, 4.5), sharey=True, layout="constrained")
bins = np.linspace(-15, 30, 46)
for ax, n in zip(axes, (5, 10, 15)):
    ax.hist(SEG.loc[SEG["n"] == n, "盈亏（万）"].clip(-15, 30), bins=bins, color=BLUE, edgecolor="white", lw=0.5)
    ax.axvline(0, color=INK2, lw=1)
    ax.set_title(f"N = {n}：每笔盈亏（万元，两端截在 −15、30）", fontsize=11, color=INK)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].set_ylabel("笔数", color=INK2)
plt.show()''')

    md("out-md", """# 写进 output

- `组合_理想.csv`：每个 (N, 交易日) 的组合盈亏、保证金占用、总货值（元）；
- `随N_理想.csv`：第一部分的表（金额是万元）。

test 里的对比只读这些文件。""")
    code("out-code", '''OUTDIR.mkdir(parents=True, exist_ok=True)
book = D.assign(gross=D[f"exposure_{I}"].abs()).groupby(["n", "trading_day"])[[f"pnl_{I}", f"margin_{I}", "gross"]].sum()
book.columns = ["pnl", "margin", "gross"]
book.round(2).to_csv(OUTDIR / "组合_理想.csv")
T1.round(4).to_csv(OUTDIR / "随N_理想.csv")
print(f"已写：{OUTDIR.relative_to(SALT04_ROOT)}/组合_理想.csv、随N_理想.csv")''')
    return _book(cells)


# ================================================================ 策略 · 2_执行（理想 vs 现实 + 账户）
def execution(name: str) -> dict:
    spec = STRATEGIES[name]
    base = name == BASE
    tok = {"STRATEGY": name, "TITLE": spec["title"], "CELL": spec["cell"], "I": f"{spec['rule']}_ideal", "R": f"{spec['rule']}_real",
           "MULT": spec["mult"] or "1"}
    cells = []
    md = lambda cid, t: cells.append(_cell("markdown", cid, _fill(t, tok)))
    code = lambda cid, t: cells.append(_cell("code", cid, _fill(t, tok)))
    design = "[0_设计](0_设计.ipynb) → " if spec["design"] else ""
    scope_code, scope_text = _scope(spec)
    count = 26 if spec["all"] else 24
    md("intro", f"""# __STRATEGY__ · 2_执行：__TITLE__，理想 vs 现实，以及账户（{count} 个品种，2021-10-08 到 2026-09-30，N = 1–30）

研究链：{design}[1_研究](1_研究.ipynb) → **2_执行（本页）**。四个策略的比较在 [test](../test/Mom_N_pAll0-3_理想对比.ipynb)。

本页的两条线路，信号完全相同，只有手数不同：
- **理想** `__I__`：每个持仓段的货值 = __CELL__，不取整；
- **现实** `__R__`：四舍五入、至少 1 手。

品种：{scope_text}。

- **第一部分：各品种。** 总表：每个品种的执行跟踪误差和开仓偏差；再按单手货值中位数分组，每组看开仓偏差{"" if base else "、仓位倍数起了多少作用"}、自己的三个指标随 N。
- **第二部分：组合的盈亏。** 理想 vs 现实{"；26 个品种和去掉 IC、T 的 24 个品种并排（IC、T 的一手大于 X0，看它们对组合的影响）" if spec["all"] else ""}。
- **第三部分：账户。** 本金是实际能投入的资金 C：保证金占用的差、差得最多的日子、权益和保证金、安全垫。

最后把现实线路的组合逐日盈亏、保证金、货值写进 `output/`。

{CONVENTION}""")
    if base:
        dev_rows = '''        rows[NAME[p]] = {"开仓次数": len(dev), **{k: f"{X0 / 1e4 * (1 + v / 100):.2f}（{v:+.2f}%）" for k, v in qstats(dev).items()}}
    print(f"现实开仓货值：万元（和目标 X0 = {X0 / 1e4:.0f} 万的偏差 %）；N = 5–20 的开仓")'''
    else:
        dev_rows = '''        a = qstats(s.loc[s["product"] == p, "差（万）"])
        rows[NAME[p]] = {"开仓次数": len(dev), **{k: f"{a[k]:+.2f}（{v:+.2f}%）" for k, v in qstats(dev).items()}}
    print("现实开仓货值 − 目标（__CELL__）：万元（偏差 %），两者各自取统计量；N = 5–20 的开仓")'''
    setup = COMMON + scope_code + '''

STRATEGY = "__STRATEGY__"
I, R = "__I__", "__R__"                                                   # 本页的理想、现实线路
OUTDIR = SALT04_ROOT / "策略" / STRATEGY / "output"

frames, segs, lot = [], [], {}
for p in PRODUCTS:
    t = product.output_dir(p) / "table"
    d = pd.read_csv(t / "daily.csv", usecols=["n", "trading_day"] + [f"{c}_{r}" for r in (I, R) for c in ("pnl", "exposure")],
                    parse_dates=["trading_day"])
    a = pd.read_csv(product.output_dir(p) / "account" / "account.csv", usecols=["n", "trading_day", f"margin_{I}", f"margin_{R}"], parse_dates=["trading_day"])
    frames.append(d.merge(a, on=["n", "trading_day"]).assign(product=p))
    cols = list(dict.fromkeys(["n", "segment_id", "L", "f", "w", "lots_base_real", f"lots_{I}", f"lots_{R}"]))
    segs.append(pd.read_csv(t / "segments.csv", usecols=cols).assign(product=p))''' + LOT + '''
D = pd.concat(frames, ignore_index=True)
W = {f"{c}_{r}": D.pivot_table(index=["n", "trading_day"], columns="product", values=f"{c}_{r}")[PRODUCTS]
     for r in (I, R) for c in ("pnl", "margin")}
PNL = {"ideal": W[f"pnl_{I}"], "real": W[f"pnl_{R}"]}
SEG = pd.concat(segs, ignore_index=True)
SEG["倍数"] = __MULT__                                                      # 每段货值 ÷ X0
SEG["目标（万）"] = X0 * SEG["倍数"] / 1e4
SEG["实际（万）"] = SEG[f"lots_{R}"] * SEG["L"] / 1e4
SEG["差（万）"] = SEG["实际（万）"] - SEG["目标（万）"]
SEG["偏差（%）"] = (SEG["实际（万）"] / SEG["目标（万）"] - 1) * 100                # 理想永远是 0
SEG = SEG[SEG["n"].isin(N_STAT)].reset_index(drop=True)                       # 开仓的统计量只用 N = 5–20
DAYS = pd.DatetimeIndex(np.sort(D["trading_day"].unique()))
NS = sorted(D["n"].unique())
DPY = days_per_year(DAYS)''' + HELPERS + '''


def overview():
    """每个品种一行：执行跟踪误差（每个 N 一个数，N = 5–20 取中位和最高）、开仓偏差的绝对值。"""
    rows = {}
    for g, ps in GROUP.items():
        for p in ps:
            te = pd.Series({n: (PNL["real"][p].loc[n] - PNL["ideal"][p].loc[n]).std() / PNL["ideal"][p].loc[n].std() * 100 for n in N_STAT})
            dev = SEG.loc[SEG["product"] == p, "偏差（%）"].abs()
            rows[NAME[p]] = {"组": g.split("：")[0], "跟踪误差 中位（%）": te.median(), "跟踪误差 最高（%）": te.max(),
                             "|偏差| q50（%）": dev.median(), "|偏差| q95（%）": dev.quantile(.95), "|偏差| 最高（%）": dev.max()}
    display(pd.DataFrame.from_dict(rows, orient="index").round(1))


def deviation(products):
    """每个品种：现实开仓货值的统计量（括号里是和目标的偏差 %），加上偏差的分布图。同一组横轴相同。"""
    s = SEG[SEG["product"].isin(products)]
    rows = {}
    for p in products:
        dev = s.loc[s["product"] == p, "偏差（%）"]
''' + dev_rows + '''
    display(pd.DataFrame(rows).T)
    lim = float(np.ceil(s["偏差（%）"].abs().max() * 1.05)) or 1.0
    lo = min(float(np.floor(s["偏差（%）"].min() * 1.1)), -lim * 0.05)
    bins = np.linspace(lo, lim, 41)
    cols = 3
    rows_n = int(np.ceil(len(products) / cols))
    fig, axes = plt.subplots(rows_n, cols, figsize=(15, 3.0 * rows_n), sharex=True, squeeze=False, layout="constrained")
    for ax, p in zip(axes.flat, products):
        ax.hist(s.loc[s["product"] == p, "偏差（%）"], bins=bins, color=BLUE, edgecolor="white", linewidth=0.5)
        ax.axvline(0, color=INK2, lw=1)
        ax.set_title(NAME[p], fontsize=11, color=INK)
        ax.spines[["top", "right"]].set_visible(False)
    for ax in axes.flat[len(products):]:
        ax.set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("现实开仓货值 ÷ 目标 − 1（%）", color=INK2)
    for ax in axes[:, 0]:
        ax.set_ylabel("开仓次数", color=INK2)
    plt.show()


def mult_effect(products):
    """仓位倍数（每段货值 ÷ X0）不等于 1 的开仓里，有多少因为取整手数和 Mom_N_pAll0（等货值）的现实一样（被取整吃掉）；
    倍数和实际开仓倍数（实际货值 ÷ X0）的相关。N = 5–20 的开仓。"""
    rows = {}
    for p in products:
        s = SEG[SEG["product"] == p]
        moved = (s["倍数"] - 1).abs() > 1e-9
        eaten = moved & (s[f"lots_{R}"] == s["lots_base_real"])
        rows[NAME[p]] = {"开仓次数": len(s), "倍数 ≠ 1 的开仓": int(moved.sum()),
                         "其中被取整吃掉（%）": eaten.sum() / max(moved.sum(), 1) * 100,
                         "倍数和实际开仓倍数的相关": np.corrcoef(s["倍数"], s["实际（万）"] / (X0 / 1e4))[0, 1]}
    display(pd.DataFrame(rows).T.round({"其中被取整吃掉（%）": 1, "倍数和实际开仓倍数的相关": 3}))


def own(products):
    """每个品种一行（本金 X0）：三个指标随 N，理想 vs 现实。"""
    fig, axes = plt.subplots(len(products), 3, figsize=(15, 2.5 * len(products) + 0.6), sharex=True, squeeze=False, layout="constrained")
    for i, p in enumerate(products):
        res = {r: pd.DataFrame({n: stats(PNL[r][p].loc[n]) for n in NS}).T for r in ("ideal", "real")}
        for j, m in enumerate(METRICS):
            ax = axes[i, j]
            shade(ax)
            ax.plot(NS, res["ideal"][m], color=GREY, lw=2.4, label="理想")
            ax.plot(NS, res["real"][m], color=BLUE, lw=1.6, label="现实（四舍五入）")
            ax.set_title(f"{NAME[p]}：{m}" + ("" if m == "Sharpe" else f"（{UNIT[m]}，右轴 %）"), fontsize=10, color=INK)
            style(ax)
            if m != "Sharpe":
                pct_axis(ax, X0)
    for ax in axes[-1]:
        ax.set_xlabel("N", color=INK2)
    axes[0, -1].legend(frameon=False, loc="upper left", bbox_to_anchor=(1.12, 1))
    plt.show()


print(f"策略 {STRATEGY}：理想 {I}，现实 {R}")
display(pd.DataFrame({"品种": {k: "、".join(NAME[p] for p in v) for k, v in GROUP.items()},
                      "个数": {k: len(v) for k, v in GROUP.items()}}))'''
    code("setup", setup)

    md("part1", f"""# 第一部分：各品种

## 总表：执行跟踪误差和开仓偏差

- **执行跟踪误差** = std(现实逐日盈亏 − 理想逐日盈亏) ÷ std(理想逐日盈亏)。每个 N 算一个数，N = 5–20 取中位和最高。它衡量执行把这个品种偏离研究版本多少，和这个品种赚不赚钱无关。
- **|偏差|**：每次开仓「现实货值 ÷ 目标 − 1」的绝对值（%），N = 5–20 的全部开仓。{"" if base else "目标 = __CELL__。"}""")
    code("overview", "overview()")
    for k, g in enumerate(GROUPS_ALL if spec["all"] else GROUPS, start=1):
        md(f"g{k}-md", f"## {g}\n\n### 现实开仓货值和目标的偏差")
        code(f"g{k}-dev", f'deviation(GROUP["{g}"])')
        if not base:
            md(f"g{k}-m-md", "### 仓位倍数起了多少作用")
            code(f"g{k}-m", f'mult_effect(GROUP["{g}"])')
        md(f"g{k}-own-md", "### 自己的年化盈亏、Sharpe、最大回撤随 N（理想 vs 现实；本金 X0，右轴 %）")
        code(f"g{k}-own", f'own(GROUP["{g}"])')

    if spec["all"]:
        md("part2", """# 第二部分：组合的盈亏

两个组合：全部 26 个品种，去掉 IC 和 T 的 24 个品种。上一行是各自的数（颜色是哪个组合，实线理想、虚线现实），下一行是「现实 − 理想」；年化盈亏和最大回撤画金额（万元）。表是每个 N 的数，写成「金额（占各自本金的 %）」，最后一行是 N = 5–20 的平均。""")
        code("all-code", '''SETS = {"26 个品种": PRODUCTS, "24 个品种（去掉 IC、T）": [p for p in PRODUCTS if p not in sizing.CS_EXCLUDE]}
SET_COLOR = {"26 个品种": BLUE, "24 个品种（去掉 IC、T）": "#eb6834"}
rows = []
for name, ps in SETS.items():
    for r in ("ideal", "real"):
        port = PNL[r][ps].sum(axis=1)
        for n in NS:
            rows.append({"组合": name, "线路": r, "N": n, **stats(port.loc[n])})
ALL = pd.DataFrame(rows)
fig, axes = plt.subplots(2, 3, figsize=(17, 9), sharex=True, layout="constrained")
for j, m in enumerate(METRICS):
    for ax in axes[:, j]:
        shade(ax)
    for name, color in SET_COLOR.items():
        a = ALL[(ALL["组合"] == name) & (ALL["线路"] == "ideal")].set_index("N")[m]
        b = ALL[(ALL["组合"] == name) & (ALL["线路"] == "real")].set_index("N")[m]
        axes[0, j].plot(a.index, a, color=color, lw=2.2, label=f"{name}，理想")
        axes[0, j].plot(b.index, b, color=color, lw=1.6, ls="--", label=f"{name}，现实")
        axes[1, j].plot(a.index, b - a, color=color, lw=2, marker="o", ms=3.5, label=name)
    axes[0, j].set_title(mtitle(m), fontsize=12, color=INK)
    axes[1, j].set_title(f"{m}：现实 − 理想" + ("" if m == "Sharpe" else f"（{UNIT[m]}）"), fontsize=12, color=INK)
    for ax in axes[:, j]:
        style(ax)
    axes[1, j].set_xlabel("N（灰底只作参考）", color=INK2)
axes[0, -1].legend(frameon=False, loc="upper left", bbox_to_anchor=(1.02, 1))
axes[1, -1].legend(frameon=False, loc="upper left", bbox_to_anchor=(1.02, 1))
fig.suptitle(f"{STRATEGY}：26 个品种 vs 24 个品种，理想 vs 现实 · X0 = {X0 / 1e4:.0f} 万", fontsize=12, color=INK)
plt.show()
for m in METRICS:
    t = ALL.pivot_table(index="N", columns=["组合", "线路"], values=m)
    parts = []
    for name, ps in SETS.items():
        o = pd.DataFrame({"理想": t[(name, "ideal")], "现实": t[(name, "real")]})
        o["现实 − 理想"] = o["现实"] - o["理想"]
        o.loc["N = 5–20 平均"] = o.loc[N_STAT].mean()
        parts.append(show(o, m, len(ps) * X0).add_prefix(f"{name} "))
    print(m if m == "Sharpe" else f"{m}：{UNIT[m]}（占各自本金的 %）")
    display(pd.concat(parts, axis=1))
val = {r: pd.DataFrame({n: stats(PNL[r].sum(axis=1).loc[n]) for n in NS}).T for r in ("ideal", "real")}   # 写 output 用（26 个品种）''')
    else:
        md("part2", """# 第二部分：组合的盈亏

上一行：三个指标（灰色理想、蓝色现实）；下一行：「现实 − 理想」。年化盈亏和最大回撤画金额（万元），右轴是占组合本金的 %。表是每个 N 的数，写成「金额（%）」，最后一行是 N = 5–20 的平均。""")
        code("all-code", '''port = {r: PNL[r].sum(axis=1) for r in ("ideal", "real")}
val = {r: pd.DataFrame({n: stats(port[r].loc[n]) for n in NS}).T for r in ("ideal", "real")}
fig, axes = plt.subplots(2, 3, figsize=(17, 9), sharex=True, layout="constrained")
for j, m in enumerate(METRICS):
    for ax in axes[:, j]:
        shade(ax)
    axes[0, j].plot(NS, val["ideal"][m], color=GREY, lw=2.2, label="理想")
    axes[0, j].plot(NS, val["real"][m], color=BLUE, lw=1.6, ls="--", label="现实")
    axes[1, j].plot(NS, val["real"][m] - val["ideal"][m], color=BLUE, lw=2, marker="o", ms=3.5)
    axes[0, j].set_title(mtitle(m, CAPITAL), fontsize=12, color=INK)
    axes[1, j].set_title(f"{m}：现实 − 理想" + ("" if m == "Sharpe" else f"（{UNIT[m]}，右轴 %）"), fontsize=12, color=INK)
    for ax in axes[:, j]:
        style(ax)
        if m != "Sharpe":
            pct_axis(ax, CAPITAL)
    axes[1, j].set_xlabel("N（灰底只作参考）", color=INK2)
axes[0, -1].legend(frameon=False, loc="upper left", bbox_to_anchor=(1.12, 1))
fig.suptitle(f"{STRATEGY}：理想 vs 现实 · {SETTING}", fontsize=12, color=INK)
plt.show()
for m in METRICS:
    o = pd.DataFrame({"理想": val["ideal"][m], "现实": val["real"][m]})
    o["现实 − 理想"] = o["现实"] - o["理想"]
    o.loc["N = 5–20 平均"] = o.loc[N_STAT].mean()
    print(m if m == "Sharpe" else f"{m}：{UNIT[m]}（占组合本金 %）")
    display(show(o, m, CAPITAL).T)''')

    md("part3", """# 第三部分：账户

全部品种合在一个账户里，本金 C = 实际能投入的资金（`CFG["capital"]`）。保证金占用 = Σ 保证金率 × |收盘持仓货值|；保证金率是品种参数 json 里每个品种一个固定值（交易所 2026-09-28 和父亲手续费表的中间值），**不是历史上每天的真实保证金**（交易所会在持仓量、临近交割、连续涨跌、节假日时分档上调）。差 = 现实 − 理想。不强平、不补钱，只记录。最后一个交易日收盘全部平仓，不算。""")
    code("acct-setup", '''keep = W[f"margin_{I}"].groupby(level=0).cumcount(ascending=False) > 0           # 去掉每个 N 的最后一个交易日
PF = pd.DataFrame({c: W[c].sum(axis=1) for c in W})[keep]
MARGIN_DIFF = W[f"margin_{R}"][keep] - W[f"margin_{I}"][keep]                  # 每个品种的保证金差''')

    md("a1-md", """## 1. 保证金占用：现实 − 理想

表：每个 N 的逐日差（万元，括号里是占当天理想保证金的 %），最后一行是 N = 5–20 合在一起。图：N = 5–20 的逐日差（颜色由浅到深是 N = 5 到 20，橙色是 N = 6）。评价区间第一天回测是空仓开始的，所以开头几天的保证金和差都偏小。""")
    code("a1-code", '''diff = PF[f"margin_{R}"] - PF[f"margin_{I}"]
pct = diff / PF[f"margin_{I}"] * 100
level = diff.index.get_level_values(0)
rows = {}
for key, idx in [(n, level == n) for n in NS] + [("N = 5–20", level.isin(N_STAT))]:
    a, b = qstats(diff[idx] / 1e4), qstats(pct[idx])
    rows[key] = {k: f"{a[k]:+.1f}（{b[k]:+.2f}%）" for k in a}
display(pd.DataFrame(rows).T)

from matplotlib.colors import LinearSegmentedColormap, Normalize
ramp = LinearSegmentedColormap.from_list("blue", ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
norm = Normalize(vmin=N_STAT[0], vmax=N_STAT[-1])
fig, ax = plt.subplots(figsize=(15, 5), layout="constrained")
for n in N_STAT:
    y = diff.loc[n] / 1e4
    ax.plot(y.index, y, color="#eb6834" if n == 6 else ramp(norm(n)), lw=1.8 if n == 6 else 0.7, zorder=3 if n == 6 else 2)
ax.set_title("N = 5–20：组合保证金占用 现实 − 理想（万元；橙色 N = 6）", fontsize=12, color=INK)
fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=ramp), ax=ax, label="N", shrink=0.8)
style(ax)
plt.show()''')

    md("a2-md", """## 2. 差得最多的日子

N = 5–20 合在一起，保证金占用「现实 − 理想」绝对值最大的 15 天（同一个交易日只留差得最多的那个 N），以及那一天差得最多的 3 个品种（万元）。""")
    code("a2-code", '''d = diff[level.isin(N_STAT)]
top = d.abs().groupby(level=1).idxmax()                                   # 每个交易日差得最多的那个 N
top = d.loc[top.to_numpy()].abs().sort_values(ascending=False).head(15).index
rows = []
for n, day in top:
    pr = MARGIN_DIFF.loc[(n, day)]
    big = pr.reindex(pr.abs().sort_values(ascending=False).index).head(3)
    rows.append({"交易日": day.date(), "N": n, "理想（万）": PF.loc[(n, day), f"margin_{I}"] / 1e4,
                 "现实（万）": PF.loc[(n, day), f"margin_{R}"] / 1e4, "差（万）": d.loc[(n, day)] / 1e4,
                 "差占理想（%）": d.loc[(n, day)] / PF.loc[(n, day), f"margin_{I}"] * 100,
                 "差得最多的 3 个品种（万）": "、".join(f"{CODE[p]} {v / 1e4:+.1f}" for p, v in big.items())})
display(pd.DataFrame(rows).round(2))''')

    md("a3-md", """## 3. 本金 C：权益、保证金和安全垫

账户开始时投入本金 C（实际能投入的资金），盈亏为 0、保证金占用为 0；之后每天：
- **权益** = C + 累计盈亏（成本后）；
- **保证金占用** = Σ 保证金率 × |收盘持仓货值|；
- **安全垫**（可用资金）= 权益 − 保证金占用。权益线必须在保证金线上面，两条线离得越近越危险；安全垫跌破 0 就是 C 不够。

N = 5–20 每个 N 一张图：上面四条线（灰色理想、蓝色现实；实线权益、虚线保证金），下面是两条线路的安全垫。表：**最低本金**（安全垫刚好碰到 0 的本金，= 5 年里「保证金占用 − 累计盈亏」的最高值）和它是否超过 C；再两张表，每个 N 三行：权益的理想、现实、差，安全垫的理想、现实、差（逐日取统计量）。想看别的本金，改 `CFG["capital"]` 重跑本页。

只有这一条历史路径：大回撤如果出现在最高保证金的时候，需要的本金还会更多。""")
    code("a3-code", '''ACCOUNT_NS = N_STAT                                                       # N = 5–20 每个 N 一张图
paths = {(n, r): pd.DataFrame({"cum": PF.loc[n, f"pnl_{c}"].cumsum(), "margin": PF.loc[n, f"margin_{c}"]})
         for n in ACCOUNT_NS for r, c in (("ideal", I), ("real", R))}
need = {k: float((v["margin"] - v["cum"]).max()) for k, v in paths.items()}              # 最低本金：安全垫刚好碰到 0
t = pd.DataFrame({n: {"理想（万）": need[(n, "ideal")] / 1e4, "现实（万）": need[(n, "real")] / 1e4} for n in ACCOUNT_NS}).T
t["现实 − 理想（万）"] = t["现实（万）"] - t["理想（万）"]
t["现实比 C 少要（万）"] = C / 1e4 - t["现实（万）"]
print(f"本金 C = {C / 1e4:.0f} 万；最低本金（负数 = 比 C 多要，安全垫会跌破 0）")
display(t.rename_axis("N").round(1))
rows = {"权益": [], "安全垫": []}
for n in ACCOUNT_NS:
    eq = {r: C + paths[(n, r)]["cum"] for r in ("ideal", "real")}
    pad = {r: eq[r] - paths[(n, r)]["margin"] for r in ("ideal", "real")}
    fig, axes = plt.subplots(2, 1, figsize=(15, 6.5), sharex=True, height_ratios=[2, 1], layout="constrained")
    for r, color, label in (("ideal", GREY, "理想"), ("real", BLUE, "现实")):
        lw = 2 if r == "ideal" else 1.2
        axes[0].plot(eq[r].index, eq[r] / 1e4, color=color, lw=lw, label=f"权益，{label}")
        axes[0].plot(eq[r].index, paths[(n, r)]["margin"] / 1e4, color=color, lw=lw, ls="--", label=f"保证金占用，{label}")
        axes[1].plot(pad[r].index, pad[r] / 1e4, color=color, lw=lw, label=f"安全垫，{label}")
    axes[0].set_title(f"{STRATEGY} · N = {n}：本金 C = {C / 1e4:.0f} 万（万元）", fontsize=12, color=INK)
    axes[1].set_title("安全垫 = 权益 − 保证金占用（万元）", fontsize=11, color=INK)
    for ax in axes:
        ax.legend(frameon=False, loc="upper left", ncol=2)
        style(ax, zero=ax is axes[1])
    plt.show()
    for kind, v in (("权益", eq), ("安全垫", pad)):
        for label, x in (("理想", v["ideal"]), ("现实", v["real"]), ("差：现实 − 理想", v["real"] - v["ideal"])):
            rows[kind].append({"N": n, "项目": label, **{k: round(val / 1e4, 1) for k, val in qstats(x).items()}})
for kind in ("权益", "安全垫"):
    print(f"{kind}（万元），本金 C = {C / 1e4:.0f} 万")
    display(pd.DataFrame(rows[kind]).set_index(["N", "项目"]))''')

    md("out-md", """# 写进 output

- `组合_现实.csv`：现实线路每个 (N, 交易日) 的组合盈亏、保证金占用、总货值（元）；
- `随N_现实.csv`：第二部分现实线路的三个指标（金额是万元）。""")
    code("out-code", '''OUTDIR.mkdir(parents=True, exist_ok=True)
book = D.assign(gross=D[f"exposure_{R}"].abs()).groupby(["n", "trading_day"])[[f"pnl_{R}", f"margin_{R}", "gross"]].sum()
book.columns = ["pnl", "margin", "gross"]
book.round(2).to_csv(OUTDIR / "组合_现实.csv")
val["real"].rename_axis("N").round(4).to_csv(OUTDIR / "随N_现实.csv")
print(f"已写：{OUTDIR.relative_to(SALT04_ROOT)}/组合_现实.csv、随N_现实.csv")''')
    return _book(cells)


TEST_LOAD = '''
STRATS = __STRATS__                                                     # 策略 → 说明
SHORT = {k: f"{k[-5:]} {v}" for k, v in STRATS.items()}                  # 图例用
COLOR = dict(zip(STRATS, [GREY, BLUE, "#eb6834", "#1baf7a"]))
BASE = "Mom_N_pAll0"


def load(name, kind):
    """读一个策略 output/ 里的 组合_<kind>.csv；每个 N 最后一个交易日收盘全部平仓，保证金、货值记成缺失。"""
    f = SALT04_ROOT / "策略" / name / "output" / f"组合_{kind}.csv"
    if not f.exists():
        return None
    x = pd.read_csv(f, parse_dates=["trading_day"]).set_index(["n", "trading_day"]).sort_index()
    last = x.groupby(level=0).cumcount(ascending=False) == 0
    x.loc[last, ["margin", "gross"]] = np.nan
    return x'''


def _strats() -> str:
    return "{" + ", ".join(f'"{k}": "{v["title"].split("（")[0]}"' for k, v in STRATEGIES.items() if k in COMPARED) + "}"


# ================================================================ test · 四个策略理想对比
def compare() -> dict:
    cells = []
    md = lambda cid, t: cells.append(_cell("markdown", cid, t))
    code = lambda cid, t: cells.append(_cell("code", cid, t))
    md("intro", f"""# test · Mom_N_pAll0-3 理想对比（24 个品种，2021-10-08 到 2026-09-30，N = 1–30）

四个策略用同一份信号，只差每个持仓段的货值：

| 策略 | 截面（品种之间） | 时序（同一品种随时间） | 每段货值 |
|---|---|---|---|
| Mom_N_pAll0 | 货值相等 | 不调 | X0 |
| Mom_N_pAll1 | 货值相等 | 按自身常态调到风险相近 | X0 × f |
| Mom_N_pAll2 | 风险相近（常态波动） | 不调 | X0 × w |
| Mom_N_pAll3 | 风险相近 | 风险相近 | X0 × w × f |

本页只读各策略 `output/` 里的 `组合_理想.csv`（由各自的 1_研究 写出）和 `组合_现实.csv`（由各自的 2_执行 写出），不重复计算。

**共同尺度（控制为 1 的东西）：** 每个策略、每个 N 乘一个常数，让平均总保证金等于 Mom_N_pAll0（等货值）在这个 N 的平均总保证金（准备金）。这个常数不改变 Sharpe，只是把四个策略放到同样的资金占用上比。年化盈亏、最大回撤写成「金额（占准备金 %）」，准备金取 N = 5–20 的中位数。

- **第一部分：** 三个指标随 N；
- **第二部分：** 同样平均保证金下，各策略的缩放倍数、货值、保证金摆动、保证金峰值、本金 C 下的最低安全垫；
- **第三部分：** 叠加是不是至少不变差：Sharpe 提升和交互项；
- **第四部分：** 每个半年，谁比 Mom_N_pAll0 好；
- **第五部分：** 研究的提升落到现实还剩多少（需要各策略的 2_执行 已经跑过）。

图画 N = 1–30，灰底只作参考；跨 N 的统计只用 N = 5–20。只给表和图，不下结论。""")
    code("setup", COMMON + UNIVERSE + TEST_LOAD.replace("__STRATS__", _strats()) + '''


IDEAL = {k: load(k, "理想") for k in STRATS}
REAL = {k: load(k, "现实") for k in STRATS}
missing = [k for k, v in IDEAL.items() if v is None]
assert not missing, f"先运行这些策略的 1_研究：{missing}"
DAYS = pd.DatetimeIndex(np.sort(IDEAL[BASE].index.get_level_values(1).unique()))
NS = sorted(IDEAL[BASE].index.get_level_values(0).unique())
DPY = days_per_year(DAYS)
lot = {p: 1.0 for p in PRODUCTS}                                         # 本页不按单手货值分组''' + HELPERS + '''


RESERVE = IDEAL[BASE]["margin"].groupby(level=0).mean()                  # 每个 N：Mom_N_pAll0 的平均总保证金 = 准备金
RES = float(RESERVE.loc[N_STAT].median())                               # 百分比的分母
level = IDEAL[BASE].index.get_level_values(0)
SCALE = {k: RESERVE / v["margin"].groupby(level=0).mean() for k, v in IDEAL.items()}
PNL = {k: v["pnl"] * SCALE[k].reindex(level).to_numpy() for k, v in IDEAL.items()}
MARGIN = {k: v["margin"] * SCALE[k].reindex(level).to_numpy() for k, v in IDEAL.items()}
GROSS = {k: v["gross"] * SCALE[k].reindex(level).to_numpy() for k, v in IDEAL.items()}
SCALE_SETTING = f"理想 · 每个策略缩放到 Mom_N_pAll0 的平均总保证金（N = 5–20 中位 {RES / 1e4:.0f} 万）"
print("共同尺度：" + SCALE_SETTING)''')

    md("p1-md", "# 第一部分：三个指标随 N\n\n年化盈亏、最大回撤是金额（万元），右轴是占准备金的 %；表写成「金额（%）」，最后一行是 N = 5–20 的中位数。")
    code("p1-code", '''val = {k: pd.DataFrame({n: stats(PNL[k].loc[n]) for n in NS}).T for k in STRATS}
fig, axes = plt.subplots(1, 3, figsize=(18, 5.4), layout="constrained")
for ax, m in zip(axes, METRICS):
    shade(ax)
    for k in STRATS:
        ax.plot(NS, val[k][m], color=COLOR[k], lw=2.4 if k == BASE else 1.8, marker="o", ms=3, label=SHORT[k])
    ax.set_title(m if m == "Sharpe" else f"{m}（{UNIT[m]}；右轴 = 占准备金 {RES / 1e4:.0f} 万的 %）", fontsize=12, color=INK)
    ax.set_xlabel("N（灰底只作参考）", color=INK2)
    style(ax)
    if m != "Sharpe":
        pct_axis(ax, RES)
axes[0].legend(frameon=False)
fig.suptitle(SCALE_SETTING, fontsize=12, color=INK)
plt.show()
for m in METRICS:
    t = pd.DataFrame({k: val[k][m] for k in STRATS})
    t.loc["N = 5–20 中位"] = t.loc[N_STAT].median()
    print(m if m == "Sharpe" else f"{m}：{UNIT[m]}（占准备金 %）")
    display(show(t, m, RES).T)''')

    md("p2-md", """# 第二部分：同样平均保证金下的资金占用

每个策略在 N = 5–20 上的中位数：缩放倍数（平均总保证金调到准备金要乘的数）、平均总货值、保证金 CV（总保证金每天摆动的程度）、保证金最高、本金 C 下的最低安全垫（C + 累计盈亏 − 保证金占用的最低值）。图：保证金 CV 随 N。""")
    code("p2-code", '''rows, cv = {}, {}
for k in STRATS:
    x = {}
    for n in N_STAT:
        mg = MARGIN[k].loc[n]
        pad = C + PNL[k].loc[n].cumsum() - mg
        x[n] = {"缩放倍数": SCALE[k].loc[n], "平均总货值（万）": GROSS[k].loc[n].mean() / 1e4, "保证金 CV（%）": mg.std() / mg.mean() * 100,
                "保证金最高（万）": mg.max() / 1e4, f"C = {C / 1e4:.0f} 万时最低安全垫（万）": pad.min() / 1e4}
    rows[k] = pd.DataFrame(x).T.median()
    cv[k] = pd.Series({n: MARGIN[k].loc[n].std() / MARGIN[k].loc[n].mean() * 100 for n in NS})
print(f"N = 5–20 的中位数；本金 C = {C / 1e4:.0f} 万")
display(pd.DataFrame(rows).T.round(2))
fig, ax = plt.subplots(figsize=(10, 4.5), layout="constrained")
shade(ax)
for k in STRATS:
    ax.plot(NS, cv[k], color=COLOR[k], lw=2, marker="o", ms=3, label=SHORT[k])
ax.set_title("总保证金的 CV（%）", fontsize=12, color=INK)
ax.set_xlabel("N（灰底只作参考）", color=INK2)
ax.legend(frameon=False)
style(ax, zero=False)
plt.show()''')

    md("p3-md", """# 第三部分：叠加是不是至少不变差

Sharpe 提升 = 策略 − Mom_N_pAll0（不受缩放影响）。交互 = pAll3 的提升 − pAll1 的提升 − pAll2 的提升：为正说明叠加比单独相加还好，为负说明互相抵消。最后一行：N = 5–20 里 pAll3 不低于 pAll1、pAll2 中较好那个的 N 个数。""")
    code("p3-code", '''sr = pd.DataFrame({k: val[k]["Sharpe"] for k in STRATS})
lift = sr[["Mom_N_pAll1", "Mom_N_pAll2", "Mom_N_pAll3"]].sub(sr[BASE], axis=0)
lift["交互"] = lift["Mom_N_pAll3"] - lift["Mom_N_pAll1"] - lift["Mom_N_pAll2"]
fig, ax = plt.subplots(figsize=(12, 4.8), layout="constrained")
shade(ax)
for k in ("Mom_N_pAll1", "Mom_N_pAll2", "Mom_N_pAll3"):
    ax.plot(NS, lift[k], color=COLOR[k], lw=2, marker="o", ms=3, label=f"{SHORT[k]} − pAll0")
ax.plot(NS, lift["交互"], color=INK, lw=1.4, ls="--", label="交互")
ax.set_title("Sharpe 提升（相对 Mom_N_pAll0）", fontsize=12, color=INK)
ax.set_xlabel("N（灰底只作参考）", color=INK2)
ax.legend(frameon=False, ncol=2)
style(ax)
plt.show()
display(lift.round(3).T)
print("N = 5–20 的统计量")
display(pd.DataFrame({c: {k: round(v, 3) for k, v in qstats(lift[c].loc[N_STAT]).items()} for c in lift.columns}).T)
both = (sr["Mom_N_pAll3"] >= sr[["Mom_N_pAll1", "Mom_N_pAll2"]].max(axis=1)).loc[N_STAT]
print(f"N = 5–20 的 {len(N_STAT)} 个 N 里，pAll3 的 Sharpe 不低于 pAll1、pAll2 中较好那个的有 {int(both.sum())} 个。")''')

    md("p4-md", "# 第四部分：每个半年\n\n每个半年（从 2021-10-08 起每满半年一段，共 10 段），N = 5–20 的 16 个 N 里，各策略 Sharpe 高于 Mom_N_pAll0 的个数。")
    code("p4-code", '''HALF = pd.Series(half_year_periods(DAYS), index=DAYS)
label = {h: f"{g.index[0]:%y-%m-%d} 到 {g.index[-1]:%y-%m-%d}" for h, g in HALF.groupby(HALF)}
part = lambda x: x.groupby(HALF.reindex(x.index).to_numpy())
half_sr = {k: pd.DataFrame({n: part(PNL[k].loc[n]).mean() / part(PNL[k].loc[n]).std() for n in N_STAT}) for k in STRATS}
cnt = pd.DataFrame({k: (half_sr[k] > half_sr[BASE]).sum(axis=1) for k in STRATS if k != BASE}).T
cnt.columns = [label[h] for h in cnt.columns]
display(cnt)''')

    md("p5-md", """# 第五部分：研究的提升落到现实还剩多少

- **研究提升** = 策略理想的 Sharpe − Mom_N_pAll0 理想的 Sharpe；
- **执行提升** = 策略现实的 Sharpe − Mom_N_pAll0 现实的 Sharpe；
- **保留率** = 执行提升 ÷ 研究提升。

Sharpe 不受缩放影响，所以直接用各策略 output 里的现实线路。""")
    code("p5-code", '''if any(v is None for v in REAL.values()):
    print("还有策略没跑 2_执行：", [k for k, v in REAL.items() if v is None])
else:
    sr_real = pd.DataFrame({k: {n: stats(v["pnl"].loc[n])["Sharpe"] for n in NS} for k, v in REAL.items()})
    rows = []
    for k in ("Mom_N_pAll1", "Mom_N_pAll2", "Mom_N_pAll3"):
        r = (sr[k] - sr[BASE]).loc[N_STAT]
        e = (sr_real[k] - sr_real[BASE]).loc[N_STAT]
        for label, x in (("研究提升", r), ("执行提升", e), ("保留率", e / r)):
            rows.append({"策略": k, "项目": label, **{q: round(v, 3) for q, v in qstats(x).items()}})
    print("N = 5–20 的统计量（保留率在研究提升接近 0 时不稳定）")
    display(pd.DataFrame(rows).set_index(["策略", "项目"]))''')

    md("read", """## 读法

- 第一部分：同样的平均资金占用下，哪个策略的年化盈亏更多、回撤更小、Sharpe 更高，在 N = 5–20 里是否一致。
- 第二部分：改善要付出什么：保证金摆动多大、峰值多高，C 下的安全垫会不会变薄。
- 第三、四部分：叠加是不是至少不变差，提升是不是每个半年都有。
- 第五部分：研究的提升在整数手下还剩多少。
- 这里的发现整理好以后，归到对应策略或写进经验.md；改了策略的定义就记进[版本足迹](../../documents/版本足迹.md)。""")
    return _book(cells)


# ================================================================ test · 现实回测
def showcase() -> dict:
    cells = []
    md = lambda cid, t: cells.append(_cell("markdown", cid, t))
    code = lambda cid, t: cells.append(_cell("code", cid, t))
    md("intro", """# test · 现实回测（Mom_N_pAll0-3；24 个品种，2021-10-08 到 2026-09-30）

各策略按整数手（四舍五入、至少 1 手）交易会是什么样子，只有三张总图，不做分析。只读各策略 `output/组合_现实.csv`（由各自的 2_执行 写出），金额是各自 X0 下的实际数，没有缩放。

1. 三个指标随 N；
2. 每个半年 × N 的年化盈亏；
3. 本金 C 下的权益曲线（N = 5–20）。

设定印在第一个代码格的输出和图的标题里。年化盈亏、最大回撤是金额（万元），右轴或格子里括号是占组合本金的 %；热力图挣钱红、亏钱蓝。""")
    code("setup", COMMON + UNIVERSE + TEST_LOAD.replace("__STRATS__", _strats()) + '''
from matplotlib.colors import LinearSegmentedColormap, Normalize


REAL = {k: load(k, "现实") for k in STRATS}
REAL = {k: v for k, v in REAL.items() if v is not None}
print("有现实线路结果的策略：", list(REAL))
DAYS = pd.DatetimeIndex(np.sort(next(iter(REAL.values())).index.get_level_values(1).unique()))
NS = sorted(next(iter(REAL.values())).index.get_level_values(0).unique())
DPY = days_per_year(DAYS)
lot = {p: 1.0 for p in PRODUCTS}                                         # 本页不按单手货值分组''' + HELPERS)
    md("f1-md", "## 1. 三个指标随 N（现实线路）")
    code("f1-code", '''val = {k: pd.DataFrame({n: stats(v["pnl"].loc[n]) for n in NS}).T for k, v in REAL.items()}
fig, axes = plt.subplots(1, 3, figsize=(18, 5), layout="constrained")
for ax, m in zip(axes, METRICS):
    shade(ax)
    for k, v in val.items():
        ax.plot(NS, v[m], color=COLOR[k], lw=2, marker="o", ms=3.5, label=SHORT[k])
    ax.set_title(mtitle(m, CAPITAL), fontsize=12, color=INK)
    ax.set_xlabel("N（灰底只作参考）", color=INK2)
    style(ax)
    if m != "Sharpe":
        pct_axis(ax, CAPITAL)
axes[0].legend(frameon=False)
fig.suptitle("现实 · " + SETTING, fontsize=12, color=INK)
plt.show()''')
    md("f2-md", "## 2. 每个半年 × N 的年化盈亏（现实线路；每格：万元/年（占组合本金 %））")
    code("f2-code", '''HALF = pd.Series(half_year_periods(DAYS), index=DAYS)
label = {k: f"{g.index[0]:%y-%m-%d} 到 {g.index[-1]:%y-%m-%d}" for k, g in HALF.groupby(HALF)}
fig, axes = plt.subplots(len(REAL), 1, figsize=(24, 8 * len(REAL)), squeeze=False, layout="constrained")
for ax, (k, v) in zip(axes[:, 0], REAL.items()):
    grid = {}
    for n in NS:
        x = v["pnl"].loc[n]
        g = x.groupby(HALF.reindex(x.index).to_numpy())
        grid[n] = g.sum() / (g.size() / DPY) / 1e4
    heat(ax, pd.DataFrame(grid).rename(index=label), f"{k}（现实）：年化盈亏（每格：万元/年（占组合本金 %））", "{:+.0f}", capital=CAPITAL)
fig.suptitle("现实 · " + SETTING, fontsize=12, color=INK)
plt.show()''')
    md("f3-md", "## 3. 本金 C 下的权益曲线（现实线路，N = 5–20）\n\n权益 = C + 累计盈亏（成本后）；虚线是本金 C。颜色由浅到深是 N = 5 到 20。")
    code("f3-code", '''ramp = LinearSegmentedColormap.from_list("blue", ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"])
norm = Normalize(vmin=N_STAT[0], vmax=N_STAT[-1])
fig, axes = plt.subplots(len(REAL), 1, figsize=(16, 4.5 * len(REAL)), sharex=True, sharey=True, squeeze=False, layout="constrained")
for ax, (k, v) in zip(axes[:, 0], REAL.items()):
    for n in N_STAT:
        eq = (C + v["pnl"].loc[n].cumsum()) / 1e4
        ax.plot(eq.index, eq, color=ramp(norm(n)), lw=1)
    ax.axhline(C / 1e4, color=INK2, lw=1, ls="--")
    ax.set_title(f"{k}（现实）：权益（万元），本金 C = {C / 1e4:.0f} 万", fontsize=12, color=INK)
    style(ax, zero=False)
fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=ramp), ax=axes[:, 0].tolist(), label="N", shrink=0.6)
fig.suptitle("现实 · " + SETTING, fontsize=12, color=INK)
plt.show()''')
    return _book(cells)


# ================================================================ 品种：backtest.ipynb（生成 <交易所>/<品种>/output/）
def product(pid: str, name: str) -> dict:
    cells = []
    md = lambda cid, t: cells.append(_cell("markdown", cid, t.replace("{pid}", pid).replace("{name}", name)))
    code = lambda cid, t: cells.append(_cell("code", cid, t.replace("{pid}", pid)))
    md("intro", """# {pid} {name}：回测与仓位线路（N = 1–30，2021-10-08 到 2026-09-30）

本页生成这个品种后面要用的全部数据，写进本文件夹的 `output/`。每一步调用 src（`salt04.run`、`salt04.sizing`、`salt04.product`），只打印核对结果，不展示随 N 的变化。模板在 `src/salt04/scaffold.py`（`python -m salt04.scaffold --products`）。

线路 = 仓位规则 × 执行，目标货值 X0（`CFG["notional"]`，值印在第 1 步的输出里）：

| 仓位规则 | 每段货值 | 用到它的策略 |
|---|---|---|
| `orig` | 100 万（`CFG["orig_notional"]`） | 原始策略（研究起点） |
| `base` | X0 | Mom_N_pAll0（等货值） |
| `ts1` | X0 × f | Mom_N_pAll1（时序） |
| `cs1` | X0 × w | Mom_N_pAll2（截面） |
| `ts1cs1` | X0 × w × f | Mom_N_pAll3（时序 + 截面） |

执行：`ideal` 不取整（÷ 单手货值 L，L = 开仓参考价 × 乘数），`real` 四舍五入、至少 1 手。f = clip(1 ÷ m, 0.5, 2)，m = 开仓前一交易日的 ATR ÷ 常态；w = (1 ÷ 常态) ÷ 截面品种（26 个去掉 IC、T）(1 ÷ 常态) 的平均，也取开仓前一交易日。ATR、常态都往前读 2 年。

1. 读行情、波动、截面权重、保证金率；
2. 回测：每个 N 跑一次 `run_days`，开理想手数（就是 `base_ideal`）；
3. 每个持仓段：单手货值、m、f、w、每手盈亏、各线路手数；
4. 各线路逐日盯市、保证金占用、指标；
5. 写文件：本文件夹的 `fills.csv`、`trades.csv`（`base_ideal` 的原始记录）；`output/table/` 的 `segments`、`daily`、`metrics`、`prices`；`output/account/account.csv`。""")
    code("setup", """import json
from pathlib import Path

import numpy as np
import pandas as pd
from saltcore import account as acct
from saltcore import backtest as bt

import salt04
from salt04 import product, sizing

PRODUCT_ID = "{pid}"
CFG = salt04.CFG                                   # N = 1–30，评价区间 2021-10-08 到 2026-09-30
X0 = CFG["notional"]                               # 每个持仓段的目标货值 X0
ROUTES = list(product.ROUTES)                      # orig / base / ts1 / cs1 / ts1cs1 × ideal / real
ITEMS = json.loads(Path(CFG["instruments"]).read_text(encoding="utf-8"))""")
    md("s1", "## 1. 读行情、波动、截面权重和保证金率")
    code("load", """data = salt04.load(PRODUCT_ID, cfg=CFG)
mult = data.params["multiplier"]
vol = sizing.vol_table(PRODUCT_ID, data.days[0], data.days[-1], data.calendar)         # 每个交易日的 ATR、常态、m
normal = sizing.normals(list(ITEMS), data.days[0], data.days[-1], data.calendar)        # 全部品种每天的常态
weight = sizing.cross_weights(normal)[PRODUCT_ID]                                       # 这个品种每天的截面权重 w
rate = acct.margin_rates({PRODUCT_ID: ITEMS[PRODUCT_ID]}, data.days)[PRODUCT_ID].to_numpy()   # 保证金率（json 里的固定值）
w_eval = weight.reindex(data.days)
print(f"{PRODUCT_ID}：X0 = {X0 / 1e4:.0f} 万；{data.days[0]:%Y-%m-%d} 到 {data.days[-1]:%Y-%m-%d}，{len(data.days)} 个交易日，{len(data.rolls)} 次换月；"
      f"乘数 {mult:g}，手续费率 {data.params['fee_rate']:g}，滑点 {data.params['slippage_ticks']:g} tick，保证金率 {rate[0]:.2%}；"
      f"截面权重 w 中位 {w_eval.median():.2f}（{w_eval.min():.2f} 到 {w_eval.max():.2f}）。")""")
    md("s2", "## 2. 回测：每个 N 跑一次，开理想手数")
    code("backtest", """runs = {}
for n in CFG["n_grid"]:
    r = salt04.backtest(data, n, cfg=CFG)                                           # fills、trades、daily（理想手数）
    np.testing.assert_allclose(r["daily"]["pnl"].sum(), r["trades"]["net_pnl"].sum(), rtol=0, atol=1e-6, err_msg=f"N={n} 对账")
    runs[n] = r
print(f"N = {min(runs)}–{max(runs)} 回测完成，每个 N 的逐日盈亏合计都等于交易表净盈亏合计。")""")
    md("s3", "## 3. 每个持仓段：单手货值、m、f、w、每手盈亏、各线路的手数")
    code("segments", """seg = {}
for n, r in runs.items():
    s = sizing.segments(r["fills"], mult, vol, weight)                              # 每段：开仓日、方向、开仓价、L、m、f、w、手数
    np.testing.assert_allclose(s["lots"], X0 / s["L"], rtol=1e-12)                  # run_days 开的是理想手数
    per = r["trades"].groupby("segment_id")[["net_pnl", "gross_pnl"]].sum().reindex(s["segment_id"]).to_numpy()
    s["net_per_lot"] = per[:, 0] / s["lots"].to_numpy()                             # 每手盈亏，和手数无关
    s["gross_per_lot"] = per[:, 1] / s["lots"].to_numpy()
    lots = product.route_lots(s)
    for k in ROUTES:
        s[f"lots_{k}"] = lots[k].to_numpy()
    seg[n] = s.assign(n=n)
short = sum(int(s["short_history"].sum()) for s in seg.values())
print(f"持仓段合计 {sum(len(s) for s in seg.values())} 个；开仓时常态不满一年、用全部已有历史的 {short} 个。")""")
    md("s4", "## 4. 各线路逐日盯市、保证金占用、指标")
    code("routes", """daily, account, metrics = [], [], []
for n, r in runs.items():
    s = seg[n]
    day = pd.DataFrame({"n": n, "trading_day": data.days})
    acc = pd.DataFrame({"n": n, "trading_day": data.days, "margin_rate": rate})
    for k in ROUTES:
        lots = s.set_index("segment_id")[f"lots_{k}"]
        d = r["daily"] if k == product.BASE else bt.daily_pnl(sizing.scale_fills(r["fills"], lots), data.closes, mult, data.days)
        # 核对：这条线路的总盈亏 = Σ 每段每手盈亏 × 手数
        np.testing.assert_allclose(d["pnl"].sum(), float((s["net_per_lot"] * s[f"lots_{k}"]).sum()), rtol=1e-9, atol=1e-4,
                                   err_msg=f"N={n} {k}")
        day[f"pnl_{k}"] = d["pnl"].to_numpy()
        day[f"exposure_{k}"] = d["exposure"].to_numpy()
        if k == product.BASE:
            day[f"fee_{k}"] = d["fee"].to_numpy()
            day[f"slippage_{k}"] = d["slippage"].to_numpy()
        acc[f"margin_{k}"] = rate * np.abs(d["exposure"].to_numpy())                # 保证金占用 = 保证金率 × |货值|
        metrics.append({"route": k, "n": n, **product.route_metrics(d, product.route_capital(k), len(s), data.days)})
    daily.append(day)
    account.append(acc)
print(f"{len(ROUTES)} 条线路 × {len(runs)} 个 N 的逐日盯市完成，每条线路的总盈亏都和持仓段表对上。")""")
    md("s5", "## 5. 写文件")
    code("write", """first = lambda x: x[["n"] + [c for c in x.columns if c != "n"]]
fills = first(pd.concat([r["fills"].assign(n=n) for n, r in runs.items()], ignore_index=True))
trades = first(pd.concat([r["trades"].assign(n=n) for n, r in runs.items()], ignore_index=True))
segments = first(pd.concat(seg.values(), ignore_index=True))
daily = pd.concat(daily, ignore_index=True)
account = pd.concat(account, ignore_index=True)
metrics = pd.DataFrame(metrics)
prices = (data.daily[["trading_day", "contract", "close"]]
          .merge(data.adjusted[["trading_day", "close"]].rename(columns={"close": "adj_close"}), on="trading_day")
          .query("trading_day in @data.days").reset_index(drop=True))

raw = product.folder(PRODUCT_ID)                                                    # 本文件夹：原始记录
fills.to_csv(raw / "fills.csv", index=False)
trades.to_csv(raw / "trades.csv", index=False)
table, acc_dir = product.output_dir(PRODUCT_ID) / "table", product.output_dir(PRODUCT_ID) / "account"
table.mkdir(parents=True, exist_ok=True)
acc_dir.mkdir(parents=True, exist_ok=True)
segments.to_csv(table / "segments.csv", index=False)
metrics.to_csv(table / "metrics.csv", index=False)
prices.to_csv(table / "prices.csv", index=False)
money = [c for c in daily.columns if c not in ("n", "trading_day")]
daily.round({c: 2 for c in money}).to_csv(table / "daily.csv", index=False)               # 元，保留到分
margin = [c for c in account.columns if c.startswith("margin_") and c != "margin_rate"]
account.round({c: 2 for c in margin}).to_csv(acc_dir / "account.csv", index=False)
print("已写：本文件夹的 fills.csv、trades.csv；output/table/segments、daily、metrics、prices；"
      "output/account/account。")""")
    return {"cells": cells, "metadata": KERNEL, "nbformat": 4, "nbformat_minor": 5}


def scaffold(names: list[str] | None = None, *, overwrite: bool = False) -> list[Path]:
    """写出各策略的 1_研究、2_执行，以及 test 里的两个模板 notebook。已有文件默认不覆盖。"""
    jobs = []
    for n in names or list(STRATEGIES):
        jobs += [(folder(n) / "1_研究.ipynb", lambda n=n: research(n)), (folder(n) / "2_执行.ipynb", lambda n=n: execution(n))]
    jobs += [(STRATEGY_ROOT / "test" / "Mom_N_pAll0-3_理想对比.ipynb", compare), (STRATEGY_ROOT / "test" / "现实回测.ipynb", showcase)]
    written = []
    for target, build in jobs:
        if target.exists() and not overwrite:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written.append(target)
    return written


def products() -> list[Path]:
    """写出全部品种的 backtest.ipynb（总是覆盖：品种 notebook 的输出只是核对信息，结果都在 output/）。"""
    from .product import folder as product_folder
    items = json.loads(Path(_CFG["instruments"]).read_text(encoding="utf-8"))
    written = []
    for pid, item in items.items():
        target = product_folder(pid) / "backtest.ipynb"
        target.write_text(json.dumps(product(pid, item["name_cn"]), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written.append(target)
    return written


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="写模板 notebook")
    parser.add_argument("names", nargs="*", help="策略名（默认全部）")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--products", action="store_true", help="只写品种的 backtest.ipynb")
    args = parser.parse_args()
    paths = products() if args.products else scaffold(args.names or None, overwrite=args.overwrite)
    for path in paths:
        print("written", path.relative_to(SALT04_ROOT))
