#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
refresh_p21_rules.py — Pinnacle 21 规则库增量刷新（P3 治理脚本）

设计纪律（对齐方案 §7 / B 档红线）：
  - **默认（无参数 / --check）只打印更新流程，绝不联网、绝不写文件**。
    这是为了让本地静态规则快照（references/pinnacle21_validation_rules/*.json）
    的刷新动作对操作员透明、可审计、可复核。
  - 显式 `--fetch SRC` 才执行刷新：SRC 为**本地目录或文件**，将其复制到
    references/pinnacle21_validation_rules/，然后调用 build_rule_registry 重新生成
    references/rule_registry.json（统一注册表）。仍不联网。
  - 仅当同时传入 `--allow-network` 且 SRC 为 http(s) URL 时才走 urllib 下载，
    并打印醒目警告（属例外路径，非默认）。

为什么这样设计：
  Pinnacle 21 规则会随 CDISC 标准版本演进。ct-adam 将其固化为本地只读快照以保证
  确定性（同输入同输出、离线可跑）。本脚本把"何时/从哪/怎么更新快照"标准化，
  避免随手覆盖导致结果不可复现。所有刷新均记录到 rule_registry.json 的 generated
  字段与本次输出的摘要，便于审计追溯。

用法：
  python scripts/refresh_p21_rules.py                  # 仅打印当前快照 + 更新流程
  python scripts/refresh_p21_rules.py --check          # 同上
  python scripts/refresh_p21_rules.py --fetch /path/to/new_rules   # 本地目录/文件刷新
  python scripts/refresh_p21_rules.py --fetch https://.../ADaM.json --allow-network
"""

import argparse
import json
import os
import shutil
import sys
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "references")
RULES_DIR = os.path.join(REF, "pinnacle21_validation_rules")
REGISTRY = os.path.join(REF, "rule_registry.json")

RULE_FILES = {
    "ADaM": "ADaM.json",
    "SDTM": "SDTM.json",
    "Define-XML": "Define-XML.json",
}

PIN21_DOCS = (
    "https://www.pinnacle21.com/validation/",
    "https://www.cdisc.org/standards",
)


def _print_procedure(current):
    print("=" * 72)
    print("Pinnacle 21 规则库刷新流程（P3 治理）")
    print("=" * 72)
    if current:
        print(f"当前快照生成于 : {current.get('generated', '未知')}")
        print(f"当前 P21 规则数 : {len(current.get('p21_rules', []))}")
        print(f"当前内部契约数 : {len(current.get('internal_contracts', []))}")
    else:
        print("当前快照       : 未找到 rule_registry.json")
    print("-" * 72)
    print("默认模式不联网、不写文件。请按下列步骤人工刷新本地只读快照：")
    print()
    print("  1) 从官方获取最新规则 JSON（需联网，由操作员在受控环境完成）：")
    for u in PIN21_DOCS:
        print(f"       - {u}")
    print("     目标文件：ADaM.json / SDTM.json / Define-XML.json")
    print()
    print(f"  2) 将下载的文件放入：{RULES_DIR}")
    print()
    print("  3) 运行本脚本执行刷新（复制 + 重新生成统一注册表）：")
    print("       python scripts/refresh_p21_rules.py --fetch <含新JSON的目录或文件>")
    print()
    print("  4) 复核输出摘要（旧规则数 → 新规则数），确认无异常后提交变更。")
    print("=" * 72)


def _load_current():
    if os.path.exists(REGISTRY):
        try:
            return json.load(open(REGISTRY, encoding="utf-8"))
        except Exception:
            return None
    return None


def _resolve_src_files(src, rules):
    """返回 {rule_key: 源文件路径}。"""
    out = {}
    if os.path.isdir(src):
        for k, fn in RULE_FILES.items():
            if rules and k not in rules:
                continue
            p = os.path.join(src, fn)
            if os.path.exists(p):
                out[k] = p
    elif os.path.isfile(src):
        # 单文件：按文件名匹配 rule key
        base = os.path.basename(src)
        for k, fn in RULE_FILES.items():
            if base == fn or (rules and k in rules and len(rules) == 1):
                out[k] = src
                break
        if not out:
            # 无法识别，按 rules 首个尝试
            if rules:
                out[rules[0]] = src
    return out


def _fetch_network(url, dest):
    """例外路径：仅 --allow-network + URL 时调用。"""
    import urllib.request
    import ssl
    ctx = ssl.create_default_context()
    print(f"[警告] 即将联网下载（例外路径）：{url}")
    print("[警告] 下载内容将作为本地只读快照固化，请确认来源可信。")
    urllib.request.urlretrieve(url, dest, context=ctx)
    return dest


def _stamp():
    return datetime.date.today().strftime("%Y%m%d")


def _safe_copy(src, dest):
    """复制到 dest；若目标受写保护（共享盘既有文件），回退写 dest.new_YYYYMMDD。

    返回 (actual_path, fell_back:bool)。
    """
    try:
        shutil.copy2(src, dest)
        return dest, False
    except PermissionError:
        alt = f"{dest}.new_{_stamp()}"
        shutil.copy2(src, alt)
        return alt, True


def _safe_regen_registry():
    """重新生成统一注册表；写保护时回退到 .new 路径。返回 (path, fell_back)。"""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "build_rule_registry", os.path.join(HERE, "build_rule_registry.py"))
    br = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(br)
    try:
        br.main(["--out", REGISTRY])
        return REGISTRY, False
    except PermissionError:
        alt = f"{REGISTRY}.new_{_stamp()}"
        br.main(["--out", alt])
        return alt, True


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pinnacle 21 规则库增量刷新（P3）")
    ap.add_argument("--check", action="store_true",
                    help="仅打印当前快照与更新流程（默认行为）")
    ap.add_argument("--fetch", metavar="SRC",
                    help="刷新源：本地目录/文件（复制并重新生成注册表）")
    ap.add_argument("--rules", nargs="*", choices=list(RULE_FILES.keys()),
                    help="仅刷新指定规则（默认全部）")
    ap.add_argument("--allow-network", action="store_true",
                    help="允许 SRC 为 http(s) URL（联网下载，例外路径）")
    args = ap.parse_args(argv)

    current = _load_current()
    rules = args.rules or list(RULE_FILES.keys())
    fell_back = []  # 因写保护回退生成的 .new 文件，结束时提示用户替换

    # 默认 / --check：只打印流程
    if not args.fetch:
        _print_procedure(current)
        return 0

    src = args.fetch
    is_url = src.lower().startswith(("http://", "https://"))
    if is_url and not args.allow_network:
        print("[错误] SRC 为 URL 但缺少 --allow-network；为遵守 B 档零联网纪律，"
              "默认拒绝联网。请改为本地路径，或在明确知情下加 --allow-network。",
              file=sys.stderr)
        return 3

    os.makedirs(RULES_DIR, exist_ok=True)
    copied = {}
    for k, fn in RULE_FILES.items():
        if k not in rules:
            continue
        dest = os.path.join(RULES_DIR, fn)
        if is_url:
            # URL 仅支持单文件精确匹配
            if (fn == os.path.basename(src) or src.lower().endswith(fn.lower())
                    or (len(rules) == 1)):
                tmp = os.path.join(RULES_DIR, fn + ".downloading")
                _fetch_network(src, tmp)
                actual, fb = _safe_copy(tmp, dest)
                os.remove(tmp)
                copied[k] = actual
                if fb:
                    fell_back.append(actual)
                    print(f"[复制·回退] {src} -> {actual}（原文件受写保护，请手工替换 {dest}）")
                else:
                    print(f"[复制] {src} -> {actual}")
            else:
                print(f"[跳过] URL 无法映射到 {fn}", file=sys.stderr)
        else:
            srcs = _resolve_src_files(src, [k])
            if k in srcs:
                actual, fb = _safe_copy(srcs[k], dest)
                copied[k] = actual
                if fb:
                    fell_back.append(actual)
                    print(f"[复制·回退] {srcs[k]} -> {actual}（原文件受写保护，请手工替换 {dest}）")
                else:
                    print(f"[复制] {srcs[k]} -> {actual}")
            else:
                print(f"[跳过] 在 {src} 未找到 {fn}", file=sys.stderr)

    if not copied:
        print("[错误] 未复制任何规则文件，终止。", file=sys.stderr)
        return 4

    # 重新生成统一注册表（写保护时回退到 .new）
    try:
        reg_path, reg_fb = _safe_regen_registry()
        if reg_fb:
            fell_back.append(reg_path)
            print(f"[注册表·回退] 已生成 {reg_path}（请手工替换 {REGISTRY}）")
    except Exception as e:
        print(f"[错误] 重新生成 rule_registry.json 失败：{e}", file=sys.stderr)
        return 5

    new = _load_current() or (json.load(open(reg_path, encoding="utf-8"))
                              if os.path.exists(reg_path) else None)
    old_n = len(current.get("p21_rules", [])) if current else 0
    new_n = len(new.get("p21_rules", [])) if new else 0
    print(f"[完成] 规则快照已刷新：P21 规则 {old_n} -> {new_n} 条；"
          f"生成日期 {new.get('generated') if new else 'N/A'}")
    if fell_back:
        print("-" * 72)
        print("以下文件因目标受写保护而以 .new 回退生成，请手工替换对应原文件：")
        for f in fell_back:
            print(f"  - {f}")
        print("-" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
