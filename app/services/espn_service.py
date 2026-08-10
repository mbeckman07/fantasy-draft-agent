import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from espn_api.football import League

from app.db.database import db

load_dotenv(".env")

LEAGUE_ID = int(os.getenv("ESPN_LEAGUE_ID", "1508500230"))
SEASON = int(os.getenv("ESPN_SEASON", "2026"))
MY_TEAM_NAME = os.getenv("MY_TEAM_NAME", "Mayor of TD Town")

def _safe(obj, attr, default=None):
    try:
        return getattr(obj, attr, default)
    except Exception:
        return default

def league():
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

def sync_league():
    lg = league()
    settings = lg.settings
    my_team = next(
        (t for t in lg.teams if (_safe(t, "team_name", "") or "").strip().lower() == MY_TEAM_NAME.strip().lower()),
        None
    )
    now = datetime.now(timezone.utc).isoformat()
    with db() as con:
        con.execute("""
            INSERT INTO config
            (id,league_id,season,league_name,team_count,my_team_id,my_team_name,updated_at)
            VALUES (1,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                league_id=excluded.league_id,
                season=excluded.season,
                league_name=excluded.league_name,
                team_count=excluded.team_count,
                my_team_id=excluded.my_team_id,
                my_team_name=excluded.my_team_name,
                updated_at=excluded.updated_at
        """, (
            LEAGUE_ID, SEASON, _safe(settings, "name", f"League {LEAGUE_ID}"),
            len(lg.teams),
            _safe(my_team, "team_id") if my_team else None,
            _safe(my_team, "team_name", MY_TEAM_NAME) if my_team else MY_TEAM_NAME,
            now
        ))
    return {
        "league_name": _safe(settings, "name", f"League {LEAGUE_ID}"),
        "team_count": len(lg.teams),
        "my_team_id": _safe(my_team, "team_id") if my_team else None,
        "my_team_name": _safe(my_team, "team_name", MY_TEAM_NAME) if my_team else MY_TEAM_NAME,
        "teams": [{"team_id": _safe(t, "team_id"), "team_name": _safe(t, "team_name", "")} for t in lg.teams],
    }

def _season_stat_record(player, season, stat_source_id):
    """
    Find ESPN's season-level fantasy record for the requested season/source.

    statSourceId:
      0 = actual stats
      1 = projected stats

    scoringPeriodId 0 + statSplitTypeId 0 is the full-season record.
    ESPN's appliedTotal is already scored using THIS league's scoring rules.
    """
    stats = _safe(player, "stats", None)

    records = []
    if isinstance(stats, list):
        records = [x for x in stats if isinstance(x, dict)]
    elif isinstance(stats, dict):
        records = [x for x in stats.values() if isinstance(x, dict)]

    exact = []
    fallback = []
    for blob in records:
        season_id = blob.get("seasonId") or blob.get("season_id")
        source_id = blob.get("statSourceId") if blob.get("statSourceId") is not None else blob.get("stat_source_id")
        scoring_period = blob.get("scoringPeriodId") if blob.get("scoringPeriodId") is not None else blob.get("scoring_period_id")
        split_type = blob.get("statSplitTypeId") if blob.get("statSplitTypeId") is not None else blob.get("stat_split_type_id")

        try:
            season_ok = int(season_id) == int(season)
        except Exception:
            season_ok = False
        try:
            source_ok = int(source_id) == int(stat_source_id)
        except Exception:
            source_ok = False

        if not (season_ok and source_ok):
            continue

        if scoring_period in (0, "0", None) and split_type in (0, "0", None):
            exact.append(blob)
        else:
            fallback.append(blob)

    if exact:
        return exact[0]

    # Only use a fallback if it clearly looks like a season record.
    for blob in fallback:
        if blob.get("externalId") in (str(season), season):
            return blob

    return None


