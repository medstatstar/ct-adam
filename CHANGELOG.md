## 0.6.0 (2026-10-18) · §22 AI 生成资产治理全量落地（CDISC 2026 源码深挖 P0/P1）

来源：CDISC 2026 AI Challenge 唯一开源投稿（Appsilon cdisc-case-1 + Mediforce）源码深挖
（`ct-base/references/cdisc2026_ai_challenge.md`）+ ct-sdtm v2.4.0 同款治理改造平移。

- **§22.4 版本 pin（P0-1，🔴→🟢）**：新增 `references/adam_version_pin.json`（ADaMIG v1.1 /
  adamct-2026-09-26 / Define-XML 2.1，对齐 ct-base `artifact_version_pin.schema.json`）；
  构建完成自动写出 `build_manifest.json`（版本 pin 快照 + `processDefinitionVersion` 组合指纹
  `ct-adam@0.4.0|adamig@1.1|pin@2026-10-18` + datasetsWritten + SDTM 输入）。
- **§22.3 可复现性自检（P0-2）**：`adam_build.py --repro-check` 重跑推导与现存 `adam_*.csv`
  逐 cell 比对（与 ct-sdtm `repro_check` 同构；检出差异退出码 1，envelope 写 `--repro-report`）。
  冒烟：PASS identical=3 / 篡改 AVAL 后 FAIL 检出、退出码双向正确。
- **§22.3 溯源接线（P0-3）**：构建完成自动调用 `traceability.py` 产出 `traceability.csv/json`
  （`--no-traceability` 可关）；同时修复 traceability 对内存 dict rows 的 int `.strip()` 缺陷
  （原设计仅消费 CSV 全 str，接线后 10 处 `str()` 包裹，CSV 路径行为不变）。
- **§22.3 L5 语义断言集（P1-2，🟡→🟢）**：新增 `scripts/adam_assert.py`——记录级 A01（ADSL
  1 rec/subject）/ 变量级 A02（必备变量在位）/ 业务规则级 A03–A10（SAFFL⇒TRTSDT、BASE=ABLFL
  时点 AVAL、CHG=AVAL−BASE 容差 1e-9、PCHG、ABLFL 唯一性、TRTEMFL 窗口、ADTTE CNSR/EVNT、
  ASEVN 映射）+ 锚点 spot-check（`--anchor`，GxP-Agent 浮点容差经验）。基线记录 CHG 缺失按
  ADaMIG 惯例判 WARN 非 FAIL。冒烟 9 PASS + 1 WARN + 1 故意 FAIL 锚点正确抓到。
- **§22.5 AI 建议裁决清单（P1-1，🟡→🟢）**：新增 `scripts/ai_suggestion_adjudicate.py`——
  AI 产出强制 `decision=PENDING`（禁止 AI 代判），人工 `--adjudicate ID:APPROVED|REJECTED
  --adjudicator`（ALCOA+ actor + 时间戳），basis 为强制字段（无 basis 校验报错），原子写。
- **main 重构**：推导核心抽 `_run_build()`（main/preview/repro_check 三路共用），
  `sys.exit(main())` 修复 repro-check FAIL 退出码被丢弃缺陷；preview 统计走同一推导路径。
- **回归**：pytest 142 passed / 2 skipped；SKILL.md §22 表同步纠偏（22.2/22.3/22.4/22.5/22.6 →🟢）。

## 0.5.0 (2026-10-17) · Q2 CDISC CORE 官方规则校验轨（可选外置）

