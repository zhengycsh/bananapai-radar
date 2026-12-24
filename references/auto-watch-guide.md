# 每 3 小时主动感知 + 飞书默认推送配置指南（`auto-watch-guide.md`）

## 一、 两种飞书接入方式（任选其一，凭据仅存本地 `state/config.json`）

### 方式 A · 群自定义机器人 Webhook（最简，30 秒）

1. 打开飞书，进入接收热点的群聊（可新建单人群「科技热点雷达」）。
2. 右上角 **设置** → **群机器人** → **添加机器人** → **自定义机器人**。
3. 安全设置建议勾选 **签名校验**（复制 Secret），复制 Webhook 地址后运行：
   `python scripts/setup_feishu.py --enable --webhook "https://open.feishu.cn/open-apis/bot/v2/hook/你的ID" --secret "你的Secret" --test`

### 方式 B · 飞书开放平台自建应用机器人（支持单聊直推 + 群聊）

1. 在飞书开放平台创建自建应用并启用「机器人」能力，开通 `im:message` 与 `im:message:send_as_bot` 权限并发布版本。
2. 如需自动发现群聊 `chat_id`，额外勾选 `im:chat:readonly` 后运行 `python scripts/notify_feishu.py --list-chats`。
3. 写入本地 gitignored `state/config.json`（或通过环境变量 `FEISHU_APP_ID` / `FEISHU_APP_SECRET` / `FEISHU_RECEIVE_ID` / `FEISHU_RECEIVE_ID_TYPE` 注入）：

```json
{
  "first_run_prompted": true,
  "watch_interval_hours": 3,
  "min_heat_general": 72,
  "min_heat_leader": 62,
  "feishu": {
    "enabled": true,
    "mode": "app",
    "app_id": "cli_xxxxxxxx",
    "app_secret": "xxxxxxxx",
    "receive_id_type": "open_id",
    "receive_id": "ou_xxxxxxxx"
  }
}
```

若暂时不想接飞书，运行 `python scripts/setup_feishu.py --skip` 即可安静使用本地 HTML 看板，后续随时可重新启用。

---

## 二、 三种每 3 小时自动巡检部署方式

### 方式 1 · 本机一键常驻 / Windows 计划任务（推荐）

```powershell
# 生成可直接执行的定时任务脚本命令
python scripts/watch_radar.py --print-schedule

# 或前台每 3 小时循环运行（Ctrl+C 停止）
python scripts/watch_radar.py --loop --interval-hours 3
```

### 方式 2 · Linux / macOS Crontab

```cron
0 */3 * * * cd /path/to/bananapai-radar && python3 scripts/watch_radar.py --once --no-prompt >> watch_out/radar.log 2>&1
```

### 方式 3 · GitHub Actions 云端零本机耗电（需在 Repo Secrets 配 `FEISHU_WEBHOOK_URL`）

```yaml
name: radar-3h-watch
on:
  schedule:
    - cron: "0 */3 * * *"
  workflow_dispatch:
jobs:
  patrol:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - env:
          FEISHU_WEBHOOK_URL: ${{ secrets.FEISHU_WEBHOOK_URL }}
          FEISHU_SIGN_SECRET: ${{ secrets.FEISHU_SIGN_SECRET }}
        run: python scripts/watch_radar.py --once --no-prompt --min-heat 72
```

---

## 三、 去重与防骚扰机制

- 所有已推送事件写入 `state/seen_events.json`（保留 7 天滚动窗口自动清理）。
- **只有未出现过的新事件**且热度达标（普通爆款 `≥ 72`，**科技大佬活动/发言 `≥ 62`**）才会触发飞书交互卡片推送；无新热点时保持静默不刷屏。
- 随时可加 `--dry-run` 预演并检查完整的飞书交互卡片 JSON 结构。
