#!/usr/bin/env python3
"""DNS validation for domain lists using the system resolver."""

import argparse
import concurrent.futures
import json
import re
import socket
import sys
import time
from pathlib import Path


DOMAIN_PATTERN = re.compile(
    r"^(?=.{1,253}$)"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z]{2,63}$"
)


def read_domains(path):
    """Read and validate plain domain names."""
    path = Path(path)

    if not path.exists():
        return set()

    domains = set()

    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            domain = line.strip().lower().rstrip(".")

            if not domain or "*" in domain:
                continue

            if DOMAIN_PATTERN.fullmatch(domain):
                domains.add(domain)

    return domains


def atomic_write(path, content):
    """Write a file safely using a temporary file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def write_domains(path, domains):
    content = "".join(
        f"{domain}\n" for domain in sorted(domains)
    )
    atomic_write(path, content)


def check_domain(domain):
    """Check whether a domain resolves through the system DNS resolver."""

    for attempt in range(3):
        try:
            socket.getaddrinfo(domain, None)
            return domain, True

        except socket.gaierror as error:
            if error.errno == getattr(socket, "EAI_AGAIN", None):
                if attempt < 2:
                    time.sleep(1)
                    continue

            return domain, False

        except Exception:
            return domain, False

    return domain, False


def validate_domains(domains, max_workers):
    total = len(domains)

    if not total:
        return {}

    max_workers = max(1, min(max_workers, 100))

    completed = 0
    results = {}

    report_every = max(total // 20, 100)
    next_report = report_every
    start = time.time()

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=max_workers
    ) as executor:

        future_to_domain = {
            executor.submit(check_domain, domain): domain
            for domain in domains
        }

        for future in concurrent.futures.as_completed(future_to_domain):
            domain, active = future.result()
            results[domain] = active
            completed += 1

            if completed >= next_report:
                elapsed = time.time() - start
                qps = completed / elapsed if elapsed else 0

                sys.stderr.write(
                    f"  ... {completed}/{total} "
                    f"({completed / total * 100:.1f}%) "
                    f"@ {qps:.0f} qps\n"
                )

                next_report += report_every

    return results


def write_stats(base_path, total, active_count, inactive_count, duration):
    stats = {
        "total_raw": total,
        "active": active_count,
        "inactive": inactive_count,
        "duration_seconds": round(duration, 1),
    }

    stats_path = Path(base_path).with_suffix(".json")

    atomic_write(
        stats_path,
        json.dumps(stats, indent=2) + "\n"
    )


def run_full(source, output_active, output_inactive, max_workers):
    print(f"Reading domains from {source}...")

    raw = read_domains(source)

    if not raw:
        raise SystemExit(
            f"ERROR: No valid domains found in {source}"
        )

    print(
        f"Validating {len(raw)} domains "
        f"with max_workers={max_workers}..."
    )

    start = time.time()
    results = validate_domains(list(raw), max_workers)
    duration = time.time() - start

    active = {
        domain for domain, ok in results.items() if ok
    }

    inactive = {
        domain for domain, ok in results.items() if not ok
    }

    print(
        f"  Active: {len(active)}, "
        f"Inactive: {len(inactive)} "
        f"({duration:.1f}s)"
    )

    write_domains(output_active, active)
    write_domains(output_inactive, inactive)

    write_stats(
        output_active,
        len(raw),
        len(active),
        len(inactive),
        duration,
    )


def run_incremental(
    source,
    active_path,
    inactive_path,
    letter,
    max_workers,
):
    print(f"Reading source {source}...")

    raw = read_domains(source)

    if not raw:
        raise SystemExit(
            f"ERROR: No valid domains found in {source}"
        )

    active = read_domains(active_path)
    inactive = read_domains(inactive_path)

    # Remove domains no longer present in the source.
    active &= raw
    inactive &= raw

    new_domains = raw - active - inactive

    letter = letter.lower()

    def matches_letter(domain):
        if letter == "0":
            return domain[0].isdigit()

        return domain.startswith(letter)

    review_active = {
        domain for domain in active
        if matches_letter(domain)
    }

    review_inactive = {
        domain for domain in inactive
        if matches_letter(domain)
    }

    review = review_active | review_inactive
    to_validate = list(new_domains | review)

    print(
        f"New: {len(new_domains)}, "
        f"Review ({letter}): {len(review)} "
        f"(active={len(review_active)}, "
        f"inactive={len(review_inactive)})"
    )

    print(
        f"Total to validate: {len(to_validate)} "
        f"with max_workers={max_workers}..."
    )

    if not to_validate:
        print("Nothing to validate.")

        write_domains(active_path, active)
        write_domains(inactive_path, inactive)

        write_stats(
            active_path,
            len(raw),
            len(active),
            len(inactive),
            0.0,
        )
        return

    start = time.time()
    results = validate_domains(to_validate, max_workers)
    duration = time.time() - start

    for domain, ok in results.items():
        if ok:
            active.add(domain)
            inactive.discard(domain)
        else:
            inactive.add(domain)
            active.discard(domain)

    print(
        f"  Active: {len(active)}, "
        f"Inactive: {len(inactive)} "
        f"({duration:.1f}s)"
    )

    write_domains(active_path, active)
    write_domains(inactive_path, inactive)

    write_stats(
        active_path,
        len(raw),
        len(active),
        len(inactive),
        duration,
    )


def positive_int(value):
    number = int(value)

    if number < 1:
        raise argparse.ArgumentTypeError(
            "Value must be greater than zero."
        )

    return number


def main():
    parser = argparse.ArgumentParser(
        description="DNS validation for domain lists"
    )

    parser.add_argument(
        "--mode",
        choices=["full", "incremental"],
        required=True,
    )

    parser.add_argument(
        "--source",
        required=True,
        help="Input plain-domain list",
    )

    parser.add_argument(
        "--output-active",
        help="Output active list (full mode)",
    )

    parser.add_argument(
        "--output-inactive",
        help="Output inactive list (full mode)",
    )

    parser.add_argument(
        "--active",
        help="Existing active list (incremental mode)",
    )

    parser.add_argument(
        "--inactive",
        help="Existing inactive list (incremental mode)",
    )

    parser.add_argument(
        "--letter",
        help="Letter to review (incremental mode)",
    )

    parser.add_argument(
        "--max-workers",
        type=positive_int,
        default=40,
    )

    args = parser.parse_args()

    if args.mode == "full":
        if not args.output_active or not args.output_inactive:
            parser.error(
                "--output-active and --output-inactive "
                "are required for full mode"
            )

        run_full(
            args.source,
            args.output_active,
            args.output_inactive,
            args.max_workers,
        )

    else:
        if not args.active or not args.inactive or not args.letter:
            parser.error(
                "--active, --inactive, and --letter "
                "are required for incremental mode"
            )

        run_incremental(
            args.source,
            args.active,
            args.inactive,
            args.letter,
            args.max_workers,
        )


if __name__ == "__main__":
    main()
