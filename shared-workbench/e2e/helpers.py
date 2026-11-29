"""Shared Playwright E2E harness, server lifecycle, boot waiters & SKILL.md evaluators.

All browser tests inherit from :class:`BaseE2ETest`, which creates an isolated
Playwright ``BrowserContext`` per test on a shared headless Chromium instance and
attaches a 3-layer offline-aware :class:`ErrorCollector`.
"""

from __future__ import annotations

import atexit
import base64
import json
import os
import re
import signal
import socket
import subprocess
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat
from playwright.sync_api import Browser, BrowserContext, Locator, Page, Playwright, sync_playwright

# ---------------------------------------------------------------------------
# Repository & Configuration
# ---------------------------------------------------------------------------

E2E_DIR = Path(__file__).resolve().parent
WORKBENCH_DIR = E2E_DIR.parent
REPO_ROOT = WORKBENCH_DIR.parent
FRONTEND_DIR = WORKBENCH_DIR / "frontend"
BACKEND_FIXTURES_DIR = WORKBENCH_DIR / "backend" / "fixtures"

# Valid 1x1 transparent PNG bytes for zero-disk-pollution upload tests.
MINIMAL_PNG_BYTES: bytes = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)

# Viewport constants
DESKTOP_VIEWPORT: tuple[int, int] = (1440, 900)
MOBILE_VIEWPORT: tuple[int, int] = (390, 844)

# Offline backend proxy prefixes (from shared-workbench/frontend/vite.config.js)
PROXY_PREFIXES: tuple[str, ...] = (
    "/api/",
    "/electrical-api/",
    "/sucompute-api/",
    "/fluvax-api/",
)
PROXY_URL_RE = re.compile(r"/(api|electrical-api|sucompute-api|fluvax-api)(/|$|\?)")
WEBFONT_RE = re.compile(r"^https://fonts\.(googleapis|gstatic)\.com/")

# Em-dash and spaced en-dash detection
EM_DASH_RE = re.compile(r"\u2014| \u2013 ")


class ServerSetupError(RuntimeError):
    """Raised when --auto-serve prerequisites (node_modules/dist) or --base-url checks fail."""


@dataclass
class E2EConfig:
    """Process-wide runtime configuration populated by run_e2e.py or env vars."""

    base_url: str = field(default_factory=lambda: os.environ.get("E2E_BASE_URL", "").rstrip("/"))
    screenshots_dir: Path | None = field(
        default_factory=lambda: (
            Path(os.environ["E2E_SCREENSHOTS_DIR"])
            if os.environ.get("E2E_SCREENSHOTS_DIR")
            else None
        )
    )
    default_timeout_ms: int = 10_000
    repo_root: Path = REPO_ROOT
    frontend_dir: Path = FRONTEND_DIR
    backend_fixtures_dir: Path = BACKEND_FIXTURES_DIR


_CONFIG = E2EConfig()


def get_config() -> E2EConfig:
    """Return the active E2E configuration singleton."""
    return _CONFIG


def configure(
    *,
    base_url: str | None = None,
    screenshots_dir: Path | str | None = None,
    default_timeout_ms: int | None = None,
) -> E2EConfig:
    """Update the active E2E configuration singleton."""
    if base_url is not None:
        _CONFIG.base_url = base_url.rstrip("/")
    if screenshots_dir is not None:
        _CONFIG.screenshots_dir = Path(screenshots_dir)
    if default_timeout_ms is not None:
        _CONFIG.default_timeout_ms = default_timeout_ms
    return _CONFIG


