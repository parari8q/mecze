"""Typy na trzech poziomach kursu: mały, średni i duży.

Dla meczu budujemy listę możliwych zakładów (zwycięzca, podwójna szansa, gole, BTTS, kombinacje,
rożne, kartki, strzelcy), każdy z szansą. Szanse na gole i kombinacje biorą się z kursów rynku
(trafniejszych od modelu), rożne, kartki i strzelcy z naszych statystyk. Do poziomu trafia typ,
który ma najwyższą szansę w swoim przedziale kursu i z którym zgadzają się dane (nasz model nie daje
mu wyraźnie mniej niż rynek). Do każdego typu dokładamy krótkie uzasadnienie z liczb.
"""
from __future__ import annotations

TIERS = [("maly", "Mały kurs", 1.15, 1.65), ("sredni", "Średni kurs", 1.65, 2.60), ("duzy", "Duży kurs", 2.60, 7.0)]
TEST_FROM = 2021  # sezony 2014–2020 posłużyły do dopasowania rożnych i kartek, test od 2021/22
AGREE = 0.03  # model może dać do 3 pkt proc. mniej niż rynek, żeby uznać typ za poparty danymi


def _goal_candidates(src: dict, home: str, away: str) -> list[dict]:
    c = []
    def add(key, name, p, kind):
        if p is not None:
            c.append({"key": key, "name": name, "p": p, "kind": kind})
    h, d, a = src["1"], src["X"], src["2"]
    add("1", f"Wygra {home}", h, "1")
    add("2", f"Wygra {away}", a, "2")
    add("X", "Remis", d, "X")
    add("1X", f"{home} nie przegra", h + d, "1")
    add("X2", f"{away} nie przegra", a + d, "2")
    add("12", "Ktoś wygra (bez remisu)", h + a, "12")
    for line in (1.5, 2.5, 3.5):
        add(f"o{line}", f"Powyżej {line} gola", src[f"o{line}"], "over")
        add(f"u{line}", f"Poniżej {line} gola", 1 - src[f"o{line}"], "under")
    add("btts", "Obie drużyny strzelą", src["btts"], "btts")
    add("nbtts", "Nie strzelą obie", 1 - src["btts"], "nbtts")
    names = {"1": home, "2": away}
    for name, p in src.get("combos", []):
        nice = name
        for k, v in names.items():
            if nice.startswith(k + " "):
                nice = f"Wygra {v}" + nice[len(k):]
        nice = nice.replace("1X ", f"{home} nie przegra ").replace("X2 ", f"{away} nie przegra ")
        nice = nice.replace("X i", "Remis i").replace("Gospodarze", home).replace("Goście", away)
        add("c:" + name, nice, p, "combo")
    return c


def candidates(fx: dict) -> list[dict]:
    src = fx.get("market") or fx.get("model")
    if not src:
        return []
    model = fx.get("model") or {}
    out = _goal_candidates(src, fx["home"], fx["away"])
    mod = {x["key"]: x["p"] for x in _goal_candidates(model, fx["home"], fx["away"])} if model.get("1") is not None else {}
    for x in out:
        x["model"] = mod.get(x["key"])
        x["src"] = "rynek" if fx.get("market") else "model"
    cor, crd = fx.get("corners"), fx.get("cards")
    if cor:
        for line in (9.5, 10.5):
            p = cor.get(f"o{line}")
            if p is not None:
                out.append({"key": f"co{line}", "name": f"Powyżej {line} rożnych", "p": p, "kind": "corners", "model": p, "src": "statystyki"})
                out.append({"key": f"cu{line}", "name": f"Poniżej {line} rożnych", "p": 1 - p, "kind": "corners", "model": 1 - p, "src": "statystyki"})
    if crd:
        for line in (3.5, 4.5):
            p = crd.get(f"o{line}")
            if p is not None:
                out.append({"key": f"yo{line}", "name": f"Powyżej {line} żółtych kartek", "p": p, "kind": "cards", "model": p, "src": "statystyki"})
                out.append({"key": f"yu{line}", "name": f"Poniżej {line} żółtych kartek", "p": 1 - p, "kind": "cards", "model": 1 - p, "src": "statystyki"})
    for side in ("home", "away"):
        for s in (fx.get("scorers") or {}).get(side, [])[:2]:
            out.append({"key": "s:" + s["name"], "name": f"{s['name']} strzeli gola", "p": s["p"], "kind": "scorer",
                        "model": s["p"], "src": "statystyki", "player": s})
    for x in out:
        x["p"] = round(float(x["p"]), 4)
        x["odds"] = round(1 / x["p"], 2) if x["p"] > 0 else None
        if x.get("model") is not None:
            x["model"] = round(float(x["model"]), 4)
    return out


