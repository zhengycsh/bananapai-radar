---
name: ai-daily-topic-radar
description: 面向**80% 普通大众**的泛科技爆款选题雷达 Skill（v7.0）：17 个海内外权威信源（零水文，宁缺毋滥），**重点加权追踪 20 位顶流科技大佬发言与公开活动**，**强制 X 原帖占比 ≥40%（目标 5–7/12 条）**，**支持每 3 小时主动巡检全网新增热点去重并默认通过飞书机器人推送**（首次使用自动询问是否接入飞书）。输出纯白极简 `#FFFFFF` Top 12 决策台 HTML。
---

# ai-daily-topic-radar · 大众向泛科技爆款选题雷达（v7.0）

**第一原则：HN 点赞高 ≠ 大众关心！**
一切选题必须过 **「我妈 / 上班族 / 大学生 1 秒听懂且想点开」** 闸门。

---

## 一、 首次使用必问（First-Run Onboarding）

启动本 Skill 前，先检查仓库根目录是否存在 **`state/config.json`**（可用 `python scripts/setup_feishu.py --status` 检查）：

- 若尚未初始化，**必须主动询问用户**：
  > 「是否接入飞书主动感知流量热点？（启用后每 3 小时自动巡检全网新增科技爆款与大佬发言/活动，并推送到你的飞书群；暂不接入则仅本地生成纯白 HTML 看板）」
- 用户选接入 → 指导 30 秒创建飞书自定义机器人 Webhook（可选签名 Secret），运行：
  `python scripts/setup_feishu.py --enable --webhook "<URL>" [--secret "<SECRET>"] --test`
- 用户选暂不接入 → 运行 `python scripts/setup_feishu.py --skip`（后续随时可重配）。

*(严禁把真实 Webhook / Secret 写入任何会被提交的文件；`state/` 已在 `.gitignore` 中。)*

---

## 二、 六大核心铁律（v7.0）

1. **「80% 大众 1 秒懂」一票否决闸**：优先饭碗/职场/省钱、AI 奇闻/失控、看得见的未来生活、国民顶流 IP 与普通人神器；淘汰需要解释工程黑话的小众帖。
2. **科技大佬活动与发言加权追踪（v7.0 新增）**：内置 [assets/tech_leaders.json](assets/tech_leaders.json)（20 位全球/中国顶流：马斯克、奥尔特曼、黄仁勋、雷军、梁文锋、扎克伯格、库克、皮查伊、纳德拉、哈萨比斯、阿莫代伊、杨立昆、王兴兴、余承东、冯骥等）。凡涉及**发言/专访/演讲/发布会/直播/回应/表态**，自动加权并在决策台打上 `大佬动态` 标识。
3. **每 3 小时主动巡检 + 去重防刷屏（v7.0 新增）**：`watch_radar.py` 通过 `state/seen_events.json`（7 天滚动窗口）仅在出现**新达标热点**（普通 `≥72` 分、大佬相关 `≥62` 分）时推送飞书交互卡片，无新热点保持静默。
4. **宁缺毋滥 · 权威信源池（零水文聚合榜）**：内置 **17 个实测 HTTP 200 信源**（9 海外官方/垂直媒体 + 1 英文中国科技 + **7 家国内权威媒体：钛媒体、虎嗅、雷峰网、OSChina、量子位、爱范儿、IT之家**）。默认拒绝低质二手热文聚合水文（如二手鱼/补贴价/软件内测小更新），宁缺毋滥。
5. **X 原帖占比硬红线（`≥40%`，目标 `5–7 / 12` 条）**：Top 12 必须包含 **`≥5` 条真实 X（Twitter）大众破圈原帖**（带 `@handle` 与 HTTP 200 直链，优先科技大佬官号发言/视频/争议帖），且同样必须大众 1 秒听懂！
6. **深链 HTTP 200 + 纯白极简 `#FFFFFF` 视觉**：零渐变、零彩虹、零 Emoji、清晰渠道 Badge + `大佬动态` 筛选标签；若 X 占比低于 40%，决策台顶部会直接提示补充 X 原帖。

---

## 三、 标准命令

```bash
# 0) 首次检查 / 配置飞书主动感知
python scripts/setup_feishu.py --status
python scripts/setup_feishu.py

# 1) 拉取近 48h 泛科技 + 20 位科技大佬全网线索（国内直连，海外可选 --proxy）
python scripts/fetch_rss_signals.py --hours 48 --scope tech --out raw_signals.json [--proxy http://127.0.0.1:7897]

# 2) 单次或每 3 小时循环主动巡检 + 飞书交互卡片推送（--dry-run 可仅预览卡片 JSON）
python scripts/watch_radar.py --once --dry-run [--proxy http://127.0.0.1:7897]
python scripts/watch_radar.py --loop --interval-hours 3 [--proxy http://127.0.0.1:7897]
python scripts/watch_radar.py --print-schedule   # 打印 Windows / Cron / GitHub Actions 定时配置

# 3) 渲染纯白极简 Top 12 决策台 HTML（含 𝕏 热帖与大佬动态筛选）
python scripts/render_decision_board.py top12.json --out ./radar_out/decision_board.html
```
