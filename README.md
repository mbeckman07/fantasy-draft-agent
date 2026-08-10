# Fantasy Draft Agent 2.1 — League-Scoring Native

Version 2.1 makes ESPN's own league-scored totals the authoritative ESPN input.

## Why this is better

The authenticated ESPN player payload contains season-level stats records.

For a full-season record:
- `scoringPeriodId = 0`
- `statSplitTypeId = 0`

ESPN uses:
- `statSourceId = 0` for ACTUAL stats
- `statSourceId = 1` for PROJECTED stats

Most importantly, ESPN returns `appliedTotal`.

`appliedTotal` is the fantasy-point total AFTER ESPN applies the connected league's scoring rules.

Version 2.1 therefore uses:

- 2026 ESPN projection = season 2026 / statSourceId 1 / `appliedTotal`
- 2025 actual = season 2025 / statSourceId 0 / `appliedTotal`

This avoids re-creating your ESPN scoring rules by hand for the ESPN source.

## BEFORE YOU START — restore .env

The ZIP never contains your ESPN cookies.

Copy the working file from 2.0.1:

```bash
cp ~/Downloads/fantasy_draft_agent_2_0_1/.env \
   ~/Downloads/fantasy_draft_agent_2_1/.env
```

Verify:

```bash
ls -la ~/Downloads/fantasy_draft_agent_2_1
```

You should see `.env`.

## Install

```bash
cd ~/Downloads/fantasy_draft_agent_2_1
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 run.py
```

Open:
`http://127.0.0.1:8000`

## Button order

1. Sync League
2. Sync Player Pool + ESPN Projections
3. Build Projection Blend
4. Build Top 300

The Top 300 displays both:
- 2026 projected points in your scoring
- 2025 actual points in your scoring

## Consensus source rule

A second/consensus source is allowed into the blend ONLY if its projected points have already been converted to the same league scoring system.

We will not mix generic PPR projected points with your league-scored ESPN totals.

## GitHub setup

This project is ready for one permanent Git repository.

Recommended permanent folder:

```bash
mkdir -p ~/Projects
cp -R ~/Downloads/fantasy_draft_agent_2_1 ~/Projects/fantasy_draft_agent
cd ~/Projects/fantasy_draft_agent
```

IMPORTANT: copy `.env` into the permanent folder too:

```bash
cp ~/Downloads/fantasy_draft_agent_2_0_1/.env \
   ~/Projects/fantasy_draft_agent/.env
```

Then initialize Git:

```bash
git init
git add .
git commit -m "Fantasy Draft Agent 2.1 league-scoring native"
```

`.env` is excluded by `.gitignore` and must remain private.

After you create an empty GitHub repository named `fantasy-draft-agent`, connect it:

```bash
git branch -M main
git remote add origin YOUR_GITHUB_REPOSITORY_URL
git push -u origin main
```

From that point forward, keep this one folder and update it in place.
