# SaltCore

SaltCore 是项目共用的轻量数据读取层。它只负责找到 `salt-data/派生数据` 中的实际行情目录，并用 DuckDB 返回统一列名；它不保存 Phase 名单、品种排名、合约生命周期或研究设定。

```python
from saltcore import read_bars

au = read_bars(product="AU", start="2026-08-01", end="2026-08-05")
daily = read_bars(contract="AU2612", freq="daily", start_year=2026)
many = read_bars(product=["SHFE.AU", "DCE.M"], freq="daily", start=2024)
```

公开入口只有：

- `read_bars(...)`：读取一个或多个品种/合约，返回 `BarSet`；
- `scan(...)`：生成相同查询但延迟取数，适合先用 DuckDB 聚合；
- `read_limits(product)`：交易所每日公布的涨跌停价，每个 (交易日, 合约) 一行 `trading_day, contract, limit_up, limit_down`；没有这份数据的品种返回空表，缺的日子就是没有这一行，不补不估；涨停价不高于跌停价的源数据错误行价格置为 NaN；
- `read_spot(product)`：日度现货参考价（生意社，经 AKShare 入库），每个日期一行 `trading_day, spot_price`；没有现货数据的品种返回空表，缺的日子就是没有这一行；只有日期，生意社每日现期表页面标注的时间为当日 16:30；单位与期货报价一致，规格不一定相同（如 FU、I、SH）；
- `COLUMNS`、`BarSet`、`BarScan`：稳定的结果结构。

`product` 默认读取现有主要连续数据；`contract` 按全部合约目录中的 Parquet 文件名精确匹配。频率为 `1min`、`daily`（磁盘文件），以及 `5min`、`10min`、`15min`、`30min`、`60min`（读取时由 1min 在 DuckDB 中聚合，不落盘）：

```python
h1 = read_bars(product="SHFE.AL", freq="60min", start="2026-08-01")
m15 = read_bars(contract="TF2612", freq="15min")
```

聚合口径：全部由 1min 往上聚合，桶在「本盘」内切——夜盘（18:00–06:00）、日盘上午（06:00–12:00，含 10:15–10:30 小节休）、日盘下午（12:00–18:00）。每盘从该盘第一分钟起每 x 分钟一根，以桶起点（本盘第一分钟 + k·x 分钟）标记，与 1min 的起点标记一致，最后一根可以不满（如 60min 的 11:30 前只剩 30 分钟），绝不跨盘、跨日；跨零点的夜盘尾段与当晚开盘同属一盘。open 取第一根、close 与 open_interest 取最后一根、high/low 取极值、volume/amount 求和。按合约分盘，`kind="all"` 的多合约面板互不影响；主连同一盘内出现两个合约（换月不在休市处）视为数据问题，查询直接报错。

日期端点包含整日，`start_year=2024` 等价于从 2024 年初开始。

回测需要按交易日读取时，使用 `saltcore.clock.read_trading_bars(calendar, start, end, product=... / contract=...)`。

账户层（与策略无关）在 `saltcore.account`：输入逐日盈亏和持仓货值（交易日 × 品种）、保证金率和本金，逐日记录权益、保证金占用、可用资金、风险度、总货值和状态（危险 ≥ 80%、追保 ≥ 100%、穿仓 = 权益 ≤ 0），只记录不强平；保证金率现在按品种参数 json 取（`margin_rates`），以后改读交易所逐日数据时只改这一个函数。
起止交易日均包含，返回清洗后的 1min 和 `trading_day` 列；夜盘归属、跨零点、周末及节假日边界统一使用传入的官方交易日历。

## 成交量口径与品种合计

上期所、大商所、郑商所、能源中心自 2020-01-01 起由双边统计改为单边统计，此前的 `volume`、`amount`、`open_interest` 是单边的两倍（持仓在 2019-12-31 → 2020-01-02 一夜减半）；中金所一直是单边，广期所上市时已是单边。`read_bars` 返回原始口径，不做改动；需要跨 2020 年比较量时显式统一：

