/* Judge demo flow controller. Stateless: nothing is persisted anywhere. */
const $ = (id) => document.getElementById(id);
const show = (id) => $(id).classList.remove('hidden');
const hide = (id) => $(id).classList.add('hidden');
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

// Shared shape for "this failure has a Vietnamese, judge-safe message" —
// see the try/catch blocks below (sendPhoto, submitSurvey, useSample) for
// why isAppError is what gates showing e.message verbatim.
function appError(message) {
  const err = new Error(message);
  err.isAppError = true;
  return err;
}

const state = {
  route: null,
  day1: null,     // {label, confidence}
  day30: null,    // {label, confidence}
  answers: null,
  stepIndex: 0,
};

/* Each step: a Vietnamese modal, then the panel the judge acts in. */
const STEPS = [
  {
    title: 'Chào mừng đến với MAXA',
    body: 'MAXA là nhật ký cảm xúc 30 ngày. Mỗi ngày bạn chụp một tấm ảnh khuôn mặt, '
        + 'mô hình AI nhận diện cảm xúc, và sau 30 ngày một bài khảo sát sẽ mở khóa để '
        + 'đưa ra kết quả tổng hợp. Bản demo này giúp bạn trải nghiệm toàn bộ hành trình '
        + 'trong vài phút.',
    // No enter: purely informational step. Next click auto-advances (see handler below).
  },
  {
    title: 'Ngày 1 — chụp ảnh đầu tiên',
    body: 'Hãy chụp một tấm ảnh khuôn mặt. Đây là mô hình AI thật đang chạy, không phải '
        + 'kết quả dựng sẵn. Nếu không dùng được camera, bạn có thể chọn một ảnh mẫu.',
    enter: () => startPhoto('day1'),
  },
  {
    title: 'Kết quả ngày 1',
    body: '', // filled at runtime by showPhotoResult
    // No enter: purely informational step. Next click auto-advances (see handler below).
  },
  {
    title: 'Chọn kịch bản tháng',
    body: 'Không ai có thể chờ 30 ngày trong một buổi chấm. Hãy chọn một kịch bản, '
        + 'MAXA sẽ mô phỏng 28 ngày ở giữa cho bạn.',
    enter: () => show('routePicker'),
  },
  {
    title: 'Mô phỏng 28 ngày',
    body: 'MAXA đang mô phỏng 28 ngày ghi nhật ký ở giữa, dựa trên kịch bản bạn đã chọn. '
        + 'Trong ứng dụng thật, đây sẽ là 28 tấm ảnh bạn tự chụp mỗi ngày.',
    enter: () => { show('demoChartPanel'); animateMonth().then(() => goToStep(5)); },
  },
  {
    title: 'Ngày 30 — tấm ảnh cuối cùng',
    body: 'Ngày cuối của hành trình lại là bạn. Hãy chụp thêm một tấm ảnh nữa — '
        + 'mô hình sẽ chạy lần thứ hai.',
    enter: () => startPhoto('day30'),
  },
  {
    title: 'Bài khảo sát',
    body: 'Sau 30 ngày, bài khảo sát 20 câu sẽ mở khóa. MAXA đang tự điền các câu trả lời '
        + 'khớp với kịch bản bạn chọn — bạn có thể kéo bất kỳ thanh trượt nào để thay đổi, '
        + 'rồi bấm gửi.',
    enter: () => { show('demoSurvey'); renderSurvey(); animateSurveyFill(); },
  },
  {
    title: 'Kết quả tổng hợp',
    body: 'MAXA kết hợp lịch sử cảm xúc 30 ngày với mức stress từ khảo sát để đưa ra '
        + 'kết luận cuối cùng.',
    enter: () => { show('demoVerdict'); },
  },
];

function goToStep(index) {
  state.stepIndex = index;
  const step = STEPS[index];
  if (!step) return;
  $('demoStep').textContent = `Bước ${index + 1} / ${STEPS.length}`;
  $('demoModalTitle').textContent = step.title;
  $('demoModalBody').textContent = step.body;
  show('demoModal');
}

$('demoModalNext').addEventListener('click', () => {
  hide('demoModal');
  const step = STEPS[state.stepIndex];
  // Convention: a step with no `enter` is purely informational, so Next just
  // advances to the following step. A step with `enter` performs an action
  // (e.g. opening the camera or the route picker) and is responsible for
  // advancing the flow itself once that action completes.
  if (step && step.enter) {
    step.enter();
  } else if (step) {
    goToStep(state.stepIndex + 1);
  }
});

