# 主流校验工具 验证引擎逆向分析：详细结果备查

> 文档性质：技术结果备查。记录 主流校验工具社区版 验证引擎的架构、12 算子语义、元数据模型、正确性审计结论与 ct- 系列落地清单。
> 分析对象：主流校验工具社区版 1.0.9（对外版本 4.2.0，2026-08-12 发布），早期开源校验工具 延续。
> 分析日期：2026-10-13/14 ｜ 方法：CFR 0.152 反编译（用应用自带 JRE 8，零额外安装）+ ODM XML 解析。
> 合规红线：仅记录**架构/结构/模式**与自有实现；不复制 该工具厂商 私有规则文本/术语值/代码。所有 ct-sdtm 实现均为功能等价独立代码。
> 方法论与踩坑见配套 `rea_reverse_engineering_methodology.md`；原始分析文档索引见文末附录 A。

---

## 一、分析对象与方法

| 项 | 内容 |
|---|---|
| 安装位置 | `C:\Users\WintoneFileSrv\AppData\Local\Programs\Pinnacle 21 Community\` |
| 结构 | Electron 外壳 + 随包 JRE 8 + Java 引擎 |
| Java 核心 | `components/lib/p21-client-1.0.9.jar`（47 MB，28,212 个 class） |
| 核心包 | `net.pinnacle21.validator` |
| 规则定义 | `components/lib/configs/<版本>/SDTM-IG 3.4 (FDA).xml`（8.3 MB） |
| 术语定义 | `components/lib/configs/data/CDISC/SDTM/<日期>/SDTM Terminology.odm.xml` |
| 血统线索 | 规则命名空间 `http://www.opencdisc.org/schema/validator` → 确认 主流校验工具 是 早期开源校验工具 延续 |
| 反编译产物 | `p21-analysis/decompiled/`（134 个 Java 文件）、`p21-analysis/cfr.jar` |

---

## 二、引擎架构（三层解耦）

| 层 | 内容 |
|---|---|
| 配置层 | 规则 XML + SDTM 元数据 + CT 术语（全部 ODM 格式 XML） |
| 引擎层 | `engine/`（ValidationEngine、BlockValidator） |
| 规则层 | `rules/` 12 种算子各一类 + `rules/expressions/` 表达式引擎 |

核心接口（反编译还原）：

```java
public interface ValidationRule {
    String getID();
    Target getTarget();              // Record 或 Dataset —— 双作用域
    RuleMetadata getMetadata();
    void setup(SourceDetails);       // 延迟绑定数据源，规则可复用
    boolean validate(DataRecord, Consumer<Diagnostic>);        // 记录级
    boolean validateDataset(SourceDetails, Consumer<Diagnostic>); // 数据集级
}
```

三个值得注意的设计：
1. **双作用域**：`Target.Record` 与 `Target.Dataset` 显式分离，规则声明自己作用在哪一层。
2. **流式诊断**：`Consumer<Diagnostic>` 回调产出，一条规则可对多行产多条 issue，而非只返回布尔。
3. **`@RuleAssociation` 注解**：把 XML 算子元素名（Find/Lookup/…）绑定到 Java 类，实现「配置声明算子 → 反射实例化」。

### 2.1 RuleMetadata 字段

| 字段 | 含义 |
|---|---|
| `id` | 规则 ID（如 SD0002） |
| `publisherId` | **官方规则编号**（如 CG0014、FDAB017、TCG 4.1.4.1）——最有价值的字段，让规则可追溯 CDISC 官方 |
| `message` | 报告消息模板（含 `%Variable%` 占位符） |
| `description` | 规则详细说明 |
| `category` | 分类（如 Terminology） |
| `context` | 上下文 |
| `type` | 严重级别（Diagnostic.Type：Reject/Error/Warning） |
| `domain` | 所属域 |

### 2.2 严重级与 Core 属性

- **Diagnostic.Type 实际四档**：`Reject / Error / Warning / Notice`（部分文档记为三档，以四档为准）。
- **Core 属性七档**（SDTM-IG 3.4 的 16,886 ItemDef 分布）：