def check_url_reachable(base_url: str, timeout_s: float = 5.0) -> tuple[bool, str]:
    """Verify ``GET <base_url>/index.html`` returns HTTP 200."""
    target = f"{base_url.rstrip('/')}/index.html"
    req = urllib.request.Request(target, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = getattr(resp, "status", 200)
            if status == 200:
                return True, f"HTTP 200 {target}"
            return False, f"HTTP {status} from {target}"
    except urllib.error.HTTPError as exc:
        return False, f"HTTP {exc.code} from {target}: {exc.reason}"
    except Exception as exc:  # noqa: BLE001
        return False, f"Failed to reach {target}: {exc}"


# ---------------------------------------------------------------------------
# Preview Server Lifecycle (--auto-serve)
# ---------------------------------------------------------------------------


def find_free_port(host: str = "127.0.0.1") -> int:
    """Allocate an ephemeral unused loopback TCP port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


class PreviewServerManager:
    """Manages an ephemeral ``npm run preview`` process group for ``--auto-serve``."""

    def __init__(
        self,
        frontend_dir: Path = FRONTEND_DIR,
        host: str = "127.0.0.1",
        startup_timeout_s: float = 30.0,
    ) -> None:
        self.frontend_dir = Path(frontend_dir)
        self.host = host
        self.startup_timeout_s = startup_timeout_s
        self.port: int | None = None
        self.base_url: str = ""
        self._proc: subprocess.Popen[str] | None = None
        self._stopped = False

    def validate_prerequisites(self) -> None:
        """Fail fast with clear setup guidance when node_modules or dist/index.html is missing."""
        node_modules = self.frontend_dir / "node_modules"
        dist_index = self.frontend_dir / "dist" / "index.html"
        missing: list[str] = []
        if not node_modules.is_dir():
            missing.append(str(node_modules))
        if not dist_index.is_file():
            missing.append(str(dist_index))
        if missing:
            raise ServerSetupError(
                "Cannot launch --auto-serve preview server; missing build artifact(s): "
                + ", ".join(missing)
                + "\nRun: cd shared-workbench/frontend && npm ci && npm run sucompute:data && npm run build"
            )

    def start(self) -> str:
        """Spawn Vite preview on a free loopback port and wait for HTTP 200 /index.html."""
        self.validate_prerequisites()
        self.port = find_free_port(self.host)
        self.base_url = f"http://{self.host}:{self.port}"
        cmd = [
            "npm",
            "run",
            "preview",
            "--",
            "--host",
            self.host,
            "--port",
            str(self.port),
            "--strictPort",
        ]
        self._stopped = False
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(self.frontend_dir),
            start_new_session=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

        deadline = time.monotonic() + self.startup_timeout_s
        last_err = ""
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                output = ""
                if self._proc.stdout is not None:
                    try:
                        output = self._proc.stdout.read()
                    except OSError:
                        output = ""
                rc = self._proc.returncode
                self.stop()
                raise ServerSetupError(
                    f"Preview server exited prematurely (code {rc}) before serving {self.base_url}.\n"
                    f"Output:\n{output[-1500:]}"
                )
            ok, msg = check_url_reachable(self.base_url, timeout_s=1.0)
            if ok:
                return self.base_url
            last_err = msg
            time.sleep(0.15)

        self.stop()
        raise ServerSetupError(
            f"Timed out after {self.startup_timeout_s:.0f}s waiting for {self.base_url}/index.html "
            f"({last_err})"
        )

    def stop(self) -> None:
        """Terminate the entire preview server process group cleanly (idempotent)."""
        if self._stopped:
            return
        self._stopped = True
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    pgid = os.getpgid(proc.pid)
                    os.killpg(pgid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                except OSError:
                    proc.terminate()
                try:
                    proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    try:
                        pgid = os.getpgid(proc.pid)
                        os.killpg(pgid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    except OSError:
                        proc.kill()
                    try:
                        proc.wait(timeout=3.0)
                    except subprocess.TimeoutExpired:
                        pass
        finally:
            if proc.stdout is not None:
                try:
                    proc.stdout.close()
                except OSError:
                    pass

    def __enter__(self) -> PreviewServerManager:
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()


# ---------------------------------------------------------------------------
# Singleton Playwright Chromium Manager
# ---------------------------------------------------------------------------


class BrowserManager:
    """Lazily manages a single headless Chromium instance shared across contexts."""

    _playwright: Playwright | None = None
    _browser: Browser | None = None

    @classmethod
    def get_browser(cls) -> Browser:
        """Return the singleton headless Chromium browser, launching on first use."""
        if cls._browser is not None and cls._browser.is_connected():
            return cls._browser
        cls.close()
        cls._playwright = sync_playwright().start()
        cls._browser = cls._playwright.chromium.launch(headless=True)
        return cls._browser

    @classmethod
    def close(cls) -> None:
        """Close the browser and stop Playwright cleanly (idempotent)."""
        browser = cls._browser
        pw = cls._playwright
        cls._browser = None
        cls._playwright = None
        if browser is not None:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
        if pw is not None:
            try:
                pw.stop()
            except Exception:  # noqa: BLE001
                pass


atexit.register(BrowserManager.close)


# ---------------------------------------------------------------------------
# 3-Layer Offline-Aware Error Collector
# ---------------------------------------------------------------------------


class ErrorCollector:
    """Captures uncaught page errors, runtime console errors, and broken static assets.

    - ``pageerror``: ALWAYS fatal.
    - ``console`` (error): ALWAYS fatal except expected Chromium ``Failed to load resource:``
      entries from offline proxy endpoints, Google Fonts offline, or ``/favicon.ico``.
    - ``response`` (status >= 400): ALWAYS fatal for same-origin non-proxy static assets.
    """

    def __init__(self, page: Page, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.page_errors: list[str] = []
        self.console_errors: list[str] = []
        self.static_http_errors: list[str] = []
        self.ignored_offline_probes: list[str] = []
        page.on("pageerror", self._on_pageerror)
        page.on("console", self._on_console)
        page.on("response", self._on_response)

    def _on_pageerror(self, exc: Any) -> None:
        self.page_errors.append(str(exc))

    def _on_console(self, msg: Any) -> None:
        if getattr(msg, "type", "") != "error":
            return
        text = getattr(msg, "text", "") or ""
        loc = getattr(msg, "location", None) or {}
        loc_url = loc.get("url", "") if isinstance(loc, dict) else ""
        if text.startswith("Failed to load resource:"):
            is_proxy = bool(PROXY_URL_RE.search(loc_url))
            is_webfont = bool(WEBFONT_RE.match(loc_url))
            is_favicon = loc_url.endswith("/favicon.ico")
            is_empty_loc_proxy_status = (
                loc_url == ""
                and any(
                    tok in text
                    for tok in (
                        "status of 500",
                        "status of 502",
                        "status of 503",
                        "status of 504",
                        "ERR_CONNECTION_REFUSED",
                    )
                )
            )
            if is_proxy or is_webfont or is_favicon or is_empty_loc_proxy_status:
                self.ignored_offline_probes.append(f"{text} ({loc_url})")
                return
        self.console_errors.append(f"{text} [{loc_url}]")

    def _on_response(self, resp: Any) -> None:
        status = getattr(resp, "status", 0)
        url = getattr(resp, "url", "") or ""
        if status < 400 or not url.startswith(self.base_url):
            return
        path = urllib.parse.urlparse(url).path
        if path == "/favicon.ico" or any(
            path.startswith(prefix) or path == prefix[:-1] for prefix in PROXY_PREFIXES
        ):
            self.ignored_offline_probes.append(f"HTTP {status} {path}")
            return
        self.static_http_errors.append(f"HTTP {status} {url}")

    def assert_clean(self, test_case: unittest.TestCase) -> None:
        """Fail the test case if any fatal page, console, or static asset errors occurred."""
        problems: list[str] = []
        if self.page_errors:
            problems.append(f"Uncaught pageerror(s): {self.page_errors}")
        if self.console_errors:
            problems.append(f"Unexpected console.error(s): {self.console_errors}")
        if self.static_http_errors:
            problems.append(f"Broken static asset(s): {self.static_http_errors}")
        if problems:
            test_case.fail("\n".join(problems))


# ---------------------------------------------------------------------------
# Base Test Class
# ---------------------------------------------------------------------------


class BaseE2ETest(unittest.TestCase):
    """Base ``unittest.TestCase`` providing isolated Playwright pages and error tracking."""

    @property
    def base_url(self) -> str:
        url = get_config().base_url
        if not url:
            self.fail("E2E base_url is not configured. Pass --base-url or --auto-serve.")
        return url

    def new_page(
        self,
        viewport: tuple[int, int] = DESKTOP_VIEWPORT,
        reduced_motion: str = "no-preference",
        storage_theme: str | None = None,
    ) -> tuple[Page, ErrorCollector]:
        """Create an isolated BrowserContext + Page + ErrorCollector cleaned up after test."""
        cfg = get_config()
        browser = BrowserManager.get_browser()
        context: BrowserContext = browser.new_context(
            viewport={"width": viewport[0], "height": viewport[1]},
            reduced_motion=reduced_motion,
            accept_downloads=True,
        )
        self.addCleanup(context.close)
        if storage_theme is not None:
            context.add_init_script(
                f"try {{ if (localStorage.getItem('workbench-theme') === null) localStorage.setItem('workbench-theme', {json.dumps(storage_theme)}); }} catch (e) {{}}"
            )
        page = context.new_page()
        page.set_default_timeout(cfg.default_timeout_ms)
        errors = ErrorCollector(page, self.base_url)
        return page, errors


# ---------------------------------------------------------------------------
# Deterministic Boot-Settle Waiters
# ---------------------------------------------------------------------------


def goto_hub(page: Page, base_url: str | None = None) -> None:
    """Navigate to Hub (`index.html`) and wait until header, main, and boot probes settle."""
    url = (base_url or get_config().base_url).rstrip("/")
    page.goto(f"{url}/index.html", wait_until="domcontentloaded")
    page.locator("header, .app-header").first.wait_for(state="visible", timeout=8000)
    page.locator("main, #main, #app").first.wait_for(state="visible", timeout=8000)
    # Wait for initial loading text to resolve (either mock workspaces loaded or offline fallback shown)
    page.wait_for_function(
        """() => {
            const notes = [...document.querySelectorAll('.state-note, [role="status"]')];
            return !notes.some(n => (n.textContent || '').includes('正在加载'));
        }""",
        timeout=8000,
    )
    try:
        page.wait_for_load_state("networkidle", timeout=3000)
    except Exception:  # noqa: BLE001
        pass


def goto_electrical(page: Page, base_url: str | None = None) -> None:
    """Navigate to Track 1 (`electrical.html`) and wait for CAD image, BOM rows, and topology canvas."""
    url = (base_url or get_config().base_url).rstrip("/")
    page.goto(f"{url}/electrical.html", wait_until="domcontentloaded")
    page.wait_for_function(
        """() => {
            const img = document.getElementById('plate');
            const rows = document.querySelectorAll('#bom tbody tr').length;
            const c = document.querySelector('#graph canvas');
            return Boolean(
                img && img.complete && img.naturalWidth > 0 &&
                rows > 0 &&
                c && c.width > 0 && c.height > 0
            );
        }""",
        timeout=12_000,
    )


def goto_sucompute(page: Page, base_url: str | None = None) -> None:
    """Navigate to Track 2 (`sucompute.html`) and wait for dashboard, 16 nodes, 6 KPIs, map & chart."""
    url = (base_url or get_config().base_url).rstrip("/")
    page.goto(f"{url}/sucompute.html", wait_until="domcontentloaded")
    page.wait_for_function(
        """() => {
            const d = document.getElementById('dashboard');
            const c = document.getElementById('network-map');
            const ch = document.querySelector('#chart canvas');
            return Boolean(
                d && !d.hidden &&
                document.querySelectorAll('#node-targets .node-hit, .node-hit').length === 16 &&
                document.querySelectorAll('#kpis .kpi').length === 6 &&
                c && c.width > 0 && c.height > 0 &&
                ch && ch.width > 0 && ch.height > 0
            );
        }""",
        timeout=12_000,
    )
    try:
        page.wait_for_load_state("networkidle", timeout=4000)
    except Exception:  # noqa: BLE001
        pass


def goto_fluvax(page: Page, base_url: str | None = None) -> None:
    """Navigate to Track 3 (`fluvax.html`) and wait for BOTH workbench.json AND /api/v1/health settlement."""
    url = (base_url or get_config().base_url).rstrip("/")
    page.goto(f"{url}/fluvax.html", wait_until="domcontentloaded")
    page.wait_for_function(
        """() => {
            const t = (document.getElementById('app')?.textContent || document.body.textContent || '');
            return t.includes('fluevidence-v1.1') && (
                t.includes('本地接口未连接') ||
                t.includes('本地接口在线') ||
                t.includes('快照与当前版本不一致')
            );
        }""",
        timeout=12_000,
    )


def goto_page_by_key(page: Page, page_key: str, base_url: str | None = None) -> None:
    """Dispatch boot waiter by short key: ``index``, ``electrical``, ``sucompute``, ``fluvax``."""
    waiters = {
        "index": goto_hub,
        "electrical": goto_electrical,
        "sucompute": goto_sucompute,
        "fluvax": goto_fluvax,
    }
    waiters[page_key](page, base_url=base_url)


# ---------------------------------------------------------------------------
# Resilient Theme Toggle Helpers
# ---------------------------------------------------------------------------

THEME_TOGGLE_CANDIDATES: tuple[str, ...] = (
    "header #theme",
    "header #flu-theme",
    "header [data-theme]",
    "header [data-theme-toggle]",
    "#theme",
    "#flu-theme",
    "[data-theme]",
    "[data-theme-toggle]",
)


def find_theme_toggle(page: Page) -> Locator:
    """Locate the single visible theme toggle button resiliently across all 4 pages."""
    for sel in THEME_TOGGLE_CANDIDATES:
        loc = page.locator(sel)
        count = loc.count()
        for idx in range(count):
            cand = loc.nth(idx)
            if cand.is_visible():
                return cand
    # Fallback: button with aria-pressed inside header matching theme copy
    header_btns = page.locator("header button[aria-pressed], .app-header button[aria-pressed]")
    for idx in range(header_btns.count()):
        cand = header_btns.nth(idx)
        if not cand.is_visible():
            continue
        label = (cand.inner_text() or "") + " " + (cand.get_attribute("aria-label") or "")
        if re.search(r"深色|浅色|主题|theme|dark|light", label, re.I):
            return cand
    raise AssertionError("Could not find a visible theme toggle button on the current page.")


def get_theme(page: Page) -> str:
    """Read the active theme from ``document.documentElement.dataset.theme``."""
    val = page.evaluate("() => document.documentElement.dataset.theme || 'light'")
    return str(val)


def toggle_theme(page: Page, expected_theme: str | None = None, settle_ms: int = 280) -> str:
    """Click the page's theme toggle, wait for theme flip & CSS transitions to settle."""
    before = get_theme(page)
    target = expected_theme or ("dark" if before != "dark" else "light")
    if before == target and expected_theme is not None:
        return before
    btn = find_theme_toggle(page)
    btn.click()
    page.wait_for_function(
        "(exp) => (document.documentElement.dataset.theme || 'light') === exp",
        arg=target,
        timeout=4000,
    )
    # Wait for 2 animation frames + transition duration so computed colors & canvases settle
    page.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )
    if settle_ms > 0:
        page.wait_for_timeout(settle_ms)
    return get_theme(page)


