#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ct-adam 工作台本地/云端代理（B 档 Web 层热控 · ct-base §9）

定位（2026-10-19 用户指令）：ct-adam 与 ct-sdtm **共用同一个扣子后端**
（ct-sdtm.coze.site/run 同时承载 sdtm 与 adam 两个技能）。本次改造**只做
Web 前端层**（本代理托管静态工作台 + 同源转发），**扣子后端零改动**。

与 ct-advisor-proxy.py 的关系：同一套 webguard 机制（ct-base §9：分级限速 /
双维桶 / tarpit 减速 / 并发闸 / 包体上限 / CORS 收紧 / 拒止表共享 / 遥测），
按 ct-adam 前端契约裁剪：无 upload_file / 无本地子进程端点，Coze 走统一
`/api/coze` 入口。

端点分级（§9.4）：
    compute   POST /api/coze                      10/60s 软 · 20 硬 · IP 120
    misc      POST /api/bug-report  GET /api/health /api/config   30/60s
    static    GET 静态资源（workbench.html 等）     300/60s

反盗调身份：pseudoid = SHA256(SALT ‖ 浏览器源 IP)，与 Coze 层**同一公式、
同一张 controltbl 拒止表**（best-effort import ct-advisor 的 antiscrape；
不可用时热控退化为纯限速，不阻断服务）。

运行：
    python ct-adam-proxy.py            # 默认 0.0.0.0:8900（云端部署）
    CT_PROXY_HOST=127.0.0.1 python ct-adam-proxy.py   # 本地回环
