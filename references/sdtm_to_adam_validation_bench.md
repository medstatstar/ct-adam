# SDTM→ADaM 五级自检评测基准（v0.4.4 原文深读升级版）

> 来源（一手原文深读）：① GxP-Agent: Process-DAG Topology for Reliable Clinical Trial Programming with LLM Agents（arXiv:2608.16890，2026-05-13）——CDISC-Bench 五级评测 + 15 节点 ADSL DAG + 消融五连；② PharmaSUG 2026 AI-201《Eliminating QC Programming Duplication Through Claude AI-Assisted Independent Code Generation》（Jaime Yan & Jason Zhang，doi:10.5281/zenodo.22182922，配套代码 github.com/yanmingyu92/ai-qc-code-generation，MIT）——QC Trace Tree / 22 条 SOP 规则×7 类审查 / 13 项属性断言
> 深读报告：reports/paper_intel_2026-10-08.md（2026-10-08 /ct-update 三文献深读）
> 对应 ct-adam 改进：v0.4.3（首轮蓝本）→ v0.4.4（五级评测 + DAG 节点型提示 + QC Trace Tree）
> 定位：**自检评测设计蓝本**，供后续为派生产物增加回归门控时直接复用；不改现有引擎行为。

## 1. 五级评测模型（v0.4.3 三层 → v0.4.4 五级，CDISC-Bench 原文分层）

| 级 | 名称 | 度量 | 现有 ct-adam 覆盖 | 落地候选 |
|----|------|------|-------------------|----------|
| **L1** | Routing | 是否选对流程 DAG 与 skills（ADSL vs BDS vs OCCDS 路由） | units.md 单元路由隐含 | 路由结果记录到 run manifest |
| **L2** | Code Quality | 生成代码用包/函数/惯用法是否正确 | — | 静态审查（借 AI-201 的 22 规则×7 类模式） |
| **L3** | Execution | 代码在目标环境跑通、零异常 | `adam_build.py` 主流程天然保证 | 已覆盖（引擎化产出） |
| **L4** | Structural Match | 输出含正确的记录与变量；结构匹配率 `Struct% = |output_vars ∩ GT_vars| / |GT_vars| × 100` | `spec_drive.py` 投影部分覆盖 | `--validate-structure` 门控：逐列比对 spec 变量清单（缺失/多余/类型不符 → Error） |
| **L5** | Value Match | 计算值与独立真值一致 | `rule_contract.py`（K2 契约）覆盖主体 | 扩充契约断言 + **锚点值 spot-check**（见 §2） |

**判定顺序**：L3 不过即停；L4 Error 级失败阻断导出；L5 断言失败逐项列出差异供人工复核。

## 2. L5 锚点值 spot-check 与 12 条 ADaM-IG 断言

- **锚点值 spot-check**（GxP-Agent 实践）：选定少量可预计算的锚点做快速回归——如 placebo 组人数（86）、安慰剂组平均年龄（75.21）、ITT 人数（254）。ct-adam 落地形态：`rule_contracts.yaml` 中加 `anchor:` 段（变量 + 期望值 + 容差），契约报告优先输出锚点结果。
- **Validation Gates 12 条 ADaM-IG 派生断言**（三分类，可映射到现有契约）：
  - **记录级**：1 rec/subject、期望行数；
  - **变量级**：必备 ADaM 变量在位且类型正确；
  - **业务规则级**：如 `SAFFL="Y" ⇒ TRTSDT 非缺失`。
- **L5 系统评测经验**（GxP-Agent 73.7% 列精确的失败分布）：失败集中在**浮点舍入**（BMIBL/HEIGHTBL——锚点断言须带容差而非精确相等）与**复杂条件**（COMP8FL/DCSREAS——多步条件需单列契约）；跨 run 低方差 = 系统性 spec 解释错误 → **定点修复对应派生规则**，而非加跑次数。

## 3. DAG 节点型提示模式（管线化时的工程蓝本）

