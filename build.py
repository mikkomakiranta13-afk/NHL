#!/usr/bin/env python3
"""Hakee edellisen yön NHL-ottelut ja tekee niistä index.html:n.
Suomalaiset pelaajat tunnistetaan joukkueiden rosterien birthCountry-kentästä (FIN).
Käyttö: python build.py [--date YYYY-MM-DD] [--out index.html]
"""
import argparse, html, json, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

API = "https://api-web.nhle.com/v1"
WEEKDAYS = ["maanantai", "tiistai", "keskiviikko", "torstai", "perjantai", "lauantai", "sunnuntai"]


def get(path):
    req = urllib.request.Request(API + path, headers={"User-Agent": "nhl-aamu/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def default_date():
    # Aamulla Suomessa on Yhdysvaltojen itärannikolla vielä yö, joten haetaan eilinen ET-päivä.
    return (datetime.now(ZoneInfo("America/New_York")) - timedelta(hours=8)).strftime("%Y-%m-%d")


def finnish_ids(team_abbrev, cache):
    if team_abbrev not in cache:
        ids = set()
        try:
            roster = get(f"/roster/{team_abbrev}/current")
            for group in ("forwards", "defensemen", "goalies"):
                for p in roster.get(group, []):
                    if p.get("birthCountry") == "FIN":
                        ids.add(p["id"])
        except Exception as e:
            print(f"Varoitus: rosteria {team_abbrev} ei saatu: {e}")
        cache[team_abbrev] = ids
    return cache[team_abbrev]


def period_label(pd):
    t, n = pd.get("periodType"), pd.get("number")
    if t == "OT":
        return "JA"
    if t == "SO":
        return "VL"
    return f"{n}. erä"


def name_html(name, is_fin):
    cls = ' class="fin"' if is_fin else ""
    return f"<span{cls}>{html.escape(name)}</span>"


def game_html(g, cache):
    land = get(f"/gamecenter/{g['id']}/landing")
    away, home = land["awayTeam"], land["homeTeam"]
    last = land.get("gameOutcome", {}).get("lastPeriodType", "REG")
    suffix = {"OT": " (JA)", "SO": " (VL)"}.get(last, "")
    fin = finnish_ids(away["abbrev"], cache) | finnish_ids(home["abbrev"], cache)

    def tname(t):
        return f"{t.get('placeName', {}).get('default', '')} {t.get('commonName', {}).get('default', t['abbrev'])}".strip()

    rows = []
    for per in land.get("summary", {}).get("scoring", []):
        label = period_label(per.get("periodDescriptor", {}))
        for goal in per.get("goals", []):
            scorer = f"{goal.get('firstName', {}).get('default', '')} {goal.get('lastName', {}).get('default', '')}".strip() \
                or goal.get("name", {}).get("default", "?")
            assists = [name_html(a["name"]["default"], a.get("playerId") in fin) for a in goal.get("assists", [])]
            ta = goal.get("teamAbbrev")
            ta = ta.get("default") if isinstance(ta, dict) else ta
            strength = {"pp": " YV", "sh": " AV"}.get(goal.get("strength", "ev"), "")
            if goal.get("goalModifier") == "empty-net":
                strength += " TM"
            ast = ", ".join(assists) if assists else "<span class='muted'>ei syöttäjiä</span>"
            rows.append(
                f"<li><span class='t'>{label} {goal.get('timeInPeriod', '')}</span>"
                f"<span class='tm'>{html.escape(ta or '')}</span>"
                f"<span class='sc'>{goal.get('awayScore', '')}–{goal.get('homeScore', '')}</span>"
                f"<span class='who'>{name_html(scorer, goal.get('playerId') in fin)}{html.escape(strength)}"
                f"<span class='ast'>({ast})</span></span></li>"
            )
    goals_html = "<ul class='goals'>" + "".join(rows) + "</ul>" if rows else "<p class='muted'>Ei maaleja.</p>"
    if last == "SO":
        goals_html += "<p class='muted'>Ratkesi voittomaalikilpailussa.</p>"
    return (
        f"<section class='game'><h2><span>{html.escape(tname(away))} – {html.escape(tname(home))}</span>"
        f"<span class='res'>{away.get('score', 0)}–{home.get('score', 0)}{suffix}</span></h2>{goals_html}</section>"
    )


CSS = """
:root{--bg:#fff;--fg:#1a1a1a;--muted:#6b7280;--line:#e5e7eb;--fin:#0b5fff;--finbg:#e6efff}
@media(prefers-color-scheme:dark){:root{--bg:#111418;--fg:#e8eaed;--muted:#9aa0a6;--line:#2a2f36;--fin:#6ea2ff;--finbg:#16243f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.45 system-ui,sans-serif}
main{max-width:760px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:1.4rem;margin:0 0 4px}.sub{color:var(--muted);margin:0 0 20px}
.game{border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:14px}
.game h2{display:flex;justify-content:space-between;gap:12px;font-size:1.05rem;margin:0 0 8px}
.res{font-variant-numeric:tabular-nums;white-space:nowrap}
.goals{list-style:none;margin:0;padding:0}
.goals li{display:grid;grid-template-columns:92px 40px 44px 1fr;gap:6px;padding:4px 0;border-top:1px solid var(--line);font-size:.93rem}
.t,.tm,.sc{color:var(--muted);font-variant-numeric:tabular-nums}.ast{color:var(--muted);margin-left:6px}
.fin{color:var(--fin);background:var(--finbg);font-weight:600;border-radius:4px;padding:0 4px}
.muted{color:var(--muted)}.legend{margin:0 0 16px;font-size:.9rem}
@media(max-width:520px){.goals li{grid-template-columns:78px 36px 1fr}.sc{display:none}}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=default_date())
    ap.add_argument("--out", default="index.html")
    args = ap.parse_args()

    games = [g for g in get(f"/score/{args.date}").get("games", []) if g.get("gameState") in ("OFF", "FINAL")]
    cache = {}
    body = "".join(game_html(g, cache) for g in games) or "<p class='muted'>Ei päättyneitä otteluita tälle päivälle.</p>"
    d = datetime.strptime(args.date, "%Y-%m-%d")
    title = f"NHL {WEEKDAYS[d.weekday()]} {d.day}.{d.month}.{d.year}"
    page = (
        f"<!doctype html><html lang='fi'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{title}</title>"
        f"<style>{CSS}</style></head><body><main><h1>{title}</h1>"
        f"<p class='sub'>Edellisen yön ottelut · päivitetty {datetime.now(ZoneInfo('Europe/Helsinki')).strftime('%-d.%-m. klo %H.%M')}</p>"
        f"<p class='legend'><span class='fin'>Suomalainen pelaaja</span> · YV = ylivoima, AV = alivoima, TM = tyhjä maali</p>"
        f"{body}</main></body></html>"
    )
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Valmis: {args.out} ({len(games)} ottelua, {args.date})")


if __name__ == "__main__":
    main()
