# 现金流预测报告

- 来源：`/tmp/opencode/alibaba_sep2026.pdf`
- 市场：HKEX；期间：2026-09-YTD；口径：consolidated；币种：CNY
- 单位：基准单位（元/港币元）；假设由调用方显式给出，代码不做隐含预测。
- 原文校验：8/8 行通过 check-source。

## 1. 历史底座

| 字段 | 值 |
| --- | --- |
| revenue | — |
| operating_cash_flow | 38,635,000,000.00 |
| capex | 118,155,000,000.00 |
| free_cash_flow | -79,520,000,000.00 |
| beginning_cash | 173,568,000,000.00 |
| ending_cash | 232,778,000,000.00 |
| net_change_in_cash | 59,210,000,000.00 |
| debt_repaid | — |
| interest_bearing_debt | — |
| notes_and_accounts_receivable | — |
| inventories | — |
| notes_and_accounts_payable | — |

## 2. 假设（用户提供）

| 参数 | 值 |
| --- | --- |
| growth | 0.05 |
| capex_ratio | 0.10 |
| debt_repayment | 1000000000 |
| years | 3 |
| gross_margin | 0.20 |
| ar_days | 30 |
| inventory_days | 45 |
| ap_days | 40 |
| interest_rate | 0.05 |
| opening_debt | 50000000000 |
| min_cash | 100000000000 |
| revolver_capacity | 50000000000 |

## 3. 基准情景

| year | free_cash_flow | ending_cash | revolver_draw | shortfall |
| --- | --- | --- | --- | --- |
| 1 | 34,010,075,000.00 | 265,788,075,000.00 | 0.00 | 0.00 |
| 2 | 35,885,578,750.00 | 300,673,653,750.00 | 0.00 | 0.00 |
| 3 | 37,852,357,687.50 | 337,526,011,437.50 | 0.00 | 0.00 |

## 4. 多情景对比

### base

| year | free_cash_flow | ending_cash | revolver_draw | shortfall |
| --- | --- | --- | --- | --- |
| 1 | 34,010,075,000.00 | 265,788,075,000.00 | 0.00 | 0.00 |
| 2 | 35,885,578,750.00 | 300,673,653,750.00 | 0.00 | 0.00 |
| 3 | 37,852,357,687.50 | 337,526,011,437.50 | 0.00 | 0.00 |

### upside

| year | free_cash_flow | ending_cash | revolver_draw | shortfall |
| --- | --- | --- | --- | --- |
| 1 | 36,598,620,000.00 | 268,376,620,000.00 | 0.00 | 0.00 |
| 2 | 40,558,482,000.00 | 307,935,102,000.00 | 0.00 | 0.00 |
| 3 | 44,909,330,200.00 | 351,844,432,200.00 | 0.00 | 0.00 |

## 5. 敏感性矩阵

| growth | capex_ratio | free_cash_flow | ending_cash |
| --- | --- | --- | --- |
| 0.03 | 0.08 | 36,440,107,033.40 | 335,587,474,813.40 |
| 0.03 | 0.10 | 35,595,756,880.50 | 333,127,486,230.50 |
| 0.03 | 0.12 | 34,751,406,727.60 | 330,667,497,647.60 |
| 0.05 | 0.08 | 38,746,854,525.00 | 340,083,745,025.00 |
| 0.05 | 0.10 | 37,852,357,687.50 | 337,526,011,437.50 |
| 0.05 | 0.12 | 36,957,860,850.00 | 334,968,277,850.00 |
| 0.07 | 0.08 | 41,143,173,400.60 | 344,698,021,980.60 |
| 0.07 | 0.10 | 40,196,582,674.50 | 342,039,978,024.50 |
| 0.07 | 0.12 | 39,249,991,948.40 | 339,381,934,068.40 |

## 6. 规则发现

- [info] S011 自由现金流为负：经营现金流为正但扣资本开支后为负。先确认 capex 是否把现金流量表流出按正数抄入；若无误，区分扩张性投入与现金创造能力。

## 7. 分析师复核清单

| 检查项 | 结果 | 依据 |
| --- | --- | --- |
| 原文核验 | 8/8 行通过 | check-source |
| 期间/口径 | 2026-09-YTD / consolidated / CNY | 夹具指令 |
| 关键字段 | 已取 6/12；缺 revenue, debt_repaid, interest_bearing_debt, notes_and_accounts_receivable, inventories, notes_and_accounts_payable | 历史底座 |
| 现金桥 | 通过 | checks.cash_bridge |
| 滚动勾稽 | 通过 | checks.cash_rollforward |
| 资产恒等 | 缺依赖 | checks.balance_sheet_identity |
| 盈利现金方向 | 缺依赖 | checks.earnings_cash_alignment |
| 自由现金流 | -79,520,000,000.00 | forecast-input: CFO - capex |
| 偿债覆盖 | 缺依赖 | checks.debt_service_coverage |
| 融资依赖 | 通过 | checks.financing_dependence |
| 情景现金 | 第 3 年期末现金 337,526,011,437.50；循环贷 0.00；缺口 0.00 | project |
| 规则发现 | 1 条：S011 | rules |
| 未做 | OCR/字体修复、预测假设生成、跨币种换算、新准则判断 | 边界 |

## 8. 边界

- 只提供历史底座上的算术情景；不含概率、折现、税务明细和完整营运资本融资结构。
- 未抽取到的字段显示为空，不会用模型补数。
- 情景结论须由人结合业务假设判断；本报告不替代信用审批或投资结论。