/* ---------- photo capture ---------- */
const camera = window.createCamera(
  {
    video: 'demoVideo', hint: 'demoHint', canvas: 'demoShot', controls: 'demoControls',
    confirmBar: 'demoConfirm', flash: 'demoFlash', fileInput: 'demoPhoto',
  },
  { onError: (msg) => { $('demoErr').textContent = msg; } },
);

let pendingSlot = null;

function startPhoto(slot) {
  pendingSlot = slot;
  $('demoErr').textContent = '';
  show('demoCamera');
  renderSamples();
  camera.start();
}

async function sendPhoto() {
  const blob = camera.getBlob();
  if (!blob) return;
  $('demoSend').disabled = true;
  $('demoErr').textContent = '';
  const form = new FormData();
  form.append('image', blob, 'demo.jpg');
  try {
    const resp = await fetch('/predict_emotion', { method: 'POST', body: form });
    const data = await resp.json();
    if (!data.ok) {
      // Server-supplied message is already Vietnamese — mark it so the catch
      // block below knows it is safe to show verbatim.
      throw appError(data.message || 'Không nhận diện được cảm xúc.');
    }
    state[pendingSlot] = { label: data.label, confidence: data.confidence };
    camera.stop();
    hide('demoCamera');
    onPhotoDone(pendingSlot, data);
  } catch (e) {
    // Only a marked application error carries a Vietnamese, user-safe
    // message. Anything else (network failure, non-JSON response, etc.) is
    // a raw runtime/browser error and is very likely in English — never
    // show that to the judge. Keep it in the console for debugging.
    console.error(e);
    $('demoErr').textContent = e.isAppError ? e.message : 'Đã xảy ra lỗi, vui lòng thử lại.';
  } finally {
    $('demoSend').disabled = false;
  }
}

function onPhotoDone(slot, data) {
  if (slot === 'day1') {
    STEPS[2].body = `Mô hình nhận diện: ${data.label} (${data.confidence}%). `
      + 'Lưu ý: chỉ nhãn cảm xúc được lưu lại — tấm ảnh không bao giờ được lưu.';
    goToStep(2);
    return;
  }
  if (slot === 'day30') {
    state.entries = buildEntries();
    goToStep(6);
  }
}

$('demoShutter').addEventListener('click', () => camera.captureFromVideo());
$('demoFlip').addEventListener('click', () => camera.flip());
$('demoGallery').addEventListener('click', () => $('demoPhoto').click());
$('demoPhoto').addEventListener('change', (e) => {
  const f = e.target.files[0];
  if (f) camera.captureFromFile(f);
});
$('demoRetake').addEventListener('click', () => camera.reset());
$('demoSend').addEventListener('click', sendPhoto);

/* ---------- route picking ---------- */
document.querySelectorAll('.demo-route').forEach((btn) => {
  btn.addEventListener('click', () => {
    state.route = btn.dataset.route;
    state.answers = Object.assign({}, window.DEMO_ANSWERS[state.route]);
    hide('routePicker');
    goToStep(4);
  });
});

goToStep(0);

/* ---------- animated month fill ---------- */
const SCORE_FOR_LABEL = { Happy: 1, Neutral: 0, Sad: -1 };
let demoChart = null;

function buildEntries() {
  // 28 simulated days, then the judge's two real photos as days 29 and 30.
  const simulated = window.DEMO_SCENARIOS[state.route].map((e) => ({
    entry_date: e.entry_date, label: e.label,
  }));
  const today = new Date(window.DEMO_TODAY + 'T00:00:00Z');
  const dayBefore = new Date(today.getTime() - 86400000);
  const iso = (d) => d.toISOString().slice(0, 10);
  return simulated.concat([
    { entry_date: iso(dayBefore), label: state.day1.label },
    { entry_date: iso(today), label: state.day30 ? state.day30.label : 'Neutral' },
  ]);
}

