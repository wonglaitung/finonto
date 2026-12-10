# FinOnto Architecture

## 目标与非目标

目标：验证一套可迁移的财报分析骨架——本体负责概念与关系，确定性代码负责数值与勾稽，规则库负责陷阱核查，评测集负责防退化。

非目标：完整年报解析器、LLM 抽取平台、知识图谱存储、Web UI。这些属于主项目 `financial_analysis`。FinOnto 保持小、可测、可替换。

## 模块图

```text
                    ┌──────────────┐
  .txt / .pdf ────▶ │ document.py  │ RawRow[]
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │  mapper.py   │ NodeValue[] + unmapped + conflicts
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │  pipeline    │ G001 source guard
                    └──────┬───────┘
              ┌────────────┴────────────┐
              ▼                         ▼
       ┌──────────────┐          ┌──────────────┐
       │  checks.py   │          │   rules.py   │
       │ 公式/约束     │          │ soul 路由     │
       └──────┬───────┘          └──────┬───────┘
              └────────────┬────────────┘
                           ▼
                    ┌──────────────┐
                    │    Report    │
                    └──────┬───────┘
              ┌────────────┴────────────┐
              ▼                         ▼
       ┌──────────────┐          ┌──────────────┐
       │ evaluation.py│          │attribution.py│
       └──────────────┘          └──────────────┘
```

`ontology.py` 是配置加载与校验层，不持有运行时状态；`models.py` 是跨模块契约；`expr.py` 是安全表达式求值器。

## 数据模型

- `RawRow`：解析原样。`raw_values` 与 `periods` 等长；`unit` 是换算到基准单位的乘数；`quote` 是原文行。
- `NodeValue`：`value_base = raw_value × unit`。保留原始 `unit`、`currency`、`period`、`scope`、`page`、`quote`、`restated`。
- `Report`：`nodes`、`derived`、`checks`、`findings`、`unmapped`、`flags`。所有序列化均显式排序。

基准单位：金额统一折算为「元」（CNY）或「港币元」（HKD）等**各自币种**的基准单位；不做汇率换算。

## 解析层

文本夹具指令：

| 指令 | 作用 |
|---|---|
| `@market A_SHARE\|HKEX` | 选择别名空间 |
| `@page N` | 页码（1 基），写入 `source_page` |
| `@unit 千元\|百万元\|亿元\|'000\|1000` | 单位乘数 |
| `@currency CNY\|HKD\|USD` | 币种 |
| `@period 2024-12-31` | 单期 |
| `@columns p1 p2` | 多期并列，行值数必须等于期数 |
| `@scope consolidated\|parent` | 合并/母公司 |
| `@restated` | 该块为调整后口径 |
| `@flag cross_page` | 显式文档标记 |
| `@strip_source` | 清空 quote，用于验证 G001 |

自动标记：`restatement`、`cross_page`、`multi_period`、`unit_switch`、`scope_mix`、`ocr_noise`。

PDF 适配器：pdfplumber 逐页 `extract_text()`，正则抓「标签 + 1~6 个数字」的行；页级单位声明优先。它是 best-effort，不保证列对齐；评测只用文本夹具。

## 本体层

形如：

```yaml
nodes:
  - id: cash_and_equivalents
    name_zh: 货币资金及现金等价物
    statement: BS
    aliases:
      A_SHARE: [货币资金, ...]
      HKEX: [现金及现金等价物, 現金及現金等價物, ...]
relations:
  - id: usable_cash
    kind: formula
    expr: "cash_and_equivalents - restricted_cash"
    result_node: usable_cash
  - id: usable_cash_guard
    kind: constraint
    expr: "usable_cash >= 0"
    severity: high
```

校验规则：

- 节点 id 唯一；每个市场都有别名；同一市场内别名唯一（归一化后比较）。
- 关系表达式只允许数值、节点名、`+ - * /`、比较、`and/or/not`；禁止函数调用、属性访问、下标。
- `formula` 必须有 `result_node`；派生节点不得与本体节点重名；引用符号必须存在。
- 公式先于约束求值，因此约束可以引用 `usable_cash` 这类派生值。

## 勾稽层

按 `(period, scope, currency)` 分组，每组构造 `{node_id: value_base}`：

1. 依 YAML 顺序求公式，结果写回组内环境并进入 `derived`。
2. 依 YAML 顺序求约束。
3. 任一依赖缺失 -> `missing_node`，列出缺失符号。
4. 表达式错误（除零等）-> `error`。
5. 约束为假 -> `discrepancy`。

