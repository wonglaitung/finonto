# FinOnto（财析本体）

> 一句话：**把财报分析里靠人临场判断的部分，变成可版本化、可测试、可回退的资产；剩下的数值计算全部交给确定性代码。**

## 1. 定位

- **是什么**：个人版现金流分析工具。输入一份财报 PDF，输出一份带原文证据、可复核、能与上期对比的现金流报告。
- **怎么工作**：人/AI 在环里维护资产（本体、规则、夹具、基线），代码确定性地执行来源校验、单位换算、勾稽、规则与评测。
- **不是什么**：全自动财报解析器、运行时 LLM 抽取平台、知识图谱、Web UI。
- **边界**：所有数据留在本地；不修改 `../financial_analysis` 主项目。
- **模板边界**：ontology 只对接财报科目与通用勾稽，不承载 Spreading 模板的 sheet、行号或单元格；模板是下游消费者。模板 profile 的加载、覆盖检查与通用填表引擎已实现；广东水处理完整 profile 尚未入库。

## 2. 快速开始

安装：

在仓库根目录运行：

```bash
python -m pip install -r requirements-dev.txt
```

生成报告：

```bash
# 1. 复制假设模板，按你的判断改参数
mkdir -p reports
cp .opencode/skills/analyze-new-report/assumptions.example.json reports/assumptions.json

# 2. 一条命令生成报告
python -m finonto report <pdf> \
  --assumptions reports/assumptions.json \
  --spec ../financial_analysis/specs/<issuer>/<file>.json \
  --out reports/<issuer>_report
```

- `--spec` 可选，提供正确的币种、单位、市场和期间；没有时按报表表头核对默认值。
- 已手工修订的夹具可用 `--fixture <夹具>` 跳过候选抽取。
- 不写 `--out` 时输出到 `reports/<pdf文件名>`。
- 输出目录即一份报告：`report.md`、夹具、golden、dump、evidence 都在里面。
- 参数全部显式；代码只做算术，不替你做预测假设。

在 opencode 里也可以说 `/new-report <pdf路径>`，或「用 analyze-new-report 技能分析这份 PDF」。技能会在 **假设、字段覆盖、finding 分类、是否入库** 四个人工断点停下问人，不会自己推断批准。技能与命令**不是热加载**，改完 `.opencode/` 要重启 opencode。

## 3. 运行时链路

```mermaid
flowchart TD
    PDF["年报 / 季报 PDF"] --> SKILL
    subgraph AI["技能 / AI"]
        SKILL["analyze-new-report<br/>读三张表"] --> GAP{"本体缺口?"}
        GAP -- 是 --> FIX["extend-finonto<br/>补别名/节点/关系 + 测试"]
        FIX --> DRAFT
        GAP -- 否 --> DRAFT["抄录夹具<br/>@page + 原文"]
        DRAFT --> CHECK["check-source<br/>逐行核对原文"]
        CHECK -- 失败 --> DRAFT
    end
    CHECK -- 通过 --> DOC
    subgraph CODE["确定性代码"]
        DOC["document.py<br/>RawRow"] --> MAP["mapper.py<br/>别名映射"]
        MAP --> PIPE["pipeline.py<br/>G001 来源闸门"]
        PIPE --> CALC["checks.py + rules.py<br/>勾稽 / 规则 / Report"]
        CALC --> EVAL["evaluation.py + attribution.py<br/>评测 / 归因"]
        CALC --> FC["forecast.py<br/>历史底座"]
        FC --> PROJ["projection.py + reporting.py<br/>显式参数情景 → 预测报告"]
    end
```

数字一旦进入夹具，后面全是确定性代码：`RawRow` → 别名映射 → G001 来源闸门 → 按 `(period, scope, currency)` 勾稽与规则 → 评测/归因 → 现金流情景表。

## 4. 客户旅程与判断权

