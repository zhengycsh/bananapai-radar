# 平台抓取边界与诚实原则（platform-boundaries.md）

> 一个不告诉你边界在哪的工具，不值得信任。

| 平台 / 信源 | `fetch_rss_signals.py` 原生能力 | 受限时推荐路径 |
| :--- | :--- | :--- |
| **Hacker News** | 原生零 Key Algolia API 拉取近 24–72h AI 热帖 | 极稳，支持代理参数 `--proxy` |
| **GitHub 新晋高星仓** | 原生零 Key 公开 Search API 拉近 N 天 AI 仓 | 未配 Token 时每分钟有速率限制 |
| **官方博客 / 科技媒体 RSS** | 原生解析 RSS / Atom（OpenAI / HF / 量子位等） | 遇个别站点更改 Feed URL 时自动记录错误并跳过，不中断全局 |
| **X (Twitter) / Reddit / YouTube** | 不内置绕过风控/登录墙爬虫 | 搭配 `Agent-Reach` 或浏览器人工查看一手原帖，补全浏览量与原图 |
| **小红书 / 抖音** | 受 `xsec_token` / 登录态限制，不直爬 | 仅作线索观察，必要时通过官方开放接口或人工核验 |
| **直连受限场景** | 如实标注「线索可得、二进制不可得」 | 转用能稳定取得的官方博客/原片，**严禁拿静图冒充视频转录 GIF** |
