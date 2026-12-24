#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fetch_rss_signals.py — v2.0 零依赖双轨 AI 公开线索采集 + AI 纯度过滤 + AIHOT 事件聚合

核心升级（v2.0）：
1. 覆盖海内外 13 个实测 HTTP 200 的 AI/科技信源（官方博客 + 海外垂直 AI 媒体 + TechNode/爱范儿/量子位/IT之家线索）
2. 并发拉取（ThreadPoolExecutor），国内直连、海外走可选 --proxy
3. 强制 AI 纯度白名单 + 非 AI 黑名单过滤（杜绝手机销量/相机/游戏/怀旧彩蛋混入）
4. GitHub 分离「近 14 天新建飙升 AI 仓」与「常青高星老仓更新」
5. 参考 AIHOT（heat-v1-48h-halflife24h）：按事件聚类 + 独立信源（participant）去重 + 24h 半衰期指数衰减

用法：
    python scripts/fetch_rss_signals.py --hours 72 --out raw_signals.json [--proxy http://127.0.0.1:7897]
"""

import argparse
import concurrent.futures
import datetime
import email.utils
import hashlib
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/128.0 Safari/537.36"


def make_opener(proxy: str = "") -> urllib.request.OpenerDirector:
    if proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def fetch_bytes(opener: urllib.request.OpenerDirector, url: str, timeout: int = 12, accept: str = "*/*", retries: int = 2) -> bytes:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
            with opener.open(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:
            last_err = exc
            if attempt + 1 < retries:
                import time as _t
                _t.sleep(0.8 * (attempt + 1))
    raise last_err  # type: ignore[misc]


def safe_parse_xml(raw: bytes) -> ET.Element:
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        txt = raw.decode("utf-8", errors="replace").lstrip("\ufeff")
        txt = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", txt)
        txt = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", txt)
        return ET.fromstring(txt.encode("utf-8"))


def norm_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def kw_match(text_lower: str, kw: str) -> bool:
    kw_l = kw.lower().strip()
    if not kw_l:
        return False
    if kw_l.isascii() and len(kw_l) <= 4 and kw_l.isalpha():
        return bool(re.search(rf"(?<![a-z0-9]){re.escape(kw_l)}(?![a-z0-9])", text_lower))
    return kw_l in text_lower


def is_noise(title: str, url: str, cfg_heat: dict) -> tuple:
    txt = norm_text(f"{title} {url}")
    for bad in cfg_heat.get("noise_exclude_patterns", []):
        if bad.lower() in txt:
            return True, f"noise:{bad}"
    return False, ""


def is_ai_relevant(title: str, url: str, vertical_ai: bool, cfg_heat: dict) -> tuple:
    txt = norm_text(f"{title} {url}")
    for bad in cfg_heat.get("non_ai_exclude_patterns", []):
        if bad.lower() in txt:
            return False, f"exclude:{bad}"
    if vertical_ai:
        return True, "vertical_ai"
    hits = [kw for kw in cfg_heat.get("ai_include_keywords", []) if kw_match(txt, kw)]
    if hits:
        return True, f"kw:{','.join(hits[:3])}"
    return False, "no_ai_kw"


def parse_pub_age_hours(raw_date: str):
    if not raw_date:
        return None
    dt = None
    try:
        dt = email.utils.parsedate_to_datetime(raw_date)
    except Exception:
        try:
            dt = datetime.datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        except Exception:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    delta = datetime.datetime.now(datetime.timezone.utc) - dt
    return round(max(0.0, delta.total_seconds() / 3600.0), 1)


def fetch_hn_query(opener, q: str, since_ts: int, min_pts: int, limit_per_q: int = 6) -> tuple:
    url = (
        "https://hn.algolia.com/api/v1/search?query="
        + urllib.parse.quote(q)
        + f"&tags=story&numericFilters=created_at_i>{since_ts},points>{min_pts}&hitsPerPage={limit_per_q}"
    )
    rows = []
    try:
        data = json.loads(fetch_bytes(opener, url, timeout=12).decode("utf-8", errors="replace"))
        for h in data.get("hits") or []:
            oid = str(h.get("objectID") or "")
            if not oid:
                continue
            pub = h.get("created_at", "")
            age_h = parse_pub_age_hours(pub)
            target_url = h.get("url") or f"https://news.ycombinator.com/item?id={oid}"
            rows.append({
                "oid": oid,
                "source": "Hacker News",
                "participant": "hn",
                "track": "overseas_community",
                "vertical_ai": False,
                "title": (h.get("title") or "").strip(),
                "url": target_url,
                "discuss_url": f"https://news.ycombinator.com/item?id={oid}",
                "points": int(h.get("points") or 0),
                "comments": int(h.get("num_comments") or 0),
                "published_at": pub,
                "age_hours": age_h if age_h is not None else 24.0,
                "query": q,
            })
        return rows, None
    except Exception as exc:
        return [], f"HN[{q}]: {exc}"


def fetch_github_search(opener, query: str, label: str, limit: int = 8) -> tuple:
    url = (
        "https://api.github.com/search/repositories?q="
        + urllib.parse.quote(query)
        + f"&sort=stars&order=desc&per_page={limit}"
    )
    rows = []
    try:
        raw = fetch_bytes(opener, url, timeout=12, accept="application/vnd.github+json")
        data = json.loads(raw.decode("utf-8", errors="replace"))
        for r in data.get("items") or []:
            created_age = parse_pub_age_hours(r.get("created_at", ""))
            pushed_age = parse_pub_age_hours(r.get("pushed_at", ""))
            rows.append({
                "source": label,
                "participant": "github",
                "track": "overseas_official",
                "bucket": "rising" if "新锐" in label else "evergreen",
                "title": f"{r.get('full_name')} — {(r.get('description') or '')[:100]}",
                "url": r.get("html_url", ""),
                "stars": int(r.get("stargazers_count") or 0),
                "forks": int(r.get("forks_count") or 0),
                "language": r.get("language") or "",
                "created_at": r.get("created_at", ""),
                "published_at": r.get("pushed_at", ""),
                "age_hours": created_age if ("新锐" in label and created_age is not None) else (pushed_age if pushed_age is not None else 48.0),
            })
        return rows, None
    except Exception as exc:
        return [], f"{label}: {exc}"


def participant_domain(url: str, fallback: str) -> str:
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
        host = re.sub(r"^www\.", "", host)
        return host or fallback
    except Exception:
        return fallback


def fetch_one_rss(feed: dict, proxy: str, hours: int, cfg_heat: dict, scope: str = "tech") -> tuple:
    name = feed.get("name", "RSS")
    track = feed.get("track", "rss")
    url = feed.get("url", "")
    vertical_ai = bool(feed.get("vertical_ai", False))
    direct = bool(feed.get("direct", False))
    max_scan = int(feed.get("max_scan", 30))
    max_keep = int(feed.get("max_keep", 12))
    if not url:
        return [], 0, None

    opener = make_opener("" if direct else proxy)
    rows, filtered_out = [], 0
    try:
        raw = fetch_bytes(opener, url, timeout=14, accept="application/rss+xml, application/atom+xml, application/xml, text/xml, */*")
        root = safe_parse_xml(raw)
        entries = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
        part_key = participant_domain(url, name)
        for el in entries[:max_scan]:
            title = (el.findtext("title") or el.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
            link = (el.findtext("link") or "").strip()
            if not link:
                link_el = el.find("{http://www.w3.org/2005/Atom}link")
                if link_el is not None:
                    link = link_el.attrib.get("href", "")
            pub = (
                el.findtext("pubDate")
                or el.findtext("{http://www.w3.org/2005/Atom}published")
                or el.findtext("{http://www.w3.org/2005/Atom}updated")
                or ""
            ).strip()
            age_h = parse_pub_age_hours(pub)
            if age_h is not None and age_h > hours:
                continue
            if not title or not link:
                continue
            noisy, nreason = is_noise(title, link, cfg_heat)
            if noisy:
                filtered_out += 1
                continue
            ok, reason = (True, "tech_scope") if scope == "tech" else is_ai_relevant(title, link, vertical_ai, cfg_heat)
            if not ok:
                filtered_out += 1
                continue
            rows.append({
                "source": name,
                "participant": part_key,
                "track": track,
                "title": title,
                "url": link,
                "published_at": pub,
                "age_hours": age_h if age_h is not None else 12.0,
                "ai_match": reason,
            })
            if len(rows) >= max_keep:
                break
        return rows, filtered_out, None
    except Exception as exc:
        return [], filtered_out, f"RSS[{name}]: {exc}"


# ----------------- AIHOT-inspired Event Aggregation + Mass-Traffic Heat -----------------

def detect_entities(title: str, url: str, cfg_heat: dict) -> list:
    txt = norm_text(f"{title} {url}")
    found = []
    for tier_key in ("S", "A", "B"):
        tier = (cfg_heat.get("ip_gravity_tiers") or {}).get(tier_key, {})
        for ent in tier.get("entities", []):
            if any(kw_match(txt, a) for a in ent.get("aliases", [])):
                found.append({
                    "id": ent["id"],
                    "label": ent["label"],
                    "tier": tier_key,
                    "score": int(tier.get("score", 5)),
                })
    return found


def title_tokens(title: str) -> set:
    t = norm_text(title)
    en = set(re.findall(r"[a-z0-9][a-z0-9.\-+]{1,}", t))
    stop = {"the", "and", "for", "with", "from", "new", "its", "how", "why", "that", "this", "are", "you", "your", "our", "out", "over", "into", "about", "after", "more", "than", "now", "says", "will", "not", "can"}
    en -= stop
    zh = set(re.findall(r"[\u4e00-\u9fff]{2}", t))
    return en | zh


def same_event(ev: dict, item: dict, item_ents: set, item_toks: set) -> bool:
    ev_url = (ev.get("primary_url") or "").rstrip("/").lower()
    it_url = (item.get("url") or "").rstrip("/").lower()
    if ev_url and it_url and ev_url == it_url:
        return True
    shared_toks = ev["_toks"] & item_toks
    jaccard = len(shared_toks) / max(1, len(ev["_toks"] | item_toks))
    if jaccard >= 0.36:
        return True
    # Entity + version/topic anchor overlap (e.g., "Kimi" + "Flash", "Hy4.1" + "Flash", "Claude" + "5.6")
    shared_ents = ev["_ents"] & item_ents
    if shared_ents:
        anchors = {x for x in shared_toks if re.search(r"\d", x) or x in {"flash", "voyager", "opus", "sonnet", "cyber", "ada", "lfm3", "microduck", "mitnc", "infostealer", "skills", "beta", "free", "免费", "限免", "拒答", "泄露", "安全", "卸载", "木马", "开源", "协议", "专访", "芯片", "机器人"}}
        if len(anchors) >= 1 and len(shared_toks) >= 2:
            return True
    return False


def detect_leaders(blob_text: str, cfg_leaders: dict) -> tuple:
    txt = norm_text(blob_text)
    matched = []
    seen_ids = set()
    for ldr in (cfg_leaders.get("leaders") or []):
        lid = ldr.get("id")
        if lid in seen_ids:
            continue
        if any(kw_match(txt, a) for a in (ldr.get("aliases") or [])):
            seen_ids.add(lid)
            matched.append({
                "id": lid,
                "name_zh": ldr.get("name_zh", ""),
                "name_en": ldr.get("name_en", ""),
                "org": ldr.get("org", ""),
                "tier": ldr.get("tier", "A"),
                "region": ldr.get("region", "global"),
            })
    is_action = bool(matched) and any(
        kw_match(txt, ak) for ak in (cfg_leaders.get("action_keywords") or [])
    )
    return matched, is_action


def calc_mass_heat(ev: dict, cfg_heat: dict, cfg_leaders: dict = None) -> dict:
    heat_model = cfg_heat.get("heat_model") or {}
    half_life = float(heat_model.get("half_life_hours", 24))

    # 1. IP gravity (0-30)
    ents = ev["entities"]
    if ents:
        top_ent = max(ents, key=lambda x: x["score"])
        ip_pts = top_ent["score"]
        ip_label = f"{top_ent['label']} ({top_ent['tier']})"
    else:
        ip_pts = 8
        ip_label = "垂直/新主体 (C)"

    # 2. Mass hook (0-25): free/deal, drama/risk, launch/compare, everyday office
    blob = norm_text(" ".join(x["title"] for x in ev["items"]))
    matched_tags = []
    hook_pts = 0
    for rule in cfg_heat.get("mass_hook_rules", []):
        if any(p.lower() in blob for p in rule.get("patterns", [])):
            matched_tags.append(rule["tag"])
            hook_pts = max(hook_pts, int(rule.get("points", 0)))
    if len(matched_tags) >= 2:
        hook_pts = min(25, hook_pts + 5)
    if not matched_tags:
        matched_tags = ["资讯动态"]
        hook_pts = 5

    # 3. AIHOT Event Resonance (0-25): independent participants × 24h half-life decay + community log boost
    # Each independent participant keeps ONLY its freshest signal (anti-spam!)
    part_best = {}
    max_hn_pts = 0
    max_gh_stars = 0
    for it in ev["items"]:
        pk = it.get("participant") or it.get("source")
        ah = float(it.get("age_hours", 24.0))
        if pk not in part_best or ah < part_best[pk]:
            part_best[pk] = ah
        max_hn_pts = max(max_hn_pts, int(it.get("points") or 0))
        if it.get("bucket") == "rising":
            max_gh_stars = max(max_gh_stars, int(it.get("stars") or 0))

    raw_decay_sum = sum(math.pow(0.5, min(ah, 72.0) / half_life) for ah in part_best.values())
    # Scale: 1 fresh source ≈ 1.0 -> ~6 pts; 2 fresh sources ≈ 2.0 -> ~13 pts; 3+ fresh sources -> 18-20 pts
    corroboration_pts = min(17.0, raw_decay_sum * 6.8)
    social_pts = 0.0
    if max_hn_pts > 0:
        social_pts = max(social_pts, min(8.0, math.log10(max_hn_pts + 1) * 2.5))
    if max_gh_stars > 0:
        social_pts = max(social_pts, min(7.0, math.log10(max_gh_stars + 1) * 2.0))
    resonance_pts = int(round(min(25.0, corroboration_pts + social_pts)))

    # 4. Mass accessibility / visual intuition (0-20)
    easy_words = ["免费", "限免", "省钱", "成本", "实测", "首款", "发布", "公测", "flash", "3d", "video", "视频", "办公", "手机", "笔记本", "快", "faster", "4.5x", "40%", "拒答", "refuses", "卸载", "窃密", "木马", "70 of our", "tips", "prompts", "养一只鹈鹕", "机器人", "开源", "free", "cheapest", "token/s"]
    access_pts = 10
    if any(w in blob for w in easy_words):
        access_pts = 18
    if len(part_best) >= 2 and any(w in blob for w in ["免费", "flash", "3d", "refuses", "拒答", "公测", "发布", "实测", "木马"]):
        access_pts = 20
    niche_cfg = cfg_heat.get("too_niche_penalty") or {}
    if any(p.lower() in blob for p in niche_cfg.get("patterns", [])):
        access_pts = max(2, access_pts - int(niche_cfg.get("points", 10)))

    # 5. Tech-leader focus boost (v7.0): household-name quotes / keynotes / launches
    matched_leaders, leader_action = ([], False)
    if cfg_leaders:
        matched_leaders, leader_action = detect_leaders(blob, cfg_leaders)
    lb = cfg_heat.get("leader_boost") or {}
    leader_bonus = 0
    if matched_leaders:
        top_tier = "S" if any(l.get("tier") == "S" for l in matched_leaders) else "A"
        leader_bonus += int(lb.get("tier_S_bonus", 14) if top_tier == "S" else lb.get("tier_A_bonus", 9))
        if leader_action:
            leader_bonus += int(lb.get("action_statement_bonus", 6))
            if "大佬发言/活动" not in matched_tags:
                matched_tags.insert(0, "大佬发言/活动")
        elif "大佬动态" not in matched_tags:
            matched_tags.insert(0, "大佬动态")

    total = max(0, min(100, ip_pts + hook_pts + resonance_pts + access_pts + leader_bonus))
    return {
        "hot_score": total,
        "ip_pts": ip_pts,
        "ip_label": ip_label,
        "hook_pts": hook_pts,
        "hook_tags": matched_tags,
        "resonance_pts": resonance_pts,
        "access_pts": access_pts,
        "leader_bonus": leader_bonus,
        "leaders": matched_leaders,
        "leader_action": leader_action,
        "participant_count": len(part_best),
        "participants": sorted(part_best.keys()),
        "decay_sum": round(raw_decay_sum, 2),
        "freshest_hours": round(min(part_best.values()), 1),
        "max_hn_points": max_hn_pts,
        "max_hn_comments": max((int(it.get("comments") or 0) for it in ev["items"]), default=0),
        "max_gh_stars": max_gh_stars,
    }


def cluster_events(items: list, cfg_heat: dict, cfg_leaders: dict = None) -> list:
    events = []
    # Prefer overseas official / higher-signal items first as cluster anchors
    priority = {"overseas_official": 0, "overseas_media": 1, "overseas_community": 2, "domestic_en_bridge": 3, "domestic_clue_only": 4}
    sorted_items = sorted(items, key=lambda x: (priority.get(x.get("track", ""), 5), x.get("age_hours", 99)))
    for it in sorted_items:
        ents = detect_entities(it["title"], it["url"], cfg_heat)
        ent_ids = {e["id"] for e in ents}
        toks = title_tokens(it["title"])
        matched = None
        for ev in events:
            if same_event(ev, it, ent_ids, toks):
                matched = ev
                break
        if matched is None:
            events.append({
                "primary_title": it["title"],
                "primary_url": it["url"],
                "primary_track": it.get("track", ""),
                "primary_source": it.get("source", ""),
                "items": [it],
                "entities": ents,
                "_ents": set(ent_ids),
                "_toks": set(toks),
            })
        else:
            matched["items"].append(it)
            for e in ents:
                if e["id"] not in matched["_ents"]:
                    matched["entities"].append(e)
                    matched["_ents"].add(e["id"])
            matched["_toks"] |= toks

    out = []
    for ev in events:
        heat = calc_mass_heat(ev, cfg_heat, cfg_leaders)
        # Prefer Chinese title for readability if available, else primary English title
        zh_titles = [x["title"] for x in ev["items"] if re.search(r"[\u4e00-\u9fff]", x["title"])]
        display_title = zh_titles[0] if zh_titles else ev["primary_title"]
        # Prefer overseas primary URL if available
        ov_urls = [x["url"] for x in ev["items"] if x.get("track", "").startswith("overseas_")]
        best_url = ov_urls[0] if ov_urls else ev["primary_url"]
        ev_id = hashlib.sha256((best_url or display_title).lower().encode("utf-8")).hexdigest()[:12]
        leaders = heat.pop("leaders", [])
        leader_action = heat.pop("leader_action", False)
        out.append({
            "event_id": ev_id,
            "title": display_title,
            "alt_titles": [x["title"] for x in ev["items"] if x["title"] != display_title][:3],
            "primary_url": best_url,
            "all_sources": [
                {
                    "source": x["source"],
                    "track": x.get("track", ""),
                    "title": x["title"],
                    "url": x["url"],
                    "age_hours": x.get("age_hours"),
                    "points": x.get("points", 0),
                    "comments": x.get("comments", 0),
                    "stars": x.get("stars", 0),
                }
                for x in ev["items"]
            ],
            "has_overseas_primary": bool(ov_urls),
            "entities": [{"id": e["id"], "label": e["label"], "tier": e["tier"]} for e in ev["entities"]],
            "leaders": leaders,
            "leader_action": leader_action,
            "heat": heat,
        })
    out.sort(key=lambda e: (-e["heat"]["hot_score"], -e["heat"]["participant_count"], e["heat"]["freshest_hours"]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="v2.0 零依赖双轨 AI 线索采集 + AI 纯度过滤 + AIHOT 大众热度榜")
    ap.add_argument("--hours", type=int, default=48, help="时间窗小时数（默认 48，严禁塞旧闻）")
    ap.add_argument("--scope", choices=["tech", "ai"], default="tech", help="范围：tech=泛科技全赛道（默认），ai=纯AI")
    ap.add_argument("--sources", default="", help="自定义 sources.json 路径")
    ap.add_argument("--heat-config", default="", help="自定义 heat_config.json 路径")
    ap.add_argument("--leaders-config", default="", help="自定义 tech_leaders.json 路径")
    ap.add_argument("--leaders-only", action="store_true", help="仅保留命中科技大佬追踪池的事件")
    ap.add_argument("--proxy", default="", help="可选 HTTP 代理（海外源使用，国内直连）")
    ap.add_argument("--out", default="raw_signals.json", help="输出 JSON 路径")
    args = ap.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    src_path = args.sources or os.path.join(script_dir, "..", "assets", "sources.json")
    heat_path = args.heat_config or os.path.join(script_dir, "..", "assets", "heat_config.json")
    leaders_path = args.leaders_config or os.path.join(script_dir, "..", "assets", "tech_leaders.json")
    cfg = json.load(open(src_path, encoding="utf-8-sig"))
    cfg_heat = json.load(open(heat_path, encoding="utf-8-sig"))
    cfg_leaders = json.load(open(leaders_path, encoding="utf-8-sig")) if os.path.exists(leaders_path) else {"leaders": [], "action_keywords": []}

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    since_ts = int((now_utc - datetime.timedelta(hours=args.hours)).timestamp())
    rising_days = int(cfg.get("github_rising_days", 14))
    rising_date = (now_utc - datetime.timedelta(days=rising_days)).strftime("%Y-%m-%d")
    evergreen_date = (now_utc - datetime.timedelta(hours=max(args.hours, 72))).strftime("%Y-%m-%d")

    ov_opener = make_opener(args.proxy)
    hn_raw, gh_rising, gh_evergreen, rss_raw, errors = [], [], [], [], []
    rss_filtered = 0

    hn_queries_all = list(cfg.get("hn_queries", ["LLM", "Claude", "OpenAI"]))
    if args.scope == "tech" or args.leaders_only:
        for lq in cfg.get("leader_hn_queries", []):
            if lq not in hn_queries_all:
                hn_queries_all.append(lq)
    if args.leaders_only:
        hn_queries_all = list(cfg.get("leader_hn_queries", hn_queries_all))

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        hn_futs = [
            ex.submit(fetch_hn_query, ov_opener, q, since_ts, int(cfg.get("hn_min_points", 15)))
            for q in hn_queries_all
        ]
        rss_futs = [
            ex.submit(fetch_one_rss, feed, args.proxy, args.hours, cfg_heat, args.scope)
            for feed in cfg.get("rss_feeds", [])
        ]
        gh_r_fut = ex.submit(
            fetch_github_search,
            ov_opener,
            cfg.get("github_rising_query", "llm created:>={since_date}").replace("{since_date}", rising_date),
            "GitHub 新锐 AI 仓（近14天新建）",
            8,
        )
        gh_e_fut = ex.submit(
            fetch_github_search,
            ov_opener,
            cfg.get("github_evergreen_query", "llm pushed:>={since_date}").replace("{since_date}", evergreen_date),
            "GitHub 常青老仓更新",
            5,
        )

        for f in hn_futs:
            rows, err = f.result()
            hn_raw.extend(rows)
            if err:
                errors.append(err)
        for f in rss_futs:
            rows, filt, err = f.result()
            rss_raw.extend(rows)
            rss_filtered += filt
            if err:
                errors.append(err)
        gh_rising, err1 = gh_r_fut.result()
        gh_evergreen, err2 = gh_e_fut.result()
        if err1:
            errors.append(err1)
        if err2:
            errors.append(err2)

    # Deduplicate HN by objectID and apply strict AI purity filter
    hn_seen, hn_items, hn_filtered = set(), [], 0
    for h in hn_raw:
        if h["oid"] in hn_seen:
            continue
        hn_seen.add(h["oid"])
        noisy, _ = is_noise(h["title"], h["url"], cfg_heat)
        if noisy:
            hn_filtered += 1
            continue
        ok, reason = (True, "tech_scope") if args.scope == "tech" else is_ai_relevant(h["title"], h["url"], False, cfg_heat)
        if not ok:
            hn_filtered += 1
            continue
        h["ai_match"] = reason
        hn_items.append(h)
    hn_items.sort(key=lambda x: x.get("points", 0), reverse=True)

    # Build AIHOT-style event hot board (exclude evergreen GitHub repos from daily hot board!)
    pool_for_events = hn_items + rss_raw + gh_rising
    events = cluster_events(pool_for_events, cfg_heat, cfg_leaders)
    if args.leaders_only:
        events = [e for e in events if e.get("leaders")]
    leader_events_cnt = sum(1 for e in events if e.get("leaders"))

    payload = {
        "schema_version": "3.0",
        "fetched_at": now_utc.isoformat(),
        "window_hours": args.hours,
        "counts": {
            "hn": len(hn_items),
            "hn_filtered_non_ai": hn_filtered,
            "rss": len(rss_raw),
            "rss_filtered_non_ai": rss_filtered,
            "github_rising": len(gh_rising),
            "github_evergreen": len(gh_evergreen),
            "events_clustered": len(events),
            "leader_events": leader_events_cnt,
        },
        "errors": errors,
        "note": "v7.0：新增 20 位顶流科技大佬发言与活动加权追踪；热度分 = 自带流量IP盘(30) + 利益/争议钩子(25) + AIHOT跨源共鸣×24h半衰(25) + 破圈易懂度(20) + 大佬动态加权（封顶100）。",
        "events": events,
        "hn": hn_items,
        "rss": rss_raw,
        "github_rising": gh_rising,
        "github_evergreen": gh_evergreen,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"[fetch_rss_signals v3.0 / radar v7.0] 完成 -> {args.out}")
    print(f"  保留线索: HN={len(hn_items)}(滤除 {hn_filtered}) ｜ RSS={len(rss_raw)}(滤除 {rss_filtered}) ｜ 新锐GitHub={len(gh_rising)} ｜ 常青老仓={len(gh_evergreen)}")
    print(f"  事件聚类: {len(events)} 个独立热点（其中科技大佬动态 {leader_events_cnt} 条）｜ 错误源: {len(errors)}")
    for err in errors:
        print(f"  [WARN] {err}")


if __name__ == "__main__":
    main()