| Core 值 | 数量 |
|---|---|
| Required | 801 |
| Expected | 628 |
| Permissible | 2,718 |
| Model Permissible | 6,570 |
| Not Recommended | 1,244 |
| Prohibited | 2,636 |
| SEND Only | 1,873 |

> 这套 Core 体系比传统 Req/Exp/Perm 三档更细，是 SDTM IG 3.4 升级后的口径。

---

## 三、12 个可执行算子（逆向统计）

| 算子 | 出现次数 | 语义 |
|---|:---:|---|
| Condition | 181 | 条件求值：条件成立时执行子检查（条件必填/条件比较的载体） |
| Find | 111 | 在记录集中查找/标记满足谓词的记录 |
| Lookup | 85 | 取值必须落在参考集（受控术语/注册域列表）中 |
| Unique | 66 | 唯一性约束（跨行/跨受试者） |
| Required | 33 | 变量/取值必须存在（非空） |
| Regex | 23 | 取值需匹配正则/格式 |
| Match | 21 | 行内两个变量/取值的比较（跨变量一致性） |
| Property | 5 | 数据类型/取值属性（数值、非 0、非未来等） |
| Metadata | 3 | 元数据/数据集级（STUDYID 一致性、变量用法理由） |
| Varlength | 3 | 变量取值长度约束 |
| Define | 1 | Define-XML 值级（ValueListDef）完整性 |
| Varorder | 1 | 数据集中变量列顺序 |

### 3.1 规则实例（原样摘录结构）

```xml
<Required ID="SD0002"
          PublisherID="CG0014, CG0208"
          Message="Null value in %Variable% variable marked as Required"
          Description="Required variables (where Core attribute is 'Req') cannot be null..."
          Variable="%Variables.Core:Required%"/>

<Lookup ID="SD0006"
        PublisherID="TCG 4.1.4.1"
        Variable="USUBJID == USUBJID"
        When="ARMCD != '' @and ARMCD @neqic 'SCRNFAIL' @and ..."
        Where="%Domain.From%BLFL == 'Y'"
        From="%Domains[EG,LB,LC,MB,MS,PC,VS]%"
        Optional="ACTARMCD"/>

<Match ID="CT2001"
       PublisherID="FDAB017, CG0085, ..."
       Variable="%Variables.Config.CodeList.Extensible:N%"
       Terms="%Variable.Config.CodeList.Values%"
       When="%Variable% != 'OTHER' @and %Variable% != 'MULTIPLE'"/>
```

### 3.2 变量选择 DSL（声明式选变量）

| 选择器 | 含义 |
|---|---|
| `%Variable%` | 当前变量 |
| `%Variables.Core:Required%` | 按 Core 属性筛选（所有 Req 变量） |
| `%Variables[*DTC]%` | 通配符（所有以 DTC 结尾的变量） |
| `%Domains[EG,LB,LC,MB,MS,PC,VS]%` | 跨域集合 |
| `%Variables.Config.CodeList.Values%` | 从配置读取码表值 |

复合表达式示例：`%Variables[!*DY]$Present$Core:Permissible|Model Permissible%`（非 `*DY`、存在、Core 为 Permissible 或 Model Permissible）。

### 3.3 条件与表达式语言

- **三段分离**：`When`（规则触发条件）/ `Where`（记录过滤）/ `From`（跨域引用）各司其职。
- **运算符**：`@gt`、`@and`、`@or`、`@neqic`（不等，忽略大小写）。
- **内置函数**：`:VALIDISODATE(...)`；另有 `DyAdd`、`DyCount`、`PercentDifference`、`SasDateTime` 等类。

---

## 四、CT 可扩展性二分（关键发现）

### 4.1 数据层标记

`SDTM Terminology.odm.xml` 中每个码表带 `nciodm:CodeListExtensible` 标记：

| 标记 | 码表数 |
|---|---|
| `Extensible="No"` | 863 |
| `Extensible="Yes"` | 266 |

### 4.2 规则层二分

