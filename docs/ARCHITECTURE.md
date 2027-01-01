# FinOnto 架构与不变量

## 0. 主线：把判断变成资产，让代码执行

FinOnto 要验证一句话：**财报分析里容易出错、需要临场判断的部分，应该变成可版本化的资产；数值与勾稽必须交给确定性代码。**

- 目标：一套可迁移的骨架——本体管概念与关系，规则库管陷阱，夹具管事实，评测管防退化。
- 非目标：完整年报解析器、LLM 抽取平台、知识图谱存储、Web UI（属于主项目 `financial_analysis`）。

整份文档沿一条线展开：**先定义资产（第 1 节）→ 再看代码如何执行资产（第 2 节）→ 守住不变量（第 3 节）→ 说明边界与闭环（第 4、5 节）→ 最后是怎么扩展和排错（第 6、7 节）。**

## 1. 资产层

### 1.1 ontology：概念、别名、关系

`ontology/credit_core.yaml` 回答「有哪些科目、叫什么名字、彼此什么关系」。当前 502 个节点、21 条关系，覆盖核心财务科目、现金流桥接、模板所需标准报表行项与银行/保险科目。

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

加载时校验：

- 节点 id 唯一；每个市场都有别名；同一市场内别名归一化后唯一，冲突即硬失败。
- 表达式只允许数值、节点名、`+ - * /`、比较、`and/or/not`；禁止函数调用、属性访问、下标。
- `formula` 必须有 `result_node`；派生节点不得与本体节点重名；引用符号必须存在。
- 公式先于约束求值，约束因此可引用 `usable_cash`、`free_cash_flow` 等派生值。

节点支持 `section_aliases`（如 `current_liabilities` / `non_current_liabilities` / `equity`）与 `statement_aliases`（如 `CF`），用于同名跨分组／跨报表的科目；fixture 通过 `@section` / `@statement` 写入 `RawRow.section` / `RawRow.statement`，mapper 优先用 statement、section 上下文消歧，再回退普通 aliases；`@section-also <sec>`（以无参 `@section-also` 结束）通过 `RawRow.extra_sections` 为同一行附加辅助节点，不覆盖主节点映射，供模板特有聚合重建且避免把同一来源行改道。`ontology.py` 只做配置加载与校验，不持有运行时状态。

**模板不是本体的一部分**：ontology 只面对财报科目名与通用勾稽，不知道任何 Spreading 模板的 sheet、行号、单元格或公司自定义行。模板是标准 `NodeValue`/`Report` 的下游消费者；template profile 的加载、覆盖检查与填表引擎已实现，不反向修改 ontology。

**禁止用 raw_label 绕过 ontology 缺口**：标准财报科目应先成为 ontology 节点，并配齐 A_SHARE/HKEX/common 多语言 aliases，profile 再用 `kind: node` 消费；只有模板自定义行、模板特有拆分/聚合才留在 profile 的 `raw_label`/`formula`。缺节点/别名时回补 ontology，禁止把单份报告的英文/中文措辞写死进 profile 冒充通用映射。

### 1.2 rules：可触发、可核对的规则

`rules/rules.yaml` 回答「该查什么陷阱、命中后报什么」。当前 v0.7，S001~S020。每条提示语须包含：代码观察到什么、可能是哪类误报、人工该查什么；规则只给可核对的线索，不替人下结论。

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

`when` 条件全部 AND：

- `market`：文档市场在列表内。
- `nodes_present` / `nodes_missing`：节点有无非空值。
- `check_status`：某 relation 至少有一条结果命中给定状态。
- `text_mentions_any`：原文包含任一 token。
- `doc_flags_all` / `doc_flags_any`：文档标记集合。
- `unmapped_at_least`：未映射科目数下限。
- `all_nodes_restated`：非空值是否全部标记为调整后。
- `nodes_with_scope`：节点所有值是否都处于指定口径。
- `any_missing_source`：是否存在缺 page/quote 的值（防御性检查）。

只支持 `action: flag`。新增动作必须先定义可测试语义，禁止「让模型自行判断」的隐式动作。

### 1.3 fixtures + golden + baseline：事实与门禁

每个夹具对应一个 golden：

```yaml
expected:
  - {node: cash_and_equivalents, value: 1000000000, currency: CNY, period: "2024-12-31", scope: consolidated, page: 42}
  - {node: restricted_cash, value: null}
traps: [S001]
```

