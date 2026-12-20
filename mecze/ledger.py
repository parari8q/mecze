"""Wirtualny dziennik typów: każda okazja kursowa pokazana w apce trafia tu automatycznie
(stawka 1 j., po najlepszym kursie z chwili zapisu) i jest rozliczana, gdy pojawi się wynik.
Plik state/ledger.json jest w repozytorium, więc historii nie da się po cichu poprawić.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from .sources import Match


def load(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=0)
        f.write("\n")


def add_picks(rows: list[dict], fixtures: list[dict], now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    have = {(r["id"], r["pick"]) for r in rows}
    added = 0
    for fx in fixtures:
        if fx["date"] < now.date().isoformat():  # mecz już mógł się odbyć
            continue
        for v in fx.get("value", []):
            if (fx["id"], v["pick"]) in have:
                continue
            rows.append({"id": fx["id"], "league": fx["league"], "date": fx["date"], "time": fx["time"],
                         "home": fx["home"], "away": fx["away"], "pick": v["pick"], "odds": v["max"],
                         "fair": v["fair"], "edge": v["edge"], "added": now.isoformat(timespec="minutes"),
                         "status": "open"})
            added += 1
    return added


def settle(rows: list[dict], played: list[Match]) -> int:
    res = {m.key: m for m in played}
    n = 0
    for r in rows:
        if r["status"] != "open":
            continue
        m = res.get(r["id"])
        if not m:
            continue
        o = "1" if m.hg > m.ag else ("X" if m.hg == m.ag else "2")
        if r["pick"] in ("1", "X", "2"):
            won = r["pick"] == o
        elif r["pick"].startswith("Over"):
            won = m.hg + m.ag > 2.5
        else:
            won = m.hg + m.ag < 2.5
        r["status"] = "won" if won else "lost"
        r["score"] = f"{m.hg}:{m.ag}"
        r["profit"] = round(r["odds"] - 1, 2) if won else -1.0
        n += 1
    return n


def summary(rows: list[dict]) -> dict:
    done = [r for r in rows if r["status"] in ("won", "lost")]
    prof = sum(r["profit"] for r in done)
    return {"bets": len(done), "open": sum(1 for r in rows if r["status"] == "open"),
            "won": sum(1 for r in done if r["status"] == "won"), "profit": round(prof, 2),
            "roi": round(prof / len(done), 4) if done else None,
            "since": min((r["added"] for r in rows), default=None)}
