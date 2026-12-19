"""新闻抓取模块：从 Google News RSS 抓取曼联相关新闻。"""
import re
import feedparser
from datetime import datetime, timezone


def clean_title(title, source=""):
    """去掉标题末尾的 ' - 来源名' 后缀，让推送更简洁可读。"""
    if not title:
        return title
    # Google News 标题格式通常是 "新闻标题 - 来源名"
    cleaned = re.sub(r"\s+-\s+[^-]{1,20}$", "", title)
    # 去掉 HTML 实体（如 &nbsp;）
    cleaned = cleaned.replace("&nbsp;", " ").strip()
    return cleaned or title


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
                "title": clean_title(title, source),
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