- **scripts/core_validate.py（新增）**：CDISC CORE（cdisc-rules-engine）可选外置校验轨。
  `--adam-dir <xpt>` 真跑 ADaMIG 开源规则（CORE 仓库自带 `resources/custom_adam_rules/`
  605 条 AD 规则，规则 ID ADxxxx），可选 `--define-xml` 联动元数据一致性检查。
  - wrapper 纯 stdlib 零硬依赖；CORE 本体装隔离 venv（`~/.workbuddy/tools/cdisc-rules-engine`，
    最新 main 746f931 / 引擎版本 0.11.0，Python 3.12 专用 venv）。
  - **C 档合规**：validate 走本地缓存全程离线、受试者级数据不出域；联网仅在维护操作
    `update-cache`（密钥经 ct-base/config/secrets DPAPI 解密注入环境变量，不落盘）。
    注：CDISC Library CT 包为会员内容（个人账号 401），但缓存随仓库自带（至 2025-03-28），
    规则轨不受影响；ADaM 开源规则亦不受影响。
  - **优雅降级**：CORE 缺失/执行失败 → `[TBC]` + exit 3，主流程不阻断；`--check-only`
    供 `--validate` 钩子探测。
  - 输出 `CORE_report.json/.md`（meta + summary + findings，对齐 p21_check 风格）+ 保留
    CORE 原生报告；退出码：0 无命中 ｜ 2 命中 issue ｜ 3 CORE 不可用。
  - tests/test_core_validate.py 18 项（合成报告零真跑依赖），既有测试零退化
    （test_spec_drive 既有 UNC 路径白名单失败为环境问题，与本次无关）。

## [0.4.5] — 2026-10-16 · I-1~I-4 质量门控与合规强化（Pinnacle 21 校验 / Define-XML / 规则注册表 / 治理）

基于《CT-ADAM深度优化与改进方案》，按 I-1~I-4 四迭代落地质量门控与递交合规能力（全部纯 Python、零依赖、零联网，C 档红线不变）：

### I-1 (P0-1 / P0-2) · Pinnacle 21 ADaM 校验引擎 + Data Fitness Score
- `scripts/p21_check.py`：对齐 Pinnacle 21（Certara）ADaM 规则库（456 条，本地静态只读快照）；七类结构化检查器（missing-entity / null-check / flag-domain / flag-consistency / duplicate / varname-format / label-length；label-length 本地无元数据故不执行）；按 FDA/PMDA/NMPA 市场裁剪；输出违规 JSON + Data Fitness Score（Reject-10/Error-3/Warning-1，单规则封顶 20，A/B/C/D 定级）。
- `references/pinnacle21_validation_rules/{ADaM,SDTM,Define-XML}.json` + `README.md`：从 Pinnacle 21 / CDISC CORE 复制注入，自包含。
- `tests/test_p21_check.py` 23 例全通过。

### I-2 (P1-1 / P1-2 U4) · Define-XML v2.1 导出 + ADTTE 并入主引擎 + SDTM 输入预检
- `scripts/define_xml.py`（P1-1）：导出 Define-XML v2.1（`def:Subclass` 区分 BDS/OCCDS；内置 ADAM 标签表 + 回退变量名；T1 自校验 OD0001/OD0022/DD0006）。`tests/test_define_xml.py` 12 例。
- `scripts/adam_build.py`（U4）：ADTTE 并入主引擎 `--datasets ADTTE`，新增 `--validate` 钩子串联 P0-1（Reject 未清零退出码 2）。
- `scripts/sdtm_preflight.py`（P1-2）：输入侧 SDTM 预检（缺失源 / SEQ 唯一 / ISO 日期 / 必填非空；规则执行 234/566，Reject 级阻断退出码 1）。`tests/test_sdtm_preflight.py` 11 例。

### I-3 (P1-3) · 研究级验收报告
- `scripts/study_report.py`：四段式验收报告（数据集统计 + 内部契约验收 + P21 校验 + EXECUTION BLOCKER 门控），复用 `rule_contract` 与 `p21_check`。`tests/test_study_report.py` 4 例。

