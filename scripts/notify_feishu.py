#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""notify_feishu.py — v3.1 零依赖飞书卡片 Schema 2.0 极简纯白引擎

审美与区分度铁律（严禁彩虹杂色/粉蓝浅底抬头）：
- 纯白 header（template="default"）+ 墨黑主字 + 高区分度类型图标/彩色标签/标题前缀
- 强制每张卡片在【左图标 + 标题前缀 + 右侧彩色标签 + 顶部来源栏】四维清晰区分通知类型：
  radar(📡 热点雷达/红) / decision(❓ 待你拍板/红) / video(🎬 视频成片/蓝) /
  article(📰 图文交付/青) / audit(🛡️ 审计上线/紫) / alert(🚨 异常告警/橙) /
  sync(🧠 记忆同步/浅蓝) / skill(🧩 技能发布/靛蓝) / done(✅ 完成回执/绿)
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


CARD_PROFILES: Dict[str, dict] = {
    "radar": {
        "emoji": "📡",
        "prefix": "热点雷达",
        "tag": "📡 热点雷达",
        "tag_color": "red",
        "icon": "bell_outlined",
        "icon_color": "red",
    },
    "decision": {
        "emoji": "❓",
        "prefix": "待你拍板",
        "tag": "❓ 待你决定",
        "tag_color": "red",
        "icon": "help_outlined",
        "icon_color": "red",
    },
    "video": {
        "emoji": "🎬",
        "prefix": "视频成片",
        "tag": "🎬 视频成片",
        "tag_color": "blue",
        "icon": "video_outlined",
        "icon_color": "blue",
    },
    "article": {
        "emoji": "📰",
        "prefix": "图文交付",
        "tag": "📰 图文交付",
        "tag_color": "turquoise",
        "icon": "doc_outlined",
        "icon_color": "turquoise",
    },
    "audit": {
        "emoji": "🛡️",
        "prefix": "审计上线",
        "tag": "🛡️ 审计上线",
        "tag_color": "purple",
        "icon": "flag_outlined",
        "icon_color": "purple",
    },
    "alert": {
        "emoji": "🚨",
        "prefix": "异常告警",
        "tag": "🚨 异常告警",
        "tag_color": "orange",
        "icon": "warning_outlined",
        "icon_color": "orange",
    },
    "sync": {
        "emoji": "🧠",
        "prefix": "记忆同步",
        "tag": "🧠 记忆同步",
        "tag_color": "wathet",
        "icon": "refresh_outlined",
        "icon_color": "wathet",
    },
    "skill": {
        "emoji": "🧩",
        "prefix": "技能发布",
        "tag": "🧩 技能发布",
        "tag_color": "indigo",
        "icon": "code_outlined",
        "icon_color": "indigo",
    },
    "done": {
        "emoji": "✅",
        "prefix": "完成回执",
        "tag": "✅ 完成回执",
        "tag_color": "green",
        "icon": "done_outlined",
        "icon_color": "green",
    },
}

_KIND_ALIASES = {
    "notify": "done",
    "success": "done",
    "error": "alert",
    "warn": "alert",
    "warning": "alert",
    "qa": "audit",
    "report": "audit",
    "gzh": "article",
    "xhs": "article",
    "memory": "sync",
    "notion": "sync",
    "feishu": "sync",
}


def infer_notify_kind(title: str, origin: str = "", trigger: str = "", kind: str = "") -> str:
    k = (kind or "").strip().lower()
    if k and k != "auto":
        k = _KIND_ALIASES.get(k, k)
        if k in CARD_PROFILES:
            return k
    hay = f"{title} {origin} {trigger}".lower()
    rules = [
        ("alert", r"报错|失败|异常|告警|阻断|崩溃|熔断|泄露|error|fail|oom|blocked|503|403|401"),
        ("audit", r"红队|审计|深审|加固|质检|安全区|校验|验收|\bqa\b|audit"),
        ("decision", r"拍板|选择|决策|待定|二选一|确认|decision"),
        ("radar", r"雷达|热点|爆款简报|巡检|radar|top12|top10"),
        ("video", r"视频|成片|2k|4k|竖屏|横屏|remotion|渲染|配音|口播|剪辑|\.mp4"),
        ("article", r"公众号|图文|小红书|图卡|文章|排版|gzh|xhs|封面"),
        ("sync", r"同步|记忆|知识库|notion|飞书|提词器|shared-memory"),
        ("skill", r"skill|技能|仓库|github|发布|上线|打包|mcp"),
    ]
    for target_kind, pat in rules:
        if re.search(pat, hay):
            return target_kind
    return "done"


