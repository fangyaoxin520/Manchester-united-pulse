#!/usr/bin/env python3
"""曼联消息实时推送 - 主程序。

流程：
1. 读取配置
2. 抓取新闻（+ 可选比赛数据）
3. 与已推送记录去重
4. 组装 Markdown / HTML 消息
5. 推送到所有配置渠道；demo 模式写入本地 output/
"""
import os
import sys
import json
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from news import fetch_news, fetch_prematch
from notifier import push_all

CONFIG_PATH = os.path.join(ROOT, "config.json")
SENT_PATH = os.path.join(ROOT, "data", "sent.json")
OUTPUT_DIR = os.path.join(ROOT, "output")


def load_config():
    if not os.path.exists(CONFIG_PATH):
        print("[main] 未找到 config.json，请从 config.example.json 复制并填写。")
        sys.exit(1)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_sent():
    if os.path.exists(SENT_PATH):
        with open(SENT_PATH, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_sent(sent):
    os.makedirs(os.path.dirname(SENT_PATH), exist_ok=True)
    # 只保留最近 500 条，避免无限增长
    items = list(sent)[-500:]
    with open(SENT_PATH, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def build_news_section(news_items):
    lines = []
    for i, n in enumerate(news_items, 1):
        # 标题已含来源（如"... - 新浪网"），这里不再重复加，也不放打不开的跳转链接
        lines.append(f"{i}. {n['title']}")
    return "\n".join(lines)


def build_markdown(config, news_items, match_info, is_demo, is_sample=False, prematch=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    title = "🔴 曼联消息速递"
    parts = [f"# {title}", f"> 更新时间：{now}", ""]
    if is_demo:
        parts.append("> ⚠️ 当前为**演示模式**（未配置推送渠道），结果仅保存到本地。")
        parts.append("")
    if is_sample:
        parts.append("> ℹ️ 以下为**示例新闻**（2026-12-18 采集，用于预览效果）；正式运行请配置推送渠道后自动抓取实时新闻。")
        parts.append("")
    if match_info:
        parts.append("## ⚽ 赛程 / 战报")
        parts.append(match_info)
        parts.append("")
    if prematch:
        if prematch.get("发布会"):
            parts.append("## 🎙️ 赛前发布会")
            for i, n in enumerate(prematch["发布会"], 1):
                parts.append(f"{i}. {n['title']}")
            parts.append("")
        if prematch.get("赛前分析"):
            parts.append("## 📊 赛前分析 / 前瞻")
            for i, n in enumerate(prematch["赛前分析"], 1):
                parts.append(f"{i}. {n['title']}")
            parts.append("")
    if news_items:
        parts.append("## 📰 最新新闻")
        parts.append(build_news_section(news_items))
        parts.append("")
    parts.append("—— 数据来源：Google News / API-FOOTBALL")
    return title, "\n".join(parts)


def build_html(title, markdown_text, news_items):
    """把消息转成适合邮件的简单 HTML。"""
    cards = "".join(
        f'<li style="margin-bottom:12px"><a href="{n["link"]}" style="color:#c00;text-decoration:none">{n["title"]}</a>'
        + (f'<span style="color:#888"> · {n["source"]}</span>' if n.get("source") else "")
        + "</li>"
        for n in news_items
    )
    return f"""<div style="font-family:Arial,'Microsoft YaHei',sans-serif;max-width:600px;margin:auto">
    <h2 style="color:#c00">{title}</h2>
    <pre style="white-space:pre-wrap;font-family:inherit;color:#333">{markdown_text}</pre>
    <hr><h3>新闻链接</h3><ul>{cards}</ul></div>"""


def main():
    config = load_config()
    sent = load_sent()
    is_demo = config.get("demo_mode", True)

    # 1. 抓取新闻
    print("[main] 正在抓取新闻...")
    raw_news = fetch_news(config.get("news_sources", []), config.get("max_news_per_run", 10))
    is_sample = False
    if not raw_news and is_demo:
        # 演示环境（如无外网沙箱）抓取失败时，回退到采集的示例新闻，便于预览效果
        sample_path = os.path.join(ROOT, "data", "sample_news.json")
        if os.path.exists(sample_path):
            with open(sample_path, "r", encoding="utf-8") as f:
                raw_news = json.load(f)
            is_sample = True
            print("[main] 实时源不可用，使用示例新闻数据（仅用于演示）")
    new_items = [n for n in raw_news if n["link"] not in sent]
    print(f"[main] 共 {len(raw_news)} 条，新消息 {len(new_items)} 条")

    # 2a. 抓取赛前内容（发布会/分析），按已推送记录去重
    prematch = None
    if config.get("prematch_enabled", True):
        raw_pre = fetch_prematch(config.get("prematch_each", 3))
        prematch = {}
        for label, items in raw_pre.items():
            fresh = [n for n in items if n["link"] not in sent]
            if fresh:
                prematch[label] = fresh
                for n in fresh:
                    sent.add(n["link"])
        if not prematch:
            prematch = None
        else:
            print(f"[main] 赛前内容: " + ", ".join(f"{k} {len(v)}条" for k, v in prematch.items()))

    # 2b. 抓取比赛数据（可选）
    match_info = ""
    af = config.get("api_football", {})
    if af.get("enabled") and af.get("api_key"):
        try:
            from matches import get_next_fixtures, get_last_results
            nexts = get_next_fixtures(af["api_key"])
            lasts = get_last_results(af["api_key"])
            lines = []
            for f in lasts:
                lines.append(f"- 完赛：{f['home']} {f['home_goals']}-{f['away_goals']} {f['away']}")
            for f in nexts:
                lines.append(f"- 即将：{f['home']} vs {f['away']}（{f['date'][:16]}）")
            match_info = "\n".join(lines)
        except Exception as e:
            print(f"[main] 比赛数据抓取失败: {e}")

    # 3. 组装消息
    title, markdown_text = build_markdown(config, new_items, match_info, is_demo, is_sample, prematch)
    html_body = build_html(title, markdown_text, new_items)

    # 4. 推送
    if is_demo:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        out_file = os.path.join(OUTPUT_DIR, f"digest_{datetime.now():%Y%m%d_%H%M}.md")
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(markdown_text)
        print(f"[main] 演示模式：结果已写入 {out_file}")
        print("\n" + "=" * 50 + "\n" + markdown_text + "\n" + "=" * 50)
    else:
        pushed = push_all(config, title, markdown_text, html_body)
        print(f"[main] 已推送渠道: {pushed or '无（请检查配置）'}")

    # 5. 记录已推送
    for n in new_items:
        sent.add(n["link"])
    save_sent(sent)


if __name__ == "__main__":
    main()
