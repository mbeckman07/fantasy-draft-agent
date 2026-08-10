# ESPN Projection Extraction Fix

Fixes the "Only 0 league-scored projections found" regression.

The ESPN-only rewrite was too strict and only accepted a raw ESPN list-shaped stats record.
espn-api commonly exposes season totals directly as:

- `projected_total_points`
- `total_points`

and can expose normalized stats as:

- `stats[0]["projected_points"]`
- `stats[0]["points"]`

The extractor now supports all of these shapes and reports how many offensive players received projections during player sync.

## Apply

```bash
cd ~/Projects/fantasy_draft_agent
git checkout feature/v3-core
git apply ~/Downloads/espn_projection_extractor_fix.patch

source .venv/bin/activate
PYTHONPATH=. pytest -q
rm -f data/fantasy_draft_agent.db
python3 run.py
```

Then click:
1. Sync ESPN League + Scoring
2. Sync ESPN Players

The status should report a non-zero `offensive projections` count.

Then:
3. Load ESPN League-Scored Projections
4. Build + Validate Top 300