def _format_card_title(title: str, profile: dict) -> str:
    clean = re.sub(r"\s+", " ", str(title or "")).strip()
    emojis = tuple(p["emoji"] for p in CARD_PROFILES.values()) + ("🔥", "⚡", "📢", "📌")
    if clean.startswith(emojis):
        return clean
    if clean.startswith("【"):
        return f"{profile['emoji']} {clean}"
    return f"{profile['emoji']}【{profile['prefix']}】{clean}"


def _tag(text: str, color: str = "neutral") -> dict:
    return {"tag": "text_tag", "text": {"tag": "plain_text", "content": text}, "color": color}


def _std_icon(token: str, color: str = "grey") -> dict:
    return {"tag": "standard_icon", "token": token, "color": color}


def _origin_banner(origin: str, trigger: str, ts: str, icon_color: str = "grey") -> dict:
    return {
        "tag": "div",
        "icon": _std_icon("info_outlined", icon_color),
        "text": {
            "tag": "lark_md",
            "content": f"<font color='grey'>来源：</font>**{origin}**<font color='grey'>  ｜  {trigger}  ｜  {ts}</font>",
        },
    }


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
    tags = [t for t in (heat.get("hook_tags") or []) if "大佬" not in t][:1]
    if tags:
        parts.append(f"<font color='grey'>{tags[0]}</font>")
    return "  ·  ".join(parts) or "<font color='grey'>科技热点</font>"


def _stat_strip(items: List[Tuple[str, str, bool]]) -> dict:
    cols = []
    for label, val, accent in items:
        num_txt = f"<font color='red'>**{val}**</font>" if accent else f"**{val}**"
        cols.append({
            "tag": "column",
            "width": "weighted",
            "weight": 1,
            "vertical_align": "center",
            "padding": "6px 8px 6px 8px",
            "elements": [
                {"tag": "markdown", "content": num_txt, "text_size": "heading-1", "text_align": "center"},
                {"tag": "markdown", "content": f"<font color='grey'>{label}</font>", "text_size": "notation", "text_align": "center"},
            ],
        })
    return {
        "tag": "column_set",
        "flex_mode": "trisect",
        "horizontal_spacing": "small",
        "columns": cols,
    }


def _card_shell(
    title: str,
    subtitle: str,
    tags: List[dict],
    elements: List[dict],
    icon_token: str = "remind_outlined",
    icon_color: str = "red",
) -> dict:
    return {
        "msg_type": "interactive",
        "card": {
            "schema": "2.0",
            "config": {"wide_screen_mode": True, "update_multi": True},
            "header": {
                "template": "default",
                "icon": _std_icon(icon_token, icon_color),
                "title": {"tag": "plain_text", "content": title},
                "subtitle": {"tag": "plain_text", "content": subtitle},
                "text_tag_list": tags[:3],
            },
            "body": {
                "vertical_spacing": "medium",
                "padding": "12px 16px 16px 16px",
                "elements": elements,
            },
        },
    }


