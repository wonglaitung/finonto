# FinOnto（财析本体）

> 一句话：**把财报分析里靠人临场判断的部分，变成可版本化、可测试、可回退的资产；剩下的数值计算全部交给确定性代码。**

## 1. 定位

- **是什么**：个人版财报解析、现金流预测与 Spreading 填表工具。输入一份财报 PDF，先由 A 解析成带原文证据的 `parsed.json`，再由 C 生成现金流预测报告，或由 B 填进模板。
- **怎么工作**：人/AI 在环里维护资产（本体、规则、夹具、基线、模板 profile），代码确定性地执行来源校验、单位换算、勾稽、规则、评测和填表。
- **不是什么**：全自动财报解析器、运行时 LLM 抽取平台、知识图谱、Web UI。
- **边界**：所有数据留在本地；不修改 `../financial_analysis` 主项目。
- **模板边界**：ontology 只对接财报科目与通用勾稽，不承载 Spreading 模板的 sheet、行号或单元格；模板是下游消费者。模板 profile 的加载、覆盖检查与填表引擎已实现，并已内置两期 `spreading/profiles/rating_spreading_template_v1.yaml`；广东水处理为首个验证样例，空白候选行暂以 `ignore` 占位，后续按更多财报调优。

## 2. 快速开始

在仓库根目录安装：

```bash
python -m pip install -r requirements-dev.txt
```

### A. 解析财报：PDF → `parsed.json`

在 opencode 里可直接说 `/parse-report <pdf路径>`。等价的低层命令：

```bash
mkdir -p reports/<issuer>_parsed
python -m finonto dump-pdf <pdf> --out reports/<issuer>_parsed/dump.txt
# 人工/AI 按 dump 写 reports/<issuer>_parsed/fixture.txt
python -m finonto check-source reports/<issuer>_parsed/fixture.txt \
  --dump reports/<issuer>_parsed/dump.txt
python -m finonto run reports/<issuer>_parsed/fixture.txt \
  --out reports/<issuer>_parsed/parsed.json
```

`parsed.json` 包含 `raw_rows`、`nodes`、`derived`、`checks`、`findings`、`unmapped`，以及 `periods/scopes/currencies` 覆盖信息。

填表时每个写入单元格会带 `FINONTO SOURCE` 批注，写明来源 page、node/raw label 与 quote，便于人工核验。

### C. 现金流预测：`parsed.json` → `report.md`

```bash
mkdir -p reports
cp .opencode/skills/analyze-cash-flow/assumptions.example.json reports/assumptions.json
python -m finonto forecast-report reports/<issuer>_parsed/parsed.json \
  --assumptions reports/assumptions.json \
  --out reports/<issuer>_forecast
```

也可用技能 `/forecast-report`。预测只消费 `parsed.json` 与显式假设，不重新解析 PDF、不读取模板。若 A 保存了 `check-source --json` 输出，可加 `--source-check <json>`。

### B. 填写模板：`parsed.json` + profile → `filled.xlsx`

```bash
python scripts/repair_spreadsheet_template.py <blank.xlsx> \
  --repair spreading/template_repairs/rating_spreading_template_v2.yaml \
  --out <repaired.xlsx>
python -m finonto fill-template reports/<issuer>_parsed/parsed.json \
  --profile spreading/profiles/<template>.yaml --check --json
python -m finonto fill-template reports/<issuer>_parsed/parsed.json \
  --profile spreading/profiles/<template>.yaml \
  --template <repaired.xlsx> \
  --out reports/<issuer>_spread/filled.xlsx
python scripts/verify_spreadsheet.py reports/<issuer>_spread/filled.xlsx \
  --template <repaired.xlsx> --auto-check --json
```

`repair_spreadsheet_template.py` 只清理空白模板中的旧外部链接、`#REF!`、未使用的第三期和比率列公式；填表与验证必须使用同一份修复版模板，不能改已填写工作簿来消灭检查行。

批量审计真实夹具（只对覆盖预检通过的夹具填表验证）：

```bash
python scripts/audit_real_fixtures.py \
  --template reports/audit/rating_spreading_template_v2.xlsx \
  --out reports/audit/summary.json
```

也可用技能 `/fill-template`。B 先做覆盖预检，缺字段时停下回到 A 补覆盖，不用模板旧值或猜数。

