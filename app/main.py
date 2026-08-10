from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db.database import init_db, db
from app.services.espn_service import sync_league, sync_players, sync_draft, sync_draft
from app.services.projection_service import calculate_projections
from app.services.ranking_service import build_rankings, get_top300, ranking_explanation, league_roster_profile
from app.services.validation_service import validate

app=FastAPI(title="Fantasy Draft Agent",version="4.0.0")
app.mount("/static",StaticFiles(directory="static"),name="static")

@app.on_event("startup")
def startup():
    init_db()

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.get("/api/health")
def health():
    return {"ok":True,"version":"4.0.0"}

@app.post("/api/league/sync")
def league_sync():
    try:return sync_league()
    except Exception as e:raise HTTPException(400,str(e))


@app.get("/api/scoring/audit")
def scoring_audit_endpoint():
    import json
    from app.services.scoring_service import scoring_audit
    with db() as con:
        row = con.execute("SELECT scoring_json FROM league_config WHERE id=1").fetchone()
    if not row or not row["scoring_json"]:
        raise HTTPException(400, "League scoring has not been synced.")
    items = json.loads(row["scoring_json"])
    return scoring_audit(items)

@app.post("/api/players/sync")
def players_sync():
    try:return sync_players()
    except Exception as e:raise HTTPException(400,str(e))

@app.post("/api/projections/calculate")
def project():
    try:return calculate_projections()
    except Exception as e:raise HTTPException(400,str(e))

@app.post("/api/rankings/build")
def rank():
    try:
        result=build_rankings()
        result["validation"]=validate()
        if not result["validation"]["ok"]:
            raise RuntimeError(" | ".join(result["validation"]["errors"]))
        return result
    except Exception as e:raise HTTPException(400,str(e))


@app.get("/api/league/profile")
def league_profile():
    try:
        return league_roster_profile()
    except Exception as e:
        raise HTTPException(400,str(e))

@app.get("/api/rankings/{espn_player_id}/why")
def why_player(espn_player_id:int):
    try:
        return ranking_explanation(espn_player_id)
    except Exception as e:
        raise HTTPException(400,str(e))


@app.post("/api/draft/sync")
def draft_sync():
    try:
        return sync_draft()
    except Exception as e:
        raise HTTPException(400, str(e))

@app.get("/api/draft/picks")
def get_draft_picks():
    with db() as con:
        cfg = con.execute("SELECT league_id,season FROM league_config WHERE id=1").fetchone()
        if not cfg:
            return []
        return [dict(r) for r in con.execute("""
            SELECT * FROM draft_picks
            WHERE league_id=? AND season=?
            ORDER BY overall_pick
        """, (cfg["league_id"], cfg["season"])).fetchall()]

@app.post("/api/draft/undo")
def undo_draft_pick():
    with db() as con:
        cfg = con.execute("SELECT league_id,season FROM league_config WHERE id=1").fetchone()
        if not cfg:
            raise HTTPException(400, "League not synced.")
        row = con.execute("""
            SELECT overall_pick FROM draft_picks
            WHERE league_id=? AND season=?
            ORDER BY overall_pick DESC LIMIT 1
        """, (cfg["league_id"], cfg["season"])).fetchone()
        if not row:
            return {"ok": True, "removed": None}
        con.execute("""
            DELETE FROM draft_picks
            WHERE league_id=? AND season=? AND overall_pick=?
        """, (cfg["league_id"], cfg["season"], row["overall_pick"]))
    return {"ok": True, "removed": row["overall_pick"]}

@app.get("/api/rankings")
def rankings():
    return get_top300()

@app.get("/api/validation")
def validation():
    return validate()

@app.get("/api/state")
def state():
    with db() as con:
        cfg=con.execute("SELECT * FROM league_config WHERE id=1").fetchone()
        players=con.execute("SELECT COUNT(*) n FROM players").fetchone()["n"]
        projected=con.execute("SELECT COUNT(*) n FROM projections").fetchone()["n"]
        ranked=con.execute("SELECT COUNT(*) n FROM rankings").fetchone()["n"]
    return {
        "league":dict(cfg) if cfg else None,
        "players":players,"projected":projected,"ranked":ranked
    }
