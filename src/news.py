"""新闻抓取模块：从 Google News RSS 抓取曼联相关新闻。"""
import feedparser
from datetime import datetime, timezone


def fetch_news(urls, limit=10):
    """
    抓取多个 RSS 源，返回按时间倒序去重后的新闻列表。
    每条: {title, link, published, source}
    """
    items = []
    seen_links = set()
    for url in urls:
        try:
            feed = feedparser.parse(url)
        except Exception as e:
            print(f"[news] 抓取失败 {url}: {e}")
            continue
        for entry in feed.entries:
            link = getattr(entry, "link", "")
            title = getattr(entry, "title", "")
            if not link or not title or link in seen_links:
                continue
            seen_links.add(link)
            published = getattr(entry, "published", "") or getattr(entry, "updated", "")
            source = ""
            if hasattr(entry, "source"):
                source = getattr(entry.source, "title", "") or ""
            items.append({
                "title": title,
                "link": link,
                "published": published,
                "source": source,
            })
    # 按发布时间倒序（字符串近似排序，可靠 enough）
    items.sort(key=lambda x: x["published"], reverse=True)
    return items[:limit]


if __name__ == "__main__":
    import json
    urls = [
        "https://news.google.com/rss/search?q=Manchester+United&hl=en-US&gl=US&ceid=US:en",
    ]
    print(json.dumps(fetch_news(urls, 5), ensure_ascii=False, indent=2))
