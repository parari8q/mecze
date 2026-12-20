"""Pobieranie danych z football-data.co.uk (wyniki, statystyki meczowe, kursy bukmacherów).

Pliki CSV są cache'owane w data/raw/<sezon>/<liga>.csv. Zakończone sezony pobieramy raz,
bieżący sezon i plik z nadchodzącymi meczami (fixtures.csv) odświeżamy przy każdym uruchomieniu.
"""
from __future__ import annotations

import csv
import io
import os
import ssl
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime

BASE = "https://football-data.co.uk"

# kod football-data -> (id w apce, nazwa, kraj)
LEAGUES = {
    "E0": ("pl", "Premier League", "Anglia"),
    "SP1": ("laliga", "La Liga", "Hiszpania"),
    "I1": ("seriea", "Serie A", "Włochy"),
    "D1": ("bundesliga", "Bundesliga", "Niemcy"),
    "F1": ("ligue1", "Ligue 1", "Francja"),
}
FIRST_SEASON = 2005  # 2005/06: od tego sezonu wszystkie 5 lig mają strzały, rożne i kartki
UA = "Mozilla/5.0 (mecze-app; +https://github.com)"


def season_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def current_season(today: date | None = None) -> int:
    today = today or date.today()
    return today.year if today.month >= 7 else today.year - 1


def _ctx():
    cert = os.environ.get("SSL_CERT_FILE") or os.path.expanduser("~/.ccr/ca-bundle.crt")
    return ssl.create_default_context(cafile=cert) if os.path.exists(cert) else ssl.create_default_context()


def fetch(url: str, tries: int = 4) -> bytes:
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, context=_ctx(), timeout=60) as r:
                return r.read()
        except Exception as e:  # sieć bywa kapryśna
            err = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"Nie udało się pobrać {url}: {err}")


def download(raw_dir: str, today: date | None = None, refresh_current: bool = True) -> None:
    cur = current_season(today)
    for start in range(FIRST_SEASON, cur + 1):
        code = season_code(start)
        for div in LEAGUES:
            path = os.path.join(raw_dir, code, f"{div}.csv")
            if os.path.exists(path) and (start < cur or not refresh_current):
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                data = fetch(f"{BASE}/mmz4281/{code}/{div}.csv")
            except RuntimeError:
                if start == cur:  # nowy sezon mógł jeszcze nie ruszyć
                    continue
                raise
            with open(path, "wb") as f:
                f.write(data)
    if refresh_current or not os.path.exists(os.path.join(raw_dir, "fixtures.csv")):
        with open(os.path.join(raw_dir, "fixtures.csv"), "wb") as f:
            f.write(fetch(f"{BASE}/fixtures.csv"))


# ---------------------------------------------------------------- parsowanie

@dataclass
class Match:
    league: str
    season: int
    date: date
    time: str
    home: str
    away: str
    hg: int | None = None
    ag: int | None = None
    hthg: int | None = None
    htag: int | None = None
    stats: dict = field(default_factory=dict)  # hs, as, hst, ast, hc, ac, hf, af, hy, ay, hr, ar
    odds: dict = field(default_factory=dict)   # 'avg': (h,d,a), 'max':..., 'pin':..., 'pinc': zamknięcie, 'ou_avg': (over, under) ...
    referee: str = ""

    @property
    def played(self) -> bool:
        return self.hg is not None and self.ag is not None

    @property
    def key(self) -> str:
        return f"{self.league}-{self.date.isoformat()}-{slug(self.home)}-{slug(self.away)}"


def slug(s: str) -> str:
    out = []
    for ch in s.lower():
        if ch.isalnum():
            out.append(ch)
        elif out and out[-1] != "-":
            out.append("-")
    return "".join(out).strip("-")


def _date(s: str) -> date | None:
    s = s.strip()
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _int(row, k):
    v = (row.get(k) or "").strip()
    try:
        return int(float(v))
    except ValueError:
        return None


def _f(row, k):
    v = (row.get(k) or "").strip()
    try:
        x = float(v)
        return x if x > 1.0 else None
    except ValueError:
        return None


