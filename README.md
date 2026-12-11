# FinOnto（财析本体）

一句话：**把财报分析里靠人临场判断的部分，变成可版本化、可测试、可回退的资产；剩下的数值计算全部交给确定性代码。**

定位：个人版现金流分析工具。输入一份财报 PDF，输出一份带原文证据、可复核、能和上期对比的现金流报告。所有数据留在本地；不修改 `financial_analysis` 主项目。

## 1. 快速使用

安装：

```bash
cd /data/finonto
python -m pip install -r requirements-dev.txt
```

用一份 PDF 生成报告：

```bash
# 1. 复制假设模板，按你的判断改参数
cp .opencode/skills/analyze-new-report/assumptions.example.json /tmp/opencode/assumptions.json

# 2. 一条命令生成报告
python -m finonto report /path/to/report.pdf \
  --assumptions /tmp/opencode/assumptions.json \
  --spec /data/financial_analysis/specs/<issuer>/<file>.json \
  --out /tmp/opencode/<issuer>_report
```

- `--spec` 可选，用于提供正确的币种、单位、市场和期间；没有时按报表表头核对默认值。
- 若已手工修订夹具，用 `--fixture <夹具>` 跳过候选抽取，直接用该夹具生成报告。
- 不写 `--out` 时输出到 `reports/<pdf文件名>`。
- 输出目录就是一份报告：`report.md`、候选夹具、golden、dump、evidence 都在里面。
- `report.md` 包含：来源与口径、历史底座、用户假设、3 年基准情景、可选多情景与敏感性矩阵、规则发现、**分析师复核清单**、边界说明。复核清单列出机械做了哪些检查、哪些未核/异常、哪些留给人工判断，方便你按自己的经验判断它是否做完做对。
- 参数全部显式；代码只做算术，不替你做预测假设。

在 opencode 里也可以直接说：`/new-report <pdf路径>`，或「用 analyze-new-report 技能分析这份 PDF」。技能会走同一条命令，并在发现本体缺口时提示补别名/节点。技能与命令**不是热加载**，改完 `.opencode/` 要重启 opencode。

## 2. 端到端流程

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

数字一旦抄进夹具，后面全是确定性代码：`RawRow` → 别名映射 → G001 来源闸门 → 按 `(period, scope, currency)` 勾稽与规则 → 评测/归因 → 现金流情景表。

## 3. 怎么看规则发现

规则提示语统一是三层：**观察到什么 → 可能是哪类误报 → 人工该查什么**。例如 `S003`：

> 短期刚性债务公式缺少一年内到期非流动负债或流动租赁负债，且原文提及租赁负债/一年内到期。先核对金额是否被误抄成现金流量表科目；再查流动负债与附注是否单列该项。确实未披露则保留为口径风险。

判断原则：

- 我们抄错列、取了汇总页、汇率重复计入、别名没覆盖 → **修夹具/别名/代码**，再生成报告。
- 报表确实缺项或口径不同 → **保留发现**，作为发行人风险，不要改 golden 让它消失。

单份报告由 `check-source` 自验；只有改动共享资产时才需要跑全量门禁。

## 4. 三层资产