### I-4 · 规则注册表统一 / 血缘×规则挂接 / TCM 扩展 / 治理 / 文档同步
- `scripts/build_rule_registry.py` + `references/rule_registry.json`（P2-1）：统一注册表（456 P21 + 30 内部契约，schema 参考 CDISC CORE YAML）。
- `scripts/metadata_lineage.py`（P2-2，`.new` 替换）：变量节点挂接 P21 规则索引（schema 升 1.1）；域级适用 + 变量名 message 命中两级。
- `spec/adam_spec_tcm.yaml` + `references/tcm-variables.md`（P2-3）：TCM 中医扩展包（SYNDTYPE/SYNDSCORE/SYNDEFF/TMHIST/FORMULACD + SYNDCHG）。
- `scripts/refresh_p21_rules.py`（P3）：规则库增量刷新；默认只打印流程、绝不联网；显式 `--fetch` 本地复制并重新生成注册表（写保护时回退 `.new`）。
- `references/core_oracle_divergence.md` + `tests/test_core_oracle.py`：与 CDISC CORE 的分歧登记簿（CORE 未安装则框架测试 skip，绝不进入运行时路径）。
- 文档同步：`SKILL.md` / `AGENTS.md` / `README.md` / `README_zh-CN.md` / `references/units.md` / `CHANGELOG.md`（U4 / U6-Define-XML 状态修正 + 全量能力登记）。

### 测试
- 本轮新增 62 例（p21 23 / define_xml 12 / sdtm_preflight 11 / study_report 4 / core_oracle 6(2 skip) / refresh 6）；`tests/test_metadata_lineage.py` P2-2 无回归。
- 注：`tests/test_spec_drive.py` 15 例在共享盘 UNC 路径（含 `$`）被 `spec_drive.py` 路径安全正则拦截，属环境 artifact，本地路径正常运行——与本轮改动无关。

# CHANGELOG · ct-adam

## [0.4.4] — 2026-10-08 · 一手原文深读升级：三层自检 → 五级评测 + DAG 节点型提示 + QC Trace Tree（/ct-update 文献驱动落地）

- `references/sdtm_to_adam_validation_bench.md` 重写升级（情报源公众号二手 → arXiv/PharmaSUG 一手原文）：
  - 三层断言 → **五级评测**（L1 Routing / L2 Code Quality / L3 Execution / L4 Structural Match 含 Struct% 公式 / L5 Value Match），补 L5 锚点值 spot-check 与浮点容差经验（失败分布：舍入类 + 复杂条件类）；
  - 补 **12 条 ADaM-IG 派生断言**三分类（记录级/变量级/业务规则级）；
  - 新增 **DAG 七类节点提示模板**（INGEST/MERGE/DERIVE/DERIVE_DATE/VALIDATE/METADATA/EXPORT）+ schema introspection（+42.9pp 消融证据）+ 反幻觉硬指令（+10.2pp）+ 条件重试 ≤2（traceback 拼回、部分工件保留可续跑）；
  - 新增 **QC Trace Tree 模式**（138 节点/11 歧义前置标记实践）——歧义清单导出联动 ct-statrev spec 澄清项；
  - 新增 §5 指向 ct-base 的 CDISCPilot01 黄金回归夹具。
- 纯参考文档变更，引擎代码零改动。

## [0.4.3] — 2026-10-08 · SDTM→ADaM 三层自检评测蓝本（公众号情报周报落地）

- 新增 `references/sdtm_to_adam_validation_bench.md`：三层断言模型（L1 程序可执行 / L2 结构匹配 spec / L3 数据值正确，源自 GxP-Agent/CDISC-Bench, arXiv:2608.16890）+ 独立 QC 程序比对模式（PharmaSUG 2026 AI-201：按规格与源数据生成独立检查程序与生产结果比对，5 域 13 断言基线）。
- SKILL.md：§6 测试与验证补三层自检条目；§10 方法论参考列表登记新文档；§11 新增「L2/L3 自检门控落地」待办（`--validate-structure` 门控与断言集按域配齐）。
- 纯增量参考文档，引擎代码零改动；回归 34 用例全通过。

