
from app.services.scoring_service import scoring_audit

def test_scoring_audit_ignores_kicker_dst_for_offensive_coverage():
    items = [
        {"statId": 3, "points": 0.04},   # supported offense
        {"statId": 45, "points": 4},     # offensive context
        {"statId": 74, "points": 5},     # kicker
        {"statId": 89, "points": 10},    # D/ST
        {"statId": 64, "points": -1},    # intentionally unclassified
    ]
    a = scoring_audit(items)
    assert len(a["supported_offense"]) == 1
    assert len(a["offensive_context_bonus"]) == 1
    assert len(a["kicker_irrelevant"]) == 1
    assert len(a["dst_irrelevant"]) == 1
    assert len(a["unclassified"]) == 1
    assert a["offensive_rule_count"] == 3
    assert a["exact_offensive_coverage"] == round(1/3, 3)
