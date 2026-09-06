/* Judge demo flow controller. Stateless: nothing is persisted anywhere. */
const $ = (id) => document.getElementById(id);
const show = (id) => $(id).classList.remove('hidden');
const hide = (id) => $(id).classList.add('hidden');
const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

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
      const appErr = new Error(data.message || 'Không nhận diện được cảm xúc.');
      appErr.isAppError = true;
      throw appErr;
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
