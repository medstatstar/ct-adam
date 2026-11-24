

## 0.9.8 — 2026-11-24 · CDISC Pilot01 双份核查驱动的引擎加固（ADSL 人群 / AE 日期口径 / TRTEMFL 窗口）

**动因**：CDISC Pilot01 双份核查（`out/cdisc_pilot01_qc/`）暴露两处实质性差异——
① 引擎 ADSL 输出 306 条（源 DM 全量），GT ADSL 为 ITT 人群 254 条；
② TRTEMFL=Y 1120 vs GT 1126（差 6 条）。逐记录溯源后确认②的根因**不是**「末次给药随访窗」
（实测 GT 的 TRTEMFL=Y 恰等于 `ASTDT >= TRTSDT`，1126 条零上限约束），而是**部分日期口径**：
GT 对 `AESTDTC=YYYY-MM` 补当月 01 日并置 `ASTDTF='D'`（15 条，其中 6 条因此转为 Y），
引擎原实现一律留空。原文档里「未纳入末次给药 + X 天」的限制说明属误归因，已更正。

**引擎 0.4.0 → 0.5.0**（`scripts/adam_build.py`；默认值全部向后兼容）

- `build_adsl(..., population='ALL')` / CLI `--adsl-population ALL|SAFFL|ITT|FAS|PPS`：按分析人群装载
  ADSL 受试者；过滤后为空 → 回退源 DM 全量并 stderr 告警（不产出空 ADSL、不静默失败）。
- `build_adae(..., partial_date_impute='none'|'day-first')` / CLI `--ae-partial-date-impute`：
  `day-first` 仅对 YYYY-MM 补当月 01 日（YYYY 不补，月份未知不猜测），并置 `ASTDTF='D'`。
- `build_adae(..., ae_window_days=None)` / CLI `--ae-window-days N`：把「末次给药 + N 天」上限做成
  SAP 开关（`ASTDT <= TRTEDT + N`）；默认不设上限；TRTEDT 缺失时不做上限判定。
- ADAE 变量集新增 `ASTDTF`（插补标志，ADaMIG v1.1 §4 可追溯性要求）。
- `build_manifest.json` 新增 `buildOptions`（adslPopulation / aeWindowDays / aePartialDateImpute）；
  `--repro-check` 同步透传三项口径，否则无法判定「同过程定义」。
- 同步更新：`pseudocode.py`（ADAE.ASTDTF 新规则 / ADSL.SAFFL 装载口径 / ADAE.TRTEMFL 窗口措辞）、
  `traceability.py`（ADAE.001 去掉过时的 `TRTSDT<=ASTDT<=TRTEDT` 表述）、`define_xml.py`
  （ASTDTF 标签）、`spec_drive.py`（ADAE 默认字段镜像补 ASTDTF）。

**验证**：`tests/` 198 passed / 2 skipped（`test_adam.py` 新增 14 例：人群过滤 6 / 插补 3 / 窗口 3 /
字段契约 1 / 浮点 SEQ 1）；另加固 `SEQ='1.0'` 文本解析（原 `int('1.0')` 直接 ValueError，两处）。
Pilot01 CLI 实跑（ITT + day-first）：ADSL 254、ADAE 1191、TRTEMFL=Y 1126、ASTDTF='D' 15（与 GT 同数）、
`--repro-check` PASS。锚点 8/8 对齐 GT（原 6/8）；TRTEMFL 逐记录一致 1180/1191，残差 11 条全为
「源日期仅到年」——引擎留空不猜、GT 置 N，对 `TRTEMFL="Y"` 分析口径无差异（已在报告披露）。
默认口径（不带开关）仍为 ADSL 306 / TRTEMFL=Y 1120（26 条部分日期记录留空），无回归。

**QA 门禁（ctqa --strict）由红转绿——两项均按「改配置、不动共享组件」处理（用户裁定）**

- `ctqa.config.json` · `static.cjk_allow` 增 3 条**键名形状**正则（`^\s*deid<id>:\s*['"]` /
  `^\s*scan<id>:\s*['"]` / `^\s*gateReg<id>:\s*['"]`），豁免 `wb-deid-page.js` / `wb-deid-i18n.js`
  内嵌双语词典中的中文 zh 值（W0-016）。根因：`wb-deid-page.js` 是 ct-base 单一真源、三页逐字节分发，
  其中的 `I18N.zh` 是**词典本身**而非界面残留，但检查器只自动排除首个 zh/en 块，识别不到第二个词典。
  未改共享组件（改它会波及 sdtm/datacheck 两页）。
- `ctqa.config.json` · `static.dom_id_allow` 增 `deidPrivacyOpt` / `deidDateShiftOpt`（W1-004）。
  根因：两个 checkbox id 由 `wb-deid-page.js` 的 `sw()` 运行时拼出（`id="' + id + '"`），静态扫描看不到定义；
  `getElementById` 侧取到的正是同一渲染产物的元素，非幽灵引用。
- **负向探针**：注入 `var lbl = '真实残留中文'` / `alert('处理完成')` 仍被判死（豁免未放宽成空）；
  词典条目 `deidFoo: '…'` 正常豁免。`static` 块通过 schema 校验。
- **结果**：`ctqa run --layer W0 W1 P3 --strict` → **GREEN**，PASS 218 / FAIL 0 / WARN 1（动态模板提示）/ SKIP 4。

## （未发布 · 本地改动）2026-11-21 深夜 · 口径更正：发送前强制打码

- ct-base §5/§28.17 更正：自有 Coze 端点发送不构成出站/泄密；B 档技能发送前统一强制商业机密打码。
- `adapters/coze_r_gateway_client.py` 改 redact-then-submit，`coze_r_gateway.py` / `coze_r_gateway_configs.json`（1.1.0）同步为新口径。mock 链路 4/4 通过。远端 0 执行，未升版本/发布。

## （未发布 · 本地改动）2026-11-21 深夜 · 接入 B 档 R 统一网关

- 新增 `adapters/coze_r_gateway.py` + `adapters/coze_r_gateway_configs.json`（ct-base 注入副本）与薄壳 `adapters/coze_r_gateway_client.py`（读配置构造 GatewaySpec）。默认 `network: none`、opt-in、仅脱敏/合成数据可出域；本技能 action 见配置（base-R 参数型，运行于 ct-samplesize 共用 Coze 后端 skill=analysis）。未升版本/发布，远端 0 执行。

## （未发布 · 本地改动）2026-11-21 · 修复 adam_basic.R 无效 admiral API（可选 R 模板）

- **动因**：移交文档第六/七部分诊断——`scripts/templates/adam_basic.R` 含实测不存在的调用：`derive_vars_ameta`（admiral 从不导出）、`admiral::vars()`（未导出，应用 `rlang::exprs()`）、`derive_vars_merged(new_vars_values=...)`（无此形参）、`derive_vars_extreme_event(event_flag/false_value/true_value=...)`（非其形参，真实为 `events=list(event(...))`）。
- **处置**：本机 admiral 1.5.0 NAMESPACE + formals 逐一核实后，把 4 处无效调用改为真实等价写法（删除 derive_vars_ameta、改 exprs、内联 new_vars、声明式 event()），并在文件头加「已按 admiral 1.5.0 核实 + 版本漂移须重验」横幅。该模板定位为「可选增强引擎」（主引擎仍是零依赖 Python `adam_build.py`），修复不改变这一定位。
- **验证**：R `parse()` 通过（20 表达式）；Python 剥离注释后核查——代码内 `admiral::` 调用仅剩 derive_vars_aage/derive_vars_extreme_event/derive_vars_merged/event（均真实存在），命名实参全部合法，无 new_vars_values / admiral::vars 残留。
- **边界**：未升版本、未发布、未推送；仅修可选模板，主引擎未动。

