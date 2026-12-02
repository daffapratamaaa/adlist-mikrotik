#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

echo "Converting source lists..."
bash scripts/convert.sh .work/lists

echo ""
echo "Exporting hosts-format lists..."
python3 scripts/export.py .work/lists lists

echo ""
echo "Update complete."
