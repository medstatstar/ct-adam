#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""antiscrape — ct-adam 随包注入的 Web 层共享身份/拒止表模块（自包含，零依赖）。
v1.1（2026-10-22）：补拒止表写入 API（add_to_denylist / remove_from_denylist / TTL），
对齐 ct-advisor 完整版接口，使 tests/test_webguard_proxy.py 在无 sibling 的
发布包环境也能全量通过（此前靠 sibling 兜底才跑到 44/44）。

提供 ct-adam-proxy.py 所用的接口（ct-base §9 webguard）：
  init_antiscrape()          初始化拒止表（内存，可选飞书链路降级）
  compute_pseudoid(ip)       由 IP 计算聚合 pseudoid（NAT 正解，不暴露真 IP）
  _is_denylisted(pid)        是否命中拒止表（含 TTL 过期清理）
  add_to_denylist(pid, ...)  写入拒止表（可选 TTL）
  remove_from_denylist(pid)  移出拒止表（解封）
  _on_rate_limit_reject(pid) 连续违规 -> controltbl 自动提升（仅计费类，§20.18.7 纪律⑧）
  _reset_rate_count(pid)     放行即重置连续违规计数（§20.18.7 纪律⑨，2026-10-21 新增）
  _record_event(d)           遥测事件（本地 JSONL + 可选飞书；永不阻断主路径）
  _doc_context_bytes(data)   计算 doc_context 字节数（JSON 上限豁免核算）

与 ct-advisor 同 salt / 同公式 -> 同一张 controltbl，Web 层封的浏览器 IP 直连 Coze 时同步生效。
ct-base §5/§13.16：本模块随 ct-adam 发布包注入（workbench/antiscrape.py），发布包自包含、无 sibling fallback。
"""
import hashlib
import hmac
import json
import os
import threading
import time

_SALT = b"ct-adam-webguard-2026"
_lock = threading.Lock()
_denylist = set()
_denylist_ttl = {}   # pid -> 到期 epoch（秒）；缺省/0 = 永久。对齐完整版接口
_rate_tbl = {}


def init_antiscrape():
    return True


def compute_pseudoid(ip):
    if not ip:
        return "wg:unknown"
    h = hmac.new(_SALT, ip.encode("utf-8", "replace"), hashlib.sha256).hexdigest()
    return "wg:" + h[:16]


def _is_denylisted(pid):
    # TTL 过期清理与判定在同一把锁内完成（_lock 非重入，禁止锁内调用持锁函数）
    now = time.time()
    with _lock:
        for p in [p for p, exp in _denylist_ttl.items() if exp and exp <= now]:
            _denylist.discard(p)
            _denylist_ttl.pop(p, None)
        return pid in _denylist


def add_to_denylist(pid, reason="", source="manual", ttl_sec=None):
    """写入拒止表（对齐 ct-advisor 完整版签名：ttl_sec；自包含版为内存实现）。

    ttl_sec 为秒数，None/<=0 表示永久。返回是否新加入（重复写入返回 False）。
    完整版另有飞书链路持久化；自包含版进程重启即失效——发布态由 proxy 的
    自动提升路径在运行期持续写入，语义不受影响。
    """
    if not pid:
        return False
    with _lock:
        new = pid not in _denylist
        _denylist.add(pid)
        if ttl_sec and ttl_sec > 0:
            _denylist_ttl[pid] = time.time() + ttl_sec
        else:
            _denylist_ttl.pop(pid, None)
    if new:
        _record_event({"ev": "denylist_add", "pid": pid,
                       "reason": reason, "source": source})
    return new


def remove_from_denylist(pid):
    """移出拒止表（解封 / 管理面用）。返回是否原本在表内。"""
    with _lock:
        was = pid in _denylist
        _denylist.discard(pid)
        _denylist_ttl.pop(pid, None)
    if was:
        _record_event({"ev": "denylist_remove", "pid": pid})
    return was


def _on_rate_limit_reject(pid):
    with _lock:
        _rate_tbl[pid] = _rate_tbl.get(pid, 0) + 1
        if _rate_tbl[pid] >= 5:
            _denylist.add(pid)


def _reset_rate_count(pid):
    """放行即重置（§20.18.7 纪律⑨，2026-10-21）：allow/tarpit 路径调用。

    语义闭环：连续拒绝计数，中间任一次放行即清零——封禁条件是「连续 5 次」
    而非「累计 5 次」。缺此重置时计数器跨会话累计，偶尔 burst 几次即凑满
    阈值误封（ct-samplesize v5.13.21 实锤；ct-base webguard 模板 v1.1）。
    与 ct-advisor 完整版 antiscrape 的 `_rl_reject_count.pop` 同义。"""
    with _lock:
        _rate_tbl.pop(pid, None)


def _record_event(d):
    try:
        log = os.environ.get("CT_ADAM_WG_TELEMETRY",
                             os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                          "webguard_telemetry.jsonl"))
        with _lock:
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.time(), **(d or {})},
                                   ensure_ascii=False) + "\n")
    except Exception:
        pass


def _doc_context_bytes(data):
    """估算 payload 中 doc_context 文档体的字节量（JSON 包体上限豁免核算，§9.3-3）。

    对齐 ct-advisor 完整版语义：**只计 doc_context 字段**，不计整个 payload。
    自包含版曾按整个 payload 计算——任何合法 JSON 都被「整体豁免」，
    10MB 包体闸形同虚设（2026-10-22 修复；复现：11MB `{"x":"aaa…"}` 应 413 却放行）。
    doc_context 可能是 dict（本地默认产出）或 str（已序列化信封）；其余形态不计。
    文档体本身已被 Coze 侧 MAX_TEXT_CHARS / MAX_FILE_B64_CHARS 兜底截断，
    豁免不引入新滥用面。
    """
    dc = (data or {}).get("doc_context") if isinstance(data, dict) else None
    if not dc:
        return 0
    try:
        if isinstance(dc, str):
            return len(dc.encode("utf-8"))
        if isinstance(dc, (dict, list)):
            return len(json.dumps(dc, ensure_ascii=False).encode("utf-8"))
    except Exception:
        return 0
    return 0
