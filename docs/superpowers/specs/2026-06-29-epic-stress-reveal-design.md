# Epic Stress-Level Reveal (Design)

**Date:** 2026-06-29
**Goal:** Make the stress-level verdict the dramatic centerpiece of MAXA. Today the
survey and the verdict carry equal visual weight (both panes inside the right phone)
and the level just fades in. Redesign the survey→verdict moment as a suspense →
shockwave → full-screen eruption → settle climax. Applies to BOTH the demo reel and
the live app.

## Climax beat structure (shared)

1. **Survey completes** — progress bar snaps to 100%, then the scene freezes and dims;
   phones desaturate + pull back. ~1s tense hold: **"Đang phân tích…"** with a scanning
   pulse and a heartbeat thump.
2. **IMPACT** — on the beat: white flash, screen shake, a radial **shockwave ring** in
   the level's color, and a **particle burst** sprayed from center.
3. **ERUPT** — the level label (e.g. **"MỨC III"**) scales in from 0 with overshoot,
   huge and centered, full-bleed; the level's color floods the background. Sub-label
   ("Có stress") + one-line verdict slide in beneath.
4. **SETTLE** — the giant level shrinks and docks into the verdict card, which assembles
   around it (recommendations fan in, rule-table active cell ignites).

## Level → color theme

combine_rule `color` → palette hex used for ring/flood/particles/level text:
| color | hex | level |
|-------|-----|-------|
| emerald | #6fe0b0 | Mức I |
| yellow | #f5c451 | Mức II |
| orange | #f5b53f (+#e09a22) | Mức III |
| red | #fb7a8e | Mức IV |
| gray | #a89a83 | fallback |

## Reel — `demo/reel.html`

- Deterministic `render(t)`; extend `DUR` to ~27000 (still < 30s).
- New full-stage `<canvas id="fx">` for shockwave + particles. Particle state is a pure
  function of `t` (fixed pseudo-random seeds per particle: angle/speed/size from index),
  so `?t=SECONDS` seeking stays frame-exact.
- New timeline windows:
  - 15.6–18.6 survey rush (unchanged)
  - 18.6–19.6 "Đang phân tích…" suspense (dim, scan, heartbeat)
  - 19.6 IMPACT (flash, shake, shockwave, particles)
  - 19.6–21.6 level hero (full-bleed erupt + color flood)
  - 21.6–22.8 settle into verdict card
  - 22.8–25.8 verdict hold
  - 25.8–27.0 lockup
- Caption swaps to **"Mức độ stress của bạn."** at the eruption.
- Score: extend riser to land the impact at 19.6; outro after.

## Live app — `diary.html` + `diary.js`

- New overlay `#revealFx` (fixed, full-viewport): a `<canvas>` for burst + a big
  `#revealLevel` label + sub-label + glow flood. Hidden by default.
- New orchestrator `revealStress(result)` in `diary.js`:
  1. On survey submit, show `#revealFx` in **analyzing** state immediately (covers the
     real `/api/survey` latency — zero added wait).
  2. When the result arrives, run impact → erupt → settle via `requestAnimationFrame`
     keyed off the level color, then hide `#revealFx` and call the existing
     `goToResult(result, true)` so the familiar verdict pane appears underneath.
  3. If the request is slow, the analyzing state simply holds longer; if it errors,
     hide the overlay and surface the existing survey error.
- `prefers-reduced-motion`: skip shake/particles/flood; show a clean fade of the level
  label, then the verdict pane. (Extends the app's existing reduced-motion handling.)
- Isolation: the FX unit owns only presentation. It takes `(levelText, subText, colorHex)`
  and never touches how the verdict data is computed (`build_result_payload`/`fillVerdict`
  unchanged). Entry point: `revealStress(result)`; exit: existing `goToResult`.

## Risks / fallbacks

- **Canvas perf** during particle burst: cap particle count (~80) and stage `fx` canvas
  at devicePixelRatio ≤ 2; the burst lasts < 1.5s.
- **Autoplay/seek (reel):** particles must derive from `t` only — no accumulating state.
- **Real-app timing:** never block the result on the animation; the verdict data is ready
  before/independent of the FX. Worst case the FX is skipped and the card shows.

## Out of scope

- Changing verdict logic, rules, or copy.
- Audio in the live app (reel keeps its synthesized score; app stays silent).