- 数值用基准单位（元/港币元）；期望 `null` 也计入。
- `traps` 只写**必须触发**的规则，不是所有实际触发的规则。
- 当前 9 份合成夹具 + 48 份真实年报夹具（`fixtures/real/`）。
- `baseline.json` 记录 `dataset_digest`；夹具或 golden 改动会使其失效，必须显式 `eval --write-baseline` 重建。

## 2. 运行时：确定性执行资产

### 2.1 模块图

```mermaid
flowchart TD
    SRC[".txt / .pdf"] --> DOC["document.py<br/>RawRow[]"]
    ONT["ontology/credit_core.yaml"] --> MAP["mapper.py<br/>NodeValue[] + unmapped + conflicts"]
    DOC --> MAP
    MAP --> PIPE["pipeline<br/>G001 source guard"]
    PIPE --> CHK["checks.py<br/>公式 / 约束"]
    RULES["rules/rules.yaml"] --> RULE["rules.py<br/>规则路由"]
    PIPE --> RULE
    CHK --> REPORT["Report / parsed.json<br/>raw_rows + nodes + checks + findings"]
    RULE --> REPORT
    REPORT --> EVAL["evaluation.py"]
    REPORT --> ATTR["attribution.py"]
    REPORT --> FC["forecast.py + projection.py + reporting.py<br/>C: forecast-report"]
    FC --> RPT["report.md"]
    PROFILE["template profile"] --> FILL["spreading.py<br/>B: coverage_preflight + fill_template"]
    REPORT --> FILL
    FILL --> XLSX["filled.xlsx"]
```

### 2.2 数据模型

- `RawRow`：解析原样。`raw_values` 与 `periods` 等长；`unit` 是换算到基准单位的乘数；`quote` 是原文行。
- `NodeValue`：`value_base = raw_value × unit`，并保留原始 `unit`、`currency`、`period`、`scope`、`page`、`quote`、`restated`。
- `Report`：`nodes`、`derived`、`checks`、`findings`、`unmapped`、`flags`、`raw_rows`；支持 `to_dict()` / `from_dict()`，序列化全部显式排序。

基准单位：金额折算为各自币种的基准单位（CNY 元、HKD 港币元等），不做汇率换算。

### 2.3 解析层：从文本到 RawRow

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

PDF 适配器用 pdfplumber 逐页 `extract_text()`，正则抓「标签 + 1~6 个数字」的行；页级单位声明优先。`dump-pdf` 对无文本层的扫描页默认用 RapidOCR + PyMuPDF 220 DPI 自动 OCR（`--ocr auto|force|off`），OCR 文本仍用于人工抄录夹具与 `check-source`，不自动产出数值。它是 best-effort，不保证列对齐；**评测只用文本夹具**。

### 2.4 映射与来源闸门

`mapper.py` 用归一化别名把科目名映射到节点；未命中进 `unmapped`（补本体的依据），同节点多值冲突记入 `conflicts`。

`pipeline._source_guard` 是硬底线：缺 `page` 或 `quote` 的 `NodeValue` 直接移除，并产生 `G001`（critical）。之后勾稽和规则看到的都是「该节点缺失」。

### 2.5 勾稽层

按 `(period, scope, currency)` 分组，每组构造 `{node_id: value_base}`：

1. 依 YAML 顺序求公式，结果写回组内环境并进入 `derived`。
2. 依 YAML 顺序求约束。
3. 依赖缺失 → `missing_node`，列出缺失符号。
4. 表达式错误（除零等）→ `error`。
5. 约束为假 → `discrepancy`。

没有分组时仍为每条关系产出一条 `missing_node`，保证报告可见。现有关系覆盖：可用现金、短期刚性债务、现金兑现比、自由现金流、现金桥、现金滚动、货币资金口径差、净利润恒等式、盈利现金方向、FCF 质量、融资依赖、偿债覆盖。

### 2.6 规则层

`rules.py` 把 规则路由到 `Report.findings`。规则只读节点存在性、check 状态、原文标记和文档标记，不读模型输出的自然语言判断。

### 2.7 评测与归因

指标：