规则按扩展性筛选变量，形成两条不同严重级别的规则：

```xml
<!-- 不可扩展码表：出现未收录术语 → 报错 -->
Variable="%Variables.Config.CodeList.Extensible:N%"
<!-- 可扩展码表：出现新术语 → 允许，仅提示 -->
Variable="%Variables.Config.CodeList.Extensible:Y%"
```

**这是整次分析最有价值的一条**：CT 校验正确性完全依赖「码表是否可扩展」。不可扩展码表出现新术语是硬错误，可扩展码表出现新术语是可接受的新增——不分流，要么误报（合法扩展当错误），要么漏报（违规术语放过）。

### 4.3 版本化组织

术语与规则按日期版本目录组织（2024-03-29 → 2026-03-27），规则集另有版本号（1810.3 → 2508.1），支持回溯历史标准。

---

## 五、主流校验工具 完整能力 ↔ ct-sdtm 对照（24 维度）

判级：✅ 已对齐 / 🟡 部分对齐 / 🔴 缺口 / ❌ 不照搬。

| # | 主流校验工具 能力 | 频次/规模 | ct-sdtm 状态 | 判定 |
|---|---|---|---|:---:|
| 1 | Condition 算子 | 181 | `_cond_required` 抽取 + CORE-009/025/028 复用 | 🟡 |
| 2 | Find 算子 | 111 | `check_keys` / `check_req_vars` 部分覆盖 | 🟡 |
| 3 | Lookup 算子 | 85 | 无跨数据集 Lookup | 🔴 |
| 4 | Unique 算子 | 66 | `check_keys` 主键唯一性 | ✅ |
| 5 | Required 算子 | 33 | `check_req_vars` CORE-001/002 | ✅ |
| 6 | Regex 算子 | 23 | ISO 8601 日期正则 | ✅ |
| 7 | Match 算子 | 21 | `check_ct` 术语码表匹配 | ✅ |
| 8 | Property 算子 | 5 | 数据集属性（记录数/结构）未检查 | 🔴 |
| 9 | Metadata 算子 | 3 | 元数据一致性未检查 | 🔴 |
| 10 | Varlength 算子 | 3 | 变量长度未校验 | 🔴 |
| 11 | Define 算子 | 1 | 接入 validate_dataset | ✅ |
| 12 | Varorder 算子 | 1 | 接入 validate_dataset | ✅ |
| 13 | 4 档严重级 | Reject/Error/Warning/Notice | 已扩为 4 档 + Info | ✅ |
| 14 | 7 档 Core 属性 | Req/Exp/Perm/MPerm/NotRec/Prohib/SEND | 官方 3 档已覆盖，4 档待官方源 | 🟡 |
| 15 | publisherId 官方编号 | 每条规则映射 | 规则集族 + 2 条精确回填 | 🟡 |
| 16 | 变量选择 DSL | `%Variables.Core:Required%` | 无（硬编码变量名） | 🔴 |
| 17 | When/Where/From 三段分离 | 触发/过滤/跨域引用 | 已数据驱动（部分） | 🟡 |
| 18 | Record/Dataset 双作用域 | Target 显式声明 | `scope` 字段已加 | ✅ |
| 19 | 流式诊断 | Consumer<Diagnostic> 回调 | `on_issue` 批次级回调 | 🟡 |
| 20 | 数据源抽象 | Delimited/XML/XPT/JSON Provider | CSV/XPT 双格式 | 🟡 |
| 21 | DefineValidator | Define-XML 独立校验通道 | `validate_define_xml()` 已落地 | ✅ |
| 22 | CT 版本化 | 日期目录 + 规则集版本号 | `versions` 数组 + `--ct-version` | ✅ |
| 23 | 规则元数据模型 | RuleMetrics/RuleListener | 无 | 🔴 |
| 24 | 配置-引擎解耦 | 三配置层分离 | 规则数据驱动（15 算子分发表） | 🟡 |

---

## 六、算子逐条对照与正确性审计

### 6.1 12 算子对照总表（审计基线 v1.4.0，2026-10-14）