def _extract_applied_total(player, season, stat_source_id):
    record = _season_stat_record(player, season, stat_source_id)
    if not record:
        return None
    value = record.get("appliedTotal")
    if value is None:
        value = record.get("applied_total")
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(value)
    except Exception:
        return None


def _extract_projected_points(player):
    # PRIMARY SOURCE: ESPN's full-season projected appliedTotal.
    # This is already calculated using the connected league's scoring system.
    value = _extract_applied_total(player, SEASON, 1)
    if value is not None:
        return value

    # Fallbacks for player objects that omit the full season record.
    for attr in ("projected_total_points", "projected_points"):
        v = _safe(player, attr)
        if isinstance(v, (int, float)):
            return float(v)

    stats = _safe(player, "stats", None)
    if isinstance(stats, list):
        for blob in stats:
            if isinstance(blob, dict) and isinstance(blob.get("projected_points"), (int, float)):
                return float(blob["projected_points"])
    return None


def _extract_previous_actual_points(player):
    # ESPN full-season ACTUAL appliedTotal from last season, also in this league scoring.
    return _extract_applied_total(player, SEASON - 1, 0)

def _extract_rank(player):
    for attr in ("rank", "posRank"):
        v = _safe(player, attr)
        if isinstance(v, (int, float)):
            return float(v)
    return None

def sync_player_pool(limit=700):
    lg = league()

    # Build a complete pool: all currently rostered players plus free agents.
    # This avoids losing high-value players that ESPN still shows on a roster
    # before the new draft resets.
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

    pool = list(by_id.values())
    now = datetime.now(timezone.utc).isoformat()
    count = 0
    projection_count = 0

    with db() as con:
        # Refresh ESPN's projection source cleanly each time.
        con.execute(
            "DELETE FROM projection_sources WHERE season=? AND source_name='ESPN'",
            (SEASON,)
        )

        for p in pool:
            pid = _safe(p, "playerId")
            if pid is None:
                continue

            name = _safe(p, "name", "") or _safe(p, "playerName", "")
            pos = _safe(p, "position", "")
            nfl_team = _safe(p, "proTeam", "") or _safe(p, "proTeamAbbrev", "")
            injury = _safe(p, "injuryStatus", "") or _safe(p, "injury_status", "")
            bye = _safe(p, "bye_week")
            proj = _extract_projected_points(p)
            rank = _extract_rank(p)
            previous_actual = _extract_previous_actual_points(p)

            con.execute("""
                INSERT INTO players
                (espn_player_id,name,position,nfl_team,injury_status,bye_week,espn_projected_points,previous_actual_points,espn_rank,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(espn_player_id) DO UPDATE SET
                    name=excluded.name,
                    position=excluded.position,
                    nfl_team=excluded.nfl_team,
                    injury_status=excluded.injury_status,
                    bye_week=excluded.bye_week,
                    espn_projected_points=excluded.espn_projected_points,
                    previous_actual_points=excluded.previous_actual_points,
                    espn_rank=excluded.espn_rank,
                    updated_at=excluded.updated_at
            """, (pid, name, pos, str(nfl_team), str(injury), bye, proj, previous_actual, rank, now))

            if proj is not None:
                con.execute("""
                    INSERT INTO projection_sources
                    (espn_player_id,season,source_name,projected_points,source_weight)
                    VALUES (?,?,?,?,?)
                    ON CONFLICT(espn_player_id,season,source_name) DO UPDATE SET
                        projected_points=excluded.projected_points,
                        source_weight=excluded.source_weight
                """, (pid, SEASON, "ESPN", proj, 0.50))
                projection_count += 1
            count += 1

    return {
        "players": count,
        "espn_projections": projection_count,
        "missing_projections": count - projection_count
    }

def sync_draft():
    lg = league()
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
                (league_id,season,overall_pick,round_num,round_pick,espn_player_id,player_name,
                 fantasy_team_id,fantasy_team_name,source)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(league_id,season,overall_pick) DO UPDATE SET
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
            rows.append({"overall": overall, "player_name": pname})
    return rows