def supported(x: dict) -> bool:
    return x.get("model") is None or x["model"] >= x["p"] - AGREE


def pick_tiers(cands: list[dict], per_tier: int = 2) -> list[dict]:
    out = []
    for tid, label, lo, hi in TIERS:
        pool = [x for x in cands if x["odds"] and lo <= x["odds"] < hi and supported(x)]
        # najpierw typy z najlepszym poparciem danych (model ≥ rynek), potem najwyższa szansa
        pool.sort(key=lambda x: -x["p"])
        chosen = []
        for x in pool:
            if len(chosen) >= per_tier:
                break
            if any(_similar(x, y) for y in chosen):
                continue
            chosen.append(x)
        out.append({"id": tid, "label": label, "range": [lo, hi], "picks": chosen})
    return out


def _similar(a: dict, b: dict) -> bool:
    """Nie pokazujemy dwóch niemal takich samych typów w jednym poziomie (np. 'nie przegra' i 'wygra')."""
    if a["kind"] == b["kind"] and a["kind"] in ("over", "under", "corners", "cards", "1", "2"):
        return True
    return False


def reasons(x: dict, fx: dict, th: dict | None, ta: dict | None) -> list[str]:
    """2–3 krótkie zdania z liczbami, które stoją za typem."""
    r = []
    def pc(v):
        return f"{round(v * 100)}%"
    hs, as_ = (th or {}).get("home") or {}, (ta or {}).get("away") or {}
    home, away = fx["home"], fx["away"]
    k = x["kind"]
    src = fx.get("market") or {}
    fair = (fx.get("odds") or {}).get("fair")
    if k in ("1", "2", "12", "X", "combo") and fair:
        r.append(f"Kursy bez marży: {home} {pc(fair[0])}, remis {pc(fair[1])}, {away} {pc(fair[2])}.")
    if k in ("1",) and hs.get("n"):
        w = sum(1 for m in [m for m in (th or {}).get("matches", []) if m["home"]][:hs["n"]] if m["res"] == "W")
        r.append(f"{home} u siebie: {w} wygranych w {hs['n']} meczach, średnio {hs.get('gf') or 0:.1f} gola na mecz.")
    if k in ("2",) and as_.get("n"):
        w = sum(1 for m in [m for m in (ta or {}).get("matches", []) if not m["home"]][:as_["n"]] if m["res"] == "W")
        r.append(f"{away} na wyjeździe: {w} wygranych w {as_['n']} meczach, średnio {as_.get('gf') or 0:.1f} gola na mecz.")
    if k in ("over", "under", "btts", "nbtts", "combo") and src.get("xh") is not None:
        r.append(f"Oczekiwane gole: {src['xh']:.1f} – {src['xa']:.1f} (razem {src['xh'] + src['xa']:.1f}).")
    if k in ("over", "under") and hs.get("n") and as_.get("n"):
        r.append(f"Over 2.5 padło w {pc(hs.get('o25') or 0)} meczów {home} u siebie i {pc(as_.get('o25') or 0)} meczów {away} na wyjeździe.")
    if k in ("btts", "nbtts") and hs.get("n") and as_.get("n"):
        r.append(f"Obie strzelały w {pc(hs.get('btts') or 0)} meczów {home} u siebie i {pc(as_.get('btts') or 0)} meczów {away} na wyjeździe.")
    if k == "corners" and fx.get("corners"):
        c = fx["corners"]
        r.append(f"Rożne w meczach {home} u siebie: średnio {(hs.get('c') or 0) + (hs.get('c_a') or 0):.1f}, {away} na wyjeździe: {(as_.get('c') or 0) + (as_.get('c_a') or 0):.1f}. Szacunek na ten mecz: {c['total']:.1f}.")
    if k == "cards" and fx.get("cards"):
        c = fx["cards"]
        r.append(f"Żółte kartki w meczach {home} u siebie: średnio {(hs.get('y') or 0) + (hs.get('y_a') or 0):.1f}, {away} na wyjeździe: {(as_.get('y') or 0) + (as_.get('y_a') or 0):.1f}. Szacunek na ten mecz: {c['total']:.1f}.")
    if k == "scorer" and x.get("player"):
        s = x["player"]
        r.append(f"{s['name']}: {s['g']} goli w sezonie, {s['g5']} w ostatnich 5 meczach drużyny, w pierwszym składzie {s['starts']} z {s['apps']} razy.")
    if x.get("model") is not None and x.get("src") == "rynek":
        r.append(f"Nasz model ze strzałów i goli daje {pc(x['model'])} (rynek {pc(x['p'])}).")
    return r[:3]