# ---------------------------------------------------------------------------
# Hub Real-Fixture Route Mocking Helper (for HUB-T1-07 & HUB-T2-02)
# ---------------------------------------------------------------------------


def install_hub_workspace_routes(page: Page) -> dict[str, dict[str, Any]]:
    """Intercept ``**/api/v1/workspaces*`` using the real repository fixture JSONs."""
    fixtures_dir = get_config().backend_fixtures_dir
    electrical = json.loads((fixtures_dir / "electrical.json").read_text(encoding="utf-8"))
    sucompute = json.loads((fixtures_dir / "sucompute.json").read_text(encoding="utf-8"))
    payloads = {"electrical": electrical, "sucompute": sucompute}
    index_payload = {
        "mode": "mock",
        "workspaces": [
            {
                "id": item["id"],
                "title": item["title"],
                "subtitle": item["subtitle"],
            }
            for item in (electrical, sucompute)
        ],
    }

    def _handler(route: Any) -> None:
        url = route.request.url
        parsed = urllib.parse.urlparse(url)
        path = parsed.path.rstrip("/")
        if path == "/api/v1/workspaces":
            route.fulfill(
                status=200,
                content_type="application/json; charset=utf-8",
                body=json.dumps(index_payload, ensure_ascii=False),
            )
            return
        match = re.match(r"^/api/v1/workspaces/([a-z0-9_-]+)$", path)
        if match and match.group(1) in payloads:
            route.fulfill(
                status=200,
                content_type="application/json; charset=utf-8",
                body=json.dumps(payloads[match.group(1)], ensure_ascii=False),
            )
            return
        route.fulfill(
            status=404,
            content_type="application/json; charset=utf-8",
            body=json.dumps({"detail": "工作区不存在"}, ensure_ascii=False),
        )

    page.route("**/api/v1/workspaces**", _handler)
    return payloads


