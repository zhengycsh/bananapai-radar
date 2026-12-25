# bananapai-radar

> General-audience Chinese tech & AI viral topic radar Skill (`v7.5.1` · MIT): 17 curated authoritative sources (zero low-quality aggregators), 20 weighted tech-leader trackers, `>=40%` X/Twitter original-post quota, strict 48h freshness, 3-hour automated patrol with deduplication, and optional Feishu webhook cards.

![bananapai-radar Decision Board](./docs/board_preview.png)

## Quick Install

Send this to your Agent:

```text
Install this skill for me: https://github.com/zhengycsh/bananapai-radar
```

Or via `skills` CLI:

```bash
npx skills add zhengycsh/bananapai-radar
```

Chinese documentation: [README.md](./README.md)

## Quick Start

```bash
# 1. Configure Feishu webhook (or pass --skip for local HTML board only)
python scripts/setup_feishu.py

# 2. Fetch fresh 48h tech + leader signals
python scripts/fetch_rss_signals.py --hours 48 --scope tech --out raw_signals.json

# 3. Dry-run 3h patrol & card preview (no message sent)
python scripts/watch_radar.py --once --dry-run

# 4. Render pure-white Top 12 decision board HTML
python scripts/render_decision_board.py assets/top12.example.json --out ./radar_out/decision_board.html
```

## Requirements & License

- Python 3.9+ standard library only (zero third-party dependencies).
- Local credentials and dedup state stay inside gitignored `state/`.
- MIT License · Copyright (c) 2026 zhengycsh.
