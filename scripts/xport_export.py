#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ct-adam · U6 XPT 导出 (scripts/xport_export.py)

纯本地、零联网：将 ADaM CSV 转换为 SAS Transport (.xpt) 文件，支持 v5 / v8，
可选写入变量标签（label_map，来源于 ADaMIG 元数据）。

为何采用纯 Python struct 编码（而非 xport 库）：
  - 本环境 xport==3.2.1 的 v56.dump 在写出时会丢弃变量标签（label 字段），
    而 FDA 递交要求变量标签随数据一起导出；
  - xport.v89.dump 直接 NotImplementedError，v8 不可用；
  因此这里用自包含 struct 编码，完全掌控 label 字段与 v8 头记录，
  且不引入任何外部网络依赖（仅标准库）。

XPORT 数值格式：IBM 主机 8 字节双精度浮点（big-endian），与 SAS / pandas
read_sas / R haven 一致；字符字段左对齐、右补空格，ISO-8859-1 编码，
按任务要求截断到 200 字节。变量标签写入 namestr 的 40 字节 label 字段。

CLI（默认不启用，仅在显式调用时执行）：
    python xport_export.py --input a.csv --output a.xpt [--version v5|v8] [--labels labels.json]

返回（export_to_xpt）：{"rows":int,"variables":[...],"version":str,"dataset":str}
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import os
import struct
import sys

# ---------------------------------------------------------------------------
# XPORT 头记录常量（v5 严格对齐 pandas.io.sas.sas_xport 的 _correct_* 字节串，
# 以保证 pandas.read_sas 可无损读回验证；v8 为 SAS v8 传输格式对应的规范头）。
# 优先复用 pandas 内部常量，缺失时回退到等价的硬编码常量，确保模块自包含。
# ---------------------------------------------------------------------------
try:  # pragma: no cover - 仅用于精确对齐，pandas 必然存在
    from pandas.io.sas.sas_xport import (  # type: ignore
        _correct_line1 as _LIB_V5,
        _correct_header1 as _MEMBER_V5,
        _correct_header2 as _DSCRPTR_V5,
        _correct_obs_header as _OBS_V5,
    )
    _HAVE_PANDAS_CONST = True
except Exception:  # pragma: no cover
    _HAVE_PANDAS_CONST = False
    _LIB_V5 = (
        "HEADER RECORD*******LIBRARY HEADER RECORD!!!!!!!"
        "000000000000000000000000000000    "
    )
    _MEMBER_V5 = (
        "HEADER RECORD*******MEMBER  HEADER RECORD!!!!!!!"
        "000000000000000001600000000"
    )
    _DSCRPTR_V5 = (
        "HEADER RECORD*******DSCRPTR HEADER RECORD!!!!!!!"
        "000000000000000000000000000000    "
    )
    _OBS_V5 = (
        "HEADER RECORD*******OBS     HEADER RECORD!!!!!!!"
        "000000000000000000000000000000    "
    )

# 单条 namestr 记录固定 140 字节（标准 XPORT，非 VAX 的 136）
_NAMESTR_SIZE = 140
_FIELD_STRUCT = ">hhhh8s40s8shhh2s8shhl52s"
assert struct.calcsize(_FIELD_STRUCT) == _NAMESTR_SIZE

_CHAR_MAX = 200  # 任务要求：字符字段截断到 200 字节


# ---------------------------------------------------------------------------
# IBM 8 字节双精度 <-> IEEE 754 double（XPORT 数值标准格式）
# 算法同 xport 库参考实现（ieee_to_ibm / ibm_to_ieee），此处自包含实现。
# ---------------------------------------------------------------------------
def ieee_to_ibm(value) -> bytes:
    """IEEE 754 double -> IBM 主机 8 字节浮点（big-endian）。"""
    if value is None:
        return b"\x5f" + b"\x00" * 7  # SAS '.' 缺失 -> 读回为 NaN
    f = float(value)
    if f == 0.0 and not math.isnan(f):
        return b"\x00" * 8
    if math.isnan(f):
        return b"\x5f" + b"\x00" * 7
    if math.isinf(f):
        raise ValueError("XPORT 不支持无穷大数值")

    bits = struct.pack(">d", f)
    ulong, = struct.unpack(">Q", bits)
    sign = (ulong & (1 << 63)) >> 63            # 1-bit 符号
    exponent = ((ulong & (0x7FF << 52)) >> 52) - 1023  # 11-bit 指数
    mantissa = ulong & 0x000FFFFFFFFFFFFF        # 52-bit 尾数

    if exponent > 248:
        raise OverflowError("数值过大，超出 IBM 浮点表示范围")
    if exponent < -260:
        return b"\x00" * 8  # 超小量按 0 处理

    # IEEE 尾数隐含 1.x；IBM 隐含 0.x，需补偿
    mantissa = 0x0010000000000000 | mantissa
    # 指数：base 2 -> base 16
    quotient, remainder = divmod(exponent, 4)
    exponent = quotient
    mantissa <<= remainder
    exponent += 1        # 补偿隐含位
    exponent += 64       # IBM  Excess-64

    sign <<= 63
    exponent <<= 56
    return struct.pack(">Q", sign | exponent | mantissa)


