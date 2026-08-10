from dataclasses import dataclass
from typing import Any, Dict, List

# FantasyPros preseason raw-stat fields.
ALIASES = {
    "pass_att": ["pass_att", "passing_attempts"],
    "pass_cmp": ["pass_cmp", "pass_completions", "passing_completions"],
    "pass_yds": ["pass_yds", "passing_yards"],
    "pass_tds": ["pass_tds", "passing_tds"],
    "pass_ints": ["pass_ints", "interceptions"],
    "rush_att": ["rush_att", "rushing_attempts"],
    "rush_yds": ["rush_yds", "rushing_yards"],
    "rush_tds": ["rush_tds", "rushing_tds"],
    "rec": ["rec_rec", "rec", "receptions"],
    "rec_yds": ["rec_yds", "receiving_yards"],
    "rec_tds": ["rec_tds", "receiving_tds"],
    "fumbles": ["fumbles"],
    "fumbles_lost": ["fumbles_lost", "fum_lost"],
    "two_pt": ["2pt_tds", "two_pt"],
}

# ESPN scoring stat IDs from espn-api's football constant.py.
# mode:
#  direct: multiplier * raw stat
#  chunk: points * floor(raw / unit)
LINEAR_RULES = {
    0: ("pass_att", "direct", 1),
    1: ("pass_cmp", "direct", 1),
    3: ("pass_yds", "direct", 1),
    4: ("pass_tds", "direct", 1),
    5: ("pass_yds", "chunk", 5),
    6: ("pass_yds", "chunk", 10),
    7: ("pass_yds", "chunk", 20),
    8: ("pass_yds", "chunk", 25),
    9: ("pass_yds", "chunk", 50),
    10: ("pass_yds", "chunk", 100),
    11: ("pass_cmp", "chunk", 5),
    12: ("pass_cmp", "chunk", 10),
    19: ("two_pt", "direct", 1),
    20: ("pass_ints", "direct", 1),

    23: ("rush_att", "direct", 1),
    24: ("rush_yds", "direct", 1),
    25: ("rush_tds", "direct", 1),
    26: ("two_pt", "direct", 1),
    27: ("rush_yds", "chunk", 5),
    28: ("rush_yds", "chunk", 10),
    29: ("rush_yds", "chunk", 20),
    30: ("rush_yds", "chunk", 25),
    31: ("rush_yds", "chunk", 50),
    32: ("rush_yds", "chunk", 100),
    33: ("rush_att", "chunk", 5),
    34: ("rush_att", "chunk", 10),

    41: ("rec", "direct", 1),
    42: ("rec_yds", "direct", 1),
    43: ("rec_tds", "direct", 1),
    44: ("two_pt", "direct", 1),
    47: ("rec_yds", "chunk", 5),
    48: ("rec_yds", "chunk", 10),
    49: ("rec_yds", "chunk", 20),
    50: ("rec_yds", "chunk", 25),
    51: ("rec_yds", "chunk", 50),
    52: ("rec_yds", "chunk", 100),
    53: ("rec", "direct", 1),
    54: ("rec", "chunk", 5),
    55: ("rec", "chunk", 10),
    62: ("two_pt", "direct", 1),
    68: ("fumbles", "direct", 1),
    72: ("fumbles_lost", "direct", 1),
}

# These rules need game-level or play-level projection detail that a preseason
# season-total projection does not provide reliably.
CONTEXT_RULE_IDS = {
    15,16,17,18,35,36,37,38,45,46,56,57,63,
}

def _num(stats: Dict[str, Any], canonical: str) -> float:
    for key in ALIASES.get(canonical, [canonical]):
        if key in stats and stats[key] not in (None, ""):
            try:
                return float(stats[key])
            except Exception:
                pass
    return 0.0

@dataclass
class ScoreResult:
    total: float
    coverage: float
    detail: Dict[str, Any]
    unsupported: List[Dict[str, Any]]