GxP-Agent 把 49 变量生成拆为 15 节点拓扑（ingest → merge_dm → derive_* ×10 → validate → apply_metadata → export），每节点仅承担 2–5 个新变量。**消融证明**：拓扑裸奔 0% → +节点型提示 45.6% → +spec 全量 100%；schema introspection **+42.9pp**；反幻觉提示 **+10.2pp**；条件重试 **+9.7pp**。

**七类节点提示模板**（ct-adam 引擎按此注入上下文）：

| 节点类型 | 提示要点 |
|----------|----------|
| INGEST | 只保存主数据框 |
| MERGE | 直接加载 .xpt/.csv 源文件 |
| DERIVE | 节点专属推导模式 + spec 原文 |
| DERIVE_DATE | **反幻觉硬指令**：用基础日期函数，禁用易幻觉的库函数（原文案例：`use as.Date(), NOT admiral date functions`） |
| VALIDATE | 断言清单 + 期望值 |
| METADATA | 从 spec 应用 label/长度/类型 |
| EXPORT | 写最终传输文件 |

**配套机制**：
- **schema introspection**：每节点执行前探查上游产物列结构（列名/类型）注入上下文——原文证明该单项贡献 +42.9pp，是消除「错误列引用」的关键；ct-adam 落地即「上游 CSV/数据框列清单自动拼入派生提示」。
- **条件重试 ≤2**：失败节点的错误 traceback 拼回原 prompt 重试；重试耗尽跳过并保留已完成节点工件（部分可检视结果 + 逐节点日志 = 可定点修复续跑，对齐 GxP audit trail）。

## 4. QC Trace Tree 模式（AI-201 核心，歧义前置暴露）

- **Trace Tree**：代码生成**之前**先产出结构化推导层级（AI-201 实测 5 数据集 138 节点、**11 处歧义被前置标记**）——spec 的模糊点在写代码前暴露，而不是在比对差异时返工。
- **落地形态**：ct-adam 生成派生时同步产出 trace tree（节点 = 推导步骤，边 = 依赖，歧义节点打 `ambiguity` 标记 + 原文引文）；**歧义清单导出给 ct-statrev** 进入统计审阅的「spec 澄清项」——两技能联动接口。
- **Decision Router**：AI-201 用 4-gate 管线按数据集特征路由 QC 方式；对应 ct-adam 的 units 路由（ADSL/BDS/OCCDS/TTE）。
- **独立性合规**：生产流与 QC 流使用**隔离的 AI 实例**，人作为真正独立复核层——AI 承担的只是「第二个程序员」角色（与 ct-base 治理红线一致）。

## 5. 黄金回归夹具（CDISCPilot01）

FDA 公开试点提交 **CDISCPilot01**（254 受试者 ITT / ADSL 49 变量 / ADAE 1,191 记录 / ADLBC 7,778 记录，零 PII）是三篇文献共同的 ground truth 源。共享登记见 **ct-base `references/cdiscpilot01_regression_fixture.md`**；ct-adam 的 L4/L5 门控与回归测试优先用它做标准基线（连同 ct-synthdata 的合成基线双轨）。

## 6. 与家族其他技能的联动

- **ct-datacheck**（§3.1 CAVE-Onc 蓝本）：数据集层面的跨域矛盾检测在 SDTM/ADaM 上游完成；本技能五级自检聚焦「派生正确性」，互补不重叠。
- **ct-statrev**：Trace Tree 歧义清单 → 统计审阅 spec 澄清项（§4）；终点复现 = 统计层面的第二实现比对。
- **ct-synthdata**：合成 ADaM 作为 L4/L5 门控的固定回归基线。

## 7. 溯源与边界

- GxP-Agent（arXiv）与 AI-201（PharmaSUG + Zenodo DOI + GitHub）均为一手公开资料；本文档记录架构结论与断言分层，未搬运评测题集与代码。
- C 档红线不变：五级自检全部本地执行，零联网、零新增依赖。
