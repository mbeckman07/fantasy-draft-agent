import csv
import io
import json
import os
from difflib import SequenceMatcher

import requests

from app.db.database import db

SEASON = 2026

# FantasyPros raw stat field -> ESPN statId.
# Core offensive mapping intentionally focuses on categories we can reliably
# derive from FantasyPros season projections.
FP_TO_ESPN_STATID = {
    "pass_yds": "3",
    "pass_tds": "4",
    "pass_ints": "20",
    "rush_yds": "24",
    "rush_tds": "25",
    "rec_rec": "41",
    "rec_yds": "42",
    "rec_tds": "43",
    "fumbles": "72",
}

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
    if nfl_team and len(exact) > 1:
        exact3 = [p for p in exact if _norm(p.get("nfl_team","")) == _norm(nfl_team)]
        if exact3:
            exact = exact3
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

def _load_scoring_profile():
    with db() as con:
        row = con.execute("SELECT scoring_profile_json FROM config WHERE id=1").fetchone()
    if not row or not row["scoring_profile_json"]:
        raise RuntimeError(
            "No inferred league scoring profile exists. Run 'Sync Player Pool + ESPN Projections' first."
        )
    return json.loads(row["scoring_profile_json"])

def _score_raw_projection(stats):
    profile = _load_scoring_profile()

    points = 0.0
    supported_weight = 0
    possible_weight = 0
    detail = {}

    for fp_field, espn_stat_id in FP_TO_ESPN_STATID.items():
        rule = profile.get(str(espn_stat_id))
        if not rule:
            continue
        possible_weight += 1
        try:
            raw_value = float(stats.get(fp_field) or 0)
        except Exception:
            raw_value = 0.0
        multiplier = float(rule["multiplier"])
        contribution = raw_value * multiplier
        points += contribution
        supported_weight += 1
        detail[fp_field] = {
            "espn_stat_id": espn_stat_id,
            "raw_value": raw_value,
            "multiplier": multiplier,
            "points": round(contribution, 3),
        }

    coverage = supported_weight / max(1, possible_weight)
    return round(points, 3), round(coverage, 3), detail

def import_projection_csv(text, source_name="Consensus", source_weight=0.50):
    """
    Import an already league-scored projected-points CSV.
    Required: name, projected_points
    Optional: position, nfl_team

    Because projected_points are already supplied, the CSV is assumed to be league-scored.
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
                (espn_player_id,season,source_name,projected_points,source_weight,
                 league_scored,scoring_coverage)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(espn_player_id,season,source_name) DO UPDATE SET
                    projected_points=excluded.projected_points,
                    source_weight=excluded.source_weight,
                    league_scored=excluded.league_scored,
                    scoring_coverage=excluded.scoring_coverage
            """, (
                match["espn_player_id"], SEASON, source_name, points, source_weight, 1, 1.0
            ))
            imported += 1

    return {"imported": imported, "unmatched": unmatched[:30]}

