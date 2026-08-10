import sqlite3
from pathlib import Path
from contextlib import contextmanager

DB_PATH = Path("data/fantasy_draft_agent.db")

SCHEMA = """
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS config (
    id INTEGER PRIMARY KEY CHECK (id=1),
    league_id INTEGER,
    season INTEGER,
    league_name TEXT,
    team_count INTEGER,
    my_team_id INTEGER,
    my_team_name TEXT,
    draft_slot INTEGER,
    draft_type TEXT DEFAULT 'snake',
    scoring_profile_json TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS players (
    espn_player_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    position TEXT,
    nfl_team TEXT,
    injury_status TEXT,
    bye_week INTEGER,
    espn_projected_points REAL,
    previous_actual_points REAL,
    espn_rank REAL,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS projection_sources (
    espn_player_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    source_name TEXT NOT NULL,
    projected_points REAL,
    source_weight REAL NOT NULL DEFAULT 1.0,
    league_scored INTEGER NOT NULL DEFAULT 0,
    scoring_coverage REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (espn_player_id, season, source_name)
);

CREATE TABLE IF NOT EXISTS blended_projections (
    espn_player_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    projected_points REAL NOT NULL,
    source_count INTEGER NOT NULL,
    source_breakdown TEXT,
    PRIMARY KEY (espn_player_id, season)
);

CREATE TABLE IF NOT EXISTS rankings (
    season INTEGER NOT NULL,
    rank INTEGER NOT NULL,
    espn_player_id INTEGER NOT NULL,
    projected_points REAL NOT NULL,
    PRIMARY KEY (season, rank)
);

CREATE TABLE IF NOT EXISTS draft_picks (
    league_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    overall_pick INTEGER NOT NULL,
    round_num INTEGER,
    round_pick INTEGER,
    espn_player_id INTEGER,
    player_name TEXT,
    fantasy_team_id INTEGER,
    fantasy_team_name TEXT,
    source TEXT,
    PRIMARY KEY (league_id, season, overall_pick)
);
"""

@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()

def init_db():
    with db() as con:
        con.executescript(SCHEMA)
