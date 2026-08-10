import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path("data/fantasy_draft_agent.db")

SCHEMA = """
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS league_config (
    id INTEGER PRIMARY KEY CHECK(id=1),
    league_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    league_name TEXT,
    team_count INTEGER,
    my_team_name TEXT,
    roster_json TEXT,
    scoring_json TEXT,
    unsupported_scoring_json TEXT,
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS players (
    espn_player_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    position TEXT,
    nfl_team TEXT,
    injury_status TEXT,
    espn_projection REAL,
    updated_at TEXT
);


CREATE TABLE IF NOT EXISTS projections (
    espn_player_id INTEGER NOT NULL,
    season INTEGER NOT NULL,
    source_name TEXT NOT NULL,
    projected_points REAL NOT NULL,
    scoring_coverage REAL NOT NULL,
    detail_json TEXT,
    PRIMARY KEY (espn_player_id, season, source_name),
    FOREIGN KEY (espn_player_id) REFERENCES players(espn_player_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rankings (
    season INTEGER NOT NULL,
    draft_rank INTEGER NOT NULL,
    projection_rank INTEGER NOT NULL,
    vbd_rank INTEGER NOT NULL,
    espn_player_id INTEGER NOT NULL,
    projected_points REAL NOT NULL,
    replacement_points REAL,
    vbd REAL NOT NULL,
    scarcity REAL NOT NULL DEFAULT 0,
    draft_score REAL NOT NULL DEFAULT 0,
    position_rank INTEGER,
    PRIMARY KEY (season, draft_rank),
    FOREIGN KEY (espn_player_id) REFERENCES players(espn_player_id) ON DELETE CASCADE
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
    source TEXT NOT NULL DEFAULT 'espn',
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