function ensureChart() {
  if (demoChart) return demoChart;
  demoChart = new Chart($('demoChart').getContext('2d'), {
    type: 'line',
    data: { labels: [], datasets: [{ data: [], borderColor: '#f5c451', tension: 0.35 }] },
    options: {
      animation: false,
      scales: { y: { min: -1.2, max: 1.2, ticks: { color: '#a89a83' } },
                x: { ticks: { color: '#a89a83', maxTicksLimit: 6 } } },
      plugins: { legend: { display: false } },
    },
  });
  return demoChart;
}

// Holds a teardown for whichever animateMonth() run currently owns the
// interval + skip listener, so a new run can retire the old one before
// touching the shared chart. Deliberately NOT a resolver: cancelling a run
// must never resolve its promise (see animateMonth for why).
let activeFillTeardown = null;

function animateMonth() {
  // Re-entrancy guard: if a previous run is still in flight, tear down its
  // timer and skip listener before starting a new one. We call teardown
  // only — never the old run's resolve — so the old run's promise is left
  // permanently pending. That means its `.then(() => goToStep(5))` (set up
  // by whichever STEPS[4].enter call started it) simply never fires; it
  // cannot fire late and cause a double advance. Only the new run's promise
  // will ever resolve, and it drives its own single goToStep(5).
  if (activeFillTeardown) {
    activeFillTeardown();
    activeFillTeardown = null;
  }

  const chart = ensureChart();
  const days = window.DEMO_SCENARIOS[state.route];
  // Reassigning (not mutating) both arrays is the entire dynamic state of
  // this chart — dataset styling and scale options are static config set
  // once in ensureChart() and never touched per-run — so this is a
  // sufficient full reset before every run, including replays.
  chart.data.labels = [];
  chart.data.datasets[0].data = [];
  chart.update();

  if (reduceMotion) {
    days.forEach((d) => {
      chart.data.labels.push(d.entry_date.slice(5));
      chart.data.datasets[0].data.push(SCORE_FOR_LABEL[d.label]);
    });
    chart.update();
    return Promise.resolve();
  }

  return new Promise((resolve) => {
    let i = 0;
    const stepMs = 3500 / days.length;
    let timer = null;

    const teardown = () => {
      clearInterval(timer);
      $('demoSkipFill').removeEventListener('click', finish);
    };

    const finish = () => {
      teardown();
      activeFillTeardown = null;
      // Draw whatever is left, so a skip lands on the same final chart.
      for (; i < days.length; i += 1) {
        chart.data.labels.push(days[i].entry_date.slice(5));
        chart.data.datasets[0].data.push(SCORE_FOR_LABEL[days[i].label]);
      }
      chart.update();
      resolve();
    };

    activeFillTeardown = teardown;

    timer = setInterval(() => {
      const d = days[i];
      chart.data.labels.push(d.entry_date.slice(5));
      chart.data.datasets[0].data.push(SCORE_FOR_LABEL[d.label]);
      chart.update();
      i += 1;
      if (i >= days.length) finish();
    }, stepMs);

    $('demoSkipFill').addEventListener('click', finish);
  });
}

/* ---------- survey ---------- */
function renderSurvey() {
  const host = $('demoSurvey');
  host.replaceChildren();
  window.FEATURE_CONFIG.forEach((field) => {
    const row = document.createElement('div');
    row.className = 'survey-row';

    const label = document.createElement('label');
    label.setAttribute('for', field.name);
    label.textContent = field.question;

    const input = document.createElement('input');
    input.type = 'range';
    input.id = field.name;
    input.name = field.name;
    input.min = field.min;
    input.max = field.max;
    input.step = field.step;
    input.value = field.min;

    row.append(label, input);
    host.append(row);
  });

  const submit = document.createElement('button');
  submit.id = 'demoSurveySubmit';
  submit.className = 'btn-primary';
  submit.type = 'button';
  // Disabled until animateSurveyFill() finishes filling every slider — see
  // that function for why a mid-fill submit must not be possible.
  submit.disabled = true;
  submit.textContent = 'Gửi khảo sát';
  submit.addEventListener('click', submitSurvey);
  host.append(submit);

  const err = document.createElement('p');
  err.id = 'demoSurveyErr';
  err.className = 'err';
  host.append(err);
}

// Holds a teardown for whichever animateSurveyFill() run currently owns the
// interval, so a new run (re-entry into the survey step) or a replay can
// retire the old one before it touches sliders that may no longer belong to
// it. Mirrors activeFillTeardown for animateMonth() above.
let activeSurveyFillTeardown = null;

