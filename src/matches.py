"""比赛数据模块：通过 API-FOOTBALL 获取曼联赛程与最近战报。"""
import requests

API_URL = "https://v3.football.api-sports.io"
TEAM_ID = 985  # Manchester United


def _get(path, params, api_key):
    headers = {"x-apisports-key": api_key}
    resp = requests.get(f"{API_URL}{path}", headers=headers, params=params, timeout=20)
    resp.raise_for_status()
    return resp.json()


def get_next_fixtures(api_key, team_id=TEAM_ID, count=3):
    """获取未来赛程。"""
    data = _get("/fixtures", {"team": team_id, "next": count}, api_key)
    out = []
    for f in data.get("response", []):
        Teams = f.get("teams", {})
        home = Teams.get("home", {}).get("name", "")
        away = Teams.get("away", {}).get("name", "")
        date = f.get("fixture", {}).get("date", "")
        out.append({"home": home, "away": away, "date": date})
    return out


def get_last_results(api_key, team_id=TEAM_ID, count=3):
    """获取最近完赛的比赛结果。"""
    data = _get("/fixtures", {"team": team_id, "last": count}, api_key)
    out = []
    for f in data.get("response", []):
        Teams = f.get("teams", {})
        Goals = f.get("goals", {})
        home = Teams.get("home", {}).get("name", "")
        away = Teams.get("away", {}).get("name", "")
        hg = Goals.get("home")
        ag = Goals.get("away")
        date = f.get("fixture", {}).get("date", "")
        out.append({"home": home, "away": away, "home_goals": hg, "away_goals": ag, "date": date})
    return out


def get_standings(api_key, league=39, season=2025):
    """获取英超积分榜中曼联的排名（league 39 = 英超）。"""
    data = _get("/standings", {"league": league, "season": season}, api_key)
    try:
        table = data["response"][0]["league"]["standings"][0]
        for row in table:
            if row.get("team", {}).get("id") == TEAM_ID:
                return {
                    "rank": row.get("rank"),
                    "points": row.get("points"),
                    "played": row.get("played"),
                    "wins": row.get("wins"),
                    "draws": row.get("draws"),
                    "losses": row.get("losses"),
                }
    except (IndexError, KeyError, TypeError):
        pass
    return None
