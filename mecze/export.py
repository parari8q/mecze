"""Eksport danych dla aplikacji (pliki JSON w katalogu strony).

  python -m mecze.export --raw data/raw --out _site/data [--no-download] [--backtest-from 2014]
"""
from __future__ import annotations

import argparse
import json
import math
import os
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from . import backtest as B
from . import model as M
from . import sources as S
from . import sim as SIM
from . import ledger as L
from . import players as PL
from . import typer as TY
from . import tiers as TI

PARAMS = M.Params()  # wybrane w teście w przód (README: "Jak wybrano model")
LEAGUE_INFO = {v[0]: {"id": v[0], "name": v[1], "country": v[2], "code": k} for k, v in S.LEAGUES.items()}
VALUE_EDGE = 0.05   # próg "value" modelu w teście
ANCHORS = ("bfe", "pin", "avg")
SHOP_EDGE = 0.02    # okazja kursowa: najlepszy kurs > uczciwa cena o 2%
SHOP_MAX_ODDS = 5.0


def r(x, n=3):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return None
    return round(float(x), n)


# ------------------------------------------------------------------ statystyki drużyn

def team_rows(matches: list[S.Match], team: str, coefs) -> list[dict]:
    """Mecze drużyny z jej perspektywy (najnowsze na końcu)."""
    out = []
    for m in matches:
        if team not in (m.home, m.away):
            continue
        h = m.home == team
        s = m.stats
        sx = M.shot_xg(m, coefs)
        def g(a, b):
            if a in s and b in s:
                return (s[a], s[b]) if h else (s[b], s[a])
            return (None, None)
        shots, shots_ag = g("hs", "as")
        sot, sot_ag = g("hst", "ast")
        cor, cor_ag = g("hc", "ac")
        fouls, fouls_ag = g("hf", "af")
        y, y_ag = g("hy", "ay")
        red, red_ag = g("hr", "ar")
        gf, ga = (m.hg, m.ag) if h else (m.ag, m.hg)
        out.append({
            "date": m.date.isoformat(), "home": h, "opp": m.away if h else m.home,
            "gf": gf, "ga": ga, "res": "W" if gf > ga else ("D" if gf == ga else "L"),
            "ht": [m.hthg, m.htag] if h else [m.htag, m.hthg],
            "sh": shots, "sh_a": shots_ag, "sot": sot, "sot_a": sot_ag,
            "xg": r(sx[0] if h else sx[1], 2) if sx else None, "xg_a": r(sx[1] if h else sx[0], 2) if sx else None,
            "c": cor, "c_a": cor_ag, "f": fouls, "f_a": fouls_ag, "y": y, "y_a": y_ag, "rc": red, "rc_a": red_ag,
        })
    return out


def avg(rows, k):
    v = [x[k] for x in rows if x.get(k) is not None]
    return r(sum(v) / len(v), 2) if v else None


def share(rows, pred):
    return r(sum(1 for x in rows if pred(x)) / len(rows), 3) if rows else None


def profile(rows: list[dict]) -> dict:
    keys = ("gf", "ga", "sh", "sh_a", "sot", "sot_a", "xg", "xg_a", "c", "c_a", "f", "f_a", "y", "y_a")
    d = {k: avg(rows, k) for k in keys}
    d["n"] = len(rows)
    d["pts"] = sum(3 if x["res"] == "W" else (1 if x["res"] == "D" else 0) for x in rows)
    d["o25"] = share(rows, lambda x: x["gf"] + x["ga"] > 2.5)
    d["btts"] = share(rows, lambda x: x["gf"] > 0 and x["ga"] > 0)
    d["cs"] = share(rows, lambda x: x["ga"] == 0)
    d["fts"] = share(rows, lambda x: x["gf"] == 0)
    sot = [x for x in rows if x.get("sot") and x.get("sh")]
    d["sot_pct"] = r(sum(x["sot"] for x in sot) / max(sum(x["sh"] for x in sot), 1), 3) if sot else None
    d["conv"] = r(sum(x["gf"] for x in sot) / max(sum(x["sot"] for x in sot), 1), 3) if sot else None
    xg = [x for x in rows if x.get("xg") is not None]
    d["g_minus_xg"] = r(sum(x["gf"] - x["xg"] for x in xg), 2) if xg else None
    d["ga_minus_xga"] = r(sum(x["ga"] - x["xg_a"] for x in xg), 2) if xg else None
    return d


