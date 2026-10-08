---
slug: ct-adam
displayName: Clinical Trial ADaM Builder / 临床试验Adam专家
name: ct-adam
cn_name: 临床试验Adam专家
version: 0.4.4
required_commands: [python]
summary: 将合规 SDTM 推导为分析就绪的 ADaM 数据集（ADSL/BDS/OCCDS/ADTTE），含基线、变化、分析标志等推导变量，全链路可追溯；本地执行，保密数据不出域。
license: MIT
description: "Derives analysis-ready ADaM datasets (ADSL/BDS/OCCDS/ADTTE) from compliant SDTM, with derivations for baseline / change / analysis flags and full traceability; runs locally, confidential data never leaves the machine. / 将合规 SDTM 推导为分析就绪的 ADaM 数据集（ADSL/BDS/OCCDS/ADTTE），含基线、变化、分析标志等推导变量，全链路可追溯；本地执行，保密数据不出域。"
triggers:
  - "ADaM 构建"
  - "CDISC ADaM"
  - "分析数据集"
  - "SDTM to ADaM"
  - "ADSL 构建"
  - "ADTTE"
  - "临床试验 分析数据集"
  - "clinical trial ADaM"
  - "analysis dataset"
metadata:
  openclaw: { emoji: "📐" }
  authors: ["medstatstar", "phoe-zip"]
  license: "MIT"
  tags: [clinical-trial, CDISC, ADaM, analysis-dataset, admiral, local-only, confidential]
  homepage: "https://github.com/medstatstar/ct-adam"
permissions:
  scope: "user-space-only"
  network: "none"
  network_note: "C 档涉密技能：默认零联网。安装 R 包须经用户显式 --install 且只在本地 CRAN 镜像进行；不向任何外部服务发送数据。"
  filesystem: "reads compliant SDTM from the current working directory; writes compliant .csv / .xpt / traceability metadata to a user-specified output directory; otherwise read-only"
  data: "local-only — subject-level confidential data is processed entirely on the local machine and never transmitted"

---

# Clinical Trial ADaM Builder

> **🛡️ C 档红线**：本技能处理**受试者级保密数据**，全程本地、数据不出域；默认 `network: none`。
>
> **✅ 真实实现（v0.3.0）**：默认用**确定性 Python 推导引擎**（`scripts/adam_build.py`，零依赖、可复现、含回归测试 `tests/test_adam.py`），从 SDTM 推导标准 **ADSL（U2）** 与 **ADAE / ADLB / ADVS（U3，OCCDS + BDS）**。可选 admiral R 引擎见 `scripts/templates/adam_basic.R`（需安装 admiral，提供专科扩展与严格 CDISC 校验）。

## Language