## 归档记录 (2026-10-08 · 架构整理)

- 根目录规划草稿 `AI_ADAM_GENERATION_DRAFT.md`（DRAFT 状态、未立项，88 行）归档至 `_archive/`——属立项前参考材料，不属技能运行资产；立项时从 `_archive/` 取用。

## [0.4.2] — 2026-10-08 · 架构整理：文档失真修复 + 单一真源收口

纯文档修复，代码零改动：

### 修正（文档失真）
- **U4 ADTTE 状态失真**：`scripts/adtte_derive.py` 已于 2026-08-29 落地（独立 CLI、纯本地），但 `references/units.md` / SKILL.md §3 / AGENTS.md 三处均误写「U4 未实现」。三处同步修正：U4 = 独立辅助脚本已落地（未并入 `adam_build` 主引擎）；SKILL.md §5 补 `adtte_derive.py` CLI 用法。
- **U6 XPT 状态失真**：`references/units.md` 落地状态表仍写「U6 ⬜ 未实现（当前仅 CSV）」，与 v0.3.1 已完成的 `xport_export.py` 矛盾。修正为 ✅ v0.3.1（Define-XML 元数据导出仍待补）。

### 结构
- SKILL.md §11「P0 升级状态」内嵌完整版本历史（v0.1.1–v0.4.1）与 CHANGELOG.md 双轨 → 历史条目改为单行指针（单一真源归 CHANGELOG.md），保留仍活跃的「待补缺口」清单（U4 并入主引擎 / U6 Define-XML / U5 TRACE/DERIVATION 元数据）。
- CHANGELOG.md 补录缺失的 [0.2.0] 条目（自 SKILL.md §11 迁入，历史日期原样保留）。
- AGENTS.md：标题版本 v0.1.0 → 对齐当前；原子任务状态表同步（U6 XPT ✅ / U4 辅助脚本）；补 K1–K4 SDD 三件套 + ADRS 能力一句话地图。
- `out/.tmp_spec_test` 空临时目录清理。

## [0.4.1] — 2026-10-08 · K4 Metadata Lineage + Change Impact Analysis（P1）

对应 ct-update 升级项 **K4**（PharmaSUG 2026 AI-278 §八「Metadata 血缘网络」），并**合并原 [D] 可追溯性元数据（P2 → 升 P1）**：

### 新增
- `scripts/metadata_lineage.py`：从 `pseudocode.py` 的 `DERIVATION_RULES`（K1 单一真源）构建**变量级有向依赖图**：
  - 边类型：SDTM 源列 → ADaM 变量（派生来源，解析规则 `inputs`）、ADaM 变量 → ADaM 变量（内部依赖，来自 `dependencies` + `inputs` 中 ADaM 变量）、ADaM 变量 → TFL（下游消费映射 `ADAM_TFL_CONSUMERS`）。
  - `--emit`：导出血缘中间表示（默认 JSON；`--out` 以 `.md` 结尾输出人读 Markdown）。种子版覆盖 4 数据集 104 变量。
  - `--impact <实体>` / `--impact-dataset <数据集>`：**变更影响传播**（传递闭包）——改某 SDTM 源列 / ADaM 变量 / 整个数据集，给出受影响的全部 ADaM 变量与下游 TFL（例：`LB.STRESN` → AVAL→BASE→CHG→PCHG→TRACE + 5 个 TFL）。
  - `--upstream <变量>`：**上游血缘追溯**——某 ADaM 变量由哪些 SDTM 源列 / 中间 ADaM 变量推导（例：`ADLB.CHG` ← LB.STRESN/ORRES/DTC/BLFL/USUBJID + AVAL/BASE/ADT/PARAMCD）。
- SKILL.md §3.6「元数据血缘与变更影响传播」+ §5 CLI 用法。