| # | 主流校验工具 算子 | 出现次数 | ct-sdtm 对应实现 | 审计正确性 | 主要缺口 |
|---|----------|:---:|------------------|:---:|---------|
| 1 | Condition | 181 | `_cond_required`（CORE-009/025/028） | ✅ 正确 | 仅条件必填，无通用条件子算子 |
| 2 | Find | 111 | `core_check` 逐行迭代（隐式） | ⚠ 等价但非显式 | 无显式记录选择器/where 子句 |
| 3 | Lookup | 85 | `check_ct` + CORE-024 + `check_value_level` | ✅ 正确 | 无跨数据集外部参照查找 |
| 4 | Unique | 66 | `check_keys` + CORE-034（CORE-002 误用） | ⚠ 部分 | CORE-002 误判 USUBJID 重复 |
| 5 | Required | 33 | `check_req_vars` + 多条 CORE 必填分支 | ✅ 正确 | — |
| 6 | Regex | 23 | CORE-027（QNAM）/ CORE-035（USUBJID） | ✅ 正确 | 模式库未数据化 |
| 7 | Match | 21 | CORE-006/008/013/015（日期序）+ CORE-010/014/016（数值一致） | ✅ 正确 | 硬编码比较，未数据驱动 |
| 8 | Property | 5 | CORE-033/036/038/019/010/014/016 | ✅ 正确 | 缺取值范围/精度检查 |
| 9 | Metadata | 3 | CORE-003/040/001 | ✅ 正确 | CORE-001 未校验 DOMAIN 合法性 |
| 10 | Varlength | 3 | CORE-020/021/037 | ✅ 正确 | 仅测 TESTCD，未按域 ref 长度 |
| 11 | Define | 1 | `check_value_level` + `value_level_rules.json` | ✅ 正确 | 仅值级 CT，未含值级类型/长度 |
| 12 | Varorder | 1 | `check_var_order`（P1 新接入） | ✅ 正确 | — |

**审计结论**：11 个已落地算子中 10 个正确；1 个明确缺陷（CORE-002）。

### 6.2 关键正确性缺陷（已修/待办）

| 优先级 | 位置 | 问题 | 处理 |
|---|:---|------|------|
| P0 | CORE-002 | 将 USUBJID 重复视为 Warning，但受试者标识单域多行重复为常态 | ✅ **已修**：改为 Required 语义（仅查缺失→Error），同步缓存 check_type(unique→required) 与 rule 文本；回归重复→0 误报 / 空→1 命中 |
| P1 | CORE-001 | 仅判 DOMAIN 非空，未校验合法域码 | ⏳ 待办：与 `DOMAIN_MAPS` 交叉验证（Lookup 语义） |
| P1 | `core_rules_cache.json` | CORE-022/023/029/030/031/032 标 not_implemented，实为 Required | ✅ 后续扩展中已激活为可执行算子 |
| P2 | CORE-021 | 一条规则混 Varlength+Required，check_type 仅 varlength | ⏳ 待办：拆分或标复合 |

### 6.3 逐算子语义速查

