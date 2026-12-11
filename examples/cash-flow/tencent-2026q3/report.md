# 现金流预测报告

- 来源：`/tmp/opencode/tencent_3q2026.pdf`
- 市场：HKEX；期间：2026Q3-YTD；口径：consolidated；币种：CNY
- 单位：基准单位（元/港币元）；假设由调用方显式给出，代码不做隐含预测。
- 原文校验：6/6 行通过 check-source。

## 1. 历史底座

| 字段 | 值 |
| --- | --- |
| revenue | — |
| operating_cash_flow | 156,713,000,000.00 |
| capex | — |
| free_cash_flow | — |
| beginning_cash | 141,041,000,000.00 |
| ending_cash | 231,717,000,000.00 |
| net_change_in_cash | 95,266,000,000.00 |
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
| 1 | 145,593,785,000.00 | 376,310,785,000.00 | 0.00 | 0.00 |
| 2 | 153,048,474,250.00 | 528,359,259,250.00 | 0.00 | 0.00 |
| 3 | 160,873,397,962.50 | 688,232,657,212.50 | 0.00 | 0.00 |

## 4. 多情景对比

### base

| year | free_cash_flow | ending_cash | revolver_draw | shortfall |
| --- | --- | --- | --- | --- |
| 1 | 145,593,785,000.00 | 376,310,785,000.00 | 0.00 | 0.00 |
| 2 | 153,048,474,250.00 | 528,359,259,250.00 | 0.00 | 0.00 |
| 3 | 160,873,397,962.50 | 688,232,657,212.50 | 0.00 | 0.00 |

### upside

| year | free_cash_flow | ending_cash | revolver_draw | shortfall |
| --- | --- | --- | --- | --- |
| 1 | 156,093,556,000.00 | 386,810,556,000.00 | 0.00 | 0.00 |
| 2 | 172,002,911,600.00 | 557,813,467,600.00 | 0.00 | 0.00 |
| 3 | 189,498,202,760.00 | 746,311,670,360.00 | 0.00 | 0.00 |

## 5. 敏感性矩阵

| growth | capex_ratio | free_cash_flow | ending_cash |
| --- | --- | --- | --- |
| 0.03 | 0.08 | 155,144,964,242.92 | 680,369,479,006.92 |
| 0.03 | 0.10 | 151,720,073,715.90 | 670,391,164,245.90 |
| 0.03 | 0.12 | 148,295,183,188.88 | 660,412,849,484.88 |
| 0.05 | 0.08 | 164,501,695,695.00 | 698,607,449,595.00 |
| 0.05 | 0.10 | 160,873,397,962.50 | 688,232,657,212.50 |
| 0.05 | 0.12 | 157,245,100,230.00 | 677,857,864,830.00 |
| 0.07 | 0.08 | 174,221,750,566.28 | 717,324,084,370.28 |
| 0.07 | 0.10 | 170,382,147,293.10 | 706,542,408,623.10 |
| 0.07 | 0.12 | 166,542,544,019.92 | 695,760,732,875.92 |

## 6. 规则发现

- 无

## 7. 分析师复核清单

| 检查项 | 结果 | 依据 |
| --- | --- | --- |
| 原文核验 | 6/6 行通过 | check-source |
| 期间/口径 | 2026Q3-YTD / consolidated / CNY | 夹具指令 |
| 关键字段 | 已取 4/12；缺 revenue, capex, free_cash_flow, debt_repaid, interest_bearing_debt, notes_and_accounts_receivable, inventories, notes_and_accounts_payable | 历史底座 |
| 现金桥 | 缺依赖 | checks.cash_bridge |
| 滚动勾稽 | 异常 | checks.cash_rollforward |
| 资产恒等 | 缺依赖 | checks.balance_sheet_identity |
| 盈利现金方向 | 缺依赖 | checks.earnings_cash_alignment |
| 自由现金流 | 未算（缺 CFO/capex） | forecast-input: CFO - capex |
| 偿债覆盖 | 缺依赖 | checks.debt_service_coverage |
| 融资依赖 | 通过 | checks.financing_dependence |
| 情景现金 | 第 3 年期末现金 688,232,657,212.50；循环贷 0.00；缺口 0.00 | project |
| 规则发现 | 0 条：无 | rules |
| 未做 | OCR/字体修复、预测假设生成、跨币种换算、新准则判断 | 边界 |

## 8. 边界

- 只提供历史底座上的算术情景；不含概率、折现、税务明细和完整营运资本融资结构。
- 未抽取到的字段显示为空，不会用模型补数。
- 情景结论须由人结合业务假设判断；本报告不替代信用审批或投资结论。
