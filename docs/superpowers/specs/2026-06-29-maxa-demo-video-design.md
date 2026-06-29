# MAXA — 30-Day Emotion Diary · Cinematic Demo Video (Design)

**Date:** 2026-06-29
**Owner:** demo for hackathon judge board
**Goal:** A ~25s, 16:9, "wow"-grade cinematic demo of the MAXA web app, built with
the Motion AI video tool and fed with **real screenshots of the live MAXA UI** so it
showcases the actual product. Sleek techy product-launch energy, electronic music,
Vietnamese on-screen text, no voiceover.

## Locked decisions

| Decision | Value |
|----------|-------|
| Production method | Motion AI video (`create_video`), fed real UI screenshots as attachments |
| Authenticity | Real MAXA screenshots (run + seed app locally, capture headlessly) |
| Format | 16:9 landscape |
| Length | ~25s (hard cap < 30s) |
| Language | Vietnamese on-screen text/titles |
| Tone | Sleek & techy, product-launch energy |
| Audio | Electronic music + on-screen text only (no voiceover) |

## The product (context)

MAXA · *Nhật ký cảm xúc* — a 30-day emotion diary (Flask + SQLite/Postgres). Each day
the user submits one face photo; the model infers emotion (Happy/Neutral/Sad), the photo
is discarded, only the result is stored. After 30 days a stress survey unlocks and a
combined 4-level verdict is produced. UI is a dark warm-gold cinematic look (`#14110d`
bg, `#f5b53f` gold, Fraunces display serif, film grain) with a two-iPhone "stage":
left phone = 30-day stats (Chart.js trend + breakdown), main phone = camera → survey →
verdict (with built-in `shakeMorph` / `popFromMiddle` / `paneIn` transitions).

## Shot timeline (~25s)

| Time | Beat | On screen | Motion / sound |
|------|------|-----------|----------------|
| 0:00–0:03 | Cold open | Black → gold MAXA mark ignites. Title **MAXA**, tagline *"Nhật ký cảm xúc · 30 ngày"* | Glint + scanline, bass swell hit |
| 0:03–0:07 | Enter the app | Whip-pan into login → two-iPhone stage; shutter fires on check-in camera (flash) | Snap transition, ticking synth |
| 0:07–0:14 | Data climbs | Left phone: day counter 1 → 30, trend line rises, breakdown bars fill. *"30 ngày, mỗi ngày một cảm xúc."* | Speed-ramp, rising arpeggio |
| 0:14–0:19 | Survey unlocks | Survey blurs past — progress 5% → 100%. *"Khảo sát mở khóa."* | Fast cuts, riser |
| 0:19–0:24 | The verdict | Main phone shake-morphs; verdict card snaps in — stress level, recs, rule table glow. *"Kết quả tổng hợp."* | Beat drop / impact hit |
| 0:24–0:25 | Lockup | MAXA mark + tagline end card | Resolve, tail |

Narrative matches the brief exactly: name+title → days logged with emotions → graphs
climbing to day 30 → rush the survey → results reveal, with the beat drop on the verdict.

## Production plan

1. **Run MAXA locally** — Flask app with `sqlite:///diary_dev.db`, a generated `SECRET_KEY`.
2. **Seed demo data** — one demo user with 30 days of emotion entries (a believable arc:
   mixed early, trending happier) so the real Chart.js graphs are full; also a snapshot
   with few days for the "rising" contrast.
3. **Capture ~6 real screenshots** (16:9-friendly crops): ① gold hero/title, ② two-phone
   check-in, ③ early trend chart, ④ full 30-day trend + breakdown, ⑤ survey mid-progress,
   ⑥ verdict card. Headless browser (Chrome/Playwright).
4. **Write Motion brief** — goal, audience (hackathon judges), the beats above, brand
   tokens, Vietnamese copy, sleek-techy tone, electronic music, `aspect_ratio: 16:9`,
   `~25s`, screenshots as **attachments**.
5. **Confirm brief, then fire Motion** (costs credits — explicit go required). Live widget
   shows render; iterate with `create_followup` if a beat needs adjusting.

## Risks / fallbacks

- **Camera pane** needs `getUserMedia`; headless capture may show the permission hint.
  Fallback: capture the camera state with the hint, or favor the chart/survey/verdict
  screens (which don't need a webcam) for the hero stills.
- **App won't start** (missing env/deps): generate the chart/verdict states by injecting
  seed data directly into the page via the existing `diary.js` render path, or fall back
  to "brand style only" (no screenshots) for Motion.
- **Motion interpretation drift**: Motion does its own production; we steer via the brief
  + attachments and refine with follow-ups rather than a shot-locked edit.

## Out of scope

- Changing the MAXA product itself.
- Voiceover, English/bilingual variants (Vietnamese-only for this cut).
- Hosting/distribution of the final file (Motion provides the export).
