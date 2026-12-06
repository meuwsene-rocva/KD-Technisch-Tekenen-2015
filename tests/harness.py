"""Shared opaque-box E2E test harness for MBO Technisch Tekenen (KD 2015).

Pure Python 3.12 stdlib + ``playwright.sync_api`` only (zero ``pytest`` dependency).
Implements:
- Thread-safe dual-origin ephemeral HTTP servers (``LocalStaticServer`` / ``DualServerPair``)
  with canonical Canvas LMS ``/__canvas_host__.html`` iframe wrapper (no ``sandbox``).
- Browser/context lifecycle, Desktop & iPad touch profiles, Tailwind readiness wait,
  real ``tap()`` / ``click()`` activation (never ``force=True``), ``@media print`` helper.
- Strict standalone packaging ``TelemetryCollector`` (console, pageerror, HTTP>=400,
  requestfailed, external/local asset allowlist).
- Bulletproof dual-geometry SVG ``<text>`` overlap detector (``getBoundingClientRect`` +
  CTM-transformed ``getBBox`` + atomic multiline ``<tspan>`` handling).
- Stroke-aware touch-target size audit (``>= 44x44`` CSS px with ``0.5px`` tolerance).
- ROCvA logo, branding, horizontal overflow, duplicate DOM ID, embed mode, and
  locked standalone isolation audits.
- Opaque-box semantic handles (``ExerciseHandle``, ``CertificateHandle``, ``HubHandle``)
  built strictly on ``PROJECT.md § Interface Contracts § 5``.
- 4-layer domain-knowledge-guided ``OpaqueBoxExerciseDriver`` for Exercises 1-6.
"""

from __future__ import annotations

import contextlib
import functools
import html as html_lib
import http.server
import re
import threading
import time
import urllib.parse
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator, Literal

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Frame,
    Locator,
    Page,
    Playwright,
    Response,
)

# ---------------------------------------------------------------------------
# 1. Canonical Constants & Dataclasses
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DOCS_DIR = REPO_ROOT / "docs"

HUB_FILE = "index.html"
STANDALONE_EXERCISES: dict[str, str] = {
    "oefening-1": "oefening-1-europese-projectie.html",
    "oefening-2": "oefening-2-maatvoering-passingen.html",
    "oefening-3": "oefening-3-elektrotechniek-eendraadsschema.html",
    "oefening-4": "oefening-4-bim-coordinatie-w-installatie.html",
    "oefening-5": "oefening-5-samenstelling-stuklijst.html",
    "oefening-6": "oefening-6-praktijkexamen-vrijgave.html",
}
STANDALONE_FILES: tuple[str, ...] = tuple(STANDALONE_EXERCISES.values())
FILENAME_TO_EXERCISE_ID: dict[str, str] = {v: k for k, v in STANDALONE_EXERCISES.items()}
CANONICAL_FILES: tuple[str, ...] = (HUB_FILE, *STANDALONE_FILES)

# Branding & Logo invariants (PROJECT.md § Interface Contracts § 2)
ROCVA_RED_RGB = (237, 26, 59)       # #ED1A3B
ANTRACIET_RGB = (27, 25, 24)        # #1B1918
CANVAS_BG_RGB = (244, 245, 247)     # #F4F5F7
LOGO_NATURAL_WIDTH = 680
LOGO_NATURAL_HEIGHT = 340
LOGO_ASPECT_RATIO = 2.0
LOGO_ASPECT_TOLERANCE = 0.08
LOGO_MIN_RENDERED_HEIGHT_PX = 36.0
LOGO_ALT_REQUIRED_TOKENS = ("ROC van Amsterdam", "MBO College Westpoort")
LOGO_EXACT_ALT = "Logo ROC van Amsterdam — MBO College Westpoort"

ALLOWED_SCRIPT_HOSTS = frozenset({"cdn.tailwindcss.com"})
ALLOWED_FONT_STYLE_HOSTS = frozenset({"fonts.googleapis.com"})
ALLOWED_FONT_BINARY_HOSTS = frozenset({"fonts.gstatic.com"})


@dataclass(frozen=True)
class ViewportProfile:
    name: str
    width: int
    height: int
    has_touch: bool
    is_mobile: bool
    device_scale_factor: int = 1
    locale: str = "nl-NL"
    timezone_id: str = "Europe/Amsterdam"


DESKTOP = ViewportProfile("desktop", 1280, 800, has_touch=False, is_mobile=False)
IPAD = ViewportProfile("ipad", 768, 1024, has_touch=True, is_mobile=True)
IPAD_LANDSCAPE = ViewportProfile("ipad_landscape", 1024, 768, has_touch=True, is_mobile=True)


@dataclass
class RunContext:
    docs_dir: Path
    app_server: "LocalStaticServer | None"
    host_server: "LocalStaticServer"
    browser: Browser
    target_files: list[str]
    repo_root: Path | None = None
    base_url: str | None = None
    screenshots_dir: Path | None = None
    verbose: bool = False
    is_self_test: bool = False

    def __post_init__(self) -> None:
        if self.repo_root is None:
            self.repo_root = self.docs_dir.parent

    @property
    def app_origin(self) -> str:
        if self.base_url:
            parsed = urllib.parse.urlsplit(self.base_url)
            return f"{parsed.scheme}://{parsed.netloc}"
        assert self.app_server is not None, "app_server required when base_url is not set"
        return self.app_server.origin

    @property
    def allowed_local_origins(self) -> frozenset[str]:
        origins = {self.host_server.origin, self.app_origin}
        if self.app_server is not None:
            origins.add(self.app_server.origin)
        return frozenset(origins)

    def url_for(
        self,
        filename: str,
        *,
        embed: bool = False,
        params: dict[str, str] | None = None,
        hash_fragment: str = "",
    ) -> str:
        if self.base_url:
            base = self.base_url.rstrip("/") + "/" + filename.lstrip("/")
        else:
            assert self.app_server is not None
            base = f"{self.app_server.origin}/{filename.lstrip('/')}"
        query_items: dict[str, str] = {}
        if embed:
            query_items["embed"] = "true"
        if params:
            query_items.update(params)
        url = base
        if query_items:
            url = f"{url}?{urllib.parse.urlencode(query_items)}"
        if hash_fragment:
            frag = hash_fragment if hash_fragment.startswith("#") else f"#{hash_fragment}"
            url = f"{url}{frag}"
        return url

    def has_file(self, filename: str) -> bool:
        return filename in self.target_files

    def active_canonical_files(self) -> list[str]:
        return [f for f in CANONICAL_FILES if f in self.target_files]

    def active_standalone_files(self) -> list[str]:
        return [f for f in STANDALONE_FILES if f in self.target_files]


@dataclass
class TestSpec:
    tier: int                          # 0 = self-test, 1..4 = E2E tiers
    test_id: str                       # Stable unique ID, e.g. "T1-BP-01"
    name: str                          # Concise human-readable description
    target_file: str | None            # Canonical filename (or None for multi-file/cross-file)
    fn: Callable[[RunContext], None]   # Raises AssertionError on test failure


@dataclass
class TestResult:
    tier: int
    test_id: str
    name: str
    target_file: str | None
    status: Literal["PASS", "FAIL", "ERROR"]
    duration_s: float
    message: str = ""
    traceback_str: str = ""


# ---------------------------------------------------------------------------
# 2. Thread-Safe Ephemeral LocalStaticServer & DualServerPair
# ---------------------------------------------------------------------------

_EXPLICIT_MIME_MAP: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}


class _QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    """Thread-safe static file handler with Canvas host virtual route and silent logs."""

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        **_EXPLICIT_MIME_MAP,
    }

    def __init__(
        self,
        *args: Any,
        directory: str,
        log_sink: deque[str],
        log_lock: threading.Lock,
        **kwargs: Any,
    ) -> None:
        self._log_sink = log_sink
        self._log_lock = log_lock
        self._root_path = Path(directory)
        super().__init__(*args, directory=directory, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        msg = format % args if args else format
        with self._log_lock:
            self._log_sink.append(f"{self.address_string()} - {msg}")

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _serve_canvas_host(self, query: str) -> None:
        qs = urllib.parse.parse_qs(query, keep_blank_values=False)
        raw_src = (qs.get("src") or [""])[0].strip()
        if not raw_src or not (
            raw_src.startswith("http://127.0.0.1:")
            or raw_src.startswith("http://localhost:")
            or raw_src.startswith("https://")
            or raw_src.startswith("/")
        ):
            self.send_error(400, "Invalid or missing src parameter for Canvas host")
            return

        try:
            height = int((qs.get("height") or ["920"])[0])
        except ValueError:
            height = 920
        height = max(300, min(2000, height))

        title = (qs.get("title") or ["Canvas Embed Host — MBO College Westpoort"])[0]
        loading = (qs.get("loading") or ["lazy"])[0]
        if loading not in ("lazy", "eager"):
            loading = "lazy"

        body_html = (
            "<!DOCTYPE html>\n"
            '<html lang="nl">\n'
            "<head>\n"
            '  <meta charset="UTF-8">\n'
            '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
            '  <link rel="icon" href="data:,">\n'
            f"  <title>Canvas LMS Host — {html_lib.escape(title)}</title>\n"
            "  <style>body{margin:0;padding:12px;background:#fff;font-family:system-ui,sans-serif;}</style>\n"
            "</head>\n"
            "<body>\n"
            '  <main style="max-width:1200px;margin:0 auto;">\n'
            "    <iframe\n"
            '      id="canvas-embed-frame"\n'
            f'      src="{html_lib.escape(raw_src, quote=True)}"\n'
            f'      title="{html_lib.escape(title, quote=True)}"\n'
            '      width="100%"\n'
            f'      height="{height}"\n'
            '      style="border: 0; border-radius: 8px;"\n'
            f'      loading="{loading}"\n'
            "      allowfullscreen>\n"
            "    </iframe>\n"
            "  </main>\n"
            "</body>\n"
            "</html>\n"
        ).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body_html)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body_html)

    def _maybe_handle_special(self) -> bool:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/__canvas_host__.html":
            self._serve_canvas_host(parsed.query)
            return True
        if parsed.path == "/favicon.ico" and not (self._root_path / "favicon.ico").is_file():
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        return False

    def do_GET(self) -> None:  # noqa: N802
        if self._maybe_handle_special():
            return
        super().do_GET()

    def do_HEAD(self) -> None:  # noqa: N802
        if self._maybe_handle_special():
            return
        super().do_HEAD()


class _ReusableThreadingHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class LocalStaticServer:
    """Ephemeral ``127.0.0.1:0`` static server with Canvas iframe host wrapper."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.port: int = 0
        self.logs: deque[str] = deque(maxlen=500)
        self._log_lock = threading.Lock()
        self._server: _ReusableThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def origin(self) -> str:
        if not self.port:
            raise RuntimeError("LocalStaticServer has not been started")
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> "LocalStaticServer":
        if self._server is not None:
            return self
        handler_cls = functools.partial(
            _QuietStaticHandler,
            directory=str(self.root_dir),
            log_sink=self.logs,
            log_lock=self._log_lock,
        )
        self._server = _ReusableThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        self.port = int(self._server.server_address[1])
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is None:
            return
        srv = self._server
        self._server = None
        srv.shutdown()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None
        srv.server_close()

    def __enter__(self) -> "LocalStaticServer":
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.stop()

    def url_for(
        self,
        filename: str,
        *,
        embed: bool = False,
        params: dict[str, str] | None = None,
        hash_fragment: str = "",
    ) -> str:
        q: dict[str, str] = {}
        if embed:
            q["embed"] = "true"
        if params:
            q.update(params)
        url = f"{self.origin}/{filename.lstrip('/')}"
        if q:
            url = f"{url}?{urllib.parse.urlencode(q)}"
        if hash_fragment:
            frag = hash_fragment if hash_fragment.startswith("#") else f"#{hash_fragment}"
            url = f"{url}{frag}"
        return url

    def canvas_host_url(
        self,
        target_url: str,
        *,
        height: int = 920,
        title: str = "Canvas Embed — MBO College Westpoort",
        loading: str = "lazy",
    ) -> str:
        q = urllib.parse.urlencode(
            {
                "src": target_url,
                "height": str(height),
                "title": title,
                "loading": loading,
            }
        )
        return f"{self.origin}/__canvas_host__.html?{q}"


class DualServerPair:
    """Starts two distinct-port local servers for same-origin AND cross-origin iframe tests."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.app_server = LocalStaticServer(self.root_dir)
        self.host_server = LocalStaticServer(self.root_dir)

    def __enter__(self) -> tuple[LocalStaticServer, LocalStaticServer]:
        self.app_server.start()
        try:
            self.host_server.start()
        except Exception:
            self.app_server.stop()
            raise
        assert self.app_server.port != self.host_server.port, (
            "DualServerPair must bind two distinct ports for real cross-origin SOP testing"
        )
        return self.app_server, self.host_server

    def __exit__(self, *exc: Any) -> None:
        try:
            self.host_server.stop()
        finally:
            self.app_server.stop()


# ---------------------------------------------------------------------------
# 3. TelemetryCollector (Zero Errors & Standalone Packaging Purity)
# ---------------------------------------------------------------------------

@dataclass
class ConsoleRecord:
    type: str
    text: str
    location: str


@dataclass
class HttpErrorRecord:
    url: str
    status: int
    resource_type: str


@dataclass
class RequestFailRecord:
    url: str
    failure: str
    resource_type: str


@dataclass
class DisallowedRequestRecord:
    url: str
    resource_type: str
    reason: str


class TelemetryCollector:
    """Captures console errors, pageerrors, HTTP>=400, failed requests, and packaging violations."""

    def __init__(self, allowed_local_origins: frozenset[str]) -> None:
        self.allowed_local_origins = allowed_local_origins
        self.console_errors: list[ConsoleRecord] = []
        self.console_warnings: list[ConsoleRecord] = []
        self.page_errors: list[str] = []
        self.http_errors: list[HttpErrorRecord] = []
        self.failed_requests: list[RequestFailRecord] = []
        self.disallowed_requests: list[DisallowedRequestRecord] = []
        self.all_requests: list[tuple[str, str]] = []
        self._active: bool = False
        self._page: Page | None = None

    def is_request_allowed(self, url: str, resource_type: str) -> tuple[bool, str]:
        lower = url.lower()
        if lower.startswith(("data:", "about:", "blob:")):
            return True, "inline/browser-internal"

        parsed = urllib.parse.urlsplit(url)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower()
        origin = f"{scheme}://{parsed.netloc}"

        # Tailwind v3 Play CDN (exact host, HTTPS, script only)
        if scheme == "https" and host in ALLOWED_SCRIPT_HOSTS:
            if resource_type == "script":
                return True, "tailwind-cdn-script"
            return False, f"tailwind CDN host requested with unexpected resource_type={resource_type!r}"

        # Optional Google Fonts (stylesheet / font ONLY — never images/audio/scripts)
        if scheme == "https" and host in ALLOWED_FONT_STYLE_HOSTS:
            if resource_type == "stylesheet":
                return True, "google-fonts-stylesheet"
            return False, f"fonts.googleapis.com disallowed for resource_type={resource_type!r}"
        if scheme == "https" and host in ALLOWED_FONT_BINARY_HOSTS:
            if resource_type == "font":
                return True, "google-fonts-binary"
            return False, f"fonts.gstatic.com disallowed for resource_type={resource_type!r}"

        # Active local/app document origins
        if origin in self.allowed_local_origins:
            if resource_type == "document":
                return True, "local-document"
            if parsed.path == "/favicon.ico":
                return True, "implicit-favicon"
            return (
                False,
                f"local non-document asset fetch ({resource_type}) violates 100% standalone HTML",
            )

        return False, f"disallowed external request to {origin or url} ({resource_type})"

    def _on_console(self, msg: Any) -> None:
        if not self._active:
            return
        loc_dict = getattr(msg, "location", None) or {}
        loc = f"{loc_dict.get('url', '')}:{loc_dict.get('lineNumber', '')}" if isinstance(loc_dict, dict) else ""
        rec = ConsoleRecord(type=str(msg.type), text=str(msg.text), location=loc)
        if msg.type == "error":
            self.console_errors.append(rec)
        elif msg.type == "warning":
            self.console_warnings.append(rec)

    def _on_pageerror(self, exc: Any) -> None:
        if not self._active:
            return
        name = str(getattr(exc, "name", "") or "").strip()
        msg = str(getattr(exc, "message", "") or exc).strip()
        text = f"{name}: {msg}" if name and not msg.startswith(name) else msg
        self.page_errors.append(text)

    def _on_request(self, req: Any) -> None:
        if not self._active:
            return
        url = str(req.url)
        rtype = str(req.resource_type)
        self.all_requests.append((url, rtype))
        allowed, reason = self.is_request_allowed(url, rtype)
        if not allowed:
            self.disallowed_requests.append(
                DisallowedRequestRecord(url=url, resource_type=rtype, reason=reason)
            )

    def _on_response(self, resp: Any) -> None:
        if not self._active:
            return
        status = int(resp.status)
        if status >= 400:
            self.http_errors.append(
                HttpErrorRecord(
                    url=str(resp.url),
                    status=status,
                    resource_type=str(resp.request.resource_type),
                )
            )

    def _on_requestfailed(self, req: Any) -> None:
        if not self._active:
            return
        failure = str(getattr(req, "failure", "") or "requestfailed")
        self.failed_requests.append(
            RequestFailRecord(
                url=str(req.url),
                failure=failure,
                resource_type=str(req.resource_type),
            )
        )

    def attach(self, page: Page) -> "TelemetryCollector":
        self._page = page
        self._active = True
        page.on("console", self._on_console)
        page.on("pageerror", self._on_pageerror)
        page.on("request", self._on_request)
        page.on("response", self._on_response)
        page.on("requestfailed", self._on_requestfailed)
        return self

    def stop(self) -> None:
        self._active = False
        if self._page is not None:
            for event_name, handler in (
                ("console", self._on_console),
                ("pageerror", self._on_pageerror),
                ("request", self._on_request),
                ("response", self._on_response),
                ("requestfailed", self._on_requestfailed),
            ):
                with contextlib.suppress(Exception):
                    self._page.remove_listener(event_name, handler)

    def clear(self) -> None:
        self.console_errors.clear()
        self.console_warnings.clear()
        self.page_errors.clear()
        self.http_errors.clear()
        self.failed_requests.clear()
        self.disallowed_requests.clear()
        self.all_requests.clear()

    def has_errors(self) -> bool:
        return bool(
            self.console_errors
            or self.page_errors
            or self.http_errors
            or self.failed_requests
            or self.disallowed_requests
        )

    def format_report(self, label: str = "") -> str:
        header = f"Telemetry violations{f' [{label}]' if label else ''}:"
        lines = [header]
        if self.page_errors:
            lines.append(f"  page_errors ({len(self.page_errors)}):")
            for e in self.page_errors[:8]:
                lines.append(f"    - {e}")
        if self.console_errors:
            lines.append(f"  console_errors ({len(self.console_errors)}):")
            for c in self.console_errors[:8]:
                lines.append(f"    - {c.text} ({c.location})")
        if self.http_errors:
            lines.append(f"  http_errors ({len(self.http_errors)}):")
            for h in self.http_errors[:8]:
                lines.append(f"    - HTTP {h.status} [{h.resource_type}] {h.url}")
        if self.failed_requests:
            lines.append(f"  failed_requests ({len(self.failed_requests)}):")
            for f in self.failed_requests[:8]:
                lines.append(f"    - {f.failure} [{f.resource_type}] {f.url}")
        if self.disallowed_requests:
            lines.append(f"  disallowed_requests ({len(self.disallowed_requests)}):")
            for d in self.disallowed_requests[:8]:
                lines.append(f"    - [{d.resource_type}] {d.url} ({d.reason})")
        return "\n".join(lines)

    def assert_clean(self, label: str = "") -> None:
        if self.has_errors():
            raise AssertionError(self.format_report(label))


