# V4 League-Aware Rankings

Adds three transparent ranking systems:

1. Projection Rank — pure ESPN league-scored projected points.
2. VBD Rank — projection minus replacement value derived from your actual ESPN roster.
3. Draft Rank — 50% VBD percentile + 35% projection percentile + 15% scarcity.

The purpose is to prevent either extreme:
- pure projected points overvaluing QB in one-QB formats
- pure VBD pushing highly valuable, high-scoring QBs too far down

## Before you start

Keep the existing `.env` in the permanent repo:

```bash
cd ~/Projects/fantasy_draft_agent
ls -la .env
```

## Apply

```bash
cd ~/Projects/fantasy_draft_agent
git checkout feature/v3-core
git apply ~/Downloads/v4_league_aware_rankings.patch

source .venv/bin/activate
PYTHONPATH=. pytest -q
rm -f data/fantasy_draft_agent.db
python3 run.py
```

Then rebuild in order:
1. Sync ESPN League + Scoring
2. Sync ESPN Players
3. Load ESPN League-Scored Projections
4. Build + Validate Top 300

The UI now shows:
- Draft Rank
- Projection Rank
- VBD Rank
- Projected Points
- VBD
- Draft Score
- League Personality / lineup slots
- Why? explanation for every player
