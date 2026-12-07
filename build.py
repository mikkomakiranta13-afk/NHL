#!/usr/bin/env python3
"""Hakee edellisen yön NHL-ottelut ja tekee niistä index.html:n.

Suomalaiset pelaajat tunnistetaan joukkueiden rosterien birthCountry-kentästä (FIN).
Käyttö: python build.py [--date YYYY-MM-DD] [--out index.html]
"""

import argparse
import html
import json
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


API = "https://api-web.nhle.com/v1"
WEEKDAYS = [
    "maanantai", "tiistai", "keskiviikko", "torstai",
    "perjantai", "lauantai", "sunnuntai",
]

COLORS = {
    "ANA": "#F47A38", "BOS": "#FFB81C", "BUF": "#2D6FC4", "CGY": "#D2001C",
    "CAR": "#CC0000", "CHI": "#CF0A2C", "COL": "#8F2D56", "CBJ": "#2D5DA8",
    "DAL": "#00A36C", "DET": "#CE1126", "EDM": "#FF4C00", "FLA": "#C8102E",
    "LAK": "#A2AAAD", "MIN": "#1F7A5A", "MTL": "#AF1E2D", "NSH": "#FFB81C",
    "NJD": "#CE1126", "NYI": "#3A7BD5", "NYR": "#2F63D0", "OTT": "#C52032",
    "PHI": "#F74902", "PIT": "#FCB514", "SEA": "#5FB8C4", "SJS": "#00868F",
    "STL": "#2F6FD6", "TBL": "#3A6FD8", "TOR": "#3F6FD1", "UTA": "#6CACE4",
    "VAN": "#3A8DDE", "VGK": "#B4975A", "WSH": "#C8102E", "WPG": "#3B5B9D",
}


