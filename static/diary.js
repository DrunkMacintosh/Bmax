const BANDS = {
  positive: { color: '#6fe0b0' },
  attention: { color: '#fb7a8e' },
  mixed: { color: '#f5c451' },
  none: { color: '#6f6452' },
};
const EMOJI = { Happy: '😊', Neutral: '😐', Sad: '😟' };

let userKey = '';
let stream = null;
let facing = 'user';
let capturedBlob = null;
let trendChart = null, breakdownChart = null;

const $ = (id) => document.getElementById(id);
const show = (id) => $(id).classList.remove('hidden');
const hide = (id) => $(id).classList.add('hidden');

if (window.Chart) {
  Chart.defaults.color = '#a89a83';
  Chart.defaults.font.family = "'Be Vietnam Pro', sans-serif";
  Chart.defaults.borderColor = 'rgba(246,239,227,.08)';
}

function replay(el, cls) { el.classList.remove(cls); void el.offsetWidth; el.classList.add(cls); }
function setStageMode(mode) {
  const s = $('stage');
  s.classList.remove('mode-checkin', 'mode-survey', 'mode-result');
  s.classList.add('mode-' + mode);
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

/* ---------- view switching ---------- */
function showAuth() {
  show('view-auth'); hide('stage'); hide('stageHead'); hide('logoutBtn');
  stopCamera();
}
function showStage() {
  hide('view-auth'); show('stage'); show('stageHead'); show('logoutBtn');
}

/* ---------- charts / analysis (left phone) ---------- */
function moodChart(id, existing, trend) {
  if (existing) existing.destroy();
  return new Chart($(id), {
    type: 'line',
    data: { labels: trend.map((p) => p.date.slice(5)),
      datasets: [{ data: trend.map((p) => p.score), borderColor: '#f5b53f',
        backgroundColor: 'rgba(245,181,63,.16)', fill: true, tension: 0.4, pointRadius: 2.5, pointBackgroundColor: '#f5b53f' }] },
    options: { scales: { y: { min: -1, max: 1, ticks: { stepSize: 1 }, grid: { color: 'rgba(246,239,227,.06)' } }, x: { grid: { display: false } } },
      plugins: { legend: { display: false } } },
  });
}
function donutChart(id, existing, breakdown) {
  if (existing) existing.destroy();
  return new Chart($(id), {
    type: 'doughnut',
    data: { labels: ['Happy', 'Neutral', 'Sad'],
      datasets: [{ data: [breakdown.Happy, breakdown.Neutral, breakdown.Sad],
        backgroundColor: ['#6fe0b0', '#f5c451', '#fb7a8e'], borderColor: '#1c1812', borderWidth: 3 }] },
    options: { cutout: '62%', plugins: { legend: { position: 'bottom', labels: { padding: 14, boxWidth: 12 } } } },
  });
}
function renderAnalysis(summary) {
  const rep = summary.representative;
  $('statAvg').textContent = summary.average === null ? '–' : `${EMOJI[rep]} ${rep}`;
  $('statAvg').style.color = BANDS[summary.band].color;
  $('statDays').textContent = summary.days_logged;
  trendChart = moodChart('trendChart', trendChart, summary.trend);
  breakdownChart = donutChart('breakdownChart', breakdownChart, summary.breakdown);
}

function setCountdownDays(days) {
  const b = document.createElement('b');
  b.textContent = days;
  $('countdown').replaceChildren('Còn ', b, ' ngày nữa khảo sát sẽ mở khóa.');
}

/* ---------- stage phases ---------- */
function goToCheckin(payload) {
  userKey = payload.user_key;
  const b = document.createElement('b'); b.textContent = userKey;
  $('checkinHello').replaceChildren('Chào ', b);
  $('stageHead').classList.remove('gone');
  renderAnalysis(payload.summary);
  if (payload.summary.days_logged > 0) setCountdownDays(payload.days_until_survey);
  else $('countdown').textContent = 'Bắt đầu hành trình bằng tấm ảnh đầu tiên hôm nay.';
  hide('surveyPane'); hide('verdictPane'); show('camPane');
  setStageMode('checkin');
  startCamera();
}

// camera → survey: analysis phone drifts away left, main phone shakes & morphs into the survey.
function goToSurvey(summary, animate) {
  stopCamera();
  renderAnalysis(summary);            // keep the left phone's data ready for the pop-back later
  $('stageHead').classList.add('gone');
  hide('camPane'); hide('verdictPane'); show('surveyPane');
  setStageMode('survey');
  startSurvey();
  if (animate) replay($('mainPhone'), 'shake');
  replay($('surveyPane'), 'morph-in');
}

function fillVerdict(result) {
  const c = result.combined || {};
  $('verdictLevel').textContent = c.level || '—';
  $('verdictExplain').textContent = c.explanation || '';
  $('verdictRecs').replaceChildren(...(c.recommendations || []).map((r) => {
    const li = document.createElement('li'); li.textContent = r; return li;
  }));
  $('rStress').textContent = result.stress.label;
  $('rRep').textContent = `${EMOJI[result.representative]} ${result.representative}`;
  $('rStressAnalysis').textContent = result.stress.analysis || '';
  document.querySelectorAll('.rule-table td.active').forEach((td) => td.classList.remove('active'));
  const cell = document.querySelector(`.rule-table td[data-key="${result.stress.label}|${result.representative}"]`);
  if (cell) cell.classList.add('active');
}

// survey → result: analysis phone pops from the middle out to the left; main phone shows the verdict.
function goToResult(result, animate) {
  renderAnalysis(result.summary);
  fillVerdict(result);
  $('stageHead').classList.add('gone');
  hide('camPane'); hide('surveyPane'); show('verdictPane');
  setStageMode('result');
  if (animate) { replay($('leftPhone'), 'pop-left'); replay($('verdictPane'), 'morph-in'); }
}

function renderState(payload) {
  showStage();
  if (payload.state === 'COMPLETE' && payload.result) { goToResult(payload.result, false); return; }
  if (payload.state === 'SURVEY_READY') { goToSurvey(payload.summary, false); return; }
  goToCheckin(payload);
}

async function loadState() {
  const payload = await api('/api/state');
  renderState(payload);
}

/* ---------- camera ---------- */
async function startCamera() {
  resetCapture();
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: facing }, audio: false });
    $('video').srcObject = stream;
    hide('camHint'); show('video');
  } catch (e) { show('camHint'); }
}
function stopCamera() { if (stream) { stream.getTracks().forEach((t) => t.stop()); stream = null; } }
async function flipCamera() { facing = facing === 'user' ? 'environment' : 'user'; stopCamera(); await startCamera(); }

