(() => {
  "use strict";
  const control = (root, name) => root.querySelector(`[data-control="${name}"]`);
  const modeLabel = mode => mode === "memory" ? "Simulation memory" : "Fresh memory";
  const compact = matchMedia("(max-width: 760px)");
  const node = (tag, text, className) => {
    const el = document.createElement(tag);
    el.textContent = text;
    if (className) el.className = className;
    return el;
  };

  class Pane {
    constructor(dock, state) {
      this.dock = dock;
      this.state = state;
      const {id, person, mode, draft} = state;
      const root = dock.root.querySelector(".iv-template").content.firstElementChild.cloneNode(true);
      this.root = root;
      root.id = `iv-pane-${id}`;
      root.dataset.thread = id;
      root.setAttribute("aria-label", `${person} · ${modeLabel(mode)}`);
      root.querySelector("h2").textContent = person;
      root.querySelector(".iv-mode").textContent = modeLabel(mode);
      this.log = root.querySelector(".iv-log");
      this.question = control(root, "question");
      this.question.value = draft || "";
      const costNote = root.querySelector(".iv-cost");
      costNote.id = `iv-cost-${id}`;
      control(root, "send").setAttribute("aria-describedby", costNote.id);
      this.messages = [];
      this.notice = state.attempt ? "Delivery unconfirmed. Check the conversation before sending again." : "";
      this.tab = node("button", "", "iv-tab");
      this.tab.type = "button";
      this.tab.dataset.thread = id;
      this.tab.dataset.control = "tab";
      this.tab.setAttribute("aria-controls", root.id);
      const mark = node("span", person.split(/\s+/).slice(0,2).map(word => word[0]).join(""), "iv-initials");
      mark.setAttribute("aria-hidden", "true");
      const hue = [...person].reduce((n, letter) => (31*n + letter.codePointAt(0)) % 360, 0);
      mark.style.backgroundColor = `hsl(${hue} 48% 85%)`;
      this.tab.append(mark, node("b", person), node("small", modeLabel(mode)));
      dock.tabs.append(this.tab);
      dock.stage.append(root);
      this.tab.onclick = () => dock.open(state);
      control(root, "minimize").onclick = () => dock.fold(state, false);
      control(root, "close").onclick = () => dock.fold(state, true);
      control(root, "settings").onclick = () => dock.checkConfig();
      this.confirm = root.querySelector(".iv-confirm");
      this.confirm.querySelector("strong").textContent = `Erase this chat with ${person}?`;
      control(root, "erase").onclick = () => this.confirmErase(true);
      control(root, "keep").onclick = () => this.confirmErase(false);
      control(root, "confirm-erase").onclick = () => this.erase();
      this.question.oninput = () => {
        state.draft = this.question.value;
        dock.save();
        this.controls();
      };
      root.querySelector("form").onsubmit = event => {
        event.preventDefault();
        this.send();
      };
      this.history([]);
    }

    confirmErase(show) {
      this.confirm.hidden = !show;
      control(this.root, "erase").hidden = show;
      this.root.querySelector("form").hidden = show;
      this.confirm.querySelector("[role=alert]").textContent = "";
      this.eraseAfter = this.messages.at(-1)?.id ?? null;
      control(this.root, show ? "keep" : "erase").focus();
    }

    async erase() {
      if (this.busy || this.erasing || this.confirm.hidden) return;
      this.erasing = true;
      this.controls();
      const {dock, state} = this;
      try {
        const res = await fetch("erase-interview", {method:"POST", redirect:"error",
          headers:{"Content-Type":"application/json"}, body:JSON.stringify({
            run_id:dock.run, thread_id:state.id, after:this.eraseAfter
          })});
        const result = await res.json();
        if (!res.ok || result.erased !== state.id) throw new Error(result.error || "Erasure was not confirmed.");
        dock.forget(state.id);
      } catch (error) {
        this.confirm.querySelector("[role=alert]").textContent =
          `Could not confirm erasure. ${error.message} Keep the chat and review it before retrying.`;
      } finally {
        this.erasing = false;
        this.controls();
      }
    }

    history(messages) {
      const signature = JSON.stringify(messages.map(m => [m.id, m.status, m.question, m.reply, m.error]));
      if (signature === this.signature) return;
      const {state, log} = this;
      const atEnd = !this.messages.length || log.scrollHeight - log.scrollTop - log.clientHeight < 20;
      this.signature = signature;
      this.messages = messages;
      const content = document.createDocumentFragment();
      if (!messages.length) {
        const empty = node("div", "", "iv-empty");
        empty.append(node("strong", "No questions yet"), node("p", state.mode === "memory"
          ? "This participant starts with their saved memory of the run."
          : "This participant starts from their profile, without memories of the run."));
        content.append(empty);
      }
      for (const m of messages) {
        const turn = node("div", "", "iv-turn");
        turn.append(node("b", "You"), node("p", m.question), node("b", state.person));
        if (m.status === "answered") turn.append(node("p", m.reply, "iv-reply"));
        else turn.append(node("p", m.status === "pending" ? "Waiting for a reply…" :
          (m.error || "No reply was saved. This question was not retried."), "iv-outcome"));
        content.append(turn);
      }
      log.replaceChildren(content);
      if (atEnd) {
        this.scrollOnOpen = !log.clientHeight;
        log.scrollTop = log.scrollHeight;
      }
      if (state.attempt && messages.some(m => m.id === state.attempt.key)) {
        if (this.question.value.trim() === state.attempt.question) state.draft = this.question.value = "";
        delete state.attempt;
        this.notice = "";
        this.dock.save();
      }
    }

    controls() {
      const {dock, root, state} = this;
      const participant = dock.cast.find(p => p.name === state.person);
      const available = participant && (state.mode === "fresh" || participant.memory);
      const pending = this.messages.at(-1)?.status === "pending";
      control(root, "erase").disabled = Boolean(this.busy || pending);
      control(root, "confirm-erase").disabled = Boolean(this.busy || this.erasing || pending);
      control(root, "keep").disabled = Boolean(this.erasing);
      control(root, "close").disabled = Boolean(this.busy || this.erasing);
      const config = dock.config?.participants ? dock.config.participants[state.person] : dock.config;
      const ready = Boolean(available && config?.model && !this.busy && !pending);
      this.question.readOnly = Boolean(!available || this.busy);
      control(root, "send").disabled = !(ready && this.question.value.trim());
      control(root, "settings").hidden = !available || !(dock.configError || config?.error);
      root.querySelector(".iv-settings span").textContent = !available ? "Saved conversation" : config?.model ?
        `Simulation model: ${config.backend} · ${config.model}` : (config?.error || dock.configError || "Checking simulation model…");
      root.querySelector(".iv-status").textContent = !available ? "Read only · this starting point is unavailable." :
        this.busy ? "Sending…" : pending ? "Turn in progress" : this.notice;
    }

    async send() {
      const {dock, state} = this;
      this.controls();
      if (control(this.root, "send").disabled) return;
      const question = this.question.value.trim();
      const after = this.messages.at(-1)?.id ?? null;
      const {backend, model} = dock.config.participants ? dock.config.participants[state.person] : dock.config;
      const old = state.attempt;
      const key = old && old.question === question && old.after === after &&
        old.backend === backend && old.model === model ? old.key : crypto.randomUUID();
      state.attempt = {key, after, question, backend, model};
      this.busy = true;
      this.notice = "";
      dock.save();
      this.controls();
      try {
        const res = await fetch("interview-turn", {method:"POST", redirect:"error",
          headers:{"Content-Type":"application/json"}, body:JSON.stringify({
            ...state.attempt, run_id:dock.run, person:state.person, mode:state.mode,
            thread_id:state.id, allow_model_calls:true
          })});
        const thread = await res.json();
        if (!res.ok) throw new Error(thread.error || "The server could not confirm this turn.");
        if (thread.id !== state.id || thread.run_id !== dock.run || thread.person !== state.person ||
            thread.mode !== state.mode || !thread.messages?.some(m => m.id === key))
          throw new Error("The server did not confirm this question.");
        dock.accept(thread);
      } catch (error) {
        this.notice = (error instanceof TypeError || error instanceof SyntaxError ?
          "Delivery unconfirmed. Check the conversation." : error.message) + " Not automatically retried.";
        dock.config = null;
        dock.configError = "Review model settings before sending.";
      } finally {
        this.busy = false;
        dock.updateControls();
        dock.save();
      }
    }
  }

  class Dock {
    constructor(root, data) {
      this.root = root;
      this.run = data.run;
      this.stage = root.querySelector(".iv-stage");
      this.tabs = root.querySelector(".iv-tabs");
      this.picker = root.querySelector(".iv-picker");
      this.person = control(root, "person");
      this.startForm = this.picker.querySelector(".iv-start");
      this.startForm.onchange = () => { control(this.startForm, "start").disabled = !this.startForm.elements["iv-memory"].value; };
      this.startForm.onsubmit = e => {
        e.preventDefault();
        const person = this.person.value, mode = this.startForm.elements["iv-memory"].value;
        const member = this.cast.find(p => p.name === person);
        if (member && (mode === "fresh" || (mode === "memory" && member.memory)))
          this.open({id:crypto.randomUUID(), person, mode});
      };
      this.launch = control(root, "launch");
      this.threads = new Map();
      this.erased = new Set();
      this.panes = new Map();
      this.storage = `tinytroupe:interview-dock:${document.querySelector("main").dataset.study}:${data.run}`;
      try { this.ui = JSON.parse(sessionStorage.getItem(this.storage)); } catch {}
      if (!Array.isArray(this.ui?.panes)) this.ui = {panes:[], active:null, picker:false};
      this.launch.onclick = () => this.togglePicker(!this.ui.picker);
      control(root, "dismiss").onclick = () => this.togglePicker(false);
      this.person.onchange = () => { this.ui.person = this.person.value; this.choices(); this.save(); };
      root.onkeydown = e => {
        if (e.key !== "Escape") return;
        if (this.ui.picker) this.togglePicker(false);
        else if (e.target.closest(".iv-confirm")) control(e.target.closest(".iv-pane"), "keep").click();
        else if (e.target.closest(".iv-pane")) this.fold(this.panes.get(e.target.closest(".iv-pane").dataset.thread).state, false);
      };
      root.onfocusin = e => {
        const id = e.target.closest(".iv-pane")?.dataset.thread;
        if (id && id !== this.ui.active) { this.ui.active = id; this.layout(); }
        this.rememberFocus(e.target);
      };
      this.focusListener = e => { if (!root.contains(e.target)) this.rememberFocus(null); };
      document.addEventListener("focusin", this.focusListener);
      this.pagehide = () => this.rememberFocus(document.activeElement);
      window.addEventListener("pagehide", this.pagehide);
      this.resize = () => this.layout();
      compact.addEventListener("change", this.resize);
      this.sync(data);
      root.hidden = false;
      this.layout();
      this.revealActive();
      const saved = this.ui.focus;
      if (saved) {
        const pane = this.panes.get(saved.id);
        const el = saved.control === "tab" ? pane?.tab : control(pane?.root || root, saved.control);
        if (el?.getClientRects().length) {
          el.focus({preventScroll:true});
          if (el.tagName === "TEXTAREA") el.setSelectionRange(saved.start, saved.end);
        }
      }
      if (this.ui.panes.some(s => s.listed && !s.minimized)) this.checkConfig();
    }

    destroy() {
      this.checking?.abort();
      document.removeEventListener("focusin", this.focusListener);
      window.removeEventListener("pagehide", this.pagehide);
      compact.removeEventListener("change", this.resize);
      this.root.remove();
    }

    save() {
      try { sessionStorage.setItem(this.storage, JSON.stringify(this.ui)); } catch {}
    }

    rememberFocus(el) {
      this.ui.focus = el && this.root.contains(el) && el.dataset.control ?
        {id:el.closest("[data-thread]")?.dataset.thread, control:el.dataset.control,
          start:el.selectionStart, end:el.selectionEnd} : null;
      this.save();
    }

    sync(data) {
      this.cast = data.cast;
      const readOnly = !this.cast.length;
      this.launch.querySelector("b").hidden = readOnly;
      this.launch.querySelector("span").textContent = readOnly ? "Saved chats" : "New chat";
      this.launch.title = this.picker.querySelector("h2").textContent =
        readOnly ? "Saved participant chats" : "Start a participant chat";
      this.picker.querySelector("p").textContent = readOnly ?
        "Choose a participant to read an earlier conversation." : "Choose who to talk to. Each chat gets its own place in the dock.";
      for (const id of data.erased || []) {
        if (!this.erased.has(id)) this.forget(id, false);
      }
      for (const state of this.ui.panes) {
        if (state.listed && !this.panes.has(state.id)) this.panes.set(state.id, new Pane(this, state));
      }
      for (const thread of data.threads) this.accept(thread);
      const people = [...new Set([...this.cast.map(p => p.name), ...[...this.threads.values()].map(t => t.person)])];
      if (JSON.stringify(people) !== this.person.dataset.names) {
        this.person.replaceChildren(...people.map(name => new Option(name, name)));
        this.person.dataset.names = JSON.stringify(people);
        if (people.includes(this.ui.person)) this.person.value = this.ui.person;
      }
      this.choices();
      this.updateControls();
    }

    accept(thread) {
      if (this.erased.has(thread.id)) return;
      // A page poll can arrive behind the POST response. Never rewind the displayed history.
      const prior = this.threads.get(thread.id);
      if (prior && (prior.messages.length > thread.messages.length ||
          (prior.messages.length === thread.messages.length && thread.messages.at(-1)?.status === "pending" &&
           prior.messages.at(-1)?.status !== "pending"))) return;
      this.threads.set(thread.id, thread);
      this.panes.get(thread.id)?.history(thread.messages);
    }

    updateControls() { for (const pane of this.panes.values()) pane.controls(); }

    offline() {
      this.checking?.abort();
      this.config = null;
      this.configError = "Studio disconnected. Check settings after reconnecting.";
      this.updateControls();
    }

    async checkConfig() {
      if (this.checking) return;
      const request = this.checking = new AbortController();
      const timeout = setTimeout(() => request.abort(), 10000);
      this.config = this.configError = null;
      this.updateControls();
      try {
        const res = await fetch("interview-config", {cache:"no-store", redirect:"error", signal:request.signal});
        const data = await res.json();
        if (!res.ok || data.error || data.ready === false ||
            (!data.participants && ![data.backend, data.model].every(v => typeof v === "string" && v.trim())))
          throw new Error(data.error || "Model settings are not ready.");
        if (data.run_id !== this.run) throw new Error("Simulation model not confirmed for this run. Reopen Studio before interviewing.");
        this.config = data;
      } catch (error) {
        this.configError ||= error instanceof SyntaxError || error instanceof TypeError || request.signal.aborted
          ? "Model settings unavailable." : error.message;
      } finally {
        clearTimeout(timeout);
        this.checking = null;
        this.updateControls();
      }
    }

    choices(resetMemory = false) {
      const person = this.person.value;
      const member = this.cast.find(p => p.name === person);
      const choices = this.picker.querySelector(".iv-choices");
      const form = this.startForm;
      form.hidden = !member;
      const memoryKey = JSON.stringify([person, member?.memory]);
      if (resetMemory || form.dataset.for !== memoryKey) {
        form.dataset.for = memoryKey;
        const [memory, fresh] = form.querySelectorAll("input");
        memory.disabled = !member?.memory;
        fresh.checked = false;
        memory.checked = !memory.disabled;
        control(form, "start").disabled = !memory.checked;
        control(form, "memory-hint").textContent = memory.checked ?
          "Default · Remember what happened during the simulation." :
          "Unavailable · No simulation memory was saved for this participant.";
      }
      const buttons = [];
      const closed = new Map([...this.threads.values(), ...this.ui.panes]
        .filter(t => t.person === person && !this.panes.has(t.id)).map(t => [t.id, t]));
      if (closed.size) buttons.push(node("h3", "Reopen a chat"));
      for (const {id, mode} of closed.values()) {
        const b = node("button", "", "iv-choice");
        b.type = "button";
        b.dataset.control = `open-${id}`;
        const messages = this.threads.get(id)?.messages || [];
        const title = node("strong", modeLabel(mode));
        b.append(title, node("small", messages.at(-1)?.question || "Unsent chat"), node("span", "›", "iv-arrow"));
        b.onclick = () => this.open({id, person, mode});
        buttons.push(b);
      }
      const signature = JSON.stringify([person, ...buttons.map(b => [b.dataset.control, b.textContent])]);
      if (signature !== choices.dataset.signature) {
        const focus = choices.contains(document.activeElement) && document.activeElement.dataset.control;
        choices.replaceChildren(...buttons);
        choices.dataset.signature = signature;
        if (focus) (control(choices, focus) || this.person).focus({preventScroll:true});
      }
      this.picker.querySelector(".iv-memory-note").textContent = member ?
        "Each chat remembers its own conversation. Neither choice changes the original simulation." :
        "Saved interviews are read only.";
    }

    togglePicker(visible) {
      this.ui.picker = visible;
      this.choices(visible);
      this.layout();
      (visible ? this.person : this.launch).focus({preventScroll:true});
      this.save();
    }

    open({id, person, mode}) {
      let pane = this.panes.get(id);
      if (!pane) {
        const state = this.ui.panes.find(s => s.id === id) || {id, person, mode, draft:""};
        if (!this.ui.panes.includes(state)) this.ui.panes.push(state);
        pane = new Pane(this, state);
        this.panes.set(id, pane);
        pane.history(this.threads.get(id)?.messages || []);
      }
      pane.state.listed = true;
      pane.state.minimized = this.ui.picker = false;
      this.ui.active = id;
      this.layout();
      this.revealActive();
      pane.question.focus({preventScroll:true});
      this.save();
      if (!this.config && this.cast.some(p => p.name === person)) this.checkConfig();
      this.updateControls();
    }

    fold(state, close) {
      state.minimized = true;
      if (close) {
        state.listed = false;
        this.unmountPane(state.id);
      }
      if (state.id === this.ui.active)
        this.ui.active = this.ui.panes.find(s => s.listed && !s.minimized)?.id || null;
      this.layout();
      (close ? this.launch : this.panes.get(state.id).tab).focus({preventScroll:true});
      this.save();
    }

    unmountPane(id) {
      const pane = this.panes.get(id);
      pane?.root.remove();
      pane?.tab.remove();
      this.panes.delete(id);
    }

    forget(id, focus = true) {
      const pane = this.panes.get(id);
      const restoreFocus = focus || pane?.root.contains(document.activeElement) || pane?.tab === document.activeElement;
      this.erased.add(id);
      this.threads.delete(id);
      this.unmountPane(id);
      this.ui.panes = this.ui.panes.filter(s => s.id !== id);
      if (this.ui.focus?.id === id) this.ui.focus = null;
      if (this.ui.active === id) this.ui.active = this.ui.panes.find(s => s.listed && !s.minimized)?.id ?? null;
      this.choices();
      this.layout();
      if (restoreFocus) (this.panes.get(this.ui.active)?.tab || this.launch).focus({preventScroll:true});
      this.save();
    }

    revealActive() {
      const pane = this.panes.get(this.ui.active);
      if (!pane || this.ui.picker) return;
      for (const el of [pane.root, pane.tab]) {
        if (!el.hidden) el.scrollIntoView({block:"nearest", inline:"nearest"});
      }
    }

    layout() {
      this.stage.hidden = this.ui.picker;
      this.picker.hidden = !this.ui.picker;
      this.launch.setAttribute("aria-expanded", String(this.ui.picker));
      this.root.classList.toggle("iv-has-tabs", this.ui.panes.some(s => s.listed));
      for (const [id, pane] of this.panes) {
        const active = id === this.ui.active;
        const peers = this.ui.panes.filter(s => s.person === pane.state.person && s.mode === pane.state.mode);
        const label = modeLabel(pane.state.mode) + (peers.length > 1 ? ` · ${peers.indexOf(pane.state) + 1}` : "");
        pane.tab.querySelector("small").textContent = pane.root.querySelector(".iv-mode").textContent = label;
        pane.tab.hidden = !pane.state.listed;
        pane.root.hidden = !pane.state.listed || pane.state.minimized || (compact.matches && !active);
        pane.tab.setAttribute("aria-expanded", String(!pane.root.hidden && !this.ui.picker));
        pane.tab.classList.toggle("iv-current", active && !this.ui.picker);
        if (pane.scrollOnOpen && pane.log.clientHeight) {
          pane.log.scrollTop = pane.log.scrollHeight;
          pane.scrollOnOpen = false;
        }
      }
    }
  }

  let dock;
  function mount(page) {
    const root = page?.getElementById("interview-dock");
    const data = root && JSON.parse(root.dataset.state);
    if (dock && data && data.run === dock.run) { dock.sync(data); return; }
    dock?.destroy();
    dock = null;
    if (root) {
      if (page !== document) document.body.append(root);
      dock = new Dock(root, data);
    }
  }
  mount(document);
  document.addEventListener("studio:offline", () => dock?.offline());
  document.addEventListener("studio:interviews", e => mount(e.detail));
})();