### 设计说明
- 与运行时 `TRACE` 列（[D] 起点）互补：TRACE 是逐行运行时溯源，血缘图是静态可计算的变量级依赖网络；二者分别回答「这一行怎么来的」与「改 X 会影响谁」。
- 裸 token 解析采用保守策略：仅接受已登记 ADaM 变量或常见 SDTM 列名，常量/中文描述不产生噪声边。
- 纯标准库、零联网（C 档红线不变）；口径以 ADaMIG v1.1 / SAP 为准（⚠️ 官方核实）。

### 测试
- `tests/test_metadata_lineage.py` 新增 10 例（图构建 / 源列解析 / 内部依赖 / 传递闭包 / 数据集级展开 / 未知实体报错 / emit 结构）→ 全库 **64 例 unittest 全通过**。

## [0.4.0] — 2026-10-08 · PharmaSUG 2026 AI-278 P0 三项全落地（K1+K2+K3 · SDD 三件套）

对应 ct-update 升级项 **K1 / K2 / K3**（参考 PharmaSUG 2026 AI-278 SpecMaster/ACIRA 的 SDD 方法论，仅取思路、不照抄代码、纯本地零联网）：

### 新增
- **K2 Business Rule Contract（业务可审验收层）**：
  - `references/adam_rule_contracts.yaml`：按 ADSL/ADAE/ADLB/ADVS 组织的**声明式验收规则** + **边界用例夹具**，是推导结果「什么算正确」的可执行定义。
  - `scripts/rule_contract.py`：契约验收执行器。规则类型含 `value_in` / `implies` / `equals_var` / `unique_flag` / `missing_link` / `flag_coverage`；边界夹具喂最小 SDTM 跑确定性引擎并断言期望派生值。`--self-test` 跑内置套件、`--adam-dir` 做研究级验收，error 级失败退出码 1（CI 友好）。
- **K3 确定性优先 + LLM 受控兜底**：
  - `scripts/llm_fallback.py`：把「何时走确定性引擎、何时才需 LLM」显式化为边界清单与受控入口。`classify_task()` 路由、`run_deterministic()` 默认本地引擎、`request_llm_handoff()` 受控交接（**C 档红线：绝不发起外部联网调用**）。
  - SKILL.md §3.5「确定性优先边界清单」：确定性覆盖范围 + LLM 适用条件清单。

### 变更
- `adam_build.py`：`LB_COLMAP` / `VS_COLMAP` 日期别名补充通用 `dtc`（契约夹具用通用列名更可读，兼容既有 SDTM 列名）。

### 设计要点
- SDD 三件套收口：**人审 Spec（spec_drive）/ Pseudocode（K1）/ Contract（K2），不审代码**——对齐 AI-278 核心观点。K3 把「确定性优先、LLM 仅作受控兜底」固化，避免对 LLM 的过度依赖与涉密数据出域。
- 规则与边界均绑定 `adam_build.py` 真实实现；SAP/ADaMIG 口径以 `⚠️ 官方核实` 标注，不冒充申报可用。

### 验证
- `tests/test_rule_contract.py`（5 例）：自测全过、各规则求值器对违规正确判失败、study-verify 对越界数据报错。
- `tests/test_llm_fallback.py`（7 例）：确定性/LLM 路由、边界清单完整、受控交接不联网、确定性 dispatch 封装。
- 全库 **54 例 unittest 全通过**（原 42 + K1 8 + K2 5 + K3 7）。

## [0.3.3] — 2026-10-08 · K1 Pseudocode 中间层（v0.4.0 P0 轨道首项，源自 PharmaSUG 2026 AI-278：SDD / Pseudocode 中间层）

对应 ct-update 升级项 **K1**（参考 PharmaSUG 2026 AI-278 SpecMaster/ACIRA 的 Pseudocode 中间层思路，仅取思路、不照抄代码、纯本地零联网）：