def build_interactive_card(
    events: List[dict],
    title: str = "",
    subtitle: str = "",
    pool_count: int = 0,
    source_count: int = 17,
    origin: str = "bananapai-radar v7.0",
    trigger: str = "每 3 小时自动巡检",
) -> dict:
    now_str = datetime.datetime.now().strftime("%m-%d %H:%M")
    prof = CARD_PROFILES["radar"]
    ordered = sorted(
        events,
        key=lambda e: (0 if e.get("leaders") else 1, -int((e.get("heat") or {}).get("hot_score", 0))),
    )[:6]
    leader_cnt = sum(1 for ev in ordered if ev.get("leaders"))

    header_title = _format_card_title(title or "科技爆款热点简报", prof)
    header_sub = subtitle or f"近 48h 权威信源去重 · 按大众传播热度排序"
    header_tags = [_tag(prof["tag"], prof["tag_color"]), _tag(origin, "neutral"), _tag(trigger, "neutral")]
    if leader_cnt:
        header_tags = [_tag(prof["tag"], prof["tag_color"]), _tag(f"含大佬 {leader_cnt}", "red"), _tag(trigger, "neutral")]

    elements: List[dict] = [
        _origin_banner(origin, trigger, now_str, icon_color=prof["icon_color"]),
        {"tag": "hr"},
        _stat_strip([
            ("本次新增", f"{len(ordered)}", False),
            ("大佬动态", f"{leader_cnt}", leader_cnt > 0),
            ("扫描事件池", f"{pool_count or source_count}", False),
        ]),
    ]

    if ordered:
        h1 = ordered[0]
        h1_score = int((h1.get("heat") or {}).get("hot_score", 0))
        h1_url = str(h1.get("primary_url") or "")
        h1_title = _clean_title(str(h1.get("title") or ""), 64)
        hero_right = [
            {
                "tag": "div",
                "icon": _std_icon("user_outlined" if h1.get("leaders") else "doc_outlined", "red" if h1.get("leaders") else "grey"),
                "text": {"tag": "lark_md", "content": _meta_markup(h1)},
            },
            {"tag": "markdown", "content": f"**{h1_title}**", "text_size": "heading-3"},
        ]
        if h1_url.startswith("http"):
            hero_right.append({
                "tag": "button",
                "text": {"tag": "plain_text", "content": "打开一手原帖"},
                "type": "default",
                "size": "small",
                "icon": _std_icon("external-link_outlined", "default"),
                "url": h1_url,
            })

        elements.append({"tag": "hr"})
        elements.append({
            "tag": "column_set",
            "flex_mode": "none",
            "horizontal_spacing": "medium",
            "columns": [
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 1,
                    "vertical_align": "center",
                    "elements": [
                        {"tag": "markdown", "content": f"<font color='red'>**{h1_score}**</font>", "text_size": "heading-0", "text_align": "center"},
                        {"tag": "markdown", "content": "<font color='red'>首选 #01</font>", "text_size": "notation", "text_align": "center"},
                    ],
                },
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 5,
                    "vertical_align": "center",
                    "elements": hero_right,
                },
            ],
        })

    if len(ordered) > 1:
        elements.append({"tag": "hr"})
        for idx, ev in enumerate(ordered[1:], start=2):
            score = int((ev.get("heat") or {}).get("hot_score", 0))
            url = str(ev.get("primary_url") or "")
            t = _clean_title(str(ev.get("title") or ""), 54)
            is_ldr = bool(ev.get("leaders"))
            score_txt = f"<font color='red'>**{score}**</font>" if is_ldr else f"**{score}**"
            link_tail = f"  [查看 →]({url})" if url.startswith("http") else ""
            elements.append({
                "tag": "column_set",
                "flex_mode": "none",
                "horizontal_spacing": "medium",
                "columns": [
                    {
                        "tag": "column",
                        "width": "weighted",
                        "weight": 1,
                        "vertical_align": "center",
                        "elements": [
                            {"tag": "markdown", "content": score_txt, "text_size": "heading-2", "text_align": "center"},
                            {"tag": "markdown", "content": f"<font color='grey'>#{idx:02d}</font>", "text_size": "notation", "text_align": "center"},
                        ],
                    },
                    {
                        "tag": "column",
                        "width": "weighted",
                        "weight": 5,
                        "vertical_align": "center",
                        "elements": [
                            {
                                "tag": "div",
                                "icon": _std_icon("user_outlined" if is_ldr else "doc_outlined", "red" if is_ldr else "grey"),
                                "text": {"tag": "lark_md", "content": _meta_markup(ev)},
                            },
                            {"tag": "markdown", "content": f"**{t}**{link_tail}", "text_size": "normal"},
                        ],
                    },
                ],
            })
            if idx < len(ordered):
                elements.append({"tag": "hr"})

    elements.append({"tag": "hr"})
    elements.append({
        "tag": "div",
        "icon": _std_icon("chat_outlined", "grey"),
        "text": {"tag": "lark_md", "content": "<font color='grey'>直接回复序号（如「写 #01」或「把 #02 做成图卡」）即可开干。</font>"},
    })

    return _card_shell(
        header_title,
        header_sub,
        header_tags,
        elements,
        icon_token=prof["icon"],
        icon_color=prof["icon_color"],
    )