# ---------------------------------------------------------------------------
# 4. Browser, Session, Navigation & Media Helpers
# ---------------------------------------------------------------------------

@dataclass
class PageSession:
    context: BrowserContext
    page: Page
    telemetry: TelemetryCollector
    profile: ViewportProfile


def launch_chromium(playwright: Playwright) -> Browser:
    """Launch headless Chromium with realistic autoplay policy (no AudioContext mocks)."""
    return playwright.chromium.launch(headless=True)


_TAILWIND_CDN_CACHE: dict[str, tuple[int, str, bytes]] = {}


def _install_tailwind_live_cache(context: BrowserContext) -> None:
    """Cache https://cdn.tailwindcss.com in memory AFTER the first live HTTPS 200 fetch.

    Preserves 100% genuine Tailwind v3 Play CDN execution on every page while preventing
    transient CDN throttling/stalls across 100+ isolated BrowserContexts.
    """
    def _handle(route: Any) -> None:
        url = route.request.url
        cached = _TAILWIND_CDN_CACHE.get(url)
        if cached is not None:
            status, ctype, body = cached
            route.fulfill(status=status, content_type=ctype, body=body)
            return
        try:
            resp = route.fetch(timeout=20_000)
            body = resp.body()
            ctype = resp.headers.get("content-type", "application/javascript; charset=utf-8")
            if resp.status == 200 and body:
                _TAILWIND_CDN_CACHE[url] = (resp.status, ctype, body)
            route.fulfill(response=resp, body=body)
        except Exception:
            route.continue_()

    context.route("https://cdn.tailwindcss.com/**", _handle)
    context.route("https://cdn.tailwindcss.com", _handle)


@contextlib.contextmanager
def open_session(
    browser: Browser,
    profile: ViewportProfile,
    allowed_local_origins: frozenset[str],
    *,
    default_timeout_ms: int = 12_000,
    install_print_spy_script: bool = False,
) -> Iterator[PageSession]:
    """Open an isolated BrowserContext + Page + TelemetryCollector."""
    context = browser.new_context(
        viewport={"width": profile.width, "height": profile.height},
        has_touch=profile.has_touch,
        is_mobile=profile.is_mobile,
        device_scale_factor=profile.device_scale_factor,
        locale=profile.locale,
        timezone_id=profile.timezone_id,
    )
    context.set_default_timeout(default_timeout_ms)
    context.set_default_navigation_timeout(20_000)
    _install_tailwind_live_cache(context)
    if install_print_spy_script:
        install_print_spy_on_context(context)
    page = context.new_page()
    telemetry = TelemetryCollector(allowed_local_origins).attach(page)
    try:
        yield PageSession(context=context, page=page, telemetry=telemetry, profile=profile)
    finally:
        telemetry.stop()
        with contextlib.suppress(Exception):
            context.close()


PRINT_SPY_JS = """
(() => {
  if (typeof window.__e2ePrintCalls !== 'number') {
    window.__e2ePrintCalls = 0;
  }
  window.__printCalls = window.__e2ePrintCalls;
  window.print = function () {
    window.__e2ePrintCalls = (window.__e2ePrintCalls || 0) + 1;
    window.__printCalls = window.__e2ePrintCalls;
  };
})();
"""


def install_print_spy_on_context(context: BrowserContext) -> None:
    """Register print spy init script on context (applies to main document AND all iframes)."""
    context.add_init_script(PRINT_SPY_JS)


def wait_for_page_ready(target: Page | Frame, *, timeout_ms: int = 12_000) -> None:
    """Wait for document complete + Tailwind CDN JIT compilation (if present) + 2x RAF."""
    target.wait_for_function(
        """() => {
            if (document.readyState !== 'complete') return false;
            const hasTw = !!document.querySelector('script[src*="cdn.tailwindcss.com"]');
            if (!hasTw) return true;
            if (typeof window.tailwind === 'undefined') return false;
            const styles = Array.from(document.querySelectorAll('style'));
            return styles.some(s => (s.textContent || '').includes('--tw-'));
        }""",
        timeout=timeout_ms,
    )
    target.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )


def settle_frames(target: Page | Frame) -> None:
    """Await 2 animation frames for layout/SVG repaint settlement."""
    target.evaluate(
        "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))"
    )


def goto_and_wait(
    session: PageSession,
    url: str,
    *,
    expect_status: int = 200,
    wait_ready: bool = True,
) -> Response:
    resp = session.page.goto(url, wait_until="load")
    assert resp is not None, f"Navigation to {url} returned no HTTP response"
    assert resp.status == expect_status, (
        f"Expected HTTP {expect_status} for {url}, got HTTP {resp.status}"
    )
    if wait_ready:
        wait_for_page_ready(session.page)
    return resp


def open_in_canvas_iframe(
    session: PageSession,
    target_url: str,
    *,
    host_server: LocalStaticServer,
    height: int = 920,
    title: str = "Canvas Embed — MBO College Westpoort",
    wait_ready: bool = True,
) -> Frame:
    """Load ``target_url`` inside ``host_server``'s canonical Canvas ``<iframe>`` wrapper."""
    host_url = host_server.canvas_host_url(target_url, height=height, title=title)
    resp = session.page.goto(host_url, wait_until="load")
    assert resp is not None and resp.status == 200, (
        f"Canvas host wrapper failed for {target_url}: status={getattr(resp, 'status', None)}"
    )
    iframe_loc = session.page.locator("#canvas-embed-frame")
    iframe_loc.wait_for(state="visible", timeout=10_000)
    iframe_handle = iframe_loc.element_handle(timeout=10_000)
    assert iframe_handle is not None, "#canvas-embed-frame handle not found"
    frame = iframe_handle.content_frame()
    assert frame is not None, "#canvas-embed-frame content_frame() returned None"

    # Wait until iframe navigates off about:blank and finishes loading
    deadline = time.monotonic() + 10.0
    while frame.url in ("", "about:blank") and time.monotonic() < deadline:
        time.sleep(0.05)
    frame.wait_for_load_state("load", timeout=10_000)
    if wait_ready:
        wait_for_page_ready(frame)
    return frame


@contextlib.contextmanager
def emulate_print(page: Page) -> Iterator[None]:
    """Emulate CSS ``@media print`` and restore ``screen`` on exit."""
    page.emulate_media(media="print")
    settle_frames(page)
    try:
        yield
    finally:
        with contextlib.suppress(Exception):
            page.emulate_media(media="screen")
            settle_frames(page)


def activate(locator: Locator, profile: ViewportProfile) -> None:
    """Real user click/tap activation — NEVER passes ``force=True``.

    Handles Chromium's SVG quirk where strictly vertical/horizontal stroked ``<line>``
    elements (e.g. ``stroke="transparent" stroke-width="48"``) report a 0-px axis in
    ``getBoundingClientRect()`` despite having a large real SVG stroke hit zone: for
    those genuinely visible SVG stroke targets, dispatches a real pointer click/tap at
    the computed viewport coordinates (including any parent iframe offset).
    """
    svg_stroke_center = None
    with contextlib.suppress(Exception):
        svg_stroke_center = locator.evaluate(
            """(el) => {
              if (!(el instanceof SVGElement)) return null;
              let cur = el;
              while (cur && cur.nodeType === 1) {
                const cs = window.getComputedStyle(cur);
                if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) <= 0.01) {
                  return null;
                }
                cur = cur.parentElement;
              }
              const r = el.getBoundingClientRect();
              if (r.width > 0.5 && r.height > 0.5) return null;
              const shapes = [el, ...el.querySelectorAll('line, path, polyline')];
              for (const s of shapes) {
                const scs = window.getComputedStyle(s);
                const sw = parseFloat(scs.strokeWidth) || parseFloat(s.getAttribute('stroke-width') || '0') || 0;
                if (scs.stroke !== 'none' && sw > 0) {
                  el.scrollIntoView({ block: 'center', inline: 'center' });
                  const nr = el.getBoundingClientRect();
                  return { cx: nr.left + nr.width / 2, cy: nr.top + nr.height / 2 };
                }
              }
              return null;
            }"""
        )

    if svg_stroke_center is not None:
        page = locator.page
        offset_x = 0.0
        offset_y = 0.0
        # Determine whether locator belongs to a child iframe by matching frame URL/handle
        with contextlib.suppress(Exception):
            eh = locator.element_handle(timeout=2_000)
            if eh is not None:
                owner_frame = eh.owner_frame()
                if owner_frame is not None and owner_frame != page.main_frame:
                    fbox = owner_frame.frame_element().bounding_box()
                    if fbox is not None:
                        offset_x = float(fbox["x"])
                        offset_y = float(fbox["y"])
        abs_x = offset_x + float(svg_stroke_center["cx"])
        abs_y = offset_y + float(svg_stroke_center["cy"])
        if profile.has_touch:
            page.touchscreen.tap(abs_x, abs_y)
        else:
            page.mouse.click(abs_x, abs_y)
        return

    locator.scroll_into_view_if_needed()
    if profile.has_touch:
        locator.tap()
    else:
        locator.click()


def capture_screenshot(page: Page, path: Path, *, full_page: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path), full_page=full_page)
    return path


def maybe_capture_screenshot(
    ctx: RunContext,
    page: Page,
    filename: str,
    *,
    full_page: bool = True,
) -> Path | None:
    if ctx.screenshots_dir is None:
        return None
    return capture_screenshot(page, ctx.screenshots_dir / filename, full_page=full_page)


# ---------------------------------------------------------------------------
# 5. Bulletproof Dual-Geometry SVG <text> Overlap Audit
# ---------------------------------------------------------------------------

@dataclass
class SvgTextCollision:
    svg_index: int
    svg_id: str
    a_text: str
    b_text: str
    a_id: str
    b_id: str
    a_tag: str
    b_tag: str
    overlap_width_px: float
    overlap_height_px: float
    overlap_area_px: float
    overlap_area_svg: float
    methods: list[str]


@dataclass
class SvgClippedLabel:
    svg_index: int
    svg_id: str
    text: str
    el_id: str
    overflow_px: float


@dataclass
class SvgAuditReport:
    svg_count: int
    checked_text_boxes: int
    collisions: list[SvgTextCollision]
    clipped_labels: list[SvgClippedLabel]


SVG_OVERLAP_AUDIT_JS = """
({ tolPx, minAreaPx, clipTolPx, rootSelector }) => {
  const isContainerVisible = (el) => {
    if (!el || el.closest('defs, clipPath, mask, pattern, symbol, marker')) return false;
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const cs = window.getComputedStyle(cur);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
      const op = parseFloat(cs.opacity);
      if (!Number.isNaN(op) && op <= 0.01) return false;
      cur = cur.parentElement;
    }
    const r = el.getBoundingClientRect();
    return r.width > 0.5 && r.height > 0.5;
  };

  const isTextVisible = (el) => {
    if (!isContainerVisible(el)) return false;
    const selfCs = window.getComputedStyle(el);
    const fillNone = selfCs.fill === 'none' || selfCs.fill === 'rgba(0, 0, 0, 0)';
    const strokeNone = selfCs.stroke === 'none' || selfCs.stroke === 'rgba(0, 0, 0, 0)';
    return !(fillNone && strokeNone);
  };

  const hasDirectNonWsText = (el) => {
    for (const node of el.childNodes) {
      if (node.nodeType === Node.TEXT_NODE && node.textContent.trim().length > 0) return true;
    }
    return false;
  };

  const transformedSvgBBox = (svg, el) => {
    try {
      const bb = el.getBBox();
      if (!bb || bb.width <= 0 || bb.height <= 0) return null;
      const svgCtm = svg.getScreenCTM();
      const elCtm = el.getScreenCTM();
      if (!svgCtm || !elCtm) {
        return { left: bb.x, top: bb.y, right: bb.x + bb.width, bottom: bb.y + bb.height, width: bb.width, height: bb.height };
      }
      const m = svgCtm.inverse().multiply(elCtm);
      const pts = [
        new DOMPoint(bb.x, bb.y).matrixTransform(m),
        new DOMPoint(bb.x + bb.width, bb.y).matrixTransform(m),
        new DOMPoint(bb.x, bb.y + bb.height).matrixTransform(m),
        new DOMPoint(bb.x + bb.width, bb.y + bb.height).matrixTransform(m),
      ];
      const xs = pts.map(p => p.x);
      const ys = pts.map(p => p.y);
      const left = Math.min(...xs), right = Math.max(...xs);
      const top = Math.min(...ys), bottom = Math.max(...ys);
      return { left, top, right, bottom, width: right - left, height: bottom - top };
    } catch {
      return null;
    }
  };

  const shrinkBox = (b, tol) => {
    const tx = Math.min(tol, b.width * 0.2);
    const ty = Math.min(tol, b.height * 0.2);
    return { left: b.left + tx, right: b.right - tx, top: b.top + ty, bottom: b.bottom - ty };
  };

  const intersect = (a, b, tol) => {
    const sa = shrinkBox(a, tol);
    const sb = shrinkBox(b, tol);
    const w = Math.min(sa.right, sb.right) - Math.max(sa.left, sb.left);
    const h = Math.min(sa.bottom, sb.bottom) - Math.max(sa.top, sb.top);
    if (w <= 0 || h <= 0) return { hit: false, w: 0, h: 0, area: 0 };
    return { hit: true, w, h, area: w * h };
  };

  const root = rootSelector ? document.querySelector(rootSelector) : document;
  if (!root) {
    return { svgCount: 0, checkedTextBoxes: 0, collisions: [], clippedLabels: [] };
  }

  const svgs = Array.from(root.querySelectorAll('svg'));
  const collisions = [];
  const clippedLabels = [];
  let visibleSvgCount = 0;
  let checkedTextBoxes = 0;

  svgs.forEach((svg, svgIndex) => {
    if (svg.parentElement && svg.parentElement.closest('svg')) return;
    if (!isContainerVisible(svg)) return;
    visibleSvgCount++;
    const svgRect = svg.getBoundingClientRect();
    const svgId = svg.id || '';
    const vb = svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width > 0
      ? svg.viewBox.baseVal : null;
    const svgUnitsPerPx = vb && svgRect.width > 0 ? (vb.width / svgRect.width) : 1.0;
    const tolSvg = tolPx * svgUnitsPerPx;
    const minAreaSvg = minAreaPx * svgUnitsPerPx * svgUnitsPerPx;

    const boxes = [];
    const textEls = Array.from(svg.querySelectorAll('text'));
    for (const textEl of textEls) {
      if (!isTextVisible(textEl)) continue;
      if ((textEl.textContent || '').trim().length === 0) continue;

      const fontSize = parseFloat(window.getComputedStyle(textEl).fontSize) || 12;
      const leafTspans = Array.from(textEl.querySelectorAll('tspan')).filter(
        ts => isTextVisible(ts) && (ts.textContent || '').trim().length > 0 && ts.querySelectorAll('tspan').length === 0
      );

      const hasRepositionedTspan = leafTspans.some(ts =>
        ts.hasAttribute('x')
        || ts.hasAttribute('y')
        || parseFloat(ts.getAttribute('dx') || '0') < -0.5
        || Math.abs(parseFloat(ts.getAttribute('dy') || '0')) >= fontSize * 0.5
      );
      const useTspans = leafTspans.length >= 2 && !hasDirectNonWsText(textEl) && hasRepositionedTspan;

      const targets = useTspans ? leafTspans : [textEl];
      for (const node of targets) {
        const txt = (node.textContent || '').replace(/\\s+/g, ' ').trim();
        if (!txt) continue;
        const r = node.getBoundingClientRect();
        if (r.width <= 0.5 || r.height <= 0.5) continue;
        const rectBox = { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height };
        const svgBox = transformedSvgBBox(svg, node);
        boxes.push({
          el: node,
          id: node.id || textEl.id || '',
          tag: node.tagName.toLowerCase(),
          text: txt,
          rect: rectBox,
          bbox: svgBox,
        });
        checkedTextBoxes++;

        const over = Math.max(
          svgRect.left - r.left,
          r.right - svgRect.right,
          svgRect.top - r.top,
          r.bottom - svgRect.bottom,
          0
        );
        if (over > clipTolPx) {
          clippedLabels.push({
            svgIndex,
            svgId,
            text: txt,
            elId: node.id || textEl.id || '',
            overflowPx: Math.round(over * 100) / 100,
          });
        }
      }
    }

    for (let i = 0; i < boxes.length; i++) {
      for (let j = i + 1; j < boxes.length; j++) {
        const a = boxes[i];
        const b = boxes[j];
        if (a.el.contains(b.el) || b.el.contains(a.el)) continue;

        const rectHit = intersect(a.rect, b.rect, tolPx);
        const rectCollides = rectHit.hit && rectHit.area >= minAreaPx;

        let bboxHit = { hit: false, w: 0, h: 0, area: 0 };
        let bboxCollides = false;
        if (a.bbox && b.bbox) {
          bboxHit = intersect(a.bbox, b.bbox, tolSvg);
          bboxCollides = bboxHit.hit && bboxHit.area >= minAreaSvg;
        }

        if (rectCollides || bboxCollides) {
          const methods = [];
          if (rectCollides) methods.push('rect');
          if (bboxCollides) methods.push('bbox');
          collisions.push({
            svgIndex,
            svgId,
            aText: a.text,
            bText: b.text,
            aId: a.id,
            bId: b.id,
            aTag: a.tag,
            bTag: b.tag,
            overlapWidthPx: Math.round(rectHit.w * 100) / 100,
            overlapHeightPx: Math.round(rectHit.h * 100) / 100,
            overlapAreaPx: Math.round(rectHit.area * 100) / 100,
            overlapAreaSvg: Math.round(bboxHit.area * 100) / 100,
            methods,
          });
        }
      }
    }
  });

  return { svgCount: visibleSvgCount, checkedTextBoxes, collisions, clippedLabels };
}
"""