function animateSurveyFill() {
  // Re-entrancy guard: cancel any fill still in flight before starting a new
  // one, so a stale interval never keeps writing into the freshly re-rendered
  // q1..q20 sliders of this run.
  if (activeSurveyFillTeardown) {
    activeSurveyFillTeardown();
    activeSurveyFillTeardown = null;
  }

  const fields = window.FEATURE_CONFIG;
  const submit = $('demoSurveySubmit');

  if (reduceMotion) {
    fields.forEach((f) => { $(f.name).value = state.answers[f.name]; });
    // Synchronous fill: nothing to wait on, so the submit button must not be
    // left disabled for these judges.
    if (submit) submit.disabled = false;
    return;
  }

  let i = 0;
  let timer = null;

  const teardown = () => {
    clearInterval(timer);
    activeSurveyFillTeardown = null;
  };

  timer = setInterval(() => {
    const f = fields[i];
    $(f.name).value = state.answers[f.name];
    $(f.name).classList.add('just-filled');
    i += 1;
    if (i >= fields.length) {
      teardown();
      if (submit) submit.disabled = false;
    }
  }, 90);

  activeSurveyFillTeardown = teardown;
}

function collectAnswers() {
  // Read the sliders, not state.answers — the judge may have adjusted them.
  const out = {};
  window.FEATURE_CONFIG.forEach((f) => { out[f.name] = Number($(f.name).value); });
  return out;
}

async function submitSurvey() {
  const btn = $('demoSurveySubmit');
  // #demoSurveyErr lives inside #demoSurvey (rendered fresh by renderSurvey()
  // on every entry/replay), so — unlike #demoErr, which sits inside the
  // hidden #demoCamera section during this step — it is actually visible to
  // the judge while the survey panel is on screen.
  const err = $('demoSurveyErr');
  btn.disabled = true;
  if (err) err.textContent = '';
  try {
    const resp = await fetch('/api/demo/result', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ entries: state.entries, answers: collectAnswers() }),
    });
    const data = await resp.json();
    if (!data.ok) {
      // Server-supplied message is already Vietnamese — mark it so the catch
      // block below knows it is safe to show verbatim (same pattern as
      // sendPhoto above).
      throw appError(data.message || 'Không tính được kết quả.');
    }
    renderVerdict(data);
    hide('demoSurvey');
    goToStep(7);
  } catch (e) {
    // Only a marked application error carries a Vietnamese, user-safe
    // message. Anything else (network failure, non-JSON response, etc.) is
    // a raw runtime/browser error — never show that to the judge.
    console.error(e);
    if (err) err.textContent = e.isAppError ? e.message : 'Đã xảy ra lỗi, vui lòng thử lại.';
  } finally {
    btn.disabled = false;
  }
}

/* ---------- verdict ---------- */
function renderVerdict(data) {
  const host = $('demoVerdictBody');
  host.replaceChildren();

  const level = document.createElement('h2');
  level.textContent = data.combined.level;

  const stress = document.createElement('p');
  stress.textContent = `Mức stress: ${data.stress.label} (${data.stress.confidence}%)`;

  const emotion = document.createElement('p');
  emotion.textContent = `Cảm xúc đại diện 30 ngày: ${data.representative}`;

  const analysis = document.createElement('p');
  analysis.textContent = data.stress.analysis;

  const tips = document.createElement('ul');
  data.stress.recommendations.forEach((text) => {
    const li = document.createElement('li');
    li.textContent = text;
    tips.append(li);
  });

  host.append(level, stress, emotion, analysis, tips);
}

/* ---------- replay ---------- */
$('demoRestart').addEventListener('click', () => {
  // A stale survey-fill interval must be cancelled before state.answers is
  // nulled below — otherwise its next tick reads state.answers[f.name] on
  // null and throws, and since the throw happens before i += 1 and the
  // clearInterval check, it never self-clears and keeps throwing every 90ms.
  if (activeSurveyFillTeardown) {
    activeSurveyFillTeardown();
    activeSurveyFillTeardown = null;
  }
  state.route = null;
  state.day1 = null;
  state.day30 = null;
  state.answers = null;
  state.entries = null;
  if (demoChart) { demoChart.destroy(); demoChart = null; }
  ['demoVerdict', 'demoSurvey', 'demoChartPanel', 'demoCamera', 'routePicker']
    .forEach(hide);
  goToStep(0);
});

