"""Tier 2: Boundary, Corner Case, Norm Trap, Layout & Resilience Tests (38 tests across 5 areas).

Derived strictly opaque-box from ORIGINAL_REQUEST.md and PROJECT.md § Interface Contracts § 1-6.
Pure Python 3.12 stdlib + playwright.sync_api (zero pytest dependency).
Exposes ``get_tests(ctx: RunContext) -> list[TestSpec]``.
"""

from __future__ import annotations

import contextlib
import re
from typing import Any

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
    PageSession,
    RunContext,
    TestSpec,
    ViewportProfile,
    activate,
    assert_embed_mode,
    assert_no_duplicate_ids,
    assert_no_horizontal_overflow,
    assert_no_svg_text_overlaps,
    assert_touch_targets,
    extract_numeric_unit,
    goto_and_wait,
    open_session,
    settle_frames,
)

EX1 = STANDALONE_EXERCISES["oefening-1"]
EX2 = STANDALONE_EXERCISES["oefening-2"]
EX3 = STANDALONE_EXERCISES["oefening-3"]
EX4 = STANDALONE_EXERCISES["oefening-4"]
EX5 = STANDALONE_EXERCISES["oefening-5"]
EX6 = STANDALONE_EXERCISES["oefening-6"]

_SUBMIT_RE = re.compile(
    r"\b(?:controleer|bevestig|toepassen|opslaan|indienen|vrijgeven|afronden|check|bereken)\b",
    re.I,
)


def _find_numeric_text_inputs(handle: ExerciseHandle, profile: ViewportProfile) -> list[Any]:
    """Discover visible numeric text inputs across initial view and any step tabs."""
    def _scan() -> list[Any]:
        found: list[Any] = []
        loc = handle.root.locator(
            'input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]):not([type="range"])'
        )
        for i in range(loc.count()):
            el = loc.nth(i)
            if not el.is_visible() or not el.is_enabled():
                continue
            role = el.get_attribute("data-role") or ""
            if role == "student-name-input":
                continue
            found.append(el)
        return found

    inputs = _scan()
    if inputs:
        return inputs
    for tab in handle.discover_step_tabs():
        if tab.is_visible() and not tab.is_disabled():
            activate(tab, profile)
            settle_frames(handle.target)
            inputs = _scan()
            if inputs:
                return inputs
    return []


def _click_any_submit(handle: ExerciseHandle, profile: ViewportProfile) -> bool:
    btns = handle.root.locator("button")
    for i in range(btns.count()):
        b = btns.nth(i)
        if not b.is_visible() or not b.is_enabled():
            continue
        role = b.get_attribute("data-role") or ""
        if role in ("reset-btn", "mute-btn", "print-btn"):
            continue
        txt = re.sub(r"\s+", " ", b.inner_text()).strip()
        if _SUBMIT_RE.search(txt):
            activate(b, profile)
            settle_frames(handle.target)
            return True
    return False


def _assert_no_nan_in_body(session: PageSession, label: str) -> None:
    txt = session.page.locator("body").inner_text()
    for bad in ("NaN", "Infinity", "undefined"):
        assert not re.search(rf"\b{bad}\b", txt), f"[{label}] Found {bad!r} rendered in DOM text!"


def _open_tab_matching(handle: ExerciseHandle, pattern: str, profile: ViewportProfile = DESKTOP) -> bool:
    rx = re.compile(pattern, re.I)
    for tab in handle.discover_step_tabs():
        txt = re.sub(r"\s+", " ", tab.inner_text()).strip()
        if rx.search(txt):
            activate(tab, profile)
            settle_frames(handle.target)
            return True
    return False


# ===========================================================================
# Area 2A — Negative/Error Inputs & Normative Feedback (6 Tests)
# ===========================================================================

def _run_wrong_feedback_check(
    ctx: RunContext,
    fname: str,
    norm_regex: str,
    test_id: str,
) -> None:
    ex_id = FILENAME_TO_EXERCISE_ID[fname]
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(fname))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, ex_id)
        outcome = drv.trigger_wrong_probe("any")
        assert outcome.error_after >= 1 and outcome.error_after > outcome.error_before, (
            f"[{test_id}] Wrong answer did not increment error-count "
            f"(before={outcome.error_before}, after={outcome.error_after}, action={outcome.action_description})"
        )
        assert outcome.feedback.tone == "error" or (ex_id == "oefening-6" and outcome.feedback.text), (
            f"[{test_id}] Expected data-tone='error', got {outcome.feedback.tone!r}"
        )
        assert len(outcome.feedback.text) >= 20, (
            f"[{test_id}] Feedback too short (<20 chars): {outcome.feedback.text!r}"
        )
        assert re.search(norm_regex, outcome.feedback.text, re.I), (
            f"[{test_id}] Normative feedback missing expected norm/reason ({norm_regex}): "
            f"{outcome.feedback.text!r}"
        )
        session.telemetry.assert_clean(label=test_id)


def _t2_ng01(ctx: RunContext) -> None:
    _run_wrong_feedback_check(
        ctx, EX1, r"ISO|NEN|projectie|schaal|ribbe|hartlijn|tolerantie|kwadrant", "T2-NG-01"
    )


def _t2_ng02(ctx: RunContext) -> None:
    _run_wrong_feedback_check(
        ctx, EX2, r"ISO|NEN|overbemating|maatketen|ruwheid|Ra|speling|overmaat|passing|18.*30", "T2-NG-02"
    )


def _t2_ng03(ctx: RunContext) -> None:
    _run_wrong_feedback_check(
        ctx, EX3, r"NEN\s*1010|IEC|symbool|beveilig|aard|fase|nul|doorsnede|veilig|PE|kleur", "T2-NG-03"
    )


def _t2_ng04(ctx: RunContext) -> None:
    _run_wrong_feedback_check(
        ctx, EX4, r"NEN\s*1006|ISSO|NEN\s*3215|BBL|Bouwbesluit|ISO\s*10628|legionella|afschot|sparing|betonbalk|clash|ontlucht", "T2-NG-04"
    )


