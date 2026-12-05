#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地模型调用封装（形态 B：把本机模型当「工具」用，不占主模型上下文）。

★ 本机有一个 OpenAI 兼容的模型服务（DSH 自带 Strata）：
    http://127.0.0.1:8080/v1/chat/completions
    模型 id 由 /v1/models 列出（当前：qwen3.8-flash-next-unsloth-ud-iq4_xs-v31，262144 上下文）

★ 边界（与云模型同一条红线）：
   本地模型只做**提取 / 整理 / 审阅 / 改写**；
   **不参与任何数值计算与判定**（数值一律来自 PoB2 实测产物）；
   拿不到的内容必须回答「报告未载」，**不许猜**（提示词里显式要求，输出再由主模型核对）。

用法：
    python poe2-kit/local_llm.py --prompt "把这段 JSON 抽成表格" --file a.json
    python poe2-kit/local_llm.py --prompt-file p.txt --out result.md --max-tokens 2000
    python poe2-kit/local_llm.py --list
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_BASE = os.environ.get("POE2_LOCAL_LLM") or "http://127.0.0.1:8080"


def _api_key(base=DEFAULT_BASE):
    """本机模型服务的 api key。

    ★ Strata 的 launch 配置里有 api_key（%LOCALAPPDATA%\\Strata\\launch\\*.json），
    20261205 起 /v1/* 需要 Authorization: Bearer <key>（之前不需要）。
    优先级：环境变量 STRATA_API_KEY > launch 配置里最近修改的 json > 空（不带头）。

    ★ 注意：环境变量可能整个缺失（Agent 宿主起的进程 env 是空的），
    所以还要从 home 推导 LOCALAPPDATA。
    """
    k = os.environ.get("STRATA_API_KEY")
    if k:
        return k.strip()
    roots = []
    for v in (os.environ.get("LOCALAPPDATA"), os.environ.get("APPDATA")):
        if v:
            roots.append(Path(v))
    # ★ 环境变量可能整个缺失（Agent 宿主起的进程 env 只有 PATH 等几个），
    #   Path.home() 会直接抛异常 -> 逐级祖先找「存在 Strata/launch 的 AppData 根」。
    for _base in [Path(sys.executable), Path(__file__)]:
        try:
            for par in _base.parents:
                for _sub in ("AppData/Local", "AppData/Roaming"):
                    _d = par / _sub / "Strata" / "launch"
                    if _d.is_dir():
                        roots.append(par / _sub)
                        break
        except Exception:
            pass

    for root in roots:
        d = root / "Strata" / "launch"
        try:
            files = sorted(d.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
        except Exception:
            continue
        for f in files:
            try:
                j = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(j, dict) and j.get("api_key"):
                return str(j["api_key"]).strip()
    return ""


def _headers(extra=None):
    h = {"Accept": "application/json"}
    k = _api_key()
    if k:
        h["Authorization"] = "Bearer " + k
    if extra:
        h.update(extra)
    return h



def _get(path, base, timeout=30):
    req = urllib.request.Request(base + path, headers=_headers())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def list_models(base=DEFAULT_BASE):
    try:
        j = _get("/v1/models", base)
        return [m.get("id") for m in (j.get("data") or [])]
    except Exception as e:
        return ["<不可用: %s>" % str(e)[:80]]


def pick_model(base=DEFAULT_BASE):
    ids = list_models(base)
    ids = [i for i in ids if i and not i.startswith("<")]
    return ids[0] if ids else None


def chat(prompt, model=None, base=DEFAULT_BASE, max_tokens=2000, timeout=300, temperature=0.2):
    """一次对话补全。返回 (ok, 文本)。"""
    m = model or pick_model(base)
    if not m:
        return False, "本地模型服务不可用（%s）" % base
    body = json.dumps({"model": m,
                      "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": max_tokens, "temperature": temperature}).encode("utf-8")
    req = urllib.request.Request(base + "/v1/chat/completions", data=body, method="POST",
                                 headers=_headers({"Content-Type": "application/json"}))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return False, "HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:200])
    except Exception as e:
        return False, str(e)[:160]
    try:
        return True, j["choices"][0]["message"]["content"]
    except Exception:
        return False, ("响应结构异常: " + json.dumps(j, ensure_ascii=False)[:200])


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default=None, help="提示词")
    ap.add_argument("--prompt-file", default=None, help="提示词文件")
    ap.add_argument("--file", default=None, help="附加材料文件（放在提示词之后）")
    ap.add_argument("--out", default=None, help="输出到文件（默认打印）")
    ap.add_argument("--model", default=None)
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--max-tokens", type=int, default=2000)
    ap.add_argument("--list", action="store_true", help="只列模型")
    a = ap.parse_args()
    if a.list:
        for m in list_models(a.base):
            print(m)
        return 0
    p = a.prompt or ""
    if a.prompt_file:
        p = Path(a.prompt_file).read_text(encoding="utf-8")
    if a.file:
        p = p + "\n\n----- 材料 -----\n" + Path(a.file).read_text(encoding="utf-8")
    if not p.strip():
        print("需要 --prompt 或 --prompt-file")
        return 1
    ok, text = chat(p, a.model, a.base, a.max_tokens)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print("已写 %s（%d 字符）" % (a.out, len(text)))
    else:
        print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
