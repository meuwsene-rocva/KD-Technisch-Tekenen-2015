"""Tier 1: Isolated Happy-Path Feature Coverage (59 tests across 10 feature areas).

Derived strictly opaque-box from ORIGINAL_REQUEST.md and PROJECT.md § Interface Contracts § 1-6.
Pure Python 3.12 stdlib + playwright.sync_api (zero pytest dependency).
Exposes ``get_tests(ctx: RunContext) -> list[TestSpec]``.
"""

from __future__ import annotations

import contextlib
import re
from typing import Any

from tests.harness import (
    CANONICAL_FILES,
    DESKTOP,
    FILENAME_TO_EXERCISE_ID,
    HUB_FILE,
    LOGO_EXACT_ALT,
    STANDALONE_EXERCISES,
    STANDALONE_FILES,
    ExerciseHandle,
    HubHandle,
    OpaqueBoxExerciseDriver,
    PageSession,
    RunContext,
    TestSpec,
    activate,
    assert_branding,
    assert_embed_mode,
    assert_locked_standalone,
    assert_no_duplicate_ids,
    assert_no_svg_text_overlaps,
    assert_rocva_logo,
    extract_numeric_unit,
    goto_and_wait,
    open_in_canvas_iframe,
    open_session,
    settle_frames,
)

EX1 = STANDALONE_EXERCISES["oefening-1"]
EX2 = STANDALONE_EXERCISES["oefening-2"]
EX3 = STANDALONE_EXERCISES["oefening-3"]
EX4 = STANDALONE_EXERCISES["oefening-4"]
EX5 = STANDALONE_EXERCISES["oefening-5"]
EX6 = STANDALONE_EXERCISES["oefening-6"]


def _for_each_file(
    ctx: RunContext,
    files: list[str],
    callback: Any,
    *,
    embed: bool = False,
    params: dict[str, str] | None = None,
) -> None:
    """Reuse one Desktop PageSession across multiple files (clearing telemetry per file)."""
    assert files, "Expected >= 1 target file for multi-file test"
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in files:
            session.telemetry.clear()
            url = ctx.url_for(fname, embed=embed, params=params)
            goto_and_wait(session, url)
            callback(session, fname)
            session.telemetry.assert_clean(label=fname)


def _open_tab_matching(handle: ExerciseHandle, pattern: str) -> bool:
    rx = re.compile(pattern, re.I)
    for tab in handle.discover_step_tabs():
        txt = re.sub(r"\s+", " ", tab.inner_text()).strip()
        if rx.search(txt):
            activate(tab, DESKTOP)
            settle_frames(handle.target)
            return True
    return False


def _assert_terms_present(text: str, required_groups: list[tuple[str, str]], label: str) -> None:
    missing: list[str] = []
    for desc, pat in required_groups:
        if not re.search(pat, text, re.I):
            missing.append(desc)
    assert not missing, f"[{label}] Missing required domain/KD terminology: {missing}"


# ===========================================================================
# Area 1A — Branding & Packaging (F01-F04): 7 Tests
# ===========================================================================

def _t1_bp01_repo_hygiene_and_canonical_docs_files(ctx: RunContext) -> None:
    if not ctx.base_url:
        assert ctx.repo_root is not None
        gitignore = ctx.repo_root / ".gitignore"
        assert gitignore.is_file(), f"Missing .gitignore at {gitignore}"
        gi_text = gitignore.read_text(encoding="utf-8")
        for token in (".agents", "PROJECT.md", "TEST_INFRA.md", "TEST_READY.md"):
            assert token in gi_text, f".gitignore missing required exclusion {token!r}"

        nojekyll = ctx.docs_dir / ".nojekyll"
        assert nojekyll.is_file(), f"Missing docs/.nojekyll at {nojekyll}"

        readme = ctx.repo_root / "README.md"
        assert readme.is_file() and len(readme.read_text(encoding="utf-8").strip()) > 0, (
            f"Missing or empty README.md at {readme}"
        )

        for fname in ctx.active_canonical_files():
            fpath = ctx.docs_dir / fname
            assert fpath.is_file(), f"Missing canonical deliverable file: {fpath}"

    def _check(session: PageSession, fname: str) -> None:
        meta = session.page.evaluate(
            """() => ({
              lang: (document.documentElement.getAttribute('lang') || '').toLowerCase(),
              hasUtf8: !!document.querySelector('meta[charset]')
                && (document.querySelector('meta[charset]').getAttribute('charset') || '').toLowerCase() === 'utf-8',
            })"""
        )
        assert meta["lang"].startswith("nl"), f"[{fname}] Expected <html lang='nl'>, got {meta['lang']!r}"
        assert meta["hasUtf8"], f"[{fname}] Missing <meta charset='UTF-8'>"

    _for_each_file(ctx, ctx.active_canonical_files(), _check)