## 2026-11-13 · 共享资产契约同步（§11 / §19.2，非 UI 决策变更，页面版本号不变）

按 ct-base 2026-11-13 增补批次同步共享资产：`workbench/wb-list.css` 注入卡片动作统一右列锚点（`.wb-list-cardacts-bottom` + `--wb-cardact-right` / `--wb-cardact-gutter`）；`workbench/tokens.css` 补 `--wb-pill-base` / `--wb-cardact-right` / `--wb-cardact-gutter`；`publish/` 下同名副本一并同步。

采用**精确注入**而非整文件覆盖：ct-base 真源 `wb-list.css` 的字号仍是裸 px，多数叶子已自行令牌化；整文件覆盖会把字号退回裸 px，并可能丢失技能自有令牌/增强，故只替换契约部分、保留其余原文。

**验证**：CSS 花括号平衡；Playwright 实测 `--wb-cardact-right=10px`、`--wb-cardact-gutter=0px`、`--wb-pill-base` 生效，右上/右下动作规则均取 `var(--wb-cardact-right)`、`cardbody` 取 `var(--wb-cardact-gutter)`，页面 JS 错误 0；publish 副本与源逐字节一致。

## 「敏感信息屏蔽」完整子页面全 B 档部署（§27.7 统一规范 · C16 升级） · 2026-11-12（不升技能版本）

- **用户三次裁定**：把 DataCheck 的「敏感信息屏蔽」子页面完整设计写入 ct-base 作为 B 档统一规范，**所有 B 档技能的工作台页面必须包括这一个子页面**，位置放最后或倒数第二（运行历史之上）。SDTM / ADaM 已同步部署。
- **单一真源组件**：新增 `ct-base/workbench/wb-deid-page.js`（`window.WBDeidPage`），由 DataCheck 页面实现（render/bind/词表编辑/Excel·CSV 导入/导出/清空/ct-ctx 时间戳仲裁）移植组件化，内置双语文案字典（§27.7 定稿），语言经 `window.WB_LANG` 自动跟随；三页逐字节分发（MD5 一致），禁止页面级拷贝。
- **词表编辑放开**：三页共用 `wb.dc.deidTerms` + `deid:terms`（时间戳最新者胜），任一 B 档工作台均可编辑；原「编辑入口仅 DataCheck」约束废止（§27.3 同步修订）。实测 DataCheck 写入 → SDTM 读回同步通过。
- **机检/测试**：C16 DEID-VIEW 升级——每页须 views[deid]（双语 label、位置最后或倒数第二）+ 外链组件 + 接入 render/bind；`test_wb_deid_naming.py` 新增三页组件逐字节同源断言（17 passed）。
- **发布**：datacheck publish 白名单加 `wb-deid-page.js`（expected 38）；sdtm publish 整目录收录自动包含；`build_publish.py` 重生成两包，verify PASS。
- **复测**：三页 C1–C16 `0 findings`；schema `0 error`；内嵌 sync ALL GREEN；Playwright 三页 deid 视图渲染、隐私层灰置、闸门 installed、console errors 0。

## 「文档脱敏」→「敏感信息屏蔽」二次命名裁定（§27 / C16 同步） · 2026-11-12（不升技能版本）

- **用户二次裁定**：SAS 数据、SAS 程序等亦涉及商业信息脱敏需求，「文档」装不下全部载体；工作台脱敏子页面主名改为**「敏感信息屏蔽」/ `Sensitive Information Masking`**，按屏蔽对象而非载体命名。「文档脱敏」降为 §28.1 狭义能力名与历史裁定引用，不再用作子页面名。
- **条件允许澄清**：「个人隐私脱敏」在同句明确声明「免费版不提供」时可用（用户原话：「现在的表述就是说个人隐私脱敏，网页版不提供，所以可以这样说。」）；`隐私脱敏`、`商业隐私脱敏`、`De-identification` 家族仍无条件禁用。
- **页面**：workbench.html 导航 / 卡片 / 状态条 / 阻断提示换新名；说明性正文原样保留（叙述动词「脱敏」不受名称纪律约束）；config `views[deid].label_zh/en` 同步，内嵌 `#wb-config` 副本经 `wb_config_embed_sync.py` 同源重写（SYNC ALL GREEN）。
- **机检**：`workbench_page_audit.py` DEID-VIEW 主名断言换新名；禁词表移出「个人隐私脱敏」并新增条件规则（含该词的字符串须同句含「免费版不提供」）；修复「个人隐私脱敏 ⊃ 隐私脱敏」子串误伤。`test_wb_deid_naming.py` 反向探针与条件规则正反例同步（16 passed）。
- **publish**：`build_publish.py` 重生成 `workbench/publish/` 快照，旧 label（`隐私脱敏` / `De-identify`）残留一并清除；server.py 补 `do_HEAD`（预览面板 HEAD 探活此前 501）。
- **复测**：三页 C1–C16 `0 findings`；schema 全量 / Node 闸门 / 分技能 pytest / Playwright 见本轮回归记录。

## 「隐私脱敏」→「文档脱敏」命名裁定 + §27 子页面统一规范（C16） · 2026-11-12（不升技能版本）

- **用户裁定**：「隐私脱敏」名称名实不符，改为「文档脱敏」；候选「数据脱敏」不采用（行业默认指数据库脱敏 / 常绑个人信息去标识化，且与 ct-datacheck「数据质控」混淆）。「文档脱敏」与 `docs/18-desensitize.md` 标题、§28.1 及 B 档永久裁定原话「上传的所有文档都会脱敏才会出站出域」一致。英文由误用的 `De-identification` / `De-identify` 改为 `Document Masking`。
- **三页全量改名**：导航 / 页面主标题 / 卡片 / 状态条 / 阻断提示 / 注释及 DataCheck `config.views[deid].label_zh|en` 统一；内嵌 `CFG_EMBED` 副本由 `wb_config_embed_sync.py --sync` 同源重写。隐私层不再叫「个人隐私脱敏」，改为**独立的「个人隐私层（受试者伪名化／日期偏移）」**，仍默认关闭 / 免费版不提供。三页 + 三份 config 旧名残留扫描清零。代码标识符（`deid` 视图 id、`deid:*` i18n 键、`deid:terms`、`wb-deid*.js`、`WBDeidGate`、`deid_tabular.py`）保持不变。
- **新增 §27**（`ct-base/references/workbench_ui.md`）：命名纪律（三候选评估表、中英对照、禁用词清单、不改的标识符）、7 项必备交付物、**中心页 + 只读状态条架构**（DataCheck 唯一词表编辑页，SDTM/ADaM 只读复用，禁止重复建编辑页）、红线文案口径、C16 交付闸门、三技能现状矩阵。§25 / §26 改为「三项并列必备交付物」并交叉引用；`docs/18-desensitize.md` §28.15 增「UI 命名统一」段。
- **机检 / 护栏**：`workbench_page_audit.py` 新增第 13 项 `DEID-VIEW`（C16，抽为可单测的 `check_deid_view()`；禁用词清零 / 主名称 / 中心页 label 与路由 / 只读状态条与引导文案，**不设豁免**）；新建 `ct-base/tests/test_wb_deid_naming.py` 15 例（含 4 个反向探针：注入旧名、删主名、篡改中心页 label、伪造 B 档空页面经 `audit()` 端到端被抓）。
- **文档同步**：三份 `README_zh-CN.md` 功能名 / 中心页引用 /「00 文档脱敏」卡片；`ct-base` 与 `ct-sdtm` 两份 `wb-deid.js` 注释（保持逐字节一致）。历史 CHANGELOG、§28.14「商业隐私定位」、`deid_tabular.py` 技术注释按 §27.1 保留，不算 UI 回灌。
- **已登记未做（P1）**：`ct-datacheck/workbench/publish/workbench.config.json` 与 `publish/workbench.html` 仍带旧命名，`ct-sdtm` publish 快照另有 §26.6 漂移；按 §18.2「禁止手改快照」，须在发布前用 `build_publish.py` 重生成。**P2**：ct-datacheck 主 config `subtitle` 的「数据不出本机」与 §27.4 收紧口径冲突。另 DataCheck 示例案例（C15 豁免）本轮仍未补。
- **验证**：三页静态机检 C1–C16 0 findings；`--check` 内嵌配置同源 ALL GREEN；pytest 分技能 sdtm 165 / adam 184+2skip / datacheck 397 / ct-base **79**（新增 C16 护栏 15 例）；闸门 Node 43/43；三份 config 全量 schema 0 error；Playwright 标准页面测试 0 findings、闸门三页三路径 ALL PASS；HTTP 运行态三页中英切换新名同步 / 旧名清零 / 闸门 installed / console errors 0，DataCheck `deid` 子页面与 ADaM `validate` 视图另单独实测；thin-links C8/C9、Coze 闭包 26 文件、契约幂等、ADaM ui_check 全过。
- **状态**：未 push 回远端，未部署，未升 Coze 镜像版本。