def sync_fantasypros():
    """
    Pull FantasyPros preseason raw projections using the official API,
    then rescore those raw stats using scoring multipliers inferred from
    ESPN's own league-scored appliedStats.
    """
    api_key = os.getenv("FANTASYPROS_API_KEY")
    if not api_key:
        raise RuntimeError(
            "FANTASYPROS_API_KEY is missing from .env. Add it, restart the app, and try again."
        )

    # Validate scoring profile before remote calls.
    _load_scoring_profile()

    imported = 0
    unmatched = []
    coverage_values = []

    positions = ["QB", "RB", "WR", "TE"]
    with db() as con:
        con.execute("""
            DELETE FROM projection_sources
            WHERE season=? AND source_name='FantasyPros'
        """, (SEASON,))

    for position in positions:
        url = f"https://api.fantasypros.com/public/v2/json/nfl/{SEASON}/projections"
        response = requests.get(
            url,
            params={"position": position, "week": 0},
            headers={"x-api-key": api_key},
            timeout=30,
        )
        response.raise_for_status()
        payload = response.json()
        players = payload.get("players") or []

        with db() as con:
            for item in players:
                name = item.get("name") or item.get("player_name") or ""
                pos = item.get("position_id") or item.get("position") or position
                team = item.get("team_id") or item.get("player_team_id") or ""
                match = _match(name, pos, team)
                if not match:
                    unmatched.append(name)
                    continue

                stats = item.get("stats") or {}
                points, coverage, detail = _score_raw_projection(stats)
                coverage_values.append(coverage)

                # Only admit data that was actually converted using our league rules.
                con.execute("""
                    INSERT INTO projection_sources
                    (espn_player_id,season,source_name,projected_points,source_weight,
                     league_scored,scoring_coverage)
                    VALUES (?,?,?,?,?,?,?)
                    ON CONFLICT(espn_player_id,season,source_name) DO UPDATE SET
                        projected_points=excluded.projected_points,
                        source_weight=excluded.source_weight,
                        league_scored=excluded.league_scored,
                        scoring_coverage=excluded.scoring_coverage
                """, (
                    match["espn_player_id"], SEASON, "FantasyPros",
                    points, 0.50, 1, coverage
                ))
                imported += 1

    avg_coverage = sum(coverage_values) / len(coverage_values) if coverage_values else 0.0
    return {
        "imported": imported,
        "unmatched": unmatched[:30],
        "average_scoring_coverage": round(avg_coverage, 3),
        "source": "FantasyPros",
    }

def build_blend():
    with db() as con:
        rows = [dict(r) for r in con.execute("""
            SELECT espn_player_id,source_name,projected_points,source_weight,
                   league_scored,scoring_coverage
            FROM projection_sources
            WHERE season=? AND projected_points IS NOT NULL
              AND league_scored=1
            ORDER BY espn_player_id,source_name
        """, (SEASON,)).fetchall()]

        if not rows:
            raise RuntimeError(
                "No league-scored projection rows are loaded. Sync ESPN projections first."
            )

        grouped = {}
        source_counts = {}
        for r in rows:
            grouped.setdefault(r["espn_player_id"], []).append(r)
            source_counts[r["source_name"]] = source_counts.get(r["source_name"], 0) + 1

        con.execute("DELETE FROM blended_projections WHERE season=?", (SEASON,))
        built = 0
        multi_source = 0

        for pid, srcs in grouped.items():
            numerator = 0.0
            denominator = 0.0
            breakdown = []

            for s in srcs:
                configured_weight = float(s["source_weight"])
                coverage = float(s["scoring_coverage"] or 1.0)

                # ESPN's appliedTotal has full coverage. For external sources,
                # incomplete scoring coverage reduces effective influence.
                effective_weight = configured_weight * coverage

                numerator += float(s["projected_points"]) * effective_weight
                denominator += effective_weight
                breakdown.append({
                    **s,
                    "effective_weight": round(effective_weight, 4),
                })

            if denominator <= 0:
                continue

            blend = numerator / denominator
            if len(srcs) > 1:
                multi_source += 1

            con.execute("""
                INSERT INTO blended_projections
                (espn_player_id,season,projected_points,source_count,source_breakdown)
                VALUES (?,?,?,?,?)
            """, (pid, SEASON, blend, len(srcs), json.dumps(breakdown)))
            built += 1

    return {
        "players": built,
        "multi_source_players": multi_source,
        "projection_rows": len(rows),
        "sources": source_counts,
    }

def projection_status():
    with db() as con:
        rows = [dict(r) for r in con.execute("""
            SELECT source_name,
                   COUNT(*) AS players,
                   AVG(scoring_coverage) AS average_coverage,
                   MIN(league_scored) AS all_league_scored
            FROM projection_sources
            WHERE season=?
            GROUP BY source_name
            ORDER BY source_name
        """, (SEASON,)).fetchall()]
    return rows