def _t1_bp02_tailwind_cdn_and_brand_palette_colors(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        has_tw_script = session.page.evaluate(
            "() => !!document.querySelector('script[src*=\"cdn.tailwindcss.com\"]')"
        )
        assert has_tw_script, f"[{fname}] Missing Tailwind v3 Play CDN <script src='https://cdn.tailwindcss.com'>"
        assert_branding(session.page, label=fname)

    _for_each_file(ctx, ctx.active_canonical_files(), _check)


def _t1_bp03_rocva_branding_copy_and_dutch_language(ctx: RunContext) -> None:
    bad_en_re = re.compile(r"^(?:reset|submit|try again|check answer|sound on|sound off)$", re.I)

    def _check(session: PageSession, fname: str) -> None:
        title = session.page.title().strip()
        assert len(title) >= 5, f"[{fname}] <title> is missing or too short: {title!r}"
        body_text = session.page.locator("body").inner_text()
        assert "MBO College Westpoort" in body_text, f"[{fname}] Missing 'MBO College Westpoort' in visible text"
        assert "ROC van Amsterdam" in body_text, f"[{fname}] Missing 'ROC van Amsterdam' in visible text"

        btn_texts: list[str] = session.page.evaluate(
            """() => Array.from(document.querySelectorAll('button'))
              .filter(b => window.getComputedStyle(b).display !== 'none')
              .map(b => (b.textContent || '').replace(/\\s+/g, ' ').trim())
              .filter(Boolean)"""
        )
        untranslated = [t for t in btn_texts if bad_en_re.match(t)]
        assert not untranslated, f"[{fname}] Untranslated English button label(s): {untranslated}"

    _for_each_file(ctx, ctx.active_canonical_files(), _check)


def _t1_bp04_inline_base64_rocva_logo_integrity(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        assert_rocva_logo(session.page, min_logo_count=1, require_exact_alt=True, label=fname)

    _for_each_file(ctx, ctx.active_canonical_files(), _check)


def _t1_bp05_standalone_zero_external_assets_or_local_fetches(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        dom_issues: list[str] = session.page.evaluate(
            """() => {
              const issues = [];
              for (const img of document.querySelectorAll('img')) {
                const s = (img.getAttribute('src') || '').trim();
                if (!s.startsWith('data:image/')) issues.push('non-data img: ' + s);
              }
              for (const sc of document.querySelectorAll('script[src]')) {
                const s = (sc.getAttribute('src') || '').trim();
                if (!s.startsWith('https://cdn.tailwindcss.com')) issues.push('unexpected script src: ' + s);
              }
              for (const lk of document.querySelectorAll('link[rel="stylesheet"]')) {
                const h = (lk.getAttribute('href') || '').trim();
                if (!h.startsWith('https://fonts.googleapis.com')) issues.push('unexpected stylesheet: ' + h);
              }
              for (const m of document.querySelectorAll('audio, video, source')) {
                const s = (m.getAttribute('src') || '').trim();
                if (s && !s.startsWith('data:')) issues.push('external media: ' + s);
              }
              return issues;
            }"""
        )
        assert not dom_issues, f"[{fname}] Standalone packaging DOM violations: {dom_issues}"
        assert not session.telemetry.disallowed_requests, (
            f"[{fname}] Disallowed network requests: {session.telemetry.disallowed_requests}"
        )

    _for_each_file(ctx, ctx.active_canonical_files(), _check)


def _t1_bp06_zero_console_page_and_network_errors(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        session.page.wait_for_timeout(300)
        session.telemetry.assert_clean(label=fname)

    _for_each_file(ctx, ctx.active_canonical_files(), _check)


def _t1_bp07_namespace_and_exercise_scope_contract(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        ex_id = FILENAME_TO_EXERCISE_ID[fname]
        n = ex_id.split("-")[1]
        info = session.page.evaluate(
            """(n) => {
              const el = document.querySelector(`#ex${n}-app.ex${n}-scope[data-exercise-id="oefening-${n}"]`);
              if (!el) return { found: false };
              const api = el.__exerciseApi;
              const hasReset = !!(api && typeof api.reset === 'function');
              const hasProgress = !!(api && typeof api.getProgress === 'function');
              let prog = null;
              let progErr = null;
              if (hasProgress) {
                try { prog = api.getProgress(); } catch (e) { progErr = String(e); }
              }
              return { found: true, hasReset, hasProgress, progTruthy: Boolean(prog && typeof prog === 'object'), progErr };
            }""",
            n,
        )
        assert info["found"], f"[{fname}] Missing scoped root #ex{n}-app.ex{n}-scope[data-exercise-id='oefening-{n}']"
        assert info["hasReset"], f"[{fname}] root.__exerciseApi.reset function missing"
        assert info["hasProgress"], f"[{fname}] root.__exerciseApi.getProgress function missing"
        assert not info["progErr"], f"[{fname}] getProgress() threw: {info['progErr']}"
        assert info["progTruthy"], f"[{fname}] getProgress() did not return a truthy object"

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


# ===========================================================================
# Area 1B — Canvas Embed & Locked Isolation (F05, F08): 6 Tests
# ===========================================================================

def _t1_em01_normal_mode_shows_footer_and_no_embed_flag(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        assert_embed_mode(session.page, expect_embed=False, label=fname)

    _for_each_file(ctx, ctx.active_canonical_files(), _check, embed=False)


def _t1_em02_query_param_embed_true_activates_embed_mode(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        assert_embed_mode(session.page, expect_embed=True, label=f"{fname}?embed=true")

    _for_each_file(ctx, ctx.active_canonical_files(), _check, embed=True)


def _t1_em03_query_param_embed_false_or_unknown_stays_normal(ctx: RunContext) -> None:
    subset = [f for f in (HUB_FILE, EX1, EX6) if ctx.has_file(f)]
    if not subset:
        subset = ctx.active_canonical_files()[:1]
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in subset:
            for q in ({"embed": "false"}, {"mode": "embed"}):
                session.telemetry.clear()
                goto_and_wait(session, ctx.url_for(fname, params=q))
                assert_embed_mode(session.page, expect_embed=False, label=f"{fname}?{q}")
                session.telemetry.assert_clean(label=f"{fname}?{q}")


def _t1_em04_real_iframe_host_auto_detects_embed_without_query(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in ctx.active_canonical_files():
            session.telemetry.clear()
            host = ctx.app_server if ctx.app_server is not None else ctx.host_server
            target_url = ctx.url_for(fname, embed=False)
            frame = open_in_canvas_iframe(session, target_url, host_server=host)
            assert_embed_mode(frame, expect_embed=True, label=f"iframe:{fname}")
            session.telemetry.assert_clean(label=f"iframe:{fname}")


def _t1_em05_locked_standalone_attribute_on_all_six_exercises(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        if fname == HUB_FILE:
            hub = HubHandle(session.page)
            assert hub.is_present(), "Hub index.html missing visible [data-hub='true']"
            assert session.page.locator('[data-locked-standalone="true"]').count() == 0 or (
                len(hub.launch_card_ids()) == 6
            ), "Hub must expose 6 launch cards"
        else:
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            loc = session.page.locator(f'[data-exercise-id="{ex_id}"][data-locked-standalone="true"]')
            assert loc.count() == 1, f"[{fname}] Missing [data-exercise-id='{ex_id}'][data-locked-standalone='true']"

    _for_each_file(ctx, ctx.active_canonical_files(), _check)


def _t1_em06_locked_standalone_zero_cross_exercise_navigation(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        assert_locked_standalone(session.page, current_filename=fname, label=fname)

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


# ===========================================================================
# Area 1C — HUD, Ergonomics & Active Learning Loop (F06, F07): 7 Tests
# ===========================================================================

def _t1_hd01_progress_checklist_presence_and_initial_state(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        handle = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
        cl = handle.root.locator('[data-role="checklist"]')
        assert cl.count() == 1 and cl.first.is_visible(), f"[{fname}] Checklist container not visible"
        items = handle.checklist_items()
        min_items = 3 if fname == EX6 else 2
        assert len(items) >= min_items, f"[{fname}] Expected >= {min_items} checklist items, got {len(items)}"
        for it in items:
            assert it.key, f"[{fname}] Empty data-checklist-item key"
            assert it.text, f"[{fname}] Empty checklist text for {it.key!r}"
            assert not it.done, f"[{fname}] Checklist item {it.key!r} should start data-done='false'"

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


def _t1_hd02_error_counter_and_feedback_live_region_contract(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        handle = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
        assert handle.error_count() == 0, f"[{fname}] Initial error-count must be 0"
        fb = handle.feedback()
        assert fb.role == "status", f"[{fname}] feedback role={fb.role!r} != 'status'"
        assert fb.aria_live == "polite", f"[{fname}] feedback aria-live={fb.aria_live!r} != 'polite'"
        assert fb.tone in ("neutral", "info"), f"[{fname}] Initial feedback tone={fb.tone!r} not in neutral/info"

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


def _t1_hd03_reset_button_and_mute_toggle_initial_contract(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        handle = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
        handle.assert_hud_contract()

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


def _t1_hd04_completion_panel_initially_hidden(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        handle = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
        assert not handle.is_completed(), f"[{fname}] completion-panel must be hidden on initial load"
        if fname == EX6:
            assert not handle.certificate().is_visible(), f"[{fname}] certificate must be hidden initially"

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


def _t1_hd05_workplace_inline_svg_rendered_dimensions(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        handle = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
        svg_info = handle.root.evaluate(
            """(root) => Array.from(root.querySelectorAll('svg')).map(svg => {
              const r = svg.getBoundingClientRect();
              const prims = svg.querySelectorAll('path, rect, circle, ellipse, line, polyline, polygon').length;
              return { w: r.width, h: r.height, viewBox: svg.getAttribute('viewBox') || '', prims };
            })"""
        )
        qualifying = [s for s in svg_info if s["w"] > 200 and s["h"] > 150 and s["viewBox"] and s["prims"] >= 8]
        assert qualifying, (
            f"[{fname}] Expected >= 1 workplace inline <svg> with w>200, h>150, valid viewBox, >=8 primitives; "
            f"found: {svg_info}"
        )

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


def _t1_hd06_interactive_svg_controls_accessibility_contract(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        handle = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
        total_found = 0
        tabs = handle.discover_step_tabs()
        visits = [None, *tabs] if len(tabs) > 1 else [None]
        first_keyboard_tested = False

        for tab in visits:
            if tab is not None and tab.is_visible() and not tab.is_disabled():
                activate(tab, DESKTOP)
                settle_frames(session.page)
            items = handle.root.evaluate(
                """(root) => Array.from(root.querySelectorAll('svg [data-interactive="true"]'))
                  .filter(el => {
                    let cur = el;
                    while (cur && cur.nodeType === 1) {
                      const cs = window.getComputedStyle(cur);
                      if (cs.display === 'none' || cs.visibility === 'hidden') return false;
                      cur = cur.parentElement;
                    }
                    return true;
                  })
                  .map(el => ({
                    tag: el.tagName.toLowerCase(),
                    id: el.id || '',
                    role: el.getAttribute('role') || '',
                    tabindex: el.getAttribute('tabindex') || '',
                    ariaLabel: (el.getAttribute('aria-label') || '').trim(),
                  }))"""
            )
            for it in items:
                total_found += 1
                assert it["role"] == "button", f"[{fname}] SVG control {it} missing role='button'"
                assert it["tabindex"] == "0", f"[{fname}] SVG control {it} missing tabindex='0'"
                assert len(it["ariaLabel"]) >= 3, f"[{fname}] SVG control {it} missing meaningful aria-label"

            if items and not first_keyboard_tested:
                first_loc = handle.root.locator('svg [data-interactive="true"]').first
                if first_loc.is_visible():
                    first_loc.focus()
                    session.page.keyboard.press("Enter")
                    settle_frames(session.page)
                    first_keyboard_tested = True

        assert total_found >= 1, f"[{fname}] Expected >= 1 visible svg [data-interactive='true'] control"

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


def _t1_hd07_zero_dnd_only_traps_and_accessible_labels(ctx: RunContext) -> None:
    def _check(session: PageSession, fname: str) -> None:
        handle = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
        audit = handle.root.evaluate(
            """(root) => {
              const draggables = Array.from(root.querySelectorAll('[draggable="true"]')).map(el => ({
                tag: el.tagName.toLowerCase(),
                text: (el.textContent || '').trim().slice(0, 40),
                isButtonLike: el.tagName === 'BUTTON' || el.getAttribute('role') === 'button',
              }));
              const unlabeledSvg = Array.from(root.querySelectorAll('svg [data-interactive="true"]'))
                .filter(el => !(el.getAttribute('aria-label') || '').trim() && !(el.textContent || '').trim())
                .length;
              return { draggables, unlabeledSvg };
            }"""
        )
        dnd_only = [d for d in audit["draggables"] if not d["isButtonLike"]]
        assert not dnd_only, f"[{fname}] Found drag-and-drop-only elements without tap/button semantics: {dnd_only}"
        assert audit["unlabeledSvg"] == 0, f"[{fname}] Found {audit['unlabeledSvg']} interactive SVG controls without label"

    _for_each_file(ctx, ctx.active_standalone_files(), _check)


# ===========================================================================
# Area 1D — Combined Hub (docs/index.html, F16): 6 Tests
# ===========================================================================

def _t1_hb01_hub_root_and_six_launch_cards_complete(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        assert hub.is_present(), "Hub [data-hub='true'] is not visible"
        cards = hub.launch_card_ids()
        expected = [f"oefening-{i}" for i in range(1, 7)]
        assert sorted(cards) == expected, f"Expected 6 launch cards {expected}, got {cards}"
        for ex_id in expected:
            loc = session.page.locator(f'[data-hub-launch="{ex_id}"]').first
            assert loc.is_visible(), f"Hub launch card {ex_id} is not visible"

        txt = hub.root.first.inner_text()
        _assert_terms_present(
            txt,
            [
                ("B1-K1-W1", r"B1-K1-W1"),
                ("B1-K1-W2", r"B1-K1-W2"),
                ("B1-K1-W3", r"B1-K1-W3"),
                ("B1-K1-W4", r"B1-K1-W4"),
                ("P1-K1-W1", r"P1-K1-W1"),
                ("P1-K1-W2", r"P1-K1-W2"),
                ("P2-K1-W1/W2", r"P2-K1-W[12]"),
                ("P3-K1-W2", r"P3-K1-W2"),
                ("P4-K1-W2", r"P4-K1-W2"),
                ("P5-K1-W1/W3", r"P5-K1-W[13]"),
                ("Basis", r"\bBasis\b"),
                ("Basis+", r"Basis\+"),
                ("Gevorderd", r"\bGevorderd\b"),
                ("Gevorderd+", r"Gevorderd\+"),
                ("Praktijkexamen", r"Praktijkexamen"),
            ],
            "T1-HB-01",
        )
        session.telemetry.assert_clean(label="T1-HB-01")


def _t1_hb02_hub_launches_all_six_exercises_directly_in_dom_zero_iframes(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        assert session.page.locator("iframe").count() == 0, "Hub initial menu must contain 0 iframes"

        for i in range(1, 7):
            ex_id = f"oefening-{i}"
            ex = hub.launch(ex_id, DESKTOP)
            assert session.page.locator("iframe").count() == 0, f"Hub mounted {ex_id} using an <iframe>!"
            ex.assert_hud_contract()
            svg_ok = ex.root.evaluate(
                """(r) => Array.from(r.querySelectorAll('svg')).some(s => {
                  const b = s.getBoundingClientRect();
                  return b.width > 200 && b.height > 150;
                })"""
            )
            assert svg_ok, f"Hub-mounted {ex_id} missing visible workplace SVG (>200x150)"
            hub.back_to_menu(DESKTOP)

        session.telemetry.assert_clean(label="T1-HB-02")


def _t1_hb03_hub_back_button_returns_cleanly_to_keuzemenu(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        ex2 = hub.launch("oefening-2", DESKTOP)
        assert ex2.root.is_visible(), "oefening-2 did not become visible"
        hub.back_to_menu(DESKTOP)
        assert not ex2.root.is_visible(), "oefening-2 remained visible after clicking data-hub-back"
        for i in range(1, 7):
            assert session.page.locator(f'[data-hub-launch="oefening-{i}"]').first.is_visible()
        session.telemetry.assert_clean(label="T1-HB-03")


def _t1_hb04_hub_zero_duplicate_dom_ids_across_all_views(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        assert_no_duplicate_ids(session.page, label="hub:menu")
        hub = HubHandle(session.page)
        for i in range(1, 7):
            ex_id = f"oefening-{i}"
            hub.launch(ex_id, DESKTOP)
            assert_no_duplicate_ids(session.page, label=f"hub:{ex_id}")
            hub.back_to_menu(DESKTOP)
        session.telemetry.assert_clean(label="T1-HB-04")


def _t1_hb05_hub_self_contained_works_without_standalone_files(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        aborted_urls: list[str] = []

        def _abort_sibling(route: Any) -> None:
            aborted_urls.append(route.request.url)
            route.abort()

        session.page.route("**/oefening-*.html*", _abort_sibling)
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        ex1 = hub.launch("oefening-1", DESKTOP)
        ex1.assert_hud_contract()
        hub.back_to_menu(DESKTOP)
        ex6 = hub.launch("oefening-6", DESKTOP)
        ex6.assert_hud_contract()
        assert not aborted_urls, f"Hub tried to fetch sibling HTML files: {aborted_urls}"
        assert_rocva_logo(session.page, label="T1-HB-05")
        session.telemetry.assert_clean(label="T1-HB-05")


def _t1_hb06_hub_embed_mode_preserves_back_navigation_hides_footer(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE, embed=True))
        assert_embed_mode(session.page, expect_embed=True, label="hub?embed=true")
        hub = HubHandle(session.page)
        hub.launch("oefening-1", DESKTOP)
        back_btn = session.page.locator('[data-hub-back="true"]').first
        assert back_btn.is_visible(), "[data-hub-back='true'] must stay visible inside ?embed=true"
        hub.back_to_menu(DESKTOP)
        assert session.page.locator('[data-hub-launch="oefening-6"]').first.is_visible()
        session.telemetry.assert_clean(label="T1-HB-06")


# ===========================================================================
# Area 1E — Exercise 1 (F09): 5 Tests
# ===========================================================================

def _t1_e1_01_kd_codes_and_norm_terminology_present(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX1))
        h = ExerciseHandle(session.page, "oefening-1")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("B1-K1-W1", r"B1-K1-W1"),
                ("B1-K1-W2", r"B1-K1-W2"),
                ("Basis", r"\bBasis\b"),
                ("ISO 5456-2", r"5456-2"),
                ("ISO 128-2/128-24", r"128-(?:24|2)\b"),
                ("ISO 7200", r"7200"),
                ("ISO 5455", r"5455"),
                ("ISO 2768-mK", r"2768-mK"),
                ("Europese projectie", r"Europese\s+projectie"),
                ("onderhoek", r"onderhoek"),
                ("hartlijn", r"hartlijn"),
            ],
            "T1-E1-01",
        )
        session.telemetry.assert_clean(label="T1-E1-01")


def _t1_e1_02_workplace_svg_isometric_bracket_and_a3_sheet(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX1))
        h = ExerciseHandle(session.page, "oefening-1")
        svg_texts = h.root.evaluate(
            """(root) => Array.from(root.querySelectorAll('svg'))
              .filter(s => { const r = s.getBoundingClientRect(); return r.width > 200 && r.height > 150; })
              .map(s => (s.textContent || '').replace(/\\s+/g, ' ').trim())
              .join(' ')"""
        )
        assert svg_texts, "Ex 1 primary workplace SVG (>200x150) has no technical labels"
        assert re.search(r"vooraanzicht|a3|s235jr|onderhoek|montagebeugel|isometr", svg_texts, re.I), (
            f"Ex 1 workplace SVG labels missing expected Dutch technical context: {svg_texts[:200]!r}"
        )
        assert_no_svg_text_overlaps(session.page, label="T1-E1-02")
        session.telemetry.assert_clean(label="T1-E1-02")


def _t1_e1_03_title_block_iso7200_widgets_and_happy_path(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX1))
        h = ExerciseHandle(session.page, "oefening-1")
        _open_tab_matching(h, r"onderhoek|stap\s*1|7200")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        # Solve step 1 (or entire exercise) and verify 0 errors + >=1 checklist item done + success feedback
        snap = drv._snapshot()
        assert len(snap["controls"]) >= 4, (
            f"Ex 1 title block expected >= 4 interactive controls (scale/material/tolerance/symbol), found {len(snap['controls'])}"
        )
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0, f"Ex 1 happy path produced errors: {report.error_count}"
        assert len(report.done_items) >= 1, "Ex 1 happy path did not complete any checklist item"
        session.telemetry.assert_clean(label="T1-E1-03")


def _t1_e1_04_european_projection_view_placement_happy_path(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX1))
        h = ExerciseHandle(session.page, "oefening-1")
        all_txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            all_txt,
            [
                ("Vooraanzicht", r"vooraanzicht"),
                ("Bovenaanzicht", r"bovenaanzicht"),
                ("Linkerzijaanzicht", r"linkerzijaanzicht"),
            ],
            "T1-E1-04",
        )
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        report = drv.complete_exercise(mode="pass")
        assert report.completed and report.error_count == 0
        assert h.all_checklist_done(), "Ex 1 European projection playthrough did not finish all checklist items"
        session.telemetry.assert_clean(label="T1-E1-04")


def _t1_e1_05_iso128_line_types_assignment_happy_path(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX1))
        h = ExerciseHandle(session.page, "oefening-1")
        all_txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            all_txt,
            [
                ("zichtbare ribbe", r"zichtbare\s+ribbe|01\.2"),
                ("onzichtbare/verborgen ribbe", r"(?:onzichtbare|verborgen)\s+ribbe|02\.1"),
                ("hartlijn", r"hartlijn|04\.1"),
            ],
            "T1-E1-05",
        )
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        report = drv.complete_exercise(mode="pass")
        assert report.completed and report.error_count == 0
        assert_no_svg_text_overlaps(session.page, label="T1-E1-05")
        session.telemetry.assert_clean(label="T1-E1-05")


# ===========================================================================
# Area 1F — Exercise 2 (F10): 6 Tests
# ===========================================================================

def _t1_e2_01_kd_codes_and_norm_terminology_present(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        h = ExerciseHandle(session.page, "oefening-2")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("B1-K1-W2", r"B1-K1-W2"),
                ("P1-K1-W1", r"P1-K1-W1"),
                ("P3-K1-W2", r"P3-K1-W2"),
                ("Basis+", r"Basis\+"),
                ("ISO 129-1", r"129-1"),
                ("ISO 286", r"286"),
                ("ISO 21920/1302", r"21920|1302"),
                ("ISO 2768-mK", r"2768-mK"),
                ("lagerhuis", r"lagerhuis"),
                ("aandrijfas", r"aandrijfas"),
                ("Ra 1,6", r"Ra\s*1[.,]6"),
                ("Ø30", r"[Øø]\s*30"),
                ("H7/g6", r"H7\s*/\s*g6"),
                ("H7/p6", r"H7\s*/\s*p6"),
            ],
            "T1-E2-01",
        )
        session.telemetry.assert_clean(label="T1-E2-01")


def _t1_e2_02_workplace_svg_bearing_housing_and_shaft(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        h = ExerciseHandle(session.page, "oefening-2")
        svg_ok = h.root.evaluate(
            """(r) => Array.from(r.querySelectorAll('svg')).some(s => {
              const b = s.getBoundingClientRect();
              return b.width > 200 && b.height > 150;
            })"""
        )
        assert svg_ok, "Ex 2 missing visible bearing-housing & shaft SVG (>200x150)"
        assert h.root.locator('svg [data-interactive="true"]').count() >= 1, (
            "Ex 2 missing interactive SVG hotspots"
        )
        assert_no_svg_text_overlaps(session.page, label="T1-E2-02")
        session.telemetry.assert_clean(label="T1-E2-02")


def _t1_e2_03_dimensioning_symbols_and_ra16_controls(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        h = ExerciseHandle(session.page, "oefening-2")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("overbemating", r"overbemating|maatketen"),
                ("Ø", r"[Øø]"),
                ("R", r"\bR\d|\bR\b|straal"),
                ("M10", r"M10"),
                ("Ra 1,6", r"Ra\s*1[.,]6"),
            ],
            "T1-E2-03",
        )
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-2")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and report.completed
        session.telemetry.assert_clean(label="T1-E2-03")


def _t1_e2_04_iso286_table_verified_phi30_values(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        h = ExerciseHandle(session.page, "oefening-2")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                (">18-30 range", r"18\s*(?:t/m|[-–])\s*30"),
                ("H7 +21 / 30,021", r"\+21|30[.,]021"),
                ("g6 -7/-20 or 29,993/29,980", r"-7|-20|29[.,]993|29[.,]980"),
                ("p6 +35/+22 or 30,035/30,022", r"\+35|\+22|30[.,]035|30[.,]022"),
            ],
            "T1-E2-04",
        )
        # Ensure Ø30 row does NOT display wrong >30-50 mm values (+25/-9/+42) as Ø30 limits
        assert not re.search(r"[Øø]\s*30\s+H7[^.\n]{0,40}\+25", txt, re.I), (
            "ISO 286 table incorrectly displays +25 μm (>30-50 mm row) for Ø30 H7!"
        )
        session.telemetry.assert_clean(label="T1-E2-04")


def _t1_e2_05_h7g6_and_h7p6_calculation_happy_path_dutch_comma(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-2")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0, f"Ex 2 Dutch comma math produced errors: {report.error_count}"
        assert report.completed, "Ex 2 did not complete with verified Dutch comma ISO 286 values"
        session.telemetry.assert_clean(label="T1-E2-05")


def _t1_e2_06_fit_assignment_journal_bearing_vs_press_fit(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        h = ExerciseHandle(session.page, "oefening-2")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("glijlager", r"glijlager"),
                ("perspassing", r"perspassing"),
                ("spelingpassing", r"spelingpassing"),
            ],
            "T1-E2-06",
        )
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-2")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and h.all_checklist_done()
        session.telemetry.assert_clean(label="T1-E2-06")


# ===========================================================================
# Area 1G — Exercise 3 (F11): 5 Tests
# ===========================================================================

def _t1_e3_01_kd_codes_and_nen_iec_norms_present(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX3))
        h = ExerciseHandle(session.page, "oefening-3")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("B1-K1-W2", r"B1-K1-W2"),
                ("P4-K1-W2", r"P4-K1-W2"),
                ("P4-K1-W3", r"P4-K1-W3"),
                ("Gevorderd", r"\bGevorderd\b"),
                ("NEN 1010", r"NEN\s*1010"),
                ("IEC 60617", r"60617"),
                ("IEC 60445", r"60445"),
                ("NEN 5152", r"5152"),
                ("eendraadsschema", r"eendraadsschema"),
                ("groepenkast", r"groepenkast"),
                ("30 mA", r"30\s*mA"),
                ("B16", r"B16"),
            ],
            "T1-E3-01",
        )
        session.telemetry.assert_clean(label="T1-E3-01")


def _t1_e3_02_workplace_svg_floorplan_and_single_line_diagram(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX3))
        h = ExerciseHandle(session.page, "oefening-3")
        svg_ok = h.root.evaluate(
            """(r) => Array.from(r.querySelectorAll('svg')).some(s => {
              const b = s.getBoundingClientRect();
              return b.width > 200 && b.height > 150;
            })"""
        )
        assert svg_ok, "Ex 3 missing workplace floorplan/single-line SVG (>200x150)"
        assert h.root.locator('svg [data-interactive="true"]').count() >= 1, (
            "Ex 3 missing interactive SVG symbol slots"
        )
        assert_no_svg_text_overlaps(session.page, label="T1-E3-02")
        session.telemetry.assert_clean(label="T1-E3-02")


def _t1_e3_03_all_seven_iec60617_symbols_available(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX3))
        h = ExerciseHandle(session.page, "oefening-3")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("hoofdschakelaar", r"hoofdschakelaar"),
                ("aardlekschakelaar 30 mA", r"aardlekschakelaar|ALS.*30\s*mA"),
                ("automaat B16", r"automaat|B16"),
                ("enkelpolige schakelaar", r"enkelpolig"),
                ("geaarde WCD", r"WCD|wandcontactdoos"),
                ("lichtpunt", r"lichtpunt"),
                ("noodstop", r"noodstop"),
            ],
            "T1-E3-03",
        )
        session.telemetry.assert_clean(label="T1-E3-03")


def _t1_e3_04_iec60445_wire_colors_and_cross_sections_controls(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX3))
        h = ExerciseHandle(session.page, "oefening-3")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("bruin (L)", r"bruin"),
                ("blauw (N)", r"blauw"),
                ("groen-geel (PE)", r"groen[- ]?geel"),
                ("zwart (T)", r"zwart"),
                ("2,5 mm²", r"2[.,]5\s*mm"),
                ("1,5 mm²", r"1[.,]5\s*mm"),
                ("eindgroep/groep", r"(?:eind)?groep"),
            ],
            "T1-E3-04",
        )
        session.telemetry.assert_clean(label="T1-E3-04")


