#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""setup_feishu.py — 首次使用飞书主动感知引导向导（零依赖）

所有配置仅保存在本地已 .gitignore 的 state/config.json 中，严禁提交到公开仓库。
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT_DIR / "state" / "config.json"


def save_config(cfg_path: Path, cfg: dict) -> None:
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def show_guide() -> None:
    print(
        "\n=== 飞书主动感知机器人 · 30 秒配置说明 ===\n"
        "1. 打开飞书群聊（建议新建单人群「科技爆款雷达」）\n"
        "2. 右上角 设置 -> 群机器人 -> 添加机器人 -> 自定义机器人\n"
        "3. 安全设置建议勾选「签名校验」，复制 Webhook 地址与 Secret\n"
    )


def interactive_wizard(cfg_path: Path) -> int:
    print("\n[首次使用询问] 是否接入飞书主动感知流量热点？")
    print("  启用后，radar 每 3 小时自动巡检全网新增科技爆款与大佬发言/活动，并主动推送到你的飞书群。")
    print("  [1] 接入飞书 Webhook 机器人（推荐）")
    print("  [2] 暂不接入，仅本地生成纯白 HTML 看板（后续随时可重跑本脚本）")
    choice = input("请选择 [1/2]（默认 1）：").strip() or "1"

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if choice == "2":
        save_config(cfg_path, {
            "first_run_prompted": True,
            "updated_at": now,
            "watch_interval_hours": 3,
            "min_heat_general": 72,
            "min_heat_leader": 62,
            "feishu": {"enabled": False, "webhook_url": "", "sign_secret": ""},
        })
        print(f"[OK] 已记录：暂不接入飞书。配置保存于 {cfg_path}")
        return 0

    show_guide()
    webhook = input("请粘贴飞书 Webhook 地址 (https://open.feishu.cn/...)：").strip()
    if not webhook.startswith("https://"):
        print("[ERROR] Webhook 地址格式无效，须以 https:// 开头。")
        return 1
    secret = input("可选：请粘贴签名校验 Secret（未开启则直接回车）：").strip()

    cfg = {
        "first_run_prompted": True,
        "updated_at": now,
        "watch_interval_hours": 3,
        "min_heat_general": 72,
        "min_heat_leader": 62,
        "feishu": {"enabled": True, "webhook_url": webhook, "sign_secret": secret},
    }
    save_config(cfg_path, cfg)
    print(f"[OK] 飞书主动推送已写入本地 {cfg_path}（已加入 .gitignore，绝不会上传 GitHub）")

    send_test = input("是否立刻发送一条测试卡片验证连通性？[Y/n]：").strip().lower()
    if send_test != "n":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import notify_feishu  # type: ignore

        card = notify_feishu.build_interactive_card(
            [{
                "title": "bananapai-radar v7.0 飞书主动感知连通成功",
                "primary_url": "https://github.com/zhengycsh/bananapai-radar",
                "leaders": [{"name_zh": "初始化完成"}],
                "leader_action": True,
                "heat": {"hot_score": 99, "hook_tags": ["连通测试"], "participant_count": 1, "participants": ["setup"]},
            }],
            title="飞书主动推送已开启",
            subtitle="每 3 小时自动巡检新爆款与科技大佬动态",
        )
        res = notify_feishu.send_feishu_card(webhook, card, sign_secret=secret)
        print("[TEST]", json.dumps(res, ensure_ascii=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="首次使用飞书主动感知配置向导")
    ap.add_argument("--config", default="", help="自定义 state/config.json 路径")
    ap.add_argument("--enable", action="store_true", help="非交互模式启用飞书")
    ap.add_argument("--webhook", default="", help="飞书 Webhook URL")
    ap.add_argument("--secret", default="", help="可选飞书签名 Secret")
    ap.add_argument("--test", action="store_true", help="保存后立刻发送测试卡片")
    ap.add_argument("--skip", action="store_true", help="标记暂不接入飞书，仅本地模式")
    ap.add_argument("--status", action="store_true", help="查看当前本地飞书配置状态（隐藏真实 URL）")
    args = ap.parse_args()

    cfg_path = Path(args.config) if args.config else DEFAULT_CONFIG
    if args.status:
        if not cfg_path.exists():
            print("[STATUS] 尚未初始化（首次使用）：请运行 python scripts/setup_feishu.py")
            return 0
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        fc = cfg.get("feishu") or {}
        url = str(fc.get("webhook_url") or "")
        masked = (url[:36] + "..." + url[-4:]) if len(url) > 42 else ("(已配置)" if url else "(空)")
        print(json.dumps({
            "first_run_prompted": cfg.get("first_run_prompted", False),
            "feishu_enabled": fc.get("enabled", False),
            "webhook_masked": masked,
            "has_sign_secret": bool(fc.get("sign_secret")),
            "watch_interval_hours": cfg.get("watch_interval_hours", 3),
        }, ensure_ascii=False, indent=2))
        return 0

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if args.skip:
        save_config(cfg_path, {
            "first_run_prompted": True,
            "updated_at": now,
            "watch_interval_hours": 3,
            "min_heat_general": 72,
            "min_heat_leader": 62,
            "feishu": {"enabled": False, "webhook_url": "", "sign_secret": ""},
        })
        print(f"[OK] 已设为仅本地模式：{cfg_path}")
        return 0

    if args.enable:
        if not args.webhook.startswith("https://"):
            print("[ERROR] --enable 必须配合合法的 --webhook https://...")
            return 1
        save_config(cfg_path, {
            "first_run_prompted": True,
            "updated_at": now,
            "watch_interval_hours": 3,
            "min_heat_general": 72,
            "min_heat_leader": 62,
            "feishu": {"enabled": True, "webhook_url": args.webhook.strip(), "sign_secret": args.secret.strip()},
        })
        print(f"[OK] 已启用飞书推送：{cfg_path}")
        if args.test:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import notify_feishu  # type: ignore

            card = notify_feishu.build_interactive_card(
                [{
                    "title": "bananapai-radar v7.0 飞书主动感知连通成功",
                    "primary_url": "https://github.com/zhengycsh/bananapai-radar",
                    "leaders": [{"name_zh": "初始化完成"}],
                    "leader_action": True,
                    "heat": {"hot_score": 99, "hook_tags": ["连通测试"], "participant_count": 1, "participants": ["setup"]},
                }],
                title="飞书主动推送已开启",
                subtitle="每 3 小时自动巡检新爆款与科技大佬动态",
            )
            res = notify_feishu.send_feishu_card(args.webhook.strip(), card, sign_secret=args.secret.strip())
            print("[TEST]", json.dumps(res, ensure_ascii=False))
            return 0 if res.get("ok") else 1
        return 0

    if not sys.stdin.isatty():
        print("[FIRST-RUN] 检测到非交互环境且尚未配置飞书。请询问用户是否接入飞书主动感知，然后执行：")
        print("  启用：python scripts/setup_feishu.py --enable --webhook \"https://open.feishu.cn/...\" [--secret \"...\"] --test")
        print("  跳过：python scripts/setup_feishu.py --skip")
        return 0

    return interactive_wizard(cfg_path)


if __name__ == "__main__":
    raise SystemExit(main())
