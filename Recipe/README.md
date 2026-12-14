# Recipe

SALT 本地研究终端提供四个入口。

- **行情** 是本地首页。左侧按交易所列出已发布品种，可以切换自选、SALT03 研究名单和已有 SALT04 结果的品种。选择品种打开主连，右上角可切换具体合约。
- **因子树** 包含58 张 NaCl 卡片，共享“家族 → 表达 → idea”结构的卡牌藏馆与自上而下星图。只有**仍在 Factorlab 注册且有 completed 运行快照和结果文件**的 idea 发光；卡片弹窗统一保留身份、结构与一句话摘要，左右展示数学构造和短动画，再接关系网与 Factorlab 注册。已回测 idea 使用真实开仓蜡烛或 FCM 截面排名轨迹；未回测 idea 展示明确标注的概念示意，源定义缺少完整公式时保留缺失提示。角色和身后的光圈作为同一个漂浮组。卡片弹窗内可直接进入对应注册配置的结果。
  - **回测结果** 位于因子树内。页面标题为“因子回测”，拨转、加速或停止研究卡片，点击直接进入完整回测。每次打开站点首次进入集合时展示所有因子共用的经济 / 持仓 / 制度 / 执行框架，点击任意位置继续，也可通过右上角按钮重看。顶部切换已注册配置，数学与规则说明使用已保存的运行参数；当前配置发生变化会提示。详情默认展示完整运行、全部品种的累计结果，图内切换总体 / 全部合约、选择显示曲线、缩放 / 平移 / 放大；年度演化、最近 500 笔分钟精度成交与特有诊断在下方。
- **SALT03** 在画布上平移、缩放、旋转三维视角或切换俯视。指向模块或管线时，独立的左栏显示总体诊断和该模块的设置，鼠标可移入左栏调参。各品种的 `outputs/` 与 `params.json` 决定哪些参数组合有结果。开发统计隔离 Hold-out 开盘与标签结果，重跑 notebook 后可从行情数据模块刷新。该页依赖本地 API。
- **SALT04** 通过 `#salt04` 打开 SALT04 参数空间。蓝、铜、玫瑰色立方体切换 Sharpe、年化收益率和最大回撤曲面；可拖动旋转、右键或 Shift 拖动平移、滚轮缩放及全屏。点击 N / 品种轴标签提取截面，其余点与曲面变暗；点击高亮截面线或「展开二维截面」进入可缩放、平移、逐点查看的二维图。三维和二维聚焦均支持左右按钮 / 方向键切换相邻切片，「返回全部」清除聚焦并展示整张曲面。品种按当前指标在全部有效 N 上的均值升序排列，低均值靠近 N 轴，高均值远离 N 轴；切换指标时重排，品种切片导航沿同一顺序。二维链接如 `#salt04/product/CFFEX.IC?metric=sharpe` 或 `#salt04/n/18?metric=annual_return`。数据只读 `SALTlab/SALT04/<交易所>/<品种>/output/table/metrics.csv` 里的基准理想线路（`route = base_ideal`：每个持仓段 100 万 ÷ 单手货值，不取整），刷新读取最新文件，静态导出包含 `data/salt04.json`。曲面连接离散观测仅用于比较起伏，缺失指标留空，品种间不赋予连续数值含义。

语言开关覆盖界面与研究正文。系统减少动态效果设置会停止默认旋转和装饰动画。
研究页读取已完成的研究产物。行情页使用本地历史数据。

## 行情快捷操作

- 用 `⌘K`、`Ctrl+K` 或 `/` 打开品种搜索。浏览器收到 `⌘空格` 时也能打开。代码、中文、全拼、拼音首字母和英文均可搜索，方向键选中后回车打开主连。
- 滚轮缩放、拖动平移，双击日 K 定位到那天的分钟图。分钟图按交易日标出夜盘分界。全屏模式有独立的“退出专注”按钮。
- 悬停 K 线查看该根开高低收、涨跌、成交量和持仓。点「画图」打开工具板。用 `A` 选择并拖动既有标注，拖空白处平移。`B` 画笔、`L` 直线、`R` 矩形、`E` 按住拖擦、`⌘Z` 撤销。工具板可一键清除当前品种、合约和周期的全部标注。
- 工具板里的 `V` 可横向拖选区间，查看左侧分价成交量和 POC。分布基于底层分钟行情估算，可以拖动已画区间重新计算。
- 打开「SALT03 事件」，点击图上的事件点展开 Cycle 起点、事件触发、Label 起点和结果。点击任一步在 K 线定位，点「完整研究」查看原有研究详情。

