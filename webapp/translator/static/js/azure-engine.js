/* The Azure Speech engine.
 *
 * Recognition and synthesis both run in the browser against a short-lived token, so no audio
 * ever reaches our server — only text does.
 *
 * In person   one recognizer listens for either of two languages and answers in the other.
 * Meeting     one recognizer translates into every language in the room and relays the text.
 */

import { SEGMENTATION_SILENCE_MS, detectedLanguage } from "./speech.js";
import { Meeting } from "./meeting.js";
import * as ui from "./ui.js";

function applySegmentation(sdk, config) {
  try {
    config.setProperty(
      sdk.PropertyId.Speech_SegmentationSilenceTimeoutMs,
      String(SEGMENTATION_SILENCE_MS),
    );
  } catch {
    /* Older SDK builds lack the property; accept the higher latency rather than crash. */
  }
}

function startRecognition(recognizer) {
  return new Promise((resolve, reject) => {
    recognizer.startContinuousRecognitionAsync(resolve, reject);
  });
}

function stopRecognition(recognizer) {
  return new Promise((resolve) => {
    try {
      recognizer.stopContinuousRecognitionAsync(resolve, resolve);
    } catch {
      resolve();
    }
  });
}

function closeRecognizer(recognizer) {
  try {
    recognizer.close();
  } catch {
    /* already gone */
  }
}

/* In person ---------------------------------------------------------------- */

export async function inPerson({ speech, byCode, sideA, sideB, onNote }) {
  const sdk = speech.sdk;
  const a = byCode.get(sideA);
  const b = byCode.get(sideB);
  if (!a || !b) throw new Error("Pick a language for each person.");

  const config = sdk.SpeechTranslationConfig.fromAuthorizationToken(speech.token, speech.region);
  applySegmentation(sdk, config);
  config.addTargetLanguage(a.translation);
  config.addTargetLanguage(b.translation);

  let recognizer;
  let detecting = true;
  try {
    // Continuous identification is what lets both people just talk, with no turn-taking button.
    config.setProperty(sdk.PropertyId.SpeechServiceConnection_LanguageIdMode, "Continuous");
    const auto = sdk.AutoDetectSourceLanguageConfig.fromLanguages([a.locale, b.locale]);
    recognizer = sdk.TranslationRecognizer.FromConfig(
      config,
      auto,
      sdk.AudioConfig.fromDefaultMicrophoneInput(),
    );
  } catch {
    // Without language identification the best we can do is listen for one side and always
    // answer in the other. Say so rather than silently degrading.
    detecting = false;
    config.speechRecognitionLanguage = a.locale;
    recognizer = new sdk.TranslationRecognizer(config, sdk.AudioConfig.fromDefaultMicrophoneInput());
    onNote(`This browser can't auto-detect languages, so it will listen for ${a.label} only.`);
  }

  speech.track(recognizer);

  recognizer.recognizing = (_sender, event) => {
    const text = event.result && event.result.text ? event.result.text : "";
    ui.setSelfLine(text);
  };

  recognizer.recognized = (_sender, event) => {
    const result = event.result;
    if (!result || result.reason !== sdk.ResultReason.TranslatedSpeech) return;
    const heard = (result.text || "").trim();
    if (!heard) return;

    ui.setSelfLine("");

    const locale = detecting ? detectedLanguage(sdk, result) : a.locale;
    const spokenByA = !locale || locale.toLowerCase().startsWith(a.locale.slice(0, 2));
    const from = spokenByA ? a : b;
    const to = spokenByA ? b : a;

    const text = result.translations.get(to.translation) || "";
    if (!text) return;

    ui.addCaption({
      who: from.label,
      text,
      source: heard,
      iso: new Date().toISOString(),
      self: false,
      badge: `${from.label} → ${to.label}`,
    });

    speech.enqueue({ text, langCode: to.code });
  };

  recognizer.canceled = (_sender, event) => {
    if (event && event.errorDetails) onNote(`Speech error: ${event.errorDetails}`);
  };

  try {
    await startRecognition(recognizer);
  } catch (error) {
    // Otherwise the recognizer stays in speech.recognizers forever, where refreshToken keeps
    // pushing tokens into a recognizer nobody can stop.
    speech.untrack(recognizer);
    closeRecognizer(recognizer);
    throw error;
  }

  return {
    supportsMute: false,
    async stop() {
      speech.untrack(recognizer);
      await stopRecognition(recognizer);
      closeRecognizer(recognizer);
      ui.setSelfLine("");
    },
  };
}