def build_decision_card(
    title: str,
    context: str,
    options: List[Dict[str, str]],
    recommended: str = "",
    origin: str = "反重力",
    trigger: str = "任务待拍板",
) -> dict:
    now_str = datetime.datetime.now().strftime("%m-%d %H:%M")
    prof = CARD_PROFILES["decision"]
    elements: List[dict] = [
        _origin_banner(origin, trigger, now_str, icon_color=prof["icon_color"]),
        {"tag": "hr"},
        {"tag": "markdown", "content": context, "text_size": "normal"},
    ]
    for opt in options:
        key = opt.get("key", "A")
        label = opt.get("title", "")
        desc = opt.get("desc", "")
        is_rec = key == recommended
        badge = f"<font color='red'>**{key}**</font>" if is_rec else f"**{key}**"
        sub_lbl = "<font color='red'>推荐</font>" if is_rec else "<font color='grey'>选项</font>"
        elements.append({"tag": "hr"})
        elements.append({
            "tag": "column_set",
            "flex_mode": "none",
            "horizontal_spacing": "medium",
            "columns": [
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 1,
                    "vertical_align": "center",
                    "elements": [
                        {"tag": "markdown", "content": badge, "text_size": "heading-1", "text_align": "center"},
                        {"tag": "markdown", "content": sub_lbl, "text_size": "notation", "text_align": "center"},
                    ],
                },
                {
                    "tag": "column",
                    "width": "weighted",
                    "weight": 5,
                    "vertical_align": "center",
                    "elements": [
                        {
                            "tag": "div",
                            "icon": _std_icon("check-circle_outlined" if is_rec else "right_outlined", "red" if is_rec else "grey"),
                            "text": {"tag": "lark_md", "content": f"**{label}**"},
                        },
                        {"tag": "markdown", "content": f"<font color='grey'>{desc}</font>", "text_size": "notation"},
                    ],
                },
            ],
        })
    elements.append({"tag": "hr"})
    elements.append({
        "tag": "div",
        "icon": _std_icon("chat_outlined", "grey"),
        "text": {"tag": "lark_md", "content": "<font color='grey'>在对话里直接回复选项字母（如「选 A」），我立刻按你的决定继续执行。</font>"},
    })

    return _card_shell(
        _format_card_title(title, prof),
        f"{origin} · {trigger}",
        [_tag(prof["tag"], prof["tag_color"]), _tag(origin, "neutral")],
        elements,
        icon_token=prof["icon"],
        icon_color=prof["icon_color"],
    )