### 新增
- `scripts/pseudocode.py`：**推导伪代码中间表示（Structured Pseudocode）** 模块。
  - `DERIVATION_RULES` 注册表（单一真源）：以 `(dataset, variable)` 为键，逐变量编码推导语义——类型(kind)、源域、输入、依赖、逐步伪代码、基线规则、时间窗、缺失处理、ADaMIG 溯源。种子版覆盖 ADSL/ADAE/ADLB/ADVS 全部核心变量（分析集标志、年龄分组、治疗组回挂、基线/变化/访视、治疗期/首次发生标志、相对日 ADY、参数化等），严格对齐 `adam_build.py` 引擎实现（`build_adsl` / `build_adae` / `_build_bds_domain` / `_select_baseline` / `_ady` / `_age_bucket`），避免伪代码与引擎脱节。
  - `emit_pseudocode(spec)`：从 spec 编译中间表示（未登记变量自动降级占位，保证对 spec 始终完整）。
  - `render_markdown(pc)`：渲染人读 Markdown，供业务/统计人员审阅「什么算对」。
- `scripts/spec_drive.py` 新增 `--emit-pseudocode`：把 spec 驱动的推导逻辑导出为可审核 JSON（配合 `--out` 落盘；`.md` 结尾输出人读 Markdown）。可与 `--validate` 串联。

### 设计要点
- 定位：YAML/JSON spec → **Structured Pseudocode** → 确定性引擎(adam_build) → ADaM 数据集 之间的「可审核中间表示」桥梁。对齐 AI-278 核心观点「人审核的是 Spec 不是代码」。
- SAP 口径（安全集/ITT/FAS/PPS 定义、随访窗上限、访视归窗、MedDRA 编码等）在注册表中以 `⚠️ 官方核实` 明确标注，不冒充申报可用。
- 本模块也是未来 **K2 Business Rule Contract**（验收规则层）与 **K4 Metadata Lineage**（变量级血缘）的数据底座。

### 验证
- `tests/test_spec_drive.py` 新增 `TestPseudocodeEmit`（8 用例）：数据集齐全、无未登记占位、schema 正确、SAFFL/BASE/ADY 推导语义忠实、SAP 口径标 ⚠️、Markdown 可读。
- `C:\Tools\anaconda3\python.exe -m unittest discover -s tests` → **42 用例全通过**（19 引擎 + 15 规格驱动 + 8 伪代码）。
- ⚠️ 官方核实项：伪代码中的分析集/基线/访视窗等口径以 SAP 与 ADaMIG v1.1 官方原文为准，本引擎不替代申办方对口径的确认。

## [0.3.2] — 2026-10-07 · GH 升级（G+H）：规格驱动（spec-driven）声明式派生

对应 ct-update 周检的 ct-adam 升级项 **G / H**（参考对标，仅取声明式思路、不照抄代码、纯本地零联网）：
- **G** → NovoNordisk-OpenSource/mighty.metadata：用 YAML 管理 / 描述 CDISC ADaM 数据集规格。
- **H** → elong0527/yamaa：用 YAML 声明式描述 CDISC 映射（mapping）/ 派生（derivation）/ 数据 schema。

### 新增
- `scripts/spec_yaml.py`：零依赖 YAML 子集解析器（块式缩进：映射 / 嵌套映射 / 标量序列 / 映射序列）。若运行环境已装 PyYAML 则优先用其解析，否则回落内置解析器。
- `spec/adam_spec_sample.yaml`：可直接改写的样例规格（ADSL / ADAE / ADLB / ADVS）。
- `scripts/spec_drive.py` 新增 `--derive` 端到端模式：用规格驱动 `adam_build` 引擎派生 ADaM（`derive_from_spec()`）。

