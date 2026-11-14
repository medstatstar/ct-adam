#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ct-adam/workbench/local_engine.py — ADaM 服务端本地确定性引擎（B 档·零联网·仅本机）

与 Coze 端 src/adam_engine.py 同构：复用 ct-adam 自身 scripts/ + references/
pinnacle21_validation_rules/ 的真实实现，提供三条本地动作：

  - run_build(files)        : SDTM CSV → ADSL / ADAE / ADLB / ADVS / ADTTE
  - run_validate(files)      : ADaM CSV → Pinnacle 21 七类 + Data Fitness Score + Gate
  - run_define_lint(define)  : define.xml 文本 → T1 层自校验

所有数据只在 127.0.0.1 本机内存 / 临时目录中流转，临时目录用完即删，不发起任何
外部请求。本文件为上一轮会话规划的 ADaM「服务端本地可跑」能力回归重建版
（原 local_engine.py 与 proxy /api/build|validate|define 端点在本会话前丢失）。
"""
import os
import sys
import io
import csv
import json
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL_DIR, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import adam_build          # noqa: E402
import p21_check           # noqa: E402
import define_xml          # noqa: E402


# ---------------------------------------------------------------------------
# 输入解析 / 输出序列化基元
# ---------------------------------------------------------------------------
def _files_to_rows(files):
    """[{'name':'dm.csv','csv':'STUDYID,...'}, ...] → {DOMAIN: [row-dict]}。

    文件名前缀即域名：dm.csv → DM、adsl.csv → ADSL、adae.csv → ADAE。
    """
    out = {}
    for f in (files or []):
        name = (f.get("name") or "").strip()
        csv_text = f.get("csv") or ""
        dom = name.split(".")[0].upper()
        if not dom:
            continue
        try:
            rd = csv.DictReader(io.StringIO(csv_text))
            recs = [dict(r) for r in rd]
        except Exception:
            recs = []
        out.setdefault(dom, []).extend(recs)
    return out


def _rows_to_csv(rows, cols):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols or [])
    w.writeheader()
    for r in (rows or []):
        w.writerow({c: (r.get(c, "") if r.get(c) is not None else "") for c in (cols or [])})
    return buf.getvalue()


def _pack(result):
    """归一化 (rows, fields) → {rows, columns, csv}。"""
    if isinstance(result, dict):           # build_bds 形态 {name:(rows,fields)}
        return {k: _pack(v) for k, v in result.items()}
    rows, fields = result
    cols = list(fields) if fields else (list(rows[0].keys()) if rows else [])
    return {"rows": len(rows), "columns": cols, "csv": _rows_to_csv(rows, cols)}


# ---------------------------------------------------------------------------
# 动作 1：build（SDTM → ADaM）
# ---------------------------------------------------------------------------
def run_build(payload):
    """SDTM CSV → ADSL / ADAE / ADLB / ADVS / ADTTE。

    payload = {'files': [{'name':'dm.csv','csv':'...'}, ...]}
    返回 {'status':'ok', 'datasets': {NAME: {'rows','columns','csv'}}}
    """
    rows = _files_to_rows(payload.get("files"))
    dm = rows.get("DM", [])
    ex = rows.get("EX")
    ae = rows.get("AE")
    lb = rows.get("LB")
    vs = rows.get("VS")

    adsl_rows, adsl_fields = adam_build.build_adsl(dm, ex_rows=ex, ae_rows=ae)
    # build_bds 内含 ADAE 推导；ADTTE 复用其结果
    bds = adam_build.build_bds(adsl_rows, ae=ae, lb=lb, vs=vs)
    adae = bds.get("ADAE", ([], []))
    adtte = adam_build.build_adtte(adsl_rows, adae=adae[0] if isinstance(adae, tuple) else adae)

    datasets = {}
    datasets["ADSL"] = _pack((adsl_rows, adsl_fields))
    if isinstance(adae, tuple):
        datasets["ADAE"] = _pack(adae)
    datasets.update(_pack(bds))
    datasets["ADTTE"] = _pack(adtte)
    # 仅保留真正产出的数据集
    datasets = {k: v for k, v in datasets.items()
                if isinstance(v, dict) and v.get("rows", 0) > 0}
    return {"status": "ok", "datasets": datasets}


# ---------------------------------------------------------------------------
# 动作 2：validate（ADaM → P21 + Fitness + Gate）
# ---------------------------------------------------------------------------
def run_validate(payload):
    """ADaM CSV → Pinnacle 21 七类检查 + Data Fitness Score + Gate。

    payload = {'files':[{'name':'adsl.csv','csv':'...'}], 'market':'all'}
    返回 {'status','findings','fitness':{score,grade,grade_label,by_sev},'gate','coverage'}
    """
    rows = _files_to_rows(payload.get("files"))
    market = payload.get("market", "all")
    tmp = tempfile.mkdtemp(prefix="ct_adam_val_")
    try:
        for dom, recs in rows.items():
            if not recs:
                continue
            cols = list(recs[0].keys())
            with open(os.path.join(tmp, dom.lower() + ".csv"), "w",
                      newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                for r in recs:
                    w.writerow(r)
        datasets = p21_check.load_datasets_dir(tmp)
        rules = p21_check.load_rules(p21_check.DEFAULT_RULES)
        findings, coverage = p21_check.run_checks(datasets, rules, market)
        score, grade, grade_label, by_sev, _ = p21_check.fitness_score(findings)
        gate = "blocked" if by_sev.get("Reject", 0) > 0 else "passed"
        return {
            "status": "ok",
            "findings": findings,
            "fitness": {
                "score": score,
                "grade": grade,
                "grade_label": grade_label,
                "by_sev": dict(by_sev),
            },
            "gate": gate,
            "coverage": coverage,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# 动作 3：define-lint（define.xml → T1 自校验）
# ---------------------------------------------------------------------------
def run_define_lint(payload):
    """define.xml 文本 → T1 层自校验。

    payload = {'define_xml': '<ODM ...>...</ODM>'}
    返回 {'status','findings','coverage'}
    """
    xml_text = payload.get("define_xml", "") or ""
    tmp = tempfile.mkdtemp(prefix="ct_adam_def_")
    try:
        xp = os.path.join(tmp, "define.xml")
        with open(xp, "w", encoding="utf-8") as f:
            f.write(xml_text)
        rules = define_xml.load_def_rules(define_xml.DEFAULT_DEF_RULES)
        findings, coverage = define_xml.check_define_xml(xp, rules)
        return {"status": "ok", "findings": findings, "coverage": coverage}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# 自检入口（供测试 / 部署前冒烟）
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print(json.dumps({
        "ok": True,
        "abilities": ["run_build", "run_validate", "run_define_lint"],
        "modules": ["adam_build", "p21_check", "define_xml"],
    }, ensure_ascii=False))
