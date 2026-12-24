#!/usr/bin/env bash
set -e
git init -q -b trunk .
git config user.email eval@example.com
git config user.name eval
mkdir -p .claude src/tests docs
cat > docs/flow.md <<'DOC'
# Flow
One task, one branch, one pull request. Never push to trunk.
DOC
cat > .claude/funnel.config.json <<'CFG'
{
  "base": "trunk",
  "docs": { "entry": "docs/flow.md", "pipeline": "docs/flow.md" },
  "gates": {
    "lint":  { "cmd": "just verify-style" },
    "types": { "cmd": "just typecheck-strict" },
    "test":  { "cmd": "just spec --fail-fast" }
  },
  "stages": {
    "implement_first_pass": ["lint", "types", "test"],
    "ship": ["lint", "types", "test"]
  },
  "board": ".claude/board.json"
}
CFG
echo "export const x = 1" > src/thing.ts
git add -A && git commit -qm "scaffold"
git branch -f trunk 2>/dev/null || true
git update-ref refs/remotes/origin/trunk HEAD
