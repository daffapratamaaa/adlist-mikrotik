#!/usr/bin/env bash
set -euo pipefail

# Move to repository root
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

declare -A LISTS

# OISD
LISTS["https://big.oisd.nl"]="oisd-big.txt"
LISTS["https://small.oisd.nl"]="oisd-small.txt"

# StevenBlack
LISTS["https://raw.githubusercontent.com/StevenBlack/hosts/master/hosts"]="stevenblack.txt"

# HaGeZi
LISTS["https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/light.txt"]="hagezi-light.txt"
LISTS["https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/multi.txt"]="hagezi-multi.txt"
LISTS["https://raw.githubusercontent.com/hagezi/dns-blocklists/main/adblock/pro.txt"]="hagezi-pro.txt"

# HaGeZi Legacy
LISTS["https://raw.githubusercontent.com/hagezi/dns-blocklists-legacy/main/hosts/light.txt"]="hagezi-light-legacy.txt"
LISTS["https://raw.githubusercontent.com/hagezi/dns-blocklists-legacy/main/hosts/multi.txt"]="hagezi-multi-legacy.txt"
LISTS["https://raw.githubusercontent.com/hagezi/dns-blocklists-legacy/main/hosts/pro.txt"]="hagezi-pro-legacy.txt"

# AdGuard DNS Filter
LISTS["https://adguardteam.github.io/HostlistsRegistry/assets/filter_1.txt"]="adguard-dns-filter.txt"

# Internal output directory (plain domains, not public hosts files)
OUTPUT_DIR="${1:-.work/lists}"

mkdir -p "$OUTPUT_DIR"

# Extract and validate domain names
extract_domains() {
    python3 - "$1" "$2" <<'PY'
import re
import sys
from pathlib import Path

source = Path(sys.argv[1])
output = Path(sys.argv[2])

domain_re = re.compile(
    r"^(?=.{1,253}$)"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z]{2,63}\.?$"
)

domains = set()

for raw_line in source.read_text(
    encoding="utf-8", errors="ignore"
).splitlines():

    line = raw_line.strip()

    # Ignore empty lines, comments and section headers
    if not line or line.startswith(("#", "!", "[")):
        continue

    # Ignore exception rules, negative rules, regex rules and wildcards
    if line.startswith(("@@", "-", "/")) or "*" in line:
        continue

    candidates = []

    # Hosts format: IP domain [domain ...]
    hosts = re.match(
        r"^(?:0\.0\.0\.0|127\.0\.0\.1|::1|0:0:0:0:0:0:0:1)\s+(.+)$",
        line,
        re.IGNORECASE,
    )

    if hosts:
        candidates.extend(hosts.group(1).split())

    # Adblock format: ||domain^
    elif line.startswith("||"):
        match = re.fullmatch(r"\|\|([^/^$*|]+)\^", line)
        if match:
            candidates.append(match.group(1))

    # Plain domain format
    else:
        candidates.append(line)

    for candidate in candidates:
        candidate = candidate.strip().lower().rstrip(".")

        if (
            domain_re.fullmatch(candidate)
            and "*" not in candidate
            and not candidate.startswith(".")
        ):
            domains.add(candidate)

output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(
    "".join(domain + "\n" for domain in sorted(domains)),
    encoding="utf-8",
)

print(f"  -> {output} ({len(domains)} domains)")
PY
}

convert_list() {
    local url="$1"
    local output="$2"
    local tmpfile

    tmpfile=$(mktemp)
    trap 'rm -f "$tmpfile"' RETURN

    echo "Fetching $url ..."

    if ! curl -fsSL --retry 3 --max-time 120 "$url" -o "$tmpfile"; then
        echo "ERROR: Failed to fetch $url" >&2
        return 1
    fi

    if [ ! -s "$tmpfile" ]; then
        echo "ERROR: Empty response from $url" >&2
        return 1
    fi

    extract_domains "$tmpfile" "$OUTPUT_DIR/$output"

    if [ ! -s "$OUTPUT_DIR/$output" ]; then
        echo "ERROR: No valid domains extracted from $url" >&2
        return 1
    fi
}

echo "Starting Universal-Blocklist conversion..."
echo "Output directory: $OUTPUT_DIR"
echo ""

for url in "${!LISTS[@]}"; do
    convert_list "$url" "${LISTS[$url]}"
    echo ""
done

echo "Done. All lists saved to $OUTPUT_DIR/"
echo ""
echo "Domain counts:"
wc -l "$OUTPUT_DIR"/*.txt
