#!/usr/bin/env python3
"""Comprehensive end-to-end Playwright verification across all 7 HTML files in docs/."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from playwright.sync_api import sync_playwright
from tests.harness import (
    DESKTOP,
    IPAD,
    CertificateHandle,
    ExerciseHandle,
    HubHandle,
    LocalStaticServer,
    assert_branding,
    assert_embed_mode,
    assert_locked_standalone,
    assert_no_duplicate_ids,
    assert_no_horizontal_overflow,
    assert_no_svg_text_overlaps,
    assert_rocva_logo,
    assert_touch_targets,
    emulate_print,
    goto_and_wait,
    open_in_canvas_iframe,
    open_session,
    settle_frames,
)

import tempfile
DOCS = REPO / "docs"
PNG_DIR = Path(tempfile.mkdtemp(prefix="kd_tt_verify_"))

ALL_FILES = [
    "index.html",
    "oefening-1-europese-projectie.html",
    "oefening-2-maatvoering-passingen.html",
    "oefening-3-elektrotechniek-eendraadsschema.html",
    "oefening-4-bim-coordinatie-w-installatie.html",
    "oefening-5-samenstelling-stuklijst.html",
    "oefening-6-praktijkexamen-vrijgave.html",
]


def solve_ex1(page, check_wrong=True):
    root = page.locator("#ex1-app")
    # Step 1: Onderhoek (ISO 7200)
    if check_wrong:
        root.locator('[data-tb-select="schaal"]').click()
        root.locator('button[data-tb-option="1:3"]').click()
        assert int(root.locator('[data-role="error-count"]').inner_text()) >= 1
        assert "5455" in root.locator('[data-role="feedback"]').inner_text()
        root.locator('[data-role="reset-btn"]').click()
        assert int(root.locator('[data-role="error-count"]').inner_text()) == 0

    for field, opt in [
        ("schaal", "1:1"),
        ("materiaal", "S235JR"),
        ("tolerantie", "ISO 2768-mK"),
        ("projectie", "europees"),
    ]:
        root.locator(f'[data-tb-select="{field}"]').click()
        btns = root.locator("button[data-tb-option]")
        clicked = False
        for i in range(btns.count()):
            b = btns.nth(i)
            val = (b.get_attribute("data-tb-option") or "").lower()
            lbl = b.inner_text().lower()
            if opt.lower() in val or opt.lower() in lbl or (opt == "europees" and ("europ" in val or "europ" in lbl)):
                b.click()
                clicked = True
                break
        assert clicked, f"Ex1 option {field}={opt} not found"

    # Step 2: Europese projectie
    root.locator("#ex1-tab-2").click()
    for view in ["voor", "boven", "linkerzij"]:
        root.locator(f'[data-view-card="{view}"]').click()
        root.locator(f'[data-proj-slot="{view}"]').click()

    # Step 3: Lijnsoorten
    root.locator("#ex1-tab-3").click()
    for line_id, tool in [("L1", "02.1"), ("L2", "04.1"), ("L3", "02.1"), ("L4", "01.2")]:
        root.locator(f'[data-line-tool="{tool}"]').click()
        root.locator(f'[data-line-target="{line_id}"]').click()
    settle_frames(page)


def solve_ex2(page, check_wrong=True):
    root = page.locator("#ex2-app")
    # Step 1: Overbemating removal + symbols
    if check_wrong:
        root.locator('[data-symbol="rad"]').click()
        root.locator('[data-spot="dia"]').click()
        assert int(root.locator('[data-role="error-count"]').inner_text()) >= 1
        root.locator('[data-role="reset-btn"]').click()

    root.locator('[data-dim-id="right35"]').click()
    root.locator("#ex2-chain-remove").click()
    for sym, spot in [("dia", "dia"), ("rad", "rad"), ("thread", "thread"), ("rough-cut-16", "rough")]:
        root.locator(f'[data-symbol="{sym}"]').click()
        root.locator(f'[data-spot="{spot}"]').click()

    # Step 2: ISO 286-2 table + calculations + assignment
    root.locator("#ex2-tab-step2").click()
    root.locator('[data-iso-row="18-30"]').click()
    root.locator("#ex2-input-smin").fill("0,007")
    root.locator("#ex2-input-smax").fill("0,041")
    root.locator("#ex2-check-g6").click()
    root.locator("#ex2-input-omin").fill("0,001")
    root.locator("#ex2-input-omax").fill("0,035")
    root.locator("#ex2-check-p6").click()
    for fit, app in [("H7/g6", "glijlager"), ("H7/p6", "perspassing")]:
        root.locator(f'button[data-app-target="{app}"][data-fit-choice="{fit}"]').click()
    settle_frames(page)


def solve_ex3(page, check_wrong=True):
    root = page.locator("#ex3-app")
    if check_wrong:
        root.locator('[data-tool="noodstop"]').click()
        root.locator("#ex3-slot-hoofdschakelaar").click()
        assert int(root.locator('[data-role="error-count"]').inner_text()) >= 1
        root.locator('[data-role="reset-btn"]').click()

    placements = [
        ("hoofdschakelaar", "#ex3-slot-hoofdschakelaar"),
        ("als", "#ex3-slot-als"),
        ("b16", "#ex3-slot-b16-g1"),
        ("b16", "#ex3-slot-b16-g2"),
        ("schakelaar", "#ex3-slot-schakelaar"),
        ("wcd", "#ex3-slot-wcd"),
        ("lichtpunt", "#ex3-slot-lichtpunt"),
        ("noodstop", "#ex3-slot-noodstop"),
    ]
    for sym, slot in placements:
        tool_btn = root.locator(f'[data-tool="{sym}"]')
        if tool_btn.get_attribute("aria-pressed") != "true":
            tool_btn.click()
        root.locator(slot).click()

    # Step 2: Conduits & wires
    root.locator("#ex3-tab-step2").click()
    runs = [
        ("L1", "G1", {"L": "2.5", "N": "2.5", "PE": "2.5"}),
        ("L2", "G1", {"L": "2.5", "T": "1.5"}),
        ("L3", "G1", {"T": "1.5", "N": "2.5", "PE": "2.5"}),
        ("L4", "G1", {"L": "2.5", "N": "2.5", "PE": "2.5"}),
        ("L5", "G2", {"L": "2.5", "N": "2.5", "PE": "2.5"}),
    ]
    for run_id, grp, wires in runs:
        root.locator(f"#ex3-run-btn-{run_id}").click()
        act_btn = root.locator("#ex3-activate-run-btn")
        if act_btn.is_visible() and act_btn.is_enabled():
            act_btn.click()
        root.locator(f'[data-group-choice="{grp}"]').click()
        for wk in ["L", "N", "PE", "T"]:
            btn = root.locator(f"#ex3-wire-{wk}")
            is_on = btn.get_attribute("aria-pressed") == "true"
            should = wk in wires
            if is_on != should:
                btn.click()
            if should:
                root.locator(f'[data-wire-sec="{wk}:{wires[wk]}"]').click()
        root.locator("#ex3-check-run-btn").click()
    settle_frames(page)


def solve_ex4(page, check_precision_boundaries=True):
    root = page.locator("#ex4-app")
    # Step 1: 3 BIM clashes
    for cid in [1, 2, 3]:
        root.locator(f"#ex4-sel-clash-{cid}").click()
        root.locator('button[data-option="correct"]').click()

    # Step 2: Afschot + Sparing + P&ID
    root.locator("#ex4-tab-2").click()

    if check_precision_boundaries:
        # Verify our surgical fmtNL(..., 6) fix on near-boundary rejected inputs!
        for bad_slope, expected_substr, forbidden_exact in [
            ("4,999", "4,999", "(5 mm/m"),
            ("10,001", "10,001", "(10 mm/m)"),
            ("20,001", "20,001", "Bij 20 mm/m"),
        ]:
            root.locator("#ex4-slope-input").fill(bad_slope)
            root.locator("#ex4-slope-submit").click()
            fb = root.locator('[data-role="feedback"]').inner_text()
            assert expected_substr in fb, f"Ex4 slope {bad_slope}: missing {expected_substr} in {fb!r}"
            assert forbidden_exact not in fb, f"Ex4 slope {bad_slope}: contradictory rounding {forbidden_exact} in {fb!r}"

        for bad_spar, expected_substr in [("199,999", "Ø199,999 mm"), ("200,001", "Ø200,001 mm")]:
            root.locator("#ex4-sparing-input").fill(bad_spar)
            root.locator("#ex4-sparing-submit").click()
            fb = root.locator('[data-role="feedback"]').inner_text()
            svg_r4 = root.locator("#ex4-spar-txt-r4").text_content() or ""
            assert expected_substr in fb, f"Ex4 sparing {bad_spar}: missing {expected_substr} in feedback {fb!r}"
            assert expected_substr in svg_r4, f"Ex4 sparing {bad_spar}: missing {expected_substr} in SVG {svg_r4!r}"
            assert "Ø200 mm" not in fb, f"Ex4 sparing {bad_spar}: contradictory Ø200 mm in feedback {fb!r}"
            assert "Ø200 mm" not in svg_r4, f"Ex4 sparing {bad_spar}: contradictory Ø200 mm in SVG {svg_r4!r}"
        page.screenshot(path=str(PNG_DIR / "ex4_sparing_precision.png"), full_page=True)

        # Reset and re-solve Step 1 cleanly
        root.locator('[data-role="reset-btn"]').click()
        assert int(root.locator('[data-role="error-count"]').inner_text()) == 0
        for cid in [1, 2, 3]:
            root.locator(f"#ex4-sel-clash-{cid}").click()
            root.locator('button[data-option="correct"]').click()
        root.locator("#ex4-tab-2").click()

    root.locator("#ex4-slope-input").fill("7,5")
    root.locator("#ex4-slope-submit").click()
    root.locator("#ex4-sparing-input").fill("200")
    root.locator("#ex4-sparing-submit").click()

    for tool, slot in [
        ("afsluiter", "#ex4-pid-slot-inlaat"),
        ("terugslagklep", "#ex4-pid-slot-pomp"),
        ("ontluchter", "#ex4-pid-slot-hoog"),
    ]:
        root.locator(f"#ex4-pid-tool-{tool}").click()
        root.locator(slot).click()
    settle_frames(page)


def solve_ex5(page, check_wrong=True):
    root = page.locator("#ex5-app")
    # Step 1: 6 ISO 6433 balloons
    for i in range(1, 7):
        root.locator(f"#ex5-token-{i}").click()
        root.locator(f"#ex5-slot-pos{i}").click()

    # Step 2A: BOM quantities & bruto lengths
    if check_wrong:
        root.locator("#ex5-bruto-1").fill("430 m")
        root.locator("#ex5-check-zaag").click()
        assert int(root.locator('[data-role="error-count"]').inner_text()) >= 1
        assert root.locator('[data-role="feedback"]').get_attribute("data-tone") == "error"

    for fid, val in [
        ("#ex5-qty-1", "4"),
        ("#ex5-bruto-1", "430"),
        ("#ex5-qty-2", "2"),
        ("#ex5-bruto-2", "145"),
        ("#ex5-bruto-3", "290"),
        ("#ex5-qty-5", "4"),
        ("#ex5-qty-6", "4"),
    ]:
        root.locator(fid).fill(val)
    root.locator("#ex5-check-zaag").click()

    # Step 2B: Material & standard part codes
    root.locator("#ex5-mat-frame").select_option("s235jr-gecoat")
    root.locator("#ex5-mat-as").select_option("rvs304")
    root.locator("#ex5-norm-bout").select_option("iso4017-88")
    root.locator("#ex5-norm-ring").select_option("iso7089-10")
    root.locator("#ex5-check-materials").click()

    # Step 2C: Order verification (rows 1,3,5 need fix; rows 2,4,6 are OK)
    for r in [2, 4, 6]:
        root.locator(f"#ex5-order-ok-{r}").click()
    for r in [1, 3, 5]:
        root.locator(f"#ex5-order-fix-{r}").click()
        root.locator(f'[data-order-fix-choice="{r}"][data-choice-key="correct"]').click()
    settle_frames(page)


def solve_ex6(page, pass_exam=True):
    root = page.locator("#ex6-app")
    # Fase 1: 5 hotspots
    correct_hs = {1: "A", 2: "B", 3: "C", 4: "D", 5: "A"}
    wrong_hs = {1: "B", 2: "A", 3: "A", 4: "A", 5: "B"}
    for h_id in range(1, 6):
        root.locator(f"#ex6-hs-pill-{h_id}").click()
        # For fail_exam (7/10 = 70%): get hotspots 1,2,3 wrong and rest right -> 7/10
        letter = correct_hs[h_id] if (pass_exam or h_id > 3) else wrong_hs[h_id]
        root.locator(f"#ex6-hs-{h_id}-opt-{letter}").click()
        root.locator("#ex6-submit-hotspot").click()

    # Fase 2: Revisietabel & BOM sync
    root.locator("#ex6-tab-2").click()
    root.locator("#ex6-rev-index").select_option("rev-b-sync")
    root.locator("#ex6-rev-desc").select_option("ecn-complete")
    root.locator("#ex6-rev-meta").select_option("meta-complete")
    root.locator("#ex6-rev-status").select_option("released")
    root.locator("#ex6-submit-punt-6").click()

    root.locator("#ex6-bom-rev").select_option("WP-2025-406 — Rev. B")
    root.locator("#ex6-bom-elec").select_option("als-pe")
    root.locator("#ex6-bom-frame").select_option("a5-iso")
    root.locator("#ex6-submit-punt-7").click()

    # Fase 3: Release package & archiving
    root.locator("#ex6-tab-3").click()
    root.locator("#ex6-doc-tekening-revb-inc").click()
    root.locator("#ex6-doc-bom-revb-inc").click()
    root.locator("#ex6-doc-uren-inc").click()
    root.locator("#ex6-doc-tekening-reva-blk").click()
    root.locator("#ex6-doc-concept-blk").click()
    root.locator("#ex6-arch-def").click()
    root.locator("#ex6-submit-fase-3").click()
    settle_frames(page)


def main():
    with LocalStaticServer(DOCS) as srv, LocalStaticServer(DOCS) as host_srv:
        allowed = {srv.origin, host_srv.origin}
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)

            # 1. Cross-file contract audit on ALL 7 files (Desktop + iPad + ?embed=true + real cross-origin iframe)
            print("=== 1. Cross-file Contract & Visual Audit (All 7 Files) ===")
            for fname in ALL_FILES:
                url = f"{srv.origin}/{fname}"
                # Desktop normal
                with open_session(browser, DESKTOP, allowed) as s:
                    goto_and_wait(s, url)
                    assert_rocva_logo(s.page, label=f"desktop:{fname}")
                    assert_branding(s.page, label=f"desktop:{fname}")
                    assert_embed_mode(s.page, expect_embed=False, label=f"desktop:{fname}")
                    assert_no_duplicate_ids(s.page, label=f"desktop:{fname}")
                    assert_no_horizontal_overflow(s.page, label=f"desktop:{fname}")
                    assert_no_svg_text_overlaps(s.page, label=f"desktop:{fname}")
                    if fname != "index.html":
                        assert_locked_standalone(s.page, current_filename=fname, label=fname)
                    else:
                        s.page.screenshot(path=str(PNG_DIR / "hub_desktop.png"), full_page=True)
                    s.telemetry.assert_clean(label=f"desktop:{fname}")

                # iPad touch + ?embed=true
                with open_session(browser, IPAD, allowed) as s:
                    goto_and_wait(s, f"{url}?embed=true")
                    assert_rocva_logo(s.page, label=f"ipad-embed:{fname}")
                    assert_embed_mode(s.page, expect_embed=True, label=f"ipad-embed:{fname}")
                    assert_no_horizontal_overflow(s.page, label=f"ipad-embed:{fname}")
                    assert_no_svg_text_overlaps(s.page, label=f"ipad-embed:{fname}")
                    assert_touch_targets(s.page, min_px=44.0, tolerance_px=0.5, label=f"ipad-embed:{fname}")
                    if fname == "index.html":
                        s.page.screenshot(path=str(PNG_DIR / "hub_ipad_embed.png"), full_page=True)
                    s.telemetry.assert_clean(label=f"ipad-embed:{fname}")

                # Real cross-origin iframe (without ?embed=true)
                with open_session(browser, DESKTOP, allowed) as s:
                    frame = open_in_canvas_iframe(s, url, host_server=host_srv, height=920)
                    assert_embed_mode(frame, expect_embed=True, label=f"iframe:{fname}")
                    s.telemetry.assert_clean(label=f"iframe:{fname}")
                print(f"  [PASS] {fname} (Desktop + iPad ?embed=true + cross-origin iframe)")

            # 2. Full End-to-End Playthrough of all 6 Standalone Exercises
            print("=== 2. Full End-to-End Playthrough (Standalone Ex 1..6) ===")
            solvers = [
                ("oefening-1", "oefening-1-europese-projectie.html", solve_ex1),
                ("oefening-2", "oefening-2-maatvoering-passingen.html", solve_ex2),
                ("oefening-3", "oefening-3-elektrotechniek-eendraadsschema.html", solve_ex3),
                ("oefening-4", "oefening-4-bim-coordinatie-w-installatie.html", solve_ex4),
                ("oefening-5", "oefening-5-samenstelling-stuklijst.html", solve_ex5),
            ]
            for ex_id, fname, solver in solvers:
                with open_session(browser, DESKTOP, allowed) as s:
                    goto_and_wait(s, f"{srv.origin}/{fname}")
                    h = ExerciseHandle(s.page, ex_id)
                    h.assert_hud_contract()
                    solver(s.page, True)
                    assert h.all_checklist_done(), f"{ex_id}: not all checklist items done"
                    assert h.is_completed(), f"{ex_id}: completion panel not visible"
                    assert_no_svg_text_overlaps(s.page, label=f"{ex_id}:complete")
                    assert_no_horizontal_overflow(s.page, label=f"{ex_id}:complete")
                    s.page.screenshot(path=str(PNG_DIR / f"{ex_id}_complete.png"), full_page=True)
                    h.reset(DESKTOP)
                    assert h.error_count() == 0 and not h.is_completed()
                    s.telemetry.assert_clean(label=f"play:{ex_id}")
                    print(f"  [PASS] {fname} (wrong+right playthrough, 0 SVG overlap, reset OK)")

            # Exercise 6: Fail (70%) -> Reset -> Pass (100%) -> Certificate + Blank Guard + Print/PDF
            with open_session(browser, DESKTOP, allowed, install_print_spy_script=True) as s:
                goto_and_wait(s, f"{srv.origin}/oefening-6-praktijkexamen-vrijgave.html")
                h = ExerciseHandle(s.page, "oefening-6")
                h.assert_hud_contract()

                # Fail run (7/10 = 70%)
                solve_ex6(s.page, pass_exam=False)
                res_fail = h.exam_result()
                assert res_fail.passed is False and res_fail.percent_value == 70, f"Unexpected fail result: {res_fail}"
                assert not h.certificate().is_visible(), "Certificate must stay hidden at 70%!"

                # Reset
                h.reset(DESKTOP)
                assert not h.is_completed() and h.error_count() == 0

                # Pass run (10/10 = 100%)
                solve_ex6(s.page, pass_exam=True)
                res_pass = h.exam_result()
                assert res_pass.passed is True and res_pass.percent_value == 100, f"Unexpected pass result: {res_pass}"
                cert = h.certificate()
                assert cert.is_visible()
                assert_rocva_logo(s.page, root_selector='[data-role="certificate"]', label="ex6:cert-logo")
                CertificateHandle.install_print_spy(s.page)
                cert.fill_student_name("")
                assert cert.click_print_and_count(s.page, DESKTOP) == 0, "Blank name must block print!"
                cert.fill_student_name("Sanne de Vries")
                assert "Sanne de Vries" in cert.name_output.first.inner_text()
                assert cert.click_print_and_count(s.page, DESKTOP) == 1
                s.page.screenshot(path=str(PNG_DIR / "ex6_cert_screen.png"), full_page=True)

                with emulate_print(s.page):
                    assert cert.is_visible()
                    assert not cert.print_btn.first.is_visible()
                    assert not h.root.locator('[data-role="reset-btn"]').first.is_visible()
                    s.page.screenshot(path=str(PNG_DIR / "ex6_cert_print.png"), full_page=True)
                    pdf_bytes = s.page.pdf(prefer_css_page_size=True, print_background=True)
                page_count = len(re.findall(rb"/Type\s*/Page\b", pdf_bytes))
                assert page_count == 1, f"Standalone Ex6 PDF expected 1 page, got {page_count}"
                s.telemetry.assert_clean(label="play:oefening-6")
                print(f"  [PASS] oefening-6-praktijkexamen-vrijgave.html (70% fail, reset, 100% pass, 1-page PDF {len(pdf_bytes)}B)")

            # 3. Hub (docs/index.html) Full Journey: Filter + Launch All 6 + Ex1 Completion Progress + Ex6 Print PDF Inside Hub
            print("=== 3. Combined Hub (docs/index.html) Full Journey & Print Isolation ===")
            with open_session(browser, DESKTOP, allowed, install_print_spy_script=True) as s:
                # Abort any sibling file fetch to prove 100% standalone
                aborted = []
                s.page.route("**/oefening-*.html*", lambda r: (aborted.append(r.request.url), r.abort()))
                goto_and_wait(s, f"{srv.origin}/index.html")
                hub = HubHandle(s.page)
                assert hub.is_present()
                assert s.page.locator("iframe").count() == 0
                assert sorted(hub.launch_card_ids()) == [f"oefening-{i}" for i in range(1, 7)]

                # Test filter buttons
                s.page.locator('[data-hub-filter="elektro"]').click()
                assert s.page.locator('[data-hub-launch="oefening-3"]').is_visible()
                assert not s.page.locator('[data-hub-launch="oefening-1"]').is_visible()
                s.page.locator('[data-hub-filter="all"]').click()
                assert s.page.locator('[data-hub-launch="oefening-1"]').is_visible()

                # Launch all 6 exercises directly in DOM & verify zero iframes + unique IDs
                for i in range(1, 7):
                    ex_id = f"oefening-{i}"
                    ex = hub.launch(ex_id, DESKTOP)
                    assert s.page.locator("iframe").count() == 0
                    assert_no_duplicate_ids(s.page, label=f"hub:{ex_id}")
                    assert_rocva_logo(s.page, root_selector=ex.root_selector, label=f"hub:logo:{ex_id}")
                    ex.assert_hud_contract()
                    if i == 1:
                        s.page.screenshot(path=str(PNG_DIR / "hub_ex1_active.png"), full_page=True)
                    hub.back_to_menu(DESKTOP)

                # Complete Ex 1 inside Hub & verify card progress updates + Ex 2 stays clean
                hub.launch("oefening-1", DESKTOP)
                solve_ex1(s.page, check_wrong=False)
                hub.back_to_menu(DESKTOP)
                c1 = s.page.locator('[data-hub-launch="oefening-1"]')
                assert c1.get_attribute("data-completed") == "true"
                assert "Afgerond" in c1.inner_text()
                assert "1 / 6 afgerond" in s.page.locator("#hub-overall-count").inner_text()

                # Launch Ex 2 -> isolated state
                ex2 = hub.launch("oefening-2", DESKTOP)
                assert ex2.error_count() == 0 and not ex2.is_completed()
                hub.back_to_menu(DESKTOP)

                # Launch Ex 6 inside Hub -> pass 100% -> verify certificate & 1-page PDF hides hub chrome!
                ex6 = hub.launch("oefening-6", DESKTOP)
                solve_ex6(s.page, pass_exam=True)
                cert = ex6.certificate()
                assert cert.is_visible()
                cert.fill_student_name("M. van Dijk")
                assert "M. van Dijk" in cert.name_output.first.inner_text()
                with emulate_print(s.page):
                    assert cert.is_visible()
                    assert not s.page.locator('[data-hub-back="true"]').is_visible(), "Hub back button visible in print!"
                    assert not s.page.locator("#hub-menu").is_visible()
                    assert not cert.print_btn.first.is_visible()
                    s.page.screenshot(path=str(PNG_DIR / "hub_ex6_cert_print.png"), full_page=True)
                    pdf_hub = s.page.pdf(prefer_css_page_size=True, print_background=True)
                hub_pages = len(re.findall(rb"/Type\s*/Page\b", pdf_hub))
                assert hub_pages == 1, f"Hub Ex6 PDF expected 1 page, got {hub_pages}"

                hub.back_to_menu(DESKTOP)
                assert s.page.locator('[data-hub-launch="oefening-6"]').get_attribute("data-completed") == "true"
                assert "2 / 6 afgerond" in s.page.locator("#hub-overall-count").inner_text()
                assert not aborted, f"Hub fetched sibling HTML files: {aborted}"
                s.telemetry.assert_clean(label="hub:full-journey")
                print(f"  [PASS] docs/index.html full journey + isolation + 1-page Hub PDF ({len(pdf_hub)}B)")

            # Hub ?embed=true preserves back button
            with open_session(browser, IPAD, allowed) as s:
                goto_and_wait(s, f"{srv.origin}/index.html?embed=true")
                hub = HubHandle(s.page)
                hub.launch("oefening-4", IPAD)
                assert s.page.locator('[data-hub-back="true"]').is_visible()
                hub.back_to_menu(IPAD)
                assert s.page.locator('[data-hub-launch="oefening-6"]').is_visible()
                s.telemetry.assert_clean(label="hub:ipad-embed-nav")
                print("  [PASS] docs/index.html iPad ?embed=true launch & back navigation")

            browser.close()
    print("\nALL PLAYWRIGHT E2E VERIFICATIONS PASSED 100%!")


if __name__ == "__main__":
    main()
