"""诊断2：测试免费赛程接口 + 赛前发布会/分析中文新闻源。"""
import re
import requests
import feedparser

print("===== 1) ESPN 免费赛程接口（试） =====")
for url in [
    "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/teams/361/schedule",
]:
    try:
        r = requests.get(url, timeout=20)
        print("HTTP", r.status_code, "size", len(r.content))
        d = r.json()
        events = d.get("season", {}).get("events", []) or d.get("events", [])
        print("赛事数:", len(events))
        for ev in events[:4]:
            nm = ev.get("name", "")
            date = ev.get("date", "")
            print("  ", date, "|", nm)
    except Exception as e:
        print("失败:", type(e).__name__, str(e)[:150])

print("\n===== 2) 赛前发布会/分析 中文源 =====")
queries = [
    ("发布会", "曼联%20赛前发布会"),
    ("分析", "曼联%20赛前分析"),
    ("前瞻", "曼联%20前瞻"),
    ("首发", "曼联%20首发"),
]
for label, q in queries:
    url = f"https://news.google.com/rss/search?q={q}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
    try:
        feed = feedparser.parse(url)
        print(f"\n[{label}] 条目数: {len(feed.entries)}")
        for e in feed.entries[:3]:
            t = e.get("title", "")
            t = re.sub(r"\s+-\s+[^-]{1,20}$", "", t)
            if "|" in t:
                t = t.split("|")[0]
            print("  -", t[:80])
    except Exception as e:
        print(f"[{label}] 失败:", type(e).__name__, str(e)[:120])
