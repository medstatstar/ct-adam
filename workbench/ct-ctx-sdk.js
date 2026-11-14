/*! ct-base · ct-ctx-sdk.js v1.0.0 — CT 工作台共享上下文 SDK
 *  ------------------------------------------------------------------
 *  目标：*.ct.medstatstar.com 各子域名工作台之间，脱敏关键词/表单字段/上传文档
 *        「一次填写或上传，全端复用」(同设备同浏览器范围)。
 *
 *  双轨存储：
 *    轨道 A  cookie `ctctx` (Domain=ct.medstatstar.com, ≤3.5KB)
 *            —— 小字段；随 HTTP 请求自动送达各技能后端 (零后端改造可读)。
 *            —— 本机/开发环境 (localhost / 127.0.0.1) 退化为 host-only cookie。
 *    轨道 B  共享存储页 (context.ct.medstatstar.com/store.html, IndexedDB)
 *            —— 大内容(文档/长文本)；隐藏 iframe + postMessage 协议。
 *
 *  降级：store 页 ping 3s 超时 → 本页 localStorage 兜底(仅本 origin 可见，
 *        不阻塞主流程，控制台 warning)。cookie 通道独立于 store 页，始终可用。
 *
 *  接入：  <script src="./ct-ctx-sdk.js"></script>
 *          await CTX.init();
 *          await CTX.set("form:registry", {cond:"NSCLC", ...});   // ≤3.2KB 走双轨
 *          var v = await CTX.get("form:registry");
 *          CTX.onChange(function(key){ ... });                    // 跨页同步回调
 *
 *  存放位置与分发：权威源 ct-base/workbench/ct-ctx/；各技能 workbench/ 拷贝
 *  本文件(与 wb-list.js 同模式)。store 页另需一次性部署到共享子域。
 *  详见同目录 README.md。 */
