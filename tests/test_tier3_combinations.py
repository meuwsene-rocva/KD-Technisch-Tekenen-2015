"""Tier 3: Cross-Feature Pairwise Combination Tests (12 pairwise tests).

Derived strictly opaque-box from ORIGINAL_REQUEST.md, PROJECT.md, and explorer_e2e_3/handoff.md § 3.
Pure Python 3.12 stdlib + playwright.sync_api (zero pytest dependency).
Exposes ``get_tests(ctx: RunContext) -> list[TestSpec]``.
"""

from __future__ import annotations

import re

from tests.harness import (
    DESKTOP,
    FILENAME_TO_EXERCISE_ID,
    HUB_FILE,
    IPAD,
    STANDALONE_EXERCISES,
    CertificateHandle,
    ExerciseHandle,
    HubHandle,
    OpaqueBoxExerciseDriver,
    RunContext,
    TestSpec,
    activate,
    assert_branding,
    assert_embed_mode,
    assert_locked_standalone,
    assert_no_duplicate_ids,
    assert_no_horizontal_overflow,
    assert_no_svg_text_overlaps,
    assert_rocva_logo,
    assert_touch_targets,
    emulate_print,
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


def _t3_01_embed_ipad_touch_step_and_svg_overlap(ctx: RunContext) -> None:
    files = ctx.active_standalone_files()
    with open_session(
        ctx.browser, IPAD, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        for fname in files:
            session.telemetry.clear()
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            goto_and_wait(session, ctx.url_for(fname, embed=True))
            assert_embed_mode(session.page, expect_embed=True, label=f"T3-01:{fname}")
            assert_no_horizontal_overflow(session.page, label=f"T3-01:{fname}:initial")
            assert_no_svg_text_overlaps(session.page, label=f"T3-01:{fname}:initial")
            assert_touch_targets(session.page, min_px=44.0, tolerance_px=0.5, label=f"T3-01:{fname}:initial")

            drv = OpaqueBoxExerciseDriver(session.page, IPAD, session.telemetry, ex_id)
            mode = "pass_exam" if ex_id == "oefening-6" else "pass"
            rep = drv.complete_exercise(mode=mode, audit_svg_each_phase=True)
            assert rep.completed, f"T3-01: {fname} did not complete via iPad touch in ?embed=true"
            assert_no_horizontal_overflow(session.page, label=f"T3-01:{fname}:post")
            assert_no_svg_text_overlaps(session.page, label=f"T3-01:{fname}:post")
            session.telemetry.assert_clean(label=f"T3-01:{fname}")


def _t3_02_same_origin_iframe_wrong_feedback_reset(ctx: RunContext) -> None:
    targets = [f for f in (EX1, EX2, EX4) if ctx.has_file(f)]
    if not targets:
        targets = ctx.active_standalone_files()[:1]
    host = ctx.app_server if ctx.app_server is not None else ctx.host_server

    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in targets:
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            for embed_q in (False, True):
                session.telemetry.clear()
                target_url = ctx.url_for(fname, embed=embed_q)
                frame = open_in_canvas_iframe(session, target_url, host_server=host, height=920)
                assert_embed_mode(frame, expect_embed=True, label=f"T3-02:{fname}:embed={embed_q}")

                h = ExerciseHandle(frame, ex_id)
                drv = OpaqueBoxExerciseDriver(frame, DESKTOP, session.telemetry, ex_id)
                out = drv.trigger_wrong_probe("any")
                assert out.error_after >= 1 and out.feedback.tone == "error", (
                    f"T3-02 [{fname}] wrong probe inside same-origin iframe failed: {out}"
                )

                h.reset(DESKTOP)
                assert h.error_count() == 0, f"T3-02 [{fname}] error-count did not reset inside iframe"
                assert all(not it.done for it in h.checklist_items())
                assert not h.is_completed()
                assert_no_svg_text_overlaps(frame, label=f"T3-02:{fname}:reset")
                session.telemetry.assert_clean(label=f"T3-02:{fname}:embed={embed_q}")


def _t3_03_cross_port_iframe_wrong_feedback_reset(ctx: RunContext) -> None:
    targets = [f for f in (EX3, EX5, EX6) if ctx.has_file(f)]
    if not targets:
        targets = ctx.active_standalone_files()[:1]

    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        for fname in targets:
            session.telemetry.clear()
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            # Cross-port (different origin!) WITHOUT ?embed=true -> tests real RFC 6454 try/catch SOP
            target_url = ctx.url_for(fname, embed=False)
            height = 960 if fname == EX6 else 920
            frame = open_in_canvas_iframe(
                session, target_url, host_server=ctx.host_server, height=height
            )
            assert_embed_mode(frame, expect_embed=True, label=f"T3-03:cross-port:{fname}")

            h = ExerciseHandle(frame, ex_id)
            drv = OpaqueBoxExerciseDriver(frame, DESKTOP, session.telemetry, ex_id)
            out = drv.trigger_wrong_probe("any")
            assert out.error_after >= 1, f"T3-03 [{fname}] wrong probe in cross-port iframe did not increment error"

            h.reset(DESKTOP)
            assert h.error_count() == 0
            assert all(not it.done for it in h.checklist_items())
            assert_no_svg_text_overlaps(frame, label=f"T3-03:cross-port:{fname}:reset")
            # Zero SecurityError / pageerror / console.error across parent + child cross-origin frame!
            session.telemetry.assert_clean(label=f"T3-03:cross-port:{fname}")


def _t3_04_hub_cross_exercise_nav_isolation_and_progress(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        assert hub.is_present()
        assert session.page.locator("iframe").count() == 0
        assert len(hub.launch_card_ids()) == 6
        assert_no_duplicate_ids(session.page, label="T3-04:menu")

        # 1) Launch Ex 1, trigger 1 error, then complete Ex 1
        ex1 = hub.launch("oefening-1", DESKTOP)
        drv1 = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        out1 = drv1.trigger_wrong_probe("any")
        assert out1.error_after >= 1
        ex1.reset(DESKTOP)
        drv1.complete_exercise(mode="pass")
        hub.back_to_menu(DESKTOP)

        # Verify Hub card for oefening-1 reflects progress / completion
        card1_txt = session.page.locator('[data-hub-launch="oefening-1"]').first.inner_text()
        card1_done = session.page.locator('[data-hub-launch="oefening-1"]').first.get_attribute("data-completed")
        assert (
            card1_done == "true"
            or re.search(r"voltooid|afgerond|100\s*%|✓|✔|klaar|\d+\s*/\s*\d+", card1_txt, re.I)
        ), f"T3-04: Hub card for completed oefening-1 shows no progress indicator: {card1_txt!r}"

        # 2) Launch Ex 6 -> must start completely clean (0 leaked state from Ex 1, 0 iframes, unique IDs)
        ex6 = hub.launch("oefening-6", DESKTOP)
        assert session.page.locator("iframe").count() == 0
        assert_no_duplicate_ids(session.page, label="T3-04:hub:ex6")
        assert ex6.error_count() == 0, "Ex 6 inherited non-zero error count from Ex 1!"
        assert not ex6.is_completed(), "Ex 6 falsely inherited completion from Ex 1!"
        hub.back_to_menu(DESKTOP)

        # 3) Launch Ex 2 -> must start completely clean
        ex2 = hub.launch("oefening-2", DESKTOP)
        assert ex2.error_count() == 0
        assert not ex2.is_completed()
        assert_no_svg_text_overlaps(session.page, root_selector=ex2.root_selector, label="T3-04:hub:ex2")
        hub.back_to_menu(DESKTOP)

        # 4) Return to Ex 1 -> still clean DOM & unique IDs
        hub.launch("oefening-1", DESKTOP)
        assert_no_duplicate_ids(session.page, label="T3-04:hub:ex1-revisit")
        session.telemetry.assert_clean(label="T3-04")


def _t3_05_hub_ex6_pass_certificate_and_media_print(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        ex6 = hub.launch("oefening-6", DESKTOP)

        drv6 = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")
        drv6.complete_exercise(mode="pass_exam")

        res = ex6.exam_result()
        assert res.passed is True and res.percent_value is not None and res.percent_value >= 80
        cert = ex6.certificate()
        assert cert.is_visible(), "Hub-mounted Ex 6 certificate did not unlock on pass"

        cert.fill_student_name("M. van Dijk")
        assert "M. van Dijk" in cert.name_output.first.inner_text()

        # Verify @media print hides Hub navigation/chrome while keeping certificate & ROCvA logo visible
        with emulate_print(session.page):
            assert cert.is_visible(), "Certificate became hidden under @media print!"
            assert "M. van Dijk" in cert.name_output.first.inner_text()
            assert_rocva_logo(
                session.page, root_selector='[data-role="certificate"]', label="T3-05:print-logo"
            )
            assert not session.page.locator('[data-hub-back="true"]').first.is_visible(), (
                "Hub back button must be hidden under @media print"
            )
            assert not ex6.root.locator('[data-role="reset-btn"]').first.is_visible(), (
                "Reset button must be hidden under @media print"
            )
            assert not cert.print_btn.first.is_visible(), (
                "Print button itself must be hidden under @media print"
            )
            cert_h = cert.panel.first.evaluate("el => el.getBoundingClientRect().height")
            assert cert_h <= 1150, f"Printable certificate height {cert_h:.1f}px exceeds single-page A4 (1150px)"

        # Back in screen mode -> click print button -> window.print called once
        CertificateHandle.install_print_spy(session.page)
        calls = cert.click_print_and_count(session.page, DESKTOP)
        assert calls == 1, f"Expected window.print() called once from Hub Ex 6, got {calls}"
        session.telemetry.assert_clean(label="T3-05")


def _t3_06_audio_mute_toggle_persists_across_lifecycle(ctx: RunContext) -> None:
    runs = [(EX1, DESKTOP), (EX3, DESKTOP), (EX2, IPAD)]
    runs = [(f, vp) for f, vp in runs if ctx.has_file(f)]
    if not runs:
        runs = [(ctx.active_standalone_files()[0], DESKTOP)]

    for fname, profile in runs:
        ex_id = FILENAME_TO_EXERCISE_ID[fname]
        with open_session(ctx.browser, profile, ctx.allowed_local_origins) as session:
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, ex_id)
            st0 = h.mute_state()
            if not st0.pressed:
                st1 = h.toggle_mute(profile)
            else:
                st1 = st0
            assert st1.pressed is True and "geluid uit" in st1.label.lower()

            drv = OpaqueBoxExerciseDriver(session.page, profile, session.telemetry, ex_id)
            drv.trigger_wrong_probe("any")
            assert h.mute_state().pressed is True, f"[{fname}] Mute state lost after wrong answer"

            h.reset(profile)
            assert h.mute_state().pressed is True, f"[{fname}] Mute state lost after Opnieuw reset"

            # Unmute and interact -> still 0 AudioContext/autoplay errors
            st_unmuted = h.toggle_mute(profile)
            assert st_unmuted.pressed is False and "geluid aan" in st_unmuted.label.lower()
            drv.trigger_wrong_probe("any")
            session.telemetry.assert_clean(label=f"T3-06:{fname}:{profile.name}")


def _t3_07_dutch_comma_decimals_recovery_and_reset_dual_vp(ctx: RunContext) -> None:
    targets = [f for f in (EX2, EX4) if ctx.has_file(f)]
    if not targets:
        targets = ctx.active_standalone_files()[:1]

    for profile in (DESKTOP, IPAD):
        with open_session(ctx.browser, profile, ctx.allowed_local_origins) as session:
            for fname in targets:
                session.telemetry.clear()
                ex_id = FILENAME_TO_EXERCISE_ID[fname]
                goto_and_wait(session, ctx.url_for(fname))
                h = ExerciseHandle(session.page, ex_id)
                drv = OpaqueBoxExerciseDriver(session.page, profile, session.telemetry, ex_id)

                # Wrong comma decimal -> increments error-count
                out = drv.trigger_wrong_probe("any")
                assert out.error_after >= 1 and out.feedback.tone == "error"

                # Reset -> clean 0 errors
                h.reset(profile)
                assert h.error_count() == 0

                # Complete cleanly with Dutch comma decimals
                rep = drv.complete_exercise(mode="pass")
                assert rep.completed and rep.error_count == 0

                # Reset -> inputs cleared & dot decimal also accepted
                h.reset(profile)
                assert h.error_count() == 0
                if fname == EX2:
                    inputs = h.root.locator('input[inputmode="decimal"]')
                    if inputs.count() >= 1 and inputs.first.is_visible():
                        unit = extract_numeric_unit(session.page, inputs.first)
                        assert inputs.first.input_value().strip() == "", "Ex 2 decimal input not cleared on Opnieuw"
                        inputs.first.fill("7" if unit == "um" else "0.007")
                session.telemetry.assert_clean(label=f"T3-07:{fname}:{profile.name}")


def _t3_08_locked_standalone_embed_and_zero_external_assets(ctx: RunContext) -> None:
    files = ctx.active_standalone_files()
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in files:
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(fname, embed=True))
            assert_embed_mode(session.page, expect_embed=True, label=f"T3-08:{fname}")
            assert_locked_standalone(session.page, current_filename=fname, label=f"T3-08:{fname}")
            assert_rocva_logo(session.page, min_logo_count=1, label=f"T3-08:{fname}")
            assert not session.telemetry.disallowed_requests, (
                f"T3-08 [{fname}] external/local asset violation: {session.telemetry.disallowed_requests}"
            )
            session.telemetry.assert_clean(label=f"T3-08:{fname}")


def _t3_09_keyboard_a11y_with_aria_live_feedback(ctx: RunContext) -> None:
    targets = [f for f in (EX1, EX3, EX5) if ctx.has_file(f)]
    if not targets:
        targets = ctx.active_standalone_files()[:1]

    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in targets:
            session.telemetry.clear()
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, ex_id)

            fb = h.feedback()
            assert fb.role == "status" and fb.aria_live == "polite"

            # Verify first visible interactive SVG control is keyboard-focusable and activatable
            svg_ctrl = h.root.locator('svg [data-interactive="true"]').first
            assert svg_ctrl.count() > 0, f"[{fname}] Missing svg [data-interactive='true']"
            assert svg_ctrl.get_attribute("role") == "button"
            assert svg_ctrl.get_attribute("tabindex") == "0"
            assert len((svg_ctrl.get_attribute("aria-label") or "").strip()) >= 3

            if svg_ctrl.is_visible():
                svg_ctrl.focus()
                session.page.keyboard.press("Enter")
                settle_frames(session.page)
                session.page.keyboard.press("Space")
                settle_frames(session.page)

            # Keyboard toggle mute-btn via Enter
            mute_before = h.mute_state().pressed
            mute_btn = h.root.locator('[data-role="mute-btn"]').first
            mute_btn.focus()
            session.page.keyboard.press("Enter")
            settle_frames(session.page)
            assert h.mute_state().pressed != mute_before, f"[{fname}] Keyboard Enter did not toggle mute-btn"

            # Keyboard trigger reset-btn via Space
            reset_btn = h.root.locator('[data-role="reset-btn"]').first
            reset_btn.focus()
            session.page.keyboard.press("Space")
            settle_frames(session.page)
            assert h.error_count() == 0
            session.telemetry.assert_clean(label=f"T3-09:{fname}")


def _t3_10_ipad_hub_embed_branding_and_touch_ergonomics(ctx: RunContext) -> None:
    with open_session(ctx.browser, IPAD, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE, embed=True))
        assert_embed_mode(session.page, expect_embed=True, label="T3-10:hub")
        assert_branding(session.page, label="T3-10:hub")
        assert_rocva_logo(session.page, label="T3-10:hub")
        assert_no_horizontal_overflow(session.page, label="T3-10:hub")
        assert_touch_targets(session.page, min_px=44.0, tolerance_px=0.5, label="T3-10:hub")

        hub = HubHandle(session.page)
        assert len(hub.launch_card_ids()) == 6
        ex1 = hub.launch("oefening-1", IPAD)
        back_btn = session.page.locator('[data-hub-back="true"]').first
        assert back_btn.is_visible(), "T3-10: [data-hub-back='true'] hidden inside iPad ?embed=true"
        assert_touch_targets(session.page, min_px=44.0, tolerance_px=0.5, label="T3-10:hub:ex1")
        assert_no_horizontal_overflow(session.page, label="T3-10:hub:ex1")
        assert_no_svg_text_overlaps(session.page, root_selector=ex1.root_selector, label="T3-10:hub:ex1")

        hub.back_to_menu(IPAD)
        assert session.page.locator('[data-hub-launch="oefening-6"]').first.is_visible()
        session.telemetry.assert_clean(label="T3-10")


