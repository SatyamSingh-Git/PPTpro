// Per-archetype form editors. Each spec maps a content key to an editor type;
// edits mutate the slide's content object in place and call onChange() so the
// live preview, filmstrip, outline and IR view all stay in sync.

function el(tag, attrs = {}, ...kids){
  const e = document.createElement(tag);
  for(const [k,v] of Object.entries(attrs)){
    if(k === "class") e.className = v;
    else if(k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if(v !== false && v != null) e.setAttribute(k, v);
  }
  for(const kid of kids.flat()) if(kid != null) e.append(kid.nodeType ? kid : document.createTextNode(kid));
  return e;
}
const fld = (labelText, ...controls) =>
  el("div",{class:"fld"}, labelText ? el("label",{}, labelText) : null, ...controls);

// app.js registers its refreshForm here so a structural change (e.g. switching
// chart type) can rebuild the whole form, not just refresh the preview.
let _reloadForm = () => {};
export function setFormReload(fn){ _reloadForm = fn; }

// ── field-spec catalog ──────────────────────────────────────────────────────
const COMMON = { kicker:{key:"kicker",label:"Kicker",type:"text"} };

export const FIELD_SPECS = {
  cover: [COMMON.kicker, {key:"title",label:"Title",type:"textarea"},
    {key:"subtitle",label:"Subtitle",type:"textarea"}, {key:"footer",label:"Footer",type:"text"}],
  section: [{key:"num",label:"Number",type:"text"}, {key:"title",label:"Title",type:"text"},
    {key:"subtitle",label:"Subtitle",type:"textarea"}],
  agenda: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"items",label:"Items",type:"strlist"}],
  kpi: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"items",label:"Metrics",type:"objlist",item:[
      {key:"value",label:"Value",type:"text"}, {key:"label",label:"Label",type:"text"},
      {key:"delta",label:"Delta",type:"text"}, {key:"up",label:"Trending up",type:"bool"}]},
    {key:"caption",label:"Caption / source",type:"text"}],
  stat: [COMMON.kicker, {key:"value",label:"Big number",type:"text"},
    {key:"context",label:"Context",type:"textarea"}, {key:"caption",label:"Caption / source",type:"text"}],
  bento: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"tiles",label:"Tiles",type:"objlist",item:[
      {key:"icon",label:"Icon",type:"icon"}, {key:"title",label:"Title",type:"text"},
      {key:"body",label:"Body",type:"textarea"}, {key:"span",label:"Width (1-6)",type:"num"},
      {key:"tall",label:"Tall",type:"bool"}]}],
  comparison: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"columns",label:"Columns (first is blank)",type:"strlist"},
    {key:"highlight",label:"Highlight column #",type:"num"},
    {key:"rows",label:"Rows: true/false→tick, 0-4→Harvey ball, text→value",type:"json"}],
  process: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"steps",label:"Steps",type:"objlist",item:[
      {key:"title",label:"Title",type:"text"}, {key:"body",label:"Body",type:"textarea"}]}],
  timeline: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"events",label:"Events",type:"objlist",item:[
      {key:"date",label:"Date / label",type:"text"}, {key:"title",label:"Title",type:"text"},
      {key:"body",label:"Body",type:"textarea"}]}],
  funnel: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"stages",label:"Stages (top → bottom)",type:"objlist",item:[
      {key:"label",label:"Label",type:"text"}, {key:"value",label:"Value",type:"text"},
      {key:"caption",label:"Caption",type:"text"}]}],
  pyramid: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"layers",label:"Layers (apex → base)",type:"objlist",item:[
      {key:"title",label:"Title",type:"text"}, {key:"body",label:"Body",type:"textarea"}]}],
  cycle: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"steps",label:"Steps (loop, 3-6)",type:"objlist",item:[
      {key:"title",label:"Title",type:"text"}, {key:"body",label:"Body",type:"text"}]}],
  diagram: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"diagram",label:"Diagram kind",type:"select",full:true,options:[
      "road","chain","arrows","arrow_bars","steps","bubbles","cluster","pillars",
      "concentric","bullseye","iceberg","orbit","gears","infinity","hub","venn",
      "versus","quadrant","layers","funnel3d","pyramid3d","puzzle","swoosh","diamonds",
      "bullet","swot","gauge","org"]},
    {key:"items",label:"Items (most-prominent first)",type:"objlist",item:[
      {key:"label",label:"Label",type:"text"}, {key:"body",label:"Body",type:"textarea"},
      {key:"value",label:"Value (optional)",type:"text"}]},
    {key:"caption",label:"Caption / source",type:"text"}],
  dashboard: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"tiles",label:"Metric tiles",type:"objlist",item:[
      {key:"label",label:"Label",type:"text"}, {key:"value",label:"Value",type:"text"},
      {key:"delta",label:"Delta",type:"text"}, {key:"up",label:"Trending up",type:"bool"},
      {key:"target",label:"Target",type:"text"},
      {key:"kind",label:"Spark kind",type:"select",options:["line","bar"]},
      {key:"spark",label:"Sparkline values",type:"numlist"}]},
    {key:"caption",label:"Caption / source",type:"text"}],
  table: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"columns",label:'Columns [{label,align}]',type:"json"},
    {key:"rows",label:"Rows (2D array)",type:"json"},
    {key:"emphasis",label:'Emphasis [{r,c,style:"strong|good|bad|accent"}]',type:"json"},
    {key:"caption",label:"Caption / source",type:"text"}],
  gantt: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"scale",label:'Scale {start,end,unit}',type:"json"},
    {key:"tasks",label:"Tasks",type:"objlist",item:[
      {key:"label",label:"Label",type:"text"}, {key:"start",label:"Start (YYYY-MM-DD)",type:"text"},
      {key:"end",label:"End (YYYY-MM-DD)",type:"text"}, {key:"track",label:"Track / lane",type:"text"},
      {key:"milestone",label:"Milestone",type:"bool"}]},
    {key:"caption",label:"Caption / source",type:"text"}],
  split: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"body",label:"Body points",type:"strlist"},
    {key:"visual",label:"Visual (stack/chart)",type:"json"}],
  chart: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"chart",label:"Chart type",type:"select",options:["bar","line","area","donut","pie","radar",
      "scatter","bubble","stacked","stacked100","slope","combo","waterfall","tornado","candlestick",
      "heatmap","dumbbell","lollipop","marimekko"],full:true},
    {key:"__chartdata",label:"",type:"chartdata"},
    {key:"caption",label:"Caption / source",type:"text"}],
  pricing: [COMMON.kicker, {key:"title",label:"Title",type:"text"},
    {key:"plans",label:"Plans",type:"objlist",item:[
      {key:"name",label:"Name",type:"text"}, {key:"price",label:"Price",type:"text"},
      {key:"period",label:"Period",type:"text"}, {key:"featured",label:"Featured",type:"bool"},
      {key:"cta",label:"Button",type:"text"}, {key:"features",label:"Features",type:"strlist"}]}],
  quote: [{key:"quote",label:"Quote",type:"textarea"}, {key:"attribution",label:"Attribution",type:"text"}],
  cta: [COMMON.kicker, {key:"title",label:"Title",type:"textarea"},
    {key:"subtitle",label:"Subtitle",type:"textarea"}, {key:"button",label:"Button",type:"text"}],
};

