# V3 Scoring Audit Upgrade

This patch fixes the misleading "38 unsupported rules" warning.

It separates ESPN scoring rules into:
- supported offensive rules
- offensive context/game bonuses
- kicker rules (irrelevant to QB/RB/WR/TE board)
- D/ST rules (irrelevant to QB/RB/WR/TE board)
- unclassified rules that still need review

## Before you start — .env reminder

This is an in-place Git update. Keep your existing `.env`.

```bash
cd ~/Projects/fantasy_draft_agent
ls -la .env
```

Do not commit `.env`.

## Apply

```bash
cd ~/Projects/fantasy_draft_agent
git checkout feature/v3-core
git apply ~/Downloads/v3_scoring_audit.patch

source .venv/bin/activate
PYTHONPATH=. pytest -q
```

Restart:

```bash
python3 run.py
```

Then click **Sync ESPN League + Scoring** again.

The new League Scoring Audit panel will show exact counts and list every active scoring rule by category.

Important: ambiguous rules are NOT silently ignored. They remain "Unclassified" until resolved.
