#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
metadata_lineage.py -- ADaM 元数据血缘 + 变更影响传播（K4，源自 PharmaSUG 2026 AI-278 §八）

定位（ct-update 升级项 K4，合并原 [D] 可追溯性元数据 P2 → 升 P1）：
  ct-adam 此前只有引擎输出的运行时可追溯 `TRACE` 列（[D] 可追溯性元数据的起点），
  缺少「变量级血缘图 + 变更影响传播」这一可计算、可查询的层。本模块补齐：

  1) 从 pseudocode.py 的 DERIVATION_RULES（单一真源）构建**有向依赖图**：
       - SDTM 源列   → ADaM 变量（派生来源）
       - ADaM 变量   → ADaM 变量（内部依赖）
       - ADaM 变量   → TFL（下游消费，见 ADAM_TFL_CONSUMERS）
  2) 两类查询：
       - 上游血缘 upstream：某 ADaM 变量由哪些 SDTM 源列 / 中间 ADaM 变量推导
         （对应 [D] 可追溯性元数据，可对接引擎输出的 TRACE 列）。
       - 变更影响 impact：若某 SDTM 源列 / ADaM 变量 / 数据集发生变更，
         哪些 ADaM 变量（及下游 TFL）会受影响（传递闭包）。

  与 [D] 的关系：TRACE 列是「运行时逐行溯源」；本血缘图是「静态、可计算的变量级
  依赖网络」，二者互补——TRACE 回答「这一行怎么来的」，本图回答「改 X 会影响谁」。

  纯标准库（可选 PyYAML 仅用于读取 spec 解析 colmap 别名）；零联网、零外部依赖
  （与 ct-adam C 档红线一致）。
