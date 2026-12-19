"""诊断脚本：打印各新闻源实际返回的标题和摘要（临时用）。"""
import feedparser

urls = [
    ("中文源", "https://news.google.com/rss/search?q=%E6%9B%BC%E8%81%94&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"),
    ("英文源", "https://news.google.com/rss/search?q=Manchester+United&hl=en-US&gl=US&ceid=US:en"),
    ("中文源2", "https://news.google.com/rss/search?q=%E6%9B%BC%E8%81%94%20%E8%B6%B3%E7%90%83&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"),
]

for name, url in urls:
    print(f"\n===== {name}: {url} =====")
    try:
        feed = feedparser.parse(url)
        print(f"条目数: {len(feed.entries)}")
        for i, e in enumerate(feed.entries[:5], 1):
            title = e.get("title", "")
            desc = e.get("description", "")
            src = getattr(getattr(e, "source", None), "title", "")
            # 粗略去 HTML 标签
            import re
            desc_plain = re.sub(r"<[^>]+>", " ", desc)
            desc_plain = re.sub(r"\s+", " ", desc_plain).strip()
            print(f"\n[{i}] 标题: {title}")
            print(f"    来源: {src}")
            print(f"    摘要: {desc_plain[:300]}")
    except Exception as ex:
        print(f"抓取失败: {ex}")