## Research UI Interaction Standard

- 少量固定项用分段按钮，图层用可独立开关的按钮。ES × Label 用矩阵，灰色虚线格表示当前品种范围缺少对应产物。
- 有序参数用步进器，支持左右方向键。步进器枚举落盘组合，(k_L,T) 成对切换。品种及合约用可搜索列表，方向键移动，回车确认。
- 切换组合自动读取已有产物。SALT03 恢复上次选择的配置、维度、图层和两套视角。产物版本及统计口径收纳在高级设置。
- 点击三重障碍打开市场状态投影。二维使用 20 日 log 收益滚动均值与总体标准差。三维增加 20 日相对真实波幅均值。坐标由后端按品种计算或读取，收益和波幅沿用当日合约的上一交易日收盘。
- 全范围统计覆盖开发窗口内可观察的候选日，图底单列坐标完整的数量。框选统计按当前投影内的点计算。交集为跳空筛选前的当前 ES ∩ 当前 Label，Label 的到期或触壁结果须在冻结窗口前可用。

## 计算口径

- 单品种结果是独立一手的货币损益合计，不是账户收益率。年度零轴居中，净损益向左 / 右延伸；可选虚线为 `net + fees`，滑点已在成交价里，不在虚线中加回。
- FCM 保持固定十商品组合，使用分数权重标准化收益。年度对照为扣成本前 / 后逐日复合收益，成本包括手续费和滑点；累计成本率是每日成本率的和，不是复利拖累。
- FCM 分合约曲线由保存的持仓权重、估值及平仓成交价还原每日净贡献，并乘以前一日组合净值进行收益归因。后端逐日对账；失败则停止提供归因。空仓 / 零值处断线，隐藏曲线不会重算组合，也不是该品种的独立回测。
- 明细时间直接来自 `entry_time` / `exit_time` 或 FCM `execution_time`，保留 Asia/Shanghai 本地分钟。`trading_date` 是记账交易日，不能替代实际成交时间。历史价格动画来自该合约的真实分钟 bar，信号只显示已保存的记录；长持有样本可能抽样并标注。
- `factor_architecture.md` 是架构来源，周转率推导阈值章节仍待定；页面区分架构目标与当前 v3 实现。`exit_layer` 尚未写入流水。FRV / FCM 信号用 close，但 FTR / FID 已用 open / high / low；执行已是 next-bar open。

## 数据与代码边界

```text
frontend → /api
           ├── database.py → salt-data manifests / read-only Catalog / hash observations
           ├── market.py   → SaltCore scan / bounded SQL windows
           ├── parameters.py → SALT04 saved metrics / 3D surfaces and 2D slices
           ├── research.py → Factorlab config + completed artifacts
           └── app.py      → routes + NaCl registry + static frontend
```

API：`/api/health`、`/api/database/overview`、`/api/database/files`、`/api/database/observations`、`/api/universe`、`/api/contracts?product=SHFE.AU`、`/api/bars`、`/api/market/rules`、`/api/market/profile`、`/api/market/roll-quote`、`/api/salt03/catalog`、`/api/salt03/summary`、`/api/salt03/projection`、`/api/salt03/events`、`/api/salt03/event`、`/api/salt04`、`/api/cards`、`/api/research`、`/api/results?strategy=...`、`/api/replay?strategy=...`；交互文档 `/api/docs`。

旧 `/api/factors`、`/api/factor-results`、`/api/baskets`、`/api/basket-results` 合并为 research / results 契约。仓库内前端已同步迁移。运行结果按文件时间和大小缓存，前端图表操作在本地完成。Recipe `config/phase1_universe.json` 中未测试的候选品种不会点亮 Factor Tree 或加入已完成策略；行情首页的品种列表独立读取 salt-data Catalog。

已知数据边界：未自行重建 / 复权主连；缺失分钟未补齐；没有 Level 2、真实 bar 内路径或实时 data feed；涨跌停表未进入执行检查；历史交易规则采用当前规则情景。FCM 隐含等权重置成本、预换月日程因果性、整数手数与资金约束仍有待完善。具体设定在页面左上角版本说明及各因子诊断中展示。

## 公开演示站点

公开地址 <https://saltlab-recipe.kangbohang.workers.dev> 提供已完成研究和数据概况的只读静态快照。需要直接读取本地 `salt-data` 的逐文件 SHA-256 核验与任意分钟行情查询仅在本地终端提供。
