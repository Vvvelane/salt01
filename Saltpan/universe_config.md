# 品种池

截止交易日 2026-09-30。`status` 与 `reason` 是人工维护的研究选择，SALT03 只读 `active` 品种。

| product_id | 品种 | status | folder | reason |
|---|---|---|---|---|
| CFFEX.IC | 中证500股指期货 | non active | CFFEX/IC | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CFFEX.IF | 沪深300股指期货 | non active | CFFEX/IF | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CFFEX.IH | 上证50股指期货 | non active | CFFEX/IH | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CFFEX.IM | 中证1000股指期货 | non active | CFFEX/IM | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CFFEX.T | 10年期国债期货 | non active | CFFEX/T | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CFFEX.TF | 5年期国债期货 | non active | CFFEX/TF | 与 TS 在 3M、6M、12M、3Y、5Y、10Y 均高度相关；Range 几乎相同，但 TS 的 6M Gap mean 更小，使用 TS 替代。 |
| CFFEX.TL | 30年期国债期货 | non active | CFFEX/TL | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CFFEX.TS | 2年期国债期货 | non active | CFFEX/TS | 6M Range median 仅 6.245%、Range mean 6.738%，单位保证金对应的日内波动空间在当前品种池最低，评级为 low。 |
| CZCE.AP | 苹果 | active | CZCE/AP | 未触发 0.85 相关性去重；Gap 较小、Range 中等，保留为低相关特色农产品。 |
| CZCE.CF | 棉花 | active | CZCE/CF | 2026-10-31 人工选入：近 6 个月平台占比 12.3%（频繁平台型，流动性 1 排第 56），一手保证金 7,029 元，建议起点 2013-11。 |
| CZCE.CJ | 红枣 | active | CZCE/CJ | 未触发 0.85 相关性去重；Range 较高且盘间 Gap 较小，保留独立农产品暴露。 |
| CZCE.CY | 棉纱 | non active | CZCE/CY | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CZCE.FG | 玻璃 | active | CZCE/FG | 与 SA 相关但未达到 0.85；Range 较高、Gap 相对受控，保留建材代表。 |
| CZCE.MA | 甲醇 | active | CZCE/MA | 2026-10-31 人工选入：近 6 个月平台占比 1.7%（中间型，流动性 1 排第 31），一手保证金 3,325 元，建议起点 2014-12。 |
| CZCE.OI | 菜油 | active | CZCE/OI | 2026-10-31 人工选入：近 6 个月平台占比 0.1%（Flow 型，流动性 1 排第 14），一手保证金 9,195 元，建议起点 2013-05。 |
| CZCE.PF | 短纤 | active | CZCE/PF | 2026-10-31 人工选入：近 6 个月平台占比 2.1%（中间型，流动性 1 排第 34），一手保证金 4,104 元，建议起点 2020-10。此前因与 EG 相关被替代，现放回。 |
| CZCE.PK | 花生 | non active | CZCE/PK | 6M Range median 11.104%，同时 Range/Gap ratio 仅 4.92x；在当前筛选中波动空间与效率均处低位，评级为 low。 |
| CZCE.PL | 丙烯 | non active | CZCE/PL | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CZCE.PR | 瓶片 | non active | CZCE/PR | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CZCE.PX | 对二甲苯 | active | CZCE/PX | 2026-10-31 人工选入：近 6 个月平台占比 0.5%（Flow 型，流动性 1 排第 21），一手保证金 4,597 元，建议起点 2023-09。 |
| CZCE.RM | 菜籽粕 | active | CZCE/RM | 作为 RM/M 粕类组代表保留；相对 M 的 Range 增幅大于 Gap 增幅，Q6 更高。 |
| CZCE.RS | 菜籽 | non active | CZCE/RS | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| CZCE.SA | 纯碱 | active | CZCE/SA | 未触发 0.85 相关性去重；Range 位于全池前列，Gap 相对受控。 |
| CZCE.SF | 硅铁 | active | CZCE/SF | 与 SM 属同一产业篮子但相关性未达到 0.85；Range 充足，保留铁合金暴露。 |
| CZCE.SH | 烧碱 | active | CZCE/SH | 2026-10-31 人工选入：近 6 个月平台占比 12.0%（频繁平台型，流动性 1 排第 51），一手保证金 5,454 元，建议起点 2023-09。 |
| CZCE.SM | 锰硅 | active | CZCE/SM | 与 SF 相关性中等且未达到去重线；保留不同铁合金供需因素。 |
| CZCE.SR | 白糖 | active | CZCE/SR | 未触发 0.85 相关性去重；与其他特色农产品相关性低，保留分散作用。 |
| CZCE.TA | PTA | active | CZCE/TA | 2026-10-31 人工选入：近 6 个月平台占比 0.9%（Flow 型，流动性 1 排第 27），一手保证金 3,134 元，建议起点 2008-10。 |
| CZCE.UR | 尿素 | active | CZCE/UR | 未触发 0.85 相关性去重；Range 尚可，日开盘 Gap 偏高，作为需单独控制闭市风险的品种保留。 |
| DCE.A | 豆一 | active | DCE/A | 未触发 0.85 相关性去重；Gap 较小、Range 中等，保留独立豆类暴露。 |
| DCE.B | 豆二 | active | DCE/B | 2026-10-31 人工选入：近 6 个月平台占比 8.1%（中间型，流动性 1 排第 45），一手保证金 4,054 元，建议起点 2018-02。 |
| DCE.BB | 胶合板 | non active | DCE/BB | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| DCE.BZ | 纯苯 | non active | DCE/BZ | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| DCE.C | 玉米 | active | DCE/C | 2026-10-31 人工选入：近 6 个月平台占比 35.6%（频繁平台型，流动性 1 排第 77），一手保证金 1,530 元，建议起点 2005-01。 |
| DCE.CS | 玉米淀粉 | active | DCE/CS | 未触发 0.85 相关性去重；Gap 尾部较小，Range 偏低但具有分散价值。 |
| DCE.EB | 苯乙烯 | active | DCE/EB | PF、PP、L 被其他代表替代后，EB 与保留品种不存在 0.85 冲突；Range 高但 Gap 也高，按事件型品种保留。 |
| DCE.EG | 乙二醇 | active | DCE/EG | 作为化工网络的均衡代表保留；替代 PF、L，并覆盖部分 PP 暴露，Q6 高于这些直接冲突品种。 |
| DCE.FB | 纤维板 | non active | DCE/FB | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| DCE.I | 铁矿石 | active | DCE/I | 与成材相关但未达到 0.85；Range/Gap 较均衡，保留炉料风险因子。 |
| DCE.J | 焦炭 | non active | DCE/J | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| DCE.JD | 鸡蛋 | active | DCE/JD | 未触发 0.85 相关性去重；与其他农业品种相关性低，保留养殖类分散暴露。 |
| DCE.JM | 焦煤 | active | DCE/JM | 与 I、RB 的相关性未达到 0.85；Range 较高，保留独立焦煤供需因子。 |
| DCE.L | 聚乙烯 | active | DCE/L | 2026-10-31 人工选入：近 6 个月平台占比 0.0%（Flow 型，流动性 1 排第 10），一手保证金 4,094 元，建议起点 2008-06。此前因与 EG 相关被替代，现放回。 |
| DCE.LG | 原木 | non active | DCE/LG | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| DCE.LH | 生猪 | active | DCE/LH | 未触发 0.85 相关性去重；Range 较高且盘间 Gap 小，日开盘 Gap 需单独控制。 |
| DCE.M | 豆粕 | non active | DCE/M | 与 RM 在 6M、10Y 达到 0.85；RM 的 Range 明显更大且 Q6 更高，使用 RM 替代。 |
| DCE.P | 棕油 | active | DCE/P | 作为 P/Y 油脂组代表保留；虽然 Gap 略高，但 Range 增量更大且 Q6 更高。 |
| DCE.PG | 液化气 | active | DCE/PG | 作为能源敏感化工代表保留；替代 LU 并覆盖部分 PP 暴露，Range 明显更大，Gap 风险需单独控制。 |
| DCE.PP | 聚丙烯 | active | DCE/PP | 2026-10-31 人工选入：近 6 个月平台占比 0.0%（Flow 型，流动性 1 排第 7），一手保证金 4,286 元，建议起点 2014-02。此前因与 EG、PG 相关被替代，现放回。 |
| DCE.RR | 粳米 | non active | DCE/RR | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| DCE.V | PVC | active | DCE/V | 与聚烯烃同属化工篮子但相关性未达到 0.85；Range 高，Gap 也偏高，作为事件型品种保留。 |
| DCE.Y | 豆油 | active | DCE/Y | 2026-10-31 人工选入：近 6 个月平台占比 0.7%（Flow 型，流动性 1 排第 25），一手保证金 8,934 元，建议起点 2006-01。此前因与 P 相关被替代，现放回。 |
| GFEX.LC | 碳酸锂 | non active | GFEX/LC | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| GFEX.PD | 钯 | non active | GFEX/PD | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| GFEX.PS | 多晶硅 | non active | GFEX/PS | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| GFEX.PT | 铂 | non active | GFEX/PT | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| GFEX.SI | 工业硅 | active | GFEX/SI | 2026-10-31 人工选入：近 6 个月平台占比 18.9%（频繁平台型，流动性 1 排第 63），一手保证金 5,130 元，建议起点 2022-12。 |
| INE.BC | 国际铜 | non active | INE/BC | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| INE.EC | 集运指数(欧线) | non active | INE/EC | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| INE.LU | 低硫燃油 | active | INE/LU | 2026-10-31 人工选入：近 6 个月平台占比 0.3%（Flow 型，流动性 1 排第 20），一手保证金 12,008 元，建议起点 2020-06。此前因与 PG 相关被替代，现放回。 |
| INE.NR | 20号胶 | active | INE/NR | 2026-10-31 人工选入：近 6 个月平台占比 8.0%（中间型，流动性 1 排第 44），一手保证金 18,766 元，建议起点 2020-10。此前因与 RU 相关被替代，现放回。 |
| INE.SC | 原油 | non active | INE/SC | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.AD | 铸造铝合金 | non active | SHFE/AD | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.AG | 白银 | non active | SHFE/AG | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.AL | 铝 | non active | SHFE/AL | 6M Range median 11.434%，同时 Range/Gap ratio 仅 3.76x，单位保证金波动和波动效率均偏低，评级为 low。 |
| SHFE.AO | 氧化铝 | active | SHFE/AO | 2026-10-31 人工选入：近 6 个月平台占比 18.5%（频繁平台型，流动性 1 排第 61），一手保证金 5,929 元，建议起点 2023-06。 |
| SHFE.AU | 黄金 | non active | SHFE/AU | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.BR | 丁二烯橡胶 | active | SHFE/BR | 2026-10-31 人工选入：近 6 个月平台占比 2.4%（中间型，流动性 1 排第 35），一手保证金 11,109 元，建议起点 2023-07。 |
| SHFE.BU | 沥青 | active | SHFE/BU | 与能源品种相关但未达到 0.85；Range 尚可、Gap 偏高，按能源事件型品种保留。 |
| SHFE.CU | 铜 | non active | SHFE/CU | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.FU | 燃油 | active | SHFE/FU | 2026-10-31 人工选入：近 6 个月平台占比 0.2%（Flow 型，流动性 1 排第 18），一手保证金 9,627 元，建议起点 2018-07。 |
| SHFE.HC | 热卷 | non active | SHFE/HC | 与 RB 在全部六个窗口均高度相关；RB 同时具有更大的 6M Range 和更小的 6M Gap mean，使用 RB 替代。 |
| SHFE.NI | 镍 | active | SHFE/NI | 与 SS 相关但未达到 0.85；保留有色和不锈钢交叉暴露，1min 活动效率需单独检查。 |
| SHFE.OP | 胶版印刷纸 | non active | SHFE/OP | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.PB | 铅 | non active | SHFE/PB | 6M Range median 仅 8.733%、Range mean 9.520%，单位保证金日内波动不足 10%，评级为 low。 |
| SHFE.RB | 螺钢 | non active | SHFE/RB | 6M Range median 仅 8.197%、Range mean 9.030%；虽然 Range/Gap ratio 较高，但主要来自 Gap 很小，绝对日内机会仍过低，评级为 low。 |
| SHFE.RU | 天胶 | active | SHFE/RU | 作为 RU/NR 橡胶组代表保留；Gap 更小、Q6 更高，替代 NR。 |
| SHFE.SN | 锡 | non active | SHFE/SN | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.SP | 纸浆 | active | SHFE/SP | 没有稳定的高相关替代；Range/Gap 组合较好，保留为独立风险因子。 |
| SHFE.SS | 不锈钢 | active | SHFE/SS | 与 NI 相关但未达到 0.85；Gap 相对干净，保留不锈钢产业暴露。 |
| SHFE.WR | 线材 | non active | SHFE/WR | 2026-10-31 加入 Saltpan，尚未做研究筛选。 |
| SHFE.ZN | 锌 | non active | SHFE/ZN | 6M Range median 10.182%，接近最低区间；Range/Gap ratio 仅 3.11x，波动空间和效率同时偏低，评级为 low。 |