/* ---------- sample faces (camera-independent fallback) ---------- */
const SAMPLE_FACES = [
  { file: 'happy.jpg', caption: 'Ảnh mẫu: vui' },
  { file: 'neutral.jpg', caption: 'Ảnh mẫu: bình thường' },
  { file: 'sad.jpg', caption: 'Ảnh mẫu: buồn' },
];

// Re-entrancy guard: a judge double-clicking two thumbnails in quick
// succession must not let the second fetch's result silently overwrite the
// first's preview. Mirrors the disabled-button guard in sendPhoto/
// submitSurvey above, just without a single dedicated trigger element to
// disable. Always released in `finally`, including on error, so a failed
// fetch can never leave the samples permanently unusable.
let sampleInFlight = false;

// `Blob.type` comes only from the response's Content-Type header — it is
// never sniffed from the bytes. A correctly configured static handler sends
// `image/jpeg` for our .jpg samples, but a misconfigured one (or a CDN/proxy
// in front of it) may send `application/octet-stream`, or omit the header
// entirely, for a perfectly valid image. Since the sample faces are the
// fallback for when the camera has already failed, wrongly rejecting a good
// image here leaves the judge with no way to finish the demo at all — worse
// than wrongly accepting a bad one, which just degrades to camera.js's own
// (safe) async error handling. So: accept `image/*` outright; accept a
// missing/generic type only if the filename still looks like an image;
// reject anything positively non-image (e.g. `text/html` from a proxy error
// page) regardless of extension.
const IMAGE_EXT_RE = /\.(jpe?g|png|gif|webp|bmp)$/i;

function isAcceptableSampleBlob(blob, fileName) {
  if (blob.size === 0) return false;
  if (blob.type.startsWith('image/')) return true;
  const isGenericOrMissing = blob.type === '' || blob.type === 'application/octet-stream';
  return isGenericOrMissing && IMAGE_EXT_RE.test(fileName);
}

async function useSample(fileName) {
  if (sampleInFlight) return;
  sampleInFlight = true;
  $('demoErr').textContent = '';
  try {
    const resp = await fetch(`/static/samples/${fileName}`);
    if (!resp.ok) {
      throw appError('Không tải được ảnh mẫu.');
    }
    const blob = await resp.blob();
    // A 200 response is not proof of image data (misconfigured static
    // handler, proxy error page, corrupted committed asset). Validate before
    // handing off to camera.captureFromFile, whose own failure path
    // (Image.onerror inside camera.js) is asynchronous and would NOT be
    // caught by this try/catch — an invalid blob would otherwise be a silent
    // dead click with no preview and no error shown.
    if (!isAcceptableSampleBlob(blob, fileName)) {
      throw appError('Ảnh mẫu bị lỗi, vui lòng thử ảnh khác.');
    }
    camera.captureFromFile(new File([blob], fileName, { type: blob.type }));
  } catch (e) {
    // Only a marked application error carries a Vietnamese, user-safe
    // message. Anything else (network failure, non-JSON response, etc.) is
    // a raw runtime/browser error and is very likely in English — never
    // show that to the judge. Keep it in the console for debugging (same
    // pattern as sendPhoto/submitSurvey above).
    console.error(e);
    $('demoErr').textContent = e.isAppError ? e.message : 'Đã xảy ra lỗi, vui lòng thử lại.';
  } finally {
    sampleInFlight = false;
  }
}

function renderSamples() {
  const host = $('samplePicker');
  host.replaceChildren();
  SAMPLE_FACES.forEach((sample) => {
    const img = document.createElement('img');
    img.src = `/static/samples/${sample.file}`;
    img.alt = sample.caption;
    img.title = sample.caption;
    img.tabIndex = 0;
    // Only offer a sample that actually loaded, so a missing asset degrades
    // to "fewer choices" rather than a broken image.
    img.addEventListener('error', () => {
      // If this thumbnail currently holds keyboard focus, hand focus to a
      // sibling before removing it so focus doesn't strand on document.body.
      if (document.activeElement === img) {
        const sibling = img.nextElementSibling || img.previousElementSibling;
        if (sibling) sibling.focus();
      }
      img.remove();
    });
    img.addEventListener('click', () => useSample(sample.file));
    img.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); useSample(sample.file); }
    });
    host.append(img);
  });
}
