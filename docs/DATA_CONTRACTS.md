# 数据与配置契约 — FinOnto

> 目标：让 agent 不必读源码就能正确构造输入、配置与生成物。本文只描述字段与校验，不重复架构说明。

## 契约清单

| 文件/接口 | 方向 | 负责模块 | 说明 |
| :--- | :--- | :--- | :--- |
| `ontology/credit_core.yaml` | 输入 | `finonto/ontology.py` | 概念、别名、公式/约束；加载时校验节点与别名唯一 |
| `rules/rules.yaml` | 输入 | `finonto/rules.py` | 规则条件与 flag 提示语；只支持 `do.action: flag` |
| `fixtures/**/*.txt` | 输入 | `finonto/document.py` | 带 `@page`/原文行的文本夹具；每行一个数或 `\|` 分隔的多期数 |
| `fixtures/**/*.golden.yaml` | 期望 | `finonto/evaluation.py` | 节点期望值、口径、页码与必须触发的规则 |
| 假设 JSON（如 `.opencode/skills/analyze-cash-flow/assumptions.example.json`） | 输入 | `finonto/projection.py` | 显式情景参数；代码不替用户生成假设 |
| `--spec` JSON | 输入 | `finonto/cli.py`、`finonto/candidate.py` | PDF 候选抽取时的 `currency`/`unit`/`market`/`period` 覆盖 |
| `eval/gate.yaml` | 输入 | `finonto/evaluation.py` | 评测阈值 |
| 模板 profile YAML（如 `spreading/profiles/*.yaml`） | 输入 | `finonto/spreading.py` | 模板特有 cell 映射与必需字段；不改 ontology |
| `eval/baseline.json` | 生成物 | `finonto/evaluation.py` | 门禁参照；只能由 `eval --write-baseline` 重建 |
| `Report.to_dict()` / `forecast-input --json` | 生成物 | `finonto/models.py`、`finonto/forecast.py` | 报告与历史底座的结构化输出 |
| `python -m finonto project --json` | 生成物 | `finonto/projection.py` | 情景表行；字段随可选参数变化 |

> 模板填表不在当前 ontology 契约内：Spreading 模板的 sheet、行号、单元格和公司自定义行属于下游 template profile，不反向修改 `ontology/credit_core.yaml`。模板 profile 的加载、覆盖检查与填表引擎已实现，仓库已内置两期评级公司 Spreading 模板 profile（`spreading/profiles/rating_spreading_template_v1.yaml`，广东水处理为首个验证样例）。profile 按模板/版本维护、跨公司复用，发行人差异留在 `parsed.json` 与必要覆盖项。

## 字段定义

### `ontology/credit_core.yaml`

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `version` | string | 本体版本，写入 `Report.ontology_version` |
| `domain` | string | 领域标识，当前为 `liquidity_and_cash_quality` |
| `markets` | string[] | 市场枚举；新增市场时每个节点都要有对应别名键 |
| `required_attributes` | string[] | 数值必须具备的属性：`value`/`unit`/`currency`/`period`/`scope`/`source_page`/`quote` |
| `nodes[]` | object[] | 本体节点 |
| `nodes[].id` | string | 稳定标识，唯一；表达式只能引用已存在 id |
| `nodes[].name_zh` | string | 中文显示名 |
| `nodes[].statement` | string | `BS` / `IS` / `CF` |
| `nodes[].aliases` | object | 键为市场名或 `common`；值为别名数组 |
| `relations[]` | object[] | 公式或约束，按 YAML 顺序求值 |
| `relations[].kind` | string | `formula` 或 `constraint` |
| `relations[].expr` | string | 受限表达式：数值、节点名、`+ - * /`、比较、`and/or/not`；禁函数/属性/下标 |
| `relations[].result_node` | string | 仅 `formula` 必填；派生节点不得与本体节点重名 |
| `relations[].severity` | string | 仅 `constraint` 使用，如 `high` |

### `rules/rules.yaml`

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `version` | string | 规则库版本，写入 `Report.rules_version` |
| `updated` | string | 更新日期；由人维护，不由运行时生成 |
| `rules[]` | object[] | 规则列表 |
| `rules[].id` | string | 唯一 ID，形如 `S001` |
| `rules[].title` | string | 规则标题 |
| `rules[].market` | string[] | 适用市场；空或缺失表示不限定 |
| `rules[].when` | object | 全部条件 AND |
| `rules[].do.action` | string | 只允许 `flag` |
| `rules[].do.severity` | string | `critical`/`high`/`medium`/`low`/`info` |
| `rules[].do.message` | string | 必须含：观察到什么、可能是哪类误报、人工该查什么 |

`when` 可用键：`nodes_present`、`nodes_missing`、`check_status`、`text_mentions_any`、`doc_flags_all`、`doc_flags_any`、`unmapped_at_least`、`all_nodes_restated`、`nodes_with_scope`、`any_missing_source`、`market`。

