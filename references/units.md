# ct-adam 原子任务单元（references/units.md）

> 依据 ct-base/BASE.md §6 单元 schema。每单元 5 字段：输入 / 输出 / 依赖 / AI 自治度 / 组合接口。
> AI 自治度：⬛ 全自动 ｜ 🟨 半自动(需确认) ｜ ⬜ 辅助。

| 单元 | 输入 | 输出 | 依赖 | AI 自治度 | 组合接口 |
|---|---|---|---|---|---|
| **U1 读取 SDTM** | 经 ct-sdtm 的合规 SDTM（.xpt） | 源域数据（DM/EX/AE/LB/VS…） | 无 | 🟨 | → U2 |
| **U2 构建 ADSL** | SDTM（DM/EX…） | 受试者水平分析数据集（治疗、人群标志、基线） | U1 | 🟨 | → U3 / U4 |
| **U3 BDS / OCCDS** ✅ | ADSL + SDTM AE/LB/VS | ADAE（OCCDS）/ ADLB / ADVS（BDS），含 PARAM/PARAMCD/AVAL/AVISIT/ABLFL/BASE/CHG/PCHG/ADY/TRTEMFL | U1 / U2 | 🟨 | → ct-analysis / ct-tlf |
| **U4 ADTTE** 🟨 | 时间-事件端点 | 生存分析就绪数据集（`scripts/adtte_derive.py` 独立 CLI；未入 `adam_build` 主引擎） | U1 | 🟨 | → ct-analysis |
| **U5 推导变量** | 基线 / 变化值 / 分析标志 / 合并期 | 衍生变量 + 可追溯性（ADaM IG 要求的 traceability） | U2 / U3 / U4 | 🟨 | → U6 |
| **U6 导出 XPT + 可追溯元数据** | 合规 ADaM | .xpt + traceability 元数据 | U5 | 🟨 | → ct-analysis / ct-tlf / ct-csr |

## 落地状态（Python 确定性引擎，`scripts/adam_build.py`）

| 单元 | 状态 | 入口函数 | 回归测试 |
|---|---|---|---|
| U2 ADSL | ✅ v0.2.0 | `build_adsl(dm, ex, ae)` | `tests/test_adam.py::TestAdam` |
| U3 BDS / OCCDS | ✅ v0.3.0 | `build_bds(adsl, ae, lb, vs)` → `build_adae` / `_build_bds_domain` | `tests/test_adam.py::TestBds` |
| U4 ADTTE | 🟨 独立辅助脚本已落地 v0.3.1 期（`scripts/adtte_derive.py`，独立 CLI：事件编码命中 → EVENT=1，否则按最后可用日期审查）；**未并入 `adam_build` 主引擎**（`--datasets ADTTE` 仍打印 `[跳过]`） | `scripts/adtte_derive.py` CLI | — |
| U5 推导变量 | 🟨 部分（BASE/CHG/PCHG/ABLFL/ADY + SRCDOM/SRCSEQ 溯源列已落地；TRACE/DERIVATION 元数据待补） | 同 U3 | 同 U3 |
| U6 XPT 导出 | ✅ v0.3.1（`scripts/xport_export.py`，SAS Transport v5/v8 + `--labels` 变量标签；**Define-XML v2.1 元数据导出仍待补**） | `scripts/xport_export.py` CLI | — |

## 设计要点

- **U2 优先包装 `admiral`**：ADaM 推导旗舰，模块化、非黑箱；覆盖 ADSL / BDS / OCCDS / ADTTE。专科扩展（onco/neuro/vaccine…）首版先通用域 + 1 个试点。
- **U3 基线语义单一真源**：ABLFL / BASE / CHG / PCHG 的判定规则以 `references/baseline-extraction.md` PART A §1–§4 为规范来源，代码注释回指该文件，避免规则在代码与文档间漂移。
- **U5 可追溯性**：ADaM 强制要求 `TRACE` / `DERIVATION` 类变量记录来源与推导逻辑，便于监管审阅与审计。
- **U6 Define 适配**：Define-XML v2.1 的 `def:Subclass` 区分 BDS / OCCDS，导出元数据时对齐。

## 开放问题

- therapeutic-area 扩展包（onco/neuro/vaccine…）初始覆盖哪些？建议先通用域（ADSL/BDS/ADTTE）+ 1 个专科试点。
- estimand 框架（ICH E9(R1)）是否纳入首版？