技能 = **AI-in-the-loop 的 SOP**，不是自动执行器。三条客户旅程：**新报告分析 → 错题回流改资产 → 验证提交**。`check-source` 通过只证明「抄的行对」，不证明「该抄的抄全了」。人工断点以 `question` 工具的选择题提出，证据贴在问题里；AI 只在用户明确选择后继续。

### A. 新报告分析：`/new-report <pdf>` → `analyze-new-report`

```mermaid
flowchart TD
    A0["用户提供 PDF + 显式假设"] --> G1{"人确认假设<br/>Gate 1"}
    G1 -- 确认 --> A1["AI：dump-pdf、定位三张表、起草夹具"]
    A1 --> G2{"人确认字段覆盖<br/>Gate 2"}
    G2 -- 指出缺失 --> A1
    G2 -- 确认完整 --> C1["代码：check-source 逐行核原文"]
    C1 -- 失败 --> A1
    C1 -- 通过 --> C2["代码：report 生成草稿报告"]
    C2 --> A2["AI：findings 初判<br/>抽取问题 / 发行人披露"]
    A2 --> G3{"人确认分类与处理<br/>Gate 3"}
    G3 -- 抽取问题 --> A1
    G3 -- 发行人问题 --> R["保留 finding；人写分析师解读"]
    R --> G4{"人确认是否入库<br/>Gate 4"}
    G4 -- 否 --> OUT["交付本地报告目录"]
    G4 -- 是 --> P["promote 夹具 + golden + 证据 → verify"]

    classDef ai fill:#153a6b,stroke:#5b9bd5,color:#ffffff;
    classDef human fill:#5a3d0a,stroke:#d69e2e,color:#ffffff;
    classDef code fill:#14452f,stroke:#38a169,color:#ffffff;
    class A1,A2 ai;
    class G1,G2,G3,G4 human;
    class C1,C2,P code;
```

- **AI 判断**：哪些页是利润表/资产负债表/现金流表、抄哪些行、归哪个别名、finding 初判。
- **人判断**：假设值、关键字段是否抄全、期间/口径、finding 是修夹具还是保留、是否 promote。
- **Gate 2 是防漏数断点**：AI 只抄现金流摘要页不算完成；必须按关键字段清单确认覆盖。

### B. 错题回流：`/change <描述>` → `extend-finonto`

