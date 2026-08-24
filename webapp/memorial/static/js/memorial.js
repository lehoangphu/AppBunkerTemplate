/* Memorial — the page a family builds and a visitor watches.
 *
 * Three jobs, in the order they matter:
 *
 *  1. **Play the memorial.** Photographs cross-fade on a timer while the sound plays, and the sound
 *     is normally a reading: when the slideshow starts, a neural voice reads out who this is and
 *     their story. It is asked for on every visit (`requestReading`) and made once per wording, so
 *     it is there whether or not the family ever pressed a button. The one hard
 *     problem here is autoplay: every browser refuses to start audio without a user gesture, and it
 *     refuses *silently* — `play()` returns a promise that rejects and nothing appears on screen. So
 *     the pictures always start (they need no permission), the audio is attempted, and only if that
 *     attempt is refused does the page ask, once, with the "Play with sound" overlay. A memorial
 *     that opened mute with no explanation would look broken to exactly the person least likely to
 *     go hunting for a control.
 *  2. **Let the creator build it.** Everything the owner can do is gated server-side; the controls
 *     here are hidden purely so a visitor is not shown buttons that would 403.
 *  3. **Let anyone leave something.** A tribute is a gesture and/or a few words. Signed in, the name
 *     comes from the account and cannot be typed; signed out, the visitor gives one.
 *
 * Degradation is per capability, never per page: no database and the page says so and still renders;
 * no sign-in and it is read-only; no Speech and the narration button is simply absent.
 */
