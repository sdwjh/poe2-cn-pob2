#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PoB2 常驻服务客户端（文件 IPC）。

★ 为什么需要它：
   变体扫描每次都要「起 PoB2 + 导入 char_data + 全量重算」-> 几十秒。
   常驻后：PoB2 进程一直在，导入只做一次，变体之间只做「虚拟替换 + 局部重算」。

★ 通信：文件 IPC（不改编宿主）
   请求 -> <tmp>/pob2_req.json
   响应 <- <tmp>/pob2_req.json.resp（+ .done 标记）

★ 用法：
    with PoB2Server(data_dir) as srv:
        rows = srv.scan({"op": {...}}, groups=[11])
"""
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class PoB2Server:
    """PoB2 常驻服务（一个 Lua 进程）。"""

    def __init__(self, data_dir, game_dir=None, idle_timeout=1800):
        self.data_dir = Path(data_dir)
        self.game_dir = Path(game_dir or (ROOT / "poe2-engine" / "PoE2Game"))
        self.idle_timeout = idle_timeout
        self.proc = None
        self.req = None
        self._tmpdir = None

    # ---------- 生命周期 ----------
    def start(self, timeout=120):
        """启动 PoB2 服务进程，等到它就绪。"""
        import _proc
        if self.proc is not None:
            return True
        self._tmpdir = tempfile.mkdtemp(prefix="pob2_srv_")
        self.req = Path(self._tmpdir) / "pob2_req.json"
        cd = self.data_dir / "char_data.json"
        if not cd.is_file():
            raise RuntimeError("char_data.json 缺失: %s" % cd)
        cmd = [sys_exe(), str(HERE / "run_lua.py"), str(self.game_dir),
               str(HERE / "pob2_server.lua"), str(cd), "11",
               str(HERE / "pob2_adapter.lua")]
        env = dict(os.environ)
        env.setdefault("CI", "1")
        env["POB2_REQ"] = str(self.req)
        # ★ 服务的 stdout/stderr 写日志文件（否则看不到 PoB2 的加载输出）
        self.log_path = Path(self._tmpdir) / "pob2_srv.log"
        self._logf = open(self.log_path, "w", encoding="utf-8")
        self.proc = _proc.popen(cmd, cwd=str(HERE), env=env,
                                stdout=self._logf, stderr=self._logf)
        # 等就绪：服务写 .ready 标记（PoB2 加载完成）
        ready = Path(str(self.req) + ".ready")
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError("PoB2 服务进程退出（code=%s）" % self.proc.returncode)
            if ready.is_file():
                return True
            time.sleep(0.1)
        raise RuntimeError("PoB2 服务启动超时（%s 秒）" % timeout)

    def stop(self):
        if self.proc is not None:
            try:
                self.proc.terminate()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=5)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
            self.proc = None
        if getattr(self, "_logf", None):
            try:
                self._logf.close()
            except Exception:
                pass
            self._logf = None
        if self._tmpdir and os.path.isdir(self._tmpdir):
            shutil.rmtree(self._tmpdir, ignore_errors=True)
            self._tmpdir = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *a):
        self.stop()

    # ---------- IPC ----------
    def request(self, obj, timeout=120):
        """发一个请求，等响应。"""
        if self.proc is None:
            raise RuntimeError("服务没启动")
        resp = Path(str(self.req) + ".resp")
        done = Path(str(self.req) + ".done")
        for p in (resp, done):
            try:
                p.unlink()
            except Exception:
                pass
        self.req.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        t0 = time.time()
        while time.time() - t0 < timeout:
            if done.is_file():
                time.sleep(0.01)
                raw = resp.read_text(encoding="utf-8")
                try:
                    return json.loads(raw)
                except Exception as e:
                    raise RuntimeError("响应不是合法 JSON: %s" % str(e)[:100])
            if self.proc.poll() is not None:
                raise RuntimeError("PoB2 服务进程意外退出（code=%s）" % self.proc.returncode)
            time.sleep(0.005)
        raise RuntimeError("PoB2 服务请求超时（%s 秒）" % timeout)

    # ---------- 业务 ----------
    def scan(self, op=None, groups=None, only_skill=None, timeout=120):
        """算一个变体（虚拟替换 + 局部重算），返回扫描行。"""
        req = {"cmd": "scan", "op": op, "groups": groups}
        if only_skill:
            req["only_skill"] = only_skill
        r = self.request(req, timeout=timeout)
        if not r.get("ok"):
            raise RuntimeError("变体计算失败: %s" % (r.get("message") or r.get("error") or "?"))
        return r.get("rows") or []

    def set_config(self, settings, timeout=120):
        """打开 PoB2 的条件配置项（★ 条件型辅助石需要它才能算出收益）。

        settings: [{"var": "momentumDamage", "value": True}, ...]
        """
        r = self.request({"cmd": "setconfig", "settings": settings}, timeout=timeout)
        if not r.get("ok"):
            raise RuntimeError("setconfig 失败: %s" % (r.get("error") or "?"))
        return r.get("applied") or {}


    def reload(self, char_path, timeout=120, needs_tree=False):
        """重新导入 char_data（珠宝 / 消融变体要改结构）。

        ★ needs_tree 与批量路径一致：只有改天赋的变体才重导天赋与珠宝
        """
        r = self.request({"cmd": "reload", "char": str(char_path),
                         "needs_tree": bool(needs_tree)}, timeout=timeout)
        if not r.get("ok"):
            raise RuntimeError("reload 失败: %s" % (r.get("error") or "?"))
        return True

def sys_exe():
    """当前解释器（run_lua.py 要用同一个）。"""
    import sys
    return sys.executable
    import sys
    return sys.executable


if __name__ == "__main__":
    import sys
    dd = sys.argv[1] if len(sys.argv) > 1 else str(HERE / "data")
    with PoB2Server(dd) as srv:
        print("服务就绪")
        print("ping ->", srv.request({"cmd": "ping"}))
