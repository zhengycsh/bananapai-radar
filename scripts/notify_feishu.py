#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""notify_feishu.py — 零依赖飞书主动推送模块（同时支持【自建应用机器人】与【群自定义 Webhook】）

模式 1（mode="app"，推荐，支持单聊与群聊）：
  环境变量：FEISHU_APP_ID / FEISHU_APP_SECRET / FEISHU_RECEIVE_ID / FEISHU_RECEIVE_ID_TYPE (open_id|chat_id|user_id|email)
  或本地 gitignored state/config.json -> feishu.{mode:"app", app_id, app_secret, receive_id, receive_id_type}

模式 2（mode="webhook"，群自定义机器人）：
  环境变量：FEISHU_WEBHOOK_URL / FEISHU_SIGN_SECRET
  或本地 gitignored state/config.json -> feishu.{mode:"webhook", webhook_url, sign_secret}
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
import urllib.error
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
    """Backward-compatible helper for webhook mode -> (webhook_url, sign_secret, enabled)."""
    cfg = load_config(config_path)
    fc = cfg.get("feishu") or {}
    env_url = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    env_sec = os.environ.get("FEISHU_SIGN_SECRET", "").strip()
    if env_url:
        return env_url, env_sec or str(fc.get("sign_secret") or "").strip(), True
    mode = str(fc.get("mode") or ("app" if fc.get("app_id") else "webhook")).lower()
    if mode == "app":
        enabled = bool(fc.get("enabled", False)) and bool(fc.get("app_id")) and bool(fc.get("app_secret")) and bool(fc.get("receive_id"))
        return "", "", enabled
    enabled = bool(fc.get("enabled", False))
    url = str(fc.get("webhook_url") or "").strip()
    sec = str(fc.get("sign_secret") or "").strip()
    return url, sec, (enabled and bool(url))


def resolve_feishu_target(config_path: Optional[Path] = None) -> dict:
    """Resolve full Feishu delivery config for either 'app' or 'webhook' mode."""
    cfg = load_config(config_path)
    fc = cfg.get("feishu") or {}

    env_app_id = os.environ.get("FEISHU_APP_ID", "").strip()
    env_app_secret = os.environ.get("FEISHU_APP_SECRET", "").strip()
    env_recv = os.environ.get("FEISHU_RECEIVE_ID", "").strip()
    env_recv_type = os.environ.get("FEISHU_RECEIVE_ID_TYPE", "").strip()
    env_wh = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    env_sec = os.environ.get("FEISHU_SIGN_SECRET", "").strip()

    if env_app_id and env_app_secret:
        recv = env_recv or str(fc.get("receive_id") or "").strip()
        return {
            "mode": "app",
            "app_id": env_app_id,
            "app_secret": env_app_secret,
            "receive_id": recv,
            "receive_id_type": env_recv_type or str(fc.get("receive_id_type") or "chat_id"),
            "enabled": bool(recv),
        }
    if env_wh:
        return {
            "mode": "webhook",
            "webhook_url": env_wh,
            "sign_secret": env_sec or str(fc.get("sign_secret") or "").strip(),
            "enabled": True,
        }

    mode = str(fc.get("mode") or ("app" if fc.get("app_id") else "webhook")).lower()
    if mode == "app":
        app_id = str(fc.get("app_id") or "").strip()
        app_secret = str(fc.get("app_secret") or "").strip()
        recv = str(fc.get("receive_id") or "").strip()
        return {
            "mode": "app",
            "app_id": app_id,
            "app_secret": app_secret,
            "receive_id": recv,
            "receive_id_type": str(fc.get("receive_id_type") or "chat_id"),
            "enabled": bool(fc.get("enabled", False)) and bool(app_id) and bool(app_secret) and bool(recv),
        }

    url = str(fc.get("webhook_url") or "").strip()
    return {
        "mode": "webhook",
        "webhook_url": url,
        "sign_secret": str(fc.get("sign_secret") or "").strip(),
        "enabled": bool(fc.get("enabled", False)) and bool(url),
    }


