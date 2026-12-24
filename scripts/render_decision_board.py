#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_decision_board.py — v6.1 纯白极简编辑风「全科技热度 Top 12」决策台（含渠道来源 Badge + 𝕏 热帖快速筛选）
设计原则：纯白底 #FFFFFF · 单一强调色（#DC2626）· 零渐变 · 零彩虹 · 零 Emoji · 全矢量 SVG 图标
"""

import argparse
import datetime
import html
import json
import os

ICONS = {
    "radar": '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 9 9"/><circle cx="12" cy="12" r="4"/><path d="M12 12l5-5"/>',
    "x_logo": '<path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" fill="currentColor" stroke="none"/>',
    "video": '<rect x="2.5" y="5.5" width="14" height="13" rx="2"/><path d="M16.5 10l5-3v10l-5-3z"/>',
    "flame": '<path d="M12 22c4.4 0 7.5-3.2 7.5-7.4 0-3.2-1.8-5.7-3.6-7.6-.5 2-1.7 3.1-3.1 3.6.7-3.4-.6-6.9-3.6-8.6.4 3-1 5.1-2.5 6.8C5 10.6 4.5 12.6 4.5 14.6 4.5 18.8 7.6 22 12 22Z"/>',
    "gift": '<rect x="3" y="8" width="18" height="4" rx="1"/><path d="M12 8v13"/><path d="M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7"/>',
    "message": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "wrench": '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
    "zap": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "bot": '<rect x="3" y="11" width="18" height="10" rx="2"/><circle cx="12" cy="5" r="2"/><path d="M12 7v4"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/>',
    "lock": '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "book": '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
    "check": '<polyline points="20 6 9 17 4 12"/>',
    "arrow": '<line x1="7" y1="17" x2="17" y2="7"/><polyline points="8 7 17 7 17 16"/>',
    "pen": '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 1 1 3 3L7 19l-4 1 1-4Z"/>',
    "clapper": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/>',
    "alert": '<circle cx="12" cy="12" r="9"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
}


def icon(name: str, size: int = 14) -> str:
    body = ICONS.get(name, ICONS["zap"])
    return f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{body}</svg>'


def is_x_item(it: dict) -> bool:
    ch = (it.get("channel") or "").upper()
    u = (it.get("url") or "").lower()
    return ch == "X" or "x.com/" in u or "twitter.com/" in u


def is_leader_item(it: dict) -> bool:
    if it.get("leader") or it.get("leaders"):
        return True
    blob = f"{it.get('title','')} {it.get('tag','')} {it.get('why','')}"
    return any(n in blob for n in ("马斯克", "奥尔特曼", "黄仁勋", "雷军", "梁文锋", "扎克伯格", "库克", "皮查伊", "纳德拉", "哈萨比斯", "阿莫代伊", "杨立昆", "比尔·盖茨", "贝索斯", "王兴兴", "余承东", "李彦宏", "马化腾", "周鸿祎", "冯骥", "Elon Musk", "Sam Altman", "Jensen Huang"))


def leader_badge(it: dict) -> str:
    if not is_leader_item(it):
        return ""
    raw = it.get("leader") or ""
    if not raw and isinstance(it.get("leaders"), list) and it["leaders"]:
        first = it["leaders"][0]
        raw = first.get("name_zh") if isinstance(first, dict) else str(first)
    label = f"大佬 · {raw}" if raw else "大佬动态"
    return f'<span class="ch ch-ldr">{html.escape(label, quote=True)}</span>'


def channel_badge(it: dict, compact: bool = False) -> str:
    ch = (it.get("channel") or "").strip()
    if not ch:
        u = (it.get("url") or "").lower()
        if "x.com/" in u or "twitter.com/" in u:
            ch = "X"
        elif "ithome.com" in u:
            ch = "IT之家"
        elif "ifanr.com" in u:
            ch = "爱范儿"
        elif "qbitai.com" in u:
            ch = "量子位"
        elif "news.ycombinator.com" in u:
            ch = "HN"
        elif "openai.com" in u:
            ch = "OpenAI"
        elif "kimi.ai" in u:
            ch = "Kimi"
        elif "spacex.com" in u:
            ch = "SpaceX"
        elif "github.com" in u:
            ch = "GitHub"
        else:
            ch = it.get("url_label") or "外媒"
    e = lambda s: html.escape(str(s), quote=True)
    cls_sz = " ch-sm" if compact else ""
    if ch.upper() == "X":
        if compact:
            return f'<span class="ch ch-x{cls_sz}" title="来自 X (Twitter) 爆款原帖">{icon("x_logo", 10)}</span>'
        return f'<span class="ch ch-x{cls_sz}" title="来自 X (Twitter) 爆款原帖">{icon("x_logo", 11)} 原帖</span>'
    if ch.upper() == "HN":
        return f'<span class="ch ch-hn{cls_sz}"><i class="ch-dot-hn"></i>HN</span>'
    return f'<span class="ch ch-src{cls_sz}">{e(ch)}</span>'


def tier_of(hot: int) -> str:
    if hot >= 95:
        return "T1"
    if hot >= 88:
        return "T2"
    return "T3"


def repel_bubbles(items: list, sx, sy, min_dist: float = 44.0) -> list:
    pts = [[sx(it["hot"]), sy(it["worth"])] for it in items]
    for _ in range(95):
        moved = False
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dx, dy = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
                dist = (dx * dx + dy * dy) ** 0.5
                if dist < min_dist:
                    if dist < 0.01:
                        dx, dy, dist = 1.0, 0.5, 1.118
                    push = (min_dist - dist) * 0.54
                    pts[i][0] -= dx / dist * push
                    pts[i][1] -= dy / dist * push
                    pts[j][0] += dx / dist * push
                    pts[j][1] += dy / dist * push
                    moved = True
        for p in pts:
            p[0] = max(78.0, min(584.0, p[0]))
            p[1] = max(68.0, min(334.0, p[1]))
        if not moved:
            break
    return [(round(x, 1), round(y, 1)) for x, y in pts]


def compute_label_positions(items: list, bubble_pts: list) -> list:
    placed = [(496, 12, 680, 44)]
    dirs = [(-17, 4, "end"), (17, 4, "start"), (0, -19, "middle"), (0, 26, "middle"), (-17, -15, "end"), (17, -15, "start"), (-17, 21, "end"), (17, 21, "start")]
    out = []
    for it, (cx, cy) in zip(items, bubble_pts):
        lbl = it.get("short_label", it["title"][:6])
        lw = sum(11.4 if ord(ch) > 127 else 6.6 for ch in lbl) + 8
        best, best_ov = None, 999
        for dx, dy, anchor in dirs:
            lx, ly = cx + dx, cy + dy
            x0 = lx - lw if anchor == "end" else (lx - lw / 2 if anchor == "middle" else lx)
            x1 = x0 + lw
            y0, y1 = ly - 13, ly + 4
            if x0 < 50 or x1 > 680 or y0 < 44 or y1 > 348:
                continue
            ov = sum(1 for px0, py0, px1, py1 in placed if not (x1 < px0 - 6 or x0 > px1 + 6 or y1 < py0 - 6 or y0 > py1 + 6))
            ov += sum(10 for ox, oy in bubble_pts if (abs(ox - cx) >= 0.1 or abs(oy - cy) >= 0.1) and x0 - 16 <= ox <= x1 + 16 and y0 - 16 <= oy <= y1 + 16)
            if ov < best_ov:
                best_ov = ov
                best = (lx, ly, anchor, (x0, y0, x1, y1))
            if ov == 0:
                break
        if best is None:
            best = (cx + 17, cy + 4, "start", (cx + 17, cy - 9, cx + 17 + lw, cy + 8))
        lx, ly, anchor, rect = best
        placed.append(rect)
        out.append((cx, cy, lx, ly, anchor, lbl))
    return out


def render_html(data: dict) -> str:
    e = lambda s: html.escape(str(s), quote=True)
    items = sorted(data.get("items") or [], key=lambda x: (-int(x["hot"]), -int(x["worth"])))[:12]
    for i, it in enumerate(items, 1):
        it["rank"] = i
        it["tier"] = tier_of(int(it["hot"]))
        it["_is_x"] = is_x_item(it)
        it["_is_ldr"] = is_leader_item(it)

    title = data.get("title", "今日全科技爆款选题 Top 12")
    date_txt = datetime.datetime.now().strftime("%Y.%m.%d")
    kicker = data.get("kicker", f"科技全赛道雷达 · {date_txt}")

    ch_counts = {}
    for it in items:
        k = "X 原帖" if it["_is_x"] else (it.get("channel") or "其他")
        ch_counts[k] = ch_counts.get(k, 0) + 1
    ch_summary = " · ".join(f"{k} {v}" for k, v in sorted(ch_counts.items(), key=lambda kv: (0 if kv[0] == "X 原帖" else 1, -kv[1])))

    def copy_text(it: dict) -> str:
        ch = "X 原帖" if it["_is_x"] else (it.get("channel") or "")
        return f"【#{it['rank']} · 热度{it['hot']} · {ch} | {it['title']}】\n公众号：{it.get('angle_gzh','')}\n短视频：{it.get('angle_video','')}\n提醒：{it.get('caution','')}\n出处：{it.get('url','')}"

    def link_pair(it: dict) -> str:
        out = []
        if it.get("url"):
            out.append(f'<a class="lnk" href="{e(it["url"])}" target="_blank" rel="noopener noreferrer">{e(it.get("url_label","出处"))} {icon("arrow", 12)}</a>')
        if it.get("alt_url"):
            out.append(f'<a class="lnk lnk-sub" href="{e(it["alt_url"])}" target="_blank" rel="noopener noreferrer">{e(it.get("alt_label","备用"))} {icon("arrow", 11)}</a>')
        return "".join(out)

    # ── TOP 1 焦点 ──
    h1 = items[0]
    hero = f'''
    <section class="spot" id="hero-1" data-tier="{h1['tier']}" data-x="{'1' if h1['_is_x'] else '0'}" data-ldr="{'1' if h1['_is_ldr'] else '0'}">
      <div class="spot-score">
        <span class="spot-kicker">今日首选 #01</span>
        <div class="spot-num">{h1["hot"]}</div>
        <span class="spot-sub">热度 / 好写 {h1["worth"]}</span>
      </div>
      <div class="spot-body">
        <div class="meta-line">
          {channel_badge(h1)}
          {leader_badge(h1)}
          <span class="tag-ic">{icon(h1.get("icon","zap"), 13)} {e(h1.get("tag",""))}</span>
          <span class="dot">·</span>
          <span>{e(h1.get("metric_tag",""))}</span>
        </div>
        <h2>{e(h1["title"])}</h2>
        <p class="spot-why">{e(h1.get("why",""))}</p>
        <div class="spot-title-line"><b>公众号标题</b><span>{e(h1.get("angle_gzh",""))}</span></div>
        <div class="spot-actions">
          <button class="btn-dark copy-btn" data-copy="{e(copy_text(h1))}">{icon("copy", 13)} 复制选题包</button>
          {link_pair(h1)}
        </div>
      </div>
    </section>'''

    # ── #2–#4 极简三栏 ──
    pod = []
    for it in items[1:4]:
        pod.append(f'''
        <article class="top3-item" data-tier="{it['tier']}" data-x="{'1' if it['_is_x'] else '0'}" data-ldr="{'1' if it['_is_ldr'] else '0'}" onclick="jumpTo({it['rank']})">
          <div class="t3-head">
            <span class="t3-rk">#{it["rank"]:02d}</span>
            {channel_badge(it, compact=True)}
            <span class="tag-plain">{e(it.get("tag",""))}</span>
            <b class="t3-num">{it["hot"]}</b>
          </div>
          <h3>{e(it["title"])}</h3>
          <p class="t3-metric">{e(it.get("metric_tag",""))}</p>
          <div class="t3-foot" onclick="event.stopPropagation()">
            <button class="btn-text copy-btn" data-copy="{e(copy_text(it))}">{icon("copy", 12)} 复制</button>
            <div class="lnk-group">{link_pair(it)}</div>
          </div>
        </article>''')

    # ── 一行组合建议 ──
    combo = ""
    if data.get("combo_chips"):
        chips = " + ".join(f'<a class="cb-lnk" href="#top-{c["rank"]}" onclick="event.preventDefault();jumpTo({c["rank"]})">#{c["rank"]} {e(c["text"])}</a>' for c in data["combo_chips"])
        combo = f'<div class="combo-line"><b>建议合并写作</b><span>{chips}</span><span class="cb-desc">— {e(data.get("combo_headline",""))}</span></div>'

    # ── 四象限图（纯白底：前4红点，X帖黑环描边，其余深灰点）──
    W, H = 696, 392
    pl, pr, pt, pb = 48, 20, 20, 40
    pw, ph = W - pl - pr, H - pt - pb
    xmin, xmax, ymin, ymax = 86, 100.5, 86, 99.5
    sx = lambda v: round(pl + (max(xmin, min(xmax, v)) - xmin) / (xmax - xmin) * pw, 1)
    sy = lambda v: round(pt + (1 - (max(ymin, min(ymax, v)) - ymin) / (ymax - ymin)) * ph, 1)
    mx, my = sx(93.5), sy(93)
    bpts = repel_bubbles(items, sx, sy, min_dist=44.0)
    lpts = compute_label_positions(items, bpts)
    nodes = []
    for it, (cx, cy, lx, ly, anchor, lbl) in zip(items, lpts):
        is_top = it["rank"] <= 4
        fill = "#DC2626" if is_top else ("#111827" if it["_is_x"] else "#71717A")
        r = 13 if is_top else 11.5
        nodes.append(
            f'<g class="bubble" data-rank="{it["rank"]}" style="cursor:pointer">'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="#FFFFFF" stroke-width="2"/>'
            f'<text x="{cx}" y="{cy+3.8}" text-anchor="middle" fill="#FFFFFF" font-size="{10.5 if is_top else 9.5}" font-weight="700" class="num">{it["rank"]}</text>'
            f'<text x="{lx}" y="{ly}" text-anchor="{anchor}" fill="{"#111827" if (is_top or it["_is_x"]) else "#52525B"}" font-size="11.1" font-weight="{"700" if (is_top or it["_is_x"]) else "500"}" paint-order="stroke" stroke="#FFFFFF" stroke-width="3.6">{e(lbl)}</text>'
            f'</g>'
        )
    svg = f'''<svg viewBox="0 0 {W} {H}" class="quad-svg" role="img" aria-label="热度与好写程度四象限图">
      <rect x="{pl}" y="{pt}" width="{pw}" height="{ph}" fill="#FFFFFF" stroke="#E5E7EB"/>
      <line x1="{mx}" y1="{pt}" x2="{mx}" y2="{pt+ph}" stroke="#E5E7EB" stroke-dasharray="4 4"/>
      <line x1="{pl}" y1="{my}" x2="{pl+pw}" y2="{my}" stroke="#E5E7EB" stroke-dasharray="4 4"/>
      <text x="{pl+pw-12}" y="{pt+20}" text-anchor="end" font-size="11" font-weight="700" fill="#DC2626">优先冲（又热又好写）</text>
      <text x="{pl+12}" y="{pt+20}" font-size="10.5" font-weight="500" fill="#9CA3AF">高价值 · 垂直深挖</text>
      <text x="{pl+12}" y="{pt+ph-10}" font-size="10.5" font-weight="500" fill="#9CA3AF">热度温和</text>
      <text x="{pl+pw-12}" y="{pt+ph-10}" text-anchor="end" font-size="10.5" font-weight="500" fill="#9CA3AF">红点前4 · 黑点X帖 · 灰点其他</text>
      <text x="{pl+pw/2}" y="{H-10}" text-anchor="middle" font-size="11" font-weight="600" fill="#71717A">热度 →</text>
      <text x="15" y="{pt+ph/2}" text-anchor="middle" transform="rotate(-90 15 {pt+ph/2})" font-size="11" font-weight="600" fill="#71717A">好写程度 →</text>
      {"".join(nodes)}
    </svg>'''

    # ── 右侧极简数字榜（每行带微型渠道 badge）──
    q_rows = []
    for it in items:
        cls = "q-hot" if it["rank"] <= 4 else ""
        q_rows.append(f'''
        <a class="q-row {cls}" href="#top-{it['rank']}" onclick="event.preventDefault();jumpTo({it['rank']})">
          <span class="q-rk">{it["rank"]:02d}</span>
          {channel_badge(it, compact=True)}
          <span class="q-t">{e(it.get("short_label", it["title"]))}</span>
          <b class="q-num">{it["hot"]}</b>
        </a>''')

    # ── 全部 12 条极简编辑列表 ──
    rows = []
    for it in items:
        is_top = it["rank"] <= 4
        rows.append(f'''
        <article class="row-item {'is-top' if is_top else ''}" id="top-{it['rank']}" data-tier="{it['tier']}" data-x="{'1' if it['_is_x'] else '0'}" data-ldr="{'1' if it['_is_ldr'] else '0'}">
          <div class="ri-left">
            <div class="ri-score {'red' if is_top else ''}">{it["hot"]}</div>
            <div class="ri-sub">#{it["rank"]:02d} · 值 {it["worth"]}</div>
          </div>
          <div class="ri-body">
            <div class="meta-line">
              {channel_badge(it)}
              {leader_badge(it)}
              <span class="tag-ic">{icon(it.get("icon","zap"), 12)} {e(it.get("tag",""))}</span>
              <span class="dot">·</span>
              <span>{e(it.get("metric_tag",""))}</span>
            </div>
            <h3>{e(it["title"])}</h3>
            <p class="ri-why">{e(it.get("why",""))}</p>
            <div class="ri-angles">
              <div><span class="al">{icon("pen", 12)} 公众号</span>{e(it.get("angle_gzh",""))}</div>
              <div><span class="al">{icon("clapper", 12)} 短视频</span>{e(it.get("angle_video",""))}</div>
              <div class="ri-tip"><span class="al">{icon("alert", 12)} 提醒</span>{e(it.get("caution",""))}</div>
            </div>
          </div>
          <div class="ri-right">
            <button class="btn-outline copy-btn" data-copy="{e(copy_text(it))}">{icon("copy", 12)} 复制</button>
            {link_pair(it)}
          </div>
        </article>''')

    x_cnt = sum(1 for x in items if x["_is_x"])
    ldr_cnt = sum(1 for x in items if x["_is_ldr"])
    t1 = sum(1 for x in items if x["tier"] == "T1")
    t2 = sum(1 for x in items if x["tier"] == "T2")
    arch = f'<a class="lnk lnk-sub" href="{e(data["archive_link"])}">原始线索库 {icon("arrow", 12)}</a>' if data.get("archive_link") else ""

    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#FFFFFF;color:#111827;font-family:"PingFang SC","Hiragino Sans GB","Microsoft YaHei UI",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;line-height:1.6;font-size:14px;-webkit-font-smoothing:antialiased}}
.num,.spot-num,.t3-num,.ri-score,.q-num,.q-rk,.t3-rk{{font-variant-numeric:tabular-nums;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif}}
.wrap{{max-width:1120px;margin:0 auto;padding:34px 24px 80px}}

header{{display:flex;justify-content:space-between;align-items:flex-end;gap:16px;flex-wrap:wrap;padding-bottom:16px;border-bottom:1px solid #111827}}
.kicker{{font-size:11.5px;font-weight:700;letter-spacing:.06em;color:#71717A;display:flex;align-items:center;gap:6px;margin-bottom:4px}}
h1{{font-size:28px;font-weight:800;letter-spacing:-.03em;line-height:1.15}}
.tabs{{display:flex;gap:18px;align-items:center;flex-wrap:wrap}}
.fbtn{{border:0;background:transparent;color:#71717A;font-size:13px;font-weight:600;padding:6px 0;cursor:pointer;border-bottom:2px solid transparent;display:inline-flex;align-items:center;gap:5px}}
.fbtn:hover{{color:#111827}}
.fbtn.on{{color:#111827;border-bottom-color:#111827;font-weight:700}}

.ch-strip{{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:11px 0;border-bottom:1px solid #F4F4F5;font-size:12px;color:#71717A}}
.ch-strip b{{color:#111827;font-weight:700}}

/* Channel Source Badges (minimal monochrome + solid black X) */
.ch{{display:inline-flex;align-items:center;gap:4px;font-size:11px;font-weight:700;padding:2px 7px;border-radius:4px;line-height:1.35;white-space:nowrap;flex-shrink:0}}
.ch-sm{{font-size:10px;padding:1.5px 5.5px;gap:3px}}
.ch-x{{background:#111827;color:#FFFFFF;border:1px solid #111827}}
.ch-hn{{background:#FFFFFF;color:#3F3F46;border:1px solid #D4D4D8}}
.ch-dot-hn{{width:6px;height:6px;background:#EA580C;display:inline-block;border-radius:1px}}
.ch-src{{background:#F4F4F5;color:#27272A;border:1px solid #E4E4E7}}
.ch-ldr{{background:#FEF2F2;color:#DC2626;border:1px solid #FECACA}}

.sec-hd{{display:flex;justify-content:space-between;align-items:baseline;margin:26px 0 12px;gap:12px;flex-wrap:wrap}}
.sec-hd h2{{font-size:13px;font-weight:700;letter-spacing:.06em;color:#71717A}}
.sec-hd .note{{font-size:12px;color:#9CA3AF}}

.spot{{display:grid;grid-template-columns:150px 1fr;gap:28px;padding:24px 0 26px;border-bottom:1px solid #E5E7EB;align-items:start}}
.spot-score{{border-left:3px solid #DC2626;padding-left:16px}}
.spot-kicker{{font-size:11.5px;font-weight:700;color:#DC2626;display:block;margin-bottom:4px}}
.spot-num{{font-size:60px;font-weight:800;line-height:.95;letter-spacing:-.04em;color:#DC2626}}
.spot-sub{{font-size:12px;color:#71717A;display:block;margin-top:6px}}
.meta-line{{display:flex;align-items:center;gap:8px;font-size:12px;color:#71717A;flex-wrap:wrap;margin-bottom:7px}}
.tag-ic,.tag-plain{{display:inline-flex;align-items:center;gap:4px;color:#27272A;font-weight:600;font-size:12px}}
.dot{{color:#D4D4D8}}
.spot h2{{font-size:23px;font-weight:800;letter-spacing:-.02em;line-height:1.32;margin-bottom:7px;color:#111827}}
.spot-why{{font-size:14px;color:#52525B;margin-bottom:12px;max-width:740px}}
.spot-title-line{{display:flex;gap:10px;align-items:baseline;font-size:13.5px;padding:9px 0;border-top:1px dashed #E5E7EB;border-bottom:1px dashed #E5E7EB;margin-bottom:14px;flex-wrap:wrap}}
.spot-title-line b{{color:#71717A;font-size:11.5px;font-weight:700;flex-shrink:0}}
.spot-title-line span{{color:#111827;font-weight:700}}
.spot-actions{{display:flex;align-items:center;gap:16px;flex-wrap:wrap}}

.btn-dark{{display:inline-flex;align-items:center;gap:6px;background:#111827;color:#FFFFFF;border:0;padding:8px 15px;border-radius:7px;font-size:12.5px;font-weight:650;cursor:pointer}}
.btn-dark:hover{{background:#27272A}}
.btn-outline{{display:inline-flex;align-items:center;gap:5px;background:#FFFFFF;color:#111827;border:1px solid #D4D4D8;padding:6px 11px;border-radius:6px;font-size:12px;font-weight:650;cursor:pointer}}
.btn-outline:hover{{border-color:#111827}}
.btn-text{{display:inline-flex;align-items:center;gap:4px;background:transparent;border:0;color:#111827;font-size:12px;font-weight:650;cursor:pointer;padding:0}}
.lnk{{display:inline-flex;align-items:center;gap:3px;font-size:12.5px;font-weight:600;color:#111827;text-decoration:none;border-bottom:1px solid #D4D4D8;padding-bottom:1px}}
.lnk:hover{{border-bottom-color:#111827}}
.lnk-sub{{color:#71717A;border-bottom-color:#E5E7EB}}
.lnk-group{{display:flex;gap:10px;align-items:center;flex-wrap:wrap}}

.top3{{display:grid;grid-template-columns:repeat(3,1fr);border-bottom:1px solid #E5E7EB}}
.top3-item{{padding:20px 22px 20px 0;border-right:1px solid #E5E7EB;cursor:pointer;display:flex;flex-direction:column;gap:8px}}
.top3-item:nth-child(2){{padding-left:22px}}
.top3-item:nth-child(3){{padding-left:22px;padding-right:0;border-right:0}}
.top3-item:hover h3{{color:#DC2626}}
.t3-head{{display:flex;align-items:center;gap:6px;flex-wrap:wrap}}
.t3-rk{{font-size:11.5px;font-weight:700;color:#71717A}}
.t3-num{{margin-left:auto;font-size:24px;font-weight:800;color:#DC2626;line-height:1}}
.top3-item h3{{font-size:15.5px;font-weight:750;line-height:1.4;min-height:44px}}
.t3-metric{{font-size:12px;color:#71717A}}
.t3-foot{{display:flex;justify-content:space-between;align-items:center;margin-top:auto;padding-top:6px;gap:8px}}

.combo-line{{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;padding:14px 0;border-bottom:1px solid #E5E7EB;font-size:13px;color:#52525B}}
.combo-line b{{font-size:11.5px;font-weight:700;color:#111827;background:#F4F4F5;padding:2px 8px;border-radius:4px;flex-shrink:0}}
.cb-lnk{{color:#111827;font-weight:650;text-decoration:none;border-bottom:1px solid #D4D4D8}}
.cb-desc{{color:#71717A}}

.matrix{{display:grid;grid-template-columns:1.38fr .92fr;gap:26px;padding-bottom:26px;border-bottom:1px solid #E5E7EB;align-items:start}}
.quad-svg{{width:100%;height:auto;display:block}}
.q-list{{display:flex;flex-direction:column}}
.q-row{{display:flex;align-items:center;gap:8px;padding:7px 4px;border-bottom:1px solid #F4F4F5;text-decoration:none;color:inherit}}
.q-row:hover{{background:#FAFAFA}}
.q-rk{{font-size:11.5px;color:#A1A1AA;width:19px;flex-shrink:0}}
.q-t{{font-size:12.8px;font-weight:600;color:#27272A;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.q-hot .q-t{{color:#111827;font-weight:700}}
.q-num{{font-size:13.5px;font-weight:700;color:#52525B;width:24px;text-align:right;flex-shrink:0}}
.q-hot .q-num{{color:#DC2626}}

.rows{{display:flex;flex-direction:column}}
.row-item{{display:grid;grid-template-columns:86px 1fr 132px;gap:20px;padding:20px 0;border-bottom:1px solid #E5E7EB;align-items:start;scroll-margin-top:20px;transition:background .2s}}
.row-item.flash{{background:#FEF2F2}}
.ri-score{{font-size:28px;font-weight:800;line-height:1;color:#111827}}
.ri-score.red{{color:#DC2626}}
.ri-sub{{font-size:11.5px;color:#A1A1AA;margin-top:4px}}
.ri-body h3{{font-size:16.5px;font-weight:750;line-height:1.35;margin-bottom:4px}}
.ri-why{{font-size:13.2px;color:#52525B;margin-bottom:10px}}
.ri-angles{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;font-size:12.5px;color:#3F3F46;line-height:1.5}}
.al{{display:inline-flex;align-items:center;gap:4px;font-size:11.5px;font-weight:700;color:#111827;margin-right:6px}}
.ri-tip{{color:#71717A}}
.ri-right{{display:flex;flex-direction:column;align-items:flex-end;gap:8px;padding-top:2px}}

footer{{margin-top:26px;display:flex;justify-content:space-between;align-items:center;font-size:12px;color:#9CA3AF;flex-wrap:wrap;gap:10px}}

@media(max-width:900px){{
  .spot{{grid-template-columns:1fr;gap:14px}}
  .top3{{grid-template-columns:1fr}}
  .top3-item,.top3-item:nth-child(2),.top3-item:nth-child(3){{padding:16px 0;border-right:0;border-bottom:1px solid #E5E7EB}}
  .top3-item:last-child{{border-bottom:0}}
  .matrix,.row-item,.ri-angles{{grid-template-columns:1fr}}
  .ri-right{{flex-direction:row;align-items:center;justify-content:flex-start}}
}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <div class="kicker">{icon("radar", 13)} {e(kicker)}</div>
      <h1>{e(title)}</h1>
    </div>
    <nav class="tabs" aria-label="筛选">
      <button class="fbtn on" data-f="ALL">全部 {len(items)}</button>
      <button class="fbtn" data-f="X">{icon("x_logo", 12)} 只看 X 热帖 ({x_cnt})</button>
      <button class="fbtn" data-f="LDR">{icon("message", 12)} 大佬动态 ({ldr_cnt})</button>
      <button class="fbtn" data-f="T1">超爆 ≥95 ({t1})</button>
      <button class="fbtn" data-f="T2">大热 88–94 ({t2})</button>
    </nav>
  </header>

  <div class="ch-strip">
    <span>渠道占比：<b>{e(ch_summary)}</b></span>
    <span><span class="ch ch-x ch-sm">{icon("x_logo", 9)}</span> 占 <b>{x_cnt}/{len(items)}（{round(x_cnt*100/len(items))}%）</b>{" · 达标 ≥40%" if x_cnt * 100 >= len(items) * 40 else " · 低于40%目标，建议补充X原帖"} · 大佬动态 <b>{ldr_cnt}</b></span>
  </div>

  <div class="sec-hd"><h2>今天优先写这 4 条</h2><span class="note">严格按热度排序 · 泛科技全赛道 · 全部近 48h</span></div>
  {hero}
  <section class="top3">{"".join(pod)}</section>
  {combo}

  <div class="sec-hd"><h2>热度 × 好写程度一览</h2><span class="note">点击圆点直达详情</span></div>
  <section class="matrix">
    {svg}
    <div class="q-list">{"".join(q_rows)}</div>
  </section>

  <div class="sec-hd"><h2>全部 Top {len(items)} 执行明细</h2><span class="note">黑底 𝕏 为 X 原帖直链（国内需开代理）· 其余多为国内直连</span></div>
  <section class="rows">{"".join(rows)}</section>

  <footer>
    <span>科技博主纯白极简选题台 v7.0 · 科技大佬加权 · 3h 主动感知 + 飞书推送 · 零渐变零 Emoji</span>
    {arch}
  </footer>
</div>
<script>
document.querySelectorAll('.fbtn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.fbtn').forEach(b => b.classList.remove('on'));
    btn.classList.add('on');
    const f = btn.dataset.f;
    const match = el => f === 'ALL' || (f === 'X' ? el.dataset.x === '1' : (f === 'LDR' ? el.dataset.ldr === '1' : el.dataset.tier === f));
    document.querySelectorAll('.row-item').forEach(c => {{ c.style.display = match(c) ? '' : 'none'; }});
    document.querySelectorAll('.top3-item, #hero-1').forEach(c => {{ c.style.opacity = match(c) ? '1' : '0.28'; }});
  }});
}});
const jumpTo = rank => {{
  const el = document.getElementById('top-' + rank);
  if (!el) return;
  document.querySelector('.fbtn[data-f="ALL"]').click();
  el.scrollIntoView({{ behavior: 'smooth', block: 'center' }});
  el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
  setTimeout(() => el.classList.remove('flash'), 1100);
}};
document.querySelectorAll('.bubble').forEach(b => b.addEventListener('click', () => jumpTo(b.dataset.rank)));
document.querySelectorAll('.copy-btn').forEach(btn => {{
  btn.addEventListener('click', async () => {{
    try {{ await navigator.clipboard.writeText(btn.dataset.copy); }}
    catch (_) {{ const t = document.createElement('textarea'); t.value = btn.dataset.copy; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); }}
    const old = btn.innerHTML; btn.innerHTML = '{icon("check", 12)} 已复制';
    setTimeout(() => btn.innerHTML = old, 1200);
  }});
}});
</script>
</body>
</html>'''


def main() -> None:
    ap = argparse.ArgumentParser(description="v6.1 纯白极简编辑风 Top 12 决策台（含渠道 Badge）")
    ap.add_argument("input", help="top12.json 路径")
    ap.add_argument("--out", default="decision_board.html", help="输出 HTML 路径")
    args = ap.parse_args()
    data = json.load(open(args.input, encoding="utf-8"))
    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(render_html(data))
    print(f"[render_decision_board v6.1] 完成 -> {args.out}")


if __name__ == "__main__":
    main()
