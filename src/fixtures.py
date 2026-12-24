"""下一场比赛查询（ESPN 公开接口，免 key）。

用途：筛选"赛前发布会 / 赛前分析"只保留针对下一场对手的内容，
防止 Google News 按相关性返回过期对手（如两周前的水晶宫）的旧文。
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import requests

ESPN_DAY_URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard?dates={date}"
UA = {"User-Agent": "Mozilla/5.0"}

# ESPN 英文队名 -> 中文新闻标题里常见的称呼（用于匹配中文标题）
TEAM_TERMS = {
    "Manchester United": ["曼联", "Manchester United"],
    "Manchester City": ["曼城", "Manchester City"],
    "Liverpool": ["利物浦", "Liverpool"],
    "Arsenal": ["阿森纳", "Arsenal"],
    "Chelsea": ["切尔西", "Chelsea"],
    "Tottenham Hotspur": ["热刺", "托特纳姆", "Tottenham"],
    "Newcastle United": ["纽卡斯尔", "Newcastle"],
    "Aston Villa": ["阿斯顿维拉", "维拉", "Aston Villa"],
    "West Ham United": ["西汉姆", "West Ham"],
    "Everton": ["埃弗顿", "Everton"],
    "Brighton & Hove Albion": ["布莱顿", "Brighton"],
    "Crystal Palace": ["水晶宫", "Crystal Palace"],
    "Fulham": ["富勒姆", "Fulham"],
    "Brentford": ["布伦特福德", "Brentford"],
    "Nottingham Forest": ["诺丁汉森林", "诺丁汉", "森林", "Nottingham Forest"],
    "Wolverhampton Wanderers": ["狼队", "Wolves"],
    "Leeds United": ["利兹联", "Leeds"],
    "Sunderland": ["桑德兰", "Sunderland"],
    "Burnley": ["伯恩利", "Burnley"],
    "AFC Bournemouth": ["伯恩茅斯", "Bournemouth"],
    "Ipswich Town": ["伊普斯维奇", "Ipswich"],
    "Hull City": ["赫尔城", "Hull City"],
    "Coventry City": ["考文垂", "Coventry"],
    "Leicester City": ["莱斯特城", "Leicester"],
    "Southampton": ["南安普顿", "Southampton"],
    "RB Leipzig": ["莱比锡", "Leipzig"],
    "Bayern Munich": ["拜仁", "Bayern"],
    "Real Madrid": ["皇马", "皇家马德里", "Real Madrid"],
    "Barcelona": ["巴萨", "巴塞罗那", "Barcelona"],
}


def _day_events(date_str):
    try:
        r = requests.get(ESPN_DAY_URL.format(date=date_str), headers=UA, timeout=12)
        if r.status_code != 200:
            return []
        return r.json().get("events", []) or []
    except Exception:
        return []


def _is_united(ev):
    return "Manchester United" in (ev.get("name") or "")


def _opponent_name(ev):
    for c in ev.get("competitions", [{}])[0].get("competitors", []):
        nm = c.get("team", {}).get("displayName", "")
        if nm and "Manchester United" not in nm:
            return nm
    return ""


def _parse_kickoff(ev):
    try:
        return datetime.fromisoformat(ev["date"].replace("Z", "+00:00"))
    except Exception:
        try:
            return parsedate_to_datetime(ev["date"])
        except Exception:
            return None


def get_next_match(days=14):
    """查未来 days 天内曼联的下一场比赛。

    返回 dict: {opponent_en, terms, kickoff_cst, days_until}；没有则 None。
    """
    now = datetime.now(timezone.utc)
    date_list = [(now + timedelta(days=i)).strftime("%Y%m%d") for i in range(days)]
    with ThreadPoolExecutor(max_workers=5) as pool:
        day_results = list(pool.map(_day_events, date_list))

    for events in day_results:
        for ev in events:
            if not _is_united(ev):
                continue
            ko = _parse_kickoff(ev)
            if ko and ko <= now:
                continue  # 已经开踢/结束的比赛跳过
            opp = _opponent_name(ev)
            if not opp:
                continue
            terms = TEAM_TERMS.get(opp) or [opp, opp.replace(" FC", "")]
            cst_txt = ""
            if ko:
                cst_txt = ko.astimezone(timezone(timedelta(hours=8))).strftime("%m-%d %H:%M")
            return {
                "opponent_en": opp,
                "terms": terms,
                "kickoff_cst": cst_txt,
                "days_until": ((ko - now).total_seconds() / 86400) if ko else 0.0,
            }
    return None


if __name__ == "__main__":
    print(get_next_match())