def standings(matches: list[S.Match]) -> list[dict]:
    t = defaultdict(lambda: {"p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "pts": 0, "form": []})
    for m in matches:
        for team, gf, ga in ((m.home, m.hg, m.ag), (m.away, m.ag, m.hg)):
            x = t[team]
            x["p"] += 1; x["gf"] += gf; x["ga"] += ga
            res = "W" if gf > ga else ("D" if gf == ga else "L")
            x["w" if res == "W" else ("d" if res == "D" else "l")] += 1
            x["pts"] += 3 if res == "W" else (1 if res == "D" else 0)
            x["form"].append(res)
    rows = [{"team": k, **v, "gd": v["gf"] - v["ga"], "form": "".join(v["form"][-5:])} for k, v in t.items()]
    rows.sort(key=lambda x: (-x["pts"], -x["gd"], -x["gf"], x["team"]))
    for i, x in enumerate(rows):
        x["pos"] = i + 1
    return rows


def expected_counts(rows_h: list[dict], rows_a: list[dict], lg_rows: list[S.Match], key_h: str, key_a: str):
    """Oczekiwana liczba (rożnych, kartek) w meczu: średnia ligi × siła drużyny × słabość rywala."""
    hv = [m.stats[key_h] for m in lg_rows if key_h in m.stats]
    av = [m.stats[key_a] for m in lg_rows if key_a in m.stats]
    if not hv or not av:
        return None
    lh, la = sum(hv) / len(hv), sum(av) / len(av)
    base = (lh + la) / 2
    short = {"hc": "c", "hy": "y"}[key_h]
    def ratio(rows, k):
        v = [x[k] for x in rows[-20:] if x.get(k) is not None]
        return (sum(v) / len(v)) / base if v and base else 1.0
    eh = lh * ratio(rows_h, short) * ratio(rows_a, short + "_a")
    ea = la * ratio(rows_a, short) * ratio(rows_h, short + "_a")
    # forma drużyn tłumaczy tylko część różnic: ściągamy szacunek w stronę średniej ligi
    # (współczynnik dopasowany na sezonach 2014–2020, sprawdzony na 2021+)
    s = COUNT_SHRINK[short]
    eh, ea = lh + s * (eh - lh), la + s * (ea - la)
    return {"h": r(eh, 2), "a": r(ea, 2), "total": r(eh + ea, 2)}


def poisson_over(lam: float, line: float, phi: float = 1.0) -> float:
    """P(liczba > line). phi > 1: rozkład ujemny dwumianowy (wariancja = phi × średnia)."""
    k = int(math.floor(line))
    if phi <= 1.0001:
        cdf = sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k + 1))
    else:
        rr, q = lam / (phi - 1), 1 / phi
        cdf = sum(math.exp(math.lgamma(i + rr) - math.lgamma(rr) - math.lgamma(i + 1) + rr * math.log(q) + i * math.log(1 - q))
                  for i in range(k + 1))
    return 1 - cdf


# rożne i kartki: ściąganie do średniej ligi i rozrzut, dopasowane na 2014–2020 (test 2021+ w tiers.backtest)
COUNT_SHRINK = {"c": 0.32, "y": 0.35}
COUNT_PHI = {"c": 1.15, "y": 1.0}


# ------------------------------------------------------------------ eksport