# ---------------------------------------------------------------------------
# CSV 读取与类型推断（仅用标准库 csv 模块，零外部依赖）
# ---------------------------------------------------------------------------
def _read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return [], []
    return rows[0], rows[1:]


def _infer_types(header, data, char_max=_CHAR_MAX):
    """返回 [(name, is_numeric, width)]，并对每列做类型推断。

    - 全部非空值可解析为 float -> 数值型（固定 8 字节 IBM 双精度）
    - 否则 -> 字符型（宽度 = min(列内最大字节长度, 200)，至少 1）
    """
    ncol = len(header)
    specs = []
    columns = [[] for _ in range(ncol)]
    for r in data:
        for i in range(ncol):
            columns[i].append(r[i] if i < len(r) else "")

    for i, name in enumerate(header):
        col = columns[i]
        is_num = True
        maxlen = 0
        for v in col:
            s = "" if v is None else str(v)
            if s == "":
                continue
            maxlen = max(maxlen, len(s.encode("iso-8859-1", "replace")))
            try:
                float(s)
            except ValueError:
                is_num = False
        if is_num:
            specs.append((name, True, 8))
        else:
            width = max(1, min(maxlen, char_max))
            specs.append((name, False, width))
    return specs


# ---------------------------------------------------------------------------
# XPORT 头记录构造
# ---------------------------------------------------------------------------
def _pad80(s: str) -> bytes:
    return s.encode("ascii", "replace").ljust(80, b" ")


def _now_str() -> str:
    return datetime.datetime.now().strftime("%d%b%y:%H:%M:%S").upper()


def _library_header(version: str) -> bytes:
    if version == "v8":
        return _pad80(_LIB_V5.replace("LIBRARY", "LIBV8", 1))
    return _pad80(_LIB_V5)


def _real_header() -> bytes:
    # prefix(24) + version(8) + OS(8) + _(24) + created(16) = 80
    sasver = "9.4    "
    sasos = "WIN     "
    return _pad80("SAS     SAS     SASLIB  " + sasver + sasos + " " * 24 + _now_str())


def _second_header() -> bytes:
    return _pad80(_now_str())


def _member_headers(version: str, dsname: str):
    if version == "v8":
        mh = _pad80(_MEMBER_V5.replace("MEMBER ", "MEMBV8 ", 1) + "140  ")
        dscr = _pad80(_DSCRPTR_V5.replace("DSCRPTR", "DSCPTV8", 1))
    else:
        mh = _pad80(_MEMBER_V5 + "140  ")
        dscr = _pad80(_DSCRPTR_V5)

    sasver = "9.4    "
    sasos = "WIN     "
    now = _now_str()
    if version == "v8":
        ds = dsname.ljust(32)[:32]
        data = "SAS     " + ds + "SASDATA " + sasver + sasos + now
    else:
        ds = dsname.ljust(8)[:8]
        data = "SAS     " + ds + "SASDATA " + sasver + sasos + " " * 24 + now
    mh_data = _pad80(data)
    # modified(16) + _(16) + label(40) + type(8) = 80
    mh_sec = _pad80(now + " " * 16 + " " * 40 + " " * 8)
    # XPORT 顺序：MEMBER 头 -> DSCRPTR 头 -> member 数据 -> 第二 member 数据
    return [mh, dscr, mh_data, mh_sec]


def _namestr_header(nvar: int, version: str) -> bytes:
    kind = "NAMSTV8" if version == "v8" else "NAMESTR"
    # 前缀固定 48 字节，使 nvar 落在 [54:58]（pandas 解析位置）
    prefix = "HEADER RECORD*******" + kind + " HEADER RECORD!!!!!!!"
    # 校正前缀长度，避免星号/空格计数偏差导致记录非 80 字节
    prefix = prefix.ljust(48, "0")[:48]
    nvar_field = "%04d" % nvar
    rec = prefix + "0" * (54 - 48) + nvar_field + "0" * (80 - 54 - 4)
    assert len(rec) == 80, f"namestr header len={len(rec)}"
    return rec.encode("ascii", "replace")


def _obs_header(version: str) -> bytes:
    if version == "v8":
        return _pad80(_OBS_V5.replace("OBS     ", "OBS     ", 1))
    return _pad80(_OBS_V5)


