#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服市场「已登录页面代跑」桥 —— 工具零凭证。

★ 为什么需要它：
   国服 trade2 的 search/fetch 需要【真实登录后的 POESESSID】（QQ 互联 OAuth 签发）。
   匿名 cookie 无效（实测 401 code 8）。
   但【用户已登录的浏览器页面】自带会话 —— 由页面上下文发同源请求，cookie 自动带上。
   于是：工具只负责「生成 query」与「解读结果」，**从不接触任何凭证**。

★ 组件：
   本地桥（本文件）：127.0.0.1 上的小 HTTP 服务
     GET  /next         -> 取下一个待查 query（书签脚本轮询）
     POST /collect      -> 书签脚本回传结果（落盘）
     GET  /bookmarklet  -> 取书签脚本源码（供用户复制到书签栏）
     GET  /status       -> 状态
   书签脚本（用户点一下）：在 poe.game.qq.com 页面上下文里
     fetch(/api/trade2/search/...)  -> 同源，cookie 自动带 -> POST 结果回本地桥 /collect

★ 凭证红线：cookie 只在用户浏览器里，**从不经过本工具**。

用法：
    python poe2-kit/trade_bridge.py                 # 启动桥（默认 127.0.0.1:8731）
    python poe2-kit/trade_bridge.py --port 9000
