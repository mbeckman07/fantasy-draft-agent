import json
import os
from collections import defaultdict

from app.db.database import db

SEASON = int(os.getenv("ESPN_SEASON", "2026"))

# ESPN lineup slot IDs used here.
QB_SLOT = 0
RB_SLOT = 2
WR_SLOT = 4
TE_SLOT = 6
OP_SLOT = 7          # QB/RB/WR/TE
FLEX_SLOT = 23       # RB/WR/TE
BENCH_SLOT = 20

def _league_info():
    with db() as con:
        r = con.execute("SELECT * FROM league_config WHERE id=1").fetchone()
    if not r:
        raise RuntimeError("League has not been synced.")
    return dict(r)

def _slot_count(counts, slot_id):
    return int(counts.get(str(slot_id), counts.get(slot_id, 0)) or 0)

def league_roster_profile():
    cfg = _league_info()
    roster = json.loads(cfg.get("roster_json") or "{}")
    counts = roster.get("lineupSlotCounts") or {}
    team_count = int(cfg.get("team_count") or 12)

    starters = {
        "QB": _slot_count(counts, QB_SLOT),
        "RB": _slot_count(counts, RB_SLOT),
        "WR": _slot_count(counts, WR_SLOT),
        "TE": _slot_count(counts, TE_SLOT),
        "FLEX": _slot_count(counts, FLEX_SLOT),
        "OP": _slot_count(counts, OP_SLOT),
    }
    bench = _slot_count(counts, BENCH_SLOT)

    # Detect whether QB should carry greater scarcity.
    superflex = starters["OP"] > 0 or starters["QB"] >= 2

    return {
        "team_count": team_count,
        "starters": starters,
        "bench": bench,
        "superflex": superflex,
        "league_personality": "Custom ESPN",
    }

def _replacement_targets(profile):
    """
    Replacement level = expected drafted depth at each position before a manager
    is effectively choosing from freely replaceable players.

    Start with exact league starters, allocate FLEX/OP, then allocate a portion
    of bench spots based on normal roster construction. This is league-aware,
    not a generic fixed QB12/RB30 formula.
    """
    t = profile["team_count"]
    s = profile["starters"]
    bench = profile["bench"]

    targets = {
        "QB": t * max(s["QB"], 1),
        "RB": t * s["RB"],
        "WR": t * s["WR"],
        "TE": t * max(s["TE"], 1),
    }

    # FLEX allocation.
    targets["RB"] += round(t * s["FLEX"] * 0.40)
    targets["WR"] += round(t * s["FLEX"] * 0.50)
    targets["TE"] += round(t * s["FLEX"] * 0.10)

    # OP/Superflex allocation.
    if s["OP"]:
        targets["QB"] += round(t * s["OP"] * 0.72)
        targets["RB"] += round(t * s["OP"] * 0.11)
        targets["WR"] += round(t * s["OP"] * 0.12)
        targets["TE"] += round(t * s["OP"] * 0.05)

    # Bench allocation. The shares deliberately depend on whether QB is scarce.
    total_bench = t * bench
    if profile["superflex"]:
        bench_share = {"QB": .20, "RB": .34, "WR": .34, "TE": .12}
    else:
        bench_share = {"QB": .08, "RB": .40, "WR": .40, "TE": .12}

    for pos, share in bench_share.items():
        targets[pos] += round(total_bench * share)

    # Always preserve at least one complete starter pool.
    for pos in ("QB","RB","WR","TE"):
        targets[pos] = max(targets[pos], t)

    return targets

def _percentile_rank(sorted_values_desc, value):
    if not sorted_values_desc:
        return 0.0
    # 1.0 for top value, approaches 0 for bottom.
    try:
        idx = sorted_values_desc.index(value)
    except ValueError:
        idx = min(range(len(sorted_values_desc)),
                  key=lambda i: abs(sorted_values_desc[i]-value))
    if len(sorted_values_desc) == 1:
        return 1.0
    return 1.0 - (idx / (len(sorted_values_desc)-1))