## §26 示例案例子页面上移为 B 档统一规范 + C15 机检 · 2026-11-12（不升技能版本）

- **用户裁定**：B 档工作台除 §25 强制脱敏模块外，「示例案例」子页面也须作为统一规范写入 ct-base（参考 ct-adam / ct-sdtm 现有实现）。
- **§25 澄清**：旧文本 `WBDeidGate.init({terms, onMapping, onBlock})` **三参写法自 C13 起废弃**，现行四参带 `compliance`（读配置副本 + `resolveCompliance()` fail-closed）；§25 增「并列必备交付物」交叉引用 §26。顺手修掉上一轮 C12 机检行的一处重复句、护栏计数 6→7。
- **新增 §26**：适用范围、7 项必备交付物、`examples[]` 配置契约（A 类 `_zh/_en` 新增强制 / B 类裸键+`_en` 存量兼容 + 裸键兜底）、视图与交互契约、B 档红线交叉约束（零上传零出域、合成化、不得 `markMasked`、文案口径）、C15 交付闸门、三技能现状矩阵。
- **机检 / 契约**：`workbench_page_audit.py` 第 12 项 `EXAMPLES-VIEW`（C15：examples 数据 / views / 路由 / 渲染函数 / 双语 / 语言重渲染）；`workbench.config.schema.json` 为 `examples[].items` 声明 `id`/`level` 必备与双语字段类型，ct-sdtm 副本同步；新建 `ct-base/tests/test_wb_examples_view.py` 10 例（含 2 个反向探针证明机检非恒真）。
- **实证现状**：ct-sdtm 21 条（B 类、静态 section、`wb:langchange`→`wbRenderExamples()`）、ct-adam 20 条（A 类、动态渲染、`switchView(CUR_VIEW)`）、**ct-datacheck 0 条（P1 待补齐，C15 按 §26.6 显式豁免）**。另登记 ct-sdtm publish 快照既有漂移（21 条缺 `you_en`/`bot_en`、缺 `compliance`/`crossSkill`），发布前须用 `build_publish.py` 重生成，本轮未动。
- **验证**：三页机检 C1–C15 0 findings；三份 config 对 schema 全量校验 0 error；C15 护栏 10/10。
- **未做**：未补 ct-datacheck 示例案例实现，未重生成 publish 快照，未 push、未部署、未升 Coze 镜像版本。

## 静态白名单漏登记修复：SDTM 页面乱字符 / B 档闸门漏装 · 2026-11-12（不升技能版本）

- **现象**：本地服务打开 `http://127.0.0.1:8790/workbench.html` 显示为无样式裸文本＋破图（用户描述「乱字符」），另两页正常。
- **根因**：`ct-sdtm/workbench/server.py` 的 `STATIC_ALLOW` 仍是旧版 6 项，页面实际外链 11 项；`wb-app.css` / `wb-thinlink.css` / `ct-ctx-sdk.js` / `wb-deid.js` / **`wb-deid-gate.js`** / `thin-links.js` / `wb-thinlink.js` 全部 404（Playwright 实测 7 条 console error）。CSS 缺失导致排版崩坏；闸门脚本 404 意味着 **B 档出域强制脱敏闸门根本没安装**，属 §28.15 / §25 红线破坏。gzip 响应经 `gzip.decompress` 验证与源文件逐字节一致、HTML 文件为正常 UTF-8 且无 mojibake，非编码问题。
- **修复**：SDTM 白名单补齐 7 项，`_ctype` 给 `.css` / `.js` / `.svg` 补 `; charset=utf-8`；`ct-datacheck/workbench/server.py` 的 `SAFE_STATIC` 补 `/wb-deid-gate.js`（同类漏装）；`ct-adam/workbench/ct-adam-proxy.py` 的 `_MIME` 给 `.svg` 补 charset（该代理按扩展名放行，无 404 缺口）；SDTM 的 gzip 响应补 `Vary: Accept-Encoding`（原缺此头，缓存/预览通道回放压缩字节会出现字形级乱码）。
- **护栏**：`workbench_page_audit.py` 新增第 11 项 `STATIC-ASSETS`（C14），AST 解析 `STATIC_ALLOW` / `SAFE_STATIC` / `_MIME` 三代白名单写法，校验页面全部本地 `src/href` 资产存在且被放行；`test_wb_deid_gate.py` 增 6 例（三页资产放行 + 三服务 charset 声明）。
- **实测**：临时服务（8799 / 8798，跑完即停）下 SDTM 11 项、DataCheck 6 项资产全 200 且带 charset；两页 `WBDeidGate.state.installed=true`、`tier=B`、console errors 0；SDTM 截图恢复完整样式、logo 与中文。
- **未做**：用户已取消三个常驻本地服务，本次未恢复、未重启；未 push 回远端，未部署，未升 Coze 镜像版本。

## 工作台 / 文档 · 2026-11-12（不升技能版本）

## 三项遗留缺陷收敛：ADaM 出站点 / schema 全量 / 内嵌配置同源 · 2026-11-12（不升技能版本）