// ── editor dispatch ──────────────────────────────────────────────────────────
export function fieldEditor(spec, obj, onChange, ctx){
  switch(spec.type){
    case "text":     return prim("input", spec, obj, onChange);
    case "textarea": return prim("textarea", spec, obj, onChange);
    case "num":      return prim("num", spec, obj, onChange);
    case "bool":     return boolEditor(spec, obj, onChange);
    case "select":   return selectEditor(spec, obj, onChange);
    case "icon":     return iconEditor(spec, obj, onChange, ctx);
    case "strlist":  return listEditor(spec, obj, onChange, "str");
    case "numlist":  return listEditor(spec, obj, onChange, "num");
    case "objlist":  return objListEditor(spec, obj, onChange, ctx);
    case "json":     return jsonEditor(spec, obj, onChange);
    case "chartdata":return chartDataEditor(obj, onChange, ctx);
    default:         return prim("input", spec, obj, onChange);
  }
}

function prim(kind, spec, obj, onChange){
  if(obj[spec.key] == null) obj[spec.key] = kind==="num" ? 0 : "";
  let ctrl;
  if(kind === "textarea"){
    ctrl = el("textarea",{oninput:e=>{ obj[spec.key]=e.target.value; onChange(); }}, obj[spec.key]);
  }else{
    ctrl = el("input",{type: kind==="num"?"number":"text", value: obj[spec.key],
      oninput:e=>{ obj[spec.key] = kind==="num" ? Number(e.target.value) : e.target.value; onChange(); }});
  }
  return fld(spec.label, ctrl);
}

