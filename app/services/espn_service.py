import json
import os
from datetime import datetime, timezone

from dotenv import load_dotenv
from espn_api.football import League

from app.db.database import db
from app.services.scoring_service import unsupported_scoring_rules, scoring_audit

load_dotenv(".env")

LEAGUE_ID = int(os.getenv("ESPN_LEAGUE_ID", "1508500230"))
SEASON = int(os.getenv("ESPN_SEASON", "2026"))
MY_TEAM_NAME = os.getenv("MY_TEAM_NAME", "Mayor of TD Town")

def _safe(obj, attr, default=None):
    try:
        return getattr(obj, attr, default)
    except Exception:
        return default

def get_league():
    s2 = os.getenv("ESPN_S2")
    swid = os.getenv("SWID")
    if not s2 or not swid:
        raise RuntimeError("ESPN_S2 and SWID are missing from .env")
    return League(
        league_id=LEAGUE_ID,
        year=SEASON,
        espn_s2=s2,
        swid=swid,
    )

def _settings_payload(lg):
    # IMPORTANT: use espn-api's authenticated request object, not a separate
    # requests call to ESPN.
    data = lg.espn_request.league_get(params={"view": "mSettings"})
    settings = data.get("settings") or {}
    scoring = (settings.get("scoringSettings") or {}).get("scoringItems") or []
    roster = settings.get("rosterSettings") or {}
    return settings, scoring, roster

def sync_league():
    lg = get_league()
    settings, scoring_items, roster = _settings_payload(lg)
    audit = scoring_audit(scoring_items)
    unsupported = unsupported_scoring_rules(scoring_items)

    now = datetime.now(timezone.utc).isoformat()
    with db() as con:
        con.execute("""
            INSERT INTO league_config
            (id,league_id,season,league_name,team_count,my_team_name,
             roster_json,scoring_json,unsupported_scoring_json,updated_at)
            VALUES (1,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
              league_name=excluded.league_name,
              team_count=excluded.team_count,
              my_team_name=excluded.my_team_name,
              roster_json=excluded.roster_json,
              scoring_json=excluded.scoring_json,
              unsupported_scoring_json=excluded.unsupported_scoring_json,
              updated_at=excluded.updated_at
        """, (
            LEAGUE_ID, SEASON,
            settings.get("name") or _safe(lg.settings, "name", f"League {LEAGUE_ID}"),
            len(lg.teams),
            MY_TEAM_NAME,
            json.dumps(roster),
            json.dumps(scoring_items),
            json.dumps(unsupported),
            now,
        ))

    return {
        "league_name": settings.get("name") or _safe(lg.settings, "name", ""),
        "team_count": len(lg.teams),
        "scoring_rules": len([x for x in scoring_items if x.get("points") not in (0,0.0,None)]),
        "unsupported_rules": unsupported,
        "scoring_audit": audit,
        "lineup_slots": roster.get("lineupSlotCounts") or {},
    }

def _season_applied_total(player, season, stat_source_id):
    """
    Return ESPN league-scored season total.

    Preferred public espn-api fields:
      projected_total_points -> season projection
      total_points           -> actual season total

    Raw stats parsing remains a fallback because player object shapes vary.
    """
    # espn-api's BoxPlayer/Player objects commonly expose these directly.
    if int(stat_source_id) == 1:
        value = _safe(player, "projected_total_points")
        if value is not None:
            try:
                return float(value)
            except Exception:
                pass
    else:
        value = _safe(player, "total_points")
        if value is not None:
            try:
                return float(value)
            except Exception:
                pass

    stats = _safe(player, "stats", None)

    # Common espn-api normalized shape:
    # {0: {"projected_points": ..., "points": ...}, ...}
    if isinstance(stats, dict):
        # Prefer season aggregate key 0 if present.
        candidates = []
        for key in (0, "0", season, str(season)):
            blob = stats.get(key)
            if isinstance(blob, dict):
                candidates.append(blob)
        candidates.extend(v for v in stats.values() if isinstance(v, dict))

        wanted = "projected_points" if int(stat_source_id) == 1 else "points"
        for blob in candidates:
            value = blob.get(wanted)
            if value is not None:
                try:
                    return float(value)
                except Exception:
                    pass

    # Raw ESPN payload shape: list of season stat records.
    if isinstance(stats, list):
        for blob in stats:
            if not isinstance(blob, dict):
                continue
            try:
                season_ok = int(blob.get("seasonId") or 0) == int(season)
                source_ok = int(blob.get("statSourceId") or 0) == int(stat_source_id)
                period_ok = int(blob.get("scoringPeriodId") or 0) == 0
            except Exception:
                continue

            if season_ok and source_ok and period_ok:
                value = blob.get("appliedTotal")
                if value is not None:
                    try:
                        return float(value)
                    except Exception:
                        pass

    return None