def _t1_e3_05_happy_path_symbol_placement_advances_progress(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX3))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-3")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and report.completed
        assert_no_svg_text_overlaps(session.page, label="T1-E3-05")
        session.telemetry.assert_clean(label="T1-E3-05")


# ===========================================================================
# Area 1H — Exercise 4 (F12): 6 Tests
# ===========================================================================

def _t1_e4_01_kd_codes_and_bim_norms_present(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("B1-K1-W1", r"B1-K1-W1"),
                ("P2-K1-W1/W2", r"P2-K1-W[12]"),
                ("P5-K1-W1/W3", r"P5-K1-W[13]"),
                ("Gevorderd", r"\bGevorderd\b"),
                ("NEN 1006", r"1006"),
                ("ISSO 55", r"ISSO\s*55"),
                ("NEN 3215", r"3215"),
                ("BBL/Bouwbesluit", r"\bBBL\b|Bouwbesluit"),
                ("BIM", r"\bBIM\b"),
                ("ISO 10628", r"10628"),
                ("25 °C / legionella", r"25\s*°C|legionella"),
                ("afschot", r"afschot"),
                ("sparing", r"sparing"),
            ],
            "T1-E4-01",
        )
        session.telemetry.assert_clean(label="T1-E4-01")


def _t1_e4_02_workplace_svg_bim_shaft_and_layer_toggles(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        svg_ok = h.root.evaluate(
            """(r) => Array.from(r.querySelectorAll('svg')).some(s => {
              const b = s.getBoundingClientRect();
              return b.width > 200 && b.height > 150;
            })"""
        )
        assert svg_ok, "Ex 4 missing BIM shaft/ceiling workplace SVG"

        # Find discipline layer toggles (Bouw, E, W) via checkboxes or buttons
        toggles_found: list[str] = []
        for label_pat, key in ((r"\bbouw\b", "Bouw"), (r"\be(?:-?installatie)?\b", "E"), (r"\bw(?:-?installatie)?\b", "W")):
            rx = re.compile(label_pat, re.I)
            matched = False
            for loc in (
                h.root.locator('input[type="checkbox"]'),
                h.root.locator('button[aria-pressed], button[data-layer]'),
            ):
                for i in range(loc.count()):
                    el = loc.nth(i)
                    if not el.is_visible():
                        continue
                    el_txt = el.evaluate(
                        "(e) => (e.closest('label')?.textContent || e.textContent || e.getAttribute('aria-label') || '')"
                    )
                    if rx.search(el_txt):
                        activate(el, DESKTOP)
                        settle_frames(session.page)
                        activate(el, DESKTOP)
                        settle_frames(session.page)
                        matched = True
                        break
                if matched:
                    break
            if matched:
                toggles_found.append(key)

        assert len(toggles_found) >= 3, (
            f"Ex 4 expected visible discipline layer toggles for Bouw, E, and W; found {toggles_found}"
        )
        assert_no_svg_text_overlaps(session.page, label="T1-E4-02")
        session.telemetry.assert_clean(label="T1-E4-02")


def _t1_e4_03_three_clashes_present_and_resolvable(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("koud/warm clash", r"koud.*warm|legionella"),
                ("luchtkanaal/kabelgoot clash", r"luchtkanaal|kabelgoot"),
                ("dragende betonbalk clash", r"betonbalk|dragend"),
            ],
            "T1-E4-03",
        )
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-4")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and report.completed
        session.telemetry.assert_clean(label="T1-E4-03")