def audit_svg_text_overlaps(
    target: Page | Frame,
    *,
    root_selector: str | None = None,
    tol_px: float = 1.5,
    min_area_px: float = 4.0,
    clip_tolerance_px: float = 6.0,
) -> SvgAuditReport:
    raw = target.evaluate(
        SVG_OVERLAP_AUDIT_JS,
        {
            "tolPx": tol_px,
            "minAreaPx": min_area_px,
            "clipTolPx": clip_tolerance_px,
            "rootSelector": root_selector,
        },
    )
    collisions = [
        SvgTextCollision(
            svg_index=c["svgIndex"],
            svg_id=c["svgId"],
            a_text=c["aText"],
            b_text=c["bText"],
            a_id=c["aId"],
            b_id=c["bId"],
            a_tag=c["aTag"],
            b_tag=c["bTag"],
            overlap_width_px=float(c["overlapWidthPx"]),
            overlap_height_px=float(c["overlapHeightPx"]),
            overlap_area_px=float(c["overlapAreaPx"]),
            overlap_area_svg=float(c["overlapAreaSvg"]),
            methods=list(c["methods"]),
        )
        for c in raw["collisions"]
    ]
    clipped = [
        SvgClippedLabel(
            svg_index=cl["svgIndex"],
            svg_id=cl["svgId"],
            text=cl["text"],
            el_id=cl["elId"],
            overflow_px=float(cl["overflowPx"]),
        )
        for cl in raw["clippedLabels"]
    ]
    return SvgAuditReport(
        svg_count=int(raw["svgCount"]),
        checked_text_boxes=int(raw["checkedTextBoxes"]),
        collisions=collisions,
        clipped_labels=clipped,
    )


def assert_no_svg_text_overlaps(
    target: Page | Frame,
    *,
    root_selector: str | None = None,
    label: str = "",
    tol_px: float = 1.5,
    min_area_px: float = 4.0,
    clip_tolerance_px: float = 6.0,
    fail_on_clip: bool = False,
) -> SvgAuditReport:
    report = audit_svg_text_overlaps(
        target,
        root_selector=root_selector,
        tol_px=tol_px,
        min_area_px=min_area_px,
        clip_tolerance_px=clip_tolerance_px,
    )
    errs: list[str] = []
    if report.collisions:
        errs.append(f"Detected {len(report.collisions)} SVG <text> overlap(s){f' [{label}]' if label else ''}:")
        for c in report.collisions[:10]:
            errs.append(
                f"  - SVG#{c.svg_index}({c.svg_id}): <{c.a_tag}#{c.a_id}> {c.a_text!r} "
                f"overlaps <{c.b_tag}#{c.b_id}> {c.b_text!r} "
                f"({c.overlap_width_px}x{c.overlap_height_px}px, area={c.overlap_area_px}px^2, "
                f"svgArea={c.overlap_area_svg}, methods={c.methods})"
            )
    if fail_on_clip and report.clipped_labels:
        errs.append(f"Detected {len(report.clipped_labels)} clipped SVG label(s){f' [{label}]' if label else ''}:")
        for cl in report.clipped_labels[:8]:
            errs.append(
                f"  - SVG#{cl.svg_index}({cl.svg_id}): {cl.text!r} (#{cl.el_id}) overflows by {cl.overflow_px}px"
            )
    if errs:
        raise AssertionError("\n".join(errs))
    return report


# ---------------------------------------------------------------------------
# 6. Stroke-Aware Touch Target Audit (>= 44x44 CSS px)
# ---------------------------------------------------------------------------

@dataclass
class TouchTargetViolation:
    tag: str
    el_id: str
    aria_label: str
    text: str
    width_px: float
    height_px: float
    is_svg: bool


@dataclass
class TouchTargetReport:
    checked_count: int
    violations: list[TouchTargetViolation]


TOUCH_TARGET_AUDIT_JS = """
({ minPx, tolerancePx, rootSelector }) => {
  const threshold = minPx - tolerancePx;
  const selector = [
    'button',
    'a[href]',
    'input:not([type="hidden"])',
    'select',
    'textarea',
    '[role="button"]',
    '[role="tab"]',
    '[data-interactive="true"]',
    '[data-hub-launch]',
    '[data-hub-back]',
    'summary',
  ].join(', ');

  const isVisible = (el) => {
    if (!el || el.closest('defs, clipPath, mask, pattern, symbol, marker')) return false;
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const cs = window.getComputedStyle(cur);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
      const op = parseFloat(cs.opacity);
      if (!Number.isNaN(op) && op <= 0.01) return false;
      cur = cur.parentElement;
    }
    return true;
  };

  const isDisabled = (el) => {
    if (el.disabled === true) return true;
    if (el.getAttribute('aria-disabled') === 'true') return true;
    return false;
  };

  const measureSvgEffectiveRect = (el) => {
    const shapes = [];
    const shapeSelector = 'line, path, polyline, polygon, circle, ellipse, rect';
    if (el.matches && el.matches(shapeSelector)) shapes.push(el);
    shapes.push(...el.querySelectorAll(shapeSelector));

    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
    const expandBox = (b) => {
      if (b.right - b.left <= 0 && b.bottom - b.top <= 0) return;
      left = Math.min(left, b.left);
      top = Math.min(top, b.top);
      right = Math.max(right, b.right);
      bottom = Math.max(bottom, b.bottom);
    };

    const baseRect = el.getBoundingClientRect();
    if (baseRect.width > 0 || baseRect.height > 0) {
      expandBox(baseRect);
    }

    for (const shape of shapes) {
      const cs = window.getComputedStyle(shape);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.pointerEvents === 'none') continue;
      const sr = shape.getBoundingClientRect();
      let sLeft = sr.left, sTop = sr.top, sRight = sr.right, sBottom = sr.bottom;
      const sw = parseFloat(cs.strokeWidth) || parseFloat(shape.getAttribute('stroke-width') || '0') || 0;
      // Note: stroke="transparent" computes to "rgba(0, 0, 0, 0)" and IS hit-testable in SVG;
      // only stroke === "none" has no stroke hit area.
      if (cs.stroke !== 'none' && sw > 0) {
        let scaleX = 1, scaleY = 1;
        try {
          const ctm = shape.getScreenCTM();
          if (ctm) {
            scaleX = Math.hypot(ctm.a, ctm.b) || 1;
            scaleY = Math.hypot(ctm.c, ctm.d) || 1;
          }
        } catch {}
        const halfX = (sw * scaleX) / 2;
        const halfY = (sw * scaleY) / 2;
        sLeft -= halfX;
        sRight += halfX;
        sTop -= halfY;
        sBottom += halfY;
      }
      expandBox({ left: sLeft, top: sTop, right: sRight, bottom: sBottom });
    }

    if (!Number.isFinite(left) || !Number.isFinite(top)) {
      return { width: baseRect.width, height: baseRect.height };
    }
    return { width: right - left, height: bottom - top };
  };

  const root = rootSelector ? document.querySelector(rootSelector) : document;
  if (!root) return { checkedCount: 0, violations: [] };

  const allMatches = Array.from(root.querySelectorAll(selector));
  const matchSet = new Set(allMatches);
  let checkedCount = 0;
  const violations = [];

  for (const el of allMatches) {
    if (!isVisible(el) || isDisabled(el)) continue;

    // Avoid double-auditing inner decorative element strictly inside another matched interactive ancestor
    let ancestorMatched = false;
    let p = el.parentElement;
    while (p) {
      if (matchSet.has(p)) {
        ancestorMatched = true;
        break;
      }
      p = p.parentElement;
    }
    const isDistinctNativeControl = ['BUTTON', 'INPUT', 'SELECT', 'TEXTAREA', 'A'].includes(el.tagName);
    if (ancestorMatched && el.getAttribute('data-interactive') !== 'true' && !isDistinctNativeControl) {
      continue;
    }

    const isSvg = el instanceof SVGElement;
    let width = 0, height = 0;

    if (isSvg) {
      const m = measureSvgEffectiveRect(el);
      width = m.width;
      height = m.height;
    } else {
      const r = el.getBoundingClientRect();
      width = r.width;
      height = r.height;

      // Checkbox / radio expands to visible associated <label>
      if (el.tagName === 'INPUT' && (el.type === 'checkbox' || el.type === 'radio')) {
        let lbl = el.closest('label');
        if (!lbl && el.id) {
          lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
        }
        if (lbl && isVisible(lbl)) {
          const lr = lbl.getBoundingClientRect();
          width = Math.max(width, lr.width);
          height = Math.max(height, lr.height);
        }
      }
    }

    if (width <= 0.5 && height <= 0.5) continue;
    checkedCount++;

    if (width < threshold || height < threshold) {
      violations.push({
        tag: el.tagName.toLowerCase(),
        elId: el.id || '',
        ariaLabel: el.getAttribute('aria-label') || '',
        text: (el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 60),
        widthPx: Math.round(width * 100) / 100,
        heightPx: Math.round(height * 100) / 100,
        isSvg,
      });
    }
  }

  return { checkedCount, violations };
}
"""


def audit_touch_targets(
    target: Page | Frame,
    *,
    root_selector: str | None = None,
    min_px: float = 44.0,
    tolerance_px: float = 0.5,
) -> TouchTargetReport:
    raw = target.evaluate(
        TOUCH_TARGET_AUDIT_JS,
        {"minPx": min_px, "tolerancePx": tolerance_px, "rootSelector": root_selector},
    )
    return TouchTargetReport(
        checked_count=int(raw["checkedCount"]),
        violations=[
            TouchTargetViolation(
                tag=v["tag"],
                el_id=v["elId"],
                aria_label=v["ariaLabel"],
                text=v["text"],
                width_px=float(v["widthPx"]),
                height_px=float(v["heightPx"]),
                is_svg=bool(v["isSvg"]),
            )
            for v in raw["violations"]
        ],
    )


def assert_touch_targets(
    target: Page | Frame,
    *,
    root_selector: str | None = None,
    min_px: float = 44.0,
    tolerance_px: float = 0.5,
    label: str = "",
) -> TouchTargetReport:
    report = audit_touch_targets(
        target, root_selector=root_selector, min_px=min_px, tolerance_px=tolerance_px
    )
    if report.violations:
        lines = [
            f"Touch target audit failed{f' [{label}]' if label else ''}: "
            f"{len(report.violations)}/{report.checked_count} control(s) smaller than {min_px - tolerance_px:.1f}px:"
        ]
        for v in report.violations[:12]:
            kind = "SVG" if v.is_svg else "HTML"
            lines.append(
                f"  - [{kind}] <{v.tag}#{v.el_id}> {v.width_px}x{v.height_px}px "
                f"aria={v.aria_label!r} text={v.text!r}"
            )
        raise AssertionError("\n".join(lines))
    return report


# ---------------------------------------------------------------------------
# 7. Logo, Branding, Overflow, Duplicate IDs, Embed & Locked Standalone Audits
# ---------------------------------------------------------------------------

@dataclass
class LogoAuditReport:
    visible_logo_count: int
    total_img_count: int
    issues: list[str]


def audit_rocva_logo(
    target: Page | Frame,
    *,
    root_selector: str | None = None,
    min_logo_count: int = 1,
    require_exact_alt: bool = False,
) -> LogoAuditReport:
    raw = target.evaluate(
        """({ rootSelector }) => {
          const isVisible = (el) => {
            let cur = el;
            while (cur && cur.nodeType === 1) {
              const cs = window.getComputedStyle(cur);
              if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) <= 0.01) return false;
              cur = cur.parentElement;
            }
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
          };
          const root = rootSelector ? document.querySelector(rootSelector) : document;
          if (!root) return { logos: [], allImgs: [] };
          const logos = Array.from(root.querySelectorAll('img[data-role="school-logo"]')).map(img => {
            const r = img.getBoundingClientRect();
            return {
              visible: isVisible(img),
              src: img.getAttribute('src') || '',
              complete: img.complete,
              naturalWidth: img.naturalWidth,
              naturalHeight: img.naturalHeight,
              width: r.width,
              height: r.height,
              alt: img.getAttribute('alt') || '',
            };
          });
          const allImgs = Array.from(root.querySelectorAll('img')).map(img => ({
            visible: isVisible(img),
            src: img.getAttribute('src') || '',
            complete: img.complete,
            naturalWidth: img.naturalWidth,
            naturalHeight: img.naturalHeight,
          }));
          return { logos, allImgs };
        }""",
        {"rootSelector": root_selector},
    )

    issues: list[str] = []
    visible_logos = [lg for lg in raw["logos"] if lg["visible"]]
    if len(visible_logos) < min_logo_count:
        issues.append(
            f"Expected >= {min_logo_count} visible img[data-role='school-logo'], found {len(visible_logos)}"
        )

    for idx, lg in enumerate(visible_logos):
        if not lg["src"].startswith("data:image/png;base64,"):
            issues.append(f"school-logo[{idx}] src is not inline data:image/png;base64,: {lg['src'][:60]!r}")
        if not lg["complete"]:
            issues.append(f"school-logo[{idx}] not complete")
        if lg["naturalWidth"] != LOGO_NATURAL_WIDTH or lg["naturalHeight"] != LOGO_NATURAL_HEIGHT:
            issues.append(
                f"school-logo[{idx}] natural dimensions {lg['naturalWidth']}x{lg['naturalHeight']} "
                f"!= expected {LOGO_NATURAL_WIDTH}x{LOGO_NATURAL_HEIGHT}"
            )
        if lg["height"] < LOGO_MIN_RENDERED_HEIGHT_PX:
            issues.append(
                f"school-logo[{idx}] rendered height {lg['height']:.1f}px < {LOGO_MIN_RENDERED_HEIGHT_PX}px"
            )
        if lg["height"] > 0:
            ratio = lg["width"] / lg["height"]
            if abs(ratio - LOGO_ASPECT_RATIO) > LOGO_ASPECT_TOLERANCE:
                issues.append(
                    f"school-logo[{idx}] rendered aspect ratio {ratio:.3f} outside "
                    f"2.0 +/- {LOGO_ASPECT_TOLERANCE}"
                )
        alt = lg["alt"]
        if require_exact_alt:
            if alt != LOGO_EXACT_ALT:
                issues.append(f"school-logo[{idx}] alt {alt!r} != {LOGO_EXACT_ALT!r}")
        else:
            for tok in LOGO_ALT_REQUIRED_TOKENS:
                if tok not in alt:
                    issues.append(f"school-logo[{idx}] alt {alt!r} missing required token {tok!r}")

    for idx, img in enumerate(raw["allImgs"]):
        src = img["src"]
        if not src.startswith("data:image/"):
            issues.append(f"img[{idx}] uses non-data-URI src: {src[:80]!r}")
        if img["visible"] and (not img["complete"] or img["naturalWidth"] == 0):
            issues.append(f"img[{idx}] is broken (complete={img['complete']}, naturalWidth={img['naturalWidth']})")

    return LogoAuditReport(
        visible_logo_count=len(visible_logos),
        total_img_count=len(raw["allImgs"]),
        issues=issues,
    )


