# 来源规范（sources.md）

执行 `SKILL.md` 时按本文件取数。每一项数字都要能回到本次打开的页面、官方接口或随附脚本输出。不得用模型记忆填补点位、收益率、成交额、估值分位、技术指标或发布日期。

## 取数顺序

1. 使用该指标的「首选」（含 `scripts/calc_tech_indicators.py` 直连的交易所与中证指数官方行情接口）。
2. 首选无法打开，或页面没有观测日的数字时，使用「备选」。
3. 备选仍无数字时，检索「发布机构全称 + 指标名称 + 观测日」。只采用写明发布机构、指标名称和日期的页面。
4. 仍无数字时，该指标在对应模块标注「未覆盖」（Canvas 中不渲染无数据空图表，改在覆盖范围与未纳入内容中说明未能取得的发布机构），不继续无限更换来源。

同一指标出现两个数字时，两个都保留在检索记录中。正文/Canvas 采用优先级更高的来源，并在来源注记中说明另一个数字的来源和差额。

门户网站（包括东方财富、新浪财经、同花顺、Yahoo Finance、Investing.com）只用于定位发布机构原文；门户自行展示的点位仅在第 3 步仍失败时可采用，来源必须标注「门户转载，未核对到发布机构原文」。

## 跨资产行情与基准

URL 中的 `YYYY-MM-DD`、`YYYYMM` 和四位公历年按本次观测日替换。国债收益率空单元格或 FRED 序列中的 `.` 表示该日无有效值，必须跳过并采用最后一个有效观测日，不得记为 0，也不得把前一日数值称为当日收盘。

### 美国国债

首选：美国财政部每日名义国债平价收益率曲线（CSV，无需密钥）：
- 当月最新：`https://home.treasury.gov/resource-center/data-chart-center/interest-rates/current-month/par-yield-curve/csv/current-month.csv`
- 全年历史（用于跨月对比前一有效交易日）：`https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/YYYY/all?_format=csv&field_tdr_date_value=YYYY&type=daily_treasury_yield_curve`

读取列名 `2 Yr`、`10 Yr`，取最近两个有效交易日计算基点变动，单位百分数。正文/Canvas 统称「美国国债平价收益率」，不写成到期收益率或即期收益率。

备选：圣路易斯联储 FRED 恒定到期收益率（可能晚一个工作日；日期早于财政部文件时以财政部为准）：
- 2 年：`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS2`
- 10 年：`https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10`

实际收益率默认关闭；配置开启时首选财政部 `daily_treasury_real_yield_curve` 10 年期，备选 FRED `DFII10`，统称「美国国债 10 年期实际收益率」。

### 中国国债

首选：中央国债登记结算有限责任公司编制的「中债国债收益率曲线」（起止日设为观测日及其前约五个日历日）：
`https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/historyQuery?locale=cn_ZH&qxId=ycqx&gjqx=0&startDate=YYYY-MM-DD&endDate=YYYY-MM-DD`

只读取曲线名称恰为「中债国债收益率曲线」的 10 年期到期收益率，单位百分数，在同一曲线相邻两个有效交易日之间计算基点变动。

备选：财政部国债收益率曲线 `https://yield.chinabond.com.cn/cbweb-czb-web/czb/moreInfo?locale=cn_ZH&nameType=1`。采用备选时必须写「财政部国债收益率曲线」，不得混称为中债。

信用利差仅在同日「中债商业银行普通债收益率曲线(AAA)」或「中债中短期票据收益率曲线(AAA)」10 年期与「中债国债收益率曲线」10 年期变动方向相反时写入，注明「据同一日期两条曲线的水平计算」。

### 中国与美国股市

| 指标 | 发布机构 | 首选入口 | 注意事项 |
| --- | --- | --- | --- |
| 沪深 300（000300） | 中证指数有限公司 | `https://www.csindex.com.cn/zh-CN` 及 `scripts/calc_tech_indicators.py` | 采用带时间的收盘或盘中点位和涨跌幅 |
| 上证指数（000001） | 上海证券交易所 | `http://www.sse.com.cn/`（可与中证指数同页核对，不一致时以上交所为准） | 不得把其他上证系指数混写为上证指数 |
| 创业板指（399006） | 深圳证券交易所 | `https://www.szse.cn/` 及 `scripts/calc_tech_indicators.py` | 不得写成创业板综 |
| 标普 500、道琼斯工业平均指数 | 标普道琼斯指数公司 | `https://www.spglobal.com/spdji/`；页面无当日值时检索发布机构或新华社收盘电讯 | 核对交易日与涨跌幅正负号 |
| 纳斯达克综合指数 | 纳斯达克 | `https://www.nasdaq.com/`；页面无当日值时检索发布机构或新华社收盘电讯 | 不得用纳斯达克 100 代替综合指数 |

两市成交额：上交所（`000001` 成交额）与深交所（`399001`/`399106` 深市全市场成交额）同时取得时方可相加，注明「沪深交易所成交额相加」，不得把含北交所的「沪深北三市成交额」直接称为沪深两市成交额。

### 日经 225、韩国综指、恒生指数

| 指标 | 发布机构 | 首选入口 | 注意事项 |
| --- | --- | --- | --- |
| 日经 225 | 日本经济新闻社 | `https://indexes.nikkei.co.jp/en/nkave/index/` | 盘后采用标有 `Close` 的数值 |
| 韩国综合股价指数（KOSPI） | 韩国交易所（KRX） | 检索韩国交易所公布的 KOSPI 收盘（韩联社/首尔经济等注明 KRX 终值报道或新华社电讯） | 公开接口需密钥，不申请密钥、不写入文件 |
| 恒生指数 | 恒生指数有限公司 | `https://www.hsi.com.hk/`；SPA 无静态值时检索新华社港股收盘电讯或按取数顺序处理 | 16:00 前尚未收盘时必须标注盘中及时刻 |