# ---------------------------------------------------------------------------
# Opaque-Box SKILL.md & Layout JS Evaluation Algorithms
# ---------------------------------------------------------------------------

JS_CHECK_OVERFLOW: str = r"""
() => {
  const vw = window.innerWidth;
  const docSw = document.documentElement.scrollWidth;
  const bodySw = document.body.scrollWidth;
  const offenders = [];
  for (const el of document.querySelectorAll('body *')) {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) === 0) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0.5 || r.height <= 0.5 || r.right <= vw + 1.5) continue;
    let clippedByAncestor = false;
    let p = el.parentElement;
    while (p && p !== document.documentElement) {
      const ox = getComputedStyle(p).overflowX;
      if (ox === 'auto' || ox === 'scroll' || ox === 'hidden' || ox === 'clip') {
        clippedByAncestor = true;
        break;
      }
      p = p.parentElement;
    }
    if (!clippedByAncestor) {
      offenders.push({
        tag: el.tagName,
        id: el.id || '',
        cls: String(el.className || '').slice(0, 60),
        right: Math.round(r.right),
        vw,
      });
      if (offenders.length >= 8) break;
    }
  }
  return {
    vw,
    docSw,
    bodySw,
    overflow: docSw > vw + 1 || bodySw > vw + 1,
    offenders,
  };
}
"""

JS_CHECK_MIN_FONT_ATF: str = r"""
(foldY = 900) => {
  const MIN_PX = 12.9;
  const SKIP_TAGS = new Set([
    'SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'OPTION', 'OPTGROUP',
    'TITLE', 'META', 'LINK', 'SVG', 'CANVAS',
  ]);
  const vw = window.innerWidth;

  const isVisibleEl = (el) => {
    if (!el || SKIP_TAGS.has(el.tagName)) return false;
    if (el.closest('svg, canvas, script, style, template, noscript, select, [hidden], dialog:not([open])')) return false;
    const closedDetails = el.closest('details:not([open])');
    if (closedDetails && !el.closest('summary')) return false;
    if (typeof el.checkVisibility === 'function') {
      if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false;
    }
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const s = getComputedStyle(cur);
      if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) <= 0.01) return false;
      if (s.clip === 'rect(0px, 0px, 0px, 0px)' || (s.clipPath && s.clipPath.includes('inset(50%)'))) return false;
      cur = cur.parentElement;
    }
    return true;
  };

  const isClippedOutsideScrollParent = (el, rect) => {
    let p = el.parentElement;
    while (p && p !== document.documentElement) {
      const s = getComputedStyle(p);
      if (/(hidden|auto|scroll|clip)/.test(s.overflow + ' ' + s.overflowY + ' ' + s.overflowX)) {
        const pr = p.getBoundingClientRect();
        if (
          rect.bottom <= pr.top + 0.5 ||
          rect.top >= pr.bottom - 0.5 ||
          rect.right <= pr.left + 0.5 ||
          rect.left >= pr.right - 0.5
        ) {
          return true;
        }
      }
      p = p.parentElement;
    }
    return false;
  };

  const violations = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const text = (node.nodeValue || '').trim();
    if (!text) continue;
    const el = node.parentElement;
    if (!isVisibleEl(el)) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const r = range.getBoundingClientRect();
    if (r.width <= 0.5 || r.height <= 0.5) continue;
    if (r.bottom <= 0 || r.top >= foldY || r.right <= 0 || r.left >= vw) continue;
    if (isClippedOutsideScrollParent(el, r)) continue;
    const fs = parseFloat(getComputedStyle(el).fontSize);
    if (fs < MIN_PX) {
      violations.push({
        tag: el.tagName,
        id: el.id || '',
        cls: String(el.className || '').slice(0, 50),
        fontSize: Number(fs.toFixed(2)),
        top: Math.round(r.top),
        text: text.slice(0, 40),
      });
    }
  }

  for (const ctrl of document.querySelectorAll('input:not([type="hidden"]):not([type="range"]):not([type="file"]), select, textarea')) {
    if (ctrl.closest('[hidden], dialog:not([open])')) continue;
    const s = getComputedStyle(ctrl);
    if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) <= 0.01) continue;
    const r = ctrl.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1 || r.bottom <= 0 || r.top >= foldY || r.right <= 0 || r.left >= vw) continue;
    const fs = parseFloat(s.fontSize);
    if (fs < MIN_PX) {
      violations.push({
        tag: ctrl.tagName,
        id: ctrl.id || '',
        cls: String(ctrl.className || '').slice(0, 50),
        fontSize: Number(fs.toFixed(2)),
        top: Math.round(r.top),
        text: (ctrl.value || ctrl.placeholder || '').slice(0, 40),
      });
    }
  }
  return violations.slice(0, 25);
}
"""

