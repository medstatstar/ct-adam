# CDISC CORE 交叉验证 — 分歧登记簿与对齐声明

> **定位**：CDISC CORE 是 ct-adam P0-1 验收的**开发期 oracle**，仅用于本地比对自研检查器与
> CDISC 官方规则引擎的结果，**绝不进入运行时路径**（延续 K3 与 B 档零联网）。
> 本文件是方案 5.1「参考与治理策略」的落地载体：记录双跑比对的版本钉扎、分歧裁定与监控信号。

## 版本钉扎（可复现是 oracle 的全部价值）

| 项 | 钉扎值 | 说明 |
|---|---|---|
| CORE 引擎版本 | v0.8.1 | cdisc-rules-engine GitHub Releases；pin 当 oracle，不追新、不依赖 |
| CORE PyPI 包 | 0.17.1 | 库级集成（pandas DataFrame 直进）用此版本 |
| 规则库快照 | 2026 年初完成度 83% (1563/1880)；实施前核实 | cdisc-open-rules 的 YAML 规则 |
| 自研规则快照 | Pinnacle 21 Community ADaM.json（采集 2026-10-14） | ct-adam/references/pinnacle21_validation_rules/ |

今天通过的测试，明天必须以同样版本失败——版本钉扎 + 登记是强制纪律。

## 双引擎确认步骤（实施第一步）

CORE 当前处于 SQL / pandas 双 fork 合并期（V1.0 目标 2026 年中，实施前核实是否落地）：
- SDTMIG / FDA Business Rules → SQL 重构版（verisianHQ/cdisc-rules-engine）
- TIG / USDM / SEND → pandas 版（cdisc-org）
- **ADaM 归属官方未明说** → 落地前必须先 `core list-rule-sets` 确认 ADaM 规则在哪一侧、覆盖率如何，再决定 oracle 选型。未确认前不写死引擎选型。

## 分歧登记簿（三分区）

> 双跑结果逐条登记。I-1 验收要求：**无「未裁定」项**。分歧项须裁定为「自研缺陷」或「与 ct-adam 业务契约的有意分歧」。

### 一致
| 规则 | 自研检查器 | CORE 结果 | 备注 |
|---|---|---|---|
| （待首次双跑填充） | — | — | 安装 CORE 后执行 tests/test_core_oracle.py::TestCoreOracleCompare 填充 |

### 分歧
| 规则 | 自研结果 | CORE 结果 | 裁定理由 |
|---|---|---|---|
| （待首次双跑填充） | — | — | 逐条裁定：自研缺陷 / 有意分歧 |

### 未裁定
（当前为空 — 首次双跑后若有遗留须立即裁定，不得进入发布）

## 监控信号收敛（ct-update 周检只盯四个）

1. V1.0 双 fork 合并状态
2. ADaM 规则覆盖率里程碑
3. proprietary engine 认证计划（CDISC roadmap 远期质量背书）
4. open-rules schema 变更

**不盯**：日常 release 节奏、star 数、双 fork 内部细节（均为噪音）。

## 三条明确不做

- 不把 cdisc-rules-engine 写成运行时或测试框架的硬依赖（oracle 应可拆卸）。
- 不在 CORE 覆盖率未满时追求全量对齐：仅对「CORE 已发布 ∧ 自研已实现」的规则子集作对齐声明；
  未发布规则明确标注「CORE 暂无对应规则」，不虚报覆盖。
- 不模仿其引擎架构（Dask 大数据集策略、Library API 缓存模型为云端多用户场景，与本地单机确定性无关）。

## 当前状态（2026-10-16）

本机 B 档零联网环境未安装 CORE 引擎。`tests/test_core_oracle.py` 的比对测试自动跳过，
框架测试明确记录「CORE 不可用时不虚报覆盖」。待开发机 `pip install cdisc-rules-engine`
后执行首次双跑，填充上方登记簿。
