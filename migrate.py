from app.db.database import db

def migrate():
    with db() as con:
        cols = {r["name"] for r in con.execute("PRAGMA table_info(players)").fetchall()}
        if "previous_actual_points" not in cols:
            con.execute("ALTER TABLE players ADD COLUMN previous_actual_points REAL")

        config_cols = {r["name"] for r in con.execute("PRAGMA table_info(config)").fetchall()}
        if "scoring_profile_json" not in config_cols:
            con.execute("ALTER TABLE config ADD COLUMN scoring_profile_json TEXT")

        proj_cols = {r["name"] for r in con.execute("PRAGMA table_info(projection_sources)").fetchall()}
        if "league_scored" not in proj_cols:
            con.execute("ALTER TABLE projection_sources ADD COLUMN league_scored INTEGER NOT NULL DEFAULT 0")
        if "scoring_coverage" not in proj_cols:
            con.execute("ALTER TABLE projection_sources ADD COLUMN scoring_coverage REAL NOT NULL DEFAULT 1.0")

if __name__ == "__main__":
    migrate()
    print("Database migration complete.")
