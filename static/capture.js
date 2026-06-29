/* Local-only demo capture harness.
 * Drives the REAL global render functions in diary.js with crafted 30-day data
 * so headless Edge can screenshot each app state for the demo video.
 * Loaded only by demo_server.py's /cap route — never referenced in production. */
(function () {
  const params = new URLSearchParams(location.search);
  const state = params.get('state') || 'hero';

  const isoDaysAgo = (n) => {
    const d = new Date('2026-06-29T12:00:00');
    d.setDate(d.getDate() - n);
    return d.toISOString().slice(0, 10);
  };

  // 30-day mood arc: climbs from low (-0.6) toward neutral/positive (~0.25).
  const arc = [
    -0.60, -0.50, -0.55, -0.40, -0.45, -0.30, -0.35, -0.20, -0.25, -0.10,
    -0.15, 0.00, -0.05, 0.10, 0.05, 0.15, 0.10, 0.20, 0.15, 0.25,
    0.20, 0.10, 0.25, 0.15, 0.30, 0.20, 0.25, 0.15, 0.30, 0.20,
  ];
  const fullTrend = arc.map((score, i) => ({ date: isoDaysAgo(29 - i), score }));

  const fullSummary = {
    trend: fullTrend,
    breakdown: { Happy: 11, Neutral: 12, Sad: 7 },
    average: 0.18,
    band: 'mixed',
    representative: 'Neutral',
    total_entries: 30,
    days_logged: 30,
  };

  const earlySummary = {
    trend: fullTrend.slice(0, 6),
    breakdown: { Happy: 1, Neutral: 2, Sad: 3 },
    average: -0.45,
    band: 'attention',
    representative: 'Sad',
    total_entries: 6,
    days_logged: 6,
  };

  const resultPayload = {
    stress: {
      label: 'Stress level 1',
      confidence: 78.5,
      color: 'yellow',
      icon: '🙂',
      analysis:
        'Mô hình khảo sát ghi nhận một số dấu hiệu căng thẳng. Bạn nên điều chỉnh nhịp học và nghỉ ngơi sớm để tránh tăng áp lực.',
      recommendations: [
        'Giảm tải một phần các nhiệm vụ học tập trong ngày.',
        'Ưu tiên bài quan trọng trước, tránh dồn việc quá nhiều.',
        'Tăng thời gian nghỉ giữa các phiên học.',
      ],
    },
    summary: fullSummary,
    combined: {
      level: 'Mức III – Có stress',
      meaning: 'Có stress, cần điều chỉnh',
      emoji: '😐',
      color: 'orange',
      explanation:
        'Khảo sát đã cho thấy áp lực đáng kể, dù cảm xúc ảnh chưa biểu lộ buồn rõ ràng.',
      recommendations: [
        'Giảm số việc học nặng trong cùng một ngày.',
        'Ưu tiên môn yếu hoặc việc quan trọng trước.',
        'Theo dõi lại sau vài ngày.',
      ],
    },
    representative: 'Neutral',
  };

  // Kill the expensive feTurbulence grain so headless rasterization is fast.
  const fix = document.createElement('style');
  fix.textContent =
    'body::after{display:none!important;} body{background-attachment:scroll!important;}';
  document.head.appendChild(fix);

  function forceState() {
    try {
      if (state === 'hero') return; // auth screen as-is
      window.showStage && window.showStage();

      if (state === 'checkin_early') {
        window.goToCheckin({ user_key: 'minh', summary: earlySummary, days_until_survey: 24 });
      } else if (state === 'checkin_full') {
        window.goToCheckin({ user_key: 'minh', summary: fullSummary, days_until_survey: 0 });
      } else if (state === 'survey') {
        window.goToCheckin({ user_key: 'minh', summary: fullSummary, days_until_survey: 0 });
        window.goToSurvey(fullSummary, false);
        const next = document.getElementById('qNext');
        for (let i = 0; i < 11; i++) next.click(); // advance to question 12/20
      } else if (state === 'verdict') {
        window.setStageMode && window.setStageMode('result');
        window.goToResult(resultPayload, false);
      } else if (state === 'reveal') {
        // exercise the epic reveal overlay with fake data (no backend needed)
        window.setStageMode && window.setStageMode('survey');
        window.goToCheckin({ user_key: 'minh', summary: fullSummary, days_until_survey: 0 });
        window.revealAndShowResult(Promise.resolve(resultPayload));
      }
    } catch (e) {
      document.title = 'CAP_ERROR: ' + e.message;
      console.error('capture error', e);
    }
  }

  // Run after diary.js init() has settled (it awaits /api/me then shows auth).
  setTimeout(forceState, 600);
})();