function drawSquare(source, sw, sh, mirror) {
  const size = Math.min(sw, sh);
  const c = $('shot'); c.width = size; c.height = size;
  const ctx = c.getContext('2d');
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  if (mirror) { ctx.translate(size, 0); ctx.scale(-1, 1); }
  ctx.drawImage(source, (sw - size) / 2, (sh - size) / 2, size, size, 0, 0, size, size);
}
function enterPreview() { $('shot').classList.remove('hidden'); hide('video'); hide('camControls'); show('confirmBar'); }
function resetCapture() { capturedBlob = null; hide('shot'); show('video'); show('camControls'); hide('confirmBar'); }
function flash() { const f = $('flash'); f.classList.remove('fire'); void f.offsetWidth; f.classList.add('fire'); }

function captureFromVideo() {
  const v = $('video');
  if (!v.videoWidth) { $('checkinErr').textContent = 'Camera chưa sẵn sàng.'; return; }
  flash();
  drawSquare(v, v.videoWidth, v.videoHeight, true);
  $('shot').toBlob((b) => { capturedBlob = b; }, 'image/jpeg', 0.9);
  enterPreview();
}
function captureFromFile(file) {
  const img = new Image();
  img.onload = () => {
    drawSquare(img, img.naturalWidth, img.naturalHeight, false);
    $('shot').toBlob((b) => { capturedBlob = b; }, 'image/jpeg', 0.9);
    enterPreview();
  };
  img.src = URL.createObjectURL(file);
}
async function sendCheckin() {
  if (!capturedBlob) return;
  $('checkinErr').textContent = '';
  $('sendBtn').disabled = true;
  const form = new FormData();
  form.append('image', capturedBlob, 'checkin.jpg');
  try {
    const out = await api('/api/checkin', { method: 'POST', body: form });
    const pill = $('todayPill');
    pill.replaceChildren();
    const em = document.createElement('span'); em.className = 'em'; em.textContent = EMOJI[out.today.label];
    pill.append(em, ` Hôm nay: ${out.today.label} · ${out.today.confidence}%`);
    show('todayPill');
    setCountdownDays(out.days_until_survey);
    renderAnalysis(out.summary);
    resetCapture();
    if (out.state === 'SURVEY_READY') goToSurvey(out.summary, true);
  } catch (e) { $('checkinErr').textContent = e.message; resetCapture(); }
  finally { $('sendBtn').disabled = false; }
}

