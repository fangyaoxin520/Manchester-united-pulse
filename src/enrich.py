"""内容增强：解码 Google News 链接为真实原文地址，并抓取正文摘要。

ntfy 推送限制正文 4096 bytes，且默认不渲染 Markdown；
本模块让每条新闻都带上可点击的国内媒体原文链接 + 100 字左右的中文摘要。
"""
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

CST = timezone(timedelta(hours=8))


def _parse_dt_to_ts(value):
    """把页面里的各种日期字符串解析为 UTC 时间戳；失败或离谱返回 0。"""
    if not value:
        return 0
    s = str(value).strip().strip("'\"")
    if not s:
        return 0
    if re.fullmatch(r"\d{10}", s):
        return int(s)
    if re.fullmatch(r"\d{13}", s):
        return int(s) // 1000
    s = s.replace("/", "-")
    s = re.sub(r"(\d{2}:\d{2}:\d{2})\.\d+", r"\1", s)  # 去掉毫秒
    s = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", s)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = None
    try:
        dt = datetime.fromisoformat(s)
    except Exception:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y年%m月%d日 %H:%M:%S", "%Y年%m月%d日 %H:%M", "%Y年%m月%d日"):
            try:
                dt = datetime.strptime(s[:19], fmt)
                break
            except Exception:
                dt = None
    if dt is None:
        return 0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CST)  # 国内媒体未标时区时按北京时间理解
    ts = int(dt.timestamp())
    return ts if 946684800 < ts < 4102444800 else 0


def extract_page_publish_ts(soup):
    """从原文页的 meta / JSON-LD / <time> 里读取文章声明的发布时间。"""
    candidates = []
    for key in (
        "article:published_time", "og:published_time", "og:release_date",
        "pubdate", "publishdate", "publish_date", "parsely-pub-date",
        "weibo:article:create_at",
    ):
        tag = soup.find("meta", attrs={"property": key}) or soup.find("meta", attrs={"name": key})
        if tag and tag.get("content"):
            candidates.append(tag["content"])
    tag = soup.find("meta", attrs={"itemprop": "datePublished"})
    if tag and tag.get("content"):
        candidates.append(tag["content"])
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        txt = script.string or script.get_text() or ""
        for m in re.finditer(r'"datePublished"\s*:\s*"([^"]+)"', txt):
            candidates.append(m.group(1))
    for c in candidates:
        ts = _parse_dt_to_ts(c)
        if ts:
            return ts
    t = soup.find("time", attrs={"datetime": True})
    if t:
        return _parse_dt_to_ts(t["datetime"])
    return 0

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
    """抓原文页面正文前若干字作为摘要；同时读取页面声明的发布时间。

    返回 (excerpt, page_ts)；失败返回 ("", 0)。
    """
    if not url or "baidu.com" in url:
        return "", 0
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=6)
        if r.status_code != 200:
            return "", 0
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding or "utf-8"
        soup = BeautifulSoup(r.text, "html.parser")
        # 必须在删掉 <script> 之前读取 JSON-LD 里的发布时间
        page_ts = extract_page_publish_ts(soup)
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
            return text, page_ts
        # 在句号处收尾，避免截断半个词
        cut = text[:max_chars]
        for mark in ["。", "！", "？", "；"]:
            pos = cut.rfind(mark)
            if pos >= max_chars * 0.5:
                return cut[:pos + 1], page_ts
        return cut.rstrip("，,、：: ") + "…", page_ts
    except Exception:
        return "", 0


def enrich_one(item, max_chars=95):
    """给单条新闻补 real_url、excerpt 与原文页声明的发布时间 page_ts。"""
    real = decode_google_news_url(item.get("link", ""))
    excerpt, page_ts = extract_excerpt(real, max_chars=max_chars) if real else ("", 0)
    item["real_url"] = real or search_url(item.get("title", ""))
    item["is_real_url"] = bool(real)
    item["excerpt"] = excerpt
    item["page_ts"] = page_ts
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
                it["page_ts"] = 0
                results[i] = it
    return results
