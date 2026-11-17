#!/usr/bin/env bash
# Replay the entire release verification. No network, no install, no manual steps.
# Implements the 9-step sequence in docs/plan.md (P11).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"
mkdir -p docs/evidence

echo "== REPRODUCE: 9-step release verification =="
python3 scripts/verify_release.py 2>&1 | tee docs/evidence/reproduce.log
status=${PIPESTATUS[0]}

echo
echo "== Evidence artifacts =="
for f in docs/RELEASE.md 07-evidence.json docs/evidence/reproduce.json \
         docs/evidence/golden-diff.txt docs/evidence/deps.json \
         docs/evidence/checksums-pre.sha256; do
  if [ -f "$f" ]; then printf '  %s  %s bytes\n' "$f" "$(wc -c < "$f")"; fi
done

exit "$status"