- **Condition**：`_cond_required(rows, domain, when_var, when_vals, then_var, rid, rule_text)`；`when_vals=None` = when_var 非空即触发，`{...}` = 精确匹配。语义与 主流校验工具 一致；主流校验工具 可挂任意子算子，本地仅条件必填。
- **Find**：无独立算子，`core_check` 逐行 `if rid == ...` 分支等效「Find=全部行」后校验；功能等价但不显式。
- **Lookup**：`check_ct`（BUILTIN_CODELISTS + 中文→CT 映射）、CORE-024（RDOMAIN ∈ DOMAIN_MAPS）、`check_value_level`（值级 CT）。缺跨数据集外部参照。
- **Unique**：`check_keys`（域复合键）、CORE-034（*SEQ in USUBJID）。CORE-002 已修为 Required。
- **Required**：`check_req_vars`（域 ref core=Req 整列缺失→CG.VAL.REQ-MISSING，dataset 级）+ 记录级逐条 `_is_blank`。
- **Regex**：CORE-027（QNAM `^[A-Za-z][A-Za-z0-9]{0,7}$`，后由 CG.GEN.004 收紧为 `^[A-Z][A-Z0-9]{1,7}$`）、CORE-035（USUBJID 含 `-`）。
- **Match**：日期序 CORE-006/008/013/015（`_dtc_date`/`_dtc_out_of_order` 处理 ISO 部分日期）+ 数值一致 CORE-010/014/016。
- **Property**：CORE-033（ISO 8601）、CORE-036（--DY≠0）、CORE-038/019/010/014/016（数值性）。
- **Metadata**：CORE-003（STUDYID 全数据集一致）、CORE-040（DOMAIN=域码）、CORE-001（DOMAIN 非空）。
- **Varlength**：CORE-020/021（VSTESTCD/TUTESTCD ≤8）、CORE-037（--TESTCD ≤8）。
- **Define**：`check_value_level` + `value_level_rules.json`；具体值优先于通配 `*`，占位 CodeList `(LAB_UNIT)`/`(VS_UNIT)` 按自由单位跳过。
- **Varorder**：`check_var_order` 比对「域 ref 已出现变量」的相对顺序与实际列序，偏离→`CG.VAL.COL-ORDER`（Notice）。

---

## 七、ct- 系列落地清单（已实施）

### 7.1 A 类 · 规范层（ct-base）

| 项 | 落点 | 内容 |
|---|---|---|
| A1 | `docs/08-governance-registry.md` §17.3 | 受控术语可扩展性二分原则（closed=Error / extensible=Warning；未标注按 Warning + 人工核实） |
| 登记 | `references/paper_evaluations.md` | 2026-10-14 条目（含 P1/P2 续作与 11 算子审计） |
| 共享件 | `scripts/define_xml_kit.py` | G1 `def:Standards`、G2 `ItemRef@KeySequence`、`validate_define_xml()`；真源 → 三份 vendor 副本 |

### 7.2 B 类 · 技能层（ct-sdtm）

| 项 | 落点 | 内容 |
|---|---|---|
| B1 | `references/ct_codelists.json` | 顶层 `extensibility` 块（33 码表：23 closed / 7 extensible / 3 unknown）+ 版本化 `versions`/`codelists_by_version` |
| B2 | `scripts/term_check.py` | 按扩展性分流严重级；`--strict`；`--ct-version`；`--list-versions`；extensible 未知→Notice |
| B3 | `references/core_rules_cache.json` | `publisher_id`（CG / SDTM_V2_0 规则集族）+ `cdc_rule_id` 预留槽 + `publisher_id_status`；2 条精确回填（CORE-001→CG0001、CORE-003→CG0409） |
| B4 | 同上 | `scope` 字段（record/dataset 双作用域） |
| B5 | 同上 | `check_type` 对齐算子命名；15 算子 `operator`+`params` 数据驱动分发表（无 `elif rid==` 硬编码） |

### 7.3 P1/P2 + Phases 1–4 落地

