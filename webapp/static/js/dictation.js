/* The platform's voice-to-text engine — one implementation, used by every app that dictates.
 *
 * It is MasterBuilder's "Talk to edit" recogniser, lifted out of `masterbuilder.js` unchanged in
 * behaviour and parameterised over its DOM and its strings. Nothing here is new: every rule below
 * was learned the expensive way in that app, and the whole point of this file is that a second app
 * inherits those lessons instead of rediscovering them.
 *
 * Why it is shared rather than copied: the platform already learned this server-side. Four apps
 * each read `AZURE_SPEECH_KEY` themselves, so one dead resource silently took the voice out of all
 * of them and each reported it as its own local failure — which is what `speech_pool.py` exists to
 * prevent. A browser-side copy per app has the same shape: the AirPods handling, the token refresh
 * and the language identification would be fixed in one app and stay broken in the others.
 *
 * What it does **not** own, deliberately:
 *
 *   * **What the words are for.** The engine hands back a finalised transcript and the dominant
 *     language it was spoken in. MasterBuilder turns that into a task instruction; Fate Reader turns
 *     it into a question. Neither belongs here.
 *   * **The words on the button, or any other copy.** Every string comes from the host app's `text`
 *     function, so an app keeps its own i18n and its own tone.
 *   * **When it may be used.** Capability gating (`/config`) stays with the app, because the reason
 *     a voice control is hidden differs per app.
 *
 * Usage:
 *
 *     const talk = Dictation.create({
 *       sdkUrl: "…/vendor/speech.sdk.bundle-min.js",
 *       tokenUrl: "/app/speech/token",        // POST -> {token, region}
 *       elements: { button, wave, waveBars, transcript, transcriptFinal, transcriptPartial,
 *                   transcriptEmpty, airpods },
 *       text: (key, vars) => "…",             // keys below, all prefixed `talk.`
 *       onStatus: (message, isError) => {},
 *       onListening: (listening) => {},       // label/appearance is the app's business
 *       onFinal: ({ transcript, language }) => {},   // language is "vi" | "en" | ""
 *     });
 *     talk.prepare();                         // once, when the control becomes available
 *     talk.toggle();                          // from the button's click handler
 *
 * Text keys used: talk.prep, talk.listeningStart, talk.listeningStartMic, talk.micSwitched,
 * talk.micSwitchedBack, talk.micIndicator, talk.recognitionStopped, talk.couldNotStart,
 * talk.unavailable, talk.noSpeech, talk.waveAria.
 */