- **抽取准确率**：数值、币种、期间、口径四项全对 / 全部期望条目；期望 null 也计入。
- **幻觉率**：期望 null 但提取到值 / 期望 null 数。
- **溯源率**：带 page+quote 的非空值占比；golden 指定页码时必须一致。
- **陷阱识别率**：golden traps 中实际触发的规则占比。
- **回归率**：基线通过、当前失败的样本占比。

`attribution.py` 把差异归因到具体动作：

| 差异 | 动作 |
|---|---|
| `mapping_miss` | 补别名或新节点 |
| `value_error` | 查单位、列错位、取错科目 |
| `currency_error` / `period_error` / `scope_error` | 查元数据选择 |
| `hallucination` | 查来源闸门回归 |
| `missed_trap` | 规则条件过窄或缺失 |
| `ontology_gap` | 未映射科目，作为本体待办 |

归因结果写入 `eval/error_log.json`（生成物，不提交）。

`forecast.py` 从 `Report` 抽取现金流预测所需的最小字段集（期间、口径、币种、CFO、capex、FCF、经营/投资/筹资现金流、净变动、期初期末现金、偿债支付、短期刚性债务等），缺失字段为 `null`。它只提供历史底座，不产生预测假设。`projection.py` 在此基础上按显式参数生成情景表：增速、capex 率、偿债支付、年数，以及可选的毛利率/应收/存货/应付天数、利率、期初债务、最低现金与循环贷额度；还能输出多情景与敏感性矩阵。参数必须由调用方给出，代码不做隐含预测。**`forecast-report`（C）只消费 A 的 `parsed.json` + 显式假设，不重新解析 PDF、不读取模板。**

### 2.8 模板填表：下游 profile

`spreading.py` 是独立下游：`load_template_profile()` 加载模板 profile，`coverage_preflight()` 比较 `parsed.json` 的 `nodes`/`raw_rows` 与 profile 必需字段，`fill_template()` 按 `node`/`raw_label`/`formula`/`constant` 写入 Excel 并应用 `value_scale`。`.adjustments.yaml` sidecar 与 `kind: adjustment` 变量已被硬拒（`load_document` / `load_template_profile` 报错），报告特有的模板 CF 聚合项改为 ontology node + fixture `@section-also <sec>`（附加辅助节点而不改道主节点）+ profile 公式，术语与 `canonical_node` 声明在 `spreading/template_rules/cf_context.yaml`。模板 sheet/行号/单元格只存在于 profile，不在 ontology；公式可引用 ontology node 与 profile 局部 `variables`（引擎保留 raw_label 能力，但当前 profile 为 0 raw_label，全部走 ontology node + `@section-also` + formula），`page`/`occurrence` 消歧重名 raw label，`transform` 处理符号/绝对值/正负拆分，`optional` 跳过缺失的可选单元格；profile 与 reconciliation 用 `current`/`prior` 期间槽（默认 2025-12-31／2024-12-31），新年度财报通过 `--period-map current=2026-12-31 prior=2025-12-31` 显式绑定，填表与校验必须用同一映射；覆盖检查失败时拒绝填表，缺字段不猜数。值为 0 且没有任何来源 node/quote（未披露）的 formula 单元格不写 provenance/TEMPLATE NOTE 批注；真实披露的 0 仍保留批注。非 0 checking 行或失败的 reconciliation 是 stop signal：`ValidationResult.require_balanced()`（经 `verify_spreadsheet.py --require-ok`）抛出 `SpreadsheetBalanceError` 并列出确切失败 cell／reconciliation，禁止由不平的 fill 出确认稿。本地报告（`reports/`，gitignore）由宣告式 `spreading/template_rules/local_reports.yaml` + `tests/test_local_reports.py` 纳入 `verify.py --determinism` 门禁：从 tracked 资产按 `value_scale`／`period_map` 派生 profile 与 reconciliation（不依赖易过期的本地 variant 副本），已平报告强制 `require_balanced`，未解决的本地 convention 差异以 `pending` 锁定确切失败集合以防新增退化，新 clone 无本地夹具时 skip。填表引擎不重新解析 PDF，也不修改 ontology。当前内置两期 `spreading/profiles/rating_spreading_template_v1.yaml`（广东水处理为首个验证样例；空白输入行为 `ignore` 占位，待更多财报调优）。空白模板中的旧外部链接、`#REF!` 与未使用的第三期/比率列公式由 `spreading/template_repairs/rating_spreading_template_v2.yaml` 声明式修复；`scripts/repair_spreadsheet_template.py` 在填表前生成修复版模板，填表与 `verify_spreadsheet.py` 必须用同一份修复版模板。仓库 `fixtures/spreading/rating_spreading_template_v1_blank.xlsx` 作为空白模板回归夹具；pytest 会对所有已验收完整夹具自动执行修复→填表→独立验证，断言 checking 行全 0、公式问题 0、公式 diff 0。模板分类本体在 `spreading/template_taxonomy/rating_spreading_template_v1.yaml`，定义小计段、行（`standard` / `custom` / `aggregate`）、允许来源与 note 要求；`load_template_profile` 会按 cell 所属 row/section 硬校验来源分类，并拒绝未登记的模板映射。`standard` 行只能引用 ontology node 来源，禁止 raw_label cell/variable；模板特有拆分/聚合必须显式标为 `aggregate` 并写 note，`custom`/`aggregate` 才允许 raw_label。该 taxonomy 是 AI 可起草但须人工复核的配置资产，不是自动真理。分类语义是模板填表的硬约束，与来源闸门、币种隔离同级；模板冻结或缺专用行不能成为错列理由，checking 0/0 不构成语义正确的证明。标准行及所属小计段的语义约束沉淀在 `spreading/template_rules/rating_spreading_template_v1.yaml`，`load_template_profile` 加载时硬校验（如 `right_of_use_assets` 既不得进 `Investments in subsidiaries` 行，也不得进无形资产小计段）；模板数值对账、跨表勾稽与来源完整性/防重复另由 `spreading/template_rules/rating_spreading_template_v1.reconciliation.yaml` 声明并在 `verify_spreadsheet.py --parsed` 中校验。这些是模板映射/对账规则，不是财报陷阱，不能写进 `rules/rules.yaml`。