/* ---------- auth ---------- */
$('toRegister').addEventListener('click', (e) => { e.preventDefault(); hide('loginForm'); show('registerForm'); });
$('toLogin').addEventListener('click', (e) => { e.preventDefault(); hide('registerForm'); show('loginForm'); });
async function submitAuth(path, userEl, passEl, errEl) {
  $(errEl).textContent = '';
  const username = $(userEl).value.trim();
  const password = $(passEl).value;
  if (!username || !password) { $(errEl).textContent = 'Nhập tên đăng nhập và mật khẩu.'; return; }
  try {
    await api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) });
    await loadState();
  } catch (e) { $(errEl).textContent = e.message; }
}
$('loginBtn').addEventListener('click', () => submitAuth('/api/login', 'loginUser', 'loginPass', 'loginErr'));
$('registerBtn').addEventListener('click', () => submitAuth('/api/register', 'regUser', 'regPass', 'registerErr'));
$('logoutBtn').addEventListener('click', async () => {
  try { await api('/api/logout', { method: 'POST' }); } catch (e) { /* ignore */ }
  userKey = ''; show('loginForm'); hide('registerForm'); showAuth();
});

/* ---------- camera controls ---------- */
$('shutterBtn').addEventListener('click', captureFromVideo);
$('flipBtn').addEventListener('click', flipCamera);
$('galleryBtn').addEventListener('click', () => $('photo').click());
$('photo').addEventListener('change', (e) => { const f = e.target.files[0]; if (f) captureFromFile(f); });
$('retakeBtn').addEventListener('click', resetCapture);
$('sendBtn').addEventListener('click', sendCheckin);

/* ---------- survey ---------- */
let qIndex = 0;
const answers = {};
function startSurvey() { qIndex = 0; renderQuestion(); }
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
  $('qNext').textContent = qIndex === cfg.length - 1 ? 'Xem kết quả' : 'Tiếp';
}
$('qPrev').addEventListener('click', () => { if (qIndex > 0) { qIndex--; renderQuestion(); } });
$('qNext').addEventListener('click', async () => {
  const cfg = window.FEATURE_CONFIG;
  if (qIndex < cfg.length - 1) { qIndex++; renderQuestion(); return; }
  $('surveyErr').textContent = '';
  try {
    const out = await api('/api/survey', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...answers }) });
    goToResult(out.result, true);
  } catch (e) { $('surveyErr').textContent = e.message; }
});

/* ---------- boot ---------- */
(async function init() {
  try { await api('/api/me'); await loadState(); }
  catch (e) { showAuth(); }
})();