旧入口 `finonto report` / `/new-report` / `analyze-new-report` 暂时保留用于既有 PDF→现金流流程；新主流程使用 A/C/B。技能与命令**不是热加载**，改完 `.opencode/` 要重启 opencode。

## 3. 运行时链路

```mermaid
flowchart TD
    PDF["年报 / 季报 PDF"] --> DUMP["A: dump-pdf + 抄录夹具"]
    DUMP --> CHECK["check-source<br/>逐行核对原文"]
    CHECK -- 失败 --> DUMP
    CHECK -- 通过 --> RUN["A: run"]
    ONT["ontology/credit_core.yaml"] --> MAP["mapper + checks + rules"]
    RLS["rules/rules.yaml"] --> MAP
    RUN --> MAP
    MAP --> REPORT["Report / parsed.json<br/>raw_rows + nodes + checks + findings"]
    REPORT --> FORECAST["C: forecast-report<br/>+ 显式假设"]
    FORECAST --> MD["report.md"]
    PROFILE["template profile"] --> PREFLIGHT["B: coverage_preflight"]
    REPORT --> PREFLIGHT
    PREFLIGHT --> FILL["B: fill-template<br/>+ 空模板.xlsx"]
    FILL --> XLSX["filled.xlsx"]
```

数字一旦进入夹具，后面全是确定性代码：`RawRow` → 别名映射 → G001 来源闸门 → 按 `(period, scope, currency)` 勾稽与规则 → `Report` / `parsed.json`。之后分别流向 C 预测和 B 填表。

模板填表的 profile 只引用标准 `node_id`、派生值、公式或 `raw_rows` 中的自定义 label；模板 sheet/行号/单元格不进入 ontology。

## 4. 客户旅程与判断权

技能 = **AI-in-the-loop 的 SOP**，不是自动执行器。人工断点以 `question` 工具的选择题提出，证据贴在问题里；AI 只在用户明确选择后继续。

### A. 解析财报：`/parse-report <pdf>` → `parse-financial-report`

```mermaid
flowchart TD
    A0["用户提供 PDF"] --> A1["AI：dump-pdf、定位报表、起草夹具"]
    A1 --> G1{"人确认覆盖<br/>present / missing / unmapped"}
    G1 -- 补行 --> A1
    G1 -- 确认 --> C1["代码：check-source 逐行核原文"]
    C1 -- 失败 --> A1
    C1 -- 通过 --> C2["代码：run → parsed.json"]
    C2 --> A2["AI：findings 初判<br/>抽取问题 / 发行人披露"]
    A2 --> G2{"人确认分类与处理"}
    G2 -- 抽取问题 --> A1
    G2 -- 发行人问题 --> R["保留 finding，写覆盖说明"]
    G2 -- 通用 ontology 缺口 --> G3{"人确认是否 /change"}
    G3 -- 是 --> FIX["走 extend-finonto"]
    G3 -- 否 --> R

    classDef ai fill:#153a6b,stroke:#5b9bd5,color:#ffffff;
    classDef human fill:#5a3d0a,stroke:#d69e2e,color:#ffffff;
    classDef code fill:#14452f,stroke:#38a169,color:#ffffff;
    class A1,A2 ai;
    class G1,G2,G3 human;
    class C1,C2,FIX code;
```

- **AI 判断**：哪些页是利润表/资产负债表/现金流表、抄哪些行、归哪个别名、finding 初判。
- **人判断**：三表字段是否抄全、期间/口径、finding 是修夹具还是保留、通用 ontology 缺口是否走 `/change`。
- **不在这里做**：增长假设、预测、模板行号。

### C. 现金流预测：`/forecast-report` → `analyze-cash-flow`

```mermaid
flowchart TD
    P["parsed.json"] --> G1{"人确认假设<br/>Gate 1"}
    G1 -- 修改 --> A["AI/用户给新假设"]
    A --> G1
    G1 -- 确认 --> C1["代码：forecast-report<br/>情景 / 敏感性 / report.md"]
    C1 --> A1["AI：findings 初判"]
    A1 --> G2{"人确认分类"}
    G2 -- 抽取问题 --> BACK["回 parse-financial-report"]
    G2 -- 发行人问题 --> OUT["保留并解释 / 交付报告"]

    classDef ai fill:#153a6b,stroke:#5b9bd5,color:#ffffff;
    classDef human fill:#5a3d0a,stroke:#d69e2e,color:#ffffff;
    classDef code fill:#14452f,stroke:#38a169,color:#ffffff;
    class A1,A ai;
    class G1,G2 human;
    class C1,BACK code;
```

