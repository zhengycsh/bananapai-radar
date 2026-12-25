#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""agent_reach_bridge.py — 对接上游 Panniantong/Agent-Reach (MIT) 的只读跨平台补充适配器

未安装完整 agent_reach 包时优雅回退并报告 vendored channels 清单，不中断 RSS 主流水线。
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List

VENDORED_CHANNELS = Path(__file__).resolve().parent.parent / "upstream" / "agent-reach" / "channels"


def status() -> Dict[str, object]:
    chs = sorted(p.stem for p in VENDORED_CHANNELS.glob("*.py") if p.stem != "base") if VENDORED_CHANNELS.exists() else []
    cli = shutil.which("agent-reach") or shutil.which("agent_reach")
    return {
        "vendored_channels": chs,
        "cli_installed": bool(cli),
        "cli_path": cli or "",
    }


def read_url_if_available(url: str) -> Dict[str, object]:
    st = status()
    if not st["cli_installed"]:
        return {"ok": False, "mode": "fallback_rss_only", "reason": "agent-reach CLI 未安装，可按上游 MIT 指南安装后自动启用正文增强", "url": url}
    proc = subprocess.run([str(st["cli_path"]), "read", url], capture_output=True, text=True, timeout=30)
    return {"ok": proc.returncode == 0, "mode": "agent_reach_cli", "stdout": proc.stdout[:4000], "stderr": proc.stderr[:400], "url": url}


def main() -> int:
    print(json.dumps(status(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
