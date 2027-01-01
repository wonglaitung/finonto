# AGENTS.md — FinOnto

FinOnto 是一个独立 MVP，用来验证「财务本体（Ontology）+ 版本化规则库（rules）+ 抽取级评测」能否突破纯提示词财报分析的准确率天花板。它不修改 `../financial_analysis` 主项目。

## 第一原则

- **确定性优先**：解析、单位换算、勾稽、规则匹配、评测全部用代码完成；LLM 只适合做「千变万化的科目名 → 本体节点」的语义映射，且输出必须可校验。
- **无依据不产出**：数值必须带 `source_page` 与 `quote`；缺一即由 `G001` 强制置空，禁止猜数。
- **本体是骨架，规则是动作，夹具是事实，评测是门禁**：改错层会污染整个系统。
- **问题回流**：验证器、评测、人工复核或真实财报暴露的问题，先归因到正确层，再固化为对应可执行资产并补回归测试（ontology node/alias、rules 规则、template profile/公式/映射、fixtures/golden、文档）。不能只改当前输出或口头解决；`rules/rules.yaml` 只接收可由可观察状态触发的财报陷阱/flag，解析、映射、模板布局问题不得硬塞进 rule。
- **规约先于实现**：新规则必须先落地为可执行资产与负例测试，再同步 AGENTS、技能和 CLI；不得只写 AGENTS 或只改当前输出。对账/勾稽规则先写声明式 reconciliation 规格与失败用例，再实现校验，最后接入技能和门禁。
- **分类语义不可妥协**：模板行及所属小计段的经济含义是硬约束；不得因模板冻结、缺专用行或 checking 0/0 把节点塞进错误小节。分类语义与来源闸门、币种隔离同级；错列须固化为 `spreading/template_taxonomy/*.yaml` + `spreading/template_rules/*.yaml` 规则与负例。
- **对账与待确认的一般化**：对账除总格外还要检查行位/小计段、合并或拆分、流动/非流动和权益 roll-forward；人工 Checking 的 H 栏只作复核线索，不能盲目当 ground truth。公式/注释不一致或未确认的分类必须标 `pending`，写明目前做法及原因、差异影响与待确认选项；个案 row/cell/金额留在 reports/fixtures，不写进 AGENTS/技能/共享规则。
- **财报与模板解耦**：ontology 只映射财报科目与通用勾稽，不承载某张 Spreading 模板的 sheet、行号、单元格或公司自定义行；模板是下游消费者。若自动化填表，新增独立模板 profile 映射层，不反向修改 ontology。
- **不做向后兼容**：接口/字段重构时同步更新所有调用点、测试、文档、配置，不保留兼容层和废弃分支。

## 目录

```text
finonto/                 包：document → mapper → checks → rules → pipeline
  cli.py                 唯一入口（python -m finonto）
  document.py            文本夹具/PDF 解析
  ontology.py            本体加载、别名索引、关系校验
  mapper.py              科目名 → 本体节点，记录 unmapped/conflicts
  checks.py              公式与约束求值（按期间×口径×币种分组）
  rules.py               规则加载与条件路由
  pipeline.py            来源闸门 + 编排
  evaluation.py          抽取级指标、基线、门禁
  attribution.py         错题归因与补本体/补规则建议
  spreading.py            模板 profile/taxonomy/rules 加载、覆盖检查与填表引擎
  periods.py              期间槽（current/prior）解析与 --period-map 绑定
  cf_context.py           模板 CF 术语 schema 加载器（cf_context.yaml）
spreading/profiles/      模板 profile 映射与变量
spreading/template_taxonomy/  模板小计段/行（standard/custom/aggregate）分類本體
spreading/template_rules/  模板语义规则、对账/跨表/来源完整性规格与负例；cf_context.yaml（CF 术语 schema）、local_reports.yaml（本地报告 gate）
ontology/credit_core.yaml  502 个节点（核心财务科目、现金流桥接、模板所需标准报表行项、银行/保险科目）、A股/港股别名+英文通用别名、21 条关系
rules/rules.yaml             v0.7 规则库（S001~S020），提示语须给出观察/误报原因/人工核查动作
fixtures/                  文本夹具 + golden 标注
eval/                      baseline.json、gate.yaml、error_log.json（生成物）
tests/                     pytest 回归
docs/ARCHITECTURE.md       架构、数据流、不变量、扩展点
```