- 预测只读 `parsed.json`，不重新解析 PDF，不读取模板，不改 ontology。
- 假设由用户显式确认；报告只做算术，不替用户做预测假设。

### B. 填模板：`/fill-template` → `fill-spreading-template`

```mermaid
flowchart TD
    P["parsed.json"] --> G1{"人确认 profile<br/>template/version/value_scale/cells"}
    PR["template profile"] --> G1
    G1 -- 确认 --> C1["代码：coverage_preflight --check"]
    C1 -- 失败 --> G2{"人决定<br/>回 A / 改 profile / 取消"}
    G2 -- 回 A --> A["parse-financial-report"]
    G2 -- 改 profile --> G1
    C1 -- 通过 --> C2["代码：fill-template<br/>node/raw_label/formula/constant"]
    C2 --> OUT["filled.xlsx + filled cells"]
    OUT --> G3{"人检查模板公式/checking 行"}
    G3 -- 数据问题 --> G2
    G3 -- 通过 --> DONE["交付填表结果"]

    classDef ai fill:#153a6b,stroke:#5b9bd5,color:#ffffff;
    classDef human fill:#5a3d0a,stroke:#d69e2e,color:#ffffff;
    classDef code fill:#14452f,stroke:#38a169,color:#ffffff;
    class A ai;
    class G1,G2,G3 human;
    class C1,C2,DONE code;
```

- **AI 判断**：profile 映射草稿、失败归因、缺字段建议。
- **人判断**：模板/profile 是否配对、缺失字段怎么处理、公式校验失败是模板映射还是数据问题。
- **不在这里做**：解析 PDF、修改 ontology、用旧模板值补缺。

### D. 错题回流：`/change <描述>` → `extend-finonto`

```mermaid
flowchart TD
    B0["报告暴露通用缺口"] --> A1["AI：初判改哪层<br/>别名/节点/关系/规则"]
    A1 --> H1{"人定层<br/>改错层会污染系统"}
    H1 -- 修正 --> A1
    H1 -- 确认 --> A2["AI：最小编辑 YAML + 测试草稿"]
    A2 --> H2{"人确认语义与负例"}
    H2 -- 驳回 --> A1
    H2 -- 通过 --> C1["代码：verify.py --determinism"]
    C1 -- 失败 --> A2
    C1 -- 通过 --> A3["/review：reviewer 只读证伪"]
    A3 --> H3{"人判 ready / blocked"}
    H3 -- blocked --> A1
    H3 -- ready --> H4{"夹具变了吗？人确认基线"}
    H4 -- 否 --> OUT["可提交"]
    H4 -- 是 --> C2["代码：eval --write-baseline → verify"]

    classDef ai fill:#153a6b,stroke:#5b9bd5,color:#ffffff;
    classDef human fill:#5a3d0a,stroke:#d69e2e,color:#ffffff;
    classDef code fill:#14452f,stroke:#38a169,color:#ffffff;
    class A1,A2,A3 ai;
    class H1,H2,H3,H4 human;
    class C1,C2 code;
```

### E. 验证与提交：`/check`、`/eval`、`/baseline`

```mermaid
flowchart LR
    X["/check"] --> XC["代码：verify.py"]
    Y["/eval"] --> YA["AI：evaluator 归因"]
    Z["/baseline"] --> ZH{"人确认数据集变更"}
    XC --> XA["AI：报失败位置与原因"]
    XA --> H["人决定修 / 驳回"]
    YA --> H
    ZH -- 确认 --> ZC["代码：写基线并复验"]
    ZH -- 否认 --> STOP["停止"]

    classDef ai fill:#153a6b,stroke:#5b9bd5,color:#ffffff;
    classDef human fill:#5a3d0a,stroke:#d69e2e,color:#ffffff;
    classDef code fill:#14452f,stroke:#38a169,color:#ffffff;
    class XA,YA ai;
    class ZH,H,STOP human;
    class XC,ZC code;
```

### 判断权分层

| 判断权 | 负责什么 |
|---|---|
| AI | 抄哪行、归哪个别名、profile/规则/测试草稿、失败初判、证伪审查 |
| 人 | 假设、完整性、模板映射、语义正确性、是不是真陷阱、重建基线、提交 |
| 代码 | 来源校验、单位换算、勾稽、规则触发、覆盖预检、填表、评测门禁、确定性 |