def assert_rocva_logo(
    target: Page | Frame,
    *,
    root_selector: str | None = None,
    min_logo_count: int = 1,
    require_exact_alt: bool = False,
    label: str = "",
) -> LogoAuditReport:
    report = audit_rocva_logo(
        target,
        root_selector=root_selector,
        min_logo_count=min_logo_count,
        require_exact_alt=require_exact_alt,
    )
    if report.issues:
        msg = f"ROCvA logo audit failed{f' [{label}]' if label else ''}:\n" + "\n".join(
            f"  - {i}" for i in report.issues
        )
        raise AssertionError(msg)
    return report


@dataclass
class BrandingAuditReport:
    tailwind_loaded: bool
    body_bg: str
    body_color: str
    has_rocva_red: bool
    has_antraciet: bool
    has_canvas_bg: bool
    has_institution_copy: bool
    external_media_count: int
    issues: list[str]


def audit_branding(target: Page | Frame) -> BrandingAuditReport:
    raw = target.evaluate(
        """() => {
          const tailwindLoaded = typeof window.tailwind !== 'undefined'
            && Array.from(document.querySelectorAll('style')).some(s => (s.textContent || '').includes('--tw-'));
          const bodyCs = window.getComputedStyle(document.body);
          const bodyBg = bodyCs.backgroundColor;
          const bodyColor = bodyCs.color;

          const RED = 'rgb(237, 26, 59)';
          const ANTR = 'rgb(27, 25, 24)';
          const BG = 'rgb(244, 245, 247)';

          let hasRed = false;
          let hasAntr = bodyColor === ANTR;
          let hasBg = bodyBg === BG;

          const els = document.querySelectorAll('*');
          for (const el of els) {
            if (hasRed && hasAntr && hasBg) break;
            const cs = window.getComputedStyle(el);
            if (cs.display === 'none' || cs.visibility === 'hidden') continue;
            const vals = [
              cs.backgroundColor, cs.color,
              cs.borderTopColor, cs.borderBottomColor, cs.borderLeftColor, cs.borderRightColor,
              cs.fill, cs.stroke,
            ];
            if (!hasRed && vals.includes(RED)) hasRed = true;
            if (!hasAntr && vals.includes(ANTR)) hasAntr = true;
            if (!hasBg && vals.includes(BG)) hasBg = true;
          }

          const bodyText = document.body.innerText || '';
          const hasWestpoort = bodyText.includes('MBO College Westpoort');
          const hasRocva = bodyText.includes('ROC van Amsterdam');

          const mediaEls = Array.from(document.querySelectorAll('audio, video, source'));
          const externalMedia = mediaEls.filter(el => {
            const s = (el.getAttribute('src') || '').trim();
            return s.length > 0 && !s.startsWith('data:');
          });

          return {
            tailwindLoaded,
            bodyBg,
            bodyColor,
            hasRed,
            hasAntr,
            hasBg,
            hasWestpoort,
            hasRocva,
            externalMediaCount: externalMedia.length,
          };
        }"""
    )

    issues: list[str] = []
    if not raw["tailwindLoaded"]:
        issues.append("Tailwind v3 Play CDN not loaded or no compiled --tw- styles present")
    if raw["bodyBg"] != "rgb(244, 245, 247)":
        issues.append(f"Body backgroundColor {raw['bodyBg']!r} != 'rgb(244, 245, 247)' (#F4F5F7)")
    if not raw["hasRed"]:
        issues.append("ROCvA accent red #ED1A3B (rgb(237, 26, 59)) not rendered on any visible element")
    if not raw["hasAntr"]:
        issues.append("Antraciet #1B1918 (rgb(27, 25, 24)) not rendered on body/visible elements")
    if not (raw["hasWestpoort"] and raw["hasRocva"]):
        issues.append(
            f"Missing institution branding copy (Westpoort={raw['hasWestpoort']}, ROCvA={raw['hasRocva']})"
        )
    if raw["externalMediaCount"] > 0:
        issues.append(f"Found {raw['externalMediaCount']} external <audio>/<video>/<source> element(s)")

    return BrandingAuditReport(
        tailwind_loaded=bool(raw["tailwindLoaded"]),
        body_bg=str(raw["bodyBg"]),
        body_color=str(raw["bodyColor"]),
        has_rocva_red=bool(raw["hasRed"]),
        has_antraciet=bool(raw["hasAntr"]),
        has_canvas_bg=bool(raw["hasBg"]),
        has_institution_copy=bool(raw["hasWestpoort"] and raw["hasRocva"]),
        external_media_count=int(raw["externalMediaCount"]),
        issues=issues,
    )


def assert_branding(target: Page | Frame, *, label: str = "") -> BrandingAuditReport:
    report = audit_branding(target)
    if report.issues:
        msg = f"Branding audit failed{f' [{label}]' if label else ''}:\n" + "\n".join(
            f"  - {i}" for i in report.issues
        )
        raise AssertionError(msg)
    return report


@dataclass
class OverflowReport:
    client_width: float
    doc_scroll_width: float
    body_scroll_width: float
    has_overflow: bool
    offenders: list[dict[str, Any]]


def audit_horizontal_overflow(
    target: Page | Frame, *, tolerance_px: float = 1.0
) -> OverflowReport:
    raw = target.evaluate(
        """({ tol }) => {
          const clientWidth = document.documentElement.clientWidth;
          const docScrollWidth = document.documentElement.scrollWidth;
          const bodyScrollWidth = document.body ? document.body.scrollWidth : 0;
          const hasOverflow = Math.max(docScrollWidth, bodyScrollWidth) > clientWidth + tol;
          const offenders = [];
          if (hasOverflow) {
            const all = document.querySelectorAll('*');
            for (const el of all) {
              const cs = window.getComputedStyle(el);
              if (cs.display === 'none' || cs.visibility === 'hidden') continue;
              const r = el.getBoundingClientRect();
              if (r.width <= 0 || r.height <= 0) continue;
              if (r.right > clientWidth + tol) {
                offenders.push({
                  tag: el.tagName.toLowerCase(),
                  id: el.id || '',
                  cls: String(el.className || '').slice(0, 60),
                  right: Math.round(r.right * 10) / 10,
                  width: Math.round(r.width * 10) / 10,
                });
              }
            }
            offenders.sort((a, b) => b.right - a.right);
          }
          return { clientWidth, docScrollWidth, bodyScrollWidth, hasOverflow, offenders: offenders.slice(0, 5) };
        }""",
        {"tol": tolerance_px},
    )
    return OverflowReport(
        client_width=float(raw["clientWidth"]),
        doc_scroll_width=float(raw["docScrollWidth"]),
        body_scroll_width=float(raw["bodyScrollWidth"]),
        has_overflow=bool(raw["hasOverflow"]),
        offenders=list(raw["offenders"]),
    )


def assert_no_horizontal_overflow(
    target: Page | Frame, *, tolerance_px: float = 1.0, label: str = ""
) -> OverflowReport:
    report = audit_horizontal_overflow(target, tolerance_px=tolerance_px)
    if report.has_overflow:
        off = ", ".join(
            f"<{o['tag']}#{o['id']}>(right={o['right']}px,w={o['width']}px)"
            for o in report.offenders
        )
        raise AssertionError(
            f"Horizontal overflow{f' [{label}]' if label else ''}: "
            f"scrollWidth={max(report.doc_scroll_width, report.body_scroll_width)}px > "
            f"clientWidth={report.client_width}px (offenders: {off or 'unknown'})"
        )
    return report


@dataclass
class DuplicateIdReport:
    total_ids: int
    duplicates: dict[str, int]


def audit_duplicate_ids(target: Page | Frame) -> DuplicateIdReport:
    raw = target.evaluate(
        """() => {
          const els = document.querySelectorAll('[id]');
          const counts = {};
          for (const el of els) {
            const id = el.getAttribute('id');
            if (!id) continue;
            counts[id] = (counts[id] || 0) + 1;
          }
          const duplicates = {};
          for (const [k, v] of Object.entries(counts)) {
            if (v > 1) duplicates[k] = v;
          }
          return { totalIds: els.length, duplicates };
        }"""
    )
    return DuplicateIdReport(
        total_ids=int(raw["totalIds"]),
        duplicates={str(k): int(v) for k, v in raw["duplicates"].items()},
    )


def assert_no_duplicate_ids(target: Page | Frame, *, label: str = "") -> DuplicateIdReport:
    report = audit_duplicate_ids(target)
    if report.duplicates:
        raise AssertionError(
            f"Duplicate DOM id attribute(s){f' [{label}]' if label else ''}: {report.duplicates}"
        )
    return report


@dataclass
class EmbedAuditReport:
    data_embed_mode: str | None
    has_is_embed_class: bool
    embed_hide_count: int
    visible_embed_hide_count: int
    visible_footer_count: int
    issues: list[str]


def audit_embed_mode(target: Page | Frame, *, expect_embed: bool) -> EmbedAuditReport:
    raw = target.evaluate(
        """() => {
          const html = document.documentElement;
          const isVis = (el) => {
            const cs = window.getComputedStyle(el);
            const r = el.getBoundingClientRect();
            return cs.display !== 'none' && cs.visibility !== 'hidden' && r.height > 0 && r.width > 0;
          };
          const hideEls = Array.from(document.querySelectorAll('[data-embed-hide="true"]'));
          const visHide = hideEls.filter(isVis).length;
          const footers = Array.from(document.querySelectorAll('footer'));
          const visFooters = footers.filter(isVis).length;
          return {
            dataEmbedMode: html.getAttribute('data-embed-mode'),
            hasIsEmbed: html.classList.contains('is-embed'),
            hideCount: hideEls.length,
            visHide,
            footerCount: footers.length,
            visFooters,
          };
        }"""
    )

    issues: list[str] = []
    if expect_embed:
        if raw["dataEmbedMode"] != "true":
            issues.append(f"Expected html[data-embed-mode='true'], got {raw['dataEmbedMode']!r}")
        if not raw["hasIsEmbed"]:
            issues.append("Expected html.is-embed class in embed mode")
        if raw["hideCount"] < 1:
            issues.append("Expected at least one [data-embed-hide='true'] element (e.g., <footer>)")
        if raw["visHide"] > 0:
            issues.append(f"{raw['visHide']} [data-embed-hide='true'] element(s) remain visible in embed mode")
        if raw["visFooters"] > 0:
            issues.append(f"{raw['visFooters']} <footer> element(s) remain visible in embed mode")
    else:
        if raw["dataEmbedMode"] == "true":
            issues.append("Unexpected html[data-embed-mode='true'] in non-embed mode")
        if raw["hasIsEmbed"]:
            issues.append("Unexpected html.is-embed class in non-embed mode")
        if raw["hideCount"] < 1:
            issues.append("Expected at least one [data-embed-hide='true'] element")
        if raw["visHide"] == 0 and raw["visFooters"] == 0:
            issues.append("Expected footer / [data-embed-hide='true'] to be visible in normal mode")

    return EmbedAuditReport(
        data_embed_mode=raw["dataEmbedMode"],
        has_is_embed_class=bool(raw["hasIsEmbed"]),
        embed_hide_count=int(raw["hideCount"]),
        visible_embed_hide_count=int(raw["visHide"]),
        visible_footer_count=int(raw["visFooters"]),
        issues=issues,
    )


def assert_embed_mode(
    target: Page | Frame, *, expect_embed: bool, label: str = ""
) -> EmbedAuditReport:
    report = audit_embed_mode(target, expect_embed=expect_embed)
    if report.issues:
        msg = (
            f"Embed mode audit failed (expect_embed={expect_embed})"
            f"{f' [{label}]' if label else ''}:\n"
            + "\n".join(f"  - {i}" for i in report.issues)
        )
        raise AssertionError(msg)
    return report


@dataclass
class LockedStandaloneReport:
    exercise_id: str | None
    locked_attr: str | None
    issues: list[str]


_CROSS_NAV_URL_RE = re.compile(r"(?:^|/)(?:index\.html|oefening-[1-6][^\"'\s?#]*\.html)", re.I)
_CROSS_NAV_TEXT_RE = re.compile(
    r"keuzemenu|alle oefeningen|terug naar\s+(overzicht|menu)|volgende oefening|vorige oefening",
    re.I,
)


def audit_locked_standalone(
    target: Page | Frame, *, current_filename: str
) -> LockedStandaloneReport:
    raw = target.evaluate(
        """() => {
          const exRoot = document.querySelector('[data-exercise-id]');
          const hubCount = document.querySelectorAll('[data-hub="true"], [data-hub-launch], [data-hub-back]').length;
          const hrefs = Array.from(document.querySelectorAll('a[href], [data-href], form[action]')).map(el => ({
            tag: el.tagName.toLowerCase(),
            attr: el.getAttribute('href') || el.getAttribute('data-href') || el.getAttribute('action') || '',
            text: (el.textContent || '').trim().slice(0, 60),
          }));
          const onclicks = Array.from(document.querySelectorAll('[onclick]')).map(el => ({
            tag: el.tagName.toLowerCase(),
            attr: el.getAttribute('onclick') || '',
            text: (el.textContent || '').trim().slice(0, 60),
          }));
          const navButtons = Array.from(document.querySelectorAll('a, button, [role="link"], [role="button"]')).map(el => ({
            tag: el.tagName.toLowerCase(),
            text: (el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 80),
          }));
          const scripts = Array.from(document.querySelectorAll('script:not([src])')).map(s => s.textContent || '');
          return {
            exerciseId: exRoot ? exRoot.getAttribute('data-exercise-id') : null,
            lockedAttr: exRoot ? exRoot.getAttribute('data-locked-standalone') : null,
            hubCount,
            hrefs,
            onclicks,
            navButtons,
            scripts,
          };
        }"""
    )

    issues: list[str] = []
    expected_id = FILENAME_TO_EXERCISE_ID.get(current_filename)
    if expected_id and raw["exerciseId"] != expected_id:
        issues.append(f"Expected [data-exercise-id='{expected_id}'], found {raw['exerciseId']!r}")
    if raw["lockedAttr"] != "true":
        issues.append(
            f"Expected [data-locked-standalone='true'] on standalone exercise, found {raw['lockedAttr']!r}"
        )
    if raw["hubCount"] > 0:
        issues.append(f"Standalone exercise contains {raw['hubCount']} hub navigation element(s)")

    for item in raw["hrefs"] + raw["onclicks"]:
        val = item["attr"]
        if _CROSS_NAV_URL_RE.search(val):
            issues.append(f"Leaked cross-exercise navigation target in <{item['tag']}>: {val!r}")

    for btn in raw["navButtons"]:
        if _CROSS_NAV_TEXT_RE.search(btn["text"]):
            issues.append(f"Leaked cross-exercise navigation label in <{btn['tag']}>: {btn['text']!r}")

    script_nav_re = re.compile(
        r"(?:location(?:\.href)?|window\.open)\s*[\(=][^;\n]*(?:index\.html|oefening-[1-6])", re.I
    )
    for sc in raw["scripts"]:
        m = script_nav_re.search(sc)
        if m:
            issues.append(f"Leaked cross-exercise JS navigation: {m.group(0)!r}")

    return LockedStandaloneReport(
        exercise_id=raw["exerciseId"],
        locked_attr=raw["lockedAttr"],
        issues=issues,
    )


def assert_locked_standalone(
    target: Page | Frame, *, current_filename: str, label: str = ""
) -> LockedStandaloneReport:
    report = audit_locked_standalone(target, current_filename=current_filename)
    if report.issues:
        msg = (
            f"Locked standalone audit failed ({current_filename})"
            f"{f' [{label}]' if label else ''}:\n"
            + "\n".join(f"  - {i}" for i in report.issues)
        )
        raise AssertionError(msg)
    return report


# ---------------------------------------------------------------------------
# 8. Opaque-Box Semantic Handles (PROJECT.md § Interface Contracts § 5)
# ---------------------------------------------------------------------------

@dataclass
class ChecklistItem:
    key: str
    done: bool
    text: str


@dataclass
class FeedbackState:
    text: str
    tone: str
    visible: bool
    role: str
    aria_live: str


@dataclass
class MuteState:
    pressed: bool
    label: str


@dataclass
class ExamResult:
    score_text: str
    percent_text: str
    score_value: int | None
    percent_value: float | None
    passed: bool | None


class CertificateHandle:
    """Opaque-box handle for Exercise 6 certificate panel & print/PDF flow."""

    def __init__(self, root: Locator) -> None:
        self.root = root
        self.panel = root.locator('[data-role="certificate"]')
        self.name_input = self.panel.locator('[data-role="student-name-input"]')
        self.name_output = self.panel.locator('[data-role="student-name-output"]')
        self.print_btn = self.panel.locator('[data-role="print-btn"]')
        self.school_logo = self.panel.locator('img[data-role="school-logo"]')

    def is_visible(self) -> bool:
        return self.panel.count() > 0 and self.panel.first.is_visible()

    def fill_student_name(self, name: str) -> None:
        self.name_input.first.fill(name)
        # Dispatch blur/change cleanly in case UI binds on change as well as input
        self.name_input.first.dispatch_event("change")

    @staticmethod
    def install_print_spy(target: Page | Frame) -> None:
        if isinstance(target, Page):
            target.add_init_script(PRINT_SPY_JS)
        target.evaluate(PRINT_SPY_JS)

    @staticmethod
    def print_call_count(target: Page | Frame) -> int:
        val = target.evaluate("() => Number(window.__e2ePrintCalls || 0)")
        return int(val)

    def click_print_and_count(self, target: Page | Frame, profile: ViewportProfile) -> int:
        assert self.print_btn.count() > 0 and self.print_btn.first.is_visible(), (
            "Certificate print button [data-role='print-btn'] is not visible"
        )
        btn_text = self.print_btn.first.inner_text().strip()
        assert "Printen" in btn_text and "PDF" in btn_text, (
            f"Expected Dutch print button text containing 'Printen' & 'PDF', got {btn_text!r}"
        )
        activate(self.print_btn.first, profile)
        settle_frames(target)
        return self.print_call_count(target)


