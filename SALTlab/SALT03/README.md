# SALT03

按 `docs/` 的 底层与版本 与 `策略/机器学习/1_信号/`（0_约定、1_采样与标签）对研究品种逐个生成 Part1 产物：ES → Gap → Label → 按配置 × Label 组组装（代码按数据依赖的顺序；研究顺序是 Label → Gap → ES，见 1_Signal §0）。研究品种与时间划分见 `eda/研究范围声明.md`。

## 目录

```
SALT03/
├── config/            afml_part1_v8.json（固定约定、研究品种与时间划分）、README.md（键的含义）
├── src/               只计算、不写文件：core（约定、时间划分、产物读取）→ market → es → gap → label → event；dependence（并发与唯一性，供 eda）；pipeline（生成与执行品种 notebook）
├── tests/             合成数据测试
├── eda/               event_view、fe_view（读产物、不写产物）与 研究记录/：`研究记录.md`（每轮一行）和按「日期_名称」命名的详细记录；做法原则见 eda/Sensitivity_Analysis.md
├── 问题/              历史测试记录（旧机制），EDA 的历史依据
└── <交易所>/<品种>/   pipeline.ipynb（第一格是可调参数；调用 src 计算，并由自己的 save 写产物）与 outputs/
```

## 时间划分

- **Development**：Hold-out 起点往前 5 年（2020-10-01）起。事件（ES、Gap、Label、Event）从这里开始，统计与参数选择只用这一段；更早的市场对现在未必有用，所以不出事件。起点之前不足 60 个交易日的品种（上市晚，目前只有 PF）推到有 60 个交易日预热之后。
- **预热**：Development 起点之前最多 5 年（上市晚的从上市第一天起）。只作历史：q、atr 的 EWM 预热，Q_D、G_D 的五年滚动中位数，之后特征的回看窗口；不出事件，不计入样本与统计。
- **Hold-out**：2025-10-01 到数据末日，照常生成事件，不参与任何统计与选择。

**五年滚动中位数**是 Q_D 与 G_D 共用的一个操作：每个交易日 D 取最近五年（不足五年用已有历史）观测的中位数，逐日更新，只往前看，Hold-out 的事件按同一规则。Q_D = q 日值的五年滚动中位数；G_D = 首开盘跳空 |O − C| / C 的五年滚动中位数。

## 品种 notebook

`<交易所>/<品种>/pipeline.ipynb` 由 `src/pipeline/scaffold.py` 按同一模板生成，各品种只有 `PRODUCT_ID` 不同。每一步调用 src 的函数在内存里算，再由 notebook 里的 `save` 写到 `outputs/`；src 不写文件。第一格是参数（实际取值以 `outputs/*/params.json` 为准，每轮结论见 `eda/研究记录/研究记录.md`）：

| 参数 | 含义 | 取值 |
|---|---|---|
| `LABEL_SETS` | (k_L, T) 列表，Label 为 `L1_Dynamic_ATR`（B = k_L · O · Q^ATR_D），每组对全部 ES0 候选生成一次；T 取每日触达增量仍 ≥ 峰值 25% 的拐点 | [(0.5, 2), (1, 5), (1.5, 9), (2, 15)]（固定，2026-12-13；原 (1, 4)、(1, 7) 改为 (1, 5)） |
| `K_E_FIXED` | `ES1_DailyClose_Fixed_<档>`：H = k_E · Q_D · P_base（Q_D 取 Cycle 起点） | Dense 0.35、Balanced 1.0（固定，2026-12-10） |
| `K_E_ATR` | `ES1_DailyClose_Dynamic_ATR_<档>`：H = k_E · Q^ATR_D · P_base（Cycle 起点） | Dense 0.25、Balanced 0.65（固定，2026-12-10） |
| `K_G` | Gap：R_gap = \|O − C\| / (C · G_D) ≤ k_G 合格；与 Q、Label、ES 无关 | 10（固定，2026-12-10） |

采样配置固定为 5 个（2026-12-10）：ES0，加 Fixed、Dynamic ATR 各两档（Dense 多样本每 100 日约 70、Balanced 均衡约 39）；ES1 Dynamic STD 与 ATR 统计结果相同，不启用。`K_G = 10` 固定，之后的研究只用 Gap 合格样本。

在 `salt01` 下：

```
uv run python -m pipeline scaffold [--overwrite] [品种 ...]   # 生成 notebook；--overwrite 会丢掉第一格改过的参数
uv run python -m pipeline run [品种 ...] [--workers N]        # 执行 pipeline.ipynb，原地保存输出（默认串行；--workers 按品种并行）
uv run --with pytest pytest -q SALTlab/SALT03/tests
```

## outputs/

每个文件夹一张 csv 加一个 `params.json`（品种、时间划分、参数、上游、代码版本、生成时间），由品种 notebook 写入，写之前先清空该文件夹。1min 研究路径只在内存中，不落盘。`market/daily.csv` 含预热，其余产物从 Development 起点生成到数据末日（含 Hold-out）。

| 文件夹 | 内容 |
|---|---|
| `market/` | `daily.csv`：每个交易日的部署合约、日 OHLC、`ret`、`tr_rel`、`q`（Q^STD = 日收益 EWM 标准差）、`atr`（Q^ATR = 相对 TR 的 EWMA）、收盘时点；`rolls.csv`：换月记录 |
| `es/` | `es.csv`：每个 ES0 候选一行；`fixed_dense_*`、`fixed_balanced_*`、`atr_dense_*`、`atr_balanced_*` 是四个 ES1 配置的每日 CUSUM 状态（`status`、`event`、`direction`、`cycle_id`、`s_plus`、`s_minus`、`h`、`p_base`），事件日为 Reset 前的值 |
| `gap/` | `gap.csv`：入场日与入场合约、同合约前收盘 C、首开盘 O 与时点、`gap_rel`（\|O − C\| / C）、`gap_scale`（G_D）、`gap_ratio`（R_gap）、`gap_status`；不含阈值 |
| `label/L1_Dynamic_ATR/kL<k_L>_T<T>/`（k_L 取 3 位有效数字） | `labels.csv`：`trgt`（Q^ATR_D）、障碍、触达方式、退出参考价、`exit_gap`、`y`、`ret`、交易日时钟上的起止（`start_clock`、`t1_clock`）与持有天数 |
| `event/<配置>/L1_Dynamic_ATR/<Label 组>/` | `events.csv`：该配置选中的候选 + Gap 资格（`event_status`，阈值 k_G）+ 该 Label；进入之后的研究 = eligible 且 `label_status == ok`（不合格事件的 Label 只作对比） |

配置：`ES0_DailyAll`、`ES1_DailyClose_Fixed_Dense`、`ES1_DailyClose_Fixed_Balanced`、`ES1_DailyClose_Dynamic_ATR_Dense`、`ES1_DailyClose_Dynamic_ATR_Balanced`。CSV 中的时点带 +08:00 偏移，`*_day` 列是交易日。并发与平均唯一性（AFML Ch.4）不在 Part1 生成，放到模型阶段（`src/dependence`）。

## 状态值

- `gap_status`：ok / no_next_day（数据末日）/ entry_unmapped / missing_close / missing_open（入场合约 D' 的第一根 bar 不在预定开盘时刻）/ invalid_scale（G_D 无效）。
- `label_status`：ok / immature（期限超出数据末日）/ vertical_missing / no_entry / entry_outside_path。
- `event_status`：eligible / excluded_gap / invalid_scale / invalid_data。

SALT03 不修数据：没有 1min 的交易日照常跳过，缺失的开盘不用之后的 bar 冒充。
