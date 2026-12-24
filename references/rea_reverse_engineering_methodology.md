# REA 逆向分析经验总结：从闭源工具到 CT 技能改进

> 文档性质：方法论沉淀。记录 2026-10-13/14 用 REA 技能逆向 主流校验工具社区版 验证引擎全过程的可复用套路、踩坑与判断纪律。
> 适用范围：任何「闭源工具/竞品 → ct- 系列技能借鉴改进」的任务。具体 主流校验工具 技术结果见配套的 `p21_validator_reverse_engineering.md`。
> 流程依据：`ct-base/docs/12-paper-improvement.md` §21（论文评估与改进纳入六阶段工作流）。
> 合规基线：`ct-base/docs/03-interaction-constraints.md` §6.1 溯源硬规则 + §21.9 竞品分析红线。

---

## 一、一句话结论

**逆向闭源工具的正确姿势不是「抄代码」，而是「抽模式 + 独立实现 + 官方源填内容」。** 反编译只用来回答三个问题：它把问题切成哪些原子能力、每块能力用什么求值模型、哪些元数据字段让规则可追溯。答案拿到手，立刻回到自己的代码里做功能等价实现，规则文本和术语值仍从 CDISC 官方取。

---

## 二、何时该用 REA，何时不该用

| 场景 | 是否用 REA | 理由 |
|---|:---:|---|
| 结论依赖某个**已发布二进制/安装包**的行为，无源码可读 | ✅ 用 | 这是 REA 的主场： shipped artifact 证据 |
| 要比较版本差异、解释某功能为何如此、指导重构 | ✅ 用 | 反编译能暴露配置结构与算子模型 |
| 目标是**完整源码仓库**，只是想理解架构 | ❌ 不用 | 普通源码工具即可，跑 REA readiness 是浪费 |
| 纯文档/标准条款分析（如 CDISC 官方 PDF） | ❌ 不用 | 无二进制证据需求 |

> REA 技能自身的路由规则见 `~/.workbuddy/skills/reverse-engineer-anything/SKILL.md`：Electron/JS → `analyze_javascript_application`；归档包 → `open_binary`；托管 PE → `inspect_managed_artifact`；运行时证据 → 相应的 observe/capture 工具。**不要每次都跑连接诊断**——工具已注册就直接开干。

---

## 三、实战工具链（零额外安装是能做到的）

### 3.1 本次实际用的组合

| 环节 | 工具 | 来源 | 备注 |
|---|---|---|---|
| 目标定位 | REA 技能 + 文件扫描 | 技能自带 | 识别 Electron 外壳 + Java 引擎双层结构 |
| Java 反编译 | **CFR 0.152** + **应用自带 JRE 8** | `cfr.jar`（2.1 MB）+ 主流校验工具 安装目录内 JRE | 全程零联网、零额外安装 |
| 规则/XML 解析 | Python 脚本（`dump_rules.py` 等） | 工作区脚本 | 解析 ODM XML 的 ItemDef→CodeListRef 链路 |
| 产物归档 | `p21-analysis/decompiled/`（134 个 Java 文件） | 工作区 | 反编译结果落盘，便于逐条审计 |

**关键经验**：闭源 Java 应用常自带 JRE，直接用它跑 CFR，不必装系统 Java。这一步省掉环境冲突，也符合「C 档不出域、零联网」红线。

### 3.2 目标识别的三步法

1. **看外壳与内核**：`Pinnacle 21 Community.exe`（Electron）+ `components/lib/p21-client-1.0.9.jar`（47 MB / 28,212 class）。先分清哪层是壳、哪层是引擎，避免反编译错对象。
2. **看配置文件**：规则在 `configs/<版本>/SDTM-IG 3.4 (FDA).xml`（8.3 MB），术语在 `configs/data/CDISC/SDTM/<日期>/SDTM Terminology.odm.xml`。**配置层往往比代码层信息密度更高**——规则算子、元数据字段、Core 分档全在 XML 里。
3. **看命名空间暴露的血统**：`http://www.opencdisc.org/schema/validator` 直接说明 主流校验工具 是 早期开源校验工具 的延续。这类「免费线索」要优先抓，能省大量猜测。

---

## 四、反编译产物的读法：先找接口，再找实现

不要一上来就逐个 class 看。按下面的顺序读，效率最高：

### 4.1 先还原核心接口（骨架）