```python
from saltcore import read_bars, read_totals, single_side

bars = single_side(read_bars(product="SHFE.CU", kind="all", freq="1min").one())
totals = read_totals(product="DCE.I", start="2016-09-01", end="2025-08-31")
```

- `single_side(frame, product_id=None, time_col="ts")`：返回新表，把上述四个交易所 2020-01-01 之前的 `volume`、`amount`、`open_interest` 除以 2；表里没有 `product_id` 列时传参数，时间可带时区。
- `read_totals(product=..., single_side=True)`：品种日级合计，每个交易日一行，列为 `ts, product_id, volume, amount, open_interest, contracts`。三列量是当天该品种全部合约（全部合约日线，不含主连）之和，`contracts` 为当天有记录的合约数；默认先统一单边口径再求和。

主连或单一合约的量在换月前后会因交易从旧合约搬到新合约而塌陷；搬仓发生在品种内部，全部合约之和不受影响，可作为成交量与持仓的连续序列。

## K 线形态列

`add_candle(...)` 与 `read` 平行，接受 `BarSet` 或单个 DataFrame，返回追加列后的新对象（不改输入），1min 与 daily 通用：

```python
from saltcore import add_candle, read_bars

bars = add_candle(read_bars(product="CFFEX.TF", freq="1min", start=2025))
```

| 列 | 定义 |
|---|---|
| `body` | \|C − O\| |
| `body_sign` | sign(C − O) ∈ {1, 0, −1}（`Int8`，缺价为 `<NA>`） |
| `range` | H − L |
| `upper_shadow` | H − max(O, C) |
| `lower_shadow` | min(O, C) − L |
| `gap` | O − 上一根 C；仅当与上一根同一（已知）合约且间隔 > 61 分钟时有值，否则 NaN |


`gap` 的「上一根」：每个 ts 只有一行的序列（主连、单合约）取紧挨着的上一行，且必须同一合约——主连会在合约间来回切换，切回旧合约时也是 NaN；同一 ts 有多行的多合约面板（`kind="all"` 读品种）按合约分组取上一根。

主连日线的原始文件不带合约代码，`read_bars` 按 (日期, OHLCV) 在全合约日线中反查：恰好匹配一个合约才填入 `contract`，零个或多个匹配为空，这些天的 `gap` 为 NaN。

## 换算指标

`saltcore.features` 另有两个在 `add_candle` 之上的换算（缺形态列时自动先算 `add_candle`）：

- `add_tick_metrics(frame, tick=, multiplier=)`：`R_tick`、`R_money`、`E = body/range`、`G_tick`、`G_money`；
- `add_margin_metrics(frame, margin_rate=)`：`Range = range/(low×margin)`、`Gap = gap/(prev_close×margin)`。

## 分布统计

`saltcore.stats` 对任意一列数值给出完整分布（NaN/±inf 不计）：

```python
from saltcore import describe_table, plot_grid

table = describe_table({("3M", "R_tick"): s1, ("6M", "R_tick"): s2})   # 每个 key 一行
fig = plot_grid({"3M": {"R_tick": s1}, "6M": {"R_tick": s2}})           # 行 × 列网格
```

统计列为 `count, mean, min, q01, q05, q10, q25, median, q75, q90, q95, q99, max`。图为分布直方图（纵轴为占比）加柱顶连线，竖虚线为均值、竖实线为中位数；取值不超过 60 个（tick 量化后的数据）时按 tick 网格每格一根柱（无样本的格为 0），否则等宽分箱（最多 40 箱）。两端极端值远超主体时横轴只显示 0.5%–99.5% 区间并注明截去根数，完整 min/max 以表格为准。画图需要 matplotlib（`saltcore[plot]`）。

默认数据目录是 `~/Developer/salt-data`。其他位置可传 `root=` 或设置 `SALT_DATA_ROOT`。

郑商所三位合约代码不做年代推断。磁盘上若是 `OI609.parquet`，就使用 `contract="OI609"`；SaltCore 不会把 `OI2609` 自动映射到它。