### 文本夹具（`fixtures/**/*.txt`）

指令：

| 指令 | 作用 |
| :--- | :--- |
| `@market A_SHARE\|HKEX` | 选择别名空间 |
| `@page N` | 页码（1 基），写入 `source_page` |
| `@unit 千元\|百万元\|亿元\|'000\|1000` | 换算到基准单位的乘数 |
| `@currency CNY\|HKD\|USD` | 币种 |
| `@period YYYY-MM-DD` | 单期 |
| `@columns p1 p2` | 多期并列；每行值数必须等于期数 |
| `@scope consolidated\|parent` | 合并/母公司口径 |
| `@restated` | 该块为调整后口径 |
| `@flag <name>` | 显式文档标记 |
| `@strip_source` | 清空 quote，用于验证 `G001` |
| `@section <name>` | 分组上下文，写入 `RawRow.section`；用于同名科目的 section-specific aliases 消歧（如 current/non-current liabilities、equity） |

数据行格式：`科目名 | 数值1 | 数值2 ...`。`quote` 默认是整行原文；`raw_value × unit = value_base`。自动标记：`restatement`、`cross_page`、`multi_period`、`unit_switch`、`scope_mix`、`ocr_noise`。

### Golden（`*.golden.yaml`）

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `name` | string | 样本名，与夹具文件名对应 |
| `market` | string | 样本市场 |
| `expected[]` | object[] | 期望条目；`null` 也计入准确率 |
| `expected[].node` | string | 节点 id |
| `expected[].value` | number\|null | 基准单位数值或期望缺失 |
| `expected[].currency` | string | 期望币种 |
| `expected[].period` | string | 期望期间 |
| `expected[].scope` | string | `consolidated` / `parent` |
| `expected[].page` | int | 指定时必须与提取值页码一致 |
| `traps` | string[] | **必须触发**的规则 ID；不是所有实际触发的规则 |

### 假设 JSON

| 字段 | 类型 | 必填 | 说明 |
| :--- | :--- | :--- | :--- |
| `growth` | number | 是 | `> -1` |
| `capex_ratio` | number | 是 | `>= 0` |
| `debt_repayment` | number | 是 | `>= 0`，基准单位 |
| `years` | int | 是 | `>= 1` |
| `gross_margin` `ar_days` `inventory_days` `ap_days` | number | 否 | 四项必须同时给出或同时缺省；`gross_margin` 在 `[0,1]` |
| `interest_rate` | number | 否 | `>= 0` |
| `opening_debt` `min_cash` `revolver_capacity` | number | 否 | 基准单位，`>= 0` |
| `scenarios` | object | 否 | 名称 → 覆盖上述必填参数 |
| `sensitivity` | object | 否 | 参数名 → 取值数组 |

### `eval/gate.yaml`

| 字段 | 当前值 | 含义 |
| :--- | :--- | :--- |
| `min_extraction_accuracy` | `0.92` | 抽取准确率下限 |
| `max_hallucination_rate` | `0.0` | 幻觉率上限 |
| `min_traceability` | `0.95` | 溯源率下限 |
| `min_trap_recall` | `0.85` | 陷阱识别率下限 |
| `max_regression_rate` | `0.02` | 回归率上限 |

### `eval/baseline.json`

| 字段 | 说明 |
| :--- | :--- |
| `meta.dataset_digest` | `fixtures/**/*.txt` + `*.golden.yaml` 的递归摘要（排除 `evidence/`）；改动后失效 |
| `meta.ontology_version` / `meta.rules_version` | 生成时的资产版本；与当前不一致时门禁失败 |
| `meta.sample_count` | 样本数；当前 9 份合成 + 48 份真实 = 57 |
| `metrics` | 五项指标与计数 |
| `samples.<name>.passed` | 样本是否通过 |
| `samples.<name>.extraction_accuracy` | 样本抽取准确率 |

### 模板 profile YAML

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `template_id` / `version` | string | 模板标识与版本 |
| `period_columns` | object | 期间 → sheet → 列字母；模板布局信息，只属于 profile |
| `required_nodes` | string[] | 填表前必须存在的 ontology `node_id` |
| `required_raw_labels` | object[] | 模板自定义 raw label 要求；可带 `period`/`scope`/`currency`/`page`/`occurrence` |
| `value_scale` | number | 写入模板时的数值缩放；默认 `1.0`，例如 HK$'000 模板对 HKD 基准值用 `0.001` |
| `variables` | object | 模板公式局部变量：`kind` 为 `node`/`raw_label`，支持 `source`/`page`/`occurrence`/`transform`/`optional` |
| `cells[]` | object[] | `sheet`/`cell`/`kind`；`kind` 为 `node`/`formula`/`raw_label`/`constant`/`ignore` |
| `cells[].source` | string | `node` 的 node_id 或 `raw_label` 的原始 label |
| `cells[].expr` | string | `formula` 表达式；符号可引用 ontology node 或 `variables` 中的变量，按同期间/口径/币种求值 |
| `cells[].page` / `occurrence` | integer | `raw_label` 消歧限定：页码与同页同名行序号（1 基） |
| `cells[].transform` | string | 数值变换：`none`/`negate`/`abs`/`positive`/`negative`/`negative_abs`，默认 `none` |
| `cells[].optional` | boolean | 可选单元格；缺失时跳过写入且覆盖预检不报缺 |