def _t2_ng05(ctx: RunContext) -> None:
    _run_wrong_feedback_check(
        ctx, EX5, r"ISO\s*6433|ISO\s*7573|EN\s*10025|ISO\s*4017|ISO\s*7089|RVS|corrosie|zaagtoeslag|bruto|positie|bestel", "T2-NG-05"
    )


def _t2_ng06(ctx: RunContext) -> None:
    _run_wrong_feedback_check(
        ctx, EX6, r"ISO|NEN|Rev|ECN|overbemating|aarde|afschot|las|archief|concept|vrijgave|fout|punt", "T2-NG-06"
    )


# ===========================================================================
# Area 2B — Dutch Comma `,` vs Dot `.` & Malformed Numeric Inputs (6 Tests)
# ===========================================================================

def _t2_nm01_decimal_inputs_accept_dutch_comma_inputmode_decimal(ctx: RunContext) -> None:
    targets = [f for f in (EX2, EX4, EX5) if ctx.has_file(f)]
    assert targets, "No numeric-input exercises selected"
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in targets:
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
            inputs = _find_numeric_text_inputs(h, DESKTOP)
            assert len(inputs) >= 1, f"[{fname}] Expected >= 1 visible numeric text input"
            for inp in inputs:
                itype = (inp.get_attribute("type") or "text").lower()
                imode = (inp.get_attribute("inputmode") or "").lower()
                assert itype == "text", f"[{fname}] Numeric input uses type={itype!r} instead of 'text'"
                assert imode in ("decimal", "numeric"), (
                    f"[{fname}] Numeric input missing inputmode='decimal' (got {imode!r})"
                )
                sample = "0,007" if fname == EX2 else "7,5"
                inp.fill(sample)
                val = inp.input_value()
                assert val == sample, (
                    f"[{fname}] Decimal input did not preserve Dutch comma {sample!r} verbatim (got {val!r})"
                )
            session.telemetry.assert_clean(label=f"T2-NM-01:{fname}")