原则：**AI 的判断是否决；凡涉及共享资产、基线、提交，必须人拍板。**

## 5. 报告与规则发现

`report.md` 由 C 从 `parsed.json` 生成，包含：来源与口径、历史底座、用户假设、3 年基准情景、可选多情景与敏感性矩阵、规则发现、**分析师复核清单**、边界说明。

规则提示语统一三层：**观察到什么 → 可能是哪类误报 → 人工该查什么**。例如 `S003`：

> 短期刚性债务公式缺少一年内到期非流动负债或流动租赁负债，且原文提及租赁负债/一年内到期。先核对金额是否被误抄成现金流量表科目；再查流动负债与附注是否单列该项。确实未披露则保留为口径风险。

判断原则：

- 抄错列、取了汇总页、汇率重复计入、别名没覆盖 → **回 A 修夹具/别名/代码**。
- 报表确实缺项或口径不同 → **保留发现**，作为发行人风险，不要改 golden 让它消失。

## 6. 资产层

| 层 | 回答什么 | 当前内容 | 怎么改 |
|---|---|---|---|
| [ontology/credit_core.yaml](ontology/credit_core.yaml) | 财报科目是什么、和谁有什么关系 | 266 个节点、A/H 双市场别名 + 英文通用别名、21 条公式/约束 | 补别名/节点/关系；同市场别名冲突在加载时硬失败 |
| [rules/rules.yaml](rules/rules.yaml) | 该查什么陷阱 | v0.7，S001~S020，条件 → 动作；提示语含观察、误报原因、人工核查动作 | 升版本、补规则、配负例 |
| [fixtures/](fixtures/) + [eval/](eval/) | 怎么算对 | 9 份合成夹具 + 48 份[真实年报夹具](fixtures/real/)，已验收完整夹具自动做模板填表回归（模板空白件在 `fixtures/spreading/`）；golden + [baseline](eval/baseline.json) + [gate](eval/gate.yaml) | 加夹具/golden，显式重建基线 |
| 模板分类本体 | `spreading/template_taxonomy/*.yaml` 定义小计段/行/custom row 可承接的 node 与 note 要求，profile 载入时硬校验；AI 起草内容须人工确认 | `spreading/template_taxonomy/rating_spreading_template_v1.yaml` | 先更新 taxonomy 与负例，再改 profile |
| 模板语义规则/对账 | 标准行不得承载非同类节点；对账/跨表/来源完整性由 `*.reconciliation.yaml` 校验；不进财报 `rules/rules.yaml` | `spreading/template_rules/rating_spreading_template_v1.yaml`、`*.reconciliation.yaml` | 新增错列/对账样例必须补规则与负例 |
| 模板 profile YAML | 模板单元格怎么消费标准值 | `finonto/spreading.py` 支持 `node`/`raw_label`/`formula`/`constant`/`ignore`、`value_scale`、`variables`、符号变换、重名限定、可选单元格和覆盖预检；已内置 `spreading/profiles/rating_spreading_template_v1.yaml` | 按模板版本维护、跨公司复用；不改 ontology |

真实夹具的原文证据行已提交在 [fixtures/real/evidence/](fixtures/real/evidence/)，`verify.py` 在全新机器上也会跑 `source-check`，不是 skip。

**报表与模板解耦**：ontology 不记录任何 Spreading 模板的 sheet、行号、单元格或公司自定义行；模板只是消费标准 `node_id` 的下游。模板 profile 的加载、覆盖检查和通用填表引擎（`finonto/spreading.py`）已实现，仓库已内置两期 `spreading/profiles/rating_spreading_template_v1.yaml`（广东水处理是首个验证样例，空白候选行暂以 `ignore` 占位，后续按更多财报调优）。profile 按模板/版本维护、跨公司复用，发行人差异留在 `parsed.json` 与必要覆盖项。

## 7. 门禁与基线

只有改动代码、本体、规则或夹具时才需要：

```bash
python scripts/verify.py --determinism
```

它跑 ruff、format、mypy、pytest（含所有已验收完整夹具的填表回归：BS/PL/CF 全 0/0、公式问题 0、公式覆盖 diff 0）、主评测、`source-check` 和跨进程确定性。夹具或 golden 改动会让 `dataset_digest` 失效，必须用 `python -m finonto eval --write-baseline` 显式重建，不得手改 `eval/baseline.json`。提交前可跑 `/review` 让只读 reviewer 证伪改动。

