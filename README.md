# DFDN：每日市场与重点行业复盘

Cursor Agent Skill。检索公开来源，整理中国与美国股市、债市、黄金、原油和亚太主要指数，并对重点行业做基本面与技术面拆解。默认行业是半导体与芯片。交付物是交互式 Cursor Canvas，另附一段对话摘要。

材料里没有的数字、日期和因果关系不补。不提供买卖、仓位、目标价或收益承诺。

## 目录

```text
SKILL.md              执行步骤、时点规则、Canvas 结构、合规边界
sources.md            官方来源和取数顺序
sector-analysis.md    半导体基本面四维与技术面四步
scripts/calc_tech_indicators.py
                      从交易所和 FRED 拉取日线，计算均线、RSI、ATR、ADX、MACD、布林带
```

## 在 Cursor 里启用

把本仓库放到技能目录，文件夹名保持为 `daily-financial-data-and-news-workflow`。

个人技能，所有项目可用：

```text
%USERPROFILE%\.cursor\skills\daily-financial-data-and-news-workflow
```

只在当前项目使用：

```text
.cursor/skills/daily-financial-data-and-news-workflow
```

启用后，在对话里说「DFDN」「今日市场」「盘后」或「半导体复盘」，代理会读取 `SKILL.md` 并按其中的步骤执行。

## 运行依赖

技术指标脚本需要本机 Python 3，以及能访问中证指数、上交所、深交所和 FRED 的网络。脚本只读取公开行情，不保存密钥。

```bash
python scripts/calc_tech_indicators.py --tail 15
```

Canvas 文件由 Cursor 写到当前工作区对应的 `canvases/` 目录，不包含在本仓库里。

## 边界

本技能整理公开市场信息，供内部了解当日情况。输出不构成投资建议。
