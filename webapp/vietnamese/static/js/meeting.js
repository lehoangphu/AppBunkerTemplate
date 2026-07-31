/* The online-meeting half: presence, polling, and playing back what other people said.
 *
 * This is engine-agnostic on purpose. Both engines write finished utterances into the same
 * room-scoped relay, so a room where one person is on Azure Speech and another on GPT realtime
 * still works — everyone reads the same stream.
 *
 * A live GPT meeting keeps this running alongside its socket, for two reasons that have nothing
 * to do with playback: the heartbeat is what puts this browser in the database roster, so Azure
 * Speech speakers know to translate into this language, and their utterances only ever arrive
 * here. Voices already coming over the socket are listed in `live` and skipped.
 *
 * Each engine supplies its own producer for the outgoing half; this owns the incoming half.
 */

import { BASE, getJSON, postJSON } from "./shared.js";
import * as ui from "./ui.js";

const POLL_MS = 250;
const HEARTBEAT_MS = 3000;
const PARTIAL_THROTTLE_MS = 300;

export class Meeting {
  constructor({ byCode, speech, room, myCode, myName, clientId, voice }) {
    this.byCode = byCode;
    this.speech = speech;
    this.room = room;
    this.myCode = myCode;
    this.myName = myName;
    this.clientId = clientId;
    this.voice = voice;
    this.cursor = 0;
    this.mine = new Set();
    // Clients whose speech already reaches me over a live socket. Their relay rows are a copy
    // written for anyone *not* on that socket, so replaying them here would double every voice.
    this.live = new Set();
    this.tick = 0;
    this.timers = { poll: 0, heartbeat: 0 };
    this.partialTimer = 0;
    this.partialPending = null;
    this.running = false;
  }

  withRoom(path) {
    const join = path.includes("?") ? "&" : "?";
    return `${path}${join}room=${encodeURIComponent(this.room)}`;
  }

  textForMe(row) {
    const translated = row.translations ? row.translations[this.myCode] : "";
    if (translated) return translated;
    // A speaker sharing my language has no translation entry.
    return row.sourceLang === this.myCode ? row.sourceText : "";
  }

  async begin() {
    this.running = true;
    await this.heartbeat();

    // Prime the cursor to the newest id, or a joiner gets the whole backlog spoken at once.
    const existing = await getJSON(this.withRoom("voice/utterances?after=0"));
    if (Array.isArray(existing) && existing.length) {
      this.cursor = existing[existing.length - 1].id;
    }

    this.timers.poll = window.setInterval(() => this.poll(), POLL_MS);
    this.timers.heartbeat = window.setInterval(() => this.heartbeat(), HEARTBEAT_MS);
  }

  async heartbeat() {
    const result = await postJSON("voice/presence", {
      clientId: this.clientId,
      name: this.myName,
      lang: this.myCode,
      room: this.room,
    });
    if (result && Array.isArray(result.roster)) {
      this.roster = result.roster;
      ui.renderRoster(result.roster, this.byCode, this.clientId);
    }
  }

  /** Presence answered by the server during a send — reuse it instead of asking again. */
  adoptRoster(roster) {
    if (!Array.isArray(roster)) return;
    this.roster = roster;
    ui.renderRoster(roster, this.byCode, this.clientId);
  }

  async poll() {
    this.tick += 1;
    await this.pollUtterances();
    // Live text can lag slightly, so halve its request load.
    if (this.tick % 2 === 0) await this.pollPartials();
  }

  async pollUtterances() {
    const rows = await getJSON(this.withRoom(`voice/utterances?after=${this.cursor}`));
    if (!Array.isArray(rows) || !this.running) return;

    for (const row of rows) {
      if (row.id > this.cursor) this.cursor = row.id;
      // Never speak myself back — I already rendered this caption locally.
      if (this.mine.has(row.id) || row.clientId === this.clientId) continue;
      // Nor anyone whose voice is already arriving live.
      if (this.live.has(row.clientId)) continue;

      ui.removeLiveRow(row.clientId);
      ui.addCaption({
        who: row.fromName,
        text: this.textForMe(row) || row.sourceText,
        source: row.sourceText,
        iso: row.created_at,
        self: false,
      });

      const text = this.textForMe(row);
      if (text) {
        this.speech.enqueue({
          text,
          langCode: this.myCode,
          voiceGender: row.voiceGender,
          pitchPct: row.pitchPct,
        });
      }
    }
  }

  async pollPartials() {
    const rows = await getJSON(this.withRoom("voice/partials"));
    if (!Array.isArray(rows) || !this.running) return;

    const seen = new Set();
    for (const row of rows) {
      if (row.clientId === this.clientId) continue;
      if (this.live.has(row.clientId)) continue;
      seen.add(row.clientId);
      ui.renderLiveRow(row.clientId, {
        who: row.fromName,
        text: this.textForMe(row) || row.sourceText,
        source: row.sourceText,
        self: false,
      });
    }
    // Drop rows whose partial simply expired, or ghosts pile up.
    ui.clearLiveRowsExcept(seen);
  }

  async postUtterance(payload) {
    const stored = await postJSON("voice/utterances", { ...payload, room: this.room });
    if (stored && typeof stored.id === "number") this.mine.add(stored.id);
    return stored;
  }

  noteMine(stored) {
    if (stored && typeof stored.id === "number") this.mine.add(stored.id);
  }

  queuePartial(payload) {
    this.partialPending = { ...payload, room: this.room };
    if (this.partialTimer) return;
    this.partialTimer = window.setTimeout(() => {
      this.partialTimer = 0;
      const pending = this.partialPending;
      this.partialPending = null;
      if (pending) postJSON("voice/partial", pending);
    }, PARTIAL_THROTTLE_MS);
  }

  clearPartial() {
    if (this.partialTimer) {
      window.clearTimeout(this.partialTimer);
      this.partialTimer = 0;
    }
    this.partialPending = null;
    postJSON("voice/partial", {
      clientId: this.clientId,
      fromName: this.myName,
      sourceLang: this.myCode,
      sourceText: "",
      translations: {},
      room: this.room,
    });
  }

  sendLeaveBeacon() {
    const payload = JSON.stringify({ clientId: this.clientId, room: this.room });
    const url = BASE + "voice/leave";
    try {
      if (navigator.sendBeacon) {
        navigator.sendBeacon(url, new Blob([payload], { type: "application/json" }));
        return;
      }
    } catch {
      /* fall through */
    }
    try {
      fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      });
    } catch {
      /* best effort */
    }
  }

  end() {
    this.running = false;
    for (const key of Object.keys(this.timers)) {
      if (this.timers[key]) window.clearInterval(this.timers[key]);
      this.timers[key] = 0;
    }
    if (this.partialTimer) {
      window.clearTimeout(this.partialTimer);
      this.partialTimer = 0;
    }
    this.partialPending = null;
    this.speech.clearQueue();
    this.sendLeaveBeacon();
    ui.clearLiveRows();
    ui.hideRoster();
    ui.setSelfLine("");
  }
}