(function () {
  "use strict";

  var root = document.getElementById("mm-root");
  if (!root) return;

  var TOKEN_MARKS = {
    candle: "\uD83D\uDD6F\uFE0F",
    flower: "\uD83C\uDF37",
    heart: "\uD83E\uDD0D",
    dove: "\uD83D\uDD4A\uFE0F",
    star: "\u2728",
  };

  var state = {
    config: null,
    memorial: null,
    list: [],
    slide: 0,
    playing: true,
    timer: null,
    audioIndex: 0,
    token: "",
    soundBlocked: false,
    share: null, // {id, url, qr} — the answer the server gave for the memorial now on screen
  };

  var el = {};
  [
    "mm-list", "mm-list-empty", "mm-list-note", "mm-new",
    "mm-page", "mm-stage", "mm-slides", "mm-stage-empty", "mm-stage-bar", "mm-stage-count",
    "mm-caption", "mm-dots", "mm-begin", "mm-prev", "mm-next", "mm-playpause", "mm-mute",
    "mm-name", "mm-dates", "mm-headline", "mm-story",
    "mm-owner-tools", "mm-page-note", "mm-edit", "mm-add-photos", "mm-add-audio",
    "mm-narrate", "mm-share", "mm-delete",
    "mm-share-dialog", "mm-share-title", "mm-share-img", "mm-share-loading", "mm-share-url",
    "mm-share-copy", "mm-share-send", "mm-share-close", "mm-share-note",
    "mm-manage", "mm-manage-list",
    "mm-tribute-form", "mm-tribute-list", "mm-tribute-count", "mm-tribute-note",
    "mm-tribute-submit", "mm-author", "mm-author-field", "mm-body",
    "mm-edit-dialog", "mm-edit-form", "mm-edit-title", "mm-edit-error", "mm-edit-cancel",
    "mm-edit-save",
    "mm-f-name", "mm-f-headline", "mm-f-born", "mm-f-died", "mm-f-story", "mm-f-seconds",
    "mm-f-accent",
    "mm-narrate-dialog", "mm-narrate-form", "mm-narrate-error", "mm-narrate-cancel",
    "mm-narrate-go", "mm-f-voice",
    "mm-photo-input", "mm-audio-input", "mm-audio", "mm-missing-text",
  ].forEach(function (id) {
    el[id] = document.getElementById(id);
  });

  // ── Small helpers ─────────────────────────────────────────────────────────────────────────────

  function show(node, visible) {
    if (node) node.hidden = !visible;
  }

  function note(node, text, tone) {
    if (!node) return;
    node.textContent = text || "";
    node.dataset.tone = tone || "";
    show(node, Boolean(text));
  }

  function view(name) {
    root.dataset.view = name;
  }

  function esc(value) {
    var div = document.createElement("div");
    div.textContent = value == null ? "" : String(value);
    return div.innerHTML;
  }

  function api(path, options) {
    return fetch("/memorial" + path, options).then(function (response) {
      return response
        .json()
        .catch(function () {
          return {};
        })
        .then(function (body) {
          if (!response.ok) {
            var error = new Error(body.message || "Something went wrong.");
            error.status = response.status;
            error.code = body.error;
            throw error;
          }
          return body;
        });
    });
  }

  function json(method, path, body) {
    return api(path, {
      method: method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
  }

  function when(iso) {
    if (!iso) return "";
    var date = new Date(iso);
    if (isNaN(date.getTime())) return "";
    return date.toLocaleDateString(undefined, {
      year: "numeric",
      month: "long",
      day: "numeric",
    });
  }

  function lifespan(memorial) {
    if (memorial.born && memorial.died) return memorial.born + " \u2014 " + memorial.died;
    return memorial.born || memorial.died || "";
  }

  // ── The directory ─────────────────────────────────────────────────────────────────────────────

  function renderList(items) {
    state.list = items || [];
    el["mm-list"].innerHTML = state.list
      .map(function (item) {
        var cover = item.coverUrl
          ? '<img class="mm-card-cover" src="' + esc(item.coverUrl) + '" alt="" loading="lazy" />'
          : '<div class="mm-card-cover mm-card-cover-empty" aria-hidden="true">\u2740</div>';
        var meta = [];
        if (item.photoCount) meta.push(item.photoCount + (item.photoCount === 1 ? " photo" : " photos"));
        if (item.hasAudio) meta.push("with sound");
        if (item.tributeCount) meta.push(item.tributeCount + " tribute" + (item.tributeCount === 1 ? "" : "s"));
        return (
          '<a class="mm-card" href="' + esc(item.url) + '">' +
          cover +
          '<div class="mm-card-body">' +
          '<h2 class="mm-card-name">' + esc(item.name) + "</h2>" +
          '<p class="mm-card-dates">' + esc(lifespan(item)) + "</p>" +
          (item.headline ? '<p class="mm-card-headline">' + esc(item.headline) + "</p>" : "") +
          '<p class="mm-card-meta">' + meta.map(esc).join(" \u00b7 ") + "</p>" +
          "</div></a>"
        );
      })
      .join("");
    show(el["mm-list-empty"], state.list.length === 0);
  }

  function loadList() {
    return api("/api/memorials")
      .then(function (body) {
        renderList(body.memorials);
        if (body.persists === false) {
          note(el["mm-list-note"], "Storage is not available, so nothing can be saved right now.", "error");
        }
      })
      .catch(function (error) {
        renderList([]);
        note(el["mm-list-note"], error.message, "error");
      });
  }

  // ── The slideshow ─────────────────────────────────────────────────────────────────────────────

  function photos() {
    return (state.memorial && state.memorial.photos) || [];
  }

  function tracks() {
    // The reading comes first, whatever order the server stored things in. It is appended like any
    // other track (so it is the *last* row), but it is the thing the slideshow is supposed to open
    // with — a memorial that starts with the family's chosen music and never says whose memorial it
    // is has the feature backwards.
    var list = (state.memorial && state.memorial.audio) || [];
    var reading = [];
    var rest = [];
    for (var i = 0; i < list.length; i++) {
      (list[i].narration ? reading : rest).push(list[i]);
    }
    return reading.concat(rest);
  }

  function readingCount() {
    var list = tracks();
    return list.length && list[0].narration ? 1 : 0;
  }

  function renderSlides() {
    var list = photos();
    el["mm-slides"].innerHTML = list
      .map(function (photo, index) {
        return (
          '<div class="mm-slide" data-active="' + (index === 0) + '">' +
          '<img src="' + esc(photo.url) + '" alt="' + esc(photo.caption || "") + '" ' +
          (index < 2 ? "" : 'loading="lazy" ') +
          "/></div>"
        );
      })
      .join("");
    el["mm-dots"].innerHTML = list
      .map(function (_photo, index) {
        return (
          '<button type="button" class="mm-dot" role="tab" data-index="' + index + '" ' +
          'aria-selected="' + (index === 0) + '" aria-label="Photograph ' + (index + 1) + '"></button>'
        );
      })
      .join("");
    show(el["mm-stage-empty"], list.length === 0);
    show(el["mm-stage-bar"], list.length > 0);
    state.slide = 0;
    paint();
  }

  function paint() {
    var list = photos();
    var slides = el["mm-slides"].children;
    for (var i = 0; i < slides.length; i++) {
      slides[i].dataset.active = String(i === state.slide);
    }
    var dots = el["mm-dots"].children;
    for (var d = 0; d < dots.length; d++) {
      dots[d].setAttribute("aria-selected", String(d === state.slide));
    }
    var current = list[state.slide];
    el["mm-caption"].textContent = current ? current.caption || "" : "";
    el["mm-stage-count"].textContent = list.length ? state.slide + 1 + " / " + list.length : "";
  }

  function step(delta) {
    var list = photos();
    if (!list.length) return;
    state.slide = (state.slide + delta + list.length) % list.length;
    paint();
    if (state.playing) schedule();
  }

  function schedule() {
    clearTimeout(state.timer);
    var list = photos();
    if (!state.playing || list.length < 2) return;
    var seconds = (state.memorial && state.memorial.slideSeconds) || 7;
    state.timer = setTimeout(function () {
      step(1);
    }, seconds * 1000);
  }

  function setPlaying(playing) {
    state.playing = playing;
    el["mm-stage"].dataset.state = playing ? "playing" : "paused";
    el["mm-playpause"].textContent = playing ? "\u275a\u275a" : "\u25b6";
    el["mm-playpause"].setAttribute("aria-label", playing ? "Pause slideshow" : "Play slideshow");
    var audio = el["mm-audio"];
    if (playing) {
      schedule();
      if (audio.src && !state.soundBlocked) audio.play().catch(function () {});
    } else {
      clearTimeout(state.timer);
      if (audio.src) audio.pause();
    }
  }

  // ── Sound ─────────────────────────────────────────────────────────────────────────────────────

  function loadTrack(index) {
    var list = tracks();
    var audio = el["mm-audio"];
    if (!list.length) {
      audio.removeAttribute("src");
      show(el["mm-mute"], false);
      return;
    }
    state.audioIndex = ((index % list.length) + list.length) % list.length;
    audio.src = list[state.audioIndex].url;
    // A single generated reading has an end and should be allowed to reach it. Anything else — a
    // piece of music, or a set of recordings — carries on for as long as the photographs do.
    audio.loop = false;
    show(el["mm-mute"], true);
  }

  function nextTrackIndex(current) {
    var list = tracks();
    if (!list.length) return -1;
    var first = readingCount(); // where the family's own tracks begin
    if (current + 1 < list.length) return current + 1;
    // Past the end. The family's tracks loop for as long as the photographs run; **the reading does
    // not**. A eulogy has an end, and starting it over on a visitor who is still looking at the
    // photographs is the one thing looping would guarantee.
    return first < list.length ? first : -1;
  }

  function startSound() {
    var audio = el["mm-audio"];
    if (!tracks().length) return Promise.resolve(false);
    var attempt = audio.play();
    if (!attempt || !attempt.then) return Promise.resolve(true);
    return attempt
      .then(function () {
        state.soundBlocked = false;
        show(el["mm-begin"], false);
        return true;
      })
      .catch(function () {
        // Not an error: the browser is waiting for a gesture. Ask for one, plainly.
        state.soundBlocked = true;
        show(el["mm-begin"], true);
        return false;
      });
  }

  el["mm-audio"].addEventListener("ended", function () {
    var next = nextTrackIndex(state.audioIndex);
    if (next < 0) return; // A reading finished and there is nothing else. Let the photographs run on.
    loadTrack(next);
    el["mm-audio"].play().catch(function () {});
  });

  el["mm-begin"].addEventListener("click", function () {
    state.soundBlocked = false;
    startSound().then(function (ok) {
      if (ok && !state.playing) setPlaying(true);
    });
  });

  el["mm-mute"].addEventListener("click", function () {
    var audio = el["mm-audio"];
    audio.muted = !audio.muted;
    el["mm-mute"].dataset.off = String(audio.muted);
    el["mm-mute"].setAttribute("aria-label", audio.muted ? "Unmute" : "Mute");
  });

  el["mm-prev"].addEventListener("click", function () {
    step(-1);
  });
  el["mm-next"].addEventListener("click", function () {
    step(1);
  });
  el["mm-playpause"].addEventListener("click", function () {
    setPlaying(!state.playing);
  });
  el["mm-dots"].addEventListener("click", function (event) {
    var dot = event.target.closest(".mm-dot");
    if (!dot) return;
    state.slide = Number(dot.dataset.index) || 0;
    paint();
    if (state.playing) schedule();
  });
  // A touch device has no hover, so the control bar would never appear. One tap reveals it.
  el["mm-stage"].addEventListener("touchstart", function () {
    el["mm-stage"].dataset.touched = "true";
  }, { passive: true });

  document.addEventListener("keydown", function (event) {
    if (root.dataset.view !== "page") return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName)) return;
    if (event.key === "ArrowLeft") step(-1);
    else if (event.key === "ArrowRight") step(1);
    else if (event.key === " ") {
      event.preventDefault();
      setPlaying(!state.playing);
    }
  });

  // The slideshow is wall-clock work nobody is watching in a background tab, and a paused-but-still
  // advancing show comes back to a photograph nobody chose. Stop with the tab, resume with it.
  document.addEventListener("visibilitychange", function () {
    if (root.dataset.view !== "page") return;
    if (document.hidden) clearTimeout(state.timer);
    else if (state.playing) schedule();
  });

  // ── The reading that starts the show ──────────────────────────────────────────────────────────
  //
  // Every visit asks the server for the memorial's reading. Nearly always it already exists and the
  // answer is one database row, so this costs a round trip and nothing else. The first visit after a
  // memorial is created or its story is edited is the exception: the server is making the recording,
  // answers 202, and this comes back for it.
  //
  // It is asked for *unconditionally* rather than only when the memorial has no audio, because only
  // the server knows whether the reading it holds still matches the words on the page. Asking is
  // cheap; guessing is how a family edits a story and is read the old one forever.

  var READING_RETRY_MS = 3000;
  var READING_TRIES = 20; // ~1 minute — past a long story, and it gives up rather than hammering

  function adoptReading(item) {
    var list = ((state.memorial && state.memorial.audio) || []).filter(function (track) {
      return !track.narration;
    });
    list.unshift(item);
    state.memorial.audio = list;
    if (state.memorial.canEdit) renderManage();

    // It arrived late, so take over from whatever was filling the silence. The visitor's own
    // choices are kept: a muted player stays muted, and a paused show stays paused.
    loadTrack(0);
    if (state.playing) startSound();
  }

  function requestReading(id, triesLeft) {
    if (!state.config || !state.config.narration) return; // no Speech here; nothing to ask for
    json("POST", "/api/memorials/" + encodeURIComponent(id) + "/narration", {})
      .then(function (result) {
        if (!state.memorial || state.memorial.id !== id) return; // moved on; this is not ours
        if (result.narration) {
          var held = tracks()[0];
          if (held && held.narration && held.id === result.narration.id) return; // already playing it
          adoptReading(result.narration);
          return;
        }
        // 202: another visitor's request is making it right now. Come back for it.
        if (triesLeft > 0) {
          window.setTimeout(function () {
            requestReading(id, triesLeft - 1);
          }, READING_RETRY_MS);
        }
      })
      .catch(function () {
        // Never surfaced. The photographs are the memorial; a reading that could not be made is a
        // quieter page, not a broken one, and the creator still has "Read it aloud" to try again.
      });
  }

  // ── One memorial ──────────────────────────────────────────────────────────────────────────────

  function renderStory(text) {
    var paragraphs = String(text || "")
      .split(/\n{2,}/)
      .map(function (block) {
        return block.trim();
      })
      .filter(Boolean);
    el["mm-story"].innerHTML = paragraphs
      .map(function (block) {
        return "<p>" + esc(block).replace(/\n/g, "<br />") + "</p>";
      })
      .join("");
  }

  function renderMemorial(memorial) {
    state.memorial = memorial;
    // On the document element, not on `#mm-root`: the dialogs are siblings of the page, not
    // descendants of it, so an accent set here is the only one they can inherit. Set on `#mm-root`
    // instead, every primary button inside a dialog renders white on transparent.
    document.documentElement.style.setProperty("--mm-accent", memorial.accent || "#8b6fae");
    document.title = memorial.name + " \u2014 In memory";

    el["mm-name"].textContent = memorial.name;
    el["mm-dates"].textContent = lifespan(memorial);
    el["mm-headline"].textContent = memorial.headline || "";
    renderStory(memorial.story);

    renderSlides();
    loadTrack(0);
    renderTributes(memorial.comments || []);

    show(el["mm-owner-tools"], Boolean(memorial.canEdit));
    show(el["mm-manage"], Boolean(memorial.canEdit));
    show(el["mm-narrate"], Boolean(memorial.canEdit && state.config && state.config.narration));
    if (memorial.canEdit) renderManage();

    view("page");
    setPlaying(true);
    startSound();
    requestReading(memorial.id, READING_TRIES);
  }

  function loadMemorial(id) {
    view("loading");
    return api("/api/memorials/" + encodeURIComponent(id))
      .then(function (body) {
        renderMemorial(body.memorial);
      })
      .catch(function (error) {
        el["mm-missing-text"].textContent =
          error.status === 404 ? "This memorial is no longer here." : error.message;
        view("missing");
      });
  }

  function refreshMemorial() {
    if (!state.memorial) return Promise.resolve();
    var keepSlide = state.slide;
    return api("/api/memorials/" + encodeURIComponent(state.memorial.id)).then(function (body) {
      renderMemorial(body.memorial);
      state.slide = Math.min(keepSlide, Math.max(0, photos().length - 1));
      paint();
    });
  }

  // ── Creator tools ─────────────────────────────────────────────────────────────────────────────

  function openEditor(memorial) {
    var creating = !memorial;
    el["mm-edit-title"].textContent = creating ? "Create a memorial" : "Edit details";
    el["mm-f-name"].value = creating ? "" : memorial.name || "";
    el["mm-f-headline"].value = creating ? "" : memorial.headline || "";
    el["mm-f-born"].value = creating ? "" : memorial.born || "";
    el["mm-f-died"].value = creating ? "" : memorial.died || "";
    el["mm-f-story"].value = creating ? "" : memorial.story || "";
    el["mm-f-seconds"].value = creating ? 7 : memorial.slideSeconds || 7;
    el["mm-f-accent"].value = creating ? "#8b6fae" : memorial.accent || "#8b6fae";
    el["mm-edit-form"].dataset.mode = creating ? "create" : "edit";
    show(el["mm-edit-error"], false);
    el["mm-edit-dialog"].showModal();
  }

  el["mm-new"].addEventListener("click", function () {
    if (!state.config || !state.config.signIn) {
      note(el["mm-list-note"], "Sign-in is not configured here, so memorials cannot be created.", "error");
      return;
    }
    if (!state.config.signedIn) {
      note(el["mm-list-note"], "Sign in with Google (top right) to create a memorial.", "error");
      return;
    }
    openEditor(null);
  });

  el["mm-edit-cancel"].addEventListener("click", function () {
    el["mm-edit-dialog"].close();
  });

  el["mm-edit-form"].addEventListener("submit", function (event) {
    event.preventDefault();
    var payload = {
      name: el["mm-f-name"].value.trim(),
      headline: el["mm-f-headline"].value.trim(),
      born: el["mm-f-born"].value.trim(),
      died: el["mm-f-died"].value.trim(),
      story: el["mm-f-story"].value,
      slideSeconds: Number(el["mm-f-seconds"].value) || 7,
      accent: el["mm-f-accent"].value,
    };
    if (!payload.name) {
      el["mm-edit-error"].textContent = "A name is required.";
      show(el["mm-edit-error"], true);
      return;
    }
    var creating = el["mm-edit-form"].dataset.mode === "create";
    var request = creating
      ? json("POST", "/api/memorials", payload)
      : json("PATCH", "/api/memorials/" + encodeURIComponent(state.memorial.id), payload);

    el["mm-edit-save"].disabled = true;
    request
      .then(function (body) {
        el["mm-edit-dialog"].close();
        if (creating) window.location.href = body.memorial.url;
        else renderMemorial(body.memorial);
      })
      .catch(function (error) {
        el["mm-edit-error"].textContent = error.message;
        show(el["mm-edit-error"], true);
      })
      .then(function () {
        el["mm-edit-save"].disabled = false;
      });
  });

  el["mm-edit"].addEventListener("click", function () {
    openEditor(state.memorial);
  });

  function upload(file, kind) {
    var form = new FormData();
    form.append("file", file);
    form.append("kind", kind);
    return api("/api/memorials/" + encodeURIComponent(state.memorial.id) + "/media", {
      method: "POST",
      body: form,
    });
  }

  function uploadAll(files, kind) {
    var queue = Array.prototype.slice.call(files);
    if (!queue.length) return;
    note(el["mm-page-note"], "Adding " + queue.length + " file" + (queue.length === 1 ? "" : "s") + "\u2026");
    // Sequential on purpose: the App Service runs one worker, and a family selecting thirty photos
    // at once would otherwise open thirty concurrent multi-megabyte requests against it.
    var chain = Promise.resolve();
    var failures = [];
    queue.forEach(function (file) {
      chain = chain.then(function () {
        return upload(file, kind).catch(function (error) {
          failures.push(file.name + ": " + error.message);
        });
      });
    });
    chain
      .then(refreshMemorial)
      .then(function () {
        note(el["mm-page-note"], failures.length ? failures.join(" \u00b7 ") : "", failures.length ? "error" : "");
      });
  }

  el["mm-add-photos"].addEventListener("click", function () {
    el["mm-photo-input"].click();
  });
  el["mm-photo-input"].addEventListener("change", function () {
    uploadAll(this.files, "image");
    this.value = "";
  });
  el["mm-add-audio"].addEventListener("click", function () {
    el["mm-audio-input"].click();
  });
  el["mm-audio-input"].addEventListener("change", function () {
    uploadAll(this.files, "audio");
    this.value = "";
  });

  // ── Sharing ───────────────────────────────────────────────────────────────────────────────────
  //
  // The link and its QR code both come from the server, in one answer, for two reasons that are
  // easy to miss:
  //
  //  * Inside the home launcher this page is in an iframe, so `location.href` is the *launcher's*
  //    URL. A link built here would send people to the app directory instead of to this person.
  //  * The picture and the text have to be the same string. Generating them separately is how a QR
  //    code ends up pointing somewhere the text beside it does not, which nobody can see by looking.
  //
  // The answer is cached per memorial, so reopening the overlay is instant and a second visitor
  // does not re-encode a code that has not changed.

  function shareNote(text, tone) {
    note(el["mm-share-note"], text, tone);
  }

  function fillShare(payload) {
    el["mm-share-img"].src = payload.qr;
    el["mm-share-img"].alt = "QR code linking to " + (payload.name || "this memorial");
    show(el["mm-share-img"], true);
    show(el["mm-share-loading"], false);
    el["mm-share-url"].textContent = payload.url;
    el["mm-share-copy"].disabled = false;
    // navigator.share is the best answer on a phone — it hands the link to whatever the person
    // already uses. It is absent on most desktops, and the launcher's iframe allows `web-share`,
    // so the button is shown only when it will actually work rather than failing on the tap.
    show(el["mm-share-send"], Boolean(navigator.share));
  }

  function openShare() {
    if (!state.memorial) return;
    var id = state.memorial.id;
    shareNote("");
    el["mm-share-title"].textContent = state.memorial.name
      ? "Share " + state.memorial.name + "\u2019s memorial"
      : "Share this memorial";
    el["mm-share-dialog"].showModal();

    if (state.share && state.share.id === id) {
      fillShare(state.share);
      return;
    }
    show(el["mm-share-img"], false);
    show(el["mm-share-loading"], true);
    el["mm-share-url"].textContent = "";
    el["mm-share-copy"].disabled = true;
    show(el["mm-share-send"], false);

    api("/api/memorials/" + encodeURIComponent(id) + "/share")
      .then(function (body) {
        if (!state.memorial || state.memorial.id !== id) return; // moved on while it was loading
        state.share = { id: id, url: body.url, qr: body.qr, name: body.name };
        fillShare(state.share);
      })
      .catch(function (error) {
        show(el["mm-share-loading"], false);
        // Never leave the overlay with nothing to give. The path is known even when the server is
        // not answering, so the reader can still be handed a link they can type or select.
        el["mm-share-url"].textContent = window.location.origin + state.memorial.url;
        el["mm-share-copy"].disabled = false;
        show(el["mm-share-send"], Boolean(navigator.share));
        shareNote("The code could not be made \u2014 " + error.message, "error");
      });
  }

  function shareUrlText() {
    return el["mm-share-url"].textContent || "";
  }

  function copyShareUrl() {
    var url = shareUrlText();
    if (!url) return;

    function fallback() {
      var box = document.createElement("textarea");
      box.value = url;
      // Off-screen rather than hidden: a display:none element cannot be selected, so the copy
      // would quietly do nothing.
      box.setAttribute("readonly", "readonly");
      box.style.position = "fixed";
      box.style.top = "-1000px";
      box.style.opacity = "0";
      document.body.appendChild(box);
      var ok = false;
      try {
        box.select();
        ok = document.execCommand("copy");
      } catch (error) {
        ok = false;
      }
      document.body.removeChild(box);
      shareNote(ok ? "Link copied." : "Copy the link above.", ok ? "" : "error");
    }

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () {
        shareNote("Link copied.");
      }, fallback);
      return;
    }
    fallback();
  }

  el["mm-share"].addEventListener("click", openShare);
  el["mm-share-copy"].addEventListener("click", copyShareUrl);
  el["mm-share-close"].addEventListener("click", function () {
    el["mm-share-dialog"].close();
  });
  el["mm-share-send"].addEventListener("click", function () {
    var url = shareUrlText();
    if (!url || !navigator.share) return;
    navigator
      .share({
        title: state.memorial ? state.memorial.name : "In memory",
        text: state.memorial && state.memorial.headline ? state.memorial.headline : "",
        url: url,
      })
      .catch(function () {
        // Cancelling the share sheet rejects too, so this is not reported as a failure.
      });
  });
  // A tap on the dim area around the card closes it, which is what everyone tries first on a phone.
  // A <dialog>'s backdrop is part of the dialog element itself, so the click lands on the dialog
  // and not on the card inside it — which is exactly the test.
  el["mm-share-dialog"].addEventListener("click", function (event) {
    if (event.target === el["mm-share-dialog"]) el["mm-share-dialog"].close();
  });

  el["mm-delete"].addEventListener("click", function () {
    if (!window.confirm("Delete this memorial, its photographs and every tribute? This cannot be undone.")) {
      return;
    }
    api("/api/memorials/" + encodeURIComponent(state.memorial.id), { method: "DELETE" })
      .then(function () {
        window.location.href = "/memorial";
      })
      .catch(function (error) {
        note(el["mm-page-note"], error.message, "error");
      });
  });

  // ── Narration ─────────────────────────────────────────────────────────────────────────────────

  el["mm-narrate"].addEventListener("click", function () {
    var voices = (state.config && state.config.voices) || [];
    el["mm-f-voice"].innerHTML = voices
      .map(function (voice) {
        return '<option value="' + esc(voice.id) + '">' + esc(voice.label) + "</option>";
      })
      .join("");
    if (state.config && state.config.defaultVoice) el["mm-f-voice"].value = state.config.defaultVoice;
    show(el["mm-narrate-error"], false);
    el["mm-narrate-dialog"].showModal();
  });

  el["mm-narrate-cancel"].addEventListener("click", function () {
    el["mm-narrate-dialog"].close();
  });

  el["mm-narrate-form"].addEventListener("submit", function (event) {
    event.preventDefault();
    el["mm-narrate-go"].disabled = true;
    el["mm-narrate-go"].textContent = "Reading\u2026";
    json("POST", "/api/memorials/" + encodeURIComponent(state.memorial.id) + "/narrate", {
      voice: el["mm-f-voice"].value,
    })
      .then(function () {
        el["mm-narrate-dialog"].close();
        return refreshMemorial();
      })
      .then(function () {
        note(el["mm-page-note"], "The memorial is now read aloud in that voice.");
      })
      .catch(function (error) {
        el["mm-narrate-error"].textContent = error.message;
        show(el["mm-narrate-error"], true);
      })
      .then(function () {
        el["mm-narrate-go"].disabled = false;
        el["mm-narrate-go"].textContent = "Read it";
      });
  });

  // ── Managing photographs and sound ────────────────────────────────────────────────────────────

  function renderManage() {
    var items = photos().concat(tracks());
    el["mm-manage-list"].innerHTML = items
      .map(function (item) {
        var thumb =
          item.kind === "image"
            ? '<img class="mm-manage-thumb" src="' + esc(item.url) + '" alt="" loading="lazy" />'
            : '<div class="mm-manage-audio" aria-hidden="true">\u266a</div>';
        var meta =
          item.kind === "image"
            ? esc(item.sourceName)
            : (item.narration ? "Generated reading" : esc(item.sourceName));
        return (
          '<li class="mm-manage-item" draggable="true" data-id="' + esc(item.id) + '">' +
          '<button type="button" class="mm-manage-drag" aria-label="Reorder">\u2630</button>' +
          thumb +
          '<div class="mm-manage-body">' +
          '<input class="mm-manage-caption" value="' + esc(item.caption || "") + '" ' +
          'placeholder="Add a caption" maxlength="500" data-id="' + esc(item.id) + '" />' +
          '<span class="mm-manage-meta">' + meta + "</span>" +
          "</div>" +
          '<button type="button" class="mm-tribute-remove" data-remove="' + esc(item.id) + '">Remove</button>' +
          "</li>"
        );
      })
      .join("");
  }

  el["mm-manage-list"].addEventListener("change", function (event) {
    var input = event.target.closest(".mm-manage-caption");
    if (!input) return;
    json("PATCH", "/api/media/" + encodeURIComponent(input.dataset.id), { caption: input.value })
      .then(function () {
        return refreshMemorial();
      })
      .catch(function (error) {
        note(el["mm-page-note"], error.message, "error");
      });
  });

  el["mm-manage-list"].addEventListener("click", function (event) {
    var button = event.target.closest("[data-remove]");
    if (!button) return;
    if (!window.confirm("Remove this from the memorial?")) return;
    api("/api/media/" + encodeURIComponent(button.dataset.remove), { method: "DELETE" })
      .then(refreshMemorial)
      .catch(function (error) {
        note(el["mm-page-note"], error.message, "error");
      });
  });

  // Drag to reorder. HTML5 drag-and-drop only, which is enough for the desktop case this is for;
  // the order is sent as the full id list so the server never has to infer a move.
  var dragging = null;
  el["mm-manage-list"].addEventListener("dragstart", function (event) {
    dragging = event.target.closest(".mm-manage-item");
    if (!dragging) return;
    dragging.dataset.dragging = "true";
    event.dataTransfer.effectAllowed = "move";
    // Firefox will not start a drag without data on the transfer.
    event.dataTransfer.setData("text/plain", dragging.dataset.id);
  });
  el["mm-manage-list"].addEventListener("dragover", function (event) {
    if (!dragging) return;
    event.preventDefault();
    var over = event.target.closest(".mm-manage-item");
    if (!over || over === dragging) return;
    var box = over.getBoundingClientRect();
    var after = event.clientY - box.top > box.height / 2;
    over.parentNode.insertBefore(dragging, after ? over.nextSibling : over);
  });
  el["mm-manage-list"].addEventListener("dragend", function () {
    if (!dragging) return;
    delete dragging.dataset.dragging;
    dragging = null;
    var order = Array.prototype.map.call(el["mm-manage-list"].children, function (item) {
      return item.dataset.id;
    });
    json("POST", "/api/memorials/" + encodeURIComponent(state.memorial.id) + "/media/reorder", {
      order: order,
    })
      .then(refreshMemorial)
      .catch(function (error) {
        note(el["mm-page-note"], error.message, "error");
      });
  });

  // ── Tributes ──────────────────────────────────────────────────────────────────────────────────

  function renderTributes(list) {
    var canModerate = Boolean(state.memorial && state.memorial.canEdit);
    el["mm-tribute-count"].textContent = list.length
      ? list.length + (list.length === 1 ? " tribute" : " tributes")
      : "Tributes";
    el["mm-tribute-list"].innerHTML = list
      .map(function (item) {
        var mark = TOKEN_MARKS[item.token] || "\u2740";
        return (
          '<li class="mm-tribute">' +
          '<span class="mm-tribute-mark" aria-hidden="true">' + mark + "</span>" +
          '<div class="mm-tribute-body">' +
          '<span class="mm-tribute-who">' + esc(item.author) + "</span>" +
          '<span class="mm-tribute-when">' + esc(when(item.createdAt)) + "</span>" +
          (item.body ? '<p class="mm-tribute-text">' + esc(item.body) + "</p>" : "") +
          "</div>" +
          (canModerate
            ? '<button type="button" class="mm-tribute-remove" data-tribute="' + esc(item.id) + '">Remove</button>'
            : "") +
          "</li>"
        );
      })
      .join("");
  }

  el["mm-tribute-list"].addEventListener("click", function (event) {
    var button = event.target.closest("[data-tribute]");
    if (!button) return;
    if (!window.confirm("Remove this tribute?")) return;
    api("/api/comments/" + encodeURIComponent(button.dataset.tribute), { method: "DELETE" })
      .then(refreshMemorial)
      .catch(function (error) {
        note(el["mm-tribute-note"], error.message, "error");
      });
  });

  Array.prototype.forEach.call(document.querySelectorAll(".mm-token"), function (button) {
    button.addEventListener("click", function () {
      var chosen = button.dataset.token;
      state.token = state.token === chosen ? "" : chosen;
      Array.prototype.forEach.call(document.querySelectorAll(".mm-token"), function (other) {
        other.setAttribute("aria-pressed", String(other.dataset.token === state.token));
      });
    });
  });

  el["mm-tribute-form"].addEventListener("submit", function (event) {
    event.preventDefault();
    var payload = {
      token: state.token,
      body: el["mm-body"].value.trim(),
      author: el["mm-author"].value.trim(),
    };
    if (!payload.token && !payload.body) {
      note(el["mm-tribute-note"], "Leave a few words, or choose a candle to light.", "error");
      return;
    }
    el["mm-tribute-submit"].disabled = true;
    json("POST", "/api/memorials/" + encodeURIComponent(state.memorial.id) + "/comments", payload)
      .then(function () {
        el["mm-body"].value = "";
        state.token = "";
        Array.prototype.forEach.call(document.querySelectorAll(".mm-token"), function (other) {
          other.setAttribute("aria-pressed", "false");
        });
        note(el["mm-tribute-note"], "Thank you.");
        return api("/api/memorials/" + encodeURIComponent(state.memorial.id) + "/comments");
      })
      .then(function (body) {
        if (body) {
          state.memorial.comments = body.comments;
          renderTributes(body.comments);
        }
      })
      .catch(function (error) {
        note(el["mm-tribute-note"], error.message, "error");
      })
      .then(function () {
        el["mm-tribute-submit"].disabled = false;
      });
  });

  // ── Boot ──────────────────────────────────────────────────────────────────────────────────────

  api("/config")
    .catch(function () {
      return {};
    })
    .then(function (config) {
      state.config = config;
      if (config.signedIn) {
        // A signed-in visitor is named by their account; the server ignores anything typed here, so
        // showing the field would be an invitation to type something that has no effect.
        el["mm-author"].value = config.viewerName || config.viewerEmail || "";
        show(el["mm-author-field"], false);
      }
      if (config.persists === false) {
        note(el["mm-list-note"], "Storage is not available, so nothing can be saved right now.", "error");
      }
      var id = root.dataset.memorialId;
      if (id) return loadMemorial(id);
      view("list");
      return loadList();
    });
})();