def build(raw: str, out: str, download: bool = True, backtest_from: int = 2014, today: date | None = None,
          ledger_path: str | None = "state/ledger.json", players_dir: str | None = "data/players") -> dict:
    today = today or date.today()
    if download:
        S.download(raw, today)
    played, upcoming = S.load_all(raw, today)
    upcoming = [m for m in upcoming if m.date >= today]  # wczorajsze czekają na wynik, nie pokazujemy ich
    os.makedirs(out, exist_ok=True)
    cur = S.current_season(today)

    by_league = defaultdict(list)
    for m in played:
        by_league[m.league].append(m)

    fixtures = []
    league_files = {}
    for lid, info in LEAGUE_INFO.items():
        ms = by_league.get(lid, [])
        if not ms:
            continue
        coefs = M.shot_coefs([m for m in ms if m.season >= cur - 5])
        season_ms = [m for m in ms if m.season == cur]
        prev = {m.home for m in ms if m.season == cur - 1} | {m.away for m in ms if m.season == cur - 1}
        rt = M.fit(ms, today + timedelta(days=1), coefs, PARAMS, prev)
        table = standings(season_ms)
        teams = {}
        recent_lg = [m for m in ms if m.date >= today - timedelta(days=400)]
        for row in table:
            t = row["team"]
            rows_all = team_rows(season_ms, t, coefs)
            i = rt.index(t) if rt else None
            teams[t] = {
                "name": t, "slug": S.slug(t),
                "season": profile(rows_all),
                "home": profile([x for x in rows_all if x["home"]]),
                "away": profile([x for x in rows_all if not x["home"]]),
                "last5": profile(rows_all[-5:]),
                "matches": rows_all[-38:][::-1],
                "rating": {"att": r(rt.att[i]), "def": r(rt.dfn[i])} if i is not None else None,
            }
        # siła drużyn jako "gole na mecz przeciw średniemu rywalowi"
        if rt:
            for t, v in teams.items():
                if v["rating"]:
                    v["rating"]["xgf"] = r(math.exp(rt.mu + rt.home / 2 + v["rating"]["att"]), 2)
                    v["rating"]["xga"] = r(math.exp(rt.mu + rt.home / 2 - v["rating"]["def"]), 2)
            order = sorted([t for t in teams if teams[t]["rating"]],
                           key=lambda t: -(teams[t]["rating"]["att"] + teams[t]["rating"]["def"]))
            for k, t in enumerate(order):
                teams[t]["rating"]["rank"] = k + 1

        lg_avg = {
            "goals": r(sum(m.hg + m.ag for m in season_ms) / max(len(season_ms), 1), 2),
            "home_win": share(season_ms, lambda m: m.hg > m.ag),
            "draw": share(season_ms, lambda m: m.hg == m.ag),
            "o25": share(season_ms, lambda m: m.hg + m.ag > 2.5),
            "btts": share(season_ms, lambda m: m.hg > 0 and m.ag > 0),
        }
        squads = {}
        if players_dir:
            try:
                pdata = PL.update(players_dir, lid, cur, today) if download else PL.load(players_dir, lid, cur)
                squads = PL.aggregate(pdata, [row["team"] for row in table])
            except Exception as e:  # zawodnicy to dodatek – bez nich reszta apki działa
                print(f"zawodnicy {lid}: {e}")
        for t, rows in squads.items():
            if t in teams:
                teams[t]["players"] = [{k: x[k] for k in ("name", "pos", "apps", "starts", "g", "a", "sh", "sot", "y", "r", "g5", "sot5", "last")}
                                       for x in sorted(rows, key=lambda x: (-x["g"], -x["sot"], -x["apps"]))[:18]]
        sim = SIM.simulate(lid, season_ms, table, rt) if rt else []
        league_files[lid] = {**info, "sim": sim, "season": f"{cur}/{(cur + 1) % 100:02d}", "played": len(season_ms),
                             "averages": lg_avg, "table": table, "teams": teams,
                             "shot_coefs": [r(c, 3) for c in coefs],
                             "updated": max((m.date for m in ms), default=today).isoformat()}

        # nadchodzące mecze tej ligi
        for m in [u for u in upcoming if u.league == lid]:
            fx = fixture_json(m, rt, teams, ms, recent_lg, coefs, squads)
            fixtures.append(fx)

    for lid, data in league_files.items():
        write(os.path.join(out, f"league-{lid}.json"), data)
    fixtures.sort(key=lambda f: (f["date"], f["time"], f["league"]))
    write(os.path.join(out, "fixtures.json"), {"fixtures": fixtures})

    if ledger_path:
        rows = L.load(ledger_path)
        L.settle(rows, played)
        L.add_picks(rows, fixtures)
        L.save(ledger_path, rows)
        write(os.path.join(out, "ledger.json"), {"summary": L.summary(rows), "rows": rows[::-1]})

    if backtest_from:
        preds = B.predict_walk_forward(played, PARAMS, backtest_from)
        write(os.path.join(out, "backtest.json"), backtest_json(played, backtest_from, preds))
        write(os.path.join(out, "typer.json"), typer_json(preds, cur))
        write(os.path.join(out, "tiers.json"), TI.backtest(preds, TI.TEST_FROM, PARAMS.rho))
    meta = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "today": today.isoformat(), "season": cur,
            "leagues": [{k: v for k, v in LEAGUE_INFO[l].items()} | {"updated": league_files[l]["updated"], "played": league_files[l]["played"]}
                        for l in LEAGUE_INFO if l in league_files],
            "fixtures": len(fixtures), "value_edge": VALUE_EDGE,
            "params": PARAMS.__dict__, "source": "football-data.co.uk"}
    write(os.path.join(out, "meta.json"), meta)
    return meta