JS_CHECK_EYEBROWS: str = r"""
() => {
  const LEGACY_SELECTOR = '.section-note, .region-name, .map-caption, .flu-kicker, .version, .eyebrow, .kicker';
  const BLOCKED_PREV_TAGS = new Set([
    'NAV', 'HEADER', 'ASIDE', 'SECTION', 'ARTICLE', 'FORM', 'BUTTON', 'A',
    'TABLE', 'UL', 'OL', 'DL', 'CANVAS', 'HR', 'IMG', 'SVG', 'SELECT',
    'INPUT', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6',
  ]);
  const isVis = (el) => {
    if (!el || el.closest('[hidden], dialog:not([open])')) return false;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) <= 0.01) return false;
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1;
  };
  const violations = [];
  for (const h of document.querySelectorAll('h1, h2')) {
    if (!isVis(h)) continue;
    const hr = h.getBoundingClientRect();
    const parent = h.parentElement;
    if (parent) {
      const scoped = LEGACY_SELECTOR.split(',').map(x => `:scope > ${x.trim()}`).join(', ');
      for (const leg of parent.querySelectorAll(scoped)) {
        if (!isVis(leg)) continue;
        const lr = leg.getBoundingClientRect();
        if (lr.bottom <= hr.top + 6 && hr.top - lr.bottom <= 28) {
          violations.push({
            kind: 'legacy-eyebrow',
            heading: h.textContent.trim().slice(0, 30),
            cls: String(leg.className || '').slice(0, 40),
            text: leg.textContent.trim().slice(0, 40),
          });
        }
      }
    }
    let prev = h.previousElementSibling;
    while (prev && (!isVis(prev) || prev.matches('.sr-only, svg, img'))) {
      prev = prev.previousElementSibling;
    }
    if (!prev) continue;
    if (BLOCKED_PREV_TAGS.has(prev.tagName)) continue;
    if (prev.hasAttribute('role') && ['status', 'alert', 'note', 'banner', 'navigation'].includes(prev.getAttribute('role'))) continue;
    if (prev.querySelector('h1, h2, h3, h4, h5, h6, button, a, input, select, table, canvas')) continue;
    let beforePrev = prev.previousElementSibling;
    while (beforePrev && !isVis(beforePrev)) beforePrev = beforePrev.previousElementSibling;
    if (beforePrev && beforePrev.matches('h1, h2, h3')) continue;
    const text = (prev.textContent || '').trim();
    const pr = prev.getBoundingClientRect();
    const horizOverlap = pr.left < hr.right && pr.right > hr.left;
    if (text.length >= 1 && text.length <= 48 && horizOverlap && pr.bottom <= hr.top + 6 && (hr.top - pr.bottom) <= 18) {
      violations.push({
        kind: 'structural-eyebrow',
        heading: h.textContent.trim().slice(0, 30),
        prevTag: prev.tagName,
        prevCls: String(prev.className || '').slice(0, 40),
        text,
      });
    }
  }
  return violations;
}
"""

JS_CHECK_TRANSITIONS: str = r"""
() => {
  const allRuleViolations = [];
  const tokenAllRe = /(?:^|[,\s])all(?=$|[,\s])/i;
  const walkRules = (rules, href) => {
    for (const rule of rules) {
      if (rule.type === CSSRule.STYLE_RULE) {
        const tp = rule.style.transitionProperty || '';
        const tr = rule.style.transition || '';
        const td = rule.style.transitionDuration || '';
        const isZeroDur = /^0m?s(?:\s*,\s*0m?s)*$/i.test(td.trim());
        if (!isZeroDur && (tokenAllRe.test(tp) || tokenAllRe.test(tr))) {
          allRuleViolations.push({
            selector: rule.selectorText,
            transition: tr || tp,
            href,
          });
        }
      } else if (rule.cssRules) {
        walkRules(rule.cssRules, href);
      }
    }
  };
  for (const sheet of document.styleSheets) {
    try { walkRules(sheet.cssRules, sheet.href || 'inline'); } catch {}
  }

  const computedAllViolations = [];
  let explicitMotionCount = 0;
  for (const el of document.querySelectorAll('button, a, input, select, summary, [role="tab"], dialog, .panel, .review-card, .flu-card')) {
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    const props = s.transitionProperty.split(',').map(p => p.trim());
    const durs = s.transitionDuration.split(',').map(d => parseFloat(d) || 0);
    const maxDur = Math.max(0, ...durs);
    if (maxDur > 0 && props.includes('all')) {
      computedAllViolations.push({
        tag: el.tagName,
        id: el.id || '',
        cls: String(el.className || '').slice(0, 40),
        props: s.transitionProperty,
        durs: s.transitionDuration,
      });
    } else if (maxDur >= 0.05 && maxDur <= 0.45 && props.some(p => p && p !== 'none' && p !== 'all')) {
      explicitMotionCount++;
    }
  }
  return {
    allRuleViolations: allRuleViolations.slice(0, 15),
    computedAllViolations: computedAllViolations.slice(0, 15),
    explicitMotionCount,
  };
}
"""