(function (global) {
  "use strict";

  // The Azure Speech authorization token lives ~10 minutes and is minted once, when listening
  // starts. Continuous recognition that outlives it — a long dictation, or even a short one begun a
  // while after the token was minted (the mic-permission prompt, thinking pauses) — is dropped with
  // an authentication error on the SDK's next internal reconnect, which is what broke "Talk to edit"
  // on long (multi-minute) input. Re-mint well before expiry and hand the recognizer the fresh
  // token, so a recording of any length — five minutes and beyond — keeps going.
  const TOKEN_REFRESH_MS = 4 * 60 * 1000; // 4 min, comfortably inside the 10-min token lifetime.

  // The waveform is a **scrolling history**, not a level meter: each bar is one ~71ms slice of the
  // last few seconds of microphone input, oldest on the left and newest on the right, and its height
  // is how loud that slice was. A level meter only answered "is sound arriving right now"; a history
  // shows the shape of what was said, so a user can see their words being captured and can tell a
  // dead microphone (a flat line) from a working one that is simply between words.
  //
  // It is shown for the whole time the microphone is live — from the moment recording starts until
  // it stops — rather than only while speech is detected, so it doubles as proof that recording is
  // still running.
  const WAVE_BAR_COUNT = 56;
  const WAVE_HISTORY_MS = 4000;
  const WAVE_SLOT_MS = WAVE_HISTORY_MS / WAVE_BAR_COUNT; // ~71ms of audio per bar
  // The RMS that fills the strip top to bottom. Normal speech peaks around 0.2–0.3.
  const WAVE_FULL_SCALE_RMS = 0.25;
  // Silence still draws a hairline down the middle, so "live but quiet" never looks like "off".
  const WAVE_MIN_SCALE = 0.04;

  // On a phone the user is very often wearing AirPods, and the mic that should be used is the one in
  // their ears, not the one at the bottom of the handset. Two different things have to happen, and
  // which one applies depends on the platform:
  //
  //   * **iOS/macOS** route audio at the system level. `enumerateDevices` reports a single
  //     "Default"-ish input already *named* after the headset, so there is nothing to switch — the
  //     job is to notice and say so.
  //   * **Android/desktop Chrome** enumerate the headset as its own `audioinput`. The default may
  //     still be the built-in mic, so the job is to pick the headset's `deviceId` explicitly.
  //
  // Both reduce to "find the wireless input, use it if it is selectable, and show it on the button".
  // Device labels are only exposed after microphone permission has been granted, so before the first
  // use there is nothing to detect and the indicator simply stays hidden.
  const WIRELESS_MIC_RE = /airpod|air pod|beats|bluetooth|hands[\s-]?free|headset|headphone|\bbt\b|wireless/i;
  const AIRPODS_RE = /airpod|air pod|beats/i;

  const DEFAULT_LANGUAGES = ["en-US", "vi-VN"];

  function noop() {}

  function create(options) {
    const opts = options || {};
    const els = opts.elements || {};
    const button = els.button || null;
    const wave = els.wave || null;
    const waveBars = els.waveBars || null;
    const transcript = els.transcript || null;
    const transcriptFinal = els.transcriptFinal || null;
    const transcriptPartial = els.transcriptPartial || null;
    const transcriptEmpty = els.transcriptEmpty || null;
    const airpodsIcon = els.airpods || null;

    const tokenUrl = opts.tokenUrl || "";
    const sdkUrl = opts.sdkUrl
      || (button ? button.getAttribute("data-sdk-url") : "")
      || "";
    const languageList = () => {
      const configured = typeof opts.languages === "function" ? opts.languages() : opts.languages;
      return configured && configured.length ? configured : DEFAULT_LANGUAGES;
    };
    const listeningClass = opts.listeningClass || "is-listening";
    const barClass = opts.barClass || "dict-wave-bar";

    const text = typeof opts.text === "function"
      ? opts.text
      : function (key) { return key; };
    const onStatus = typeof opts.onStatus === "function" ? opts.onStatus : noop;
    const onListening = typeof opts.onListening === "function" ? opts.onListening : noop;
    const onFinal = typeof opts.onFinal === "function" ? opts.onFinal : noop;

    const talk = {
      sdk: null,
      recognizer: null,
      listening: false,
      busy: false,
      switching: false,
      chunks: [],
      // The recogniser's in-flight hypothesis for the phrase currently being spoken. It is rewritten
      // on every `recognizing` event and replaced by a finalised chunk on `recognized`, so it is kept
      // apart from `chunks` and never reaches the consumer.
      partial: "",
      langCounts: {},
      refreshTimer: null,
      // The microphone currently in use: {deviceId, label, wireless, airpods}. `deviceId` empty means
      // "whatever the browser calls default", which is what iOS gives us — it routes to the AirPods
      // itself and does not offer them as a separately selectable input.
      mic: null,
      meter: null,
    };

    // Newest sample last, so index order is also left-to-right paint order.
    const waveSamples = new Array(WAVE_BAR_COUNT).fill(0);

    function note(message, isError) {
      onStatus(message || "", !!isError);
    }

    // --- waveform ------------------------------------------------------------------------------

    function createWaveBars() {
      if (!waveBars || waveBars.childElementCount) {
        return;
      }
      for (let i = 0; i < WAVE_BAR_COUNT; i += 1) {
        const bar = document.createElement("span");
        bar.className = barClass;
        // Older slices are dimmer, which is what makes the strip read as scrolling rather than as a
        // row of independent bars. Set once — only the height changes per frame.
        bar.style.opacity = (0.4 + (0.6 * ((i + 1) / WAVE_BAR_COUNT))).toFixed(2);
        waveBars.appendChild(bar);
      }
    }

    function renderWave() {
      if (!waveBars) {
        return;
      }
      const bars = waveBars.children;
      for (let i = 0; i < bars.length; i += 1) {
        const level = waveSamples[i] || 0;
        const scale = Math.max(WAVE_MIN_SCALE, Math.min(1, level));
        bars[i].style.transform = "scaleY(" + scale.toFixed(3) + ")";
      }
    }

    function pushWaveSample(level) {
      waveSamples.shift();
      waveSamples.push(level);
    }

    function resetWaveBars() {
      for (let i = 0; i < waveSamples.length; i += 1) {
        waveSamples[i] = 0;
      }
      renderWave();
    }

    function setWaveVisible(visible) {
      if (!wave || visible === !wave.hidden) {
        return;
      }
      if (visible) {
        wave.hidden = false;
        requestAnimationFrame(function () {
          wave.classList.add("is-visible");
        });
        return;
      }
      wave.classList.remove("is-visible");
      wave.hidden = true;
    }

    // --- live transcript -----------------------------------------------------------------------
    //
    // The waveform answers "is my voice being captured"; it cannot answer "are the right words being
    // heard", which is the question that actually decides whether a dictation is worth finishing.
    // Continuous recognition already emits an interim hypothesis for the phrase in flight
    // (`recognizing`) long before it settles it (`recognized`), so the words can be shown as they are
    // spoken instead of only after the whole dictation is stopped.
    //
    // Deliberately **not** an aria-live region: the interim text is rewritten several times a second,
    // so announcing it would talk over the speaker continuously. The status line beside the button
    // stays the announced surface.
    function renderTranscript() {
      if (!transcript || !transcriptFinal || !transcriptPartial) {
        return;
      }
      const settled = talk.chunks.join(" ");
      const partial = talk.partial || "";
      transcriptFinal.textContent = settled;
      // The gap between the settled text and the hypothesis belongs to the hypothesis, so an empty
      // hypothesis cannot leave a trailing space behind.
      transcriptPartial.textContent = settled && partial ? " " + partial : partial;
      if (transcriptEmpty) {
        transcriptEmpty.hidden = !!(settled || partial);
      }
      // Pin to the newest line. Speech arrives at the end, so a transcript that stayed where the user
      // last left it would show the oldest words while the newest ones scrolled out of sight.
      transcript.scrollTop = transcript.scrollHeight;
    }

    function setTranscriptVisible(visible) {
      if (!transcript) {
        return;
      }
      transcript.hidden = !visible;
      if (visible) {
        renderTranscript();
      }
    }

    function clearTranscript() {
      talk.partial = "";
      if (transcript) {
        if (transcriptFinal) transcriptFinal.textContent = "";
        if (transcriptPartial) transcriptPartial.textContent = "";
        if (transcriptEmpty) transcriptEmpty.hidden = false;
      }
    }

    // --- input level meter ---------------------------------------------------------------------

    function stopMeter() {
      if (talk.meter) {
        if (talk.meter.rafId) {
          cancelAnimationFrame(talk.meter.rafId);
        }
        if (talk.meter.stream) {
          talk.meter.stream.getTracks().forEach(function (track) {
            try { track.stop(); } catch (_e) { /* ignore */ }
          });
        }
        if (talk.meter.source) {
          try { talk.meter.source.disconnect(); } catch (_e) { /* ignore */ }
        }
        if (talk.meter.analyser) {
          try { talk.meter.analyser.disconnect(); } catch (_e) { /* ignore */ }
        }
        if (talk.meter.context) {
          try { talk.meter.context.close(); } catch (_e) { /* ignore */ }
        }
        talk.meter = null;
      }
      setWaveVisible(false);
      resetWaveBars();
    }

    async function startMeter(mic) {
      stopMeter();
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !wave) {
        return;
      }
      const constraints = mic && mic.deviceId
        ? { audio: { deviceId: { exact: mic.deviceId } } }
        : { audio: true };
      let stream = null;
      try {
        stream = await navigator.mediaDevices.getUserMedia(constraints);
      } catch (_e) {
        return;
      }
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) {
        stream.getTracks().forEach(function (track) { track.stop(); });
        return;
      }
      const context = new AudioCtx();
      const source = context.createMediaStreamSource(stream);
      const analyser = context.createAnalyser();
      // A 2048-sample window is ~43ms of audio, so each animation frame sees most of the slice it is
      // measuring. The 256 used by the old level meter covered ~5ms and would have sampled a scrolling
      // history far too sparsely to be a fair picture of what was said.
      analyser.fftSize = 2048;
      source.connect(analyser);
      const data = new Uint8Array(analyser.fftSize);
      const clock = (window.performance && window.performance.now)
        ? function () { return window.performance.now(); }
        : function () { return Date.now(); };
      talk.meter = {
        context: context,
        source: source,
        analyser: analyser,
        data: data,
        stream: stream,
        rafId: 0,
        slotPeak: 0,
        slotEnd: clock() + WAVE_SLOT_MS,
      };
      resetWaveBars();
      setWaveVisible(talk.listening);
      const tick = function () {
        if (!talk.meter || talk.meter.analyser !== analyser) {
          return;
        }
        analyser.getByteTimeDomainData(data);
        let sum = 0;
        for (let i = 0; i < data.length; i += 1) {
          const sample = (data[i] - 128) / 128;
          sum += sample * sample;
        }
        const level = Math.sqrt(sum / data.length) / WAVE_FULL_SCALE_RMS;
        // Keep the loudest reading in the slice rather than whichever frame happens to land on the
        // boundary, so a syllable cannot fall between two frames and vanish from the history.
        talk.meter.slotPeak = Math.max(talk.meter.slotPeak, level);
        const now = clock();
        if (now >= talk.meter.slotEnd) {
          // A backgrounded tab stops firing frames; advance by the real elapsed time so the strip
          // still spans WAVE_HISTORY_MS instead of silently stretching.
          const missed = Math.min(
            WAVE_BAR_COUNT - 1,
            Math.max(0, Math.floor((now - talk.meter.slotEnd) / WAVE_SLOT_MS))
          );
          for (let i = 0; i < missed; i += 1) {
            pushWaveSample(0);
          }
          pushWaveSample(talk.meter.slotPeak);
          talk.meter.slotPeak = 0;
          talk.meter.slotEnd = now + WAVE_SLOT_MS;
          renderWave();
        }
        setWaveVisible(talk.listening);
        talk.meter.rafId = requestAnimationFrame(tick);
      };
      talk.meter.rafId = requestAnimationFrame(tick);
    }

    // --- microphone selection ------------------------------------------------------------------

    // Chrome prefixes its pseudo-devices ("Default - Headset (AirPods)"); the prefix is noise in a
    // tooltip, so strip it.
    function cleanDeviceLabel(label) {
      return (label || "").replace(/^\s*(default|communications)\s*-\s*/i, "").trim();
    }

    // Has the user already granted this site the microphone? Only "granted" counts: "prompt" means a
    // probe would pop the permission dialog unbidden, which is exactly what must not happen on page
    // load. Safari did not implement the microphone permission name until 16, and some browsers throw
    // on an unknown name, so anything other than a clear yes is treated as no.
    async function micPermissionStatus() {
      if (!navigator.permissions || !navigator.permissions.query) {
        return null;
      }
      try {
        return await navigator.permissions.query({ name: "microphone" });
      } catch (_e) {
        return null;
      }
    }

    // Open a capture for a moment so the device list gains its labels, then stop it immediately.
    // Returns the labelled device list, or null if we must not (or could not) look.
    let labelProbe = null;
    function probeDeviceLabels() {
      if (labelProbe) {
        return labelProbe;
      }
      labelProbe = (async function () {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
          return null;
        }
        const status = await micPermissionStatus();
        if (!status || status.state !== "granted") {
          return null;
        }
        let stream = null;
        try {
          stream = await navigator.mediaDevices.getUserMedia({ audio: true });
          return await navigator.mediaDevices.enumerateDevices();
        } catch (_e) {
          return null;
        } finally {
          if (stream) {
            stream.getTracks().forEach(function (track) {
              try { track.stop(); } catch (_e2) { /* ignore */ }
            });
          }
          // One probe per grant is enough for the load-time indicator; a later `devicechange` (which
          // only fires once permission exists) re-reads the list without needing another capture.
          labelProbe = null;
        }
      })();
      return labelProbe;
    }

    // The microphone we would like to listen on, or null when there is no wireless input (or no
    // permission yet, so no labels to look at).
    //
    // `probe` asks for one extra step when the device list comes back unlabelled: open a stream for a
    // moment purely so the labels become readable, then stop it. That is what makes the AirPods
    // indicator correct **on page load**, before the user has pressed anything. Safari (iOS in
    // particular) only exposes device labels while a capture is live — a granted permission is not
    // enough — so without the probe `enumerateDevices()` returns a list of nameless inputs and there is
    // nothing to recognise. It is gated on the permission already being granted, so it can never raise
    // a cold permission prompt on a first visit.
    async function preferredMic(probe) {
      if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) {
        return null;
      }
      let devices = [];
      try {
        devices = await navigator.mediaDevices.enumerateDevices();
      } catch (_e) {
        return null;
      }
      let inputs = devices.filter(function (d) { return d.kind === "audioinput"; });
      if (probe && inputs.length && !inputs.some(function (d) { return d.label; })) {
        const labelled = await probeDeviceLabels();
        if (labelled) {
          inputs = labelled.filter(function (d) { return d.kind === "audioinput"; });
        }
      }
      // No labels at all means permission has never been granted; we cannot tell what is connected.
      if (!inputs.length || !inputs.some(function (d) { return d.label; })) {
        return null;
      }

      function describe(device, deviceId) {
        const label = cleanDeviceLabel(device.label);
        return { deviceId: deviceId, label: label, wireless: true, airpods: AIRPODS_RE.test(label) };
      }

      // If the browser's own default is already the headset (the iOS case, and the desktop case where
      // the user picked it in the OS), leave the selection alone and just report it. Overriding with an
      // explicit deviceId there buys nothing and risks fighting the system route.
      const fallback = inputs.find(function (d) { return d.deviceId === "default"; }) || inputs[0];
      if (fallback && WIRELESS_MIC_RE.test(fallback.label)) {
        return describe(fallback, "");
      }
      const wireless = inputs.find(function (d) {
        return d.deviceId && d.deviceId !== "default" && d.deviceId !== "communications"
          && WIRELESS_MIC_RE.test(d.label);
      });
      return wireless ? describe(wireless, wireless.deviceId) : null;
    }

    // Show (or hide) the headset glyph inside the button.
    function renderMicIndicator(mic) {
      if (!airpodsIcon) {
        return;
      }
      const on = !!(mic && mic.wireless);
      airpodsIcon.hidden = !on;
      airpodsIcon.title = on ? text("talk.micIndicator", { device: mic.label }) : "";
      if (button) {
        if (on) {
          button.setAttribute("aria-label", text("talk.micIndicator", { device: mic.label }));
        } else {
          button.removeAttribute("aria-label");
        }
      }
    }

    // Re-read the device list and reflect it on the button. While a dictation is in progress this also
    // **switches the live recognizer** onto a headset that has just connected, which is the whole point:
    // putting AirPods in mid-sentence should move the microphone without the user touching anything.
    async function refreshMic(probe) {
      const next = await preferredMic(probe);
      const currentId = talk.mic ? talk.mic.deviceId : null;
      const currentWireless = !!(talk.mic && talk.mic.wireless);
      if (!talk.listening) {
        talk.mic = next;
        renderMicIndicator(next);
        return;
      }
      const changed = (!!next !== currentWireless)
        || (next && currentId !== null && next.deviceId !== currentId);
      if (!changed) {
        return;
      }
      await switchMic(next);
    }

    // --- the recogniser ------------------------------------------------------------------------

    function stopTokenRefresh() {
      if (talk.refreshTimer) {
        clearInterval(talk.refreshTimer);
        talk.refreshTimer = null;
      }
    }

    async function mintToken() {
      const response = await fetch(tokenUrl, {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      const body = await response.json().catch(function () { return {}; });
      return { ok: response.ok, body: body || {} };
    }

    // Periodically mint a fresh Speech token and hand it to the live recognizer so its connection
    // never lapses mid-recording. A failed tick is non-fatal — the current token is still valid and
    // the next tick retries before it expires.
    function startTokenRefresh(recognizer) {
      stopTokenRefresh();
      talk.refreshTimer = setInterval(async function () {
        if (talk.recognizer !== recognizer) {
          stopTokenRefresh();
          return;
        }
        try {
          const res = await mintToken();
          if (res.ok && res.body && res.body.token && talk.recognizer === recognizer) {
            recognizer.authorizationToken = res.body.token;
          }
        } catch (_e) {
          /* transient; the still-valid token carries us to the next attempt */
        }
      }, TOKEN_REFRESH_MS);
    }

    function setListening(listening) {
      talk.listening = listening;
      if (button) {
        button.classList.toggle(listeningClass, listening);
        button.setAttribute("aria-pressed", listening ? "true" : "false");
      }
      if (!listening) {
        stopMeter();
      }
      onListening(listening);
    }

    // The Speech SDK is served from our own static folder rather than pulled from a third-party CDN
    // at runtime. jsdelivr's ESM (`+esm`) transform of this package is unreliable and was failing
    // with "Failed to fetch dynamically imported module", which killed the feature. The vendored
    // classic browser bundle is loaded on demand and exposes the SDK as `window.SpeechSDK`.
    async function loadSdk() {
      if (talk.sdk) {
        return talk.sdk;
      }
      // Already present (e.g. a second click)?
      if (window.SpeechSDK) {
        talk.sdk = window.SpeechSDK;
        return talk.sdk;
      }
      if (!sdkUrl) {
        throw new Error("Speech SDK URL is missing.");
      }
      talk.sdk = await new Promise(function (resolve, reject) {
        const existing = document.querySelector('script[data-speech-sdk="1"]');
        if (existing) {
          existing.addEventListener("load", function () {
            window.SpeechSDK ? resolve(window.SpeechSDK) : reject(new Error("Speech SDK failed to initialise."));
          });
          existing.addEventListener("error", function () {
            reject(new Error("Failed to load the Speech SDK."));
          });
          if (window.SpeechSDK) {
            resolve(window.SpeechSDK);
          }
          return;
        }
        const script = document.createElement("script");
        script.src = sdkUrl;
        script.async = true;
        script.setAttribute("data-speech-sdk", "1");
        script.onload = function () {
          window.SpeechSDK ? resolve(window.SpeechSDK) : reject(new Error("Speech SDK failed to initialise."));
        };
        script.onerror = function () {
          reject(new Error("Failed to load the Speech SDK."));
        };
        document.head.appendChild(script);
      });
      return talk.sdk;
    }

    // Ask for microphone permission ourselves rather than letting the SDK do it, because device
    // *labels* — the only way to tell an AirPod from the handset mic — stay blank until permission is
    // granted. The probe stream is released immediately; the SDK opens its own.
    async function primeDeviceLabels() {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        return;
      }
      let stream = null;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      } catch (_e) {
        return; // denied or unavailable — fall back to the default input and let the SDK report.
      }
      try {
        stream.getTracks().forEach(function (track) { track.stop(); });
      } catch (_e) {
        /* nothing to release */
      }
    }

    // Mint a token, build a recognizer on `mic`, and start it. Shared by a fresh start and by a
    // mid-dictation microphone switch, so both paths behave identically; the caller owns `talk.chunks`.
    async function beginRecognition(mic) {
      const tokenRes = await mintToken();
      if (!tokenRes.ok || !tokenRes.body || !tokenRes.body.token) {
        throw new Error((tokenRes.body && tokenRes.body.message) || text("talk.unavailable"));
      }
      const sdk = await loadSdk();
      const config = sdk.SpeechConfig.fromAuthorizationToken(
        tokenRes.body.token,
        tokenRes.body.region
      );
      // Recognise both English and Vietnamese automatically, rather than a single fixed language.
      // Continuous language identification lets the speaker switch between the two mid-dictation;
      // Azure allows up to four candidate languages in this mode and we use two.
      config.setProperty(
        sdk.PropertyId.SpeechServiceConnection_LanguageIdMode,
        "Continuous"
      );
      const autoDetect = sdk.AutoDetectSourceLanguageConfig.fromLanguages(languageList().slice(0, 4));
      // An explicit deviceId is only used when the browser enumerates the headset separately (Android,
      // desktop Chrome). On iOS the system route already points at the AirPods, so the default input
      // *is* them and we must not try to second-guess it.
      const audio = mic && mic.deviceId
        ? sdk.AudioConfig.fromMicrophoneInput(mic.deviceId)
        : sdk.AudioConfig.fromDefaultMicrophoneInput();
      const recognizer = sdk.SpeechRecognizer.FromConfig(config, autoDetect, audio);

      // A microphone switch builds a new recognizer; whatever the old one was part-way through
      // hearing is gone, so its hypothesis must not linger in the transcript.
      talk.partial = "";

      // Interim results: the phrase currently being spoken, rewritten as the recogniser refines it.
      // Shown as the live tail of the transcript and never pushed into `talk.chunks`, so the text
      // handed to the consumer is still only what the service finalised.
      recognizer.recognizing = function (_s, e) {
        if (talk.recognizer && talk.recognizer !== recognizer) {
          return;
        }
        talk.partial = (e.result && e.result.text) || "";
        renderTranscript();
      };

      recognizer.recognized = function (_s, e) {
        if (e.result && e.result.reason === sdk.ResultReason.RecognizedSpeech && e.result.text) {
          talk.chunks.push(e.result.text);
          // Remember which language each chunk was recognised in, weighted by its length, so the
          // consumer can be told the dominant language and answer in it (Vietnamese speech ->
          // a Vietnamese result).
          try {
            const detected = sdk.AutoDetectSourceLanguageResult.fromResult(e.result);
            const detectedLang = detected && detected.language ? detected.language : "";
            if (detectedLang) {
              const weight = e.result.text.length || 1;
              talk.langCounts[detectedLang] = (talk.langCounts[detectedLang] || 0) + weight;
            }
          } catch (_e) {
            /* language identification is best-effort */
          }
          // The phrase just settled, so the hypothesis it came from is now part of `chunks`.
          talk.partial = "";
          renderTranscript();
        }
      };
      recognizer.canceled = function (_s, e) {
        // A switch stops the old recognizer deliberately; that cancellation is not an error to report.
        if (talk.switching || talk.recognizer !== recognizer) {
          return;
        }
        stopTokenRefresh();
        note(text("talk.recognitionStopped") + (e && e.errorDetails ? ": " + e.errorDetails : "."), true);
      };

      await new Promise(function (resolve, reject) {
        recognizer.startContinuousRecognitionAsync(
          function () {
            talk.recognizer = recognizer;
            talk.mic = mic;
            startTokenRefresh(recognizer);
            renderMicIndicator(mic);
            startMeter(mic);
            resolve();
          },
          function (err) {
            reject(new Error(String(err)));
          }
        );
      });
      return recognizer;
    }

    // Move a dictation already in progress onto a different microphone — AirPods connected (or
    // removed) mid-sentence. The transcript so far is kept, so the user loses nothing but the moment
    // it takes to reconnect.
    async function switchMic(next) {
      if (talk.switching || !talk.listening) {
        return;
      }
      talk.switching = true;
      const previous = talk.recognizer;
      try {
        stopTokenRefresh();
        talk.recognizer = null;
        if (previous) {
          await new Promise(function (resolve) {
            previous.stopContinuousRecognitionAsync(
              function () {
                try { previous.close(); } catch (_e) { /* already closed */ }
                resolve();
              },
              function () { resolve(); }
            );
          });
        }
        await beginRecognition(next);
        // The user may have pressed stop while we were reconnecting; if so, the dictation is over and
        // the recognizer we just started must not be left running.
        if (!talk.listening) {
          talk.switching = false;
          await stopRecognition();
          return;
        }
        note(
          next && next.wireless
            ? text("talk.micSwitched", { device: next.label })
            : text("talk.micSwitchedBack"),
          false
        );
      } catch (err) {
        setListening(false);
        renderMicIndicator(null);
        note(text("talk.couldNotStart") + (err && err.message ? err.message : err), true);
      } finally {
        talk.switching = false;
      }
    }

    async function start() {
      if (talk.busy) {
        return;
      }
      talk.busy = true;
      note(text("talk.prep"), false);
      try {
        // Permission first, so the device list carries labels and an AirPod can be told from the
        // handset mic before the recognizer is built.
        await primeDeviceLabels();
        const mic = await preferredMic();
        talk.chunks = [];
        talk.langCounts = {};
        // Show the transcript as soon as the microphone is being prepared, so the panel is already
        // in place when the first words land rather than appearing under the user's eyes mid-sentence.
        clearTranscript();
        setTranscriptVisible(true);
        await beginRecognition(mic);
        setListening(true);
        note(
          mic && mic.wireless
            ? text("talk.listeningStartMic", { device: mic.label })
            : text("talk.listeningStart"),
          false
        );
        talk.busy = false;
      } catch (err) {
        setTranscriptVisible(false);
        clearTranscript();
        note(text("talk.couldNotStart") + (err && err.message ? err.message : err), true);
        talk.busy = false;
      }
    }

    function stopRecognition() {
      stopTokenRefresh();
      return new Promise(function (resolve) {
        const recognizer = talk.recognizer;
        if (!recognizer) {
          resolve();
          return;
        }
        recognizer.stopContinuousRecognitionAsync(
          function () {
            try {
              recognizer.close();
            } catch (_e) {
              /* already closed */
            }
            talk.recognizer = null;
            resolve();
          },
          function () {
            talk.recognizer = null;
            resolve();
          }
        );
      });
    }

    /**
     * Stop listening and hand what was heard to `onFinal`.
     *
     * The transcript panel deliberately keeps showing the captured words — it is not re-rendered
     * from the now-empty `chunks` — so the user can read what was heard while the consumer works on
     * it. `hideTranscript()` / `clearTranscript()` are exposed for the consumer to call once the
     * words have landed somewhere the user can see them.
     */
    async function stop() {
      if (talk.busy) {
        return;
      }
      talk.busy = true;
      setListening(false);
      await stopRecognition();

      const transcript_ = talk.chunks.join(" ").trim();
      talk.chunks = [];
      // Resolve the dominant recognised language (weighted by how much was said in each) so the
      // consumer can answer in the language the speaker used.
      let detectedLang = "";
      let bestWeight = -1;
      Object.keys(talk.langCounts).forEach(function (code) {
        if (talk.langCounts[code] > bestWeight) {
          bestWeight = talk.langCounts[code];
          detectedLang = code;
        }
      });
      talk.langCounts = {};
      const language = /^vi/i.test(detectedLang) ? "vi" : (detectedLang ? "en" : "");
      if (!transcript_) {
        setTranscriptVisible(false);
        clearTranscript();
        note(text("talk.noSpeech"), true);
        talk.busy = false;
        return;
      }
      try {
        await onFinal({ transcript: transcript_, language: language });
      } finally {
        talk.busy = false;
      }
    }

    function toggle() {
      return talk.listening ? stop() : start();
    }

    /**
     * Make the control ready: build the waveform, and settle the headset indicator.
     *
     * Called when the app has decided the capability exists. It never opens a cold permission
     * prompt — `refreshMic(true)` only probes when permission was already granted on an earlier
     * visit, which is exactly when the indicator can be correct before the button is first pressed.
     */
    function prepare() {
      createWaveBars();
      if (wave) {
        wave.setAttribute("aria-label", text("talk.waveAria"));
      }
      refreshMic(true);
      // Granting permission later — the first time the user presses the button — is the other
      // moment the indicator can become knowable, so re-read it then too.
      micPermissionStatus().then(function (status) {
        if (!status) {
          return;
        }
        status.onchange = function () {
          if (status.state === "granted") {
            refreshMic(true);
          }
        };
      });
    }

    if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
      navigator.mediaDevices.addEventListener("devicechange", function () {
        refreshMic();
      });
    }

    return {
      prepare: prepare,
      start: start,
      stop: stop,
      toggle: toggle,
      refreshMic: refreshMic,
      hideTranscript: function () { setTranscriptVisible(false); },
      showTranscript: function () { setTranscriptVisible(true); },
      clearTranscript: clearTranscript,
      isListening: function () { return talk.listening; },
      isBusy: function () { return talk.busy; },
    };
  }

  global.Dictation = { create: create, TOKEN_REFRESH_MS: TOKEN_REFRESH_MS };
})(window);
