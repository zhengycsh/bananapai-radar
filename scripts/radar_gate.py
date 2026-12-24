#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
radar_gate.py — v2.0 大众流量热度榜（AIHOT 事件半衰）× 三道硬闸双轴选题看板（零依赖）

两种模式：
1. 一键直出热点榜（无需手写 JSON）：
   python scripts/radar_gate.py --auto-from-signals raw_signals.json --outdir ./radar_out [--no-state]
2. 精修候选过闸模式（喂下游写作 Skill）：
   python scripts/radar_gate.py candidates.json --outdir ./radar_out [--no-state]

产出：
    - <outdir>/topics.jsonl       # 标准契约（同时含 hot_score 大众热度 与 gates_passed 三道硬闸）
    - <outdir>/radar_report.md    # 简洁 Markdown 汇报
    - <outdir>/radar_report.html  # 纯白底 #FFFFFF 交互早报（默认展开 Top 热度榜 + 多维排序筛选）
"""

import argparse
import datetime
import hashlib
import html
import json
import os
import re
import sys

BANNED_MARKETING = [
    "封神", "炸翻全网", "看呆", "连夜抄", "骂醒", "全网沸腾", "史诗级碾压",
    "一文读懂", "深度解析", "浅析", "赋能", "全面超越", "干货满满", "建议收藏",
]
BANNED_TITLE_JARGON = [
    "PR", "AGENTS.md", "/no-prose", "Harness", "CLI flags", "codec", "palettegen", "sidechain ducking",
]
ROUTE_LABEL = {
    "A": "新模型 / 工具评测",
    "B": "实操教程与工作流",
    "C": "行业事件深度解读",
    "D": "爆款案例与变现",
}
DEC_META = {
    "HOT_RUSH": ("🔥 蹭热必抢", "b-hot", 0),
    "APPROVED": ("✅ 硬核可开写", "b-green", 1),
    "WATCH": ("👀 观察待补闸", "b-amber", 2),
    "DROPPED": ("🗑 已淘汰", "b-red", 3),
}


def load_heat_cfg(path: str = "") -> dict:
    if not path:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(script_dir, "..", "assets", "heat_config.json")
    return json.load(open(path, encoding="utf-8"))


def norm_key(item: dict) -> str:
    url = (item.get("source_url") or "").strip().lower().rstrip("/")
    title = re.sub(r"\s+", "", (item.get("title_main") or item.get("product_full_name") or "").lower())
    raw = url if url else title
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def kw_match(text_lower: str, kw: str) -> bool:
    kw_l = kw.lower().strip()
    if not kw_l:
        return False
    if kw_l.isascii() and len(kw_l) <= 4 and kw_l.isalpha():
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw_l)}(?![a-z0-9])", text_lower))
    return kw_l in text_lower


def is_ai_topic(item: dict, cfg_heat: dict) -> tuple:
    txt = f"{item.get('title_main','')} {item.get('product_full_name','')} {item.get('source_url','')}".lower()
    for bad in cfg_heat.get("non_ai_exclude_patterns", []):
        if bad.lower() in txt:
            return False, f"非 AI 噪音（命中 {bad}）"
    if item.get("ai_verified") is True:
        return True, ""
    if any(kw_match(txt, kw) for kw in cfg_heat.get("ai_include_keywords", [])):
        return True, ""
    return False, "未命中 AI 相关主题词（AI 博主只收 AI 话题）"


def check_title(title: str, cover_text: str) -> list:
    issues = []
    for w in BANNED_MARKETING:
        if w in title:
            issues.append(f"标题含营销禁词「{w}」")
    for w in BANNED_TITLE_JARGON:
        if w.isascii() and w.isalpha():
            if re.search(rf"\b{re.escape(w)}\b", title):
                issues.append(f"标题含冷硬工程词「{w}」")
        elif w in title:
            issues.append(f"标题含冷硬工程词「{w}」")
    if cover_text:
        if len(cover_text) > 10:
            issues.append(f"封面大字超过 10 字（当前 {len(cover_text)} 字）")
        if cover_text.strip() and cover_text.strip() in title:
            issues.append("封面大字与标题重复说了同一句话")
    return issues


def infer_route(title: str, tags: list) -> str:
    t = title.lower()
    if any(w in t for w in ["tutorial", "tips", "prompts", "workflow", "guide", "教程", "工作流", "免费", "限免", "省钱"]):
        return "B"
    if any(w in t for w in ["lawsuit", "scandal", "license", "mitnc", "malicious", "infostealer", "leaves", "crisis", "blasts", "专访", "窃密", "安全", "泄露", "卸载", "拒绝", "refuses"]):
        return "C"
    if any(w in t for w in ["变现", "赚", "收入", "million views", "爆款案例"]):
        return "D"
    return "A"


def infer_mass_heat_for_manual(item: dict, cfg_heat: dict) -> dict:
    # Reuse provided heat block if already calculated from fetch_rss_signals.py
    if isinstance(item.get("heat"), dict) and "hot_score" in item["heat"]:
        return item["heat"]
    txt = f"{item.get('title_main','')} {item.get('product_full_name','')} {item.get('source_url','')}".lower()
    top_pts, top_label = 8, "垂直/新主体 (C)"
    for tier_key in ("S", "A", "B"):
        tier = (cfg_heat.get("ip_gravity_tiers") or {}).get(tier_key, {})
        for ent in tier.get("entities", []):
            if any(kw_match(txt, a) for a in ent.get("aliases", [])):
                if int(tier.get("score", 5)) > top_pts:
                    top_pts = int(tier.get("score", 5))
                    top_label = f"{ent['label']} ({tier_key})"
    tags, hook_pts = [], 0
    for rule in cfg_heat.get("mass_hook_rules", []):
        if any(p.lower() in txt for p in rule.get("patterns", [])):
            tags.append(rule["tag"])
            hook_pts = max(hook_pts, int(rule.get("points", 0)))
    if len(tags) >= 2:
        hook_pts = min(25, hook_pts + 5)
    if not tags:
        tags, hook_pts = ["资讯动态"], 6
    age_h = float(item.get("age_hours", 24))
    decay = 0.5 ** (min(age_h, 72.0) / 24.0)
    res_pts = int(round(min(25.0, decay * 14.0 + (6.0 if item.get("low_follower_viral") else 0.0) + (5.0 if item.get("is_head_to_head") else 0.0))))
    access_pts = 18 if item.get("visual_gif_count", 0) >= 2 or any(k in txt for k in ["免费", "限免", "省钱", "实测", "发布", "flash"]) else 13
    niche_cfg = cfg_heat.get("too_niche_penalty") or {}
    if any(p.lower() in txt for p in niche_cfg.get("patterns", [])):
        access_pts = max(2, access_pts - int(niche_cfg.get("points", 10)))
    total = max(0, min(100, top_pts + hook_pts + res_pts + access_pts))
    return {
        "hot_score": total,
        "ip_pts": top_pts,
        "ip_label": top_label,
        "hook_pts": hook_pts,
        "hook_tags": tags,
        "resonance_pts": res_pts,
        "access_pts": access_pts,
        "participant_count": int(item.get("participant_count", 1)),
        "participants": item.get("participants", []),
        "freshest_hours": round(age_h, 1),
        "max_hn_points": int(item.get("max_hn_points", 0)),
        "max_hn_comments": int(item.get("max_hn_comments", 0)),
        "max_gh_stars": int(item.get("max_gh_stars", 0)),
    }


def events_to_candidates(raw_signals: dict) -> list:
    events = raw_signals.get("events") or []
    cands = []
    for ev in events:
        heat = ev.get("heat") or {}
        srcs = ev.get("all_sources") or []
        title = (ev.get("title") or "").strip()
        url = (ev.get("primary_url") or "").strip()
        age_h = float(heat.get("freshest_hours", 24))
        has_hn = any(s.get("source") == "Hacker News" and int(s.get("points") or 0) >= 20 for s in srcs)
        has_gh = any("GitHub" in (s.get("source") or "") and int(s.get("stars") or 0) >= 100 for s in srcs)
        has_official = any(s.get("track") == "overseas_official" for s in srcs)
        has_en_bridge = any(s.get("track") == "domestic_en_bridge" for s in srcs)
        has_multi_src = int(heat.get("participant_count", 1)) >= 2

        traffic_ok = has_hn or has_gh or has_official or has_multi_src or has_en_bridge
        traffic_ev = (
            f"覆盖 {heat.get('participant_count', 1)} 个独立信源"
            + (f"（最高 HN {heat['max_hn_points']} 赞/{heat['max_hn_comments']} 评）" if heat.get("max_hn_points") else "")
            + (f"（GitHub 新锐 {heat['max_gh_stars']}★）" if heat.get("max_gh_stars") else "")
        )
        t_low = title.lower() + " " + " ".join((s.get("title") or "").lower() for s in srcs)
        bench_ok = any(k in t_low for k in ["4.5x", "40%", "1/12", "1/8", "token/s", "benchmark", "artificial analysis", "实测", "评分", "cost", "pricing", "prices", "4k malicious", "1m", "flash", "免费"])
        bench_ev = "标题/原文含可核验数字或对比口径（开写前开页截图对账）" if bench_ok else "暂未从摘要检测到量化评测表，待开页核实"
        visual_ev = "线索可得、二进制待核（自动扫榜未下载视频二进制）"

        ents = ev.get("entities") or []
        prod_name = ents[0]["label"] if ents else title[:24]
        hook_tags = heat.get("hook_tags") or []
        route = infer_route(title, hook_tags)
        src_summary = " / ".join(dict.fromkeys(s.get("source", "") for s in srcs))

        cands.append({
            "title_main": title,
            "title_alt": (ev.get("alt_titles") or [""])[0],
            "cover_text": "",
            "product_full_name": prod_name,
            "route": route,
            "source_url": url,
            "source_list": srcs,
            "source_summary": src_summary,
            "track": "overseas_official" if has_official else ("overseas_media" if ev.get("has_overseas_primary") else "domestic_clue_only"),
            "age_hours": age_h,
            "is_head_to_head": any(k in t_low for k in ["vs", "对比", "横评", "flash", "models", "实测"]),
            "low_follower_viral": has_gh or (has_hn and int(heat.get("max_hn_points", 0)) >= 200),
            "visual_gif_count": 0,
            "ai_verified": True,
            "auto_mode": True,
            "heat": heat,
            "gates": {
                "traffic": {"ok": traffic_ok, "evidence": traffic_ev},
                "visual": {"ok": False, "evidence": visual_ev},
                "benchmark": {"ok": bench_ok, "evidence": bench_ev},
            },
            "own_judgment": f"待人工补 1 句核心判断（当前自动扫榜：{hook_tags[0] if hook_tags else '热点'} · {src_summary}）",
            "angles": {
                "gzh": "先补 X/官方原帖互动截图 → 按四段式标题讲普通人利害/省钱点",
                "bilibili": "优先核验官方演示视频，开篇 3 秒抛核心反差数字",
                "xhs": "提炼 1 张大白话结论图 + 3 句话普通人怎么用/避坑",
            },
        })
    return cands


def score_candidate(item: dict, cfg_heat: dict) -> dict:
    ai_ok, ai_reason = is_ai_topic(item, cfg_heat)
    heat = infer_mass_heat_for_manual(item, cfg_heat)
    hot_score = int(heat.get("hot_score", 0))

    gates = item.get("gates") or {}
    g_traffic = bool((gates.get("traffic") or {}).get("ok"))
    g_visual = bool((gates.get("visual") or {}).get("ok"))
    g_bench = bool((gates.get("benchmark") or {}).get("ok"))
    gates_passed = sum([g_traffic, g_visual, g_bench])

    age_h = float(item.get("age_hours", 99))
    fresh_pts = 20 if age_h <= 24 else (14 if age_h <= 48 else (8 if age_h <= 72 else 0))
    gifs = int(item.get("visual_gif_count", 0))
    vis_pts = 15 if gifs >= 5 else (9 if gifs >= 2 else (4 if gifs >= 1 else 0))
    evidence_score = min(100, gates_passed * 15 + fresh_pts + vis_pts + (10 if item.get("is_head_to_head") else 0) + (10 if item.get("low_follower_viral") else 0))

    judgment = (item.get("own_judgment") or "").strip()
    is_placeholder_j = judgment.startswith("待人工补 1 句核心判断")
    title_main = (item.get("title_main") or "").strip()
    cover_text = (item.get("cover_text") or "").strip()
    title_issues = check_title(title_main, cover_text)

    reasons = []
    if not ai_ok:
        reasons.append(ai_reason)
    if age_h > 72:
        reasons.append(f"超过 72h 时间窗（{age_h:.0f}h）")
    if gates_passed < 2:
        reasons.append(f"三道硬闸过 {gates_passed}/3（补齐证据可升级长文）")
    if not judgment or is_placeholder_j:
        reasons.append("开写前需补 1 句「我自己的可证伪判断」")
    if title_issues:
        reasons.append("标题预检需修订：" + "；".join(title_issues))

    if not ai_ok or (age_h > 72 and gates_passed < 2):
        decision = "DROPPED"
    elif hot_score >= 68 and gates_passed >= 1 and age_h <= 72:
        decision = "HOT_RUSH"
    elif gates_passed >= 2 and judgment and not is_placeholder_j and age_h <= 72:
        decision = "APPROVED"
    elif gates_passed == 0 and hot_score < 45:
        decision = "DROPPED"
    else:
        decision = "WATCH"

    return {
        "id": norm_key(item),
        "decision": decision,
        "hot_score": hot_score,
        "score": evidence_score,
        "heat": heat,
        "gates_passed": gates_passed,
        "route": item.get("route", "A"),
        "title_main": title_main,
        "title_alt": (item.get("title_alt") or "").strip(),
        "cover_text": cover_text,
        "product_full_name": (item.get("product_full_name") or "").strip(),
        "source_url": (item.get("source_url") or "").strip(),
        "source_summary": (item.get("source_summary") or item.get("track") or "").strip(),
        "source_list": item.get("source_list") or [],
        "track": item.get("track", "overseas_official"),
        "age_hours": age_h,
        "visual_gif_count": gifs,
        "own_judgment": judgment,
        "title_issues": title_issues,
        "reasons": reasons,
        "angles": item.get("angles") or {},
        "gates": gates,
    }


def render_md(records: list, skipped_dups: int, meta: dict, extras: dict, per_ip_cap: int = 2) -> str:
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    cnt = {k: sum(1 for r in records if r["decision"] == k) for k in ("HOT_RUSH", "APPROVED", "WATCH", "DROPPED")}
    deals = extras.get("deals") or []
    viral_x = extras.get("viral_x") or []
    lines = [
        f"# AI 博主三柱爆款选题早报 v3.0（{now}）",
        "",
        f"- 蹭热必抢 (`HOT_RUSH`): **{cnt['HOT_RUSH']}** ｜ 可开写 (`APPROVED`): **{cnt['APPROVED']}** ｜ 观察 (`WATCH`): **{cnt['WATCH']}** ｜ 淘汰 (`DROPPED`): **{cnt['DROPPED']}** ｜ 限免福利: **{len(deals)}** ｜ X爆火/言论: **{len(viral_x)}** ｜ 去重跳过: **{skipped_dups}**",
    ]
    if meta.get("filter_note"):
        lines.append(f"- AI 纯度过滤：{meta['filter_note']}")
    lines.append("")
    lines.append(f"## 🔥 柱 1：今日大众流量热度 Top 12（同 IP 最多 {per_ip_cap} 坑防霸屏）")
    lines.append("")
    top = pick_diverse_top(records, limit=12, per_ip_cap=per_ip_cap)
    for i, r in enumerate(top, 1):
        h = r["heat"]
        tags = " / ".join(h.get("hook_tags") or [])
        lines.append(f"{i}. **[热度 {r['hot_score']}｜三闸 {r['gates_passed']}/3]** {r['title_main']}")
        lines.append(f"   - 构成：IP盘 `{h['ip_pts']}`({h.get('ip_label','')}) + 钩子 `{h['hook_pts']}`({tags}) + 共鸣 `{h['resonance_pts']}`({h.get('participant_count',1)}源) + 易懂 `{h['access_pts']}` ｜ {r['age_hours']}h 前")
        lines.append(f"   - 一手：{r['source_url']}")
    if deals:
        lines.append("")
        lines.append("## 🎁 柱 2：大模型福利 / 限免 / 白嫖雷达")
        lines.append("")
        for d in sorted(deals, key=lambda x: -int(x.get("hot_score", 0))):
            lines.append(f"- **[热度 {d.get('hot_score',0)}｜截止 {d.get('deadline','待核')}]** {d.get('title','')} — {d.get('perk','')}（{d.get('eligibility','')}）" + (f" · {d['url']}" if d.get("url") else ""))
    if viral_x:
        lines.append("")
        lines.append("## ⚡ 柱 3：X / 外网爆火 AI 人物 · 病毒视频 · 言论争议")
        lines.append("")
        for v in sorted(viral_x, key=lambda x: -int(x.get("hot_score", 0))):
            lines.append(f"- **[热度 {v.get('hot_score',0)}｜{v.get('kind','')}]** {v.get('title','')}（{v.get('metric','')}）— {v.get('quote_or_hook','')}" + (f" · {v['url']}" if v.get("url") else ""))
    return "\n".join(lines) + "\n"


def pick_diverse_top(records: list, limit: int = 12, per_ip_cap: int = 2) -> list:
    pool = sorted([r for r in records if r["decision"] != "DROPPED"], key=lambda x: (-x["hot_score"], -x["heat"].get("participant_count", 1), x["age_hours"]))
    if per_ip_cap <= 0:
        return pool[:limit]
    picked, counts = [], {}
    for r in pool:
        ip_lbl = r["heat"].get("ip_label", "other")
        c = counts.get(ip_lbl, 0)
        if c >= per_ip_cap:
            continue
        picked.append(r)
        counts[ip_lbl] = c + 1
        if len(picked) >= limit:
            break
    return picked


def render_html(records: list, skipped_dups: int, meta: dict, evergreen_gh: list, extras: dict, per_ip_cap: int = 2) -> str:
    e = lambda s: html.escape(str(s), quote=True)
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    cnt = {k: sum(1 for r in records if r["decision"] == k) for k in ("HOT_RUSH", "APPROVED", "WATCH", "DROPPED")}
    deals = sorted(extras.get("deals") or [], key=lambda x: -int(x.get("hot_score", 0)))
    viral_x = sorted(extras.get("viral_x") or [], key=lambda x: -int(x.get("hot_score", 0)))

    # Top 12 Leaderboard (diverse IP cap!)
    top_rows = []
    lb_items = pick_diverse_top(records, limit=12, per_ip_cap=per_ip_cap)
    for idx, r in enumerate(lb_items, 1):
        h = r["heat"]
        rank_cls = "rk-top" if idx <= 3 else "rk-norm"
        hook_badges = "".join(f'<span class="htag">{e(t)}</span>' for t in (h.get("hook_tags") or [])[:2])
        p_cnt = h.get("participant_count", 1)
        src_hint = f'{p_cnt} 独立信源' + (f' · HN {h["max_hn_points"]}赞' if h.get("max_hn_points") else '') + (f' · GH {h["max_gh_stars"]}★' if h.get("max_gh_stars") else '')
        top_rows.append(f'''
        <a class="lb-row" href="#card-{e(r["id"])}">
          <span class="rk {rank_cls}">#{idx}</span>
          <div class="lb-main">
            <div class="lb-title">{e(r["title_main"])}</div>
            <div class="lb-meta">{hook_badges}<span class="lbm-txt">{e(h.get("ip_label",""))} · {e(src_hint)} · {r["age_hours"]}h 前</span></div>
          </div>
          <div class="lb-bar-wrap" title="IP {h['ip_pts']}/30 · 钩子 {h['hook_pts']}/25 · 共鸣 {h['resonance_pts']}/25 · 易懂 {h['access_pts']}/20">
            <div class="lb-bar"><i class="seg-ip" style="width:{h['ip_pts']}%"></i><i class="seg-hk" style="width:{h['hook_pts']}%"></i><i class="seg-rs" style="width:{h['resonance_pts']}%"></i><i class="seg-ac" style="width:{h['access_pts']}%"></i></div>
            <span class="lb-nums">🔥 {r["hot_score"]} <small>三闸 {r["gates_passed"]}/3</small></span>
          </div>
        </a>''')

    # Pillar 2: Deals / Freebies
    deals_html = ""
    if deals:
        dcards = []
        for d in deals:
            lnk = f'<a class="src-link" href="{e(d["url"])}" target="_blank" rel="noopener noreferrer">查看活动/来源 ↗</a>' if d.get("url") else '<span class="meta">客户端/控制台实时核验</span>'
            dcards.append(f'''
            <div class="p-card p-deal">
              <div class="p-top">
                <span class="badge b-deal">{e(d.get("hook_tag","限时福利"))}</span>
                <span class="hot-pill">🔥 {int(d.get("hot_score",0))}</span>
                <span class="ddl">截止：{e(d.get("deadline","以官方实时页为准"))}</span>
              </div>
              <h4>{e(d.get("title",""))}</h4>
              <p class="p-desc"><b>福利内容：</b>{e(d.get("perk",""))}</p>
              <div class="p-foot"><span>门槛：{e(d.get("eligibility",""))} · 来源：{e(d.get("source",""))}</span>{lnk}</div>
            </div>''')
        deals_html = f'''
  <section class="pillar-box pillar-deals">
    <div class="lb-head">
      <h2>🎁 柱 2：大模型福利 / 限免 / 白嫖雷达（{len(deals)} 条）</h2>
      <span class="sub" style="margin:0">活动时效变动快，发稿前务必打开官方控制台复核实时价格与截止时间</span>
    </div>
    <div class="p-grid">{"".join(dcards)}</div>
  </section>'''

    # Pillar 3: Viral X Videos / People / Spicy Quotes
    viral_html = ""
    if viral_x:
        vcards = []
        for v in viral_x:
            lnk = f'<a class="src-link" href="{e(v["url"])}" target="_blank" rel="noopener noreferrer">查看报道/出处 ↗</a>' if v.get("url") else '<span class="meta">待核原帖链接</span>'
            vcards.append(f'''
            <div class="p-card p-viral">
              <div class="p-top">
                <span class="badge b-viral">{e(v.get("kind","X爆火"))}</span>
                <span class="hot-pill">🔥 {int(v.get("hot_score",0))}</span>
                <span class="metric-pill">{e(v.get("metric",""))}</span>
              </div>
              <h4>{e(v.get("title",""))}</h4>
              <div class="quote-box">{e(v.get("quote_or_hook",""))}</div>
              <div class="p-foot"><span>主体：{e(v.get("person_or_handle",""))} · 来源：{e(v.get("source",""))}</span>{lnk}</div>
            </div>''')
        viral_html = f'''
  <section class="pillar-box pillar-viral">
    <div class="lb-head">
      <h2>⚡ 柱 3：X / 外网爆火 AI 人物 · 病毒视频 · 言论争议（{len(viral_x)} 条）</h2>
      <span class="sub" style="margin:0">高播放量与大佬交火是天然情绪爆点，配原帖截图与实测验证最强</span>
    </div>
    <div class="p-grid">{"".join(vcards)}</div>
  </section>'''

    cards = []
    for r in sorted(records, key=lambda x: (-x["hot_score"], DEC_META[x["decision"]][2], x["age_hours"])):
        dec = r["decision"]
        dec_txt, dec_cls, _ = DEC_META[dec]
        h = r["heat"]
        gate_pills = "".join(
            f'<span class="gp {"gp-ok" if (r["gates"].get(gk) or {}).get("ok") else "gp-no"}" title="{e((r["gates"].get(gk) or {}).get("evidence",""))}">{lbl} {"✓" if (r["gates"].get(gk) or {}).get("ok") else "✗"}</span>'
            for gk, lbl in [("traffic", "流量闸"), ("visual", "画面闸"), ("benchmark", "口径闸")]
        )
        hook_pills = "".join(f'<span class="htag">{e(t)}</span>' for t in (h.get("hook_tags") or []))
        warn_html = f'<div class="warn-box">⚠ {"；".join(e(x) for x in r["reasons"])}</div>' if r["reasons"] else ""
        src_links = ""
        if r.get("source_list") and len(r["source_list"]) > 1:
            items_html = "".join(
                f'<a href="{e(s.get("url",""))}" target="_blank" rel="noopener noreferrer">{e(s.get("source",""))}</a>'
                for s in r["source_list"][:5]
            )
            src_links = f'<div class="multi-src"><b>聚合信源（{h.get("participant_count",1)} 独立域）：</b>{items_html}</div>'
        ang = r.get("angles") or {}
        cards.append(f'''
        <article class="card" id="card-{e(r["id"])}" data-dec="{dec}" data-hot="{r["hot_score"]}" data-gate="{r["score"]}" data-age="{r["age_hours"]}">
          <div class="c-top">
            <span class="badge {dec_cls}">{dec_txt}</span>
            <span class="hot-pill">🔥 热度 {r["hot_score"]}</span>
            <span class="score">证据 {r["score"]}</span>
            <span class="meta">赛道 {e(r["route"])} · {e(ROUTE_LABEL.get(r["route"],""))} · {r["age_hours"]}h 前 · {e(r.get("source_summary",""))}</span>
            <a class="src-link" href="{e(r["source_url"])}" target="_blank" rel="noopener noreferrer">一手原帖 ↗</a>
          </div>
          <h3>{e(r["title_main"] or r["product_full_name"])}</h3>
          <div class="heat-break">
            {hook_pills}
            <span><b>IP盘</b> {h["ip_pts"]}/30（{e(h.get("ip_label",""))}）</span>
            <span><b>钩子</b> {h["hook_pts"]}/25</span>
            <span><b>AIHOT共鸣</b> {h["resonance_pts"]}/25（{h.get("participant_count",1)}源）</span>
            <span><b>易懂度</b> {h["access_pts"]}/20</span>
          </div>
          <div class="gate-row">{gate_pills}</div>
          <div class="judge"><b>核心判断：</b>{e(r["own_judgment"] or "（空 — 补齐 1 句可证伪判断）")}</div>
          {src_links}
          <div class="ang-grid">
            <div><b>公众号</b><span>{e(ang.get("gzh","—"))}</span></div>
            <div><b>B站</b><span>{e(ang.get("bilibili","—"))}</span></div>
            <div><b>小红书</b><span>{e(ang.get("xhs","—"))}</span></div>
          </div>
          {warn_html}
        </article>''')

    ever_html = ""
    if evergreen_gh:
        li = "".join(
            f'<a class="ev-item" href="{e(g.get("url",""))}" target="_blank" rel="noopener noreferrer"><b>{e(g.get("title",""))}</b><span>★ {int(g.get("stars") or 0):,}</span></a>'
            for g in evergreen_gh
        )
        ever_html = f'<section class="ever-box"><h2>常青开源工具更新（不占今日新热点榜）</h2><div class="ev-list">{li}</div></section>'

    filter_note = e(meta.get("filter_note") or "仅保留 AI 相关线索 · AIHOT 事件去重 + 24h 半衰期 × 大众流量盘")

    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI 博主三柱爆款选题早报 v3.0 · {e(now)}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#FFFFFF;color:#0F172A;font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6;font-size:14px}}
.wrap{{max-width:1160px;margin:0 auto;padding:26px 20px 60px}}
header{{border-bottom:1px solid #E2E8F0;padding-bottom:16px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:flex-end;gap:14px;flex-wrap:wrap}}
h1{{font-size:24px;font-weight:800;letter-spacing:-.02em}}
.sub{{font-size:12.5px;color:#64748B;margin-top:4px}}
.kpis{{display:grid;grid-template-columns:repeat(6,1fr);gap:10px;margin-bottom:18px}}
.kpi{{background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:11px 13px}}
.kpi b{{font-size:22px;display:block;line-height:1.15}}
.kpi span{{font-size:11.5px;color:#64748B}}
.lb-box,.pillar-box{{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:16px;padding:16px 18px;margin-bottom:20px;box-shadow:0 3px 14px rgba(15,23,42,.04)}}
.pillar-deals{{border-top:3px solid #D97706}}
.pillar-viral{{border-top:3px solid #7C3AED}}
.p-grid{{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;margin-top:8px}}
.p-card{{background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px;padding:13px 14px;display:flex;flex-direction:column;gap:6px}}
.p-deal{{background:#FFFBEB44;border-color:#FDE68A}}
.p-viral{{background:#F5F3FF55;border-color:#DDD6FE}}
.p-top{{display:flex;align-items:center;gap:7px;flex-wrap:wrap}}
.p-card h4{{font-size:14.5px;font-weight:760;line-height:1.4}}
.p-desc{{font-size:12.5px;color:#334155}}
.quote-box{{background:#FFFFFF;border-left:3px solid #7C3AED;padding:7px 10px;border-radius:0 8px 8px 0;font-size:12.5px;color:#334155}}
.p-foot{{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px;color:#64748B;margin-top:auto;padding-top:4px}}
.b-deal{{background:#FEF3C7;color:#B45309;border:1px solid #FCD34D}}
.b-viral{{background:#EDE9FE;color:#6D28D9;border:1px solid #C4B5FD}}
.ddl{{font-size:11.5px;font-weight:700;color:#B45309;background:#FEF3C7;padding:2px 8px;border-radius:6px;margin-left:auto}}
.metric-pill{{font-size:11.5px;font-weight:700;color:#6D28D9;background:#EDE9FE;padding:2px 8px;border-radius:6px;margin-left:auto}}
.lb-head{{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px}}
.lb-head h2{{font-size:16px;font-weight:800}}
.legend{{display:flex;gap:10px;flex-wrap:wrap;font-size:11.5px;color:#64748B}}
.legend i{{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;vertical-align:middle}}
.lb-row{{display:flex;align-items:center;gap:12px;padding:9px 8px;border-top:1px solid #F1F5F9;text-decoration:none;color:inherit;border-radius:8px}}
.lb-row:hover{{background:#F8FAFC}}
.rk{{width:34px;height:28px;border-radius:8px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:12.5px;flex-shrink:0;font-family:ui-monospace,monospace}}
.rk-top{{background:#FEF2F2;color:#DC2626;border:1px solid #FECACA}}
.rk-norm{{background:#F1F5F9;color:#475569}}
.lb-main{{min-width:0;flex:1}}
.lb-title{{font-weight:700;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.lb-meta{{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-top:2px}}
.lbm-txt{{font-size:11.5px;color:#64748B}}
.htag{{font-size:10.5px;font-weight:700;background:#EEF2FF;color:#4338CA;border:1px solid #C7D2FE;border-radius:5px;padding:1px 6px}}
.lb-bar-wrap{{width:190px;flex-shrink:0;text-align:right}}
.lb-bar{{height:7px;background:#F1F5F9;border-radius:99px;overflow:hidden;display:flex;margin-bottom:3px}}
.lb-bar i{{display:block;height:100%}}
.seg-ip{{background:#DC2626}}.seg-hk{{background:#F59E0B}}.seg-rs{{background:#4F46E5}}.seg-ac{{background:#10B981}}
.lb-nums{{font-size:12px;font-weight:800;color:#DC2626;font-family:ui-monospace,monospace}}
.lb-nums small{{font-weight:600;color:#64748B;margin-left:5px}}
.toolbar{{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:14px}}
.filters,.sorts{{display:flex;gap:7px;flex-wrap:wrap}}
.fbtn,.sbtn{{background:#FFFFFF;border:1px solid #CBD5E1;color:#334155;border-radius:99px;padding:6px 12px;font-size:12px;font-weight:650;cursor:pointer}}
.fbtn.on,.sbtn.on{{background:#4F46E5;border-color:#4F46E5;color:#FFFFFF}}
.list{{display:grid;gap:14px}}
.card{{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:14px;padding:17px 19px;box-shadow:0 2px 10px rgba(15,23,42,.03)}}
.c-top{{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-bottom:7px}}
.badge{{font-size:11.5px;font-weight:700;padding:2px 9px;border-radius:99px}}
.b-hot{{background:#FEF2F2;color:#DC2626;border:1px solid #FECACA}}
.b-green{{background:#ECFDF5;color:#047857;border:1px solid #A7F3D0}}
.b-amber{{background:#FFFBEB;color:#B45309;border:1px solid #FDE68A}}
.b-red{{background:#F8FAFC;color:#64748B;border:1px solid #CBD5E1}}
.hot-pill{{font-family:ui-monospace,monospace;font-weight:800;font-size:12.5px;color:#DC2626;background:#FEF2F2;padding:2px 8px;border-radius:6px}}
.score{{font-family:ui-monospace,monospace;font-weight:700;font-size:12px;color:#4F46E5;background:#EEF2FF;padding:2px 8px;border-radius:6px}}
.meta{{font-size:12px;color:#64748B}}
.src-link{{margin-left:auto;font-size:12px;font-weight:700;color:#4F46E5;text-decoration:none}}
h3{{font-size:16.5px;font-weight:780;margin-bottom:7px}}
.heat-break{{display:flex;gap:10px;flex-wrap:wrap;align-items:center;font-size:12px;color:#475569;margin-bottom:8px;background:#F8FAFC;padding:6px 10px;border-radius:8px;border:1px solid #F1F5F9}}
.heat-break b{{color:#0F172A}}
.gate-row{{display:flex;gap:7px;flex-wrap:wrap;margin-bottom:8px}}
.gp{{font-size:11.5px;font-weight:650;padding:3px 9px;border-radius:6px;border:1px solid transparent}}
.gp-ok{{background:#ECFDF5;color:#047857;border-color:#A7F3D0}}
.gp-no{{background:#F8FAFC;color:#94A3B8;border-color:#E2E8F0}}
.judge{{background:#F8FAFC;border-left:3px solid #4F46E5;padding:8px 11px;border-radius:0 8px 8px 0;font-size:12.5px;margin-bottom:8px}}
.multi-src{{font-size:12px;color:#475569;margin-bottom:8px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}}
.multi-src a{{color:#4F46E5;background:#EEF2FF;padding:1px 7px;border-radius:5px;text-decoration:none;font-weight:600}}
.ang-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}}
.ang-grid div{{background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;padding:7px 9px;font-size:12px}}
.ang-grid b{{display:block;color:#334155;margin-bottom:2px}}
.ang-grid span{{color:#64748B}}
.warn-box{{margin-top:9px;background:#FFFBEB;border:1px solid #FDE68A;color:#92400E;padding:7px 10px;border-radius:8px;font-size:12px}}
.ever-box{{margin-top:24px;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:14px;padding:14px 16px}}
.ever-box h2{{font-size:14px;margin-bottom:8px;color:#334155}}
.ev-list{{display:grid;gap:6px}}
.ev-item{{display:flex;justify-content:space-between;gap:12px;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:8px;padding:7px 11px;text-decoration:none;color:#0F172A;font-size:12.5px}}
.ev-item span{{color:#4F46E5;font-weight:700;font-family:ui-monospace,monospace;flex-shrink:0}}
@media(max-width:760px){{.kpis{{grid-template-columns:repeat(2,1fr)}}.p-grid{{grid-template-columns:1fr}}.ang-grid{{grid-template-columns:1fr}}.lb-row{{flex-wrap:wrap}}.lb-bar-wrap{{width:100%;text-align:left}}.lb-title{{white-space:normal}}.src-link{{margin-left:0}}.ddl,.metric-pill{{margin-left:0}}}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>AI 博主三柱爆款选题早报 v3.0</h1>
      <div class="sub">生成时间：{e(now)} · {filter_note} · 同 IP 榜上限 {per_ip_cap} 坑</div>
    </div>
  </header>
  <div class="kpis">
    <div class="kpi"><b style="color:#DC2626">{cnt["HOT_RUSH"]}</b><span>🔥 蹭热必抢</span></div>
    <div class="kpi"><b style="color:#D97706">{len(deals)}</b><span>🎁 限免/福利</span></div>
    <div class="kpi"><b style="color:#7C3AED">{len(viral_x)}</b><span>⚡ X 爆火/言论</span></div>
    <div class="kpi"><b style="color:#059669">{cnt["APPROVED"]}</b><span>✅ 硬核可开写</span></div>
    <div class="kpi"><b style="color:#64748B">{cnt["DROPPED"]}</b><span>🗑 淘汰/超期</span></div>
    <div class="kpi"><b style="color:#4F46E5">{skipped_dups}</b><span>去重跳过</span></div>
  </div>
  <section class="lb-box">
    <div class="lb-head">
      <h2>🔥 柱 1：今日 AI 大模型/工具热度 Top {len(lb_items)}（AIHOT 独立信源 + 24h 半衰）</h2>
      <div class="legend">
        <span><i style="background:#DC2626"></i>IP流量盘(30)</span>
        <span><i style="background:#F59E0B"></i>利益/争议钩子(25)</span>
        <span><i style="background:#4F46E5"></i>AIHOT跨源共鸣(25)</span>
        <span><i style="background:#10B981"></i>破圈易懂(20)</span>
      </div>
    </div>
    {"".join(top_rows) or "<p style='color:#64748B'>暂无达标 AI 热点</p>"}
  </section>
  {deals_html}
  {viral_html}
  <div class="toolbar">
    <div class="filters">
      <button class="fbtn on" data-f="ALL">全部 {len(records)}</button>
      <button class="fbtn" data-f="HOT_RUSH">🔥 蹭热必抢 ({cnt["HOT_RUSH"]})</button>
      <button class="fbtn" data-f="APPROVED">✅ 可开写 ({cnt["APPROVED"]})</button>
      <button class="fbtn" data-f="WATCH">👀 观察 ({cnt["WATCH"]})</button>
      <button class="fbtn" data-f="DROPPED">🗑 淘汰 ({cnt["DROPPED"]})</button>
    </div>
    <div class="sorts">
      <button class="sbtn on" data-s="hot">按大众热度排</button>
      <button class="sbtn" data-s="gate">按证据闸排</button>
      <button class="sbtn" data-s="age">按最新排</button>
    </div>
  </div>
  <div class="list" id="cardList">{"".join(cards)}</div>
  {ever_html}
</div>
<script>
const list = document.getElementById('cardList');
const cards = () => [...list.querySelectorAll('.card')];
document.querySelectorAll('.fbtn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.fbtn').forEach(b => b.classList.remove('on'));
    btn.classList.add('on');
    const f = btn.dataset.f;
    cards().forEach(c => {{ c.style.display = (f === 'ALL' || c.dataset.dec === f) ? '' : 'none'; }});
  }});
}});
document.querySelectorAll('.sbtn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.sbtn').forEach(b => b.classList.remove('on'));
    btn.classList.add('on');
    const s = btn.dataset.s;
    const sorted = cards().sort((a, b) => {{
      if (s === 'hot') return Number(b.dataset.hot) - Number(a.dataset.hot);
      if (s === 'gate') return Number(b.dataset.gate) - Number(a.dataset.gate);
      return Number(a.dataset.age) - Number(b.dataset.age);
    }});
    sorted.forEach(el => list.appendChild(el));
  }});
}});
</script>
</body>
</html>'''


def main() -> None:
    ap = argparse.ArgumentParser(description="v2.0 AIHOT 大众热度榜 × 三道硬闸双轴选题筛选器")
    ap.add_argument("input", nargs="?", default="", help="candidates.json 路径（使用 --auto-from-signals 时可省略）")
    ap.add_argument("--auto-from-signals", default="", help="直接从 fetch_rss_signals.py 输出的 raw_signals.json 一键生成热度榜早报")
    ap.add_argument("--extras", default="", help="可选 extras.json（含 deals 福利限免 与 viral_x X爆火人物/视频/言论）")
    ap.add_argument("--per-ip-cap", type=int, default=2, help="Top 12 总榜同一 IP 最多占坑数（默认 2，0 不限）")
    ap.add_argument("--heat-config", default="", help="自定义 heat_config.json 路径")
    ap.add_argument("--outdir", default="./radar_out", help="输出目录")
    ap.add_argument("--state", default="", help="增量去重游标 state.json")
    ap.add_argument("--no-state", action="store_true", help="不读写增量去重游标")
    args = ap.parse_args()

    cfg_heat = load_heat_cfg(args.heat_config)
    extras = json.load(open(args.extras, encoding="utf-8")) if (args.extras and os.path.isfile(args.extras)) else {}
    meta, evergreen_gh = {}, []

    if args.auto_from_signals:
        if not os.path.isfile(args.auto_from_signals):
            print(f"ERROR: 找不到信号文件 {args.auto_from_signals}")
            sys.exit(1)
        sig = json.load(open(args.auto_from_signals, encoding="utf-8"))
        raw_items = events_to_candidates(sig)
        c = sig.get("counts") or {}
        meta["filter_note"] = f"已自动滤除非 AI 噪音：HN 滤除 {c.get('hn_filtered_non_ai',0)} 条 / RSS 滤除 {c.get('rss_filtered_non_ai',0)} 条 → 聚合 {c.get('events_clustered', len(raw_items))} 个独立 AI 事件"
        evergreen_gh = sig.get("github_evergreen") or []
    elif args.input and os.path.isfile(args.input):
        loaded = json.load(open(args.input, encoding="utf-8"))
        raw_items = loaded.get("candidates", []) if isinstance(loaded, dict) else loaded
    else:
        print("ERROR: 请提供 candidates.json 或使用 --auto-from-signals raw_signals.json")
        sys.exit(1)

    os.makedirs(args.outdir, exist_ok=True)
    state_path = args.state or os.path.join(args.outdir, "state.json")
    seen = set()
    if not args.no_state and os.path.isfile(state_path):
        try:
            seen = set(json.load(open(state_path, encoding="utf-8")).get("seen_ids", []))
        except Exception:
            seen = set()

    records, skipped_dups = [], 0
    new_seen = set(seen)
    for item in raw_items:
        rec = score_candidate(item, cfg_heat)
        if not args.no_state and rec["id"] in seen:
            skipped_dups += 1
            continue
        new_seen.add(rec["id"])
        records.append(rec)

    records.sort(key=lambda r: (-r["hot_score"], DEC_META[r["decision"]][2], r["age_hours"]))

    jsonl_path = os.path.join(args.outdir, "topics.jsonl")
    md_path = os.path.join(args.outdir, "radar_report.md")
    html_path = os.path.join(args.outdir, "radar_report.html")

    with open(jsonl_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_md(records, skipped_dups, meta, extras, args.per_ip_cap))
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(render_html(records, skipped_dups, meta, evergreen_gh, extras, args.per_ip_cap))
    if not args.no_state:
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump({"seen_ids": sorted(new_seen), "updated_at": datetime.datetime.now().isoformat()}, f, ensure_ascii=False, indent=2)

    cnt = {k: sum(1 for r in records if r["decision"] == k) for k in ("HOT_RUSH", "APPROVED", "WATCH", "DROPPED")}
    print(f"[radar_gate v3.0] 完成 -> {args.outdir}")
    print(f"  HOT_RUSH={cnt['HOT_RUSH']} ｜ APPROVED={cnt['APPROVED']} ｜ WATCH={cnt['WATCH']} ｜ 福利={len(extras.get('deals') or [])} ｜ X爆火={len(extras.get('viral_x') or [])} ｜ DROPPED={cnt['DROPPED']} ｜ 去重跳过={skipped_dups}")
    print(f"  产出: {jsonl_path} | {md_path} | {html_path}")


if __name__ == "__main__":
    main()