def _t1_e4_04_nen3215_slope_control_accepts_valid_range(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(txt, [("NEN 3215 afschot", r"3215|afschot"), ("mm/m", r"mm\s*/\s*m")], "T1-E4-04")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-4")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and report.completed
        session.telemetry.assert_clean(label="T1-E4-04")


def _t1_e4_05_sparingmaat_calculation_happy_path(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [("sparingmaat", r"sparing"), ("isolatie", r"isolatie"), ("montage", r"montage")],
            "T1-E4-05",
        )
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-4")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and report.completed
        session.telemetry.assert_clean(label="T1-E4-05")


def _t1_e4_06_iso10628_pid_appendages_present_and_placeable(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("afsluiter", r"afsluiter"),
                ("terugslagklep/keerklep", r"terugslagklep|keerklep"),
                ("automatische ontluchter", r"ontluchter"),
            ],
            "T1-E4-06",
        )
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-4")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and h.all_checklist_done()
        session.telemetry.assert_clean(label="T1-E4-06")


# ===========================================================================
# Area 1I — Exercise 5 (F13): 5 Tests
# ===========================================================================

def _t1_e5_01_kd_codes_and_bom_norms_present(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX5))
        h = ExerciseHandle(session.page, "oefening-5")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("B1-K1-W3", r"B1-K1-W3"),
                ("P1-K1-W2", r"P1-K1-W2"),
                ("P3-K1-W2", r"P3-K1-W2"),
                ("Gevorderd+", r"Gevorderd\+"),
                ("ISO 7573", r"7573"),
                ("ISO 6433", r"6433"),
                ("EN 10025", r"10025"),
                ("ISO 4017", r"4017"),
                ("ISO 7089", r"7089"),
                ("Machinerichtlijn", r"2006/42/EG|Machinerichtlijn"),
                ("S235JR", r"S235JR"),
                ("RVS 304 / 1.4301", r"RVS\s*304|1\.4301"),
                ("stuklijst/BOM", r"stuklijst|\bBOM\b"),
                ("zaaglengte", r"zaaglengte"),
            ],
            "T1-E5-01",
        )
        session.telemetry.assert_clean(label="T1-E5-01")


