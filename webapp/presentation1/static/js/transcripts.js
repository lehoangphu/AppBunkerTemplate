import {goodCue} from "./learning.js";

function segmentsFor(take) {
  const raw = take.transcript || "";
  let start = 0;
  const segments = take.markers.map(mark => {
    const end = mark.textEnd ?? start;
    const text = raw.slice(start, end).trim();
    start = end;
    return text;
  });
  segments.push(raw.slice(start).trim());
  return segments;
}

function initialRows(take, segments = segmentsFor(take)) {
  return segments.flatMap((segment, i) => {
    const mark = take.markers[i];
    const cue = segment.match(/[\p{L}\p{N}]+/gu)?.slice(-10).join(" ") || mark?.anchor || "";
    const topic = cue ? [{kind: "topic", text: segment.slice(0, 240) || cue, cue, ms: mark?.ms ?? take.elapsedMs}] : [];
    return mark ? [...topic, {kind: "slide", index: mark.index, ms: mark.ms}] : topic;
  });
}

export function transcriptWorkspace({scope, csrf, getTakes, deckKey, busy}) {
  const find = id => document.getElementById("p1-transcript-" + id);
  const storage = "presentation1-transcripts:" + scope;
  const dialog = document.getElementById("p1-transcripts");
  const picker = find("take");
  const list = find("rows");
  const status = find("status");
  let data = {active: null, versions: {}};
  try { data = JSON.parse(localStorage.getItem(storage)) || data; } catch (_) {}
  data.edits ??= {};
  let take, rows = [], dragging, arranging = false;
  const editor = find("editor"), segments = find("segments"), edit = find("edit");

  const transcriptSegments = selected => data.edits[selected.id] || segmentsFor(selected);
  function closeEditor() {
    editor.hidden = true;
    edit.setAttribute("aria-expanded", "false");
    controls();
  }

  function persist() {
    try {
      localStorage.setItem(storage, JSON.stringify(data));
      return true;
    } catch (_) {
      status.textContent = "Device storage is full. Changes are available only in this tab.";
      return false;
    }
  }

  function saveRows() {
    data.versions[take.id] = rows;
    persist();
  }

  function valid(sequence = rows) {
    let heard = false;
    let transitions = 0;
    for (const row of sequence) {
      if (row.kind === "topic") {
        if (!goodCue(row.cue) || row.cue.length > 240) return false;
        heard = true;
      } else {
        if (!heard) return false;
        heard = false;
        transitions++;
      }
    }
    return transitions > 0 && sequence.length <= 120;
  }

  function controls() {
    const active = Boolean(take && data.active === take.id);
    find("active").disabled = !take || busy() || (!active && (take.deckKey !== deckKey() || !valid()));
    find("active").textContent = data.active === take?.id ? "Turn off active transcript" : "Use for live Auto";
    edit.disabled = !take || arranging || !editor.hidden;
    find("organize").disabled = !take || !transcriptSegments(take).some(Boolean) || arranging || !editor.hidden;
    find("add").disabled = !take || rows.length >= 120;
  }

  function move(from, to) {
    if (!Number.isInteger(from) || from < 0 || from >= rows.length || to < 0 || to >= rows.length || from === to) return;
    rows.splice(to, 0, rows.splice(from, 1)[0]);
    saveRows();
    render();
    list.children[to]?.querySelector(".p1-transcript-handle").focus();
  }

  function render() {
    list.replaceChildren();
    find("original").textContent = take?.transcript || "No live transcription was captured for this rehearsal.";
    const corrected = take && data.edits[take.id];
    find("corrected").hidden = !corrected;
    find("corrected-text").textContent = corrected ? corrected.filter(Boolean).join("\n\n") : "";
    controls();
    rows.forEach((row, i) => {
      const item = document.createElement("li");
      const actions = document.createElement("div");
      const handle = document.createElement("span");
      handle.className = "p1-transcript-handle";
      handle.tabIndex = -1;
      handle.draggable = true;
      handle.textContent = "⠿";
      handle.setAttribute("aria-label", "Drag row " + (i + 1));
      handle.ondragstart = event => { dragging = i; event.dataTransfer.setData("text/plain", String(i)); };
      handle.ondragend = () => { dragging = undefined; };
      item.ondragover = event => { if (dragging !== undefined) event.preventDefault(); };
      item.ondrop = event => { event.preventDefault(); move(dragging, i); dragging = undefined; };
      // Pointer handles also work on touch browsers without HTML drag events.
      handle.onpointerdown = event => {
        if (event.pointerType === "mouse") return;
        handle.setPointerCapture(event.pointerId);
      };
      handle.onpointerup = event => {
        if (event.pointerType === "mouse") return;
        const target = document.elementFromPoint(event.clientX, event.clientY)?.closest("#p1-transcript-rows > li");
        if (target) move(i, [...list.children].indexOf(target));
      };
      actions.append(handle);
      for (const [label, delta] of [["↑", -1], ["↓", 1]]) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
        button.setAttribute("aria-label", (delta < 0 ? "Move up row " : "Move down row ") + (i + 1));
        button.disabled = i + delta < 0 || i + delta >= rows.length;
        button.onclick = () => move(i, i + delta);
        actions.append(button);
      }
      item.append(actions);
      if (row.kind === "slide") {
        const label = document.createElement("strong");
        label.textContent = "Slide action → " + (take.deck[row.index]?.title || "Slide " + (row.index + 1));
        item.append(label);
      } else {
        for (const [field, title, limit] of [["text", "Talking point", 300], ["cue", "Words to listen for", 240]]) {
          const label = document.createElement("label");
          label.textContent = title;
          const input = document.createElement("input");
          input.value = row[field];
          input.maxLength = limit;
          input.onchange = () => { row[field] = input.value.trim(); saveRows(); controls(); };
          label.append(input);
          item.append(label);
        }
      }
      list.append(item);
    });
  }

  function choose() {
    take = getTakes().find(version => version.id === picker.value);
    rows = take ? data.versions[take.id] || initialRows(take, transcriptSegments(take)) : [];
    closeEditor();
    status.textContent = !take ? "Record a rehearsal to create a transcript." :
      take.deckKey !== deckKey() ? "Restore this rehearsal’s deck before using it in Auto." :
      "A slide action needs a talking point with a usable spoken cue before it.";
    render();
  }

  picker.onchange = choose;
  dialog.addEventListener("close", closeEditor);
  edit.onclick = () => {
    if (!take || arranging) return;
    segments.replaceChildren(...transcriptSegments(take).map((text, index, all) => {
      const label = document.createElement("label");
      label.textContent = all.length === 1 ? "Transcript" : index < all.length - 1
        ? "Before slide action " + (index + 1) : "After the last slide action";
      const input = document.createElement("textarea");
      input.rows = 4;
      input.value = text;
      label.append(input);
      return label;
    }));
    editor.hidden = false;
    edit.setAttribute("aria-expanded", "true");
    segments.querySelector("textarea")?.focus();
    controls();
  };
  find("cancel").onclick = () => { closeEditor(); edit.focus(); };
  editor.onsubmit = event => {
    event.preventDefault();
    const revised = [...segments.querySelectorAll("textarea")].map(input => input.value.trim());
    data.edits[take.id] = revised;
    if (!data.versions[take.id]) rows = initialRows(take, revised);
    closeEditor();
    if (persist()) status.textContent = "Transcript saved on this device.";
    render();
    edit.focus();
  };
  find("add").onclick = () => {
    if (!take || rows.length >= 120) return;
    rows.push({kind: "topic", text: "", cue: "", ms: take.elapsedMs});
    saveRows();
    render();
    list.lastElementChild?.querySelector("input")?.focus();
  };
  find("active").onclick = () => {
    if (busy() || !take) return;
    if (data.active === take.id) {
      data.active = null;
      persist();
      controls();
      status.textContent = "Active transcript turned off.";
      return;
    }
    if (!valid() || take.deckKey !== deckKey()) return;
    data.active = take.id;
    status.textContent = "Active transcript selected. Choose Auto when you present.";
    saveRows();
    controls();
  };
  find("organize").onclick = async () => {
    const selected = take;
    if (!selected || arranging || (data.versions[selected.id] &&
        !confirm("Replace this version’s organized rows with a new AI draft?"))) return;
    arranging = true;
    controls();
    status.textContent = "Organizing talking points…";
    try {
      const segments = transcriptSegments(selected);
      // Older rehearsals have no transcript offsets. Keep their captured cue/action pairs.
      const response = await fetch("/presentation1/transcript/organize", {
        method: "POST", headers: {"Content-Type": "application/json", "X-Presentation-CSRF": csrf},
        body: JSON.stringify({segments}), signal: AbortSignal.timeout(48000)
      });
      const result = await response.json();
      if (!response.ok) throw Error(result.error);
      if (take !== selected) return;
      rows = result.topics.flatMap((topics, i) => {
        const mark = selected.markers[i];
        const prepared = topics.filter(topic => goodCue(topic.cue)).map(topic => ({
          ...topic, kind: "topic", ms: mark?.ms ?? selected.elapsedMs
        }));
        if (mark && !prepared.length && goodCue(mark.anchor)) {
          prepared.push({kind: "topic", text: mark.anchor, cue: mark.anchor, ms: mark.ms});
        }
        return mark ? [...prepared, {kind: "slide", index: mark.index, ms: mark.ms}] : prepared;
      });
      saveRows();
      status.textContent = "AI draft ready. Review the talking points and slide actions.";
      render();
    } catch (error) {
      status.textContent = error.message || "Could not organize this transcript.";
    } finally {
      arranging = false;
      controls();
    }
  };

  return {
    open() {
      picker.replaceChildren(...getTakes().map(version => new Option(
        new Date(version.createdAt).toLocaleString() + (data.active === version.id ? " · Active" : ""), version.id
      )));
      if (data.active && getTakes().some(version => version.id === data.active)) picker.value = data.active;
      choose();
      dialog.showModal();
    },
    plan() {
      const active = getTakes().find(version => version.id === data.active);
      if (!active || active.deckKey !== deckKey() || !data.versions[active.id]) return null;
      const activeRows = data.versions[active.id];
      if (!valid(activeRows)) throw Error("Review the active transcript cues before presenting.");
      return {deckKey: active.deckKey, rows: activeRows.map(({kind, cue, index}) => ({kind, cue, index}))};
    },
    playback(take, seconds) {
      if (take?.id !== data.active || !data.versions[take.id]) return null;
      let index = take.startIndex || 0;
      let threshold = 0;
      for (const row of data.versions[take.id]) {
        if (row.kind === "topic") threshold = Math.max(threshold, row.ms || 0);
        else {
          if (seconds * 1000 < threshold) break;
          index = row.index;
        }
      }
      return index;
    },
    remove(id) {
      delete data.versions[id];
      delete data.edits[id];
      if (data.active === id) data.active = null;
      persist();
    }
  };
}