- **ADaM 单一 Coze 引擎出站点恢复**：11-11 切割浏览器内本地检查器时 `CozeAdam` / `CozeT` / `cozeEndpoint` 被连带删除，「合规校验 → 运行校验」抛 `ReferenceError`。按现行架构重接：仅一条远端 Coze（`skill=adam` 信封）、无 opt-in 勾选、无本地降级；端点 `coze.endpoint` 优先，http(s) 托管态缺省同源 `/api/coze`；出站 payload 一律经 B 档强制闸门。顺带修掉 `validateRun()` 中 `const text` 被脱敏结果重写导致的 `TypeError`，删除 config 残留的 `coze.enabled` 旧开关、补 `running` 双语文案；`tests/test_webguard_proxy.py` 新增 Part F 静态护栏防再次丢失。
- **schema 全量收敛**：`ct-base/workbench/workbench.config.schema.json` 登记三技能 22 项历史扩展键（`capabilities` / `domains` / `examples` / `coze` / `lineageGraph` / `internal` / `note` 等），并修正 `crossSkill.hub` pattern（允许 `ct-sas2r`）、`lists[]` 只强制 `id`、`views[]` 兼容 `label_zh` / `label_en`、登记 `backend.url` 与 `quality.cjkCheck` / `keyAlignCheck`。三份 `workbench.config.json` 现通过 `Draft7Validator` **整份全量校验 0 error**；`ct-sdtm` 的 schema 副本与 ct-base 单一真源逐字节一致。C12 由「仅校验 compliance 子对象」升级为全量校验。
- **内嵌配置同源 + 闸门读配置**：新增 `ct-base/scripts/wb_config_embed_sync.py`（`--check` / `--sync`，按 §18.2 深度相等判定），三页内嵌兜底副本由工具按外置 config 全量重写（SDTM `#wb-config` 由 7 键摘要 → 23 键全量；ADaM 补 `compliance` / `crossSkill` / 新 coze 字典；DataCheck 手写 JS 字面量 → 标准 JSON 全量）。三页 `WBDeidGate.init` 档位改为读配置副本，闸门组件 `resolveCompliance()` 对缺失/降级声明 fail-closed 回落 B/required——配置是只读声明，不是 opt-out 通道。
- **机检 / 实测**：`workbench_page_audit.py` 第 9 项 C12 扩展 + 第 10 项 `CFG-EMBED`（C13）；闸门 Node 单测 43/43、`test_wb_deid_gate.py` 34 例；Playwright 三页三路径 + ADaM `CozeAdam.post` / `validateRun` 实测全通，无 ReferenceError / TypeError。
- **未做**：本次未 push 回远端，未部署，未升 Coze 镜像版本。


## B 档永久裁定：出域强制脱敏闸门 · 2026-11-12（不升技能版本）

- **裁定**：B 档红线**永不放开**；技能包**永不发布**，只通过工作台应用界面交付；B 档工作台**必须搭载脱敏模块**，所有携带上传文档内容的出域请求一律先脱敏再放行，词表未就绪 fail-closed 阻断。规范见 ct-base `docs/18-desensitize.md` §28.15 / `references/workbench_ui.md` §25。
- **本技能落地**：新增 `ct-base/workbench/wb-deid-gate.js` 单一真源并逐字节复制到本工作台；页面接入 `WBDeidGate.init({terms, onMapping, onBlock})`，状态条 / 00 卡 / 词表页补闸门双语文案；词表为空不再是「原样透传」，而是**阻断全部出域上传请求**（本机 127.0.0.1 工作台不受影响）。
- **元数据**：`workbench.config.json` 增 `compliance{tier:B, deidGate:required, skillPackagePublish:forbidden}`；`app.config.json` 增同口径标记；`hub/config/workers.tsv` 注明三行只是工作台应用反代参数、不代表技能包发布。schema 增 `compliance` 对象。
- **机检 / 实测**：`workbench_page_audit.py` 新增第 9 项 `B-DEID-GATE`（C12）；`ct-base/tests/test_wb_deid_gate.js` 36 断言 + `test_wb_deid_gate.py` 20 例；Playwright 三页三路径实测通过（无词表阻断且零网络调用 / 配词表后 body 含占位符 / 本机 `/api` 原样放行）。
- **文案收紧**：旧「云端计算须显式 opt-in 且限已脱敏数据」统一改为「仅已脱敏数据可出域、无 opt-out」；契约真源 `_contract_index.json` 升 1.4.1 并重渲染 `coze_contract.md`，`DEPLOY.md` 同步。SDTM 映射链路保持原始取值**仅在本机运行时成立**，在线部署态同受闸门约束。
- **未做**：本次未 push 回远端；镜像版本号三处仍为 1.3.3，部署前须按 §20 同步升版。

- **§24 薄连接接线**：`crossSkill(role=leaf, hub=ct-sas2r)` + `thin-links.js/json` + `wb-thinlink.js|css` + `data-skill` / mount 节点；新增「规则分配纪律」双语文案、三态连接 pill、ct-ctx 共享词表与顶栏尺寸基线。
- **语言事件（本轮补齐）**：`wbToggleLang()` 派发 `wb:langchange`（§24.4 / C11）。
- **发布元数据（本轮补齐）**：新建 `workbench/app.config.json`，`appId` / `deployedAt` 留空待平台回填，`domainPrefix=ct-adam`；`hub/config/workers.tsv` 已有 pending 登记。`workbench/publish/` 载荷尚未生成，发布前须先建载荷并核对 §13.7 / §20。
- **作用域说明**：ADaM 是 ct-sas2r 五域叶子之一，故声明 `crossSkill`；DataCheck 不在契约内，按 §24.5 不声明。
- **既有失败修复（本轮补齐）**：11-12 远端同步把已归档的 `workbench/local_engine.py` 与 `tests/test_adam_local_engine.py` 带回工作位置，4 个 `/api/build|validate|define` 端点用例与「仅 `/api/coze` 透传」的 proxy 冲突（响应体无 `status` 字段）而失败。按 11-11 同一裁定二次归档到 `_archive/local_engine_20261111/*.restored_20261112`——纯 Move，未删除、未覆盖，与 11-11 原副本 MD5 逐字节一致；`tests/test_webguard_proxy.py` 新增 Part E 两条护栏（`test_local_engine_not_restored` / `test_proxy_has_no_local_compute_routes`），机检归档物不得回灌、proxy 不得复活本地计算路由。验证：180 passed / 2 skipped（此前 193 passed / 4 failed / 2 skipped）。

## 2026-11-11 · 工作台商业脱敏共享化（对齐 DataCheck 集中管理决议）

- 校验评分视图移除独立商业脱敏配置块（v-deid 开关 / v-deidTerms 词表框 / 伪名化、日期偏移两隐私选项）——词表集中管理归 DataCheck「隐私脱敏」页，本页改为只读消费。
- 接入 ct-ctx SDK（ct-ctx-sdk.js + store.html 本地联调拷贝）：init 时拉取共享词表 `deid:terms`（值形 {text,ts,app}）→ `#v-deidHint` 状态行显示词条数；CTX.onChange 跨页实时刷新（DataCheck 侧改动 → 本页自动生效）；store 页不可达 1.5s 后兜底重取；CTX 无词表时回退遗留键 `wb.adam.deidTerms`（只读，不回写）。
- 隐私层（伪名化/日期偏移）恒为关——免费版不提供，与 DataCheck deidFlags 同口径。
- **根治预存 bug ×2**：① `WBDEID.applyText.termRepl` 用数组解构 `[t,code]` 解构 `{t,code}` 对象元素，词表非空时第一条即抛 "not iterable"（此前词表为空永不触发）；② `rows.map` 中 `v=termRepl(v)` 结果未落地——`else nr[c]=raw` 回写原始值，privacy/dateShift 关闭时词表替换全部丢失。
- 验证：新增 tests/e2e_adam_deid_shared.mjs 10/0（配置块移除/共享说明/遗留键回退/跨页 onChange/词表命中与回映射）；八视图全渲染 0 pageerror；内联脚本 node --check 通过。

## 2026-11-11 · A 路线 ADaM 族承接 + 三技能规则分配纪律

> 背景：DataCheck 工作台规则扩展路线 A 原提案把 ADaM 族（ADSL/ADAE/BLFL/TRTEMFL）
> 放进 ct-datacheck；按用户决议「规则应在 SDTM/ADaM/DataCheck 三技能间合理分配，
> 不跨技能设规则」，ADaM 族改由本技能承接（契约层现状已覆盖 BLFL=ABLFL/TRTEMFL，
> 本次补缺口两条），ct-datacheck 只保留跨域续编（DC.111-113）与域无关数据质量
> （DC.201-203）。

- **ADAE-R007 主分析记录须有编码术语**（error，missing_link：AEDECOD 空但 ANL01FL=Y）：
  ANL01FL=Y 的记录须有已编码术语；引擎无 MedDRA 时回退 AETERM，本规则约束回退后仍非空。
