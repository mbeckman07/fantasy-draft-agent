import csv
import io
import json
from difflib import SequenceMatcher

from app.db.database import db

SEASON = 2026

def _norm(s):
    return "".join(ch for ch in str(s).lower() if ch.isalnum())

def _players():
    with db() as con:
        return [dict(r) for r in con.execute(
            "SELECT espn_player_id,name,position,nfl_team FROM players"
        ).fetchall()]

def _match(name, pos="", nfl_team=""):
    candidates = _players()
    exact = [p for p in candidates if _norm(p["name"]) == _norm(name)]
    if pos:
        exact2 = [p for p in exact if str(p["position"]).upper() == str(pos).upper()]
        if exact2:
            exact = exact2
    if exact:
        return exact[0]

    best, score = None, 0.0
    for p in candidates:
        if pos and str(p["position"]).upper() != str(pos).upper():
            continue
        s = SequenceMatcher(None, _norm(name), _norm(p["name"])).ratio()
        if nfl_team and _norm(p.get("nfl_team","")) == _norm(nfl_team):
            s += 0.08
        if s > score:
            best, score = p, s
    return best if score >= 0.88 else None

def import_projection_csv(text, source_name="Consensus", source_weight=0.50):
    """
    CSV must already contain projected fantasy points scored for this league.
    Required: name, projected_points
    Optional: position, nfl_team
    """
    reader = csv.DictReader(io.StringIO(text))
    imported = 0
    unmatched = []

    with db() as con:
        for row in reader:
            name = (row.get("name") or row.get("player") or "").strip()
            if not name:
                continue
            try:
                points = float(row.get("projected_points") or row.get("points"))
            except Exception:
                continue
            pos = (row.get("position") or row.get("pos") or "").strip()
            team = (row.get("nfl_team") or row.get("team") or "").strip()
            match = _match(name, pos, team)
            if not match:
                unmatched.append(name)
                continue
            con.execute("""
                INSERT INTO projection_sources
                (espn_player_id,season,source_name,projected_points,source_weight)
                VALUES (?,?,?,?,?)
                ON CONFLICT(espn_player_id,season,source_name) DO UPDATE SET
                    projected_points=excluded.projected_points,
                    source_weight=excluded.source_weight
            """, (match["espn_player_id"], SEASON, source_name, points, source_weight))
            imported += 1

    return {"imported": imported, "unmatched": unmatched[:30]}

def build_blend():
    with db() as con:
        rows = [dict(r) for r in con.execute("""
            SELECT espn_player_id,source_name,projected_points,source_weight
            FROM projection_sources
            WHERE season=? AND projected_points IS NOT NULL
            ORDER BY espn_player_id,source_name
        """, (SEASON,)).fetchall()]

        if not rows:
            raise RuntimeError(
                "No projection rows are loaded. Run 'Sync Player Pool + ESPN Projections' first."
            )

        grouped = {}
        source_counts = {}
        for r in rows:
            grouped.setdefault(r["espn_player_id"], []).append(r)
            source_counts[r["source_name"]] = source_counts.get(r["source_name"], 0) + 1

        con.execute("DELETE FROM blended_projections WHERE season=?", (SEASON,))
        built = 0
        for pid, srcs in grouped.items():
            num = sum(float(s["projected_points"]) * float(s["source_weight"]) for s in srcs)
            den = sum(float(s["source_weight"]) for s in srcs)
            if den <= 0:
                continue
            blend = num / den
            con.execute("""
                INSERT INTO blended_projections
                (espn_player_id,season,projected_points,source_count,source_breakdown)
                VALUES (?,?,?,?,?)
            """, (pid, SEASON, blend, len(srcs), json.dumps(srcs)))
            built += 1

    return {
        "players": built,
        "projection_rows": len(rows),
        "sources": source_counts
    }