def h2h(ms: list[S.Match], a: str, b: str, n: int = 6) -> list[dict]:
    rows = [m for m in ms if {m.home, m.away} == {a, b}][-n:][::-1]
    return [{"date": m.date.isoformat(), "home": m.home, "away": m.away, "hg": m.hg, "ag": m.ag} for m in rows]


def fixture_json(m: S.Match, rt, teams: dict, ms: list[S.Match], recent_lg, coefs, squads=None) -> dict:
    fx = {"id": m.key, "league": m.league, "date": m.date.isoformat(), "time": m.time,
          "home": m.home, "away": m.away, "hslug": S.slug(m.home), "aslug": S.slug(m.away)}
    if rt:
        lh, la = rt.lambdas(m.home, m.away)
        mk = M.markets(lh, la, PARAMS.rho)
        fx["model"] = {k: (r(v, 4) if isinstance(v, float) else v) for k, v in mk.items()}
    odds = {}
    for k in ("avg", "max", "b365", "bfe", "pin", "ou_avg", "ou_max", "ou_b365"):
        if k in m.odds:
            odds[k] = list(m.odds[k])
    if "avg" in m.odds:
        odds["margin"] = r(M.margin(m.odds["avg"]), 4)
    # uczciwa cena: giełda Betfair albo Pinnacle bez marży; gdy ich brak – średnia rynku bez marży
    anchor = next((k for k in ANCHORS if k in m.odds), None)
    if anchor:
        odds["anchor"] = anchor
        odds["fair"] = [r(x, 4) for x in M.devig(m.odds[anchor])]
    if "ou_avg" in m.odds:
        odds["ou_fair"] = [r(x, 4) for x in M.devig(m.odds["ou_avg"])]
    fx["odds"] = odds
    picks = []
    for k, lab in enumerate(("1", "X", "2")):
        picks.append({"pick": lab, "model": fx.get("model", {}).get(lab),
                      "fair": odds["fair"][k] if "fair" in odds else None,
                      "max": odds["max"][k] if "max" in odds else None})
    if "ou_fair" in odds or "model" in fx:
        po = fx.get("model", {}).get("o2.5")
        for k, lab in enumerate(("Over 2.5", "Under 2.5")):
            picks.append({"pick": lab, "model": (r(po if k == 0 else 1 - po, 4) if po is not None else None),
                          "fair": odds["ou_fair"][k] if "ou_fair" in odds else None,
                          "max": odds["ou_max"][k] if "ou_max" in odds else None})
    for x in picks:
        x["edge"] = r(x["fair"] * x["max"] - 1, 4) if x["fair"] and x["max"] else None
    fx["picks"] = picks
    # okazja kursowa: najlepszy kurs wyraźnie powyżej uczciwej ceny (sprawdzone w teście w przód)
    fx["value"] = [x for x in picks[:3] if x["edge"] is not None and x["edge"] > SHOP_EDGE and x["max"] <= SHOP_MAX_ODDS
                   and anchor in ("bfe", "pin")]
    # gole oczekiwane "wg rynku": dopasowane tak, by odtworzyć kursy 1X2 i over 2.5
    if "fair" in odds:
        ou = odds.get("ou_fair")
        lh_m, la_m = M.fit_to_market(odds["fair"][0], odds["fair"][2], ou[0] if ou else None, PARAMS.rho)
        mk = M.markets(lh_m, la_m, PARAMS.rho)
        fx["market"] = {k: (r(v, 4) if isinstance(v, float) else v) for k, v in mk.items()}
    src = fx.get("market") or fx.get("model")
    if src:
        mm = fx.get("model") or {}
        model_c = {c[0]: c[1] for c in mm.get("combos", [])}
        fx["combos"] = [{"name": c[0], "p": c[1], "model": model_c.get(c[0])} for c in src["combos"]]
    tp = TY.picks(m, fx.get("model"), PARAMS.rho)
    if TY.CHOSEN in tp:
        fx["typ"] = list(tp[TY.CHOSEN])
    squads = squads or {}
    if src:
        fx["scorers"] = {"home": PL.scorer_probs(squads.get(m.home, []), src["xh"]),
                         "away": PL.scorer_probs(squads.get(m.away, []), src["xa"])}
        fx["bookings"] = {"home": PL.card_probs(squads.get(m.home, [])), "away": PL.card_probs(squads.get(m.away, []))}
    th, ta = teams.get(m.home), teams.get(m.away)
    rows_h = th["matches"][::-1] if th else []
    rows_a = ta["matches"][::-1] if ta else []
    cor = expected_counts(rows_h, rows_a, recent_lg, "hc", "ac")
    crd = expected_counts(rows_h, rows_a, recent_lg, "hy", "ay")
    if cor:
        cor["o9.5"] = r(poisson_over(cor["total"], 9.5, COUNT_PHI["c"]), 3)
        cor["o10.5"] = r(poisson_over(cor["total"], 10.5, COUNT_PHI["c"]), 3)
    if crd:
        crd["o3.5"] = r(poisson_over(crd["total"], 3.5, COUNT_PHI["y"]), 3)
        crd["o4.5"] = r(poisson_over(crd["total"], 4.5, COUNT_PHI["y"]), 3)
    fx["corners"], fx["cards"] = cor, crd
    fx["tiers"] = TI.build(fx, th, ta)
    fx["h2h"] = h2h(ms, m.home, m.away)
    fx["form"] = {"home": th["last5"] if th else None, "away": ta["last5"] if ta else None,
                  "home_seq": "".join(x["res"] for x in rows_h[-5:]), "away_seq": "".join(x["res"] for x in rows_a[-5:])}
    return fx