def get(path):
    req = urllib.request.Request(
        API + path, headers={"User-Agent": "nhl-aamu/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def default_date():
    # Säilytetään alkuperäinen ottelupäivän valinta.
    return (
        datetime.now(ZoneInfo("America/New_York")) - timedelta(hours=8)
    ).strftime("%Y-%m-%d")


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


def esc(s):
    return html.escape(str(s))


def logo(team, cls="logo"):
    url = team.get("logo") or (
        f"https://assets.nhle.com/logos/nhl/svg/{team['abbrev']}_light.svg"
    )
    return (
        f"<img class='{cls}' src='{esc(url)}' alt='{esc(team['abbrev'])}' "
        "loading='lazy' onerror=\"this.style.visibility='hidden'\">"
    )


def team_name(t):
    place = t.get("placeName", {}).get("default", "")
    common = t.get("commonName", {}).get("default", t["abbrev"])
    return f"{place} {common}".strip()


def fin_name(name, is_fin):
    return f"<span class='fin'>{esc(name)}<i>FIN</i></span>" if is_fin else esc(name)


def add_point(stats, pid, name, team, kind, is_fin, img=""):
    s = stats.setdefault(
        pid,
        {"id": pid, "name": name, "team": team, "g": 0, "a": 0,
         "fin": is_fin, "img": img},
    )
    s[kind] += 1
    if img and not s["img"]:
        s["img"] = img


def goalie_stats(gl):
    sa = gl.get("shotsAgainst")
    ga = gl.get("goalsAgainst", 0) or 0
    sv = gl.get("saves")
    if (sa is None or sv is None) and gl.get("saveShotsAgainst"):
        try:
            sv, sa = [int(x) for x in gl["saveShotsAgainst"].split("/")]
        except ValueError:
            pass
    if sv is None and sa is not None:
        sv = sa - ga
    return sv, sa, ga


def pct_text(sv, sa):
    return f"{sv / sa * 100:.1f}".replace(".", ",") + " %" if sa else "–"


def shot_counts(pbp):
    """Laukaukset maalia kohti ja laukausyritykset joukkueittain."""
    team_of = {r["playerId"]: r["teamId"] for r in pbp.get("rosterSpots", [])}
    sog, att = {}, {}
    for p in pbp.get("plays", []):
        kind = p.get("typeDescKey")
        if kind not in ("goal", "shot-on-goal", "missed-shot", "blocked-shot"):
            continue
        if p.get("periodDescriptor", {}).get("periodType") == "SO":
            continue
        d = p.get("details", {})
        pid = d.get("scoringPlayerId") if kind == "goal" else d.get("shootingPlayerId")
        tid = team_of.get(pid)
        if tid is None:
            continue
        att[tid] = att.get(tid, 0) + 1
        if kind in ("goal", "shot-on-goal"):
            sog[tid] = sog.get(tid, 0) + 1
    return sog, att


def extras_html(gid, away, home, last, fin, shutouts, final=True):
    """Näyttää torjunnat ja laukaustilastot sekä kerää nollapelit."""
    try:
        box = get(f"/gamecenter/{gid}/boxscore")
        pbp = get(f"/gamecenter/{gid}/play-by-play")
    except Exception as e:
        print(f"Varoitus: lisätilastoja ei saatu ottelulle {gid}: {e}")
        return ""

    sides = {}
    for key, team, opp in (("awayTeam", away, home), ("homeTeam", home, away)):
        lines = []
        for gl in box.get("playerByGameStats", {}).get(key, {}).get("goalies", []):
            if gl.get("toi") in (None, "", "00:00"):
                continue
            sv, sa, ga = goalie_stats(gl)
            if sv is None or sa is None:
                continue
            name = gl.get("name", {}).get("default", "?")
            is_fin = gl.get("playerId") in fin
            lines.append(
                f"<span class='gl'>{fin_name(name, is_fin)} "
                f"<b>{sv}/{sa}</b> <i>{pct_text(sv, sa)}</i></span>"
            )
            sides.setdefault(key, []).append((gl, sv, sa, ga, name, is_fin))
        sides[key + "_html"] = "".join(lines) or "<span class='muted'>–</span>"

        played = sides.get(key, [])
        if final and last != "SO" and opp.get("score") == 0 and len(played) == 1:
            gl, sv, sa, ga, name, is_fin = played[0]
            if ga == 0:
                shutouts.append({
                    "id": gl.get("playerId"), "name": name, "team": team["abbrev"],
                    "sv": sv, "sa": sa, "fin": is_fin,
                })

    sog, att = shot_counts(pbp)
    ai, hi = away.get("id"), home.get("id")
    return (
        "<div class='gstats'>"
        f"<div class='l'>{sides.get('awayTeam_html', '')}</div>"
        "<div class='lab'>Torjunnat</div>"
        f"<div class='r'>{sides.get('homeTeam_html', '')}</div>"
        f"<div class='l'><b>{sog.get(ai, 0)}</b></div>"
        "<div class='lab'>Laukaukset maalia kohti</div>"
        f"<div class='r'><b>{sog.get(hi, 0)}</b></div>"
        f"<div class='l'><b>{att.get(ai, 0)}</b></div>"
        "<div class='lab'>Laukausyritykset</div>"
        f"<div class='r'><b>{att.get(hi, 0)}</b></div>"
        "</div>"
    )


def live_text(land):
    pd = land.get("periodDescriptor", {})
    ptype, n = pd.get("periodType"), pd.get("number")
    if ptype == "OT":
        name = "Jatkoaika"
    elif ptype == "SO":
        name = "Voittomaalikisa"
    else:
        name = f"{n}. erä" if n is not None else ""

    clock = land.get("clock", {})
    if clock.get("inIntermission"):
        return f"erätauko ({name} päättynyt)" if name else "erätauko"

    left = clock.get("timeRemaining")
    if name and left:
        return f"{name} · {left} jäljellä"
    return name or (f"{left} jäljellä" if left else "")


def game_html(g, cache, stats, shutouts, results):
    land = get(f"/gamecenter/{g['id']}/landing")
    away, home = land["awayTeam"], land["homeTeam"]
    last = land.get("gameOutcome", {}).get("lastPeriodType", "REG")
    is_live = (land.get("gameState") or g.get("gameState")) in ("LIVE", "CRIT")
    if is_live:
        status = "<span class='live'>Käynnissä</span>"
        detail = live_text(land)
        if detail:
            status += f" · {esc(detail)}"
    else:
        status = {"OT": "Jatkoajalla", "SO": "Voittomaalikisassa"}.get(
            last, "Lopputulos"
        )

    result_status = status if is_live else {
        "OT": "Lopputulos · jatkoaika",
        "SO": "Lopputulos · voittomaalikisa",
    }.get(last, "Lopputulos")

    away_score = esc(away.get("score", 0))
    home_score = esc(home.get("score", 0))
    results.append(
        "<div class='gstats result-row'>"
        "<div class='result-team'>"
        f"{logo(away, 'result-logo')}<b>{esc(away['abbrev'])}</b>"
        "</div>"
        "<div class='result-score'>"
        f"<b>{away_score}–{home_score}</b>"
        f"<div class='status'>{result_status}</div>"
        "</div>"
        "<div class='result-team result-home'>"
        f"<b>{esc(home['abbrev'])}</b>{logo(home, 'result-logo')}"
        "</div>"
        "</div>"
    )

    fin = finnish_ids(away["abbrev"], cache) | finnish_ids(home["abbrev"], cache)
    ca = COLORS.get(away["abbrev"], "#888")
    ch = COLORS.get(home["abbrev"], "#888")
    extras = extras_html(g["id"], away, home, last, fin, shutouts, final=not is_live)

    parts = []
    ra = rh = 0
    for per in land.get("summary", {}).get("scoring", []):
        pd = per.get("periodDescriptor", {})
        if pd.get("periodType") == "SO":
            continue
        title = (
            "Jatkoaika" if pd.get("periodType") == "OT"
            else f"{pd.get('number', '')}. erä"
        )
        items = []
        for goal in per.get("goals", []):
            first = goal.get("firstName", {}).get("default", "")
            last_name = goal.get("lastName", {}).get("default", "")
            scorer = (
                f"{first} {last_name}".strip()
                or goal.get("name", {}).get("default", "?")
            )
            sid = goal.get("playerId")
            ta = goal.get("teamAbbrev")
            ta = ta.get("default") if isinstance(ta, dict) else ta
            tcolor = COLORS.get(ta, "#888")
            is_fin = sid in fin
            add_point(stats, sid, scorer, ta, "g", is_fin, goal.get("headshot", ""))

            ast_parts = []
            for a in goal.get("assists", []):
                aid = a.get("playerId")
                an = a["name"]["default"]
                add_point(stats, aid, an, ta, "a", aid in fin)
                ast_parts.append(fin_name(an, aid in fin))
            ast = ", ".join(ast_parts) if ast_parts else (
                "<span class='muted'>ei syöttäjiä</span>"
            )

            tag = {"pp": "YV", "sh": "AV"}.get(goal.get("strength", "ev"), "")
            if goal.get("goalModifier") == "empty-net":
                tag = (tag + " TM").strip()
            tag_html = f"<em class='tag'>{tag}</em>" if tag else ""
            img = goal.get("headshot")
            face = (
                f"<img class='face' src='{esc(img)}' alt='' loading='lazy' "
                "onerror=\"this.style.visibility='hidden'\">"
                if img else "<span class='face'></span>"
            )

            if isinstance(goal.get("awayScore"), int) and isinstance(
                goal.get("homeScore"), int
            ):
                ra, rh = goal["awayScore"], goal["homeScore"]

            items.append(
                f"<li class='goal{' finrow' if is_fin else ''}' style='--tc:{tcolor}'>"
                f"<div class='when'>{esc(goal.get('timeInPeriod', ''))}</div>"
                f"{face}"
                f"<div class='what'><div class='scorer'>{fin_name(scorer, is_fin)}"
                f"{tag_html}</div><div class='ast'>Syöttäjät: {ast}</div></div>"
                f"<div class='running'><span>{esc(ta or '')}</span>"
                f"<b>{esc(goal.get('awayScore', ''))}–"
                f"{esc(goal.get('homeScore', ''))}</b></div></li>"
            )

        body = (
            "<ul class='goals'>" + "".join(items) + "</ul>"
            if items else "<p class='nogoal'>Ei maaleja</p>"
        )
        parts.append(
            f"<div class='period'><div class='per'><b>{esc(title)}</b>"
            f"<span>tilanne {ra}–{rh}</span></div>{body}</div>"
        )

    goals_html = "".join(parts) or "<p class='muted pad'>Ei maaleja.</p>"
    return (
        f"<section class='game{' islive' if is_live else ''}' "
        f"style='--ca:{ca};--ch:{ch}'>"
        f"<header><div class='team'>{logo(away)}<span>{esc(team_name(away))}</span></div>"
        f"<div class='score'><div class='num'>{away_score}<span>–</span>{home_score}</div>"
        f"<div class='status'>{status}</div></div>"
        f"<div class='team'>{logo(home)}<span>{esc(team_name(home))}</span></div></header>"
        f"{extras}{goals_html}</section>"
    )


def season_html(season, p):
    st = (season or {}).get(p["id"])
    if not st:
        return ""
    gp = f" · {st['gamesPlayed']} ott." if st.get("gamesPlayed") is not None else ""
    return (
        f"<span class='season'>Kausi: <b>{st['points']} p</b> "
        f"({st.get('goals', 0)}+{st.get('assists', 0)}){gp}</span>"
    )


def load_season(players):
    """Hakee kausipisteet joukkueen tilastoista tai pelaajan tiedoista."""
    teams, result = {}, {}
    for p in players:
        if p["id"] in result:
            continue
        t = p["team"]
        if t and t not in teams:
            try:
                data = get(f"/club-stats/{t}/now")
                teams[t] = {x["playerId"]: x for x in data.get("skaters", [])}
            except Exception as e:
                print(f"Varoitus: kausitilastoja ei saatu joukkueelle {t}: {e}")
                teams[t] = {}

        st = teams.get(t, {}).get(p["id"])
        if st is None:
            try:
                st = (
                    get(f"/player/{p['id']}/landing")
                    .get("featuredStats", {})
                    .get("regularSeason", {})
                    .get("subSeason")
                )
            except Exception as e:
                print(f"Varoitus: kausitilastoja ei saatu pelaajalle {p['name']}: {e}")
        if st and st.get("points") is not None:
            result[p["id"]] = st
    return result


def player_box(title, sub, players, empty, cls, season=None):
    if not players:
        return f"<section class='{cls}'><h2>{title}</h2><p class='muted'>{empty}</p></section>"

    players = sorted(players, key=lambda p: (-(p["g"] + p["a"]), -p["g"], p["name"]))
    cards = []
    for p in players:
        url = p["img"] or (
            f"https://assets.nhle.com/mugs/nhl/latest/{p['team']}/{p['id']}.png"
            if p["team"] else ""
        )
        face = (
            f"<img class='face big' src='{esc(url)}' alt='' loading='lazy' "
            "onerror=\"this.style.visibility='hidden'\">"
            if url else "<span class='face big'></span>"
        )
        cards.append(
            f"<div class='pcard' style='--tc:{COLORS.get(p['team'], '#888')}'>{face}"
            f"<div><b>{fin_name(p['name'], p['fin'])}</b>"
            f"<span class='muted'>{esc(p['team'] or '')}</span>{season_html(season, p)}</div>"
            f"<div class='pts'><strong>{p['g'] + p['a']}</strong>"
            f"<span>{p['g']}+{p['a']}</span></div></div>"
        )
    return (
        f"<section class='{cls}'><h2>{title} <small>{sub}</small></h2>"
        f"<div class='pgrid'>{''.join(cards)}</div></section>"
    )


def goalie_box(shutouts):
    if not shutouts:
        return "<section class='stars'><h2>Nollapelit</h2><p class='muted'>Ei nollapelejä.</p></section>"

    cards = []
    for p in sorted(shutouts, key=lambda p: (-p["sv"], p["name"])):
        url = f"https://assets.nhle.com/mugs/nhl/latest/{p['team']}/{p['id']}.png"
        cards.append(
            f"<div class='pcard' style='--tc:{COLORS.get(p['team'], '#888')}'>"
            f"<img class='face big' src='{esc(url)}' alt='' loading='lazy' "
            "onerror=\"this.style.visibility='hidden'\">"
            f"<div><b>{fin_name(p['name'], p['fin'])}</b>"
            f"<span class='muted'>{esc(p['team'])} · {pct_text(p['sv'], p['sa'])}</span></div>"
            f"<div class='pts'><strong>{p['sv']}</strong><span>torjuntaa</span></div></div>"
        )
    return (
        "<section class='stars'><h2>Nollapelit <small>maalivahdit ja torjunnat</small></h2>"
        f"<div class='pgrid'>{''.join(cards)}</div></section>"
    )


CSS = """
:root{--bg:#f4f6fa;--card:#fff;--fg:#14181f;--muted:#6b7280;--line:#e6e9ef;--fin:#0b5fff;--finbg:#e3ecff;--shadow:0 1px 3px rgba(20,30,50,.08)}
@media(prefers-color-scheme:dark){:root{--bg:#0d1117;--card:#161b22;--fg:#e8eaed;--muted:#9aa0a6;--line:#262d37;--fin:#7aaaff;--finbg:#14264a;--shadow:none}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.4 system-ui,-apple-system,sans-serif}
main{max-width:780px;margin:0 auto;padding:0 14px 56px}
.top{padding:26px 0 16px}.top h1{font-size:1.6rem;margin:0;letter-spacing:-.02em}
.sub{color:var(--muted);margin:4px 0 0;font-size:.9rem}.legend{color:var(--muted);font-size:.82rem;margin:10px 0 0}
.muted{color:var(--muted)}.pad{padding:12px 16px}
.fin{color:var(--fin);background:var(--finbg);font-weight:600;border-radius:5px;padding:1px 5px;white-space:nowrap}
.fin i{font-style:normal;font-size:.62em;margin-left:4px;opacity:.75;letter-spacing:.04em}
.fins,.stars{background:linear-gradient(135deg,var(--finbg),var(--card));border:1px solid var(--line);border-radius:14px;padding:14px 16px 16px;margin-bottom:18px;box-shadow:var(--shadow)}
.fins h2,.stars h2{margin:0 0 10px;font-size:1.05rem}.fins h2 small,.stars h2 small{color:var(--muted);font-weight:400;margin-left:6px;font-size:.78rem}
.stars{background:var(--card)}
.pgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}
.pcard{display:flex;align-items:center;gap:10px;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--tc);border-radius:10px;padding:8px 10px}
.pcard>div:nth-child(2){flex:1;min-width:0;display:flex;flex-direction:column;line-height:1.2}
.pcard b{font-size:.92rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.season{font-size:.74rem;color:var(--muted);margin-top:2px}.season b{color:var(--fg);font-size:.74rem;overflow:visible}
.pts{text-align:right;line-height:1.1}.pts strong{display:block;font-size:1.3rem;color:var(--fin)}.pts span{font-size:.72rem;color:var(--muted)}
.face{width:30px;height:30px;border-radius:50%;background:var(--line);object-fit:cover;flex:none;display:inline-block}.face.big{width:42px;height:42px}
.game{background:var(--card);border:1px solid var(--line);border-radius:14px;margin-bottom:16px;overflow:hidden;box-shadow:var(--shadow)}
.game>header{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;padding:16px 12px 14px;background:linear-gradient(90deg,color-mix(in srgb,var(--ca) 22%,transparent),transparent 40%,transparent 60%,color-mix(in srgb,var(--ch) 22%,transparent));border-bottom:3px solid;border-image:linear-gradient(90deg,var(--ca),var(--ch)) 1}
.team{display:flex;flex-direction:column;align-items:center;gap:6px;text-align:center;font-size:.85rem;font-weight:600;line-height:1.15}
.logo{width:56px;height:56px;object-fit:contain}
.score{text-align:center}.num{font-size:2.2rem;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums}.num span{color:var(--muted);margin:0 6px;font-weight:400}
.live{color:#e5484d;font-weight:700}.live::before{content:'';display:inline-block;width:7px;height:7px;border-radius:50%;background:#e5484d;margin-right:5px;vertical-align:middle;animation:blink 1.4s infinite}
@keyframes blink{50%{opacity:.25}}.islive{border-color:#e5484d55}
.status{font-size:.72rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}
.gstats{display:grid;grid-template-columns:1fr auto 1fr;gap:5px 10px;padding:10px 14px;border-bottom:1px solid var(--line);font-size:.84rem;align-items:start}
.gstats .l{text-align:left}.gstats .r{text-align:right}.gstats .lab{color:var(--muted);font-size:.68rem;text-transform:uppercase;letter-spacing:.06em;text-align:center;padding-top:2px}
.gstats b{font-variant-numeric:tabular-nums}.gstats .gl{display:block}.gstats i{font-style:normal;color:var(--muted);font-size:.78rem}
.goals{list-style:none;margin:0;padding:2px 0}
.goal{display:grid;grid-template-columns:48px 30px 1fr auto;align-items:center;gap:10px;padding:8px 14px 8px 11px;border-left:3px solid var(--tc);margin:4px 0}
.goal+.goal{border-top:1px solid var(--line)}.finrow{background:linear-gradient(90deg,var(--finbg),transparent 70%)}
.when{font-size:.8rem;color:var(--muted);font-variant-numeric:tabular-nums}
.per{display:flex;justify-content:space-between;align-items:baseline;padding:7px 14px;background:var(--line);font-size:.74rem;text-transform:uppercase;letter-spacing:.07em}.per b{font-size:.8rem;color:var(--fg)}.per span{color:var(--muted);text-transform:none;letter-spacing:0;font-variant-numeric:tabular-nums}
.nogoal{margin:0;padding:8px 14px;font-size:.85rem;color:var(--muted)}
.scorer{font-weight:600}.ast{font-size:.8rem;color:var(--muted);margin-top:1px}
.tag{font-style:normal;font-size:.62rem;font-weight:700;background:var(--line);border-radius:4px;padding:1px 5px;margin-left:6px;vertical-align:middle}
.running{text-align:right;line-height:1.1;font-variant-numeric:tabular-nums}.running span{display:block;font-size:.68rem;color:var(--muted)}.running b{font-size:.95rem}
@media(max-width:520px){.logo{width:42px;height:42px}.num{font-size:1.8rem}.goal{grid-template-columns:44px 26px 1fr auto;gap:8px}.face{width:26px;height:26px}}
.result-row{align-items:center;padding:8px 0}
.result-row:last-child{border-bottom:0}
.result-team{display:flex;align-items:center;gap:6px}
.result-home{justify-content:flex-end}
.result-logo{width:28px;height:28px;object-fit:contain;flex:none}
.result-score{text-align:center}
@media(max-width:420px){.result-logo{width:22px;height:22px}}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=default_date())
    ap.add_argument("--out", default="index.html")
    args = ap.parse_args()

    live_states = ("LIVE", "CRIT")
    games = [
        g for g in get(f"/score/{args.date}").get("games", [])
        if g.get("gameState") in live_states + ("OFF", "FINAL")
    ]
    games.sort(key=lambda g: 0 if g.get("gameState") in live_states else 1)

    cache, stats, shutouts, results = {}, {}, [], []
    cards = "".join(
        game_html(g, cache, stats, shutouts, results) for g in games
    ) or "<p class='muted'>Ei pelattuja otteluita tälle päivälle.</p>"

    allp = list(stats.values())
    fin_players = [p for p in allp if p["fin"]]
    star_players = [p for p in allp if p["g"] + p["a"] >= 3]
    season = load_season(fin_players + star_players)
    boxes = player_box(
        "Suomalaiset yöllä", "maalit + syötöt", fin_players,
        "Ei suomalaisten maaleja tai syöttöjä.", "fins", season,
    )
    boxes += player_box(
        "Yön tehomiehet", "vähintään 3 pistettä", star_players,
        "Kukaan ei tehnyt 3 pistettä.", "stars", season,
    )
    boxes += goalie_box(shutouts)

    results_body = "".join(results) or "<p class='muted'>Ei otteluita näytettäväksi.</p>"
    boxes += f"<section class='stars'><h2>Otteluiden tulokset</h2>{results_body}</section>"

    d = datetime.strptime(args.date, "%Y-%m-%d")
    title = f"NHL · {WEEKDAYS[d.weekday()]} {d.day}.{d.month}.{d.year}"
    now = datetime.now(ZoneInfo("Europe/Helsinki")).strftime("%-d.%-m. klo %H.%M")
    page = (
        "<!doctype html><html lang='fi'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{title}</title>"
        f"<style>{CSS}</style></head><body><main>"
        f"<div class='top'><h1>{title}</h1><p class='sub'>Edellisen yön ottelut · päivitetty {now}</p>"
        "<p class='legend'><span class='fin'>Suomalainen<i>FIN</i></span> · YV ylivoima · "
        "AV alivoima · TM tyhjä maali · <span class='live'>Käynnissä</span> = ottelu kesken</p></div>"
        f"{boxes}{cards}</main></body></html>"
    )

    with open(args.out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"Valmis: {args.out} ({len(games)} ottelua, {args.date})")


if __name__ == "__main__":
    main()
