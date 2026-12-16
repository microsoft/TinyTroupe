(() => {
  const byId = id => document.getElementById(id);
  const make = (tag, text) => Object.assign(document.createElement(tag), {textContent:text});
  const pageSize = 8;
  let run, state;
  function mount() {
    const files = byId("participant-files");
    if (!files?.hasAttribute("data-members")) return;
    const current = document.querySelector("main").dataset.run;
    if (current !== run) {
      run = current;
      state = {query:"", group:"", outcome:"", page:0, open:new Set(), cursor:null};
    }
    const members = JSON.parse(files.dataset.members);
    const search = byId("sample-search"), group = byId("sample-group"), outcome = byId("sample-outcome");
    const groupOf = m => m.group || "Not recorded";
    search.value = state.query;
    group.value = state.group;
    outcome.value = state.outcome;
    function list() {
      Object.assign(state, {query:search.value, group:group.value, outcome:outcome.value});
      const q = state.query.trim().toLocaleLowerCase();
      const matches = members.slice(0,state.limit ?? members.length).filter(m => (!state.group || state.group === groupOf(m)) &&
        (!state.stratum || state.stratum === m.stratum) &&
        (!state.outcome || state.outcome === String(m.outcome)) &&
        (!q || `${m.name} ${m.bio || ""}`.toLocaleLowerCase().includes(q)));
      state.page = Math.max(0, Math.min(state.page, Math.ceil(matches.length/pageSize)-1));
      const start = state.page*pageSize, end = Math.min(start+pageSize, matches.length);
      const scope = byId("sample-scope");
      scope.textContent = [state.stratum, state.limit != null ? `First ${state.limit} generation events` : ""].filter(Boolean).join(" · ");
      scope.hidden = !scope.textContent;
      byId("sample-reset").hidden = !(scope.textContent || q || state.group || state.outcome);
      byId("sample-count").textContent = matches.length ? `Showing ${start+1}–${end} of ${matches.length} agents` :
        "No matches. Try another name or clear a filter.";
      const cards = matches.slice(start,end).map(m => {
        const d = document.createElement("details"), head = make("summary",m.name);
        d.open = state.open.has(m.name);
        head.append(make("small", [groupOf(m), m.outcome == null ? "" : `${outcome.labels[0].firstChild.textContent}: ${m.outcome}`].filter(Boolean).join(" · ")));
        d.append(head, make("p", m.bio || "No public profile published."));
        if (m.stratum) d.append(make("strong","Sampling group"),make("p",m.stratum));
        if (m.note) d.append(make("strong","Extractor’s interpretation"),make("p",m.note));
        if (m.at) d.append(make("small",`Generation log · ${m.at}`));
        if (m.turn && byId(m.turn)) {
          const link = make("a","Read the recorded turn ↗");
          link.href = `#${encodeURIComponent(m.turn)}`;
          link.onclick = () => { files.open = false; };
          d.append(link);
        }
        d.ontoggle = () => { if (d.isConnected) d.open ? state.open.add(m.name) : state.open.delete(m.name); };
        return d;
      });
      byId("sample-list").replaceChildren(...cards);
      byId("sample-prev").disabled = !start;
      byId("sample-next").disabled = end >= matches.length;
    }
    for (const el of [search,group,outcome]) el.oninput = () => { state.page=0; list(); };
    byId("sample-prev").onclick = () => { --state.page; list(); };
    byId("sample-next").onclick = () => { ++state.page; list(); };
    function browse(band="", name="", limit=null, stratum="") {
      group.value = band; search.value = name; outcome.value = ""; state.page=0; state.limit=limit; state.stratum=stratum;
      if (name) state.open.add(name);
      list(); files.open = true; search.focus({preventScroll:true});
    }
    for (const btn of document.querySelectorAll("[data-browse-group]"))
      btn.onclick = () => browse(btn.dataset.browseGroup, "", btn.dataset.browseGroup ? state.cursor : null);
    for (const btn of document.querySelectorAll("[data-browse-stratum]"))
      btn.onclick = () => browse("", "", null, btn.dataset.browseStratum);
    for (const btn of document.querySelectorAll("[data-browse-person]"))
      btn.onclick = () => browse("", btn.dataset.browsePerson);
    byId("sample-reset").onclick = () => browse();
    list();

    const cursor = byId("sample-cursor");
    if (!cursor) return;
    cursor.value = state.cursor ?? members.length;
    function frame() {
      const n = Number(cursor.value), recent = members[n-1], seen = new Map();
      for (const m of members.slice(0,n)) seen.set(groupOf(m), (seen.get(groupOf(m)) || 0)+1);
      byId("sample-position").textContent = `${n} of ${members.length}`;
      byId("sample-moment").textContent = recent ? `Latest at this point: ${recent.name}${recent.at ? ` · ${recent.at}` : ""}` :
        "Before the first agent was generated.";
      for (const tr of document.querySelectorAll("tr[data-band]")) {
        const count = seen.get(tr.dataset.band) || 0;
        tr.querySelector("[data-seen]").textContent = count;
        tr.querySelector(".actual").style.width = `${100*count/Number(tr.closest("table").dataset.maximum)}%`;
        const browseBand = tr.querySelector("button");
        if (browseBand) browseBand.disabled = !count;
      }
      byId("sample-inspect-latest").disabled = !recent;
      byId("sample-inspect-latest").onclick = () => browse("",recent.name);
      cursor.setAttribute("aria-valuetext",`${n} of ${members.length} published profiles`);
    }
    cursor.oninput = () => { state.cursor = +cursor.value === members.length ? null : +cursor.value; frame(); };
    frame();
  }
  mount();
  document.addEventListener("studio:rendered", mount);
})();