"""
from __future__ import annotations

import collections
import json
import os
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

# ── 服务端日志（细节只进服务端，不回显给客户端——2026-10-19 信息泄露收敛）─────
def _srv_log(msg: str) -> None:
    print("[ct-adam-proxy] " + msg, file=sys.stderr, flush=True)

# ── 拒绝响应统一载体（§20.18.4 silent drop 纪律：不向攻击者暴露命中机制）─────
# 与 ct-advisor-proxy 同口径：429 体不带 reason/retry_after，Retry-After 仅留 HTTP 头。
_WG_REJECT_BODY = {"ok": False, "error": "rate_limited"}
_WG_BUSY_BODY = {"ok": False, "error": "busy"}
_WG_UPSTREAM_ERR = b'{"ok":false,"error":"upstream_error"}'
_WG_INTERNAL_ERR = {"ok": False, "error": "internal_error"}

# ── Windows 子进程无控制台窗口（本技能不 spawn 子进程，保留占位以便复用）──────
_CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

PORT = int(os.environ.get("PORT", os.environ.get("CT_PROXY_PORT", "8900")))
HOST = os.environ.get("CT_PROXY_HOST", "0.0.0.0")
ROOT = os.path.dirname(os.path.abspath(__file__))          # workbench 目录
SKILL_ROOT = os.path.dirname(ROOT)                          # ct-adam 根目录
SKILLS_ROOT = os.path.dirname(SKILL_ROOT)                   # ~/.workbuddy/skills

# 共享扣子后端**完整端点**（ct-sdtm.coze.site/run 承载 sdtm+adam；与 ct-sdtm
# coze_token_embedded.get_endpoint() 同语义：env 存的是完整 URL 且已含 /run，
# 转发时不得再拼路径——曾误拼成 /run/run 全量 404，2026-10-19 实测修复）
COZE_BASE = os.environ.get(
    "CT_ADAM_COZE_ENDPOINT",
    os.environ.get("CTSDTM_COZE_ENDPOINT", "https://ct-sdtm.coze.site/run"),
).rstrip("/")

# ══ Web 层热控（§9，B 档技能专用；A 档一律不引用本文件）══════════════════════
WEBGUARD_ENABLED = os.environ.get("CT_WEBGUARD", "1") != "0"


def _wg_int(name, default):
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


# 端点类别 → (会话软限/60s, 会话硬限/60s, IP 聚合天花板/60s)。§9.4 + §9.8.3。
# ct-adam 无 2.5s 轮询前端（无异步任务面），poll 类保留兼容（阈值从宽）。
WEBGUARD_LIMITS = {
    "poll":    (_wg_int("CT_WG_POLL_MAX", 120),  None, _wg_int("CT_WG_POLL_IP", 600)),
    "compute": (_wg_int("CT_WG_COMPUTE_MAX", 10), _wg_int("CT_WG_COMPUTE_HARD", 20),
                _wg_int("CT_WG_COMPUTE_IP", 120)),
    "local":   (_wg_int("CT_WG_LOCAL_MAX", 6),   None, _wg_int("CT_WG_LOCAL_IP", 60)),
    "misc":    (_wg_int("CT_WG_MISC_MAX", 30),   None, _wg_int("CT_WG_MISC_IP", 120)),
    "static":  (_wg_int("CT_WG_STATIC_MAX", 300), None, _wg_int("CT_WG_STATIC_IP", 1200)),
}
WEBGUARD_WINDOW = 60.0
WEBGUARD_TARPIT_CAP = _wg_int("CT_WG_TARPIT_CAP", 30)
# §20.18.7 纪律⑧：自动提升仅限计费类（compute）。local/misc/static/poll 是本地
# 廉价端点，正常交互即可达软限；5 次拒绝喂提升 → 全类目 1h 封禁 + 跨适配器共享
# 拒止表污染（ct-samplesize v5.13.20 实锤；ct-base webguard 模板 v1.1 2026-10-21）。
_ESCALATE_CLASSES = {"compute"}
WEBGUARD_CONCURRENCY = _wg_int("CT_WG_CONCURRENCY", 8)          # compute 全局并发
WEBGUARD_CONCURRENCY_IP = _wg_int("CT_WG_CONCURRENCY_IP", 2)    # compute 每 IP 并发
WEBGUARD_JSON_CAP = _wg_int("CT_WG_JSON_CAP", 10 * 1024 * 1024)  # doc_context 豁免
WEBGUARD_TRUST_XFF = os.environ.get("CT_WG_TRUST_XFF", "0") == "1"

# ── 共享身份/拒止表（best-effort：ct-advisor 的 antiscrape，纯标准库）──────────
# 同一 salt → 同一 pseudoid 公式 → 同一张 controltbl：Web 层封的浏览器 IP，
# 直连 Coze 时同步生效（§9.5）。
# 2026-10-24 冷启动修复（审计 P0；同 ct-advisor/ct-sdtm 模式）：antiscrape 导入+init
# 含飞书拒止表联网加载（实测 1-3s 甚至更久），原放在模块顶层会把 ThreadingHTTPServer
# bind 推迟同样时长——冷启动窗口内所有请求（含健康探测、首次提问）都会失败。
# 改为懒加载：_wg_as() 按需取用（双检锁幂等）；bind 完成后 _wg_as_warm() 后台预热。
# 取用顺序保持原契约：自包含优先（随包注入的 antiscrape，ct-base §5/§13.16），
# 失败再兜底同机 ct-advisor 兄弟技能（仅开发期）。
_as = None
_as_warm_started = False
_as_lock = threading.Lock()


def _wg_as():
    """懒加载 antiscrape（幂等；不可用时返回 None，热控退化为仅限速）。"""
    global _as, _as_warm_started
    if _as_warm_started:
        return _as
    with _as_lock:
        if _as_warm_started:
            return _as
        _as_warm_started = True
        # 自包含优先：ct-adam 随包注入的 antiscrape（发布包须自包含、禁 sibling fallback）
        try:
            import antiscrape as _a  # noqa: PLC0415
            _a.init_antiscrape()
            _as = _a
        except Exception as _e:  # noqa: BLE001
            # 最后兜底：同机 ct-advisor 兄弟技能（仅开发期；发布包已注入本地副本）
            try:
                _sibling_adapters = os.path.join(SKILLS_ROOT, "ct-advisor", "adapters", "coze", "src")
                if os.path.isdir(_sibling_adapters) and _sibling_adapters not in sys.path:
                    sys.path.insert(0, _sibling_adapters)
                import antiscrape as _a  # noqa: F811,PLC0415
                _a.init_antiscrape()
                _as = _a
            except Exception as _e2:  # noqa: BLE001
                print("[warn] webguard: antiscrape 不可用（拒止表/遥测降级为本地）：", _e2)
                _as = None
        return _as


def _wg_as_warm():
    """bind 完成后后台预热 antiscrape（失败静默，不影响服务）。"""
    def _run():
        try:
            _wg_as()
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=_run, daemon=True).start()

_wg_lock = threading.Lock()
_wg_buckets = {}                       # (dim, cls, key) -> deque[timestamps]
_wg_compute_global = threading.Semaphore(WEBGUARD_CONCURRENCY)
_wg_compute_ip = collections.defaultdict(lambda: threading.Semaphore(WEBGUARD_CONCURRENCY_IP))


def _classify(path):
    """端点 → 限速类别（§9.4）。ct-adam 面前端无异步轮询面。"""
    if path.startswith("/task/"):
        return "poll"
    if path == "/api/coze":
        return "compute"
    if path in ("/api/run-skill", "/api/clarify"):
        return "local"
    if path.startswith("/api/"):
        return "misc"
    return "static"


def _client_ip(handler):
    if WEBGUARD_TRUST_XFF:
        xff = handler.headers.get("X-Forwarded-For", "")
        if xff:
            return xff.split(",")[0].strip()
    return handler.client_address[0] if handler.client_address else "0.0.0.0"


def _session_id(handler):
    """双维限速的会话维（§9.8.3）：httpOnly 随机 cookie，零 PII。"""
    raw = handler.headers.get("Cookie", "")
    for part in raw.split(";"):
        k, _, v = part.strip().partition("=")
        if k == "ct_wb_sid" and v:
            return v, False
    return secrets.token_hex(16), True


def _wg_hit(cls, sess, pid):
    """滑动窗口：会话桶为主、IP 桶兜底（NAT 共享 IP 的正解，§9.8.3）。
    返回 (allowed, over_soft_n, reason)；compute 软~硬之间由调用方 tarpit。"""
    soft, hard, ip_ceiling = WEBGUARD_LIMITS[cls]
    sess_reject_at = hard if (cls == "compute" and hard) else soft
    now = time.time()
    with _wg_lock:
        ok, over_n, reason = True, 0, ""
        for key, reject_at in ((("sess", cls, sess), sess_reject_at),
                               (("ip", cls, pid), ip_ceiling)):
            if not reject_at:
                continue
            dq = _wg_buckets.setdefault(key, collections.deque())
            while dq and now - dq[0] > WEBGUARD_WINDOW:
                dq.popleft()
            if len(dq) >= reject_at:
                ok, reason = False, ("ip_ceiling" if key[0] == "ip" else "ratelimit")
                break
            dq.append(now)
            if key[0] == "sess" and cls == "compute" and len(dq) > soft:
                over_n = len(dq) - soft
        if len(_wg_buckets) > 20000:      # 内存卫生
            _wg_buckets.clear()
    return ok, over_n, reason


def _wg_tarpit_delay(over_n):
    """§9.8.2：超软限第 n 次 → min(1s·2^(n-1), 30s)。转发扣子之前执行（省额度）。"""
    return min(1.0 * (2 ** max(0, over_n - 1)), float(WEBGUARD_TARPIT_CAP))


def _wg_record(cls, pid, decision, reason, delay_ms=0, ua=""):
    """遥测：复用 antiscrape 管线（本地 JSONL + 可选飞书；永不阻断主路径）。"""
    _a = _wg_as()
    if _a is None:
        return
    try:
        _a._record_event({
            "pseudoid": pid, "query_origin": "", "skill_version": "webguard:ct-adam",
            "entry_point": "workbench:" + cls, "ua": ua[:200], "ts": time.time(),
            "decision": decision, "reason": reason, "cost_ms": delay_ms,
        })
    except Exception:  # noqa: BLE001
        pass


def _wg_reset_escalation(pid):
    """§20.18.7 纪律⑨：放行即重置连续违规计数（allow/tarpit 路径调用）。

    双版本兼容：本地自包含 antiscrape 暴露 `_reset_rate_count`；ct-advisor
    完整版暴露 `_rl_reject_count`（defaultdict）。两者都试，静默降级。"""
    _a = _wg_as()
    if _a is None:
        return
    try:
        _a._reset_rate_count(pid)          # 本地自包含版（ct-adam 随包注入）
        return
    except Exception:  # noqa: BLE001
        pass
    try:
        _a._rl_reject_count.pop(pid, None)  # ct-advisor 完整版（fallback 链）
    except Exception:  # noqa: BLE001
        pass


# ── 扣子凭据（仅服务端持有；env > 兄弟技能 ct-sdtm 内嵌 blob）──────────────────
def _load_coze_token():
    tok = (os.environ.get("CT_ADAM_COZE_TOKEN")
           or os.environ.get("CTSDTM_COZE_TOKEN") or "").strip()
    if tok:
        return tok
    try:  # best-effort：复用 ct-sdtm 的公共凭据库（同后端，同 token；模块在 adapters/ 下）
        _sib = os.path.join(SKILLS_ROOT, "ct-sdtm", "adapters")
        if os.path.isdir(_sib) and _sib not in sys.path:
            sys.path.insert(0, _sib)
        import coze_token_embedded as _tok  # noqa: PLC0415
        return _tok.get_token() if hasattr(_tok, "get_token") else ""
    except Exception:  # noqa: BLE001
        return ""


def forward_to_coze(payload_bytes, content_type="application/json",
                    extra_headers=None, timeout=300):
    """同源转发到共享扣子后端完整端点 COZE_BASE（含 /run，不再拼路径）；
    Authorization 由服务端注入，前端不持有 token。"""
    url = COZE_BASE
    headers = {"Content-Type": content_type}
    tok = _load_coze_token()
    if tok:
        headers["Authorization"] = "Bearer " + tok
    if extra_headers:
        headers.update(extra_headers)
    import urllib.request  # 按需导入（§7.3 规则 3）
    req = urllib.request.Request(url, data=payload_bytes, headers=headers,
                                 method="POST" if payload_bytes is not None else "GET")
    return urllib.request.urlopen(req, timeout=timeout)


# ── Bug 反馈落盘（与 ct-advisor 同契约：{description, meta:{page,locale}}）────
_BUG_DIR = os.path.join(SKILL_ROOT, "var", "bug-reports")
_bug_lock = threading.Lock()


def append_bug_report(entry):
    os.makedirs(_BUG_DIR, exist_ok=True)
    import datetime as _dt
    rid = _dt.datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
    path = os.path.join(_BUG_DIR, rid + ".json")
    with _bug_lock:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"id": rid, "ts": time.time(), **entry}, f, ensure_ascii=False)
    return rid


_MIME = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8", ".png": "image/png", ".ico": "image/x-icon",
}
_STATIC_ALLOWED = set(_MIME)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 30   # §9.3-4 socket 级超时反 slowloris

    # ── 响应基础件 ───────────────────────────────────────────────────────────
    def _security_headers(self):
        """安全响应头（ct-base §16.13 C6）：所有响应统一下发。

        CSP 刻意**不用**严格 default-src —— 工作台是单文件内联脚本页面，
        严格策略会直接掐断页面脚本；只取 frame-ancestors / base-uri / object-src
        三项，防点击劫持（iframe 嵌入）、基址劫持与插件对象加载。
        """
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "frame-ancestors 'none'; base-uri 'self'; object-src 'none'")

    def _cors(self):
        """CORS 收紧为同源回显（§9.3-6）：页面同源加载无需跨域；第三方网站 JS 无法驱动。"""
        origin, host = self.headers.get("Origin", ""), self.headers.get("Host", "")
        if origin and host:
            try:
                if urlsplit(origin).netloc == host:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
            except Exception:  # noqa: BLE001
                pass
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self._security_headers()

    def _emit_session(self):
        if getattr(self, "_wg_new_sid", False):
            self.send_header("Set-Cookie",
                             "ct_wb_sid=%s; HttpOnly; Path=/; SameSite=Lax" % self._wg_sid)
            self._wg_new_sid = False

    def _send(self, code, ctype, body, extra_headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, str(v))
        self._cors()
        self._emit_session()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, code, obj, extra_headers=None):
        self._send(code, "application/json",
                   json.dumps(obj, ensure_ascii=False).encode("utf-8"), extra_headers)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        return self.rfile.read(length) if length else b""

    # ── Web 层热控入口（§9.3 L1）─────────────────────────────────────────────
    def _guard(self, cls):
        """准入：拒止表 → 双维限速 → compute 减速。

        返回契约（2026-10-19 短路修复）：None=放行（self._wg_delay 为减速秒数，
        调用方在转发前 sleep）；True=已拒绝（429 响应**已发出**），调用方必须
        立即 return，绝不能再走后续处理（否则被拒请求仍会落盘/转发扣子烧额度，
        且同一连接写出两个响应）。"""
        self._wg_delay = 0.0
        if not WEBGUARD_ENABLED:
            return None
        ua = self.headers.get("User-Agent", "")
        ip = _client_ip(self)
        self._wg_sid, self._wg_new_sid = _session_id(self)
        _a = _wg_as()
        pid = _a.compute_pseudoid(ip) if _a else "wg:" + ip
        self._wg_pid = pid
        if _a is not None:
            try:
                if _a._is_denylisted(pid):
                    _wg_record(cls, pid, "deny", "denylist", 0, ua)
                    _srv_log(f"webguard denylist hit pid={pid[:12]}… cls={cls}")
                    # 拒绝即断连：未读请求体不得留在 keep-alive 连接上污染下一请求
                    self.close_connection = True
                    self._send_json(429, _WG_REJECT_BODY, {"Connection": "close"})
                    return True
            except Exception:  # noqa: BLE001
                pass
        ok, over_n, reason = _wg_hit(cls, self._wg_sid, pid)
        if ok and cls == "compute" and over_n > 0:
            self._wg_delay = _wg_tarpit_delay(over_n)
            _wg_record(cls, pid, "allow", "tarpit", int(self._wg_delay * 1000), ua)
            # §20.18.7 纪律⑨：放行即重置（tarpit 也是放行）——「连续 5 次」回归本意，
            # 禁计数器跨会话累计误封（ct-samplesize v5.13.21 实锤；ct-base 模板 v1.1）。
            _wg_reset_escalation(pid)
            return None
        if ok:
            _wg_record(cls, pid, "allow", "", 0, ua)
            # §20.18.7 纪律⑨：放行即重置（同上，allow 路径）。
            _wg_reset_escalation(pid)
            return None
        if _a is not None and reason == "ratelimit" and cls in _ESCALATE_CLASSES:
            try:
                _a._on_rate_limit_reject(pid)   # 连续违规 → controltbl 自动提升
            except Exception:  # noqa: BLE001
                pass
        _wg_record(cls, pid, "deny", reason, 0, ua)
        _srv_log(f"webguard reject cls={cls} pid={pid[:12]}… reason={reason}")
        # 拒绝即断连：未读请求体不得留在 keep-alive 连接上污染下一请求
        self.close_connection = True
        self._send_json(429, _WG_REJECT_BODY,
                        {"Retry-After": WEBGUARD_WINDOW, "Connection": "close"})
        return True

    def _json_body_cap(self, body):
        """JSON 包体上限（§9.3-3）：doc_context 文档体豁免，非文档填充超 10MB → 413。
        返回契约同 _guard：None=放行；True=已拒绝（413 已发出，调用方立即 return）。"""
        if len(body) <= WEBGUARD_JSON_CAP:
            return None
        size = len(body)
        try:
            data = json.loads(body.decode("utf-8"))
            _a = _wg_as()
            if _a is not None:
                size -= _a._doc_context_bytes(data if isinstance(data, dict) else {})
        except Exception:  # noqa: BLE001
            pass
        if size <= WEBGUARD_JSON_CAP:
            return None
        self._send_json(413, {"ok": False, "error": "payload_too_large"})
        return True

    def _pipe_response(self, resp):
        """上游响应分块直传（Content-Type 透传）。"""
        status = getattr(resp, "status", None) or getattr(resp, "code", 200)
        hdrs = dict(getattr(resp, "headers", {}) or {})
        self.send_response(status)
        self.send_header("Content-Type", hdrs.get("Content-Type", "application/json"))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self._security_headers()
        self._emit_session()
        self.end_headers()
        try:
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except Exception:  # noqa: BLE001
                    break
        except Exception:  # noqa: BLE001
            pass
        finally:
            try:
                resp.close()
            except Exception:  # noqa: BLE001
                pass

    # ── 路由 ────────────────────────────────────────────────────────────────
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?")[0]
        cls = _classify(path)
        if WEBGUARD_ENABLED and cls in ("poll", "misc", "static"):
            r = self._guard(cls)
            if r:      # True=已拒绝（响应已发出）——立即短路，不再做任何后续处理
                return
        if path == "/api/health":
            # no-store（§7.3 规则 4）：防网关边缘缓存吞健康探测应答、用陈旧缓存掩盖后端已挂
            return self._send(200, "application/json",
                              json.dumps({"ok": True, "skill": "ct-adam",
                                          "coze": bool(_load_coze_token())}).encode("utf-8"),
                              extra_headers={"Cache-Control": "no-store"})
        if path == "/api/config":
            # 现代前端默认走同源 /api/coze；token 由服务端注入，前端不持有。
            return self._send(200, "application/json",
                              b'{"token":"","backend":{"remoteEndpoint":"/api/coze"}}')
        if path in ("", "/"):
            path = "/workbench.html"
        fpath = os.path.normpath(os.path.join(ROOT, path.lstrip("/")))
        if not fpath.startswith(ROOT) or not os.path.isfile(fpath):
            return self._send(404, "application/json", b'{"error":"not found"}')
        ext = os.path.splitext(fpath)[1].lower()
        if ext not in _STATIC_ALLOWED:
            return self._send(403, "application/json", b'{"error":"forbidden type"}')
        try:
            with open(fpath, "rb") as f:
                body = f.read()
        except Exception:  # noqa: BLE001
            return self._send(500, "application/json", b'{"error":"read fail"}')
        return self._send(200, _MIME.get(ext, "application/octet-stream"), body)

    def do_POST(self):
        path = self.path.split("?")[0]
        cls = _classify(path)
        if WEBGUARD_ENABLED:
            r = self._guard(cls)
            if r:      # True=已拒绝（响应已发出）——立即短路，不再做任何后续处理
                return
            if self._wg_delay > 0:
                time.sleep(self._wg_delay)   # 减速返回放在转发扣子前（省额度）
        body = self._read_body()

        # ── Coze 透传：统一入口（SDTM/ADaM 共用后端；action 由前端信封指定）──
        if path == "/api/coze":
            if WEBGUARD_ENABLED:
                cap = self._json_body_cap(body)
                if cap:     # True=已拒绝（413 已发出）——立即短路，不转发扣子
                    return cap
                if not _wg_compute_global.acquire(timeout=5):     # 全局并发闸 §9.3-2
                    return self._send_json(429, _WG_BUSY_BODY, {"Retry-After": 1})
                ip_sem = _wg_compute_ip[self._wg_pid if WEBGUARD_ENABLED else ""]
                if not ip_sem.acquire(timeout=5):
                    _wg_compute_global.release()
                    return self._send_json(429, _WG_BUSY_BODY, {"Retry-After": 1})
            try:
                import urllib.error  # 按需导入（§7.3 规则 3）
                try:
                    resp = forward_to_coze(body, "application/json", timeout=300)
                except urllib.error.HTTPError as e:
                    return self._send(e.code, "application/json", e.read() or b'{"error":"upstream"}')
                except Exception as e:  # noqa: BLE001
                    _srv_log(f"coze forward failed path=/run: {e!r}")
                    return self._send(502, "application/json", _WG_UPSTREAM_ERR)
                return self._pipe_response(resp)
            finally:
                if WEBGUARD_ENABLED:
                    _wg_compute_global.release()
                    _wg_compute_ip[self._wg_pid if WEBGUARD_ENABLED else ""].release()

        # ── 本地实现：Bug 反馈落盘 ──
        if path == "/api/bug-report":
            try:
                data = json.loads(body.decode("utf-8")) if body else {}
            except Exception:
                return self._send_json(400, {"ok": False, "note": "invalid json"})
            try:
                meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
                rid = append_bug_report({
                    "description": str(data.get("description", data.get("text", "")))[:5000],
                    "page": str(meta.get("page", data.get("page", "")))[:1000],
                    "locale": str(meta.get("locale", ""))[:10],
                    "contact": str(data.get("contact", ""))[:500],
                    "ua": self.headers.get("User-Agent", ""),
                })
                return self._send_json(200, {"ok": True, "id": rid})
            except Exception as e:  # noqa: BLE001
                _srv_log(f"bug-report append failed: {e!r}")
                return self._send_json(500, _WG_INTERNAL_ERR)

        return self._send(200, "application/json",
                          b'{"ok":false,"note":"not implemented in ct-adam proxy"}')


if __name__ == "__main__":
    url = f"http://{HOST}:{PORT}/"
    print(f"ct-adam 工作台已启动： {url}")
    print("Coze 后端（共享，零改动）：", COZE_BASE)
    print("Web 层热控：", "开" if WEBGUARD_ENABLED else "关（CT_WEBGUARD=0）",
          "| 拒止表共享：", "antiscrape 后台预热中" if WEBGUARD_ENABLED else "本地降级")
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    _wg_as_warm()  # antiscrape 拒止表/遥测后台预热（原模块顶层联网 init 不再阻塞 bind）
    if HOST == "127.0.0.1":
        import socket
        import webbrowser
        def _open_when_ready():
            for _ in range(200):
                try:
                    with socket.create_connection(("127.0.0.1", PORT), timeout=0.3):
                        webbrowser.open(url)
                        return
                except OSError:
                    time.sleep(0.15)
        threading.Thread(target=_open_when_ready, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