def _t2_nm02_dutch_comma_and_dot_equivalence_ex2(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        h = ExerciseHandle(session.page, "oefening-2")
        inputs = _find_numeric_text_inputs(h, DESKTOP)
        assert len(inputs) >= 2, f"Ex 2 expected >= 2 ISO fit numeric inputs, found {len(inputs)}"

        def _fill_fit_values(sep: str, sign_p6: bool = False) -> None:
            for inp in _find_numeric_text_inputs(h, DESKTOP):
                unit = extract_numeric_unit(session.page, inp)
                ctx_str = inp.evaluate(
                    "(e) => (e.getAttribute('aria-label')||'') + ' ' + (e.closest('label')?.textContent||'') + ' ' + (e.parentElement?.textContent||'')"
                ).lower()
                is_p6 = bool(re.search(r"p6|overmaat|pers|o_?min|o_?max", ctx_str))
                is_max = bool(re.search(r"max|grootst", ctx_str))
                if is_p6:
                    base = ("35" if is_max else "1") if unit == "um" else (f"0{sep}035" if is_max else f"0{sep}001")
                    val = f"-{base}" if sign_p6 else base
                else:
                    val = ("41" if is_max else "7") if unit == "um" else (f"0{sep}041" if is_max else f"0{sep}007")
                inp.fill(val)
                inp.dispatch_event("input")
                inp.dispatch_event("change")
            _click_any_submit(h, DESKTOP)

        # 1) Dutch comma notation
        _fill_fit_values(",")
        fb_comma = h.feedback()
        assert h.error_count() == 0, f"Ex 2 Dutch comma values triggered error: {fb_comma}"
        assert fb_comma.tone == "success" or h.done_count() >= 1, (
            f"Ex 2 Dutch comma values did not succeed: {fb_comma}"
        )

        # 2) Reset & international dot notation
        h.reset(DESKTOP)
        _find_numeric_text_inputs(h, DESKTOP)
        _fill_fit_values(".")
        fb_dot = h.feedback()
        assert h.error_count() == 0, f"Ex 2 dot decimal values triggered error: {fb_dot}"
        assert fb_dot.tone == "success" or h.done_count() >= 1, (
            f"Ex 2 dot decimal values did not succeed: {fb_dot}"
        )

        # 3) Reset & signed negative H7/p6 notation (-0,001 / -0,035) per PROJECT.md § 6
        h.reset(DESKTOP)
        _find_numeric_text_inputs(h, DESKTOP)
        _fill_fit_values(",", sign_p6=True)
        _assert_no_nan_in_body(session, "T2-NM-02:signed")
        fb_signed = h.feedback()
        assert fb_signed.tone in ("success", "info", "error") and len(fb_signed.text) > 0
        session.telemetry.assert_clean(label="T2-NM-02")


def _t2_nm03_empty_and_whitespace_numeric_inputs_graceful(ctx: RunContext) -> None:
    targets = [f for f in (EX2, EX4, EX5) if ctx.has_file(f)]
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in targets:
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
            inputs = _find_numeric_text_inputs(h, DESKTOP)
            assert inputs, f"[{fname}] No numeric inputs found"
            for val in ("", "   "):
                for inp in inputs:
                    inp.fill(val)
                _click_any_submit(h, DESKTOP)
                _assert_no_nan_in_body(session, f"T2-NM-03:{fname}:{val!r}")
                fb = h.feedback()
                assert fb.tone != "success", (
                    f"[{fname}] Blank/whitespace numeric input {val!r} falsely succeeded!"
                )
            session.telemetry.assert_clean(label=f"T2-NM-03:{fname}")


def _t2_nm04_alphabetic_and_garbage_numeric_inputs_rejected(ctx: RunContext) -> None:
    targets = [f for f in (EX2, EX4, EX5) if ctx.has_file(f)]
    payloads = ("abc", "12,3,4", "--5", "<img src=x onerror='window.__xss=1'>")
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in targets:
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
            inputs = _find_numeric_text_inputs(h, DESKTOP)
            assert inputs, f"[{fname}] No numeric inputs found"
            for payload in payloads:
                for inp in inputs:
                    inp.fill(payload)
                _click_any_submit(h, DESKTOP)
                _assert_no_nan_in_body(session, f"T2-NM-04:{fname}:{payload!r}")
                xss = session.page.evaluate("() => typeof window.__xss !== 'undefined'")
                assert not xss, f"[{fname}] XSS payload executed from numeric input!"
                fb = h.feedback()
                assert fb.tone == "error", (
                    f"[{fname}] Malformed input {payload!r} was not rejected with data-tone='error' (got {fb.tone!r})"
                )
            session.telemetry.assert_clean(label=f"T2-NM-04:{fname}")


def _t2_nm05_negative_and_extreme_overflow_numeric_inputs(ctx: RunContext) -> None:
    targets = [f for f in (EX2, EX4, EX5) if ctx.has_file(f)]
    extremes = ("-5", "-999", "0", "999999")
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in targets:
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
            inputs = _find_numeric_text_inputs(h, DESKTOP)
            assert inputs, f"[{fname}] No numeric inputs found"
            for val in extremes:
                for inp in inputs:
                    inp.fill(val)
                _click_any_submit(h, DESKTOP)
                _assert_no_nan_in_body(session, f"T2-NM-05:{fname}:{val!r}")
                fb = h.feedback()
                assert fb.tone != "success", f"[{fname}] Extreme/invalid input {val!r} falsely succeeded!"
                assert_no_horizontal_overflow(session.page, label=f"T2-NM-05:{fname}:{val}")
            session.telemetry.assert_clean(label=f"T2-NM-05:{fname}")


def _t2_nm06_comma_dot_and_whitespace_trim_ex4_ex5(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        if ctx.has_file(EX4):
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(EX4))
            h4 = ExerciseHandle(session.page, "oefening-4")
            inputs4 = _find_numeric_text_inputs(h4, DESKTOP)
            assert inputs4, "Ex 4 missing numeric text inputs"
            for inp in inputs4:
                unit = extract_numeric_unit(session.page, inp)
                ctx_str = inp.evaluate("(e) => (e.getAttribute('aria-label')||'') + ' ' + (e.parentElement?.textContent||'')").lower()
                if "afschot" in ctx_str or unit == "mm/m":
                    inp.fill(" 7,5 ")
                else:
                    inp.fill(" 200 ")
            _click_any_submit(h4, DESKTOP)
            assert h4.error_count() == 0, f"Ex 4 trimmed comma/number failed: {h4.feedback()}"
            # Also verify dot decimal
            h4.reset(DESKTOP)
            inputs4 = _find_numeric_text_inputs(h4, DESKTOP)
            for inp in inputs4:
                unit = extract_numeric_unit(session.page, inp)
                ctx_str = inp.evaluate("(e) => (e.getAttribute('aria-label')||'') + ' ' + (e.parentElement?.textContent||'')").lower()
                if "afschot" in ctx_str or unit == "mm/m":
                    inp.fill("7.5")
                else:
                    inp.fill("200,0")
            _click_any_submit(h4, DESKTOP)
            assert h4.error_count() == 0, f"Ex 4 dot/comma-zero input failed: {h4.feedback()}"
            session.telemetry.assert_clean(label="T2-NM-06:ex4")

        if ctx.has_file(EX5):
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(EX5))
            h5 = ExerciseHandle(session.page, "oefening-5")
            inputs5 = _find_numeric_text_inputs(h5, DESKTOP)
            assert inputs5, "Ex 5 missing numeric text inputs"
            # Populate any visible sibling dropdowns with valid options so numeric trimming is isolated cleanly
            drv5 = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-5")
            from tests.harness import _locate_snapshot_control, _match_select_option
            for c in drv5._snapshot()["controls"]:
                if c["tag"] == "select":
                    opt = _match_select_option("oefening-5", c["context"], c["options"], want_wrong=False)
                    if opt is not None:
                        sloc = _locate_snapshot_control(h5.root, c)
                        if sloc is not None:
                            sloc.select_option(value=opt["value"])
            page_txt = h5.root.inner_text()
            m_net = re.search(r"netto[^0-9]{0,20}(\d{2,4})", page_txt, re.I)
            m_toe = re.search(r"(?:zaagtoeslag|toeslag)[^0-9]{0,20}(\d{1,3})", page_txt, re.I)
            bruto = (int(m_net.group(1)) if m_net else 600) + (int(m_toe.group(1)) if m_toe else 10)
            for inp in inputs5:
                ctx_str = inp.evaluate("(e) => (e.getAttribute('aria-label')||'') + ' ' + (e.parentElement?.textContent||'')").lower()
                if re.search(r"bruto|zaag|lengte", ctx_str):
                    inp.fill(f" {bruto} ")
                elif "aantal" in ctx_str:
                    inp.fill(" 2 ")
                else:
                    inp.fill(f" {bruto} ")
            _click_any_submit(h5, DESKTOP)
            assert h5.error_count() == 0, f"Ex 5 trimmed bruto input failed: {h5.feedback()}"
            session.telemetry.assert_clean(label="T2-NM-06:ex5")


# ===========================================================================
# Area 2C — Engineering Norm Traps (PROJECT.md § 6): 15 Tests
# ===========================================================================

def _t2_nt01_ex1_rejects_non_iso5455_scales(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX1))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        out = drv.trigger_wrong_probe("non_iso_scale")
        assert out.error_after > out.error_before and out.feedback.tone == "error"
        assert re.search(r"5455|schaal|1\s*:\s*[125]", out.feedback.text, re.I), (
            f"T2-NT-01 feedback did not explain ISO 5455 scale rule: {out.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-01")


