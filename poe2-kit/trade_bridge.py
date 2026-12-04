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

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
OUT = DATA / "market_cn" / "search"


def _bookmarklet(port):
    """书签脚本：在页面上下文里跑 query，把结果回传给本地桥。"""
    js = """(function(){
  var P = __PORT__;
  function post(u, b){
    var x = new XMLHttpRequest(); x.open("POST", u, true);
    x.setRequestHeader("Content-Type", "application/json");
    x.send(JSON.stringify(b));
  }
  function next(){
    fetch("http://127.0.0.1:" + P + "/next").then(function(r){ return r.json(); })
     .then(function(j){
       if (!j || !j.query) { alert("没有待查的 query"); return; }
       var url = "https://poe.game.qq.com/api/trade2/search/" + j.game + "/" + encodeURIComponent(j.league);
       fetch(url, {method:"POST", credentials:"include",
                  headers:{"Content-Type":"application/json"},
                  body: JSON.stringify(j.query)})
        .then(function(r){ return r.text().then(function(t){ return {s:r.status, t:t}; }); })
        .then(function(res){
           post("http://127.0.0.1:" + P + "/collect", {id: j.id, status: res.s, body: res.t});
           alert("已回传 query " + j.id + "（HTTP " + res.s + "）");
         });
     });
  }
  next();
})();"""
    js = js.replace("__PORT__", str(port))
    return "javascript:" + js.replace("\n", "")


class Bridge(BaseHTTPRequestHandler):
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
        self.end_headers()
        self.wfile.write(b)

    def do_OPTIONS(self):
        self._send(204, "")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/next":
            with self.lock:
                q = self.pending.pop(0) if self.pending else None
            self._send(200, json.dumps(q or {}, ensure_ascii=False))
        elif u.path == "/bookmarklet":
            self._send(200, _bookmarklet(self.server.server_address[1]), "text/plain; charset=utf-8")
        elif u.path == "/status":
            with self.lock:
                n = len(self.pending)
            self._send(200, json.dumps({"pending": n}, ensure_ascii=False))
        else:
            self._send(200, "国服市场代跑桥\n")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else "{}"
        u = urlparse(self.path)
        if u.path == "/enqueue":
            try:
                j = json.loads(raw)
            except Exception:
                j = {}
            qid = str(j.get("id") or ("q%d" % int(time.time() * 1000)))
            item = {"id": qid, "game": j.get("game") or "poe2",
                    "league": j.get("league") or "永久", "query": j.get("query")}
            with self.lock:
                self.pending.append(item)
            self._send(200, json.dumps({"ok": True, "id": qid}, ensure_ascii=False))
        elif u.path == "/collect":
            try:
                j = json.loads(raw)
            except Exception:
                j = {"raw": raw}
            OUT.mkdir(parents=True, exist_ok=True)
            qid = str(j.get("id") or int(time.time() * 1000))
            p = OUT / ("%s.json" % qid)
            p.write_text(json.dumps(j, ensure_ascii=False, indent=1), encoding="utf-8")
            self._send(200, json.dumps({"ok": True, "saved": str(p)}, ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "not found"}))


def enqueue(game, league, query, qid=None):
    """派一个活（给外部工具调用）。"""
    item = {"id": qid or ("q%d" % int(time.time() * 1000)), "game": game, "league": league,
            "query": query}
    with Bridge.lock:
        Bridge.pending.append(item)
    return item


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8731)
    ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    srv = ThreadingHTTPServer((a.host, a.port), Bridge)
    print("国服市场代跑桥: http://%s:%d" % (a.host, a.port))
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
