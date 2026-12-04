#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""国服 PoE2 官方交易行数据（GGG trade2 API，realm=poe2）

★ 端点（实测：匿名可用，不需要登录）
    https://poe.game.qq.com/api/trade2/data/leagues   302B
    https://poe.game.qq.com/api/trade2/data/items      284KB
    https://poe.game.qq.com/api/trade2/data/stats      990KB
    https://poe.game.qq.com/api/trade2/data/static     198KB

★ ★ 1 代 / 2 代必须隔离：同域名下的 /api/trade/ 是【PoE1】（类目全是夺宝奇兵/禁域/魔偶/灵柩
  等 1 代物品，且没有护符类目）；本模块只碰 /api/trade2/。
  判别依据（不靠猜）：/api/trade2/data/leagues 返回 realm="poe2" 且联赛 id 是中文
  （如「周年庆巅峰挑战」），与国服角色数据的 league 一致。

★ 腾讯网关会按请求特征分流：某些客户端拿到的是 302 维护页（HTML），不是 JSON。
  所以这里【禁止跟随重定向】并校验「能不能解析成 JSON」，避免把 HTML 当数据存下来。

用法：
    python poe2-kit/market_cn.py --refresh    # 抓取并落盘到 data/market_cn/
    python poe2-kit/market_cn.py --check      # 只检查本地快照
"""
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("POE2_DICT_DIR") or (HERE / "data")).resolve()
OUT = DATA / "market_cn"

HOST = "https://poe.game.qq.com"
PATHS = {
    "leagues": "/api/trade2/data/leagues",
    "items": "/api/trade2/data/items",
    "stats": "/api/trade2/data/stats",
    "static": "/api/trade2/data/static",
}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """禁止跟随重定向 —— 302 到维护页说明请求没被 API 受理。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def fetch_one(path, timeout=60):
    """取一个端点。返回 (ok, payload|错误信息)。

    校验点：
      - 状态码必须是 200
      - 响应体必须能解析成 JSON（防止把 HTML 维护页当数据）
    """
    req = urllib.request.Request(HOST + path, headers={
        "User-Agent": UA,
        "Accept": "application/json",
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    try:
        resp = _OPENER.open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location") or ""
        return False, "HTTP %s%s" % (e.code, (" -> " + loc) if loc else "")
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, str(e)[:120])
    raw = resp.read()
    try:
        return True, json.loads(raw.decode("utf-8"))
    except Exception as e:
        return False, "响应不是 JSON（%d 字节，前 60: %s）" % (
            len(raw), raw[:60].decode("utf-8", "replace"))


def refresh(only=None):
    """抓取全部（或指定）端点并落盘。返回 {name: (ok, info)}。"""
    OUT.mkdir(parents=True, exist_ok=True)
    res = {}
    for name, path in PATHS.items():
        if only and name not in only:
            continue
        ok, payload = fetch_one(path)
        if ok:
            p = OUT / ("%s.json" % name)
            p.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                         encoding="utf-8")
            n = len(payload.get("result") or []) if isinstance(payload, dict) else 0
            res[name] = (True, "%s（%d 段 / %d 字节）" % (p, n, p.stat().st_size))
        else:
            res[name] = (False, str(payload))
    return res


def load(name):
    """读本地快照（没有就返回 None）。"""
    p = OUT / ("%s.json" % name)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def official_bases():
    """官方 PoE2 基底 -> {中文名: 类目id}"""
    j = load("items")
    out = {}
    if not j:
        return out
    for c in j.get("result") or []:
        for e in (c.get("entries") or []):
            if e.get("type"):
                out[e["type"]] = c.get("id")
    return out


def official_stats():
    """官方 PoE2 词缀 -> {stat id: 文本}"""
    j = load("stats")
    out = {}
    if not j:
        return out
    for c in j.get("result") or []:
        for e in (c.get("entries") or []):
            if e.get("id"):
                out[e["id"]] = e.get("text")
    return out


def official_leagues():
    """官方联赛 -> [{id, realm, text}]"""
    j = load("leagues")
    return (j.get("result") or []) if j else []


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true", help="抓取官方数据并落盘")
    ap.add_argument("--only", default=None, help="只抓某个端点（leagues/items/stats/static）")
    ap.add_argument("--check", action="store_true", help="检查本地快照")
    a = ap.parse_args()
    if a.refresh:
        only = set(a.only.split(",")) if a.only else None
        res = refresh(only)
        print("=" * 78)
        print("国服 PoE2 官方交易行数据（GGG trade2，realm=poe2，匿名）")
        print("-" * 78)
        bad = 0
        for k, (ok, info) in res.items():
            print("  %-9s %s  %s" % (k, "OK " if ok else "X  ", info))
            if not ok:
                bad += 1
        print("  -> %s" % ("全部成功" if not bad else "%d 个失败" % bad))
        return 1 if bad else 0
    bases = official_bases()
    stats = official_stats()
    lgs = official_leagues()
    print("快照目录: %s" % OUT)
    print("  leagues %d | items 基底 %d | stats %d" % (len(lgs), len(bases), len(stats)))
    if not (bases or stats):
        print("  (无快照 —— 先跑 --refresh)")
        return 1
    for l in lgs:
        print("  league: %s (realm=%s)" % (l.get("text"), l.get("realm")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