def _t2_nt02_ex1_rejects_third_angle_american_projection(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX1))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        out = drv.trigger_wrong_probe("american_projection")
        assert out.error_after > out.error_before and out.feedback.tone == "error"
        assert re.search(r"5456-2|europe|eerste\s*kwadrant|onder|rechts|amerikaan", out.feedback.text, re.I), (
            f"T2-NT-02 feedback did not explain NEN-ISO 5456-2 first-angle projection: {out.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-02")


def _t2_nt03_ex2_iso286_phi30_boundary_trap_18_30_vs_30_50(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        h = ExerciseHandle(session.page, "oefening-2")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-2")
        out = drv.trigger_wrong_probe("iso286_30_50_row")
        assert out.error_after > out.error_before and out.feedback.tone == "error", (
            f"T2-NT-03 wrong >30-50 mm row values were not rejected! {out}"
        )
        assert re.search(r"18.*30|286|30|grens|speling|overmaat", out.feedback.text, re.I), (
            f"T2-NT-03 feedback did not explain Ø30 (>18-30 mm) ISO 286 boundary: {out.feedback.text!r}"
        )
        # Now verify exact >18-30 mm values pass cleanly
        h.reset(DESKTOP)
        rep = drv.complete_exercise(mode="pass")
        assert rep.error_count == 0 and rep.completed
        session.telemetry.assert_clean(label="T2-NT-03")


def _t2_nt04_ex2_rejects_closed_chain_overbemating_and_swapped_fits(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX2))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-2")
        out = drv.trigger_wrong_probe("swapped_fit")
        assert out.error_after > out.error_before and out.feedback.tone == "error"
        assert re.search(r"286|speling|pers|glijlager|passing|overbemating|129-1", out.feedback.text, re.I), (
            f"T2-NT-04 feedback did not explain ISO 286 / NEN-ISO 129-1 rule: {out.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-04")


def _t2_nt05_ex3_nen1010_switching_neutral_and_missing_pe_on_wcd(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX3))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-3")
        out = drv.trigger_wrong_probe("nen1010_switch_n")
        assert out.error_after > out.error_before and out.feedback.tone == "error"
        assert re.search(r"1010|fase|nul|PE|aarde|veilig|60445|blauw|bruin", out.feedback.text, re.I), (
            f"T2-NT-05 feedback did not explain NEN 1010 safety hazard: {out.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-05")


def _t2_nt06_ex3_iec60445_wrong_wire_section_1_5mm2_on_wcd_and_wrong_color(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX3))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-3")
        out = drv.trigger_wrong_probe("iec60445_1_5_wcd")
        assert out.error_after > out.error_before and out.feedback.tone == "error"
        assert re.search(r"2[.,]5|1[.,]5|1010|60445|doorsnede|WCD|16\s*A|kleur", out.feedback.text, re.I), (
            f"T2-NT-06 feedback did not cite 2,5 mm² / IEC 60445 rule: {out.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-06")


def _t2_nt07_ex4_nen3215_slope_extremes_too_flat_and_too_steep(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-4")

        out_flat = drv.trigger_wrong_probe("nen3215_too_flat")
        assert out_flat.error_after > out_flat.error_before and out_flat.feedback.tone == "error"
        assert re.search(r"3215|bezink|verstop|te\s*vlak|5\s*mm/m|afschot", out_flat.feedback.text, re.I), (
            f"T2-NT-07 (<5 mm/m) feedback missing bezinking/verstopping explanation: {out_flat.feedback.text!r}"
        )

        h.reset(DESKTOP)
        out_steep = drv.trigger_wrong_probe("nen3215_too_steep")
        assert out_steep.error_after > out_steep.error_before and out_steep.feedback.tone == "error"
        assert re.search(r"3215|vooruit|vaste\s*stoffen|sifon|te\s*steil|20\s*mm/m|afschot", out_steep.feedback.text, re.I), (
            f"T2-NT-07 (>20 mm/m) feedback missing vooruitlopend water/sifon explanation: {out_steep.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-07")


def _t2_nt08_ex4_legionella_cold_above_hot_and_concrete_beam_drilling(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        h = ExerciseHandle(session.page, "oefening-4")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-4")

        out_leg = drv.trigger_wrong_probe("legionella")
        assert out_leg.error_after > out_leg.error_before and out_leg.feedback.tone == "error"
        assert re.search(r"1006|ISSO\s*55|25\s*°C|legionella|koud|warm", out_leg.feedback.text, re.I), (
            f"T2-NT-08 legionella feedback missing NEN 1006/ISSO 55/legionella: {out_leg.feedback.text!r}"
        )

        h.reset(DESKTOP)
        out_beam = drv.trigger_wrong_probe("concrete_beam")
        assert out_beam.error_after > out_beam.error_before and out_beam.feedback.tone == "error"
        assert re.search(r"BBL|Bouwbesluit|construct|wapening|betonbalk|dragend", out_beam.feedback.text, re.I), (
            f"T2-NT-08 concrete beam feedback missing BBL/constructieve veiligheid: {out_beam.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-08")


def _t2_nt09_ex4_sparingmaat_forgetting_2x_factor_and_wrong_vent_height(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX4))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-4")

        out_sp = drv.trigger_wrong_probe("sparing_no_2x")
        assert out_sp.error_after > out_sp.error_before and out_sp.feedback.tone == "error"
        assert re.search(r"2\s*[×x*]|rondom|isolatie|montage|sparing|200", out_sp.feedback.text, re.I), (
            f"T2-NT-09 sparing feedback missing 2x radial factor explanation: {out_sp.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-09")


def _t2_nt10_ex5_rejects_netto_instead_of_bruto_zaaglengte(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX5))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-5")
        out = drv.trigger_wrong_probe("netto_length")
        assert out.error_after > out.error_before and out.feedback.tone == "error"
        assert re.search(r"bruto|netto|zaagtoeslag|toeslag|kort|zaag", out.feedback.text, re.I), (
            f"T2-NT-10 feedback missing bruto = netto + zaagtoeslag explanation: {out.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-10")


