#!/usr/bin/env python3
"""
E2E Test Runner for Hollywood Narrative Engine, Download Fallback, & Preflight Guard.
=====================================================================================
Discovers and executes tests across Tier 1, Tier 2, Tier 3, and Tier 4 suites.
Groups results by tier and outputs formatted summary statistics and execution metrics.

Usage:
    .venv/bin/python tests/e2e/run_all_e2e.py
    .venv/bin/python tests/e2e/run_all_e2e.py --tier 1
    .venv/bin/python tests/e2e/run_all_e2e.py --verbose
    .venv/bin/python tests/e2e/run_all_e2e.py --dry-run
"""

import sys
import os
import time
import argparse
import unittest
from pathlib import Path
from typing import Dict, List, Tuple, Any

# Ensure project root and files dir are in sys.path
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

# ANSI Color codes for formatted terminal output
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
BOLD = "\033[1m"
DIM = "\033[2m"
RESET = "\033[0m"


class TierResultTracker:
    """Tracks test metrics per tier."""

    def __init__(self, name: str, description: str, target_file: str):
        self.name: str = name
        self.description: str = description
        self.target_file: str = target_file
        self.total_tests: int = 0
        self.passed: int = 0
        self.failed: int = 0
        self.errors: int = 0
        self.skipped: int = 0
        self.duration_sec: float = 0.0
        self.exists: bool = False
        self.error_messages: List[str] = []

    @property
    def is_success(self) -> bool:
        return self.failed == 0 and self.errors == 0


def count_suite_tests(suite: unittest.TestSuite) -> int:
    """Recursively counts tests in a TestSuite."""
    count = 0
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            count += count_suite_tests(item)
        else:
            count += 1
    return count


def run_tier(
    tier_tracker: TierResultTracker,
    test_path: Path,
    verbosity: int = 1,
    failfast: bool = False
) -> bool:
    """Discovers and runs tests in a single tier file."""
    if not test_path.exists():
        tier_tracker.exists = False
        return True

    tier_tracker.exists = True
    loader = unittest.TestLoader()

    try:
        suite = loader.discover(
            start_dir=str(test_path.parent),
            pattern=test_path.name,
            top_level_dir=str(PROJECT_ROOT)
        )
    except Exception as e:
        tier_tracker.errors += 1
        tier_tracker.error_messages.append(f"Discovery error: {e}")
        return False

    tier_tracker.total_tests = count_suite_tests(suite)
    if tier_tracker.total_tests == 0:
        return True

    # Custom test result collector
    start_time = time.time()
    stream = sys.stdout if verbosity > 1 else open(os.devnull, "w")
    runner = unittest.TextTestRunner(
        stream=stream,
        verbosity=verbosity,
        failfast=failfast,
        resultclass=unittest.TextTestResult
    )

    result = runner.run(suite)
    tier_tracker.duration_sec = time.time() - start_time

    tier_tracker.failed = len(result.failures)
    tier_tracker.errors = len(result.errors)
    tier_tracker.skipped = len(result.skipped)
    tier_tracker.passed = result.testsRun - tier_tracker.failed - tier_tracker.errors - tier_tracker.skipped

    for failure in result.failures:
        tier_tracker.error_messages.append(f"FAIL: {failure[0]}\n{failure[1]}")
    for error in result.errors:
        tier_tracker.error_messages.append(f"ERROR: {error[0]}\n{error[1]}")

    return tier_tracker.is_success


