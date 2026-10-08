#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
adtte_derive.py -- ADTTE（time-to-event 分析数据集）派生辅助（本地·零联网）

对标参考（2026-08-29 增量）：RConsortium admiral 生态窗口内（2026-08-28）
新增 admiral-adtte —— 提供标准化的时间-事件终点（OS/PFS/EFS 等）ADaM 派生
语义。此处以纯 Python 实现 ADTTE 关键变量的**确定性派生**：

  PARAMCD/PARAM         终点编码与名称（OS=总生存期、PFS=无进展生存期等）
  STARTDT               起始日期（默认随机化/入组日期）
  ADT                   事件或审查日期
  ADURN                 ADT - STARTDT + 1（日）
  CNSDT / CNSDTC        审查日期（仅审查记录）
  EVENT / CENSOR        事件标志 1/0 与审查标志 0/1
  SRCDOM/SRCVAR         事件来源域/变量（DS 事件编码）

输入：主数据集 CSV（USUBJID + STARTDT 必含）+ 事件表 CSV（USUBJID + 事件日期
或事件编码，可选）。审查规则：指定事件编码集合命中 → EVENT=1；否则按数据最
后可用日期（--censor-date 或主数据集 ENDDT）审查。纯标准库、零联网。

用法示例：
  python adtte_derive.py --main adsl.csv --events ds.csv \
      --event-codes "DEATH" --start-var RFSTDTC --date-var DSSTDTC \
      --paramcd OS --param "Overall Survival" --out adtte.csv
"""
import argparse
import csv
import json
import os
import sys
from datetime import date, datetime


def _parse_date(v):
    """解析常见日期格式（ISO YYYY-MM-DD / YYYYMMDD / 部分日期 YYYY-MM）。"""
    if v is None:
        return None
    s = str(v).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y%m%d", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    # 部分日期 YYYY-MM / YYYY 取月/日下限
    for fmt in ("%Y-%m", "%Y"):
        try:
            d = datetime.strptime(s, fmt)
            return d.date().replace(day=1) if fmt == "%Y-%m" else d.date().replace(month=1, day=1)
        except ValueError:
            continue
    return None


def _read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _fmt_date(d):
    return d.isoformat() if d else ""


def derive(main_rows, event_rows, cfg):
    """核心派生逻辑（可被导入复用）。返回 (输出行列表, 统计 dict)。"""
    start_var = cfg["start_var"]
    date_var = cfg.get("date_var", "")
    event_codes = {str(c).strip().upper() for c in cfg["event_codes"]}
    event_code_var = cfg.get("event_code_var", "DSDECOD")
    censor_date = _parse_date(cfg.get("censor_date"))
    end_var = cfg.get("end_var", "")  # 主数据集的可用末日期（无事件时审查用）

    # 事件表按 USUBJID 索引：取首个命中事件编码的日期
    event_by_subj = {}
    for r in event_rows:
        subj = r.get("USUBJID", "")
        if not subj:
            continue
        code = str(r.get(event_code_var, "")).strip().upper()
        if event_codes and code not in event_codes:
            continue
        d = _parse_date(r.get(date_var, "")) if date_var else _parse_date(r.get("DSSTDTC", ""))
        if d is None:
            continue
        prev = event_by_subj.get(subj)
        if prev is None or d < prev:
            event_by_subj[subj] = d

    out = []
    stats = {"rows": 0, "events": 0, "censored": 0, "missing_start": 0, "missing_date": 0}
    for r in main_rows:
        subj = r.get("USUBJID", "")
        start = _parse_date(r.get(start_var, ""))
        if start is None:
            stats["missing_start"] += 1
            continue

        event_date = event_by_subj.get(subj)
        if event_date is None:
            # 无事件 → 审查：优先 censor_date，其次主数据集 ENDDT/末日期，否则跳过
            cdt = censor_date
            if cdt is None and end_var:
                cdt = _parse_date(r.get(end_var, ""))
            if cdt is None:
                stats["missing_date"] += 1
                continue
            adt, event, censor, cnsdt = cdt, 0, 1, _fmt_date(cdt)
        else:
            adt, event, censor, cnsdt = event_date, 1, 0, ""

        adurn = (adt - start).days + 1
        row = {
            "USUBJID": subj,
            "PARAMCD": cfg["paramcd"],
            "PARAM": cfg["param"],
            "STARTDT": _fmt_date(start),
            "ADT": _fmt_date(adt),
            "ADURN": adurn,
            "EVENT": event,
            "CENSOR": censor,
            "CNSDT": cnsdt,
            "CNSDTC": cnsdt,
            "SRCDOM": cfg.get("srcdom", "DS"),
            "SRCVAR": cfg.get("srcvar", event_code_var),
        }
        out.append(row)
        stats["rows"] += 1
        stats["events" if event else "censored"] += 1
    return out, stats


def main():
    ap = argparse.ArgumentParser(description="ADTTE 时间-事件分析数据集派生（本地）")
    ap.add_argument("--main", required=True, help="主数据集 CSV（USUBJID + 起始日期）")
    ap.add_argument("--events", help="事件表 CSV（USUBJID + 事件日期/编码，可选）")
    ap.add_argument("--event-codes", default="DEATH",
                    help="事件编码集合（逗号分隔，默认 DEATH；为空则全部日期视为事件）")
    ap.add_argument("--start-var", default="RFSTDTC", help="起始日期变量（默认 RFSTDTC）")
    ap.add_argument("--date-var", default="DSSTDTC", help="事件表日期变量（默认 DSSTDTC）")
    ap.add_argument("--event-code-var", default="DSDECOD", help="事件表编码变量（默认 DSDECOD）")
    ap.add_argument("--paramcd", default="OS", help="终点编码（默认 OS）")
    ap.add_argument("--param", default="Overall Survival", help="终点名称")
    ap.add_argument("--censor-date", help="统一审查日期（ISO；未指定时用主数据集 ENDDT）")
    ap.add_argument("--end-var", default="", help="主数据集末日期变量（无事件时审查用，如 EOSDT）")
    ap.add_argument("--srcdom", default="DS", help="事件来源域（默认 DS）")
    ap.add_argument("--out", required=True, help="输出 ADTTE CSV 路径")
    args = ap.parse_args()

    main_rows = _read_csv(args.main)
    event_rows = _read_csv(args.events) if args.events else []

    cfg = {
        "start_var": args.start_var,
        "date_var": args.date_var,
        "event_codes": [c for c in args.event_codes.split(",") if c.strip()],
        "event_code_var": args.event_code_var,
        "paramcd": args.paramcd,
        "param": args.param,
        "censor_date": args.censor_date,
        "end_var": args.end_var,
        "srcdom": args.srcdom,
        "srcvar": args.event_code_var,
    }
    out, stats = derive(main_rows, event_rows, cfg)

    fieldnames = ["USUBJID", "PARAMCD", "PARAM", "STARTDT", "ADT", "ADURN",
                  "EVENT", "CENSOR", "CNSDT", "CNSDTC", "SRCDOM", "SRCVAR"]
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in out:
            w.writerow(r)

    print(f"OK ADTTE 派生完成：{stats['rows']} 行（事件 {stats['events']} / 审查 {stats['censored']}）"
          f"；缺失起始日期 {stats['missing_start']}，缺失可判定日期 {stats['missing_date']}"
          f" -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
