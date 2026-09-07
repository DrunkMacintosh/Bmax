/* Shared camera controller for the diary and the demo.
   No ES modules in this codebase — exposes a global, matching window.FEATURE_CONFIG. */
window.createCamera = function createCamera(ids, options) {
  const opts = options || {};
  const el = (id) => document.getElementById(id);
  const show = (id) => el(id) && el(id).classList.remove('hidden');
  const hide = (id) => el(id) && el(id).classList.add('hidden');

  let stream = null;
  let facing = 'user';
  let blob = null;

  function reset() {
    blob = null;
    hide(ids.canvas);
    show(ids.video);
    show(ids.controls);
    hide(ids.confirmBar);
  }

  async function start() {
    reset();
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing }, audio: false,
      });
      el(ids.video).srcObject = stream;
      hide(ids.hint);
      show(ids.video);
    } catch (e) {
      show(ids.hint);
      if (opts.onError) opts.onError('Không mở được camera.');
    }
  }

  function stop() {
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
  }

  async function flip() {
    facing = facing === 'user' ? 'environment' : 'user';
    stop();
    await start();
  }

  function drawSquare(source, sw, sh, mirror) {
    const size = Math.min(sw, sh);
    const c = el(ids.canvas);
    c.width = size;
    c.height = size;
    const ctx = c.getContext('2d');
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (mirror) { ctx.translate(size, 0); ctx.scale(-1, 1); }
    ctx.drawImage(source, (sw - size) / 2, (sh - size) / 2, size, size, 0, 0, size, size);
  }

  // Shows the frozen canvas immediately (feels responsive) but does NOT
  // reveal the confirm bar yet — that only happens once the blob actually
  // exists, since toBlob() is async and the confirm bar holds the send button.
  function showFrozenPreview() {
    el(ids.canvas).classList.remove('hidden');
    hide(ids.video);
    hide(ids.controls);
    hide(ids.confirmBar);
  }

  function flash() {
    const f = el(ids.flash);
    if (!f) return;
    f.classList.remove('fire');
    void f.offsetWidth;
    f.classList.add('fire');
  }

  function emit() {
    el(ids.canvas).toBlob((b) => {
      if (!b) {
        // toBlob failed — do not strand the user in a preview with a dead
        // send button. Surface an error and drop back to live capture.
        if (opts.onError) opts.onError('Không xử lý được ảnh, vui lòng thử lại.');
        reset();
        return;
      }
      blob = b;
      show(ids.confirmBar);
      if (opts.onCapture) opts.onCapture(b);
    }, 'image/jpeg', 0.9);
  }

  function captureFromVideo() {
    const v = el(ids.video);
    if (!v.videoWidth) {
      if (opts.onError) opts.onError('Camera chưa sẵn sàng.');
      return;
    }
    flash();
    drawSquare(v, v.videoWidth, v.videoHeight, true);
    showFrozenPreview();
    emit();
  }

  function captureFromFile(file) {
    const img = new Image();
    img.onload = () => {
      drawSquare(img, img.naturalWidth, img.naturalHeight, false);
      showFrozenPreview();
      emit();
    };
    img.onerror = () => {
      if (opts.onError) opts.onError('Không đọc được ảnh.');
    };
    img.src = URL.createObjectURL(file);
  }

  return {
    start, stop, flip, reset, captureFromVideo, captureFromFile,
    getBlob: () => blob,
  };
};
