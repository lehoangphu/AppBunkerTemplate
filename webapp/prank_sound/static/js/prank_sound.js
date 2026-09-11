(() => {
  "use strict";

  const AudioContextCtor = window.AudioContext || window.webkitAudioContext;
  const grid = document.querySelector(".ps-grid");
  const status = document.getElementById("ps-status");
  let context = null;
  let activeNodes = [];
  let playingButton = null;
  let releaseTimer = 0;
  let visualTimer = 0;
  let activeAudio = null;

  function audioContext() {
    if (!context) {
      context = new AudioContextCtor();
    }
    if (context.state === "suspended") {
      context.resume();
    }
    return context;
  }

  function remember(node) {
    activeNodes.push(node);
    return node;
  }

  function stopActive() {
    window.clearTimeout(releaseTimer);
    window.clearTimeout(visualTimer);
    if (activeAudio) {
      activeAudio.pause();
      activeAudio.removeAttribute("src");
      activeAudio.load();
      activeAudio = null;
    }
    activeNodes.forEach((node) => {
      try {
        node.stop();
      } catch (_error) {
        // Gain and filter nodes have no stop method, and finished sources throw when stopped again.
      }
      try {
        node.disconnect();
      } catch (_error) {
        // A node may already be disconnected after its scheduled stop.
      }
    });
    activeNodes = [];
    if (playingButton) {
      playingButton.removeAttribute("data-playing");
      playingButton.removeAttribute("data-shattering");
      playingButton.setAttribute("aria-pressed", "false");
      playingButton = null;
    }
  }

  function envelope(ctx, start, duration, peak, destination = ctx.destination, attack = 0.015) {
    const gain = remember(ctx.createGain());
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(peak, start + attack);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
    gain.connect(destination);
    return gain;
  }

  function oscillator(ctx, destination, type, start, duration, fromHz, toHz) {
    const tone = remember(ctx.createOscillator());
    tone.type = type;
    tone.frequency.setValueAtTime(fromHz, start);
    tone.frequency.exponentialRampToValueAtTime(toHz, start + duration);
    tone.connect(destination);
    tone.start(start);
    tone.stop(start + duration);
    return tone;
  }

  function noise(ctx, destination, start, duration) {
    const frameCount = Math.ceil(ctx.sampleRate * duration);
    const buffer = ctx.createBuffer(1, frameCount, ctx.sampleRate);
    const samples = buffer.getChannelData(0);
    for (let i = 0; i < frameCount; i += 1) {
      samples[i] = Math.random() * 2 - 1;
    }
    const source = remember(ctx.createBufferSource());
    source.buffer = buffer;
    source.connect(destination);
    source.start(start);
    source.stop(start + duration);
    return source;
  }

  function stereo(ctx, source, pan, destination) {
    if (!ctx.createStereoPanner) {
      source.connect(destination);
      return;
    }
    const panner = remember(ctx.createStereoPanner());
    panner.pan.value = pan;
    source.connect(panner);
    panner.connect(destination);
  }

  function noiseImpact(ctx, destination, start, duration, peak, filterType, frequency, pan = 0) {
    const gain = envelope(ctx, start, duration, peak, destination, 0.003);
    const filter = remember(ctx.createBiquadFilter());
    filter.type = filterType;
    filter.frequency.value = frequency;
    filter.Q.value = filterType === "bandpass" ? 1.8 : 0.7;
    stereo(ctx, filter, pan, gain);
    noise(ctx, filter, start, duration);
  }

  function playFart(ctx) {
    const start = ctx.currentTime;
    const output = envelope(ctx, start, 0.85, 0.7);
    const filter = remember(ctx.createBiquadFilter());
    filter.type = "lowpass";
    filter.frequency.setValueAtTime(720, start);
    filter.frequency.exponentialRampToValueAtTime(150, start + 0.85);
    filter.Q.value = 4;
    filter.connect(output);
    const carrier = oscillator(ctx, filter, "sawtooth", start, 0.85, 145, 48);

    const wobble = remember(ctx.createOscillator());
    const wobbleDepth = remember(ctx.createGain());
    wobble.frequency.value = 23;
    wobbleDepth.gain.value = 24;
    wobble.connect(wobbleDepth);
    wobbleDepth.connect(carrier.frequency);
    wobble.start(start);
    wobble.stop(start + 0.85);
    return 850;
  }

  function playBreaking(ctx) {
    const start = ctx.currentTime;
    const compressor = remember(ctx.createDynamicsCompressor());
    compressor.threshold.value = -16;
    compressor.knee.value = 8;
    compressor.ratio.value = 7;
    compressor.attack.value = 0.002;
    compressor.release.value = 0.16;
    compressor.connect(ctx.destination);

    // A pane first takes a dull frame impact, then tears, rings, and scatters across the floor.
    noiseImpact(ctx, compressor, start, 0.1, 0.72, "bandpass", 620);
    const thud = envelope(ctx, start, 0.13, 0.32, compressor, 0.002);
    oscillator(ctx, thud, "sine", start, 0.13, 185, 68);
    noiseImpact(ctx, compressor, start + 0.018, 0.34, 0.52, "highpass", 1850, -0.08);

    const shardFrequencies = [1760, 2240, 2830, 3470, 4210, 4980, 5860, 6840, 7920];
    shardFrequencies.forEach((baseFrequency, index) => {
      const offset = 0.025 + index * 0.018 + Math.random() * 0.045;
      const duration = 0.18 + Math.random() * 0.34;
      const shardGain = envelope(
        ctx,
        start + offset,
        duration,
        0.07 + Math.random() * 0.08,
        compressor,
        0.002
      );
      const resonator = remember(ctx.createBiquadFilter());
      resonator.type = "bandpass";
      resonator.frequency.value = baseFrequency * (0.94 + Math.random() * 0.12);
      resonator.Q.value = 7 + Math.random() * 8;
      stereo(ctx, resonator, -0.9 + Math.random() * 1.8, shardGain);
      oscillator(
        ctx,
        resonator,
        index % 3 === 0 ? "triangle" : "sine",
        start + offset,
        duration,
        baseFrequency,
        baseFrequency * (0.78 + Math.random() * 0.12)
      );
    });

    [0.29, 0.38, 0.5, 0.62, 0.76, 0.91, 1.08].forEach((offset, index) => {
      const jitter = Math.random() * 0.045;
      noiseImpact(
        ctx,
        compressor,
        start + offset + jitter,
        0.035 + Math.random() * 0.055,
        0.18 - index * 0.016,
        "highpass",
        2300 + Math.random() * 2600,
        -0.95 + Math.random() * 1.9
      );
    });
    return 1320;
  }

  function playHorn(ctx) {
    const start = ctx.currentTime;
    const output = envelope(ctx, start, 0.9, 0.35);
    oscillator(ctx, output, "sawtooth", start, 0.9, 220, 205);
    oscillator(ctx, output, "square", start, 0.9, 277, 260);
    return 900;
  }

  function playFootsteps(ctx) {
    const start = ctx.currentTime;
    const output = envelope(ctx, start, 1.2, 0.38);
    [0, 0.28, 0.56, 0.84].forEach((offset, index) => {
      const hit = start + offset;
      const pan = index % 2 === 0 ? -0.3 : 0.3;
      noiseImpact(ctx, output, hit, 0.16, 0.65, "bandpass", 165, pan);
      oscillator(ctx, output, "sine", hit, 0.16, 92, 52);
    });
    return 1250;
  }

  function playKeys(ctx) {
    const start = ctx.currentTime;
    const output = envelope(ctx, start, 0.9, 0.3);
    [0, 0.13, 0.24, 0.4, 0.54, 0.7].forEach((offset, index) => {
      const hit = start + offset;
      const pan = -0.65 + (index % 4) * 0.43;
      noiseImpact(ctx, output, hit, 0.06, 0.25, "highpass", 2400, pan);
      oscillator(ctx, output, "triangle", hit, 0.11, 1800 + index * 430, 700 + index * 90);
    });
    return 1000;
  }

  function playPhone(ctx) {
    const start = ctx.currentTime;
    [0, 0.2, 0.4].forEach((offset) => {
      const hit = start + offset;
      const output = envelope(ctx, hit, 0.13, 0.42, ctx.destination, 0.008);
      oscillator(ctx, output, "sine", hit, 0.13, 125, 105);
    });
    return 700;
  }

  function playChair(ctx) {
    const start = ctx.currentTime;
    const output = envelope(ctx, start, 0.95, 0.48);
    noiseImpact(ctx, output, start, 0.82, 0.58, "bandpass", 410, -0.15);
    noiseImpact(ctx, output, start + 0.12, 0.58, 0.38, "highpass", 900, 0.2);
    oscillator(ctx, output, "sine", start, 0.35, 120, 58);
    return 1100;
  }

  const sounds = {
    fart: playFart,
    break: playBreaking,
    horn: playHorn,
    footsteps: playFootsteps,
    keys: playKeys,
    phone: playPhone,
    chair: playChair,
  };

  function play(button) {
    document.dispatchEvent(new Event("ps-stop-audio"));
    if (!button.dataset.audioUrl && !AudioContextCtor) {
      status.textContent = "This browser cannot play generated sounds.";
      return;
    }

    const sound = button.dataset.sound;
    let duration = 0;
    if (button.dataset.audioUrl) {
      const audio = new Audio(button.dataset.audioUrl);
      activeAudio = audio;
      const failed = () => {
        if (activeAudio !== audio) return;
        stopActive();
        status.textContent = "This audio could not be played. Try again, or edit the sound to choose another clip.";
      };
      audio.addEventListener("error", failed);
      audio.addEventListener("ended", () => {
        if (activeAudio !== audio) return;
        stopActive();
        status.textContent = "Ready when you are.";
      });
      audio.play().catch(failed);
    } else {
      duration = sounds[sound](audioContext());
    }
    playingButton = button;
    button.dataset.playing = "true";
    button.setAttribute("aria-pressed", "true");
    if (sound === "break" && !button.dataset.audioUrl) {
      void button.offsetWidth;
      button.dataset.shattering = "true";
      visualTimer = window.setTimeout(() => button.removeAttribute("data-shattering"), 1050);
    }
    const name = button.querySelector(".ps-name").textContent;
    status.textContent = `Playing ${name}.`;
    if (duration) releaseTimer = window.setTimeout(() => {
      activeNodes = [];
      button.removeAttribute("data-playing");
      button.setAttribute("aria-pressed", "false");
      playingButton = null;
      status.textContent = "Ready when you are.";
    }, duration);
  }

  grid.querySelectorAll(".ps-sound").forEach((button) => {
    button.setAttribute("aria-pressed", "false");
  });
  grid.addEventListener("click", (event) => {
    if (event.defaultPrevented) return;
    const button = event.target.closest(".ps-sound");
    if (button && grid.contains(button)) play(button);
  });
  document.addEventListener("ps-stop-audio", stopActive);
  document.getElementById("ps-stop").addEventListener("click", () => {
    document.dispatchEvent(new Event("ps-stop-audio"));
    status.textContent = "Audio stopped.";
  });
  window.addEventListener("pagehide", stopActive);
})();