function boolEditor(spec, obj, onChange){
  const cb = el("input",{type:"checkbox"});
  cb.checked = !!obj[spec.key];
  cb.addEventListener("change", () => { obj[spec.key]=cb.checked; onChange(); });
  return el("div",{class:"fld"}, el("label",{style:"display:flex;gap:8px;align-items:center;text-transform:none;letter-spacing:0"}, cb, spec.label));
}

function selectEditor(spec, obj, onChange){
  const sel = el("select",{onchange:e=>{ obj[spec.key]=e.target.value; onChange(); if(spec.full) _reloadForm(); }});
  spec.options.forEach(o => { const op = el("option",{value:o}, o); if(obj[spec.key]===o) op.selected=true; sel.append(op); });
  return fld(spec.label, sel);
}

function iconEditor(spec, obj, onChange, ctx){
  const id = "icons-"+Math.random().toString(36).slice(2);
  const dl = el("datalist",{id});
  const base = ctx.ICONS || [];
  const fill = names => { dl.innerHTML = ""; names.forEach(i => dl.append(el("option",{value:i}))); };
  fill(base);
  // Semantic autocomplete: as you type a CONCEPT ("growth", "security"), surface the
  // best-matching icons first (server /api/icons/search). Any free-text name still
  // resolves to a real glyph at render time, so this is purely discovery help.
  let t;
  const semantic = q => {
    clearTimeout(t);
    q = (q || "").trim();
    if(q.length < 2 || base.includes(q)){ fill(base); return; }
    t = setTimeout(async () => {
      try{
        const r = await fetch("/api/icons/search?q=" + encodeURIComponent(q) + "&k=8");
        if(!r.ok) return;
        const hits = ((await r.json()).results || []).map(x => x.name);
        if(hits.length) fill([...hits, ...base.filter(b => !hits.includes(b))]);
      }catch{}
    }, 220);
  };
  const inp = el("input",{list:id, placeholder:"icon or concept — e.g. growth", value: obj[spec.key]||"",
    oninput:e=>{ obj[spec.key]=e.target.value; onChange(); semantic(e.target.value); }});
  return fld(spec.label, inp, dl);
}

function _toast(msg){
  const t = document.getElementById("toast"); if(!t) return;
  t.textContent = msg; t.className = "toast show ok";
  clearTimeout(_toast._t); _toast._t = setTimeout(() => (t.className = "toast"), 2400);
}

// Parse pasted markdown-ish text into list items: bullet/numbered lines, or just
// multiple plain lines. Returns null when the paste is a single plain line.
function parseListPaste(text){
  const lines = String(text || "").split(/\r?\n/).map(s => s.trim()).filter(Boolean);
  if(lines.length < 2) return null;
  return lines.map(s => s.replace(/^(?:[-*•]|\d+[.)])\s+/, ""));
}