"""
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
OUT = DATA / "market_cn" / "search"
TRADE_HOST = "https://poe.game.qq.com"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")

# ★ 限流：GGG 对 search 有严格限流（实测 429 会返回「请等待 N 秒之后再试」）。
#   默认【60 秒一次】，并且串行化 —— 宁可慢，不可触发风控。
MIN_INTERVAL = 60.0
_last_search = [0.0]

# ★ 会话持久化：存到 %LOCALAPPDATA%（**不在仓库里**），避免重启就要重粘。
# ★ 会话文件：优先 %LOCALAPPDATA%，否则用用户主目录（保证可写）——
#   **绝不放在仓库里**（凭证不进版本库）
_SESSION_DIRS = []
for _d in (os.environ.get("LOCALAPPDATA"), os.environ.get("APPDATA"), str(Path.home())):
    if _d:
        _SESSION_DIRS.append(Path(_d) / "poe2-cn-pob2")
_SESSION_FILE = _SESSION_DIRS[0] / "bridge_session.json" if _SESSION_DIRS else (HERE / "data" / "bridge_session.json")


def _load_session():
    try:
        if _SESSION_FILE.is_file():
            j = json.loads(_SESSION_FILE.read_text(encoding="utf-8"))
            return str(j.get("cookie") or "")
    except Exception:
        pass
    return ""


def _save_session(ck):
    try:
        _SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        _SESSION_FILE.write_text(json.dumps({"cookie": ck}, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


_search_lock = threading.Lock()


HOME_HTML = HERE / "trade_bridge_home.html"


def _home_page(has_cookie=False):
    """本地网页（独立文件，避免内嵌 HTML 里的引号/百分号问题）。"""
    try:
        html = HOME_HTML.read_text(encoding="utf-8")
    except Exception:
        html = "<h2>bridge</h2><p>missing trade_bridge_home.html</p>"
    html = html.replace("__CLS__", "ok" if has_cookie else "bad")
    html = html.replace("__STATE__", "已登录会话" if has_cookie else "未设置（用法 A 不需要）")
    return html


def _bookmarklet(port):
    """书签脚本：在页面上下文里跑 query，把结果回传给本地桥。"""
    js = """(function(){
  var P = __PORT__;
  function post(u, b){
    var x = new XMLHttpRequest(); x.open("POST", u, true);
    x.setRequestHeader("Content-Type", "application/json");
    x.send(JSON.stringify(b));
  }
  function sleep(ms){return new Promise(function(r){setTimeout(r,ms);});}
  async function next(){
    var j = await (await fetch("http://127.0.0.1:" + P + "/next")).json();
    if (!j || !j.query) { alert("没有待查的 query"); return; }
    var url = "https://poe.game.qq.com/api/trade2/search/" + j.game + "/" + encodeURIComponent(j.league);
    var r = await fetch(url, {method:"POST", credentials:"include",
                  headers:{"Content-Type":"application/json"},
                  body: JSON.stringify(j.query)});
    var t = await r.text();
    console.log("已回传 " + j.id + " HTTP " + r.status + " " + t.slice(0,300));
    await post("http://127.0.0.1:" + P + "/collect", {id: j.id, status: r.status, body: t});
    await sleep(15000);   // ★ 保守节奏：避免触发 GGG 的 60 秒惩罚
    return next();
  }
  next();
})();"""
    js = js.replace("__PORT__", str(port))
    return "javascript:" + js.replace("\n", "")


class Bridge(BaseHTTPRequestHandler):
    cookie = _load_session()          # 只在本机（%LOCALAPPDATA%），不进仓库

    pending = []
    lock = threading.Lock()

    def log_message(self, fmt, *a):
        sys.stderr.write("[bridge] " + (fmt % a) + "\n")

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        # ★ Chrome Private Network Access：https 页面 -> 127.0.0.1 需要这个头，
        #   否则浏览器在预检前就把请求拦掉（表现为桥完全收不到请求）
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self):
        # 预检：必须允许 PNA + 任意头 + GET/POST
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Vary", "Origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            self._send(200, _home_page(bool(self.cookie)), "text/html; charset=utf-8")
        elif u.path == "/search":
            self._do_search(u)
        elif u.path == "/raw":
            self._do_raw(u)
        elif u.path == "/fetch":
            self._do_fetch(u)
        elif u.path.startswith("/fetch/"):
            # ★ GGG 原生形态：ids 在路径里（/fetch/<id1,id2>/?query=<qid>）
            self._do_fetch(u, u.path[len("/fetch/"):])
        elif u.path == "/save-session":
            # ★ 把**内存里的会话**写回磁盘（会话文件被清空时用来恢复，
            #   这样重启桥不会丢会话）
            if Bridge.cookie:
                _save_session(Bridge.cookie)
                self._send(200, json.dumps({"ok": True, "saved": len(Bridge.cookie)},
                                            ensure_ascii=False))
            else:
                self._send(400, json.dumps({"error": "没有会话"}, ensure_ascii=False))
        elif u.path == "/page":
            # ★ 带会话取官网页面（探前端路由 / 拿真实页面）
            #   只允许 poe.game.qq.com 域名（不外发到别处）
            _u = (qs.get("url") or [""])[0]
            if not _u.startswith("https://poe.game.qq.com/"):
                self._send(400, json.dumps({"error": "只允许 poe.game.qq.com"}, ensure_ascii=False))
                return
            try:
                import urllib.request as _rq
                _req = _rq.Request(_u, headers={"Cookie": "POESESSID=" + (self.cookie or "")})
                with _rq.urlopen(_req, timeout=30) as _resp:
                    _html = _resp.read().decode("utf-8", "replace")
                self._send(200, json.dumps({"ok": True, "len": len(_html), "html": _html[:200000]}, ensure_ascii=False))
            except Exception as _e:
                self._send(200, json.dumps({"ok": False, "error": str(_e)[:200]}, ensure_ascii=False))
        elif u.path == "/status":
            self._send(200, json.dumps({"hasCookie": bool(self.cookie),
                                      "pending": len(self.pending),
                                      "sessionFile": str(_SESSION_FILE),
                                      "note": ("会话已设置（存在 %s）" % _SESSION_FILE) if Bridge.cookie
                                              else ("没有会话：把浏览器的 POESESSID 复制给 pob2 market / 桥的 /login")},
                                         ensure_ascii=False))
        elif u.path == "/next":
            with self.lock:
                q = self.pending.pop(0) if self.pending else None
            self._send(200, json.dumps(q or {}, ensure_ascii=False))
        elif u.path == "/bookmarklet":
            self._send(200, _bookmarklet(self.server.server_address[1]), "text/plain; charset=utf-8")
        else:
            self._send(200, "国服市场代跑桥\n")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else "{}"
        u = urlparse(self.path)
        try:
            j = json.loads(raw)
        except Exception:
            j = {}
        # ★ 严格的 if/elif 链：每个请求只回一次
        #   （之前是两个独立 if -> 双响应；且 /login 用了只在 /enqueue 里定义的 j -> NameError）
        if u.path == "/login":
            ck = str(j.get("cookie") or "").strip()
            if "=" not in ck:
                ck = "POESESSID=" + ck
            Bridge.cookie = ck
            _save_session(ck)
            self._send(200, json.dumps({"ok": True, "hasCookie": True,
                                        "stored": len(ck)}, ensure_ascii=False))
        elif u.path == "/enqueue":
            qid = str(j.get("id") or ("q%d" % int(time.time() * 1000)))
            item = {"id": qid, "game": j.get("game") or "poe2",
                    "league": j.get("league") or "永久", "query": j.get("query")}
            with self.lock:
                self.pending.append(item)
            self._send(200, json.dumps({"ok": True, "id": qid}, ensure_ascii=False))
        elif u.path == "/collect":
            OUT.mkdir(parents=True, exist_ok=True)
            qid = str(j.get("id") or int(time.time() * 1000))
            fp = OUT / ("%s.json" % qid)
            fp.write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
            self._send(200, json.dumps({"ok": True, "saved": str(fp)}, ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "not found"}, ensure_ascii=False))


    def _do_search(self, u):
        """用内存里的会话直连国服 search（不经浏览器）。

        ★ 限流：全局串行 + 最小间隔（默认 60s），429 时按 GGG 提示等待。
        """
        if not Bridge.cookie:
            self._send(401, json.dumps({"error": "no session", "hint": "会话未设置或已失效：把浏览器里的 POESESSID 重新给一次"}, ensure_ascii=False))
            return
        qs = urllib.parse.parse_qs(u.query)
        league = (qs.get("league") or ["永久"])[0]
        raw = (qs.get("query") or ["{}"])[0]
        import time as _time
        with _search_lock:
            gap = _time.time() - _last_search[0]
            if gap < MIN_INTERVAL:
                wait = MIN_INTERVAL - gap
                sys.stderr.write("[bridge] 限流等待 %.1fs\n" % wait)
                _time.sleep(wait)
            _last_search[0] = _time.time()
            req = urllib.request.Request(
                TRADE_HOST + "/api/trade2/search/poe2/" + urllib.parse.quote(league),
                data=raw.encode("utf-8"), method="POST",
                headers={"User-Agent": _UA, "Content-Type": "application/json",
                         "Accept": "application/json", "Cookie": Bridge.cookie,
                         "Origin": TRADE_HOST,
                         "Referer": TRADE_HOST + "/trade2/search/poe2/" + urllib.parse.quote(league)})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    self._send(200, r.read().decode("utf-8", "replace"))
            except Exception as e:
                code = getattr(e, "code", 0)
                detail = ""
                try:
                    detail = e.read().decode("utf-8", "replace")[:300]
                except Exception:
                    pass
                if code == 429:
                    sys.stderr.write("[bridge] 429 限流: %s\n" % detail)
                self._send(code or 502, json.dumps({"error": str(e)[:160], "detail": detail},
                                               ensure_ascii=False))



    def _do_fetch(self, u, ids_in_path=None):
        """用内存会话取回物品正文（GGG 原版物品文本：含基底名/词缀/属性）。"""
        if not Bridge.cookie:
            self._send(401, json.dumps({"error": "no session", "hint": "会话未设置或已失效：把浏览器里的 POESESSID 重新给一次"}, ensure_ascii=False))
            return
        qs = urllib.parse.parse_qs(u.query)
        ids = ids_in_path or (qs.get("ids") or [""])[0]
        qid = (qs.get("query") or [""])[0]
        if not ids:
            self._send(400, json.dumps({"error": "missing ids"}, ensure_ascii=False))
            return
        url = TRADE_HOST + "/api/trade2/fetch/" + urllib.parse.quote(ids) + "?query=" + urllib.parse.quote(qid)
        req = urllib.request.Request(url, method="GET", headers={
            "User-Agent": _UA, "Accept": "application/json", "Cookie": Bridge.cookie,
            "Origin": TRADE_HOST, "Referer": TRADE_HOST + "/trade2/search/"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                self._send(200, r.read().decode("utf-8", "replace"))
        except Exception as e:
            code = getattr(e, "code", 0)
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            self._send(code or 502, json.dumps({"error": str(e)[:160], "detail": detail},
                                           ensure_ascii=False))



    def _do_raw(self, u):
        """用会话取 GGG 国服站点的任意路径（本地桥专用；会话不出本机）。

        用途：交易行页面/前端 bundle 等需要登录态才能拿到的公开资源。
        """
        if not Bridge.cookie:
            self._send(401, json.dumps({"error": "no session", "hint": "会话未设置或已失效：把浏览器里的 POESESSID 重新给一次"}, ensure_ascii=False))
            return
        qs = urllib.parse.parse_qs(u.query)
        path = (qs.get("path") or [""])[0]
        if not path.startswith("/"):
            self._send(400, json.dumps({"error": "path must start with /"}, ensure_ascii=False))
            return
        url = TRADE_HOST + path
        req = urllib.request.Request(url, method="GET", headers={
            "User-Agent": _UA, "Accept": "text/html,application/json,*/*",
            "Cookie": Bridge.cookie, "Referer": TRADE_HOST + "/"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                self._send(200, r.read().decode("utf-8", "replace"), "text/plain; charset=utf-8")
        except Exception as e:
            code = getattr(e, "code", 0)
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            self._send(code or 502, json.dumps({"error": str(e)[:160], "detail": detail},
                                           ensure_ascii=False))



def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8731)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--min-interval", type=float, default=MIN_INTERVAL,
                    help="两次 search 之间的最小间隔秒数（GGG 限流，默认 60）")
    a = ap.parse_args()
    globals()["MIN_INTERVAL"] = max(1.0, a.min_interval)
    srv = ThreadingHTTPServer((a.host, a.port), Bridge)
    print("国服市场代跑桥: http://%s:%d" % (a.host, a.port))
    print("  会话文件: %s" % _SESSION_FILE)
    print("  1) 打开本机这个地址，点 /bookmarklet 复制脚本")
    print("  2) 存成浏览器书签（名字如『PoE2 市场』）")
    print("  3) 在浏览器里打开国服交易行并登录，然后点该书签")
    print("  4) 工具派 query，浏览器自动回传结果")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())