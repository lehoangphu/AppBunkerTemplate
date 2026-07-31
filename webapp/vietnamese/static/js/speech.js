/* The Azure Speech SDK: loading it, keeping a token fresh, and speaking text.
 *
 * The subscription key never reaches the browser — the server mints a ~10 minute token and this
 * refreshes it well before expiry. Synthesis is queued because two translations talking over
 * each other is worse than one arriving late.
 */

import { audioContext, escapeXml, playArrayBuffer, postJSON } from "./shared.js";
import * as i18n from "./i18n.js";

const SDK_URL = "https://cdn.jsdelivr.net/npm/microsoft-cognitiveservices-speech-sdk@1.51.0/+esm";
const TOKEN_REFRESH_MS = 8 * 60 * 1000;

// The recognizer's ~2s default makes a conversation feel dead; this finalises at micro-pauses.
export const SEGMENTATION_SILENCE_MS = 350;

let sdkPromise = null;

export function loadSdk() {
  if (!sdkPromise) sdkPromise = import(/* @vite-ignore */ SDK_URL);
  return sdkPromise;
}

export class SpeechSession {
  constructor(byCode) {
    this.byCode = byCode;
    this.sdk = null;
    this.token = "";
    this.region = "";
    this.recognizers = new Set();
    this.queue = [];
    this.playing = false;
    this.timer = 0;
    this.initialised = false;
    this.onNote = () => {};
    // Set by an engine that must stop its microphone while the room is talking.
    this.onSpeakStart = null;
    this.onSpeakEnd = null;
  }

  async init() {
    if (this.initialised) {
      await this.refreshToken();
      return this;
    }
    this.sdk = await loadSdk();
    if (!(await this.refreshToken())) throw new Error(i18n.t("engine.noToken"));
    this.timer = window.setInterval(() => this.refreshToken(), TOKEN_REFRESH_MS);
    this.initialised = true;
    return this;
  }

  async refreshToken() {
    const result = await postJSON("speech/token", {});
    if (!result || !result.token) return false;
    this.token = result.token;
    this.region = result.region || this.region;
    for (const recognizer of this.recognizers) {
      try {
        recognizer.authorizationToken = this.token;
      } catch {
        /* Older builds refresh on their own. */
      }
    }
    return true;
  }

  track(recognizer) {
    this.recognizers.add(recognizer);
    return recognizer;
  }

  untrack(recognizer) {
    this.recognizers.delete(recognizer);
  }

  voiceNameFor(langCode, gender) {
    const language = this.byCode.get(langCode);
    if (!language) return "";
    const wanted = gender === "male" || gender === "female" ? gender : null;
    return (wanted && language.voices[wanted]) || language.voices.default;
  }

  synthesize(text, langCode, { voiceGender, pitchPct } = {}) {
    return new Promise((resolve) => {
      const sdk = this.sdk;
      const voiceName = this.voiceNameFor(langCode, voiceGender);
      let synthesizer;
      try {
        const config = sdk.SpeechConfig.fromAuthorizationToken(this.token, this.region);
        config.speechSynthesisVoiceName = voiceName;
        config.speechSynthesisOutputFormat = sdk.SpeechSynthesisOutputFormat.Riff24Khz16BitMonoPcm;
        // Explicitly null: letting the SDK play it would spin up a fresh AudioContext per
        // utterance, which mobile blocks. We want the raw bytes.
        synthesizer = new sdk.SpeechSynthesizer(config, null);
      } catch {
        resolve(null);
        return;
      }

      const finish = (result) => {
        try {
          synthesizer.close();
        } catch {
          /* already closed */
        }
        // The success callback also fires on cancellation, so "completed" alone is not enough.
        const ok =
          result &&
          result.reason === sdk.ResultReason.SynthesizingAudioCompleted &&
          result.audioData &&
          result.audioData.byteLength > 0;
        resolve(ok ? result.audioData : null);
      };

      const pitch = Number(pitchPct) || 0;
      if (pitch === 0) {
        // Plain text for the common case sidesteps XML escaping bugs entirely.
        synthesizer.speakTextAsync(text, finish, () => finish(null));
        return;
      }

      const language = this.byCode.get(langCode);
      const sign = pitch > 0 ? "+" : "";
      const ssml =
        `<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" ` +
        `xml:lang="${language ? language.locale : "en-US"}">` +
        `<voice name="${voiceName}">` +
        `<prosody pitch="${sign}${pitch}%">${escapeXml(text)}</prosody>` +
        `</voice></speak>`;
      synthesizer.speakSsmlAsync(ssml, finish, () => finish(null));
    });
  }

  enqueue(item) {
    if (!item || !item.text) return;
    this.queue.push(item);
    this.drain();
  }

  // Utterances must never overlap, so a single flag gates the FIFO queue.
  async drain() {
    if (this.playing) return;
    this.playing = true;
    if (this.onSpeakStart) this.onSpeakStart();
    try {
      while (this.queue.length) {
        await this.speak(this.queue.shift());
      }
    } finally {
      this.playing = false;
      if (this.onSpeakEnd) this.onSpeakEnd();
    }
  }

  async speak(item, retried = false) {
    if (!this.sdk || !audioContext()) return;

    const audio = await this.synthesize(item.text, item.langCode, item);
    if (!audio) {
      if (retried) {
        this.onNote(i18n.t("engine.noPlay"));
        return;
      }
      // Most often an expired token. Refresh, then retry this item once.
      if (!(await this.refreshToken())) return;
      await this.speak(item, true);
      return;
    }

    try {
      await playArrayBuffer(audio);
    } catch {
      /* A single undecodable buffer must not stall the queue. */
    }
  }

  clearQueue() {
    this.queue.length = 0;
  }

  dispose() {
    if (this.timer) window.clearInterval(this.timer);
    this.timer = 0;
    this.clearQueue();
    this.recognizers.clear();
  }
}

/** Read the detected language back off a result, tolerating the SDK's several spellings. */
export function detectedLanguage(sdk, result) {
  try {
    const auto = sdk.AutoDetectSourceLanguageResult;
    if (auto && auto.fromResult) {
      const value = auto.fromResult(result);
      if (value && value.language) return value.language;
    }
  } catch {
    /* fall through */
  }
  try {
    return (
      result.language ||
      result.properties.getProperty(
        sdk.PropertyId.SpeechServiceConnection_AutoDetectSourceLanguageResult,
      ) ||
      ""
    );
  } catch {
    return "";
  }
}