def build(fx: dict, th: dict | None, ta: dict | None) -> list[dict]:
    tiers = pick_tiers(candidates(fx))
    for t in tiers:
        t["picks"] = [{"key": x["key"], "name": x["name"], "p": x["p"], "odds": x["odds"], "model": x.get("model"),
                       "src": x["src"], "kind": x["kind"], "why": reasons(x, fx, th, ta)} for x in t["picks"]]
    return tiers


# ------------------------------------------------------------------ test w przód

def hit(key: str, hg: int, ag: int, st: dict) -> bool | None:
    """Czy typ wszedł (None = nie da się rozliczyć, np. strzelec)."""
    import numpy as np
    from . import model as M
    t = hg + ag
    simple = {"1": hg > ag, "2": ag > hg, "X": hg == ag, "1X": hg >= ag, "X2": ag >= hg, "12": hg != ag,
              "btts": hg > 0 and ag > 0, "nbtts": not (hg > 0 and ag > 0)}
    if key in simple:
        return simple[key]
    if key[0] in "ou" and key[1:].replace(".", "").isdigit():
        return (t > float(key[1:])) == (key[0] == "o")
    if key.startswith("c:"):
        mask = dict(M._MASKS).get(key[2:])
        if mask is None:
            return None
        i, j = min(hg, M.MAX_GOALS), min(ag, M.MAX_GOALS)
        return bool(mask[i, j])
    if key[:2] in ("co", "cu") and "hc" in st and "ac" in st:
        return ((st["hc"] + st["ac"]) > float(key[2:])) == (key[1] == "o")
    if key[:2] in ("yo", "yu") and "hy" in st and "ay" in st:
        return ((st["hy"] + st["ay"]) > float(key[2:])) == (key[1] == "o")
    return None


