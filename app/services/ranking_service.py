from collections import defaultdict
from app.db.database import db

SEASON = 2026

def build_top300():
    with db() as con:
        rows = [dict(r) for r in con.execute("""
            SELECT p.espn_player_id,p.name,p.position,p.nfl_team,p.injury_status,
                   p.previous_actual_points,b.projected_points,b.source_count,b.source_breakdown
            FROM blended_projections b
            JOIN players p ON p.espn_player_id=b.espn_player_id
            WHERE b.season=?
              AND p.position IN ('QB','RB','WR','TE','K','D/ST','DST')
            ORDER BY b.projected_points DESC,p.name
            LIMIT 300
        """, (SEASON,)).fetchall()]

        con.execute("DELETE FROM rankings WHERE season=?", (SEASON,))
        for idx, r in enumerate(rows, start=1):
            con.execute("""
                INSERT INTO rankings(season,rank,espn_player_id,projected_points)
                VALUES (?,?,?,?)
            """, (SEASON, idx, r["espn_player_id"], r["projected_points"]))

    return rows

def get_top300():
    with db() as con:
        rows = [dict(r) for r in con.execute("""
            SELECT r.rank,r.projected_points,p.espn_player_id,p.name,p.position,p.nfl_team,
                   p.injury_status,p.previous_actual_points,b.source_count,b.source_breakdown
            FROM rankings r
            JOIN players p ON p.espn_player_id=r.espn_player_id
            JOIN blended_projections b
              ON b.espn_player_id=r.espn_player_id AND b.season=r.season
            WHERE r.season=?
            ORDER BY r.rank
        """, (SEASON,)).fetchall()]
    return rows

def replacement_values(players, team_count):
    by_pos = defaultdict(list)
    for p in players:
        by_pos[p["position"]].append(float(p["projected_points"]))

    replacement_index = {
        "QB": max(team_count, 12),
        "RB": max(team_count * 3, 30),
        "WR": max(team_count * 4, 40),
        "TE": max(team_count, 12),
    }
    out = {}
    for pos, n in replacement_index.items():
        vals = sorted(by_pos.get(pos, []), reverse=True)
        if vals:
            out[pos] = vals[min(n-1, len(vals)-1)]
    return out
