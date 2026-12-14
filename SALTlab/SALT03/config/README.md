# config

`afml_part1_v8.json`：SALT03 1_采样与标签（原 1_Signal v8.5）的固定约定，不放可调参数。可调参数（k_L、T、各档 k_E、k_G）写在各品种 `pipeline.ipynb` 第一格，运行时写入对应产物的 `params.json`。

| 键 | 含义 |
|---|---|
| `spec` | 对应的规范文档版本（写入时为 0_General、1_Signal，现为 底层与版本、1_采样与标签） |
| `market.timezone`、`market.delivery_local_time` | 时区；D 日完整 1min 的交付时点（底层与版本 §1.1、机器学习 0_约定 §3） |
| `market.contract_map.available_lag_trading_days` | 主力映射在 D−1 日终可用的假设（0）；供应商实际发布时间未核实（底层与版本 §2.2） |
| `scale.span`、`scale.min_periods` | 两个尺度候选 `q`（日收益 EWM 标准差）、`atr`（相对 TR 的 EWMA）的 span 与最少有效观测（1_Signal §0.1），固定 20 |
| `scope.data_end`、`scope.holdout_start` | 数据末日、Hold-out 起点（研究范围声明） |
| `scope.stats_years` | Development 的年数（起点 = Hold-out 起点往前 5 年）与预热最多年数（Development 起点往前 5 年） |
| `scope.min_warmup_days` | 预热至少的交易日数（60，之后特征最长回看 60 日）；Development 起点前不足这么多天的品种（上市晚）起点后推 |
| `scope.products` | 研究品种（37 个） |
