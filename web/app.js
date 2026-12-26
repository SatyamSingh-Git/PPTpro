// ============================================================================
// DeckForge — Executive UI controller.
// Three screens (Home / Editor / Present) over ONE Intent-IR deck object.
// Every edit mutates state.deck → autosave + live re-render through the same
// engine that exports. All existing backend features are wired into the panel
// that docs/ui-spec.md assigns them.
// ============================================================================
import { FIELD_SPECS, fieldEditor, setFormReload } from "/forms.js";

// ── tiny DOM helpers ─────────────────────────────────────────────────────────
const $  = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

function el(tag, attrs = {}, ...kids){
  const e = document.createElement(tag);
  for(const [k, v] of Object.entries(attrs)){
    if(v == null || v === false) continue;
    if(k === "class") e.className = v;
    else if(k === "html") e.innerHTML = v;
    else if(k.startsWith("on") && typeof v === "function") e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  for(const kid of kids.flat()){ if(kid != null && kid !== false) e.append(kid.nodeType ? kid : document.createTextNode(kid)); }
  return e;
}
// material-symbols span
const ic = (name, cls = "") => el("span", { class: "material-symbols-outlined " + cls }, name);

function toast(msg, kind = ""){
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show " + kind;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => (t.className = "toast"), 2800);
}

const slug = s => (s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 48);

function timeAgo(sec){
  if(!sec) return "just now";
  const d = Date.now()/1000 - sec;
  if(d < 60) return "just now";
  if(d < 3600) return Math.floor(d/60) + "m ago";
  if(d < 86400) return Math.floor(d/3600) + "h ago";
  if(d < 86400*7) return Math.floor(d/86400) + "d ago";
  return new Date(sec*1000).toLocaleDateString();
}

// engine icon names (deckforge assets.icon set) — for bento/stack icon fields.
// Catalogue (63 glyphs) is the source of truth; any free-text name also resolves
// semantically server-side (/api/icons/search), so unknown names map to a sensible
// glyph instead of the placeholder.
const ICONS = ["layers","shield","wand","target","bar","globe","type","palette",
  "grid","gauge","code","check","x","arrow-right","rocket","zap","lock","users","user","chart",
  "sparkles","star","heart","eye","clock","lightbulb","dollar","trending-up","trending-down",
  "calendar","mail","phone","settings","search","cloud","database","flag","award","briefcase",
  "message","link","download","upload","refresh","alert","info","thumbs-up","key","map-pin",
  "filter","book","leaf","pie","activity","building","compass","box","truck","scale","puzzle","split","cpu"];

// material-symbol per archetype (thumbnails / add-slide / cards)
const ARCH_ICON = {
  cover:"title", section:"format_list_numbered", agenda:"format_list_bulleted", kpi:"insights",
  stat:"target", bento:"grid_view", comparison:"compare_arrows", process:"linear_scale",
  timeline:"timeline", funnel:"filter_alt", pyramid:"change_history", cycle:"sync",
  diagram:"account_tree", dashboard:"dashboard", table:"table_chart", gantt:"view_timeline",
  split:"vertical_split", chart:"bar_chart", pricing:"sell", quote:"format_quote", cta:"campaign",
};

// ── API ──────────────────────────────────────────────────────────────────────
const api = {
  async get(p){ const r = await fetch(p); if(!r.ok) throw new Error(await errText(r)); return r.json(); },
  async post(p, body){ const r = await fetch(p, { method:"POST", headers:{ "Content-Type":"application/json" }, body: JSON.stringify(body) }); if(!r.ok) throw new Error(await errText(r)); return r.json(); },
  async put(p, body){ const r = await fetch(p, { method:"PUT", headers:{ "Content-Type":"application/json" }, body: JSON.stringify(body) }); if(!r.ok) throw new Error(await errText(r)); return r.json(); },
  async del(p){ const r = await fetch(p, { method:"DELETE" }); if(!r.ok) throw new Error(await errText(r)); return r.json(); },
  async blob(p, body){ const r = await fetch(p, { method:"POST", headers:{ "Content-Type":"application/json" }, body: JSON.stringify(body) }); if(!r.ok) throw new Error(await errText(r)); return r.blob(); },
  async upload(p, file){ const fd = new FormData(); fd.append("file", file); const r = await fetch(p, { method:"POST", body: fd }); if(!r.ok) throw new Error(await errText(r)); return r.json(); },
};
async function errText(r){ try{ return (await r.json()).detail || r.statusText; }catch{ return r.statusText || ("HTTP " + r.status); } }

// ── global state ──────────────────────────────────────────────────────────────
const state = {
  id: null,            // server deck id
  deck: null,          // the IR object
  idx: 0,              // selected slide index
  themes: [],
  archetypes: [],
  status: { mode:"deterministic", llm:false, label:"Built-in AI", model:"", version:"" },
  activeTool: null,    // slides | ai | design | data | review | null
  filmOpen: true,
  quality: null,       // latest /api/critique result (drives the per-slide Fix button + filmstrip dots)
  themeMode: null,     // theme gallery: light | dark (top level)
  themeSub: "all",     // theme gallery sub-category: all | minimal | corporate | tech | bold | elegant | creative
  editScope: { mode: "one" },   // AI command scope: one | all | some(set[])
};

// ============================================================================
// MODAL SYSTEM  (text input / choice / confirm / working)
// ============================================================================
function modal({ title, sub, body, foot, wide, onClose }){
  const host = $("#modalHost");
  const back = el("div", { class: "modal-back" });
  const box  = el("div", { class: "modal" + (wide ? " wide" : "") });
  if(title) box.append(el("div", { class: "modal-h" }, title));
  if(sub)   box.append(el("div", { class: "modal-sub" }, sub));
  if(body)  box.append(body);
  if(foot)  box.append(foot);
  back.append(box);
  host.append(back);
  requestAnimationFrame(() => back.classList.add("open"));
  const close = (val) => {
    back.classList.remove("open");
    setTimeout(() => back.remove(), 180);
    if(onClose) onClose(val);
  };
  back.addEventListener("mousedown", e => { if(e.target === back) close(undefined); });
  document.addEventListener("keydown", function esc(e){
    if(!document.body.contains(back)){ document.removeEventListener("keydown", esc); return; }
    if(e.key === "Escape"){ close(undefined); document.removeEventListener("keydown", esc); }
  });
  return { back, box, close };
}

function modalText({ title, sub, value = "", placeholder = "", multiline = false, okLabel = "OK", number = false }){
  return new Promise(resolve => {
    let settled = false;
    const input = multiline
      ? el("textarea", { placeholder })
      : el("input", { type: number ? "number" : "text", placeholder, value });
    if(!multiline) input.value = value; else input.value = value;
    const body = el("div", { class: "modal-body" }, input);
    const ok = el("button", { class: "btn primary" }, okLabel);
    const cancel = el("button", { class: "btn" }, "Cancel");
    const foot = el("div", { class: "modal-foot" }, cancel, ok);
    const m = modal({ title, sub, body, foot, onClose: v => { if(!settled){ settled = true; resolve(null); } } });
    const done = v => { if(settled) return; settled = true; m.close(); resolve(v); };
    ok.addEventListener("click", () => done(input.value));
    cancel.addEventListener("click", () => done(null));
    input.addEventListener("keydown", e => {
      if(e.key === "Enter" && (!multiline || e.metaKey || e.ctrlKey)){ e.preventDefault(); done(input.value); }
    });
    setTimeout(() => { input.focus(); input.select && input.select(); }, 60);
  });
}

function modalConfirm({ title, sub, okLabel = "Confirm", danger = false }){
  return new Promise(resolve => {
    let settled = false;
    const ok = el("button", { class: "btn " + (danger ? "danger" : "primary") }, okLabel);
    const cancel = el("button", { class: "btn" }, "Cancel");
    const foot = el("div", { class: "modal-foot" }, cancel, ok);
    const m = modal({ title, sub, foot, onClose: () => { if(!settled){ settled = true; resolve(false); } } });
    const done = v => { if(settled) return; settled = true; m.close(); resolve(v); };
    ok.addEventListener("click", () => done(true));
    cancel.addEventListener("click", () => done(false));
  });
}

// choices: [{icon, label, desc, value}]
function modalChoice({ title, sub, choices }){
  return new Promise(resolve => {
    let settled = false;
    const list = el("div", { class: "modal-choices" });
    const m = modal({ title, sub, body: list, onClose: () => { if(!settled){ settled = true; resolve(null); } } });
    const done = v => { if(settled) return; settled = true; m.close(); resolve(v); };
    choices.forEach(c => list.append(el("button", { class: "modal-choice", onclick: () => done(c.value) },
      c.icon ? ic(c.icon) : null,
      el("span", {}, el("b", {}, c.label), c.desc ? el("small", {}, c.desc) : null))));
  });
}

function modalWorking(label){
  const body = el("div", { class: "modal-body" },
    el("div", { class: "loading-block" }, el("span", { class: "spinner" }), label || "Working…"));
  const m = modal({ body });
  m.back.style.pointerEvents = "auto";
  // non-dismissable: swallow backdrop clicks
  m.back.addEventListener("mousedown", e => e.stopPropagation(), true);
  return { setLabel(t){ $(".loading-block", body).lastChild.textContent = t; }, close: () => m.close() };
}

// ============================================================================
// BOOT + ROUTING
// ============================================================================
async function boot(){
  try{
    const [st, themes, archs, fmts] = await Promise.all([
      api.get("/api/status"), api.get("/api/themes"), api.get("/api/archetypes"),
      api.get("/api/formats").catch(() => [])]);
    state.status = st; state.themes = themes; state.archetypes = archs; state.formats = fmts || [];
  }catch(e){
    toast("Could not reach the server: " + e.message, "err");
  }
  setEngineBadges();
  setFormReload(() => renderInspector());
  wireHome();
  wireEditorChrome();
  wirePresent();
  wireCoachOverlay();
  wireGlobalKeys();
  window.addEventListener("hashchange", route);
  await route();
}

function setEngineBadges(){
  const st = state.status;
  const txt = st.label + (st.llm && st.model ? " · " + st.model : "");
  const hb = $("#homeEngineBadge"); hb.textContent = st.llm ? txt : st.label;
  hb.title = st.llm ? ("Generating with " + txt) : "Built-in deterministic generator — add a DEEPSEEK_API_KEY to .env for AI generation.";
  const eb = $("#edEngineBadge"); eb.textContent = ""; eb.append(ic("bolt", "text-[14px]"), document.createTextNode(st.llm ? txt : st.label));
  eb.title = hb.title;
}

async function route(){
  const h = location.hash || "#home";
  const m = h.match(/^#\/deck\/([a-z0-9]+)/i);
  if(m){
    await openDeck(m[1]);
  }else{
    showHome();
  }
}
const go = hash => { if(location.hash === hash) route(); else location.hash = hash; };

function showScreen(name){
  $("#screen-home").classList.toggle("hidden", name !== "home");
  $("#screen-editor").classList.toggle("hidden", name !== "editor");
  if(name !== "present") $("#screen-present").classList.add("hidden");
}

// ============================================================================
// HOME SCREEN
// ============================================================================
function wireHome(){
  $("#homeBtnGenerate").addEventListener("click", homeGenerate);
  $("#homePrompt").addEventListener("keydown", e => { if(e.key === "Enter" && (e.metaKey || e.ctrlKey)) homeGenerate(); });
  $("#homeBtnBlank").addEventListener("click", createBlank);
  $("#homeBtnImportPptx").addEventListener("click", () => $("#pptxFile").click());
  $("#pptxFile").addEventListener("change", importPptx);
  $("#homeBtnImportUrl").addEventListener("click", importUrl);
  $("#homeBtnImportText").addEventListener("click", importText);
  $("#homeBtnFromAnything").addEventListener("click", fromAnything);
  $("#homeBtnMakeTemplate").addEventListener("click", () => $("#tmplPptxFile").click());
  $("#tmplPptxFile").addEventListener("change", makeTemplateFromPptx);
  $("#homeBtnRefresh").addEventListener("click", renderLibrary);
  $("#homeBtnSettings").addEventListener("click", openSettings);
  $("#homeResearchBtn").addEventListener("click", toggleResearch);
  $("#homeGenWeb").addEventListener("click", generateFromWeb);
}

// "Generate from web": research the topic, synthesize a fact-rich brief, and write
// it INTO the main prompt box. The user reviews/edits it, then clicks Generate to
// build the deck from it. Research happens here (once), so we disarm the toggle so
// Generate doesn't research again.
async function generateFromWeb(){
  const prompt = ($("#homePrompt").value || "").trim();
  if(!prompt){ toast("Type your topic in the box above first", "err"); $("#homePrompt").focus(); return; }
  const sources = ($("#homeSources").value || "").split(/\s+/).map(s => s.trim()).filter(s => /^https?:\/\//.test(s));
  const agentic = $("#homeAgentic") && $("#homeAgentic").checked;
  const btn = $("#homeGenWeb"), stat = $("#homeFindStatus"), list = $("#homeSourcesList");
  const old = btn.innerHTML; btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> ' + (agentic ? "Researching…" : "Searching…");
  stat.textContent = agentic
    ? "DeepSeek is searching & reading sources, then writing a brief… (~20-40s)"
    : "Searching the web & writing a researched brief…";
  list.classList.add("hidden"); list.innerHTML = "";
  try{
    const r = await api.post("/api/research/brief", { prompt, sources, agentic });
    if(!r.used){
      stat.textContent = "No sources found — try rephrasing your topic, or paste URLs above.";
      return;
    }
    $("#homePrompt").value = r.text;                  // researched content → the main box
    r.sources.forEach((s, i) => list.append(el("a", { class:"text-label-sm text-secondary hover:underline truncate",
      href: s.url, target:"_blank", rel:"noopener" }, `${i+1}. ${s.title || s.url}`)));
    list.classList.remove("hidden");
    stat.textContent = `Wrote a brief from ${r.used} source${r.used>1?"s":""}${r.agentic?" · deep mode":""} into your prompt above. Review it, then click Generate.`;
    // research is done & baked into the prompt — disarm the toggle so Generate won't redo it
    _researchOn = false;
    const rb = $("#homeResearchBtn"); rb.classList.remove("on"); rb.setAttribute("aria-pressed", "false");
    toast("Researched brief added to your prompt — review it, then hit Generate", "ok");
  }catch(e){ stat.textContent = "Research failed: " + e.message; }
  finally{ btn.disabled = false; btn.innerHTML = old; }
}

let _researchOn = false;
async function toggleResearch(){
  _researchOn = !_researchOn;
  const btn = $("#homeResearchBtn");
  btn.classList.toggle("on", _researchOn);
  btn.setAttribute("aria-pressed", String(_researchOn));
  $("#homeSourcesWrap").classList.toggle("hidden", !_researchOn);
  if(_researchOn){
    const hint = $("#homeResearchHint");
    hint.textContent = "Checking search providers…";
    try{
      const st = await api.get("/api/research/providers");
      const keyed = (st.providers || []).find(p => !p.keyless && p.available);
      const engine = keyed ? keyed.label : "keyless DuckDuckGo + Wikipedia (no API key needed)";
      hint.textContent = `Click “Generate from web” to research the topic and write a brief into the box above `
        + `(engine: ${engine}); then review it and click Generate to build the deck. `
        + "Tick Deep mode to let the AI search & read sources itself. Add URLs above to use specific ones.";
    }catch{ hint.textContent = ""; }
  }
}

async function showHome(){
  showScreen("home");
  $("#screen-home").classList.add("fade-in");
  setTimeout(() => $("#screen-home").classList.remove("fade-in"), 200);
  renderTemplates();
  renderMyTemplates();
  await renderLibrary();
}

async function renderTemplates(){
  const section = $("#homeTemplatesSection"), grid = $("#homeTemplateGrid");
  if(!grid) return;
  let list = [];
  try{ list = await api.get("/api/templates"); }catch{ section.classList.add("hidden"); return; }
  if(!list.length){ section.classList.add("hidden"); return; }
  grid.innerHTML = "";
  list.forEach(t => {
    const th = themeOf(t.theme_key);
    const cover = el("div", { class:"dc-cover", style:`background:${coverGradient(th)}` }, ic(ARCH_ICON.cover, ""));
    cover.lastChild.style.color = th.primary;
    grid.append(el("div", { class:"deck-card", onclick: () => useTemplate(t) }, cover,
      el("div", { class:"dc-bar" },
        el("div", { class:"dc-title" }, t.name),
        el("div", { class:"dc-meta" },
          el("span", {}, t.description || "Starter"),
          el("span", {}, ic("layers"), String(t.slides))))));
  });
  section.classList.remove("hidden");
}
async function useTemplate(t){
  const w = homeWorking("Creating from “" + t.name + "”…");
  try{ const r = await api.post("/api/templates/" + t.id + "/use", {}); w.close(); go("#/deck/" + r.id); }
  catch(e){ w.close(); toast("Could not create: " + e.message, "err"); }
}

// ── Templates extracted from your own decks (upload .pptx → reusable template) ──
async function makeTemplateFromPptx(e){
  const f = e.target.files[0]; e.target.value = "";
  if(!f) return;
  const useVision = !!(state.status && state.status.llm);   // vision/LLM classify when a provider is set
  const w = homeWorking("Building a template from “" + f.name + "”… (reading colours, fonts & layouts)");
  try{
    const fd = new FormData(); fd.append("file", f);
    const r = await fetch("/api/deck-templates/from-pptx?use_vision=" + (useVision ? "true" : "false"),
      { method:"POST", body: fd });
    if(!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const d = await r.json();
    w.close();
    toast("Template created: " + (d.template.name || ""), "ok");
    renderMyTemplates();
  }catch(err){ w.close(); toast("Could not build template: " + err.message, "err"); }
}

async function renderMyTemplates(){
  const section = $("#homeMyTemplatesSection"), grid = $("#homeMyTemplateGrid");
  if(!grid) return;
  let list = [];
  try{ list = await api.get("/api/deck-templates"); }catch{ section.classList.add("hidden"); return; }
  if(!list.length){ section.classList.add("hidden"); return; }
  grid.innerHTML = "";
  list.forEach(t => {
    const cover = el("div", { class:"dc-cover", style:`background:linear-gradient(135deg, ${t.primary}, ${t.primary}22)` },
      ic("dashboard_customize", ""));
    cover.lastChild.style.color = t.dark ? "#fff" : "#fff";
    grid.append(el("div", { class:"deck-card", onclick: () => applyTemplateModal(t) }, cover,
      el("div", { class:"dc-actions" },
        el("button", { class:"dc-act danger", title:"Delete template",
          onclick: ev => { ev.stopPropagation(); deleteMyTemplate(t); } }, ic("delete"))),
      el("div", { class:"dc-bar" },
        el("div", { class:"dc-title" }, t.name),
        el("div", { class:"dc-meta" },
          el("span", {}, "AI template"),
          el("span", {}, ic("layers"), String(t.slides))))));
  });
  section.classList.remove("hidden");
}

function applyTemplateModal(t){
  const promptInp = el("textarea", { class:"ir-editor", rows:3,
    placeholder:"What should the new deck be about? e.g. A Series-A pitch for a fintech startup" });
  const aud = el("select", { class:"bd-input" },
    ...[["general","General"],["executive","Executive"],["investor","Investor"],["sales","Sales"],["technical","Technical"]]
      .map(([v,l]) => el("option", { value:v }, "Audience: " + l)));
  const det = el("select", { class:"bd-input" },
    ...[["medium","Standard"],["less","Concise"],["detailed","Comprehensive"]]
      .map(([v,l]) => el("option", { value:v }, "Detail: " + l)));
  const body = el("div", { class:"modal-body" },
    el("p", { style:"font-size:12.5px;color:var(--on-variant);margin:0 0 8px;line-height:1.5" },
      "Regenerate a fresh, fully-editable deck on this template's layout sequence + brand."),
    promptInp,
    el("div", { style:"display:flex;gap:8px;margin-top:8px" }, aud, det));
  const ok = el("button", { class:"btn primary" }, "Generate deck");
  const cancel = el("button", { class:"btn" }, "Cancel");
  const m = modal({ title:"Use template: " + t.name, body, foot: el("div", { class:"modal-foot" }, cancel, ok) });
  cancel.addEventListener("click", () => m.close());
  ok.addEventListener("click", async () => {
    const prompt = promptInp.value.trim();
    if(!prompt){ toast("Describe the new deck first", "err"); return; }
    m.close();
    const w = homeWorking("Generating from “" + t.name + "”…");
    try{
      const r = await api.post("/api/deck-templates/" + t.id + "/apply",
        { prompt, audience: aud.value, detail: det.value, save: true });
      w.close(); go("#/deck/" + r.id);
    }catch(err){ w.close(); toast("Could not apply: " + err.message, "err"); }
  });
  setTimeout(() => promptInp.focus(), 60);
}

async function deleteMyTemplate(t){
  if(!await modalConfirm({ title:"Delete template?", sub:t.name, okLabel:"Delete", danger:true })) return;
  try{ await api.del("/api/deck-templates/" + t.id); renderMyTemplates(); toast("Template deleted", "ok"); }
  catch(e){ toast(e.message, "err"); }
}

async function renderLibrary(){
  const grid = $("#homeDeckGrid");
  grid.innerHTML = "";
  let list = [];
  try{ list = await api.get("/api/decks"); }
  catch(e){ grid.append(el("div", { class: "hint-empty" }, "Could not load decks: " + e.message)); return; }

  list.forEach(d => {
    const th = themeOf(d.theme_key);
    const cover = el("div", { class: "dc-cover", style: `background:${coverGradient(th)}` },
      ic(ARCH_ICON.cover, ""), );
    cover.lastChild.style.color = th.primary;
    const card = el("div", { class: "deck-card", onclick: () => go("#/deck/" + d.id) },
      cover,
      el("div", { class: "dc-actions" },
        el("button", { class: "dc-act", title: "Rename", onclick: e => { e.stopPropagation(); renameDeck(d); } }, ic("edit")),
        el("button", { class: "dc-act", title: "Duplicate", onclick: e => { e.stopPropagation(); duplicateDeck(d.id); } }, ic("content_copy")),
        el("button", { class: "dc-act danger", title: "Delete", onclick: e => { e.stopPropagation(); deleteDeckCard(d); } }, ic("delete"))),
      el("div", { class: "dc-bar" },
        el("div", { class: "dc-title" }, d.title || "Untitled deck"),
        el("div", { class: "dc-meta" },
          el("span", {}, "edited " + timeAgo(d.updated)),
          el("span", {}, ic("layers"), String(d.slides)))));
    grid.append(card);
  });

  // create-new card always present
  grid.append(el("div", { class: "deck-empty", onclick: createBlank },
    el("div", { class: "de-ico" }, ic("add")),
    el("div", { class: "text-title-lg text-on-surface" }, list.length ? "New blank deck" : "Create your first deck"),
    el("div", { class: "text-body-md text-on-surface-variant" }, "Start from a blank canvas.")));
}

function themeOf(key){ return state.themes.find(t => t.key === key) || state.themes[0] || { primary:"#7c5cff", secondary:"#22d3ee", bg:"#0a0a0f", dark:true }; }
function coverGradient(t){ return `linear-gradient(135deg, ${withA(t.primary,.30)} 0%, ${t.bg} 70%)`; }
function withA(hex, a){ const c = (hex||"#7c5cff").replace("#",""); const n = c.length===3 ? c.split("").map(x=>x+x).join("") : c.padEnd(6,"0").slice(0,6); const r=parseInt(n.slice(0,2),16),g=parseInt(n.slice(2,4),16),b=parseInt(n.slice(4,6),16); return `rgba(${r},${g},${b},${a})`; }

function _genPayload(prompt){
  const sources = _researchOn
    ? ($("#homeSources").value || "").split(/\s+/).map(s => s.trim()).filter(s => /^https?:\/\//.test(s))
    : [];
  return { prompt, theme_key: "midnight",
    audience: $("#homeAudience").value, detail: $("#homeDetail").value,
    slides: parseInt($("#homeSlides").value, 10) || 0, save: true,
    research: _researchOn, sources,
    agentic: _researchOn && $("#homeAgentic") && $("#homeAgentic").checked };
}

// SSE reader for /api/generate/stream — real stages instead of simulated timing.
async function sseGenerate(payload, onEvent){
  const resp = await fetch("/api/generate/stream", { method:"POST",
    headers:{ "Content-Type":"application/json" }, body: JSON.stringify(payload) });
  if(!resp.ok || !resp.body) throw new Error("stream unavailable (" + resp.status + ")");
  const reader = resp.body.getReader(), dec = new TextDecoder();
  let buf = "", result = null;
  for(;;){
    const { done, value } = await reader.read();
    if(done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while((i = buf.indexOf("\n\n")) >= 0){
      const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
      const em = /^event: (.+)$/m.exec(chunk), dm = /^data: (.+)$/m.exec(chunk);
      if(!em || !dm) continue;
      const ev = em[1], data = JSON.parse(dm[1]);
      if(ev === "done") result = data;
      else if(ev === "error") throw new Error(data.message || "generation failed");
      else onEvent(ev, data);
    }
  }
  if(!result) throw new Error("the stream ended without a deck");
  return result;
}

async function homeGenerate(){
  const prompt = $("#homePrompt").value.trim();
  if(!prompt){ toast("Describe your deck first", "err"); $("#homePrompt").focus(); return; }
  if($("#homeOutlineFirst") && $("#homeOutlineFirst").checked && state.status.llm){
    return outlineFirstFlow(prompt);
  }
  return runGeneration(_genPayload(prompt));
}

async function runGeneration(payload){
  const btn = $("#homeBtnGenerate"); const old = btn.innerHTML;
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Generating…';
  const host = $("#homeProgress"); host.classList.remove("hidden");
  const pg = startProgress(host, [payload.research ? "Researching the web…" : "Planning the narrative…"]);
  const setLabel = t => { const l = host.querySelector(".pg-label"); if(l) l.textContent = t; };
  try{
    let r;
    try{
      // streaming path: REAL stage + per-slide progress
      r = await sseGenerate(payload, (ev, data) => {
        if(ev === "stage") setLabel(data);
        else if(ev === "slide_done") setLabel(`Writing slides… ${data.done}/${data.total} — ${data.title}`);
        else if(ev === "research") toast(data.used ? `Grounded in ${data.used} source${data.used>1?"s":""}${data.agentic?" · deep mode":""}`
          : "No sources found — generating without research", data.used ? "ok" : "err");
      });
    }catch(streamErr){
      // graceful fallback to the plain endpoint
      setLabel("Generating…");
      r = await api.post("/api/generate", payload);
      if(r.research) toast(r.research.used ? `Grounded in ${r.research.used} sources` : "No sources found", r.research.used ? "ok" : "err");
    }
    pg.done();
    $("#homePrompt").value = "";
    state.lastRun = r.run || null;     // degraded-generation info → banner in the editor
    setTimeout(() => { host.classList.add("hidden"); host.innerHTML = ""; go("#/deck/" + r.id); }, 350);
  }catch(e){
    pg.fail(e.message); toast("Generation failed: " + e.message, "err");
  }finally{
    btn.disabled = false; btn.innerHTML = old;
  }
}

// ── Content review (Gamma-style): see + edit what every slide will cover BEFORE
// the writers spend tokens. The architect plan is cheap (1 call); the per-slide
// `points` ARE the content the writers must cover, so editing them here steers the
// actual deck. This is the default next step after Generate (when an AI provider
// is set); uncheck "Review content first" to one-shot it.
async function outlineFirstFlow(prompt){
  const btn = $("#homeBtnGenerate"); const old = btn.innerHTML;
  btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Planning…';
  const host = $("#homeProgress"); host.classList.remove("hidden");
  const pg = startProgress(host, [_genPayload(prompt).research ? "Researching the web…" : "Planning the content…"]);
  let out;
  try{ out = await api.post("/api/generate/outline", _genPayload(prompt)); pg.done(); }
  catch(e){ pg.fail(e.message); toast("Planning failed: " + e.message, "err"); btn.disabled = false; btn.innerHTML = old; return; }
  finally{ setTimeout(() => { host.classList.add("hidden"); host.innerHTML = ""; }, 250); }
  btn.disabled = false; btn.innerHTML = old;
  const plan = out.plan;
  if(out.research) toast(out.research.used ? `Grounded in ${out.research.used} source${out.research.used>1?"s":""}` : "No sources found", out.research.used ? "ok" : "err");

  const archOpts = cur => state.archetypes.map(a => {
    const o = el("option", { value:a.key }, a.label); if(a.key === cur) o.selected = true; return o;
  });
  const list = el("div", { class:"rev-list" });
  let goBtn;
  const TITLE_ONLY = new Set(["cover", "section", "cta", "quote"]);   // no body points
  const count = () => { const n = plan.slides.length;
    if(goBtn) goBtn.lastChild.textContent = ` Generate deck (${n} slide${n!==1?"s":""})`; };
  const autogrow = t => { t.style.height = "auto"; t.style.height = Math.max(40, t.scrollHeight + 2) + "px"; };
  const move = (i, d) => { const j = i + d; if(j < 0 || j >= plan.slides.length) return;
    plan.slides.splice(j, 0, plan.slides.splice(i, 1)[0]); rebuild(); };
  const rebuild = () => {
    list.innerHTML = "";
    plan.slides.forEach((ps, i) => {
      if(!Array.isArray(ps.points)) ps.points = ps.points ? [String(ps.points)] : [];
      const sel = el("select", { class:"rev-arch", title:"Layout",
        onchange: e => { ps.archetype = e.target.value; rebuild(); } }, ...archOpts(ps.archetype));
      const head = el("div", { class:"rev-head" },
        el("span", { class:"rev-n" }, String(i + 1).padStart(2, "0")), sel,
        el("div", { class:"rev-tools" },
          el("button", { class:"mv", title:"Move up", disabled: i === 0 ? "" : null, onclick: () => move(i, -1) }, "↑"),
          el("button", { class:"mv", title:"Move down", disabled: i === plan.slides.length - 1 ? "" : null, onclick: () => move(i, 1) }, "↓"),
          el("button", { class:"rm", title:"Remove slide", onclick: () => { plan.slides.splice(i, 1); rebuild(); } }, "✕")));
      const ti = el("input", { class:"rev-title", type:"text", value: ps.title || "", placeholder:"Slide title…",
        oninput: e => ps.title = e.target.value });
      const card = el("div", { class:"rev-card" }, head, ti);
      if(TITLE_ONLY.has(ps.archetype) && !ps.points.length){
        card.append(el("div", { class:"rev-note" }, ic("info"), "Title slide — no body points needed."));
      }else{
        const pts = el("textarea", { class:"rev-points", rows:1,
          placeholder:"What this slide will cover — one point per line",
          oninput: e => { ps.points = e.target.value.split("\n").map(s => s.trim()).filter(Boolean); autogrow(e.target); } });
        pts.value = ps.points.join("\n");
        card.append(pts);
        requestAnimationFrame(() => autogrow(pts));   // fit to content, no inner scrollbar
      }
      list.append(card);
    });
    count();
  };
  rebuild();
  const addBtn = el("button", { class:"add-row", onclick: () => {
    plan.slides.push({ archetype:"split", title:"New slide", brief:"", points:[] }); rebuild();
  } }, "+ Add slide");
  let m;
  goBtn = el("button", { class:"btn primary", onclick: () => {
    if(!plan.slides.length){ toast("Add at least one slide first", "err"); return; }
    m.close();
    runGeneration({ ..._genPayload(prompt), plan,
      research: false, research_sources: (out.research && out.research.sources) || null });
  } }, ic("auto_awesome"), ` Generate deck (${plan.slides.length} slides)`);
  const cancel = el("button", { class:"btn", onclick: () => m.close() }, "Cancel");
  m = modal({ title: plan.title || "Review your deck content",
    sub: "Here's what each slide will cover. Edit the title, the points, or the layout — and add, reorder or remove slides. Nothing is written until you click Generate.",
    body: el("div", {}, list, addBtn),
    foot: el("div", { class:"modal-foot" }, cancel, goBtn), wide: true });
}

async function createBlank(){
  const deck = { version:1, title:"Untitled deck", subtitle:"", author:"", theme_key:"midnight",
    slides:[ blankSlide("cover") ] };
  try{
    const r = await api.post("/api/decks", { deck });
    go("#/deck/" + r.id);
  }catch(e){ toast("Could not create deck: " + e.message, "err"); }
}

async function importPptx(e){
  const f = e.target.files[0]; e.target.value = "";
  if(!f) return;
  let ai = false;
  if(state.status && state.status.llm){
    const choice = await modalChoice({ title:"How should we import it?",
      sub:"Restructure re-maps slides onto richer layouts (KPIs, charts, diagrams, timelines) while keeping your facts.",
      choices:[
        { icon:"auto_awesome", label:"Restructure with AI", desc:"Richer layouts, keeps your content", value:"ai" },
        { icon:"bolt", label:"Import as-is", desc:"Fast, faithful 1:1 import", value:"plain" }] });
    if(choice == null) return;          // closed → abort
    ai = (choice === "ai");
  }
  const w = homeWorking((ai ? "Importing + restructuring " : "Importing ") + f.name + "…");
  try{
    const r = await api.upload("/api/import/pptx" + (ai ? "?restructure=true" : ""), f);
    w.close(); toast("Imported " + (r.deck.slides?.length || 0) + " slides", "ok");
    go("#/deck/" + r.id);
  }catch(err){ w.close(); toast("Import failed: " + err.message, "err"); }
}

async function importUrl(){
  const url = await modalText({ title:"Import from URL", sub:"Turn a public web page into an editable deck (~10–30s).", placeholder:"https://example.com/post", okLabel:"Import" });
  if(!url || !url.trim()) return;
  const w = homeWorking("Reading the page & building your deck…");
  try{
    const r = await api.post("/api/import/url", { url: url.trim() });
    w.close(); toast("Imported " + (r.deck.slides?.length || 0) + " slides", "ok");
    go("#/deck/" + r.id);
  }catch(e){ w.close(); toast("Import failed: " + e.message, "err"); }
}

// "Deck from anything": paste a URL / job post / README / doc — the AI detects
// the document type, structures the deck for it, and cites the source.
async function fromAnything(){
  if(!(state.status && state.status.llm)){ toast("This needs an AI provider (set DEEPSEEK_API_KEY)", "err"); return; }
  const src = await modalText({ title:"Deck from anything",
    sub:"Paste a URL — or the full text of a job posting, README, article, report or meeting notes. The AI detects what it is and builds a faithful, cited deck (~30-60s).",
    multiline:true, placeholder:"https://example.com/post   —or—   paste any document text…", okLabel:"Build the deck" });
  if(!src || !src.trim()) return;
  const w = homeWorking("Reading the source & building your deck…");
  try{
    const r = await api.post("/api/generate/from-source", { source: src.trim(),
      audience: $("#homeAudience").value, detail: $("#homeDetail").value });
    w.close();
    state.lastRun = r.run || null;
    toast("Deck built from your source", "ok");
    go("#/deck/" + r.id);
  }catch(e){ w.close(); toast("Couldn't build from that: " + e.message, "err"); }
}

async function importText(){
  const text = await modalText({ title:"Import from text", sub:"Paste a document — it will be structured into slides (~10–30s).", multiline:true, placeholder:"Paste your text here…", okLabel:"Import" });
  if(!text || !text.trim()) return;
  const w = homeWorking("Structuring your text into a deck…");
  try{
    const title = (text.split("\n")[0] || "Imported").slice(0, 60);
    const r = await api.post("/api/import/text", { text, title });
    w.close(); toast("Imported " + (r.deck.slides?.length || 0) + " slides", "ok");
    go("#/deck/" + r.id);
  }catch(e){ w.close(); toast("Import failed: " + e.message, "err"); }
}

async function renameDeck(d){
  const name = await modalText({ title:"Rename deck", value: d.title || "", okLabel:"Rename" });
  if(name == null) return;
  try{
    const res = await api.get("/api/decks/" + d.id);
    res.deck.title = name || "Untitled deck";
    await api.put("/api/decks/" + d.id, { deck: res.deck });
    toast("Renamed", "ok"); renderLibrary();
  }catch(e){ toast("Rename failed: " + e.message, "err"); }
}

async function duplicateDeck(id){
  try{
    const res = await api.get("/api/decks/" + id);
    res.deck.title = (res.deck.title || "Untitled deck") + " (copy)";
    const r = await api.post("/api/decks", { deck: res.deck });
    toast("Duplicated", "ok"); renderLibrary();
  }catch(e){ toast("Duplicate failed: " + e.message, "err"); }
}

async function deleteDeckCard(d){
  const ok = await modalConfirm({ title:"Delete deck?", sub:`“${d.title || "Untitled deck"}” and its version history will be permanently removed.`, okLabel:"Delete", danger:true });
  if(!ok) return;
  try{ await api.del("/api/decks/" + d.id); toast("Deleted", "ok"); renderLibrary(); }
  catch(e){ toast("Delete failed: " + e.message, "err"); }
}

// ============================================================================
// EDITOR — open / chrome / autosave
// ============================================================================
function wireEditorChrome(){
  $("#edBtnHome").addEventListener("click", () => go("#home"));
  $("#edBtnSettings").addEventListener("click", openSettings);
  $("#edBtnHelp").addEventListener("click", openHelp);
  $("#edTitle").addEventListener("input", e => { state.deck.title = e.target.value; markDirty(); });

  // rail tools
  $$("#railTools .rail-btn").forEach(b => b.addEventListener("click", () => toggleTool(b.dataset.tool)));
  $("#toolPanelClose").addEventListener("click", () => toggleTool(null, true));

  // canvas toolbar
  $("#edPrev").addEventListener("click", () => select(state.idx - 1));
  $("#edNext").addEventListener("click", () => select(state.idx + 1));
  $("#edAddSlide").addEventListener("click", () => addSlideFlow());
  $("#edLayout").addEventListener("click", () => switchArchetypeFlow());
  $("#edFixSlide").addEventListener("click", fixCurrentSlide);
  $("#edDup").addEventListener("click", dupSlide);
  $("#edDel").addEventListener("click", delSlide);
  $("#edFilmToggle").addEventListener("click", toggleFilm);
  $("#slideAiForm").addEventListener("submit", e => { e.preventDefault(); editSlideAI(); });
  $("#slideScopeBtn").addEventListener("click", openScopeMenu);
  $("#edUndo").addEventListener("click", undo);
  $("#edRedo").addEventListener("click", redo);

  // present + export
  $("#edBtnPresent").addEventListener("click", openPresent);
  const menu = $("#exportMenu");
  $("#edBtnExportMenu").addEventListener("click", e => { e.stopPropagation(); menu.classList.toggle("open"); });
  $$("#exportMenu button").forEach(b => b.addEventListener("click", () => { menu.classList.remove("open"); exportAction(b.dataset.act); }));
  document.addEventListener("click", () => menu.classList.remove("open"));
  // resize / format
  const rmenu = $("#resizeMenu");
  $("#edBtnResize").addEventListener("click", e => { e.stopPropagation(); buildResizeMenu(rmenu); rmenu.classList.toggle("open"); });
  document.addEventListener("click", () => rmenu.classList.remove("open"));
}

const FORMAT_SHORT = { wide:"16:9", classic:"4:3", square:"1:1", story:"9:16" };
function buildResizeMenu(host){
  host.innerHTML = "";
  const cur = (state.deck && state.deck.format) || "wide";
  (state.formats || []).forEach(f => {
    const b = el("button", { onclick: () => { host.classList.remove("open"); setFormat(f.key); } },
      el("span", { class:"material-symbols-outlined" }, f.icon || "aspect_ratio"),
      `${f.name}` + (f.key === cur ? "  ✓" : "") + (f.pptx ? "" : "  · web/PDF"));
    host.append(b);
  });
}
function setFormat(fmt){
  if(!state.deck) return;
  state.deck.format = fmt;
  applyCardAspect();
  markDirty(); renderPreview();
  const f = (state.formats || []).find(x => x.key === fmt);
  toast(`Resized to ${f ? f.name : fmt}` + (f && !f.pptx ? " (PPTX exports as 16:9)" : ""), "ok");
}
function applyCardAspect(){
  const card = $("#slideCard"); if(!card) return;
  const fmt = (state.deck && state.deck.format) || "wide";
  const f = (state.formats || []).find(x => x.key === fmt) || { w:16, h:9 };
  card.style.aspectRatio = `${f.w} / ${f.h}`;
  const lbl = $("#edResizeLabel"); if(lbl) lbl.textContent = FORMAT_SHORT[fmt] || fmt;
}

async function openDeck(id){
  let res;
  try{ res = await api.get("/api/decks/" + id); }
  catch(e){ toast("Could not open deck: " + e.message, "err"); go("#home"); return; }
  state.id = id; state.deck = res.deck; state.idx = 0;
  state.rev = (res.meta && res.meta.rev) || 0;     // optimistic-concurrency token
  state.editScope = { mode:"one" }; updateScopeLabel();   // reset AI-edit scope per deck
  // coach reports are deck-specific — clear any from a previously open deck
  _coach.qa = null; _coach.sim = null; _coachRunning.qa = false; _coachRunning.sim = false;
  closeCoach();
  showScreen("editor");
  $("#screen-editor").classList.add("fade-in");
  setTimeout(() => $("#screen-editor").classList.remove("fade-in"), 200);
  $("#edTitle").value = state.deck.title || "Untitled deck";
  setSaveStatus("saved");
  // restore last-open tool? default to Slides for orientation.
  state.activeTool = null;
  toggleTool("slides");
  renderPreview();
  renderInspector();
  renderFilmstrip();
  refreshCounter();
  initHistory();
  dismissFixBar();
  refreshQuality();
  showRunNotice();
}

// Amber banner when the AI generation silently degraded (provider set but the
// LLM path failed → deterministic deck, or some slides fell back to skeletons).
function showRunNotice(){
  const host = $("#edNotice"); if(!host) return;
  host.classList.add("hidden"); host.innerHTML = "";
  const run = state.lastRun; state.lastRun = null;       // one-shot
  if(!run || (!run.degraded && !(run.fallback_slides > 0))) return;
  const msg = run.degraded
    ? "The AI generation failed, so this deck used the built-in generator — it's more generic than usual. "
      + (run.reason ? `(${String(run.reason).slice(0, 120)}) ` : "") + "Check your DEEPSEEK_API_KEY / network and retry."
    : `${run.fallback_slides} slide${run.fallback_slides > 1 ? "s" : ""} fell back to a plain skeleton because their AI writer failed — regenerate them individually or retry the deck.`;
  host.classList.remove("hidden");
  host.append(el("div", { class: "fixbar none", style: "border-color:rgba(245,165,36,.5);background:#241c10;color:#ffd9a0" },
    ic("warning", "fb-ic"),
    el("div", { class: "fb-txt" }, el("b", {}, run.degraded ? "Built-in generator used" : "Some slides degraded"),
      document.createTextNode(" " + msg)),
    el("button", { class: "fb-undo", onclick: () => { host.classList.add("hidden"); host.innerHTML = ""; } }, "Dismiss")));
}

// ── undo / redo history (global — captures ANY change to the deck) ──────────
// Snapshots are JSON of the whole deck. markDirty() is the single chokepoint for
// every mutation (form edits, slide ops, AI edits, theme/brand/design, transforms),
// so a debounced commit there captures one history step per burst of changes.
const HISTORY_MAX = 80;
let _undo = [], _redo = [], _lastSnap = null, _histTimer = null, _applyingHistory = false;

function snapshot(){ return JSON.stringify(state.deck); }
function initHistory(){ _undo = []; _redo = []; _lastSnap = snapshot(); updateUndoButtons(); }
function commitHistory(){
  if(_applyingHistory || !state.deck) return;
  const cur = snapshot();
  if(cur === _lastSnap) return;            // nothing actually changed
  _undo.push(_lastSnap);                     // the state BEFORE this burst of edits
  if(_undo.length > HISTORY_MAX) _undo.shift();
  _lastSnap = cur;
  _redo = [];                                // a new edit invalidates the redo branch
  updateUndoButtons();
}
function applyHistory(snap){
  _applyingHistory = true;
  state.deck = JSON.parse(snap);
  state.idx = Math.max(0, Math.min(state.idx, state.deck.slides.length - 1));
  $("#edTitle").value = state.deck.title || "Untitled deck";
  renderPreview(); renderInspector(); renderFilmstrip(); refreshCounter();
  if(state.activeTool) renderToolPanel();
  _applyingHistory = false;
  clearTimeout(_histTimer);                  // don't let the re-render re-commit
  setSaveStatus("saving"); clearTimeout(_saveTimer); _saveTimer = setTimeout(saveNow, 600);
}
function undo(){
  commitHistory();                           // flush any pending burst first
  if(!_undo.length){ toast("Nothing to undo", ""); return; }
  _redo.push(_lastSnap);
  const prev = _undo.pop();
  _lastSnap = prev;
  applyHistory(prev);
  updateUndoButtons();
  toast("Undo", "");
}
function redo(){
  if(!_redo.length){ toast("Nothing to redo", ""); return; }
  _undo.push(_lastSnap);
  const next = _redo.pop();
  _lastSnap = next;
  applyHistory(next);
  updateUndoButtons();
  toast("Redo", "");
}
function updateUndoButtons(){
  const u = $("#edUndo"), r = $("#edRedo");
  if(u) u.disabled = !_undo.length;
  if(r) r.disabled = !_redo.length;
}

// ── autosave ──────────────────────────────────────────────────────────────
let _saveTimer = null, _saving = false, _saveAgain = false;
function markDirty(){
  setSaveStatus("saving");
  clearTimeout(_saveTimer);
  _saveTimer = setTimeout(saveNow, 1100);
  if(!_applyingHistory){ clearTimeout(_histTimer); _histTimer = setTimeout(commitHistory, 450); }
  scheduleQuality();
}
async function saveNow(){
  if(!state.id || !state.deck) return;
  if(_saving){ _saveAgain = true; return; }
  _saving = true;
  try{
    const r = await api.put("/api/decks/" + state.id, { deck: state.deck, rev: state.rev || 0 });
    if(r && r.rev != null) state.rev = r.rev;
    setSaveStatus("saved");
  }catch(e){
    setSaveStatus("error");
    if(/changed in another tab/i.test(e.message || "")){
      const ok = await modalConfirm({ title:"This deck changed in another tab",
        sub:"Someone (or another tab) saved a newer version since this tab loaded. Overwrite it with THIS tab's version? (The other version stays in history.)",
        okLabel:"Overwrite", danger:true });
      if(ok){
        try{
          const r2 = await api.put("/api/decks/" + state.id, { deck: state.deck, rev: state.rev || 0, force: true });
          if(r2 && r2.rev != null) state.rev = r2.rev;
          setSaveStatus("saved"); toast("Overwritten — the other version is in history", "ok");
        }catch(e2){ toast("Save failed: " + e2.message, "err"); }
      }
    }else{
      toast("Autosave failed: " + e.message, "err");
    }
  }finally{
    _saving = false;
    if(_saveAgain){ _saveAgain = false; markDirty(); }
  }
}
function setSaveStatus(s){
  const elt = $("#edSaveStatus"); elt.innerHTML = "";
  if(s === "saving") elt.append(ic("cloud_sync", "text-[15px] spin"), document.createTextNode(" Saving…"));
  else if(s === "error") elt.append(ic("cloud_off", "text-[15px]"), document.createTextNode(" Not saved"));
  else elt.append(ic("cloud_done", "text-[15px]"), document.createTextNode(" Saved"));
}

// ============================================================================
// CANVAS (live render) + counter + filmstrip
// ============================================================================
let _renderTimer = null;
let _rdSnap = null;
function _renderSnap(){
  return { head: JSON.stringify({ ...state.deck, slides: undefined }),
           slides: state.deck.slides.map(s => JSON.stringify(s)) };
}
// Which single slide changed since the last render? null = structural/deck-level
// change (full render needed); -2 = nothing changed; >=0 = that one slide.
function _changedSlideIdx(snap){
  if(!_rdSnap || _rdSnap.head !== snap.head) return null;
  if(_rdSnap.slides.length !== snap.slides.length) return null;
  let idx = -1;
  for(let i = 0; i < snap.slides.length; i++){
    if(snap.slides[i] !== _rdSnap.slides[i]){
      if(idx !== -1) return null;
      idx = i;
    }
  }
  return idx === -1 ? -2 : idx;
}
function renderPreview(){
  applyCardAspect();          // keep the preview card matched to the deck format
  clearTimeout(_renderTimer);
  _renderTimer = setTimeout(async () => {
    const snap = _renderSnap();
    const one = _changedSlideIdx(snap);
    const f = $("#canvasFrame");
    // FAST PATH: exactly one slide changed → splice just its .slot (no iframe
    // reload, no scroll jump — the substrate that makes on-canvas editing fluid)
    if(one != null && one >= 0){
      try{
        const doc = f.contentDocument;
        const slots = doc && doc.querySelectorAll(".slot");
        if(slots && slots[one]){
          const frag = await (await fetch("/api/render/slot", { method:"POST",
            headers:{ "Content-Type":"application/json" },
            body: JSON.stringify({ deck: state.deck, idx: one }) })).text();
          slots[one].outerHTML = frag;
          _rdSnap = snap;
          annotateEditable(one);
          return;
        }
      }catch(e){ /* fall through to the full render */ }
    } else if(one === -2 && _rdSnap){
      return;                               // nothing changed → keep the preview
    }
    try{
      const html = await (await fetch("/api/render", { method:"POST",
        headers:{ "Content-Type":"application/json" }, body: JSON.stringify({ deck: state.deck }) })).text();
      f.onload = () => { scrollToSlide(true); annotateEditable(); };
      f.srcdoc = html;
      _rdSnap = snap;
    }catch(e){ /* keep last good preview */ }
  }, 160);
}
function scrollToSlide(instant){
  const f = $("#canvasFrame");
  try{
    const doc = f.contentDocument; if(!doc) return;
    const slots = doc.querySelectorAll(".slot");
    if(slots[state.idx]) slots[state.idx].scrollIntoView({ behavior: instant ? "instant" : "smooth", block:"center" });
  }catch(e){}
}

// ============================================================================
// ON-CANVAS DIRECT EDITING — click any text on the slide preview to type inline.
// The preview is rendered HTML with no IR linkage, so after each render we
// ANNOTATE it: walk each slide's IR string fields and tag the DOM element whose
// text matches with data-irp="<slide>.<path>". A delegated click opens a
// contenteditable overlay positioned over the element; commit writes straight
// back into the IR (so the edit round-trips to the editable PPTX export).
// ============================================================================
const _IRP_SKIP_KEYS = new Set(["icon", "src", "bind", "chart", "diagram", "kind", "fmt",
  "line_fmt", "style", "dir", "color", "fit", "align", "unit", "start", "end", "alt"]);

function editablePaths(slide){
  const out = [];
  const walk = (val, path, key) => {
    if(typeof val === "string"){
      const v = val.trim();
      if(v.length >= 1 && !/^(https?:|data:|asset:|\/api\/)/.test(v)) out.push([path, val]);
    } else if(Array.isArray(val)){
      val.forEach((v, i) => walk(v, path + "." + i, key));
    } else if(val && typeof val === "object"){
      for(const [k, v] of Object.entries(val)){
        if(_IRP_SKIP_KEYS.has(k)) continue;
        walk(v, path + "." + k, k);
      }
    }
  };
  walk(slide.content, "c");
  return out;
}
const _normTxt = s => String(s).replace(/\s+/g, " ").trim();

function annotateEditable(onlyIdx){
  const f = $("#canvasFrame"); let doc;
  try{ doc = f.contentDocument; }catch{ return; }
  if(!doc || !doc.body) return;
  if(!doc.getElementById("df-edit-css")){
    const st = doc.createElement("style"); st.id = "df-edit-css";
    st.textContent = `[data-irp]{cursor:text;border-radius:4px;transition:box-shadow .12s}
      [data-irp]:hover{box-shadow:0 0 0 2px rgba(124,92,255,.6)}`;
    doc.head.appendChild(st);
  }
  if(!doc.__dfWired){
    doc.__dfWired = true;
    doc.addEventListener("click", e => {
      const img = e.target.closest && e.target.closest(".media-img[data-mi]");
      if(img){ e.preventDefault(); e.stopPropagation(); openMediaHandles(img); return; }
      const t = e.target.closest && e.target.closest("[data-irp]");
      if(!t) return;
      e.preventDefault(); e.stopPropagation();
      openInlineEditor(t);
    }, true);
  }
  const slots = doc.querySelectorAll(".slot");
  state.deck.slides.forEach((s, si) => {
    if(onlyIdx != null && si !== onlyIdx) return;
    const slot = slots[si]; if(!slot) return;
    // tag placed media (in IR order) so they can be dragged/resized on canvas
    slot.querySelectorAll(".media-img").forEach((img, mi) => {
      img.setAttribute("data-mi", si + "." + mi);
      img.style.cursor = "move";
    });
    slot.querySelectorAll("[data-irp]").forEach(n => n.removeAttribute("data-irp"));
    const used = new Set();
    for(const [path, val] of editablePaths(s)){
      const want = _normTxt(val);
      if(!want) continue;
      // deepest HTML element whose collapsed text equals the IR value
      let pick = null;
      for(const cand of slot.querySelectorAll("*")){
        if(used.has(cand) || cand.namespaceURI !== "http://www.w3.org/1999/xhtml") continue;
        if(_normTxt(cand.textContent) !== want) continue;
        if(!pick || pick.contains(cand)) pick = cand;       // prefer the deepest
      }
      if(pick){ pick.setAttribute("data-irp", si + "." + path); used.add(pick); }
    }
  });
}

function _setByPath(pathStr, value){
  const parts = pathStr.split(".");
  const si = parseInt(parts[0], 10);
  let obj = state.deck.slides[si].content;          // parts[1] === "c"
  for(let i = 2; i < parts.length - 1; i++){
    const k = /^\d+$/.test(parts[i]) ? parseInt(parts[i], 10) : parts[i];
    obj = obj[k];
    if(obj == null) return false;
  }
  const last = parts[parts.length - 1];
  obj[/^\d+$/.test(last) ? parseInt(last, 10) : last] = value;
  return true;
}
function _getByPath(pathStr){
  const parts = pathStr.split(".");
  let obj = state.deck.slides[parseInt(parts[0], 10)].content;
  for(let i = 2; i < parts.length; i++){
    const k = /^\d+$/.test(parts[i]) ? parseInt(parts[i], 10) : parts[i];
    obj = obj && obj[k];
  }
  return obj;
}

let _inlineEd = null;
function closeInlineEditor(commit){
  if(!_inlineEd) return;
  const { box, path, target } = _inlineEd;
  _inlineEd = null;
  const text = box.innerText.replace(/\n+$/, "");
  box.remove();
  try{ target.style.visibility = ""; }catch{}
  if(commit && text !== String(_getByPath(path) ?? "")){
    _setByPath(path, text);
    markDirty();
    renderPreview();          // fast path: splices just this slide's slot
    renderFilmstrip(); renderInspector();
  }
}
function openInlineEditor(el){
  closeInlineEditor(false);
  const f = $("#canvasFrame"), card = $("#slideCard");
  const doc = f.contentDocument; if(!doc) return;
  const path = el.getAttribute("data-irp");
  const si = parseInt(path.split(".")[0], 10);
  if(si !== state.idx) select(si);                 // sync selection to the clicked slide
  const r = el.getBoundingClientRect();            // iframe coords == card coords (iframe fills it)
  const cs = doc.defaultView.getComputedStyle(el);
  const scale = el.offsetHeight ? r.height / el.offsetHeight : 1;
  const ed = document.createElement("div");
  ed.contentEditable = "plaintext-only" in document.body ? "plaintext-only" : "true";
  ed.className = "inline-ed";
  Object.assign(ed.style, {
    left: (r.left - 4) + "px", top: (r.top - 3) + "px",
    minWidth: Math.max(60, r.width + 8) + "px", minHeight: (r.height + 6) + "px",
    maxWidth: (card.clientWidth - r.left - 8) + "px",
    fontSize: (parseFloat(cs.fontSize) * scale) + "px",
    fontFamily: cs.fontFamily, fontWeight: cs.fontWeight,
    lineHeight: cs.lineHeight === "normal" ? "1.25" : (parseFloat(cs.lineHeight) * scale) + "px",
    letterSpacing: cs.letterSpacing === "normal" ? "0" : (parseFloat(cs.letterSpacing) * scale) + "px",
    color: cs.color, textAlign: cs.textAlign,
  });
  try{   // match the slide's background so light themes stay readable
    const slideEl = el.closest(".slide");
    const bg = doc.defaultView.getComputedStyle(slideEl).backgroundColor;
    if(bg && bg !== "rgba(0, 0, 0, 0)") ed.style.background = bg;
  }catch{}
  ed.innerText = String(_getByPath(path) ?? el.textContent.trim());
  card.appendChild(ed);
  el.style.visibility = "hidden";                  // the overlay IS the element now
  _inlineEd = { box: ed, path, target: el };
  // caret at click point (best effort: place at end)
  const sel = window.getSelection(), range = document.createRange();
  range.selectNodeContents(ed); range.collapse(false); sel.removeAllRanges(); sel.addRange(range);
  ed.focus();
  ed.addEventListener("keydown", e => {
    if(e.key === "Enter" && !e.shiftKey){ e.preventDefault(); closeInlineEditor(true); }
    else if(e.key === "Escape"){ e.preventDefault(); closeInlineEditor(false); }
    e.stopPropagation();
  });
  ed.addEventListener("blur", () => closeInlineEditor(true));
}

// ── drag-move / corner-resize for placed media on the canvas ────────────────
let _mediaHd = null;
function closeMediaHandles(){
  if(_mediaHd){ _mediaHd.box.remove(); _mediaHd = null; }
}
function openMediaHandles(img){
  closeMediaHandles(); closeInlineEditor(false);
  const f = $("#canvasFrame"), card = $("#slideCard");
  const doc = f.contentDocument; if(!doc) return;
  const [siS, miS] = img.getAttribute("data-mi").split(".");
  const si = parseInt(siS, 10), mi = parseInt(miS, 10);
  if(si !== state.idx) select(si);
  const m = (state.deck.slides[si].media || [])[mi]; if(!m) return;
  const slideEl = img.closest(".slide");
  const box = el("div", { class: "media-hd" });
  ["nw","ne","sw","se"].forEach(c => box.append(el("span", { class: "mh " + c })));
  box.append(el("button", { class: "mh-del", title: "Remove image",
    onclick: ev => { ev.stopPropagation(); state.deck.slides[si].media.splice(mi, 1);
      closeMediaHandles(); markDirty(); renderPreview(); renderToolPanel && state.activeTool === "media" && renderToolPanel(); } }, "✕"));
  card.appendChild(box);
  const place = () => {
    const r = img.getBoundingClientRect();
    Object.assign(box.style, { left: r.left + "px", top: r.top + "px",
      width: r.width + "px", height: r.height + "px" });
  };
  place();
  _mediaHd = { box, img, si, mi };
  const commit = () => {
    const r = img.getBoundingClientRect(), sr = slideEl.getBoundingClientRect();
    m.x = Math.max(0, Math.min(0.97, (r.left - sr.left) / sr.width));
    m.y = Math.max(0, Math.min(0.97, (r.top - sr.top) / sr.height));
    m.w = Math.max(0.04, Math.min(1, r.width / sr.width));
    m.h = Math.max(0.04, Math.min(1, r.height / sr.height));
    markDirty(); renderPreview();
  };
  const startDrag = (ev, mode) => {
    ev.preventDefault(); ev.stopPropagation();
    const sr = slideEl.getBoundingClientRect();
    const r0 = img.getBoundingClientRect();
    const x0 = ev.clientX, y0 = ev.clientY;
    f.style.pointerEvents = "none";                  // keep events in the parent while dragging
    const move = mv => {
      const dx = mv.clientX - x0, dy = mv.clientY - y0;
      let L = r0.left - sr.left, T = r0.top - sr.top, W = r0.width, H = r0.height;
      if(mode === "move"){ L += dx; T += dy; }
      else{
        if(mode.includes("e")) W = Math.max(24, r0.width + dx);
        if(mode.includes("s")) H = Math.max(24, r0.height + dy);
        if(mode.includes("w")){ W = Math.max(24, r0.width - dx); L += r0.width - W; }
        if(mode.includes("n")){ H = Math.max(24, r0.height - dy); T += r0.height - H; }
      }
      img.style.left = (L / sr.width * 100) + "%";
      img.style.top = (T / sr.height * 100) + "%";
      img.style.width = (W / sr.width * 100) + "%";
      img.style.height = (H / sr.height * 100) + "%";
      place();
    };
    const up = () => {
      window.removeEventListener("mousemove", move);
      window.removeEventListener("mouseup", up);
      f.style.pointerEvents = "";
      commit();
    };
    window.addEventListener("mousemove", move);
    window.addEventListener("mouseup", up);
  };
  box.addEventListener("mousedown", ev => {
    const h = ev.target.classList && [...ev.target.classList].find(c => ["nw","ne","sw","se"].includes(c));
    startDrag(ev, h || "move");
  });
  // dismiss on outside click / Escape
  const dismiss = ev => {
    if(_mediaHd && !box.contains(ev.target)){ closeMediaHandles(); document.removeEventListener("mousedown", dismiss, true); }
  };
  setTimeout(() => document.addEventListener("mousedown", dismiss, true), 0);
}
function refreshCounter(){
  const n = state.deck ? state.deck.slides.length : 0;
  $("#edSlidePos").textContent = `${n ? state.idx + 1 : 0} / ${n}`;
}

function toggleFilm(){
  state.filmOpen = !state.filmOpen;
  $("#filmstrip").classList.toggle("hidden", !state.filmOpen);
  $("#edFilmToggle").firstChild.textContent = state.filmOpen ? "expand_more" : "expand_less";
}

let _filmDragFrom = null;
function renderFilmstrip(){
  const strip = $("#filmstrip"); strip.innerHTML = "";
  state.deck.slides.forEach((s, i) => {
    const th = brandOrTheme();
    const ttl = slideTitle(s);
    const t = el("div", { class: "thumb" + (i === state.idx ? " active" : ""), style: `background:${coverGradient(th)}`,
      draggable: "true",
      onclick: () => select(i) },
      el("span", { class: "t-n" }, String(i + 1).padStart(2, "0")),
      ic(ARCH_ICON[s.archetype] || "rectangle", "t-ico"),
      el("div", { class: "t-ttl" }, ttl));
    t.querySelector(".t-ico").style.color = th.primary;
    const iss = slideIssues(i);
    if(iss.length){
      const sev = iss.some(f => f.severity === "error") ? "error"
        : iss.some(f => f.severity === "warn") ? "warn" : "info";
      t.append(el("span", { class: "t-issue " + sev, title: `${iss.length} issue${iss.length>1?"s":""} — click the slide, then “Fix slide”` }, String(iss.length)));
    }
    // drag-reorder: drop indicator on the half of the thumb you're hovering
    t.addEventListener("dragstart", e => { _filmDragFrom = i; e.dataTransfer.effectAllowed = "move"; t.classList.add("dragging"); });
    t.addEventListener("dragend", () => { _filmDragFrom = null; t.classList.remove("dragging"); $$("#filmstrip .thumb").forEach(x => x.classList.remove("drop-l","drop-r")); });
    t.addEventListener("dragover", e => {
      if(_filmDragFrom == null || _filmDragFrom === i) return;
      e.preventDefault(); e.dataTransfer.dropEffect = "move";
      const r = t.getBoundingClientRect(); const before = (e.clientX - r.left) < r.width / 2;
      t.classList.toggle("drop-l", before); t.classList.toggle("drop-r", !before);
    });
    t.addEventListener("dragleave", () => t.classList.remove("drop-l","drop-r"));
    t.addEventListener("drop", e => {
      if(_filmDragFrom == null || _filmDragFrom === i) return;
      e.preventDefault();
      const r = t.getBoundingClientRect(); const before = (e.clientX - r.left) < r.width / 2;
      let to = before ? i : i + 1;
      if(_filmDragFrom < to) to--;                       // removing first shifts the target left
      moveSlide(_filmDragFrom, to); _filmDragFrom = null;
    });
    t.addEventListener("contextmenu", e => { e.preventDefault(); select(i); slideContextMenu(e.clientX, e.clientY); });
    strip.append(t);
  });
}

// ── slide clipboard (localStorage → works across decks AND tabs) ────────────
const SLIDE_CLIP = "df_slide_clip";
function copySlide(cut){
  const s = state.deck.slides[state.idx]; if(!s) return;
  try{ localStorage.setItem(SLIDE_CLIP, JSON.stringify(s)); }catch{ toast("Copy failed", "err"); return; }
  if(cut){ delSlide(); toast("Slide cut — paste with Ctrl+V", "ok"); }
  else toast("Slide copied — paste with Ctrl+V (works in other decks too)", "ok");
}
function pasteSlide(){
  let s = null;
  try{ s = JSON.parse(localStorage.getItem(SLIDE_CLIP) || "null"); }catch{}
  if(!s || !s.archetype){ toast("Nothing to paste — copy a slide first (Ctrl+C)", ""); return; }
  state.deck.slides.splice(state.idx + 1, 0, structuredClone(s));
  state.idx++; markDirty(); afterStructureChange();
  toast("Slide pasted", "ok");
}
function slideContextMenu(x, y){
  $$(".ctx-menu").forEach(m => m.remove());
  const items = [
    ["content_copy", "Duplicate", "Ctrl+D", dupSlide],
    ["content_cut", "Cut", "Ctrl+X", () => copySlide(true)],
    ["copy_all", "Copy", "Ctrl+C", () => copySlide(false)],
    ["content_paste", "Paste after", "Ctrl+V", pasteSlide],
    ["add", "Insert slide after", "", () => addSlideFlow()],
    ["grid_view", "Change layout", "", () => switchArchetypeFlow()],
    ["delete", "Delete", "Del", delSlide, true],
  ];
  const menu = el("div", { class: "ctx-menu" });
  items.forEach(([icon, label, kbd, fn, danger]) => menu.append(
    el("button", { class: danger ? "danger" : "", onclick: () => { menu.remove(); fn(); } },
      ic(icon), el("span", {}, label), kbd ? el("kbd", {}, kbd) : document.createTextNode(""))));
  document.body.append(menu);
  const mw = 230, mh = items.length * 38 + 12;
  menu.style.left = Math.min(x, innerWidth - mw - 8) + "px";
  menu.style.top = Math.min(y, innerHeight - mh - 8) + "px";
  setTimeout(() => document.addEventListener("click", () => menu.remove(), { once: true }), 0);
}
function slideTitle(s){
  const c = s.content || {};
  return c.title || c.value || c.quote || (c.num ? "Section " + c.num : "") || "(untitled)";
}
function brandOrTheme(){
  if(state.deck && state.deck.brand && state.deck.brand.palette){
    const p = state.deck.brand.palette;
    return { primary: p.primary, secondary: p.secondary, bg: p.bg, dark: p.dark };
  }
  return themeOf(state.deck ? state.deck.theme_key : "midnight");
}

// ============================================================================
// SLIDE SELECTION + OPS
// ============================================================================
function select(i){
  if(!state.deck) return;
  if(i !== state.idx) dismissFixBar();    // the keep/undo bar is about the slide you left
  state.idx = Math.max(0, Math.min(state.deck.slides.length - 1, i));
  scrollToSlide();
  refreshCounter();
  renderInspector();
  markFilmActive();
  updateFixButton();
  if(state.activeTool === "slides") renderToolPanel();   // keep outline highlight in sync
  if(state.activeTool === "data") renderToolPanel();      // bind-form depends on selected slide
}
function markFilmActive(){
  $$("#filmstrip .thumb").forEach((t, i) => t.classList.toggle("active", i === state.idx));
}
function dupSlide(){
  state.deck.slides.splice(state.idx + 1, 0, structuredClone(state.deck.slides[state.idx]));
  markDirty(); state.idx++; afterStructureChange();
}
function delSlide(){
  if(state.deck.slides.length <= 1){ toast("A deck needs at least one slide", "err"); return; }
  state.deck.slides.splice(state.idx, 1);
  state.idx = Math.min(state.idx, state.deck.slides.length - 1);
  markDirty(); afterStructureChange();
}
function moveSlide(from, to){
  to = Math.max(0, Math.min(state.deck.slides.length - 1, to));
  if(from === to) return;
  const [s] = state.deck.slides.splice(from, 1);
  state.deck.slides.splice(to, 0, s);
  state.idx = to; markDirty(); afterStructureChange();
}
function addSlideAt(arch, at){
  state.deck.slides.splice(at, 0, blankSlide(arch));
  state.idx = at; markDirty(); afterStructureChange();
}
// ── per-slide AI editor (content AND design; scoped to chosen slides) ───────
function scopeTargets(){
  const n = state.deck ? state.deck.slides.length : 0;
  const sc = state.editScope || { mode:"one" };
  if(sc.mode === "all") return [...Array(n).keys()];
  if(sc.mode === "some") return (sc.set || []).filter(i => i >= 0 && i < n);
  return n ? [state.idx] : [];
}
function updateScopeLabel(){
  const el2 = $("#slideScopeLabel"); if(!el2) return;
  const sc = state.editScope || { mode:"one" };
  el2.textContent = sc.mode === "all" ? "All slides"
    : sc.mode === "some" ? `${(sc.set || []).length} slides` : "This slide";
}
async function openScopeMenu(){
  const n = state.deck.slides.length;
  const choice = await modalChoice({ title:"Apply the AI edit to…",
    sub:"Pick which slides the next command changes.", choices:[
      { icon:"ad_units", label:"This slide", desc:"Only the current slide", value:"one" },
      { icon:"select_all", label:`All slides (${n})`, desc:"Apply the command to every slide", value:"all" },
      { icon:"checklist", label:"Choose slides…", desc:"Pick specific slides", value:"some" }]});
  if(!choice) return;
  if(choice === "one") state.editScope = { mode:"one" };
  else if(choice === "all") state.editScope = { mode:"all" };
  else{
    const set = await chooseSlidesModal();
    if(set == null) return;                 // cancelled — keep current scope
    state.editScope = set.length ? { mode:"some", set } : { mode:"one" };
  }
  updateScopeLabel();
}
function chooseSlidesModal(){
  return new Promise(resolve => {
    let settled = false;
    const pre = new Set((state.editScope.mode === "some" && state.editScope.set) || [state.idx]);
    const checks = [];
    const list = el("div", { class:"modal-body", style:"max-height:48vh;overflow:auto;padding-top:6px" });
    state.deck.slides.forEach((s, i) => {
      const cb = el("input", { type:"checkbox" }); cb.checked = pre.has(i); checks.push(cb);
      list.append(el("label", { class:"slide-pick" }, cb,
        el("span", { class:"sp-n" }, String(i + 1).padStart(2, "0")),
        el("span", { class:"sp-t" }, slideTitle(s))));
    });
    const selAll = el("button", { class:"btn sm", onclick: () => {
      const on = checks.every(c => c.checked); checks.forEach(c => c.checked = !on);
      selAll.textContent = on ? "Select all" : "Clear all";
    } }, "Select all");
    const ok = el("button", { class:"btn primary" }, "Apply to selected");
    const cancel = el("button", { class:"btn" }, "Cancel");
    const m = modal({ title:"Choose slides", sub:"Tick the slides to apply the next AI command to.",
      body: el("div", {}, el("div", { style:"display:flex;justify-content:flex-end;padding:0 20px" }, selAll), list),
      foot: el("div", { class:"modal-foot" }, cancel, ok),
      onClose: () => { if(!settled){ settled = true; resolve(null); } } });
    const done = v => { if(settled) return; settled = true; m.close(); resolve(v); };
    ok.addEventListener("click", () => done(checks.map((c, i) => c.checked ? i : -1).filter(i => i >= 0)));
    cancel.addEventListener("click", () => done(null));
  });
}

async function editSlideAI(){
  const inp = $("#slideAiInput");
  const cmd = (inp.value || "").trim();
  if(!cmd){ toast("Type what to change first", "err"); inp.focus(); return; }
  if(!state.deck) return;
  const targets = scopeTargets();
  if(!targets.length){ toast("No slides selected", "err"); return; }
  const btn = $("#slideAiSend"); const old = btn.innerHTML;
  btn.disabled = true; inp.disabled = true;
  btn.innerHTML = `<span class="spinner"></span> Editing${targets.length > 1 ? " " + targets.length + "…" : "…"}`;
  try{
    let changed = 0, lastMsg = "";
    if(targets.length === 1){
      const i = targets[0];
      const r = await api.post("/api/edit-slide", { slide: state.deck.slides[i], command: cmd,
        title: state.deck.title || "", audience: "general" });
      lastMsg = r.message;
      if(r.changed){ state.deck.slides[i] = r.slide; changed = 1; }
    }else{
      const r = await api.post("/api/edit-slides", {
        slides: targets.map(i => state.deck.slides[i]), command: cmd,
        title: state.deck.title || "", audience: "general" });
      (r.slides || []).forEach((res, j) => {
        lastMsg = res.message;
        if(res.changed){ state.deck.slides[targets[j]] = res.slide; changed++; }
      });
    }
    if(changed){
      markDirty(); afterStructureChange(); inp.value = "";
      toast(targets.length > 1 ? `Updated ${changed} of ${targets.length} slides` : "Slide updated", "ok");
    }else{
      toast(lastMsg || "No change", "err");
    }
  }catch(e){ toast("Edit failed: " + e.message, "err"); }
  finally{ btn.disabled = false; inp.disabled = false; btn.innerHTML = old; inp.focus(); }
}

// whole-deck conversational restyle — one design instruction across every slide
async function restyleAll(cmd){
  cmd = (cmd || "").trim();
  if(!cmd){ toast("Describe the look you want", "err"); return; }
  if(!state.deck || !state.deck.slides.length) return;
  const w = edWorking("Restyling every slide…");
  try{
    const r = await api.post("/api/edit-slides", { slides: state.deck.slides, command: cmd,
      title: state.deck.title || "", audience: "general" });
    let changed = 0, lastMsg = "";
    (r.slides || []).forEach((res, i) => { lastMsg = res.message; if(res.changed){ state.deck.slides[i] = res.slide; changed++; } });
    w.close();
    if(changed){ markDirty(); afterStructureChange(); toast(`Restyled ${changed} of ${state.deck.slides.length} slides`, "ok"); }
    else toast(lastMsg || "No change applied", "err");
  }catch(e){ w.close(); toast("Restyle failed: " + e.message, "err"); }
}

// rebuild everything that depends on the slide list
function afterStructureChange(){
  renderPreview(); renderFilmstrip(); refreshCounter(); renderInspector();
  if(state.activeTool === "slides") renderToolPanel();
  scheduleQuality();
}

// ============================================================================
// LIVE QUALITY → per-slide Fix button + filmstrip issue dots
// ============================================================================
let _qTimer = null;
function scheduleQuality(){
  if(!state.deck) return;
  clearTimeout(_qTimer);
  _qTimer = setTimeout(refreshQuality, 700);   // debounced; deterministic + cheap server-side
}
async function refreshQuality(){
  if(!state.deck) return;
  try{
    state.quality = await api.post("/api/critique", { deck: state.deck });
  }catch(e){ return; }   // keep the last good signal on a transient failure
  updateFixButton();
  renderFilmstrip();     // refresh per-slide issue dots
}
// findings (slide-located) for one slide, worst-severity first
function slideIssues(idx){
  const q = state.quality;
  if(!q || !q.findings) return [];
  return q.findings.filter(f => f.slide === idx);
}
function slideScore(idx){
  const q = state.quality;
  return q && q.slide_scores ? q.slide_scores[idx] : 100;
}
function updateFixButton(){
  const btn = $("#edFixSlide"); if(!btn) return;
  const issues = slideIssues(state.idx);
  if(!issues.length){ btn.classList.add("hidden"); return; }
  btn.classList.remove("hidden");
  const sc = slideScore(state.idx);
  $("#edFixBadge").textContent = String(issues.length);
  const worst = issues.some(f => f.severity === "error") ? "error"
    : issues.some(f => f.severity === "warn") ? "warning" : "note";
  btn.title = `This slide scores ${sc}/100 — ${issues.length} ${worst}${issues.length>1?"s":""}. `
    + "Click to auto-fix (you can keep or undo):\n• "
    + issues.slice(0, 5).map(f => f.message).join("\n• ");
}
async function fixCurrentSlide(){
  if(!state.deck) return;
  const idx = state.idx;
  if(!slideIssues(idx).length){ toast("This slide has no issues to fix", "ok"); return; }
  const btn = $("#edFixSlide"); btn.classList.add("busy");
  dismissFixBar();
  const before = structuredClone(state.deck.slides[idx]);   // for Undo
  const pg = edWorking("Fixing slide " + (idx + 1) + "…");
  try{
    const r = await api.post("/api/fix-slide", { deck: state.deck, idx,
      use_ai: state.status.mode !== "deterministic" });
    pg.close();
    if(!r.changed){
      toast(r.needs_ai ? "This needs AI — set DEEPSEEK_API_KEY to fix it" : "Nothing to fix here", "");
      btn.classList.remove("busy"); return;
    }
    state.deck.slides[idx] = r.slide;
    markDirty();
    afterStructureChange();
    select(idx);
    showFixBar(idx, before, r);
    refreshQuality();              // update the badge/dots now, not after the debounce
  }catch(e){
    pg.fail(e.message); toast("Fix failed: " + e.message, "err");
  }finally{
    btn.classList.remove("busy");
  }
}
function showFixBar(idx, before, r){
  const host = $("#edFixBar"); if(!host) return;
  host.innerHTML = ""; host.classList.remove("hidden");
  const delta = (r.after != null && r.before != null) ? r.after - r.before : 0;
  const applied = (r.applied || []);
  const summary = applied.length
    ? applied.join(" · ")
    : "Cleaned up this slide.";
  const bar = el("div", { class: "fixbar" + (delta > 0 ? "" : " none") },
    ic(delta > 0 ? "check_circle" : "info", "fb-ic"),
    el("div", { class:"fb-txt" },
      el("b", {}, `Fixed slide ${idx + 1}`),
      document.createTextNode("  " + summary)),
    delta > 0 ? el("span", { class:"fb-delta" }, `${r.before} → ${r.after}`) : document.createTextNode(""),
    el("button", { class:"fb-keep", onclick: () => { dismissFixBar(); toast("Kept the fix", "ok"); } }, "Keep"),
    el("button", { class:"fb-undo", onclick: () => undoFix(idx, before) }, "Undo"));
  host.append(bar);
}
function undoFix(idx, before){
  if(state.deck && state.deck.slides[idx]){
    state.deck.slides[idx] = before;
    markDirty(); afterStructureChange(); select(idx);
  }
  dismissFixBar();
  toast("Reverted", "");
}
function dismissFixBar(){
  const host = $("#edFixBar"); if(!host) return;
  host.classList.add("hidden"); host.innerHTML = "";
}

async function addSlideFlow(){
  const arch = await pickArchetype("Add a slide");
  if(arch) addSlideAt(arch, state.idx + 1);
}
async function switchArchetypeFlow(){
  const arch = await pickArchetype("Change layout", state.deck.slides[state.idx].archetype);
  if(arch && arch !== state.deck.slides[state.idx].archetype) changeArchetype(arch);
}
function pickArchetype(title, current){
  return modalChoice({ title, sub:"Pick a slide layout.",
    choices: state.archetypes.map(a => ({ icon: ARCH_ICON[a.key] || "rectangle",
      label: a.label + (a.key === current ? "  (current)" : ""), desc: a.use, value: a.key })) });
}
function changeArchetype(arch){
  const s = state.deck.slides[state.idx];
  const fresh = blankSlide(arch).content;
  if(s.content.title && "title" in fresh) fresh.title = s.content.title;
  if(s.content.kicker && "kicker" in fresh) fresh.kicker = s.content.kicker;
  s.archetype = arch; s.content = fresh;
  markDirty(); afterStructureChange();
}

// ============================================================================
// RIGHT INSPECTOR — per-archetype form + notes + advanced JSON
// ============================================================================
function renderInspector(){
  const box = $("#inspectorBody"); box.innerHTML = "";
  const s = state.deck && state.deck.slides[state.idx];
  const chip = $("#inspArch");
  if(!s){ chip.textContent = ""; box.append(el("div", { class:"hint-empty" }, ic("ad_units"), "Select a slide to edit.")); return; }
  const info = state.archetypes.find(a => a.key === s.archetype);
  chip.textContent = info ? info.label : s.archetype;

  // archetype switcher + move controls
  const sel = el("select", { onchange: e => changeArchetype(e.target.value) });
  state.archetypes.forEach(a => { const o = el("option", { value: a.key }, a.label); if(a.key === s.archetype) o.selected = true; sel.append(o); });
  box.append(el("div", { class: "fld" },
    el("label", {}, "Layout"),
    el("div", { class: "arch-pill", style:"display:flex;gap:6px;align-items:center" },
      sel,
      el("button", { class: "rm", title:"Move up", onclick: () => moveSlide(state.idx, state.idx - 1) }, "▲"),
      el("button", { class: "rm", title:"Move down", onclick: () => moveSlide(state.idx, state.idx + 1) }, "▼"))));

  if(state.status && state.status.llm){
    box.append(el("div", { style:"display:flex;gap:8px;margin-top:2px" },
      el("button", { class:"btn grow subtle", title:"Three AI takes on this slide — pick one",
        onclick: slideVariationsFlow }, ic("difference"), "3 variations"),
      el("button", { class:"btn grow subtle", title:"Re-map this content onto another layout with AI",
        onclick: morphSlideFlow }, ic("transform"), "Morph")));
  }

  box.append(el("hr", { class: "sec-divider" }));

  // per-archetype fields
  const spec = FIELD_SPECS[s.archetype] || [];
  const onFieldChange = () => { markDirty(); renderPreview(); renderFilmstrip(); refreshAdvancedJson(); };
  for(const f of spec) box.append(fieldEditor(f, s.content, onFieldChange, { ICONS }));

  // speaker notes
  box.append(el("div", { class: "fld" },
    el("label", {}, "Speaker notes"),
    el("textarea", { placeholder:"Notes for the presenter…", oninput: e => { s.notes = e.target.value; markDirty(); } }, s.notes || "")));

  box.append(el("hr", { class: "sec-divider" }));

  // Advanced — slide / deck JSON
  const adv = el("div", { class: "fld" });
  const head = el("button", { class: "btn block subtle", style:"justify-content:space-between",
    onclick: () => { advBody.classList.toggle("hidden"); head.querySelector(".material-symbols-outlined").textContent = advBody.classList.contains("hidden") ? "expand_more" : "expand_less"; } },
    el("span", {}, "Advanced — raw JSON"), ic("expand_more"));
  const advBody = el("div", { class: "hidden", style:"margin-top:10px" });
  adv.append(head, advBody);
  box.append(adv);

  let scope = "slide";
  const ta = el("textarea", { class: "ir-editor", spellcheck:"false" });
  const errLine = el("div", { class: "ir-err" });
  const tabs = el("div", { style:"display:flex;gap:6px;margin-bottom:8px" },
    tabBtn("This slide", true), tabBtn("Whole deck", false));
  function tabBtn(label, slideScope){
    return el("button", { class:"btn sm", onclick: e => {
      scope = slideScope ? "slide" : "deck";
      $$("button", tabs).forEach(b => b.classList.toggle("primary", b === e.currentTarget));
      fill();
    }, ...(slideScope ? { "data-default":"1" } : {}) }, label);
  }
  const fill = () => { ta.value = JSON.stringify(scope === "slide" ? s : state.deck, null, 2); errLine.textContent = ""; };
  refreshAdvancedJson = () => { if(!advBody.classList.contains("hidden")) fill(); };
  const apply = el("button", { class:"btn primary block", onclick: () => {
    try{
      const parsed = JSON.parse(ta.value);
      if(scope === "slide"){
        if(!parsed.archetype) throw new Error("slide needs an 'archetype'");
        state.deck.slides[state.idx] = parsed;
      }else{
        if(!Array.isArray(parsed.slides)) throw new Error("deck needs a 'slides' array");
        state.deck = parsed; state.idx = Math.min(state.idx, parsed.slides.length - 1);
      }
      markDirty(); afterStructureChange(); errLine.textContent = ""; toast("Applied JSON", "ok");
    }catch(e){ errLine.textContent = "Invalid: " + e.message; }
  } }, "Apply JSON");
  advBody.append(tabs, ta, errLine, apply);
  tabs.firstChild.classList.add("primary");
  fill();
}
let refreshAdvancedJson = () => {};

// ============================================================================
// LEFT RAIL TOOL PANELS
// ============================================================================
const TOOL_META = {
  slides: { icon:"layers", title:"Slides" },
  ai:     { icon:"auto_awesome", title:"AI Assistant" },
  design: { icon:"palette", title:"Design" },
  media:  { icon:"image", title:"Media & images" },
  data:   { icon:"database", title:"Data" },
  review: { icon:"rate_review", title:"Review" },
};
function toggleTool(name, forceClose){
  const panel = $("#toolPanel");
  if(forceClose || (state.activeTool === name)){
    state.activeTool = null;
    panel.classList.add("hidden");
    $$("#railTools .rail-btn").forEach(b => b.classList.remove("active"));
    return;
  }
  state.activeTool = name;
  $$("#railTools .rail-btn").forEach(b => b.classList.toggle("active", b.dataset.tool === name));
  const meta = TOOL_META[name];
  const title = $("#toolPanelTitle"); title.innerHTML = "";
  title.append(ic(meta.icon, "text-primary"), document.createTextNode(meta.title));
  panel.classList.remove("hidden");
  panel.classList.add("panel-slide");
  setTimeout(() => panel.classList.remove("panel-slide"), 200);
  renderToolPanel();
}
function renderToolPanel(){
  const body = $("#toolPanelBody"); body.innerHTML = "";
  ({ slides: panelSlides, ai: panelAI, design: panelDesign, media: panelMedia, data: panelData, review: panelReview }[state.activeTool] || (()=>{}))(body);
}

// ── Slides panel: outline + thumbnails + drag reorder + ops ──────────────────
function panelSlides(body){
  const add = el("button", { class:"btn primary block", style:"margin-bottom:12px", onclick: addSlideFlow },
    ic("add"), "Add slide");
  body.append(add);
  const list = el("div", {});
  state.deck.slides.forEach((s, i) => {
    const th = brandOrTheme();
    const thumb = el("div", { class:"ol-thumb", style:`background:${coverGradient(th)}` }, ic(ARCH_ICON[s.archetype] || "rectangle"));
    thumb.querySelector(".material-symbols-outlined").style.color = th.primary;
    const row = el("div", { class:"ol-item" + (i === state.idx ? " active" : ""), draggable:"true", "data-i":i,
        onclick: () => select(i) },
      ic("drag_indicator", "ol-grip"),
      el("span", { class:"ol-n" }, String(i + 1).padStart(2,"0")),
      thumb,
      el("div", { class:"ol-mid" },
        el("span", { class:"ol-title" }, slideTitle(s)),
        el("span", { class:"ol-arch" }, s.archetype)),
      el("div", { class:"ol-actions" },
        el("button", { class:"ol-act", title:"Duplicate", onclick: e => { e.stopPropagation(); state.idx = i; dupSlide(); } }, ic("content_copy")),
        el("button", { class:"ol-act danger", title:"Delete", onclick: e => { e.stopPropagation(); state.idx = i; delSlide(); } }, ic("delete"))));
    wireDrag(row, i, list);
    list.append(row);
  });
  body.append(list);
}
let _dragFrom = null;
function wireDrag(row, i, list){
  row.addEventListener("dragstart", e => { _dragFrom = i; row.classList.add("dragging"); e.dataTransfer.effectAllowed = "move"; try{ e.dataTransfer.setData("text/plain", String(i)); }catch{} });
  row.addEventListener("dragend", () => { _dragFrom = null; row.classList.remove("dragging"); $$(".ol-item", list).forEach(r => r.classList.remove("drag-over")); });
  row.addEventListener("dragover", e => { e.preventDefault(); row.classList.add("drag-over"); });
  row.addEventListener("dragleave", () => row.classList.remove("drag-over"));
  row.addEventListener("drop", e => { e.preventDefault(); row.classList.remove("drag-over"); if(_dragFrom != null && _dragFrom !== i) moveSlide(_dragFrom, i); });
}

// ── AI panel: regenerate · transforms · coach ───────────────────────────────
function panelAI(body){
  // Copilot — free-text multi-step deck commands ("move pricing before the demo,
  // add a competitors slide, make the intro punchier")
  if(state.status && state.status.llm){
    body.append(el("div", { class:"sec-title" }, "Copilot"));
    const ci = el("textarea", { class:"bd-input", rows:2,
      placeholder:"Tell the deck what to do — “move pricing before the demo, add a competitors slide after 4, punchier intro”…" });
    const run = el("button", { class:"btn primary block", style:"margin-top:8px",
      onclick: () => runCopilot(ci, run) }, ic("smart_toy"), "Do it");
    ci.addEventListener("keydown", e => { if(e.key === "Enter" && (e.metaKey || e.ctrlKey)) runCopilot(ci, run); });
    body.append(ci, run, el("div", { id:"copilotLog" }));
    body.append(el("hr", { class:"sec-divider" }));
  }

  // Generate / regenerate from a prompt (whole deck)
  body.append(el("div", { class:"sec-title" }, "Generate"));
  const ta = el("textarea", { class:"bd-input", rows:3, placeholder:"Describe a new deck to (re)generate — replaces the current one…" });
  const gen = el("button", { class:"btn primary block", style:"margin-top:8px", onclick: () => aiRegenerate(ta.value) }, ic("auto_awesome"), "Generate deck from prompt");
  body.append(ta, gen);
  body.append(el("hr", { class:"sec-divider" }));

  // Transforms
  body.append(el("div", { class:"sec-title" }, "Transform the whole deck"));
  const tlist = el("div", { style:"display:flex;flex-direction:column;gap:6px" });
  const TRANSFORMS = [
    { kind:"translate", icon:"translate", label:"Translate", ask:["Translate to which language?","Spanish"] },
    { kind:"retarget", icon:"group", label:"Retarget audience", ask:["Rewrite for which audience?","board of directors"] },
    { kind:"tone", icon:"mood", label:"Change tone", ask:["Rewrite in which tone?","confident and concise"] },
    { kind:"compress", icon:"compress", label:"Make concise", ask:null },
    { kind:"expand", icon:"expand", label:"Expand content", ask:null },
  ];
  TRANSFORMS.forEach(t => tlist.append(el("button", { class:"btn block", style:"justify-content:flex-start", onclick: () => doTransform(t) }, ic(t.icon), t.label)));
  // one-click persona retargeting — same structure, new audience in one shot
  body.append(tlist);
  body.append(el("div", { class:"img-hint", style:"margin-top:8px" }, "Quick retarget:"));
  const prow = el("div", { style:"display:flex;flex-wrap:wrap;gap:6px;margin-top:4px" });
  ["Investors", "Executives", "Engineers", "Customers", "Students"].forEach(p =>
    prow.append(el("button", { class:"bd-mini", onclick: () => doTransform(
      { kind:"retarget", icon:"group", label:"Retarget audience", preset: p }) }, p)));
  body.append(prow);
  body.append(el("hr", { class:"sec-divider" }));

  // Coach
  body.append(el("div", { class:"sec-title" }, "Coach"));
  body.append(coachCard("speaker_notes", "Speaker notes", "Generate presenter notes for every slide.", "Generate notes", () => coachNotes()));
  body.append(coachReportCard("qa", "forum", "Q&A & objections", "Anticipate audience questions and tough objections."));
  body.append(coachReportCard("sim", "groups", "Simulate audience", "See how a specific persona reacts to the deck."));
}
// simple action card (speaker notes — mutates the deck, no report overlay)
function coachCard(icon, title, desc, btn, fn){
  return el("div", { class:"coach-card" },
    el("div", { class:"coach-card-head" }, ic(icon, "text-secondary"), el("b", {}, title)),
    el("p", { class:"coach-card-desc" }, desc),
    el("button", { class:"btn block subtle", onclick: fn }, btn));
}
// report card (Q&A / Simulate) — run → loading → View + Rerun
function coachReportCard(kind, icon, title, desc){
  const card = el("div", { class:"coach-card", id:"coachCard-" + kind },
    el("div", { class:"coach-card-head" }, ic(icon, "text-secondary"), el("b", {}, title)),
    el("p", { class:"coach-card-desc" }, desc),
    el("div", { class:"coach-actions" }));
  fillCoachActions(kind, card.querySelector(".coach-actions"));
  return card;
}
function fillCoachActions(kind, box){
  box.innerHTML = "";
  if(_coachRunning[kind]){
    const b = el("button", { class:"btn block subtle", disabled:"disabled" }, el("span", { class:"spinner" }), " Running…");
    box.append(b);
  }else if(_coach[kind]){
    box.append(
      el("button", { class:"btn grow subtle", onclick: () => openCoach(kind) }, ic("visibility"), "View"),
      el("button", { class:"btn grow", onclick: () => runCoach(kind, true) }, ic("refresh"), "Rerun"));
  }else{
    box.append(el("button", { class:"btn block subtle", onclick: () => runCoach(kind, false) },
      ic(kind === "qa" ? "forum" : "groups"), kind === "qa" ? "Prepare Q&A" : "Simulate…"));
  }
}
// refresh just one card's buttons (only if the AI panel is currently shown)
function updateCoachCard(kind){
  const box = document.querySelector("#coachCard-" + kind + " .coach-actions");
  if(box) fillCoachActions(kind, box);
}

async function aiRegenerate(prompt){
  prompt = (prompt || "").trim();
  if(!prompt){ toast("Type what to generate first", "err"); return; }
  const ok = await modalConfirm({ title:"Replace this deck?", sub:"Generating will replace the current slides with a freshly written deck (your version history is kept).", okLabel:"Generate" });
  if(!ok) return;
  const w = edWorking(state.status.llm ? "Writing your deck…" : "Composing your deck…");
  try{
    const r = await api.post("/api/generate", { prompt, theme_key: state.deck.theme_key || "midnight",
      audience:"general", detail:"medium", slides:0, save:false });
    state.deck.slides = r.deck.slides; state.deck.title = r.deck.title || state.deck.title;
    state.deck.subtitle = r.deck.subtitle || ""; state.idx = 0;
    $("#edTitle").value = state.deck.title;
    markDirty(); afterStructureChange();
    w.close(); toast("Regenerated — " + state.deck.slides.length + " slides", "ok");
  }catch(e){ w.close(); toast("Generation failed: " + e.message, "err"); }
}

const COMMON_LANGS = ["Spanish","French","German","Hindi","Hinglish (Hindi + English)","Mandarin Chinese",
  "Japanese","Korean","Arabic","Portuguese (Brazil)","Russian","Italian","Dutch","Indonesian"];
async function pickLanguage(){
  const choices = COMMON_LANGS.map(l => ({ icon:"translate", label:l, value:l }));
  choices.push({ icon:"edit", label:"Other language…", value:"__other__" });
  const v = await modalChoice({ title:"Translate the whole deck", sub:"Pick a language or type any other.", choices });
  if(v == null) return null;
  if(v === "__other__") return await modalText({ title:"Translate to which language?", value:"", placeholder:"e.g. Swahili, or 'Spanglish'", okLabel:"Translate" });
  return v;
}
// ── deck chat copilot ────────────────────────────────────────────────────────
async function runCopilot(input, btn){
  const cmd = (input.value || "").trim();
  if(!cmd){ toast("Tell the copilot what to change", "err"); input.focus(); return; }
  btn.disabled = true; const old = btn.innerHTML;
  btn.innerHTML = '<span class="spinner"></span> Working…';
  const w = edWorking("Copilot is editing the deck…");
  try{
    const r = await api.post("/api/copilot", { deck: state.deck, command: cmd,
      audience: "general" });
    w.close();
    const log = $("#copilotLog");
    if(r.applied && r.applied.length){
      state.deck = r.deck;
      state.idx = Math.min(state.idx, state.deck.slides.length - 1);
      markDirty(); afterStructureChange(); $("#edTitle").value = state.deck.title;
      input.value = "";
      if(log){ log.innerHTML = "";
        log.append(el("div", { class:"check-clean", style:"margin-top:8px" },
          "✓ " + r.applied.join(" · ") + "  (Ctrl+Z to undo)")); }
      toast(`Copilot: ${r.applied.length} change${r.applied.length>1?"s":""} applied`, "ok");
    }else{
      if(log){ log.innerHTML = ""; log.append(el("div", { class:"img-hint", style:"margin-top:8px" }, r.message || "No changes.")); }
    }
  }catch(e){ w.close(); toast("Copilot failed: " + e.message, "err"); }
  finally{ btn.disabled = false; btn.innerHTML = old; }
}

// ── per-slide: 3 AI variations with live previews ───────────────────────────
async function slideVariationsFlow(){
  if(!state.deck) return;
  const idx = state.idx;
  const w = edWorking("Writing 3 variations of this slide…");
  let alts;
  try{
    const r = await api.post("/api/slide/variations", { deck: state.deck, idx });
    alts = r.variations;
  }catch(e){ w.close(); toast("Variations failed: " + e.message, "err"); return; }
  w.close();
  const row = el("div", { style:"display:flex;gap:12px;align-items:stretch" });
  let m;
  alts.forEach((alt, i) => {
    const fr = el("iframe", { class:"var-frame", title:"variation " + (i+1) });
    const cell = el("div", { class:"var-cell" }, fr,
      el("button", { class:"btn primary block", style:"margin-top:8px", onclick: () => {
        state.deck.slides[idx] = alt;
        markDirty(); afterStructureChange(); select(idx);
        m.close(); toast("Variation applied (Ctrl+Z to undo)", "ok");
      } }, ["Punchier", "More visual", "New angle"][i] || ("Use " + (i+1))));
    row.append(cell);
    // live mini-preview: render a one-slide deck for this variation
    fetch("/api/render", { method:"POST", headers:{ "Content-Type":"application/json" },
      body: JSON.stringify({ deck: { ...state.deck, slides: [alt] } }) })
      .then(r => r.text()).then(html => { fr.srcdoc = html; }).catch(() => {});
  });
  m = modal({ title:"Pick a variation", sub:"Three takes on this slide — click one to use it. Your original stays in history.",
    body: row, wide:true });
}

// ── per-slide: AI morph into another archetype ("show this as a …") ─────────
async function morphSlideFlow(){
  if(!state.deck) return;
  const s = state.deck.slides[state.idx];
  const arch = await pickArchetype("Show this slide as…", s.archetype);
  if(!arch || arch === s.archetype) return;
  const w = edWorking(`Morphing into a ${arch}…`);
  try{
    const r = await api.post("/api/edit-slide", { slide: s,
      command: `Convert this slide into a \`${arch}\` slide: re-map ALL the existing content faithfully onto that layout (don't invent new facts; reshape, don't rewrite).`,
      title: state.deck.title, audience: "general" });
    w.close();
    if(r.changed){ state.deck.slides[state.idx] = r.slide; markDirty(); afterStructureChange(); toast("Morphed into " + arch + " (Ctrl+Z to undo)", "ok"); }
    else toast(r.message || "Couldn't morph that slide", "err");
  }catch(e){ w.close(); toast("Morph failed: " + e.message, "err"); }
}

async function doTransform(t){
  let option = "";
  if(t.preset){
    option = t.preset;                       // one-click persona retarget — no modal
  }else if(t.kind === "translate"){
    option = await pickLanguage();
    if(option == null) return;
  }else if(t.kind === "compress" || t.kind === "expand"){
    const n = await modalText({ title: t.label,
      sub: "How many slides do you want? Leave blank to let the AI decide.",
      value: "", placeholder: "e.g. 8  (optional)", okLabel: t.label, number: true });
    if(n == null) return;                                  // cancelled
    option = String(n || "").replace(/[^0-9]/g, "");       // digits only; "" → AI guesses
  }else if(t.ask){
    option = await modalText({ title: t.label, value: t.ask[1], placeholder: t.ask[1], okLabel: t.label });
    if(option == null) return;
  }
  const w = edWorking("Transforming the deck with AI…");
  try{
    const r = await api.post("/api/transform", { deck: state.deck, kind: t.kind, option });
    w.close();
    if(r.changed){ state.deck = r.deck; state.idx = 0; markDirty(); afterStructureChange(); $("#edTitle").value = state.deck.title; toast(r.message, "ok"); }
    else toast(r.message || "No change", "err");
  }catch(e){ w.close(); toast("Transform failed: " + e.message, "err"); }
}

async function coachNotes(){
  const w = edWorking("Writing speaker notes…");
  try{
    const r = await api.post("/api/speaker-notes", { deck: state.deck });
    w.close();
    if(r.changed){ state.deck = r.deck; markDirty(); renderInspector(); toast(r.message, "ok"); }
    else toast(r.message, "err");
  }catch(e){ w.close(); toast("Failed: " + e.message, "err"); }
}

// stored report payloads (also the docx-export payload) + running flags
const _coach = { qa: null, sim: null };
const _coachRunning = { qa: false, sim: false };
let _coachView = null;   // which report kind the overlay is currently showing

async function runCoach(kind, isRerun){
  let persona = null;
  if(kind === "sim"){
    persona = await modalText({ title:"Simulate audience", sub:"Which persona should read your deck?",
      value: (_coach.sim && _coach.sim.persona) || "skeptical CFO", okLabel:"Simulate" });
    if(persona == null) return;
  }
  _coachRunning[kind] = true; updateCoachCard(kind);
  openCoach(kind, true);   // overlay opens immediately with a loading state
  try{
    if(kind === "qa"){
      const r = await api.post("/api/prepare", { deck: state.deck });
      if(!r.ok) throw new Error(r.message || "failed");
      _coach.qa = { kind:"qa", qa: r.qa || [], objections: r.objections || [] };
    }else{
      const r = await api.post("/api/simulate", { deck: state.deck, persona });
      if(!r.ok) throw new Error(r.message || "failed");
      _coach.sim = { kind:"sim", persona, score: r.score, summary: r.summary || "", flags: r.flags || [], wants: r.wants || [] };
    }
    _coachRunning[kind] = false; updateCoachCard(kind);
    if(_coachView === kind) openCoach(kind);   // refresh overlay with results (if still open on this kind)
    toast((kind === "qa" ? "Q&A" : "Audience report") + " ready", "ok");
  }catch(e){
    _coachRunning[kind] = false; updateCoachCard(kind);
    if(_coachView === kind) renderCoachError(e.message);
    toast("Failed: " + e.message, "err");
  }
}

// open/refresh the overlay for a given kind. loading=true → show spinner.
function openCoach(kind, loading){
  _coachView = kind;
  const ov = $("#coachOverlay");
  const r = _coach[kind];
  const title = $("#coachOverlayTitle"); title.innerHTML = "";
  const heading = kind === "qa" ? "Q&A & objections" : ("Audience: " + ((r && r.persona) || "…"));
  title.append(ic(kind === "qa" ? "forum" : "groups", "text-primary"), document.createTextNode(heading));
  $("#coachExportBtn").disabled = !!loading || !r;
  ov.classList.remove("hidden");
  const inner = $("#coachOverlayInner"); inner.innerHTML = "";
  if(loading){
    inner.append(loadingBlock(kind === "qa"
      ? "Preparing likely questions & objections… (~10–30s)"
      : "Reading your deck as the audience… (~10–30s)"));
    return;
  }
  if(!r){ inner.append(el("div", { class:"check-clean" }, "Nothing to show yet.")); return; }
  if(kind === "qa") renderQAReport(inner, r); else renderSimReport(inner, r);
}
const loadingBlock = (label) => el("div", { class:"loading-block" }, el("span", { class:"spinner" }), label);
function renderCoachError(msg){
  const inner = $("#coachOverlayInner"); if(!inner) return;
  inner.innerHTML = ""; inner.append(el("div", { class:"check-item struct" }, "Failed: " + msg));
  $("#coachExportBtn").disabled = true;
}
function renderQAReport(inner, r){
  if(r.qa.length){
    inner.append(el("div", { class:"check-group-title" }, "Likely questions"));
    r.qa.forEach(x => inner.append(el("div", { class:"qa-item" }, el("div", { class:"qa-q" }, "Q  " + x.q), el("div", { class:"qa-a" }, x.a))));
  }
  if(r.objections.length){
    inner.append(el("div", { class:"check-group-title" }, "Objections"));
    r.objections.forEach(x => inner.append(el("div", { class:"qa-item" }, el("div", { class:"qa-q warn" }, "⚠  " + x.objection), el("div", { class:"qa-a" }, "→ " + x.response))));
  }
  if(!r.qa.length && !r.objections.length) inner.append(el("div", { class:"check-clean" }, "No questions generated."));
}
function renderSimReport(inner, r){
  const [v, c] = scoreVerdict(r.score ?? 50);
  inner.append(el("div", { class:"q-score" },
    el("div", { class:"q-num", style:"color:" + c }, String(r.score ?? "—")),
    el("div", { class:"q-meta" }, el("div", { class:"q-verdict", style:"color:" + c }, v), el("div", { class:"q-counts" }, r.summary || ""))));
  if(r.flags.length){ inner.append(el("div", { class:"check-group-title" }, "Raises doubt")); r.flags.forEach(f => inner.append(el("div", { class:"check-item struct" }, f))); }
  if(r.wants.length){ inner.append(el("div", { class:"check-group-title" }, "Wants to see")); r.wants.forEach(f => inner.append(el("div", { class:"check-item" }, f))); }
}

// ── coach overlay chrome (close + export) ────────────────────────────────────
function wireCoachOverlay(){
  $("#coachOverlayClose").addEventListener("click", closeCoach);
  const cm = $("#coachExportMenu");
  $("#coachExportBtn").addEventListener("click", e => { e.stopPropagation(); if(!$("#coachExportBtn").disabled) cm.classList.toggle("open"); });
  $$("#coachExportMenu button").forEach(b => b.addEventListener("click", () => { cm.classList.remove("open"); coachExport(b.dataset.fmt); }));
  document.addEventListener("click", () => cm.classList.remove("open"));
}
function closeCoach(){ $("#coachOverlay").classList.add("hidden"); $("#coachExportMenu").classList.remove("open"); _coachView = null; }

async function coachExport(fmt){
  const r = _coach[_coachView];
  if(!r){ toast("Nothing to export", "err"); return; }
  const title = state.deck.title || "Deck";
  const base = (slug(title) || "deck") + "-" + (r.kind === "sim" ? "audience" : "qa");
  if(fmt === "docx"){
    toast("Building Word document…");
    try{
      const blob = await api.blob("/api/export/coach/docx", { ...r, title });
      downloadBlob(blob, base + ".docx");
      toast("Exported .docx", "ok");
    }catch(e){ toast("Export failed: " + e.message, "err"); }
  }else{
    printReport(title, r.kind === "qa" ? qaReportHTML(title, r) : simReportHTML(title, r));
  }
}
const escapeHtml = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;" }[c]));
function qaReportHTML(title, r){
  let h = `<h1>Q&amp;A &amp; objections — ${escapeHtml(title)}</h1>`;
  if(r.qa.length){ h += "<h2>Likely questions</h2>"; r.qa.forEach(x => h += `<div class="q">Q. ${escapeHtml(x.q)}</div><div class="a">${escapeHtml(x.a)}</div>`); }
  if(r.objections.length){ h += "<h2>Objections</h2>"; r.objections.forEach(x => h += `<div class="q warn">! ${escapeHtml(x.objection)}</div><div class="a">&rarr; ${escapeHtml(x.response)}</div>`); }
  return h;
}
function simReportHTML(title, r){
  let h = `<h1>Audience simulation — ${escapeHtml(r.persona)}</h1><div class="muted">${escapeHtml(title)}</div>`+
    `<div class="score">${r.score ?? "—"}<span>/100</span></div><p>${escapeHtml(r.summary || "")}</p>`;
  if(r.flags.length){ h += "<h2>Raises doubt</h2><ul>"; r.flags.forEach(f => h += `<li>${escapeHtml(f)}</li>`); h += "</ul>"; }
  if(r.wants.length){ h += "<h2>Wants to see</h2><ul>"; r.wants.forEach(f => h += `<li>${escapeHtml(f)}</li>`); h += "</ul>"; }
  return h;
}
// print to PDF via a hidden iframe (no backend round-trip needed)
function printReport(title, bodyHTML){
  const ifr = el("iframe", { style:"position:fixed;right:0;bottom:0;width:0;height:0;border:0;opacity:0" });
  document.body.append(ifr);
  const doc = ifr.contentDocument;
  doc.open();
  doc.write(`<!doctype html><html><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>`+
    `<style>body{font-family:Inter,Arial,sans-serif;color:#111;margin:46px;line-height:1.55}`+
    `h1{font-size:22px;margin:0 0 4px}h2{font-size:13px;text-transform:uppercase;letter-spacing:.05em;color:#666;margin:26px 0 8px}`+
    `.muted{color:#777;margin-bottom:10px}.q{font-weight:600;margin-top:14px}.q.warn{color:#b45309}`+
    `.a{color:#333;margin-top:3px}.score{font-size:46px;font-weight:800;margin:8px 0}.score span{font-size:18px;color:#999;font-weight:600}`+
    `ul{margin:6px 0 0 18px;padding:0}li{margin:4px 0}</style></head><body>${bodyHTML}</body></html>`);
  doc.close();
  let printed = false;
  const fire = () => { if(printed) return; printed = true; try{ ifr.contentWindow.focus(); ifr.contentWindow.print(); }catch(e){} };
  ifr.contentWindow.onafterprint = () => ifr.remove();
  setTimeout(fire, 300);
  setTimeout(() => { if(document.body.contains(ifr)) ifr.remove(); }, 60000);
}

// ── Design panel: theme gallery + brand ──────────────────────────────────────
let _pendingBrand = null;
let _genContrast = null;   // WCAG contrast badge for a generated (OKLCH) theme
const MOODS = [["professional","Professional"],["colorful","Colorful"],["minimal","Minimal"],["elegant","Elegant"],
  ["neon","Neon"],["bold","Bold"],["playful","Playful"],["funny","Funny"]];

async function panelDesign(body){
  ensureThemeFonts();
  // Whole-deck conversational restyle (applies a design instruction to every slide)
  if(state.status && state.status.llm){
    body.append(el("div", { class:"sec-title" }, "Restyle the whole deck"));
    const rta = el("textarea", { class:"ir-editor", rows:2, style:"min-height:54px;height:54px",
      placeholder:"e.g. make all headings navy · add a subtle grid background · more minimal & corporate" });
    rta.addEventListener("keydown", e => { if(e.key === "Enter" && (e.metaKey || e.ctrlKey)) restyleAll(rta.value); });
    body.append(el("div", { class:"fld" }, rta,
      el("button", { class:"btn block", onclick: () => restyleAll(rta.value) }, ic("auto_fix_high"), "Restyle every slide")));
    body.append(el("hr", { class:"sec-divider" }));
  }
  // Theme gallery — live mini-mockups, two-level: Light/Dark → sub-category
  if(!state.themeMode) state.themeMode = themeOf(state.deck.theme_key).dark ? "dark" : "light";
  body.append(el("div", { class:"sec-title" }, "Theme gallery"));
  body.append(el("div", { class:"img-hint", style:"margin:-4px 0 8px" }, "Tip: press ← → to try themes live on your deck."));
  // top level: Light / Dark
  const modeTabs = el("div", { class:"tcat-tabs" });
  [["light","Light"],["dark","Dark"]].forEach(([k, label]) => {
    const n = state.themes.filter(t => k === "dark" ? t.dark : !t.dark).length;
    modeTabs.append(el("button", { class:"tcat" + (state.themeMode === k ? " on" : ""),
      onclick: () => { state.themeMode = k; state.themeSub = "all"; renderToolPanel(); } }, `${label} ${n}`));
  });
  body.append(modeTabs);
  // sub-categories within the chosen mode
  const inMode = state.themes.filter(t => state.themeMode === "dark" ? t.dark : !t.dark);
  const CATS = [["all","All"],["minimal","Minimal"],["corporate","Corporate"],["tech","Tech"],
                ["bold","Bold"],["elegant","Elegant"],["creative","Creative"]];
  const subRow = el("div", { class:"tsub-row" });
  CATS.forEach(([k, label]) => {
    const n = k === "all" ? inMode.length : inMode.filter(t => t.category === k).length;
    if(k !== "all" && !n) return;
    subRow.append(el("button", { class:"tsub" + ((state.themeSub || "all") === k ? " on" : ""),
      onclick: () => { state.themeSub = k; renderToolPanel(); } }, `${label} ${n}`));
  });
  body.append(subRow);
  const grid = el("div", { class:"theme-grid" });
  const sub = state.themeSub || "all";
  inMode.filter(t => sub === "all" || t.category === sub)
    .forEach(t => grid.append(themeMockCard(t, !state.deck.brand && state.deck.theme_key === t.key)));
  body.append(grid);
  body.append(el("hr", { class:"sec-divider" }));

  // Brand
  body.append(el("div", { class:"sec-title" }, "Brand"));
  const cur = state.deck.brand;
  body.append(el("div", { class:"bd-status" },
    el("span", {}, cur ? ("● On brand: " + (cur.name || "Brand")) : ("Using theme: " + (themeOf(state.deck.theme_key).name))),
    cur ? el("button", { class:"bd-x", onclick: removeBrand }, "remove") : null));

  if(cur){
    body.append(el("div", { class:"bd-sub" }, "Edit applied brand"));
    body.append(moodRow(cur, styled => { state.deck.brand = styled; markDirty(); afterDesignChange(); toast("Theme mood: " + (styled.name||""), "ok"); }));
    body.append(brandEditor(cur, () => { markDirty(); renderPreview(); renderFilmstrip(); }));
    body.append(el("button", { class:"btn subtle block", style:"margin-top:8px", onclick: async () => { try{ await api.post("/api/brands", cur); toast("Saved to library", "ok"); renderToolPanel(); }catch(e){ toast(e.message,"err"); } } }, "Save brand to library"));
  }

  // Brand Studio: customize the CURRENT look with live pickers (no URL needed)
  if(!cur){
    body.append(el("button", { class:"btn subtle block", style:"margin-top:7px",
      title:"Open live colour & font pickers seeded from the current theme",
      onclick: () => {
        const t = themeOf(state.deck.theme_key);
        state.deck.brand = { name: (t.name || "Custom") + " (custom)",
          palette: { bg: t.bg, surface: t.surface, surface2: t.surface2 || t.surface,
            text: t.text, muted: t.muted, primary: t.primary, secondary: t.secondary,
            border: t.border || t.muted, dark: !!t.dark },
          heading_font: t.heading_font || "Inter", body_font: t.body_font || "Inter",
          logo_text: "" };
        markDirty(); afterDesignChange(); renderToolPanel();
        toast("Brand Studio: tweak any colour or font — the deck updates live", "ok");
      } }, ic("palette"), "Customize this theme (Brand Studio)"));
  }

  // ── Generate a theme from a seed colour (OKLCH + WCAG, no LLM, no network) ──
  body.append(el("div", { class:"bd-sub", style:"margin-top:10px" }, "Generate a theme from a colour"));
  const seed = el("input", { type:"color", value:"#2563EB",
    style:"width:44px;height:34px;padding:0;border:1px solid var(--outline-variant);border-radius:8px;background:none;cursor:pointer;flex:none" });
  const hex = el("input", { class:"bd-input", value:"#2563EB", maxlength:7, style:"flex:1" });
  seed.addEventListener("input", () => { hex.value = seed.value.toUpperCase(); });
  hex.addEventListener("input", () => { if(/^#[0-9a-fA-F]{6}$/.test(hex.value)) seed.value = hex.value; });
  const secSel = el("select", { class:"bd-input", style:"flex:1" },
    ...[["complement","Complement"],["analogous","Analogous"],["triadic","Triadic"],["split","Split"]]
      .map(([v,l]) => el("option", { value:v }, "Accent: " + l)));
  const moodSel = el("select", { class:"bd-input", style:"flex:1" },
    ...[["modern","Modern"],["clean","Clean"],["elegant","Elegant"],["editorial","Editorial"],
        ["playful","Playful"],["minimal","Minimal"],["bold","Bold"]]
      .map(([v,l]) => el("option", { value:v }, "Fonts: " + l)));
  const darkCb = el("input", { type:"checkbox", class:"accent-primary" });
  body.append(
    el("div", { class:"fld", style:"display:flex;gap:8px;align-items:center;margin-bottom:6px" }, seed, hex,
      el("label", { class:"flex items-center gap-1.5", style:"font-size:12px;color:var(--on-variant);cursor:pointer;white-space:nowrap" }, darkCb, "Dark")),
    el("div", { style:"display:flex;gap:8px;margin-bottom:6px" }, secSel, moodSel),
    el("button", { class:"btn block", onclick: () => genTheme(seed.value, darkCb.checked, secSel.value, moodSel.value) },
      ic("palette"), "Generate theme"),
    el("button", { class:"btn subtle block", style:"margin-top:6px", onclick: () => shuffleTheme() },
      ic("casino"), "Shuffle — surprise me"));

  // extract from URL
  const url = el("input", { class:"bd-input", placeholder:"https://yourbrand.com" });
  body.append(el("div", { class:"bd-sub", style:"margin-top:10px" }, "Extract brand from a website"));
  const extractBtn = el("button", { class:"btn subtle block", style:"margin-top:7px", onclick: () => doIngest(url.value) }, ic("colorize"), "Extract palette + fonts");
  body.append(url, extractBtn, el("div", { id:"bdProgress" }));

  // extract from a LOGO image (PIL pixel quantisation server-side)
  body.append(el("div", { class:"bd-sub", style:"margin-top:10px" }, "Extract palette from a logo image"));
  const logoInp = el("input", { type:"file", accept:"image/*", style:"display:none" });
  logoInp.addEventListener("change", async e => {
    const f2 = e.target.files[0]; e.target.value = "";
    if(!f2) return;
    const w = edWorking("Reading the logo's colours…");
    try{
      _pendingBrand = await api.upload("/api/brands/from-logo", f2); _genContrast = null;
      w.close(); renderToolPanel();
      toast("Palette extracted — pick a mood, tweak, then apply", "ok");
    }catch(err){ w.close(); toast("Couldn't read that image: " + err.message, "err"); }
  });
  body.append(el("button", { class:"btn subtle block", style:"margin-top:7px",
    onclick: () => logoInp.click() }, ic("image"), "Upload a logo"), logoInp);

  if(_pendingBrand){
    const wcag = _genContrast ? el("div", { class:"wcag-badge",
        title:"WCAG contrast ratios — AA needs 4.5:1 for body text" },
        ic("verified", "text-[15px]"),
        el("span", {}, `Text ${(+_genContrast.text_on_bg).toFixed(1)}:1 · Muted ${(+_genContrast.muted_on_bg).toFixed(1)}:1 — AA safe`))
      : null;
    body.append(el("div", { class:"bd-preview" },
      el("div", { class:"bd-row-name", style:"margin-bottom:6px" },
        _genContrast ? "Generated — pick a mood, tweak, then apply" : "Extracted — pick a mood, tweak, then apply"),
      wcag,
      moodRow(_pendingBrand, styled => { _pendingBrand = styled; renderToolPanel(); toast("Mood: " + (styled.name||""), "ok"); }),
      brandEditor(_pendingBrand, null),
      el("div", { style:"display:flex;gap:8px;margin-top:10px" },
        el("button", { class:"btn primary grow", onclick: () => applyBrand(_pendingBrand) }, "Apply to deck"),
        el("button", { class:"btn subtle", onclick: savePending }, "Save"))));
  }

  // saved brands
  let brands = [];
  try{ brands = await api.get("/api/brands"); }catch{}
  if(brands.length){
    body.append(el("div", { class:"bd-sub" }, "Saved brands"));
    brands.forEach(b => body.append(el("div", { class:"bd-row" },
      el("span", { class:"sw", style:"background:" + b.primary }),
      el("span", { class:"bd-row-name" }, b.name),
      el("button", { class:"bd-mini", onclick: () => applySavedBrand(b.id) }, "apply"),
      el("button", { class:"bd-mini danger", onclick: async () => { try{ await api.del("/api/brands/" + b.id); renderToolPanel(); }catch(e){ toast(e.message,"err"); } } }, "✕"))));
  }
}
// ── theme gallery: live mini-mockup cards ───────────────────────────────────
let _themeFontsLoaded = false;
function ensureThemeFonts(){
  if(_themeFontsLoaded || !state.themes.length) return;
  _themeFontsLoaded = true;
  const fams = new Set();
  state.themes.forEach(t => { if(t.heading_font) fams.add(t.heading_font); if(t.body_font) fams.add(t.body_font); });
  const q = [...fams].map(f => "family=" + f.replace(/ /g, "+") + ":wght@400;500;600;700;800").join("&");
  document.head.append(el("link", { rel:"stylesheet", href:"https://fonts.googleapis.com/css2?" + q + "&display=swap" }));
}
function mockBg(t){
  const s = (t.spec && t.spec.bg) || "flat", base = t.bg, P = t.primary, S = t.secondary, d = t.dark;
  if(s === "mesh" || s === "dream") return `radial-gradient(70% 90% at 0% 0%, ${withA(P,.55)} 0%, transparent 55%),radial-gradient(70% 90% at 100% 100%, ${withA(S,.5)} 0%, transparent 55%),${base}`;
  if(s === "iris") return `linear-gradient(120deg, ${withA(P,.5)} 0%, ${withA(S,.45)} 30%, rgba(236,72,153,.34) 55%, rgba(250,204,21,.30) 78%, ${withA(P,.44)} 100%),${base}`;
  if(s === "wash") return `linear-gradient(135deg, ${withA(P, d?.85:.42)} 0%, transparent 62%),${base}`;
  if(s === "grid") return `linear-gradient(${withA(t.text,.07)} 1px,transparent 1px) 0 0/13px 13px,linear-gradient(90deg,${withA(t.text,.07)} 1px,transparent 1px) 0 0/13px 13px,${base}`;
  if(s === "stars") return `radial-gradient(1.2px 1.2px at 18% 28%, #fff, transparent),radial-gradient(1px 1px at 62% 55%, #fff, transparent),radial-gradient(1px 1px at 82% 22%, #fff, transparent),radial-gradient(1.3px 1.3px at 38% 78%, #fff, transparent),radial-gradient(1px 1px at 72% 84%, #fff, transparent),${base}`;
  return base;   // flat / editorial / mono / halo
}
function themeMockCard(t, active){
  const sp = t.spec || { head:"solid", bg:"flat", card:"solid", cr:12 };
  const grad = sp.head === "grad";                 // gradient is used on the button + stat numbers, NOT titles
  const cr = Math.max(3, Math.round((sp.cr || 12) / 2));
  // The real renderer paints slide titles in --text (accent shows in kicker/link/button/stats),
  // so the preview must do the same — otherwise the card promises a colour the slide won't show.
  const titleStyle = `color:${t.text}`;
  let chip = `background:${t.surface};border:1px solid ${t.border}`;
  if(sp.card === "outline") chip = `background:transparent;border:1px solid ${withA(t.primary,.5)}`;
  else if(sp.card === "glass") chip = `background:${withA("#ffffff", t.dark?.08:.6)};border:1px solid ${t.border}`;
  const btn = grad ? `background:linear-gradient(105deg,${t.primary},${t.secondary})` : `background:${t.primary}`;
  const mock = el("div", { class:"tmock", style:`background:${mockBg(t)};color:${t.text};font-family:'${t.body_font||"Inter"}',sans-serif` },
    el("div", { class:"tmock-k", style:`color:${t.primary}` }, "— SECTION"),
    el("div", { class:"tmock-title", style:`${titleStyle};font-family:'${t.heading_font||"Inter"}','Inter',serif` }, "Title"),
    el("div", { class:"tmock-body", style:`color:${t.muted}` }, "Body text & ",
      el("span", { style:`color:${t.primary};text-decoration:underline` }, "link")),
    el("div", { class:"tmock-row" },
      el("div", { class:"tmock-chip", style:`${chip};border-radius:${cr}px` }),
      el("div", { class:"tmock-btn", style:`${btn};border-radius:${cr}px` })));
  return el("div", { class:"tcard" + (active ? " active" : ""), title:`${t.name} · ${t.style}`, onclick: () => applyTheme(t.key) },
    mock,
    el("div", { class:"tcard-foot" },
      el("span", { class:"tcard-name" }, t.name),
      el("span", { class:"tcard-style" }, t.style)),
    active ? el("span", { class:"tcard-check" }, ic("check")) : null);
}

function afterDesignChange(){ renderPreview(); renderFilmstrip(); renderToolPanel(); }
function applyTheme(key){ state.deck.theme_key = key; state.deck.brand = null; markDirty(); afterDesignChange(); }
function applyBrand(b){ state.deck.brand = b; _pendingBrand = null; _genContrast = null; markDirty(); afterDesignChange(); toast("Applied brand: " + (b.name||""), "ok"); }
async function applySavedBrand(id){ try{ applyBrand(await api.get("/api/brands/" + id)); }catch(e){ toast(e.message,"err"); } }
function removeBrand(){ state.deck.brand = null; markDirty(); afterDesignChange(); toast("Brand removed", "ok"); }
async function savePending(){ try{ await api.post("/api/brands", _pendingBrand); _pendingBrand = null; _genContrast = null; renderToolPanel(); toast("Brand saved", "ok"); }catch(e){ toast(e.message,"err"); } }

// Generate a full WCAG-safe theme from one seed colour (OKLCH; no LLM/network).
async function genTheme(seedHex, dark, secondary, mood){
  try{
    const r = await api.post("/api/themes/generate",
      { seed: seedHex, dark: !!dark, secondary, font_mood: mood });
    _pendingBrand = r.brand; _genContrast = r.contrast || null;
    renderToolPanel();
    toast("Theme generated — pick a mood, tweak, then apply", "ok");
  }catch(e){ toast(e.message, "err"); }
}
async function shuffleTheme(){
  try{
    const r = await api.post("/api/themes/shuffle", {});
    _pendingBrand = r.brand; _genContrast = r.contrast || null;
    renderToolPanel();
    toast("Shuffled a fresh, accessible theme", "ok");
  }catch(e){ toast(e.message, "err"); }
}

function moodRow(brand, onStyled){
  const wrap = el("div", { class:"mood-row" });
  MOODS.forEach(([m, label]) => wrap.append(el("button", { class:"mood-chip", onclick: async () => {
    toast("Styling mood: " + label + "…");
    try{ onStyled(await api.post("/api/brands/style", { brand, mood: m })); }
    catch(e){ toast("Style failed: " + e.message, "err"); }
  } }, label)));
  return el("div", {}, el("div", { class:"bd-sub" }, "Instant mood"), wrap);
}

const hex6 = c => { c = (c || "").trim(); if(/^#[0-9a-fA-F]{3}$/.test(c)) return "#" + c.slice(1).split("").map(x => x + x).join(""); return /^#[0-9a-fA-F]{6}$/.test(c) ? c.toUpperCase() : "#000000"; };
function colorRow(label, pal, key, onChange){
  const picker = el("input", { type:"color", class:"cpick", value: hex6(pal[key]) });
  const txt = el("input", { type:"text", class:"chex", value: pal[key] || hex6(pal[key]) });
  const sync = (v, fromText) => { pal[key] = v.toUpperCase(); if(fromText) picker.value = hex6(v); else txt.value = v.toUpperCase(); onChange && onChange(); };
  picker.addEventListener("input", () => sync(picker.value));
  txt.addEventListener("input", () => { let v = txt.value.trim(); if(/^#?[0-9a-fA-F]{6}$/.test(v)){ if(v[0] !== "#") v = "#" + v; sync(v, true); } });
  return el("div", { class:"crow" }, picker, el("span", { class:"clabel" }, label), txt);
}
function brandEditor(b, onChange){
  if(!b.palette) b.palette = {};
  const wrap = el("div", { class:"bd-editor" });
  const nm = el("input", { class:"bd-input", value: b.name || "", placeholder:"Brand name" });
  nm.addEventListener("input", () => { b.name = nm.value; onChange && onChange(); });
  wrap.append(el("div", { class:"fld" }, el("label", {}, "Name"), nm));
  const labels = { primary:"Primary", secondary:"Secondary", bg:"Background", surface:"Surface", text:"Text", muted:"Muted" };
  for(const k of Object.keys(labels)) wrap.append(colorRow(labels[k], b.palette, k, onChange));
  const dk = el("input", { type:"checkbox" }); dk.checked = !!b.palette.dark;
  dk.addEventListener("change", () => { b.palette.dark = dk.checked; onChange && onChange(); });
  wrap.append(el("label", { class:"q-checkbox", style:"margin:6px 0" }, dk, document.createTextNode(" dark background")));
  const hf = el("input", { class:"bd-input", value: b.heading_font || "", placeholder:"Heading font" });
  const bf = el("input", { class:"bd-input", value: b.body_font || "", placeholder:"Body font" });
  hf.addEventListener("input", () => { b.heading_font = hf.value; onChange && onChange(); });
  bf.addEventListener("input", () => { b.body_font = bf.value; onChange && onChange(); });
  wrap.append(el("div", { class:"fld" }, el("label", {}, "Heading font"), hf), el("div", { class:"fld" }, el("label", {}, "Body font"), bf));
  return wrap;
}
async function doIngest(url){
  if(!url || !url.trim()){ toast("Enter a URL", "err"); return; }
  const host = $("#bdProgress"); if(!host) return;
  const pg = startProgress(host, ["Capturing screenshot…", "Reading brand with vision model…", "Almost there…"]);
  try{
    _pendingBrand = await api.post("/api/brands/ingest", { url: url.trim() }); _genContrast = null;
    pg.done();
    setTimeout(() => { renderToolPanel(); toast("Brand extracted", "ok"); }, 400);
  }catch(e){ pg.fail(e.message); toast("Extract failed: " + e.message, "err"); }
}

// ── Media panel: background image + placed images (upload / URL / stock / AI) ─
async function getImageProviders(){
  if(state.imageProviders) return state.imageProviders;
  try{ state.imageProviders = await api.get("/api/images/providers"); }
  catch{ state.imageProviders = { generate:{active:"builtin",has_real:false}, stock:{has_photo:false} }; }
  return state.imageProviders;
}

// Unified image picker → resolves to an asset URL (or null). Modes: upload / URL / stock / AI.
function chooseImage(){
  return new Promise(async resolve => {
    const prov = await getImageProviders();
    let settled = false;
    const done = v => { if(settled) return; settled = true; m.close(); resolve(v); };
    const pane = el("div", { class:"img-pane" });
    const modes = el("div", { class:"img-modes" });
    [["upload","Upload","upload_file"],["url","URL","link"],["stock","Stock","photo_library"],
     ["generate","AI generate","auto_awesome"]].forEach(([k,label,icon]) => {
      modes.append(el("button", { class:"img-mode", onclick: () => {
        modes.querySelectorAll(".img-mode").forEach(x => x.classList.remove("on"));
        modes.children[["upload","url","stock","generate"].indexOf(k)].classList.add("on");
        setMode(k);
      } }, ic(icon), label));
    });
    const body = el("div", { class:"modal-body" }, modes, pane);
    const m = modal({ title:"Add an image", body, onClose: () => done(null) });

    function setMode(mode){
      pane.innerHTML = "";
      if(mode === "upload"){
        const inp = el("input", { type:"file", accept:"image/*", style:"display:none" });
        inp.addEventListener("change", async e => {
          const f = e.target.files[0]; if(!f) return;
          try{ const r = await api.upload("/api/assets/upload", f); done(r.url); }
          catch(err){ toast("Upload failed: " + err.message, "err"); }
        });
        pane.append(el("button", { class:"btn primary block", onclick: () => inp.click() },
          ic("upload_file"), "Choose an image file"), inp,
          el("p", { class:"img-hint" }, "PNG, JPG, GIF, WEBP or SVG · up to 12 MB."));
      } else if(mode === "url"){
        const i = el("input", { type:"text", placeholder:"https://…/photo.jpg" });
        pane.append(el("div", { class:"fld" }, i,
          el("button", { class:"btn block", onclick: async () => {
            const u = i.value.trim(); if(!u) return;
            try{ const r = await api.post("/api/assets/from-url", { url:u }); done(r.url); }
            catch(err){ toast("Couldn't fetch that image: " + err.message, "err"); }
          } }, "Add from URL")));
      } else if(mode === "stock"){
        const has = prov.stock.has_photo;
        const q = el("input", { type:"text", placeholder: has ? "Search photos — e.g. mountains at dawn" : "Search icons — e.g. rocket" });
        const grid = el("div", { class:"img-grid" });
        const run = async () => {
          const query = q.value.trim(); if(!query) return;
          grid.innerHTML = ""; grid.append(loading("Searching…"));
          try{
            const r = await api.post("/api/images/search", { query });
            grid.innerHTML = "";
            if(!r.results.length){ grid.append(el("div", { class:"img-hint" }, "No results.")); return; }
            r.results.forEach(res => grid.append(el("img", { class:"img-thumb", src:res.thumb, title:res.alt || "",
              onclick: async () => { try{ const a = await api.post("/api/assets/from-url", { url:res.url }); done(a.url); }
                catch(err){ toast("Couldn't use that image: " + err.message, "err"); } } })));
          }catch(err){ grid.innerHTML = ""; grid.append(el("div", { class:"img-hint" }, "Search failed: " + err.message)); }
        };
        pane.append(el("form", { onsubmit: e => { e.preventDefault(); run(); } },
          el("div", { class:"fld" }, q, el("button", { class:"btn", type:"submit" }, "Search"))), grid);
        if(!has) pane.append(el("p", { class:"img-hint" }, "Photo search needs an Unsplash or Pexels key (set UNSPLASH_ACCESS_KEY / PEXELS_API_KEY); icon search works now."));
      } else if(mode === "generate"){
        const g = prov.generate;
        const ta = el("textarea", { class:"ir-editor", rows:2, style:"min-height:54px;height:54px",
          placeholder:"Describe the image — e.g. abstract gradient waves in brand colours" });
        const size = el("select", {}, ...["16:9","1:1","4:3","9:16"].map(s => el("option", { value:s }, s)));
        const gen = el("button", { class:"btn primary block", onclick: async () => {
          const p = ta.value.trim(); if(!p){ toast("Describe the image first", "err"); return; }
          gen.disabled = true; gen.innerHTML = '<span class="spinner"></span> Generating…';
          try{
            const t = brandOrTheme();
            const r = await api.post("/api/images/generate", { prompt:p, size:size.value, palette:[t.primary, t.secondary, t.bg] });
            done(r.url);
          }catch(err){ gen.disabled = false; gen.innerHTML = "Generate image"; toast("Generation failed: " + err.message, "err"); }
        } }, ic("auto_fix_high"), "Generate image");
        pane.append(el("div", { class:"fld" }, ta),
          el("div", { class:"fld", style:"flex-direction:row;gap:8px;align-items:center" }, el("label", {}, "Size"), size),
          gen, el("p", { class:"img-hint" }, "Using " + (g.active === "builtin" ? "built-in art (offline)" : g.active)
            + (g.has_real ? "" : " — add OPENAI_API_KEY / FAL_KEY for photoreal AI generation.")));
      }
    }
    modes.firstChild.classList.add("on");
    setMode("upload");
  });
}

function panelMedia(body){
  const s = state.deck.slides[state.idx];
  // — background image —
  body.append(el("div", { class:"sec-title" }, "Slide background image"));
  if(s.bg_image){
    body.append(el("div", { class:"media-prev" }, el("img", { src:s.bg_image })));
    const r = el("input", { type:"range", min:"0", max:"0.8", step:"0.05", value:String(s.bg_scrim || 0) });
    r.addEventListener("input", () => { s.bg_scrim = parseFloat(r.value); markDirty(); renderPreview(); });
    body.append(el("div", { class:"fld", style:"flex-direction:row;gap:8px;align-items:center" },
      el("label", {}, "Scrim"), r));
    body.append(el("div", { style:"display:flex;gap:8px" },
      el("button", { class:"btn grow", onclick: async () => { const u = await chooseImage(); if(u){ s.bg_image = u; markDirty(); afterStructureChange(); renderToolPanel(); } } }, "Replace"),
      el("button", { class:"btn grow subtle", onclick: () => { s.bg_image = ""; markDirty(); afterStructureChange(); renderToolPanel(); } }, "Remove")));
  } else {
    body.append(el("button", { class:"btn block", onclick: async () => { const u = await chooseImage(); if(u){ s.bg_image = u; if(!s.bg_scrim) s.bg_scrim = 0.4; markDirty(); afterStructureChange(); renderToolPanel(); } } },
      ic("wallpaper"), "Set a background image"));
  }
  body.append(el("hr", { class:"sec-divider" }));
  // — placed images —
  body.append(el("div", { class:"sec-title" }, "Images on this slide"));
  const PRESETS = { right:[0.52,0.16,0.42,0.66], left:[0.06,0.16,0.42,0.66], center:[0.28,0.2,0.44,0.56],
    full:[0.08,0.1,0.84,0.8], top:[0.1,0.08,0.8,0.38], bottom:[0.1,0.54,0.8,0.38] };
  const posSel = el("select", {}, ...Object.keys(PRESETS).map(k => el("option", { value:k }, k[0].toUpperCase() + k.slice(1))));
  body.append(el("div", { class:"fld", style:"flex-direction:row;gap:8px;align-items:center" }, el("label", {}, "Place"), posSel),
    el("button", { class:"btn block", onclick: async () => {
      const u = await chooseImage(); if(!u) return;
      const [x,y,w,h] = PRESETS[posSel.value];
      (s.media = s.media || []).push({ src:u, x, y, w, h, fit:"cover", radius:14, shadow:true });
      markDirty(); afterStructureChange(); renderToolPanel();
    } }, ic("add_photo_alternate"), "Insert an image"));
  (s.media || []).forEach((m, i) => body.append(el("div", { class:"media-row" },
    el("img", { class:"media-thumb", src:m.src }),
    el("span", { class:"media-row-pos" }, `${Math.round(m.w*100)}% × ${Math.round(m.h*100)}%`),
    el("button", { class:"bd-mini", onclick: () => { s.media.splice(i,1); markDirty(); afterStructureChange(); renderToolPanel(); } }, "✕"))));
  if(!(s.media || []).length) body.append(el("div", { class:"check-clean" }, "No placed images yet."));

  // — AI imagery suggestions (1 cheap LLM call → 3 ideas → existing gen/stock pipelines) —
  if(state.status && state.status.llm){
    body.append(el("hr", { class:"sec-divider" }));
    body.append(el("div", { class:"sec-title" }, "Need ideas?"));
    const host = el("div", {});
    const sBtn = el("button", { class:"btn block", onclick: () => suggestImages(s, host, posSel, PRESETS, sBtn) },
      ic("auto_awesome"), "Suggest images for this slide");
    body.append(sBtn, host);
  }
}

async function suggestImages(s, host, posSel, PRESETS, btn){
  btn.disabled = true; const old = btn.innerHTML;
  btn.innerHTML = '<span class="spinner"></span> Thinking…';
  host.innerHTML = "";
  try{
    const r = await api.post("/api/images/suggest", { slide: s, deck_title: state.deck.title || "" });
    host.innerHTML = "";
    const place = (url) => {
      const [x,y,w,h] = PRESETS[posSel.value];
      (s.media = s.media || []).push({ src:url, x, y, w, h, fit:"cover", radius:14, shadow:true });
      markDirty(); afterStructureChange(); renderToolPanel();
      toast("Image placed — adjust position in the Media panel", "ok");
    };
    r.suggestions.forEach(sg => {
      const row = el("div", { class:"sub-card", style:"gap:6px" },
        el("div", { style:"font-size:.82rem;color:#d6dbe7" }, sg.why || sg.query || "Idea"),
        el("div", { style:"font-size:.74rem;color:#8aa0c0;line-height:1.35" }, sg.prompt.slice(0, 140) + (sg.prompt.length > 140 ? "…" : "")));
      const acts = el("div", { style:"display:flex;gap:8px" });
      const gbtn = el("button", { class:"bd-mini", onclick: async () => {
        gbtn.disabled = true; gbtn.textContent = "Generating…";
        try{
          const t = brandOrTheme();
          const g = await api.post("/api/images/generate", { prompt: sg.prompt, size:"4:3", palette:[t.primary, t.secondary, t.bg] });
          place(g.url);
        }catch(e){ toast("Generation failed: " + e.message, "err"); gbtn.disabled = false; gbtn.textContent = "AI generate"; }
      } }, "AI generate");
      const stbtn = el("button", { class:"bd-mini", onclick: async () => {
        stbtn.disabled = true; stbtn.textContent = "Searching…";
        try{
          const sr = await api.post("/api/images/search", { query: sg.query || sg.prompt.split(",")[0] });
          stbtn.disabled = false; stbtn.textContent = "Stock";
          const grid = el("div", { class:"img-grid", style:"margin-top:6px" });
          if(!sr.results.length){ grid.append(el("div", { class:"img-hint" }, "No stock results.")); }
          sr.results.slice(0, 6).forEach(res => grid.append(el("img", { class:"img-thumb", src:res.thumb,
            onclick: async () => { try{ const a = await api.post("/api/assets/from-url", { url:res.url }); place(a.url); }
              catch(e){ toast("Couldn't use that image: " + e.message, "err"); } } })));
          row.append(grid);
        }catch(e){ toast("Search failed: " + e.message, "err"); stbtn.disabled = false; stbtn.textContent = "Stock"; }
      } }, "Stock");
      acts.append(gbtn, stbtn);
      row.append(acts);
      host.append(row);
    });
  }catch(e){
    host.innerHTML = ""; host.append(el("div", { class:"img-hint" }, "Suggestions failed: " + e.message));
  }finally{
    btn.disabled = false; btn.innerHTML = old;
  }
}

// ── Data panel: datasets (CSV / live URL) + bind chart → live data ───────────
async function panelData(body){
  // --- add a dataset: paste/upload CSV, or snapshot a live URL ---
  body.append(el("div", { class:"sec-title" }, "Add a dataset"));
  const name = el("input", { class:"bd-input", placeholder:"Dataset name (optional)" });
  const ta = el("textarea", { class:"bd-input", rows:3, placeholder:"Paste CSV (with a header row)…", style:"font-family:var(--fm);font-size:12px" });
  const file = el("button", { class:"btn subtle block", onclick: () => {
    const inp = $("#csvFile"); inp.onchange = e => { const f = e.target.files[0]; e.target.value=""; if(!f) return; const rd = new FileReader(); rd.onload = () => { ta.value = rd.result; if(!name.value) name.value = f.name.replace(/\.(csv|txt)$/i, ""); }; rd.readAsText(f); }; inp.click();
  } }, ic("upload_file"), "Choose CSV file…");
  body.append(file, name, ta, el("button", { class:"btn primary block", style:"margin-top:7px", onclick: () => uploadCsv(name.value, ta.value) }, "Add CSV dataset"));
  // live URL source
  const url = el("input", { class:"bd-input", style:"margin-top:10px", placeholder:"…or a live data URL (CSV / JSON / Google Sheet / web table)" });
  url.addEventListener("keydown", e => { if(e.key === "Enter") addFromUrl(url.value, name.value); });
  body.append(url, el("button", { class:"btn subtle block", style:"margin-top:6px", onclick: () => addFromUrl(url.value, name.value) }, ic("cloud_download"), "Snapshot from URL"));

  let datasets = [];
  try{ datasets = await api.get("/api/datasets"); }catch{}
  const live = datasets.filter(d => d.source === "url");
  if(datasets.length){
    body.append(el("div", { class:"bd-sub", style:"display:flex;justify-content:space-between;align-items:center" },
      el("span", {}, "Your datasets"),
      live.length ? el("button", { class:"bd-mini", onclick: refreshAllData }, ic("refresh"), "Refresh all") : null));
    datasets.forEach(d => {
      const isUrl = d.source === "url";
      body.append(el("div", { class:"bd-row" },
        ic(isUrl ? "cloud" : "table", isUrl ? "text-cta" : "text-secondary"),
        el("span", { class:"bd-row-name" }, `${d.name}  (${d.rows}×${d.columns.length})` + (isUrl ? "  · live" : "")),
        isUrl ? el("button", { class:"bd-mini", title:"Re-pull this source", onclick: () => refreshDataset(d.id) }, ic("refresh")) : null,
        el("button", { class:"bd-mini danger", onclick: async () => { try{ await api.del("/api/datasets/" + d.id); renderToolPanel(); }catch(e){ toast(e.message,"err"); } } }, "✕")));
    });
  }

  body.append(el("hr", { class:"sec-divider" }));
  body.append(el("div", { class:"sec-title" }, "Bind chart → data"));
  const sl = state.deck.slides[state.idx];
  if(!sl || sl.archetype !== "chart")
    body.append(el("div", { class:"bd-status" }, "Select a chart slide to bind it — its numbers are computed live from your data (and stay editable in PowerPoint)."));
  else if(!datasets.length)
    body.append(el("div", { class:"bd-status" }, "Add a dataset first."));
  else body.append(bindForm(sl, datasets));
}
async function uploadCsv(name, csv){
  if(!csv || !csv.trim()){ toast("Paste or choose a CSV", "err"); return; }
  try{ const d = await api.post("/api/datasets", { name: name || "dataset", csv }); toast("Added dataset: " + d.name, "ok"); renderToolPanel(); }
  catch(e){ toast("Upload failed: " + e.message, "err"); }
}
async function addFromUrl(url, name){
  url = (url || "").trim();
  if(!/^https?:\/\//.test(url)){ toast("Enter a valid http(s) URL", "err"); return; }
  const w = edWorking("Snapshotting the data source…");
  try{ const d = await api.post("/api/datasets/from-url", { url, name: name || "" }); w.close(); toast(`Added live dataset: ${d.name} (${d.rows} rows)`, "ok"); renderToolPanel(); }
  catch(e){ w.close(); toast("Could not load: " + e.message, "err"); }
}
async function refreshDataset(id){
  const w = edWorking("Refreshing data…");
  try{
    const d = await api.post("/api/datasets/" + id + "/refresh", {});
    const notes = await applyBindings();
    w.close(); toast(`Refreshed ${d.name} — ${d.rows} rows`, "ok"); renderToolPanel();
  }catch(e){ w.close(); toast("Refresh failed: " + e.message, "err"); }
}
async function refreshAllData(){
  const w = edWorking("Refreshing all live data…");
  try{
    const datasets = await api.get("/api/datasets");
    for(const d of datasets.filter(x => x.source === "url")) await api.post("/api/datasets/" + d.id + "/refresh", {});
    await applyBindings();
    w.close(); toast("Live data refreshed", "ok"); renderToolPanel();
  }catch(e){ w.close(); toast("Refresh failed: " + e.message, "err"); }
}
// recompute every bound chart from its dataset → bake live numbers into the deck
async function applyBindings(){
  try{
    const r = await api.post("/api/bind/apply", { deck: state.deck });
    state.deck = r.deck; markDirty(); afterStructureChange();
    return r.notes || [];
  }catch(e){ toast("Could not compute data: " + e.message, "err"); return null; }
}
function bindForm(sl, datasets){
  const wrap = el("div", {});
  const cur = sl.content.bind || {};
  const kind = sl.content.chart || "bar";
  const isXY = (kind === "scatter" || kind === "bubble");
  const dsSel = el("select", { class:"bd-input" });
  datasets.forEach(d => dsSel.append(el("option", { value: d.id }, d.name)));
  if(cur.dataset) dsSel.value = cur.dataset;
  const xSel = el("select", { class:"bd-input" }), ySel = el("select", { class:"bd-input" });
  const rSel = el("select", { class:"bd-input" });
  const aggSel = el("select", { class:"bd-input" });
  ["none","sum","mean","count"].forEach(a => aggSel.append(el("option", { value:a }, a)));
  if(cur.agg) aggSel.value = cur.agg;
  const fillCols = () => {
    const d = datasets.find(x => x.id === dsSel.value) || datasets[0];
    [xSel, ySel, rSel].forEach(s => s.innerHTML = "");
    d.columns.forEach(c => { xSel.append(el("option",{value:c},c)); ySel.append(el("option",{value:c},c)); rSel.append(el("option",{value:c},c)); });
    if(cur.x) xSel.value = cur.x; if(cur.y) ySel.value = cur.y; if(cur.r) rSel.value = cur.r;
  };
  dsSel.addEventListener("change", fillCols); fillCols();
  wrap.append(fld("Dataset", dsSel),
    fld(isXY ? "X axis (numeric)" : "X — labels", xSel),
    fld(isXY ? "Y axis (numeric)" : "Y — values", ySel));
  if(kind === "bubble") wrap.append(fld("Bubble size", rSel));
  if(!isXY) wrap.append(fld("Aggregate Y per label", aggSel));
  wrap.append(el("button", { class:"btn primary block", onclick: async () => {
      sl.content.bind = isXY
        ? { dataset: dsSel.value, x: xSel.value, y: ySel.value, ...(kind === "bubble" ? { r: rSel.value } : {}), limit: 40 }
        : { dataset: dsSel.value, x: xSel.value, y: ySel.value, agg: aggSel.value, sort: "desc", limit: 12 };
      await applyBindings();                            // live: compute now, show in preview
      toast("Chart bound — numbers computed live from data", "ok"); renderToolPanel();
    } }, cur.dataset ? "Update binding" : "Bind chart"));
  if(cur.dataset) wrap.append(el("button", { class:"bd-mini danger", style:"margin-top:8px",
    onclick: () => { delete sl.content.bind; markDirty(); renderPreview(); renderInspector(); renderToolPanel(); toast("Unbound (numbers kept)", "ok"); } }, "Unbind"));
  return wrap;
}
const fld = (label, ctrl) => el("div", { class:"fld" }, el("label", {}, label), ctrl);

// ── Review panel: quality + version history ──────────────────────────────────
async function panelReview(body){
  // AI Deck Doctor — one click: repair everything, review a before/after diff,
  // apply only the slides you like.
  body.append(el("div", { class:"sec-title" }, "Deck Doctor"));
  body.append(el("div", { class:"coach-card" },
    el("div", { class:"coach-card-head" }, ic("medical_services", "text-secondary"), el("b", {}, "Full checkup & fix")),
    el("p", { class:"coach-card-desc" }, "Runs every critic, fixes what it can"
      + (state.status.llm ? " (incl. AI title rewrites)" : "") + ", then shows a before/after diff — you choose what to keep."),
    el("button", { class:"btn block subtle", onclick: deckDoctor }, ic("healing"), "Run Deck Doctor")));
  body.append(el("hr", { class:"sec-divider" }));
  body.append(el("div", { class:"sec-title" }, "Quality"));
  const qbox = el("div", { id:"qBox" }); qbox.append(loading("Scoring…"));
  body.append(qbox);
  body.append(el("hr", { class:"sec-divider" }));
  body.append(el("div", { class:"sec-title" }, "Version history"));
  const hbox = el("div", { id:"hBox" });
  body.append(hbox);
  runCritique(qbox);
  renderHistory(hbox);
}
const DIM_LABELS = { narrative:"Narrative", design:"Design", data:"Data", density:"Density", accessibility:"Accessibility", factual:"Fact-check", fit:"Fit" };
const SEV = { error:"#ff5c6c", warn:"#f5a524", info:"#22d3ee" };
function scoreVerdict(s){ if(s>=90) return ["Excellent","#16c784"]; if(s>=75) return ["Good","#22d3ee"]; if(s>=55) return ["Needs work","#f5a524"]; return ["Weak","#ff5c6c"]; }

async function runCritique(box){
  box.innerHTML = ""; box.append(loading("Scoring…"));
  try{
    const r = await api.post("/api/critique", { deck: state.deck });
    state.quality = r; updateFixButton(); renderFilmstrip();
    renderQuality(box, r);
  }
  catch(e){ box.innerHTML = ""; box.append(el("div", { class:"check-item struct" }, "Check failed: " + e.message)); }
}
function renderQuality(box, r){
  box.innerHTML = "";
  const [verdict, color] = scoreVerdict(r.score);
  box.append(el("div", { class:"q-score" },
    el("div", { class:"q-num", style:"color:" + color }, String(r.score)),
    el("div", { class:"q-meta" }, el("div", { class:"q-verdict", style:"color:" + color }, verdict),
      el("div", { class:"q-counts" }, `${r.counts.error} errors · ${r.counts.warn} warnings · ${r.counts.info} notes`))));

  const fixable = r.findings.filter(f => f.fixable).length;
  const actions = el("div", { class:"q-actions" });
  const fixBtn = el("button", { class:"btn primary block", onclick: () => autoFix(box) }, fixable ? `Auto-fix ${fixable} issue${fixable>1?"s":""}` : "Re-check");
  actions.append(fixBtn);
  if(state.status.mode !== "deterministic"){
    const cb = el("input", { type:"checkbox", id:"qActionTitles" });
    actions.append(el("label", { class:"q-checkbox" }, cb, document.createTextNode(" also rewrite weak titles with AI")));
  }
  box.append(actions);

  const dims = el("div", { class:"q-dims" });
  for(const [k, label] of Object.entries(DIM_LABELS)){
    const d = r.dimensions[k]; if(!d) continue;
    const [, c] = scoreVerdict(d.score);
    dims.append(el("div", {}, el("div", { class:"q-dim-top" }, el("span", {}, label), el("span", { style:"color:" + c }, d.score)),
      el("div", { class:"q-bar" }, el("i", { style:`width:${d.score}%;background:${c}` }))));
  }
  box.append(dims);

  if(!r.findings.length){ box.append(el("div", { class:"check-clean" }, "✓ No issues found.")); return; }
  box.append(el("div", { class:"check-group-title" }, "Findings"));
  r.findings.forEach(f => box.append(el("div", { class:"q-find" + (f.slide != null ? " jump" : ""),
      onclick: f.slide != null ? () => select(f.slide) : null },
    el("span", { class:"q-dot", style:"background:" + (SEV[f.severity]||"#888") }),
    el("div", { class:"q-find-body" }, el("div", { class:"q-find-msg" }, f.message),
      el("div", { class:"q-find-meta" }, DIM_LABELS[f.dim] + (f.slide != null ? ` · slide ${f.slide+1}` : "") + (f.fixable ? " · auto-fixable" : ""))))));
}
// ── AI Deck Doctor: repair + before/after diff + selective apply ─────────────
async function deckDoctor(){
  const w = edWorking("Deck Doctor: running all critics & repairs…");
  let before, repaired;
  try{
    before = await api.post("/api/critique", { deck: state.deck });
    const r = await api.post("/api/repair", { deck: state.deck, action_titles: !!state.status.llm });
    repaired = r;
  }catch(e){ w.close(); toast("Doctor failed: " + e.message, "err"); return; }
  w.close();
  // which slides actually changed?
  const changed = [];
  state.deck.slides.forEach((s, i) => {
    const after = repaired.deck.slides[i];
    if(after && JSON.stringify(s) !== JSON.stringify(after)) changed.push(i);
  });
  if(!changed.length){
    toast(`Nothing to fix — the deck scores ${before.score}/100`, "ok");
    return;
  }
  const afterScore = (await api.post("/api/critique", { deck: repaired.deck }).catch(() => null)) || {};
  const picks = new Set(changed);
  const list = el("div", { class:"flex flex-col gap-3", style:"max-height:56vh;overflow-y:auto" });
  changed.forEach(i => {
    const beforeFr = el("iframe", { class:"var-frame", title:"before" });
    const afterFr = el("iframe", { class:"var-frame", title:"after" });
    const cb = el("input", { type:"checkbox", class:"accent-primary" }); cb.checked = true;
    cb.addEventListener("change", () => { cb.checked ? picks.add(i) : picks.delete(i); });
    list.append(el("div", { class:"sub-card" },
      el("label", { class:"sc-head", style:"cursor:pointer" }, cb,
        el("b", {}, `Slide ${i + 1} — ${slideTitle(state.deck.slides[i]).slice(0, 50)}`)),
      el("div", { style:"display:flex;gap:10px" },
        el("div", { class:"var-cell" }, el("div", { class:"img-hint" }, "Before"), beforeFr),
        el("div", { class:"var-cell" }, el("div", { class:"img-hint" }, "After"), afterFr))));
    for(const [fr, sl] of [[beforeFr, state.deck.slides[i]], [afterFr, repaired.deck.slides[i]]]){
      fetch("/api/render", { method:"POST", headers:{ "Content-Type":"application/json" },
        body: JSON.stringify({ deck: { ...state.deck, slides: [sl] } }) })
        .then(r => r.text()).then(h => { fr.srcdoc = h; }).catch(() => {});
    }
  });
  let m;
  const apply = el("button", { class:"btn primary block", style:"margin-top:10px", onclick: () => {
    let n = 0;
    picks.forEach(i => { state.deck.slides[i] = repaired.deck.slides[i]; n++; });
    markDirty(); afterStructureChange(); m.close();
    toast(n ? `Doctor applied ${n} slide fix${n>1?"es":""} (Ctrl+Z to undo)` : "Nothing applied", n ? "ok" : "");
    if(state.activeTool === "review") renderToolPanel();
  } }, ic("healing"), "Apply selected fixes");
  m = modal({ title: `Deck Doctor — ${changed.length} slide${changed.length>1?"s":""} improved`,
    sub: `Score ${before.score} → ${afterScore.score ?? "?"} if you apply everything. `
       + `Repairs: ${(repaired.applied || []).slice(0, 4).join(" · ").slice(0, 160) || "structural fixes"}.`,
    body: el("div", {}, list, apply), wide: true });
}

async function autoFix(box){
  const useTitles = $("#qActionTitles") && $("#qActionTitles").checked;
  box.innerHTML = ""; box.append(loading(useTitles ? "Repairing + rewriting titles…" : "Repairing…"));
  try{
    const r = await api.post("/api/repair", { deck: state.deck, action_titles: !!useTitles });
    state.deck = r.deck; markDirty(); afterStructureChange();
    toast(r.applied.length ? `Applied ${r.applied.length} fix${r.applied.length>1?"es":""}` : "Nothing to fix", "ok");
    const q = await api.post("/api/critique", { deck: state.deck });
    state.quality = q; updateFixButton(); renderFilmstrip();
    renderQuality(box, q);
  }catch(e){ toast("Auto-fix failed: " + e.message, "err"); runCritique(box); }
}
async function renderHistory(box){
  box.innerHTML = ""; box.append(loading("Loading…"));
  try{
    const vs = await api.get("/api/decks/" + state.id + "/versions");
    box.innerHTML = "";
    box.append(el("button", { class:"bd-mini", style:"margin-bottom:10px",
      onclick: () => saveRestorePoint(box) }, "+ Save restore point"));
    if(!vs.length){ box.append(el("div", { class:"check-clean" }, "No snapshots yet.")); return; }
    vs.forEach((v, i) => {
      const label = v.label
        ? el("span", { class:"bd-row-name", style:"font-weight:700" }, "★ " + v.label)
        : el("span", { class:"bd-row-name" }, (i === 0 ? "● " : "") + new Date(v.ts*1000).toLocaleString() + "  ·  " + v.slides + " slides");
      box.append(el("div", { class:"bd-row" }, label,
        el("button", { class:"bd-mini", onclick: () => restoreVersion(v.vid, box) }, (i === 0 && !v.label) ? "current" : "restore")));
    });
  }catch(e){ box.innerHTML = ""; box.append(el("div", { class:"check-item struct" }, e.message)); }
}
async function saveRestorePoint(box){
  const label = await modalText({ title:"Name this restore point", value:"", okLabel:"Save", placeholder:"e.g. Before the redesign" });
  if(label == null) return;
  try{
    await api.post("/api/decks/" + state.id + "/snapshot", { label, deck: state.deck });
    toast("Restore point saved", "ok"); renderHistory(box);
  }catch(e){ toast("Could not save: " + e.message, "err"); }
}
async function restoreVersion(vid, box){
  try{
    const r = await api.post("/api/decks/" + state.id + "/restore/" + vid, {});
    state.deck = r.deck; state.idx = 0; $("#edTitle").value = state.deck.title; afterStructureChange();
    setSaveStatus("saved"); toast("Restored that version", "ok"); renderHistory(box);
  }catch(e){ toast("Restore failed: " + e.message, "err"); }
}

function loading(label){ return el("div", { class:"loading-block" }, el("span", { class:"spinner" }), label || "Loading…"); }

// ============================================================================
// EXPORT / SHARE
// ============================================================================
async function exportAction(act){
  if(act === "copylink"){
    const link = location.origin + "/#/deck/" + state.id;
    try{ await navigator.clipboard.writeText(link); toast("Deck link copied", "ok"); }
    catch{ toast(link); }
    return;
  }
  toast("Exporting " + act.toUpperCase() + "…");
  try{
    const blob = await api.blob("/api/export/" + act, { deck: state.deck });
    const fname = act === "microsite"
      ? (slug(state.deck.title) || "deck") + "-share.html"
      : (slug(state.deck.title) || "deck") + "." + act;
    downloadBlob(blob, fname);
    toast(act.toUpperCase() + " downloaded", "ok");
  }catch(e){ toast("Export failed: " + e.message, "err"); }
}
function downloadBlob(blob, filename){
  const url = URL.createObjectURL(blob);
  const a = el("a", { href: url, download: filename });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ============================================================================
// PRESENT MODE
// ============================================================================
let _presentIdx = 0, _presentTimer = null, _presentT0 = 0;
function wirePresent(){
  $("#presentPrev").addEventListener("click", () => presentGoto(_presentIdx - 1));
  $("#presentNext").addEventListener("click", () => presentGoto(_presentIdx + 1));
  $("#btnPresentExit").addEventListener("click", closePresent);
  $("#btnPresentNotes").addEventListener("click", togglePresentNotes);
}
async function openPresent(){
  if(!state.deck) return;
  $("#screen-present").classList.remove("hidden");
  _presentIdx = state.idx;
  const f = $("#presentFrame");
  f.onload = () => presentGoto(_presentIdx);
  try{
    const html = await (await fetch("/api/render", { method:"POST", headers:{ "Content-Type":"application/json" }, body: JSON.stringify({ deck: state.deck }) })).text();
    f.onload = () => { presentGoto(_presentIdx); applyPresentTransitions(); };
    f.srcdoc = html;
  }catch(e){ toast("Could not start present mode", "err"); closePresent(); return; }
  _presentT0 = Date.now();
  clearInterval(_presentTimer);
  _presentTimer = setInterval(() => {
    const s = Math.floor((Date.now() - _presentT0) / 1000);
    $("#presentTimer").textContent = String(Math.floor(s/60)).padStart(2,"0") + ":" + String(s%60).padStart(2,"0");
  }, 500);
  presentUpdate();
}
// ── present transitions (T key cycles none → fade → slide → zoom) ───────────
const PRESENT_TRANS = ["none", "fade", "slide", "zoom"];
function presentTransMode(){ return localStorage.getItem("df_trans") || "none"; }
function cyclePresentTrans(){
  const cur = PRESENT_TRANS.indexOf(presentTransMode());
  const next = PRESENT_TRANS[(cur + 1) % PRESENT_TRANS.length];
  localStorage.setItem("df_trans", next);
  applyPresentTransitions();
  toast("Transition: " + next + "  (press T to change)", "ok");
}
function applyPresentTransitions(){
  let doc; try{ doc = $("#presentFrame").contentDocument; }catch{ return; }
  if(!doc || !doc.body) return;
  const mode = presentTransMode();
  let st = doc.getElementById("df-trans-css");
  if(mode === "none"){
    if(st) st.remove();
    doc.body.removeAttribute("data-trans");
    doc.querySelectorAll(".slot").forEach(s => s.classList.remove("pt-active"));
    return;
  }
  if(!st){
    st = doc.createElement("style"); st.id = "df-trans-css";
    st.textContent = `
      body[data-trans]{overflow:hidden!important}
      body[data-trans] .slot{position:fixed!important;inset:0;margin:0!important;display:flex;
        align-items:center;justify-content:center;opacity:0;pointer-events:none;
        transition:opacity .5s ease, transform .55s cubic-bezier(.22,.8,.3,1)}
      body[data-trans] .slot.pt-active{opacity:1;pointer-events:auto;transform:none}
      body[data-trans="slide"] .slot:not(.pt-active){transform:translateX(7%)}
      body[data-trans="zoom"]  .slot:not(.pt-active){transform:scale(.93)}`;
    doc.head.appendChild(st);
  }
  doc.body.setAttribute("data-trans", mode);
  doc.querySelectorAll(".slot").forEach((s, i) => s.classList.toggle("pt-active", i === _presentIdx));
}

function presentGoto(i){
  const n = state.deck.slides.length;
  _presentIdx = Math.max(0, Math.min(n - 1, i));
  try{
    const doc = $("#presentFrame").contentDocument;
    if(presentTransMode() !== "none" && doc && doc.body.hasAttribute("data-trans")){
      doc.querySelectorAll(".slot").forEach((s, j) => s.classList.toggle("pt-active", j === _presentIdx));
    }else{
      const slots = doc && doc.querySelectorAll(".slot");
      if(slots && slots[_presentIdx]) slots[_presentIdx].scrollIntoView({ block:"center" });
    }
  }catch(e){}
  presentUpdate();
}
function presentUpdate(){
  const n = state.deck.slides.length;
  $("#presentPos").textContent = `${_presentIdx + 1} / ${n}`;
  $("#presentProgress").style.width = (n ? ((_presentIdx + 1) / n * 100) : 0) + "%";
  const note = (state.deck.slides[_presentIdx] && state.deck.slides[_presentIdx].notes) || "No speaker notes for this slide. Add them in the AI panel → Coach → Speaker notes.";
  $("#presentNotesBody").textContent = note;
  broadcastPresenter();
}

// ── presenter view (press N): a second window with notes, timer & what's next ─
let _presenterWin = null, _presentBC = null;
function broadcastPresenter(){
  if(!_presentBC) return;
  const s = state.deck.slides[_presentIdx] || {};
  const nx = state.deck.slides[_presentIdx + 1];
  _presentBC.postMessage({ idx: _presentIdx, total: state.deck.slides.length,
    title: slideTitle(s), notes: s.notes || "(no notes)",
    nextTitle: nx ? slideTitle(nx) : "— end of deck —", t0: _presentT0 });
}
function openPresenterView(){
  if(_presenterWin && !_presenterWin.closed){ _presenterWin.focus(); return; }
  if(!_presentBC){
    _presentBC = new BroadcastChannel("df-present");
    _presentBC.onmessage = e => { if(e.data && typeof e.data.nav === "number") presentGoto(_presentIdx + e.data.nav); };
  }
  _presenterWin = window.open("", "dfPresenter", "width=900,height=600");
  if(!_presenterWin){ toast("Pop-up blocked — allow pop-ups for the presenter view", "err"); return; }
  _presenterWin.document.write(`<!doctype html><html><head><title>Presenter — DeckForge</title><style>
    body{margin:0;background:#0b0f17;color:#e7ecf5;font:15px/1.5 system-ui,sans-serif;display:flex;flex-direction:column;height:100vh}
    header{display:flex;justify-content:space-between;align-items:center;padding:14px 20px;border-bottom:1px solid #243044}
    #clk{font:700 34px/1 ui-monospace,monospace;color:#7c5cff}
    #pos{color:#8aa0c0;font-weight:700}
    main{flex:1;display:grid;grid-template-columns:1.5fr 1fr;gap:0;min-height:0}
    section{padding:18px 20px;overflow-y:auto}
    section+section{border-left:1px solid #243044;background:#0e1422}
    h2{font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#8aa0c0;margin:0 0 8px}
    #title{font-size:22px;font-weight:800;margin-bottom:10px}
    #notes{font-size:17px;white-space:pre-wrap;color:#cfd5e4}
    #next{font-size:17px;font-weight:700;color:#22d3ee}
    footer{padding:10px 20px;border-top:1px solid #243044;display:flex;gap:10px}
    button{background:#1c2940;color:#e7ecf5;border:1px solid #33405a;border-radius:10px;padding:9px 22px;font-size:15px;cursor:pointer}
    button:hover{background:#27375a}
  </style></head><body>
    <header><span id="pos">— / —</span><span id="clk">00:00</span></header>
    <main>
      <section><h2>Current slide</h2><div id="title">—</div><h2>Notes</h2><div id="notes">—</div></section>
      <section><h2>Up next</h2><div id="next">—</div></section>
    </main>
    <footer><button id="pv">‹ Previous</button><button id="nx">Next ›</button></footer>
    <script>
      const bc = new BroadcastChannel("df-present"); let t0 = Date.now();
      bc.onmessage = e => { const d = e.data || {}; if(d.t0) t0 = d.t0;
        document.getElementById("pos").textContent = (d.idx+1) + " / " + d.total;
        document.getElementById("title").textContent = d.title || "—";
        document.getElementById("notes").textContent = d.notes || "—";
        document.getElementById("next").textContent = d.nextTitle || "—"; };
      setInterval(() => { const s = Math.floor((Date.now() - t0)/1000);
        document.getElementById("clk").textContent = String(Math.floor(s/60)).padStart(2,"0") + ":" + String(s%60).padStart(2,"0"); }, 500);
      document.getElementById("pv").onclick = () => bc.postMessage({ nav: -1 });
      document.getElementById("nx").onclick = () => bc.postMessage({ nav: 1 });
      document.addEventListener("keydown", e => {
        if(["ArrowRight","ArrowDown"," ","PageDown"].includes(e.key)) bc.postMessage({ nav: 1 });
        else if(["ArrowLeft","ArrowUp","PageUp"].includes(e.key)) bc.postMessage({ nav: -1 }); });
    <\/script></body></html>`);
  _presenterWin.document.close();
  setTimeout(broadcastPresenter, 300);
  toast("Presenter view opened — arrows work from either window", "ok");
}
function togglePresentNotes(){
  const on = $("#presentNotes").classList.toggle("show");
  $("#btnPresentNotes").classList.toggle("pbtn-on", on);
}
function closePresent(){
  $("#screen-present").classList.add("hidden"); clearInterval(_presentTimer);
  if(_presentAltTheme){ state.deck.theme_key = _presentAltTheme; _presentAltTheme = null; renderPreview(); }
  if(_presenterWin && !_presenterWin.closed){ try{ _presenterWin.close(); }catch{} }
  _presenterWin = null;
}

// ── present-mode dark/light twin (press B — "the room is too bright") ────────
let _presentAltTheme = null;          // original theme_key while the twin shows
async function presentPairToggle(){
  if(state.deck.brand){ toast("Light/dark swap works with themes (a brand kit is applied)", ""); return; }
  const cur = themeOf(state.deck.theme_key);
  let targetKey;
  if(_presentAltTheme){ targetKey = _presentAltTheme; _presentAltTheme = null; }
  else{
    const cands = state.themes.filter(t => t.dark !== cur.dark);
    const pick = cands.find(t => t.category === cur.category && t.style === cur.style)
      || cands.find(t => t.category === cur.category) || cands[0];
    if(!pick){ toast("No twin theme available", ""); return; }
    _presentAltTheme = state.deck.theme_key;
    targetKey = pick.key;
  }
  state.deck.theme_key = targetKey;   // temporary — restored when present mode closes
  const f = $("#presentFrame");
  f.onload = () => presentGoto(_presentIdx);
  try{
    const html = await (await fetch("/api/render", { method:"POST", headers:{ "Content-Type":"application/json" }, body: JSON.stringify({ deck: state.deck }) })).text();
    f.srcdoc = html;
    toast("Theme: " + themeOf(targetKey).name + " — press B to switch back", "ok");
  }catch(e){ toast("Could not switch theme", "err"); }
}

// ── arrow-key theme cycling while the Design panel is open ──────────────────
function themeCycleList(){
  const inMode = state.themes.filter(t => state.themeMode === "dark" ? t.dark : !t.dark);
  const sub = state.themeSub || "all";
  const list = inMode.filter(t => sub === "all" || t.category === sub);
  return list.length ? list : state.themes;
}
function cycleTheme(dir){
  if(!state.themes.length) return;
  const list = themeCycleList();
  const i = list.findIndex(t => t.key === state.deck.theme_key);
  const next = list[((i < 0 ? 0 : i) + dir + list.length) % list.length];
  applyTheme(next.key);
  if(state.activeTool === "design") renderToolPanel();
  toast(`Theme: ${next.name}  (${list.indexOf(next) + 1}/${list.length} — ← → to keep trying)`, "");
}

// ============================================================================
// SETTINGS / HELP
// ============================================================================
function openSettings(){
  const st = state.status;
  const provBox = el("div", { class:"prov-list" }, el("div", { class:"img-hint" }, "Loading providers…"));
  const ollamaBox = el("div", {});
  const body = el("div", { class:"modal-body" },
    el("div", { class:"bd-row" }, ic("bolt", "text-secondary"), el("span", { class:"bd-row-name" }, "Engine"), el("b", {}, st.label)),
    st.model ? el("div", { class:"bd-row" }, ic("memory", "text-secondary"), el("span", { class:"bd-row-name" }, "Model"), el("b", {}, st.model)) : null,
    el("div", { class:"bd-row" }, ic("tag", "text-secondary"), el("span", { class:"bd-row-name" }, "Version"), el("b", {}, st.version || "—")),
    el("p", { style:"font-size:12.5px;color:var(--on-variant);line-height:1.6;margin:10px 0" },
      st.llm ? "AI generation is active. Detailed decks can take 1–2 minutes." : "Running the built-in deterministic generator. Add an API key to .env in the project folder and restart to enable AI generation."),
    el("div", { class:"sec-title" }, "AI providers"),
    el("p", { style:"font-size:11.5px;color:var(--on-variant);line-height:1.55;margin:0 0 6px" },
      "Bring your own provider. The active one is auto-selected, or force it with DECKFORGE_PROVIDER and set <PROV>_API_KEY in .env (restart to apply)."),
    provBox, ollamaBox);
  const close = el("button", { class:"btn primary" }, "Close");
  const m = modal({ title:"Settings", body, foot: el("div", { class:"modal-foot" }, close), wide:true });
  close.addEventListener("click", () => m.close());

  // providers (async — read-only status)
  api.get("/api/providers").then(d => {
    provBox.innerHTML = "";
    d.providers.filter(p => p.id !== "deterministic").forEach(p => {
      const on = p.configured, active = p.id === d.active;
      provBox.append(el("div", { class:"prov-row" + (active ? " active" : "") },
        el("span", { class:"prov-dot" + (on ? " on" : "") }),
        el("span", { class:"prov-name" }, p.label, p.local ? el("span", { class:"prov-tag" }, "local") : null,
          p.vision ? el("span", { class:"prov-tag" }, "vision") : null),
        el("span", { class:"prov-model" }, p.model || ""),
        active ? el("span", { class:"prov-active" }, "active") : (on ? el("span", { class:"prov-ready" }, "ready") : null)));
    });
  }).catch(() => { provBox.innerHTML = ""; provBox.append(el("div", { class:"img-hint" }, "Could not load providers.")); });

  // ollama local models
  api.get("/api/providers/ollama/models").then(d => {
    ollamaBox.innerHTML = "";
    ollamaBox.append(el("div", { class:"sec-title", style:"margin-top:12px" }, "Local models (Ollama)"));
    if(!d.available){
      ollamaBox.append(el("p", { style:"font-size:11.5px;color:var(--on-variant);line-height:1.55" },
        "Ollama not detected. Install it and run `ollama serve`, then set DECKFORGE_PROVIDER=ollama in .env."));
      return;
    }
    const installed = new Set((d.installed || []).map(m => m.name));
    if(installed.size) ollamaBox.append(el("div", { class:"img-hint" }, "Installed: " + [...installed].join(", ")));
    (d.supported || []).forEach(s => {
      const have = [...installed].some(n => n === s.name || n.startsWith(s.name + ":") || n.startsWith(s.name));
      const btn = el("button", { class:"bd-mini" + (have ? "" : ""), disabled: have ? "" : null },
        have ? "installed" : "pull");
      if(!have) btn.addEventListener("click", async () => {
        btn.textContent = "pulling…"; btn.disabled = true;
        try{ await api.post("/api/providers/ollama/pull", { model: s.name }); btn.textContent = "installed"; toast("Pulled " + s.name, "ok"); }
        catch(e){ btn.textContent = "pull"; btn.disabled = false; toast("Pull failed: " + e.message, "err"); }
      });
      ollamaBox.append(el("div", { class:"prov-row" },
        el("span", { class:"prov-dot" + (have ? " on" : "") }),
        el("span", { class:"prov-name" }, s.label, el("span", { class:"prov-tag" }, s.size)),
        el("span", { class:"prov-model" }, s.good_for || ""), btn));
    });
  }).catch(() => {});
}
function openHelp(){
  const rows = [
    ["layers","Slides","Reorder (drag), add, duplicate or delete slides."],
    ["auto_awesome","AI","Generate, transform (translate/retarget/tone/concise/expand) and coach (notes, Q&A, audience sim)."],
    ["palette","Design","Pick a theme, or extract a brand from a URL and apply a mood."],
    ["database","Data","Upload a CSV and bind a chart slide to it."],
    ["rate_review","Review","Score the deck, auto-fix issues, and restore earlier versions."],
  ];
  const body = el("div", { class:"modal-body" },
    el("p", { style:"font-size:13px;color:var(--on-variant);margin:0 0 12px;line-height:1.6" }, "Edit a slide in the right panel. Use the left tools for everything else. Arrow keys move between slides; the deck autosaves."),
    ...rows.map(([i,t,d]) => el("div", { class:"bd-row" }, ic(i,"text-primary"), el("span", {}, el("b", { style:"font-size:13px" }, t), el("div", { style:"font-size:12px;color:var(--on-variant)" }, d)))));
  const close = el("button", { class:"btn primary" }, "Got it");
  const m = modal({ title:"Quick guide", body, foot: el("div", { class:"modal-foot" }, close) });
  close.addEventListener("click", () => m.close());
}

// ============================================================================
// GLOBAL KEYBOARD
// ============================================================================
function wireGlobalKeys(){
  document.addEventListener("keydown", e => {
    // present mode owns the keyboard while open
    if(!$("#screen-present").classList.contains("hidden")){
      if(e.key === "Escape") closePresent();
      else if(["ArrowRight","ArrowDown"," ","PageDown"].includes(e.key)){ presentGoto(_presentIdx + 1); e.preventDefault(); }
      else if(["ArrowLeft","ArrowUp","PageUp"].includes(e.key)){ presentGoto(_presentIdx - 1); e.preventDefault(); }
      else if(e.key === "b" || e.key === "B"){ presentPairToggle(); e.preventDefault(); }
      else if(e.key === "n" || e.key === "N"){ openPresenterView(); e.preventDefault(); }
      else if(e.key === "t" || e.key === "T"){ cyclePresentTrans(); e.preventDefault(); }
      return;
    }
    if($("#screen-editor").classList.contains("hidden")) return;          // only in editor
    // coach report overlay owns the keyboard while open (Esc closes it)
    if(!$("#coachOverlay").classList.contains("hidden")){ if(e.key === "Escape") closeCoach(); return; }
    if($(".modal-back")) return;                                          // a modal is open
    // global undo / redo — works even while typing (the whole deck is the unit)
    const meta = e.ctrlKey || e.metaKey;
    if(meta && (e.key === "z" || e.key === "Z")){ e.preventDefault(); e.shiftKey ? redo() : undo(); return; }
    if(meta && (e.key === "y" || e.key === "Y")){ e.preventDefault(); redo(); return; }
    if(e.target.matches("input,textarea,select,[contenteditable]")) return;
    // Design panel open → ←/→ try themes live (slide nav still on filmstrip clicks)
    if(state.activeTool === "design" && !meta && (e.key === "ArrowLeft" || e.key === "ArrowRight")){
      cycleTheme(e.key === "ArrowRight" ? 1 : -1); e.preventDefault(); return;
    }
    // slide ops (only when not typing in a field)
    if(meta && ["ArrowUp","ArrowLeft"].includes(e.key) && e.shiftKey === false){ moveSlide(state.idx, state.idx - 1); e.preventDefault(); return; }
    if(meta && ["ArrowDown","ArrowRight"].includes(e.key) && e.shiftKey === false){ moveSlide(state.idx, state.idx + 1); e.preventDefault(); return; }
    if(meta && (e.key === "d" || e.key === "D")){ e.preventDefault(); dupSlide(); return; }
    if(meta && (e.key === "c" || e.key === "C") && !getSelection().toString()){ e.preventDefault(); copySlide(false); return; }
    if(meta && (e.key === "x" || e.key === "X") && !getSelection().toString()){ e.preventDefault(); copySlide(true); return; }
    if(meta && (e.key === "v" || e.key === "V")){ e.preventDefault(); pasteSlide(); return; }
    if(e.key === "Delete"){ e.preventDefault(); delSlide(); return; }
    if(e.key === "?"){ e.preventDefault(); openShortcuts(); return; }
    if(e.key === "ArrowRight"){ select(state.idx + 1); e.preventDefault(); }
    else if(e.key === "ArrowLeft"){ select(state.idx - 1); e.preventDefault(); }
  });
}

// ── '?' keyboard-shortcut cheatsheet ─────────────────────────────────────────
function openShortcuts(){
  const groups = [
    ["Slides", [["←  /  →", "Previous / next slide"], ["Ctrl+←  /  Ctrl+→", "Move slide left / right"],
      ["Ctrl+D", "Duplicate slide"], ["Ctrl+C / X / V", "Copy / cut / paste slide (works across decks)"],
      ["Del", "Delete slide"], ["Right-click a thumbnail", "Slide menu"], ["Drag a thumbnail", "Reorder"]]],
    ["Editing", [["Ctrl+Z / Ctrl+Shift+Z", "Undo / redo"], ["Ctrl+Y", "Redo"],
      ["Ctrl+Enter (in AI box)", "Run the AI edit"], ["← / → (Design panel open)", "Try the previous / next theme live"]]],
    ["Present mode", [["→ / Space / PgDn", "Next"], ["← / PgUp", "Previous"], ["N", "Presenter view (notes + timer + next slide)"], ["T", "Cycle slide transition (none/fade/slide/zoom)"], ["B", "Swap to the dark/light twin theme"], ["Esc", "Exit"]]],
    ["Home", [["Ctrl+Enter (in prompt)", "Generate deck"]]],
  ];
  const body = el("div", { class: "flex flex-col gap-4" });
  groups.forEach(([name, rows]) => {
    const sec = el("div", {}, el("div", { class: "check-group-title", style: "margin-bottom:6px" }, name));
    rows.forEach(([keys, what]) => sec.append(el("div", { style: "display:flex;justify-content:space-between;gap:18px;padding:4px 0;font-size:.85rem" },
      el("kbd", { style: "background:#273647;border:1px solid #44516b;border-radius:6px;padding:2px 8px;font-family:monospace;white-space:nowrap" }, keys),
      el("span", { style: "color:#c9c4d8;text-align:right" }, what))));
    body.append(sec);
  });
  modal({ title: "Keyboard shortcuts", sub: "Press ? anywhere in the editor to open this.", body });
}

// ============================================================================
// STAGED PROGRESS BAR (generate / brand extract)
// ============================================================================
function startProgress(host, stages){
  host.innerHTML = "";
  const label = el("div", { class:"pg-label" }, stages[0] || "Working…");
  const pct = el("div", { class:"pg-pct" }, "4%");
  const fill = el("div", { class:"pg-fill" });
  host.append(el("div", { class:"pg-top" }, label, pct), el("div", { class:"pg-track" }, fill));
  let p = 4; fill.style.width = "4%";
  const tick = setInterval(() => { p += Math.max(0.4, (92 - p) * 0.04); if(p > 92) p = 92; fill.style.width = p.toFixed(1) + "%"; pct.textContent = Math.round(p) + "%"; }, 320);
  const times = [[1500,1],[9000,2],[22000,3]];
  const timers = times.filter(([,i]) => stages[i]).map(([t,i]) => setTimeout(() => label.textContent = stages[i], t));
  const stop = () => { clearInterval(tick); timers.forEach(clearTimeout); };
  return {
    stop,
    done(){ stop(); fill.style.width = "100%"; fill.classList.add("ok"); pct.textContent = "100%"; label.textContent = "Done ✓"; },
    fail(msg){ stop(); fill.classList.add("err"); label.classList.add("pg-err"); label.textContent = "Failed — " + msg; },
  };
}

// Non-blocking inline progress bar mounted in `host` (no blur, no modal). Same
// {setLabel, close} interface as modalWorking so call sites swap 1:1.
function barWorking(host, label){
  if(!host) return modalWorking(label);
  host.classList.remove("hidden");
  const pg = startProgress(host, [label || "Working…"]);
  let closed = false;
  const teardown = () => { closed = true; pg.stop(); host.classList.add("hidden"); host.innerHTML = ""; };
  return {
    setLabel(t){ const l = host.querySelector(".pg-label"); if(l) l.textContent = t; },
    close(){ if(!closed) teardown(); },
    fail(msg){ if(closed) return; pg.fail(msg); setTimeout(teardown, 1300); },
  };
}
function edWorking(label){ return barWorking($("#edProgress"), label); }
function homeWorking(label){ return barWorking($("#homeProgress"), label); }

// ============================================================================
// BLANK SLIDE TEMPLATES
// ============================================================================
function blankSlide(arch){
  const c = {
    cover:{ kicker:"Kicker", title:"Your title here", subtitle:"A one-line subtitle.", footer:"" },
    section:{ num:"01", title:"Section title", subtitle:"" },
    agenda:{ kicker:"Agenda", title:"What's inside", items:["First point","Second point","Third point"] },
    kpi:{ kicker:"Metrics", title:"The numbers", items:[{value:"42%",label:"A metric"},{value:"3.1×",label:"Another"}] },
    stat:{ kicker:"", value:"73%", context:"Context for this number.", caption:"" },
    bento:{ kicker:"", title:"Key points", tiles:[{icon:"target",title:"Point one",body:"Detail."},{icon:"zap",title:"Point two",body:"Detail."},{icon:"shield",title:"Point three",body:"Detail."}] },
    comparison:{ kicker:"", title:"How it compares", columns:["","Us","Them"], highlight:1, rows:[["Feature A",true,false],["Quality (0-4)",4,2],["Feature B",true,"Partial"]] },
    process:{ kicker:"", title:"How it works", steps:[{title:"Step one",body:"Detail."},{title:"Step two",body:"Detail."},{title:"Step three",body:"Detail."}] },
    timeline:{ kicker:"", title:"Timeline", events:[{date:"2023",title:"Milestone one",body:"What happened."},{date:"2024",title:"Milestone two",body:"What happened."},{date:"2025",title:"Milestone three",body:"What happened."}] },
    funnel:{ kicker:"", title:"Conversion funnel", stages:[{label:"Visitors",value:"100k",caption:"top of funnel"},{label:"Leads",value:"24k",caption:"signed up"},{label:"Qualified",value:"6k",caption:"engaged"},{label:"Customers",value:"1.2k",caption:"converted"}] },
    pyramid:{ kicker:"", title:"Hierarchy", layers:[{title:"Apex",body:"The few, highest-value."},{title:"Middle",body:"The supporting layer."},{title:"Foundation",body:"The broad base everything rests on."}] },
    cycle:{ kicker:"", title:"The loop", steps:[{title:"Step one",body:"short"},{title:"Step two",body:"short"},{title:"Step three",body:"short"},{title:"Step four",body:"short"}] },
    diagram:{ kicker:"", title:"How it fits together", diagram:"orbit", items:[{label:"Core",body:"The centre of it all."},{label:"Pillar one",body:"A supporting part."},{label:"Pillar two",body:"A supporting part."},{label:"Pillar three",body:"A supporting part."}] },
    dashboard:{ kicker:"Performance", title:"At a glance", tiles:[{label:"MRR",value:"$1.24M",delta:"12%",up:true,spark:[8,9,11,10,13,15,18],target:"$1.3M",kind:"line"},{label:"Active users",value:"48.2k",delta:"7%",up:true,spark:[30,32,35,40,44,46,48],kind:"line"},{label:"Churn",value:"2.1%",delta:"0.4pt",up:false,spark:[4,3.6,3.2,2.9,2.5,2.3,2.1],target:"<2%",kind:"line"},{label:"NPS",value:"62",delta:"5",up:true,spark:[44,48,50,55,58,60,62],kind:"line"}], caption:"Illustrative figures" },
    table:{ kicker:"", title:"Plan limits by tier", columns:[{label:"Feature",align:"left"},{label:"Starter",align:"center"},{label:"Growth",align:"center"},{label:"Scale",align:"center"}], rows:[["Seats","5","25","Unlimited"],["Storage","10 GB","500 GB","5 TB"],["API calls / mo","10k","1M","50M"],["Price / mo","$0","$49","$199"]], emphasis:[{r:3,c:1,style:"good"}], caption:"" },
    gantt:{ kicker:"Roadmap", title:"2025 delivery plan", scale:{start:"2025-01-01",end:"2025-06-30",unit:"month"}, tasks:[{label:"Discovery",start:"2025-01-01",end:"2025-02-15",track:"Design"},{label:"Prototype",start:"2025-02-01",end:"2025-03-20",track:"Design"},{label:"Build core",start:"2025-03-01",end:"2025-05-15",track:"Eng"},{label:"Beta launch",start:"2025-05-15",end:"2025-05-15",milestone:true,track:"Eng"},{label:"GA",start:"2025-06-30",end:"2025-06-30",milestone:true,track:"Eng"}], caption:"" },
    split:{ kicker:"", title:"Two halves", body:["First idea.","Second idea."], visual:{kind:"stack",items:[{icon:"code",title:"A",sub:"sub",tag:"ONE"},{icon:"zap",title:"B",sub:"sub",tag:"TWO"}]} },
    chart:{ kicker:"", title:"The data", chart:"bar", cats:["A","B","C"], values:[30,55,80], fmt:"0", caption:"" },
    pricing:{ kicker:"", title:"Pricing", plans:[{name:"Free",price:"$0",period:"/mo",features:["A","B"],cta:"Start"},{name:"Pro",price:"$12",period:"/mo",featured:true,features:["Everything","More"],cta:"Go Pro"}] },
    quote:{ quote:"A memorable line.", attribution:"— Someone" },
    cta:{ kicker:"", title:"Call to action", subtitle:"A closing line.", button:"Get started →" },
  }[arch] || { title:"Slide" };
  return { archetype: arch, content: structuredClone(c), notes:"" };
}

// ── go ──────────────────────────────────────────────────────────────────────
boot();
