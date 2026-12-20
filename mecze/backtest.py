"""Uczciwy test modelu "w przód": dla każdego tygodnia model zna tylko mecze rozegrane wcześniej,
przewiduje mecze z tego tygodnia, a potem porównujemy to z wynikiem i z kursami bukmacherów.

Zakłady w symulacji: stawka 1 j. na typ, gdy model widzi przewagę (value) nad najlepszym dostępnym
kursem przedmeczowym (Max). Wynik liczymy po tych kursach, bez podatku.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import timedelta

from . import model as M
from .sources import Match


def weeks(matches: list[Match]):
    by = defaultdict(list)
    for m in matches:
        monday = m.date - timedelta(days=m.date.weekday())
        by[monday].append(m)
    for k in sorted(by):
        yield k, by[k]


def season_teams(matches: list[Match]) -> dict[int, set[str]]:
    out = defaultdict(set)
    for m in matches:
        out[m.season].update((m.home, m.away))
    return out


def predict_walk_forward(matches: list[Match], p: M.Params, first_season: int) -> list[dict]:
    """Zwraca listę przewidywań (jedno na mecz) dla sezonów >= first_season, liga po lidze."""
    by_league = defaultdict(list)
    for m in matches:
        by_league[m.league].append(m)
    out = []
    for league, ms in by_league.items():
        ms.sort(key=lambda m: m.date)
        teams = season_teams(ms)
        coefs_cache = {}
        for monday, wk in weeks([m for m in ms if m.season >= first_season]):
            season = wk[0].season
            if season not in coefs_cache:  # współczynniki strzałów z sezonów sprzed testowanego
                coefs_cache[season] = M.shot_coefs([m for m in ms if m.season < season and m.season >= season - 5])
            r = M.fit(ms, monday, coefs_cache[season], p, teams.get(season - 1))
            if r is None:
                continue
            for m in wk:
                lh, la = r.lambdas(m.home, m.away)
                mk = M.markets(lh, la, p.rho)
                out.append({"m": m, "p": mk})
    return out


def logloss_1x2(probs, m: Match) -> float:
    k = 0 if m.hg > m.ag else (1 if m.hg == m.ag else 2)
    return -math.log(max(probs[k], 1e-9))


def outcome(m: Match) -> int:
    return 0 if m.hg > m.ag else (1 if m.hg == m.ag else 2)


def evaluate(preds: list[dict], edge: float = 0.05, max_odds: float = 6.0) -> dict:
    """Trafność modelu vs rynek i wynik symulowanych zakładów."""
    ll_model = ll_mkt = ll_close = 0.0
    n = n_close = 0
    bets = []
    ou_bets = []
    for x in preds:
        m, p = x["m"], x["p"]
        pr = (p["1"], p["X"], p["2"])
        mk = m.odds.get("pin") or m.odds.get("avg")
        if not mk:
            continue
        mp = M.devig(mk)
        ll_model += logloss_1x2(pr, m)
        ll_mkt += logloss_1x2(mp, m)
        n += 1
        close = m.odds.get("pinc") or m.odds.get("avgc")
        best = m.odds.get("max")
        if best:
            o = outcome(m)
            for k in range(3):
                ev = pr[k] * best[k] - 1
                if ev > edge and best[k] <= max_odds:
                    clv = None
                    if close:
                        cp = M.devig(close)[k]
                        clv = best[k] * cp - 1  # czy kurs, który wzięliśmy, był lepszy od "prawdziwego" na zamknięciu
                    bets.append({"date": m.date.isoformat(), "league": m.league, "season": m.season,
                                 "pick": "1X2"[k], "odds": best[k], "p": pr[k], "ev": ev,
                                 "win": int(o == k), "profit": (best[k] - 1) if o == k else -1.0, "clv": clv})
        oub = m.odds.get("ou_max")
        if oub:
            over = (m.hg + m.ag) > 2.5
            for k, (pp, odd, won) in enumerate(((p["o2.5"], oub[0], over), (1 - p["o2.5"], oub[1], not over))):
                if pp * odd - 1 > edge and odd <= max_odds:
                    ou_bets.append({"date": m.date.isoformat(), "league": m.league, "season": m.season,
                                    "pick": "over" if k == 0 else "under", "odds": odd, "p": pp,
                                    "win": int(won), "profit": (odd - 1) if won else -1.0})
    return {"n": n, "ll_model": ll_model / max(n, 1), "ll_market": ll_mkt / max(n, 1),
            "bets": bets, "ou_bets": ou_bets}


def summarize(bets: list[dict]) -> dict:
    if not bets:
        return {"n": 0, "roi": None, "profit": 0.0, "hit": None}
    prof = sum(b["profit"] for b in bets)
    n = len(bets)
    var = sum((b["profit"] - prof / n) ** 2 for b in bets) / max(n - 1, 1)
    se = math.sqrt(var / n)
    clvs = [b["clv"] for b in bets if b.get("clv") is not None]
    return {"n": n, "profit": round(prof, 1), "roi": round(prof / n, 4),
            "roi_lo": round(prof / n - 1.96 * se, 4), "roi_hi": round(prof / n + 1.96 * se, 4),
            "hit": round(sum(b["win"] for b in bets) / n, 4),
            "avg_odds": round(sum(b["odds"] for b in bets) / n, 2),
            "clv": round(sum(clvs) / len(clvs), 4) if clvs else None}


def line_shopping(matches: list[Match], first_season: int, book: str = "max", edge: float = 0.02,
                  max_odds: float = 5.0, anchors=("pin", "bfe")) -> list[dict]:
    """Strategia "ostra kotwica": uczciwa cena = kurs Pinnacle/Betfair bez marży (przedmeczowy),
    zakład, gdy kurs bukmachera `book` jest od niej wyższy o więcej niż `edge`."""
    bets = []
    for m in matches:
        if m.season < first_season:
            continue
        a = next((m.odds[k] for k in anchors if k in m.odds), None)
        b = m.odds.get(book)
        if not a or not b:
            continue
        fair = M.devig(a)
        o = outcome(m)
        close = m.odds.get("pinc") or m.odds.get("bfec")
        for k in range(3):
            ev = fair[k] * b[k] - 1
            if ev > edge and b[k] <= max_odds:
                clv = b[k] * M.devig(close)[k] - 1 if close else None
                bets.append({"date": m.date.isoformat(), "league": m.league, "season": m.season,
                             "pick": "1X2"[k], "odds": b[k], "p": fair[k], "ev": ev, "win": int(o == k),
                             "profit": (b[k] - 1) if o == k else -1.0, "clv": clv})
    return bets