### 变更
- `scripts/spec_drive.py` 规格加载由「仅 JSON、显式拒绝 YAML」升级为 **JSON / YAML 双格式**（`load_spec` 按扩展名路由；非 `.json` 但内容形似 YAML 时亦尝试 YAML 解析）。`SpecError` 统一迁至 `spec_yaml`。
- `derive_from_spec` 把变量集（`fields`）、源列别名（`colmap`，与引擎默认合并、spec 优先）、PARAMCD 白名单（`params`）外置为规格：改规格即可增删参数 / 改映射 / 裁剪输出字段而**无需改引擎源码**，输出保留可追溯 `TRACE` 列。引擎恒产出完整默认字段集，最终按规格字段白名单投影。

### 修复
- `scripts/adam_build.py`：`DATASET_FIELDS` 前向引用了其后定义的 `ADTTE_FIELDS`，导致 `import adam_build` 抛 `NameError`（连带 CLI 与回归测试全部无法导入）。已将 `ADTTE_FIELDS` 定义上移至引用之前。

### 验证
- `tests/test_spec_drive.py`（新增 15 用例）：YAML 子集解析器、JSON/YAML 规格加载与校验、`derive_from_spec` 端到端（字段裁剪 / colmap 合并 / PARAMCD 白名单 / 按规格投影 / TRACE 存在）。
- `C:\Tools\anaconda3\python.exe -m unittest discover -s tests` → **34 用例全通过**（19 引擎 + 15 规格驱动）。
- ⚠️ 官方核实项：规格驱动的变量集 / 映射 / PARAMCD 白名单在申报前须对照 ADaMIG v1.1 与方案 SAP 复核；本引擎不替代申办方对分析集与参数口径的确认。

## [0.3.1] — 2026-08-29 · 规范对齐（ct 家族 BASE §16 发布检查）
- 对齐 ct-base 发布规范：frontmatter 双语/分隔符、README 双语互链与品牌块（logo / 联系作者 / 保密声明）、ignore 双份同步、措辞红线（§16.6 零出域表述）。

## [0.3.0] — 2026-08-10 · P0-A：BDS / OCCDS 的确定性 Python 推导（U3 落地）

- `scripts/adam_build.py` 新增 `build_bds(adsl, ae=None, lb=None, vs=None)`：从 ADSL + SDTM 事件级源域推导 **ADAE（OCCDS）/ ADLB / ADVS（BDS）**，零外部依赖、确定性、可复现。
  - BDS（ADLB/ADVS，`_build_bds_domain`）：`PARAM` / `PARAMCD` / `PARAMN` / `AVAL` / `AVALC` / `AVISIT` / `AVISITN` / `ADT` / `ADY` / `ABLFL` / `BASE` / `BASEC` / `BASETYPE` / `CHG` / `PCHG` / `ANRIND` / `ANL01FL` / `SRCDOM` / `SRCSEQ`。
  - OCCDS（ADAE，`build_adae`）：`ASTDT` / `AENDT` / `ADY` / `TRTEMFL` / `ASEV` / `ASEVN` / `AOCCFL` / `AOCCSFL` / `AOCCPFL` / `ANL01FL`，并保留 `AESTDTC` / `AEENDTC` 源值以满足可追溯性。
  - 基线判定实现 `references/baseline-extraction.md` PART A §1–§4 的优先级：上游 `--BLFL/--LOBXFL` > 首次给药日当天或之前的最后一个非缺失值 > 基线缺失（严禁以给药后值顶替）；`CHG` 仅后基线记录填充，`BASE=0` 时 `PCHG` 留空。
  - 日期解析拒绝部分日期（仅年 / 年月），不做隐式填补；`ADY` 无第 0 天。
