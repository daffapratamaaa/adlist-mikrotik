#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

VENV=".venv"

if [ ! -d "$VENV" ]; then
    echo "Creating virtual environment..."
    python3 -m venv "$VENV"
fi

source "$VENV/bin/activate"

echo "Converting source lists..."
bash scripts/convert.sh .work/lists

mkdir -p .work/validated

echo ""
echo "Validating source lists..."

for source in .work/lists/*.txt; do
    name="$(basename "$source" .txt)"

    python3 scripts/validate.py --mode full \
        --source "$source" \
        --output-active ".work/validated/${name}-active.txt" \
        --output-inactive ".work/validated/${name}-inactive.txt" \
        --max-workers "${BOOTSTRAP_WORKERS:-40}"
done

echo ""
echo "Exporting hosts-format lists..."
python3 scripts/export.py .work/lists lists

echo ""
echo "Bootstrap complete."
