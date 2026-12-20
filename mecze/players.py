"""Zawodnicy: gole, strzały, kartki z meczów bieżącego sezonu (publiczne API wyników ESPN).

Dla każdego rozegranego meczu zapisujemy skrót (kto grał, od początku czy z ławki, gole, strzały,
celne, asysty, kartki, faule) w data/players/<liga>.json, więc kolejne uruchomienia dociągają
tylko nowe mecze.

Szansa na gola w najbliższym meczu: oczekiwane gole drużyny × udział zawodnika w golach
i strzałach celnych drużyny (ze ściąganiem do średniej przy małej liczbie meczów) × szansa, że
zagra od początku. To przybliżenie – bez minut, kontuzji i składów.
"""
from __future__ import annotations

import difflib
import json
import math
import os
import time
from datetime import date

from .sources import fetch, slug

CAL = 1.25  # dopasowane na meczach sezonu 2026/27 (przewidywane vs faktyczni strzelcy)
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer"
SLUGS = {"pl": "eng.1", "laliga": "esp.1", "seriea": "ita.1", "bundesliga": "ger.1", "ligue1": "fra.1"}
STATS = {"totalGoals": "g", "totalShots": "sh", "shotsOnTarget": "sot", "goalAssists": "a",
         "yellowCards": "y", "redCards": "r", "foulsCommitted": "f", "ownGoals": "og"}

# nazwy ESPN -> football-data, gdy automatyczne dopasowanie nie wystarcza
ALIASES = {
    "Manchester United": "Man United", "Manchester City": "Man City", "Wolverhampton Wanderers": "Wolves",
    "Nottingham Forest": "Nott'm Forest", "Tottenham Hotspur": "Tottenham", "Newcastle United": "Newcastle",
    "Brighton & Hove Albion": "Brighton", "West Ham United": "West Ham", "Leeds United": "Leeds",
    "AFC Bournemouth": "Bournemouth", "Ipswich Town": "Ipswich", "Leicester City": "Leicester",
    "Coventry City": "Coventry", "Hull City": "Hull", "Sheffield United": "Sheffield United",
    "Atlético Madrid": "Ath Madrid", "Atletico Madrid": "Ath Madrid", "Athletic Club": "Ath Bilbao",
    "Real Sociedad": "Sociedad", "Celta Vigo": "Celta", "Rayo Vallecano": "Vallecano", "Espanyol": "Espanol",
    "Real Betis": "Betis", "Deportivo Alavés": "Alaves", "Alavés": "Alaves", "Racing Santander": "Santander",
    "Real Oviedo": "Oviedo", "Real Valladolid": "Valladolid", "Deportivo La Coruña": "La Coruna", "Deportivo": "La Coruna",
    "Internazionale": "Inter", "AC Milan": "Milan", "AS Roma": "Roma", "Hellas Verona": "Verona",
    "Bayern Munich": "Bayern Munich", "Borussia Dortmund": "Dortmund", "Bayer Leverkusen": "Leverkusen",
    "Eintracht Frankfurt": "Ein Frankfurt", "Borussia Mönchengladbach": "M'gladbach", "VfB Stuttgart": "Stuttgart",
    "VfL Wolfsburg": "Wolfsburg", "1. FC Köln": "FC Koln", "FC Cologne": "FC Koln", "TSG Hoffenheim": "Hoffenheim",
    "SC Freiburg": "Freiburg", "FC Augsburg": "Augsburg", "1. FC Union Berlin": "Union Berlin",
    "Mainz": "Mainz", "1. FSV Mainz 05": "Mainz", "Werder Bremen": "Werder Bremen", "St. Pauli": "St Pauli",
    "FC St. Pauli": "St Pauli", "Hamburg SV": "Hamburg", "Hamburger SV": "Hamburg", "SC Paderborn 07": "Paderborn",
    "SV Elversberg": "Elversberg", "1. FC Heidenheim 1846": "Heidenheim",
    "Paris Saint-Germain": "Paris SG", "Olympique de Marseille": "Marseille", "Marseille": "Marseille",
    "Olympique Lyonnais": "Lyon", "AS Monaco": "Monaco", "Stade Rennais": "Rennes", "Stade Brestois": "Brest",
    "Saint-Étienne": "St Etienne", "AS Saint-Étienne": "St Etienne",
}


