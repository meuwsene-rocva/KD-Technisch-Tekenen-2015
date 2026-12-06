"""Tier 4: End-to-End Realistic MBO Student & Teacher Workloads (8 scenarios).

Derived strictly opaque-box from ORIGINAL_REQUEST.md, PROJECT.md, and explorer_e2e_3/handoff.md § 4.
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
    assert_no_duplicate_ids,
    assert_no_horizontal_overflow,
    assert_no_svg_text_overlaps,
    assert_rocva_logo,
    assert_touch_targets,
    emulate_print,
    goto_and_wait,
    maybe_capture_screenshot,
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


def _run_practice_student_journey(
    ctx: RunContext,
    *,
    scenario_id: str,
    fname: str,
    wrong_probe_kind: str,
    norm_regex: str,
    screenshot_name: str,
) -> None:
    ex_id = FILENAME_TO_EXERCISE_ID[fname]
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(fname))
        h = ExerciseHandle(session.page, ex_id)

        # 1) Initial audit
        assert_rocva_logo(session.page, label=f"{scenario_id}:initial-logo")
        assert_branding(session.page, label=f"{scenario_id}:initial-brand")
        h.assert_hud_contract()
        assert h.error_count() == 0
        assert all(not it.done for it in h.checklist_items())
        assert not h.is_completed()
        assert_no_horizontal_overflow(session.page, label=f"{scenario_id}:initial")
        assert_no_svg_text_overlaps(session.page, label=f"{scenario_id}:initial")

        # 2) Beginner mistake -> normative feedback & error-count increment
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, ex_id)
        out = drv.trigger_wrong_probe(wrong_probe_kind)
        assert out.error_after >= 1 and out.error_after > out.error_before, (
            f"{scenario_id}: beginner mistake did not increment error-count ({out})"
        )
        assert out.feedback.tone == "error", f"{scenario_id}: expected data-tone='error', got {out.feedback.tone!r}"
        assert re.search(norm_regex, out.feedback.text, re.I), (
            f"{scenario_id}: feedback missing normative reference ({norm_regex}): {out.feedback.text!r}"
        )

        # 3) Reset cleanly and play through to 100% completion across all phases
        h.reset(DESKTOP)
        assert h.error_count() == 0
        rep = drv.complete_exercise(mode="pass", audit_svg_each_phase=True)
        assert rep.completed and h.all_checklist_done(), (
            f"{scenario_id}: did not finish 100% of checklist items (remaining={rep.remaining_items})"
        )
        assert h.is_completed(), f"{scenario_id}: completion-panel not visible after playthrough"
        assert_no_svg_text_overlaps(session.page, label=f"{scenario_id}:complete")
        assert_no_horizontal_overflow(session.page, label=f"{scenario_id}:complete")
        maybe_capture_screenshot(ctx, session.page, screenshot_name)

        # 4) Final Opnieuw full reset
        h.reset(DESKTOP)
        assert h.error_count() == 0
        assert all(not it.done for it in h.checklist_items())
        assert not h.is_completed()
        assert_no_svg_text_overlaps(session.page, label=f"{scenario_id}:reset")
        session.telemetry.assert_clean(label=scenario_id)


def _t4_s01_student_basis_oefening_1(ctx: RunContext) -> None:
    _run_practice_student_journey(
        ctx,
        scenario_id="T4-S01",
        fname=EX1,
        wrong_probe_kind="non_iso_scale",
        norm_regex=r"5455|5456-2|7200|128|schaal|projectie|kwadrant",
        screenshot_name="t4_s01_ex1_complete.png",
    )


def _t4_s02_student_werktuigbouw_oefening_2(ctx: RunContext) -> None:
    _run_practice_student_journey(
        ctx,
        scenario_id="T4-S02",
        fname=EX2,
        wrong_probe_kind="iso286_30_50_row",
        norm_regex=r"129-1|286|18.*30|overbemating|speling|overmaat|passing",
        screenshot_name="t4_s02_ex2_complete.png",
    )


def _t4_s03_student_elektrotechniek_oefening_3(ctx: RunContext) -> None:
    _run_practice_student_journey(
        ctx,
        scenario_id="T4-S03",
        fname=EX3,
        wrong_probe_kind="iec60445_1_5_wcd",
        norm_regex=r"1010|60617|60445|2[.,]5|1[.,]5|PE|fase|nul|doorsnede",
        screenshot_name="t4_s03_ex3_complete.png",
    )


def _t4_s04_student_w_installatie_bim_oefening_4(ctx: RunContext) -> None:
    _run_practice_student_journey(
        ctx,
        scenario_id="T4-S04",
        fname=EX4,
        wrong_probe_kind="nen3215_too_flat",
        norm_regex=r"1006|ISSO\s*55|3215|BBL|Bouwbesluit|afschot|bezink|legionella|betonbalk",
        screenshot_name="t4_s04_ex4_complete.png",
    )


def _t4_s05_student_werkvoorbereiding_oefening_5(ctx: RunContext) -> None:
    _run_practice_student_journey(
        ctx,
        scenario_id="T4-S05",
        fname=EX5,
        wrong_probe_kind="netto_length",
        norm_regex=r"6433|7573|10025|4017|7089|bruto|netto|zaagtoeslag|RVS|corrosie",
        screenshot_name="t4_s05_ex5_complete.png",
    )


def _t4_s06_praktijkexamen_fail_then_pass_and_certificaat_pdf(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")

        assert_rocva_logo(session.page, label="T4-S06:initial-logo")
        h.assert_hud_contract()
        assert not h.is_completed() and not h.certificate().is_visible()

        # Run 1 — Deliberate Fail (< 80%)
        drv.complete_exercise(mode="fail_exam", audit_svg_each_phase=True)
        res_fail = h.exam_result()
        assert h.is_completed(), "T4-S06: completion-panel missing after failed exam"
        assert res_fail.percent_value is not None and res_fail.percent_value < 80, (
            f"T4-S06: expected failing score < 80%, got {res_fail}"
        )
        assert res_fail.passed is False, f"T4-S06: expected data-exam-passed='false', got {res_fail}"
        assert not h.certificate().is_visible(), "T4-S06: certificate MUST stay hidden on fail (<80%)!"
        assert_no_svg_text_overlaps(session.page, label="T4-S06:fail")

        # Reset via Opnieuw
        h.reset(DESKTOP)
        assert not h.is_completed()
        assert not h.certificate().is_visible()
        assert h.error_count() == 0
        assert all(not it.done for it in h.checklist_items())

        # Run 2 — Passing Score (>= 80%)
        drv.complete_exercise(mode="pass_exam", audit_svg_each_phase=True)
        res_pass = h.exam_result()
        assert h.is_completed()
        assert res_pass.percent_value is not None and res_pass.percent_value >= 80, (
            f"T4-S06: expected passing score >= 80%, got {res_pass}"
        )
        assert res_pass.passed is True, f"T4-S06: expected data-exam-passed='true', got {res_pass}"

        cert = h.certificate()
        assert cert.is_visible(), "T4-S06: certificate did not unlock on pass (>=80%)"
        assert_rocva_logo(
            session.page, root_selector='[data-role="certificate"]', label="T4-S06:cert-logo"
        )
        cert_txt = cert.panel.first.inner_text()
        assert "MBO College Westpoort" in cert_txt and "23123" in cert_txt

        # Blank-name print block
        CertificateHandle.install_print_spy(session.page)
        cert.fill_student_name("")
        assert cert.click_print_and_count(session.page, DESKTOP) == 0, (
            "T4-S06: blank student name MUST block window.print()"
        )

        # Valid student name -> live certificate binding
        cert.fill_student_name("Sanne de Vries")
        assert "Sanne de Vries" in cert.name_output.first.inner_text()

        # @media print single-page layout audit
        with emulate_print(session.page):
            assert cert.is_visible(), "T4-S06: certificate hidden in @media print"
            assert "Sanne de Vries" in cert.name_output.first.inner_text()
            assert_rocva_logo(
                session.page, root_selector='[data-role="certificate"]', label="T4-S06:cert-print-logo"
            )
            assert not h.root.locator('[data-role="reset-btn"]').first.is_visible()
            assert not cert.print_btn.first.is_visible()
            cert_h = cert.panel.first.evaluate("el => el.getBoundingClientRect().height")
            assert cert_h <= 1150, f"T4-S06: print certificate height {cert_h:.1f}px > 1150px single page"
            maybe_capture_screenshot(ctx, session.page, "t4_s06_ex6_cert_print.png")

        # Screen mode Printen / Opslaan als PDF invocation
        assert cert.click_print_and_count(session.page, DESKTOP) == 1, (
            "T4-S06: expected window.print() called once with valid student name"
        )
        maybe_capture_screenshot(ctx, session.page, "t4_s06_ex6_cert_screen.png")
        session.telemetry.assert_clean(label="T4-S06")


def _t4_s07_student_ipad_tablet_hub_journey(ctx: RunContext) -> None:
    with open_session(ctx.browser, IPAD, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        assert hub.is_present()
        assert len(hub.launch_card_ids()) == 6
        assert session.page.locator("iframe").count() == 0
        assert_rocva_logo(session.page, label="T4-S07:hub-logo")
        assert_no_duplicate_ids(session.page, label="T4-S07:hub")
        assert_no_horizontal_overflow(session.page, label="T4-S07:hub")
        assert_touch_targets(session.page, min_px=44.0, tolerance_px=0.5, label="T4-S07:hub")
        maybe_capture_screenshot(ctx, session.page, "t4_s07_ipad_hub.png")

        # 1) Tap into Exercise 1 -> interact via touch + audits
        ex1 = hub.launch("oefening-1", IPAD)
        assert_touch_targets(session.page, root_selector=ex1.root_selector, min_px=44.0, label="T4-S07:ex1")
        assert_no_horizontal_overflow(session.page, label="T4-S07:ex1")
        assert_no_svg_text_overlaps(session.page, root_selector=ex1.root_selector, label="T4-S07:ex1")
        drv1 = OpaqueBoxExerciseDriver(session.page, IPAD, session.telemetry, "oefening-1")
        drv1.trigger_wrong_probe("any")
        assert ex1.error_count() >= 1
        assert_no_svg_text_overlaps(session.page, root_selector=ex1.root_selector, label="T4-S07:ex1-after")
        maybe_capture_screenshot(ctx, session.page, "t4_s07_ipad_ex1.png")
        hub.back_to_menu(IPAD)

        # 2) Tap into Exercise 4 -> verify zero state bleed from Ex 1 + touch interact + audits
        ex4 = hub.launch("oefening-4", IPAD)
        assert ex4.error_count() == 0, "T4-S07: Ex 4 leaked error state from Ex 1"
        assert_touch_targets(session.page, root_selector=ex4.root_selector, min_px=44.0, label="T4-S07:ex4")
        assert_no_horizontal_overflow(session.page, label="T4-S07:ex4")
        assert_no_svg_text_overlaps(session.page, root_selector=ex4.root_selector, label="T4-S07:ex4")
        drv4 = OpaqueBoxExerciseDriver(session.page, IPAD, session.telemetry, "oefening-4")
        drv4.trigger_wrong_probe("any")
        assert_no_svg_text_overlaps(session.page, root_selector=ex4.root_selector, label="T4-S07:ex4-after")
        hub.back_to_menu(IPAD)

        # 3) Tap into Exercise 6 -> verify clean state + tap Fase 1 SVG audit hotspot + audits
        ex6 = hub.launch("oefening-6", IPAD)
        assert ex6.error_count() == 0, "T4-S07: Ex 6 leaked error state from Ex 4"
        assert_touch_targets(session.page, root_selector=ex6.root_selector, min_px=44.0, label="T4-S07:ex6")
        assert_no_horizontal_overflow(session.page, label="T4-S07:ex6")
        assert_no_svg_text_overlaps(session.page, root_selector=ex6.root_selector, label="T4-S07:ex6")
        first_spot = ex6.root.locator('svg [data-interactive="true"]').first
        assert first_spot.is_visible(), "T4-S07: Ex 6 Fase 1 SVG hotspot not visible on iPad"
        activate(first_spot, IPAD)
        settle_frames(session.page)
        assert_no_svg_text_overlaps(session.page, root_selector=ex6.root_selector, label="T4-S07:ex6-after")

        assert session.page.locator("iframe").count() == 0
        assert_no_duplicate_ids(session.page, label="T4-S07:final")
        session.telemetry.assert_clean(label="T4-S07")


def _t4_s08_docent_canvas_lms_iframe_embed_audit_all_7(ctx: RunContext) -> None:
    files = ctx.active_canonical_files()
    assert files, "T4-S08: no target files configured"

    for profile in (DESKTOP, IPAD):
        with open_session(ctx.browser, profile, ctx.allowed_local_origins) as session:
            for fname in files:
                session.telemetry.clear()
                height = 960 if fname in (HUB_FILE, EX6) else 920
                target_url = ctx.url_for(fname, embed=True)
                frame = open_in_canvas_iframe(
                    session,
                    target_url,
                    host_server=ctx.host_server,
                    height=height,
                    title=f"{fname} — MBO College Westpoort",
                )
                lbl = f"T4-S08:{fname}:{profile.name}"
                assert_embed_mode(frame, expect_embed=True, label=lbl)
                assert_rocva_logo(frame, label=lbl)
                assert_branding(frame, label=lbl)
                assert_no_horizontal_overflow(frame, label=lbl)
                assert_no_svg_text_overlaps(frame, label=lbl)
                session.telemetry.assert_clean(label=lbl)

                slug = fname.replace(".html", "")
                maybe_capture_screenshot(
                    ctx,
                    session.page,
                    f"canvas_{slug}_{profile.name}.png",
                    full_page=True,
                )


def get_tests(ctx: RunContext) -> list[TestSpec]:
    return [
        TestSpec(4, "T4-S01", "Student Basis (MBO 3) full playthrough Oefening 1 + mistake + Opnieuw", EX1, _t4_s01_student_basis_oefening_1),
        TestSpec(4, "T4-S02", "Student Werktuigbouw (P1/P3) full playthrough Oefening 2 (Dutch commas)", EX2, _t4_s02_student_werktuigbouw_oefening_2),
        TestSpec(4, "T4-S03", "Student Elektrotechniek (P4) full playthrough Oefening 3 (7 IEC symbols)", EX3, _t4_s03_student_elektrotechniek_oefening_3),
        TestSpec(4, "T4-S04", "Student W-Installatie/BIM (P2/P5) full playthrough Oefening 4", EX4, _t4_s04_student_w_installatie_bim_oefening_4),
        TestSpec(4, "T4-S05", "Student Werkvoorbereiding full playthrough Oefening 5 (6 balloons + BOM)", EX5, _t4_s05_student_werkvoorbereiding_oefening_5),
        TestSpec(4, "T4-S06", "Praktijkexamen Oefening 6: Fail (<80%) -> Opnieuw -> Pass (>=80%) -> Print PDF", EX6, _t4_s06_praktijkexamen_fail_then_pass_and_certificaat_pdf),
        TestSpec(4, "T4-S07", "Student iPad 768x1024 touch Hub journey (Menu -> Ex1 -> Ex4 -> Ex6)", HUB_FILE, _t4_s07_student_ipad_tablet_hub_journey),
        TestSpec(4, "T4-S08", "Docent Canvas LMS cross-port iframe audit (all 7 files x Desktop & iPad)", None, _t4_s08_docent_canvas_lms_iframe_embed_audit_all_7),
    ]
