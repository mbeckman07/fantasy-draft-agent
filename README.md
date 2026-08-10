# Fantasy Draft Agent V3 — Local App

V3 rebuilds the core around one deterministic rule:

> FantasyPros preseason RAW statistical projections are converted to fantasy points using the scoring settings from your ESPN league.

The draft board then uses VBD derived from those league-scored projected points.

## Data ownership

ESPN:
- league scoring
- roster format
- player IDs / rosters
- ESPN projection shown only as a comparison

FantasyPros:
- raw preseason QB/RB/WR/TE projections

Our engine:
- fantasy-point calculation
- scoring coverage audit
- replacement levels
- VBD / draft order

## BEFORE YOU START — .env reminder

This update is applied inside your permanent Git repo. Your `.env` should stay there.

Verify:

```bash
cd ~/Projects/fantasy_draft_agent
ls -la .env
```

It must contain:

```text
ESPN_LEAGUE_ID=1508500230
ESPN_SEASON=2026
ESPN_S2=...
SWID=...
MY_TEAM_NAME=Mayor of TD Town
FANTASYPROS_API_KEY=...
```

Never commit `.env`.

## Apply the V3 reset patch

From the permanent repo:

```bash
cd ~/Projects/fantasy_draft_agent
git checkout main
git pull
git checkout -b feature/v3-core

git apply ~/Downloads/v3_core_reset.patch
```

Because this is a core reset, remove any stale runtime DB:

```bash
rm -f data/fantasy_draft_agent.db
```

Install and test:

```bash
source .venv/bin/activate
python3 -m pip install -r requirements.txt
pytest -q
python3 run.py
```

Open:

`http://127.0.0.1:8000`

Click in order:
1. Sync ESPN League + Scoring
2. Sync ESPN Players
3. Sync FantasyPros Raw Projections
4. Calculate My-League Projections
5. Build + Validate Top 300

## Scoring accuracy

The engine supports common linear and "Every N" ESPN rules for:
- pass attempts/completions/yards/TD/INT
- rush attempts/yards/TD
- receptions/receiving yards/receiving TD
- fumbles/fumbles lost
- two-point conversions

Game- and play-context bonuses (e.g. 300-yard game or 40-yard TD bonuses) cannot be perfectly derived from season-total preseason projections. V3 reports those rules and reduces the visible scoring coverage rather than pretending the output is exact.

## Git commit

After the board looks sane:

```bash
git add .
git commit -m "Rebuild core league-scored projection engine"
git push -u origin feature/v3-core
```