def _t1_e5_02_workplace_svg_transport_frame_six_components(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX5))
        h = ExerciseHandle(session.page, "oefening-5")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(txt, [("transportframe/looprol", r"transportframe|looprol")], "T1-E5-02")
        svg_targets = h.root.locator('svg [data-interactive="true"]').count()
        assert svg_targets >= 6, f"Ex 5 expected >= 6 interactive SVG component/balloon targets, found {svg_targets}"
        assert_no_svg_text_overlaps(session.page, label="T1-E5-02")
        session.telemetry.assert_clean(label="T1-E5-02")


def _t1_e5_03_iso6433_balloon_placement_happy_path(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX5))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-5")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and report.completed
        assert_no_svg_text_overlaps(session.page, label="T1-E5-03")
        session.telemetry.assert_clean(label="T1-E5-03")


def _t1_e5_04_bom_table_and_bruto_zaaglengte_inputs(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX5))
        h = ExerciseHandle(session.page, "oefening-5")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("aantal", r"aantal"),
                ("bruto zaaglengte", r"bruto"),
                ("zaagtoeslag", r"zaagtoeslag|toeslag"),
                ("S235JR", r"S235JR"),
                ("RVS 304 / 1.4301", r"RVS\s*304|1\.4301"),
                ("ISO 4017", r"4017"),
                ("ISO 7089", r"7089"),
            ],
            "T1-E5-04",
        )
        session.telemetry.assert_clean(label="T1-E5-04")