- 新增辅助基元 `_is_number` / `_resolve` / `_derive_paramcd` / `_parse_date` / `_ady` / `_num` / `_round`，与 `ct-sdtm/scripts/sdtm_build.py` 同源命名，避免跨技能硬依赖。
- CLI 增量兼容：`--datasets` 现真正生效（`ADSL,ADAE,ADLB,ADVS`），新增读取 `sdtm_lb.csv` / `sdtm_vs.csv`，写出 `adam_adae.csv` / `adam_adlb.csv` / `adam_advs.csv`；**默认值仍为 `ADSL`，既有调用的输出与统计行零变化**；请求未实现数据集（如 ADTTE）只打印 `[跳过]` 不中断。
- `tests/test_adam.py` 新增 `TestBds`（15 个用例）：ABLFL 唯一性、BASE 恒定性、CHG 基线留空、PCHG 除零保护、基线标志优先级、无法判定基线时的缺失传播、多参数/多受试者分组、非数值结果、TRTEMFL、首次发生标志、日期解析与 ADY 边界、写出回读。合计 19 用例全通过。
- 下游联调：`ct-tlf` 的 `build_ae_listing()` / `build_forest_data()` 可直接消费本次产出的 ADAE / ADLB。
- 登记：`references/units.md` U3 标记 ✅ 并新增「落地状态」表；`SKILL.md` §4 / §5 / §11 同步。
- ⚠️ 官方核实项（已在代码内就地标注）：OCCDS 上的 `PARAM/PARAMCD/AVAL` 参数化约定、`TRTEMFL` 未含随访窗上限、无访视列时 `AVISIT` 的时序兜底派生、MedDRA 编码不自动生成。

## [0.2.0] — 2026-08（介于 0.1.1 与 0.3.0 之间） · P0：真实实现（Python 确定性引擎 + 回归测试）

- 默认引擎由「生成含 `# TODO` 占位的 R 代码」改为**确定性 Python 推导引擎** `scripts/adam_build.py`（零依赖、可复现），真实推导 `build_adsl(dm, ex, ae)`（U2 ADSL：SAFFL/RANDFL/COMPFL/ITTFL/FASFL/PPSFL/AGEGR1/TRT01P/A + 时间线）；R/admiral（`scripts/templates/adam_basic.R`）转为可选增强（需专科扩展或严格 CDISC 校验时使用）。
- 回归测试 `tests/test_adam.py`（TestAdam：分析集划分、年龄分组、治疗组透传、时间线逻辑）。
- 作为 C/D 档 8 技能 P0 升级的**样板**。

## 0.1.1 (2026-08-03) · 命名统一：中英文显示名对齐 ct 家族规范（英文统一 `Clinical Trial` 前缀，中文统一「临床试验」前缀；ct-advisor 定为「临床试验总顾问 / Clinical Trial Chief Advisor」）

## [0.1.0] — 2026-08-02

- 初始脚手架落地（C 档·本地·不出域）。
- SKILL.md：frontmatter 双语 + 正文中文（C/D 档不发布，按 ct-base/BASE.md §4 豁免双语正文）。
- 原子任务单元 6 个（U1–U6），登记于 `references/units.md`。
- 技术栈锁定 `admiral`（核心）+ `metacore`/`metatools` + `xportr` + `haven`；版本基线 ADaMIG v1.1 主用 + Define-XML v2.1。
- 安全模型：默认 `network: none`、SAFE PREVIEW 默认、r_libs 输入校验 + 输出脱敏。
- 交付脚本：`scripts/adam_build.py`（Python 调度入口）+ `scripts/templates/adam_basic.R`（R 模板）。
- 复制 ct-base 共享件：r_libs.py / i18n.py / language_policy.md / report_template.md。
- C 档橙档 icon（#F08C00 / 描边 #FBE0B8）。
- 同步 BASE.md §1 / §1.5 / §9（规划中 → 已落地）。

## [Unreleased] 模板 API 回填（R 包联调验证）
- scripts/templates/ct-adam_basic.R：将联调 harness（8/8 PASS）验证过的真实 pharmaverse API 回填，修正静态模板中与真实包不一致的写法（如 admiral::vars→rlang::exprs、officer 写出用 print 泛型、datasetjson 两步构造、mmrm::fit_mmrm 公式与 weights、haven::write_xpt 多域导出等）。