### 黄金与原油

- **国际金价**：首选 ICE Benchmark Administration 管理的 `LBMA Gold Price PM`（美元/金衡盎司，伦敦时间 15:00 定盘；官网历史表需授权时可采用上海有色网 SMM、泰国期交所 TFEX 等明确注明 IBA/LBMA 定盘基准的转载记录并写明转载方）。无法取得定盘价时，可记录写明市场和报价时刻的现货价格并标注「非定盘价」；COMEX 黄金期货须标明合约月份并单列，不得冒充现货。
- **国内金价**：上海黄金交易所 `https://www.sge.com.cn/`（移动端延时行情 `https://www.sge.com.cn/h5_sjzx/yshq`），合约固定为 `Au99.99`（元/克），不得用 `Au(T+D)` 代替现货。
- **原油**：现货首选美国能源信息署（EIA）Daily Prices `https://www.eia.gov/todayinenergy/prices.php`（备选 FRED `DCOILWTICO`、`DCOILBRENTEU`），写明 WTI / Brent、美元/桶及现货收盘日。现货滞后于最近交易日时，可同时列示新华社或交易所披露、注明交割月份的 NYMEX WTI 与 ICE Brent 期货结算价，明确标注「期货」。

## 重点行业深度研究（半导体与芯片）数据源

### 1. 行情与技术指标日线源

- **A 股半导体指数**：中证指数有限公司官方日线与日内接口（由 `scripts/calc_tech_indicators.py` 自动拉取并复算）：
  - 上证科创板芯片指数（`000685`）
  - 中证半导体产业指数（`931865`）
  - 中证全指半导体产品与设备指数（`H30184`，按需启用）
- **A 股场内代表性代理（Proxy）**：深圳证券交易所官方历史与分时接口（`scripts/calc_tech_indicators.py`）：
  - 华夏国证半导体芯片 ETF（`159995`，跟踪国证半导体芯片指数 `980017`）。脚本会自动检测份额折算缺口，仅采用最近一次折算后的连续复权等价区间计算均线、`ATR(14)` 与 `RSI(14)`。
- **海外芯片基准**：费城半导体指数（`PHLX Semiconductor Index, SOX`）：
  - 首选：纳斯达克官方指数页 `https://indexes.nasdaq.com/index/History/SOX`（含当日收盘、涨跌幅、最高、最低）
  - 同源序列（用于计算 `MA20`、`MA60`、`RSI(14)` 与历史回撤）：圣路易斯联储 FRED `https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQSOX`

### 2. 产业基本面、财报与估值数据源

| 维度 | 权威来源 | 口径要求 |
| --- | --- | --- |
| 全球及区域销售额 | 世界半导体贸易统计组织（WSTS `https://www.wsts.org/`）、美国半导体行业协会（SIA `https://www.semiconductors.org/`） | 注明统计月份/季度、3 个月移动平均口径，区分存储涨价（ASP）与出货量贡献 |
| 设备与晶圆硅片 | 国际半导体产业协会（SEMI）公开报告或权威财经媒体署名转述 | 注明季度及同比/环比 |
| 国内宏观与进出口 | 国家统计局 `https://www.stats.gov.cn/`（高技术制造业 PMI、集成电路产量）、海关总署 | 注明统计期，不把累计增速写成当月增速 |
| 龙头公司经营与公告 | 巨潮资讯 `http://www.cninfo.com.cn/`、上交所/深交所公告、台积电月度营收及 6-K 披露 | 产能利用率（如中芯国际、华虹宏力）、资本开支指引必须写明报告期 |
| 板块财报汇总与持仓 | 具名证券公司研究所发布的行业定期综述（如季报综述、月度策略） | 必须写明券商名称、报告发布日期、样本范围（如申万半导体）及报告期（如 `3Q26`） |
| 指数估值与两融资金 | 中证指数官网、沪深交易所两融统计、三大证券报两融报道、理杏仁等专业指数估值库 | 引用 `PE(TTM)` / `PB` 及历史分位时，必须写明统计机构、截止日期、「市值加权」或「等权」口径及历史分位起算区间 |

## 新闻政策与来源优先级

### 政策与日程原文

- 中国：中国人民银行 `https://www.pbc.gov.cn/`、国家统计局 `https://www.stats.gov.cn/`、财政部、中国证监会、国家外汇管理局。
- 美国：美联储新闻稿 `https://www.federalreserve.gov/newsevents/pressreleases.htm`、FOMC 议息日历 `https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm`、美国劳工统计局 `https://www.bls.gov/`（含发布日程 `schedule/YYYY/MM_sched.htm`）、美国经济分析局 `https://www.bea.gov/`。
- 事实报道：新华社 `https://www.news.cn/`、中国证券报 `https://www.cs.com.cn/`、上海证券报 `https://www.cnstock.com/`、证券时报 `https://www.stcn.com/`；国际事件可用路透社或美联社（其中行情点位须与发布机构核对）。

### 冲突裁决优先级

1. 指标法定发布机构或监管/统计机关原文（含官方行情接口直接返回的日线与快照）。
2. 转载官方序列的统计机构（如 FRED、EIA）。
3. 新华社与三大证券报中已注明发布机构和时间的事实报道。
4. 写明机构名称与日期的券商研报、行业协会及专业估值数据库统计（研报观点以「某机构认为」呈现，不参与官方点位冲突裁决）。
5. 门户转载（仅在前四级无法取得时采用，必须标注「门户转载，未核对到发布机构原文」）。

自媒体、未署名社区帖、无日期截图及无出处传闻一律不采用。
