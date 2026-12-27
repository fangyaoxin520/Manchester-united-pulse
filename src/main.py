#!/usr/bin/env python3
"""曼联消息实时推送 - 主程序。

流程：
1. 读取配置
2. 抓取最新新闻（按真实时间排序 + 时效过滤）
3. 与已推送记录去重（稳定标题指纹 + guid）
4. 解码真实原文链接 + 抓正文摘要
5. 组装适合 ntfy 的 Markdown 消息（<=4KB）
6. 推送到所有配置渠道；成功后才记录已推送
"""
import os
import sys
import json
import time
from datetime import datetime, timezone, timedelta

# GitHub Actions 服务器是 UTC 时区；所有展示时间统一按北京时间（UTC+8）
CST = timezone(timedelta(hours=8))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from news import fetch_news, fetch_prematch
from enrich import enrich_items, search_url
from notifier import push_all

CONFIG_PATH = os.path.join(ROOT, "config.json")
SENT_PATH = os.path.join(ROOT, "data", "sent.json")
OUTPUT_DIR = os.path.join(ROOT, "output")
MAX_SENT = 2000          # 有序保留最近 2000 条去重记录
NTFY_BYTE_LIMIT = 3800   # ntfy 正文上限 4096 bytes，留安全余量


def load_config():
    if not os.path.exists(CONFIG_PATH):
        print("[main] 未找到 config.json，请从 config.example.json 复制并填写。")
        sys.exit(1)
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_sent():
    if os.path.exists(SENT_PATH):
        try:
            with open(SENT_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return list(data)
        except Exception:
            pass
    return []


def save_sent(items):
    os.makedirs(os.path.dirname(SENT_PATH), exist_ok=True)
    # 有序列表 FIFO 截断：避免 set 随机截断导致旧记录丢失、新闻重复推送
    ordered = list(dict.fromkeys(items))[-MAX_SENT:]
    with open(SENT_PATH, "w", encoding="utf-8") as f:
        json.dump(ordered, f, ensure_ascii=False)


def seen_keys(item):
    """一条新闻可用于去重的稳定标识（任一命中即视为已推过）。"""
    return [k for k in (item.get("fingerprint"), item.get("guid"), item.get("link")) if k]


def is_seen(item, sent_set):
    return any(k in sent_set for k in seen_keys(item))


def md_link(title, url):
    safe_url = (url or "").replace(" ", "%20").replace("(", "%28").replace(")", "%29")
    return f"[{title}]({safe_url})"


def dot_time(ts):
    if not ts:
        return ""
    return datetime.fromtimestamp(ts, CST).strftime("%m-%d %H:%M")


def rel_time(ts):
    """相对现在的时间差，让推送里一眼能看出这条消息有多新。"""
    if not ts:
        return ""
    diff = max(0, time.time() - ts)
    if diff < 3600:
        return f"{max(1, int(diff // 60))}分钟前"
    if diff < 86400:
        return f"{int(diff // 3600)}小时前"
    return f"{int(diff // 86400)}天前"


def time_label(ts):
    if not ts:
        return ""
    return f"{dot_time(ts)}·{rel_time(ts)}"


def drop_stale_by_page(items, max_age_hours, label="新闻"):
    """用原文页面自己声明的发布时间二次核验：页面发布时间已超窗的直接剔除。

    Google News 偶尔会把旧文章重新收录，其 RSS 时间看着新、但原文页发布时间是旧的；
    只要页面能读到可信的发布时间且早于截止线，就判定为过期内容。
    """
    cutoff = time.time() - max_age_hours * 3600
    kept = []
    for n in items:
        pt = n.get("page_ts") or 0
        if pt and pt < cutoff:
            print(
                f"[main] 剔除过期{label}（原文发布于 {dot_time(pt)}，超过 {max_age_hours} 小时）: "
                f"{(n.get('title') or '')[:30]}"
            )
            continue
        kept.append(n)
    return kept


def build_news_section(news_items, with_excerpt=True, excerpt_chars=95):
    lines = []
    for i, n in enumerate(news_items, 1):
        url = n.get("real_url") or search_url(n.get("title", ""))
        head = f"**{i}. {n['title']}**"
        meta = " · ".join(x for x in (n.get("source"), time_label(n.get("ts", 0))) if x)
        if meta:
            head += f"  `{meta}`"
        lines.append(head)
        if with_excerpt and n.get("excerpt"):
            ex = n["excerpt"]
            if excerpt_chars and len(ex) > excerpt_chars:
                ex = ex[:excerpt_chars].rstrip("，,、：: ") + "…"
            lines.append(ex)
        lines.append(md_link("🔗 查看原文", url))
        lines.append("")
    return "\n".join(lines).rstrip()


def build_markdown(config, news_items, match_info, is_demo, is_sample=False, prematch=None, excerpt_chars=95):
    now = datetime.now(CST).strftime("%m-%d %H:%M")
    title = "🔴 曼联消息速递"
    parts = [f"# {title}", f"更新时间：{now}", ""]
    if is_demo:
        parts.append("> ⚠️ 演示模式：结果仅保存到本地。")
        parts.append("")
    if is_sample:
        parts.append("> ℹ️ 示例新闻（用于预览效果）。")
        parts.append("")
    if match_info:
        parts.append("## ⚽ 赛程 / 战报")
        parts.append(match_info)
        parts.append("")
    if prematch:
        if prematch.get("发布会"):
            parts.append("## 🎙️ 赛前发布会")
            for i, n in enumerate(prematch["发布会"], 1):
                parts.append(f"{i}. {md_link(n['title'], n.get('real_url') or search_url(n['title']))}")
            parts.append("")
        if prematch.get("赛前分析"):
            parts.append("## 📊 赛前分析 / 前瞻")
            for i, n in enumerate(prematch["赛前分析"], 1):
                parts.append(f"{i}. {md_link(n['title'], n.get('real_url') or search_url(n['title']))}")
            parts.append("")
    if news_items:
        parts.append("## 📰 最新消息")
        parts.append(build_news_section(news_items, with_excerpt=True, excerpt_chars=excerpt_chars))
        parts.append("")
    return title, "\n".join(parts).rstrip()


def fit_message(config, news_items, match_info, is_demo, is_sample, prematch, byte_limit=NTFY_BYTE_LIMIT):
    """按 ntfy 字节上限自动裁剪条数/摘要长度，保证整条作为通知送达而非附件。"""
    for excerpt_chars in (95, 60, 0):
        n = len(news_items)
        while True:
            title, text = build_markdown(
                config, news_items[:n], match_info, is_demo, is_sample, prematch,
                excerpt_chars=excerpt_chars,
            )
            if len(text.encode("utf-8")) <= byte_limit or n == 0:
                return title, text
            n -= 1


def build_html(title, markdown_text, news_items):
    """把消息转成适合邮件的简单 HTML。"""
    cards = "".join(
        f'<li style="margin-bottom:12px"><a href="{n.get("real_url") or search_url(n["title"])}" '
        f'style="color:#c00;text-decoration:none">{n["title"]}</a>'
        + (f'<div style="color:#555;font-size:13px">{n["excerpt"]}</div>' if n.get("excerpt") else "")
        + "</li>"
        for n in news_items
    )
    return f"""<div style="font-family:Arial,'Microsoft YaHei',sans-serif;max-width:600px;margin:auto">
    <h2 style="color:#c00">{title}</h2>
    <pre style="white-space:pre-wrap;font-family:inherit;color:#333">{markdown_text}</pre>
    <hr><h3>新闻链接</h3><ul>{cards}</ul></div>"""


def main():
    config = load_config()
    sent_list = load_sent()
    sent = set(sent_list)
    is_demo = config.get("demo_mode", True)
    max_age_hours = config.get("max_age_hours", 24)
    prematch_max_age = config.get("prematch_max_age_hours", 30)
    enrich_enabled = config.get("enrich_enabled", True)

    # 1. 抓取新闻（真实时间排序 + 时效过滤）
    print("[main] 正在抓取最新新闻...")
    raw_news = fetch_news(
        config.get("news_sources", []),
        max(config.get("max_news_per_run", 6) + 6, 12),
        max_age_hours=max_age_hours,
    )
    is_sample = False
    if not raw_news and is_demo:
        sample_path = os.path.join(ROOT, "data", "sample_news.json")
        if os.path.exists(sample_path):
            with open(sample_path, "r", encoding="utf-8") as f:
                raw_news = json.load(f)
            is_sample = True
            print("[main] 实时源不可用，使用示例新闻数据（仅用于演示）")
    new_items = [n for n in raw_news if not is_seen(n, sent)][:config.get("max_news_per_run", 6)]
    print(f"[main] 近期新闻 {len(raw_news)} 条，去重后新消息 {len(new_items)} 条")

    # 2a. 赛前内容（发布会/分析）：先查下一场对手，只推针对该对手的内容（防旧文混入）
    prematch = None
    if config.get("prematch_enabled", True):
        opp_terms = None
        try:
            from fixtures import get_next_match
            nm = get_next_match()
            if nm and nm.get("days_until", 99) <= 5:
                opp_terms = nm["terms"]
                print(f"[main] 下一场对手: {nm['opponent_en']}（北京时间 {nm['kickoff_cst']}，{nm['days_until']:.1f} 天后）")
            elif nm:
                print(f"[main] 下一场对手 {nm['opponent_en']} 还有 {nm['days_until']:.1f} 天，赛前板块暂不推送")
            else:
                print("[main] 近期无比赛，跳过赛前板块")
        except Exception as e:
            print(f"[main] 赛程查询失败，跳过赛前板块: {e}")
        if opp_terms:
            raw_pre = fetch_prematch(
                config.get("prematch_each", 3), max_age_hours=prematch_max_age, opponent_terms=opp_terms
            )
            prematch = {}
            for label, items in raw_pre.items():
                fresh = [n for n in items if not is_seen(n, sent)]
                if fresh:
                    prematch[label] = fresh
            if not prematch:
                prematch = None
            else:
                print("[main] 赛前内容: " + ", ".join(f"{k} {len(v)}条" for k, v in prematch.items()))

    # 2b. 比赛数据（可选）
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

    # 3. 内容增强：解码真实原文链接 + 抓摘要
    if enrich_enabled and (new_items or prematch):
        print("[main] 正在解码原文链接并提取摘要...")
        groups = [new_items] + (list(prematch.values()) if prematch else [])
        for group in groups:
            enriched = enrich_items(group)
            group[:] = enriched
        real_cnt = sum(1 for n in new_items if n.get("is_real_url"))
        abs_cnt = sum(1 for n in new_items if n.get("excerpt"))
        print(f"[main] 原文链接 {real_cnt}/{len(new_items)} 条，摘要 {abs_cnt}/{len(new_items)} 条")

        # 3b. 用原文页自己声明的发布时间再核验一次，剔除"RSS 时间新、原文其实旧"的过期内容
        if new_items:
            new_items[:] = drop_stale_by_page(new_items, max_age_hours, "新闻")
        if prematch:
            for label in list(prematch.keys()):
                kept = drop_stale_by_page(prematch[label], prematch_max_age, f"赛前{label}")
                if kept:
                    prematch[label] = kept
                else:
                    del prematch[label]
            if not prematch:
                prematch = None
        print(f"[main] 时效二次核验后：新闻 {len(new_items)} 条"
              + (f"，赛前内容 {', '.join(f'{k} {len(v)}条' for k, v in prematch.items())}" if prematch else ""))

    # 没有任何符合时效/相关性的新内容时，不推送空消息
    if not new_items and not prematch and not match_info:
        print("[main] 没有符合时效与相关性要求的新消息，本次不推送")
        return

    # 4. 组装消息（自动适应 4KB 限制）
    title, markdown_text = fit_message(config, new_items, match_info, is_demo, is_sample, prematch)
    html_body = build_html(title, markdown_text, new_items)
    print(f"[main] 消息大小: {len(markdown_text.encode('utf-8'))} bytes")

    # 5. 推送
    to_mark = new_items + [n for items in (prematch.values() if prematch else []) for n in items]
    if is_demo:
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        out_file = os.path.join(OUTPUT_DIR, f"digest_{datetime.now(CST):%Y%m%d_%H%M}.md")
        with open(out_file, "w", encoding="utf-8") as f:
            f.write(markdown_text)
        print(f"[main] 演示模式：结果已写入 {out_file}")
        print("\n" + "=" * 50 + "\n" + markdown_text + "\n" + "=" * 50)
        pushed = ["demo"]
    else:
        pushed = push_all(config, title, markdown_text, html_body)
        print(f"[main] 已推送渠道: {pushed or '无（请检查配置）'}")

    # 6. 仅推送成功才记录去重（避免推送失败导致消息永久丢失）
    if pushed:
        for n in to_mark:
            for k in seen_keys(n):
                sent_list.append(k)
        save_sent(sent_list)
    else:
        print("[main] 推送未成功，本次不写入去重记录，下次会重试")


if __name__ == "__main__":
    main()
