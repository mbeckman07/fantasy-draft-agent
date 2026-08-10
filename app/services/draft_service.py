from math import exp
from app.db.database import db
from app.services.ranking_service import get_top300, replacement_values

def config():
    with db() as con:
        r = con.execute("SELECT * FROM config WHERE id=1").fetchone()
    return dict(r) if r else {}

def set_slot(slot, draft_type="snake"):
    cfg = config()
    n = int(cfg.get("team_count") or 0)
    if n and not 1 <= slot <= n:
        raise ValueError(f"Draft slot must be between 1 and {n}.")
    with db() as con:
        con.execute("UPDATE config SET draft_slot=?,draft_type=? WHERE id=1", (slot,draft_type))
    return {"draft_slot": slot, "draft_type": draft_type}

def owned_picks(slot, team_count, rounds=20, draft_type="snake"):
    out=[]
    if not slot or not team_count:
        return out
    for rnd in range(1,rounds+1):
        rp = team_count-slot+1 if draft_type=="snake" and rnd%2==0 else slot
        out.append((rnd-1)*team_count+rp)
    return out

def state():
    cfg=config()
    with db() as con:
        picks=[dict(r) for r in con.execute("""
            SELECT * FROM draft_picks
            WHERE league_id=? AND season=?
            ORDER BY overall_pick
        """,(cfg.get("league_id"),cfg.get("season"))).fetchall()]
    return cfg,picks

def recommendations(limit=10):
    cfg,picks=state()
    top=get_top300()
    drafted={str(p["espn_player_id"]) for p in picks if p.get("espn_player_id") is not None}
    available=[p for p in top if str(p["espn_player_id"]) not in drafted]

    team_count=int(cfg.get("team_count") or 12)
    baselines=replacement_values(top,team_count)

    current=max([p["overall_pick"] for p in picks],default=0)
    owned=owned_picks(cfg.get("draft_slot"),team_count,draft_type=cfg.get("draft_type") or "snake")
    future=[p for p in owned if p>current]
    next_pick=future[0] if future else None
    following=future[1] if len(future)>1 else None

    out=[]
    for p in available[:100]:
        proj=float(p["projected_points"])
        repl=baselines.get(p["position"],proj)
        vbd=proj-repl
        score=proj+0.60*vbd
        reasons=[f"{proj:.1f} projected points"]

        if vbd>0:
            reasons.append(f"+{vbd:.1f} over {p['position']} replacement")

        survival=None
        # ADP not populated yet in 2.0; survival is left null until we add ADP.
        out.append({
            **p,
            "vbd":round(vbd,2),
            "recommendation_score":round(score,2),
            "next_pick":next_pick,
            "following_pick":following,
            "survival_to_following_pick":survival,
            "reasons":reasons
        })

    out.sort(key=lambda x:x["recommendation_score"],reverse=True)
    return out[:limit]