function _move(arr, i, j){
  if(j < 0 || j >= arr.length) return false;
  const [x] = arr.splice(i, 1); arr.splice(j, 0, x);
  return true;
}

function listEditor(spec, obj, onChange, kind){
  if(!Array.isArray(obj[spec.key])) obj[spec.key] = [];
  const arr = obj[spec.key];
  const list = el("div",{class:"list-edit"});
  const rebuild = () => {
    list.innerHTML = "";
    arr.forEach((v,i) => {
      const input = kind==="num"
        ? el("input",{type:"number", value:v, oninput:e=>{ arr[i]=Number(e.target.value); onChange(); }})
        : el("textarea",{rows:1, oninput:e=>{ arr[i]=e.target.value; onChange(); }}, v);
      if(kind!=="num") input.addEventListener("paste", e => {
        const items = parseListPaste((e.clipboardData||{}).getData ? e.clipboardData.getData("text") : "");
        if(!items) return;                       // single line → normal paste
        e.preventDefault();
        arr.splice(i, 1, ...items);              // replace this row with all parsed items
        rebuild(); onChange(); _toast(`Parsed ${items.length} items`);
      });
      list.append(el("div",{class:"list-row"}, input,
        el("button",{class:"mv",title:"Move up",onclick:()=>{ if(_move(arr,i,i-1)){ rebuild(); onChange(); } }},"↑"),
        el("button",{class:"mv",title:"Move down",onclick:()=>{ if(_move(arr,i,i+1)){ rebuild(); onChange(); } }},"↓"),
        el("button",{class:"rm",onclick:()=>{ arr.splice(i,1); rebuild(); onChange(); }},"✕")));
    });
  };
  rebuild();
  const add = el("button",{class:"add-row",onclick:()=>{ arr.push(kind==="num"?0:""); rebuild(); onChange(); }},"+ Add");
  return fld(spec.label, list, add);
}

function blankFromItem(itemSpec){
  const o = {};
  for(const f of itemSpec){
    o[f.key] = f.type==="num" ? 0 : f.type==="bool" ? false
      : (f.type==="strlist"||f.type==="numlist"||f.type==="objlist") ? [] : "";
  }
  return o;
}

function objListEditor(spec, obj, onChange, ctx){
  if(!Array.isArray(obj[spec.key])) obj[spec.key] = [];
  const arr = obj[spec.key];
  const wrap = el("div",{});
  let dragFrom = null;
  const rebuild = () => {
    wrap.innerHTML = "";
    arr.forEach((item,i) => {
      const grip = el("span",{class:"sc-grip",title:"Drag to reorder",draggable:"true"},"⠿");
      const card = el("div",{class:"sub-card"},
        el("div",{class:"sc-head"}, grip, el("b",{}, spec.label.replace(/s$/,"")+" "+(i+1)),
          el("button",{class:"mv",title:"Move up",onclick:()=>{ if(_move(arr,i,i-1)){ rebuild(); onChange(); } }},"↑"),
          el("button",{class:"mv",title:"Move down",onclick:()=>{ if(_move(arr,i,i+1)){ rebuild(); onChange(); } }},"↓"),
          el("button",{class:"rm",onclick:()=>{ arr.splice(i,1); rebuild(); onChange(); }},"✕")));
      grip.addEventListener("dragstart", e => { dragFrom = i; e.dataTransfer.effectAllowed = "move"; card.classList.add("dragging"); });
      grip.addEventListener("dragend", () => { dragFrom = null; card.classList.remove("dragging");
        wrap.querySelectorAll(".sub-card").forEach(c => c.classList.remove("drop-t","drop-b")); });
      card.addEventListener("dragover", e => {
        if(dragFrom == null || dragFrom === i) return;
        e.preventDefault();
        const r = card.getBoundingClientRect(); const above = (e.clientY - r.top) < r.height / 2;
        card.classList.toggle("drop-t", above); card.classList.toggle("drop-b", !above);
      });
      card.addEventListener("dragleave", () => card.classList.remove("drop-t","drop-b"));
      card.addEventListener("drop", e => {
        if(dragFrom == null || dragFrom === i) return;
        e.preventDefault();
        const r = card.getBoundingClientRect(); const above = (e.clientY - r.top) < r.height / 2;
        let to = above ? i : i + 1;
        if(dragFrom < to) to--;
        if(_move(arr, dragFrom, to)){ rebuild(); onChange(); }
        dragFrom = null;
      });
      for(const sub of spec.item) card.append(fieldEditor(sub, item, onChange, ctx));
      wrap.append(card);
    });
  };
  rebuild();
  const add = el("button",{class:"add-row",onclick:()=>{ arr.push(blankFromItem(spec.item)); rebuild(); onChange(); }},"+ Add "+spec.label.replace(/s$/,"").toLowerCase());
  return fld(spec.label, wrap, add);
}