## 命令

```bash
python -m pip install -r requirements-dev.txt
python scripts/verify.py --determinism   # 提交前完整门禁
python -m pytest tests/ -q              # 单测
python -m finonto eval --baseline eval/baseline.json
python -m finonto attribute             # 错题归因
python -m finonto eval --write-baseline # 仅在评测集有意变更时重建基线
```

`Makefile` 提供同名快捷方式（`make check` / `make eval` 等），但 `make` 未安装时以 `python scripts/verify.py` 为准。

单例：`python -m pytest tests/test_pipeline.py -k source_guard -q`

## 不可破坏的不变量

1. **来源闸门**：`page` 或 `quote` 缺失的 `NodeValue` 必须被 `G001` 丢弃并使规则看到该节点缺失。
2. **币种隔离**：公式/约束只在同一 `(period, scope, currency)` 分组内求值，绝不跨币种合并。
3. **确定性**：所有输出列表/字典显式排序；禁止依赖 `set` 迭代序、`date.today()`、随机数或 wall clock。
4. **别名唯一**：同一市场内一个别名只能指向一个节点；冲突在加载本体时硬失败。
5. **口径显式**：`scope` 只允许 `consolidated` / `parent`；多期/多口径必须保留 `period` 与 `scope`。
6. **基线只作门禁参照**：不手改 `eval/baseline.json`；夹具改动会使 `dataset_digest` 失效。
7. **测试不联网、不写真实评测目录**：临时文件用 `tmp_path`，基线对比用临时目录。

## 数据流

```text
文档 → RawRow[(label, value, unit, currency, period, scope, page, quote)]
     → NodeValue[base value + 元数据]
     → G001 来源闸门
     → 分组勾稽 (period, scope, currency)
     → 规则路由 (只激活命中条件的规则)
     → Report{nodes, checks, findings, unmapped, flags, raw_rows}
     ├─ to_dict() → parsed.json
     │    ├─ C: forecast-report + 显式假设 → report.md
     │    └─ B: coverage_preflight + fill_template + template profile → filled.xlsx
     └─ eval / attribution
```

细节见 `docs/ARCHITECTURE.md`。模板填表是 `Report`/`parsed.json` 的下游：template profile 的加载、覆盖检查与填表引擎已实现；模板差异不反向影响 ontology。

## 变更流程

- 通用：先读 `docs/ARCHITECTURE.md` 与相关模块，再改；改完跑 `python scripts/verify.py`。
- 新增/修改本体节点、关系、规则、夹具：使用 `.opencode/skills/extend-finonto/SKILL.md` 的工作流。
- 提交前验证与回退定位：使用 `.opencode/skills/verify-finonto/SKILL.md`。
- 解析真实年报为 `parsed.json`：使用 `.opencode/skills/parse-financial-report/SKILL.md`。
- 用 `parsed.json` + template profile 填 Spreading：使用 `.opencode/skills/fill-spreading-template/SKILL.md`。
- 用 `parsed.json` + 显式假设做现金流预测：使用 `.opencode/skills/analyze-cash-flow/SKILL.md`。
- 既有现金流预测报告流程：使用 `.opencode/skills/analyze-new-report/SKILL.md`。
- 错题回流：新报告暴露的别名缺口补本体、新陷阱补 规则并升版本，报告本身变成 `fixtures/real/` 夹具；详见 `docs/ARCHITECTURE.md`「闭环迭代」。
- 可用命令：`/check`、`/eval`、`/baseline`、`/change <描述>`、`/new-report <pdf路径>`、`/parse-report <pdf路径>`、`/forecast-report`、`/fill-template`、`/report-to-template <pdf路径>`、`/verify-template`、`/review`。`/review` 调用只读 `reviewer` agent 在提交前证伪改动，不改代码、不重建基线。技能与命令不是热加载，新增后需重启 opencode。提交前直接跑 `python scripts/verify.py`。

### 必须同时更新的地方