- **ADAE-R008 严重不良事件标志取值域**（error，value_in：AESER∈{Y,N,""}）。
- `references/rule_registry.json` 由 `build_rule_registry.py` 重生成（内部契约 30 → 32 条）。
- 验证：`rule_contract.py --self-test` 全部通过（ADAE 边界 4 行 + 规则验收 8 条零失败）。
- ct-sdtm `references/rule_registry.json` notes 同步登记分配纪律（SDTM 单域语义规则
  只在 ct-sdtm CG/CUSTOM 轨）。

## 0.9.7 — 2026-10-30 · PharmaSUG 2026 AI-278 二次深读增量（K5 研究上下文 / K6 血缘变更检测 / 跨技能血缘契约）

> 触发：AI-278 一手 PDF 深读（11 页，tier 由 wechat-secondhand 升为 conference）。
> 首轮（2026-10-08）已吸收 K1 伪代码 / K2 规则契约 / K3 LLM 兜底 / K4 血缘，本次为**增量**——
> 且发现该论文当时未登记 `ct-update/references/paper_ledger.json`，已补登记（防重复深读）。

- **K5 研究上下文准备（P1-3，`scripts/study_context.py`，新增 17 测试）**：落地 §22.23（原为「规划」）。
  Protocol/SAP → 语义分块（4 类标题识别：Markdown / 数字编号 / Section / 全大写）→ 双层检索
  （标题级加权 0.5 + 内容级 0.3 + 正则 0.2）→ 七类派生参数抽取（人群定义 / TEAE 窗 / 基线规则 /
  访视窗 / 日期插补 / 治疗组 / 终点），每条候选带 evidence（文档 + 标题路径 + 原文片段）。
  - **🛡️ 分数纪律**：`match_score` 明定义为检索匹配度，随结果输出 `score_formula` 与免责声明
    （「非准确率、非校准概率，不得作验收阈值」）——针对 AI-278 Figure 3 的 0.74 无计算方法、
    无校准结果这一**论文自身缺陷**设的反面防线。
  - **🔴 人机边界**：`status` 恒 `PENDING`，只产候选不代判，交 `ai_suggestion_adjudicate.py` 裁决。
  - **B 档适配**：论文用云端嵌入稠密检索；改为纯本地确定性词项检索，零联网。
- **K6 血缘快照与离线变更检测（P1-2，`metadata_lineage.py` 增 `--snapshot` / `--diff` / `--txn-log` / `--fail-on-change`，新增 10 测试）**：
  AI-278 的 Detection / Notification 依赖企业平台常驻服务，本技能无 daemon → 等价改造为
  「两次快照比对 → 变更概览 + 影响传播（传递闭包）+ 待办清单（严重度排序 / owner 待分配 / status PENDING）」；
  `--txn-log` 提供 append-only 事务日志（对应论文 timestamped transaction logs）。
  - ⚠️ **实测修复**：初版 `unchanged` 用文件声明的 `graph_hash` 比较，手改 edges 不更新 hash 即被判
    「无变化」（绕过）。改为**按内容重算**哈希，并对声明值不符标记 `hash_mismatch` 告警。
- **跨技能血缘契约 v1.0（P1-1，新增 9 测试）**：`ct-base/references/lineage_contract.md` 立四层节点 ID
  规范与 `*-lineage-bundle.json` 交接格式；`metadata_lineage.py --tfl-consumers` 加载 ct-tlf 真实消费清单，
  内置 `ADAM_TFL_CONSUMERS`（11 条硬编码）降为缺省回退，打通「改 ADaM 变量 → 影响哪张 TFL」断点。
  ct-sdtm 侧 bundle 产出按契约待实现。
- **顺手修复**：路径白名单正则放行 `~`（Windows 8.3 短名 `WINTON~1` 实测误拒合法临时目录）；
  `load_p21_rule_index()` 文件句柄未关闭（ResourceWarning）。
- **验证**：ct-adam 全量 `unittest discover` **180 通过 / 0 失败**（新增 36）；ct-tlf 22 通过。
- **版本同步**：SKILL.md `0.9.6` → `0.9.7`（§3.7 / §3.8 / CLI 示例 / §11 已同步）。

## 0.9.6 — 2026-10-26 · §22.23 RAG 方案结构化提取（规划层）

- **§22.23 P0·h RAG 方案结构化提取**（SKILL.md §10）：方案 PDF→ADaM 派生规则抽取；RAG 优先独立 LLM（准确率 89.0% vs 62.6%）。
- **版本同步**：SKILL.md `version: 0.9.5` → `0.9.6`。

## 0.9.5 — 2026-10-23 · 工作台「宣称功能 100% 可实现」整改：本地七类检查器复活 + 11 项声明未落地缺陷修复

## 仅工作台（不进发布包）· 2026-10-24 冷启动修复（审计 P0/P1/P2，参照 ct-advisor/ct-sdtm 已修模式）

针对 2026-10-24《CT 系列工作台启动 / 后台加载专项审计报告》对 ct-adam 的发现，修复于 `workbench/ct-adam-proxy.py` 与 `workbench/workbench.html`：

- **P0 antiscrape 顶层 init 先于 bind（审计 §二，try 块内缩进法检出）**：模块顶层 try 块内的 `import antiscrape + init_antiscrape()`（自包含优先 + ct-advisor sibling 兜底，含飞书拒止表联网加载）改为懒加载——`_wg_as()` 双检锁按需取用（取用顺序保持原契约：随包注入优先、失败再兜底兄弟技能），bind 完成后 `_wg_as_warm()` 起后台线程预热；`_wg_record`/`_wg_reset_escalation`/`_guard`/`_json_body_cap` 全部调用点改走懒加载 getter。SMB 实测模块导入 0.307s，bind 不再被推迟。
- **P1 §3.3 /api/health 无 no-store**：health 路由经 `_send(..., extra_headers={"Cache-Control": "no-store"})` 输出禁缓存头（防网关边缘缓存吞健康探测应答）。实测响应头已生效。
- **P1 §3.4 顶层 stdlib 重导入**：顶层 `urllib.request`/`urllib.error` 移除，改为 `_coze_request` 与 `/api/coze` 透传分支内按需导入。
- **P2 前端 pill 硬编码 ok（审计 §四.2）**：初始态改 `wb-pill connecting`（不再硬编码就绪），对齐 ct-base §19——乐观就绪（页面由同后端伺服即就绪）+ 350ms 后台验证纠错 + 指数退避 [1.5,3,5,8,12]s ≈30s 判死 + 自愈三入口（visibilitychange/focus/online）；i18n 增 backendOk/backendConnecting/backendCloudErr 双语；CSS 增 connecting/err 态与呼吸动画。
- 验证：py_compile 通过；主 JS 块 `node --check` 通过；起服冒烟 `/api/health` 200 + no-store 头、`/api/config` 200、伺服首页 17 处三态机标记；导入期 `_as_warm_started=False`。
- 原版备份：`workbench/ct-adam-proxy.py.bak_pre_fix_20261024`、`workbench/workbench.html.bak_pre_fix_20261024`。


> 触发：2026-10-23 对最新工作台源码（非已发布页）做全页面逐控件审计——静态配置↔代码对照 + 真实 Chrome 84 项断言 + 真实代理端到端探测。结论：框架合规（守卫 10/10、0 控制台错误、响应式全通过），但**校验页存在「页面文案承诺」与「实际代码能力」直接矛盾**，另有 7 项配置/I18N 声明从未渲染。本版按「宣称即可实现」口径全部整改，而非删文案了事。

