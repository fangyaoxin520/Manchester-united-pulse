"""新闻抓取模块：从 Google News RSS 抓取曼联相关中文新闻。"""
import calendar
import re
import time
import feedparser

# 曼联强相关词：标题（或来源媒体名）必须命中其一，避免"顺带提到曼联"的无关新闻混入
UNITED_RELEVANCE = re.compile(
    r"(曼联|曼聯|红魔|紅魔|曼彻斯特联|曼徹斯特聯|老特拉福德|梦剧场|夢劇場|"
    r"manchester\s+united|man\s+utd|man\s+united|mufc|old\s+trafford)",
    re.IGNORECASE,
)

# 旧闻回顾 / 竞彩预测类标题：即使时间戳是新的（搬运、重发、SEO 聚合）也不要
NEWS_BLACKLIST = re.compile(
    r"(竞彩|竞猜|赔率|盘口|让球|北单|胜负彩|专家方案|连红|彩票|投注|买球|博彩|比分预测|预测比分|"
    r"回顾|盘点|重温|纪念|周年|当年|昔日|往事|老照片|旧照|尘封|揭秘|鲜为人知)"
)


def _is_united_relevant(title, source=""):
    return bool(UNITED_RELEVANCE.search(title or "") or UNITED_RELEVANCE.search(source or ""))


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
    # 3) 去掉 HTML 实体和零宽字符
    cleaned = cleaned.replace("&nbsp;", " ").replace("\u200b", "").strip()
    return cleaned or title


def title_fingerprint(title):
    """归一化标题指纹：同一新闻的不同链接/转载变体也能被识别为重复。"""
    t = clean_title(title)
    t = re.sub(r"^\[?流言板\]?\s*", "", t)
    t = re.sub(r"[\s\W_]+", "", t, flags=re.UNICODE).lower()
    return t[:90]


def entry_timestamp(entry):
    """从 feedparser 条目取真实 UTC 时间戳；失败返回 0。"""
    tp = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
    if tp:
        try:
            return calendar.timegm(tp)
        except Exception:
            pass
    return 0


def _build_item(entry, max_age_hours, seen_guid, seen_fp, cutoff, united_only=False, blacklist=None):
    link = getattr(entry, "link", "")
    raw_title = getattr(entry, "title", "")
    if not link or not raw_title:
        return None
    guid = getattr(entry, "guid", "") or link
    source = getattr(getattr(entry, "source", None), "title", "") or ""
    title = clean_title(raw_title, source)
    # 过滤清洗后几乎无内容的垃圾条目（如只剩 "新浪网·" 的来源占位）
    core = re.sub(r"[\s\W_]+", "", title, flags=re.UNICODE)
    if len(core) < 4:
        return None
    src_core = re.sub(r"[\s\W_]+", "", source, flags=re.UNICODE)
    if src_core and core == src_core:
        return None
    # 相关性硬过滤：标题/来源必须明确提到曼联（不接受只在正文顺带提及的新闻）
    if united_only and not _is_united_relevant(title, source):
        return None
    # 旧闻回顾、竞彩预测等非新闻内容，即使时间是新的也剔除
    if blacklist and blacklist.search(title):
        return None
    fp = title_fingerprint(title)
    ts = entry_timestamp(entry)
    # 没有发布时间的条目不可信，直接丢弃
    if not ts:
        return None
    # 只保留近期新闻，避免 Google 按相关性混入旧文章
    if ts < cutoff:
        return None
    if guid in seen_guid or (fp and fp in seen_fp):
        return None
    seen_guid.add(guid)
    if fp:
        seen_fp.add(fp)
    return {
        "title": title,
        "link": link,
        "guid": guid,
        "fingerprint": fp,
        "published": getattr(entry, "published", "") or getattr(entry, "updated", ""),
        "ts": ts,
        "source": source,
    }


def fetch_news(urls, limit=10, max_age_hours=24):
    """
    抓取多个 RSS 源，按真实发布时间倒序去重后返回最新条目。
    每条: {title, link, guid, fingerprint, published, ts, source}
    """
    items = []
    seen_guid = set()
    seen_fp = set()
    cutoff = time.time() - max_age_hours * 3600
    for url in urls:
        try:
            feed = feedparser.parse(url)
        except Exception as e:
            print(f"[news] 抓取失败 {url}: {e}")
            continue
        for entry in feed.entries:
            item = _build_item(
                entry, max_age_hours, seen_guid, seen_fp, cutoff,
                united_only=True, blacklist=NEWS_BLACKLIST,
            )
            if item:
                items.append(item)
    # 用真实时间戳排序（不要用 RFC822 日期字符串排序，星期缩写会让顺序错乱）
    items.sort(key=lambda x: x["ts"], reverse=True)
    return items[:limit]


# 竞彩/预测类垃圾内容（常把过期比赛重新发布为"新文章"，需剔除）
PREMARKET_BLACKLIST = re.compile(
    r"(预测|竞彩|北单|赔率|怎么买|胜负彩|连红|专家方案|比分推荐|进球数预测|周[一二三四五六日天]\d{3})"
)


def _is_prematch_relevant(title, opponent_terms):
    """赛前内容必须针对下一场对手，且不是竞彩预测类垃圾。"""
    if PREMARKET_BLACKLIST.search(title or ""):
        return False
    if opponent_terms:
        low = (title or "").lower()
        if not any(t.lower() in low for t in opponent_terms if t):
            return False
    return True


def fetch_prematch(limit_each=3, max_age_hours=30, opponent_terms=None):
    """抓取针对下一场对手的赛前内容：发布会 / 赛前分析 / 首发前瞻（中文源）。

    opponent_terms: 下一场对手的中文/英文称呼列表；提供后只保留标题含该对手的条目，
    避免 Google News 按相关性返回过期对阵（如两周前水晶宫）的旧文。
    返回 dict: {"发布会": [...], "赛前分析": [...]}
    """
    groups = {
        "发布会": [
            "曼联%20赛前发布会",
            "曼联%20主帅%20发布会",
        ],
        "赛前分析": [
            "曼联%20前瞻",
            "曼联%20赛前分析%20首发",
        ],
    }
    result = {}
    cutoff = time.time() - max_age_hours * 3600
    for label, queries in groups.items():
        picked = []
        seen_guid = set()
        seen_fp = set()
        for q in queries:
            url = f"https://news.google.com/rss/search?q={q}&hl=zh-CN&gl=CN&ceid=CN:zh-Hans"
            try:
                feed = feedparser.parse(url)
            except Exception as e:
                print(f"[news] 赛前源抓取失败 {q}: {e}")
                continue
            for e in feed.entries:
                item = _build_item(e, max_age_hours, seen_guid, seen_fp, cutoff)
                if not item:
                    continue
                if not _is_prematch_relevant(item["title"], opponent_terms):
                    continue
                picked.append(item)
        picked.sort(key=lambda x: x["ts"], reverse=True)
        result[label] = picked[:limit_each]
    return result


if __name__ == "__main__":
    import json
    urls = [
        "https://news.google.com/rss/search?q=Manchester+United&hl=en-US&gl=US&ceid=US:en",
    ]
    print(json.dumps(fetch_news(urls, 5), ensure_ascii=False, indent=2))
