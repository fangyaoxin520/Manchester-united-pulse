# 🔴 曼联消息实时推送 · Manchester United Pulse

一个能实时推送曼联消息的工具，同时内置**历史资料库 + 数据表 + 珍贵图库**。基于 GitHub Actions 免费定时运行，无需服务器。

## 功能

| 能力 | 说明 |
|---|---|
| 📰 实时新闻 | Google News RSS 抓取曼联新闻（英文源 + 中文源），自动去重 |
| ⚽ 赛程战报 | 可选 API-FOOTBALL，获取赛程、比分、英超排名 |
| 🏆 历史资料 | 荣誉、传奇名将、历史里程碑、数据 |
| 🖼️ 珍贵图库 | 老特拉福德、曼联三圣、传奇球星等真实历史图片 |
| 📢 多渠道推送 | 企业微信机器人、ntfy（浏览器/App）、邮件，可同时启用 |

## 目录结构

```
manchester-united-pulse/
├── index.html              # 历史资料展示页（浏览器直接打开）
├── assets/                 # 真实图片素材
├── data/
│   ├── history.json        # 曼联历史资料数据
│   └── sample_news.json    # 离线演示用新闻
├── src/
│   ├── main.py             # 主程序（编排/去重/组装消息）
│   ├── news.py             # 新闻抓取
│   ├── matches.py          # 比赛数据
│   ├── notifier.py         # 推送渠道
├── .github/workflows/push.yml  # 定时任务
├── config.example.json     # 配置模板
└── requirements.txt
```

## 本地运行（先看效果）

```bash
cd manchester-united-pulse
pip install -r requirements.txt
cp config.example.json config.json
python src/main.py
```

默认是**演示模式**，会在 `output/` 生成消息快照并在控制台打印；用浏览器打开 `index.html` 查看资料库。

## 正式部署（GitHub Actions 定时推送）

1. **Fork/上传本项目到你的 GitHub 仓库。**

2. **配置 Secrets**（仓库 → Settings → Secrets and variables → Actions → New repository secret）：

   | Secret 名 | 说明 | 必填 |
   |---|---|---|
   | `WECOM_WEBHOOK` | 企业微信群机器人 Webhook 地址 | 三选一 |
   | `NTFY_TOPIC` | ntfy 主题名（自定义一串字符） | 三选一 |
   | `EMAIL_SENDER` | 发件邮箱 | 邮件需填 |
   | `EMAIL_PASSWORD` | 邮箱 SMTP 授权码（非登录密码） | 邮件需填 |
   | `EMAIL_RECEIVERS` | 收件邮箱，多个用逗号分隔 | 邮件需填 |
   | `SMTP_HOST` / `SMTP_PORT` | SMTP 服务器，默认 smtp.qq.com:465 | 可选 |
   | `API_FOOTBALL_KEY` | API-FOOTBALL 免费 key（赛程战报） | 可选 |

3. **开启 Actions 读写权限**：Settings → Actions → General → Workflow permissions，选择 **Read and write permissions**（用于保存去重记录）。

4. **触发测试**：Actions 页面 → 选择「曼联消息定时推送」→ Run workflow。

5. 默认**每天北京时间 08:00 推送 1 次**（UTC 00:00），可在 `.github/workflows/push.yml` 的 `cron` 中调整。

### 时效与相关性筛选（默认已开启）

- **只保留 24 小时内**发布的新闻/赛前内容（`max_age_hours: 24`），推送里会标注 `12-27 02:15·6小时前` 这样的发布时间，方便一眼判断新旧。
- **相关性硬过滤**：标题或来源媒体名必须明确出现曼联（曼联/红魔/老特拉福德/Manchester United/Man Utd 等），只是正文顺带提到曼联的新闻不推。
- **剔除旧闻与竞彩垃圾**：标题含「回顾 / 盘点 / 重温 / 周年 / 昔日 / 赔率 / 竞彩 / 预测比分」等一律不推，即使 RSS 时间是新的。
- **原文时间二次核验**：会打开原文页面读取其声明的发布时间，若原文其实早于截止线（旧文被 Google 重新收录），直接剔除。
- 若当天筛完没有任何合格内容，则**不推送空消息**（GitHub Actions 日志里会显示"没有符合时效与相关性要求的新消息"）。

## 推送渠道配置说明

- **企业微信**：群聊 → 右上角设置 → 群机器人 → 添加 → 复制 Webhook 地址。
- **ntfy**：手机安装 ntfy App 或浏览器打开 `ntfy.sh`，订阅一个自定义主题名（如 `mutd-news-yourname`），把该主题名填入 `NTFY_TOPIC`。无需注册。
- **邮件**：以 QQ 邮箱为例，在设置→账户开启 SMTP 并生成授权码（16 位），填入 `EMAIL_PASSWORD`。

## 调整推送频率（cron 示例）

```yaml
- cron: '0 0 * * *'      # 每天北京时间 08:00（UTC 00:00）——当前使用
- cron: '0 8,20 * * *'   # 每天北京时间 16:00、次日 04:00（UTC，北京时间减 8）
- cron: '0 0,12 * * *'   # 每天北京时间 08:00、20:00
```

## 数据来源与免责声明

- 新闻：Google News RSS；比赛数据：API-FOOTBALL。
- 历史资料：维基百科；图片：Wikimedia Commons（遵循对应许可）。
- 本项目仅供个人学习与信息聚合使用，请遵守各数据源的使用条款。

## 选型说明（为什么这样做）

GitHub 上有一些现成的曼联机器人（如 Manchester United Twitter-Bot、gptfoot），但它们大多只推送到 Twitter/Telegram/Discord，且不含资料库。本项目按你的需求做了整合：覆盖**企微 + 浏览器/邮件**渠道，并把**新闻 + 战报 + 历史资料图库**合并到一个方案里。