```mermaid
flowchart TD
    B0["报告暴露缺口"] --> A1["AI：初判改哪层<br/>别名/节点/关系/规则"]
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

- **AI 判断**：改哪层的初判、最小 YAML 改动、测试草稿、失败解释、证伪审查。
- **人判断**：最终定层、语义是否正确、负例是否真实、是否 ready、是否重建基线、是否提交。

### C. 验证与提交：`/check`、`/eval`、`/baseline`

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
| AI | 抄哪行、归哪个别名、规则/测试草稿、失败初判、证伪审查 |
| 人 | 假设、完整性、语义正确性、是不是真陷阱、要不要重建基线、提不提交 |
| 代码 | 来源校验、单位换算、勾稽、规则触发、评测门禁、确定性 |

原则：**AI 的判断是否决；凡涉及共享资产、基线、提交，必须人拍板。**

## 5. 报告与规则发现

`report.md` 包含：来源与口径、历史底座、用户假设、3 年基准情景、可选多情景与敏感性矩阵、规则发现、**分析师复核清单**、边界说明。复核清单列出机械做了哪些检查、哪些未核/异常、哪些留给人工判断。

规则提示语统一三层：**观察到什么 → 可能是哪类误报 → 人工该查什么**。例如 `S003`：

> 短期刚性债务公式缺少一年内到期非流动负债或流动租赁负债，且原文提及租赁负债/一年内到期。先核对金额是否被误抄成现金流量表科目；再查流动负债与附注是否单列该项。确实未披露则保留为口径风险。

判断原则：

- 抄错列、取了汇总页、汇率重复计入、别名没覆盖 → **修夹具/别名/代码**，再生成报告。
- 报表确实缺项或口径不同 → **保留发现**，作为发行人风险，不要改 golden 让它消失。

单份报告由 `check-source` 自验；只有改动共享资产时才需要跑全量门禁。

## 6. 资产层

| 层 | 回答什么 | 当前内容 | 怎么改 |
|---|---|---|---|
| [ontology/credit_core.yaml](ontology/credit_core.yaml) | 这个概念是什么、和谁有关系 | 38 个节点、A/H 双市场别名 + 英文通用别名、21 条公式/约束 | 补别名/节点/关系；同市场别名冲突在加载时硬失败；加载器见 [ontology.py: load_ontology](finonto/ontology.py#L106) |
| [rules/rules.yaml](rules/rules.yaml) | 该查什么陷阱 | v0.7，S001~S020，条件 → 动作；提示语含观察、误报原因、人工核查动作 | 升版本、补规则、配负例；加载器见 [rules.py: load_rules](finonto/rules.py#L47) |
| [fixtures/](fixtures/) + [eval/](eval/) | 怎么算对 | 9 份合成夹具 + 42 份[真实年报夹具](fixtures/real/)，golden + [baseline](eval/baseline.json) + [gate](eval/gate.yaml) | 加夹具/golden，显式重建基线；评测器见 [evaluation.py: evaluate_all](finonto/evaluation.py#L178) |

真实夹具的原文证据行已提交在 [fixtures/real/evidence/](fixtures/real/evidence/)，`verify.py` 在全新机器上也会跑 `source-check`，不是 skip。

**报表与模板解耦**：ontology 不记录任何 Spreading 模板的 sheet、行号、单元格或公司自定义行；模板只是消费标准 `node_id` 的下游。模板 profile 的加载、覆盖检查和通用填表引擎（`finonto/spreading.py`）已实现；广东水处理完整 profile 尚未入库。

## 7. 门禁与基线

只有改动代码、本体、规则或夹具时才需要：

```bash
python scripts/verify.py --determinism
```

它跑 ruff、format、mypy、pytest、主评测、`source-check` 和跨进程确定性。夹具或 golden 改动会让 `dataset_digest` 失效，必须用 `python -m finonto eval --write-baseline` 显式重建，不得手改 `eval/baseline.json`。提交前可跑 `/review` 让只读 reviewer 证伪改动。

[eval/gate.yaml](eval/gate.yaml) 默认门禁见 [evaluation.py: _gate_failures](finonto/evaluation.py#L339)。

## 8. 示例与命令入口

已入库的完整示例（含 PDF 原文链接、夹具、证据、假设、报告与分析）：

- [腾讯 2026Q3 现金流报告](examples/cash-flow/tencent-2026q3/report.md) · [分析师解读](examples/cash-flow/tencent-2026q3/analysis.md)
- [阿里巴巴 2026 年 9 月季度现金流报告](examples/cash-flow/alibaba-2026q3/report.md) · [分析师解读](examples/cash-flow/alibaba-2026q3/analysis.md)

| 入口 | 作用 |
|---|---|
| [analyze-new-report](.opencode/skills/analyze-new-report/SKILL.md) | 个人版主流程：一份 PDF + 显式假设 → 一份带原文证据的现金流报告 |
| [extend-finonto](.opencode/skills/extend-finonto/SKILL.md) | 仅当报告暴露本体缺口时，最小改动补别名/节点/规则并加测试 |
| [verify-finonto](.opencode/skills/verify-finonto/SKILL.md) | 仅改共享资产时跑的全量门禁；单份报告由 `check-source` 自验 |
| [AGENTS.md](AGENTS.md) | AI 必须遵守的项目规则、不变量与变更清单 |
| [.opencode/commands/](.opencode/commands/) | `/check`、`/eval`、`/baseline`、`/change`、`/new-report`、`/review` |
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
