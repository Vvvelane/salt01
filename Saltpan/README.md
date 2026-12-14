# Saltpan

salt-data 全部在市期货的数据审查与品种标签。只读 salt-data，结果是 md 与 json，不写回 salt-data、不修数据；
研究项目（SALTlab 下的 SALT03 等）读这里的 `universe_config.json` 与各品种 `instrument.json`；
active 品种由人工按 `测试2：分类汇总/选品参考.md` 选定。

## 目录

```
Saltpan/
├── universe_config.json / .md   品种池：82 个在市期货的 status（active 由人工维护，SALT03 只用 active），以及没有进入的品种和原因
├── <EXCHANGE>/<CODE>/
│   ├── instrument.json          合约规格、截止日的保证金与手续费、交易时段（来自 salt-data 的品种配置与结算参数）
│   └── eda.ipynb                单品种：平台分类（近 1 年）、数据完整度 / 活跃度与流动性（全部历史）、建议起点以后研究路径缺 1min 的交易日
├── 测试0：起点与阶段/            全品种的建议起点：主连 1min 缺失率与主连日线成交量两条最小门槛、起点以后的不达标阶段、参数敏感性
│   └── 起点复核.md              SALT03 的 43 个目标品种：建议起点、人工复核与校对（月初），以及缺失段的逐品种明细（人工维护，不由 notebook 生成）
├── 测试1：数据审查/              跨品种，每个文件夹一个 notebook（代码）+ 一个 md（结果）
│   ├── 1min合成/                逐合约 1min 的完整性；1min 合成日线与供应商日线的一致性
│   ├── 主连复刻/                主连 1min 能否由逐合约 1min 还原
│   ├── 数据缺失/                主力合约没有 1min 的交易日分类，以及主力表指错合约的时段（有没有数据已由测试0 判断，这里以后只管指针问题，尚未拆分）
│   ├── amount/                  1min 成交额是否自洽
│   ├── 相关性/                  两两收益相关（6M / 1Y / 3Y / 10Y）与手工产业篮子，只做标签
│   └── 主力表推断/              主力合约 S-A-M 推断（原 salt-data/行情数据一致性审计），代码 + 测试 + 候选结果
├── 测试2：分类汇总/              全品种汇总：PLATFORM_MORPHOLOGY_1Y.md 与 VOLATILITY_MARGIN_1Y.md（近 1 年）、ACTIVITY_HISTORY.md（全部历史）、
│                                选品参考.md（资金、数据、流动性 1、流动性 2 并排，供人工选 active）
└── src/saltpan/                 共用代码：data（读 salt-data）、platforms、volatility（价格振幅、跳空振幅、保证金率）、activity（数据完整度、活跃度与流动性、建议起点，含原 SALTlab/vollab 的指标）、
                                 review、report、build、sessions
```

截止交易日统一在 `src/saltpan/data.py` 的 `CUTOFF`（当前 2026-09-30）；平台、波动与资金效率、近期流动性都用由它推出的近 1 年窗口（`data.window()`，当前 2025-10-01 ～ 2026-09-30），周更时只改 `CUTOFF`。

## 重新生成

在 `salt01` 下：

```
uv run python -m saltpan          # 重新生成品种池、各品种 instrument.json 与 eda.ipynb（保留人工维护的 status / reason）
```

测试0、测试1、测试2 的结果：打开对应 notebook 从头运行，会覆盖同目录的 md。测试0 与 测试2 读各品种 `instrument.json`，先运行上面的命令。

## 口径

- 交易日：17:00 以后的分钟归入下一个交易日，其余分钟（含跨零点的夜盘尾段）归入不早于当天的第一个交易日。
- 主连 1min 里成交量为 0 的行是供应商补的无成交分钟占位，统计前先去掉。
- 建议起点（`instrument.json` 的 `history.suggested_start`）：从当天起 30 个交易日平均缺失率 < 25%（日盘，封板分钟不计）、90 个交易日主连日成交量中位数 ≥ 1 万手同时满足的第一个交易日；门槛是最小要求，只看第一次满足，之后不达标的阶段只列出。规则在 `src/saltpan/activity.py`，全品种结果在 `测试0：起点与阶段`。SALT03 的研究起点仍由人工写在各品种 `research.json` 的 `start`。
- `history.first_trading_day` 是任一合约日线首次有成交的交易日，`first_minute_day` 是主连日盘首次有真实 1min 的交易日，两者可以不同。
- 保证金是资金占用，不是风险或最大亏损；手续费是交易所口径，不含期货公司佣金。