| 阶段 | 项 | 内容 | 验证 |
|---|---|---|---|
| P1 | Define 接入 | `check_value_level` 接入 `validate_dataset`，值级 CT | 4 场景通过 |
| P1 | Varorder 采纳 | `check_var_order` 接入 | 打乱命中/正确静默 |
| P2 | Condition 抽取 | `_cond_required` helper，CORE-009/025/028 复用 | 正负例全过 |
| P2 | publisherId 就绪 | `cdc_rule_id`(null) + `publisher_id_status`("family-root") | 两份一致 |
| Phase 1.1 | 4 档严重级 | `_issue()` 增加 Reject/Notice；20 处 Required Error→Reject；main() 输出 5 档计数 | ValueError 拒绝非法 severity |
| Phase 1.2 | Core 7 档 | ⏳ 待 SDTMIG 官方域参考全量导出，不臆造 | — |
| Phase 1.3 | Property/Varlength | `check_properties`（CG.PROP.001-003）、`check_var_length`（CG.VARLEN.001） | 正负例通过 |
| Phase 2.1-2.3 | When/Where/From + Lookup | `_cond_required` 三段化；`check_cross_dataset`（SUPPQUAL.IDVARVAL↔父域 --SEQ） | 跨域命中/静默通过 |
| Phase 2.4 | 数据驱动化 | `_CORE_OPERATORS` 15 算子分发表，40 条规则全数据驱动 | JSON 合法 + 两份一致 |
| Phase 3.1 | 流式诊断 | `validate_dataset` 增加 `on_issue` 批次回调 | Total 14 issues / 4 batches |
| Phase 3.2 | DefineValidator | `validate_define_xml()` 7 项检查；`build_define_xml` 返回 `(path, issues)` | 断链→1 Error |
| Phase 4.1 | CT 版本化 | `active_version` + `versions` + `codelists_by_version`；`--ct-version`/`--list-versions` | 输出正确 |
| Phase 4.2 | 多格式报告 | `scripts/report_formatter.py` NEW（HTML/CSV/XLSX，降级兜底） | 3 格式自检通过 |
| Phase 4.3 | publisherId 精确回填 | 2/13 有精确 CG 对应（CORE-001→CG0001、CORE-003→CG0409），11/13 无单条对应 | 官方源 SDTM_and_SDTMIG_Conformance_Rules_v2.0.xlsx |

### 7.4 Define XSL 对照（官方样式表，MIT 许可）

用 CDISC 官方 Define-XML 2.1 查看器样式表（`define2-1-0.xsl-zh.zip`，184 KB，XSLT 1.0）当结构一致性 oracle，逐张表核对 `define_xml_kit.py` 生成元素：

| 缺口 | 内容 | 状态 |
|---|---|---|
| G1 | `def:Standards/def:Standard` 标准段缺失 | ✅ 已落地（SDTMIG v3.4，OID=STD.CDISC.SDTMIG.3.4） |
| G2 | `ItemRef@KeySequence` 键列缺失 | ✅ 已落地（`_def_keys`，AE 键 USUBJID=1/DOMAIN=2/AESEQ=3） |
| G3 | 占位单位 `(LAB_UNIT)/(VS_UNIT)` 未登记 ExternalCodeList | ⏳ P2 待续 |
| G4 | `def:leaf` / `def:AnnotatedCRF` / DocumentRef 溯源 | ⏳ P3 后置（合成数据无真实注释 CRF） |
| G5 | XSL 渲染一致性自测 `verify_define` | ⏳ P1 流程待办 |

> 11 张表中 9 张已覆盖，2 张结构性缺失（G1/G2 已补），2 张内容缺失（G3/G4 待续）。

---

## 八、验证状态（截至 2026-10-14 全绿）

- `py_compile`：ct-base `define_xml_kit.py` / `sdtm_validate.py` / `sdtm_build.py` 全通过。
- 功能测试：Define 值级 CT（4 场景）、Varorder（2 场景）、Condition CORE-009/025/028（正负例）、CORE-002 回归（2 场景）、Define G1/G2 真实生成断言、term_check 严重级分流、多格式报告（3 格式）全通过。
- 集成：`validate_dataset` 端到端跑 LB 数据集，`CG.VAL.VL-CT` 与 `CG.VAL.COL-ORDER` 同时触发。
- 同步：`scripts/`/`references/` ↔ `workbench/publish/` 副本 + ct-base 真源 ↔ 三份 vendor 副本（ct-sdtm/scripts、ct-sdtm/workbench/publish/scripts、ct-tlf/scripts）均 `diff -q` byte-identical。
- 后续（2026-10-15）继续扩展了 ruleTiers：MODEL 5→11 条、CORE 40→50 条、XREF 15 条；修复 `class_presence` 后缀匹配与 `_op_condition` 缺失 `when_var` 两个 bug，23 项测试全过。

---

## 九、未落地/待办清单