本次从反编译结果里还原出的关键接口：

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

三个设计要点一眼可见：**双作用域**（Target.Record / Target.Dataset 显式分离）、**流式诊断**（`Consumer<Diagnostic>` 回调，一条规则产多条 issue）、**反射绑定**（`@RuleAssociation` 注解把 XML 元素名映射到 Java 类，实现「配置声明算子 → 反射实例化」）。

> 经验：接口定义 = 设计意图的浓缩。拿到接口，70% 的架构判断已经完成，剩下的是验证。

### 4.2 再统计元数据字段（血肉）

把 `RuleMetadata` 的字段列成表（`id` / `publisherId` / `message` / `description` / `category` / `context` / `type` / `domain`），其中 `publisherId` 是最有价值的字段——它把每条规则追溯到 CDISC 官方规则编号。**逆向的产出不该是「它有哪些类」，而是「它有哪些设计决策值得抄」。**

### 4.3 最后统计数据分布（验证判断）

对规则 XML 做频次统计（12 算子出现次数、16,886 ItemDef 的 7 档 Core 分布、863 closed / 266 extensible 码表），用来：
- 判断哪些能力是核心（高频）、哪些是边角（低频）；
- 给「借鉴优先级」提供客观依据，而非拍脑袋。

---

## 五、最重要的判断纪律：借鉴结构 vs 照搬内容

这是整个任务有没有越线的分水岭。用一张表固定下来：

| 可以借鉴（结构/模式层） | 不可照搬（内容/资产层） |
|---|---|
| 算子分类与求值模型（Condition/Lookup/Unique 这一抽象层） | 主流校验工具 规则的 `Message` / `Description` 文本 |
| 字段设计（`publisher_id` 溯源、`scope` 双作用域） | 术语 XML 整包、私有码表值 |
| 配置-引擎解耦、声明式规则的**组织方式** | 具体规则的 When 表达式、阈值 |
| 4 档严重级、7 档 Core 的**枚举概念** | 主流校验工具的 16,886 ItemDef XML 数据本身 |
| 三段分离（When/Where/From）的**模式** | 主流校验工具 内部的 publisherId→规则文本映射 |

**落地三条硬规矩**（贯穿整个 主流校验工具 改进弧线）：
1. 所有新算子实现都是**功能等价独立代码**，按算子语义自行编码，不复用 主流校验工具 私有代码。
2. 规则文本与受控术语一律取自 **CDISC 官方**（SDTMIG v3.4、CT、conformance rules）。
3. **不臆造具体 CDISC 规则编号**（CG00xx / FDAB017 等）——精确编号必须自官方 conformance-rules 导出回填；拿不准就保留规则集族（CG / SDTM_V2_0）作为溯源粒度。

> 判断口诀：「抄它的**问题切分方式**，不抄它的**答案文本**。」

---

## 六、契合度评估法（BASE.md §21.3 模板）

逆向拿到结果后，不直接改代码，先填契合度矩阵，逐项判级：

| 判级 | 含义 | 本次示例 |
|:---:|---|---|
| ✅ 已对齐 | 现有资产已覆盖 | Unique（check_keys）、Define（接入后） |
| 🟡 部分对齐 | 有雏形但缺能力 | Condition（仅条件必填）、变量选择 DSL |
| 🔴 缺口 | 明确缺失、值得补 | CT 扩展性标记、publisherId、Varorder |
| ❌ 不照搬 | 有充分理由不做 | 规则 XML 格式（与零依赖冲突）、12 算子全量移植 |

配套两个门禁：
- **决策门（§21.4）**：把改进分 A 类（规范层，写 ct-base）、B 类（技能层，写具体技能）、C 类（仅评估不落地）。先做「收益直接、改动最小、可独立验证」的项（本次是 B1+B2）。
- **红线校验（§21.6）**：逐条核对出站脱敏、AI 生成物标识、发布检查、反幻觉、C 档不出域五项，确认无越线。

**这个方法最大的价值**：把「这个技术很酷我们要不要抄」的情绪化讨论，变成「逐项判级 + 理由 + 决策门」的理性流程，避免要么全盘照搬、要么一概排斥。

---

## 七、从分析到落地的关键中转：正确性审计