JS_CHECK_MONOSPACE: str = r"""
() => {
  const MONO_RE = /\b(ui-monospace|sfmono-regular|menlo|consolas|courier|fira\s*code|jetbrains\s*mono|noto\s*sans\s*mono|monospace)\b/i;
  const violations = [];
  for (const el of document.querySelectorAll('body *')) {
    if (el.matches('code, pre, kbd, samp, script, style, svg, svg *') || el.closest('code, pre, kbd, samp, [hidden], dialog:not([open])')) continue;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0.5 || r.height <= 0.5) continue;
    const hasDirectText = [...el.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim().length > 0)
      || el.matches('input:not([type="hidden"]), select, output');
    if (!hasDirectText) continue;
    if (MONO_RE.test(s.fontFamily)) {
      violations.push({
        tag: el.tagName,
        id: el.id || '',
        cls: String(el.className || '').slice(0, 40),
        fontFamily: s.fontFamily.slice(0, 80),
        text: (el.textContent || el.value || '').trim().slice(0, 30),
      });
    }
  }
  return violations.slice(0, 20);
}
"""

JS_CHECK_DASHES: str = r"""
() => {
  const EXEMPT_ANCESTORS = '.source-document, [data-verbatim="true"], .flu-snippet, blockquote, pre';
  const violations = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const val = node.nodeValue || '';
    if (!val.includes('\u2014') && !val.includes(' \u2013 ')) continue;
    const el = node.parentElement;
    if (!el || el.closest(`script, style, template, noscript, [hidden], dialog:not([open]), ${EXEMPT_ANCESTORS}`)) continue;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    violations.push({
      tag: el.tagName,
      id: el.id || '',
      cls: String(el.className || '').slice(0, 40),
      text: val.trim().slice(0, 80),
    });
  }
  return violations.slice(0, 20);
}
"""

JS_CHECK_CONTRAST: str = r"""
() => {
  const parseRgba = (str) => {
    if (!str || str === 'transparent') return [0, 0, 0, 0];
    const m = str.match(/rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[\s,/]+([\d.]+))?\s*\)/i);
    if (m) return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
    const srgb = str.match(/color\(srgb\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)(?:\s*\/\s*([\d.]+))?\)/i);
    if (srgb) return [Number(srgb[1]) * 255, Number(srgb[2]) * 255, Number(srgb[3]) * 255, srgb[4] === undefined ? 1 : Number(srgb[4])];
    return [0, 0, 0, 0];
  };
  const blend = (fg, bg) => {
    const a = fg[3];
    return [fg[0] * a + bg[0] * (1 - a), fg[1] * a + bg[1] * (1 - a), fg[2] * a + bg[2] * (1 - a), 1];
  };
  const effectiveBg = (el) => {
    const chain = [];
    let cur = el;
    while (cur && cur.nodeType === 1) {
      chain.push(parseRgba(getComputedStyle(cur).backgroundColor));
      cur = cur.parentElement;
    }
    const isDark = document.documentElement.dataset.theme === 'dark';
    let acc = isDark ? [13, 16, 20, 1] : [255, 255, 255, 1];
    for (let i = chain.length - 1; i >= 0; i--) {
      if (chain[i][3] > 0) acc = blend(chain[i], acc);
    }
    return acc;
  };
  const lum = ([r, g, b]) => {
    const lin = (v) => {
      const c = v / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  };
  const ratio = (c1, c2) => {
    const l1 = lum(c1);
    const l2 = lum(c2);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  };
  const bodyBg = effectiveBg(document.body);
  const bodyLum = lum(bodyBg);
  const failures = [];
  const checked = [];
  const samples = document.querySelectorAll(
    'h1, h2, header nav a, header .app-brand, main p, main td, main th, main dt, main dd, .primary-button, .s-button.primary, #flu-sign, #pick-file, #simulate'
  );
  for (const el of samples) {
    if (el.closest('[hidden], dialog:not([open]), .sr-only') || el.disabled) continue;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) < 0.85) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 1 || r.height <= 1) continue;
    const text = (el.textContent || '').trim();
    if (!text) continue;
    const fg = parseRgba(s.color);
    const bg = effectiveBg(el);
    const effFg = fg[3] < 1 ? blend(fg, bg) : fg;
    const cr = ratio(effFg, bg);
    const fs = parseFloat(s.fontSize);
    const fw = parseInt(s.fontWeight, 10) || 400;
    const isLarge = fs >= 24 || (fs >= 18.66 && fw >= 700);
    const minRatio = isLarge ? 3.0 : 4.5;
    checked.push({ tag: el.tagName, id: el.id || '', cr: Number(cr.toFixed(2)) });
    if (cr < minRatio - 0.05) {
      failures.push({
        tag: el.tagName,
        id: el.id || '',
        cls: String(el.className || '').slice(0, 40),
        cr: Number(cr.toFixed(2)),
        minRatio,
        fg: s.color,
        bg: `rgb(${bg.slice(0, 3).map(Math.round).join(',')})`,
        text: text.slice(0, 30),
      });
    }
  }
  return {
    theme: document.documentElement.dataset.theme || 'light',
    bodyLum: Number(bodyLum.toFixed(4)),
    bodyRgb: bodyBg.slice(0, 3).map(Math.round),
    checkedCount: checked.length,
    failures: failures.slice(0, 20),
  };
}
"""

JS_CHECK_REDUCED_MOTION: str = r"""
() => {
  const mediaMatches = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const parseMaxSec = (list) => Math.max(
    0,
    ...String(list || '0s').split(',').map(v => {
      v = v.trim();
      if (v.endsWith('ms')) return parseFloat(v) / 1000;
      return parseFloat(v) || 0;
    })
  );
  const violations = [];
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('[hidden], dialog:not([open]), script, style')) continue;
    const s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    const td = parseMaxSec(s.transitionDuration);
    const ad = s.animationName && s.animationName !== 'none' ? parseMaxSec(s.animationDuration) : 0;
    if (td > 0.02 || ad > 0.02) {
      violations.push({
        tag: el.tagName,
        id: el.id || '',
        cls: String(el.className || '').slice(0, 40),
        td,
        ad,
        anim: s.animationName,
      });
    }
  }
  let hasReducedRule = false;
  for (const sheet of document.styleSheets) {
    try {
      for (const rule of sheet.cssRules) {
        if (
          rule.type === CSSRule.MEDIA_RULE &&
          /prefers-reduced-motion\s*:\s*reduce/i.test(rule.conditionText || rule.media?.mediaText || '')
        ) {
          hasReducedRule = true;
        }
      }
    } catch {}
  }
  return { mediaMatches, hasReducedRule, violations: violations.slice(0, 20) };
}
"""

