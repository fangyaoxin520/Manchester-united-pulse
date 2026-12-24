"""内容增强：解码 Google News 链接为真实原文地址，并抓取正文摘要。

ntfy 推送限制正文 4096 bytes，且默认不渲染 Markdown；
本模块让每条新闻都带上可点击的国内媒体原文链接 + 100 字左右的中文摘要。
"""
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def search_url(title):
    """解码失败时的兜底：百度搜索该标题，手机上一定能打开并找到原文。"""
    return "https://www.baidu.com/s?wd=" + quote(title or "")


def decode_google_news_url(link):
    """把 news.google.com/rss/articles/CBMi... 解码为媒体真实 URL。"""
    if not link or "news.google.com" not in link:
        return link or ""
    try:
        from googlenewsdecoder import gnewsdecoder
        res = gnewsdecoder(link, interval=None, timeout=8)
        if isinstance(res, dict) and res.get("success") and res.get("decoded_url"):
            url = res["decoded_url"]
            # 避免解析回 Google 自身链接
            if url and "news.google.com" not in url:
                return url
    except Exception as e:
        print(f"[enrich] 链接解码失败: {type(e).__name__} {str(e)[:80]}")
    return ""


def extract_excerpt(url, max_chars=95):
    """抓原文页面正文前若干字作为摘要；失败返回空串。"""
    if not url or "baidu.com" in url:
        return ""
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=6)
        if r.status_code != 200:
            return ""
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding or "utf-8"
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        # 优先正文容器
        container = None
        for sel in ["article", ".article-content", "#artibody", ".post-content",
                    ".content", "#content", ".news_content", ".text"]:
            container = soup.select_one(sel)
            if container and len(container.get_text(strip=True)) > 40:
                break
            container = None
        paras = (container or soup).find_all("p")
        parts = []
        for p in paras:
            t = re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
            if len(t) < 12:
                continue
            if any(k in t for k in ["责任编辑", "点击查看", "相关阅读", "版权声明", "转载请注明"]):
                continue
            parts.append(t)
            if sum(len(x) for x in parts) >= max_chars:
                break
        text = " ".join(parts) if parts else re.sub(r"\s+", " ", (container or soup).get_text(" ", strip=True))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) <= max_chars:
            return text
        # 在句号处收尾，避免截断半个词
        cut = text[:max_chars]
        for mark in ["。", "！", "？", "；"]:
            pos = cut.rfind(mark)
            if pos >= max_chars * 0.5:
                return cut[:pos + 1]
        return cut.rstrip("，,、：: ") + "…"
    except Exception:
        return ""


def enrich_one(item, max_chars=95):
    """给单条新闻补 real_url 与 excerpt。"""
    real = decode_google_news_url(item.get("link", ""))
    excerpt = extract_excerpt(real, max_chars=max_chars) if real else ""
    item["real_url"] = real or search_url(item.get("title", ""))
    item["is_real_url"] = bool(real)
    item["excerpt"] = excerpt
    return item


def enrich_items(items, max_chars=95, max_workers=4):
    """并行增强一批新闻，保持原有顺序，单条失败不影响整体。"""
    if not items:
        return items
    results = [None] * len(items)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(enrich_one, it, max_chars): i for i, it in enumerate(items)}
        for fut in as_completed(futures):
            i = futures[fut]
            try:
                results[i] = fut.result()
            except Exception as e:
                it = items[i]
                it["real_url"] = search_url(it.get("title", ""))
                it["is_real_url"] = False
                it["excerpt"] = ""
                results[i] = it
    return results
