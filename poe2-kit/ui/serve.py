# -*- coding: utf-8 -*-
"""极简只读本地服务：python poe2-kit/ui/serve.py 后打开 http://localhost:8002

- 以 poe2-kit 目录为根提供静态文件，index.html 里的相对路径 ../data/... 直接可取。
- status_snapshot.json 与 capability_summary.json 不落盘：
  请求时现场调用 agent_api 的同名函数生成 JSON（只读，不重新计算，不写文件，不调 PoB2）。
- 只响应 GET，不写任何文件。Ctrl C 结束。
"""
import json
import sys
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))

PORT = 8002


def _snapshot_payload(name):
    """现场生成 JSON 字符串。两个函数都是只读：不写文件、不调 PoB2。"""
    import agent_api
    if name == "status_snapshot.json":
        data = agent_api.status_snapshot()
    else:
        data = agent_api.capability_summary()
    return json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(KIT), **kwargs)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.path = "/ui/index.html"
            return super().do_GET()
        base = self.path.split("?", 1)[0].rsplit("/", 1)[-1]
        if base in ("status_snapshot.json", "capability_summary.json"):
            try:
                payload = _snapshot_payload(base)
            except Exception:
                self.send_error(500, "snapshot failed")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        super().do_GET()


def main():
    ThreadingHTTPServer.allow_reuse_address = True
    httpd = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("serving %s at http://localhost:%d" % (KIT, PORT))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