class ExerciseHandle:
    """Opaque-box semantic handle for any exercise (standalone, Hub-mounted, or inside iframe)."""

    def __init__(self, target: Page | Frame, exercise_id: str | None = None) -> None:
        self.target = target
        self._explicit_id = exercise_id
        if exercise_id:
            self.root = target.locator(f'[data-exercise-id="{exercise_id}"]')
            self.root_selector = f'[data-exercise-id="{exercise_id}"]'
        else:
            self.root = target.locator("[data-exercise-id]").first
            self.root_selector = "[data-exercise-id]"

    def exercise_id_attr(self) -> str:
        val = self.root.get_attribute("data-exercise-id")
        assert val, "Missing data-exercise-id attribute on exercise root"
        return val

    def checklist_items(self) -> list[ChecklistItem]:
        loc = self.root.locator('[data-role="checklist"] [data-checklist-item]')
        count = loc.count()
        items: list[ChecklistItem] = []
        for i in range(count):
            el = loc.nth(i)
            key = el.get_attribute("data-checklist-item") or ""
            done = (el.get_attribute("data-done") or "false").lower() == "true"
            text = re.sub(r"\s+", " ", el.inner_text()).strip()
            items.append(ChecklistItem(key=key, done=done, text=text))
        return items

    def done_count(self) -> int:
        return sum(1 for it in self.checklist_items() if it.done)

    def total_checklist_count(self) -> int:
        return len(self.checklist_items())

    def all_checklist_done(self) -> bool:
        items = self.checklist_items()
        return len(items) > 0 and all(it.done for it in items)

    def error_count(self) -> int:
        el = self.root.locator('[data-role="error-count"]').first
        raw = el.inner_text().strip()
        assert re.fullmatch(r"\d+", raw), (
            f"Expected integer string in [data-role='error-count'], got {raw!r}"
        )
        return int(raw)

    def feedback(self) -> FeedbackState:
        el = self.root.locator('[data-role="feedback"]').first
        assert el.count() > 0, "Missing [data-role='feedback'] element"
        return FeedbackState(
            text=re.sub(r"\s+", " ", el.inner_text()).strip(),
            tone=(el.get_attribute("data-tone") or "").strip(),
            visible=el.is_visible(),
            role=(el.get_attribute("role") or "").strip(),
            aria_live=(el.get_attribute("aria-live") or "").strip(),
        )

    def reset(self, profile: ViewportProfile) -> None:
        btn = self.root.locator('[data-role="reset-btn"]').first
        assert btn.is_visible(), "[data-role='reset-btn'] is not visible"
        txt = btn.inner_text().strip()
        assert "Opnieuw" in txt, f"Reset button text {txt!r} does not contain 'Opnieuw'"
        activate(btn, profile)
        settle_frames(self.target)

    def mute_state(self) -> MuteState:
        btn = self.root.locator('[data-role="mute-btn"]').first
        assert btn.is_visible(), "[data-role='mute-btn'] is not visible"
        pressed_attr = btn.get_attribute("aria-pressed")
        assert pressed_attr in ("true", "false"), (
            f"[data-role='mute-btn'] aria-pressed must be 'true' or 'false', got {pressed_attr!r}"
        )
        label = re.sub(r"\s+", " ", btn.inner_text()).strip()
        return MuteState(pressed=(pressed_attr == "true"), label=label)

    def toggle_mute(self, profile: ViewportProfile) -> MuteState:
        btn = self.root.locator('[data-role="mute-btn"]').first
        activate(btn, profile)
        settle_frames(self.target)
        return self.mute_state()

    def completion_panel(self) -> Locator:
        return self.root.locator('[data-role="completion-panel"]').first

    def is_completed(self) -> bool:
        loc = self.root.locator('[data-role="completion-panel"]')
        return loc.count() > 0 and loc.first.is_visible()

    def exam_result(self) -> ExamResult:
        panel = self.root.locator('[data-role="completion-panel"]').first
        score_loc = self.root.locator('[data-role="exam-score"]')
        pct_loc = self.root.locator('[data-role="exam-percent"]')
        score_text = score_loc.first.inner_text().strip() if score_loc.count() > 0 else ""
        pct_text = pct_loc.first.inner_text().strip() if pct_loc.count() > 0 else ""

        score_m = re.search(r"\d+", score_text)
        score_val = int(score_m.group(0)) if score_m else None

        pct_m = re.search(r"\d+(?:[.,]\d+)?", pct_text)
        pct_val = float(pct_m.group(0).replace(",", ".")) if pct_m else None

        passed_attr = panel.get_attribute("data-exam-passed") if panel.count() > 0 else None
        if passed_attr is None:
            passed_el = self.root.locator("[data-exam-passed]")
            if passed_el.count() > 0:
                passed_attr = passed_el.first.get_attribute("data-exam-passed")
        passed: bool | None = None
        if passed_attr == "true":
            passed = True
        elif passed_attr == "false":
            passed = False

        return ExamResult(
            score_text=score_text,
            percent_text=pct_text,
            score_value=score_val,
            percent_value=pct_val,
            passed=passed,
        )

    def certificate(self) -> CertificateHandle:
        return CertificateHandle(self.root)

    def fill_decimal(self, locator: Locator, value: str) -> None:
        input_type = (locator.get_attribute("type") or "text").lower()
        inputmode = (locator.get_attribute("inputmode") or "").lower()
        assert input_type == "text", f"Decimal input must use type='text', got type={input_type!r}"
        assert inputmode == "decimal", (
            f"Decimal input must use inputmode='decimal', got inputmode={inputmode!r}"
        )
        locator.fill(value)

    def discover_step_tabs(self) -> list[Locator]:
        tabs: list[Locator] = []
        seen_indices: set[int] = set()
        role_tabs = self.root.locator('[role="tab"]')
        for i in range(role_tabs.count()):
            t = role_tabs.nth(i)
            if t.is_visible() and not t.is_disabled():
                tabs.append(t)
                seen_indices.add(i)
        if tabs:
            return tabs

        # Fallback: buttons explicitly labeled Stap 1..4 / Fase 1..3 / Deel 1..3
        btns = self.root.locator("button")
        step_re = re.compile(r"^\s*(?:stap|fase|deel)\s*[1-4]\b", re.I)
        for i in range(btns.count()):
            b = btns.nth(i)
            if not b.is_visible() or b.is_disabled():
                continue
            txt = re.sub(r"\s+", " ", b.inner_text()).strip()
            if step_re.search(txt):
                tabs.append(b)
        return tabs

    def collect_all_tabs_text(self, profile: ViewportProfile) -> str:
        """Collect visible text across initial view + every clickable step/phase tab."""
        chunks = [self.root.inner_text()]
        tabs = self.discover_step_tabs()
        if len(tabs) > 1:
            for tab in tabs:
                with contextlib.suppress(Exception):
                    if tab.is_visible() and not tab.is_disabled():
                        activate(tab, profile)
                        settle_frames(self.target)
                        chunks.append(self.root.inner_text())
            # Return to first tab cleanly
            with contextlib.suppress(Exception):
                activate(tabs[0], profile)
                settle_frames(self.target)
        return "\n".join(chunks)

    def assert_hud_contract(self) -> None:
        cl = self.root.locator('[data-role="checklist"]')
        assert cl.count() == 1 and cl.first.is_visible(), (
            f"Expected 1 visible [data-role='checklist'], found {cl.count()}"
        )
        items = self.checklist_items()
        assert len(items) >= 2, f"Expected >= 2 checklist items, found {len(items)}"
        for it in items:
            assert it.key, "Checklist item missing non-empty data-checklist-item key"
            assert it.text, f"Checklist item {it.key!r} has empty text"

        _ = self.error_count()

        fb = self.feedback()
        assert fb.role == "status", f"[data-role='feedback'] role={fb.role!r}, expected 'status'"
        assert fb.aria_live == "polite", (
            f"[data-role='feedback'] aria-live={fb.aria_live!r}, expected 'polite'"
        )
        assert fb.tone in ("neutral", "info", "success", "error"), (
            f"[data-role='feedback'] invalid data-tone={fb.tone!r}"
        )

        reset_btn = self.root.locator('[data-role="reset-btn"]').first
        assert reset_btn.is_visible() and reset_btn.is_enabled(), "[data-role='reset-btn'] not visible/enabled"
        assert "Opnieuw" in reset_btn.inner_text(), "Reset button must contain 'Opnieuw'"

        ms = self.mute_state()
        expected_lbl = "Geluid uit" if ms.pressed else "Geluid aan"
        assert expected_lbl.lower() in ms.label.lower(), (
            f"Mute button aria-pressed={ms.pressed} should match {expected_lbl!r}, got {ms.label!r}"
        )


class HubHandle:
    """Opaque-box handle for combined hub ``docs/index.html``."""

    def __init__(self, target: Page | Frame) -> None:
        self.target = target
        self.root = target.locator('[data-hub="true"]')

    def is_present(self) -> bool:
        return self.root.count() > 0 and self.root.first.is_visible()

    def launch_card_ids(self) -> list[str]:
        cards = self.target.locator("[data-hub-launch]")
        ids: list[str] = []
        for i in range(cards.count()):
            v = cards.nth(i).get_attribute("data-hub-launch")
            if v:
                ids.append(v)
        return ids

    def launch(self, exercise_id: str, profile: ViewportProfile) -> ExerciseHandle:
        card = self.target.locator(f'[data-hub-launch="{exercise_id}"]').first
        assert card.is_visible(), f"Hub launch card [data-hub-launch='{exercise_id}'] is not visible"
        activate(card, profile)
        ex_root = self.target.locator(f'[data-exercise-id="{exercise_id}"]').first
        ex_root.wait_for(state="visible", timeout=8_000)
        settle_frames(self.target)
        return ExerciseHandle(self.target, exercise_id)

    def back_to_menu(self, profile: ViewportProfile) -> None:
        btn = self.target.locator('[data-hub-back="true"]').first
        assert btn.is_visible(), "Hub back button [data-hub-back='true'] is not visible"
        activate(btn, profile)
        self.target.locator('[data-hub-launch="oefening-1"]').first.wait_for(
            state="visible", timeout=8_000
        )
        settle_frames(self.target)


# ---------------------------------------------------------------------------
# 9. Unit & Numeric Input Introspection Helpers
# ---------------------------------------------------------------------------

def extract_numeric_unit(target: Page | Frame, input_locator: Locator) -> str:
    """Detect displayed engineering unit ('mm', 'um', 'mm/m', 'st', '') around a numeric input."""
    text = input_locator.evaluate(
        """(el) => {
          const parts = [];
          parts.push(el.getAttribute('aria-label') || '');
          parts.push(el.getAttribute('placeholder') || '');
          if (el.id) {
            const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
            if (lbl) parts.push(lbl.textContent || '');
          }
          const wrapLbl = el.closest('label');
          if (wrapLbl) parts.push(wrapLbl.textContent || '');
          if (el.parentElement) parts.push(el.parentElement.textContent || '');
          const row = el.closest('tr, .form-row, .grid, div');
          if (row) parts.push((row.textContent || '').slice(0, 220));
          return parts.join(' ');
        }"""
    )
    if re.search(r"mm\s*/\s*m\b", text, re.I):
        return "mm/m"
    if re.search(r"(?:μm|µm|\bum\b|micrometer)", text, re.I):
        return "um"
    if re.search(r"\bmm\b", text, re.I):
        return "mm"
    if re.search(r"\b(?:stuks?|aantal|st\.)\b", text, re.I):
        return "st"
    return ""


# ---------------------------------------------------------------------------
# 10. 4-Layer Domain-Knowledge-Guided OpaqueBoxExerciseDriver
# ---------------------------------------------------------------------------

@dataclass
class WrongProbeOutcome:
    error_before: int
    error_after: int
    feedback: FeedbackState
    action_description: str


@dataclass
class DriveReport:
    exercise_id: str
    mode: str
    steps_taken: int
    completed: bool
    error_count: int
    done_items: list[str]
    remaining_items: list[str]
    actions_log: list[str]
    exam_result: ExamResult | None = None


_SNAPSHOT_CONTROLS_JS = """
({ rootSelector }) => {
  const root = document.querySelector(rootSelector);
  if (!root) return { found: false, controls: [], text: '' };

  const isVisible = (el) => {
    if (!el || el.closest('defs, clipPath, mask, pattern, symbol, marker')) return false;
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const cs = window.getComputedStyle(cur);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
      const op = parseFloat(cs.opacity);
      if (!Number.isNaN(op) && op <= 0.01) return false;
      cur = cur.parentElement;
    }
    const r = el.getBoundingClientRect();
    if (el instanceof SVGElement) return true;
    return r.width > 0.5 && r.height > 0.5;
  };

  const ownLabelText = (lbl) => {
    const clone = lbl.cloneNode(true);
    clone.querySelectorAll('select, option, script, style').forEach(n => n.remove());
    return (clone.textContent || '').replace(/\\s+/g, ' ').trim();
  };

  const getContext = (el) => {
    const parts = [];
    const aria = el.getAttribute('aria-label') || '';
    if (aria) parts.push(aria);
    const title = el.getAttribute('title') || '';
    if (title) parts.push(title);

    // SVG hotspots and standalone buttons have self-contained accessible labels —
    // never pull sibling texts from parent <svg> or button bar containers.
    if (el instanceof SVGElement || el.tagName === 'BUTTON') {
      const selfTxt = (el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 140);
      if (selfTxt) parts.push(selfTxt);
      return parts.join(' | ').replace(/\\s+/g, ' ').trim();
    }

    const placeholder = el.getAttribute('placeholder') || '';
    if (placeholder) parts.push(placeholder);
    const nameAttr = el.getAttribute('name') || '';
    if (nameAttr) parts.push(nameAttr);
    let hasLabel = false;
    if (el.id) {
      const lbl = root.querySelector(`label[for="${CSS.escape(el.id)}"]`) || document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (lbl) { parts.push(ownLabelText(lbl)); hasLabel = true; }
    }
    const closestLbl = el.closest('label');
    if (closestLbl) { parts.push(ownLabelText(closestLbl)); hasLabel = true; }
    if (!hasLabel) {
      const row = el.closest('tr, fieldset, [data-question], [data-step], [data-card]');
      if (row) {
        const heading = row.querySelector('h1, h2, h3, h4, legend, th, p, label');
        if (heading) parts.push(ownLabelText(heading).slice(0, 140));
        if (row.tagName === 'TR') parts.push(ownLabelText(row).slice(0, 180));
      } else if (el.parentElement) {
        parts.push(ownLabelText(el.parentElement).slice(0, 140));
      }
    }
    return parts.join(' | ').replace(/\\s+/g, ' ').trim();
  };

  const controls = [];
  const all = root.querySelectorAll(
    'select, input:not([type="hidden"]), button, [role="button"], [role="tab"], svg [data-interactive="true"]'
  );
  let idx = 0;
  for (const el of all) {
    if (!isVisible(el)) continue;
    if (el.disabled === true || el.getAttribute('aria-disabled') === 'true') continue;
    const roleAttr = el.getAttribute('data-role') || '';
    if (['reset-btn', 'mute-btn', 'print-btn', 'student-name-input'].includes(roleAttr)) continue;
    if (el.getAttribute('data-hub-back') === 'true' || el.hasAttribute('data-hub-launch')) continue;

    // Assign transient opaque DOM query index ONLY via WeakMap-free sequential nth? No —
    // NEVER mutate DOM! Record tag + selector path or index in the exact same querySelectorAll!
    const tag = el.tagName.toLowerCase();
    const isSvg = el instanceof SVGElement;
    const rect = el.getBoundingClientRect();
    const text = (el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 140);
    const context = getContext(el);
    const inputType = tag === 'input' ? (el.getAttribute('type') || 'text').toLowerCase() : '';
    const options = tag === 'select'
      ? Array.from(el.options).map((o, oi) => ({ index: oi, value: o.value, text: (o.textContent || '').trim() }))
      : [];
    const dataAttrs = {};
    for (const a of el.attributes) {
      if (a.name.startsWith('data-') || ['role', 'aria-pressed', 'aria-selected', 'aria-checked', 'aria-label', 'inputmode', 'name'].includes(a.name)) {
        dataAttrs[a.name] = a.value;
      }
    }
    controls.push({
      qIndex: idx,
      tag,
      isSvg,
      inputType,
      text,
      context,
      value: tag === 'input' || tag === 'select' ? String(el.value || '') : '',
      checked: tag === 'input' && (inputType === 'checkbox' || inputType === 'radio') ? Boolean(el.checked) : false,
      options,
      dataAttrs,
      rect: { x: rect.x, y: rect.y, w: rect.width, h: rect.height },
    });
    idx++;
  }

  return {
    found: true,
    controls,
    text: (root.innerText || '').replace(/\\s+/g, ' ').trim(),
  };
}
"""

_CONTROL_SELECTOR = (
    'select, input:not([type="hidden"]), button, [role="button"], [role="tab"], svg [data-interactive="true"]'
)


