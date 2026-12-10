# FinOnto（财析本体）

用于验证「财务本体 + 版本化规则库 + 抽取级评测」这套新想法的独立 MVP，不修改 `financial_analysis` 主项目。

核心命题：**确定性代码负责结构、单位与勾稽，LLM 只负责把千变万化的科目名映射进本体**。本体提供概念骨架，`soul.yaml` 提供可触发、可核对、可兜底的检查规则，评测集守住「不退化」。

`soul.md` 在这里落成机器可读的 `soul.yaml`：规则不是写给模型自觉遵守的散文，而是能被路由器精确匹配、被回归集验证的资产。

## 快速开始

```bash
cd /data/finonto
python -m pip install -r requirements-dev.txt

python -m finonto run fixtures/hidden_risk.txt
python -m finonto eval --baseline eval/baseline.json
python -m finonto attribute
python scripts/verify.py --determinism   # ruff + format + mypy + pytest + eval + 确定性
```

真实 PDF 可先限量试跑（适配器为 best-effort）：

```bash
python -m finonto run /path/to/report.pdf --market HKEX --period 2024-12-31 --pages 20
```

首次建立基线：

```bash
python -m finonto eval --write-baseline
```

## AI 编码工作流

仓库已按 opencode 项目级配置搭好：

| 入口 | 作用 |
|---|---|
| `AGENTS.md` | AI 必须遵守的项目规则、命令、不变量、变更清单 |
| `docs/ARCHITECTURE.md` | 模块、数据流、语义、扩展点、失败模式 |
| `opencode.json` | 项目级权限、ruff 格式化、watcher 忽略、外部 raw 读取 |
| `.opencode/commands/` | `/check`、`/eval`、`/baseline`、`/change` |
| `.opencode/agents/` | `reviewer`（只读审检）、`evaluator`（只读评测分析） |
| `.opencode/skills/` | `verify-finonto`、`extend-finonto`、`analyze-new-report`（真实年报实测）三个工作流 |

提交前统一跑 `python scripts/verify.py --determinism`（`Makefile` 提供 `make check` 等等价快捷方式）。夹具变更会使基线 `dataset_digest` 失效，必须显式重建基线，不得手改。

## 组成

| 路径 | 作用 |
|---|---|
| `ontology/credit_core.yaml` | 24 个科目节点（含现金流桥接科目）、A股/港股别名、14 条勾稽/约束关系 |
| `soul/soul.yaml` | v0.5 规则库：S001~S016，含现金流质量与桥接核查，条件 → 动作 → 兜底 |
| `fixtures/` | 9 份带陷阱的合成样本 + 人工标注；`fixtures/real/` 为 5 份真实年报摘录样本 |
| `finonto/` | 解析、映射、勾稽、规则路由、评测、错题归因 |
| `eval/` | 基线、门禁阈值、错题日志 |

## 流水线

1. **解析**：文本夹具或 PDF → 行项目（带页码、单位、币种、期间、口径、原文摘录）
2. **映射**：科目名 → 本体节点；未命中的科目进入 `unmapped`，作为补本体依据
3. **来源闸门**：缺 `source_page` 或 `quote` 的数值强制置空并记 `G001`
4. **勾稽**：本体声明的公式与约束按「期间 × 口径 × 币种」求值，不跨币种合并；含自由现金流、现金桥、期末现金与货币资金口径差、净利润恒等式
5. **规则路由**：只激活命中条件的 soul 规则，输出发现
6. **评测**：抽取准确率、幻觉率、溯源可验证率、陷阱识别率、回归零退化

## 量化指标

`eval/gate.yaml` 默认门禁：

- 抽取准确率 ≥ 92%（数值 + 币种 + 期间 + 口径）
- 幻觉率 = 0（原文未披露必须为 null）
- 溯源可验证率 ≥ 95%
- 陷阱识别率 ≥ 85%
- 回归率 ≤ 2%

## 设计边界

- 数字由人工或 AI 从年报文本抄成夹具，代码只做确定性的换算、映射、校验与评测；PDF 适配器是 best-effort，仅用于把真实年报转成夹具，不进评测基线。
- 运行时不接 LLM 自动映射（口径易错、可能绕开来源闸门、破坏确定性、掩盖别名缺口、依赖凭证）；AI 只在制作夹具时辅助认科目名，结果必须落成别名并加测试。
- 不做汇率换算；不同币种不合并勾稽。
- `soul.yaml` 只沉淀跨版式陷阱与兜底动作，不写单个公司的流水账。
- 科目别名冲突在加载本体时直接报错，避免静默串科目。
- 输出全部排序，跨进程可复现；不使用 `date.today()` 之类时间依赖。

## 与主项目的关系

主项目 `financial_analysis` 已有确定性提取、LLM 补齐、工作底稿与检索评测。FinOnto 只验证主项目尚未闭环的四块：

1. 声明式本体关系（而非硬编码勾稽）
2. soul 规则库的版本化与错题回流
3. 抽取级评测（而非仅检索问答）
4. 受限资金与短期刚性债务口径

验证通过后，再把结论反哺主项目；本仓库保持独立。
