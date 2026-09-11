(() => {
  "use strict";

  const byId = (id) => document.getElementById(`ps-${id}`);
  const app = document.querySelector(".ps-app");
  const base = app.dataset.api;
  const grid = document.querySelector(".ps-grid");
  const dialog = byId("editor");
  const form = byId("edit-form");
  const defaults = new Map(Array.from(grid.children, (button) => [button.dataset.sound, button.cloneNode(true)]));
  let config = null;
  let sounds = [];
  let editing = null;
  let selection = null;
  let managing = false;
  let busy = false;
  let searchController = null;
  let editorGeneration = 0;
  let recordingGeneration = 0;
  let recorder = null;
  let stream = null;
  let recordingTimer = 0;
  let recordingTicker = 0;
  let recordingUrl = null;
  let recordingDraft = null;
  let requestingMicrophone = false;

  const stopAudio = (except = null) => document.dispatchEvent(new CustomEvent("ps-stop-audio", { detail: { except } }));
  const say = (message) => { byId("edit-status").textContent = message; };

  async function api(path, options = {}) {
    const headers = new Headers(options.headers);
    if (options.method && options.method !== "GET") headers.set("X-CSRF-Token", config.csrfToken);
    const response = await fetch(`${base}${path}`, { ...options, headers, cache: "no-store" });
    const data = await response.json().catch(() => {
      throw new Error("The server returned an unreadable response. Please try again.");
    });
    if (!response.ok) {
      if (response.status === 401) {
        byId("add").hidden = true;
        byId("manage").hidden = true;
        byId("retry").hidden = false;
      }
      throw new Error(typeof data.error === "string" ? data.error : "The request failed. Please try again.");
    }
    return data;
  }

  function credit(attribution) {
    const paragraph = document.createElement("p");
    paragraph.className = "ps-credit";
    const source = document.createElement("a");
    source.href = attribution.sourceUrl;
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    source.textContent = attribution.title;
    paragraph.append(source, ` — ${attribution.artist} · `);
    const license = document.createElement("a");
    license.href = attribution.licenseUrl;
    license.target = "_blank";
    license.rel = "noopener noreferrer";
    license.textContent = attribution.license;
    paragraph.append(license);
    return paragraph;
  }

  const BUILTIN_METADATA = {
    fart: { symbol: "PFFT", name: "Fart", hint: "A rude little rumble" },
    break: {
      symbol: "CRASH", name: "Breaking", hint: "Impact, crack and falling shards",
      shards: true,
    },
    horn: { symbol: "HONK", name: "Air horn", hint: "Impossible to ignore" },
    footsteps: { symbol: "STEP", name: "Footsteps", hint: "Someone is coming closer" },
    keys: { symbol: "CLINK", name: "Keys", hint: "A pocketful of metal" },
    phone: { symbol: "BZZT", name: "Phone buzz", hint: "A notification on the table" },
    chair: { symbol: "SCRAPE", name: "Chair scrape", hint: "Furniture shifting nearby" },
  };

  function createBuiltinTile(key) {
    if (defaults.has(key)) return defaults.get(key).cloneNode(true);
    const meta = BUILTIN_METADATA[key] || { symbol: "AUDIO", name: key, hint: "" };
    const button = document.createElement("button");
    button.className = "ps-sound";
    button.type = "button";
    button.dataset.sound = key;
    button.dataset.soundId = key;
    button.setAttribute("aria-label", `Play ${meta.name} sound`);
    if (meta.shards) {
      const glass = document.createElement("span");
      glass.className = "ps-glass";
      glass.setAttribute("aria-hidden", "true");
      const crack = document.createElement("span");
      crack.className = "ps-crack";
      glass.append(crack);
      for (let i = 0; i < 8; i += 1) {
        const shard = document.createElement("i");
        shard.className = "ps-shard";
        glass.append(shard);
      }
      button.append(glass);
    }
    const symbol = document.createElement("span");
    symbol.className = "ps-symbol";
    symbol.setAttribute("aria-hidden", "true");
    symbol.textContent = meta.symbol;
    const name = document.createElement("span");
    name.className = "ps-name";
    name.textContent = meta.name;
    button.append(symbol, name);
    if (meta.hint) {
      const hint = document.createElement("span");
      hint.className = "ps-hint";
      hint.textContent = meta.hint;
      button.append(hint);
    }
    return button;
  }

  function renderBoard() {
    stopAudio();
    grid.replaceChildren();
    for (const sound of sounds) {
      const card = document.createElement("div");
      card.className = "ps-card";
      card.dataset.soundId = sound.id;
      let tile;
      if (sound.kind === "builtin") {
        tile = createBuiltinTile(sound.builtin);
      } else {
        tile = document.createElement("button");
        tile.className = "ps-sound";
        tile.type = "button";
        const icon = document.createElement("span");
        icon.className = "ps-symbol";
        icon.setAttribute("aria-hidden", "true");
        icon.textContent = sound.kind === "recording" ? "REC" : "AUDIO";
        const name = document.createElement("span");
        name.className = "ps-name";
        tile.append(icon, name);
        tile.dataset.audioUrl = sound.audioUrl;
      }
      tile.dataset.soundId = sound.id;
      tile.querySelector(".ps-name").textContent = sound.name;
      tile.setAttribute("aria-label", `Play ${sound.name}`);
      tile.setAttribute("aria-pressed", "false");
      card.append(tile);
      const edit = document.createElement("button");
      edit.type = "button";
      edit.className = "ps-action";
      edit.textContent = "Edit / replace audio";
      edit.setAttribute("aria-label", `Edit ${sound.name}`);
      edit.hidden = !managing;
      edit.addEventListener("click", () => openEditor(sound));
      card.append(edit);
      if (sound.attribution) card.append(credit(sound.attribution));
      grid.append(card);
    }
    byId("empty").hidden = sounds.length !== 0;
    byId("add").disabled = sounds.length >= config.maxSounds;
    byId("account").textContent = `Your private soundboard · ${sounds.length}/${config.maxSounds} sounds`;
  }

  async function loadBoard() {
    byId("retry").hidden = true;
    try {
      config = await api("/config");
      if (!config.authenticated) {
        byId("add").hidden = true;
        byId("manage").hidden = true;
        // A sign-out in another tab must not leave the previous account's board on screen.
        grid.replaceChildren(...Array.from(defaults.values(), (tile) => tile.cloneNode(true)));
        byId("empty").hidden = true;
        stopAudio();
        if (config.authEnabled) {
          const login = document.createElement("a");
          login.href = `/auth/login?next=${encodeURIComponent(base)}`;
          login.target = "_top";
          login.textContent = "Sign in with Google";
          byId("account").replaceChildren(login, " to save your own sounds.");
        } else {
          byId("account").textContent = "Sign-in is not configured. You can still play the default sounds.";
        }
        return;
      }
      if (!config.storageEnabled) throw new Error("Your saved soundboard is unavailable while the database is offline. Default sounds still work.");
      const data = await api("/api/sounds");
      sounds = data.sounds;
      byId("add").hidden = false;
      byId("manage").hidden = false;
      renderBoard();
    } catch (error) {
      byId("account").textContent = error.message;
      byId("add").hidden = true;
      byId("manage").hidden = true;
      byId("retry").hidden = false;
    }
  }

  function updateSave() {
    byId("save").disabled = busy || requestingMicrophone || !!recorder || (!selection && !editing);
  }

  function clearRecordingUrl() {
    const preview = byId("record-preview");
    preview.pause();
    preview.removeAttribute("src");
    preview.load();
    preview.hidden = true;
    if (recordingUrl) URL.revokeObjectURL(recordingUrl);
    recordingUrl = null;
    recordingDraft = null;
  }

  function cancelRecording(preserveDraft = false) {
    const interrupted = recorder || requestingMicrophone;
    recordingGeneration += 1;
    requestingMicrophone = false;
    window.clearTimeout(recordingTimer);
    window.clearInterval(recordingTicker);
    if (recorder && recorder.state !== "inactive") recorder.stop();
    recorder = null;
    if (stream) stream.getTracks().forEach((track) => track.stop());
    stream = null;
    if (!preserveDraft) clearRecordingUrl();
    byId("record").textContent = recordingDraft ? "Record again" : "Start recording";
    byId("record").disabled = false;
    if (interrupted) byId("record-status").textContent = "Recording cancelled. Start a new clip when you are ready.";
  }

  function cleanupEditor() {
    editorGeneration += 1;
    searchController?.abort();
    searchController = null;
    stopAudio();
    byId("results").replaceChildren();
    cancelRecording();
    selection = null;
    editing = null;
  }

  function closeEditor() {
    if (busy) return;
    cleanupEditor();
    dialog.close();
  }

  function sourceTab(recording) {
    stopAudio();
    searchController?.abort();
    searchController = null;
    if (!recording) cancelRecording(true);
    byId("search-panel").hidden = recording;
    byId("record-panel").hidden = !recording;
    byId("internet").setAttribute("aria-pressed", String(!recording));
    byId("record-tab").setAttribute("aria-pressed", String(recording));
    if (recording && recordingDraft) {
      selection = { kind: "recording", blob: recordingDraft };
      byId("results").querySelectorAll('input[type="radio"]').forEach((radio) => { radio.checked = false; });
      byId("selection").textContent = "Your new recording is selected.";
    }
    updateSave();
  }

  function openEditor(sound) {
    cleanupEditor();
    form.reset();
    editing = sound;
    selection = null;
    byId("editor-title").textContent = sound ? "Edit sound" : "Add sound";
    byId("label").value = sound?.name || "";
    byId("query").value = sound?.name || "";
    byId("current").hidden = !sound;
    byId("delete").hidden = !sound;
    byId("results").replaceChildren();
    byId("record-status").textContent = "";
    byId("selection").textContent = sound ? "Current audio will be kept unless you choose a replacement." : "Choose audio before saving.";
    byId("internet").disabled = !config.searchEnabled;
    const supportsRecording = !!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
    byId("record-tab").disabled = !supportsRecording;
    sourceTab(false);
    say(!supportsRecording ? "Recording is unavailable in this browser. You can still choose internet audio." : "");
    dialog.showModal();
    byId("label").focus();
    if (sound && config.searchEnabled) search();
  }

  async function search() {
    const query = (byId("query").value || byId("label").value).trim();
    if (!query) { say("Describe a sound to search for."); byId("query").focus(); return; }
    byId("query").value = query;
    searchController?.abort();
    const controller = new AbortController();
    searchController = controller;
    byId("results").replaceChildren();
    say("Searching Wikimedia Commons...");
    try {
      const data = await api(`/api/search?q=${encodeURIComponent(query)}`, { signal: controller.signal });
      if (controller !== searchController || !dialog.open) return;
      for (const result of data.results) {
        const row = document.createElement("div");
        row.className = "ps-result";
        const label = document.createElement("label");
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "commons-result";
        radio.value = result.commonsTitle;
        radio.checked = selection?.commonsTitle === result.commonsTitle;
        radio.addEventListener("change", () => {
          selection = { kind: "commons", commonsTitle: result.commonsTitle };
          if (!byId("label").value.trim()) byId("label").value = result.name.slice(0, 80);
          byId("selection").textContent = `Selected: ${result.name}`;
          updateSave();
        });
        label.append(radio, result.name);
        const audio = document.createElement("audio");
        audio.controls = true;
        audio.preload = "none";
        audio.src = result.audioUrl;
        audio.setAttribute("aria-label", `Preview ${result.name}`);
        audio.addEventListener("error", () => { say("This preview could not be played. Please choose another result."); });
        row.append(label, audio, credit(result.attribution));
        byId("results").append(row);
      }
      say(data.results.length ? "Preview the results, then select the audio you want." : "No freely licensed audio found. Try a different description, or record it yourself.");
    } catch (error) {
      if (error.name !== "AbortError" && controller === searchController) say(error.message);
    }
  }

  async function startRecording() {
    if (recorder) {
      byId("record").disabled = true;
      if (recorder.state !== "inactive") recorder.stop();
      return;
    }
    stopAudio();
    cancelRecording();
    selection = null;
    byId("results").querySelectorAll('input[type="radio"]').forEach((radio) => { radio.checked = false; });
    byId("selection").textContent = "Record a new clip, then preview it before saving.";
    requestingMicrophone = true;
    byId("record").disabled = true;
    updateSave();
    const generation = recordingGeneration;
    byId("record-status").textContent = "Waiting for microphone permission...";
    try {
      const acquired = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (generation !== recordingGeneration || !dialog.open) {
        acquired.getTracks().forEach((track) => track.stop());
        return;
      }
      stream = acquired;
      const mimeType = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4"]
        .find((type) => MediaRecorder.isTypeSupported(type));
      const active = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      recorder = active;
      let chunks = [];
      let bytes = 0;
      let tooLarge = false;
      let recordingError = false;
      active.addEventListener("dataavailable", (event) => {
        bytes += event.data.size;
        if (bytes > config.maxRecordingBytes) {
          tooLarge = true;
          chunks = [];
          if (active.state !== "inactive") active.stop();
        } else if (!tooLarge) chunks.push(event.data);
      });
      active.addEventListener("error", () => {
        recordingError = true;
        say("Recording failed. Check your microphone and try again.");
        cancelRecording();
        updateSave();
      });
      active.addEventListener("stop", () => {
        acquired.getTracks().forEach((track) => track.stop());
        if (generation !== recordingGeneration) return;
        window.clearTimeout(recordingTimer);
        window.clearInterval(recordingTicker);
        recorder = null;
        stream = null;
        byId("record").textContent = "Record again";
        byId("record").disabled = false;
        if (tooLarge || !bytes || recordingError) {
          byId("record-status").textContent = tooLarge ? "Recording exceeded 5 MB. Please try a shorter clip." : "No audio was recorded. Please try again.";
          updateSave();
          return;
        }
        const blob = new Blob(chunks, { type: active.mimeType || chunks[0]?.type });
        recordingDraft = blob;
        selection = { kind: "recording", blob };
        recordingUrl = URL.createObjectURL(blob);
        byId("record-preview").src = recordingUrl;
        byId("record-preview").hidden = false;
        byId("record-status").textContent = "Recording ready. Preview it before saving.";
        byId("selection").textContent = "Your new recording is selected.";
        updateSave();
      });
      active.start(250);
      const started = Date.now();
      const tick = () => { byId("record-status").textContent = `Recording: ${Math.floor((Date.now() - started) / 1000)} / ${config.maxRecordingSeconds} seconds`; };
      tick();
      recordingTicker = window.setInterval(tick, 250);
      recordingTimer = window.setTimeout(() => { if (active.state !== "inactive") active.stop(); }, config.maxRecordingSeconds * 1000);
      byId("record").textContent = "Stop recording";
      say("");
    } catch (error) {
      if (generation !== recordingGeneration) return;
      cancelRecording();
      byId("record-status").textContent = `Microphone could not start: ${error.message}`;
    } finally {
      if (generation === recordingGeneration) {
        requestingMicrophone = false;
        byId("record").disabled = false;
      }
      updateSave();
    }
  }

  function setBusy(value) {
    busy = value;
    if (value) {
      searchController?.abort();
      searchController = null;
    }
    form.querySelectorAll("button, input").forEach((control) => { control.disabled = value; });
    if (!value) {
      byId("internet").disabled = !config.searchEnabled;
      byId("record-tab").disabled = !(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
    }
    updateSave();
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy || recorder || requestingMicrophone || (!selection && !editing)) return;
    const name = byId("label").value.trim();
    if (!name) { say("Give your sound a name."); return; }
    const generation = editorGeneration;
    const options = { method: editing ? "PATCH" : "POST" };
    if (selection?.kind === "recording") {
      const body = new FormData();
      body.set("name", name);
      body.set("kind", "recording");
      body.set("audio", selection.blob, "recording");
      options.body = body;
    } else {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify({ name, ...selection });
    }
    setBusy(true);
    stopAudio();
    say("Saving sound...");
    try {
      const data = await api(`/api/sounds${editing ? `/${encodeURIComponent(editing.id)}` : ""}`, options);
      if (generation !== editorGeneration) return;
      if (editing) sounds = sounds.map((sound) => sound.id === editing.id ? data.sound : sound);
      else sounds.push(data.sound);
      setBusy(false);
      closeEditor();
      renderBoard();
      byId("status").textContent = `${data.sound.name} saved to your soundboard.`;
    } catch (error) {
      if (generation === editorGeneration) say(error.message);
    } finally {
      if (generation === editorGeneration) setBusy(false);
    }
  });

  byId("delete").addEventListener("click", async () => {
    if (busy || !editing || !window.confirm(`Remove "${editing.name}" from your soundboard?`)) return;
    const generation = editorGeneration;
    cancelRecording();
    setBusy(true);
    try {
      await api(`/api/sounds/${encodeURIComponent(editing.id)}`, { method: "DELETE" });
      if (generation !== editorGeneration) return;
      sounds = sounds.filter((sound) => sound.id !== editing.id);
      setBusy(false);
      closeEditor();
      renderBoard();
      byId("status").textContent = "Sound removed.";
    } catch (error) {
      if (generation === editorGeneration) say(error.message);
    } finally {
      if (generation === editorGeneration) setBusy(false);
    }
  });

  byId("add").addEventListener("click", () => openEditor(null));
  byId("manage").addEventListener("click", () => {
    managing = !managing;
    byId("manage").setAttribute("aria-pressed", String(managing));
    byId("manage").textContent = managing ? "Done editing" : "Edit sounds";
    renderBoard();
  });
  byId("retry").addEventListener("click", loadBoard);
  byId("close").addEventListener("click", closeEditor);
  dialog.addEventListener("cancel", (event) => { event.preventDefault(); closeEditor(); });
  byId("internet").addEventListener("click", () => {
    sourceTab(false);
    if (byId("query").value.trim() || byId("label").value.trim()) search();
  });
  byId("record-tab").addEventListener("click", () => sourceTab(true));
  byId("search").addEventListener("click", search);
  byId("query").addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); search(); }
  });
  byId("record").addEventListener("click", startRecording);
  byId("record-preview").addEventListener("error", () => {
    say("This recording could not be played. Record again, or choose an online sound.");
  });
  document.addEventListener("play", (event) => {
    if (!(event.target instanceof HTMLAudioElement)) return;
    stopAudio(event.target);
  }, true);
  document.addEventListener("ps-stop-audio", (event) => {
    app.querySelectorAll("audio").forEach((audio) => { if (audio !== event.detail?.except) audio.pause(); });
  });
  window.addEventListener("pagehide", cleanupEditor);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      cleanupEditor();
      if (dialog.open) dialog.close();
      if (config) setBusy(false);
      loadBoard();
    }
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      stopAudio();
      if (recorder || requestingMicrophone) {
        cancelRecording();
        byId("record-status").textContent = "Recording cancelled because the page was hidden.";
        updateSave();
      }
    }
  });
  function getItem(el) {
    if (!el || !(el instanceof Element)) return null;
    return el.closest(".ps-grid > .ps-card, .ps-grid > .ps-sound");
  }

  function getGridSoundIds() {
    return Array.from(grid.children).map((child) => {
      const tile = child.matches(".ps-sound") ? child : child.querySelector(".ps-sound");
      return tile ? (tile.dataset.soundId || tile.dataset.sound) : null;
    }).filter(Boolean);
  }

  async function saveReorder() {
    const currentIds = getGridSoundIds();
    if (config && config.authenticated) {
      const idMap = new Map(sounds.map((s) => [s.id, s]));
      const ordered = [];
      for (const id of currentIds) {
        if (idMap.has(id)) ordered.push(idMap.get(id));
      }
      sounds = ordered;
      try {
        await api("/api/sounds/reorder", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ soundIds: sounds.map((s) => s.id) }),
        });
      } catch (_err) {
        byId("status").textContent = "Could not save sound order. Reloading...";
        loadBoard();
      }
    } else {
      try {
        localStorage.setItem("ps-guest-order", JSON.stringify(currentIds));
      } catch (_) {}
    }
  }

  let holdTimer = 0;
  let dragItem = null;
  let dragOriginIndex = -1;
  let isDragging = false;
  let justDragged = false;
  let startX = 0;
  let startY = 0;
  let activePointerId = null;

  grid.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    if (event.target.closest(".ps-action")) return;
    const item = getItem(event.target);
    if (!item) return;

    window.clearTimeout(holdTimer);
    dragItem = item;
    dragOriginIndex = Array.from(grid.children).indexOf(item);
    startX = event.clientX;
    startY = event.clientY;
    isDragging = false;
    activePointerId = event.pointerId;

    holdTimer = window.setTimeout(() => {
      if (!dragItem) return;
      isDragging = true;
      dragItem.classList.add("ps-dragging");
      grid.classList.add("ps-grid-reordering");
      try {
        dragItem.setPointerCapture(activePointerId);
      } catch (_) {}
      if (navigator.vibrate) navigator.vibrate(40);
      const name = dragItem.querySelector(".ps-name")?.textContent || "sound";
      byId("status").textContent = `Dragging ${name}. Drag over another sound to rearrange.`;
    }, 250);
  });

  grid.addEventListener("pointermove", (event) => {
    if (!dragItem) return;
    if (!isDragging) {
      if (Math.hypot(event.clientX - startX, event.clientY - startY) > 8) {
        window.clearTimeout(holdTimer);
        holdTimer = 0;
        dragItem = null;
      }
      return;
    }
    event.preventDefault();
    dragItem.style.pointerEvents = "none";
    const overEl = document.elementFromPoint(event.clientX, event.clientY);
    dragItem.style.pointerEvents = "";

    const targetItem = overEl ? getItem(overEl) : null;
    if (targetItem && targetItem !== dragItem && grid.contains(targetItem)) {
      const children = Array.from(grid.children);
      const fromIndex = children.indexOf(dragItem);
      const toIndex = children.indexOf(targetItem);
      if (fromIndex !== -1 && toIndex !== -1 && fromIndex !== toIndex) {
        if (fromIndex < toIndex) {
          grid.insertBefore(dragItem, targetItem.nextSibling);
        } else {
          grid.insertBefore(dragItem, targetItem);
        }
        if (navigator.vibrate) navigator.vibrate(20);
        const name = dragItem.querySelector(".ps-name")?.textContent || "sound";
        byId("status").textContent = `Moving ${name} to position ${toIndex + 1}.`;
      }
    }
  });

  function finishDrag() {
    window.clearTimeout(holdTimer);
    holdTimer = 0;
    if (isDragging && dragItem) {
      justDragged = true;
      window.setTimeout(() => { justDragged = false; }, 350);
      dragItem.classList.remove("ps-dragging");
      grid.classList.remove("ps-grid-reordering");
      try {
        if (activePointerId !== null) dragItem.releasePointerCapture(activePointerId);
      } catch (_) {}

      const newIndex = Array.from(grid.children).indexOf(dragItem);
      const name = dragItem.querySelector(".ps-name")?.textContent || "sound";
      if (newIndex !== dragOriginIndex && newIndex !== -1) {
        byId("status").textContent = `Moved ${name} to position ${newIndex + 1}.`;
        saveReorder();
      } else {
        byId("status").textContent = "Ready when you are.";
      }
    }
    dragItem = null;
    isDragging = false;
    activePointerId = null;
  }

  grid.addEventListener("pointerup", finishDrag);
  grid.addEventListener("pointercancel", finishDrag);

  grid.addEventListener("click", (event) => {
    if (justDragged) {
      event.preventDefault();
      event.stopPropagation();
      event.stopImmediatePropagation();
    }
  }, true);

  grid.addEventListener("keydown", (event) => {
    if (!event.altKey) return;
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight" &&
        event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
    const tile = event.target.closest(".ps-sound");
    if (!tile) return;
    const item = getItem(tile);
    if (!item) return;
    const children = Array.from(grid.children);
    const index = children.indexOf(item);
    if (index === -1) return;
    event.preventDefault();
    if ((event.key === "ArrowLeft" || event.key === "ArrowUp") && index > 0) {
      grid.insertBefore(item, children[index - 1]);
      tile.focus();
      const name = tile.querySelector(".ps-name")?.textContent || "sound";
      byId("status").textContent = `Moved ${name} to position ${index}.`;
      saveReorder();
    } else if ((event.key === "ArrowRight" || event.key === "ArrowDown") && index < children.length - 1) {
      grid.insertBefore(item, children[index + 1].nextSibling);
      tile.focus();
      const name = tile.querySelector(".ps-name")?.textContent || "sound";
      byId("status").textContent = `Moved ${name} to position ${index + 2}.`;
      saveReorder();
    }
  });

  loadBoard();
})();