JS_CANVAS_STATE: str = r"""
(selector) => {
  const canvas = document.querySelector(selector);
  if (!canvas) return { ok: false, reason: 'missing' };
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 20 || rect.height < 20 || canvas.width === 0 || canvas.height === 0) {
    return { ok: false, reason: 'zero_size', w: rect.width, h: rect.height };
  }
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return { ok: false, reason: 'no_2d_ctx' };
  const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
  const totalPx = canvas.width * canvas.height;
  const stridePx = totalPx <= 600000 ? 1 : Math.floor(totalPx / 300000);
  const step = stridePx * 4;
  let nonEmpty = 0;
  let transparent = 0;
  let hash = 2166136261;
  const buckets = new Set();
  for (let i = 0; i < data.length; i += step) {
    const r = data[i], g = data[i + 1], b = data[i + 2], a = data[i + 3];
    if (a > 8) {
      nonEmpty++;
      if (buckets.size < 32) buckets.add(((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3));
    } else {
      transparent++;
    }
    hash ^= (r | (g << 8) | (b << 16) | (a << 24));
    hash = Math.imul(hash, 16777619) >>> 0;
  }
  const ok = nonEmpty >= 20 && (buckets.size >= 2 || transparent > 0);
  return {
    ok,
    nonEmpty,
    transparent,
    distinctBuckets: buckets.size,
    hash,
    w: Math.round(rect.width),
    h: Math.round(rect.height),
  };
}
"""

JS_CANVAS_CORNER_LUMINANCE: str = r"""
(selector) => {
  const canvas = document.querySelector(selector);
  if (!canvas || canvas.width < 16 || canvas.height < 16) return null;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return null;
  const w = canvas.width, h = canvas.height;
  const pts = [
    [6, 6], [w - 8, 6], [6, h - 8], [w - 8, h - 8],
    [Math.floor(w * 0.12), 10], [Math.floor(w * 0.88), h - 10],
  ];
  let total = 0;
  let count = 0;
  for (const [x, y] of pts) {
    const d = ctx.getImageData(x, y, 1, 1).data;
    if (d[3] > 20) {
      total += 0.2126 * d[0] + 0.7152 * d[1] + 0.0722 * d[2];
      count++;
    }
  }
  return count > 0 ? Number((total / count).toFixed(2)) : null;
}
"""

JS_CHECK_HEADER_AND_ATF: str = r"""
() => {
  const header = document.querySelector('.app-header, header');
  if (!header) return { ok: false, reason: 'missing_header' };
  const hRect = header.getBoundingClientRect();
  const hStyle = getComputedStyle(header);

  const navLinks = [...header.querySelectorAll('.app-nav a, nav a')].filter(a => {
    const s = getComputedStyle(a);
    const r = a.getBoundingClientRect();
    return s.display !== 'none' && s.visibility !== 'hidden' && r.width > 1 && r.height > 1;
  });

  const navTops = navLinks.map(a => a.getBoundingClientRect().top);
  const navHeights = navLinks.map(a => a.getBoundingClientRect().height);
  const navTopDelta = navTops.length >= 2 ? Math.max(...navTops) - Math.min(...navTops) : 0;
  const maxNavLinkHeight = navHeights.length ? Math.max(...navHeights) : 0;

  const navFontSizes = navLinks.map(a => parseFloat(getComputedStyle(a).fontSize));
  const navFontWeights = navLinks.map(a => parseInt(getComputedStyle(a).fontWeight, 10) || 400);
  const avgNavFontSize = navFontSizes.length ? navFontSizes.reduce((a, b) => a + b, 0) / navFontSizes.length : 14;
  const maxNavFontWeight = navFontWeights.length ? Math.max(...navFontWeights) : 400;

  const brand = header.querySelector('.app-brand, .brand-title, .control-brand, h1');
  let brandFontSize = 0;
  let brandFontWeight = 400;
  let brandText = '';
  if (brand) {
    // Check brand element and its bold text children for effective visual prominence
    const cands = [brand, ...brand.querySelectorAll('strong, span, b, a')].filter(el => {
      const s = getComputedStyle(el);
      return s.display !== 'none' && (el.textContent || '').trim().length > 0;
    });
    for (const c of cands) {
      const cs = getComputedStyle(c);
      const fs = parseFloat(cs.fontSize) || 0;
      const fw = parseInt(cs.fontWeight, 10) || 400;
      if (fs > brandFontSize || (fs === brandFontSize && fw > brandFontWeight)) {
        brandFontSize = fs;
        brandFontWeight = fw;
        brandText = (c.textContent || '').trim().slice(0, 40);
      }
    }
  }

  const currentLinks = navLinks
    .filter(a => a.getAttribute('aria-current') === 'page')
    .map(a => ({ href: a.getAttribute('href') || '', resolved: new URL(a.href).pathname, text: a.textContent.trim() }));

  return {
    ok: true,
    position: hStyle.position,
    height: Number(hRect.height.toFixed(1)),
    navCount: navLinks.length,
    navTopDelta: Number(navTopDelta.toFixed(1)),
    maxNavLinkHeight: Number(maxNavLinkHeight.toFixed(1)),
    brandText,
    brandFontSize: Number(brandFontSize.toFixed(2)),
    brandFontWeight,
    avgNavFontSize: Number(avgNavFontSize.toFixed(2)),
    maxNavFontWeight,
    brandMoreProminent: (brandFontSize >= avgNavFontSize + 1.4) || (brandFontWeight >= maxNavFontWeight + 100),
    currentLinks,
    navHrefs: navLinks.map(a => new URL(a.href).pathname),
  };
}
"""

