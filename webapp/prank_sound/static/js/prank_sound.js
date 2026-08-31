(() => {
  "use strict";

  const AudioContextCtor = window.AudioContext || window.webkitAudioContext;
  const buttons = Array.from(document.querySelectorAll(".ps-sound"));
  const status = document.getElementById("ps-status");
  let context = null;
  let activeNodes = [];
  let playingButton = null;
  let releaseTimer = 0;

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
      playingButton.setAttribute("aria-pressed", "false");
      playingButton = null;
    }
  }

  function envelope(ctx, start, duration, peak) {
    const gain = remember(ctx.createGain());
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(peak, start + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
    gain.connect(ctx.destination);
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
    const output = envelope(ctx, start, 0.72, 0.58);
    const highpass = remember(ctx.createBiquadFilter());
    highpass.type = "highpass";
    highpass.frequency.value = 1900;
    highpass.connect(output);
    noise(ctx, highpass, start, 0.72);

    [1320, 1780, 2390, 3120, 4010].forEach((frequency, index) => {
      const shardGain = remember(ctx.createGain());
      shardGain.gain.setValueAtTime(0.16, start + index * 0.025);
      shardGain.gain.exponentialRampToValueAtTime(0.0001, start + 0.3 + index * 0.045);
      shardGain.connect(ctx.destination);
      oscillator(
        ctx,
        shardGain,
        "triangle",
        start + index * 0.025,
        0.3 + index * 0.02,
        frequency,
        frequency * 0.72
      );
    });
    return 760;
  }

  function playHorn(ctx) {
    const start = ctx.currentTime;
    const output = envelope(ctx, start, 0.9, 0.35);
    oscillator(ctx, output, "sawtooth", start, 0.9, 220, 205);
    oscillator(ctx, output, "square", start, 0.9, 277, 260);
    return 900;
  }

  function playKnock(ctx) {
    const start = ctx.currentTime;
    [0, 0.18].forEach((offset) => {
      const hit = start + offset;
      const output = envelope(ctx, hit, 0.13, 0.75);
      const filter = remember(ctx.createBiquadFilter());
      filter.type = "lowpass";
      filter.frequency.value = 450;
      filter.connect(output);
      noise(ctx, filter, hit, 0.13);
      oscillator(ctx, output, "sine", hit, 0.13, 115, 72);
    });
    return 430;
  }

  const sounds = {
    fart: playFart,
    break: playBreaking,
    horn: playHorn,
    knock: playKnock,
  };

  function play(button) {
    if (!AudioContextCtor) {
      status.textContent = "This browser cannot play generated sounds.";
      return;
    }

    stopActive();
    const sound = button.dataset.sound;
    const duration = sounds[sound](audioContext());
    playingButton = button;
    button.dataset.playing = "true";
    button.setAttribute("aria-pressed", "true");
    const name = button.querySelector(".ps-name").textContent;
    status.textContent = `Playing ${name}.`;
    releaseTimer = window.setTimeout(() => {
      activeNodes = [];
      button.removeAttribute("data-playing");
      button.setAttribute("aria-pressed", "false");
      playingButton = null;
      status.textContent = "Ready when you are.";
    }, duration);
  }

  buttons.forEach((button) => {
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => play(button));
  });
})();