function jsonEditor(spec, obj, onChange){
  const ta = el("textarea",{class:"ir-editor",style:"min-height:120px;height:140px"},
    JSON.stringify(obj[spec.key] ?? null, null, 2));
  const err = el("div",{class:"ir-err"});
  ta.addEventListener("input", () => {
    try{ obj[spec.key] = JSON.parse(ta.value); err.textContent=""; onChange(); }
    catch(e){ err.textContent = "Invalid JSON"; }
  });
  // pasting straight from Excel/Sheets (tab-separated) or markdown tables
  // (pipe-separated) auto-converts to a 2D JSON array
  ta.addEventListener("paste", e => {
    const text = (e.clipboardData||{}).getData ? e.clipboardData.getData("text") : "";
    const t = String(text || "").trim();
    if(!t || t.startsWith("[") || t.startsWith("{")) return;     // already JSON → normal paste
    const lines = t.split(/\r?\n/).map(s => s.trim()).filter(Boolean)
      .filter(s => !/^\|?[\s:|-]+\|?$/.test(s));                 // drop md separator rows |---|---|
    if(lines.length < 1) return;
    const sep = lines[0].includes("\t") ? "\t" : lines[0].includes("|") ? "|" : null;
    if(!sep || lines.length < 2) return;                          // single cell → normal paste
    const rows = lines.map(ln => ln.replace(/^\||\|$/g, "").split(sep).map(c => {
      const v = c.trim();
      return v !== "" && !isNaN(Number(v.replace(/,/g, ""))) ? Number(v.replace(/,/g, "")) : v;
    }));
    e.preventDefault();
    ta.value = JSON.stringify(rows, null, 2);
    try{ obj[spec.key] = rows; err.textContent = ""; onChange(); }catch{}
    _toast(`Parsed ${rows.length} rows × ${rows[0].length} columns`);
  });
  return fld(spec.label, ta, err);
}

