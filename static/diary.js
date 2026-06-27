const BANDS = {
  positive: { text: 'Tích cực', color: '#34d399' },
  attention: { text: 'Cần chú ý', color: '#fb7185' },
  mixed: { text: 'Trung tính / lẫn lộn', color: '#fbbf24' },
  none: { text: 'Chưa có dữ liệu', color: '#cbb89a' },
};
const EMOJI = { Happy: '😊', Neutral: '😐', Sad: '😟' };

let userKey = '';
let trendChart = null;
let breakdownChart = null;
let resultTrendChart = null;
let resultBreakdownChart = null;

const $ = (id) => document.getElementById(id);
const show = (id) => $(id).classList.remove('hidden');
const hide = (id) => $(id).classList.add('hidden');

function setCountdownDays(days) {
  const b = document.createElement('b');
  b.textContent = days;
  $('countdown').replaceChildren('Còn ', b, ' ngày nữa khảo sát sẽ mở khóa.');
}

function showOnly(viewId) {
  ['view-auth', 'view-checkin', 'view-survey', 'view-result'].forEach((v) =>
    v === viewId ? show(v) : hide(v)
  );
  // Logout is available on every view except the auth screen.
  if (viewId === 'view-auth') hide('logoutBtn');
  else show('logoutBtn');
}

async function api(path, options) {
  const resp = await fetch(path, options);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok || data.ok === false) {
    const err = new Error(data.message || 'Đã có lỗi xảy ra.');
    err.status = resp.status;
    throw err;
  }
  return data;
}

function renderState(payload) {
  if (payload.state === 'COMPLETE' && payload.result) {
    renderResult(payload.result);
    showOnly('view-result');
    return;
  }
  if (payload.state === 'SURVEY_READY') {
    startSurvey();
    showOnly('view-survey');
    return;
  }
  // NEW or COLLECTING -> check-in screen
  $('checkinHello').textContent = `Chào ${userKey}`;
  renderSummary(payload.summary, payload.days_until_survey, 'trendChart', 'breakdownChart', 'statAvg', 'statDays');
  if (payload.summary.days_logged > 0) {
    setCountdownDays(payload.days_until_survey);
  } else {
    $('countdown').textContent = 'Hãy bắt đầu bằng tấm ảnh đầu tiên hôm nay.';
  }
  showOnly('view-checkin');
}

async function loadState() {
  const payload = await api('/api/state');
  userKey = payload.user_key;
  renderState(payload);
}

function moodChart(canvasId, existing, trend) {
  if (existing) existing.destroy();
  const ctx = $(canvasId);
  return new Chart(ctx, {
    type: 'line',
    data: {
      labels: trend.map((p) => p.date.slice(5)),
      datasets: [{
        label: 'Điểm cảm xúc',
        data: trend.map((p) => p.score),
        borderColor: '#f59e0b',
        backgroundColor: 'rgba(245,158,11,.15)',
        fill: true, tension: 0.35, pointRadius: 3,
      }],
    },
    options: {
      scales: { y: { min: -1, max: 1, ticks: { stepSize: 1 } } },
      plugins: { legend: { display: false } },
    },
  });
}

function donutChart(canvasId, existing, breakdown) {
  if (existing) existing.destroy();
  return new Chart($(canvasId), {
    type: 'doughnut',
    data: {
      labels: ['Happy', 'Neutral', 'Sad'],
      datasets: [{
        data: [breakdown.Happy, breakdown.Neutral, breakdown.Sad],
        backgroundColor: ['#34d399', '#fbbf24', '#fb7185'],
      }],
    },
    options: { plugins: { legend: { position: 'bottom' } } },
  });
}

function renderSummary(summary, daysUntil, trendId, breakdownId, avgId, daysId) {
  const band = BANDS[summary.band];
  $(avgId).textContent = summary.average === null ? '–' : summary.average.toFixed(2);
  $(avgId).style.color = band.color;
  $(daysId).textContent = summary.days_logged;
  if (trendId === 'trendChart') trendChart = moodChart(trendId, trendChart, summary.trend);
  else resultTrendChart = moodChart(trendId, resultTrendChart, summary.trend);
  if (breakdownId === 'breakdownChart') breakdownChart = donutChart(breakdownId, breakdownChart, summary.breakdown);
  else resultBreakdownChart = donutChart(breakdownId, resultBreakdownChart, summary.breakdown);
}

// ---- Auth (login / register) ----
$('toRegister').addEventListener('click', (e) => { e.preventDefault(); hide('loginForm'); show('registerForm'); });
$('toLogin').addEventListener('click', (e) => { e.preventDefault(); hide('registerForm'); show('loginForm'); });