- 🔴 **P0-1 本地七类结构化检查器复活（原为只定义、零调用的死代码）**：`REQVARS`/`FLAGVARS`/`SEVORD`/`gradeOf`/`sevUp`/`rowKey`/`parseDate` 等构件接回真实引擎 `adLocalValidate()`，与 `scripts/p21_check.py` 的检查口径同源——① missing-entity（必需变量缺失 / TRTxxA 缺配对 TRTxxAN）② null-check（关键变量 + 人口/分析集标志）③ flag-domain（*FL 仅 Y/N/空、*FN 仅 0/1/空，RFL/PFL 豁免）④ flag-consistency（ABLFL 基准唯一 + TRTEDT≥TRTSDT / AENDT≥ASTDT 日期顺序）⑤ duplicate（按结构类主键：ADSL=USUBJID、BDS=USUBJID+PARAMCD+AVISITN、ADTTE=USUBJID+PARAMCD、OCCDS=USUBJID；*SEQ 唯一性，SRC* 源指针不参与）⑥ varname-format（`^[A-Z][A-Z0-9_]{0,7}$`）⑦ label-length 如实记为未执行、不计分。扣分按 `config.fitness.model`：Reject −10 / Error −3 / Warning −1，单规则封顶 −20，基础 100、下限 0。教学示例分值与指引文案逐字对齐：ADSL 3 Error → **91 分 / A**，BDS 1 Error + 1 Warning → **96 分 / A**。
- 🔴 **P0-2 Data Fitness 评级表从未渲染**：`renderValidate()` 里 `grades` 拼好却未插入返回串（与 `tgts` 同型死变量）。本版插入 `<table class="gtable">`（含 `<thead>`，启用此前从未被 `T()` 调用的 I18N 键 `gradeCol`），A/B/C/D 四档 + 分数区间 + 含义全部可见。顺带修掉 `gradeOf()` 的阈值缺陷——原文对「<50」取到 50，导致 50 分被误判为 D；改为 `<` 开头阈值取 0。
- 🔴 **P0-3 英文态关键提示中文硬编码**：`Vb('needCoze')` / `Vb('noFind')` 在 config 中不存在，落到 JS 内联中文兜底与空字符串。本版在 `validate` 补双语键并删除内联兜底；「远端优先」勾选项改为**独立于端点就绪状态常驻渲染**，使「勾了但无端点」这一真实场景可被明确告知（`needCoze`）并同时给出本地结果，而不是只回一句"需连接远端"。
- **P1-1 构建页「目标数据集下拉」死代码**：`renderBuild()` 生成 `tgts`（config.build.targets 2 项）却从未插入 DOM；该页 `onlineNote` 本就声明"推导逻辑不在浏览器端实现或暴露"。按既有设计口径删除 `tgts` 及 `build` 下 13 个声明未使用的键（targetLabel/srcLabel/pasteLabel/loadSample/convert/download/colHint/noRows/adlbNote/adslHeuristic/onlineResult/targets/sampleEx），不做反向"补一个下拉"的伪实现。
- **P1-2 / P1-3 声明未渲染内容全部落地**：全景页新增「交付物（技能侧产出）」卡渲染 `config.outputs` 12 项（并注明"页面自身只在浏览器内生成 define.xml 与变更影响 CSV"，其余由技能本机产出）；规则卡标题挂 `badgeRules` 徽标（456 条参照规则 · 605 条官方规则可选）。校验页新增 Data Fitness 卡（扣分模型 `fitness.model` + 评级表）、「示例校验发现」卡渲染 `demoIssues` 4 条（AD0005/AD0064/AD0132/AD0043，并明确标注"非你当前数据的结果"）；结果区渲染 `coverageNote`（{n}/{rej}/{err}/{warn} 实参替换）+ 未执行检查器披露 + 输入预检（行数/列数/变量名格式异常）。
- **P1-4 监管市场离线态完全无效**：`sevUp()` 与 `validate.marketUp` 此前从未被调用。本版本地引擎按所选市场升级严重度后计分（pmda/nmpa 将 Warning 升级为 Error），与 `marketNote` 文案一致；远端路径下 market 随信封下发由引擎裁决，避免双重升级。
- **P2 一致性**：① 顶栏补 `<p id="wb-sub" class="wb-sub">` 节点，`applyMeta()` 改为渲染完整副标题（原 `.split('（')[0]` 截断）并设 `title` 供悬浮查看全文；② `adamDatasets[].required:true`（ADSL）改为 `checked disabled`，不可取消勾选，与「必备」语义一致；③ `examples` 20 张卡补 `you_en`/`bot_en`，英文态对白不再滞留中文；④ 七类检查器 `count` 原为 357/32/0/0/0/0/0（后 5 项显示"—"），改为按 `references/pinnacle21_validation_rules/ADaM.json` 456 条真实规则经 `classify_rule()` 归类的结果：missing-entity 65 / null-check 39 / flag-domain 12 / flag-consistency 5 / duplicate 3 / varname-format 1 / label-length 2，并新增 `severity`（命中时严重度）与 `executed`（是否本地可执行）字段；`ruleTiers.p21` 描述澄清「Error 357 / Warning 32 / Reject 4」为 **PMDA 口径**严重度快照，避免被误读为全局口径。
- **顺手修正的口径失真**：`flag-consistency` 描述原含「响应标志互斥」（未实现），收敛为实际实现的 ABLFL 基准唯一 + 日期顺序；hero 第三枚统计 chip 的 "5" 改为由 `CFG.adamDatasets.length` 动态渲染。
- **验证**：`scripts/wb_ui_check.py` 守卫 C1–C7 **10/10 通过**（含 C2 内嵌兜底配置同源）；真实 Chrome 逐控件回归 + 新增本地引擎断言（ADSL 91/A、BDS 96/A、OCCDS 2 Error、ADTTE 2 Error、空数据提示、市场升级、远端降级到本地、下载 CSV）全部通过，控制台错误 0。
- **版本同步**：SKILL.md / AGENTS.md / README(_zh-CN).md / workbench.config.json（含 coze.skill_version）/ 内嵌兜底配置统一 0.9.5。

## 0.9.4 — 2026-10-22 · README 双语同步重构 + 英文版事实修正（ct-base §13.14/§13.16/§13.17）

- **`README_zh-CN.md` 按英文重构版骨架对齐**（沿用同一份 20 案例与实测数值，非另写一套）：7 组能力场景索引（正向推导 / 规格驱动 / 校验与质量门 / 追溯与血缘 / 导出与递交 / 治理与 AI 边界 / 扩展）+ 案例集 20 张（★ 基础 5 / ★★ 进阶 7 / ★★★ 专业 8，均为「你说 → 助手答（摘要）→ 🖥️ 工作台」三段式）+ FAQ 10 条。旧版 18 个 bash 场景收敛为**附录 A 本地快速开始**（§13.3：不设工作台独立章节，本地实操归附录）；补回与英文版同构的产出物清单、与 `ct-sdtm` 的边界、数据与隐私三节；保密声明更新为 ct-base §13.1 最新口径（B 档可公开发布本双语说明 + 白名单文件，其余一律不公开）。
- **`README.md`（英文版）事实修正**：① 三处 "Four-section report" → "Five-section"（0.9.0 起研究级验收报告已是五段式——含失配三类归因，英文版自 0.9.0 起滞后）；② 版本行 v0.9.0 → v0.9.4；③ 使用方式补涉密提示块（B 档数据只用本地全功能版）；④ 安全模型补工作台后端加固句（`CT_PROXY_HOST` 可覆盖绑定 / 扩展名白名单 + 目录锚定 / 安全响应头，与 0.9.3 对应）；⑤ 案例集标题去掉工作台字样（同 §13.3）。
- **校验**：新增双语一致性机检（互链行逐字相同 / 案例 20 张且编号 1–20 无重无跳 / FAQ 各 10 条 / 关键数值中英一致 / 无工作台独立章节 / 版本行一致）共 23 项全部通过。
- **版本同步**：SKILL.md / AGENTS.md / workbench.config.json（含 coze.skill_version）/ 内嵌兜底配置统一 0.9.4。