def build_rankings():
    profile = league_roster_profile()
    targets = _replacement_targets(profile)

    with db() as con:
        rows = [dict(r) for r in con.execute("""
            SELECT p.espn_player_id,p.name,p.position,p.nfl_team,p.injury_status,
                   p.espn_projection,
                   pr.projected_points,pr.scoring_coverage
            FROM projections pr
            JOIN players p ON p.espn_player_id=pr.espn_player_id
            WHERE pr.season=? AND pr.source_name='ESPN-League'
              AND p.position IN ('QB','RB','WR','TE')
              AND pr.projected_points > 0
        """, (SEASON,)).fetchall()]

    if len(rows) < 100:
        raise RuntimeError(f"Only {len(rows)} league-scored projections found.")

    # 1) Projection Rank — pure fantasy points under this league's ESPN scoring.
    projection_order = sorted(
        rows, key=lambda x: float(x["projected_points"]), reverse=True
    )
    projection_rank = {r["espn_player_id"]: i for i,r in enumerate(projection_order,1)}

    # Position pools + replacement values.
    by_pos = defaultdict(list)
    for r in rows:
        by_pos[r["position"]].append(float(r["projected_points"]))
    for vals in by_pos.values():
        vals.sort(reverse=True)

    replacements = {}
    for pos, vals in by_pos.items():
        target = max(1, int(targets.get(pos, 1)))
        idx = min(target-1, len(vals)-1)
        replacements[pos] = vals[idx]

    # VBD and position rank.
    position_orders = {}
    position_rank_map = {}
    for pos, vals in by_pos.items():
        position_orders[pos] = vals

    for r in rows:
        pos = r["position"]
        points = float(r["projected_points"])
        repl = replacements.get(pos, 0.0)
        r["replacement_points"] = repl
        r["vbd"] = points - repl

        # scarcity = gap from this player to replacement, relative to position spread.
        vals = position_orders[pos]
        top = vals[0] if vals else points
        spread = max(top - repl, 1.0)
        r["scarcity"] = max(0.0, min(1.0, r["vbd"] / spread))

    # 2) VBD Rank.
    vbd_order = sorted(rows, key=lambda x: (x["vbd"], x["projected_points"]), reverse=True)
    vbd_rank = {r["espn_player_id"]: i for i,r in enumerate(vbd_order,1)}

    # Build percentile components for transparent Draft Score.
    all_projection_values = [float(r["projected_points"]) for r in projection_order]
    all_vbd_values = [float(r["vbd"]) for r in vbd_order]

    # Draft Score weights:
    # 50% VBD, 35% raw league-scored projection, 15% scarcity.
    # This deliberately gives high-scoring QBs more influence than pure VBD did,
    # while still respecting replacement value in one-QB leagues.
    for r in rows:
        proj_pct = _percentile_rank(all_projection_values, float(r["projected_points"]))
        vbd_pct = _percentile_rank(all_vbd_values, float(r["vbd"]))
        scarcity = float(r["scarcity"])
        r["draft_score"] = 100.0 * (
            0.50 * vbd_pct +
            0.35 * proj_pct +
            0.15 * scarcity
        )

    # 3) Draft Rank.
    draft_order = sorted(
        rows,
        key=lambda x: (x["draft_score"], x["vbd"], x["projected_points"]),
        reverse=True
    )[:300]

    # Position ranks based on projected points within position.
    pos_rank_counter = defaultdict(int)
    pos_projection_order = {}
    for pos, vals in by_pos.items():
        pos_projection_order[pos] = vals

    with db() as con:
        con.execute("DELETE FROM rankings WHERE season=?", (SEASON,))
        output = []
        for draft_rank, r in enumerate(draft_order,1):
            pos_rank_counter[r["position"]] += 1
            con.execute("""
                INSERT INTO rankings
                (season,draft_rank,projection_rank,vbd_rank,espn_player_id,
                 projected_points,replacement_points,vbd,scarcity,draft_score,position_rank)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (
                SEASON,
                draft_rank,
                projection_rank[r["espn_player_id"]],
                vbd_rank[r["espn_player_id"]],
                r["espn_player_id"],
                r["projected_points"],
                r["replacement_points"],
                r["vbd"],
                r["scarcity"],
                r["draft_score"],
                pos_rank_counter[r["position"]],
            ))
            output.append({
                **r,
                "draft_rank": draft_rank,
                "projection_rank": projection_rank[r["espn_player_id"]],
                "vbd_rank": vbd_rank[r["espn_player_id"]],
                "position_rank": pos_rank_counter[r["position"]],
            })

    return {
        "players": len(output),
        "league_profile": profile,
        "replacement_targets": targets,
        "replacement_points": replacements,
        "top10": output[:10],
    }

def get_top300():
    with db() as con:
        return [dict(r) for r in con.execute("""
            SELECT r.*,p.name,p.position,p.nfl_team,p.injury_status,p.espn_projection,
                   pr.scoring_coverage
            FROM rankings r
            JOIN players p ON p.espn_player_id=r.espn_player_id
            JOIN projections pr ON pr.espn_player_id=r.espn_player_id
                AND pr.season=r.season AND pr.source_name='ESPN-League'
            WHERE r.season=?
            ORDER BY r.draft_rank
        """,(SEASON,)).fetchall()]

def ranking_explanation(espn_player_id: int):
    rows = get_top300()
    player = next((r for r in rows if int(r["espn_player_id"]) == int(espn_player_id)), None)
    if not player:
        raise RuntimeError("Player is not in the current Top 300.")

    return {
        "name": player["name"],
        "position": player["position"],
        "draft_rank": player["draft_rank"],
        "projection_rank": player["projection_rank"],
        "vbd_rank": player["vbd_rank"],
        "projected_points": round(float(player["projected_points"]),1),
        "replacement_points": round(float(player["replacement_points"]),1),
        "vbd": round(float(player["vbd"]),1),
        "scarcity": round(float(player["scarcity"]),3),
        "draft_score": round(float(player["draft_score"]),1),
        "why": [
            f"Projection rank #{player['projection_rank']} under your ESPN scoring",
            f"VBD rank #{player['vbd_rank']} using your league roster replacement level",
            f"{float(player['vbd']):.1f} points above {player['position']} replacement",
            f"Draft score {float(player['draft_score']):.1f}/100",
        ],
    }