def _t1_e5_05_bom_material_and_order_error_happy_path(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX5))
        h = ExerciseHandle(session.page, "oefening-5")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-5")
        report = drv.complete_exercise(mode="pass")
        assert report.error_count == 0 and h.all_checklist_done()
        session.telemetry.assert_clean(label="T1-E5-05")


# ===========================================================================
# Area 1J — Exercise 6 & Certificate (F14, F15): 6 Tests
# ===========================================================================

def _t1_e6_01_kd_codes_exam_rules_and_norms_present(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("B1-K1-W4", r"B1-K1-W4"),
                ("Crebo 23123", r"23123"),
                ("Praktijkexamen", r"Praktijkexamen"),
                ("Pompunit", r"Pompunit"),
                ("Besturingspaneel", r"Besturingspaneel"),
                ("Revisie B / Rev. B", r"Rev(?:isie)?\.?\s*B"),
                ("80%", r"80\s*%"),
                ("10 punten", r"\b10\b"),
                ("ISO 7200", r"7200"),
                ("ISO 2553", r"2553"),
                ("ECN/wijzigingsverzoek", r"\bECN\b|wijzigingsverzoek"),
                ("urenverantwoording", r"urenverantwoording"),
            ],
            "T1-E6-01",
        )
        session.telemetry.assert_clean(label="T1-E6-01")


def _t1_e6_02_phase1_a2_drawing_audit_five_error_hotspots(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        _open_tab_matching(h, r"fase\s*1|tekening-?audit")
        spots = h.root.locator('svg [data-interactive="true"]').count()
        assert spots >= 5, f"Ex 6 Fase 1 expected >= 5 interactive A2 drawing audit hotspots, found {spots}"
        assert_no_svg_text_overlaps(session.page, label="T1-E6-02")
        session.telemetry.assert_clean(label="T1-E6-02")


def _t1_e6_03_phase2_ecn_revision_table_and_bom_sync_controls(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("ECN / Rev. A -> Rev. B", r"Rev\.?\s*A|ECN|wijzigingsverzoek"),
                ("revisietabel / ISO 7200", r"revisietabel|7200"),
                ("stuklijst / BOM", r"stuklijst|\bBOM\b"),
            ],
            "T1-E6-03",
        )
        session.telemetry.assert_clean(label="T1-E6-03")