"""

import os
import sys
import json
import re
import argparse
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import pseudocode as P  # DERIVATION_RULES 单一真源

SCHEMA = "ct-adam-lineage-k4/1.0"

# ---------------------------------------------------------------------------
# 域与变量索引
# ---------------------------------------------------------------------------

SDTM_DOMAINS = {"DM", "EX", "AE", "LB", "VS", "RS", "CM", "MH", "DS", "EG"}
ADAM_DATASETS = {"ADSL", "ADAE", "ADLB", "ADVS", "ADRS"}

# 常见 SDTM 列名（用于把裸 token 解析为 SDTM 源列；不在其中的裸 token 一律跳过，
# 避免常量/中文描述产生噪声边）。
SDTM_COLUMNS = {
    "AGE", "AGES", "SEX", "RACE", "ETHNIC", "ARM", "ARMCD", "RANDDT", "TRTSDT",
    "TRTEDT", "TRT01P", "TRT01A", "USUBJID", "SUBJID", "SITEID", "STUDYID",
    "AEDECOD", "AEBODSYS", "AESEV", "AESER", "AEREL", "AEACN", "AESTDTC",
    "AEENDTC", "AETERM", "STRESN", "STRESC", "ORRES", "NRIND", "VISIT",
    "VISITNUM", "DTC", "SEQ", "BLFL", "LOBXFL", "TRT", "DOSE", "STDTC",
}

# ADaM 变量 → 所在数据集列表（由注册表构建）
ADAM_VAR_INDEX = {}
for (_ds, _v) in P.DERIVATION_RULES:
    ADAM_VAR_INDEX.setdefault(_v, []).append(_ds)

# 下游 TFL 消费映射（概念性、可编辑；对接 ct-tlf）。使变更影响可一路追到 TFL。
# 键为 "ADAM:<ds>.<var>"，值为 TFL 标识列表。
ADAM_TFL_CONSUMERS = {
    "ADAM:ADVS.AVAL": ["TFL:疗效-均值变化(EFF-01)", "TFL:应答率(EFF-02)"],
    "ADAM:ADLB.AVAL": ["TFL:实验室-均值变化(LAB-01)", "TFL:实验室-异常值(LAB-02)"],
    "ADAM:ADLB.CHG": ["TFL:实验室-较基线变化(LAB-03)"],
    "ADAM:ADLB.PCHG": ["TFL:实验室-较基线变化%(LAB-04)"],
    "ADAM:ADLB.BASE": ["TFL:实验室-基线值(LAB-05)"],
    "ADAM:ADSL.SAFFL": ["TFL:安全性人群汇总(SAF-01)"],
    "ADAM:ADSL.ITTFL": ["TFL:ITT人群汇总(ANA-01)"],
    "ADAM:ADSL.FASFL": ["TFL:FAS人群汇总(ANA-02)"],
    "ADAM:ADSL.PPSFL": ["TFL:PPS人群汇总(ANA-03)"],
    "ADAM:ADAE.AVAL": ["TFL:不良事件发生率(AE-01)"],
    "ADAM:ADAE.AOCCFL": ["TFL:不良事件首发(AE-02)"],
}

_TOKEN_RE = re.compile(r'[A-Z][A-Z0-9]*(?:\.[A-Z][A-Z0-9]*)*')


def _resolve_sdtm_domain(source_domain, dataset):
    """把规则的 source_domain 解析为一个 SDTM 域（用于裸列名归域）。"""
    sd = (source_domain or "").strip()
    if not sd or sd in ("引擎", "内部"):
        return None
    if "/" in sd:
        # 如 "LB/VS"：BDS 规则按所属数据集选 LB 或 VS
        if dataset == "ADLB":
            return "LB"
        if dataset == "ADVS":
            return "VS"
        return sd.split("/")[0]
    return sd


def _dataset_of_adam_var(var, preferred):
    """解析一个裸 ADaM 变量名所属数据集（优先用当前规则所在数据集）。"""
    if preferred and (preferred, var) in P.DERIVATION_RULES:
        return preferred
    return ADAM_VAR_INDEX.get(var, [None])[0]


def _edges_for_rule(rule):
    """返回该规则（其自身节点为 dst）的全部上游边 (src_node, dst_node)。"""
    ds = rule["dataset"].upper()
    var = rule["variable"].upper()
    dst = f"ADAM:{ds}.{var}"
    src_dom = rule.get("source_domain", "")
    edges = []

    def _add_src(node):
        if node and node != dst:
            edges.append((node, dst))

    # --- (a) 显式 DOMAIN.COLUMN / 裸 token（来自 inputs）---
    raw = " ".join(rule.get("inputs", []))
    # 常量 / 中文描述整段跳过，避免噪声
    if "常量" in raw or "源值透传" in raw:
        # 仍允许其中的 DOMAIN.COLUMN 显式引用（如常量参数化前的真实源），但跳过整段常量
        pass
    for tok in _TOKEN_RE.findall(raw):
        if len(tok) < 2:
            continue
        if "." in tok:
            dom, col = tok.split(".", 1)
            if dom in ADAM_DATASETS:
                _add_src(f"ADAM:{dom}.{col}")
            elif dom in SDTM_DOMAINS:
                _add_src(f"SDTM:{dom}.{col}")
            # 其他（如 "BASE 记录的 AVALC" 拆出的片段）忽略
            continue
        # 裸 token
        if tok in ADAM_VAR_INDEX:
            dsT = _dataset_of_adam_var(tok, ds)
            if dsT:
                ruleT = P.DERIVATION_RULES[(dsT, tok)]
                if ruleT["kind"] == "passthrough":
                    # 透传变量直接源自 SDTM（其真正的源在自身规则里表达）
                    dom = _resolve_sdtm_domain(ruleT.get("source_domain", ""), dsT)
                    if dom and dom in SDTM_DOMAINS:
                        _add_src(f"SDTM:{dom}.{tok}")
                else:
                    _add_src(f"ADAM:{dsT}.{tok}")
        elif tok in SDTM_COLUMNS:
            dom = _resolve_sdtm_domain(src_dom, ds)
            if dom and dom in SDTM_DOMAINS:
                _add_src(f"SDTM:{dom}.{tok}")
        # 其他（内部标志 is_base / post / 常量值等）忽略

    # --- (b) 显式 dependencies（ADaM 内部依赖，已人工校订）---
    for dep in rule.get("dependencies", []) or []:
        dep_u = str(dep).strip().upper()
        if "." in dep_u:
            dom, col = dep_u.split(".", 1)
            if dom in ADAM_DATASETS:
                _add_src(f"ADAM:{dom}.{col}")
            continue
        dsT = _dataset_of_adam_var(dep_u, ds)
        if dsT:
            _add_src(f"ADAM:{dsT}.{dep_u}")

    return edges


def build_graph():
    """构建有向依赖图（前向：src 喂养 dst；反向：dst 依赖 src）。

    返回 (nodes, forward, reverse)：
      nodes   : set(str)
      forward : dict[node, set[node]]   # 沿"下游/受影响"方向
      reverse : dict[node, set[node]]   # 沿"上游/来源"方向
    """
    nodes = set()
    forward = {}
    reverse = {}

    def _link(a, b):
        nodes.add(a)
        nodes.add(b)
        forward.setdefault(a, set()).add(b)
        reverse.setdefault(b, set()).add(a)

    for key, rule in P.DERIVATION_RULES.items():
        ds, var = key
        dst = f"ADAM:{ds}.{var}"
        nodes.add(dst)
        for src, _ in _edges_for_rule(rule):
            _link(src, dst)

    # 下游 TFL 消费边
    for adam_node, tfls in ADAM_TFL_CONSUMERS.items():
        if adam_node in nodes:
            for t in tfls:
                _link(adam_node, t)
                nodes.add(t)

    return nodes, forward, reverse


def _bfs(start, adj):
    seen = set()
    stack = [start]
    while stack:
        n = stack.pop()
        for m in adj.get(n, ()):
            if m not in seen:
                seen.add(m)
                stack.append(m)
    seen.discard(start)
    return seen


def _norm_entity(arg):
    """解析 CLI 实体字符串为图节点。

    - "LB.STRESN" / "VS.STRESN"     → SDTM:LB.STRESN
    - "ADLB.AVAL" / "ADAE.AVAL"     → ADAM:ADLB.AVAL
    - "EX"                          → SDTM:EX（域存在性）
    无法识别则返回 None。
    """
    a = (arg or "").strip().upper()
    if not a:
        return None
    if "." in a:
        dom, col = a.split(".", 1)
        if dom in ADAM_DATASETS:
            return f"ADAM:{a}"
        if dom in SDTM_DOMAINS:
            return f"SDTM:{a}"
        return None
    # 裸 token：域 or 数据集
    if a in SDTM_DOMAINS:
        return f"SDTM:{a}"
    if a in ADAM_DATASETS:
        return f"ADAM:{a}"  # 数据集级（影响分析时展开其全部变量）
    if a in ADAM_VAR_INDEX:
        ds = ADAM_VAR_INDEX[a][0]
        return f"ADAM:{ds}.{a}"
    return None


def impact_analysis(entity, nodes, forward):
    """变更影响传播：返回受 entity 影响的全部下游节点（传递闭包）。"""
    node = _norm_entity(entity)
    if node is None:
        return None, f"无法识别实体: {entity!r}（示例: LB.STRESN / ADLB.AVAL / EX）"
    # 数据集级（无点号，如 ADAM:ADLB）：展开为其全部 ADaM 变量，
    # 且这些变量本身也属"受影响"（数据集变更必然波及其全部变量 + 下游）
    is_dataset_level = node.startswith("ADAM:") and node.count(".") == 0
    if is_dataset_level:
        ds = node.split(":", 1)[1]
        seeds = [n for n in nodes if n.startswith(f"ADAM:{ds}.")]
    else:
        seeds = [node]
    impacted = set(seeds) if is_dataset_level else set()
    for s in seeds:
        impacted |= _bfs(s, forward)
    return impacted, None


def upstream_trace(entity, nodes, reverse):
    """上游血缘：返回推导出 entity 的全部上游节点（传递闭包）。"""
    node = _norm_entity(entity)
    if node is None:
        return None, f"无法识别实体: {entity!r}（示例: ADLB.AVAL / ADSL.PPSFL）"
    if node.startswith("ADAM:") and node.count(".") == 0:
        ds = node.split(":", 1)[1]
        seeds = [n for n in nodes if n.startswith(f"ADAM:{ds}.")]
    else:
        seeds = [node]
    ups = set()
    for s in seeds:
        ups |= _bfs(s, reverse)
    return ups, None


# ---------------------------------------------------------------------------
# 结构化中间表示（emit）
# ---------------------------------------------------------------------------

def emit_lineage():
    """构建变量级血缘中间表示（JSON 友好）。"""
    nodes, forward, reverse = build_graph()
    datasets = {}
    for (ds, var), rule in P.DERIVATION_RULES.items():
        ds = ds.upper()
        var = var.upper()
        node = f"ADAM:{ds}.{var}"
        sdtm_src = sorted(n for n in reverse.get(node, ()) if n.startswith("SDTM:"))
        adam_dep = sorted(n for n in reverse.get(node, ()) if n.startswith("ADAM:"))
        tfl_down = sorted(n for n in forward.get(node, ()) if n.startswith("TFL:"))
        datasets.setdefault(ds, {"variables": []})["variables"].append({
            "variable": var,
            "title": rule.get("title", ""),
            "kind": rule.get("kind", ""),
            "sdtm_sources": sdtm_src,
            "adam_deps": adam_dep,
            "downstream_tfl": tfl_down,
            "reference": rule.get("reference", ""),
        })
    # 每个数据集变量按名称排序
    for ds in datasets:
        datasets[ds]["variables"].sort(key=lambda x: x["variable"])
        datasets[ds]["count"] = len(datasets[ds]["variables"])
    return {
        "schema": SCHEMA,
        "generated_at": datetime.date.today().isoformat(),
        "note": ("本血缘图从 pseudocode.py 的 DERIVATION_RULES（单一真源）构建；"
                 "SDTM 源列来自规则 inputs，ADaM 内部依赖来自 dependencies + inputs 中的 ADaM 变量，"
                 "下游 TFL 来自 ADAM_TFL_CONSUMERS。对应 [D] 可追溯性元数据的可计算层，"
                 "与引擎运行时 TRACE 列互补。口径以 ADaMIG v1.1 / SAP 官方原文为准（⚠️ 官方核实）。"),
        "counts": {
            "adam_variables": sum(len(v["variables"]) for v in datasets.values()),
            "datasets": len(datasets),
            "tfl_consumers": len(ADAM_TFL_CONSUMERS),
        },
        "datasets": datasets,
    }


# ---------------------------------------------------------------------------
# Markdown 渲染
# ---------------------------------------------------------------------------

def _fmt_nodes(ns):
    return ", ".join(sorted(ns)) if ns else "（无）"


def render_markdown(lineage):
    lines = []
    lines.append("# ADaM 元数据血缘图（K4 · Metadata Lineage）")
    lines.append("")
    lines.append(f"- **schema**: `{lineage['schema']}`")
    c = lineage["counts"]
    lines.append(f"- **规模**: {c['adam_variables']} 个 ADaM 变量 / {c['datasets']} 个数据集 / "
                 f"{c['tfl_consumers']} 个 TFL 消费映射")
    lines.append("")
    lines.append("> " + lineage["note"])
    lines.append("")
    for ds, info in lineage["datasets"].items():
        lines.append(f"## {ds}（{info['count']} 个变量）")
        lines.append("")
        for v in info["variables"]:
            lines.append(f"### {v['variable']} — {v['title']}")
            lines.append(f"- **类型**: `{v['kind']}`")
            lines.append(f"- **SDTM 来源**: {_fmt_nodes(v['sdtm_sources'])}")
            lines.append(f"- **ADaM 依赖**: {_fmt_nodes(v['adam_deps'])}")
            lines.append(f"- **下游 TFL**: {_fmt_nodes(v['downstream_tfl'])}")
            if v["reference"]:
                lines.append(f"- **溯源**: {v['reference']}")
            lines.append("")
    return "\n".join(lines)


def render_impact_md(entity, impacted):
    lines = []
    lines.append(f"# 变更影响分析（K4 · Change Impact）")
    lines.append("")
    lines.append(f"- **变更实体**: `{entity}`")
    lines.append(f"- **受影响节点数**: {len(impacted)}")
    sdtm = sorted(n for n in impacted if n.startswith("SDTM:"))
    adam = sorted(n for n in impacted if n.startswith("ADAM:"))
    tfl = sorted(n for n in impacted if n.startswith("TFL:"))
    lines.append("")
    lines.append(f"**受影响 ADaM 变量（{len(adam)}）**: {_fmt_nodes(adam) if adam else '（无）'}")
    lines.append("")
    lines.append(f"**受影响 TFL（{len(tfl)}）**: {_fmt_nodes(tfl) if tfl else '（无）'}")
    lines.append("")
    lines.append(f"**上游 SDTM 源（{len(sdtm)}）**: {_fmt_nodes(sdtm) if sdtm else '（无）'}")
    lines.append("")
    return "\n".join(lines)


def render_upstream_md(entity, ups):
    lines = []
    lines.append(f"# 上游血缘追溯（K4 · Upstream Lineage）")
    lines.append("")
    lines.append(f"- **目标实体**: `{entity}`")
    lines.append(f"- **上游节点数**: {len(ups)}")
    sdtm = sorted(n for n in ups if n.startswith("SDTM:"))
    adam = sorted(n for n in ups if n.startswith("ADAM:"))
    lines.append("")
    lines.append(f"**直接/间接 SDTM 源（{len(sdtm)}）**: {_fmt_nodes(sdtm) if sdtm else '（无）'}")
    lines.append("")
    lines.append(f"**中间 ADaM 变量（{len(adam)}）**: {_fmt_nodes(adam) if adam else '（无）'}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="ADaM 元数据血缘 + 变更影响传播（K4）")
    ap.add_argument("--emit", action="store_true", help="导出血缘中间表示（默认 JSON）")
    ap.add_argument("--impact", help="变更影响分析：实体（LB.STRESN / ADLB.AVAL / EX）")
    ap.add_argument("--impact-dataset", help="变更影响分析：整个数据集（ADLB / ADVS / ...）")
    ap.add_argument("--upstream", help="上游血缘追溯：ADaM 变量（ADLB.AVAL / ADSL.PPSFL）")
    ap.add_argument("--out", help="导出路径；以 .md 结尾输出 Markdown")
    args = ap.parse_args()

    nodes, forward, reverse = build_graph()
    out_text = None
    out_obj = None

    def _writelines(md):
        nonlocal out_text
        out_text = md

    if args.impact or args.impact_dataset:
        ent = args.impact or args.impact_dataset
        impacted, err = impact_analysis(ent, nodes, forward)
        if err:
            print("[错误] " + err)
            sys.exit(2)
        out_obj = {"entity": ent, "impacted": sorted(impacted),
                   "counts": {"adam": sum(1 for n in impacted if n.startswith('ADAM:')),
                              "tfl": sum(1 for n in impacted if n.startswith('TFL:')),
                              "sdtm": sum(1 for n in impacted if n.startswith('SDTM:'))}}
        _writelines(render_impact_md(ent, impacted))

    elif args.upstream:
        ups, err = upstream_trace(args.upstream, nodes, reverse)
        if err:
            print("[错误] " + err)
            sys.exit(2)
        out_obj = {"entity": args.upstream, "upstream": sorted(ups),
                   "counts": {"adam": sum(1 for n in ups if n.startswith('ADAM:')),
                              "sdtm": sum(1 for n in ups if n.startswith('SDTM:'))}}
        _writelines(render_upstream_md(args.upstream, ups))

    else:
        # 默认：emit 血缘
        lineage = emit_lineage()
        out_obj = lineage
        _writelines(render_markdown(lineage))

    if args.out:
        if args.out.endswith(".md"):
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(out_text)
            print(f"[血缘] Markdown 已写入 {args.out}")
        else:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(out_obj, f, ensure_ascii=False, indent=2)
            print(f"[血缘] JSON 已写入 {args.out}")
    else:
        print(out_text)


if __name__ == "__main__":
    main()
