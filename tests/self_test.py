"""Self-test suite: pure-stdlib 680x340 PNG generator, 3 positive + 9 negative defect fixtures,
and ephemeral miniature 7-file contract fixture generator for --full-tiers verification.

Pure Python 3.12 stdlib + playwright.sync_api (zero pytest dependency, zero /tmp/Logo-ROCvA.png dependency).
"""

from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path
from typing import Any

from tests.harness import (
    DESKTOP,
    HUB_FILE,
    IPAD,
    LOGO_EXACT_ALT,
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
    audit_duplicate_ids,
    audit_horizontal_overflow,
    audit_svg_text_overlaps,
    audit_touch_targets,
    emulate_print,
    goto_and_wait,
    open_in_canvas_iframe,
    open_session,
)


# ---------------------------------------------------------------------------
# 1. Zero-Dependency In-Memory 680x340 ROCvA Synthetic PNG Generator
# ---------------------------------------------------------------------------

_CACHED_LOGO_URI: str | None = None


def make_synthetic_rocva_logo_data_uri() -> str:
    """Generate a valid 680x340 2:1 RGB PNG (white left, #ED1A3B right) using stdlib only."""
    global _CACHED_LOGO_URI
    if _CACHED_LOGO_URI is not None:
        return _CACHED_LOGO_URI

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        body = ctype + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 680, 340, 8, 2, 0, 0, 0)
    scanline = b"\x00" + (b"\xff\xff\xff" * 340) + (b"\xed\x1a\x3b" * 340)
    idat = zlib.compress(scanline * 340, level=9)
    png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    _CACHED_LOGO_URI = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")
    return _CACHED_LOGO_URI


# ---------------------------------------------------------------------------
# 2. Shared Minimal Shell Helpers for Synthetic Fixtures
# ---------------------------------------------------------------------------

_EMBED_HEAD_SCRIPT = """
<script>
(function () {
  var params = new URLSearchParams(window.location.search);
  var inIframe = false;
  try { inIframe = window.self !== window.top; } catch (e) { inIframe = true; }
  if (params.get('embed') === 'true' || inIframe) {
    document.documentElement.classList.add('is-embed');
    document.documentElement.setAttribute('data-embed-mode', 'true');
  }
})();
</script>
"""

_TAILWIND_HEAD = """
<script src="https://cdn.tailwindcss.com"></script>
<script>
tailwind.config = {
  theme: {
    extend: {
      colors: {
        rocva: '#ED1A3B',
        'rocva-dark': '#C81431',
        antraciet: '#1B1918',
        canvasbg: '#F4F5F7'
      }
    }
  }
};
</script>
"""

_BASE_CSS = """
<style>
  :root { --rocva: #ED1A3B; --antraciet: #1B1918; --canvasbg: #F4F5F7; }
  body { background-color: #F4F5F7; color: #1B1918; margin: 0; }
  .is-embed [data-embed-hide="true"] { display: none !important; }
  .is-embed .embed-compact { padding-top: 0.5rem !important; padding-bottom: 0.5rem !important; }
  button, select, input[type="text"], [role="button"], [role="tab"] { min-height: 44px; min-width: 44px; }
  @media print {
    .no-print, [data-embed-hide="true"], [data-hub-back="true"], [data-hub-launch],
    [data-role="reset-btn"], [data-role="mute-btn"], [data-role="print-btn"],
    [data-role="checklist"], [data-role="feedback"], header, footer { display: none !important; }
    [data-role="certificate"] { display: block !important; break-inside: avoid; max-height: 980px; }
  }
</style>
"""


# ---------------------------------------------------------------------------
# 3. Part A: 3 Positive + 9 Negative Core Harness Fixtures
# ---------------------------------------------------------------------------

