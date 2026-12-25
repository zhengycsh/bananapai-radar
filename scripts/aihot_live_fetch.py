#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""aihot_live_fetch.py — 基于上游 KKKKhazix/khazix-skills/aihot (MIT) 的匿名只读 AIHOT 实时采集器

遵循上游规范：
- 仅向 https://aihot.news/ 发起 GET 请求；
- 必须携带 Accept-Encoding: gzip（否则服务端返回 HTTP 406）；
- 返回整理好的中文 Markdown；个人非商业/内部使用免费，外部商用须遵守 https://aihot.news/terms。
"""

from __future__ import annotations

import argparse
import gzip
import urllib.parse
import urllib.request
from pathlib import Path


def fetch_aihot_markdown(mode: str = "latest", query: str = "", window: str = "24h", proxy: str = "") -> str:
    if mode == "search" and query:
        url = f"https://aihot.news/api/v1/agent/search?q={urllib.parse.quote(query)}"
    elif mode == "hot":
        url = "https://aihot.news/api/v1/agent/hot"
    elif mode == "daily":
        url = "https://aihot.news/api/v1/agent/daily"
    else:
        url = f"https://aihot.news/api/v1/agent/latest?window={urllib.parse.quote(window)}"

    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else []
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "aihot-skill/2.0.0 (+https://aihot.news/aihot-skill/)",
            "Accept-Encoding": "gzip",
        },
    )
    with opener.open(req, timeout=20) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding", "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
    return raw.decode("utf-8", errors="replace")


def main() -> int:
    ap = argparse.ArgumentParser(description="查询 AIHOT 匿名只读接口（自动 gzip 解压）")
    ap.add_argument("--mode", choices=["latest", "hot", "daily", "search"], default="latest")
    ap.add_argument("--query", default="", help="search 模式关键词")
    ap.add_argument("--window", default="24h", help="latest 模式时间窗：24h | 7d")
    ap.add_argument("--proxy", default="", help="可选 HTTP 代理")
    ap.add_argument("--out", default="", help="可选写出 Markdown 文件路径")
    args = ap.parse_args()

    md = fetch_aihot_markdown(mode=args.mode, query=args.query, window=args.window, proxy=args.proxy)
    if args.out:
        p = Path(args.out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(md, encoding="utf-8")
        print(f"[aihot_live_fetch] OK -> {p} ({len(md)} chars)")
    else:
        print(md[:2500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