def _locate_snapshot_control(root: Locator, snap_ctrl: dict[str, Any]) -> Locator | None:
    """Resolve a visible enabled control from snapshot without mutating the DOM."""
    # Re-walk matching visible enabled elements in the exact same order
    # Using Locator filters by matching tag + attributes/text cleanly:
    all_loc = root.locator(_CONTROL_SELECTOR)
    # Use evaluate_all to find the exact index in querySelectorAll matching snap_ctrl's position
    match_idx: int = root.evaluate(
        """(rootEl, targetQIndex) => {
          const isVisible = (el) => {
            if (!el || el.closest('defs, clipPath, mask, pattern, symbol, marker')) return false;
            let cur = el;
            while (cur && cur.nodeType === 1) {
              const cs = window.getComputedStyle(cur);
              if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') return false;
              const op = parseFloat(cs.opacity);
              if (!Number.isNaN(op) && op <= 0.01) return false;
              cur = cur.parentElement;
            }
            const r = el.getBoundingClientRect();
            if (el instanceof SVGElement) return true;
            return r.width > 0.5 && r.height > 0.5;
          };
          const nodes = rootEl.querySelectorAll(
            'select, input:not([type="hidden"]), button, [role="button"], [role="tab"], svg [data-interactive="true"]'
          );
          let qIdx = 0;
          for (let i = 0; i < nodes.length; i++) {
            const el = nodes[i];
            if (!isVisible(el)) continue;
            if (el.disabled === true || el.getAttribute('aria-disabled') === 'true') continue;
            const roleAttr = el.getAttribute('data-role') || '';
            if (['reset-btn', 'mute-btn', 'print-btn', 'student-name-input'].includes(roleAttr)) continue;
            if (el.getAttribute('data-hub-back') === 'true' || el.hasAttribute('data-hub-launch')) continue;
            if (qIdx === targetQIndex) return i;
            qIdx++;
          }
          return -1;
        }""",
        snap_ctrl["qIndex"],
    )
    if match_idx < 0:
        return None
    return all_loc.nth(match_idx)


def _is_placeholder_option(opt: dict[str, Any]) -> bool:
    txt = opt["text"].strip().lower()
    val = opt["value"].strip().lower()
    if not val or not txt:
        return True
    return bool(re.match(r"^(?:--|kies|selecteer|maak een keuze|\.\.\.)", txt))


_SUBMIT_BTN_RE = re.compile(
    r"\b(?:controleer|bevestig|toepassen|opslaan|indienen|vrijgeven|afronden|bekijk uitslag|naar uitslag|examen inleveren|bereken|check)\b",
    re.I,
)
_NEXT_PHASE_BTN_RE = re.compile(
    r"\b(?:volgende|naar fase|naar stap|verder|ga door|doorgaan)\b",
    re.I,
)
_TAB_BTN_RE = re.compile(r"^\s*(?:stap|fase|deel)\s*[1-4]\b", re.I)


def _match_select_option(
    exercise_id: str,
    context: str,
    options: list[dict[str, Any]],
    *,
    want_wrong: bool = False,
    probe_kind: str = "any",
) -> dict[str, Any] | None:
    """Domain-knowledge option selector per PROJECT.md § 6."""
    valid_opts = [o for o in options if not _is_placeholder_option(o)]
    if not valid_opts:
        return None

    ctx = context.lower()

    def pick_by_patterns(patterns: list[str]) -> dict[str, Any] | None:
        for pat in patterns:
            rx = re.compile(pat, re.I)
            for o in valid_opts:
                if rx.search(o["text"]) or rx.search(o["value"]):
                    return o
        return None

    # ---- Exercise 1: Europese projectie, lijnsoorten & onderhoek ----
    if exercise_id == "oefening-1":
        if want_wrong:
            if probe_kind in ("non_iso_scale", "any") and re.search(r"schaal|scale", ctx):
                return pick_by_patterns([r"1\s*:\s*3", r"1\s*:\s*4", r"3\s*:\s*1", r"1\s*:\s*7"])
            if probe_kind in ("american_projection", "any") and re.search(r"projectie|kwadrant|symbool", ctx):
                return pick_by_patterns([r"amerikaan", r"derde\s*kwadrant", r"3e\s*kwadrant", r"third"])
            if probe_kind == "any":
                # Pick any domain-wrong option
                return pick_by_patterns([
                    r"1\s*:\s*3", r"1\s*:\s*4", r"amerikaan", r"derde", r"aluminium|hout|kunststof|rvs",
                    r"2768-v", r"grof",
                ])
            return None

        if re.search(r"schaal|scale", ctx):
            return pick_by_patterns([r"\b1\s*:\s*2\b", r"\b1\s*:\s*1\b", r"\b1\s*:\s*5\b"])
        if re.search(r"materiaal|staal|beugel", ctx):
            return pick_by_patterns([r"s235jr", r"s235"])
        if re.search(r"tolerantie|algemene|iso\s*2768", ctx):
            return pick_by_patterns([r"2768-mk", r"\bmk\b"])
        if re.search(r"projectie|symbool|kwadrant", ctx):
            return pick_by_patterns([r"europe", r"eerste\s*kwadrant", r"1e\s*kwadrant", r"5456-2"])
        if re.search(r"zichtbare|contour|buiten", ctx):
            return pick_by_patterns([r"01\.2", r"zichtbare", r"dikke\s*doorgetrokken", r"doorgetrokken"])
        if re.search(r"onzichtbare|verborgen|boring|gat", ctx):
            return pick_by_patterns([r"02\.1", r"onzichtbare", r"verborgen", r"gestreept"])
        if re.search(r"hartlijn|symmetrie|as", ctx):
            return pick_by_patterns([r"04\.1", r"hartlijn", r"streep-punt", r"streeppunt"])

    # ---- Exercise 2: Maatvoering, ruwheid & ISO-passingen ----
    if exercise_id == "oefening-2":
        if want_wrong:
            if probe_kind in ("swapped_fit", "any"):
                if re.search(r"glijlager|draaiend|speling", ctx):
                    return pick_by_patterns([r"h7\s*/?\s*p6", r"perspassing"])
                if re.search(r"perspassing|vast", ctx):
                    return pick_by_patterns([r"h7\s*/?\s*g6", r"spelingpassing"])
            if probe_kind in ("overbemating", "any"):
                hit = pick_by_patterns([r"behouden|laten\s*staan|niets\s*wijzigen|hoofdmaat\s*verwijderen"])
                if hit:
                    return hit
            if probe_kind == "any":
                return pick_by_patterns([r"30\s*[-–]\s*50", r"ra\s*6[.,]3", r"ra\s*12[.,]5", r"h7\s*/?\s*p6"])
            return None

        if re.search(r"glijlager|draaiend|roterend", ctx):
            return pick_by_patterns([r"h7\s*/?\s*g6", r"spelingpassing"])
        if re.search(r"perspassing|vast|krimp|vaste\s*verbinding", ctx):
            return pick_by_patterns([r"h7\s*/?\s*p6", r"perspassing"])
        if re.search(r"ruwheid|pasvlak|oppervlak|ra\b", ctx):
            return pick_by_patterns([r"ra\s*1[.,]6", r"verspanend"])
        if re.search(r"overbemating|maatketen|gesloten", ctx):
            return pick_by_patterns([r"verwijder", r"hulpmaat", r"\(\d+\)"])
        if re.search(r"diameter|boring|as", ctx) and pick_by_patterns([r"ø|Ø"]):
            return pick_by_patterns([r"ø|Ø"])
        if re.search(r"straal|afronding|radius", ctx):
            return pick_by_patterns([r"\bR\d|\bR\b"])
        if re.search(r"schroefdraad|tapgat|metrisch", ctx):
            return pick_by_patterns([r"m10"])
        if re.search(r"bereik|rij|tabel|286", ctx):
            return pick_by_patterns([r"18.*30"])

    # ---- Exercise 3: Elektrotechniek & Eendraadsschema ----
    if exercise_id == "oefening-3":
        if want_wrong:
            if probe_kind in ("nen1010_switch_n", "any") and re.search(r"schakel|draad|ader|kleur", ctx):
                hit = pick_by_patterns([r"\bN\b.*blauw", r"blauw", r"nul.*schakel"])
                if hit:
                    return hit
            if probe_kind in ("iec60445_1_5_wcd", "any") and re.search(r"doorsnede|wcd|voeding|mm", ctx):
                hit = pick_by_patterns([r"1[.,]5\s*mm"])
                if hit:
                    return hit
            if probe_kind in ("nen1010_missing_pe", "any") and re.search(r"wcd|aarde|pe\b|ader", ctx):
                hit = pick_by_patterns([r"zonder\s*pe", r"geen\s*aarde", r"2\s*ader", r"l\s*\+\s*n$"])
                if hit:
                    return hit
            if probe_kind == "any":
                return pick_by_patterns([r"1[.,]5\s*mm", r"zonder\s*pe", r"blauw", r"300\s*ma"])
            return None

        if re.search(r"doorsnede|mm²|mm2", ctx):
            if re.search(r"schakeldraad|\bt\b|zwart|lamp|licht", ctx) and not re.search(r"wcd|voeding|groep", ctx):
                return pick_by_patterns([r"1[.,]5\s*mm"])
            return pick_by_patterns([r"2[.,]5\s*mm"])
        if re.search(r"kleur|ader|draad", ctx):
            if re.search(r"fase|\bl\b|voeding|bruin", ctx) and not re.search(r"nul|pe|schakel", ctx):
                return pick_by_patterns([r"bruin", r"\bL\b"])
            if re.search(r"nul|\bn\b", ctx) and not re.search(r"fase|pe|schakel", ctx):
                return pick_by_patterns([r"blauw", r"\bN\b"])
            if re.search(r"aarde|bescherm|\bpe\b", ctx):
                return pick_by_patterns([r"groen[- ]?geel", r"\bPE\b"])
            if re.search(r"schakeldraad|\bt\b|lichtpunt", ctx):
                return pick_by_patterns([r"zwart", r"\bT\b"])
            if re.search(r"wcd", ctx):
                return pick_by_patterns([r"l.*n.*pe|bruin.*blauw.*groen"])
        if re.search(r"aardlek|als\b", ctx):
            return pick_by_patterns([r"30\s*ma"])
        if re.search(r"automaat|zekering|b16", ctx):
            return pick_by_patterns([r"b16"])
        if re.search(r"groep|eindgroep", ctx):
            if re.search(r"verlichting|licht|lamp", ctx):
                return pick_by_patterns([r"groep\s*1|g1|eindgroep\s*1"])
            if re.search(r"wcd|werkbank|stopcontact", ctx):
                return pick_by_patterns([r"groep\s*2|g2|eindgroep\s*2"])
            if re.search(r"machine|noodstop|kracht", ctx):
                return pick_by_patterns([r"groep\s*3|g3|eindgroep\s*3"])
            return valid_opts[0]
        if re.search(r"symbool", ctx):
            for kw, pat in (
                (r"hoofd", r"hoofdschakelaar"),
                (r"aardlek|als", r"aardlekschakelaar|30\s*ma"),
                (r"automaat|b16", r"automaat|b16"),
                (r"schakelaar", r"enkelpolig"),
                (r"wcd|wandcontact", r"geaarde\s*wcd|wcd"),
                (r"licht|lamp", r"lichtpunt"),
                (r"nood", r"noodstop"),
            ):
                if re.search(kw, ctx):
                    return pick_by_patterns([pat])

    # ---- Exercise 4: BIM-Coördinatie, W-Installatie, Afschot & Sparing ----
    if exercise_id == "oefening-4":
        if want_wrong:
            if probe_kind in ("legionella", "any") and re.search(r"koud|warm|cv|drinkwater|legionella", ctx):
                return pick_by_patterns([r"boven\s*warm", r"tegen\s*warm", r"ongeïsoleerd|niet\s*scheiden|laten\s*zitten"])
            if probe_kind in ("concrete_beam", "any") and re.search(r"beton|balk|construct|dragend", ctx):
                return pick_by_patterns([r"boren\s*door", r"kernboring\s*door\s*beton", r"door\s*de\s*betonbalk"])
            if probe_kind in ("nen3215_too_flat", "any") and re.search(r"afschot|riool|helling", ctx):
                return pick_by_patterns([r"\b[0-3]\s*mm/m", r"vlak|horizontaal"])
            if probe_kind == "nen3215_too_steep" and re.search(r"afschot|riool|helling", ctx):
                return pick_by_patterns([r"\b(?:25|30|40|50)\s*mm/m"])
            if probe_kind == "any":
                return pick_by_patterns([r"boren\s*door", r"boven\s*warm", r"laten\s*zitten", r"\b[0-3]\s*mm/m"])
            return None

        if re.search(r"koud|warm|cv|drinkwater|legionella", ctx):
            return pick_by_patterns([r"onder.*warm|thermisch.*scheid|verleg.*onder|25\s*°c|nen\s*1006|isso\s*55"])
        if re.search(r"luchtkanaal|kabelgoot|hvac|e-kabel", ctx):
            return pick_by_patterns([r"verlaag|omleg|kruis.*vrij|verplaats.*kabelgoot|aanpassen|hoogteverschil"])
        if re.search(r"beton|balk|construct|dragend", ctx):
            return pick_by_patterns([r"onderdoor|om\s*de\s*balk|niet\s*boren|constructeur|verlaag"])
        if re.search(r"afschot|riool|helling", ctx):
            return pick_by_patterns([r"\b(?:5|6|7[.,]5|8|10)\s*mm/m", r"5\s*[-–]\s*10"])
        if re.search(r"ontlucht|hoogste", ctx):
            return pick_by_patterns([r"hoogste|automatische\s*ontluchter"])
        if re.search(r"terugslag|keerklep|stroming", ctx):
            return pick_by_patterns([r"terugslag|keerklep"])
        if re.search(r"afsluiter|toevoer|hoofd", ctx):
            return pick_by_patterns([r"afsluiter"])

    # ---- Exercise 5: Samenstelling, Positienummers & Stuklijst (BOM) ----
    if exercise_id == "oefening-5":
        if want_wrong:
            if probe_kind in ("wrong_material", "any"):
                if re.search(r"vocht|nat|rvs|as|rol|corrosie", ctx):
                    return pick_by_patterns([r"s235jr", r"onbehandeld\s*staal"])
                if re.search(r"bout|bevestig|iso\s*4017", ctx):
                    return pick_by_patterns([r"din\s*933", r"4\.6", r"m8", r"houtschroef"])
                if re.search(r"ring|sluitring|iso\s*7089", ctx):
                    return pick_by_patterns([r"geen\s*ring", r"din\s*125\s*m6", r"veerring\s*m16"])
            if probe_kind == "any":
                return pick_by_patterns([r"s235jr", r"din\s*933", r"geen\s*ring", r"4\.6"])
            return None

        if re.search(r"vocht|nat|corrosie|looprol|as|1\.4301|rvs", ctx):
            return pick_by_patterns([r"rvs\s*304|1\.4301|a2-70"])
        if re.search(r"frame|koker|constructie|gelast|basis", ctx):
            return pick_by_patterns([r"s235jr", r"en\s*10025"])
        if re.search(r"bout|zeskant|bevestig|m10", ctx):
            return pick_by_patterns([r"m10.*35.*iso\s*4017.*8\.8", r"iso\s*4017", r"a2-70"])
        if re.search(r"sluitring|ring|onderleg", ctx):
            return pick_by_patterns([r"iso\s*7089"])
        if re.search(r"bestelfout|correctie|order|vrijgave|fout", ctx):
            return pick_by_patterns([r"corrigeer|vervang|rvs\s*304|iso\s*4017|iso\s*7089|bruto"])

    # ---- Exercise 6: Praktijkexamen ----
    if exercise_id == "oefening-6":
        if want_wrong:
            return pick_by_patterns([
                r"rev\.?\s*a\b(?!\s*→|\s*->|\s*naar)",
                r"concept",
                r"negeren|laten\s*staan|geen\s*actie|behouden|amerikaan|boren\s*door",
                r"zonder\s*aarde|1[.,]5\s*mm|2\s*mm/m|30\s*mm/m|zonder\s*las",
            ]) or valid_opts[-1]

        if re.search(r"revisie|rev\.?|ecn|wijziging", ctx):
            return pick_by_patterns([r"rev\.?\s*b\b", r"bijwerken.*rev\.?\s*b", r"sync|bijgewerkt"])
        if re.search(r"projectie|aanzicht|5456", ctx):
            return pick_by_patterns([r"europe|eerste\s*kwadrant|5456-2|linkerzijaanzicht\s*rechts"])
        if re.search(r"overbemating|maatketen|129-1", ctx):
            return pick_by_patterns([r"verwijder.*overbemating|hulpmaat|129-1"])
        if re.search(r"aarde|pe\b|aardlek|30\s*ma|1010|besturingspaneel|elektro", ctx):
            return pick_by_patterns([r"30\s*ma|pe\b|aarding|nen\s*1010"])
        if re.search(r"afschot|riool|koud|warm|legionella|3215|1006", ctx):
            return pick_by_patterns([r"5\s*[-–]\s*10|afschot|koud.*onder|1006|3215"])
        if re.search(r"las|2553|a5|a4|materiaal|stuklijst|bom", ctx):
            return pick_by_patterns([r"iso\s*2553|a5|a4|pijlzijde|materiaal|rev\.?\s*b|bijwerk"])
        if re.search(r"archief|vrijgave|pakket|uren", ctx):
            return pick_by_patterns([r"rev\.?\s*b|blokkeer.*rev\.?\s*a|urenverantwoording|archief"])

    return None


