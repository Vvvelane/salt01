"""从 salt-data 生成品种池（``universe_config.json`` / ``.md``）、各品种 ``instrument.json`` 与 ``eda.ipynb``。

- 品种池：salt-data 派生数据下的全部期货品种；已退市、期权、待确认、特殊序列、月均价合约、
  以及截止日前 6 个月没有任何成交的品种不进入 Saltpan，列在 ``excluded`` 里并写明原因。
- ``status`` / ``reason`` 是人工维护的研究选择：已有品种保留原值，新加入的品种默认 ``non active``。
- ``instrument.json``：合约规格与交易时段取截止日有效的品种配置；保证金与手续费取截止日主力合约的结算参数；
  ``history`` 里 ``first_trading_day`` 是任一合约日线首次有成交的交易日，``first_minute_day`` 是主连日盘首次有真实 1min 的交易日，
  两者可以不同（如 MA：主力表早期指向没有 1min 的合约）；建议起点见 ``saltpan.activity``。
"""

from __future__ import annotations

import json
import re

import pandas as pd

from . import activity
from .data import (
    CUTOFF,
    DERIVED,
    SALTPAN,
    contract_daily,
    derived_dir,
    schedule,
    settlement,
    split,
    window,
)
from .report import pmap

UNIVERSE = SALTPAN / "universe_config.json"
NEW_REASON = "2026-10-31 加入 Saltpan，尚未做研究筛选。"
SKIP = {"retired": "已退市", "option": "期权，暂不研究", "unconfirmed": "品种待确认",
        "special_series": "特殊序列，没有常规合约 1min", "monthly_average": "月均价合约，不是常规期货合约"}


def _covering(entries: list[dict], day: str = CUTOFF) -> dict:
    """取 ranges 覆盖截止日的那一条，没有就取最后一条。"""
    for entry in entries:
        if any(r["from"] <= day <= r["to"] for r in entry["ranges"]):
            return entry
    return entries[-1]


def _config(product_id: str) -> dict:
    return json.loads((derived_dir(product_id) / "0.品种配置.json").read_text(encoding="utf-8"))


def candidates() -> tuple[list[dict], list[dict]]:
    """(进入 Saltpan 的品种, 不进入的品种及原因)。"""
    keep, skip = [], []
    six_months_ago = pd.Timestamp(CUTOFF) - pd.DateOffset(months=6)
    for folder in sorted(DERIVED.glob("*-*/*-*")):
        code, name, *flag = folder.name.split("-")
        item = {"product_id": f"{folder.parent.name.split('-')[0]}.{code}", "name_cn": name}
        kinds = _config(item["product_id"])["classifications"]
        reason = next((SKIP[k] for k in kinds if k in SKIP), "已退市" if "已退市" in flag else None)
        if reason is None:
            days = contract_daily(item["product_id"])
            traded = days.loc[days["volume"] > 0, "trading_day"]
            last = pd.Timestamp(traded.max()) if len(traded) else None
            if last is None or last < six_months_ago:
                reason = "没有成交记录" if last is None else f"{last:%Y-%m-%d} 以后再无成交"
        (skip if reason else keep).append(item | ({"reason": reason} if reason else {}))
    return keep, skip


def universe() -> dict:
    old = {p["product_id"]: p for p in json.loads(UNIVERSE.read_text(encoding="utf-8"))["products"]}
    keep, skip = candidates()
    products = []
    for item in keep:
        prev = old.get(item["product_id"], {})
        exchange, code = split(item["product_id"])
        products.append(item | {"folder": f"{exchange}/{code}", "status": prev.get("status", "non active"),
                                "reason": prev.get("reason", NEW_REASON)})
    return {"schema_version": "saltpan-universe-v2", "updated_at": f"{pd.Timestamp.now(tz='Asia/Shanghai'):%Y-%m-%d}", "cutoff": CUTOFF,
            "status_values": ["active", "non active"], "products": products, "excluded": skip}


