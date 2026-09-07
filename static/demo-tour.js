/* Judge-demo tour.
 *
 * The demo is not a separate app: it runs inside the real diary UI. diary.js
 * routes every backend call through api(), and api() hands control here while
 * the tour is active. So the judge drives the genuine interface — real camera,
 * real charts, real survey, real verdict card — against simulated days.
 *
 * Two of the thirty days are really theirs: day 1 and day 30 run their photo
 * through the actual emotion model. The 28 days between are simulated, because
 * nobody can wait a month during judging.
 *
 * No ES modules in this codebase; this exposes a global, like window.FEATURE_CONFIG.
 */
(function () {
  'use strict';

  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var el = function (id) { return document.getElementById(id); };
  var sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };

  var state = {
    month: [],          // 28 simulated days from the server
    suggested: {},      // plausible survey answers, used by the quick-fill shortcut
    today: null,
    day1: null,         // {entry_date, label} — the judge's real first photo
    day30: null,        // the judge's real last photo
    phase: 'idle',
    busy: false,        // true while the month replays; photos are refused
  };

  /* ------------------------------------------------------------------ *
   * Coach marks
   * ------------------------------------------------------------------ */

  var ui = null;   // {scrims, ring, bubble, ...}
  var current = null;
  var awaiting = null;   // resolve fn for steps that wait on the judge

  function buildOverlay() {
    if (ui) return ui;
    var mk = function (cls, parent) {
      var n = document.createElement('div');
      n.className = cls;
      (parent || document.body).appendChild(n);
      return n;
    };

    var scrims = ['top', 'right', 'bottom', 'left'].map(function () { return mk('tour-scrim'); });
    var ring = mk('tour-ring');

    var bubble = mk('tour-bubble is-hidden');
    var step = document.createElement('p'); step.className = 'tour-step';
    var title = document.createElement('h3'); title.className = 'tour-title';
    var body = document.createElement('p'); body.className = 'tour-body';
    var hint = document.createElement('p'); hint.className = 'tour-hint'; hint.hidden = true;
    var foot = document.createElement('div'); foot.className = 'tour-foot';
    var dots = document.createElement('div'); dots.className = 'tour-dots';
    var right = document.createElement('div');
    right.style.display = 'flex';
    right.style.alignItems = 'center';
    right.style.gap = '.6rem';
    var skip = document.createElement('button');
    skip.type = 'button'; skip.className = 'tour-skip'; skip.textContent = 'Thoát demo';
    var next = document.createElement('button');
    next.type = 'button'; next.className = 'tour-next'; next.textContent = 'Tiếp tục';
    right.append(skip, next);
    foot.append(dots, right);
    bubble.append(step, title, body, hint, foot);

    var badge = document.createElement('div');
    badge.className = 'demo-badge';
    badge.textContent = 'Bản demo · dữ liệu mô phỏng';
    document.body.appendChild(badge);

    ui = { scrims: scrims, ring: ring, bubble: bubble, step: step, title: title,
           body: body, hint: hint, dots: dots, next: next, skip: skip, badge: badge };

    next.addEventListener('click', function () { if (current && current.resolve) current.resolve(); });
    skip.addEventListener('click', exit);
    window.addEventListener('resize', reposition);
    window.addEventListener('scroll', reposition, true);

    // The app shows and hides panes by toggling classes. Without watching for
    // that, the spotlight keeps the geometry of a target that has since moved
    // or disappeared, and ends up framing whatever took its place.
    var pending = false;
    var stage = el('stageWrap') || document.body;
    new MutationObserver(function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; reposition(); });
    }).observe(stage, { attributes: true, attributeFilter: ['class', 'style'], subtree: true });

    return ui;
  }

  /* Cut a hole around `rect` using four panels, so the target stays lit and
     fully clickable while everything else is dimmed. */
  function placeScrims(rect) {
    var pad = 8;
    var t = Math.max(0, rect.top - pad), l = Math.max(0, rect.left - pad);
    var r = Math.min(window.innerWidth, rect.right + pad);
    var b = Math.min(window.innerHeight, rect.bottom + pad);
    var s = ui.scrims;
    Object.assign(s[0].style, { top: 0, left: 0, width: '100vw', height: t + 'px' });
    Object.assign(s[1].style, { top: t + 'px', left: r + 'px', width: Math.max(0, window.innerWidth - r) + 'px', height: (b - t) + 'px' });
    Object.assign(s[2].style, { top: b + 'px', left: 0, width: '100vw', height: Math.max(0, window.innerHeight - b) + 'px' });
    Object.assign(s[3].style, { top: t + 'px', left: 0, width: l + 'px', height: (b - t) + 'px' });
    Object.assign(ui.ring.style, { top: t + 'px', left: l + 'px', width: (r - l) + 'px', height: (b - t) + 'px', opacity: 1 });
  }

  function coverEverything() {
    var s = ui.scrims;
    Object.assign(s[0].style, { top: 0, left: 0, width: '100vw', height: '100vh' });
    [1, 2, 3].forEach(function (i) { Object.assign(s[i].style, { width: '0px', height: '0px' }); });
    ui.ring.style.opacity = '0';
  }

  /* Place the bubble beside the target, flipping and clamping so it never
     leaves the viewport on an unfamiliar screen. */
  function placeBubble(rect, preferred) {
    var b = ui.bubble;
    b.style.visibility = 'hidden';
    b.classList.remove('is-hidden');
    var bw = b.offsetWidth, bh = b.offsetHeight;
    var gap = 16, m = 12;

    if (!rect) {
      b.dataset.side = 'center';
      b.style.left = Math.round((window.innerWidth - bw) / 2) + 'px';
      b.style.top = Math.round((window.innerHeight - bh) / 2) + 'px';
      b.style.visibility = '';
      return;
    }

    var order = preferred
      ? [preferred, 'bottom', 'top', 'right', 'left']
      : ['bottom', 'top', 'right', 'left'];
    var fits = {
      top: rect.top - gap - bh > m,
      bottom: rect.bottom + gap + bh < window.innerHeight - m,
      left: rect.left - gap - bw > m,
      right: rect.right + gap + bw < window.innerWidth - m,
    };
    var side = order.find(function (s) { return fits[s]; }) || 'center';

    var left, top;
    if (side === 'top' || side === 'bottom') {
      left = rect.left + rect.width / 2 - bw / 2;
      top = side === 'top' ? rect.top - gap - bh : rect.bottom + gap;
    } else if (side === 'left' || side === 'right') {
      left = side === 'left' ? rect.left - gap - bw : rect.right + gap;
      top = rect.top + rect.height / 2 - bh / 2;
    } else {
      left = (window.innerWidth - bw) / 2;
      top = (window.innerHeight - bh) / 2;
    }

    var cl = Math.min(Math.max(m, left), window.innerWidth - bw - m);
    var ct = Math.min(Math.max(m, top), window.innerHeight - bh - m);
    // Keep the arrow pointing at the target even after clamping.
    b.style.setProperty('--arrow-x', Math.min(Math.max(12, rect.left + rect.width / 2 - cl - 5), bw - 22) + 'px');
    b.style.setProperty('--arrow-y', Math.min(Math.max(12, rect.top + rect.height / 2 - ct - 5), bh - 22) + 'px');
    b.dataset.side = side;
    b.style.left = Math.round(cl) + 'px';
    b.style.top = Math.round(ct) + 'px';
    b.style.visibility = '';
  }

  function targetRect(target) {
    if (!target) return null;
    var node = typeof target === 'string' ? el(target) : target;
    if (!node || node.classList.contains('hidden')) return null;
    var r = node.getBoundingClientRect();
    return (r.width && r.height) ? r : null;
  }

  function reposition() {
    if (!current || !ui) return;
    var rect = targetRect(current.target);
    if (rect) placeScrims(rect); else coverEverything();
    placeBubble(rect, current.side);
  }

  function renderDots(i, n) {
    ui.dots.replaceChildren();
    for (var k = 0; k < n; k++) {
      var d = document.createElement('span');
      d.className = 'tour-dot' + (k <= i ? ' on' : '');
      ui.dots.appendChild(d);
    }
  }

  /* Show one coach mark. Resolves when the judge advances — either by pressing
     "Tiếp tục", or by doing the thing the step asked for (`await` mode). */
  /* Paint the bubble's contents and move the spotlight. Split out from say()
     so a step already on screen can re-aim without resolving its promise —
     which is how the photo step follows the judge from shutter to confirm. */
  function renderMark(opts) {
    ui.step.textContent = opts.step || '';
    ui.title.textContent = opts.title || '';
    ui.body.textContent = opts.body || '';
    if (opts.hint) { ui.hint.textContent = opts.hint; ui.hint.hidden = false; }
    else { ui.hint.hidden = true; }
    ui.bubble.classList.toggle('awaiting', !!opts.await);
    if (opts.dots) renderDots(opts.dots[0], opts.dots[1]);
    else ui.dots.replaceChildren();
    current.target = opts.target;
    current.side = opts.side;
    reposition();
  }

  function updateMark(opts) {
    if (!current) return;
    renderMark(opts);
  }

  function say(opts) {
    buildOverlay();
    return new Promise(function (resolve) {
      current = { target: opts.target, side: opts.side, resolve: null };
      renderMark(opts);

      var done = function () {
        if (current) current.resolve = null;
        resolve();
      };
      if (opts.await) { awaiting = done; }
      else { current.resolve = done; }
    });
  }

  /* A step that waits on the judge resolves when the app reports the action. */
  function completeAwaited() {
    var fn = awaiting;
    awaiting = null;
    if (fn) fn();
  }

  /* Taking a photo is two presses, not one: the shutter freezes a preview, and
     only "Ghi nhật ký hôm nay" submits it. Narrating just the shutter leaves
     the judge stranded at a preview wondering why nothing happened, so the
     coach mark follows them across both presses — and back again if they retake. */
  function awaitPhoto(base) {
    var shutterCopy = {
      step: base.step, dots: base.dots, target: 'shutterBtn', side: 'left',
      title: base.title, body: base.body,
      hint: 'Đang chờ bạn chụp ảnh…', await: true,
    };
    var confirmCopy = {
      step: base.step, dots: base.dots, target: 'sendBtn', side: 'left',
      title: 'Xác nhận tấm ảnh',
      body: 'Ảnh đã chụp xong. Bấm “Ghi nhật ký hôm nay” để mô hình AI phân tích '
          + 'và ghi lại ngày này — hoặc “Chụp lại” nếu bạn muốn thử tấm khác.',
      hint: 'Đang chờ bạn xác nhận…', await: true,
    };

    var previewShowing = function () {
      var bar = el('confirmBar');
      return !!bar && !bar.classList.contains('hidden');
    };

    // Read the state we are walking into, don't assume it. The judge may have
    // already pressed the shutter during an earlier explanatory step — the
    // spotlight leaves the camera controls live — in which case a preview is
    // already frozen and telling them to "press the shutter" is wrong.
    var promise = say(previewShowing() ? confirmCopy : shutterCopy);

    // The app swaps the controls for the confirm bar with a class change, so
    // watch that rather than binding to the buttons (which the gallery and
    // sample paths also drive).
    var sync = function () {
      if (!current || awaiting === null) return;
      renderMark(previewShowing() ? confirmCopy : shutterCopy);
    };
    var obs = new MutationObserver(sync);
    ['confirmBar', 'camControls'].forEach(function (id) {
      var n = el(id);
      if (n) obs.observe(n, { attributes: true, attributeFilter: ['class'] });
    });

    return promise.then(function () { obs.disconnect(); });
  }

  function hideBubble() {
    if (!ui) return;
    ui.bubble.classList.add('is-hidden');
    ui.ring.style.opacity = '0';
    ui.scrims.forEach(function (s) { Object.assign(s.style, { width: '0px', height: '0px' }); });
    current = null;
  }

  /* ------------------------------------------------------------------ *
   * Simulated backend
   * ------------------------------------------------------------------ */

  function entriesSoFar() {
    var out = [];
    if (state.day1) out.push(state.day1);
    if (state.phase === 'month' || state.phase === 'day30' ||
        state.phase === 'survey' || state.phase === 'done') {
      out = out.concat(state.month);
    }
    if (state.day30) out.push(state.day30);
    return out;
  }

  async function post(path, payload) {
    var resp = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    var data = await resp.json().catch(function () { return {}; });
    if (!resp.ok || data.ok === false) {
      throw new Error(data.message || 'Không tải được dữ liệu demo.');
    }
    return data;
  }

  async function summaryFor(entries) {
    if (!entries.length) {
      return { trend: [], breakdown: { Happy: 0, Neutral: 0, Sad: 0 }, average: null,
               band: 'none', representative: 'Neutral', total_entries: 0, days_logged: 0 };
    }
    return (await post('/api/demo/summary', { entries: entries })).summary;
  }

  function daysLeft() {
    var logged = entriesSoFar().length;
    return Math.max(0, 30 - logged);
  }

  async function statePayload() {
    var entries = entriesSoFar();
    var summary = await summaryFor(entries);
    var phase = entries.length >= 30 ? 'SURVEY_READY' : (entries.length ? 'COLLECTING' : 'NEW');
    return {
      ok: true,
      state: state.phase === 'done' ? 'COMPLETE' : phase,
      user_key: 'khách demo',
      days_until_survey: daysLeft(),
      summary: summary,
      result: null,
    };
  }

  /* The judge's photo goes to the real emotion model — this is genuinely their
     face being classified, not a scripted answer. */
  async function classify(formData) {
    var resp = await fetch('/predict_emotion', { method: 'POST', body: formData });
    var data = await resp.json().catch(function () { return {}; });
    if (!resp.ok || data.ok === false) {
      throw new Error(data.message || 'Không nhận diện được cảm xúc.');
    }
    return data;
  }

  function isoOffset(days) {
    var d = new Date(state.today + 'T00:00:00Z');
    d.setUTCDate(d.getUTCDate() + days);
    return d.toISOString().slice(0, 10);
  }

  async function handleCheckin(options) {
    if (state.busy) {
      throw new Error('Đang mô phỏng 28 ngày, vui lòng đợi trong giây lát.');
    }
    var pred = await classify(options.body);

    // Which day a photo belongs to is decided by where the journey actually
    // is, never by how many photos have been taken. A judge who photographs
    // themselves twice before the month runs is simply retaking day 1 — under
    // a count-based rule that second photo would silently consume day 30 and
    // leave the journey unable to reach thirty days.
    var slot = (state.phase === 'day1' || state.phase === 'month') ? 'day1' : 'day30';
    state[slot] = {
      entry_date: slot === 'day1' ? isoOffset(-29) : isoOffset(0),
      label: pred.label,
    };
    if (slot === 'day30') state.phase = 'survey';

    var entries = entriesSoFar();
    var summary = await summaryFor(entries);
    completeAwaited();
    return {
      ok: true,
      today: { label: pred.label, confidence: pred.confidence, score: 0 },
      state: entries.length >= 30 ? 'SURVEY_READY' : 'COLLECTING',
      days_until_survey: daysLeft(),
      summary: summary,
    };
  }

  async function handleSurvey(options) {
    var answers = JSON.parse(options.body);
    var data = await post('/api/demo/result', { entries: entriesSoFar(), answers: answers });
    state.phase = 'done';
    return {
      ok: true,
      result: {
        stress: data.stress,
        summary: data.summary,
        combined: data.combined,
        representative: data.representative,
      },
    };
  }

  async function handleApi(path, options) {
    if (path === '/api/state') return statePayload();
    if (path === '/api/checkin') return handleCheckin(options);
    if (path === '/api/survey') return handleSurvey(options);
    if (path === '/api/me') return { ok: true, username: 'khách demo' };
    if (path === '/api/logout') { exit(); return { ok: true }; }
    throw new Error('Đường dẫn không khả dụng trong bản demo.');
  }

  /* ------------------------------------------------------------------ *
   * The month, compressed
   * ------------------------------------------------------------------ */

  /* Push the simulated days onto the chart one at a time while the app's own
     countdown ticks toward zero, so a month visibly passes in a few seconds. */
  /* Replay the month as a sequence of check-ins rather than a line being drawn.
     Each tick is one simulated evening: the day's emotion appears in the pill
     the way the judge's own photo did, the days-logged count rises, the mood
     chart gains a point, the breakdown ring grows, and the countdown falls.
     Seeing all five move together is what makes it read as "someone used this
     every day for a month" instead of "a chart is loading". */
  async function replayOneDay(view, day, index) {
    if (view.chart) {
      view.chart.data.labels.push(day.entry_date.slice(5));
      view.chart.data.datasets[0].data.push(day.mood_score);
      view.chart.update('none');
    }

    view.counts[day.label] += 1;
    if (view.donut) {
      view.donut.data.datasets[0].data =
        [view.counts.Happy, view.counts.Neutral, view.counts.Sad];
      view.donut.update('none');
    }

    view.logged += 1;
    if (el('statDays')) el('statDays').textContent = view.logged;

    var pill = el('todayPill');
    if (pill) {
      var em = document.createElement('span');
      em.className = 'em';
      em.textContent = (typeof EMOJI !== 'undefined' ? EMOJI[day.label] : '');
      pill.replaceChildren(em, ' Ngày ' + (index + 2) + ': ' + day.label);
      pill.classList.remove('hidden');
      if (!reduceMotion && typeof replay === 'function') replay(pill, 'demo-day-tick');
    }

    if (typeof setCountdownDays === 'function') {
      setCountdownDays(Math.max(0, 30 - view.logged));
    }
  }

  async function runMonth() {
    state.phase = 'month';
    state.busy = true;                       // photos are refused while this runs
    // diary.js declares these with `let`, so they live in the shared global
    // lexical scope, not on `window` — reference them by bare name.
    var view = {
      chart: (typeof trendChart !== 'undefined') ? trendChart : null,
      donut: (typeof breakdownChart !== 'undefined') ? breakdownChart : null,
      counts: { Happy: 0, Neutral: 0, Sad: 0 },
      logged: state.day1 ? 1 : 0,
    };
    if (state.day1) view.counts[state.day1.label] += 1;

    var perDay = reduceMotion ? 0 : 140;
    for (var i = 0; i < state.month.length; i++) {
      await replayOneDay(view, state.month[i], i);
      if (perDay) await sleep(perDay);
    }

    // Re-render from the server's own summary so the charts and the average
    // stat match exactly what the real product would show for these days.
    var summary = await summaryFor(entriesSoFar());
    if (typeof renderAnalysis === 'function') renderAnalysis(summary);
    if (typeof setCountdownDays === 'function') setCountdownDays(daysLeft());
    state.phase = 'day30';
    state.busy = false;
  }

  /* ------------------------------------------------------------------ *
   * Script
   * ------------------------------------------------------------------ */

  async function run() {
    var N = 8;

    await say({
      step: 'Bản demo', dots: [0, N],
      title: 'Chào mừng đến với MAXA',
      body: 'MAXA là nhật ký cảm xúc 30 ngày. Bạn sẽ đi qua đúng trải nghiệm của '
          + 'một người dùng thật — chỉ khác là 28 ngày ở giữa được mô phỏng, để bạn '
          + 'không phải chờ một tháng.',
    });

    await say({
      step: 'Bước 1 · Ngày 1', dots: [1, N], target: 'camPane', side: 'left',
      title: 'Mỗi tối, một tấm ảnh',
      body: 'Người dùng thật mở ứng dụng mỗi tối và chụp một tấm ảnh khuôn mặt. '
          + 'Mô hình AI nhận diện cảm xúc ngay trên ảnh đó, rồi ảnh bị bỏ đi — '
          + 'chỉ nhãn cảm xúc được lưu lại.',
    });

    await awaitPhoto({
      step: 'Bước 2 · Ngày 1', dots: [2, N],
      title: 'Hãy thử chụp ngày đầu tiên',
      body: 'Bấm nút chụp để ghi lại ngày 1. Đây là mô hình AI thật đang chạy trên '
          + 'khuôn mặt bạn, không phải kết quả dựng sẵn.',
    });

    await say({
      step: 'Bước 3', dots: [3, N], target: 'todayPill', side: 'bottom',
      title: 'Kết quả của hôm nay',
      body: 'Đây là cảm xúc mô hình nhận ra, kèm độ tin cậy. Mỗi ngày một điểm '
          + 'như thế này được thêm vào hành trình của bạn.',
    });

    await say({
      step: 'Bước 4', dots: [4, N], target: 'countdown', side: 'bottom',
      title: 'Khảo sát mở khoá sau 30 ngày',
      body: 'Người dùng thật sẽ quay lại mỗi tối trong một tháng. Bây giờ hãy xem '
          + 'điều đó diễn ra — 28 ngày tiếp theo sẽ được mô phỏng ngay trước mắt bạn.',
    });

    hideBubble();
    await sleep(reduceMotion ? 0 : 320);
    await runMonth();
    await sleep(reduceMotion ? 0 : 260);

    await say({
      step: 'Bước 5', dots: [5, N], target: 'leftPhone', side: 'right',
      title: 'Một tháng cảm xúc',
      body: 'Biểu đồ bên trái là toàn bộ hành trình: xu hướng tâm trạng theo ngày, '
          + 'tỉ lệ từng cảm xúc, và cảm xúc trung bình của cả tháng. Đây chính là '
          + 'thứ người dùng nhìn thấy sau 30 ngày.',
    });

    await awaitPhoto({
      step: 'Bước 6 · Ngày 30', dots: [6, N],
      title: 'Tấm ảnh cuối cùng',
      body: 'Ngày cuối của hành trình lại là bạn. Hãy chụp thêm một tấm nữa — mô '
          + 'hình sẽ chạy lần thứ hai, và khảo sát sẽ mở khoá ngay sau đó.',
    });

    await say({
      step: 'Bước 7', dots: [7, N], target: 'surveyPane', side: 'left',
      title: 'Bài khảo sát 20 câu',
      body: 'Sau đủ 30 ngày, khảo sát mức độ căng thẳng mở khoá. Hãy trả lời theo '
          + 'cảm nhận của bạn — chính câu trả lời của bạn sẽ quyết định kết quả '
          + 'cuối cùng, cùng với lịch sử cảm xúc ở trên.',
      hint: 'Trả lời hết 20 câu rồi bấm “Xem kết quả”.',
    });

    hideBubble();
  }

  /* ------------------------------------------------------------------ *
   * Enter / exit
   * ------------------------------------------------------------------ */

  async function enter() {
    var btn = el('demoBtn');
    if (btn) { btn.disabled = true; btn.textContent = 'Đang chuẩn bị demo…'; }
    try {
      var month = await (await fetch('/api/demo/month')).json();
      if (!month.ok) throw new Error(month.message || 'Không tải được dữ liệu demo.');
      state.month = month.entries;
      state.suggested = month.suggested_answers;
      state.today = month.today;
      state.day1 = null;
      state.day30 = null;
      state.busy = false;
      state.phase = 'day1';

      window.demoTour.active = true;
      buildOverlay();
      await loadState();          // the real app renders itself from our payload
      await run();
    } catch (e) {
      window.demoTour.active = false;
      if (el('loginErr')) el('loginErr').textContent = e.message;
      console.error(e);
    } finally {
      if (btn) { btn.disabled = false; restoreDemoButton(btn); }
    }
  }

  function exit() {
    window.demoTour.active = false;
    state.phase = 'idle';
    state.busy = false;
    state.day1 = null;
    state.day30 = null;
    hideBubble();
    if (ui) { ui.badge.remove(); ui.scrims.forEach(function (s) { s.remove(); });
              ui.ring.remove(); ui.bubble.remove(); ui = null; }
    window.location.reload();
  }

  /* The landing authors the button so it can be designed as part of the page.
     Snapshot whatever markup it ships with, so swapping in a busy label and
     back cannot flatten it. */
  var demoBtnLabel = null;

  function snapshotDemoButton(btn) {
    demoBtnLabel = Array.prototype.map.call(btn.childNodes, function (n) {
      return n.cloneNode(true);
    });
  }

  function restoreDemoButton(btn) {
    if (!demoBtnLabel) return;
    btn.replaceChildren.apply(btn, demoBtnLabel.map(function (n) { return n.cloneNode(true); }));
  }

  function mount() {
    var btn = el('demoBtn');
    if (!btn) {
      // Fallback for any page that does not author the button itself.
      var form = el('loginForm');
      if (!form) return;
      btn = document.createElement('button');
      btn.id = 'demoBtn';
      btn.type = 'button';
      btn.className = 'demo-cta';
      var sub = document.createElement('small');
      sub.textContent = 'Xem toàn bộ hành trình 30 ngày trong vài phút';
      btn.replaceChildren('Thử bản demo', sub);
      form.appendChild(btn);
    }
    snapshotDemoButton(btn);
    btn.addEventListener('click', enter);
  }

  window.demoTour = {
    active: false,
    handleApi: handleApi,
    enter: enter,
    exit: exit,
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', mount);
  } else {
    mount();
  }
})();