def sync_players(limit=700):
    lg = get_league()
    by_id = {}

    for team in lg.teams:
        for p in (_safe(team, "roster", []) or []):
            pid = _safe(p, "playerId")
            if pid is not None:
                by_id[pid] = p

    for p in lg.free_agents(size=limit):
        pid = _safe(p, "playerId")
        if pid is not None:
            by_id[pid] = p

    now = datetime.now(timezone.utc).isoformat()
    with db() as con:
        for p in by_id.values():
            pid = _safe(p, "playerId")
            name = _safe(p, "name", "") or _safe(p, "playerName", "")
            pos = _safe(p, "position", "")
            team = _safe(p, "proTeamAbbrev", "") or _safe(p, "proTeam", "")
            injury = _safe(p, "injuryStatus", "") or _safe(p, "injury_status", "")
            con.execute("""
                INSERT INTO players
                (espn_player_id,name,position,nfl_team,injury_status,espn_projection,updated_at)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(espn_player_id) DO UPDATE SET
                  name=excluded.name,
                  position=excluded.position,
                  nfl_team=excluded.nfl_team,
                  injury_status=excluded.injury_status,
                  espn_projection=excluded.espn_projection,
                  updated_at=excluded.updated_at
            """, (
                pid, name, pos, str(team), str(injury), _season_applied_total(p, SEASON, 1), now
            ))

    with db() as con:
        projected = con.execute("""
            SELECT COUNT(*) AS n FROM players
            WHERE position IN ('QB','RB','WR','TE')
              AND espn_projection IS NOT NULL
        """).fetchone()["n"]

    return {
        "players": len(by_id),
        "offensive_players_with_projection": projected
    }

def sync_espn_projections():
    """
    Copy ESPN's league-scored 2026 appliedTotal into the projections table.
    No external projection source is required.
    """
    with db() as con:
        rows = [dict(r) for r in con.execute("""
            SELECT espn_player_id,name,position,espn_projection
            FROM players
            WHERE position IN ('QB','RB','WR','TE')
        """).fetchall()]

        con.execute("""
            DELETE FROM projections
            WHERE season=? AND source_name='ESPN-League'
        """, (SEASON,))

        inserted = 0
        missing = []
        for r in rows:
            if r["espn_projection"] is None:
                missing.append(r["name"])
                continue

            con.execute("""
                INSERT INTO projections
                (espn_player_id,season,source_name,projected_points,scoring_coverage,detail_json)
                VALUES (?,?,?,?,?,?)
                ON CONFLICT(espn_player_id,season,source_name) DO UPDATE SET
                    projected_points=excluded.projected_points,
                    scoring_coverage=excluded.scoring_coverage,
                    detail_json=excluded.detail_json
            """, (
                r["espn_player_id"], SEASON, "ESPN-League",
                float(r["espn_projection"]), 1.0,
                json.dumps({
                    "method": "espn_appliedTotal",
                    "league_scored": True,
                    "season": SEASON,
                    "stat_source_id": 1
                })
            ))
            inserted += 1

    return {
        "players_scored": inserted,
        "missing_projection_count": len(missing),
        "missing_examples": missing[:20],
        "source": "ESPN-League",
        "scoring_coverage": 1.0,
    }


def sync_draft():
    lg = get_league()
    lg.refresh_draft(refresh_players=True, refresh_teams=False)
    team_count = max(1, len(lg.teams))
    rows = []
    with db() as con:
        for pick in lg.draft:
            rnd = int(_safe(pick, "round_num", 0) or 0)
            rp = int(_safe(pick, "round_pick", 0) or 0)
            if not rnd or not rp:
                continue
            overall = (rnd - 1) * team_count + rp
            team = _safe(pick, "team")
            pid = _safe(pick, "playerId")
            pname = _safe(pick, "playerName", "") or f"ESPN Player {pid}"
            con.execute("""
                INSERT INTO draft_picks
                (league_id,season,overall_pick,round_num,round_pick,espn_player_id,
                 player_name,fantasy_team_id,fantasy_team_name,source)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(league_id,season,overall_pick) DO UPDATE SET
                    round_num=excluded.round_num,
                    round_pick=excluded.round_pick,
                    espn_player_id=excluded.espn_player_id,
                    player_name=excluded.player_name,
                    fantasy_team_id=excluded.fantasy_team_id,
                    fantasy_team_name=excluded.fantasy_team_name,
                    source='espn'
            """, (
                LEAGUE_ID, SEASON, overall, rnd, rp, pid, pname,
                _safe(team, "team_id") if team else None,
                _safe(team, "team_name", "") if team else "",
                "espn"
            ))
            rows.append({"overall_pick": overall, "player_name": pname})
    return {"picks": len(rows), "latest": rows[-1] if rows else None}