def suggested_start(spec: dict) -> dict:
    """主连 1min 首日、建议起点（规则见 ``saltpan.activity``）和一句话说明：起点晚于首个有成交日 3 个月以上时说明原因，
    起点以后有不达标阶段时给出合计与最长一段，最后是截止日前最近一个窗口的状态。"""
    days = activity.daily(spec)
    starts = activity.starts(days)
    first, start = days.index[0], starts["start"]
    head = {"first_minute_day": f"{days.index[(days['missing'] < 1).argmax()]:%Y-%m-%d}"}
    if start is None:
        return head | {"suggested_start": None, "start_note": "从未同时达到完整度与成交量门槛，暂不建议测试。"}
    late_from = first + pd.DateOffset(months=3)
    notes = ["从开始有成交起就可用。"]
    if start > late_from:
        late = []
        if starts["complete"] > late_from:
            late.append(f"数据到 {starts['complete']:%Y-%m-%d} 才基本完整（{activity.MISSING_WINDOW} 日平均缺失率 < {activity.MISSING_MAX:.0%}）")
        if starts["volume"] > late_from:
            late.append(f"日成交量到 {starts['volume']:%Y-%m-%d} 才达标（{activity.VOLUME_WINDOW} 日中位数 ≥ {activity.VOLUME_MIN:,} 手）")
        if start > max(starts["complete"], starts["volume"]):
            late.append(f"两条到 {start:%Y-%m-%d} 才同时满足")
        notes = [f"{first:%Y-%m-%d} 开始有成交，" + "；".join(late) + "。"]
    runs = activity.stages(days, start)
    if len(runs):
        top = runs.loc[runs["days"].idxmax()]
        notes.append(f"起点以后有 {len(runs)} 段不达标，合计 {int(runs['days'].sum())} 个交易日，最长 {top['start']:%Y-%m-%d}～{top['end']:%Y-%m-%d}"
                     f"（{top['days']} 天，其中完全缺失 {top['dead']} 天）。")
    now = activity.latest(days)
    notes.append(f"截止日前最近一个窗口{'达标' if now['ok'] else '不达标'}（缺失率 {now['missing']:.1%}，日成交量中位数 {now['volume']:,.0f} 手）。")
    years = (pd.Timestamp(CUTOFF) - start).days / 365.25
    if years < 4:
        notes.append(f"可用历史较短（约 {years:.1f} 年）。")
    return head | {"suggested_start": f"{start:%Y-%m-%d}", "start_note": "".join(notes)}