- **English guide** → [README.md](https://github.com/medstatstar/ct-adam/blob/main/README.md) · **中文指南** → [README_zh-CN.md](https://github.com/medstatstar/ct-adam/blob/main/README_zh-CN.md)
- Bilingual auto-switch: the answer language follows the user's question language (English question → English answer, Chinese question → Chinese answer).

## 1. 定位与档位

- **生命周期阶段**：⑤/⑥（SDTM → ADaM 推导，是 ⑥ 统计分析的直接数据底座）。
- **档位**：**C** —— 处理受试者级保密数据，本地。
- **边界**：`ct-sdtm` 做「标准化」，本技能做「分析化」。你分析 ADaM，不分析 SDTM。

## 2. 安全模型（C 档，最高优先级）

| 行为 | 说明 |
|---|---|
| 本地处理 | SDTM / ADaM 均在用户工作目录与本地 Python/R 环境内；不读用户私人文件除非显式授权 |
| 零联网 | 默认 `network: none`；不在线取词 / 不调用外部 LLM |
| 输入校验 | 所有文件路径经白名单正则校验，杜绝注入 / RCE |
| R 包安装 | 默认仅打印 `install.packages()` 命令；显式 `--install` 才在本地 CRAN 镜像下载 |

## 3. 原子任务单元

详见 `references/units.md`（6 个单元：U1 读 SDTM → U2 ADSL → U3 BDS/OCCDS → U4 ADTTE → U5 推导变量 → U6 导出 XPT+可追溯元数据）。每单元登记输入/输出/依赖/AI 自治度/组合接口，并附 Python 引擎的**落地状态表**（U2 / U3 / U6-XPT 已落地；U4 由独立辅助脚本 `scripts/adtte_derive.py` 支撑，未并入 `adam_build` 主引擎；U6 的 Define-XML 元数据导出与 U5 的 TRACE/DERIVATION 元数据待补）。

## 3.5 确定性优先边界清单（K3 · 确定性优先 + LLM 受控兜底）

> 源自 PharmaSUG 2026 AI-278 §五核心发现：**第一条 vertical slice 全程未调用 LLM**，
> 用的就是确定性 Python/pandas Generator——「确定性优先」是正确路线，LLM 只在复杂场景介入。

**原则**：本地确定性引擎覆盖全部已知标准推导；LLM / 专家判断仅作**受控兜底**，须由人工或
受信 agent 显式授权后才执行。ct-adam 是 **C 档涉密技能（network: none）**，任何兜底入口
**绝不发起外部联网调用**，涉密数据不得离域。

**确定性优先（直接走 `adam_build` 引擎，零联网）**：
- 从合规 SDTM 派生标准 ADSL / ADAE / ADLB / ADVS / ADRS（已知变量与推导规则）
- 分析集划分（SAFFL / RANDFL / COMPFL / ITTFL / FASFL / PPSFL）
- 基线选择、BASE / CHG / PCHG、ABLFL（基线唯一性、缺失传播、除零保护）
- 相对研究日 ADY、分析日期 ADT、访视 AVISIT / AVISITN（确定性兜底归窗）
- 治疗期发生 TRTEMFL、首次发生 AOCC\*FL、主分析记录 ANL01FL
- 参数化 PARAM / PARAMCD / PARAMN / AVAL / AVALC 与源列映射 `colmap`
- 规格驱动声明式派生（`spec_drive --derive`）、伪代码中间表示（`--emit-pseudocode`，K1）、
  业务规则契约验收（`rule_contract.py`，K2）、XPT 导出（`xport_export.py`，纯本地）

**LLM 适用（须受控兜底 `llm_fallback.request_llm_handoff()`）**：
- 非标准 / 研究专属推导（ADaMIG 与现有引擎均未覆盖）
- 非结构化源（自由文本方案、研究者叙述、需解读为 Spec 的语料）
- SAP / 方案口径歧义或未定义（需统计师 / 医学判定）
- 需外部知识或文献交叉（官方核实、MedDRA 编码、法规更新）
- 跨域复杂逻辑（多数据集联动、复合终点、机构专属定义）

路由判定由 `scripts/llm_fallback.py` 的 `classify_task()` 给出（命中 LLM 触发信号 → `llm`，
否则默认 `deterministic`）。

## 3.6 元数据血缘与变更影响传播（K4 · Metadata Lineage）

> 源自 PharmaSUG 2026 AI-278 §八「Metadata 血缘网络」；**合并原 [D] 可追溯性元数据（P2 → 升 P1）**。

- **血缘图**（`scripts/metadata_lineage.py --emit`）：从 `pseudocode.py` 的 `DERIVATION_RULES`
  （K1 单一真源）构建变量级有向依赖图 **SDTM 源列 → ADaM 变量 → TFL**（下游消费映射见
  `ADAM_TFL_CONSUMERS`），导出 JSON / Markdown 中间表示。
- **变更影响传播**（`--impact` / `--impact-dataset`）：某 SDTM 源列或 ADaM 变量变更后，
  沿依赖图做传递闭包，给出受影响的全部 ADaM 变量与下游 TFL——回答「改 X 会影响谁」。
- **上游血缘追溯**（`--upstream`）：某 ADaM 变量由哪些 SDTM 源列 / 中间 ADaM 变量推导——
  回答「这个值怎么来的」，与引擎运行时 `TRACE` 列互补（TRACE 是逐行运行时溯源，
  血缘图是静态可计算的变量级依赖网络）。
- 口径以 ADaMIG v1.1 / SAP 官方原文为准（⚠️ 官方核实）。

## 4. 技术栈

- **默认引擎（Python，零依赖）**：`scripts/adam_build.py`
  - `build_adsl(dm, ex, ae)` —— **U2 ADSL**：SAFFL/RANDFL/COMPFL/ITTFL/FASFL/PPSFL/AGEGR1/TRT01P/A + 时间线。
  - `build_bds(adsl, ae=None, lb=None, vs=None)` —— **U3 BDS/OCCDS**：返回 `{数据集名: (rows, fields)}`。
    - **ADAE（OCCDS）**：`ASTDT`/`AENDT`/`ADY`/`TRTEMFL`/`ASEV`/`ASEVN`/`AOCCFL`/`AOCCSFL`/`AOCCPFL`/`ANL01FL`，保留 `AESTDTC`/`AEENDTC` 源值供溯源。
    - **ADLB / ADVS（BDS）**：`PARAM`/`PARAMCD`/`PARAMN`/`AVAL`/`AVALC`/`AVISIT`/`AVISITN`/`ADT`/`ADY`/`ABLFL`/`BASE`/`BASEC`/`CHG`/`PCHG`/`ANRIND`/`ANL01FL`/`SRCDOM`/`SRCSEQ`。
  - 均为确定性、可复现、可单测的纯函数（§17.4 Thin/Thick：I/O 薄、领域规则厚）。
- **可选引擎（R/admiral）**：`scripts/templates/adam_basic.R` —— 需要 admiral 专科扩展（onco/neuro/vaccine）或严格 CDISC 校验时使用，提供 `admiral::derive_*()` 工厂方法。
- **推导语义**：对照 admiral `derive_vars_*` 家族与 ADaMIG v1.1（§3 BDS / §4 OCCDS）；基线规则的规范来源为 `references/baseline-extraction.md` PART A §1–§4；`tests/test_adam.py` 覆盖推导规则。

## 5. 使用方式（CLI）

```bash
# 默认执行：从 SDTM 目录推导 ADSL 并写出（默认 --datasets ADSL）
python scripts/adam_build.py --sdtm out/sdtm --out out/adam

# 事件级分析数据集：ADAE / ADLB / ADVS（可任意组合）
python scripts/adam_build.py --sdtm out/sdtm --out out/adam --datasets ADSL,ADAE,ADLB,ADVS

# 仅预览推导概要（受试者数 / 各分析集人数 / 记录数 / PARAMCD 数）
python scripts/adam_build.py --sdtm out/sdtm --out out/adam --datasets ADSL,ADAE --preview

# 仅打印 admiral R 引擎的 R 包安装命令
python scripts/adam_build.py --install

# U6 · 导出 XPT（FDA 递交格式，默认不启用，仅显式调用；纯本地、零联网）
#   --labels 接收 {变量名: 标签} JSON（标签来自 ADaMIG 元数据）；默认 v5
python scripts/xport_export.py --input adam_adsl.csv --output adam_adsl.xpt [--version v5|v8] [--labels labels.json]

# ADRS · 肿瘤应答派生（RECIST 1.1，纯本地零联网；对标 admiral-adrs 语义）
#   输入 RS 长表 CSV：USUBJID,RSDTC,RSTESTCD,RSORRES（TSUM=靶病灶径和 / NTR=非靶应答 / NEWL=新病灶）
python scripts/adrs_derive.py --rs rs.csv --out adrs.csv [--summary adrs.json] [--confirm-weeks 4]

# U4 · ADTTE 时间-事件派生（独立辅助脚本，纯本地零联网；对标 admiral-adtte 语义）
#   OS/PFS/EFS 等终点的 PARAMCD/STARTDT/ADT/ADURN/EVENT/CENSOR 确定性派生；
#   审查规则：事件编码命中 → EVENT=1，否则按最后可用日期审查
python scripts/adtte_derive.py --main adsl.csv --events ds.csv \
    --event-codes "DEATH" --start-var RFSTDTC --date-var DSSTDTC \
    --paramcd OS --param "Overall Survival" --out adtte.csv

# 规格驱动（G/H · 声明式 YAML/JSON 规格：管理数据集规格 + 映射/派生；纯本地零联网）
#   校验规格（--validate）；端到端用规格驱动引擎派生 ADaM（--derive，需 --sdtm）
python scripts/spec_drive.py --spec spec/adam_spec_sample.yaml --validate
python scripts/spec_drive.py --spec spec/adam_spec_sample.yaml --derive \
    --sdtm out/sdtm --out out/adam
#   规格三个键：fields(输出变量白名单) / colmap(源列别名，与引擎默认合并) /
#   params(PARAMCD 白名单，用于增删参数)。JSON 规格同样支持；
#   YAML 优先用 PyYAML，未装则回落内置零依赖解析器（scripts/spec_yaml.py）。

# 推导伪代码中间表示（K1 · PharmaSUG 2026 AI-278：SDD / Pseudocode 中间层）
#   把 adam_build 引擎的推导逻辑编译为可审核 JSON（人可读、独立于 Python/R）；
#   --out 路径以 .md 结尾则输出人读 Markdown。业务/统计人员审 Spec 与 Pseudocode，
#   不审代码（对齐「人审核的是 Spec 不是代码」）。
python scripts/spec_drive.py --spec spec/adam_spec_sample.yaml --emit-pseudocode
python scripts/spec_drive.py --spec spec/adam_spec_sample.yaml --emit-pseudocode --out out/adam_pseudocode.json
python scripts/spec_drive.py --spec spec/adam_spec_sample.yaml --emit-pseudocode --out out/adam_pseudocode.md

# 业务规则契约验收（K2 · PharmaSUG 2026 AI-278 §三：Business Rule Contract）
#   内置边界验收套件：喂最小 SDTM → 跑确定性引擎 → 断言期望派生值；并对派生数据
#   交叉校验声明式规则（分析集取值域 / 基线唯一性 / 缺失传播 / 首次发生唯一等）。
#   业务/统计人员审「契约」而非「代码」。
python scripts/rule_contract.py --contract references/adam_rule_contracts.yaml --self-test
python scripts/rule_contract.py --contract references/adam_rule_contracts.yaml --self-test --out out/contract_report.json
#   已派生真实数据集的研究级验收（读 adam_*.csv，逐数据集跑对应规则；error 级失败退出码 1）
python scripts/rule_contract.py --contract references/adam_rule_contracts.yaml --adam-dir out/adam

# 确定性优先 / LLM 受控兜底（K3 · PharmaSUG 2026 AI-278 §五）
#   把「何时走确定性引擎、何时才需 LLM/专家」显式化为边界清单与受控入口（C 档红线：
#   绝不发起外部联网调用）。
python scripts/llm_fallback.py --classify "从合规 SDTM 派生 ADSL 的安全集与分析集标志"
python scripts/llm_fallback.py --classify "根据研究者自由文本叙述定义一个新的复合终点"
python scripts/llm_fallback.py --manifest

# 元数据血缘 + 变更影响传播（K4 · PharmaSUG 2026 AI-278 §八；合并原 [D] 可追溯性元数据 → P1）
#   从 pseudocode 注册表（单一真源）构建变量级有向依赖图：SDTM 源列 → ADaM 变量 → TFL。
#   与引擎运行时 TRACE 列互补：TRACE 回答「这一行怎么来的」，血缘图回答「改 X 会影响谁」。
#   导出血缘图（默认 JSON；--out 以 .md 结尾输出人读 Markdown）
python scripts/metadata_lineage.py --emit --out out/lineage.json
python scripts/metadata_lineage.py --emit --out out/lineage.md
#   变更影响传播：某 SDTM 源列 / ADaM 变量变更后，哪些 ADaM 变量（及下游 TFL）受影响（传递闭包）
python scripts/metadata_lineage.py --impact "LB.STRESN"          # 例：LB.STRESN → AVAL→BASE→CHG→PCHG→TRACE + 5 TFL
python scripts/metadata_lineage.py --impact "VS.STRESN" --out out/impact_vs.json
python scripts/metadata_lineage.py --impact-dataset ADLB          # 数据集级：展开其全部变量 + 下游
#   上游血缘追溯：某 ADaM 变量由哪些 SDTM 源 / 中间 ADaM 变量推导（对接 [D] TRACE 语义）
python scripts/metadata_lineage.py --upstream "ADLB.CHG" --out out/upstream_chg.json
```

输入 SDTM 目录须含 `sdtm_dm.csv`（必填）；`sdtm_ex.csv` / `sdtm_ae.csv` / `sdtm_lb.csv` / `sdtm_vs.csv` 可选，缺失时对应数据集自动跳过。
输出：`adam_adsl.csv` / `adam_adae.csv` / `adam_adlb.csv` / `adam_advs.csv`。请求未实现的数据集（如 ADTTE）只打印 `[跳过]`，不中断。

## 6. 测试与验证（§17.2 模拟验证）

- `tests/test_adam.py`：消费自带合成 SDTM fixture（零真实 PII，符合 ct-base §17.5）。
  - `TestAdam`：ADSL 推导规则（分析集划分、年龄分组、治疗组透传、时间线逻辑）。
  - `TestBds`：BDS/OCCDS 推导规则（ABLFL 唯一性、BASE 恒定性、CHG 基线留空、PCHG 除零保护、基线标志优先级、基线不可判定时的缺失传播、TRTEMFL、首次发生标志、日期解析与 ADY 边界）。
- `tests/test_spec_drive.py`：规格驱动（G/H）回归 —— YAML 子集解析器、JSON/YAML 规格加载与校验、`derive_from_spec` 端到端（变量集裁剪、colmap 合并、PARAMCD 白名单、按规格字段投影）。
- 运行：`C:\Tools\anaconda3\python.exe -m unittest discover -s tests`（34 用例：19 引擎 + 15 规格驱动）
- 也可消费 `ct-synthdata` 生成的合成 ADaM 作回归基线。
- **五级自检评测基准**（v0.4.4 原文深读升级，`references/sdtm_to_adam_validation_bench.md`）：L1 Routing → L2 Code Quality → L3 Execution → L4 Structural Match（Struct% 公式，对齐 GxP-Agent/CDISC-Bench）→ L5 Value Match（锚点值 spot-check + 浮点容差经验；`rule_contract.py` 独立契约比对，对齐 AI-201 独立 QC 模式）；另含 DAG 七类节点提示模板 + schema introspection（+42.9pp 消融证据）+ 反幻觉硬指令 + 条件重试，与 QC Trace Tree 歧义前置模式（歧义清单联动 ct-statrev）；L2/L4/L5 门控落地列为待办（见 §11）。

## 7. 上下游与协作

- **上游**：`ct-sdtm`（→ `ct-datacheck` 核查后）。
- **下游**：`ct-analysis`（ARD）、`ct-tlf`（TLF）、`ct-csr`（结果）。
- 是 ⑥⑦ 阶段几乎所有产出的数据源头。

## 8. 溯源与合规（ct- 全库硬规则）

- 输出的每条规范性断言须可溯源到 `references/` 章节或官方条款 / 文号（ADaMIG v1.1、Define-XML v2.1）。
- 无法溯源的断言须显式标记 `⚠️ 官方核实` 并提示用户对照官方原文核实。
- 涉及「现行版本 / 状态 / 截止日」的时效事项，仍须走官方核实。

## 9. 相关技能（ct- 库，agent 直接串联，无中央编排层）

- **同档相邻**：`ct-sdtm`（标准化）、`ct-datacheck`、`ct-analysis`、`ct-tlf`、`ct-csr`、`ct-submission`。
- **下游消费方**：`ct-analysis` / `ct-tlf` / `ct-csr`。
- **权威映射 / 分级**：`ct-base/BASE.md` §1.5 / §9 / §11 / §17。

## 10. 扩展方法论参考（AIPOCH 迁移）

以下方法论文件提取自 aipoch/medical-research-skills（AIPOCH, MIT），补充 ct-adam 的数据清洗、基线表与终点提取能力：

- `references/data-cleaning-checklist.md` — FDA/EMA 就绪数据清洗
- `references/table1-methodology.md` — 基线特征表
- `references/baseline-extraction.md` — 基线特征提取规则
- `references/outcome-extraction.md` — 临床终点提取
- `references/sdtm_to_adam_validation_bench.md` — SDTM→ADaM 五级自检评测基准（v0.4.4 原文深读升级：CDISC-Bench 五级评测 + 12 条 ADaM-IG 断言三分类 + DAG 七类节点提示 + QC Trace Tree 歧义前置）

## 11. 升级轨道与遗留缺口

**版本历史（v0.1.0 脚手架 → v0.2.0 真实实现 → v0.3.0 U3 落地 → v0.3.1 U6-XPT → v0.3.2 规格驱动 G+H → v0.3.3/v0.4.0 K1+K2+K3 SDD 三件套 → v0.4.1 K4 血缘）**：完整记录见 [CHANGELOG.md](CHANGELOG.md)（单一真源）。

**仍待补的缺口**（按 P 级排序，承接 v0.3.1/v0.4.1 遗留）：

- **U4 并入主引擎**：`scripts/adtte_derive.py` 已提供 ADTTE 独立派生（事件编码命中 → EVENT=1，否则按最后可用日期审查），但尚未并入 `adam_build.py` 主引擎（`--datasets ADTTE` 仍打印 `[跳过]`）。
- **U6 Define-XML 可追溯元数据导出**：XPT 导出已落地（`xport_export.py`，SAS Transport v5/v8），Define-XML v2.1 元数据（`def:Subclass` 区分 BDS/OCCDS）尚未导出。
- **U5 TRACE/DERIVATION 元数据变量**：当前仅有 `SRCDOM`/`SRCSEQ` 溯源列 + 规格驱动输出的 `TRACE` 列；ADaMIG 要求的完整 traceability 变量待补齐。
- **L2/L3 自检门控落地**（v0.4.3 蓝本，见 `references/sdtm_to_adam_validation_bench.md`）：L2 结构匹配 spec 门控（`--validate-structure`）与 L3 断言集按域配齐（对标 AI-201 5 域 13 断言基线）待实现。

**版本**：v0.4.3 ｜ **更新**：2026-10-08 ｜ **License**：MIT ｜ **档位**：C（本地·不出域）
