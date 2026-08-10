
from app.services.espn_service import _season_applied_total

class Dummy:
    projected_total_points = 312.5
    total_points = 288.0
    stats = {}

def test_projected_total_points_preferred():
    assert _season_applied_total(Dummy(), 2026, 1) == 312.5

def test_total_points_for_actual():
    assert _season_applied_total(Dummy(), 2025, 0) == 288.0

class StatsDummy:
    projected_total_points = None
    total_points = None
    stats = {0: {"projected_points": 301.25, "points": 275.0}}

def test_stats_dict_fallback():
    assert _season_applied_total(StatsDummy(), 2026, 1) == 301.25