def instrument(product_id: str, name_cn: str) -> dict:
    cfg = _config(product_id)
    attr = {k: _covering(v)["value"] for k, v in cfg["attributes"].items()}
    rule = _covering(cfg["trading_hours_rules"])
    tick = float(re.search(r"\d+(?:\.\d+)?", attr["minimum_tick_description"]).group())
    days = contract_daily(product_id)
    traded = days.loc[days["volume"] > 0, "trading_day"]
    sched = schedule(product_id)
    sched = sched[(sched["trading_day"] <= pd.Timestamp(CUTOFF)) & sched["final"].notna()]
    main = sched["final"].iloc[-1]
    st = settlement(product_id)
    st = st[(st["contract"] == main) & (st["trading_day"] <= pd.Timestamp(CUTOFF))].iloc[-1]
    # 中金所的结算参数没有结算价、保证金率按百分数记：结算价缺失时用该合约当日收盘价
    close = days.loc[(days["contract"] == main) & (pd.to_datetime(days["trading_day"]) == st["trading_day"]), "close"]
    price = float(st["settlement"]) if pd.notna(st["settlement"]) else float(close.iloc[0])
    exchange, code = split(product_id)
    rate = float(st["margin_rate"]) / (100 if exchange == "CFFEX" else 1)
    multiplier = float(attr["contract_multiplier"])
    spec = {
        "schema_version": "saltpan-instrument-v2", "product_id": product_id, "exchange": exchange, "code": code,
        "name_cn": name_cn,
        "history": {"first_trading_day": f"{min(traded):%Y-%m-%d}", "last_trading_day": f"{max(traded):%Y-%m-%d}", "cutoff": CUTOFF},
        "contract": {
            "multiplier": multiplier, "trading_unit": attr.get("trading_unit"), "measure_unit": attr.get("measure_unit"),
            "quote_unit": attr.get("quote_unit"), "tick_size": tick, "tick_value_yuan": round(tick * multiplier, 6),
            "minimum_tick_description": attr["minimum_tick_description"], "delivery_method": attr.get("delivery_method"),
        },
        "margin": {
            "contract": main, "as_of": f"{st['trading_day']:%Y-%m-%d}", "price": price, "speculative_rate": rate,
            "one_lot_margin_yuan": round(price * multiplier * rate, 2),
            "note": "交易所投机保证金率 × 结算价（缺失时用收盘价）× 乘数，不含期货公司加收；保证金是资金占用，不是最大亏损",
        },
        "fees": {
            "contract": main, "as_of": f"{st['trading_day']:%Y-%m-%d}",
            "fee_per_lot": None if pd.isna(st["fee_per_lot"]) else float(st["fee_per_lot"]),
            "fee_rate": None if pd.isna(st["fee_rate"]) else float(st["fee_rate"]),
            "close_today_rate": None if pd.isna(st["close_today_rate"]) else float(st["close_today_rate"]),
            "note": "交易所每日结算参数的原始值，单位以各交易所口径为准；不含期货公司佣金",
        },
        "sessions": {
            "rule_id": rule["rule_id"], "effective_from": rule["ranges"][0]["from"], "effective_to": rule["ranges"][-1]["to"],
            "values": rule["values"], "source_descriptions": rule.get("source_descriptions", []),
        },
    }
    spec["history"] |= suggested_start(spec)
    return spec


def _md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(keepends=True)}


def _code(text: str) -> dict:
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": text.strip("\n").splitlines(keepends=True)}