### 2.9 模板填表：通用对账与待确认

模板填表对账的通用层次（与具体公司无关）：

- **外部总额与内部平衡**：模板算出的报表总额要等于 `parsed` 的财報总额；各小计要等于所属明细合计，BS 要满足资产 = 负债 + 权益。
- **跨表勾稽与 roll-forward**：利润、权益变动、期末现金、保留盈余/储备变动要能互相解释；期初 + 变动 = 期末，不能重复计入同一权益项目。
- **分类/呈现一致**：标准行及所属小计段语义必须一致；同小计内的 custom row/standard row 位置、合并或拆分、流动/非流动分类应有明确 convention。
- **来源完整性与防重复**：重大原始行必须有来源或明确豁免；同一来源不得无说明地用于多个单元格；source completeness、orphan trace、duplicate usage 要可检查。
- **期间/口径/币种/符号/单位一致**：只允许同 `(period, scope, currency)` 内比较；正负号、value_scale、tolerance 必须显式。
- **公式保留与重算**：模板公式、checking 行不得覆盖；formula issues / formula diffs 必须为 0。
- **差异的常见来源**：流动/非流动判断、custom row convention、合并 vs 拆分、权益总额 vs roll-forward、人工参考表公式/注释不一致或笔误。这些是列报/分类问题，不应自动改金额或改模板。
- **人工参考（如 Checking H 栏）**：可以作为对照材料复制到确认副本的同一栏位，`OK` 后可附对应已检查数值；但 H 栏的公式/注释可能是局部或手写的，不能盲目当 ground truth。公式/总和矛盾、金额疑似笔误、分类未确认时必须标 `pending`。
- **待确认呈现**：临时确认稿应集中列出目前做法、为什么这样放、差异与影响、需要用户确认的问题与选项、来源证据；相关 cell 用颜色与中文批注标出，不能把未确认项静默写死。
- **经验回流**：可推广的经验沉淀为 taxonomy/reconciliation/profile 规则和负例测试；具体公司、row、cell、金额、页面的个案细节留在 `reports/` / `fixtures/`，不写进共享文档或 `rules/rules.yaml`。

## 3. 四条不变量

1. **来源闸门**：缺 `page` 或 `quote` 的值必须被丢弃，规则看到的是节点缺失。
2. **币种隔离**：公式/约束只在同一个 `(period, scope, currency)` 分组内求值，绝不跨币种合并。
3. **确定性**：所有输出显式排序；不依赖当前日期、随机数、`set` 迭代序。
4. **别名唯一**：同一市场内一个别名只能指向一个节点，冲突在加载本体时硬失败。

