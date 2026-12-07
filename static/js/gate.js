(() => {
  const video = document.querySelector("#preview");
  const camera = document.querySelector("#camera");
  const status = document.querySelector("#scan-status");
  const form = document.querySelector("#scan-form");
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  let stream;
  let timer;
  let submitted = false;
  let generation = 0;

  function stop() {
    generation++;
    clearTimeout(timer);
    if (stream) stream.getTracks().forEach(track => track.stop());
    stream = null;
    video.srcObject = null;
    video.hidden = true;
    camera.disabled = false;
  }

  function read(source, width, height) {
    if (!width || !height || submitted) return false;
    const scale = Math.min(1, 1100 / Math.max(width, height));
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const qr = jsQR(pixels.data, pixels.width, pixels.height);
    if (!qr) return false;
    if (qr.data.length > 128) {
      stop();
      status.textContent = "This image does not contain a Visita pass.";
      return true;
    }
    submitted = true;
    stop();
    form.elements.token.value = qr.data;
    form.requestSubmit();
    return true;
  }

  function nextFrame() {
    if (!stream) return;
    if (video.readyState >= 2 && read(video, video.videoWidth, video.videoHeight)) return;
    timer = setTimeout(nextFrame, 180);
  }

  camera.addEventListener("click", async () => {
    const attempt = ++generation;
    camera.disabled = true;
    try {
      const media = await navigator.mediaDevices.getUserMedia({video: {facingMode: "environment"}});
      if (attempt !== generation) {
        media.getTracks().forEach(track => track.stop());
        return;
      }
      stream = media;
      video.srcObject = stream;
      video.hidden = false;
      await video.play();
      status.textContent = "Hold the pass inside the camera frame.";
      nextFrame();
    } catch {
      if (attempt !== generation) return;
      stop();
      status.textContent = "Camera unavailable. Allow camera access or select a QR image.";
    }
  });

  document.querySelector("#qr-file").addEventListener("change", async event => {
    const file = event.target.files[0];
    if (!file) return;
    stop();
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url;
      await img.decode();
      if (!read(img, img.naturalWidth, img.naturalHeight)) status.textContent = "No QR found. Try a clear image of the whole pass.";
    } catch {
      status.textContent = "Unable to read this image. Try a PNG or JPEG.";
    } finally {
      URL.revokeObjectURL(url);
      event.target.value = "";
    }
  });
  window.addEventListener("pagehide", stop);
})();
