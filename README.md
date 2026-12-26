<p align="center">
  <img src="./docs/readme-cover.png" alt="bananapai-radar — 泛科技爆款选题雷达" width="100%">
</p>

# bananapai-radar

> **面向 80% 普通大众的泛科技爆款选题雷达 Skill（v7.0 · 科技大佬追踪 + 每 3 小时主动感知 + 飞书默认推送 · MIT）**
>
> **严守 48h 新鲜度 · 宁缺毋滥（17 个海内外权威信源，零低质水文聚合榜）· 强制 X 原帖占比 ≥40%（目标 5–7/12 条）· 20 位顶流科技大佬发言/活动加权 · 首次使用主动询问接入飞书。**

![bananapai-radar v7.5 纯白极简 Top 12 决策台（6/12 X 原帖 + 4 条科技大佬动态）](docs/board_preview.png)

---

## v7.0 重磅升级

- **科技大佬活动与发言加权追踪**（`assets/tech_leaders.json`）：覆盖马斯克、奥尔特曼、黄仁勋、雷军、梁文锋、扎克伯格、库克、皮查伊、纳德拉、哈萨比斯、阿莫代伊、杨立昆、王兴兴、余承东、冯骥等 20 位顶流科技大佬，命中**发言/演讲/专访/发布会/表态**自动提权，看板内置独立 **`大佬动态`** 筛选。
- **每 3 小时主动巡检 + 严格去重**（`scripts/watch_radar.py`）：支持 `--once`（适配 Windows 计划任务 / Linux Crontab / GitHub Actions）与 `--loop --interval-hours 3` 常驻模式；通过 `state/seen_events.json`（7 天滚动窗口）保证只推送**新出现的达标热点**（普通 `≥72` / 大佬 `≥62`）。
- **默认飞书主动推送 + 首次使用引导**（`scripts/setup_feishu.py` + `scripts/notify_feishu.py`）：首次运行自动询问接入飞书机器人 Webhook（支持 HMAC-SHA256 签名校验），以结构化卡片直达群聊；凭据仅保存在 `.gitignore` 的本地 `state/config.json`，零密钥泄露。

## 快速安装

把这句话发给你的 Agent：

```text
帮我安装这个 skill：https://github.com/zhengycsh/bananapai-radar
```

或者用 `skills` CLI 一行安装：

```bash
npx skills add zhengycsh/bananapai-radar
```

English guide: [README.en.md](./README.en.md)

## 目录结构

```text
bananapai-radar/
├── SKILL.md                          # 总控规范（含首次使用询问飞书规则）
├── manifest.json                     # Agent Skills / WorkBuddy 兼容清单 (v7.0.0)
├── assets/
│   ├── tech_leaders.json             # 20 位全球/中国科技大佬追踪池与活动关键词
│   ├── sources.json                  # 17 个海内外权威信源（9海外+1英文中国+7国内权威）+ HN 大佬专属查询
│   ├── heat_config.json              # 热度模型 + 大佬发言/活动加权参数
│   ├── top12.example.json            # 纯白决策台示范数据
│   └── ...
├── references/
│   ├── auto-watch-guide.md           # 30 秒飞书建机器人 + 3 种 3h 定时部署指南
│   ├── scoring-and-title.md          # 大众热度打分与标题规则
│   ├── three-gate-rubric.md          # 三道准入闸
│   └── platform-boundaries.md        # 平台边界与合规说明
└── scripts/
    ├── fetch_rss_signals.py          # 双轨采集 + 大佬动态识别加权 + 事件聚类
    ├── watch_radar.py                # 每 3 小时主动巡检 + 去重 + 触发推送
    ├── setup_feishu.py               # 首次使用飞书引导向导（交互 / 非交互）
    ├── notify_feishu.py              # 飞书自定义机器人交互卡片推送（支持签名）
    ├── radar_gate.py                 # 候选池过闸与格式化
    └── render_decision_board.py      # 纯白极简 #FFFFFF Top 12 决策台 HTML 生成器
```

## 快速开始

```bash
# 1. 首次使用配置飞书主动感知（或加 --skip 仅本地看板）
python scripts/setup_feishu.py

# 2. 抓取近 48h 泛科技 + 科技大佬最新动态
python scripts/fetch_rss_signals.py --hours 48 --scope tech --out raw_signals.json [--proxy http://127.0.0.1:7897]

# 3. 预览 3h 主动巡检与飞书交互卡片（不真实发消息）
python scripts/watch_radar.py --once --dry-run [--proxy http://127.0.0.1:7897]

# 4. 查看 Windows / Cron / GitHub Actions 每 3 小时定时部署命令
python scripts/watch_radar.py --print-schedule

# 5. 生成纯白极简 Top 12 决策台 HTML
python scripts/render_decision_board.py assets/top12.example.json --out ./radar_out/decision_board.html
```

## 已合法整合的上游源码（MIT · v8.0.0）

- [KKKKhazix/khazix-skills](https://github.com/KKKKhazix/khazix-skills) `aihot/`（`MIT` · `d7d6b2b20e`）：保留在 `upstream/aihot/`，配合新增 **`scripts/aihot_live_fetch.py`** 匿名只读查询 AIHOT 实时热榜（自动 `gzip` 解压）。
- [Panniantong/Agent-Reach](https://github.com/Panniantong/Agent-Reach)（`MIT` · `af15a76c4a`）：保留 8 个轻量只读渠道源码于 `upstream/agent-reach/channels/`，配合 **`scripts/agent_reach_bridge.py`** 可选启用正文增强（未安装完整 CLI 时优雅回退 RSS）。

## 安全与协议

- 所有脚本核心功能基于 **Python 3.9+ 标准库（零第三方依赖）**。
- `state/` 目录已加入 `.gitignore`，飞书 Webhook、签名 Secret 与去重状态绝不提交到仓库。
- **MIT License** · Copyright (c) 2026 zhengycsh。