| # | 事项 | 优先级 | 依据 |
|---|---|:---:|---|
| 1 | Condition 泛化为 `_cond_when(cond, sub_check)` 可挂任意子算子 | 高 | 审计 §2.1 |
| 2 | CORE-001 补 DOMAIN 合法域码校验（与 DOMAIN_MAPS 交叉） | 高（小改动） | 审计 §3 P1 |
| 3 | define XSL 一致性 oracle 自测（`verify_define` 渲染断言） | 高（流程） | G5 |
| 4 | publisherId 精确编号回填（自官方 conformance-rules 导出，严禁臆造） | 中 | 合规红线 |
| 5 | Define 值级元数据扩充（datatype/length/origin 进 value_level_rules.json） | 中 | 审计 §2.11 |
| 6 | Property 补取值范围/精度；Varlength 按域 ref 长度；CORE-021 拆分 | 低 | 审计 §2 |
| 7 | Core 7 档扩展（Model Permissible/Not Recommended/Prohibited/SEND Only） | 中（待官方源） | Phase 1.2 |
| 8 | CHANGELOG.md 补登 Phases 1-4 / G1/G2 | 中（文档债） | 交接时发现 |
| 9 | 变量选择 DSL（声明式批量筛变量） | 低 | 全景分析 Phase 2.1 |
| 10 | Where/From 显式三段分离（数据驱动替代硬编码 where_var/where_val） | 低 | 全景分析 Phase 2.2 |
| 11 | G3 单位外部术语 UCUM→ExternalCodeList；G4 文档溯源 | 中/低 | XSL 对照 |
| 12 | 跨数据集 Lookup 扩展（DM.ARMCD 与实际分组域一致性） | 中 | 全景分析 I5 |

---

## 十、合规边界（查证时必须遵守）

| 可以做 | 不复制 |
|---|---|
| 算子分类与求值模型（抽象层） | 主流校验工具的 Reject/Notice 具体规则文本 |
| 4 档严重级、7 档 Core 枚举概念 | 该工具厂商 的 16,886 ItemDef XML |
| 变量选择 DSL 思路 | `%Variables[*DTC]` 私有语法 |
| When/Where/From 三段分离模式 | 具体规则的 When 表达式 |
| publisherId 作为元数据字段 | 主流校验工具 内部的 publisherId→规则文本映射 |

> 规则文本与术语值始终取自 CDISC 官方（SDTMIG v3.4、CT、conformance rules），不复制 该工具厂商 私有内容。

---

## 附录 A · 原始分析文档索引

原始产物位于工作区 `C:/Users/WintoneFileSrv/WorkBuddy/2026-10-13-21-39-55/p21-analysis/`（含 `cfr.jar` 与 `decompiled/` 134 个 Java 文件）：

| 文档 | 内容 |
|---|---|
| `P21验证引擎分析与ct-sdtm改进方案.md` | 架构、规则模型、CT 可扩展性发现、A/B/C 改进方案、红线校验（2026-10-13） |
| `P21算子与ct-sdtm合规检查对照.md` | 12 算子 ↔ ct-sdtm 现状逐条对照、4 条改进建议（2026-10-14） |
| `P21算子正确性审计.md` | 11 算子正确性审计、CORE-002 缺陷、数据驱动化架构建议（2026-10-14） |
| `P21能力全景对ct-sdtm改进建议.md` | 24 维度能力对照、I1–I14 改进项、4 阶段路线图（2026-10-14） |
| `define_xsl_对ct-sdtm改进建议.md` | XSL 11 表 × kit 对照、G1–G6 缺口与改法（2026-10-14） |
| `交接文档_ct技能改进_2026-10-14.md` | 全时间线、文件落点、验证状态、待办清单、环境注意事项（2026-10-14） |

工作区文档可能因清理而丢失，本文件为可长期保存的备查版本；方法论另见 `rea_reverse_engineering_methodology.md`。

---

*整理日期：2026-11-27 · 依据 6 篇原始文档整合 · 适用规范 `ct-base/docs/12-paper-improvement.md` §21 · 方法论配套 `rea_reverse_engineering_methodology.md`*
