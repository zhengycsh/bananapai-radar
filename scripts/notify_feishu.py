#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""notify_feishu.py — 零依赖飞书自定义机器人主动推送模块（支持 HMAC-SHA256 签名与交互卡片）

配置优先级：
1. 环境变量 FEISHU_WEBHOOK_URL / FEISHU_SIGN_SECRET
2. 本地 state/config.json（已加入 .gitignore，严禁提交到仓库）
"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import hmac
import json
import os
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple


ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "state" / "config.json"


def load_config(config_path: Optional[Path] = None) -> dict:
    path = config_path or DEFAULT_CONFIG_PATH
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def resolve_feishu_creds(config_path: Optional[Path] = None) -> Tuple[str, str, bool]:
    cfg = load_config(config_path)
    fc = cfg.get("feishu") or {}
    env_url = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    env_sec = os.environ.get("FEISHU_SIGN_SECRET", "").strip()
    if env_url:
        return env_url, env_sec or str(fc.get("sign_secret") or "").strip(), True
    enabled = bool(fc.get("enabled", False))
    url = str(fc.get("webhook_url") or "").strip()
    sec = str(fc.get("sign_secret") or "").strip()
    return url, sec, (enabled and bool(url))


def gen_feishu_sign(timestamp: str, secret: str) -> str:
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def build_interactive_card(events: List[dict], title: str = "", subtitle: str = "") -> dict:
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    leader_cnt = sum(1 for ev in events if ev.get("leaders"))
    header_title = title or f"科技爆款热点 · 新增 {len(events)} 条（含大佬动态 {leader_cnt} 条）"
    sub = subtitle or f"bananapai-radar v7.0 · 3h 主动感知 · {now_str}"

    elements: List[dict] = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"**{sub}**\n严格近 48h · 按大众传播热度排序 · 已自动去重",
            },
        },
        {"tag": "hr"},
    ]

    for idx, ev in enumerate(events[:8], start=1):
        heat = ev.get("heat") or {}
        score = int(heat.get("hot_score", 0))
        leaders = ev.get("leaders") or []
        leader_tag = ""
        if leaders:
            names = "/".join(l.get("name_zh") or l.get("name_en", "") for l in leaders[:2])
            act = "发言/活动" if ev.get("leader_action") else "大佬相关"
            leader_tag = f"  `[{act} · {names}]`"
        hook_tags = " / ".join((heat.get("hook_tags") or [])[:2])
        url = str(ev.get("primary_url") or "")
        src_count = int(heat.get("participant_count", 1))
        src_names = "、".join((heat.get("participants") or [])[:3])
        line = (
            f"**{idx:02d}. [{score}分]** {ev.get('title', '')}{leader_tag}\n"
            f"标签：{hook_tags or '科技热点'} · 信源数：{src_count}（{src_names or '公开信源'}）"
        )
        elements.append({
            "tag": "div",
            "text": {"tag": "lark_md", "content": line},
        })
        if url.startswith("http"):
            elements.append({
                "tag": "action",
                "actions": [
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "查看原帖 / 报道"},
                        "type": "default",
                        "url": url,
                    }
                ],
            })
        if idx < min(len(events), 8):
            elements.append({"tag": "hr"})

    elements.append({
        "tag": "note",
        "elements": [
            {
                "tag": "plain_text",
                "content": "提示：本消息由 bananapai-radar 每 3 小时主动巡检去重发送；如需调整阈值或关闭，编辑本地 state/config.json。",
            }
        ],
    })

    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "carmine" if leader_cnt > 0 else "blue",
                "title": {"tag": "plain_text", "content": header_title},
            },
            "elements": elements,
        },
    }


def send_feishu_card(
    webhook_url: str,
    card_payload: dict,
    sign_secret: str = "",
    proxy: str = "",
    dry_run: bool = False,
) -> dict:
    payload = dict(card_payload)
    if sign_secret:
        ts = str(int(time.time()))
        payload["timestamp"] = ts
        payload["sign"] = gen_feishu_sign(ts, sign_secret)

    if dry_run:
        return {"ok": True, "dry_run": True, "payload": payload}

    if not webhook_url.startswith("https://"):
        raise ValueError("Feishu webhook_url 必须以 https:// 开头")

    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else [urllib.request.ProxyHandler({})]
    opener = urllib.request.build_opener(*handlers)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with opener.open(req, timeout=15) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    try:
        res = json.loads(raw)
    except Exception:
        res = {"raw": raw}
    code = res.get("code", res.get("StatusCode", 0))
    return {"ok": code == 0, "response": res}


def main() -> int:
    ap = argparse.ArgumentParser(description="发送飞书自定义机器人交互卡片")
    ap.add_argument("--input", default="", help="包含 events 数组的 JSON 文件（如 raw_signals.json 或 watch_report.json）")
    ap.add_argument("--config", default="", help="自定义 state/config.json 路径")
    ap.add_argument("--test", action="store_true", help="发送一条测试连通性卡片")
    ap.add_argument("--dry-run", action="store_true", help="仅打印卡片 JSON，不真正发起网络请求")
    ap.add_argument("--proxy", default="", help="可选代理（飞书国内域名一般直连即可）")
    args = ap.parse_args()

    cfg_path = Path(args.config) if args.config else DEFAULT_CONFIG_PATH
    webhook, secret, enabled = resolve_feishu_creds(cfg_path)

    if args.test:
        events = [{
            "title": "bananapai-radar v7.0 飞书主动感知连通成功",
            "primary_url": "https://github.com/zhengycsh/bananapai-radar",
            "leaders": [{"name_zh": "测试通知"}],
            "leader_action": True,
            "heat": {"hot_score": 99, "hook_tags": ["连通测试"], "participant_count": 1, "participants": ["local"]},
        }]
        card = build_interactive_card(events, title="飞书主动推送连通测试", subtitle="每 3 小时主动巡检 · 测试卡片")
    elif args.input:
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        events = data.get("new_events") or data.get("events") or []
        card = build_interactive_card(events[:8])
    else:
        raise SystemExit("请指定 --input <file.json> 或 --test")

    if not args.dry_run and not enabled:
        print("[SKIP] 飞书推送未启用或未配置 Webhook。请先运行: python scripts/setup_feishu.py")
        return 1

    res = send_feishu_card(webhook, card, sign_secret=secret, proxy=args.proxy, dry_run=args.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
