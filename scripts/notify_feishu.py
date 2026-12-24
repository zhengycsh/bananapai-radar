#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""notify_feishu.py — 零依赖飞书高颜值简报/决策卡片引擎（v2.0 · column_set 杂志排版）

支持：
- mode="webhook"（群自定义机器人，可选 HMAC-SHA256 签名）
- mode="app"（飞书开放平台自建应用机器人，支持 open_id / chat_id）
- 三套高颜值排版模板：radar（科技热点简报）/ decision（待你拍板选择题）/ notify（任务进度通知）
- 严禁使用丑陋的裸反引号或满屏全宽按钮；统一使用 column_set + <font> 色彩层级 + 行内直链
"""

from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import hmac
import json
import os
import re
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


def _friendly_source(src: str) -> str:
    mapping = {
        "qbitai.com": "量子位",
        "oschina.net": "OSChina",
        "ifanr.com": "爱范儿",
        "ithome.com": "IT之家",
        "tmtpost.com": "钛媒体",
        "huxiu.com": "虎嗅",
        "leiphone.com": "雷峰网",
        "technode.com": "TechNode",
        "hn": "HN",
        "github": "GitHub",
        "openai.com": "OpenAI",
        "techcrunch.com": "TechCrunch",
        "theverge.com": "The Verge",
        "venturebeat.com": "VentureBeat",
        "huggingface.co": "HF",
    }
    return mapping.get(src.lower(), src)


def _clean_title(title: str, max_len: int = 58) -> str:
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if len(t) > max_len:
        return t[: max_len - 1].rstrip() + "…"
    return t


def _meta_markup(ev: dict) -> str:
    heat = ev.get("heat") or {}
    parts: List[str] = []
    leaders = ev.get("leaders") or []
    if leaders:
        names = "/".join(l.get("name_zh") or l.get("name_en", "") for l in leaders[:2])
        act = "大佬发言" if ev.get("leader_action") else "大佬动态"
        parts.append(f"<font color='red'><b>{act} · {names}</b></font>")
    srcs = [_friendly_source(s) for s in (heat.get("participants") or [])[:2]]
    if srcs:
        parts.append(f"<font color='grey'>{' / '.join(srcs)}</font>")
    tags = [t for t in (heat.get("hook_tags") or []) if "大佬" not in t][:2]
    if tags:
        parts.append(f"<font color='grey'>{tags[0]}</font>")
    return "  ·  ".join(parts) or "<font color='grey'>科技热点</font>"


def _score_col(score: int, label: str = "", primary: bool = False) -> dict:
    color = "red" if primary or score >= 80 else "wathet"
    text = f"<font color='{color}'><b>{score}</b></font>\n<font color='grey'>{label}</font>" if label else f"<font color='{color}'><b>{score}</b></font>"
    return {
        "tag": "column",
        "width": "weighted",
        "weight": 1,
        "vertical_align": "center",
        "elements": [{"tag": "markdown", "content": text, "text_align": "center"}],
    }


def _kpi_block(items: List[Tuple[str, str, str]]) -> dict:
    cols = []
    for label, val, color in items:
        cols.append({
            "tag": "column",
            "width": "weighted",
            "weight": 1,
            "background_style": "grey",
            "padding": "8px 10px 8px 10px",
            "elements": [
                {
                    "tag": "markdown",
                    "content": f"<font color='{color}'><b>{val}</b></font>\n<font color='grey'>{label}</font>",
                    "text_align": "center",
                }
            ],
        })
    return {
        "tag": "column_set",
        "flex_mode": "trisect",
        "horizontal_spacing": "small",
        "columns": cols,
    }


def build_interactive_card(
    events: List[dict],
    title: str = "",
    subtitle: str = "",
    pool_count: int = 0,
    source_count: int = 17,
) -> dict:
    now_str = datetime.datetime.now().strftime("%m-%d %H:%M")
    # Prioritize mass-appeal events & tech leaders cleanly at top
    ordered = sorted(
        events,
        key=lambda e: (0 if e.get("leaders") else 1, -int((e.get("heat") or {}).get("hot_score", 0))),
    )[:6]
    leader_cnt = sum(1 for ev in ordered if ev.get("leaders"))
    header_title = title or "今日科技爆款简报"
    header_sub = subtitle or f"{now_str} 主动巡检 · 权威源去重推送"

    elements: List[dict] = [
        _kpi_block([
            ("本次新增", f"{len(ordered)} 条", "blue"),
            ("大佬动态", f"{leader_cnt} 条", "red" if leader_cnt else "grey"),
            ("权威信源", f"{source_count} 家" if not pool_count else f"{pool_count} 池", "grey"),
        ]),
    ]

    if ordered:
        # Hero #01 spotlight card
        h1 = ordered[0]
        h1_score = int((h1.get("heat") or {}).get("hot_score", 0))
        h1_url = str(h1.get("primary_url") or "")
        h1_title = _clean_title(str(h1.get("title") or ""), 64)
        h1_md = f"{_meta_markup(h1)}\n**{h1_title}**"
        if h1_url.startswith("http"):
            h1_md += f"\n[打开一手原帖 / 报道 →]({h1_url})"

        elements.append({"tag": "hr"})
        elements.append({"tag": "markdown", "content": "<font color='red'><b>首选焦点 #01</b></font>"})
        elements.append({
            "tag": "column_set",
            "flex_mode": "none",
            "background_style": "grey",
            "padding": "10px 12px 10px 12px",
            "horizontal_spacing": "small",
            "columns": [
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 1,
                    "vertical_align": "center",
                    "elements": [
                        {
                            "tag": "markdown",
                            "content": f"<font color='red'><b>{h1_score}</b></font>\n<font color='grey'>热度</font>",
                            "text_align": "center",
                        }
                    ],
                },
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 5,
                    "vertical_align": "center",
                    "elements": [{"tag": "markdown", "content": h1_md}],
                },
            ],
        })

    if len(ordered) > 1:
        elements.append({"tag": "markdown", "content": "<font color='grey'><b>其余值得盯的新动态</b></font>"})
        for idx, ev in enumerate(ordered[1:], start=2):
            score = int((ev.get("heat") or {}).get("hot_score", 0))
            url = str(ev.get("primary_url") or "")
            t = _clean_title(str(ev.get("title") or ""), 54)
            body_md = f"{_meta_markup(ev)}\n**{t}**" + (f"  [查看 →]({url})" if url.startswith("http") else "")
            elements.append({
                "tag": "column_set",
                "flex_mode": "none",
                "horizontal_spacing": "small",
                "columns": [
                    _score_col(score, f"#{idx:02d}", primary=bool(ev.get("leaders"))),
                    {
                        "tag": "column",
                        "width": "weighted",
                        "weight": 5,
                        "vertical_align": "center",
                        "elements": [{"tag": "markdown", "content": body_md}],
                    },
                ],
            })
            if idx < len(ordered):
                elements.append({"tag": "hr"})

    elements.append({"tag": "hr"})
    elements.append({
        "tag": "markdown",
        "content": "<font color='grey'>直接回复序号（如「写 #01」或「把 #02 做成图卡」），我立刻接手执行。</font>",
    })

    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "indigo",
                "title": {"tag": "plain_text", "content": header_title},
                "subtitle": {"tag": "plain_text", "content": header_sub},
            },
            "elements": elements,
        },
    }


def build_decision_card(
    title: str,
    context: str,
    options: List[Dict[str, str]],
    recommended: str = "",
    subtitle: str = "需要你拍板 · 完成后直接回我选项字母即可",
) -> dict:
    now_str = datetime.datetime.now().strftime("%m-%d %H:%M")
    elements: List[dict] = [
        {"tag": "markdown", "content": f"**背景**：{context}"},
        {"tag": "hr"},
    ]
    for opt in options:
        key = opt.get("key", "A")
        label = opt.get("title", "")
        desc = opt.get("desc", "")
        is_rec = key == recommended
        badge = f"<font color='red'><b>[{key} · 推荐]</b></font>" if is_rec else f"<font color='blue'><b>[{key}]</b></font>"
        elements.append({
            "tag": "column_set",
            "flex_mode": "none",
            "background_style": "grey" if is_rec else "default",
            "padding": "8px 10px 8px 10px",
            "columns": [
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 1,
                    "vertical_align": "center",
                    "elements": [{"tag": "markdown", "content": badge, "text_align": "center"}],
                },
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 5,
                    "elements": [{"tag": "markdown", "content": f"**{label}**\n<font color='grey'>{desc}</font>"}],
                },
            ],
        })
    elements.append({"tag": "hr"})
    elements.append({
        "tag": "markdown",
        "content": f"<font color='grey'>{now_str} · 在对话里直接回复选项（如「选 A」），我立刻继续执行。</font>",
    })
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "wathet",
                "title": {"tag": "plain_text", "content": f"待你决定：{title}"},
                "subtitle": {"tag": "plain_text", "content": subtitle},
            },
            "elements": elements,
        },
    }


def build_notify_card(
    title: str,
    summary: str,
    kpis: Optional[List[Tuple[str, str, str]]] = None,
    bullets: Optional[List[str]] = None,
    link_label: str = "",
    link_url: str = "",
    template: str = "blue",
) -> dict:
    now_str = datetime.datetime.now().strftime("%m-%d %H:%M")
    elements: List[dict] = []
    if kpis:
        elements.append(_kpi_block(kpis))
    if summary:
        elements.append({"tag": "markdown", "content": summary})
    if bullets:
        elements.append({"tag": "hr"})
        elements.append({"tag": "markdown", "content": "\n".join(f"- {b}" for b in bullets)})
    if link_url.startswith("http"):
        elements.append({"tag": "markdown", "content": f"[{link_label or '查看详情 →'}]({link_url})"})
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": template,
                "title": {"tag": "plain_text", "content": title},
                "subtitle": {"tag": "plain_text", "content": f"{now_str} · 创作者中枢实时回执"},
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
    ap = argparse.ArgumentParser(description="发送高颜值飞书交互卡片（v2.0 column_set 排版）")
    ap.add_argument("--input", default="", help="包含 events 数组的 JSON 文件")
    ap.add_argument("--config", default="", help="自定义 state/config.json 路径")
    ap.add_argument("--test", action="store_true", help="发送新版高颜值雷达样卡")
    ap.add_argument("--decision", default="", help="快速发送待决策卡片 JSON（含 title/context/options/recommended）")
    ap.add_argument("--notify-title", default="", help="快速发送进度通知卡片标题")
    ap.add_argument("--notify-body", default="", help="快速发送进度通知正文")
    ap.add_argument("--list-chats", action="store_true", help="自建应用模式下列出机器人所在群聊 chat_id")
    ap.add_argument("--dry-run", action="store_true", help="仅打印卡片 JSON")
    ap.add_argument("--proxy", default="", help="可选代理")
    args = ap.parse_args()

    cfg_path = Path(args.config) if args.config else DEFAULT_CONFIG_PATH
    target = resolve_feishu_target(cfg_path)

    if args.list_chats:
        if target.get("mode") != "app" or not target.get("app_id") or not target.get("app_secret"):
            print("[ERROR] --list-chats 需要配置 mode='app' 且填写 app_id 与 app_secret。")
            return 1
        print(json.dumps(list_bot_chats(target["app_id"], target["app_secret"], proxy=args.proxy), ensure_ascii=False, indent=2))
        return 0

    if args.decision:
        d = json.loads(Path(args.decision).read_text(encoding="utf-8-sig"))
        card = build_decision_card(
            d["title"], d["context"], d["options"], recommended=d.get("recommended", "")
        )
    elif args.notify_title:
        card = build_notify_card(args.notify_title, args.notify_body or "已完成当前阶段任务。")
    elif args.test:
        events = [
            {
                "title": "马斯克改写 Robotaxi 规则！特斯拉 Cybercab 开启个人车主交付",
                "primary_url": "https://www.qbitai.com/",
                "leaders": [{"name_zh": "马斯克"}],
                "leader_action": True,
                "heat": {"hot_score": 92, "hook_tags": ["大佬发言/活动", "未来生活"], "participants": ["qbitai.com", "x.com"]},
            },
            {
                "title": "腾讯开源 Hy4.1 flash，混元系列性价比最高的多模态模型",
                "primary_url": "https://www.oschina.net/",
                "leaders": [],
                "leader_action": False,
                "heat": {"hot_score": 84, "hook_tags": ["限免/省钱"], "participants": ["oschina.net"]},
            },
            {
                "title": "Moonshot Kimi 3.2 Flash 引发海外讨论",
                "primary_url": "https://technode.com/",
                "leaders": [],
                "leader_action": False,
                "heat": {"hot_score": 79, "hook_tags": ["首发/强对比"], "participants": ["hn", "technode.com"]},
            },
        ]
        card = build_interactive_card(events, title="今日科技爆款简报（新版排版）", pool_count=165, source_count=17)
    elif args.input:
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        events = data.get("new_events") or data.get("events") or []
        card = build_interactive_card(events[:6], pool_count=int(data.get("total_events") or 0))
    else:
        raise SystemExit("请指定 --input / --test / --decision / --notify-title / --list-chats")

    if not args.dry_run and not target.get("enabled"):
        print("[SKIP] 飞书推送未启用或缺少 receive_id / webhook_url。")
        return 1

    res = send_by_config(target, card, proxy=args.proxy, dry_run=args.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