def _triple(row, *prefixes):
    """Pierwsza kompletna trójka kursów 1X2 z podanych przedrostków (np. 'Avg', 'BbAv')."""
    for p in prefixes:
        if isinstance(p, tuple):
            keys = p
        else:
            keys = (p + "H", p + "D", p + "A")
        t = tuple(_f(row, k) for k in keys)
        if all(t):
            return t
    return None


def _pair(row, *pairs):
    for o, u in pairs:
        a, b = _f(row, o), _f(row, u)
        if a and b:
            return (a, b)
    return None


ODDS_1X2 = {
    "avg": ("Avg", ("BbAvH", "BbAvD", "BbAvA")),
    "max": ("Max", ("BbMxH", "BbMxD", "BbMxA")),
    "pin": ("PS",),
    "b365": ("B365",),
    "bfe": ("BFE",),
    "bfec": ("BFEC",),
    "avgc": ("AvgC",),
    "maxc": ("MaxC",),
    "pinc": ("PSC",),
    "b365c": ("B365C",),
}
ODDS_OU = {
    "ou_avg": (("Avg>2.5", "Avg<2.5"), ("BbAv>2.5", "BbAv<2.5")),
    "ou_max": (("Max>2.5", "Max<2.5"), ("BbMx>2.5", "BbMx<2.5")),
    "ou_pin": (("P>2.5", "P<2.5"),),
    "ou_b365": (("B365>2.5", "B365<2.5"),),
    "ou_avgc": (("AvgC>2.5", "AvgC<2.5"),),
    "ou_pinc": (("PC>2.5", "PC<2.5"),),
}
STAT_COLS = {"hs": "HS", "as": "AS", "hst": "HST", "ast": "AST", "hc": "HC", "ac": "AC",
             "hf": "HF", "af": "AF", "hy": "HY", "ay": "AY", "hr": "HR", "ar": "AR"}


def parse_rows(text: str, season: int | None, only_leagues=None) -> list[Match]:
    text = text.lstrip("\ufeff")
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        div = (row.get("Div") or "").strip()
        if div not in LEAGUES or (only_leagues and div not in only_leagues):
            continue
        d = _date(row.get("Date") or "")
        home, away = (row.get("HomeTeam") or "").strip(), (row.get("AwayTeam") or "").strip()
        if not d or not home or not away:
            continue
        m = Match(league=LEAGUES[div][0], season=season if season is not None else current_season(d), date=d,
                  time=(row.get("Time") or "").strip(), home=home, away=away,
                  hg=_int(row, "FTHG"), ag=_int(row, "FTAG"), hthg=_int(row, "HTHG"), htag=_int(row, "HTAG"),
                  referee=(row.get("Referee") or "").strip())
        for k, col in STAT_COLS.items():
            v = _int(row, col)
            if v is not None:
                m.stats[k] = v
        for k, prefixes in ODDS_1X2.items():
            t = _triple(row, *[p for p in prefixes if p])
            if t:
                m.odds[k] = t
        for k, pairs in ODDS_OU.items():
            t = _pair(row, *pairs)
            if t:
                m.odds[k] = t
        out.append(m)
    return out


def read_text(path: str) -> str:
    raw = open(path, "rb").read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:  # starsze pliki są w latin-1
        return raw.decode("latin-1")


def load_all(raw_dir: str, today: date | None = None) -> tuple[list[Match], list[Match]]:
    """Zwraca (rozegrane i zaplanowane mecze z plików sezonów, nadchodzące z fixtures.csv)."""
    matches: list[Match] = []
    for code in sorted(os.listdir(raw_dir)):
        sdir = os.path.join(raw_dir, code)
        if not os.path.isdir(sdir):
            continue
        start = 2000 + int(code[:2]) if int(code[:2]) < 90 else 1900 + int(code[:2])
        for fn in sorted(os.listdir(sdir)):
            matches.extend(parse_rows(read_text(os.path.join(sdir, fn)), start))
    played = [m for m in matches if m.played]
    upcoming: list[Match] = []
    fx = os.path.join(raw_dir, "fixtures.csv")
    if os.path.exists(fx):
        upcoming = parse_rows(read_text(fx), None)
        done = {m.key for m in played}
        upcoming = [m for m in upcoming if m.key not in done and not m.played]
    played.sort(key=lambda m: (m.date, m.time, m.league, m.home))
    upcoming.sort(key=lambda m: (m.date, m.time, m.league, m.home))
    return played, upcoming