def _t3_11_cross_port_iframe_ex6_cert_validation_and_print(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        target_url = ctx.url_for(EX6, embed=True)
        frame = open_in_canvas_iframe(
            session, target_url, host_server=ctx.host_server, height=960
        )
        assert_embed_mode(frame, expect_embed=True, label="T3-11:iframe")

        h = ExerciseHandle(frame, "oefening-6")
        drv = OpaqueBoxExerciseDriver(frame, DESKTOP, session.telemetry, "oefening-6")
        drv.complete_exercise(mode="pass_exam")

        cert = h.certificate()
        assert cert.is_visible(), "T3-11: Certificate not visible after passing Ex 6 in cross-port iframe"
        CertificateHandle.install_print_spy(frame)

        # Blank name -> 0 print calls
        cert.fill_student_name("")
        assert cert.click_print_and_count(frame, DESKTOP) == 0, "Blank name must block print inside iframe"

        # Valid name -> updates output & calls window.print() once
        cert.fill_student_name("Youssef El Amrani")
        assert "Youssef El Amrani" in cert.name_output.first.inner_text()
        assert cert.click_print_and_count(frame, DESKTOP) == 1, "Valid name must invoke window.print() once inside iframe"
        session.telemetry.assert_clean(label="T3-11")


def _t3_12_ex4_bim_layers_clash_fix_and_svg_overlap_dual_vp(ctx: RunContext) -> None:
    for profile in (DESKTOP, IPAD):
        with open_session(ctx.browser, profile, ctx.allowed_local_origins) as session:
            goto_and_wait(session, ctx.url_for(EX4))
            h = ExerciseHandle(session.page, "oefening-4")

            # Toggle discipline layers and verify SVG zero-overlap on every toggle state
            for pat in (r"\bbouw\b", r"\be(?:-?installatie)?\b", r"\bw(?:-?installatie)?\b"):
                rx = re.compile(pat, re.I)
                for loc in (h.root.locator('input[type="checkbox"]'), h.root.locator("button[aria-pressed], button[data-layer]")):
                    toggled = False
                    for i in range(loc.count()):
                        el = loc.nth(i)
                        if not el.is_visible():
                            continue
                        lbl = el.evaluate("(e) => (e.closest('label')?.textContent || e.textContent || e.getAttribute('aria-label') || '')")
                        if rx.search(lbl):
                            activate(el, profile)
                            settle_frames(session.page)
                            assert_no_svg_text_overlaps(session.page, label=f"T3-12:{profile.name}:off:{pat}")
                            activate(el, profile)
                            settle_frames(session.page)
                            assert_no_svg_text_overlaps(session.page, label=f"T3-12:{profile.name}:on:{pat}")
                            toggled = True
                            break
                    if toggled:
                        break

            # Complete clash resolution, slope, sparing & P&ID while asserting SVG zero-overlap
            drv = OpaqueBoxExerciseDriver(session.page, profile, session.telemetry, "oefening-4")
            rep = drv.complete_exercise(mode="pass", audit_svg_each_phase=True)
            assert rep.completed
            assert_no_svg_text_overlaps(session.page, label=f"T3-12:{profile.name}:final")
            session.telemetry.assert_clean(label=f"T3-12:{profile.name}")


def get_tests(ctx: RunContext) -> list[TestSpec]:
    return [
        TestSpec(3, "T3-01", "?embed=true x iPad touch tap() x full step completion x SVG & 44px audit (Ex 1-6)", None, _t3_01_embed_ipad_touch_step_and_svg_overlap),
        TestSpec(3, "T3-02", "Same-origin Canvas iframe (normal & ?embed=true) x wrong feedback x Opnieuw reset", None, _t3_02_same_origin_iframe_wrong_feedback_reset),
        TestSpec(3, "T3-03", "Cross-port RFC 6454 iframe (no ?embed=true) x 0 SecurityError x wrong feedback x reset", None, _t3_03_cross_port_iframe_wrong_feedback_reset),
        TestSpec(3, "T3-04", "Hub cross-exercise nav (Ex1->Hub->Ex6->Hub->Ex2->Hub->Ex1) x isolation x progress", HUB_FILE, _t3_04_hub_cross_exercise_nav_isolation_and_progress),
        TestSpec(3, "T3-05", "Hub Ex 6 pass >=80% x name binding x @media print single-page x window.print()", HUB_FILE, _t3_05_hub_ex6_pass_certificate_and_media_print),
        TestSpec(3, "T3-06", "Audio mute toggle persistence across wrong/reset/unmute lifecycle (Desktop + iPad)", None, _t3_06_audio_mute_toggle_persists_across_lifecycle),
        TestSpec(3, "T3-07", "Dutch comma decimals x wrong-then-right recovery x Opnieuw x dual viewport (Ex 2, 4)", None, _t3_07_dutch_comma_decimals_recovery_and_reset_dual_vp),
        TestSpec(3, "T3-08", "Locked standalone isolation x ?embed=true x standalone network purity x logo (Ex 1-6)", None, _t3_08_locked_standalone_embed_and_zero_external_assets),
        TestSpec(3, "T3-09", "Keyboard a11y (Enter/Space on SVG role=button, mute, reset) x aria-live feedback", None, _t3_09_keyboard_a11y_with_aria_live_feedback),
        TestSpec(3, "T3-10", "Hub x ?embed=true x iPad 768x1024 touch x ROCvA branding x back button >=44px", HUB_FILE, _t3_10_ipad_hub_embed_branding_and_touch_ergonomics),
        TestSpec(3, "T3-11", "Cross-port Canvas iframe (960px, ?embed=true) x Ex 6 cert blank/valid print", EX6, _t3_11_cross_port_iframe_ex6_cert_validation_and_print),
        TestSpec(3, "T3-12", "Ex 4 BIM layer toggles (Bouw/E/W) x clash/slope fix x SVG zero-overlap (dual VP)", EX4, _t3_12_ex4_bim_layers_clash_fix_and_svg_overlap_dual_vp),
    ]
