#!/usr/bin/env python3

import ipaddress
import re
import sys
from pathlib import Path

DOMAIN_PATTERN = re.compile(
    r"^(?=.{1,253}$)"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z]{2,63}$"
)


def normalize(line):
    line = line.strip().lower()

    if not line or line.startswith(("#", "!", ";")):
        return None

    if line.startswith("@@") or "*" in line:
        return None

    # Adblock format: ||example.com^
    if line.startswith("||"):
        match = re.fullmatch(r"\|\|([^/^$*|]+)\^", line)
        if not match:
            return None
        line = match.group(1)

    else:
        parts = line.split()

        # Hosts format: IP domain [domain ...]
        if len(parts) >= 2:
            try:
                ipaddress.ip_address(parts[0])
                line = parts[1]
            except ValueError:
                return None

        elif len(parts) == 1:
            line = parts[0]

        else:
            return None

    line = line.rstrip(".")

    if not DOMAIN_PATTERN.fullmatch(line):
        return None

    return line


def main():
    input_dir = Path(
        sys.argv[1] if len(sys.argv) > 1 else ".work/lists"
    )
    output_dir = Path(
        sys.argv[2] if len(sys.argv) > 2 else "lists"
    )

    if not input_dir.is_dir():
        raise SystemExit(
            f"Input directory not found: {input_dir}"
        )

    if input_dir.resolve() == output_dir.resolve():
        raise SystemExit(
            "Input and output directories must be different."
        )

    files = sorted(input_dir.glob("*.txt"))

    if not files:
        raise SystemExit("No TXT files found.")

    output_dir.mkdir(parents=True, exist_ok=True)

    expected_files = {source.name for source in files}

    # Remove obsolete TXT files from public output
    for old_file in output_dir.glob("*.txt"):
        if old_file.name not in expected_files:
            old_file.unlink()
            print(f"Removed obsolete file: {old_file.name}")

    total_domains = 0

    for source in files:
        domains = set()

        for line in source.read_text(
            encoding="utf-8",
            errors="ignore"
        ).splitlines():

            domain = normalize(line)

            if domain:
                domains.add(domain)

        if not domains:
            raise SystemExit(
                f"ERROR: No valid domains in {source.name}"
            )

        destination = output_dir / source.name

        content = "".join(
            f"0.0.0.0 {domain}\n"
            for domain in sorted(domains)
        )

        destination.write_text(
            content,
            encoding="utf-8"
        )

        count = len(domains)
        total_domains += count

        print(
            f"{source.name}: "
            f"{count:,} domains exported"
        )

    print(f"\nExport completed: {len(files)} files")
    print(f"Total entries: {total_domains:,}")
    print(f"Output directory: {output_dir}")


if __name__ == "__main__":
    main()
    