def gen_feishu_sign(timestamp: str, secret: str) -> str:
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def _http_json(url: str, body: Optional[dict] = None, headers: Optional[dict] = None, method: str = "POST", proxy: str = "") -> dict:
    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else [urllib.request.ProxyHandler({})]
    opener = urllib.request.build_opener(*handlers)
    hdrs = {"Content-Type": "application/json; charset=utf-8"}
    if headers:
        hdrs.update(headers)
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with opener.open(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
    try:
        return json.loads(raw)
    except Exception:
        return {"raw": raw}


def get_tenant_access_token(app_id: str, app_secret: str, proxy: str = "") -> str:
    res = _http_json(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        {"app_id": app_id, "app_secret": app_secret},
        method="POST",
        proxy=proxy,
    )
    if res.get("code") != 0 or not res.get("tenant_access_token"):
        raise RuntimeError(f"获取飞书 tenant_access_token 失败: {res}")
    return str(res["tenant_access_token"])


def list_bot_chats(app_id: str, app_secret: str, proxy: str = "") -> dict:
    token = get_tenant_access_token(app_id, app_secret, proxy=proxy)
    return _http_json(
        "https://open.feishu.cn/open-apis/im/v1/chats?page_size=20",
        headers={"Authorization": f"Bearer {token}"},
        method="GET",
        proxy=proxy,
    )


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
        elements.append({"tag": "div", "text": {"tag": "lark_md", "content": line}})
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
        return {"ok": True, "mode": "webhook", "dry_run": True, "payload": payload}

    if not webhook_url.startswith("https://"):
        raise ValueError("Feishu webhook_url 必须以 https:// 开头")

    res = _http_json(webhook_url, payload, method="POST", proxy=proxy)
    code = res.get("code", res.get("StatusCode", 0))
    return {"ok": code == 0, "mode": "webhook", "response": res}


def send_feishu_app_card(
    app_id: str,
    app_secret: str,
    receive_id: str,
    card_payload: dict,
    receive_id_type: str = "chat_id",
    proxy: str = "",
    dry_run: bool = False,
) -> dict:
    card_obj = card_payload.get("card") or card_payload
    body = {
        "receive_id": receive_id,
        "msg_type": "interactive",
        "content": json.dumps(card_obj, ensure_ascii=False),
    }
    if dry_run:
        return {"ok": True, "mode": "app", "dry_run": True, "receive_id_type": receive_id_type, "payload": body}

    token = get_tenant_access_token(app_id, app_secret, proxy=proxy)
    url = f"https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type={receive_id_type}"
    res = _http_json(url, body, headers={"Authorization": f"Bearer {token}"}, method="POST", proxy=proxy)
    return {"ok": res.get("code") == 0, "mode": "app", "response": res}


def send_by_config(target: dict, card_payload: dict, proxy: str = "", dry_run: bool = False) -> dict:
    if target.get("mode") == "app":
        return send_feishu_app_card(
            target.get("app_id", ""),
            target.get("app_secret", ""),
            target.get("receive_id", ""),
            card_payload,
            receive_id_type=target.get("receive_id_type", "chat_id"),
            proxy=proxy,
            dry_run=dry_run,
        )
    return send_feishu_card(
        target.get("webhook_url", ""),
        card_payload,
        sign_secret=target.get("sign_secret", ""),
        proxy=proxy,
        dry_run=dry_run,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="发送飞书交互卡片（支持自建应用机器人与群自定义 Webhook）")
    ap.add_argument("--input", default="", help="包含 events 数组的 JSON 文件")
    ap.add_argument("--config", default="", help="自定义 state/config.json 路径")
    ap.add_argument("--test", action="store_true", help="发送一条测试连通性卡片")
    ap.add_argument("--list-chats", action="store_true", help="自建应用模式下列出机器人所在群聊 chat_id")
    ap.add_argument("--dry-run", action="store_true", help="仅打印卡片 JSON，不真正发起网络请求")
    ap.add_argument("--proxy", default="", help="可选代理（飞书国内域名一般直连即可）")
    args = ap.parse_args()

    cfg_path = Path(args.config) if args.config else DEFAULT_CONFIG_PATH
    target = resolve_feishu_target(cfg_path)

    if args.list_chats:
        if target.get("mode") != "app" or not target.get("app_id") or not target.get("app_secret"):
            print("[ERROR] --list-chats 需要配置 mode='app' 且填写 app_id 与 app_secret。")
            return 1
        print(json.dumps(list_bot_chats(target["app_id"], target["app_secret"], proxy=args.proxy), ensure_ascii=False, indent=2))
        return 0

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
        raise SystemExit("请指定 --input <file.json> 或 --test 或 --list-chats")

    if not args.dry_run and not target.get("enabled"):
        print("[SKIP] 飞书推送未启用或缺少 receive_id / webhook_url。请先运行: python scripts/setup_feishu.py")
        return 1

    res = send_by_config(target, card, proxy=args.proxy, dry_run=args.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