逆向 + 映射做完，别急着宣称「已对齐」。本次加了一步**算子正确性审计**，结果证明这一步不可省——逐算子比对 主流校验工具 语义与自有实现，发现了一个 P0 级缺陷：**CORE-002 把 USUBJID 重复误报为 Warning**（受试者标识在单域多行重复是常态，近乎全量误报）。

经验：
- 「有对应实现」≠「实现正确」。映射表只能证明功能存在，审计才能证明语义正确。
- 审计要给出**正确性判定 + 主要缺口 + 优先级缺陷清单**三件套，而不是只写「已覆盖」。
- 审计发现的缺陷要当场修 + 回归验证（重复 USUBJID→0 误报 / 空 USUBJID→1 命中），不能只记在文档里。

---

## 八、踩坑清单（环境级，接手人必读）

| # | 坑 | 表现 | 规避方法 |
|---|---|---|---|
| 1 | **junction 路径坑** | `C:/Users/WintoneFileSrv/.workbuddy-ai` 是 `.workbuddy` 的 junction；bash（cp/diff/ls）正常跟随，但 Python `open()` 直传 `.workbuddy-ai` 绝对路径会 `FileNotFoundError` | 校验文件用 Read 工具，或 Python 内用相对路径 / `os.path` 从脚本位置推导 |
| 2 | **沙箱拦截** | bash 同时「读 AppData + 写技能目录」会被拦（decisionRecord 报错） | 注入 JSON/代码用 Edit/Write 工具；纯读或工作区内 bash 正常 |
| 3 | **两份副本纪律** | 改 `scripts/`/`references/` 后忘了同步 `workbench/publish/` | 改完必须 `cp` 到对应 publish 路径并 `diff -q` 确认 byte-identical |
| 4 | **vendor 副本漂移** | ct-base 真源改了，ct-sdtm/ct-tlf 的字节副本没跟上 | 真源只改 ct-base，再经 `shared_sync_check` + `publish_inject` 双闸门同步，禁止只改本地 |
| 5 | **XML 规则格式诱惑** | 想照搬 主流校验工具的 XML 规则格式 | 与 C 档零依赖冲突，JSON 更轻；只借鉴「声明式算子 + 参数」的抽象 |
| 6 | **反编译半天没结论** | 逐个 class 啃，陷入细节 | 先读接口、再统计元数据字段、最后做频次分布；接口即 70% 架构判断 |

---

## 九、可复用 Checklist

拿到一个「闭源工具 → CT 技能改进」任务，按此顺序走：

- [ ] **1. 定位目标**：分清外壳/内核/配置层，记录路径与规模（jar 大小、class 数、XML 大小）。
- [ ] **2. 抓免费线索**：看命名空间、版本目录、README，判断是否延续其它开源项目。
- [ ] **3. 组工具链**：优先用目标自带运行时 + 轻量反编译器（CFR），零联网零安装。
- [ ] **4. 还原接口**：反编译后先找核心接口/注解，画出骨架。
- [ ] **5. 统计元数据**：列关键元数据字段表 + 数据频次分布，定位高价值设计。
- [ ] **6. 填契合度矩阵**：逐项判级 ✅/🟡/🔴/❌，写理由。
- [ ] **7. 分 A/B/C 类 + 过决策门与红线校验**（§21.4 / §21.6）。
- [ ] **8. 定「借鉴 vs 照搬」边界表**：明确哪些可以抄、哪些必须取自官方源。
- [ ] **9. 小步落地**：先做收益直接、改动最小、可独立验证的项。
- [ ] **10. 正确性审计**：逐项比对语义，发现缺陷当场修 + 回归。
- [ ] **11. 双副本同步 + diff 校验**：`scripts/`/`references/` ↔ `workbench/publish/`，ct-base 真源 ↔ vendor 副本。
- [ ] **12. 登记沉淀**：在 `paper_evaluations.md` 记录来源/主题/结论/落地项；技术细节另存备查文档。

---

## 十、与配套文档的关系

| 文档 | 回答的问题 | 读者 |
|---|---|---|
| **本文档**（方法论） | 「怎么逆向、怎么判断、踩了什么坑」 | 接手同类任务的人 |
| `p21_validator_reverse_engineering.md`（结果备查） | 「主流校验工具 引擎具体长什么样、12 算子语义、审计结论、改了哪些文件」 | 需要查证具体技术细节的人 |
| `phoenix_reverse_engineering.md`（结果备查） | 「Phoenix 8.9 长什么样、6+5 模式、参考价值矩阵、26 技能落地清单」 | 需要查证 Phoenix 技术细节的人 |
| `paper_evaluations.md` 2026-10-14 / 2026-11-27 条目 | 「这次评估的结论摘要与落地清单」 | 快速浏览评估历史的人 |