| 改动 | 同步更新 |
|---|---|
| 新增节点/关系 | `ontology/credit_core.yaml`、mapper/checks 测试、README 节点数、必要夹具 |
| 新增规则 | 财报陷阱进 `rules/rules.yaml` 版本/测试/夹具 `traps`；模板错列/分类语义进 `spreading/template_taxonomy/*.yaml` + `spreading/template_rules/*.yaml` + profile 重定向 + 负例测试；template 对账/跨表勾稽/来源完整性进 `*.reconciliation.yaml` + 负例测试 + CLI/技能同步 |
| 新增夹具/期望值 | `<name>.golden.yaml`、`dataset_digest`、基线（经确认） |
| 改指标/阈值 | `evaluation.py`、`eval/gate.yaml`、README、测试 |
| 改报告字段 | `Report.to_dict`、CLI 文本输出、eval/attribution 消费者、文档 |
| 本地报告／确认稿门禁 | `spreading/template_rules/local_reports.yaml`（value_scale／period_map／pending 锁定）、`tests/test_local_reports.py`、`verify_spreadsheet.py --require-ok`／`require_balanced`、`fill-spreading-template` 与 `verify-spreading-template` 技能、README/ARCHITECTURE |

## 测试要求

- 改 `finonto/` 任何代码必须附带回归测试。
- 规则改动至少覆盖：命中、不应命中（防过度触发）、缺失依赖。
- 输入变体至少覆盖：简体/繁体、单位 token、括号负数、缺省值、期间/口径。
- 评测改动必须证明：定向样本修复 + 无新增退化。
- 时间相关逻辑不得依赖当前日期；需要日期时显式传参。
- 提交前：`python scripts/verify.py --determinism` 全绿。

## 代码风格

- Python 3.10，`from __future__ import annotations`，完整类型标注；`mypy strict` 通过。
- `ruff` 负责 lint/format；行宽 100；导入排序。
- 优先小函数、纯函数、显式数据类；避免隐式全局状态。
- 异常不要吞；错误信息带文件/样本/节点上下文。
- 不硬编码凭证；本项目默认不需要 LLM 凭证。

## 常见坑

- **不要把同一个变量复用于不同结构**：例如未映射键与去重键必须用不同变量名；`mypy strict` 会抓这类类型漂移。
- **夹具改了但基线没改**：eval 会以 `dataset_digest` 失败，这是保护，不是 bug。
- **规则条件写太宽**：先加负例；`S001` 仅在“已提取货币资金 + 缺受限资金 + 原文提及受限”时触发。
- **单位与期间**：golden 一律用基准单位（元/港币元），千元/百万元在解析层换算。
- **PDF 适配器是 best-effort**：真实年报文本会换行、串列；评测只认文本夹具，PDF 用于 `--pages` 试跑和制作夹具。扫描页由 `dump-pdf --ocr auto`（默认）用 RapidOCR + PyMuPDF 提取文本，OCR 结果仍需按原文抄录并 `check-source`。
- **跨币种**：HKD 与 CNY 的同名节点不会合并勾稽；不要为了“凑上”而做汇率换算。
- **不要用 profile 的 `raw_label` 绕过 ontology 缺口**：标准财报科目（PPE、投资物业、借款、股本、费用、税项等）必须先落 ontology node，并补 A_SHARE/HKEX/common 简繁体/英文 aliases；profile 对这类行必须用 `kind: node`。只有模板自定义行、模板特有拆分/聚合才用 `raw_label`/`formula`。缺节点/别名时回补 ontology，不得把单份报告的措辞写死进 profile 冒充通用映射。
- **`optional` 不能掩盖标准行缺口**：profile 的 `optional` 只用于报告确实没有的行业特有/可选行；不得为了让 coverage preflight 通过而把未映射的标准报表行设为 `optional`。B 填表后必须用 `verify-spreading-template --require-ok` 独立验证 checking 行归零、reconciliation 全过、公式保留且无公式错误；非 0 checking／reconciliation 是 stop signal，`require_balanced()` 抛 `SpreadsheetBalanceError`，禁止由不平的 fill 出确认稿；coverage 通过 ≠ 模板平。未解决的本地 convention 差异须在 `local_reports.yaml` 以 `pending` 锁定确切失败集合防退化。

## 完成标准

一次改动完成需同时满足：

1. `python scripts/verify.py --determinism` 全绿（ruff、format、mypy、pytest、eval gate、确定性）。
2. 新行为有测试；失败路径有测试。
3. 文档/阈值/基线状态一致。
4. 明确报告：改了哪层、指标变化、基线是否需重生成、是否可提交。

## 提交

- 仅当用户明确要求时提交。
- Conventional Commits；AI 编写/修改的提交标题末尾加 `[AI]`。
- 不提交 `eval/error_log.json`、缓存、`.venv`、凭证。
