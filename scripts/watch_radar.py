#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""watch_radar.py — bananapai-radar v7.0 每 3 小时主动巡检 + 去重 + 飞书默认推送引擎

功能：
1. 首次运行检测 state/config.json：未初始化时主动询问是否接入飞书主动感知流量热点
2. 联动 fetch_rss_signals.py 拉取近 48h 泛科技 + 20 位科技大佬发言/活动动态
3. 通过 state/seen_events.json（7 天滚动窗口）严格去重，仅对【新出现且达标】的热点触发推送
4. 默认通过飞书自定义机器人发送交互卡片（支持 --dry-run 预览 JSON）
5. 支持 --once（定时任务/Cron/GitHub Actions）、--loop（常驻 3h 巡检）与 --print-schedule

用法：
    python scripts/watch_radar.py --once --dry-run [--proxy http://127.0.0.1:7897]
    python scripts/watch_radar.py --loop --interval-hours 3
    python scripts/watch_radar.py --print-schedule
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT_DIR / "state" / "config.json"
DEFAULT_SEEN = ROOT_DIR / "state" / "seen_events.json"
DEFAULT_OUT = ROOT_DIR / "watch_out"

sys.path.insert(0, str(SCRIPTS_DIR))
import notify_feishu  # type: ignore


def norm_fp(title: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (title or "").lower())[:48]


def load_seen(seen_path: Path) -> Dict[str, str]:
    if not seen_path.exists():
        return {}
    try:
        raw = json.loads(seen_path.read_text(encoding="utf-8-sig"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def prune_and_save_seen(seen_path: Path, seen: Dict[str, str], ttl_days: int = 7) -> None:
    cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=ttl_days)).isoformat()
    kept = {k: v for k, v in seen.items() if str(v) >= cutoff}
    seen_path.parent.mkdir(parents=True, exist_ok=True)
    seen_path.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def print_schedule_snippets() -> None:
    py = sys.executable
    script = str(SCRIPTS_DIR / "watch_radar.py")
    print("=== 1) Windows 计划任务（每 3 小时运行一次，PowerShell 执行） ===")
    print(
        f'$action = New-ScheduledTaskAction -Execute "{py}" -Argument \'"{script}" --once --no-prompt\'\n'
        '$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) '
        '-RepetitionInterval (New-TimeSpan -Hours 3)\n'
        'Register-ScheduledTask -TaskName "BananaPaiRadar3h" -Action $action -Trigger $trigger -Description "每3小时主动感知科技大佬与爆款热点"\n'
    )
    print("=== 2) Linux / macOS Crontab ===")
    print(f'0 */3 * * * cd "{ROOT_DIR}" && "{py}" scripts/watch_radar.py --once --no-prompt >> watch_out/radar.log 2>&1\n')
    print("=== 3) GitHub Actions 云端定时（详见 references/auto-watch-guide.md） ===")
    print('on: { schedule: [ { cron: "0 */3 * * *" } ], workflow_dispatch: {} }\n')


def filter_new_alerts(events: List[dict], seen: Dict[str, str], min_heat_general: int, min_heat_leader: int) -> List[dict]:
    alerts: List[dict] = []
    for ev in events:
        eid = str(ev.get("event_id") or "")
        fp = norm_fp(str(ev.get("title") or ""))
        if (eid and eid in seen) or (fp and f"fp:{fp}" in seen):
            continue
        score = int((ev.get("heat") or {}).get("hot_score", 0))
        has_leader = bool(ev.get("leaders"))
        threshold = min_heat_leader if has_leader else min_heat_general
        if score >= threshold:
            alerts.append(ev)
    # Mass-appeal ordering: tech leaders first, real media/X stories above raw GitHub repo descriptions
    def sort_key(ev: dict):
        title = str(ev.get("title") or "")
        srcs = ((ev.get("heat") or {}).get("participants") or [])
        is_raw_gh = (srcs == ["github"]) and ("/" in title.split(" ")[0])
        return (0 if ev.get("leaders") else (2 if is_raw_gh else 1), -int((ev.get("heat") or {}).get("hot_score", 0)))
    alerts.sort(key=sort_key)
    return alerts


def run_once(args: argparse.Namespace) -> int:
    cfg_path = Path(args.config) if args.config else DEFAULT_CONFIG
    seen_path = Path(args.seen) if args.seen else DEFAULT_SEEN
    out_dir = Path(args.out_dir) if args.out_dir else DEFAULT_OUT
    out_dir.mkdir(parents=True, exist_ok=True)

    # First-run onboarding check
    if not cfg_path.exists() and not args.no_prompt:
        if sys.stdin.isatty():
            import setup_feishu  # type: ignore
            setup_feishu.interactive_wizard(cfg_path)
        else:
            print(
                "[FIRST-RUN SETUP REQUIRED] 尚未检测到本地飞书配置文件 state/config.json。\n"
                "请先询问用户：『是否接入飞书 Webhook 开启每 3 小时主动感知流量热点？』\n"
                "  接入命令：python scripts/setup_feishu.py --enable --webhook \"https://open.feishu.cn/...\" [--secret \"...\"] --test\n"
                "  暂不接入：python scripts/setup_feishu.py --skip\n"
                "本次将先完成巡检并保存本地结果。"
            )

    cfg = notify_feishu.load_config(cfg_path)
    min_gen = args.min_heat if args.min_heat is not None else int(cfg.get("min_heat_general", 72))
    min_ldr = args.min_leader_heat if args.min_leader_heat is not None else int(cfg.get("min_heat_leader", 62))

    # Load pre-fetched signals (for tests/offline) OR invoke fetch_rss_signals.py
    if args.signals:
        raw_path = Path(args.signals)
    else:
        raw_path = out_dir / "latest_raw_signals.json"
        cmd = [
            sys.executable,
            str(SCRIPTS_DIR / "fetch_rss_signals.py"),
            "--hours", str(args.hours),
            "--scope", args.scope,
            "--out", str(raw_path),
        ]
        if args.proxy:
            cmd += ["--proxy", args.proxy]
        if args.leaders_only:
            cmd.append("--leaders-only")
        res = subprocess.run(cmd)
        if res.returncode != 0:
            print("[ERROR] fetch_rss_signals.py 执行失败", file=sys.stderr)
            return 1

    payload = json.loads(raw_path.read_text(encoding="utf-8-sig"))
    events = payload.get("events") or []
    seen = load_seen(seen_path)
    new_alerts = filter_new_alerts(events, seen, min_gen, min_ldr)
    top_push = new_alerts[: args.max_push]

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    report = {
        "checked_at": now_iso,
        "window_hours": args.hours,
        "total_events": len(events),
        "leader_events_total": sum(1 for e in events if e.get("leaders")),
        "new_alerts_count": len(new_alerts),
        "pushed_count": len(top_push),
        "min_heat_general": min_gen,
        "min_heat_leader": min_ldr,
        "new_events": top_push,
    }
    report_path = out_dir / "latest_watch_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    leader_new = sum(1 for e in top_push if e.get("leaders"))
    print(f"[WATCH] {now_iso} | 总事件={len(events)} | 新达标={len(new_alerts)}（大佬相关 {leader_new}）| 待推送={len(top_push)}")

    if not top_push:
        print("[WATCH] 无新增达标热点，保持静默不打扰。")
        return 0

    target = notify_feishu.resolve_feishu_target(cfg_path)
    card = notify_feishu.build_interactive_card(
        top_push,
        pool_count=len(events),
        origin=args.origin,
        trigger=f"每 {args.interval_hours:g} 小时自动巡检",
    )
    card_path = out_dir / "latest_feishu_card.json"
    card_path.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.dry_run or not target.get("enabled"):
        mode = "DRY-RUN" if args.dry_run else "LOCAL-ONLY（未接飞书或缺少 receive_id）"
        print(f"[PUSH:{mode}] 已生成飞书交互卡片预览 -> {card_path}")
        if args.dry_run:
            # Mark seen only if explicitly requested during dry-run
            if args.mark_seen_on_dry_run:
                for ev in top_push:
                    if ev.get("event_id"):
                        seen[str(ev["event_id"])] = now_iso
                    fp = norm_fp(str(ev.get("title") or ""))
                    if fp:
                        seen[f"fp:{fp}"] = now_iso
                prune_and_save_seen(seen_path, seen)
        return 0

    res = {"ok": False, "response": "not sent"}
    for attempt in range(2):
        try:
            res = notify_feishu.send_by_config(target, card, dry_run=False)
            if res.get("ok"):
                break
        except Exception as exc:
            res = {"ok": False, "mode": target.get("mode"), "response": str(exc)}
        if attempt == 0:
            time.sleep(1.5)
    print(f"[PUSH:FEISHU:{res.get('mode')}] ok={res.get('ok')} resp={res.get('response')}")
    if res.get("ok"):
        for ev in top_push:
            if ev.get("event_id"):
                seen[str(ev["event_id"])] = now_iso
            fp = norm_fp(str(ev.get("title") or ""))
            if fp:
                seen[f"fp:{fp}"] = now_iso
        prune_and_save_seen(seen_path, seen)
        return 0
    return 1


def main() -> int:
    ap = argparse.ArgumentParser(description="bananapai-radar v7.0 每 3 小时主动巡检 + 飞书默认推送")
    ap.add_argument("--once", action="store_true", help="单次巡检（供 Windows 计划任务 / Cron / GitHub Actions 调用）")
    ap.add_argument("--loop", action="store_true", help="常驻循环巡检")
    ap.add_argument("--interval-hours", type=float, default=3.0, help="循环巡检间隔小时数（默认 3 小时）")
    ap.add_argument("--hours", type=int, default=48, help="拉取窗口小时数（默认 48）")
    ap.add_argument("--scope", choices=["tech", "ai"], default="tech", help="扫描范围")
    ap.add_argument("--leaders-only", action="store_true", help="只重点扫科技大佬活动与发言")
    ap.add_argument("--min-heat", type=int, default=None, help="普通热点推送阈值（默认 72）")
    ap.add_argument("--min-leader-heat", type=int, default=None, help="大佬动态推送阈值（默认 62）")
    ap.add_argument("--max-push", type=int, default=6, help="单次飞书卡片最多推送条数（防刷屏）")
    ap.add_argument("--proxy", default="", help="可选代理（海外源使用）")
    ap.add_argument("--signals", default="", help="直接读取已有 raw_signals.json（离线测试/复演）")
    ap.add_argument("--config", default="", help="自定义 state/config.json")
    ap.add_argument("--seen", default="", help="自定义 state/seen_events.json")
    ap.add_argument("--out-dir", default="", help="输出目录（默认 watch_out/）")
    ap.add_argument("--dry-run", action="store_true", help="生成飞书卡片 JSON 但不实际发送")
    ap.add_argument("--origin", default="bananapai-radar v7.0", help="飞书卡片显示的来源说明（如：反重力 · bananapai-radar）")
    ap.add_argument("--mark-seen-on-dry-run", action="store_true", help="dry-run 时也记录去重状态（仅测试用）")
    ap.add_argument("--no-prompt", action="store_true", help="跳过首次运行交互询问（定时任务必加）")
    ap.add_argument("--print-schedule", action="store_true", help="打印 Windows / Cron / GitHub Actions 3 小时定时配置")
    args = ap.parse_args()

    if args.print_schedule:
        print_schedule_snippets()
        return 0

    if args.loop:
        sec = max(60.0, args.interval_hours * 3600.0)
        print(f"[LOOP] 启动每 {args.interval_hours:g} 小时主动巡检（Ctrl+C 退出）...")
        while True:
            try:
                run_once(args)
            except Exception as exc:
                print(f"[LOOP-WARN] 本轮巡检异常（将在下周期重试）: {exc}", file=sys.stderr)
            time.sleep(sec)

    return run_once(args)


if __name__ == "__main__":
    raise SystemExit(main())
