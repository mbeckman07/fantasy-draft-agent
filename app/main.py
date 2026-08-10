from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.db.database import init_db, db
from app.services.espn_service import sync_league, sync_player_pool, sync_draft
from app.services.projection_service import import_projection_csv, build_blend, sync_fantasypros, projection_status
from app.services.ranking_service import build_top300, get_top300
from app.services.draft_service import set_slot, recommendations, state

app=FastAPI(title="Fantasy Draft Agent",version="2.2.0")
app.mount("/static",StaticFiles(directory="static"),name="static")

class SlotIn(BaseModel):
    draft_slot:int
    draft_type:str="snake"

@app.on_event("startup")
def startup():
    init_db()

@app.get("/")
def home():
    return FileResponse("static/index.html")

@app.get("/api/health")
def health():
    return {"ok":True,"version":"2.2.0"}

@app.post("/api/espn/sync-league")
def api_sync_league():
    try:return sync_league()
    except Exception as e:raise HTTPException(status_code=400,detail=str(e))

@app.post("/api/espn/sync-player-pool")
def api_sync_players():
    try:return sync_player_pool()
    except Exception as e:raise HTTPException(status_code=400,detail=str(e))

@app.post("/api/espn/sync-draft")
def api_sync_draft():
    try:return {"ok":True,"picks":len(sync_draft())}
    except Exception as e:raise HTTPException(status_code=400,detail=str(e))

@app.post("/api/projections/import")
async def api_import_projection(file:UploadFile=File(...)):
    try:
        text=(await file.read()).decode("utf-8-sig")
        return import_projection_csv(text)
    except Exception as e:
        raise HTTPException(status_code=400,detail=str(e))


@app.post("/api/projections/sync-fantasypros")
def api_sync_fantasypros():
    try:
        return sync_fantasypros()
    except Exception as e:
        raise HTTPException(status_code=400,detail=str(e))

@app.get("/api/projections/status")
def api_projection_status():
    return projection_status()

@app.post("/api/projections/blend")
def api_blend():
    try:return build_blend()
    except Exception as e:raise HTTPException(status_code=400,detail=str(e))

@app.post("/api/rankings/build")
def api_build():
    try:
        rows=build_top300()
        return {"ok":True,"players":len(rows)}
    except Exception as e:
        raise HTTPException(status_code=400,detail=str(e))

@app.get("/api/rankings/top300")
def api_top():
    return get_top300()

@app.post("/api/draft-slot")
def api_slot(body:SlotIn):
    try:return set_slot(body.draft_slot,body.draft_type)
    except Exception as e:raise HTTPException(status_code=400,detail=str(e))

@app.get("/api/recommendations")
def api_recs(limit:int=10):
    return recommendations(max(1,min(limit,20)))

@app.get("/api/state")
def api_state():
    cfg,picks=state()
    with db() as con:
        players=con.execute("SELECT COUNT(*) n FROM players").fetchone()["n"]
        blends=con.execute("SELECT COUNT(*) n FROM blended_projections WHERE season=2026").fetchone()["n"]
        ranked=con.execute("SELECT COUNT(*) n FROM rankings WHERE season=2026").fetchone()["n"]
    return {"config":cfg,"draft":picks,"player_count":players,"blended_count":blends,"ranked_count":ranked}