`coverage_preflight(parsed, profile)` 返回 `missing_nodes` / `missing_raw_labels` / `missing_cells` 和 `ok`；`fill_template()` 在覆盖失败时直接拒绝填表，缺字段不猜数。profile 标识的是模板和模板版本，不是某家公司。标准财报科目必须通过 `kind: node` 消费 ontology（多语言由 aliases 归一化）；`raw_label` 仅用于模板自定义行或模板特有聚合，禁止用它绕过 ontology 缺口。

### `Report.to_dict()` / `Report.from_dict()`

| 字段 | 说明 |
| :--- | :--- |
| `source` / `market` | 来源与市场 |
| `ontology_version` / `rules_version` | 资产版本 |
| `flags` | 文档标记，排序后输出 |
| `raw_rows` | 夹具原始行：`label`/`raw_values`/`periods`/`unit`/`currency`/`scope`/`restated`/`page`/`quote`/`line_no`/`section`，按页/行号排序 |
| `nodes` | `node_id -> NodeValue[]`；每个值含 `value`/`raw_value`/`unit`/`currency`/`period`/`scope`/`page`/`quote`/`restated`/`market` |
| `derived` | 派生值，键形如 `name@period@scope@currency` |
| `checks` | `relation_id`/`kind`/`status`/`value`/`missing`/`detail` 及分组元数据 |
| `findings` | `rule_id`/`title`/`severity`/`message`/`nodes` |
| `unmapped` | `label`/`page`/`quote` |
| `summary` | 节点/值/原始行计数、`periods`/`scopes`/`currencies` 覆盖、finding ID，供 A 覆盖检查与门禁消费 |

`Report.from_dict()` 可把该结构读回用于 `forecast-report`（C）与模板填表（B）；所有列表/字典显式排序；`status` 见「枚举与取值」。

## 枚举与取值

| 名称 | 取值 |
| :--- | :--- |
| 市场 | `A_SHARE`、`HKEX`、`common`（别名键） |
| 口径 | `consolidated`、`parent` |
| 币种 | `CNY`、`HKD`、`USD`（基准单位各自独立，不换算） |
| 报表 | `BS`、`IS`、`CF` |
| 关系类型 | `formula`、`constraint` |
| check 状态 | `computed`（公式成功）、`matched`（约束成立）、`discrepancy`（约束不成立）、`missing_node`、`error` |
| 规则动作 | `flag` |
| finding 严重级 | `critical`、`high`、`medium`、`low`、`info` |

## 默认值与校验规则

- 夹具缺省：`unit=1.0`、`currency=CNY`、`scope=consolidated`、`page=0`、`period=unknown`；但缺 `page` 或 `quote` 的 `NodeValue` 会被 `G001` 丢弃。
- 数值一律用基准单位（元/港币元）；千元、百万元、亿元在解析层换算。
- 同市场别名归一化后唯一；冲突在加载本体时硬失败。
- 公式先于约束求值；派生节点不得与本体节点重名；表达式引用必须存在。
- 公式/约束只在 `(period, scope, currency)` 同组内求值，不跨币种。
- Golden 期望 `null` 计入分母；幻觉率是「期望 null 但提取到值 / 期望 null 数」。
- `traps` 只写必须触发的规则；少写不算失败，多写会失败。
- 基线不可手改：夹具/golden 变更导致 digest 失效时，经人确认再 `eval --write-baseline`。

## 示例

文本夹具：

```text
@market HKEX
@page 24
@unit 1000000
@currency CNY
@period 2026Q3-YTD
@scope consolidated
Net cash flows generated from operating activities | 156,713
```

对应 Golden 片段：

```yaml
name: tencent_3q2026_ytd
market: HKEX
expected:
  - {node: operating_cash_flow, value: 156713000000, currency: CNY, period: "2026Q3-YTD", scope: consolidated, page: 24}
traps: []
```

假设 JSON 最小集：

```json
{
  "growth": 0.05,
  "capex_ratio": 0.1,
  "debt_repayment": 1000000000,
  "years": 3
}
```

## 生成物与忽略项

- 必提交生成物：`eval/baseline.json`（仅显式重建后提交）。
- 不提交：`eval/error_log.json`、`eval/latest.json`、缓存、`.venv`、凭证。
- 个人报告目录（如 `reports/<issuer>_report`）是本地产物；除非用户明确要求晋升，不进入 `fixtures/real/`。
- 校验方式：单份夹具 `python -m finonto check-source <fixture> --dump <dump>`；全量 `python scripts/verify.py --determinism`。