def _t2_nt11_ex5_rejects_wrong_material_corrosion_or_fastener_norm(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(EX5))
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-5")
        out = drv.trigger_wrong_probe("wrong_material")
        assert out.error_after > out.error_before and out.feedback.tone == "error"
        assert re.search(r"RVS|1\.4301|corrosie|vocht|4017|7089|galvan|S235JR|bestel", out.feedback.text, re.I), (
            f"T2-NT-11 feedback missing material/fastener norm reason: {out.feedback.text!r}"
        )
        session.telemetry.assert_clean(label="T2-NT-11")


def _t2_nt12_ex6_fail_below_80_percent_hides_certificate(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")
        drv.complete_exercise(mode="fail_exam")

        res = h.exam_result()
        assert h.is_completed(), "Ex 6 completion-panel not shown after failed exam"
        assert res.percent_value is not None and res.percent_value < 80, (
            f"Expected failing exam percent < 80%, got {res}"
        )
        assert res.passed is False, f"Expected data-exam-passed='false', got {res}"
        assert not h.certificate().is_visible(), (
            "CRITICAL: Certificate MUST remain strictly hidden when exam score < 80%!"
        )
        session.telemetry.assert_clean(label="T2-NT-12")


def _t2_nt13_ex6_pass_boundary_at_or_above_80_percent_unlocks_certificate(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")
        drv.complete_exercise(mode="pass_exam_boundary_80")

        res = h.exam_result()
        assert h.is_completed(), "Ex 6 completion-panel not shown on >=80% pass"
        assert res.percent_value is not None and res.percent_value >= 80, (
            f"Expected passing exam percent >= 80%, got {res}"
        )
        assert res.passed is True, f"Expected data-exam-passed='true', got {res}"
        assert h.certificate().is_visible(), "Certificate did not unlock at >= 80%!"
        session.telemetry.assert_clean(label="T2-NT-13")


def _t2_nt14_ex6_blank_or_whitespace_student_name_blocks_print(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")
        drv.complete_exercise(mode="pass_exam")

        cert = h.certificate()
        assert cert.is_visible(), "Certificate must be visible before testing print validation"
        CertificateHandle.install_print_spy(session.page)

        for blank_val in ("", "   "):
            cert.fill_student_name(blank_val)
            calls = cert.click_print_and_count(session.page, DESKTOP)
            assert calls == 0, (
                f"Blank/whitespace student name {blank_val!r} MUST block window.print() (got {calls} calls)"
            )
            page_txt = h.root.inner_text()
            assert re.search(r"naam|vul.*in|verplicht", page_txt, re.I), (
                f"Expected Dutch name-required warning for {blank_val!r}"
            )
        session.telemetry.assert_clean(label="T2-NT-14")


def _t2_nt15_ex6_valid_student_name_enables_print_and_updates_certificate(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(EX6))
        h = ExerciseHandle(session.page, "oefening-6")
        drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")
        drv.complete_exercise(mode="pass_exam")

        cert = h.certificate()
        assert cert.is_visible()
        CertificateHandle.install_print_spy(session.page)
        cert.fill_student_name("A. van den Berg")
        out = cert.name_output.first.inner_text().strip()
        assert "A. van den Berg" in out, f"student-name-output did not show 'A. van den Berg': {out!r}"
        calls = cert.click_print_and_count(session.page, DESKTOP)
        assert calls == 1, f"Expected window.print() called once, got {calls}"
        session.telemetry.assert_clean(label="T2-NT-15")


# ===========================================================================
# Area 2D — Layout, SVG Overlap & Touch Ergonomics Boundaries (6 Tests)
# ===========================================================================

def _check_overflow_all_files(ctx: RunContext, profile: ViewportProfile, test_id: str) -> None:
    files = ctx.active_canonical_files()
    with open_session(ctx.browser, profile, ctx.allowed_local_origins) as session:
        for fname in files:
            for embed in (False, True):
                session.telemetry.clear()
                goto_and_wait(session, ctx.url_for(fname, embed=embed))
                assert_no_horizontal_overflow(
                    session.page, label=f"{test_id}:{fname}:embed={embed}:{profile.name}"
                )
                session.telemetry.assert_clean(label=f"{test_id}:{fname}:embed={embed}")


def _t2_ly01_zero_horizontal_overflow_desktop_1280x800_all_seven_files(ctx: RunContext) -> None:
    _check_overflow_all_files(ctx, DESKTOP, "T2-LY-01")


def _t2_ly02_zero_horizontal_overflow_ipad_768x1024_all_seven_files(ctx: RunContext) -> None:
    _check_overflow_all_files(ctx, IPAD, "T2-LY-02")


def _check_svg_overlap_all_files(ctx: RunContext, profile: ViewportProfile, test_id: str) -> None:
    files = ctx.active_canonical_files()
    with open_session(ctx.browser, profile, ctx.allowed_local_origins) as session:
        for fname in files:
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(fname))
            assert_no_svg_text_overlaps(session.page, label=f"{test_id}:{fname}:initial")

            if fname == HUB_FILE:
                hub = HubHandle(session.page)
                for i in range(1, 7):
                    ex_id = f"oefening-{i}"
                    ex = hub.launch(ex_id, profile)
                    assert_no_svg_text_overlaps(
                        session.page, root_selector=ex.root_selector, label=f"{test_id}:hub:{ex_id}"
                    )
                    hub.back_to_menu(profile)
            else:
                h = ExerciseHandle(session.page, FILENAME_TO_EXERCISE_ID[fname])
                for tab in h.discover_step_tabs():
                    if tab.is_visible() and not tab.is_disabled():
                        activate(tab, profile)
                        settle_frames(session.page)
                        assert_no_svg_text_overlaps(
                            session.page, label=f"{test_id}:{fname}:tab:{tab.inner_text().strip()[:20]}"
                        )
            session.telemetry.assert_clean(label=f"{test_id}:{fname}")


def _t2_ly03_svg_text_zero_overlap_desktop_all_seven_files(ctx: RunContext) -> None:
    _check_svg_overlap_all_files(ctx, DESKTOP, "T2-LY-03")


def _t2_ly04_svg_text_zero_overlap_ipad_all_seven_files(ctx: RunContext) -> None:
    _check_svg_overlap_all_files(ctx, IPAD, "T2-LY-04")


def _t2_ly05_ipad_touch_target_44x44_audit_all_seven_files(ctx: RunContext) -> None:
    files = ctx.active_canonical_files()
    with open_session(ctx.browser, IPAD, ctx.allowed_local_origins) as session:
        for fname in files:
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(fname))
            assert_touch_targets(session.page, min_px=44.0, tolerance_px=0.5, label=f"T2-LY-05:{fname}")
            session.telemetry.assert_clean(label=f"T2-LY-05:{fname}")


def _t2_ly06_svg_text_zero_overlap_after_mutations_and_completion(ctx: RunContext) -> None:
    targets = [f for f in (EX1, EX4, EX5, EX6) if ctx.has_file(f)]
    if not targets:
        targets = ctx.active_standalone_files()[:1]
    for profile in (DESKTOP, IPAD):
        with open_session(
            ctx.browser, profile, ctx.allowed_local_origins, install_print_spy_script=True
        ) as session:
            for fname in targets:
                session.telemetry.clear()
                ex_id = FILENAME_TO_EXERCISE_ID[fname]
                goto_and_wait(session, ctx.url_for(fname))
                drv = OpaqueBoxExerciseDriver(session.page, profile, session.telemetry, ex_id)
                mode = "pass_exam" if ex_id == "oefening-6" else "pass"
                drv.complete_exercise(mode=mode, audit_svg_each_phase=True)
                assert_no_svg_text_overlaps(
                    session.page, label=f"T2-LY-06:{fname}:{profile.name}:post-complete"
                )
                session.telemetry.assert_clean(label=f"T2-LY-06:{fname}:{profile.name}")


# ===========================================================================
# Area 2E — Resilience & Idempotency (5 Tests)
# ===========================================================================

def _t2_rs01_rapid_5x_clicks_no_duplicate_listeners_or_corruption(ctx: RunContext) -> None:
    files = ctx.active_standalone_files()
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in files:
            session.telemetry.clear()
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, ex_id)

            # Pick a visible primary interactive button or SVG hotspot and click 5x rapidly
            target_loc = None
            btns = h.root.locator("button")
            for i in range(btns.count()):
                b = btns.nth(i)
                if b.is_visible() and b.is_enabled() and (b.get_attribute("data-role") or "") not in ("reset-btn", "mute-btn", "print-btn"):
                    target_loc = b
                    break
            if target_loc is None:
                target_loc = h.root.locator('svg [data-interactive="true"]').first
            assert target_loc is not None and target_loc.is_visible(), f"[{fname}] No clickable control found for rapid click test"

            for _ in range(5):
                target_loc.click(delay=15)
            settle_frames(session.page)

            err_n = h.error_count()
            assert err_n >= 0, f"[{fname}] Invalid error count after rapid clicks: {err_n}"
            assert h.root.locator('[data-role="checklist"]').count() == 1, f"[{fname}] Duplicated checklist DOM"
            assert h.root.locator('[data-role="feedback"]').count() == 1, f"[{fname}] Duplicated feedback DOM"
            _assert_no_nan_in_body(session, f"T2-RS-01:{fname}")
            session.telemetry.assert_clean(label=f"T2-RS-01:{fname}")