JS_CHECK_FAKE_DOTS_AND_PREFIXES: str = r"""
() => {
  const issues = [];
  for (const el of document.querySelectorAll('.mode-dot, .station-mark')) {
    const s = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    if (s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0.5 && r.height > 0.5) {
      issues.push({ kind: 'banned-class', cls: String(el.className || ''), w: r.width, h: r.height });
    }
  }
  for (const el of document.querySelectorAll('#source-label, #source-mode, .source-badge')) {
    for (const pseudo of ['::before', '::after']) {
      const ps = getComputedStyle(el, pseudo);
      const content = (ps.content || 'none').trim();
      const pw = parseFloat(ps.width) || 0;
      const ph = parseFloat(ps.height) || 0;
      if (content !== 'none' && content !== 'normal' && (pw > 1 || ph > 1 || content.length > 2)) {
        issues.push({ kind: 'pseudo-dot', id: el.id || '', pseudo, content, pw, ph });
      }
    }
  }
  const prefixRe = /^(?:\[\s*0?\d+\s*\/\s*0?\d+\s*\]|0[1-9](?:\s|[·./-]))/;
  for (const h of document.querySelectorAll('h1, h2, h3')) {
    if (h.closest('[hidden], dialog:not([open])')) continue;
    const s = getComputedStyle(h);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    const txt = (h.textContent || '').trim();
    if (prefixRe.test(txt)) {
      issues.push({ kind: 'decorative-heading-prefix', tag: h.tagName, text: txt.slice(0, 40) });
    }
  }
  return issues;
}
"""

JS_CHECK_FLUVAX_NO_PILL_WALL: str = r"""
() => {
  const selectors = [
    '[data-view]',
    '[data-question]',
    '[data-disposition]',
    '[data-record]',
    '#flu-sign',
    '#flu-export',
    '#flu-reset',
  ];
  const pillViolations = [];
  let checkedCount = 0;
  for (const sel of selectors) {
    for (const el of document.querySelectorAll(sel)) {
      if (el.closest('[hidden], dialog:not([open])')) continue;
      const s = getComputedStyle(el);
      if (s.display === 'none' || s.visibility === 'hidden') continue;
      const r = el.getBoundingClientRect();
      if (r.width <= 1 || r.height <= 1) continue;
      checkedCount++;
      const radius = parseFloat(s.borderTopLeftRadius) || 0;
      if (radius >= 20) {
        pillViolations.push({
          selector: sel,
          id: el.id || '',
          cls: String(el.className || '').slice(0, 40),
          radius,
          text: (el.textContent || '').trim().slice(0, 24),
        });
      }
    }
  }
  let primaryDistinct = null;
  const signBtn = document.getElementById('flu-sign');
  const exportBtn = document.getElementById('flu-export');
  const resetBtn = document.getElementById('flu-reset');
  if (signBtn && exportBtn && resetBtn) {
    const sSign = getComputedStyle(signBtn);
    const sExp = getComputedStyle(exportBtn);
    const sRes = getComputedStyle(resetBtn);
    const signSig = `${sSign.backgroundColor}|${sSign.color}|${sSign.borderColor}`;
    const expSig = `${sExp.backgroundColor}|${sExp.color}|${sExp.borderColor}`;
    const resSig = `${sRes.backgroundColor}|${sRes.color}|${sRes.borderColor}`;
    primaryDistinct = signSig !== expSig && signSig !== resSig;
  }
  return { checkedCount, pillViolations: pillViolations.slice(0, 20), primaryDistinct };
}
"""


# ---------------------------------------------------------------------------
# Color / Accent & Pillow Screenshot Verification Helpers
# ---------------------------------------------------------------------------


def parse_css_color_to_rgb(color_str: str) -> tuple[float, float, float] | None:
    """Parse ``#rgb``, ``#rrggbb``, or ``rgb(...)`` CSS color strings into RGB floats."""
    s = (color_str or "").strip()
    if not s:
        return None
    hex_m = re.match(r"^#([0-9a-f]{3}|[0-9a-f]{6})$", s, re.I)
    if hex_m:
        h = hex_m.group(1)
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    rgb_m = re.match(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)", s, re.I)
    if rgb_m:
        return (float(rgb_m.group(1)), float(rgb_m.group(2)), float(rgb_m.group(3)))
    return None


def relative_luminance(rgb: tuple[float, float, float]) -> float:
    """Compute WCAG 2.1 relative luminance in ``[0.0, 1.0]`` for an sRGB triple."""
    def _lin(val: float) -> float:
        c = val / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def validate_screenshot_png(
    path: Path | str,
    expected_size: tuple[int, int],
    *,
    min_bytes: int = 4096,
    min_stddev: float = 4.0,
) -> dict[str, Any]:
    """Verify a captured PNG via Pillow: exists, non-empty, exact dimensions, non-blank."""
    png_path = Path(path)
    if not png_path.is_file():
        raise AssertionError(f"Screenshot file missing: {png_path}")
    size_bytes = png_path.stat().st_size
    if size_bytes <= min_bytes:
        raise AssertionError(
            f"Screenshot {png_path.name} too small ({size_bytes} bytes <= {min_bytes})"
        )
    with Image.open(png_path) as img:
        img.load()
        if img.format != "PNG":
            raise AssertionError(f"Expected PNG format for {png_path.name}, got {img.format}")
        if img.size != expected_size:
            raise AssertionError(
                f"Screenshot {png_path.name} size {img.size} != expected {expected_size}"
            )
        rgb = img.convert("RGB")
        gray = img.convert("L")
        max_stddev = max(ImageStat.Stat(rgb).stddev)
        mean_brightness = float(ImageStat.Stat(gray).mean[0])

    if max_stddev < min_stddev:
        raise AssertionError(
            f"Screenshot {png_path.name} appears blank/uniform (max_stddev={max_stddev:.2f} < {min_stddev})"
        )

    return {
        "path": str(png_path),
        "bytes": size_bytes,
        "width": expected_size[0],
        "height": expected_size[1],
        "max_stddev": round(max_stddev, 2),
        "mean_brightness": round(mean_brightness, 2),
    }


def read_download_bytes(download: Any) -> tuple[str, bytes]:
    """Read suggested filename and full raw bytes from a Playwright Download object."""
    suggested = str(download.suggested_filename)
    local_path = download.path()
    if not local_path:
        raise AssertionError(f"Playwright download failed for {suggested!r}: no local path.")
    return suggested, Path(local_path).read_bytes()