# ---------------------------------------------------------------------------
# 主导出函数
# ---------------------------------------------------------------------------
def export_to_xpt(csv_path, xpt_path, label_map=None, version="v5") -> dict:
    """将 ADaM CSV 转为 .xpt（SAS Transport v5 / v8）。

    参数
    ----
    csv_path  : str         输入 CSV 路径
    xpt_path  : str         输出 .xpt 路径
    label_map : dict|None   {变量名: 标签}，可选，来自 ADaMIG 元数据
    version   : str         "v5" | "v8"

    返回
    ----
    dict : {"rows":int, "variables":[str], "version":str, "dataset":str}
    """
    version = str(version).lower()
    if version not in ("v5", "v8"):
        raise ValueError("version 仅支持 v5 / v8")

    label_map = label_map or {}

    header, data = _read_csv(csv_path)
    if not header:
        raise ValueError("CSV 无表头，无法导出 XPT")
    specs = _infer_types(header, data)

    # 数据集名：取文件名，去 adam_ 前缀，截断到 8(v5) / 32(v8)
    base = os.path.splitext(os.path.basename(csv_path))[0]
    if base.lower().startswith("adam_"):
        base = base[5:]
    dsname = base.upper()[:(32 if version == "v8" else 8)]
    if not dsname:
        dsname = "DATASET"

    # namestr 记录
    pos = 0
    namestrs = []
    for idx, (name, is_num, width) in enumerate(specs, start=1):
        ntype = 1 if is_num else 2
        label = label_map.get(name, "")
        label_b = label.encode("iso-8859-1", "replace")[:40].ljust(40, b" ")
        name_b = name.encode("ascii", "replace")[:8].ljust(8, b" ")
        rec = struct.pack(
            _FIELD_STRUCT,
            ntype,        # ntype   1=数值 2=字符
            0,            # nhfun   哈希（恒 0）
            width,        # nlng    观测中字段长度
            idx,          # nvar0   变量序号
            name_b,       # nname   变量名
            label_b,      # nlabel  变量标签（≤40 字节）
            b" " * 8,     # nform   输出格式
            0,            # nfl
            0,            # nfd
            0,            # nfj     0=左对齐
            b" " * 2,     # nfill   保留
            b" " * 8,     # niform  输入格式
            0,            # nifl
            0,            # nifd
            pos,          # npos    字段偏移
            b" " * 52,    # rest
        )
        namestrs.append(rec)
        pos += width

    namestr_blob = b"".join(namestrs)
    if len(namestr_blob) % 80:
        namestr_blob += b" " * (80 - len(namestr_blob) % 80)

    # 观测记录（流式拼接，末尾补齐到 80）
    obs_blob = b""
    for r in data:
        rec = b""
        for i, (name, is_num, width) in enumerate(specs):
            raw = r[i] if i < len(r) else ""
            s = "" if raw is None else str(raw)
            if is_num:
                if s.strip() == "":
                    rec += b"\x5f" + b"\x00" * 7  # 缺失
                else:
                    try:
                        rec += ieee_to_ibm(float(s))
                    except (ValueError, OverflowError):
                        rec += b"\x5f" + b"\x00" * 7
            else:
                b = s.encode("iso-8859-1", "replace")[:width].ljust(width, b" ")
                rec += b
        obs_blob += rec
    if len(obs_blob) % 80:
        obs_blob += b" " * (80 - len(obs_blob) % 80)

    out = bytearray()
    out += _library_header(version)
    out += _real_header()
    out += _second_header()
    out += b"".join(_member_headers(version, dsname))
    out += _namestr_header(len(specs), version)
    out += namestr_blob
    out += _obs_header(version)
    out += obs_blob

    with open(xpt_path, "wb") as f:
        f.write(bytes(out))

    return {
        "rows": len(data),
        "variables": [s[0] for s in specs],
        "version": version,
        "dataset": dsname,
    }


# ---------------------------------------------------------------------------
# CLI（默认不启用，仅显式调用时执行）
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="ct-adam U6 XPT 导出（纯本地，SAS Transport v5/v8）")
    ap.add_argument("--input", required=True, help="输入 ADaM CSV 路径")
    ap.add_argument("--output", required=True, help="输出 .xpt 路径")
    ap.add_argument("--version", default="v5", choices=["v5", "v8"],
                    help="XPT 版本（默认 v5）")
    ap.add_argument("--labels", default=None,
                    help="变量标签 JSON 文件 {var: label}（可选，来自 ADaMIG 元数据）")
    args = ap.parse_args(argv)

    label_map = None
    if args.labels:
        with open(args.labels, "r", encoding="utf-8") as f:
            label_map = json.load(f)

    info = export_to_xpt(args.input, args.output,
                         label_map=label_map, version=args.version)
    print(f"[完成] XPT 已写出：{args.output}")
    print(f"[统计] 版本 {info['version']} | 数据集 {info['dataset']} | "
          f"变量 {len(info['variables'])} | 行 {info['rows']}")
    print(f"[变量] {', '.join(info['variables'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