def _compute_dynamic_input_value(
    exercise_id: str,
    context: str,
    page_text: str,
    unit: str,
    *,
    want_wrong: bool = False,
    probe_kind: str = "any",
) -> str | None:
    """Compute domain-correct (Dutch comma formatted) or wrong-probe input values."""
    ctx = context.lower()

    if exercise_id == "oefening-2":
        if want_wrong:
            if probe_kind not in ("any", "iso286_30_50_row"):
                return None
            if probe_kind == "iso286_30_50_row":
                if re.search(r"g6|speling|s_?min|s_?max", ctx):
                    if re.search(r"max", ctx):
                        return "50" if unit == "um" else "0,050"
                    return "9" if unit == "um" else "0,009"
                if re.search(r"p6|overmaat|pers|o_?min|o_?max", ctx):
                    if re.search(r"max", ctx):
                        return "42" if unit == "um" else "0,042"
                    return "1" if unit == "um" else "0,001"
                return "50" if unit == "um" else "0,050"
            return "999" if unit == "um" else "0,999"

        # ISO 286-2 Ø30 (>18–30 mm) verified truth table
        is_g6 = bool(re.search(r"g6|speling|s_?min|s_?max|glijlager", ctx))
        is_p6 = bool(re.search(r"p6|overmaat|pers|o_?min|o_?max", ctx))
        is_min = bool(re.search(r"min|kleinst|onder", ctx))
        is_max = bool(re.search(r"max|grootst|boven", ctx))

        if is_g6 and is_min:
            return "7" if unit == "um" else "0,007"
        if is_g6 and is_max:
            return "41" if unit == "um" else "0,041"
        if is_p6 and is_min:
            return "1" if unit == "um" else "0,001"
        if is_p6 and is_max:
            return "35" if unit == "um" else "0,035"
        if re.search(r"h7.*max|gat.*max|boven.*gat", ctx):
            return "21" if unit == "um" else "30,021"
        if re.search(r"h7.*min|gat.*min|onder.*gat", ctx):
            return "0" if unit == "um" else "30,000"
        return None

    if exercise_id == "oefening-4":
        if want_wrong and probe_kind not in ("any", "nen3215_too_flat", "nen3215_too_steep", "sparing_no_2x"):
            return None
        if re.search(r"afschot|helling|riool|3215", ctx) or unit == "mm/m":
            if want_wrong:
                if probe_kind == "sparing_no_2x":
                    return "8"  # keep slope valid so sparing trap is evaluated!
                if probe_kind == "nen3215_too_steep":
                    return "30"
                return "2"
            return "7,5" if "range" not in ctx else "8"

        if re.search(r"sparing|gatmaat|doorvoer|diameter", ctx):
            d_buis = 110
            d_iso = 20
            s_mont = 25
            m_b = re.search(r"(?:d_?buis|buis(?:diameter)?|leiding)[^0-9]{0,25}[øØ]?\s*(\d{2,3})", page_text, re.I)
            m_i = re.search(r"(?:d_?isolatie|isolatie(?:dikte)?)[^0-9]{0,25}(\d{1,3})\s*mm", page_text, re.I)
            m_m = re.search(r"(?:s_?montage|montageruimte|speling)[^0-9]{0,25}(\d{1,3})\s*mm", page_text, re.I)
            if m_b:
                d_buis = int(m_b.group(1))
            if m_i:
                d_iso = int(m_i.group(1))
            if m_m:
                s_mont = int(m_m.group(1))
            if want_wrong:
                if probe_kind in ("nen3215_too_flat", "nen3215_too_steep"):
                    return str(d_buis + 2 * d_iso + 2 * s_mont)  # keep sparing valid so slope trap is evaluated!
                if probe_kind == "sparing_no_2x":
                    return str(d_buis + d_iso + s_mont)
                return str(d_buis)
            return str(d_buis + 2 * d_iso + 2 * s_mont)

    if exercise_id == "oefening-5":
        if want_wrong and probe_kind not in ("any", "netto_length"):
            return None
        if re.search(r"zaag|bruto|lengte", ctx):
            src = context + " " + page_text
            m_net = re.search(r"netto[^0-9]{0,20}(\d{2,4})(?:[.,](\d+))?", src, re.I)
            m_toe = re.search(r"(?:zaagtoeslag|toeslag)[^0-9]{0,20}(\d{1,3})(?:[.,](\d+))?", src, re.I)
            netto = int(m_net.group(1)) if m_net else 600
            toeslag = int(m_toe.group(1)) if m_toe else 10
            if want_wrong:
                return str(netto)
            return str(netto + toeslag)
        if re.search(r"aantal|stuks", ctx):
            if want_wrong:
                return "99"
            m_qty = re.search(r"(\d+)\s*(?:×|x|stuks|st\.)", context, re.I)
            return m_qty.group(1) if m_qty else "2"

    return None


