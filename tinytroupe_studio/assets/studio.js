const main = () => document.querySelector("main");
const field = () => document.querySelector("#question");
const receipt = () => document.querySelector("#receipt");
let turn = null, key = null, saving = false, polling = false;
let offline = false;
function studyTab(id) {
  const tabs = main().querySelectorAll("[data-study-tab]");
  if (!tabs.length) return;
  const active = [...tabs].find(a => a.hash === `#${id}`) || tabs[0];
  active.parentElement.setAttribute("role", "tablist");
  active.parentElement.setAttribute("aria-label", "Study views");
  for (const tab of tabs) {
    const panel = document.getElementById(tab.hash.slice(1)), selected = tab === active;
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", panel.id);
    tab.setAttribute("aria-selected", String(selected));
    tab.tabIndex = selected ? 0 : -1;
    panel.setAttribute("role", "tabpanel");
    panel.tabIndex = 0;
    panel.hidden = !selected;
  }
}
function revealHash(hash) {
  const target = document.getElementById(hash.slice(1));
  const page = target?.closest(".study-page");
  if (page) studyTab(page.id);
  for (let d = target?.closest("details"); d; d = d.parentElement.closest("details")) d.open = true;
  return target;
}
function routeStudy() {
  const target = document.getElementById(location.hash.slice(1));
  const choice = main().querySelector(`.cross-switch [value="${target?.closest("#simulation-quality") ? "simulation-quality" : "study-findings"}"]`);
  if (choice) choice.checked = true;
  studyTab("study-overview");
  if (location.hash) revealHash(location.hash)?.scrollIntoView();
}
routeStudy();
const phaseClock = new Intl.DateTimeFormat(undefined, {hour:"2-digit", minute:"2-digit", second:"2-digit", hourCycle:"h23"});
function formatDuration(milliseconds) {
  if (milliseconds > 0 && milliseconds < 1000) return "<1s";
  const seconds = Math.floor(milliseconds / 1000);
  const h = Math.floor(seconds / 3600), m = Math.floor(seconds % 3600 / 60), s = seconds % 60;
  const pad = n => String(n).padStart(2, "0");
  return `${h ? h + "h " : ""}${h || m ? (h ? pad(m) : m) + "m " : ""}${h || m ? pad(s) : s}s`;
}
function updateTimings(liveOnly = false) {
  const now = Date.now();
  for (const el of document.querySelectorAll(liveOnly ? ".exec-timing[data-elapsing]" : ".exec-timing")) {
    const time = el.querySelector("time"), start = Date.parse(time.dateTime);
    if (!Number.isFinite(start)) continue;
    if (!time.title) {
      time.title = new Date(start).toLocaleString();
      time.textContent = phaseClock.format(start) + " local";
    }
    const live = el.hasAttribute("data-elapsing");
    const end = live ? now : Date.parse(el.dataset.ended);
    if (!Number.isFinite(end)) continue;
    const elapsed = Math.max(0, end - start), done = Number(el.dataset.done);
    const pace = done > 0 ? ` · avg ${formatDuration(elapsed / done)}/item` : "";
    el.querySelector(".exec-duration").textContent = ` · ${live ? "running for" : "took"} ${formatDuration(elapsed)}${pace}`;
  }
}
updateTimings();
document.addEventListener("studio:rendered", () => updateTimings());
setInterval(() => { if (!document.hidden) updateTimings(true); }, 1000);
window.addEventListener("hashchange", routeStudy);
document.addEventListener("change", event => {
  if (event.target.matches(".cross-switch input")) {
    const view = main().querySelector(".study-page:not([hidden])")?.id || "study-findings";
    history.pushState(null, "", "#" + (event.target.value === "study-findings" ? view : "simulation-quality"));
  }
});
document.addEventListener("keydown", event => {
  const tab = event.target.closest("[data-study-tab]");
  if (!tab) return;
  const tabs = [...tab.parentElement.querySelectorAll("[data-study-tab]")], i = tabs.indexOf(tab);
  const next = {ArrowLeft: (i + tabs.length - 1) % tabs.length, ArrowRight: (i + 1) % tabs.length,
                Home: 0, End: tabs.length - 1}[event.key];
  if (next === undefined) return;
  event.preventDefault();
  tabs[next].click();
  tabs[next].focus({preventScroll:true});
});
function reading(root, mode) {
  if (!root) return;
  root.dataset.mode = mode;
  for (const button of root.querySelectorAll("[data-reading]"))
    button.setAttribute("aria-pressed", String(button.dataset.reading === mode));
}
const handoff = id => `Read TinyTroupe request ${id} in study ${main().dataset.study}, run ${main().dataset.run}, and discuss the selected evidence.`;

