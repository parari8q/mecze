"""Typer: typowanie dokładnych wyników jak w zabawie ze znajomymi.
Punkty: 3 za dokładny wynik, 1 za trafionego zwycięzcę albo remis, 0 za resztę.

Strategie porównujemy uczciwie: typ na mecz powstaje tylko z danych sprzed meczu (model z testu w przód
albo kursy przedmeczowe). Najlepszą wybieramy na sezonach 2021/22–2024/25 i dopiero potem sprawdzamy
na ostatnim pełnym sezonie, którego wybór nie widział.
"""
from __future__ import annotations

import numpy as np

from . import model as M
from .sources import Match

N = 7  # typujemy wyniki od 0:0 do 6:6
SELECT_FROM, SELECT_TO = 2021, 2024
CHOSEN = "rynek_max"

STRATEGIES = {
    "rynek_max": "Rynek, najwięcej punktów: z kursów liczymy rozkład wyników i typujemy wynik z największą oczekiwaną liczbą punktów",
    "model_max": "Model, najwięcej punktów: to samo, ale z naszego modelu (gole + xG ze strzałów)",
    "faworyt_10": "Faworyt po kursach wygrywa 1:0 (1:1 przy remisie jako faworycie)",
    "faworyt_21": "Faworyt po kursach wygrywa 2:1",
    "rynek_mode": "Rynek, najczęstszy wynik (najbardziej prawdopodobny dokładny wynik)",
    "model_mode": "Model, najczęstszy wynik",
    "dom_21": "Zawsze 2:1 dla gospodarzy",
    "remis_11": "Zawsze 1:1",
}


def points(pick: tuple[int, int], hg: int, ag: int) -> int:
    i, j = pick
    if (i, j) == (hg, ag):
        return 3
    return 1 if np.sign(i - j) == np.sign(hg - ag) else 0


def best_ev(mat: np.ndarray) -> tuple[int, int]:
    """Wynik z największą oczekiwaną liczbą punktów: 2·P(dokładny) + P(ten sam zwycięzca/remis)."""
    hw, dr, aw = float(np.tril(mat, -1).sum()), float(np.trace(mat)), float(np.triu(mat, 1).sum())
    best, pick = -1.0, (1, 1)
    for i in range(N):
        for j in range(N):
            po = hw if i > j else (dr if i == j else aw)
            ev = 2 * float(mat[i, j]) + po
            if ev > best:
                best, pick = ev, (i, j)
    return pick


def mode(mat: np.ndarray) -> tuple[int, int]:
    k = np.unravel_index(np.argmax(mat[:N, :N]), (N, N))
    return int(k[0]), int(k[1])


def market_matrix(m: Match, rho: float = -0.08):
    a = m.odds.get("pin") or m.odds.get("bfe") or m.odds.get("avg")
    if not a:
        return None, None
    f = M.devig(a)
    ou = m.odds.get("ou_pin") or m.odds.get("ou_avg")
    lh, la = M.fit_to_market(f[0], f[2], M.devig(ou)[0] if ou else None, rho)
    return M.score_matrix(lh, la, rho), f


def picks(m: Match, model_p: dict | None, rho: float = -0.08) -> dict[str, tuple[int, int]]:
    out = {"dom_21": (2, 1), "remis_11": (1, 1)}
    if model_p:
        mm = M.score_matrix(model_p["xh"], model_p["xa"], rho)
        out["model_max"], out["model_mode"] = best_ev(mm), mode(mm)
    mk, f = market_matrix(m, rho)
    if mk is not None:
        out["rynek_max"], out["rynek_mode"] = best_ev(mk), mode(mk)
        fav = int(np.argmax(f))
        out["faworyt_10"] = [(1, 0), (1, 1), (0, 1)][fav]
        out["faworyt_21"] = [(2, 1), (1, 1), (1, 2)][fav]
    return out


def simulate(preds: list[dict], first: int = 2021) -> dict:
    """preds: wynik backtest.predict_walk_forward. Zwraca tabelę punktów i listy meczów."""
    table: dict = {}
    rows: dict = {}
    for x in preds:
        m = x["m"]
        if m.season < first:
            continue
        pk = picks(m, x["p"])
        if CHOSEN not in pk:
            continue
        for k, v in pk.items():
            t = table.setdefault(m.league, {}).setdefault(m.season, {}).setdefault(k, [0, 0, 0, 0])
            pt = points(v, m.hg, m.ag)
            t[0] += pt; t[1] += 1; t[2] += pt == 3; t[3] += pt >= 1
        c = pk[CHOSEN]
        rows.setdefault(m.league, {}).setdefault(m.season, []).append(
            [m.date.isoformat(), m.home, m.away, m.hg, m.ag, c[0], c[1], points(c, m.hg, m.ag)])
    return {"table": table, "rows": rows}


def ranking(table: dict, seasons: range) -> list[dict]:
    agg: dict = {}
    for lg in table.values():
        for s, st in lg.items():
            if s in seasons:
                for k, v in st.items():
                    a = agg.setdefault(k, [0, 0, 0, 0])
                    for i in range(4):
                        a[i] += v[i]
    out = [{"id": k, "pts": v[0], "n": v[1], "exact": v[2], "hits": v[3], "ppm": round(v[0] / v[1], 3) if v[1] else None}
           for k, v in agg.items()]
    out.sort(key=lambda r: -(r["ppm"] or 0))
    return out
