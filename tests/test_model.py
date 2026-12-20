from datetime import date

import numpy as np

from mecze import ledger as L
from mecze import model as M
from mecze import players as P
from mecze import sources as S
from mecze.sim import simulate

CSV = """Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HS,AS,HST,AST,HC,AC,HY,AY,PSH,PSD,PSA,MaxH,MaxD,MaxA,Avg>2.5,Avg<2.5
E0,16/08/2025,15:00,Arsenal,Chelsea,2,1,H,15,9,6,3,7,4,1,2,2.0,3.5,4.0,2.1,3.6,4.2,1.8,2.0
E0,17/08/2025,15:00,Chelsea,Arsenal,0,0,D,10,12,2,4,5,6,3,1,3.0,3.3,2.5,3.1,3.4,2.6,1.9,1.9
"""


def test_parse_rows_reads_stats_and_odds():
    ms = S.parse_rows("\ufeff" + CSV, 2025)
    assert len(ms) == 2
    m = ms[0]
    assert (m.league, m.home, m.hg, m.ag) == ("pl", "Arsenal", 2, 1)
    assert m.stats["hst"] == 6 and m.stats["ac"] == 4
    assert m.odds["pin"] == (2.0, 3.5, 4.0) and m.odds["max"] == (2.1, 3.6, 4.2)
    assert m.odds["ou_avg"] == (1.8, 2.0)


def test_markets_sum_to_one_and_combos_consistent():
    mk = M.markets(1.6, 1.1)
    assert abs(mk["1"] + mk["X"] + mk["2"] - 1) < 1e-9
    assert 0 < mk["o2.5"] < 1 and 0 < mk["btts"] < 1
    c = dict(mk["combos"])
    assert c["1 i over 2.5"] <= min(mk["1"], mk["o2.5"])
    assert abs(c["1 i BTTS"] + c["1 i BTTS nie"] - mk["1"]) < 1e-3


def test_devig_and_fit_to_market_recover_prices():
    fair = M.devig((2.0, 3.5, 4.0))
    assert abs(sum(fair) - 1) < 1e-12
    lh, la = M.fit_to_market(0.50, 0.25, 0.55)
    mk = M.markets(lh, la)
    assert abs(mk["1"] - 0.50) < 0.01 and abs(mk["2"] - 0.25) < 0.01 and abs(mk["o2.5"] - 0.55) < 0.01


def test_fit_ranks_strong_team_higher():
    ms = []
    d = date(2025, 8, 1)
    for k in range(40):
        ms.append(S.Match("pl", 2025, date.fromordinal(d.toordinal() + 3 * k), "", "A", "B", 3, 0))
        ms.append(S.Match("pl", 2025, date.fromordinal(d.toordinal() + 3 * k + 1), "", "B", "C", 1, 1))
        ms.append(S.Match("pl", 2025, date.fromordinal(d.toordinal() + 3 * k + 2), "", "C", "A", 0, 2))
    r = M.fit(ms, date(2026, 1, 1), (0.3, 0.03), M.Params(shot_weight=0))
    lh, la = r.lambdas("A", "B")
    assert lh > 2 * la


def test_ledger_settles_picks():
    rows = []
    fx = [{"id": "pl-2099-01-01-a-b", "league": "pl", "date": "2099-01-01", "time": "15:00", "home": "A", "away": "B",
           "value": [{"pick": "1", "max": 2.5, "fair": 0.45, "edge": 0.125}]}]
    assert L.add_picks(rows, fx) == 1
    assert L.add_picks(rows, fx) == 0
    m = S.Match("pl", 2098, date(2099, 1, 1), "15:00", "A", "B", 2, 0)
    assert L.settle(rows, [m]) == 1
    assert rows[0]["status"] == "won" and rows[0]["profit"] == 1.5


def test_player_team_names_match():
    known = ["Man City", "Nott'm Forest", "Ath Madrid", "Paris SG", "M'gladbach", "Brentford"]
    assert P.match_name("Manchester City", known) == "Man City"
    assert P.match_name("Nottingham Forest", known) == "Nott'm Forest"
    assert P.match_name("Atlético Madrid", known) == "Ath Madrid"
    assert P.match_name("Paris Saint-Germain", known) == "Paris SG"
    assert P.match_name("Borussia Mönchengladbach", known) == "M'gladbach"
    assert P.match_name("Brentford", known) == "Brentford"


def test_simulation_probabilities_are_valid():
    teams = [f"T{i}" for i in range(12)]
    table = [{"team": t, "pts": 30 - i, "gd": 10 - i, "gf": 20} for i, t in enumerate(teams)]

    class R:
        def lambdas(self, h, a):
            return 1.5, 1.1
    out = simulate("pl", [], table, R(), n=500)
    assert abs(sum(x["title"] for x in out) - 1) < 1e-6
    for x in out:
        assert abs(sum(x["dist"]) - 1) < 1e-6


def test_typer_points_and_best_pick():
    from mecze import typer as TY
    assert TY.points((2, 1), 2, 1) == 3
    assert TY.points((2, 1), 3, 0) == 1
    assert TY.points((1, 1), 0, 0) == 1
    assert TY.points((1, 0), 0, 1) == 0
    pick = TY.best_ev(M.score_matrix(2.2, 0.7))
    assert pick[0] > pick[1]


def test_tiers_pick_and_settle():
    from mecze import model as M, tiers as T
    mk = M.markets(1.8, 0.9, -0.08)
    fx = {"home": "A", "away": "B", "market": mk, "model": mk,
          "corners": {"total": 10.0, "o9.5": 0.55, "o10.5": 0.42}, "cards": {"total": 4.0, "o3.5": 0.57, "o4.5": 0.37}}
    tiers = T.pick_tiers(T.candidates(fx))
    assert [t["id"] for t in tiers] == ["maly", "sredni", "duzy"]
    for t in tiers:
        lo, hi = t["range"]
        assert t["picks"], t["id"]
        for x in t["picks"]:
            assert lo <= x["odds"] < hi and 0 < x["p"] < 1
    assert T.hit("1", 2, 0, {}) and not T.hit("X2", 2, 0, {})
    assert T.hit("o2.5", 2, 1, {}) and T.hit("u3.5", 2, 1, {})
    assert T.hit("c:1 i over 2.5", 3, 1, {}) and not T.hit("c:1 i over 2.5", 1, 0, {})
    assert T.hit("co9.5", 0, 0, {"hc": 6, "ac": 4}) and T.hit("yu3.5", 0, 0, {"hy": 1, "ay": 2})
    assert T.hit("s:Kowalski", 1, 0, {}) is None
