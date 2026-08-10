
from app.services.ranking_service import _replacement_targets

def test_one_qb_league_keeps_qb_bench_share_small():
    p={
        "team_count":12,
        "starters":{"QB":1,"RB":2,"WR":2,"TE":1,"FLEX":1,"OP":0},
        "bench":7,
        "superflex":False,
        "league_personality":"Custom ESPN",
    }
    t=_replacement_targets(p)
    assert t["QB"] < t["RB"]
    assert t["QB"] < t["WR"]

def test_superflex_increases_qb_replacement_depth():
    base={
        "team_count":12,
        "starters":{"QB":1,"RB":2,"WR":2,"TE":1,"FLEX":1,"OP":0},
        "bench":7,
        "superflex":False,
        "league_personality":"Custom ESPN",
    }
    sf={
        **base,
        "starters":{**base["starters"],"OP":1},
        "superflex":True,
    }
    assert _replacement_targets(sf)["QB"] > _replacement_targets(base)["QB"]