[eval/gate.yaml](eval/gate.yaml) 默认门禁见 [evaluation.py: _gate_failures](finonto/evaluation.py#L339)。

## 8. 示例与命令入口

已入库的完整示例（含 PDF 原文链接、夹具、证据、假设、报告与分析）：

- [腾讯 2026Q3 现金流报告](examples/cash-flow/tencent-2026q3/report.md) · [分析师解读](examples/cash-flow/tencent-2026q3/analysis.md)
- [阿里巴巴 2026 年 9 月季度现金流报告](examples/cash-flow/alibaba-2026q3/report.md) · [分析师解读](examples/cash-flow/alibaba-2026q3/analysis.md)

| 入口 | 作用 |
|---|---|
| [parse-financial-report](.opencode/skills/parse-financial-report/SKILL.md) | A：用 ontology 解析财报，产出带证据的 `parsed.json`；不碰模板、不做预测 |
| [analyze-cash-flow](.opencode/skills/analyze-cash-flow/SKILL.md) | C：消费 `parsed.json` + 显式假设生成现金流预测报告；不重新解析 PDF、不碰模板 |
| [fill-spreading-template](.opencode/skills/fill-spreading-template/SKILL.md) | B：消费 `parsed.json` + 模板 profile 填 Spreading，做覆盖预检；不解析 PDF、不改 ontology |
| [analyze-new-report](.opencode/skills/analyze-new-report/SKILL.md) | 旧现金流预测流程：PDF + 显式假设 → 现金流报告（保留） |
| [extend-finonto](.opencode/skills/extend-finonto/SKILL.md) | 仅当报告暴露通用本体缺口时，最小改动补别名/节点/规则并加测试 |
| [verify-spreading-template](.opencode/skills/verify-spreading-template/SKILL.md) | 独立验证 filled Spreading 模板的公式、checking 行和公式保留；只读不改文件 |
| [verify-finonto](.opencode/skills/verify-finonto/SKILL.md) | 仅改共享资产时跑的全量门禁；单份解析由 `check-source` 自验 |
| [AGENTS.md](AGENTS.md) | AI 必须遵守的项目规则、不变量与变更清单 |
| [.opencode/commands/](.opencode/commands/) | `/check`、`/eval`、`/baseline`、`/change`、`/parse-report`、`/forecast-report`、`/fill-template`、`/verify-template`、`/new-report`、`/review` |
| [finonto/transcription.py](finonto/transcription.py) | 独立校验：夹具每行科目名和数值必须在指定页原文中找到 |

低层命令按需使用：

```bash
python -m finonto candidates <pdf> --out reports/candidates --spec <spec.json>
python -m finonto forecast-input fixtures/real/byd_2025.txt --json
python -m finonto project fixtures/real/byd_2025.txt \
  --growth 0.05 --capex-ratio 0.1 --debt-repayment 1000000000 --years 3 --json
# 多情景：--scenarios <json文件>；敏感性矩阵：--sensitivity-growth 0.03 0.05 --sensitivity-capex 0.08 0.1
```

## 9. 闭环与边界

新报告出现没见过的科目名 → 补本体别名或节点；出现新陷阱或误触发 → 规则库升版本、补规则并配负例；报告本身可选晋升为夹具，进评测集；跑门禁防止老样本退化。是**人/AI 在改资产，不是系统自己学会**。详见 [docs/ARCHITECTURE.md「闭环迭代」](docs/ARCHITECTURE.md)。

「准」的边界：

- **会越来越准**：见过的科目名、版式和口径陷阱，靠补资产与测试积累。
- **不会自动变准**：扫描件、字体损坏、全新行业版式、新会计准则仍需人/AI 介入。
- golden 也是人/AI 写的，标错也会「通过」；所以靠 `check-source` + 勾稽/规则独立复核，不只看分数。

硬边界：数字必须有页码和原文；运行时不接 LLM 自动映射；不做汇率换算；输出全部排序，不依赖当前日期、随机数或 `set` 迭代序。

主项目 `financial_analysis` 已有确定性提取、LLM 补齐、工作底稿与检索评测。FinOnto 只验证它尚未闭环的四块：声明式本体关系、规则库版本化与错题回流、抽取级评测、受限资金/短期刚性债务/现金流桥接口径。验证通过后再反哺主项目；本仓库保持独立。