各文档各有分工，避免互相复制大段内容；需要时用相对链接互指。

> **2026-11-27 补充**：Phoenix 8.9 逆向同样遵循本文档方法论，但目标为 .NET IL-only 程序集，工具链不同。见下节 §十一。

---

## 十一、.NET / IL-only 目标的补充套路（2026-11-27 Phoenix 实战）

主流校验工具 是 Java（CFR + 自带 JRE 8），Phoenix 是 **.NET Framework IL-only**。方法论通用（§二～§八的判断纪律不变），但工具链与目标识别有三点不同：

### 11.1 工具链替换

| 环节 | Java 目标（主流校验工具） | .NET IL-only 目标（Phoenix） |
|---|---|---|
| 目标识别 | 看外壳 + jar + 命名空间血统 | 看 PE 头 / CLI `Assembly` 表 / `TargetFrameworkAttribute` |
| 元数据 | jar 目录 + class 计数 | REA `inspect_managed_artifact`（TypeDef/MethodDef/MemberRef/程序集引用） |
| 反编译 | CFR 0.152 + 自带 JRE 8 | **ilspycmd 11.1**（ICSharpCode.Decompiler）+ .NET SDK |
| 产物 | `decompiled/*.java` | `phoenix_decomp/*.cs` + 类型清单（classes.txt / interfaces.txt） |

**关键经验**：IL-only 程序集**不需要 Ghidra 原生反编译**——ilspycmd 可做高保真 C# 还原。本机 Ghidra 未配置、Java 仅 JRE 1.8（不达 JDK 21+）在 主流校验工具 场景是硬缺口，但在 .NET 场景**不构成缺口**，不要因此停滞。已有 ilspycmd 时直接用，不必每次重跑连接诊断。

### 11.2 目标识别（.NET 版三步法）

1. **看 PE 与 CLI 头**：`Phoenix.exe` = x86 PE32，`il-only` flag，Managed AnyCPU → 判定为托管程序集而非原生二进制。
2. **看程序集元数据**：版本 8.9.0.1102、TargetFramework v4.7.2、TypeDef 21 / MethodDef 125 / 程序集引用 25 → 主程序是薄宿主。
3. **看配置服务表**：`Phoenix.exe.config` 的 `<services>` 节 17 服务 + `probing privatePath` + 31 个 `.plugin` → 能力全插件化。

> 与 主流校验工具 同理：**配置层信息密度高于代码层**。Phoenix 的领域能力（PK/PD/CDISC）大半在 `CdiscMapping.json` / `DatasetMergeValidationConfiguration.json` / `DefaultBLQRules.json` 等外置配置里。

### 11.3 .NET 特有的两个坑

1. **字符串取证的 Unicode surrogate**：从 DLL 抽 UTF-16LE 字符串时会出现 `\udd00` 类无效代理，`utf-8` 编码报 `UnicodeEncodeError`。改用"双字节 ASCII-pair 提取 + 过滤无效代理"，不要强转。
2. **工程文件加密**：`.phxproj` 是 ZIP 容器但内部条目加密（`RuntimeError: File ... is encrypted`）。**不尝试破解**——如实标注"未知内容"，作为能力边界写进报告（§一未知项）。

### 11.4 反编译产物清单纪律

按核心命名空间筛出 17 类（Workflow / Objects/Executable / Data/Transformation / Plugins / Auditing / CircuitBreaker + 5 补充模式类），逐类读实现，产物落 `phoenix_decomp/`。**只读接口与骨架，不逐字照抄**：CT 侧骨架（CheckResult / task_graph / DerivationBase / skill_state）是功能等价的原创设计。合规红线见 `phoenix_reverse_engineering.md` §八。

---

*沉淀来源：2026-10-13/14 主流校验工具 逆向分析全程 · 2026-11-27 Phoenix 8.9 逆向补充 .NET/IL 套路 · 原始产物在工作区 `p21-analysis/` 与 `2026-11-27-12-33-05/` · 适用规范 `ct-base/docs/12-paper-improvement.md` §21*
