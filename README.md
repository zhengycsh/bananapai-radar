# bananapai-radar

> **面向 80% 普通大众的泛科技爆款选题雷达 Skill（Skill ID: `ai-daily-topic-radar` · v6.0 · MIT · 零第三方 Python 依赖）**

一个专门给 **公众号 / 短视频 / 小红书科技与 AI 博主** 用的每日选题雷达。不堆 80 条杂乱资讯墙，也不被程序员圈内自嗨帖带偏——**一屏只留最能破圈的 Top 12**。

## 核心亮点

- **「80% 大众 1 秒懂」一票否决铁闸**：普通上班族、大学生、父母刷到标题不用查术语，3 秒内就想点开。自动淘汰冷门框架发版、路由名、分词器、协议条文与圈内小众瓜。
- **泛科技全赛道（`--scope tech`，默认）**：AI 大模型、机器人、自动驾驶、手机汽车、游戏、航天火箭、医疗科研同台按真实热度降序排列（也可传 `--scope ai` 切回纯 AI）。
- **严格近 `48h` 新鲜度红线**：踢除旧闻与上线已久的长尾限免老活动。
- **必含真实 X（Twitter）破圈原帖（`≥4` 条）**：保留真实 `x.com/.../status/...` 原帖直链与备用报道/HN 讨论链，带清晰渠道来源 Badge（黑底 `𝕏 原帖` / `HN` / 媒体）。
- **深链 HTTP 200 校验**：严禁空域名首页或未验证死链。
- **纯白极简 `#FFFFFF` Top 12 决策台 HTML**：`render_decision_board.py` 零外部 CDN、零渐变、零 Emoji、全矢量 SVG 图标，内置「热度 × 好写程度」防重叠四象限图与一键复制选题包。

## 目录结构

```text
ai-daily-topic-radar/
├── SKILL.md                          # Agent Skills 主入口与 v6.0 铁律
├── manifest.json                     # WorkBuddy / SkillHub 兼容清单
├── ATTRIBUTION.md                    # 架构借鉴与开源致谢
├── LICENSE                           # MIT License
├── assets/
│   ├── sources.json                  # 13 个实测 HTTP 200 双轨信源配置
│   ├── heat_config.json              # 可自定义热度权重、IP 盘与过滤词表
│   ├── candidates.example.json       # 三道硬闸精修候选示例
│   ├── extras.example.json           # 补充福利/X 爆火结构示例
│   ├── top12.example.json            # 纯白 Top 12 决策台输入示例
│   └── topics.schema.json            # 下游写作 Skill 标准 JSONL 契约
├── references/
│   ├── three-gate-rubric.md          # 三道准入硬闸与 A/B/C/D 路由
│   ├── scoring-and-title.md          # 热度公式、四段式标题与禁词表
│   └── platform-boundaries.md        # 平台边界与无外网诚实兜底
└── scripts/
    ├── fetch_rss_signals.py          # 并发双轨拉取 + 事件聚类（零依赖）
    ├── radar_gate.py                 # 三闸筛选 + 增量去重 + 原始雷达库（零依赖）
    └── render_decision_board.py      # 纯白极简 #FFFFFF Top 12 决策台（零依赖）
```

## 快速上手（零第三方依赖，Python 3.9+）

```bash
# 1. 拉取近 48h 泛科技全赛道公开线索（海外源可选 --proxy）
python scripts/fetch_rss_signals.py --hours 48 --scope tech --out raw_signals.json

# 2. 生成原始聚类库 & 增量去重报告
python scripts/radar_gate.py --auto-from-signals raw_signals.json --outdir ./radar_out

# 3. 用示例数据直接体验纯白极简 Top 12 决策台 HTML
python scripts/render_decision_board.py assets/top12.example.json --out ./radar_out/decision_board.html
```

## 配合 Agent 使用

将本目录软链/复制到你的 Agent Skills 目录（如 Antigravity / Claude Code / Codex / WorkBuddy），直接对话：

> 用 `ai-daily-topic-radar` 帮我跑一份今天近 48 小时的泛科技大众爆款 Top 12 选题，必含至少 4 条真实 X 破圈原帖并校验深链，输出纯白极简决策台 HTML。

## 适用边界

- 仅做**公开线索聚合、结构化筛选、热度评估与可视化排版**，不绕过登录墙、验证码或反爬限制。
- 国内科技媒体仅作线索源，重要事实与海外事件优先附带一手官方页/外媒/X 原帖深链。
- 涉及 X 原帖或外媒链接时，受限网络环境请配合本机代理或优先点击备用讨论链。