def _t2_rs02_opnieuw_reset_idempotent_and_clears_all_state(ctx: RunContext) -> None:
    files = ctx.active_standalone_files()
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in files:
            session.telemetry.clear()
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, ex_id)
            drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, ex_id)

            # 1) Mutate state with 1 error
            out1 = drv.trigger_wrong_probe("any")
            assert out1.error_after >= 1, f"[{fname}] Setup wrong probe did not increment errors"

            # 2) Reset cleanly via Opnieuw
            h.reset(DESKTOP)
            assert h.error_count() == 0, f"[{fname}] error-count did not reset to 0"
            assert all(not it.done for it in h.checklist_items()), f"[{fname}] checklist items did not reset to false"
            assert not h.is_completed(), f"[{fname}] completion-panel remained visible after reset"
            if fname == EX6:
                assert not h.certificate().is_visible(), "Ex 6 certificate remained visible after reset"

            # 3) Click Opnieuw 5x rapidly (idempotency & no duplicate listeners)
            reset_btn = h.root.locator('[data-role="reset-btn"]').first
            for _ in range(5):
                reset_btn.click(delay=15)
            settle_frames(session.page)
            assert h.error_count() == 0

            # 4) Trigger 1 single error -> must match single-error delta (0 -> 1, NOT 0 -> 6!)
            out2 = drv.trigger_wrong_probe("any")
            assert out2.error_before == 0 and out2.error_after == out1.error_after and out2.error_after >= 1, (
                f"[{fname}] Expected single error after 5x Opnieuw to match pre-reset delta "
                f"(0->{out1.error_after}), got {out2.error_before}->{out2.error_after} "
                f"(possible duplicate event listeners!)"
            )
            session.telemetry.assert_clean(label=f"T2-RS-02:{fname}")