def build_notify_card(
    title: str,
    summary: str,
    kpis: Optional[List[Tuple[str, str, bool]]] = None,
    bullets: Optional[List[str]] = None,
    link_label: str = "",
    link_url: str = "",
    origin: str = "反重力",
    trigger: str = "完成回执",
    kind: str = "auto",
) -> dict:
    now_str = datetime.datetime.now().strftime("%m-%d %H:%M")
    resolved_kind = infer_notify_kind(title, origin=origin, trigger=trigger, kind=kind)
    prof = CARD_PROFILES.get(resolved_kind, CARD_PROFILES["done"])
    elements: List[dict] = [_origin_banner(origin, trigger, now_str, icon_color=prof["icon_color"]), {"tag": "hr"}]
    if kpis:
        elements.append(_stat_strip(kpis))
        elements.append({"tag": "hr"})
    if summary:
        elements.append({"tag": "markdown", "content": summary, "text_size": "normal"})
    if bullets:
        elements.append({"tag": "markdown", "content": "\n".join(f"- {b}" for b in bullets), "text_size": "normal"})
    if link_url.startswith("http"):
        elements.append({"tag": "markdown", "content": f"<font color='red'>[{link_label or '查看详情 →'}]({link_url})</font>", "text_size": "normal"})
    return _card_shell(
        _format_card_title(title, prof),
        f"{origin} · {trigger}",
        [_tag(prof["tag"], prof["tag_color"]), _tag(origin, "neutral")],
        elements,
        icon_token=prof["icon"],
        icon_color=prof["icon_color"],
    )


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
    ap = argparse.ArgumentParser(description="发送飞书 Schema 2.0 极简纯白交互卡片")
    ap.add_argument("--input", default="", help="包含 events 数组的 JSON 文件")
    ap.add_argument("--config", default="", help="自定义 state/config.json 路径")
    ap.add_argument("--origin", default="bananapai-radar", help="来源说明（例：反重力 · Skill 制作 / 反重力 · 3h 自动巡检）")
    ap.add_argument("--trigger", default="主动推送", help="触发方式说明（例：每 3 小时自动巡检 / 任务待拍板）")
    ap.add_argument("--test", action="store_true", help="发送纯白极简 Schema 2.0 雷达样卡")
    ap.add_argument("--decision", default="", help="发送待决策卡片 JSON")
    ap.add_argument("--notify-json", default="", help="发送结构化通知卡片 JSON（含 title/summary/kpis/bullets/kind 等）")
    ap.add_argument("--notify-title", default="", help="发送进度通知标题")
    ap.add_argument("--notify-body", default="", help="发送进度通知正文")
    ap.add_argument("--kind", default="auto", help="通知类型（auto|radar|decision|video|article|audit|alert|sync|skill|done）")
    ap.add_argument("--kpis", default="", help="可选 KPI 条，JSON 数组或分号分隔如 '单测通过:37/37:true;耗时:12s'")
    ap.add_argument("--bullets", default="", help="可选要点列表，JSON 数组或 | 分隔")
    ap.add_argument("--link-label", default="", help="可选底部链接文案")
    ap.add_argument("--link-url", default="", help="可选底部链接 URL")
    ap.add_argument("--list-chats", action="store_true", help="列出自建应用机器人所在群聊")
    ap.add_argument("--dry-run", action="store_true", help="仅打印 JSON")
    ap.add_argument("--proxy", default="", help="可选代理")
    args = ap.parse_args()

    cfg_path = Path(args.config) if args.config else DEFAULT_CONFIG_PATH
    target = resolve_feishu_target(cfg_path)

    if args.list_chats:
        if target.get("mode") != "app" or not target.get("app_id") or not target.get("app_secret"):
            print("[ERROR] --list-chats 需要配置 mode='app'。")
            return 1
        print(json.dumps(list_bot_chats(target["app_id"], target["app_secret"], proxy=args.proxy), ensure_ascii=False, indent=2))
        return 0

    if args.decision:
        d = json.loads(Path(args.decision).read_text(encoding="utf-8-sig"))
        card = build_decision_card(
            d["title"],
            d["context"],
            d["options"],
            recommended=d.get("recommended", ""),
            origin=d.get("origin") or args.origin,
            trigger=d.get("trigger") or args.trigger,
        )
    elif args.notify_json:
        d = json.loads(Path(args.notify_json).read_text(encoding="utf-8-sig"))
        raw_kpis = [tuple(x) for x in (d.get("kpis") or [])]
        card = build_notify_card(
            d["title"],
            d.get("summary", ""),
            kpis=raw_kpis or None,
            bullets=d.get("bullets") or None,
            link_label=d.get("link_label", ""),
            link_url=d.get("link_url", ""),
            origin=d.get("origin") or args.origin,
            trigger=d.get("trigger") or args.trigger,
            kind=d.get("kind") or args.kind,
        )
    elif args.notify_title:
        parsed_kpis: List[Tuple[str, str, bool]] = []
        if args.kpis:
            if args.kpis.lstrip().startswith("["):
                parsed_kpis = [tuple(x) for x in json.loads(args.kpis)]
            else:
                for chunk in args.kpis.split(";"):
                    parts = [p.strip() for p in chunk.split(":")]
                    if len(parts) >= 2 and parts[0]:
                        parsed_kpis.append((parts[0], parts[1], len(parts) >= 3 and parts[2].lower() == "true"))
        parsed_bullets: List[str] = []
        if args.bullets:
            if args.bullets.lstrip().startswith("["):
                parsed_bullets = [str(x) for x in json.loads(args.bullets)]
            else:
                parsed_bullets = [b.strip() for b in args.bullets.split("|") if b.strip()]
        card = build_notify_card(
            args.notify_title,
            args.notify_body or "已完成当前阶段任务。",
            kpis=parsed_kpis or None,
            bullets=parsed_bullets or None,
            link_label=args.link_label,
            link_url=args.link_url,
            origin=args.origin,
            trigger=args.trigger,
            kind=args.kind,
        )
    elif args.test:
        events = [
            {
                "title": "马斯克改写 Robotaxi 规则！特斯拉 Cybercab 开启个人车主交付",
                "primary_url": "https://www.qbitai.com/",
                "leaders": [{"name_zh": "马斯克"}],
                "leader_action": True,
                "heat": {"hot_score": 92, "hook_tags": ["大佬发言/活动"], "participants": ["qbitai.com", "x.com"]},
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
        card = build_interactive_card(
            events,
            title="今日科技爆款简报",
            pool_count=165,
            source_count=17,
            origin="反重力 · bananapai-radar",
            trigger="每 3 小时自动巡检",
        )
    elif args.input:
        data = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
        events = data.get("new_events") or data.get("events") or []
        card = build_interactive_card(
            events[:6],
            pool_count=int(data.get("total_events") or 0),
            origin=args.origin,
            trigger=args.trigger,
        )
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