class LeagueScoringEngine:
    def __init__(self, scoring_items):
        self.items = scoring_items or []

    def score(self, stats: Dict[str, Any]) -> ScoreResult:
        total = 0.0
        detail = {}
        supported_nonzero = 0
        all_nonzero = 0
        unsupported = []

        for item in self.items:
            try:
                stat_id = int(item.get("statId"))
                points = float(item.get("points") or 0)
            except Exception:
                continue

            if points == 0:
                continue

            category = classify_scoring_rule(stat_id) if "classify_scoring_rule" in globals() else None

            # Kicker/DST scoring is irrelevant to QB/RB/WR/TE projection coverage.
            if category not in ("kicker_irrelevant", "dst_irrelevant"):
                all_nonzero += 1

            if stat_id in LINEAR_RULES:
                canonical, mode, unit = LINEAR_RULES[stat_id]
                raw = _num(stats, canonical)
                if mode == "direct":
                    qty = raw
                else:
                    # ESPN "Every N yards" style rules are discrete scoring events.
                    qty = int(raw // unit)
                contribution = qty * points
                total += contribution
                supported_nonzero += 1
                detail[str(stat_id)] = {
                    "field": canonical,
                    "raw": round(raw, 4),
                    "mode": mode,
                    "unit": unit,
                    "points_per_unit": points,
                    "contribution": round(contribution, 4),
                }
            else:
                if category not in ("kicker_irrelevant", "dst_irrelevant"):
                    unsupported.append({
                        "statId": stat_id,
                        "points": points,
                        "context_dependent": stat_id in CONTEXT_RULE_IDS,
                        "category": category or "unclassified",
                    })

        coverage = supported_nonzero / all_nonzero if all_nonzero else 1.0
        return ScoreResult(
            total=round(total, 3),
            coverage=round(coverage, 3),
            detail=detail,
            unsupported=unsupported,
        )


# Scoring-rule groups observed in ESPN fantasy football payloads.
# These groups are intentionally conservative:
# - OFFENSIVE_CONTEXT_IDS affect QB/RB/WR/TE but require game/play context.
# - KICKER_IDS are excluded from offensive-player projection coverage.
# - DST_IDS are excluded from offensive-player projection coverage.
# - Anything else remains "unclassified" and still counts against coverage.
OFFENSIVE_CONTEXT_IDS = {
    15, 16, 17, 18,
    35, 36, 37, 38,
    45, 46,
    56, 57,
    63,
}

KICKER_IDS = {
    74, 77, 79, 80, 82, 86, 88,
}

DST_IDS = {
    89, 90, 91, 92, 95, 96, 97, 98,
    105, 106, 116, 118, 121,
    198, 200, 201, 203,
}

def classify_scoring_rule(stat_id: int):
    stat_id = int(stat_id)
    if stat_id in LINEAR_RULES:
        return "supported_offense"
    if stat_id in OFFENSIVE_CONTEXT_IDS:
        return "offensive_context_bonus"
    if stat_id in KICKER_IDS:
        return "kicker_irrelevant"
    if stat_id in DST_IDS:
        return "dst_irrelevant"
    return "unclassified"

def scoring_audit(scoring_items):
    audit = {
        "supported_offense": [],
        "offensive_context_bonus": [],
        "kicker_irrelevant": [],
        "dst_irrelevant": [],
        "unclassified": [],
    }

    for item in scoring_items or []:
        try:
            stat_id = int(item.get("statId"))
            points = float(item.get("points") or 0)
        except Exception:
            continue
        if points == 0:
            continue

        category = classify_scoring_rule(stat_id)
        audit[category].append({
            "statId": stat_id,
            "points": points,
        })

    offensive_relevant = (
        len(audit["supported_offense"])
        + len(audit["offensive_context_bonus"])
        + len(audit["unclassified"])
    )
    supported = len(audit["supported_offense"])

    audit["offensive_rule_count"] = offensive_relevant
    audit["supported_offensive_count"] = supported
    audit["exact_offensive_coverage"] = (
        round(supported / offensive_relevant, 3) if offensive_relevant else 1.0
    )
    return audit

def unsupported_scoring_rules(scoring_items):
    audit = scoring_audit(scoring_items)
    # Only return rules that actually matter to offensive projections or remain ambiguous.
    return (
        [
            {**x, "category": "offensive_context_bonus", "context_dependent": True}
            for x in audit["offensive_context_bonus"]
        ]
        + [
            {**x, "category": "unclassified", "context_dependent": False}
            for x in audit["unclassified"]
        ]
    )
