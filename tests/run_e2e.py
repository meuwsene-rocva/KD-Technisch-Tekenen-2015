#!/usr/bin/env python3
"""Canonical single-command opaque-box E2E test runner for MBO Technisch Tekenen (KD 2015).

Pure Python 3.12 stdlib + playwright.sync_api (zero pytest dependency).

Exit codes:
  0 — total_executed > 0 AND 100% PASS (failed == 0 and errors == 0)
  1 — one or more tests FAILED or ERRORED
  2 — CLI usage error, pre-flight missing files/docs_dir, or 0 tests discovered
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any

# Ensure repo root is importable when invoked as `python3 tests/run_e2e.py`
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from playwright.sync_api import sync_playwright

from tests import (
    self_test,
    test_tier1_features,
    test_tier2_boundaries,
    test_tier3_combinations,
    test_tier4_workloads,
)
from tests.harness import (
    CANONICAL_FILES,
    DEFAULT_DOCS_DIR,
    DualServerPair,
    RunContext,
    TestResult,
    TestSpec,
    launch_chromium,
)

TIER_MODULES: dict[int, Any] = {
    1: test_tier1_features,
    2: test_tier2_boundaries,
    3: test_tier3_combinations,
    4: test_tier4_workloads,
}

TIER_LABELS: dict[int, str] = {
    0: "Self-Test (Harness Positive + 9 Negative Defect Proofs)",
    1: "Tier 1 — Feature Coverage",
    2: "Tier 2 — Boundaries, Norm Traps, Layout & Resilience",
    3: "Tier 3 — Cross-Feature Pairwise Combinations",
    4: "Tier 4 — Real-World MBO Student & Teacher Workloads",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run_e2e.py",
        description="Opaque-box Python Playwright E2E runner for MBO Technisch Tekenen (KD 2015).",
    )
    parser.add_argument(
        "--tier",
        choices=("1", "2", "3", "4", "all"),
        default="all",
        help="Tier(s) to execute in production mode (or with --self-test --full-tiers). Default: all",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run synthetic positive & 9 negative defect proofs in an ephemeral temp directory.",
    )
    parser.add_argument(
        "--full-tiers",
        action="store_true",
        help="With --self-test: also execute all selected Tier 1-4 tests against the ephemeral 7-file contract fixture repo.",
    )
    parser.add_argument(
        "--file",
        action="append",
        dest="files",
        default=[],
        help="Filter tests to a specific HTML filename (repeatable, e.g. --file index.html).",
    )
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=DEFAULT_DOCS_DIR,
        help=f"Directory containing published HTML deliverables (default: {DEFAULT_DOCS_DIR}).",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=None,
        help="Optional live base URL (e.g. GitHub Pages) instead of local app_server.",
    )
    parser.add_argument(
        "--screenshots-dir",
        type=Path,
        default=None,
        help="Optional directory to save PNG visual audit screenshots (never inside .agents/ or docs/).",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop remaining tests immediately after first FAIL or ERROR.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print full tracebacks and per-test diagnostic details.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Optional path to write machine-readable JSON test report.",
    )
    return parser.parse_args(argv)


def _selected_tiers(tier_arg: str) -> list[int]:
    if tier_arg == "all":
        return [1, 2, 3, 4]
    return [int(tier_arg)]


def _filter_specs(
    specs: list[TestSpec],
    requested_files: list[str],
    known_files: set[str],
) -> list[TestSpec]:
    if not requested_files:
        return specs
    req_set = set(requested_files)
    any_known = bool(req_set & known_files)
    filtered: list[TestSpec] = []
    for sp in specs:
        if sp.target_file is not None:
            if sp.target_file in req_set:
                filtered.append(sp)
        elif any_known:
            filtered.append(sp)
    return filtered


def _execute_specs(
    specs: list[TestSpec],
    ctx: RunContext,
    *,
    fail_fast: bool,
    verbose: bool,
) -> list[TestResult]:
    results: list[TestResult] = []
    current_tier: int | None = None

    for sp in specs:
        if sp.tier != current_tier:
            current_tier = sp.tier
            title = TIER_LABELS.get(current_tier, f"Tier {current_tier}")
            print(f"\n=== {title} ===")
            print(f"{'TIER':<5} | {'STATUS':<6} | {'TIME':>6} | {'FILE':<44} | {'TEST ID':<10} | NAME")
            print("-" * 128)

        t0 = time.perf_counter()
        status: str = "PASS"
        message = ""
        tb_str = ""
        try:
            sp.fn(ctx)
        except AssertionError as exc:
            status = "FAIL"
            message = str(exc).strip() or "AssertionError"
            tb_str = traceback.format_exc()
        except Exception as exc:
            status = "ERROR"
            message = f"{type(exc).__name__}: {exc}"
            tb_str = traceback.format_exc()
        elapsed = time.perf_counter() - t0

        res = TestResult(
            tier=sp.tier,
            test_id=sp.test_id,
            name=sp.name,
            target_file=sp.target_file,
            status=status,  # type: ignore[arg-type]
            duration_s=elapsed,
            message=message,
            traceback_str=tb_str,
        )
        results.append(res)

        file_col = (sp.target_file or "(multi-file)")[:44]
        tier_col = "ST" if sp.tier == 0 else f"T{sp.tier}"
        print(
            f"{tier_col:<5} | {status:<6} | {elapsed:5.2f}s | {file_col:<44} | {sp.test_id:<10} | {sp.name}",
            flush=True,
        )
        if status != "PASS" and verbose:
            first_line = message.splitlines()[0] if message else ""
            print(f"      -> {first_line}", flush=True)

        if fail_fast and status != "PASS":
            print("\n[--fail-fast] Aborting remaining tests after failure.", flush=True)
            break

    return results


def _print_summary(results: list[TestResult], total_duration: float, verbose: bool) -> None:
    failures = [r for r in results if r.status != "PASS"]
    if failures:
        print("\n=== FAILURE / ERROR DETAILS ===")
        for r in failures:
            print(f"\n[{r.status}] {r.test_id} ({r.target_file or 'multi-file'}) — {r.name}")
            print(r.message)
            if verbose and r.traceback_str:
                print(r.traceback_str)

    print("\n=== GRAND SUMMARY ===")
    print(f"{'TIER':<8} | {'PASS':>5} | {'FAIL':>5} | {'ERROR':>5} | {'TOTAL':>5} | {'TIME':>8}")
    print("-" * 52)
    tiers_seen = sorted({r.tier for r in results})
    for t in tiers_seen:
        tr = [r for r in results if r.tier == t]
        p = sum(1 for r in tr if r.status == "PASS")
        f = sum(1 for r in tr if r.status == "FAIL")
        e = sum(1 for r in tr if r.status == "ERROR")
        d = sum(r.duration_s for r in tr)
        lbl = "SelfTest" if t == 0 else f"Tier {t}"
        print(f"{lbl:<8} | {p:>5} | {f:>5} | {e:>5} | {len(tr):>5} | {d:7.2f}s")

    total = len(results)
    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    errors = sum(1 for r in results if r.status == "ERROR")
    pct = (100.0 * passed / total) if total else 0.0
    print("-" * 52)
    print(
        f"TOTAL: {passed}/{total} PASSED ({pct:.1f}%) | FAIL={failed} | ERROR={errors} in {total_duration:.2f}s"
    )


def _write_json_report(path: Path, results: list[TestResult], total_duration: float, mode: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "mode": mode,
        "total": len(results),
        "passed": sum(1 for r in results if r.status == "PASS"),
        "failed": sum(1 for r in results if r.status == "FAIL"),
        "errors": sum(1 for r in results if r.status == "ERROR"),
        "duration_s": round(total_duration, 3),
        "results": [
            {
                "tier": r.tier,
                "test_id": r.test_id,
                "name": r.name,
                "target_file": r.target_file,
                "status": r.status,
                "duration_s": round(r.duration_s, 3),
                "message": r.message,
            }
            for r in results
        ],
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    start_all = time.perf_counter()

    if args.full_tiers and not args.self_test:
        print("ERROR: --full-tiers requires --self-test", file=sys.stderr)
        return 2

    # --- Production pre-flight guard (NEVER silent skip!) ---
    if not args.self_test and not args.base_url:
        docs_dir: Path = args.docs_dir.resolve()
        if not docs_dir.is_dir():
            print(f"PRE-FLIGHT FAIL: docs directory does not exist: {docs_dir}", file=sys.stderr)
            return 2
        required_files = args.files if args.files else list(CANONICAL_FILES)
        missing = [docs_dir / fname for fname in required_files if not (docs_dir / fname).is_file()]
        if missing:
            print("PRE-FLIGHT FAIL: Missing required deliverable files:", file=sys.stderr)
            for m in missing:
                print(f"  - {m}", file=sys.stderr)
            return 2

    results: list[TestResult] = []
    mode_label = "self-test-full" if (args.self_test and args.full_tiers) else ("self-test" if args.self_test else "production")

    with sync_playwright() as pw:
        browser = launch_chromium(pw)
        try:
            if args.self_test:
                with tempfile.TemporaryDirectory(prefix="kd_e2e_selftest_") as tmp_str:
                    tmp_root = Path(tmp_str)
                    mini_docs = self_test.write_mini_contract_repo(tmp_root)
                    self_test.write_core_selftest_fixtures(mini_docs)

                    with DualServerPair(mini_docs) as (app_srv, host_srv):
                        target_files = args.files if args.files else list(CANONICAL_FILES)
                        ctx = RunContext(
                            docs_dir=mini_docs,
                            repo_root=tmp_root,
                            app_server=app_srv,
                            host_server=host_srv,
                            browser=browser,
                            target_files=target_files,
                            screenshots_dir=args.screenshots_dir,
                            verbose=args.verbose,
                            is_self_test=True,
                        )
                        all_specs: list[TestSpec] = list(self_test.get_tests(ctx))
                        if args.full_tiers:
                            for t_num in _selected_tiers(args.tier):
                                all_specs.extend(TIER_MODULES[t_num].get_tests(ctx))

                        known_files = {p.name for p in mini_docs.glob("*.html")}
                        specs = _filter_specs(all_specs, args.files, known_files)
                        if not specs:
                            print(
                                f"ERROR: 0 tests discovered in --self-test mode (filter --file={args.files})",
                                file=sys.stderr,
                            )
                            return 2

                        results = _execute_specs(
                            specs, ctx, fail_fast=args.fail_fast, verbose=args.verbose
                        )
            else:
                docs_dir = args.docs_dir.resolve()
                serve_dir = docs_dir if docs_dir.is_dir() else _REPO_ROOT
                with DualServerPair(serve_dir) as (app_srv, host_srv):
                    target_files = args.files if args.files else list(CANONICAL_FILES)
                    ctx = RunContext(
                        docs_dir=docs_dir,
                        repo_root=docs_dir.parent,
                        app_server=None if args.base_url else app_srv,
                        host_server=host_srv,
                        browser=browser,
                        target_files=target_files,
                        base_url=args.base_url,
                        screenshots_dir=args.screenshots_dir,
                        verbose=args.verbose,
                        is_self_test=False,
                    )
                    all_specs = []
                    for t_num in _selected_tiers(args.tier):
                        all_specs.extend(TIER_MODULES[t_num].get_tests(ctx))

                    known_files = set(CANONICAL_FILES) | {
                        p.name for p in (docs_dir.glob("*.html") if docs_dir.is_dir() else [])
                    }
                    specs = _filter_specs(all_specs, args.files, known_files)
                    if not specs:
                        print(
                            f"ERROR: 0 tests discovered (check --tier={args.tier} --file={args.files})",
                            file=sys.stderr,
                        )
                        return 2

                    results = _execute_specs(
                        specs, ctx, fail_fast=args.fail_fast, verbose=args.verbose
                    )
        finally:
            browser.close()

    total_duration = time.perf_counter() - start_all
    _print_summary(results, total_duration, args.verbose)
    if args.json_out is not None:
        _write_json_report(args.json_out, results, total_duration, mode_label)

    total = len(results)
    failed = sum(1 for r in results if r.status == "FAIL")
    errors = sum(1 for r in results if r.status == "ERROR")
    if total == 0:
        return 2
    return 0 if (failed == 0 and errors == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
