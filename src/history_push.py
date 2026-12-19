#!/usr/bin/env python3
"""曼联历史周刊：每周推送 2 条历史内容（知识/数据/球员故事/历史时刻）
+ 智能匹配「历史上的今天」。内容来自 data/history.json，轮换去重。

环境变量 NTFY_TOPIC 提供推送主题；--dry-run 只打印不推送。
"""
import os
import sys
import json
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from notifier import push_ntfy

STATE_PATH = os.path.join(ROOT, "data", "history_state.json")
HISTORY_PATH = os.path.join(ROOT, "data", "history.json")

# 带具体月日的经典事件，用于「历史上的今天」（±7 天内匹配）
TODAY_EVENTS = [
    ("02-06", "1958年2月6日 · 慕尼黑空难", "球队遭遇慕尼黑空难，8 名球员及多名职员罹难。巴斯比爵士悲痛中带队重建，成为红魔精神的核心。"),
    ("02-19", "1910年2月19日 · 老特拉福德首战", "老特拉福德球场迎来首场比赛，这座日后被称作「梦剧场」的球场正式启用。"),
    ("03-05", "1878年3月5日 · 球队成立", "球队以 Newton Heath LYR F.C. 名义成立，红魔的起点。"),
    ("05-21", "2008年5月21日 · 莫斯科之夜", "曼联在莫斯科点球大战击败切尔西，第三次夺得欧洲冠军杯，C 罗同年获金球奖。"),
    ("05-25", "2024年5月25日 · 足总杯夺冠", "足总杯决赛 2-1 击败曼城，夺得队史第 13 座足总杯。"),
    ("05-26", "1999年5月26日 · 三冠王", "1998-99 赛季拿下英超、足总杯、欧冠，成为英格兰足球史首支三冠王球队。"),
    ("05-29", "1968年5月29日 · 首夺欧冠", "4-1 击败本菲卡，成为首支夺得欧洲冠军杯的英格兰球队，巴斯比宝贝圆梦。"),
    ("08-27", "2021年8月27日 · C罗回归", "克里斯蒂亚诺·罗纳尔多时隔 12 年重返老特拉福德。"),
    ("10-21", "2020年10月21日 · 查尔顿逝世", "「曼联三圣」之一、球队大使博比·查尔顿爵士逝世，享年 83 岁。"),
    ("11-25", "2005年11月25日 · 贝斯特逝世", "天才边锋、「曼联三圣」之一乔治·贝斯特逝世。"),
    ("12-21", "2008年12月21日 · 世俱杯夺冠", "曼联夺得国际足联世俱杯冠军，成就当年的欧冠 + 世俱杯双冠。"),
]


def build_cards(h):
    """把 history.json 拆成带类别的内容卡片。"""
    cards = []
    club = h.get("club", {})
    cards.append({"cat": "知识", "title": "红魔档案 · 你了解曼联吗？",
                  "text": f"{club.get('name_zh','曼联')}成立于 {club.get('founded','')}；主场{club.get('stadium','')}，"
                          f"可容纳 {club.get('capacity','')} 人；绰号{club.get('nickname','')}；"
                          f"队歌「{club.get('motto','')}」。"})
    cards.append({"cat": "知识", "title": "梦剧场 · 老特拉福德",
                  "text": f"老特拉福德球场自 1910 年启用，是曼联主场，容量 {club.get('capacity','')} 人，"
                          f"被球迷称为「梦剧场」，也是英格兰最具标志性的球场之一。"})
    for hon in h.get("honours", []):
        note = f"（{hon['note']}）" if hon.get("note") else ""
        cards.append({"cat": "数据", "title": f"荣誉簿 · {hon['name']}",
                      "text": f"曼联共夺得 {hon['count']} 次{hon['name']}{note}。"})
    for lg in h.get("legends", []):
        cards.append({"cat": "球员故事", "title": f"传奇 · {lg['name']}（{lg['role']}）",
                      "text": lg.get("desc", "")})
    for ms in h.get("milestones", []):
        cards.append({"cat": "历史时刻", "title": f"{ms['year']}年 · 红魔大事记",
                      "text": ms.get("event", "")})
    return cards


def pick_cards(cards, state, n=2):
    """按类别轮转各取一条，保证每次类型不同、内容不重复。"""
    groups = {}
    for c in cards:
        groups.setdefault(c["cat"], []).append(c)
    cats = sorted(groups)
    ci = state.get("cat_index", 0)
    result = []
    for k in range(n):
        cat = cats[(ci + k) % len(cats)]
        idx = state.get("idx", {}).get(cat, 0)
        arr = groups[cat]
        result.append(arr[idx % len(arr)])
        state.setdefault("idx", {})[cat] = idx + 1
    state["cat_index"] = (ci + n) % len(cats)
    return result


def today_event(now):
    """匹配 ±7 天内的历史事件；没有则返回 None。"""
    md = now.strftime("%m-%d")
    base_year = 2000  # 闰年，2-29 可解析；仅用于月日比较
    try:
        cur = datetime.strptime(f"{base_year}-{md}", "%Y-%m-%d")
    except ValueError:
        return None
    best = None
    best_diff = 99
    for em, title, text in TODAY_EVENTS:
        try:
            d = datetime.strptime(f"{base_year}-{em}", "%Y-%m-%d")
        except ValueError:
            continue
        diff = abs((d - cur).days)
        diff = min(diff, 365 - diff)  # 跨年环形
        if diff <= 7 and diff < best_diff:
            best_diff = diff
            best = {"title": title, "text": text}
    return best


def build_message(cards, te, now):
    lines = ["# 🏰 曼联历史周刊", f"> {now.strftime('%Y-%m-%d')} · 每周二 / 周五", ""]
    if te:
        lines.append("## 📅 历史上的今天")
        lines.append(f"**{te['title']}**")
        lines.append(te["text"])
        lines.append("")
    lines.append("## 📖 本期精选")
    for i, c in enumerate(cards, 1):
        lines.append(f"{i}. 【{c['cat']}】{c['title']}")
        lines.append(f"   {c['text']}")
    lines.append("")
    lines.append("—— 资料来源：曼联资料库 / Wikipedia")
    return "\n".join(lines)


def load_state():
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"cat_index": 0, "idx": {}}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def main():
    dry = "--dry-run" in sys.argv
    now = datetime.now(timezone(timedelta(hours=8)))
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        h = json.load(f)
    state = load_state()
    # 每次推送条数：默认 1（每周二、周五各 1 条）；可用环境变量 HISTORY_COUNT 覆盖
    try:
        count = max(1, int(os.getenv("HISTORY_COUNT", "1")))
    except ValueError:
        count = 1
    cards = pick_cards(build_cards(h), state, count)
    te = today_event(now)
    msg = build_message(cards, te, now)
    title = "🏰 曼联历史周刊"

    print("=" * 50)
    print(msg)
    print("=" * 50)

    if dry:
        print("[dry-run] 未推送")
        return

    topic = os.getenv("NTFY_TOPIC", "")
    if not topic:
        print("[history] 未配置 NTFY_TOPIC，跳过推送")
        return
    push_ntfy(topic, title, msg)
    save_state(state)
    print("[history] 已完成本周推送并更新轮换记录")


if __name__ == "__main__":
    main()
