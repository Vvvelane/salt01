"""按研究品种（config scope）生成 ``<交易所>/<品种>/pipeline.ipynb``。各品种只有 ``PRODUCT_ID`` 不同；
第一格是可调参数，生成后在 notebook 里改。已有文件默认不覆盖。
"""

from __future__ import annotations

import json
from pathlib import Path

from core.outputs import product_dir
from market.source import instrument

KERNEL = {
    "kernelspec": {"display_name": "salt01-workspace (3.12.13)", "language": "python", "name": "python3"},
    "language_info": {"name": "python", "version": "3.12.13"},
}


def _md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def _code(text: str) -> dict:
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [],
            "source": text.strip("\n").splitlines(keepends=True)}


def notebook(product_id: str, name_cn: str) -> dict:
    cells = [
        _code(f"""
PRODUCT_ID = "{product_id}"

# 参数（实际取值以 outputs/*/params.json 为准）
LABEL_SETS = [(0.5, 2), (1.0, 5), (1.5, 9), (2.0, 15)]  # (k_L, T)：T 取每日触达增量仍 ≥ 峰值 25% 的拐点（固定，2026-12-13）
# ES1 两档 k_E（固定，2026-12-10）：Dense 多样本（每 100 日约 70）、Balanced 均衡（约 39）
K_E_FIXED = {{"Dense": 0.35, "Balanced": 1.0}}   # ES1_DailyClose_Fixed_<档>：H = k_E · Q_D · P_base（Q_D 取 Cycle 起点）
K_E_ATR = {{"Dense": 0.25, "Balanced": 0.65}}    # ES1_DailyClose_Dynamic_ATR_<档>：H = k_E · Q^ATR_D · P_base（Cycle 起点）
K_G = 10                  # Gap（固定，2026-12-10）：R_gap = |O − C| / (C · G_D) ≤ k_G 合格
"""),
        _md(f"""
# {product_id} {name_cn} · SALT03 采样与标签

market → es → gap → label → event；src 只计算，由本 notebook 的 `save` 写到 `outputs/`。
"""),
        _code("""
import json
from datetime import datetime

import pandas as pd
from IPython.display import display

from core import CODE_VERSION, CONFIGS, LABEL_TYPE, dist_table, label_set_name, load_config, output_dir, period, product_dir
from es import ES1, es_table
from event import assemble
from gap import first_open
from label import triple_barrier
from market import fixed_q, prepare_market

pd.set_option("display.max_columns", 40)
pd.set_option("display.width", 200)
pd.set_option("display.float_format", "{:.4g}".format)

CFG = load_config()
FOLDER = product_dir(PRODUCT_ID)


def save(module, tables, params, sub=None):
    \"\"\"写一个产物文件夹 outputs/<module>/[<sub>/]：先清空，再写各表的 csv 与 params.json（品种、时间划分、参数、上游、代码版本、生成时间）。\"\"\"
    path = output_dir(FOLDER, module, sub)
    path.mkdir(parents=True, exist_ok=True)
    for old in path.glob("*"):
        if old.is_file():
            old.unlink()
    for name, frame in tables.items():
        frame.to_csv(path / f"{name}.csv", index=False, encoding="utf-8-sig")
    meta = {"module": module, "sub": sub, "product_id": PRODUCT_ID, "window": {k: f"{v:%Y-%m-%d}" for k, v in W.items()},
            **params, "rows": {k: len(v) for k, v in tables.items()}, "code_version": CODE_VERSION,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds")}
    (path / "params.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
"""),
        _md("""
## 1. Market
"""),
        _code("""
market = prepare_market(PRODUCT_ID, CFG)
W, daily = market.window, market.daily
save("market", {"daily": daily, "rolls": market.rolls},
     {"dropped_bars": market.dropped, "path_bars": len(market.path), "contracts": int(market.segments["contract"].nunique())})
part = period(daily["trading_day"], W)
print({k: f"{v:%Y-%m-%d}" for k, v in W.items()})
print(f"{daily['trading_day'].min():%Y-%m-%d} 到 {daily['trading_day'].max():%Y-%m-%d}，{len(daily)} 个交易日，"
      f"{market.segments['contract'].nunique()} 张合约，{len(market.rolls)} 次换月，研究路径 {len(market.path):,} 根 1min")
display(pd.crosstab(daily["deploy_status"], part).reindex(columns=["预热", "Development", "Hold-out"], fill_value=0))
dev = daily[part == "Development"]
pd.concat({c: dist_table(dev, c) for c in ("q", "atr")}).droplevel(1)
"""),
        _md("""
## 2. ES
"""),
        _code("""
es = es_table(daily, PRODUCT_ID, fixed_q(daily), K_E_FIXED, K_E_ATR, W["start"])
save("es", {"es": es}, {"params": {"k_E_fixed": K_E_FIXED, "k_E_ATR": K_E_ATR,
                                    "Q_rule": "Fixed：H = k_E × Q_D × P_base，Q_D = q 日值的五年滚动中位数，新 Cycle 领取、周期内不变"},
                        "upstream": ["market"]})
seg = period(es["sampling_day"], W)
counts = pd.DataFrame({"ES0_DailyAll": es.groupby(seg).size(),
                       **{config: es.groupby(seg)[f"{prefix}_event"].sum() for prefix, config in ES1.items()}}).T
counts["每100个候选（Development）"] = 100 * counts["Development"] / counts.loc["ES0_DailyAll", "Development"]
display(counts)
display(pd.DataFrame({config: es[f"{prefix}_status"].value_counts() for prefix, config in ES1.items()}).fillna(0).astype(int))
"""),
        _md("""
## 3. Gap
"""),
        _code("""
gap = first_open(es, daily, market.bars, market.sessions)
save("gap", {"gap": gap}, {"params": {"G_rule": "G_D = 开盘日 ≤ D 的可判断跳空 |O − C| / C 的五年滚动中位数（含预热）"},
                          "upstream": ["market", "es"]})
seg = period(gap["sampling_day"], W)
display(pd.crosstab(gap["gap_status"], seg))
ok = gap[gap["gap_status"].eq("ok") & seg.eq("Development")]
print(f"G_D：首个事件 {gap['gap_scale'].dropna().iloc[0]:.4%}，最新 {gap['gap_scale'].dropna().iloc[-1]:.4%}")
display(pd.concat({c: dist_table(ok, c) for c in ("gap_rel", "gap_ratio")}).droplevel(1))
print(f"Development R_gap > k_G = {K_G:g}：{(ok['gap_ratio'] > K_G).sum()} 个，{(ok['gap_ratio'] > K_G).mean():.2%}")
"""),
        _md("""
## 4. Label：L1_Dynamic_ATR
"""),
        _code("""
trgt = es.set_index("event_id")["atr"]   # Q^ATR_D
seg = period(gap["sampling_day"], W).to_numpy()
labels = {}
for k_l, horizon in LABEL_SETS:
    name = label_set_name(k_l, horizon)
    labels[name] = lab = triple_barrier(gap, market.path, market.segments, market.calendar, k_l, horizon, trgt)
    save("label", {"labels": lab}, {"params": {"label_type": LABEL_TYPE, "k_L": k_l, "T": horizon}, "upstream": ["es", "gap"]},
         sub=f"{LABEL_TYPE}/{name}")
    ok = lab[lab["label_status"].eq("ok").to_numpy() & (seg == "Development")]
    print(f"{LABEL_TYPE}，k_L = {k_l:.3g}, T = {horizon}")
    display(lab["label_status"].value_counts().to_frame("Label"))
    display(pd.crosstab(ok["touch"], ok["y"], margins=True, margins_name="合计"))
    display(dist_table(ok, "holding_days"))
"""),
        _md("""
## 5. Event
"""),
        _code("""
rows = []
for k_l, horizon in LABEL_SETS:
    name = label_set_name(k_l, horizon)
    for config in CONFIGS:
        ev = assemble(es, gap, labels[name], config, K_G)
        save("event", {"events": ev}, {"params": {"k_G": K_G, "label_type": LABEL_TYPE, "k_L": k_l, "T": horizon},
                                       "upstream": ["es", "gap", f"label/{LABEL_TYPE}/{name}"]},
             sub=f"{config}/{LABEL_TYPE}/{name}")
        for part, g in ev.groupby(period(ev["sampling_day"], W)):
            rows.append({"配置": config, "Label": name, "段": part, "候选": len(g), **g["event_status"].value_counts().to_dict(),
                         "进入模型": int((g["event_status"].eq("eligible") & g["label_status"].eq("ok")).sum())})
cols = ["候选", "eligible", "excluded_gap", "invalid_scale", "invalid_data", "进入模型"]
pd.DataFrame(rows).reindex(columns=["配置", "Label", "段", *cols]).fillna(0).astype({c: int for c in cols}).set_index(["配置", "Label", "段"])
"""),
    ]
    for i, cell in enumerate(cells):
        cell["id"] = f"cell-{i:02d}"
    return {"cells": cells, "metadata": KERNEL, "nbformat": 4, "nbformat_minor": 5}


def scaffold(product_ids: list[str], overwrite: bool = False) -> list[Path]:
    written = []
    for product_id in product_ids:
        folder = product_dir(product_id)
        path = folder / "pipeline.ipynb"
        if path.exists() and not overwrite:
            continue
        nb = notebook(product_id, instrument(product_id)["name_cn"])
        path.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written.append(path)
    return written
