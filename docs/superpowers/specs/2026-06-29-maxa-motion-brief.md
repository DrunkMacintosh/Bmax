# MAXA Demo — Motion Brief (final, pre-flight)

Parameters for `create_video`:
- `aspect_ratio`: `16:9`
- `duration`: `10-30s` (target ~25s)
- `attachments`: the 5 captured screenshots (as public URLs — see hosting note)
- `design_system_id`: `linear` (sleek/techy fallback) OR custom `design_md` with MAXA tokens (Pro plan only)

## Prompt (the brief)

> Create a sleek, high-energy ~25-second product-launch demo video for **MAXA — "Nhật ký
> cảm xúc"**, a 30-day emotion-diary web app for students. Each day the user takes one face
> photo; the app reads their emotion (Happy / Neutral / Sad), keeps only the result (never the
> photo), and after 30 days a stress survey unlocks to produce a combined, color-coded verdict
> with recommendations. The audience is a **hackathon judge board** — make them go "wow."
>
> **Tone:** confident, modern, techy product-launch energy. Punchy electronic music that builds
> and lands a beat-drop on the final result reveal. NO voiceover. On-screen text is in
> **Vietnamese** only.
>
> **Visual language:** dark, warm, cinematic — near-black background (#14110d) with a signature
> gold (#f5b53f), an elegant serif display (Fraunces) paired with a clean sans (Be Vietnam Pro),
> subtle film grain, and the product shown as iPhone screens floating on a dark stage. Use the
> attached screenshots as the real product UI — feature them prominently, with cinematic camera
> moves (slow push-ins, parallax, whip-pans, speed ramps) rather than static cuts.
>
> **Narrative arc (in order):**
> 1. Cold open on the MAXA logo igniting in gold. Title **"MAXA"**, tagline
>    **"Nhật ký cảm xúc · 30 ngày"**. (use 01_hero)
> 2. Enter the app — a person checks in with a daily selfie; emotion is read instantly.
>    Caption: **"Mỗi ngày một khoảnh khắc."** (use 04_checkin_full)
> 3. Time accelerates: the day counter races from 1 to 30 and the emotion graph climbs from a low,
>    sad start to a brighter trend — show the early state turning into the full 30-day charts.
>    Caption: **"30 ngày cảm xúc, được ghi lại."** (use 03_checkin_early → 04_checkin_full)
> 4. At day 30 the survey unlocks and rushes past — a progress bar sweeps to 100%.
>    Caption: **"Khảo sát mở khóa."** (use 05_survey)
> 5. The beat drops: the phone snaps into the final verdict card — a clear stress level, tailored
>    recommendations, and a color-coded result table glowing.
>    Caption: **"Kết quả tổng hợp."** (use 06_verdict)
> 6. End lockup on the MAXA mark + tagline **"MAXA — Hiểu cảm xúc của bạn."**
>
> Keep it under 30 seconds, every cut purposeful, momentum building to the verdict.

## Attachments (captured, real UI — need public URLs)

| File | Role in cut |
|------|-------------|
| 01_hero.png | Opening title + login |
| 03_checkin_early.png | "Before": 6 days, low/sad, short graph |
| 04_checkin_full.png | Daily check-in + full 30-day rising charts |
| 05_survey.png | Survey in progress (Câu 12/20) |
| 06_verdict.png | Final verdict card + rule table |

## Pre-flight blockers
1. **Hosting** — attachments must be public URLs; the local PNGs need uploading (Vercel / GitHub raw / image host).
2. **Credits** — Motion balance is 0; generation needs a plan or top-up (Flex $5 ≈ 1–2 videos; Pro $29/mo ≈ 8–10 + DESIGN.md).