function closeFiles() {
  const files = document.querySelector("#participant-files[open]");
  if (files) { files.open = false; document.getElementById("people-toggle").focus({preventScroll:true}); }
}
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && document.activeElement?.closest("#participant-files")) closeFiles();
});
document.addEventListener("toggle", event => {
  if (event.target.id === "participant-files" && event.target.open &&
      document.activeElement?.id === "people-toggle")
    event.target.querySelector("aside summary, aside button")?.focus({preventScroll:true});
}, true);

function connectionLost() {
  if (!receipt() || offline) return;
  offline = true;
  document.dispatchEvent(new Event("studio:offline"));
  document.querySelector(".request button").textContent = "Copy question for chat";
  receipt().textContent = "Studio disconnected. You can still copy your question.";
}

function reviewLink(container, message) {
  container.textContent = `${message} `;
  const refresh = document.createElement("a");
  refresh.href = location.href;
  refresh.textContent = "Review current study";
  container.append(refresh);
}

document.addEventListener("click", async event => {
  const target = event.target.closest("button,a");
  if (!target) return;
  if (target.hasAttribute("data-close-files")) {
    closeFiles();
  } else if (target.matches("[data-study-tab]") && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    if (location.hash !== target.hash) history.pushState(null, "", target.hash);
    studyTab(target.hash.slice(1));
  } else if (target.matches("a[href^='#']")) {
    revealHash(target.hash);
  } else if (target.dataset.reading) {
    reading(target.closest(".transcript"), target.dataset.reading);
  } else if (target.dataset.turn) {
    turn = target.dataset.turn;
    key = null;
    const speaker = target.closest(".turn")?.querySelector(".event-line strong")?.textContent;
    document.querySelector("#selected").textContent = `· ${speaker ? speaker + " · " : ""}${turn}`;
    field().focus();
  } else if (target.dataset.copy) {
    const text = handoff(target.dataset.copy);
    try { await navigator.clipboard.writeText(text); receipt().textContent = "Copied. Paste the request in chat."; }
    catch { receipt().textContent = text; }
  }
});
document.addEventListener("input", event => { if (event.target.closest(".request")) key = null; });
document.addEventListener("submit", async event => {
  if (event.target.matches(".choose-run")) {
    event.preventDefault();
    const form = event.target;
    try {
      const response = await fetch("select-run", {method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({run_id:form.elements.run_id.value, revision:Number(main().dataset.revision)})});
      if (!response.ok) throw Error((await response.json()).error);
      location.reload();
    } catch (error) { form.querySelector("[role=status]").textContent = error.message; }
    return;
  }
  if (!event.target.matches(".request")) return;
  event.preventDefault();
  if (saving) return;
  if (offline) {
    const text = `${field().value}\nTinyTroupe study ${main().dataset.study}, run ${main().dataset.run}${turn ? `, turn ${turn}` : ""}.`;
    try { await navigator.clipboard.writeText(text); receipt().textContent = "Question copied. Paste it in chat."; }
    catch { receipt().textContent = text; }
    return;
  }
  saving = true;
  key ??= crypto.randomUUID();
  try {
    const chat = main().dataset.chat;
    const response = await fetch(chat ? "send" : "request", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({key, revision:Number(main().dataset.revision), run_id:main().dataset.run,
        turn_id:turn, question:field().value})});
    const value = await response.json();
    if (!response.ok) throw Error(value.error);
    receipt().textContent = chat ? `Saved. Waiting for ${chat}. ` : "Saved to the study. ";
    const button = document.createElement("button");
    button.dataset.copy = value.id;
    button.textContent = "Copy for chat";
    receipt().append(button);
    field().value = ""; turn = key = null;
    document.querySelector("#selected").textContent = "";
  } catch (error) {
    if (error instanceof TypeError) connectionLost();
    else reviewLink(receipt(), error.message);
  }
  finally { saving = false; }
});