def write_core_selftest_fixtures(root_dir: Path) -> None:
    """Write the 3 rich positive fixtures and 9 defect-injecting negative fixtures."""
    logo = make_synthetic_rocva_logo_data_uri()

    # --- Positive 1: Standalone Exercise ---
    (root_dir / "pos_standalone_exercise.html").write_text(
        f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Positieve Standalone Oefening — MBO College Westpoort</title>
  {_EMBED_HEAD_SCRIPT}
  {_TAILWIND_HEAD}
  {_BASE_CSS}
</head>
<body class="bg-[#F4F5F7] text-[#1B1918] antialiased">
<div id="ex1-app" class="ex1-scope max-w-4xl mx-auto p-4" data-exercise-id="oefening-1" data-locked-standalone="true">
  <header class="bg-white border-b-4 border-[#ED1A3B] rounded-lg p-3 mb-4 flex flex-wrap items-center justify-between gap-3">
    <div class="flex items-center gap-3">
      <img data-role="school-logo" src="{logo}" alt="{LOGO_EXACT_ALT}" class="h-12 aspect-[2/1] rounded ring-1 ring-black/10">
      <div>
        <div class="text-xs font-semibold text-[#ED1A3B]">MBO College Westpoort — ROC van Amsterdam</div>
        <h1 class="text-lg font-bold text-[#1B1918]">Testoefening Standalone</h1>
      </div>
    </div>
    <div class="flex items-center gap-2">
      <span class="px-3 py-2 bg-[#F4F5F7] rounded text-sm">Fouten: <strong data-role="error-count">0</strong></span>
      <button type="button" data-role="mute-btn" aria-pressed="false" class="px-3 py-2 min-h-[44px] min-w-[44px] rounded bg-[#1B1918] text-white text-sm">Geluid aan</button>
      <button type="button" data-role="reset-btn" class="px-3 py-2 min-h-[44px] min-w-[44px] rounded bg-[#ED1A3B] text-white text-sm">Opnieuw</button>
    </div>
  </header>

  <ul data-role="checklist" class="grid grid-cols-2 gap-2 mb-4">
    <li data-checklist-item="decimal" data-done="false" class="p-2 bg-white rounded border">Stap 1: Decimaal invoeren</li>
    <li data-checklist-item="hotspot" data-done="false" class="p-2 bg-white rounded border">Stap 2: Lijn aanklikken</li>
  </ul>

  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="p-3 mb-4 rounded bg-white border text-sm">
    Voer 0,041 mm in en klik de hartlijn aan.
  </div>

  <div class="bg-white p-4 rounded-lg border mb-4 space-y-3">
    <label for="ex1-dec" class="block text-sm font-medium">Speling S_max (mm)</label>
    <div class="flex flex-wrap gap-2">
      <input id="ex1-dec" type="text" inputmode="decimal" class="border rounded px-3 py-2 min-h-[44px]" placeholder="0,041">
      <button id="ex1-check" type="button" class="px-4 py-2 min-h-[44px] rounded bg-[#ED1A3B] text-white">Controleer</button>
    </div>
    <svg id="ex1-svg" viewBox="0 0 600 260" class="w-full max-w-[600px] h-auto border rounded bg-white">
      <defs>
        <linearGradient id="ex1-grad"><stop offset="0%" stop-color="#ddd"/></linearGradient>
      </defs>
      <rect x="20" y="20" width="560" height="220" fill="none" stroke="#1B1918" stroke-width="2"/>
      <text id="ex1-title" x="35" y="45" font-size="14" fill="#1B1918">Werktekening A3</text>
      <text id="ex1-multiline" x="35" y="80" font-size="13" fill="#1B1918">
        <tspan x="35" dy="0">Regel een schoon</tspan>
        <tspan x="35" dy="20">Regel twee schoon</tspan>
      </text>
      <text id="ex1-sub" x="35" y="135" font-size="13" fill="#1B1918">S<tspan dy="3" font-size="10">min</tspan></text>
      <g transform="translate(260, 40)">
        <text id="ex1-grp-a" x="0" y="20" font-size="13" fill="#1B1918">Groep A</text>
      </g>
      <g transform="translate(260, 100)">
        <text id="ex1-grp-b" x="0" y="20" font-size="13" fill="#1B1918">Groep B</text>
      </g>
      <text id="ex1-hidden-overlap" x="35" y="45" font-size="14" fill="#1B1918" style="display:none">Verborgen tekst</text>
      <g id="ex1-box-spot" data-interactive="true" role="button" tabindex="0" aria-label="Padded knopvlak">
        <rect x="400" y="40" width="60" height="60" fill="#F4F5F7" stroke="#1B1918" stroke-width="2"/>
        <text x="412" y="75" font-size="12" fill="#1B1918">Klep</text>
      </g>
      <g id="ex1-line-spot" data-interactive="true" role="button" tabindex="0" aria-label="Hartlijn boring">
        <line x1="510" y1="40" x2="510" y2="180" stroke="#ED1A3B" stroke-width="2" stroke-dasharray="10 4 2 4"/>
        <line x1="510" y1="40" x2="510" y2="180" stroke="transparent" stroke-width="64"/>
      </g>
    </svg>
  </div>

  <div data-role="completion-panel" class="hidden p-4 rounded-lg bg-emerald-50 border border-emerald-400">
    Oefening voltooid!
  </div>

  <footer data-embed-hide="true" class="mt-4 p-3 text-xs text-center text-gray-600">
    MBO College Westpoort — ROC van Amsterdam · Footer zichtbaar buiten Canvas
  </footer>
</div>
<script>
(function (root) {{
  var errEl = root.querySelector('[data-role="error-count"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var compEl = root.querySelector('[data-role="completion-panel"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var resetBtn = root.querySelector('[data-role="reset-btn"]');
  var decInput = root.querySelector('#ex1-dec');
  var checkBtn = root.querySelector('#ex1-check');
  var lineSpot = root.querySelector('#ex1-line-spot');
  var boxSpot = root.querySelector('#ex1-box-spot');
  var state = {{ errors: 0, decDone: false, spotDone: false, muted: false }};

  function updateHud() {{
    errEl.textContent = String(state.errors);
    root.querySelector('[data-checklist-item="decimal"]').setAttribute('data-done', state.decDone ? 'true' : 'false');
    root.querySelector('[data-checklist-item="hotspot"]').setAttribute('data-done', state.spotDone ? 'true' : 'false');
    compEl.classList.toggle('hidden', !(state.decDone && state.spotDone));
  }}
  function setFeedback(tone, text) {{
    fbEl.setAttribute('data-tone', tone);
    fbEl.textContent = text;
  }}
  checkBtn.addEventListener('click', function () {{
    var v = parseFloat(decInput.value.trim().replace(',', '.'));
    if (Math.abs(v - 0.041) < 1e-6) {{
      state.decDone = true;
      setFeedback('success', 'Correct volgens NEN-EN-ISO 286-2: S_max = 0,041 mm.');
    }} else {{
      state.errors += 1;
      setFeedback('error', 'Onjuist volgens NEN-EN-ISO 286-2: controleer de grensmaten voor Ø30 H7/g6.');
    }}
    updateHud();
  }});
  function handleSpot() {{
    state.spotDone = true;
    setFeedback('success', 'Hartlijn volgens ISO 128-24 (04.1) correct geselecteerd.');
    updateHud();
  }}
  lineSpot.addEventListener('click', handleSpot);
  lineSpot.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); handleSpot(); }} }});
  boxSpot.addEventListener('click', handleSpot);
  muteBtn.addEventListener('click', function () {{
    state.muted = !state.muted;
    muteBtn.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
    muteBtn.textContent = state.muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    state.errors = 0; state.decDone = false; state.spotDone = false;
    decInput.value = '';
    setFeedback('neutral', 'Voer 0,041 mm in en klik de hartlijn aan.');
    updateHud();
  }}
  resetBtn.addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: (state.decDone?1:0)+(state.spotDone?1:0), total: 2 }}; }} }};
}})(document.getElementById('ex1-app'));
</script>
</body>
</html>
""",
        encoding="utf-8",
    )

    # --- Positive 2: Exam & Certificate ---
    (root_dir / "pos_exam_certificate.html").write_text(
        f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Positief Examen & Certificaat — MBO College Westpoort</title>
  {_EMBED_HEAD_SCRIPT}
  {_TAILWIND_HEAD}
  {_BASE_CSS}
</head>
<body class="bg-[#F4F5F7] text-[#1B1918] antialiased">
<div id="ex6-app" class="ex6-scope max-w-4xl mx-auto p-4" data-exercise-id="oefening-6" data-locked-standalone="true">
  <header class="no-print bg-white border-b-4 border-[#ED1A3B] rounded-lg p-3 mb-4 flex flex-wrap items-center justify-between gap-3">
    <div class="flex items-center gap-3">
      <img data-role="school-logo" src="{logo}" alt="{LOGO_EXACT_ALT}" class="h-12 aspect-[2/1] rounded">
      <div>
        <div class="text-xs font-semibold text-[#ED1A3B]">MBO College Westpoort — ROC van Amsterdam</div>
        <h1 class="text-lg font-bold">Praktijkexamen Simulatie</h1>
      </div>
    </div>
    <div class="flex items-center gap-2">
      <span>Fouten: <strong data-role="error-count">0</strong></span>
      <button type="button" data-role="mute-btn" aria-pressed="false" class="px-3 py-2 min-h-[44px] bg-[#1B1918] text-white rounded">Geluid aan</button>
      <button type="button" data-role="reset-btn" class="px-3 py-2 min-h-[44px] bg-[#ED1A3B] text-white rounded">Opnieuw</button>
    </div>
  </header>

  <ul data-role="checklist" class="no-print grid grid-cols-3 gap-2 mb-4">
    <li data-checklist-item="f1" data-done="false" class="p-2 bg-white rounded border">Fase 1</li>
    <li data-checklist-item="f2" data-done="false" class="p-2 bg-white rounded border">Fase 2</li>
    <li data-checklist-item="f3" data-done="false" class="p-2 bg-white rounded border">Fase 3</li>
  </ul>

  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="no-print p-3 mb-4 bg-white rounded border text-sm">
    Kies een examensimulatie.
  </div>

  <div class="no-print flex gap-3 mb-4">
    <button id="ex6-fail-btn" type="button" class="px-4 py-2 min-h-[44px] bg-gray-700 text-white rounded">Rond af (7/10 = 70%)</button>
    <button id="ex6-pass-btn" type="button" class="px-4 py-2 min-h-[44px] bg-[#ED1A3B] text-white rounded">Rond af (8/10 = 80%)</button>
  </div>

  <div data-role="completion-panel" data-exam-passed="false" class="hidden p-4 bg-white rounded border mb-4">
    <p class="no-print">Score: <strong data-role="exam-score">0/10</strong> (<strong data-role="exam-percent">0%</strong>)</p>
    <section data-role="certificate" class="hidden mt-4 p-6 bg-white border-4 border-[#ED1A3B] rounded-lg">
      <div class="flex items-center justify-between mb-4">
        <img data-role="school-logo" src="{logo}" alt="{LOGO_EXACT_ALT}" class="h-16 aspect-[2/1] rounded">
        <div class="text-right text-sm">MBO College Westpoort — ROC van Amsterdam<br>KD Crebo 23123</div>
      </div>
      <h2 class="text-xl font-bold mb-2">Certificaat Praktijkexamen Technisch Tekenen</h2>
      <p class="mb-2">Uitgereikt aan: <strong data-role="student-name-output">________________</strong></p>
      <div class="no-print mt-4 flex flex-wrap gap-2">
        <input type="text" data-role="student-name-input" placeholder="Naam van de student" class="border rounded px-3 py-2 min-h-[44px]">
        <button type="button" data-role="print-btn" class="px-4 py-2 min-h-[44px] bg-[#ED1A3B] text-white rounded">Printen / Opslaan als PDF</button>
      </div>
    </section>
  </div>

  <footer data-embed-hide="true" class="mt-4 text-xs text-center text-gray-600">MBO College Westpoort</footer>
</div>
<script>
(function (root) {{
  var comp = root.querySelector('[data-role="completion-panel"]');
  var cert = root.querySelector('[data-role="certificate"]');
  var scoreEl = root.querySelector('[data-role="exam-score"]');
  var pctEl = root.querySelector('[data-role="exam-percent"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var errEl = root.querySelector('[data-role="error-count"]');
  var nameIn = root.querySelector('[data-role="student-name-input"]');
  var nameOut = root.querySelector('[data-role="student-name-output"]');
  var printBtn = root.querySelector('[data-role="print-btn"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var muted = false;

  function finish(score) {{
    var pct = Math.round((score / 10) * 100);
    var passed = pct >= 80;
    scoreEl.textContent = score + '/10';
    pctEl.textContent = pct + '%';
    comp.setAttribute('data-exam-passed', passed ? 'true' : 'false');
    comp.classList.remove('hidden');
    cert.classList.toggle('hidden', !passed);
    root.querySelectorAll('[data-checklist-item]').forEach(function (li) {{ li.setAttribute('data-done', 'true'); }});
    fbEl.setAttribute('data-tone', passed ? 'success' : 'error');
    fbEl.textContent = passed ? 'Geslaagd voor het praktijkexamen (80%)!' : 'Niet geslaagd (70% < 80%). Klik Opnieuw.';
  }}
  root.querySelector('#ex6-fail-btn').addEventListener('click', function () {{ errEl.textContent = '3'; finish(7); }});
  root.querySelector('#ex6-pass-btn').addEventListener('click', function () {{ errEl.textContent = '2'; finish(8); }});
  nameIn.addEventListener('input', function () {{
    nameOut.textContent = nameIn.value.trim() || '________________';
  }});
  printBtn.addEventListener('click', function () {{
    if (!nameIn.value.trim()) {{
      fbEl.setAttribute('data-tone', 'error');
      fbEl.textContent = 'Vul eerst de naam van de student in voordat je print.';
      nameIn.focus();
      return;
    }}
    nameOut.textContent = nameIn.value.trim();
    window.print();
  }});
  muteBtn.addEventListener('click', function () {{
    muted = !muted;
    muteBtn.setAttribute('aria-pressed', muted ? 'true' : 'false');
    muteBtn.textContent = muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    errEl.textContent = '0';
    nameIn.value = '';
    nameOut.textContent = '________________';
    comp.classList.add('hidden');
    comp.setAttribute('data-exam-passed', 'false');
    cert.classList.add('hidden');
    root.querySelectorAll('[data-checklist-item]').forEach(function (li) {{ li.setAttribute('data-done', 'false'); }});
    fbEl.setAttribute('data-tone', 'neutral');
    fbEl.textContent = 'Kies een examensimulatie.';
  }}
  root.querySelector('[data-role="reset-btn"]').addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: 0, total: 3 }}; }} }};
}})(document.getElementById('ex6-app'));
</script>
</body>
</html>
""",
        encoding="utf-8",
    )

    # --- Positive 3: Combined Hub ---
    (root_dir / "pos_hub_index.html").write_text(
        f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Positieve Hub — MBO College Westpoort</title>
  {_EMBED_HEAD_SCRIPT}
  {_TAILWIND_HEAD}
  {_BASE_CSS}
</head>
<body class="bg-[#F4F5F7] text-[#1B1918] antialiased">
<div id="hub-app" class="max-w-4xl mx-auto p-4" data-hub="true">
  <header class="bg-white border-b-4 border-[#ED1A3B] rounded-lg p-3 mb-4 flex items-center justify-between gap-3">
    <div class="flex items-center gap-3">
      <img data-role="school-logo" src="{logo}" alt="{LOGO_EXACT_ALT}" class="h-12 aspect-[2/1] rounded">
      <div>
        <div class="text-xs font-semibold text-[#ED1A3B]">MBO College Westpoort — ROC van Amsterdam</div>
        <h1 class="text-lg font-bold">Keuzemenu Oefeningen</h1>
      </div>
    </div>
    <button id="hub-back-btn" type="button" data-hub-back="true" class="hidden px-4 py-2 min-h-[44px] bg-[#1B1918] text-white rounded">Terug naar keuzemenu</button>
  </header>

  <div id="hub-menu" class="grid grid-cols-1 sm:grid-cols-2 gap-3">
    <button type="button" data-hub-launch="oefening-1" class="p-4 min-h-[56px] bg-white rounded border text-left font-semibold">Oefening 1 — Europese Projectie</button>
    <button type="button" data-hub-launch="oefening-2" class="p-4 min-h-[56px] bg-white rounded border text-left font-semibold">Oefening 2 — ISO-Passingen</button>
  </div>

  <div id="ex1-app" class="ex1-scope hidden mt-4 bg-white p-4 rounded border" data-exercise-id="oefening-1">
    <h2 class="font-bold mb-2">Oefening 1</h2>
    <svg id="ex1-hub-svg" viewBox="0 0 400 180" class="w-full max-w-[400px] h-auto">
      <defs><linearGradient id="ex1-grad"><stop offset="0%" stop-color="#eee"/></linearGradient></defs>
      <rect x="10" y="10" width="380" height="160" fill="url(#ex1-grad)" stroke="#1B1918"/>
      <text x="30" y="60" font-size="14" fill="#1B1918">Vooraanzicht</text>
      <text x="220" y="60" font-size="14" fill="#1B1918">Linkerzijaanzicht</text>
    </svg>
  </div>

  <div id="ex2-app" class="ex2-scope hidden mt-4 bg-white p-4 rounded border" data-exercise-id="oefening-2">
    <h2 class="font-bold mb-2">Oefening 2</h2>
    <svg id="ex2-hub-svg" viewBox="0 0 400 180" class="w-full max-w-[400px] h-auto">
      <defs><linearGradient id="ex2-grad"><stop offset="0%" stop-color="#eee"/></linearGradient></defs>
      <rect x="10" y="10" width="380" height="160" fill="url(#ex2-grad)" stroke="#1B1918"/>
      <text x="30" y="60" font-size="14" fill="#1B1918">Ø30 H7/g6</text>
      <text x="220" y="60" font-size="14" fill="#1B1918">Ra 1,6</text>
    </svg>
  </div>

  <footer data-embed-hide="true" class="mt-4 text-xs text-center text-gray-600">MBO College Westpoort</footer>
</div>
<script>
(function () {{
  var menu = document.getElementById('hub-menu');
  var backBtn = document.getElementById('hub-back-btn');
  var exs = {{ 'oefening-1': document.getElementById('ex1-app'), 'oefening-2': document.getElementById('ex2-app') }};
  document.querySelectorAll('[data-hub-launch]').forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      var id = btn.getAttribute('data-hub-launch');
      menu.classList.add('hidden');
      backBtn.classList.remove('hidden');
      Object.keys(exs).forEach(function (k) {{ exs[k].classList.toggle('hidden', k !== id); }});
    }});
  }});
  backBtn.addEventListener('click', function () {{
    menu.classList.remove('hidden');
    backBtn.classList.add('hidden');
    Object.keys(exs).forEach(function (k) {{ exs[k].classList.add('hidden'); }});
  }});
}})();
</script>
</body>
</html>
""",
        encoding="utf-8",
    )

    # --- Negative 1: SVG Overlap (3 distinct overlap types) ---
    (root_dir / "neg_svg_overlap.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><title>Neg SVG Overlap</title></head>
<body>
<svg id="broken-svg" viewBox="0 0 500 300" width="500" height="300">
  <!-- (a) Sibling <text> collision -->
  <text id="clash-a" x="40" y="50" font-size="16" fill="#1B1918">Maatvoering Ø30 H7</text>
  <text id="clash-b" x="55" y="52" font-size="16" fill="#ED1A3B">Botsende tekst B</text>
  <!-- (b) Sibling multiline <tspan> collision -->
  <text id="clash-tspan" x="40" y="130" font-size="16" fill="#1B1918">
    <tspan id="ts-a" x="40" dy="0">Bovenste regel</tspan>
    <tspan id="ts-b" x="40" dy="3">Overlappende regel</tspan>
  </text>
  <!-- (c) Translated <g> <text> collision -->
  <g transform="translate(260, 200)">
    <text id="grp-a" x="0" y="0" font-size="16" fill="#1B1918">Groep Een</text>
  </g>
  <g transform="translate(270, 202)">
    <text id="grp-b" x="0" y="0" font-size="16" fill="#ED1A3B">Groep Twee</text>
  </g>
</svg>
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 2: JS Errors ---
    (root_dir / "neg_js_errors.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><title>Neg JS Errors</title></head>
<body>
<p>Broken JS fixture</p>
<script>
  console.error("Synthetische console fout");
  nonExistentFunctionCall();
</script>
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 3: Broken External & Local Images ---
    (root_dir / "neg_broken_external_image.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><title>Neg External Img</title></head>
<body>
<img data-role="school-logo" src="https://example.invalid/ext.png" alt="Extern logo">
<img src="/missing-local.png" alt="Lokaal ontbrekend">
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 4: Missing Embed Hide ---
    (root_dir / "neg_embed_missing_hide.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><title>Neg Embed Missing Hide</title></head>
<body>
<main>Oefening zonder embed-detectie</main>
<footer data-embed-hide="true" style="height:40px;background:#eee;">Zichtbare footer ondanks embed</footer>
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 5: Locked Standalone Link Leak ---
    (root_dir / "neg_locked_link_leak.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><title>Neg Locked Leak</title></head>
<body>
<div data-exercise-id="oefening-1" data-locked-standalone="true">
  <a href="index.html">Menu</a>
  <a href="oefening-2-maatvoering-passingen.html">Volgende</a>
</div>
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 6: Tiny Touch Targets (HTML + SVG) ---
    (root_dir / "neg_tiny_touch_target.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Neg Tiny Touch</title></head>
<body>
<button id="tiny-html-btn" type="button" style="width:24px;height:24px;padding:0;font-size:10px;">X</button>
<svg width="200" height="200" viewBox="0 0 200 200">
  <g id="tiny-svg-spot" data-interactive="true" role="button" tabindex="0" aria-label="Te klein vlak">
    <rect x="20" y="20" width="18" height="18" fill="#ED1A3B"/>
  </g>
</svg>
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 7: Horizontal Overflow ---
    (root_dir / "neg_horizontal_overflow.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Neg Overflow</title></head>
<body style="margin:0;">
<div id="wide-box" style="width:1100px;height:80px;background:#ED1A3B;color:#fff;">Te breed voor iPad 768px</div>
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 8: Duplicate IDs (HTML + SVG <defs>) ---
    (root_dir / "neg_duplicate_ids.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><title>Neg Dup IDs</title></head>
<body>
<div id="ex1-panel">Paneel 1</div>
<div id="ex1-panel">Paneel 2</div>
<svg width="100" height="100">
  <defs>
    <linearGradient id="grad-steel"></linearGradient>
    <linearGradient id="grad-steel"></linearGradient>
  </defs>
</svg>
</body></html>
""",
        encoding="utf-8",
    )

    # --- Negative 9: Cross-Origin Top Crash (no try/catch) ---
    (root_dir / "neg_cross_origin_top_crash.html").write_text(
        """<!DOCTYPE html>
<html lang="nl"><head><meta charset="UTF-8"><title>Neg SOP Crash</title></head>
<body>
<p>Unsafe window.top.location read</p>
<script>
  var unsafeHref = window.top.location.href;
  console.log(unsafeHref);
</script>
</body></html>
""",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# 4. Part B: Ephemeral Miniature 7-File Contract Fixture Suite (for --full-tiers)
# ---------------------------------------------------------------------------

def _ex_markup_and_script(n: int, logo: str, *, standalone: bool) -> tuple[str, str]:
    """Return (html_markup, js_iife) for miniature contract-compliant Exercise N (1..6)."""
    p = f"ex{n}"
    locked = ' data-locked-standalone="true"' if standalone else ""
    hidden_cls = "" if standalone else " hidden"

    meta = {
        1: ("Europese Projectie, Lijnsoorten & Onderhoek", "B1-K1-W1 · B1-K1-W2", "Basis"),
        2: ("Maatvoering, Oppervlakteruwheid & ISO-Passingen", "B1-K1-W2 · P1-K1-W1 · P3-K1-W2", "Basis+"),
        3: ("Elektrotechnische Installatietekening & Eendraadsschema", "B1-K1-W2 · P4-K1-W2 · P4-K1-W3", "Gevorderd"),
        4: ("BIM-Coördinatie: W-Installatie, Afschot & Sparingstekening", "B1-K1-W1 · P2-K1-W1 · P2-K1-W2 · P5-K1-W1 · P5-K1-W3", "Gevorderd"),
        5: ("Samenstellingstekening, Positienummers & Stuklijst (BOM)", "B1-K1-W3 · P1-K1-W2 · P3-K1-W2", "Gevorderd+"),
        6: ("Praktijkexamen: Eindcontrole, Revisiebeheer & Vrijgave", "B1-K1-W4 · Crebo 23123", "Praktijkexamen"),
    }[n]

    header_html = ""
    if standalone:
        header_html = f"""
  <header class="no-print bg-white border-b-4 border-[#ED1A3B] rounded-lg p-3 mb-4 flex flex-wrap items-center justify-between gap-3">
    <div class="flex items-center gap-3">
      <img data-role="school-logo" src="{logo}" alt="{LOGO_EXACT_ALT}" class="h-12 aspect-[2/1] rounded ring-1 ring-black/10">
      <div>
        <div class="text-xs font-semibold text-[#ED1A3B]">MBO College Westpoort — ROC van Amsterdam</div>
        <h1 class="text-base sm:text-lg font-bold text-[#1B1918]">{meta[0]}</h1>
        <div class="text-xs text-gray-600">{meta[1]} · <span class="font-semibold">{meta[2]}</span></div>
      </div>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <span class="px-3 py-2 bg-[#F4F5F7] rounded text-sm">Fouten: <strong data-role="error-count">0</strong></span>
      <button type="button" data-role="mute-btn" aria-pressed="false" class="px-3 py-2 min-h-[44px] rounded bg-[#1B1918] text-white text-sm">Geluid aan</button>
      <button type="button" data-role="reset-btn" class="px-3 py-2 min-h-[44px] rounded bg-[#ED1A3B] text-white text-sm">Opnieuw</button>
    </div>
  </header>"""
    else:
        header_html = f"""
  <div class="no-print bg-white border-l-4 border-[#ED1A3B] rounded-lg p-3 mb-3 flex flex-wrap items-center justify-between gap-2">
    <div>
      <h2 class="text-base font-bold text-[#1B1918]">{meta[0]}</h2>
      <div class="text-xs text-gray-600">{meta[1]} · {meta[2]}</div>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <span class="px-3 py-2 bg-[#F4F5F7] rounded text-sm">Fouten: <strong data-role="error-count">0</strong></span>
      <button type="button" data-role="mute-btn" aria-pressed="false" class="px-3 py-2 min-h-[44px] rounded bg-[#1B1918] text-white text-sm">Geluid aan</button>
      <button type="button" data-role="reset-btn" class="px-3 py-2 min-h-[44px] rounded bg-[#ED1A3B] text-white text-sm">Opnieuw</button>
    </div>
  </div>"""

    footer_html = (
        '<footer data-embed-hide="true" class="mt-4 p-3 text-xs text-center text-gray-600">'
        "MBO College Westpoort — ROC van Amsterdam · KD Technisch Tekenen 2015 (Crebonr. 23123)"
        "</footer>"
        if standalone
        else ""
    )

    if n == 1:
        body = f"""
  <ul data-role="checklist" class="grid grid-cols-1 sm:grid-cols-3 gap-2 mb-3 text-sm">
    <li data-checklist-item="onderhoek" data-done="false" class="p-2 bg-white rounded border">1. Onderhoek (ISO 7200 / ISO 5455)</li>
    <li data-checklist-item="projectie" data-done="false" class="p-2 bg-white rounded border">2. Europese projectie (NEN-ISO 5456-2)</li>
    <li data-checklist-item="lijnsoorten" data-done="false" class="p-2 bg-white rounded border">3. Lijnsoorten (ISO 128-24 / 128-2)</li>
  </ul>
  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="p-3 mb-3 rounded bg-white border text-sm">
    Werkorder Montagebeugel S235JR (ISO 2768-mK): vul onderhoek in, plaats aanzichten (Vooraanzicht, Bovenaanzicht, Linkerzijaanzicht) en ken zichtbare ribbe (01.2), onzichtbare ribbe (02.1) en hartlijn (04.1) toe.
  </div>
  <div class="grid grid-cols-1 gap-3 bg-white p-4 rounded-lg border">
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
      <label class="text-sm">Schaal (ISO 5455)
        <select id="{p}-scale" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies schaal --</option>
          <option value="1:2">1:2 (ISO 5455)</option>
          <option value="1:3">1:3 (niet aanbevolen)</option>
        </select>
      </label>
      <label class="text-sm">Materiaal
        <select id="{p}-mat" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies materiaal --</option>
          <option value="S235JR">S235JR</option>
          <option value="Hout">Hout</option>
        </select>
      </label>
      <label class="text-sm">Algemene tolerantie
        <select id="{p}-tol" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies tolerantie --</option>
          <option value="ISO 2768-mK">ISO 2768-mK</option>
          <option value="ISO 2768-v">ISO 2768-v</option>
        </select>
      </label>
      <label class="text-sm">Projectiesymbool (NEN-ISO 5456-2)
        <select id="{p}-proj" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies projectie --</option>
          <option value="europees">Europese projectie (eerste kwadrant)</option>
          <option value="amerikaans">Amerikaanse projectie (derde kwadrant)</option>
        </select>
      </label>
    </div>
    <div class="flex flex-wrap gap-2">
      <button type="button" id="{p}-chip-voor" data-chip="voor" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Vooraanzicht</button>
      <button type="button" id="{p}-chip-boven" data-chip="boven" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Bovenaanzicht</button>
      <button type="button" id="{p}-chip-links" data-chip="links" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Linkerzijaanzicht</button>
      <button type="button" id="{p}-chip-041" data-chip="hartlijn" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Hartlijn (04.1)</button>
      <button type="button" id="{p}-check-btn" class="px-4 py-2 rounded bg-[#ED1A3B] text-white text-sm">Controleer</button>
    </div>
    <svg id="{p}-svg" viewBox="0 0 640 280" class="w-full h-auto border rounded bg-white">
      <rect x="10" y="10" width="620" height="260" fill="none" stroke="#1B1918" stroke-width="2"/>
      <rect x="440" y="210" width="180" height="50" fill="#F4F5F7" stroke="#1B1918"/>
      <text x="24" y="34" font-size="13" fill="#1B1918">A3 Tekenblad — Montagebeugel S235JR</text>
      <text x="450" y="238" font-size="12" fill="#1B1918">Onderhoek ISO 7200</text>
      <polygon points="480,55 540,35 595,55 535,75" fill="#e5e7eb" stroke="#1B1918"/>
      <polygon points="480,55 535,75 535,125 480,105" fill="#d1d5db" stroke="#1B1918"/>
      <polygon points="535,75 595,55 595,105 535,125" fill="#9ca3af" stroke="#1B1918"/>
      <circle cx="538" cy="56" r="10" fill="#ffffff" stroke="#1B1918"/>
      <g id="{p}-slot-voor" data-interactive="true" role="button" tabindex="0" aria-label="Positie Vooraanzicht">
        <rect x="40" y="55" width="130" height="75" fill="#F4F5F7" stroke="#1B1918" stroke-dasharray="4 3"/>
        <text id="{p}-lbl-voor" x="52" y="96" font-size="12" fill="#1B1918">Slot 1</text>
      </g>
      <g id="{p}-slot-boven" data-interactive="true" role="button" tabindex="0" aria-label="Positie Bovenaanzicht onder">
        <rect x="40" y="155" width="130" height="75" fill="#F4F5F7" stroke="#1B1918" stroke-dasharray="4 3"/>
        <text id="{p}-lbl-boven" x="52" y="196" font-size="12" fill="#1B1918">Slot 2</text>
      </g>
      <g id="{p}-slot-links" data-interactive="true" role="button" tabindex="0" aria-label="Positie Linkerzijaanzicht rechts">
        <rect x="210" y="55" width="130" height="75" fill="#F4F5F7" stroke="#1B1918" stroke-dasharray="4 3"/>
        <text id="{p}-lbl-links" x="222" y="96" font-size="12" fill="#1B1918">Slot 3</text>
      </g>
      <g id="{p}-line-hart" data-interactive="true" role="button" tabindex="0" aria-label="Hartlijn zijaanzicht boring">
        <line x1="395" y1="55" x2="395" y2="175" stroke="#1B1918" stroke-width="2" stroke-dasharray="10 4 2 4"/>
        <line x1="395" y1="55" x2="395" y2="175" stroke="transparent" stroke-width="56"/>
      </g>
      <line x1="210" y1="155" x2="340" y2="155" stroke="#1B1918" stroke-width="2"/>
      <line x1="210" y1="175" x2="340" y2="175" stroke="#1B1918" stroke-width="1" stroke-dasharray="5 3"/>
    </svg>
  </div>
  <div data-role="completion-panel" class="hidden mt-3 p-4 rounded-lg bg-emerald-50 border border-emerald-400 font-semibold">
    Oefening 1 voltooid! Alle normen (NEN-ISO 5456-2, ISO 7200, ISO 128-24) correct toegepast.
  </div>"""
        script = f"""
(function (root) {{
  var errEl = root.querySelector('[data-role="error-count"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var compEl = root.querySelector('[data-role="completion-panel"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var scaleSel = root.querySelector('#{p}-scale');
  var matSel = root.querySelector('#{p}-mat');
  var tolSel = root.querySelector('#{p}-tol');
  var projSel = root.querySelector('#{p}-proj');
  var state = {{ errors: 0, muted: false, chip: null, d1: false, d2: false, d3: false, placed: {{}} }};

  function fb(tone, txt) {{ fbEl.setAttribute('data-tone', tone); fbEl.textContent = txt; }}
  function sync() {{
    errEl.textContent = String(state.errors);
    root.querySelector('[data-checklist-item="onderhoek"]').setAttribute('data-done', state.d1 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="projectie"]').setAttribute('data-done', state.d2 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="lijnsoorten"]').setAttribute('data-done', state.d3 ? 'true' : 'false');
    var all = state.d1 && state.d2 && state.d3;
    compEl.classList.toggle('hidden', !all);
    root.dispatchEvent(new CustomEvent('exercise-progress', {{ bubbles: true, detail: {{ id: 'oefening-1', done: all }} }}));
  }}
  root.querySelectorAll('[data-chip]').forEach(function (b) {{
    b.addEventListener('click', function () {{
      state.chip = b.getAttribute('data-chip');
      root.querySelectorAll('[data-chip]').forEach(function (x) {{ x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); }});
      fb('info', 'Geselecteerd: ' + b.textContent.trim());
    }});
  }});
  function bindSlot(sel, expect, lblId, labelDone) {{
    var el = root.querySelector(sel);
    function act() {{
      if (state.chip === expect) {{
        state.placed[expect] = true;
        el.setAttribute('data-placed', 'true');
        if (lblId) root.querySelector(lblId).textContent = labelDone;
        if (expect === 'hartlijn') {{ state.d3 = true; fb('success', 'Hartlijn (ISO 128-24 04.1) correct geplaatst.'); }}
        else {{
          if (state.placed.voor && state.placed.boven && state.placed.links) state.d2 = true;
          fb('success', 'Correct volgens Europese projectie (NEN-ISO 5456-2).');
        }}
        sync();
      }} else if (state.chip) {{
        state.errors += 1;
        fb('error', 'Onjuiste positie volgens NEN-ISO 5456-2 Europese projectie (bovenaanzicht onder, linkerzijaanzicht rechts) of ISO 128-24.');
        sync();
      }} else {{
        fb('info', 'Kies eerst een aanzicht of lijnsoort knop.');
      }}
    }}
    el.addEventListener('click', act);
    el.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); act(); }} }});
  }}
  bindSlot('#{p}-slot-voor', 'voor', '#{p}-lbl-voor', 'Vooraanzicht');
  bindSlot('#{p}-slot-boven', 'boven', '#{p}-lbl-boven', 'Bovenaanzicht');
  bindSlot('#{p}-slot-links', 'links', '#{p}-lbl-links', 'Linkerzijaanzicht');
  bindSlot('#{p}-line-hart', 'hartlijn', null, '');

  root.querySelector('#{p}-check-btn').addEventListener('click', function () {{
    if (scaleSel.value === '1:3') {{
      state.errors += 1; fb('error', 'Schaal 1:3 is geen aanbevolen schaal volgens ISO 5455 (gebruik 1:1, 1:2 of 1:5).'); sync(); return;
    }}
    if (projSel.value === 'amerikaans') {{
      state.errors += 1; fb('error', 'Amerikaanse (derde-kwadrant) projectie is onjuist: gebruik Europese projectie (eerste kwadrant, NEN-ISO 5456-2).'); sync(); return;
    }}
    if (scaleSel.value === '1:2' && matSel.value === 'S235JR' && tolSel.value === 'ISO 2768-mK' && projSel.value === 'europees') {{
      state.d1 = true; fb('success', 'Onderhoek volgens NEN-EN-ISO 7200, ISO 5455 en NEN-ISO 5456-2 correct ingevuld!'); sync(); return;
    }}
    state.errors += 1; fb('error', 'Onderhoek is onvolledig of onjuist volgens ISO 7200 / ISO 5455 / ISO 2768-mK.'); sync();
  }});
  muteBtn.addEventListener('click', function () {{
    state.muted = !state.muted;
    muteBtn.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
    muteBtn.textContent = state.muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    state.errors = 0; state.chip = null; state.d1 = false; state.d2 = false; state.d3 = false; state.placed = {{}};
    [scaleSel, matSel, tolSel, projSel].forEach(function (s) {{ s.value = ''; }});
    root.querySelectorAll('[data-placed]').forEach(function (x) {{ x.removeAttribute('data-placed'); }});
    root.querySelector('#{p}-lbl-voor').textContent = 'Slot 1';
    root.querySelector('#{p}-lbl-boven').textContent = 'Slot 2';
    root.querySelector('#{p}-lbl-links').textContent = 'Slot 3';
    fb('neutral', 'Werkorder Montagebeugel S235JR (ISO 2768-mK): vul onderhoek in, plaats aanzichten en lijnsoorten.');
    sync();
  }}
  root.querySelector('[data-role="reset-btn"]').addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: (state.d1?1:0)+(state.d2?1:0)+(state.d3?1:0), total: 3 }}; }} }};
}})(document.getElementById('{p}-app'));
"""

    elif n == 2:
        body = f"""
  <ul data-role="checklist" class="grid grid-cols-1 sm:grid-cols-3 gap-2 mb-3 text-sm">
    <li data-checklist-item="maatvoering" data-done="false" class="p-2 bg-white rounded border">1. Maatvoering & Ra 1,6 (NEN-ISO 129-1 / ISO 21920)</li>
    <li data-checklist-item="berekening" data-done="false" class="p-2 bg-white rounded border">2. ISO 286-2 Ø30 grensmaten berekenen</li>
    <li data-checklist-item="toewijzing" data-done="false" class="p-2 bg-white rounded border">3. Passingen toewijzen (glijlager & perspassing)</li>
  </ul>
  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="p-3 mb-3 rounded bg-white border text-sm">
    Lagerhuis met aandrijfas (ISO 2768-mK): verwijder overbemating, plaats Ø, R, M10 en Ra 1,6 en bereken Ø30 H7/g6 en H7/p6.
  </div>
  <div class="bg-white p-4 rounded-lg border space-y-3">
    <div class="text-xs bg-[#F4F5F7] p-2 rounded">
      <strong>ISO 286-2 tabel (> 18 t/m 30 mm):</strong> Ø30 H7 = +21 / 0 μm (30,000–30,021 mm) · g6 = -7 / -20 μm (29,980–29,993 mm) · p6 = +35 / +22 μm (30,022–30,035 mm).
    </div>
    <svg id="{p}-svg" viewBox="0 0 600 220" class="w-full h-auto border rounded bg-white">
      <rect x="20" y="20" width="560" height="180" fill="none" stroke="#1B1918" stroke-width="2"/>
      <rect x="80" y="65" width="180" height="90" fill="#e5e7eb" stroke="#1B1918" stroke-width="2"/>
      <rect x="260" y="90" width="220" height="40" fill="#d1d5db" stroke="#1B1918" stroke-width="2"/>
      <line x1="60" y1="110" x2="500" y2="110" stroke="#ED1A3B" stroke-dasharray="10 4 2 4"/>
      <circle cx="170" cy="110" r="24" fill="#fff" stroke="#1B1918"/>
      <line x1="80" y1="45" x2="260" y2="45" stroke="#1B1918"/>
      <line x1="260" y1="45" x2="480" y2="45" stroke="#1B1918"/>
      <text x="120" y="40" font-size="12" fill="#1B1918">Lagerhuis Ø30 H7</text>
      <text x="300" y="40" font-size="12" fill="#1B1918">Aandrijfas R3 / M10</text>
      <g id="{p}-spot-over" data-interactive="true" role="button" tabindex="0" aria-label="Overbemating gesloten maatketen verwijderen">
        <rect x="90" y="158" width="170" height="46" fill="#fef2f2" stroke="#ED1A3B"/>
        <text x="102" y="185" font-size="12" fill="#1B1918">Overbemating (40)</text>
      </g>
      <g id="{p}-spot-ra" data-interactive="true" role="button" tabindex="0" aria-label="Oppervlakteruwheid Ra 1,6 op pasvlak">
        <rect x="310" y="158" width="160" height="46" fill="#f0fdf4" stroke="#1B1918"/>
        <text x="326" y="185" font-size="12" fill="#1B1918">Pasvlak Ra 1,6</text>
      </g>
    </svg>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
      <label>H7/g6 S_min (mm)<input id="{p}-g6-min" type="text" inputmode="decimal" class="w-full border rounded px-2 py-2 mt-1" placeholder="0,007"></label>
      <label>H7/g6 S_max (mm)<input id="{p}-g6-max" type="text" inputmode="decimal" class="w-full border rounded px-2 py-2 mt-1" placeholder="0,041"></label>
      <label>H7/p6 O_min (mm)<input id="{p}-p6-min" type="text" inputmode="decimal" class="w-full border rounded px-2 py-2 mt-1" placeholder="0,001"></label>
      <label>H7/p6 O_max (mm)<input id="{p}-p6-max" type="text" inputmode="decimal" class="w-full border rounded px-2 py-2 mt-1" placeholder="0,035"></label>
      <label>Draaiend glijlager
        <select id="{p}-fit-glij" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies passing --</option>
          <option value="H7/g6">Ø30 H7/g6 (Spelingpassing)</option>
          <option value="H7/p6">Ø30 H7/p6 (Perspassing)</option>
        </select>
      </label>
      <label>Vaste perspassing
        <select id="{p}-fit-pers" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies passing --</option>
          <option value="H7/p6">Ø30 H7/p6 (Perspassing)</option>
          <option value="H7/g6">Ø30 H7/g6 (Spelingpassing)</option>
        </select>
      </label>
    </div>
    <button type="button" id="{p}-check-btn" class="px-4 py-2 rounded bg-[#ED1A3B] text-white text-sm">Controleer berekening</button>
  </div>
  <div data-role="completion-panel" class="hidden mt-3 p-4 rounded-lg bg-emerald-50 border border-emerald-400 font-semibold">
    Oefening 2 voltooid! NEN-ISO 129-1, ISO 21920 en NEN-EN-ISO 286-2 correct toegepast.
  </div>"""
        script = f"""
(function (root) {{
  var errEl = root.querySelector('[data-role="error-count"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var compEl = root.querySelector('[data-role="completion-panel"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var gMin = root.querySelector('#{p}-g6-min');
  var gMax = root.querySelector('#{p}-g6-max');
  var pMin = root.querySelector('#{p}-p6-min');
  var pMax = root.querySelector('#{p}-p6-max');
  var fitGlij = root.querySelector('#{p}-fit-glij');
  var fitPers = root.querySelector('#{p}-fit-pers');
  var state = {{ errors: 0, muted: false, over: false, ra: false, d1: false, d2: false, d3: false }};

  function fb(tone, txt) {{ fbEl.setAttribute('data-tone', tone); fbEl.textContent = txt; }}
  function parseNL(str) {{
    var s = (str || '').trim();
    if (!/^-?\\d+(?:[.,]\\d+)?$/.test(s)) return NaN;
    return parseFloat(s.replace(',', '.'));
  }}
  function sync() {{
    errEl.textContent = String(state.errors);
    root.querySelector('[data-checklist-item="maatvoering"]').setAttribute('data-done', state.d1 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="berekening"]').setAttribute('data-done', state.d2 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="toewijzing"]').setAttribute('data-done', state.d3 ? 'true' : 'false');
    compEl.classList.toggle('hidden', !(state.d1 && state.d2 && state.d3));
  }}
  function bindSpot(sel, key, msg) {{
    var el = root.querySelector(sel);
    function act() {{
      state[key] = true; el.setAttribute('data-solved', 'true');
      if (state.over && state.ra) state.d1 = true;
      fb('success', msg); sync();
    }}
    el.addEventListener('click', act);
    el.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); act(); }} }});
  }}
  bindSpot('#{p}-spot-over', 'over', 'Overbemating verwijderd volgens NEN-ISO 129-1 (geen gesloten maatketen).');
  bindSpot('#{p}-spot-ra', 'ra', 'Ra 1,6 verspanend symbool (ISO 21920) op pasvlak geplaatst.');

  root.querySelector('#{p}-check-btn').addEventListener('click', function () {{
    if (fitGlij.value === 'H7/p6' || fitPers.value === 'H7/g6') {{
      state.errors += 1;
      fb('error', 'Onjuiste passingstoewijzing volgens ISO 286: een draaiend glijlager vereist een spelingpassing (H7/g6) en een vaste perspassing vereist H7/p6.');
      sync(); return;
    }}
    var v1 = parseNL(gMin.value), v2 = parseNL(gMax.value), v3 = parseNL(pMin.value), v4 = parseNL(pMax.value);
    if (isNaN(v1) || isNaN(v2) || isNaN(v3) || isNaN(v4)) {{
      state.errors += 1;
      fb('error', 'Ongeldige getalsinvoer voor ISO 286-2 speling/overmaat. Gebruik cijfers met komma of punt.');
      sync(); return;
    }}
    if (Math.abs(v1 - 0.009) < 1e-4 || Math.abs(v2 - 0.050) < 1e-4 || Math.abs(v4 - 0.042) < 1e-4) {{
      state.errors += 1;
      fb('error', 'Let op de ISO 286-2 grenswaarde: Ø30 valt in bereik > 18 t/m 30 mm (niet > 30-50 mm)!');
      sync(); return;
    }}
    var okG = Math.abs(v1 - 0.007) < 1e-4 && Math.abs(v2 - 0.041) < 1e-4;
    var okP = (Math.abs(Math.abs(v3) - 0.001) < 1e-4) && (Math.abs(Math.abs(v4) - 0.035) < 1e-4);
    if (okG && okP) {{
      state.d2 = true;
      if (fitGlij.value === 'H7/g6' && fitPers.value === 'H7/p6') state.d3 = true;
      fb('success', 'Correct volgens NEN-EN-ISO 286-2 (>18-30 mm): spelingpassing H7/g6 (+0,007/+0,041 mm) en perspassing H7/p6 (0,001/0,035 mm).');
      sync(); return;
    }}
    state.errors += 1;
    fb('error', 'Grensmaten kloppen niet met ISO 286-2 voor Ø30 (> 18 t/m 30 mm): controleer speling en overmaat.');
    sync();
  }});
  muteBtn.addEventListener('click', function () {{
    state.muted = !state.muted;
    muteBtn.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
    muteBtn.textContent = state.muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    state.errors = 0; state.over = false; state.ra = false; state.d1 = false; state.d2 = false; state.d3 = false;
    [gMin, gMax, pMin, pMax].forEach(function (i) {{ i.value = ''; }});
    [fitGlij, fitPers].forEach(function (s) {{ s.value = ''; }});
    root.querySelectorAll('[data-solved]').forEach(function (x) {{ x.removeAttribute('data-solved'); }});
    fb('neutral', 'Lagerhuis met aandrijfas (ISO 2768-mK): verwijder overbemating en bereken Ø30 H7/g6 en H7/p6.');
    sync();
  }}
  root.querySelector('[data-role="reset-btn"]').addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: (state.d1?1:0)+(state.d2?1:0)+(state.d3?1:0), total: 3 }}; }} }};
}})(document.getElementById('{p}-app'));
"""

    elif n == 3:
        body = f"""
  <ul data-role="checklist" class="grid grid-cols-1 sm:grid-cols-2 gap-2 mb-3 text-sm">
    <li data-checklist-item="symbolen" data-done="false" class="p-2 bg-white rounded border">1. IEC 60617 / NEN 5152 symbolen plaatsen</li>
    <li data-checklist-item="bedrading" data-done="false" class="p-2 bg-white rounded border">2. IEC 60445 kleuren, doorsnede & eindgroep (NEN 1010)</li>
  </ul>
  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="p-3 mb-3 rounded bg-white border text-sm">
    Technische werkplaats groepenkast & eendraadsschema (NEN 1010): plaats de 7 IEC 60617 symbolen (hoofdschakelaar, aardlekschakelaar 30 mA, automaat B16, enkelpolige schakelaar, geaarde WCD, lichtpunt, noodstop) en stel draadkleuren in (bruin, blauw, groen-geel, zwart; 2,5 mm² / 1,5 mm²).
  </div>
  <div class="bg-white p-4 rounded-lg border space-y-3">
    <div class="flex flex-wrap gap-2">
      <button type="button" data-sym="hoofd" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Hoofdschakelaar</button>
      <button type="button" data-sym="als" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Aardlekschakelaar 30 mA</button>
      <button type="button" data-sym="b16" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Automaat B16</button>
      <button type="button" data-sym="schak" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Enkelpolige schakelaar</button>
      <button type="button" data-sym="wcd" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Geaarde WCD</button>
      <button type="button" data-sym="licht" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Lichtpunt</button>
      <button type="button" data-sym="nood" class="px-3 py-2 border rounded bg-[#F4F5F7] text-sm">Noodstop</button>
    </div>
    <svg id="{p}-svg" viewBox="0 0 640 220" class="w-full h-auto border rounded bg-white">
      <rect x="10" y="10" width="620" height="200" fill="none" stroke="#1B1918" stroke-width="2"/>
      <rect x="20" y="25" width="220" height="170" fill="#F4F5F7" stroke="#1B1918"/>
      <rect x="260" y="25" width="355" height="170" fill="#ffffff" stroke="#1B1918"/>
      <line x1="60" y1="60" x2="210" y2="60" stroke="#1B1918" stroke-width="2"/>
      <line x1="260" y1="110" x2="615" y2="110" stroke="#9ca3af" stroke-dasharray="4 4"/>
      <text x="30" y="45" font-size="12" fill="#1B1918">Groepenkast</text>
      <text x="275" y="45" font-size="12" fill="#1B1918">Werkplaats plattegrond</text>
      <g id="{p}-s-hoofd" data-interactive="true" role="button" tabindex="0" aria-label="Slot Hoofdschakelaar"><rect x="30" y="65" width="60" height="50" fill="#fff" stroke="#1B1918"/><text x="38" y="95" font-size="11" fill="#1B1918">H1</text></g>
      <g id="{p}-s-als" data-interactive="true" role="button" tabindex="0" aria-label="Slot Aardlekschakelaar 30 mA"><rect x="100" y="65" width="60" height="50" fill="#fff" stroke="#1B1918"/><text x="108" y="95" font-size="11" fill="#1B1918">ALS</text></g>
      <g id="{p}-s-b16" data-interactive="true" role="button" tabindex="0" aria-label="Slot Automaat B16"><rect x="170" y="65" width="60" height="50" fill="#fff" stroke="#1B1918"/><text x="178" y="95" font-size="11" fill="#1B1918">B16</text></g>
      <g id="{p}-s-schak" data-interactive="true" role="button" tabindex="0" aria-label="Slot Enkelpolige schakelaar"><rect x="275" y="130" width="70" height="50" fill="#fff" stroke="#1B1918"/><text x="285" y="160" font-size="11" fill="#1B1918">Schak</text></g>
      <g id="{p}-s-wcd" data-interactive="true" role="button" tabindex="0" aria-label="Slot Geaarde WCD"><rect x="355" y="130" width="70" height="50" fill="#fff" stroke="#1B1918"/><text x="368" y="160" font-size="11" fill="#1B1918">WCD</text></g>
      <g id="{p}-s-licht" data-interactive="true" role="button" tabindex="0" aria-label="Slot Lichtpunt"><rect x="435" y="130" width="75" height="50" fill="#fff" stroke="#1B1918"/><text x="445" y="160" font-size="11" fill="#1B1918">Licht</text></g>
      <g id="{p}-s-nood" data-interactive="true" role="button" tabindex="0" aria-label="Slot Noodstop"><rect x="520" y="130" width="80" height="50" fill="#fff" stroke="#ED1A3B"/><text x="530" y="160" font-size="11" fill="#ED1A3B">Nood</text></g>
    </svg>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
      <label>Schakelaar draad (NEN 1010)
        <select id="{p}-wire-l" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies ader --</option>
          <option value="L-bruin">L bruin (fase schakelen)</option>
          <option value="N-blauw">N blauw (nul schakelen)</option>
        </select>
      </label>
      <label>WCD doorsnede & PE (IEC 60445)
        <select id="{p}-wire-wcd" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies doorsnede --</option>
          <option value="2.5-PE">2,5 mm² (L bruin, N blauw, PE groen-geel)</option>
          <option value="1.5-noPE">1,5 mm² zonder PE</option>
        </select>
      </label>
      <label>Schakeldraad lichtpunt & eindgroep
        <select id="{p}-wire-t" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies schakeldraad --</option>
          <option value="T-1.5">T zwart 1,5 mm² (Eindgroep 1)</option>
          <option value="PE-blauw">Blauw 2,5 mm²</option>
        </select>
      </label>
    </div>
    <button type="button" id="{p}-check-btn" class="px-4 py-2 rounded bg-[#ED1A3B] text-white text-sm">Controleer schema</button>
  </div>
  <div data-role="completion-panel" class="hidden mt-3 p-4 rounded-lg bg-emerald-50 border border-emerald-400 font-semibold">
    Oefening 3 voltooid! NEN 1010, IEC 60617 en IEC 60445 correct toegepast.
  </div>"""
        script = f"""
(function (root) {{
  var errEl = root.querySelector('[data-role="error-count"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var compEl = root.querySelector('[data-role="completion-panel"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var wL = root.querySelector('#{p}-wire-l');
  var wWcd = root.querySelector('#{p}-wire-wcd');
  var wT = root.querySelector('#{p}-wire-t');
  var syms = ['hoofd', 'als', 'b16', 'schak', 'wcd', 'licht', 'nood'];
  var state = {{ errors: 0, muted: false, sel: null, placed: {{}}, d1: false, d2: false }};

  function fb(tone, txt) {{ fbEl.setAttribute('data-tone', tone); fbEl.textContent = txt; }}
  function sync() {{
    errEl.textContent = String(state.errors);
    root.querySelector('[data-checklist-item="symbolen"]').setAttribute('data-done', state.d1 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="bedrading"]').setAttribute('data-done', state.d2 ? 'true' : 'false');
    compEl.classList.toggle('hidden', !(state.d1 && state.d2));
  }}
  root.querySelectorAll('[data-sym]').forEach(function (b) {{
    b.addEventListener('click', function () {{
      state.sel = b.getAttribute('data-sym');
      root.querySelectorAll('[data-sym]').forEach(function (x) {{ x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); }});
      fb('info', 'Symbool gekozen: ' + b.textContent.trim());
    }});
  }});
  syms.forEach(function (k) {{
    var el = root.querySelector('#{p}-s-' + k);
    function act() {{
      if (state.sel === k) {{
        state.placed[k] = true; el.setAttribute('data-placed', 'true');
        if (syms.every(function (s) {{ return state.placed[s]; }})) state.d1 = true;
        fb('success', 'IEC 60617 symbool correct geplaatst op schema.');
        sync();
      }} else if (state.sel) {{
        state.errors += 1;
        fb('error', 'Onjuiste positie volgens NEN 1010 / IEC 60617: controleer de groepenkast en plattegrond.');
        sync();
      }} else {{
        fb('info', 'Selecteer eerst een IEC-symbool.');
      }}
    }}
    el.addEventListener('click', act);
    el.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); act(); }} }});
  }});
  root.querySelector('#{p}-check-btn').addEventListener('click', function () {{
    if (wL.value === 'N-blauw') {{
      state.errors += 1; fb('error', 'Gevaarlijk volgens NEN 1010: een schakelaar moet altijd de fase L (bruin) onderbreken, nooit de nul N (blauw)!'); sync(); return;
    }}
    if (wWcd.value === '1.5-noPE') {{
      state.errors += 1; fb('error', 'Onveilig volgens NEN 1010 / IEC 60445: een 16 A WCD vereist 2,5 mm² én beschermingsleiding PE (groen-geel)!'); sync(); return;
    }}
    if (wL.value === 'L-bruin' && wWcd.value === '2.5-PE' && wT.value === 'T-1.5') {{
      state.d2 = true; fb('success', 'Bedrading en aderkleuren volgens IEC 60445 en NEN 1010 correct ingesteld!'); sync(); return;
    }}
    state.errors += 1; fb('error', 'Controleer de NEN 1010 / IEC 60445 draadkleuren en doorsnedes (2,5 mm² / 1,5 mm²).'); sync();
  }});
  muteBtn.addEventListener('click', function () {{
    state.muted = !state.muted;
    muteBtn.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
    muteBtn.textContent = state.muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    state.errors = 0; state.sel = null; state.placed = {{}}; state.d1 = false; state.d2 = false;
    [wL, wWcd, wT].forEach(function (s) {{ s.value = ''; }});
    root.querySelectorAll('[data-placed]').forEach(function (x) {{ x.removeAttribute('data-placed'); }});
    fb('neutral', 'Technische werkplaats groepenkast & eendraadsschema (NEN 1010): plaats de 7 IEC 60617 symbolen.');
    sync();
  }}
  root.querySelector('[data-role="reset-btn"]').addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: (state.d1?1:0)+(state.d2?1:0), total: 2 }}; }} }};
}})(document.getElementById('{p}-app'));
"""

    elif n == 4:
        body = f"""
  <ul data-role="checklist" class="grid grid-cols-1 sm:grid-cols-3 gap-2 mb-3 text-sm">
    <li data-checklist-item="clashes" data-done="false" class="p-2 bg-white rounded border">1. BIM Clashes oplossen (NEN 1006 / ISSO 55 / BBL)</li>
    <li data-checklist-item="afschot" data-done="false" class="p-2 bg-white rounded border">2. Afschot (NEN 3215) & Sparingmaat</li>
    <li data-checklist-item="pid" data-done="false" class="p-2 bg-white rounded border">3. P&ID Appendages (ISO 10628)</li>
  </ul>
  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="p-3 mb-3 rounded bg-white border text-sm">
    BIM-coördinatie technische schacht & verlaagd plafond: voorkom legionella (&lt; 25 °C), boor nooit door een dragende betonbalk (BBL / Bouwbesluit), stel afschot (5–10 mm/m) en sparing (D_buis Ø110, d_isolatie 20 mm, s_montage 25 mm) in.
  </div>
  <div class="bg-white p-4 rounded-lg border space-y-3">
    <div class="flex flex-wrap gap-2">
      <button type="button" data-layer="bouw" aria-pressed="true" class="px-3 py-2 border rounded text-sm">Laag Bouw</button>
      <button type="button" data-layer="e" aria-pressed="true" class="px-3 py-2 border rounded text-sm">Laag E-installatie</button>
      <button type="button" data-layer="w" aria-pressed="true" class="px-3 py-2 border rounded text-sm">Laag W-installatie</button>
    </div>
    <svg id="{p}-svg" viewBox="0 0 640 230" class="w-full h-auto border rounded bg-white">
      <rect x="10" y="10" width="620" height="210" fill="none" stroke="#1B1918" stroke-width="2"/>
      <g id="{p}-layer-bouw"><rect x="20" y="30" width="600" height="24" fill="#d1d5db" stroke="#1B1918"/><text x="30" y="46" font-size="11" fill="#1B1918">Dragende betonbalk (Bouw)</text></g>
      <g id="{p}-layer-e"><rect x="20" y="80" width="260" height="18" fill="#fef08a" stroke="#1B1918"/><text x="30" y="93" font-size="11" fill="#1B1918">E-kabelgoot</text></g>
      <g id="{p}-layer-w">
        <line x1="20" y1="125" x2="610" y2="125" stroke="#ED1A3B" stroke-width="4"/>
        <line x1="20" y1="150" x2="610" y2="150" stroke="#2563eb" stroke-width="4"/>
        <rect x="310" y="75" width="160" height="26" fill="#e0f2fe" stroke="#1B1918"/>
        <text x="320" y="92" font-size="11" fill="#1B1918">Luchtkanaal</text>
      </g>
      <g id="{p}-pid-afsluiter" data-interactive="true" role="button" tabindex="0" aria-label="P&ID slot Afsluiter toevoer"><rect x="40" y="165" width="120" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="52" y="192" font-size="11" fill="#1B1918">Afsluiter</text></g>
      <g id="{p}-pid-klep" data-interactive="true" role="button" tabindex="0" aria-label="P&ID slot Terugslagklep"><rect x="210" y="165" width="140" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="222" y="192" font-size="11" fill="#1B1918">Terugslagklep</text></g>
      <g id="{p}-pid-ontlucht" data-interactive="true" role="button" tabindex="0" aria-label="P&ID slot Automatische ontluchter hoogste punt"><rect x="400" y="165" width="190" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="412" y="192" font-size="11" fill="#1B1918">Ontluchter hoog</text></g>
    </svg>
    <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
      <label>Clash 1: Koudwater vs warm/CV
        <select id="{p}-c1" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies oplossing --</option>
          <option value="onder">Koud onder warm verleggen en thermisch scheiden (&lt; 25 °C)</option>
          <option value="boven">Koud boven warm laten zitten</option>
        </select>
      </label>
      <label>Clash 2: Luchtkanaal vs E-kabelgoot
        <select id="{p}-c2" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies oplossing --</option>
          <option value="verlaag">Kabelgoot kruisingsvrij verlagen</option>
          <option value="negeer">Botsing laten zitten</option>
        </select>
      </label>
      <label>Clash 3: Dragende betonbalk
        <select id="{p}-c3" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies oplossing --</option>
          <option value="onderdoor">Onderdoor om de balk heen verleggen (niet boren)</option>
          <option value="boren">Kernboring door de betonbalk</option>
        </select>
      </label>
      <label>Afschot riolering (mm/m, NEN 3215)
        <input id="{p}-slope" type="text" inputmode="decimal" class="w-full border rounded px-2 py-2 mt-1" placeholder="7,5">
      </label>
      <label>Sparingmaat Ø (mm)
        <input id="{p}-sparing" type="text" inputmode="decimal" class="w-full border rounded px-2 py-2 mt-1" placeholder="200">
      </label>
      <div class="flex items-end">
        <button type="button" id="{p}-check-btn" class="w-full px-4 py-2 rounded bg-[#ED1A3B] text-white text-sm">Controleer BIM</button>
      </div>
    </div>
  </div>
  <div data-role="completion-panel" class="hidden mt-3 p-4 rounded-lg bg-emerald-50 border border-emerald-400 font-semibold">
    Oefening 4 voltooid! NEN 1006, ISSO 55, BBL, NEN 3215 en ISO 10628 correct toegepast.
  </div>"""
        script = f"""
(function (root) {{
  var errEl = root.querySelector('[data-role="error-count"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var compEl = root.querySelector('[data-role="completion-panel"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var c1 = root.querySelector('#{p}-c1'), c2 = root.querySelector('#{p}-c2'), c3 = root.querySelector('#{p}-c3');
  var slopeIn = root.querySelector('#{p}-slope'), sparIn = root.querySelector('#{p}-sparing');
  var state = {{ errors: 0, muted: false, pids: {{}}, d1: false, d2: false, d3: false }};

  function fb(tone, txt) {{ fbEl.setAttribute('data-tone', tone); fbEl.textContent = txt; }}
  function parseNL(s) {{ var t = (s || '').trim(); if (!/^-?\\d+(?:[.,]\\d+)?$/.test(t)) return NaN; return parseFloat(t.replace(',', '.')); }}
  function sync() {{
    errEl.textContent = String(state.errors);
    root.querySelector('[data-checklist-item="clashes"]').setAttribute('data-done', state.d1 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="afschot"]').setAttribute('data-done', state.d2 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="pid"]').setAttribute('data-done', state.d3 ? 'true' : 'false');
    compEl.classList.toggle('hidden', !(state.d1 && state.d2 && state.d3));
  }}
  root.querySelectorAll('[data-layer]').forEach(function (b) {{
    b.addEventListener('click', function () {{
      var lyr = b.getAttribute('data-layer');
      var on = b.getAttribute('aria-pressed') === 'true';
      b.setAttribute('aria-pressed', on ? 'false' : 'true');
      var g = root.querySelector('#{p}-layer-' + lyr);
      if (g) g.style.display = on ? 'none' : '';
    }});
  }});
  ['afsluiter', 'klep', 'ontlucht'].forEach(function (k) {{
    var el = root.querySelector('#{p}-pid-' + k);
    function act() {{
      state.pids[k] = true; el.setAttribute('data-solved', 'true');
      if (state.pids.afsluiter && state.pids.klep && state.pids.ontlucht) state.d3 = true;
      fb('success', 'ISO 10628-2 appendage geplaatst.'); sync();
    }}
    el.addEventListener('click', act);
    el.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); act(); }} }});
  }});
  root.querySelector('#{p}-check-btn').addEventListener('click', function () {{
    if (c1.value === 'boven') {{
      state.errors += 1; fb('error', 'Legionellarisico (NEN 1006 / ISSO 55): houd koud drinkwater onder 25 °C en leg koud onder warm.'); sync(); return;
    }}
    if (c3.value === 'boren') {{
      state.errors += 1; fb('error', 'Verboden volgens BBL / Bouwbesluit: boor nooit door een dragende betonbalk vanwege wapening en constructieve veiligheid.'); sync(); return;
    }}
    var sl = parseNL(slopeIn.value), sp = parseNL(sparIn.value);
    if (isNaN(sl) || isNaN(sp)) {{
      state.errors += 1; fb('error', 'Ongeldige waarde voor NEN 3215 afschot of sparingmaat.'); sync(); return;
    }}
    if (sl < 5) {{
      state.errors += 1; fb('error', 'Afschot te vlak (< 5 mm/m, NEN 3215): risico op bezinking en verstopping.'); sync(); return;
    }}
    if (sl > 20) {{
      state.errors += 1; fb('error', 'Afschot te steil (> 20 mm/m, NEN 3215): vooruitlopend water laat vaste stoffen achter en zuigt sifon leeg.'); sync(); return;
    }}
    if (Math.abs(sp - 155) < 0.5) {{
      state.errors += 1; fb('error', 'Vergeet de factor 2x rondom niet! Sparingmaat = 110 + 2x20 isolatie + 2x25 montageruimte = 200 mm.'); sync(); return;
    }}
    if (Math.abs(sp - 200) > 0.5) {{
      state.errors += 1; fb('error', 'Onjuiste sparingmaat: bereken D_buis + 2x d_isolatie + 2x s_montage = 200 mm.'); sync(); return;
    }}
    state.d2 = true;
    if (c1.value === 'onder' && c2.value === 'verlaag' && c3.value === 'onderdoor') state.d1 = true;
    fb('success', 'Correct volgens NEN 1006, NEN 3215 en BBL: clashes, afschot en sparingmaat zijn in orde!');
    sync();
  }});
  muteBtn.addEventListener('click', function () {{
    state.muted = !state.muted;
    muteBtn.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
    muteBtn.textContent = state.muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    state.errors = 0; state.pids = {{}}; state.d1 = false; state.d2 = false; state.d3 = false;
    [c1, c2, c3].forEach(function (s) {{ s.value = ''; }});
    slopeIn.value = ''; sparIn.value = '';
    root.querySelectorAll('[data-solved]').forEach(function (x) {{ x.removeAttribute('data-solved'); }});
    fb('neutral', 'BIM-coördinatie technische schacht & verlaagd plafond.'); sync();
  }}
  root.querySelector('[data-role="reset-btn"]').addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: (state.d1?1:0)+(state.d2?1:0)+(state.d3?1:0), total: 3 }}; }} }};
}})(document.getElementById('{p}-app'));
"""

    elif n == 5:
        body = f"""
  <ul data-role="checklist" class="grid grid-cols-1 sm:grid-cols-2 gap-2 mb-3 text-sm">
    <li data-checklist-item="ballonnen" data-done="false" class="p-2 bg-white rounded border">1. 6 Positienummers plaatsen (NEN-EN-ISO 6433)</li>
    <li data-checklist-item="stuklijst" data-done="false" class="p-2 bg-white rounded border">2. Stuklijst (BOM), bruto zaaglengte & materialen (ISO 7573)</li>
  </ul>
  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="p-3 mb-3 rounded bg-white border text-sm">
    Samenstellingstekening gelast transportframe met looprol (Machinerichtlijn 2006/42/EG): netto 600 mm + zaagtoeslag 10 mm = bruto zaaglengte. Gebruik S235JR (EN 10025), RVS 304 / 1.4301, bout M10×35 ISO 4017 - 8.8 en sluitring ISO 7089.
  </div>
  <div class="bg-white p-4 rounded-lg border space-y-3">
    <svg id="{p}-svg" viewBox="0 0 640 220" class="w-full h-auto border rounded bg-white">
      <rect x="10" y="10" width="620" height="200" fill="none" stroke="#1B1918" stroke-width="2"/>
      <rect x="40" y="45" width="560" height="28" fill="#d1d5db" stroke="#1B1918"/>
      <circle cx="320" cy="115" r="32" fill="#e5e7eb" stroke="#1B1918" stroke-width="2"/>
      <line x1="40" y1="115" x2="600" y2="115" stroke="#1B1918" stroke-dasharray="8 4 2 4"/>
      <text x="24" y="34" font-size="12" fill="#1B1918">Transportframe + looprol (ISO 6433)</text>
      <g id="{p}-pos-1" data-interactive="true" role="button" tabindex="0" aria-label="Pos. 1 Basisframe"><rect x="20" y="155" width="88" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="36" y="182" font-size="11" fill="#1B1918">Pos. 1</text></g>
      <g id="{p}-pos-2" data-interactive="true" role="button" tabindex="0" aria-label="Pos. 2 Lagerbok"><rect x="120" y="155" width="88" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="136" y="182" font-size="11" fill="#1B1918">Pos. 2</text></g>
      <g id="{p}-pos-3" data-interactive="true" role="button" tabindex="0" aria-label="Pos. 3 Loopas RVS"><rect x="220" y="155" width="88" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="236" y="182" font-size="11" fill="#1B1918">Pos. 3</text></g>
      <g id="{p}-pos-4" data-interactive="true" role="button" tabindex="0" aria-label="Pos. 4 Looprol"><rect x="320" y="155" width="88" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="336" y="182" font-size="11" fill="#1B1918">Pos. 4</text></g>
      <g id="{p}-pos-5" data-interactive="true" role="button" tabindex="0" aria-label="Pos. 5 Bout M10 ISO 4017"><rect x="420" y="155" width="88" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="436" y="182" font-size="11" fill="#1B1918">Pos. 5</text></g>
      <g id="{p}-pos-6" data-interactive="true" role="button" tabindex="0" aria-label="Pos. 6 Sluitring ISO 7089"><rect x="520" y="155" width="95" height="46" fill="#F4F5F7" stroke="#1B1918"/><text x="536" y="182" font-size="11" fill="#1B1918">Pos. 6</text></g>
    </svg>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
      <label>Bruto zaaglengte koker (mm, netto 600 + zaagtoeslag 10, aantal 2 stuks)
        <input id="{p}-bruto" type="text" inputmode="decimal" class="w-full border rounded px-2 py-2 mt-1" placeholder="610">
      </label>
      <label>Materiaal vochtige zone (as)
        <select id="{p}-mat" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies materiaal --</option>
          <option value="RVS304">RVS 304 / 1.4301</option>
          <option value="S235JR">S235JR (onbehandeld staal)</option>
        </select>
      </label>
      <label>Bevestigingsbout (ISO 4017)
        <select id="{p}-bolt" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies bout --</option>
          <option value="ISO4017">M10×35 ISO 4017 - 8.8</option>
          <option value="DIN933">DIN 933 4.6</option>
        </select>
      </label>
      <label>Sluitring (ISO 7089)
        <select id="{p}-ring" class="w-full border rounded px-2 py-2 mt-1">
          <option value="">-- Kies ring --</option>
          <option value="ISO7089">ISO 7089 - 10</option>
          <option value="geen">Geen ring</option>
        </select>
      </label>
    </div>
    <button type="button" id="{p}-check-btn" class="px-4 py-2 rounded bg-[#ED1A3B] text-white text-sm">Controleer stuklijst</button>
  </div>
  <div data-role="completion-panel" class="hidden mt-3 p-4 rounded-lg bg-emerald-50 border border-emerald-400 font-semibold">
    Oefening 5 voltooid! ISO 6433, ISO 7573, EN 10025, ISO 4017 en ISO 7089 correct toegepast.
  </div>"""
        script = f"""
(function (root) {{
  var errEl = root.querySelector('[data-role="error-count"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var compEl = root.querySelector('[data-role="completion-panel"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var brutoIn = root.querySelector('#{p}-bruto');
  var matSel = root.querySelector('#{p}-mat');
  var boltSel = root.querySelector('#{p}-bolt');
  var ringSel = root.querySelector('#{p}-ring');
  var state = {{ errors: 0, muted: false, pos: {{}}, d1: false, d2: false }};

  function fb(tone, txt) {{ fbEl.setAttribute('data-tone', tone); fbEl.textContent = txt; }}
  function parseNL(s) {{ var t = (s || '').trim(); if (!/^-?\\d+(?:[.,]\\d+)?$/.test(t)) return NaN; return parseFloat(t.replace(',', '.')); }}
  function sync() {{
    errEl.textContent = String(state.errors);
    root.querySelector('[data-checklist-item="ballonnen"]').setAttribute('data-done', state.d1 ? 'true' : 'false');
    root.querySelector('[data-checklist-item="stuklijst"]').setAttribute('data-done', state.d2 ? 'true' : 'false');
    compEl.classList.toggle('hidden', !(state.d1 && state.d2));
  }}
  [1,2,3,4,5,6].forEach(function (i) {{
    var el = root.querySelector('#{p}-pos-' + i);
    function act() {{
      state.pos[i] = true; el.setAttribute('data-solved', 'true');
      if ([1,2,3,4,5,6].every(function (k) {{ return state.pos[k]; }})) state.d1 = true;
      fb('success', 'Positienummer ' + i + ' (ISO 6433) geplaatst.'); sync();
    }}
    el.addEventListener('click', act);
    el.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); act(); }} }});
  }});
  root.querySelector('#{p}-check-btn').addEventListener('click', function () {{
    if (matSel.value === 'S235JR') {{
      state.errors += 1; fb('error', 'Corrosierisico: voor een vochtige omgeving is RVS 304 / 1.4301 vereist in plaats van onbehandeld S235JR.'); sync(); return;
    }}
    if (boltSel.value === 'DIN933' || ringSel.value === 'geen') {{
      state.errors += 1; fb('error', 'Onjuiste normdelen in stuklijst (ISO 7573): gebruik M10×35 ISO 4017 - 8.8 met sluitring ISO 7089.'); sync(); return;
    }}
    var bv = parseNL(brutoIn.value);
    if (isNaN(bv)) {{
      state.errors += 1; fb('error', 'Ongeldige getalsinvoer voor bruto zaaglengte (ISO 7573).'); sync(); return;
    }}
    if (Math.abs(bv - 600) < 0.5) {{
      state.errors += 1; fb('error', 'Dat is de netto maat! Bereken bruto = netto (600 mm) + zaagtoeslag (10 mm) = 610 mm om te kort zagen te voorkomen.'); sync(); return;
    }}
    if (Math.abs(bv - 610) > 0.5) {{
      state.errors += 1; fb('error', 'Onjuiste bruto zaaglengte: bruto = netto + zaagtoeslag = 610 mm.'); sync(); return;
    }}
    if (matSel.value === 'RVS304' && boltSel.value === 'ISO4017' && ringSel.value === 'ISO7089') {{
      state.d2 = true; fb('success', 'Stuklijst (ISO 7573) inclusief bruto zaaglengte, RVS 304 en ISO 4017/7089 correct!'); sync(); return;
    }}
    state.errors += 1; fb('error', 'Vul alle velden van de stuklijst (ISO 7573) correct in.'); sync();
  }});
  muteBtn.addEventListener('click', function () {{
    state.muted = !state.muted;
    muteBtn.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
    muteBtn.textContent = state.muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    state.errors = 0; state.pos = {{}}; state.d1 = false; state.d2 = false;
    brutoIn.value = ''; [matSel, boltSel, ringSel].forEach(function (s) {{ s.value = ''; }});
    root.querySelectorAll('[data-solved]').forEach(function (x) {{ x.removeAttribute('data-solved'); }});
    fb('neutral', 'Samenstellingstekening gelast transportframe met looprol.'); sync();
  }}
  root.querySelector('[data-role="reset-btn"]').addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: (state.d1?1:0)+(state.d2?1:0), total: 2 }}; }} }};
}})(document.getElementById('{p}-app'));
"""

    else:  # Exercise 6: Praktijkexamen (10 pts, >= 80%, Certificaat + @media print)
        body = f"""
  <ul data-role="checklist" class="no-print grid grid-cols-1 sm:grid-cols-3 gap-2 mb-3 text-sm">
    <li data-checklist-item="fase1" data-done="false" class="p-2 bg-white rounded border">Fase 1: Tekening-audit (5 punten)</li>
    <li data-checklist-item="fase2" data-done="false" class="p-2 bg-white rounded border">Fase 2: Revisiebeheer ECN (2 punten)</li>
    <li data-checklist-item="fase3" data-done="false" class="p-2 bg-white rounded border">Fase 3: Informatiepakket & archivering (3 punten)</li>
  </ul>
  <div data-role="feedback" role="status" aria-live="polite" data-tone="neutral" class="no-print p-3 mb-3 rounded bg-white border text-sm">
    Praktijkexamen Pompunit & Besturingspaneel – Revisie B (10 punten, geslaagd bij ≥ 80%). Controleer A2-tekening (ISO 5456-2, ISO 129-1, NEN 1010, NEN 3215, ISO 2553), verwerk ECN in ISO 7200 revisietabel en stel vrijgavepakket met urenverantwoording samen.
  </div>
  <div class="no-print bg-white p-4 rounded-lg border space-y-3">
    <svg id="{p}-svg" viewBox="0 0 640 200" class="w-full h-auto border rounded bg-white">
      <rect x="10" y="10" width="620" height="180" fill="none" stroke="#1B1918" stroke-width="2"/>
      <rect x="40" y="45" width="560" height="65" fill="#F4F5F7" stroke="#1B1918"/>
      <circle cx="120" cy="78" r="22" fill="#e5e7eb" stroke="#1B1918" stroke-width="2"/>
      <rect x="180" y="58" width="110" height="40" fill="#d1d5db" stroke="#1B1918"/>
      <line x1="142" y1="78" x2="180" y2="78" stroke="#1B1918" stroke-width="3"/>
      <rect x="350" y="55" width="140" height="46" fill="#ffffff" stroke="#1B1918"/>
      <text x="24" y="34" font-size="12" fill="#1B1918">A2 Controletekening — Pompunit & Besturingspaneel Rev. B</text>
      <g id="{p}-f1" data-interactive="true" role="button" tabindex="0" aria-label="Auditfout 1 Projectie ISO 5456-2"><rect x="20" y="130" width="110" height="46" fill="#fef2f2" stroke="#ED1A3B"/><text x="32" y="157" font-size="11" fill="#1B1918">1. Projectie</text></g>
      <g id="{p}-f2" data-interactive="true" role="button" tabindex="0" aria-label="Auditfout 2 Overbemating ISO 129-1"><rect x="140" y="130" width="115" height="46" fill="#fef2f2" stroke="#ED1A3B"/><text x="150" y="157" font-size="11" fill="#1B1918">2. Overbem.</text></g>
      <g id="{p}-f3" data-interactive="true" role="button" tabindex="0" aria-label="Auditfout 3 Aarding PE NEN 1010"><rect x="265" y="130" width="110" height="46" fill="#fef2f2" stroke="#ED1A3B"/><text x="278" y="157" font-size="11" fill="#1B1918">3. Aarding</text></g>
      <g id="{p}-f4" data-interactive="true" role="button" tabindex="0" aria-label="Auditfout 4 Afschot NEN 3215"><rect x="385" y="130" width="110" height="46" fill="#fef2f2" stroke="#ED1A3B"/><text x="398" y="157" font-size="11" fill="#1B1918">4. Afschot</text></g>
      <g id="{p}-f5" data-interactive="true" role="button" tabindex="0" aria-label="Auditfout 5 Lassymbool ISO 2553"><rect x="505" y="130" width="115" height="46" fill="#fef2f2" stroke="#ED1A3B"/><text x="518" y="157" font-size="11" fill="#1B1918">5. Las a5</text></g>
    </svg>
    <div class="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
      <label>Audit 1: Projectiefout (ISO 5456-2)
        <select id="{p}-q1" class="w-full border rounded px-2 py-2 mt-1"><option value="">-- Kies herstel --</option><option value="ok">Europese projectie (eerste kwadrant)</option><option value="bad">Amerikaanse projectie behouden</option></select>
      </label>
      <label>Audit 2: Overbemating (ISO 129-1)
        <select id="{p}-q2" class="w-full border rounded px-2 py-2 mt-1"><option value="">-- Kies herstel --</option><option value="ok">Verwijder overbemating / maak hulpmaat</option><option value="bad">Laten staan</option></select>
      </label>
      <label>Audit 3: Besturingspaneel aarding (NEN 1010)
        <select id="{p}-q3" class="w-full border rounded px-2 py-2 mt-1"><option value="">-- Kies herstel --</option><option value="ok">30 mA ALS + PE aarding toevoegen</option><option value="bad">Zonder aarde vrijgeven</option></select>
      </label>
      <label>Audit 4: Afschot & koud/warm (NEN 3215 / 1006)
        <select id="{p}-q4" class="w-full border rounded px-2 py-2 mt-1"><option value="">-- Kies herstel --</option><option value="ok">Afschot 5-10 mm/m en koud onder warm</option><option value="bad">2 mm/m behouden</option></select>
      </label>
      <label>Audit 5: Lassymbool (ISO 2553)
        <select id="{p}-q5" class="w-full border rounded px-2 py-2 mt-1"><option value="">-- Kies herstel --</option><option value="ok">ISO 2553 a5 pijlzijde invullen</option><option value="bad">Zonder las vrijgeven</option></select>
      </label>
      <label>Fase 2: ECN Revisietabel (ISO 7200)
        <select id="{p}-q6" class="w-full border rounded px-2 py-2 mt-1"><option value="">-- Kies revisie --</option><option value="ok">Rev. B in revisietabel invullen</option><option value="bad">Rev. A behouden</option></select>
      </label>
      <label>Fase 2: Stuklijst (BOM) synchroniseren
        <select id="{p}-q7" class="w-full border rounded px-2 py-2 mt-1"><option value="">-- Kies BOM --</option><option value="ok">BOM bijwerken naar Rev. B</option><option value="bad">Oude Rev. A BOM laten staan</option></select>
      </label>
    </div>
    <fieldset class="border rounded p-3 text-sm space-y-2">
      <legend class="font-semibold px-1">Fase 3: Vrijgavepakket & archiefmap (vink juiste documenten aan)</legend>
      <label class="flex items-center gap-2 min-h-[44px]"><input id="{p}-p-revb" type="checkbox"> Definitieve tekening Rev. B + bijgewerkte BOM</label>
      <label class="flex items-center gap-2 min-h-[44px]"><input id="{p}-p-uren" type="checkbox"> Urenverantwoording & archiefmap bijwerken</label>
      <label class="flex items-center gap-2 min-h-[44px]"><input id="{p}-p-reva" type="checkbox"> Verouderde Rev. A & concept schets meesturen</label>
    </fieldset>
    <button type="button" id="{p}-submit-btn" class="px-4 py-2 rounded bg-[#ED1A3B] text-white text-sm">Examen inleveren</button>
  </div>

  <div data-role="completion-panel" data-exam-passed="false" class="hidden mt-4 p-4 bg-white rounded-lg border">
    <p class="no-print font-semibold">Uitslag: <strong data-role="exam-score">0/10</strong> (<strong data-role="exam-percent">0%</strong>)</p>
    <section data-role="certificate" class="hidden mt-4 p-6 bg-white border-4 border-[#ED1A3B] rounded-lg">
      <div class="flex items-center justify-between gap-3 mb-4">
        <img data-role="school-logo" src="{logo}" alt="{LOGO_EXACT_ALT}" class="h-16 aspect-[2/1] rounded ring-1 ring-black/10">
        <div class="text-right text-xs sm:text-sm">
          <div class="font-bold text-[#1B1918]">MBO College Westpoort — ROC van Amsterdam</div>
          <div>KD Technisch Tekenen (Crebonr. 23123)</div>
        </div>
      </div>
      <h2 class="text-xl font-bold text-[#1B1918] mb-2">Certificaat Praktijkexamen</h2>
      <p class="text-sm mb-2">Student: <strong data-role="student-name-output">________________</strong></p>
      <p class="text-sm mb-3">Behaald resultaat: <span id="{p}-cert-score">8/10 (80%)</span> — Geslaagd</p>
      <div class="no-print flex flex-wrap gap-2">
        <input type="text" data-role="student-name-input" placeholder="Vul volledige naam in" class="border rounded px-3 py-2 min-h-[44px]">
        <button type="button" data-role="print-btn" class="px-4 py-2 rounded bg-[#ED1A3B] text-white text-sm">Printen / Opslaan als PDF</button>
      </div>
    </section>
  </div>"""
        script = f"""
(function (root) {{
  var errEl = root.querySelector('[data-role="error-count"]');
  var fbEl = root.querySelector('[data-role="feedback"]');
  var compEl = root.querySelector('[data-role="completion-panel"]');
  var certEl = root.querySelector('[data-role="certificate"]');
  var scoreEl = root.querySelector('[data-role="exam-score"]');
  var pctEl = root.querySelector('[data-role="exam-percent"]');
  var certScoreEl = root.querySelector('#{p}-cert-score');
  var nameIn = root.querySelector('[data-role="student-name-input"]');
  var nameOut = root.querySelector('[data-role="student-name-output"]');
  var printBtn = root.querySelector('[data-role="print-btn"]');
  var muteBtn = root.querySelector('[data-role="mute-btn"]');
  var qs = [1,2,3,4,5,6,7].map(function (i) {{ return root.querySelector('#{p}-q' + i); }});
  var cbRevB = root.querySelector('#{p}-p-revb');
  var cbUren = root.querySelector('#{p}-p-uren');
  var cbRevA = root.querySelector('#{p}-p-reva');
  var state = {{ errors: 0, muted: false }};

  function fb(tone, txt) {{ fbEl.setAttribute('data-tone', tone); fbEl.textContent = txt; }}
  [1,2,3,4,5].forEach(function (i) {{
    var el = root.querySelector('#{p}-f' + i);
    function act() {{ el.setAttribute('data-solved', 'true'); fb('info', 'Auditpunt ' + i + ' geselecteerd op A2-tekening.'); }}
    el.addEventListener('click', act);
    el.addEventListener('keydown', function (e) {{ if (e.key === 'Enter' || e.key === ' ') {{ e.preventDefault(); act(); }} }});
  }});
  qs.forEach(function (sel) {{
    sel.addEventListener('change', function () {{
      if (sel.value === 'bad') {{
        state.errors += 1;
        errEl.textContent = String(state.errors);
        fb('error', 'Onjuiste keuze in praktijkexamen (controleer ISO 5456-2, ISO 129-1, NEN 1010, NEN 3215, ISO 2553 of ECN Rev. B).');
      }}
    }});
  }});
  root.querySelector('#{p}-submit-btn').addEventListener('click', function () {{
    var score = 0;
    qs.forEach(function (s) {{ if (s.value === 'ok') score += 1; }});
    if (cbRevB.checked) score += 1;
    if (cbUren.checked) score += 1;
    if (!cbRevA.checked) score += 1;
    var pct = Math.round((score / 10) * 100);
    var passed = pct >= 80;
    if (!passed) {{ state.errors = Math.max(state.errors, 10 - score); }}
    errEl.textContent = String(state.errors);
    scoreEl.textContent = score + '/10';
    pctEl.textContent = pct + '%';
    certScoreEl.textContent = score + '/10 (' + pct + '%)';
    compEl.setAttribute('data-exam-passed', passed ? 'true' : 'false');
    compEl.classList.remove('hidden');
    certEl.classList.toggle('hidden', !passed);
    root.querySelectorAll('[data-checklist-item]').forEach(function (li) {{ li.setAttribute('data-done', 'true'); }});
    fb(passed ? 'success' : 'error', passed ? 'Geslaagd voor het praktijkexamen (' + pct + '%)! Vul je naam in voor het certificaat.' : 'Niet geslaagd (' + pct + '% < 80%). Controleer je fouten en klik Opnieuw.');
  }});
  nameIn.addEventListener('input', function () {{ nameOut.textContent = nameIn.value.trim() || '________________'; }});
  printBtn.addEventListener('click', function () {{
    if (!nameIn.value.trim()) {{
      fb('error', 'Vul eerst je naam in voordat je print of opslaat als PDF.');
      nameIn.focus();
      return;
    }}
    nameOut.textContent = nameIn.value.trim();
    window.print();
  }});
  muteBtn.addEventListener('click', function () {{
    state.muted = !state.muted;
    muteBtn.setAttribute('aria-pressed', state.muted ? 'true' : 'false');
    muteBtn.textContent = state.muted ? 'Geluid uit' : 'Geluid aan';
  }});
  function reset() {{
    state.errors = 0; errEl.textContent = '0';
    qs.forEach(function (s) {{ s.value = ''; }});
    cbRevB.checked = false; cbUren.checked = false; cbRevA.checked = false;
    nameIn.value = ''; nameOut.textContent = '________________';
    compEl.classList.add('hidden'); compEl.setAttribute('data-exam-passed', 'false');
    certEl.classList.add('hidden');
    root.querySelectorAll('[data-checklist-item]').forEach(function (li) {{ li.setAttribute('data-done', 'false'); }});
    root.querySelectorAll('[data-solved]').forEach(function (x) {{ x.removeAttribute('data-solved'); }});
    fb('neutral', 'Praktijkexamen Pompunit & Besturingspaneel – Revisie B (10 punten, geslaagd bij ≥ 80%).');
  }}
  root.querySelector('[data-role="reset-btn"]').addEventListener('click', reset);
  root.__exerciseApi = {{ reset: reset, getProgress: function () {{ return {{ done: 0, total: 3 }}; }} }};
}})(document.getElementById('{p}-app'));
"""

    markup = f"""
<div id="{p}-app" class="{p}-scope max-w-4xl mx-auto p-4{hidden_cls}" data-exercise-id="oefening-{n}"{locked}>
  {header_html}
  {body}
  {footer_html}
</div>
"""
    return markup, script


def write_mini_contract_repo(base_dir: Path) -> Path:
    """Create a complete ephemeral contract-compliant mini repo for --full-tiers dry-run."""
    docs_dir = base_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    logo = make_synthetic_rocva_logo_data_uri()

    (base_dir / ".gitignore").write_text(
        ".agents/\nPROJECT.md\nTEST_INFRA.md\nTEST_READY.md\n__pycache__/\ntest-artifacts/\n",
        encoding="utf-8",
    )
    (base_dir / "README.md").write_text(
        "# MBO Technisch Tekenen (KD 2015) — Synthetic Contract Verification Repo\n",
        encoding="utf-8",
    )
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")

    # Write all 6 standalone exercise files
    for n in range(1, 7):
        ex_id = f"oefening-{n}"
        fname = STANDALONE_EXERCISES[ex_id]
        markup, script = _ex_markup_and_script(n, logo, standalone=True)
        html_doc = f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Oefening {n} — MBO College Westpoort</title>
  {_EMBED_HEAD_SCRIPT}
  {_TAILWIND_HEAD}
  {_BASE_CSS}
</head>
<body class="bg-[#F4F5F7] text-[#1B1918] antialiased">
{markup}
<script>
{script}
</script>
</body>
</html>
"""
        (docs_dir / fname).write_text(html_doc, encoding="utf-8")

    # Write 100% self-contained combined Hub (docs/index.html) mounting all 6 exercises directly in DOM
    cards_meta = [
        (1, "Europese Projectie, Lijnsoorten & Onderhoek", "B1-K1-W1 · B1-K1-W2", "Basis"),
        (2, "Maatvoering, Oppervlakteruwheid & ISO-Passingen", "B1-K1-W2 · P1-K1-W1 · P3-K1-W2", "Basis+"),
        (3, "E-Installatietekening & Eendraadsschema", "B1-K1-W2 · P4-K1-W2 · P4-K1-W3", "Gevorderd"),
        (4, "BIM-Coördinatie, Afschot & Sparingstekening", "B1-K1-W1 · P2-K1-W1 · P2-K1-W2 · P5-K1-W1 · P5-K1-W3", "Gevorderd"),
        (5, "Samenstellingstekening, Positienummers & Stuklijst", "B1-K1-W3 · P1-K1-W2 · P3-K1-W2", "Gevorderd+"),
        (6, "Praktijkexamen: Eindcontrole, Revisiebeheer & Vrijgave", "B1-K1-W4 · Crebo 23123", "Praktijkexamen"),
    ]
    cards_html = "\n".join(
        f"""    <button type="button" data-hub-launch="oefening-{n}" class="p-4 min-h-[72px] bg-white border rounded-lg text-left hover:border-[#ED1A3B]">
      <div class="flex items-center justify-between gap-2 mb-1">
        <span class="text-xs font-bold px-2 py-0.5 rounded bg-[#ED1A3B] text-white">{lvl}</span>
        <span data-card-status="oefening-{n}" class="text-xs text-gray-500">0%</span>
      </div>
      <div class="font-bold text-sm text-[#1B1918]">Oefening {n}: {title}</div>
      <div class="text-xs text-gray-600 mt-1">{kd}</div>
    </button>"""
        for n, title, kd, lvl in cards_meta
    )

    hub_markups: list[str] = []
    hub_scripts: list[str] = []
    for n in range(1, 7):
        mk, sc = _ex_markup_and_script(n, logo, standalone=False)
        hub_markups.append(mk)
        hub_scripts.append(sc)

    hub_html = f"""<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>MBO Technisch Tekenen (KD 2015) — Keuzemenu — MBO College Westpoort</title>
  {_EMBED_HEAD_SCRIPT}
  {_TAILWIND_HEAD}
  {_BASE_CSS}
</head>
<body class="bg-[#F4F5F7] text-[#1B1918] antialiased">
<div id="hub-app" class="max-w-5xl mx-auto p-4" data-hub="true">
  <header class="no-print bg-white border-b-4 border-[#ED1A3B] rounded-lg p-3 mb-4 flex flex-wrap items-center justify-between gap-3">
    <div class="flex items-center gap-3">
      <img data-role="school-logo" src="{logo}" alt="{LOGO_EXACT_ALT}" class="h-12 aspect-[2/1] rounded ring-1 ring-black/10">
      <div>
        <div class="text-xs font-semibold text-[#ED1A3B]">MBO College Westpoort — ROC van Amsterdam</div>
        <h1 class="text-lg font-bold text-[#1B1918]">Technisch Tekenen (KD 2015) — Keuzemenu</h1>
      </div>
    </div>
    <button id="hub-back-btn" type="button" data-hub-back="true" class="hidden px-4 py-2 min-h-[44px] rounded bg-[#1B1918] text-white text-sm">Terug naar keuzemenu</button>
  </header>

  <section id="hub-menu" class="no-print grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
{cards_html}
  </section>

{''.join(hub_markups)}

  <footer data-embed-hide="true" class="mt-4 p-3 text-xs text-center text-gray-600">
    MBO College Westpoort — ROC van Amsterdam · Kwalificatiedossier Technisch Tekenen 2015
  </footer>
</div>
<script>
{''.join(hub_scripts)}
(function () {{
  var menu = document.getElementById('hub-menu');
  var backBtn = document.getElementById('hub-back-btn');
  var ids = ['oefening-1','oefening-2','oefening-3','oefening-4','oefening-5','oefening-6'];
  function showMenu() {{
    menu.classList.remove('hidden');
    backBtn.classList.add('hidden');
    ids.forEach(function (id) {{
      var el = document.querySelector('[data-exercise-id="' + id + '"]');
      if (el) el.classList.add('hidden');
    }});
  }}
  function launch(id) {{
    menu.classList.add('hidden');
    backBtn.classList.remove('hidden');
    ids.forEach(function (k) {{
      var el = document.querySelector('[data-exercise-id="' + k + '"]');
      if (el) el.classList.toggle('hidden', k !== id);
    }});
  }}
  document.querySelectorAll('[data-hub-launch]').forEach(function (card) {{
    card.addEventListener('click', function () {{ launch(card.getAttribute('data-hub-launch')); }});
  }});
  backBtn.addEventListener('click', showMenu);
  document.addEventListener('exercise-progress', function (e) {{
    if (!e.detail) return;
    var card = document.querySelector('[data-hub-launch="' + e.detail.id + '"]');
    var badge = document.querySelector('[data-card-status="' + e.detail.id + '"]');
    if (card && e.detail.done) {{
      card.setAttribute('data-completed', 'true');
      if (badge) badge.textContent = 'Voltooid ✓';
    }}
  }});
}})();
</script>
</body>
</html>
"""
    (docs_dir / HUB_FILE).write_text(hub_html, encoding="utf-8")
    return docs_dir


# ---------------------------------------------------------------------------
# 5. Core Harness Self-Test Specs (3 Positive Suites + 9 Negative Defect Proofs)
# ---------------------------------------------------------------------------

def _assert_raises(fn: Any, expected_substrings: tuple[str, ...], desc: str) -> None:
    try:
        fn()
    except AssertionError as exc:
        msg = str(exc)
        for sub in expected_substrings:
            assert sub.lower() in msg.lower(), (
                f"[{desc}] Detector raised AssertionError, but message missed {sub!r}: {msg}"
            )
        return
    raise AssertionError(f"[{desc}] DEFECT DETECTOR FAILED TO CATCH INJECTED DEFECT (no AssertionError raised)!")


def _st_pos01_standalone_desktop_ipad_embed_iframes(ctx: RunContext) -> None:
    # 1) Desktop normal + full active learning loop
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("pos_standalone_exercise.html"))
        assert_branding(session.page, label="pos1:desktop")
        assert_rocva_logo(session.page, require_exact_alt=True, label="pos1:desktop")
        assert_no_horizontal_overflow(session.page, label="pos1:desktop")
        assert_no_duplicate_ids(session.page, label="pos1:desktop")
        assert_no_svg_text_overlaps(session.page, label="pos1:desktop")
        assert_embed_mode(session.page, expect_embed=False, label="pos1:desktop")
        assert_locked_standalone(
            session.page, current_filename="oefening-1-europese-projectie.html", label="pos1:desktop"
        )

        h = ExerciseHandle(session.page, "oefening-1")
        h.assert_hud_contract()
        # Wrong decimal -> error 1
        h.fill_decimal(session.page.locator("#ex1-dec"), "0,999")
        session.page.locator("#ex1-check").click()
        assert h.error_count() == 1 and h.feedback().tone == "error"
        # Correct Dutch comma decimal + stroked SVG line click -> complete
        h.fill_decimal(session.page.locator("#ex1-dec"), "0,041")
        session.page.locator("#ex1-check").click()
        activate(session.page.locator("#ex1-line-spot"), DESKTOP)
        assert h.all_checklist_done() and h.is_completed()
        # Mute toggles cleanly
        assert h.toggle_mute(DESKTOP).pressed is True
        assert h.toggle_mute(DESKTOP).pressed is False
        # Opnieuw resets cleanly, and dot decimal 0.041 also passes
        h.reset(DESKTOP)
        assert h.error_count() == 0 and not h.is_completed()
        h.fill_decimal(session.page.locator("#ex1-dec"), "0.041")
        session.page.locator("#ex1-check").click()
        assert h.error_count() == 0 and h.done_count() == 1
        session.telemetry.assert_clean(label="pos1:desktop")

    # 2) iPad touch + ?embed=true + stroke-aware 44x44 touch audit
    with open_session(ctx.browser, IPAD, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("pos_standalone_exercise.html", embed=True))
        assert_embed_mode(session.page, expect_embed=True, label="pos1:ipad")
        assert_no_horizontal_overflow(session.page, label="pos1:ipad")
        assert_no_svg_text_overlaps(session.page, label="pos1:ipad")
        assert_touch_targets(session.page, min_px=44.0, tolerance_px=0.5, label="pos1:ipad")
        session.page.locator("#ex1-dec").fill("0,041")
        session.page.locator("#ex1-check").tap()
        activate(session.page.locator("#ex1-line-spot"), IPAD)
        assert ExerciseHandle(session.page, "oefening-1").is_completed()
        session.telemetry.assert_clean(label="pos1:ipad")

    # 3) Same-origin AND Cross-port cross-origin iframes (WITHOUT ?embed=true)
    assert ctx.app_server is not None
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        for mode_lbl, host in (("same-origin", ctx.app_server), ("cross-port", ctx.host_server)):
            session.telemetry.clear()
            frame = open_in_canvas_iframe(
                session, ctx.url_for("pos_standalone_exercise.html", embed=False), host_server=host
            )
            assert_embed_mode(frame, expect_embed=True, label=f"pos1:{mode_lbl}")
            assert_no_svg_text_overlaps(frame, label=f"pos1:{mode_lbl}")
            activate(frame.locator("#ex1-line-spot"), DESKTOP)
            assert ExerciseHandle(frame, "oefening-1").done_count() == 1
            session.telemetry.assert_clean(label=f"pos1:{mode_lbl}")


def _st_pos02_exam_certificate_fail_pass_print(ctx: RunContext) -> None:
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for("pos_exam_certificate.html"))
        h = ExerciseHandle(session.page, "oefening-6")
        cert = h.certificate()
        # Fail branch (70%) -> certificate hidden
        session.page.locator("#ex6-fail-btn").click()
        assert h.exam_result().passed is False and not cert.is_visible()
        h.reset(DESKTOP)
        assert not h.is_completed() and not cert.is_visible()
        # Pass branch (80%) -> certificate unlocked
        session.page.locator("#ex6-pass-btn").click()
        assert h.exam_result().passed is True and cert.is_visible()
        assert_rocva_logo(session.page, root_selector='[data-role="certificate"]', label="pos2:cert")
        # Blank name -> 0 print calls
        CertificateHandle.install_print_spy(session.page)
        assert cert.click_print_and_count(session.page, DESKTOP) == 0
        # Valid name -> 1 print call + @media print hides .no-print chrome
        cert.fill_student_name("Sanne de Vries")
        assert "Sanne de Vries" in cert.name_output.first.inner_text()
        assert cert.click_print_and_count(session.page, DESKTOP) == 1
        with emulate_print(session.page):
            assert cert.is_visible()
            assert not session.page.locator("header").first.is_visible()
            assert not cert.print_btn.first.is_visible()
        session.telemetry.assert_clean(label="pos2")


def _st_pos03_hub_switching_unique_ids_embed(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("pos_hub_index.html"))
        assert_branding(session.page, label="pos3:hub")
        assert_rocva_logo(session.page, label="pos3:hub")
        assert_no_duplicate_ids(session.page, label="pos3:hub")
        assert_no_horizontal_overflow(session.page, label="pos3:hub")
        hub = HubHandle(session.page)
        ex1 = hub.launch("oefening-1", DESKTOP)
        assert_no_svg_text_overlaps(session.page, root_selector=ex1.root_selector, label="pos3:ex1")
        hub.back_to_menu(DESKTOP)
        ex2 = hub.launch("oefening-2", DESKTOP)
        assert_no_svg_text_overlaps(session.page, root_selector=ex2.root_selector, label="pos3:ex2")
        session.telemetry.assert_clean(label="pos3:hub")

        session.telemetry.clear()
        goto_and_wait(session, ctx.url_for("pos_hub_index.html", embed=True))
        assert_embed_mode(session.page, expect_embed=True, label="pos3:hub:embed")
        session.telemetry.assert_clean(label="pos3:hub:embed")


def _st_neg01_catches_svg_text_overlaps(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_svg_overlap.html"), wait_ready=False)
        report = audit_svg_text_overlaps(session.page)
        assert len(report.collisions) >= 3, (
            f"Expected >= 3 SVG text collisions (text, tspan, translated g), found {len(report.collisions)}: {report.collisions}"
        )
        all_ids = {(c.a_id, c.b_id) for c in report.collisions} | {(c.b_id, c.a_id) for c in report.collisions}
        assert ("clash-a", "clash-b") in all_ids, f"Missed sibling <text> clash: {all_ids}"
        assert ("ts-a", "ts-b") in all_ids, f"Missed sibling <tspan> clash: {all_ids}"
        assert ("grp-a", "grp-b") in all_ids, f"Missed translated <g> clash: {all_ids}"
        assert all(c.overlap_area_px > 0 and "rect" in c.methods and "bbox" in c.methods for c in report.collisions[:3])
        _assert_raises(
            lambda: assert_no_svg_text_overlaps(session.page),
            ("overlap", "clash-a"),
            "ST-NEG-01",
        )


def _st_neg02_catches_js_and_console_errors(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_js_errors.html"), wait_ready=False)
        assert len(session.telemetry.page_errors) >= 1, "Missed uncaught ReferenceError"
        assert len(session.telemetry.console_errors) >= 1, "Missed console.error"
        _assert_raises(
            lambda: session.telemetry.assert_clean(),
            ("page_errors", "console_errors"),
            "ST-NEG-02",
        )


def _st_neg03_catches_external_and_broken_images(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_broken_external_image.html"), wait_ready=False)
        assert len(session.telemetry.disallowed_requests) >= 2, (
            f"Expected >= 2 disallowed requests (external + local img), got {session.telemetry.disallowed_requests}"
        )
        assert len(session.telemetry.http_errors) >= 1 or len(session.telemetry.failed_requests) >= 1
        _assert_raises(lambda: session.telemetry.assert_clean(), ("disallowed_requests",), "ST-NEG-03:telemetry")
        _assert_raises(lambda: assert_rocva_logo(session.page), ("logo audit failed",), "ST-NEG-03:logo")


def _st_neg04_catches_missing_embed_hide(ctx: RunContext) -> None:
    assert ctx.app_server is not None
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_embed_missing_hide.html", embed=True), wait_ready=False)
        _assert_raises(
            lambda: assert_embed_mode(session.page, expect_embed=True),
            ("data-embed-mode", "visible"),
            "ST-NEG-04:query",
        )
        frame = open_in_canvas_iframe(
            session, ctx.url_for("neg_embed_missing_hide.html"), host_server=ctx.app_server, wait_ready=False
        )
        _assert_raises(
            lambda: assert_embed_mode(frame, expect_embed=True),
            ("data-embed-mode", "visible"),
            "ST-NEG-04:iframe",
        )


def _st_neg05_catches_locked_standalone_link_leak(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_locked_link_leak.html"), wait_ready=False)
        _assert_raises(
            lambda: assert_locked_standalone(
                session.page, current_filename="oefening-1-europese-projectie.html"
            ),
            ("index.html", "oefening-2-maatvoering-passingen.html"),
            "ST-NEG-05",
        )


def _st_neg06_catches_tiny_html_and_svg_touch_targets(ctx: RunContext) -> None:
    with open_session(ctx.browser, IPAD, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_tiny_touch_target.html"), wait_ready=False)
        rep = audit_touch_targets(session.page, min_px=44.0, tolerance_px=0.5)
        assert len(rep.violations) >= 2, f"Expected >= 2 touch violations (HTML+SVG), got {rep.violations}"
        assert any(not v.is_svg for v in rep.violations), "Missed tiny HTML button"
        assert any(v.is_svg for v in rep.violations), "Missed tiny SVG hotspot"
        _assert_raises(
            lambda: assert_touch_targets(session.page, min_px=44.0),
            ("tiny-html-btn", "tiny-svg-spot"),
            "ST-NEG-06",
        )


def _st_neg07_catches_horizontal_overflow(ctx: RunContext) -> None:
    with open_session(ctx.browser, IPAD, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_horizontal_overflow.html"), wait_ready=False)
        rep = audit_horizontal_overflow(session.page)
        assert rep.has_overflow and rep.doc_scroll_width > 768
        assert any(o["id"] == "wide-box" for o in rep.offenders), f"Offenders missed wide-box: {rep.offenders}"
        _assert_raises(
            lambda: assert_no_horizontal_overflow(session.page),
            ("overflow", "wide-box"),
            "ST-NEG-07",
        )


def _st_neg08_catches_duplicate_dom_ids(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        goto_and_wait(session, ctx.url_for("neg_duplicate_ids.html"), wait_ready=False)
        rep = audit_duplicate_ids(session.page)
        assert rep.duplicates == {"ex1-panel": 2, "grad-steel": 2}, f"Unexpected duplicates: {rep.duplicates}"
        _assert_raises(
            lambda: assert_no_duplicate_ids(session.page),
            ("ex1-panel", "grad-steel"),
            "ST-NEG-08",
        )


def _st_neg09_catches_cross_origin_top_crash(ctx: RunContext) -> None:
    with open_session(ctx.browser, DESKTOP, ctx.allowed_local_origins) as session:
        open_in_canvas_iframe(
            session,
            ctx.url_for("neg_cross_origin_top_crash.html"),
            host_server=ctx.host_server,
            wait_ready=False,
        )
        assert len(session.telemetry.page_errors) >= 1, (
            "Cross-port iframe did not capture SecurityError on unsafe window.top.location read"
        )
        _assert_raises(
            lambda: session.telemetry.assert_clean(),
            ("SecurityError", "Blocked a frame"),
            "ST-NEG-09",
        )


def _st_drv01_opaque_box_driver_end_to_end_proof(ctx: RunContext) -> None:
    """Prove OpaqueBoxExerciseDriver completes mini Ex 1 & Ex 6 (fail + pass) cleanly."""
    with open_session(
        ctx.browser, DESKTOP, ctx.allowed_local_origins, install_print_spy_script=True
    ) as session:
        goto_and_wait(session, ctx.url_for(STANDALONE_EXERCISES["oefening-1"]))
        drv1 = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-1")
        out = drv1.trigger_wrong_probe("non_iso_scale")
        assert out.error_after >= 1 and out.feedback.tone == "error"
        drv1.handle.reset(DESKTOP)
        rep1 = drv1.complete_exercise(mode="pass")
        assert rep1.completed and rep1.error_count == 0
        session.telemetry.assert_clean(label="ST-DRV-01:ex1")

        session.telemetry.clear()
        goto_and_wait(session, ctx.url_for(STANDALONE_EXERCISES["oefening-6"]))
        drv6 = OpaqueBoxExerciseDriver(session.page, DESKTOP, session.telemetry, "oefening-6")
        drv6.complete_exercise(mode="fail_exam")
        assert drv6.handle.exam_result().passed is False and not drv6.handle.certificate().is_visible()
        drv6.handle.reset(DESKTOP)
        drv6.complete_exercise(mode="pass_exam")
        assert drv6.handle.exam_result().passed is True and drv6.handle.certificate().is_visible()
        session.telemetry.assert_clean(label="ST-DRV-01:ex6")


def get_tests(ctx: RunContext) -> list[TestSpec]:
    return [
        TestSpec(0, "ST-POS-01", "Positive standalone exercise: Desktop, iPad touch, ?embed=true, same & cross-origin iframe", "pos_standalone_exercise.html", _st_pos01_standalone_desktop_ipad_embed_iframes),
        TestSpec(0, "ST-POS-02", "Positive Ex 6 exam & certificate: fail 70% hides cert, pass 80% unlocks + blank/valid print + @media print", "pos_exam_certificate.html", _st_pos02_exam_certificate_fail_pass_print),
        TestSpec(0, "ST-POS-03", "Positive combined Hub: unique IDs, direct-DOM switching, zero SVG overlap, ?embed=true", "pos_hub_index.html", _st_pos03_hub_switching_unique_ids_embed),
        TestSpec(0, "ST-NEG-01", "Defect proof: SVG overlap detector catches sibling <text>, <tspan>, and translated <g> collisions", "neg_svg_overlap.html", _st_neg01_catches_svg_text_overlaps),
        TestSpec(0, "ST-NEG-02", "Defect proof: TelemetryCollector catches uncaught ReferenceError & console.error", "neg_js_errors.html", _st_neg02_catches_js_and_console_errors),
        TestSpec(0, "ST-NEG-03", "Defect proof: TelemetryCollector & logo audit catch external & broken local images", "neg_broken_external_image.html", _st_neg03_catches_external_and_broken_images),
        TestSpec(0, "ST-NEG-04", "Defect proof: embed audit catches missing data-embed-mode & visible footer (?embed & iframe)", "neg_embed_missing_hide.html", _st_neg04_catches_missing_embed_hide),
        TestSpec(0, "ST-NEG-05", "Defect proof: locked standalone audit catches leaked index.html & oefening-2 hrefs", "neg_locked_link_leak.html", _st_neg05_catches_locked_standalone_link_leak),
        TestSpec(0, "ST-NEG-06", "Defect proof: touch target audit catches tiny HTML button (24px) & SVG hotspot (18px) on iPad", "neg_tiny_touch_target.html", _st_neg06_catches_tiny_html_and_svg_touch_targets),
        TestSpec(0, "ST-NEG-07", "Defect proof: horizontal overflow audit catches 1100px wide-box on iPad 768px", "neg_horizontal_overflow.html", _st_neg07_catches_horizontal_overflow),
        TestSpec(0, "ST-NEG-08", "Defect proof: duplicate ID audit catches duplicate HTML id & SVG <defs> id", "neg_duplicate_ids.html", _st_neg08_catches_duplicate_dom_ids),
        TestSpec(0, "ST-NEG-09", "Defect proof: cross-port iframe catches SecurityError on unsafe window.top.location read", "neg_cross_origin_top_crash.html", _st_neg09_catches_cross_origin_top_crash),
        TestSpec(0, "ST-DRV-01", "OpaqueBoxExerciseDriver proof on mini contract Ex 1 (wrong+pass) & Ex 6 (fail+pass)", None, _st_drv01_opaque_box_driver_end_to_end_proof),
    ]
