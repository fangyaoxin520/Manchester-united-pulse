"""诊断：打印实际抓取新闻的时间分布与时区。"""
import time
from datetime import datetime, timezone, timedelta
import feedparser
from news import clean_title, entry_timestamp

CST = timezone(timedelta(hours=8))
NOW = datetime.now(CST)
print("当前北京时间:", NOW.strftime("%Y-%m-%d %H:%M:%S"))
print("服务器本地时间:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

urls = [
    "https://news.google.com/rss/search?q=%E6%9B%BC%E8%81%94&hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
    "https://news.google.com/rss/search?q=%E6%9B%BC%E8%81%94%20%E8%B6%B3%E7%90%83&hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
    "https://news.google.com/rss/search?q=%E6%9B%BC%E8%81%94%20%E8%B5%9B%E5%89%8D%E5%8F%91%E5%B8%83%E4%BC%9A&hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
]
for u in urls:
    print("\n=== URL:", u[:80], "===")
    try:
        f = feedparser.parse(u)
    except Exception as e:
        print("失败:", e)
        continue
    print("条目数:", len(f.entries))
    for e in f.entries[:12]:
        ts = entry_timestamp(e)
        pub = getattr(e, "published", "")
        if ts:
            cst = datetime.fromtimestamp(ts, CST).strftime("%m-%d %H:%M")
            hrs = (time.time() - ts) / 3600
        else:
            cst = "无时间戳"
            hrs = -1
        print(f"  [{cst}] ({hrs:5.1f}h前) pub={pub[:32]:32s} | {clean_title(e.title)[:55]}")