def _get(url: str) -> dict:
    return json.loads(fetch(url))


def match_name(name: str, known: list[str]) -> str | None:
    if name in ALIASES and ALIASES[name] in known:
        return ALIASES[name]
    if name in known:
        return name
    norm = {slug(k): k for k in known}
    s = slug(name)
    if s in norm:
        return norm[s]
    for k in known:  # "Brentford" w "Brentford FC" itp.
        if slug(k) and (slug(k) in s or s in slug(k)) and min(len(slug(k)), len(s)) >= 4:
            return k
    best = difflib.get_close_matches(s, list(norm), n=1, cutoff=0.6)
    return norm[best[0]] if best else None


def update(cache_dir: str, league: str, season_start: int, today: date | None = None, pause: float = 0.3) -> dict:
    """Dociąga nowe zakończone mecze ligi do cache. Zwraca słownik id meczu -> skrót."""
    today = today or date.today()
    path = os.path.join(cache_dir, f"{league}.json")
    data = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    if data.get("season") != season_start:
        data = {"season": season_start, "matches": {}}
    ms = data["matches"]
    y, m = season_start, 7
    months = []
    while (y, m) <= (today.year, today.month):
        months.append(f"{y}{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    lg = SLUGS[league]
    new = 0
    for mon in months:
        try:
            sb = _get(f"{ESPN}/{lg}/scoreboard?dates={mon}&limit=400")
        except RuntimeError:
            continue
        for ev in sb.get("events", []):
            if ev["id"] in ms or ev.get("status", {}).get("type", {}).get("name") != "STATUS_FULL_TIME":
                continue
            try:
                summ = _get(f"{ESPN}/{lg}/summary?event={ev['id']}")
            except RuntimeError:
                continue
            ms[ev["id"]] = compact(ev, summ)
            new += 1
            time.sleep(pause)
    os.makedirs(cache_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    data["new"] = new
    return data


def compact(ev: dict, summ: dict) -> dict:
    out = {"date": ev["date"][:10], "teams": []}
    for t in summ.get("rosters", []):
        players = []
        for p in t.get("roster", []):
            st = {s["name"]: s.get("value") for s in p.get("stats", [])}
            if not (p.get("starter") or p.get("subbedIn")):
                continue
            row = {"id": p["athlete"]["id"], "n": p["athlete"].get("displayName", ""),
                   "pos": (p.get("position") or {}).get("abbreviation", ""), "st": int(bool(p.get("starter")))}
            for k, short in STATS.items():
                v = st.get(k)
                if v:
                    row[short] = int(v)
            players.append(row)
        out["teams"].append({"name": t["team"]["displayName"], "home": t.get("homeAway") == "home", "p": players})
    return out


def aggregate(data: dict, known_teams: list[str]) -> dict[str, list[dict]]:
    """Zawodnicy pogrupowani według drużyny (nazwa z football-data), z liczbami za sezon i ostatnie 5 meczów."""
    teams: dict[str, dict] = {}
    team_games: dict[str, list[str]] = {}
    for mid, m in sorted(data.get("matches", {}).items(), key=lambda kv: kv[1]["date"]):
        for t in m["teams"]:
            name = match_name(t["name"], known_teams)
            if not name:
                continue
            team_games.setdefault(name, []).append(m["date"])
            tp = teams.setdefault(name, {})
            for p in t["p"]:
                x = tp.setdefault(p["id"], {"id": p["id"], "name": p["n"], "pos": p["pos"], "apps": 0, "starts": 0,
                                            "g": 0, "sh": 0, "sot": 0, "a": 0, "y": 0, "r": 0, "f": 0, "log": []})
                x["name"], x["apps"], x["starts"] = p["n"], x["apps"] + 1, x["starts"] + p["st"]
                if p["pos"] and p["pos"] != "SUB":
                    x["pos"] = p["pos"]
                for k in ("g", "sh", "sot", "a", "y", "r", "f"):
                    x[k] += p.get(k, 0)
                x["log"].append([m["date"], p["st"], p.get("g", 0), p.get("sot", 0), p.get("sh", 0), p.get("y", 0)])
    out = {}
    for name, tp in teams.items():
        games = team_games.get(name, [])
        last5 = set(games[-5:])
        tg = sum(x["g"] for x in tp.values())
        tsot = sum(x["sot"] for x in tp.values())
        rows = []
        for x in tp.values():
            recent = [l for l in x["log"] if l[0] in last5]
            x["g5"] = sum(l[2] for l in recent)
            x["sot5"] = sum(l[3] for l in recent)
            x["starts5"] = sum(l[1] for l in recent)
            x["team_games"] = len(games)
            x["share_g"] = x["g"] / tg if tg else 0.0
            x["share_sot"] = x["sot"] / tsot if tsot else 0.0
            x["last"] = [[l[0], l[1], l[2], l[3]] for l in x["log"][-5:]]
            del x["log"]
            rows.append(x)
        rows.sort(key=lambda x: (-x["g"], -x["sot"]))
        out[name] = rows
    return out


def scorer_probs(rows: list[dict], team_xg: float, top: int = 6) -> list[dict]:
    """Szansa, że zawodnik strzeli w meczu (przynajmniej 1 gol), dla najgroźniejszych zawodników."""
    out = []
    for x in rows:
        if x["apps"] < 2 or x["pos"] in ("G",):
            continue
        tg = max(x["team_games"], 1)
        # udział w golach i celnych strzałach, ściągany do zera przy małej próbie (k = 2 mecze)
        k = 2
        share = (0.6 * x["share_g"] + 0.4 * x["share_sot"]) * (tg / (tg + k))
        # szansa gry od początku: ostatnie 5 meczów ważniejsze niż cały sezon
        start_p = 0.7 * (x["starts5"] / min(5, tg)) + 0.3 * (x["starts"] / tg)
        exp_share = share * CAL * (start_p + 0.3 * (1 - start_p))  # rezerwowy gra ~20–30 min
        lam = team_xg * exp_share
        p = 1 - math.exp(-lam)
        if p < 0.05:
            continue
        out.append({"name": x["name"], "pos": x["pos"], "p": round(p, 3), "g": x["g"], "g5": x["g5"],
                    "sot5": x["sot5"], "apps": x["apps"], "starts": x["starts"], "hot": x["g5"] >= 3 or (x["g5"] >= 2 and x["sot5"] >= 6)})
    out.sort(key=lambda x: -x["p"])
    return out[:top]


def card_probs(rows: list[dict], top: int = 4) -> list[dict]:
    out = []
    for x in rows:
        if x["apps"] < 4:
            continue
        rate = (x["y"] + 1) / (x["apps"] + 4)  # lekkie ściąganie do ~25%
        start_p = x["starts5"] / min(5, max(x["team_games"], 1))
        p = rate * (0.9 * start_p + 0.3 * (1 - start_p))
        out.append({"name": x["name"], "pos": x["pos"], "p": round(p, 3), "y": x["y"], "apps": x["apps"], "f": x["f"]})
    out.sort(key=lambda x: -x["p"])
    return out[:top]


def load(cache_dir: str, league: str, season_start: int) -> dict:
    path = os.path.join(cache_dir, f"{league}.json")
    if not os.path.exists(path):
        return {"season": season_start, "matches": {}}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data if data.get("season") == season_start else {"season": season_start, "matches": {}}
