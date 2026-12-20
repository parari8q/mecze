"""Symulacja reszty sezonu (Monte Carlo): szanse na mistrzostwo, top 4 i spadek.

Pozostałe mecze = każda para drużyn gra u siebie i na wyjeździe raz; odejmujemy już rozegrane.
Gole losujemy z rozkładu Poissona z siłami drużyn z modelu.
"""
from __future__ import annotations

import numpy as np

from .sources import Match

ZONES = {  # (miejsca LM, miejsca spadkowe) – uproszczenie, bez baraży
    "pl": (4, 3), "laliga": (4, 3), "seriea": (4, 3), "bundesliga": (4, 2), "ligue1": (3, 2),
}


def remaining(season_matches: list[Match], teams: list[str]) -> list[tuple[str, str]]:
    played = {(m.home, m.away) for m in season_matches}
    return [(h, a) for h in teams for a in teams if h != a and (h, a) not in played]


def simulate(league: str, season_matches: list[Match], table: list[dict], ratings, n: int = 10000,
             seed: int = 7) -> list[dict]:
    teams = [row["team"] for row in table]
    if len(teams) < 10 or ratings is None:
        return []
    idx = {t: k for k, t in enumerate(teams)}
    rem = remaining(season_matches, teams)
    pts0 = np.array([row["pts"] for row in table], float)
    gd0 = np.array([row["gd"] for row in table], float)
    gf0 = np.array([row["gf"] for row in table], float)
    rng = np.random.default_rng(seed)
    pts = np.tile(pts0, (n, 1))
    gd = np.tile(gd0, (n, 1))
    gf = np.tile(gf0, (n, 1))
    if rem:
        lam = np.array([ratings.lambdas(h, a) for h, a in rem])
        hi = np.array([idx[h] for h, _ in rem]); ai = np.array([idx[a] for _, a in rem])
        hg = rng.poisson(lam[:, 0], size=(n, len(rem)))
        ag = rng.poisson(lam[:, 1], size=(n, len(rem)))
        hp = np.where(hg > ag, 3, np.where(hg == ag, 1, 0))
        ap = np.where(ag > hg, 3, np.where(hg == ag, 1, 0))
        for k in range(len(rem)):
            pts[:, hi[k]] += hp[:, k]; pts[:, ai[k]] += ap[:, k]
            gd[:, hi[k]] += hg[:, k] - ag[:, k]; gd[:, ai[k]] += ag[:, k] - hg[:, k]
            gf[:, hi[k]] += hg[:, k]; gf[:, ai[k]] += ag[:, k]
    # kolejność: punkty, bilans, gole, odrobina losu przy pełnym remisie
    key = pts * 1e6 + gd * 1e3 + gf + rng.random(pts.shape) * 0.5
    order = np.argsort(-key, axis=1)
    pos = np.empty_like(order)
    rows = np.arange(n)[:, None]
    pos[rows, order] = np.arange(len(teams))[None, :]
    cl, rel = ZONES.get(league, (4, 3))
    nt = len(teams)
    out = []
    for t, k in idx.items():
        p = pos[:, k]
        out.append({"team": t, "pts_now": int(pts0[k]), "pts_exp": round(float(pts[:, k].mean()), 1),
                    "title": round(float((p == 0).mean()), 4), "cl": round(float((p < cl).mean()), 4),
                    "rel": round(float((p >= nt - rel).mean()), 4),
                    "pos_exp": round(float(p.mean()) + 1, 1),
                    "dist": [round(float((p == j).mean()), 4) for j in range(nt)]})
    out.sort(key=lambda x: x["pos_exp"])
    return out