def _by(bets, key):
    out = defaultdict(list)
    for b in bets:
        out[key(b)].append(b)
    return out


def _curve(bets):
    by = defaultdict(float)
    for b in bets:
        by[b["date"][:7]] += b["profit"]
    c, out = 0.0, []
    for k in sorted(by):
        c += by[k]
        out.append([k, r(c, 1)])
    return out


def backtest_json(played: list[S.Match], first: int, preds: list[dict] | None = None) -> dict:
    preds = preds if preds is not None else B.predict_walk_forward(played, PARAMS, first)
    ev = B.evaluate(preds, edge=VALUE_EDGE)
    res = {"from": f"{first}/{(first + 1) % 100:02d}", "matches": ev["n"],
           "logloss": {"model": r(ev["ll_model"], 4), "market": r(ev["ll_market"], 4)}}
    # 1) value z modelu (uczciwie: przegrywa z rynkiem)
    res["model"] = {"x12": B.summarize(ev["bets"]), "ou": B.summarize(ev["ou_bets"]),
                    "edges": [{"edge": e, "x12": B.summarize(x["bets"]), "ou": B.summarize(x["ou_bets"])}
                              for e, x in ((e, B.evaluate(preds, edge=e)) for e in (0.0, 0.05, 0.10, 0.20))],
                    "curve": _curve(ev["bets"]), "curve_ou": _curve(ev["ou_bets"])}
    # 2) okazje kursowe: najlepszy kurs vs uczciwa cena (Pinnacle/Betfair)
    shop = B.line_shopping(played, 2012, "max", SHOP_EDGE, SHOP_MAX_ODDS)
    res["shop"] = {"from": "2012/13", "edge": SHOP_EDGE, "all": B.summarize(shop),
                   "edges": [{"edge": e, "max": B.summarize(B.line_shopping(played, 2012, "max", e, SHOP_MAX_ODDS)),
                              "b365": B.summarize(B.line_shopping(played, 2012, "b365", e, SHOP_MAX_ODDS))}
                             for e in (0.0, 0.02, 0.05)],
                   "leagues": {k: B.summarize(v) for k, v in _by(shop, lambda b: b["league"]).items()},
                   "seasons": [{"season": f"{s}/{(s + 1) % 100:02d}", **B.summarize(v)}
                               for s, v in sorted(_by(shop, lambda b: b["season"]).items())],
                   "curve": _curve(shop)}
    # 3) kalibracja modelu: przewidywane vs faktyczne
    buckets = defaultdict(lambda: [0, 0.0, 0])
    for x in preds:
        m, p = x["m"], x["p"]
        for lab, pp, hit in (("1", p["1"], m.hg > m.ag), ("X", p["X"], m.hg == m.ag), ("o2.5", p["o2.5"], m.hg + m.ag > 2.5)):
            b = buckets[(lab, min(int(pp * 10), 9))]
            b[0] += 1; b[1] += pp; b[2] += int(hit)
    res["calibration"] = [{"m": lab, "n": n, "pred": r(sp / n, 3), "real": r(h / n, 3)}
                          for (lab, _), (n, sp, h) in sorted(buckets.items()) if n >= 30]
    return res