## 未进入 Saltpan 的品种

| product_id | 品种 | 原因 |
|---|---|---|
| CFFEX.IO | 沪深300股指期权 | 期权，暂不研究 |
| CZCE.ER | 早籼稻 | 已退市 |
| CZCE.GN | 待确认 | 品种待确认 |
| CZCE.JR | 粳稻 | 2022-12-30 以后再无成交 |
| CZCE.LR | 晚籼稻 | 已退市 |
| CZCE.ME | 甲醇 | 已退市 |
| CZCE.PM | 普麦 | 2022-07-11 以后再无成交 |
| CZCE.RI | 早籼稻 | 2022-06-30 以后再无成交 |
| CZCE.RO | 菜油 | 已退市 |
| CZCE.TC | 动力煤 | 已退市 |
| CZCE.WH | 强麦 | 2025-08-15 以后再无成交 |
| CZCE.WS | 强麦 | 已退市 |
| CZCE.WT | 硬麦 | 已退市 |
| CZCE.ZC | 动力煤 | 2022-12-30 以后再无成交 |
| DCE.L_F | 聚乙烯月均价 | 月均价合约，不是常规期货合约 |
| DCE.PP_F | 聚丙烯月均价 | 月均价合约，不是常规期货合约 |
| DCE.V_F | PVC月均价 | 月均价合约，不是常规期货合约 |
| INE.SCTAS | 原油TAS | 特殊序列，没有常规合约 1min |
