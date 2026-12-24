"""诊断：打印赛前分析/发布会源的原始条目（不过滤），看真实时间与来源。"""
import calendar
import time
from datetime import datetime, timezone, timedelta
import feedparser
from news import clean_title, entry_timestamp
from enrich import decode_google_news_url

CST = timezone(timedelta(hours=8))
now_ts = time.time()

groups = {
    "发布会": ["曼联%20赛前发布会", "曼联%20主帅%20发布会"],
    "赛前分析": ["曼联%20前瞻", "曼联%20赛前分析%20首发"],
}
for label, queries in groups.items():
    print(f"\n########## {label} ##########")
    for q in queries:
        url = f"https://news.google.com/rss/search?q={q}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
        f = feedparser.parse(url)
        print(f"\n=== 查询 {q} | 条目 {len(f.entries)} ===")
        for e in f.entries[:15]:
            ts = entry_timestamp(e)
            src = getattr(getattr(e, "source", None), "title", "") or ""
            if ts:
                cst = datetime.fromtimestamp(ts, CST).strftime("%m-%d %H:%M")
                hrs = (now_ts - ts) / 3600
            else:
                cst, hrs = "无", 9999
            title = clean_title(e.title, src)
            flag = "✓" if hrs <= 30 else "✗旧"
            print(f"  [{flag}] {cst} ({hrs:6.1f}h前) 源={src[:12]:12s} | {title[:60]}")
            if hrs <= 30 and ("水晶宫" in title or "预测" in title or "前瞻" in title):
                real = decode_google_news_url(e.link)
                print(f"        解码原文 -> {real[:160]}")