def _t1_e6_04_phase3_release_package_and_archiving_controls(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        txt = h.collect_all_tabs_text(DESKTOP)
        _assert_terms_present(
            txt,
            [
                ("Rev. B", r"Rev(?:isie)?\.?\s*B"),
                ("urenverantwoording", r"urenverantwoording"),
                ("archief", r"archief"),
                ("Rev. A / concept block", r"Rev\.?\s*A|concept"),
            ],
            "T1-E6-04",
        )
        session.telemetry.assert_clean(label="T1-E6-04")


def _t1_e6_05_certificate_hidden_before_exam_completion(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        cert = h.certificate()
        assert not h.is_completed(), "Ex 6 completion-panel must be hidden initially"
        assert not cert.is_visible(), "Ex 6 certificate must be hidden initially"
        assert cert.print_btn.count() == 0 or not cert.print_btn.first.is_visible(), (
            "Ex 6 print-btn must not be visible before passing exam"
        )
        session.telemetry.assert_clean(label="T1-E6-05")


def _t1_e6_06_passing_exam_unlocks_complete_rocva_certificate(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")
        drv.complete_exercise(mode="pass_exam")

        res = h.exam_result()
        assert h.is_completed(), "Ex 6 completion-panel not visible after passing exam"
        assert res.score_value is not None and res.score_value >= 8, f"Expected exam score >= 8, got {res}"
        assert res.percent_value is not None and res.percent_value >= 80, f"Expected exam percent >= 80%, got {res}"
        assert res.passed is True, f"Expected data-exam-passed='true', got {res}"

        cert = h.certificate()
        assert cert.is_visible(), "Ex 6 certificate did not unlock on passing score >= 80%"
        assert_rocva_logo(session.page, root_selector='[data-role="certificate"]', label="T1-E6-06:cert-logo")
        cert_txt = cert.panel.first.inner_text()
        assert "MBO College Westpoort" in cert_txt, "Certificate missing 'MBO College Westpoort'"
        assert "23123" in cert_txt, "Certificate missing Crebo '23123'"

        cert.fill_student_name("S. Bakker")
        out_txt = cert.name_output.first.inner_text().strip()
        assert "S. Bakker" in out_txt, f"student-name-output did not update: {out_txt!r}"

        assert cert.print_btn.first.is_visible(), "Certificate print-btn not visible"
        p_txt = cert.print_btn.first.inner_text().strip()
        assert "Printen / Opslaan als PDF" in p_txt, f"Unexpected print-btn label: {p_txt!r}"
        session.telemetry.assert_clean(label="T1-E6-06")


# ===========================================================================
# Uniform Discovery Protocol
# ===========================================================================

def get_tests(ctx: RunContext) -> list[TestSpec]:
    specs: list[TestSpec] = [
        # Area 1A (7)
        TestSpec(1, "T1-BP-01", "Repo hygiene, .nojekyll, .gitignore & canonical 7 HTML files", None, _t1_bp01_repo_hygiene_and_canonical_docs_files),
        TestSpec(1, "T1-BP-02", "Tailwind v3 Play CDN & ROCvA palette (#ED1A3B/#1B1918/#F4F5F7)", None, _t1_bp02_tailwind_cdn_and_brand_palette_colors),
        TestSpec(1, "T1-BP-03", "MBO College Westpoort branding copy & Dutch button labels", None, _t1_bp03_rocva_branding_copy_and_dutch_language),
        TestSpec(1, "T1-BP-04", "Inline base64 ROCvA logo integrity (680x340, 2:1, exact alt)", None, _t1_bp04_inline_base64_rocva_logo_integrity),
        TestSpec(1, "T1-BP-05", "100% standalone packaging: zero external img/audio/local fetches", None, _t1_bp05_standalone_zero_external_assets_or_local_fetches),
        TestSpec(1, "T1-BP-06", "Zero console errors, pageerrors & network failures (all 7 files)", None, _t1_bp06_zero_console_page_and_network_errors),
        TestSpec(1, "T1-BP-07", "exN-app / exN-scope namespace & __exerciseApi contract (Ex 1-6)", None, _t1_bp07_namespace_and_exercise_scope_contract),
        # Area 1B (6)
        TestSpec(1, "T1-EM-01", "Normal mode shows footer & has no embed flag (all 7 files)", None, _t1_em01_normal_mode_shows_footer_and_no_embed_flag),
        TestSpec(1, "T1-EM-02", "?embed=true sets is-embed & hides data-embed-hide (all 7 files)", None, _t1_em02_query_param_embed_true_activates_embed_mode),
        TestSpec(1, "T1-EM-03", "?embed=false & ?mode=embed stay in normal mode", None, _t1_em03_query_param_embed_false_or_unknown_stays_normal),
        TestSpec(1, "T1-EM-04", "Real iframe auto-detects embed mode without ?embed=true (all 7)", None, _t1_em04_real_iframe_host_auto_detects_embed_without_query),
        TestSpec(1, "T1-EM-05", "data-locked-standalone='true' on Ex 1-6 & data-hub on index.html", None, _t1_em05_locked_standalone_attribute_on_all_six_exercises),
        TestSpec(1, "T1-EM-06", "Locked standalone files have zero cross-exercise navigation", None, _t1_em06_locked_standalone_zero_cross_exercise_navigation),
        # Area 1C (7)
        TestSpec(1, "T1-HD-01", "Progress checklist presence & initial data-done='false' (Ex 1-6)", None, _t1_hd01_progress_checklist_presence_and_initial_state),
        TestSpec(1, "T1-HD-02", "Error counter ('0') & ARIA live feedback region (Ex 1-6)", None, _t1_hd02_error_counter_and_feedback_live_region_contract),
        TestSpec(1, "T1-HD-03", "Opnieuw reset button & Geluid aan/uit mute toggle contract (Ex 1-6)", None, _t1_hd03_reset_button_and_mute_toggle_initial_contract),
        TestSpec(1, "T1-HD-04", "Completion panel (and Ex 6 cert) hidden on initial load (Ex 1-6)", None, _t1_hd04_completion_panel_initially_hidden),
        TestSpec(1, "T1-HD-05", "Workplace inline SVG (>200x150, viewBox, >=8 primitives) (Ex 1-6)", None, _t1_hd05_workplace_inline_svg_rendered_dimensions),
        TestSpec(1, "T1-HD-06", "Interactive SVG accessibility (role=button, tabindex=0, aria-label)", None, _t1_hd06_interactive_svg_controls_accessibility_contract),
        TestSpec(1, "T1-HD-07", "Zero drag-and-drop-only traps & labeled SVG controls (Ex 1-6)", None, _t1_hd07_zero_dnd_only_traps_and_accessible_labels),
        # Area 1D (6)
        TestSpec(1, "T1-HB-01", "Hub root & all 6 launch cards with KD codes & level badges", HUB_FILE, _t1_hb01_hub_root_and_six_launch_cards_complete),
        TestSpec(1, "T1-HB-02", "Hub mounts all 6 exercises directly in DOM with 0 iframes", HUB_FILE, _t1_hb02_hub_launches_all_six_exercises_directly_in_dom_zero_iframes),
        TestSpec(1, "T1-HB-03", "Hub back button returns cleanly to keuzemenu", HUB_FILE, _t1_hb03_hub_back_button_returns_cleanly_to_keuzemenu),
        TestSpec(1, "T1-HB-04", "Hub zero duplicate DOM IDs across menu & all 6 mounted views", HUB_FILE, _t1_hb04_hub_zero_duplicate_dom_ids_across_all_views),
        TestSpec(1, "T1-HB-05", "Hub is 100% self-contained (works with sibling routes aborted)", HUB_FILE, _t1_hb05_hub_self_contained_works_without_standalone_files),
        TestSpec(1, "T1-HB-06", "Hub ?embed=true hides footer while keeping back-to-menu visible", HUB_FILE, _t1_hb06_hub_embed_mode_preserves_back_navigation_hides_footer),
        # Area 1E (5)
        TestSpec(1, "T1-E1-01", "Ex 1 KD codes & ISO 5456-2 / 128-2 / 7200 / 5455 / 2768-mK copy", EX1, _t1_e1_01_kd_codes_and_norm_terminology_present),
        TestSpec(1, "T1-E1-02", "Ex 1 workplace SVG isometric bracket & A3 sheet labels", EX1, _t1_e1_02_workplace_svg_isometric_bracket_and_a3_sheet),
        TestSpec(1, "T1-E1-03", "Ex 1 ISO 7200 title block widgets & happy path", EX1, _t1_e1_03_title_block_iso7200_widgets_and_happy_path),
        TestSpec(1, "T1-E1-04", "Ex 1 European projection view placement happy path", EX1, _t1_e1_04_european_projection_view_placement_happy_path),
        TestSpec(1, "T1-E1-05", "Ex 1 ISO 128-2/128-24 line types assignment happy path", EX1, _t1_e1_05_iso128_line_types_assignment_happy_path),
        # Area 1F (6)
        TestSpec(1, "T1-E2-01", "Ex 2 KD codes & ISO 129-1 / 286 / 21920 / Ra 1,6 / Ø30 copy", EX2, _t1_e2_01_kd_codes_and_norm_terminology_present),
        TestSpec(1, "T1-E2-02", "Ex 2 workplace SVG bearing housing & drive shaft hotspots", EX2, _t1_e2_02_workplace_svg_bearing_housing_and_shaft),
        TestSpec(1, "T1-E2-03", "Ex 2 overbemating, Ø/R/M10 & Ra 1,6 controls happy path", EX2, _t1_e2_03_dimensioning_symbols_and_ra16_controls),
        TestSpec(1, "T1-E2-04", "Ex 2 ISO 286-2 table verified Ø30 (>18-30 mm) limits", EX2, _t1_e2_04_iso286_table_verified_phi30_values),
        TestSpec(1, "T1-E2-05", "Ex 2 H7/g6 & H7/p6 calculation happy path with Dutch commas", EX2, _t1_e2_05_h7g6_and_h7p6_calculation_happy_path_dutch_comma),
        TestSpec(1, "T1-E2-06", "Ex 2 fit assignment: glijlager (H7/g6) vs perspassing (H7/p6)", EX2, _t1_e2_06_fit_assignment_journal_bearing_vs_press_fit),
        # Area 1G (5)
        TestSpec(1, "T1-E3-01", "Ex 3 KD codes & NEN 1010 / IEC 60617 / 60445 / NEN 5152 copy", EX3, _t1_e3_01_kd_codes_and_nen_iec_norms_present),
        TestSpec(1, "T1-E3-02", "Ex 3 workplace SVG floorplan & single-line diagram hotspots", EX3, _t1_e3_02_workplace_svg_floorplan_and_single_line_diagram),
        TestSpec(1, "T1-E3-03", "Ex 3 all 7 IEC 60617 / NEN 5152 symbols available", EX3, _t1_e3_03_all_seven_iec60617_symbols_available),
        TestSpec(1, "T1-E3-04", "Ex 3 IEC 60445 wire colors, 2,5/1,5 mm² & eindgroep controls", EX3, _t1_e3_04_iec60445_wire_colors_and_cross_sections_controls),
        TestSpec(1, "T1-E3-05", "Ex 3 happy path symbol & wiring completion", EX3, _t1_e3_05_happy_path_symbol_placement_advances_progress),
        # Area 1H (6)
        TestSpec(1, "T1-E4-01", "Ex 4 KD codes & NEN 1006 / ISSO 55 / NEN 3215 / BBL / 10628 copy", EX4, _t1_e4_01_kd_codes_and_bim_norms_present),
        TestSpec(1, "T1-E4-02", "Ex 4 BIM shaft SVG & Bouw/E/W discipline layer toggles", EX4, _t1_e4_02_workplace_svg_bim_shaft_and_layer_toggles),
        TestSpec(1, "T1-E4-03", "Ex 4 all 3 BIM clashes discoverable & resolvable", EX4, _t1_e4_03_three_clashes_present_and_resolvable),
        TestSpec(1, "T1-E4-04", "Ex 4 NEN 3215 slope control accepts valid 5-10 mm/m range", EX4, _t1_e4_04_nen3215_slope_control_accepts_valid_range),
        TestSpec(1, "T1-E4-05", "Ex 4 sparingmaat dynamic formula happy path", EX4, _t1_e4_05_sparingmaat_calculation_happy_path),
        TestSpec(1, "T1-E4-06", "Ex 4 ISO 10628 P&ID appendages present & placeable", EX4, _t1_e4_06_iso10628_pid_appendages_present_and_placeable),
        # Area 1I (5)
        TestSpec(1, "T1-E5-01", "Ex 5 KD codes & ISO 7573 / 6433 / EN 10025 / 4017 / 7089 copy", EX5, _t1_e5_01_kd_codes_and_bom_norms_present),
        TestSpec(1, "T1-E5-02", "Ex 5 workplace SVG transport frame with 6 component targets", EX5, _t1_e5_02_workplace_svg_transport_frame_six_components),
        TestSpec(1, "T1-E5-03", "Ex 5 ISO 6433 position balloons happy path", EX5, _t1_e5_03_iso6433_balloon_placement_happy_path),
        TestSpec(1, "T1-E5-04", "Ex 5 BOM table, bruto zaaglengte & norm material/fastener fields", EX5, _t1_e5_04_bom_table_and_bruto_zaaglengte_inputs),
        TestSpec(1, "T1-E5-05", "Ex 5 BOM calculation & procurement error fix happy path", EX5, _t1_e5_05_bom_material_and_order_error_happy_path),
        # Area 1J (6)
        TestSpec(1, "T1-E6-01", "Ex 6 KD B1-K1-W4, Crebo 23123, 80%/10 pts, ISO 7200/2553 copy", EX6, _t1_e6_01_kd_codes_exam_rules_and_norms_present),
        TestSpec(1, "T1-E6-02", "Ex 6 Fase 1 A2 drawing audit exposes >= 5 error hotspots", EX6, _t1_e6_02_phase1_a2_drawing_audit_five_error_hotspots),
        TestSpec(1, "T1-E6-03", "Ex 6 Fase 2 ECN Rev. A->B revision table & BOM sync controls", EX6, _t1_e6_03_phase2_ecn_revision_table_and_bom_sync_controls),
        TestSpec(1, "T1-E6-04", "Ex 6 Fase 3 release package & Rev. A/concept blocking controls", EX6, _t1_e6_04_phase3_release_package_and_archiving_controls),
        TestSpec(1, "T1-E6-05", "Ex 6 certificate & print button hidden before exam completion", EX6, _t1_e6_05_certificate_hidden_before_exam_completion),
        TestSpec(1, "T1-E6-06", "Ex 6 passing exam (>=80%) unlocks ROCvA certificate & name sync", EX6, _t1_e6_06_passing_exam_unlocks_complete_rocva_certificate),
    ]
    return specs