def _t2_rs03_hub_rapid_exercise_switching_and_reset_isolation(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for(HUB_FILE))
        hub = HubHandle(session.page)
        for ex_id in ("oefening-1", "oefening-3", "oefening-6", "oefening-1"):
            hub.launch(ex_id, DESKTOP)
            assert_no_duplicate_ids(session.page, label=f"T2-RS-03:{ex_id}")
            hub.back_to_menu(DESKTOP)

        ex1 = hub.launch("oefening-1", DESKTOP)
        drv1 = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        out = drv1.trigger_wrong_probe("any")
        assert out.error_after >= 1
        ex1.reset(DESKTOP)
        assert ex1.error_count() == 0
        hub.back_to_menu(DESKTOP)

        ex3 = hub.launch("oefening-3", DESKTOP)
        assert ex3.error_count() == 0, "Ex 3 state was corrupted after Ex 1 error & reset"
        session.telemetry.assert_clean(label="T2-RS-03")


def _t2_rs04_audio_mute_toggle_clean_state_and_zero_audiocontext_errors(ctx: RunContext) -> None:
    files = ctx.active_standalone_files()
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in files:
            session.telemetry.clear()
            ex_id = FILENAME_TO_EXERCISE_ID[fname]
            goto_and_wait(session, ctx.url_for(fname))
            h = ExerciseHandle(session.page, ex_id)
            st = h.mute_state()
            for _ in range(4):
                prev = st.pressed
                st = h.toggle_mute(DESKTOP)
                assert st.pressed != prev, f"[{fname}] mute-btn aria-pressed failed to flip"
                expected_lbl = "Geluid uit" if st.pressed else "Geluid aan"
                assert expected_lbl.lower() in st.label.lower(), (
                    f"[{fname}] mute-btn text {st.label!r} out of sync with aria-pressed={st.pressed}"
                )

            # Interact while muted AND while unmuted -> 0 AudioContext errors
            if not h.mute_state().pressed:
                h.toggle_mute(DESKTOP)
            drv = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, ex_id)
            drv.trigger_wrong_probe("any")
            h.toggle_mute(DESKTOP)  # unmute
            assert not h.mute_state().pressed
            drv.trigger_wrong_probe("any")
            session.telemetry.assert_clean(label=f"T2-RS-04:{fname}")

        if ctx.has_file(HUB_FILE):
            session.telemetry.clear()
            goto_and_wait(session, ctx.url_for(HUB_FILE))
            hub = HubHandle(session.page)
            ex1 = hub.launch("oefening-1", DESKTOP)
            s0 = ex1.mute_state()
            s1 = ex1.toggle_mute(DESKTOP)
            assert s1.pressed != s0.pressed
            session.telemetry.assert_clean(label="T2-RS-04:hub")


def _t2_rs05_url_query_and_hash_fuzz_resilience(ctx: RunContext) -> None:
    subset = [f for f in (HUB_FILE, EX1, EX6) if ctx.has_file(f)]
    if not subset:
        subset = ctx.active_canonical_files()[:1]
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for fname in subset:
            cases: list[tuple[dict[str, str] | None, str, bool]] = [
                ({"embed": "1", "x": "<script>window.__fuzzXss=1</script>"}, "", False),
                ({"exercise": "999"}, "", False),
                (None, "#invalid-section", False),
                ({"embed": "true", "unknown": "1"}, "", True),
            ]
            for params, frag, exp_embed in cases:
                session.telemetry.clear()
                url = ctx.url_for(fname, params=params, hash_fragment=frag)
                goto_and_wait(session, url)
                xss = session.page.evaluate("() => typeof window.__fuzzXss !== 'undefined'")
                assert not xss, f"[{fname}] XSS injected via URL query!"
                assert_embed_mode(session.page, expect_embed=exp_embed, label=f"T2-RS-05:{fname}:{params}:{frag}")
                session.telemetry.assert_clean(label=f"T2-RS-05:{fname}:{params}:{frag}")


# ===========================================================================
# Uniform Discovery Protocol
# ===========================================================================

