#!/usr/bin/env python3
"""Unified CLI runner for the AI Creative Competition Playwright E2E Suite (Tiers 1-4).

Exit codes:
  0 — All executed tests passed (or --list / --self-check succeeded).
  1 — One or more test failures, errors, unexpected skips, or --self-check failure.
  2 — CLI argument error, missing --auto-serve build artifacts, or unreachable --base-url.
"""

from __future__ import annotations

import argparse
import fnmatch
import importlib
import io
import json
import os
import re
import signal
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure `shared-workbench/` is importable so `e2e.*` always resolves to a single module tree.
_E2E_DIR = Path(__file__).resolve().parent
_WORKBENCH_DIR = _E2E_DIR.parent
if str(_WORKBENCH_DIR) not in sys.path:
    sys.path.insert(0, str(_WORKBENCH_DIR))

from e2e import TIER_LABELS, TIER_MIN_COUNTS, TIER_MODULES, __version__  # noqa: E402
from e2e.helpers import (  # noqa: E402
    BrowserManager,
    PreviewServerManager,
    ServerSetupError,
    check_url_reachable,
    configure,
    get_config,
)

TEST_ID_DOC_RE = re.compile(r"^([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\b")
TEST_ID_METHOD_RE = re.compile(r"^test_([A-Z][A-Z0-9]*_[A-Z0-9]+(?:_[A-Z0-9]+)?)_")


def extract_test_id(test: unittest.TestCase) -> str:
    """Extract canonical test ID (e.g. HUB-T1-01, SKILL-T2-07, T4-S5) from doc or method name."""
    doc = (test.shortDescription() or "").strip()
    m = TEST_ID_DOC_RE.match(doc)
    if m:
        return m.group(1)
    method_name = getattr(test, "_testMethodName", "")
    m2 = TEST_ID_METHOD_RE.match(method_name)
    if m2:
        return m2.group(1).replace("_", "-")
    return method_name or test.id()


def flatten_suite(suite: unittest.TestSuite) -> list[unittest.TestCase]:
    """Recursively flatten a unittest TestSuite preserving deterministic discovery order."""
    items: list[unittest.TestCase] = []
    for entry in suite:
        if isinstance(entry, unittest.TestSuite):
            items.extend(flatten_suite(entry))
        else:
            items.append(entry)
    return items


def discover_tests(
    tier: str,
    pattern: str | None = None,
) -> tuple[list[tuple[str, unittest.TestCase]], dict[str, int]]:
    """Discover tests for the selected tier(s) and apply optional case-insensitive glob pattern."""
    selected_tiers = ["1", "2", "3", "4"] if tier == "all" else [tier]
    loader = unittest.TestLoader()
    discovered: list[tuple[str, unittest.TestCase]] = []
    per_tier_counts: dict[str, int] = {t: 0 for t in selected_tiers}
    pat_lower = pattern.lower() if pattern else None

    for t in selected_tiers:
        mod_name = TIER_MODULES[t]
        mod = importlib.import_module(mod_name)
        suite = loader.loadTestsFromModule(mod)
        for test in flatten_suite(suite):
            tid = extract_test_id(test)
            full_id = test.id()
            method_name = getattr(test, "_testMethodName", "")
            if pat_lower is not None:
                if not (
                    fnmatch.fnmatch(tid.lower(), pat_lower)
                    or fnmatch.fnmatch(full_id.lower(), pat_lower)
                    or fnmatch.fnmatch(method_name.lower(), pat_lower)
                ):
                    continue
            discovered.append((t, test))
            per_tier_counts[t] += 1

    return discovered, per_tier_counts


# ---------------------------------------------------------------------------
# Structured Result Tracking & Reporting
# ---------------------------------------------------------------------------


class StructuredTestResult(unittest.TextTestResult):
    """TextTestResult collecting per-test outcomes, timings, and tier attribution."""

    def __init__(self, stream: Any, descriptions: bool, verbosity: int) -> None:
        super().__init__(stream, descriptions, verbosity)
        self.tier_map: dict[str, str] = {}
        self.records: list[dict[str, Any]] = []
        self._start_times: dict[str, float] = {}

    def startTest(self, test: unittest.TestCase) -> None:  # noqa: N802
        self._start_times[test.id()] = time.monotonic()
        super().startTest(test)

    def _record(self, test: unittest.TestCase, status: str, detail: str = "") -> None:
        started = self._start_times.get(test.id(), time.monotonic())
        duration_s = round(time.monotonic() - started, 3)
        full_id = test.id()
        self.records.append(
            {
                "tier": self.tier_map.get(full_id, "?"),
                "test_id": extract_test_id(test),
                "full_id": full_id,
                "description": (test.shortDescription() or "").strip(),
                "status": status,
                "duration_s": duration_s,
                "detail": detail,
            }
        )

    def addSuccess(self, test: unittest.TestCase) -> None:  # noqa: N802
        super().addSuccess(test)
        self._record(test, "passed")

    def addFailure(self, test: unittest.TestCase, err: Any) -> None:  # noqa: N802
        super().addFailure(test, err)
        self._record(test, "failed", self._exc_info_to_string(err, test))

    def addError(self, test: unittest.TestCase, err: Any) -> None:  # noqa: N802
        super().addError(test, err)
        self._record(test, "error", self._exc_info_to_string(err, test))

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:  # noqa: N802
        super().addSkip(test, reason)
        self._record(test, "skipped", str(reason))


