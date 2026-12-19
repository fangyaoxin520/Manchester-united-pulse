"""新闻抓取模块：从 Google News RSS 抓取曼联相关新闻。"""
import re
import feedparser
from datetime import datetime, timezone


def clean_title(title, source=""):
    """清洗标题：去掉来源后缀和 SEO 关键词堆砌，让推送简洁可读。"""
    if not title:
        return title
    cleaned = title
    # 1) 去掉末尾 " - 来源名"（Google News 格式），最多去两层
    for _ in range(2):
        cleaned = re.sub(r"\s+-\s+[^-]{1,20}$", "", cleaned)
    # 2) 新浪系标题常带 "|关键词1|关键词2_来源" 堆砌，只保留第一段
    if "|" in cleaned:
        cleaned = cleaned.split("|")[0]
    cleaned = re.sub(r"_[^_]{1,20}$", "", cleaned)  # 去掉尾部 _新浪新闻 之类
    # 3) 去掉 HTML 实体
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
