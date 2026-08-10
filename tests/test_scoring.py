from app.services.scoring_service import LeagueScoringEngine

def test_standard_linear_scoring():
    items=[
        {"statId":3,"points":0.04},
        {"statId":4,"points":4},
        {"statId":20,"points":-2},
        {"statId":24,"points":0.1},
        {"statId":25,"points":6},
        {"statId":53,"points":0.5},
        {"statId":42,"points":0.1},
        {"statId":43,"points":6},
    ]
    stats={"pass_yds":4000,"pass_tds":30,"pass_ints":10,"rush_yds":400,"rush_tds":5}
    r=LeagueScoringEngine(items).score(stats)
    assert round(r.total,1)==330.0
    assert r.coverage==1.0

def test_every_25_pass_yards_rule():
    items=[{"statId":8,"points":1}]
    stats={"pass_yds":4124}
    r=LeagueScoringEngine(items).score(stats)
    assert r.total==164