def build_report_payload(
    *,
    base_url: str,
    tier: str,
    duration_s: float,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble deterministic JSON-serializable execution report."""
    summary = {
        "total": len(records),
        "passed": sum(1 for r in records if r["status"] == "passed"),
        "failed": sum(1 for r in records if r["status"] == "failed"),
        "errors": sum(1 for r in records if r["status"] == "error"),
        "skipped": sum(1 for r in records if r["status"] == "skipped"),
    }
    per_tier: dict[str, dict[str, int]] = {}
    for r in records:
        t = r["tier"]
        bucket = per_tier.setdefault(t, {"total": 0, "passed": 0, "failed": 0, "errors": 0, "skipped": 0})
        bucket["total"] += 1
        if r["status"] == "passed":
            bucket["passed"] += 1
        elif r["status"] == "failed":
            bucket["failed"] += 1
        elif r["status"] == "error":
            bucket["errors"] += 1
        elif r["status"] == "skipped":
            bucket["skipped"] += 1

    return {
        "suite_version": __version__,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_url": base_url,
        "tier": tier,
        "duration_s": round(duration_s, 3),
        "summary": summary,
        "per_tier": per_tier,
        "tests": records,
    }


def render_markdown_report(payload: dict[str, Any]) -> str:
    """Format a concise Markdown E2E execution report with per-tier counts and failure details."""
    s = payload["summary"]
    lines = [
        "# E2E Test Execution Report",
        "",
        f"- **Timestamp**: `{payload['timestamp']}`",
        f"- **Base URL**: `{payload['base_url']}`",
        f"- **Tier Selection**: `{payload['tier']}`",
        f"- **Duration**: `{payload['duration_s']:.2f}s`",
        f"- **Overall**: **{s['passed']} / {s['total']} passed** "
        f"(failed: `{s['failed']}`, errors: `{s['errors']}`, skipped: `{s['skipped']}`)",
        "",
        "## Per-Tier Summary",
        "",
        "| Tier | Description | Total | Passed | Failed | Errors | Skipped |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for t in sorted(payload["per_tier"]):
        b = payload["per_tier"][t]
        desc = TIER_LABELS.get(t, f"Tier {t}")
        lines.append(
            f"| Tier {t} | {desc} | {b['total']} | {b['passed']} | {b['failed']} | {b['errors']} | {b['skipped']} |"
        )

    failures = [r for r in payload["tests"] if r["status"] != "passed"]
    if failures:
        lines.extend(["", "## Failures & Diagnostics", ""])
        for rec in failures:
            lines.append(f"### `{rec['test_id']}` ({rec['status'].upper()}) — `{rec['full_id']}`")
            if rec["description"]:
                lines.append(f"- {rec['description']}")
            lines.append("```text")
            lines.append((rec["detail"] or "").strip())
            lines.append("```")
            lines.append("")
    else:
        lines.extend(["", "All executed tests passed cleanly.", ""])
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI Argument Parser & Commands
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI ArgumentParser."""
    parser = argparse.ArgumentParser(
        prog="run_e2e.py",
        description="Opaque-box Playwright E2E runner for the AI Creative Competition frontend MPA (Tiers 1-4).",
    )
    target_group = parser.add_mutually_exclusive_group()
    target_group.add_argument(
        "--base-url",
        dest="base_url",
        default=None,
        help="Base URL of an already-running frontend server (env fallback: E2E_BASE_URL).",
    )
    target_group.add_argument(
        "--auto-serve",
        dest="auto_serve",
        action="store_true",
        help="Automatically launch & tear down `npm run preview` on a free ephemeral loopback port.",
    )
    parser.add_argument(
        "--tier",
        choices=("1", "2", "3", "4", "all"),
        default="all",
        help="Tier to list or execute (default: all).",
    )
    parser.add_argument(
        "--screenshots-dir",
        dest="screenshots_dir",
        default=None,
        help="Directory to persist Tier 4 S5 PNG screenshots (env fallback: E2E_SCREENSHOTS_DIR).",
    )
    parser.add_argument(
        "--list",
        dest="list_only",
        action="store_true",
        help="List discovered tests and counts per tier without launching Chromium or a server.",
    )
    parser.add_argument(
        "--self-check",
        dest="self_check",
        action="store_true",
        help="Validate imports, tier counts, unique test IDs, headless Chromium + Pillow PNG, and CLI parser.",
    )
    parser.add_argument(
        "--json-report",
        dest="json_report",
        default=None,
        help="Optional output path for structured JSON execution report.",
    )
    parser.add_argument(
        "--md-report",
        dest="md_report",
        default=None,
        help="Optional output path for Markdown execution report.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Increase unittest verbosity to level 2.",
    )
    parser.add_argument(
        "--pattern",
        default=None,
        help="Optional case-insensitive glob filter on test ID or full unittest name (e.g. '*SKILL_T2_01*').",
    )
    return parser


def cmd_list(args: argparse.Namespace) -> int:
    """Execute `--list`: print deterministic test listing and per-tier totals."""
    discovered, counts = discover_tests(args.tier, args.pattern)
    for tier_num, test in discovered:
        tid = extract_test_id(test)
        short_doc = (test.shortDescription() or "").strip()
        print(f"T{tier_num} | {tid:<12} | {test.id()} | {short_doc}")

    print("-" * 78)
    for tier_num, cnt in counts.items():
        print(f"Tier {tier_num} ({TIER_LABELS[tier_num]}): {cnt} tests")
    print(f"TOTAL: {len(discovered)} tests")
    return 0


def cmd_self_check() -> int:
    """Execute `--self-check`: verify runtime deps, tier gates, unique IDs, Chromium + Pillow, and CLI."""
    failures: list[str] = []

    # 1. Python & dependency imports
    if sys.version_info < (3, 10):
        failures.append(f"Python >= 3.10 required, got {sys.version}")
    else:
        print(f"[OK] Python {sys.version.split()[0]}")

    try:
        from PIL import Image  # noqa: F401
        from playwright.sync_api import sync_playwright  # noqa: F401
        print("[OK] Imported playwright.sync_api and PIL.Image")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"Dependency import failed: {exc}")

    # 2. Tier discovery, minimum counts, and zero duplicate IDs
    try:
        discovered, counts = discover_tests("all", None)
        seen_ids: dict[str, str] = {}
        dups: list[str] = []
        for t, test in discovered:
            tid = extract_test_id(test)
            if tid in seen_ids:
                dups.append(f"{tid} ({seen_ids[tid]} vs {test.id()})")
            else:
                seen_ids[tid] = test.id()

        for t, min_cnt in TIER_MIN_COUNTS.items():
            actual = counts.get(t, 0)
            if actual < min_cnt:
                failures.append(f"Tier {t} count {actual} < minimum gate {min_cnt}")
            else:
                print(f"[OK] Tier {t} discovered {actual} tests (gate >= {min_cnt})")

        if dups:
            failures.append(f"Duplicate canonical test IDs found: {dups}")
        else:
            print(f"[OK] Total {len(discovered)} unique test IDs across Tiers 1-4")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"Test discovery failed: {exc}")

    # 3. Headless Chromium launch + inline data:text/html render + Pillow PNG validation
    try:
        from PIL import Image, ImageStat

        browser = BrowserManager.get_browser()
        ctx = browser.new_context(viewport={"width": 320, "height": 200})
        try:
            page = ctx.new_page()
            html_doc = (
                "data:text/html;charset=utf-8,"
                "<!doctype html><html><body style='margin:0;background:%23f6f7f9;color:%2311161d;"
                "font-family:sans-serif;padding:20px'><h1 style='margin:0'>E2E Self-Check</h1>"
                "<p>Chromium + Pillow OK</p></body></html>"
            )
            page.goto(html_doc, wait_until="load")
            title_txt = page.locator("h1").inner_text().strip()
            if title_txt != "E2E Self-Check":
                failures.append(f"Chromium DOM mismatch: expected 'E2E Self-Check', got {title_txt!r}")
            png_bytes = page.screenshot(full_page=False)
            with Image.open(io.BytesIO(png_bytes)) as img:
                img.load()
                if img.format != "PNG" or img.size != (320, 200):
                    failures.append(f"Unexpected self-check PNG format/size: {img.format} {img.size}")
                stddev = max(ImageStat.Stat(img.convert("RGB")).stddev)
                if stddev < 4.0:
                    failures.append(f"Self-check PNG appears blank (stddev={stddev:.2f})")
            print(f"[OK] Headless Chromium rendered & Pillow verified PNG ({len(png_bytes)} bytes, 320x200)")
        finally:
            ctx.close()
            BrowserManager.close()
    except Exception as exc:  # noqa: BLE001
        BrowserManager.close()
        failures.append(f"Headless Chromium / Pillow self-check failed: {exc}")

    # 4. CLI parser round-trip
    try:
        parser = build_parser()
        ns = parser.parse_args(["--auto-serve", "--tier", "2", "--pattern", "*SKILL*", "-v"])
        assert ns.auto_serve is True and ns.tier == "2" and ns.pattern == "*SKILL*" and ns.verbose is True
        ns2 = parser.parse_args(["--base-url", "http://127.0.0.1:4173", "--tier", "all"])
        assert ns2.base_url == "http://127.0.0.1:4173" and ns2.auto_serve is False
        print("[OK] CLI parser round-trip verified")
    except Exception as exc:  # noqa: BLE001
        failures.append(f"CLI parser round-trip failed: {exc}")

    if failures:
        print("\nSELF-CHECK FAILED:", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print("\nSELF-CHECK PASSED.")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Execute selected E2E tests against --base-url or --auto-serve."""
    effective_base_url = args.base_url or (None if args.auto_serve else os.environ.get("E2E_BASE_URL"))
    if not args.auto_serve and not effective_base_url:
        print(
            "Error: Provide --base-url <URL> (or set E2E_BASE_URL) or pass --auto-serve.",
            file=sys.stderr,
        )
        return 2

    discovered, counts = discover_tests(args.tier, args.pattern)
    if not discovered:
        print(
            f"Error: Zero tests matched tier={args.tier!r} pattern={args.pattern!r}.",
            file=sys.stderr,
        )
        return 1

    screenshots_dir = args.screenshots_dir or os.environ.get("E2E_SCREENSHOTS_DIR")
    if screenshots_dir:
        Path(screenshots_dir).mkdir(parents=True, exist_ok=True)

    server: PreviewServerManager | None = None
    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)

    def _handle_signal(signum: int, _frame: Any) -> None:
        BrowserManager.close()
        if server is not None:
            server.stop()
        sys.exit(128 + signum)

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        if args.auto_serve:
            server = PreviewServerManager(frontend_dir=get_config().frontend_dir)
            try:
                effective_base_url = server.start()
            except ServerSetupError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            print(f"[auto-serve] Preview server ready at {effective_base_url}")
        else:
            assert effective_base_url is not None
            effective_base_url = effective_base_url.rstrip("/")
            ok, msg = check_url_reachable(effective_base_url, timeout_s=5.0)
            if not ok:
                print(f"Error: Target --base-url is unreachable: {msg}", file=sys.stderr)
                return 2

        configure(base_url=effective_base_url, screenshots_dir=screenshots_dir)

        suite = unittest.TestSuite()
        tier_map: dict[str, str] = {}
        for t, test in discovered:
            suite.addTest(test)
            tier_map[test.id()] = t

        verbosity = 2 if args.verbose else 1

        class _BoundResult(StructuredTestResult):
            def __init__(self, stream: Any, descriptions: bool, verb: int) -> None:
                super().__init__(stream, descriptions, verb)
                self.tier_map = tier_map

        runner = unittest.TextTestRunner(
            stream=sys.stdout,
            verbosity=verbosity,
            resultclass=_BoundResult,
        )
        started = time.monotonic()
        result: StructuredTestResult = runner.run(suite)  # type: ignore[assignment]
        elapsed = time.monotonic() - started

        payload = build_report_payload(
            base_url=effective_base_url,
            tier=args.tier,
            duration_s=elapsed,
            records=result.records,
        )

        # Print structured summary table
        s = payload["summary"]
        print("\n" + "=" * 78)
        print(
            f"E2E SUMMARY | {s['passed']}/{s['total']} passed | "
            f"failed={s['failed']} errors={s['errors']} skipped={s['skipped']} | "
            f"{payload['duration_s']:.2f}s"
        )
        for t in sorted(payload["per_tier"]):
            b = payload["per_tier"][t]
            print(
                f"  Tier {t}: {b['passed']}/{b['total']} passed "
                f"(failed={b['failed']}, errors={b['errors']}, skipped={b['skipped']})"
            )
        print("=" * 78)

        if args.json_report:
            jpath = Path(args.json_report)
            jpath.parent.mkdir(parents=True, exist_ok=True)
            jpath.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"[report] Wrote JSON report to {jpath}")

        if args.md_report:
            mpath = Path(args.md_report)
            mpath.parent.mkdir(parents=True, exist_ok=True)
            mpath.write_text(render_markdown_report(payload), encoding="utf-8")
            print(f"[report] Wrote Markdown report to {mpath}")

        all_passed = (
            s["total"] > 0
            and s["failed"] == 0
            and s["errors"] == 0
            and s["skipped"] == 0
            and result.wasSuccessful()
        )
        return 0 if all_passed else 1
    finally:
        BrowserManager.close()
        if server is not None:
            server.stop()
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_only:
        return cmd_list(args)
    if args.self_check:
        return cmd_self_check()
    return cmd_run(args)


if __name__ == "__main__":
    raise SystemExit(main())
