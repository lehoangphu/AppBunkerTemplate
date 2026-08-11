/* Anle front end.
 *
 * The page is a public media wall with an admin-only edit mode layered on top. On load it fetches
 * /anle/config (who am I?), /anle/api/settings (page chrome) and /anle/api/media (the wall), renders
 * the gallery, and — only if the server says the signed-in user is the admin — reveals the editing
 * controls. Every mutating call is still enforced server-side, so the client is purely the UI.
 */
(function () {
  "use strict";

  var root = document.getElementById("an-root");
  if (!root) return;

  var state = {
    isAdmin: false,
    editing: false,
    maxUpload: 32 * 1024 * 1024,
    settings: {},
    media: [],
  };

  var el = {
    wall: document.getElementById("an-wall"),
    empty: document.getElementById("an-empty"),
    emptyText: document.getElementById("an-empty-text"),
    title: document.getElementById("an-title"),
    intro: document.getElementById("an-intro"),
    footName: document.getElementById("an-foot-name"),
    toolbar: document.getElementById("an-toolbar"),
    editToggle: document.getElementById("an-edit-toggle"),
    editTools: document.getElementById("an-edit-tools"),
    layout: document.getElementById("an-layout"),
    columns: document.getElementById("an-columns"),
    columnsOut: document.getElementById("an-columns-out"),
    accent: document.getElementById("an-accent"),
    uploadOpen: document.getElementById("an-upload-open"),
    uploadDialog: document.getElementById("an-upload-dialog"),
    uploadForm: document.getElementById("an-upload-form"),
    uploadMax: document.getElementById("an-upload-max"),
    file: document.getElementById("an-file"),
    uploadTitle: document.getElementById("an-upload-title"),
    uploadCaption: document.getElementById("an-upload-caption"),
    uploadProgress: document.getElementById("an-upload-progress"),
    uploadBar: document.getElementById("an-upload-bar"),
    uploadError: document.getElementById("an-upload-error"),
    uploadCancel: document.getElementById("an-upload-cancel"),
    uploadSubmit: document.getElementById("an-upload-submit"),
    lightbox: document.getElementById("an-lightbox"),
    lightboxStage: document.getElementById("an-lightbox-stage"),
    lightboxClose: document.getElementById("an-lightbox-close"),
  };

  // ── Helpers ────────────────────────────────────────────────────────────────
  function api(path, options) {
    options = options || {};
    options.headers = options.headers || {};
    if (options.json !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(options.json);
      delete options.json;
    }
    return fetch("/anle" + path, options).then(function (res) {
      return res
        .json()
        .catch(function () {
          return {};
        })
        .then(function (body) {
          if (!res.ok) {
            var err = new Error(body.message || res.statusText);
            err.status = res.status;
            throw err;
          }
          return body;
        });
    });
  }

  var toastTimer = null;
  function toast(message) {
    var node = document.createElement("div");
    node.className = "an-toast";
    node.textContent = message;
    document.body.appendChild(node);
    requestAnimationFrame(function () {
      node.classList.add("an-toast-show");
    });
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      node.classList.remove("an-toast-show");
      setTimeout(function () {
        node.remove();
      }, 250);
    }, 2400);
  }

  function esc(text) {
    var div = document.createElement("div");
    div.textContent = text == null ? "" : text;
    return div.innerHTML;
  }

  // ── Rendering ────────────────────────────────────────────────────────────────
  function applySettings() {
    var s = state.settings;
    el.title.textContent = s.title || "Anle";
    el.intro.textContent = s.intro || "";
    el.footName.textContent = s.title || "Anle";
    document.title = (s.title || "Anle") + " — Anle";
    var accent = s.accent || "#7c3aed";
    root.style.setProperty("--an-accent", accent);
    el.wall.dataset.layout = s.layout || "grid";
    var columns = parseInt(s.columns, 10) || 3;
    el.wall.style.setProperty("--an-columns", columns);
    if (state.isAdmin) {
      el.layout.value = s.layout || "grid";
      el.columns.value = columns;
      el.columnsOut.textContent = columns;
      el.accent.value = /^#[0-9a-fA-F]{6}$/.test(accent) ? accent : "#7c3aed";
    }
  }

  function mediaNode(item) {
    if (item.kind === "image") {
      var img = document.createElement("img");
      img.className = "an-media";
      img.loading = "lazy";
      img.alt = item.title || item.sourceName || "image";
      img.src = item.url;
      return img;
    }
    if (item.kind === "video") {
      var video = document.createElement("video");
      video.className = "an-media";
      video.controls = true;
      video.preload = "metadata";
      video.playsInline = true;
      video.src = item.url;
      return video;
    }
    // audio
    var wrap = document.createElement("div");
    wrap.className = "an-media-audio";
    var audio = document.createElement("audio");
    audio.controls = true;
    audio.preload = "metadata";
    audio.src = item.url;
    wrap.appendChild(audio);
    return wrap;
  }

  function card(item) {
    var node = document.createElement("article");
    node.className = "an-card";
    node.dataset.id = item.id;
    node.dataset.kind = item.kind;

    var wrap = document.createElement("div");
    wrap.className = "an-media-wrap";
    wrap.appendChild(mediaNode(item));

    var badge = document.createElement("span");
    badge.className = "an-kind-badge";
    badge.textContent = item.kind;
    wrap.appendChild(badge);

    // Clicking an image or video (when not editing) opens the lightbox. Audio plays in place.
    if (item.kind !== "audio") {
      wrap.addEventListener("click", function () {
        if (state.editing) return;
        openLightbox(item);
      });
    } else {
      wrap.style.cursor = "default";
    }
    node.appendChild(wrap);

    var caption = document.createElement("div");
    caption.className = "an-caption";
    var title = document.createElement("p");
    title.className = "an-caption-title";
    title.textContent = item.title || "";
    if (!item.title && !state.editing) title.style.display = "none";
    var text = document.createElement("p");
    text.className = "an-caption-text";
    text.textContent = item.caption || "";
    if (!item.caption && !state.editing) text.style.display = "none";
    caption.appendChild(title);
    caption.appendChild(text);
    node.appendChild(caption);

    // Admin per-card controls.
    var tools = document.createElement("div");
    tools.className = "an-card-tools";
    var saveBtn = document.createElement("button");
    saveBtn.type = "button";
    saveBtn.className = "an-btn";
    saveBtn.textContent = "Save text";
    saveBtn.addEventListener("click", function () {
      saveCaption(item.id, title.textContent, text.textContent);
    });
    var delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "an-btn an-btn-danger";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", function () {
      removeItem(item.id);
    });
    tools.appendChild(saveBtn);
    tools.appendChild(delBtn);
    node.appendChild(tools);

    if (state.editing) {
      title.contentEditable = "true";
      text.contentEditable = "true";
      title.style.display = "";
      text.style.display = "";
      if (!item.title) title.dataset.placeholder = "Title";
      makeDraggable(node);
    }
    return node;
  }

  function renderWall() {
    el.wall.innerHTML = "";
    if (!state.media.length) {
      el.empty.hidden = false;
      el.emptyText.textContent = state.isAdmin
        ? "No media yet — use “Add media” to upload your first image, audio or video."
        : "Nothing here yet.";
    } else {
      el.empty.hidden = true;
      state.media.forEach(function (item) {
        el.wall.appendChild(card(item));
      });
    }
  }

  // ── Lightbox ───────────────────────────────────────────────────────────────
  function openLightbox(item) {
    el.lightboxStage.innerHTML = "";
    var node;
    if (item.kind === "video") {
      node = document.createElement("video");
      node.controls = true;
      node.autoplay = true;
      node.playsInline = true;
    } else {
      node = document.createElement("img");
      node.alt = item.title || "";
    }
    node.src = item.url;
    el.lightboxStage.appendChild(node);
    if (typeof el.lightbox.showModal === "function") el.lightbox.showModal();
  }
  if (el.lightboxClose) {
    el.lightboxClose.addEventListener("click", function () {
      el.lightbox.close();
    });
  }
  if (el.lightbox) {
    el.lightbox.addEventListener("close", function () {
      el.lightboxStage.innerHTML = "";
    });
    el.lightbox.addEventListener("click", function (event) {
      if (event.target === el.lightbox) el.lightbox.close();
    });
  }

  // ── Admin: edit mode ───────────────────────────────────────────────────────
  function setEditing(on) {
    state.editing = on && state.isAdmin;
    root.dataset.mode = state.editing ? "edit" : "view";
    el.editToggle.setAttribute("aria-pressed", state.editing ? "true" : "false");
    el.editToggle.textContent = state.editing ? "Done" : "Edit";
    el.editTools.hidden = !state.editing;
    el.title.contentEditable = state.editing ? "true" : "false";
    el.intro.contentEditable = state.editing ? "true" : "false";
    renderWall();
  }

  function saveText(key, value) {
    var patch = {};
    patch[key] = value;
    api("/api/settings", { method: "PUT", json: patch })
      .then(function (body) {
        state.settings = body.settings || state.settings;
        applySettings();
        toast("Saved");
      })
      .catch(function (err) {
        toast(err.message || "Could not save");
      });
  }

  function saveCaption(id, title, caption) {
    api("/api/media/" + id, {
      method: "PATCH",
      json: { title: title.trim(), caption: caption.trim() },
    })
      .then(function (body) {
        var item = body.item;
        state.media = state.media.map(function (m) {
          return m.id === id ? item : m;
        });
        toast("Saved");
      })
      .catch(function (err) {
        toast(err.message || "Could not save");
      });
  }

  function removeItem(id) {
    if (!window.confirm("Delete this item? This cannot be undone.")) return;
    api("/api/media/" + id, { method: "DELETE" })
      .then(function () {
        state.media = state.media.filter(function (m) {
          return m.id !== id;
        });
        renderWall();
        toast("Deleted");
      })
      .catch(function (err) {
        toast(err.message || "Could not delete");
      });
  }

  // ── Admin: drag to reorder ─────────────────────────────────────────────────
  var dragId = null;
  function makeDraggable(node) {
    node.draggable = true;
    node.addEventListener("dragstart", function (e) {
      dragId = node.dataset.id;
      node.classList.add("an-dragging");
      e.dataTransfer.effectAllowed = "move";
    });
    node.addEventListener("dragend", function () {
      node.classList.remove("an-dragging");
      dragId = null;
      Array.prototype.forEach.call(el.wall.children, function (c) {
        c.classList.remove("an-drop-target");
      });
    });
    node.addEventListener("dragover", function (e) {
      e.preventDefault();
      if (node.dataset.id !== dragId) node.classList.add("an-drop-target");
    });
    node.addEventListener("dragleave", function () {
      node.classList.remove("an-drop-target");
    });
    node.addEventListener("drop", function (e) {
      e.preventDefault();
      node.classList.remove("an-drop-target");
      if (!dragId || node.dataset.id === dragId) return;
      reorder(dragId, node.dataset.id);
    });
  }

  function reorder(sourceId, targetId) {
    var ids = state.media.map(function (m) {
      return m.id;
    });
    var from = ids.indexOf(sourceId);
    var to = ids.indexOf(targetId);
    if (from < 0 || to < 0) return;
    ids.splice(to, 0, ids.splice(from, 1)[0]);
    // Optimistic local reorder, then persist.
    state.media.sort(function (a, b) {
      return ids.indexOf(a.id) - ids.indexOf(b.id);
    });
    renderWall();
    api("/api/media/reorder", { method: "POST", json: { order: ids } })
      .then(function (body) {
        if (body.media) state.media = body.media;
      })
      .catch(function (err) {
        toast(err.message || "Could not reorder");
      });
  }

  // ── Upload ─────────────────────────────────────────────────────────────────
  function openUpload() {
    el.uploadForm.reset();
    el.uploadError.hidden = true;
    el.uploadProgress.hidden = true;
    el.uploadBar.style.width = "0";
    if (typeof el.uploadDialog.showModal === "function") el.uploadDialog.showModal();
  }

  function kindFor(file) {
    if (file.type.indexOf("image/") === 0) return "image";
    if (file.type.indexOf("video/") === 0) return "video";
    if (file.type.indexOf("audio/") === 0) return "audio";
    return "";
  }

  function submitUpload() {
    var file = el.file.files[0];
    el.uploadError.hidden = true;
    if (!file) {
      el.uploadError.textContent = "Choose a file first.";
      el.uploadError.hidden = false;
      return;
    }
    var kind = kindFor(file);
    if (!kind) {
      el.uploadError.textContent = "Only image, audio and video files are supported.";
      el.uploadError.hidden = false;
      return;
    }
    if (file.size > state.maxUpload) {
      el.uploadError.textContent =
        "That file is too large (max " + Math.floor(state.maxUpload / (1024 * 1024)) + " MB).";
      el.uploadError.hidden = false;
      return;
    }

    var form = new FormData();
    form.append("file", file);
    form.append("kind", kind);
    form.append("title", el.uploadTitle.value.trim());
    form.append("caption", el.uploadCaption.value.trim());

    var xhr = new XMLHttpRequest();
    xhr.open("POST", "/anle/api/media");
    el.uploadProgress.hidden = false;
    el.uploadSubmit.disabled = true;
    xhr.upload.onprogress = function (e) {
      if (e.lengthComputable) {
        el.uploadBar.style.width = Math.round((e.loaded / e.total) * 100) + "%";
      }
    };
    xhr.onload = function () {
      el.uploadSubmit.disabled = false;
      var body = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch (_) {}
      if (xhr.status >= 200 && xhr.status < 300 && body.item) {
        state.media.push(body.item);
        renderWall();
        el.uploadDialog.close();
        toast("Uploaded");
      } else {
        el.uploadError.textContent = body.message || "Upload failed.";
        el.uploadError.hidden = false;
        el.uploadProgress.hidden = true;
      }
    };
    xhr.onerror = function () {
      el.uploadSubmit.disabled = false;
      el.uploadError.textContent = "Upload failed — check your connection.";
      el.uploadError.hidden = false;
      el.uploadProgress.hidden = true;
    };
    xhr.send(form);
  }

  // ── Wire admin controls ──────────────────────────────────────────────────────
  function wireAdmin() {
    el.toolbar.hidden = false;

    el.editToggle.addEventListener("click", function () {
      setEditing(!state.editing);
    });

    el.title.addEventListener("blur", function () {
      if (state.editing) saveText("title", el.title.textContent.trim());
    });
    el.intro.addEventListener("blur", function () {
      if (state.editing) saveText("intro", el.intro.textContent.trim());
    });

    el.layout.addEventListener("change", function () {
      state.settings.layout = el.layout.value;
      applySettings();
      saveText("layout", el.layout.value);
    });
    el.columns.addEventListener("input", function () {
      el.columnsOut.textContent = el.columns.value;
      state.settings.columns = el.columns.value;
      el.wall.style.setProperty("--an-columns", el.columns.value);
    });
    el.columns.addEventListener("change", function () {
      saveText("columns", el.columns.value);
    });
    el.accent.addEventListener("input", function () {
      root.style.setProperty("--an-accent", el.accent.value);
    });
    el.accent.addEventListener("change", function () {
      state.settings.accent = el.accent.value;
      saveText("accent", el.accent.value);
    });

    el.uploadOpen.addEventListener("click", openUpload);
    el.uploadCancel.addEventListener("click", function () {
      el.uploadDialog.close();
    });
    el.uploadForm.addEventListener("submit", function (e) {
      e.preventDefault();
      submitUpload();
    });
  }

  // ── Boot ─────────────────────────────────────────────────────────────────────
  function boot() {
    Promise.all([
      api("/config").catch(function () {
        return {};
      }),
      api("/api/settings").catch(function () {
        return { settings: {} };
      }),
      api("/api/media").catch(function () {
        return { media: [] };
      }),
    ]).then(function (results) {
      var config = results[0] || {};
      state.isAdmin = !!config.isAdmin;
      state.maxUpload = config.maxUploadBytes || state.maxUpload;
      state.settings = (results[1] && results[1].settings) || {};
      state.media = (results[2] && results[2].media) || [];

      if (el.uploadMax) el.uploadMax.textContent = Math.floor(state.maxUpload / (1024 * 1024));
      applySettings();
      renderWall();

      if (state.isAdmin) wireAdmin();

      if (config.persists === false && state.isAdmin) {
        toast("Storage is not configured — uploads will not persist.");
      }
    });
  }

  boot();
})();