## 0.9.3 — 2026-10-22 · 同步 ct-base §16.13 闸门更新：proxy 安全响应头 + antiscrape 接口/豁免缺陷修复

> 上游更新：ct-base 1.4.9 修复 §16.13 闸门对元组白名单的误报后，复扫 ct-adam 仍报 P0(C3)/P1(C1)——根因是自包含版 `_STATIC_ALLOWED = set(_MIME)` 为**函数构造**，静态正则无法识别（该漏洞已在 ct-base 1.4.10 修复）。复扫同时暴露 C6 WARN 与两个**真实缺陷**，本版一并修复。

- **安全响应头（§16.13 C6，此前 WARN）**：`ct-adam-proxy.py` 新增 `_security_headers()`，所有响应（含上游直传 `_pipe_response`）统一下发 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`、`Content-Security-Policy: frame-ancestors 'none'; base-uri 'self'; object-src 'none'`。CSP 刻意不用严格 `default-src`——工作台为单文件内联脚本页面，严格策略会掐断页面脚本。
- **`antiscrape.py` v1.0 → v1.1（两个真实缺陷 + 接口补齐）**：
  - 🔴 **`_doc_context_bytes` 整体豁免缺陷（P0 级功能失效）**：原实现按**整个 payload** 计算豁免字节数，`_json_body_cap` 里 `size -= 全量体积` → 任何合法 JSON 都被整体豁免，**10MB 包体闸形同虚设**（实测 11MB `{"x":"aaa…"}` 被放行并转发扣子）。修复为对齐 ct-advisor 完整版语义——只计 `payload["doc_context"]` 字段。修复后实测 11MB 非文档体 → 413（0.1s 短路）。
  - **拒止表写入 API 补齐**：新增 `add_to_denylist(pid, reason, source, ttl_sec)` / `remove_from_denylist(pid)` 与 `_denylist_ttl`（内存实现 + TTL 过期清理），签名对齐完整版。此前自包含版缺这些 API，`tests/test_webguard_proxy.py` 只能在有 ct-advisor sibling 的环境跑通（靠 sibling 兜底才拿到 44/44）——发布包（无 sibling）场景下 Part A 直接 `AttributeError` 崩溃。修复后**无 sibling 环境 44/44 全绿**。
- **验证**：`test_webguard_proxy.py` **44/44 PASS**（镜像副本 + `CT_ADAM_COZE_TOKEN` 注入，无 sibling）；413 探针复现修复前后差异（401 放行 → 413 短路）；`workbench_antiscrape_check.py`（ct-base 1.4.10 修复版）复扫 ct-adam：**P0=0 / P1=0 / WARN=0**；页面文件未改动，响应式与令牌化结论沿用 0.9.2（守卫 C1–C7 10/10、浏览器 21/21）。
- **版本同步**：SKILL.md / AGENTS.md / workbench.config.json（含 coze.skill_version）/ 内嵌兜底配置统一 0.9.3。

## 0.9.2 — 2026-10-22 · 同步 ct-base 页面规范：字号梯度令牌化（§4.5）+ 返回 CT 首页钮（v1.4.5 §5.2）

> 上游更新：ct-base 把 meta-analysis 工作台实测排版参数上升为全家族基线（`references/workbench_ui.md` §4.5），字号梯度由「建议」升级为**强制结构令牌** `--wb-fs-*`（已下沉 `ct-base/workbench/tokens.css`），组件级字号一律 `var(--wb-fs-*)`、**禁止裸 px**；v1.4.5 §5.2 另要求顶栏右侧按钮簇最右端必置返回 CT 首页钮。本次据此对齐工作台。

- **`workbench/tokens.css`**：同步 ct-base 最新版（较旧版多两处）——补 `--wb-fs-{2xl,xl,lg,base,sm,xs,2xs}` 七档结构令牌（注释含 §4.5 梯度表口径与 `--wb-fs-sm` 覆盖 14/14.5px 的收敛说明），`body` 的 `font-size` 改为 `var(--wb-fs-base)`。令牌经 `<link>` 继承，页面不内联重定义。
- **`workbench/workbench.html` 字号令牌化（71 处裸 px 全部消除）**：按 §4.5 梯度映射——24→`2xl`；22/21/20→`xl`；16→`lg`；15→`base`；14.5/14→`sm`；13.5/13→`xs`；11.5/11/10.5/10→`2xs`。另按规范语义做了三档纠正，而非单纯就近取原值：
  - **主交互文字提至 14px**：`.wb-btn` / `.wb-lang` / `.wb-chip` / `.ln-chip` / `.ln-item` / `.cap-toggle` 由 13px（或 11.5px）改为 `--wb-fs-sm`（§4.5 梯度表：按钮/列表/tab/进度属主交互档）；
  - **正文与副信息兜到 13px**：12 / 12.5px（`.cap p` / `.wb-note` / `.wb-cmd` / `.gtable` / `.ex .say` 等）→ `--wb-fs-xs`，满足排版纪律 4「正文与可点击元素 ≥13px」；
  - **13px 以下仅剩非交互微标注**：`cap-no`（序号圆标）、`ds-req`（必需角标）等保留 `--wb-fs-2xs`(11px)，符合该令牌的限定用途。
- **新增返回 CT 首页钮 `#wb-cthome`（v1.4.5 §5.2）**：顶栏右侧按钮簇最右端「离开」位，house SVG + 文字标签；遵循按钮簇语义梯度「状态 `#wb-backend` → 偏好 `#wb-lang` → 对外 `#wb-bug` → 离开 `#wb-cthome`」。目标 URLs 脚本顶部常量 `CT_HOME`（`https://ct.medstatstar.com`，**带协议**——裸域名会被当相对路径解析），`wbGoCtHome()` 取空串时仅告警不跳转（便于本地/发布副本差异化）；标签与 `aria-label`/`title` 同步走 I18N 键 `ctHome`（CT 首页 / CT Home），`applyI18n()` 新增 `[data-i18n-aria]` 处理；纳入 `wbSmokeCheck()` 必需节点。窄屏随 `.wb-btn` 规则达 44px 点击区。
- **`scripts/wb_ui_check.py` 守卫扩展（C1–C5 → C1–C7）**：
  - **C6 字号令牌化**：`C6a` tokens.css 七档 `--wb-fs-*` 齐备；`C6b` html（含内联 `style=""`）零裸 px 字号，失败提示直接给出 §4.5 映射表；`C6c` body 基准已引用 `--wb-fs-base`（缺失判 WARN）。
  - **C7 返回 CT 首页钮**：节点 / `wbGoCtHome()` / `CT_HOME` 常量三者齐备，且 `CT_HOME` 必须是带协议 URL 或相对路径（裸域名判 FAIL）。
- **验证**：`wb_ui_check.py` **10/10 全绿**；真实浏览器回归 **21/21 通过、0 控制台错误**（1400/768/320 三档视口，320px `scrollWidth == 视口宽` 无溢出）；定向校验——body 计算值 15px、按钮 14px、按钮簇顺序正确、切英文后标签/aria 同步为 `CT Home`、360px 下按钮高 44px。
- **版本同步**：SKILL.md / AGENTS.md / workbench.config.json（含 `coze.skill_version`）/ 内嵌兜底配置统一 0.9.2。

## 0.9.1 — 2026-10-21 · Web 层热控对齐 ct-base §20.18.7 纪律⑧⑨ + 429 友好提示（前端韧性）