| 层 | 回答什么 | 当前内容 | 怎么改 |
|---|---|---|---|
| [ontology/credit_core.yaml](ontology/credit_core.yaml) | 这个概念是什么、和谁有关系 | 38 个节点、A/H 双市场别名 + 英文通用别名、21 条公式/约束 | 补别名/节点/关系；同市场别名冲突在加载时硬失败；加载器见 [ontology.py: load_ontology](finonto/ontology.py#L106) |
| [rules/rules.yaml](rules/rules.yaml) | 该查什么陷阱 | v0.7，S001~S020，条件 → 动作；提示语含观察、误报原因、人工核查动作 | 升版本、补规则、配负例；加载器见 [rules.py: load_rules](finonto/rules.py#L47) |
| [fixtures/](fixtures/) + [eval/](eval/) | 怎么算对 | 9 份合成夹具 + 46 份[真实年报夹具](fixtures/real/)，golden + [baseline](eval/baseline.json) + [gate](eval/gate.yaml) | 加夹具/golden，显式重建基线；评测器见 [evaluation.py: evaluate_all](finonto/evaluation.py#L178) |

真实夹具的原文证据行已提交在 [fixtures/real/evidence/](fixtures/real/evidence/)，`verify.py` 在全新机器上也会跑 `source-check`，不是 skip。

## 5. 技能与命令

| 入口 | 作用 |
|---|---|
| [analyze-new-report](.opencode/skills/analyze-new-report/SKILL.md) | 个人版主流程：一份 PDF + 显式假设 → 一份带原文证据的现金流报告 |
| [extend-finonto](.opencode/skills/extend-finonto/SKILL.md) | 仅当报告暴露本体缺口时，最小改动补别名/节点/规则并加测试 |
| [verify-finonto](.opencode/skills/verify-finonto/SKILL.md) | 仅改共享资产时跑的全量门禁；单份报告由 `check-source` 自验 |
| [AGENTS.md](AGENTS.md) | AI 必须遵守的项目规则、不变量与变更清单 |
| [.opencode/commands/](.opencode/commands/) | `/check`、`/eval`、`/baseline`、`/change`、`/new-report`、`/review` |
| [finonto/transcription.py](finonto/transcription.py) | 独立校验：夹具每行科目名和数值必须在指定页原文中找到 |

已入库的完整示例（含 PDF 原文链接、夹具、证据、假设、报告与分析）：

- [腾讯 2026Q3 现金流报告](examples/cash-flow/tencent-2026q3/report.md) · [分析师解读](examples/cash-flow/tencent-2026q3/analysis.md)
- [阿里巴巴 2026 年 9 月季度现金流报告](examples/cash-flow/alibaba-2026q3/report.md) · [分析师解读](examples/cash-flow/alibaba-2026q3/analysis.md)

低层命令按需使用：

```bash
python -m finonto candidates <pdf> --out /tmp/opencode/candidates --spec <spec.json>
python -m finonto forecast-input fixtures/real/byd_2025.txt --json
python -m finonto project fixtures/real/byd_2025.txt \
  --growth 0.05 --capex-ratio 0.1 --debt-repayment 1000000000 --years 3 --json
# 多情景：--scenarios <json文件>；敏感性矩阵：--sensitivity-growth 0.03 0.05 --sensitivity-capex 0.08 0.1
```

## 6. 闭环与边界

新报告出现没见过的科目名 → 补本体别名或节点；出现新陷阱或误触发 → 规则库升版本、补规则并配负例；报告本身可选晋升为夹具，进评测集；跑门禁防止老样本退化。是**人/AI 在改资产，不是系统自己学会**。详见 [docs/ARCHITECTURE.md「闭环迭代」](docs/ARCHITECTURE.md)。

「准」的边界：

- **会越来越准**：见过的科目名、版式和口径陷阱，靠补资产与测试积累。
- **不会自动变准**：扫描件、字体损坏、全新行业版式、新会计准则仍需人/AI 介入。
- golden 也是人/AI 写的，标错也会「通过」；所以靠 `check-source` + 勾稽/规则独立复核，不只看分数。

## 7. 门禁

只有改动代码、本体、规则或夹具时才需要：

```bash
python scripts/verify.py --determinism
```

它跑 ruff、format、mypy、pytest、主评测、`source-check` 和跨进程确定性。夹具或 golden 改动会让 `dataset_digest` 失效，必须用 `python -m finonto eval --write-baseline` 显式重建，不得手改 `eval/baseline.json`。提交前可跑 `/review` 让只读 reviewer 证伪改动。

边界：数字必须有页码和原文；运行时不接 LLM 自动映射；不做汇率换算；输出全部排序，不依赖当前日期、随机数或 `set` 迭代序。[eval/gate.yaml](eval/gate.yaml) 默认门禁见 [evaluation.py: _gate_failures](finonto/evaluation.py#L339)。

## 8. 与主项目的关系

主项目 `financial_analysis` 已有确定性提取、LLM 补齐、工作底稿与检索评测。FinOnto 只验证它尚未闭环的四块：声明式本体关系、规则库版本化与错题回流、抽取级评测、受限资金/短期刚性债务/现金流桥接口径。验证通过后再反哺主项目；本仓库保持独立。
