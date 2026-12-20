"""Model siły drużyn i prawdopodobieństw wyniku.

Każda drużyna ma siłę ataku i obrony (model Poissona z przewagą własnego boiska), liczoną z ważonej
historii: świeższe mecze ważą więcej (połowiczny zanik HALF_LIFE dni). Zamiast samych goli model może
uczyć się z "goli ze strzałów" (shot xG): ile goli zwykle daje strzał celny i niecelny w danej lidze.
Strzały są stabilniejsze niż gole, więc lepiej mówią o prawdziwej formie.

Z siły ataku i obrony wychodzą oczekiwane gole gospodarzy i gości, a z nich macierz wyników
(Poisson z poprawką Dixona-Colesa na niskie remisy), z której liczymy 1X2, over/under i BTTS.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

from .sources import Match

MAX_GOALS = 10


@dataclass
class Params:
    half_life: float = 180.0   # dni
    window: int = 730          # ile dni historii bierzemy
    shot_weight: float = 0.5   # 0 = same gole, 1 = same "gole ze strzałów"
    prior_k: float = 4.0       # siła ściągania do wartości startowej (w "meczach")
    new_team: float = -0.2     # start beniaminka (atak niżej, obrona słabsza)
    rho: float = -0.08         # poprawka Dixona-Colesa
    iters: int = 25


def shot_coefs(matches: list[Match]) -> tuple[float, float]:
    """Ile goli średnio daje strzał celny i niecelny (najmniejsze kwadraty bez wyrazu wolnego)."""
    X, y = [], []
    for m in matches:
        s = m.stats
        if all(k in s for k in ("hs", "as", "hst", "ast")):
            X.append((s["hst"], max(s["hs"] - s["hst"], 0))); y.append(m.hg)
            X.append((s["ast"], max(s["as"] - s["ast"], 0))); y.append(m.ag)
    if len(y) < 200:
        return 0.30, 0.03
    c, *_ = np.linalg.lstsq(np.array(X, float), np.array(y, float), rcond=None)
    return float(max(c[0], 0.05)), float(max(c[1], 0.0))


def shot_xg(m: Match, coefs: tuple[float, float]) -> tuple[float, float] | None:
    s = m.stats
    if not all(k in s for k in ("hs", "as", "hst", "ast")):
        return None
    a, b = coefs
    return (a * s["hst"] + b * max(s["hs"] - s["hst"], 0), a * s["ast"] + b * max(s["as"] - s["ast"], 0))


@dataclass
class Ratings:
    teams: list[str]
    att: np.ndarray
    dfn: np.ndarray
    mu: float
    home: float
    params: Params
    games: np.ndarray  # ważona liczba meczów drużyny

    def index(self, team: str) -> int | None:
        try:
            return self.teams.index(team)
        except ValueError:
            return None

    def lambdas(self, home: str, away: str) -> tuple[float, float]:
        i, j = self.index(home), self.index(away)
        ai = self.att[i] if i is not None else self.params.new_team
        di = self.dfn[i] if i is not None else self.params.new_team
        aj = self.att[j] if j is not None else self.params.new_team
        dj = self.dfn[j] if j is not None else self.params.new_team
        return math.exp(self.mu + self.home + ai - dj), math.exp(self.mu + aj - di)


def fit(history: list[Match], asof: date, coefs: tuple[float, float], p: Params,
        prev_teams: set[str] | None = None) -> Ratings | None:
    """Dopasowanie sił drużyn jednej ligi na podstawie meczów sprzed dnia `asof`."""
    start = asof - timedelta(days=p.window)
    hist = [m for m in history if start <= m.date < asof]
    if len(hist) < 30:
        return None
    teams = sorted({m.home for m in hist} | {m.away for m in hist})
    idx = {t: k for k, t in enumerate(teams)}
    n = len(teams)
    hi = np.array([idx[m.home] for m in hist])
    ai = np.array([idx[m.away] for m in hist])
    age = np.array([(asof - m.date).days for m in hist], float)
    w = np.power(0.5, age / p.half_life)
    yh = np.array([m.hg for m in hist], float)
    ya = np.array([m.ag for m in hist], float)
    if p.shot_weight > 0:
        for k, m in enumerate(hist):
            x = shot_xg(m, coefs)
            if x:
                yh[k] = (1 - p.shot_weight) * m.hg + p.shot_weight * x[0]
                ya[k] = (1 - p.shot_weight) * m.ag + p.shot_weight * x[1]

    # wartości startowe: beniaminkowie (nie grali w poprzednim sezonie tej ligi) zaczynają słabiej
    prior = np.zeros(n)
    if prev_teams is not None:
        for t, k in idx.items():
            if t not in prev_teams:
                prior[k] = p.new_team
    att, dfn = prior.copy(), prior.copy()
    mu = math.log(max((w * yh).sum() + (w * ya).sum(), 1e-9) / (2 * w.sum()))
    home = 0.2
    games = np.bincount(hi, w, n) + np.bincount(ai, w, n)
    k = p.prior_k
    for _ in range(p.iters):
        lh = np.exp(mu + home + att[hi] - dfn[ai])
        la = np.exp(mu + att[ai] - dfn[hi])
        # atak: stosunek strzelonych do oczekiwanych, ze ściąganiem do wartości startowej
        num = np.bincount(hi, w * yh, n) + np.bincount(ai, w * ya, n)
        den = np.bincount(hi, w * lh, n) + np.bincount(ai, w * la, n)
        raw = att + np.log((num + 1e-6) / (den + 1e-6))
        att = (games * raw + k * prior) / (games + k)
        lh = np.exp(mu + home + att[hi] - dfn[ai])
        la = np.exp(mu + att[ai] - dfn[hi])
        num = np.bincount(ai, w * yh, n) + np.bincount(hi, w * ya, n)   # stracone
        den = np.bincount(ai, w * lh, n) + np.bincount(hi, w * la, n)
        raw = dfn - np.log((num + 1e-6) / (den + 1e-6))
        dfn = (games * raw + k * prior) / (games + k)
        # średni poziom ligi i przewaga gospodarza
        att -= att.mean(); dfn -= dfn.mean()
        lh = np.exp(home + att[hi] - dfn[ai]); la = np.exp(att[ai] - dfn[hi])
        mu = math.log(((w * yh).sum() + (w * ya).sum()) / ((w * lh).sum() + (w * la).sum()))
        home = math.log((w * yh).sum() / (w * np.exp(mu + att[hi] - dfn[ai])).sum())
    return Ratings(teams, att, dfn, mu, home, p, games)


def score_matrix(lh: float, la: float, rho: float = -0.08) -> np.ndarray:
    g = np.arange(MAX_GOALS + 1)
    ph = np.exp(-lh) * np.power(lh, g) / np.array([math.factorial(int(x)) for x in g])
    pa = np.exp(-la) * np.power(la, g) / np.array([math.factorial(int(x)) for x in g])
    m = np.outer(ph, pa)
    # Dixon-Coles: korekta wyników 0:0, 1:0, 0:1, 1:1
    m[0, 0] *= max(1 - lh * la * rho, 0)
    m[0, 1] *= max(1 + lh * rho, 0)
    m[1, 0] *= max(1 + la * rho, 0)
    m[1, 1] *= max(1 - rho, 0)
    return m / m.sum()


def markets(lh: float, la: float, rho: float = -0.08) -> dict:
    m = score_matrix(lh, la, rho)
    hw = float(np.tril(m, -1).sum())
    dr = float(np.trace(m))
    aw = float(np.triu(m, 1).sum())
    tot = np.add.outer(np.arange(MAX_GOALS + 1), np.arange(MAX_GOALS + 1))
    out = {"xh": lh, "xa": la, "1": hw, "X": dr, "2": aw,
           "btts": float(m[1:, 1:].sum())}
    for line in (1.5, 2.5, 3.5):
        out[f"o{line}"] = float(m[tot > line].sum())
    out["combos"] = combos(m)
    flat = [(float(m[i, j]), i, j) for i in range(6) for j in range(6)]
    flat.sort(reverse=True)
    out["scores"] = [[i, j, round(pr, 4)] for pr, i, j in flat[:6]]
    return out


def devig(odds: tuple[float, ...]) -> list[float]:
    """Kursy -> prawdopodobieństwa bez marży bukmachera (proporcjonalnie)."""
    inv = [1 / o for o in odds]
    s = sum(inv)
    return [x / s for x in inv]


def margin(odds: tuple[float, ...]) -> float:
    return sum(1 / o for o in odds) - 1


# kombinacje w jednym meczu (bet builder): liczone z tej samej macierzy wyników, więc uwzględniają,
# że np. wygrana faworyta i over 2.5 często idą w parze
COMBOS = [
    ("1 i over 2.5", lambda i, j: i > j and i + j > 2),
    ("1 i over 1.5", lambda i, j: i > j and i + j > 1),
    ("1 i BTTS", lambda i, j: i > j and j > 0),
    ("1 i BTTS nie", lambda i, j: i > j and j == 0),
    ("2 i over 2.5", lambda i, j: j > i and i + j > 2),
    ("2 i over 1.5", lambda i, j: j > i and i + j > 1),
    ("2 i BTTS", lambda i, j: j > i and i > 0),
    ("2 i BTTS nie", lambda i, j: j > i and i == 0),
    ("X i under 2.5", lambda i, j: i == j and i + j < 3),
    ("BTTS i over 2.5", lambda i, j: i > 0 and j > 0 and i + j > 2),
    ("BTTS nie i under 2.5", lambda i, j: (i == 0 or j == 0) and i + j < 3),
    ("1X i under 3.5", lambda i, j: i >= j and i + j < 4),
    ("X2 i under 3.5", lambda i, j: j >= i and i + j < 4),
    ("1X i BTTS", lambda i, j: i >= j and i > 0 and j > 0),
    ("X2 i BTTS", lambda i, j: j >= i and i > 0 and j > 0),
    ("Gospodarze strzelą 2+", lambda i, j: i >= 2),
    ("Goście strzelą 2+", lambda i, j: j >= 2),
    ("Gole w przedziale 2–3", lambda i, j: 2 <= i + j <= 3),
]


_I, _J = np.meshgrid(np.arange(MAX_GOALS + 1), np.arange(MAX_GOALS + 1), indexing="ij")
_MASKS = [(name, np.vectorize(f)(_I, _J)) for name, f in COMBOS]


def combos(m: np.ndarray) -> list[list]:
    return [[name, round(float(m[mask].sum()), 4)] for name, mask in _MASKS]


def fit_to_market(p_home: float, p_away: float, p_over: float | None, rho: float = -0.08,
                  start: tuple[float, float] = (1.4, 1.1)) -> tuple[float, float]:
    """Oczekiwane gole (gospodarze, goście), przy których model odtwarza kursy rynku
    (szansę wygranej gospodarzy, gości i over 2.5). Dzięki temu kombinacje i dokładne wyniki
    opierają się na trafniejszym rynku, a nie na samym modelu."""
    def loss(lh, la):
        mk = score_matrix(lh, la, rho)
        hw, aw = float(np.tril(mk, -1).sum()), float(np.triu(mk, 1).sum())
        e = (hw - p_home) ** 2 + (aw - p_away) ** 2
        if p_over is not None:
            tot = _I + _J
            e += (float(mk[tot > 2.5].sum()) - p_over) ** 2
        return e
    lh, la = start
    best = loss(lh, la)
    step = 0.4
    while step > 0.002:
        improved = False
        for dh, da in ((step, 0), (-step, 0), (0, step), (0, -step), (step, step), (-step, -step), (step, -step), (-step, step)):
            h2, a2 = max(lh + dh, 0.05), max(la + da, 0.05)
            v = loss(h2, a2)
            if v < best:
                best, lh, la, improved = v, h2, a2, True
        if not improved:
            step /= 2
    return lh, la