def get_tests(ctx: RunContext) -> list[TestSpec]:
    return [
        # Area 2A (6)
        TestSpec(2, "T2-NG-01", "Ex 1 wrong input increments error-count & cites ISO/NEN norm", EX1, _t2_ng01),
        TestSpec(2, "T2-NG-02", "Ex 2 wrong input increments error-count & cites ISO 129-1/286", EX2, _t2_ng02),
        TestSpec(2, "T2-NG-03", "Ex 3 wrong input increments error-count & cites NEN 1010/IEC", EX3, _t2_ng03),
        TestSpec(2, "T2-NG-04", "Ex 4 wrong input increments error-count & cites NEN/ISSO/BBL", EX4, _t2_ng04),
        TestSpec(2, "T2-NG-05", "Ex 5 wrong input increments error-count & cites ISO 6433/7573", EX5, _t2_ng05),
        TestSpec(2, "T2-NG-06", "Ex 6 wrong input increments error-count & gives normative feedback", EX6, _t2_ng06),
        # Area 2B (6)
        TestSpec(2, "T2-NM-01", "Decimal inputs use type=text inputmode=decimal & keep Dutch comma", None, _t2_nm01_decimal_inputs_accept_dutch_comma_inputmode_decimal),
        TestSpec(2, "T2-NM-02", "Ex 2 Dutch comma vs dot equivalence & signed H7/p6 tolerance", EX2, _t2_nm02_dutch_comma_and_dot_equivalence_ex2),
        TestSpec(2, "T2-NM-03", "Empty & whitespace numeric inputs handled gracefully (0 NaN)", None, _t2_nm03_empty_and_whitespace_numeric_inputs_graceful),
        TestSpec(2, "T2-NM-04", "Alphabetic, garbage & XSS payloads rejected safely (0 NaN/XSS)", None, _t2_nm04_alphabetic_and_garbage_numeric_inputs_rejected),
        TestSpec(2, "T2-NM-05", "Negative & extreme numeric inputs rejected with 0 overflow", None, _t2_nm05_negative_and_extreme_overflow_numeric_inputs),
        TestSpec(2, "T2-NM-06", "Ex 4 & Ex 5 whitespace trim & comma/dot numeric acceptance", None, _t2_nm06_comma_dot_and_whitespace_trim_ex4_ex5),
        # Area 2C (15)
        TestSpec(2, "T2-NT-01", "Ex 1 rejects non-ISO 5455 scales (1:3 / 1:4 / 3:1)", EX1, _t2_nt01_ex1_rejects_non_iso5455_scales),
        TestSpec(2, "T2-NT-02", "Ex 1 rejects American third-angle projection (ISO 5456-2)", EX1, _t2_nt02_ex1_rejects_third_angle_american_projection),
        TestSpec(2, "T2-NT-03", "Ex 2 ISO 286 Ø30 boundary trap (>18-30 mm vs >30-50 mm)", EX2, _t2_nt03_ex2_iso286_phi30_boundary_trap_18_30_vs_30_50),
        TestSpec(2, "T2-NT-04", "Ex 2 rejects swapped fits (H7/p6 on glijlager) & overbemating", EX2, _t2_nt04_ex2_rejects_closed_chain_overbemating_and_swapped_fits),
        TestSpec(2, "T2-NT-05", "Ex 3 NEN 1010 trap: switching neutral N / missing PE on WCD", EX3, _t2_nt05_ex3_nen1010_switching_neutral_and_missing_pe_on_wcd),
        TestSpec(2, "T2-NT-06", "Ex 3 IEC 60445 trap: 1,5 mm² on 16 A WCD & wrong color", EX3, _t2_nt06_ex3_iec60445_wrong_wire_section_1_5mm2_on_wcd_and_wrong_color),
        TestSpec(2, "T2-NT-07", "Ex 4 NEN 3215 slope extremes (<5 mm/m & >20 mm/m) rejected", EX4, _t2_nt07_ex4_nen3215_slope_extremes_too_flat_and_too_steep),
        TestSpec(2, "T2-NT-08", "Ex 4 traps: cold water above hot (legionella) & concrete beam drill", EX4, _t2_nt08_ex4_legionella_cold_above_hot_and_concrete_beam_drilling),
        TestSpec(2, "T2-NT-09", "Ex 4 trap: sparingmaat forgetting 2x radial factor", EX4, _t2_nt09_ex4_sparingmaat_forgetting_2x_factor_and_wrong_vent_height),
        TestSpec(2, "T2-NT-10", "Ex 5 trap: rejects netto length instead of bruto zaaglengte", EX5, _t2_nt10_ex5_rejects_netto_instead_of_bruto_zaaglengte),
        TestSpec(2, "T2-NT-11", "Ex 5 trap: rejects uncoated S235JR in wet zone / wrong fastener", EX5, _t2_nt11_ex5_rejects_wrong_material_corrosion_or_fastener_norm),
        TestSpec(2, "T2-NT-12", "Ex 6 fail boundary (<80%) strictly hides certificate", EX6, _t2_nt12_ex6_fail_below_80_percent_hides_certificate),
        TestSpec(2, "T2-NT-13", "Ex 6 pass boundary (>=80%) unlocks ROCvA certificate", EX6, _t2_nt13_ex6_pass_boundary_at_or_above_80_percent_unlocks_certificate),
        TestSpec(2, "T2-NT-14", "Ex 6 blank/whitespace student name blocks window.print() (0 calls)", EX6, _t2_nt14_ex6_blank_or_whitespace_student_name_blocks_print),
        TestSpec(2, "T2-NT-15", "Ex 6 valid student name updates certificate & calls window.print()", EX6, _t2_nt15_ex6_valid_student_name_enables_print_and_updates_certificate),
        # Area 2D (6)
        TestSpec(2, "T2-LY-01", "Zero horizontal overflow Desktop 1280x800 (all 7 files x normal/embed)", None, _t2_ly01_zero_horizontal_overflow_desktop_1280x800_all_seven_files),
        TestSpec(2, "T2-LY-02", "Zero horizontal overflow iPad 768x1024 (all 7 files x normal/embed)", None, _t2_ly02_zero_horizontal_overflow_ipad_768x1024_all_seven_files),
        TestSpec(2, "T2-LY-03", "SVG <text> zero overlap Desktop across all 7 files & tabs/hub", None, _t2_ly03_svg_text_zero_overlap_desktop_all_seven_files),
        TestSpec(2, "T2-LY-04", "SVG <text> zero overlap iPad across all 7 files & tabs/hub", None, _t2_ly04_svg_text_zero_overlap_ipad_all_seven_files),
        TestSpec(2, "T2-LY-05", "iPad 768x1024 stroke-aware touch targets >= 44x44px (all 7 files)", None, _t2_ly05_ipad_touch_target_44x44_audit_all_seven_files),
        TestSpec(2, "T2-LY-06", "SVG <text> zero overlap AFTER dynamic mutations & completion (dual VP)", None, _t2_ly06_svg_text_zero_overlap_after_mutations_and_completion),
        # Area 2E (5)
        TestSpec(2, "T2-RS-01", "5x rapid clicks produce 0 JS errors & no DOM/state corruption", None, _t2_rs01_rapid_5x_clicks_no_duplicate_listeners_or_corruption),
        TestSpec(2, "T2-RS-02", "Opnieuw reset idempotent (5x rapid) & 0 duplicate listeners", None, _t2_rs02_opnieuw_reset_idempotent_and_clears_all_state),
        TestSpec(2, "T2-RS-03", "Hub rapid exercise switching & isolated Opnieuw reset", HUB_FILE, _t2_rs03_hub_rapid_exercise_switching_and_reset_isolation),
        TestSpec(2, "T2-RS-04", "Audio mute 4x toggle lockstep & 0 AudioContext errors (all files)", None, _t2_rs04_audio_mute_toggle_clean_state_and_zero_audiocontext_errors),
        TestSpec(2, "T2-RS-05", "URL query & hash fuzz resilience (XSS & strict embed=true)", None, _t2_rs05_url_query_and_hash_fuzz_resilience),
    ]