$('loginBtn').addEventListener('click', async () => {
  $('loginErr').textContent = '';
  const username = $('loginUser').value.trim();
  const password = $('loginPass').value;
  if (!username || !password) { $('loginErr').textContent = 'Nhập tên đăng nhập và mật khẩu.'; return; }
  try {
    await api('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    await loadState();
  } catch (e) { $('loginErr').textContent = e.message; }
});

$('registerBtn').addEventListener('click', async () => {
  $('registerErr').textContent = '';
  const username = $('regUser').value.trim();
  const password = $('regPass').value;
  if (!username || !password) { $('registerErr').textContent = 'Nhập tên đăng nhập và mật khẩu.'; return; }
  try {
    await api('/api/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    await loadState();
  } catch (e) { $('registerErr').textContent = e.message; }
});

$('logoutBtn').addEventListener('click', async () => {
  try { await api('/api/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
  userKey = '';
  show('loginForm'); hide('registerForm');
  showOnly('view-auth');
});

// ---- Check-in ----
$('pickBtn').addEventListener('click', () => $('photo').click());
$('photo').addEventListener('change', (ev) => {
  const file = ev.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => { $('preview').src = e.target.result; $('preview').style.display = 'block'; };
  reader.readAsDataURL(file);
});
$('checkinBtn').addEventListener('click', async () => {
  $('checkinErr').textContent = '';
  const file = $('photo').files[0];
  if (!file) { $('checkinErr').textContent = 'Vui lòng chọn ảnh trước.'; return; }
  const form = new FormData();
  form.append('image', file);
  try {
    const out = await api('/api/checkin', { method: 'POST', body: form });
    const pill = $('todayPill');
    pill.textContent = `${EMOJI[out.today.label]} Hôm nay: ${out.today.label} (${out.today.confidence}%)`;
    pill.classList.remove('hidden');
    setCountdownDays(out.days_until_survey);
    renderSummary(out.summary, out.days_until_survey, 'trendChart', 'breakdownChart', 'statAvg', 'statDays');
    if (out.state === 'SURVEY_READY') { startSurvey(); showOnly('view-survey'); }
  } catch (e) { $('checkinErr').textContent = e.message; }
});

// ---- Survey ----
let qIndex = 0;
const answers = {};
function startSurvey() {
  qIndex = 0;
  renderQuestion();
}
function renderQuestion() {
  const cfg = window.FEATURE_CONFIG;
  if (!cfg.length) return;
  const f = cfg[qIndex];
  const saved = answers[f.name] !== undefined ? answers[f.name] : Math.round((f.min + f.max) / 2);
  answers[f.name] = saved;
  $('qText').textContent = f.question;
  const range = $('qRange');
  range.min = f.min; range.max = f.max; range.step = f.step; range.value = saved;
  $('qVal').textContent = saved;
  range.oninput = () => { answers[f.name] = Number(range.value); $('qVal').textContent = range.value; };
  const pct = Math.round(((qIndex + 1) / cfg.length) * 100);
  $('qCounter').textContent = `Câu ${qIndex + 1}/${cfg.length}`;
  $('qPercent').textContent = `${pct}%`;
  $('qBar').style.width = `${pct}%`;
  $('qPrev').disabled = qIndex === 0;
  $('qNext').textContent = qIndex === cfg.length - 1 ? 'Xem kết quả' : 'Câu tiếp theo';
}
$('qPrev').addEventListener('click', () => { if (qIndex > 0) { qIndex--; renderQuestion(); } });
$('qNext').addEventListener('click', async () => {
  const cfg = window.FEATURE_CONFIG;
  if (qIndex < cfg.length - 1) { qIndex++; renderQuestion(); return; }
  $('surveyErr').textContent = '';
  try {
    const out = await api('/api/survey', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...answers }),
    });
    renderResult(out.result);
    showOnly('view-result');
  } catch (e) { $('surveyErr').textContent = e.message; }
});

// ---- Result ----
function renderResult(result) {
  const c = result.combined || {};
  $('verdictLevel').textContent = c.level || '—';
  $('verdictExplain').textContent = c.explanation || '';
  const recs = $('verdictRecs');
  recs.replaceChildren(...(c.recommendations || []).map((r) => {
    const li = document.createElement('li');
    li.textContent = r;
    return li;
  }));
  $('rStressAnalysis').textContent = result.stress.analysis || '';
  // charts first (this also writes avg/days into the stat cells, which we then override)
  renderSummary(result.summary, 0, 'resultTrend', 'resultBreakdown', 'rStress', 'rRep');
  $('rStress').style.color = '';
  $('rStress').textContent = result.stress.label;
  $('rRep').style.color = '';
  $('rRep').textContent = `${EMOJI[result.representative]} ${result.representative}`;
  // Highlight the user's cell in the combination table.
  document.querySelectorAll('.rule-table td.active').forEach((td) => td.classList.remove('active'));
  const cell = document.querySelector(`.rule-table td[data-key="${result.stress.label}|${result.representative}"]`);
  if (cell) cell.classList.add('active');
}

// ---- Boot ----
(async function init() {
  try {
    await api('/api/me');      // 200 if a valid session cookie exists
    await loadState();
  } catch (e) {
    showOnly('view-auth');     // not logged in -> show login/register
  }
})();