def backtest(preds: list[dict], first: int, rho: float = -0.08) -> dict:
    """Typy z poziomów liczone tak jak w apce, ale tylko z danych sprzed meczu; rozliczone z wynikiem.
    preds: wynik backtest.predict_walk_forward (model bez wiedzy o przyszłości). Strzelców nie da się
    tu rozliczyć (brak historii składów sprzed meczu), więc test obejmuje gole, kombinacje, rożne i kartki."""
    from collections import defaultdict, deque
    from . import model as M
    from .export import expected_counts, poisson_over, COUNT_PHI
    preds = sorted(preds, key=lambda x: (x["m"].date, x["m"].league))
    rows = defaultdict(list)          # drużyna -> mecze (słowniki jak w profilu)
    lg_recent = defaultdict(lambda: deque(maxlen=380))
    agg = {tid: {"n": 0, "hits": 0, "p": 0.0, "odds": 0.0, "kinds": defaultdict(lambda: [0, 0, 0.0])} for tid, *_ in TIERS}
    by_season = defaultdict(lambda: {tid: [0, 0, 0.0] for tid, *_ in TIERS})
    for x in preds:
        m = x["m"]
        st = m.stats
        if m.season >= first:
            fx = {"home": m.home, "away": m.away, "model": x["p"]}
            anchor = next((k for k in ("bfe", "pin", "avg") if k in m.odds), None)
            if anchor:
                fair = M.devig(m.odds[anchor])
                ou = M.devig(m.odds["ou_avg"])[0] if "ou_avg" in m.odds else None
                lh, la = M.fit_to_market(fair[0], fair[2], ou, rho)
                fx["market"] = M.markets(lh, la, rho)
            cor = expected_counts(rows[m.home], rows[m.away], list(lg_recent[m.league]), "hc", "ac")
            crd = expected_counts(rows[m.home], rows[m.away], list(lg_recent[m.league]), "hy", "ay")
            if cor and len(rows[m.home]) >= 5 and len(rows[m.away]) >= 5:
                fx["corners"] = {"total": cor["total"], "o9.5": poisson_over(cor["total"], 9.5, COUNT_PHI["c"]), "o10.5": poisson_over(cor["total"], 10.5, COUNT_PHI["c"])}
            if crd and len(rows[m.home]) >= 5 and len(rows[m.away]) >= 5:
                fx["cards"] = {"total": crd["total"], "o3.5": poisson_over(crd["total"], 3.5, COUNT_PHI["y"]), "o4.5": poisson_over(crd["total"], 4.5, COUNT_PHI["y"])}
            for t in pick_tiers(candidates(fx)):
                for c in t["picks"]:
                    h = hit(c["key"], m.hg, m.ag, st)
                    if h is None:
                        continue
                    a = agg[t["id"]]
                    a["n"] += 1; a["hits"] += int(h); a["p"] += c["p"]; a["odds"] += c["odds"]
                    kk = a["kinds"][c["kind"]]
                    kk[0] += 1; kk[1] += int(h); kk[2] += c["p"]
                    b = by_season[m.season][t["id"]]
                    b[0] += 1; b[1] += int(h); b[2] += c["p"]
        hc, ac, hy, ay = st.get("hc"), st.get("ac"), st.get("hy"), st.get("ay")
        rows[m.home].append({"c": hc, "c_a": ac, "y": hy, "y_a": ay})
        rows[m.away].append({"c": ac, "c_a": hc, "y": ay, "y_a": hy})
        lg_recent[m.league].append(m)
    out = {"first": first, "tiers": []}
    for tid, label, lo, hi in TIERS:
        a = agg[tid]
        n = max(a["n"], 1)
        out["tiers"].append({"id": tid, "label": label, "range": [lo, hi], "n": a["n"],
                             "hit": round(a["hits"] / n, 4), "pred": round(a["p"] / n, 4),
                             "avg_odds": round(a["odds"] / n, 2),
                             "kinds": {k: {"n": v[0], "hit": round(v[1] / max(v[0], 1), 4), "pred": round(v[2] / max(v[0], 1), 4)}
                                       for k, v in a["kinds"].items()}})
    out["seasons"] = [{"season": s, **{tid: {"n": v[0], "hit": round(v[1] / max(v[0], 1), 4), "pred": round(v[2] / max(v[0], 1), 4)}
                                       for tid, v in d.items()}} for s, d in sorted(by_season.items())]
    return out