- **纪律⑧ 自动提升类目隔离**（`workbench/ct-adam-proxy.py`）：`_on_rate_limit_reject` 条件收紧为 `reason == "ratelimit" and cls in _ESCALATE_CLASSES`（新增 `_ESCALATE_CLASSES = {"compute"}`）。local/misc/static/poll 拒绝不再喂提升计数器——根除「正常交互达软限 → 5 次拒绝 → 全类目 1h 封禁 + 跨适配器共享拒止表污染」（ct-samplesize v5.13.20 实锤；ct-base webguard 模板 v1.1）。
- **纪律⑨ 放行即重置**：新增 `_wg_reset_escalation(pid)`（双版本兼容：本地自包含 antiscrape 的 `_reset_rate_count` / ct-advisor 完整版的 `_rl_reject_count.pop`），allow 与 tarpit 双路径调用；`workbench/antiscrape.py` 同步新增 `_reset_rate_count()`——原 `_rate_tbl` 是纯累计计数（连 reset 入口都没有），修复后语义闭环为「连续 5 次、放行即清零」（ct-samplesize v5.13.21 实锤）。
- **前端韧性（429 读 Retry-After）**：`CozeAdam.post` 对 HTTP 429 识别并带出 Retry-After 秒数（禁裸 `net:Error` 误导用户连点）；`cozeTest` 与 `validateRun` 两处呈现改为「请求过多，请约 N 秒后重试 / Rate limited — please retry in ~{s}s」（i18n 词条 `rateLimited`/`netFail`，zh/en）。
- **验证**：C9 机检修复前 2 条（且因后端命名非 server.py 曾被静默跳过——该覆盖漏洞已在 ct-base 检查器修复）→ 修复后 0；`tests/test_webguard_proxy.py` 44/44 PASS；`tests/test_adam.py` 19/19 OK；workbench.html 内联脚本 node --check 通过；版本 SKILL/AGENTS/config/fallback 统一 0.9.1。

## 0.9.0 — 2026-10-20 · §22.18–§22.21 全量落实 + Web 层热控 + 能力卡/Logo + 版本收敛 0.9.0

- **§22.18–§22.21 按 ct-base 1.4.1 规范全量落实（消除与 CHANGELOG 0.8.0 的自相矛盾）**：
  - §22.18 规格 AI 就绪度 Gate（P1·i）：`spec_drive.readiness_gate()` 六项评分，缺项拒绝 `--derive` 并退回规格作者（exit 2 + 缺项清单）。
  - §22.19 读答案即泄漏（P0·f，CL-005）：`adam_build.repro_check` 显式守卫——推导输入仅来自 SDTM 目录，禁 `sdtm_dir == out_dir` 反推；`out_dir` 仅只读基线比对。
  - §22.20 SOP 规则基线 + 100% 追溯（P1·j）：`adam_assert` 合并 AI-201 附录 B（CL-002 CHG⇒BASE / CL-003 AOCCFL⇒TRTEMFL，CRIT）与既有 A01–A10；`traceability.py` 派生↔规格覆盖率 100%。
  - §22.21 失配三类归因（P1·k）：`study_report.classify_mismatches` / Coze `adam_engine.classify_mismatches` 将每项失配归因规格歧义/引擎缺陷/数据问题并回流规格作者；均值不失真、双峰按域分层。
- **Web 层热控（ct-base §9 B 档落地，2026-10-19）**：新增 `workbench/ct-adam-proxy.py`（webguard：分级限速 / 双维限速 / 减速返回 / 并发闸 / JSON 上限 / 30s 超时）；`workbench.html` 新增 `cozeEndpoint()` 同源 `/api/coze` 转发共享后端（Bearer 服务端注入，浏览器不持 token）。四实锤缺陷修复（拒绝短路契约 / keep-alive 污染 / `/run/run` 双拼 404 / token 回退路径）；拒绝响应统一载体（§20.18.4）。
- **工作台展示层**：能力卡交互改造（默认收起 / 展开明细 / 类 SDTM 规格对齐）；Logo 按 ct-base §12 两档重构（B 档深橙 #E8770B + 靛蓝推导符号）；页脚版本号紧随技能名。
- **antiscrape 注入（ct-base §5/§13.16 自包含）**：`workbench/antiscrape.py` 随包注入，`ct-adam-proxy.py` 改为本地优先导入、sibling 仅开发期兜底；消除对 ct-advisor 的 sibling fallback 依赖。
- **版本收敛**：`_ENGINE_VERSION` 0.4.0 → 0.9.0（processDefinitionVersion 指纹同步）；SKILL.md / workbench / AGENTS / README 全量版本号统一为 0.9.0。

## 0.8.0 — 2026-10-19 · Trace Tree schema 固化 + 路由特征最小集 + §22.18–§22.21

- **§22.12 增补**：Trace Tree schema 采用 AI-201 附录 D 八字段（variable_name / spec_ref / source_data / logic_steps / edge_cases 含 FLAGGED / ambiguities / verify_criteria / complexity）；三步工序「出树即 STOP→人审→从已批准树生成代码且注释回链节点」；ADSL 先行试点。
- **§22.13 增补**：路由特征最小集——逐变量计数之外必含 LOCF / 访视窗 / 插补规则（AI-201 ADADAS 误路由实证：97.1% 最低匹配却走全 AI 路由）；阈值须用留出错误集校准。
- **新增义务行**：§22.18 就绪度 Gate（Define-XML 派生前）、§22.19 读答案即泄漏（`--repro-check` 禁以生产输出反推）、§22.20 规则基线（CL-002/003 顺序规则与既有 A01–A10 断言合并去重，追溯 100%）、§22.21 study_report 失配三类归因（均值不失真，双峰分布按域分层）。
- 深度依据：`ct-base/references/qc_ai201_deep_analysis.md`。

## 0.7.0 — 2026-10-19 · §22.10–§22.14 独立 QC 族适配（规范层对齐）

- **§22.10**：AI QC 路径与生产派生路径实例隔离规划（QC 仅见 spec）——Phase1 人工确认门已存在，隔离层待补。
- **§22.11**：三层已有（`--validate-structure` L1 / `--repro-check` L2 / `adam_assert.py` L3）；`study_report.py` 须把列级值匹配率升为必填项。
- **§22.12**：Trace Tree 前置规划，**ADSL 先行试点**（变量复杂度最高）。
- **§22.13**：照搬 AI-201 实证范式——**ADSL/derivation 复杂域默认「AI 生成+加强人审」**，BDS 类简单域可全自动；路由决策写入 `build_manifest.json`。
- **§22.14**：自动 SOP 扫描前置规划（高危一票阻断）。
- 证据与规范原文：`ct-base/references/qc_independence_pharmasug2026.md` + `ct-base/docs/13-ai-generation-governance.md`。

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

## 仅工作台（不进发布包）· 2026-10-23 工作台 UI 规范对齐（ct-base §4.5/§5.2）

- **A 字号令牌化**：wb-list.css 11 处裸 `font-size:<px>` 全部替换为 `var(--wb-fs-*)`（14→sm、13/12→xs、11→2xs、15→base；media 内 input 16px 以 `var(--wb-fs-lg)` 保真，iOS 防聚焦放大功能不变）。
- **C 顶栏按钮基线**：新增 `.wb-topbar .wb-btn,.wb-topbar .wb-lang{min-height:34px; padding:6px 11px}`（ct-base §5.2 2026-10-23 修订；仅顶栏作用域，基规则不动）。
- 验证：机检 A-L 全 OK；Playwright 无头实载 console/pageerror 零错误，body 15px、顶栏钮 34px/14px。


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