/* Meeting ------------------------------------------------------------------ */

export async function meeting(context) {
  const { speech, byCode, config, myCode, myName, clientId, room, voice, onNote } = context;
  const sdk = speech.sdk;
  const mine = byCode.get(myCode);
  if (!mine) throw new Error("Pick a language first.");

  const translation = sdk.SpeechTranslationConfig.fromAuthorizationToken(
    speech.token,
    speech.region,
  );
  translation.speechRecognitionLanguage = mine.locale;
  applySegmentation(sdk, translation);
  for (const language of config.languages) {
    if (language.code !== myCode) translation.addTargetLanguage(language.translation);
  }

  const recognizer = speech.track(
    new sdk.TranslationRecognizer(translation, sdk.AudioConfig.fromDefaultMicrophoneInput()),
  );
  const room$ = new Meeting({ byCode, speech, room, myCode, myName, clientId, voice });

  const collect = (result) => {
    const out = {};
    if (!result || !result.translations) return out;
    for (const language of config.languages) {
      if (language.code === myCode) continue;
      const text = result.translations.get(language.translation);
      // Stored under our canonical code, not the provider's target code.
      if (text) out[language.code] = text;
    }
    return out;
  };

  recognizer.recognizing = (_sender, event) => {
    const text = event.result && event.result.text ? event.result.text : "";
    ui.setSelfLine(text);
    // Partials are text only — never speak audio for one.
    room$.queuePartial({
      clientId,
      fromName: myName,
      sourceLang: myCode,
      sourceText: text,
      translations: collect(event.result),
    });
  };

  recognizer.recognized = async (_sender, event) => {
    const result = event.result;
    if (!result || result.reason !== sdk.ResultReason.TranslatedSpeech) return;
    const text = (result.text || "").trim();
    if (!text) return;

    ui.setSelfLine("");
    room$.clearPartial();

    // Render my own caption locally; I will skip it when it comes back on the poll.
    ui.addCaption({ who: myName, text, source: "", iso: new Date().toISOString(), self: true });

    await room$.postUtterance({
      clientId,
      fromName: myName,
      sourceLang: myCode,
      sourceText: text,
      translations: collect(result),
      voiceGender: voice.gender,
      pitchPct: voice.pitchPct,
    });
  };

  recognizer.canceled = (_sender, event) => {
    if (event && event.errorDetails) onNote(`Speech error: ${event.errorDetails}`);
  };

  try {
    await startRecognition(recognizer);
    await room$.begin();
  } catch (error) {
    // begin() starts polling and presence timers, so a failure here has to unwind both halves
    // or the room keeps heartbeating for a session that never existed.
    speech.untrack(recognizer);
    await stopRecognition(recognizer).catch(() => {});
    closeRecognizer(recognizer);
    room$.end();
    throw error;
  }

  let muted = false;
  return {
    supportsMute: true,
    async setMuted(value) {
      if (value === muted) return muted;
      if (value) {
        // Stopping recognition is more reliable than muting a track, and it also stops the bill.
        await stopRecognition(recognizer);
        ui.setSelfLine("");
        room$.clearPartial();
      } else {
        await startRecognition(recognizer);
      }
      muted = value;
      return muted;
    },
    async stop() {
      speech.untrack(recognizer);
      await stopRecognition(recognizer);
      closeRecognizer(recognizer);
      room$.end();
    },
  };
}