async function refresh() {
  if (saving || document.hidden || polling) return;
  polling = true;
  try {
    const revision = await fetch("revision", {cache:"no-store"});
    if (!revision.ok) throw Error("The local studio is unavailable.");
    const state = await revision.json();
    if (offline && receipt()) {
      offline = false;
      document.querySelector(".request button").textContent = main().dataset.chat ? `Send to ${main().dataset.chat}` : "Save request";
      receipt().textContent = "Studio reconnected.";
    }
    if (state.revision === Number(main().dataset.revision) && state.chat === main().dataset.chat) return;
    const page = await fetch("./", {cache:"no-store"});
    if (!page.ok) throw Error("Cannot read the latest study.");
    const next = new DOMParser().parseFromString(await page.text(), "text/html");
    if (saving) return;
    const sameRun = main().dataset.run === next.querySelector("main").dataset.run;
    const drafting = field()?.value || turn;
    if (drafting && (!sameRun || next.querySelector("main").dataset.chat !== main().dataset.chat)) {
      reviewLink(receipt(), "The study changed while you were composing. Copy your draft before reviewing.");
      document.dispatchEvent(new CustomEvent("studio:interviews", {detail: sameRun ? next : null}));
      return;
    }
    const oldFocus = main().contains(document.activeElement) ? document.activeElement : null;
    const selection = oldFocus === field() && oldFocus ? [oldFocus.selectionStart, oldFocus.selectionEnd] : null;
    if (drafting) {
      next.querySelector("#question").value = field().value;
      next.querySelector("#selected").textContent = document.querySelector("#selected").textContent;
    }
    const scroll = window.scrollY, readerScroll = main().scrollTop;
    const mode = sameRun && document.querySelector(".transcript")?.dataset.mode;
    const disclosures = sameRun
      ? Array.from(document.querySelectorAll("details[id]"), el => [el.id, el.open]) : [];
    const positions = sameRun ? Array.from(main().querySelectorAll(".exec-stage[open] .exec-feed, .exec-stage[open] .exec-roster, .exec-cast .exec-roster"), el =>
      [el.id, el.scrollTop, el.scrollHeight - el.scrollTop - el.clientHeight < 12]) : [];
    const drawerY = sameRun ? main().querySelector(".people-files aside")?.scrollTop : 0;
    const previousBlocks = new Set(Array.from(main().querySelectorAll(".block[id]"), el => el.id));
    const pageId = sameRun && main().querySelector(".study-page:not([hidden])")?.id;
    const quality = sameRun && main().querySelector('[value="simulation-quality"]:checked');
    main().replaceWith(next.querySelector("main"));
    if (quality) main().querySelector('[value="simulation-quality"]').checked = true;
    studyTab(pageId);
    document.dispatchEvent(new Event("studio:rendered"));
    if (mode && document.querySelector(".reading-switch")) reading(document.querySelector(".transcript"), mode);
    document.title = next.title;
    for (const [id, open] of disclosures) { const details = document.getElementById(id); if (details) details.open = open; }
    for (const [id, y, atEnd] of positions) {
      const feed = document.getElementById(id);
      if (feed) feed.scrollTop = atEnd ? feed.scrollHeight : y;
    }
    const drawer = main().querySelector(".people-files aside");
    if (drawer && drawerY) drawer.scrollTop = drawerY;
    if (sameRun && !matchMedia("(prefers-reduced-motion: reduce)").matches)
      for (const block of main().querySelectorAll(".block[id]"))
        if (!previousBlocks.has(block.id)) block.animate([{opacity:.25}, {opacity:1}], {duration:320});
    const focus = !oldFocus ? null : oldFocus.id ? document.getElementById(oldFocus.id) :
      Array.from(main().querySelectorAll("a,button,summary")).find(el =>
        el.outerHTML === oldFocus.outerHTML);
    focus?.focus({preventScroll:true});
    if (selection && focus === field()) focus.setSelectionRange(...selection);
    main().scrollTop = readerScroll;
    window.scrollTo(0, scroll);
    document.dispatchEvent(new CustomEvent("studio:interviews", {detail: next}));
  } catch (error) {
    connectionLost();
  } finally { polling = false; }
}
setInterval(refresh, 1800);