def notebook(product_id: str, name_cn: str) -> dict:
    start, end = window()
    cells = [
        _md(f"# {product_id} {name_cn}\n\n规格来自同目录 `instrument.json`。下面三部分只看这一个品种：平台分类（近 1 年）、"
            "数据完整度、活跃度与流动性（全部历史）、建议起点以后研究路径缺 1min 的交易日。全品种对照见 `测试2：分类汇总/选品参考.md`。"),
        _code("""
import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from IPython.display import display

from saltpan import activity, platforms, review

plt.rcParams.update({"font.sans-serif": ["Heiti SC", "Arial Unicode MS", "Hiragino Sans GB", "DejaVu Sans"], "axes.unicode_minus": False})
SPEC = json.loads(Path("instrument.json").read_text(encoding="utf-8"))
pd.Series({**SPEC["contract"], **{f"margin.{k}": v for k, v in SPEC["margin"].items()}})
"""),
        _md(f"## 1. 平台分类（近 1 年：{start} ~ {end}）\n\n定义与三档门槛见 `saltpan.platforms`；全品种汇总在 `测试2：分类汇总/PLATFORM_MORPHOLOGY_1Y.md`，"
            "同一窗口的价格振幅、跳空振幅与振幅/保证金在 `测试2：分类汇总/VOLATILITY_MARGIN_1Y.md`。"),
        _code("""
summary, days = platforms.measure(SPEC)
display(pd.Series(summary))
days.rolling(20).mean().plot(title="平台分钟占比（20 个交易日滑动平均）", figsize=(10, 3));
"""),
        _md("## 2. 数据完整度、活跃度与流动性（全部历史）\n\n定义与门槛见 `saltpan.activity`：建议起点是从当天起"
            f" {activity.MISSING_WINDOW} 日平均缺失率 < {activity.MISSING_MAX:.0%}、{activity.VOLUME_WINDOW} 日主连成交量中位数 ≥ {activity.VOLUME_MIN:,} 手"
            "同时满足的第一个交易日；之后不达标的时段只列出，不推迟起点。全品种对照与参数敏感性见 `测试0：起点与阶段/起点与阶段.md`。"
            "表中缺失率为平均值，成交额单位亿元，振幅与 Roll 价差单位 tick。"),
        _code("""
days = activity.daily(SPEC)
STARTS = activity.starts(days)
print("完整起点：", STARTS["complete"], "  成交量起点：", STARTS["volume"], "  建议起点：", STARTS["start"], "  最近窗口：", activity.latest(days))
if STARTS["start"] is not None:
    display(activity.stages(days, STARTS["start"]))
display(activity.yearly(days).round(3))
months = activity.monthly(days)
fig, axes = plt.subplots(2, 1, figsize=(10, 5), sharex=True)
months["missing"].plot(ax=axes[0], title="数据缺失率（月平均，日盘，去掉封板分钟）", ylim=(0, 1.05))
axes[0].axhline(activity.MISSING_MAX, color="gray", linestyle="--")
months["volume"].plot(ax=axes[1], title="主连日成交量（月中位数，手）", logy=True)
axes[1].axhline(activity.VOLUME_MIN, color="gray", linestyle="--");
"""),
        _md("## 3. 研究路径缺 1min 的交易日（建议起点以后）\n\n研究路径（主力表最终代码）当天没有 1min 的交易日，SALT03 会跳过；占比超过 `review.SEVERE` 算严重缺失。"
            "成因分类见 `测试1：数据审查/数据缺失/数据缺失.md`。"),
        _code("""
gaps = review.path_gaps(SPEC["product_id"])
if STARTS["start"] is None:
    print("没有建议起点：从未同时达到完整度与成交量门槛")
else:
    since = gaps[gaps.index >= STARTS["start"]]
    print(f"建议起点以后 {len(since)} 个交易日，缺 1min {int(since.sum())} 天（{since.mean():.2%}），严重缺失：{since.mean() > review.SEVERE}")
    print(since[since].index.strftime("%Y-%m-%d").tolist())
"""),
    ]
    return {"cells": cells, "metadata": {"kernelspec": {"display_name": "salt01-workspace (3.12.13)", "language": "python", "name": "python3"},
                                         "language_info": {"name": "python", "version": "3.12.13"}}, "nbformat": 4, "nbformat_minor": 5}


def write_universe_md(config: dict) -> None:
    lines = ["# 品种池", "", f"截止交易日 {config['cutoff']}。`status` 与 `reason` 是人工维护的研究选择，SALT03 只读 `active` 品种。", "",
             "| product_id | 品种 | status | folder | reason |", "|---|---|---|---|---|"]
    lines += [f"| {p['product_id']} | {p['name_cn']} | {p['status']} | {p['folder']} | {p['reason']} |" for p in config["products"]]
    lines += ["", "## 未进入 Saltpan 的品种", "", "| product_id | 品种 | 原因 |", "|---|---|---|"]
    lines += [f"| {p['product_id']} | {p['name_cn']} | {p['reason']} |" for p in config["excluded"]]
    (SALTPAN / "universe_config.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_product(item: dict) -> str:
    folder = SALTPAN / item["folder"]
    folder.mkdir(parents=True, exist_ok=True)
    spec = instrument(item["product_id"], item["name_cn"])
    (folder / "instrument.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (folder / "eda.ipynb").write_text(json.dumps(notebook(item["product_id"], item["name_cn"]), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return f"{item['product_id']} {item['status']}"


def main() -> None:
    config = universe()
    for line in pmap(write_product, config["products"]):
        print(line)
    UNIVERSE.write_text(json.dumps(config, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    write_universe_md(config)
