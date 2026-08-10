# Fantasy Draft Agent — Git Patch: League-Scored Multi-Source Projections

This change is designed to be applied to the permanent Git repository.

## What changes

- ESPN 2026 projection remains ESPN `appliedTotal` — already scored by your league.
- ESPN player sync infers the league's linear scoring multipliers from `appliedStats / stats`.
- Adds FantasyPros official projections API support as an optional second source.
- FantasyPros RAW stat projections are converted to your ESPN league scoring before blending.
- External-source weight is reduced automatically when it cannot reproduce every scoring category.
- The blend accepts only rows marked `league_scored=1`.
- Adds source/coverage diagnostics.

## Before you start — verify your .env

Because this is an in-place Git update, do NOT replace your `.env`.

Verify it is still there:

```bash
cd ~/Projects/fantasy_draft_agent
ls -la .env
```

If it is missing, restore it from your previous local project before running anything.

## Optional: FantasyPros API key

FantasyPros' official projections API requires an API key.

Add this to your existing `.env` when you have a key:

```text
FANTASYPROS_API_KEY=your_key_here
```

Never commit that value.

## Apply the Git patch

From the permanent repository:

```bash
cd ~/Projects/fantasy_draft_agent
git checkout -b feature/league-scored-consensus
git apply ~/Downloads/league_scored_consensus.patch
python3 migrate.py
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 run.py
```

Test in this order:

1. Sync League
2. Sync Player Pool + ESPN Projections
3. Sync FantasyPros (requires API key)
4. Build Projection Blend
5. Build Top 300

Then commit:

```bash
git add .
git commit -m "Add league-scored multi-source projections"
git push -u origin feature/league-scored-consensus
```

After testing, merge to main:

```bash
git checkout main
git merge feature/league-scored-consensus
git push
```

## Important scoring guarantee

FantasyPros generic PPR point totals are never mixed directly with ESPN league-scored totals.

Only raw FantasyPros stat projections that have been passed through the inferred ESPN league scoring profile enter the blend.
