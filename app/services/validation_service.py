from collections import Counter
from app.services.ranking_service import get_top300

def validate():
    rows = get_top300()
    errors=[]
    warnings=[]

    if len(rows) < 100:
        errors.append(f"Only {len(rows)} ranked players exist.")

    if rows:
        if len({r["projection_rank"] for r in rows}) != len(rows):
            errors.append("Projection ranks are not unique.")
        if len({r["vbd_rank"] for r in rows}) != len(rows):
            errors.append("VBD ranks are not unique.")
        top10=rows[:10]
        top25=rows[:25]
        c10=Counter(r["position"] for r in top10)
        c25=Counter(r["position"] for r in top25)

        if c10.get("QB",0) > 5:
            errors.append("More than five QBs are in the Top 10 draft ranks.")
        if c25.get("QB",0) > 12:
            errors.append("More than twelve QBs are in the Top 25 draft ranks.")

        if any(float(r["projected_points"]) <= 0 for r in top10):
            errors.append("A Top-10 player has a non-positive projection.")

        low_coverage = [r for r in rows[:50] if float(r["scoring_coverage"]) < .75]
        if low_coverage:
            warnings.append(
                f"{len(low_coverage)} Top-50 players have under 75% scoring-rule coverage."
            )

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "top10": rows[:10],
    }