class OpaqueBoxExerciseDriver:
    """4-layer domain-knowledge-guided opaque-box walkthrough & probe driver."""

    def __init__(
        self,
        target: Page | Frame,
        profile: ViewportProfile,
        telemetry: TelemetryCollector,
        exercise_id: str | None = None,
    ) -> None:
        self.target = target
        self.profile = profile
        self.telemetry = telemetry
        self.handle = ExerciseHandle(target, exercise_id)
        self.exercise_id = exercise_id or self.handle.exercise_id_attr()

    def _snapshot(self) -> dict[str, Any]:
        return self.target.evaluate(
            _SNAPSHOT_CONTROLS_JS,
            {"rootSelector": self.handle.root_selector},
        )

    def _set_input_value(self, loc: Locator, ctrl: dict[str, Any], val: str) -> None:
        if ctrl["inputType"] == "range":
            num = val.replace(",", ".")
            loc.fill(num)
            loc.dispatch_event("input")
            loc.dispatch_event("change")
        else:
            loc.fill(val)
            loc.dispatch_event("input")
            loc.dispatch_event("change")

    def _click_visible_submit_if_any(self, controls: list[dict[str, Any]], actions_log: list[str]) -> bool:
        for c in controls:
            if c["tag"] == "button" and not c["isSvg"] and _SUBMIT_BTN_RE.search(c["text"]):
                loc = _locate_snapshot_control(self.handle.root, c)
                if loc is not None and loc.is_visible() and loc.is_enabled():
                    activate(loc, self.profile)
                    settle_frames(self.target)
                    actions_log.append(f"submit:{c['text']!r}")
                    return True
        return False

    def trigger_wrong_probe(self, probe_kind: str = "any") -> WrongProbeOutcome:
        """Deliberately submit a normatively wrong answer and observe error/feedback."""
        err_before = self.handle.error_count()
        fb_before = self.handle.feedback()
        actions_log: list[str] = []

        def _triggered_new_error(fb: FeedbackState, err_after: int) -> bool:
            if err_after > err_before:
                return True
            if fb.tone == "error" and (fb_before.tone != "error" or fb.text != fb_before.text):
                return True
            return False

        # Walk across initial view + visible tabs if needed to locate matching control
        tabs = self.handle.discover_step_tabs()
        tab_attempts = [None, *tabs] if tabs else [None]

        for tab in tab_attempts:
            if tab is not None:
                with contextlib.suppress(Exception):
                    if tab.is_visible() and not tab.is_disabled():
                        activate(tab, self.profile)
                        settle_frames(self.target)

            snap = self._snapshot()
            controls: list[dict[str, Any]] = snap["controls"]
            page_text: str = snap["text"]

            # 1) Try numeric/range inputs matching probe_kind (fill all batch inputs before submitting)
            filled_any_num = False
            for c in controls:
                if c["tag"] != "input" or c["inputType"] not in ("text", "number", "range"):
                    continue
                loc = _locate_snapshot_control(self.handle.root, c)
                if loc is None:
                    continue
                unit = extract_numeric_unit(self.target, loc)
                wrong_val = _compute_dynamic_input_value(
                    self.exercise_id, c["context"], page_text, unit, want_wrong=True, probe_kind=probe_kind
                )
                if wrong_val is not None:
                    self._set_input_value(loc, c, wrong_val)
                    actions_log.append(f"input_wrong:{c['context'][:40]}={wrong_val}")
                    filled_any_num = True
            if filled_any_num:
                fb = self.handle.feedback()
                err_after = self.handle.error_count()
                if _triggered_new_error(fb, err_after):
                    return WrongProbeOutcome(err_before, err_after, fb, "; ".join(actions_log))
                self._click_visible_submit_if_any(controls, actions_log)
                fb = self.handle.feedback()
                err_after = self.handle.error_count()
                if _triggered_new_error(fb, err_after):
                    return WrongProbeOutcome(err_before, err_after, fb, "; ".join(actions_log))

            # 2) Try <select> matching probe_kind (check instant feedback before submitting!)
            for c in controls:
                if c["tag"] != "select":
                    continue
                opt = _match_select_option(
                    self.exercise_id, c["context"], c["options"], want_wrong=True, probe_kind=probe_kind
                )
                if opt is None:
                    continue
                loc = _locate_snapshot_control(self.handle.root, c)
                if loc is None:
                    continue
                loc.select_option(value=opt["value"])
                settle_frames(self.target)
                actions_log.append(f"select_wrong:{c['context'][:40]}={opt['text']!r}")
                fb = self.handle.feedback()
                err_after = self.handle.error_count()
                if _triggered_new_error(fb, err_after):
                    return WrongProbeOutcome(err_before, err_after, fb, "; ".join(actions_log))
                self._click_visible_submit_if_any(controls, actions_log)
                fb = self.handle.feedback()
                err_after = self.handle.error_count()
                if _triggered_new_error(fb, err_after):
                    return WrongProbeOutcome(err_before, err_after, fb, "; ".join(actions_log))

            # 3) Try wrong choice buttons or tap-select-place mismatch
            wrong_btn_pat = {
                "non_iso_scale": r"1\s*:\s*3|1\s*:\s*4|3\s*:\s*1",
                "american_projection": r"amerikaan|derde\s*kwadrant|3e\s*kwadrant",
                "overbemating": r"behouden|laten\s*staan",
                "swapped_fit": r"h7\s*/?\s*p6|perspassing",
                "nen1010_switch_n": r"\bN\b.*blauw|blauw",
                "nen1010_missing_pe": r"zonder\s*pe|geen\s*aarde",
                "iec60445_1_5_wcd": r"1[.,]5\s*mm",
                "legionella": r"boven\s*warm|niet\s*scheiden|laten\s*zitten",
                "concrete_beam": r"boren\s*door|door\s*betonbalk",
                "vent_low": r"laagste|onderin|retour\s*onder",
                "wrong_material": r"s235jr|din\s*933|4\.6",
            }.get(probe_kind, r"1\s*:\s*3|1\s*:\s*4|amerikaan|boren\s*door|boven\s*warm|zonder\s*pe|1[.,]5\s*mm|din\s*933|rev\.?\s*a\b|concept|negeren|behouden|fout")

            rx = re.compile(wrong_btn_pat, re.I)
            for c in controls:
                if c["tag"] == "button" and not c["isSvg"] and not _SUBMIT_BTN_RE.search(c["text"]) and not _TAB_BTN_RE.search(c["text"]):
                    if rx.search(c["text"]) or rx.search(c["context"]):
                        loc = _locate_snapshot_control(self.handle.root, c)
                        if loc is not None and loc.is_visible() and loc.is_enabled():
                            activate(loc, self.profile)
                            settle_frames(self.target)
                            actions_log.append(f"btn_wrong:{c['text']!r}")
                            self._click_visible_submit_if_any(self._snapshot()["controls"], actions_log)
                            fb = self.handle.feedback()
                            err_after = self.handle.error_count()
                            if err_after > err_before or fb.tone == "error":
                                return WrongProbeOutcome(err_before, err_after, fb, "; ".join(actions_log))

            # 4) Try SVG hotspot -> wrong drawer button OR deliberate chip-to-wrong-slot mismatch
            svg_spots = [c for c in controls if c["isSvg"]]
            palette_btns = [
                c for c in controls
                if c["tag"] == "button" and not c["isSvg"]
                and not _SUBMIT_BTN_RE.search(c["text"])
                and not _NEXT_PHASE_BTN_RE.search(c["text"])
                and not _TAB_BTN_RE.search(c["text"])
                and c["dataAttrs"].get("role") != "tab"
            ]
            if svg_spots and palette_btns:
                # Pick first palette chip and intentionally tap a non-matching SVG slot
                chip = palette_btns[0]
                chip_loc = _locate_snapshot_control(self.handle.root, chip)
                if chip_loc is not None:
                    activate(chip_loc, self.profile)
                    settle_frames(self.target)
                    for spot in reversed(svg_spots):
                        if chip["text"].lower() not in spot["context"].lower():
                            spot_loc = _locate_snapshot_control(self.handle.root, spot)
                            if spot_loc is not None:
                                activate(spot_loc, self.profile)
                                settle_frames(self.target)
                                actions_log.append(f"mismatch:{chip['text']!r}->{spot['context'][:30]!r}")
                                fb = self.handle.feedback()
                                err_after = self.handle.error_count()
                                if err_after > err_before or fb.tone == "error":
                                    return WrongProbeOutcome(err_before, err_after, fb, "; ".join(actions_log))

            if svg_spots:
                # Target-first: click first SVG hotspot, then click a wrong button if revealed
                spot = svg_spots[0]
                spot_loc = _locate_snapshot_control(self.handle.root, spot)
                if spot_loc is not None:
                    activate(spot_loc, self.profile)
                    settle_frames(self.target)
                    sub_snap = self._snapshot()
                    for c in sub_snap["controls"]:
                        if c["tag"] == "button" and not c["isSvg"] and rx.search(c["text"] + " " + c["context"]):
                            bl = _locate_snapshot_control(self.handle.root, c)
                            if bl is not None:
                                activate(bl, self.profile)
                                settle_frames(self.target)
                                actions_log.append(f"hotspot_wrong:{c['text']!r}")
                                self._click_visible_submit_if_any(self._snapshot()["controls"], actions_log)
                                fb = self.handle.feedback()
                                err_after = self.handle.error_count()
                                if err_after > err_before or fb.tone == "error":
                                    return WrongProbeOutcome(err_before, err_after, fb, "; ".join(actions_log))

        raise AssertionError(
            f"OpaqueBoxExerciseDriver could not trigger wrong probe {probe_kind!r} "
            f"in {self.exercise_id} (actions={actions_log}, feedback={self.handle.feedback()})"
        )

    def _match_palette_to_svg_slot(
        self,
        palette_btns: list[dict[str, Any]],
        svg_spots: list[dict[str, Any]],
        tried_pairs: set[tuple[str, str]],
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        """Match a palette chip/tool to its normatively correct SVG target slot."""
        # Domain keyword matching between chip text and SVG slot aria-label/context FIRST
        domain_pairs: list[tuple[str, str]] = [
            # Ex 1 European views (direct aria-label match)
            (r"vooraanzicht", r"vooraanzicht"),
            (r"bovenaanzicht", r"bovenaanzicht"),
            (r"linkerzijaanzicht", r"linkerzijaanzicht"),
            # Ex 1 line types
            (r"01\.2|zichtbare", r"zichtbare|contour|buiten|rand|01\.2"),
            (r"02\.1|onzichtbare|verborgen", r"onzichtbare|verborgen|boring|gat|02\.1"),
            (r"04\.1|hartlijn", r"hartlijn|symmetrie|midden|as|04\.1"),
            # Ex 2 dimensioning / roughness
            (r"verwijder|overbemating|hulpmaat", r"overbemating|keten|dubbel"),
            (r"ø|Ø|diameter", r"diameter|as|boring|30"),
            (r"\bR\b|straal|radius", r"straal|afronding|radius"),
            (r"m10|schroefdraad", r"schroefdraad|tapgat|m10"),
            (r"ra\s*1[.,]6|ruwheid", r"pasvlak|ruwheid|lager|ra"),
            # Ex 3 7 IEC 60617 symbols (word-bounded \bschakelaar\b avoids hoofdschakelaar/aardlekschakelaar)
            (r"hoofdschakelaar", r"hoofdschakelaar|ingang|hoofd"),
            (r"aardlek|30\s*ma", r"aardlek|als|30\s*ma"),
            (r"automaat|b16", r"automaat|b16|eindgroep"),
            (r"enkelpolig|\bschakelaar\b", r"enkelpolig|\bschakelaar\b|deur|lichtschakelaar"),
            (r"wcd|wandcontact", r"wcd|wandcontact|werkbank|stopcontact"),
            (r"lichtpunt|lamp", r"lichtpunt|plafond|verlichting|lamp"),
            (r"noodstop", r"noodstop|nood|machine"),
            # Ex 4 P&ID appendages
            (r"afsluiter", r"afsluiter|toevoer|hoofdleiding"),
            (r"terugslag|keerklep", r"terugslag|keerklep|pomp|pers"),
            (r"ontlucht", r"ontlucht|hoogste"),
            # Ex 5 6 position balloons
            (r"\b(?:pos\.?\s*)?1\b", r"\b(?:pos\.?\s*)?1\b|frame|basisframe|koker"),
            (r"\b(?:pos\.?\s*)?2\b", r"\b(?:pos\.?\s*)?2\b|steun|lagerbok|console"),
            (r"\b(?:pos\.?\s*)?3\b", r"\b(?:pos\.?\s*)?3\b|as\b|loopas|rvs"),
            (r"\b(?:pos\.?\s*)?4\b", r"\b(?:pos\.?\s*)?4\b|looprol|rol|wiel"),
            (r"\b(?:pos\.?\s*)?5\b", r"\b(?:pos\.?\s*)?5\b|bout|m10|4017"),
            (r"\b(?:pos\.?\s*)?6\b", r"\b(?:pos\.?\s*)?6\b|sluitring|ring|7089"),
        ]

        for chip_pat, slot_pat in domain_pairs:
            crx = re.compile(chip_pat, re.I)
            srx = re.compile(slot_pat, re.I)
            for chip in palette_btns:
                if not crx.search(chip["text"] + " " + chip["context"]):
                    continue
                for slot in svg_spots:
                    if slot["dataAttrs"].get("data-placed") == "true" or slot["dataAttrs"].get("data-solved") == "true":
                        continue
                    if srx.search(slot["context"]):
                        key = (chip["text"], slot["context"])
                        if key not in tried_pairs:
                            return chip, slot

        # Exercise 1 spatial fallback for unlabeled European first-angle projection slots
        if self.exercise_id == "oefening-1":
            view_chips = [
                b for b in palette_btns
                if re.search(r"vooraanzicht|bovenaanzicht|linkerzijaanzicht", b["text"], re.I)
            ]
            # Evaluate layout across ALL view slots (excluding line-type targets) so geometry stays stable
            all_view_slots = [
                s for s in svg_spots
                if re.search(r"aanzicht|slot|positie|projectie", s["context"], re.I)
                and not re.search(r"hartlijn|ribbe|lijn", s["context"], re.I)
            ]
            if view_chips and len(all_view_slots) >= 2:
                by_y = sorted(all_view_slots, key=lambda s: s["rect"]["y"])
                by_x = sorted(all_view_slots, key=lambda s: s["rect"]["x"])
                boven_slot = by_y[-1]
                links_slot = by_x[-1]
                voor_slots = [s for s in all_view_slots if s is not boven_slot and s is not links_slot]
                voor_slot = voor_slots[0] if voor_slots else by_y[0]
                for pat, slot in (
                    (r"vooraanzicht", voor_slot),
                    (r"bovenaanzicht", boven_slot),
                    (r"linkerzijaanzicht", links_slot),
                ):
                    if slot["dataAttrs"].get("data-placed") == "true":
                        continue
                    for chip in view_chips:
                        if re.search(pat, chip["text"], re.I):
                            key = (chip["text"], slot["context"])
                            if key not in tried_pairs:
                                return chip, slot

        # Ex 4 highest point spatial match for automatische ontluchter
        if self.exercise_id == "oefening-4" and svg_spots:
            vent_chips = [b for b in palette_btns if re.search(r"ontlucht", b["text"], re.I)]
            unplaced = [s for s in svg_spots if s["dataAttrs"].get("data-placed") != "true" and s["dataAttrs"].get("data-solved") != "true"]
            if vent_chips and unplaced:
                highest = min(unplaced, key=lambda s: s["rect"]["y"])
                key = (vent_chips[0]["text"], highest["context"])
                if key not in tried_pairs:
                    return vent_chips[0], highest

        return None

    def _run_invariants(self, label: str, audit_svg: bool) -> None:
        self.telemetry.assert_clean(label=label)
        assert_no_horizontal_overflow(self.target, label=label)
        if audit_svg:
            assert_no_svg_text_overlaps(
                self.target, root_selector=self.handle.root_selector, label=label
            )

    def complete_exercise(
        self,
        *,
        mode: Literal["pass", "pass_exam", "pass_exam_boundary_80", "fail_exam"] = "pass",
        max_steps: int = 80,
        audit_svg_each_phase: bool = True,
    ) -> DriveReport:
        """Drive an exercise end-to-end strictly through real opaque-box user interactions."""
        want_fail = mode == "fail_exam"
        want_boundary_80 = mode == "pass_exam_boundary_80"
        wrong_budget_for_80 = 2 if want_boundary_80 else 0
        actions_log: list[str] = []
        tried_pairs: set[tuple[str, str]] = set()
        clicked_spots: set[str] = set()
        visited_tabs: set[str] = set()
        filled_inputs: set[str] = set()
        set_selects: set[str] = set()
        set_radios: set[str] = set()
        set_checkboxes: set[str] = set()
        submitted_since_change = False

        self._run_invariants(f"{self.exercise_id}:initial", audit_svg_each_phase)

        for step in range(max_steps):
            if self.handle.is_completed():
                break

            snap = self._snapshot()
            controls: list[dict[str, Any]] = snap["controls"]
            page_text: str = snap["text"]
            progressed_this_step = False
            dirty_form = False

            # A. Handle <select> dropdowns
            for c in controls:
                if c["tag"] != "select":
                    continue
                sig = f"sel:{c['qIndex']}:{c['context'][:50]}"
                if sig in set_selects:
                    continue
                use_wrong = want_fail or (wrong_budget_for_80 > 0)
                opt = _match_select_option(
                    self.exercise_id, c["context"], c["options"], want_wrong=use_wrong
                )
                if opt is None and not want_fail:
                    # Try non-placeholder first option ONLY for practice Ex 1-5, never blind in pass_exam
                    if self.exercise_id != "oefening-6":
                        valid = [o for o in c["options"] if not _is_placeholder_option(o)]
                        opt = valid[0] if valid else None
                if opt is not None and c["value"] != opt["value"]:
                    loc = _locate_snapshot_control(self.handle.root, c)
                    if loc is not None:
                        loc.select_option(value=opt["value"])
                        settle_frames(self.target)
                        set_selects.add(sig)
                        if wrong_budget_for_80 > 0 and not want_fail:
                            wrong_budget_for_80 -= 1
                        actions_log.append(f"select:{c['context'][:30]}={opt['text']!r}")
                        progressed_this_step = True
                        dirty_form = True

            # B. Handle text/decimal/range inputs
            for c in controls:
                if c["tag"] != "input" or c["inputType"] not in ("text", "number", "range"):
                    continue
                sig = f"inp:{c['qIndex']}:{c['context'][:50]}"
                if sig in filled_inputs:
                    continue
                loc = _locate_snapshot_control(self.handle.root, c)
                if loc is None:
                    continue
                unit = extract_numeric_unit(self.target, loc)
                val = _compute_dynamic_input_value(
                    self.exercise_id, c["context"], page_text, unit, want_wrong=want_fail
                )
                if val is not None:
                    self._set_input_value(loc, c, val)
                    filled_inputs.add(sig)
                    actions_log.append(f"input:{c['context'][:30]}={val}")
                    progressed_this_step = True
                    dirty_form = True

            # C. Handle checkboxes (e.g., Ex 6 Fase 3 release package)
            checkboxes = [c for c in controls if c["tag"] == "input" and c["inputType"] == "checkbox"]
            for c in checkboxes:
                sig = f"chk:{c['qIndex']}:{c['context'][:50]}"
                if sig in set_checkboxes:
                    continue
                # Skip BIM discipline layer toggles unless needed
                if self.exercise_id == "oefening-4" and re.search(r"laag|layer|bouw|zichtbaar", c["context"], re.I):
                    continue
                txt = (c["context"] + " " + c["text"]).lower()
                is_obsolete = bool(re.search(r"rev\.?\s*a\b(?!\s*→|\s*->)|concept|klad|verouderd|oud", txt))
                is_release_good = bool(re.search(r"rev\.?\s*b\b|stuklijst|bom|urenverantwoording|archief|definitief", txt))
                should_check = is_obsolete if want_fail else is_release_good
                if self.exercise_id != "oefening-6" and not is_obsolete:
                    should_check = not want_fail
                loc = _locate_snapshot_control(self.handle.root, c)
                if loc is not None:
                    if should_check != c["checked"]:
                        activate(loc, self.profile)
                        settle_frames(self.target)
                        actions_log.append(f"checkbox:{txt[:30]}={should_check}")
                        progressed_this_step = True
                        dirty_form = True
                    set_checkboxes.add(sig)

            # D. Handle radio buttons grouped by name
            radios = [c for c in controls if c["tag"] == "input" and c["inputType"] == "radio"]
            if radios:
                by_name: dict[str, list[dict[str, Any]]] = {}
                for r in radios:
                    nm = r["dataAttrs"].get("name") or f"radio_{r['qIndex']}"
                    by_name.setdefault(nm, []).append(r)
                for nm, grp in by_name.items():
                    if nm in set_radios:
                        continue
                    opts = [{"index": i, "value": str(i), "text": g["context"]} for i, g in enumerate(grp)]
                    use_wrong = want_fail or (wrong_budget_for_80 > 0)
                    chosen = _match_select_option(self.exercise_id, nm + " " + grp[0]["context"], opts, want_wrong=use_wrong)
                    if chosen is None:
                        chosen = opts[-1] if use_wrong else opts[0]
                    target_radio = grp[chosen["index"]]
                    loc = _locate_snapshot_control(self.handle.root, target_radio)
                    if loc is not None:
                        activate(loc, self.profile)
                        settle_frames(self.target)
                        set_radios.add(nm)
                        if wrong_budget_for_80 > 0 and not want_fail:
                            wrong_budget_for_80 -= 1
                        actions_log.append(f"radio:{nm}={target_radio['context'][:30]}")
                        progressed_this_step = True
                        dirty_form = True

            # E. Handle tap-select-place (Palette Chip -> SVG Slot)
            svg_spots = [c for c in controls if c["isSvg"]]
            palette_btns = [
                c for c in controls
                if c["tag"] == "button" and not c["isSvg"]
                and not _SUBMIT_BTN_RE.search(c["text"])
                and not _NEXT_PHASE_BTN_RE.search(c["text"])
                and not _TAB_BTN_RE.search(c["text"])
                and c["dataAttrs"].get("role") != "tab"
                and not re.search(r"^(?:bouw|e-?installatie|w-?installatie|laag)\b", c["text"], re.I)
            ]

            if not progressed_this_step and palette_btns and svg_spots:
                pair = self._match_palette_to_svg_slot(palette_btns, svg_spots, tried_pairs)
                if pair is not None:
                    chip, slot = pair
                    tried_pairs.add((chip["text"], slot["context"]))
                    chip_loc = _locate_snapshot_control(self.handle.root, chip)
                    if chip_loc is not None:
                        activate(chip_loc, self.profile)
                        settle_frames(self.target)
                        # Re-locate slot after chip click in case DOM refreshed
                        snap2 = self._snapshot()
                        slot_match = next(
                            (s for s in snap2["controls"] if s["isSvg"] and s["context"] == slot["context"]),
                            None,
                        )
                        slot_loc = _locate_snapshot_control(self.handle.root, slot_match or slot)
                        if slot_loc is not None:
                            activate(slot_loc, self.profile)
                            settle_frames(self.target)
                            actions_log.append(f"place:{chip['text']!r}->{slot['context'][:25]!r}")
                            progressed_this_step = True

            # F. Handle Target-first SVG hotspots (click hotspot -> solve revealed drawer controls)
            if not progressed_this_step and svg_spots and not any(
                b["dataAttrs"].get("aria-pressed") == "true" for b in palette_btns
            ):
                for spot in svg_spots:
                    spot_key = f"{spot['context']}:{int(spot['rect']['x'])},{int(spot['rect']['y'])}"
                    if spot_key in clicked_spots:
                        continue
                    if spot["dataAttrs"].get("data-solved") == "true" or spot["dataAttrs"].get("data-placed") == "true":
                        clicked_spots.add(spot_key)
                        continue
                    loc = _locate_snapshot_control(self.handle.root, spot)
                    if loc is not None:
                        activate(loc, self.profile)
                        settle_frames(self.target)
                        clicked_spots.add(spot_key)
                        actions_log.append(f"svg_hotspot:{spot['context'][:35]!r}")
                        post_snap = self._snapshot()
                        post_btns = [
                            b for b in post_snap["controls"]
                            if b["tag"] == "button" and not b["isSvg"]
                            and not _SUBMIT_BTN_RE.search(b["text"])
                            and not _NEXT_PHASE_BTN_RE.search(b["text"])
                            and not _TAB_BTN_RE.search(b["text"])
                            and b["dataAttrs"].get("role") != "tab"
                        ]
                        if post_btns:
                            opts = [{"index": i, "value": str(i), "text": b["text"]} for i, b in enumerate(post_btns)]
                            use_wrong = want_fail or (wrong_budget_for_80 > 0)
                            pick = _match_select_option(
                                self.exercise_id, spot["context"], opts, want_wrong=use_wrong
                            )
                            if pick is not None:
                                b_loc = _locate_snapshot_control(self.handle.root, post_btns[pick["index"]])
                                if b_loc is not None:
                                    activate(b_loc, self.profile)
                                    settle_frames(self.target)
                                    if wrong_budget_for_80 > 0 and not want_fail:
                                        wrong_budget_for_80 -= 1
                                    actions_log.append(f"drawer_btn:{post_btns[pick['index']]['text']!r}")
                        progressed_this_step = True
                        break

            # G. Handle standalone choice buttons (e.g., Title Block projection symbol buttons)
            if not progressed_this_step and palette_btns and not svg_spots:
                opts = [{"index": i, "value": str(i), "text": b["text"] + " " + b["context"]} for i, b in enumerate(palette_btns)]
                use_wrong = want_fail or (wrong_budget_for_80 > 0)
                pick = _match_select_option(self.exercise_id, page_text[:200], opts, want_wrong=use_wrong)
                if pick is not None:
                    b = palette_btns[pick["index"]]
                    if b["dataAttrs"].get("aria-pressed") != "true":
                        b_loc = _locate_snapshot_control(self.handle.root, b)
                        if b_loc is not None:
                            activate(b_loc, self.profile)
                            settle_frames(self.target)
                            if wrong_budget_for_80 > 0 and not want_fail:
                                wrong_budget_for_80 -= 1
                            actions_log.append(f"choice_btn:{b['text']!r}")
                            progressed_this_step = True
                            dirty_form = True

            # H. Submit visible check/confirm button ONLY when form state changed or not yet submitted
            if dirty_form:
                submitted_since_change = False
            post_controls = self._snapshot()["controls"]
            if dirty_form or (not progressed_this_step and not submitted_since_change and not self.handle.is_completed()):
                if self._click_visible_submit_if_any(post_controls, actions_log):
                    submitted_since_change = True
                    progressed_this_step = True
                    self._run_invariants(f"{self.exercise_id}:step{step}", audit_svg_each_phase)
                    if self.handle.is_completed():
                        break

            # I. Advance to next phase via Next button or unvisited Phase/Step Tab
            if not progressed_this_step:
                post_controls = self._snapshot()["controls"]
                advanced = False
                for c in post_controls:
                    if c["tag"] == "button" and not c["isSvg"] and _NEXT_PHASE_BTN_RE.search(c["text"]):
                        loc = _locate_snapshot_control(self.handle.root, c)
                        if loc is not None and loc.is_visible() and loc.is_enabled():
                            activate(loc, self.profile)
                            settle_frames(self.target)
                            actions_log.append(f"next:{c['text']!r}")
                            set_selects.clear()
                            filled_inputs.clear()
                            set_radios.clear()
                            set_checkboxes.clear()
                            clicked_spots.clear()
                            submitted_since_change = False
                            self._run_invariants(f"{self.exercise_id}:next{step}", audit_svg_each_phase)
                            advanced = True
                            break
                if not advanced:
                    for c in post_controls:
                        if c["dataAttrs"].get("role") == "tab" or (
                            c["tag"] == "button" and not c["isSvg"] and _TAB_BTN_RE.search(c["text"])
                        ):
                            tkey = c["text"]
                            if tkey not in visited_tabs and c["dataAttrs"].get("aria-selected") != "true":
                                loc = _locate_snapshot_control(self.handle.root, c)
                                if loc is not None and loc.is_visible() and loc.is_enabled():
                                    activate(loc, self.profile)
                                    settle_frames(self.target)
                                    visited_tabs.add(tkey)
                                    actions_log.append(f"tab:{tkey!r}")
                                    set_selects.clear()
                                    filled_inputs.clear()
                                    set_radios.clear()
                                    set_checkboxes.clear()
                                    clicked_spots.clear()
                                    submitted_since_change = False
                                    self._run_invariants(f"{self.exercise_id}:tab:{tkey}", audit_svg_each_phase)
                                    advanced = True
                                    break
                if not advanced:
                    break

        self._run_invariants(f"{self.exercise_id}:final", audit_svg_each_phase)
        items = self.handle.checklist_items()
        done_keys = [it.key for it in items if it.done]
        rem_keys = [it.key for it in items if not it.done]
        completed = self.handle.is_completed()
        exam_res = self.handle.exam_result() if self.exercise_id == "oefening-6" and completed else None

        if not completed:
            fb = self.handle.feedback()
            snap_end = self._snapshot()
            visible_summary = [
                f"{c['tag']}({c['text'] or c['context'][:30]})"
                for c in snap_end["controls"][:12]
            ]
            raise AssertionError(
                f"OpaqueBoxExerciseDriver stalled without completing {self.exercise_id} (mode={mode})!\n"
                f"  Viewport: {self.profile.name} ({self.profile.width}x{self.profile.height})\n"
                f"  Done checklist ({len(done_keys)}): {done_keys}\n"
                f"  Remaining checklist ({len(rem_keys)}): {rem_keys}\n"
                f"  Error count: {self.handle.error_count()}\n"
                f"  Last feedback: tone={fb.tone!r} text={fb.text!r}\n"
                f"  Visible controls: {visible_summary}\n"
                f"  Recent actions: {actions_log[-10:]}"
            )

        return DriveReport(
            exercise_id=self.exercise_id,
            mode=mode,
            steps_taken=len(actions_log),
            completed=completed,
            error_count=self.handle.error_count(),
            done_items=done_keys,
            remaining_items=rem_keys,
            actions_log=actions_log,
            exam_result=exam_res,
        )