// chart data editor — adapts to the selected chart type
function chartDataEditor(obj, onChange, ctx){
  const host = el("div",{});
  const render = () => {
    host.innerHTML = "";
    const k = obj.chart || "bar";
    if(k==="bar"){
      host.append(listEditor({key:"cats",label:"Categories"}, obj, onChange, "str"));
      host.append(listEditor({key:"values",label:"Values"}, obj, onChange, "num"));
      host.append(prim("input",{key:"fmt",label:"Number format (e.g. 0 or {:.0f})"}, obj, onChange));
    }else if(k==="line" || k==="area"){
      host.append(listEditor({key:"labels",label:"Labels"}, obj, onChange, "str"));
      host.append(listEditor({key:"values",label:"Values"}, obj, onChange, "num"));
      host.append(prim("input",{key:"fmt",label:"Number format (e.g. 0 or {:.0f})"}, obj, onChange));
    }else if(k==="donut" || k==="pie"){
      host.append(jsonEditor({key:"segments",label:'Segments [{label,value,color}]'}, obj, onChange));
    }else if(k==="radar"){
      host.append(listEditor({key:"axes",label:"Axes"}, obj, onChange, "str"));
      host.append(jsonEditor({key:"series",label:'Series [{name,values,color}]'}, obj, onChange));
      host.append(prim("num",{key:"vmax",label:"Max value"}, obj, onChange));
    }else if(k==="scatter" || k==="bubble"){
      host.append(jsonEditor({key:"points",label: k==="bubble" ? 'Bubbles [{x,y,r,label?}]' : 'Points [{x,y,label?}]'}, obj, onChange));
      host.append(prim("input",{key:"xlabel",label:"X axis label"}, obj, onChange));
      host.append(prim("input",{key:"ylabel",label:"Y axis label"}, obj, onChange));
    }else if(k==="stacked" || k==="stacked100"){
      host.append(listEditor({key:"cats",label:"Categories"}, obj, onChange, "str"));
      host.append(jsonEditor({key:"series",label:'Series [{name,values,color?}]'}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Number format"}, obj, onChange));
    }else if(k==="slope"){
      host.append(prim("input",{key:"left",label:"Left period label"}, obj, onChange));
      host.append(prim("input",{key:"right",label:"Right period label"}, obj, onChange));
      host.append(jsonEditor({key:"series",label:'Series [{name,start,end,color?}]'}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Number format"}, obj, onChange));
    }else if(k==="combo"){
      host.append(listEditor({key:"cats",label:"Categories"}, obj, onChange, "str"));
      host.append(jsonEditor({key:"bars",label:'Bars {name,values,color?}'}, obj, onChange));
      host.append(jsonEditor({key:"line",label:'Line {name,values,color?}'}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Bar format"}, obj, onChange));
      host.append(prim("input",{key:"line_fmt",label:"Line format"}, obj, onChange));
    }else if(k==="waterfall"){
      host.append(jsonEditor({key:"steps",label:'Steps [{label,value,type:"delta"|"total"}]'}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Number format"}, obj, onChange));
    }else if(k==="tornado"){
      host.append(listEditor({key:"cats",label:"Categories (rows)"}, obj, onChange, "str"));
      host.append(jsonEditor({key:"left",label:'Left {name,values,color?}'}, obj, onChange));
      host.append(jsonEditor({key:"right",label:'Right {name,values,color?}'}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Number format"}, obj, onChange));
    }else if(k==="candlestick"){
      host.append(listEditor({key:"cats",label:"Dates / periods"}, obj, onChange, "str"));
      host.append(jsonEditor({key:"ohlc",label:'OHLC [{o,h,l,c}]'}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Number format (e.g. {:.2f})"}, obj, onChange));
    }else if(k==="heatmap"){
      host.append(listEditor({key:"xlabels",label:"Columns"}, obj, onChange, "str"));
      host.append(listEditor({key:"ylabels",label:"Rows"}, obj, onChange, "str"));
      host.append(jsonEditor({key:"matrix",label:'Grid [[num per col] per row]'}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Number format"}, obj, onChange));
    }else if(k==="dumbbell"){
      host.append(jsonEditor({key:"items",label:'Items [{label,a,b}]'}, obj, onChange));
      host.append(prim("input",{key:"a_label",label:"A label"}, obj, onChange));
      host.append(prim("input",{key:"b_label",label:"B label"}, obj, onChange));
      host.append(prim("input",{key:"fmt",label:"Number format"}, obj, onChange));
    }else if(k==="lollipop"){
      host.append(listEditor({key:"cats",label:"Categories"}, obj, onChange, "str"));
      host.append(listEditor({key:"values",label:"Values"}, obj, onChange, "num"));
      host.append(prim("input",{key:"fmt",label:"Number format"}, obj, onChange));
    }else if(k==="marimekko"){
      host.append(listEditor({key:"cats",label:"Columns"}, obj, onChange, "str"));
      host.append(listEditor({key:"weights",label:"Column widths"}, obj, onChange, "num"));
      host.append(jsonEditor({key:"series",label:'Segments [{name,values,color?}]'}, obj, onChange));
    }
  };
  render();
  return host;
}
