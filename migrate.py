from app.db.database import db

def migrate():
    with db() as con:
        cols = {r["name"] for r in con.execute("PRAGMA table_info(players)").fetchall()}
        if "previous_actual_points" not in cols:
            con.execute("ALTER TABLE players ADD COLUMN previous_actual_points REAL")

if __name__ == "__main__":
    migrate()
    print("Database migration complete.")
