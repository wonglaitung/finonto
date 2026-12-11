# FinOnto（财析本体）

一句话：**把财报分析里靠人临场判断的部分，变成可版本化、可测试、可回退的资产；剩下的数值计算全部交给确定性代码。**

FinOnto 是独立 MVP，不修改 `financial_analysis` 主项目。

## 1. 为什么做

纯提示词方案有三个问题：换个公司换个说法就要重写提示词；数字没有强制证据；对错无法回归。

FinOnto 的答案是把判断拆成三层资产：

- **本体（ontology）**：定义「有哪些科目、叫什么名字、彼此什么关系」。
- **规则库（soul）**：定义「哪些陷阱要查、命中后报什么」。
- **夹具 + golden + 评测门禁**：定义「什么叫对」，并防止改坏老样本。

运行时不接 LLM 自动映射。设计上 LLM 最多把科目名映射到本体节点，且必须带页码和原文；当前链路完全由代码执行。

## 2. 三层资产

| 层 | 回答什么 | 当前内容 | 怎么改 |
|---|---|---|---|
| [ontology/credit_core.yaml](ontology/credit_core.yaml) | 这个概念是什么、和谁有关系 | 38 个节点（含现金流桥接与银行/保险科目）、A/H 双市场别名 + 英文通用别名、21 条公式/约束 | 补别名/节点/关系；同一市场别名冲突在加载时硬失败；加载器见 [ontology.py: load_ontology](finonto/ontology.py#L106) |
| [soul/soul.yaml](soul/soul.yaml) | 该查什么陷阱 | v0.7，S001~S020，条件 → 动作；提示语含观察、可能误报原因与人工核查动作 | 升版本、补规则、配负例；加载器见 [rules.py: load_soul](finonto/rules.py#L47) |
| [fixtures/](fixtures/) + [eval/](eval/) | 怎么算对 | 9 份合成夹具 + 46 份[真实年报夹具](fixtures/real/)，golden + [baseline](eval/baseline.json) + [gate](eval/gate.yaml) | 加夹具/golden，显式重建基线；评测器见 [evaluation.py: evaluate_all](finonto/evaluation.py#L178) |

## 3. 数据怎么走

```mermaid
flowchart TD
    PDF["年报 PDF"] --> SKILL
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

1. **抄录**：人工或 AI 从年报文本抄成夹具，每行带 `@page` 和原文行，例：[fixtures/real/byd_2025.txt](fixtures/real/byd_2025.txt)。
2. **解析**：[document.py: load_text](finonto/document.py#L29) / [load_pdf](finonto/document.py#L122) → [RawRow](finonto/models.py#L8)（单位、币种、期间、口径、原文）。
3. **映射**：[mapper.py: map_rows](finonto/mapper.py#L17) 把科目名对到 [NodeValue](finonto/models.py#L22)；没命中的进 `unmapped`。
4. **闸门**：[pipeline.py: _source_guard](finonto/pipeline.py#L39) 丢弃缺 `page`/`quote` 的值，产生 `G001`。
5. **计算**：[checks.py: run_checks](finonto/checks.py#L10) 按 `(period, scope, currency)` 求公式与约束；[rules.py: apply_rules](finonto/rules.py#L86) 路由 soul 规则；结果进 [Report](finonto/models.py#L126)。
6. **评测与输出**：[evaluation.py: evaluate_all](finonto/evaluation.py#L178) 对 golden 算分，[attribution.py: attribute_all](finonto/attribution.py#L23) 把差异归因到补别名/补规则；[forecast.py: forecast_input](finonto/forecast.py#L20) 把解析结果整理成现金流预测所需的结构化输入。

唯一入口是 [cli.py: main](finonto/cli.py#L58)，命令定义见 [cli.py: build_parser](finonto/cli.py#L24)；表达式安全求值见 [expr.py: evaluate](finonto/expr.py#L100)。

数字一旦抄进夹具，后面全是确定性代码。

## 4. 闭环：越用越强

新报告出现没见过的科目名 → 不写提示词，直接给本体补别名或节点；
出现新陷阱或旧规则误触发 → soul 升版本、补规则并配负例；
这份报告本身 → 变成 `fixtures/real/` 夹具，进入评测集；
跑门禁 → 新行为有测试，老样本不能退化。

是**人/AI 在改资产，不是系统自己学会**。但资产可以 diff、可以回归、可以回退；换个公司换个说法，不用重写提示词。详见 [docs/ARCHITECTURE.md「闭环迭代」](docs/ARCHITECTURE.md#5-闭环迭代与纯提示词方案的核心区别)。

这里的「准」有明确边界：

- **会越来越准**：已见过的科目名、版式和口径陷阱。每份新报告都补别名/规则/夹具/测试，下次同类报告能自动映射和校验。
- **不会自动变准**：扫描件、字体损坏、全新行业版式、新会计准则仍需人/AI 介入，系统不会自己学会。
- golden 也是人/AI 写的，标错同样会「通过」；所以靠 `check-source` 原文校验 + 勾稽/规则做独立复核，而不是只看评测分数。

## 5. 快速开始

```bash
cd /data/finonto
python -m pip install -r requirements-dev.txt

python -m finonto run fixtures/hidden_risk.txt
python -m finonto eval --baseline eval/baseline.json
python -m finonto eval --fixtures fixtures/real --baseline ""
python -m finonto attribute
python scripts/verify.py --determinism
```

真实 PDF 可先限量试跑（best-effort，不进评测基线）：

```bash
python -m finonto dump-pdf /path/to/report.pdf --out /tmp/opencode/report.txt
python -m finonto run /path/to/report.pdf --market HKEX --period 2025-12-31 --pages 20 --json
```

## 6. 试新报告 / 改资产

| 入口 | 作用 |
|---|---|
| [AGENTS.md](AGENTS.md) | AI 必须遵守的项目规则、不变量与变更清单 |
| [analyze-new-report](.opencode/skills/analyze-new-report/SKILL.md) | 把不在测试案例中的年报抄成夹具、试跑、决定是否晋升为回归样本 |
| [extend-finonto](.opencode/skills/extend-finonto/SKILL.md) | 新增/修改本体节点、关系、规则、夹具的工作流 |
| [verify-finonto](.opencode/skills/verify-finonto/SKILL.md) | 验证、回退定位、解释门禁失败 |
| [.opencode/commands/](.opencode/commands/) | `/check`、`/eval`、`/baseline`、`/change`、`/new-report`、`/review` |
| [finonto/transcription.py](finonto/transcription.py) | 独立校验：夹具每行的科目名和数值必须在指定页的 dump 原文中找到 |

用技能跑一份新年报有两种方式：

```text
/new-report /data/financial_analysis/raw/中国电信2025年度报告.pdf
# 或直接在会话里说：用 analyze-new-report 技能分析这份 PDF
```

技能会按固定顺序做：`dump-pdf` 导出文本 → 定位三张报表页 → 在 `/tmp/opencode/` 起草带页码和原文的夹具 → `python -m finonto check-source <fixture> --dump <dump>` 逐行核对原文 → `finonto run` 试跑 → 按层补别名/节点/规则 → 可选晋升到 `fixtures/real/` 并跑门禁。`check-source` 是独立于 golden 的校验，防止抄错或编造。证据行已提交在 [fixtures/real/evidence/](fixtures/real/evidence/)（216KB，仅保留命中原文行），所以 `python scripts/verify.py --determinism` 在全新机器上也会跑 `source-check`，不再是 skip；`--source-dir` 可指向临时 dump 覆盖默认路径。**技能/命令不是热加载的，新增后要重启 opencode。**

从新 PDF 重生成候选夹具（仍须人工/AI 复核后再晋升）：

```bash
python -m finonto candidates /path/to/report.pdf --out /tmp/opencode/candidates \
  --spec /data/financial_analysis/specs/比亚迪股份/比亚迪股份_2025.json
python -m finonto forecast-input fixtures/real/byd_2025.txt --json
python -m finonto project fixtures/real/byd_2025.txt \
  --growth 0.05 --capex-ratio 0.1 --debt-repayment 1000000000 --years 3 \
  --gross-margin 0.2 --ar-days 30 --inventory-days 45 --ap-days 40 \
  --interest-rate 0.05 --opening-debt 50000000000 \
  --min-cash 100000000000 --revolver-capacity 50000000000 --json
# 多情景：--scenarios <json文件>；敏感性矩阵：--sensitivity-growth 0.03 0.05 --sensitivity-capex 0.08 0.1

# 端到端：一份 PDF + 显式假设 → 现金流预测报告（Markdown）
cp .opencode/skills/analyze-new-report/assumptions.example.json /tmp/opencode/assumptions.json
python -m finonto forecast-report /path/to/report.pdf \
  --assumptions /tmp/opencode/assumptions.json --out /tmp/opencode/forecast.md
```

夹具或 golden 改动会让 `dataset_digest` 失效，必须用 `python -m finonto eval --write-baseline` 显式重建，不得手改 `eval/baseline.json`。

## 7. 边界与门禁

- 数字必须由人/AI 从原文抄出，带页码和原文；缺一即被闸门丢弃。
- 运行时不接 LLM 自动映射（口径易错、可能编数、破坏确定性、掩盖别名缺口、依赖凭证）。
- 不做汇率换算，不同币种不合并勾稽。
- 输出全部排序，不依赖当前日期、随机数或 `set` 迭代序。

[eval/gate.yaml](eval/gate.yaml) 默认门禁：抽取准确率 ≥ 92%、幻觉率 = 0、溯源率 ≥ 95%、陷阱识别率 ≥ 85%、回归率 ≤ 2%；阈值实现见 [evaluation.py: _gate_failures](finonto/evaluation.py#L339)。

## 8. 与主项目的关系

主项目 `financial_analysis` 已有确定性提取、LLM 补齐、工作底稿与检索评测。FinOnto 只验证它尚未闭环的四块：

1. 声明式本体关系，而非硬编码勾稽；
2. soul 规则库的版本化与错题回流；
3. 抽取级评测，而非仅检索问答；
4. 受限资金、短期刚性债务与现金流桥接口径。

验证通过后再反哺主项目；本仓库保持独立。
