(() => {
  "use strict";
  const root = document.querySelector("[data-feedback]");
  if (!root) return;
  const dialog = root.querySelector("[data-feedback-dialog]");
  const form = root.querySelector("[data-feedback-form]");
  const text = root.querySelector("[data-feedback-text]");
  const status = root.querySelector("[data-feedback-status]");
  const preview = root.querySelector("[data-feedback-preview]");
  const filesInput = root.querySelector("[data-feedback-files]");
  const submit = root.querySelector("[data-feedback-submit]");
  const annotate = root.querySelector("[data-feedback-annotate]");
  const csrf = root.dataset.csrfToken;
  const pending = [];
  let element = {};
  let annotations = [];
  const SCREEN_RECORD_MAX_MS = 60_000;
  const VOICE_NOTE_MAX_MS = 10 * 60_000;
  const newIdempotencyKey = () => (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);
  let recording = null;
  let recordingStream = null;
  let recordingTimer = null;
  let recordingKeep = true;
  let lastScreenshot = null;
  let selectionHandler = null;
  let idempotencyKey = newIdempotencyKey();

  const say = (message, error = false) => {
    status.textContent = message;
    status.dataset.error = error ? "true" : "false";
  };
  const addFile = (blob, name, type) => {
    const entry = { file: blob instanceof File ? blob : new File([blob], name, { type }) };
    pending.push(entry.file);
    const item = document.createElement("span");
    item.className = "feedback-chip";
    const label = document.createElement("span");
    const remove = document.createElement("button");
    label.textContent = `${entry.file.name} (${Math.ceil(entry.file.size / 1024)} KB)`;
    remove.type = "button";
    remove.className = "feedback-chip-remove";
    remove.setAttribute("aria-label", `Remove ${entry.file.name}`);
    remove.textContent = "×";
    remove.addEventListener("click", () => {
      const index = pending.indexOf(entry.file);
      if (index >= 0) pending.splice(index, 1);
      if (lastScreenshot?.file === entry.file) {
        lastScreenshot = null;
        annotate.disabled = true;
      }
      item.remove();
    });
    item.append(label, remove);
    preview.appendChild(item);
    entry.item = item;
    entry.label = label;
    entry.replace = (file) => {
      const index = pending.indexOf(entry.file);
      if (index >= 0) pending[index] = file;
      entry.file = file;
    };
    return entry;
  };
  const stopTracks = (stream) => stream && stream.getTracks().forEach((track) => track.stop());
  const clearRecordingTimer = () => {
    if (recordingTimer) window.clearTimeout(recordingTimer);
    recordingTimer = null;
  };
  const stopRecording = (keep = true) => {
    recordingKeep = keep;
    clearRecordingTimer();
    if (recording && recording.state !== "inactive") recording.stop();
    else stopTracks(recordingStream);
  };

  root.querySelectorAll("[data-feedback-open]").forEach((button) => button.addEventListener("click", async () => {
    if (typeof dialog.showModal === "function") dialog.showModal(); else dialog.setAttribute("open", "");
    say("");
    try {
      const response = await fetch("/feedback/config", { credentials: "same-origin" });
      const config = await response.json();
      if (!config.enabled) say("Feedback delivery is not configured yet. Your draft will stay here until it is ready.", true);
      if (!config.media) root.querySelectorAll("[data-feedback-screenshot], [data-feedback-record], [data-feedback-voice], [data-feedback-files]").forEach((control) => { control.disabled = true; });
    } catch (_) { say("Feedback is temporarily unavailable.", true); }
  }));
  root.querySelectorAll("[data-feedback-close]").forEach((button) => button.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("close", () => {
    stopRecording(false);
    if (selectionHandler) document.removeEventListener("click", selectionHandler, true);
    selectionHandler = null;
  });

  filesInput.addEventListener("change", () => {
    Array.from(filesInput.files || []).forEach((file) => addFile(file));
    filesInput.value = "";
  });

  root.querySelector("[data-feedback-screenshot]").addEventListener("click", async () => {
    if (!navigator.mediaDevices?.getDisplayMedia) return say("Screen capture is not supported here.", true);
    let stream;
    try {
      stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false });
      const video = document.createElement("video");
      video.srcObject = stream;
      await video.play();
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth; canvas.height = video.videoHeight;
      canvas.getContext("2d").drawImage(video, 0, 0);
      canvas.toBlob((blob) => {
        if (!blob) return;
        lastScreenshot = addFile(blob, "screenshot.png", "image/png");
        annotate.disabled = false;
      }, "image/png");
      say("Screenshot added. You can annotate it before sending.");
    } catch (_) { say("Screen capture was cancelled; your draft is unchanged.", true); }
    finally { stopTracks(stream); }
  });
  const startRecording = async ({ button, getStream, name, fallbackType, limitMs, startMessage, stopMessage, cancelMessage }) => {
    if (recording) { stopRecording(true); button.textContent = stopMessage; return; }
    if (!window.MediaRecorder) return say(`${name} is not supported here.`, true);
    try {
      recordingStream = await getStream();
      const chunks = [];
      recordingKeep = true;
      recording = new MediaRecorder(recordingStream);
      const recorder = recording;
      recorder.ondataavailable = (event) => event.data.size && chunks.push(event.data);
      recorder.onstop = () => {
        clearRecordingTimer();
        const type = recorder.mimeType || fallbackType;
        stopTracks(recordingStream);
        recording = null;
        recordingStream = null;
        button.textContent = stopMessage;
        if (recordingKeep && chunks.length) addFile(new Blob(chunks, { type }), name, type);
      };
      recordingStream.getTracks().forEach((track) => track.addEventListener("ended", () => stopRecording(true), { once: true }));
      recorder.start();
      recordingTimer = window.setTimeout(() => stopRecording(true), limitMs);
      button.textContent = stopMessage.replace("Stop", "Stop");
      say(startMessage);
    } catch (_) {
      stopTracks(recordingStream);
      recording = null;
      recordingStream = null;
      clearRecordingTimer();
      say(cancelMessage, true);
    }
  };

  root.querySelector("[data-feedback-record]").addEventListener("click", (event) => startRecording({
    button: event.currentTarget,
    getStream: () => navigator.mediaDevices?.getDisplayMedia ? navigator.mediaDevices.getDisplayMedia({ video: true, audio: true }) : Promise.reject(),
    name: "screen-recording.webm",
    fallbackType: "video/webm",
    limitMs: SCREEN_RECORD_MAX_MS,
    startMessage: "Recording… it will stop automatically after 60 seconds.",
    stopMessage: "Stop recording",
    cancelMessage: "Screen recording was cancelled; your draft is unchanged.",
  }));

  root.querySelector("[data-feedback-voice]").addEventListener("click", (event) => startRecording({
    button: event.currentTarget,
    getStream: () => navigator.mediaDevices?.getUserMedia ? navigator.mediaDevices.getUserMedia({ audio: true }) : Promise.reject(),
    name: "voice-note.webm",
    fallbackType: "audio/webm",
    limitMs: VOICE_NOTE_MAX_MS,
    startMessage: "Recording… it will stop automatically after 10 minutes.",
    stopMessage: "Stop voice note",
    cancelMessage: "Microphone access was cancelled; your draft is unchanged.",
  }));

  root.querySelector("[data-feedback-element]").addEventListener("click", () => {
    if (selectionHandler) document.removeEventListener("click", selectionHandler, true);
    say("Click the element you want to describe.");
    selectionHandler = (event) => {
      if (root.contains(event.target)) return;
      event.preventDefault(); event.stopPropagation();
      const target = event.target;
      const rect = target.getBoundingClientRect();
      element = { tag: target.tagName.toLowerCase(), id: (target.id || "").slice(0, 120), classes: String(target.className || "").slice(0, 300), text: String(target.innerText || "").trim().slice(0, 300), rect: { x: Math.round(rect.x), y: Math.round(rect.y), width: Math.round(rect.width), height: Math.round(rect.height) } };
      document.removeEventListener("click", selectionHandler, true);
      selectionHandler = null;
      say(`Selected ${element.tag}${element.id ? `#${element.id}` : ""}.`);
    };
    document.addEventListener("click", selectionHandler, true);
  });

  annotate.addEventListener("click", () => {
    if (!lastScreenshot) return;
    const overlay = document.createElement("div");
    overlay.className = "feedback-annotator";
    overlay.innerHTML = '<div class="feedback-annotator-card"><canvas></canvas><div><button type="button" data-annotation-cancel>Cancel</button><button type="button" data-annotation-save>Save annotation</button></div></div>';
    document.body.appendChild(overlay);
    const canvas = overlay.querySelector("canvas");
    const image = new Image();
    const sourceUrl = URL.createObjectURL(lastScreenshot.file);
    image.onload = () => {
      const scale = Math.min(1, 900 / image.width, 650 / image.height);
      canvas.width = Math.max(1, Math.round(image.width * scale));
      canvas.height = Math.max(1, Math.round(image.height * scale));
      canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
      URL.revokeObjectURL(sourceUrl);
    };
    image.onerror = () => { URL.revokeObjectURL(sourceUrl); overlay.remove(); say("The screenshot could not be opened.", true); };
    image.src = sourceUrl;
    let drawing = false;
    const context = canvas.getContext("2d");
    const point = (event) => { const rect = canvas.getBoundingClientRect(); return { x: (event.clientX - rect.left) * canvas.width / rect.width, y: (event.clientY - rect.top) * canvas.height / rect.height }; };
    canvas.addEventListener("pointerdown", (event) => { drawing = true; canvas.setPointerCapture(event.pointerId); const p = point(event); context.beginPath(); context.moveTo(p.x, p.y); });
    canvas.addEventListener("pointermove", (event) => { if (!drawing) return; const p = point(event); context.lineTo(p.x, p.y); context.strokeStyle = "#e0301e"; context.lineWidth = Math.max(3, canvas.width / 220); context.lineCap = "round"; context.stroke(); });
    canvas.addEventListener("pointerup", () => { drawing = false; });
    overlay.querySelector("[data-annotation-cancel]").addEventListener("click", () => overlay.remove());
    overlay.querySelector("[data-annotation-save]").addEventListener("click", () => {
      canvas.toBlob((blob) => {
        if (!blob) return;
        const replacement = new File([blob], "screenshot-annotated.png", { type: "image/png" });
        lastScreenshot.replace(replacement);
        lastScreenshot.label.textContent = `${replacement.name} (${Math.ceil(replacement.size / 1024)} KB)`;
        annotations = [{ type: "freehand", screenshot: replacement.name }];
        overlay.remove();
        say("Annotated screenshot added.");
      }, "image/png");
    });
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const value = text.value.trim();
    if (!value) return say("Write a little feedback before sending.", true);
    submit.disabled = true;
    const data = { text: value, page_url: `${location.pathname}`, page_title: document.title, element, annotations };
    const body = new FormData();
    body.append("payload", JSON.stringify(data));
    pending.forEach((file) => body.append("media", file, file.name));
    try {
      const response = await fetch("/feedback/submit", { method: "POST", body, credentials: "same-origin", headers: { "X-CSRF-Token": csrf, "Idempotency-Key": idempotencyKey } });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) { say(result.message || "Feedback could not be sent. Your draft is still here.", true); return; }
      say(result.status === "delivery_unknown" ? "Saved; delivery is being reconciled." : "Thanks — feedback sent.");
      text.value = ""; pending.splice(0); preview.replaceChildren(); element = {}; annotations = [];
      lastScreenshot = null; annotate.disabled = true; idempotencyKey = crypto.randomUUID();
      if (result.status === "delivered") setTimeout(() => dialog.close(), 900);
    } catch (_) { say("Feedback could not be sent. Your draft is still here.", true); }
    finally { submit.disabled = false; }
  });
})();