def typer_json(preds: list[dict], cur: int) -> dict:
    sim = TY.simulate(preds, TY.SELECT_FROM)
    last = cur - 1
    out = {"chosen": TY.CHOSEN, "strategies": TY.STRATEGIES,
           "select": {"from": f"{TY.SELECT_FROM}/{(TY.SELECT_FROM + 1) % 100:02d}", "to": f"{TY.SELECT_TO}/{(TY.SELECT_TO + 1) % 100:02d}",
                      "ranking": TY.ranking(sim["table"], range(TY.SELECT_FROM, TY.SELECT_TO + 1))},
           "test": {"season": f"{last}/{(last + 1) % 100:02d}", "ranking": TY.ranking(sim["table"], range(last, last + 1))},
           "current": {"season": f"{cur}/{(cur + 1) % 100:02d}", "ranking": TY.ranking(sim["table"], range(cur, cur + 1))},
           "leagues": {}}
    for lid, seasons in sim["table"].items():
        one = {lid: seasons}
        out["leagues"][lid] = {
            "test": TY.ranking(one, range(last, last + 1)),
            "current": TY.ranking(one, range(cur, cur + 1)),
            "seasons": [{"season": f"{s}/{(s + 1) % 100:02d}", **{k: v[0] for k, v in st.items()}, "n": st.get(TY.CHOSEN, [0, 0])[1]}
                        for s, st in sorted(seasons.items())],
            "rows_test": sim["rows"].get(lid, {}).get(last, []),
            "rows_current": sim["rows"].get(lid, {}).get(cur, []),
        }
    return out


def write(path: str, data) -> None:
    def clean(o):
        if isinstance(o, float):
            return None if (math.isnan(o) or math.isinf(o)) else o
        if isinstance(o, dict):
            return {k: clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        return o
    with open(path, "w", encoding="utf-8") as f:
        json.dump(clean(data), f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw")
    ap.add_argument("--out", default="_site/data")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--backtest-from", type=int, default=2014)
    ap.add_argument("--today")
    ap.add_argument("--players", default="data/players", help="pusty = bez zawodników")
    ap.add_argument("--ledger", default="state/ledger.json", help="pusty = bez dziennika")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else None
    meta = build(a.raw, a.out, download=not a.no_download, backtest_from=a.backtest_from, today=today,
                 ledger_path=a.ledger or None, players_dir=a.players or None)
    print(json.dumps({k: meta[k] for k in ("generated", "fixtures")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