跨进程验证：`PYTHONHASHSEED=1/2/3` 下同一命令输出哈希一致。

## 4. 抄录与运行时边界

评测里的数字由人工或 AI 从 `dump-pdf` 导出的文本中**抄录**成夹具：逐行决定科目、列、单位、期间、口径，写下 `@page` 和原文行。

运行时链路**不接 LLM 自动映射**：

- 名称相近但口径不同（租赁负债流动/非流动、银行借款短期/长期）容易映射到错节点，污染后续公式与规则；
- LLM 可能顺带给出数字，绕过 page/quote 来源闸门；
- 输出不确定，会破坏确定性与基线回归；
- 临时猜测会掩盖别名缺口，正确做法是补 `aliases` 并加测试；
- MVP 要求离线可测，不依赖凭证和网络。

AI 可以在**制作夹具**时辅助把科目名对到本体节点，但结果必须落成 `ontology/credit_core.yaml` 的别名，数值仍然只来自原文。

## 5. 闭环迭代：与纯提示词方案的核心区别

FinOnto 强的地方不是模型更聪明，而是**错题会沉淀成可版本化、可回归的资产**：

1. 新年报出现没见过的科目名 → 补别名或节点；同一市场别名冲突在加载时硬失败。
2. 出现新陷阱或旧规则误触发 → 规则库升版本，补规则/条件，并配负例证明不过度触发。
3. 这份年报本身变成 `fixtures/real/` 的夹具 + golden，进入评测集。
4. 跑 `python scripts/verify.py`：新行为有测试，老样本不能退化；所有 `fixtures/real/*_complete.txt` 会通过 pytest 自动重填修复版模板并断言 BS/PL/CF 全 0/0；夹具变更导致 digest 变化时显式重建基线。

这里的「迭代」是人/AI 在动手改本体和规则，**不是系统自己学会**；但每次改动都留下可追溯的资产与测试，所以本体越用越全、规则越用越准。与一次性提示词相比，资产可以 diff、可以回归、可以回退；换个公司换个说法，不需要重写提示词。

## 6. 扩展点

- **新市场**：在 `markets` 与每个节点的 `aliases` 加键；更新测试。
- **新科目/关系**：见 `extend-finonto` skill；关系优先声明化，不在 `checks.py` 硬编码。
- **新规则**：见 `extend-finonto` skill；必须有命中、不命中、缺依赖的测试。
- **真实年报**：见 `parse-financial-report`（A）→ `analyze-cash-flow`（C）→ 可选 `fill-spreading-template`（B）技能链；导出文本、人工/脚本整理成夹具，不把 PDF 直接解析结果当 golden。
- **Spreading 模板填表（下游；profile 加载、覆盖检查与填表引擎已实现）**：独立模板 profile 把 sheet、行号/代码、期间列和模板自定义聚合映射到标准 `node_id`/公式；模板差异留在 profile，不改 ontology；当前已内置两期 `spreading/profiles/rating_spreading_template_v1.yaml`（广东水处理是首个验证样例），并在 `spreading/template_taxonomy/rating_spreading_template_v1.yaml` 声明模板小计段、行分类与允许来源；profile 按模板版本维护、跨公司复用，空白候选行暂以 `ignore` 占位，后续依据更多财报调优。
- **LLM 映射**：目前未启用；若启用，只替换 `mapper.map_rows` 的匹配步骤，输出仍必须是 `NodeValue` 并强制 page/quote，不得直接产出数值。

## 7. 失败模式速查

| 现象 | 根因 |
|---|---|
| 别名冲突 | 同市场两个节点共用一个别名 |
| 节点整组缺失 | 单位/期间/口径指令未声明，或行值数与列数不一致 |
| 勾稽 `missing_node` | 依赖科目未提取，或期间/口径/币种分组不同 |
| 规则不触发 | `when` 条件过窄、原文 token 不在文本、`nodes_missing` 语义误用 |
| 幻觉率上升 | 来源闸门被绕过，或 golden 期望错误 |
| 现金桥不平但无规则命中 | 净变动口径差异（如是否含汇率影响），需回查金流表列示 |
| 基线门禁失败 | 夹具变更导致 digest 失效，或真实回归 |