(function (global) {
  "use strict";

  var VERSION = 1;
  var SDK_VERSION = "1.0.0";
  var COOKIE_NAME = "ctctx";
  var COOKIE_MAX_AGE = 15552000;          // 180 天
  var COOKIE_BUDGET = 3500;               // cookie 值字符预算（4KB 硬限以下留余量）
  var SMALL_VALUE_MAX = 3200;             // 单字段进 cookie 的上限（超出只进 IDB）
  var STORE_PING_TIMEOUT = 3000;
  var DEFAULT_STORE_URL = "https://context.ct.medstatstar.com/store.html";

  /* ================= 纯函数区（node 可测，CTX._internal 暴露） ================= */

  /** 共享 cookie 域判定。返回 Domain 属性串；"" = 不适用（用 host-only 或禁用）。
   *  生产：*.ct.medstatstar.com → Domain=ct.medstatstar.com（不外溢到其它业务域）。
   *  开发：localhost/127.0.0.1 → ""（host-only，跨端口仍共享，便于本地双端口联调）。 */
  function sharedCookieDomain(hostname) {
    var h = String(hostname || "").toLowerCase();
    if (!h) return "";
    if (h === "ct.medstatstar.com" ||
        h.endsWith(".ct.medstatstar.com")) {
      return "ct.medstatstar.com";
    }
    if (h === "localhost" || h === "127.0.0.1" || h === "[::1]") return "";
    return "";   // 其它宿主（含裸 medstatstar.com 子域）一律不写共享 cookie
  }

  /** cookie 值打包：items → URL-encoded JSON；超预算时按"单条体积从大到小"丢弃
   *  直至放得下。索引类(in==="idb")优先保留。返回 {value, kept, dropped}。 */
  function packCookieItems(items, budget, meta) {
    budget = budget || COOKIE_BUDGET;
    meta = meta || {};
    var keys = Object.keys(items || {});
    var kept = {}, dropped = [];
    // 索引类标记体积小、价值高（后端要感知"存在哪些文档"），视作 0 体积优先
    var scored = keys.map(function (k) {
      var it = items[k];
      var isIdx = it && typeof it === "object" && it.in === "idb";
      return { k: k, w: isIdx ? 0 : encodeURIComponent(JSON.stringify(it)).length };
    }).sort(function (a, b) { return a.w - b.w; });   // 小者先放
    scored.forEach(function (s) {
      kept[s.k] = items[s.k];
      var v = encodeURIComponent(JSON.stringify({ v: VERSION, ts: meta.ts || 0,
        app: meta.app || "", items: kept }));
      if (v.length > budget) { delete kept[s.k]; dropped.push(s.k); }
    });
    var value = encodeURIComponent(JSON.stringify({ v: VERSION, ts: meta.ts || 0,
      app: meta.app || "", items: kept }));
    return { value: value, kept: Object.keys(kept), dropped: dropped };
  }

  /** 解析 document.cookie 中的 ctctx → {ts, app, items} 或 null。 */
  function parseCtxCookie(cookieHeader) {
    var m = String(cookieHeader || "").match(
      new RegExp("(?:^|;\\s*)" + COOKIE_NAME + "=([^;]*)"));
    if (!m) return null;
    try {
      var o = JSON.parse(decodeURIComponent(m[1]));
      if (o && o.v === VERSION && o.items && typeof o.items === "object") return o;
    } catch (_e) { /* 损坏即视为不存在 */ }
    return null;
  }

  /* ================= 运行时状态 ================= */
  var _iframe = null, _storeWin = null, _ready = null;
  var _pending = {};          // id -> {resolve, reject, timer}
  var _degraded = false;      // store 页不可达 → 本 origin localStorage 兜底
  var _seq = 0;

  function _uuid() {
    return Date.now().toString(36) + "-" + (++_seq) + "-" +
      Math.random().toString(36).slice(2, 8);
  }
  function _log(warn, msg) {
    var tag = "[ct-ctx-sdk " + SDK_VERSION + "]";
    if (warn) console.warn(tag, msg); else console.info(tag, msg);
  }

  function _storeUrl() {
    if (global.CTX_STORE_URL) return global.CTX_STORE_URL;         // 测试/私有化覆盖
    try {
      var persisted = global.localStorage.getItem("ctctx:storeUrl");
      if (persisted) return persisted;
    } catch (_e) { /* 隐私模式等 */ }
    return DEFAULT_STORE_URL;
  }

  function _storeCall(op, payload, timeoutMs) {
    return new Promise(function (resolve, reject) {
      if (_degraded || !_storeWin) return _degradedCall(op, payload, resolve, reject);
      var id = _uuid(), msg = { ctx: 1, id: id, op: op };
      Object.keys(payload || {}).forEach(function (k) { msg[k] = payload[k]; });
      var timer = setTimeout(function () {
        delete _pending[id];
        reject(new Error("store timeout (" + op + ")"));
      }, timeoutMs || STORE_PING_TIMEOUT);
      _pending[id] = { resolve: resolve, reject: reject, timer: timer };
      try {
        _storeWin.postMessage(msg, _storeOrigin());
      } catch (e) {
        clearTimeout(timer); delete _pending[id];
        _degradedCall(op, payload, resolve, reject);
      }
    });
  }

  function _storeOrigin() {
    var u = document.createElement("a"); u.href = _iframe.src;
    return u.origin;
  }

  /** 降级通道：本 origin localStorage，键统一前缀，语义与 IDB 一致。 */
  var _LS = "ctctx:local:";
  function _degradedCall(op, payload, resolve, reject) {
    try {
      if (op === "ping") return resolve({ ok: true, degraded: true });
      if (op === "set") {
        global.localStorage.setItem(_LS + payload.key, JSON.stringify(payload.value));
        return resolve({ ok: true, degraded: true });
      }
      if (op === "get") {
        var raw = global.localStorage.getItem(_LS + payload.key);
        return resolve({ ok: true, value: raw ? JSON.parse(raw) : null, degraded: true });
      }
      if (op === "del") {
        global.localStorage.removeItem(_LS + payload.key);
        return resolve({ ok: true, degraded: true });
      }
      if (op === "list") {
        var out = [], pre = _LS, n = pre.length;
        for (var i = 0; i < global.localStorage.length; i++) {
          var k = global.localStorage.key(i);
          if (k && k.slice(0, n) === pre) out.push({ key: k.slice(n), in: "local" });
        }
        return resolve({ ok: true, items: out, degraded: true });
      }
      reject(new Error("unknown op " + op));
    } catch (e) { reject(e); }
  }

  function _onMessage(ev) {
    if (!_iframe || ev.source !== _iframe.contentWindow) return;
    var d = ev.data;
    if (!d || d.ctx !== VERSION) return;
    if (d.ev === "change") {              // store 页主动广播（其它页写入了）
      _cookieCache = null;
      _changeCbs.forEach(function (cb) { try { cb(d.key); } catch (_e) {} });
      return;
    }
    var p = _pending[d.id];
    if (!p) return;
    clearTimeout(p.timer); delete _pending[d.id];
    if (d.ok) p.resolve(d); else p.reject(new Error(d.error || "store error"));
  }

  /* ================= cookie 轨道 ================= */
  var _cookieCache = null;
  function _readCookie() {
    try { return parseCtxCookie(global.document.cookie); } catch (_e) { return null; }
  }
  function _writeCookie(items) {
    var host = global.location.hostname;
    var dom = sharedCookieDomain(host);
    var packed = packCookieItems(items, COOKIE_BUDGET,
                  { ts: Date.now(), app: global.CTX_APP_NAME || "" });
    if (packed.dropped.length) {
      _log(true, "cookie 超预算，降级为仅 IDB 的字段: " + packed.dropped.join(", "));
    }
    var attr = "; Path=/; Max-Age=" + COOKIE_MAX_AGE +
      "; SameSite=Lax" + (global.location.protocol === "https:" ? "; Secure" : "");
    if (dom) attr += "; Domain=" + dom;
    global.document.cookie = COOKIE_NAME + "=" + packed.value + attr;
    _cookieCache = null;
    return packed;
  }

  /* ================= 对外 API ================= */
  var _changeCbs = [];

  var CTX = {
    version: SDK_VERSION,

    /** 初始化：注入隐藏 iframe 并握手。可重复调用（幂等）。
     *  返回 Promise<{mode:"idb"|"degraded", cookie:bool}>。 */
    init: function (opts) {
      if (_ready) return _ready;
      opts = opts || {};
      if (opts.storeUrl) global.CTX_STORE_URL = opts.storeUrl;
      _ready = new Promise(function (resolve) {
        var fr = document.createElement("iframe");
        fr.src = _storeUrl();
        fr.title = "ct-shared-context";
        fr.setAttribute("aria-hidden", "true");
        fr.style.cssText = "position:fixed;left:-9999px;width:0;height:0;border:0;";
        fr.addEventListener("load", function () {
          _storeWin = fr.contentWindow;
          _storeCall("ping", {}, STORE_PING_TIMEOUT).then(function (r) {
            _degraded = !!(r && r.degraded);
            _log(false, _degraded ? "store 页降级应答" : "store 页就绪");
            resolve({ mode: _degraded ? "degraded" : "idb", cookie: true });
          }).catch(function () {
            _degraded = true;
            _log(true, "store 页 3s 未应答，降级为本页 localStorage（跨应用复用仅剩 cookie 轨道）");
            resolve({ mode: "degraded", cookie: true });
          });
        });
        fr.addEventListener("error", function () {
          _degraded = true;
          _log(true, "store 页加载失败，降级为本页 localStorage");
          resolve({ mode: "degraded", cookie: true });
        });
        document.body ? document.body.appendChild(fr) :
          document.addEventListener("DOMContentLoaded", function () {
            document.body.appendChild(fr);
          });
        _iframe = fr;
        global.addEventListener("message", _onMessage);
        global.addEventListener("storage", function (e) {
          if (e.key && e.key.slice(0, _LS.length) === _LS)
            _changeCbs.forEach(function (cb) { try { cb(e.key.slice(_LS.length)); } catch (_e) {} });
        });
        // cookie 轮询兜底（跨子域页面间无同源事件可听）
        setInterval(function () {
          var c = _readCookie(), prev = _cookieCache;
          _cookieCache = c;
          if (c && prev && JSON.stringify(c.items) !== JSON.stringify(prev.items)) {
            Object.keys(c.items).forEach(function (k) {
              if (!prev.items || JSON.stringify(prev.items[k]) !== JSON.stringify(c.items[k]))
                _changeCbs.forEach(function (cb) { try { cb(k); } catch (_e) {} });
            });
          }
        }, 2000);
      });
      return _ready;
    },

    /** 读取。优先 IDB；未命中回查 cookie 小字段。 */
    get: function (key) {
      return _storeCall("get", { key: key }).then(function (r) {
        if (r && r.value !== null && r.value !== undefined) return r.value;
        var c = _readCookie();
        if (c && c.items && key in c.items) {
          var it = c.items[key];
          if (it && typeof it === "object" && it.in === "idb") return null; // 索引：值在 IDB（已丢）
          return it;
        }
        return null;
      }).catch(function () {
        var c = _readCookie();
        if (c && c.items && key in c.items) {
          var it = c.items[key];
          if (it && typeof it === "object" && it.in === "idb") return null; // 索引：值在 IDB（不可达）
          return it;
        }
        return null;
      });
    },

    /** 写入。≤SMALL_VALUE_MAX 且字符串/扁平 JSON → 双轨(cookie+IDB)；大值仅 IDB，
     *  cookie 留索引。last-write-win（ts 时间戳随包携带）。 */
    set: function (key, value, opts) {
      opts = opts || {};
      var payload = { key: key, value: value, ts: Date.now(),
                      app: global.CTX_APP_NAME || "" };
      var small = false;
      try {
        small = JSON.stringify(value).length <= SMALL_VALUE_MAX &&
                typeof value !== "function";
      } catch (_e) { small = false; }
      return _storeCall("set", payload).then(function () {
        // cookie 轨道：读取现有 items，合并本字段
        var c = _readCookie() || { items: {} };
        var items = c.items || {};
        items[key] = small ? value
          : { in: "idb", n: opts.name || String(key), ts: payload.ts,
              app: payload.app };
        _writeCookie(items);
        return { ok: true, small: small };
      }).catch(function () {
        // IDB 轨道失败：小字段仍走 cookie（跨子域复用的最后保障）
        if (small) {
          var c = _readCookie() || { items: {} };
          c.items = c.items || {}; c.items[key] = value;
          _writeCookie(c.items);
        }
        return { ok: true, small: small, degraded: true };
      });
    },

    /** 删除（IDB + cookie 同步移除）。 */
    del: function (key) {
      var done = _storeCall("del", { key: key }).catch(function () {});
      var c = _readCookie();
      if (c && c.items && key in c.items) {
        delete c.items[key];
        _writeCookie(c.items);
      }
      return done.then(function () { return { ok: true }; });
    },

    /** 全量清单：IDB 条目 + cookie 条目（含索引摘要）。 */
    list: function () {
      return _storeCall("list", {}).then(function (r) {
        var seen = {};
        var items = (r && r.items) || [];
        items.forEach(function (it) { seen[it.key] = it; });
        var c = _readCookie();
        if (c && c.items) Object.keys(c.items).forEach(function (k) {
          if (!seen[k]) {
            var it = c.items[k];
            seen[k] = (it && typeof it === "object" && it.in === "idb")
              ? { key: k, in: "idb", meta: it } : { key: k, in: "cookie" };
          }
        });
        return Object.keys(seen).map(function (k) { return seen[k]; });
      }).catch(function () { return []; });
    },

    /** 注册变更回调（跨页/跨标签/跨子域写入均触发）。返回解绑函数。 */
    onChange: function (cb) {
      _changeCbs.push(cb);
      return function () {
        var i = _changeCbs.indexOf(cb);
        if (i >= 0) _changeCbs.splice(i, 1);
      };
    },

    /** 解析任意请求头 Cookie 串（供调试/对称实现参考，非页面用）。 */
    _internal: {
      sharedCookieDomain: sharedCookieDomain,
      packCookieItems: packCookieItems,
      parseCtxCookie: parseCtxCookie,
      COOKIE_NAME: COOKIE_NAME, COOKIE_BUDGET: COOKIE_BUDGET,
      SMALL_VALUE_MAX: SMALL_VALUE_MAX
    }
  };

  global.CTX = CTX;
})(typeof window !== "undefined" ? window : this);