def main() -> int:
    parser = argparse.ArgumentParser(description="E2E Test Runner across Tiers 1-4")
    parser.add_argument(
        "-t", "--tier",
        type=str,
        default="all",
        help="Tier to execute: '1', '2', '3', '4', 'harness', or 'all' (default: all)"
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Verbose output displaying individual test names"
    )
    parser.add_argument(
        "-f", "--failfast",
        action="store_true",
        help="Stop on first test failure or error"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Discover tests and display counts without executing"
    )
    args = parser.parse_args()

    verbosity = 2 if args.verbose else 1

    tiers_config: List[Tuple[str, str, str]] = [
        ("Tier 1", "Feature Coverage (≥135 tests)", "test_tier1_features.py"),
        ("Tier 2", "Boundary & Corner Cases (≥135 tests)", "test_tier2_boundaries.py"),
        ("Tier 3", "Cross-Feature Combinations (≥27 tests)", "test_tier3_combinations.py"),
        ("Tier 4", "Real-World Scenarios (≥14 tests)", "test_tier4_scenarios.py"),
        ("Tier 5", "StreamPulse Clipper (6GTAmes)", "test_tier5_stream_clipper.py"),
        ("Harness", "Harness Self-Verification", "harness.py"),
    ]

    # Filter tiers if specified
    if args.tier.lower() != "all":
        target_t = args.tier.lower()
        if target_t.isdigit():
            target_t = f"tier {target_t}"
        tiers_config = [t for t in tiers_config if t[0].lower() == target_t or target_t in t[0].lower()]
        if not tiers_config:
            print(f"{RED}Error: Unknown tier '{args.tier}'. Available: 1, 2, 3, 4, harness, all{RESET}")
            return 2

    print(f"\n{BOLD}{CYAN}======================================================================{RESET}")
    print(f"{BOLD}{CYAN}        E2E TEST RUNNER - HOLLYWOOD NARRATIVE & VIDEO PIPELINE        {RESET}")
    print(f"{BOLD}{CYAN}======================================================================{RESET}")
    print(f"Working Directory : {PROJECT_ROOT}")
    print(f"E2E Test Directory: {SCRIPT_DIR}")
    print(f"Target Selection  : {args.tier.upper()}")
    print(f"Mode              : {'DRY RUN' if args.dry_run else 'EXECUTE'}")
    print("----------------------------------------------------------------------\n")

    trackers: List[TierResultTracker] = []
    overall_start_time = time.time()
    total_failures_or_errors = 0

    for tier_name, desc, filename in tiers_config:
        test_file = SCRIPT_DIR / filename
        tracker = TierResultTracker(tier_name, desc, filename)
        trackers.append(tracker)

        if not test_file.exists():
            print(f"  {YELLOW}○{RESET} {BOLD}{tier_name:8s}{RESET}: {desc} -> {DIM}[File {filename} not yet created]{RESET}")
            continue

        if args.dry_run:
            loader = unittest.TestLoader()
            suite = loader.discover(
                start_dir=str(test_file.parent),
                pattern=test_file.name,
                top_level_dir=str(PROJECT_ROOT)
            )
            count = count_suite_tests(suite)
            tracker.total_tests = count
            tracker.exists = True
            print(f"  {CYAN}ℹ{RESET} {BOLD}{tier_name:8s}{RESET}: {desc} -> {BOLD}{count} tests discovered{RESET}")
            continue

        print(f"  {CYAN}▶{RESET} Running {BOLD}{tier_name}{RESET} ({desc})...", end="", flush=True)
        tier_start = time.time()
        success = run_tier(tracker, test_file, verbosity=verbosity, failfast=args.failfast)
        tier_elapsed = time.time() - tier_start

        if success:
            status_symbol = f"{GREEN}✓ PASS{RESET}"
        else:
            status_symbol = f"{RED}✗ FAIL{RESET}"
            total_failures_or_errors += (tracker.failed + tracker.errors)

        print(f"\r  {status_symbol} {BOLD}{tier_name:8s}{RESET}: {tracker.passed}/{tracker.total_tests} passed "
              f"({tracker.failed} fail, {tracker.errors} err, {tracker.skipped} skip) in {tier_elapsed:.3f}s")

    overall_duration = time.time() - overall_start_time

    # Output detailed failure traces if any
    all_errors = [msg for t in trackers for msg in t.error_messages]
    if all_errors and not args.dry_run:
        print(f"\n{BOLD}{RED}======================================================================{RESET}")
        print(f"{BOLD}{RED}                         FAILURE & ERROR LOG                          {RESET}")
        print(f"{BOLD}{RED}======================================================================{RESET}")
        for err in all_errors:
            print(err)
            print("-" * 70)

    # Output summary statistics table
    print(f"\n{BOLD}======================================================================{RESET}")
    print(f"{BOLD}                    E2E TEST EXECUTION SUMMARY                        {RESET}")
    print(f"{BOLD}======================================================================{RESET}")
    print(f"{'Tier / Suite':<12} {'Description':<32} {'Total':<7} {'Pass':<7} {'Fail':<7} {'Err':<7} {'Time':<8}")
    print("-" * 86)

    grand_total = sum(t.total_tests for t in trackers)
    grand_passed = sum(t.passed for t in trackers)
    grand_failed = sum(t.failed for t in trackers)
    grand_errors = sum(t.errors for t in trackers)
    grand_skipped = sum(t.skipped for t in trackers)

    for t in trackers:
        if not t.exists:
            status_str = f"{DIM}PENDING{RESET}"
            print(f"{t.name:<12} {t.description[:30]:<32} {'--':<7} {'--':<7} {'--':<7} {'--':<7} {status_str}")
        else:
            print(f"{t.name:<12} {t.description[:30]:<32} {t.total_tests:<7} {t.passed:<7} {t.failed:<7} {t.errors:<7} {t.duration_sec:.2f}s")

    print("-" * 86)
    print(f"{BOLD}{'GRAND TOTAL':<12} {'':<32} {grand_total:<7} {grand_passed:<7} {grand_failed:<7} {grand_errors:<7} {overall_duration:.2f}s{RESET}")
    print(f"{BOLD}======================================================================{RESET}")

    if args.dry_run:
        print(f"{CYAN}Dry run complete: {grand_total} total tests discovered.{RESET}\n")
        return 0

    if total_failures_or_errors == 0:
        print(f"\n{BOLD}{GREEN}🎉 E2E TEST RUN SUCCESSFUL: All executed tests passed with 0 failures!{RESET}\n")
        return 0
    else:
        print(f"\n{BOLD}{RED}🚨 E2E TEST RUN FAILED: {total_failures_or_errors} failure(s)/error(s) detected.{RESET}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
