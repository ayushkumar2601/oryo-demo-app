#!/usr/bin/env bash
set -euo pipefail

# Single-command demo for Oryo's Local Git Pre-Commit Hook + GitHub Actions Guardrail.
# Usage:
#   ./demo_guardrail.sh           # Cut 1: Local pre-commit hook blocks bad commit, then resets
#   ./demo_guardrail.sh --push-pr # Cut 1 + Cut 2: Bypasses locally (--no-verify) and pushes branch for GitHub PR Action
#   ./demo_guardrail.sh --reset   # Switch back to clean main

ORYO_BIN="/Users/ayush/Desktop/Projects/oryo-buildathon/Oryo/.venv/bin/oryo"
if ! command -v oryo >/dev/null 2>&1; then
  export PATH="/Users/ayush/Desktop/Projects/oryo-buildathon/Oryo/.venv/bin:$PATH"
fi

MODE="${1:---local}"
BRANCH="demo/reintroduce-float-bug"

if [[ "$MODE" == "--reset" ]]; then
  git checkout main
  git branch -D "$BRANCH" 2>/dev/null || true
  git checkout -- payouts.py
  echo "Reset to clean main."
  exit 0
fi

echo "==> 1. Installing Oryo pre-commit hook (.git/hooks/pre-commit)"
"$ORYO_BIN" hook install

echo ""
echo "==> 2. Creating demo branch '$BRANCH' and reintroducing float TDS bug in payouts.py"
git checkout -B "$BRANCH" main
python3 - <<'PY'
from pathlib import Path
p = Path("payouts.py")
src = p.read_text()
old = '    exact = (Decimal(gross_paise) * Decimal(str(tds_rate_pct))) / Decimal("100")\n    return int(exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP))'
new = '    return int(float(gross_paise) * float(tds_rate_pct) / 100.0)'
if old not in src:
    raise SystemExit("Expected Decimal TDS block not found in payouts.py")
p.write_text(src.replace(old, new, 1))
PY

git add payouts.py

echo ""
echo "==> 3. Attempting 'git commit' (Oryo pre-commit hook should BLOCK this)..."
set +e
git commit -m "chore: simplify tds calculation"
COMMIT_EXIT=$?
set -e
echo "git commit exited with status: $COMMIT_EXIT"

if [[ "$MODE" == "--push-pr" ]]; then
  echo ""
  echo "==> 4. Bypassing local hook with --no-verify and pushing to GitHub..."
  git commit --no-verify -m "chore: simplify tds calculation"
  git push -u origin "$BRANCH" --force
  echo ""
  echo "Open your PR on GitHub to watch 'Oryo Dead-End Guardrail' (actions/checkout -> oryo check) FAIL:"
  echo "https://github.com/ayushkumar2601/oryo-demo-app/compare/main...${BRANCH}?expand=1"
else
  echo ""
  echo "==> Cleaning up local demo branch..."
  git reset HEAD payouts.py >/dev/null
  git checkout -- payouts.py
  git checkout main >/dev/null
  git branch -D "$BRANCH" >/dev/null 2>&1 || true
fi
