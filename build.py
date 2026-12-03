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

COLORS = {
    "ANA": "#F47A38", "BOS": "#FFB81C", "BUF": "#2D6FC4", "CGY": "#D2001C", "CAR": "#CC0000",
    "CHI": "#CF0A2C", "COL": "#8F2D56", "CBJ": "#2D5DA8", "DAL": "#00A36C", "DET": "#CE1126",
    "EDM": "#FF4C00", "FLA": "#C8102E", "LAK": "#A2AAAD", "MIN": "#1F7A5A", "MTL": "#AF1E2D",
    "NSH": "#FFB81C", "NJD": "#CE1126", "NYI": "#3A7BD5", "NYR": "#2F63D0", "OTT": "#C52032",
    "PHI": "#F74902", "PIT": "#FCB514", "SEA": "#5FB8C4", "SJS": "#00868F", "STL": "#2F6FD6",
    "TBL": "#3A6FD8", "TOR": "#3F6FD1", "UTA": "#6CACE4", "VAN": "#3A8DDE", "VGK": "#B4975A",
    "WSH": "#C8102E", "WPG": "#3B5B9D",
}


def get(path):
    req = urllib.request.Request(API + path, headers={"User-Agent": "nhl-aamu/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def default_date():
    # Aamulla Suomessa on Yhdysvaltojen itärannikolla vielä yö, joten haetaan edellinen ET-päivä.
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


def esc(s):
    return html.escape(str(s))


def logo(team, cls="logo"):
    url = team.get("logo") or f"https://assets.nhle.com/logos/nhl/svg/{team['abbrev']}_light.svg"
    return f"<img class='{cls}' src='{esc(url)}' alt='{esc(team['abbrev'])}' loading='lazy' onerror=\"this.style.visibility='hidden'\">"


def team_name(t):
    return f"{t.get('placeName', {}).get('default', '')} {t.get('commonName', {}).get('default', t['abbrev'])}".strip()


def fin_name(name, is_fin):
    return f"<span class='fin'>{esc(name)}<i>FIN</i></span>" if is_fin else esc(name)


def game_html(g, cache, fin_stats):
    land = get(f"/gamecenter/{g['id']}/landing")
    away, home = land["awayTeam"], land["homeTeam"]
    last = land.get("gameOutcome", {}).get("lastPeriodType", "REG")
        status = "Jatkoajalla" if last == "OT" else "Voittomaalikisassa" if last == "SO" else "Lopputulos"
