# Fantasy Draft Agent — ESPN-Only Mode

This update removes FantasyPros completely.

## New architecture

ESPN provides:
- league settings
- roster format
- player pool
- league-scored 2026 projected points (`appliedTotal`)
- draft data in later phases

The Top 300 uses:
1. ESPN league-scored projected points
2. VBD based on your roster configuration
3. position replacement levels

No paid external projection API is required.

## BEFORE YOU START — .env reminder

Your existing `.env` stays in place.

```bash
cd ~/Projects/fantasy_draft_agent
ls -la .env
```

It only needs:

```text
ESPN_LEAGUE_ID=1508500230
ESPN_SEASON=2026
ESPN_S2=...
SWID=...
MY_TEAM_NAME=Mayor of TD Town
```

You can remove `FANTASYPROS_API_KEY` if it is still there.

Never commit `.env`.

## Apply patch

```bash
cd ~/Projects/fantasy_draft_agent
git checkout feature/v3-core
git apply ~/Downloads/espn_only_projection_engine.patch

source .venv/bin/activate
PYTHONPATH=. pytest -q
```

Reset the local runtime database:

```bash
rm -f data/fantasy_draft_agent.db
```

Start:

```bash
python3 run.py
```

Dashboard order:

1. Sync ESPN League + Scoring
2. Sync ESPN Players
3. Load ESPN League-Scored Projections
4. Build + Validate Top 300

## Important ranking distinction

Projected Points:
- ESPN `appliedTotal`
- already scored using your ESPN league scoring

Draft Rank:
- VBD derived from those projected points and your roster format

This prevents a one-QB league from simply sorting by raw QB scoring.

## Git commit

After validating the board:

```bash
git add .
git commit -m "Remove FantasyPros and use ESPN league-scored projections"
git push
```