不同币种、不同口径、不同期间永不合并。没有分组时仍为每条关系产出一条 `missing_node`，保证报告可见。

## 规则层

`soul/soul.yaml` 每条规则：

```yaml
- id: S001
  title: 受限资金未扣减
  market: [A_SHARE, HKEX]
  when:
    nodes_present: [cash_and_equivalents]
    nodes_missing: [restricted_cash]
    text_mentions_any: [受限, 已抵押, 质押, 冻结]
  do:
    action: flag
    severity: high
    message: ...
```

条件语义（全部 AND）：

- `market`：文档市场属于列表。
- `nodes_present`：列出的节点都有非空值。
- `nodes_missing`：列出的节点都没有非空值。
- `check_status`：每个 relation 至少有一条结果命中给定状态列表。
- `text_mentions_any`：原文包含任一 token。
- `doc_flags_all` / `doc_flags_any`：文档标记集合。
- `unmapped_at_least`：未映射科目数下限。
- `all_nodes_restated`：所有非空值是否都标记为调整后。
- `nodes_with_scope`：节点的所有值都处于指定口径。
- `any_missing_source`：是否存在缺 page/quote 的值（通常已被 G001 清理，用于防御性检查）。

当前只支持 `action: flag`。新增动作必须先定义可测试的语义，禁止引入“让模型自行判断”的隐式动作。

## 来源闸门

`pipeline._source_guard` 是硬底线：缺 `page` 或 `quote` 的 `NodeValue` 直接移除，并产生 `G001`（critical）。之后勾稽和规则看到的都是“该节点缺失”，从机制上杜绝无依据数值进入结论。

## 评测层

每个夹具对应一个 golden：

```yaml
expected:
  - {node: cash_and_equivalents, value: 1000000000, currency: CNY, period: "2024-12-31", scope: consolidated, page: 42}
  - {node: restricted_cash, value: null}
traps: [S001]
```

指标：

- **抽取准确率**：数值（基准单位）、币种、期间、口径四项全对 / 全部期望条目；期望 null 也计入。
- **幻觉率**：期望 null 但提取到值 / 期望 null 数。
- **溯源率**：带 page+quote 的非空值占比；若 golden 指定页码，页码必须一致。
- **陷阱识别率**：golden traps 中实际触发的规则占比。
- **回归率**：基线通过、当前失败的样本占比。

门禁在 `eval/gate.yaml`。`baseline.json` 记录 `dataset_digest`；夹具或 golden 改动会使其失效，必须显式重建基线。

## 错题归因

`attribution.py` 把差异映射为：

- `mapping_miss` -> 补别名或新节点
- `value_error` -> 单位、列错位、取错科目
- `currency_error` / `period_error` / `scope_error` -> 元数据选择
- `hallucination` -> 来源闸门回归
- `missed_trap` -> 规则条件过窄或缺失
- `ontology_gap` -> 未映射科目（即使样本通过也会记录，作为本体待办）

归因结果写入 `eval/error_log.json`（生成物，不提交）。

## 确定性与可复现

- 输出中的 nodes/checks/findings/unmapped/derived 全部排序。
- 不依赖当前日期、随机数、`set` 迭代序。
- 评测报告按样本名排序；门禁失败项顺序固定。
- 跨进程验证：`PYTHONHASHSEED=1/2/3` 下同一命令输出哈希一致。

## 扩展点

- **新市场**：在 `markets` 与每个节点的 `aliases` 加键；更新测试。
- **新科目/关系**：见 `extend-finonto` skill；关系优先声明化，不要在 checks 里硬编码。
- **LLM 映射**：替换 `mapper.map_rows` 的匹配步骤，但输出仍必须是 `NodeValue`，并强制 page/quote；LLM 不得直接产出最终数值。
- **真实年报**：用 `dump-pdf` 导出页面文本，人工/脚本整理成夹具后再进入评测；不要用真实 PDF 的直接解析结果当 golden。

## 失败模式速查

| 现象 | 根因 |
|---|---|
| 别名冲突 | 两个节点共用同一市场别名 |
| 节点整组缺失 | 单位/期间/口径指令未声明，或行值数与列数不一致 |
| 勾稽 `missing_node` | 依赖科目未提取，或币种/口径分组不同 |
| 规则不触发 | `when` 条件过窄、原文 token 不在文本、`nodes_missing` 语义误用 |
| 幻觉率上升 | 来源闸门被绕过或 golden 期望错误 |
| 基线门禁失败 | 夹具变更导致 digest 失效，或真实回归 |
